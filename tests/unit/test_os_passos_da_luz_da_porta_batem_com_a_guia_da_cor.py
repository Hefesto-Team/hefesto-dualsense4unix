"""Os passos de `plataforma.porta.luz` (cabo e rádio) batem com a guia da «Cor» de hoje.

As duas células mandam clicar num quadradinho pela cor e pela posição e conferir o `rgb` da linha
`controle.luz`. A guia é a de `a04_iluminacao.tons_da_guia` (oito casas desde 14/10/2026, sem o
ciano): a célula que diz «amarelo (o quinto)» ou cita uma cor que a guia não tem mandaria o
clique para outra casa. MORDIDAS (06/12/2026, md5 conferido): «o sexto» do amarelo trocado por
«o quinto» reprova; o `rgb` do laranja no décimo passo trocado reprova; a tabela sem o roxo
reprova.
"""
from __future__ import annotations

import pathlib
import re

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
ACERVO = RAIZ / "docs/method/2026-09-07-O-COMO-DO-MAPA-o-gesto-das-178-celulas.md"
CELULAS = ("mapa-plataforma.porta.luz-cabo", "mapa-plataforma.porta.luz-radio")
ORDINAL = {"primeiro": 1, "segundo": 2, "terceiro": 3, "quarto": 4, "quinto": 5, "sexto": 6,
           "sétimo": 7, "oitavo": 8}
RGB = r"`\[(\d+), (\d+), (\d+)\]`"


def _celula(ancora: str) -> str:
    texto = ACERVO.read_text(encoding="utf-8")
    inicio = texto.index(f"## {ancora} ")
    return texto[inicio:texto.index("\n---\n", inicio)]


def _tabela(celula: str) -> list[tuple[str, tuple[int, int, int]]]:
    ordem = re.search(r"na ordem: (.*?)\.\n", celula)
    assert ordem, "a célula perdeu a tabela «na ordem:» dos quadradinhos"
    return [(m.group(1), (int(m.group(2)), int(m.group(3)), int(m.group(4))))
            for m in re.finditer(r"(\w+)(?: do \d)? " + RGB, ordem.group(1))]


@pytest.mark.parametrize("ancora", CELULAS)
def test_a_tabela_da_celula_e_a_guia_da_cor_na_mesma_ordem(ancora: str) -> None:
    from hefesto_dualsense4unix.interface.pacotes import a04_iluminacao

    tons = [rgb for _nome, rgb in _tabela(_celula(ancora))]
    assert tons == list(a04_iluminacao.tons_da_guia()), ancora


@pytest.mark.parametrize("ancora", CELULAS)
def test_cada_clique_e_cada_rgb_dos_passos_caem_na_casa_certa(ancora: str) -> None:
    celula = _celula(ancora)
    tabela = _tabela(celula)
    posicao = {nome: i for i, (nome, _rgb) in enumerate(tabela, start=1)}
    cliques = re.findall(r"quadradinho (\w+) \(o (\w+)\)", celula)
    assert len(cliques) == 2, cliques
    for nome, ordinal in cliques:
        assert posicao.get(nome) == ORDINAL[ordinal], (ancora, nome, ordinal, posicao)
    conferido = re.search(r"\n10\. .*", celula)
    assert conferido, "a célula perdeu o décimo passo, o que confere o rgb dos dois cliques"
    rgbs = [tuple(map(int, m)) for m in re.findall(RGB, conferido.group(0))]
    assert rgbs == [dict(tabela)[nome] for nome, _ordinal in cliques], (ancora, rgbs)
