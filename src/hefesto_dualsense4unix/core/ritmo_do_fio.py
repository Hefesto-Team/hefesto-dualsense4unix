from __future__ import annotations

from typing import Final

TETO_DA_VIBRACAO_S: Final[float] = 1.0 / 60.0

TETO_DO_GATILHO_E_DA_HAPTICA_S: Final[float] = 1.0 / 50.0

PISO_DA_VOLTA_S: Final[float] = 0.004

VOLTA_DO_LEITOR_S: Final[float] = 0.008

TETO_DA_VOLTA_DO_LEITOR_S: Final[float] = 4 * VOLTA_DO_LEITOR_S

__all__ = [
    "PISO_DA_VOLTA_S",
    "TETO_DA_VIBRACAO_S",
    "TETO_DA_VOLTA_DO_LEITOR_S",
    "TETO_DO_GATILHO_E_DA_HAPTICA_S",
    "VOLTA_DO_LEITOR_S",
]
