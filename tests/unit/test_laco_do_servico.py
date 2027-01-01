from __future__ import annotations

import asyncio
import builtins
import os
import stat
from collections.abc import Iterator
from pathlib import Path
from typing import Any
import pytest
from hefesto_dualsense4unix.daemon import main as daemon_main
from hefesto_dualsense4unix.daemon.lifecycle import Daemon
from hefesto_dualsense4unix.daemon.lifecycle import DaemonConfig
from hefesto_dualsense4unix.daemon.lifecycle import IpcIndisponivel
from hefesto_dualsense4unix.testing import FakeController
from hefesto_dualsense4unix.utils import chave
import threading
import time
from collections.abc import Callable
from types import SimpleNamespace
from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.daemon import lifecycle
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems import mouse
from hefesto_dualsense4unix.daemon.subsystems.big_picture import BigPicture
from hefesto_dualsense4unix.daemon.subsystems.coop import get_coop_manager
from hefesto_dualsense4unix.integrations import a_acl_do_login
import contextlib
from tests.unit.o_alto_falante_que_toca import todo_alto_falante_toca
import gc
from hefesto_dualsense4unix.core import escritor_cru as ec
from hefesto_dualsense4unix.daemon import connection as cn
from hefesto_dualsense4unix.integrations.quem_segura_o_pad import VigiaDosNos
from types import MethodType
from hefesto_dualsense4unix.daemon import lifecycle as lc
from hefesto_dualsense4unix.daemon.subsystems import hotkey as hk
from hefesto_dualsense4unix.daemon.subsystems.vigia_do_laco import POOL_DE_FUNDO
from hefesto_dualsense4unix.daemon.subsystems.vigia_do_laco import PoolQueDizQuem
from hefesto_dualsense4unix.integrations.eleicao_de_microfone import ResultadoDaEleicao
import importlib
import re
import signal
import subprocess
import sys
from hefesto_dualsense4unix.daemon import launch_env
from hefesto_dualsense4unix.mods import instalador
from hefesto_dualsense4unix.utils import processos
from hefesto_dualsense4unix.utils import single_instance
from hefesto_dualsense4unix.utils import tela_de_mentira
import json
import socket
from unittest.mock import MagicMock
from hefesto_dualsense4unix.core.events import EventTopic
from hefesto_dualsense4unix.daemon.context import DaemonContext
from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
from hefesto_dualsense4unix.daemon.subsystems.metrics import ENV_METRICS_PORT
from hefesto_dualsense4unix.daemon.subsystems.metrics import MetricsCollector
from hefesto_dualsense4unix.daemon.subsystems.metrics import MetricsSubsystem
from hefesto_dualsense4unix.daemon.udp_server import UdpHandler
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from typer.testing import CliRunner
from hefesto_dualsense4unix.cli.cmd_metrics import app
from hefesto_dualsense4unix.utils import session
from hefesto_dualsense4unix.core import physical_report_reader as prr
from hefesto_dualsense4unix.core.ds_output_report import BT_INPUT_CRC_SEED
from hefesto_dualsense4unix.core.ds_output_report import bt_crc32
from hefesto_dualsense4unix.core.physical_report_reader import INPUT_REPORT_BT_SIZE
from hefesto_dualsense4unix.core.physical_report_reader import MOTION_WINDOW_LEN
from hefesto_dualsense4unix.core.physical_report_reader import PhysicalReportReader
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from dataclasses import field
from hefesto_dualsense4unix.daemon.subsystems import external_identity as ei_mod
from hefesto_dualsense4unix.daemon.subsystems import identity as id_mod
from hefesto_dualsense4unix.daemon.subsystems.identity import ControllerIdentityRegistry
from hefesto_dualsense4unix.core.escritor_cru import SentinelaDeEscritorCru
from hefesto_dualsense4unix.integrations import sinal_da_barra as sb
import urllib.request
from hefesto_dualsense4unix.daemon.subsystems import metrics
from hefesto_dualsense4unix.daemon import ipc_handlers as ih
import itertools
from hefesto_dualsense4unix.daemon.subsystems import coop as co
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.daemon.subsystems import vigia_do_laco as vl
from hefesto_dualsense4unix.utils import logging_config as lg
import faulthandler
from collections.abc import Awaitable
from datetime import datetime
from hefesto_dualsense4unix.daemon.subsystems import autoswitch as sub_autoswitch
from hefesto_dualsense4unix.daemon.subsystems.bt_mic import BtMicSubsystem
from hefesto_dualsense4unix.daemon.subsystems.bt_mic import RegistroDePedidosDeCanal
from hefesto_dualsense4unix.daemon.subsystems.vigia_do_laco import VigiaDoLaco
from hefesto_dualsense4unix.integrations import canal_do_microfone
from hefesto_dualsense4unix.integrations import virtual_pad
from hefesto_dualsense4unix.integrations import window_detect
from hefesto_dualsense4unix.integrations import dualsense_bt_audio as entrada
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.manager import FIO_DO_PERFIL
from hefesto_dualsense4unix.profiles.schema import MatchAny
from hefesto_dualsense4unix.profiles.schema import Profile
from hefesto_dualsense4unix.utils import escrita_inteira
from hefesto_dualsense4unix.utils.texto_do_sysfs import LidoForaDoLaco
from hefesto_dualsense4unix.utils.xdg_paths import ipc_socket_path
from tests.unit.apoio_a_mesa_do_jogo_seguinte import _Pad
import configparser
import io
from structlog.testing import capture_logs
from hefesto_dualsense4unix.cli import cmd_doctor
from hefesto_dualsense4unix.core.evdev_reader import InputDirWatch
from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager
from hefesto_dualsense4unix.utils import sd_notify
from tests.unit import apoio_steam_no_fisico_01_o_jogo_ve_p1_a_p4 as mesa
from tests.unit.apoio_o_laco_mede_o_atraso import JANELA
from tests.unit.apoio_o_laco_mede_o_atraso import _Laco
from tests.unit.apoio_steam_no_fisico_01_o_jogo_ve_p1_a_p4 import nascimentos  # noqa: F401
import ast
import struct
from hefesto_dualsense4unix.core import o_dono_do_evento as ode
from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
from hefesto_dualsense4unix.integrations import no_do_vpad as no_mod
from hefesto_dualsense4unix.integrations.uhid_gamepad import VPAD_HID_PHYS
from hefesto_dualsense4unix.integrations.uhid_gamepad import player_mac
from hefesto_dualsense4unix.integrations.uinput_gamepad import XBOX360_NAME
import logging
import textwrap
from collections import deque
import typer
import structlog
import hefesto_dualsense4unix
from hefesto_dualsense4unix.utils import logging_config as lc_s21
from hefesto_dualsense4unix.utils import memoria_dos_controles as memoria
import html
import errno
import select
from hefesto_dualsense4unix.core import backend_pydualsense
from tests.unit import servico_de_mentira
from hefesto_dualsense4unix.utils import nome_do_fio
from evdev import AbsInfo
from evdev import ecodes
from hefesto_dualsense4unix.core.evdev_reader import EvdevReader
from hefesto_dualsense4unix.core.evdev_reader import EvdevSnapshot
from hefesto_dualsense4unix.core.evdev_reader import normalizar_eixo
from hefesto_dualsense4unix.core.evdev_reader import posicoes_de_eixo
from hefesto_dualsense4unix.core import evdev_reader as er
from hefesto_dualsense4unix.daemon.connection import reconnect_loop
from hefesto_dualsense4unix.integrations import alto_falante_bt as af
from hefesto_dualsense4unix.integrations import ambiente_do_jogo as pacote
from hefesto_dualsense4unix.integrations import jogos_locais
from hefesto_dualsense4unix.integrations import radio_da_mesa as rm
from hefesto_dualsense4unix.integrations import steam_launch_options as slo
from hefesto_dualsense4unix.integrations import steam_launcher as _sl
from hefesto_dualsense4unix.profiles.loader import load_all_profiles
from hefesto_dualsense4unix.utils import migrate_legacy_paths
from hefesto_dualsense4unix.utils import xdg_paths


so_sem_root = pytest.mark.skipif(
    os.geteuid() == 0,
    reason="como root o chmod 000 não nega nada, então a régua não morde",
)


@pytest.fixture
def pasta_sem_leitura(tmp_path: Path) -> Iterator[Path]:
    pasta = tmp_path / "config-fechada"
    pasta.mkdir()
    pasta.chmod(0)
    yield pasta
    pasta.chmod(stat.S_IRWXU)


@so_sem_root
def test_a_pasta_ilegivel_nao_vira_desligado_de_proposito(pasta_sem_leitura: Path) -> None:
    with pytest.raises(chave.PastaIlegivel) as achado:
        chave.motivo_do_desligamento(pasta_sem_leitura)
    assert achado.value.pasta == pasta_sem_leitura
    assert str(pasta_sem_leitura) in str(achado.value)


def _roda_o_main(monkeypatch: pytest.MonkeyPatch) -> int:
    from hefesto_dualsense4unix.utils import migrate_legacy_paths, single_instance

    monkeypatch.setattr(migrate_legacy_paths, "migrate_legacy_paths", lambda: None)
    monkeypatch.setattr(single_instance, "acquire_or_takeover", lambda nome: None)
    monkeypatch.setattr(daemon_main, "build_controller", lambda: FakeController())

    async def com_prazo(coro: Any) -> None:
        await asyncio.wait_for(coro, timeout=5.0)

    monkeypatch.setattr(vl, "vigiado", com_prazo)
    return daemon_main.run_daemon()


@so_sem_root
def test_o_main_sai_com_1_e_a_frase_de_permissao(
    monkeypatch: pytest.MonkeyPatch, pasta_sem_leitura: Path, capsys: pytest.CaptureFixture[str]
) -> None:

    monkeypatch.setattr(xdg_paths, "config_dir", lambda ensure=False: pasta_sem_leitura)
    assert _roda_o_main(monkeypatch) == 1
    erro = capsys.readouterr().err
    assert f"ls -ld {pasta_sem_leitura}" in erro
    assert "permissão" in erro
    assert "desligado pela chave" not in erro


def test_a_chave_de_verdade_continua_com_rc_0(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:

    alvo = chave.caminho_da_chave(tmp_path)
    alvo.write_text("desligado em 2026-10-09 por hefesto-chave\n", encoding="utf-8")
    monkeypatch.setattr(xdg_paths, "config_dir", lambda ensure=False: tmp_path)
    assert _roda_o_main(monkeypatch) == 0
    assert "Para religar:  hefesto-chave on" in capsys.readouterr().err


@pytest.fixture
def runtime_sem_escrita(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    pasta = tmp_path / "run"
    pasta.mkdir()
    pasta.chmod(stat.S_IRUSR | stat.S_IXUSR)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(pasta))
    yield pasta
    pasta.chmod(stat.S_IRWXU)


def _daemon_de_teste() -> Daemon:
    return Daemon(
        controller=FakeController(transport="usb"),
        config=DaemonConfig(
            poll_hz=60, ipc_enabled=True,
            udp_enabled=False, autoswitch_enabled=False,
        ),
    )


@so_sem_root
@pytest.mark.asyncio
async def test_o_ipc_que_nao_abre_derruba_o_run(runtime_sem_escrita: Path) -> None:
    daemon = _daemon_de_teste()
    tarefa = asyncio.create_task(daemon.run())
    try:
        with pytest.raises(IpcIndisponivel) as achado:
            await asyncio.wait_for(asyncio.shield(tarefa), timeout=5.0)
    except TimeoutError:
        daemon.stop()
        await tarefa
        pytest.fail("o daemon ficou no ar sem o socket do IPC")
    assert str(runtime_sem_escrita) in str(achado.value.caminho)
    assert "ls -ld" in achado.value.recado()


@so_sem_root
def test_o_main_sai_com_1_quando_o_ipc_nao_abre(
    monkeypatch: pytest.MonkeyPatch, runtime_sem_escrita: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from hefesto_dualsense4unix.utils import chave as _chave

    monkeypatch.setattr(_chave, "motivo_do_desligamento", lambda: None)
    assert _roda_o_main(monkeypatch) == 1
    erro = capsys.readouterr().err
    assert "ls -ld" in erro
    assert str(runtime_sem_escrita) in erro


def test_o_socket_ocupado_nao_manda_conferir_permissao(tmp_path: Path) -> None:
    sock = tmp_path / "run" / "hefesto.sock"
    ocupado = IpcIndisponivel(sock, RuntimeError(f"socket ocupado por outro daemon em {sock}"))
    assert f"ls -l {sock}" in ocupado.recado()
    assert "ls -ld" not in ocupado.recado()
    negado = IpcIndisponivel(sock, PermissionError(13, "Permission denied"))
    assert f"ls -ld {sock.parent}" in negado.recado()


pytestmark = pytest.mark.skipif(
    os.geteuid() == 0, reason="root grava todo nó: a saída da frente não tem o que medir"
)


_PASSOS = ("mouse", "gamepad", "keyboard")


_PRAZO_S = 3.0


_SEM_ACL = 0o000


class _NoVirtual:

    def __init__(self, nome: str, abertos: set[str]) -> None:
        self.nome = nome
        self._abertos = abertos
        abertos.add(nome)

    def stop(self) -> None:
        self._abertos.discard(self.nome)

    def clicar(self, *_args: Any) -> None:
        ...


class _Mesa:

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.nos = (tmp_path / "uinput", tmp_path / "uhid")
        for no in self.nos:
            no.write_bytes(b"")
            no.chmod(0o600)
        monkeypatch.setattr(a_acl_do_login, "NOS_DO_LOGIN", tuple(map(str, self.nos)))
        monkeypatch.setattr(a_acl_do_login, "_estado_da_conta", lambda _uid: "active")
        monkeypatch.setattr(
            "hefesto_dualsense4unix.utils.session.load_paused_state", lambda: False
        )
        self.abertos: set[str] = set()
        self.subidas: list[str] = []
        self.tabelas = 0
        config = lifecycle.DaemonConfig(
            poll_hz=200, ipc_enabled=False, udp_enabled=False, autoswitch_enabled=False,
            mouse_emulation_enabled=True, gamepad_emulation_enabled=True,
            keyboard_emulation_enabled=True, ps_button_action="none",
            mic_button_toggles_system=False,
        )
        self.daemon = lifecycle.Daemon(
            controller=FakeController(transport="usb", states=[_estado()]),
            bus=EventBus(), store=StateStore(), config=config,
        )
        for passo, campo in (("mouse", "_mouse_device"), ("gamepad", "_gamepad_device"),
                             ("keyboard", "_keyboard_device")):
            partida = self._partida(passo, campo)
            monkeypatch.setattr(self.daemon, f"_start_{_metodo(passo)}", partida)
        monkeypatch.setattr(self.daemon, "_levar_a_tabela_ao_teclado_novo", self._tabela)

    def _partida(self, passo: str, campo: str) -> Callable[[], bool]:
        def _subir() -> bool:
            if getattr(self.daemon, campo) is None:
                self.subidas.append(passo)
                setattr(self.daemon, campo, _NoVirtual(passo, self.abertos))
            return True

        return _subir

    def _tabela(self) -> None:
        self.tabelas += 1

    def modo(self, modo: int) -> None:
        for no in self.nos:
            no.chmod(modo)

    def olhares_abertos(self) -> list[int]:
        inodes = {f"ino:{no.parent.stat().st_ino:x} " for no in self.nos}
        abertos: list[int] = []
        for nome in os.listdir("/proc/self/fdinfo"):
            try:
                with open(f"/proc/self/fdinfo/{nome}", encoding="ascii") as info:
                    linhas = info.read().splitlines()
            except OSError:
                continue
            if any(linha.startswith("inotify ") and any(i in linha for i in inodes)
                   for linha in linhas):
                abertos.append(int(nome))
        return abertos

    def subir_os_tres(self) -> None:
        for passo, campo in (("mouse", "_mouse_device"), ("gamepad", "_gamepad_device"),
                             ("keyboard", "_keyboard_device")):
            self._partida(passo, campo)()


def _metodo(passo: str) -> str:
    return {"mouse": "mouse_emulation", "gamepad": "gamepad_emulation",
            "keyboard": "keyboard_emulation"}[passo]


def _estado() -> ControllerState:
    return ControllerState(
        battery_pct=80, l2_raw=0, r2_raw=0, connected=True,
        transport="usb", buttons_pressed=frozenset(),
    )


async def _ate(condicao: Callable[[], bool]) -> bool:
    prazo = time.monotonic() + _PRAZO_S
    while not condicao():
        if time.monotonic() >= prazo:
            return False
        await asyncio.sleep(0.02)
    return True


async def _soltar(daemon: Any) -> None:
    daemon._stop_event.set()
    tarefa = getattr(daemon, "_o_olhar_da_acl", None) or getattr(daemon, "_a_acl_que_falta", None)
    if tarefa is not None:
        await asyncio.wait_for(tarefa, _PRAZO_S)


def _quantos_fds() -> int:
    return len(os.listdir("/proc/self/fd"))


def _alvo_do_fd(fd: str) -> str:
    with contextlib.suppress(OSError):
        return os.readlink(f"/proc/self/fd/{fd}")
    return ""


def _presos_em(pasta: Path) -> list[str]:
    raiz, prazo = f"{pasta.resolve()}/", time.monotonic() + 2
    while True:
        presos = [n for n in os.listdir("/proc/self/fd") if _alvo_do_fd(n).startswith(raiz)]
        if not presos or time.monotonic() > prazo:
            return presos
        time.sleep(0.02)


async def test_a_saida_da_frente_solta_os_tres_nos(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa = _Mesa(tmp_path, monkeypatch)
    await lifecycle._a_acl_do_login_antes_do_primeiro_no(mesa.daemon)
    mesa.subir_os_tres()
    assert mesa.abertos == set(_PASSOS)
    try:
        await asyncio.sleep(0.1)
        mesa.modo(_SEM_ACL)
        soltou = await _ate(lambda: not mesa.abertos)
        assert soltou, f"a conta saiu da frente e seguiu com os nós abertos: {sorted(mesa.abertos)}"
        assert mesa.daemon._mouse_device is None
        assert mesa.daemon._gamepad_device is None
        assert mesa.daemon._keyboard_device is None
        config = mesa.daemon.config
        assert (config.mouse_emulation_enabled, config.gamepad_emulation_enabled,
                config.keyboard_emulation_enabled) == (True, True, True), (
            "a saída da frente mudou a config: a volta não subiria os mesmos passos"
        )
    finally:
        await _soltar(mesa.daemon)


async def test_a_volta_a_frente_refaz_os_passos_que_a_config_quer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa = _Mesa(tmp_path, monkeypatch)
    await lifecycle._a_acl_do_login_antes_do_primeiro_no(mesa.daemon)
    mesa.subir_os_tres()
    try:
        await asyncio.sleep(0.1)
        mesa.modo(_SEM_ACL)
        assert await _ate(lambda: not mesa.abertos)
        mesa.subidas.clear()
        mesa.modo(0o600)
        voltou = await _ate(lambda: mesa.abertos == set(_PASSOS))
        assert voltou, f"a conta voltou à frente e só subiu {mesa.subidas}"
        assert mesa.subidas == list(_PASSOS)
        assert mesa.tabelas == 1, "o teclado que voltou não recebeu a tabela do perfil"
    finally:
        await _soltar(mesa.daemon)


async def test_cinco_trocas_sem_fd_que_vaze_e_sem_passo_dobrado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa = _Mesa(tmp_path, monkeypatch)
    await asyncio.sleep(0)
    fds_antes = _quantos_fds()
    await lifecycle._a_acl_do_login_antes_do_primeiro_no(mesa.daemon)
    mesa.subir_os_tres()
    try:
        for troca in range(5):
            await asyncio.sleep(0.05)
            mesa.modo(_SEM_ACL)
            assert await _ate(lambda: not mesa.abertos), f"troca {troca}: não soltou"
            mesa.subidas.clear()
            mesa.modo(0o600)
            assert await _ate(lambda: mesa.abertos == set(_PASSOS)), f"troca {troca}: não voltou"
            await asyncio.sleep(0.1)
            assert mesa.subidas == list(_PASSOS), f"troca {troca}: subiu {mesa.subidas}"
        olhares = mesa.olhares_abertos()
        assert len(olhares) == 1, f"mais de um olhar no ar: {olhares}"
    finally:
        await _soltar(mesa.daemon)
    await asyncio.sleep(0.05)
    assert not mesa.olhares_abertos(), "o inotify do olhar ficou aberto"
    assert _quantos_fds() <= fds_antes, "as cinco trocas deixaram fd aberto"


async def test_a_parada_do_servico_solta_o_olhar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa = _Mesa(tmp_path, monkeypatch)
    daemon = mesa.daemon
    daemon.config.mouse_emulation_enabled = False
    daemon.config.gamepad_emulation_enabled = False
    daemon.config.keyboard_emulation_enabled = False
    tarefa_do_run = asyncio.create_task(daemon.run())
    assert await _ate(lambda: daemon.store.counter("poll.tick") >= 1)
    olhares = mesa.olhares_abertos()
    assert len(olhares) == 1, f"o run não ficou olhando a ACL do login: {olhares}"
    tarefa = getattr(daemon, "_o_olhar_da_acl", None)
    assert tarefa is not None and not tarefa.done()
    daemon.stop()
    await asyncio.wait_for(tarefa_do_run, 10.0)
    assert tarefa.done(), "a parada do serviço deixou o olhar no ar"
    assert not mesa.olhares_abertos(), "o fd do inotify ficou aberto"
    loop = asyncio.get_running_loop()
    for fd in olhares:
        if not os.path.exists(f"/proc/self/fd/{fd}"):
            assert not loop.remove_reader(fd), "o reader do inotify ficou no laço"


async def test_a_parada_acaba_o_olhar_com_o_passo_em_voo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa = _Mesa(tmp_path, monkeypatch)
    presa = asyncio.Event()

    async def _partida_presa() -> bool:
        presa.set()
        await asyncio.Event().wait()
        return True

    monkeypatch.setattr(mesa.daemon, "_start_mouse_emulation", _partida_presa)
    mesa.modo(_SEM_ACL)
    monkeypatch.setattr(a_acl_do_login, "PRAZO_DA_ACL_DO_LOGIN_S", 0.05)
    await lifecycle._a_acl_do_login_antes_do_primeiro_no(mesa.daemon)
    await asyncio.sleep(0.05)
    mesa.modo(0o600)
    assert await _ate(presa.is_set)
    assert len(mesa.olhares_abertos()) == 1
    await _soltar(mesa.daemon)
    assert not mesa.olhares_abertos(), "o inotify do olhar ficou aberto"


def test_o_no_que_o_grupo_abre_se_diz(tmp_path: Path) -> None:
    grupo = os.getgroups()[0] if os.getgroups() else os.getegid()

    def _estado_de(uid: int, modo: int, gid: int) -> Callable[[str], os.stat_result]:
        return lambda _no: os.stat_result((stat.S_IFCHR | modo, 0, 0, 1, uid, gid, 0, 0, 0, 0))

    outro = os.geteuid() + 1
    no = str(tmp_path / "uhid")
    assert a_acl_do_login._os_que_o_grupo_abre([no], _estado_de(outro, 0o660, grupo)) == [no]
    assert a_acl_do_login._os_que_o_grupo_abre([no], _estado_de(outro, 0o600, grupo)) == []
    assert a_acl_do_login._os_que_o_grupo_abre([no], _estado_de(os.geteuid(), 0o660, grupo)) == []


async def test_o_no_que_a_conta_nao_le_se_ve_chegar_e_sair(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa = _Mesa(tmp_path, monkeypatch)
    mesa.modo(_SEM_ACL)
    monkeypatch.setattr(a_acl_do_login, "PRAZO_DA_ACL_DO_LOGIN_S", 0.05)
    monkeypatch.setattr(a_acl_do_login, "SEM_OLHAR_A_CADA_S", 60.0)
    await lifecycle._a_acl_do_login_antes_do_primeiro_no(mesa.daemon)
    try:
        await asyncio.sleep(0.1)
        mesa.modo(0o600)
        chegou = await _ate(lambda: mesa.abertos == set(_PASSOS))
        assert chegou, f"a ACL chegou ao nó que a conta não lia e só subiu {mesa.subidas}"
        mesa.modo(_SEM_ACL)
        assert await _ate(lambda: not mesa.abertos), f"seguiu aberto: {sorted(mesa.abertos)}"
    finally:
        await _soltar(mesa.daemon)


def test_a_espera_da_subida_acorda_no_no_que_a_conta_nao_le(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    no = tmp_path / "uhid"
    no.write_bytes(b"")
    no.chmod(_SEM_ACL)
    monkeypatch.setattr(a_acl_do_login, "_estado_da_conta", lambda _uid: "active")
    threading.Timer(0.3, no.chmod, (0o600,)).start()
    comeco = time.monotonic()
    assert a_acl_do_login.esperar_a_acl_do_login([str(no)], _PRAZO_S)
    assert 0.2 < time.monotonic() - comeco < _PRAZO_S


async def test_sem_inotify_a_saida_se_ve_pela_conferencia(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa = _Mesa(tmp_path, monkeypatch)
    monkeypatch.setattr(a_acl_do_login, "_abrir_o_olhar", lambda _nos: -1)
    monkeypatch.setattr(a_acl_do_login, "SEM_OLHAR_A_CADA_S", 0.05)
    await lifecycle._a_acl_do_login_antes_do_primeiro_no(mesa.daemon)
    mesa.subir_os_tres()
    try:
        mesa.modo(_SEM_ACL)
        assert await _ate(lambda: not mesa.abertos), f"sem inotify, seguiu: {sorted(mesa.abertos)}"
        mesa.modo(0o600)
        assert await _ate(lambda: mesa.abertos == set(_PASSOS))
    finally:
        await _soltar(mesa.daemon)


async def test_a_borda_que_levanta_nao_apaga_o_olhar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa = _Mesa(tmp_path, monkeypatch)
    chegadas: list[bool] = []

    async def _saida_que_levanta(_daemon: Any) -> None:
        raise RuntimeError("a parada quebrou")

    async def _chegada(_daemon: Any) -> None:
        chegadas.append(True)

    monkeypatch.setattr(lifecycle, "_os_nos_virtuais_quando_a_acl_sair", _saida_que_levanta)
    monkeypatch.setattr(lifecycle, "_os_nos_virtuais_quando_a_acl_chegar", _chegada)
    await lifecycle._a_acl_do_login_antes_do_primeiro_no(mesa.daemon)
    try:
        await asyncio.sleep(0.1)
        mesa.modo(_SEM_ACL)
        await asyncio.sleep(0.2)
        mesa.modo(0o600)
        assert await _ate(lambda: bool(chegadas)), "a saída que levantou apagou o olhar"
    finally:
        await _soltar(mesa.daemon)


class _PedidoDoP1:
    descartado = False

    def descartar(self) -> None:
        self.descartado = True


async def test_a_saida_fecha_os_pares_privados_e_a_volta_refaz_a_tabela_do_perfil(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa = _Mesa(tmp_path, monkeypatch)
    daemon = mesa.daemon
    perfil = SimpleNamespace(button_actions={"cross": "BTN_LEFT"}, key_bindings={},
                             tabela_no_jogo=True, teclado_so_no_jogo=False, teclado_sempre=False)
    monkeypatch.setattr(daemon, "_perfil_do_arranjo", lambda: perfil)
    mouse.trocar_a_tabela_no_jogo(daemon, perfil)
    tabela, clique = daemon._tabela_no_jogo, getattr(daemon, "_clique_escolhido", None)
    assert tabela is not None and clique is not None and clique.ativa
    tabela._mouse = _NoVirtual("tabela_mouse", mesa.abertos)
    tabela._teclado = _NoVirtual("tabela_teclado", mesa.abertos)
    clique._mouse = _NoVirtual("clique", mesa.abertos)
    motor = mouse.TabelaNoJogo({}, {}, ligada=True)
    motor._mouse = _NoVirtual("modo_acessível", mesa.abertos)
    daemon._motor_acessivel = motor
    daemon._big_picture = BigPicture(teclado=lambda: None)
    daemon._big_picture._teclado = _NoVirtual("big_picture", mesa.abertos)
    daemon._cursor_do_desktop = _NoVirtual("cursor", mesa.abertos)
    pedido = _PedidoDoP1()
    get_coop_manager(daemon)._p1_que_nasce = SimpleNamespace(pedido=pedido)
    await lifecycle._a_acl_do_login_antes_do_primeiro_no(daemon)
    mesa._partida("mouse", "_mouse_device")()
    mesa._partida("keyboard", "_keyboard_device")()
    try:
        await asyncio.sleep(0.1)
        mesa.modo(_SEM_ACL)
        assert await _ate(lambda: not mesa.abertos), f"seguiu aberto: {sorted(mesa.abertos)}"
        assert pedido.descartado, "o P1 que nascia nasceu depois da saída"
        mesa.modo(0o600)
        assert await _ate(lambda: mesa.abertos == set(_PASSOS))
        clique = getattr(daemon, "_clique_escolhido", None)
        assert clique is not None and clique.ativa, "a volta perdeu o clique escolhido do perfil"
        assert daemon._tabela_no_jogo is not None and daemon._tabela_no_jogo.ligada
    finally:
        await _soltar(daemon)


class _CursorDoNoDeMentira:
    name, no = "cursor-de-mentira", Path("/nenhum")

    def start(self) -> bool:
        return os.access(self.no, os.W_OK)

    def __getattr__(self, _nome: str) -> Any:
        return lambda *_a, **_k: None


async def test_o_cursor_do_toque_que_esperou_o_login_volta_com_a_acl(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.integrations import uinput_gamepad, uinput_mouse

    mesa = _Mesa(tmp_path, monkeypatch)
    mesa.modo(_SEM_ACL)
    monkeypatch.setattr(a_acl_do_login, "PRAZO_DA_ACL_DO_LOGIN_S", 0.05)
    monkeypatch.setattr(_CursorDoNoDeMentira, "no", mesa.nos[0])
    monkeypatch.setattr(uinput_mouse, "CursorDoToque", _CursorDoNoDeMentira)
    monkeypatch.setattr(uinput_gamepad, "a_conta_que_espera_o_login",
                        lambda: None if _CursorDoNoDeMentira().start() else "lingering")
    daemon = mesa.daemon
    assert daemon._garantir_cursor_do_toque() is None and mouse._cursor_do_desktop(daemon) is None
    await lifecycle._a_acl_do_login_antes_do_primeiro_no(daemon)
    try:
        with capture_logs() as linhas:
            mesa.modo(0o600)
            assert await _ate(lambda: all(isinstance(getattr(daemon, a), _CursorDoNoDeMentira)
                                          for a in mouse.CURSORES_DO_TOQUE)), "o cursor do toque morreu no login"
        chegou = [x["passos"] for x in linhas if x["event"] == "acl_do_login_chegou_depois"]
        assert chegou and {"cursor_do_desktop", "cursor_do_toque"} <= set(chegou[0]), linhas
    finally:
        await _soltar(daemon)


async def test_o_mouse_que_volta_sem_o_teclado_leva_a_tabela_do_perfil(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa = _Mesa(tmp_path, monkeypatch)
    mesa.daemon.config.keyboard_emulation_enabled = False
    await lifecycle._a_acl_do_login_antes_do_primeiro_no(mesa.daemon)
    mesa._partida("mouse", "_mouse_device")()
    mesa._partida("gamepad", "_gamepad_device")()
    try:
        await asyncio.sleep(0.1)
        mesa.modo(_SEM_ACL)
        assert await _ate(lambda: not mesa.abertos)
        mesa.modo(0o600)
        assert await _ate(lambda: mesa.abertos == {"mouse", "gamepad"})
        assert mesa.tabelas == 1, "o mouse que voltou não recebeu os cliques do perfil"
    finally:
        await _soltar(mesa.daemon)


_ENDERECOS = ("aa:bb:cc:00:00:a1", "aa:bb:cc:00:00:a2", "aa:bb:cc:00:00:a3", "aa:bb:cc:00:00:a4")


def _mistura(*transportes: str) -> tuple[tuple[str, str], ...]:
    return tuple(zip(_ENDERECOS, transportes, strict=True))


MISTURAS = {
    "1-cabo-3-radios": _mistura("radio", "radio", "radio", "cabo"),
    "4-cabos": _mistura("cabo", "cabo", "cabo", "cabo"),
    "4-radios": _mistura("radio", "radio", "radio", "radio"),
    "3-cabos-1-radio": _mistura("cabo", "radio", "cabo", "cabo"),
    "2-cabos-2-radios": _mistura("cabo", "radio", "radio", "cabo"),
}


"""Toda mistura de quatro (06/12/2026): cabo e rádio em toda combinação, e o cabo ora no P1, ora
no meio, ora no fim da ordem de ligar."""


_BUS_BT = 0x05


_BUS_USB = 0x03


_VENDOR = 0x054C


_PRODUTO = 0x0CE6


def _forjar_sysfs(raiz: Path, quatro: tuple[tuple[str, str], ...]) -> Path:
    classe = raiz / "hidraw"
    classe.mkdir(parents=True)
    for n, (uniq, transporte) in enumerate(quatro):
        no = classe / f"hidraw{n}"
        (no / "device").mkdir(parents=True)
        bus = _BUS_BT if transporte == "radio" else _BUS_USB
        (no / "device" / "uevent").write_text(
            f"HID_ID={bus:04X}:{_VENDOR:08X}:{_PRODUTO:08X}\n"
            f"HID_NAME=Wireless Controller\n"
            f"HID_PHYS=00:00:00:00:00:00\n"
            f"HID_UNIQ={uniq}\n",
            encoding="utf-8",
        )
    return classe


def _state() -> ControllerState:
    return ControllerState(
        battery_pct=80, l2_raw=0, r2_raw=0, connected=True,
        transport="usb", buttons_pressed=frozenset(),
    )


def _config() -> DaemonConfig:
    return DaemonConfig(  # type: ignore[arg-type]
        poll_hz=200, ipc_enabled=False, udp_enabled=False,
        autoswitch_enabled=False, mouse_emulation_enabled=False,
        keyboard_emulation_enabled=False, ps_button_action="none",
        mic_button_toggles_system=False,
    )


@pytest.fixture(params=list(MISTURAS.values()), ids=list(MISTURAS))
def mesa_s3(monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
         request: pytest.FixtureRequest) -> Iterator[dict[str, Any]]:
    from hefesto_dualsense4unix.integrations import dualsense_bt_audio as entrada
    from hefesto_dualsense4unix.integrations import hidraw_broker_client as broker

    quatro = request.param
    monkeypatch.setattr("hefesto_dualsense4unix.daemon.subsystems.alto_falante.ESPERA_DO_NUMERO_S", 0.0)
    monkeypatch.setattr(entrada, "_SYSFS_HIDRAW", str(_forjar_sysfs(tmp_path, quatro)))
    monkeypatch.setattr(
        "hefesto_dualsense4unix.utils.session.load_paused_state", lambda: False
    )

    mandados: list[list[str]] = []

    def _recorder(argv: list[str]) -> str | None:
        mandados.append(list(argv))
        return "77\n"

    monkeypatch.setattr(af, "_rodar", _recorder)
    monkeypatch.setattr(
        af, "sink_do_controle", lambda uniq, *a, **k: f"alsa_output.usb-{uniq[-2:]}"
    )
    monkeypatch.setattr(
        af, "fonte_do_monitor_do_no",
        lambda id_do_no, **k: (
            (lambda n: b"\x00" * n), f"gravador:{id_do_no}", ""
        ),
    )

    abertos: list[str] = []
    escritos = tmp_path / "escritos"
    escritos.mkdir()

    def _abrir(no: str, **_k: Any) -> Any:
        abertos.append(no)
        fd = os.open(escritos / str(len(abertos)), os.O_WRONLY | os.O_CREAT)
        return broker.NoAberto(fd=fd, no=no, porta=broker.PORTA_DIRETA, motivo="", socket="")

    monkeypatch.setattr(broker, "abrir_hidraw", _abrir)
    verdadeira = af.PonteDeSomPorRadio

    def _ponte_seca(**kw: Any) -> Any:
        kw["seco"] = True
        return verdadeira(**kw)

    monkeypatch.setattr(af, "PonteDeSomPorRadio", _ponte_seca)
    caixas: list[Any] = []

    class _CaixaSeparada:
        def __init__(self, *, uniq: str, no: str, sink: str, **_resto: Any) -> None:
            self.uniq, self.no, self.sink, self.motivo = uniq, no, sink, ""

        def subir(self) -> bool:
            caixas.append(self)
            return True

        def viva(self) -> bool:
            return self in caixas

        def descer(self) -> None:
            if self in caixas:
                caixas.remove(self)

    monkeypatch.setattr(af, "CaixaQueSeparaNoCabo", _CaixaSeparada)
    todo_alto_falante_toca(monkeypatch)
    yield {"mandados": mandados, "abertos": abertos, "caixas": caixas, "quatro": quatro}
    assert _presos_em(escritos) == [], "o serviço desceu sem fechar o hidraw que abriu"


async def _subir_o_daemon(mesa_s3: dict[str, Any]) -> tuple[Any, list[str]]:
    store = StateStore()
    daemon = Daemon(
        controller=FakeController(transport="usb", states=[_state()]),
        bus=EventBus(), store=store, config=_config(),
    )
    run_task = asyncio.create_task(daemon.run())
    for _ in range(500):
        if store.counter("poll.tick") >= 1:
            break
        await asyncio.sleep(0.01)
    for _ in range(200):
        sub = getattr(daemon, "_alto_falante_subsystem", None)
        ger = getattr(sub, "_gerenciador", None) if sub is not None else None
        if ger is not None and len(ger.nos) >= len(mesa_s3["quatro"]):
            break
        await asyncio.sleep(0.01)
    return daemon, run_task  # type: ignore[return-value]


@pytest.mark.asyncio
async def test_os_quatro_ganham_no_com_nome_proprio(mesa_s3: dict[str, Any]) -> None:
    from hefesto_dualsense4unix.integrations.alto_falante_bt import nome_do_sink

    daemon, run_task = await _subir_o_daemon(mesa_s3)
    try:
        sub = daemon._alto_falante_subsystem
        assert sub is not None, (
            "o `AltoFalanteSubsystem` não subiu no daemon — SOM-FIADO-01 pede "
            "as TRÊS pontas: o registry, o `_safe_start` e o `_stop_*`"
        )
        nos = sub._gerenciador.nos
        assert sorted(nos) == sorted(u for u, _ in mesa_s3["quatro"]), (
            f"os quatro DualSense não viraram quatro nós: {sorted(nos)}"
        )
        nomes = {no.nome for no in nos.values()}
        assert len(nomes) == 4, f"dois controles dividem o mesmo nó: {nomes}"
        assert nomes == {nome_do_sink(u) for u, _ in mesa_s3["quatro"]}
    finally:
        daemon.stop()
        await run_task


@pytest.mark.asyncio
async def test_cada_um_do_radio_tem_a_sua_ponte(mesa_s3: dict[str, Any]) -> None:
    daemon, run_task = await _subir_o_daemon(mesa_s3)
    try:
        pontes = daemon._alto_falante_subsystem._pontes
        no_radio = [u for u, t in mesa_s3["quatro"] if t == "radio"]
        assert sorted(pontes) == no_radio, (
            f"as pontes não casam com quem está no rádio: {sorted(pontes)}"
        )
        assert len(set(id(p) for p in pontes.values())) == len(no_radio), (
            "os três do rádio dividem a MESMA ponte — o som do P2 sairia no "
            "alto-falante do P1"
        )
        assert all(p.uniq == u for u, p in pontes.items()), (
            "uma ponte está registrada sob o `uniq` de outro controle"
        )
        for n, (uniq, transporte) in enumerate(mesa_s3["quatro"]):
            if transporte == "radio":
                assert f"/dev/hidraw{n}" in mesa_s3["abertos"], (
                    f"a ponte de {uniq} não pediu o hidraw dele"
                )
    finally:
        daemon.stop()
        await run_task


@pytest.mark.asyncio
async def test_nenhum_no_da_mesa_nasce_sumidouro(
    mesa_s3: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.integrations import pad_usb

    monkeypatch.setattr(pad_usb, "ESPERA_DA_PARTIDA_S", 0.0)
    daemon, run_task = await _subir_o_daemon(mesa_s3)
    try:
        carregados = [
            " ".join(a) for a in mesa_s3["mandados"] if "load-module" in " ".join(a)
        ]
        nulos = [linha for linha in carregados if "module-null-sink" in linha]
        sem_porta = [linha for linha in nulos if "sink_name=hefesto_haptica_" in linha]
        sinks = [linha for linha in nulos if linha not in sem_porta]
        loopbacks = [linha for linha in carregados if "module-loopback" in linha]
        pontes = daemon._alto_falante_subsystem._pontes
        caixas = list(mesa_s3["caixas"])

        assert len(sinks) == 4, f"esperava quatro nós publicados: {sinks}"
        assert len(sem_porta) == 4, f"esperava quatro nós de háptica sem porta: {sem_porta}"
        assert len(sinks) <= len(loopbacks) + len(pontes) + len(caixas), (
            "algum `module-null-sink` foi publicado sem rota NENHUMA — nem "
            "loopback nem caixa separada no cabo, nem ponte no rádio. É o sink que "
            f"aceita o áudio e o joga fora. sinks={len(sinks)} loopbacks={len(loopbacks)} "
            f"caixas={len(caixas)} pontes={len(pontes)}"
        )
        for uniq, transporte in mesa_s3["quatro"]:
            if transporte == "cabo":
                placa = f"usb-{uniq[-2:]}"
                assert any(placa in linha for linha in loopbacks) or any(
                    c.sink.endswith(placa) for c in caixas
                ), f"o do cabo ({uniq}) não teve o caminho para a placa dele"
    finally:
        daemon.stop()
        await run_task


@pytest.mark.asyncio
async def test_o_shutdown_leva_no_e_ponte_junto(mesa_s3: dict[str, Any]) -> None:
    daemon, run_task = await _subir_o_daemon(mesa_s3)
    sub = daemon._alto_falante_subsystem
    pontes = list(sub._pontes.values())
    no_radio = sum(1 for _, t in mesa_s3["quatro"] if t == "radio")
    assert len(pontes) == no_radio, f"{len(pontes)} ponte(s) para {no_radio} no rádio"
    assert gc.get_freeze_count() > 0

    daemon.stop()
    await run_task
    assert gc.get_freeze_count() == 0, "o serviço desceu com a memória assentada"
    assert lc._assentar_depois_da_coleta_cheia not in gc.callbacks

    assert getattr(daemon, "_alto_falante_subsystem", None) is None, (
        "o `shutdown()` não chamou `_stop_alto_falante` — ver `connection.py`"
    )
    assert sub._pontes == {}, "sobraram pontes depois do shutdown"
    assert not any(p.esta_de_pe() for p in pontes), "alguma ponte ficou de pé"
    descarregados = [
        " ".join(a) for a in mesa_s3["mandados"] if "unload-module" in " ".join(a)
    ]
    assert descarregados, "nenhum módulo foi descarregado — os nós ficaram na máquina"


@pytest.mark.asyncio
async def test_quem_nao_tem_ponte_nao_ganha_no_mudo(
    mesa_s3: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:

    monkeypatch.setattr(
        af, "fonte_do_monitor_do_no",
        lambda id_do_no, **k: (None, None, "nem `pw-record` nem `parec` nesta máquina"),
    )

    daemon, run_task = await _subir_o_daemon(mesa_s3)
    try:
        sub = daemon._alto_falante_subsystem
        assert sub._pontes == {}, (
            "subiu ponte sem fonte de PCM — a ponte entregaria silêncio para sempre"
        )
        nos = sub._gerenciador.nos
        assert sorted(nos) == sorted(u for u, t in mesa_s3["quatro"] if t == "cabo"), (
            "os do RÁDIO viraram nó sem rota nenhuma: cada um é um "
            f"`module-null-sink` que aceita o áudio e o joga fora. nós={sorted(nos)}"
        )
    finally:
        daemon.stop()
        await run_task


@pytest.mark.asyncio
async def test_o_mix_de_um_nao_vira_o_mix_do_vizinho(
    mesa_s3: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:

    from hefesto_dualsense4unix.profiles.loader import profiles_dir

    p1 = mesa_s3["quatro"][0][0]
    nome = "mesa-de-quatro"
    pasta = Path(profiles_dir(ensure=True))
    (pasta / f"{nome}.json").write_text(
        json.dumps(
            {
                "name": nome,
                "match": {"type": "any"},
                "controllers": {
                    "".join(c for c in p1.lower() if c in "0123456789abcdef")[:12]: {
                        "speaker": {"volume": 180, "fonte": "mix"}
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "hefesto_dualsense4unix.utils.session.load_last_profile", lambda: nome
    )
    monkeypatch.setattr(
        af, "monitor_da_saida_padrao", lambda **k: "alsa_output.hdmi.monitor"
    )

    daemon, run_task = await _subir_o_daemon(mesa_s3)
    try:
        nos = daemon._alto_falante_subsystem._gerenciador.nos
        fontes = {u: no.rota.fonte for u, no in nos.items()}
        assert fontes[p1] == "mix", (
            f"o P1 pediu o mix inteiro e o nó dele nasceu com {fontes[p1]!r}"
        )
        for uniq, _ in mesa_s3["quatro"][1:]:
            assert fontes[uniq] == af.FONTE_PADRAO, (
                f"o {uniq} herdou a fonte do P1 ({fontes[uniq]!r}) — a escolha "
                "de um jogador mudou o som do vizinho"
            )
        assert nos[p1].rota.monitor_do_mix, (
            "o nó do P1 está em `mix` e não sabe de qual monitor puxar"
        )
        for uniq, _ in mesa_s3["quatro"][1:]:
            assert not nos[uniq].rota.monitor_do_mix, (
                f"o {uniq} ficou com o monitor do sistema sem ter pedido"
            )
    finally:
        daemon.stop()
        await run_task


NO = "/dev/hidraw71"


NO_2 = "/dev/hidraw72"


STEAM = 4242


class _MesaS4:
    def __init__(self) -> None:
        self.donos: dict[str, list[int]] = {}
        self.abertos: set[str] = {NO, NO_2}
        self.sondas: list[list[str]] = []
        self.evento = False

    def sonda(self, nos: Any) -> dict[str, list[int]]:
        self.sondas.append(sorted(nos))
        return {n: list(p) for n, p in self.donos.items() if n in set(nos) and p}

    def mexeram(self, _alvos: dict[int, str]) -> bool:
        mexeu, self.evento = self.evento, False
        return mexeu

    def abrir(self, no: str, pid: int) -> None:
        self.donos.setdefault(no, []).append(pid)
        self.evento = True


def _firma(no: str) -> tuple[int, int]:
    return (int(no.rsplit("hidraw", 1)[-1]), 0)


def _vigia(mesa: _MesaS4, *, com_inotify: bool = True) -> ec.VigiaDoSequestro:
    return ec.VigiaDoSequestro(
        sonda=mesa.sonda, alcancavel=lambda n: n in mesa.abertos, vivo=lambda _p: True,
        firma=_firma, vigia=mesa if com_inotify else None,
    )


def _passos(vigia: ec.VigiaDoSequestro, n: int, passo_s: float, desde: float = 0.0) -> None:
    for i in range(n):
        agora = desde + i * passo_s
        vigia.passo([NO], agora, sondar=vigia.quer_sondar([NO], agora))


def test_o_no_aberto_sem_dono_varre_uma_vez_e_depois_so_no_evento() -> None:
    mesa = _MesaS4()
    vigia = _vigia(mesa)
    _passos(vigia, 10, 0.5)
    assert len(mesa.sondas) == 1
    assert vigia.vigilante is False
    mesa.abrir(NO, STEAM)
    _passos(vigia, 1, 0.5, desde=5.0)
    assert len(mesa.sondas) == 2
    assert vigia.vigilante is True
    assert vigia.sequestrados == {NO: (STEAM,)}


def test_sem_inotify_o_relogio_e_a_rede_de_5_s() -> None:
    mesa = _MesaS4()
    vigia = _vigia(mesa, com_inotify=False)
    _passos(vigia, 20, 0.5)
    assert len(mesa.sondas) == 2, mesa.sondas
    assert vigia.vigilante is False


def _sentinela(mesa: _MesaS4, **ajustes: Any) -> ec.SentinelaDeEscritorCru:
    return ec.SentinelaDeEscritorCru(sonda=mesa.sonda, vigia=mesa, firma=_firma, **ajustes)


def test_a_volta_da_reconexao_pergunta_ao_vigia_antes_de_varrer() -> None:
    mesa = _MesaS4()
    sentinela = _sentinela(mesa)
    for i in range(10):
        sentinela.sondar([NO], float(i), forcar=True)
    assert len(mesa.sondas) == 1
    mesa.abrir(NO, STEAM)
    veredito, novos = sentinela.sondar([NO], 11.0, forcar=True)
    assert len(mesa.sondas) == 2 and novos == (NO,) and veredito.segurado(NO)
    sentinela.sondar([NO, NO_2], 12.0, forcar=True)
    assert len(mesa.sondas) == 3, "o nó novo na mesa não varreu"


def test_o_evento_dentro_da_validade_espera_e_nao_se_perde() -> None:
    mesa = _MesaS4()
    sentinela = _sentinela(mesa, validade_s=5.0)
    sentinela.sondar([NO], 0.0)
    mesa.abrir(NO, STEAM)
    sentinela.sondar([NO], 1.0)
    assert len(mesa.sondas) == 1
    _veredito, novos = sentinela.sondar([NO], 6.0)
    assert len(mesa.sondas) == 2 and novos == (NO,)


def test_a_varredura_que_estourou_o_orcamento_nao_vira_foto_guardada() -> None:
    mesa = _MesaS4()

    def truncada(nos: Any) -> dict[str, list[int]]:
        ec.CONTAGEM["truncadas"] += 1
        return mesa.sonda(nos)

    sentinela = ec.SentinelaDeEscritorCru(sonda=truncada, vigia=mesa, firma=_firma)
    sentinela.sondar([NO], 0.0, forcar=True)
    sentinela.sondar([NO], 1.0, forcar=True)
    assert len(mesa.sondas) == 2


class _MesaDaSteam:
    def __init__(self) -> None:
        self.nos = [NO]
        self.pids = [STEAM]
        self.varreduras = 0
        self.inteira = True
        self.evento = False

    def mexeram(self, _alvos: dict[int, str]) -> bool:
        mexeu, self.evento = self.evento, False
        return mexeu

    def varrer(self, pids: Any, _agora: float) -> tuple[dict[str, list[int]], bool]:
        self.varreduras += 1
        return {NO: list(pids)}, self.inteira

    def memoria(self) -> ec.MemoriaDaSteam:
        return ec.MemoriaDaSteam(
            self, ficha=lambda: (1, 1, 1, 1), nos=lambda: list(self.nos),
            pids=lambda **_k: list(self.pids), varrer=self.varrer, firma=_firma,
        )


def test_a_memoria_da_steam_varre_so_depois_do_evento() -> None:
    mesa = _MesaDaSteam()
    memoria = mesa.memoria()
    for _ in range(10):
        assert memoria() == {NO: [STEAM]}
    assert mesa.varreduras == 1
    mesa.evento = True
    memoria()
    assert mesa.varreduras == 2
    mesa.pids = [STEAM, STEAM + 1]
    memoria()
    memoria()
    assert mesa.varreduras == 3
    mesa.inteira = False
    mesa.evento = True
    memoria()
    memoria()
    assert mesa.varreduras == 5, "a varredura que estourou o orçamento virou resposta guardada"


@pytest.mark.parametrize("vazio", ["nos", "pids"])
def test_sem_hidraw_ou_sem_steam_nada_se_varre(vazio: str) -> None:
    mesa = _MesaDaSteam()
    setattr(mesa, vazio, [])
    memoria = mesa.memoria()
    for _ in range(5):
        assert memoria() == {}
    assert mesa.varreduras == 0


def test_o_controller_list_le_a_memoria(monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _MesaDaSteam()
    monkeypatch.setattr(ec, "_MEMORIA_DA_STEAM", mesa.memoria())
    for _ in range(5):
        assert ec.holders_de_hidraw() == {NO: [STEAM]}
        assert ec.holders_de_hidraw([NO_2]) == {}
    assert mesa.varreduras == 1


def test_cada_fregues_tem_o_seu_vigia(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cn._ode, "dono_armado", lambda: None)
    assert cn.vigia_dos_nos() is None
    monkeypatch.setattr(cn._ode, "dono_armado", lambda: SimpleNamespace())
    um, outro = cn.vigia_dos_nos(), cn.vigia_dos_nos()
    assert isinstance(um, VigiaDosNos) and um is not outro
    daemon = SimpleNamespace(_sentinela_de_escritor_cru=None, _vigia_do_sequestro=None)
    assert cn.sentinela_de_escritor_cru_de(daemon)._vigia is not None
    assert cn.vigia_do_sequestro_de(daemon)._vigia is not None


class _LibcSemInotify:
    def inotify_init1(self, _flags: int) -> int:
        return -1


def test_sem_inotify_para_o_vigia_o_fregues_fica_no_relogio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.integrations import quem_segura_o_pad as qsp

    monkeypatch.setattr(cn._ode, "dono_armado", lambda: SimpleNamespace())
    monkeypatch.setattr(qsp, "VigiaDosNos", lambda: VigiaDosNos(libc=_LibcSemInotify()))
    assert cn.vigia_dos_nos() is None
    daemon = SimpleNamespace(_sentinela_de_escritor_cru=None, _vigia_do_sequestro=None)
    assert cn.vigia_do_sequestro_de(daemon)._vigia is None


def test_as_contas_das_varreduras_vao_ao_store(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.daemon.state_store import StateStore
    from hefesto_dualsense4unix.integrations import uhid_gamepad as ug

    monkeypatch.setitem(ec.CONTAGEM, "varreduras", 7)
    monkeypatch.setitem(ec.CONTAGEM, "varreduras_da_steam", 3)
    monkeypatch.setitem(ug.CONTAGEM, "queda_lenta", 2)
    daemon = SimpleNamespace(store=StateStore())
    for _ in range(2):
        cn._publicar_as_varreduras(daemon)
    contas = {c: daemon.store.counter(c) for c in (
        "escritor_cru.varreduras", "escritor_cru.varreduras_da_steam", "pad_usb.queda_lenta")}
    assert contas == {
        "escritor_cru.varreduras": 7, "escritor_cru.varreduras_da_steam": 3,
        "pad_usb.queda_lenta": 2,
    }


def test_um_open_de_verdade_chega_aos_tres_fregueses(tmp_path: Path) -> None:
    no = tmp_path / "hidraw9"
    no.write_bytes(b"")
    caminho = str(no)
    contas = {"sentinela": 0, "vigia": 0, "memoria": 0}

    def sonda(quem: str) -> Any:
        def contar(_nos: Any) -> dict[str, list[int]]:
            contas[quem] += 1
            return {}
        return contar

    def varrer(_pids: Any, _agora: float) -> tuple[dict[str, list[int]], bool]:
        contas["memoria"] += 1
        return {}, True

    sentinela = ec.SentinelaDeEscritorCru(sonda=sonda("sentinela"), vigia=VigiaDosNos())
    vigia = ec.VigiaDoSequestro(sonda=sonda("vigia"), vigia=VigiaDosNos())
    memoria = ec.MemoriaDaSteam(
        VigiaDosNos(), ficha=lambda: (1,), nos=lambda: [caminho], pids=lambda **_k: [STEAM],
        varrer=varrer,
    )

    def rodada(agora: float) -> None:
        sentinela.sondar([caminho], agora, forcar=True)
        vigia.passo([caminho], agora, sondar=vigia.quer_sondar([caminho], agora))
        memoria()

    for i in range(3):
        rodada(float(i))
    assert contas == {"sentinela": 1, "vigia": 1, "memoria": 1}
    with open(no, "rb"):
        pass
    for i in range(3, 6):
        rodada(float(i))
    assert contas == {"sentinela": 2, "vigia": 2, "memoria": 2}


def test_o_vigia_que_sai_fecha_o_proprio_olhar(tmp_path: Path) -> None:
    no = tmp_path / "hidraw0"
    no.write_text("")
    vigia = VigiaDosNos()
    vigia.mexeram({no.stat().st_ino: str(no)})
    fdinfo, olhar = Path(f"/proc/self/fdinfo/{vigia._fd}"), f"ino:{no.stat().st_ino:x} "
    assert olhar in fdinfo.read_text()
    del vigia
    gc.collect()
    with contextlib.suppress(OSError):
        assert olhar not in fdinfo.read_text()


_TETO_DA_ESPERA_S = 0.5


_OS_OUTROS_LACOS = ("sinal_do_jogo", "steam_jogo", "som_do_sistema", "luz_do_mic")


_JOGADORES = [f"aa:bb:cc:00:00:0{n}" for n in range(1, 5)]


_FIO_DO_FUNDO = "hefesto-fundo"


class _SentinelaPresa:
    def __init__(self) -> None:
        self.entrou = threading.Event()
        self.solta = threading.Event()

    def sondar(self, nos: list[str], agora: float, *, forcar: bool) -> Any:
        self.entrou.set()
        self.solta.wait(5)
        return SimpleNamespace(algum=False, pids=lambda no: []), ()


def _daemon_de_mentira() -> Any:
    controle = SimpleNamespace(
        consumir_pinturas_de_lightbar=lambda: 1,
        nos_hidraw_por_uniq=lambda: {"aa:bb:cc:00:00:01": "/dev/hidraw-de-mentira"},
    )
    daemon = SimpleNamespace(
        controller=controle,
        is_native_mode=lambda: False,
        _executor_de_fundo=None,
        _is_stopping=lambda: False,
    )
    daemon._run_fundo = MethodType(lc.Daemon._run_fundo, daemon)
    return daemon


def test_um_trabalho_lento_por_laco_nao_segura_o_resto_do_fundo(monkeypatch: pytest.MonkeyPatch) -> None:
    sentinela = _SentinelaPresa()
    monkeypatch.setattr(cn, "sentinela_de_escritor_cru_de", lambda daemon: sentinela)
    daemon = _daemon_de_mentira()

    async def _cenario() -> float:
        sonda = asyncio.create_task(cn.vigiar_escritor_cru(daemon, forcar=True))
        assert await asyncio.to_thread(sentinela.entrou.wait, 2)
        presos = [asyncio.create_task(daemon._run_fundo(sentinela.solta.wait, 5))
                  for _ in _OS_OUTROS_LACOS]
        await asyncio.sleep(0.05)
        laco = asyncio.get_running_loop()
        comeco = laco.time()
        assert await asyncio.wait_for(daemon._run_fundo(lambda: 0.5), 2) == 0.5
        espera = laco.time() - comeco
        sentinela.solta.set()
        assert await sonda == 0
        assert all(await asyncio.gather(*presos))
        return espera

    try:
        espera = asyncio.run(_cenario())
    finally:
        sentinela.solta.set()
        if daemon._executor_de_fundo is not None:
            daemon._executor_de_fundo.shutdown(wait=True)
    assert espera < _TETO_DA_ESPERA_S
    janela = daemon._executor_de_fundo.colher_a_janela()
    assert janela[f"poll.{POOL_DE_FUNDO}.lentas"] == 0


class _SomPreso:
    def __init__(self) -> None:
        self.entrou = threading.Event()
        self.solta = threading.Event()
        self.fios: list[str] = []
        self.pico = 0
        self.eleito: str | None = None
        self.fonte_do_eleito: str | None = None
        self._dentro = 0
        self._trava = threading.Lock()

    def _falar_com_o_som(self) -> None:
        with self._trava:
            self.fios.append(threading.current_thread().name)
            self._dentro += 1
            self.pico = max(self.pico, self._dentro)
        self.entrou.set()
        self.solta.wait(5)
        with self._trava:
            self._dentro -= 1

    def eleger_o_controle(self, uniq: str, conectados: list[str]) -> ResultadoDaEleicao:
        self._falar_com_o_som()
        self.eleito = uniq
        return ResultadoDaEleicao(ok=True, ativo="fonte")

    def passar_o_padrao(
        self, no_ar: list[str], conectados: list[str], calou: str | None = None
    ) -> ResultadoDaEleicao:
        self._falar_com_o_som()
        return ResultadoDaEleicao(ok=True)


def _daemon_dos_dois_pools(som: _SomPreso) -> Any:
    luzes: list[tuple[bool, str | None]] = []
    controle = SimpleNamespace(
        describe_controllers=lambda: [{"uniq": uniq} for uniq in _JOGADORES],
        set_mic_led=lambda aceso, uniq=None: luzes.append((aceso, uniq)),
    )
    daemon = SimpleNamespace(
        controller=controle,
        luzes=luzes,
        _eleitor_de_microfone=som,
        _executor=PoolQueDizQuem(max_workers=2, thread_name_prefix="hefesto-hid"),
        _executor_de_fundo=None,
        _is_stopping=lambda: False,
    )
    daemon._run_blocking = MethodType(lc.Daemon._run_blocking, daemon)
    daemon._run_fundo = MethodType(lc.Daemon._run_fundo, daemon)
    return daemon


def _fechar_os_pools(daemon: Any) -> None:
    daemon._executor.shutdown(wait=True)
    if daemon._executor_de_fundo is not None:
        daemon._executor_de_fundo.shutdown(wait=True)


@pytest.mark.parametrize("quantos", [1, 2, 3, 4])
def test_a_escolha_do_microfone_presa_no_som_nao_segura_a_escrita_no_controle(quantos: int) -> None:
    som = _SomPreso()
    daemon = _daemon_dos_dois_pools(som)
    jogadores = _JOGADORES[:quantos]

    async def _cenario() -> tuple[float, list[ResultadoDaEleicao]]:
        gestos = [asyncio.create_task(hk._eleger_ou_devolver(daemon, uniq, False))
                  for uniq in jogadores]
        assert await asyncio.to_thread(som.entrou.wait, 2)
        await asyncio.sleep(0.05)
        laco = asyncio.get_running_loop()
        comeco = laco.time()
        assert await asyncio.wait_for(daemon._run_blocking(lambda: 7), 2) == 7
        espera = laco.time() - comeco
        som.solta.set()
        return espera, list(await asyncio.gather(*gestos))

    try:
        espera, resultados = asyncio.run(_cenario())
    finally:
        som.solta.set()
        _fechar_os_pools(daemon)
    assert espera < _TETO_DA_ESPERA_S
    assert daemon._executor.colher_a_janela()["poll.pool.lentas"] == 0
    assert len(som.fios) == quantos
    assert all(fio.startswith(_FIO_DO_FUNDO) for fio in som.fios)
    assert som.pico == 1
    assert all(resultado.ok for resultado in resultados)
    assert sorted(daemon.luzes) == sorted((True, uniq) for uniq in jogadores)


def test_o_que_fala_com_o_som_no_gesto_do_microfone_roda_no_fundo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    som = _SomPreso()
    som.solta.set()
    daemon = _daemon_dos_dois_pools(som)
    fios: dict[str, str] = {}
    gravada = "hefesto_mic_aabbcc000002"

    def _espiar(nome: str, resposta: Any) -> Any:
        def _espiao(*_args: Any) -> Any:
            fios[nome] = threading.current_thread().name
            return resposta

        return _espiao

    monkeypatch.setattr(hk, "_o_herdeiro_e_de_quem_esta_no_ar", _espiar("herdeiro", True))
    monkeypatch.setattr(hk, "_a_escolha_gravada_e_deste_controle", _espiar("gravada", gravada))
    no_ar = hk._no_ar_da_sessao(daemon)
    for uniq in _JOGADORES:
        no_ar.entrou(uniq)

    async def _cenario() -> None:
        assert (await hk._passar_o_padrao_ou_devolver(daemon, som, no_ar, _JOGADORES[0])).ok
        fios["quem_calou"] = som.fios[-1]
        morto = await hk.passar_o_padrao_do_no_morto(
            daemon, som, None, herdeiro_e_de_controle=False
        )
        assert morto is not None and morto.ok
        fios["no_morto"] = som.fios[-1]
        assert await hk.passar_o_padrao_do_no_morto(
            daemon, som, "hefesto_mic_voz_aabbcc000003", herdeiro_e_de_controle=True
        ) is None
        assert await hk._a_escolha_gravada_e_deste(daemon, _JOGADORES[1]) == gravada

    try:
        asyncio.run(_cenario())
    finally:
        _fechar_os_pools(daemon)
    assert len(som.fios) == 2
    assert sorted(fios) == ["gravada", "herdeiro", "no_morto", "quem_calou"]
    assert {nome: fio.startswith(_FIO_DO_FUNDO) for nome, fio in fios.items()} == dict.fromkeys(fios, True)
    assert daemon._executor.colher_a_janela()["poll.pool.lentas"] == 0


def test_o_disco_do_ato_do_microfone_grava_no_fundo(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.utils import maquina

    daemon = _daemon_dos_dois_pools(_SomPreso())
    gravados: list[tuple[str, str, bool]] = []
    monkeypatch.setattr(
        maquina, "gravar_o_mudo_do_microfone",
        lambda chave, mudo: gravados.append((threading.current_thread().name, chave, mudo)) or True)
    feita = SimpleNamespace(feita=True)
    ato: Any = SimpleNamespace(
        uniq=_JOGADORES[1], ligado=False, canal_no_sistema=feita, firmware=feita)
    try:
        asyncio.run(hk._o_disco_guarda_o_ato(daemon, ato))
    finally:
        _fechar_os_pools(daemon)
    assert [(chave, mudo) for _, chave, mudo in gravados] == [
        (maquina.chave_do_controle(_JOGADORES[1]), True)]
    assert gravados[0][0].startswith(_FIO_DO_FUNDO), (
        f"o disco do mudo rodou em {gravados[0][0]}, o pool que escreve no controle")
    assert daemon._executor.colher_a_janela()["poll.pool.lentas"] == 0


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


def _servidor_de_ipc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[IpcServer, StateStore]:
    alvo = tmp_path / "profiles"
    alvo.mkdir()
    monkeypatch.setattr(loader, "profiles_dir", lambda ensure=False: alvo)
    fc = FakeController(transport="usb")
    fc.connect()
    store = StateStore()
    manager = ProfileManager(controller=fc, store=store)
    servidor = IpcServer(
        controller=fc,
        store=store,
        profile_manager=manager,
        socket_path=tmp_path / "ipc.sock",
    )
    return servidor, store


def _coletar(store: StateStore, bus: EventBus | None = None, controller: Any = None) -> str:
    coletor = MetricsCollector(
        store=store, controller=controller or MagicMock(), bus=bus
    )
    return str(coletor.collect())


@pytest.mark.asyncio
async def test_um_pedido_daemon_status_sobe_a_serie_do_ipc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    servidor, store = _servidor_de_ipc(tmp_path, monkeypatch)
    pedido = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "daemon.status"}).encode()

    resposta = await servidor._dispatch(pedido)

    assert resposta is not None and b'"result"' in resposta
    payload = _coletar(store)
    assert 'hefesto_ipc_requests_total{method="daemon.status",status="ok"} 1' in payload


@pytest.mark.asyncio
async def test_o_pedido_que_falha_conta_como_erro_e_o_desconhecido_nao_conta(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    servidor, store = _servidor_de_ipc(tmp_path, monkeypatch)

    async def estoura(_params: dict[str, Any]) -> dict[str, Any]:
        raise RuntimeError("falhou")

    servidor._handlers["daemon.status"] = estoura
    await servidor._dispatch(
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "daemon.status"}).encode()
    )
    await servidor._dispatch(
        json.dumps({"jsonrpc": "2.0", "id": 2, "method": "metodo.que.nao.existe"}).encode()
    )

    payload = _coletar(store)
    assert 'method="daemon.status",status="erro"} 1' in payload
    assert "metodo.que.nao.existe" not in payload


def test_um_publish_sobe_a_serie_do_topico() -> None:
    bus = EventBus()
    bus.publish(EventTopic.BATTERY_CHANGE, 80)
    bus.publish(EventTopic.BATTERY_CHANGE, 79)
    bus.publish(EventTopic.BUTTON_DOWN, "cross")

    payload = _coletar(StateStore(), bus)

    assert 'hefesto_events_dispatched_total{topic="battery.change"} 2' in payload
    assert 'hefesto_events_dispatched_total{topic="button.down"} 1' in payload


def test_um_pacote_udp_valido_sobe_o_accepted() -> None:
    fc = FakeController(transport="usb")
    fc.connect()
    store = StateStore()
    handler = UdpHandler(controller=fc, store=store)
    pacote = json.dumps(
        {"version": 1, "instructions": [{"type": "RGBUpdate", "parameters": [0, 255, 128, 0]}]}
    ).encode()

    handler.handle_datagram(pacote, ("127.0.0.1", 40000))

    payload = _coletar(store)
    assert 'hefesto_udp_packets_total{result="accepted"} 1' in payload
    assert 'hefesto_udp_packets_total{result="rate_limited"} 0' in payload


def _porta_livre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _ler_metricas(porta: int) -> str:
    with socket.create_connection(("127.0.0.1", porta), timeout=5) as conexao:
        conexao.sendall(b"GET /metrics HTTP/1.0\r\n\r\n")
        pedacos: list[bytes] = []
        while pedaco := conexao.recv(4096):
            pedacos.append(pedaco)
    resposta = b"".join(pedacos).decode("utf-8")
    assert resposta.startswith("HTTP/1.0 200"), resposta[:80]
    return resposta


def _ctx(porta: int) -> DaemonContext:
    return DaemonContext(
        controller=MagicMock(),
        bus=EventBus(),
        store=StateStore(),
        config=SimpleNamespace(metrics_enabled=True, metrics_port=porta),
    )


@pytest.mark.asyncio
async def test_dois_starts_na_mesma_porta_com_conexao_aceita_entre_eles(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(ENV_METRICS_PORT, raising=False)
    porta = _porta_livre()
    ctx = _ctx(porta)

    primeiro = MetricsSubsystem()
    await primeiro.start(ctx)
    try:
        assert primeiro._server is not None
        assert _ler_metricas(porta)
    finally:
        await primeiro.stop()

    segundo = MetricsSubsystem()
    await segundo.start(ctx)
    try:
        assert segundo._server is not None, "a porta em TIME_WAIT derrubou o segundo start"
        assert _ler_metricas(porta)
    finally:
        await segundo.stop()


class _DoisControles:
    def describe_controllers(self) -> list[dict[str, object]]:
        return [
            {"index": 0, "connected": True, "transport": "usb", "battery_pct": 85,
             "uniq": "aabbcc000001"},
            {"index": 1, "connected": True, "transport": "bt", "battery_pct": 40,
             "uniq": "aabbcc000002"},
        ]


def test_dois_controles_saem_em_duas_linhas_de_bateria_uma_por_jogador() -> None:
    payload = _coletar(StateStore(), controller=_DoisControles())

    assert re.findall(r'^hefesto_battery_pct\{jogador="(\d)"\} (-?\d+)$', payload, re.M) == [
        ("1", "85"),
        ("2", "40"),
    ]
    assert 'hefesto_controller_connected{jogador="1",transport="usb"} 1' in payload
    assert 'hefesto_controller_connected{jogador="2",transport="bt"} 1' in payload


def test_o_numero_do_jogador_e_o_slot_da_sessao_quando_ele_existe() -> None:
    registro = SimpleNamespace(
        slot_for=lambda uniq, assign=False: {"aabbcc000001": 4, "aabbcc000002": 1}[uniq]
    )
    daemon = SimpleNamespace(identity_registry=registro)
    coletor = MetricsCollector(
        store=StateStore(), controller=_DoisControles(), bus=None, daemon=daemon
    )

    payload = coletor.collect()

    assert re.findall(r'^hefesto_battery_pct\{jogador="(\d)"\} (-?\d+)$', payload, re.M) == [
        ("1", "40"),
        ("4", "85"),
    ]


def test_sem_controle_conectado_sai_uma_linha_so_com_bateria_desconhecida() -> None:
    class _Vazio:
        def describe_controllers(self) -> list[dict[str, object]]:
            return [{"connected": False, "transport": None, "is_primary": False}]

    payload = _coletar(StateStore(), controller=_Vazio())

    assert 'hefesto_battery_pct{jogador="1"} -1' in payload
    assert 'hefesto_controller_connected{jogador="1",transport="unknown"} 0' in payload


@pytest.fixture
def casa(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(session, "config_dir", lambda ensure=False: tmp_path)
    return tmp_path


def test_sem_escolha_gravada_as_metricas_ficam_desligadas(casa: Path) -> None:
    assert not (casa / "metrics.flag").exists()
    assert session.load_metrics_enabled() is False


def test_ligar_e_desligar_gravam_a_escolha(casa: Path) -> None:
    runner = CliRunner()
    ligou = runner.invoke(app, ["ligar"])
    assert ligou.exit_code == 0, ligou.output
    assert json.loads((casa / "metrics.flag").read_text("utf-8")) == {"enabled": True}
    assert session.load_metrics_enabled() is True
    assert "subir de novo" in ligou.output

    desligou = runner.invoke(app, ["desligar"])
    assert desligou.exit_code == 0, desligou.output
    assert session.load_metrics_enabled() is False


def test_a_variavel_de_ambiente_nao_liga_mais(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HEFESTO_DUALSENSE4UNIX_METRICS_ENABLED", "1")
    ms = MetricsSubsystem()
    assert ms.is_enabled(SimpleNamespace(metrics_enabled=False)) is False
    assert ms.is_enabled(SimpleNamespace(metrics_enabled=True)) is True


def test_arquivo_estragado_conta_como_desligado(casa: Path) -> None:
    (casa / "metrics.flag").write_text("{nao é json", encoding="utf-8")
    assert session.load_metrics_enabled() is False


def test_o_verbo_esta_na_arvore_do_cli() -> None:
    from hefesto_dualsense4unix.cli.app import app as raiz

    saida = CliRunner().invoke(raiz, ["metrics", "--help"])
    assert saida.exit_code == 0, saida.output
    assert "ligar" in saida.output and "desligar" in saida.output


_HP_DETECT = 0x01


_BATERIA = 0x09


def _janela(marca: int) -> bytes:
    return bytes([(marca + i) & 0xFF for i in range(MOTION_WINDOW_LEN)])


def _usb(marca: int = 1, *, clique: bool = False, jack: int = 0,
         bateria: int = 0) -> bytes:
    raw = bytearray(64)
    raw[0] = prr.INPUT_REPORT_USB
    raw[16 : 16 + MOTION_WINDOW_LEN] = _janela(marca)
    if clique:
        raw[1 + prr.BUTTONS2_OFFSET] |= prr.TOUCHPAD_CLICK_BIT
    raw[1 + prr.JACK_STATUS_OFFSET] = jack
    raw[1 + prr.BATTERY_STATUS_OFFSET] = bateria
    return bytes(raw)


def _bt(marca: int = 1, *, clique: bool = False, jack: int = 0,
        bateria: int = 0, corrompido: bool = False) -> bytes:
    raw = bytearray(INPUT_REPORT_BT_SIZE)
    raw[0] = prr.INPUT_REPORT_BT
    raw[1] = 0x01
    raw[17 : 17 + MOTION_WINDOW_LEN] = _janela(marca)
    if clique:
        raw[2 + prr.BUTTONS2_OFFSET] |= prr.TOUCHPAD_CLICK_BIT
    raw[2 + prr.JACK_STATUS_OFFSET] = jack
    raw[2 + prr.BATTERY_STATUS_OFFSET] = bateria
    raw[-4:] = bt_crc32(raw[:-4], seed=BT_INPUT_CRC_SEED).to_bytes(4, "little")
    if corrompido:
        raw[20] ^= 0xFF
    return bytes(raw)


class _VpadEspiao:
    def __init__(self) -> None:
        self.janelas: list[bytes] = []
        self.cliques: list[bool] = []
        self.jacks: list[int] = []
        self.baterias: list[tuple[int | None, bool]] = []

    def set_motion_streaming(self, ligado: bool) -> None:  # pragma: no cover
        pass

    def forward_motion(self, janela: bytes, **_como: bool) -> None:
        self.janelas.append(bytes(janela))

    def forward_touchpad_click(self, apertado: bool) -> None:
        self.cliques.append(apertado)

    def forward_jack(self, status: int) -> None:
        self.jacks.append(status)

    def forward_battery(self, pct: int | None, *, charging: bool,
                        from_reader: bool = False) -> None:
        self.baterias.append((pct, charging))


class _Contador:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.crc = 0
        self.base = 0
        crc_real, base_real = prr.bt_crc32, prr._struct_base

        def crc_contado(dados: Any, **kw: Any) -> int:
            self.crc += 1
            return crc_real(dados, **kw)

        def base_contada(report: bytes) -> int | None:
            self.base += 1
            return base_real(report)

        monkeypatch.setattr(prr, "bt_crc32", crc_contado)
        monkeypatch.setattr(prr, "_struct_base", base_contada)


def _rodar_o_laco(reports: list[bytes], vpad: Any) -> PhysicalReportReader:
    escritor, leitor = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    passo = {"t": 0.0}

    def relogio() -> float:
        passo["t"] += 1.0
        return passo["t"]

    reader = PhysicalReportReader(
        path_provider=lambda: "/dev/hidraw-dublê", vpad=vpad, time_fn=relogio,
        jogo_aberto=lambda: True,
    )
    try:
        for r in reports:
            escritor.send(r)
        escritor.close()
        reader._read_until_lost(leitor.fileno())
    finally:
        with contextlib.suppress(OSError):
            leitor.close()
        with contextlib.suppress(OSError):
            escritor.close()
    return reader


class TestUmReportUmaValidacao:
    def test_bt_valida_o_crc_uma_vez_por_report(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        contador = _Contador(monkeypatch)
        vpad = _VpadEspiao()
        reports = [_bt(marca=m, jack=_HP_DETECT, bateria=_BATERIA)
                   for m in range(1, 11)]

        reader = _rodar_o_laco(reports, vpad)

        assert reader.reports_seen == 10
        assert contador.crc == 10, (
            f"{contador.crc} validações de CRC-32 para 10 reports de rádio — "
            f"são {contador.crc / 10:.0f} por report. O laço voltou a resolver "
            "a base uma vez por consumidor (DAEMON-ACORDADO-01)."
        )
        assert contador.base == 10, (
            f"{contador.base} resoluções de `_struct_base` para 10 reports. "
            "Esta é a segunda régua: pega a regressão mesmo que o CRC "
            "tenha sido trocado por algo mais barato."
        )

    def test_usb_resolve_a_base_uma_vez_por_report(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        contador = _Contador(monkeypatch)
        vpad = _VpadEspiao()
        reports = [_usb(marca=m, jack=_HP_DETECT, bateria=_BATERIA)
                   for m in range(1, 11)]

        reader = _rodar_o_laco(reports, vpad)

        assert reader.reports_seen == 10
        assert contador.crc == 0, "report de cabo não valida CRC nenhum"
        assert contador.base == 10

    def test_report_corrompido_tambem_valida_uma_vez_so(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        contador = _Contador(monkeypatch)
        vpad = _VpadEspiao()

        reader = _rodar_o_laco([_bt(marca=m, corrompido=True)
                                for m in range(1, 6)], vpad)

        assert reader.reports_seen == 5
        assert reader.bt_drops == 5, "plataforma.crc32: o CRC ruim é descartado e contado"
        assert contador.crc == 5
        assert vpad.janelas == [], "rádio corrompido não pode virar motion"


class TestOsQuatroCamposContinuamChegando:
    @pytest.mark.parametrize("fabricar", [_usb, _bt], ids=["cabo", "rádio"])
    def test_clique_jack_bateria_e_motion_saem_do_mesmo_report(
        self, fabricar: Any
    ) -> None:
        vpad = _VpadEspiao()
        reports = [
            fabricar(marca=1),
            fabricar(marca=2, clique=True, jack=_HP_DETECT,
                     bateria=_BATERIA),
            fabricar(marca=3, clique=True, jack=_HP_DETECT,
                     bateria=_BATERIA),
        ]

        reader = _rodar_o_laco(reports, vpad)

        assert reader.reports_seen == 3
        assert vpad.janelas == [_janela(1), _janela(2), _janela(3)]
        assert vpad.cliques == [False, True], "o clique sai por BORDA, não por report"
        assert vpad.jacks == [0, _HP_DETECT], "audio.jack.deteccao"
        assert vpad.baterias == [(5, False), (95, False)], "energia.bateria.jogo"
        assert reader.touchpad_clicks == 1
        assert reader.jack_forwards == 2
        assert reader.battery_forwards == 2


class TestAPortaDeQuemSoTemUmReport:
    @pytest.mark.parametrize("fabricar", [_usb, _bt], ids=["cabo", "rádio"])
    def test_com_base_e_sem_base_dao_o_mesmo(self, fabricar: Any) -> None:
        report = fabricar(marca=7, clique=True, jack=_HP_DETECT, bateria=_BATERIA)
        base = prr._struct_base(report)
        assert base is not None

        assert prr._janela_com_base(report, base) == _janela(7)
        assert prr._clique_com_base(report, base) == prr.extract_touchpad_click(report)
        assert prr._jack_com_base(report, base) == prr.extract_jack_status(report)
        assert prr._bateria_com_base(report, base) == prr.extract_battery_status(report)

    def test_o_extrator_publico_ainda_resolve_a_base_sozinho(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        contador = _Contador(monkeypatch)
        report = _bt(marca=3)

        assert prr.extract_touchpad_click(report) is False

        assert contador.base == 1
        assert contador.crc == 1


class TestOReportDeAudioNaoViraInput:
    def test_report_de_audio_nao_entrega_nada(self) -> None:
        vpad = _VpadEspiao()
        raw = bytearray(_bt(marca=4, clique=True, jack=_HP_DETECT,
                            bateria=_BATERIA))
        raw[1] |= prr.INPUT_FLAG_AUDIO
        raw[-4:] = bt_crc32(raw[:-4], seed=BT_INPUT_CRC_SEED).to_bytes(4, "little")

        reader = _rodar_o_laco([bytes(raw)], vpad)

        assert reader.reports_seen == 1
        assert vpad.janelas == []
        assert vpad.cliques == [], "agente não pode virar clique de touchpad"
        assert vpad.jacks == []
        assert vpad.baterias == []
        assert reader.bt_drops == 1


class TestODubleDeLeitorEHonesto:
    def test_cada_report_escrito_vira_exatamente_uma_leitura(self) -> None:
        vpad = _VpadEspiao()
        reports = [_bt(marca=m) for m in range(1, 21)]

        reader = _rodar_o_laco(reports, vpad)

        assert reader.reports_seen == 20
        assert len(vpad.janelas) == 20

    def test_o_relogio_e_o_do_teste_e_nao_o_da_maquina(self) -> None:
        vpad = _VpadEspiao()
        reader = _rodar_o_laco([_bt(marca=m) for m in range(1, 6)], vpad)
        assert reader.windows_emitted == 5


def test_o_modulo_nao_ficou_com_extrator_orfao() -> None:
    assert not hasattr(prr, "extract_motion_window")
    assert "extract_motion_window" not in prr.__all__
    for nome in (
        "extract_touchpad_click",
        "extract_jack_status",
        "extract_battery_status",
    ):
        assert callable(getattr(prr, nome)), f"{nome} sumiu do módulo"
    assert os.path.basename(prr.__file__) == "physical_report_reader.py"


async def _aguardar_condicao(
    predicate: Callable[[], bool], *, timeout: float = 5.0, passo: float = 0.02
) -> bool:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while loop.time() < deadline:
        if predicate():
            return True
        await asyncio.sleep(passo)
    return predicate()


def _daemon_hermetico() -> Daemon:
    daemon = Daemon(
        controller=FakeController(transport="usb"),
        config=DaemonConfig(ipc_enabled=False, udp_enabled=False),
    )
    daemon._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="test-hid")
    daemon._external_executor = ThreadPoolExecutor(
        max_workers=1, thread_name_prefix="test-ext"
    )
    return daemon


class _FakeSyncTravado:
    def __init__(self, gate: threading.Event) -> None:
        self._gate = gate
        self.chamadas = 0

    def tick(self) -> None:
        self.chamadas += 1
        self._gate.wait(timeout=5.0)


async def test_schedule_nunca_aguarda_tick_travado_e_pula_com_guard_de_reentrancia() -> None:
    gate = threading.Event()
    daemon = _daemon_hermetico()
    fake_sync = _FakeSyncTravado(gate)
    daemon._external_led_sync = fake_sync

    try:
        for _ in range(3):
            daemon._schedule_external_tick()
            await asyncio.sleep(0)

        assert fake_sync.chamadas == 1, (
            "só o 1º ciclo deveria ter disparado o tick de verdade"
        )
        assert daemon._external_tick_skipped == 2, (
            "os 2 ciclos seguintes deveriam ter pulado (task anterior pendente)"
        )
        task = daemon._external_tick_task
        assert task is not None and not task.done()
    finally:
        gate.set()
        task = daemon._external_tick_task
        if task is not None:
            with contextlib.suppress(Exception):
                await asyncio.wait_for(task, timeout=2.0)
        daemon._executor.shutdown(wait=True)  # type: ignore[union-attr]
        daemon._external_executor.shutdown(wait=True)  # type: ignore[union-attr]


async def test_dois_timeouts_consecutivos_degradam_e_travam_o_agendamento(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(lc, "EXTERNAL_TICK_TIMEOUT_SEC", 0.05)
    spy = MagicMock()
    monkeypatch.setattr(lc, "logger", spy)

    gate = threading.Event()
    daemon = _daemon_hermetico()
    daemon._external_led_sync = _FakeSyncTravado(gate)

    try:
        daemon._schedule_external_tick()
        await asyncio.sleep(0.2)
        assert daemon._external_tick_timeouts == 1
        assert daemon._external_tick_degraded is False
        warn_events = [c.args[0] for c in spy.warning.call_args_list]
        assert "external_tick_pendurado" in warn_events

        daemon._schedule_external_tick()
        await asyncio.sleep(0.2)
        assert daemon._external_tick_timeouts == 2
        assert daemon._external_tick_degraded is True
        error_events = [c.args[0] for c in spy.error.call_args_list]
        assert "external_tick_pendurado" in error_events
        info_events = [c.args[0] for c in spy.info.call_args_list]
        assert "external_tick_degradado" in info_events

        task_antes = daemon._external_tick_task
        daemon._schedule_external_tick()
        await asyncio.sleep(0.05)
        assert daemon._external_tick_task is task_antes, (
            "degradado não pode agendar discover de novo sozinho"
        )
        assert daemon._external_tick_watch is not None

        monkeypatch.setattr(daemon._external_tick_watch, "poll", lambda: True)
        daemon._schedule_external_tick()
        assert daemon._external_tick_degraded is False
        assert daemon._external_tick_timeouts == 0
        recovered_events = [c.args[0] for c in spy.info.call_args_list]
        assert "external_tick_recuperado" in recovered_events
    finally:
        gate.set()
        daemon._executor.shutdown(wait=True)  # type: ignore[union-attr]
        daemon._external_executor.shutdown(wait=True)  # type: ignore[union-attr]


async def test_tick_que_termina_a_tempo_zera_o_contador_de_timeouts() -> None:
    daemon = _daemon_hermetico()
    daemon._external_tick_timeouts = 1

    calls: list[int] = []

    class _FakeSyncOk:
        def tick(self) -> None:
            calls.append(1)

    daemon._external_led_sync = _FakeSyncOk()
    try:
        daemon._schedule_external_tick()
        task = daemon._external_tick_task
        assert task is not None
        await asyncio.wait_for(task, timeout=2.0)
        assert calls == [1]
        assert daemon._external_tick_timeouts == 0
    finally:
        daemon._executor.shutdown(wait=True)  # type: ignore[union-attr]
        daemon._external_executor.shutdown(wait=True)  # type: ignore[union-attr]


async def test_pool_do_tick_de_externos_e_isolado_do_pool_do_poll_loop() -> None:
    daemon = Daemon(
        controller=FakeController(transport="usb"),
        config=DaemonConfig(ipc_enabled=False, udp_enabled=False),
    )
    run_task = asyncio.create_task(daemon.run())
    try:
        assert await _aguardar_condicao(
            lambda: None not in (daemon._executor, daemon._external_executor), timeout=10.0)
        assert daemon._executor is not daemon._external_executor, (
            "o tick de externos NÃO PODE reusar o pool de que read_state "
            "depende — reintroduziria o esgotamento do achado pós-auditoria"
        )
        do_laco: Any = vars(asyncio.get_running_loop())["_default_executor"]
        assert await _aguardar_condicao(
            lambda: len(do_laco._threads) == do_laco.vagas, timeout=5.0)
    finally:
        daemon.stop()
        await run_task


async def test_dois_timeouts_consecutivos_do_tick_nao_penduram_read_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:

    monkeypatch.setattr(lc, "EXTERNAL_TICK_TIMEOUT_SEC", 0.1)
    gate = threading.Event()

    class _FakeSyncTravadoParaSempre:
        def tick(self) -> None:
            gate.wait()

    states = [
        ControllerState(
            battery_pct=80, l2_raw=0, r2_raw=0, connected=True, transport="usb"
        )
        for _ in range(4000)
    ]
    daemon = Daemon(
        controller=FakeController(transport="usb", states=states),
        config=DaemonConfig(
            poll_hz=200,
            ipc_enabled=False,
            udp_enabled=False,
            autoswitch_enabled=False,
            mouse_emulation_enabled=False,
            keyboard_emulation_enabled=False,
        ),
    )

    run_task = asyncio.create_task(daemon.run())
    try:
        await asyncio.sleep(0.05)
        daemon._external_led_sync = _FakeSyncTravadoParaSempre()

        ticks_antes = daemon.store.counter("poll.tick")
        degradou = await _aguardar_condicao(
            lambda: daemon._external_tick_degraded, timeout=10.0
        )
        assert degradou, (
            "não atravessou os 2 timeouts CONSECUTIVOS + degradação em 10s "
            "— é essa sequência que esgotava o pool compartilhado no achado"
        )
        assert daemon._external_tick_timeouts >= 2
        ticks_depois = daemon.store.counter("poll.tick")

        assert ticks_depois - ticks_antes > 200, (
            "poll loop pendurou mesmo com os 2 pools isolados — regressão "
            "do achado pós-auditoria (esgotamento do pool compartilhado com "
            "read_state)"
        )
    finally:
        gate.set()
        daemon.stop()
        await run_task


def test_schedule_e_noop_sem_fiacao_dos_externos() -> None:
    daemon = Daemon(
        controller=FakeController(transport="usb"),
        config=DaemonConfig(ipc_enabled=False, udp_enabled=False),
    )
    assert daemon._external_led_sync is None
    daemon._schedule_external_tick()
    assert daemon._external_tick_task is None


UNIQ_A = "aabbcc000001"


UNIQ_B = "aabbcc000002"


UNIQ_C = "aabbcc000003"


BOOT = "boot-teste-lampada"


class _CoopEspiao:
    def __init__(self, diario: list[str]) -> None:
        self._diario = diario
        self.chamadas: list[bool] = []

    def sync(self, *, force: bool = False, origem: str | None = None) -> None:
        self.chamadas.append(force)
        self._diario.append("coop.sync")


@dataclass
class _FakeDaemon:
    display_authority: str = "daemon"
    identity_registry: Any = None
    external_registry: Any = None
    _coop_manager: Any = None
    diario: list[str] = field(default_factory=list)

    def _schedule_external_tick(self) -> None:
        self.diario.append("external_tick")


@pytest.fixture
def config_isolado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:

    def fake_config_dir(ensure: bool = False) -> Path:
        if ensure:
            tmp_path.mkdir(parents=True, exist_ok=True)
        return tmp_path

    monkeypatch.setattr(xdg_paths, "config_dir", fake_config_dir)
    monkeypatch.setattr(id_mod, "_read_boot_id", lambda: BOOT)
    monkeypatch.setattr(ei_mod, "_read_boot_id", lambda: BOOT)
    return tmp_path


def _servidor(
    tmp_path: Path, ds: ControllerIdentityRegistry
) -> tuple[IpcServer, _FakeDaemon, _CoopEspiao, list[str]]:
    diario: list[str] = []
    fc = FakeController(transport="usb")
    fc.connect()
    fc.reassert_resolved_outputs = lambda: diario.append("reassert")  # type: ignore[method-assign]
    store = StateStore()
    manager = ProfileManager(controller=fc, store=store)
    coop = _CoopEspiao(diario)
    daemon = _FakeDaemon(
        identity_registry=ds, external_registry=None, _coop_manager=coop, diario=diario
    )
    server = IpcServer(
        controller=fc,
        store=store,
        profile_manager=manager,
        socket_path=tmp_path / "lampada.sock",
        daemon=daemon,
    )
    return server, daemon, coop, diario


def _mesa_de_dois(tmp_path: Path) -> tuple[IpcServer, _CoopEspiao, list[str]]:
    ds = ControllerIdentityRegistry()
    ds.sync_connected([UNIQ_A, UNIQ_B])
    server, _daemon, coop, diario = _servidor(tmp_path, ds)
    return server, coop, diario


async def _esperar_repintura(server: IpcServer) -> None:
    for _ in range(50):
        em_voo = list(getattr(server, "_repinturas_em_voo", ()) or ())
        if em_voo:
            await asyncio.gather(*em_voo, return_exceptions=True)
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        if not getattr(server, "_repinturas_em_voo", None):
            return
    raise AssertionError("a repintura despachada nunca terminou")


class TestONumeroAcendeALampada:
    @pytest.mark.asyncio
    async def test_number_set_republica_a_camada_do_coop(
        self, config_isolado: Path
    ) -> None:
        server, coop, _diario = _mesa_de_dois(config_isolado)

        resultado = await server._handle_identity_number_set(
            {"uniq": UNIQ_B, "number": 1}
        )
        await _esperar_repintura(server)

        assert resultado["ok"] is True
        assert coop.chamadas, (
            "renumerar não republicou a camada do co-op — a lâmpada fica no "
            "número velho até o próximo hotplug"
        )

    @pytest.mark.asyncio
    async def test_o_sync_e_forcado(self, config_isolado: Path) -> None:
        server, coop, _diario = _mesa_de_dois(config_isolado)

        await server._handle_identity_number_set({"uniq": UNIQ_B, "number": 1})
        await _esperar_repintura(server)

        assert coop.chamadas == [True], (
            f"o co-op foi sincronizado sem `force=True`: {coop.chamadas}"
        )

    @pytest.mark.asyncio
    async def test_o_coop_vem_antes_do_reassert(self, config_isolado: Path) -> None:
        server, _coop, diario = _mesa_de_dois(config_isolado)

        await server._handle_identity_number_set({"uniq": UNIQ_B, "number": 1})
        await _esperar_repintura(server)

        assert diario == ["coop.sync", "reassert", "external_tick"], (
            f"a ordem das três repinturas mudou: {diario}"
        )

    @pytest.mark.asyncio
    async def test_o_numero_que_ja_tem_repinta_o_controle(self, config_isolado: Path) -> None:
        server, coop, diario = _mesa_de_dois(config_isolado)

        resultado = await server._handle_identity_number_set(
            {"uniq": UNIQ_A, "number": 1}
        )
        await _esperar_repintura(server)

        assert resultado["ok"] is True
        assert resultado["changed"] == {}
        assert coop.chamadas == [True]
        assert diario == ["coop.sync", "reassert", "external_tick"]

    @pytest.mark.asyncio
    async def test_recusa_nao_repinta(self, config_isolado: Path) -> None:
        server, coop, diario = _mesa_de_dois(config_isolado)

        resultado = await server._handle_identity_number_set(
            {"uniq": UNIQ_B, "number": 9}
        )

        assert resultado["ok"] is False
        assert resultado["reason"] == "numero_fora_da_mesa"
        assert coop.chamadas == []
        assert diario == []


class TestOGemeoRenumber:
    @pytest.mark.asyncio
    async def test_renumber_republica_a_camada_do_coop_na_mesma_ordem(
        self, config_isolado: Path
    ) -> None:
        ds = ControllerIdentityRegistry()
        ds.sync_connected([UNIQ_A, UNIQ_B, UNIQ_C])
        ds.sync_connected([UNIQ_A, UNIQ_C])
        server, _daemon, coop, diario = _servidor(config_isolado, ds)

        resultado = await server._handle_identity_renumber({})
        await _esperar_repintura(server)

        assert resultado["ok"] is True
        if not resultado["renumbered"]:
            pytest.skip("não se aplica: nada a compactar nesta fila — o ramo não é exercitado")
        assert coop.chamadas == [True]
        assert diario == ["coop.sync", "reassert", "external_tick"]

    @pytest.mark.asyncio
    async def test_renumber_no_op_nao_repinta(self, config_isolado: Path) -> None:
        ds = ControllerIdentityRegistry()
        ds.sync_connected([UNIQ_A, UNIQ_B])
        server, _daemon, coop, diario = _servidor(config_isolado, ds)

        resultado = await server._handle_identity_renumber({})

        assert resultado["ok"] is True
        assert resultado["renumbered"] == {}
        assert coop.chamadas == []
        assert diario == []


class TestARepinturaNaoDerrubaARenumeracao:
    @pytest.mark.asyncio
    async def test_coop_que_levanta_nao_perde_o_numero(
        self, config_isolado: Path
    ) -> None:
        ds = ControllerIdentityRegistry()
        ds.sync_connected([UNIQ_A, UNIQ_B])
        server, daemon, _coop, diario = _servidor(config_isolado, ds)

        class _CoopQuebrado:
            def sync(self, *, force: bool = False, origem: str | None = None) -> None:
                raise RuntimeError("uhid morreu no meio")

        daemon._coop_manager = _CoopQuebrado()

        resultado = await server._handle_identity_number_set(
            {"uniq": UNIQ_B, "number": 1}
        )
        await _esperar_repintura(server)

        assert resultado["ok"] is True
        assert ds.slot_for(UNIQ_B, assign=False) == 1
        assert ds.slot_for(UNIQ_A, assign=False) == 2
        assert diario == ["reassert", "external_tick"]

    @pytest.mark.asyncio
    async def test_daemon_ausente_nao_quebra_o_handler(
        self, config_isolado: Path
    ) -> None:
        ds = ControllerIdentityRegistry()
        ds.sync_connected([UNIQ_A, UNIQ_B])
        fc = FakeController(transport="usb")
        fc.connect()
        store = StateStore()
        server = IpcServer(
            controller=fc,
            store=store,
            profile_manager=ProfileManager(controller=fc, store=store),
            socket_path=config_isolado / "sem-daemon.sock",
            daemon=None,
        )
        resultado = await server._handle_identity_number_set(
            {"uniq": UNIQ_B, "number": 1}
        )

        assert isinstance(resultado, dict)
        assert "ok" in resultado


class _SomQueOuve:
    def __init__(self) -> None:
        self.trocados: list[tuple[str, ...]] = []

    def a_tela_trocou(self, chaves: tuple[str, ...]) -> None:
        self.trocados.append(tuple(chaves))


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("alvo", "numero", "trocados"),
    [(UNIQ_B, 1, {UNIQ_A, UNIQ_B}), (UNIQ_A, 1, set())],
    ids=["troca", "o-mesmo-numero"],
)
async def test_o_numero_dado_na_tela_chega_ao_som_so_com_os_trocados(
    config_isolado: Path, alvo: str, numero: int, trocados: set[str]
) -> None:
    ds = ControllerIdentityRegistry()
    ds.sync_connected([UNIQ_A, UNIQ_B])
    server, daemon, _coop, _diario = _servidor(config_isolado, ds)
    som = _SomQueOuve()
    daemon._alto_falante_subsystem = som  # type: ignore[attr-defined]

    resultado = await server._handle_identity_number_set({"uniq": alvo, "number": numero})
    await _esperar_repintura(server)

    assert resultado["ok"] is True
    ouvidos = {c.replace(":", "").lower() for chamada in som.trocados for c in chamada}
    assert ouvidos == trocados, (
        f"a troca dada na tela não chegou ao som só com os trocados: {som.trocados}")


def _make_daemon(
    ps_button_action: str = "steam",
    ps_button_command: list[str] | None = None,
    mouse_emulation_enabled: bool = False,
) -> Daemon:
    return Daemon(
        controller=FakeController(transport="usb", states=[]),
        config=DaemonConfig(
            ps_button_action=ps_button_action,  # type: ignore[arg-type]
            ps_button_command=ps_button_command or [],
            mouse_emulation_enabled=mouse_emulation_enabled,
            ipc_enabled=False,
            udp_enabled=False,
            autoswitch_enabled=False,
        ),
    )


def _make_ipc(daemon: Daemon | None = None) -> IpcServer:
    fc = FakeController(transport="usb", states=[])
    store = StateStore()
    pm = MagicMock()
    return IpcServer(
        controller=fc,
        store=store,
        profile_manager=pm,
        daemon=daemon,
    )


@pytest.mark.parametrize("antes, depois", [("steam", "none"), ("none", "steam")])
def test_reload_config_troca_o_que_o_ps_abre(monkeypatch, antes, depois):
    chamadas: list[str] = []
    monkeypatch.setattr(_sl, "open_or_focus_steam", lambda **_kw: chamadas.append("steam") or True)
    daemon = _make_daemon(ps_button_action=antes)
    daemon._start_hotkey_manager()
    daemon.reload_config(DaemonConfig(
        ps_button_action=depois, ipc_enabled=False, udp_enabled=False, autoswitch_enabled=False))

    daemon._hotkey_manager.on_ps_solo()
    assert daemon._hotkey_manager.on_ps_solo.esperar(5.0)
    assert chamadas == ["steam"] * (depois == "steam")


def test_reload_config_recria_hotkey_manager():
    daemon = _make_daemon()
    daemon._start_hotkey_manager()
    instancia_antiga = daemon._hotkey_manager

    novo_cfg = DaemonConfig(
        ps_button_action="none",
        ipc_enabled=False,
        udp_enabled=False,
        autoswitch_enabled=False,
    )
    daemon.reload_config(novo_cfg)

    assert daemon._hotkey_manager is not instancia_antiga
    assert daemon._hotkey_manager is not None


def test_reload_config_mouse_ligado_chama_set_mouse_emulation(monkeypatch):
    daemon = _make_daemon(mouse_emulation_enabled=False)
    daemon._start_hotkey_manager()

    chamadas: list[tuple[bool, Any, Any]] = []

    def _fake_set_mouse(
        enabled: bool,
        speed: int | None = None,
        scroll_speed: int | None = None,
        **_kw: object,
    ) -> bool:
        chamadas.append((enabled, speed, scroll_speed))
        return True

    monkeypatch.setattr(daemon, "set_mouse_emulation", _fake_set_mouse)

    novo_cfg = DaemonConfig(
        mouse_emulation_enabled=True,
        mouse_speed=8,
        mouse_scroll_speed=2,
        ipc_enabled=False,
        udp_enabled=False,
        autoswitch_enabled=False,
    )
    daemon.reload_config(novo_cfg)

    assert len(chamadas) == 1
    enabled, speed, scroll_speed = chamadas[0]
    assert enabled is True
    assert speed == 8
    assert scroll_speed == 2


def test_reload_config_mouse_sem_mudanca_nao_chama_set_mouse_emulation(monkeypatch):
    daemon = _make_daemon(mouse_emulation_enabled=False)
    daemon._start_hotkey_manager()

    chamadas: list[bool] = []
    monkeypatch.setattr(
        daemon,
        "set_mouse_emulation",
        lambda enabled, **_kw: chamadas.append(enabled) or True,
    )

    novo_cfg = DaemonConfig(
        mouse_emulation_enabled=False,
        ps_button_action="none",
        ipc_enabled=False,
        udp_enabled=False,
        autoswitch_enabled=False,
    )
    daemon.reload_config(novo_cfg)

    assert chamadas == [], "set_mouse_emulation não deve ser chamado se estado não mudou"


@pytest.mark.asyncio
async def test_ipc_daemon_reload_retorna_config_atualizado():
    daemon = _make_daemon(ps_button_action="steam")
    daemon._start_hotkey_manager()

    ipc = _make_ipc(daemon=daemon)

    resultado = await ipc._handle_daemon_reload(
        {"config_overrides": {"ps_button_action": "none"}}
    )

    assert resultado["status"] == "ok"
    assert "config" in resultado
    assert resultado["config"]["ps_button_action"] == "none"
    assert daemon.config.ps_button_action == "none"


@pytest.mark.asyncio
async def test_ipc_daemon_reload_sem_overrides_preserva_config():
    daemon = _make_daemon(ps_button_action="steam")
    daemon._start_hotkey_manager()

    ipc = _make_ipc(daemon=daemon)

    resultado = await ipc._handle_daemon_reload({})

    assert resultado["status"] == "ok"
    cfg = resultado["config"]
    assert cfg["ps_button_action"] == "steam"


@pytest.mark.asyncio
async def test_ipc_daemon_reload_rejeita_campo_desconhecido():
    daemon = _make_daemon()
    daemon._start_hotkey_manager()
    ipc = _make_ipc(daemon=daemon)

    with pytest.raises(ValueError, match="campos desconhecidos"):
        await ipc._handle_daemon_reload(
            {"config_overrides": {"campo_inexistente": 42}}
        )


@pytest.mark.asyncio
async def test_ipc_daemon_reload_daemon_none_retorna_erro():
    ipc = _make_ipc(daemon=None)

    with pytest.raises(ValueError, match="daemon não disponível"):
        await ipc._handle_daemon_reload({})


@pytest.mark.asyncio
async def test_ipc_daemon_reload_config_overrides_nao_dict_rejeita():
    daemon = _make_daemon()
    daemon._start_hotkey_manager()
    ipc = _make_ipc(daemon=daemon)

    with pytest.raises(ValueError, match="deve ser objeto"):
        await ipc._handle_daemon_reload({"config_overrides": "invalido"})


_ADAPTADOR = "aa:bb:cc:99:88:77"


_ENSAIO: tuple[tuple[str, str, str, str, float, bool], ...] = (
    ("0028", "aa:bb:cc:11:22:01", "0x00000811", "/dev/hidraw6", 64_740.852, True),
    ("0029", "aa:bb:cc:11:22:02", "0x00001111", "/dev/hidraw7", 64_762.210, True),
    ("002a", "aa:bb:cc:11:22:03", "0x00000710", "/dev/hidraw8", 64_774.901, True),
    ("002b", "aa:bb:cc:11:22:04", "0x00000711", "/dev/hidraw9", 64_793.102, True),
    ("0033", "aa:bb:cc:11:22:01", "0x00000811", "/dev/hidraw6", 71_507.534, False),
    ("0034", "aa:bb:cc:11:22:03", "0x00000710", "/dev/hidraw8", 71_510.240, False),
)


def _instancia(linha: tuple[str, str, str, str, float, bool]) -> sb.Instancia:
    instancia, uniq, hw, no, _quando, _sujo = linha
    return sb.Instancia(
        instancia=instancia,
        uniq=uniq,
        adaptador=_ADAPTADOR,
        hw_version=hw,
        input_n=None,
        hidraw=no,
        transporte="bt",
    )


def _instancias_do_ensaio() -> list[sb.Instancia]:
    return [_instancia(linha) for linha in _ENSAIO]


def _nascimentos_do_ensaio() -> dict[str, sb.Nascimento]:
    return {
        instancia: sb.Nascimento(
            instancia=instancia,
            quando=quando,
            no=no,
            transporte="bt",
            escritor=(600105,) if sujo else (),
            sujo=sujo,
        )
        for instancia, _uniq, _hw, no, quando, sujo in _ENSAIO
    }


def como_o_backend_escreve(uniq: str) -> str:
    return "".join(ch for ch in uniq.lower() if ch in "0123456789abcdef")


_MAPA_DO_ENSAIO: dict[str, str] = {
    como_o_backend_escreve(uniq): no for _i, uniq, _hw, no, _q, _s in _ENSAIO
}


def _leituras_do_ensaio() -> list[sb.Leitura]:
    return sb.veredito_do_nascimento(
        instancias=_instancias_do_ensaio(), nascimentos=_nascimentos_do_ensaio()
    )


class TestOCarimboEPorInstancia:
    def test_quatro_nascem_condenadas_e_duas_sas(self) -> None:
        cartorio = sb.CartorioDoNascimento()
        cartorio.observar(_instancias_do_ensaio(), agora=100.0)
        cartorio.carimbar(_leituras_do_ensaio(), agora=100.0)

        condenados = {c.instancia for c in cartorio.condenados()}
        assert condenados == {"0028", "0029", "002a", "002b"}
        sas = {
            c.instancia
            for c in cartorio.todos()
            if c.confianca == sb.CONFIANCA_LIMPA
        }
        assert sas == {"0033", "0034"}

    def test_a_pergunta_depois_nao_le_o_diario(self, monkeypatch) -> None:
        cartorio = sb.CartorioDoNascimento()
        cartorio.observar(_instancias_do_ensaio(), agora=100.0)
        cartorio.carimbar(_leituras_do_ensaio(), agora=100.0)

        def _bomba(**_kwargs: object) -> None:
            raise AssertionError(
                "o cartório voltou a ler o diário para responder — era ele que "
                "existia para não precisar disso"
            )

        monkeypatch.setattr(sb, "nascimentos_do_udev", _bomba)
        assert cartorio.da_instancia("0028").pede_reconexao is True
        assert cartorio.da_instancia("0033").pede_reconexao is False
        assert cartorio.do_uniq("aa:bb:cc:11:22:02").confianca == sb.CONFIANCA_SUSPEITA
        assert len(cartorio.todos()) == 6

    def test_a_instancia_que_some_e_esquecida(self) -> None:
        cartorio = sb.CartorioDoNascimento()
        cartorio.observar(_instancias_do_ensaio(), agora=100.0)
        cartorio.carimbar(_leituras_do_ensaio(), agora=100.0)

        sobrou = [i for i in _instancias_do_ensaio() if i.instancia == "0033"]
        cartorio.observar(sobrou, agora=200.0)
        assert [c.instancia for c in cartorio.todos()] == ["0033"]
        assert cartorio.da_instancia("0028") is None

    def test_sem_carimbo_a_resposta_e_none_e_nunca_limpa(self) -> None:
        cartorio = sb.CartorioDoNascimento()
        assert cartorio.da_instancia("0033") is None
        assert cartorio.do_uniq("aa:bb:cc:11:22:01") is None


class TestSuspeitaNaoVoltaAtras:
    def test_leitura_posterior_nao_absolve(self) -> None:
        cartorio = sb.CartorioDoNascimento()
        alvo = _instancia(_ENSAIO[0])
        cartorio.observar([alvo], agora=100.0)
        cartorio.carimbar(
            sb.veredito_do_nascimento(instancias=[alvo], nascimentos=_nascimentos_do_ensaio()),
            agora=100.0,
        )
        assert cartorio.da_instancia("0028").pede_reconexao is True

        cartorio.carimbar(
            sb.veredito_do_nascimento(instancias=[alvo], nascimentos={}), agora=101.0
        )
        assert cartorio.da_instancia("0028").confianca == sb.CONFIANCA_SUSPEITA

    def test_o_carimbo_suspeito_ja_nasce_firme(self) -> None:
        cartorio = sb.CartorioDoNascimento()
        alvo = _instancia(_ENSAIO[0])
        cartorio.observar([alvo], agora=100.0)
        cartorio.carimbar(
            sb.veredito_do_nascimento(instancias=[alvo], nascimentos=_nascimentos_do_ensaio()),
            agora=100.0,
        )
        assert cartorio.observar([alvo], agora=100.5) == []


class TestASondaAoVivoSoAgrava:
    def _limpa(self) -> tuple[sb.Instancia, list[sb.Leitura]]:
        alvo = _instancia(_ENSAIO[4])
        return alvo, sb.veredito_do_nascimento(
            instancias=[alvo], nascimentos=_nascimentos_do_ensaio()
        )

    def test_agrava_quem_nasceu_sob_nossos_olhos_dentro_da_janela(self) -> None:
        alvo, leituras = self._limpa()
        cartorio = sb.CartorioDoNascimento()
        cartorio.observar([], agora=100.0)
        cartorio.observar([alvo], agora=101.0)
        cartorio.carimbar(
            leituras, agora=101.0, nos_segurados={"/dev/hidraw6"}
        )
        assert cartorio.da_instancia("0033").pede_reconexao is True

    def test_nao_agrava_quem_ja_estava_na_mesa(self) -> None:
        alvo, leituras = self._limpa()
        cartorio = sb.CartorioDoNascimento()
        cartorio.observar([alvo], agora=100.0)
        cartorio.carimbar(
            leituras, agora=100.0, nos_segurados={"/dev/hidraw6"}
        )
        assert cartorio.da_instancia("0033").confianca == sb.CONFIANCA_LIMPA

    def test_nao_agrava_depois_que_a_janela_fecha(self) -> None:
        alvo, leituras = self._limpa()
        cartorio = sb.CartorioDoNascimento()
        cartorio.observar([], agora=100.0)
        cartorio.observar([alvo], agora=101.0)
        cartorio.carimbar(
            leituras,
            agora=101.0 + sb.JANELA_DE_NASCIMENTO_S,
            nos_segurados={"/dev/hidraw6"},
        )
        assert cartorio.da_instancia("0033").confianca == sb.CONFIANCA_LIMPA

    def test_o_no_do_vizinho_nao_condena(self) -> None:
        alvo, leituras = self._limpa()
        cartorio = sb.CartorioDoNascimento()
        cartorio.observar([], agora=100.0)
        cartorio.observar([alvo], agora=101.0)
        cartorio.carimbar(leituras, agora=101.0, nos_segurados={"/dev/hidraw9"})
        assert cartorio.da_instancia("0033").confianca == sb.CONFIANCA_LIMPA


class TestOHwVersionNaoEIdentidade:
    def test_a_busca_por_hw_version_devolve_lista(self) -> None:
        cartorio = sb.CartorioDoNascimento()
        cartorio.observar(_instancias_do_ensaio(), agora=100.0)
        cartorio.carimbar(_leituras_do_ensaio(), agora=100.0)

        achados = cartorio.do_hw_version("0x00000811")
        assert {c.instancia for c in achados} == {"0028", "0033"}
        assert {c.pede_reconexao for c in achados} == {True, False}, (
            "duas conexões da mesma placa com vereditos OPOSTOS: devolver uma só "
            "faria a tela mostrar o veredito do controle errado"
        )

    def test_o_uniq_e_a_chave_que_a_tela_usa(self) -> None:
        vivas = [i for i in _instancias_do_ensaio() if i.instancia in {"0029", "002b"}]
        cartorio = sb.CartorioDoNascimento()
        cartorio.observar(vivas, agora=100.0)
        cartorio.carimbar(
            sb.veredito_do_nascimento(instancias=vivas, nascimentos=_nascimentos_do_ensaio()),
            agora=100.0,
        )
        assert cartorio.do_uniq("aa:bb:cc:11:22:02").instancia == "0029"
        assert cartorio.do_uniq("AA:BB:CC:11:22:04").instancia == "002b"
        assert cartorio.do_uniq("aa:bb:cc:11:22:99") is None


class TestMeiaReguaNaoAbsolve:
    def test_escritor_desconhecido_e_nao_sei(self) -> None:
        alvo = _instancia(_ENSAIO[4])
        nascimentos = {
            "0033": sb.Nascimento(
                instancia="0033",
                quando=71_507.534,
                no="/dev/hidraw6",
                transporte="bt",
                escritor_conhecido=False,
            )
        }
        (leitura,) = sb.veredito_do_nascimento(instancias=[alvo], nascimentos=nascimentos)
        assert leitura.confianca == sb.CONFIANCA_NAO_SEI
        assert not leitura.pede_reconexao


class _ControllerFalso:
    def __init__(self, mapa: dict[str, str]) -> None:
        self._mapa = mapa

    def nos_hidraw_por_uniq(self) -> dict[str, str]:
        return dict(self._mapa)


class _DaemonFalso:
    def __init__(
        self,
        *,
        nativo: bool = False,
        nos: tuple[str, ...] = (),
        segura: dict[str, str] | None = None,
    ) -> None:
        self._nativo = nativo
        self._cartorio_do_nascimento = None
        self.controller = _ControllerFalso(
            segura if segura is not None else _MAPA_DO_ENSAIO
        )
        self._sentinela_de_escritor_cru = SentinelaDeEscritorCru(
            sonda=lambda _alvos: {no: [os.getpid()] for no in nos}
        )
        if nos:
            self._sentinela_de_escritor_cru.sondar(nos, 0.0, forcar=True)

    async def _run_blocking(self, fn: Any, *args: Any) -> Any:
        return fn(*args)

    def is_native_mode(self) -> bool:
        return self._nativo


def _carimbar(daemon: Any, agora: float = 0.0) -> int:
    return asyncio.run(cn.carimbar_o_nascimento(daemon, agora=agora))


@pytest.fixture()
def ensaio_no_sysfs(monkeypatch):
    vivas: list[sb.Instancia] = _instancias_do_ensaio()

    def _enumerar(*_a: object, **_k: object) -> list[sb.Instancia]:
        return list(vivas)

    monkeypatch.setattr(cn, "instancias_dualsense", _enumerar)
    return vivas


@pytest.fixture()
def diario_do_ensaio(monkeypatch):
    chamadas: list[int] = []
    real = sb.veredito_do_nascimento

    def _ler(**kwargs: Any) -> list[sb.Leitura]:
        chamadas.append(1)
        return real(
            instancias=kwargs.get("instancias"),
            nascimentos=_nascimentos_do_ensaio(),
        )

    monkeypatch.setattr(cn, "veredito_do_nascimento", _ler)
    return chamadas


class TestOTiqueDeHotplugCarimba:
    def test_o_tique_carimba_as_seis_com_quatro_condenadas(
        self, ensaio_no_sysfs, diario_do_ensaio
    ) -> None:
        daemon = _DaemonFalso()
        assert _carimbar(daemon) == 6
        cartorio = cn.cartorio_do_nascimento_de(daemon)
        assert {c.instancia for c in cartorio.condenados()} == {
            "0028",
            "0029",
            "002a",
            "002b",
        }

    def test_o_segundo_tique_nao_le_o_diario_de_novo(
        self, ensaio_no_sysfs, diario_do_ensaio
    ) -> None:
        daemon = _DaemonFalso()
        _carimbar(daemon, agora=0.0)
        assert len(diario_do_ensaio) == 1
        assert _carimbar(daemon, agora=30.0) == 2
        assert _carimbar(daemon, agora=60.0) == 0
        assert _carimbar(daemon, agora=90.0) == 0
        assert len(diario_do_ensaio) == 2, (
            "o tique voltou a ler o diário com a mesa parada — o carimbo deixou "
            "de ser memória e virou consulta de 30 em 30 segundos"
        )

    def test_o_cartorio_e_um_so_por_daemon(self, ensaio_no_sysfs, diario_do_ensaio):
        daemon = _DaemonFalso()
        assert cn.cartorio_do_nascimento_de(daemon) is cn.cartorio_do_nascimento_de(
            daemon
        )

    def test_o_modo_nativo_nao_fabrica_limpa(self, ensaio_no_sysfs, monkeypatch):
        def _bomba(**_k: object) -> list[sb.Leitura]:
            raise AssertionError(
                "o Modo Nativo leu o diário — e ali o diário NÃO tem a linha do "
                "escritor, porque o produto não sonda por regra de quem usa"
            )

        monkeypatch.setattr(cn, "veredito_do_nascimento", _bomba)
        daemon = _DaemonFalso(nativo=True)
        assert _carimbar(daemon) == 6
        cartorio = cn.cartorio_do_nascimento_de(daemon)
        assert {c.confianca for c in cartorio.todos()} == {sb.CONFIANCA_NAO_SEI}
        assert cartorio.condenados() == []

    def test_o_modo_nativo_nao_agrava_com_foto_velha(self, monkeypatch) -> None:
        chegada = _instancia(_ENSAIO[4])
        vivas: list[sb.Instancia] = []
        monkeypatch.setattr(cn, "instancias_dualsense", lambda *_a, **_k: list(vivas))

        daemon = _DaemonFalso(
            nativo=True,
            nos=("/dev/hidraw6",),
            segura={como_o_backend_escreve(chegada.uniq): "/dev/hidraw6"},
        )
        assert _carimbar(daemon, agora=0.0) == 0
        vivas.append(chegada)
        assert _carimbar(daemon, agora=1.0) == 1
        carimbo = cn.cartorio_do_nascimento_de(daemon).da_instancia("0033")
        assert carimbo.confianca == sb.CONFIANCA_NAO_SEI
        assert carimbo.pede_reconexao is False

    def test_a_sonda_do_daemon_condena_a_conexao_recem_chegada(
        self, monkeypatch, diario_do_ensaio
    ) -> None:
        chegada = _instancia(_ENSAIO[4])
        vivas: list[sb.Instancia] = []
        monkeypatch.setattr(cn, "instancias_dualsense", lambda *_a, **_k: list(vivas))

        daemon = _DaemonFalso(
            nos=("/dev/hidraw6",),
            segura={como_o_backend_escreve(chegada.uniq): "/dev/hidraw6"},
        )
        assert _carimbar(daemon, agora=0.0) == 0
        vivas.append(chegada)
        assert _carimbar(daemon, agora=1.0) == 1
        carimbo = cn.cartorio_do_nascimento_de(daemon).da_instancia("0033")
        assert carimbo.pede_reconexao is True
        assert carimbo.nasceu_sob_nossos_olhos is True


class TestOCarimboSoFalaDosControlesDoProduto:
    def test_sem_handle_aberto_nem_o_sysfs_e_lido(self, monkeypatch) -> None:
        leituras: list[int] = []

        def _contar(*_a: object, **_k: object) -> list[sb.Instancia]:
            leituras.append(1)
            return []

        monkeypatch.setattr(cn, "instancias_dualsense", _contar)
        assert _carimbar(_DaemonFalso(segura={})) == 0
        assert leituras == [], (
            "o carimbo leu o sysfs sem o produto ter controle nenhum aberto"
        )

    def test_o_dualsense_do_vizinho_nao_e_carimbado(
        self, ensaio_no_sysfs, diario_do_ensaio
    ) -> None:
        daemon = _DaemonFalso(
            segura={como_o_backend_escreve("aa:bb:cc:11:22:02"): "/dev/hidraw7"}
        )
        assert _carimbar(daemon) == 1
        cartorio = cn.cartorio_do_nascimento_de(daemon)
        assert [c.instancia for c in cartorio.todos()] == ["0029"]


class TestOEnderecoCasaAsDuasGrafias:
    def test_as_duas_grafias_do_mesmo_endereco_colapsam_numa_so(self) -> None:
        do_sysfs = "AA:bb:CC:11:22:01"
        do_backend = como_o_backend_escreve(do_sysfs)
        assert do_backend == "aabbcc112201"
        assert sb.endereco_normalizado(do_sysfs) == sb.endereco_normalizado(do_backend)

    def test_o_tique_carimba_com_o_backend_na_grafia_dele(
        self, ensaio_no_sysfs, diario_do_ensaio
    ) -> None:
        daemon = _DaemonFalso()
        assert _carimbar(daemon) == 6, (
            "o tique voltou a comparar as duas grafias cruas — em produção isso "
            "é zero carimbo por tique, para sempre"
        )

    def test_a_tela_acha_o_carimbo_pela_grafia_que_o_usuario_conhece(self) -> None:
        cartorio = sb.CartorioDoNascimento()
        cartorio.observar(_instancias_do_ensaio(), agora=100.0)
        cartorio.carimbar(_leituras_do_ensaio(), agora=100.0)

        pela_tela = cartorio.do_uniq(como_o_backend_escreve("aa:bb:cc:11:22:02"))
        assert pela_tela is not None, (
            "`do_uniq` devolveu None para um controle carimbado — a tela lê "
            "isso como \"não carimbei\", e some com a razão de todo card"
        )
        assert pela_tela.instancia == "0029"

    def test_a_grafia_do_sysfs_continua_achando(self) -> None:
        cartorio = sb.CartorioDoNascimento()
        cartorio.observar(_instancias_do_ensaio(), agora=100.0)
        cartorio.carimbar(_leituras_do_ensaio(), agora=100.0)
        achado = cartorio.do_uniq("aa:bb:cc:11:22:02")
        assert achado is not None and achado.instancia == "0029"

    def test_endereco_vazio_nao_acha_o_primeiro_da_fila(self) -> None:
        cartorio = sb.CartorioDoNascimento()
        cartorio.observar(_instancias_do_ensaio(), agora=100.0)
        cartorio.carimbar(_leituras_do_ensaio(), agora=100.0)
        assert cartorio.do_uniq("") is None
        assert cartorio.do_uniq("sem-hexa-nenhum") is None


class TestODiarioENoRecorte:
    def test_a_leitura_do_diario_leva_o_recorte(self, monkeypatch) -> None:
        vistos: list[list[str]] = []

        def _espiar(argv, _orcamento):  # type: ignore[no-untyped-def]
            vistos.append(list(argv))
            return []

        monkeypatch.setattr(sb, "_linhas_do_diario", _espiar)
        sb.nascimentos_do_udev(
            _instancias_do_ensaio()[:1], perguntar=lambda *_a: "1000000", relogio=lambda: 100.0
        )
        assert vistos, "nenhuma leitura de diário aconteceu"
        for argv in vistos:
            assert "-S" in argv, (
                f"o recorte sumiu de {argv!r} — a leitura voltou a varrer o "
                "diário inteiro, e são cinco segundos por conexão nova"
            )
            assert argv[argv.index("-S") + 1].startswith("@"), (
                "o recorte voltou a depender de texto formatado; o `@<epoch>` "
                "é a forma que não passa por locale"
            )

    def test_recorte_zero_le_tudo(self) -> None:
        assert sb._recorte_do_diario(0) == []
        assert sb._recorte_do_diario(-1) == []
        assert sb._recorte_do_diario(3600)[0] == "-S"


class TestOModuloContinuaSemLerALampada:
    PROIBIDAS = ("acesa", "acessa", "apagada", "acendeu", "apagou")

    def test_nenhuma_frase_do_carimbo_afirma_estado_da_lampada(self) -> None:
        cartorio = sb.CartorioDoNascimento()
        cartorio.observar([], agora=100.0)
        cartorio.observar(_instancias_do_ensaio(), agora=101.0)
        cartorio.carimbar(
            _leituras_do_ensaio(),
            agora=101.0,
            nos_segurados={"/dev/hidraw6", "/dev/hidraw8"},
        )
        frases = [c.porque for c in cartorio.todos()]
        frases += [
            leitura.porque
            for leitura in cn._sem_sonda_no_modo_nativo(_instancias_do_ensaio())
        ]
        for frase in frases:
            baixa = frase.lower()
            for proibida in self.PROIBIDAS:
                assert proibida not in baixa, (
                    f"o carimbo passou a AFIRMAR estado de lâmpada: {frase!r}. "
                    "Não existe leitura de lâmpada nesta casa."
                )


def _ctx_s14(porta: int) -> MagicMock:
    store = StateStore()
    store.bump("poll.tick", 3)
    ctx = MagicMock()
    ctx.store = store
    ctx.controller = MagicMock()
    ctx.config = MagicMock(metrics_enabled=True, metrics_port=porta)
    return ctx


def _pedir(porta: int) -> tuple[int, str]:
    url = f"http://127.0.0.1:{porta}/metrics"
    with urllib.request.urlopen(url, timeout=5) as resp:
        return resp.status, resp.read().decode("utf-8")


def _cliente_mudo(porta: int) -> socket.socket:
    mudo = socket.create_connection(("127.0.0.1", porta), timeout=5)
    threading.Timer(8.0, mudo.close).start()
    return mudo


@pytest.mark.asyncio
async def test_o_segundo_pedido_responde_com_o_cliente_mudo_conectado() -> None:
    porta = _porta_livre()
    subsistema = MetricsSubsystem()
    await subsistema.start(_ctx_s14(porta))
    mudo = _cliente_mudo(porta)
    try:
        await asyncio.sleep(0.2)
        status, corpo = await asyncio.wait_for(asyncio.to_thread(_pedir, porta), timeout=4.0)
        assert status == 200
        assert "hefesto_poll_ticks_total" in corpo
    finally:
        mudo.close()
        await subsistema.stop()


@pytest.mark.asyncio
async def test_a_parada_volta_logo_com_o_cliente_mudo_conectado() -> None:
    porta = _porta_livre()
    subsistema = MetricsSubsystem()
    await subsistema.start(_ctx_s14(porta))
    mudo = _cliente_mudo(porta)
    try:
        await asyncio.sleep(0.2)
        inicio = time.monotonic()
        await subsistema.stop()
        assert time.monotonic() - inicio < 3.0
    finally:
        mudo.close()


@pytest.mark.asyncio
async def test_a_conexao_muda_cai_sozinha_no_prazo() -> None:
    porta = _porta_livre()
    subsistema = MetricsSubsystem()
    await subsistema.start(_ctx_s14(porta))
    mudo = _cliente_mudo(porta)
    try:
        mudo.settimeout(metrics.PRAZO_DO_CLIENTE_S + 3.0)
        recebido = await asyncio.to_thread(mudo.recv, 64)
        assert recebido == b""
    finally:
        mudo.close()
        await subsistema.stop()


class _ServidorQueNaoParaLogo:
    def __init__(self) -> None:
        self.solto = threading.Event()
        self.fechado = False

    def shutdown(self) -> None:
        self.solto.wait(timeout=3.0)

    def server_close(self) -> None:
        self.fechado = True


@pytest.mark.asyncio
async def test_a_parada_tem_teto_e_nao_trava_o_laco(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(metrics, "PRAZO_DA_PARADA_S", 0.3)
    falso = _ServidorQueNaoParaLogo()
    subsistema = MetricsSubsystem()
    subsistema._server = falso  # type: ignore[assignment]
    batidas = 0

    async def marcapasso() -> None:
        nonlocal batidas
        while True:
            await asyncio.sleep(0.02)
            batidas += 1

    tarefa = asyncio.create_task(marcapasso())
    inicio = time.monotonic()
    try:
        await subsistema.stop()
    finally:
        decorrido = time.monotonic() - inicio
        tarefa.cancel()
        falso.solto.set()
    assert decorrido < 1.5, "a parada esperou o servidor além do teto"
    assert batidas >= 5, "o laço do serviço ficou preso durante a parada"
    assert falso.fechado
    assert subsistema._server is None


def test_o_servidor_e_de_threads_de_fundo_e_o_handler_tem_prazo() -> None:
    servidor = metrics._ServidorDeMetricas
    assert issubclass(servidor, metrics.socketserver.ThreadingTCPServer)
    assert servidor.daemon_threads is True
    assert servidor.block_on_close is False
    assert servidor.allow_reuse_address is True
    handler = metrics._make_handler(MagicMock())
    assert 0 < handler.timeout <= 2.0


DORME_S = 0.2


TETO_DO_VAO_S = 0.050


JANELA_S = 2.5


PERIODO_S = 0.02


VALIDADE_S = 0.5


_OS_QUATRO = tuple(f"aabbcc00000{n}" for n in range(1, 5))


_ADAPTADOR_S15 = "aa:bb:cc:00:00:fa"


_NO = {"evdev": "/dev/input/event99", "hidraw": "/dev/hidraw9", "ino": 1, "hidraw_ino": 2}


_ESCREVER, _NASCER = escrita_inteira.escrever_inteiro, threading.Thread.start


class _Porta:
    def __init__(self, resposta: Any) -> None:
        self.resposta = resposta
        self.chamadas = 0
        self.fios: list[str] = []
        self._trava = threading.Lock()

    def __call__(self, *_a: Any, **_k: Any) -> Any:
        with self._trava:
            self.chamadas += 1
            self.fios.append(threading.current_thread().name)
        time.sleep(DORME_S)
        return self.resposta


class _NoLed:
    def __init__(self, n: int, porta: _Porta) -> None:
        self.indicator_dir = f"/sys/class/leds/fake{n}"
        self._porta = porta
        self.cor: tuple[int, int, int] | None = None

    def get_rgb(self) -> tuple[int, int, int]:
        lida: tuple[int, int, int] = self._porta((self.indicator_dir, "rgb"))
        return self.cor or lida

    def is_on(self) -> bool:
        return True

    def escrita(self) -> tuple[int, int, int] | None:
        return self.cor


_SO_RADIO = ("bt",) * 4


_MESA_MISTA = ("bt", "usb", "bt", "usb")


class _AMesa(FakeController):
    def __init__(self, barra: _Porta, transportes: tuple[str, ...] = _SO_RADIO) -> None:
        super().__init__(transport="bt")  # type: ignore[arg-type]
        self._transportes = transportes
        self._sysfs = {u: _NoLed(i, barra) for i, u in enumerate(_OS_QUATRO)}
        self._sysfs_written = {u: (10, 20, 30) for u in _OS_QUATRO}

    def describe_controllers(self) -> list[dict[str, Any]]:
        return [
            {"index": i, "uniq": u, "transport": self._transportes[i], "connected": True}
            for i, u in enumerate(_OS_QUATRO)
        ]


class _Coop:
    def __init__(self) -> None:
        self._players = {
            u: SimpleNamespace(
                vpad=SimpleNamespace(
                    mac=u, name=f"Hefesto P{i + 1}", player=i + 1, backend="uhid"
                ),
                player_index=i + 1,
            )
            for i, u in enumerate(_OS_QUATRO)
        }

    def player_count(self) -> int:
        return len(self._players)

    def mesa(self) -> list[dict[str, Any]]:
        return []

    def player_indexes(self) -> dict[str, int]:
        return {u: i + 1 for i, u in enumerate(_OS_QUATRO)}


@pytest.fixture
def portas(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    p = SimpleNamespace(
        sem_driver=_Porta(["0005:054C:0CE6.000F"]),
        no=_Porta(dict(_NO)),
        no_vale=_Porta(True),
        barra=_Porta((10, 20, 30)),
        adaptador=_Porta({}),
        porta=_Porta(False),
    )
    p.adaptador.resposta = {u: _ADAPTADOR_S15 for u in _OS_QUATRO[:3]}
    monkeypatch.setattr(ih, "dualsense_sem_driver", p.sem_driver)
    monkeypatch.setattr(ih, "resolver_no_do_vpad", p.no)
    monkeypatch.setattr(ih, "no_ainda_vale", p.no_vale)

    def _adaptador_por_uniq(uniqs: Any, **_k: Any) -> dict[str, str]:
        return p.adaptador(uniqs) if list(uniqs) else {}

    monkeypatch.setattr(rm, "adaptador_por_uniq", _adaptador_por_uniq)
    monkeypatch.setattr(rm, "atras_de_hub_no_sysfs", p.porta)
    monkeypatch.setattr(rm, "_PORTA_LIDA", {})
    monkeypatch.setattr(rm, "VALIDADE_DA_PORTA_S", 0.3)
    for dono in (id_mod, ei_mod):
        monkeypatch.setattr(dono, "escrever_inteiro", lambda *a: (time.sleep(DORME_S), _ESCREVER(*a)))
    return p


def _o_servico(
    tmp_path: Path, portas: SimpleNamespace, transportes: tuple[str, ...] = _SO_RADIO
) -> IpcServer:
    controle = _AMesa(portas.barra, transportes)
    daemon = Daemon(
        controller=controle,
        config=DaemonConfig(
            poll_hz=120, ipc_enabled=False, udp_enabled=False, autoswitch_enabled=False,
            coop_enabled=True, gamepad_emulation_enabled=True,
        ),
    )
    daemon._coop_manager = _Coop()
    daemon._gamepad_device = SimpleNamespace(
        mac=_OS_QUATRO[0], name="Hefesto P1", player=1, backend="uhid"
    )
    gerente = ProfileManager(controller=controle, store=daemon.store)
    servidor = IpcServer(
        controller=controle, store=daemon.store, profile_manager=gerente,
        socket_path=tmp_path / "e.sock", daemon=daemon,
    )
    daemon._ipc_server = servidor
    return servidor


async def _pedir_s15(
    leitor: asyncio.StreamReader, escritor: asyncio.StreamWriter, n: int
) -> dict[str, Any]:
    pedido = {"jsonrpc": "2.0", "id": n, "method": "daemon.state_full", "params": {}}
    escritor.write(json.dumps(pedido).encode() + b"\n")
    await escritor.drain()
    resposta = json.loads(await leitor.readline())
    resultado: dict[str, Any] = resposta["result"]
    return resultado


async def _um_cliente(caminho: Path, respostas: list[dict[str, Any]]) -> None:
    leitor, escritor = await asyncio.open_unix_connection(str(caminho))
    try:
        fim = time.monotonic() + JANELA_S
        n = 0
        while time.monotonic() < fim:
            n += 1
            respostas.append(await _pedir_s15(leitor, escritor, n))
            await asyncio.sleep(PERIODO_S)
    finally:
        escritor.close()


async def _os_numeros_com_o_disco_lento(servidor: Any) -> None:
    reg, fora = ControllerIdentityRegistry(), ei_mod.ExternalIdentityRegistry()
    reg.sync_connected(_OS_QUATRO)
    fora.slot_for("02fe00000005", reserve=4)
    trocas, lido = [], LidoForaDoLaco(lambda: None, None, PERIODO_S)
    await asyncio.sleep(BATIDA_S * 4)
    jogos_locais._relendo = False
    servidor._afh_lido_em = jogos_locais._relido_em = float("-inf")
    reg.armar_a_pergunta_de_fabrica(int)
    reg.agendar_a_pergunta_de_fabrica(_OS_QUATRO[0])
    servidor._identidade_de_fabrica("novo", {"connected": 1})
    for n in range(int(JANELA_S / PERIODO_S)):
        if n % 25 == 0:
            trocas.append(asyncio.create_task(asyncio.to_thread(
                IpcHandlersMixin._set_number_locked, reg, fora, _OS_QUATRO[0], 1 if n % 50 else 5)))
        reg.numero_da_lampada(_OS_QUATRO[1])
        fora.peek("02fe00000005")
        lido.valor()
        jogos_locais.jogos_de_janela_prontos()
        await asyncio.sleep(PERIODO_S)
    assert all(await asyncio.gather(*trocas)), "o número não trocou"


async def _medir_o_laco(servidor: IpcServer) -> tuple[float, list[dict[str, Any]]]:
    await servidor.start()
    leitor, escritor = await asyncio.open_unix_connection(str(servidor.socket_path))
    await _pedir_s15(leitor, escritor, 0)
    escritor.close()
    await asyncio.sleep(DORME_S * 2)
    respostas: list[dict[str, Any]] = []
    try:
        maior, _ = await _maior_vao(asyncio.gather(
            *(_um_cliente(servidor.socket_path, respostas) for _ in range(2)),
            _os_numeros_com_o_disco_lento(servidor)))
    finally:
        await servidor.stop()
    return maior, respostas


def _nascer_devagar(fio: threading.Thread) -> None:
    if escrita_inteira.no_fio_do_laco() and not fio.name.startswith("asyncio_"):
        time.sleep(DORME_S)
    _NASCER(fio)


async def test_dois_clientes_a_50_por_segundo_nao_param_o_laco_nem_multiplicam_a_leitura(
    tmp_path: Path, portas: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(threading.Thread, "start", _nascer_devagar)
    monkeypatch.setattr(jogos_locais, "_reler_em_fundo", lambda: None)
    for tentativa in range(3):
        for porta in vars(portas).values():
            porta.chamadas, porta.fios = 0, []
        rm._PORTA_LIDA.clear()
        pasta = tmp_path / str(tentativa)
        pasta.mkdir()
        servidor: Any = _o_servico(pasta, portas)
        servidor._ler_afh = servidor._ler_sinal = lambda *_: None
        servidor._medidor_de_ar = SimpleNamespace(amostrar=lambda: {"": None})
        maior_vao, respostas = await _medir_o_laco(servidor)
        if maior_vao < TETO_DO_VAO_S:
            break

    assert maior_vao < TETO_DO_VAO_S, f"o laço parou {maior_vao * 1000:.0f} ms"
    assert len(respostas) >= 8 and min(servidor._afh_lido_em, jogos_locais._relido_em) > 0
    principal = threading.main_thread().name
    for nome in ("sem_driver", "no", "barra", "adaptador"):
        porta: _Porta = getattr(portas, nome)
        assert porta.chamadas, f"a porta {nome} não foi lida"
        assert principal not in porta.fios, f"{nome} leu no fio do laço"
        por_prazo = JANELA_S / VALIDADE_S + 2
        teto = por_prazo * (4 if nome in ("barra", "no") else 2 if nome == "adaptador" else 1)
        assert porta.chamadas <= teto, (
            f"{nome}: {porta.chamadas} leituras para {len(respostas)} perguntas"
        )


async def test_a_partida_le_os_perfis_e_os_gestos_fora_do_laco(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.daemon import subsystems
    from hefesto_dualsense4unix.profiles import manager

    no_laco: list[bool] = []

    def _ler(*_a: Any, **_k: Any) -> None:
        no_laco.append(escrita_inteira.no_fio_do_laco())

    monkeypatch.setattr(manager, "o_freestyle_manda", lambda _s: True)
    monkeypatch.setattr(manager, "ligar_o_freestyle", lambda *_: None)
    monkeypatch.setattr(loader, "o_perfil_de_fora_do_jogo", _ler)
    monkeypatch.setattr(cn, "_o_nome_que_o_boot_restaura", _ler)
    monkeypatch.setattr(hk, "_extensoes_com_gesto", _ler)
    monkeypatch.setattr(hk, "start_hotkey_manager", lambda _d: None)
    await cn.restore_last_profile(SimpleNamespace(store=None))  # type: ignore[arg-type]
    await subsystems._hotkey(None)
    assert no_laco == [False] * 3


@pytest.mark.parametrize("leitor", [
    EvdevReader(device_path=Path("/dev/input/event999")),
    PhysicalReportReader(lambda: None, None, jogo_aberto=lambda: False)],
    ids=["entrada", "movimento"])
async def test_a_parada_do_leitor_nao_espera_o_fio_no_laco(leitor: Any) -> None:
    esperas: dict[bool, float] = {True: 0.0, False: 0.0}

    def _juntar(timeout: float) -> None:
        esperas[escrita_inteira.no_fio_do_laco()] += timeout

    leitor._thread = SimpleNamespace(join=_juntar, is_alive=lambda: True)
    leitor.stop()
    await _aguardar_condicao(lambda: esperas[False] > 0, timeout=5.0)
    assert esperas[True] <= TETO_DO_VAO_S and esperas[False] >= 1.0


@pytest.mark.parametrize("ordem", ["liga", "liga_e_para", "liga_duas_vezes", "gora"])
@pytest.mark.parametrize("qual", ["entrada", "movimento"])
async def test_o_fio_do_leitor_nasce_fora_do_laco(
    qual: str, ordem: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    leitor: Any = (
        EvdevReader(device_path=Path("/dev/input/event999")) if qual == "entrada"
        else PhysicalReportReader(lambda: None, None, jogo_aberto=lambda: False))
    correram: list[str] = []
    leitor._run = lambda: (correram.append(qual), leitor._stop_flag.wait(5.0))
    leitor._jack_status = 1
    solta = threading.Event()
    gorados: list[threading.Thread] = []

    def _nascer_quando_soltarem(fio: threading.Thread) -> None:
        if not escrita_inteira.no_fio_do_laco():
            solta.wait(5.0)
        if ordem == "gora" and not gorados and not fio.name.startswith("asyncio_"):
            gorados.append(fio)
            raise RuntimeError("can't start new thread")
        _nascer_devagar(fio)

    monkeypatch.setattr(threading.Thread, "start", _nascer_quando_soltarem)
    passos = [leitor.start, *{"liga_e_para": [leitor.stop], "liga_duas_vezes": [leitor.start]}.get(ordem, [])]
    vaos, primeiro = [], None
    for passo in passos:
        comeco = time.monotonic()
        passo()
        vaos.append(time.monotonic() - comeco)
        primeiro = primeiro or leitor._thread
    solta.set()
    assert primeiro is not None and max(vaos) < TETO_DO_VAO_S, f"o laço parou {max(vaos) * 1000:.0f} ms"
    if ordem == "liga_e_para":
        assert leitor._thread is None and (qual == "entrada" or leitor._jack_status is None)
        assert await _aguardar_condicao(lambda: primeiro.ident is not None and not primeiro.is_alive())
        assert not correram, "o fio largado antes de nascer correu"
        assert leitor.start()
    if ordem == "gora":
        assert await _aguardar_condicao(lambda: leitor.start() and leitor._thread is not primeiro), (
            "o fio que não nasceu não deu lugar a outro")
        assert gorados == [primeiro]
    assert await _aguardar_condicao(lambda: bool(correram))
    await asyncio.sleep(TETO_DO_VAO_S)
    atual = leitor._thread
    vivos = [f for f in {primeiro, atual} if f.is_alive()]
    leitor.stop()
    assert correram == [qual] and vivos == [atual], (correram, vivos)
    assert (atual is primeiro) == (ordem in ("liga", "liga_duas_vezes"))


def test_o_guarda_entre_testes_enxerga_o_leitor_de_movimento_que_ficou_vivo() -> None:
    from tests.conftest import _leitores_fisicos_vivos

    leitor: Any = PhysicalReportReader(lambda: None, None, jogo_aberto=lambda: False)
    leitor._run = lambda: leitor._stop_flag.wait(5.0)
    leitor.start()
    vivos = list(_leitores_fisicos_vivos().values())
    leitor.stop()
    assert leitor in vivos and leitor not in _leitores_fisicos_vivos().values()


async def test_o_estado_guardado_traz_o_que_a_leitura_achou(
    tmp_path: Path, portas: SimpleNamespace
) -> None:
    servidor = _o_servico(tmp_path, portas)

    _, respostas = await _medir_o_laco(servidor)

    estado = respostas[-1]
    assert estado["controles_sem_driver"] == {"quantidade": 1, "ids": ["0005:054C:0CE6.000F"]}
    assert [c["adaptador"] for c in estado["controllers"]] == [_ADAPTADOR_S15] * 3 + [None]
    assert {c["lightbar_source"] for c in estado["controllers"]} == {"sysfs"}
    assert {c["lightbar_rgb"] and tuple(c["lightbar_rgb"]) for c in estado["controllers"]} == {
        (10, 20, 30)
    }
    assert estado["radio_ar"][_ADAPTADOR_S15]["controles"]
    vpads = estado["rumble_ff"]["per_vpad"]
    assert len(vpads) == 5
    assert {v["evdev"] for v in vpads} == {_NO["evdev"]}


@pytest.mark.parametrize("transportes", [_SO_RADIO, _MESA_MISTA], ids=["radio", "mista"])
async def test_a_primeira_pergunta_ja_traz_o_lido_e_as_seguintes_sao_uma_leitura_por_porta(
    tmp_path: Path, portas: SimpleNamespace, transportes: tuple[str, ...]
) -> None:
    servidor = _o_servico(tmp_path, portas, transportes)
    marca = ih.le_so_do_guardado.set(True)
    try:
        primeiro = await servidor._handle_daemon_state_full({})
        for _ in range(7):
            await servidor._handle_daemon_state_full({})
            await asyncio.sleep(0.05)
        await asyncio.sleep(DORME_S + 0.1)
    finally:
        ih.le_so_do_guardado.reset(marca)

    assert primeiro["controles_sem_driver"]["quantidade"] == 1
    assert [c["adaptador"] for c in primeiro["controllers"]] == [
        _ADAPTADOR_S15 if t == "bt" and u in portas.adaptador.resposta else None
        for u, t in zip(_OS_QUATRO, transportes, strict=True)
    ]
    assert {c["lightbar_source"] for c in primeiro["controllers"]} == {"sysfs"}
    assert primeiro["radio_ar"][_ADAPTADOR_S15]["controles"]
    assert {v["evdev"] for v in primeiro["rumble_ff"]["per_vpad"]} == {_NO["evdev"]}

    assert {
        "sem_driver": portas.sem_driver.chamadas,
        "barra": portas.barra.chamadas,
        "no": portas.no.chamadas,
    } == {"sem_driver": 1, "barra": 4, "no": 4}
    assert portas.adaptador.chamadas <= 4


@pytest.mark.parametrize("teto_s", [0.25, 0.02], ids=["releu", "nao_deu_tempo"])
@pytest.mark.parametrize("guardado", [True, False], ids=["guardado", "na_hora"])
async def test_a_cor_que_o_produto_escreveu_ja_vem_na_pergunta_seguinte(
    tmp_path: Path,
    portas: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    teto_s: float,
    guardado: bool,
) -> None:
    monkeypatch.setattr(ih, "_TETO_DA_LEITURA_FRIA_S", teto_s)
    monkeypatch.setattr(ih, "_LIGHTBAR_READ_TTL_SEC", 60.0)
    servidor = _o_servico(tmp_path, portas)
    controle: Any = servidor.controller
    mudou, antiga, nova = _OS_QUATRO[1], (10, 20, 30), (200, 0, 90)
    marca = ih.le_so_do_guardado.set(guardado)
    try:
        await servidor._handle_daemon_state_full({})
        await asyncio.sleep(DORME_S + 0.1)
        lidas = portas.barra.chamadas
        controle._sysfs[mudou].cor = nova
        depois = await servidor._handle_daemon_state_full({})
        await asyncio.sleep(DORME_S + 0.1)
    finally:
        ih.le_so_do_guardado.reset(marca)

    cores = {
        c["uniq"]: c["lightbar_rgb"] and tuple(c["lightbar_rgb"]) for c in depois["controllers"]
    }
    releu = teto_s > DORME_S or not guardado
    assert cores[mudou] == (nova if releu else None)
    assert {cor for u, cor in cores.items() if u != mudou} == {antiga}
    assert portas.barra.chamadas == lidas + 1


async def test_sem_a_marca_do_guardado_o_handler_le_na_hora(
    tmp_path: Path, portas: SimpleNamespace
) -> None:
    servidor = _o_servico(tmp_path, portas)
    estado = await servidor._handle_daemon_state_full({})

    assert estado["controles_sem_driver"]["quantidade"] == 1
    assert [c["adaptador"] for c in estado["controllers"]] == [_ADAPTADOR_S15] * 3 + [None]


_TETO_DO_INTERVALO_S = 0.1


@pytest.fixture
def _o_laco_sem_a_maquina(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(co.CoopManager, "sync", lambda self: None)
    monkeypatch.setattr(co.CoopManager, "_recolher_os_cedidos", lambda self: None)
    monkeypatch.setattr(co.CoopManager, "_promote_pending", lambda self: None)
    monkeypatch.setattr(lc, "reconciliar_as_mascaras", lambda daemon: None)
    monkeypatch.setattr(gp, "_reconciliar_launch", lambda d: None)
    monkeypatch.setattr(gp, "_avisar_troca_de_modo", lambda d: None)
    monkeypatch.setattr(lc, "INPUT_GRACE_SEC", 0.0)
    monkeypatch.setattr(lc, "RELOGIOS_LENTOS", ())


class _Dono:
    def __init__(self) -> None:
        self.ouvintes: list[Callable[[], None]] = []

    def ouvir(self, ouvinte: Callable[[], None]) -> Callable[[], None]:
        self.ouvintes.append(ouvinte)
        return lambda: self.ouvintes.remove(ouvinte)

    def tocar(self) -> None:
        fio = threading.Thread(target=lambda: [o() for o in list(self.ouvintes)])
        fio.start()
        fio.join()


class _PadS16:
    def forward_analog(self, **_kw: int) -> None: ...
    def forward_buttons(self, _pressed: frozenset[str]) -> None: ...


class _DaemonDeLaco:
    def __init__(self, *, tiques: int, cura_s: float = 0.0) -> None:
        estado = ControllerState(
            battery_pct=80, l2_raw=0, r2_raw=0, connected=True, transport="usb"
        )
        self.curas: list[int] = []
        self._cura_s = cura_s
        self.config = SimpleNamespace(poll_hz=60)
        self.controller: Any = SimpleNamespace(
            is_connected=lambda: True, read_state=lambda: estado,
            heal_evdev_if_stale=self._curar,
        )
        self.store = StateStore()
        self.bus = SimpleNamespace(publish=lambda *_a, **_k: None)
        self._stop_event: asyncio.Event | None = None
        self._input_ready_at = 0.0
        self._coop_adiantado = False
        self._external_tick_task: Any = None
        self._steam_jogo_task: Any = None
        self._game_signal_task: Any = None
        self._last_state: Any = None
        self._gamepad_device: Any = _PadS16()
        self._mouse_device: Any = None
        self._cursor_do_desktop: Any = None
        self._toque_do_computador = False
        self._keyboard_device: Any = None
        self._touchpad_reader: Any = None
        self._hotkey_manager: Any = None
        self._paused = False
        self._native_mode = False
        self._emulation_suppressed = False
        self._emu_calada_motivo: Any = None
        self._executor = PoolQueDizQuem(max_workers=2)
        self._tick_executor: Any = None
        self._coop_manager = co.CoopManager.__new__(co.CoopManager)
        self._coop_manager._players = {}
        self._coop_manager._daemon = self  # type: ignore[assignment]
        self._poll_loop = Daemon._poll_loop.__get__(self)
        self._run_blocking = MethodType(Daemon._run_blocking, self)
        self._run_tick_blocking = MethodType(Daemon._run_tick_blocking, self)
        self._evdev_buttons_once: Callable[[], frozenset[str]] = frozenset
        self._restantes = tiques
        self.numero_do_tique = 0
        self.no_tique: dict[int, Callable[[], None]] = {}
        self.despachos: list[float] = []
        self.voltas: list[float] = []
        self.fio_do_laco = 0

    def _curar(self) -> bool:
        self.curas.append(threading.get_ident())
        time.sleep(self._cura_s)
        return False

    def _is_stopping(self) -> bool:
        self.voltas.append(time.perf_counter())
        self.numero_do_tique += 1
        acao = self.no_tique.get(self.numero_do_tique)
        if acao is not None:
            acao()
        self._restantes -= 1
        return self._restantes < 0

    def _dispatch_gamepad_emulation(self, *_a: Any) -> None:
        self.despachos.append(time.perf_counter())

    def _reassert_rumble(self, _agora: float) -> None: ...
    def _sync_identity_registry(self, **_k: object) -> None: ...
    def _seguir_a_carta(self, **_k: object) -> None: ...
    def aplicar_gamepad_para_multiplos_controles(self, **_k: object) -> None: ...
    def _amostrar_bateria(self, **_k: object) -> None: ...
    def _schedule_external_tick(self, **_k: object) -> None: ...
    def _schedule_steam_jogo_tick(self, **_k: object) -> None: ...
    def _reconciliar_exposicao_do_modo_nativo(self, **_k: object) -> None: ...
    def _drenar_modo_pendente(self, **_k: object) -> None: ...
    def _jogo_no_controle_do_desktop(self) -> None:
        return None

    def seguir_o_foco_no_toque(self) -> bool:
        return False

    def seguir_o_foco_na_supressao(self) -> str:
        return lc.SEGUIU_SEM_OPINIAO

    def _calar_emulacao_de_desktop(self, *_a: Any) -> None: ...
    def _liberar_emulacao_de_desktop(self, *_a: Any) -> None: ...
    def _prime_keyboard_emulation(self, *_a: Any) -> None: ...
    def _dispatch_keyboard_emulation(self, *_a: Any) -> None: ...
    def _dispatch_mouse_emulation(self, *_a: Any) -> None: ...

    def maior_intervalo(self, desde: int = 0) -> float:
        d = self.voltas[desde:]
        return max((b - a for a, b in itertools.pairwise(d)), default=0.0)

    async def rodar(self) -> None:
        self._stop_event = asyncio.Event()
        self.fio_do_laco = threading.get_ident()
        try:
            await self._poll_loop()
        finally:
            self._executor.shutdown(wait=True)
            if self._tick_executor is not None:
                self._tick_executor.shutdown(wait=True)


def _com_dono(monkeypatch: pytest.MonkeyPatch, dono: _Dono | None) -> None:
    monkeypatch.setattr(lc._ode, "dono_armado", lambda: dono)


@pytest.mark.usefixtures("_o_laco_sem_a_maquina")
def test_sem_evento_nao_ha_cura_e_o_evento_cura_fora_do_laco(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dono = _Dono()
    _com_dono(monkeypatch, dono)
    daemon = _DaemonDeLaco(tiques=45, cura_s=0.3)
    curas_antes: list[int] = []
    daemon.no_tique[11] = lambda: curas_antes.extend(daemon.curas)
    daemon.no_tique[12] = dono.tocar
    asyncio.run(daemon.rodar())
    assert curas_antes == [], "a cura rodou sem /dev/input mudar"
    assert len(daemon.curas) == 1, daemon.curas
    assert daemon.curas[0] != daemon.fio_do_laco
    assert daemon.maior_intervalo(desde=10) < _TETO_DO_INTERVALO_S, (
        f"o tique esperou a cura {daemon.maior_intervalo(desde=10) * 1000:.0f} ms"
    )
    assert dono.ouvintes == [], "o laço que parou não soltou o ouvinte"


@pytest.mark.usefixtures("_o_laco_sem_a_maquina")
def test_dois_eventos_durante_a_cura_pedem_so_mais_uma(monkeypatch: pytest.MonkeyPatch) -> None:
    dono = _Dono()
    _com_dono(monkeypatch, dono)
    daemon = _DaemonDeLaco(tiques=45, cura_s=0.2)
    daemon.no_tique[3] = dono.tocar
    daemon.no_tique[5] = dono.tocar
    daemon.no_tique[6] = dono.tocar
    asyncio.run(daemon.rodar())
    assert len(daemon.curas) == 2, daemon.curas


@pytest.mark.usefixtures("_o_laco_sem_a_maquina")
def test_o_trabalho_demorado_sai_com_o_nome_e_a_demora() -> None:
    def demorado() -> None:
        time.sleep(vl.ESPERA_LENTA_S + 0.05)

    def ligeiro() -> None:
        return None

    rotulo = "medida-do-trabalho"
    pool = PoolQueDizQuem(max_workers=1, rotulo=rotulo)
    try:
        pool.submit(ligeiro).result(timeout=5)
        pool.submit(demorado).result(timeout=5)
    finally:
        pool.shutdown(wait=True)
    linhas = [linha for linha in vl._linhas_do_trabalho if linha["pool"] == rotulo]
    assert [linha["trabalho"] for linha in linhas] == [demorado.__qualname__]
    assert linhas[0]["ms"] >= round(vl.ESPERA_LENTA_S * 1000)


@pytest.mark.usefixtures("_o_laco_sem_a_maquina")
def test_o_vigia_escreve_o_trabalho_lento_no_diario() -> None:
    ditas: list[tuple[str, dict[str, Any]]] = []
    vl._linhas_do_pool.clear()
    vl._linhas_do_trabalho.clear()
    vl._linhas_do_trabalho.append({"ms": 350, "trabalho": "ler", "pool": vl.POOL_DE_FUNDO})
    vigia = vl.VigiaDoLaco(avisar=lambda evento, **campos: ditas.append((evento, campos)))
    vigia._dizer_o_pool()
    assert ditas == [("trabalho_lento", {"ms": 350, "trabalho": "ler", "pool": vl.POOL_DE_FUNDO})]
    assert not vl._linhas_do_trabalho


@pytest.mark.usefixtures("_o_laco_sem_a_maquina")
def test_o_trabalho_lento_repetido_vira_uma_linha_com_a_conta() -> None:
    assert lg.EVENTOS_AGREGADOS["trabalho_lento"] == ("trabalho", "pool")
    assert "trabalho_lento" in lg.EVENTOS_COM_MEDIDA


BATIDA_S = 0.010


DEMORA_S = 0.5


TETO_DO_VAO_S_S17 = 0.10


PRAZO_DA_SUBIDA_S = 15.0


PRAZO_DA_FILA_S = 30.0


UNIQ = "aabbcc0000a4"


_FSYNC = os.fsync


async def _maior_vao(corrotina: Awaitable[Any]) -> tuple[float, Any]:
    maior, da_testemunha, fim = 0, 0, threading.Event()

    def _testemunhar() -> None:
        nonlocal da_testemunha
        while not fim.wait(BATIDA_S):
            da_testemunha += 1

    async def _bater() -> None:
        nonlocal maior
        while True:
            antes = da_testemunha
            await asyncio.sleep(BATIDA_S)
            maior = max(maior, da_testemunha - antes - 1)

    threading.Thread(target=_testemunhar, name="asyncio_testemunha", daemon=True).start()
    batida = asyncio.create_task(_bater())
    await asyncio.sleep(BATIDA_S * 3)
    try:
        resultado = await corrotina
        await asyncio.sleep(BATIDA_S * 3)
    finally:
        batida.cancel()
        fim.set()
    return maior * BATIDA_S, resultado


class _XlibFrio:
    backend_name = "xlib"

    def __init__(self) -> None:
        self.fios: list[str] = []
        self._conectou = False

    def __call__(self) -> dict[str, Any]:
        self.fios.append(threading.current_thread().name)
        time.sleep(DEMORA_S)
        self._conectou = True
        return {"wm_class": "unknown"}

    def conexao_provada(self) -> bool:
        return self._conectou


@pytest.fixture
def daemon(monkeypatch: pytest.MonkeyPatch) -> Daemon:
    monkeypatch.setenv("HEFESTO_DUALSENSE4UNIX_NO_WINDOW_DETECT", "1")
    monkeypatch.setattr(sub_autoswitch, "_ensure_display_env", lambda: None)
    return Daemon(
        controller=FakeController(),
        config=DaemonConfig(  # type: ignore[arg-type]
            poll_hz=120, ipc_enabled=False, udp_enabled=False, autoswitch_enabled=True,
        ),
    )


async def test_a_subida_do_autoswitch_nao_espera_o_xlib_conectar(
    daemon: Daemon, monkeypatch: pytest.MonkeyPatch
) -> None:
    leitor = _XlibFrio()
    monkeypatch.setattr(window_detect, "build_window_reader", lambda: leitor)

    vao, _ = await _maior_vao(sub_autoswitch.start_autoswitch(daemon))

    assert vao < TETO_DO_VAO_S_S17, f"o laço parou {vao * 1000:.0f} ms na subida do autoswitch"
    assert leitor.fios, "a prova da conexão não rodou"
    assert threading.main_thread().name not in leitor.fios, "o Xlib conectou no fio do laço"
    assert daemon.store._window_detect_backend == "xlib"
    assert daemon.store._window_detect_healthy is True, "a prova voltou e o healthy não chegou"


class _PactlLento:
    def __init__(self) -> None:
        self.comandos: list[tuple[str, ...]] = []
        self.fios: list[str] = []

    def __call__(self, argv: list[str]) -> str | None:
        self.comandos.append(tuple(argv))
        self.fios.append(threading.current_thread().name)
        time.sleep(DEMORA_S)
        return ""


class _PontesDoRadio:
    def __init__(self, pactl: _PactlLento) -> None:
        self._pactl = pactl

    def parar(self) -> None:
        self._pactl(["pactl", "unload-module", "78"])


class _FilhoLento:
    pid = 77

    def __init__(self, pactl: _PactlLento) -> None:
        self._pactl = pactl
        self.codigo: int | None = None

    def poll(self) -> int | None:
        return self.codigo

    def terminate(self) -> None:
        self._pactl(["kill", str(self.pid)])
        self.codigo = 0

    def wait(self, timeout: float | None = None) -> int:
        return 0


@pytest.fixture
def canal_do_cabo(monkeypatch: pytest.MonkeyPatch) -> _PactlLento:
    pactl = _PactlLento()
    monkeypatch.setattr(entrada, "pactl_mudo", lambda: False)
    source = entrada.SourceVirtualPipeWire(
        nome="hefesto_mic_teste", descricao="Microfone do teste", runner=pactl
    )
    source._processo = _FilhoLento(pactl)
    monkeypatch.setitem(canal_do_microfone._DE_PE, UNIQ, source)
    return pactl


async def test_a_parada_do_microfone_nao_espera_o_pactl(canal_do_cabo: _PactlLento) -> None:
    subsistema = BtMicSubsystem(registro=RegistroDePedidosDeCanal())
    subsistema._canais_do_cabo[UNIQ] = "hefesto_mic_teste"
    subsistema._gerenciador = _PontesDoRadio(canal_do_cabo)

    vao, _ = await _maior_vao(subsistema.stop())

    assert vao < TETO_DO_VAO_S_S17, f"o laço parou {vao * 1000:.0f} ms na parada do microfone"
    assert ("kill", "77") in canal_do_cabo.comandos, canal_do_cabo.comandos
    assert ("pactl", "unload-module", "78") in canal_do_cabo.comandos, canal_do_cabo.comandos
    assert threading.main_thread().name not in canal_do_cabo.fios, "o pactl rodou no laço"
    assert UNIQ not in canal_do_microfone._DE_PE
    assert not subsistema._canais_do_cabo


async def test_a_parada_que_passa_do_prazo_segue_sem_prender_o_laco(
    canal_do_cabo: _PactlLento, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.daemon.subsystems import bt_mic

    monkeypatch.setattr(bt_mic, "PRAZO_DA_PARADA_S", DEMORA_S / 5)
    subsistema = BtMicSubsystem(registro=RegistroDePedidosDeCanal())
    subsistema._canais_do_cabo[UNIQ] = "hefesto_mic_teste"

    comeco = time.monotonic()
    vao, _ = await _maior_vao(subsistema.stop())

    assert time.monotonic() - comeco < DEMORA_S, "a parada esperou além do prazo"
    assert vao < TETO_DO_VAO_S_S17, f"o laço parou {vao * 1000:.0f} ms"
    await asyncio.sleep(DEMORA_S * 1.5)
    assert ("kill", "77") in canal_do_cabo.comandos, "o fio desistiu de parar o filho"


def _a_funcao_que_prende_o_laco() -> None:
    time.sleep(0.45)


def _o_fio_que_espera_ao_lado(soltar: threading.Event) -> None:
    soltar.wait(5)


async def test_a_parada_vai_ao_diario_com_a_hora_e_a_pilha_do_laco(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sem_a_trava: list[object] = []
    monkeypatch.setattr(
        faulthandler, "dump_traceback_later", lambda *a, **_k: sem_a_trava.append(a))
    soltar = threading.Event()
    ao_lado = threading.Thread(target=_o_fio_que_espera_ao_lado, args=(soltar,), daemon=True)
    ao_lado.start()
    avisos: list[tuple[str, dict[str, Any]]] = []
    arquivo = tmp_path / "pilhas"
    with arquivo.open("a", encoding="utf-8") as saida:
        vigia = VigiaDoLaco(
            limite_s=0.2, passo_s=0.02, avisar=lambda evento, **c: avisos.append((evento, c)),
            saida=saida,
        )
        vigia.ligar()
        try:
            await asyncio.sleep(0.1)
            _a_funcao_que_prende_o_laco()
            await asyncio.sleep(0.15)
        finally:
            vigia.desligar()
            soltar.set()
            ao_lado.join(2)
    escrito = arquivo.read_text(encoding="utf-8")

    paradas = [c for evento, c in avisos if evento == "laco_parado"]
    assert len(paradas) == 1, avisos
    parada = paradas[0]
    assert datetime.fromisoformat(parada["hora"]).tzinfo is not None, parada
    assert "_a_funcao_que_prende_o_laco" in parada["onde"], parada
    assert parada["pilha"] and "_a_funcao_que_prende_o_laco" in parada["pilha"][0], parada
    assert f"# o laço parou às {parada['hora']}" in escrito, escrito
    assert "_a_funcao_que_prende_o_laco" in escrito
    assert "in _o_fio_que_espera_ao_lado" in escrito, escrito
    assert not sem_a_trava, "a foto dos fios fora da trava do interpretador derruba o serviço"


async def _pedir_s17(metodo: str, params: dict[str, Any]) -> dict[str, Any]:
    leitor, escritor = await asyncio.open_unix_connection(str(ipc_socket_path()))
    try:
        pedido = {"jsonrpc": "2.0", "id": 1, "method": metodo, "params": params}
        escritor.write(json.dumps(pedido).encode() + b"\n")
        await escritor.drain()
        resposta: dict[str, Any] = json.loads(await leitor.readline())
    finally:
        escritor.close()
    return resposta


async def test_o_laco_real_nao_para_na_subida_nas_trocas_e_na_parada(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    leitor = _XlibFrio()
    monkeypatch.setattr(window_detect, "build_window_reader", lambda *_a, **_k: leitor)
    monkeypatch.setattr(sub_autoswitch, "_ensure_display_env", lambda: None)
    monkeypatch.setattr(
        virtual_pad, "make_virtual_pad",
        lambda flavor, *, identity=None, caminho=None, **_k: _Pad(flavor, identity, caminho))
    for nome in ("Perfil A", "Perfil B"):
        loader.save_profile(Profile(name=nome, match=MatchAny(type="any")))
    quem_grava: list[str] = []

    def _fsync(fd: int) -> None:
        quem_grava.append(threading.current_thread().name)
        _FSYNC(fd)

    monkeypatch.setattr(os, "fsync", _fsync)
    estados = [
        ControllerState(battery_pct=80, l2_raw=0, r2_raw=0, connected=True, transport=t)
        for t in ("usb", "bt", "usb", "bt")
    ]
    daemon = Daemon(
        controller=FakeController(transport="usb", states=estados),
        config=DaemonConfig(poll_hz=120, udp_enabled=False),  # type: ignore[arg-type]
    )
    respostas: list[dict[str, Any]] = []

    async def _subir_trocar_e_parar() -> None:
        servico = asyncio.create_task(daemon.run())
        await asyncio.sleep(1.5)
        prazo = time.monotonic() + PRAZO_DA_SUBIDA_S
        while not ipc_socket_path().exists() and time.monotonic() < prazo:
            await asyncio.sleep(BATIDA_S)
        for vez in range(6):
            respostas.append(await _pedir_s17("profile.switch", {"name": f"Perfil {'AB'[vez % 2]}"}))
            respostas.append(await _pedir_s17("gamepad.emulation.set", {
                "enabled": True, "flavor": ("xbox", "dualsense")[vez % 2], "origin": "manual"}))
            for _ in range(5):
                respostas.append(await _pedir_s17("daemon.state_full", {}))
            respostas.append(await _pedir_s17("controller.list", {}))
        daemon.stop()
        await asyncio.wait_for(servico, 15.0)

    try:
        await _subir_trocar_e_parar()
    finally:
        drenou = await asyncio.to_thread(escrita_inteira.esperar_a_fila, PRAZO_DA_FILA_S)
        await asyncio.wrap_future(FIO_DO_PERFIL.submit(lambda: None))

    assert drenou, "as gravações do serviço seguiram depois do caso"
    assert quem_grava and threading.main_thread().name not in quem_grava, "o laço esperou o disco"
    assert leitor.fios and threading.main_thread().name not in leitor.fios
    assert [r for r in respostas if "error" in r] == []


UNIT = Path(__file__).resolve().parents[2] / "assets" / "hefesto-dualsense4unix.service"


PIOR_LACO_PARADO_MEDIDO_S = 7.9


class _LacoQueLevanta(_Laco):
    def __init__(self, passo: str) -> None:
        super().__init__(("usb", "bt", "usb", "bt"))
        self.passo = passo
        if passo == "mouse":
            self._gamepad_device = None
            self._mouse_device = object()

    def _reassert_rumble(self, _agora: float) -> None:
        if self.passo == "rumble":
            raise TypeError("'<' not supported between instances of 'int' and 'NoneType'")

    def _dispatch_mouse_emulation(self, *_a: Any) -> None:
        if self.passo == "mouse":
            raise TypeError("o mouse levantou")


@pytest.fixture
def laco_sem_a_maquina(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.daemon.subsystems import coop as co
    from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp

    for nome in ("sync", "_recolher_os_cedidos", "_promote_pending"):
        monkeypatch.setattr(co.CoopManager, nome, lambda self: None)
    monkeypatch.setattr(lc, "reconciliar_as_mascaras", lambda daemon: None)
    monkeypatch.setattr(gp, "_reconciliar_launch", lambda d: None)
    monkeypatch.setattr(gp, "_avisar_troca_de_modo", lambda d: None)
    monkeypatch.setattr(lc, "INPUT_GRACE_SEC", 0.0)
    monkeypatch.setattr(lc, "JANELA_DO_MEDIDOR_DO_TIQUE", JANELA)
    monkeypatch.setattr(lc, "RELOGIOS_LENTOS", ())


@pytest.mark.usefixtures("laco_sem_a_maquina")
@pytest.mark.parametrize("passo", ["rumble", "mouse"])
def test_o_passo_que_levanta_diz_a_pilha_e_o_tique_segue(passo: str) -> None:
    daemon = _LacoQueLevanta(passo)
    with capture_logs() as linhas:
        asyncio.run(daemon.rodar())
    falhas = [linha for linha in linhas if linha["event"] == "passo_do_laco_falhou"]
    assert daemon.contadores().get("poll.tick", 0) >= JANELA - 1, daemon.contadores()
    assert len(falhas) == 1 and falhas[0]["exc_info"] is not None, falhas


def _daemon_da_volta(controle: Any) -> tuple[SimpleNamespace, ThreadPoolExecutor]:
    fios = ThreadPoolExecutor(2)
    parar = asyncio.Event()

    async def _bloqueante(funcao: Any, *args: Any) -> Any:
        return await asyncio.get_running_loop().run_in_executor(fios, funcao, *args)

    daemon = SimpleNamespace(
        controller=controle, bus=EventBus(), store=None, _stop_event=parar,
        _is_stopping=parar.is_set, _run_blocking=_bloqueante, _arm_input_grace=lambda: None,
        is_native_mode=lambda: False, _tasks=[], _hidraw_broker_executor=fios,
    )
    return daemon, fios


def test_a_volta_da_reconexao_que_levanta_e_refeita(monkeypatch: pytest.MonkeyPatch) -> None:
    connects: list[float] = []
    controle = SimpleNamespace(
        connect=lambda: connects.append(time.monotonic()), is_connected=lambda: False,
        primary_uniq=None, get_transport=lambda: "usb",
    )
    levantou: list[bool] = []

    async def vigiar_que_levanta(*_a: Any, **_k: Any) -> int:
        if not levantou:
            levantou.append(True)
            raise RuntimeError("a varredura de /proc levantou")
        return 0

    monkeypatch.setattr(cn, "vigiar_escritor_cru", vigiar_que_levanta)
    monkeypatch.setattr(cn, "RECONNECT_PROBE_INTERVAL_SEC", 0.05)

    async def _ensaio() -> asyncio.Task[None]:
        daemon, fios = _daemon_da_volta(controle)
        tarefa = asyncio.create_task(
            cn.reconnect_loop(daemon, input_watch=InputDirWatch(root="/nao-existe"))
        )
        fim = time.monotonic() + 3.0
        while len(connects) < 3 and not tarefa.done() and time.monotonic() < fim:
            await asyncio.sleep(0.01)
        daemon._stop_event.set()
        await asyncio.wait({tarefa}, timeout=2.0)
        fios.shutdown(wait=False)
        return tarefa

    with capture_logs() as linhas:
        tarefa = asyncio.run(_ensaio())
    assert tarefa.done() and not tarefa.cancelled() and tarefa.exception() is None
    assert len(connects) >= 3, f"a volta que levantou não foi refeita: {len(connects)}"
    falhas = [linha for linha in linhas if linha["event"] == "volta_da_reconexao_falhou"]
    assert len(falhas) == 1 and falhas[0]["exc_info"] is not None, falhas


def test_o_terceiro_que_levanta_no_sync_nao_para_os_outros(
    nascimentos: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    comeca = mesa._Leitor.start

    def comeca_menos_o_terceiro(leitor: Any) -> bool:
        if leitor.target_uniq == mesa.P3:
            raise OSError("o evdev do terceiro levantou")
        return bool(comeca(leitor))

    monkeypatch.setattr(mesa._Leitor, "start", comeca_menos_o_terceiro)
    mgr = CoopManager(mesa._daemon())
    with capture_logs() as linhas:
        mgr.sync()
        mgr.sync(force=True)
        mgr.forward_all()
    eventos = [linha["event"] for linha in linhas]
    assert nascimentos == [mesa.P2, mesa.P4], (nascimentos, eventos)
    falhas = [linha for linha in linhas if linha["event"] == "coop_jogador_falhou"]
    assert len(falhas) == 1 and falhas[0]["exc_info"] is not None, eventos


class _DaemonDeMentira:
    def __init__(self) -> None:
        self._stop_event = asyncio.Event()
        self._codigo_de_saida: int | None = None
        self._reconnect_task: Any = None

    def _is_stopping(self) -> bool:
        return self._stop_event.is_set()

    def stop(self) -> None:
        self._stop_event.set()


def test_o_laco_que_morre_volta_e_alem_do_teto_sai_com_falha(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(lc, "RECUO_DO_LACO_S", 0.001)
    monkeypatch.setattr(lc, "TETO_DO_RECUO_DO_LACO_S", 0.004)
    nascidos: list[float] = []

    async def laco_que_morre() -> None:
        nascidos.append(time.monotonic())
        raise TypeError("o laço levantou")

    async def _ensaio() -> tuple[_DaemonDeMentira, list[Any]]:
        daemon = _DaemonDeMentira()
        tarefas = lc._TarefasVigiadas(daemon)
        tarefas.nascer("poll_loop", laco_que_morre, "laco_morreu")
        await asyncio.wait_for(daemon._stop_event.wait(), 3.0)
        return daemon, tarefas

    with capture_logs() as linhas:
        daemon, tarefas = asyncio.run(_ensaio())
    mortes = [linha for linha in linhas if linha["event"] == "laco_morreu"]
    assert len(nascidos) == lc.TETO_DE_MORTES_SEGUIDAS + 1, nascidos
    assert len(mortes) == len(nascidos) and mortes[0]["exc_info"] is not None
    assert not tarefas, f"o laço morto ficou na lista com a pilha: {len(tarefas)}"
    assert daemon._codigo_de_saida == lc.CODIGO_DO_LACO_QUE_NAO_VOLTA != 0
    with pytest.raises(SystemExit) as saida:
        lc._sair_se_o_laco_nao_volta(daemon)
    assert saida.value.code == lc.CODIGO_DO_LACO_QUE_NAO_VOLTA


def test_o_servico_cujo_laco_nao_volta_sai_com_o_codigo_de_falha(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(lc, "RECUO_DO_LACO_S", 0.001)
    monkeypatch.setattr(lc, "TETO_DO_RECUO_DO_LACO_S", 0.004)
    monkeypatch.setattr(session, "load_paused_state", lambda: False)

    async def laco_que_morre(_self: Any) -> None:
        raise TypeError("o laço levantou")

    monkeypatch.setattr(lc.Daemon, "_poll_loop", laco_que_morre)
    config = lc.DaemonConfig(
        poll_hz=200, ipc_enabled=False, udp_enabled=False, autoswitch_enabled=False,
        mouse_emulation_enabled=False, keyboard_emulation_enabled=False,
        ps_button_action="none", mic_button_toggles_system=False,
    )
    daemon = lc.Daemon(controller=FakeController(transport="usb"), config=config)
    with pytest.raises(SystemExit) as saida:
        asyncio.run(asyncio.wait_for(daemon.run(), 10.0))
    assert saida.value.code == lc.CODIGO_DO_LACO_QUE_NAO_VOLTA


def test_a_tarefa_do_servico_que_morre_vai_ao_diario_com_a_pilha() -> None:
    async def _ensaio() -> None:
        tarefas = lc._TarefasVigiadas(_DaemonDeMentira())

        async def morre() -> None:
            raise ValueError("o tato vivo levantou")

        tarefas.append(asyncio.create_task(morre(), name="tato_vivo_loop"))
        await asyncio.sleep(0.01)

    with capture_logs() as linhas:
        asyncio.run(_ensaio())
    mortes = [linha for linha in linhas if linha["event"] == "tarefa_morreu"]
    assert len(mortes) == 1 and mortes[0]["tarefa"] == "tato_vivo_loop"
    assert mortes[0]["exc_info"] is not None


class _Relogio:
    def __init__(self) -> None:
        self.agora = 100.0

    def __call__(self) -> float:
        return self.agora


@pytest.mark.parametrize(
    ("batida_ha_s", "tique_ha_s", "bate"),
    [(0.0, 0.0, True), (20.0, 0.0, False), (0.0, 20.0, False)],
    ids=["laco-vivo", "laco-parado", "poll-loop-morto"],
)
def test_o_watchdog_so_bate_com_o_laco_e_o_tique_andando(
    monkeypatch: pytest.MonkeyPatch, batida_ha_s: float, tique_ha_s: float, bate: bool
) -> None:
    enviados: list[str] = []
    monkeypatch.setattr(sd_notify, "notificar", lambda msg: enviados.append(msg) or True)
    monkeypatch.setattr(sd_notify, "prazo_do_watchdog", lambda: 30.0)
    relogio = _Relogio()
    vigia = vl.VigiaDoLaco(relogio=relogio, avisar=lambda *_a, **_k: None)
    relogio.agora += 40.0
    vigia._batida = relogio.agora - batida_ha_s
    vigia.tique()
    vigia._ultimo_tique = relogio.agora - tique_ha_s
    vigia.alimentar_o_watchdog(relogio.agora)
    assert (enviados == ["WATCHDOG=1"]) is bate, enviados


def test_o_fio_do_watchdog_dorme_ate_a_hora_de_avisar(monkeypatch: pytest.MonkeyPatch) -> None:
    enviados: list[float] = []
    relogio = _Relogio()
    monkeypatch.setattr(sd_notify, "notificar", lambda _msg: enviados.append(relogio.agora) or True)
    monkeypatch.setattr(sd_notify, "prazo_do_watchdog", lambda: 30.0)
    vigia = vl.VigiaDoLaco(relogio=relogio, avisar=lambda *_a, **_k: None)
    acordadas: list[float] = []
    vivo = True

    class _Espera:
        def wait(self, quanto: float) -> bool:
            relogio.agora += quanto
            acordadas.append(relogio.agora)
            if vivo:
                vigia._batida = vigia._ultimo_tique = relogio.agora
            return relogio.agora >= fim

    monkeypatch.setattr(vigia, "_parar", _Espera())
    fim = relogio.agora + 300.0
    vigia._bater_o_watchdog()
    assert len(acordadas) <= 22, f"{len(acordadas)} acordadas em 300 s"
    assert max(b - a for a, b in itertools.pairwise(enviados)) <= 15.1
    vivo, antes = False, len(enviados)
    fim = relogio.agora + 40.0
    vigia._bater_o_watchdog()
    assert len(enviados) - antes <= 1
    vivo, parado = True, relogio.agora
    fim = relogio.agora + 1.0
    vigia._bater_o_watchdog()
    assert enviados[-1] - parado <= 0.1, "o laço voltou e o aviso esperou"


def test_a_memoria_que_os_fios_soltam_nao_abre_uma_arena_por_fio() -> None:
    prova = """
import ctypes, re, threading
from hefesto_dualsense4unix.daemon import main
assert main.juntar_a_memoria_dos_fios()
libc = ctypes.CDLL(None)
libc.malloc.restype, libc.free.argtypes = ctypes.c_void_p, [ctypes.c_void_p]
juntos = threading.Barrier(25)
def fio():
    bloco = libc.malloc(4096)
    juntos.wait(); juntos.wait()
    libc.free(bloco)
fios = [threading.Thread(target=fio) for _ in range(24)]
for f in fios: f.start()
juntos.wait()
arenas = 0
for linha in open("/proc/self/maps"):
    m = re.match(r"([0-9a-f]+)-[0-9a-f]+ rw-p 00000000 00:00 0\\s*$", linha)
    arenas += bool(m) and int(m[1], 16) % (64 << 20) == 0
juntos.wait()
print(arenas)
"""
    saida = subprocess.run([sys.executable, "-c", prova], capture_output=True, text=True, timeout=60)
    assert saida.returncode == 0, saida.stderr
    assert int(saida.stdout) <= daemon_main.ARENAS_DO_SERVICO, saida.stdout


def test_o_servico_junta_a_memoria_antes_de_abrir_fio(monkeypatch: pytest.MonkeyPatch) -> None:
    def _parar() -> bool:
        raise _InstalouError

    monkeypatch.setattr(nome_do_fio, "instalar", lambda: None)
    monkeypatch.setattr(daemon_main, "ligar_a_pilha_da_queda_nativa", lambda: None)
    monkeypatch.setattr(daemon_main, "ajustar_a_vez_do_gil", lambda: None)
    monkeypatch.setattr(daemon_main, "configure_logging", lambda: pytest.fail("o registro veio antes"))
    monkeypatch.setattr(daemon_main, "juntar_a_memoria_dos_fios", _parar)
    with pytest.raises(_InstalouError):
        daemon_main.run_daemon()


def test_a_volta_que_muda_de_cadeia_a_cada_olhada_guarda_um_teto_de_cadeias(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    olhadas = iter(range(10_000))
    monkeypatch.setattr(vl, "quem_prende", lambda _laco, _fio: ("tarefa", "onde"))
    monkeypatch.setattr(vl, "pilha_do_fio", lambda _fio, _linhas=None: [f"passo {next(olhadas)}"])
    relogio = _Relogio()
    vigia = vl.VigiaDoLaco(limite_s=1e9, passo_s=0.02, relogio=relogio, avisar=lambda *_a, **_k: None)
    vigia._laco, vigia._fio_do_laco = asyncio.new_event_loop(), 1
    try:
        for _ in range(5_000):
            relogio.agora += 0.02
            vigia.olhar()
    finally:
        vigia._laco.close()
    assert len(vigia._vistas) == vl.TETO_DE_NOMES
    assert vigia._amostra is not None and vigia._amostra[3] == "passo 0"


@pytest.fixture(autouse=True)
def _o_disco_da_maquina_volta(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(vl, "DISCO_DA_MAQUINA", vl.DISCO_DA_MAQUINA)


def _grupo_de_mentira(pasta: Path, *, memoria: int = 0, disco: int = 0, processador: int = 0,
                      nucleo: int = 0, codigo: int = 0, paginas: int = 0, lidas: int = 0,
                      maquina: int = 0) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    vl.DISCO_DA_MAQUINA = str(pasta / "disco-da-maquina")
    (pasta / "disco-da-maquina").write_text(
        f"some avg10=0.00 total={maquina + 9_000_000}\nfull avg10=0.00 total={maquina}\n", encoding="ascii")
    for arquivo, total in (("memory", memoria), ("io", disco), ("cpu", processador)):
        (pasta / f"{arquivo}.pressure").write_text(
            f"some avg10=0.00 avg60=0.00 avg300=0.00 total={total}\n"
            f"full avg10=0.00 avg60=0.00 avg300=0.00 total={total + 7_000_000}\n", encoding="ascii")
    (pasta / "cpu.stat").write_text(
        f"usage_usec {nucleo + codigo}\nuser_usec {codigo}\nsystem_usec {nucleo}\n", encoding="ascii")
    (pasta / "memory.stat").write_text(
        f"anon 4096\npswpin {paginas}\npswpout 9\npgmajfault {lidas}\n", encoding="ascii")


def _conta_dita(parado_s: float, **campos: int) -> dict[str, Any]:
    return {"parado_s": parado_s, **{campo: 0 for campo, *_ in vl.CONTAS_DO_GRUPO}, **campos}


def test_a_volta_do_laco_diz_se_o_servico_esperou_memoria_disco_ou_processador(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    processo = tmp_path / "cgroup-do-processo"
    processo.write_text("0::/user.slice/servico.service\n", encoding="utf-8")
    monkeypatch.setattr(vl, "GRUPO_DO_PROCESSO", str(processo))
    monkeypatch.setattr(vl, "RAIZ_DOS_GRUPOS", str(tmp_path / "grupos"))
    pasta = vl.pasta_do_grupo()
    assert pasta == tmp_path / "grupos" / "user.slice" / "servico.service"
    _grupo_de_mentira(pasta, memoria=1_000_000, disco=5_000_000, processador=9_000_000,
                      nucleo=2_000_000, codigo=8_000_000, paginas=100, lidas=10, maquina=4_000_000)
    lidos: list[str] = []
    ler = Path.read_text
    with monkeypatch.context() as olho:
        olho.setattr(Path, "read_text", lambda c, *a, **k: lidos.append(c.name) or ler(c, *a, **k))
        vl.conta_do_grupo(pasta)
    assert len(lidos) == len(set(lidos)) == 6, lidos
    assert vl.conta_do_grupo(pasta) == {
        "espera_de_memoria_ms": 1000, "espera_de_disco_ms": 5000, "espera_de_processador_ms": 9000,
        "processador_no_nucleo_ms": 2000, "processador_no_codigo_ms": 8000,
        "paginas_vindas_da_troca": 100, "paginas_lidas_do_disco": 10,
        "espera_de_disco_da_maquina_ms": 4000}

    ditos: list[tuple[str, dict[str, Any]]] = []
    relogio = _Relogio()
    vigia = vl.VigiaDoLaco(relogio=relogio, avisar=lambda evento, **campos: ditos.append(
        (evento, campos)), saida=io.StringIO(), conta=lambda: vl.conta_do_grupo(pasta))

    def _passo() -> None:
        vigia.olhar()
        vigia.renovar_a_conta(relogio.agora)

    _passo()
    _grupo_de_mentira(pasta, memoria=1_400_000, disco=5_000_000, processador=9_000_000,
                      nucleo=2_500_000, codigo=8_000_000, paginas=9_100, lidas=10, maquina=4_000_000)
    relogio.agora += 2.0
    _passo()
    _grupo_de_mentira(pasta, memoria=3_700_000, disco=5_250_000, processador=9_000_999,
                      nucleo=7_600_000, codigo=8_000_000, paginas=40_100, lidas=17, maquina=6_300_000)
    relogio.agora += 1.5
    _passo()
    vigia._batida = relogio.agora
    _passo()
    voltas = [campos for evento, campos in ditos if evento == "laco_voltou"]
    assert voltas == [_conta_dita(
        3.5, espera_de_memoria_ms=2700, espera_de_disco_ms=250, processador_no_nucleo_ms=5600,
        paginas_vindas_da_troca=40_000, paginas_lidas_do_disco=7,
        espera_de_disco_da_maquina_ms=2300)], ditos

    (pasta / "io.pressure").unlink()
    (pasta / "cpu.pressure").write_text("sem medida\n", encoding="ascii")
    relogio.agora += 3.0
    _passo()
    vigia._batida = relogio.agora
    _passo()
    assert ditos[-1] == ("laco_voltou", {
        "parado_s": 3.0, "espera_de_memoria_ms": 0, "processador_no_nucleo_ms": 0,
        "processador_no_codigo_ms": 0, "paginas_vindas_da_troca": 0, "paginas_lidas_do_disco": 0,
        "espera_de_disco_da_maquina_ms": 0}), ditos

    monkeypatch.setattr(vl, "GRUPO_DO_PROCESSO", str(tmp_path / "nao-existe"))
    assert vl.pasta_do_grupo() is None and vl.conta_do_grupo(None) == {}
    sem_medida = vl.VigiaDoLaco(relogio=relogio, saida=io.StringIO(), avisar=lambda evento, **campos:
                                ditos.append((evento, campos)), conta=lambda: vl.conta_do_grupo(None))
    sem_medida.renovar_a_conta(relogio.agora)
    relogio.agora += 3.0
    sem_medida.olhar()
    sem_medida._batida = relogio.agora
    sem_medida.olhar()
    assert ditos[-1] == ("laco_voltou", {"parado_s": 3.0}), ditos


def test_a_conta_da_parada_nao_some_na_corrida_nem_soma_a_parada_de_antes(tmp_path: Path) -> None:
    pasta = tmp_path / "grupo"
    _grupo_de_mentira(pasta, memoria=1_000_000)
    ditos: list[tuple[str, dict[str, Any]]] = []
    relogio = _Relogio()
    vigia = vl.VigiaDoLaco(relogio=relogio, avisar=lambda evento, **campos: ditos.append(
        (evento, campos)), saida=io.StringIO(), conta=lambda: vl.conta_do_grupo(pasta))

    def _voltas_ditas() -> int:
        return sum(1 for evento, _ in ditos if evento == "laco_voltou")

    def _o_laco_bate_depois_de(segundos: float) -> None:
        comeco = vigia._batida
        relogio.agora += segundos
        vigia._voltas.append((comeco, relogio.agora))
        vigia._batida = relogio.agora

    vigia.renovar_a_conta(relogio.agora)
    relogio.agora += 3.0
    vigia.olhar()
    _grupo_de_mentira(pasta, memoria=3_000_000)
    vigia._batida = relogio.agora
    vigia.renovar_a_conta(relogio.agora)
    vigia.olhar()
    assert ditos[-1] == ("laco_voltou", _conta_dita(3.0, espera_de_memoria_ms=2000)), ditos

    _grupo_de_mentira(pasta, memoria=3_300_000)
    relogio.agora += 2.0
    vigia.olhar()
    vigia._batida = relogio.agora
    vigia.olhar()
    assert ditos[-1] == ("laco_voltou", _conta_dita(2.0, espera_de_memoria_ms=300)), ditos

    relogio.agora += 1.0
    vigia._batida = relogio.agora
    vigia.renovar_a_conta(relogio.agora)
    _grupo_de_mentira(pasta, memoria=4_000_000)
    _o_laco_bate_depois_de(3.0)
    vigia.renovar_a_conta(relogio.agora)
    vigia.olhar()
    vigia._dizer_as_voltas()
    assert [evento for evento, _ in ditos[-2:]] == ["laco_lento", "laco_voltou"], ditos
    assert ditos[-1][1] == _conta_dita(3.0, espera_de_memoria_ms=700), ditos

    ditas = _voltas_ditas()
    comeco = vigia._batida
    relogio.agora += 2.0
    vigia.olhar()
    vigia._voltas.append((comeco, relogio.agora))
    vigia._batida = relogio.agora
    vigia._dizer_as_voltas()
    assert _voltas_ditas() == ditas, ditos
    vigia.olhar()
    assert _voltas_ditas() == ditas + 1, ditos

    comeco = vigia._batida
    relogio.agora += 2.0
    vigia.olhar()
    vigia._voltas.append((comeco, relogio.agora))
    vigia._batida = relogio.agora
    vigia.olhar()
    vigia._dizer_as_voltas()
    assert _voltas_ditas() == ditas + 2, ditos


class _SaidaPresa:
    def __init__(self, vazio: int) -> None:
        self.presa = threading.Event()
        self.solta = threading.Event()
        self._vazio = vazio

    def write(self, texto: str) -> int:
        self.presa.set()
        self.solta.wait(5.0)
        return len(texto)

    def flush(self) -> None:
        return None

    def fileno(self) -> int:
        return self._vazio


def test_o_watchdog_bate_com_a_escrita_das_pilhas_presa_no_disco(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    enviados: list[float] = []
    monkeypatch.setattr(sd_notify, "notificar",
                        lambda msg: enviados.append(time.monotonic()) or True)
    monkeypatch.setattr(sd_notify, "prazo_do_watchdog", lambda: 0.4)
    vazio = os.open(os.devnull, os.O_WRONLY)
    saida = _SaidaPresa(vazio)
    vigia = vl.VigiaDoLaco(limite_s=0.05, passo_s=0.01, saida=saida,  # type: ignore[arg-type]
                           avisar=lambda *_a, **_k: None)

    async def _ensaio() -> int:
        vigia.ligar()
        try:
            await asyncio.sleep(0.05)
            vigia.tique()
            time.sleep(0.1)
            assert await asyncio.to_thread(saida.presa.wait, 2.0), "a parada não foi escrita"
            presa_em = time.monotonic()
            fim = presa_em + 2.0
            while time.monotonic() < fim:
                vigia.tique()
                if sum(1 for hora in enviados if hora > presa_em) >= 2:
                    break
                await asyncio.sleep(0.01)
            return sum(1 for hora in enviados if hora > presa_em)
        finally:
            saida.solta.set()
            vigia.desligar()

    try:
        batidas = asyncio.run(_ensaio())
    finally:
        os.close(vazio)
    assert batidas >= 2, f"com a escrita das pilhas presa o watchdog calou: {batidas}"


def test_o_fio_do_watchdog_cala_com_o_laco_preso_de_verdade(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    enviados: list[float] = []
    monkeypatch.setattr(sd_notify, "notificar",
                        lambda msg: enviados.append(time.monotonic()) or True)
    monkeypatch.setattr(sd_notify, "prazo_do_watchdog", lambda: 0.4)
    vigia = vl.VigiaDoLaco(limite_s=5.0, passo_s=0.01, saida=io.StringIO(),
                           avisar=lambda *_a, **_k: None)

    async def _ensaio() -> tuple[int, int]:
        vigia.ligar()
        try:
            fim = time.monotonic() + 0.5
            while time.monotonic() < fim:
                vigia.tique()
                await asyncio.sleep(0.01)
            antes = len(enviados)
            preso_em = time.monotonic()
            time.sleep(1.0)
            calado = sum(1 for hora in enviados if hora > preso_em + 0.25)
            return antes, calado
        finally:
            vigia.desligar()

    antes, calado = asyncio.run(_ensaio())
    assert antes >= 1, "com o laço andando o watchdog não bateu"
    assert calado == 0, f"com o laço preso o fio do watchdog seguiu batendo: {calado}"


@pytest.mark.usefixtures("laco_sem_a_maquina")
def test_cada_tique_avisa_o_vigia_e_grava_a_hora(monkeypatch: pytest.MonkeyPatch) -> None:
    relogio = _Relogio()
    vigia = vl.VigiaDoLaco(relogio=relogio, avisar=lambda *_a, **_k: None)
    relogio.agora += 40.0
    monkeypatch.setattr(vl, "_ativo", vigia)
    daemon = _LacoQueLevanta("nenhum")
    antes_ms = time.time() * 1000
    asyncio.run(daemon.rodar())
    assert vigia._ultimo_tique == relogio.agora, "o tique não avisou o vigia"
    ultimo_ms = daemon.contadores().get("poll.tique.ultimo_ms", 0)
    assert antes_ms - 1 <= ultimo_ms <= time.time() * 1000 + 1, daemon.contadores()


def test_o_prazo_do_watchdog_sobrevive_a_limpeza_do_ambiente(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sd_notify, "_guardadas", {})
    monkeypatch.setenv("NOTIFY_SOCKET", "/nao-existe/notify")
    monkeypatch.setenv("WATCHDOG_USEC", "30000000")
    monkeypatch.setenv("WATCHDOG_PID", str(os.getpid()))
    sd_notify.guardar_o_soquete()
    assert "WATCHDOG_USEC" not in os.environ
    assert sd_notify.prazo_do_watchdog() == 30.0
    monkeypatch.setitem(sd_notify._guardadas, "WATCHDOG_PID", str(os.getpid() + 1))
    assert sd_notify.prazo_do_watchdog() is None


def test_a_unit_tem_watchdog_acima_do_pior_laco_parado() -> None:
    unit = configparser.ConfigParser(strict=False, interpolation=None)
    unit.read(UNIT, encoding="utf-8")
    prazo = float(unit["Service"]["WatchdogSec"])
    assert prazo > PIOR_LACO_PARADO_MEDIDO_S * 2, prazo
    assert unit["Service"]["Restart"] == "on-failure"


def test_a_memoria_do_servico_nao_vai_para_a_troca() -> None:
    unit = configparser.ConfigParser(strict=False, interpolation=None)
    unit.read(UNIT, encoding="utf-8")
    assert unit["Service"]["MemorySwapMax"] == "0"


def test_o_doctor_nao_diz_ok_com_o_tique_velho() -> None:
    agora_ms = round(time.time() * 1000)
    contadores = {"poll.tique.medidos": 900, "poll.tique.estouros": 0}
    vivo = cmd_doctor._linha_do_tique({**contadores, "poll.tique.ultimo_ms": agora_ms})
    parado = cmd_doctor._linha_do_tique({**contadores, "poll.tique.ultimo_ms": agora_ms - 60_000})
    assert vivo is not None and vivo[0] == "[ OK ]", vivo
    assert parado is not None and parado[0] != "[ OK ]" and "60" in parado[1], parado


def _fora_do_assentado(objetos: list[Any]) -> int:

    soltos = {id(objeto) for objeto in gc.get_objects()}
    return sum(id(objeto) in soltos for objeto in objetos)


def test_o_servico_pronto_assenta_a_memoria_e_a_coleta_cheia_nao_a_revisita(
    monkeypatch: pytest.MonkeyPatch,
) -> None:

    from hefesto_dualsense4unix.utils import sd_notify

    monkeypatch.setattr(sd_notify, "pronto", lambda: False)
    gc.unfreeze()
    try:
        lc._dizer_pronto()
        assert gc.get_freeze_count() > 0
        lc._dizer_pronto()
        assert gc.callbacks.count(lc._assentar_depois_da_coleta_cheia) == 1

        nascidos_depois = [[indice] for indice in range(5000)]
        gc.collect(1)
        assert _fora_do_assentado(nascidos_depois) == len(nascidos_depois)
        gc.collect(2)
        assert _fora_do_assentado(nascidos_depois) == 0
    finally:
        lc._soltar_a_memoria()


SIMULADO_S = 10.0


PERIODO_S_S19 = 1.0 / 60


class _RelogioS19:

    def __init__(self) -> None:
        self.agora = 1000.0
        self.inicio = self.agora
        self.esperas: list[float] = []
        self.conexao_em: float | None = None
        self.conectar: Callable[[], None] = lambda: None

    def avancar(self, timeout: float, acordou: Callable[[], bool]) -> bool:
        self.esperas.append(timeout)
        fim = self.agora + timeout
        if self.conexao_em is not None and self.agora < self.conexao_em <= fim:
            self.agora = self.conexao_em
            self.conexao_em = None
            self.conectar()
            if acordou():
                return True
        self.agora = fim
        return False


def _daemon(relogio: _RelogioS19, *, co_op: bool = False) -> _Laco:
    daemon = _Laco(("usb",), primario_de_pe=False, posicoes=(2,))
    if not co_op:
        daemon._coop_manager._players = {}
    daemon.ligado = False  # type: ignore[attr-defined]
    daemon.leituras = []  # type: ignore[attr-defined]
    estado_de_pe = daemon.controller.read_state

    def read_state() -> Any:
        daemon.leituras.append(relogio.agora)  # type: ignore[attr-defined]
        return estado_de_pe()

    daemon.controller.is_connected = lambda: daemon.ligado  # type: ignore[attr-defined]
    daemon.controller.read_state = read_state
    daemon._is_stopping = lambda: relogio.agora - relogio.inicio >= SIMULADO_S  # type: ignore[method-assign]
    return daemon


@pytest.fixture
def relogio(monkeypatch: pytest.MonkeyPatch) -> _RelogioS19:
    r = _RelogioS19()

    async def _esperar_o_tique(_daemon: Any, _parada: Any, timeout: float) -> None:
        r.avancar(timeout, lambda: False)
        await asyncio.sleep(0)
        raise asyncio.TimeoutError

    async def _esperar_o_relogio(daemon: Any, _parada: Any, timeout: float) -> bool:
        def acordou() -> bool:
            sinal = cn.o_sinal_da_mesa(daemon)
            mudou = sinal.is_set()
            sinal.clear()
            return mudou

        r.avancar(timeout, acordou)
        await asyncio.sleep(0)
        return False

    monkeypatch.setattr(lc, "_esperar_o_tique", _esperar_o_tique)
    monkeypatch.setattr(lc, "_esperar_o_relogio", _esperar_o_relogio, raising=False)
    monkeypatch.setattr(co.CoopManager, "sync", lambda self: None)
    monkeypatch.setattr(co.CoopManager, "_recolher_os_cedidos", lambda self: None)
    monkeypatch.setattr(co.CoopManager, "_promote_pending", lambda self: None)
    monkeypatch.setattr(lc, "reconciliar_as_mascaras", lambda daemon: None)
    monkeypatch.setattr(gp, "_avisar_troca_de_modo", lambda d: None)
    monkeypatch.setattr(lc, "INPUT_GRACE_SEC", 0.0)
    return r


def _rodar(daemon: _Laco, relogio: _RelogioS19, monkeypatch: pytest.MonkeyPatch) -> list[float]:
    launches: list[float] = []
    monkeypatch.setattr(gp, "_reconciliar_launch", lambda _d: launches.append(relogio.agora))
    laco = asyncio.new_event_loop()
    laco.time = lambda: relogio.agora  # type: ignore[method-assign]
    try:
        laco.run_until_complete(daemon.rodar())
    finally:
        laco.close()
    return launches


def _voltas(daemon: _Laco) -> int:
    return int(daemon.contadores().get("poll.tique.medidos", 0))


def test_sem_controle_o_laco_dorme_ate_o_proximo_relogio(
    relogio: _RelogioS19, monkeypatch: pytest.MonkeyPatch
) -> None:
    daemon = _daemon(relogio)
    launches = _rodar(daemon, relogio, monkeypatch)
    assert _voltas(daemon) <= 50, f"{_voltas(daemon)} voltas em 10 s sem controle nenhum"
    assert len(launches) == 10, launches
    assert max(relogio.esperas) <= 1.0 + 1e-9, max(relogio.esperas)
    assert min(relogio.esperas) >= PERIODO_S_S19 - 1e-9, "a espera desceu abaixo do period"


def test_a_conexao_no_meio_da_espera_da_a_volta_seguinte_na_hora(
    relogio: _RelogioS19, monkeypatch: pytest.MonkeyPatch
) -> None:
    daemon = _daemon(relogio)
    relogio.conexao_em = relogio.inicio + 3.37

    def conectar() -> None:
        daemon.ligado = True  # type: ignore[attr-defined]
        assert cn.o_laco_ve_a_conexao(daemon) is True

    relogio.conectar = conectar
    _rodar(daemon, relogio, monkeypatch)
    leituras = daemon.leituras  # type: ignore[attr-defined]
    assert leituras, "o controle que conectou nunca foi lido"
    assert leituras[0] - (relogio.inicio + 3.37) < PERIODO_S_S19, leituras[0] - relogio.inicio


@pytest.mark.parametrize("quem", ["acionador", "co-op", "p1-nascendo"])
def test_com_quem_servir_o_laco_segue_a_60_hz(
    relogio: _RelogioS19, monkeypatch: pytest.MonkeyPatch, quem: str
) -> None:
    daemon = _daemon(relogio, co_op=quem == "co-op")
    if quem == "p1-nascendo":
        monkeypatch.setattr(gp, "o_p1_que_nasce", lambda _d: SimpleNamespace(desfecho=None))
    if quem == "acionador":
        ponte = gp.PonteDosAcionadores()
        ponte._abertos = {"aa:bb:cc:00:00:31": object()}  # type: ignore[dict-item]
        setattr(daemon, gp._ATRIBUTO_DA_PONTE, ponte)
        monkeypatch.setattr(gp.PonteDosAcionadores, "andar", lambda self, *_a, **_k: None)
        monkeypatch.setattr(gp, "_retratar_as_maos", lambda *_a: None)
    _rodar(daemon, relogio, monkeypatch)
    assert 595 <= _voltas(daemon) <= 605, _voltas(daemon)
    assert max(relogio.esperas) <= PERIODO_S_S19 + 1e-9


def test_a_espera_de_verdade_acorda_pelo_sinal_da_mesa_e_pela_parada() -> None:

    async def _ensaio() -> tuple[float, bool, bool, bool, float]:
        daemon = _Laco(("usb",), primario_de_pe=True)
        parada = asyncio.Event()
        laco = asyncio.get_running_loop()
        comeco = time.monotonic()
        laco.call_later(0.02, lambda: cn.o_laco_ve_a_conexao(daemon))
        parou = await lc._esperar_o_relogio(daemon, parada, 1.0)
        gasto = time.monotonic() - comeco
        apagou = not cn.o_sinal_da_mesa(daemon).is_set()
        laco.call_later(0.02, parada.set)
        comeco = time.monotonic()
        parou_de_verdade = await lc._esperar_o_relogio(daemon, parada, 1.0)
        daemon._executor.shutdown(wait=True)
        return gasto, parou, apagou, parou_de_verdade, time.monotonic() - comeco

    gasto, parou, apagou, parou_de_verdade, gasto_da_parada = asyncio.run(_ensaio())
    assert gasto < 0.3, f"a espera dormiu {gasto:.2f} s com o sinal aceso"
    assert not parou and apagou, "o sinal da mesa disse parar, ou ficou aceso depois de acordar"
    assert parou_de_verdade and gasto_da_parada < 0.3, "a parada não acordou a espera"


def test_a_volta_da_reconexao_de_verdade_acende_o_sinal_da_mesa() -> None:
    from tests.unit.apoio_daemon_connect_grace import _config, _state


    async def _ensaio() -> bool:
        daemon = lc.Daemon(controller=FakeController(transport="usb", states=[_state()]),
                           config=_config())
        parada = asyncio.Event()
        daemon._stop_event = parada

        async def _bloqueante(fn: Any, *args: Any) -> Any:
            return fn(*args)

        daemon._run_blocking = _bloqueante  # type: ignore[method-assign]
        daemon._is_stopping = parada.is_set  # type: ignore[method-assign]
        sinal = cn.o_sinal_da_mesa(daemon)
        tarefa = asyncio.create_task(
            cn.reconnect_loop(daemon, input_watch=SimpleNamespace(poll=lambda: False)))
        try:
            for _ in range(500):
                if sinal.is_set():
                    break
                await asyncio.sleep(0.01)
        finally:
            parada.set()
            await asyncio.wait_for(tarefa, timeout=5.0)
        return sinal.is_set()

    assert asyncio.run(_ensaio()), "a reconexão conectou e o laço não foi acordado"


def test_todo_connect_do_servico_acorda_o_laco_que_dorme() -> None:
    achados: list[str] = []
    for modulo in (lc, cn):
        fonte = Path(str(modulo.__file__)).read_text(encoding="utf-8")
        for funcao in ast.walk(ast.parse(fonte)):
            if not isinstance(funcao, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            chamadas = [n for n in ast.walk(funcao) if isinstance(n, ast.Call)]
            connect = [
                c.lineno for c in chamadas
                if any(isinstance(a, ast.Attribute) and a.attr == "connect"
                       and isinstance(a.value, ast.Attribute) and a.value.attr == "controller"
                       for a in c.args)
            ]
            if not connect:
                continue
            depois = [c for c in chamadas if c.lineno > min(connect)]
            nomes = {getattr(c.func, "id", getattr(c.func, "attr", "")) for c in depois}
            cru = [c.lineno for c in depois
                   if isinstance(c.func, ast.Attribute) and c.func.attr == "is_connected"]
            if not nomes & {"o_laco_ve_a_conexao", "_o_laco_ve_a_conexao"} or cru:
                achados.append(f"{Path(str(modulo.__file__)).name}:{funcao.name} {cru}")
    assert achados == [], achados


@pytest.mark.parametrize(
    ("vencimentos", "esperado"),
    [({}, 1.0), ({"longe": 1030.0}, 1.0), ({"retido": 999.0}, PERIODO_S_S19), ({"agora": 1000.4}, 0.4)],
    ids=["sem-relogio", "relogio-longe", "relogio-retido", "relogio-perto"],
)
def test_a_espera_sem_controle_fica_entre_o_period_e_um_segundo(
    monkeypatch: pytest.MonkeyPatch, vencimentos: dict[str, float], esperado: float
) -> None:
    monkeypatch.setattr(lc, "_ha_quem_servir_sem_controle", lambda _d: False)
    relogios = SimpleNamespace(_proximo=vencimentos)
    espera = lc._a_espera_sem_controle(object(), relogios, 1000.0, PERIODO_S_S19)  # type: ignore[arg-type]
    assert espera == pytest.approx(esperado), espera


_CONTA: list[tuple[str, str]] | None = None


_FIO_DA_CONTA: int | None = None


_EVENTOS_CONTADOS = frozenset({"open", "os.listdir", "os.scandir"})


def _gancho(evento: str, args: tuple[Any, ...]) -> None:
    conta = _CONTA
    if conta is None or evento not in _EVENTOS_CONTADOS:
        return
    if threading.get_ident() != _FIO_DA_CONTA:
        return
    alvo = args[0] if args else ""
    if isinstance(alvo, bytes):
        alvo = os.fsdecode(alvo)
    conta.append((evento, str(alvo)))


if not getattr(sys, "_hefesto_gancho_do_repouso", False):
    sys.addaudithook(_gancho)
    sys._hefesto_gancho_do_repouso = True  # type: ignore[attr-defined]


@contextlib.contextmanager
def contando() -> Iterator[list[tuple[str, str]]]:
    global _CONTA, _FIO_DA_CONTA
    conta: list[tuple[str, str]] = []
    _FIO_DA_CONTA = threading.get_ident()
    _CONTA = conta
    try:
        yield conta
    finally:
        _CONTA = None
        _FIO_DA_CONTA = None


def _sob(conta: list[tuple[str, str]], raiz: Path | str, *eventos: str) -> list[str]:
    prefixo = str(raiz)
    return [
        caminho
        for evento, caminho in conta
        if caminho.startswith(prefixo) and (not eventos or evento in eventos)
    ]


@pytest.fixture
def raizes(tmp_path: Path) -> Iterator[tuple[Path, Path]]:
    nos = tmp_path / "dev"
    entradas = nos / "input"
    entradas.mkdir(parents=True)
    while ode.armado():
        ode.desarmar()
    assert ode.armar(entradas=str(entradas), nos=str(nos)), "o inotify não armou"
    try:
        yield entradas, nos
    finally:
        while ode.armado():
            ode.desarmar()


class _LibcQueFalha:
    def inotify_init1(self, _flags: int) -> int:
        return -1

    def inotify_add_watch(self, _fd: int, _raiz: bytes, _mascara: int) -> int:
        return -1


class TestODonoDoEvento:
    def test_criar_e_apagar_sobe_os_nomes_e_o_chmod_so_as_permissoes(
        self, raizes: tuple[Path, Path]
    ) -> None:
        entradas, _nos = raizes
        dono = ode.dono_armado()
        assert dono is not None
        nomes_0 = dono.geracao(str(entradas), ode.NOMES)
        perm_0 = dono.geracao(str(entradas), ode.PERMISSOES)
        assert nomes_0 is not None and perm_0 is not None

        no = entradas / "event7"
        no.write_text("")
        nomes_1 = dono.geracao(str(entradas), ode.NOMES)
        assert nomes_1 is not None and nomes_1 > nomes_0

        perm_antes = dono.geracao(str(entradas), ode.PERMISSOES)
        os.chmod(no, 0o600)
        assert dono.geracao(str(entradas), ode.NOMES) == nomes_1, (
            "o chmod subiu a geração de NOMES: quem só depende de nomes "
            "acordaria com o próprio esconder do broker"
        )
        perm_depois = dono.geracao(str(entradas), ode.PERMISSOES)
        assert perm_depois is not None and perm_antes is not None
        assert perm_depois > perm_antes

        no.unlink()
        nomes_2 = dono.geracao(str(entradas), ode.NOMES)
        assert nomes_2 is not None and nomes_2 > nomes_1

    def test_em_dev_so_os_hidraw_contam(self, raizes: tuple[Path, Path]) -> None:
        _entradas, nos = raizes
        dono = ode.dono_armado()
        assert dono is not None
        antes = dono.geracao(str(nos), ode.NOMES)
        (nos / "tty9").write_text("")
        assert dono.geracao(str(nos), ode.NOMES) == antes
        (nos / "hidraw3").write_text("")
        depois = dono.geracao(str(nos), ode.NOMES)
        assert depois is not None and antes is not None and depois > antes

    def test_cem_perguntas_sem_evento_nao_abrem_nem_listam_nada(
        self, raizes: tuple[Path, Path]
    ) -> None:
        entradas, nos = raizes
        dono = ode.dono_armado()
        assert dono is not None
        primeira = dono.ficha((str(entradas), ode.NOMES), (str(nos), ode.NOMES))
        with contando() as conta:
            fichas = {
                dono.ficha((str(entradas), ode.NOMES), (str(nos), ode.NOMES))
                for _ in range(100)
            }
        assert fichas == {primeira}
        assert conta == [], f"a pergunta ao dono fez trabalho de disco: {conta[:5]}"

    def test_o_watch_de_dev_input_pergunta_ao_dono_e_nao_lista(
        self, raizes: tuple[Path, Path]
    ) -> None:
        entradas, _nos = raizes
        watch = InputDirWatch(root=str(entradas))
        assert watch.poll() is True
        with contando() as conta:
            mudou = [watch.poll() for _ in range(100)]
        assert not any(mudou)
        assert _sob(conta, entradas) == [], "o watch armado listou a pasta"

        (entradas / "event3").write_text("")
        assert watch.poll() is True
        assert watch.nasceu is True
        assert watch.poll() is False
        (entradas / "event3").unlink()
        assert watch.poll() is True
        assert watch.nasceu is False, "a pasta só perdeu: não há o que procurar"
        os.chmod(entradas, 0o755)
        assert watch.poll() is False, "permissão não é nome"

    def test_o_overflow_sobe_todas_as_geracoes(self, tmp_path: Path) -> None:
        nos = tmp_path / "dev"
        entradas = nos / "input"
        entradas.mkdir(parents=True)
        eventos: list[bytes] = [
            struct.pack("iIII", -1, ode.IN_Q_OVERFLOW, 0, 0),
        ]

        def ler(_fd: int, _n: int) -> bytes:
            if eventos:
                return eventos.pop()
            raise BlockingIOError

        dono = ode.DonoDoEvento(entradas=str(entradas), nos=str(nos), ler=ler)
        assert dono.armar(), "o inotify não armou"
        try:
            ficha = dono.ficha(
                (str(entradas), ode.NOMES),
                (str(entradas), ode.PERMISSOES),
                (str(nos), ode.NOMES),
                (str(nos), ode.PERMISSOES),
            )
            assert ficha is not None
            assert ficha[1:] == (1, 1, 1, 1), (
                "evento perdido é «tudo mudou», nunca «nada mudou»"
            )
        finally:
            dono.desarmar()

    def test_sem_inotify_nada_se_guarda_e_o_watch_lista_como_antes(
        self, tmp_path: Path
    ) -> None:
        while ode.armado():
            ode.desarmar()
        entradas = tmp_path / "input"
        entradas.mkdir()
        assert ode.armar(entradas=str(entradas), nos=str(tmp_path), libc=_LibcQueFalha()) is False
        assert ode.dono_armado() is None
        watch = InputDirWatch(root=str(entradas))
        watch.poll()
        with contando() as conta:
            for _ in range(100):
                watch.poll()
        assert len(_sob(conta, entradas, "os.listdir")) == 100

    def test_desarmado_o_watch_lista_como_antes(self, tmp_path: Path) -> None:
        while ode.armado():
            ode.desarmar()
        watch = InputDirWatch(root=str(tmp_path))
        watch.poll()
        with contando() as conta:
            for _ in range(100):
                watch.poll()
        assert len(_sob(conta, tmp_path, "os.listdir")) == 100

    def test_desarmar_chama_as_limpezas_e_rearmar_e_outra_epoca(
        self, tmp_path: Path
    ) -> None:
        while ode.armado():
            ode.desarmar()
        entradas = tmp_path / "input"
        entradas.mkdir()
        limpas: list[int] = []

        def limpar() -> None:
            limpas.append(1)

        ode.ao_desarmar(limpar)
        assert ode.armar(entradas=str(entradas), nos=str(tmp_path))
        dono = ode.dono_armado()
        assert dono is not None
        ficha_1 = dono.ficha((str(entradas), ode.NOMES))
        ode.desarmar()
        assert limpas, "desarmar não zerou os caches presos ao dono"
        assert ode.dono_armado() is None
        assert ode.armar(entradas=str(entradas), nos=str(tmp_path))
        try:
            dono_2 = ode.dono_armado()
            assert dono_2 is not None
            assert dono_2.ficha((str(entradas), ode.NOMES)) != ficha_1, (
                "a ficha de um dono re-armado casou com a de antes"
            )
        finally:
            ode.desarmar()

    def test_o_reconnect_loop_de_producao_arma_e_desarma(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        while ode.armado():
            ode.desarmar()
        nos = tmp_path / "dev"
        (nos / "input").mkdir(parents=True)
        monkeypatch.setattr(ode, "RAIZ_DAS_ENTRADAS", str(nos / "input"))
        monkeypatch.setattr(ode, "RAIZ_DOS_NOS", str(nos))
        daemon = _DaemonDeEnsaio(_ControleQueContaOArme())
        asyncio.run(_rodar_uma_volta(daemon))
        assert daemon.controller.armado_no_connect == [True]
        assert ode.dono_armado() is None, "o reconnect_loop saiu e o dono ficou armado"

        daemon = _DaemonDeEnsaio(_ControleQueContaOArme())
        asyncio.run(_rodar_uma_volta(daemon, watch=InputDirWatch(root=str(nos / "input"))))
        assert daemon.controller.armado_no_connect == [False], (
            "o watch injetado é teste: ele não arma o dono do processo"
        )


class _ControleQueContaOArme:
    def __init__(self) -> None:
        self.armado_no_connect: list[bool] = []
        self.parar: Any = None

    def connect(self) -> None:
        self.armado_no_connect.append(ode.armado())
        if self.parar is not None:
            self.parar()

    def is_connected(self) -> bool:
        return True

    def get_transport(self) -> str:
        return "usb"


class _DaemonDeEnsaio:
    def __init__(self, controller: Any) -> None:

        self.controller = controller
        self.bus = EventBus()
        self.config = SimpleNamespace(
            gamepad_emulation_enabled=False,
        )
        self._stop_event: asyncio.Event | None = None
        if hasattr(controller, "parar"):
            controller.parar = self.stop

    def _is_stopping(self) -> bool:
        return self._stop_event is not None and self._stop_event.is_set()

    async def _run_blocking(self, fn: Any, *args: Any) -> Any:
        return fn(*args)

    def _arm_input_grace(self) -> None:
        pass

    def is_native_mode(self) -> bool:
        return False

    def stop(self) -> None:
        if self._stop_event is not None:
            self._stop_event.set()


async def _rodar_uma_volta(daemon: _DaemonDeEnsaio, *, watch: Any = None) -> None:

    daemon._stop_event = asyncio.Event()
    await asyncio.wait_for(reconnect_loop(daemon, input_watch=watch), timeout=5.0)  # type: ignore[arg-type]


_UNIQS = ("aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02", "aa:bb:cc:00:00:03", "aa:bb:cc:00:00:04")


_ADAPTADOR_A = "02:fe:00:00:00:0a"


_ADAPTADOR_B = "02:fe:00:00:00:0b"


def _uevent(uniq: str, phys: str) -> str:
    return (
        "DRIVER=playstation\n"
        "HID_ID=0005:0000054C:00000CE6\n"
        "HID_NAME=DualSense Wireless Controller\n"
        f"HID_PHYS={phys}\n"
        f"HID_UNIQ={uniq}\n"
    )


def _mesa_do_hidraw(sysfs: Path, dev: Path) -> None:
    nos: list[tuple[str, str]] = []
    for i, uniq in enumerate(_UNIQS):
        nos.append((uniq, _ADAPTADOR_A if i < 2 else _ADAPTADOR_B))
    for uniq in _UNIQS:
        nos.append((uniq, "hefesto-vpad"))
    for i in range(4):
        nos.append((f"aa:bb:cc:00:01:0{i}", f"usb-0000:0c:00.3-{i}/input3"))
    for n, (uniq, phys) in enumerate(nos):
        pasta = sysfs / f"hidraw{n}" / "device"
        pasta.mkdir(parents=True, exist_ok=True)
        (pasta / "uevent").write_text(_uevent(uniq, phys))
        (dev / f"hidraw{n}").write_text("")


class TestOAdaptadorPelaGeracaoDoHidraw:
    def test_sessenta_perguntas_leem_os_doze_uevent_uma_vez(self, tmp_path: Path) -> None:

        sysfs = tmp_path / "sys"
        dev = tmp_path / "dev"
        (dev / "input").mkdir(parents=True)
        _mesa_do_hidraw(sysfs, dev)
        dono = ode.DonoDoEvento(entradas=str(dev / "input"), nos=str(dev))
        assert dono.armar()
        try:
            rm._esquecer_o_mapa()
            with contando() as conta:
                respostas = [
                    rm.adaptador_por_uniq(_UNIQS, raiz=str(sysfs), dono=dono)
                    for _ in range(60)
                ]
            lidos = _sob(conta, sysfs, "open")
            assert len(lidos) == 12, f"{len(lidos)} uevent lidos em 60 perguntas"
            assert respostas[-1] == {
                _UNIQS[0]: _ADAPTADOR_A,
                _UNIQS[1]: _ADAPTADOR_A,
                _UNIQS[2]: _ADAPTADOR_B,
                _UNIQS[3]: _ADAPTADOR_B,
            }

            (dev / "hidraw0").unlink()
            (sysfs / "hidraw0" / "device" / "uevent").unlink()
            (sysfs / "hidraw0" / "device").rmdir()
            (sysfs / "hidraw0").rmdir()
            novo = sysfs / "hidraw12" / "device"
            novo.mkdir(parents=True)
            (novo / "uevent").write_text(_uevent(_UNIQS[0], _ADAPTADOR_B))
            (dev / "hidraw12").write_text("")
            assert rm.adaptador_por_uniq(_UNIQS, raiz=str(sysfs), dono=dono)[_UNIQS[0]] == (
                _ADAPTADOR_B
            )
        finally:
            dono.desarmar()
            rm._esquecer_o_mapa()

    def test_com_ler_injetado_e_sem_dono_le_como_hoje(self, tmp_path: Path) -> None:

        while ode.armado():
            ode.desarmar()
        sysfs = tmp_path / "sys"
        dev = tmp_path / "dev"
        dev.mkdir()
        _mesa_do_hidraw(sysfs, dev)
        lidos: list[str] = []

        def ler(caminho: str) -> str:
            lidos.append(caminho)
            return Path(caminho).read_text()

        for _ in range(60):
            rm.adaptador_por_uniq(_UNIQS, raiz=str(sysfs), ler=ler)
        assert len(lidos) == 720

    def test_a_raiz_de_mentira_da_suite_nao_herda_o_mapa(
        self, raizes: tuple[Path, Path], tmp_path: Path
    ) -> None:

        sysfs = tmp_path / "sys"
        _entradas, dev = raizes
        _mesa_do_hidraw(sysfs, dev)
        with contando() as conta:
            for _ in range(5):
                rm.adaptador_por_uniq(_UNIQS, raiz=str(sysfs))
        assert len(_sob(conta, sysfs, "open")) == 60

    def test_o_listar_que_levanta_so_roda_quando_o_mapa_perde(self, tmp_path: Path) -> None:

        sysfs = tmp_path / "sys"
        dev = tmp_path / "dev"
        (dev / "input").mkdir(parents=True)
        _mesa_do_hidraw(sysfs, dev)
        chamadas: list[str] = []

        def listar(raiz: str) -> list[str]:
            chamadas.append(raiz)
            return os.listdir(raiz)

        dono = ode.DonoDoEvento(entradas=str(dev / "input"), nos=str(dev))
        assert dono.armar()
        try:
            rm._esquecer_o_mapa()
            for _ in range(10):
                rm.adaptador_por_uniq(_UNIQS[:1], raiz=str(sysfs), listar=listar, dono=dono)
            assert len(chamadas) == 1
        finally:
            dono.desarmar()
            rm._esquecer_o_mapa()


_TECLAS_DE_GAMEPAD = "7fdb000000000000 0 0 0 0"


_EXTERNO = (0x2DC8, 0x6012)


class _MesaDeEntrada:
    def __init__(self, raiz: Path, entradas: Path) -> None:
        from tests.unit.sysfs_de_entrada_de_mentira import publicar_no

        self._publicar = publicar_no
        self.sys = raiz / "sys-class-input"
        self.sys.mkdir()
        self.dev = entradas
        self.aberturas: list[str] = []
        self.listagens = 0
        self.falhar_uma_vez: set[str] = set()
        self.externos: dict[str, str] = {}
        numero = 9301
        for i, bus in enumerate((0x03, 0x03, 0x05, 0x05)):
            self.dualsense(f"event{numero}", f"aa:bb:cc:00:00:0{i + 1}", bus)
            numero += 1

    def dualsense(self, evento: str, uniq: str, bus: int) -> str:
        caminho = str(self.dev / evento)
        self._publicar(
            self.sys,
            caminho,
            nome="DualSense Wireless Controller",
            uniq=uniq,
            bus=bus,
            teclas=_TECLAS_DE_GAMEPAD,
        )
        Path(caminho).write_text("")
        os.chmod(caminho, 0o000)
        return caminho

    def externo(self, evento: str, uniq: str, *, modo: int = 0o644) -> str:
        caminho = str(self.dev / evento)
        self._publicar(
            self.sys,
            caminho,
            nome="8BitDo Pro 2",
            uniq=uniq,
            vendor=_EXTERNO[0],
            product=_EXTERNO[1],
            bus=0x03,
            teclas=_TECLAS_DE_GAMEPAD,
        )
        Path(caminho).write_text("")
        os.chmod(caminho, modo)
        self.externos[caminho] = uniq
        return caminho

    def listar(self, *_a: Any) -> list[str]:
        self.listagens += 1
        return [
            str(c)
            for c in sorted(self.dev.glob("event*"))
            if os.access(c, os.R_OK | os.W_OK)
        ]

    def abrir(self, caminho: Any, **_kw: Any) -> Any:
        from evdev import ecodes

        caminho = str(caminho)
        self.aberturas.append(caminho)
        if caminho in self.falhar_uma_vez:
            self.falhar_uma_vez.discard(caminho)
            raise OSError(5, "Input/output error", caminho)
        uniq = self.externos[caminho]
        caps = {ecodes.EV_KEY: [ecodes.BTN_SOUTH, ecodes.BTN_EAST], ecodes.EV_ABS: []}
        return SimpleNamespace(
            info=SimpleNamespace(vendor=_EXTERNO[0], product=_EXTERNO[1], bustype=0x03),
            name="8BitDo Pro 2",
            uniq=uniq,
            path=caminho,
            capabilities=lambda **_kw: caps,
            close=lambda: None,
        )


@pytest.fixture
def mesa_de_entrada(
    raizes: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> _MesaDeEntrada:
    pytest.importorskip("evdev")
    if os.geteuid() == 0:  # pragma: no cover
        pytest.skip("como root todo nó abre")

    entradas, _nos = raizes
    mesa = _MesaDeEntrada(tmp_path, entradas)
    monkeypatch.setattr(er, "SYS_CLASS_INPUT", str(mesa.sys))
    monkeypatch.setattr(er, "DEV_INPUT_DIR", str(entradas))
    socket_do_broker = tmp_path / "broker.sock"
    socket_do_broker.write_text("")
    monkeypatch.setenv("HEFESTO_BROKER_SOCKET", str(socket_do_broker))
    monkeypatch.setattr("evdev.list_devices", mesa.listar)
    monkeypatch.setattr(er, "abrir_input_device", mesa.abrir)
    er._esquecer_o_inventario()
    return mesa


class TestADescobertaPelaGeracao:
    def test_trinta_chamadas_pelas_tres_portas_uma_volta_por_chave(
        self, mesa_de_entrada: _MesaDeEntrada
    ) -> None:

        mesa_de_entrada.externo("event9401", "aa:bb:cc:00:02:01")
        with contando() as conta:
            for _ in range(10):
                externos = er.discover_external_gamepads()
                dualsense = er.discover_dualsense_evdevs()
                primeiro = er.find_dualsense_evdev()
        assert mesa_de_entrada.listagens == 2, (
            f"{mesa_de_entrada.listagens} descobertas em 30 chamadas sem evento"
        )
        assert len(mesa_de_entrada.aberturas) == 2
        leituras_de_id = [c for c in _sob(conta, mesa_de_entrada.sys, "open") if "/id/" in c]
        assert leituras_de_id, "a primeira volta tem de ler o sysfs"
        assert [e["uniq"] for e in externos] == ["aa:bb:cc:00:02:01"]
        assert len(dualsense) == 4
        assert primeiro is not None

    def test_um_no_que_nasce_descobre_de_novo_e_acha(
        self, mesa_de_entrada: _MesaDeEntrada
    ) -> None:

        assert len(er.discover_dualsense_evdevs()) == 4
        mesa_de_entrada.dualsense("event9305", "aa:bb:cc:00:00:05", 0x05)
        assert len(er.discover_dualsense_evdevs()) == 5

    def test_um_no_que_ganha_permissao_sem_nascer_e_achado(
        self, mesa_de_entrada: _MesaDeEntrada
    ) -> None:

        caminho = mesa_de_entrada.externo("event9402", "aa:bb:cc:00:02:02", modo=0o000)
        assert er.discover_external_gamepads() == []
        os.chmod(caminho, 0o644)
        assert [e["uniq"] for e in er.discover_external_gamepads()] == ["aa:bb:cc:00:02:02"]

    def test_o_externo_que_falhou_ao_abrir_volta_na_chamada_seguinte(
        self, mesa_de_entrada: _MesaDeEntrada
    ) -> None:

        caminho = mesa_de_entrada.externo("event9403", "aa:bb:cc:00:02:03")
        mesa_de_entrada.falhar_uma_vez.add(caminho)
        assert er.discover_external_gamepads() == []
        assert [e["uniq"] for e in er.discover_external_gamepads()] == ["aa:bb:cc:00:02:03"], (
            "o externo que falhou uma vez sumiu até o próximo evento"
        )

    def test_quem_muda_o_inventario_nao_muda_o_seguinte(
        self, mesa_de_entrada: _MesaDeEntrada
    ) -> None:

        mesa_de_entrada.externo("event9404", "aa:bb:cc:00:02:04")
        primeira = er.discover_external_gamepads()
        primeira[0]["holders"] = ["steam"]
        primeira.clear()
        segunda = er.discover_external_gamepads()
        assert len(segunda) == 1 and "holders" not in segunda[0]

        er.discover_gamepads(com_sysfs=False)
        gps = er.discover_gamepads(com_sysfs=False)
        gps[0].eixos[0] = er.EixoAbsoluto(minimo=1, maximo=2)
        gps.clear()
        de_novo = er.discover_gamepads(com_sysfs=False)
        assert len(de_novo) == 5
        assert all(0 not in gp.eixos for gp in de_novo)

    def test_o_broker_que_volta_poe_o_fisico_fechado_na_volta(
        self, mesa_de_entrada: _MesaDeEntrada, tmp_path: Path
    ) -> None:

        socket_do_broker = tmp_path / "broker.sock"
        socket_do_broker.unlink()
        assert er.discover_dualsense_evdevs() == {}, "sem broker, o nó fechado não tem porta"
        socket_do_broker.write_text("")
        assert len(er.discover_dualsense_evdevs()) == 4, (
            "o broker voltou e o inventário guardado sem ele seguiu respondendo"
        )

    def test_desarmado_cada_chamada_descobre_como_hoje(
        self, mesa_de_entrada: _MesaDeEntrada
    ) -> None:

        while ode.armado():
            ode.desarmar()
        for _ in range(10):
            er.discover_dualsense_evdevs()
        assert mesa_de_entrada.listagens == 10


def _envelhecer(caminho: Path, segundos: float = 100.0) -> None:

    quando = time.time() - segundos
    os.utime(caminho, (quando, quando))


class TestALeituraPelaAssinatura:
    def _leitor(self, relogio_s20: list[float]) -> Any:
        from hefesto_dualsense4unix.utils.leitura_pela_assinatura import (
            LeituraPelaAssinatura,
        )

        lidos: list[str] = []

        def decodificar(caminho: Path) -> str:
            lidos.append(str(caminho))
            return caminho.read_text()

        leitor = LeituraPelaAssinatura(decodificar, relogio=lambda: relogio_s20[0])
        leitor.lidos = lidos  # type: ignore[attr-defined]
        return leitor

    def test_a_gravacao_no_mesmo_segundo_e_vista(self, tmp_path: Path) -> None:
        base = 1_900_000_000
        relogio_s20 = [float(base + 100)]
        arquivo = tmp_path / "perfil.json"
        leitor = self._leitor(relogio_s20)
        arquivo.write_text("AAAA")
        os.utime(arquivo, ns=(base * 10**9 + 100_000_000, base * 10**9 + 100_000_000))
        assert leitor.ler(arquivo) == "AAAA"
        assert leitor.ler(arquivo) == "AAAA"
        assert len(leitor.lidos) == 1
        with arquivo.open("r+") as fh:
            fh.write("BBBB")
        os.utime(arquivo, ns=(base * 10**9 + 500_000_000, base * 10**9 + 500_000_000))
        assert leitor.ler(arquivo) == "BBBB", "a gravação no mesmo segundo não foi vista"

    def test_o_arquivo_recem_gravado_se_rele_ate_envelhecer(self, tmp_path: Path) -> None:
        base = 1_900_000_000
        mtime = base * 10**9
        relogio_s20 = [float(base) + 0.5]
        arquivo = tmp_path / "last_run"
        leitor = self._leitor(relogio_s20)
        arquivo.write_text("appid=1\n")
        os.utime(arquivo, ns=(mtime, mtime))
        assert leitor.ler(arquivo) == "appid=1\n"
        with arquivo.open("r+") as fh:
            fh.write("appid=2\n")
        os.utime(arquivo, ns=(mtime, mtime))
        assert leitor.ler(arquivo) == "appid=2\n", "a segunda gravação do mesmo tamanho sumiu"
        relogio_s20[0] = float(base) + 10.0
        leitor.ler(arquivo)
        antes = len(leitor.lidos)
        for _ in range(10):
            assert leitor.ler(arquivo) == "appid=2\n"
        assert len(leitor.lidos) == antes

    def test_a_gravacao_durante_a_leitura_nao_se_guarda(self, tmp_path: Path) -> None:
        from hefesto_dualsense4unix.utils.leitura_pela_assinatura import (
            LeituraPelaAssinatura,
        )

        arquivo = tmp_path / "last_run"
        arquivo.write_text("appid=1\n")
        _envelhecer(arquivo)
        trocar = [True]

        def decodificar(caminho: Path) -> str:
            texto = caminho.read_text()
            if trocar[0]:
                trocar[0] = False
                novo = tmp_path / "last_run.novo"
                novo.write_text("appid=2\n")
                _envelhecer(novo)
                os.replace(novo, caminho)
            return texto

        leitor = LeituraPelaAssinatura(decodificar)
        assert leitor.ler(arquivo) == "appid=1\n"
        assert leitor.ler(arquivo) == "appid=2\n", "a leitura de antes grudou na assinatura nova"

    def test_o_ausente_guarda_ausente_ate_o_stat_achar(self, tmp_path: Path) -> None:
        from hefesto_dualsense4unix.utils.leitura_pela_assinatura import (
            LeituraPelaAssinatura,
        )

        arquivo = tmp_path / "nao-ha.json"
        leituras: list[int] = []

        def decodificar(caminho: Path) -> str:
            leituras.append(1)
            try:
                return caminho.read_text()
            except FileNotFoundError:
                return ""

        leitor = LeituraPelaAssinatura(decodificar)
        for _ in range(10):
            assert leitor.ler(arquivo) == ""
        assert len(leituras) == 1
        arquivo.write_text("x")
        assert leitor.ler(arquivo) == "x"


@pytest.fixture
def perfis(
    raizes: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Path:
    from hefesto_dualsense4unix.profiles import loader
    from hefesto_dualsense4unix.profiles.schema import MatchCriteria, Profile

    pasta = tmp_path / "profiles"
    pasta.mkdir()
    monkeypatch.setattr(loader, "profiles_dir", lambda ensure=False: pasta)
    monkeypatch.setenv(loader.SEED_SKIP_ENV_VAR, "1")
    loader._PERFIS_PELA_ASSINATURA.esquecer()
    for i in range(12):
        loader.save_profile(
            Profile(name=f"perfil{i:02d}", match=MatchCriteria(window_class=[f"jogo{i:02d}"]))
        )
    for arquivo in pasta.glob("*.json"):
        _envelhecer(arquivo)
    return pasta


def _classes(perfil: Any) -> list[str]:
    from hefesto_dualsense4unix.profiles.schema import MatchCriteria

    assert isinstance(perfil.match, MatchCriteria)
    return perfil.match.window_class


def _jsons(conta: list[tuple[str, str]], pasta: Path) -> list[str]:
    return [c for c in _sob(conta, pasta, "open") if c.endswith(".json")]


def _aberturas_por_trava(pasta: Path) -> int:
    from filelock import FileLock

    trava = pasta / "regua.lock"
    trava.touch()
    with contando() as conta, FileLock(str(trava)):
        pass
    trava.unlink(missing_ok=True)
    return len(_sob(conta, trava, "open"))


class TestOsArquivosDaCasa:
    def test_dez_cargas_sem_mudanca_leem_os_perfis_uma_vez(self, perfis: Path) -> None:

        with contando() as conta:
            cargas = [load_all_profiles() for _ in range(10)]
        assert len(_jsons(conta, perfis)) == 12, "os perfis foram relidos sem mudar"
        travas = [c for c in _sob(conta, perfis, "open") if c.endswith(".lock")]
        por_trava = _aberturas_por_trava(perfis.parent)
        assert por_trava >= 1, "a régua não viu o FileLock abrir o .lock"
        assert len(travas) == 12 * por_trava, "o FileLock abriu sem haver leitura"
        assert len(_sob(conta, perfis, "os.scandir", "os.listdir")) == 10
        assert all([p.name for p in c] == [p.name for p in cargas[0]] for c in cargas)

    def test_so_os_perfis_gravados_sao_relidos(self, perfis: Path) -> None:
        from hefesto_dualsense4unix.profiles.loader import load_all_profiles, save_profile

        antes = {p.name: p for p in load_all_profiles()}
        mudado = antes["perfil03"].model_copy(update={"priority": 7})
        save_profile(mudado)
        no_lugar = perfis / "perfil07.json"
        texto = no_lugar.read_text().replace('"jogo07"', '"jogo77"')
        no_lugar.write_text(texto)
        with contando() as conta:
            depois = {p.name: p for p in load_all_profiles()}
        relidos = sorted(Path(c).name for c in _jsons(conta, perfis))
        assert relidos == ["perfil03.json", "perfil07.json"]
        assert depois["perfil03"].priority == 7
        assert _classes(depois["perfil07"]) == ["jogo77"]

    def test_quem_muda_o_perfil_devolvido_nao_muda_a_carga_seguinte(self, perfis: Path) -> None:

        primeira = load_all_profiles()
        _classes(primeira[0]).append("intrusa")
        segunda = load_all_profiles()
        _classes(segunda[0]).append("outra")
        assert _classes(load_all_profiles()[0]) == ["jogo00"]

    def test_desarmado_cada_carga_le_tudo_como_hoje(self, perfis: Path) -> None:

        while ode.armado():
            ode.desarmar()
        with contando() as conta:
            for _ in range(3):
                load_all_profiles()
        assert len(_jsons(conta, perfis)) == 36

    def test_a_lista_de_exclusao_ausente_nao_abre_depois_da_primeira(
        self, raizes: tuple[Path, Path], tmp_path: Path
    ) -> None:
        from hefesto_dualsense4unix.integrations import lista_de_exclusao as lde

        lde._LISTA_PELA_ASSINATURA.esquecer()
        casa = tmp_path / "config"
        with contando() as conta:
            for _ in range(20):
                assert lde.contem("steam_app_1", config_home=casa) is False
        assert len(_sob(conta, casa, "open")) == 1

    def test_o_marcador_do_lancamento_pela_assinatura(
        self, raizes: tuple[Path, Path], tmp_path: Path
    ) -> None:

        launch_env._MARCADORES_PELA_ASSINATURA.esquecer()
        marcador = tmp_path / "last_run"
        marcador.write_text("appid=9931993\nepoch=1900000000\npid=4242\n")
        _envelhecer(marcador)
        with contando() as conta:
            for _ in range(20):
                assert launch_env.read_last_run_marker(tmp_path) == (9931993, 1900000000)
                assert launch_env.read_last_run_pid(tmp_path) == 4242
        assert len(_sob(conta, marcador, "open")) == 1
        marcador.write_text("appid=9949958\nepoch=1900000100\npid=4343\n")
        assert launch_env.read_last_run_marker(tmp_path) == (9949958, 1900000100)


_REAPER = (
    "/home/quem/.steam/ubuntu12_32/reaper SteamLaunch AppId=9931993 -- "
    "/.../proton waitforexitandrun /.../Jogo.exe"
)


class _ProcDeMentira:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:

        self.mapa: dict[str, str] = {"100": "cosmic-comp", "101": "pipewire"}
        self.varreduras = 0
        self.lancamento = tmp_path / "launch_env"
        self.lancamento.mkdir()
        listar_de_verdade = os.listdir

        def listar(caminho: Any = ".") -> list[str]:
            if str(caminho) == "/proc":
                self.varreduras += 1
                return [*self.mapa, "self", "cpuinfo"]
            return listar_de_verdade(caminho)

        monkeypatch.delenv("HEFESTO_RAIZ_PROC", raising=False)
        monkeypatch.setattr(os, "listdir", listar)
        monkeypatch.setattr(slo, "_cmdline_of", lambda pid: self.mapa.get(str(pid), ""))
        monkeypatch.setattr(launch_env, "launch_env_dir", lambda: self.lancamento)
        monkeypatch.setattr(slo, "_agora", lambda: _RELOGIO_DA_FOTO[0])
        launch_env._MARCADORES_PELA_ASSINATURA.esquecer()
        slo.invalidar_varredura_de_proc()

    def lancar(self, appid: int, pid: int) -> None:
        (self.lancamento / "last_run").write_text(
            f"appid={appid}\nepoch=1900000000\npid={pid}\n"
        )


@pytest.fixture
def proc_de_mentira(
    raizes: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[_ProcDeMentira]:

    proc = _ProcDeMentira(monkeypatch, tmp_path)
    yield proc
    slo.invalidar_varredura_de_proc()


_RELOGIO_DA_FOTO: list[float] = [0.0]


def _exibir(agora: float) -> int | None:

    _RELOGIO_DA_FOTO[0] = agora
    return slo.steam_game_running_appid()


def _recusar(agora: float) -> bool:

    _RELOGIO_DA_FOTO[0] = agora
    return slo.steam_game_running()


class TestONegativoDeProc:
    def test_trinta_perguntas_de_exibicao_em_59_s_uma_varredura(
        self, proc_de_mentira: _ProcDeMentira
    ) -> None:

        for t in range(0, 60, 2):
            assert _exibir(float(t)) is None
        assert proc_de_mentira.varreduras == 1

    def test_aos_60_s_varre(self, proc_de_mentira: _ProcDeMentira) -> None:
        _exibir(0.0)
        _exibir(59.0)
        assert proc_de_mentira.varreduras == 1
        _exibir(60.0)
        assert proc_de_mentira.varreduras == 2

    def test_o_marcador_que_muda_varre(self, proc_de_mentira: _ProcDeMentira) -> None:
        _exibir(0.0)
        _exibir(8.0)
        assert proc_de_mentira.varreduras == 1
        proc_de_mentira.lancar(9931993, 4242)
        _exibir(10.0)
        assert proc_de_mentira.varreduras == 2

    def test_invalidar_varre(self, proc_de_mentira: _ProcDeMentira) -> None:

        _exibir(0.0)
        slo.invalidar_varredura_de_proc()
        _exibir(8.0)
        assert proc_de_mentira.varreduras == 2

    def test_a_pergunta_de_recusa_segue_nos_cinco_segundos(
        self, proc_de_mentira: _ProcDeMentira
    ) -> None:

        assert _exibir(0.0) is None
        proc_de_mentira.mapa["200"] = _REAPER
        assert _exibir(12.0) is None
        assert _recusar(16.0) is True, (
            "a pergunta de quem pensa em fechar a Steam leu o negativo longo"
        )

    def test_so_a_exibicao_ve_o_jogo_fora_do_lancador_no_teto(
        self, proc_de_mentira: _ProcDeMentira
    ) -> None:

        assert _exibir(0.0) is None
        proc_de_mentira.mapa["200"] = _REAPER
        vistos = [_exibir(float(t)) for t in range(10, 60, 2)]
        assert vistos == [None] * len(vistos)
        assert _exibir(60.0) == 9931993

    def test_outra_janela_em_foco_invalida_o_negativo(
        self, proc_de_mentira: _ProcDeMentira
    ) -> None:

        from hefesto_dualsense4unix.profiles.autoswitch import AutoSwitcher

        sw = AutoSwitcher(manager=MagicMock(), window_reader=lambda: {})
        sw._tick({"wm_class": "firefox", "pid": 10}, 0.0)
        _exibir(0.0)
        sw._tick({"wm_class": "firefox", "pid": 10}, 4.0)
        _exibir(4.0)
        sw._tick({"wm_class": "", "pid": 0}, 6.0)
        _exibir(6.0)
        assert proc_de_mentira.varreduras == 1
        proc_de_mentira.mapa["200"] = _REAPER
        sw._tick({"wm_class": "steam_app_9931993", "pid": 200}, 8.0)
        assert _exibir(8.0) == 9931993

    def test_desarmado_a_exibicao_segue_nos_cinco_segundos(
        self, proc_de_mentira: _ProcDeMentira
    ) -> None:

        while ode.armado():
            ode.desarmar()
        for t in range(0, 60, 2):
            _exibir(float(t))
        assert proc_de_mentira.varreduras == 10


_QUATRO = ("aabbcc000001", "aabbcc000002", "aabbcc000003", "aabbcc000004")


class _BrokerDeMentira:
    def __init__(self) -> None:
        self.hides: list[str] = []

    def hide(self, no: str) -> None:

        time.sleep(0.02)
        os.chmod(no, 0o000)
        self.hides.append(no)


class _ControleDoRepouso:
    def __init__(self, dev: Path) -> None:
        self.connects = 0
        self.nos = {uniq: str(dev / f"hidraw{i}") for i, uniq in enumerate(_QUATRO)}

    def connect(self) -> None:
        self.connects += 1

    def is_connected(self) -> bool:
        return True

    def get_transport(self) -> str:
        return "bt"

    def nos_hidraw_por_uniq(self) -> dict[str, str]:
        return dict(self.nos)

    def hidraw_path(self, uniq: str | None = None) -> str | None:
        return self.nos.get(uniq or _QUATRO[0])


class _DaemonDoRepouso:
    def __init__(self, controller: _ControleDoRepouso, *, nativo: bool = False) -> None:

        self.controller = controller
        self.bus = EventBus()
        self.config = SimpleNamespace(
            gamepad_emulation_enabled=True
        )
        self._stop_event: asyncio.Event | None = None
        self._nativo = nativo
        self._gamepad_device = object()
        self._coop_manager = SimpleNamespace(
            _players={u: SimpleNamespace(vpad=object()) for u in _QUATRO[1:]}
        )
        self._hidraw_broker_client = _BrokerDeMentira()

    def _is_stopping(self) -> bool:
        return self._stop_event is not None and self._stop_event.is_set()

    async def _run_blocking(self, fn: Any, *args: Any) -> Any:
        return fn(*args)

    def _arm_input_grace(self) -> None:
        pass

    def is_native_mode(self) -> bool:
        return self._nativo

    def stop(self) -> None:
        if self._stop_event is not None:
            self._stop_event.set()


class _VoltaDeMentira:
    def __init__(
        self,
        monkeypatch: pytest.MonkeyPatch,
        daemon: _DaemonDoRepouso,
        *,
        ate: float,
        agenda: dict[float, Any] | None = None,
    ) -> None:
        from hefesto_dualsense4unix.integrations import hidraw_broker_client

        self.daemon = daemon
        self.agora = 0.0
        self.ate = ate
        self.agenda = dict(sorted((agenda or {}).items()))
        self.sondas: list[float] = []
        self.connects: list[float] = []
        self.rehides: list[float] = []
        controle = daemon.controller
        connect_real = controle.connect

        def connect() -> None:
            self.connects.append(self.agora)
            connect_real()

        controle.connect = connect  # type: ignore[method-assign]
        broker = daemon._hidraw_broker_client
        hide_real = broker.hide

        def hide(no: str) -> None:
            if not self.rehides or self.rehides[-1] != self.agora:
                self.rehides.append(self.agora)
            hide_real(no)

        broker.hide = hide  # type: ignore[method-assign]

        async def esperar(_daemon: Any, segundos: float) -> None:
            self.agora += segundos
            while self.agenda and next(iter(self.agenda)) <= self.agora:
                quando = next(iter(self.agenda))
                self.agenda.pop(quando)()
            if self.agora >= self.ate:
                daemon.stop()
            await asyncio.sleep(0)

        async def sondar(_daemon: Any, *, forcar: bool) -> int:
            if forcar:
                self.sondas.append(self.agora)
            return 0

        async def nada(*_a: Any, **_kw: Any) -> int:
            return 0

        monkeypatch.setattr(cn, "_wait_or_stop", esperar)
        monkeypatch.setattr(cn, "vigiar_escritor_cru", sondar)
        monkeypatch.setattr(cn, "vigiar_o_sequestro", nada)
        monkeypatch.setattr(cn, "carimbar_o_nascimento", nada)
        monkeypatch.setattr(cn, "_passar_os_cabos_sem_segurar_a_volta", lambda _d: None)
        monkeypatch.setattr(hidraw_broker_client, "broker_executor_for", lambda _d: None)

    def rodar(self) -> None:

        async def _rodar() -> None:
            self.daemon._stop_event = asyncio.Event()
            await asyncio.wait_for(reconnect_loop(self.daemon), timeout=60.0)  # type: ignore[arg-type]

        asyncio.run(_rodar())


@pytest.fixture
def mesa_do_rádio(raizes: tuple[Path, Path]) -> tuple[Path, Path]:
    entradas, dev = raizes
    for i in range(len(_QUATRO)):
        no = dev / f"hidraw{i}"
        no.write_text("")
        os.chmod(no, 0o000)
    return entradas, dev


class TestAVoltaPeloEvento:
    def test_trezentos_segundos_sem_evento_uma_volta(
        self, mesa_do_rádio: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _entradas, dev = mesa_do_rádio
        daemon = _DaemonDoRepouso(_ControleDoRepouso(dev))
        volta = _VoltaDeMentira(monkeypatch, daemon, ate=299.0)
        volta.rodar()
        assert volta.connects == [0.0], f"voltas sem evento: {volta.connects}"
        assert volta.rehides == [0.0]
        assert volta.sondas == [0.0]
        assert len(daemon._hidraw_broker_client.hides) == 4, "o rehide é dos quatro"

    def test_no_teto_a_volta_roda(
        self, mesa_do_rádio: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
    ) -> None:

        _entradas, dev = mesa_do_rádio
        daemon = _DaemonDoRepouso(_ControleDoRepouso(dev))
        volta = _VoltaDeMentira(monkeypatch, daemon, ate=cn.TETO_DA_VOLTA_PELO_EVENTO_SEC + 1)
        volta.rodar()
        assert volta.connects == [0.0, cn.TETO_DA_VOLTA_PELO_EVENTO_SEC]

    def test_um_no_que_nasce_acorda_a_volta_na_fatia_seguinte(
        self, mesa_do_rádio: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
    ) -> None:

        entradas, dev = mesa_do_rádio
        daemon = _DaemonDoRepouso(_ControleDoRepouso(dev))
        volta = _VoltaDeMentira(
            monkeypatch,
            daemon,
            ate=100.0,
            agenda={21.0: lambda: (entradas / "event40").write_text("")},
        )
        volta.rodar()
        assert len(volta.connects) == 2
        segunda = volta.connects[1]
        assert 21.0 <= segunda <= 21.0 + cn.RECONNECT_HOTPLUG_POLL_INTERVAL_SEC
        assert volta.rehides == volta.connects
        assert volta.sondas == volta.connects

    def test_o_hidraw_que_nasce_em_dev_acorda_a_volta(
        self, mesa_do_rádio: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _entradas, dev = mesa_do_rádio
        daemon = _DaemonDoRepouso(_ControleDoRepouso(dev))
        volta = _VoltaDeMentira(
            monkeypatch, daemon, ate=100.0, agenda={31.0: lambda: (dev / "hidraw9").write_text("")}
        )
        volta.rodar()
        assert len(volta.connects) == 2 and 31.0 <= volta.connects[1] <= 33.0

    def test_a_firma_de_um_no_escondido_que_muda_roda_o_rehide(
        self, mesa_do_rádio: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _entradas, dev = mesa_do_rádio
        daemon = _DaemonDoRepouso(_ControleDoRepouso(dev))

        def devolver_a_acl() -> None:

            time.sleep(0.02)
            os.chmod(dev / "hidraw2", 0o000)

        volta = _VoltaDeMentira(monkeypatch, daemon, ate=100.0, agenda={41.0: devolver_a_acl})
        volta.rodar()
        assert len(volta.rehides) == 2 and 41.0 <= volta.rehides[1] <= 43.0

    def test_a_acl_devolvida_ao_no_de_entrada_roda_o_rehide(
        self, mesa_do_rádio: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        entradas, dev = mesa_do_rádio
        no_de_entrada = entradas / "event7"
        no_de_entrada.write_text("")
        os.chmod(no_de_entrada, 0o600)
        daemon = _DaemonDoRepouso(_ControleDoRepouso(dev))

        def devolver_a_acl() -> None:
            os.chmod(no_de_entrada, 0o660)

        volta = _VoltaDeMentira(monkeypatch, daemon, ate=100.0, agenda={41.0: devolver_a_acl})
        volta.rodar()
        assert len(volta.rehides) == 2 and 41.0 <= volta.rehides[1] <= 43.0, volta.rehides

    def test_o_barramento_hid_que_muda_roda_a_volta(
        self, mesa_do_rádio: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
    ) -> None:

        _entradas, dev = mesa_do_rádio
        daemon = _DaemonDoRepouso(_ControleDoRepouso(dev))
        volta = _VoltaDeMentira(monkeypatch, daemon, ate=100.0)
        monkeypatch.setattr(cn, "_o_barramento_hid_mudou", lambda _d: volta.agora == 51.0 + 1.0)
        volta.rodar()
        assert volta.connects == [0.0, 52.0]

    def test_no_modo_nativo_nenhum_rehide(
        self, mesa_do_rádio: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _entradas, dev = mesa_do_rádio
        daemon = _DaemonDoRepouso(_ControleDoRepouso(dev), nativo=True)
        volta = _VoltaDeMentira(monkeypatch, daemon, ate=299.0)
        volta.rodar()
        assert volta.rehides == []
        assert volta.connects == [0.0]

    def test_desarmado_a_volta_de_trinta_segundos_de_sempre(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        while ode.armado():
            ode.desarmar()
        dev = tmp_path / "dev"
        (dev / "input").mkdir(parents=True)
        monkeypatch.setattr(ode, "RAIZ_DAS_ENTRADAS", str(dev / "input"))
        monkeypatch.setattr(ode, "RAIZ_DOS_NOS", str(dev))
        monkeypatch.setattr(ode, "_libc_do_processo", lambda: _LibcQueFalha())
        daemon = _DaemonDoRepouso(_ControleDoRepouso(dev))
        volta = _VoltaDeMentira(monkeypatch, daemon, ate=299.0)
        volta.rodar()
        assert len(volta.connects) == 10


_NOS_NA_MESA = 54


_NOS_POR_VPAD = (" Touchpad", " Motion Sensors", "", " Headset Jack")


def _nome_do_vpad(jogador: int) -> str:
    return f"DualSense Wireless Controller (Hefesto P{jogador})"


class _MesaDoVpad:
    def __init__(self, tmp_path: Path, entradas: Path, nos: Path) -> None:
        self.class_input = tmp_path / "sys" / "class" / "input"
        self.devices = tmp_path / "sys" / "devices"
        self.class_input.mkdir(parents=True)
        self.entradas = entradas
        self.nos = nos
        self._proximo = 0

    def _no(self, dir_pai: Path, nome: str, uniq: str, numero: int | None = None) -> str:
        if numero is None:
            numero = self._proximo
        self._proximo = max(self._proximo, numero + 1)
        dir_input = dir_pai / "input" / f"input{numero}"
        dir_input.mkdir(parents=True)
        (dir_input / "name").write_text(nome + "\n")
        (dir_input / "uniq").write_text(uniq + "\n")
        evento = f"event{numero}"
        (self.class_input / evento).mkdir()
        os.symlink(dir_input, self.class_input / evento / "device")
        (self.entradas / evento).write_text("")
        return evento

    def outro(self, rotulo: str) -> str:
        return self._no(self.devices / "platform" / rotulo, f"Teclado {rotulo}", "")

    def vpad(self, jogador: int, *, hidraw: str | None, primeiro: int | None = None) -> Path:
        dir_hid = self.devices / "virtual" / "misc" / "uhid" / f"0003:054C:0DF2.{jogador:04X}"
        dir_hid.mkdir(parents=True, exist_ok=True)
        (dir_hid / "uevent").write_text(
            f"HID_PHYS={VPAD_HID_PHYS}\nHID_UNIQ={player_mac(jogador)}\n"
        )
        for i, sufixo in enumerate(_NOS_POR_VPAD):
            self._no(
                dir_hid,
                _nome_do_vpad(jogador) + sufixo,
                player_mac(jogador),
                None if primeiro is None else primeiro + i,
            )
        if hidraw is not None:
            self.hidraw(dir_hid, hidraw)
        return dir_hid

    def uinput(self, nome: str) -> str:
        return self._no(self.devices / "virtual", nome, "")

    def hidraw(self, dir_hid: Path, hidraw: str) -> None:
        (dir_hid / "hidraw" / hidraw).mkdir(parents=True)
        (self.nos / hidraw).write_text("")

    def tirar_o_vpad(self, jogador: int) -> None:
        for pasta in list(self.class_input.iterdir()):
            if player_mac(jogador) in (pasta / "device" / "uniq").read_text():
                (self.entradas / pasta.name).unlink()
                (pasta / "device").unlink()
                pasta.rmdir()

    def gamepad(self, jogador: int) -> str:
        for pasta in self.class_input.iterdir():
            if (pasta / "device" / "name").read_text().strip() == _nome_do_vpad(jogador):
                return str(self.entradas / pasta.name)
        raise AssertionError("o gamepad do vpad não está na mesa")


class _RelogioS20:
    def __init__(self) -> None:
        self.agora = 1_000.0

    def monotonic(self) -> float:
        return self.agora

    def __getattr__(self, nome: str) -> Any:
        return getattr(time, nome)


class _SoOCache(IpcHandlersMixin):
    def __init__(self) -> None:
        pass


@pytest.fixture
def mesa_do_vpad(
    tmp_path: Path, raizes: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> _MesaDoVpad:
    entradas, nos = raizes
    mesa = _MesaDoVpad(tmp_path, entradas, nos)
    for jogador in range(1, 5):
        mesa.vpad(jogador, hidraw=f"hidraw{jogador}")
    while mesa._proximo < _NOS_NA_MESA:
        mesa.outro(f"k{mesa._proximo}")
    monkeypatch.setattr(no_mod, "RAIZ_CLASS_INPUT", str(mesa.class_input))
    monkeypatch.setattr(no_mod, "RAIZ_DEV_INPUT", str(entradas))
    monkeypatch.setattr(no_mod, "RAIZ_DEV", str(nos))
    return mesa


@pytest.fixture
def relogio_s20(monkeypatch: pytest.MonkeyPatch) -> _RelogioS20:
    r = _RelogioS20()
    monkeypatch.setattr(ih, "time", r)
    return r


def _a_bandeja_pergunta(h: _SoOCache, relogio_s20: _RelogioS20, voltas: int) -> list[dict[str, Any]]:
    blocos: list[dict[str, Any]] = []
    for _ in range(voltas):
        for jogador in range(1, 5):
            blocos.append(h._no_do_vpad_cached(player_mac(jogador), _nome_do_vpad(jogador)))
        relogio_s20.agora += 3.0
    return blocos


def _varreduras(conta: list[tuple[str, str]], mesa: _MesaDoVpad) -> int:
    return sum(
        1 for evento, caminho in conta
        if evento == "os.listdir" and caminho == str(mesa.class_input)
    )


class TestONoDoVpadPelaGeracao:
    def test_quarenta_perguntas_em_120_s_varrem_uma_vez_por_vpad(
        self, mesa_do_vpad: _MesaDoVpad, relogio_s20: _RelogioS20
    ) -> None:
        h = _SoOCache()
        with contando() as conta:
            blocos = _a_bandeja_pergunta(h, relogio_s20, 40)
        assert _varreduras(conta, mesa_do_vpad) == 4
        uniqs = _sob(conta, mesa_do_vpad.class_input, "open")
        assert sum(c.endswith("/uniq") for c in uniqs) == 4 * _NOS_NA_MESA
        assert blocos[-4]["evdev"] == mesa_do_vpad.gamepad(1)
        assert blocos[-4]["hidraw"] == str(mesa_do_vpad.nos / "hidraw1")

    def test_um_no_que_nasce_varre_de_novo(
        self, mesa_do_vpad: _MesaDoVpad, relogio_s20: _RelogioS20
    ) -> None:
        h = _SoOCache()
        _a_bandeja_pergunta(h, relogio_s20, 1)
        with contando() as conta:
            _a_bandeja_pergunta(h, relogio_s20, 5)
        assert _varreduras(conta, mesa_do_vpad) == 0
        mesa_do_vpad.outro("novo")
        with contando() as conta:
            _a_bandeja_pergunta(h, relogio_s20, 5)
        assert _varreduras(conta, mesa_do_vpad) == 4

    def test_o_vpad_recriado_com_outro_event_e_o_no_novo(
        self, mesa_do_vpad: _MesaDoVpad, relogio_s20: _RelogioS20
    ) -> None:
        h = _SoOCache()
        antes = _a_bandeja_pergunta(h, relogio_s20, 1)[0]
        mesa_do_vpad.tirar_o_vpad(1)
        mesa_do_vpad.vpad(1, hidraw=None, primeiro=200)
        depois = h._no_do_vpad_cached(player_mac(1), _nome_do_vpad(1))
        assert depois["evdev"] == str(mesa_do_vpad.entradas / "event202") != antes["evdev"]
        assert depois["ino"] == os.stat(mesa_do_vpad.entradas / "event202").st_ino

    def test_o_hidraw_que_nasce_depois_da_entrada_chega_na_pergunta_seguinte(
        self, mesa_do_vpad: _MesaDoVpad, relogio_s20: _RelogioS20
    ) -> None:
        h = _SoOCache()
        _a_bandeja_pergunta(h, relogio_s20, 1)
        dir_hid = mesa_do_vpad.vpad(5, hidraw=None)
        sem = h._no_do_vpad_cached(player_mac(5), _nome_do_vpad(5))
        assert sem["evdev"] is not None and sem["hidraw"] is None
        relogio_s20.agora += 3.0
        mesa_do_vpad.hidraw(dir_hid, "hidraw5")
        com = h._no_do_vpad_cached(player_mac(5), _nome_do_vpad(5))
        assert com["hidraw"] == str(mesa_do_vpad.nos / "hidraw5")

    def test_o_dono_de_outra_raiz_nao_prende_o_no(
        self, mesa_do_vpad: _MesaDoVpad, relogio_s20: _RelogioS20, tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        outro_dev = tmp_path / "outro" / "dev"
        (outro_dev / "input").mkdir(parents=True)
        outra = _MesaDoVpad(tmp_path / "outro", outro_dev / "input", outro_dev)
        monkeypatch.setattr(no_mod, "RAIZ_CLASS_INPUT", str(outra.class_input))
        monkeypatch.setattr(no_mod, "RAIZ_DEV_INPUT", str(outro_dev / "input"))
        monkeypatch.setattr(no_mod, "RAIZ_DEV", str(outro_dev))
        h = _SoOCache()
        assert h._no_do_vpad_cached(player_mac(1), _nome_do_vpad(1))["evdev"] is None
        outra.vpad(1, hidraw="hidraw1")
        relogio_s20.agora += 3.0
        assert h._no_do_vpad_cached(player_mac(1), _nome_do_vpad(1))["evdev"] is not None

    def test_o_no_que_nasce_durante_a_varredura_chega_na_pergunta_seguinte(
        self, mesa_do_vpad: _MesaDoVpad, relogio_s20: _RelogioS20,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        h = _SoOCache()
        dir_hid = mesa_do_vpad.vpad(5, hidraw=None)
        real = no_mod.resolver_no_do_vpad

        def varre_e_o_no_nasce(**kw: Any) -> dict[str, Any]:
            bloco = real(**kw)
            mesa_do_vpad.hidraw(dir_hid, "hidraw5")
            return bloco

        monkeypatch.setattr(ih, "resolver_no_do_vpad", varre_e_o_no_nasce)
        sem = h._no_do_vpad_cached(player_mac(5), _nome_do_vpad(5))
        assert sem["evdev"] is not None and sem["hidraw"] is None
        monkeypatch.setattr(ih, "resolver_no_do_vpad", real)
        relogio_s20.agora += 3.0
        com = h._no_do_vpad_cached(player_mac(5), _nome_do_vpad(5))
        assert com["hidraw"] == str(mesa_do_vpad.nos / "hidraw5")

    def test_o_pad_do_xbox_casa_pelo_nome_e_o_segundo_desfaz_a_resposta(
        self, mesa_do_vpad: _MesaDoVpad, relogio_s20: _RelogioS20
    ) -> None:
        h = _SoOCache()
        evento = mesa_do_vpad.uinput(XBOX360_NAME)
        blocos: list[dict[str, Any]] = []
        with contando() as conta:
            for _ in range(40):
                blocos.append(h._no_do_vpad_cached(None, XBOX360_NAME))
                relogio_s20.agora += 3.0
        assert _varreduras(conta, mesa_do_vpad) == 1
        assert blocos[-1]["evdev"] == str(mesa_do_vpad.entradas / evento)
        assert blocos[-1]["hidraw"] is None
        mesa_do_vpad.uinput(XBOX360_NAME)
        assert h._no_do_vpad_cached(None, XBOX360_NAME) == no_mod.NO_DESCONHECIDO

    def test_desarmado_o_ttl_de_sempre(
        self, mesa_do_vpad: _MesaDoVpad, relogio_s20: _RelogioS20
    ) -> None:
        while ode.armado():
            ode.desarmar()
        h = _SoOCache()
        with contando() as conta:
            _a_bandeja_pergunta(h, relogio_s20, 40)
        assert _varreduras(conta, mesa_do_vpad) == 4 * 40


class _VpadDoStateFull:
    def __init__(self, jogador: int) -> None:
        self.backend = "uhid"
        self.player = jogador
        self.mac = player_mac(jogador)
        self.name = _nome_do_vpad(jogador)
        self.game_open = False


class _HandlersDoStateFull(IpcHandlersMixin):
    def __init__(self, daemon: Any) -> None:
        self.daemon = daemon
        self.store = daemon.store
        self.controller = daemon.controller


async def test_o_state_full_da_bandeja_nao_varre_a_cada_pergunta(
    mesa_do_vpad: _MesaDoVpad, relogio_s20: _RelogioS20, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.daemon.lifecycle import Daemon
    from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager, _SecondaryPlayer
    from hefesto_dualsense4unix.utils import session

    monkeypatch.setattr(session, "config_dir", lambda ensure=False: tmp_path)
    daemon = Daemon(controller=FakeController(transport="usb"))
    daemon.config.coop_enabled = True
    daemon._gamepad_device = _VpadDoStateFull(1)
    mgr = CoopManager(daemon)
    mgr._players["aabbcc000002"] = _SecondaryPlayer(
        identity="aabbcc000002",
        evdev_path="/dev/input/event99",
        reader=SimpleNamespace(grab_state="held"),  # type: ignore[arg-type]
        player_index=2,
        vpad=_VpadDoStateFull(2),  # type: ignore[arg-type]
    )
    daemon._coop_manager = mgr
    h = _HandlersDoStateFull(daemon)
    with contando() as conta:
        for _ in range(20):
            cheio = await h._handle_daemon_state_full({})
            relogio_s20.agora += 3.0
    assert _varreduras(conta, mesa_do_vpad) == 2
    blocos = {b["player"]: b for b in cheio["rumble_ff"]["per_vpad"]}
    assert blocos[1]["evdev"] == mesa_do_vpad.gamepad(1)
    assert blocos[2]["evdev"] == mesa_do_vpad.gamepad(2)


ENDERECO = "aa:bb:cc:dd:ee:{:02x}"


MASCARADO = "aa:bb:cc:00:00:{:02x}"


MESAS = {
    "tres_cabos_e_um_radio": ("usb", "usb", "usb", "bt"),
    "um_cabo_e_tres_radios": ("usb", "bt", "bt", "bt"),
    "dois_e_dois": ("usb", "bt", "usb", "bt"),
    "quatro_cabos": ("usb", "usb", "usb", "usb"),
    "quatro_radios": ("bt", "bt", "bt", "bt"),
    "so_o_p3_no_cabo": (None, None, "usb", None),
    "so_o_p3_no_radio": (None, None, "bt", None),
}


MODOS = ("dualsense", "xbox", "mouse_e_teclado")


class _DiarioCurto(io.TextIOBase):
    def __init__(self, linhas: int) -> None:
        self.guardado: deque[str] = deque(maxlen=linhas)

    def write(self, texto: str) -> int:
        self.guardado.extend(linha for linha in texto.splitlines() if linha)
        return len(texto)


@pytest.fixture
def diario() -> _DiarioCurto:
    return _DiarioCurto(linhas=50)


@pytest.fixture
def arquivo(tmp_path: Path, diario: _DiarioCurto) -> Iterator[Path]:
    lc_s21.reset_for_tests()
    lc_s21.configure_logging(stream=diario)
    caminho = tmp_path / "estado" / lc_s21.NOME_DO_REGISTRO
    lc_s21.guardar_o_registro_do_servico(caminho)
    yield caminho
    lc_s21.reset_for_tests()


def _no_disco(caminho: Path) -> str:
    assert lc_s21._REGISTRO.escoar(5.0)
    return caminho.read_text(encoding="utf-8")


def test_a_linha_do_servico_segue_legivel_com_o_diario_inundado(
        arquivo: Path, diario: _DiarioCurto) -> None:
    lc_s21.get_logger("t").warning("controle_caiu", jogador=1)
    assert any("controle_caiu" in linha for linha in diario.guardado)
    for numero in range(1000):
        diario.write(f"gilrs: Device event {numero}\n")
    assert not any("controle_caiu" in linha for linha in diario.guardado)

    texto = _no_disco(arquivo)

    assert "controle_caiu" in texto and "gilrs" not in texto


def test_a_parada_do_laco_entra_pelo_vigia_de_verdade(arquivo: Path) -> None:
    agora = [0.0]
    vigia = VigiaDoLaco(limite_s=10.0, relogio=lambda: agora[0])
    agora[0] = 11.0
    vigia.olhar()

    assert "laco_parado" in _no_disco(arquivo)


def test_a_linha_sem_hora_ganha_a_hora_e_a_cor_nao_entra(arquivo: Path) -> None:
    lc_s21._REGISTRO.por("\x1b[31mlinha sem hora\x1b[0m")

    linha = _no_disco(arquivo).splitlines()[-1]

    assert lc_s21._JA_TEM_HORA.match(linha.encode())
    assert linha.endswith(" linha sem hora")


def test_o_endereco_sai_mascarado_nas_tres_portas(arquivo: Path) -> None:
    lc_s21.get_logger("t").warning("visto", uniq=ENDERECO.format(1))
    logging.getLogger("biblioteca").warning("aparelho %s", ENDERECO.format(2))
    lc_s21._escrever_no_stderr(f"Exception in thread {ENDERECO.format(3)}:\n")

    texto = _no_disco(arquivo)

    for numero in (1, 2, 3):
        assert ENDERECO.format(numero) not in texto
        assert MASCARADO.format(numero) in texto


def test_a_linha_de_biblioteca_entra_uma_vez_so(arquivo: Path) -> None:
    logging.getLogger("biblioteca").warning("uma vez")
    lc_s21.get_logger("t").warning("outra")

    texto = _no_disco(arquivo)

    assert texto.count("uma vez") == 1 and texto.count("outra") == 1


@pytest.mark.parametrize("modo", MODOS)
@pytest.mark.parametrize("mesa", MESAS.values(), ids=MESAS.keys())
def test_cada_controle_da_mesa_entra_sem_endereco(
        arquivo: Path, mesa: tuple[str | None, ...], modo: str) -> None:
    logger = lc_s21.get_logger("t")
    presentes = [(n, via) for n, via in enumerate(mesa, start=1) if via is not None]
    for numero, via in presentes:
        logger.warning("controle_na_mesa", jogador=numero, transporte=via, modo=modo,
                       uniq=ENDERECO.format(numero))

    texto = _no_disco(arquivo)

    for numero, via in presentes:
        linha = next(x for x in texto.splitlines() if f"jogador={numero}" in x)
        assert f"transporte={via}" in linha and f"modo={modo}" in linha
        assert ENDERECO.format(numero) not in linha and MASCARADO.format(numero) in linha
    assert texto.count("controle_na_mesa") == len(presentes)


def test_a_rotacao_respeita_o_teto(arquivo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lc_s21, "TETO_DO_REGISTRO", 2048)
    for numero in range(600):
        lc_s21._REGISTRO.por(f"2026-11-07T10:00:00 linha {numero:04d} " + "x" * 40)
        assert lc_s21._REGISTRO.escoar(5.0)

    geracoes = lc_s21.geracoes_do_registro(arquivo)

    assert [c.name for c in sorted(arquivo.parent.iterdir())] == sorted(c.name for c in geracoes)
    assert all(c.stat().st_size <= 2048 for c in geracoes)
    assert "linha 0599" in geracoes[0].read_text(encoding="utf-8")
    assert "linha 0000" not in "".join(c.read_text(encoding="utf-8") for c in geracoes)
    numeros = [linha.split()[2] for c in reversed(geracoes)
               for linha in c.read_text(encoding="utf-8").splitlines()]
    assert numeros == sorted(numeros) and numeros[-1] == "0599"


def test_a_rotacao_que_nao_gira_nao_passa_do_teto(
        arquivo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def preso(_velho: Any, _novo: Any) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(lc_s21, "TETO_DO_REGISTRO", 2048)
    monkeypatch.setattr(lc_s21.os, "replace", preso)
    for numero in range(100):
        lc_s21._REGISTRO.por(f"2026-11-07T10:00:00 linha {numero:04d} " + "x" * 40)
        assert lc_s21._REGISTRO.escoar(5.0)
    assert arquivo.stat().st_size <= 2048
    monkeypatch.undo()

    monkeypatch.setattr(lc_s21, "TETO_DO_REGISTRO", 2048)
    lc_s21._REGISTRO.por("2026-11-07T10:00:01 voltou a girar")
    assert lc_s21._REGISTRO.escoar(5.0)

    texto = arquivo.read_text(encoding="utf-8")
    assert "voltou a girar" in texto and "linhas saíram: o disco não acompanhou" in texto
    assert all(c.stat().st_size <= 2048 for c in lc_s21.geracoes_do_registro(arquivo) if c.exists())


def test_o_arquivo_e_so_de_quem_usa_em_toda_geracao(
        arquivo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lc_s21, "TETO_DO_REGISTRO", 256)
    for numero in range(40):
        lc_s21._REGISTRO.por(f"2026-11-07T10:00:00 linha {numero:04d} " + "x" * 40)
        assert lc_s21._REGISTRO.escoar(5.0)

    geracoes = lc_s21.geracoes_do_registro(arquivo)

    assert all(c.exists() and stat.S_IMODE(c.stat().st_mode) == 0o600 for c in geracoes)


def test_a_soma_das_geracoes_cabe_no_disco() -> None:
    assert lc_s21.TETO_DO_REGISTRO * (lc_s21.GERACOES_DO_REGISTRO + 1) <= 16 << 20
    assert lc_s21.TETO_DA_FILA_DO_REGISTRO < lc_s21.TETO_DO_REGISTRO


def test_o_fio_que_chama_o_logger_nunca_escreve_no_disco(
        arquivo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    escreveram: list[int] = []
    real = os.write

    def lento(descritor: int, dados: Any) -> int:
        if descritor == lc_s21._REGISTRO._arquivo:
            escreveram.append(threading.get_ident())
            time.sleep(0.05)
        return real(descritor, dados)

    monkeypatch.setattr(lc_s21.os, "write", lento)
    logger = lc_s21.get_logger("t")
    logger.warning("primeira")
    limite = time.monotonic() + 5.0
    while not escreveram and time.monotonic() < limite:
        time.sleep(0.001)
    assert escreveram

    comeco = time.perf_counter()
    assert "linha_do_fio" not in lc_s21.EVENTOS_AGREGADOS
    for numero in range(200):
        logger.warning("linha_do_fio", ms=numero)
    gasto = time.perf_counter() - comeco

    assert gasto < 1.0
    assert threading.get_ident() not in escreveram
    assert _no_disco(arquivo).count("linha_do_fio") == 200


def test_a_fila_tem_teto_e_o_arquivo_conta_o_que_saiu(
        arquivo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    soltar = threading.Event()
    real = os.write

    def preso(descritor: int, dados: Any) -> int:
        if descritor == lc_s21._REGISTRO._arquivo:
            soltar.wait(5.0)
        return real(descritor, dados)

    monkeypatch.setattr(lc_s21.os, "write", preso)
    monkeypatch.setattr(lc_s21, "TETO_DA_FILA_DO_REGISTRO", 4096)
    for numero in range(1000):
        lc_s21._REGISTRO.por(f"2026-11-07T10:00:00 linha {numero:04d} " + "x" * 80)
    assert lc_s21._REGISTRO._na_fila <= 4096
    soltar.set()

    texto = _no_disco(arquivo)

    assert "saíram: o disco não acompanhou" in texto
    assert "linha 0999" in texto


def test_o_disco_que_recusa_nao_sobe_a_quem_escreve(
        arquivo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def cheio(descritor: int, dados: Any) -> int:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(lc_s21.os, "write", cheio)
    lc_s21.get_logger("t").warning("sem_lugar")
    assert lc_s21._REGISTRO.escoar(5.0)
    monkeypatch.undo()
    lc_s21.get_logger("t").warning("voltou_o_lugar")

    texto = _no_disco(arquivo)
    assert "voltou_o_lugar" in texto and "1 linha saiu: o disco não acompanhou" in texto


def test_a_ressincronia_em_serie_nao_empurra_o_registro(arquivo: Path) -> None:
    logger = lc_s21.get_logger("t")
    for _ in range(500):
        logger.info("evdev_ressincronizado", path="/dev/input/event7", botoes=0, mudou=False)
        logger.info("touchpad_ressincronizado", path="/dev/input/event8", dedo=False)
    logger.info("evdev_ressincronizado", path="/dev/input/event7", botoes=1, mudou=True)

    texto = _no_disco(arquivo)

    assert texto.count("evdev_ressincronizado") == 2
    assert texto.count("touchpad_ressincronizado") == 1


def test_a_pasta_que_nao_abre_vira_aviso_e_o_servico_segue(
        tmp_path: Path, diario: _DiarioCurto) -> None:
    lc_s21.reset_for_tests()
    lc_s21.configure_logging(stream=diario)
    bloqueio = tmp_path / "um-arquivo"
    bloqueio.write_text("", encoding="utf-8")
    try:
        lc_s21.guardar_o_registro_do_servico(bloqueio / "servico.log")
        lc_s21.get_logger("t").warning("segue")
    finally:
        lc_s21.reset_for_tests()

    assert any("registro_do_servico_sem_arquivo" in x for x in diario.guardado)
    assert any("segue" in x for x in diario.guardado)


def test_quem_nao_e_o_servico_nao_cria_o_arquivo(
        tmp_path: Path, diario: _DiarioCurto, monkeypatch: pytest.MonkeyPatch) -> None:
    lc_s21.reset_for_tests()
    lc_s21.configure_logging(stream=diario)
    monkeypatch.setattr(lc_s21, "caminho_do_registro", lambda: tmp_path / "servico.log")
    try:
        lc_s21.get_logger("t").warning("da_linha_de_comando")
        assert lc_s21._REGISTRO._na_fila == 0
    finally:
        lc_s21.reset_for_tests()

    assert not (tmp_path / "servico.log").exists()


class _ParouError(Exception):
    pass


def _rodar_ate_o_controle(monkeypatch: pytest.MonkeyPatch, instancia: str) -> list[str]:
    from hefesto_dualsense4unix.utils import migrate_legacy_paths, single_instance

    feitos: list[str] = []

    def controle() -> Any:
        raise _ParouError

    monkeypatch.setattr(migrate_legacy_paths, "migrate_legacy_paths", lambda: None)
    monkeypatch.setattr(single_instance, "acquire_or_takeover", lambda nome: feitos.append(nome))
    monkeypatch.setattr(daemon_main, "single_instance_name", lambda: instancia)
    monkeypatch.setattr(daemon_main, "guardar_o_registro_do_servico",
                        lambda: feitos.append("registro"))
    monkeypatch.setattr(daemon_main, "build_controller", controle)
    with pytest.raises(_ParouError):
        daemon_main.run_daemon()
    return feitos


def test_o_servico_de_producao_liga_o_registro_depois_de_ser_o_unico(
        monkeypatch: pytest.MonkeyPatch) -> None:
    assert _rodar_ate_o_controle(monkeypatch, "daemon") == ["daemon", "registro"]


def test_a_instancia_isolada_nao_disputa_o_arquivo_do_servico(
        monkeypatch: pytest.MonkeyPatch) -> None:
    assert _rodar_ate_o_controle(monkeypatch, "daemon-fake") == ["daemon-fake"]


_A_PARADA = """
    import asyncio, logging, os, signal, sys, time
    from pathlib import Path
    from hefesto_dualsense4unix.utils import logging_config as lc

    lc.configure_logging(stream=open(os.devnull, "w"))
    lc.guardar_o_registro_do_servico(Path(sys.argv[1]))
    real = os.write

    def lento(descritor, dados):
        if descritor == lc._REGISTRO._arquivo:
            time.sleep(0.05)
        return real(descritor, dados)

    os.write = lento
    logger = lc.get_logger("t")

    async def principal():
        fim = asyncio.Event()
        asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, fim.set)
        for numero in range(3000):
            logger.warning("linha_na_fila", numero=numero)
        for _ in range(3):
            logger.warning("ipc_lento", metodo="estado")
        os.kill(os.getpid(), signal.SIGTERM)
        await fim.wait()
        logger.warning("ultima_linha_do_servico")

    asyncio.run(principal())
"""


def test_o_sigterm_com_a_fila_cheia_nao_perde_a_ultima_linha(tmp_path: Path) -> None:
    caminho = tmp_path / lc_s21.NOME_DO_REGISTRO
    ambiente = {**os.environ, "PYTHONPATH": str(Path(hefesto_dualsense4unix.__file__).parents[1])}

    subprocess.run([sys.executable, "-c", textwrap.dedent(_A_PARADA), str(caminho)],
                   check=True, env=ambiente, timeout=30)

    texto = caminho.read_text(encoding="utf-8")
    assert "ultima_linha_do_servico" in texto
    assert "vezes=2" in texto


def _gravar(caminho: Path, *linhas: str) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text("".join(f"{linha}\n" for linha in linhas), encoding="utf-8")


def test_o_doctor_diz_ate_onde_o_registro_alcanca(tmp_path: Path) -> None:
    atual = tmp_path / lc_s21.NOME_DO_REGISTRO
    _gravar(atual, "2026-11-07T10:00:00.1 [warning  ] laco_parado segundos=10",
            "2026-11-07T10:00:01.1 [info     ] laco_voltou")
    _gravar(atual.with_name(f"{atual.name}.2"),
            "2026-11-02T05:13:00.1 [error    ] controle_caiu jogador=3")

    linhas = cmd_doctor._linhas_do_registro(atual)

    assert linhas[0][0] == "[ OK ]"
    assert "desde 2026-11-02 05:13" in linhas[0][1] and str(atual) in linhas[0][1]
    assert [marca for marca, _ in linhas] == ["[ OK ]", "[INFO]", "[INFO]"]
    assert "controle_caiu" in linhas[1][1] and "laco_parado" in linhas[2][1]


def test_o_doctor_mostra_os_avisos_mais_novos_e_para_no_teto(tmp_path: Path) -> None:
    atual = tmp_path / lc_s21.NOME_DO_REGISTRO
    _gravar(atual, *(f"2026-11-07T10:00:{n:02d}.1 [warning  ] aviso_{n}" for n in range(8)))

    linhas = cmd_doctor._linhas_do_registro(atual)

    assert [linha.split()[-1] for _, linha in linhas[1:]] == [f"aviso_{n}" for n in range(3, 8)]


def test_o_doctor_le_a_linha_que_o_servico_escreveu_de_verdade(arquivo: Path) -> None:
    lc_s21.get_logger("t").warning("laco_parado", segundos=10)
    lc_s21.get_logger("t").info("sem_novidade")

    linhas = cmd_doctor._linhas_do_registro(arquivo) if _no_disco(arquivo) else []

    assert [marca for marca, _ in linhas] == ["[ OK ]", "[INFO]"]
    assert "laco_parado" in linhas[1][1]


def test_o_doctor_com_o_arquivo_recem_criado_nao_diz_desde_vazio(tmp_path: Path) -> None:
    atual = tmp_path / lc_s21.NOME_DO_REGISTRO
    atual.write_bytes(b"")

    linhas = cmd_doctor._linhas_do_registro(atual)

    assert linhas == [("[ OK ]", f"registro do serviço: 0,0 MB em {atual}")]


def test_o_doctor_sem_arquivo_nao_e_aviso(tmp_path: Path) -> None:
    linhas = cmd_doctor._linhas_do_registro(tmp_path / lc_s21.NOME_DO_REGISTRO)

    assert [marca for marca, _ in linhas] == ["[INFO]"]


def test_o_doctor_diz_o_arquivo_que_nao_abre(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    atual = tmp_path / lc_s21.NOME_DO_REGISTRO
    _gravar(atual, "2026-11-07T10:00:00.1 [warning  ] x")

    def recusa(*_a: Any, **_k: Any) -> str:
        raise PermissionError(13, "Permissão negada")

    monkeypatch.setattr(Path, "read_text", recusa)

    linhas = cmd_doctor._linhas_do_registro(atual)

    assert [marca for marca, _ in linhas] == ["[WARN]"]


def test_o_doctor_inteiro_imprime_o_bloco_com_o_colchete_da_linha(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    async def sem_daemon() -> list[tuple[str, str]]:
        return []

    atual = tmp_path / lc_s21.NOME_DO_REGISTRO
    _gravar(atual, "2026-11-07T10:00:00.1 [warning  ] laco_parado segundos=10")
    for bloco in ("_print_storm_block", "_print_bloco_contratos", "_print_bloco_proton_fixado",
                  "_print_bloco_entrada", "_print_bloco_janela_nativa", "_print_bloco_extensoes", "_print_bloco_steam_em_caixa",
                  "_print_bloco_receitas"):
        monkeypatch.setattr(cmd_doctor, bloco, lambda: 0)
    monkeypatch.setattr(cmd_doctor, "_find_doctor_sh", lambda: None)
    monkeypatch.setattr(cmd_doctor, "_avisar_ausente", lambda *a, **k: None)
    monkeypatch.setattr(cmd_doctor, "_print_bloco_perfis", lambda: False)
    monkeypatch.setattr(cmd_doctor, "_daemon_checks", sem_daemon)
    monkeypatch.setattr(lc_s21, "caminho_do_registro", lambda: atual)

    with pytest.raises(typer.Exit) as saiu:
        cmd_doctor.doctor_cmd()

    assert saiu.value.exit_code == 0
    saida = capsys.readouterr().out
    assert "== registro do serviço ==" in saida
    assert "[warning  ] laco_parado segundos=10" in saida


def test_o_arquivo_entra_na_classificacao_da_casa() -> None:
    classe, razao = memoria.CLASSIFICACAO[lc_s21.NOME_DO_REGISTRO]

    assert classe == memoria.CASA and "máscara" in razao


def test_o_escoar_nao_espera_com_o_registro_fechado() -> None:
    registro = lc_s21.RegistroDoServico()

    comeco = time.perf_counter()
    assert asyncio.run(asyncio.to_thread(registro.escoar, 5.0))
    assert time.perf_counter() - comeco < 1.0


PID = 424242


SAIDA_DEPOIS_DE_S = 8.0


class _RelogioS22:
    def __init__(self) -> None:
        self.inicio = self.agora = time.monotonic()

    def monotonic(self) -> float:
        return self.agora

    def sleep(self, segundos: float) -> None:
        self.agora += segundos


class _Janela:
    def __init__(self, ativo: str = "inactive") -> None:
        self.ativo = ativo
        self.comandos: list[list[str]] = []
        self.vivo = True

    def _read_daemon_pid(self) -> int:
        return PID

    def _is_service_active(self) -> str:
        return self.ativo

    def _daemon_pid_alive(self) -> bool:
        return self.vivo

    def _invoke_systemctl(self, args: list[str], **_: Any) -> Any:
        self.comandos.append(list(args))
        return SimpleNamespace(returncode=0, stderr="", stdout="")

    def verbos(self) -> list[str]:
        return [c[0] for c in self.comandos if c[0] != "reset-failed"]


class _Mundo:
    def __init__(self, relogio: _RelogioS22, janela: _Janela, sai_depois: float | None) -> None:
        self.relogio, self.janela, self.sai_depois = relogio, janela, sai_depois
        self.sinais: list[tuple[int, int]] = []
        self.pedido_em: float | None = None
        self.marcas: list[bool] = []

    def kill(self, pid: int, sinal: int) -> None:
        self.sinais.append((pid, sinal))
        if self.pedido_em is None:
            self.pedido_em = self.relogio.agora

    def vivo(self, _pid: int = 0) -> bool:
        saiu = (self.sai_depois is not None and self.pedido_em is not None
                and self.relogio.agora >= self.pedido_em + self.sai_depois)
        self.janela.vivo = not saiu
        return not saiu


@pytest.fixture
def a09() -> Any:
    from tests.conftest import exigir_gi_real

    exigir_gi_real("importa `interface.pacotes.a09_sistema`, que carrega o GTK")
    from hefesto_dualsense4unix.interface.pacotes import a09_sistema

    a09_sistema._ARMADO.clear()
    a09_sistema._LENTO.clear()
    yield a09_sistema
    a09_sistema._ARMADO.clear()
    a09_sistema._LENTO.clear()


def _montar(a09: Any, monkeypatch: pytest.MonkeyPatch, sai_depois: float | None,
            *, unit: bool = True, ativo: str = "inactive") -> _Mundo:

    from hefesto_dualsense4unix.daemon import service_install

    relogio, janela = _RelogioS22(), _Janela(ativo)
    mundo = _Mundo(relogio, janela, sai_depois)
    servico_de_mentira.instalar(janela, monkeypatch)
    monkeypatch.setattr(a09, "time", SimpleNamespace(monotonic=relogio.monotonic,
                                                     sleep=relogio.sleep))
    monkeypatch.setattr(os, "kill", mundo.kill)
    monkeypatch.setattr(single_instance, "is_alive", mundo.vivo)
    monkeypatch.setattr(single_instance, "quem_segura_a_vez",
                        lambda _nome: PID if mundo.vivo() else None)
    monkeypatch.setattr(single_instance, "_is_hefesto_dualsense4unix_process", lambda _p: True)
    monkeypatch.setattr(service_install.ServiceInstaller, "detect_installed_unit",
                        lambda self: "hefesto-dualsense4unix" if unit else None)
    monkeypatch.setattr("shutil.which", lambda _n: "/usr/bin/systemctl")
    monkeypatch.setattr(a09, "_status_do_daemon", lambda _s: "online_avulso")
    monkeypatch.setattr(a09, "lembrar_o_parar", mundo.marcas.append)
    return mundo


def _ctx_s22() -> Any:
    from hefesto_dualsense4unix.interface.pacotes import Contexto

    return Contexto(state={}, mesa=[], conectados=[], estados={})


def _parar(a09: Any) -> Any:
    a09.desligar(_ctx_s22(), {"texto": a09._rotulo_do_desenho(a09.DESLIGAR)}, None)
    return a09.desligar(_ctx_s22(), {"texto": a09.CONFIRMA}, None)


@pytest.mark.parametrize("falta", [{"unit": False}, {"ativo": ""}], ids=["sem-unit", "mudo"])
def test_o_corrigir_sem_a_unit_recusa_sem_tocar_no_processo(
        a09: Any, monkeypatch: pytest.MonkeyPatch, falta: dict[str, Any]) -> None:
    mundo = _montar(a09, monkeypatch, SAIDA_DEPOIS_DE_S, **falta)
    with pytest.raises(RuntimeError) as erro:
        a09.corrigir_modo(_ctx_s22(), {}, None)
    assert str(erro.value) == a09.SEM_COMO_SUBIR_A_UNIT
    assert mundo.sinais == [] and mundo.janela.comandos == []


def test_o_corrigir_espera_o_processo_que_sai_aos_8_s_e_sobe_a_unit(
        a09: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    mundo = _montar(a09, monkeypatch, SAIDA_DEPOIS_DE_S)
    fora = a09.corrigir_modo(_ctx_s22(), {}, None)
    assert mundo.sinais == [(PID, signal.SIGTERM)]
    assert mundo.janela.verbos() == ["start"]
    assert fora["recado"]

    nunca = _montar(a09, monkeypatch, None)
    with pytest.raises(RuntimeError) as erro:
        a09.corrigir_modo(_ctx_s22(), {}, None)
    assert "não saiu quando pedi" in str(erro.value)
    assert nunca.janela.verbos() == []
    assert nunca.relogio.agora - nunca.relogio.inicio >= 45.0


def test_o_parar_do_improvisado_desliga_o_processo_e_so_depois_grava_a_marca(
        a09: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    mundo = _montar(a09, monkeypatch, SAIDA_DEPOIS_DE_S)
    _parar(a09)
    assert mundo.sinais == [(PID, signal.SIGTERM)]
    assert mundo.janela.verbos() == []
    assert mundo.marcas == [True]


def test_o_parar_do_improvisado_que_nao_sai_nao_grava_a_marca(
        a09: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    mundo = _montar(a09, monkeypatch, None)
    with pytest.raises(RuntimeError) as erro:
        _parar(a09)
    assert "não saiu quando pedi" in str(erro.value)
    assert mundo.marcas == []
    assert mundo.janela.verbos() == []


def test_o_parar_do_servico_do_sistema_segue_pelo_systemctl(
        a09: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    mundo = _montar(a09, monkeypatch, SAIDA_DEPOIS_DE_S, ativo="active")
    monkeypatch.setattr(a09, "_status_do_daemon", lambda _s: "online_systemd")
    _parar(a09)
    assert mundo.janela.verbos() == ["stop"] and mundo.sinais == []
    assert mundo.marcas == [True]


def test_o_processo_que_nao_e_do_hefesto_nao_recebe_o_pedido_de_saida(
        a09: Any, monkeypatch: pytest.MonkeyPatch) -> None:

    mundo = _montar(a09, monkeypatch, SAIDA_DEPOIS_DE_S)
    monkeypatch.setattr(single_instance, "_is_hefesto_dualsense4unix_process", lambda _p: False)
    assert a09._o_avulso_saiu(PID) is False
    assert mundo.sinais == []


@pytest.mark.parametrize("unit,esperado", [(True, "sim"), (False, "")])
def test_o_botao_corrigir_so_acende_com_como_subir_a_unit_e_a_dica_diz_o_que_ha(
        a09: Any, monkeypatch: pytest.MonkeyPatch, unit: bool, esperado: str) -> None:
    from hefesto_dualsense4unix.interface.pacotes import normalizar

    _montar(a09, monkeypatch, SAIDA_DEPOIS_DE_S, unit=unit)
    saida = normalizar(dict(a09.pacote(_ctx_s22())))["mesa"]
    assert saida[a09.CAMPO_DO_MODO_AVULSO] == esperado
    dica = html.unescape(str(saida[a09.CAMPO_DO_STATUS]))
    assert (a09.DICA_DO_IMPROVISADO_SEM_UNIT in dica) is (not unit)
    assert "não liga com o computador" in dica or not unit


@pytest.fixture
def dono_instalado() -> Iterator[None]:
    assert nome_do_fio.instalar()
    try:
        yield
    finally:
        nome_do_fio.desinstalar()


def _nome_lido_pelo_fio(nome: str) -> str | None:
    lido: list[str | None] = []

    def _ler() -> None:
        lido.append(nome_do_fio.nome_no_kernel(threading.get_native_id()))

    fio = threading.Thread(target=_ler, name=nome)
    fio.start()
    fio.join(5)
    return lido[0]


def _nome_do_processo() -> str:
    return Path("/proc/self/comm").read_text(encoding="utf-8").strip()


def test_com_o_dono_o_fio_novo_le_o_proprio_nome_no_kernel(dono_instalado: None) -> None:
    assert _nome_lido_pelo_fio("tato-do-p1") == "tato-do-p1"


def test_sem_o_dono_o_fio_fica_com_o_nome_do_processo() -> None:
    nome_do_fio.desinstalar()
    assert _nome_lido_pelo_fio("tato-do-p2") == _nome_do_processo()


def test_o_dono_instalado_duas_vezes_nao_embrulha_duas_vezes(dono_instalado: None) -> None:
    embrulhado = threading.Thread._bootstrap_inner  # type: ignore[attr-defined]
    assert nome_do_fio.instalar()
    assert threading.Thread._bootstrap_inner is embrulhado  # type: ignore[attr-defined]
    assert _nome_lido_pelo_fio("luz") == "luz"


def test_o_fio_principal_guarda_o_nome_do_processo(dono_instalado: None) -> None:
    antes = _nome_do_processo()
    _nome_lido_pelo_fio("outro")
    assert _nome_do_processo() == antes


def test_o_pool_ganha_o_prefixo_curto(dono_instalado: None) -> None:
    with ThreadPoolExecutor(max_workers=1) as pool:
        lido = pool.submit(lambda: nome_do_fio.nome_no_kernel(threading.get_native_id())).result(5)
    assert lido is not None
    assert lido.startswith("pool-")


@pytest.mark.parametrize(
    ("nome", "curto"),
    [
        ("Thread-7 (ler)", b"ler"),
        ("ThreadPoolExecutor-0_3", b"pool-0_3"),
        ("asyncio_0", b"asyncio_0"),
        ("governador-do-radio", b"governador-do-r"),
        ("ação-ação-ação-x", "ação-ação-a".encode()),
    ],
)
def test_o_nome_curto_cabe_nos_quinze_bytes_sem_cortar_letra(nome: str, curto: bytes) -> None:
    feito = nome_do_fio.nome_curto(nome)
    assert feito == curto
    assert len(feito) <= nome_do_fio.BYTES_DO_NOME
    feito.decode("utf-8")


class _InstalouError(Exception):
    pass


def test_o_servico_instala_o_dono_antes_de_qualquer_fio(monkeypatch: pytest.MonkeyPatch) -> None:
    ordem: list[str] = []

    def _passo(nome: str) -> Any:
        def _registrar() -> bool:
            ordem.append(nome)
            raise _InstalouError

        return _registrar

    monkeypatch.setattr(nome_do_fio, "instalar", _passo("instalar"))
    monkeypatch.setattr(daemon_main, "ligar_a_pilha_da_queda_nativa", _passo("pilha"))
    monkeypatch.setattr(daemon_main, "ajustar_a_vez_do_gil", _passo("gil"))
    with pytest.raises(_InstalouError):
        daemon_main.run_daemon()
    assert ordem == ["instalar"]


def test_o_doctor_diz_o_custo_de_cada_fio_pelo_nome(dono_instalado: None) -> None:
    pare = threading.Event()

    def _girar() -> None:
        while not pare.is_set():
            sum(range(2000))
            time.sleep(0.001)

    fio = threading.Thread(target=_girar, name="fio-que-gira", daemon=True)
    fio.start()
    try:
        linhas = cmd_doctor._linhas_dos_fios(int(Path("/proc/self").resolve().name), 0.3)
    finally:
        pare.set()
        fio.join(5)
    assert linhas[0][0] == "[INFO]"
    assert " fios em " in linhas[0][1]
    assert any(m.startswith("fio fio-que-gira: ") and "acordadas/s" in m for _t, m in linhas[1:])
    assert all(tag == "[INFO]" for tag, m in linhas if not m.startswith("fios sem dono"))


def test_o_doctor_sem_servico_de_pe_so_informa() -> None:
    assert cmd_doctor._linhas_dos_fios(None) == [
        ("[INFO]", "fios do serviço: o serviço não está de pé")
    ]


def test_o_doctor_em_json_leva_o_bloco_dos_fios(monkeypatch: pytest.MonkeyPatch) -> None:

    from hefesto_dualsense4unix.cli.app import app

    async def _sem_daemon() -> list[tuple[str, str]]:
        return []

    for bloco in (
        "_print_storm_block",
        "_print_bloco_contratos",
        "_print_bloco_proton_fixado",
        "_print_bloco_entrada",
        "_print_bloco_registro",
        "_print_bloco_extensoes",
        "_print_bloco_install",
    ):
        monkeypatch.setattr(cmd_doctor, bloco, lambda: 0)
    monkeypatch.setattr(cmd_doctor, "_print_bloco_perfis", lambda: False)
    monkeypatch.setattr(cmd_doctor, "_daemon_checks", _sem_daemon)
    monkeypatch.setattr(cmd_doctor, "_pid_do_servico", lambda: None)
    r = CliRunner().invoke(app, ["doctor", "--json"])
    assert r.exit_code == 0, r.output
    assert "fios do serviço: o serviço não está de pé" in r.output


def _abs_dualsense(valor: int) -> AbsInfo:
    return AbsInfo(value=valor, min=0, max=255, fuzz=0, flat=0, resolution=0)


def _abs_pro(valor: int) -> AbsInfo:
    return AbsInfo(value=valor, min=-32767, max=32767, fuzz=250, flat=500, resolution=0)


_ABS_HAT = AbsInfo(value=0, min=-1, max=1, fuzz=0, flat=0, resolution=0)


class _DevFalso:
    def __init__(self, caps: Any) -> None:
        self._caps = caps

    def capabilities(self) -> Any:
        return self._caps


class _DevIlegivel:
    def capabilities(self) -> Any:
        raise OSError(19, "No such device")


def _caps_dualsense(
    *,
    lx: int = 127,
    ly: int = 124,
    rx: int = 130,
    ry: int = 129,
    l2: int = 0,
    r2: int = 0,
) -> dict[int, Any]:
    return {
        ecodes.EV_KEY: [ecodes.BTN_SOUTH, ecodes.BTN_TL2, ecodes.BTN_TR2],
        ecodes.EV_ABS: [
            (ecodes.ABS_X, _abs_dualsense(lx)),
            (ecodes.ABS_Y, _abs_dualsense(ly)),
            (ecodes.ABS_Z, _abs_dualsense(l2)),
            (ecodes.ABS_RX, _abs_dualsense(rx)),
            (ecodes.ABS_RY, _abs_dualsense(ry)),
            (ecodes.ABS_RZ, _abs_dualsense(r2)),
            (ecodes.ABS_HAT0X, _ABS_HAT),
            (ecodes.ABS_HAT0Y, _ABS_HAT),
        ],
    }


def _reader_aberto_em(caps: Any) -> EvdevReader:
    reader = EvdevReader(device_path=Path("/dev/input/event999"))
    reader._on_device_opened(_DevFalso(caps))
    return reader


def test_o_eixo_parado_chega_com_a_posicao_real_e_nao_com_128() -> None:
    reader = _reader_aberto_em(_caps_dualsense())
    snap = reader.snapshot()
    assert snap.ly == 124, (
        "o eixo que não emitiu EV_ABS nenhum desde o open chegou como "
        f"{snap.ly}, e o kernel dizia 124 no MESMO instante (EVIOCGABS do nó, "
        "15/08/2026 22h12). Sem semear o snapshot com o `absinfo.value`, todo "
        "eixo parado vira centro perfeito e o desvio real some sem log — foi "
        f"assim que o vpad publicou 128 para um stick em 124. Default do "
        f"dataclass: {EvdevSnapshot().ly}"
    )


def test_os_quatro_eixos_do_stick_chegam_com_a_medida_do_ensaio() -> None:
    reader = _reader_aberto_em(_caps_dualsense())
    snap = reader.snapshot()
    assert (snap.lx, snap.ly, snap.rx, snap.ry) == (127, 124, 130, 129), (
        "o centro de repouso medido daquela unidade é (127, 124, 130, 129) e o "
        f"produto publicou ({snap.lx}, {snap.ly}, {snap.rx}, {snap.ry}). "
        "Nenhuma das quatro unidades da mesa de 15/08 tem os quatro sticks em "
        "128: semear com um 'centro' fixo seria trocar um erro por outro"
    )


def test_a_semente_e_o_mesmo_numero_que_o_primeiro_evento_produziria() -> None:
    reader = _reader_aberto_em(_caps_dualsense(ly=124))
    semeado = reader.snapshot().ly
    reader._handle_abs(ecodes.ABS_Y, 124, ecodes)
    assert reader.snapshot().ly == semeado, (
        "o valor semeado no open divergiu do que o mesmo valor CRU produz pelo "
        "caminho de evento: o eixo daria um salto assim que o kernel repetisse "
        "a posição"
    )


def test_gatilho_solto_no_open_continua_solto() -> None:
    reader = _reader_aberto_em(_caps_dualsense(l2=0, r2=0))
    snap = reader.snapshot()
    assert (snap.l2_raw, snap.r2_raw) == (0, 0), (
        f"gatilho em repouso chegou como ({snap.l2_raw}, {snap.r2_raw}). O "
        "repouso do gatilho é 0, não o centro do stick: qualquer semeadura por "
        "'centro' em vez de pelo `absinfo.value` do PRÓPRIO eixo trocaria o "
        "defeito do stick por um gatilho meio-apertado sozinho"
    )


def test_gatilho_ja_apertado_no_open_chega_apertado() -> None:
    reader = _reader_aberto_em(_caps_dualsense(l2=200, r2=37))
    snap = reader.snapshot()
    assert (snap.l2_raw, snap.r2_raw) == (200, 37), (
        f"gatilho apertado no instante do open chegou como ({snap.l2_raw}, "
        f"{snap.r2_raw}) em vez de (200, 37): o kernel já tinha o valor no "
        "`absinfo` e o produto o descartou"
    )


def test_gatilho_sintetizado_do_pro_nao_e_afetado() -> None:
    caps = {
        ecodes.EV_KEY: [ecodes.BTN_TL2, ecodes.BTN_TR2],
        ecodes.EV_ABS: [
            (ecodes.ABS_X, _abs_pro(0)),
            (ecodes.ABS_Y, _abs_pro(0)),
            (ecodes.ABS_RX, _abs_pro(0)),
            (ecodes.ABS_RY, _abs_pro(0)),
            (ecodes.ABS_HAT0X, _ABS_HAT),
            (ecodes.ABS_HAT0Y, _ABS_HAT),
        ],
    }
    reader = _reader_aberto_em(caps)
    assert reader._sintetizar_l2 is True
    assert reader.snapshot().l2_raw == 0
    reader._handle_key(ecodes.BTN_TL2, 1, ecodes)
    assert reader.snapshot().l2_raw == 255, (
        "a semeadura pisou na síntese digital do gatilho do Pro: o ZL dele é "
        "botão, não eixo, e sem a síntese o gatilho fica 0 para sempre"
    )


def test_stick_no_minimo_declarado_nao_e_semeado() -> None:
    reader = _reader_aberto_em(_caps_dualsense(lx=0, ly=0, rx=0, ry=0))
    snap = reader.snapshot()
    assert (snap.lx, snap.ly, snap.rx, snap.ry) == (128, 128, 128, 128), (
        f"os sticks foram semeados com ({snap.lx}, {snap.ly}, {snap.rx}, "
        f"{snap.ry}) a partir de um `absinfo.value` igual ao MÍNIMO da faixa — "
        "que é o valor de um nó que ainda não recebeu report nenhum. Publicar "
        "isso é um talo FANTASMA que só some quando quem usa tocar o stick"
    )


def test_gatilho_no_minimo_e_semeado_porque_ali_o_minimo_e_o_repouso() -> None:
    reader = _reader_aberto_em(_caps_dualsense(l2=0))
    assert reader.snapshot().l2_raw == 0


def test_stick_do_pro_no_zero_continua_no_centro() -> None:
    caps = {
        ecodes.EV_KEY: [ecodes.BTN_SOUTH],
        ecodes.EV_ABS: [
            (ecodes.ABS_X, _abs_pro(0)),
            (ecodes.ABS_Y, _abs_pro(0)),
            (ecodes.ABS_RX, _abs_pro(0)),
            (ecodes.ABS_RY, _abs_pro(0)),
        ],
    }
    reader = _reader_aberto_em(caps)
    snap = reader.snapshot()
    assert (snap.lx, snap.ly, snap.rx, snap.ry) == (128, 128, 128, 128)


def test_stick_do_pro_fora_do_centro_chega_convertido() -> None:
    caps = {
        ecodes.EV_KEY: [ecodes.BTN_SOUTH],
        ecodes.EV_ABS: [(ecodes.ABS_Y, _abs_pro(-16384))],
    }
    reader = _reader_aberto_em(caps)
    esperado = normalizar_eixo(-16384, reader._eixos[ecodes.ABS_Y])
    assert reader.snapshot().ly == esperado
    assert esperado != 128, "o caso perdeu a força: -16384 tem de sair do centro"


def test_node_ilegivel_nao_semeia_nada() -> None:
    reader = EvdevReader(device_path=Path("/dev/input/event999"))
    reader._on_device_opened(_DevIlegivel())
    snap = reader.snapshot()
    assert (snap.lx, snap.ly, snap.rx, snap.ry) == (128, 128, 128, 128)
    assert (snap.l2_raw, snap.r2_raw) == (0, 0)


def test_eixo_listado_sem_absinfo_nao_semeia() -> None:
    caps = {ecodes.EV_KEY: [ecodes.BTN_SOUTH], ecodes.EV_ABS: [ecodes.ABS_Y]}
    reader = _reader_aberto_em(caps)
    assert reader.snapshot().ly == 128
    assert posicoes_de_eixo(caps, ecodes.EV_ABS) == {}


def test_o_hat_do_dpad_nao_vira_stick_na_semeadura() -> None:
    reader = _reader_aberto_em(_caps_dualsense())
    assert reader.snapshot().buttons_pressed == frozenset()


def test_a_semeadura_e_refeita_a_cada_reabertura() -> None:
    reader = _reader_aberto_em(_caps_dualsense(ly=124))
    assert reader.snapshot().ly == 124
    reader._reset_on_disconnect()
    reader._on_device_opened(_DevFalso(_caps_dualsense(ly=201)))
    assert reader.snapshot().ly == 201, (
        "a reabertura não releu a posição: o eixo ficaria no valor da conexão "
        "anterior até o controle novo emitir um EV_ABS que pode nunca vir"
    )


def _mk_states(n: int, transport: str = "bt") -> list[ControllerState]:
    return [
        ControllerState(
            battery_pct=80, l2_raw=0, r2_raw=0, connected=True,
            transport=transport,  # type: ignore[arg-type]
        )
        for _ in range(n)
    ]


PRAZO_S = 5.0


async def _esperar(condicao: Callable[[], bool], o_que: str, prazo_s: float = PRAZO_S) -> None:
    limite = time.monotonic() + prazo_s
    while not condicao():
        if time.monotonic() >= limite:
            pytest.fail(f"em {prazo_s:.0f} s não aconteceu: {o_que}")
        await asyncio.sleep(0.01)


@pytest.mark.asyncio
async def test_as_tres_rotas_concordam_depois_da_queda_real(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "perfis"

    def fake_profiles_dir(ensure: bool = False) -> Path:
        if ensure:
            target.mkdir(parents=True, exist_ok=True)
        return target

    monkeypatch.setattr(loader, "profiles_dir", fake_profiles_dir)

    fc = FakeController(transport="bt", states=_mk_states(60, "bt"))
    bus = EventBus()
    store = StateStore()
    daemon = Daemon(
        controller=fc, bus=bus, store=store,
        config=DaemonConfig(
            poll_hz=200,
            ipc_enabled=False, udp_enabled=False, autoswitch_enabled=False,
        ),
    )

    run_task = asyncio.create_task(daemon.run())
    try:
        await _esperar(
            lambda: store.snapshot().controller is not None,
            "o laço de poll publicar um tique com o controle conectado (store.controller)",
        )
        fc.desplugar()
        await _esperar(
            lambda: store.snapshot().controller is None and daemon._last_state is None,
            "o laço de poll publicar a queda (store.controller e _last_state vazios)",
        )
    except BaseException:
        daemon.stop()
        await run_task
        raise

    server = IpcServer(
        controller=fc,
        store=store,
        profile_manager=ProfileManager(controller=fc, store=store),
        socket_path=tmp_path / "hefesto-dualsense4unix.sock",
        daemon=daemon,
    )

    status = await server._handle_daemon_status({})
    state_full = await server._handle_daemon_state_full({})
    controller_list = await server._handle_controller_list({})

    daemon.stop()
    await run_task

    assert status["connected"] is False, "daemon.status"
    assert status["transport"] is None, "daemon.status"
    assert status["battery_pct"] is None, "daemon.status"

    assert state_full["connected"] is False, "daemon.state_full (topo)"
    assert state_full["transport"] is None, "daemon.state_full (topo)"
    assert state_full["battery_pct"] is None, "daemon.state_full (topo)"

    primeira = controller_list["controllers"][0]
    assert primeira["connected"] is False, "controller.list"
    assert primeira["transport"] is None, "controller.list"


_DO_PRODUTO = f"{os.sep}hefesto_dualsense4unix{os.sep}"


@contextlib.contextmanager
def _o_disco_no_laco() -> Iterator[list[str]]:
    import traceback

    laco = threading.get_ident()
    lidas: list[str] = []
    ligado = [True]
    devolver: list[tuple[Any, str, Any]] = []

    def _embrulhar(dono: Any, nome: str) -> None:
        original = getattr(dono, nome)
        devolver.append((dono, nome, original))

        def _embrulhada(*a: Any, **k: Any) -> Any:
            if ligado[0] and threading.get_ident() == laco:
                ligado[0] = False
                try:
                    pilha = [f"{q.filename.rsplit(_DO_PRODUTO, 1)[-1]}:{q.lineno} {q.name}"
                             for q in traceback.extract_stack(limit=40)[:-1]
                             if _DO_PRODUTO in q.filename]
                finally:
                    ligado[0] = True
                if pilha:
                    lidas.append(f"{nome}({a[0] if a else ''}) <- " + " <- ".join(pilha[::-1][:6]))
            return original(*a, **k)

        setattr(dono, nome, _embrulhada)

    for dono, nome in ((builtins, "open"), (io, "open"), (os, "stat"), (os, "scandir"),
                       (os, "listdir"), (os.path, "realpath"), (os, "lstat"), (os, "open"),
                       (os, "readlink"), (os, "access")):
        _embrulhar(dono, nome)
    try:
        yield lidas
    finally:
        ligado[0] = False
        for dono, nome, original in reversed(devolver):
            setattr(dono, nome, original)


_MESA_DO_SOM = {"radio": _SO_RADIO, "mista": ("usb", "bt", "usb", "bt"), "cabo": ("usb",) * 4}


def _com_dois_pontos(uniq: str) -> str:
    return ":".join(uniq[i:i + 2] for i in range(0, 12, 2))


class _AMesaQueToca(_AMesa):
    def speaker_state_for(self, uniq: Any) -> dict[str, Any]:
        return {"volume": 120, "muted": False}


def _o_servico_com_o_som(
    tmp_path: Path, portas: SimpleNamespace, monkeypatch: pytest.MonkeyPatch,
    mesa: str, modo: str,
) -> tuple[IpcServer, Any]:
    from hefesto_dualsense4unix.daemon.subsystems.alto_falante import AltoFalanteSubsystem

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    transportes = _MESA_DO_SOM[mesa]
    quatro = tuple((_com_dois_pontos(u), "radio" if t == "bt" else "cabo")
                   for u, t in zip(_OS_QUATRO, transportes, strict=True))
    monkeypatch.setattr(entrada, "_SYSFS_HIDRAW", str(_forjar_sysfs(tmp_path / "sys", quatro)))
    servidor = _o_servico(tmp_path, portas, transportes)
    controle = _AMesaQueToca(portas.barra, transportes)
    servidor.controller = controle
    daemon = servidor.daemon
    daemon.controller = controle
    backend = "uhid" if modo == "dualsense" else "uinput"
    for jogador in daemon._coop_manager._players.values():
        jogador.vpad.backend = backend
    daemon._gamepad_device.backend = backend
    pasta = loader.profiles_dir(ensure=True)
    for nome, fonte in (("mesa-do-som", "mix"), ("outra-mesa", "sfx")):
        (pasta / f"{nome}.json").write_text(json.dumps({
            "name": nome, "match": {"type": "any"},
            "controllers": {_OS_QUATRO[2]: {"speaker": {"volume": 180, "fonte": fonte}}},
        }), encoding="utf-8")
    daemon.store.set_active_profile("mesa-do-som")
    sub = AltoFalanteSubsystem(daemon=daemon, gerenciador=SimpleNamespace(nos={}))
    sub._store = daemon.store
    sub._backend = controle
    sub.governador = _o_governador_sem_kernel(sub)
    daemon._alto_falante_subsystem = sub
    monkeypatch.setattr(af, "_DIZEDOR_DA_FONTE", sub._fonte_do_controle)
    return servidor, sub


def _o_governador_sem_kernel(sub: Any) -> Any:
    from hefesto_dualsense4unix.daemon.subsystems.governador_do_radio import GovernadorDoRadio

    governador = GovernadorDoRadio(
        medidor=SimpleNamespace(amostrar=dict), adaptador_de=lambda _u: "",
        registrar=lambda *_a, **_k: None, ler_o_diario=list, nomear=str,
        controles_no_radio=sub.controles_no_radio, periodo_s=0.0)
    governador._ligado = True
    return governador


def _fontes_do_estado(estado: dict[str, Any]) -> dict[str, Any]:
    return {str(c.get("uniq")): (c.get("speaker") or {}).get("fonte")
            for c in estado.get("controllers") or []}


@pytest.mark.parametrize("modo", ["dualsense", "xbox"])
@pytest.mark.parametrize("mesa", sorted(_MESA_DO_SOM))
async def test_as_perguntas_guardadas_nao_leem_o_disco_no_laco(
    tmp_path: Path, portas: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, mesa: str,
    modo: str,
) -> None:
    servidor, sub = _o_servico_com_o_som(tmp_path, portas, monkeypatch, mesa, modo)
    await asyncio.to_thread(sub.retratar)
    no_laco: list[bool] = []
    sub.governador._amostra, sub.governador._medidor = None, SimpleNamespace(
        amostrar=lambda: no_laco.append(escrita_inteira.no_fio_do_laco()) or {})
    monotonico, relogio, passou = time.monotonic, time.time, [0.0]
    monkeypatch.setattr(time, "monotonic", lambda: monotonico() + passou[0])
    monkeypatch.setattr(time, "time", lambda: relogio() + passou[0])
    marca = ih.le_so_do_guardado.set(True)
    try:
        await servidor._handle_daemon_state_full({})
        await servidor._handle_controller_list({})
        with _o_disco_no_laco() as lidas:
            for _ in range(10):
                passou[0] += 120.0
                estado = await servidor._handle_daemon_state_full({})
                await servidor._handle_controller_list({})
            assert await _aguardar_condicao(lambda: bool(no_laco) and not sub.governador._medindo_fora)
            await servidor._handle_daemon_state_full({})
            assert await _aguardar_condicao(lambda: len(no_laco) > 1), "a amostra vencida não se mediu de novo"
    finally:
        ih.le_so_do_guardado.reset(marca)
    assert not lidas, "a pergunta guardada leu o disco no laço:\n" + "\n".join(
        dict.fromkeys(lidas))
    assert no_laco and not any(no_laco), f"o ar do adaptador foi medido no laço {sum(no_laco)} vez(es)"
    assert servidor._insumos_do_orcamento[1]["ar"] == {}, "a amostra guardada não chegou à pergunta"
    assert _fontes_do_estado(estado).get(_OS_QUATRO[2]) == "mix", estado.get("controllers")



async def _a_fonte_que_a_tela_le(servidor: IpcServer) -> Any:
    marca = ih.le_so_do_guardado.set(True)
    try:
        estado = await servidor._handle_daemon_state_full({})
    finally:
        ih.le_so_do_guardado.reset(marca)
    return _fontes_do_estado(estado).get(_OS_QUATRO[2])


def _a_volta_dorme(sub: Any) -> None:
    sub._acordar.clear()
    sub._volta_pedida = False


def _uma_volta_sem_reconciliar(sub: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sub, "_pela_rede", True)
    monkeypatch.setattr(sub, "_assinatura", ("a mesa parada",))
    monkeypatch.setattr(sub, "_assinatura_da_volta", lambda _g: ("a mesa parada",))
    monkeypatch.setattr(sub, "_esperar_a_mesa_do_som", lambda _g: True)
    type(sub)._loop(sub)


async def _subir_sem_as_threads(sub: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    for nome in ("_loop", "_ouvir_o_retrato", "_vigiar_em_laco"):
        monkeypatch.setattr(sub, nome, lambda: None)
    daemon = sub._daemon
    await sub.start(SimpleNamespace(controller=sub._backend, store=daemon.store))


@pytest.mark.parametrize("modo", ["dualsense", "xbox"])
@pytest.mark.parametrize("mesa", sorted(_MESA_DO_SOM))
async def test_a_troca_e_a_regravacao_do_perfil_acordam_o_retrato_que_a_tela_le(
    tmp_path: Path, portas: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, mesa: str,
    modo: str,
) -> None:
    servidor, sub = _o_servico_com_o_som(tmp_path, portas, monkeypatch, mesa, modo)
    await _subir_sem_as_threads(sub, monkeypatch)
    try:
        await asyncio.to_thread(sub.retratar)
        assert await _a_fonte_que_a_tela_le(servidor) == "mix"

        _a_volta_dorme(sub)
        servidor.daemon.store.set_active_profile("outra-mesa")
        assert sub._volta_pedida and sub._acordar.is_set(), "a troca do perfil não acordou a volta"
        assert await _a_fonte_que_a_tela_le(servidor) == "mix"
        await asyncio.to_thread(_uma_volta_sem_reconciliar, sub, monkeypatch)
        assert await _a_fonte_que_a_tela_le(servidor) == "sfx", "a volta acordada não refez o retrato"

        arquivo = loader.profiles_dir() / "outra-mesa.json"
        regravado = json.loads(arquivo.read_text(encoding="utf-8"))
        regravado["controllers"][_OS_QUATRO[2]]["speaker"]["fonte"] = "mix"
        arquivo.write_text(json.dumps(regravado), encoding="utf-8")
        carimbo = arquivo.stat().st_mtime_ns + 10**9
        os.utime(arquivo, ns=(carimbo, carimbo))
        _a_volta_dorme(sub)
        monkeypatch.setattr(servidor, "profile_manager", SimpleNamespace(
            reaplicar=lambda nome, **_k: SimpleNamespace(name=nome)))
        await servidor._handle_profile_reaplicar({"name": "outra-mesa"})
        assert sub._volta_pedida and sub._acordar.is_set(), "regravar o perfil não acordou a volta"
        assert await _a_fonte_que_a_tela_le(servidor) == "sfx"
        await asyncio.to_thread(_uma_volta_sem_reconciliar, sub, monkeypatch)
        assert await _a_fonte_que_a_tela_le(servidor) == "mix", "a volta não leu o perfil regravado"
    finally:
        await sub.stop()
    avisos = getattr(servidor.daemon, "_avisos_do_tique", {})
    assert "alto_falante.perfil" not in avisos, "o stop deixou o aviso do perfil de pé"


@pytest.mark.parametrize("cauda_s", [0.0, 0.06], ids=["sem-cauda", "com-cauda-lenta-no-disco"])
async def test_a_volta_lenta_diz_no_diario_a_cadeia_do_produto_que_a_prendeu(
    tmp_path: Path, portas: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, cauda_s: float,
) -> None:
    from hefesto_dualsense4unix.daemon.subsystems import alto_falante as sub_alto_falante
    from hefesto_dualsense4unix.profiles import loader as o_loader

    _servidor, sub = _o_servico_com_o_som(tmp_path, portas, monkeypatch, "mista", "dualsense")

    def _o_disco_que_prende(_nome: str) -> Any:
        time.sleep(0.25)
        return None

    ler_o_cru = o_loader._ler_o_cru

    def _a_cauda_no_disco(caminho: Path) -> dict[str, Any]:
        time.sleep(cauda_s)
        return ler_o_cru(caminho)

    monkeypatch.setattr(sub_alto_falante, "_carimbo_do_perfil", _o_disco_que_prende)
    monkeypatch.setattr(o_loader, "_ler_o_cru", _a_cauda_no_disco)
    ditos: list[dict[str, Any]] = []
    vigia = VigiaDoLaco(limite_s=5.0, passo_s=0.02, volta_s=0.05, saida=io.StringIO(),
                        conta=dict, avisar=lambda evento, **c: ditos.append({"evento": evento, **c}))
    vigia.ligar()
    try:
        await asyncio.sleep(0.1)
        sub._fonte_do_controle(_OS_QUATRO[2])
        await asyncio.sleep(0.3)
    finally:
        vigia.desligar()
    lentas = [d for d in ditos if d["evento"] == "laco_lento" and d["ms"] >= 200]
    assert lentas, ditos
    cadeia = str(lentas[0].get("cadeia", ""))
    assert "_fontes_do_perfil" in cadeia and "_fonte_do_controle" in cadeia, lentas[0]
    assert cadeia.index("_fontes_do_perfil") < cadeia.index("_fonte_do_controle"), cadeia


def _fios_do_processo() -> dict[int, str]:
    fios: dict[int, str] = {}
    for pasta in Path("/proc/self/task").iterdir():
        with contextlib.suppress(OSError, ValueError):
            fios[int(pasta.name)] = (pasta / "comm").read_text(encoding="utf-8").strip()
    return fios


def _os_fios_novos_do_servico_em_repouso(
    monkeypatch: pytest.MonkeyPatch, mesa_s3: dict[str, Any],
) -> list[str]:

    criados: list[Daemon] = []

    class _DaemonGuardado(Daemon):
        def __init__(self, **kw: Any) -> None:
            super().__init__(**kw)
            criados.append(self)

    monkeypatch.setattr(migrate_legacy_paths, "migrate_legacy_paths", lambda: None)
    monkeypatch.setattr(single_instance, "acquire_or_takeover", lambda nome: None)
    monkeypatch.setattr(daemon_main, "build_controller",
                        lambda: FakeController(transport="usb", states=[_state()]))
    monkeypatch.setattr(daemon_main, "montar_a_configuracao", lambda poll_hz=None: _config())
    monkeypatch.setattr(daemon_main, "Daemon", _DaemonGuardado)
    antes = set(_fios_do_processo())
    novos: list[str] = []

    async def _medir_em_repouso(corrotina: Any) -> None:
        tarefa = asyncio.ensure_future(corrotina)
        try:
            for _ in range(800):
                daemon = criados[0] if criados else None
                sub = getattr(daemon, "_alto_falante_subsystem", None)
                ger = getattr(sub, "_gerenciador", None)
                if (daemon is not None and daemon.store.counter("poll.tick") >= 1
                        and ger is not None and len(ger.nos) >= len(mesa_s3["quatro"])):
                    break
                await asyncio.sleep(0.01)
            await asyncio.sleep(0.5)
            novos.extend(n for tid, n in _fios_do_processo().items() if tid not in antes)
        finally:
            criados[0].stop()
            await asyncio.wait_for(tarefa, timeout=10.0)

    monkeypatch.setattr(vl, "vigiado", _medir_em_repouso)
    instalado = nome_do_fio._original is not None
    try:
        assert daemon_main.run_daemon() == 0
    finally:
        if not instalado:
            nome_do_fio.desinstalar()
    return novos



TETO_DE_FIOS = "D-2112-O-SERVICO-PARADO-TEM-TETO-DE-FIOS-QUE-NAO-SEGUE-OS-NUCLEOS"
TETO_SEM_RESPOSTA = "D-2112-SEM-A-LISTA-DE-CONTROLES-O-DOCTOR-JULGA-OS-FIOS-PARA-QUATRO"


def test_os_fios_do_servico_em_repouso_tem_dono_e_cabem_no_teto_fixo(
    monkeypatch: pytest.MonkeyPatch, mesa_s3: dict[str, Any],
) -> None:
    assert TETO_DE_FIOS
    processo = Path("/proc/self/comm").read_text(encoding="utf-8").strip()
    novos = _os_fios_novos_do_servico_em_repouso(monkeypatch, mesa_s3)
    sem_nome = [n for n in novos if n == processo]
    sem_dono = sorted({n for n in novos if n != processo and lc.dono_do_fio(n) is None})
    assert not sem_nome, f"{len(sem_nome)} fios novos sem nome no serviço"
    assert not sem_dono, f"fios sem dono na tabela: {sem_dono}"
    fixos = [n for n in novos if lc.dono_do_fio(n) in lc.FIOS_FIXOS_DO_SERVICO]
    teto = lc.TETO_DE_FIOS_EM_REPOUSO
    assert len(fixos) <= teto.fixos - lc.FIO_PRINCIPAL, (len(fixos), sorted(fixos))
    assert any(n.startswith("hefesto-laco") for n in novos), sorted(novos)


def test_todo_fio_com_nome_na_arvore_do_servico_tem_dono_na_tabela() -> None:
    raiz, cegos, sem_dono = Path(lc.__file__).parents[1], {}, set()
    for arquivo in sorted(raiz.rglob("*.py")):
        if arquivo.relative_to(raiz).parts[0] in ("app", "interface", "broker"):
            continue
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        textos = {a.targets[0].id: a.value.value for a in ast.walk(arvore) if isinstance(a, ast.Assign)
                  and isinstance(a.targets[0], ast.Name) and isinstance(a.value, ast.Constant)}
        guardados = {id(a.value): ast.unparse(a.targets[0]) for a in ast.walk(arvore)
                     if isinstance(a, ast.Assign)}
        depois = [(ast.unparse(a.targets[0].value), a.lineno, a.value) for a in ast.walk(arvore)
                  if isinstance(a, ast.Assign) and isinstance(a.targets[0], ast.Attribute)
                  and a.targets[0].attr == "name"]
        for no in ast.walk(arvore):
            if not (isinstance(no, ast.Call) and ast.unparse(no.func).rpartition(".")[2] in ("Thread", "Timer")):
                continue
            nome = next((k.value for k in no.keywords if k.arg == "name"), None) or min(
                ((linha, valor) for alvo, linha, valor in depois
                 if alvo == guardados.get(id(no)) and linha > no.lineno), default=(0, None))[1]
            nome = nome.args[0] if isinstance(nome, ast.Call) and nome.args else nome
            nome = nome.values[0] if isinstance(nome, ast.JoinedStr) and nome.values else nome
            nome = ast.Constant(textos.get(getattr(nome, "attr", getattr(nome, "id", None)))) if (
                isinstance(nome, (ast.Name, ast.Attribute))) else nome
            texto = getattr(nome, "value", None)
            if not isinstance(texto, str) or texto.rstrip("-") in ("", "hefesto"):
                cegos[arquivo.name] = cegos.get(arquivo.name, 0) + 1
            elif lc.dono_do_fio(nome_do_fio.nome_curto(texto).decode("utf-8")) is None:
                sem_dono.add(f"{arquivo.name}:{no.lineno} {texto}")
    assert not sem_dono, sorted(sem_dono)
    assert cegos == {"backend_pydualsense.py": 2, "endpoint_de_haptica.py": 3, "entrada_a_entrada.py": 1,
                     "evdev_reader.py": 1, "fora_do_servico.py": 1, "manager.py": 1, "transiente_do_jogo.py": 2}, cegos


class _ODiarioQueRepete:
    def __init__(self) -> None:
        self.linhas: list[tuple[str, int]] = []
        self.preso: threading.Event | None = None
        self.escrevendo = threading.Event()
        self.falha: Exception | None = None
        self.antes = set(threading.enumerate())
        self.agregado = lg.AgregadoDoDiario(eventos={"repetida": ("n",)})
        self.agregado.diario = SimpleNamespace(info=self._escrever)

    def _escrever(self, _evento: str, **campos: Any) -> None:
        self.escrevendo.set()
        if self.preso is not None:
            assert self.preso.wait(10.0)
        falha, self.falha = self.falha, None
        if falha is not None:
            raise falha
        self.linhas.append((campos["n"], campos["vezes"]))

    def repete(self, n: str, vezes: int = 3, janela_s: float = 60.0) -> None:
        self.agregado.janela_s = janela_s
        for volta in range(vezes + 1):
            passou = True
            try:
                self.agregado(None, "info", {"event": "repetida", "n": n})
            except structlog.DropEvent:
                passou = False
            assert passou is (volta == 0)

    def fios(self) -> list[str]:
        return [f.name for f in threading.enumerate() if f not in self.antes]

    def espera(self, quantas: int) -> list[tuple[str, int]]:
        limite = time.monotonic() + 10.0
        while len(self.linhas) < quantas and time.monotonic() < limite:
            time.sleep(0.005)
        return self.linhas


def test_dez_linhas_repetidas_do_diario_dormem_num_fio_so_e_cada_uma_fecha_no_seu_prazo() -> None:
    diario = _ODiarioQueRepete()
    diario.repete("longa")
    for n in range(9):
        diario.repete(f"curta-{n}", vezes=n + 1, janela_s=0.2)
    assert diario.fios() == ["agregado-do-diario"]
    assert diario.espera(9) == [(f"curta-{n}", n + 1) for n in range(9)]
    assert diario.fios() == ["agregado-do-diario"]
    diario.agregado.fechar_tudo()
    assert diario.linhas[9:] == [("longa", 3)]


def test_a_linha_que_falha_no_diario_nao_derruba_o_fio_das_outras(
    capsys: pytest.CaptureFixture[str],
) -> None:
    diario = _ODiarioQueRepete()
    diario.falha = RuntimeError("o diário recusou")
    diario.repete("recusada", janela_s=0.05)
    diario.repete("seguinte", janela_s=0.2)
    assert diario.espera(1) == [("seguinte", 3)]
    assert "o diário recusou" in capsys.readouterr().err


def test_a_saida_espera_a_linha_que_o_fio_do_diario_ja_tirou_da_fila() -> None:
    diario = _ODiarioQueRepete()
    diario.preso = threading.Event()
    diario.repete("na mão do fio", janela_s=0.01)
    assert diario.escrevendo.wait(10.0)
    threading.Timer(0.3, diario.preso.set).start()
    diario.agregado.fechar_tudo()
    assert diario.linhas == [("na mão do fio", 3)]
    for _ in range(2):
        assert diario.agregado(None, "info", {"event": "repetida", "n": "x"})["n"] == "x"


_A_SAIDA_COM_LINHA_REPETIDA = """
from hefesto_dualsense4unix.utils.logging_config import get_logger
for volta in range(6):
    get_logger("regua").warning("udp_oversize", volta=volta)
"""


def test_o_processo_sai_na_hora_e_a_conta_das_repetidas_chega_ao_diario() -> None:
    fonte = str(Path(hefesto_dualsense4unix.__file__).parents[1])
    comeco = time.monotonic()
    feito = subprocess.run([sys.executable, "-c", _A_SAIDA_COM_LINHA_REPETIDA],
                           env={**os.environ, "PYTHONPATH": fonte}, capture_output=True,
                           text=True, timeout=50, check=True)
    assert time.monotonic() - comeco < lg.JANELA_DO_AGREGADO_S / 2
    linhas = [linha for linha in feito.stderr.splitlines() if "udp_oversize" in linha]
    assert len(linhas) == 2 and "vezes=5" in linhas[1] and "volta=5" in linhas[1], feito.stderr


def test_cada_controle_soma_os_mesmos_fios_em_todo_modo_e_transporte() -> None:
    from hefesto_dualsense4unix.core.evdev_reader import MotionSensorReader, TouchpadReader

    def _dono(nome: str) -> Any:
        return lc.dono_do_fio(nome_do_fio.nome_curto(nome).decode("utf-8"))

    assert _dono("hefesto-uhid-p1") is _dono("hefesto-ff-xbox360") is _dono("hefesto-pad-usb-p3")
    assert _dono("som-caixa-a0fa01") is _dono("som-radio-aa:bb:c")
    assert _dono("hefesto-report-hidraw7") in lc.FIOS_DE_CADA_CONTROLE
    assert _dono("hefesto-btmic-sup") in lc.FIOS_FIXOS_DO_SERVICO
    assert _dono("hefesto-btmic-APARELHO1") in lc.FIOS_DE_CADA_CONTROLE
    for fios in (*lc.FIOS_FIXOS_DO_SERVICO, *lc.FIOS_DE_CADA_CONTROLE):
        for prefixo in fios.prefixos:
            assert len(prefixo.encode("utf-8")) <= nome_do_fio.BYTES_DO_NOME, prefixo
    leitores = {c.__name__: _dono(c._THREAD_NAME) for c in (MotionSensorReader, TouchpadReader)}
    assert leitores["MotionSensorReader"] is not _dono("hefesto-motion-p1"), "dois fios, um nome"
    assert leitores["MotionSensorReader"] in lc.FIOS_DE_PASSAGEM
    toque, receptores = leitores["TouchpadReader"], _dono("receptores-2-4g")
    assert toque in lc.FIOS_FIXOS_DO_SERVICO and toque.quantos == 1, toque
    assert receptores in lc.FIOS_DE_PASSAGEM and receptores.quantos == 0, receptores
    assert _dono("hefesto-ouvido-haptica") is _dono("hefesto-btmic-APARELHO1")
    teto = lc.TETO_DE_FIOS_EM_REPOUSO
    assert teto.para(4) - teto.para(3) == teto.para(1) - teto.para(0) == teto.por_controle


_OS_FIOS_DO_CALCULO = """
import os, sys
nucleos = {"todos": set(range(os.cpu_count() or 1)), "um": {sorted(os.sched_getaffinity(0))[0]}}
os.sched_setaffinity(0, nucleos[sys.argv[1]])
import hefesto_dualsense4unix
import numpy
print(len(os.listdir("/proc/self/task")))
"""


def _ambiente_sem_o_fio_do_calculo() -> dict[str, str]:

    fora = (*pacote.FIOS_DO_CALCULO, pacote.MARCA_DOS_FIOS_DO_CALCULO)
    return {k: v for k, v in os.environ.items() if k not in fora}


@pytest.mark.skipif((os.cpu_count() or 1) < 2, reason="com um núcleo o OpenBLAS não abre fio")
def test_o_pacote_poe_o_calculo_num_fio_so_em_qualquer_numero_de_nucleos() -> None:
    pytest.importorskip("numpy")
    fonte = str(Path(hefesto_dualsense4unix.__file__).parents[1])
    env = {**_ambiente_sem_o_fio_do_calculo(), "PYTHONPATH": fonte}

    def _fios(nucleos: str) -> int:
        feito = subprocess.run([sys.executable, "-c", _OS_FIOS_DO_CALCULO, nucleos], env=env,
                               capture_output=True, text=True, timeout=60, check=True)
        return int(feito.stdout.strip())

    assert _fios("todos") == _fios("um") == 1


@pytest.mark.parametrize("de_quem_chamou", [None, "3"])
def test_o_filho_do_ambiente_limpo_nao_herda_o_fio_que_o_pacote_pos(
    de_quem_chamou: str | None,
) -> None:

    chamador = _ambiente_sem_o_fio_do_calculo()
    if de_quem_chamou is not None:
        chamador["OPENBLAS_NUM_THREADS"] = de_quem_chamou
    postas = pacote.um_fio_no_calculo(chamador)
    assert chamador["OPENBLAS_NUM_THREADS"] == (de_quem_chamou or "1")
    ler = "import os, sys; print(repr([os.environ.get(n) for n in sys.argv[1:]]))"
    marca = pacote.MARCA_DOS_FIOS_DO_CALCULO
    feito = subprocess.run(
        [sys.executable, "-c", ler, "OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", marca],
        env=pacote.ambiente_limpo(chamador), capture_output=True, text=True, timeout=30, check=True)
    assert feito.stdout.strip() == repr([de_quem_chamou, None, None]), postas


async def test_o_executor_do_laco_cheio_faz_a_chamada_esperar_e_diz_quem_ocupa() -> None:
    laco = asyncio.get_running_loop()
    executor = lc.ExecutorDoLaco(vagas=2)
    anterior = getattr(laco, "_default_executor", None)
    laco.set_default_executor(executor)
    solta = threading.Event()

    def _presa() -> None:
        solta.wait(5)

    def _a_mais() -> str:
        return "feita"

    try:
        with capture_logs() as ditos:
            presas = [asyncio.ensure_future(asyncio.to_thread(_presa)) for _ in range(2)]
            await asyncio.sleep(0.05)
            a_mais = asyncio.ensure_future(asyncio.to_thread(_a_mais))
            await asyncio.sleep(0.2)
            assert not a_mais.done(), "a chamada a mais não esperou vaga"
            solta.set()
            assert await a_mais == "feita"
            await asyncio.gather(*presas)
    finally:
        solta.set()
        lc._devolver_o_executor(laco, executor, anterior)
    cheios = [d for d in ditos if d.get("event") == "executor_do_laco_cheio"]
    assert len(cheios) == 1, ditos
    assert cheios[0]["esperou"].endswith("_a_mais") and cheios[0]["ms"] >= 100, cheios
    assert [o.rsplit(".", 1)[-1] for o in cheios[0]["ocupado_por"]] == ["_presa"], cheios
    assert getattr(laco, "_default_executor", None) is anterior


def _os_fios_no_teto(pid: int, controles: int) -> list[Any]:
    custos = [nome_do_fio.CustoDoFio(pid, "hefesto-dualsen", 0.0, 0.0)]
    for n, fios in enumerate((*lc.FIOS_FIXOS_DO_SERVICO, *lc.FIOS_DE_CADA_CONTROLE)):
        vezes = fios.quantos * (controles if fios in lc.FIOS_DE_CADA_CONTROLE else 1)
        custos.extend(nome_do_fio.CustoDoFio(pid + 1000 * (n + 1) + i, f"{fios.prefixos[0]}{i}",
                                             0.0, 0.0) for i in range(vezes))
    return custos


def test_o_doctor_avisa_os_fios_acima_do_teto_e_nomeia_os_que_cresceram(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert TETO_SEM_RESPOSTA
    pid = 4242
    no_teto = _os_fios_no_teto(pid, 2)
    assert len(no_teto) == lc.TETO_DE_FIOS_EM_REPOUSO.para(2)
    com_o_blas = [*no_teto, *(nome_do_fio.CustoDoFio(pid + 90 + i, "hefesto-dualsen", 0.0, 0.0)
                              for i in range(15)),
                  *(nome_do_fio.CustoDoFio(pid + 200 + i, f"asyncio_{i}", 0.0, 0.0)
                    for i in range(20))]
    lido: dict[str, list[Any]] = {}
    monkeypatch.setattr(nome_do_fio, "custo_dos_fios", lambda _pid, _janela: lido["agora"])

    def _linha(custos: list[Any], controles: int | None) -> tuple[str, str]:
        lido["agora"] = custos
        return cmd_doctor._linhas_dos_fios(pid, 1.0, controles=controles)[1]

    assert _linha(no_teto, 2)[0] == "[INFO]"
    marca, texto = _linha(com_o_blas, 2)
    assert marca == "[WARN]", texto
    assert "sem nome (15)" in texto and "sem dono asyncio_ (20)" in texto, texto
    assert cmd_doctor._linhas_dos_fios(pid, 1.0)[2] == ("[WARN]", "fios sem dono na tabela: asyncio_")
    um_a_mais = [*no_teto, nome_do_fio.CustoDoFio(pid + 999_999, "hefesto-report-", 0.0, 0.0)]
    marca, texto = _linha(um_a_mais, 2)
    assert marca == "[WARN]" and "hefesto-report- (3 de 2)" in texto, texto
    assert _linha(um_a_mais, None)[0] == "[INFO]"
    assert "até 4 controles" in _linha(um_a_mais, None)[1]


def test_o_doctor_julga_os_fios_pelos_controles_ligados_que_o_servico_lista(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.cli import ipc_client

    assert TETO_SEM_RESPOSTA
    pid = 4242
    um_a_mais = [*_os_fios_no_teto(pid, 2),
                 nome_do_fio.CustoDoFio(pid + 999_999, "hefesto-report-", 0.0, 0.0)]
    monkeypatch.setattr(nome_do_fio, "custo_dos_fios", lambda _pid, _janela: um_a_mais)
    monkeypatch.setattr(cmd_doctor, "_pid_do_servico", lambda: pid)
    blocos: list[list[tuple[str, str]]] = []
    monkeypatch.setattr(cmd_doctor, "_bloco", lambda _titulo, linhas, **_k: blocos.append(linhas))
    listados = [{"index": 0, "connected": True, "transport": "usb"},
                {"index": 1, "connected": False, "transport": None},
                {"index": 2, "connected": True, "transport": "bt"}]
    perguntas: list[str] = []

    class _Cliente:
        async def __aenter__(self) -> Any:
            return self

        async def __aexit__(self, *_a: Any) -> None:
            return None

        async def call(self, metodo: str, *_a: Any, **_k: Any) -> dict[str, Any]:
            perguntas.append(metodo)
            return {"controllers": listados}

    monkeypatch.setattr(ipc_client.IpcClient, "connect", lambda *_a, **_k: _Cliente())
    assert cmd_doctor._print_bloco_fios() > 0
    assert perguntas == ["controller.list"]
    marca, texto = blocos[-1][1]
    assert marca == "[WARN]" and "para 2 controles" in texto, texto

    def _recusar(*_a: Any, **_k: Any) -> Any:
        raise ConnectionRefusedError("sem serviço")

    monkeypatch.setattr(ipc_client.IpcClient, "connect", _recusar)
    cmd_doctor._print_bloco_fios()
    assert blocos[-1][1] == ("[INFO]", (
        f"fios do serviço: {len(um_a_mais)} no teto de "
        f"{lc.TETO_DE_FIOS_EM_REPOUSO.para(4)} para até 4 controles"))


def _o_systemd_de_mentira(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, relogio: _Relogio,
                          ao_pronto: Callable[[], None] = lambda: None) -> tuple[Any, list[Any]]:
    alvo = str(tmp_path / "notify")
    ouvido = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    ouvido.bind(alvo)
    ouvido.setblocking(False)
    monkeypatch.delenv("NOTIFY_SOCKET", raising=False)
    monkeypatch.setattr(sd_notify, "_guardadas", {"NOTIFY_SOCKET": alvo})
    monkeypatch.setattr(sd_notify, "_estado", {"parando": False})
    monkeypatch.setattr(sd_notify, "_fase_aberta", [])
    monkeypatch.setattr(sd_notify, "_relogio", relogio)
    real, ditas = sd_notify.notificar, []

    def _notificar(mensagem: str) -> bool:
        ditas.append((relogio.agora, mensagem))
        feito = real(mensagem)
        if mensagem == "READY=1":
            ao_pronto()
        return feito

    monkeypatch.setattr(sd_notify, "notificar", _notificar)
    return ouvido, ditas


def _o_prazo_do_systemd(ditas: list[Any], partida_s: float = 30.0) -> float | None:
    limite = partida_s
    for quando, mensagem in ditas:
        if quando > limite:
            return limite
        if mensagem.startswith("EXTEND_TIMEOUT_USEC="):
            limite = max(limite, quando + int(mensagem.split("=", 1)[1]) / 1e6)
        if mensagem == "READY=1":
            return None
    return limite


def test_a_partida_com_o_disco_frio_estende_o_prazo_a_cada_fase_e_nao_cai(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    from hefesto_dualsense4unix.daemon.subsystems import ipc as sub_ipc

    relogio, criados = _Relogio(), []
    relogio.agora = 0.0

    class _DaemonGuardado(Daemon):
        def __init__(self, **kw: Any) -> None:
            super().__init__(**kw)
            criados.append(self)

    ouvido, ditas = _o_systemd_de_mentira(monkeypatch, tmp_path, relogio, lambda: criados[0].stop())

    def _demora(s: float, feito: Callable[..., Any] = lambda *_a: None) -> Callable[..., Any]:
        def _lenta(*a: Any) -> Any:
            relogio.agora += s
            return feito(*a)
        return _lenta

    ipc_de_verdade = sub_ipc.start_ipc
    import_de_verdade, frio = builtins.__import__, []

    def _conexao_fria(nome: str, *a: Any, **kw: Any) -> Any:
        if nome == "hefesto_dualsense4unix.daemon.connection" and not frio and criados:
            frio.append(nome)
            relogio.agora += 3
        return import_de_verdade(nome, *a, **kw)

    async def _ipc_lento(daemon: Any) -> None:
        relogio.agora += 6
        await ipc_de_verdade(daemon)

    def _com_ipc(poll_hz: int | None = None) -> DaemonConfig:
        config = _config()
        config.ipc_enabled = True
        return config

    async def _com_prazo(corrotina: Any) -> None:
        await asyncio.wait_for(corrotina, timeout=20.0)

    for dono, nome, troca in (
        (migrate_legacy_paths, "migrate_legacy_paths", _demora(4)),
        (single_instance, "acquire_or_takeover", lambda _nome: None),
        (lc, "_importar_o_que_a_subida_usa", _demora(9)),
        (loader, "o_perfil_de_fora_do_jogo", _demora(11)),
        (a_acl_do_login, "esperar_a_acl_do_login", _demora(8, lambda *_a: True)),
        (sub_ipc, "start_ipc", _ipc_lento),
        (daemon_main, "build_controller", lambda: FakeController(transport="usb")),
        (daemon_main, "montar_a_configuracao", _com_ipc),
        (daemon_main, "Daemon", _DaemonGuardado),
        (daemon_main, "configure_logging", lambda: None),
        (vl, "vigiado", _com_prazo),
        (builtins, "__import__", _conexao_fria),
    ):
        monkeypatch.setattr(dono, nome, troca)
    sd_notify.abrir_a_fase("imports")
    relogio.agora += 12
    instalado = nome_do_fio._original is not None
    try:
        with capture_logs() as linhas:
            assert daemon_main.run_daemon() == 0
    finally:
        if not instalado:
            nome_do_fio.desinstalar()
    fases = [(x["nome"], x["ms"]) for x in linhas if x["event"] == "partida_fase"]
    assert fases == [("imports", 12000), ("a_casa", 4000), ("imports_da_subida", 12000),
                     ("perfis_e_estado", 11000), ("acl", 8000), ("ipc", 6000)], fases
    pronto_em = next(q for q, m in ditas if m == "READY=1")
    assert frio and pronto_em == 53 and _o_prazo_do_systemd(ditas) is None, ditas
    assert [m for _q, m in ditas if m.startswith("EXTEND")] == [
        f"EXTEND_TIMEOUT_USEC={int((sd_notify.PRAZOS_DAS_FASES[n] + sd_notify.FOLGA_DA_FASE_S) * 1e6)}"
        for n, _ms in fases]
    ouvidas = []
    with contextlib.suppress(BlockingIOError):
        while True:
            ouvidas.append(ouvido.recv(256).decode())
    ouvido.close()
    assert ouvidas == [m for _q, m in ditas], ouvidas


def test_a_fase_que_trava_estoura_no_prazo_dela_e_nao_antes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    relogio = _Relogio()
    relogio.agora = 0.0
    ouvido, ditas = _o_systemd_de_mentira(monkeypatch, tmp_path, relogio)
    ouvido.close()
    sd_notify.abrir_a_fase("imports")
    relogio.agora += 12
    sd_notify.abrir_a_fase("perfis_e_estado")
    relogio.agora += 1000
    ditas.append((relogio.agora, "READY=1"))
    fase = sd_notify.PRAZOS_DAS_FASES["perfis_e_estado"] + sd_notify.FOLGA_DA_FASE_S
    assert _o_prazo_do_systemd(ditas) == 12 + fase


def test_sem_o_soquete_a_fase_so_mede_e_diz(monkeypatch: pytest.MonkeyPatch) -> None:
    def _sem_soquete(*_a: Any) -> Any:
        raise AssertionError("a fase abriu soquete sem NOTIFY_SOCKET")

    relogio = _Relogio()
    monkeypatch.delenv("NOTIFY_SOCKET", raising=False)
    monkeypatch.setattr(sd_notify, "_guardadas", {})
    monkeypatch.setattr(sd_notify, "_fase_aberta", [])
    monkeypatch.setattr(sd_notify, "_relogio", relogio)
    monkeypatch.setattr(sd_notify, "socket", SimpleNamespace(
        socket=_sem_soquete, AF_UNIX=socket.AF_UNIX, SOCK_DGRAM=socket.SOCK_DGRAM))
    with capture_logs() as linhas, sd_notify.fase("acl"):
        relogio.agora += 2.5
    assert [(x["nome"], x["ms"]) for x in linhas if x["event"] == "partida_fase"] == [("acl", 2500)]


_A_PRIMEIRA_FASE = """
import importlib.abc, os, socket, sys
ouvido = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
ouvido.bind(sys.argv[1])
ouvido.setblocking(False)
os.environ["NOTIFY_SOCKET"] = sys.argv[1]
visto = []
class _Olho(importlib.abc.MetaPathFinder):
    def find_spec(self, nome, *_a):
        if nome == "typer" and not visto:
            try:
                visto.append(ouvido.recv(256).decode())
            except BlockingIOError:
                visto.append("nada")
sys.meta_path.insert(0, _Olho())
import hefesto_dualsense4unix
antes = set(sys.modules)
from hefesto_dualsense4unix.utils import sd_notify
print(sorted(m for m in set(sys.modules) - antes if m.startswith("hefesto")))
sys.argv = ["hefesto-dualsense4unix", "daemon", "start", "--foreground"]
import hefesto_dualsense4unix.cli.app
print(visto, "NOTIFY_SOCKET" in os.environ)
"""


def test_a_primeira_fase_avisa_antes_de_importar_o_typer_e_o_sd_notify_nao_puxa_o_pacote(
    tmp_path: Path,
) -> None:
    fonte = str(Path(hefesto_dualsense4unix.__file__).parents[1])
    feito = subprocess.run([sys.executable, "-c", _A_PRIMEIRA_FASE, str(tmp_path / "n")],
                           env={**os.environ, "PYTHONPATH": fonte}, capture_output=True,
                           text=True, timeout=60, check=True)
    puxados, visto = feito.stdout.splitlines()
    assert puxados == "['hefesto_dualsense4unix.utils', 'hefesto_dualsense4unix.utils.sd_notify']"
    prazo = int((sd_notify.PRAZOS_DAS_FASES["imports"] + sd_notify.FOLGA_DA_FASE_S) * 1e6)
    assert visto == f"['EXTEND_TIMEOUT_USEC={prazo}'] False", feito.stdout


def test_os_prazos_da_partida_tem_uma_fonte_so() -> None:
    from hefesto_dualsense4unix.app.actions import daemon_actions

    fases = sd_notify.PRAZOS_DAS_FASES
    soma = sum(prazo + sd_notify.FOLGA_DA_FASE_S for prazo in fases.values())
    assert soma == sd_notify.PRAZO_DA_PARTIDA_S
    assert daemon_actions.prazo_do_systemctl(["start"]) == soma + daemon_actions.FOLGA_DO_START_S
    assert fases["acl"] == a_acl_do_login.PRAZO_DA_ACL_DO_LOGIN_S
    raiz = Path(hefesto_dualsense4unix.__file__).parent
    usadas = {nome for arquivo in raiz.rglob("*.py") for nome in re.findall(
        r"sd_notify\.(?:abrir_a_)?fase\(\"(\w+)\"\)", arquivo.read_text(encoding="utf-8"))}
    assert usadas == set(fases), usadas


async def test_a_parada_nao_espera_o_broker_nem_as_descidas_no_laco() -> None:
    from hefesto_dualsense4unix.daemon import subsystems as subs

    fios: dict[str, threading.Thread] = {}

    def anotar(nome: str) -> Any:
        return lambda: fios.__setitem__(nome, threading.current_thread())

    daemon: Any = SimpleNamespace(
        _hidraw_broker_executor=None, _hidraw_broker_client=SimpleNamespace(close=anotar("broker")),
        _coop_manager=SimpleNamespace(disable=anotar("sai"), esperar_as_descidas=anotar("descidas")))
    await subs._parar_coop(daemon)
    await subs._parar_o_broker(daemon)
    laco = threading.current_thread()
    assert fios["sai"] is laco
    assert laco not in (fios["broker"], fios["descidas"])
    assert daemon._coop_manager is None and daemon._hidraw_broker_client is None


async def test_a_biblioteca_nao_se_le_no_laco_nem_com_o_dono_do_evento_desarmado(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.core import o_dono_do_evento
    from hefesto_dualsense4unix.profiles import loader

    lidas: list[int] = []
    monkeypatch.delenv(loader.SEED_SKIP_ENV_VAR, raising=False)
    monkeypatch.setattr(loader, "_ultima_varredura_de_jogos", None)
    monkeypatch.setattr(loader, "_semear_os_jogos_se_a_biblioteca_mudou", lambda: lidas.append(1))
    assert not o_dono_do_evento.armado()
    loader._talvez_semear_jogos()
    assert not lidas
    await asyncio.to_thread(loader._talvez_semear_jogos)
    assert lidas == [1]


A_ESPERA_QUE_FICA_FORA = {
    "daemon/lifecycle.py::_esperar_o_tique": (
        "o tique roda 60 vezes por segundo e a espera da casa cria uma tarefa a mais por volta; o "
        "wait_for só engole o cancelamento quando o sino da parada tocou, e aí o laço já sai"),
}


def _as_esperas_do_nucleo() -> tuple[set[str], list[str]]:
    from hefesto_dualsense4unix.utils import prazo

    cruas: set[str] = set()
    escapam: list[str] = []
    raiz = Path(hefesto_dualsense4unix.__file__).parent
    for arquivo in raiz.rglob("*.py"):
        texto = arquivo.read_text(encoding="utf-8")
        if arquivo == Path(prazo.__file__) or not re.search(r"wait_for|no_prazo", texto):
            continue
        nome = arquivo.relative_to(raiz).as_posix()
        donas = [no for no in ast.walk(ast.parse(texto))
                 if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Module))]
        for dona in donas:
            dentro = list(_so_o_corpo(dona))
            if any(_e_o_wait_for(no) for no in dentro):
                cruas.add(f"{nome}::{getattr(dona, 'name', '')}")
            escapam += [f"{nome}:{no.lineno}" for no in dentro if _solta_so_o_embutido(no)]
    return cruas, escapam


def _so_o_corpo(dona: ast.AST) -> Iterator[ast.AST]:
    for no in ast.iter_child_nodes(dona):
        if not isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield no
            yield from _so_o_corpo(no)


def _e_o_wait_for(no: ast.AST) -> bool:
    if isinstance(no, ast.ImportFrom):
        return no.module == "asyncio" and any(n.name == "wait_for" for n in no.names)
    return (isinstance(no, ast.Attribute) and no.attr == "wait_for"
            and isinstance(no.value, ast.Name) and no.value.id == "asyncio")


def _solta_so_o_embutido(no: ast.AST) -> bool:
    tipos: list[list[ast.expr]] = []
    if isinstance(no, ast.Try):
        tipos = [list(t.type.elts) if isinstance(t.type, ast.Tuple) else [t.type]
                 for t in no.handlers if t.type is not None]
    elif isinstance(no, ast.With):
        tipos = [i.context_expr.args for i in no.items if isinstance(i.context_expr, ast.Call)
                 and ast.unparse(i.context_expr.func).endswith("suppress")]
    if not tipos or not any(isinstance(n, ast.Name) and n.id == "no_prazo"
                            for corpo in no.body for n in ast.walk(corpo)):  # type: ignore[attr-defined]
        return False
    nomes = [{ast.unparse(t) for t in grupo} for grupo in tipos]
    return any("TimeoutError" in g and "asyncio.TimeoutError" not in g for g in nomes)


def test_o_nucleo_espera_com_prazo_so_pela_espera_da_casa() -> None:
    cruas, escapam = _as_esperas_do_nucleo()
    assert cruas == set(A_ESPERA_QUE_FICA_FORA)
    assert not escapam, f"no Python 3.10 o prazo vencido escapa daqui: {escapam}"


async def _o_laco_acaba(sino: asyncio.Event, laco: Awaitable[None], passos: int) -> bool:
    tarefa = asyncio.ensure_future(laco)
    await asyncio.sleep(0.01)
    sino.set()
    for _ in range(passos):
        await asyncio.sleep(0)
    tarefa.cancel()
    await asyncio.wait({tarefa}, timeout=1)
    acabou = tarefa.cancelled()
    tarefa.cancel()
    return acabou


@pytest.mark.parametrize("passos", range(6))
async def test_o_cancelamento_na_volta_do_sino_acaba_a_espera(passos: int) -> None:
    from hefesto_dualsense4unix.utils.prazo import no_prazo

    sino = asyncio.Event()

    async def laco() -> None:
        while True:
            await no_prazo(sino.wait(), 30)
            sino.clear()

    assert await _o_laco_acaba(sino, laco(), passos)


@pytest.mark.parametrize("passos", range(6))
async def test_a_luz_do_microfone_acaba_no_toque_do_sino(passos: int) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.luz_do_mic import _dormir

    sino = asyncio.Event()

    async def laco() -> None:
        while True:
            await _dormir(sino, 30)

    assert await _o_laco_acaba(sino, laco(), passos)


@pytest.mark.parametrize("passos", range(6))
async def test_a_vigia_do_registro_acaba_no_toque_do_sino(passos: int) -> None:
    from hefesto_dualsense4unix.mods.supervisor import Supervisor

    async def volta() -> None:
        return None

    vigia: Any = SimpleNamespace(
        intervalo_s=30, _o_barramento_ouve=True, _ate_o_proximo_prazo=lambda: 30,
        _ouvir_o_registro=lambda *_: (1, lambda: None), _uma_volta_da_vigia=volta)
    laco = asyncio.create_task(Supervisor._vigiar_o_registro(vigia))
    await asyncio.sleep(0)
    assert await _o_laco_acaba(vigia._acordar_a_vigia, laco, passos)


async def test_a_espera_da_casa_devolve_o_que_o_wait_for_devolvia() -> None:
    from hefesto_dualsense4unix.utils.prazo import no_prazo

    laco = asyncio.get_running_loop()
    comecou: list[int] = []

    async def comecar() -> None:
        comecou.append(1)

    async def quebrar() -> None:
        raise ConnectionError("a porta fechou")

    async def teimar() -> str:
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            return "acabou assim mesmo"
        return ""

    assert await no_prazo(asyncio.sleep(0, "sem prazo"), None) == "sem prazo"
    pronto: asyncio.Future[str] = laco.create_future()
    pronto.set_result("chegou")
    assert [await no_prazo(pronto, prazo) for prazo in (0, -1, 5)] == ["chegou"] * 3
    for prazo in (0, -1):
        with pytest.raises(asyncio.TimeoutError):
            await no_prazo(comecar(), prazo)
    assert not comecou
    with pytest.raises(ConnectionError, match="a porta fechou"):
        await no_prazo(quebrar(), 5)
    assert await no_prazo(teimar(), 0.01) == "acabou assim mesmo"

    dividido: asyncio.Future[str] = laco.create_future()
    outro = asyncio.ensure_future(asyncio.shield(dividido))
    with pytest.raises(asyncio.TimeoutError):
        await no_prazo(asyncio.shield(dividido), 0.01)
    assert not dividido.done()
    laco.call_soon(dividido.set_result, "para os dois")
    assert [await no_prazo(dividido, 5), await outro] == ["para os dois"] * 2

    largado: asyncio.Future[str] = laco.create_future()
    laco.call_soon(largado.cancel)
    with pytest.raises(asyncio.CancelledError):
        await no_prazo(largado, 5)


async def test_o_cancelamento_espera_quem_dormia_soltar_o_que_segurava() -> None:
    from hefesto_dualsense4unix.utils.prazo import no_prazo

    soltou: list[str] = []

    async def dormir() -> None:
        try:
            await asyncio.sleep(30)
        finally:
            await asyncio.sleep(0.01)
            soltou.append("a vez")

    tarefa = asyncio.create_task(no_prazo(dormir(), 30))
    await asyncio.sleep(0.01)
    tarefa.cancel()
    await asyncio.wait({tarefa})
    assert tarefa.cancelled() and soltou == ["a vez"]


@pytest.mark.asyncio
async def test_o_nativo_pedido_pelo_ipc_responde_enquanto_a_escrita_no_radio_demora(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
    from hefesto_dualsense4unix.profiles.manager import ProfileManager

    d = Daemon(controller=FakeController(transport="bt"),
               config=DaemonConfig(ipc_enabled=False, udp_enabled=False))
    escrita_lenta = threading.Event()
    feito: list[object] = []

    def soltar_pelo_radio(continuar: Any = None) -> dict[str, bool]:
        escrita_lenta.wait(2.0)
        feito.append("gatilhos")
        return {}

    monkeypatch.setattr(d.controller, "soltar_os_gatilhos", soltar_pelo_radio, raising=False)
    monkeypatch.setattr(d.controller, "set_output_mute", lambda mudo: feito.append(mudo),
                        raising=False)
    server = IpcServer(controller=d.controller, store=d.store, daemon=d,
                       profile_manager=ProfileManager(controller=d.controller, store=d.store))

    resposta = await server._handle_native_mode_set({"enabled": True})

    assert resposta["native_mode"] is True and feito == []
    escrita_lenta.set()
    for _ in range(200):
        if len(feito) == 2:
            break
        await asyncio.sleep(0.01)
    assert feito == ["gatilhos", True]


@pytest.mark.asyncio
async def test_sair_do_nativo_no_meio_da_soltura_nao_deixa_os_gatilhos_soltos_no_perfil_que_volta(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
    from hefesto_dualsense4unix.profiles.manager import ProfileManager

    d = Daemon(controller=FakeController(transport="bt"),
               config=DaemonConfig(ipc_enabled=False, udp_enabled=False))
    ordem: list[str] = []
    entrou, segue = threading.Event(), threading.Event()

    def soltar_pelo_radio(continuar: Any = None) -> dict[str, bool]:
        for controle in range(4):
            if continuar is not None and not continuar():
                break
            entrou.set()
            segue.wait(2.0)
            ordem.append(f"gatilhos {controle}")
        return {}

    monkeypatch.setattr(d.controller, "soltar_os_gatilhos", soltar_pelo_radio, raising=False)
    monkeypatch.setattr(d.controller, "set_output_mute", lambda mudo: ordem.append(f"mudo {mudo}"),
                        raising=False)
    monkeypatch.setattr(d, "_reapply_last_profile", lambda: ordem.append("perfil de volta"))
    server = IpcServer(controller=d.controller, store=d.store, daemon=d,
                       profile_manager=ProfileManager(controller=d.controller, store=d.store))

    assert (await server._handle_native_mode_set({"enabled": True}))["native_mode"] is True
    assert await asyncio.to_thread(entrou.wait, 2.0)
    threading.Timer(0.1, segue.set).start()
    assert (await server._handle_native_mode_set({"enabled": False}))["native_mode"] is False
    await asyncio.sleep(0.3)

    assert ordem == ["gatilhos 0", "mudo False", "perfil de volta"]


@pytest.mark.parametrize("transporte", ["usb", "bt"])
async def test_a_chegada_de_um_controle_pede_a_passada_do_coop(transporte: str) -> None:
    d = Daemon(controller=FakeController(transport=transporte),
               config=DaemonConfig(ipc_enabled=False, udp_enabled=False))
    cn.publicar_a_borda(d, EventTopic.CONTROLLER_DISCONNECTED, {"uniq": "aabbcc000022"})
    assert d._coop_adiantado is False
    cn.publicar_a_borda(d, EventTopic.CONTROLLER_CONNECTED, {"uniq": "aabbcc000022"})
    assert d._coop_adiantado is True


@pytest.mark.parametrize("motivo", ["chegada", "no", "nada", "assentando"])
@pytest.mark.usefixtures("_o_laco_sem_a_maquina")
def test_a_passada_do_coop_se_adianta_so_para_quem_chega(
    monkeypatch: pytest.MonkeyPatch, motivo: str,
) -> None:
    monkeypatch.setattr(lc, "RELOGIOS_LENTOS", (("coop", 60.0, 60.0),))
    _com_dono(monkeypatch, _Dono())
    daemon = _DaemonDeLaco(tiques=20)
    passadas: list[int] = []
    monkeypatch.setattr(
        co.CoopManager, "sync", lambda _self: passadas.append(daemon.numero_do_tique))

    def chegar() -> None:
        if motivo == "assentando":
            daemon._input_ready_at = time.monotonic() + 3600.0
        daemon._coop_adiantado = motivo in ("chegada", "assentando")
        if motivo == "no":
            avisos = [True]
            monkeypatch.setattr(co.CoopManager, "nasceu_um_no_para_quem_espera",
                                lambda _self: bool(avisos and avisos.pop()))

    daemon.no_tique[8] = chegar
    asyncio.run(daemon.rodar())
    assert len(passadas) == (1 if motivo in ("chegada", "no") else 0), passadas
    assert all(8 <= tique <= 9 for tique in passadas), passadas
    assert daemon._coop_adiantado is (motivo == "assentando")


@pytest.mark.parametrize("quem", ["cabo", "radio", "de_fora"])
def test_o_leitor_de_quem_volta_acha_o_no_sem_varrer_as_entradas(
    mesa_de_entrada: _MesaDeEntrada, monkeypatch: pytest.MonkeyPatch, quem: str,
) -> None:
    mesa = mesa_de_entrada
    mesa.externo("event9405", "aa:bb:cc:00:00:05")
    uniq, no = {"cabo": ("aabbcc000002", "event9302"), "radio": ("aabbcc000003", "event9303"),
                "de_fora": ("aabbcc000005", "event9405")}[quem]
    assert er.localizar_node_por_identidade(uniq) == mesa.dev / no
    assert mesa.listagens == 0 and mesa.aberturas == []
    monkeypatch.setattr(er, "_is_virtual_evdev", lambda caminho: caminho.endswith(no))
    assert er.localizar_node_por_identidade(uniq) is None


def test_o_no_que_ainda_nao_se_abre_nao_se_entrega_ao_leitor(
    mesa_de_entrada: _MesaDeEntrada, monkeypatch: pytest.MonkeyPatch,
) -> None:
    fechado = mesa_de_entrada.externo("event9406", "aa:bb:cc:00:00:06", modo=0o000)
    assert er.localizar_node_por_identidade("aabbcc000006") is None
    os.chmod(fechado, 0o644)
    assert er.localizar_node_por_identidade("aabbcc000006") == Path(fechado)
    assert er.localizar_node_por_identidade("aabbcc000001") is not None
    monkeypatch.setenv("HEFESTO_BROKER_SOCKET", str(mesa_de_entrada.dev / "sem-broker"))
    assert er.localizar_node_por_identidade("aabbcc000001") is None


def test_o_controle_sem_endereco_volta_pela_varredura(mesa_de_entrada: _MesaDeEntrada) -> None:
    mesa = mesa_de_entrada
    mesa.externo("event9407", "")
    segundo = mesa.externo("event9408", "")
    (identidade,) = [gp.identidade for gp in er.discover_gamepads() if gp.evdev_path == segundo]
    er._esquecer_o_inventario()
    mesa.listagens = 0
    assert er.localizar_node_por_identidade(identidade) == Path(segundo)
    assert mesa.listagens == 1


def test_o_no_do_controle_sem_os_botoes_nao_vai_ao_leitor(mesa_de_entrada: _MesaDeEntrada) -> None:
    mesa = mesa_de_entrada
    mesa._publicar(mesa.sys, str(mesa.dev / "event9201"), nome="DualSense Touchpad",
                   uniq="aa:bb:cc:00:00:02", teclas="0")
    (mesa.dev / "event9201").write_text("")
    assert er.localizar_node_por_identidade("aabbcc000002") == mesa.dev / "event9302"


@pytest.mark.parametrize(("volta", "lido_por", "espera"), [
    ("o_mesmo_no", 5.0, "olhada"), ("o_mesmo_no", 0.5, "olhada"), ("o_no_de_outro", 5.0, "pausa"),
    ("ainda_fora", 5.0, "pausa"), ("o_mesmo_no", 0.0, "pausa"),
])
def test_o_leitor_reabre_o_no_que_renasce_sem_pausa_nem_varredura(
    mesa_de_entrada: _MesaDeEntrada, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    volta: str, lido_por: float, espera: str,
) -> None:
    mesa = mesa_de_entrada
    broker = tmp_path / "broker.sock"
    broker.touch()
    monkeypatch.setenv("HEFESTO_BROKER_SOCKET", str(broker))
    meu = Path(mesa.dualsense("event9409", "aa:bb:cc:00:00:09", 0x05))
    mesa.externos[str(meu)] = "aa:bb:cc:00:00:09"
    leitor = er.EvdevReader(device_path=meu, target_uniq="aabbcc000009")
    monkeypatch.setattr(leitor, "_OLHADAS_NO_MESMO_NO_S", (0.0, 0.0))
    relogio, passos = [100.0], []
    monkeypatch.setattr(er, "time", SimpleNamespace(
        monotonic=lambda: relogio[0], time=time.time, sleep=lambda _s: passos.append("pausa")))
    monkeypatch.setattr(er, "_procurar_o_no", lambda _l: passos.append("varredura") or meu)

    def ler(_dev: Any, _ecodes: Any) -> str:
        if len(mesa.aberturas) == 2:
            return "stop"
        relogio[0] += lido_por
        if volta == "ainda_fora":
            meu.unlink()
        if volta == "o_no_de_outro":
            mesa.dualsense("event9409", "aa:bb:cc:00:00:08", 0x05)
        raise OSError(19, "No such device")

    monkeypatch.setattr(leitor, "_read_until_signaled", ler)
    monkeypatch.setattr(leitor, "_largar_o_no", lambda _dev: (
        leitor._stop_flag.set() if len(mesa.aberturas) == 2 else None))
    leitor._run()
    assert mesa.aberturas == [str(meu)] * 2
    assert passos == ([] if espera == "olhada" else ["pausa", "varredura"])


from hefesto_dualsense4unix.utils import paginas_no_lugar

MAPAS_DE_EXEMPLO = """\
10000000-10010000 r--p 00000000 08:12 1311 /usr/bin/python3.12
10010000-10110000 r-xp 00010000 08:12 1311 /usr/bin/python3.12
10110000-10111000 rw-p 00110000 08:12 1311 /usr/bin/python3.12
11000000-11100000 rw-p 00000000 00:00 0 [heap]
20000000-20010000 rw-p 00000000 00:00 0
30000000-30100000 r--p 00000000 08:12 2622 /usr/lib/locale/locale-archive
31000000-31010000 r--p 00000000 08:12 4801 /usr/lib/x86_64-linux-gnu/libc.so.6
31010000-31110000 r-xp 00010000 08:12 4801 /usr/lib/x86_64-linux-gnu/libc.so.6
32000000-32010000 r--s 00000000 08:12 7001 /var/cache/fontconfig/uma.cache
33000000-33010000 r--p 00000000 08:12 7002 /usr/lib/velha.so (deleted)
34000000-34010000 rw-p 00000000 00:01 9001 /dev/shm/som
35000000-35010000 rw-p 00000000 00:01 9002 /memfd:pulseaudio (deleted)
36000000-36010000 ---p 00000000 08:12 4801 /usr/lib/x86_64-linux-gnu/libc.so.6
70000000-70010000 rw-p 00000000 00:00 0 [stack]
"""
CODIGO = [(0x10010000, 0x10110000), (0x31010000, 0x31110000)]
DADOS = [(0x10000000, 0x10010000), (0x10110000, 0x10111000), (0x30000000, 0x30100000), (0x31000000, 0x31010000)]


def test_so_o_mapa_de_arquivo_privado_e_legivel_entra_e_o_codigo_vem_primeiro() -> None:
    assert paginas_no_lugar.mapas_de_arquivo(MAPAS_DE_EXEMPLO) == CODIGO + DADOS
    assert paginas_no_lugar.mapas_de_arquivo("") == []


class _TravaDeMentira:
    def __init__(self, recusa: dict[int, int] | None = None) -> None:
        self.pedidos: list[tuple[int, int]] = []
        self.recusa = recusa or {}

    def __call__(self, inicio: int, tamanho: int) -> int:
        self.pedidos.append((inicio, tamanho))
        return self.recusa.get(inicio, 0)


def test_cada_mapa_de_arquivo_se_prende_uma_vez_so_ao_tocar_e_o_novo_entra_na_passada_seguinte() -> None:
    texto = [MAPAS_DE_EXEMPLO]
    trava = _TravaDeMentira()
    paginas = paginas_no_lugar.PaginasNoLugar(ler=lambda: texto[0], travar=trava)
    assert paginas.segurar() == len(CODIGO + DADOS)
    assert trava.pedidos == [(inicio, fim - inicio) for inicio, fim in CODIGO + DADOS]
    assert paginas.segurar() == 0 and len(trava.pedidos) == len(CODIGO + DADOS)
    texto[0] = MAPAS_DE_EXEMPLO + "40000000-40040000 r-xp 00000000 08:12 5005 /usr/lib/chegou-depois.so\n"
    assert paginas.segurar() == 1 and trava.pedidos[-1] == (0x40000000, 0x40000)
    assert paginas_no_lugar.SO_AO_TOCAR == 1


@pytest.mark.parametrize("erro", sorted(paginas_no_lugar.SEM_MARGEM))
def test_o_limite_de_memoria_travada_nao_quebra_nada_e_o_recusado_tenta_de_novo(erro: int) -> None:
    recusado = DADOS[2][0]
    trava = _TravaDeMentira({recusado: erro})
    paginas = paginas_no_lugar.PaginasNoLugar(ler=lambda: MAPAS_DE_EXEMPLO, travar=trava)
    assert paginas.segurar() == len(CODIGO + DADOS) - 1
    assert paginas.segurar() == 0 and [p[0] for p in trava.pedidos].count(recusado) == 2
    trava.recusa.clear()
    assert paginas.segurar() == 1


def test_sem_a_chamada_do_sistema_ou_sem_ler_os_mapas_o_servico_segue() -> None:
    def nao_le() -> str:
        raise OSError("sem /proc")

    sem_chamada = paginas_no_lugar.PaginasNoLugar(ler=lambda: MAPAS_DE_EXEMPLO, travar=None)
    assert sem_chamada.segurar() == 0
    sem_chamada.olhar()
    trava = _TravaDeMentira()
    assert paginas_no_lugar.PaginasNoLugar(ler=nao_le, travar=trava).segurar() == 0 and trava.pedidos == []


def test_a_passada_das_paginas_roda_na_partida_logo_depois_e_entao_de_tempos_em_tempos() -> None:
    agora = [100.0]
    leituras: list[float] = []

    def ler() -> str:
        leituras.append(agora[0])
        return MAPAS_DE_EXEMPLO

    paginas = paginas_no_lugar.PaginasNoLugar(ler=ler, travar=_TravaDeMentira(), relogio=lambda: agora[0])
    curto, longo = paginas_no_lugar.PRIMEIRAS_PASSADAS_S, paginas_no_lugar.REPASSA_S
    for passo in (0.0, 0.025, curto - 0.1, curto, curto + 1, 2 * curto, 2 * curto + longo - 1, 2 * curto + longo):
        agora[0] = 100.0 + passo
        paginas.olhar()
    assert leituras == [100.0, 100.0 + curto, 100.0 + 2 * curto, 100.0 + 2 * curto + longo]
    assert curto < longo


def test_o_vigia_do_laco_ganha_o_olho_das_paginas_ao_ligar(monkeypatch: pytest.MonkeyPatch) -> None:
    vistos: list[Any] = []
    olho = object()
    monkeypatch.setattr(vl.VigiaDoLaco, "ligar", lambda self: vistos.append(self))
    monkeypatch.setattr(vl.VigiaDoLaco, "desligar", lambda self: None)
    monkeypatch.setattr(vl, "PaginasNoLugar", lambda: SimpleNamespace(olhar=olho))

    async def nada() -> int:
        return 7

    assert asyncio.run(vl.vigiado(nada())) == 7
    assert len(vistos) == 1 and vistos[0]._olhos.get("paginas") is olho


@pytest.mark.parametrize("tamanho", [64, 78], ids=["cabo", "radio"])
def test_o_leitor_do_relatorio_tira_a_fila_inteira_numa_ida(
        monkeypatch: pytest.MonkeyPatch, tamanho: int) -> None:
    idas: list[int] = []
    readv, poll, erro = os.readv, select.poll, [0]

    def ler(fd: int, vagas: Any) -> int:
        idas.append(fd)
        if erro[0]:
            raise OSError(erro[0], os.strerror(erro[0]))
        return readv(fd, vagas)

    monkeypatch.setattr(os, "readv", ler)
    monkeypatch.setattr(select, "poll", lambda: idas.append(-1) or poll())
    leitura, escrita = os.pipe()
    no = backend_pydualsense._DispositivoPorFd(leitura)
    handle = backend_pydualsense._PinnedPyDualSense(b"/ensaio/hidraw7", is_edge=False, dispositivo=no)
    handle.device, handle.input_report_length, handle.ds_thread = no, tamanho, True
    backend_pydualsense._ler_sem_espera(no)
    fila = [bytes([n]) * tamanho for n in range(1, 81)]
    os.write(escrita, b"".join(fila[:4]))
    assert handle._esvaziar_a_fila() == fila[:4] and len(idas) == 1
    assert handle._esvaziar_a_fila() == [] and len(idas) == 2
    os.write(escrita, b"".join(fila[:40]))
    assert handle._esvaziar_a_fila() == fila[:40] and len(idas) == 8
    os.write(escrita, b"".join(fila))
    assert handle._esvaziar_a_fila() == fila[:64] and handle._esvaziar_a_fila() == fila[64:]
    for erro[0] in (errno.EIO, errno.ENODEV):
        with pytest.raises(backend_pydualsense._NoSaiuError):
            handle._esvaziar_a_fila()
    erro[0] = errno.EPROTO
    with pytest.raises(OSError) as caiu:
        handle._esvaziar_a_fila()
    assert caiu.value.errno == errno.EPROTO and not isinstance(caiu.value, backend_pydualsense._NoSaiuError)
    erro[0] = 0
    os.close(escrita)
    with pytest.raises(backend_pydualsense._NoSaiuError):
        handle._esvaziar_a_fila()
    no.close()
    kernel, nosso = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    handle.device = no = backend_pydualsense._DispositivoPorFd(nosso.detach())
    backend_pydualsense._ler_sem_espera(no)
    for relato in fila[:3]:
        kernel.send(relato)
    assert handle._esvaziar_a_fila() == fila[:3]

    def como_o_hidraw(fd: int, vagas: Any) -> int:
        total = 0
        for vaga in vagas:
            try:
                veio = os.read(fd, len(vaga))
            except BlockingIOError:
                if total:
                    break
                raise
            vaga[:len(veio)] = veio
            total += len(veio)
            if len(veio) < len(vaga):
                break
        return total

    monkeypatch.setattr(os, "readv", como_o_hidraw)
    mistura = [fila[0], b"\x01" * 10, fila[1], fila[2]]
    for relato in mistura:
        kernel.send(relato)
    assert handle._esvaziar_a_fila() == mistura
    kernel.close()
    no.close()
