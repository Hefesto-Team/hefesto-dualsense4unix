"""A carga de cada controle da mesa no ``battery.change``, um evento por controle.

A carga sai como ``{uniq, jogador, transporte, pct, estado}``, com um debouncer por ``uniq``: dois
controles com a mesma carga não se calam um ao outro, e o que vira posto não herda o debounce de
quem saiu. A mesa se relê pelo ``describe_controllers`` no máximo uma vez por
:data:`RELEITURA_DA_MESA_S` (a leitura pega a trava da escrita no rádio). O backend que não
enumera os controles publica o primário com o mesmo envelope. Os plugins de antes seguem com a
carga do primário.
"""
from __future__ import annotations

from typing import Any

from hefesto_dualsense4unix.core.events import EventTopic
from hefesto_dualsense4unix.daemon.subsystems.poll import BatteryDebouncer
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

RELEITURA_DA_MESA_S = 1.0

_Carga = tuple[str, int, Any, Any]


class BateriaDaMesa:
    """O ``battery.change`` de cada controle conectado, chamado uma vez por tique do laço."""

    def __init__(self) -> None:
        self._por_controle: dict[str, BatteryDebouncer] = {}
        self._do_primario = BatteryDebouncer()
        self._lida_em: float | None = None

    def publicar(self, daemon: Any, state: Any, agora: float) -> None:
        """Publica a carga que mudou de cada controle e passa a do primário aos plugins."""
        cargas = self._cargas(daemon, state, agora)
        if cargas is not None:
            self._publicar_as_cargas(daemon, cargas, agora)
        plugins = getattr(daemon, "_plugins_subsystem", None)
        if plugins is not None and self._do_primario.should_emit(state.battery_pct, agora):
            self._do_primario.mark_emitted(state.battery_pct, agora)
            plugins.dispatch_battery_change(state.battery_pct)

    def _cargas(self, daemon: Any, state: Any, agora: float) -> list[_Carga] | None:
        """As cargas de agora, ou ``None`` quando a mesa ainda não é para reler."""
        controle = getattr(daemon, "controller", None)
        descrever = getattr(controle, "describe_controllers", None)
        if not callable(descrever):
            uniq = getattr(controle, "primary_uniq", None)
            return [(uniq if isinstance(uniq, str) else "", state.battery_pct,
                     getattr(state, "battery_state", None), state.transport)]
        if self._lida_em is not None and agora - self._lida_em < RELEITURA_DA_MESA_S:
            return None
        self._lida_em = agora
        try:
            lidos = descrever()
        except Exception as exc:
            logger.debug("bateria_da_mesa_ilegivel", err=str(exc))
            return None
        return [(item["uniq"], item["battery_pct"], item.get("battery_state"),
                 item.get("transport"))
                for item in lidos
                if isinstance(item, dict) and item.get("connected")
                and isinstance(item.get("uniq"), str) and item["uniq"]
                and isinstance(item.get("battery_pct"), int)
                and not isinstance(item["battery_pct"], bool)]

    def _publicar_as_cargas(self, daemon: Any, cargas: list[_Carga], agora: float) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.vibracao_do_jogo import _jogador_de
        from hefesto_dualsense4unix.mods.porta import via_publica

        presentes = {uniq for uniq, *_ in cargas}
        for saiu in set(self._por_controle) - presentes:
            del self._por_controle[saiu]
        for uniq, pct, estado, via in cargas:
            debouncer = self._por_controle.setdefault(uniq, BatteryDebouncer())
            if not debouncer.should_emit(pct, agora):
                continue
            debouncer.mark_emitted(pct, agora)
            daemon.bus.publish(EventTopic.BATTERY_CHANGE, {
                "uniq": uniq or None, "jogador": _jogador_de(daemon, uniq or None),
                "transporte": via_publica(via), "pct": pct, "estado": estado})
            daemon.store.bump("battery.change.emitted")


__all__ = ["RELEITURA_DA_MESA_S", "BateriaDaMesa"]
