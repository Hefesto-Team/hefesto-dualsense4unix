"""O brilho do acionador aparece no WebKit: O-BRILHO-DO-ACIONADOR-APARECE-NO-WEBKIT-01.

``D-0512-A-PECA-DO-ACIONADOR-ACENDE-PELO-PREENCHIMENTO``: na janela «Usar como botões de», a peça
do DualSense que já recebe uma tecla se pinta com o preenchimento de ``COR_DO_VISTO`` (a cor da
janela que testa o controle), o PS pelo glifo, e nenhum dos três modelos usa o ``drop-shadow``,
que o WebKitGTK não pinta. No Chrome sem rede, a 08 do desenho mostra a peça pintada; no WebKit,
só a tecla marcada aparece acesa. MORDIDAS (05/12/2026): com o ``_BRILHO_DO_DESTINO`` de volta no
DualSense reprovam 1 e 3; sem a ``pintura_dos_vistos`` no ``css_do_brilho``, 1 e 2; com o
``.ac-tecla.sel`` de volta no CSS e na lista, 5.
"""
from __future__ import annotations

import json
import pathlib
import re
import sys
from collections.abc import Iterator
from typing import Any

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
for _caminho in (str(RAIZ / "src"), str(RAIZ / "scripts")):
    if _caminho not in sys.path:
        sys.path.insert(0, _caminho)

import chrome_sem_rede

from tests.conftest import exigir_gi_real

exigir_gi_real("importa `interface.pacotes.a08_conexoes`, que carrega o GTK")

from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08

CHROME = pathlib.Path("/usr/bin/google-chrome")
PAGINA = RAIZ / "mockup/08-conexoes.html"


def _rascunho(*botoes: str) -> Any:
    return a08._Rascunho(alvo="aa:bb:cc:00:00:a1", chave="a1", nome="Acionador",
                         controle="aabbcc000001",
                         teclas=[[30 + n, f"Tecla {n + 1}", b] for n, b in enumerate(botoes)])


def _cor(declaracao: str) -> str:
    achado = re.search(r"#[0-9a-f]{6}", declaracao)
    assert achado, declaracao
    return achado.group(0)


def test_1_a_peca_do_dualsense_se_pinta_com_a_cor_do_visto() -> None:
    """D-0512-A-PECA-DO-ACIONADOR-ACENDE-PELO-PREENCHIMENTO: preenchimento, nunca drop-shadow."""
    botoes = [m for _, m, _ in a08._botoes_do_desenho()]
    css = a08.css_do_brilho(_rascunho(*botoes, "ps"))
    assert "filter:" not in css, f"o DualSense ainda acende por drop-shadow: {css[:160]}"
    for botao in botoes:
        peca = a08.peca_do_botao(botao, a08.MODELO_DUALSENSE)
        assert f"#acionador #ac-{peca} .peca" in css, f"a peça de {botao} não se pinta"
    assert css.count(a08.COR_DO_VISTO) == 1 and "#acionador #ac-glifo-ps{" in css, css[-200:]


def test_2_os_tres_modelos_acendem_com_uma_cor_so() -> None:
    dualsense = _cor(a08.COR_DO_VISTO)
    for modelo, regras in a08.MARCADA_DO_MODELO.items():
        assert {_cor(d) for _, d in regras} == {dualsense}, modelo
    assert dualsense in a08.css_do_brilho(_rascunho("cross"))


def test_3_nenhum_modelo_acende_por_drop_shadow() -> None:
    modelos = (a08.MODELO_DUALSENSE, *a08.ENTRADAS_DO_MODELO)
    css = a08.css_do_brilho(_rascunho("cross", "l2", "dpad_up"), modelos)
    assert css and "filter:" not in css, css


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


def test_4_no_desenho_a_peca_com_tecla_aparece_roxa(navegador: Any) -> None:
    pg, _ = chrome_sem_rede.abrir_sem_rede(navegador, PAGINA.as_uri() + "#acionador",
                                           largura=1212, altura=809)
    try:
        lido = pg.evaluate(
            "() => { const css = document.querySelector('[data-campo=\"acionador-brilho\"]')"
            ".textContent; const m = css.match(/#ac-([a-z0-9_]+) \\.peca/);"
            " const el = m && document.querySelector('#ac-' + m[1] + ' .peca');"
            " return [m && m[1], el ? getComputedStyle(el).fill : null]; }")
    finally:
        pg.close()
    assert lido[0], "o desenho não acende peça nenhuma do DualSense"
    assert lido[1] == "rgb(189, 147, 249)", f"a peça {lido[0]} não aparece roxa: {lido[1]}"


ACESAS = r"""
(function(){
  const sonda = document.createElement('div');
  sonda.style.cssText = 'border:1px solid var(--purple)';
  document.querySelector('#acionador').appendChild(sonda);
  const roxo = getComputedStyle(sonda).borderTopColor;
  sonda.remove();
  return JSON.stringify([...document.querySelectorAll('#acionador .ac-tecla')].map(
    l => [getComputedStyle(l).borderTopColor === roxo, l.querySelector('input').checked]));
})()
"""


def test_5_no_webkit_so_a_tecla_marcada_aparece_acesa() -> None:
    """Nada aparece aceso sem ser escolhido: a primeira nasce marcada e acesa; marcada a terceira,
    só a terceira fica acesa."""
    from hefesto_dualsense4unix.interface import onde
    from tests.unit.test_as_telas_de_16_10_no_webkit import _no_webkit

    r = _rascunho("cross", "l2", "triangle")
    r.sel = r.teclas[0][0]
    pintar = ("(function(){location.hash = 'acionador';"
              "document.querySelector('[data-campo=\"acionador-teclas\"]').innerHTML = "
              + json.dumps(a08.html_das_teclas(r)) + "; return 'pintada';})()")
    marcar = ("(function(){document.querySelectorAll('#acionador .ac-tecla')[2].click();"
              " return 'ok';})()")
    uri = onde.pagina("08-conexoes.html", publicado=False).as_uri()
    _, antes, _, depois = _no_webkit(uri, (1212, 809), [pintar, ACESAS, marcar, ACESAS])
    assert antes == [[True, True], [False, False], [False, False]], antes
    assert depois == [[False, False], [False, False], [True, True]], (
        f"acesa sem ser a marcada (acesa, marcada): {depois}")

