"""O ritmo do fio num lugar só: o teto de cada escrita do jogo e o piso de uma volta.

O porquê de cada valor: `docs/research/o-porque-dos-modulos.md`, seção `ritmo_do_fio`.
"""

from __future__ import annotations

from typing import Final

TETO_DA_VIBRACAO_S: Final[float] = 1.0 / 60.0

TETO_DO_GATILHO_E_DA_HAPTICA_S: Final[float] = 1.0 / 50.0

PISO_DA_VOLTA_S: Final[float] = 0.004

__all__ = [
    "PISO_DA_VOLTA_S",
    "TETO_DA_VIBRACAO_S",
    "TETO_DO_GATILHO_E_DA_HAPTICA_S",
]
