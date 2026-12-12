from __future__ import annotations

import json
import pathlib
import subprocess
import sys
from types import SimpleNamespace
from typing import Any

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
INTERFACE = RAIZ / "src/hefesto_dualsense4unix/interface"
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(INTERFACE))

from tests.conftest import exigir_gi_real

exigir_gi_real("importa `interface.hefesto_vivo`, que carrega o GTK e o WebKit")

import hefesto_vivo as hv

from hefesto_dualsense4unix.interface import frases_banidas as fb
from hefesto_dualsense4unix.interface.pacotes import Contexto
from hefesto_dualsense4unix.interface.pacotes import a09_sistema as a09
from tests.unit import servico_de_mentira

PAGINA = "09-sistema.html"
CAMPO = a09.REGISTRO

FIXTURE = RAIZ / "tests/fixtures/state_full_quatro_controles.json"

STATUS = ("● hefesto-dualsense4unix.service - Hefesto\n"
          "     Loaded: loaded\n"
          "     Active: active (running)")


def _diario_sintetico(modo: str) -> str:
    linhas = []
    for n, via in ((1, "usb"), (2, "usb"), (3, "bt"), (4, "bt")):
        endereco = f"aa:bb:cc:00:00:0{n}"
        linhas.append(f"backend_conectado uniq={endereco} transport={via} player={n}")
        if modo == "dualsense":
            linhas.append(f"uhid_device_created mac={endereco} transport={via}")
        else:
            linhas.append(f"gamepad_emulado backend=uinput uniq={endereco} modo=xbox")
    return "\n".join(linhas)


@pytest.fixture
def limpo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hv, "_TEXTOS_LIDOS_PELO_FUNIL", {})
    monkeypatch.setattr(hv, "_BANIDAS_JA_DENUNCIADAS", set())
    monkeypatch.setattr(fb, "_CITADOS", {})


@pytest.fixture
def servico(monkeypatch: pytest.MonkeyPatch, limpo: None) -> dict[str, Any]:
    estado: dict[str, Any] = {"modo": "dualsense", "comandos": []}

    def run(argv: Any, *a: Any, **k: Any) -> Any:
        estado["comandos"].append(list(argv))
        if not argv or argv[0] != "journalctl":
            raise AssertionError(f"a régua chamou um comando de verdade: {argv}")
        return SimpleNamespace(stdout=_diario_sintetico(estado["modo"]) + "\n",
                               stderr="", returncode=0)

    monkeypatch.setattr(subprocess, "run", run)
    servico_de_mentira.instalar(
        SimpleNamespace(_systemctl_status_text=lambda unidade: STATUS), monkeypatch,
        so_o_que_declara=True)
    return estado


def _estado() -> dict[str, Any]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _painel() -> str:
    return a09._repouso_do_painel(_estado())


@pytest.mark.o_diario_de_verdade
@pytest.mark.parametrize("modo", ["dualsense", "xbox"])
def test_o_diario_citado_nao_denuncia(servico: dict[str, Any], modo: str,
                                      capsys: pytest.CaptureFixture[str]) -> None:
    servico["modo"] = modo
    painel = _painel()
    assert "Registro do serviço" in painel and "uniq=aa:bb:cc" in painel, painel
    hv._json({"mesa": {CAMPO: painel}}, pagina=PAGINA)
    erro = capsys.readouterr().err
    assert "[texto banido]" not in erro, erro
    assert [c[0] for c in servico["comandos"]] == ["journalctl"]


def test_a_frase_do_produto_no_mesmo_campo_continua_lida(
        servico: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    diario = a09._diario()
    painel = "O gesto mexeu no uinput do controle.\n\nRegistro do serviço\n" + diario
    hv._json({"mesa": {CAMPO: painel}}, pagina=PAGINA)
    erro = capsys.readouterr().err
    assert f"[texto banido] 'uinput' em {PAGINA} · {CAMPO}" in erro, erro
    assert "'MAC'" not in erro and "'uniq'" not in erro, erro


def test_a_denuncia_diz_a_pagina_e_o_campo(
        limpo: None, capsys: pytest.CaptureFixture[str]) -> None:
    hv._json({"colunas": {"p1": {"aviso-texto": ["o hidraw caiu"]}}},
             pagina="02-controles.html")
    erro = capsys.readouterr().err
    assert "[texto banido] 'hidraw' em 02-controles.html · aviso-texto" in erro, erro


def test_dois_trechos_no_mesmo_valor_saem_os_dois(
        limpo: None, capsys: pytest.CaptureFixture[str]) -> None:
    hv._json({"mesa": {"aviso": "o MAC e o uniq do controle"}}, pagina=PAGINA)
    erro = capsys.readouterr().err
    assert f"'MAC' em {PAGINA} · aviso" in erro, erro
    assert f"'uniq' em {PAGINA} · aviso" in erro, erro


def test_dois_donos_da_mesma_palavra_saem_os_dois(
        limpo: None, capsys: pytest.CaptureFixture[str]) -> None:
    hv._json({"mesa": {"a": "o MAC do controle"}}, pagina=PAGINA)
    hv._json({"mesa": {"b": "outro MAC"}}, pagina=PAGINA)
    hv._json({"mesa": {"b": "outro MAC, de novo"}}, pagina=PAGINA)
    erro = capsys.readouterr().err
    assert f"'MAC' em {PAGINA} · a" in erro, erro
    assert f"'MAC' em {PAGINA} · b" in erro, erro
    assert erro.count("[texto banido]") == 2, erro


def test_a_citacao_nao_muda_um_byte(servico: dict[str, Any],
                                    monkeypatch: pytest.MonkeyPatch) -> None:
    marcado = _painel()
    carga = {"mesa": {CAMPO: marcado}}
    assert hv._json(carga, pagina=PAGINA) == json.dumps(
        carga, ensure_ascii=False, default=str)

    copiado: list[str] = []
    monkeypatch.setattr(a09, "_por_na_area_de_transferencia",
                        lambda texto: copiado.append(texto) or True)
    monkeypatch.setattr(a09, "_faixa_lenta", lambda *a, **k: (
        None, None, None, None, _painel()))
    monkeypatch.setattr(a09, "_PAINEL", [None])
    ctx = Contexto(state=_estado(), mesa=[], conectados=[], estados={})
    a09.copiar_registro(ctx, {}, None)

    monkeypatch.setattr(fb, "citar", lambda texto: texto)
    sem_marca = _painel()
    assert marcado == sem_marca
    a09.copiar_registro(ctx, {}, None)
    assert len(copiado) == 2 and copiado[0] == copiado[1], copiado


@pytest.mark.o_diario_de_verdade
def test_as_frases_do_produto_no_diario_nao_sao_citacao(
        servico: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: SimpleNamespace(
        stdout="", stderr="", returncode=0))
    vazio = a09._diario()
    assert vazio.endswith("está vazio."), vazio
    assert vazio not in fb.citados()


def test_o_funil_sem_pagina_continua_devolvendo_o_mesmo_json(limpo: None) -> None:
    carga = {"mesa": {"a": "é", "b": [1, None, "x"]}, "fita": ""}
    assert hv._json(carga) == json.dumps(carga, ensure_ascii=False, default=str)
