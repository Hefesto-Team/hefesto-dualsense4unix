"""A lista e o rádio sem gesto: A-NAVEGACAO-INTERNA-ALCANCA-A-LISTA-E-O-RADIO-SEM-GESTO-01.

``D-0512-A-LISTA-SEM-GESTO-TROCA-NA-HORA-PELAS-SETAS``: no Chrome sem rede, com as páginas
publicadas, cada tela por âncora e o JS de verdade (``hefesto_vivo.NAV_INSTALAR``), toda lista, todo
rádio, toda caixa de marcar e todo rótulo que embrulha um deles escondido, que o mouse alcança, é
caixa; na janela do acionador, o X entra em «De qual controle» e a seta troca na hora (o ``change``
do mouse), e na lista das teclas o X marca e a seta marca a vizinha. MORDIDAS (05/12/2026): sem
``select`` no ``NATIVOS`` reprova 1 e 2; sem ``label:not([for])``, 1 e 3; sem o ``RADIO``, 3.
"""
from __future__ import annotations

import json
import pathlib
import sys
from collections.abc import Iterator
from typing import Any

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
for _caminho in (str(RAIZ / "src"), str(RAIZ / "scripts")):
    if _caminho not in sys.path:
        sys.path.insert(0, _caminho)

import chrome_sem_rede

from hefesto_dualsense4unix.interface import navegacao_interna as nav
from tests.conftest import exigir_gi_real

exigir_gi_real("importa `interface.hefesto_vivo`, que carrega o GTK")

from hefesto_dualsense4unix.interface import hefesto_vivo

CHROME = pathlib.Path("/usr/bin/google-chrome")
PAGINAS = RAIZ / "src/hefesto_dualsense4unix/interface/paginas"
P2 = "aa:bb:cc:00:00:02"
PREF = {P2: "p2"}

FORA_DA_INTERNA = """() => {
  const lei = JSON.parse(window.__hefNav.ler());
  const casa = (el) => {
    const r = el.getBoundingClientRect();
    return lei.caixas.some(c => Math.abs(c.x - r.left) < 1 && Math.abs(c.y - r.top) < 1 &&
      Math.abs(c.w - r.width) < 1 && Math.abs(c.h - r.height) < 1);
  };
  const vivo = (el) => {
    if (el.closest('[aria-hidden="true"],[inert],[hidden]') || el.disabled) return false;
    const r = el.getBoundingClientRect();
    if (!(r.width > 0 && r.height > 0)) return false;
    if (getComputedStyle(el).visibility === 'hidden') return false;
    const topo = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    return !!topo && (el === topo || el.contains(topo) || topo.contains(el));
  };
  const fora = [];
  const todos = 'select,input[type=radio],input[type=checkbox],label';
  for (const el of document.querySelectorAll(todos)) {
    let alvo = el;
    if (el.tagName === 'LABEL') {
      const dentro = el.querySelector('input[type=radio],input[type=checkbox]');
      if (!dentro || el.hasAttribute('for') || vivo(dentro)) continue;
      if (!(el.textContent || '').trim()) continue;
      if (['help', 'default'].includes(getComputedStyle(el).cursor)) continue;
    }
    if (!vivo(alvo) || casa(alvo)) continue;
    fora.push(el.tagName.toLowerCase() + ' ' + (el.className || el.getAttribute('aria-label') ||
      (el.textContent || '').trim().slice(0, 24)));
  }
  return fora;
}"""


@pytest.fixture(scope="module")
def navegador() -> Iterator[Any]:
    if not CHROME.exists():
        pytest.skip("sem o Chrome do sistema: a régua não tem motor")
    playwright = pytest.importorskip("playwright.sync_api")
    with playwright.sync_playwright() as pw:
        nav_ = pw.chromium.launch(executable_path=str(CHROME), args=["--no-sandbox"])
        try:
            yield nav_
        finally:
            nav_.close()


def _abrir(navegador: Any, pagina: pathlib.Path, ancora: str = "") -> Any:
    destino = pagina.as_uri() + (f"#{ancora}" if ancora else "")
    pg, _ = chrome_sem_rede.abrir_sem_rede(navegador, destino, largura=1212, altura=809)
    pg.evaluate("() => { " + hefesto_vivo.NAV_INSTALAR + " }")
    return pg


def test_1_toda_lista_radio_e_rotulo_embrulhado_e_caixa(navegador: Any) -> None:
    fora: list[str] = []
    for pagina in sorted(PAGINAS.glob("*.html")):
        if 'id="base-comum"' not in pagina.read_text(encoding="utf-8"):
            continue
        pg = _abrir(navegador, pagina)
        try:
            telas = ["", *pg.evaluate(
                "() => [...document.querySelectorAll('.tela-nova')].map(t => t.id)"
                ".filter(Boolean)")]
        finally:
            pg.close()
        for tela in telas:
            pg = _abrir(navegador, pagina, tela)
            try:
                fora += [f"{pagina.name}#{tela}: {x}" for x in pg.evaluate(FORA_DA_INTERNA)]
            finally:
                pg.close()
    assert not fora, "o mouse alcança e a Interna não:\n" + "\n".join(sorted(set(fora)))


def _tique(pg: Any, sel: nav.Selecoes, atos: list[nav.Ato]) -> None:
    leiaute = json.loads(pg.evaluate("() => window.__hefNav.ler()"))
    ops = sel.aplicar(atos, lambda _u: nav.caixas_do_leiaute(leiaute, "p2"),
                      pref_de=PREF, popup=bool(leiaute.get("popup")))
    pg.evaluate("([o, m]) => window.__hefNav.aplicar(o, m)", [ops, sel.molduras(PREF, {})])


def _ir_ate(pg: Any, sel: nav.Selecoes, seletor: str) -> None:
    """Põe a seleção do P2 na caixa de ``seletor`` pelo dedo, como o touchpad faria."""
    ponto = pg.evaluate(
        "(q) => { const r = document.querySelector(q).getBoundingClientRect();"
        " return [(r.left + r.width / 2) / innerWidth, (r.top + r.height / 2) / innerHeight]; }",
        seletor)
    leiaute = json.loads(pg.evaluate("() => window.__hefNav.ler()"))
    atos = nav.no_espaco_da_pagina([nav.Ato("dedo", uniq=P2, ponto=tuple(ponto))], leiaute)
    sel.aplicar(atos, lambda _u: nav.caixas_do_leiaute(leiaute, "p2"), pref_de=PREF, popup=True)


def test_2_no_acionador_a_seta_troca_o_controle_na_hora(navegador: Any) -> None:
    """D-0512-A-LISTA-SEM-GESTO-TROCA-NA-HORA-PELAS-SETAS: o X entra e a seta troca na hora."""
    pg = _abrir(navegador, PAGINAS / "08-conexoes.html", "acionador")
    try:
        pg.evaluate("() => { window.__trocas = 0; document.querySelector("
                    "'[data-campo=\"acionador-quem\"]').addEventListener('change',"
                    " () => window.__trocas++); }")
        sel = nav.Selecoes()
        _ir_ate(pg, sel, '[data-campo="acionador-quem"]')
        assert sel.de(P2), "o dedo não pousou em «De qual controle»"
        _tique(pg, sel, [nav.Ato("x", uniq=P2), nav.Ato("passo", uniq=P2, direcao="baixo")])
        lido = pg.evaluate("() => [document.querySelector('[data-campo=\"acionador-quem\"]')"
                           ".selectedIndex, window.__trocas]")
        assert lido == [1, 1], f"a seta não trocou o controle na hora: {lido}"
    finally:
        pg.close()


def test_3_nas_teclas_o_x_marca_e_a_seta_marca_a_vizinha(navegador: Any) -> None:
    pg = _abrir(navegador, PAGINAS / "08-conexoes.html", "acionador")
    try:
        sel = nav.Selecoes()
        _ir_ate(pg, sel, '.ac-tecla:nth-of-type(2)')
        _tique(pg, sel, [nav.Ato("x", uniq=P2)])
        marcada = ("() => [...document.querySelectorAll('input[name=ac-t]')]"
                   ".findIndex(i => i.checked)")
        assert pg.evaluate(marcada) == 1, "o X não marcou a tecla"
        _tique(pg, sel, [nav.Ato("passo", uniq=P2, direcao="baixo")])
        assert pg.evaluate(marcada) == 2, "a seta não marcou a tecla vizinha"
        assert sel.dentro(P2), "a seta tirou o controle da lista das teclas"
    finally:
        pg.close()
