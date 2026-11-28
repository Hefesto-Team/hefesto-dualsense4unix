"""A-CARGA-DA-PAGINA-NO-WEBKIT-SE-MEDE-POR-DENTRO-01: a linha `[abertura]` diz as parcelas da carga
medidas pelo próprio WebKit.

Medido em 28/11/2026, em cinco aberturas do produto (`--oculta`, lar de mentira, carga da
máquina ~7,8): a primeira pintura levava 4,4 a 4,6 s e o trecho `committed` até `carga` ~3,0 s,
sem que a linha dissesse em que parte da carga o tempo ia. A linha ganha, depois dos marcos,
`dentro do WebKit: arquivo · parse · roteiros · recursos · cor`, lidos de `performance.timing`
pela ponte na primeira pintura (`PERGUNTA_DE_DENTRO`).

No WebKit de verdade, uma página que gasta 300 ms no parse, 300 ms no `DOMContentLoaded` e 300 ms
no `load` tem de aparecer nas três parcelas.

MORDIDAS (28/11/2026, executadas sobre a cura e devolvidas, md5 conferido):

- sem a pergunta na `_contar_a_abertura`: `test_a_linha_traz_as_parcelas_de_dentro`;
- `_dentro_do_webkit` devolvendo vazio: a mesma e `test_as_parcelas_saem_da_leitura`;
- `PARCELAS_DE_DENTRO` sem os roteiros: `test_as_parcelas_saem_da_leitura`;
- a pergunta sem o fim do `DOMContentLoaded`: `test_o_webkit_diz_onde_a_pagina_gasta`;
- sem o prazo (`ESPERA_DA_MEDIDA_DE_DENTRO_MS`) para a página que nunca responde:
  `test_a_pagina_que_nunca_responde_ainda_da_a_linha_no_prazo`.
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

exigir_gi_real("A-CARGA-DA-PAGINA-NO-WEBKIT-SE-MEDE-POR-DENTRO-01")

from hefesto_dualsense4unix.interface import hefesto_vivo as hv

RAIZ = Path(__file__).resolve().parents[2]

LEITURA = json.dumps({"resposta": 4, "interativo": 1200, "dom": 1500, "carga": 3500,
                      "cor": 3600})


def _piloto(ponte: object | None) -> Any:
    relogio = [100.0]
    piloto = SimpleNamespace(_relogio=lambda: relogio[0],
                             _abertura={"piloto": 100.0, "janela": 100.2})
    if ponte is not None:
        piloto.ponte = ponte
    relogio[0] = 104.0
    return piloto


class _Ponte:
    def __init__(self, resposta: str | None, levanta: bool = False) -> None:
        self.resposta, self.levanta = resposta, levanta
        self.perguntas: list[str] = []

    def perguntar(self, js: str, volta: Any) -> None:
        self.perguntas.append(js)
        if self.levanta:
            raise RuntimeError("sem página")
        volta(self.resposta, None)


def _linha(capsys: pytest.CaptureFixture[str]) -> str:
    linhas = [x for x in capsys.readouterr().err.splitlines() if "[abertura]" in x]
    assert len(linhas) == 1, linhas
    return linhas[0]


def test_as_parcelas_saem_da_leitura() -> None:
    assert hv._dentro_do_webkit(LEITURA) == (
        "arquivo 4 · parse 1196 · roteiros 300 · recursos 2000 · cor 3600")


@pytest.mark.parametrize("resposta", [None, "", "isto não é json", "[1, 2]", "{}"])
def test_sem_leitura_a_parcela_diz_traco_e_nunca_inventa(resposta: str | None) -> None:
    dito = hv._dentro_do_webkit(resposta)
    assert dito in ("", "arquivo - · parse - · roteiros - · recursos - · cor -"), dito


def test_a_carga_que_nao_terminou_diz_traco_nos_recursos() -> None:
    leitura = json.dumps({"resposta": 4, "interativo": 100, "dom": 200, "carga": -1,
                          "cor": -1})
    assert hv._dentro_do_webkit(leitura) == (
        "arquivo 4 · parse 96 · roteiros 100 · recursos - · cor -")


def test_a_linha_traz_as_parcelas_de_dentro(capsys: pytest.CaptureFixture[str]) -> None:
    ponte = _Ponte(LEITURA)
    hv.Piloto._contar_a_abertura(_piloto(ponte))
    linha = _linha(capsys)
    assert ponte.perguntas == [hv.PERGUNTA_DE_DENTRO]
    assert linha.endswith(" · dentro do WebKit: arquivo 4 · parse 1196 · roteiros 300 · "
                          "recursos 2000 · cor 3600"), linha
    assert "marcos:" in linha and linha.index("marcos:") < linha.index("dentro do WebKit")


@pytest.mark.parametrize("ponte", [_Ponte(None), _Ponte("lixo"), _Ponte(None, levanta=True)])
def test_a_linha_sai_inteira_quando_a_pagina_nao_responde(
        capsys: pytest.CaptureFixture[str], ponte: _Ponte) -> None:
    hv.Piloto._contar_a_abertura(_piloto(ponte))
    linha = _linha(capsys)
    assert linha.startswith("[abertura] primeira pintura em ") and "marcos:" in linha, linha
    assert "dentro do WebKit" not in linha, linha


def test_a_pagina_que_nunca_responde_ainda_da_a_linha_no_prazo(
        capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    class _Muda(_Ponte):
        def perguntar(self, js: str, volta: Any) -> None:
            self.perguntas.append(js)

    agendados: list[tuple[int, Any]] = []
    monkeypatch.setattr(hv.GLib, "timeout_add", lambda ms, f: agendados.append((ms, f)) or 1)
    hv.Piloto._contar_a_abertura(_piloto(_Muda(None)))
    assert "[abertura]" not in capsys.readouterr().err
    assert [ms for ms, _f in agendados] == [hv.ESPERA_DA_MEDIDA_DE_DENTRO_MS], agendados
    assert agendados[0][1]() is False
    linha = _linha(capsys)
    assert "marcos:" in linha and "dentro do WebKit" not in linha, linha


def test_sem_ponte_a_linha_sai_como_antes(capsys: pytest.CaptureFixture[str]) -> None:
    hv.Piloto._contar_a_abertura(_piloto(None))
    assert "dentro do WebKit" not in _linha(capsys)


def test_a_linha_sai_uma_vez_so(capsys: pytest.CaptureFixture[str]) -> None:
    class _Dupla(_Ponte):
        def perguntar(self, js: str, volta: Any) -> None:
            volta(LEITURA, None)
            volta(LEITURA, None)

    hv.Piloto._contar_a_abertura(_piloto(_Dupla(LEITURA)))
    _linha(capsys)


pytestmark_webkit = pytest.mark.skipif(
    shutil.which("xvfb-run") is None,
    reason="sem `xvfb-run` a janela nasceria na tela de quem roda",
)

_FILHO = textwrap.dedent(
    r"""
    import json, pathlib, sys
    from hefesto_dualsense4unix.interface import hefesto_vivo as hv
    from hefesto_dualsense4unix.interface import janela as jn
    from gi.repository import GLib, Gtk, WebKit2

    pasta = pathlib.Path(sys.argv[1])
    espera = ("function gasta(ms){var t=Date.now();while(Date.now()-t<ms){}}")
    alvo = pasta / "pagina.html"
    alvo.write_text(
        "<!doctype html><html><head><meta charset='utf-8'><title>p</title></head><body>"
        "<p>oi</p><script>" + espera + "gasta(300);</script>"
        "<script>" + espera + "document.addEventListener('DOMContentLoaded',"
        "function(){gasta(300)});window.addEventListener('load',function(){gasta(300)});"
        "</script></body></html>", encoding="utf-8")
    ponte = jn.PonteDaTela(folha=None, tema_de_cores=None, meu_css="", pasta=pasta)
    janela = Gtk.OffscreenWindow()
    janela.add(ponte.view)
    janela.set_default_size(800, 600)
    janela.show_all()
    laco = GLib.MainLoop()
    depois = []
    def acabou(v, ev):
        if ev == WebKit2.LoadEvent.FINISHED:
            GLib.timeout_add(700, lambda: (laco.quit(), False)[1])
    ponte.view.connect("load-changed", acabou)
    ponte.view.load_uri(alvo.as_uri())
    GLib.timeout_add(30000, lambda: (laco.quit(), False)[1])
    laco.run()
    saida = []
    laco2 = GLib.MainLoop()
    ponte.perguntar(hv.PERGUNTA_DE_DENTRO, lambda r, e: (saida.append(r), laco2.quit()))
    GLib.timeout_add(8000, lambda: (laco2.quit(), False)[1])
    laco2.run()
    print("FIM " + json.dumps({"bruto": saida[0] if saida else None,
                               "dito": hv._dentro_do_webkit(saida[0] if saida else None)}),
          flush=True)
    """
)


@pytest.fixture
def lar() -> Iterator[Path]:
    pasta = Path(tempfile.mkdtemp(prefix="abd-"))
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
    for pasta in ("c", "d", "s", "k", "r", "telas"):
        (lar / pasta).mkdir(exist_ok=True)
    (lar / "r").chmod(0o700)
    return env


@pytestmark_webkit
def test_o_webkit_diz_onde_a_pagina_gasta(lar: Path) -> None:
    script = lar / "filho.py"
    script.write_text(_FILHO, encoding="utf-8")
    feito = subprocess.run(
        ["xvfb-run", "-a", "-s", "-screen 0 1280x800x24", sys.executable, str(script),
         str(lar / "telas")],
        env=_ambiente(lar), capture_output=True, text=True, timeout=120, check=False)
    linhas = [x for x in feito.stdout.splitlines() if x.startswith("FIM ")]
    assert linhas, f"o filho não terminou: rc {feito.returncode}\n{feito.stderr[-2000:]}"
    lido = json.loads(json.loads(linhas[-1][4:])["bruto"])
    assert lido["resposta"] >= 0 and lido["cor"] >= 0, lido
    assert lido["interativo"] - lido["resposta"] >= 280, lido
    assert lido["dom"] - lido["interativo"] >= 280, lido
    assert lido["carga"] - lido["dom"] >= 280, lido
    dito = json.loads(linhas[-1][4:])["dito"]
    assert "parse -" not in dito and "roteiros -" not in dito and "recursos -" not in dito, dito
