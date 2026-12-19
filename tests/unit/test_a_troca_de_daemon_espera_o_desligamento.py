from __future__ import annotations

import importlib
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from hefesto_dualsense4unix.daemon import launch_env
from hefesto_dualsense4unix.mods import instalador
from hefesto_dualsense4unix.utils import processos, single_instance, tela_de_mentira


DESLIGAMENTO_LENTO_S = 3.0

_FILHO_QUE_DESLIGA_DEVAGAR = (
    "import signal, sys, time\n"
    "from hefesto_dualsense4unix.utils import single_instance\n"
    "def _desliga(*_):\n"
    f"    time.sleep({DESLIGAMENTO_LENTO_S})\n"
    "    sys.exit(0)\n"
    "signal.signal(signal.SIGTERM, _desliga)\n"
    "single_instance.acquire_or_takeover(sys.argv[1])\n"
    "time.sleep(60)\n"
)


@pytest.fixture
def runtime_isolado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    berco = tmp_path / "runtime"
    berco.mkdir()
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(berco))
    from hefesto_dualsense4unix.utils import xdg_paths

    importlib.reload(xdg_paths)
    importlib.reload(single_instance)
    assert xdg_paths.runtime_dir().parent == berco
    return berco


def test_o_predecessor_que_desliga_devagar_sai_limpo_e_nao_leva_sigkill(
    runtime_isolado: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(single_instance, "_is_hefesto_dualsense4unix_process", lambda pid: True)
    pid_file = runtime_isolado / "hefesto-dualsense4unix" / "daemon.pid"
    filho = subprocess.Popen([sys.executable, "-c", _FILHO_QUE_DESLIGA_DEVAGAR, "daemon"])
    try:
        limite = time.monotonic() + 20
        while not (pid_file.exists() and pid_file.read_text().strip() == str(filho.pid)):
            assert filho.poll() is None, f"o filho saiu antes do lock ({filho.returncode})"
            assert time.monotonic() < limite, "o filho não escreveu o pid file"
            time.sleep(0.05)

        inicio = time.monotonic()
        novo = single_instance.acquire_or_takeover("daemon")
        espera = time.monotonic() - inicio

        assert novo == os.getpid()
        codigo = filho.wait(timeout=10)
        assert codigo == 0, (
            f"o predecessor devia terminar o desligamento e sair limpo, saiu com {codigo} "
            f"(SIGKILL = {-signal.SIGKILL})"
        )
        assert espera >= DESLIGAMENTO_LENTO_S - 0.5, "a troca não esperou o desligamento"
        assert pid_file.read_text().strip() == str(novo)
    finally:
        if filho.poll() is None:
            filho.kill()
        filho.wait(timeout=5)
        single_instance.release("daemon")


FONTE = Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix"
TETO_DE_QUEM_PERGUNTA = 3
_PERGUNTA = re.compile(r"os\.kill\([^,]+, 0\)")


def _arquivos_que_perguntam() -> list[str]:
    return sorted(
        str(arquivo.relative_to(FONTE))
        for arquivo in FONTE.rglob("*.py")
        if _PERGUNTA.search(arquivo.read_text(encoding="utf-8", errors="replace"))
    )


def test_a_pergunta_do_pid_vivo_mora_em_tres_arquivos_e_o_teto_acompanha_a_queda() -> None:
    assert len(_arquivos_que_perguntam()) == TETO_DE_QUEM_PERGUNTA, _arquivos_que_perguntam()


def test_o_proprio_processo_esta_vivo() -> None:
    assert processos.pid_vivo(os.getpid()) is True


@pytest.mark.parametrize("pid", [None, 0, -1])
def test_o_pid_que_nao_e_de_processo_esta_morto(
    pid: int | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    chamadas: list[int] = []
    monkeypatch.setattr(processos.os, "kill", lambda p, _sinal: chamadas.append(p))
    assert processos.pid_vivo(pid) is False
    assert chamadas == []


@pytest.mark.parametrize(
    ("erro", "esperado"),
    [(ProcessLookupError(), False), (PermissionError(), True), (OSError(22, "x"), False)],
)
def test_cada_erro_do_sinal_tem_a_sua_resposta(
    erro: OSError, esperado: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    def recusa(_pid: int, _sinal: int) -> None:
        raise erro

    monkeypatch.setattr(processos.os, "kill", recusa)
    assert processos.pid_vivo(4321) is esperado


@pytest.mark.parametrize(
    ("modulo", "nome"),
    [(launch_env, "pid_is_alive"), (tela_de_mentira, "_vivo"), (instalador, "_pid_vivo")],
)
def test_os_tres_nomes_antigos_respondem_pelo_dono_e_o_pid_zero_esta_morto(
    modulo: object, nome: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    pergunta = getattr(modulo, nome)
    assert pergunta(0) is False
    vistos: list[int | None] = []

    def dono(pid: int | None) -> bool:
        vistos.append(pid)
        return True

    monkeypatch.setattr(modulo, "pid_vivo", dono)
    assert pergunta(4321) is True
    assert vistos == [4321]
