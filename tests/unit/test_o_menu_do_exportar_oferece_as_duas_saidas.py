"""O menu do Exportar oferece as duas saídas.

A sprint: O-PERFIL-PARA-COMPARTILHAR-SAI-SEM-O-ENDERECO-DOS-CONTROLES-01.
Decisão: D-2911-O-EXPORTAR-PARA-COMPARTILHAR-SAI-SEM-O-ENDERECO-DOS-CONTROLES. Desenho escolhido: a
opção A, um menu pequeno acima do Exportar, no estilo do menu do botão direito, com as duas saídas
e a diferença na dica. O botão `.r-exportar` (`fim.html`) abre o menu (`base-comum.js`) e não manda
mais o gesto sozinho (`hefesto_vivo.BOOTSTRAP`); cada item manda `exportar` com o `v` dele.

MORDIDAS: tirar o `aria-haspopup` do botão reprova o teste do gesto sozinho; tirar o ouvinte do
menu de `base-comum.js` reprova o do menu aberto; tirar do `fechar` a linha que esconde a dica
do item que saiu reprova o da dica (medido em 29/11/2026: a dica de «Para compartilhar» ficava
visível na tela depois da escolha, sem o item).
"""
from __future__ import annotations

import json
import pathlib
import sys
import time
from typing import Any

RAIZ = pathlib.Path(__file__).resolve().parents[2]
INTERFACE = RAIZ / "src" / "hefesto_dualsense4unix" / "interface"
sys.path.insert(0, str(RAIZ / "src"))

from tests.conftest import exigir_gi_real

exigir_gi_real("abre uma página no WebKit")


def _pagina() -> str:
    from hefesto_dualsense4unix.interface import hefesto_vivo as hv

    fim = (INTERFACE / "fim.html").read_text(encoding="utf-8")
    base = (INTERFACE / "base-comum.js").read_text(encoding="utf-8")
    css = (INTERFACE / "base-comum.css").read_text(encoding="utf-8")
    gancho = ("window.__msgs = []; window.webkit = {messageHandlers: {hefesto: "
              "{postMessage: function(m){ window.__msgs.push(m); }}}};")
    return (f"<!doctype html><html><head><style>{css}</style></head><body>{fim}"
            f"<script>{gancho}</script><script>{base}</script>"
            f"<script>{hv.BOOTSTRAP}</script></body></html>")


def _lendo(*scripts: str) -> Any:
    from gi.repository import GLib, Gtk, WebKit2

    view = WebKit2.WebView()
    janela = Gtk.OffscreenWindow()
    janela.add(view)
    janela.set_default_size(1000, 700)
    janela.show_all()
    carregou: list[bool] = []
    view.connect("load-changed", lambda _v, ev: carregou.append(ev == WebKit2.LoadEvent.FINISHED))
    view.load_html(_pagina(), "file:///")
    contexto = GLib.MainContext.default()

    def bombear(ate: Any, prazo: float = 10.0) -> bool:
        fim = time.monotonic() + prazo
        while not ate() and time.monotonic() < fim:
            contexto.iteration(False)
            time.sleep(0.005)
        return bool(ate())

    assert bombear(lambda: True in carregou), "a página não carregou"
    saida: list[str] = []
    for script in scripts:
        saida.clear()
        view.run_javascript(
            script, None,
            lambda v, r: saida.append(v.run_javascript_finish(r).get_js_value().to_string()))
        assert bombear(lambda: bool(saida)), "o script não respondeu"
        bombear(lambda: False, 0.15)
    return json.loads(saida[0])


def test_o_botao_abre_o_menu_com_as_duas_saidas_e_nao_manda_o_gesto() -> None:
    lido = _lendo("""(function(){
      const b = document.querySelector('.r-exportar');
      b.click();
      const m = document.getElementById('menu-exportar');
      const itens = m ? Array.from(m.querySelectorAll('[role=menuitem]')).map(
        i => [i.textContent, i.dataset.gesto, i.dataset.v, i.dataset.dica]) : [];
      return JSON.stringify({
        menu: !!m, itens: itens, aberto: b.getAttribute('aria-expanded'),
        haspopup: b.getAttribute('aria-haspopup'),
        acima: m ? m.getBoundingClientRect().bottom <= b.getBoundingClientRect().top : null,
        mensagens: window.__msgs.filter(x => JSON.parse(x).gesto === 'exportar').length});
    })()""")
    assert lido["haspopup"] == "menu" and lido["menu"] and lido["aberto"] == "true", lido
    assert lido["mensagens"] == 0, f"o botão mandou o gesto sem escolha: {lido}"
    assert lido["acima"] is True, "o menu não abre acima do botão"
    assert [i[:3] for i in lido["itens"]] == [
        ["Para outro computador meu", "exportar", "meu"],
        ["Para compartilhar", "exportar", "compartilhar"]], lido["itens"]
    assert all(i[3] for i in lido["itens"]), "cada saída diz a diferença na dica"


def test_o_item_manda_o_exportar_com_o_v_dele_e_o_menu_fecha() -> None:
    lido = _lendo("""(function(){
      document.querySelector('.r-exportar').click();
      document.querySelector('#menu-exportar [data-v="compartilhar"]').click();
      const m = window.__msgs.map(x => JSON.parse(x)).filter(x => x.gesto === 'exportar');
      return JSON.stringify({n: m.length, gesto: (m[0] || {}).gesto, v: (m[0] || {}).v});
    })()""")
    assert lido == {"n": 1, "gesto": "exportar", "v": "compartilhar"}, lido


def test_clicar_fora_fecha_o_menu() -> None:
    lido = _lendo(
        "(function(){ document.querySelector('.r-exportar').click(); document.body.click();"
        " return '{}'; })()",
        "JSON.stringify({menu: !!document.getElementById('menu-exportar'),"
        " aberto: document.querySelector('.r-exportar').hasAttribute('aria-expanded')})")
    assert lido == {"menu": False, "aberto": False}, lido


def test_escolher_a_saida_fecha_o_menu_e_a_dica_do_item() -> None:
    lido = _lendo(
        "(function(){ document.querySelector('.r-exportar').click();"
        " const i = document.querySelector('#menu-exportar [data-v=\"compartilhar\"]');"
        " i.dispatchEvent(new MouseEvent('mouseover', {bubbles: true})); i.click();"
        " return '{}'; })()",
        "JSON.stringify({menu: !!document.getElementById('menu-exportar'),"
        " aberto: document.querySelector('.r-exportar').hasAttribute('aria-expanded'),"
        " dica: !!document.querySelector('#hef-dica.visivel')})")
    assert lido == {"menu": False, "aberto": False, "dica": False}, (
        f"a dica da saída escolhida ficou na tela sem o item: {lido}")
