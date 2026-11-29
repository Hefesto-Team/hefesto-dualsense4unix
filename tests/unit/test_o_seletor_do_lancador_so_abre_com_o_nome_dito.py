"""O seletor do lançador só abre com o nome dito.

A sprint: O-SELETOR-DO-LANCADOR-SO-ABRE-COM-O-NOME-DITO-01.
Decisão: D-2911-O-NOME-VEM-ANTES-DO-SELETOR-DO-LANCADOR. Desenho escolhido: a opção A, a
janela de sempre; a recusa leva o foco ao campo do nome, com a frase na dica, antes de abrir o
seletor.

MEDIDO EM 29/11/2026, antes da cura: `procurar_o_arquivo` abria o seletor do sistema e só
depois `_guardar_onde_ele_esta` recusava «Diga como ele se chama…», e a escolha do arquivo
se perdia. Pelo botão global `_PARA_QUEM` fica vazio: o seletor abria, e a recusa vinha
depois. A cura confere o nome antes (`RecusaNoCampoError`, o campo `lanc-novo-rotulo`); o
piloto leva o foco ao campo e põe a frase na dica (`window.__hef.recusaNoCampo`). A segunda
metade da sprint (devolver o caminho escolhido ao campo `lanc-novo-alvo`) não cabe: o campo
é `data-linha`, entrada de quem digita, e a pintura só escreve `data-campo`.

MORDIDAS: tirar a conferência de `procurar_o_arquivo` reprova os testes do pacote; tirar o `_js` de
`_recusou_dizendo` reprova o do piloto; tirar o `el.focus()` do `recusaNoCampo` reprova o da página.
"""
from __future__ import annotations

import pathlib
import re
import sys
from typing import Any

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
INTERFACE = RAIZ / "src" / "hefesto_dualsense4unix" / "interface"
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(INTERFACE))

from tests.conftest import exigir_gi_real

exigir_gi_real("importa `interface.hefesto_vivo`, que carrega o GTK e o WebKit")

from hefesto_dualsense4unix.interface import desenho_dos_lancadores as desenho
from hefesto_dualsense4unix.interface import hefesto_vivo as hv
from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as a07


class _Seletor:
    def __init__(self, escolha: str | None) -> None:
        self.escolha = escolha
        self.pedidos: list[str] = []
        self.chamadas: list[dict[str, Any]] = []

    def escolher_arquivo(self, titulo: str, padrao: str = "*", **extra: Any) -> str | None:
        self.pedidos.append(titulo)
        return self.escolha

    def machine_declare(self, maquina: dict[str, Any]) -> tuple[bool, None]:
        self.chamadas.append(maquina)
        return True, None


@pytest.fixture
def ctx() -> Any:
    from hefesto_dualsense4unix.interface import pacotes

    return pacotes.Contexto(state={})


def _lar(monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / ".local/share"))
    monkeypatch.setenv("XDG_DATA_DIRS", str(tmp_path / "usr/share"))
    monkeypatch.setattr(pathlib.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(a07, "_PARA_QUEM", "")


def _procurar(ctx: Any, p: _Seletor, forma: dict[str, str]) -> Any:
    return a07.procurar_o_arquivo(
        ctx, {"gesto": desenho.PROCURAR_O_ARQUIVO, "forma": forma}, p)


@pytest.mark.parametrize("forma", [{}, {desenho.NOVO_ROTULO: ""}, {desenho.NOVO_ROTULO: "   "},
                                   {desenho.NOVO_ROTULO: "···"}])
def test_sem_o_nome_o_seletor_nao_abre(
        ctx: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path,
        forma: dict[str, str]) -> None:
    """Prova da D-2911-O-NOME-VEM-ANTES-DO-SELETOR-DO-LANCADOR."""
    _lar(monkeypatch, tmp_path)
    p = _Seletor(str(tmp_path / "x.desktop"))
    with pytest.raises(a07.RecusaNoCampoError) as caiu:
        _procurar(ctx, p, forma)
    assert p.pedidos == [], "o seletor abriu sem o nome dito"
    assert p.chamadas == []
    assert caiu.value.campo == desenho.NOVO_ROTULO
    assert str(caiu.value) == a07.NOME_ANTES_DO_ARQUIVO == (
        "Diga como ele se chama antes de escolher o arquivo")


def test_com_o_nome_dito_o_seletor_abre_como_sempre(
        ctx: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path) -> None:
    _lar(monkeypatch, tmp_path)
    p = _Seletor(None)
    assert _procurar(ctx, p, {desenho.NOVO_ROTULO: "Ryujinx"}) is None
    assert len(p.pedidos) == 1


def test_o_botao_de_um_cartao_ja_diz_o_nome_e_o_seletor_abre(
        ctx: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path) -> None:
    """O botão do cartão leva o `v` do cartão: o nome está dito, e a forma vem sem rótulo."""
    _lar(monkeypatch, tmp_path)
    p = _Seletor(None)
    a07.adicionar_lancador(ctx, {"gesto": desenho.ADICIONAR, "v": "heroic"}, p)
    assert _procurar(ctx, p, {}) is None
    assert len(p.pedidos) == 1


def _piloto() -> Any:
    piloto = object.__new__(hv.Piloto)
    piloto._pintada = "algo"
    piloto.pagina = "07-lancadores.html"
    piloto.js_pedidos = []
    piloto._js = piloto.js_pedidos.append
    return piloto


def test_o_piloto_leva_o_foco_ao_campo_da_recusa_que_aponta_um() -> None:
    piloto = _piloto()
    piloto._recusou_dizendo("07-lancadores.html", "procurar-o-arquivo", "",
                            a07.RecusaNoCampoError(a07.NOME_ANTES_DO_ARQUIVO,
                                                   desenho.NOVO_ROTULO))
    (js,) = piloto.js_pedidos
    assert "recusaNoCampo" in js and desenho.NOVO_ROTULO in js
    assert a07.NOME_ANTES_DO_ARQUIVO in js


def test_a_recusa_comum_segue_so_pelo_botao() -> None:
    piloto = _piloto()
    piloto._recusou_dizendo("07-lancadores.html", "adicionar-lancador", "",
                            ValueError("Diga como ele se chama — é o nome."))
    assert piloto.js_pedidos == []


def _a_funcao_da_pagina() -> str:
    achou = re.search(r"window\.__hef\.recusaNoCampo = function.*?\n  \};", hv.BOOTSTRAP, re.S)
    assert achou, "o bootstrap não tem `recusaNoCampo`"
    return achou.group(0)


def test_a_pagina_foca_o_campo_poe_a_frase_na_dica_e_a_tira_ao_digitar() -> None:
    from gi.repository import GLib, Gtk, WebKit2

    campo = (INTERFACE / "experimental" / "novo-lancador.html").read_text(encoding="utf-8")
    html = f"<!doctype html><html><body>{campo}</body></html>"
    view = WebKit2.WebView()
    janela = Gtk.OffscreenWindow()
    janela.add(view)
    janela.set_default_size(900, 700)
    janela.show_all()
    carregou: list[bool] = []
    view.connect("load-changed",
                 lambda _v, ev: carregou.append(ev == WebKit2.LoadEvent.FINISHED))
    view.load_html(html, "file:///")
    contexto = GLib.MainContext.default()

    def bombear(ate: Any, prazo: float = 10.0) -> bool:
        import time

        fim = time.monotonic() + prazo
        while not ate() and time.monotonic() < fim:
            contexto.iteration(False)
            time.sleep(0.005)
        return bool(ate())

    assert bombear(lambda: True in carregou), "a página não carregou"

    def rodar(script: str) -> str:
        saida: list[str] = []
        view.run_javascript(
            script, None,
            lambda v, r: saida.append(v.run_javascript_finish(r).get_js_value().to_string()))
        assert bombear(lambda: bool(saida)), f"o script não respondeu: {script[:60]}"
        return saida[0]

    rodar("window.__hef = {};" + _a_funcao_da_pagina() + ";'pronto'")
    achou = rodar(f"String(window.__hef.recusaNoCampo({desenho.NOVO_ROTULO!r}, "
                  f"{a07.NOME_ANTES_DO_ARQUIVO!r}))")
    assert achou == "1"
    leitura = rodar("JSON.stringify({foco: document.activeElement.dataset.linha,"
                    " invalido: document.activeElement.getAttribute('aria-invalid'),"
                    " dica: document.activeElement.getAttribute('data-dica')})")
    esperado = (f'{{"foco":"{desenho.NOVO_ROTULO}","invalido":"true",'
                f'"dica":"{a07.NOME_ANTES_DO_ARQUIVO}"}}')
    assert leitura == esperado, leitura
    rodar("String(document.activeElement.dispatchEvent(new Event('input', {bubbles: true})))")
    leitura = rodar("JSON.stringify({invalido: document.activeElement.hasAttribute("
                    "'aria-invalid'), dica: document.activeElement.hasAttribute('data-dica')})")
    assert leitura == '{"invalido":false,"dica":false}', leitura
    assert rodar("String(window.__hef.recusaNoCampo('nao-existe', 'x'))") == "0"
