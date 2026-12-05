"""A seleção rola a lista até a caixa (A-SELECAO-DO-CONTROLE-ROLA-A-LISTA-ATE-A-CAIXA-01).

``D-0512-A-LISTA-ROLA-O-MINIMO-ATE-A-CAIXA``: no Chrome sem rede, com o JS de verdade
(``hefesto_vivo.NAV_INSTALAR``) e a seleção de verdade (``navegacao_interna.Selecoes``), numa página
com uma lista de 40 jogos que rola (a forma da ``.jg-lista`` da 07, a regra é uma só para toda
página): o passo do P1 chega ao 40º com a caixa inteira à vista, a moldura cai dentro da lista, a
do P3 que ficou fora some sem perder a seleção, e o dedo sobre o botão de baixo não escolhe jogo
escondido. MORDIDAS (05/12/2026): sem o ``rolar_ate`` reprovam 1 e 2; sem o ``a_parte_vista`` na
moldura reprova 2; sem o ``aparece`` no ``sob_o_dedo`` reprova 3.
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
P1, P3 = "aa:bb:cc:00:00:01", "aa:bb:cc:00:00:03"
PREF = {P1: "p1", P3: "p3"}
COR = {P1: "#d7263d", P3: "#3a7bd5"}

PAGINA = """<!doctype html><html><head><meta charset="utf-8"><style>
body{margin:0;font:14px sans-serif;background:#1a1b24;color:#eee}
.topo{height:60px;display:flex;gap:8px;align-items:center;padding:0 16px}
.corpo{display:flex;gap:16px;padding:16px}
.jg-lista{display:grid;grid-auto-rows:36px;width:420px;max-height:230px;overflow-y:auto}
.jg-lista button{margin:0;height:36px}
.vizinho{display:grid;gap:8px;width:200px}
.baixo{margin:0 16px;height:40px;width:420px}
</style></head><body>
<div class="topo"><button data-gesto="voltar">Voltar</button></div>
<div class="corpo"><div class="jg-lista">JOGOS</div>
<div class="vizinho"><button data-gesto="vizinho" data-v="1">Um</button>
<button data-gesto="vizinho" data-v="2">Dois</button></div></div>
<button class="baixo" data-gesto="embaixo">Embaixo</button>
</body></html>"""

LER_O_JOGO = """(v) => {
  const el = document.querySelector('[data-gesto="jogo"][data-v="' + v + '"]');
  const r = el.getBoundingClientRect();
  const topo = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  const l = document.querySelector('.jg-lista').getBoundingClientRect();
  const m = [...document.querySelectorAll('.hef-nav-moldura')].map(q => {
    const b = q.getBoundingClientRect();
    return {p: q.textContent, top: b.top, bottom: b.bottom};
  });
  return {inteira: topo === el && r.top >= l.top - 0.5 && r.bottom <= l.bottom + 0.5,
          lista: {top: l.top, bottom: l.bottom}, molduras: m};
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


@pytest.fixture
def pagina(navegador: Any, tmp_path: pathlib.Path) -> Iterator[Any]:
    jogos = "".join(f'<button data-gesto="jogo" data-v="{n}">Jogo {n}</button>'
                    for n in range(1, 41))
    arq = tmp_path / "lista.html"
    arq.write_text(PAGINA.replace("JOGOS", jogos), encoding="utf-8")
    pg, _ = chrome_sem_rede.abrir_sem_rede(navegador, arq.as_uri(), largura=1212, altura=809)
    pg.evaluate("() => { " + hefesto_vivo.NAV_INSTALAR + " }")
    try:
        yield pg
    finally:
        pg.close()


def _tique(pg: Any, sel: nav.Selecoes, atos: list[nav.Ato]) -> None:
    leiaute = json.loads(pg.evaluate("() => window.__hefNav.ler()"))
    ops = sel.aplicar(nav.no_espaco_da_pagina(atos, leiaute),
                      lambda uniq: nav.caixas_do_leiaute(leiaute, PREF[uniq]),
                      pref_de=PREF, popup=False)
    molduras = sel.molduras(PREF, COR)
    pg.evaluate("([o, m]) => window.__hefNav.aplicar(o, m)", [ops, molduras])


def _jogo(sel: nav.Selecoes, uniq: str) -> int:
    partes = sel.de(uniq).split("#")[0].split("|")
    return int(partes[3]) if len(partes) > 3 and partes[1] == "jogo" and partes[3] else 0


def _ate_o_jogo(pg: Any, sel: nav.Selecoes, uniq: str, alvo: int) -> list[int]:
    fora: list[int] = []
    for _ in range(60):
        _tique(pg, sel, [nav.Ato("passo", uniq=uniq, direcao="baixo")])
        n = _jogo(sel, uniq)
        if n and not pg.evaluate(LER_O_JOGO, n)["inteira"]:
            fora.append(n)
        if n >= alvo:
            break
    return fora


def test_1_o_passo_do_p1_chega_ao_40_com_a_caixa_sempre_inteira(pagina: Any) -> None:
    """D-0512-A-LISTA-ROLA-O-MINIMO-ATE-A-CAIXA: a lista rola o mínimo até a caixa de quem andou."""
    sel = nav.Selecoes()
    fora = _ate_o_jogo(pagina, sel, P1, 40)
    assert _jogo(sel, P1) == 40, f"o passo não chegou ao fim da lista: {sel.de(P1)}"
    assert fora == [], f"a caixa ficou fora da vista nos jogos {fora}"


def test_2_a_moldura_cai_na_lista_e_a_do_p3_fora_da_vista_some(pagina: Any) -> None:
    sel = nav.Selecoes()
    _ate_o_jogo(pagina, sel, P3, 1)
    assert _jogo(sel, P3) == 1
    _ate_o_jogo(pagina, sel, P1, 30)
    lido = pagina.evaluate(LER_O_JOGO, 30)
    lista = lido["lista"]
    pis = {m["p"]: m for m in lido["molduras"]}
    assert set(pis) == {"P1"}, f"a moldura do P3 fora da vista não sumiu: {lido['molduras']}"
    assert lista["top"] - 3 <= pis["P1"]["top"] and pis["P1"]["bottom"] <= lista["bottom"] + 3
    assert _jogo(sel, P3) == 1, "o P3 perdeu a seleção que ficou fora da vista"


def test_3_o_dedo_sobre_o_botao_de_baixo_nao_escolhe_jogo_escondido(pagina: Any) -> None:
    sel = nav.Selecoes()
    caixa = pagina.evaluate(
        "() => { const r = document.querySelector('.baixo').getBoundingClientRect();"
        " return [(r.left + r.width / 2) / innerWidth, (r.top + 8) / innerHeight]; }")
    _tique(pagina, sel, [nav.Ato("dedo", uniq=P1, ponto=(caixa[0], caixa[1]))])
    assert sel.de(P1).split("|")[1] == "embaixo", f"o dedo escolheu {sel.de(P1)!r}"


def test_4_de_fora_da_lista_o_passo_nao_pula_para_um_jogo_escondido() -> None:
    lista = [nav.Caixa("jogo|1", 0, 0, 100, 36, vista=(0, 0, 100, 36), rolo="r1"),
             nav.Caixa("jogo|9", 0, 288, 100, 36, vista=(0, 230, 100, 0), rolo="r1"),
             nav.Caixa("embaixo", 0, 300, 100, 40)]
    assert nav.vizinho(lista, 2, "cima") == 0, "de fora, o jogo escondido ganhou do que aparece"
    assert nav.vizinho(lista, 0, "baixo") == 1, "de dentro da lista, o passo não entrou no jogo 9"
