"""A PRIMEIRA PINTURA NÃO ESPERA O `load` DA PÁGINA (28/11/2026).

A-PRIMEIRA-PINTURA-NAO-ESPERA-O-LOAD-DA-PAGINA-01.

Medido em cinco aberturas da janela (`--oculta`, lar de mentira): a primeira cor sai aos ~0,27 s e
os ~2,8 s seguintes vão entre o `DOMContentLoaded` e o fim do `load` (as duas fontes variáveis e o
resto dos recursos). O piloto só instalava o bootstrap no `FINISHED`, e toda a espera do `load`
entrava na primeira pintura. Com a cura, a janela (e o piloto) se confirmam no `DOMContentLoaded`:
um roteiro injetado no `END` avisa pelo canal selado, e o `FINISHED` da mesma carga não repete.

MORDIDAS (28/11/2026, executadas sobre a cura e devolvidas, md5 conferido):

- tirar o `if self._dom_cedo` do `FINISHED` (janela ou piloto):
  `test_o_dom_e_o_fim_da_mesma_carga_valem_uma_vez` reprova com duas chegadas;
- tirar o `adiantar_no_dom=True` do piloto: `test_o_piloto_pede_a_confirmacao_no_dom` reprova;
- trocar `UserScriptInjectionTime.END` por `START`: `test_o_webkit_confirma_no_dom_antes_do_load`
  reprova (o DOM ainda `loading`).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tests.conftest import exigir_gi_real

exigir_gi_real("A-PRIMEIRA-PINTURA-NAO-ESPERA-O-LOAD-DA-PAGINA-01")

from gi.repository import WebKit2

from hefesto_dualsense4unix.interface import hefesto_vivo as hv
from hefesto_dualsense4unix.interface import janela as jn

RAIZ = Path(__file__).resolve().parents[2]
EVENTO = WebKit2.LoadEvent


def _piloto() -> Any:
    chegadas: list[str] = []
    piloto = SimpleNamespace(
        _dom_cedo=False, _fim_visto=False, _relogio=lambda: 1.0, _abertura={"piloto": 0.0},
        view=SimpleNamespace(get_uri=lambda: "file:///x/01-jogar.html"),
    )
    piloto._a_pagina_chegou = lambda: chegadas.append("chegou")
    piloto.chegadas = chegadas
    return piloto


def _janela() -> Any:
    chegadas: list[str] = []
    tela = SimpleNamespace(_dom_cedo=False, _fim_visto=False, _ao_dom_pronto_de_fora=None)
    tela._a_pagina_chegou = lambda: chegadas.append("chegou")
    tela.chegadas = chegadas
    return tela


def _carga(dono: Any, classe: Any, passos: list[str]) -> None:
    for passo in passos:
        if passo == "dom":
            classe._o_dom_chegou(dono)
        else:
            classe._carregou(dono, None, getattr(EVENTO, passo))


@pytest.mark.parametrize(("passos", "esperado"), [
    (["COMMITTED", "dom", "FINISHED"], 1),
    (["COMMITTED", "FINISHED", "dom"], 1),
    (["COMMITTED", "FINISHED"], 1),
    (["COMMITTED", "dom", "dom", "FINISHED"], 1),
    (["COMMITTED", "dom", "FINISHED", "COMMITTED", "dom", "FINISHED"], 2),
    (["COMMITTED", "FINISHED", "COMMITTED", "FINISHED"], 2),
])
def test_o_dom_e_o_fim_da_mesma_carga_valem_uma_vez(passos: list[str], esperado: int) -> None:
    """O piloto e a janela confirmam a carga UMA vez, venha o DOM antes ou depois do fim."""
    piloto = _piloto()
    _carga(piloto, hv.Piloto, passos)
    assert len(piloto.chegadas) == esperado, (passos, piloto.chegadas)
    tela = _janela()
    _carga(tela, jn.JanelaDaAba, passos)
    assert len(tela.chegadas) == esperado, (passos, tela.chegadas)


def test_o_dom_avisa_quem_pediu_de_fora() -> None:
    tela = _janela()
    avisos: list[str] = []
    tela._ao_dom_pronto_de_fora = lambda: avisos.append("dom")
    _carga(tela, jn.JanelaDaAba, ["COMMITTED", "dom", "FINISHED"])
    assert avisos == ["dom"]
    outra = _janela()
    outra._ao_dom_pronto_de_fora = lambda: avisos.append("de novo")
    _carga(outra, jn.JanelaDaAba, ["COMMITTED", "FINISHED", "dom"])
    assert avisos == ["dom"], "o DOM que chega depois do FINISHED não vale"


def test_a_mensagem_do_dom_nao_vira_gesto() -> None:
    ponte = jn.PonteDaTela.__new__(jn.PonteDaTela)
    avisos: list[str] = []
    gestos: list[dict[str, Any]] = []
    ponte._ao_dom_pronto = lambda: avisos.append("dom")
    ponte._ao_receber = gestos.append
    ponte.recusas = []
    ponte._ao_recusar = None
    ponte.receber_texto(json.dumps({jn.MENSAGEM_DO_DOM_PRONTO: 1}))
    assert avisos == ["dom"] and gestos == []
    ponte.receber_texto(json.dumps({"gesto": "x"}))
    assert avisos == ["dom"] and gestos == [{"gesto": "x"}]


def test_o_roteiro_do_dom_fala_pelo_canal_da_ponte() -> None:
    roteiro = jn.roteiro_do_dom_pronto("hefesto")
    assert 'messageHandlers' in roteiro and '"hefesto"' in roteiro
    assert jn.MENSAGEM_DO_DOM_PRONTO in roteiro


def test_o_piloto_pede_a_confirmacao_no_dom() -> None:
    """O piloto passa `adiantar_no_dom=True` à janela; sem ele o roteiro do DOM nem entra."""
    fonte = Path(hv.__file__).read_text(encoding="utf-8")
    trecho = fonte.split("self.tela = JanelaDaAba(", 1)[1].split("esperar_a_pintura=True", 1)[0]
    assert "adiantar_no_dom=True" in trecho and "ao_dom_pronto=self._o_dom_chegou" in trecho


pytestmark_webkit = pytest.mark.skipif(
    shutil.which("xvfb-run") is None,
    reason="sem `xvfb-run` a janela nasceria na tela de quem roda",
)

ATRASO_DO_RECURSO_S = 1.5

_FILHO = textwrap.dedent(
    r"""
    import http.server, json, pathlib, sys, threading, time
    from hefesto_dualsense4unix.interface import janela as jn
    from gi.repository import GLib, Gtk, WebKit2

    pasta = pathlib.Path(sys.argv[1])
    adiantar = sys.argv[2] == "1"
    atraso = float(sys.argv[3])

    class Lento(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            time.sleep(atraso)
            corpo = bytes.fromhex(
                "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
                "0000000d49444154789c6360000002000001e221bc330000000049454e44ae426082")
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)
        def log_message(self, *a):
            pass

    servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Lento)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    alvo = pasta / "pagina.html"
    alvo.write_text(
        "<!doctype html><meta charset='utf-8'><title>Prova do DOM</title><body>"
        "<button data-gesto='ir'>Ir</button><b data-campo='nome'>x</b>"
        "<script>var t=Date.now();while(Date.now()-t<800){}</script>"
        "<script>document.addEventListener('DOMContentLoaded',function(){"
        "window.webkit.messageHandlers.hefesto.postMessage("
        "JSON.stringify({fim_do_parse:1}))});</script>"
        "<img src='http://127.0.0.1:%d/lento.png'></body>" % servidor.server_address[1],
        encoding="utf-8")
    t0 = time.monotonic()
    marcas = {"carregou": [], "fim": [], "dom": [], "parse": []}
    estado = {}

    def gesto(objeto):
        if objeto.get("fim_do_parse"):
            marcas["parse"].append(time.monotonic() - t0)

    def carregou():
        marcas["carregou"].append(time.monotonic() - t0)
        tela.ponte.perguntar("document.readyState", lambda r, e: estado.setdefault("pronto", r))

    tela = jn.JanelaDaAba(arquivo=alvo, titulo_esperado=None, ao_carregar=carregou,
                          ao_receber=gesto, adiantar_no_dom=adiantar, oculta=True,
                          ao_dom_pronto=lambda: marcas["dom"].append(time.monotonic() - t0))
    def visto(_v, ev):
        if ev == WebKit2.LoadEvent.FINISHED:
            marcas["fim"].append(time.monotonic() - t0)
            GLib.timeout_add(1200, Gtk.main_quit)
    tela.view.connect("load-changed", visto)
    GLib.timeout_add(40000, Gtk.main_quit)
    Gtk.main()
    print("FIM " + json.dumps({**marcas, **estado}), flush=True)
    """
)


@pytest.fixture
def lar() -> Iterator[Path]:
    pasta = Path(tempfile.mkdtemp(prefix="pnl-", dir="/tmp"))
    yield pasta
    shutil.rmtree(pasta, ignore_errors=True)


def _ambiente(lar: Path) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items()
           if k not in {"DISPLAY", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "PULSE_SERVER",
                        "PIPEWIRE_REMOTE", "HEFESTO_SEM_JANELA", "HEFESTO_NA_TELA",
                        "http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"}}
    env.update(
        HOME=str(lar), XDG_CONFIG_HOME=str(lar / "c"), XDG_DATA_HOME=str(lar / "d"),
        XDG_STATE_HOME=str(lar / "s"), XDG_CACHE_HOME=str(lar / "k"),
        XDG_RUNTIME_DIR=str(lar / "r"), GDK_BACKEND="x11", no_proxy="*",
        DBUS_SYSTEM_BUS_ADDRESS=f"unix:path={lar / 'r' / 'sem-barramento'}",
        HEFESTO_BROKER_SOCKET=str(lar / "r" / "sem-broker.sock"),
        PYTHONPATH=str(RAIZ / "src"), PYTHONDONTWRITEBYTECODE="1", PYTHONUNBUFFERED="1",
    )
    for pasta in ("c", "d", "s", "k", "r", "p"):
        (lar / pasta).mkdir(exist_ok=True)
    (lar / "r").chmod(0o700)
    return env


def _abrir(lar: Path, adiantar: bool) -> dict[str, Any]:
    script = lar / "filho.py"
    script.write_text(_FILHO, encoding="utf-8")
    feito = subprocess.run(
        ["xvfb-run", "-a", "-s", "-screen 0 1280x800x24", sys.executable, str(script),
         str(lar / "p"), "1" if adiantar else "0", str(ATRASO_DO_RECURSO_S)],
        env=_ambiente(lar), capture_output=True, text=True, timeout=120, check=False)
    linhas = [x for x in feito.stdout.splitlines() if x.startswith("FIM ")]
    assert linhas, f"o filho não terminou: rc {feito.returncode}\n{feito.stderr[-2000:]}"
    lido: dict[str, Any] = json.loads(linhas[-1][4:])
    return lido


@pytestmark_webkit
def test_o_webkit_confirma_no_dom_antes_do_load(lar: Path) -> None:
    """Com um recurso de 1,5 s, a janela se confirma no DOM (`interactive`), uma vez, bem antes do
    `FINISHED`, e nunca antes do fim do parse (um parse de 0,8 s o separa de um aviso no
    `START`)."""
    lido = _abrir(lar, adiantar=True)
    assert len(lido["carregou"]) == 1, lido
    assert len(lido["fim"]) == 1, lido
    assert lido["fim"][0] - lido["carregou"][0] >= ATRASO_DO_RECURSO_S * 0.6, lido
    assert lido.get("pronto") == "interactive", lido
    assert len(lido["dom"]) == 1 and len(lido["parse"]) == 1, lido
    assert lido["dom"][0] >= lido["parse"][0] - 0.3, (
        f"o aviso do DOM saiu {lido['parse'][0] - lido['dom'][0]:.2f} s antes do fim do parse: "
        f"{lido}")


@pytestmark_webkit
def test_sem_adiantar_a_confirmacao_espera_o_fim(lar: Path) -> None:
    """O controle: sem `adiantar_no_dom` a confirmação sai depois do `FINISHED`, como sempre."""
    lido = _abrir(lar, adiantar=False)
    assert len(lido["carregou"]) == 1 and len(lido["fim"]) == 1, lido
    assert lido["carregou"][0] >= lido["fim"][0], lido
    assert lido.get("pronto") == "complete", lido
