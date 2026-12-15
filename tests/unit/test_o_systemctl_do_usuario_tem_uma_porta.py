from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from hefesto_dualsense4unix.app.actions import daemon_actions
from hefesto_dualsense4unix.cli import cmd_doctor
from hefesto_dualsense4unix.utils import systemctl_do_usuario as porta

RAIZ = Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix"
TETO = 12


def _arquivos_com_systemctl() -> list[str]:
    return sorted(
        str(arquivo.relative_to(RAIZ))
        for arquivo in RAIZ.rglob("*.py")
        if '"systemctl"' in arquivo.read_text(encoding="utf-8", errors="replace")
    )


def test_o_systemctl_nao_ganha_arquivo_novo():
    achados = _arquivos_com_systemctl()
    assert len(achados) <= TETO, achados


def test_o_teto_acompanha_a_queda():
    assert len(_arquivos_com_systemctl()) == TETO, "baixe o TETO para o número medido"


def test_as_acoes_e_o_doctor_so_chamam_pela_porta():
    for modulo in (daemon_actions, cmd_doctor):
        texto = Path(modulo.__file__).read_text(encoding="utf-8")
        assert '"systemctl"' not in texto, modulo.__name__


@pytest.fixture
def pedidos(monkeypatch):
    vistos: list[tuple[list[str], dict]] = []

    def rodar(argv, **opcoes):
        vistos.append((list(argv), opcoes))
        return subprocess.CompletedProcess(argv, 0, stdout="7\n", stderr="")

    monkeypatch.setattr(porta.subprocess, "run", rodar)
    return vistos


def test_a_porta_poe_o_usuario_o_prazo_e_o_texto(pedidos):
    feito = porta.systemctl_do_usuario(["is-active", "x.service"], prazo=2.5)
    assert feito.stdout == "7\n"
    argv, opcoes = pedidos[0]
    assert argv == ["systemctl", "--user", "is-active", "x.service"]
    assert opcoes == {"capture_output": True, "text": True, "check": False, "timeout": 2.5}


def test_o_invoke_guarda_o_prazo_por_verbo_e_o_estouro(pedidos, monkeypatch):
    daemon_actions.invoke_systemctl(["restart", "x.service"], capture=True)
    argv, opcoes = pedidos[0]
    assert argv == ["systemctl", "--user", "restart", "x.service"]
    assert opcoes["timeout"] == daemon_actions.prazo_do_systemctl(["restart"])
    assert opcoes["capture_output"] is True

    def estoura(argv, **_opcoes):
        raise subprocess.TimeoutExpired(argv, 1.0)

    monkeypatch.setattr(porta.subprocess, "run", estoura)
    feito = daemon_actions.invoke_systemctl(["status"])
    assert feito is not None and feito.returncode == daemon_actions.PRAZO_ESTOURADO_RC

    def falta(argv, **_opcoes):
        raise FileNotFoundError("systemctl")

    monkeypatch.setattr(porta.subprocess, "run", falta)
    assert daemon_actions.invoke_systemctl(["status"]) is None


def test_o_doctor_le_as_voltas_pela_porta(pedidos):
    cmd_doctor._linha_das_voltas_sozinho()
    argv, opcoes = pedidos[0]
    assert argv[:3] == ["systemctl", "--user", "show"]
    assert "--property=NRestarts" in argv
    assert opcoes["timeout"] == cmd_doctor._PRAZO_DO_SYSTEMCTL_S


def test_a_guarda_do_steam_input_se_mede_pela_porta(pedidos):
    daemon_actions.medir_guarda_do_steam_input()
    argv, opcoes = pedidos[0]
    assert argv[:4] == ["systemctl", "--user", "show", daemon_actions.GUARDA_STEAM_INPUT_TIMER]
    assert opcoes["timeout"] == 5
