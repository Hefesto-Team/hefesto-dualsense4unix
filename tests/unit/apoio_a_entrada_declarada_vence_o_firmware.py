from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import mapa_das_portas
from hefesto_dualsense4unix.integrations.censo_do_barramento import (
    Aparelho,
    Barramento,
    Censo,
)
from hefesto_dualsense4unix.integrations.entradas_do_gabinete import NoDeEntrada
from hefesto_dualsense4unix.interface import arranjo_desta_maquina, onde
from hefesto_dualsense4unix.utils.maquina import (
    FaceDeclarada,
    MapaDaMesa,
    PortaDeclarada,
    caminho_da_maquina,
    carregar_maquina,
    gravar_maquina,
)
from tests.conftest import recolhe_a_pagina

_LENTO, _RAPIDO = "usb9", "usb10"

_NOS = {
    "1": [f"{_LENTO}-port4"],
    "5": [f"{_LENTO}-port5", f"{_RAPIDO}-port1"],
    "7": [f"{_LENTO}-port6", f"{_RAPIDO}-port2"],
}


def _censo(*aparelhos: Aparelho) -> Censo:
    return Censo(
        aparelhos=aparelhos,
        barramentos=(
            Barramento(no=f"/sys/{_LENTO}", nome_do_kernel=_LENTO, velocidade_mbps=480.0),
            Barramento(no=f"/sys/{_RAPIDO}", nome_do_kernel=_RAPIDO, velocidade_mbps=5000.0),
        ),
    )


def _aparelho(caminho: str, mbps: float = 480.0) -> Aparelho:
    return Aparelho(
        no=f"/sys/{caminho}", nome_do_kernel=caminho, produto="Aparelho de prova",
        especie="Teclado", classe="03", subclasse="01", protocolo="01",
        velocidade_mbps=mbps,
    )


def _mapa(**declarado: dict[str, Any]) -> MapaDaMesa:
    portas = {
        numero: PortaDeclarada(nos=nos, **declarado.get(f"e{numero}", {}))
        for numero, nos in _NOS.items()
    }
    return MapaDaMesa(
        faces=[FaceDeclarada(nome="Frente", portas=["1"], perto=True),
               FaceDeclarada(nome="Traseira", portas=["5", "7"])],
        portas=portas,
    )


def _usb(ensaio: mapa_das_portas.Ensaio) -> dict[str, int]:
    return {e.n: e.usb for f in ensaio.mesa.faces for e in f.entradas}


@pytest.fixture()
def disco(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from hefesto_dualsense4unix.integrations import censo_do_barramento

    alvo = caminho_da_maquina()
    assert alvo.is_relative_to(tmp_path), f"o maquina.json da régua não está desviado: {alvo}"
    assert gravar_maquina({"mapa": _mapa().model_dump(mode="json")})
    monkeypatch.setattr(censo_do_barramento, "ler_o_barramento", lambda: _censo())
    monkeypatch.setattr(mapa_das_portas, "serial_do_no", lambda _no: "")
    return alvo


def _no(no: str, aparelho: str = "", mbps: float = 480.0, par: str = "") -> NoDeEntrada:
    hub = no.rpartition("-port")[0]
    return NoDeEntrada(
        no=no, caminho_sysfs=f"/sys/{no}", hub=hub, numero=int(no.rpartition("port")[2]),
        estado="" if aparelho else "not attached", par=par, aparelho=aparelho,
        velocidade_mbps=mbps,
    )


def _clicar(seletor: str) -> str:
    alvo = json.dumps(seletor)
    return (f"(function(){{const b=document.querySelector({alvo});"
            f"if(!b){{return 'sem ' + {alvo};}} b.click(); return 'clicou';}})()")


@recolhe_a_pagina
def _na_pagina(passos: list[str]) -> tuple[list[str], list[dict[str, Any]]]:
    from tests.conftest import exigir_gi_real

    exigir_gi_real("abre a página num WebKit")
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica — o WebKit não abre")
    from hefesto_dualsense4unix.interface import hefesto_vivo

    mensagens: list[dict[str, Any]] = []
    respostas: list[str] = []
    ucm = WebKit2.UserContentManager()
    ucm.register_script_message_handler("hefesto")
    ucm.connect("script-message-received::hefesto",
                lambda _u, r: mensagens.append(json.loads(r.get_js_value().to_string())))
    view = WebKit2.WebView.new_with_user_content_manager(ucm)
    janela = Gtk.OffscreenWindow()
    janela.set_default_size(1200, 900)
    janela.add(view)
    janela.show_all()
    fila = [hefesto_vivo.BOOTSTRAP, *passos]

    def seguinte() -> bool:
        if not fila:
            GLib.timeout_add(400, lambda: (Gtk.main_quit(), False)[1])
            return False
        js = fila.pop(0)

        def respondeu(v: Any, res: Any, _u: Any = None) -> None:
            try:
                respostas.append(v.evaluate_javascript_finish(res).to_string())
            except Exception as erro:
                respostas.append(f"ERRO {erro}")
            GLib.idle_add(seguinte)

        view.evaluate_javascript(js, -1, None, None, None, respondeu, None)
        return False

    def carregou(_v: Any, evento: Any) -> None:
        if evento == WebKit2.LoadEvent.FINISHED:
            seguinte()

    view.connect("load-changed", carregou)
    view.load_uri(onde.pagina(arranjo_desta_maquina.PAGINA, publicado=True).as_uri())
    guarda = GLib.timeout_add(30000, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        GLib.source_remove(guarda)
        janela.destroy()
    assert len(respostas) == len(passos) + 1, f"o WebKit parou no meio: {respostas}"
    assert respostas[0] == "ok", f"o BOOTSTRAP do piloto não instalou: {respostas[0]}"
    return respostas[1:], mensagens


def _entregar() -> str:
    veio = arranjo_desta_maquina.arranjo(carregar=carregar_maquina, ler_o_barramento=_censo)
    assert veio is not None
    return f"window.hefestoArranjo({json.dumps(veio, ensure_ascii=False)})"


