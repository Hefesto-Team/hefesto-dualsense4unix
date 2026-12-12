from __future__ import annotations

from collections.abc import Iterable

from hefesto_dualsense4unix.integrations.uinput_mouse import MOVE_DEADZONE, STICK_CENTER

ZONA_MORTA = MOVE_DEADZONE


def teve_entrada(
    *,
    botoes: Iterable[str],
    lx: int,
    ly: int,
    rx: int,
    ry: int,
    l2: int,
    r2: int,
) -> bool:
    if botoes:
        return True
    if l2 > ZONA_MORTA or r2 > ZONA_MORTA:
        return True
    return any(abs(eixo - STICK_CENTER) > ZONA_MORTA for eixo in (lx, ly, rx, ry))


__all__ = ["ZONA_MORTA", "teve_entrada"]
