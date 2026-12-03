#!/usr/bin/env python3
"""TELA-TRES-01 — a altura dos dois quadros da Sistema, e CABO/RÁDIO no rótulo do chip.

A régua da via no navegador saiu em 02/12/2026: a fita «Selecionar» deixou todas as abas
(D-0212-A-BARRA-SELECIONAR-SAI-DE-TODAS-AS-ABAS), e quem morde no lugar é
`test_a2_a_barra_de_selecionar_saiu_de_todas_as_abas`.
"""
from __future__ import annotations

import pathlib
import sys

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
for _p in (str(RAIZ / "src"), str(RAIZ / "src" / "hefesto_dualsense4unix" / "interface")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

CHROME = pathlib.Path("/usr/bin/google-chrome")

pytestmark = pytest.mark.skipif(
    not CHROME.exists(), reason="sem o Chrome do sistema não há geometria a medir")


def _no_chrome(pagina: pathlib.Path, js: str, largura: int = 1600):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        nav = pw.chromium.launch(executable_path=str(CHROME), args=["--no-sandbox"])
        try:
            pg = nav.new_page(viewport={"width": largura, "height": 900})
            pg.goto(pagina.as_uri())
            pg.wait_for_timeout(250)
            return pg.evaluate(js)
        finally:
            nav.close()


def test_as_colunas_da_sistema_fecham_na_mesma_linha_e_o_registro_cresce():
    """§1 — medido no navegador, na forma de 25/09/2026 (A-09-SISTEMA-EM-TRES-

    Nota de 26/11/2026: com a linha da cura desfeita (sete linhas em 3, 2 e 2), a coluna que tem
    uma linha a mais desce uma linha; as de mesmo número seguem fechando juntas.
    """
    import onde

    r = _no_chrome(onde.pagina("09-sistema.html", publicado=True), """() => {
      const bases = s => [...document.querySelectorAll(s)].map(
        e => Math.round(e.getBoundingClientRect().bottom));
      const log = document.querySelector('.registro .log');
      const corpo = document.querySelector('.quadro.estica');
      return {colunas: bases('.avancadas > .coluna'),
              // a linha que pede ação (`.longa`) cresce com a frase, de propósito (desenho de
              // 21/10): o fundo da coluna desconta o que a frase cresceu além dos 25,5 px
              status: [...document.querySelectorAll('.status3 .col-lista')].map(c => Math.round(
                c.getBoundingClientRect().bottom - [...c.querySelectorAll('.saude.longa')].reduce(
                  (s, l) => s + Math.max(0, l.getBoundingClientRect().height - 25.5), 0))),
              linhas: [...document.querySelectorAll('.status3 .col-lista')].map(
                c => c.querySelectorAll('.saude').length),
              log: log ? Math.round(log.getBoundingClientRect().height) : null,
              fundo_log: log ? Math.round(log.getBoundingClientRect().bottom) : null,
              fundo_quadro: corpo ? Math.round(corpo.getBoundingClientRect().bottom) : null};
    }""")

    assert len(r["colunas"]) == 4, r
    assert len(set(r["colunas"])) == 1, (
        f"as quatro colunas não fecham na mesma linha: {r['colunas']}")
    assert len(r["status"]) == 3, r
    menos = min(r["linhas"])
    iguais = [b for b, n in zip(r["status"], r["linhas"], strict=True) if n == menos]
    assert max(iguais) - min(iguais) <= 1, (
        f"as colunas do Status com as mesmas linhas não fecham na mesma linha: {r}")
    for fundo, n in zip(r["status"], r["linhas"], strict=True):
        assert n - menos <= 1, r
        if n > menos:
            assert 20 <= fundo - max(iguais) <= 32, (
                f"a coluna com a linha da cura desfeita desce mais de uma linha: {r}")
    assert r["log"] and r["log"] >= 120, f"o registro encolheu: {r['log']}px"
    assert r["fundo_quadro"] - r["fundo_log"] <= 20, (
        f"sobra {r['fundo_quadro'] - r['fundo_log']}px vazios embaixo do registro — "
        "ele devia ocupar a altura que sobra")


def test_o_dono_do_texto_continua_sendo_rotulo():
    """`rotulo_do_chip` MARCA o que `rotulo` devolveu — não remonta."""
    import monta

    c = {"jogador": 2, "nome": "Galactic Purple", "via": "rádio", "pref": "p2"}
    marcado = monta.rotulo_do_chip(c)

    assert '<span class="via">rádio</span>' in marcado
    assert marcado.replace('<span class="via">rádio</span>', "rádio") == \
        monta.rotulo(c, "curta")


def test_sem_via_o_rotulo_volta_como_veio():
    """Queda silenciosa: marcar por posição fixa quebraria na ordem nova."""
    import monta

    c = {"jogador": 3, "nome": "White", "via": "", "pref": "p3"}

    assert monta.rotulo_do_chip(c) == monta.rotulo(c, "curta")
    assert 'class="via"' not in monta.rotulo_do_chip(c)
