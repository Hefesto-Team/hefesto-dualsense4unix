"""O controle de modelo não sabido não traz a cor escrita na peça (02/12/2026).

O desenho do DualSense traz carmim escrito no miolo dos analógicos, no Share, no Options e no
filtro do touchpad. A pintura única (as regras `.ds-svg` do `topo.html`) leva essas peças ao
plástico neutro quando o desenho não tem modelo, com o `data-colorway` vazio ou ausente; com
modelo, a folha das cores pinta como antes. Medido no WebKit, em todo desenho da Iluminação, da
Vibração, da Conexões e do Mapa do controle.

MORDIDA: `test_mordida_sem_a_regra_o_carmim_volta` arranca a regra da página aberta. Desde
05/12/2026 o filtro do touchpad sai na origem, em todo modelo (`monta.vestido`), e não volta.
"""
from __future__ import annotations

import json
from typing import Any

import pytest

from hefesto_dualsense4unix.interface import onde

PAGINAS = ["04-iluminacao.html", "05-vibracao.html", "08-conexoes.html", "mapa-do-controle.html"]
JANELA = (1212, 809)
MARCA = '[data-colorway=""]'
SEM_MODELO = ("vazio", "sem")

MEDIR = r"""
(function(){
  const viva = c => {
    const m = c.match(/rgba?\(([^)]+)\)/);
    if (!m) return false;
    const p = m[1].split(',').map(parseFloat);
    if (p.length > 3 && p[3] === 0) return false;
    return Math.max(p[0], p[1], p[2]) - Math.min(p[0], p[1], p[2]) > 40;
  };
  if (MORDE) for (const folha of document.styleSheets) {
    let regras;
    try { regras = folha.cssRules; } catch (e) { continue; }
    for (let i = regras.length - 1; i >= 0; i--)
      if ((regras[i].selectorText || '').includes('[data-colorway=""]')) folha.deleteRule(i);
  }
  const desenhos = [...document.querySelectorAll('svg.ds-svg')];
  const leitura = {desenhos: desenhos.length, vivas: [], filtros: [], com_modelo: 0};
  const fora = 'defs,pattern,filter,clipPath,mask,[id$="-lightbar"],.oculta:not(.acesa)';
  const medir = (ds, quando) => {
    const achadas = [];
    ds.querySelectorAll(':is(path,rect,circle,ellipse,polygon)').forEach(e => {
      if (e.closest(fora)) return;
      const c = getComputedStyle(e);
      if (c.fill !== 'none' && viva(c.fill))
        achadas.push(quando + ':' + ((e.closest('g[id]') || {}).id || '?') + ':' + c.fill);
    });
    return achadas;
  };
  desenhos.forEach(ds => {
    const antes = ds.dataset.colorway;
    if (antes) leitura.com_modelo += medir(ds, 'modelo').length ? 1 : 0;
    ds.dataset.colorway = '';
    leitura.vivas.push(...medir(ds, 'vazio'));
    const touchpad = ds.querySelector('[id$="-touchpad"]');
    if (touchpad && getComputedStyle(touchpad).filter !== 'none') leitura.filtros.push('vazio');
    ds.removeAttribute('data-colorway');
    leitura.vivas.push(...medir(ds, 'sem'));
    if (touchpad && getComputedStyle(touchpad).filter !== 'none') leitura.filtros.push('sem');
    if (antes !== undefined) ds.dataset.colorway = antes;
  });
  leitura.vivas = [...new Set(leitura.vivas)].sort();
  return JSON.stringify(leitura);
})()
"""


def _onde_medir(pagina: str) -> str:
    """A página publicada quando já tem a regra; antes de publicar, o desenho."""
    publicada = onde.pagina(pagina, publicado=True)
    if publicada.is_file() and MARCA in publicada.read_text():
        return publicada.as_uri()
    return onde.pagina(pagina, publicado=False).as_uri()


def _no_webkit(uri: str, morde: bool) -> dict[str, Any]:
    from tests.conftest import exigir_gi_real

    exigir_gi_real("abre a página num WebKit")
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica — o WebKit não abre")
    respostas: list[str] = []
    view = WebKit2.WebView()
    janela = Gtk.OffscreenWindow()
    janela.set_default_size(*JANELA)
    view.set_size_request(*JANELA)
    janela.add(view)
    janela.show_all()

    def respondeu(v: Any, res: Any, _u: Any = None) -> None:
        try:
            respostas.append(v.evaluate_javascript_finish(res).to_string())
        except Exception as erro:
            respostas.append(f"ERRO {erro}")
        Gtk.main_quit()

    def medir() -> bool:
        view.evaluate_javascript(MEDIR.replace("MORDE", "true" if morde else "false"),
                                 -1, None, None, None, respondeu, None)
        return False

    def carregou(_v: Any, evento: Any) -> None:
        if evento == WebKit2.LoadEvent.FINISHED:
            GLib.timeout_add(400, medir)

    view.connect("load-changed", carregou)
    view.load_uri(uri)
    guarda = GLib.timeout_add(40000, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        GLib.source_remove(guarda)
        janela.destroy()
    assert respostas and respostas[0].startswith("{"), f"o WebKit não respondeu: {respostas}"
    lido: dict[str, Any] = json.loads(respostas[0])
    return lido


@pytest.fixture(scope="module", params=PAGINAS)
def lido(request: pytest.FixtureRequest) -> dict[str, Any]:
    return _no_webkit(_onde_medir(str(request.param)), morde=False)


def test_a_pagina_desenha_o_controle(lido: dict[str, Any]) -> None:
    assert lido["desenhos"] >= 1, "a página não tem desenho do controle para medir"


def test_sem_modelo_nenhuma_peca_fica_com_a_cor_escrita(lido: dict[str, Any]) -> None:
    assert lido["vivas"] == [], f"peça com cor viva no controle sem modelo: {lido['vivas']}"


def test_sem_modelo_o_touchpad_nao_leva_o_filtro(lido: dict[str, Any]) -> None:
    assert lido["filtros"] == [], "o filtro carmim do touchpad ficou no controle sem modelo"


@pytest.mark.parametrize("qual", PAGINAS)
def test_mordida_sem_a_regra_o_carmim_volta(qual: str) -> None:
    mordido = _no_webkit(onde.pagina(qual, publicado=False).as_uri(), morde=True)
    assert any(":rgb(177, 31, 84)" in v for v in mordido["vivas"]), mordido["vivas"]
    assert mordido["filtros"] == [], (
        f"o touchpad voltou a trazer o filtro próprio: {mordido['filtros']}")
