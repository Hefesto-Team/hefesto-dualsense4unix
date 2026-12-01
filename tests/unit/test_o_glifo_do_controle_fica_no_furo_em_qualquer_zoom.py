#!/usr/bin/env python3
"""O glifo do controle desenhado fica no furo com a interface abaixo de 100 % (janela estreita).

O WebKit escala pelo zoom o `transform-origin` em px de um elemento SVG; o desenho não pode ter
nenhum. MORDIDAS:
  * devolva um `transform-origin: 16px 16px;` ao `glifo-l1` do `ds_limpo.svg`:
    `test_o_desenho_do_controle_nao_tem_origem_em_px` reprova;
  * troque a conta do `_assar_a_etiqueta` por `e2 = e`: `test_assar_nao_move_nenhum_ponto` reprova.
"""
from __future__ import annotations

import json
import pathlib
import re
import sys
from typing import Any

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "scripts" / "tela"))

from origem_do_svg import assar_a_origem, origens_em_px

FONTES = (RAIZ / "src/hefesto_dualsense4unix/interface/ds_limpo.svg",
          RAIZ / "assets/control-svg/dualsense.svg")
DESENHO_DA_08 = RAIZ / "mockup/08-conexoes.html"


@pytest.mark.parametrize("fonte", FONTES, ids=lambda p: p.name)
def test_o_desenho_do_controle_nao_tem_origem_em_px(fonte: pathlib.Path) -> None:
    assert origens_em_px(fonte.read_text(encoding="utf-8")) == []


def _aplicar(m: tuple[float, ...], x: float, y: float) -> tuple[float, float]:
    a, b, c, d, e, f = m
    return a * x + c * y + e, b * x + d * y + f


@pytest.mark.parametrize("ponto", [(0.0, 0.0), (16.0, 16.0), (-37.0, 22.5)])
def test_assar_nao_move_nenhum_ponto(ponto: tuple[float, float]) -> None:
    """A matriz assada leva cada ponto aonde a origem em px o levava (a figura de 100 %)."""
    m = (0.195302, -0.027448, 0.027448, 0.195302, 15.730036, 12.819365)
    ox, oy = 16.0, 16.0
    antes = _aplicar(m, ponto[0] - ox, ponto[1] - oy)
    antes = (antes[0] + ox, antes[1] + oy)
    etiqueta = (f'<g id="g" style="--lado: 6.311; transform-origin: {ox:g}px {oy:g}px;" '
                f'transform="matrix({", ".join(str(v) for v in m)})">')
    assada = assar_a_origem(etiqueta)
    assert "transform-origin" not in assada and 'style="--lado: 6.311;"' in assada
    novo = tuple(float(v) for v in re.search(r"matrix\(([^)]*)\)", assada).group(1).split(","))
    depois = _aplicar(novo, *ponto)
    assert depois == pytest.approx(antes, abs=1e-5)


def test_a_origem_em_porcento_fica() -> None:
    etiqueta = '<path style="transform-box: fill-box; transform-origin: 50% 50%;" d="M0 0"/>'
    assert assar_a_origem(etiqueta) == etiqueta


MEDIR = r"""(function(){
 const svg=document.querySelector('#testar-controle svg');
 const w=svg.getBoundingClientRect().width;
 const fora={};
 for(const g of svg.querySelectorAll('[id^="tc-glifo-"]')){
   const p=document.getElementById('tc-'+g.id.slice(9)); if(!p) continue;
   const a=g.getBoundingClientRect(), b=p.getBoundingClientRect(); if(!a.width||!b.width) continue;
   fora[g.id.slice(9)]=[((a.left+a.width/2)-(b.left+b.width/2))/w*1000,
                        ((a.top+a.height/2)-(b.top+b.height/2))/w*1000];
 }
 return JSON.stringify(fora);})()"""


@pytest.fixture(scope="module")
def desvios() -> dict[str, Any]:
    gi = pytest.importorskip("gi", reason="a GUI precisa do PyGObject do sistema")
    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica: o WebKit não abre")
    fora: dict[str, Any] = {}
    janela = Gtk.OffscreenWindow()
    view = WebKit2.WebView()
    view.set_size_request(1212, 809)
    janela.add(view)
    janela.show_all()
    zooms = [1.0, 0.77]

    def mediu(v: Any, res: Any) -> None:
        try:
            texto = v.evaluate_javascript_finish(res).to_string()
            fora[str(v.get_zoom_level())] = json.loads(texto)
        except Exception as e:
            fora["erro"] = str(e)
        proximo()

    def proximo() -> None:
        if not zooms:
            Gtk.main_quit()
            return
        view.set_zoom_level(zooms.pop(0))
        GLib.timeout_add(300, lambda: view.evaluate_javascript(
            MEDIR, -1, None, None, None, mediu) and False)

    def carregou(v: Any, evento: Any) -> None:
        if evento == WebKit2.LoadEvent.FINISHED:
            proximo()

    view.connect("load-changed", carregou)
    view.load_uri(DESENHO_DA_08.as_uri() + "#testar-controle")
    guarda = GLib.timeout_add(30000, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        GLib.source_remove(guarda)
        janela.destroy()
    assert "erro" not in fora, fora
    assert len(fora) == 2, fora
    return fora


def test_o_glifo_fica_no_furo_com_a_interface_a_77_porcento(desvios: dict[str, Any]) -> None:
    cheio, estreito = (desvios[k] for k in sorted(desvios, key=float, reverse=True))
    assert cheio, "o desenho do teste não tem glifo medido"
    fora_do_lugar = {k: (cheio[k], estreito.get(k)) for k in cheio
                     if estreito.get(k) is None
                     or max(abs(cheio[k][0] - estreito[k][0]),
                            abs(cheio[k][1] - estreito[k][1])) > 5}
    assert not fora_do_lugar, f"glifos que andam com o zoom (por mil da largura): {fora_do_lugar}"
