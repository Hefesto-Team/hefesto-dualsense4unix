"""A bateria baixa (abaixo de 30 %) e a crítica (abaixo de 15 %): o corte é daqui, e só daqui."""

from __future__ import annotations

from typing import Final

LIMIAR_BAIXA_PCT: Final = 30
LIMIAR_CRITICA_PCT: Final = 15

NORMAL: Final = "normal"
BAIXA: Final = "baixa"
CRITICA: Final = "crítica"

COR_NO_TERMINAL: Final[dict[str, str]] = {NORMAL: "green", BAIXA: "yellow", CRITICA: "red"}


def faixa_da_bateria(pct: float) -> str:
    if pct < LIMIAR_CRITICA_PCT:
        return CRITICA
    if pct < LIMIAR_BAIXA_PCT:
        return BAIXA
    return NORMAL


def e_baixa(pct: float) -> bool:
    return pct < LIMIAR_BAIXA_PCT
