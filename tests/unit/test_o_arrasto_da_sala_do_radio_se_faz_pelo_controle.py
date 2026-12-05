"""O arrasto da sala do rádio pelo controle: O-ARRASTO-DA-SALA-DO-RADIO-SE-FAZ-PELO-CONTROLE-01.

``D-0512-A-SALA-DO-RADIO-MUDA-PELO-PAINEL-E-PELA-ORDEM``: no Chrome sem rede, com a 08 do desenho e
o JS de verdade (``hefesto_vivo.NAV_INSTALAR``), o X na linha arrastável abre o painel «para onde»
pelo caminho do Enter (com o rádio ocupado, a linha balança), a seta escolhe o adaptador e o X o
entrega; o X na caixa do topo pega o adaptador, a seta o move, o X o solta pelo ``rd-reordenar`` e o
O o devolve sem entregar. MORDIDAS (05/12/2026): sem o ``TECLA`` no ``clicar`` reprovam 1 e 2; sem o
``data-hef-ordem`` no ``ORDEM``, 3 e 4; sem a ``entrega`` no ``soltar``, 3.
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
PAGINA = RAIZ / "mockup/08-conexoes.html"
P2, P3 = "aa:bb:cc:00:00:02", "aa:bb:cc:00:00:03"
PREF = {P2: "p2", P3: "p3"}

PREPARAR = """() => {
  const r = document.getElementById('cx8-3'); if (r) r.checked = true;
  window.__cliques = [];
  document.addEventListener('click', (ev) => {
    const b = ev.target.closest && ev.target.closest('#rd-reordenar,#rd-painel [data-destino]');
    if (b) window.__cliques.push(b.id ? b.id + ':' + b.value : 'destino:' + b.dataset.destino);
  }, true);
}"""

LER = """() => ({
  painel: (document.getElementById('rd-painel') || {}).className || '',
  tipo: (document.getElementById('rd-painel') || {dataset: {}}).dataset.tipo || '',
  recusa: document.querySelectorAll('.radio .linha.recusa').length,
  ordem: [...document.querySelectorAll('.radio .sala .lugar')].map(l => l.dataset.id).join(' '),
  cliques: window.__cliques,
})"""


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


@pytest.fixture
def pagina(navegador: Any) -> Iterator[Any]:
    pg, _ = chrome_sem_rede.abrir_sem_rede(navegador, PAGINA.as_uri(), largura=1212, altura=809)
    pg.evaluate(PREPARAR)
    pg.evaluate("() => { " + hefesto_vivo.NAV_INSTALAR + " }")
    try:
        yield pg
    finally:
        pg.close()


def _tique(pg: Any, sel: nav.Selecoes, atos: list[nav.Ato]) -> None:
    leiaute = json.loads(pg.evaluate("() => window.__hefNav.ler()"))
    ops = sel.aplicar(nav.no_espaco_da_pagina(atos, leiaute),
                      lambda u: nav.caixas_do_leiaute(leiaute, PREF[u]),
                      pref_de=PREF, popup=bool(leiaute.get("popup")))
    pg.evaluate("([o, m]) => window.__hefNav.aplicar(o, m)", [ops, sel.molduras(PREF, {})])


def _dedo(pg: Any, sel: nav.Selecoes, uniq: str, seletor: str) -> None:
    """O dedo de ``uniq`` na beira esquerda de ``seletor``, longe dos botões de dentro."""
    ponto = pg.evaluate(
        "(q) => { const el = document.querySelector(q); el.scrollIntoView({block: 'center'});"
        " const r = el.getBoundingClientRect();"
        " return [(r.left + 4) / innerWidth, (r.top + r.height / 2) / innerHeight]; }", seletor)
    _tique(pg, sel, [nav.Ato("dedo", uniq=uniq, ponto=tuple(ponto))])


LINHA = '.radio .linha[draggable="true"]'
TOPO = '.radio .sala .lugar[data-id="L1"] > .lugar-topo'


def test_1_o_x_na_linha_abre_o_painel_e_o_x_entrega_o_adaptador(pagina: Any) -> None:
    """D-0512-A-SALA-DO-RADIO-MUDA-PELO-PAINEL-E-PELA-ORDEM: a linha muda pelo painel do Enter."""
    sel = nav.Selecoes()
    _dedo(pagina, sel, P2, LINHA)
    linha = sel.de(P2)
    _tique(pagina, sel, [nav.Ato("x", uniq=P2)])
    lido = pagina.evaluate(LER)
    assert "aberto" in lido["painel"] and lido["tipo"] == "para-onde", lido
    for _ in range(4):
        _tique(pagina, sel, [nav.Ato("passo", uniq=P2, direcao="baixo")])
        if sel.de(P2) not in (linha, "|rd-fechar||#1"):
            break
    _tique(pagina, sel, [nav.Ato("x", uniq=P2)])
    assert any(c.startswith("destino:") for c in pagina.evaluate(LER)["cliques"]), (
        sel.de(P2), pagina.evaluate(LER))


def test_2_com_o_radio_ocupado_a_linha_balanca(pagina: Any) -> None:
    pagina.evaluate("() => { const e = document.querySelector("
                    "'.radio [data-campo=\"radio-ocupado\"]'); e.classList.add('apagado'); }")
    sel = nav.Selecoes()
    _dedo(pagina, sel, P3, LINHA)
    _tique(pagina, sel, [nav.Ato("x", uniq=P3)])
    lido = pagina.evaluate(LER)
    assert lido["recusa"] == 1 and "aberto" not in lido["painel"], lido


def test_3_o_x_pega_a_seta_move_e_o_x_solta_pelo_reordenar(pagina: Any) -> None:
    antes = pagina.evaluate(LER)["ordem"]
    sel = nav.Selecoes()
    _dedo(pagina, sel, P2, TOPO)
    _tique(pagina, sel, [nav.Ato("x", uniq=P2)])
    assert sel.dentro(P2), f"o X não pegou o adaptador: {sel.de(P2)!r}"
    _tique(pagina, sel, [nav.Ato("passo", uniq=P2, direcao="baixo")])
    _tique(pagina, sel, [nav.Ato("x", uniq=P2)])
    lido = pagina.evaluate(LER)
    ids = antes.split()
    nova = " ".join([ids[1], ids[0], *ids[2:]])
    assert lido["ordem"] == nova, (antes, lido)
    assert lido["cliques"] == [f"rd-reordenar:{nova}"], lido


def test_4_o_o_devolve_o_adaptador_sem_entregar(pagina: Any) -> None:
    antes = pagina.evaluate(LER)["ordem"]
    sel = nav.Selecoes()
    _dedo(pagina, sel, P3, TOPO)
    _tique(pagina, sel, [nav.Ato("x", uniq=P3)])
    _tique(pagina, sel, [nav.Ato("passo", uniq=P3, direcao="baixo")])
    assert pagina.evaluate(LER)["ordem"] != antes, "a seta não moveu o adaptador pego"
    _tique(pagina, sel, [nav.Ato("o", uniq=P3)])
    lido = pagina.evaluate(LER)
    assert lido["ordem"] == antes and lido["cliques"] == [], lido
