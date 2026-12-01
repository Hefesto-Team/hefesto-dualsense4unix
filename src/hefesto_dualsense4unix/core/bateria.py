"""A bateria em duas réguas, num lugar só: o que conta como baixa e o que conta como crítica.

Dono único e puro. O aviso do microfone, o efeito de luz e a cor do status (linha de comando e
TUI, por ``COR_NO_TERMINAL``) leem daqui, e nenhum escreve o seu próprio corte. O ``auto`` da
vibração tem a escada dele (poupar a carga), declarada em ``core/rumble.py``; a cor da carga
da luz mede outra coisa (um gradiente), declarada em ``profiles/efeitos_de_luz.py``.

Escolha de 01/12/2026, a validar: a barra do status e o aviso da luz passam a concordar; a
bateria abaixo de 30 % é baixa em toda parte, e abaixo de 15 % é crítica.
"""

from __future__ import annotations

from typing import Final

LIMIAR_BAIXA_PCT: Final = 30
LIMIAR_CRITICA_PCT: Final = 15

NORMAL: Final = "normal"
BAIXA: Final = "baixa"
CRITICA: Final = "crítica"

COR_NO_TERMINAL: Final[dict[str, str]] = {NORMAL: "green", BAIXA: "yellow", CRITICA: "red"}


def faixa_da_bateria(pct: float) -> str:
    """``crítica`` abaixo de ``LIMIAR_CRITICA_PCT``, ``baixa`` abaixo de ``LIMIAR_BAIXA_PCT``."""
    if pct < LIMIAR_CRITICA_PCT:
        return CRITICA
    if pct < LIMIAR_BAIXA_PCT:
        return BAIXA
    return NORMAL


def e_baixa(pct: float) -> bool:
    """A carga ``pct`` está abaixo do limiar de baixa (a crítica também é baixa)."""
    return pct < LIMIAR_BAIXA_PCT
