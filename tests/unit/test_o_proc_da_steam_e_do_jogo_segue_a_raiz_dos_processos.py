"""A pergunta da Steam e a do jogo aberto leem a tabela de processos pela raiz injetável.

`HEFESTO_RAIZ_PROC` aponta uma raiz de mentira; nenhuma pergunta sem argumento varre o `/proc`
de verdade, onde está a Steam e o jogo de quem roda a suíte.
"""
from __future__ import annotations

import builtins
import io
import os
import shutil
import signal
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import quem_o_jogo_le as qjl
from hefesto_dualsense4unix.integrations import steam_launch_options as slo

PID_STEAM = "4100"
PID_JOGO = "4200"
PID_FILHO = "4300"


def _processo(raiz: Path, pid: str, *, comm: str, cmdline: str = "", environ: str = "",
              pai: int = 1) -> None:
    pasta = raiz / pid
    pasta.mkdir(parents=True)
    (pasta / "comm").write_text(comm + "\n", encoding="utf-8")
    (pasta / "cmdline").write_bytes(cmdline.replace(" ", "\0").encode() + b"\0")
    (pasta / "environ").write_bytes(environ.replace(" ", "\0").encode() + b"\0")
    (pasta / "status").write_text(f"Uid:\t{os.getuid()}\t{os.getuid()}\n", encoding="utf-8")
    (pasta / "stat").write_text(f"{pid} ({comm}) S {pai} 0 0 0\n", encoding="utf-8")


@pytest.fixture
def raiz(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    pasta = tmp_path / "proc"
    pasta.mkdir()
    monkeypatch.setenv("HEFESTO_RAIZ_PROC", str(pasta))
    monkeypatch.setattr(qjl, "RAIZ_PROC", None)
    slo.invalidar_varredura_de_proc()
    return pasta


def _com_a_steam(raiz: Path) -> None:
    _processo(
        raiz, PID_STEAM, comm="steam",
        cmdline="/home/x/.steam/ubuntu12_32/steam -silent",
        environ=f"HOME={os.environ['HOME']}",
    )


def _com_o_jogo(raiz: Path) -> None:
    _processo(
        raiz, PID_JOGO, comm="game",
        cmdline="/x/reaper SteamLaunch AppId=4242 -- /x/game",
        environ="STEAM_COMPAT_DATA_PATH=/compat/4242",
    )


def test_a_steam_da_raiz_de_mentira_e_a_que_as_perguntas_veem(raiz: Path) -> None:
    """O-PROC-DA-STEAM-E-DO-JOGO-SEGUE-A-RAIZ-DOS-PROCESSOS-01: cinco perguntas, uma raiz."""
    assert slo.processos_da_steam() == []
    assert slo.steam_de_pe() is False
    _com_a_steam(raiz)

    achados = slo.processos_da_steam()
    assert [(x.pid, x.papel) for x in achados] == [(int(PID_STEAM), "cliente")]
    assert slo.steam_de_pe() is True
    assert slo.steam_running() is True
    assert [x.pid for x in slo.steam_deste_lar()] == [int(PID_STEAM)]
    assert slo.e_deste_lar(int(PID_STEAM)) is True


def test_o_fechar_da_steam_sinaliza_a_steam_da_raiz(
    raiz: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """O-PROC-DA-STEAM-E-DO-JOGO-SEGUE-A-RAIZ-DOS-PROCESSOS-01: o sinal vai a quem a raiz mostra."""
    _com_a_steam(raiz)
    monkeypatch.setattr(shutil, "which", lambda *_a, **_k: None)
    tiros: list[tuple[int, int]] = []

    fechou = slo.stop_steam(dormir=lambda _s: None, sinalizar=lambda p, s: tiros.append((p, s)))

    assert fechou is False
    assert tiros == [(int(PID_STEAM), signal.SIGTERM), (int(PID_STEAM), signal.SIGKILL)]


def _espiar_o_proc_da_maquina(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    lidos: list[str] = []

    def anotando(original: Callable[..., Any]) -> Callable[..., Any]:
        def espiado(caminho: Any = ".", *args: Any, **kwargs: Any) -> Any:
            if isinstance(caminho, (str, os.PathLike)):
                texto = os.fspath(caminho)
                if isinstance(texto, str) and (texto == "/proc" or texto.startswith("/proc/")):
                    lidos.append(texto)
            return original(caminho, *args, **kwargs)

        return espiado

    monkeypatch.setattr(os, "listdir", anotando(os.listdir))
    monkeypatch.setattr(os, "scandir", anotando(os.scandir))
    monkeypatch.setattr(io, "open", anotando(io.open))
    monkeypatch.setattr(builtins, "open", anotando(builtins.open))
    return lidos


def test_a_raiz_vazia_nao_ve_a_steam_nem_o_jogo_de_quem_roda(
    raiz: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """O-PROC-DA-STEAM-E-DO-JOGO-SEGUE-A-RAIZ-DOS-PROCESSOS-01: nenhuma pergunta lê o /proc."""
    lidos = _espiar_o_proc_da_maquina(monkeypatch)

    assert slo.processos_da_steam() == []
    assert slo.steam_de_pe() is False
    assert slo.steam_deste_lar() == []
    assert slo.e_deste_lar(os.getpid()) is False
    assert slo.appids_de_jogo_vivos() == set()
    assert slo.stop_steam(dormir=lambda _s: None, sinalizar=lambda _p, _s: None) is True
    assert qjl.pids_de_jogo() == set()
    assert qjl.descendentes([1]) == []
    assert qjl.seguradores({1: str(raiz / "event0")}) == []
    assert qjl.por_que_conta(
        "jogo", "jogo", pid=os.getpid(), meu_pid=0, compositores=set
    ) == (True, "aplicativo aberto que lê o controle")
    assert qjl.ha_jogo_aberto(raiz_sys=str(raiz), raiz_dev=str(raiz)) is False
    assert lidos == [], sorted(set(lidos))


def test_o_jogo_da_raiz_de_mentira_e_o_que_a_pergunta_ve(raiz: Path) -> None:
    """O-PROC-DA-STEAM-E-DO-JOGO-SEGUE-A-RAIZ-DOS-PROCESSOS-01: o appid e o jogo vêm da raiz."""
    _com_o_jogo(raiz)

    assert slo.appids_de_jogo_vivos() == {4242}
    assert qjl.pids_de_jogo() == {int(PID_JOGO)}
    assert qjl.ha_jogo_aberto(raiz_sys=str(raiz), raiz_dev=str(raiz)) is True


def test_os_descendentes_se_contam_pela_raiz_de_mentira(raiz: Path) -> None:
    """O-PROC-DA-STEAM-E-DO-JOGO-SEGUE-A-RAIZ-DOS-PROCESSOS-01: a cadeia de pais é a da raiz."""
    _com_o_jogo(raiz)
    _processo(raiz, PID_FILHO, comm="filho", pai=int(PID_JOGO))

    assert qjl.descendentes([int(PID_JOGO)]) == [int(PID_FILHO)]


def test_a_raiz_dada_a_mao_vale_mais_que_a_do_ambiente(raiz: Path, tmp_path: Path) -> None:
    """O-PROC-DA-STEAM-E-DO-JOGO-SEGUE-A-RAIZ-DOS-PROCESSOS-01: o argumento explícito manda."""
    _com_a_steam(raiz)
    outra = tmp_path / "outra"
    outra.mkdir()

    assert slo.steam_de_pe(outra) is False
    assert slo.processos_da_steam(outra) == []
    assert qjl.pids_de_jogo(outra) == set()
    assert slo.steam_de_pe() is True
