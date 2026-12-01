#!/usr/bin/env python3
"""O «Nome do jogo» e o «Estilo de jogo» da aba Perfis vão em todo tique; o pintor guarda o dedo.

A carga montada em fundo pode morrer na montagem; o campo que ia uma vez só por perfil ficava com
o valor do desenho («Jogo um»). O campo sob o dedo e o de gesto no ar não se repintam.

MORDIDAS: a omissão por perfil de volta ao `pacote` da 10 reprova o segundo tique; sem o
`hef-em-voo` na guarda do alvo `valor`, o gesto no ar volta atrás; sem o `daResposta` da guarda
ou o `, true` do `_deu_certo`, a resposta não corrige o próprio campo (decisão [04] da 10).
"""
from __future__ import annotations

import json
import pathlib
import re
import sys
from typing import Any

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))

from hefesto_dualsense4unix.interface.pacotes import Contexto, a10_perfis
from hefesto_dualsense4unix.profiles import estilos_de_jogo, loader
from hefesto_dualsense4unix.profiles.schema import MatchCriteria, Profile

PILOTO = RAIZ / "src/hefesto_dualsense4unix/interface/hefesto_vivo.py"
ALFA = "Alfa"
BETA = "Beta"


class PonteDeMentira:
    """O daemon calado que confirma: nada do aparelho entra na régua."""

    def profile_switch(self, nome: str) -> bool:
        return True

    def profile_reaplicar(self, nome: str, *, prender: bool = False) -> bool:
        return True

    def chamar(self, metodo: str, *a: Any, **kw: Any) -> Any:
        return True

    def resultado(self, metodo: str, *a: Any, **kw: Any) -> Any:
        return {}


@pytest.fixture(autouse=True)
def _memoria_limpa(monkeypatch: pytest.MonkeyPatch) -> None:
    for nome, valor in (("_ESCOLHIDO", ""), ("_ARMADO", None), ("_PROCURA", ""),
                        ("_RECUSA_DO_JOGO", ("", ""))):
        monkeypatch.setattr(a10_perfis, nome, valor, raising=False)


def _o_disco() -> None:
    reservado = estilos_de_jogo.POR_CHAVE["reservado"]
    loader.save_profile(Profile(name=ALFA, match=MatchCriteria(process_name=["jogoalfa.exe"]),
                                estilo=reservado.chave), origem="régua")
    loader.save_profile(Profile(name=BETA, match=MatchCriteria(process_name=["jogobeta.exe"])),
                        origem="régua")


def _ctx() -> Contexto:
    return Contexto(state={"active_profile": ALFA}, mesa=[], conectados=[], estados={})


def _mesa(pacote: dict[str, Any]) -> dict[str, Any]:
    return pacote.get("mesa") or pacote


def _abrir(nome: str) -> None:
    a10_perfis.selecionar(_ctx(), {"hefPerfil": nome}, PonteDeMentira())


def test_o_segundo_tique_traz_o_jogo_e_o_estilo() -> None:
    """A primeira carga do perfil pode morrer na montagem: a segunda traz o mesmo valor."""
    _o_disco()
    _abrir(ALFA)
    rotulo = estilos_de_jogo.POR_CHAVE["reservado"].rotulo
    for volta in range(3):
        mesa = _mesa(a10_perfis.pacote(_ctx()))
        assert mesa.get("editor.jogo") == "jogoalfa.exe", (volta, mesa.get("editor.jogo"))
        assert mesa.get("editor.estilo") == rotulo, (volta, mesa.get("editor.estilo"))


def test_o_perfil_clicado_de_novo_traz_o_jogo_dele() -> None:
    """Clicar o perfil que o editor já mostra repinta o campo (antes, a vez já tinha sido gasta)."""
    _o_disco()
    _abrir(BETA)
    a10_perfis.pacote(_ctx())
    _abrir(BETA)
    assert _mesa(a10_perfis.pacote(_ctx())).get("editor.jogo") == "jogobeta.exe"


def test_a_aba_reaberta_traz_o_jogo() -> None:
    _o_disco()
    _abrir(BETA)
    a10_perfis.pacote(_ctx())
    a10_perfis._a_aba_abriu()
    a10_perfis.pacote(_ctx())
    assert _mesa(a10_perfis.pacote(_ctx())).get("editor.jogo") == "jogoalfa.exe"


PAGINA = """<html><body>
<input type="text" id="livre" data-hef="editor.jogo" data-hef-alvo="valor" value="Jogo um">
<input type="text" id="dedo" data-hef="editor.comando" data-hef-alvo="valor" value="digitado">
<input type="text" id="voo" data-hef="editor.outro" data-hef-alvo="valor" value="escolhido">
<input type="text" id="colado" data-hef="editor.colado" data-hef-alvo="valor" value="https://loja/app/9900010/">
</body></html>"""

ROTEIRO = """
(function(){
  document.getElementById('dedo').focus();
  document.getElementById('voo').classList.add('hef-em-voo');
  window.__hef.pintar({mesa: {'editor.jogo': 'jogoalfa.exe', 'editor.comando': 'velho',
                              'editor.outro': 'velho'}});
  const fora = {livre: document.getElementById('livre').value,
                dedo: document.getElementById('dedo').value,
                voo: document.getElementById('voo').value};
  document.getElementById('voo').classList.remove('hef-em-voo');
  window.__hef.pintar({mesa: {'editor.outro': 'gravado'}});
  fora.pousou = document.getElementById('voo').value;
  const colado = document.getElementById('colado');
  colado.classList.add('hef-em-voo');
  window.__hef.pintar({mesa: {'editor.colado': '9900010'}}, true);
  fora.resposta = colado.value;
  window.__hef.pintar({mesa: {'editor.colado': 'tique velho'}});
  fora.tique_depois = colado.value;
  return JSON.stringify(fora);
})()
"""


def _bootstrap() -> str:
    fonte = PILOTO.read_text(encoding="utf-8")
    achou = re.search(r'^BOOTSTRAP = r"""(.*?)"""$', fonte, re.S | re.M)
    assert achou, "o piloto perdeu o BOOTSTRAP: não há o que testar"
    return achou.group(1)


@pytest.fixture(scope="module")
def medido() -> dict:
    gi = pytest.importorskip("gi", reason="a GUI precisa do PyGObject do sistema")
    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica: o WebKit não abre")

    saiu: list[str] = []
    janela = Gtk.OffscreenWindow()
    view = WebKit2.WebView()
    janela.add(view)
    janela.show_all()

    def guardou(v: Any, res: Any) -> None:
        try:
            saiu.append(v.evaluate_javascript_finish(res).to_string())
        except Exception as e:
            saiu.append(f"ERRO {e}")
        Gtk.main_quit()

    def instalou(v: Any, res: Any) -> None:
        try:
            v.evaluate_javascript_finish(res)
        except Exception as e:
            saiu.append(f"ERRO no bootstrap: {e}")
            Gtk.main_quit()
            return
        v.evaluate_javascript(ROTEIRO, -1, None, None, None, guardou)

    def carregou(v: Any, evento: Any) -> None:
        if evento == WebKit2.LoadEvent.FINISHED:
            v.evaluate_javascript(_bootstrap(), -1, None, None, None, instalou)

    view.connect("load-changed", carregou)
    view.load_html(PAGINA, "file:///")
    guarda = GLib.timeout_add(20000, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        GLib.source_remove(guarda)
        janela.destroy()
    assert saiu, "o WebKit não respondeu em 20 s"
    assert not saiu[0].startswith("ERRO"), saiu[0]
    return dict(json.loads(saiu[0]))


def test_o_campo_livre_recebe_o_valor_do_perfil(medido: dict) -> None:
    assert medido["livre"] == "jogoalfa.exe", medido


def test_o_campo_sob_o_dedo_guarda_o_que_se_digita(medido: dict) -> None:
    assert medido["dedo"] == "digitado", medido


def test_o_campo_com_o_gesto_no_ar_nao_volta_atras(medido: dict) -> None:
    assert medido["voo"] == "escolhido", medido
    assert medido["pousou"] == "gravado", medido


def test_a_resposta_do_gesto_corrige_o_proprio_campo_na_hora(medido: dict) -> None:
    """A resposta do gesto pinta antes do pouso: o campo no ar recebe a forma canônica."""
    assert medido["resposta"] == "9900010", medido
    assert medido["tique_depois"] == "9900010", medido


def test_o_piloto_marca_a_pintura_da_resposta() -> None:
    import importlib

    vivo = importlib.import_module("hefesto_dualsense4unix.interface.hefesto_vivo")
    scripts: list[str] = []

    class Piloto:
        _deu_certo = vivo.Piloto._deu_certo

        def __init__(self) -> None:
            self.aplicados: list[str] = []

        def _js(self, script: str) -> None:
            scripts.append(script)

    Piloto()._deu_certo("10-perfis.html", "editor.jogo", {"mesa": {"editor.jogo": "9900010"}})
    assert scripts and scripts[-1].rstrip().endswith(", true)"), scripts
