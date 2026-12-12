from __future__ import annotations

from collections.abc import Callable

_A_DA_MOLDURA: list[Callable[[str], bool]] = []


def receber(por_o_texto: Callable[[str], bool]) -> None:
    _A_DA_MOLDURA[:] = [por_o_texto]


def por(texto: str) -> bool:
    if not _A_DA_MOLDURA:
        return False
    try:
        return bool(_A_DA_MOLDURA[0](texto))
    except Exception:
        return False
