#!/usr/bin/env python3
"""A régua da largura: o desenho acompanha a janela, de borda a borda.

A janela larga de 02/12/2026 (desenho 3A) tirou a moldura escura e o teto de 1600 px: a `.janela`
das abas ocupa a janela inteira em toda largura, e no piso de 1212 px entrega o desenho inteiro.
Quem segura o piso é o zoom da janela (`folha_da_casa.tamanho_que_cabe`), não o CSS.

MORDIDA: trocar `width:100%` por `width:1180px` no `interface/topo.html`, regerar e publicar
reprova as três larguras. A história do teto de 08/09/2026:
docs/research/o-porque-dos-modulos.md, seção `test_a_janela_estica_com_teto`.
"""
from __future__ import annotations

import pathlib
import sys

import pytest

from tests.unit.pagina_pronta import abrir

RAIZ = pathlib.Path(__file__).resolve().parents[2]
INTERFACE = RAIZ / "src" / "hefesto_dualsense4unix" / "interface"
for _caminho in (str(RAIZ / "src"), str(INTERFACE)):
    if _caminho not in sys.path:
        sys.path.insert(0, _caminho)

CHROME = pathlib.Path("/usr/bin/google-chrome")
PUBLICADO = INTERFACE / "paginas"  # (noqa-acento)

PISO, MEIO, ACIMA_DO_TETO = 1212, 1450, 1932
RESPIRO = 0

O_QUE_O_MOTOR_DESENHA = """() => {
  const j = document.querySelector('.janela');
  if (!j) return {erro: 'a página não tem `.janela`'};
  const d = document.documentElement;
  return {
    largura: Math.round(j.getBoundingClientRect().width),
    rolagem_lateral: d.scrollWidth > d.clientWidth,
    // nenhuma caixa pode sair da moldura em largura nenhuma; a que corre dentro de
    // um letreiro vivo (`role="marquee"`, o dos avisos da 08 desde b7e01894d) passa
    // pela janela dele, e o letreiro mesmo segue contado
    fora_da_moldura: [...j.querySelectorAll('*')].filter(e => {
      const s = getComputedStyle(e);
      if (s.display === 'none' || s.visibility === 'hidden') return false;
      const l = e.parentElement && e.parentElement.closest('[role="marquee"]');
      if (l && l.getAnimations({subtree: true}).length > 0) return false;
      const r = e.getBoundingClientRect(), m = j.getBoundingClientRect();
      return r.width > 0 && r.height > 0 && (r.right > m.right + 1 || r.left < m.left - 1);
    }).length,
  };
}"""


def _abas() -> list[pathlib.Path]:
    import monta

    return [PUBLICADO / nome for nome in monta.as_abas_do_produto() if (PUBLICADO / nome).is_file()]


@pytest.fixture(scope="module")
def medido() -> dict:
    """Cada aba publicada, nas três larguras. Uma abertura de Chrome para todas."""
    if not CHROME.exists():
        pytest.skip("sem o Chrome do sistema — a régua não tem motor")
    import monta

    paginas = _abas()
    assert len(paginas) == len(monta.ABAS), (
        f"achei {len(paginas)} abas em {PUBLICADO} — o caminho mudou? "
        f"Uma régua de largura que mede zero página passa sobre tudo.")

    from playwright.sync_api import sync_playwright

    from hefesto_dualsense4unix.interface.folha_da_casa import seletores_escondidos

    esconde = "".join(f"{s}{{display:none}}" for s in seletores_escondidos())

    fora: dict = {}
    with sync_playwright() as pw:
        nav = pw.chromium.launch(executable_path=str(CHROME), args=["--no-sandbox"],
                                 ignore_default_args=["--hide-scrollbars"])
        try:
            for larg in (PISO, MEIO, ACIMA_DO_TETO):
                pg = nav.new_page(viewport={"width": larg, "height": 1000})
                for p in paginas:
                    abrir(pg, p.as_uri())
                    pg.add_style_tag(content=esconde)
                    fora.setdefault(p.name, {})[larg] = pg.evaluate(O_QUE_O_MOTOR_DESENHA)
                pg.close()
        finally:
            nav.close()
    return fora


DE_OUTRA_LEVA = {"07-lancadores.html"}


def _nossas(medido: dict) -> dict:
    return {n: r for n, r in medido.items() if n not in DE_OUTRA_LEVA}


def test_o_desenho_acompanha_a_janela(medido: dict) -> None:
    """Numa janela maior que o piso, o desenho cresce junto — não sobra casa."""
    parados = {n: r[MEIO]["largura"] for n, r in _nossas(medido).items()
               if r[MEIO]["largura"] != MEIO - RESPIRO}
    assert not parados, (
        f"numa janela de {MEIO}px o desenho destas abas parou antes da borda: "
        f"{parados}. É a sobra fotografada — o fundo fica "
        f"todo preto —, e o preto é a cor da casa aparecendo demais.")


def test_o_desenho_vai_ate_a_borda_na_janela_mais_larga(medido: dict) -> None:
    """Acima do teto de antes (1600 px), o desenho segue até a borda: não sobra moldura.

    Prova da D-0212-O-TOPO-CRESCE-E-A-JANELA-VAI-DE-BORDA-A-BORDA.
    """
    paradas = {n: r[ACIMA_DO_TETO]["largura"] for n, r in _nossas(medido).items()
               if r[ACIMA_DO_TETO]["largura"] != ACIMA_DO_TETO - RESPIRO}
    assert not paradas, (
        f"numa janela de {ACIMA_DO_TETO}px estas abas pararam antes da borda: "
        f"{paradas}. A janela larga de 02/12/2026 vai de borda a borda.")


def test_no_piso_a_janela_entrega_o_desenho_inteiro(medido: dict) -> None:
    """No piso de `ponte_da_tela.LARGURA_DO_DESENHO`, o desenho cabe inteiro."""
    from hefesto_dualsense4unix.interface.janela import LARGURA_DO_DESENHO

    assert LARGURA_DO_DESENHO == PISO, (
        f"o piso da janela virou {LARGURA_DO_DESENHO} e esta régua mede {PISO}")
    curtas = {n: r[PISO]["largura"] for n, r in _nossas(medido).items()
              if r[PISO]["largura"] != PISO - RESPIRO}
    assert not curtas, (
        f"no piso de {PISO}px o desenho não ficou com os {PISO - RESPIRO}px que "
        f"foram aprovados: {curtas}")


def test_nenhuma_aba_rola_de_lado_nem_perde_caixa(medido: dict) -> None:
    """Nas três larguras, em toda aba: zero rolagem lateral e zero caixa fora da moldura."""
    ruins = []
    for nome, por_larg in medido.items():
        for larg, r in por_larg.items():
            if r["rolagem_lateral"]:
                ruins.append(f"{nome} @ {larg}px: a página rola de lado")
            if r["fora_da_moldura"]:
                ruins.append(f"{nome} @ {larg}px: {r['fora_da_moldura']} caixa(s) "
                             f"fora da moldura")
    assert not ruins, "\n  ".join(["a grade não aguentou a largura:", *ruins])
