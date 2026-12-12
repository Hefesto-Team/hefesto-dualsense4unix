from __future__ import annotations

from typing import Final

_SPEAKER_REG_MUDO_ATE: Final[int] = 38
_SPEAKER_REG_SATURA_EM: Final[int] = 102


def fracao_do_volume(volume: int) -> float:
    bruto = max(0, min(255, int(volume)))
    if bruto <= _SPEAKER_REG_MUDO_ATE:
        return 0.0
    if bruto >= _SPEAKER_REG_SATURA_EM:
        return 1.0
    faixa = _SPEAKER_REG_SATURA_EM - _SPEAKER_REG_MUDO_ATE
    return (bruto - _SPEAKER_REG_MUDO_ATE) / faixa


def percentual_do_volume(volume: int) -> int:
    return round(fracao_do_volume(volume) * 100)


def volume_do_percentual(percentual: float) -> int:
    pct = max(0.0, min(100.0, float(percentual)))
    if pct <= 0.0:
        return 0
    faixa = _SPEAKER_REG_SATURA_EM - _SPEAKER_REG_MUDO_ATE
    passo = max(1, round(pct * faixa / 100.0))
    return max(0, min(255, _SPEAKER_REG_MUDO_ATE + passo))


__all__ = [
    "fracao_do_volume",
    "percentual_do_volume",
    "volume_do_percentual",
]
