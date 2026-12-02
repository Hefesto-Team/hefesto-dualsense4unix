"""Quantos jogadores a mesa tem, num lugar só, e as vagas do gadget USB, que são outra conta.

A mesa tem JOGADORES_NA_MESA lugares, numerados de 1 a esse teto: o DSU, o LED de jogador, o perfil,
a tela de iluminação e o estilo de luz contam por aqui e não escrevem o número. As
VAGAS_DO_GADGET_USB são as oito portas de alta velocidade do `vhci_hcd.0` e os oito `vudc` que o
broker carrega (12/10/2026): o teto de quatro pads por USB era do produto, não do kernel, e o pad
sem porta própria ficava uhid, sem par, o que faz o jogo da Sony varrer o áudio.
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
