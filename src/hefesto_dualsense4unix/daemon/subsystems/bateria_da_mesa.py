"""O ``battery.change`` de cada controle, com um debouncer cada; os plugins, o do primário."""
from __future__ import annotations

from typing import Any

from hefesto_dualsense4unix.core.events import EventTopic
from hefesto_dualsense4unix.daemon.subsystems.poll import BatteryDebouncer
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

RELEITURA_DA_MESA_S = 1.0

_Carga = tuple[str, str | None, int, Any, Any]


class BateriaDaMesa:
    def __init__(self) -> None:
        self._por_controle: dict[str, BatteryDebouncer] = {}
        self._do_primario = BatteryDebouncer()
        self._lida_em: float | None = None

    def publicar(self, daemon: Any, state: Any, agora: float) -> None:
        cargas = self._cargas(daemon, state, agora)
        if cargas is not None:
            self._publicar_as_cargas(daemon, cargas, agora)
        plugins = getattr(daemon, "_plugins_subsystem", None)
        if plugins is not None and self._do_primario.should_emit(state.battery_pct, agora):
            self._do_primario.mark_emitted(state.battery_pct, agora)
            plugins.dispatch_battery_change(state.battery_pct)

    def _cargas(self, daemon: Any, state: Any, agora: float) -> list[_Carga] | None:
        controle = getattr(daemon, "controller", None)
        descrever = getattr(controle, "describe_controllers", None)
        if callable(descrever):
            if self._lida_em is not None and agora - self._lida_em < RELEITURA_DA_MESA_S:
                return None
            self._lida_em = agora
            try:
                return [_carga(item) for item in descrever() if _com_carga(item)]
            except Exception as exc:
                logger.debug("bateria_da_mesa_ilegivel", err=str(exc))
        uniq = getattr(controle, "primary_uniq", None)
        uniq = uniq if isinstance(uniq, str) and uniq else None
        return [(uniq or "", uniq, state.battery_pct, getattr(state, "battery_state", None),
                 state.transport)]

    def _publicar_as_cargas(self, daemon: Any, cargas: list[_Carga], agora: float) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.vibracao_do_jogo import _jogador_de
        from hefesto_dualsense4unix.mods.porta import via_publica

        presentes = {chave for chave, *_ in cargas}
        for saiu in set(self._por_controle) - presentes:
            del self._por_controle[saiu]
        for chave, uniq, pct, estado, via in cargas:
            debouncer = self._por_controle.setdefault(chave, BatteryDebouncer())
            if not debouncer.should_emit(pct, agora):
                continue
            debouncer.mark_emitted(pct, agora)
            daemon.bus.publish(EventTopic.BATTERY_CHANGE, {
                "uniq": uniq, "jogador": _jogador_de(daemon, uniq),
                "transporte": via_publica(via), "pct": pct, "estado": estado})
            daemon.store.bump("battery.change.emitted")


def _com_carga(item: Any) -> bool:
    return (isinstance(item, dict) and bool(item.get("connected"))
            and isinstance(item.get("battery_pct"), int)
            and not isinstance(item["battery_pct"], bool))


def _carga(item: dict[str, Any]) -> _Carga:
    uniq = item.get("uniq") if isinstance(item.get("uniq"), str) and item["uniq"] else None
    return (uniq or f"#{item.get('index')}", uniq, item["battery_pct"],
            item.get("battery_state"), item.get("transport"))


__all__ = ["RELEITURA_DA_MESA_S", "BateriaDaMesa"]
