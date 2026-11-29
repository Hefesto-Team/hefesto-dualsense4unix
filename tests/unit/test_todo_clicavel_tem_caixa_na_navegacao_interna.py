"""A Navegação Interna alcança todo botão de toda página publicada.

A-NAVEGACAO-INTERNA-ALCANCA-TODO-BOTAO-DA-PAGINA-01. O controle anda pela janela por CAIXAS (o que
`__hefNav.ler()` mede) e aciona a selecionada com o X. A régua mede, no Chrome, as páginas
PUBLICADAS (`interface/paginas/`) com o JS de verdade (`hefesto_vivo.NAV_INSTALAR`), em cada estado
em que a página mostra mais botões (parada, cada tela por âncora, cada confirmação que um
`input.abre-conf` abre):

1. todo `<summary>` visível é caixa (o «+ Gesto» da 06);
2. todo `<label for>` de caixa de marcar ou de rádio, com nome, é caixa quando o alvo não é (o alvo
   escondido: «Voltar ao padrão» e «Cancelar» da 06, as sete abas da janela da extensão e os dois
   títulos dobráveis da 07, os títulos das seções da 08);
3. todo item arrastável de uma ordem (`li[draggable]`, o «Qual vale primeiro» da 10) é caixa do
   tipo `ordem`: o X pega, as setas movem, o X solta e entrega o lugar novo como o fim do arrasto,
   e o O (ou o dedo em outra caixa) devolve o item ao lugar de antes
   (D-2811-A-ORDEM-SE-PEGA-E-SE-SOLTA-PELO-CONTROLE).

FICAM FORA, declarados: o campo de texto arrastável (pede teclado, o mesmo dos campos de texto da
07 e da 10); o rótulo de cursor de ajuda (`cursor:help`: só dica, nunca ação, como os três passos
da calibração, que só mostram a etapa; D-2811-O-ROTULO-DE-AJUDA-NAO-E-BOTAO-DA-NAVEGACAO); e o
arrasto das caixas e das linhas da sala do rádio (08 e mapa do rádio), que outra sprint trata.

MORDIDAS (cada uma tira UMA cura do JS e a régua tem de reprovar): sem `summary,label[for]` no
seletor (o `MAIS`); sem a regra do rótulo de caixa; sem a do cursor de ajuda; sem o tipo `ordem`
do `ler()`; sem o clique que entrega o lugar novo no `soltar`. A da seleção em Python arranca o
`ORDEM` do `Selecoes.aplicar`: o X deixa de pegar o item.
"""

from __future__ import annotations

import json
import pathlib
import sys
from collections.abc import Iterator
from typing import Any

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
INTERFACE = RAIZ / "src" / "hefesto_dualsense4unix" / "interface"
for _caminho in (str(RAIZ / "src"), str(RAIZ / "scripts")):
    if _caminho not in sys.path:
        sys.path.insert(0, _caminho)

import chrome_sem_rede

from hefesto_dualsense4unix.interface import navegacao_interna as nav
from tests.conftest import exigir_gi_real

exigir_gi_real("importa `interface.hefesto_vivo`, que carrega o GTK")

from hefesto_dualsense4unix.interface import hefesto_vivo

CHROME = pathlib.Path("/usr/bin/google-chrome")
PAGINAS = INTERFACE / "paginas"  # (noqa-acento)
LARGURA, ALTURA = 1212, 809

ISENTOS_DE_ARRASTO = (".linha", ".lugar-topo")

_JS_DO_ESTADO = """(isentos) => {
  const lei = JSON.parse(window.__hefNav.ler());
  const casa = (el) => {
    const r = el.getBoundingClientRect();
    return lei.caixas.find(c => Math.abs(c.x - r.left) < 1 && Math.abs(c.y - r.top) < 1 &&
      Math.abs(c.w - r.width) < 1 && Math.abs(c.h - r.height) < 1);
  };
  const vivo = (el) => {
    if (el.closest('[aria-hidden="true"],[inert],[hidden]')) return false;
    const r = el.getBoundingClientRect();
    if (!(r.width > 0 && r.height > 0)) return false;
    if (getComputedStyle(el).visibility === 'hidden') return false;
    const topo = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    return !!topo && (el === topo || el.contains(topo) || topo.contains(el));
  };
  const todos = Array.from(document.querySelectorAll('summary,label[for],[draggable="true"]'));
  const saida = [];
  todos.forEach((el, i) => {
    if (!vivo(el)) return;
    const nome = (el.textContent || '').trim().replace(/\\s+/g, ' ').slice(0, 30) ||
      el.getAttribute('aria-label') || el.className;
    let classe = '', alcancada = false;
    if (el.tagName === 'SUMMARY') {
      classe = 'summary';
      alcancada = !!casa(el);
    } else if (el.tagName === 'LABEL') {
      const alvo = document.getElementById(el.getAttribute('for') || '');
      if (!alvo || alvo.tagName !== 'INPUT' || !['checkbox', 'radio'].includes(alvo.type)) return;
      if (!(el.textContent || '').trim() && !el.getAttribute('aria-label')) return;
      if (getComputedStyle(el).cursor === 'help') return;
      classe = 'label';
      alcancada = !!casa(el) || (vivo(alvo) && !!casa(alvo));
    } else {
      if (el.tagName === 'INPUT' && (el.type === 'text' || el.type === 'search')) return;
      if (isentos.some(q => el.matches(q))) return;
      classe = el.tagName === 'LI' ? 'ordem' : 'arrasto';
      const c = casa(el);
      alcancada = !!c && (classe !== 'ordem' || c.tipo === 'ordem');
    }
    saida.push({i, classe, nome, alcancada});
  });
  return saida;
}"""

_JS_DAS_ABRE_CONF = """() => document.querySelectorAll('input.abre-conf').length"""


def _paginas() -> list[pathlib.Path]:
    return sorted(
        p for p in PAGINAS.glob("*.html")
        if 'id="base-comum"' in p.read_text(encoding="utf-8"))


def _abrir(navegador: Any, arquivo: pathlib.Path, ancora: str = "") -> Any:
    destino = arquivo.as_uri() + (f"#{ancora}" if ancora else "")
    pg, _ = chrome_sem_rede.abrir_sem_rede(navegador, destino, largura=LARGURA, altura=ALTURA)
    return pg


def _estado(pg: Any, nav_js: str) -> list[dict[str, Any]]:
    pg.evaluate(nav_js)
    return list(pg.evaluate(_JS_DO_ESTADO, list(ISENTOS_DE_ARRASTO)))


def medir_pagina(navegador: Any, arquivo: pathlib.Path, nav_js: str) -> list[str]:
    """Os botões que o mouse alcança e a Navegação não, por estado da página: uma linha cada."""
    vistos: dict[int, dict[str, Any]] = {}

    def somar(achados: list[dict[str, Any]]) -> None:
        for a in achados:
            ficha = vistos.setdefault(a["i"], {**a, "alcancada": False})
            ficha["alcancada"] = ficha["alcancada"] or a["alcancada"]

    pg = _abrir(navegador, arquivo)
    try:
        somar(_estado(pg, nav_js))
        telas = pg.evaluate(
            "() => Array.from(document.querySelectorAll('.tela-nova'))"
            ".map(t => t.id).filter(Boolean)")
        n_confs = int(pg.evaluate(_JS_DAS_ABRE_CONF))
    finally:
        pg.close()
    for tela in telas:
        pg = _abrir(navegador, arquivo, tela)
        try:
            somar(_estado(pg, nav_js))
        finally:
            pg.close()
    for k in range(n_confs):
        pg = _abrir(navegador, arquivo)
        try:
            pg.evaluate(f"() => document.querySelectorAll('input.abre-conf')[{k}].click()")
            somar(_estado(pg, nav_js))
        finally:
            pg.close()
    return [f"{arquivo.name}: {f['classe']} «{f['nome']}» fora da Navegação"
            for f in vistos.values() if not f["alcancada"]]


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


@pytest.fixture(scope="module")
def medidas(navegador: Any) -> dict[str, list[str]]:
    return {p.name: medir_pagina(navegador, p, hefesto_vivo.NAV_INSTALAR) for p in _paginas()}


def test_as_paginas_publicadas_estao_na_medida(medidas: dict[str, list[str]]) -> None:
    for nome in ("06-navegacao.html", "07-lancadores.html", "10-perfis.html"):
        assert nome in medidas, f"a régua deixou de medir {nome}"


def test_todo_clicavel_tem_caixa_na_navegacao_interna(medidas: dict[str, list[str]]) -> None:
    achados = [linha for linhas in medidas.values() for linha in linhas]
    assert not achados, "\n".join(achados)


def _com(texto: str, velho: str, novo: str) -> str:
    assert texto.count(velho) == 1, f"o JS da Navegação perdeu o trecho {velho!r}"
    return texto.replace(velho, novo)


def test_morde_sem_summary_e_label_no_seletor(navegador: Any) -> None:
    js = _com(hefesto_vivo.NAV_INSTALAR, "const MAIS = 'summary,label[for]';",
              "const MAIS = 'x-nunca';")
    achados = medir_pagina(navegador, PAGINAS / "06-navegacao.html", js)
    assert any("summary" in a for a in achados), achados
    assert any("label" in a for a in achados), achados


def test_morde_sem_a_regra_do_rotulo_de_caixa(navegador: Any) -> None:
    js = _com(hefesto_vivo.NAV_INSTALAR,
              "if(el.tagName !== 'LABEL' || el.matches(DADOS)) return true;",
              "if(el.tagName !== 'LABEL' || el.matches(DADOS)) return true; return false;")
    achados = medir_pagina(navegador, PAGINAS / "07-lancadores.html", js)
    assert any("label" in a for a in achados), achados


def test_morde_sem_o_tipo_ordem_do_ler(navegador: Any) -> None:
    js = _com(hefesto_vivo.NAV_INSTALAR,
              "c.el.matches('li[draggable=\"true\"]') ? 'ordem' : ''", "''")
    achados = medir_pagina(navegador, PAGINAS / "10-perfis.html", js)
    assert any("ordem" in a for a in achados), achados


_JS_DOS_PASSOS = """() => {
  const lei = JSON.parse(window.__hefNav.ler());
  return Array.from(document.querySelectorAll('label.passo')).filter(el => {
    const r = el.getBoundingClientRect();
    return lei.caixas.some(c => Math.abs(c.x - r.left) < 1 && Math.abs(c.y - r.top) < 1);
  }).length;
}"""


def _passos_que_viraram_caixa(navegador: Any, nav_js: str) -> int:
    pg = _abrir(navegador, PAGINAS / "calibrar-sensores.html")
    try:
        pg.evaluate(nav_js)
        return int(pg.evaluate(_JS_DOS_PASSOS))
    finally:
        pg.close()


def test_o_rotulo_de_ajuda_nao_vira_caixa(navegador: Any) -> None:
    assert _passos_que_viraram_caixa(navegador, hefesto_vivo.NAV_INSTALAR) == 0


def test_morde_sem_a_regra_do_cursor_de_ajuda(navegador: Any) -> None:
    js = _com(hefesto_vivo.NAV_INSTALAR,
              "    if(getComputedStyle(el).cursor === 'help') return false;\n", "")
    assert _passos_que_viraram_caixa(navegador, js) == 3


_JS_DA_ORDEM = """async (ops) => {
  const lis = () => Array.from(document.querySelectorAll('.ordem-vale li'));
  const nomes = () => lis().map(l => l.dataset.hefPerfil);
  const li0 = lis()[0];
  const entregas = [];
  document.addEventListener('click', ev => {
    const li = ev.target.closest && ev.target.closest('.ordem-vale li');
    if (li) entregas.push([li.dataset.hefPerfil, li.dataset.posNova || '']);
  }, true);
  const lei = JSON.parse(window.__hefNav.ler());
  const caixa = lei.caixas.find(c => c.tipo === 'ordem');
  if (!caixa) return {sem_caixa: true};
  const antes = nomes();
  const passos = [];
  for (const op of ops) {
    window.__hefNav.aplicar([{...op, endereco: caixa.endereco}], []);
    passos.push([op.op, nomes(), lis().map(l => l.querySelector('.pos').textContent)]);
  }
  return {antes, passos, entregas, primeiro: li0.dataset.hefPerfil};
}"""


def _roteiro_da_ordem(navegador: Any, nav_js: str, ops: list[dict[str, Any]]) -> dict[str, Any]:
    pg = _abrir(navegador, PAGINAS / "10-perfis.html")
    try:
        pg.evaluate(nav_js)
        pg.evaluate("() => { const o = document.querySelector('.ordem-vale');"
                    " if (o) o.classList.add('on'); }")
        return dict(pg.evaluate(_JS_DA_ORDEM, ops))
    finally:
        pg.close()


def test_o_x_pega_a_seta_move_e_o_x_solta_e_entrega_o_lugar_novo(navegador: Any) -> None:
    ops: list[dict[str, Any]] = [
        {"op": "pegar"}, {"op": "mover", "passo": 1}, {"op": "soltar"}]
    saida = _roteiro_da_ordem(navegador, hefesto_vivo.NAV_INSTALAR, ops)
    assert not saida.get("sem_caixa"), "o item de «Qual vale primeiro» deixou de ser caixa"
    antes = saida["antes"]
    assert len(antes) >= 2, antes
    movida = saida["passos"][1]
    assert movida[1][:2] == [antes[1], antes[0]], saida
    assert movida[2][:2] == ["1", "2"], saida
    assert saida["entregas"] == [[antes[0], "2"]], saida


def test_o_o_devolve_o_item_ao_lugar_de_antes_sem_entregar(navegador: Any) -> None:
    ops: list[dict[str, Any]] = [{"op": "pegar"}, {"op": "mover", "passo": 1}, {"op": "devolver"}]
    saida = _roteiro_da_ordem(navegador, hefesto_vivo.NAV_INSTALAR, ops)
    assert saida["passos"][2][1] == saida["antes"], saida
    assert saida["entregas"] == [], saida


def test_morde_sem_o_clique_que_entrega_o_lugar_novo(navegador: Any) -> None:
    fim = "              }\n            }\n          }\n"
    js = _com(hefesto_vivo.NAV_INSTALAR, "                el.click();\n" + fim, fim)
    ops: list[dict[str, Any]] = [
        {"op": "pegar"}, {"op": "mover", "passo": 1}, {"op": "soltar"}]
    saida = _roteiro_da_ordem(navegador, js, ops)
    assert saida["entregas"] == [], "a mordida não tirou a entrega do lugar novo"


P1 = "aa:bb:cc:00:00:01"


def _aplicar(sel: nav.Selecoes, caixas: list[nav.Caixa], *atos: nav.Ato) -> list[dict[str, Any]]:
    return sel.aplicar(list(atos), lambda _u: caixas, pref_de={P1: "p1"}, popup=False)


def test_na_ordem_o_x_pega_a_seta_move_e_o_x_solta() -> None:
    caixas = [nav.Caixa("a", 0, 0, 80, 20, tipo=nav.ORDEM),
              nav.Caixa("b", 0, 40, 80, 20, tipo=nav.ORDEM)]
    sel = nav.Selecoes()
    _aplicar(sel, caixas, nav.Ato("passo", uniq=P1, direcao="cima"))
    assert _aplicar(sel, caixas, nav.Ato("x", uniq=P1)) == [{"op": "pegar", "endereco": "a"}]
    assert sel.dentro(P1)
    assert _aplicar(sel, caixas, nav.Ato("passo", uniq=P1, direcao="baixo")) == [
        {"op": "mover", "endereco": "a", "passo": 1}]
    assert _aplicar(sel, caixas, nav.Ato("passo", uniq=P1, direcao="direita")) == []
    assert _aplicar(sel, caixas, nav.Ato("x", uniq=P1)) == [{"op": "soltar", "endereco": "a"}]
    assert not sel.dentro(P1)


def test_na_ordem_o_o_e_o_dedo_em_outra_caixa_devolvem_o_item() -> None:
    caixas = [nav.Caixa("a", 0, 0, 80, 20, tipo=nav.ORDEM),
              nav.Caixa("b", 0, 40, 80, 20, tipo=nav.ORDEM)]
    sel = nav.Selecoes()
    _aplicar(sel, caixas, nav.Ato("passo", uniq=P1, direcao="cima"))
    _aplicar(sel, caixas, nav.Ato("x", uniq=P1))
    assert _aplicar(sel, caixas, nav.Ato("o", uniq=P1)) == [{"op": "devolver", "endereco": "a"}]
    _aplicar(sel, caixas, nav.Ato("x", uniq=P1))
    ops = _aplicar(sel, caixas, nav.Ato("dedo", uniq=P1, ponto=(10, 50)))
    assert ops == [{"op": "devolver", "endereco": "a"}]
    assert sel.de(P1) == "b"


def test_morde_a_ordem_sem_o_tipo_na_selecao() -> None:
    caixas = [nav.Caixa("a", 0, 0, 80, 20, tipo="")]
    sel = nav.Selecoes()
    _aplicar(sel, caixas, nav.Ato("passo", uniq=P1, direcao="cima"))
    ops = _aplicar(sel, caixas, nav.Ato("x", uniq=P1))
    assert ops != [{"op": "pegar", "endereco": "a"}], ops
    assert json.dumps(ops).count("clicar") == 1
