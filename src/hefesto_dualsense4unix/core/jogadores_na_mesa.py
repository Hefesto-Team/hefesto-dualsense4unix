from __future__ import annotations

from typing import Final

JOGADORES_NA_MESA: Final = 4

NUMEROS_DOS_JOGADORES: Final = tuple(range(1, JOGADORES_NA_MESA + 1))

VAGAS_DO_GADGET_USB: Final = 8


def e_jogador_da_mesa(numero: int) -> bool:
    return 1 <= numero <= JOGADORES_NA_MESA


__all__ = [
    "JOGADORES_NA_MESA",
    "NUMEROS_DOS_JOGADORES",
    "VAGAS_DO_GADGET_USB",
    "e_jogador_da_mesa",
]
