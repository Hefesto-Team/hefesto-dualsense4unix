#!/usr/bin/env python3
from __future__ import annotations

import time
from typing import Any

SEGUNDOS_PARA_CONFIRMAR = 20.0

ARMADO: dict[str, Any] = {}


def chave(*partes: object) -> str:
    return ":".join(str(p) for p in partes)


def armado_agora() -> str:
    if ARMADO and time.monotonic() >= float(ARMADO.get("ate") or 0.0):
        ARMADO.clear()
    return str(ARMADO.get("gesto") or "")


def armar(chave_: str) -> None:
    ARMADO.clear()
    ARMADO.update(gesto=chave_, ate=time.monotonic() + SEGUNDOS_PARA_CONFIRMAR)


def desarmar() -> None:
    ARMADO.clear()
