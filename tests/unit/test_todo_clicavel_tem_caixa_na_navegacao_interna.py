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
   (D-2811-A-ORDEM-SE-PEGA-E-SE-SOLTA-PELO-CONTROLE). O perfil pego fica inteiro, só com a borda
   grossa da moldura, como no desenho escolhido; cada controle (P1 a P4) segura o seu, e o controle
   que sai da mesa devolve o que segurava;
4. o duplo clique só existe onde a régua declara (o X não dá duplo clique).

FICAM FORA, declarados: o campo de texto arrastável (pede teclado, o mesmo dos campos de texto da
07 e da 10); o rótulo de cursor de ajuda (`cursor:help`: só dica, nunca ação, como os três passos
da calibração, que só mostram a etapa; D-2811-O-ROTULO-DE-AJUDA-NAO-E-BOTAO-DA-NAVEGACAO); o rótulo
de cursor comum (`cursor:default`: a página diz que ali não se clica, como a faixa do cartão aberto
da 01, que só mostra a bateria e o microfone e cujo clique não muda nada;
D-2911-O-ROTULO-QUE-A-PAGINA-DIZ-QUE-NAO-SE-CLICA-NAO-E-CAIXA); e o arrasto das caixas e das linhas
da sala do rádio (08 e mapa do rádio), que outra sprint trata.

MORDIDAS (cada uma tira UMA cura do JS e a régua tem de reprovar): sem `summary,label[for]` no
seletor (o `MAIS`); sem a regra do rótulo de caixa; sem a do cursor de ajuda; sem a do cursor
comum; sem o tipo `ordem`
do `ler()`; sem o clique que entrega o lugar novo no `soltar`; com o esmaecer do arrasto no
`pegar`; com um duplo clique novo numa página. A da seleção em Python arranca o `ORDEM` do
`Selecoes.aplicar`: o X deixa de pegar o item.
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

ISENTOS_DE_ARRASTO = (
    ".linha",  # sai com: O-ARRASTO-DA-SALA-DO-RADIO-SE-FAZ-PELO-CONTROLE-01
    ".lugar-topo",  # sai com: O-ARRASTO-DA-SALA-DO-RADIO-SE-FAZ-PELO-CONTROLE-01
)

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
      if (['help', 'default'].includes(getComputedStyle(el).cursor)) return;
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
    """D-2811-O-ROTULO-DE-AJUDA-NAO-E-BOTAO-DA-NAVEGACAO."""
    assert _passos_que_viraram_caixa(navegador, hefesto_vivo.NAV_INSTALAR) == 0


def test_morde_sem_a_regra_do_cursor_de_ajuda(navegador: Any) -> None:
    js = _com(hefesto_vivo.NAV_INSTALAR, "/^(help|default)$/", "/^(default)$/")
    assert _passos_que_viraram_caixa(navegador, js) == 3


_JS_DA_FAIXA = """() => {
  const lei = JSON.parse(window.__hefNav.ler());
  const casa = (el) => {
    const r = el.getBoundingClientRect();
    return lei.caixas.some(c => Math.abs(c.x - r.left) < 1 && Math.abs(c.y - r.top) < 1 &&
      Math.abs(c.w - r.width) < 1);
  };
  const faixa = document.querySelector('.ctl:has(> input:checked) > label.faixa');
  const aba = document.querySelector('label.aba-ctl[for="' + faixa.getAttribute('for') + '"]');
  return {cursor: getComputedStyle(faixa).cursor, faixa: casa(faixa), aba: casa(aba)};
}"""


def _faixa_do_cartao_aberto(navegador: Any, nav_js: str) -> dict[str, Any]:
    pg = _abrir(navegador, PAGINAS / "01-jogar.html")
    try:
        pg.evaluate(nav_js)
        return dict(pg.evaluate(_JS_DA_FAIXA))
    finally:
        pg.close()


def test_a_faixa_do_cartao_aberto_nao_e_caixa_e_a_aba_dele_e(navegador: Any) -> None:
    """A faixa do cartão aberto da 01 só mostra; o clique sobre a faixa não muda nada.

    D-2911-O-ROTULO-QUE-A-PAGINA-DIZ-QUE-NAO-SE-CLICA-NAO-E-CAIXA: o controle não para numa caixa
    morta; a aba do mesmo controle, que é o botão, segue caixa.
    """
    saida = _faixa_do_cartao_aberto(navegador, hefesto_vivo.NAV_INSTALAR)
    assert saida == {"cursor": "default", "faixa": False, "aba": True}, saida


def test_morde_sem_a_regra_do_cursor_comum(navegador: Any) -> None:
    js = _com(hefesto_vivo.NAV_INSTALAR, "/^(help|default)$/", "/^(help)$/")
    assert _faixa_do_cartao_aberto(navegador, js)["faixa"] is True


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
    """D-2811-A-ORDEM-SE-PEGA-E-SE-SOLTA-PELO-CONTROLE."""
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


_JS_DA_OPACIDADE = """() => {
  const lei = JSON.parse(window.__hefNav.ler());
  const caixa = lei.caixas.find(c => c.tipo === 'ordem');
  if (!caixa) return null;
  window.__hefNav.aplicar([{op: 'pegar', endereco: caixa.endereco}], []);
  const pego = Array.from(document.querySelectorAll('.ordem-vale li'))[0];
  return getComputedStyle(pego).opacity;
}"""


def _opacidade_do_pego(navegador: Any, nav_js: str) -> str | None:
    pg = _abrir(navegador, PAGINAS / "10-perfis.html")
    try:
        pg.evaluate(nav_js)
        pg.evaluate("() => { const o = document.querySelector('.ordem-vale');"
                    " if (o) o.classList.add('on'); }")
        valor = pg.evaluate(_JS_DA_OPACIDADE)
        return None if valor is None else str(valor)
    finally:
        pg.close()


def test_o_perfil_pego_fica_inteiro_so_com_a_borda_grossa(navegador: Any) -> None:
    """O desenho escolhido mostra o perfil pego com a borda grossa da moldura, sem esmaecer."""
    assert _opacidade_do_pego(navegador, hefesto_vivo.NAV_INSTALAR) == "1"


def test_morde_o_perfil_pego_esmaecido(navegador: Any) -> None:
    pega = "el.__hefOrdemAntes = Array.prototype.indexOf.call(el.parentNode.children, el);"
    js = _com(hefesto_vivo.NAV_INSTALAR, pega, pega + " el.classList.add('arrastando-este');")
    assert _opacidade_do_pego(navegador, js) == "0.45"


P3 = "aa:bb:cc:00:00:03"


def test_cada_controle_pega_e_solta_o_seu_e_quem_sai_devolve_o_que_segurava() -> None:
    caixas = [nav.Caixa("a", 0, 0, 80, 20, tipo=nav.ORDEM),
              nav.Caixa("b", 0, 40, 80, 20, tipo=nav.ORDEM),
              nav.Caixa("g", 0, 80, 80, 20, tipo=nav.LISTA_DE_GESTO)]
    sel = nav.Selecoes()
    pref = {P1: "p1", P3: "p3"}

    def aplicar(*atos: nav.Ato) -> list[dict[str, Any]]:
        return sel.aplicar(list(atos), lambda _u: caixas, pref_de=pref, popup=False)

    aplicar(nav.Ato("dedo", uniq=P1, ponto=(10, 10)), nav.Ato("dedo", uniq=P3, ponto=(10, 90)))
    assert aplicar(nav.Ato("x", uniq=P1), nav.Ato("x", uniq=P3)) == [
        {"op": "pegar", "endereco": "a"}]
    assert sel.dentro(P1) and sel.dentro(P3)
    assert aplicar(nav.Ato("passo", uniq=P3, direcao="baixo")) == [
        {"op": "marcar", "endereco": "g", "passo": 1}]
    assert sel.esquecer_quem_saiu({P1}) == [{"op": "desmarcar", "endereco": "g"}]
    assert sel.esquecer_quem_saiu(set()) == [{"op": "devolver", "endereco": "a"}]
    assert sel.esquecer_quem_saiu(set()) == []
    aplicar(nav.Ato("dedo", uniq=P1, ponto=(10, 50)))
    assert sel.esquecer_quem_saiu(set()) == [], "quem só apontava não segurava nada"


_DUPLO_CLIQUE_DECLARADO = {
    "10-perfis.html": "o duplo clique no nome renomeia (pede teclado, como os campos de texto); "
                      "no título da coluna ele aperta a seta de ordenar, que é caixa",
}


def duplos_cliques_fora(textos: dict[str, str]) -> list[str]:
    """As páginas com duplo clique que a régua não declara: o X não dá duplo clique."""
    return [f"{nome}: duplo clique fora da Navegação"
            for nome, texto in sorted(textos.items())
            if ("'dblclick'" in texto or '"dblclick"' in texto or "ondblclick" in texto)
            and nome not in _DUPLO_CLIQUE_DECLARADO]


def test_o_duplo_clique_so_onde_a_regua_declara() -> None:
    textos = {p.name: p.read_text(encoding="utf-8") for p in _paginas()}
    assert "10-perfis.html" in textos
    assert "'dblclick'" in textos["10-perfis.html"], "o duplo clique declarado sumiu da 10"
    assert not duplos_cliques_fora(textos)


def test_morde_o_duplo_clique_novo_numa_pagina() -> None:
    textos = {p.name: p.read_text(encoding="utf-8") for p in _paginas()}
    textos["06-navegacao.html"] += "<script>document.addEventListener('dblclick', f);</script>"
    assert duplos_cliques_fora(textos) == ["06-navegacao.html: duplo clique fora da Navegação"]


def test_o_controle_que_sai_da_mesa_segurando_o_perfil_o_devolve_na_pagina() -> None:
    """O `_navegar` do piloto manda à página o que a saída do controle desfaz (rádio que cai)."""
    from types import SimpleNamespace

    caixas = [nav.Caixa("a", 0, 0, 80, 20, tipo=nav.ORDEM)]
    sel = nav.Selecoes()
    sel.aplicar([nav.Ato("dedo", uniq=P3, ponto=(10, 10)), nav.Ato("x", uniq=P3)],
                lambda _u: caixas, pref_de={P3: "p3"}, popup=False)
    enviados: list[str] = []
    piloto: Any = SimpleNamespace(
        _com_molduras=True, pagina="10-perfis.html", _selecoes=sel, _js=enviados.append,
        _navegador=SimpleNamespace(atos=lambda **_k: []), _atos_pendentes=[],
        _estado_vivo=SimpleNamespace(ativa=lambda: True, toques=lambda: {}),
        _leiaute_no_ar=True)
    estado = {"navegacao": {"interna_ligada": True},
              "controllers": [{"uniq": P1, "is_primary": False, "inputs": {}}]}
    ctx: Any = SimpleNamespace(mesa=[])
    hefesto_vivo.Piloto._navegar(piloto, estado, ctx)
    assert len(enviados) == 1, enviados
    assert '{"op": "devolver", "endereco": "a"}' in enviados[0], enviados[0]
    assert not sel.dentro(P3)
