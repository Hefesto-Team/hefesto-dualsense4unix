"""A fileira das dicas da 08 tem os quatro lugares dos jogadores; o lugar vazio, o nome no centro.

Com menos dicas que ``CARTOES_VISIVEIS``, o ``html_das_dicas`` completa a fileira com as
conferências certas e, faltando, com o lugar vago; o nome do lugar sem controle fica no centro.
Tudo de mentira: a página num WebKit fora da tela, com o pintor do piloto, nas duas larguras
(a fileira de quatro colunas e a de duas).

MORDIDAS (01/12/2026, md5 conferido): sem o ``_os_lugares_livres``, reprovam a contagem e o
alinhamento; sem o ``justify-content:center`` do ``.gc-item.off`` e da ``.gc-cabeca`` dele,
reprova o centro do nome.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import dicas_da_conexao as dicas
from hefesto_dualsense4unix.interface import onde
from hefesto_dualsense4unix.interface.conexoes import html_das_dicas
from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08
from tests.conftest import skip_sem_gi_real
from tests.unit.test_a_conexoes_cabe_na_tela import (  # noqa: F401
    _no_webkit,
    _pintar_as_dicas,
    um_webview_por_modulo,
)

RAIZ = Path(__file__).resolve().parents[2]
DESENHO = RAIZ / "mockup" / "08-conexoes.html"
PUBLICADA = onde.pagina("08-conexoes.html", publicado=True)
TAMANHOS = ((1280, 860), (940, 809))
CERTOS = ("Suporte ao controle", "Pareamentos salvos")


def _painel(n: int, certos: tuple[str, ...]) -> Any:
    acao = dicas.Acao(dicas.MAPA, dicas.ROTULO_VER_NO_MAPA, href=dicas.PAGINA_DO_MAPA)
    return dicas.montar([dicas.Dica(chave=f"d{i}", icone=dicas.ICONE_AJUDA, titulo=f"Dica {i}",
                                    nivel=dicas.AJUSTE, acao=acao) for i in range(n)], certos)


@pytest.mark.parametrize("n", [1, 2, 3, 4, 5])
@pytest.mark.parametrize("certos", [(), CERTOS[:1], CERTOS])
def test_a_fileira_tem_sempre_os_quatro_lugares(n: int, certos: tuple[str, ...]) -> None:
    html = html_das_dicas(_painel(n, certos))
    vistas = min(n, dicas.CARTOES_VISIVEIS)
    livres = dicas.CARTOES_VISIVEIS - vistas
    assert html.count('<section class="cartao-dica') == vistas, html
    assert html.count('class="cartao-certo"') == min(livres, len(certos)), html
    assert html.count('class="cartao-vago"') == livres - min(livres, len(certos)), html
    for certo in certos[:livres]:
        assert f"<h4>{certo}</h4>" in html, f"o certo «{certo}» não ocupou o lugar livre"


def test_sem_dica_segue_o_tudo_certo_sem_lugares() -> None:
    html = html_das_dicas(_painel(0, CERTOS))
    assert "nada-a-mudar" in html and "cartao-certo" not in html and "cartao-vago" not in html


_LER = r"""(function(){
const r = e => { const b = e.getBoundingClientRect();
  return {l: b.left, r: b.right, t: b.top, b: b.bottom}; };
const fileira = [...document.querySelectorAll('.dicas-fileira > *')].map(r);
const grade = [...document.querySelectorAll('.gc .gc-item[data-controle]')]
  .filter(e => e.getBoundingClientRect().width > 0).map(r);
const vazios = [...document.querySelectorAll('.gc .gc-item.off')].map(e => {
  const n = e.querySelector('.gc-nome');
  return {cartao: r(e), nome: n ? r(n) : null, controle: e.dataset.controle};
});
return JSON.stringify({fileira, grade, vazios});
})()"""


def _medir(pagina: Path, certos: tuple[str, ...], tamanho: tuple[int, int]) -> dict[str, Any]:
    lidas = _no_webkit(pagina, tamanho, [
        _pintar_as_dicas(html_das_dicas(_painel(3, certos), a08.icone_da_dica)), _LER])
    leitura = lidas[1]
    assert isinstance(leitura, dict), leitura
    return leitura


def _defeitos(leitura: dict[str, Any]) -> list[str]:
    defeitos = []
    fileira, grade = leitura["fileira"], leitura["grade"]
    if len(fileira) != len(grade[:4]) or len(fileira) != dicas.CARTOES_VISIVEIS:
        defeitos.append(f"a fileira tem {len(fileira)} lugares; a grade, {len(grade)}")
    for i, (d, g) in enumerate(zip(fileira, grade[:4], strict=False)):
        if abs(d["l"] - g["l"]) > 1 or abs(d["r"] - g["r"]) > 1:
            defeitos.append(f"o lugar {i + 1} da fileira ({d['l']:.0f}-{d['r']:.0f}) não está "
                            f"sobre o jogador {i + 1} ({g['l']:.0f}-{g['r']:.0f})")
    if not leitura["vazios"]:
        defeitos.append("o desenho perdeu o lugar sem controle")
    for v in leitura["vazios"]:
        c, n = v["cartao"], v["nome"]
        dx = (n["l"] + n["r"]) / 2 - (c["l"] + c["r"]) / 2
        dy = (n["t"] + n["b"]) / 2 - (c["t"] + c["b"]) / 2
        if abs(dx) > 2 or abs(dy) > 2:
            defeitos.append(f"{v['controle']}: o nome está {dx:.0f}px, {dy:.0f}px fora do centro")
    return defeitos


@skip_sem_gi_real
@pytest.mark.parametrize("tamanho", TAMANHOS)
@pytest.mark.parametrize("certos", [CERTOS[:1], ()])
def test_tres_dicas_ocupam_as_quatro_colunas_e_o_vazio_centra_no_desenho(
        certos: tuple[str, ...], tamanho: tuple[int, int]) -> None:
    defeitos = _defeitos(_medir(DESENHO, certos, tamanho))
    assert defeitos == [], "\n".join(defeitos) + "\n" + json.dumps([certos, tamanho])


@skip_sem_gi_real
@pytest.mark.parametrize("tamanho", TAMANHOS)
def test_tres_dicas_ocupam_as_quatro_colunas_e_o_vazio_centra_na_pagina_publicada(
        tamanho: tuple[int, int]) -> None:
    if ".cartao-vago" not in PUBLICADA.read_text(encoding="utf-8"):
        pytest.skip("o publicado da 08 ainda é o de antes; o `--publicar` é da costura")
    defeitos = _defeitos(_medir(PUBLICADA, CERTOS[:1], tamanho))
    assert defeitos == [], "\n".join(defeitos)
