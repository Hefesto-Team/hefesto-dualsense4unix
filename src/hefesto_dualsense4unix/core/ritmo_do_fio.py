"""O ritmo do fio, num lugar só: o teto de cada escrita do jogo e o piso de uma volta.

Quem espaça uma escrita ao controle, ou o evento que a segue, importa daqui e não digita o
intervalo. Os valores são os que já valiam em cada módulo; o dono só os reúne. O porquê de cada
um mora em `docs/research/o-porque-dos-modulos.md`, seção `ritmo_do_fio`: o teto da vibração
(1/60 s), o do gatilho e da háptica (1/50 s) e o piso de 4 ms, o serviço do endpoint do cabo.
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
