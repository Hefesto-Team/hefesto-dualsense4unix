from __future__ import annotations

import contextlib
from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

if TYPE_CHECKING:
    from hefesto_dualsense4unix.daemon.context import DaemonContext
    from hefesto_dualsense4unix.daemon.lifecycle import DaemonConfig


UNIQ_HEX = 12


@runtime_checkable
class Subsystem(Protocol):
    name: str

    async def start(self, ctx: DaemonContext) -> None:
        ...

    async def stop(self) -> None:
        ...

    def is_enabled(self, config: DaemonConfig) -> bool:
        ...


def slot_de_sessao(daemon: Any, chave: str) -> int | None:
    registro = getattr(daemon, "identity_registry", None) if daemon is not None else None
    numero_de = getattr(registro, "numero_de_jogador", None)
    slot_for = getattr(registro, "slot_for", None)
    bruto: Any = None
    with contextlib.suppress(Exception):
        if callable(numero_de):
            bruto = numero_de(chave)
        elif callable(slot_for):
            bruto = slot_for(chave, assign=False)
    if isinstance(bruto, int) and not isinstance(bruto, bool):
        return bruto
    return None


def numero_do_assento_na_mesa(
    conectados: Sequence[dict[str, Any]],
    uniq: str,
    *,
    daemon: Any = None,
) -> int | None:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
    from hefesto_dualsense4unix.daemon.ipc_handlers import _numero_de_exibicao

    chave = norm_mac(str(uniq)) or ""
    if len(chave) != UNIQ_HEX:
        return None
    for item in conectados:
        if (norm_mac(str(item.get("uniq") or "")) or "") != chave:
            continue
        entrada = dict(item)
        if not isinstance(entrada.get("player_slot"), int) or isinstance(
            entrada.get("player_slot"), bool
        ):
            entrada["player_slot"] = slot_de_sessao(daemon, chave)
        return _numero_de_exibicao(entrada)
    return None


__all__ = [
    "UNIQ_HEX",
    "Subsystem",
    "numero_do_assento_na_mesa",
    "slot_de_sessao",
]


def a_troca_da_tela_vale_na_hora(daemon: Any, registro: Any, chaves: Iterable[str]) -> None:
    soltar = getattr(registro, "liberar_as_lampadas", None)
    if callable(soltar):
        with contextlib.suppress(Exception):
            soltar()
    som = getattr(daemon, "_alto_falante_subsystem", None) if daemon is not None else None
    avisar = getattr(som, "a_tela_trocou", None)
    if callable(avisar):
        with contextlib.suppress(Exception):
            avisar(tuple(chaves))
