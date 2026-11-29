"""A chave ligada diz «ligada» ao leitor de tela (A-CHAVE-LIGADA-DIZ-LIGADA-AO-LEITOR-DE-TELA-01).

Medido em 29/11/2026 em lar de mentira: com ``canal_haptica=true`` no disco, as seis chaves da
fileira da janela da extensão (``.mj-fc``) nasciam ``aria-checked="true"`` e o ``base-comum.js``
as trocava para ``false``, antes e depois do clique: ele recalculava o estado de todo
``role=switch`` só pela classe ``ligado``, e as chaves da janela acendem por ``on``
(``mj-fc``, ``mj-chave``, ``mj-bolinha``) ou ``marcada`` (``cx-liga``).

A régua mede o DOM no Chrome, com o ``base-comum.js`` da árvore:

1. a fileira, a chave do topo, a bolinha da aba e a chave do controle, desenhadas pelo gerador
   da janela, acesas e apagadas, anunciam o estado que acendem, antes e depois de virar a classe;
2. em toda página publicada, cada ``role=switch`` fica com o estado que a página declara, e o
   que acende por classe acompanha a classe ao virar;
3. a chave que acende por outro sinal fica com o ``aria-checked`` que a página declara.

MORDIDA: devolver a leitura só pela classe ``ligado`` reprova nomeando as chaves ``mj-fc``,
``mj-chave``, ``mj-bolinha`` e ``cx-liga``; apagar toda chave sem luz de classe reprova o item 3.
"""
from __future__ import annotations

import pathlib
import re
from collections.abc import Iterator
from typing import Any

import pytest

from hefesto_dualsense4unix.interface import desenho_da_experimental as d

RAIZ = pathlib.Path(__file__).resolve().parents[2]
INTERFACE = RAIZ / "src" / "hefesto_dualsense4unix" / "interface"
PAGINAS = sorted((INTERFACE / "paginas").glob("*.html"))  # (noqa-acento)
BASE_JS = (INTERFACE / "base-comum.js").read_text(encoding="utf-8")
CHROME = pathlib.Path("/usr/bin/google-chrome")
_BASE = re.compile(r'(<script id="base-comum">)(.*?)(</script>)', re.S)

LUZES = '["ligado", "on", "marcada"]'

LER = r"""() => [...document.querySelectorAll('[role=switch]')].map(e => ({
  nome: e.tagName.toLowerCase() + '.' + (e.getAttribute('class') || '').split(' ')[0],
  gesto: e.getAttribute('data-gesto') || e.getAttribute('data-hef-gesto') || '',
  aceso: @LUZES@.some(c => e.classList.contains(c)),
  anunciado: e.getAttribute('aria-checked'),
  declarado: window.__declarado ? window.__declarado.get(e) : null,
}))""".replace("@LUZES@", LUZES)

VIRAR = r"""() => { for (const e of document.querySelectorAll('[role=switch]')) {
  const acesa = @LUZES@.find(c => e.classList.contains(c));
  if (acesa) e.classList.remove(acesa);
  else e.classList.add(e.classList.contains('nj-tog') ? 'ligado'
    : e.classList.contains('cx-liga') ? 'marcada' : 'on'); } }""".replace("@LUZES@", LUZES)

GUARDA = ("<script>window.__declarado = new Map([...document.querySelectorAll('[role=switch]')]"
          ".map(e => [e, e.getAttribute('aria-checked')]));</script>")


def _opcao(id_: str, valor: bool) -> d.OpcaoDaJanela:
    return d.OpcaoDaJanela("exemplo", id_, id_.capitalize(), "ligado", valor)


def _janela_da_extensao() -> str:
    fileira = d._fileira_de_chaves(
        "Canais", [_opcao("a", True), _opcao("b", False), _opcao("c", True)])
    topo = d.chave_da_extensao_html("exemplo", True) + d.chave_da_extensao_html("exemplo", False)
    bolinhas = d._bolinha_da_aba(1, _opcao("d", True)) + d._bolinha_da_aba(2, _opcao("e", False))
    luz = {"id": "luz", "dica": "Luz"}
    controle = (d._chave_do_controle("exemplo", "ap-1", {**luz, "valor": True}, False)
                + d._chave_do_controle("exemplo", "ap-2", {**luz, "valor": False}, False))
    return f"<!doctype html><meta charset='utf-8'><body>{fileira}{topo}{bolinhas}{controle}"


def _com_a_base(html: str, embutida: bool = False) -> str:
    if embutida:
        achou = _BASE.search(html)
        assert achou, "a página não traz o `base-comum`"
        return (html[:achou.start(1)] + GUARDA + achou.group(1) + BASE_JS + achou.group(3)
                + html[achou.end(3):])
    return html + GUARDA + f"<script>{BASE_JS}</script></body>"


@pytest.fixture(scope="module")
def navegador(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Any]:
    if not CHROME.exists():
        pytest.skip("sem o Chrome do sistema: a régua não tem motor")
    from playwright.sync_api import sync_playwright

    pasta = tmp_path_factory.mktemp("chaves")
    with sync_playwright() as pw:
        nav = pw.chromium.launch(executable_path=str(CHROME), args=["--no-sandbox"])
        try:
            yield nav, pasta
        finally:
            nav.close()


Medida = tuple[list[dict[str, Any]], list[dict[str, Any]]]


def _medir(navegador: Any, nome: str, html: str) -> Medida:
    nav, pasta = navegador
    arq = pasta / nome
    arq.write_text(html, encoding="utf-8")
    pg = nav.new_page(viewport={"width": 1500, "height": 900})
    try:
        pg.goto(arq.as_uri())
        pg.wait_for_timeout(200)
        antes = pg.evaluate(LER)
        pg.evaluate(VIRAR)
        pg.wait_for_timeout(200)
        return antes, pg.evaluate(LER)
    finally:
        pg.close()


def _desacordos(lidas: list[dict[str, Any]]) -> list[str]:
    return [f"{c['nome']}[{c['gesto']}] aceso={c['aceso']} anunciado={c['anunciado']}"
            for c in lidas if c["anunciado"] != str(c["aceso"]).lower()]


def test_a_regua_viu_as_chaves_da_janela(navegador: Any) -> None:
    """Uma régua que não vê chave passa sobre tudo: a janela desenhada traz as sete famílias."""
    antes, _ = _medir(navegador, "janela.html", _com_a_base(_janela_da_extensao()))
    nomes = {c["nome"] for c in antes}
    assert {"span.mj-fc", "span.mj-chave", "i.mj-bolinha"} <= nomes, nomes
    assert len(antes) == 9 and any(c["aceso"] for c in antes) and not all(c["aceso"] for c in antes)


def test_a_chave_da_janela_da_extensao_anuncia_o_que_acende(navegador: Any) -> None:
    """Fileira, chave do topo, bolinha da aba e chave do controle: o ``aria-checked`` é o da luz."""
    antes, _ = _medir(navegador, "janela2.html", _com_a_base(_janela_da_extensao()))
    assert not _desacordos(antes), _desacordos(antes)


def test_a_chave_da_janela_anuncia_o_estado_novo_ao_virar(navegador: Any) -> None:
    """Depois de virar a classe, o anunciado vira junto (e a que estava apagada acende)."""
    antes, depois = _medir(navegador, "janela3.html", _com_a_base(_janela_da_extensao()))
    assert not _desacordos(depois), _desacordos(depois)
    assert [c["anunciado"] for c in depois] == ["false" if c["anunciado"] == "true" else "true"
                                                 for c in antes]


@pytest.mark.parametrize("arquivo", PAGINAS, ids=lambda p: p.name)
def test_toda_chave_das_paginas_publicadas_diz_o_que_a_pagina_declara(
        navegador: Any, arquivo: pathlib.Path) -> None:
    """Em toda página publicada o estado anunciado é o que a página declara, e o que acende por
    classe acompanha a classe ao virar."""
    html = _com_a_base(arquivo.read_text(encoding="utf-8"), embutida=True)
    antes, depois = _medir(navegador, arquivo.name, html)
    ruins = [f"{c['nome']}[{c['gesto']}] declarado={c['declarado']} anunciado={c['anunciado']}"
             for c in antes if c["declarado"] is not None and c["anunciado"] != c["declarado"]]
    assert not ruins, f"{arquivo.name} antes: {ruins}"
    assert not _desacordos(depois), f"{arquivo.name} depois: {_desacordos(depois)}"


def test_a_chave_sem_luz_de_classe_diz_o_que_a_pagina_declara(navegador: Any) -> None:
    """A chave que acende por outro sinal que não as classes conhecidas segue com o
    ``aria-checked`` declarado; a que não declara nada nasce ``false``; e acender por classe
    depois passa a mandar."""
    chaves = "".join(
        f'<span class="outra-luz" role="switch" data-gesto="x"{d}>{n}</span>'
        for n, d in (("a", ' aria-checked="true"'), ("b", ' aria-checked="false"'), ("c", "")))
    antes, depois = _medir(
        navegador, "declarada.html", _com_a_base(f"<!doctype html><body>{chaves}"))
    assert [c["anunciado"] for c in antes] == ["true", "false", "false"], antes
    assert not _desacordos(depois), _desacordos(depois)
