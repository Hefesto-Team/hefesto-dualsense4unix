from __future__ import annotations

import asyncio
import io
import threading
import time
from collections.abc import Callable, Iterator, Iterable
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace, MethodType
from typing import Any, Literal, cast
import pytest
from structlog.testing import capture_logs
from hefesto_dualsense4unix.core import (
    backend_pydualsense as backend_mod, evdev_reader, relogio_da_conexao as rel,
    evdev_reader as er, backend_pydualsense as bp, physical_report_reader as prr,
    demora_do_aperto as da, roteador_de_movimento as roteador, saida_presa,
    buraco_da_entrada as be, ds_output_report as rep, volta_do_leitor as vl, filtro_de_botao,
    curva_do_analogico as cv, roteador_de_movimento as rot, acessivel,
)
from hefesto_dualsense4unix.core.backend_pydualsense import PyDualSenseController
from hefesto_dualsense4unix.core.evdev_reader import (
    InputDirWatch, EvdevSnapshot, PontoDeToque, TouchState, EvdevReader, MotionSensorReader,
    TouchpadReader, BORDAS_GUARDADAS,
)
from hefesto_dualsense4unix.core.events import EventBus, EventTopic
from hefesto_dualsense4unix.daemon import (
    connection as conn, lifecycle as lc, launch_env as le, servidor_dsu,
)
from hefesto_dualsense4unix.daemon.subsystems import vigia_do_laco as vdl
import errno
import os
from pathlib import Path
from tests.unit.sysfs_de_entrada_de_mentira import publicar_no
from hefesto_dualsense4unix.integrations import (
    entrega_a_parte as ep, entrega_a_parte_filho as filho, uhid_gamepad as uhid_ep, uinput_gamepad as uinput_ep,
    virtual_pad,
)
import pathlib
from hefesto_dualsense4unix.core.controller import (
    ControllerState, OutputSpec, ResultadoDeSaida,
)
from hefesto_dualsense4unix.daemon.sensor_hub import SensorHub
from hefesto_dualsense4unix.mods.porta import (
    Porta, botoes_de_todo_controle_no_servico, entradas_de_todo_controle_no_servico,
)
from tests.unit.apoio_a_coluna_agora_e_o_parar_tudo_vem_do_servico import curto  # noqa: F401
from tests.unit.apelidos_de_mentira import ApelidosQueLembram
from tests.unit.apoio_a_porta_entrega_as_entradas_de_cada_controle import (
    MESAS, UNIQS, _Backend, _drenar, _Extensao, _Relogio,
)
from collections import deque
import hidapi as hidapi_do_wrapper
from pydualsense.enums import ConnectionType, PlayerID, TriggerModes
from pydualsense.pydualsense import DSAudio, DSBattery, DSLight, DSState, DSTrigger
from hefesto_dualsense4unix.daemon.subsystems import (
    rumble, gamepad as gp, mouse, poll, mic_da_mesa, coop as co,
)
from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager, _SecondaryPlayer
from tests.unit.test_haptica_e_vibracao import _MesaH9 as _Mesa
import ast
import types
import hidapi
from hefesto_dualsense4unix.daemon.battery_journal import (
    FAIXAS, INTERVALO_ANCORA_S, INTERVALO_SONDA_S, JANELA_DEDUP_QUEDA_S, PREFIXO_NO_KERNEL,
    SEM_ENDERECO, DiarioDaBateria, faixa_de, ler_no_do_kernel, mascarar_endereco,
)
from tests.unit.apoio_docs_mac_anonimato import MAC_COMPLETO_RE, _OUIS_REAIS_OCTETOS, _partes
import json
from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.profiles.manager import (
    ProfileManager, FIO_DO_PERFIL, ligar_o_freestyle, _controllers_na_economia,
    _controllers_to_rumble_scales, _controllers_to_specs, _perfil_na_economia,
)
from hefesto_dualsense4unix.testing import FakeController
from hefesto_dualsense4unix.utils.maquina import (
    MaquinaConfig, ControleDeclarado, OrcamentoDeclarado, fundir_declaracao,
)
from tests.unit.test_pads_virtuais import (
    CHAVE, NOME, PEDAL, TECLA_1, UNIQS_V4 as UNIQS_E10, _Acionador, _pad_ligado,
    _payloads, _ultimo_payload, _pad_v4 as _pad, _sys_de_mentira,
)
from tests.unit.test_pads_virtuais import fake_uhid_v40  # noqa: F401
import itertools
from evdev import ecodes
from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
from tests.unit.apoio_o_aperto_acorda_o_tique import (
    _apertar, _Evento, _gerente, _leitor, _LacoForaDaMesa, _numa_thread, _Pad,
)
import sys
import math
from hefesto_dualsense4unix.daemon.main import VEZ_DO_GIL_S
import hefesto_dualsense4unix.core.lightbar_reset as reset
from hefesto_dualsense4unix.utils import maquina as maquina_mod
from hefesto_dualsense4unix.core import ativacao_de_botao as ab
from hefesto_dualsense4unix.profiles import loader, schema
from hefesto_dualsense4unix.utils import session as session_mod, xdg_paths
from tests.unit import (
    apoio_o_relogio_do_lancamento_nao_le_o_disco_no_tique as relogio,
    apoio_a_mesa_do_jogo_seguinte as _apoio_a_mesa_do_jogo_seguinte,
    apoio_laco_de_escrita_02 as _apoio_laco_de_escrita_02,
)
from tests.unit.apoio_a_mesa_do_jogo_seguinte import (
    EPOCH_A, JOGO_A, JOGO_B, _Mesa as _MesaE12, _perfil, EPOCH_B, _arme, _linhas,
    _Mesa as _MesaE13, _processo, _Relogio as _RelogioE13,
)
from hefesto_dualsense4unix.daemon.subsystems.game_signal import (
    DECISAO_ARME_DO_PROPRIO_JOGO, GameSignal, appid_da_autoridade, classify,
    o_arme_do_proprio_jogo,
)
import contextlib
import socket
import struct
import fcntl
from pydualsense.event_system import Event
from hefesto_dualsense4unix.core.ds_output_report import (
    bt_crc32, BT_INPUT_CRC_SEED, BT_FEATURE_CRC_SEED,
)
from tests.unit.apoio_laco_de_escrita_02 import (
    _DispositivoDoLaco, _estado_do_cabo, _handle_do_laco, _LoggerDeMentira,
    _read_input_do_upstream,
)
from hefesto_dualsense4unix.daemon.subsystems.udp import start_udp
from hefesto_dualsense4unix.daemon.udp_server import UdpHandler
import copy
import inspect
import textwrap
import importlib
from hefesto_dualsense4unix.core.trigger_effects import PRESET_FACTORIES, build_from_name, rigid
from hefesto_dualsense4unix.profiles.schema import (
    A_ECONOMIA_EM_CADA_PECA, BRILHO_DA_BARRA_NA_ECONOMIA, FORCAS_DO_GATILHO,
    MODOS_DE_GATILHO_SEM_FORCA, ControllerOverrides, ControllerRumbleOverride, LedsConfig,
    MatchAny, Profile, RumbleConfig, TriggerConfig, TriggersConfig, controles_em_economia,
    economia_vale, gatilho_na_economia, leds_na_economia, registrar_declaracao_da_mesa,
    vibracao_na_economia, ProfileAnalogicosConfig,
)
from tests.unit.apoio_backend_multi_controller import _FakeHandle, _null_evdev
from dataclasses import dataclass, field
from hefesto_dualsense4unix.daemon.subsystems.volta_dos_acessorios import (
    JANELA_DO_MEDIDOR_S, Ligacoes, VoltaDosAcessorios,
)
from hefesto_dualsense4unix.integrations.gestos_dos_acessorios import GestosDosAcessorios, Opcoes
from hefesto_dualsense4unix.core.filtro_de_botao import Filtro
from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
from hefesto_dualsense4unix.daemon.subsystems.navegacao_interna import NavegacaoInterna
from pydantic import ValidationError
from hefesto_dualsense4unix.core.virtual_motion import REGISTRO
from unittest.mock import MagicMock
from hefesto_dualsense4unix.daemon.subsystems.gamepad import apply_game_rumble
from hefesto_dualsense4unix.daemon.subsystems.rumble import reassert_rumble

_com_ambiente_e14 = pytest.mark.usefixtures("_ambiente_e14")
_com_espia_desligada = pytest.mark.usefixtures("_espia_desligada")
_com_hermetico = pytest.mark.usefixtures("_hermetico")
_com_mesa_sem_registro = pytest.mark.usefixtures("_mesa_sem_registro")
_com_o_c_do_hidapi = pytest.mark.usefixtures("_o_c_do_hidapi")
_com_o_c_do_hidapi_e6 = pytest.mark.usefixtures("_o_c_do_hidapi_e6")
_com_o_laco_sem_a_maquina = pytest.mark.usefixtures("_o_laco_sem_a_maquina")


JANELA_S = 3.0


TETO_DE_CONNECTS = 6


ACORDA_EM_S = 0.1


PASSO_S = 0.005


NO_QUE_FALHA = b"/ensaio/hidraw9"


QUEM_FALHA = "aa:bb:cc:00:00:09"


MESAS_E1 = {
    "mesa-vazia": (),
    "um-cabo-de-pe": ("usb",),
    "um-radio-de-pe": ("bt",),
    "tres-de-pe": ("usb", "bt", "usb"),
}


class _Handle:
    def __init__(self, path: bytes, transporte: str) -> None:
        self._pinned_path = path
        self.closed = False
        self.conType = SimpleNamespace(name=transporte.upper())
        self.state = SimpleNamespace()
        self.connected = True

    def close(self) -> None:
        self.closed = True


@pytest.fixture
def _ambiente(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(evdev_reader, "discover_gamepads", lambda **_k: [])
    monkeypatch.setattr(backend_mod, "TETO_DA_ABERTURA_NA_VOLTA_SEC", 0.1)

    async def _nada(*_a: Any, **_k: Any) -> int:
        return 0

    for nome in ("vigiar_escritor_cru", "carimbar_o_nascimento", "restore_last_profile",
                 "reaplicar_som_em_todos_os_alvos", "reapply_speaker_after_connect",
                 "reapply_mic_after_connect"):
        monkeypatch.setattr(conn, nome, _nada)
    monkeypatch.setattr(conn, "anunciar_a_chegada", lambda *_a, **_k: 0)
    rel.RELOGIO.limpar()
    yield
    rel.RELOGIO.limpar()


def _backend(
    de_pe: tuple[str, ...], abrir_o_que_falha: Callable[[], _Handle | None]
) -> tuple[PyDualSenseController, list[float]]:
    chaves = [
        (f"aa:bb:cc:00:00:0{n + 1}", f"/ensaio/hidraw{n}".encode(), False)
        for n in range(len(de_pe))
    ]
    transportes = {path: t for (_m, path, _e), t in zip(chaves, de_pe, strict=True)}
    chaves.append((QUEM_FALHA, NO_QUE_FALHA, False))
    ctl = PyDualSenseController()
    ctl._enumerate_device_keys = lambda: chaves  # type: ignore[method-assign]

    def abrir(path: bytes, *, is_edge: bool) -> _Handle | None:
        del is_edge
        if path == NO_QUE_FALHA:
            return abrir_o_que_falha()
        return _Handle(path, transportes[path])

    ctl._open_one = abrir  # type: ignore[method-assign]
    connects: list[float] = []
    original = ctl.connect

    def contar() -> None:
        connects.append(time.monotonic())
        original()

    ctl.connect = contar  # type: ignore[method-assign]
    return ctl, connects


async def _girar(ctl: PyDualSenseController, ate: Callable[[], bool], prazo_s: float) -> None:
    fios = ThreadPoolExecutor(2)
    parar = asyncio.Event()

    async def _bloqueante(funcao: Any, *args: Any) -> Any:
        return await asyncio.get_running_loop().run_in_executor(fios, funcao, *args)

    daemon = SimpleNamespace(
        controller=ctl,
        bus=EventBus(),
        store=None,
        _stop_event=parar,
        _is_stopping=parar.is_set,
        _run_blocking=_bloqueante,
        _arm_input_grace=lambda: None,
        is_native_mode=lambda: False,
        _tasks=[],
        _hidraw_broker_executor=fios,
    )
    tarefa = asyncio.create_task(
        conn.reconnect_loop(daemon, input_watch=InputDirWatch(root="/nao-existe"))
    )
    fim = time.monotonic() + prazo_s
    while not ate() and time.monotonic() < fim:
        await asyncio.sleep(PASSO_S)
    parar.set()
    tarefa.cancel()
    await asyncio.gather(tarefa, return_exceptions=True)
    fios.shutdown(wait=False)
    ctl.disconnect()


@pytest.mark.usefixtures("_ambiente")
@pytest.mark.parametrize("mesa", list(MESAS_E1))
def test_a_abertura_que_falha_espera_o_recuo_e_vai_ao_diario_uma_vez(mesa):
    def recusa() -> _Handle | None:
        raise OSError("peer_rejected")

    ctl, connects = _backend(MESAS_E1[mesa], recusa)
    with capture_logs() as linhas:
        asyncio.run(_girar(ctl, lambda: False, JANELA_S))
    falhas = [linha for linha in linhas if linha["event"] == "backend_open_one_failed"]
    assert len(connects) <= TETO_DE_CONNECTS
    assert len(falhas) == 1, f"plataforma.probe.retry: uma linha por volta: {len(falhas)}"


@pytest.mark.usefixtures("_ambiente")
def test_a_falha_que_muda_de_erro_volta_ao_diario_com_a_contagem():
    erros = iter(["broker_fora", "broker_fora", "broker_fora", "peer_rejected"])

    def recusa() -> _Handle | None:
        raise OSError(next(erros, "peer_rejected"))

    ctl, _connects = _backend((), recusa)
    ctl.ouvir_as_aberturas(lambda: None)
    with capture_logs() as linhas:
        for _ in range(5):
            ctl.connect()
    falhas = [linha for linha in linhas if linha["event"] == "backend_open_one_failed"]
    assert [(f["err"], f["repeticoes"]) for f in falhas] == [
        ("broker_fora", 0),
        ("peer_rejected", 3),
    ]
    ctl.disconnect()


@pytest.mark.usefixtures("_ambiente")
@pytest.mark.parametrize("mesa", ["mesa-vazia", "tres-de-pe"])
def test_a_abertura_lenta_que_abre_depois_da_colheita_acorda_a_volta(mesa):
    solto = threading.Event()
    soltou_em: list[float] = []

    def demora() -> _Handle | None:
        solto.wait(JANELA_S * 2)
        return _Handle(NO_QUE_FALHA, "bt")

    ctl, connects = _backend(MESAS_E1[mesa], demora)

    def soltar_na_terceira_volta() -> bool:
        if len(connects) >= 3 and not soltou_em:
            soltou_em.append(time.monotonic())
            solto.set()
        return bool(soltou_em) and QUEM_FALHA in ctl._handles

    asyncio.run(_girar(ctl, soltar_na_terceira_volta, JANELA_S * 2))
    assert soltou_em
    depois = [t - soltou_em[0] for t in connects if t >= soltou_em[0]]
    assert depois and depois[0] < ACORDA_EM_S


@pytest.mark.usefixtures("_ambiente")
def test_so_a_abertura_deixada_em_voo_que_abriu_toca_o_sino():
    solto = threading.Event()
    toques: list[float] = []

    def demora() -> _Handle | None:
        solto.wait(JANELA_S)
        return _Handle(NO_QUE_FALHA, "usb")

    ctl, _connects = _backend(("usb", "bt"), demora)
    ctl.ouvir_as_aberturas(lambda: toques.append(time.monotonic()))
    ctl.connect()
    assert not toques
    solto.set()
    fim = time.monotonic() + JANELA_S
    while not toques and time.monotonic() < fim:
        time.sleep(PASSO_S)
    assert len(toques) == 1
    ctl.connect()
    assert QUEM_FALHA in ctl._handles
    ctl.disconnect()


pytest.importorskip("evdev")


CONTROLES = (
    ("aa:bb:cc:00:00:01", 0x03),
    ("aa:bb:cc:00:00:02", 0x03),
    ("aa:bb:cc:00:00:03", 0x05),
    ("aa:bb:cc:00:00:04", 0x05),
)


NOMES = {
    "gamepad": "DualSense Wireless Controller",
    "Motion Sensors": "DualSense Wireless Controller Motion Sensors",
    "Touchpad": "DualSense Wireless Controller Touchpad",
}


TECLAS = {
    NOMES["gamepad"]: "7fdb000000000000 0 0 0 0",
    NOMES["Motion Sensors"]: "0",
    NOMES["Touchpad"]: "e520 10000 0 0 0 0",
}


VPAD = "02:fe:00:00:00:01"


class Mesa:
    def __init__(self, raiz: Path) -> None:
        self.sys = raiz / "sys-class-input"
        self.dev = raiz / "dev-input"
        self.devices = raiz / "devices"
        self.sys.mkdir()
        self.dev.mkdir()
        self.nos: dict[str, tuple[str, str, int]] = {}
        self.moradas: dict[str, str] = {}
        self.aberturas: list[str] = []
        self.pedidos_ao_broker: list[str] = []
        self.nascimento = threading.Lock()
        self.ao_nascer: Callable[[], None] | None = None
        numero = 9101
        for uniq, bus in CONTROLES:
            for nome in NOMES.values():
                self.acrescentar(f"event{numero}", nome, uniq, bus)
                numero += 1
        for nome in NOMES.values():
            self.acrescentar(f"event{numero}", nome, VPAD, 0x05, virtual=True)
            numero += 1

    def acrescentar(
        self, evento: str, nome: str, uniq: str, bus: int, *, virtual: bool = False
    ) -> str:
        caminho = str(self.dev / evento)
        publicar_no(self.sys, caminho, nome=nome, uniq=uniq, bus=bus, teclas=TECLAS[nome])
        morada = (
            self.devices / "virtual" / "misc" / "uhid" / "0005:054C:0CE6.0099" / evento
            if virtual
            else self.devices / "pci0000:00" / evento
        )
        morada.mkdir(parents=True)
        (morada / "uniq").write_text(uniq + "\n", encoding="ascii")
        (morada / "phys").write_text("\n", encoding="ascii")
        self.moradas[f"/sys/class/input/{evento}/device"] = str(morada)
        no = Path(caminho)
        with self.nascimento:
            if self.ao_nascer is not None:
                self.ao_nascer()
            no.write_text("", encoding="ascii")
        no.chmod(0o000)
        self.nos[caminho] = (nome, uniq, bus)
        return caminho

    def remover(self, uniq: str) -> None:
        for caminho, (_nome, dono, _bus) in list(self.nos.items()):
            if dono != uniq:
                continue
            evento = Path(caminho).name
            for arquivo in sorted((self.sys / evento).rglob("*"), reverse=True):
                arquivo.unlink() if arquivo.is_file() else arquivo.rmdir()
            (self.sys / evento).rmdir()
            Path(caminho).unlink()
            del self.nos[caminho]

    def abrir(self, caminho: Any, **_kw: Any) -> Any:

        self.aberturas.append(str(caminho))
        nome, uniq, bus = self.nos[str(caminho)]
        caps: dict[int, list[Any]] = {
            NOMES["gamepad"]: {
                ecodes.EV_KEY: [ecodes.BTN_SOUTH, ecodes.BTN_EAST],
                ecodes.EV_ABS: [],
            },
            NOMES["Motion Sensors"]: {ecodes.EV_ABS: []},
            NOMES["Touchpad"]: {ecodes.EV_KEY: [ecodes.BTN_LEFT, ecodes.BTN_TOUCH]},
        }[nome]
        return SimpleNamespace(
            info=SimpleNamespace(vendor=0x054C, product=0x0CE6, bustype=bus),
            name=nome,
            uniq=uniq,
            path=str(caminho),
            capabilities=lambda **_kw: caps,
            close=lambda: None,
        )


@pytest.fixture
def mesa(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Mesa:
    if os.geteuid() == 0:  # pragma: no cover
        pytest.skip("como root todo nó abre")
    m = Mesa(tmp_path)
    monkeypatch.setattr(er, "SYS_CLASS_INPUT", str(m.sys))
    monkeypatch.setattr(er, "DEV_INPUT_DIR", str(m.dev))
    socket_do_broker = tmp_path / "broker.sock"
    socket_do_broker.write_text("", encoding="ascii")
    monkeypatch.setenv("HEFESTO_BROKER_SOCKET", str(socket_do_broker))

    def listar(*_a: Any) -> list[str]:
        return [str(c) for c in sorted(m.dev.glob("event*")) if os.access(c, os.R_OK | os.W_OK)]

    monkeypatch.setattr("evdev.list_devices", listar)

    real = os.path.realpath

    def morada(caminho: Any, *a: Any, **kw: Any) -> str:
        return m.moradas.get(str(caminho)) or real(caminho, *a, **kw)

    monkeypatch.setattr("os.path.realpath", morada)

    def input_device(caminho: Any, *_a: Any, **_kw: Any) -> Any:
        m.aberturas.append(str(caminho))
        raise PermissionError(errno.EACCES, "Permission denied", str(caminho))

    def broker(caminho: str) -> int | None:
        m.pedidos_ao_broker.append(caminho)
        return None

    monkeypatch.setattr("evdev.InputDevice", input_device)
    monkeypatch.setattr(er, "_ABRIDOR_DO_BROKER", broker)
    monkeypatch.setattr(er, "abrir_input_device", m.abrir)
    return m


@pytest.mark.parametrize(
    ("marcador", "descobre"),
    [
        ("Motion Sensors", er.discover_dualsense_motion_evdevs),
        ("Touchpad", er.discover_dualsense_touchpad_evdevs),
    ],
)
def test_a_descoberta_devolve_os_quatro_sem_abrir_nada(mesa, marcador, descobre):
    achados = descobre()

    esperado = {
        uniq.replace(":", ""): Path(caminho)
        for caminho, (nome, uniq, _bus) in mesa.nos.items()
        if nome == NOMES[marcador] and uniq != VPAD
    }
    assert len(esperado) == 4
    assert achados == esperado
    assert mesa.aberturas == []
    assert mesa.pedidos_ao_broker == []


def test_o_vpad_do_daemon_fica_de_fora(mesa):
    achados = er.discover_dualsense_motion_evdevs()
    assert VPAD.replace(":", "") not in achados


def test_o_no_fechado_sem_broker_fica_de_fora(mesa, monkeypatch, tmp_path):
    monkeypatch.setenv("HEFESTO_BROKER_SOCKET", str(tmp_path / "nao-ha.sock"))
    assert er.discover_dualsense_motion_evdevs() == {}
    assert mesa.aberturas == []


def test_a_descoberta_do_gamepad_nao_abre_os_nos_auxiliares(mesa):
    achados = er.discover_gamepads(com_sysfs=False)
    gamepads = {
        caminho for caminho, (nome, uniq, _bus) in mesa.nos.items()
        if nome == NOMES["gamepad"] and uniq != VPAD
    }
    assert {g.evdev_path for g in achados} == gamepads
    assert mesa.aberturas == [], (
        f"a descoberta do gamepad abriu {len(mesa.aberturas)} nó(s)"
    )
    assert mesa.pedidos_ao_broker == []


def test_o_controle_que_saiu_nao_aparece(mesa):
    mesa.remover("aa:bb:cc:00:00:02")
    achados = er.discover_dualsense_motion_evdevs()
    assert set(achados) == {"aabbcc000001", "aabbcc000003", "aabbcc000004"}
    assert mesa.aberturas == []


class _NoDaTela:
    def __init__(self, _uniq: str, no: Any) -> None:
        self.n = int(Path(str(no)).name.removeprefix("event"))

    def start(self) -> bool:
        return True

    def stop(self) -> None:
        ...

    def snapshot(self) -> Any:
        return er.GyroSnapshot(x=float(self.n), y=-1.5, z=2.25)

    def accel_snapshot(self) -> Any:
        return er.AccelSnapshot(x=0.125, y=float(self.n), z=-1.0)

    def touch_state(self) -> TouchState:
        return TouchState(touching=True, x=self.n, y=7, pontos=(
            PontoDeToque(slot=0, x=self.n, y=7, identidade=3),
            PontoDeToque(slot=1, x=11, y=self.n, identidade=4)))


def test_a_tela_le_o_giro_a_aceleracao_e_os_dedos_do_no_de_cada_um_no_cabo_e_no_radio(mesa):
    hub = SensorHub(
        motion_factory=_NoDaTela, touch_factory=_NoDaTela, gamepad_factory=_NoDaTela,
        descobrir_motion=er.discover_dualsense_motion_evdevs,
        descobrir_touch=er.discover_dualsense_touchpad_evdevs,
        descobrir_gamepad=dict, auto_manutencao=False,
    )
    try:
        for uniq, bus in CONTROLES:
            via = "cabo" if bus == 0x03 else "rádio"
            chave = uniq.replace(":", "")
            no = {nome: int(Path(c).name.removeprefix("event"))
                  for c, (nome, dono, _b) in mesa.nos.items() if dono == uniq}
            hub.leitura(chave)
            hub.reconciliar()
            lido = hub.leitura(chave)
            giro = no[NOMES["Motion Sensors"]]
            assert lido["gyro"] == {"x": giro, "y": -1.5, "z": 2.25}, (
                f"movimento.giroscopio pelo {via}")
            assert lido["accel"] == {"x": 0.125, "y": giro, "z": -1.0}, (
                f"movimento.acelerometro pelo {via}")
            dedo = no[NOMES["Touchpad"]]
            assert lido["touchpad"]["pontos"] == [
                {"slot": 0, "x": dedo, "y": 7, "id": 3},
                {"slot": 1, "x": 11, "y": dedo, "id": 4}], f"toque.touchpad.dedos pelo {via}"
    finally:
        hub.stop_all()


PASSO = 0.01


VOLTAS_EM_30_S = int(30 / 0.5)


class _NoDoLeitor:
    def __init__(self, caminho: str) -> None:
        self.path = caminho
        self.r, self.w = os.pipe()
        self._fds = [self.r, self.w]
        self.fd = self.r
        self.name = "dublê"

    def read(self) -> Any:
        os.read(self.r, 64)
        raise OSError(errno.ENODEV, "No such device")

    def absinfo(self, _codigo: int) -> Any:
        raise OSError(errno.EINVAL, "sem absinfo")

    def close(self) -> None:
        while self._fds:
            os.close(self._fds.pop())


class _AvisoContado:
    def __init__(self, pasta: Path, trava: threading.Lock) -> None:
        self.real = er.InputDirWatch(str(pasta))
        self.voltas = 0
        self.nasceu_em: int | None = None
        self.vista_em: int | None = None
        self._trava = trava

    @property
    def nasceu(self) -> bool:
        return self.real.nasceu

    def marcar_o_nascimento(self) -> None:
        self.nasceu_em = self.voltas

    def voltas_ate_ver(self) -> int | None:
        if self.nasceu_em is None or self.vista_em is None:
            return None
        return self.vista_em - self.nasceu_em

    def poll(self) -> bool:
        with self._trava:
            self.voltas += 1
            mudou = self.real.poll()
            if mudou and self.real.nasceu and self.nasceu_em is not None and self.vista_em is None:
                self.vista_em = self.voltas
            return mudou


def _esperar(condicao: Callable[[], bool], prazo: float = 5.0) -> bool:
    limite = time.monotonic() + prazo
    while not condicao():
        if time.monotonic() > limite:
            return False
        time.sleep(0.005)
    return True


LEITORES = {
    "Motion Sensors": (er.MotionSensorReader, "discover_dualsense_motion_evdevs"),
    "Touchpad": (er.TouchpadReader, "discover_dualsense_touchpad_evdevs"),
}


class _Cena:
    AUSENTE = "aa:bb:cc:00:00:04"

    def __init__(self, mesa: Mesa, monkeypatch: pytest.MonkeyPatch, marcador: str) -> None:
        self.mesa = mesa
        self.marcador = marcador
        self.buscas: list[float] = []
        self.buscas_concluidas = 0
        self.abertos: list[_NoDoLeitor] = []
        self.avisos: list[_AvisoContado] = []
        classe, descobridor = LEITORES[marcador]
        original = getattr(er, descobridor)

        self.na_busca: Callable[[], Any] | None = None

        def contar() -> dict[str, Path]:
            self.buscas.append(time.monotonic())
            achados: dict[str, Path] = original()
            self.buscas_concluidas += 1
            acao, self.na_busca = self.na_busca, None
            if acao is not None:
                acao()
            return achados

        def abrir(caminho: Any, **_kw: Any) -> _NoDoLeitor:
            no = _NoDoLeitor(str(caminho))
            self.abertos.append(no)
            return no

        def aviso() -> _AvisoContado:
            self.avisos.append(_AvisoContado(mesa.dev, mesa.nascimento))
            return self.avisos[-1]

        monkeypatch.setattr(er, descobridor, contar)
        monkeypatch.setattr(er, "abrir_input_device", abrir)
        monkeypatch.setattr(er, "_novo_aviso_de_entrada", aviso)
        self.no = next(
            c for c, (n, u, _b) in mesa.nos.items()
            if u == self.AUSENTE and n == NOMES[marcador]
        )
        self.leitor = classe(device_path=Path(self.no), target_uniq=self.AUSENTE.replace(":", ""))
        self.leitor._SELECT_TIMEOUT_S = PASSO  # type: ignore[misc]

    def abrir_e_perder(self) -> None:
        assert self.leitor.start()
        assert _esperar(lambda: len(self.abertos) == 1)
        self.mesa.remover(self.AUSENTE)
        os.write(self.abertos[0].w, b"x")
        assert _esperar(lambda: self.buscas_concluidas >= 1)

    def devolver(self, *, fechado: bool = True) -> str:
        if self.avisos:
            self.mesa.ao_nascer = self.avisos[-1].marcar_o_nascimento
        try:
            caminho = self.mesa.acrescentar(
                "event9201", NOMES[self.marcador], self.AUSENTE, 0x05
            )
        finally:
            self.mesa.ao_nascer = None
        if not fechado:
            Path(caminho).chmod(0o660)
        return caminho

    def parar(self) -> None:
        self.leitor.stop()
        for no in self.abertos:
            no.close()


@pytest.fixture(params=sorted(LEITORES))
def cena(mesa: Mesa, monkeypatch: pytest.MonkeyPatch, request: Any) -> Any:
    c = _Cena(mesa, monkeypatch, request.param)
    try:
        yield c
    finally:
        c.parar()


def test_sem_aviso_o_leitor_procura_uma_vez_em_30_s(cena):
    cena.abrir_e_perder()

    def trinta_segundos_ou_outra_busca() -> bool:
        voltas = cena.avisos[-1].voltas if cena.avisos else 0
        return voltas >= 1 + VOLTAS_EM_30_S or len(cena.buscas) > 1

    assert _esperar(trinta_segundos_ou_outra_busca, prazo=20.0)
    assert len(cena.buscas) == 1


def test_com_o_aviso_o_leitor_descobre_e_abre_na_hora(cena):
    cena.abrir_e_perder()
    assert _esperar(lambda: bool(cena.avisos))
    aviso = cena.avisos[-1]
    caminho = cena.devolver()
    assert _esperar(lambda: len(cena.abertos) == 2, prazo=5.0)
    assert cena.abertos[1].path == caminho
    assert len(cena.buscas) == 2
    voltas = aviso.voltas_ate_ver()
    assert voltas is not None
    assert voltas <= 3


def test_o_no_que_nasce_durante_a_procura_acorda_o_leitor(cena):
    cena.na_busca = cena.devolver
    cena.abrir_e_perder()
    assert _esperar(lambda: len(cena.abertos) == 2, prazo=5.0)
    assert cena.abertos[1].path == str(cena.mesa.dev / "event9201")


def test_o_controle_que_sai_nao_faz_o_ausente_procurar(cena):
    cena.abrir_e_perder()
    assert _esperar(lambda: bool(cena.avisos))
    aviso = cena.avisos[-1]
    cena.mesa.remover("aa:bb:cc:00:00:02")
    voltas = aviso.voltas
    assert _esperar(lambda: aviso.voltas >= voltas + 10, prazo=5.0)
    assert len(cena.buscas) == 1


def test_o_no_que_nasce_sem_permissao_e_achado_no_relogio(cena, monkeypatch, tmp_path):
    monkeypatch.setenv("HEFESTO_BROKER_SOCKET", str(tmp_path / "nao-ha.sock"))
    cena.abrir_e_perder()
    caminho = cena.devolver()
    assert _esperar(lambda: len(cena.buscas) >= 2, prazo=5.0)
    assert len(cena.abertos) == 1
    Path(caminho).chmod(0o660)
    assert _esperar(lambda: len(cena.abertos) == 2, prazo=5.0)


def test_o_teto_acorda_o_leitor_sem_aviso(cena):
    cena.leitor._TETO_SEM_AVISO_S = 20 * PASSO  # type: ignore[misc]
    cena.abrir_e_perder()
    assert _esperar(lambda: len(cena.buscas) >= 2, prazo=5.0)


def test_o_stop_acorda_o_leitor_que_espera(cena):
    cena.leitor._SELECT_TIMEOUT_S = 5.0  # type: ignore[misc]
    cena.abrir_e_perder()
    inicio = time.monotonic()
    cena.leitor.stop()
    assert time.monotonic() - inicio < 1.0


def _esperas_do_leitor(monkeypatch, nasce_na_volta: int) -> tuple[Any, list[float]]:
    pausas: list[float] = []
    voltas = iter(range(1, 100_000))
    monkeypatch.setattr(er, "prontos_para_ler", lambda _fds, s: pausas.append(s) or [])
    leitor = er.EvdevReader(device_path=Path("/dev/input/event29"), target_uniq="aabbcc000004")
    aviso = SimpleNamespace(poll=lambda: next(voltas) == nasce_na_volta)
    leitor._espera_sem_no = er._EsperaSemNo(aviso, leitor._PASSO_LOGO_S, leitor._LOGO_POR_S)
    return leitor, pausas


def test_o_no_que_renasce_logo_e_visto_sem_a_espera_inteira(monkeypatch):
    leitor, pausas = _esperas_do_leitor(monkeypatch, nasce_na_volta=6)
    assert er._esperar_o_no(leitor) is False
    assert len(pausas) == 6 and sum(pausas) <= 0.31


def test_o_controle_que_nao_volta_cai_no_passo_inteiro(monkeypatch):
    leitor, pausas = _esperas_do_leitor(monkeypatch, nasce_na_volta=100_000)
    assert er._esperar_o_no(leitor) is False
    assert leitor._SELECT_TIMEOUT_S < pausas[-1] <= 0.53 and len(pausas) <= 180


def test_o_controle_ausente_por_uma_hora_nao_acorda_mais_o_leitor(monkeypatch):
    leitor, pausas = _esperas_do_leitor(monkeypatch, nasce_na_volta=100_000)
    buscas: list[int] = []
    monkeypatch.setattr(leitor, "_find_device", lambda: buscas.append(1))
    while sum(pausas) < 3600.0:
        er._procurar_o_no(leitor)
        er._esperar_o_no(leitor)
    assert len(pausas) <= 7008 and len(buscas) <= 61


def test_a_busca_que_chega_antes_da_permissao_tenta_de_novo_logo(monkeypatch):
    leitor, pausas = _esperas_do_leitor(monkeypatch, nasce_na_volta=1)
    er._esperar_o_no(leitor)
    pausas.clear()
    er._esperar_o_no(leitor)
    assert sum(pausas) <= 0.06
    for _ in range(1, leitor._BUSCAS_DEPOIS_DO_AVISO):
        er._esperar_o_no(leitor)
    assert len(pausas) <= 140 and sum(pausas) >= 5.0


def test_o_no_que_nasce_na_espera_da_permissao_acorda_a_busca(monkeypatch):
    leitor, pausas = _esperas_do_leitor(monkeypatch, nasce_na_volta=4)
    leitor._espera_sem_no.acomodacao, leitor._espera_sem_no.backoff = 1, 4.0
    assert er._esperar_o_no(leitor) is False
    assert sum(pausas) <= 0.21


def test_quem_tem_endereco_nao_varre_todos_os_nos(mesa, monkeypatch):
    voltas: list[str] = []
    monkeypatch.setattr(er, "discover_gamepads", lambda **_k: voltas.append("volta") or [])
    assert er.localizar_node_por_identidade("aabbcc000099") is None
    assert voltas == []
    assert er.localizar_node_por_identidade("dev:/sys/devices/usb1") is None
    assert voltas == ["volta"]


class _AvisoDoHub:
    def __init__(self) -> None:
        self.mudou = False

    def poll(self) -> bool:
        mudou, self.mudou = self.mudou, False
        return mudou


@pytest.fixture
def registro() -> Any:
    from hefesto_dualsense4unix.core.virtual_motion import REGISTRO

    REGISTRO.limpar()
    yield REGISTRO
    REGISTRO.limpar()


def _hub(descobrir: Callable[[], dict[str, Any]]) -> Any:

    class _Leitor:
        grab_state = "off"

        def start(self) -> bool:
            return True

        def stop(self) -> None:
            pass

        def set_grab(self, grab: bool) -> bool:
            self.grab_state = "held" if grab else "off"
            return True

    hub = SensorHub(
        motion_factory=lambda _u, _n: _Leitor(),
        touch_factory=lambda _u, _n: _Leitor(),
        gamepad_factory=lambda _u, _n: _Leitor(),
        descobrir_motion=descobrir,
        descobrir_touch=dict,
        descobrir_gamepad=dict,
        auto_manutencao=False,
    )
    hub._watch = _AvisoDoHub()
    return hub


def test_o_hub_procura_a_peca_desligada_fora_da_mesa_uma_vez(registro):
    chamadas: list[int] = []

    def descobrir() -> dict[str, Any]:
        chamadas.append(1)
        return {"aa:bb:cc:00:00:01": "/dev/input/event9102"}

    hub = _hub(descobrir)
    registro.definir("aa:bb:cc:00:00:04", acelerometro=False)
    for _ in range(10):
        hub.reconciliar()
    assert len(chamadas) == 1


def test_o_hub_procura_de_novo_quando_a_pasta_muda_e_acha(registro):
    mesa_viva: dict[str, Any] = {"aa:bb:cc:00:00:01": "/dev/input/event9102"}
    chamadas: list[int] = []

    def descobrir() -> dict[str, Any]:
        chamadas.append(1)
        return dict(mesa_viva)

    hub = _hub(descobrir)
    registro.definir("aa:bb:cc:00:00:04", acelerometro=False)
    hub.reconciliar()
    hub.reconciliar()
    assert len(chamadas) == 1

    mesa_viva["aa:bb:cc:00:00:04"] = "/dev/input/event9111"
    hub._watch.mudou = True
    hub.reconciliar()

    assert hub.grab_do_movimento("aa:bb:cc:00:00:04") == "held"


def test_o_hub_procura_de_novo_na_volta_seguinte_a_mudanca(registro):
    mesa_viva: dict[str, Any] = {}
    hub = _hub(lambda: dict(mesa_viva))
    registro.definir("aa:bb:cc:00:00:04", acelerometro=False)
    hub.reconciliar()
    hub._watch.mudou = True
    hub.reconciliar()
    mesa_viva["aa:bb:cc:00:00:04"] = "/dev/input/event9111"
    hub.reconciliar()

    assert hub.grab_do_movimento("aa:bb:cc:00:00:04") == "held"


def test_o_hub_procura_a_peca_que_o_usuario_acabou_de_desligar(registro):
    chamadas: list[int] = []

    def descobrir() -> dict[str, Any]:
        chamadas.append(1)
        return {}

    hub = _hub(descobrir)
    registro.definir("aa:bb:cc:00:00:04", acelerometro=False)
    hub.reconciliar()
    registro.definir("aa:bb:cc:00:00:03", giroscopio=False)
    hub.reconciliar()
    assert len(chamadas) == 2


P1, P2 = UNIQS[0], UNIQS[1]


async def _porta(pasta: pathlib.Path, relogio: _Relogio) -> Porta:
    async def escritor(metodo: str, pedido: dict[str, Any]) -> Any:
        return {"status": "ok"}

    porta = Porta(pasta / "mods.sock", EventBus(), escritor=escritor,
                  o_jogo_escreve=lambda uniq, canal: False, uniq_do_posto=lambda: P1,
                  relogio=relogio, apelidos=ApelidosQueLembram())
    await porta.iniciar()
    porta.registrar("ficha", "exemplo", os.getpid(), ["ler:entradas", "ler:botoes"])
    return porta


async def _entrar(pasta: pathlib.Path, params: dict[str, Any]) -> _Extensao:
    ext = _Extensao(pasta / "mods.sock")
    await asyncio.to_thread(ext.pedir, "mod.ola", {"ficha": "ficha"})
    assinou = await asyncio.to_thread(ext.pedir, "eventos.assinar", params)
    assert "result" in assinou
    return ext


async def _nada() -> None:
    return None


class _Passivo:
    def __init__(self) -> None:
        self.snap = EvdevSnapshot()

    def snapshot(self) -> EvdevSnapshot:
        return self.snap

    def stop(self) -> None:
        ...


@pytest.mark.asyncio
@pytest.mark.parametrize("nativo", [True, False], ids=["nativo", "comum"])
@pytest.mark.parametrize("mesa", ["mista", "tres-adaptadores-e-um-cabo", "todos-no-cabo",
                                  "todos-no-bt", "um-so-no-cabo", "um-so-no-bt"])
async def test_o_aperto_de_cada_controle_chega_no_nativo_e_fora_dele(
    curto, monkeypatch, mesa, nativo,
):

    vias = MESAS[mesa]
    outros = UNIQS[1:len(vias)]
    via: Literal["usb", "bt"] = "bt" if vias[0] == "bt" else "usb"
    monkeypatch.setattr("hefesto_dualsense4unix.daemon.lifecycle.INPUT_GRACE_SEC", 0.0)
    monkeypatch.setattr("hefesto_dualsense4unix.daemon.lifecycle._a_fabrica_do_supervisor",
                        lambda: lambda daemon: None)
    hub = SensorHub(auto_manutencao=False)
    passivos = {u: _Passivo() for u in outros}
    hub._gamepad.update(passivos)
    monkeypatch.setattr(Daemon, "_garantir_sensor_hub", lambda self: hub)
    monkeypatch.setattr("hefesto_dualsense4unix.daemon.subsystems.poll._na_mesa",
                        lambda controller: list(outros))

    def estado(*botoes: str) -> ControllerState:
        return ControllerState(battery_pct=80, l2_raw=0, r2_raw=0, connected=True,
                               transport=via,
                               buttons_pressed=frozenset(botoes))

    controle = FakeController(transport=via, states=[estado()])
    relogio = _Relogio()
    porta = await _porta(curto, relogio)
    ext = await _entrar(curto, {"topicos": ["botoes"]})
    daemon = Daemon(controller=controle, bus=EventBus(), store=StateStore(), config=DaemonConfig(
        poll_hz=120, ipc_enabled=False, udp_enabled=False, autoswitch_enabled=False))
    daemon._mods_supervisor = SimpleNamespace(porta=porta, parar=_nada)
    rodando = asyncio.create_task(daemon.run())
    laco = asyncio.get_running_loop()
    contador = "input.settling.tick" if nativo else "poll.tick"

    async def tiques(n: int) -> None:
        alvo = daemon.store.counter(contador) + n
        while daemon.store.counter(contador) < alvo and laco.time() < prazo:
            await asyncio.sleep(0.01)

    try:
        prazo = laco.time() + 8.0
        while controle._idx < 1 and laco.time() < prazo:
            await asyncio.sleep(0.02)
        daemon._native_mode = nativo
        await tiques(3)
        controle._states, controle._idx = [estado("cross")], 0
        await tiques(3)
        controle._states, controle._idx = [estado()], 0
        await tiques(3)
        for uniq in outros:
            passivos[uniq].snap = EvdevSnapshot(buttons_pressed=frozenset({"cross"}))
            await tiques(3)
            passivos[uniq].snap = EvdevSnapshot()
            await tiques(3)
    finally:
        daemon.stop()
        await rodando
    eventos = await asyncio.to_thread(_drenar, ext)
    ext.fechar()
    await porta.parar()
    assert laco.time() < prazo
    for nome in (EventTopic.BUTTON_DOWN, EventTopic.BUTTON_UP):
        visto = [e["dados"]["uniq"] for e in eventos
                 if e["nome"] == nome and e["dados"]["botao"] == "cross"]
        assert visto == [None, *outros], (
            "combinacao.cabo_e_radio.entrada e combinacao.tres_na_mesa: "
            f"{mesa}/{'nativo' if nativo else 'comum'} {nome}: {visto}")


class _Leitor:
    def __init__(self, uniq: str) -> None:
        self.uniq = uniq
        self.grabs: list[bool] = []
        self.estado = TouchState()

    def start(self) -> bool:
        return True

    def stop(self) -> None:
        ...

    def snapshot(self) -> EvdevSnapshot:
        return EvdevSnapshot()

    def touch_state(self) -> TouchState:
        return self.estado

    def set_grab(self, querido: bool) -> None:
        self.grabs.append(querido)

    grab_state = "off"


def _hub_e3(relogio: _Relogio) -> SensorHub:
    nos = {u: f"/dev/input/de-mentira-{n}" for n, u in enumerate(UNIQS)}
    return SensorHub(
        motion_factory=lambda uniq, no: _Leitor(uniq),
        touch_factory=lambda uniq, no: _Leitor(uniq),
        gamepad_factory=lambda uniq, no: _Leitor(uniq),
        descobrir_motion=lambda: dict(nos),
        descobrir_touch=lambda: dict(nos),
        descobrir_gamepad=lambda: dict(nos),
        relogio=relogio,
        auto_manutencao=False,
    )


def _daemon(porta: Porta, hub: SensorHub) -> SimpleNamespace:
    numeros = {u: n + 1 for n, u in enumerate(UNIQS)}
    return SimpleNamespace(
        controller=_Backend(UNIQS, MESAS["mista"]),
        _coop_manager=None,
        _mods_supervisor=SimpleNamespace(porta=porta),
        _garantir_sensor_hub=lambda: hub,
        identity_registry=SimpleNamespace(
            numero_da_lampada=lambda uniq, assign=False: numeros.get(uniq)),
    )


_POSTO = ControllerState(battery_pct=80, l2_raw=0, r2_raw=0, connected=True,
                         transport="usb")


def _vivos(
    curto: pathlib.Path, params: dict[str, Any] | None, *,
    tela: str | None = None,
    tocar: bool = False,
) -> tuple[SensorHub, list[dict[str, Any]]]:
    relogio = _Relogio()

    async def corrida() -> tuple[SensorHub, list[dict[str, Any]]]:
        porta = await _porta(curto, relogio)
        hub = _hub_e3(relogio)
        daemon = _daemon(porta, hub)
        ext = await _entrar(curto, params) if params is not None else None
        try:
            for _ in range(10):
                relogio.t += 0.1
                if tela is not None:
                    hub.leitura(tela)
                entradas_de_todo_controle_no_servico(daemon, _POSTO)
                await asyncio.to_thread(hub.reconciliar)
                if tocar:
                    for leitor in hub._touch.values():
                        leitor.estado = TouchState(
                            touching=True, x=960, y=540,
                            pontos=(PontoDeToque(slot=0, x=960, y=540, identidade=1),))
            eventos = await asyncio.to_thread(_drenar, ext) if ext is not None else []
            return hub, [e["dados"] for e in eventos]
        finally:
            if ext is not None:
                ext.fechar()
            await porta.parar()

    return asyncio.run(corrida())


def test_quem_le_as_entradas_nao_segura_o_leitor_de_movimento_nem_o_de_toque(curto):
    sem, _ = _vivos(curto, None)
    com, _ = _vivos(curto, {"topicos": ["entradas"]})
    assert (len(sem._motion), len(sem._touch)) == (0, 0)
    assert (len(com._motion), len(com._touch)) == (len(sem._motion), len(sem._touch))


def test_o_dedo_que_o_hub_ja_le_pela_tela_chega_sem_segurar_nada(curto):
    hub, dados = _vivos(curto, {"topicos": ["entradas"]}, tela=P2, tocar=True)
    assert set(hub._touch) == {P2}
    assert {d["uniq"] for d in dados if d["dedos"]} == {P2}
    assert all(not leitor.grabs or not any(leitor.grabs) for leitor in hub._touch.values())


def test_quem_pede_os_dedos_segura_so_o_leitor_de_toque_e_sem_grab(curto):
    hub, dados = _vivos(curto, {"topicos": ["entradas"], "dedos": True}, tocar=True)
    assert set(hub._touch) == set(UNIQS)
    assert hub._motion == {}
    assert all(True not in leitor.grabs for leitor in hub._touch.values())
    assert {d["uniq"] for d in dados if d["dedos"] == [{"x": 0.5, "y": 0.5}]} == set(UNIQS)


def test_o_pedido_dos_dedos_so_vale_com_o_topico_entradas(curto):
    async def corrida() -> dict[str, Any]:
        porta = await _porta(curto, _Relogio())
        ext = _Extensao(curto / "mods.sock")
        try:
            await asyncio.to_thread(ext.pedir, "mod.ola", {"ficha": "ficha"})
            return await asyncio.to_thread(
                ext.pedir, "eventos.assinar", {"topicos": ["botoes"], "dedos": True})
        finally:
            ext.fechar()
            await porta.parar()

    resposta = asyncio.run(corrida())
    assert "error" in resposta and "entradas" in resposta["error"]["message"]


TETO = bp.CLOSE_JOIN_TIMEOUT_SEC


FOLGA = 0.35


def _report_do_radio(*, botao_do_mic: bool = False) -> bytes:
    corpo = bytearray(prr.INPUT_REPORT_BT_SIZE)
    corpo[0] = prr.INPUT_REPORT_BT
    if botao_do_mic:
        corpo[2 + prr.BUTTONS2_OFFSET] |= prr.MIC_BUTTON_BIT
    crc = prr.bt_crc32(bytes(corpo[:-4]), seed=prr.BT_INPUT_CRC_SEED)
    corpo[-4:] = crc.to_bytes(4, "little")
    return bytes(corpo)


class _No:
    def __init__(self) -> None:
        self.cond = threading.Condition()
        self.fila: deque[bytes] = deque()
        self.segurar_read = False
        self.segurar_write = False
        self.saiu = False
        self.bloqueante = True
        self.leitores = 0
        self.escritores = 0
        self.fechado = False
        self.liberado_com_uso = False
        self.writes_chamados = 0
        self.preso_no_read = threading.Event()
        self.preso_no_write = threading.Event()

    def soltar(self, report: bytes | None = None) -> None:
        with self.cond:
            if report is None:
                self.saiu = True
            else:
                self.fila.append(report)
                self.segurar_read = False
            self.cond.notify_all()

    def soltar_o_write(self) -> None:
        with self.cond:
            self.segurar_write = False
            self.cond.notify_all()


def _exigir(dev: Any) -> _No:
    if dev is None:
        raise TypeError(
            "initializer for ctype 'hid_device *' must be a cdata pointer, not NoneType"
        )
    assert isinstance(dev, _No)
    return dev


class _CDoHidapi:
    def __init__(self) -> None:
        self.ffi = hidapi_do_wrapper.ffi

    def hid_read(self, dev: Any, bufp: Any, length: int) -> int:
        no = _exigir(dev)
        return self.hid_read_timeout(dev, bufp, length, -1 if no.bloqueante else 0)

    def hid_read_timeout(self, dev: Any, bufp: Any, length: int, ms: int) -> int:
        no = _exigir(dev)
        with no.cond:
            no.leitores += 1
            try:
                while not no.fila and not no.saiu:
                    if not no.segurar_read and ms == 0:
                        return 0
                    no.preso_no_read.set()
                    no.cond.wait()
                if no.fila:
                    quadro = no.fila.popleft()
                    n = min(length, len(quadro))
                    self.ffi.memmove(bufp, quadro, n)
                    return n
                return -1
            finally:
                no.leitores -= 1

    def hid_write(self, dev: Any, bufp: Any, length: int) -> int:
        no = _exigir(dev)
        with no.cond:
            no.writes_chamados += 1
            no.escritores += 1
            try:
                while no.segurar_write and not no.saiu:
                    no.preso_no_write.set()
                    no.cond.wait()
                return -1 if no.saiu else length
            finally:
                no.escritores -= 1

    def hid_set_nonblocking(self, dev: Any, nonblock: int) -> int:
        _exigir(dev).bloqueante = not nonblock
        return 0

    def hid_close(self, dev: Any) -> None:
        no = _exigir(dev)
        with no.cond:
            if no.leitores or no.escritores:
                no.liberado_com_uso = True
            no.fechado = True

    def hid_error(self, dev: Any) -> Any:
        _exigir(dev)
        return self.ffi.NULL


class _Diario:
    def __init__(self) -> None:
        self.linhas: list[tuple[str, dict[str, Any]]] = []

    def _guardar(self, evento: str, **campos: Any) -> None:
        self.linhas.append((evento, campos))

    debug = info = warning = error = _guardar

    def eventos(self, nome: str) -> list[dict[str, Any]]:
        return [campos for evento, campos in self.linhas if evento == nome]


class _Ensaio:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.c = _CDoHidapi()
        self.diario = _Diario()
        self.nos: list[_No] = []
        self.devices: list[Any] = []
        self.threads: list[threading.Thread] = []
        monkeypatch.setattr(hidapi_do_wrapper, "hidapi", self.c)
        monkeypatch.setattr(bp, "logger", self.diario)

    def device(self, no: _No) -> Any:
        self.nos.append(no)
        dev = hidapi_do_wrapper.Device.__new__(hidapi_do_wrapper.Device)
        dev._device = no
        self.devices.append(dev)
        return dev

    def handle(self, no: _No, *, path: bytes = b"/dev/hidraw9") -> bp._PinnedPyDualSense:
        h = bp._PinnedPyDualSense(path, is_edge=False)
        h.device = self.device(no)
        h.is_edge = False
        h.light = DSLight()
        h.audio = DSAudio()
        h.triggerL = DSTrigger()
        h.triggerR = DSTrigger()
        h.state = DSState()
        h.battery = DSBattery()
        h.conType = ConnectionType.BT
        h.input_report_length = 78
        h.output_report_length = 78
        h.ds_thread = True
        h.connected = True
        h._throttle_sec = 0.002
        return h

    def subir(self, h: bp._PinnedPyDualSense) -> threading.Thread:
        t = threading.Thread(target=h.sendReport, daemon=True, name="régua")
        h.report_thread = t
        self.threads.append(t)
        t.start()
        return t

    def soltar_tudo(self) -> None:
        for no in self.nos:
            no.soltar()
            no.soltar_o_write()
        for t in self.threads:
            t.join(timeout=2.0)
        for dev in self.devices:
            dev._device = None


@pytest.fixture
def ensaio(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Ensaio]:
    b = _Ensaio(monkeypatch)
    try:
        yield b
    finally:
        b.soltar_tudo()


def _preso_no_read(ensaio: _Ensaio, no: _No) -> tuple[bp._PinnedPyDualSense, threading.Thread]:
    no.segurar_read = True
    h = ensaio.handle(no)
    t = ensaio.subir(h)
    assert no.preso_no_read.wait(2.0)
    return h, t


def _cronometrar(fn: Any) -> float:
    inicio = time.monotonic()
    fn()
    return time.monotonic() - inicio


def test_o_handle_so_fecha_depois_que_a_thread_sai(ensaio):
    no = _No()
    h, t = _preso_no_read(ensaio, no)

    gasto = _cronometrar(h.close)

    assert gasto <= TETO + FOLGA
    assert no.fechado is False
    assert t.is_alive()
    no.soltar()
    t.join(timeout=2.0)
    assert not t.is_alive()
    assert no.fechado is True
    assert no.liberado_com_uso is False
    assert ensaio.diario.eventos("report_thread_morreu_por_excecao") == []
    saidas = ensaio.diario.eventos("report_thread_saiu_e_fechou")
    assert len(saidas) == 1
    assert saidas[0]["path"] == b"/dev/hidraw9"
    assert saidas[0]["segundos"] >= TETO


def test_o_aviso_diz_onde_a_thread_estava(ensaio):
    no = _No()
    h, _t = _preso_no_read(ensaio, no)

    h.close()

    avisos = ensaio.diario.eventos("report_thread_nao_encerrou")
    assert len(avisos) == 1
    aviso = avisos[0]
    assert aviso["path"] == b"/dev/hidraw9"
    assert aviso["segundos"] >= TETO - 0.05
    assert "hid_read_timeout" in (aviso["onde"] or "")
    assert "segurando o handle" in aviso["detalhe"]


def test_depois_do_sinal_o_report_que_chega_e_jogado_fora(ensaio):
    no = _No()
    no.fila.append(_report_do_radio())
    h = ensaio.handle(no)
    t = ensaio.subir(h)
    for _ in range(400):
        if h._reports_aceitos >= 1 and no.writes_chamados >= 1:
            break
        time.sleep(0.005)
    assert h._reports_aceitos == 1
    no.preso_no_read.clear()
    with no.cond:
        no.segurar_read = True
    assert no.preso_no_read.wait(2.0)
    writes_antes = no.writes_chamados
    seq_antes = h._mic_mudo_seq

    h.close()
    with pytest.raises(OSError):
        h.writeReport([0x31] + [0] * 77)
    assert no.writes_chamados == writes_antes
    no.soltar(_report_do_radio(botao_do_mic=True))
    t.join(timeout=2.0)

    assert not t.is_alive()
    assert no.writes_chamados == writes_antes
    assert h._mic_mudo_seq == seq_antes
    saidas = ensaio.diario.eventos("report_thread_saiu_e_fechou")
    assert len(saidas) == 1 and saidas[0]["descartados"] == 1
    assert no.fechado is True and no.liberado_com_uso is False


def test_o_escritor_avulso_fecha_ao_sair_e_o_close_nao_espera_por_ele(ensaio):
    no = _No()
    h = ensaio.handle(no)
    h.report_thread = None
    no.segurar_write = True
    quadro = [0x31] + [0] * 77
    avulso = threading.Thread(target=lambda: h.writeReport(quadro), daemon=True)
    ensaio.threads.append(avulso)
    avulso.start()
    assert no.preso_no_write.wait(2.0)

    quem_fecha = threading.Thread(target=h.close, daemon=True)
    ensaio.threads.append(quem_fecha)
    inicio = time.monotonic()
    quem_fecha.start()
    quem_fecha.join(timeout=TETO + FOLGA)
    gasto = time.monotonic() - inicio

    assert not quem_fecha.is_alive(), f"o close() esperou o write ({gasto:.2f} s)"
    assert no.fechado is False
    no.soltar_o_write()
    avulso.join(timeout=2.0)
    assert no.fechado is True
    assert no.liberado_com_uso is False
    assert len(ensaio.diario.eventos("escrita_avulsa_saiu_e_fechou")) == 1
    chamados = no.writes_chamados
    with pytest.raises(OSError):
        h.writeReport(quadro)
    assert no.writes_chamados == chamados


def _mesa_presa(ensaio: _Ensaio, n: int) -> tuple[Any, list[_No], list[bp._PinnedPyDualSense]]:
    ctl = bp.PyDualSenseController()
    nos: list[_No] = []
    handles: list[bp._PinnedPyDualSense] = []
    for i in range(n):
        no = _No()
        no.segurar_read = True
        h = ensaio.handle(no, path=f"/dev/hidraw{20 + i}".encode())
        ensaio.subir(h)
        assert no.preso_no_read.wait(2.0)
        ctl._handles[f"aabbcc0000a{i}"] = h
        nos.append(no)
        handles.append(h)
    return ctl, nos, handles


def _os_que_sairam_param_e_fecham(
    ensaio: _Ensaio, nos: list[_No], handles: list[bp._PinnedPyDualSense]
) -> None:
    assert all(h.ds_thread is False for h in handles)
    for no in nos:
        no.soltar(_report_do_radio())
    for h in handles:
        assert h.report_thread is not None
        h.report_thread.join(timeout=2.0)
        assert not h.report_thread.is_alive()
    assert all(no.fechado for no in nos)
    assert not any(no.liberado_com_uso for no in nos)
    assert len(ensaio.diario.eventos("report_thread_saiu_e_fechou")) == len(handles)


def test_os_quatro_presos_param_num_teto_so(ensaio):
    ctl, nos, handles = _mesa_presa(ensaio, 4)

    gasto = _cronometrar(ctl.disconnect)

    assert gasto < 1.5 * TETO
    assert not any(no.fechado for no in nos)
    assert len(ensaio.diario.eventos("report_thread_nao_encerrou")) == 4
    _os_que_sairam_param_e_fecham(ensaio, nos, handles)


def test_os_dois_que_saem_no_hotplug_pagam_um_teto(ensaio):
    ctl, nos, handles = _mesa_presa(ensaio, 4)
    ficam = {"aabbcc0000a0", "aabbcc0000a1"}

    def _hotplug() -> None:
        with ctl._io_lock:
            ctl._close_handles(keep=ficam)

    gasto = _cronometrar(_hotplug)

    assert gasto < 1.5 * TETO
    assert set(ctl._handles) == ficam
    assert not any(no.fechado for no in nos)
    assert all(h.ds_thread is True for h in handles[:2])
    _os_que_sairam_param_e_fecham(ensaio, nos[2:], handles[2:])


def _find_device_de_mentira(
    ensaio: _Ensaio, monkeypatch: pytest.MonkeyPatch, *, com_report: bool = True
) -> list[_No]:
    criados: list[_No] = []

    def _achar(self: bp._PinnedPyDualSense) -> tuple[Any, bool]:
        no = _No()
        if com_report:
            no.fila.append(_report_do_radio())
        criados.append(no)
        return ensaio.device(no), False

    monkeypatch.setattr(bp._PinnedPyDualSense, "_pydualsense__find_device", _achar)
    return criados


def test_pelo_open_one_a_thread_e_daemon_e_tem_o_nome_do_no(ensaio, monkeypatch, tmp_path):
    pasta = tmp_path / "hidraw" / "hidraw5" / "device"
    pasta.mkdir(parents=True)
    (pasta / "uevent").write_text("HID_ID=0005:0000054C:00000CE6\n", encoding="utf-8")
    monkeypatch.setattr(bp, "RAIZ_CLASS_HIDRAW", str(tmp_path / "hidraw"))
    _find_device_de_mentira(ensaio, monkeypatch, com_report=False)
    ctl = bp.PyDualSenseController()

    handle = ctl._open_one(b"/dev/hidraw5", is_edge=False)

    assert handle is not None
    thread = handle.report_thread
    ensaio.threads.append(thread)
    assert thread.daemon is True
    assert thread.name == "hefesto-report-hidraw5"
    assert handle.conType is ConnectionType.BT
    handle.close()


def test_por_uma_thread_que_nao_e_daemon_a_report_thread_segue_daemon(ensaio, monkeypatch):
    _find_device_de_mentira(ensaio, monkeypatch)
    h = bp._PinnedPyDualSense(b"/dev/hidraw6", is_edge=False)
    quem_inicia = threading.Thread(target=h.init, daemon=False)
    quem_inicia.start()
    quem_inicia.join(timeout=2.0)

    thread = h.report_thread
    ensaio.threads.append(thread)
    assert thread.daemon is True
    assert thread.name == "hefesto-report-hidraw6"
    h.close()


def test_com_o_controle_falando_o_close_fecha_na_hora_sem_aviso(ensaio):
    no = _No()
    h = ensaio.handle(no)
    t = ensaio.subir(h)
    for _ in range(10):
        no.soltar(_report_do_radio())
        time.sleep(0.005)

    h.close()

    assert no.fechado is True
    assert not t.is_alive()
    assert no.liberado_com_uso is False
    assert ensaio.diario.eventos("report_thread_nao_encerrou") == []
    assert ensaio.diario.eventos("report_thread_morreu_por_excecao") == []
    assert ensaio.diario.eventos("report_thread_saiu_e_fechou") == []


def test_a_queda_do_radio_sai_limpa_e_o_close_nao_avisa(ensaio):
    no = _No()
    h, t = _preso_no_read(ensaio, no)

    no.soltar()
    t.join(timeout=2.0)
    assert not t.is_alive()
    assert h.connected is False
    h.close()

    assert no.fechado is True
    assert no.liberado_com_uso is False
    assert ensaio.diario.eventos("report_thread_nao_encerrou") == []
    assert ensaio.diario.eventos("report_thread_morreu_por_excecao") == []


class _PadDoJogo:
    def __init__(self, par: tuple[int, int], backend: str = "uhid") -> None:
        self.ff_last_sent = par
        self.backend = backend
        self.anotados: list[tuple[int, int]] = []

    def registrar_rumble_no_fisico(self, weak: int, strong: int) -> None:
        self.anotados.append((weak, strong))


def _mesa(tmp_path: Path, p1: _PadDoJogo | None = None, **outros: _PadDoJogo) -> _Mesa:
    mesa = _Mesa(tmp_path)
    mesa.daemon._gamepad_device = p1
    mesa.daemon._alto_falante_subsystem = None
    mesa.daemon.is_native_mode = lambda: False
    coop = CoopManager(mesa.daemon)
    for indice, (nome, pad) in enumerate(outros.items(), start=2):
        uniq = mesa.uniqs[int(nome[1]) - 1]
        coop._players[uniq] = _SecondaryPlayer(
            identity=uniq, evdev_path=f"/dev/input/event9{indice}", reader=None,  # type: ignore[arg-type]
            player_index=indice, vpad=pad,  # type: ignore[arg-type]
        )
    mesa.daemon._coop_manager = coop
    return mesa


def _ultimo(mesa: _Mesa, uniq: str) -> tuple[int | None, int | None]:
    motores = mesa.motores_de(uniq)
    fraco = [v for lado, v in motores if lado == "right"]
    forte = [v for lado, v in motores if lado == "left"]
    return (fraco[-1] if fraco else None, forte[-1] if forte else None)


async def _fixar(mesa: _Mesa, uniq: str | None, par: tuple[int, int] = (200, 200)) -> float:
    pedido: dict[str, object] = {"weak": par[0], "strong": par[1]}
    if uniq is not None:
        pedido["uniq"] = uniq
    assert (await mesa.server._handle_rumble_set(pedido))["status"] == "ok"
    return max(em or 0.0 for _w, _s, em in rumble.pares_fixados(mesa.config).values())


@pytest.mark.asyncio
@pytest.mark.parametrize("pad, esperado", [(None, (0, 0)), (_PadDoJogo((40, 0)), (12, 0))])
async def test_a_ociosidade_devolve_o_que_o_jogo_pede(tmp_path, pad, esperado):
    mesa = _mesa(tmp_path, pad)
    mesa.config.rumble_policy = "economia"
    p1 = mesa.uniqs[0]
    em = await _fixar(mesa, p1)

    rumble.reassert_rumble(mesa.daemon, em + 3.1)

    assert rumble.pares_fixados(mesa.config) == {}
    assert _ultimo(mesa, p1) == esperado
    if pad is None:
        assert getattr(mesa.handles[p1], "_rumble_stop_pending", False) is True
    else:
        assert pad.anotados == [esperado]


@pytest.mark.asyncio
@pytest.mark.parametrize("com_uniq", [True, False])
async def test_o_passthrough_devolve_o_que_o_jogo_pede(tmp_path, com_uniq):
    mesa = _mesa(tmp_path, _PadDoJogo((40, 0)))
    p1 = mesa.uniqs[0]
    await _fixar(mesa, p1 if com_uniq else None)

    pedido: dict[str, object] = {"enabled": True}
    if com_uniq:
        pedido["uniq"] = p1
    await mesa.server._handle_rumble_passthrough(pedido)

    assert mesa.config.rumble_active is None
    assert _ultimo(mesa, p1) == (40, 0)
    for outro in mesa.uniqs[1:]:
        assert _ultimo(mesa, outro) in ((None, None), (0, 0))


@pytest.mark.asyncio
async def test_o_parar_e_o_soltar_no_meio_do_jogo_devolvem_a_vibracao(tmp_path):
    mesa = _mesa(tmp_path, _PadDoJogo((0, 90), backend="uinput"))
    p1 = mesa.uniqs[0]
    await _fixar(mesa, p1)
    await mesa.server._handle_rumble_stop({"uniq": p1})
    assert _ultimo(mesa, p1) == (0, 0)

    await mesa.server._handle_rumble_passthrough({"enabled": True, "uniq": p1})

    assert _ultimo(mesa, p1) == (0, 90)


@pytest.mark.asyncio
async def test_p1_e_p2_na_mesma_mesa_voltam_cada_um_ao_seu_pedido(tmp_path):
    mesa = _mesa(tmp_path, _PadDoJogo((40, 0)), p2=_PadDoJogo((0, 90), backend="uinput"))
    p1, p2, p3 = mesa.uniqs[0], mesa.uniqs[1], mesa.uniqs[2]
    await _fixar(mesa, p1)
    em = await _fixar(mesa, p2, (150, 30))
    await _fixar(mesa, p3, (10, 10))

    await mesa.server._handle_rumble_passthrough({"enabled": True, "uniq": p2})
    assert _ultimo(mesa, p2) == (0, 90)
    assert set(rumble.pares_fixados(mesa.config)) == {p1, p3}

    mesa.limpar_motores()
    rumble.reassert_rumble(mesa.daemon, em + 3.1)

    assert _ultimo(mesa, p1) == (40, 0)
    assert _ultimo(mesa, p3) == (0, 0)
    assert mesa.motores_de(p2) == []


@pytest.mark.asyncio
async def test_o_par_da_mesa_inteira_fica_no_controle_que_outro_solta(tmp_path):
    mesa = _mesa(tmp_path, _PadDoJogo((40, 0)))
    p1 = mesa.uniqs[0]
    rumble.fixar_par(mesa.config, None, 200, 200, 1.0, so_este=True)
    rumble.fixar_par(mesa.config, p1, 100, 100, 2.0, so_este=True)

    await mesa.server._handle_rumble_passthrough({"enabled": True, "uniq": p1})

    assert mesa.motores_de(p1) == []


@pytest.mark.asyncio
async def test_o_perfil_com_passthrough_devolve_o_que_o_jogo_pede(tmp_path):
    mesa = _mesa(tmp_path)
    daemon = mesa.daemon_de_verdade()
    daemon._gamepad_device = _PadDoJogo((40, 0))
    p1, p2 = mesa.uniqs[0], mesa.uniqs[1]
    rumble.fixar_par(mesa.config, p1, 200, 200, 1.0, so_este=True)
    rumble.fixar_par(mesa.config, p2, 200, 200, 2.0, so_este=True)

    daemon.apply_profile_rumble_passthrough(True)

    assert mesa.config.rumble_active is None
    assert _ultimo(mesa, p1) == (40, 0)
    assert _ultimo(mesa, p2) == (0, 0)


@pytest.mark.asyncio
async def test_no_modo_nativo_a_soltura_nao_escreve(tmp_path):
    mesa = _mesa(tmp_path, _PadDoJogo((40, 0)))
    mesa.daemon.is_native_mode = lambda: True
    p1 = mesa.uniqs[0]
    rumble.fixar_par(mesa.config, p1, 200, 200, 1.0, so_este=True)

    rumble.reassert_rumble(mesa.daemon, 4.2)

    assert mesa.motores_de(p1) == []


class _HidDevice:
    def __init__(self) -> None:
        self.bloqueante = True


def _trocar_o_modo(dev: _HidDevice, nonblock: int) -> int:
    dev.bloqueante = not nonblock
    return 0


@pytest.fixture
def _o_c_do_hidapi_e6(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        hidapi, "hidapi", types.SimpleNamespace(hid_set_nonblocking=_trocar_o_modo)
    )


class _DevComFila:
    def __init__(self) -> None:
        self._device = _HidDevice()

    def read(self, _n: int) -> bytes:
        return bytes(_n)


@_com_o_c_do_hidapi_e6
def test_throttle_default_positivo():
    assert bp.REPORT_THREAD_THROTTLE_SEC > 0


@_com_o_c_do_hidapi_e6
def test_pinned_override_de_sendreport():
    import pydualsense

    assert (
        bp._PinnedPyDualSense.sendReport is not pydualsense.pydualsense.sendReport
    )


def _make_inst() -> bp._PinnedPyDualSense:
    inst = bp._PinnedPyDualSense.__new__(bp._PinnedPyDualSense)
    inst.input_report_length = 64
    inst.connected = True
    inst.ds_thread = True
    inst._throttle_sec = bp.REPORT_THREAD_THROTTLE_SEC
    inst._last_out_report = None
    inst._last_write_at = 0.0
    inst._last_change_at = float("-inf")
    inst._output_muted = False
    inst._rumble_active = False
    inst._rumble_stop_pending = False
    return inst


@_com_o_c_do_hidapi_e6
def test_sendreport_throttla_e_escreve_so_quando_muda(monkeypatch):
    inst = _make_inst()

    calls = {"read": 0, "write": 0, "sleep": 0}
    reports = [[0] * 64, [0] * 64, [1] + [0] * 63]

    class _FakeDev(_DevComFila):
        def read(self, _n: int) -> bytes:
            calls["read"] += 1
            return bytes(_n)

    inst.device = _FakeDev()

    def _count_write(_r: object, **_geracao: object) -> None:
        calls["write"] += 1

    monkeypatch.setattr(inst, "readInput", lambda _r: None)
    monkeypatch.setattr(inst, "prepareReport", lambda: reports[min(calls["sleep"], 2)])
    monkeypatch.setattr(inst, "writeReport", _count_write)

    def _fake_sleep(secs: float) -> None:
        assert secs == bp.REPORT_THREAD_THROTTLE_SEC
        calls["sleep"] += 1
        if calls["sleep"] >= 3:
            inst.ds_thread = False

    monkeypatch.setattr(bp.time, "sleep", _fake_sleep)

    inst.sendReport()

    assert calls["sleep"] == 3
    assert calls["read"] >= 3
    assert calls["write"] == 2


@_com_o_c_do_hidapi_e6
def test_sendreport_keepalive_reescreve_report_identico(monkeypatch):
    inst = _make_inst()

    calls = {"write": 0, "sleep": 0}
    now = {"t": 100.0}

    inst.device = _DevComFila()
    monkeypatch.setattr(inst, "readInput", lambda _r: None)
    monkeypatch.setattr(inst, "prepareReport", lambda: [0] * 64)
    def _count_write(_r: object, **_geracao: object) -> None:
        calls["write"] += 1

    monkeypatch.setattr(inst, "writeReport", _count_write)
    monkeypatch.setattr(bp.time, "monotonic", lambda: now["t"])

    def _fake_sleep(_secs: float) -> None:
        calls["sleep"] += 1
        now["t"] += bp.OUT_REPORT_KEEPALIVE_SEC + 0.01
        if calls["sleep"] >= 3:
            inst.ds_thread = False

    monkeypatch.setattr(bp.time, "sleep", _fake_sleep)

    inst.sendReport()

    assert calls["write"] == 3


@_com_o_c_do_hidapi_e6
def test_sendreport_mutado_nao_escreve_nem_keepalive(monkeypatch):
    inst = _make_inst()
    inst._output_muted = True

    calls = {"write": 0, "sleep": 0}
    now = {"t": 100.0}

    inst.device = _DevComFila()
    monkeypatch.setattr(inst, "readInput", lambda _r: None)
    monkeypatch.setattr(inst, "prepareReport", lambda: [0] * 64)

    def _count_write(_r: object, **_geracao: object) -> None:
        calls["write"] += 1

    monkeypatch.setattr(inst, "writeReport", _count_write)
    monkeypatch.setattr(bp.time, "monotonic", lambda: now["t"])

    def _fake_sleep(_secs: float) -> None:
        calls["sleep"] += 1
        now["t"] += bp.OUT_REPORT_KEEPALIVE_SEC + 0.01
        if calls["sleep"] >= 3:
            inst.ds_thread = False

    monkeypatch.setattr(bp.time, "sleep", _fake_sleep)

    inst.sendReport()

    assert calls["write"] == 0
    assert calls["sleep"] == 3


@_com_o_c_do_hidapi_e6
def test_set_output_mute_propaga_e_forca_reassert_ao_desmutar():
    ctl = bp.PyDualSenseController()

    class _FakeHandle:
        def __init__(self) -> None:
            self._output_muted = False
            self._last_out_report: list[int] | None = [1, 2, 3]

    h1, h2 = _FakeHandle(), _FakeHandle()
    ctl._handles = {"aa": h1, "bb": h2}  # type: ignore[dict-item]

    ctl.set_output_mute(True)
    assert h1._output_muted and h2._output_muted
    assert h1._last_out_report == [1, 2, 3]

    ctl.set_output_mute(False)
    assert not h1._output_muted and not h2._output_muted
    assert h1._last_out_report is None
    assert h2._last_out_report is None


@_com_o_c_do_hidapi_e6
def test_sendreport_encerra_em_oserror(monkeypatch):
    inst = bp._PinnedPyDualSense.__new__(bp._PinnedPyDualSense)
    inst.input_report_length = 64
    inst.connected = True
    inst.ds_thread = True

    class _BoomDev(_DevComFila):
        def read(self, _n: int) -> bytes:
            raise OSError("device foi embora")

    inst.device = _BoomDev()
    inst.sendReport()

    assert inst.connected is False
    assert inst.device._device.bloqueante is False


@_com_o_c_do_hidapi_e6
def test_o_ritmo_da_leitura_conta_so_quem_divide_o_adaptador(monkeypatch):
    from hefesto_dualsense4unix.integrations import radio_da_mesa

    chaves = [f"02fe0000000{n}" for n in range(1, 5)]
    transportes = dict(zip(chaves, ("usb", "bt", "bt", "bt"), strict=True))
    adaptadores = dict(zip(chaves, ("", "hci0", "hci1", "hci1"), strict=True))
    fios = {
        chave: types.SimpleNamespace(
            transporte=transportes[chave], _throttle_sec=0.0, _piso_de_escrita_sec=0.0)
        for chave in chaves
    }
    controlador = bp.PyDualSenseController
    monkeypatch.setattr(controlador, "_detect_transport", staticmethod(lambda fio: fio.transporte))
    monkeypatch.setattr(controlador, "_key_to_uniq", staticmethod(lambda chave: chave))
    monkeypatch.setattr(
        radio_da_mesa, "adaptador_por_uniq", lambda uniqs: {u: adaptadores[u] for u in uniqs}
    )
    backend = controlador.__new__(controlador)
    backend._handles = fios
    backend._aplicar_os_pisos_de_escrita_locked()
    um = bp.REPORT_THREAD_THROTTLE_SEC
    assert [fios[chave]._throttle_sec for chave in chaves] == [um, um, um * 2, um * 2]
    arvore = ast.parse(Path(str(bp.__file__)).read_text(encoding="utf-8"))
    quem_grava = {
        funcao.name
        for funcao in ast.walk(arvore)
        if isinstance(funcao, ast.FunctionDef)
        for no in ast.walk(funcao)
        if isinstance(no, ast.Assign | ast.AugAssign | ast.AnnAssign)
        for alvo in (no.targets if isinstance(no, ast.Assign) else [no.target])
        if isinstance(alvo, ast.Attribute) and alvo.attr == "_throttle_sec"
    }
    assert quem_grava == {"__init__", "_aplicar_os_pisos_de_escrita_locked"}


_SUFIXO_DE_FIXTURE = "c31af7"


def _uniq_realista() -> str:
    return "".join(_OUIS_REAIS_OCTETOS[0]) + _SUFIXO_DE_FIXTURE


def _texto_de_registros(registros: list[dict[str, Any]]) -> str:
    return "\n".join(
        " ".join(f"{k}={v}" for k, v in sorted(reg.items())) for reg in registros
    )


def _macs_sem_mascara(texto: str) -> list[str]:
    achados = []
    for m in MAC_COMPLETO_RE.finditer(texto):
        _oui, oct4, oct5 = _partes(m)
        if oct4 == "00" and oct5 == "00":
            continue
        achados.append(m.group(0))
    return achados


def _no_do_kernel(raiz: Path, uniq: str, capacity: str, status: str) -> Path:
    digitos = uniq.lower()
    endereco = ":".join(digitos[i : i + 2] for i in range(0, 12, 2))
    no = raiz / f"{PREFIXO_NO_KERNEL}{endereco}"
    no.mkdir(parents=True, exist_ok=True)
    (no / "capacity").write_text(capacity, encoding="utf-8")
    (no / "status").write_text(status, encoding="utf-8")
    return no


def _descreve(uniq: str, pct: int | None, *, conectado: bool = True) -> dict[str, Any]:
    return {
        "index": 0,
        "connected": conectado,
        "transport": "bt",
        "is_primary": True,
        "uniq": uniq,
        "battery_pct": pct,
    }


class TestFaixaEMascara:
    @pytest.mark.parametrize(
        ("pct", "esperado"),
        [
            (100, 100),
            (95, 90),
            (41, 40),
            (40, 40),
            (39, 30),
            (20, 20),
            (19, 15),
            (5, 5),
            (4, 0),
            (0, 0),
        ],
    )
    def test_faixa_e_a_maior_fronteira_menor_ou_igual(self, pct, esperado):
        assert faixa_de(pct) == esperado

    def test_sem_leitura_nao_tem_faixa(self):
        assert faixa_de(None) is None

    def test_todo_degrau_do_hardware_cruza_uma_fronteira(self):
        degraus = [0, *range(5, 100, 10), 100]
        faixas = [faixa_de(d) for d in degraus]
        assert len(set(faixas)) == len(faixas)

    def test_mascara_zera_os_octetos_4_e_5(self):
        mascarado = mascarar_endereco(_uniq_realista())
        octetos = mascarado.split(":")
        assert octetos[3] == "00" and octetos[4] == "00"
        assert octetos[:3] == list(_OUIS_REAIS_OCTETOS[0])
        assert octetos[5] == _SUFIXO_DE_FIXTURE[-2:]

    def test_mascara_aceita_as_duas_grafias(self):
        colado = _uniq_realista()
        com_separador = ":".join(colado[i : i + 2] for i in range(0, 12, 2))
        assert mascarar_endereco(colado) == mascarar_endereco(com_separador)

    @pytest.mark.parametrize("valor", [None, "", "/dev/hidraw3", "deda4", "zz"])
    def test_sem_endereco_reconhecivel_nao_inventa_identidade(self, valor):
        assert mascarar_endereco(valor) == SEM_ENDERECO

    def test_a_mascara_passa_pelo_portao_do_repositorio(self):
        assert _macs_sem_mascara(mascarar_endereco(_uniq_realista())) == []
        assert _macs_sem_mascara(_uniq_realista()) != []


class TestNoDoKernel:
    def test_le_capacidade_e_status(self, tmp_path):
        uniq = _uniq_realista()
        _no_do_kernel(tmp_path, uniq, "5\n", "Charging\n")
        assert ler_no_do_kernel(uniq, raiz=tmp_path) == (5, "Charging")

    def test_no_ausente_nao_levanta(self, tmp_path):
        assert ler_no_do_kernel(_uniq_realista(), raiz=tmp_path) == (None, None)

    def test_capacidade_ilegivel_vira_ausencia(self, tmp_path):
        uniq = _uniq_realista()
        _no_do_kernel(tmp_path, uniq, "vazio", "Discharging")
        assert ler_no_do_kernel(uniq, raiz=tmp_path) == (None, "Discharging")

    def test_endereco_invalido_nao_vira_caminho(self, tmp_path):
        assert ler_no_do_kernel("/dev/hidraw3", raiz=tmp_path) == (None, None)


class TestCadencia:
    def _diario(self, tmp_path: Path) -> DiarioDaBateria:
        return DiarioDaBateria(raiz=tmp_path)

    def test_primeira_leitura_abre_a_curva(self, tmp_path):
        uniq = _uniq_realista()
        _no_do_kernel(tmp_path, uniq, "95", "Discharging")
        diario = self._diario(tmp_path)
        with capture_logs() as registros:
            escritas = diario.observar([_descreve(uniq, 90)], 1000.0)
        assert escritas == 1
        assert registros[0]["event"] == "bateria_amostra"
        assert registros[0]["motivo"] == "abertura"
        assert registros[0]["pct_kernel"] == 95
        assert registros[0]["pct_handle"] == 90
        assert registros[0]["fonte"] == "kernel"

    def test_dentro_do_intervalo_nem_sonda(self, tmp_path):
        uniq = _uniq_realista()
        _no_do_kernel(tmp_path, uniq, "95", "Discharging")
        diario = self._diario(tmp_path)
        diario.observar([_descreve(uniq, 90)], 1000.0)
        _no_do_kernel(tmp_path, uniq, "5", "Discharging")
        with capture_logs() as registros:
            escritas = diario.observar([_descreve(uniq, 5)], 1000.0 + 1.0)
        assert escritas == 0 and registros == []

    def test_repouso_nao_escreve(self, tmp_path):
        uniq = _uniq_realista()
        _no_do_kernel(tmp_path, uniq, "95", "Discharging")
        diario = self._diario(tmp_path)
        diario.observar([_descreve(uniq, 90)], 1000.0)
        with capture_logs() as registros:
            escritas = diario.observar(
                [_descreve(uniq, 90)], 1000.0 + INTERVALO_SONDA_S
            )
        assert escritas == 0 and registros == []

    def test_queda_de_faixa_escreve_com_a_borda(self, tmp_path):
        uniq = _uniq_realista()
        _no_do_kernel(tmp_path, uniq, "15", "Discharging")
        diario = self._diario(tmp_path)
        diario.observar([_descreve(uniq, 15)], 1000.0)
        _no_do_kernel(tmp_path, uniq, "5", "Discharging")
        with capture_logs() as registros:
            diario.observar([_descreve(uniq, 5)], 1000.0 + INTERVALO_SONDA_S)
        assert registros[0]["motivo"] == "faixa"
        assert registros[0]["borda"] == "queda"
        assert registros[0]["faixa"] == 5

    def test_subida_de_faixa_escreve_com_a_borda(self, tmp_path):
        uniq = _uniq_realista()
        _no_do_kernel(tmp_path, uniq, "5", "Charging")
        diario = self._diario(tmp_path)
        diario.observar([_descreve(uniq, 5)], 1000.0)
        _no_do_kernel(tmp_path, uniq, "15", "Charging")
        with capture_logs() as registros:
            diario.observar([_descreve(uniq, 15)], 1000.0 + INTERVALO_SONDA_S)
        assert registros[0]["motivo"] == "faixa"
        assert registros[0]["borda"] == "subida"

    def test_borda_do_cabo_escreve_mesmo_sem_mudar_de_faixa(self, tmp_path):
        uniq = _uniq_realista()
        _no_do_kernel(tmp_path, uniq, "5", "Discharging")
        diario = self._diario(tmp_path)
        diario.observar([_descreve(uniq, 5)], 1000.0)
        _no_do_kernel(tmp_path, uniq, "5", "Charging")
        with capture_logs() as registros:
            diario.observar([_descreve(uniq, 5)], 1000.0 + INTERVALO_SONDA_S)
        assert registros[0]["motivo"] == "status"
        assert registros[0]["borda"] == "subida"
        assert registros[0]["status"] == "Charging"

    def test_ancora_prova_que_o_instrumento_seguia_vivo(self, tmp_path):
        uniq = _uniq_realista()
        _no_do_kernel(tmp_path, uniq, "95", "Discharging")
        diario = self._diario(tmp_path)
        agora = 1000.0
        diario.observar([_descreve(uniq, 95)], agora)
        vistos: list[dict[str, Any]] = []
        with capture_logs() as registros:
            passos = int(INTERVALO_ANCORA_S / INTERVALO_SONDA_S) + 1
            for i in range(1, passos + 1):
                diario.observar([_descreve(uniq, 95)], agora + i * INTERVALO_SONDA_S)
            vistos = list(registros)
        assert len(vistos) == 1
        assert vistos[0]["motivo"] == "ancora"

    def test_sessao_de_dezesseis_horas_cabe_em_dezenas_de_linhas(self, tmp_path):
        uniq = _uniq_realista()
        diario = self._diario(tmp_path)
        agora = 1000.0
        sondas = int(16 * 3600 / INTERVALO_SONDA_S)
        degraus = [100, *range(95, 0, -10), 0]
        with capture_logs() as registros:
            for i in range(sondas):
                pct = degraus[min(i * len(degraus) // sondas, len(degraus) - 1)]
                _no_do_kernel(tmp_path, uniq, str(pct), "Discharging")
                diario.observar([_descreve(uniq, pct)], agora + i * INTERVALO_SONDA_S)
            escritas = len(registros)
        assert escritas <= 60
        assert escritas >= len(degraus)

    def test_sem_uniq_nao_escreve_linha_orfa(self, tmp_path):
        diario = self._diario(tmp_path)
        with capture_logs() as registros:
            escritas = diario.observar([_descreve(None, 50)], 1000.0)  # type: ignore[arg-type]
        assert escritas == 0 and registros == []

    def test_sem_nenhuma_regua_nao_afirma_nada(self, tmp_path):
        diario = self._diario(tmp_path)
        with capture_logs() as registros:
            escritas = diario.observar([_descreve(_uniq_realista(), None)], 1000.0)
        assert escritas == 0 and registros == []

    def test_sem_no_do_kernel_a_regua_e_o_handle(self, tmp_path):
        diario = self._diario(tmp_path)
        with capture_logs() as registros:
            diario.observar([_descreve(_uniq_realista(), 42)], 1000.0)
        assert registros[0]["fonte"] == "handle"
        assert registros[0]["pct_kernel"] is None
        assert registros[0]["pct_handle"] == 42


class TestQueda:
    def test_ultima_carga_conhecida_com_a_idade(self, tmp_path):
        uniq = _uniq_realista()
        no = _no_do_kernel(tmp_path, uniq, "5", "Discharging")
        diario = DiarioDaBateria(raiz=tmp_path)
        diario.observar([_descreve(uniq, 5)], 1000.0)
        (no / "capacity").unlink()
        (no / "status").unlink()
        no.rmdir()
        with capture_logs() as registros:
            escritas = diario.registrar_queda("probe_offline", 1042.0)
        assert escritas == 1
        assert registros[0]["event"] == "bateria_na_queda"
        assert registros[0]["pct_kernel"] == 5
        assert registros[0]["status"] == "Discharging"
        assert registros[0]["idade_s"] == 42.0
        assert registros[0]["motivo"] == "probe_offline"

    def test_no_vivo_na_queda_vale_mais_que_o_cache(self, tmp_path):
        uniq = _uniq_realista()
        _no_do_kernel(tmp_path, uniq, "15", "Discharging")
        diario = DiarioDaBateria(raiz=tmp_path)
        diario.observar([_descreve(uniq, 15)], 1000.0)
        _no_do_kernel(tmp_path, uniq, "5", "Discharging")
        with capture_logs() as registros:
            diario.registrar_queda("probe_offline", 1029.0)
        assert registros[0]["pct_kernel"] == 5
        assert registros[0]["idade_s"] == 0.0

    def test_queda_sem_leitura_nenhuma_nao_fica_calada(self, tmp_path):
        diario = DiarioDaBateria(raiz=tmp_path)
        with capture_logs() as registros:
            escritas = diario.registrar_queda("probe_offline", 1000.0)
        assert escritas == 1
        assert registros[0]["event"] == "bateria_na_queda"
        assert registros[0]["pct_kernel"] is None
        assert registros[0]["controle"] == SEM_ENDERECO

    def test_a_queda_dupla_nao_desmente_a_primeira_linha(self, tmp_path):
        uniq = _uniq_realista()
        no = _no_do_kernel(tmp_path, uniq, "5", "Discharging")
        diario = DiarioDaBateria(raiz=tmp_path)
        diario.observar([_descreve(uniq, 5)], 1000.0)
        (no / "capacity").unlink()
        (no / "status").unlink()
        no.rmdir()
        with capture_logs() as registros:
            diario.registrar_queda("poll_read_failed", 1010.0)
            diario.registrar_queda("probe_offline", 1012.0)
        quedas = [r for r in registros if r["event"] == "bateria_na_queda"]
        assert len(quedas) == 1
        assert quedas[0]["pct_kernel"] == 5
        with capture_logs() as registros:
            diario.registrar_queda("probe_offline", 1010.0 + JANELA_DEDUP_QUEDA_S + 1)
        assert len(registros) == 1
        assert registros[0]["pct_kernel"] is None

    def test_controle_que_some_com_outro_de_pe_deixa_rastro(self, tmp_path):
        um = _uniq_realista()
        outro = "".join(_OUIS_REAIS_OCTETOS[1]) + "b21e04"
        _no_do_kernel(tmp_path, um, "35", "Discharging")
        _no_do_kernel(tmp_path, outro, "85", "Discharging")
        diario = DiarioDaBateria(raiz=tmp_path)
        diario.observar([_descreve(um, 35), _descreve(outro, 85)], 1000.0)
        with capture_logs() as registros:
            diario.observar([_descreve(outro, 85)], 1000.0 + INTERVALO_SONDA_S)
        quedas = [r for r in registros if r["event"] == "bateria_na_queda"]
        assert len(quedas) == 1
        assert quedas[0]["motivo"] == "sumiu_do_backend"
        assert quedas[0]["controle"] == mascarar_endereco(um)

    def test_contadores_do_store(self, tmp_path):

        uniq = _uniq_realista()
        _no_do_kernel(tmp_path, uniq, "5", "Discharging")
        store = StateStore()
        diario = DiarioDaBateria(raiz=tmp_path, store=store)
        diario.observar([_descreve(uniq, 5)], 1000.0)
        diario.registrar_queda("probe_offline", 1000.0)
        contadores = store.snapshot().counters
        assert contadores.get("battery.journal.sample") == 1
        assert contadores.get("battery.journal.drop") == 1


class TestEnderecoNaoVaza:
    def test_amostra_nao_leva_o_endereco_cru(self, tmp_path):
        uniq = _uniq_realista()
        _no_do_kernel(tmp_path, uniq, "5", "Discharging")
        diario = DiarioDaBateria(raiz=tmp_path)
        with capture_logs() as registros:
            diario.observar([_descreve(uniq, 5)], 1000.0)
        texto = _texto_de_registros(registros)
        assert _macs_sem_mascara(texto) == []
        assert mascarar_endereco(uniq) in texto
        assert _SUFIXO_DE_FIXTURE[:4] not in texto

    def test_queda_nao_leva_o_endereco_cru(self, tmp_path):
        uniq = _uniq_realista()
        _no_do_kernel(tmp_path, uniq, "5", "Discharging")
        diario = DiarioDaBateria(raiz=tmp_path)
        diario.observar([_descreve(uniq, 5)], 1000.0)
        with capture_logs() as registros:
            diario.registrar_queda("probe_offline", 1030.0)
        texto = _texto_de_registros(registros)
        assert _macs_sem_mascara(texto) == []
        assert mascarar_endereco(uniq) in texto


class TestFiacao:
    def test_o_daemon_sonda_a_bateria(self, tmp_path):

        uniq = _uniq_realista()
        _no_do_kernel(tmp_path, uniq, "5", "Discharging")
        fc = FakeController()
        fc.describe_controllers = lambda: [_descreve(uniq, 5)]  # type: ignore[method-assign]
        daemon = Daemon(controller=fc, config=DaemonConfig())
        daemon._diario_bateria = DiarioDaBateria(raiz=tmp_path, store=daemon.store)
        with capture_logs() as registros:
            daemon._amostrar_bateria(1000.0)
        amostras = [r for r in registros if r["event"] == "bateria_amostra"]
        assert len(amostras) == 1
        assert amostras[0]["pct_kernel"] == 5

    @pytest.mark.asyncio
    async def test_o_poll_loop_chama_a_sonda(self, monkeypatch):

        chamadas: list[float] = []
        monkeypatch.setattr(
            Daemon,
            "_amostrar_bateria",
            lambda self, agora: chamadas.append(agora),
            raising=True,
        )
        estados = [
            ControllerState(
                battery_pct=80, l2_raw=0, r2_raw=0, connected=True, transport="bt"
            )
            for _ in range(200)
        ]
        daemon = Daemon(
            controller=FakeController(transport="bt", states=estados),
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
        limite = time.monotonic() + 5.0
        while not chamadas and time.monotonic() < limite:
            await asyncio.sleep(0.01)
        daemon.stop()
        await run_task
        assert chamadas

    @pytest.mark.asyncio
    async def test_erro_de_leitura_tambem_registra_a_carga(self, tmp_path):

        uniq = _uniq_realista()
        _no_do_kernel(tmp_path, uniq, "5", "Discharging")

        class _LeituraQueMorre(FakeController):
            def __init__(self) -> None:
                super().__init__(
                    transport="bt",
                    states=[
                        ControllerState(
                            battery_pct=5,
                            l2_raw=0,
                            r2_raw=0,
                            connected=True,
                            transport="bt",
                        )
                    ],
                )
                self.leituras = 0

            def read_state(self) -> ControllerState:
                self.leituras += 1
                if self.leituras > 2:
                    raise OSError("[Errno 19] No such device")
                return super().read_state()

        daemon = Daemon(
            controller=_LeituraQueMorre(),
            config=DaemonConfig(
                poll_hz=200,
                ipc_enabled=False,
                udp_enabled=False,
                autoswitch_enabled=False,
                mouse_emulation_enabled=False,
                keyboard_emulation_enabled=False,
            ),
        )
        daemon._diario_bateria = DiarioDaBateria(raiz=tmp_path, store=daemon.store)
        daemon._diario_bateria.observar([_descreve(uniq, 5)], 0.0)

        with capture_logs() as registros:
            run_task = asyncio.create_task(daemon.run())
            for _ in range(1000):
                await asyncio.sleep(0.01)
                if any(r["event"] == "bateria_na_queda" for r in registros):
                    break
            daemon.stop()
            await run_task
        quedas = [r for r in registros if r["event"] == "bateria_na_queda"]
        assert quedas
        assert quedas[0]["motivo"] == "poll_read_failed"
        assert quedas[0]["pct_kernel"] == 5

    def test_backend_sem_describe_nao_derruba_o_poll_loop(self, tmp_path):

        daemon = Daemon(controller=SimpleNamespace())  # type: ignore[arg-type]
        daemon._amostrar_bateria(1000.0)

    def test_borda_de_desconexao_registra_a_carga(self, tmp_path):
        from hefesto_dualsense4unix.daemon import connection

        uniq = _uniq_realista()
        _no_do_kernel(tmp_path, uniq, "5", "Discharging")
        diario = DiarioDaBateria(raiz=tmp_path)
        diario.observar([_descreve(uniq, 5)], 1000.0)

        conexoes = iter([True, False, False, False])
        parada = iter([False, True, True, True])
        stop_event = asyncio.Event()
        stop_event.set()
        publicados: list[tuple[str, Any]] = []

        daemon = SimpleNamespace(
            controller=SimpleNamespace(
                connect=lambda: None,
                is_connected=lambda: next(conexoes),
                get_transport=lambda: "bt",
                primary_uniq=uniq,
            ),
            bus=SimpleNamespace(
                publish=lambda topico, carga: publicados.append((topico, carga))
            ),
            config=None,
            store=None,
            _stop_event=stop_event,
            _is_stopping=lambda: next(parada),
            _arm_input_grace=lambda: None,
            _diario_bateria=diario,
        )

        async def _run_blocking(fn: Any, *args: Any) -> Any:
            return fn(*args)

        daemon._run_blocking = _run_blocking
        watch = SimpleNamespace(poll=lambda: False)

        with capture_logs() as registros:
            asyncio.run(connection.reconnect_loop(daemon, input_watch=watch))

        quedas = [r for r in registros if r["event"] == "bateria_na_queda"]
        assert quedas
        assert quedas[0]["pct_kernel"] == 5
        assert quedas[0]["motivo"] == "probe_offline"
        assert _macs_sem_mascara(_texto_de_registros(registros)) == []
        assert [c["uniq"] for t, c in publicados if t == "controller.disconnected"] == [uniq]


def test_faixas_estao_ordenadas_e_cobrem_a_escala():
    assert list(FAIXAS) == sorted(set(FAIXAS))
    assert FAIXAS[0] == 0 and FAIXAS[-1] == 100


ONZE_DEGRAUS_DA_BATERIA = frozenset({*range(5, 100, 10), 100})


@pytest.mark.parametrize(
    ("tipo", "tamanho", "numero", "byte_da_bateria"),
    [(ConnectionType.USB, 64, 0x01, 53), (ConnectionType.BT, 78, 0x31, 54)],
    ids=["cabo", "rádio"],
)
def test_a_bateria_que_o_hefesto_le_sai_do_byte_do_proprio_transporte(
    tipo, tamanho, numero, byte_da_bateria
):
    h = bp._PinnedPyDualSense(b"/dev/hidraw9", is_edge=False)
    h.state, h.battery, h.conType = DSState(), DSBattery(), tipo
    h.is_edge, h.last_states = False, None
    backend = PyDualSenseController.__new__(PyDualSenseController)
    lido: dict[int, dict[str, object]] = {}
    for status in range(0x30):
        report = bytearray(tamanho)
        report[0] = numero
        report[byte_da_bateria] = status
        h.readInput(report)
        lido[status] = backend._carga(h, True)
    assert {c["battery_pct"] for c in lido.values()} == ONZE_DEGRAUS_DA_BATERIA, (
        "energia.bateria.degraus: o aparelho só diz onze níveis"
    )
    assert lido[0x15] == {"battery_pct": 55, "battery_state": "carregando"}, (
        "energia.bateria.leitura_hefesto"
    )
    assert [lido[s]["battery_state"] for s in (0x09, 0x19, 0x29)] == [
        "descarregando", "carregando", "cheio"
    ], "energia.bateria.percentual"


FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "state_full_quatro_controles.json"
)


UNIQS_E8: list[str] = [
    c["uniq"] for c in json.loads(FIXTURE.read_text(encoding="utf-8"))["controllers"]
]


PRIMEIRO, SEGUNDO = UNIQS_E8[0], UNIQS_E8[1]


def _key_de(uniq: str) -> str:
    return ":".join(uniq[i : i + 2] for i in range(0, 12, 2)).upper()


class _FakeTrigger:
    def __init__(self) -> None:
        self.mode = 0
        self.forces = [0] * 7

    def setForce(self, idx: int, value: int) -> None:  # noqa: N802
        self.forces[idx] = value


class _FakeHandleE8:
    def __init__(self) -> None:
        self.connected = True
        self.conType = type("CT", (), {"name": "USB"})()
        self.light = type("L", (), {"setColorI": lambda self, r, g, b: None})()
        self.triggerL = _FakeTrigger()
        self.triggerR = _FakeTrigger()

    def setLeftMotor(self, intensity: int) -> None:  # noqa: N802
        return

    def setRightMotor(self, intensity: int) -> None:  # noqa: N802
        return


class _DaemonDeMentira:
    def __init__(self, nativo: bool = False) -> None:
        self._nativo = nativo

    def is_native_mode(self) -> bool:
        return self._nativo


def _mesa_e8(tmp_path: Path, quantos: int, *, nativo: bool = False) -> tuple[IpcServer, Any]:
    reader = EvdevReader(device_path=None)
    reader._device_path = None
    backend = PyDualSenseController(evdev_reader=reader)
    backend._handles = {  # type: ignore[assignment]
        _key_de(u): _FakeHandleE8() for u in UNIQS_E8[:quantos]
    }
    if quantos:
        backend._primary_key = _key_de(PRIMEIRO)
    if nativo:
        backend.set_output_mute(True)
    store = StateStore()
    store.update_controller_state(
        ControllerState(
            battery_pct=100, l2_raw=0, r2_raw=0, connected=bool(quantos), transport="usb"
        )
    )
    server = IpcServer(
        controller=backend,
        store=store,
        profile_manager=ProfileManager(controller=backend, store=store),
        socket_path=tmp_path / "conserto_1_4.sock",
        daemon=_DaemonDeMentira(nativo),
    )
    return server, backend


_RIGIDO = {"side": "left", "mode": "Rigid", "params": [5, 200]}


class TestDefeitoBARotaClassicaDiziaVazioTendoEscrito:
    @pytest.mark.asyncio
    async def test_com_dois_na_mesa_diz_os_dois(self, tmp_path):
        server, _b = _mesa_e8(tmp_path, 2)
        resposta = await server._handle_trigger_set(dict(_RIGIDO))
        assert resposta["aplicado_em"] == [PRIMEIRO, SEGUNDO]
        assert resposta["guardado_em"] == []

    @pytest.mark.asyncio
    async def test_o_desligar_sem_uniq_tambem_diz(self, tmp_path):
        server, _b = _mesa_e8(tmp_path, 2)
        resposta = await server._handle_trigger_reset({"side": "both"})
        assert resposta["aplicado_em"] == [PRIMEIRO, SEGUNDO]
        assert resposta["guardado_em"] == []

    @pytest.mark.asyncio
    async def test_o_gatilho_continua_saindo_de_verdade(self, tmp_path):
        server, backend = _mesa_e8(tmp_path, 2)
        await server._handle_trigger_set(dict(_RIGIDO))
        for handle in backend._handles.values():
            assert handle.triggerL.mode != 0, "a rota clássica ainda ESCREVE"
        assert backend._desired_default.trigger_left is not None
        assert backend._desired_by_uniq == {}, (
            "e continua NIVELANDO: nenhum override por-uniq foi criado. É por "
            "isto que o espelho literal do `led.set` (`_registrar_em_todos`) "
            "não serve aqui — ele mudaria a ESCRITA, não a resposta"
        )


class TestOQueARotaClassicaSeRecusaAAfirmar:
    @pytest.mark.asyncio
    async def test_em_modo_nativo_nao_diz_aplicado(self, tmp_path):
        server, _b = _mesa_e8(tmp_path, 2, nativo=True)
        resposta = await server._handle_trigger_set(dict(_RIGIDO))
        assert resposta["aplicado_em"] == []
        assert resposta["guardado_em"] == [], (
            "e nem promete: o broadcast nivela e não carimba dono, então não "
            "há promessa POR CONTROLE a publicar"
        )

    @pytest.mark.asyncio
    async def test_com_a_mesa_vazia_nao_inventa_ninguem(self, tmp_path):
        server, _b = _mesa_e8(tmp_path, 0)
        resposta = await server._handle_trigger_set(dict(_RIGIDO))
        assert resposta["aplicado_em"] == []
        assert resposta["guardado_em"] == []

    @pytest.mark.asyncio
    async def test_com_o_seletor_mirando_um_diz_so_ele(self, tmp_path):
        server, backend = _mesa_e8(tmp_path, 2)
        backend.set_output_target(1)
        resposta = await server._handle_trigger_set(dict(_RIGIDO))
        assert resposta["aplicado_em"] == [SEGUNDO]
        assert resposta["guardado_em"] == []

    @pytest.mark.asyncio
    async def test_backend_que_nao_sabe_onde_o_seletor_esta_nao_afirma(self, tmp_path):

        class _SabeQuemMasNaoOndeMira(FakeController):
            def describe_controllers(self) -> list[dict[str, object]]:
                return [
                    {"index": 0, "connected": True, "uniq": PRIMEIRO},
                    {"index": 1, "connected": True, "uniq": SEGUNDO},
                ]

        fc = _SabeQuemMasNaoOndeMira(transport="usb")
        fc.connect()
        assert not hasattr(fc, "get_output_target_index")
        store = StateStore()
        server = IpcServer(
            controller=fc,
            store=store,
            profile_manager=ProfileManager(controller=fc, store=store),
            socket_path=tmp_path / "sem_seletor.sock",
            daemon=_DaemonDeMentira(),
        )
        resposta = await server._handle_trigger_set(dict(_RIGIDO))
        assert resposta["aplicado_em"] == []
        assert resposta["guardado_em"] == []


class TestDefeitoDOPadraoOtimistaDoMapa:
    def test_palavra_desconhecida_nao_vira_aplicado(self):
        assert IpcServer._destinos_por_uniq("chegou_amanha", PRIMEIRO) == ([], [])

    def test_as_cinco_palavras_de_hoje_continuam_como_estavam(self):
        assert IpcServer._destinos_por_uniq("escreveu", PRIMEIRO) == ([PRIMEIRO], [])
        assert IpcServer._destinos_por_uniq("registrado", PRIMEIRO) == ([], [PRIMEIRO])
        assert IpcServer._destinos_por_uniq("sem_alvo", PRIMEIRO) == ([], [])
        assert IpcServer._destinos_por_uniq("nada_a_fazer", PRIMEIRO) == ([], [])
        assert IpcServer._destinos_por_uniq("falhou", PRIMEIRO) == ([], [])

    def test_o_backend_mudo_continua_com_a_resposta_historica(self):
        assert IpcServer._destinos_por_uniq(None, PRIMEIRO) == ([], [])


NODE = Path("/dev/input/event265")


class _DevOcupado:
    def __init__(self, ocupado: bool = True) -> None:
        self.ocupado = ocupado
        self.grabs = 0
        self.ungrabs = 0

    def grab(self) -> None:
        self.grabs += 1
        if self.ocupado:
            raise OSError(errno.EBUSY, "Dispositivo ou recurso está ocupado")

    def ungrab(self) -> None:
        self.ungrabs += 1


class _Store:
    def __init__(self) -> None:
        self.bumps: list[str] = []

    def bump(self, chave: str) -> None:
        self.bumps.append(chave)


class _Config:
    def __init__(self, emulacao: bool = True) -> None:
        self.gamepad_emulation_enabled = emulacao


class _Controller:
    def __init__(self, evdev: Any) -> None:
        self._evdev = evdev


class _Vpad:
    _started = True


class _Daemon:
    def __init__(
        self,
        evdev: Any,
        *,
        emulacao: bool = True,
        nativo: bool = False,
        vpad: Any = None,
    ) -> None:
        self.controller = _Controller(evdev)
        self.config = _Config(emulacao)
        self.store = _Store()
        self._gamepad_device = _Vpad() if vpad is None else vpad
        self._nativo = nativo

    def is_native_mode(self) -> bool:
        return self._nativo


def _reader_com_grab_recusado(dev: _DevOcupado) -> EvdevReader:
    reader = EvdevReader(device_path=NODE)
    reader._active_dev = dev
    reader._grab = True
    reader._grab_state = "failed"
    return reader


def test_o_grab_do_primario_e_retomado_quando_o_no_libera():
    dev = _DevOcupado(ocupado=True)
    reader = _reader_com_grab_recusado(dev)
    daemon = _Daemon(reader)

    assert gp.reconciliar_grab_do_primario(daemon) is False
    assert reader.grab_state == "failed"
    assert dev.grabs == 1, "o produto tem de TENTAR de novo, e tentou uma vez"

    assert gp.reconciliar_grab_do_primario(daemon) is False
    assert dev.grabs == 2

    dev.ocupado = False
    assert gp.reconciliar_grab_do_primario(daemon) is True
    assert reader.grab_state == "held"
    assert "gamepad.grab.recovered" in daemon.store.bumps

    grabs_antes = dev.grabs
    assert gp.reconciliar_grab_do_primario(daemon) is False
    assert dev.grabs == grabs_antes


def test_cada_recusa_conta_no_store_para_o_doctor_enxergar():
    dev = _DevOcupado(ocupado=True)
    daemon = _Daemon(_reader_com_grab_recusado(dev))
    for _ in range(3):
        gp.reconciliar_grab_do_primario(daemon)
    assert daemon.store.bumps.count("gamepad.grab.retry_failed") == 3


def test_nao_graba_com_a_emulacao_desligada():
    dev = _DevOcupado(ocupado=False)
    daemon = _Daemon(_reader_com_grab_recusado(dev), emulacao=False)
    assert gp.reconciliar_grab_do_primario(daemon) is False
    assert dev.grabs == 0


def test_nao_graba_em_modo_nativo():
    dev = _DevOcupado(ocupado=False)
    daemon = _Daemon(_reader_com_grab_recusado(dev), nativo=True)
    assert gp.reconciliar_grab_do_primario(daemon) is False
    assert dev.grabs == 0


def test_nao_graba_com_o_vpad_morto():
    class _VpadMorto:
        _started = False

    dev = _DevOcupado(ocupado=False)
    daemon = _Daemon(_reader_com_grab_recusado(dev), vpad=_VpadMorto())
    assert gp.reconciliar_grab_do_primario(daemon) is False
    assert dev.grabs == 0


def test_set_grab_nao_engole_a_retomada_de_um_estado_failed():
    dev = _DevOcupado(ocupado=False)
    reader = _reader_com_grab_recusado(dev)
    assert reader.set_grab(True) is True
    assert reader.grab_state == "held"
    assert dev.grabs == 1


class _NoComRcu:
    def __init__(self, dono: list[Any], caminho: str = str(NODE)) -> None:
        self.path, self.dono, self.fios, self.pode = caminho, dono, [], threading.Event()

    def grab(self) -> None:
        if self.dono:
            raise OSError(errno.EBUSY, "ocupado")
        self.dono.append(self)

    def ungrab(self) -> None:
        self.fios.append(threading.current_thread())
        self.pode.wait(5)
        self.dono.remove(self)

    def close(self) -> None:
        if self in self.dono:
            self.dono.remove(self)


def _leitor_no(dev: _NoComRcu) -> EvdevReader:
    leitor = EvdevReader(device_path=NODE)
    leitor._active_dev = dev
    return leitor


def test_a_captura_se_solta_fora_do_laco_e_quem_a_retoma_nunca_a_perde():
    dono: list[Any] = []
    um, dois = _NoComRcu(dono), _NoComRcu(dono)
    sai, entra = _leitor_no(um), _leitor_no(dois)
    juntados: list[threading.Thread] = []

    async def correr() -> None:
        assert sai.set_grab(True) and dono == [um]
        sai.set_grab(False)
        assert sai.grab_state == "off"
        entra.set_grab(True)
        assert entra.grab_state == "pending"
        sai._thread = cast(Any, SimpleNamespace(
            join=lambda timeout: juntados.append(threading.current_thread()), is_alive=lambda: False))
        sai.stop()
        await asyncio.sleep(0.1)
        um.pode.set()

    asyncio.run(correr())
    assert um.fios and juntados and threading.main_thread() not in [*um.fios, *juntados]
    assert dono == [dois] and entra.grab_state == "held" and sai.grab_state == "off"

    async def desistir() -> None:
        ocupado = threading.Event()
        dois.pode.set()
        asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(1))
        asyncio.get_running_loop().run_in_executor(None, ocupado.wait, 5)
        entra.set_grab(False)
        entra.set_grab(True)
        ocupado.set()

    asyncio.run(desistir())
    assert not dois.fios and dono == [dois] and entra.grab_state == "held"


def test_o_no_que_fecha_antes_da_soltura_nao_deixa_a_captura_dada_por_feita():
    dono: list[Any] = []
    leitor = _leitor_no(_NoComRcu(dono))
    leitor.set_grab(True)
    leitor._grab = False
    leitor._largar_o_no(dono[0])
    outro = _NoComRcu(dono)
    leitor._active_dev = outro
    assert leitor.set_grab(True) and dono == [outro]


def test_a_soltura_pedida_com_o_no_a_fechar_nao_deixa_o_leitor_pendente(
    monkeypatch: pytest.MonkeyPatch,
):
    dono: list[Any] = []
    leitor, no_do = _leitor_no(_NoComRcu(dono)), evdev_reader._no_do
    leitor.set_grab(True)

    def fecha_no_meio(dev: Any) -> str:
        if leitor._active_dev is dev:
            leitor._largar_o_no(dev)
        return no_do(dev)

    monkeypatch.setattr(evdev_reader, "_no_do", fecha_no_meio)
    leitor.set_grab(False)
    monkeypatch.undo()
    assert not dono and leitor not in evdev_reader._A_SOLTAR.values()
    leitor._active_dev = _NoComRcu(dono)
    assert leitor.set_grab(True) and leitor.grab_state == "held"


def test_a_recusa_antiga_nao_se_le_em_quem_ja_nao_quer_a_captura():
    leitor = _reader_com_grab_recusado(_DevOcupado(ocupado=True))

    async def ceder() -> str:
        with leitor._vez_da_captura:
            leitor.set_grab(False)
            return leitor.grab_state

    assert asyncio.run(ceder()) == "off"


def test_grab_do_primario_dobrado_e_a_conta_das_duas_metades():
    dev = _DevOcupado(ocupado=True)
    reader = _reader_com_grab_recusado(dev)
    assert gp.grab_do_primario_dobrado(_Daemon(reader)) is True
    assert gp.grab_do_primario_dobrado(_Daemon(reader, emulacao=False)) is False
    reader._grab_state = "held"
    assert gp.grab_do_primario_dobrado(_Daemon(reader)) is False


MODOS = ("dualsense", "xbox", "navegacao", "nativo", "steam_input")


NO_PAD = ("dualsense", "xbox")


VIAS = ("usb", "bt")


SEGURADOS = frozenset({"cross", "l2_btn"})


def _declaracao(controle: str | None) -> MaquinaConfig:
    declarado = {} if controle is None else {CHAVE: {
        "nome": NOME, "controle": controle,
        "teclas": {str(TECLA_1): "cross", str(PEDAL): "l2"}}}
    return MaquinaConfig.model_validate({"acionadores": declarado})


def _apertar_os_dois(aparelho: _Acionador) -> None:
    aparelho.apertar(TECLA_1)
    aparelho.apertar(PEDAL)


class _LeitorDoControle:

    def __init__(self) -> None:
        self.botoes: frozenset[str] = frozenset()
        self.l2 = 0

    def is_available(self) -> bool:
        return True

    def snapshot(self) -> EvdevSnapshot:
        return EvdevSnapshot(buttons_pressed=self.botoes, l2_raw=self.l2)


class _Hub:

    def __init__(self) -> None:
        self.leitores: dict[str, _LeitorDoControle] = {}

    def entradas(self, uniq: str) -> dict[str, Any] | None:
        leitor = self.leitores.get(uniq)
        if leitor is None:
            return None
        return {"buttons": sorted(leitor.botoes), "lx": 128, "ly": 128, "rx": 128, "ry": 128,
                "l2_raw": leitor.l2, "r2_raw": 0}


class _MesaE10:

    def __init__(self, tmp_path: Path, modo: str, alvo: int, conectados: int = 4) -> None:
        self.aparelho = _Acionador()
        self.agora = 0.0
        self.em_jogo = True
        self.modo = modo
        self.leitores = {u: _LeitorDoControle() for u in UNIQS_E10}
        self.hub = _Hub()
        self.ponte = gp.PonteDosAcionadores(
            raiz=_sys_de_mentira(tmp_path / "input"), abrir=lambda _e: self.aparelho,
            relogio=lambda: self.agora)
        self.daemon = SimpleNamespace(
            store=StateStore(),
            controller=SimpleNamespace(primary_uniq=UNIQS_E10[0], alvos_conectados=self._na_mesa),
            config=SimpleNamespace(coop_enabled=True, gamepad_flavor=modo),
            identity_registry=None, _hotkey_manager=None, _coop_manager=None,
            _gamepad_device=None, _mouse_device=None, _keyboard_device=None,
            _paused=False, _native_mode=modo in ("nativo", "steam_input"),
            _emulation_suppressed=False, appid_em_cena=None,
            _maquina=_declaracao(UNIQS_E10[alvo]), _ponte_dos_acionadores=self.ponte,
            _janela_de_jogo_em_foco=lambda: self.em_jogo,
            _garantir_sensor_hub=lambda: self.hub)
        self.conectados = list(UNIQS_E10[:conectados])
        if modo == "steam_input":
            self.daemon.appid_em_cena = "570"
        if modo == "navegacao":
            self.daemon._mouse_device = object()
            self.daemon._keyboard_device = object()
        self.coop = CoopManager(cast(Any, self.daemon))
        self.daemon._coop_manager = self.coop
        self.ligar()

    def _na_mesa(self) -> dict[int, str]:
        return dict(enumerate(self.conectados))

    def ligar(self) -> None:
        self.coop._players.clear()
        self.hub.leitores.clear()
        self.daemon._gamepad_device = None
        for n, uniq in enumerate(self.conectados):
            if self.modo not in NO_PAD:
                if n:
                    self.hub.leitores[uniq] = self.leitores[uniq]
            elif n == 0:
                self.daemon._gamepad_device = _pad(self.modo)[0]
            else:
                self.coop._players[uniq] = _SecondaryPlayer(
                    identity=uniq, evdev_path=f"/dev/input/event{n + 10}",
                    reader=cast(Any, self.leitores[uniq]), player_index=n + 1,
                    vpad=_pad(self.modo)[0])

    def tique(self) -> None:
        self.agora += gp.OLHAR_O_FOCO_A_CADA_S
        gp.andar_os_acionadores(self.daemon)

    def preso(self) -> bool:
        return bool(self.aparelho.preso)


@pytest.fixture
def mesas(tmp_path: Path) -> Any:
    criadas: list[_MesaE10] = []

    def montar(modo: str, alvo: int, conectados: int = 4) -> _MesaE10:
        mesa = _MesaE10(tmp_path / f"m{len(criadas)}", modo, alvo, conectados)
        criadas.append(mesa)
        return mesa

    yield montar
    for mesa in criadas:
        mesa.ponte.parar()


@pytest.mark.parametrize("modo", MODOS)
@pytest.mark.parametrize("alvo", range(4))
def test_o_aparelho_so_se_prende_com_quem_entregue(mesas, modo, alvo):
    mesa = mesas(modo, alvo)
    mesa.tique()
    entrega = modo in ("dualsense", "xbox", "navegacao")
    assert mesa.preso() is entrega
    mesa.em_jogo = False
    mesa.tique()
    assert not mesa.preso()


@pytest.mark.parametrize("modo", NO_PAD)
@pytest.mark.parametrize("alvo", (1, 2, 3))
@pytest.mark.parametrize("suspensa", (False, True))
def test_o_controle_de_fora_com_pad_do_jogo_prende_o_aparelho(mesas, modo, alvo, suspensa):
    mesa = mesas(modo, alvo)
    mesa.coop._players[UNIQS_E10[alvo]].externo = True
    mesa.daemon._emulation_suppressed = suspensa
    mesa.tique()
    assert mesa.preso()
    mesa.coop._players[UNIQS_E10[alvo]].a_espera = True
    mesa.tique()
    assert not mesa.preso()


@pytest.mark.parametrize("modo", NO_PAD)
def test_o_de_fora_que_dirige_o_p1_prende_o_aparelho(mesas, modo):
    mesa = mesas(modo, 1, conectados=1)
    mesa.daemon.controller.primary_uniq = None
    de_fora = mesa.coop._players[UNIQS_E10[1]] = _SecondaryPlayer(
        identity=UNIQS_E10[1], evdev_path="/dev/input/event31", reader=cast(Any, _LeitorDoControle()),
        player_index=1, vpad=mesa.daemon._gamepad_device, externo=True, no_p1=True)
    mesa.tique()
    assert mesa.preso()
    de_fora.vpad = None
    mesa.tique()
    assert not mesa.preso()


@pytest.mark.parametrize("alvo", range(4))
def test_com_a_emulacao_suspensa_pelo_jogo_o_aparelho_se_solta(mesas, alvo):
    mesa = mesas("navegacao", alvo)
    mesa.tique()
    assert mesa.preso()
    mesa.daemon._emulation_suppressed = True
    mesa.tique()
    assert not mesa.preso()
    mesa.daemon._emulation_suppressed = False
    mesa.daemon._paused = True
    mesa.tique()
    assert not mesa.preso()


@pytest.mark.parametrize("modo", NO_PAD)
@pytest.mark.parametrize("alvo", range(4))
def test_o_controle_que_sai_e_volta_leva_o_grab_junto(mesas, modo, alvo):
    mesa = mesas(modo, alvo, conectados=alvo)
    mesa.tique()
    assert not mesa.preso()
    for conectados, preso in ((4, True), (alvo, False), (4, True)):
        mesa.conectados = list(UNIQS_E10[:conectados])
        mesa.ligar()
        mesa.tique()
        assert mesa.preso() is preso


@pytest.mark.parametrize("modo", MODOS)
def test_o_acionador_declarado_depois_do_controle_tambem_segue_a_regra(mesas, modo):
    mesa = mesas(modo, 2)
    mesa.daemon._maquina = _declaracao(None)
    mesa.tique()
    mesa.daemon._maquina = _declaracao(UNIQS_E10[2])
    mesa.tique()
    assert mesa.preso() is (modo in ("dualsense", "xbox", "navegacao"))


def _leituras(mesa: _MesaE10, uniq: str) -> tuple[frozenset[str], int, frozenset[str]]:
    entradas = poll.entradas_de_cada_controle(mesa.daemon)[uniq]
    dos_atalhos = poll.botoes_de_cada_controle(mesa.daemon, frozenset())[uniq]
    return entradas.botoes, entradas.l2, dos_atalhos


@pytest.mark.parametrize("modo", MODOS)
@pytest.mark.parametrize("alvo", (1, 2, 3))
def test_nos_outros_a_tecla_vale_o_botao_do_proprio_controle(mesas, modo, alvo):
    uniq = UNIQS_E10[alvo]
    pela_mao = mesas(modo, alvo)
    pela_mao.tique()
    pela_mao.leitores[uniq].botoes, pela_mao.leitores[uniq].l2 = SEGURADOS, 255
    pela_tecla = mesas(modo, alvo)
    pela_tecla.tique()
    _apertar_os_dois(pela_tecla.aparelho)
    pela_tecla.tique()
    assert _leituras(pela_tecla, uniq) == _leituras(pela_mao, uniq) == (SEGURADOS, 255, SEGURADOS)
    for outro in UNIQS_E10[1:]:
        if outro != uniq:
            assert _leituras(pela_tecla, outro) == (frozenset(), 0, frozenset())
    assert sorted(mouse.botoes_dos_outros_controles(pela_tecla.daemon)) == sorted(
        mouse.botoes_dos_outros_controles(pela_mao.daemon))


@pytest.mark.parametrize("modo", ("navegacao", "dualsense"))
def test_o_toque_curto_chega_uma_vez_a_quem_le_fora_do_pad(mesas, modo):
    mesa = mesas(modo, 1)
    mesa.tique()
    mesa.aparelho.apertar(TECLA_1)
    mesa.aparelho.apertar(TECLA_1, 0)
    mesa.tique()
    assert "cross" in _leituras(mesa, UNIQS_E10[1])[0]
    assert "cross" in _leituras(mesa, UNIQS_E10[1])[2]
    mesa.tique()
    assert "cross" not in _leituras(mesa, UNIQS_E10[1])[0]


@pytest.mark.parametrize("modo", NO_PAD)
def test_o_controle_que_sai_perde_a_tecla_e_a_recebe_ao_voltar(mesas, modo):
    mesa = mesas(modo, 3)
    mesa.tique()
    _apertar_os_dois(mesa.aparelho)
    mesa.tique()
    assert _leituras(mesa, UNIQS_E10[3])[0] == SEGURADOS
    mesa.conectados = list(UNIQS_E10[:3])
    mesa.ligar()
    mesa.tique()
    assert UNIQS_E10[3] not in poll.entradas_de_cada_controle(mesa.daemon)
    mesa.conectados = list(UNIQS_E10)
    mesa.ligar()
    mesa.tique()
    assert _leituras(mesa, UNIQS_E10[3])[0] == SEGURADOS


def test_a_declaracao_que_sai_leva_o_botao_das_leituras(mesas):
    mesa = mesas("navegacao", 2)
    mesa.tique()
    _apertar_os_dois(mesa.aparelho)
    mesa.tique()
    assert _leituras(mesa, UNIQS_E10[2])[0] == SEGURADOS
    mesa.daemon._maquina = _declaracao(None)
    mesa.tique()
    assert _leituras(mesa, UNIQS_E10[2]) == (frozenset(), 0, frozenset())


TIQUES = 4


async def _o_que_o_laco_entrega(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, modo: str, via: str, pela_tecla: bool,
) -> dict[str, Any]:

    monkeypatch.setattr("hefesto_dualsense4unix.daemon.lifecycle.INPUT_GRACE_SEC", 0.0)
    monkeypatch.setattr("hefesto_dualsense4unix.daemon.lifecycle._a_fabrica_do_supervisor",
                        lambda: lambda daemon: None)
    monkeypatch.setattr("hefesto_dualsense4unix.utils.maquina.carregar_maquina",
                        lambda: _declaracao(UNIQS_E10[0]))
    monkeypatch.setattr(Daemon, "_garantir_sensor_hub", lambda self: None)
    visto: dict[str, Any] = {}
    voltas: list[int] = []

    def guardar(nome: str, valor: Any) -> None:
        visto[nome] = valor

    def mouse_(self: Any, state: Any, botoes: frozenset[str]) -> None:
        guardar("mouse", botoes)

    def pad_(self: Any, state: Any, botoes: frozenset[str]) -> None:
        guardar("pad", botoes)

    teclado_original = mouse.botoes_para_o_teclado
    tabela_original = mouse.despachar_no_jogo
    atalhos_original = poll.observar_os_atalhos

    def teclado_(daemon: Any, botoes: frozenset[str], maos: Any = None) -> frozenset[str]:
        saida = teclado_original(daemon, botoes, maos)
        guardar("teclado", saida)
        return saida

    def tabela_(daemon: Any, state: Any, botoes: frozenset[str], **kw: Any) -> Any:
        guardar("tabela", (botoes, kw.get("gatilhos")))
        return tabela_original(daemon, state, botoes, **kw)

    def atalhos_(daemon: Any, botoes: frozenset[str], **kw: Any) -> Any:
        guardar("atalhos", botoes)
        voltas.append(daemon._hotkey_manager.volta)
        return atalhos_original(daemon, botoes, **kw)

    monkeypatch.setattr(Daemon, "_dispatch_mouse_emulation", mouse_)
    monkeypatch.setattr(Daemon, "_dispatch_gamepad_emulation", pad_)
    monkeypatch.setattr(mouse, "botoes_para_o_teclado", teclado_)
    monkeypatch.setattr(mouse, "despachar_no_jogo", tabela_)
    monkeypatch.setattr(poll, "observar_os_atalhos", atalhos_)

    leitor = _LeitorDoControle()
    estado = ControllerState(battery_pct=80, l2_raw=0, r2_raw=0, connected=True,
                             transport=cast(Any, via))
    controle = FakeController(transport=cast(Any, via), states=[estado])
    controle.primary_uniq = UNIQS_E10[0]  # type: ignore[attr-defined]
    controle._evdev = leitor  # type: ignore[attr-defined]
    daemon = Daemon(controller=controle, config=DaemonConfig(
        poll_hz=200, ipc_enabled=False, udp_enabled=False, autoswitch_enabled=False,
        mouse_emulation_enabled=False, keyboard_emulation_enabled=False))
    aparelho = _Acionador()
    ponte = gp.PonteDosAcionadores(raiz=_sys_de_mentira(tmp_path / "input"),
                                   abrir=lambda _e: aparelho)
    daemon._ponte_dos_acionadores = ponte  # type: ignore[attr-defined]
    rodando = asyncio.create_task(daemon.run())
    limite = time.monotonic() + 8.0

    async def tiques(contador: str, n: int) -> None:
        alvo = daemon.store.counter(contador) + n
        while daemon.store.counter(contador) < alvo and time.monotonic() < limite:
            await asyncio.sleep(0.005)

    try:
        await tiques("poll.tick", 1)
        daemon._gamepad_device = (
            cast(Any, SimpleNamespace(mascara_no_jogo=modo)) if modo in NO_PAD else None)
        daemon._mouse_device = cast(Any, SimpleNamespace()) if modo == "navegacao" else None
        teclado = SimpleNamespace(dispatch=lambda *_a, **_k: None, bindings={})
        daemon._keyboard_device = cast(Any, teclado) if modo == "navegacao" else None
        daemon._native_mode = modo == "nativo"
        daemon._emulation_suppressed = False
        contador = "input.settling.tick" if modo == "nativo" else "poll.tick"
        if pela_tecla:
            _apertar_os_dois(aparelho)
        else:
            leitor.botoes, leitor.l2 = SEGURADOS, 255
            controle._states, controle._idx = [ControllerState(
                battery_pct=80, l2_raw=255, r2_raw=0, connected=True,
                transport=cast(Any, via))], 0
        visto.clear()
        await tiques(contador, TIQUES)
    finally:
        daemon.stop()
        await rodando
        ponte.parar()
    assert time.monotonic() < limite
    assert {b - a for a, b in itertools.pairwise(voltas[-TIQUES:])} == {1}, O_APERTO_NA_PARADA
    return visto


CONSUMIDORES = {
    "navegacao": ("mouse", "teclado", "tabela", "atalhos"),
    "dualsense": ("tabela", "atalhos"),
    "xbox": ("tabela", "atalhos"),
    "nativo": ("atalhos",),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("via", VIAS)
@pytest.mark.parametrize("modo", tuple(CONSUMIDORES))
async def test_no_p1_a_tecla_vale_o_botao_em_cada_consumidor_do_laco(
    monkeypatch, tmp_path, modo, via,
):
    pela_mao = await _o_que_o_laco_entrega(monkeypatch, tmp_path / "pela-mao", modo, via, False)
    pela_tecla = await _o_que_o_laco_entrega(monkeypatch, tmp_path / "tecla", modo, via, True)
    for nome in CONSUMIDORES[modo]:
        assert nome in pela_mao
        assert pela_tecla.get(nome) == pela_mao[nome]
    assert "cross" in pela_tecla["atalhos"]
    if modo in NO_PAD:
        assert "cross" not in pela_tecla["pad"]


TETO_DE_VOLTAS_POR_S = 250


TETO_DE_CPU_DO_LACO_S = 0.150


CHEGADA_MAXIMA_S = 0.030


class _RelogioE11:
    def __init__(self) -> None:
        self.agora = 100.0

    def sincronia(self) -> Any:
        self.agora += 0.004
        return SimpleNamespace(
            type=ecodes.EV_SYN,
            code=ecodes.SYN_REPORT,
            value=0,
            sec=int(self.agora),
            usec=int((self.agora % 1) * 1e6),
        )


class _PadDoJogoE11:
    def __init__(self) -> None:
        self.analogicos: list[tuple[float, dict[str, int]]] = []

    def forward_analog(self, **eixos: int) -> None:
        self.analogicos.append((time.monotonic(), dict(eixos)))

    def forward_buttons(self, pressed: frozenset[str]) -> None:
        pass

    def chegou(self, **procurado: int) -> float | None:
        for em, eixos in self.analogicos:
            if all(eixos.get(k) == v for k, v in procurado.items()):
                return em
        return None


def _mexer(leitor: EvdevReader, **eixos: int) -> None:
    codigos = {
        "lx": ecodes.ABS_X,
        "ly": ecodes.ABS_Y,
        "rx": ecodes.ABS_RX,
        "ry": ecodes.ABS_RY,
        "l2": ecodes.ABS_Z,
        "r2": ecodes.ABS_RZ,
    }
    for nome, valor in eixos.items():
        leitor._handle_event(_Evento(ecodes.EV_ABS, codigos[nome], valor), ecodes)
    leitor._handle_event(_Evento(ecodes.EV_SYN, ecodes.SYN_REPORT, 0), ecodes)


@pytest.fixture
def _o_laco_sem_a_maquina(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(co.CoopManager, "sync", lambda self: None)
    monkeypatch.setattr(co.CoopManager, "_recolher_os_cedidos", lambda self: None)
    monkeypatch.setattr(co.CoopManager, "_promote_pending", lambda self: None)
    monkeypatch.setattr(lc, "reconciliar_as_mascaras", lambda daemon: None)
    monkeypatch.setattr(gp, "_reconciliar_launch", lambda d: None)
    monkeypatch.setattr(gp, "_avisar_troca_de_modo", lambda d: None)
    yield
    er.definir_o_despertador(None)


@pytest.fixture
def despertares() -> list[float]:
    horas: list[float] = []
    er.definir_o_despertador(lambda: horas.append(time.monotonic()))
    return horas


def _daemon_do_primario(leitor: EvdevReader, pad: _PadDoJogoE11, *, transporte: str = "usb") -> Any:
    daemon = SimpleNamespace(
        controller=SimpleNamespace(_evdev=leitor, is_connected=lambda: True),
        store=StateStore(),
        _gamepad_device=pad,
        _mouse_device=None,
        _input_ready_at=0.0,
        _last_state=ControllerState(
            battery_pct=80, l2_raw=0, r2_raw=0, connected=True, transport=transporte  # type: ignore[arg-type]
        ),
        _coop_manager=_gerente({}, {}),
    )
    daemon._coop_manager._daemon = daemon
    daemon._evdev_buttons_once = MethodType(Daemon._evdev_buttons_once, daemon)
    daemon._dispatch_gamepad_emulation = MethodType(Daemon._dispatch_gamepad_emulation, daemon)
    return daemon


@_com_o_laco_sem_a_maquina
def test_o_eixo_que_anda_acorda_a_entrega_no_fim_do_quadro(despertares):
    leitor = _leitor(1)
    leitor._handle_event(_Evento(ecodes.EV_ABS, ecodes.ABS_X, 168), ecodes)
    assert despertares == []
    leitor._handle_event(_Evento(ecodes.EV_SYN, ecodes.SYN_REPORT, 0), ecodes)
    assert len(despertares) == 1


@_com_o_laco_sem_a_maquina
def test_um_despertar_por_quadro_nunca_por_eixo(despertares):
    leitor = _leitor(1)
    _mexer(leitor, lx=200, ly=60, rx=10, ry=250, l2=90, r2=40)
    assert len(despertares) == 1


@_com_o_laco_sem_a_maquina
def test_o_ruido_de_uma_contagem_no_stick_parado_nao_acorda(despertares):
    leitor = _leitor(1)
    for quadro in range(1000):
        _mexer(leitor, lx=128 + (1 if quadro % 2 == 0 else -1), ry=127 + quadro % 2)
    assert despertares == [], f"{len(despertares)} voltas por ruído de uma contagem"


@_com_o_laco_sem_a_maquina
def test_duas_contagens_acordam_e_a_ancora_anda(despertares):
    leitor = _leitor(1)
    _mexer(leitor, lx=130)
    assert len(despertares) == 1
    _mexer(leitor, lx=131)
    assert len(despertares) == 1
    _mexer(leitor, lx=132)
    assert len(despertares) == 2


@_com_o_laco_sem_a_maquina
def test_a_deriva_lenta_acorda_quando_soma_duas_contagens(despertares):
    leitor = _leitor(1)
    _mexer(leitor, rx=129)
    assert despertares == []
    _mexer(leitor, rx=130)
    assert len(despertares) == 1


@_com_o_laco_sem_a_maquina
def test_o_quadro_sem_eixo_andado_nao_acorda(despertares):
    leitor = _leitor(1)
    leitor._handle_event(_Evento(ecodes.EV_SYN, ecodes.SYN_REPORT, 0), ecodes)
    assert despertares == []


@_com_o_laco_sem_a_maquina
def test_o_botao_segue_acordando_no_proprio_evento(despertares):
    leitor = _leitor(1)
    _apertar(leitor, ecodes.BTN_SOUTH, 1)
    assert len(despertares) == 1


@_com_o_laco_sem_a_maquina
@pytest.mark.parametrize("transporte", ["usb", "bt"])
def test_o_p1_recebe_o_eixo_fresco_na_volta_acordada(transporte):
    leitor = _leitor(1)
    pad = _PadDoJogoE11()
    daemon = _daemon_do_primario(leitor, pad, transporte=transporte)
    moveu: dict[str, float] = {}

    def girar() -> None:
        moveu["em"] = time.monotonic()
        _mexer(leitor, lx=168)

    async def cenario() -> None:
        parada = asyncio.Event()
        espera = asyncio.create_task(lc._esperar_o_tique(daemon, parada, 1.0))
        await asyncio.sleep(0.1)
        _numa_thread(girar).join()
        await asyncio.sleep(0.1)
        parada.set()
        await espera

    asyncio.run(cenario())
    chegou = pad.chegou(lx=168)
    assert chegou is not None
    atraso = chegou - moveu["em"]
    print(f"[ritmo] P1 {transporte}: {atraso * 1000:.2f} ms do EV_ABS ao forward_analog")
    assert atraso < CHEGADA_MAXIMA_S


@_com_o_laco_sem_a_maquina
@pytest.mark.parametrize("jogador", [2, 3, 4])
def test_os_jogadores_2_a_4_recebem_o_eixo_no_ritmo_do_controle(jogador):
    leitores = {n: _leitor(n) for n in (2, 3, 4)}
    pads = {n: _PadDoJogoE11() for n in (2, 3, 4)}
    daemon = _LacoForaDaMesa(_gerente(leitores, pads), poll_hz=1)  # type: ignore[arg-type]
    moveu: dict[str, float] = {}

    def girar() -> None:
        moveu["em"] = time.monotonic()
        _mexer(leitores[jogador], rx=40)

    async def cenario() -> None:
        await asyncio.sleep(0.2)
        _numa_thread(girar).join()
        await asyncio.sleep(0.15)

    asyncio.run(daemon.rodar(cenario))
    chegou = pads[jogador].chegou(rx=40)
    assert chegou is not None
    atraso = chegou - moveu["em"]
    print(f"[ritmo] jogador {jogador}: {atraso * 1000:.2f} ms do EV_ABS ao forward_analog")
    assert atraso < CHEGADA_MAXIMA_S
    for outro in (2, 3, 4):
        if outro != jogador:
            assert pads[outro].chegou(rx=40) is None


@_com_o_laco_sem_a_maquina
def test_o_p1_le_o_snapshot_do_leitor_e_nao_o_estado_do_ultimo_tique():
    leitor = _leitor(1)
    pad = _PadDoJogoE11()
    daemon = _daemon_do_primario(leitor, pad)
    _mexer(leitor, lx=40, ry=220, l2=77)
    assert daemon._last_state.raw_lx == 128

    async def uma_volta() -> None:
        lc._volta_do_aperto(daemon)

    asyncio.run(uma_volta())
    assert pad.analogicos
    ultimo = pad.analogicos[-1][1]
    assert (ultimo["lx"], ultimo["ry"], ultimo["l2"]) == (40, 220, 77)
    assert daemon._last_state.raw_lx == 128


@_com_o_laco_sem_a_maquina
def test_orcamento_do_stick_girando_a_250_hz(monkeypatch):
    leitores = {n: _leitor(n) for n in (2, 3, 4)}
    pads = {n: _PadDoJogoE11() for n in (2, 3, 4)}
    daemon = _LacoForaDaMesa(_gerente(leitores, pads), poll_hz=1)  # type: ignore[arg-type]
    voltas: list[float] = []
    cpu: list[float] = []
    original = lc._volta_do_aperto

    def medir(d: Any) -> None:
        voltas.append(time.monotonic())
        antes = time.thread_time()
        original(d)
        cpu.append(time.thread_time() - antes)

    monkeypatch.setattr(lc, "_volta_do_aperto", medir)
    duracao = 1.0
    quadros = 0

    def girar() -> None:
        nonlocal quadros
        fim = time.monotonic() + duracao
        passo = 0
        while time.monotonic() < fim:
            passo += 1
            for leitor in leitores.values():
                _mexer(leitor, lx=128 + (passo * 7) % 90, ly=128 - (passo * 5) % 90)
            quadros += 1
            time.sleep(0.004)

    cpu_do_laco = 0.0

    async def cenario() -> None:
        nonlocal cpu_do_laco
        await asyncio.sleep(0.05)
        inicio = time.thread_time()
        fio = _numa_thread(girar)
        while fio.is_alive():
            await asyncio.sleep(0.02)
        cpu_do_laco = time.thread_time() - inicio
        await asyncio.sleep(0.05)

    asyncio.run(daemon.rodar(cenario))
    por_s = len(voltas) / duracao
    media_us = 1e6 * sum(cpu) / max(1, len(cpu))
    print(
        f"[orcamento] {quadros} quadros por controle em {duracao:.1f} s, "
        f"{por_s:.0f} voltas/s, {media_us:.0f} us de CPU por volta, "
        f"{1e3 * cpu_do_laco / duracao:.1f} ms/s de CPU no fio do laço "
        f"({1e6 * cpu_do_laco / max(1, len(voltas)):.0f} us por volta com a espera)"
    )
    assert len(voltas) >= quadros // 3
    assert len(voltas) <= TETO_DE_VOLTAS_POR_S * (duracao + 0.2)
    assert cpu_do_laco < TETO_DE_CPU_DO_LACO_S * duracao
    menor = min(b - a for a, b in itertools.pairwise(voltas))
    assert menor >= lc.INTERVALO_MINIMO_DA_VOLTA_S


O_REPOUSO_SEGUE_NO_FIO_DA_ENTREGA = "D-2112-O-REPOUSO-SEGUE-NO-FIO-DA-ENTREGA-QUANDO-O-LACO-PARA"
PERIODO_DA_MESA_S = 1 / 60
DURACAO_DA_MESA_S = 2.5
CUSTO_DO_STATE_FULL_S = 0.008


def _ocupar(segundos: float) -> None:
    fim = time.perf_counter() + segundos
    while time.perf_counter() < fim:
        pass


class _PadDaMesaDeQuatro:
    def __init__(self, laco: dict[str, int]) -> None:
        self._laco, self.do_laco = laco, 0
        self.escritas: list[float] = []
        self.botoes: list[tuple[float, bool]] = []

    def forward_analog(self, **_eixos: int) -> None:
        self.do_laco += threading.get_ident() == self._laco.get("fio")
        self.escritas.append(time.monotonic())

    def forward_buttons(self, pressed: frozenset[str]) -> None:
        self.do_laco += threading.get_ident() == self._laco.get("fio")
        self.botoes.append((time.monotonic(), "cross" in pressed))


class _AcordadoQueAnota(threading.Event):
    def __init__(self) -> None:
        super().__init__()
        self.prazos: list[float] = []

    def wait(self, timeout: float | None = None) -> bool:
        self.prazos.append(math.inf if timeout is None else timeout)
        return super().wait(timeout)


def _seguem_sem_o_laco(pads: dict[int, _PadDaMesaDeQuatro], *, com_aperto: bool) -> bool:
    desde, antes = time.monotonic(), {n: len(pad.escritas) for n, pad in pads.items()}
    while time.monotonic() < desde + 20.0:
        _ocupar(PERIODO_DA_MESA_S)
        if all(len(pad.escritas) >= antes[n] + 7
               and (not com_aperto or len({a for em, a in pad.botoes if em >= desde}) == 2)
               for n, pad in pads.items()):
            return True
    return False


@_com_o_laco_sem_a_maquina
@pytest.mark.parametrize("quantos", [1, 4])
def test_a_mesa_de_quatro_nao_para_junto_quando_o_laco_para(quantos):
    leitores = {n: _leitor(n) for n in range(1, quantos + 1)}
    laco: dict[str, int] = {}
    pads = {n: _PadDaMesaDeQuatro(laco) for n in leitores}
    daemon = _LacoForaDaMesa(_gerente(leitores, pads), poll_hz=60)  # type: ignore[arg-type]
    daemon._gamepad_device = None
    parar, seguiram = threading.Event(), []

    def apertar() -> None:
        for vez in itertools.count():
            if parar.is_set():
                return
            _apertar(leitores[1 + vez % quantos], ecodes.BTN_SOUTH, 1 - vez // quantos % 2)
            time.sleep(0.040 / quantos)

    async def cenario() -> None:
        laco["fio"] = threading.get_ident()
        await asyncio.sleep(0.1)
        fio = _numa_thread(apertar)
        for _parada in range(2):
            for _volta in range(20):
                _ocupar(CUSTO_DO_STATE_FULL_S)
                await asyncio.sleep(0.020 - CUSTO_DO_STATE_FULL_S)
            seguiram.append(_seguem_sem_o_laco(pads, com_aperto=True))
        parar.set()
        fio.join()
        await asyncio.sleep(0.1)
        laco["fio"] = 0

    antes = sys.getswitchinterval()
    sys.setswitchinterval(VEZ_DO_GIL_S)
    try:
        asyncio.run(daemon.rodar(cenario))
    finally:
        sys.setswitchinterval(antes)
    assert seguiram == [True, True]
    assert [pad.do_laco for pad in pads.values()] == [0] * quantos


O_CURSOR_SEGUE_NO_FIO_DA_ENTREGA = "O-PEDIDO-DA-TELA-NAO-PARA-OS-QUATRO-CONTROLES-02"


class _ControleDaNavegacao(FakeController):
    def read_state(self) -> ControllerState:
        snap = self._evdev.snapshot()
        return ControllerState(80, snap.l2_raw, snap.r2_raw, True, self._transport, 0, snap.lx,
                               snap.ly, snap.rx, snap.ry)


class _NoDaNavegacao:
    def __init__(self, laco: dict[str, int]) -> None:
        self.bindings: dict[str, Any] = {}
        self._laco, self.do_laco, self.passos, self.teclas = laco, 0, [], []

    def dispatch(self, botoes: Any = frozenset(), **kw: Any) -> None:
        self.do_laco += threading.get_ident() == self._laco.get("fio")
        if "maos" not in kw:
            self.teclas.append((time.monotonic(), "cross" in botoes))
        elif any(tuple(m) != (128,) * 4 for m in kw["maos"]):
            self.passos.append(time.monotonic())

    def __getattr__(self, _nome: str) -> Any:
        return lambda *_a, **_k: None


def _a_navegacao_com_o_laco_parado(
    monkeypatch: pytest.MonkeyPatch, aparelhos: str, quantos: int, *,
    duracao: float = DURACAO_DA_MESA_S, parar: bool = True,
) -> dict[str, Any]:

    monkeypatch.setattr(lc, "INPUT_GRACE_SEC", 0.0)
    monkeypatch.setattr(lc, "_a_fabrica_do_supervisor", lambda: lambda daemon: None)
    monkeypatch.setattr(Daemon, "_garantir_sensor_hub", lambda self: None)
    leitores = {n: _leitor(n) for n in range(1, quantos + 1)}
    navega, laco, vez = leitores[3 if quantos == 4 else 1], {}, itertools.count()
    paradas: list[bool] = []
    mouse_, teclado = _NoDaNavegacao(laco), _NoDaNavegacao(laco)
    controle = _ControleDaNavegacao(transport="usb" if quantos == 1 else "bt")
    controle._evdev = leitores[1]  # type: ignore[attr-defined]
    daemon = Daemon(controller=controle, config=DaemonConfig(
        poll_hz=60, ipc_enabled=False, udp_enabled=False, autoswitch_enabled=False))
    fim = threading.Event()

    def mexer() -> None:
        while not fim.is_set():
            if parar:
                _apertar(navega, ecodes.BTN_SOUTH, 1 - next(vez) % 2)
            else:
                _mexer(navega, ly=118 + 20 * (next(vez) % 2))
            time.sleep(0.040 if parar else 0.004)

    def segue_sem_o_laco() -> bool:
        desde, ate, passos = time.monotonic(), time.monotonic() + 20.0, len(mouse_.passos)
        while time.monotonic() < ate:
            _ocupar(PERIODO_DA_MESA_S)
            if (aparelhos == "teclado" or len(mouse_.passos) >= passos + 7) and (
                    aparelhos == "mouse" or len({a for em, a in teclado.teclas if em >= desde}) == 2):
                return True
        return False

    async def cenario() -> float:
        laco["fio"] = threading.get_ident()
        rodando = asyncio.create_task(daemon.run())
        while daemon.store.counter("poll.tick") < 2:
            await asyncio.sleep(0.005)
        if quantos == 4:
            daemon._coop_manager = _gerente(dict(list(leitores.items())[1:]), {n: _Pad() for n in (2, 3, 4)})
            daemon._coop_manager._daemon = daemon
        daemon._gamepad_device, daemon._native_mode, daemon._emulation_suppressed = None, False, False
        daemon.config.mouse_emulation_enabled = aparelhos != "teclado"
        daemon._mouse_device = mouse_ if aparelhos != "teclado" else None
        daemon._keyboard_device = teclado if aparelhos != "mouse" else None
        _mexer(navega, lx=255)
        await asyncio.sleep(0.2)
        inicio = time.monotonic()
        fio, parada = _numa_thread(mexer), inicio + 0.25
        while time.monotonic() - inicio < duracao:
            if parar and time.monotonic() >= parada:
                paradas.append(segue_sem_o_laco())
                parada += 2.0
            _ocupar(CUSTO_DO_STATE_FULL_S if parar else 0)
            await asyncio.sleep(0.020 - CUSTO_DO_STATE_FULL_S)
        fim.set()
        fio.join()
        await asyncio.sleep(0.1)
        laco["fio"] = 0
        daemon.stop()
        await rodando
        return inicio

    antes = sys.getswitchinterval()
    sys.setswitchinterval(VEZ_DO_GIL_S)
    try:
        inicio = asyncio.run(cenario())
    finally:
        sys.setswitchinterval(antes)
    passos = [t for t in mouse_.passos if inicio <= t <= inicio + duracao]
    return {"passos": passos, "paradas": paradas, "do_laco": mouse_.do_laco + teclado.do_laco}


@_com_o_laco_sem_a_maquina
@pytest.mark.parametrize("quantos", [1, 4])
@pytest.mark.parametrize("aparelhos", ["mouse", "teclado", "os_dois"])
def test_o_cursor_e_as_teclas_nao_param_quando_o_laco_para(monkeypatch, aparelhos, quantos):
    mesa = _a_navegacao_com_o_laco_parado(monkeypatch, aparelhos, quantos)
    assert mesa["do_laco"] == 0, O_CURSOR_SEGUE_NO_FIO_DA_ENTREGA
    assert mesa["paradas"] and all(mesa["paradas"]), O_CURSOR_SEGUE_NO_FIO_DA_ENTREGA


@_com_o_laco_sem_a_maquina
@pytest.mark.parametrize("com_o_fio", [True, False])
def test_o_cursor_anda_um_passo_por_cadencia_com_o_fio_e_o_tique_vivos(monkeypatch, com_o_fio):
    voltas: list[tuple[float, bool]] = []
    vez, tique = lc._PassoDoCursor.vez, lc._navegar_no_tique

    def na_volta(passo: Any, agora: float, periodo: float) -> bool:
        voltas.append((agora, vez(passo, agora, periodo)))
        return voltas[-1][1]

    if com_o_fio:
        monkeypatch.setattr(lc._PassoDoCursor, "vez", na_volta)
    else:
        monkeypatch.setattr(lc._FioDaEntrada, "_correr", lambda self: None)
        monkeypatch.setattr(lc, "_navegar_no_tique",
                            lambda *a: voltas.append((time.monotonic(), True)) or tique(*a))
    passos = _a_navegacao_com_o_laco_parado(monkeypatch, "mouse", 1, duracao=1.0, parar=False)["passos"]
    assert len(passos) <= 1.1 * 60, f"{len(passos)} passos do cursor em 1 s"
    andou = [em for em, deu in voltas if deu and passos[0] < em <= passos[-1]]
    assert len(andou) == len(passos) - 1, f"{len(andou)} voltas com passo, {len(passos)} passos"
    presas = [em for em, deu in voltas if not deu and andou[0] < em < andou[-1]]
    assert all(em - max(a for a in andou if a < em) < 1.25 * PERIODO_DA_MESA_S for em in presas)


class _ToqueDeMentira:
    ponteiro_do_sistema = False

    def __init__(self) -> None:
        self.dedo = False

    def touch_state(self) -> TouchState:
        return TouchState(touching=self.dedo, x=0, y=0, largura=1920, altura=1080, pontos=())

    def regions_pressed(self) -> frozenset[str]:
        return frozenset()

    def consume_motion(self) -> tuple[int, int]:
        return 0, 0

    def __getattr__(self, _nome: str) -> Any:
        return lambda *_a, **_k: None


def _a_navegacao_em_descanso(monkeypatch: pytest.MonkeyPatch, passo: float, cenario: Any) -> None:
    monkeypatch.setattr(lc, "INPUT_GRACE_SEC", 0.0)
    monkeypatch.setattr(lc, "_a_fabrica_do_supervisor", lambda: lambda daemon: None)
    monkeypatch.setattr(Daemon, "_garantir_sensor_hub", lambda self: None)
    monkeypatch.setattr(lc, "DESCANSO_DEPOIS_DE_S", 0.1)
    monkeypatch.setattr(lc, "PASSO_DO_DESCANSO_S", passo)
    leitor, mouse_, teclado = _leitor(1), _NoDaNavegacao({}), _NoDaNavegacao({})
    mouse_._ajuste = None  # type: ignore[attr-defined]
    controle = _ControleDaNavegacao(transport="usb")
    controle._evdev = leitor  # type: ignore[attr-defined]
    daemon = Daemon(controller=controle, config=DaemonConfig(
        poll_hz=60, ipc_enabled=False, udp_enabled=False, autoswitch_enabled=False))

    async def correr() -> None:
        rodando = asyncio.create_task(daemon.run())
        while daemon.store.counter("poll.tick") < 2:
            await asyncio.sleep(0.005)
        daemon._gamepad_device, daemon._native_mode, daemon._emulation_suppressed = None, False, False
        daemon.config.mouse_emulation_enabled = True
        daemon._mouse_device, daemon._keyboard_device = cast(Any, mouse_), cast(Any, teclado)
        daemon._touchpad_reader = cast(Any, _ToqueDeMentira())
        fio = lc._o_aperto_do_laco(daemon).fio
        for _ in range(400):
            if fio._descansa and daemon._retrato_da_navegacao is not None:
                break
            await asyncio.sleep(0.01)
        try:
            assert fio._descansa and daemon._retrato_da_navegacao is not None
            await cenario(daemon, leitor, mouse_, teclado)
        finally:
            daemon.stop()
            await asyncio.wait_for(rodando, timeout=5.0)

    asyncio.run(correr())


@_com_o_laco_sem_a_maquina
def test_a_navegacao_com_o_controle_parado_descansa(monkeypatch):
    voltas: list[int] = []

    async def cenario(daemon: Any, *_resto: Any) -> None:
        antes = daemon.store.counter("poll.volta_do_aperto")
        await asyncio.sleep(1.0)
        voltas.append(daemon.store.counter("poll.volta_do_aperto") - antes)

    _a_navegacao_em_descanso(monkeypatch, lc.PASSO_DO_DESCANSO_S, cenario)
    assert 3 <= voltas[0] <= 14


@_com_o_laco_sem_a_maquina
@pytest.mark.parametrize("quem", ["tecla", "cursor", "dedo"])
def test_a_navegacao_sai_do_descanso_na_hora(monkeypatch, quem):
    saiu: list[bool] = []

    async def cenario(daemon: Any, leitor: Any, mouse_: Any, teclado: Any) -> None:
        antes = daemon.store.counter("poll.volta_do_aperto")
        if quem == "tecla":
            _apertar(leitor, ecodes.BTN_SOUTH, 1)
        elif quem == "cursor":
            _mexer(leitor, lx=255)
        else:
            daemon._touchpad_reader.dedo = True

        def chegou() -> bool:
            if quem == "tecla":
                return any(aperto for _em, aperto in teclado.teclas)
            if quem == "cursor":
                return len(mouse_.passos) >= 5
            return bool(daemon.store.counter("poll.volta_do_aperto") >= antes + 5)

        for _ in range(300):
            if chegou():
                break
            await asyncio.sleep(0.01)
        saiu.append(chegou())

    _a_navegacao_em_descanso(monkeypatch, 30.0, cenario)
    assert saiu == [True]


@pytest.mark.parametrize("anda", [
    "nada", "botão", "gatilho", "analógico", "outro-controle", "dedo", "ajuste", "sem-mãos"])
def test_o_que_anda_na_navegacao(anda):
    toque = _ToqueDeMentira()
    toque.dedo = anda == "dedo"
    daemon = SimpleNamespace(
        _touchpad_reader=toque,
        _mouse_device=SimpleNamespace(_ajuste=1 if anda == "ajuste" else None))
    parada = mouse.Mao("p1", frozenset(), 0, 0, (128, 131, 120, 128))
    primeira = {
        "botão": parada._replace(botoes=frozenset({"cross"})),
        "gatilho": parada._replace(r2=9),
        "analógico": parada._replace(eixos=(128, 128, 128, 148)),
    }.get(anda, parada)
    segunda = parada._replace(eixos=(90, 128, 128, 128)) if anda == "outro-controle" else parada
    maos = None if anda == "sem-mãos" else (primeira, segunda)
    assert mouse._nada_anda(daemon, maos) is (anda == "nada")


@_com_o_laco_sem_a_maquina
@pytest.mark.parametrize("entregue, parado_ha_s, descansa", [
    (True, 5.0, True), (False, 5.0, False), (True, 0.0, False)])
def test_o_fio_da_entrega_so_descansa_com_licenca(monkeypatch, entregue, parado_ha_s, descansa):
    monkeypatch.setattr(lc._FioDaEntrada, "_correr", lambda self: None)
    pad = _PadQueDescansa()
    pad.entregue = entregue
    daemon = _LacoForaDaMesa(_gerente({2: _leitor(2)}, {2: pad}), poll_hz=60)  # type: ignore[dict-item]
    daemon._gamepad_device = None  # type: ignore[attr-defined]
    fio = lc._FioDaEntrada(None, daemon)  # type: ignore[arg-type]
    fio._ultima = fio._mexeu_em + parado_ha_s
    fio._ver_se_descansa()
    assert fio._descansa is descansa


class _RelogioDaVolta:
    thread_time = staticmethod(time.thread_time)

    def __init__(self, tique: float) -> None:
        self.agora = 0.0
        self.tique, self.tica_em = tique, tique
        self.fio: Any = None
        self.aceso = False
        self.is_set, self.monotonic = lambda: self.aceso, lambda: self.agora

    def set(self) -> None:
        self.aceso = True

    def clear(self) -> None:
        self.aceso = False

    def sleep(self, segundos: float) -> None:
        ate = self.agora + segundos
        while self.tica_em <= ate:
            self.agora, self.tica_em = self.tica_em, self.tica_em + self.tique
            self.fio.acordar_o_repouso()
        self.agora = ate

    def wait(self, segundos: float) -> bool:
        ate = self.agora + segundos
        while not self.aceso and self.agora < ate:
            self.sleep(max(0.0, min(ate, self.tica_em) - self.agora))
        return self.aceso


@pytest.mark.parametrize("custo", [0.0003, 0.0025])
@pytest.mark.parametrize("tique", [0.0166, 0.0168])
def test_o_passo_do_cursor_sai_na_hora_em_qualquer_fase_do_tique(monkeypatch, tique, custo):
    relogio = _RelogioDaVolta(tique)
    monkeypatch.setattr(lc, "time", relogio)
    monkeypatch.setattr(lc._FioDaEntrada, "_de_pe", lambda _f: (
        threading.current_thread() is threading.main_thread() and relogio.agora < 10.0))
    daemon = SimpleNamespace(config=DaemonConfig(poll_hz=60), _retrato_da_navegacao=1)
    relogio.fio = fio = lc._FioDaEntrada(None, daemon)  # type: ignore[arg-type]
    fio._acordado = relogio  # type: ignore[assignment]
    passos: list[float] = []

    def volta(_daemon: Any) -> None:
        if lc._passo_do_cursor(daemon).vez(relogio.agora, PERIODO_DA_MESA_S):
            passos.append(relogio.agora)
        relogio.sleep(custo)

    monkeypatch.setattr(lc, "_volta_do_aperto", volta)
    fio.acordar_o_repouso()
    fio._correr()
    vaos = [b - a for a, b in itertools.pairwise(passos)][2:]
    assert len(vaos) > 580
    assert max(vaos) <= PERIODO_DA_MESA_S + custo + 1e-6, f"{1000 * max(vaos):.1f} ms"


@_com_o_laco_sem_a_maquina
@pytest.mark.parametrize("transporte", ["usb", "bt"])
def test_o_tique_acorda_a_entrega_do_p1_e_nao_escreve_no_pad(transporte):
    leitor = _leitor(1)
    laco: dict[str, int] = {}
    pad = _PadDaMesaDeQuatro(laco)
    daemon = _daemon_do_primario(leitor, pad, transporte=transporte)  # type: ignore[arg-type]

    async def cenario() -> None:
        laco["fio"] = threading.get_ident()
        lc._o_aperto_do_laco(daemon)
        await asyncio.sleep(0.02)
        daemon._dispatch_gamepad_emulation(daemon._last_state, frozenset())
        await asyncio.sleep(0.05)

    with capture_logs() as linhas:
        asyncio.run(cenario())
    assert pad.do_laco == 0
    assert pad.escritas
    assert not [x for x in linhas if x["event"] == "entrada_sem_fio"]


@_com_o_laco_sem_a_maquina
@pytest.mark.parametrize("quantos", [1, 4])
def test_o_repouso_segue_sem_aperto_quando_o_laco_para(monkeypatch, quantos):
    monkeypatch.setattr(lc, "JANELA_DO_REPOUSO_S", 60.0)
    leitores = {n: _leitor(n) for n in range(1, quantos + 1)}
    pads = {n: _PadDaMesaDeQuatro({}) for n in leitores}
    daemon = _LacoForaDaMesa(_gerente(leitores, pads), poll_hz=60)  # type: ignore[arg-type]
    daemon._gamepad_device = None
    seguiram, acordado = [], _AcordadoQueAnota()

    async def cenario() -> None:
        await asyncio.sleep(0.3)
        lc._o_aperto_do_laco(daemon).fio._acordado = acordado
        seguiram.append(_seguem_sem_o_laco(pads, com_aperto=False))

    asyncio.run(daemon.rodar(cenario))
    assert seguiram == [True], O_REPOUSO_SEGUE_NO_FIO_DA_ENTREGA
    assert max(acordado.prazos) <= 1.01 * PERIODO_DA_MESA_S, O_REPOUSO_SEGUE_NO_FIO_DA_ENTREGA


class _PadQueDescansa(_PadDaMesaDeQuatro):
    def __init__(self) -> None:
        super().__init__({})
        self.entregue = True

    def nada_a_entregar(self) -> bool:
        return self.entregue


def _a_mesa_em_descanso(monkeypatch: pytest.MonkeyPatch, quantos: int, passo: float, cenario: Any) -> None:
    monkeypatch.setattr(lc, "DESCANSO_DEPOIS_DE_S", 0.1)
    monkeypatch.setattr(lc, "PASSO_DO_DESCANSO_S", passo)
    leitores = {n: _leitor(n) for n in range(1, quantos + 1)}
    pads = {n: _PadQueDescansa() for n in leitores}
    daemon = _LacoForaDaMesa(_gerente(leitores, pads), poll_hz=60)  # type: ignore[arg-type]
    daemon._gamepad_device = None

    async def correr() -> None:
        fio = lc._o_aperto_do_laco(daemon).fio
        for _ in range(400):
            if fio._descansa:
                break
            await asyncio.sleep(0.01)
        assert fio._descansa
        await cenario(leitores, pads)

    asyncio.run(daemon.rodar(correr))


@_com_o_laco_sem_a_maquina
@pytest.mark.parametrize("quantos", [1, 4])
def test_o_controle_parado_descansa_e_o_pad_segue_falando(monkeypatch, quantos):
    contas: list[int] = []

    async def cenario(_leitores: Any, pads: Any) -> None:
        antes = {n: len(pad.escritas) for n, pad in pads.items()}
        await asyncio.sleep(1.0)
        contas.extend(len(pad.escritas) - antes[n] for n, pad in pads.items())

    _a_mesa_em_descanso(monkeypatch, quantos, lc.PASSO_DO_DESCANSO_S, cenario)
    assert len(contas) == quantos
    assert all(3 <= conta <= 14 for conta in contas), contas


@_com_o_laco_sem_a_maquina
@pytest.mark.parametrize("quem", ["aperto", "jogo"])
def test_o_que_chega_no_descanso_sai_na_hora(monkeypatch, quem):
    saiu: list[bool] = []

    async def cenario(leitores: Any, pads: Any) -> None:
        antes = len(pads[1].escritas)
        if quem == "aperto":
            _apertar(leitores[1], ecodes.BTN_SOUTH, 1)
        else:
            pads[1].entregue = False
            virtual_pad.tirar_do_descanso()
        for _ in range(200):
            if len(pads[1].escritas) > antes:
                break
            await asyncio.sleep(0.01)
        saiu.append(len(pads[1].escritas) > antes)
        if quem == "aperto":
            saiu.append(pads[1].botoes[-1][1])

    _a_mesa_em_descanso(monkeypatch, 1, 30.0, cenario)
    assert saiu and all(saiu)


_O_QUE_IMPEDE_O_DESCANSO: dict[str, Callable[[Any, Any, Any, pytest.MonkeyPatch], object]] = {
    "botão": lambda d, leitor, pad, m: _apertar(leitor, ecodes.BTN_SOUTH, 1),
    "gatilho": lambda d, leitor, pad, m: _mexer(leitor, l2=90),
    "leitor-sem-nó": lambda d, leitor, pad, m: setattr(leitor, "_device_path", None),
    "jogo": lambda d, leitor, pad, m: setattr(pad, "entregue", False),
    "navegação": lambda d, leitor, pad, m: setattr(d, "_retrato_da_navegacao", 1),
    "cursor-do-toque": lambda d, leitor, pad, m: setattr(d, "_cursor_do_toque", {"p1": 1}),
    "acessível": lambda d, leitor, pad, m: m.setattr(acessivel.PedidoQueVale, "vale", lambda _s: 1),
    "acionador": lambda d, leitor, pad, m: setattr(d, gp._ATRIBUTO_DA_PONTE, _ponte_com_um_aberto()),
    "filtro": lambda d, leitor, pad, m: filtro_de_botao.definir_ativo(
        d.store, filtro_de_botao.Filtro(repique_s=0.01)),
    "turbo": lambda d, leitor, pad, m: ab.definir_ativo(
        d.store, ab.Ativacao(repetir=frozenset({"cross"}))),
    "movimento": lambda d, leitor, pad, m: m.setattr(gp, "roteador_ativo", lambda _s: 1),
    "edge": lambda d, leitor, pad, m: setattr(
        d.controller, "_handles", {"p1": SimpleNamespace(is_edge=True)}),
}


def _ponte_com_um_aberto() -> Any:
    ponte = gp.PonteDosAcionadores()
    ponte._abertos["pedal"] = cast(Any, object())
    return ponte


@_com_o_laco_sem_a_maquina
@pytest.mark.parametrize("lugar", ["p1", "p2"])
@pytest.mark.parametrize("impede", sorted(_O_QUE_IMPEDE_O_DESCANSO))
def test_o_que_impede_o_descanso_da_entrega(monkeypatch, impede, lugar):
    leitor, pad = _leitor(1), _PadQueDescansa()
    daemon = _daemon_do_primario(leitor, pad)  # type: ignore[arg-type]
    if lugar == "p2":
        daemon = _LacoForaDaMesa(_gerente({2: leitor}, {2: pad}), poll_hz=60)  # type: ignore[dict-item]
        daemon._gamepad_device = None
    assert gp.a_entrega_pode_descansar(daemon)
    _O_QUE_IMPEDE_O_DESCANSO[impede](daemon, leitor, pad, monkeypatch)
    assert not gp.a_entrega_pode_descansar(daemon)


@pytest.mark.parametrize("campo, valor", [
    ("_last_sent", (9, 0)), ("_rumble_a_entregar", (0, 0)), ("_rumble_pico_a_entregar", (9, 9)),
    ("_rumble_toque_restante", 1), ("_fim_de_sessao_a_entregar", True),
    ("_mic_solta_a_entregar", True), ("_replica_pending", {"luz": 1}),
    ("_gadget_caiu", True), ("_gadget_falhou", True)])
def test_o_pad_dualsense_com_algo_do_jogo_a_entregar_nao_descansa(campo, valor):
    pad = uhid_ep.UhidDualSense(player=1, blueprint=None)
    assert pad.nada_a_entregar()
    setattr(pad, campo, valor)
    assert not pad.nada_a_entregar()


def test_o_pad_xbox_so_descansa_com_o_fio_da_vibracao_de_pe():
    pad = uinput_ep.UinputGamepad.for_flavor("xbox")
    assert pad.nada_a_entregar()
    pad._ff_supported = True
    assert not pad.nada_a_entregar()
    pad._ff_fio = cast(Any, SimpleNamespace(is_alive=lambda: True))
    assert pad.nada_a_entregar()
    pad._ff_devidos.add(1)
    assert not pad.nada_a_entregar()


def test_o_comando_do_jogo_no_pad_dualsense_tira_do_descanso(monkeypatch):
    toques: list[int] = []
    monkeypatch.setattr(virtual_pad, "_quem_tira_do_descanso", lambda: toques.append(1))
    pad = uhid_ep.UhidDualSense(player=1, blueprint=None)
    pad._handle_event(struct.pack("<I", uhid_ep.UHID_OPEN))
    assert not toques
    pad._replica_pending["luz"] = 1  # type: ignore[index]
    pad._handle_event(struct.pack("<I", uhid_ep.UHID_OPEN))
    assert toques == [1]


@_com_o_laco_sem_a_maquina
def test_o_tique_espera_so_o_que_o_laco_pediu(monkeypatch):
    daemon, pedidos = _LacoForaDaMesa(_gerente({}, {}), poll_hz=60), []

    async def esperar(espera: Any, timeout: float) -> None:
        espera.close()
        pedidos.append(timeout)

    async def cenario() -> None:
        with monkeypatch.context() as troca:
            troca.setattr(asyncio, "wait_for", esperar)
            await lc._esperar_o_tique(daemon, asyncio.Event(), PERIODO_DA_MESA_S)

    asyncio.run(cenario())
    assert pedidos == [PERIODO_DA_MESA_S]


@_com_o_laco_sem_a_maquina
@pytest.mark.parametrize("com_jogador", [False, True])
def test_sem_pad_a_repousar_o_fio_da_entrega_nao_acorda_sozinho(com_jogador):
    leitores = {2: _leitor(2)} if com_jogador else {}
    gerente = _gerente(leitores, {n: None for n in leitores})  # type: ignore[misc]
    daemon = _LacoForaDaMesa(gerente, poll_hz=60)
    daemon._gamepad_device = None

    async def cenario() -> None:
        await asyncio.sleep(0.5)

    asyncio.run(daemon.rodar(cenario))
    voltas = daemon.store.counter("poll.volta_do_aperto")
    assert voltas == 0


@_com_o_laco_sem_a_maquina
def test_o_fio_da_entrega_dorme_quando_o_ultimo_pad_sai(monkeypatch):
    monkeypatch.setattr(lc, "JANELA_DO_REPOUSO_S", 0.1)
    pad = _PadDaMesaDeQuatro({})
    gerente = _gerente({2: _leitor(2)}, {2: pad})  # type: ignore[dict-item]
    daemon = _LacoForaDaMesa(gerente, poll_hz=60)
    daemon._gamepad_device = None
    contas: list[int] = []

    async def cenario() -> None:
        await asyncio.sleep(0.25)
        contas.append(daemon.store.counter("poll.volta_do_aperto"))
        next(iter(gerente._players.values())).vpad = None
        await asyncio.sleep(0.3)
        contas.append(daemon.store.counter("poll.volta_do_aperto"))
        await asyncio.sleep(0.3)
        contas.append(daemon.store.counter("poll.volta_do_aperto"))

    asyncio.run(daemon.rodar(cenario))
    assert contas[0] >= 5
    assert contas[2] == contas[1]


@_com_o_laco_sem_a_maquina
def test_sem_o_fio_da_entrada_o_tique_escreve_e_o_repouso_nao_para(monkeypatch):
    monkeypatch.setattr(lc._FioDaEntrada, "_correr", lambda self: None)
    leitores = {n: _leitor(n) for n in (2, 3)}
    laco: dict[str, int] = {}
    pads = {n: _PadDaMesaDeQuatro(laco) for n in leitores}
    gerente, tiques = _gerente(leitores, pads), []  # type: ignore[arg-type]
    repassar = gerente.forward_all
    monkeypatch.setattr(gerente, "forward_all", lambda **k: tiques.append(1) or repassar(**k))
    daemon = _LacoForaDaMesa(gerente, poll_hz=60)
    daemon._gamepad_device = None

    async def cenario() -> None:
        laco["fio"] = threading.get_ident()
        while len(tiques) < 30:
            await asyncio.sleep(0.01)

    with capture_logs() as linhas:
        asyncio.run(daemon.rodar(cenario))
    assert {n: len(pad.escritas) for n, pad in pads.items()} == dict.fromkeys(pads, len(tiques))
    assert len([x for x in linhas if x["event"] == "entrada_sem_fio"]) == 1


def _os_atrasos_da_volta(cena: Callable[[Any, lc._FioDaEntrada], None]) -> list[dict[str, Any]]:
    daemon = _daemon_do_primario(_leitor(1), _PadDoJogoE11())

    async def cenario() -> None:
        vigia = vdl.VigiaDoLaco(limite_s=1e9, passo_s=0.01, avisar=lambda *_a, **_k: None,
                               saida=io.StringIO())
        vigia.ligar()
        try:
            fio = lc._OAperto(asyncio.get_running_loop(), daemon).fio
            await asyncio.sleep(0.03)
            cena(daemon, fio)
            await asyncio.sleep(0.15)
        finally:
            vigia.desligar()

    with capture_logs() as linhas:
        asyncio.run(cenario())
    return [x for x in linhas if x["event"] == "entrada_volta_atrasada"]


@_com_o_laco_sem_a_maquina
def test_a_volta_atrasada_diz_a_funcao_que_prendeu_a_trava():
    def prender(daemon: Any, fio: lc._FioDaEntrada) -> None:
        preso = threading.Event()
        escrever = daemon._gamepad_device.forward_analog

        def devagar(**eixos: int) -> None:
            if threading.current_thread().name == "quem-prende":
                preso.set()
                time.sleep(0.040)
            escrever(**eixos)

        daemon._gamepad_device.forward_analog = devagar
        _numa_thread_com_nome(
            lambda: gp.dispatch_gamepad(daemon, daemon._last_state, frozenset(), manter=False),
            "quem-prende",
        )
        assert preso.wait(1.0)
        fio.acordar()

    linhas = _os_atrasos_da_volta(prender)
    assert linhas
    assert linhas[0]["ms"] >= 16
    assert "dispatch_gamepad@gamepad.py" in linhas[0]["quem"]
    assert len(linhas) == 1


def _a_volta_espera_aqui() -> None:
    time.sleep(0.08)


class _OProcessadorAndaComORelogio:
    thread_time = staticmethod(time.monotonic)

    def __getattr__(self, nome: str) -> Any:
        return getattr(time, nome)


def _a_primeira_volta_atrasada(monkeypatch: pytest.MonkeyPatch, trabalha: bool) -> list[Any]:
    if trabalha:
        monkeypatch.setattr(lc, "time", _OProcessadorAndaComORelogio())
    monkeypatch.setattr(lc, "_volta_do_aperto", lambda d, v=lc._volta_do_aperto: (_a_volta_espera_aqui(), v(d)))
    linhas = _os_atrasos_da_volta(lambda _daemon, fio: fio.acordar())
    return [(x["quem"], x["ms"] >= 60, x["cpu_ms"] >= 60, x["onde"].split(":")[::2]) for x in linhas[:1]]


_ONDE_A_VOLTA_ESPERA = ["test_entrada_do_controle.py", "_a_volta_espera_aqui"]


@_com_o_laco_sem_a_maquina
def test_a_volta_atrasada_com_a_trava_livre_diz_gil(monkeypatch):
    assert _a_primeira_volta_atrasada(monkeypatch, False) == [("gil", True, False, _ONDE_A_VOLTA_ESPERA)]


@_com_o_laco_sem_a_maquina
def test_a_volta_que_trabalha_sozinha_diz_a_volta_e_nao_gil(monkeypatch):
    assert _a_primeira_volta_atrasada(monkeypatch, True) == [("a_volta", True, True, _ONDE_A_VOLTA_ESPERA)]

def _numa_thread_com_nome(alvo: Callable[[], None], nome: str) -> threading.Thread:
    fio = threading.Thread(target=alvo, name=nome, daemon=True)
    fio.start()
    return fio


def _motion() -> MotionSensorReader:
    return MotionSensorReader(
        device_path=Path("/nao/existe/event-do-movimento"), target_uniq="aa:bb:cc:00:00:01"
    )


def _quadro_de_movimento(leitor: MotionSensorReader, relogio: _RelogioE11) -> None:
    for codigo in (ecodes.ABS_RX, ecodes.ABS_RY, ecodes.ABS_RZ):
        leitor._handle_event(_Evento(ecodes.EV_ABS, codigo, 900), ecodes)
    leitor._handle_event(relogio.sincronia(), ecodes)


@_com_o_laco_sem_a_maquina
def test_o_quadro_de_movimento_acorda_quando_o_giro_vai_ao_stick(despertares):
    pergunta_feita: list[str | None] = []

    def pergunta(uniq: str | None) -> bool:
        pergunta_feita.append(uniq)
        return True

    er.definir_o_despertador(lambda: despertares.append(time.monotonic()), pergunta)
    leitor, relogio = _motion(), _RelogioE11()
    _quadro_de_movimento(leitor, relogio)
    assert len(despertares) == 1
    assert pergunta_feita == ["aa:bb:cc:00:00:01"]


@_com_o_laco_sem_a_maquina
def test_o_quadro_de_movimento_cala_quando_ninguem_mistura_o_giro(despertares):
    er.definir_o_despertador(lambda: despertares.append(time.monotonic()), lambda _u: False)
    _quadro_de_movimento(_motion(), _RelogioE11())
    assert despertares == []


@_com_o_laco_sem_a_maquina
def test_sem_pergunta_o_movimento_nunca_acorda(despertares):
    _quadro_de_movimento(_motion(), _RelogioE11())
    assert despertares == []


UNIQ = "aa:bb:cc:00:00:01"


OUTRO = "aa:bb:cc:00:00:02"


@_com_o_laco_sem_a_maquina
@pytest.mark.parametrize(
    ("arranjo", "esperado"),
    [
        (roteador.ArranjoDeMovimento(destino=roteador.DESTINO_ANALOGICO_DIREITO), True),
        (roteador.ArranjoDeMovimento(destino=roteador.DESTINO_ANALOGICO_ESQUERDO), True),
        (roteador.ArranjoDeMovimento(destino=roteador.DESTINO_MOUSE), False),
        (roteador.ArranjoDeMovimento(), False),
        (None, False),
    ],
)
def test_quem_pergunta_pelo_movimento_olha_o_arranjo_da_mesa(arranjo, esperado):
    daemon = SimpleNamespace(store=StateStore())
    roteador.definir_ativo(daemon.store, arranjo)
    assert lc._o_movimento_vai_ao_stick(daemon, UNIQ) is esperado


@_com_o_laco_sem_a_maquina
def test_quem_pergunta_pelo_movimento_olha_o_arranjo_da_peca():
    daemon = SimpleNamespace(store=StateStore())
    roteador.definir_da_peca(
        daemon.store,
        UNIQ,
        roteador.ArranjoDeMovimento(destino=roteador.DESTINO_ANALOGICO_DIREITO),
    )
    assert lc._o_movimento_vai_ao_stick(daemon, UNIQ) is True
    assert lc._o_movimento_vai_ao_stick(daemon, OUTRO) is False


@_com_o_laco_sem_a_maquina
def test_sem_store_a_pergunta_do_movimento_responde_nao():
    assert lc._o_movimento_vai_ao_stick(SimpleNamespace(), UNIQ) is False


@_com_o_laco_sem_a_maquina
def test_o_laco_liga_a_pergunta_do_movimento_ao_despertador():
    leitor = _leitor(1)
    pad = _PadDoJogoE11()
    daemon = _daemon_do_primario(leitor, pad)
    roteador.definir_ativo(
        daemon.store, roteador.ArranjoDeMovimento(destino=roteador.DESTINO_ANALOGICO_DIREITO)
    )
    movimento, relogio = _motion(), _RelogioE11()

    async def cenario() -> int:
        parada = asyncio.Event()
        espera = asyncio.create_task(lc._esperar_o_tique(daemon, parada, 1.0))
        await asyncio.sleep(0.1)
        _numa_thread(lambda: _quadro_de_movimento(movimento, relogio)).join()
        await asyncio.sleep(0.1)
        voltas = daemon.store.counter("poll.volta_do_aperto")
        parada.set()
        await espera
        return int(voltas)

    assert asyncio.run(cenario()) == 1


@_com_o_laco_sem_a_maquina
def test_o_despertador_nao_empilha_chamadas_enquanto_a_volta_nao_come_a_anterior():
    leitor = _leitor(1)
    daemon = _daemon_do_primario(leitor, _PadDoJogoE11())
    chamadas: list[int] = []

    async def cenario() -> None:
        aperto = lc._o_aperto_do_laco(daemon)
        original = aperto.laco.call_soon_threadsafe

        def contar(*a: Any, **k: Any) -> Any:
            chamadas.append(1)
            return original(*a, **k)

        aperto.laco.call_soon_threadsafe = contar  # type: ignore[method-assign, assignment]
        for _ in range(3):
            er._acordar_quem_entrega_ao_jogo()
        await asyncio.sleep(0.05)

    asyncio.run(cenario())
    assert chamadas == [], f"{len(chamadas)} chamadas ao laço asyncio"
    assert 1 <= daemon.store.counter("poll.volta_do_aperto") <= 2


@_com_o_laco_sem_a_maquina
def test_a_demora_do_aperto_vai_do_evento_mais_antigo_ate_a_entrega():
    agora = [100.0]
    demoras = da.DemoraDoAperto(agora=lambda: agora[0])
    demoras.chegou("aa:bb:cc:00:00:01", 99.990)
    demoras.chegou("aa:bb:cc:00:00:01", 99.999)
    demoras.chegou("aa:bb:cc:00:00:02", 99.940)
    assert demoras.entregue() == []
    agora[0] = 100.0 + da.JANELA_S
    demoras.chegou("aa:bb:cc:00:00:01", agora[0] - 0.002)
    assert demoras.entregue() == [
        {"controle": "aa:bb:cc:00:00:01", "apertos": 2, "pior_ms": 10.0,
         "acima_de_8_ms": 1, "acima_de_16_ms": 0, "acima_de_50_ms": 0},
        {"controle": "aa:bb:cc:00:00:02", "apertos": 1, "pior_ms": 60.0,
         "acima_de_8_ms": 1, "acima_de_16_ms": 1, "acima_de_50_ms": 1},
    ]
    assert demoras.entregue() == []


@_com_o_laco_sem_a_maquina
def test_o_primario_que_a_volta_nao_entrega_espera_quem_o_entrega():
    agora = [100.0]
    demoras = da.DemoraDoAperto(agora=lambda: agora[0])
    demoras.chegou("aa:bb:cc:00:00:01", 99.990)
    demoras.chegou("aa:bb:cc:00:00:02", 99.990)
    assert demoras.entregue(lambda controle: controle != "aa:bb:cc:00:00:01") == []
    assert list(demoras._esperando) == ["aa:bb:cc:00:00:01"]
    agora[0] = 100.0 + da.JANELA_S
    linhas = demoras.entregue(lambda controle: controle == "aa:bb:cc:00:00:01")
    assert [(linha["controle"], linha["pior_ms"]) for linha in linhas] == [
        ("aa:bb:cc:00:00:01", 60010.0), ("aa:bb:cc:00:00:02", 10.0)]


@_com_o_laco_sem_a_maquina
def test_o_aperto_do_leitor_entra_na_conta_da_demora(monkeypatch):
    demoras = da.DemoraDoAperto(agora=lambda: 50.0)
    monkeypatch.setattr(er, "DEMORAS", demoras)
    leitor = _leitor(1)
    _apertar(leitor, ecodes.BTN_SOUTH, 1)
    assert len(demoras._esperando) == 1


_hermetico = pytest.fixture(name="_hermetico")(_apoio_a_mesa_do_jogo_seguinte._hermetico.__wrapped__)


casa_do_relogio = relogio.casa


_RAIZ = Path(__file__).resolve().parents[2]


_MATERIALIZAR = le.materialize_launch_env


_ALLOWLIST = le.steam_input_appids


_STAT = os.stat


_EVENTOS = {"open", "os.scandir", "os.listdir", "os.mkdir", "os.rename", "os.remove"}


_ROTAS = ("tique", "ping", "status do wrapper")


_XBOX: dict[str, Any] = {"kind": "gamepad", "gamepad_flavor": "xbox", "caminho": "xbox"}


_MODOS: dict[str, dict[str, Any] | None] = {
    "DualSense": {"kind": "gamepad", "gamepad_flavor": "dualsense"},
    "Xbox": _XBOX,
    "Nintendo": {"kind": "gamepad", "gamepad_flavor": "nintendo"},
    "Nativo": {"kind": "native"},
    "desktop": {"kind": "desktop"},
    "Navegação": {"kind": "desktop", "arranjo": "navegacao"},
    "Point and click": {"kind": "desktop", "arranjo": "point_and_click"},
    "sem modo": None,
}


class _Espia:
    def __init__(self) -> None:
        self.fio: int | None = None
        self.vistos: list[str] = []

    def auditar(self, evento: str, args: tuple[Any, ...]) -> None:
        if self.fio == threading.get_ident() and evento in _EVENTOS:
            if sys._getframe(1).f_code.co_filename.startswith("<frozen importlib"):
                return
            caminho = str(args[0]) if args else ""
            if not caminho.endswith((".py", ".pyc")) and "__pycache__" not in caminho:
                self.vistos.append(f"{evento} {caminho}")

    def stat(self, caminho: Any, *a: Any, **k: Any) -> os.stat_result:
        if self.fio == threading.get_ident() and "__pycache__" not in str(caminho):
            self.vistos.append(f"stat {caminho}")
        return _STAT(caminho, *a, **k)


_ESPIA = _Espia()


sys.addaudithook(_ESPIA.auditar)


def _levanta(*_a: Any, **_k: Any) -> Any:
    raise OSError("sem disco")


@pytest.fixture
def _espia_desligada() -> Iterator[None]:
    yield
    _ESPIA.fio = None


@pytest.fixture()
def casa(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    perfis = tmp_path / "perfis"
    perfis.mkdir()
    allowlist = tmp_path / "steam_input_apps.txt"
    monkeypatch.setattr(xdg_paths, "profiles_dir", lambda ensure=False: perfis)
    monkeypatch.setattr(loader, "profiles_dir", lambda ensure=False: perfis)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.steam_launch_options.steam_input_allowlist_path",
        lambda: allowlist,
    )
    monkeypatch.setattr(le, "materialize_launch_env", _MATERIALIZAR)
    monkeypatch.setattr(le, "steam_input_appids", _ALLOWLIST)
    return SimpleNamespace(pasta=tmp_path, perfis=perfis, allowlist=allowlist)


def _perfil_denso(
    casa: SimpleNamespace, modo: dict[str, Any] | None = _XBOX, **campos: Any
) -> None:
    dados = json.loads(
        (_RAIZ / "assets" / "profiles_default" / "freestyle.json").read_text(encoding="utf-8"))
    dados["name"] = "Denso"
    dados["match"] = {"type": "criteria", "window_class": [f"steam_app_{JOGO_A}"]}
    dados["mode"] = modo
    dados["mic"].pop("volume")
    (casa.perfis / "denso.json").write_text(json.dumps({**dados, **campos}), encoding="utf-8")


def _lancar(casa: SimpleNamespace) -> tuple[int, int]:
    do_jogo = casa.pasta / f"steam_app_{JOGO_A}.env"
    do_jogo.write_text("A=1\n", encoding="utf-8")
    gravado_em = time.time() - 3600
    os.utime(do_jogo, (gravado_em, gravado_em))
    marca = (JOGO_A, int(time.time()))
    (casa.pasta / "last_run").write_text(
        f"appid={marca[0]}\nepoch={marca[1]}\npid={os.getpid()}\n", encoding="utf-8")
    return marca


def _servidor(mesa: _MesaE12, casa: SimpleNamespace) -> Any:

    servidor = IpcServer(
        controller=mesa.d.controller, store=mesa.d.store,
        profile_manager=ProfileManager(controller=mesa.d.controller, store=mesa.d.store),
        socket_path=casa.pasta / "arme.sock", daemon=mesa.d,
    )
    mesa.d._ipc_server = servidor
    return servidor


async def _o_arme_em_producao(
    mesa: _MesaE12, casa: SimpleNamespace, rota: str, *, antes: Callable[[], None] = lambda: None,
) -> list[str]:
    laco = asyncio.get_running_loop()

    def devolver(acao: Callable[[], None]) -> None:
        laco.call_soon_threadsafe(acao)

    escrevente = le.armar_o_escrevente(devolver, laco)
    servidor = _servidor(mesa, casa)
    try:
        caderno = le.CadernoDoLancamento(laco, lambda: None, 60.0, daemon=mesa.d)
        mesa.d._caderno_do_lancamento = caderno
        while caderno.folha() is None:
            await asyncio.sleep(0.005)
        await asyncio.sleep(0)
        antes()
        _ESPIA.vistos = []
        _ESPIA.fio = threading.get_ident()
        try:
            if rota == "tique":
                gp._reconciliar_launch(mesa.d)
            elif rota == "ping":
                await servidor._armar_launch()
            else:
                params = {"appid": JOGO_A}
                servidor._agendar_arming_do_launch(
                    params, {}, await servidor._folha_do_pedido(params))
        finally:
            _ESPIA.fio = None
    finally:
        await asyncio.to_thread(le.desarmar_o_escrevente, escrevente)
    return _ESPIA.vistos


def _medir(
    mesa: _MesaE12, casa: SimpleNamespace, rota: str, monkeypatch: pytest.MonkeyPatch,
    antes: Callable[[], None] = lambda: None,
) -> list[str]:
    monkeypatch.setattr(os, "stat", _ESPIA.stat)
    vistos = asyncio.run(_o_arme_em_producao(mesa, casa, rota, antes=antes))
    FIO_DO_PERFIL.submit(lambda: None).result(timeout=5)
    return vistos


def _pousar_em(mesa: _MesaE12, de_onde: str) -> None:
    if de_onde == "mouse":
        mesa.d.set_mouse_emulation(True, origin="profile")
    elif de_onde == "Nativo":
        mesa.d.set_native_mode(True, origin="profile")


@_com_hermetico
@_com_espia_desligada
@pytest.mark.parametrize("de_onde", ["gamepad", "mouse", "Nativo"])
@pytest.mark.parametrize("modo", _MODOS, ids=list(_MODOS))
@pytest.mark.parametrize("rota", _ROTAS)
def test_todo_modo_arma_sem_tocar_arquivo_e_as_bandeiras_chegam_ao_disco(
    casa, monkeypatch, rota, modo, de_onde,
):
    _perfil_denso(casa, _MODOS[modo])
    mesa = _MesaE12(monkeypatch, "bt", 1)
    _pousar_em(mesa, de_onde)
    marca = _lancar(casa)

    assert _medir(mesa, casa, rota, monkeypatch) == []

    assert mesa.d._launch_armed_for == marca
    assert mesa.d.store.active_profile == "Denso"
    kind = (_MODOS[modo] or {}).get("kind")
    if kind == "native":
        assert session_mod.load_native_mode()[0] is True
    elif kind == "desktop":
        assert mesa.d._gamepad_device is None
        assert session_mod.load_native_mode()[0] is False
        if de_onde == "gamepad":
            assert session_mod.load_gamepad_preference()[0] is False
    elif kind == "gamepad":
        assert session_mod.load_native_mode()[0] is False


@_com_hermetico
@_com_espia_desligada
def test_o_point_and_click_de_um_perfil_vem_da_lista_que_o_arme_leu(casa, monkeypatch):
    loader.save_profile(_perfil(JOGO_B))
    _perfil_denso(
        casa, _MODOS["Point and click"],
        mouse={"enabled": True, "point_and_click": f"perfil:jogo_{JOGO_B}"})
    mesa = _MesaE12(monkeypatch, "usb", 0)
    _lancar(casa)

    assert _medir(mesa, casa, "tique", monkeypatch) == []

    assert mesa.d.store.active_profile == "Denso"
    assert mesa.d._gamepad_device is None
    assert mesa.d._arranjo_lido_no_arme is None


@_com_hermetico
@_com_espia_desligada
def test_as_bandeiras_lidas_respondem_o_que_se_gravou_e_gravam_na_ordem(casa):
    session_mod.save_gamepad_emulation(True, "xbox")
    session_mod.save_mouse_emulation(False, speed=4, scroll_speed=2)
    lidas = session_mod.ler_as_bandeiras_do_modo()
    entregues: list[Callable[[], None]] = []

    with session_mod.com_as_bandeiras_lidas(lidas, entregues.append):
        session_mod.save_gamepad_emulation(False)
        session_mod.save_mouse_emulation(True)
        assert session_mod.load_gamepad_preference() == (False, None)
        assert session_mod.load_mouse_preference() == (True, 4, 2)

    assert session_mod.load_gamepad_preference() == (True, "xbox")
    assert len(entregues) == 3
    for entrega in entregues:
        entrega()
    assert session_mod.load_gamepad_preference() == (False, None)
    assert session_mod.load_mouse_preference() == (True, 4, 2)


@_com_hermetico
@_com_espia_desligada
def test_fora_do_laco_o_arme_grava_as_bandeiras_antes_de_voltar(casa, monkeypatch):
    _perfil_denso(casa, _MODOS["Nativo"])
    mesa = _MesaE12(monkeypatch, "usb", 0)
    _lancar(casa)
    folha = le.a_folha_com_o_arme(mesa.d)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.profiles.manager.FIO_DO_PERFIL.submit",
        lambda *_a, **_k: pytest.fail("fora do laço, a gravação esperou o fio"))

    le.arm_launch_profile(mesa.d, folha=folha)

    assert session_mod.load_native_mode()[0] is True


@_com_hermetico
@_com_espia_desligada
def test_a_leitura_sem_as_bandeiras_cai_no_caminho_de_sempre(casa, monkeypatch):
    mesa = _MesaE12(monkeypatch, "usb", 0)
    _lancar(casa)
    monkeypatch.setattr(session_mod, "_texto_no_disco", _levanta)

    leitura = le.a_folha_com_o_arme(mesa.d).arme

    assert leitura is not None and set(leitura.bandeiras.values()) == {None}


@_com_hermetico
@_com_espia_desligada
@pytest.mark.parametrize("rota", _ROTAS)
def test_o_jogo_sem_perfil_arma_sem_tocar_arquivo(casa, monkeypatch, rota):
    loader.save_profile(_perfil(JOGO_B))
    mesa = _MesaE12(monkeypatch, "usb", 1)
    mesa.d.store.set_active_profile(f"jogo_{JOGO_B}")
    marca = _lancar(casa)

    assert _medir(mesa, casa, rota, monkeypatch) == []

    assert mesa.d._launch_armed_for == marca
    assert set(mesa.mascaras().values()) == {"dualsense"}
    assert mesa.d._arranjo_lido_no_arme is None


@_com_hermetico
@_com_espia_desligada
@pytest.mark.parametrize("rota", _ROTAS)
def test_a_allowlist_arma_sem_tocar_arquivo_e_sem_a_mascara(casa, monkeypatch, rota):
    loader.save_profile(_perfil(JOGO_A, flavor="xbox", caminho="xbox"))
    casa.allowlist.write_text(f"{JOGO_A}\n", encoding="utf-8")
    mesa = _MesaE12(monkeypatch, "bt", 0)
    marca = _lancar(casa)

    assert _medir(mesa, casa, rota, monkeypatch) == []

    assert mesa.d._launch_armed_for == marca


@_com_hermetico
@_com_espia_desligada
@pytest.mark.parametrize("rota", _ROTAS)
def test_o_freestyle_ligado_arma_sem_tocar_arquivo(casa, monkeypatch, rota):
    loader.save_profile(_perfil(JOGO_A, flavor="xbox", caminho="xbox"))
    mesa = _MesaE12(monkeypatch, "usb", 0)
    ligar_o_freestyle(mesa.d.store, True)
    marca = _lancar(casa)

    assert _medir(mesa, casa, rota, monkeypatch) == []

    assert mesa.d._launch_armed_for == marca


@_com_hermetico
@_com_espia_desligada
@pytest.mark.parametrize("modo", ["Xbox", "Nativo", "desktop"])
@pytest.mark.parametrize("rota", _ROTAS)
def test_a_autoridade_do_jogo_que_acabou_se_decide_sem_o_proc_no_laco(
    casa, monkeypatch, rota, modo,
):

    _perfil_denso(casa, _MODOS[modo])
    mesa = _MesaE12(monkeypatch, "usb", 0)
    mesa.abrir_o_jogo(JOGO_B, EPOCH_A)
    mesa.fechar_o_jogo(10.0)
    monkeypatch.setattr(
        mesa.d, "_gather_game_signal_inputs", Daemon._gather_game_signal_inputs.__get__(mesa.d))
    _lancar(casa)

    assert _medir(mesa, casa, rota, monkeypatch) == []

    assert mesa.d.display_authority == "daemon"


@_com_hermetico
@_com_espia_desligada
@pytest.mark.parametrize("caso", ["sem lançamento", "outro jogo", "fora da janela"])
def test_o_status_do_wrapper_sem_lancamento_dele_nao_toca_arquivo(casa, monkeypatch, caso):
    _perfil_denso(casa)
    mesa = _MesaE12(monkeypatch, "usb", 0)
    appid, epoch = {
        "outro jogo": (JOGO_B, int(time.time())),
        "fora da janela": (JOGO_A, int(time.time() - le.LAUNCH_ARM_WINDOW_SEC - 30)),
    }.get(caso, (0, 0))
    if appid:
        (casa.pasta / "last_run").write_text(
            f"appid={appid}\nepoch={epoch}\npid={os.getpid()}\n", encoding="utf-8")

    assert _medir(mesa, casa, "status do wrapper", monkeypatch) == []

    assert mesa.d._launch_armed_for != (appid, epoch)


@_com_hermetico
@_com_espia_desligada
@pytest.mark.parametrize("rota", _ROTAS)
def test_a_autoridade_do_proprio_jogo_fica_sem_o_proc_no_laco(casa, monkeypatch, rota):

    loader.save_profile(_perfil(JOGO_A))
    mesa = _MesaE12(monkeypatch, "usb", 0)
    mesa.abrir_o_jogo(JOGO_A, EPOCH_A)
    monkeypatch.setattr(
        mesa.d, "_gather_game_signal_inputs", Daemon._gather_game_signal_inputs.__get__(mesa.d))
    marca = _lancar(casa)

    assert _medir(mesa, casa, rota, monkeypatch) == []

    assert mesa.d.display_authority == "game"
    assert mesa.d._launch_armed_for == marca


@_com_hermetico
@_com_espia_desligada
def test_a_leitura_fora_do_laco_responde_como_a_do_arme_na_hora(casa, monkeypatch):
    loader.save_profile(_perfil(JOGO_A, flavor="xbox", caminho="xbox"))
    mesa = _MesaE12(monkeypatch, "usb", 0)
    marca = _lancar(casa)

    leitura = le.a_folha_com_o_arme(mesa.d).arme
    na_hora = le._ler_o_arme(mesa.d, marca, le.steam_input_appids())

    assert leitura is not None
    assert leitura.marker == na_hora.marker == marca
    assert leitura.na_allowlist == na_hora.na_allowlist is False
    assert leitura.perfil == na_hora.perfil
    assert leitura.outro_jogo() == na_hora.outro_jogo()


@_com_hermetico
@_com_espia_desligada
def test_a_varredura_que_levanta_chega_ao_arme_como_levantou(casa, monkeypatch):
    mesa = _MesaE12(monkeypatch, "usb", 0)
    _lancar(casa)

    def quebrada(_d: Any, _a: int) -> tuple[bool, list[int]]:
        raise OSError("sem /proc")

    monkeypatch.setattr(le, "_ha_outro_jogo_vivo", quebrada)
    leitura = le.a_folha_com_o_arme(mesa.d).arme

    assert leitura is not None
    with pytest.raises(OSError, match="sem /proc"):
        leitura.outro_jogo()


@_com_hermetico
@_com_espia_desligada
def test_a_folha_le_o_arme_uma_vez_por_lancamento_e_nada_sem_lancamento(casa, monkeypatch):
    lidos: list[int] = []
    perfis: list[int] = []
    ler, carregar = le._ler_o_arme, le._load_profiles

    def contar_o_arme(daemon: Any, marker: tuple[int, int], *a: Any, **k: Any) -> Any:
        lidos.append(marker[0])
        return ler(daemon, marker, *a, **k)

    def contar_os_perfis(leitor: Any) -> list[Any]:
        if getattr(leitor, "perfis_lidos", None) is None:
            perfis.append(1)
        return carregar(leitor)

    monkeypatch.setattr(le, "_ler_o_arme", contar_o_arme)
    monkeypatch.setattr(le, "_load_profiles", contar_os_perfis)
    mesa = _MesaE12(monkeypatch, "usb", 0)
    loader.save_profile(_perfil(JOGO_A))
    perfis.clear()

    assert le.a_folha_com_o_arme(mesa.d).perfis is None
    assert (lidos, perfis) == ([], [])

    _lancar(casa)
    folha = le.a_folha_com_o_arme(mesa.d)
    for _passada in range(3):
        repetida = le.a_folha_com_o_arme(mesa.d, folha)
        assert repetida.arme is folha.arme
        folha = repetida
    assert (lidos, perfis) == ([JOGO_A], [1])

    loader.save_profile(_perfil(JOGO_B))
    folha = le.a_folha_com_o_arme(mesa.d, folha)
    assert (lidos, perfis) == ([JOGO_A, JOGO_A], [1, 1])

    (casa.pasta / "last_run").write_text(
        f"appid={JOGO_B}\nepoch={int(time.time()) + 1}\npid={os.getpid()}\n", encoding="utf-8")
    folha = le.a_folha_com_o_arme(mesa.d, folha)
    assert lidos == [JOGO_A, JOGO_A, JOGO_B]
    assert perfis == [1, 1]


@_com_hermetico
@_com_espia_desligada
def test_o_lancamento_fora_da_janela_nao_le_o_arme(casa, monkeypatch):
    mesa = _MesaE12(monkeypatch, "usb", 0)
    loader.save_profile(_perfil(JOGO_A))
    velho = int(time.time() - le.LAUNCH_ARM_WINDOW_SEC - 30)
    (casa.pasta / "last_run").write_text(
        f"appid={JOGO_A}\nepoch={velho}\npid={os.getpid()}\n", encoding="utf-8")

    folha = le.a_folha_do_pedido(mesa.d)

    assert folha.arme is None and folha.perfis is not None and len(folha.perfis) == 1


@_com_hermetico
@_com_espia_desligada
def test_a_folha_sem_a_leitura_do_marker_nao_arma_nem_le(casa, monkeypatch):
    mesa = _MesaE12(monkeypatch, "usb", 0)
    marca = _lancar(casa)
    monkeypatch.setattr(le, "_armar_o_jogo", lambda *_a: pytest.fail("armou sem a leitura"))

    resposta = le.arm_launch_profile(mesa.d, folha=le.ler_a_folha())

    assert resposta is None
    assert mesa.d._launch_armed_for != marca


@_com_hermetico
@_com_espia_desligada
def test_o_ultimo_jogo_grava_no_fio_do_perfil_e_fora_do_laco_na_hora(casa, monkeypatch):
    import hefesto_dualsense4unix.profiles.manager as manager

    fios: list[str] = []

    def anotar(nome: str) -> None:
        fios.append(threading.current_thread().name)

    monkeypatch.setattr(session_mod, "lembrar_o_ultimo_jogo", anotar)

    async def no_laco() -> None:
        manager._lembrar_o_ultimo_jogo_fora_do_laco("Jogo")

    asyncio.run(no_laco())
    FIO_DO_PERFIL.submit(lambda: None).result(timeout=5)
    manager._lembrar_o_ultimo_jogo_fora_do_laco("Jogo")

    assert fios[0].startswith("hefesto-perfil")
    assert fios[1] == threading.main_thread().name


@_com_hermetico
@_com_espia_desligada
def test_o_dono_igual_nao_volta_ao_arquivo_e_o_novo_grava(casa, monkeypatch):
    arquivo = casa.pasta / "run" / "dono"
    monkeypatch.setenv(gp.DONO_DO_P1_ENV, str(arquivo))
    gp.lembrar_o_dono_do_p1("aa:bb:cc:00:00:01")
    gp.lembrar_o_dono_do_p1("aa:bb:cc:00:00:02")
    assert arquivo.read_text(encoding="ascii") == "aa:bb:cc:00:00:02"
    monkeypatch.setattr(os, "stat", _ESPIA.stat)

    _ESPIA.vistos = []
    _ESPIA.fio = threading.get_ident()
    gp.lembrar_o_dono_do_p1("aa:bb:cc:00:00:02")
    _ESPIA.fio = None

    assert _ESPIA.vistos == []
    gp.lembrar_o_dono_do_p1("aa:bb:cc:00:00:01")
    assert arquivo.read_text(encoding="ascii") == "aa:bb:cc:00:00:01"


@_com_hermetico
@_com_espia_desligada
def test_o_tique_nao_cai_na_borda_do_arme_com_o_disco_preso(casa_do_relogio, monkeypatch):
    monkeypatch.setattr(le, "materialize_launch_env", _MATERIALIZAR)
    monkeypatch.setattr(le, "steam_input_appids", _ALLOWLIST)
    marca = (JOGO_A, int(time.time()))
    (casa_do_relogio.base / "last_run").write_text(
        f"appid={marca[0]}\nepoch={marca[1]}\npid={os.getpid()}\n", encoding="utf-8")
    relogio._dormindo(monkeypatch, "_ler_o_arme")
    segundos = 3.5
    daemon = relogio._Daemon(segundos)

    asyncio.run(daemon.rodar())

    assert daemon._launch_armed_for == marca
    assert len(daemon.despachos) / segundos > 40
    assert relogio._pior_buraco(daemon) < 1.0


@_com_hermetico
@_com_espia_desligada
def test_o_disco_preso_no_caderno_nao_segura_a_trava_da_escrita(casa, monkeypatch):
    mesa = _MesaE12(monkeypatch, "usb", 0)
    _lancar(casa)
    lendo, soltar = threading.Event(), threading.Event()
    ler = le._ler_o_arme

    def presa(*a: Any, **k: Any) -> Any:
        lendo.set()
        soltar.wait(3.0)
        return ler(*a, **k)

    monkeypatch.setattr(le, "_ler_o_arme", presa)
    fio = threading.Thread(target=le.a_folha_com_o_arme, args=(mesa.d,), daemon=True)
    fio.start()
    assert lendo.wait(2.0)
    try:
        assert le._TRAVA_DA_ESCRITA.acquire(blocking=False)
        le._TRAVA_DA_ESCRITA.release()
    finally:
        soltar.set()
        fio.join(3.0)


@_com_hermetico
@_com_espia_desligada
def test_o_status_do_wrapper_arma_na_resposta_com_a_leitura_fora_do_laco(casa, monkeypatch):
    loader.save_profile(_perfil(JOGO_A, flavor="xbox", caminho="xbox"))
    mesa = _MesaE12(monkeypatch, "usb", 0)
    marca = _lancar(casa)
    fios: list[str] = []
    ler = le.a_folha_do_pedido

    def lenta(daemon: Any) -> Any:
        fios.append(threading.current_thread().name)
        time.sleep(0.5)
        return ler(daemon)

    monkeypatch.setattr(le, "a_folha_do_pedido", lenta)
    servidor = _servidor(mesa, casa)

    async def corpo() -> tuple[int, Any]:
        voltas = 0

        async def contar() -> None:
            nonlocal voltas
            while True:
                voltas += 1
                await asyncio.sleep(0.02)

        contador = asyncio.ensure_future(contar())
        resposta = await servidor._handle_daemon_status({"appid": JOGO_A})
        contador.cancel()
        return voltas, resposta

    voltas, resposta = asyncio.run(corpo())

    assert fios and threading.main_thread().name not in fios
    assert voltas >= 10
    assert mesa.d._launch_armed_for == marca
    assert resposta["ambiente"]["appid"] == JOGO_A


@_com_hermetico
@_com_espia_desligada
def test_a_folha_do_pedido_que_levanta_nao_derruba_o_status(casa, monkeypatch):
    mesa = _MesaE12(monkeypatch, "usb", 0)
    marca = _lancar(casa)
    servidor = _servidor(mesa, casa)
    monkeypatch.setattr(le, "a_folha_do_pedido", _levanta)

    resposta = asyncio.run(servidor._handle_daemon_status({"appid": JOGO_A}))

    assert resposta["ambiente"]["appid"] == JOGO_A
    assert mesa.d._launch_armed_for == marca


DECISAO = "D-2310-O-ARME-NAO-ENCERRA-A-AUTORIDADE-DO-PROPRIO-JOGO"


assert DECISAO == DECISAO_ARME_DO_PROPRIO_JOGO


def _o_tique_ve_o_jogo(mesa: _MesaE13, tmp_path: Path, appid: int, *, por: str) -> None:
    if por == "o_processo":
        _processo(tmp_path, 5151, appid)
        mesa.varredura = {"appid_de_jogo_vivo": appid}
    else:
        mesa.varredura = {
            "marker": (appid, EPOCH_B), "marker_pid": 4242, "marker_pid_alive": True,
            "now": float(EPOCH_B) + 1,
        }
    assert mesa.tique() == "game"


@_com_hermetico
@pytest.mark.parametrize("por", ["o_processo", "o_marcador"])
def test_o_arme_do_jogo_que_o_tique_ja_viu_mantem_a_autoridade(tmp_path, monkeypatch, por):
    mesa = _MesaE13(monkeypatch, "bt", 0)
    _o_tique_ve_o_jogo(mesa, tmp_path, JOGO_A, por=por)
    mesa.lancar(tmp_path, JOGO_A, EPOCH_B)

    with capture_logs() as diario:
        resultado = _arme(mesa, tmp_path)

    assert resultado is not None and resultado["appid"] == JOGO_A
    assert _linhas(diario, "game_signal_transition") == []
    assert _linhas(diario, "launch_arm_autoridade_mantida_mesmo_jogo") != []
    assert mesa.d.display_authority == "game"


def _o_perfil_xbox_do(monkeypatch: pytest.MonkeyPatch, appid: int) -> None:
    perfil = _perfil(appid, flavor="xbox", caminho="xbox")
    monkeypatch.setattr(le, "_steam_profiles", lambda _d: [(appid, perfil)])


@_com_hermetico
@pytest.mark.parametrize("transporte", ["usb", "bt"])
def test_o_caminho_do_perfil_do_proprio_jogo_nao_e_adiado(tmp_path, monkeypatch, transporte):
    _o_perfil_xbox_do(monkeypatch, JOGO_A)
    mesa = _MesaE13(monkeypatch, transporte, 0)
    _o_tique_ve_o_jogo(mesa, tmp_path, JOGO_A, por="o_marcador")
    mesa.lancar(tmp_path, JOGO_A, EPOCH_B)
    assert mesa.d._gamepad_device.flavor == "dualsense"

    with capture_logs() as diario:
        resultado = _arme(mesa, tmp_path)

    assert resultado is not None and resultado["appid"] == JOGO_A
    assert _linhas(diario, "profile_mode_mascara_adiada_jogo_aberto") == []
    assert _linhas(diario, "vpad_recriacao_bloqueada_por_jogo") == []
    passagem = _linhas(diario, "pad_recriado_com_o_jogo_aberto")
    assert passagem and passagem[0]["decisao"] == DECISAO
    assert _linhas(diario, "game_signal_transition") == []
    assert mesa.d.display_authority == "game"
    assert mesa.d._gamepad_device.flavor == "xbox"
    assert mesa.d._pad_travado_pelo_lancamento == (JOGO_A, EPOCH_B)


@_com_hermetico
def test_o_arme_de_outro_jogo_segue_encerrando(tmp_path, monkeypatch):
    mesa = _MesaE13(monkeypatch, "usb", 0)
    mesa.abrir_o_jogo(JOGO_A, EPOCH_A)
    assert appid_da_autoridade(mesa.d) == JOGO_A
    mesa.fechar_o_jogo(10.0)
    mesa.lancar(tmp_path, JOGO_B, EPOCH_B)

    with capture_logs() as diario:
        _arme(mesa, tmp_path)

    assert [
        (x["de"], x["para"], x["evidencia"]) for x in _linhas(diario, "game_signal_transition")
    ] == [("game", "daemon", "daemon_outro_lancamento")]


@_com_hermetico
@pytest.mark.parametrize("a_autoridade_e_do", ["jogo_a", "jogo_b"])
def test_a_autoridade_de_outro_jogo_vivo_segue_recusando_a_recriacao(
    tmp_path, monkeypatch, a_autoridade_e_do,
):
    _o_perfil_xbox_do(monkeypatch, JOGO_B)
    mesa = _MesaE13(monkeypatch, "usb", 0)
    mesa.abrir_o_jogo(JOGO_A, EPOCH_A)
    _processo(tmp_path, 3131, JOGO_A)
    mesa.varredura = {"appid_de_jogo_vivo": JOGO_A if a_autoridade_e_do == "jogo_a" else JOGO_B}
    assert mesa.tique() == "game"
    mesa.lancar(tmp_path, JOGO_B, EPOCH_B)

    with capture_logs() as diario:
        _arme(mesa, tmp_path)

    assert mesa.d.display_authority == "game"
    assert _linhas(diario, "game_signal_transition") == []
    assert _linhas(diario, "pad_recriado_com_o_jogo_aberto") == []
    assert mesa.mascaras() == {"p1": "dualsense"}


@_com_hermetico
def test_a_passagem_vale_so_para_o_appid_da_autoridade(tmp_path, monkeypatch):
    mesa = _MesaE13(monkeypatch, "usb", 0)
    mesa.abrir_o_jogo(JOGO_A, EPOCH_A)
    mesa.d._pad_travado_pelo_lancamento = None

    def juiz() -> bool:
        return bool(
            gp._recriacao_bloqueada_por_jogo(mesa.d, origin="profile", motivo="regua")
        )

    assert juiz() is True
    with o_arme_do_proprio_jogo(JOGO_B):
        assert juiz() is True
    with o_arme_do_proprio_jogo(JOGO_A):
        assert juiz() is False
    assert juiz() is True
    with o_arme_do_proprio_jogo(None):
        assert juiz() is True


@_com_hermetico
def test_a_casca_guarda_o_appid_da_evidencia():
    relogio = _RelogioE13()
    sinal = GameSignal(time_fn=relogio)
    assert sinal.appid is None
    sinal.evaluate("game", session_open=True, appid=JOGO_A)
    assert sinal.appid == JOGO_A
    sinal.evaluate("game", session_open=True, appid=None)
    assert sinal.appid == JOGO_A
    sinal.evaluate("game", session_open=True, appid=JOGO_B)
    assert sinal.appid == JOGO_B
    sinal.evaluate("daemon", session_open=True)
    assert sinal.authority == "game" and sinal.appid == JOGO_B
    assert sinal.encerrar("regua") is True
    assert sinal.appid is None
    sinal.evaluate("game", session_open=True, appid=None)
    assert sinal.appid is None
    sinal.evaluate("game", session_open=True, appid=JOGO_A)
    sinal.mark_degraded("regua")
    assert sinal.appid is None


@_com_hermetico
def test_o_tique_do_daemon_passa_o_appid_da_evidencia_a_casca(tmp_path, monkeypatch):
    mesa = _MesaE13(monkeypatch, "usb", 0)
    mesa.varredura = {"appid_de_jogo_vivo": JOGO_A}
    leitura = mesa._ler()

    async def _varredura(_funcao: Any) -> dict[str, Any]:
        return leitura

    monkeypatch.setattr(mesa.d, "_run_blocking", _varredura)
    asyncio.run(mesa.d._sync_game_signal())

    assert mesa.d.display_authority == "game"
    assert appid_da_autoridade(mesa.d) == JOGO_A == lc._o_appid_da_evidencia(leitura)
    assert classify(**leitura) == "game"

    mesa.varredura = {}
    leitura = mesa._ler()
    asyncio.run(mesa.d._sync_game_signal())
    assert appid_da_autoridade(mesa.d) == JOGO_A


@_com_hermetico
def test_o_daemon_sem_o_sinal_nao_tem_autoridade_de_ninguem():

    assert appid_da_autoridade(SimpleNamespace(_game_signal=None)) is None
    assert appid_da_autoridade(SimpleNamespace()) is None


@_com_hermetico
def test_a_tarefa_nascida_no_arme_nao_herda_a_passagem(tmp_path, monkeypatch):
    import contextvars

    mesa = _MesaE13(monkeypatch, "usb", 0)
    _o_tique_ve_o_jogo(mesa, tmp_path, JOGO_A, por="o_marcador")
    mesa.lancar(tmp_path, JOGO_A, EPOCH_B)
    contextos: list[contextvars.Context] = []
    original = le._armar_o_jogo

    def _armar(*a: Any, **k: Any) -> Any:
        contextos.append(contextvars.copy_context())
        return original(*a, **k)

    monkeypatch.setattr(le, "_armar_o_jogo", _armar)
    _arme(mesa, tmp_path)
    assert contextos

    bloqueada = contextos[0].run(
        gp._recriacao_bloqueada_por_jogo, mesa.d, origin="profile", motivo="regua"
    )

    assert bloqueada is True


MESAS_E14 = {
    "um-cabo": ("usb",),
    "um-radio": ("bt",),
    "quatro-misturados": ("usb", "bt", "bt", "usb"),
}


@pytest.fixture
def _ambiente_e14(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(evdev_reader, "discover_gamepads", lambda **_k: [])
    monkeypatch.setattr(bp, "TETO_DA_ABERTURA_NA_VOLTA_SEC", 0.5)
    rel.RELOGIO.limpar()
    saida_presa.limpar()
    yield
    rel.RELOGIO.limpar()
    saida_presa.limpar()


def _mesa_e14(de_pe: tuple[str, ...]) -> tuple[PyDualSenseController, list[_Handle]]:
    chaves = [
        (f"aa:bb:cc:00:00:0{n + 1}", f"/ensaio/hidraw{n}".encode(), False)
        for n in range(len(de_pe))
    ]
    transportes = {path: t for (_m, path, _e), t in zip(chaves, de_pe, strict=True)}
    abertos: list[_Handle] = []
    ctl = PyDualSenseController()
    ctl._enumerate_device_keys = lambda: chaves  # type: ignore[method-assign]

    def abrir(path: bytes, *, is_edge: bool) -> _Handle:
        del is_edge
        handle = _Handle(path, transportes[path])
        abertos.append(handle)
        return handle

    ctl._open_one = abrir  # type: ignore[method-assign]
    return ctl, abertos


@_com_ambiente_e14
@pytest.mark.parametrize("mesa", sorted(MESAS_E14))
def test_o_handle_morto_se_troca_e_os_vizinhos_ficam(mesa):
    ctl, abertos = _mesa_e14(MESAS_E14[mesa])
    ctl.connect()
    assert ctl.is_connected()

    for chave in sorted(ctl._handles):
        antes = dict(ctl._handles)
        morto = antes[chave]
        morto.connected = False

        ctl.connect()

        assert morto.closed
        novo = ctl._handles[chave]
        assert novo is not morto and novo.connected
        assert novo._pinned_path == morto._pinned_path
        assert {k: h for k, h in ctl._handles.items() if k != chave} == {
            k: h for k, h in antes.items() if k != chave
        }
        assert ctl.is_connected()
        assert set(ctl.alvos_conectados()) == set(antes)
    assert len(abertos) == 2 * len(MESAS_E14[mesa])


@_com_ambiente_e14
@pytest.mark.parametrize("mesa", sorted(MESAS_E14))
def test_o_evdev_do_primario_se_liga_com_a_trava_do_backend_solta(mesa):
    ctl, _abertos = _mesa_e14(MESAS_E14[mesa])
    visto: list[tuple[str, bool]] = []

    def espiar(nome: str) -> None:
        de_verdade = getattr(ctl._evdev, nome)

        def espiao(*a: Any, **k: Any) -> Any:
            livre: list[bool] = []

            def tentar() -> None:
                livre.append(ctl._io_lock.acquire(timeout=0.2))
                if livre[0]:
                    ctl._io_lock.release()

            fio = threading.Thread(target=tentar)
            fio.start()
            fio.join()
            visto.append((nome, livre[0]))
            return de_verdade(*a, **k)

        setattr(ctl._evdev, nome, espiao)

    espiar("retarget")
    espiar("refresh_device")
    gestos = {
        "a volta": ctl.connect,
        "a carta": ctl.seguir_a_carta,
        "o número pedido": lambda: ctl.seguir_o_numero_pedido(sorted(ctl._handles)),
        "a vaga": ctl._ds_depois_da_vaga,
    }
    for nome, gesto in gestos.items():
        if ctl._handles:
            ctl._posto_vago_de = ctl._primary_key
            ctl._primary_key = None
        visto.clear()

        gesto()

        assert ctl._primary_key is not None, nome
        assert [n for n, _ in visto] == ["retarget", "refresh_device"], (nome, visto)
        assert all(livre for _, livre in visto), (
            f"{nome}: o nó do evdev foi procurado com a trava do backend na mão"
        )


@_com_ambiente_e14
def test_o_handle_que_esta_fechando_nao_se_troca():
    ctl, abertos = _mesa_e14(MESAS_E14["um-cabo"])
    ctl.connect()
    handle = next(iter(ctl._handles.values()))
    handle.connected = False
    handle._fechando = True  # type: ignore[attr-defined]

    ctl.connect()

    assert ctl._handles[next(iter(ctl._handles))] is handle
    assert len(abertos) == 1


class _NoQueTropeca(bp._DispositivoPorFd):
    def __init__(self, fd: int) -> None:
        super().__init__(fd)
        self.tropecou = threading.Event()

    def write(self, data: bytes) -> int:
        if not self.tropecou.is_set():
            self.tropecou.set()
            raise OSError(errno.EPROTO, "Protocol error")
        return super().write(data)


@pytest.fixture
def no_do_disco(tmp_path: Path) -> Iterator[tuple[bytes, socket.socket, int]]:
    caminho = tmp_path / "hidraw7"
    caminho.write_bytes(b"")
    nosso, do_kernel = socket.socketpair()
    yield str(caminho).encode(), do_kernel, nosso.detach()
    do_kernel.close()


def _handle(path: bytes, dispositivo: bp._DispositivoPorFd) -> bp._PinnedPyDualSense:
    h = bp._PinnedPyDualSense(path, is_edge=False, dispositivo=dispositivo)
    h.device = dispositivo
    h.is_edge = False
    h.light = DSLight()
    h.audio = DSAudio()
    h.triggerL = DSTrigger()
    h.triggerR = DSTrigger()
    h.state = DSState()
    h.battery = DSBattery()
    h.conType = ConnectionType.USB
    h.input_report_length = 64
    h.output_report_length = 48
    h.ds_thread = True
    h.connected = True
    h._throttle_sec = 0.002
    return h


def _girar_e14(h: bp._PinnedPyDualSense) -> threading.Thread:
    fio = threading.Thread(target=h.sendReport, daemon=True, name="volta")
    h.report_thread = fio
    fio.start()
    return fio


@_com_ambiente_e14
def test_o_tropeco_no_hidraw_vai_ao_diario(monkeypatch, no_do_disco):
    diario = _Diario()
    monkeypatch.setattr(bp, "logger", diario)
    caminho, _kernel, fd = no_do_disco
    dispositivo = _NoQueTropeca(fd)
    h = _handle(caminho, dispositivo)

    _girar_e14(h).join(timeout=5.0)

    assert dispositivo.tropecou.is_set()
    assert h.connected is False
    assert diario.eventos("report_thread_saiu") == [
        {"path": caminho, "tipo": "OSError", "errno": errno.EPROTO}
    ]


@_com_ambiente_e14
def test_o_fecho_e_o_no_que_saiu_ficam_calados(monkeypatch, no_do_disco, tmp_path):
    diario = _Diario()
    monkeypatch.setattr(bp, "logger", diario)
    caminho, _kernel, fd = no_do_disco
    h = _handle(caminho, bp._DispositivoPorFd(fd))
    montar = h.prepareReport

    def fechar_no_meio_da_volta() -> Any:
        h._baixar_o_sinal()
        return montar()

    h.prepareReport = fechar_no_meio_da_volta  # type: ignore[method-assign]
    _girar_e14(h).join(timeout=5.0)
    h.close()

    nosso, do_kernel = socket.socketpair()
    saiu = _handle(str(tmp_path / "hidraw8").encode(), bp._DispositivoPorFd(nosso.detach()))
    do_kernel.close()
    _girar_e14(saiu).join(timeout=5.0)

    assert saiu.connected is False
    assert diario.eventos("report_thread_saiu") == []


@_com_ambiente_e14
def test_a_leitura_que_tropeca_avisa_a_queda_uma_vez_e_o_fecho_nao(
    monkeypatch, no_do_disco,
    tmp_path,
):
    monkeypatch.setattr(bp, "logger", _Diario())
    caminho, _kernel, fd = no_do_disco
    quedas: list[str] = []
    h = _handle(caminho, _NoQueTropeca(fd))
    h._ao_cair = lambda: quedas.append("tropeço")

    _girar_e14(h).join(timeout=5.0)

    assert h.connected is False
    assert quedas == ["tropeço"]

    nosso, do_kernel = socket.socketpair()
    fechado = _handle(str(tmp_path / "hidraw9").encode(), bp._DispositivoPorFd(nosso.detach()))
    fechado._ao_cair = lambda: quedas.append("fecho")
    montar = fechado.prepareReport

    def fechar_no_meio_da_volta() -> Any:
        fechado._baixar_o_sinal()
        return montar()

    fechado.prepareReport = fechar_no_meio_da_volta  # type: ignore[method-assign]
    _girar_e14(fechado).join(timeout=5.0)
    fechado.close()
    do_kernel.close()

    assert quedas == ["tropeço"]


@_com_ambiente_e14
@pytest.mark.parametrize("mesa", sorted(MESAS_E14))
def test_todo_handle_da_mesa_avisa_a_queda_ao_controlador(mesa):
    ctl, _abertos = _mesa_e14(MESAS_E14[mesa])
    quedas: list[int] = []
    ctl.ouvir_as_quedas(lambda: quedas.append(1))
    ctl.connect()

    for n, handle in enumerate(sorted(ctl._handles.values(), key=lambda h: h._pinned_path)):
        handle.connected = False
        handle._ao_cair()
        assert len(quedas) == n + 1


@_com_ambiente_e14
def test_o_handle_que_ja_chega_morto_avisa_a_queda_na_hora():
    ctl, _abertos = _mesa_e14(MESAS_E14["quatro-misturados"])
    quedas: list[int] = []
    ctl.ouvir_as_quedas(lambda: quedas.append(1))
    abrir = ctl._open_one

    def abrir_morto(path: bytes, *, is_edge: bool) -> Any:
        handle = abrir(path, is_edge=is_edge)
        if path.endswith(b"hidraw2"):
            handle.connected = False
        return handle

    ctl._open_one = abrir_morto  # type: ignore[method-assign]
    ctl.connect()

    assert quedas == [1]


class _MesaDeQuatro:
    def __init__(self) -> None:
        self.connects: list[float] = []
        self.primary_uniq = None
        self.ouvinte: Any = None

    def connect(self) -> None:
        self.connects.append(time.monotonic())

    def is_connected(self) -> bool:
        return True

    def get_transport(self) -> str:
        return "usb"

    def ouvir_as_quedas(self, ouvinte: Any) -> None:
        self.ouvinte = ouvinte


PRAZO_DA_VOLTA_DEPOIS_DA_QUEDA_S = 1.0


@_com_ambiente_e14
def test_com_os_outros_de_pe_a_queda_de_um_acorda_a_volta_na_hora():
    async def _ensaio() -> float:
        mesa = _MesaDeQuatro()
        fios = ThreadPoolExecutor(2)
        parar = asyncio.Event()

        async def _bloqueante(funcao: Any, *args: Any) -> Any:
            return await asyncio.get_running_loop().run_in_executor(fios, funcao, *args)

        daemon = SimpleNamespace(
            controller=mesa,
            bus=EventBus(),
            store=None,
            _stop_event=parar,
            _is_stopping=parar.is_set,
            _run_blocking=_bloqueante,
            _arm_input_grace=lambda: None,
            is_native_mode=lambda: False,
            _tasks=[],
        )
        watch = SimpleNamespace(poll=lambda: False)
        tarefa = asyncio.create_task(conn.reconnect_loop(daemon, input_watch=watch))  # type: ignore[arg-type]
        try:
            fim = time.monotonic() + 5.0
            while mesa.ouvinte is None or not mesa.connects:
                assert time.monotonic() < fim
                await asyncio.sleep(0.01)
            await asyncio.sleep(0.3)
            antes = len(mesa.connects)
            comeco = time.monotonic()
            await asyncio.to_thread(mesa.ouvinte)
            while len(mesa.connects) == antes and time.monotonic() - comeco < 3.0:
                await asyncio.sleep(0.01)
            return time.monotonic() - comeco
        finally:
            parar.set()
            tarefa.cancel()
            await asyncio.gather(tarefa, return_exceptions=True)
            fios.shutdown(wait=False)

    gasto = asyncio.run(_ensaio())
    assert gasto < PRAZO_DA_VOLTA_DEPOIS_DA_QUEDA_S


class _NoDeSaida:
    def __init__(self) -> None:
        self.escritas = 0
        self.vence = False
        self.relatorios: list[bytes] = []

    def read(self, length: int) -> bytes | None:
        return self.relatorios.pop(0)[:length] if self.relatorios else None

    def write(self, dados: bytes) -> int:
        self.escritas += 1
        if self.vence:
            raise TimeoutError(errno.ETIMEDOUT, "a saída não aceitou o relatório no prazo")
        return len(dados)


def _handle_de_saida(path: bytes, transporte: str) -> tuple[bp._PinnedPyDualSense, _NoDeSaida]:
    no = _NoDeSaida()
    handle = bp._PinnedPyDualSense(path, is_edge=False)
    handle.device = no
    handle.conType = ConnectionType[transporte]
    return handle, no


def _o_recuo_acabou(chave: str, recuo: float | None = None) -> None:
    passo = saida_presa._presas[chave][1] if recuo is None else recuo
    saida_presa._presas[chave] = (time.monotonic() - 0.001, passo)


_QUADRO = [0x02] + [0] * 47


@_com_ambiente_e14
@pytest.mark.parametrize("transporte", ["USB", "BT"])
def test_a_escrita_que_vence_cala_o_no_e_o_vizinho_segue(transporte):
    preso, no = _handle_de_saida(b"/ensaio/hidraw7", transporte)
    vizinho, no_do_vizinho = _handle_de_saida(b"/ensaio/hidraw8", transporte)
    chave = preso._chave_da_saida
    no.vence = True

    with pytest.raises(TimeoutError):
        preso.writeReport(list(_QUADRO))
    assert no.escritas == 1
    assert saida_presa._presas[chave][1] == saida_presa.RECUO_INICIAL_S

    assert preso.writeReport(list(_QUADRO)) == 0
    assert preso._a_saida_espera_a_entrada(time.monotonic()) is True
    reaberto, no_reaberto = _handle_de_saida(b"/ensaio/hidraw7", transporte)
    assert reaberto.writeReport(list(_QUADRO)) == 0
    assert (no.escritas, no_reaberto.escritas) == (1, 0)

    assert vizinho.writeReport(list(_QUADRO)) == len(_QUADRO)
    assert vizinho._a_saida_espera_a_entrada(time.monotonic()) is False
    assert no_do_vizinho.escritas == 1

    for esperado in (2 * saida_presa.RECUO_INICIAL_S, 4 * saida_presa.RECUO_INICIAL_S):
        _o_recuo_acabou(chave)
        preso._registrar_leitura_viva()
        with pytest.raises(TimeoutError):
            preso.writeReport(list(_QUADRO))
        assert saida_presa._presas[chave][1] == esperado
    _o_recuo_acabou(chave, saida_presa.RECUO_MAX_S)
    preso._registrar_leitura_viva()
    with pytest.raises(TimeoutError):
        preso.writeReport(list(_QUADRO))
    assert saida_presa._presas[chave][1] == saida_presa.RECUO_MAX_S

    _o_recuo_acabou(chave)
    preso._registrar_leitura_viva()
    no.vence = False
    assert preso.writeReport(list(_QUADRO)) == len(_QUADRO)
    assert chave not in saida_presa._presas
    assert preso._a_saida_espera_a_entrada(time.monotonic()) is False


@_com_ambiente_e14
@pytest.mark.parametrize("transporte", ["USB", "BT"])
def test_a_saida_espera_a_entrada_muda_em_todo_transporte(transporte):
    handle, _no = _handle_de_saida(b"/ensaio/hidraw7", transporte)
    agora = time.monotonic()

    assert handle._a_saida_espera_a_entrada(agora) is False
    handle._leitura_vazia_desde = agora - bp.LEITURA_VAZIA_AVISO_SEC / 2
    assert handle._a_saida_espera_a_entrada(agora) is False
    handle._leitura_vazia_desde = agora - 2 * bp.LEITURA_VAZIA_AVISO_SEC
    assert handle._a_saida_espera_a_entrada(agora) is True


DECISAO_DA_LEITURA_NO_RECUO = "D-2112-A-LEITURA-NO-RECUO-NAO-ENCURTA-O-RECUO"


@_com_ambiente_e14
@pytest.mark.parametrize("transporte", ["USB", "BT"])
def test_o_no_em_recuo_so_volta_a_escrever_depois_de_ler(transporte):
    preso, no = _handle_de_saida(b"/ensaio/hidraw7", transporte)
    vizinho, no_do_vizinho = _handle_de_saida(b"/ensaio/hidraw8", transporte)
    chave = preso._chave_da_saida
    no.vence = True
    with pytest.raises(TimeoutError):
        preso.writeReport(list(_QUADRO))
    no.vence = False
    _o_recuo_acabou(chave)
    reaberto, no_reaberto = _handle_de_saida(b"/ensaio/hidraw7", transporte)
    reaberto._fixar_o_transporte(ConnectionType[transporte])
    reaberto.ds_thread = True

    with capture_logs() as linhas:
        for _volta in range(3):
            assert reaberto._esvaziar_a_fila() == []
            for handle in (preso, reaberto):
                assert handle.writeReport(list(_QUADRO)) == 0
                assert handle._a_saida_espera_a_entrada(time.monotonic()) is True
            assert vizinho.writeReport(list(_QUADRO)) == len(_QUADRO)
    assert (no.escritas, no_reaberto.escritas) == (1, 0)
    esperas = [x for x in linhas if x["event"] == "saida_presa_espera_leitura"]
    assert [x["no"] for x in esperas] == [chave]

    no_reaberto.relatorios.append(bytes(reaberto.input_report_length))
    assert len(reaberto._esvaziar_a_fila()) == 1
    assert reaberto.writeReport(list(_QUADRO)) == len(_QUADRO)
    assert no_reaberto.escritas == 1
    assert chave not in saida_presa._presas

    no_reaberto.vence = True
    with pytest.raises(TimeoutError):
        reaberto.writeReport(list(_QUADRO))
    no_reaberto.vence = False
    no_reaberto.relatorios.append(bytes(reaberto.input_report_length))
    assert len(reaberto._esvaziar_a_fila()) == 1
    assert reaberto.writeReport(list(_QUADRO)) == 0, DECISAO_DA_LEITURA_NO_RECUO
    assert vizinho.writeReport(list(_QUADRO)) == len(_QUADRO)
    _o_recuo_acabou(chave)
    assert reaberto.writeReport(list(_QUADRO)) == len(_QUADRO)
    assert (no_reaberto.escritas, no_do_vizinho.escritas) == (3, 4)


@_com_ambiente_e14
@pytest.mark.parametrize("transporte", ["USB", "BT"])
def test_a_poda_nao_solta_o_no_que_espera_a_leitura(transporte, tmp_path):
    preso, no = _handle_de_saida(b"/ensaio/hidraw7", transporte)
    saido, no_saido = _handle_de_saida(b"/ensaio/hidraw6", transporte)
    vizinho, no_do_vizinho = _handle_de_saida(b"/ensaio/hidraw8", transporte)
    preso._chave_da_saida = str(tmp_path)
    saido._chave_da_saida = str(tmp_path / "o-no-saiu")
    for handle, alvo in ((preso, no), (saido, no_saido)):
        alvo.vence = True
        with pytest.raises(TimeoutError):
            handle.writeReport(list(_QUADRO))
        alvo.vence = False
        _o_recuo_acabou(handle._chave_da_saida)
        ate, recuo = saida_presa._presas[handle._chave_da_saida]
        saida_presa._presas[handle._chave_da_saida] = (ate - saida_presa.RECUO_MAX_S - 1, recuo)

    no_do_vizinho.vence = True
    with pytest.raises(TimeoutError):
        vizinho.writeReport(list(_QUADRO))

    assert saido._chave_da_saida not in saida_presa._presas
    assert preso.writeReport(list(_QUADRO)) == 0
    assert no.escritas == 1


STARLIGHT_BLUE = "AA:BB:CC:00:00:01"


WHITE = "AA:BB:CC:00:00:02"


_HIDIOCSFEATURE_47 = (3 << 30) | (47 << 16) | (ord("H") << 8) | 0x06


class _HandleE15:

    def __init__(self, path: bytes, *, radio: bool = True) -> None:
        self._pinned_path = path
        self.conType = SimpleNamespace(name="BT" if radio else "USB")
        self.ps_pressed = Event()
        self.dpad_up = Event()
        self.r2_changed = Event()


def _backend_e15() -> PyDualSenseController:

    reader = EvdevReader(device_path=None)
    reader._device_path = None
    return PyDualSenseController(evdev_reader=reader)


def _mesa_e15(**handles: _HandleE15) -> PyDualSenseController:
    inst = _backend_e15()
    inst._handles = dict(handles)
    inst._primary_key = next(iter(handles))
    return inst


def _uniq(key: str) -> str:
    uniq = PyDualSenseController._key_to_uniq(key)
    assert uniq is not None
    return str(uniq)


class _Hidraw:
    def __init__(self) -> None:
        self.escritas: list[tuple[str, int, bytes]] = []
        self._caminhos: dict[int, str] = {}
        self.dono_do_caminho: dict[str, str] = {}

    def abrir(self, caminho: str) -> int:
        fd = os.open(os.devnull, os.O_RDONLY)
        self._caminhos[fd] = caminho
        return fd

    def ioctl(self, fd: int, pedido: int, buf: Any, mutavel: bool = False) -> int:
        if pedido & 0xFF == 0x08 and pedido >> 30 == 2:
            nome = self.dono_do_caminho.get(self._caminhos[fd], "").encode() + b"\0"
            buf[: len(nome)] = nome
            return len(nome)
        self.escritas.append((self._caminhos[fd], pedido, bytes(buf)))
        return len(buf)


@pytest.fixture()
def hidraw(monkeypatch: pytest.MonkeyPatch) -> _Hidraw:
    dubl = _Hidraw()
    monkeypatch.setattr(fcntl, "ioctl", dubl.ioctl)
    return dubl


def _mesa_no_hidraw(hidraw: _Hidraw, **handles: _HandleE15) -> PyDualSenseController:
    inst = _mesa_e15(**handles)
    for key, handle in handles.items():
        hidraw.dono_do_caminho[os.fsdecode(handle._pinned_path)] = key
    inst.set_feature_opener(hidraw.abrir)
    return inst


def test_o_verbo_escreve_o_0x08_so_no_controle_pedido(hidraw):
    azul, branco = _HandleE15(b"/dev/hidraw-falso-3"), _HandleE15(b"/dev/hidraw-falso-5")
    inst = _mesa_no_hidraw(hidraw, **{STARLIGHT_BLUE: azul, WHITE: branco})

    assert inst.desligar_o_controle(_uniq(WHITE)) is True

    assert [(caminho, pedido) for caminho, pedido, _ in hidraw.escritas] == [
        ("/dev/hidraw-falso-5", _HIDIOCSFEATURE_47)
    ]


def test_o_pedido_e_o_0x08_com_valor_2_assinado_com_a_semente_de_escrita(hidraw):
    inst = _mesa_no_hidraw(hidraw, **{WHITE: _HandleE15(b"/dev/hidraw-falso-5")})

    inst.desligar_o_controle(_uniq(WHITE))

    ((_, _, dados),) = hidraw.escritas
    assert len(dados) == 47
    assert dados[0] == 0x08 and dados[1] == 0x02
    assert dados[2:43] == bytes(41)
    assert int.from_bytes(dados[43:], "little") == bt_crc32(dados[:43], seed=0x53)
    assert int.from_bytes(dados[43:], "little") != bt_crc32(dados[:43], seed=0xA3), (
        "a semente da LEITURA (0xA3) o firmware recusa"
    )


def test_no_cabo_o_verbo_recusa_sem_escrever(hidraw):
    inst = _mesa_no_hidraw(hidraw, **{STARLIGHT_BLUE: _HandleE15(b"/dev/hidraw-falso-3", radio=False)})

    assert inst.desligar_o_controle(_uniq(STARLIGHT_BLUE)) is False
    assert hidraw.escritas == []


def test_endereco_que_nao_esta_na_mesa_nao_escreve(hidraw):
    inst = _mesa_no_hidraw(hidraw, **{STARLIGHT_BLUE: _HandleE15(b"/dev/hidraw-falso-3")})

    assert inst.desligar_o_controle(_uniq(WHITE)) is False
    assert hidraw.escritas == []


def test_o_hidraw_que_recusa_devolve_falso(hidraw, monkeypatch):
    def _recusa(*_a: Any, **_k: Any) -> int:
        raise OSError(32, "Broken pipe")

    monkeypatch.setattr(fcntl, "ioctl", _recusa)
    inst = _mesa_no_hidraw(hidraw, **{WHITE: _HandleE15(b"/dev/hidraw-falso-5")})

    assert inst.desligar_o_controle(_uniq(WHITE)) is False


def _connect(
    inst: PyDualSenseController, monkeypatch: pytest.MonkeyPatch, handles: dict[str, _HandleE15]
) -> None:
    chaves = list(handles)

    def _enumerar() -> list[tuple[str, str, bool]]:
        return [(k, f"/dev/hidraw-falso-{i}", False) for i, k in enumerate(chaves)]

    def _abrir(path: str, *, is_edge: bool = False) -> _HandleE15:
        return handles[chaves[int(path.rsplit("-", 1)[1])]]

    monkeypatch.setattr(inst, "_enumerate_device_keys", _enumerar)
    monkeypatch.setattr(inst, "_open_one", _abrir)
    monkeypatch.setattr(inst, "_refresh_sysfs_leds", lambda: None)
    monkeypatch.setattr(inst, "_conhecer_o_firmware", lambda key, handle: None)
    monkeypatch.setattr(inst, "assumir_volume_padrao_na_adocao", lambda key, handle: None)
    monkeypatch.setattr(inst, "_reapply_desired", lambda key, handle: None)
    monkeypatch.setattr(inst, "reassert_resolved_outputs", lambda: None)
    monkeypatch.setattr(inst, "_recompute_primary", lambda: None)
    inst.connect()


def test_o_servico_nao_fica_na_borda_do_ps_de_handle_nenhum(monkeypatch):
    mesa = {
        STARLIGHT_BLUE: _HandleE15(b"/dev/hidraw-falso-3"),
        WHITE: _HandleE15(b"/dev/hidraw-falso-5"),
        "AA:BB:CC:00:00:03": _HandleE15(b"/dev/hidraw-falso-7", radio=False),
        "AA:BB:CC:00:00:04": _HandleE15(b"/dev/hidraw-falso-9", radio=False),
    }
    inst = _backend_e15()
    _connect(inst, monkeypatch, mesa)

    assert set(inst._handles) == set(mesa)
    for handle in mesa.values():
        assert handle.ps_pressed.available
        assert handle.ps_pressed._event_handler == []
        assert handle.dpad_up._event_handler == []
        assert handle.r2_changed._event_handler == []


_o_c_do_hidapi = pytest.fixture(name="_o_c_do_hidapi")(_apoio_laco_de_escrita_02._o_c_do_hidapi.__wrapped__)


TRANSPORTES = [("usb", None), ("bt", bp.ConnectionType.BT)]


RELATORIO = [b"x"]


class _MesaE16:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, con: Any) -> None:
        self.t = 5000.0
        self.h = _handle_do_laco()
        self.h.conType = con
        self.h._pinned_path = b"/dev/hidraw-teste"
        self.registro = _LoggerDeMentira()
        monkeypatch.setattr(bp, "logger", self.registro)
        monkeypatch.setattr(be, "logger", self.registro)
        monkeypatch.setattr(bp.time, "monotonic", lambda: self.t)

    def calar(self, segundos: float, voltas: int, leitor: Any = None) -> None:
        leitor = self.h if leitor is None else leitor
        passo = segundos / voltas
        be._o_buraco_da_volta(leitor, [])
        for _ in range(voltas - 1):
            self.t += passo
            be._o_buraco_da_volta(leitor, [])
        self.t += passo
        be._o_buraco_da_volta(leitor, RELATORIO)

    def passar(self, segundos: float, leitor: Any = None) -> None:
        self.t += segundos
        be._o_buraco_da_volta(self.h if leitor is None else leitor, RELATORIO)

    def linhas(self) -> list[dict[str, Any]]:
        return list(self.registro.eventos("entrada_buraco_minuto"))


@_com_o_c_do_hidapi
@pytest.mark.parametrize(("nome", "con"), TRANSPORTES, ids=[t[0] for t in TRANSPORTES])
def test_o_buraco_acima_do_piso_sai_numa_linha_por_janela(monkeypatch, nome, con):
    mesa = _MesaE16(monkeypatch, con)
    mesa.calar(0.12, 30)
    mesa.calar(0.30, 75)
    mesa.calar(0.08, 1)
    assert mesa.linhas() == []

    mesa.passar(be.BURACO_DA_ENTRADA_JANELA_SEC)

    linhas = mesa.linhas()
    assert len(linhas) == 1
    linha = linhas[0]
    assert linha["transporte"] == nome
    assert linha["vezes"] == 3
    assert linha["pior_ms"] == 300
    assert linha["voltas_vazias_no_pior"] == 75
    assert linha["path"] == b"/dev/hidraw-teste"


@_com_o_c_do_hidapi
def test_o_leitor_que_parou_se_distingue_do_aparelho_que_calou(monkeypatch):
    mesa = _MesaE16(monkeypatch, bp.ConnectionType.BT)
    mesa.calar(0.40, 1)
    mesa.passar(be.BURACO_DA_ENTRADA_JANELA_SEC)
    assert mesa.linhas()[0]["voltas_vazias_no_pior"] == 1

    mesa.calar(0.40, 100)
    mesa.passar(be.BURACO_DA_ENTRADA_JANELA_SEC)
    assert mesa.linhas()[1]["voltas_vazias_no_pior"] == 100


def test_o_minuto_com_buraco_chega_a_quem_propoe_o_adaptador(monkeypatch):
    from hefesto_dualsense4unix.core.minutos_com_buraco import MinutosComBuraco

    mesa = _MesaE16(monkeypatch, ConnectionType.BT)
    minutos = MinutosComBuraco(relogio=lambda: mesa.t)
    monkeypatch.setattr(be, "MINUTOS", minutos)
    monkeypatch.setattr(be, "ATRASOS", type(be.ATRASOS)())
    monkeypatch.setattr(be, "uniq_do_hidraw", lambda *_a, **_k: "aa:bb:cc:00:00:01")
    monkeypatch.setattr(be, "_pulso_do_leitor",
                        lambda _l, com_sinal=False: be.Pulso(recebidos=7, sinal=-31))
    for esperado in (frozenset(), {"aabbcc000001"}):
        mesa.calar(0.30, 75)
        mesa.passar(be.BURACO_DA_ENTRADA_JANELA_SEC)
        assert minutos.repetidos(acima_de_dbm=-48) == esperado


@_com_o_c_do_hidapi
@pytest.mark.parametrize(("nome", "con"), TRANSPORTES, ids=[t[0] for t in TRANSPORTES])
def test_a_janela_sem_buraco_nao_escreve_nada(monkeypatch, nome, con):
    mesa = _MesaE16(monkeypatch, con)
    for _ in range(4):
        for _ in range(50):
            mesa.calar(be.BURACO_DA_ENTRADA_PISO_SEC / 5, 2)
        mesa.passar(be.BURACO_DA_ENTRADA_JANELA_SEC)

    assert mesa.linhas() == []


@_com_o_c_do_hidapi
def test_cada_janela_recomeca_do_zero(monkeypatch):
    mesa = _MesaE16(monkeypatch, bp.ConnectionType.BT)
    mesa.calar(0.30, 60)
    mesa.passar(be.BURACO_DA_ENTRADA_JANELA_SEC)
    mesa.calar(0.07, 14)
    mesa.passar(be.BURACO_DA_ENTRADA_JANELA_SEC)

    assert [(x["vezes"], x["pior_ms"]) for x in mesa.linhas()] == [(1, 300), (1, 70)]


@_com_o_c_do_hidapi
def test_dois_controles_medem_cada_um_o_seu(monkeypatch):
    mesa = _MesaE16(monkeypatch, bp.ConnectionType.BT)
    cabo = _handle_do_laco()
    cabo.conType = None
    cabo._pinned_path = b"/dev/hidraw-do-cabo"

    mesa.calar(0.25, 50)
    mesa.calar(0.004, 1, leitor=cabo)
    mesa.passar(be.BURACO_DA_ENTRADA_JANELA_SEC)
    mesa.passar(0.0, leitor=cabo)

    assert [x["path"] for x in mesa.linhas()] == [b"/dev/hidraw-teste"]


@_com_o_c_do_hidapi
def test_o_laco_de_producao_do_leitor_chama_a_conta(monkeypatch):
    inst = _handle_do_laco()
    inst.conType = None
    inst._pinned_path = b"/dev/hidraw-teste"
    registro = _LoggerDeMentira()
    monkeypatch.setattr(bp, "logger", registro)
    monkeypatch.setattr(be, "logger", registro)
    relogio = {"t": 1000.0}
    contas = {"read": 0, "sleep": 0}
    voltas_ate_o_fim = int(be.BURACO_DA_ENTRADA_JANELA_SEC / 0.5) + 8

    class _DispositivoDeMentira(_DispositivoDoLaco):
        def read(self, _n: int) -> bytes | None:
            contas["read"] += 1
            if contas["read"] > 20 * voltas_ate_o_fim:
                inst.ds_thread = False
            if contas["read"] in (1, 5, 6):
                return _estado_do_cabo()
            self._vazio()
            return None

    def _sono_de_mentira(_secs: float) -> None:
        contas["sleep"] += 1
        relogio["t"] += 0.5
        if contas["sleep"] >= voltas_ate_o_fim:
            inst.ds_thread = False

    inst.device = _DispositivoDeMentira()
    monkeypatch.setattr(inst, "readInput", _read_input_do_upstream)
    monkeypatch.setattr(inst, "prepareReport", lambda: [0] * 64)
    monkeypatch.setattr(inst, "writeReport", lambda _r, **_geracao: None)
    monkeypatch.setattr(bp.time, "monotonic", lambda: relogio["t"])
    monkeypatch.setattr(bp.time, "sleep", _sono_de_mentira)

    inst.sendReport()

    linhas = registro.eventos("entrada_buraco_minuto")
    assert linhas
    assert linhas[0]["transporte"] == "usb"
    assert linhas[0]["pior_ms"] >= 500


@_com_o_c_do_hidapi
@pytest.mark.parametrize(("nome", "con"), TRANSPORTES, ids=[t[0] for t in TRANSPORTES])
def test_a_linha_diz_se_o_controle_calou_ou_se_o_computador_perdeu(monkeypatch, nome, con):
    chegou = iter((1000, 1000, 0xFFFFFFFF, 239))
    monkeypatch.setattr(
        be, "pulso_do_radio",
        lambda _no, com_sinal=False: be.Pulso(None, -33) if com_sinal else be.Pulso(next(chegou)))
    mesa = _MesaE16(monkeypatch, con)
    mesa.calar(0.30, 75)
    mesa.passar(be.BURACO_DA_ENTRADA_JANELA_SEC)
    mesa.calar(0.30, 75)
    mesa.passar(be.BURACO_DA_ENTRADA_JANELA_SEC)
    ditos = [(x["no_adaptador_no_pior"], x["sinal"]) for x in mesa.linhas()]
    esperado = [(0, -33), (240, -33)] if con == bp.ConnectionType.BT else [(None, None)] * 2
    assert ditos == esperado


def _tomada_de_mentira(resposta: bytes) -> type:
    class _Tomada:
        def __init__(self, *_a: Any) -> None: ...
        def __enter__(self) -> Any:
            return self
        def __exit__(self, *_a: Any) -> None: ...
        def fileno(self) -> int:
            return -1
        def bind(self, _a: Any) -> None: ...
        def setsockopt(self, *_a: Any) -> None: ...
        def settimeout(self, _s: float) -> None: ...
        def send(self, _d: bytes) -> None: ...
        def recv(self, _n: int) -> bytes:
            if not resposta:
                raise TimeoutError
            return resposta
    return _Tomada


@_com_o_c_do_hidapi
@pytest.mark.parametrize(("resposta", "sinal"), [
    (bytes.fromhex("040e0701051400") + b"\x02\x00" + b"\xdf", -33),
    (bytes.fromhex("040e0701051402") + b"\x02\x00" + b"\x00", None),
    (b"", None),
])
def test_o_pulso_sai_do_adaptador_em_que_o_controle_esta(tmp_path, monkeypatch, resposta, sinal):
    from hefesto_dualsense4unix.core import pulso_do_radio as pr

    ficha = tmp_path / "hidraw" / "hidraw7" / "device"
    ficha.mkdir(parents=True)
    (ficha / "uevent").write_text(
        "HID_PHYS=aa:bb:cc:00:00:02\nHID_UNIQ=02:fe:00:00:00:09\n", encoding="utf-8")
    for nome in ("hci0", "hci1", "hci1:2"):
        (tmp_path / "bluetooth" / nome).mkdir(parents=True)
    monkeypatch.setattr(pr, "_RAIZ_HIDRAW", str(tmp_path / "hidraw"))
    monkeypatch.setattr(pr, "_RAIZ_BLUETOOTH", str(tmp_path / "bluetooth"))

    def _ioctl(_fd: int, pedido: int, ficha: bytearray) -> int:
        if pedido == pr._HCIGETDEVINFO:
            indice = ficha[0]
            ficha[10:16] = bytes.fromhex("aabbcc00000" + str(indice + 1))[::-1]
            pr.struct.pack_into("<I", ficha, 72, 500 + indice)
        else:
            assert bytes(ficha[:6]) == bytes.fromhex("02fe00000009")[::-1]
        return 0

    monkeypatch.setattr(pr.fcntl, "ioctl", _ioctl)
    monkeypatch.setattr(pr.socket, "socket", _tomada_de_mentira(resposta))
    for constante, valor in (("AF_BLUETOOTH", 31), ("BTPROTO_HCI", 1), ("SOL_HCI", 0)):
        monkeypatch.setattr(pr.socket, constante, valor, raising=False)
    assert pr.pulso_do_radio("/dev/hidraw7", com_sinal=True) == pr.Pulso(501, sinal)
    assert pr.pulso_do_radio("/dev/hidraw7") == pr.Pulso(501, None)
    assert pr.pulso_do_radio("/dev/hidraw8") == pr.SEM_PULSO


_DO_BURACO = (
    "BURACO_DA_ENTRADA_PISO_SEC",
    "BURACO_DA_ENTRADA_JANELA_SEC",
    "_BuracoDaEntrada",
    "_pulso_do_leitor",
    "_recebidos_no_silencio",
    "_anotar_o_atraso",
    "_o_buraco_da_volta",
    "_fechar_a_janela_do_buraco",
)


@_com_o_c_do_hidapi
def test_a_medida_do_buraco_mora_no_modulo_dela():
    fonte_do_backend = Path(bp.__file__).read_text(encoding="utf-8")
    for nome in _DO_BURACO:
        assert hasattr(be, nome)
        assert f"\ndef {nome}(" not in fonte_do_backend
        assert f"\nclass {nome}" not in fonte_do_backend
        assert f"\n{nome}:" not in fonte_do_backend
    assert bp._o_buraco_da_volta is be._o_buraco_da_volta


@_com_o_c_do_hidapi
def test_o_backend_encolheu_e_nao_volta_a_crescer():
    linhas = len(Path(bp.__file__).read_text(encoding="utf-8").splitlines())
    assert linhas <= 6300


UNIQS_E17 = tuple(f"aabbcc00000{n}" for n in range(1, 5))


JOGADORES = {uniq: n for n, uniq in enumerate(UNIQS_E17, 1)}


ENDERECO = ("127.0.0.1", 40000)


class _QuatroControles(FakeController):
    def __init__(self) -> None:
        super().__init__(transport="usb")
        self.por_mac: list[tuple[str, str, Any]] = []

    def uniqs_do_destino(self) -> list[str]:
        return list(UNIQS_E17)

    def set_game_trigger_for(self, uniq: str, side: str, bloco: bytes) -> bool:
        self.por_mac.append((uniq, f"gatilho.{side}", bytes(bloco)))
        return True

    def soltar_o_gatilho_do_jogo_for(self, uniq: str, side: str, bloco: bytes) -> bool:
        self.por_mac.append((uniq, f"solta.{side}", bytes(bloco)))
        return True

    def apply_output_for(self, uniq: str, spec: OutputSpec) -> ResultadoDeSaida:
        self.por_mac.append((uniq, "saida", spec))
        return "escreveu"

    def set_trigger(self, side: Any, effect: Any) -> None:
        self.por_mac.append(("todos", f"set_trigger.{side}", effect))

    def donos_de(self, tipo: str) -> list[str]:
        return [uniq for uniq, que, _ in self.por_mac if que == tipo]


def _mesa_e17(
    jogadores: dict[str, int] | None = None,
) -> tuple[UdpHandler, _QuatroControles, StateStore]:
    fc = _QuatroControles()
    store = StateStore()
    numeros = dict(JOGADORES if jogadores is None else jogadores)
    return UdpHandler(controller=fc, store=store, jogadores=lambda: numeros), fc, store


def _mandar(handler: UdpHandler, *instrucoes: dict[str, Any]) -> None:
    pacote = json.dumps({"instructions": list(instrucoes)}).encode("utf-8")
    handler.handle_datagram(pacote, ENDERECO)


def _gatilho(indice: int) -> dict[str, Any]:
    return {"type": 1, "parameters": [indice, 2, 21, 3, 8]}


def _cor(indice: int) -> dict[str, Any]:
    return {"type": 2, "parameters": [indice, 10, 20, 30]}


def test_o_trigger_update_do_indice_1_muda_so_o_gatilho_do_jogador_2():
    handler, fc, store = _mesa_e17()

    _mandar(handler, _gatilho(1))

    assert fc.donos_de("gatilho.right") == [UNIQS_E17[1]]
    assert fc.donos_de("set_trigger.right") == []
    assert store.counter("udp.applied.TriggerUpdate") == 1


@pytest.mark.parametrize("indice", [0, 3])
def test_o_rgb_update_acende_so_a_barra_do_jogador_pedido(indice):
    handler, fc, store = _mesa_e17()

    _mandar(handler, _cor(indice))

    assert fc.por_mac == [(UNIQS_E17[indice], "saida", OutputSpec(led=(10, 20, 30)))]
    assert [c for c in fc.commands if c.kind == "set_led"] == []
    assert store.counter("udp.applied.RGBUpdate") == 1


def test_o_rgb_update_nao_troca_a_luz_que_a_tela_manda():
    handler, fc, store = _mesa_e17()
    perguntas: list[tuple[Any, Any]] = []

    def a_luz_de_fora_vale(uniq: Any, cor: Any) -> bool:
        perguntas.append((uniq, cor))
        return uniq == UNIQS_E17[1]

    fc.a_luz_de_fora_vale = a_luz_de_fora_vale  # type: ignore[attr-defined]

    _mandar(handler, _cor(0), _cor(1))

    assert perguntas == [(UNIQS_E17[0], (10, 20, 30)), (UNIQS_E17[1], (10, 20, 30))]
    assert fc.por_mac == [(UNIQS_E17[1], "saida", OutputSpec(led=(10, 20, 30)))]
    assert store.counter("udp.recusado.RGBUpdate") == 1
    assert store.counter("udp.applied.RGBUpdate") == 1


def test_o_indice_sem_jogador_nao_muda_ninguem_e_conta():
    handler, fc, store = _mesa_e17()

    _mandar(
        handler,
        _gatilho(7),
        _cor(7),
        {"type": 3, "parameters": [7, 1, 0, 0, 0, 0]},
        {"type": 5, "parameters": [7, 0]},
        {"type": 4, "parameters": [7, 1, 90]},
        {"type": 7, "parameters": [7]},
    )

    assert fc.por_mac == []
    assert fc.commands == []
    assert store.counter("udp.indice_sem_jogador") == 6
    assert store.counter("udp.error.RGBUpdate") == 0
    assert store.counter("udp.applied.RGBUpdate") == 0
    assert store.udp_trigger_thresholds_por_controle == {}


def test_o_controle_sem_mac_ainda_e_o_jogador_1_do_indice_0():
    fc = _QuatroControles()
    fc.connect()
    store = StateStore()
    handler = UdpHandler(controller=fc, store=store, jogadores=dict)

    _mandar(handler, _cor(0), _cor(1))

    assert [c.kind for c in fc.commands if c.kind == "set_led"] == ["set_led"]
    assert fc.por_mac == []
    assert store.counter("udp.applied.RGBUpdate") == 1
    assert store.counter("udp.indice_sem_jogador") == 1


def test_a_mesa_vazia_descarta_o_indice_0():
    handler = UdpHandler(controller=_QuatroControles(), store=StateStore(), jogadores=dict)

    _mandar(handler, _cor(0))

    assert handler.controller.commands == []
    assert handler.store.counter("udp.indice_sem_jogador") == 1


def test_o_dialeto_do_hefesto_sem_indice_segue_o_seletor():
    handler, fc, store = _mesa_e17()

    _mandar(handler, {"type": "TriggerUpdate", "parameters": ["right", "Rigid", 5, 200]})
    _mandar(handler, {"type": "TriggerThreshold", "parameters": ["left", 100]})

    assert fc.donos_de("gatilho.right") == list(UNIQS_E17)
    assert set(store.udp_trigger_thresholds_por_controle) == set(UNIQS_E17)
    assert store.counter("udp.indice_sem_jogador") == 0


def test_o_indice_vale_o_numero_do_jogador_e_nao_a_posicao():
    invertido = {UNIQS_E17[2]: 1, UNIQS_E17[0]: 2, UNIQS_E17[3]: 3, UNIQS_E17[1]: 4}
    handler, fc, _ = _mesa_e17(invertido)

    _mandar(handler, _cor(0), _cor(1))

    assert fc.donos_de("saida") == [UNIQS_E17[2], UNIQS_E17[0]]


def test_o_player_led_e_o_mic_led_vao_so_ao_controle_do_indice():
    handler, fc, _ = _mesa_e17()

    _mandar(
        handler,
        {"type": 3, "parameters": [2, 1, 0, 1, 0, 1]},
        {"type": 5, "parameters": [3, 2]},
    )

    assert fc.por_mac == [
        (UNIQS_E17[2], "saida", OutputSpec(player_leds=(True, False, True, False, True))),
        (UNIQS_E17[3], "saida", OutputSpec(mic_led=False)),
    ]
    assert [c for c in fc.commands if c.kind in ("set_player_leds", "set_mic_led")] == []


def test_o_mic_led_sem_indice_segue_o_seletor():
    handler, fc, _ = _mesa_e17()

    _mandar(handler, {"type": 5, "parameters": [1]})

    assert [c.kind for c in fc.commands if c.kind == "set_mic_led"] == ["set_mic_led"]
    assert fc.por_mac == []


def test_o_limiar_e_o_reset_do_indice_so_mexem_no_jogador_dele():
    handler, fc, store = _mesa_e17()
    _mandar(handler, {"type": 4, "parameters": [1, 1, 90]}, {"type": 4, "parameters": [2, 1, 70]})
    _mandar(handler, _gatilho(1), _gatilho(2))
    assert store.udp_trigger_thresholds_por_controle == {
        UNIQS_E17[1]: (90, 0),
        UNIQS_E17[2]: (70, 0),
    }

    _mandar(handler, {"type": 7, "parameters": [1]})

    assert fc.donos_de("solta.right") == [UNIQS_E17[1]]
    assert store.udp_trigger_threshold_de(UNIQS_E17[1]) == (0, 0)
    assert store.udp_trigger_threshold_de(UNIQS_E17[2]) == (70, 0)


def test_o_reset_sem_indice_solta_todos():
    handler, fc, store = _mesa_e17()
    _mandar(handler, _gatilho(0), _gatilho(3), {"type": 4, "parameters": [0, 1, 90]})

    _mandar(handler, {"type": 7, "parameters": []})

    assert sorted(fc.donos_de("solta.right")) == [UNIQS_E17[0], UNIQS_E17[3]]
    assert store.udp_trigger_thresholds_por_controle == {}


def _handle_e17() -> Any:
    inst = bp._PinnedPyDualSense.__new__(bp._PinnedPyDualSense)
    inst.leftMotor = 0
    inst.rightMotor = 0
    inst.light = DSLight()
    inst.audio = DSAudio()
    inst.triggerL = DSTrigger()
    inst.triggerR = DSTrigger()
    inst.conType = ConnectionType.USB
    inst._suppress_leds = True
    inst._rumble_active = False
    inst._rumble_stop_pending = False
    inst._bt_seq = 0
    inst._raw_trigger_right = None
    inst._raw_trigger_left = None
    inst.connected = True
    return inst


def test_no_backend_do_produto_a_cor_do_indice_3_fica_so_no_quarto_controle():
    reader = EvdevReader(device_path=None)
    reader._device_path = None
    backend = bp.PyDualSenseController(evdev_reader=reader)
    macs = [f"AA:BB:CC:00:00:0{n}" for n in range(1, 5)]
    backend._handles = {mac: _handle_e17() for mac in macs}
    backend._primary_key = macs[0]
    handler = UdpHandler(controller=backend, store=StateStore())

    _mandar(handler, _cor(3))

    com_cor = {u for u, o in backend._desired_by_uniq.items() if o.led is not None}
    assert com_cor == {UNIQS_E17[3]}
    assert backend._desired_by_uniq[UNIQS_E17[3]].led == (10, 20, 30)


@pytest.mark.asyncio
async def test_o_start_udp_entrega_ao_servidor_a_fonte_dos_jogadores():
    coop = SimpleNamespace(numeros_de_jogador=lambda: dict(JOGADORES))
    daemon = SimpleNamespace(
        controller=FakeController(transport="usb"),
        store=StateStore(),
        config=SimpleNamespace(udp_host="127.0.0.1", udp_port=0),
        _coop_manager=coop,
        _udp_server=None,
    )

    await start_udp(daemon)
    try:
        assert daemon._udp_server is not None
        assert daemon._udp_server.jogadores is not None
        assert dict(daemon._udp_server.jogadores()) == JOGADORES
    finally:
        await daemon._udp_server.stop()


EIXOS_DO_DUALSENSE = {ecodes.ABS_X: (0, 255), ecodes.ABS_Y: (0, 255), ecodes.ABS_RX: (0, 255),
                      ecodes.ABS_RY: (0, 255), ecodes.ABS_Z: (0, 255), ecodes.ABS_RZ: (0, 255),
                      ecodes.ABS_HAT0X: (-1, 1), ecodes.ABS_HAT0Y: (-1, 1)}


EIXOS_DO_PRO = {ecodes.ABS_X: (-32767, 32767), ecodes.ABS_Y: (-32767, 32767),
                ecodes.ABS_RX: (-32767, 32767), ecodes.ABS_RY: (-32767, 32767),
                ecodes.ABS_HAT0X: (-1, 1), ecodes.ABS_HAT0Y: (-1, 1)}


FAMILIAS = {"dualsense": EIXOS_DO_DUALSENSE, "edge": EIXOS_DO_DUALSENSE, "pro": EIXOS_DO_PRO,
            "8bitdo": EIXOS_DO_PRO}


MESAS_E18 = {
    "tres_cabos_e_um_radio": ("dualsense", "edge", "pro", "8bitdo"),
    "um_cabo_e_tres_radios": ("8bitdo", "pro", "dualsense", "edge"),
    "dois_e_dois": ("pro", "dualsense", "8bitdo", "edge"),
    "so_o_p3": (None, None, "pro", None),
}


def _evento(tipo: int, codigo: int, valor: int = 0) -> Any:
    return SimpleNamespace(type=tipo, code=codigo, value=valor, sec=0, usec=0)


def _tecla(codigo: int, valor: int) -> Any:
    return _evento(ecodes.EV_KEY, codigo, valor)


def _eixo(codigo: int, valor: int) -> Any:
    return _evento(ecodes.EV_ABS, codigo, valor)


FIM_DO_QUADRO = _evento(ecodes.EV_SYN, ecodes.SYN_REPORT)


BURACO = _evento(ecodes.EV_SYN, ecodes.SYN_DROPPED)


class _NoE18:
    def __init__(self, eixos: dict[int, tuple[int, int]], lotes: Iterable[list[Any]],
                 leitor: Any, *, teclas_falham: bool = False) -> None:
        self.eixos = eixos
        self.lotes = list(lotes)
        self.leitor = leitor
        self.teclas: set[int] = set()
        self.valores: dict[int, int] = {}
        self.teclas_falham = teclas_falham
        self.pedidos = 0
        self.fd = 0

    def capabilities(self) -> dict[int, Any]:
        return {ecodes.EV_ABS: [
            (code, SimpleNamespace(min=faixa[0], max=faixa[1], flat=0, fuzz=0, resolution=0))
            for code, faixa in self.eixos.items()]}

    def active_keys(self) -> list[int]:
        self.pedidos += 1
        if self.teclas_falham:
            raise OSError(19, "No such device")
        return sorted(self.teclas)

    def absinfo(self, codigo: int) -> Any:
        if codigo not in self.eixos:
            raise OSError(22, "Invalid argument")
        return SimpleNamespace(value=self.valores.get(codigo, 0))

    def read(self) -> Any:
        lote = self.lotes.pop(0)
        try:
            yield from lote
        finally:
            if not self.lotes:
                self.leitor._stop_flag.set()


def _conduzir(leitor: Any, no: _NoE18) -> None:
    leitor._wait_ready = lambda dev: [dev]
    leitor._stop_flag.clear()
    assert leitor._read_until_signaled(no, ecodes) == "stop"


def _aberto(eixos: dict[int, tuple[int, int]]) -> tuple[EvdevReader, _NoE18]:
    leitor = EvdevReader(device_path=Path("/nao/existe"), target_uniq="aabbcc000011")
    no = _NoE18(eixos, [], leitor)
    no.valores = {code: (lo + hi) // 2 for code, (lo, hi) in eixos.items()}
    no.valores.update({ecodes.ABS_Z: 0, ecodes.ABS_RZ: 0})
    leitor._on_device_opened(no)
    no.pedidos = 0
    return leitor, no


def _apertar_e18(leitor: EvdevReader, no: _NoE18, codigo: int) -> None:
    no.lotes = [[_tecla(codigo, 1), FIM_DO_QUADRO]]
    no.teclas.add(codigo)
    _conduzir(leitor, no)


def test_o_soltar_perdido_sai_solto_pelo_kernel():
    leitor, no = _aberto(EIXOS_DO_DUALSENSE)
    _apertar_e18(leitor, no, ecodes.BTN_SOUTH)
    assert "cross" in leitor.snapshot().buttons_pressed

    no.teclas.clear()
    no.lotes = [[BURACO, FIM_DO_QUADRO]]
    _conduzir(leitor, no)

    assert "cross" not in leitor.snapshot().buttons_pressed


def test_o_lote_lido_antes_da_releitura_nao_prende_o_botao():
    leitor, no = _aberto(EIXOS_DO_DUALSENSE)

    no.lotes = [[BURACO, FIM_DO_QUADRO, _tecla(ecodes.BTN_SOUTH, 1), FIM_DO_QUADRO]]
    _conduzir(leitor, no)

    assert "cross" not in leitor.snapshot().buttons_pressed


def test_o_lote_de_depois_da_releitura_continua_valendo():
    leitor, no = _aberto(EIXOS_DO_DUALSENSE)

    no.lotes = [[BURACO, FIM_DO_QUADRO], [_tecla(ecodes.BTN_SOUTH, 1), FIM_DO_QUADRO]]
    _conduzir(leitor, no)

    assert "cross" in leitor.snapshot().buttons_pressed


def test_sem_a_releitura_o_resto_do_lote_e_o_que_ha():
    leitor, no = _aberto(EIXOS_DO_DUALSENSE)
    no.teclas_falham = True

    no.lotes = [[BURACO, FIM_DO_QUADRO, _tecla(ecodes.BTN_SOUTH, 1), FIM_DO_QUADRO]]
    _conduzir(leitor, no)

    assert "cross" in leitor.snapshot().buttons_pressed


class _DiarioE18:
    def __init__(self) -> None:
        self.linhas: list[tuple[str, dict[str, Any]]] = []

    def info(self, evento: str, **campos: Any) -> None:
        self.linhas.append((evento, campos))


def test_a_linha_da_ressincronia_diz_qual_no_transbordou(monkeypatch):
    leitor, no = _aberto(EIXOS_DO_DUALSENSE)
    pad, no_do_touchpad = _touchpad()
    diario = _DiarioE18()
    monkeypatch.setattr(evdev_reader, "logger", diario)

    no.lotes = [[BURACO, FIM_DO_QUADRO]]
    _conduzir(leitor, no)
    no_do_touchpad.lotes = [[BURACO, FIM_DO_QUADRO]]
    _conduzir(pad, no_do_touchpad)

    assert diario.linhas == [
        ("evdev_ressincronizado", {"path": "/nao/existe", "botoes": 0, "mudou": False}),
        ("touchpad_ressincronizado", {"path": "/nao/existe", "dedo": True})]


def test_o_direcional_perdido_tambem_sai():
    leitor, no = _aberto(EIXOS_DO_DUALSENSE)
    no.valores[ecodes.ABS_HAT0Y] = -1
    no.lotes = [[_eixo(ecodes.ABS_HAT0Y, -1), FIM_DO_QUADRO]]
    _conduzir(leitor, no)
    assert "dpad_up" in leitor.snapshot().buttons_pressed

    no.valores[ecodes.ABS_HAT0Y] = 0
    no.lotes = [[BURACO, FIM_DO_QUADRO]]
    _conduzir(leitor, no)

    assert "dpad_up" not in leitor.snapshot().buttons_pressed


def test_o_gatilho_digital_perdido_volta_a_zero():
    leitor, no = _aberto(EIXOS_DO_PRO)
    _apertar_e18(leitor, no, ecodes.BTN_TL2)
    assert leitor.snapshot().l2_raw == 255, "gatilho.analogico: o ZL do Pro vira curso inteiro"

    no.teclas.clear()
    no.lotes = [[BURACO, FIM_DO_QUADRO]]
    _conduzir(leitor, no)

    assert leitor.snapshot().l2_raw == 0
    assert "l2_btn" not in leitor.snapshot().buttons_pressed


def test_o_gatilho_digital_apertado_no_buraco_vai_ao_talo():
    leitor, no = _aberto(EIXOS_DO_PRO)

    no.teclas.add(ecodes.BTN_TR2)
    no.lotes = [[BURACO, FIM_DO_QUADRO]]
    _conduzir(leitor, no)

    assert leitor.snapshot().r2_raw == 255 and leitor.snapshot().l2_raw == 0


def test_o_gatilho_analogico_vem_do_eixo_e_nao_do_botao():
    leitor, no = _aberto(EIXOS_DO_DUALSENSE)

    no.teclas.add(ecodes.BTN_TL2)
    no.valores[ecodes.ABS_Z] = 140
    no.lotes = [[BURACO, FIM_DO_QUADRO]]
    _conduzir(leitor, no)

    assert leitor.snapshot().l2_raw == 140


def test_os_eixos_voltam_mesmo_no_talo_do_minimo():
    leitor, no = _aberto(EIXOS_DO_DUALSENSE)

    no.valores.update({ecodes.ABS_X: 0, ecodes.ABS_RY: 200, ecodes.ABS_RZ: 90})
    no.lotes = [[BURACO, FIM_DO_QUADRO]]
    _conduzir(leitor, no)

    retrato = leitor.snapshot()
    assert (retrato.lx, retrato.ry, retrato.r2_raw) == (0, 200, 90)


def test_o_resto_do_quadro_perdido_nao_entra():
    leitor, no = _aberto(EIXOS_DO_DUALSENSE)

    no.lotes = [[BURACO, _tecla(ecodes.BTN_EAST, 1), _eixo(ecodes.ABS_X, 7), FIM_DO_QUADRO]]
    _conduzir(leitor, no)

    retrato = leitor.snapshot()
    assert "circle" not in retrato.buttons_pressed and retrato.lx != 7
    assert retrato.apertos == {}


A_CAPTURA_E_O_BOTAO_DO_MICROFONE = "D-2112-A-CAPTURA-DO-CONTROLE-DE-FORA-E-O-BOTAO-DO-MICROFONE"


TECLAS_DO_HID_NINTENDO = {
    "A": (ecodes.BTN_EAST, "circle"), "B": (ecodes.BTN_SOUTH, "cross"),
    "X": (ecodes.BTN_NORTH, "triangle"), "Y": (ecodes.BTN_WEST, "square"),
    "L": (ecodes.BTN_TL, "l1"), "R": (ecodes.BTN_TR, "r1"),
    "ZL": (ecodes.BTN_TL2, "l2_btn"), "ZR": (ecodes.BTN_TR2, "r2_btn"),
    "Menos": (ecodes.BTN_SELECT, "create"), "Mais": (ecodes.BTN_START, "options"),
    "Home": (ecodes.BTN_MODE, "ps"), "Captura": (ecodes.BTN_Z, "mic_btn"),
    "L3": (ecodes.BTN_THUMBL, "l3"), "R3": (ecodes.BTN_THUMBR, "r3"),
}


DIRECIONAL_DO_HID_NINTENDO = {
    "cima": (ecodes.ABS_HAT0Y, -1, "dpad_up"), "baixo": (ecodes.ABS_HAT0Y, 1, "dpad_down"),
    "esquerda": (ecodes.ABS_HAT0X, -1, "dpad_left"), "direita": (ecodes.ABS_HAT0X, 1, "dpad_right"),
}


UNIQ_DE_FORA = {"cabo": "aabbcc000021", "radio": "aabbcc000022"}


def _de_fora_aberto(familia: str, transporte: str) -> tuple[EvdevReader, _NoE18]:
    leitor = EvdevReader(device_path=Path("/nao/existe"), target_uniq=UNIQ_DE_FORA[transporte])
    no = _NoE18(FAMILIAS[familia], [], leitor)
    no.valores = {code: (lo + hi) // 2 for code, (lo, hi) in FAMILIAS[familia].items()}
    leitor._on_device_opened(no)
    return leitor, no


def _soltar_e18(leitor: EvdevReader, no: _NoE18, codigo: int) -> None:
    no.teclas.discard(codigo)
    no.lotes = [[_tecla(codigo, 0), FIM_DO_QUADRO]]
    _conduzir(leitor, no)


@pytest.mark.parametrize("transporte", ["cabo", "radio"])
@pytest.mark.parametrize("familia", ["pro", "8bitdo"])
def test_cada_botao_do_controle_de_fora_chega_com_o_nome_do_produto_e_sai_na_soltura(
        familia, transporte):
    leitor, no = _de_fora_aberto(familia, transporte)
    for rotulo, (codigo, nome) in TECLAS_DO_HID_NINTENDO.items():
        _apertar_e18(leitor, no, codigo)
        assert leitor.snapshot().buttons_pressed == {nome}, (
            f"entrada.botoes: o {rotulo} do {familia} no {transporte} não chegou como {nome} "
            f"({A_CAPTURA_E_O_BOTAO_DO_MICROFONE})")
        _soltar_e18(leitor, no, codigo)
        assert leitor.snapshot().buttons_pressed == frozenset(), f"o {rotulo} ficou preso"
    for rotulo, (eixo, valor, nome) in DIRECIONAL_DO_HID_NINTENDO.items():
        no.valores[eixo] = valor
        no.lotes = [[_eixo(eixo, valor), FIM_DO_QUADRO]]
        _conduzir(leitor, no)
        assert leitor.snapshot().buttons_pressed == {nome}, f"o direcional para {rotulo} não chegou"
        no.valores[eixo] = 0
        no.lotes = [[_eixo(eixo, 0), FIM_DO_QUADRO]]
        _conduzir(leitor, no)
        assert leitor.snapshot().buttons_pressed == frozenset(), f"o direcional para {rotulo} ficou preso"


class _NoQueGravaAsTeclas:
    def __init__(self) -> None:
        self.teclas: list[tuple[int, int]] = []

    def write(self, tipo: int, codigo: int, valor: int) -> None:
        if tipo == ecodes.EV_KEY:
            self.teclas.append((codigo, valor))

    def syn(self) -> None:
        pass


@pytest.mark.parametrize("transporte", ["cabo", "radio"])
def test_a_captura_do_controle_de_fora_chega_ao_pad_como_o_botao_do_microfone(
        fake_uhid_v40, transporte):
    leitor, no = _de_fora_aberto("pro", transporte)
    _apertar_e18(leitor, no, ecodes.BTN_Z)
    apertados = leitor.snapshot().buttons_pressed
    assert apertados == {"mic_btn"}, f"entrada.botoes: {A_CAPTURA_E_O_BOTAO_DO_MICROFONE}"

    uhid = _pad_ligado(fake_uhid_v40)
    try:
        uhid.forward_buttons(apertados)
        assert _ultimo_payload(fake_uhid_v40)[9] == 0x04
        uhid.forward_buttons(frozenset())
        assert _ultimo_payload(fake_uhid_v40)[9] == 0
    finally:
        uhid.stop()

    teclas: dict[str, list[tuple[int, int]]] = {}
    for roupa in ("nintendo", "xbox", "dualsense"):
        pad, _ = _pad(roupa)
        gravador = _NoQueGravaAsTeclas()
        pad._device = gravador
        pad.forward_buttons(apertados)
        pad.forward_buttons(frozenset())
        teclas[roupa] = gravador.teclas
    assert teclas == {"nintendo": [(ecodes.BTN_Z, 1), (ecodes.BTN_Z, 0)], "xbox": [], "dualsense": []}


async def test_a_captura_do_controle_de_fora_nao_mexe_no_microfone():
    leitor, no = _de_fora_aberto("pro", "radio")
    controle = PyDualSenseController(evdev_reader=leitor)
    bus = EventBus()
    espiao = bus.subscribe(EventTopic.MIC_DA_MESA)
    daemon = SimpleNamespace(bus=bus)
    visto: dict[str, int] = {}
    ultimo: dict[str, float] = {}
    await mic_da_mesa._uma_leitura(daemon, controle, 100.0, 0.0, visto, ultimo, 0)  # type: ignore[arg-type]
    _apertar_e18(leitor, no, ecodes.BTN_Z)
    assert "mic_btn" in leitor.snapshot().buttons_pressed
    await mic_da_mesa._uma_leitura(daemon, controle, 200.0, 0.0, visto, ultimo, 0)  # type: ignore[arg-type]
    _soltar_e18(leitor, no, ecodes.BTN_Z)
    await mic_da_mesa._uma_leitura(daemon, controle, 300.0, 0.0, visto, ultimo, 0)  # type: ignore[arg-type]
    assert espiao.empty()
    assert visto == {}


ABERTO_EM = 1000.0


PRAZO = evdev_reader.PRAZO_DO_PRIMEIRO_RELATORIO_S


A_VOLTA_COM_O_BOTAO = "O-BOTAO-SEGURADO-NA-VOLTA-DO-CONTROLE-CHEGA-AO-JOGO-01"


class _NoDaVolta(_NoE18):
    name = "controle de mentira"
    path = "/nao/existe"
    entre_a_foto_e_o_laco: tuple[Any, ...] = ()

    def capabilities(self) -> dict[int, Any]:
        return {ecodes.EV_ABS: [
            (code, SimpleNamespace(value=self.valores[code], min=lo, max=hi, flat=0, fuzz=0,
                                   resolution=0))
            for code, (lo, hi) in self.eixos.items()]}

    def active_keys(self) -> list[int]:
        foto = super().active_keys()
        self.lotes[:0] = [[*self.entre_a_foto_e_o_laco, FIM_DO_QUADRO]]
        self.entre_a_foto_e_o_laco = ()
        return foto

    def close(self) -> None:
        pass


def _de_volta(monkeypatch: Any, *teclas: int, eixos: dict[int, tuple[int, int]] | None = None,
              no_intervalo: tuple[Any, ...] = (), leitor: EvdevReader | None = None,
              vendor: int = 0, **valores: int) -> tuple[EvdevReader, _NoDaVolta]:
    eixos = EIXOS_DO_DUALSENSE if eixos is None else eixos
    if leitor is None:
        leitor = EvdevReader(device_path=Path("/nao/existe"), target_uniq="aabbcc000011")
    leitor._stop_flag.clear()
    leitor._relogio = lambda: ABERTO_EM
    no = _NoDaVolta(eixos, [], leitor)
    no.info = SimpleNamespace(vendor=vendor)
    no.valores = {code: (lo + hi) // 2 for code, (lo, hi) in eixos.items()}
    no.valores.update({c: 0 for c in (ecodes.ABS_Z, ecodes.ABS_RZ) if c in eixos})
    no.valores.update({getattr(ecodes, nome): valor for nome, valor in valores.items()})
    no.teclas.update(teclas)
    no.entre_a_foto_e_o_laco = no_intervalo
    leitor._wait_ready = lambda dev: [dev]
    monkeypatch.setattr(evdev_reader, "abrir_input_device", lambda caminho: no)
    leitor._run()
    return leitor, no


def _gestos_de(leitor: EvdevReader) -> tuple[Any, list[str]]:
    from hefesto_dualsense4unix.integrations.hotkey_daemon import HotkeyManager

    feitos: list[str] = []
    gerente = HotkeyManager(on_ps_solo=lambda: feitos.append("steam"),
                            on_next=lambda: feitos.append("perfil"))
    relogio = iter(range(1000))

    def observar() -> list[str]:
        for _ in range(2):
            gerente.observe(leitor.snapshot().buttons_pressed, now=next(relogio) * 0.3)
        return feitos

    return observar, feitos


@pytest.mark.parametrize("familia", sorted(FAMILIAS))
def test_o_botao_segurado_na_volta_chega_e_nao_conta_aperto(monkeypatch, familia):
    leitor, no = _de_volta(monkeypatch, ecodes.BTN_NORTH, ecodes.BTN_TL2,
                           eixos=FAMILIAS[familia], ABS_HAT0Y=-1, ABS_HAT0X=1)
    retrato = leitor.snapshot()
    assert retrato.buttons_pressed == {"triangle", "l2_btn", "dpad_up", "dpad_right"}, (
        f"entrada.botoes: {A_VOLTA_COM_O_BOTAO}")
    assert retrato.l2_raw == (255 if ecodes.ABS_Z not in FAMILIAS[familia] else 0)
    assert (retrato.apertos, retrato.bordas) == ({}, ())
    assert leitor.da_abertura() == retrato.buttons_pressed

    _soltar_e18(leitor, no, ecodes.BTN_NORTH)
    no.lotes = [[_eixo(ecodes.ABS_HAT0Y, 0), FIM_DO_QUADRO]]
    _conduzir(leitor, no)
    assert leitor.snapshot().buttons_pressed == {"l2_btn", "dpad_right"}
    assert leitor.snapshot().bordas == (), "a soltura de um aperto que ninguém contou"

    _apertar_e18(leitor, no, ecodes.BTN_NORTH)
    assert leitor.snapshot().apertos == {"triangle": 1}
    assert "triangle" not in leitor.da_abertura()


def test_o_analogico_no_minimo_da_abertura_segue_no_meio(monkeypatch):
    leitor, _no = _de_volta(monkeypatch, ecodes.BTN_NORTH, ABS_X=0, ABS_RY=0)
    retrato = leitor.snapshot()
    assert (retrato.lx, retrato.ry) == (128, 128)
    assert retrato.buttons_pressed == {"triangle"}


def _depois_de_abrir(segundos: float, *eventos: Any) -> tuple[Any, ...]:
    for evento in eventos:
        evento.sec, evento.usec = divmod(round((ABERTO_EM + segundos) * 1e6), 10**6)
    return eventos


SEM_RELATORIO = {
    "dualsense": (0x054C, EIXOS_DO_DUALSENSE),
    "edge": (0x054C, EIXOS_DO_DUALSENSE),
    "pro": (0x057E, EIXOS_DO_PRO),
    "8bitdo": (0x2DC8, EIXOS_DO_PRO),
    "de_fora_na_faixa_do_dualsense": (0x2DC8, EIXOS_DO_DUALSENSE),
    "de_16_bits": (0x045E, dict.fromkeys(EIXOS_DO_PRO, (0, 65535))),
    "de_uma_alavanca": (0x057E, {c: EIXOS_DO_PRO[c] for c in (ecodes.ABS_X, ecodes.ABS_Y)}),
    "so_direcional": (0x057E, dict.fromkeys((ecodes.ABS_HAT0X, ecodes.ABS_HAT0Y), (-1, 1))),
    "so_botoes": (0x2DC8, {}),
}


@pytest.mark.parametrize("quando,no_prazo", [
    (0.0, True), (PRAZO - 1e-6, True), (PRAZO, False), (PRAZO + 5, False)])
@pytest.mark.parametrize("familia", sorted(SEM_RELATORIO))
def test_o_quadro_que_chega_antes_do_primeiro_relatorio_e_estado_e_nao_aperto(
        monkeypatch, familia, quando, no_prazo):
    vendor, eixos = SEM_RELATORIO[familia]
    estado, zerados = no_prazo or vendor == 0x054C, {ecodes.ABS[c]: 0 for c in eixos}
    leitor = None
    for volta in range(1, 4):
        leitor, no = _de_volta(monkeypatch, eixos=eixos, leitor=leitor, vendor=vendor, **zerados, no_intervalo=(
            *_depois_de_abrir(quando, _tecla(ecodes.BTN_MODE, 1), _tecla(ecodes.BTN_NORTH, 1)),))
        antes = {} if volta == 1 else dict.fromkeys(("ps", "triangle"), (volta - 1) * (2 - estado))
        retrato = leitor.snapshot()
        assert retrato.buttons_pressed == ({"triangle"} if estado else {"ps", "triangle"})
        assert retrato.apertos == (antes if estado else {
            nome: antes.get(nome, 0) + 1 for nome in ("ps", "triangle")})
        _soltar_e18(leitor, no, ecodes.BTN_NORTH)
        observar, feitos = _gestos_de(leitor)
        observar()
        _soltar_e18(leitor, no, ecodes.BTN_MODE)
        assert observar() == ([] if estado else ["steam"])

        for botao in (ecodes.BTN_MODE, ecodes.BTN_NORTH):
            _apertar_e18(leitor, no, botao)
            observar()
            _soltar_e18(leitor, no, botao)
            observar()
        assert feitos == ["steam"] * (2 - estado)
        assert leitor.snapshot().apertos == dict.fromkeys(("ps", "triangle"), volta * (2 - estado))
        leitor._reset_on_disconnect()


def test_o_controle_de_fora_que_ja_mandou_relatorio_conta_o_aperto_logo_ao_abrir(monkeypatch):
    aperto = _depois_de_abrir(0.0, _tecla(ecodes.BTN_MODE, 1))
    for teclas, valores in (((ecodes.BTN_NORTH,), {}), ((), {"ABS_RY": 1}),
                            ((), {"ABS_HAT0Y": -1})):
        leitor, _no = _de_volta(
            monkeypatch, *teclas, eixos=EIXOS_DO_PRO, no_intervalo=aperto, **valores)
        assert "ps" in leitor.snapshot().buttons_pressed
        assert leitor.snapshot().apertos == {"ps": 1}


def test_o_que_chega_entre_a_foto_e_o_laco_nao_se_perde_nem_conta_duas_vezes(monkeypatch):
    leitor, _no = _de_volta(
        monkeypatch, ecodes.BTN_NORTH, ecodes.BTN_WEST, ABS_HAT0X=1,
        no_intervalo=(_tecla(ecodes.BTN_NORTH, 1), _eixo(ecodes.ABS_HAT0X, 1),
                      _tecla(ecodes.BTN_WEST, 0), _tecla(ecodes.BTN_EAST, 1)))
    retrato = leitor.snapshot()
    assert retrato.buttons_pressed == {"triangle", "dpad_right", "circle"}
    assert retrato.apertos == {"circle": 1}
    assert [(nome, apertou) for _, nome, apertou, _ in retrato.bordas] == [("circle", True)]


def test_o_leitor_religado_nao_guarda_o_botao_que_ja_saiu(monkeypatch):
    leitor, no = _de_volta(monkeypatch, ecodes.BTN_NORTH)
    no.teclas = {ecodes.BTN_EAST}
    leitor._stop_flag.clear()
    leitor._run()
    assert leitor.snapshot().buttons_pressed == {"circle"}


@pytest.mark.parametrize("lugar", ["posto", "jogador", "passivo"])
def test_o_ato_do_botao_segurado_na_volta_espera_um_aperto_de_agora(monkeypatch, lugar):
    from hefesto_dualsense4unix.integrations.uinput_keyboard import UinputKeyboardDevice

    leitor, no = _de_volta(monkeypatch, ecodes.BTN_THUMBL, ecodes.BTN_NORTH)
    hub = SensorHub()
    daemon = SimpleNamespace(controller=SimpleNamespace(), _garantir_sensor_hub=lambda: hub)
    if lugar == "posto":
        daemon.controller._evdev = leitor
    elif lugar == "jogador":
        daemon._coop_manager = SimpleNamespace(_players={"p": SimpleNamespace(reader=leitor)})
    else:
        hub._gamepad["aabbcc000011"] = leitor
    atos: list[str] = []
    gravador = _NoQueGravaAsTeclas()
    teclado = UinputKeyboardDevice(
        bindings={"l3": ("__OPEN_OSK__",), "triangle": ("KEY_E",)},
        virtual_token_callback=lambda ato, fase: atos.append(ato) if fase == "press" else None)
    teclado.da_abertura = lambda: poll.botoes_da_abertura(daemon)
    teclado._uinput_mod = SimpleNamespace(KEY_E=(ecodes.EV_KEY, ecodes.KEY_E))
    teclado._device = SimpleNamespace(
        emit=lambda ev, valor, syn=True: gravador.write(*ev, valor), syn=lambda: None)

    teclado.dispatch(leitor.snapshot().buttons_pressed)
    assert atos == [] and gravador.teclas == [(ecodes.KEY_E, 1)]
    _soltar_e18(leitor, no, ecodes.BTN_THUMBL)
    teclado.dispatch(leitor.snapshot().buttons_pressed)
    _apertar_e18(leitor, no, ecodes.BTN_THUMBL)
    teclado.dispatch(leitor.snapshot().buttons_pressed)
    assert atos == ["__OPEN_OSK__"]


def _na_mesa_da_volta(monkeypatch: Any, lugar: str, *teclas: int, **valores: int) -> Any:
    leitor, no = _de_volta(monkeypatch, *teclas, **valores)
    uniq = P1_E24 if lugar == "posto" else P2_E24
    hub = SensorHub()
    store: Any = SimpleNamespace(udp_trigger_thresholds=(0, 0))
    daemon = SimpleNamespace(
        store=store, _garantir_sensor_hub=lambda: hub, _coop_manager=None,
        controller=SimpleNamespace(primary_uniq=P1_E24, _evdev=None))
    if lugar == "posto":
        daemon.controller._evdev = leitor
    elif lugar == "jogador":
        daemon._coop_manager = SimpleNamespace(_players={uniq: SimpleNamespace(reader=leitor)})
    else:
        hub._gamepad[uniq] = leitor
    return SimpleNamespace(leitor=leitor, no=no, uniq=uniq, store=store, daemon=daemon)


def _os_dois_lados(mesa: Any, ler: Any, tecla: int = ecodes.BTN_NORTH) -> tuple[Any, Any, Any]:
    segurado = ler()
    _soltar_e18(mesa.leitor, mesa.no, tecla)
    solto = ler()
    _apertar_e18(mesa.leitor, mesa.no, tecla)
    return segurado, solto, ler()


def _pelos_dois_lacos(monkeypatch: Any, mesa: Any) -> Any:
    tabela = mouse.TabelaNoJogo({}, {}, ligada=True)
    tabela.espaco = "outro"
    maos: list[Any] = []
    agora = [0.0]
    monkeypatch.setattr(mouse, "ler_as_maos", lambda *_a: maos)
    monkeypatch.setattr(mouse, "_agora", lambda: agora[0])

    def ler() -> set[str]:
        agora[0] += 0.05
        maos[:] = [mouse.Mao(mesa.uniq, mesa.leitor.snapshot().buttons_pressed, 0, 0, (128,) * 4)]
        pela_tabela = set(tabela._juntar(mesa.daemon, None, frozenset())[0])
        assert set(mouse.com_o_modo(mesa.daemon, maos)[0].botoes) == pela_tabela
        return pela_tabela

    return ler


LUGARES = pytest.mark.parametrize("lugar", ["posto", "jogador", "passivo"])


A_REGRA_DO_PS = "D-2412-O-PS-DA-CHEGADA-ESPERA-SOLTAR"


O_QUE_O_PS_FAZ: tuple[tuple[str, dict[str, str], list[str]], ...] = (
    ("none", {"faz": "abrir_a_steam"}, ["steam", "extensao"]),
    ("steam", {"faz": "nada", "tecla": "KEY_E"}, ["extensao"]),
    ("steam", {"faz": "script", "script": "/nao/existe/ps"}, ["/nao/existe/ps", "extensao"]),
    ("steam", {"faz": "nada", "tecla": "KEY_E"}, ["/nao/existe/combinacao", "extensao"]),
)


class _NoDaChegada(_NoDaVolta):
    def __init__(self, leitor: Any, roteiro: Iterator[list[Any]]) -> None:
        super().__init__(EIXOS_DO_DUALSENSE, [], leitor)
        self.valores = {code: (lo + hi) // 2 for code, (lo, hi) in self.eixos.items()}
        self.valores.update({ecodes.ABS_Z: 0, ecodes.ABS_RZ: 0})
        self.roteiro = roteiro

    def read(self) -> list[Any]:
        for lote in self.roteiro:
            return lote
        raise OSError(errno.ENODEV, "No such device")


class _FioNaHora:
    def __init__(self, *_a: Any, **_k: Any) -> None:
        pass

    def disparar(self, ato: Callable[[], None]) -> bool:
        ato()
        return True


class _PortaQueAnota(Porta):
    def __init__(self) -> None:
        self.vistos: list[str] = []

    def le_os_botoes(self) -> bool:
        return True

    def juntar_os_apertados(self, apertados: Any) -> None:
        self.vistos += [b for botoes in apertados.values() for b in botoes]

    def botoes_do_tique(self, *_a: Any) -> None:
        pass


class _MesaDaChegada:
    def __init__(self, monkeypatch: Any, cru: Any, radio: bool, lugar: str, modo: str,
                 uhid: Any) -> None:
        from hefesto_dualsense4unix.daemon.subsystems import hotkey
        from hefesto_dualsense4unix.integrations import steam_launcher
        from hefesto_dualsense4unix.integrations.uinput_keyboard import UinputKeyboardDevice

        self.feitos: list[str] = []
        self.cru, self.radio, self.modo = cru, radio, modo
        self.teclas: set[int] = set()
        self.tiques, self.saiu_a_parte = 0, False
        self.contadas: set[int] = set()
        self.leitor = EvdevReader(device_path=Path("/nao/existe"), target_uniq=UNIQS_E17[0])
        self.leitor._wait_ready = lambda dev: [dev]
        do_posto = lugar == "posto"
        controle = bp.PyDualSenseController(evdev_reader=self.leitor)
        if not do_posto:
            controle._evdev = EvdevReader(device_path=None)
            controle._evdev._device_path = None
        outro = _handle_e17()
        outro.state = DSState()
        do_p1, do_p2 = (cru, outro) if do_posto else (outro, cru)
        controle._handles = {"AA:BB:CC:00:00:01": do_p1, "AA:BB:CC:00:00:02": do_p2}
        controle._primary_key = "AA:BB:CC:00:00:01"
        hub = SensorHub(auto_manutencao=False)
        self.porta, self.hub, self.pacotes = _PortaQueAnota(), hub, []
        self.dsu = servidor_dsu.ServidorDsu(porta=0)
        self.dsu._clientes[("127.0.0.1", 1)] = servidor_dsu._Cliente(("127.0.0.1", 1))
        self.dsu._mandar = lambda _s, _c, pacote: self.pacotes.append(pacote)
        self.slot = {0: servidor_dsu.SlotDsu(
            uniq=UNIQS_E17[0 if do_posto else 1], mac="02:fe:00:00:00:01", transport="usb")}
        atalhos = {("ps", ab.APERTO_LONGO): "extensao"}
        self.daemon: Any = SimpleNamespace(
            store=SimpleNamespace(udp_trigger_thresholds=(0, 0)), controller=controle,
            config=SimpleNamespace(coop_enabled=True, gamepad_flavor="dualsense",
                                   ps_button_action="steam"),
            identity_registry=None, _gamepad_device=None, _coop_manager=None, _maquina=None,
            _garantir_sensor_hub=lambda: hub,
            set_emulation_suppressed=lambda *_a, **_k: self.feitos.append("saida"),
            _mods_supervisor=SimpleNamespace(atalhos_de_agora=lambda: atalhos, porta=self.porta))
        for alvo, nome, valor in (
                (gp, "_reconciliar_launch", lambda _d: None),
                (gp, "_avisar_troca_de_modo", lambda _d: None),
                (hotkey.fora_do_servico, "FioDeTrabalho", _FioNaHora),
                (hotkey, "_jogo_aberto_agora", lambda: None),
                (hotkey, "fazer_o_atalho_da_extensao",
                 lambda _d, _q, mod, **_k: self.feitos.append(mod)),
                (hotkey, "_rodar_o_script_do_gesto",
                 lambda _d, _g, caminho, _q: self.feitos.append(caminho)),
                (steam_launcher, "open_or_focus_steam", lambda: self.feitos.append("steam"))):
            monkeypatch.setattr(alvo, nome, valor)
        hotkey.start_hotkey_manager(self.daemon)

        self.uhid, self.gravador = uhid, _NoQueGravaAsTeclas()
        self.pad: Any = None
        if modo == "dualsense":
            self.pad = _pad_ligado(uhid)
        elif modo == "xbox":
            self.pad = _pad("xbox")[0]
            self.pad._device = self.gravador
        if self.pad is not None:
            self.daemon._gamepad_device = _Device() if lugar == "jogador" else self.pad
            self.movimento = prr.PhysicalReportReader(
                lambda: None, self.pad, jogo_aberto=lambda: True)
        if lugar == "jogador" and self.pad is not None:
            coop = self.daemon._coop_manager = CoopManager(self.daemon)
            self.leitor._grab_state = "held"
            coop._players[UNIQS_E17[1]] = _SecondaryPlayer(
                identity=UNIQS_E17[1], evdev_path="/dev/input/event9", reader=self.leitor,
                player_index=2, vpad=self.pad)
        elif not do_posto:
            hub._gamepad[UNIQS_E17[1]] = self.leitor
        self.teclado = UinputKeyboardDevice(bindings={"ps": ("KEY_E",)})
        self.teclado._uinput_mod = SimpleNamespace(KEY_E=(ecodes.EV_KEY, ecodes.KEY_E))
        self.teclado._device = SimpleNamespace(
            emit=lambda ev, valor, syn=True: self.gravador.write(*ev, valor), syn=lambda: None)
        if modo == "mouse_e_teclado":
            self.daemon._keyboard_device = self.teclado

    def tique(self, quantos: int) -> None:
        for _ in range(quantos):
            self.tiques += 1
            agora = self.tiques * 0.1
            relato = _relato(self.radio, self.tiques, cruz=ecodes.BTN_SOUTH in self.teclas,
                             ps=ecodes.BTN_MODE in self.teclas)
            self.cru.readInput(relato)
            estado = self.daemon.controller.read_state()
            botoes = estado.buttons_pressed
            poll.observar_os_atalhos(self.daemon, botoes, now=agora)
            botoes_de_todo_controle_no_servico(self.daemon, botoes, botoes)
            self.dsu._enviar_o_slot(
                None, 0, self.slot, self.hub, {("127.0.0.1", 1): {0}}, agora)
            if self.pad is None:
                do_posto = lc._as_maos_do_primario(self.daemon, botoes, estado)[0]
                self.teclado.dispatch(
                    mouse.somar(mouse.ler_as_maos(self.daemon, estado, do_posto))[0])
                continue
            self.movimento._processar(relato, agora)
            gp.dispatch_gamepad(self.daemon, estado, botoes)
            if self.daemon._coop_manager is not None:
                self.daemon._coop_manager.forward_all()
            a_parte = filho.Pad(SimpleNamespace(cru=filho.o_corpo_do_relato(relato)), -1,
                                filho.NO_UHID, None, 0, b"")
            a_parte.seguir(self.pad._a_regra())
            if a_parte.compor()[9] & 1:
                self.saiu_a_parte = True

    def colher(self) -> tuple[list[str], set[str], list[bool]]:
        feitos, self.feitos = self.feitos, []
        saiu = {nome for nome, houve in (
            ("controle", any(p[9] & 1 for p in _payloads(self.uhid))
             or (ecodes.BTN_MODE, 1) in self.gravador.teclas),
            ("entrega à parte", self.saiu_a_parte),
            ("tecla", (ecodes.KEY_E, 1) in self.gravador.teclas),
            ("porta", "ps" in self.porta.vistos),
            ("movimento", not self.pacotes or any(any(p[36:40]) for p in self.pacotes)),
        ) if houve}
        contadas, retrato = self.contadas, self.leitor.snapshot()
        self.contadas = {b[0] for b in retrato.bordas}
        self.saiu_a_parte = False
        self.uhid.writes.clear()
        self.gravador.teclas.clear()
        self.porta.vistos.clear()
        self.pacotes.clear()
        return feitos, saiu, [apertou for n, nome, apertou, _ in retrato.bordas
                              if nome == "ps" and n not in contadas]


    def chegada(self, qual: int, visto: list[Any]) -> Iterator[list[Any]]:
        def mudar(tecla: int, valor: int) -> list[Any]:
            (self.teclas.add if valor else self.teclas.discard)(tecla)
            return [_tecla(tecla, valor), FIM_DO_QUADRO]

        de_fabrica, escolha, _ = O_QUE_O_PS_FAZ[qual]
        self.daemon.config.ps_button_action = de_fabrica
        self.daemon._maquina = {"gestos": {
            "ps": escolha, "ps_cross": {"faz": "script", "script": "/nao/existe/combinacao"}}}
        self.tique(3 if qual % 2 else 25)
        yield mudar(ecodes.BTN_SOUTH, 1)
        self.tique(3)
        yield [BURACO, FIM_DO_QUADRO]
        self.tique(1)
        yield mudar(ecodes.BTN_SOUTH, 0)
        self.tique(1)
        yield mudar(ecodes.BTN_MODE, 0)
        self.tique(4)
        visto.append(self.colher())
        yield mudar(ecodes.BTN_MODE, 1)
        self.tique(2)
        if qual == len(O_QUE_O_PS_FAZ) - 1:
            yield mudar(ecodes.BTN_SOUTH, 1)
            self.tique(3)
            yield mudar(ecodes.BTN_SOUTH, 0)
        yield mudar(ecodes.BTN_MODE, 0)
        self.tique(4)
        yield mudar(ecodes.BTN_MODE, 1)
        self.tique(11)
        yield mudar(ecodes.BTN_MODE, 0)
        self.tique(2)
        visto.append(self.colher())
        self.teclas.add(ecodes.BTN_MODE)
        if qual == len(O_QUE_O_PS_FAZ) - 1:
            self.leitor._stop_flag.set()


@pytest.mark.parametrize("modo", ["dualsense", "xbox", "mouse_e_teclado"])
@LUGARES
def test_o_ps_da_chegada_espera_soltar_e_o_aperto_seguinte_faz_o_da_navegacao(
        monkeypatch, leitor, fake_uhid_v40, lugar, modo):
    cru, radio = leitor
    mesa = _MesaDaChegada(monkeypatch, cru, radio, lugar, modo, fake_uhid_v40)
    visto: list[Any] = []
    nos = {}
    for qual in range(len(O_QUE_O_PS_FAZ)):
        no = nos[f"/nao/existe/porta{qual}"] = _NoDaChegada(mesa.leitor, mesa.chegada(qual, visto))
        no.teclas = mesa.teclas
    portas = iter(nos)

    def noutra_porta() -> str:
        mesa.tique(2)
        return next(portas)

    mesa.teclas.add(ecodes.BTN_MODE)
    mesa.leitor._device_path = None
    mesa.leitor._find_device = noutra_porta
    monkeypatch.setattr(evdev_reader, "abrir_input_device", lambda caminho: nos[caminho])
    mesa.leitor._run()

    onde = {"porta"}
    if modo != "mouse_e_teclado" and lugar != "passivo":
        onde |= {"controle", "entrega à parte"}
    esperado: list[Any] = []
    for _, escolha, feitos in O_QUE_O_PS_FAZ:
        digita = (modo == "mouse_e_teclado" and "tecla" in escolha
                  and "/nao/existe/combinacao" not in feitos)
        esperado += [([], set(), []), (feitos, onde | ({"tecla"} if digita else set()),
                                       [True, False] * 2)]
    assert visto == esperado, A_REGRA_DO_PS


@LUGARES
@pytest.mark.parametrize("modo,esperado", [
    ({"alternar": ["triangle"]}, (set(), set(), {"triangle"})),
    ({"longo": {"triangle": "square"}}, ({"triangle"}, set(), set())),
    ({"duplo": {"triangle": "square"}}, ({"triangle"}, set(), set())),
    ({"sequencia": {"triangle": {"jeito": "alterna", "passos": [
        {"botao": "circle"}]}}}, (set(), set(), {"circle"})),
])
def test_o_modo_do_botao_segurado_na_volta_espera_um_aperto_de_agora(
        monkeypatch, lugar, modo, esperado):
    from hefesto_dualsense4unix.profiles.schema import ProfileAtivacaoConfig

    mesa = _na_mesa_da_volta(monkeypatch, lugar, ecodes.BTN_NORTH)
    ab.definir_ativo(mesa.store, ab.montar(ProfileAtivacaoConfig(**modo)))
    um_tique = _pelos_dois_lacos(monkeypatch, mesa)

    def ler() -> set[str]:
        return {b for _ in range(12) for b in um_tique()}

    if "longo" in modo:
        esperado = (*esperado[:2], {"square"})
    elif "duplo" in modo:
        esperado = (*esperado[:2], {"triangle"})
    assert _os_dois_lados(mesa, ler) == esperado, A_VOLTA_COM_O_BOTAO


@pytest.mark.parametrize("lugar", ["posto", "jogador"])
@pytest.mark.parametrize("caso", ["alterna", "trocado", "trava"])
def test_no_jogo_o_segurado_na_volta_nao_alterna_nem_trava(monkeypatch, lugar, caso):
    from hefesto_dualsense4unix.core import remapeamento_de_botao as remapeamento

    mesa = _na_mesa_da_volta(monkeypatch, lugar, ecodes.BTN_NORTH)
    sai = "circle" if caso == "trocado" else "triangle"
    if caso == "trava":
        filtro_de_botao.definir_ativo(mesa.store, Filtro(travar=frozenset({sai})))
    else:
        remapeamento.definir_ativo(mesa.store, {"triangle": sai} if caso == "trocado" else None)
        ab.definir_ativo(mesa.store, ab.Ativacao(alternar=frozenset({sai})))
    if lugar == "posto":
        p1 = _o_primeiro(monkeypatch, mesa.store, controller=mesa.daemon.controller)

        def ler() -> bool:
            p1.tique(_estado(), mesa.leitor.snapshot().buttons_pressed)
            return sai in p1.dev.botoes
    else:
        mgr, vpad = _o_segundo(mesa.store, None)
        mgr._players[P2_E24].reader = mesa.leitor
        mgr._daemon._coop_manager = mgr
        mesa.leitor._grab_state = "held"

        def ler() -> bool:
            mgr.forward_all()
            return sai in vpad.botoes

    assert _os_dois_lados(mesa, ler) == (caso == "trava", False, True), A_VOLTA_COM_O_BOTAO
    _soltar_e18(mesa.leitor, mesa.no, ecodes.BTN_NORTH)
    assert ler()


@LUGARES
def test_o_botao_que_trava_nao_trava_com_o_segurado_na_volta(monkeypatch, lugar):
    mesa = _na_mesa_da_volta(monkeypatch, lugar, ecodes.BTN_NORTH)
    filtro_de_botao.definir_ativo(mesa.store, Filtro(travar=frozenset({"triangle"})))

    ler = _pelos_dois_lacos(monkeypatch, mesa)
    assert _os_dois_lados(mesa, ler) == ({"triangle"}, set(), {"triangle"}), A_VOLTA_COM_O_BOTAO
    _soltar_e18(mesa.leitor, mesa.no, ecodes.BTN_NORTH)
    assert ler() == {"triangle"}


@LUGARES
def test_o_atalho_da_extensao_nao_dispara_com_o_segurado_na_volta(monkeypatch, lugar):
    from hefesto_dualsense4unix.integrations.hotkey_daemon import HotkeyManager

    mesa = _na_mesa_da_volta(monkeypatch, lugar, ecodes.BTN_NORTH)
    atalhos = {("triangle", ab.APERTO_LONGO): "extensao"}
    feitos: list[str] = []
    gerente = HotkeyManager(
        on_next=lambda: None, atalhos_das_extensoes=lambda: atalhos,
        on_atalho_da_extensao=lambda mod, *_a, **_k: feitos.append(mod))
    monkeypatch.setattr(poll, "botoes_de_cada_controle", lambda _d, _b: {
        mesa.uniq: mesa.leitor.snapshot().buttons_pressed})
    mesa.daemon._hotkey_manager = gerente
    ab.definir_os_atalhos(mesa.store, atalhos)
    gerente.observe(frozenset(), now=0.0, de=mesa.uniq)
    ab.traduzir(mesa.store, mesa.uniq, frozenset(), 0, 0, 0.0)
    relogio = itertools.count(1)

    def ler() -> tuple[int, bool]:
        for _ in range(30):
            agora = next(relogio) * 0.05
            poll.observar_os_atalhos(mesa.daemon, frozenset(), now=agora)
            jogo = ab.traduzir(
                mesa.store, mesa.uniq, mesa.leitor.snapshot().buttons_pressed, 0, 0, agora,
                da_abertura=gp.segurados_na_volta(mesa.daemon, mesa.uniq))[0]
        return len(feitos), "triangle" in jogo

    segurado, solto, agora = _os_dois_lados(mesa, ler)
    assert (segurado, solto) == ((0, True), (0, False)), A_VOLTA_COM_O_BOTAO
    assert agora == (1, False)


def test_o_clique_travado_espera_um_aperto_de_agora(monkeypatch):
    from hefesto_dualsense4unix.integrations import uinput_mouse
    from hefesto_dualsense4unix.integrations.uinput_keyboard import UinputKeyboardDevice
    from hefesto_dualsense4unix.profiles.schema import ProfileMovimentoConfig

    mesa = _na_mesa_da_volta(monkeypatch, "posto", ecodes.BTN_NORTH)
    ajuste = uinput_mouse.AjusteDoCursor(clique_travado="triangle")
    uinput_mouse.definir_ajuste_ativo(mesa.store, ajuste)
    cursor = uinput_mouse.CursorDoToque()
    monkeypatch.setattr(uinput_mouse.UinputMouseDevice, "start", lambda _s: True)
    monkeypatch.setattr(UinputKeyboardDevice, "start", lambda _s: True)
    mesa.daemon._mouse_device = None
    mesa.daemon.config = SimpleNamespace(
        mouse_speed=6, mouse_scroll_speed=1, poll_hz=60, mouse_emulation_enabled=False)
    mesa.daemon._garantir_cursor_do_toque = lambda: cursor
    toque = SimpleNamespace(touching=False, pontos=(), x=0, y=0, largura=1920, altura=1080)
    monkeypatch.setattr(
        mesa.daemon._garantir_sensor_hub(), "toque_da_peca", lambda _u: (toque, False))
    rot.definir_ativo(mesa.store, rot.montar(ProfileMovimentoConfig(toque="cursor")))
    tabela = mouse.TabelaNoJogo({}, {}, ligada=True)
    assert mouse.start_mouse_emulation(mesa.daemon) and tabela._abrir(mesa.daemon)
    relogio = itertools.count(1)

    def ler() -> set[bool]:
        agora = next(relogio) * 0.01
        botoes = mesa.leitor.snapshot().buttons_pressed
        gp.aplicar_o_toque(
            mesa.daemon, rot.ativo(mesa.store), uniq=mesa.uniq, botoes=botoes, l2=0, r2=0)
        aparelhos = (mesa.daemon._mouse_device, tabela._mouse)
        for aparelho in aparelhos:
            aparelho._ajudar(ajuste, botoes, botoes, 0, 0, agora)
        return {cursor._preso, *(a._preso for a in aparelhos)}

    assert _os_dois_lados(mesa, ler) == ({False}, {False}, {True}), A_VOLTA_COM_O_BOTAO


@LUGARES
def test_o_acessivel_nao_liga_nada_com_o_segurado_na_volta(monkeypatch, lugar):
    from hefesto_dualsense4unix.core import acessivel

    pedido = acessivel.Pedido(
        mao="direita", ate_ms=2000,
        botoes=(("l3", acessivel.TOKEN_ALTERNAR_ROLAGEM), ("r3", acessivel.TOKEN_PRENDER_CLIQUE)),
        auto_clique=acessivel.AutoClique("triangle", "BTN_LEFT", 10, 10, 0,
                                         ativar=acessivel.ATIVA_ALTERNANDO))
    mesa = _na_mesa_da_volta(
        monkeypatch, lugar, ecodes.BTN_NORTH, ecodes.BTN_THUMBL, ecodes.BTN_THUMBR)
    motor = mouse.MotorAcessivel(pedido)
    monkeypatch.setattr(mouse, "ler_as_maos", lambda *_a: [mouse.Mao(
        mesa.uniq, mesa.leitor.snapshot().buttons_pressed, 0, 0, (128,) * 4)])

    def ler() -> tuple[bool, bool, bool]:
        motor._juntar(mesa.daemon, None, frozenset())
        dele = motor._de_cada[mesa.uniq]
        return dele.alternou, dele.preso, dele.gatilho.travado

    nada = (False, False, False)
    assert ler() == nada, A_VOLTA_COM_O_BOTAO
    for tecla in (ecodes.BTN_THUMBL, ecodes.BTN_THUMBR):
        _soltar_e18(mesa.leitor, mesa.no, tecla)
    assert ler() == nada
    for tecla in (ecodes.BTN_THUMBL, ecodes.BTN_THUMBR):
        _apertar_e18(mesa.leitor, mesa.no, tecla)
    assert _os_dois_lados(mesa, ler) == ((True, True, False), (False, True, False),
                                         (False, True, True))


def test_o_dedo_e_o_clique_da_abertura_chegam_e_o_cursor_nao_salta(monkeypatch):
    monkeypatch.setattr(evdev_reader, "libinput_ignora_device", lambda caminho: True)
    leitor = TouchpadReader(device_path=Path("/nao/existe"), target_uniq="aabbcc000011")
    no = _NoE18({ecodes.ABS_X: (0, 1919), ecodes.ABS_Y: (0, 1079), ecodes.ABS_MT_SLOT: (0, 1)},
                [], leitor)
    no.valores.update({ecodes.ABS_X: 1500, ecodes.ABS_Y: 200})
    no.teclas = {ecodes.BTN_TOUCH, ecodes.BTN_LEFT}
    leitor._on_device_opened(no)
    toque = leitor.touch_state()
    assert (toque.touching, toque.x, toque.y) == (True, 1500, 200), A_VOLTA_COM_O_BOTAO
    assert leitor.regions_pressed() == leitor.da_abertura() == {"touchpad_right_press"}

    no.lotes = [[_eixo(ecodes.ABS_X, 1510), FIM_DO_QUADRO, _eixo(ecodes.ABS_X, 1520)]]
    _conduzir(leitor, no)
    assert leitor.consume_motion() == (10, 0)
    no.lotes = [[_tecla(ecodes.BTN_LEFT, 0), _tecla(ecodes.BTN_TOUCH, 0), FIM_DO_QUADRO,
                 _tecla(ecodes.BTN_LEFT, 1), FIM_DO_QUADRO]]
    _conduzir(leitor, no)
    assert not leitor.touch_state().touching and leitor.da_abertura() == frozenset()
    assert leitor.regions_pressed() == {"touchpad_right_press"}


def test_o_quadro_seguinte_ao_buraco_vale_inteiro():
    leitor, no = _aberto(EIXOS_DO_DUALSENSE)

    no.lotes = [[BURACO, FIM_DO_QUADRO, _tecla(ecodes.BTN_EAST, 1), FIM_DO_QUADRO]]
    no.teclas.add(ecodes.BTN_EAST)
    _conduzir(leitor, no)

    retrato = leitor.snapshot()
    assert "circle" in retrato.buttons_pressed
    assert retrato.apertos == {"circle": 1}


def test_o_aperto_do_buraco_conta_uma_borda_so():
    leitor, no = _aberto(EIXOS_DO_DUALSENSE)

    no.teclas.add(ecodes.BTN_NORTH)
    no.valores[ecodes.ABS_HAT0X] = 1
    no.lotes = [[BURACO, FIM_DO_QUADRO, _tecla(ecodes.BTN_NORTH, 1), FIM_DO_QUADRO]]
    _conduzir(leitor, no)
    no.lotes = [[BURACO, FIM_DO_QUADRO]]
    _conduzir(leitor, no)

    assert leitor.snapshot().apertos == {"triangle": 1, "dpad_right": 1}


def test_o_retrato_que_muda_acorda_quem_entrega(monkeypatch):
    acordou: list[int] = []
    monkeypatch.setattr(evdev_reader, "_acordar_quem_entrega_ao_jogo", lambda: acordou.append(1))
    leitor, no = _aberto(EIXOS_DO_DUALSENSE)
    _apertar_e18(leitor, no, ecodes.BTN_SOUTH)
    acordou.clear()

    no.lotes = [[BURACO, FIM_DO_QUADRO]]
    _conduzir(leitor, no)
    assert acordou == []

    no.teclas.clear()
    no.lotes = [[BURACO, FIM_DO_QUADRO]]
    _conduzir(leitor, no)
    assert acordou == [1]


def test_as_teclas_ilegiveis_nao_derrubam_nem_mexem_no_retrato():
    leitor, no = _aberto(EIXOS_DO_DUALSENSE)
    _apertar_e18(leitor, no, ecodes.BTN_SOUTH)
    antes = leitor.snapshot()

    no.teclas_falham = True
    no.valores[ecodes.ABS_X] = 3
    no.lotes = [[BURACO, FIM_DO_QUADRO]]
    _conduzir(leitor, no)

    assert leitor.snapshot() == antes


def test_o_eixo_ilegivel_fica_como_estava_e_o_botao_sai():
    leitor, no = _aberto(EIXOS_DO_DUALSENSE)
    _apertar_e18(leitor, no, ecodes.BTN_SOUTH)
    lx = leitor.snapshot().lx

    def absinfo_falha(_codigo: int) -> Any:
        raise OSError(19, "No such device")

    no.absinfo = absinfo_falha  # type: ignore[method-assign]
    no.teclas.clear()
    no.lotes = [[BURACO, FIM_DO_QUADRO]]
    _conduzir(leitor, no)

    assert leitor.snapshot().lx == lx and leitor.snapshot().buttons_pressed == frozenset()


def test_sem_buraco_o_handle_event_ve_os_mesmos_eventos_e_ninguem_relê():
    leitor, no = _aberto(EIXOS_DO_DUALSENSE)
    vistos: list[Any] = []
    original = leitor._handle_event
    leitor._handle_event = lambda e, c: (vistos.append(e), original(e, c))[1]  # type: ignore[method-assign]
    lote = [_tecla(ecodes.BTN_SOUTH, 1), _eixo(ecodes.ABS_X, 10), FIM_DO_QUADRO,
            _tecla(ecodes.BTN_SOUTH, 0), FIM_DO_QUADRO]

    no.lotes = [list(lote)]
    _conduzir(leitor, no)

    assert vistos[:5] == lote
    assert no.pedidos == 0


def test_o_buraco_aberto_nao_atravessa_a_reconexao():
    leitor, no = _aberto(EIXOS_DO_DUALSENSE)
    leitor._no_buraco = True

    no.lotes = [[_tecla(ecodes.BTN_EAST, 1), FIM_DO_QUADRO]]
    _conduzir(leitor, no)

    assert "circle" in leitor.snapshot().buttons_pressed and no.pedidos == 0


@pytest.mark.parametrize(
    ("mesa", "no_buraco"),
    [(mesa, posicao) for mesa in MESAS_E18.values()
     for posicao, familia in enumerate(mesa) if familia is not None],
    ids=[f"{nome}-p{posicao + 1}" for nome, mesa in MESAS_E18.items()
         for posicao, familia in enumerate(mesa) if familia is not None])
def test_um_leitor_transbordando_nao_mexe_nos_outros(mesa, no_buraco):
    leitores = {
        posicao: _aberto(FAMILIAS[familia])
        for posicao, familia in enumerate(mesa) if familia is not None
    }
    for leitor, no in leitores.values():
        _apertar_e18(leitor, no, ecodes.BTN_SOUTH)
    retratos = {posicao: par[0].snapshot() for posicao, par in leitores.items()}

    leitor, no = leitores[no_buraco]
    no.teclas.clear()
    no.lotes = [[BURACO, FIM_DO_QUADRO]]
    _conduzir(leitor, no)

    assert "cross" not in leitor.snapshot().buttons_pressed
    for posicao, (outro, _no) in leitores.items():
        if posicao != no_buraco:
            assert outro.snapshot() == retratos[posicao]


def _touchpad() -> tuple[TouchpadReader, _NoE18]:
    leitor = TouchpadReader(device_path=Path("/nao/existe"), target_uniq="aabbcc000011",
                            acumular_movimento=True)
    no = _NoE18({ecodes.ABS_X: (0, 1919), ecodes.ABS_Y: (0, 1079), ecodes.ABS_MT_SLOT: (0, 1)},
             [], leitor)
    no.lotes = [[_tecla(ecodes.BTN_TOUCH, 1), _eixo(ecodes.ABS_MT_SLOT, 0),
                 _eixo(ecodes.ABS_MT_TRACKING_ID, 5), _eixo(ecodes.ABS_MT_POSITION_X, 100),
                 _eixo(ecodes.ABS_MT_POSITION_Y, 200), _eixo(ecodes.ABS_X, 100),
                 _eixo(ecodes.ABS_Y, 200), FIM_DO_QUADRO]]
    no.teclas.add(ecodes.BTN_TOUCH)
    no.valores.update({ecodes.ABS_X: 100, ecodes.ABS_Y: 200})
    _conduzir(leitor, no)
    leitor.consume_motion()
    assert leitor.touch_state().touching and len(leitor.touch_state().pontos) == 1
    return leitor, no


def test_o_dedo_que_saiu_no_buraco_nao_prende_o_toque():
    leitor, no = _touchpad()

    no.teclas.clear()
    no.lotes = [[BURACO, FIM_DO_QUADRO]]
    _conduzir(leitor, no)

    estado = leitor.touch_state()
    assert not estado.touching and estado.pontos == ()


def test_o_dedo_que_andou_no_buraco_nao_vira_salto_do_cursor():
    leitor, no = _touchpad()

    no.valores.update({ecodes.ABS_X: 1500, ecodes.ABS_Y: 900})
    no.lotes = [[BURACO, _eixo(ecodes.ABS_X, 1490), FIM_DO_QUADRO],
                [_eixo(ecodes.ABS_X, 1510), _eixo(ecodes.ABS_Y, 910), FIM_DO_QUADRO,
                 _eixo(ecodes.ABS_X, 1520), _eixo(ecodes.ABS_Y, 915), FIM_DO_QUADRO]]
    _conduzir(leitor, no)

    assert leitor.consume_motion() == (10, 5)
    assert leitor.touch_state().touching and leitor.touch_state().x == 1520


def test_o_clique_solto_no_buraco_nao_prende_a_regiao():
    leitor, no = _touchpad()
    no.teclas.add(ecodes.BTN_LEFT)
    no.lotes = [[_tecla(ecodes.BTN_LEFT, 1), FIM_DO_QUADRO]]
    _conduzir(leitor, no)
    assert leitor.regions_pressed() == {"touchpad_left_press"}

    no.teclas.discard(ecodes.BTN_LEFT)
    no.lotes = [[BURACO, FIM_DO_QUADRO]]
    _conduzir(leitor, no)

    assert leitor.regions_pressed() == frozenset()


def test_o_clique_mantido_no_buraco_fica_na_regiao_do_aperto():
    leitor, no = _touchpad()
    no.teclas.add(ecodes.BTN_LEFT)
    no.lotes = [[_tecla(ecodes.BTN_LEFT, 1), FIM_DO_QUADRO]]
    _conduzir(leitor, no)

    no.valores[ecodes.ABS_X] = 1500
    no.lotes = [[BURACO, FIM_DO_QUADRO]]
    _conduzir(leitor, no)

    assert leitor.regions_pressed() == {"touchpad_left_press"}


def test_o_clique_apertado_no_buraco_nasce_na_regiao_do_dedo():
    leitor, no = _touchpad()

    no.teclas.add(ecodes.BTN_LEFT)
    no.valores[ecodes.ABS_X] = 1500
    no.lotes = [[BURACO, FIM_DO_QUADRO]]
    _conduzir(leitor, no)

    assert leitor.regions_pressed() == {"touchpad_right_press"}


def test_o_slot_perdido_volta_do_kernel():
    leitor, no = _touchpad()

    no.valores[ecodes.ABS_MT_SLOT] = 1
    no.lotes = [[BURACO, FIM_DO_QUADRO],
                [_eixo(ecodes.ABS_MT_TRACKING_ID, 9), _eixo(ecodes.ABS_MT_POSITION_X, 300),
                 _eixo(ecodes.ABS_MT_POSITION_Y, 400), FIM_DO_QUADRO]]
    _conduzir(leitor, no)

    assert [ponto.slot for ponto in leitor.touch_state().pontos] == [1]


def test_as_teclas_ilegiveis_nao_derrubam_o_touchpad():
    leitor, no = _touchpad()
    antes = leitor.touch_state()

    no.teclas_falham = True
    no.lotes = [[BURACO, FIM_DO_QUADRO]]
    _conduzir(leitor, no)

    assert leitor.touch_state().touching == antes.touching


def test_o_movimento_segue_descontando_a_taxa_sem_reler_o_kernel():
    leitor = MotionSensorReader(device_path=Path("/nao/existe"), target_uniq="aabbcc000011")
    no = _NoE18({}, [[BURACO, _eixo(ecodes.ABS_RX, 10), FIM_DO_QUADRO]], leitor)
    vistos: list[Any] = []
    leitor._handle_event = lambda e, c: vistos.append(e)  # type: ignore[method-assign]

    _conduzir(leitor, no)

    assert vistos[:3] == [BURACO, _eixo(ecodes.ABS_RX, 10), FIM_DO_QUADRO]
    assert no.pedidos == 0


def _relato(radio: bool, contador: int, *, cruz: bool = False, giro: int = 0,
            ps: bool = False) -> bytes:
    corpo = bytearray(63)
    corpo[0:4] = bytes([128, 127, 129, 128])
    corpo[6] = contador & 0xFF
    corpo[7] = 0x08 | (0x20 if cruz else 0)
    corpo[9] = int(ps)
    corpo[15:27] = bytes([giro & 0xFF] * 12)
    corpo[27:31] = (contador * 4000).to_bytes(4, "little")
    corpo[32], corpo[36], corpo[52] = 0x05, 0x80, 0x18
    if not radio:
        return bytes([0x01]) + bytes(corpo)
    cru = bytearray(78)
    cru[0], cru[1] = 0x31, (contador & 0x0F) << 4
    cru[2:65] = corpo
    cru[-4:] = bt_crc32(bytes(cru[:-4]), seed=BT_INPUT_CRC_SEED).to_bytes(4, "little")
    return bytes(cru)


@pytest.fixture(params=["cabo", "radio"])
def leitor(
        request: pytest.FixtureRequest,
        monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[bp._PinnedPyDualSense, bool]]:
    radio = request.param == "radio"
    monkeypatch.setattr(bp._PinnedPyDualSense, "sendReport", lambda self: None)
    nosso, deles = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    deles.send(_relato(radio, 0))
    h = bp._PinnedPyDualSense(
        f"/dev/hidraw-mentira-{request.param}".encode(), is_edge=False,
        dispositivo=bp._DispositivoPorFd(nosso.detach()))
    h.init()
    try:
        yield h, radio
    finally:
        fonte = h._fonte_do_lote
        if fonte is not None:
            fonte.encerrar()
        h.close()
        deles.close()


def test_o_relato_parado_nao_copia_o_estado_pelo_caminho_generico(leitor, monkeypatch):
    h, radio = leitor
    genericas: list[int] = []
    reconstruir = copy._reconstruct  # type: ignore[attr-defined]

    def contada(*a: Any, **k: Any) -> Any:
        genericas.append(1)
        return reconstruir(*a, **k)

    monkeypatch.setattr(copy, "_reconstruct", contada)
    for n in range(1, 61):
        h.readInput(_relato(radio, n, giro=n % 3))
    assert genericas == [], (
        f"a volta parada copiou o estado {len(genericas)} vezes pelo deepcopy genérico")


def test_a_copia_do_estado_e_inteira_e_solta_e_o_aperto_chega(leitor):
    h, radio = leitor
    apertos: list[bool] = []
    h.cross_pressed.subscribe(apertos.append)
    h.readInput(_relato(radio, 1, giro=7))
    h.readInput(_relato(radio, 2, giro=7))
    copia = copy.deepcopy(h.state)
    assert type(copia) is type(h.state)
    for nome, valor in vars(h.state).items():
        outro = getattr(copia, nome)
        if hasattr(valor, "__dict__"):
            assert outro is not valor
            assert vars(outro) == vars(valor)
            assert all(isinstance(v, bool | int | type(None)) for v in vars(valor).values())
        else:
            assert outro == valor
    h.state.gyro.Pitch += 1
    assert copia.gyro.Pitch != h.state.gyro.Pitch
    h.readInput(_relato(radio, 3, cruz=True, giro=8))
    h.readInput(_relato(radio, 4, cruz=True, giro=9))
    h.readInput(_relato(radio, 5, giro=9))
    assert apertos == [True, False]
    assert h.state.gyro.Pitch == int.from_bytes(bytes([9, 9]), "little", signed=True)


def test_a_saida_parada_nao_remonta_o_quadro(leitor, monkeypatch):
    h, _ = leitor
    montados: list[int] = []
    montar = h._build_common

    def contado(**kw: Any) -> Any:
        montados.append(1)
        return montar(**kw)

    monkeypatch.setattr(h, "_build_common", contado)
    primeiro = h.prepareReport()
    for _ in range(60):
        assert h.prepareReport() == primeiro
    assert len(montados) <= 2


def _mudancas() -> list[tuple[str, Callable[[bp._PinnedPyDualSense], Any]]]:
    return [
        ("motor_esquerdo", lambda h: h.setLeftMotor(90)),
        ("motor_direito", lambda h: h.setRightMotor(40)),
        ("motor_solto", lambda h: (h.setLeftMotor(0), h.setRightMotor(0))),
        ("gatilho_modo", lambda h: h.triggerR.setMode(TriggerModes.Rigid)),
        ("gatilho_forca_no_lugar", lambda h: h.triggerR.setForce(1, 200)),
        ("gatilho_esquerdo_no_lugar", lambda h: h.triggerL.setForce(2, 90)),
        ("gatilho_cru", lambda h: setattr(h, "_raw_trigger_left", bytes([0x21] + [3] * 10))),
        ("volume_no_lugar", lambda h: h.set_audio_volumes(headphone=60)),
        ("preamp", lambda h: h.set_audio_volumes(preamp=2)),
        ("mic_mudo", lambda h: h.set_microphone_mute(True)),
        ("mic_luz", lambda h: h.set_microphone_led(True)),
        ("luzes_soltas", lambda h: setattr(h, "_suppress_leds", False)),
        ("cor", lambda h: h.light.setColorI(10, 20, 30)),
        ("numero", lambda h: setattr(h.light, "playerNumber", PlayerID.PLAYER_3)),
        ("brilho", lambda h: setattr(h, "_brilho_das_luzes", (h._brilho_das_luzes + 1) % 3)),
        ("escala_do_gatilho", lambda h: setattr(h, "_escala_do_gatilho", 0.5)),
        ("escala_da_vibracao", lambda h: (setattr(h, "_escala_da_vibracao", 0.5),
                                          h.setLeftMotor(200))),
        ("vibracao_v2", lambda h: setattr(h, "_vibracao_v2", True)),
    ]


def test_toda_mudanca_da_saida_remonta_o_quadro(leitor):
    h, _ = leitor
    for nome, mudar in _mudancas():
        antes = list(h.prepareReport())
        h.prepareReport()
        mudar(h)
        depois = h.prepareReport()
        assert depois != antes, f"a mudança {nome} não chegou ao quadro"
        guardado = h.prepareReport()
        h._quadro_guardado = None
        assert h.prepareReport() == guardado, f"o quadro guardado de {nome} difere do montado"


def test_cada_saida_do_controle_cai_no_proprio_byte_nos_dois_transportes(leitor):
    h, radio = leitor
    h._suppress_leds = False
    h.light.setColorI(10, 20, 30)
    h.light.playerNumber = PlayerID.ALL
    h._brilho_das_luzes = 2
    h.set_microphone_led(True)
    h.set_microphone_mute(True)
    h.set_audio_volumes(speaker=50, microphone=40, audio_path=0x30, preamp=2)
    h.setLeftMotor(90)
    h.setRightMotor(40)
    h.triggerR.setMode(TriggerModes.Rigid)
    h.triggerR.setForce(1, 200)
    h.triggerL.setMode(TriggerModes.Pulse)
    h.triggerL.setForce(2, 90)

    quadro = bytes(h.prepareReport())
    if radio:
        assert (quadro[0], len(quadro)) == (rep.BT_REPORT_ID, rep.BT_REPORT_LEN)
        assert quadro[-4:] == bt_crc32(quadro[:-4]).to_bytes(4, "little")
    else:
        assert (quadro[0], len(quadro)) == (rep.USB_REPORT_ID, rep.USB_REPORT_LEN)
    c = quadro[3 if radio else 1:][:rep.COMMON_LEN]

    assert tuple(c[44:47]) == (10, 20, 30), "luz.lightbar.cor"
    assert c[43] == 0b11111, "luz.led_jogador e luz.led_jogador.escrita_hefesto"
    assert c[43] & 0x10, "luz.led_jogador.quinto"
    assert c[42] == 2, "luz.led_jogador.brilho"
    assert c[8] == 1, "luz.led_microfone"
    assert c[9] == rep.POWER_SAVE_MIC_MUTE, "audio.microfone.mudo"
    assert c[rep.COMMON_MIC_VOLUME] == 40, "audio.microfone.volume"
    assert c[rep.COMMON_SPEAKER_VOLUME] == 50, "audio.alto_falante.volume"
    assert c[rep.COMMON_AUDIO_PATH] == 0x30, "audio.alto_falante.rota"
    assert c[rep.COMMON_AUDIO_CONTROL2] == 2, "audio.alto_falante.preamp"
    assert rep.SP_PREAMP_GAIN_PADRAO == rep.SP_PREAMP_GAIN_MASK == 7
    assert (c[2], c[3]) == (40, 90), "vibracao.rumble.direito e vibracao.rumble.esquerdo"
    assert tuple(c[10:13]) == (int(TriggerModes.Rigid.value), 0, 200), (
        "gatilho.direito.adaptativo e gatilho.adaptativo"
    )
    assert tuple(c[21:25]) == (int(TriggerModes.Pulse.value), 0, 0, 90), (
        "gatilho.esquerdo.adaptativo e gatilho.adaptativo"
    )


def test_botoes_sticks_e_toque_saem_do_relato_dos_dois_transportes(leitor):
    h, radio = leitor
    relato = bytearray(_relato(radio, 1))
    base = 2 if radio else 1
    relato[base:base + 4] = bytes([10, 20, 230, 240])
    relato[base + 4], relato[base + 5] = 180, 60
    relato[base + 7] = 0x80 | 0x02
    relato[base + 8] = 0x01 | 0x80
    relato[base + 9] = 0x01 | 0x02
    relato[base + 32:base + 36] = bytes([0x07, 0x34, 0x12, 0x1F])
    relato[base + 36] = 0x80
    if radio:
        relato[-4:] = bt_crc32(bytes(relato[:-4]), seed=BT_INPUT_CRC_SEED).to_bytes(4, "little")
    h.readInput(bytes(relato))
    st = h.state
    assert (st.LX, st.LY, st.RX, st.RY) == (-118, -108, 102, 112), "entrada.stick"
    apertados = {nome for nome in ("triangle", "cross", "circle", "square", "DpadUp",
                                   "DpadRight", "L1", "R1", "L3", "R3", "ps", "options")
                 if getattr(st, nome)}
    assert apertados == {"triangle", "DpadRight", "L1", "R3", "ps"}, "entrada.botoes"
    assert (st.L2_value, st.R2_value, st.LX) == (180, 60, -118), "entrada.bruta"
    assert st.touchBtn, "toque.touchpad.clique"
    dedo, solto = st.trackPadTouch0, st.trackPadTouch1
    assert (dedo.isActive, dedo.ID, dedo.X, dedo.Y) == (True, 7, 0x234, 0x1F1), "toque.touchpad"
    assert not solto.isActive, "toque.touchpad"


def test_a_vibracao_de_cada_um_sai_no_proprio_relato_com_cabo_e_dois_radios(monkeypatch):
    monkeypatch.setattr(bp._PinnedPyDualSense, "sendReport", lambda self: None)
    mesa = {"aa:bb:cc:00:00:31": False, "aa:bb:cc:00:00:32": True, "aa:bb:cc:00:00:33": True}
    pares, handles = [], {}
    for key, radio in mesa.items():
        nosso, deles = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        deles.send(_relato(radio, 0))
        h = bp._PinnedPyDualSense(
            f"/dev/hidraw-mentira-{key[-2:]}".encode(), is_edge=False,
            dispositivo=bp._DispositivoPorFd(nosso.detach()))
        h.init()
        pares.append((h, deles))
        handles[key] = h
    try:
        inst = PyDualSenseController(evdev_reader=EvdevReader(device_path=None))
        inst._handles = dict(handles)
        motores = {key: (10 * n + 5, 200 - 10 * n) for n, key in enumerate(mesa)}
        for key, (fraco, forte) in motores.items():
            assert inst.set_rumble_for(key, fraco, forte)
        for key, radio in mesa.items():
            quadro = bytes(handles[key].prepareReport())
            c = quadro[3 if radio else 1:]
            assert (c[2], c[3]) == motores[key], (
                f"combinacao.rumble_simultaneo, combinacao.cabo_e_radio.saida e "
                f"combinacao.dois_no_radio.saida: {key}")
    finally:
        for h, deles in pares:
            if h._fonte_do_lote is not None:
                h._fonte_do_lote.encerrar()
            h.close()
            deles.close()


def test_o_curso_dos_gatilhos_sai_do_relato_dos_dois_transportes(leitor):
    h, radio = leitor
    relato = bytearray(_relato(radio, 1))
    base = 2 if radio else 1
    relato[base + 4], relato[base + 5] = 200, 50
    if radio:
        relato[-4:] = bt_crc32(bytes(relato[:-4]), seed=BT_INPUT_CRC_SEED).to_bytes(4, "little")
    h.readInput(bytes(relato))
    assert (h.state.L2_value, h.state.R2_value) == (200, 50), "gatilho.analogico"


def _cadeias(funcao: Any, raizes: set[str]) -> set[str]:
    arvore = ast.parse(textwrap.dedent(inspect.getsource(funcao)))
    dentro = {id(filho) for no in ast.walk(arvore) if isinstance(no, ast.Attribute)
              for filho in [no.value]}
    achadas: set[str] = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Call) and getattr(no.func, "id", None) == "getattr":
            alvo, nome = no.args[0], no.args[1]
            if isinstance(alvo, ast.Name) and alvo.id in raizes and isinstance(nome, ast.Constant):
                achadas.add(nome.value)
        if not isinstance(no, ast.Attribute) or id(no) in dentro:
            continue
        if not isinstance(no.ctx, ast.Load):
            continue
        partes: list[str] = []
        atual: ast.expr = no
        while isinstance(atual, ast.Attribute):
            partes.append(atual.attr)
            atual = atual.value
        if not isinstance(atual, ast.Name) or atual.id not in raizes:
            continue
        partes.reverse()
        if callable(getattr(bp._PinnedPyDualSense, partes[0], None)):
            continue
        achadas.add(".".join(partes[:2]))
    return achadas


def test_tudo_o_que_o_quadro_le_entra_na_chave():
    lidos: set[str] = set()
    for funcao in (bp._PinnedPyDualSense._build_common, bp._PinnedPyDualSense.prepareReport,
                   bp._reducao_do_handle, bp._a_reducao_pede_o_bit, bp._carimbar_a_reducao,
                   bp._motor_com_a_reducao, bp._forca_do_gatilho):
        lidos |= _cadeias(funcao, {"self", "handle"})
    lidos -= {"_quadro_guardado"}
    chave = _cadeias(vl.chave_da_saida, {"handle"})
    chave |= {c.split(".")[0] for c in chave}
    faltam = {c for c in lidos if c not in chave}
    assert not faltam, f"o quadro de saída lê {sorted(faltam)} sem que a chave o veja"
    assert {"light.TouchpadColor", "triggerR.forces", "_volumes_audio"} <= lidos


def test_o_outro_fio_nunca_ve_a_chave_nova_com_o_quadro_velho(leitor):
    h, radio = leitor
    h.prepareReport()
    servidos: list[tuple[list[int], list[int]]] = []
    dentro: list[bool] = []

    class NoMeioDaGuarda(type(h)):  # type: ignore[misc]
        def __setattr__(self, nome: str, valor: Any) -> None:
            super().__setattr__(nome, valor)
            if dentro or not nome.startswith(("_chave", "_quadro")):
                return
            dentro.append(True)
            comum = self._build_common(rumble_asserted=self._rumble_active)
            montar = rep.build_bt_report if radio else rep.build_usb_report
            servidos.append((list(self.prepareReport()), list(montar(comum))))
            dentro.clear()

    h.__class__ = NoMeioDaGuarda
    try:
        h.set_microphone_led(True)
        h.prepareReport()
    finally:
        h.__class__ = bp._PinnedPyDualSense
    assert servidos
    for servido, novo in servidos:
        assert servido == novo


def test_o_quadro_do_radio_e_do_cabo_nao_se_misturam(leitor):
    h, radio = leitor
    quadro = h.prepareReport()
    h.conType = ConnectionType.USB if radio else ConnectionType.BT
    assert len(h.prepareReport()) != len(quadro)


def _com_bytes(radio: bool, contador: int, **mexer: int) -> bytes:
    cru = bytearray(_relato(radio, contador))
    base = 1 if radio else 0
    for nome, valor in mexer.items():
        if nome == "toque":
            cru[base + 33] ^= valor
            continue
        indice = {"l2": 5, "r2": 6, "botoes": 8, "misc": 9, "misc2": 10}[nome] + base
        cru[indice] = valor
    if radio:
        cru[-4:] = bt_crc32(bytes(cru[:-4]), seed=BT_INPUT_CRC_SEED).to_bytes(4, "little")
    return bytes(cru)


def _assinar(h: bp._PinnedPyDualSense) -> list[tuple[str, bool]]:
    vistos: list[tuple[str, bool]] = []
    for evento in ("cross_pressed", "l2_changed", "r2_changed", "dpad_up", "r1_changed",
                   "ps_pressed", "microphone_pressed"):
        getattr(h, evento).subscribe(lambda v, e=evento: vistos.append((e, bool(v))))
    return vistos


def test_o_aperto_mais_curto_que_a_volta_chega_na_ordem(leitor):
    h, radio = leitor
    h._consumir_report(_relato(radio, 1))
    vistos = _assinar(h)
    parado = 0x08
    lote = [_relato(radio, 2), _com_bytes(radio, 3, botoes=parado | 0x20), _relato(radio, 4),
            _com_bytes(radio, 5, r2=200), _relato(radio, 6),
            _com_bytes(radio, 7, botoes=0x00), _com_bytes(radio, 8, botoes=0x00),
            _relato(radio, 9), _com_bytes(radio, 10, misc=0x02, misc2=0x05), _relato(radio, 11),
            _com_bytes(radio, 12, l2=90), _relato(radio, 13), _com_bytes(radio, 14, misc2=0x01),
            _relato(radio, 15)]
    h._consumir_lote(lote)
    assert vistos == [
        ("cross_pressed", True), ("cross_pressed", False),
        ("r2_changed", True), ("r2_changed", False),
        ("dpad_up", True), ("dpad_up", False),
        ("r1_changed", True), ("ps_pressed", True), ("microphone_pressed", True),
        ("r1_changed", False), ("ps_pressed", False), ("microphone_pressed", False),
        ("l2_changed", True), ("l2_changed", False), ("ps_pressed", True), ("ps_pressed", False),
    ]


def test_o_lote_sem_borda_decodifica_so_o_mais_novo(leitor, monkeypatch):
    h, radio = leitor
    h._consumir_report(_relato(radio, 1))
    decodificados: list[bytes] = []
    ler = h.readInput

    def contado(relato: Any) -> None:
        decodificados.append(bytes(relato))
        ler(relato)

    monkeypatch.setattr(h, "readInput", contado)
    lote = [_relato(radio, n, giro=n) for n in range(2, 10)]
    h._consumir_lote(lote)
    assert decodificados == [lote[-1]], f"o lote parado decodificou {len(decodificados)} relatos"
    decodificados.clear()
    lote = [_relato(radio, 10), _relato(radio, 11, cruz=True), _relato(radio, 12, cruz=True),
            _relato(radio, 13, giro=4)]
    h._consumir_lote(lote)
    assert decodificados == [lote[1], lote[3]], (
        f"o lote com um aperto decodificou {len(decodificados)} relatos fora da borda")
    assert h.state.cross is False and h.state.gyro.Pitch == 0x0404
    decodificados.clear()
    lote = [_relato(radio, 14), _com_bytes(radio, 15, toque=0x80), _relato(radio, 16),
            _relato(radio, 17)]
    h._consumir_lote(lote)
    assert decodificados == lote[1:], (
        f"o toque de um relato decodificou {len(decodificados)} relatos")


class _SemCopia(list[int]):
    def __iter__(self) -> Iterator[int]:
        raise AssertionError("o toque do rádio copiou o relato inteiro")


def test_o_lote_sem_borda_nao_conta_apertos_nem_copia_o_toque(leitor, monkeypatch):
    h, radio = leitor
    h._consumir_report(_relato(radio, 1))
    contagens: list[int] = []
    apertados = vl._apertados

    def contado(estado: Any) -> frozenset[str]:
        contagens.append(1)
        return apertados(estado)

    monkeypatch.setattr(vl, "_apertados", contado)
    h._consumir_lote([_relato(radio, n, giro=n) for n in range(2, 10)])
    assert contagens == []
    assert h.state.gyro.Pitch == 0x0909
    h._consumir_lote([_relato(radio, 10), _relato(radio, 11, cruz=True), _relato(radio, 12)])
    assert len(contagens) == 4
    vl.ler_o_toque_do_radio(h.state, _SemCopia(_relato(True, 13)))
    um, dois = h.state.trackPadTouch0, h.state.trackPadTouch1
    assert (um.isActive, um.ID, dois.isActive) == (True, 5, False)


class _Evdev:
    def __init__(self, vivo: bool) -> None:
        self.vivo = vivo

    def is_available(self) -> bool:
        return self.vivo

    def snapshot(self) -> Any:

        return EvdevSnapshot(buttons_pressed=frozenset({"cross"}))


@pytest.mark.parametrize("evdev", [True, False], ids=["com-evdev", "sem-evdev"])
def test_o_aperto_mais_curto_que_o_tique_chega_a_quem_le_o_estado(leitor, evdev, monkeypatch):
    h, radio = leitor
    h.is_edge = True
    h.state.L4 = h.state.R4 = h.state.L5 = h.state.R5 = False
    for evento in (h.l4_changed, h.r4_changed, h.l5_changed, h.r5_changed):
        evento.available = True
    controle = bp.PyDualSenseController(evdev_reader=_Evdev(evdev))
    controle._ds = h
    h._consumir_report(_relato(radio, 1))
    guardados = {"fn_esquerdo", "fn_direito", "traseira_esquerda", "traseira_direita", "mic_btn"}

    def tique() -> set[str]:
        return set(controle.read_state().buttons_pressed) & guardados

    assert tique() == set()
    for n, (bit, nome) in enumerate(((0x10, "fn_esquerdo"), (0x20, "fn_direito"),
                                     (0x40, "traseira_esquerda"), (0x80, "traseira_direita"),
                                     (0x04, "mic_btn"))):
        h._consumir_lote([_relato(radio, 10 * n + 2), _com_bytes(radio, 10 * n + 3, misc2=bit),
                          _relato(radio, 10 * n + 4)])
        assert tique() == {nome}
        assert tique() == set()
    h._consumir_lote([_com_bytes(radio, 60, misc2=0x30), _com_bytes(radio, 61, misc2=0x20)])
    assert tique() == {"fn_esquerdo", "fn_direito"}
    assert tique() == {"fn_direito"}
    h._consumir_lote([_relato(radio, 62), _com_bytes(radio, 63, misc2=0x10), _relato(radio, 64)])
    h.state = vl.EstadoDoControle()
    assert tique() == set()
    assert controle.botoes_do_edge() == frozenset()
    h._consumir_lote([_relato(radio, 70), _com_bytes(radio, 71, misc2=0x44), _relato(radio, 72)])
    depois = vl.monotonic() + vl.PRAZO_DO_APERTO_S + 1
    monkeypatch.setattr(vl, "monotonic", lambda: depois)
    assert tique() == set()
    assert controle.botoes_do_edge() == frozenset()


@pytest.mark.parametrize("ativa", [True, False], ids=["desktop", "suspensa"])
def test_o_toque_do_edge_do_p1_navega_com_o_laco_parado_e_uma_vez_so(leitor, ativa, monkeypatch):
    from hefesto_dualsense4unix.daemon.subsystems import mouse

    h, radio = leitor
    h.is_edge = True
    h.state.L4 = h.state.R4 = h.state.L5 = h.state.R5 = False
    for evento in (h.l4_changed, h.r4_changed, h.l5_changed, h.r5_changed):
        evento.available = True
    controle = bp.PyDualSenseController(evdev_reader=_Evdev(True))
    controle._ds = h
    monkeypatch.setattr(controle, "is_connected", lambda: True)
    h._consumir_report(_relato(radio, 1))
    daemon = _daemon_do_primario(controle._evdev, None, transporte="bt" if radio else "usb")
    daemon.controller, daemon.config = controle, DaemonConfig()
    retrato = daemon._retrato_da_navegacao = mouse.RetratoDaNavegacao(ativa, False)
    saiu: list[set[str]] = []
    monkeypatch.setattr(mouse, "entregar_a_navegacao", lambda d, e, botoes, *a, **k: saiu.append(
        set(botoes) & {"fn_esquerdo", "fn_direito", "traseira_esquerda", "traseira_direita"}))
    agora = [100.0]
    monkeypatch.setattr(vl, "monotonic", lambda: agora[0])

    def voltas(quantas: int = 2) -> list[set[str]]:
        saiu.clear()
        for _ in range(quantas):
            lc._volta_do_aperto(daemon)
        return saiu

    def toca(n: int, bit: int) -> None:
        h._consumir_lote([_relato(radio, n), _com_bytes(radio, n + 1, misc2=bit), _relato(radio, n + 2)])

    assert voltas() == [set(), set()]
    for n, (bit, nome) in enumerate(((0x10, "fn_esquerdo"), (0x20, "fn_direito"),
                                     (0x40, "traseira_esquerda"), (0x80, "traseira_direita"))):
        toca(20 * n + 2, bit)
        agora[0] += vl.PRAZO_DO_APERTO_S * 4
        assert voltas() == [{nome}, set()], (nome, "solto na parada")
        h._consumir_report(_com_bytes(radio, 20 * n + 6, misc2=bit))
        assert voltas() == [{nome}, {nome}], (nome, "segurado na parada")
        daemon._last_state = controle.read_state()
        h._consumir_report(_relato(radio, 20 * n + 7))
        assert voltas() == [set(), set()], (nome, "o retrato velho prendeu a peça")
        daemon._last_state = controle.read_state()
        toca(20 * n + 8, bit)
        assert voltas() == [{nome}, set()]
        daemon._last_state = controle.read_state()
        assert nome in daemon._last_state.buttons_pressed
        assert voltas() == [set(), set()], (nome, "o laço que voltou tocou de novo")
    lc._largar_a_navegacao(daemon)
    toca(100, 0x10)
    daemon._retrato_da_navegacao = retrato
    assert voltas() == [set(), set()], "o toque dado na pausa virou fantasma"
    toca(110, 0x10)
    monkeypatch.setattr(gp, "a_entrega_acordou", lambda _d: False)
    lc._navegar_no_tique(daemon, controle.read_state(), frozenset(), (0, 0), retrato, None)
    assert voltas() == [set(), set()], "o fio que voltou repetiu o que o tique entregou"


def test_o_toque_sai_do_byte_do_ponto_no_cabo_e_no_radio(leitor):
    h, radio = leitor
    cru = bytearray(_relato(radio, 1))
    base = 1 if radio else 0
    cru[base + 33:base + 41] = bytes([0x03, 1000 & 0xFF, ((500 & 0x0F) << 4) | (1000 >> 8),
                                      500 >> 4, 0x80 | 0x09, 0, 0, 0])
    cru[base + 31], cru[base + 32] = 0x80, 0x00
    if radio:
        cru[-4:] = bt_crc32(bytes(cru[:-4]), seed=BT_INPUT_CRC_SEED).to_bytes(4, "little")
    h._consumir_lote([bytes(cru)])
    um, dois = h.state.trackPadTouch0, h.state.trackPadTouch1
    assert (um.isActive, um.ID, um.X, um.Y) == (True, 3, 1000, 500), (
        f"o primeiro dedo saiu como {vars(um)}")
    assert (dois.isActive, dois.ID) == (False, 9), f"o segundo dedo saiu como {vars(dois)}"
    solto = bytearray(cru)
    solto[base + 33] |= 0x80
    if radio:
        solto[-4:] = bt_crc32(bytes(solto[:-4]), seed=BT_INPUT_CRC_SEED).to_bytes(4, "little")
    assert vl.bordas_do_relato(bytes(solto), radio) != vl.bordas_do_relato(bytes(cru), radio)


CHAVES = ("AA:BB:CC:00:00:01", "AA:BB:CC:00:00:02", "AA:BB:CC:00:00:03", "AA:BB:CC:00:00:04")


UNIQS_E20 = tuple(c.replace(":", "").lower() for c in CHAVES)


AMOSTRAS: dict[str, list[Any]] = {
    "Off": [],
    "Rigid": [5, 200],
    "SimpleRigid": [8],
    "Pulse": [],
    "PulseA": [2, 7, 200],
    "PulseB": [2, 7, 200],
    "Resistance": [3, 8],
    "Bow": [1, 6, 8, 8],
    "Galloping": [1, 6, 3, 5, 20],
    "SemiAutoGun": [2, 6, 8],
    "AutoGun": [3, 8, 20],
    "Machine": [1, 8, 200, 150, 20, 10],
    "Feedback": [2, 8],
    "Weapon": [2, 7, 200],
    "Vibration": [2, 8, 30],
    "SlopeFeedback": [1, 8, 2, 8],
    "MultiPositionFeedback": [0, 1, 2, 3, 4, 5, 6, 7, 8, 8],
    "MultiPositionVibration": [30, 0, 1, 2, 3, 4, 5, 6, 7, 8, 8],
    "Custom": [0x21, 1, 2, 3, 4, 5, 6, 7],
}


@pytest.fixture
def _mesa_sem_registro() -> Iterator[None]:
    registrar_declaracao_da_mesa(None)
    yield
    registrar_declaracao_da_mesa(None)


def _economia(chave: str, ligada: bool) -> dict[str, Any]:
    return {"controles": {chave: {"economia": True if ligada else None}}}


def _declarar(teto: str | None = None, economia: tuple[str, ...] = ()) -> MaquinaConfig:
    maquina = MaquinaConfig(
        orcamento=OrcamentoDeclarado(teto=teto),
        controles={u: ControleDeclarado(economia=True) for u in economia},
    )
    registrar_declaracao_da_mesa(lambda: maquina)
    return maquina


@_com_mesa_sem_registro
def test_todo_modo_de_gatilho_esta_classificado_nos_dois_sentidos():
    classificados = set(FORCAS_DO_GATILHO) | set(MODOS_DE_GATILHO_SEM_FORCA)
    assert sorted(set(PRESET_FACTORIES) - classificados) == []
    assert sorted(classificados - set(PRESET_FACTORIES)) == []
    assert set(AMOSTRAS) == set(PRESET_FACTORIES)


@_com_mesa_sem_registro
@pytest.mark.parametrize("modo", sorted(PRESET_FACTORIES))
def test_o_gatilho_na_economia_mantem_o_efeito_e_gasta_menos(modo):
    antes = TriggerConfig(mode=modo, params=list(AMOSTRAS[modo]))
    depois = gatilho_na_economia(antes)
    assert depois.mode == antes.mode
    efeito_antes = build_from_name(antes.mode, antes.params)
    efeito_depois = build_from_name(depois.mode, depois.params)
    assert efeito_depois.mode == efeito_antes.mode
    forcas = FORCAS_DO_GATILHO.get(modo, ())
    params_antes = list(antes.params)
    params_depois = list(depois.params)
    for i, (a, d) in enumerate(zip(params_antes, params_depois, strict=True)):
        if i in forcas:
            assert (a > 0) == (d > 0)
            assert d <= a
        else:
            assert d == a
    if forcas and any(params_antes[i] > 1 for i in forcas if i < len(params_antes)):
        assert params_depois != params_antes


@_com_mesa_sem_registro
def test_o_gatilho_aninhado_tambem_entra_na_economia():
    antes = TriggerConfig(
        mode="MultiPositionFeedback", params=[[0], [1], [2], [3], [4], [5], [6], [7], [8], [8]]
    )
    depois = gatilho_na_economia(antes)
    pares = zip(antes.params, depois.params, strict=True)
    planos = [(sub_a[0], sub_d[0]) for sub_a, sub_d in pares]
    assert all((a > 0) == (d > 0) and d <= a for a, d in planos)
    assert planos[-1] == (8, 4)
    build_from_name(depois.mode, depois.params)


@_com_mesa_sem_registro
def test_a_luz_fica_mais_fraca_e_nao_apaga():
    assert 0.0 < BRILHO_DA_BARRA_NA_ECONOMIA < 1.0
    do_perfil = LedsConfig(lightbar=(0, 0, 255), lightbar_brightness=1.0,
                           player_led_brightness="forte")
    dele = leds_na_economia(None, do_perfil)
    assert dele is not None
    assert dele.lightbar_brightness == BRILHO_DA_BARRA_NA_ECONOMIA
    assert dele.lightbar_brightness > 0.0
    assert dele.player_led_brightness == "fraco"
    assert "lightbar" not in dele.model_fields_set
    assert "player_leds" not in dele.model_fields_set

    fraca = leds_na_economia(LedsConfig.model_validate({"lightbar_brightness": 0.1}), do_perfil)
    assert fraca is not None and fraca.lightbar_brightness == 0.1
    apagada = leds_na_economia(LedsConfig.model_validate({"lightbar_brightness": 0.0}), do_perfil)
    assert apagada is not None and apagada.lightbar_brightness == 0.0


def _mult(policy: str | None, custom: float | None = None) -> float:
    from hefesto_dualsense4unix.daemon.subsystems.rumble import RUMBLE_POLICY_MULT

    if policy == "custom":
        assert custom is not None
        return custom
    return float(RUMBLE_POLICY_MULT[policy or "balanceado"])


@_com_mesa_sem_registro
@pytest.mark.parametrize("da_peca", [None, "balanceado", "max", "economia", "custom"])
@pytest.mark.parametrize("do_perfil", [None, "economia", "balanceado", "max"])
def test_a_vibracao_tem_teto_e_nao_some(da_peca, do_perfil):
    custom = 0.2 if da_peca == "custom" else None
    do_usuario = (
        None
        if da_peca is None
        else ControllerRumbleOverride(policy=da_peca, custom_mult=custom)
    )
    nova = vibracao_na_economia(do_usuario, do_perfil, mesa=False)
    fator = _controllers_to_rumble_scales(
        {UNIQS_E20[0]: ControllerOverrides(rumble=nova)} if nova is not None else {},
        RumbleConfig(policy=do_perfil),
    ).get(UNIQS_E20[0], 1.0)
    no_motor = _mult(do_perfil) * fator
    economia = _mult("economia")
    antes = _mult(do_perfil) if do_usuario is None else _mult(da_peca, custom)
    assert no_motor > 0.0
    assert no_motor <= economia + 1e-9
    assert no_motor == pytest.approx(min(antes, economia))


@_com_mesa_sem_registro
def test_as_barras_de_motor_sobrevivem_a_economia():
    do_usuario = ControllerRumbleOverride(policy="max", motor_fraco_pct=50)
    nova = vibracao_na_economia(do_usuario, "balanceado")
    assert nova is not None
    assert nova.policy == "economia"
    assert nova.motor_fraco_pct == 50
    assert "motor_forte_pct" not in nova.model_fields_set


@_com_mesa_sem_registro
def test_toda_peca_da_tabela_tem_ponto_de_aplicacao_ou_razao():
    nomes = [p.nome for p in A_ECONOMIA_EM_CADA_PECA]
    assert {"Barra de luz", "Luzes de número", "Vibração", "Gatilhos"} <= set(nomes)
    for peca in A_ECONOMIA_EM_CADA_PECA:
        assert peca.o_que_faz.strip()
        if peca.ponto_de_aplicacao is None:
            continue
        modulo, atributo = peca.ponto_de_aplicacao.split(":")
        assert callable(getattr(importlib.import_module(modulo), atributo))


def _mesa_de_quatro(transporte_do_alvo: str, alvo: int) -> tuple[Any, list[_FakeHandle]]:

    inst = PyDualSenseController(evdev_reader=_null_evdev())
    transportes = ["USB", "BT", "USB", "BT"]
    transportes[alvo] = transporte_do_alvo
    handles = [_FakeHandle(transport_name=t) for t in transportes]
    inst._handles = dict(zip(CHAVES, handles, strict=True))
    inst._primary_key = CHAVES[0]
    return inst, handles


def _perfil_e20(controllers: dict[str, ControllerOverrides] | None = None) -> Profile:
    return Profile(
        name="economia",
        match=MatchAny(),
        leds=LedsConfig(lightbar=(0, 0, 255), lightbar_brightness=1.0),
        rumble=RumbleConfig(policy="balanceado"),
        triggers=TriggersConfig(left=TriggerConfig(mode="Rigid", params=[5, 200]),
                                right=TriggerConfig(mode="Rigid", params=[5, 200])),
        controllers=controllers or {},
    )


def _o_que_cada_um_recebe(
    inst: Any, handles: list[_FakeHandle], perfil: Profile
) -> list[tuple[Any, ...]]:

    from hefesto_dualsense4unix.daemon.subsystems.rumble import escrever_com_a_forca

    ProfileManager(controller=inst).apply(perfil)
    daemon = SimpleNamespace(controller=inst, config=DaemonConfig(), store=None)
    escrever_com_a_forca(daemon, None, 200, 200, agora=0.0)
    return [
        (h.light.colors[-1], h.triggerL.mode, list(h.triggerL.forces),
         list(h.triggerR.forces), h.left_motor[-1], h.right_motor[-1])
        for h in handles
    ]


def _gatilhos_no_aparelho(
    perfil: Profile, transporte: str, alvo: int
) -> list[tuple[Any, list[int], Any, list[int]]]:
    inst, handles = _mesa_de_quatro(transporte, alvo)
    ProfileManager(controller=inst).apply(perfil)
    return [
        (h.triggerL.mode, list(h.triggerL.forces), h.triggerR.mode, list(h.triggerR.forces))
        for h in handles
    ]


def _perfil_com_gatilho(gatilho: TriggerConfig) -> Profile:
    perfil = _perfil_e20()
    return perfil.model_copy(
        update={"triggers": TriggersConfig(left=gatilho, right=gatilho.model_copy())}
    )


@_com_mesa_sem_registro
@pytest.mark.parametrize("transporte", ["USB", "BT"])
@pytest.mark.parametrize("alvo", [0, 1, 2, 3], ids=["P1", "P2", "P3", "P4"])
def test_so_o_controle_que_ligou_gasta_menos_e_continua_com_tudo(alvo, transporte):
    inst, handles = _mesa_de_quatro(transporte, alvo)
    sem = _o_que_cada_um_recebe(inst, handles, _perfil_e20())
    gatilhos = _perfil_e20().triggers
    oraculo = _gatilhos_no_aparelho(
        _perfil_e20().model_copy(update={"triggers": TriggersConfig(
            left=gatilho_na_economia(gatilhos.left),
            right=gatilho_na_economia(gatilhos.right),
        )}),
        transporte, alvo,
    )
    _declarar(economia=(UNIQS_E20[alvo],))
    inst, handles = _mesa_de_quatro(transporte, alvo)
    com = _o_que_cada_um_recebe(inst, handles, _perfil_e20())
    for i in range(4):
        if i != alvo:
            assert com[i] == sem[i]
    cor_sem, modo_sem, l_sem, r_sem, forte_sem, fraco_sem = sem[alvo]
    cor_com, modo_com, l_com, r_com, forte_com, fraco_com = com[alvo]
    assert 0 < max(cor_com) < max(cor_sem)
    assert [c > 0 for c in cor_com] == [c > 0 for c in cor_sem]
    assert modo_com == modo_sem
    assert l_com != l_sem and r_com != r_sem
    assert (modo_com, l_com, r_com) == (
        oraculo[alvo][0], oraculo[alvo][1], oraculo[alvo][3]
    )
    assert 0 < forte_com < forte_sem and 0 < fraco_com < fraco_sem
    assert forte_com == round(forte_sem * _mult("economia"))


@_com_mesa_sem_registro
@pytest.mark.parametrize("modo", sorted(PRESET_FACTORIES))
def test_o_aparelho_recebe_o_gatilho_da_economia_em_todo_modo(modo):
    alvo, transporte = 2, "BT"
    lado = TriggerConfig(mode=modo, params=list(AMOSTRAS[modo]))
    perfil = _perfil_com_gatilho(lado)
    sem = _gatilhos_no_aparelho(perfil, transporte, alvo)
    esperado = _gatilhos_no_aparelho(
        _perfil_com_gatilho(gatilho_na_economia(lado)), transporte, alvo
    )
    _declarar(economia=(UNIQS_E20[alvo],))
    com = _gatilhos_no_aparelho(perfil, transporte, alvo)
    for i in range(4):
        if i != alvo:
            assert com[i] == sem[i]
    assert com[alvo] == esperado[alvo]
    if modo in MODOS_DE_GATILHO_SEM_FORCA:
        assert com[alvo] == sem[alvo]


@_com_mesa_sem_registro
@pytest.mark.parametrize("modo", sorted(PRESET_FACTORIES))
def test_a_mesa_em_bateria_longa_leva_o_gatilho_da_economia_aos_quatro(modo):
    lado = TriggerConfig(mode=modo, params=list(AMOSTRAS[modo]))
    esperado = _gatilhos_no_aparelho(
        _perfil_com_gatilho(gatilho_na_economia(lado)), "BT", 1
    )
    _declarar(teto="economia")
    com = _gatilhos_no_aparelho(_perfil_com_gatilho(lado), "BT", 1)
    assert com == esperado


@_com_mesa_sem_registro
@pytest.mark.parametrize("transporte", ["USB", "BT"])
@pytest.mark.parametrize("alvo", [0, 1, 2, 3], ids=["P1", "P2", "P3", "P4"])
def test_desligar_a_economia_devolve_o_aparelho_ao_de_antes(alvo, transporte):
    inst, handles = _mesa_de_quatro(transporte, alvo)
    sem = _o_que_cada_um_recebe(inst, handles, _perfil_e20())
    _declarar(economia=(UNIQS_E20[alvo],))
    com = _o_que_cada_um_recebe(inst, handles, _perfil_e20())
    assert com[alvo] != sem[alvo]
    _declarar()
    depois = _o_que_cada_um_recebe(inst, handles, _perfil_e20())
    assert depois == sem


@_com_mesa_sem_registro
def test_as_luzes_de_numero_do_controle_vao_ao_fraco():
    perfil = _perfil_e20()
    perfil = perfil.model_copy(
        update={"leds": perfil.leds.model_copy(update={"player_led_brightness": "forte"})}
    )
    vista = _perfil_na_economia(perfil, mesa=False, em_economia=frozenset({UNIQS_E20[1]}))
    specs = _controllers_to_specs(vista.controllers, vista.leds)
    from hefesto_dualsense4unix.core.led_control import degrau_do_brilho_das_luzes

    assert specs[UNIQS_E20[1]].player_led_brightness == degrau_do_brilho_das_luzes("fraco")
    assert UNIQS_E20[0] not in specs


@_com_mesa_sem_registro
def test_a_regra_entre_a_mesa_e_o_controle():
    assert economia_vale(None, False) is False
    assert economia_vale(False, False) is False
    assert economia_vale(True, False) is True
    assert economia_vale(None, True) is True
    assert economia_vale(False, True) is True


@_com_mesa_sem_registro
def test_a_mesa_em_bateria_longa_liga_a_economia_em_todos():
    inst, handles = _mesa_de_quatro("BT", 1)
    sem = _o_que_cada_um_recebe(inst, handles, _perfil_e20())
    _declarar(teto="economia")
    inst, handles = _mesa_de_quatro("BT", 1)
    com = _o_que_cada_um_recebe(inst, handles, _perfil_e20())
    for i in range(4):
        assert 0 < max(com[i][0]) < max(sem[i][0])
        assert com[i][1] == sem[i][1]
        assert com[i][2] != sem[i][2]
        assert com[i][4] == sem[i][4]


@_com_mesa_sem_registro
def test_sob_a_mesa_a_peca_nao_fura_o_teto_nem_corta_duas_vezes():
    perfil = _perfil_e20({
        UNIQS_E20[0]: ControllerOverrides(rumble=ControllerRumbleOverride(policy="max")),
        UNIQS_E20[1]: ControllerOverrides(rumble=ControllerRumbleOverride(policy="economia")),
    })
    vista = _controllers_na_economia(
        perfil.controllers, perfil, mesa=True, em_economia=frozenset({UNIQS_E20[2]})
    )
    escalas = _controllers_to_rumble_scales(vista, perfil.rumble)
    assert escalas.get(UNIQS_E20[0], 1.0) == 1.0
    assert escalas[UNIQS_E20[1]] == pytest.approx(_mult("economia"))
    assert UNIQS_E20[2] not in escalas


@_com_mesa_sem_registro
def test_perfil_sem_economia_sai_identico():
    perfil = _perfil_e20({UNIQS_E20[0]: ControllerOverrides(rumble=ControllerRumbleOverride(policy="max"))})
    assert _perfil_na_economia(perfil, mesa=False) is perfil


@_com_mesa_sem_registro
def test_fonte_da_mesa_que_levanta_nao_derruba_a_ativacao():
    def quebra() -> str:
        raise OSError("maquina.json ilegível")

    registrar_declaracao_da_mesa(quebra)
    assert schema.economia_da_mesa() is False
    assert controles_em_economia() == frozenset()
    _declarar(teto="balanceado")
    assert schema.economia_da_mesa() is False
    _declarar(teto="economia", economia=(UNIQS_E20[2],))
    assert schema.economia_da_mesa() is True
    assert controles_em_economia() == frozenset({UNIQS_E20[2]})


@_com_mesa_sem_registro
def test_a_economia_do_controle_atravessa_a_troca_de_perfil():
    _declarar(economia=(UNIQS_E20[1],))
    outro = Profile(name="um_jogo", match=MatchAny(),
                    leds=LedsConfig(lightbar=(255, 0, 0), lightbar_brightness=1.0))
    for perfil in (_perfil_e20(), outro):
        inst, handles = _mesa_de_quatro("BT", 1)
        recebido = _o_que_cada_um_recebe(inst, handles, perfil)
        assert max(recebido[1][0]) < max(recebido[0][0])
        assert recebido[1][4] < recebido[0][4]


@_com_mesa_sem_registro
def test_o_escritor_liga_desliga_e_nao_apaga_o_resto_do_controle():
    disco = MaquinaConfig(
        controles={UNIQS_E20[1]: ControleDeclarado(microfone=False, cor="Cobalt Blue")}
    ).model_dump()
    ligado = fundir_declaracao(disco, _economia(UNIQS_E20[1], True))
    maquina = MaquinaConfig.model_validate(ligado)
    assert maquina.controles[UNIQS_E20[1]].economia is True
    assert maquina.controles[UNIQS_E20[1]].microfone is False
    assert maquina.controles[UNIQS_E20[1]].cor == "Cobalt Blue"
    registrar_declaracao_da_mesa(lambda: maquina)
    assert controles_em_economia() == frozenset({UNIQS_E20[1]})

    desligado = MaquinaConfig.model_validate(
        fundir_declaracao(ligado, _economia(UNIQS_E20[1], False))
    )
    assert desligado.controles[UNIQS_E20[1]].economia is None
    assert desligado.controles[UNIQS_E20[1]].microfone is False
    registrar_declaracao_da_mesa(lambda: desligado)
    assert controles_em_economia() == frozenset()


@_com_mesa_sem_registro
def test_a_economia_atravessa_o_disco():
    import pwd


    config_real = Path(pwd.getpwuid(os.getuid()).pw_dir) / ".config"
    assert not maquina_mod.caminho_da_maquina().is_relative_to(config_real)
    resultado = maquina_mod.gravar_maquina_com_descartes(
        _economia(UNIQS_E20[3], True)
    )
    assert resultado.gravou
    lida = maquina_mod.carregar_maquina()
    registrar_declaracao_da_mesa(lambda: lida)
    assert controles_em_economia() == frozenset({UNIQS_E20[3]})


@pytest.mark.asyncio
async def test_o_daemon_registra_a_declaracao_no_boot_e_solta_ao_parar(monkeypatch):


    monkeypatch.setattr(
        "hefesto_dualsense4unix.utils.session.load_paused_state", lambda: False
    )
    maquina_mod.gravar_maquina_com_descartes({
        "orcamento": {"teto": "economia"},
        "controles": {UNIQS_E20[1]: {"economia": True}},
    })
    estado = ControllerState(
        battery_pct=80, l2_raw=0, r2_raw=0, connected=True,
        transport="usb", buttons_pressed=frozenset(),
    )
    store = StateStore()
    daemon = Daemon(
        controller=FakeController(transport="usb", states=[estado]),
        bus=EventBus(), store=store,
        config=DaemonConfig(
            poll_hz=200, ipc_enabled=False, udp_enabled=False,
            autoswitch_enabled=False, mouse_emulation_enabled=False,
            keyboard_emulation_enabled=False, ps_button_action="none",
            mic_button_toggles_system=False,
        ),
    )
    tarefa = asyncio.create_task(daemon.run())
    for _ in range(500):
        if store.counter("poll.tick") >= 1:
            break
        await asyncio.sleep(0.01)
    durante = (schema.economia_da_mesa(), controles_em_economia())
    daemon.stop()
    await tarefa
    depois = (schema.economia_da_mesa(), controles_em_economia())
    assert durante == (True, frozenset({UNIQS_E20[1]}))
    assert depois == (False, frozenset())


@_com_mesa_sem_registro
def test_o_daemon_reaplica_o_perfil_so_quando_a_economia_muda(monkeypatch):

    daemon = Daemon(
        controller=FakeController(transport="usb", states=[]),
        bus=EventBus(), store=StateStore(), config=DaemonConfig(),
    )
    chamadas: list[int] = []
    monkeypatch.setattr(daemon, "_reapply_last_profile", lambda: chamadas.append(1))

    antes = MaquinaConfig()
    daemon._maquina = MaquinaConfig(controles={UNIQS_E20[1]: ControleDeclarado(economia=True)})
    assert daemon.reaplicar_se_a_economia_mudou(antes) is True
    assert chamadas == [1]

    mesma = daemon._maquina
    daemon._maquina = mesma.model_copy(
        update={"controles": {UNIQS_E20[1]: ControleDeclarado(economia=True, cor="Cobalt Blue")}}
    )
    assert daemon.reaplicar_se_a_economia_mudou(mesma) is False
    assert chamadas == [1]

    daemon._maquina = MaquinaConfig(orcamento=OrcamentoDeclarado(teto="economia"))
    daemon._native_mode = True
    assert daemon.reaplicar_se_a_economia_mudou(antes) is False
    assert chamadas == [1]


CABO_1 = "AA:BB:CC:00:00:01"


CABO_2 = "AA:BB:CC:00:00:02"


RADIO_1 = "AA:BB:CC:00:00:03"


RADIO_2 = "AA:BB:CC:00:00:04"


INTRUSO = "AA:BB:CC:00:00:09"


_NOS = {
    CABO_1: "/dev/hidraw3",
    CABO_2: "/dev/hidraw4",
    RADIO_1: "/dev/hidraw5",
    RADIO_2: "/dev/hidraw6",
}


_NO_RADIO = (RADIO_1, RADIO_2)


def _pagina_de(ocupante: str, report_id: int, tamanho: int) -> bytes:
    if ocupante in _NO_RADIO:
        corpo = bytes([report_id]) + (ocupante.encode() * tamanho)[: tamanho - 5]
        crc = bt_crc32(corpo, seed=BT_FEATURE_CRC_SEED)
        return corpo + crc.to_bytes(4, "little")
    return bytes([report_id]) + (ocupante.encode() * tamanho)[: tamanho - 1]


class _Mundo:
    def __init__(self, no: str) -> None:
        self.no = os.path.realpath(no)
        self.ocupante: dict[str, str] = dict(((no, uniq) for uniq, no in _NOS.items()))
        self._do_fd: dict[int, str] = {}
        self.escritas: list[tuple[str, bytes]] = []
        self.aberturas: list[str] = []
        self.antes_de_abrir: Callable[[str], None] | None = None
        self.kernel_sem_uniq = False

    def trocar(self, uniq_que_sai: str, por: str = INTRUSO) -> None:
        self.ocupante[_NOS[uniq_que_sai]] = por

    def abrir(self, caminho: str) -> int:
        if self.antes_de_abrir is not None:
            self.antes_de_abrir(caminho)
        fd = os.open(self.no, os.O_RDONLY)
        self._do_fd[fd] = self.ocupante[caminho]
        self.aberturas.append(caminho)
        return fd

    def ioctl(self, fd: int, pedido: int, buf: Any, mutavel: bool = False) -> int:
        ocupante = self._do_fd[fd]
        numero, direcao = pedido & 0xFF, pedido >> 30
        if numero == 0x08 and direcao == 2:
            if self.kernel_sem_uniq:
                raise OSError(errno.ENOTTY, "Inappropriate ioctl for device")
            nome = ocupante.lower().encode() + b"\0"
            buf[: len(nome)] = nome
            return len(nome)
        if numero == 0x06:
            self.escritas.append((ocupante, bytes(buf)))
            return len(buf)
        if numero == 0x07:
            buf[:] = _pagina_de(ocupante, buf[0], len(buf))
            return len(buf)
        raise AssertionError(f"ioctl inesperado: {pedido:#x}")


class _HandleE21:
    def __init__(self, path: bytes, *, radio: bool) -> None:
        self._pinned_path = path
        self.conType = SimpleNamespace(name="BT" if radio else "USB")


@pytest.fixture()
def mundo(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> _Mundo:
    no = tmp_path / "no-do-kernel"
    no.touch()
    dubl = _Mundo(str(no))
    monkeypatch.setattr(fcntl, "ioctl", dubl.ioctl)
    return dubl


def _mesa_e21(mundo: _Mundo, ordem: tuple[str, ...] = (CABO_1, CABO_2, RADIO_1, RADIO_2)) -> Any:

    reader = EvdevReader(device_path=None)
    reader._device_path = None
    inst = PyDualSenseController(evdev_reader=reader)
    inst._handles = {
        key: _HandleE21(_NOS[key].encode(), radio=key in _NO_RADIO) for key in ordem
    }
    inst._primary_key = ordem[0]
    inst.set_feature_opener(mundo.abrir)
    return inst


def _calibracao(inst: Any, key: str) -> bytes | None:
    return inst.read_calibration(_uniq(key))


@pytest.mark.parametrize("ordem", list(itertools.permutations((CABO_1, CABO_2, RADIO_1, RADIO_2))))
def test_sem_troca_de_numero_cada_controle_recebe_so_o_dele(mundo, ordem):
    inst = _mesa_e21(mundo, ordem)

    for key in _NO_RADIO:
        assert inst.desligar_o_controle(_uniq(key)) is True
    for key in _NOS:
        assert _calibracao(inst, key) == _pagina_de(key, 0x05, 41), f"movimento.imu.calibracao {key}"

    assert sorted(ocupante for ocupante, _ in mundo.escritas) == sorted(_NO_RADIO)


@pytest.mark.parametrize("que_sai", _NO_RADIO)
def test_o_desligar_nao_escreve_no_no_herdado_por_outro_controle(mundo, que_sai):
    inst = _mesa_e21(mundo)
    mundo.trocar(que_sai)

    assert inst.desligar_o_controle(_uniq(que_sai)) is False

    assert mundo.escritas == [], (
        f"o SET_FEATURE do desligar saiu para o nó herdado: {mundo.escritas}"
    )
    outro = next(k for k in _NO_RADIO if k != que_sai)
    assert inst.desligar_o_controle(_uniq(outro)) is True
    assert [ocupante for ocupante, _ in mundo.escritas] == [outro]


@pytest.mark.parametrize("que_sai", list(_NOS))
def test_a_troca_entre_a_copia_do_caminho_e_a_abertura_tambem_nao_alcanca(mundo, que_sai):
    inst = _mesa_e21(mundo)
    caminho = _NOS[que_sai]

    def _troca(aberto: str) -> None:
        if aberto == caminho:
            mundo.ocupante[caminho] = INTRUSO

    mundo.antes_de_abrir = _troca

    if que_sai in _NO_RADIO:
        assert inst.desligar_o_controle(_uniq(que_sai)) is False
        assert mundo.escritas == []
    leitura = _calibracao(inst, que_sai)
    assert leitura is None


def test_a_leitura_do_firmware_nao_devolve_a_versao_do_outro(mundo):
    inst = _mesa_e21(mundo)
    mundo.trocar(CABO_2)

    assert inst.read_update_version(_uniq(CABO_2)) is None
    assert inst.read_update_version(_uniq(CABO_1)) is not None


def test_o_diario_diz_o_motivo_da_recusa(mundo):
    inst = _mesa_e21(mundo)
    mundo.trocar(RADIO_1)
    mundo.trocar(CABO_1)

    with capture_logs() as registros:
        inst.desligar_o_controle(_uniq(RADIO_1))
        _calibracao(inst, CABO_1)

    eventos = {(r["event"], r.get("motivo")) for r in registros}
    assert ("controle_desligar_recusado", "no_de_outro_controle") in eventos
    assert "calibration_no_de_outro_controle" in {r["event"] for r in registros}
    assert INTRUSO.lower() not in str(registros).lower()


def _uevent_do_no(raiz: Path, no: str, uniq: str | None) -> None:
    pasta = raiz / no / "device"
    pasta.mkdir(parents=True)
    linhas = ["DRIVER=playstation", "HID_ID=0005:0000054C:00000CE6"]
    if uniq is not None:
        linhas.append(f"HID_UNIQ={uniq.lower()}")
    (pasta / "uevent").write_text("\n".join(linhas) + "\n", encoding="utf-8")


def test_kernel_sem_o_ioctl_do_endereco_confere_pelo_uevent_do_no(mundo, monkeypatch, tmp_path):
    mundo.kernel_sem_uniq = True
    monkeypatch.setattr(backend_mod, "RAIZ_CLASS_HIDRAW", str(tmp_path))
    _uevent_do_no(tmp_path, "hidraw5", RADIO_1)
    _uevent_do_no(tmp_path, "hidraw6", INTRUSO)
    inst = _mesa_e21(mundo)

    assert inst.desligar_o_controle(_uniq(RADIO_1)) is True
    assert inst.desligar_o_controle(_uniq(RADIO_2)) is False
    assert [ocupante for ocupante, _ in mundo.escritas] == [RADIO_1]


def test_sem_endereco_legivel_nenhum_dos_dois_alcanca_o_no(mundo, monkeypatch, tmp_path):
    mundo.kernel_sem_uniq = True
    monkeypatch.setattr(backend_mod, "RAIZ_CLASS_HIDRAW", str(tmp_path))
    inst = _mesa_e21(mundo)

    assert inst.desligar_o_controle(_uniq(RADIO_1)) is False
    assert mundo.escritas == []
    assert _calibracao(inst, CABO_1) is None


def _alvo_do_fd(fd: str) -> str:
    try:
        return os.readlink(f"/proc/self/fd/{fd}")
    except OSError:
        return ""


def test_o_fd_da_abertura_recusada_nao_vaza(mundo):
    inst = _mesa_e21(mundo)
    mundo.trocar(RADIO_1)

    for _ in range(20):
        inst.desligar_o_controle(_uniq(RADIO_1))
        _calibracao(inst, RADIO_1)

    assert mundo.aberturas
    assert mundo.no not in {_alvo_do_fd(fd) for fd in os.listdir("/proc/self/fd")}


P1_E22 = "aa:bb:cc:00:00:01"


P2_E22 = "aa:bb:cc:00:00:02"


NUMERO = (False, False, True, False, False)


@dataclass
class _RelogioE22:
    agora: float = 100.0

    def __call__(self) -> float:
        return self.agora


@dataclass
class _Gestos:
    opcoes: Opcoes | None
    ditos: list[tuple[str | None, str, float]] = field(default_factory=list)
    relogio: _RelogioE22 = field(default_factory=_RelogioE22)

    def __post_init__(self) -> None:
        self.maquina = GestosDosAcessorios(
            valem=lambda _de: self.opcoes, emitir=self._emitir, relogio=self.relogio)
        self.ouvintes: list[Any] = []

    def _emitir(self, de: str | None, gesto: str, valor: float) -> None:
        self.ditos.append((de, gesto, valor))
        for ouvir in self.ouvintes:
            ouvir(de, gesto, valor)

    def ler(self, botoes: set[str], gatilhos: tuple[int, int] = (0, 0), de: str = P1_E22) -> None:
        self.maquina.avaliar(botoes, gatilhos, now=self.relogio.agora, de=de)

    def andar(self, s: float) -> None:
        self.relogio.agora = round(self.relogio.agora + s, 6)


@pytest.mark.usefixtures("_sem_a_maquina")
def test_o_acelerador_segurado_zera_quando_o_controle_sai():
    g = _Gestos(Opcoes(acelerador=True))
    g.ler({"ps"}, (0, 0))
    g.andar(0.05)
    g.ler({"ps", "r2_btn"}, (0, 255))
    assert (P1_E22, "nivel_ao_vivo", 1.0) in g.ditos
    g.maquina.soltar_quem_saiu([P2_E22])
    assert g.ditos[-1] == (P1_E22, "nivel_ao_vivo", 0.0)


@pytest.mark.usefixtures("_sem_a_maquina")
def test_o_lado_unico_segurado_desce_quando_os_gestos_deixam_de_valer():
    g = _Gestos(Opcoes(lado_unico=True))
    g.ler({"ps"})
    g.andar(0.05)
    g.ler({"ps", "r1"})
    g.opcoes = None
    g.andar(0.05)
    g.ler({"ps", "r1"})
    assert g.ditos[-1] == (P1_E22, "desce", 1)


def _volta_ligada_aos_gestos(g: _Gestos) -> tuple[VoltaDosAcessorios, list[Any]]:
    escritas: list[Any] = []
    volta = VoltaDosAcessorios(Ligacoes(
        motores=lambda *_a: None,
        ler_luzinhas=lambda _u: (NUMERO, 1),
        luzinhas=lambda uniq, acesas, degrau: escritas.append((uniq, acesas, degrau)),
        barra=lambda *_a: None,
        soltar_barra=lambda _u: None,
        pode_falar=lambda _u: True,
        o_jogo_pinta=lambda _u: False,
        estilo=lambda: None,
    ))
    volta.ao_estado({"ligado": True, "nivel": 3, "ajustes": {}}, g.relogio.agora)
    g.ouvintes.append(lambda de, gesto, valor: volta.ao_gesto(
        {"uniq": de, "gesto": gesto, "valor": valor}, g.relogio.agora))
    return volta, escritas


@pytest.mark.usefixtures("_sem_a_maquina")
@pytest.mark.parametrize("como", ["sem_aparelhos", "o_controle_saiu", "o_prazo_venceu"])
def test_a_camada_que_cala_fecha_o_medidor_das_luzinhas(como):
    g = _Gestos(Opcoes(camada=True, camada_s=1.0))
    volta, escritas = _volta_ligada_aos_gestos(g)
    g.ler({"ps"})
    g.andar(0.05)
    g.ler(set())
    g.andar(0.05)
    g.ler({"ps"})
    assert (P1_E22, "camada", 1) in g.ditos and g.maquina.camada_ligada(P1_E22)
    g.andar(0.05)
    g.ler(set())
    if como == "sem_aparelhos":
        g.opcoes = None
        g.ler(set())
    elif como == "o_controle_saiu":
        g.maquina.soltar_quem_saiu([])
    else:
        g.andar(1.5)
        g.ler(set())
    assert g.ditos[-1] == (P1_E22, "camada", 0)
    fim = g.relogio.agora + JANELA_DO_MEDIDOR_S + 0.1
    while g.relogio.agora < fim:
        g.andar(0.05)
        volta.tique(g.relogio.agora)
    assert P1_E22 not in volta._medidores
    assert escritas[-1] == (P1_E22, NUMERO, 1)


class _Aparelho:
    def __init__(self) -> None:
        self.gestos: list[str] = []

    def read_one(self) -> None:
        return None

    def grab(self) -> None:
        self.gestos.append("grab")

    def ungrab(self) -> None:
        self.gestos.append("ungrab")
        self.fio = threading.current_thread()

    def close(self) -> None: ...


class _Mudo(EvdevReader):
    ...


@pytest.fixture
def _sem_a_maquina(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(co.CoopManager, "sync", lambda self: None)
    monkeypatch.setattr(co.CoopManager, "_recolher_os_cedidos", lambda self: None)
    monkeypatch.setattr(co.CoopManager, "_promote_pending", lambda self: None)
    monkeypatch.setattr(lc, "reconciliar_as_mascaras", lambda daemon: None)
    monkeypatch.setattr(gp, "_reconciliar_launch", lambda d: None)
    monkeypatch.setattr(gp, "_avisar_troca_de_modo", lambda d: None)
    monkeypatch.setattr(lc, "INPUT_GRACE_SEC", 0.0)
    monkeypatch.setattr(lc, "RELOGIOS_LENTOS", ())
    monkeypatch.setattr(gp, "o_pad_da_peca_muda_repousa", lambda _d, _l: True)
    monkeypatch.setattr(co, "o_pad_da_peca_muda_repousa", lambda _d, _l: True)
    yield


class _LacoComOControleMudo:
    def __init__(self, voltas: int) -> None:
        estado = ControllerState(
            battery_pct=80, l2_raw=0, r2_raw=0, connected=True, transport="bt")
        self.config = SimpleNamespace(poll_hz=60)
        self.controller: Any = SimpleNamespace(
            is_connected=lambda: True, read_state=lambda: estado)
        self.store = StateStore()
        self.bus = SimpleNamespace(publish=lambda *_a, **_k: None)
        self._stop_event: asyncio.Event | None = None
        self._input_ready_at = 0.0
        self._coop_adiantado = False
        self._external_tick_task: Any = None
        self._steam_jogo_task: Any = None
        self._game_signal_task: Any = None
        self._last_state: Any = None
        self._gamepad_device: Any = SimpleNamespace(
            forward_analog=lambda **_k: None, forward_buttons=lambda _b: None)
        self._mouse_device: Any = None
        self._keyboard_device: Any = None
        self._touchpad_reader: Any = None
        self._hotkey_manager: Any = None
        self._motion_reader: Any = _Mudo(device_path=Path("/nao/existe/p1"))
        self._paused = False
        self._native_mode = False
        self._emulation_suppressed = False
        self._emu_calada_motivo: Any = None
        self._janela_de_jogo_em_foco = lambda: False
        gerente = co.CoopManager.__new__(co.CoopManager)
        gerente._players = {P2_E22: co._SecondaryPlayer(
            identity=P2_E22, evdev_path="/dev/input/event-do-p2",
            reader=_Mudo(device_path=Path("/nao/existe/p2")), player_index=2,
            vpad=self._gamepad_device)}
        gerente._daemon = self  # type: ignore[assignment]
        self._coop_manager = gerente
        self.aparelho = _Aparelho()
        self._maquina = SimpleNamespace(acionadores={
            "pedal": SimpleNamespace(teclas={"30": "cross"}, controle=P1_E22)})
        ponte = gp.PonteDosAcionadores(relogio=lambda: 0.0)
        ponte._abertos["pedal"] = gp._AcionadorAberto("/dev/input/event-do-pedal",
                                                     self.aparelho, preso=True)
        ponte._procurou_em = 0.0
        self._ponte_dos_acionadores = ponte
        self.ponte = ponte
        self._poll_loop = Daemon._poll_loop.__get__(self)
        self._dispatch_gamepad_emulation = MethodType(Daemon._dispatch_gamepad_emulation, self)
        self._restantes = voltas

    def _is_stopping(self) -> bool:
        self._restantes -= 1
        return self._restantes < 0

    async def _run_blocking(self, fn: Any, *args: Any) -> Any:
        return fn(*args)

    async def _run_tick_blocking(self, fn: Any, *args: Any) -> Any:
        return fn(*args)

    def _evdev_buttons_once(self) -> frozenset[str]:
        return frozenset()

    def _sync_identity_registry(self) -> None: ...
    def _seguir_a_carta(self) -> None: ...
    def aplicar_gamepad_para_multiplos_controles(self) -> None: ...
    def _amostrar_bateria(self, _agora: float) -> None: ...
    def _schedule_external_tick(self) -> None: ...
    def _schedule_steam_jogo_tick(self) -> None: ...
    def _reconciliar_exposicao_do_modo_nativo(self, **_k: object) -> None: ...
    def _drenar_modo_pendente(self) -> None: ...
    async def _sync_game_signal(self) -> None: ...
    def _reassert_rumble(self, _agora: float) -> None: ...
    def _jogo_no_controle_do_desktop(self) -> None:
        return None

    def _calar_emulacao_de_desktop(self, *_a: Any) -> None: ...
    def _liberar_emulacao_de_desktop(self, *_a: Any) -> None: ...
    def _prime_keyboard_emulation(self, *_a: Any) -> None: ...
    def _dispatch_keyboard_emulation(self, *_a: Any) -> None: ...
    def _dispatch_mouse_emulation(self, *_a: Any) -> None: ...

    async def rodar(self) -> None:
        self._stop_event = asyncio.Event()
        await self._poll_loop()


@pytest.mark.usefixtures("_sem_a_maquina")
def test_o_acionador_preso_se_solta_com_o_controle_mudo_quando_o_foco_sai():
    daemon = _LacoComOControleMudo(voltas=1)
    asyncio.run(daemon.rodar())
    assert daemon.aparelho.gestos == ["ungrab"]
    assert daemon.aparelho.fio is not threading.main_thread()
    assert daemon.ponte._abertos["pedal"].preso is False


P1_E23, P2_E23, P3, P4 = (f"aa:bb:cc:00:00:0{n}" for n in range(1, 5))


X = ecodes.BTN_SOUTH


REPIQUE = Filtro(repique_s=0.120)


MINIMO = Filtro(aperto_minimo_s=0.050)


class _MesaE23:
    def __init__(self, filtros: dict[str, Filtro]) -> None:
        self.agora = 1000.0
        self.relogio_do_foco = 0.0
        self.leitores = {
            u: EvdevReader(device_path=Path(f"/nao/existe/event-{u[-1]}"))
            for u in (P1_E23, P2_E23, P3, P4)}
        self.store = SimpleNamespace()
        filtro_de_botao.definir_ativo(self.store, None, filtros)
        self.interna = NavegacaoInterna(
            ligada=True, relogio=lambda: self.relogio_do_foco,
            relogio_das_bordas=lambda: self.agora)
        hub = SensorHub(auto_manutencao=False)
        hub._gamepad.update({P2_E23: self.leitores[P2_E23], P4: self.leitores[P4]})
        self.servidor = IpcHandlersMixin()
        self.servidor.controller = SimpleNamespace(
            _evdev=self.leitores[P1_E23],
            describe_controllers=lambda: [
                {"uniq": P1_E23, "connected": True, "is_primary": True, "transport": "usb"},
                {"uniq": P2_E23, "connected": True, "transport": "bt"},
                {"uniq": P3, "connected": True, "transport": "bt"},
                {"uniq": P4, "connected": True, "transport": "usb"}])
        self.servidor.daemon = SimpleNamespace(
            _navegacao_interna=self.interna, store=self.store,
            _coop_manager=SimpleNamespace(
                live_snapshots=lambda: {P3: self.leitores[P3].snapshot()}))
        self.servidor._sensor_hub = hub
        self.foco()

    def foco(self) -> dict[str, dict[str, int]]:
        resposta = asyncio.run(self.servidor._handle_navegacao_foco({"ativa": True}))
        toques: dict[str, dict[str, int]] = resposta["toques"]
        return toques

    def botao(self, uniq: str, apertou: bool, depois_de_ms: float = 0.0, codigo: int = X) -> None:
        self.agora += depois_de_ms / 1000.0
        self.leitores[uniq]._handle_event(
            SimpleNamespace(type=ecodes.EV_KEY, code=codigo, value=int(apertou),
                            sec=int(self.agora), usec=round((self.agora % 1) * 1e6)), ecodes)

    def repica(self, uniq: str) -> None:
        self.botao(uniq, True, 200)
        self.botao(uniq, False, 20)
        self.botao(uniq, True, 60)
        self.botao(uniq, False, 20)


def test_o_x_que_repica_conta_um_onde_ha_filtro_e_dois_onde_nao_ha():
    mesa = _MesaE23({P2_E23: REPIQUE, P3: REPIQUE})
    for uniq in (P1_E23, P2_E23, P3, P4):
        mesa.repica(uniq)
    toques = mesa.foco()
    assert {u: toques[u]["x"] for u in (P1_E23, P2_E23, P3, P4)} == {P1_E23: 2, P2_E23: 1, P3: 1, P4: 2}
    assert all(leitor.snapshot().apertos["cross"] == 2 for leitor in mesa.leitores.values())


def test_o_repique_vale_tambem_entre_dois_tiques_da_janela():
    mesa = _MesaE23({P2_E23: REPIQUE})
    mesa.botao(P2_E23, True, 200)
    mesa.botao(P2_E23, False, 20)
    assert mesa.foco()[P2_E23]["x"] == 1
    mesa.botao(P2_E23, True, 60)
    mesa.botao(P2_E23, False, 20)
    assert mesa.foco()[P2_E23]["x"] == 1
    mesa.botao(P2_E23, True, 200)
    assert mesa.foco()[P2_E23]["x"] == 2


@pytest.mark.parametrize("uniq", [P1_E23, P2_E23, P3, P4])
def test_o_aperto_mais_curto_que_o_minimo_nao_conta_e_o_que_dura_conta_uma_vez(uniq):
    mesa = _MesaE23({uniq: MINIMO})
    mesa.botao(uniq, True, 200)
    mesa.botao(uniq, False, 30)
    assert mesa.foco()[uniq]["x"] == 0
    mesa.botao(uniq, True, 200)
    mesa.botao(uniq, False, 80)
    assert mesa.foco()[uniq]["x"] == 1

    mesa.botao(uniq, True, 200)
    mesa.agora += 0.020
    assert mesa.foco()[uniq]["x"] == 1
    mesa.agora += 0.040
    assert mesa.foco()[uniq]["x"] == 2
    mesa.botao(uniq, False, 100)
    assert mesa.foco()[uniq]["x"] == 2


def test_o_direcional_que_repica_anda_uma_caixa():
    mesa = _MesaE23({P2_E23: REPIQUE})
    for valor, espera in ((1, 200), (0, 20), (1, 60), (0, 20)):
        mesa.agora += espera / 1000.0
        mesa.leitores[P2_E23]._handle_event(
            SimpleNamespace(type=ecodes.EV_ABS, code=ecodes.ABS_HAT0Y, value=valor,
                            sec=int(mesa.agora), usec=round((mesa.agora % 1) * 1e6)), ecodes)
    assert mesa.foco()[P2_E23]["baixo"] == 1


def test_ligar_o_filtro_no_meio_nao_reconta_o_que_ja_se_contou():
    mesa = _MesaE23({})
    mesa.repica(P2_E23)
    assert mesa.foco()[P2_E23]["x"] == 2
    filtro_de_botao.definir_ativo(mesa.store, REPIQUE)
    assert mesa.foco()[P2_E23]["x"] == 2
    mesa.repica(P2_E23)
    assert mesa.foco()[P2_E23]["x"] == 3
    filtro_de_botao.definir_ativo(mesa.store, None)
    mesa.repica(P2_E23)
    assert mesa.foco()[P2_E23]["x"] == 5


def test_sem_foco_o_toque_nao_conta_e_o_filtro_segue_o_botao():
    mesa = _MesaE23({P2_E23: REPIQUE})
    mesa.relogio_do_foco += 5.0
    mesa.repica(P2_E23)
    assert mesa.interna.foco_vivo() is False
    assert mesa.foco()[P2_E23]["x"] == 0
    mesa.botao(P2_E23, True, 200)
    assert mesa.foco()[P2_E23]["x"] == 1


@pytest.mark.parametrize("uniq", [P1_E23, P2_E23, P3])
def test_o_controle_que_sai_e_volta_segue_contando_pelo_filtro(uniq):
    mesa = _MesaE23({uniq: REPIQUE})
    mesa.repica(uniq)
    assert mesa.foco()[uniq]["x"] == 1
    mesa.leitores[uniq] = EvdevReader(device_path=Path(f"/nao/existe/volta-{uniq[-1]}"))
    mesa.servidor.controller._evdev = mesa.leitores[P1_E23]
    mesa.servidor._sensor_hub._gamepad[P2_E23] = mesa.leitores[P2_E23]
    mesa.botao(uniq, True, 500)
    mesa.botao(uniq, False, 80)
    assert mesa.foco()[uniq]["x"] == 2


def test_o_leitor_guarda_as_ultimas_bordas_com_o_instante_do_evento():
    mesa = _MesaE23({})
    mesa.botao(P1_E23, True, 200)
    mesa.botao(P1_E23, False, 20)
    bordas = mesa.leitores[P1_E23].snapshot().bordas
    assert [(n, nome, apertou) for n, nome, apertou, _t in bordas] == [
        (1, "cross", True), (2, "cross", False)]
    assert bordas[1][3] - bordas[0][3] == pytest.approx(0.020, abs=1e-5)
    for _ in range(BORDAS_GUARDADAS):
        mesa.botao(P1_E23, True, 5)
        mesa.botao(P1_E23, False, 5)
    bordas = mesa.leitores[P1_E23].snapshot().bordas
    assert len(bordas) == BORDAS_GUARDADAS and bordas[-1][0] == 2 + 2 * BORDAS_GUARDADAS


def test_a_regra_da_janela_e_a_do_pad_e_o_estado_e_proprio():
    store: Any = SimpleNamespace()
    filtro_de_botao.definir_ativo(store, None, {P2_E23: REPIQUE, P3: Filtro(travar=frozenset({"l1"}))})
    assert filtro_de_botao.apertos_das_bordas(store, P1_E23, [], 0.0) is None
    assert filtro_de_botao.apertos_das_bordas(store, P3, [], 0.0) is None
    filtro_de_botao.traduzir(store, P2_E23, frozenset({"cross"}), 0, 0, 5.0)
    bordas = [("cross", True, 1.0), ("cross", False, 1.02), ("cross", True, 1.08)]
    assert filtro_de_botao.apertos_das_bordas(store, P2_E23, bordas, 1.1) == {"cross": 1}
    assert {espaco for espaco, _u in store._filtro_de_botao_estados} == {
        "", filtro_de_botao.ESPACO_DA_JANELA}


P2_E24 = "aabbcc000002"


P1_E24 = "aa:bb:cc:00:00:01"


def _curva(**campos: Any) -> cv.Curva:
    montada = cv.montar(SimpleNamespace(**campos))
    assert montada is not None
    return montada


def test_o_padrao_e_a_identidade_byte_a_byte():
    assert cv.montar(None) is None
    assert cv.montar(SimpleNamespace()) is None
    assert cv.montar(SimpleNamespace(zona_morta=0, curva="linear", sensibilidade=100)) is None
    identidade = cv.Curva()
    for v in range(256):
        assert cv.moldar(identidade, v, 255 - v) == (v, 255 - v)
        assert cv.gatilho(identidade, v) == v
        assert cv.inverter_e_trocar(identidade, v, 255 - v, (v * 7) % 256, (v * 3) % 256) == (
            v, 255 - v, (v * 7) % 256, (v * 3) % 256)
    store = SimpleNamespace()
    assert cv.moldar_o_fisico(store, P1_E24, 1, 2, 3, 4) == (1, 2, 3, 4)
    assert cv.entregar(store, P1_E24, 1, 2, 3, 4, 5, 6) == (1, 2, 3, 4, 5, 6)


def test_a_zona_morta_de_20_zera_10_e_nao_zera_30():
    curva = _curva(zona_morta=20)
    dez = 128 + round(0.10 * 127)
    trinta = 128 + round(0.30 * 127)
    assert cv.moldar(curva, dez, 128) == (128, 128)
    x, _ = cv.moldar(curva, trinta, 128)
    assert x > 128
    diag = 128 + round(0.15 * 127)
    assert cv.moldar(curva, diag, diag) != (128, 128)
    assert cv.moldar(curva, 255, 128)[0] == 255
    assert cv.moldar(curva, 0, 128)[0] == 0


def test_a_zona_externa_leva_o_fim_do_curso_ao_maximo():
    curva = _curva(zona_externa=20)
    assert cv.moldar(curva, 128 + round(0.80 * 127), 128)[0] == 255


def test_inverter_y_espelha_em_torno_do_centro():
    curva = _curva(inverter=["ly"])
    for v in range(1, 256):
        saida = cv.inverter_e_trocar(curva, 100, v, 100, v)
        assert saida[0] == 100 and saida[2] == 100
        assert saida[1] - 128 == -(v - 128) or v == 255
        assert saida[3] == v
    assert cv.inverter_e_trocar(curva, 0, 0, 0, 0)[1] == 255
    assert cv.inverter_e_trocar(curva, 0, 128, 0, 128)[1] == 128


def test_a_troca_entrega_lx_no_rx():
    saida = cv.inverter_e_trocar(_curva(trocar=True), 10, 20, 30, 40)
    assert saida == (30, 40, 10, 20)


def test_a_inversao_e_do_analogico_fisico_e_a_troca_vem_depois():
    saida = cv.inverter_e_trocar(_curva(trocar=True, inverter=["lx"]), 10, 20, 30, 40)
    assert saida == (30, 40, 246, 20)


def test_a_sensibilidade_escala_o_curso():
    metade = _curva(sensibilidade=50)
    assert abs(cv.moldar(metade, 255, 128)[0] - (128 + 64)) <= 1
    uma_vez_e_meia = _curva(sensibilidade=150)
    assert cv.moldar(uma_vez_e_meia, 255, 128)[0] == 255
    assert abs(cv.moldar(uma_vez_e_meia, 128 + 64, 128)[0] - (128 + 96)) <= 1


def test_as_formas_da_curva():
    meio = 128 + 64
    linear = cv.moldar(_curva(curva="linear", sensibilidade=101), meio, 128)[0]
    precisa = cv.moldar(_curva(curva="precisa"), meio, 128)[0]
    digital_pouco = cv.moldar(_curva(curva="digital"), 128 + 50, 128)[0]
    digital_muito = cv.moldar(_curva(curva="digital"), 128 + 90, 128)[0]
    estavel = cv.moldar(_curva(curva="estavel"), 128 + 30, 128)[0]
    assert precisa < linear
    assert abs(precisa - (128 + 32)) <= 2
    assert digital_pouco == 128 and digital_muito == 255
    assert 128 < estavel < 128 + 30


def test_o_gatilho_ganha_zona_de_inicio_e_de_fim():
    curva = _curva(gatilho_inicio=20, gatilho_fim=20)
    assert cv.gatilho(curva, 0) == 0 and cv.gatilho(curva, 50) == 0
    assert cv.gatilho(curva, 205) == 255 and cv.gatilho(curva, 255) == 255
    meio = cv.gatilho(curva, 128)
    assert 120 <= meio <= 135
    assert cv.gatilho(curva, 100) < cv.gatilho(curva, 150)


def test_a_peca_sobrepoe_o_perfil_campo_a_campo():
    perfil = SimpleNamespace(
        zona_morta=10, curva="precisa", model_fields_set={"zona_morta", "curva"})
    peca = SimpleNamespace(zona_morta=30, model_fields_set={"zona_morta"})
    junta = cv.montar(perfil, peca)
    assert junta is not None
    assert junta.zona_interna == pytest.approx(0.30) and junta.forma == "precisa"


def test_a_mao_e_a_troca_nao_se_pedem_juntas():
    with pytest.raises(ValidationError):
        ProfileAnalogicosConfig(mao="direita", trocar=True)
    perfil = SimpleNamespace(mao="direita", model_fields_set={"mao"})
    peca = SimpleNamespace(trocar=True, model_fields_set={"trocar"})
    junta = cv.montar(perfil, peca)
    assert junta is not None and junta.mao is None and junta.trocar


def test_a_faixa_do_esquema_e_a_do_motor():
    for campo, valor in (("zona_morta", 51), ("zona_externa", 31), ("sensibilidade", 49),
                         ("sensibilidade", 151), ("gatilho_inicio", 41), ("gatilho_fim", -1)):
        with pytest.raises(ValidationError):
            ProfileAnalogicosConfig(**{campo: valor})
    with pytest.raises(ValidationError):
        ProfileAnalogicosConfig(curva="exponencial")  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        ProfileAnalogicosConfig(inverter=["lz"])  # type: ignore[list-item]
    assert ProfileAnalogicosConfig().model_dump(exclude_unset=True) == {}


class _Device:
    def __init__(self) -> None:
        self.analog: list[dict[str, int]] = []
        self.botoes: frozenset[str] = frozenset()

    def forward_analog(self, **kw: int) -> None:
        self.analog.append(kw)

    def forward_buttons(self, pressed: frozenset[str]) -> None:
        self.botoes = frozenset(pressed)


def _estado(lx: int = 128, ly: int = 128, rx: int = 128, ry: int = 128, l2: int = 0) -> Any:
    return SimpleNamespace(raw_lx=lx, raw_ly=ly, raw_rx=rx, raw_ry=ry, l2_raw=l2, r2_raw=0)


def _o_primeiro(monkeypatch: pytest.MonkeyPatch, store: Any, **extra: Any) -> Any:

    monkeypatch.setattr(gp, "_reconciliar_launch", lambda d: None)
    monkeypatch.setattr(gp, "_avisar_troca_de_modo", lambda d: None)
    dev = _Device()
    daemon = SimpleNamespace(store=store, _gamepad_device=dev, **extra)

    def tique(estado: Any, botoes: frozenset[str] = frozenset()) -> dict[str, int]:
        gp.dispatch_gamepad(daemon, estado, botoes)
        return dev.analog[-1]

    return SimpleNamespace(dev=dev, tique=tique, daemon=daemon)


def test_o_primeiro_tem_a_zona_morta(monkeypatch):
    store = SimpleNamespace(udp_trigger_thresholds=(0, 0))
    p1 = _o_primeiro(monkeypatch, store)
    pouco = 128 + round(0.10 * 127)
    assert p1.tique(_estado(lx=pouco))["lx"] == pouco
    cv.definir_ativo(store, _curva(zona_morta=20))
    saida = p1.tique(_estado(lx=pouco, ly=pouco, rx=pouco, l2=30))
    assert (saida["lx"], saida["ly"], saida["rx"]) == (128, 128, 128)


def test_o_primeiro_recebe_a_troca_e_o_gatilho(monkeypatch):
    store = SimpleNamespace(udp_trigger_thresholds=(0, 0))
    cv.definir_ativo(store, _curva(trocar=True, gatilho_inicio=20))
    p1 = _o_primeiro(monkeypatch, store)
    saida = p1.tique(_estado(lx=10, ly=20, rx=30, ry=40, l2=40))
    assert (saida["lx"], saida["ly"], saida["rx"], saida["ry"]) == (30, 40, 10, 20)
    assert saida["l2"] == 0


def _o_segundo(store: Any, snap: Any) -> tuple[Any, _Device]:

    daemon = SimpleNamespace(
        store=store, controller=SimpleNamespace(), identity_registry=None,
        config=SimpleNamespace(coop_enabled=True, gamepad_flavor="dualsense"),
        _gamepad_device=object(), _coop_manager=None)
    mgr = CoopManager(daemon)
    vpad = _Device()
    leitor = SimpleNamespace(grab_state="held", snapshot=lambda: snap)
    mgr._players[P2_E24] = _SecondaryPlayer(
        identity=P2_E24, evdev_path="/dev/input/event9", reader=leitor, player_index=2,
        vpad=vpad)  # type: ignore[arg-type]
    return mgr, vpad


def _foto(lx: int, ly: int = 128, rx: int = 128, ry: int = 128, l2: int = 0) -> Any:
    return SimpleNamespace(lx=lx, ly=ly, rx=rx, ry=ry, l2_raw=l2, r2_raw=0,
                           buttons_pressed=frozenset())


def test_o_segundo_jogador_tem_a_curva_dele_e_o_primeiro_nao(monkeypatch):
    store = SimpleNamespace(udp_trigger_thresholds=(0, 0))
    cv.definir_ativo(store, None, {P2_E24: _curva(zona_morta=20, trocar=True)})
    pouco = 128 + round(0.10 * 127)
    mgr, vpad = _o_segundo(store, _foto(pouco, 128, 255, 128))
    mgr.forward_all()
    saida = vpad.analog[-1]
    assert (saida["lx"], saida["ly"]) == (255, 128)
    assert (saida["rx"], saida["ry"]) == (128, 128)
    p1 = _o_primeiro(monkeypatch, store)
    assert p1.tique(_estado(lx=pouco))["lx"] == pouco


def test_o_segundo_jogador_sem_curva_passa_o_curso():
    store = SimpleNamespace(udp_trigger_thresholds=(0, 0))
    cv.definir_ativo(store, _curva(zona_morta=40), {P2_E24: None})
    mgr, vpad = _o_segundo(store, _foto(130, 131, 132, 133))
    mgr.forward_all()
    saida = vpad.analog[-1]
    assert (saida["lx"], saida["ly"], saida["rx"], saida["ry"]) == (130, 131, 132, 133)


class _HubE24:
    def velocidade_do_movimento(self, _u: str) -> tuple[float, float, float]:
        return (0.0, 120.0, 0.0)

    def aceleracao_do_movimento(self, _u: str) -> tuple[float, float, float]:
        return (0.0, 1.0, 0.0)

    def angulo_do_movimento(self, _u: str) -> tuple[tuple[float, float, float], float]:
        return (0.0, 1.2, 0.0), 0.01


def _com_o_giro(monkeypatch: pytest.MonkeyPatch, store: Any, destino: str) -> Any:

    monkeypatch.setattr(REGISTRO, "estado", lambda _u: SimpleNamespace(
        giroscopio=True, acelerometro=False))
    rot.definir_ativo(store, rot.ArranjoDeMovimento(destino=destino))
    daemon = SimpleNamespace(_garantir_sensor_hub=lambda: _HubE24(), store=store)

    def tique(lx: int, ly: int, rx: int, ry: int) -> tuple[int, int, int, int]:
        arranjo = rot.ativo(store)
        return gp.aplicar_o_movimento(
            daemon, arranjo, uniq=P1_E24, lx=lx, ly=ly, rx=rx, ry=ry, botoes=frozenset())

    return tique


def test_o_giro_sem_mao_vai_onde_o_perfil_mandou(monkeypatch):
    store = SimpleNamespace()
    tique = _com_o_giro(monkeypatch, store, rot.DESTINO_ANALOGICO_ESQUERDO)
    lx, ly, rx, ry = tique(128, 128, 128, 128)
    assert (lx, ly) != (128, 128) and (rx, ry) == (128, 128)


def test_a_mao_esquerda_olha_pelo_giro_e_anda_pelo_analogico_esquerdo(monkeypatch):
    store = SimpleNamespace()
    cv.definir_ativo(store, _curva(mao="esquerda"))
    tique = _com_o_giro(monkeypatch, store, rot.DESTINO_ANALOGICO_ESQUERDO)
    lx, ly, rx, ry = tique(200, 128, 128, 128)
    assert (lx, ly) == (200, 128)
    assert (rx, ry) != (128, 128)
    jogo = cv.entregar(store, P1_E24, lx, ly, rx, ry, 0, 0)
    assert jogo[:2] == (200, 128) and jogo[2:4] == (rx, ry)


def test_a_mao_direita_anda_pelo_analogico_direito_e_olha_pelo_giro(monkeypatch):
    store = SimpleNamespace()
    cv.definir_ativo(store, _curva(mao="direita"))
    tique = _com_o_giro(monkeypatch, store, rot.DESTINO_ANALOGICO_DIREITO)
    lx, ly, rx, ry = tique(128, 128, 200, 128)
    assert (rx, ry) == (200, 128)
    jogo_lx, jogo_ly, jogo_rx, jogo_ry, _, _ = cv.entregar(store, P1_E24, lx, ly, rx, ry, 0, 0)
    assert (jogo_lx, jogo_ly) == (200, 128)
    assert (jogo_rx, jogo_ry) != (128, 128)


def test_o_giro_no_cursor_nao_muda_de_lado_com_a_mao():
    store = SimpleNamespace()
    cv.definir_ativo(store, _curva(mao="direita"))
    assert cv.lado_do_giro(store, P1_E24, rot.DESTINO_MOUSE) == rot.DESTINO_MOUSE
    assert cv.lado_do_giro(store, P1_E24, rot.DESTINO_NENHUM) == rot.DESTINO_NENHUM
    assert cv.lado_do_giro(store, P1_E24, rot.DESTINO_ANALOGICO_DIREITO) == (
        rot.DESTINO_ANALOGICO_ESQUERDO)
    cv.definir_ativo(store, _curva(mao="esquerda"))
    assert cv.lado_do_giro(store, P1_E24, rot.DESTINO_ANALOGICO_ESQUERDO) == (
        rot.DESTINO_ANALOGICO_DIREITO)
    cv.definir_ativo(store, None)
    assert cv.lado_do_giro(store, P1_E24, rot.DESTINO_ANALOGICO_ESQUERDO) == (
        rot.DESTINO_ANALOGICO_ESQUERDO)


def test_o_giro_feito_analogico_nao_passa_pela_forma(monkeypatch):
    store = SimpleNamespace()
    tique = _com_o_giro(monkeypatch, store, rot.DESTINO_ANALOGICO_DIREITO)
    cru = tique(128, 128, 128, 128)
    assert cru[2:] != (128, 128)
    cv.definir_ativo(store, _curva(zona_morta=50, sensibilidade=50))
    assert cv.entregar(store, P1_E24, *cru, 0, 0)[:4] == cru


def test_o_perfil_seguinte_larga_a_curva_do_anterior(monkeypatch):
    from hefesto_dualsense4unix.profiles import manager as gerente

    store = StateStore()
    m = gerente.ProfileManager(controller=SimpleNamespace(), store=store)  # type: ignore[arg-type]
    for nome_do_metodo in ("apply", "apply_keyboard", "apply_button_actions", "apply_emulation"):
        monkeypatch.setattr(m, nome_do_metodo, lambda *a, **k: None)
    com = Profile.model_validate({
        "name": "Com Curva", "match": {"type": "any"},
        "analogicos": {"zona_morta": 20, "mao": "direita"},
        "controllers": {P2_E24: {"analogicos": {"zona_morta": 5}}},
    })
    sem = Profile.model_validate({"name": "Sem Curva", "match": {"type": "any"}})
    monkeypatch.setattr(gerente, "load_profile", lambda nome: com)
    relatorio: dict[str, str] = {}
    m.activate("Com Curva", origin="system", relatorio=relatorio)
    assert relatorio["acessibilidade"] == "aplicado"
    assert cv.alguma(store)
    da_mesa = cv.da_peca(store, "outro")
    da_peca = cv.da_peca(store, P2_E24)
    assert da_mesa is not None and da_mesa.zona_interna == pytest.approx(0.20)
    assert da_peca is not None and da_peca.zona_interna == pytest.approx(0.05)
    assert da_peca.mao == "direita"
    monkeypatch.setattr(gerente, "load_profile", lambda nome: sem)
    m.activate("Sem Curva", origin="system")
    assert not cv.alguma(store)
    assert cv.da_peca(store, P2_E24) is None


def test_o_computador_vale_por_baixo_e_o_conflito_fica_com_o_jogo():
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import perfil_que_vale
    from hefesto_dualsense4unix.utils.maquina import ComputadorDeclarado

    computador = ComputadorDeclarado.model_validate({
        "global": {"analogicos": {"zona_morta": 15, "mao": "direita"}}})
    sem_nada = Profile.model_validate({"name": "Jogo", "match": {"type": "any"}})
    vale = perfil_que_vale(sem_nada, computador)
    assert vale.analogicos is not None
    assert (vale.analogicos.zona_morta, vale.analogicos.mao) == (
        15, "direita")
    do_jogo = Profile.model_validate({
        "name": "Jogo", "match": {"type": "any"},
        "analogicos": {"zona_morta": 30, "trocar": True}})
    vale = perfil_que_vale(do_jogo, computador)
    assert vale.analogicos is not None
    assert vale.analogicos.zona_morta == 30 and vale.analogicos.trocar
    assert vale.analogicos.mao is None


R1 = frozenset({"r1"})


def _lados(saida: dict[str, int]) -> tuple[int, int]:
    return saida["lx"], saida["rx"]


def test_trocar_de_lado_com_o_r1_segurado_no_primeiro_e_no_segundo(monkeypatch):
    from hefesto_dualsense4unix.profiles.schema import ProfileAtivacaoConfig

    store = SimpleNamespace(udp_trigger_thresholds=(0, 0))
    cv.definir_ativo(store, _curva(mao="direita"))
    p1 = _o_primeiro(monkeypatch, store)
    assert _lados(p1.tique(_estado(rx=200), R1)) == (200, 128)
    cv.definir_ativo(store, _curva(mao="direita", trocar_com=["r1"]))
    assert _lados(p1.tique(_estado(rx=200))) == (200, 128)
    assert _lados(p1.tique(_estado(rx=200), R1)) == (128, 200)
    assert "r1" in p1.dev.botoes
    assert _lados(p1.tique(_estado(rx=200))) == (200, 128)
    ab.definir_ativo(store, ab.montar(ProfileAtivacaoConfig(alternar=["r1"])))
    p1.tique(_estado(rx=200), R1)
    assert _lados(p1.tique(_estado(rx=200))) == (128, 200)
    p1.tique(_estado(rx=200), R1)
    assert _lados(p1.tique(_estado(rx=200))) == (200, 128)
    ab.definir_ativo(store, None)
    cv.definir_ativo(store, None, {P2_E24: _curva(mao="direita", trocar_com=["r1"])})
    foto = SimpleNamespace(lx=128, ly=128, rx=200, ry=128, l2_raw=0, r2_raw=0,
                           buttons_pressed=R1)
    mgr, vpad = _o_segundo(store, foto)
    mgr.forward_all()
    assert _lados(vpad.analog[-1]) == (128, 200)


def test_o_giro_nao_vira_andar_com_o_gesto(monkeypatch):

    store = SimpleNamespace()
    cv.definir_ativo(store, _curva(mao="direita", trocar_com=["r1"]))
    tique = _com_o_giro(monkeypatch, store, rot.DESTINO_ANALOGICO_DIREITO)
    for botoes in (frozenset(), R1):
        ab.traduzir(store, P1_E24, botoes, 0, 0, 0.0)
        lx, ly, rx, ry = tique(128, 128, 128, 128)
        jogo = cv.entregar(store, P1_E24, lx, ly, rx, ry, 0, 0)
        assert jogo[2:4] != (128, 128) and jogo[:2] == (128, 128)


def _uniqs_da_mesa_cheia() -> list[str]:
    dados = json.loads(FIXTURE.read_text(encoding="utf-8"))
    uniqs = [c["uniq"] for c in dados["controllers"]]
    assert len(uniqs) == 4
    return uniqs


class _FakeLight:
    def __init__(self) -> None:
        self.colors: list[tuple[int, int, int]] = []

    def setColorI(self, r: int, g: int, b: int) -> None:  # noqa: N802
        self.colors.append((r, g, b))
        self.TouchpadColor = (r, g, b)


class _FakeTriggerE25:
    def __init__(self) -> None:
        self.mode: object | None = None
        self.forces: list[int] = []

    def setForce(self, idx: int, value: int) -> None:  # noqa: N802
        self.forces.append(value)


class _FakeHandleE25:
    def __init__(self) -> None:
        self.connected = True
        self.conType = type("CT", (), {"name": "USB"})()
        self.motors: list[tuple[str, int]] = []
        self.light = _FakeLight()
        self.mic: list[bool] = []
        self.audio = SimpleNamespace(setMicrophoneLED=self.mic.append)
        self.triggerL = _FakeTriggerE25()
        self.triggerR = _FakeTriggerE25()

    def setLeftMotor(self, intensity: int) -> None:  # noqa: N802
        self.motors.append(("left", intensity))

    def setRightMotor(self, intensity: int) -> None:  # noqa: N802
        self.motors.append(("right", intensity))


def _null_evdev_e25() -> EvdevReader:
    reader = EvdevReader(device_path=None)
    reader._device_path = None
    return reader


class _MesaE25:
    def __init__(self, tmp_path: Path) -> None:
        self.uniqs = _uniqs_da_mesa_cheia()
        self.backend = PyDualSenseController(evdev_reader=_null_evdev_e25())
        self.handles = {u: _FakeHandleE25() for u in self.uniqs}
        self.backend._handles = {  # type: ignore[assignment]
            _key_de(u): h for u, h in self.handles.items()
        }
        self.backend._primary_key = _key_de(self.uniqs[0])

        self.store = StateStore()
        self.store.update_controller_state(
            ControllerState(
                battery_pct=100, l2_raw=0, r2_raw=0, connected=True, transport="usb"
            )
        )
        self.config = DaemonConfig()
        self.config.rumble_policy = "balanceado"

        self.daemon = MagicMock()
        self.daemon.config = self.config
        self.daemon.store = self.store
        self.daemon.controller = self.backend
        self.daemon._rumble_engine = None
        self.daemon._last_auto_mult = 1.0
        self.daemon._last_auto_change_at = 0.0

        self.server = IpcServer(
            controller=self.backend,
            store=self.store,
            profile_manager=ProfileManager(controller=self.backend, store=self.store),
            socket_path=tmp_path / "p4_alvo_ausente.sock",
            daemon=self.daemon,
        )

    def indice_de(self, uniq: str) -> int:
        return self.uniqs.index(uniq)

    def motores_de(self, uniq: str) -> list[tuple[str, int]]:
        return self.handles[uniq].motors

    def cores_de(self, uniq: str) -> list[tuple[int, int, int]]:
        return self.handles[uniq].light.colors

    def desligar(self, uniq: str) -> None:
        del self.backend._handles[_key_de(uniq)]

    def limpar(self) -> None:
        for handle in self.handles.values():
            handle.motors.clear()
            handle.light.colors.clear()
            handle.mic.clear()
            handle.triggerL.forces.clear()
            handle.triggerR.forces.clear()

    def ticks(self, quantos: int = 3) -> None:
        for i in range(quantos):
            reassert_rumble(self.daemon, float(i))

    def quem_recebeu_motor(self) -> dict[str, list[tuple[str, int]]]:
        return {u: h.motors for u, h in self.handles.items() if h.motors}

    def gatilho_tocou(self, uniq: str) -> bool:
        h = self.handles[uniq]
        return bool(h.triggerL.forces) or bool(h.triggerR.forces)


@pytest.fixture
def mesa_e25(tmp_path: Path) -> _MesaE25:
    return _MesaE25(tmp_path)


class TestOExemplar:
    @pytest.mark.asyncio
    async def test_o_rumble_nao_vai_para_os_outros_tres(self, mesa_e25):
        dois = mesa_e25.uniqs[1]
        await mesa_e25.server._handle_controller_target_set({"index": mesa_e25.indice_de(dois)})
        mesa_e25.desligar(dois)
        mesa_e25.limpar()

        await mesa_e25.server._handle_rumble_set({"weak": 160, "strong": 220})

        recebeu = mesa_e25.quem_recebeu_motor()
        assert recebeu == {}

    def test_o_backend_sabe_dizer_que_o_alvo_sumiu(self, mesa_e25):
        dois = mesa_e25.uniqs[1]
        mesa_e25.backend.set_output_target(mesa_e25.indice_de(dois))
        assert mesa_e25.backend.alvo_de_output_ausente() is None
        mesa_e25.desligar(dois)
        assert mesa_e25.backend.alvo_de_output_ausente() == dois
        mesa_e25.backend.set_output_target(None)
        assert mesa_e25.backend.alvo_de_output_ausente() is None


class TestAInsistencia:
    @pytest.mark.asyncio
    async def test_tres_reasserts_depois_continua_ninguem(self, mesa_e25):
        dois = mesa_e25.uniqs[1]
        await mesa_e25.server._handle_controller_target_set({"index": mesa_e25.indice_de(dois)})
        mesa_e25.desligar(dois)
        mesa_e25.limpar()

        await mesa_e25.server._handle_rumble_set({"weak": 160, "strong": 220})
        mesa_e25.limpar()
        mesa_e25.ticks(3)

        recebeu = mesa_e25.quem_recebeu_motor()
        assert recebeu == {}


class TestOsOutrosSetores:
    def test_a_cor_nao_vai_para_os_outros(self, mesa_e25):
        dois = mesa_e25.uniqs[1]
        mesa_e25.backend.set_output_target(mesa_e25.indice_de(dois))
        mesa_e25.desligar(dois)
        mesa_e25.limpar()

        mesa_e25.backend.set_led((0, 255, 0))

        pintados = {u: c for u, c in ((x, mesa_e25.cores_de(x)) for x in mesa_e25.uniqs) if c}
        assert pintados == {}

    def test_o_led_do_mic_nao_vai_para_os_outros(self, mesa_e25):
        dois = mesa_e25.uniqs[1]
        mesa_e25.backend.set_output_target(mesa_e25.indice_de(dois))
        mesa_e25.desligar(dois)
        mesa_e25.limpar()

        mesa_e25.backend.set_mic_led(True)

        acesos = {u: h.mic for u, h in mesa_e25.handles.items() if h.mic}
        assert acesos == {}

    def test_o_gatilho_nao_vai_para_os_outros(self, mesa_e25):
        dois = mesa_e25.uniqs[1]
        mesa_e25.backend.set_output_target(mesa_e25.indice_de(dois))
        mesa_e25.desligar(dois)
        mesa_e25.limpar()

        mesa_e25.backend.set_trigger("left", rigid(0, 128))

        tocaram = {u for u in mesa_e25.uniqs if mesa_e25.gatilho_tocou(u)}
        assert tocaram == set()

    def test_o_valor_fica_guardado_no_alvo_que_voltou(self, mesa_e25):
        um, dois = mesa_e25.uniqs[0], mesa_e25.uniqs[1]
        mesa_e25.backend.set_output_target(mesa_e25.indice_de(dois))
        mesa_e25.desligar(dois)

        mesa_e25.backend.set_led((0, 255, 0))

        assert mesa_e25.backend._desired_by_uniq[dois].led == (0, 255, 0)
        assert mesa_e25.backend._desired_default.led != (0, 255, 0)
        assert um not in mesa_e25.backend._desired_by_uniq


class TestAMiraContinuaMirando:
    @pytest.mark.asyncio
    async def test_rumble_chega_no_alvo_e_so_nele(self, mesa_e25):
        dois = mesa_e25.uniqs[1]
        await mesa_e25.server._handle_controller_target_set({"index": mesa_e25.indice_de(dois)})
        mesa_e25.limpar()

        await mesa_e25.server._handle_rumble_set({"weak": 160, "strong": 220})

        assert mesa_e25.motores_de(dois) == [("left", 220), ("right", 160)]
        for outro in mesa_e25.uniqs:
            if outro == dois:
                continue
            assert mesa_e25.motores_de(outro) == []

    def test_cor_chega_no_alvo_e_so_nele(self, mesa_e25):
        tres = mesa_e25.uniqs[2]
        mesa_e25.backend.set_output_target(mesa_e25.indice_de(tres))
        mesa_e25.limpar()

        mesa_e25.backend.set_led((9, 9, 9))

        assert mesa_e25.cores_de(tres) == [(9, 9, 9)]
        for outro in mesa_e25.uniqs:
            if outro == tres:
                continue
            assert mesa_e25.cores_de(outro) == []


class TestOBroadcastLegitimoContinua:
    @pytest.mark.asyncio
    async def test_sem_alvo_o_rumble_vai_para_os_quatro(self, mesa_e25):
        await mesa_e25.server._handle_controller_target_set({"index": None})
        mesa_e25.limpar()

        await mesa_e25.server._handle_rumble_set({"weak": 160, "strong": 220})

        for u in mesa_e25.uniqs:
            assert mesa_e25.motores_de(u) == [("left", 220), ("right", 160)]

    def test_sem_alvo_a_cor_vai_para_os_quatro(self, mesa_e25):
        mesa_e25.backend.set_output_target(None)
        mesa_e25.limpar()

        mesa_e25.backend.set_led((1, 2, 3))

        for u in mesa_e25.uniqs:
            assert mesa_e25.cores_de(u) == [(1, 2, 3)]

    def test_o_perfil_continua_ignorando_o_seletor(self, mesa_e25):

        dois = mesa_e25.uniqs[1]
        mesa_e25.backend.set_output_target(mesa_e25.indice_de(dois))
        mesa_e25.desligar(dois)
        mesa_e25.limpar()

        mesa_e25.backend.apply_output_defaults(OutputSpec(led=(4, 5, 6)))

        for u in mesa_e25.uniqs:
            if u == dois:
                continue
            assert mesa_e25.cores_de(u) == [(4, 5, 6)]


class TestAReplicaDoJogoContinuaChegando:
    def test_mac_casado_vai_so_naquele_motor(self, mesa_e25):
        tres = mesa_e25.uniqs[2]
        mesa_e25.limpar()

        efetivo = apply_game_rumble(mesa_e25.daemon, 200, 180, target_uniq=tres)

        assert efetivo == (200, 180)
        assert mesa_e25.motores_de(tres) == [("left", 180), ("right", 200)]
        for outro in mesa_e25.uniqs:
            if outro == tres:
                continue
            assert mesa_e25.motores_de(outro) == []

    def test_mesa_de_um_controle_so_continua_vibrando(self, mesa_e25):
        sobrevivente = mesa_e25.uniqs[0]
        for outro in mesa_e25.uniqs[1:]:
            mesa_e25.desligar(outro)
        mesa_e25.limpar()

        efetivo = apply_game_rumble(mesa_e25.daemon, 100, 50, target_uniq=None)

        assert efetivo == (100, 50)
        assert mesa_e25.motores_de(sobrevivente) == [("left", 50), ("right", 100)]


class TestOReleaseLedsAchaOAlvoPeloMac:
    def test_uniq_12_hex_casa_o_handle(self, mesa_e25, monkeypatch):  # type: ignore[no-untyped-def]

        monkeypatch.setattr(reset, "send_release_leds", lambda handle: True)
        dois = mesa_e25.uniqs[1]

        resultado = mesa_e25.backend.enviar_release_leds(uniq=dois)

        assert resultado == {_key_de(dois): True}, (
            "o MAC 12-hex que o IPC repassa não casou o handle do controle "
            f"CONECTADO — devolveu {resultado}"
        )

    def test_key_no_formato_mac_continua_casando(
        self, mesa_e25, monkeypatch  # type: ignore[no-untyped-def]
    ):

        monkeypatch.setattr(reset, "send_release_leds", lambda handle: True)
        key = _key_de(mesa_e25.uniqs[1])

        assert mesa_e25.backend.enviar_release_leds(uniq=key) == {key: True}

    def test_mac_de_quem_nao_esta_na_mesa_devolve_vazio(
        self, mesa_e25, monkeypatch  # type: ignore[no-untyped-def]
    ):

        monkeypatch.setattr(reset, "send_release_leds", lambda handle: True)
        dois = mesa_e25.uniqs[1]
        mesa_e25.desligar(dois)

        assert mesa_e25.backend.enviar_release_leds(uniq=dois) == {}


def _relato_ep(lx=128, l2=0, b0=8, b1=0, b2=0, giro=0, dedo=0x80):
    cru = bytearray(64)
    cru[0], cru[1:5], cru[5] = 1, bytes((lx, 128, 128, 128)), l2
    cru[8:11], cru[16], cru[33], cru[37] = bytes((b0, b1, b2)), giro, dedo, 0x80
    return bytes(cru)


class _BancaEp:
    def __init__(self) -> None:
        self.do_jogo, self.no_pad = os.pipe()
        self.fonte, self.fisico = os.pipe()
        os.set_blocking(self.do_jogo, False)
        self.abertas: list[int] = []
        self.pads: list[Any] = []
        self.visto = b""

    def abrir(self, _caminho: str) -> int:
        self.abertas.append(os.dup(self.fonte))
        return self.abertas[-1]

    def dualsense(self):
        pad = uhid_ep.UhidDualSense(player=1)
        pad._fd, pad._motion_streaming = os.dup(self.no_pad), True
        return self._ligar(pad)

    def uinput(self, sabor: str):
        pad = uinput_ep.UinputGamepad.for_flavor(sabor)
        pad._device = SimpleNamespace(fd=self.no_pad, write=self.do_servico, syn=lambda: None)
        pad._ecodes = ecodes
        return self._ligar(pad)

    def do_servico(self, tipo: int, codigo: int, valor: int) -> None:
        os.write(self.no_pad, struct.pack("llHHi", 0, 0, tipo, codigo, valor))

    def _ligar(self, pad):
        assert ep.PROCESSO.esperar()
        assert pad.ligar_a_entrega("no", self.abrir) and pad.entrega_viva("no")
        self.pads.append(pad)
        return pad

    def mandar(self, **relato) -> list[Any]:
        os.write(self.fisico, _relato_ep(**relato))
        return self.saiu()

    def saiu(self, prazo: float = 1.0) -> list[Any]:
        fim = time.monotonic() + prazo
        while time.monotonic() < fim:
            with contextlib.suppress(BlockingIOError):
                cru = os.read(self.do_jogo, 65536)
                if isinstance(self.pads[-1], uhid_ep.UhidDualSense):
                    novos = []
                    for i in range(0, len(cru), 70):
                        corpo = cru[i + 7:i + 70]
                        if corpo[:6] + corpo[7:] != self.visto:
                            self.visto = corpo[:6] + corpo[7:]
                            novos.append(corpo)
                    if novos:
                        return novos
                    continue
                return [e[2:] for e in struct.iter_unpack("llHHi", cru) if e[2]]
            time.sleep(0.002)
        return []

    def fechar(self) -> None:
        for pad in self.pads:
            pad.recolher_a_entrega()
        for fd in (self.do_jogo, self.no_pad, self.fonte, self.fisico):
            os.close(fd)


def _quadro_ep(pad, *botoes, lx=128, l2=0, mascara=None):
    passa = ep.OQuePassa(ep.EIXOS | ep.GATILHOS | ep.BOTOES if mascara is None else mascara, frozenset(botoes))
    pad.combinar(passa, frozenset())
    pad.forward_analog(lx=lx, ly=128, rx=128, ry=128, l2=l2, r2=0)
    pad.forward_buttons(frozenset(botoes))


@pytest.fixture
def banca_ep(monkeypatch):
    monkeypatch.setattr(ep, "PROCESSO", ep._Processo())
    banca = _BancaEp()
    yield banca
    banca.fechar()
    ep.PROCESSO.parar()


def test_com_o_controle_mudo_o_processo_segue_falando_com_o_jogo(banca_ep):
    pad = banca_ep.dualsense()
    _quadro_ep(pad)
    banca_ep.mandar(lx=200)
    with pad._lock:
        time.sleep(0.1)
        with contextlib.suppress(BlockingIOError):
            os.read(banca_ep.do_jogo, 65536)
        time.sleep(0.4)
        cru = os.read(banca_ep.do_jogo, 65536)
    corpos = [cru[i + 7:i + 70] for i in range(0, len(cru), 70)]
    assert len(corpos) >= 25 and {c[0] for c in corpos} == {200}
    assert all((b[6] - a[6]) % 256 == 1 for a, b in itertools.pairwise(corpos))


@pytest.mark.parametrize("op", ["pad", "cursor"])
def test_o_lugar_recem_aberto_nunca_passa_por_livre(op):
    f, escritas = ep.filho, []

    class _Quadro(bytearray):
        def __setitem__(self, chave, valor):
            escritas.append((chave, valor))
            super().__setitem__(chave, valor)

    nossa, dele = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    canos = [*os.pipe(), *os.pipe()]
    quadro, lugar = _Quadro(f.QUADRO), 3 * f.TAMANHO_DO_LUGAR + f.ESTADO
    entrega = f.Entrega(dele, quadro)
    quadro[lugar] = f.ABERTO
    escritas.clear()
    if op == "pad":
        dito = f.CABECA.pack(f.OP_PAD, 3, f.NO_UHID) + f.ABERTURA.pack(0, 0) + bytes(2 * f.CORPO)
    else:
        dito = f.CABECA.pack(f.OP_CURSOR, 3, 0) + f.PASSO.pack(0, 1 / 60, 900.0, 0.1, 1.0, 1.0)
    socket.send_fds(nossa, [dito], [os.dup(canos[1]), os.dup(canos[2])])
    try:
        assert entrega._obedecer()
        assert (lugar, f.LIVRE) not in escritas and quadro[lugar] == f.ABERTO
        entrega._soltar(3, f.LIVRE)
        assert quadro[lugar] == f.LIVRE
    finally:
        for fd in canos:
            os.close(fd)
        nossa.close()
        dele.close()


def test_o_jogo_recebe_o_gesto_com_o_servico_ocupado(banca_ep):
    pad = banca_ep.dualsense()
    _quadro_ep(pad)
    banca_ep.saiu(0.2)
    with pad._lock:
        assert [c[0] for c in banca_ep.mandar(lx=200)] == [200]
        apertado = banca_ep.mandar(lx=200, b0=0x28)
        assert [c[7] for c in apertado] == [0x28]


def test_o_aperto_que_o_processo_entregou_nao_dobra_e_o_neutro_de_fora_vale(banca_ep):
    pad = banca_ep.dualsense()
    _quadro_ep(pad)
    banca_ep.saiu(0.2)
    assert banca_ep.mandar(b0=0x28)[-1][7] == 0x28
    _quadro_ep(pad, "cross")
    assert banca_ep.saiu(0.1) == []
    pad.combinar(ep.OQuePassa(ep.BOTOES, frozenset({"cross"})), frozenset())
    pad.forward_analog(lx=128, ly=128, rx=128, ry=128, l2=0, r2=0)
    pad.forward_buttons(frozenset({"cross", "circle"}))
    assert [c[7] for c in banca_ep.saiu()][-1] == 0x68
    pad.forward_analog(lx=128, ly=128, rx=128, ry=128, l2=0, r2=0)
    pad.forward_buttons(frozenset())
    assert [c[7] for c in banca_ep.saiu()][-1] == 8


def test_o_toque_curto_que_o_processo_nao_entrega_continua_do_servico(banca_ep):
    pad = banca_ep.dualsense()
    passa = ep.OQuePassa(ep.BOTOES, frozenset())
    assert pad.combinar(passa, frozenset({"ps", "mic_btn", "cross"})) == {"ps", "mic_btn"}
    pad.recolher_a_entrega()
    assert pad.combinar(passa, frozenset({"cross"})) == {"cross"}


def test_o_ps_segurado_nao_passa_direto_os_outros_botoes(banca_ep):
    pad = banca_ep.dualsense()
    _quadro_ep(pad)
    banca_ep.saiu(0.2)
    banca_ep.mandar(lx=10)
    com_o_ps = banca_ep.mandar(lx=20, b0=0x28, b2=1)
    assert [(c[0], c[7], c[9]) for c in com_o_ps] == [(20, 8, 0)]
    assert [(c[0], c[7]) for c in banca_ep.mandar(lx=30, b0=0x28)] == [(30, 8)]
    banca_ep.mandar(lx=40)
    assert [c[7] for c in banca_ep.mandar(lx=50, b0=0x28)] == [0x28]


def test_a_queda_do_processo_devolve_o_caminho_do_servico(banca_ep):
    pad = banca_ep.dualsense()
    _quadro_ep(pad)
    banca_ep.saiu(0.2)
    ep.PROCESSO.proc.kill()
    fim = time.monotonic() + 3
    while pad._entrega is not None and time.monotonic() < fim:
        time.sleep(0.01)
    assert pad._entrega is None and not ep.PROCESSO.garantir()
    pad.forward_analog(lx=77, ly=128, rx=128, ry=128, l2=0, r2=0)
    pad.forward_motion(bytes(range(25)))
    banca_ep.saiu()
    pad.forward_motion(bytes(range(25)), direta=True)
    pad.forward_analog(lx=78, ly=128, rx=128, ry=128, l2=0, r2=0)
    pad.forward_motion(bytes(range(1, 26)), direta=True)
    assert banca_ep.saiu(0.1) != []


def test_o_processo_que_trava_cai_e_o_servico_volta_a_entregar(banca_ep, monkeypatch):
    pad = banca_ep.dualsense()
    caiu = []
    monkeypatch.setattr(ep.PROCESSO, "derrubar", lambda: caiu.append(1))
    leitor = prr.PhysicalReportReader(lambda: None, pad, jogo_aberto=lambda: True)
    hora = itertools.count(1.0)
    leitor._time_fn = lambda: next(hora)

    def conferir(fala: bool) -> list[int]:
        leitor._valido_em = leitor._entregar_em if fala else -9.0
        leitor._entregar_a_parte("no")
        return caiu

    conferir(True)
    banca_ep.mandar(lx=9)
    assert conferir(True) == [] and conferir(False) == []
    assert conferir(True) == [1]


def test_o_servico_segura_a_mesma_fonte_ate_recolher(banca_ep):
    pad = banca_ep.dualsense()
    (fonte,) = banca_ep.abertas
    assert os.fstat(fonte).st_ino == os.fstat(banca_ep.fonte).st_ino
    pad.recolher_a_entrega()
    with pytest.raises(OSError):
        os.fstat(fonte)
    assert not pad.entrega_viva()


def test_o_processo_da_entrega_sai_quando_o_servico_some(banca_ep):
    banca_ep.dualsense()
    proc = ep.PROCESSO.proc
    ep.PROCESSO.porta.shutdown(socket.SHUT_RDWR)
    assert proc.wait(3) == 0


def test_o_encerramento_do_servico_para_o_processo_da_entrega(monkeypatch):
    from hefesto_dualsense4unix.daemon import subsystems

    ordem = []

    async def parar(_daemon):
        ordem.append("subsistemas")

    monkeypatch.setattr(subsystems, "parar", parar)
    monkeypatch.setattr(ep.PROCESSO, "parar", lambda: ordem.append("entrega"))
    asyncio.run(conn.shutdown(SimpleNamespace()))
    assert ordem == ["subsistemas", "entrega"]


def test_no_modo_xbox_o_processo_escreve_os_eventos_e_o_servico_nao_repete(banca_ep):
    pad = banca_ep.uinput("xbox")
    _quadro_ep(pad)
    banca_ep.saiu(0.2)
    banca_ep.mandar()
    with pad._escrita_trava:
        assert banca_ep.mandar(lx=200, l2=90) == [(3, ecodes.ABS_X, 200), (3, ecodes.ABS_Z, 90)]
        assert banca_ep.mandar(lx=200, l2=90, b0=0x22) == [
            (3, ecodes.ABS_HAT0X, 1), (1, ecodes.BTN_SOUTH, 1)]
    _quadro_ep(pad, "cross", "dpad_right", lx=200, l2=90)
    assert banca_ep.saiu(0.1) == []
    assert pad.eixos_no_jogo[0] == 200


@pytest.mark.parametrize("a_parte", [True, False])
def test_no_modo_nintendo_o_gatilho_solta_depois_do_meio_do_curso(banca_ep, a_parte):
    pad = banca_ep.uinput("nintendo")
    if a_parte:
        _quadro_ep(pad)
        banca_ep.saiu(0.2)
        banca_ep.mandar()
        ditos = [banca_ep.mandar(l2=n) for n in (255, 20, 0)]
    else:
        pad.recolher_a_entrega()
        pad.forward_analog(lx=128, ly=128, rx=128, ry=128, l2=0, r2=0)
        banca_ep.saiu(0.2)
        ditos = []
        for n in (255, 20, 0):
            pad.forward_analog(lx=128, ly=128, rx=128, ry=128, l2=n, r2=0)
            ditos.append(banca_ep.saiu(0.1))
    assert ditos == [[(1, ecodes.BTN_TL2, 1)], [], [(1, ecodes.BTN_TL2, 0)]]


def test_o_que_a_tela_muda_nao_passa_direto(monkeypatch):
    daemon = SimpleNamespace(store=None)
    crus = frozenset({"cross"})

    def dito(arranjo=None, gatilhos=True):
        return gp.o_que_passa_direto(daemon, "u", crus, arranjo, gatilhos).mascara

    assert dito() == ep.EIXOS | ep.GATILHOS | ep.BOTOES
    assert dito(arranjo=object()) == 0 and dito(gatilhos=False) == ep.EIXOS | ep.BOTOES
    monkeypatch.setattr(gp, "cortar_pelo_limiar", lambda _s, _u, l2, r2: (0, 0))
    assert dito() == ep.EIXOS | ep.BOTOES
    monkeypatch.setattr(gp, "remapeamento_da_peca", lambda _s, _u: {"cross": "circle"})
    assert dito() == ep.EIXOS


def test_a_entrega_a_parte_so_liga_com_o_jogo_aberto_e_o_controle_falando():
    chamados, jogo = [], [False]
    vpad = SimpleNamespace(
        entrega_viva=lambda no: "ligada" in chamados[-1:], recolher_a_entrega=lambda: chamados.append("recolhida"),
        ligar_a_entrega=lambda no, abrir: chamados.append("ligada"), conferir_a_entrega=lambda _chegam: None)
    hora = itertools.count(1.0)
    leitor = prr.PhysicalReportReader(lambda: None, vpad, jogo_aberto=lambda: jogo[0])
    leitor._time_fn = lambda: next(hora)
    leitor._entregar_a_parte("no")
    jogo[0] = True
    leitor._entregar_a_parte("no")
    leitor._entregar_a_parte("no")
    leitor._mudo = True
    leitor._entregar_a_parte("no")
    assert chamados == ["recolhida", "ligada", "recolhida"]


@pytest.mark.parametrize("desligado", ["toque", "giro", "mira", None])
def test_o_que_a_tela_desliga_nao_chega_ao_jogo_nem_num_relato_so(banca_ep, desligado):
    pad = banca_ep.dualsense()
    leitor = prr.PhysicalReportReader(lambda: None, pad, jogo_aberto=lambda: True)
    leitor._uniq_aberto = uniq = "aa:bb:cc:00:00:01"
    mira = rot.PESO_DA_MIRA
    try:
        REGISTRO.definir_jogo(True)
        REGISTRO.definir_touchpad(uniq, ligado=desligado != "toque")
        REGISTRO.definir(uniq, giroscopio=desligado != "giro")
        if desligado == "mira":
            mira.desligar("prova", uniq)
        _quadro_ep(pad)
        leitor._emit(_relato_ep()[16:41], 1.0)
        banca_ep.saiu(0.2)
        with pad._lock:
            saiu = banca_ep.mandar(lx=60, b2=2, giro=9, dedo=1)[-1]
    finally:
        REGISTRO.limpar()
        mira.ligar("prova", uniq)
    assert saiu[0] == 60
    assert (saiu[9], saiu[15], saiu[32]) == ((2, 9, 1) if desligado is None else (0, 0, 0x80))


def test_enquanto_o_processo_nasce_o_servico_segue_entregando(banca_ep):
    pad = banca_ep.dualsense()
    pad.recolher_a_entrega()
    ep.PROCESSO.quadro[0] = 0
    assert not pad.ligar_a_entrega("no", banca_ep.abrir) and pad._entrega is None
    assert len(banca_ep.abertas) == 1
    _quadro_ep(pad, lx=77)
    pad.forward_motion(bytes(range(25)))
    assert banca_ep.saiu()[-1][0] == 77


O_APERTO_NA_PARADA = "O-GESTO-NAO-PERDE-O-APERTO-CURTO-NA-PARADA-DO-LACO-01"


class _LacoDosGestos:
    def __init__(self, monkeypatch: Any, lugar: str, *teclas: int) -> None:
        from hefesto_dualsense4unix.integrations.hotkey_daemon import HotkeyManager

        self.mesa = _na_mesa_da_volta(monkeypatch, lugar, *teclas)
        self.feitos: list[str] = []
        self.agora = 10.0
        self.mesa.daemon._hotkey_manager = HotkeyManager(
            on_ps_solo=lambda: self.feitos.append("ps"),
            on_next=lambda: self.feitos.append("perfil"),
            on_saida=lambda: self.feitos.append("saida"),
            atalhos_das_extensoes=lambda: {("triangle", ab.APERTO_LONGO): "extensao"},
            on_atalho_da_extensao=lambda _de, mod, **_k: self.feitos.append(mod),
            relogio=lambda: self.agora, relogio_da_borda=lambda: self.agora + ABERTO_EM)
        monkeypatch.setattr(poll, "botoes_de_cada_controle", self._maos)
        self.volta(10.0)

    def _maos(self, _daemon: Any, _botoes: Any) -> Any:
        maos = poll.MaosDosControles({self.mesa.uniq: self.mesa.leitor.snapshot().buttons_pressed})
        maos.lidos = frozenset(maos)
        return maos

    def chega(self, *quadros: tuple[float, Any]) -> None:
        self.mesa.no.lotes = [
            [*_depois_de_abrir(quando, evento), FIM_DO_QUADRO] for quando, evento in quadros]
        _conduzir(self.mesa.leitor, self.mesa.no)

    def volta(self, agora: float, *, comecou: float | None = None, le: bool = True) -> list[str]:
        self.agora = agora
        poll.abrir_a_volta_dos_gestos(self.mesa.daemon)
        if le:
            poll.observar_os_atalhos(
                self.mesa.daemon, frozenset(), now=agora if comecou is None else comecou)
        return self.feitos


def _toque(codigo: int, de: float, ate: float) -> list[tuple[float, Any]]:
    return [(de, _tecla(codigo, 1)), (ate, _tecla(codigo, 0))]


NA_PARADA = {
    "curto": (_toque(ecodes.BTN_MODE, 10.1, 10.3), ["ps"]),
    "dois": ([*_toque(ecodes.BTN_MODE, 10.1, 10.2), *_toque(ecodes.BTN_MODE, 10.5, 10.6)],
             ["ps", "ps"]),
    "com_outro_botao": ([(10.1, _tecla(ecodes.BTN_MODE, 1)), (10.2, _eixo(ecodes.ABS_HAT0Y, -1)),
                         (10.4, _eixo(ecodes.ABS_HAT0Y, 0)), (10.5, _tecla(ecodes.BTN_MODE, 0))],
                        ["perfil"]),
    "longo_demais": (_toque(ecodes.BTN_MODE, 10.1, 11.2), []),
    "saida": (_toque(ecodes.BTN_MODE, 10.1, 12.4), ["saida"]),
    "atalho_longo": (_toque(ecodes.BTN_NORTH, 10.1, 12.4), ["extensao"]),
}


@LUGARES
@pytest.mark.parametrize("comecou", [None, 10.016])
@pytest.mark.parametrize("caso", sorted(NA_PARADA))
def test_o_gesto_feito_inteiro_na_parada_do_laco_vale(monkeypatch, lugar, comecou, caso):
    quadros, esperado = NA_PARADA[caso]
    laco = _LacoDosGestos(monkeypatch, lugar)
    laco.chega(*quadros)
    assert laco.volta(12.5, comecou=comecou) == esperado, O_APERTO_NA_PARADA
    assert laco.volta(12.516) == esperado


@LUGARES
def test_o_aperto_solto_na_parada_dura_o_que_durou_na_mao(monkeypatch, lugar):
    laco = _LacoDosGestos(monkeypatch, lugar)
    ps = _toque(ecodes.BTN_MODE, 10.01, 10.2)
    laco.chega(ps[0])
    assert laco.volta(10.016) == []
    laco.chega(ps[1])
    assert laco.volta(12.5) == ["ps"], O_APERTO_NA_PARADA


@LUGARES
@pytest.mark.parametrize("ate,esperado", [(10.3, ["ps"]), (11.2, [])])
def test_o_aperto_que_o_leitor_entrega_tarde_dura_o_que_durou(monkeypatch, lugar, ate, esperado):
    laco = _LacoDosGestos(monkeypatch, lugar)
    for n in range(1, 101):
        laco.volta(10 + n * 0.016)
    laco.chega(*_toque(ecodes.BTN_MODE, 10.1, ate))
    assert laco.volta(11.616) == esperado, O_APERTO_NA_PARADA


@LUGARES
def test_o_aperto_da_pausa_nao_vira_gesto_atrasado(monkeypatch, lugar):
    laco = _LacoDosGestos(monkeypatch, lugar)
    laco.chega(*_toque(ecodes.BTN_MODE, 10.1, 10.3))
    laco.volta(10.4, le=False)
    assert laco.volta(10.5) == [], O_APERTO_NA_PARADA


@LUGARES
def test_o_ps_segurado_na_abertura_nao_vira_toque_na_parada(monkeypatch, lugar):
    laco = _LacoDosGestos(monkeypatch, lugar, ecodes.BTN_MODE)
    cruz = _toque(ecodes.BTN_SOUTH, 10.01, 10.3)
    laco.chega(cruz[0])
    laco.volta(10.016)
    laco.chega(cruz[1])
    assert laco.volta(10.5) == [], O_APERTO_NA_PARADA
    laco.chega((10.6, _tecla(ecodes.BTN_MODE, 0)))
    assert laco.volta(10.7) == []


@LUGARES
def test_o_rebote_do_botao_numa_volta_em_dia_segue_um_aperto_so(monkeypatch, lugar):
    laco = _LacoDosGestos(monkeypatch, lugar)
    laco.chega((10.01, _tecla(ecodes.BTN_MODE, 1)))
    laco.volta(10.016)
    laco.chega((10.02, _tecla(ecodes.BTN_MODE, 0)), (10.024, _tecla(ecodes.BTN_MODE, 1)))
    assert laco.volta(10.033) == [], O_APERTO_NA_PARADA
    laco.chega((10.04, _tecla(ecodes.BTN_MODE, 0)))
    assert laco.volta(10.05) == ["ps"]
