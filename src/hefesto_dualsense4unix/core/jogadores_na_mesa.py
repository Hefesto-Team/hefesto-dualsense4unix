"""Quantos jogadores a mesa tem, num lugar só, e as vagas do gadget USB, que são outra conta.

O DSU, o LED de jogador, o perfil, a tela e o estilo de luz contam por JOGADORES_NA_MESA; as
VAGAS_DO_GADGET_USB são as oito portas do `vhci_hcd.0` (12/10/2026), maiores que a mesa.
"""

from __future__ import annotations

from typing import Final

JOGADORES_NA_MESA: Final = 4

NUMEROS_DOS_JOGADORES: Final = tuple(range(1, JOGADORES_NA_MESA + 1))

VAGAS_DO_GADGET_USB: Final = 8


def e_jogador_da_mesa(numero: int) -> bool:
    """O número é um lugar da mesa (1 a JOGADORES_NA_MESA)?"""
    return 1 <= numero <= JOGADORES_NA_MESA


__all__ = [
    "JOGADORES_NA_MESA",
    "NUMEROS_DOS_JOGADORES",
    "VAGAS_DO_GADGET_USB",
    "e_jogador_da_mesa",
]
