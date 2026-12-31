from __future__ import annotations

import json
import pytest
import contextlib
import socket
import tempfile
import threading
import asyncio
import sys
import time
import io
import os
import types
import structlog
import logging
import subprocess
import typer
from pathlib import Path
from typing import Any, ClassVar
from typer.testing import CliRunner
from hefesto_dualsense4unix.cli.app import app
from hefesto_dualsense4unix.profiles import loader as loader_module
from collections.abc import Iterator, AsyncIterator, Mapping
from hefesto_dualsense4unix.app import ipc_bridge, ipc_bridge as bridge
from hefesto_dualsense4unix.cli import (
    cmd_profile, cmd_tray, chamada_ao_servico, cmd_native, cmd_coop,
    cmd_mic, ipc_client,
)
from types import SimpleNamespace
from hefesto_dualsense4unix.daemon.ipc_server import (
    IpcServer, CODE_INVALID_REQUEST, MAX_PAYLOAD_BYTES, CODE_INVALID_PARAMS,
)
from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
from hefesto_dualsense4unix.integrations import bluez_dbus as bd, leitor_do_estado as leitor
from hefesto_dualsense4unix.integrations.central_do_radio import CentralDoRadio
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.testing import FakeController
from tests.unit import (
    bluez_de_mentira as bm, apoio_a_marca_da_cor_nao_some as marca,
    apoio_as_modificacoes_rodam_fora_do_daemon as _base,
)
from rich.console import Console
from structlog.testing import capture_logs
from hefesto_dualsense4unix.app.actions import daemon_actions
from hefesto_dualsense4unix.daemon.ipc_handlers import (
    IpcHandlersMixin, diz_se_guardou, CAMADA_DA_EXTENSAO,
)
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.utils import maquina, session, xdg_paths
from hefesto_dualsense4unix.cli.ipc_client import IpcError, IpcClient
from unittest.mock import MagicMock, patch
from pydualsense.pydualsense import DSAudio, DSLight, DSTrigger
from hefesto_dualsense4unix.core import backend_pydualsense as bp
from hefesto_dualsense4unix.core.controller import OutputSpec, ControllerState
from hefesto_dualsense4unix.daemon import lifecycle as lc, ipc_handlers, ipc_server
from hefesto_dualsense4unix.daemon.subsystems.coop import PEDIDO_DE_RECONECTAR
from hefesto_dualsense4unix.daemon.udp_server import RateLimiter, UdpHandler
from tests.unit.test_extensoes import VALOR, filho  # noqa: F401
from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
from hefesto_dualsense4unix.mods.porta import Porta
from tests.unit.apoio_o_prazo_de_cada_metodo_tem_um_dono import _ServicoLento
from tests.unit.apelidos_de_mentira import ApelidosQueLembram
from contextlib import asynccontextmanager
from hefesto_dualsense4unix.tui.widgets import BatteryMeter, StickPreview, TriggerBar, _bar
from hefesto_dualsense4unix.core import backend_pydualsense
from hefesto_dualsense4unix.utils import escrita_inteira
import re
import csv
import importlib
import signal
import gzip
from hefesto_dualsense4unix.utils import estimulos, repo_files
from hefesto_dualsense4unix.utils.catalogo_do_tripode import MAPA, RECIBOS, ler_o_catalogo
from hefesto_dualsense4unix.utils.logging_config import caminho_do_registro


runner = CliRunner()


@pytest.fixture
def pasta(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    alvo = tmp_path / "profiles"
    alvo.mkdir()

    def _profiles_dir(ensure: bool = False) -> Path:
        if ensure:
            alvo.mkdir(parents=True, exist_ok=True)
        return alvo

    monkeypatch.setattr(loader_module, "profiles_dir", _profiles_dir)

    cfg = tmp_path / "config"
    cfg.mkdir()

    def _config_dir(ensure: bool = False) -> Path:
        if ensure:
            cfg.mkdir(parents=True, exist_ok=True)
        return cfg

    monkeypatch.setattr(xdg_paths, "config_dir", _config_dir)
    monkeypatch.setattr(session, "config_dir", _config_dir)
    return alvo


@pytest.fixture
def ipc(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, dict[str, Any]]]:
    chamadas: list[tuple[str, dict[str, Any]]] = []

    def _run_call(method: str, params: dict[str, Any] | None = None,
                  timeout: float | None = None) -> Any:
        chamadas.append((method, dict(params or {})))
        return {"active_profile": (params or {}).get("name")}

    monkeypatch.setattr(bridge, "_run_call", _run_call)
    return chamadas


def _perfil(cor: list[int], nome: str = "Corrida") -> dict[str, Any]:
    return {"name": nome, "priority": 5, "match": {"type": "criteria", "window_class": ["corrida"]},
            "leds": {"lightbar": cor}}


def _escreve(caminho: Path, dados: dict[str, Any]) -> Path:
    caminho.write_text(json.dumps(dados), encoding="utf-8")
    return caminho


def _original(pasta: Path) -> tuple[Path, bytes]:
    arquivo = _escreve(pasta / "corrida.json", _perfil([1, 2, 3]))
    return arquivo, arquivo.read_bytes()


def test_o_apply_de_nome_repetido_e_conteudo_diferente_ganha_nome_proprio(
        tmp_path: Path, pasta: Path, ipc: list[tuple[str, dict[str, Any]]]) -> None:
    arquivo, antes = _original(pasta)
    novo = _escreve(tmp_path / "novo.json", _perfil([9, 9, 9]))
    res = runner.invoke(app, ["profile", "apply", "--file", str(novo)])
    assert res.exit_code == 0
    assert arquivo.read_bytes() == antes
    copia = json.loads((pasta / "corrida_2.json").read_text(encoding="utf-8"))
    assert copia["name"] == "Corrida 2" and copia["leds"]["lightbar"] == [9, 9, 9]
    assert ipc == [("profile.switch", {"name": "Corrida 2"})]


def test_o_apply_com_force_grava_por_cima(
        tmp_path: Path, pasta: Path, ipc: list[tuple[str, dict[str, Any]]]) -> None:
    arquivo, antes = _original(pasta)
    novo = _escreve(tmp_path / "novo.json", _perfil([9, 9, 9]))
    res = runner.invoke(app, ["profile", "apply", "--file", str(novo), "--force"])
    assert res.exit_code == 0
    assert arquivo.read_bytes() != antes
    assert json.loads(arquivo.read_text(encoding="utf-8"))["leds"]["lightbar"] == [9, 9, 9]
    assert not (pasta / "corrida_2.json").exists()


def test_o_apply_do_perfil_igual_ao_do_disco_nao_cria_copia(
        tmp_path: Path, pasta: Path, ipc: list[tuple[str, dict[str, Any]]]) -> None:
    arquivo, antes = _original(pasta)
    igual = _escreve(tmp_path / "igual.json", _perfil([1, 2, 3]))
    res = runner.invoke(app, ["profile", "apply", "--file", str(igual)])
    assert res.exit_code == 0
    assert arquivo.read_bytes() == antes
    assert not (pasta / "corrida_2.json").exists()
    assert ipc == [("profile.switch", {"name": "Corrida"})]


def test_o_arquivo_ilegivel_do_mesmo_nome_ocupa_o_nome(
        tmp_path: Path, pasta: Path, ipc: list[tuple[str, dict[str, Any]]]) -> None:
    quebrado = pasta / "corrida.json"
    quebrado.write_text('{"name": "Corrida", "mat', encoding="utf-8")
    antes = quebrado.read_bytes()

    res = runner.invoke(app, ["profile", "create", "Corrida", "--manual"])
    assert res.exit_code == 1
    assert quebrado.read_bytes() == antes

    novo = _escreve(tmp_path / "novo.json", _perfil([9, 9, 9]))
    res = runner.invoke(app, ["profile", "apply", "--file", str(novo)])
    assert res.exit_code == 0
    assert quebrado.read_bytes() == antes
    assert (pasta / "corrida_2.json").exists()

    res = runner.invoke(app, ["profile", "create", "Corrida", "--manual", "--force"])
    assert res.exit_code == 0
    assert quebrado.read_bytes() != antes


def test_o_create_por_cima_do_perfil_de_mesmo_nome_pede_force(pasta: Path) -> None:
    arquivo, antes = _original(pasta)
    res = runner.invoke(app, ["profile", "create", "Corrida", "--manual"])
    assert res.exit_code == 1
    assert arquivo.read_bytes() == antes
    res = runner.invoke(app, ["profile", "create", "Corrida", "--manual", "--force"])
    assert res.exit_code == 0
    assert arquivo.read_bytes() != antes


def test_o_save_do_perfil_de_mesmo_nome_segue_atualizando(
        pasta: Path, ipc: list[tuple[str, dict[str, Any]]]) -> None:
    _original(pasta)

    (xdg_paths.config_dir(ensure=True) / "active_profile.txt").write_text(
        "Corrida\n", encoding="utf-8")
    res = runner.invoke(app, ["profile", "save", "Corrida", "--from-active"])
    assert res.exit_code == 0

    ilegivel = pasta / "outro.json"
    ilegivel.write_text("{", encoding="utf-8")
    res = runner.invoke(app, ["profile", "save", "outro", "--from-active"])
    assert res.exit_code == 1
    assert ilegivel.read_text(encoding="utf-8") == "{"


MOTIVO = "motivo-do-servico-xyz"


ESTADO = {"connected": True, "transport": "usb", "active_profile": "p", "battery_pct": 50}


class _Servidor:
    def __init__(self, caminho: Path, modo: str = "", estado: dict[str, Any] | None = None) -> None:
        self.modo, self.estado = modo, estado
        self.conexoes = 0
        self.pedidos: list[str] = []
        self._parar = threading.Event()
        self._abertas: list[socket.socket] = []
        self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._sock.bind(str(caminho))
        self._sock.listen(8)
        self._sock.settimeout(0.1)
        self._fio = threading.Thread(target=self._servir, daemon=True)
        self._fio.start()

    def _atender(self, conexao: socket.socket) -> None:
        self._abertas.append(conexao)
        if self.modo == "mudo":
            return
        linha = conexao.makefile("rb").readline()
        pedido = json.loads(linha)
        if self.modo == "demora":
            self._parar.wait(0.5)
            corpo: dict[str, Any] = {"result": {"status": "ok", **ESTADO}}
        else:
            corpo = {"error": {"code": -32602, "message": MOTIVO}}
        resposta = {"jsonrpc": "2.0", "id": pedido["id"], **corpo}
        with contextlib.suppress(OSError):
            conexao.sendall(json.dumps(resposta).encode() + b"\n")

    def _servir(self) -> None:
        while not self._parar.is_set():
            try:
                conexao, _ = self._sock.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            self.conexoes += 1
            threading.Thread(target=self._atender, args=(conexao,), daemon=True).start()

    def parar(self) -> None:
        self._parar.set()
        self._fio.join(timeout=2.0)
        for c in self._abertas:
            with contextlib.suppress(OSError):
                c.close()
        self._sock.close()


class _Backend:
    construidos = 0

    def __init__(self, *_a: Any, **_k: Any) -> None:
        type(self).construidos += 1

    def connect(self) -> None:
        return None

    def disconnect(self) -> None:
        return None

    def is_connected(self) -> bool:
        return False

    def read_state(self) -> Any:

        return SimpleNamespace(connected=False, transport="usb", battery_pct=0)

    def __getattr__(self, _nome: str) -> Any:
        return lambda *_a, **_k: None


def _salvar_o_ensaio() -> None:
    loader_module.save_profile(loader_module.perfil_do_molde("mouse", "Ensaio", prioridade=1), enxuto=True)


@pytest.fixture
def cena(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    _Backend.construidos = 0
    monkeypatch.setattr(backend_pydualsense, "PyDualSenseController", _Backend)
    gravadas: list[str] = []
    monkeypatch.setattr(cmd_profile, "_gravar_a_escolha_sem_o_daemon", gravadas.append)
    _salvar_o_ensaio()
    pasta = Path(tempfile.mkdtemp(prefix="hf", dir="/tmp"))
    caminho = pasta / "s.sock"
    monkeypatch.setattr(ipc_client, "ipc_socket_path", lambda: caminho)
    estado: dict[str, Any] = {"caminho": caminho, "gravadas": gravadas, "servidor": None}

    def subir(modo: str) -> None:
        if modo == "mudo":
            monkeypatch.setattr(ipc_bridge, "PISO_DA_LINHA_DE_COMANDO_S", 0.3)
        estado["servidor"] = _Servidor(caminho, modo)

    estado["subir"] = subir
    try:
        yield estado
    finally:
        if estado["servidor"] is not None:
            estado["servidor"].parar()
        with contextlib.suppress(OSError):
            caminho.unlink()
            pasta.rmdir()


COMANDOS = {
    "trigger": ["test", "trigger", "--side", "left", "--mode", "SimpleRigid", "--params", "3"],
    "led": ["test", "led", "--color", "#ff0000"],
    "rumble": ["test", "rumble", "--weak", "10", "--strong", "20"],
    "activate": ["profile", "activate", "Ensaio"],
    "status": ["status"],
    "battery": ["battery"],
}


def _abriu_por_fora(cena: dict[str, Any], comando: str) -> bool:
    if comando == "activate":
        return bool(cena["gravadas"]) or _Backend.construidos > 0
    return _Backend.construidos > 0


@pytest.mark.parametrize("comando", sorted(COMANDOS))
def test_o_servico_que_demora_atende_e_o_que_recusa_diz_o_motivo(
    cena: dict[str, Any], comando: str
) -> None:
    cena["subir"]("demora")
    demorado = runner.invoke(app, COMANDOS[comando])
    assert demorado.exit_code == 0
    assert _Backend.construidos == 0

    cena["servidor"].parar()
    cena["caminho"].unlink()
    cena["subir"]("recusa")
    recusado = runner.invoke(app, COMANDOS[comando])
    assert recusado.exit_code == 2
    assert MOTIVO in recusado.output
    assert "nenhum controle ao alcance" not in recusado.output
    assert not _abriu_por_fora(cena, comando)


@pytest.mark.parametrize("comando", sorted(COMANDOS))
def test_o_servico_que_nao_responde_sai_com_rc_1_sem_abrir_o_controle(
    cena: dict[str, Any], comando: str
) -> None:
    cena["subir"]("mudo")
    resultado = runner.invoke(app, COMANDOS[comando])
    assert resultado.exit_code == 1
    assert "sem resposta a tempo" in resultado.output or "não respondeu" in resultado.output
    assert "nenhum controle ao alcance" not in resultado.output
    assert not _abriu_por_fora(cena, comando)


@pytest.mark.parametrize("comando", ["trigger", "led", "rumble", "activate", "battery"])
def test_com_o_socket_ausente_a_reserva_direta_abre_o_controle(
    cena: dict[str, Any], comando: str
) -> None:
    runner.invoke(app, COMANDOS[comando])
    assert _abriu_por_fora(cena, comando)


def test_a_reserva_do_icone_so_dispara_com_o_servico_parado(
    cena: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    disparos: list[list[str]] = []
    monkeypatch.setattr(cmd_tray.subprocess, "Popen", lambda argv, **_k: disparos.append(argv))

    cena["subir"]("recusa")
    assert cmd_tray._trocar_de_perfil("Ensaio") is False
    cena["servidor"].parar()
    cena["caminho"].unlink()
    cena["subir"]("mudo")
    assert cmd_tray._trocar_de_perfil("Ensaio") is False
    assert disparos == []

    cena["servidor"].parar()
    cena["caminho"].unlink()
    assert cmd_tray._trocar_de_perfil("Ensaio") is True
    assert len(disparos) == 1


@pytest.mark.parametrize(
    "argumentos",
    [["--mode", "Medium"], ["--mode", "Rigid", "--params", "5"], ["--mode", "Rigid"]],
)
def test_o_modo_ou_os_parametros_invalidos_saem_com_rc_2_sem_traceback(
    cena: dict[str, Any], argumentos: list[str]
) -> None:
    resultado = runner.invoke(app, ["test", "trigger", "--side", "left", *argumentos])
    assert resultado.exit_code == 2
    assert resultado.exception is None or isinstance(resultado.exception, SystemExit)
    assert "Traceback" not in resultado.output
    if argumentos[1] == "Medium":
        assert "Rigid" in resultado.output and "SimpleRigid" in resultado.output
    else:
        assert "position" in resultado.output
    assert _Backend.construidos == 0


def test_a_bandeja_pede_o_estado_sem_acordar_os_sensores(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.daemon.ipc_handlers import _o_pedido_do_estado

    pedidos: list[tuple[str, dict[str, Any]]] = []

    def chamar(metodo: str, argumentos: dict[str, Any] | None = None) -> Any:
        pedidos.append((metodo, dict(argumentos or {})))
        return dict(ESTADO)

    monkeypatch.setattr(cmd_tray, "_chamar", chamar)
    monkeypatch.setattr(cmd_tray, "_servico", lambda _verbo: True)

    assert cmd_tray._estado() == ESTADO
    cmd_tray._definir_o_modo(False)

    do_estado = [argumentos for metodo, argumentos in pedidos if metodo == "daemon.state_full"]
    assert len(do_estado) == 2
    for argumentos in do_estado:
        assert _o_pedido_do_estado(argumentos) == {
            "entradas": False, "saude": False, "contadores": False,
        }


PERGUNTAS_DO_ESTADO = 100


LISTAS = 10


DEMORA_S = 0.05


PRODUTO_DO_PAD = 0x0CE6


_OS_QUATRO = tuple(f"aabbcc00000{n}" for n in range(1, 5))


_TRANSPORTES = ("usb", "bt", "usb", "bt")


class _Sonda:
    def __init__(self) -> None:
        self.fio_do_laco: int | None = None
        self.aberturas: list[str] = []
        self.leituras: dict[str, list[int]] = {}

    def auditar(self, evento: str, args: tuple[Any, ...]) -> None:
        if evento == "open" and threading.get_ident() == self.fio_do_laco:
            self.aberturas.append(f"{args[0] if args else ''} <- {_quem_abre()}")

    def leitor(self, nome: str, resposta: Any, arquivo: Path) -> Any:
        def ler(*_a: Any, **_k: Any) -> Any:
            self.leituras.setdefault(nome, []).append(threading.get_ident())
            arquivo.read_text(encoding="utf-8")
            time.sleep(DEMORA_S)
            return resposta

        return ler

    def no_laco(self, nome: str, laco: int) -> int:
        return sum(1 for fio in self.leituras.get(nome, []) if fio == laco)


def _quem_abre() -> str:
    quadro: Any = sys._getframe(2)
    nomes: list[str] = []
    while quadro is not None and len(nomes) < 6:
        if "/src/hefesto_dualsense4unix/" in quadro.f_code.co_filename:
            nomes.append(quadro.f_code.co_name)
        quadro = quadro.f_back
    return " < ".join(nomes)


_SONDA = _Sonda()


sys.addaudithook(_SONDA.auditar)


class _AMesa(FakeController):
    def __init__(self) -> None:
        super().__init__(transport="usb")  # type: ignore[arg-type]

    def describe_controllers(self) -> list[dict[str, Any]]:
        return [
            {"index": i, "uniq": u, "transport": _TRANSPORTES[i], "connected": True}
            for i, u in enumerate(_OS_QUATRO)
        ]


def _o_pad(n: int, uniq: str) -> SimpleNamespace:
    return SimpleNamespace(mac=uniq, name=f"Hefesto P{n}", player=n, backend="uhid",
                           flavor="dualsense", product=PRODUTO_DO_PAD)


class _Coop:
    def __init__(self) -> None:
        self._players = {
            u: SimpleNamespace(vpad=_o_pad(i + 1, u), player_index=i + 1)
            for i, u in enumerate(_OS_QUATRO)
        }

    def player_count(self) -> int:
        return len(self._players)

    def mesa(self) -> list[dict[str, Any]]:
        return []

    def player_indexes(self) -> dict[str, int]:
        return {u: i + 1 for i, u in enumerate(_OS_QUATRO)}


async def _o_servico(tmp_path: Path) -> IpcServer:
    sysfs = tmp_path / "uevent"
    sysfs.write_text("HID_ID=0005:0000054C:00000CE6\n", encoding="utf-8")
    dono = bd.DonoVivo(
        bm.BarramentoDeMentira(),
        kernel=_SONDA.leitor("kernel", {"hci9": bm.ADAPTADOR}, sysfs),
        lugares=_SONDA.leitor("lugares", {"hci9": "pci-0000:0c:00.3-usb-0:1.4"}, sysfs),
    )
    central = CentralDoRadio(dono=dono)
    await asyncio.to_thread(central.ligar)
    controle = _AMesa()
    daemon = Daemon(
        controller=controle,
        config=DaemonConfig(  # type: ignore[arg-type]
            poll_hz=120, ipc_enabled=False, udp_enabled=False, autoswitch_enabled=False,
            coop_enabled=True, gamepad_emulation_enabled=True,
        ),
    )
    daemon._coop_manager = _Coop()
    daemon._gamepad_device = _o_pad(1, _OS_QUATRO[0])
    daemon._central_do_radio = central
    daemon._hidraw_broker_client = SimpleNamespace(
        is_available=_SONDA.leitor("broker", True, sysfs))
    servidor = IpcServer(
        controller=controle, store=daemon.store,
        profile_manager=ProfileManager(controller=controle, store=daemon.store),
        socket_path=tmp_path / "e.sock", daemon=daemon,
    )
    daemon._ipc_server = servidor
    return servidor


async def _perguntar(servidor: IpcServer, metodo: str, n: int) -> dict[str, Any]:
    pedido = {"jsonrpc": "2.0", "id": n, "method": metodo, "params": {}}
    resposta = await servidor._dispatch(json.dumps(pedido).encode())
    assert resposta is not None
    corpo: dict[str, Any] = json.loads(resposta)
    assert "result" in corpo
    return corpo["result"]


@pytest.fixture
def sonda() -> Iterator[_Sonda]:
    _SONDA.fio_do_laco = None
    _SONDA.aberturas = []
    _SONDA.leituras = {}
    yield _SONDA
    _SONDA.fio_do_laco = None


async def test_cem_perguntas_do_estado_e_dez_listas_nao_leem_nada_no_fio_do_laco(
    tmp_path: Path, sonda: _Sonda
) -> None:
    servidor = await _o_servico(tmp_path)
    for n in range(3):
        await _perguntar(servidor, "daemon.state_full", n)
        await _perguntar(servidor, "controller.list", n)
    await asyncio.sleep(DEMORA_S * 6)
    sonda.leituras = {}
    sonda.aberturas = []

    laco = threading.get_ident()
    sonda.fio_do_laco = laco
    try:
        for n in range(PERGUNTAS_DO_ESTADO):
            estado = await _perguntar(servidor, "daemon.state_full", n)
            if n % (PERGUNTAS_DO_ESTADO // LISTAS) == 0:
                await _perguntar(servidor, "controller.list", n)
            await asyncio.sleep(0.02)
    finally:
        sonda.fio_do_laco = None

    assert {nome: sonda.no_laco(nome, laco) for nome in ("kernel", "lugares", "broker")} == {
        "kernel": 0, "lugares": 0, "broker": 0,
    }
    assert sonda.aberturas == []
    assert "radio_central" in estado


async def test_fora_do_laco_o_dono_le_o_kernel_de_agora(sonda: _Sonda, tmp_path: Path) -> None:
    sysfs = tmp_path / "uevent"
    sysfs.write_text("x", encoding="utf-8")
    lugares = {"hci9": "pci-0000:0c:00.3-usb-0:1.2"}
    dono = bd.DonoVivo(bm.BarramentoDeMentira(), lugares=lambda: dict(lugares))
    assert await asyncio.to_thread(dono.ligar)

    lugares["hci9"] = "pci-0000:0c:00.3-usb-0:1.4"
    (adaptador,) = await asyncio.to_thread(dono.adaptadores) or ()
    assert adaptador.lugar == "pci-0000:0c:00.3-usb-0:1.4"
    (no_laco,) = dono.adaptadores() or ()
    assert no_laco.lugar == "pci-0000:0c:00.3-usb-0:1.4"


@pytest.fixture
def lar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    casa = tmp_path / "casa"
    for var, sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_STATE_HOME", ".local/state"),
                     ("XDG_CACHE_HOME", ".cache"), ("XDG_DATA_HOME", ".local/share"),
                     ("XDG_RUNTIME_DIR", "run")):
        (casa / sub).mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(var, str(casa / sub))
    monkeypatch.setenv("HOME", str(casa))

    def _sem_rede(host: object, *_a: object, **_k: object) -> list[object]:
        raise OSError(f"o teste foi à rede: {host}")

    monkeypatch.setattr(socket, "getaddrinfo", _sem_rede)
    return casa


_NO_LAR = pytest.mark.usefixtures("lar")


def _nao_escreve(*_a: object, **_k: object) -> Path:
    raise OSError("sem escrita")


@pytest.fixture
def pasta_sem_escrita(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(session, "config_dir", _nao_escreve)
    monkeypatch.setattr(xdg_paths, "config_dir", _nao_escreve)


class _Perfis:
    def activate(self, name: str, origin: str = "manual", relatorio: dict | None = None) -> Any:
        session.save_last_profile(name)
        session.save_active_marker(name)
        return SimpleNamespace(name=name)


class _Daemon:
    def __init__(self) -> None:
        self.config = SimpleNamespace(
            gamepad_flavor="dualsense", mouse_emulation_enabled=False,
            mouse_speed=5, mouse_scroll_speed=5, coop_enabled=True,
        )
        self._paused = False
        self._native = False

    def pause(self) -> None:
        Daemon.pause(self)

    def resume(self) -> None:
        Daemon.resume(self)

    def is_native_mode(self) -> bool:
        return self._native

    def set_native_mode(self, enabled: bool, **_k: Any) -> bool:
        self._native = enabled
        session.save_native_mode(enabled)
        return enabled

    def set_mouse_emulation(self, enabled: bool, **_k: Any) -> bool:
        session.save_mouse_emulation(enabled, 5, 5)
        return True

    def set_keyboard_emulation(self, enabled: bool) -> bool:
        session.save_keyboard_emulation(enabled)
        return True

    def set_gamepad_emulation(self, enabled: bool, **_k: Any) -> bool:
        session.save_gamepad_emulation(enabled, "xbox" if enabled else None)
        return True

    def escolher_o_modo_unico(self, *_a: Any, **_k: Any) -> str:
        session.save_gamepad_emulation(True, "xbox")
        return "aplicado"

    def set_coop_enabled(self, enabled: bool, **_k: Any) -> bool:
        session.save_coop_enabled(enabled)
        return enabled

    def definir_a_navegacao_interna(self, **_k: Any) -> dict[str, Any]:
        session.save_navegacao_interna(True, "interna")
        return {"interna_ligada": True, "tipo": "interna"}

    def definir_o_big_picture(self, ligado: bool, **_k: Any) -> dict[str, Any]:
        session.save_big_picture(ligado)
        return {"ligado": ligado}

    def aplicar_o_arranjo_do_desktop(self, **_k: Any) -> dict[str, Any]:
        session.save_arranjo_do_desktop(session.ARRANJO_NAVEGACAO)
        return {"arranjo": session.ARRANJO_NAVEGACAO}

    def definir_o_status_da_navegacao(self, enabled: bool, **_k: Any) -> dict[str, Any]:
        session.save_mouse_emulation(enabled, 5, 5)
        session.save_keyboard_emulation(enabled)
        return {"mouse": True, "teclado": True, "perfil": None, "gravado": False}


class _Handlers(IpcHandlersMixin):
    def __init__(self) -> None:
        self.store = StateStore()
        self.daemon = _Daemon()
        self.profile_manager = _Perfis()

    def _mouse_emulation_payload(self) -> dict[str, Any]:
        return {}

    def _keyboard_emulation_payload(self) -> dict[str, Any]:
        return {}


PEDIDOS: dict[str, tuple[str, dict[str, Any]]] = {
    "profile.switch": ("_handle_profile_switch", {"name": "Perfil"}),
    "daemon.pause": ("_handle_daemon_pause", {}),
    "daemon.resume": ("_handle_daemon_resume", {}),
    "native.mode.set": ("_handle_native_mode_set", {"enabled": True, "origin": "manual"}),
    "mouse.emulation.set": ("_handle_mouse_emulation_set", {"enabled": True}),
    "keyboard.emulation.set": ("_handle_keyboard_emulation_set", {"enabled": True}),
    "gamepad.emulation.set": ("_handle_gamepad_emulation_set", {"enabled": False}),
    "coop.set": ("_handle_coop_set", {"enabled": True}),
    "navegacao.interna.set": ("_handle_navegacao_interna_set", {"ligada": True}),
    "navegacao.big_picture.set": ("_handle_navegacao_big_picture_set", {"ligado": True}),
    "desktop.arranjo.apply": ("_handle_desktop_arranjo_apply", {"origin": "manual"}),
    "desktop.status.set": ("_handle_desktop_status_set", {"enabled": True}),
}


_CADA_PEDIDO = pytest.mark.parametrize("método", sorted(PEDIDOS))


def _pedir(método: str, pre: bool = False) -> dict[str, Any]:
    nome, params = PEDIDOS[método]
    h = _Handlers()
    if pre and método == "daemon.resume":
        h.daemon._paused = True
    return asyncio.run(getattr(h, nome)(params))


@_NO_LAR
@_CADA_PEDIDO
def test_com_a_pasta_boa_o_pedido_responde_guardado_verdadeiro(método: str) -> None:
    resposta = _pedir(método, pre=True)
    assert resposta["guardado"] is True


@_NO_LAR
@_CADA_PEDIDO
def test_sem_escrita_o_pedido_responde_guardado_falso_e_avisa(
    método: str, pasta_sem_escrita: None
) -> None:
    with capture_logs() as registro:
        resposta = _pedir(método, pre=True)
    assert resposta["guardado"] is False
    assert any(linha["log_level"] == "warning" for linha in registro)


@_NO_LAR
@pytest.mark.skipif(os.geteuid() == 0, reason="o root escreve em pasta só de leitura")
@_CADA_PEDIDO
def test_com_a_pasta_so_de_leitura_de_verdade_o_pedido_diz_que_nao_guardou(método: str) -> None:
    pasta = xdg_paths.config_dir(ensure=True)
    if método == "daemon.resume":
        session.save_paused_state(True)
    if método == "coop.set":
        (pasta / session._COOP_DISABLED_FLAG_FILE).write_text("1\n", encoding="utf-8")
    pasta.chmod(0o500)
    try:
        resposta = _pedir(método, pre=True)
    finally:
        pasta.chmod(0o700)
    assert resposta["guardado"] is False


@_NO_LAR
def test_o_pedido_que_nao_gravou_nada_nao_inventa_falha() -> None:
    h = _Handlers()
    h.daemon.set_coop_enabled = lambda enabled, **_k: True
    resposta = asyncio.run(h._handle_coop_set({"enabled": True}))
    assert resposta["guardado"] is True


@_NO_LAR
def test_a_falha_de_um_pedido_nao_vaza_para_o_seguinte(monkeypatch: pytest.MonkeyPatch) -> None:
    with monkeypatch.context() as m:
        m.setattr(session, "config_dir", _nao_escreve)
        assert _pedir("coop.set")["guardado"] is False
    assert _pedir("coop.set")["guardado"] is True


FAMÍLIAS: dict[str, tuple[Any, Any]] = {
    "bandeira": (session, lambda: session.save_paused_state(True)),
    "perfil": (loader_module, _salvar_o_ensaio),
    "máquina": (maquina, lambda: maquina.gravar_o_computador({"migrado": True})),
}


@_NO_LAR
@pytest.mark.parametrize("família", FAMÍLIAS)
def test_a_escrita_que_falha_depois_do_pedido_responde_que_nao_guardou(
    família: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    módulo, gravar = FAMÍLIAS[família]
    h = _Handlers()
    h.daemon.pause = h.daemon.resume = gravar
    h.profile_manager.apagar_o_freestyle = lambda *_a, **_k: gravar()

    async def pedir() -> set[bool]:
        escrita_inteira.gravar_sem_parar_o_laco("fila", lambda: time.sleep(0.1))
        return {r["guardado"] for r in await asyncio.gather(
            h._handle_daemon_pause({}), h._handle_daemon_resume({}),
            h._handle_freestyle_set({"ligado": False}))}

    for alvo, nome, valor in ((módulo, "escrever_inteiro", _nao_escreve),
                              (escrita_inteira, "PRAZO_DA_PROMESSA_S", 0.01)):
        assert asyncio.run(pedir()) == {True}
        with monkeypatch.context() as m:
            m.setattr(alvo, nome, valor)
            assert asyncio.run(pedir()) == {False}, nome
            assert escrita_inteira.esperar_a_fila(10.0)


@_NO_LAR
def test_o_que_o_handler_ja_disse_sobre_o_guardado_fica() -> None:
    class _H:
        @diz_se_guardou
        async def _handle(self, params: dict[str, Any]) -> dict[str, Any]:
            session.save_last_profile("x")
            return {"status": "ok", "guardado": "do-handler"}

    assert asyncio.run(_H()._handle({}))["guardado"] == "do-handler"


@_NO_LAR
def test_o_pedido_que_nao_devolve_dicionario_passa_intacto() -> None:
    class _H:
        @diz_se_guardou
        async def _handle(self, params: dict[str, Any]) -> list[int]:
            return [1]

    assert asyncio.run(_H()._handle({})) == [1]


@_NO_LAR
def test_a_aba_sistema_chama_as_funcoes_do_modulo() -> None:
    for funcao in ("invoke_systemctl", "daemon_status", "read_daemon_pid", "is_service_active",
                   "systemctl_status_text", "find_repo_file", "daemon_pid_alive"):
        assert callable(getattr(daemon_actions, funcao))
    assert not hasattr(daemon_actions, "DaemonActionsMixin")


_DIZ = pytest.mark.parametrize(("guardado", "diz"), [(False, True), (True, False)])


def _saida() -> tuple[Console, io.StringIO]:
    buffer = io.StringIO()
    return Console(file=buffer, width=200, force_terminal=False), buffer


@_NO_LAR
@_DIZ
def test_a_linha_de_comando_diz_que_vale_so_ate_reiniciar(
    monkeypatch: pytest.MonkeyPatch, guardado: bool, diz: bool
) -> None:
    corpo = {"status": "ok", "enabled": True, "guardado": guardado}
    monkeypatch.setattr(
        ipc_bridge, "pedir_ao_servico",
        lambda *_a, **_k: ipc_bridge.Desfecho(ipc_bridge.ATENDEU, corpo),
    )
    console, buffer = _saida()
    resposta = chamada_ao_servico.chamar("coop.set", {"enabled": True}, console_do_comando=console)
    assert resposta == corpo
    assert ("vale só até reiniciar" in buffer.getvalue()) is diz


@_NO_LAR
@_DIZ
def test_o_modo_nativo_pela_linha_de_comando_diz_o_mesmo(
    monkeypatch: pytest.MonkeyPatch, guardado: bool, diz: bool
) -> None:
    monkeypatch.setattr(
        ipc_bridge, "_run_call",
        lambda *_a, **_k: {"status": "ok", "native_mode": True, "guardado": guardado},
    )
    console, buffer = _saida()
    monkeypatch.setattr(cmd_native, "console", console)
    cmd_native._call_sync("native.mode.set", {"enabled": True})
    assert ("vale só até reiniciar" in buffer.getvalue()) is diz


@_NO_LAR
def test_o_perfil_ativado_pela_linha_de_comando_diz_o_mesmo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    corpo = {"active_profile": "Perfil", "guardado": False}
    monkeypatch.setattr(
        ipc_bridge, "pedir_ao_servico",
        lambda *_a, **_k: ipc_bridge.Desfecho(ipc_bridge.ATENDEU, corpo),
    )
    console, buffer = _saida()
    desfecho = ipc_bridge.pedir_ao_servico("profile.switch", {"name": "Perfil"})
    chamada_ao_servico.sair_se_o_servico_vive(console, desfecho)
    assert "vale só até reiniciar" in buffer.getvalue()


@pytest.fixture
def mock_ipc(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    registry: dict[str, Any] = {"calls": [], "response": {"status": "ok"}, "raise": None}

    def fake_run_call(
        method: str, params: dict[str, Any] | None = None, timeout: float | None = None
    ) -> Any:
        registry["calls"].append((method, dict(params or {})))
        if registry["raise"] is not None:
            raise registry["raise"]
        resp = registry["response"]
        if callable(resp):
            return resp(method, params)
        return resp

    monkeypatch.setattr(bridge, "_run_call", fake_run_call)
    return registry


def test_target_numero_mapeia_para_indice_zero_based(mock_ipc: dict[str, Any]) -> None:
    mock_ipc["response"] = {"status": "ok", "target_index": 1}
    result = runner.invoke(app, ["controller", "target", "2"])
    assert result.exit_code == 0
    assert mock_ipc["calls"] == [("daemon.state_full", {}), ("controller.target.set", {"index": 1})]
    assert "Controle 2" in result.output


def test_target_mapeia_slot_para_indice_quando_divergem(mock_ipc: dict[str, Any]) -> None:
    def responder(method: str, params: dict[str, Any] | None) -> Any:
        if method == "daemon.state_full":
            return {
                "controllers": [
                    {"index": 0, "connected": True, "player_slot": 2},
                    {"index": 1, "connected": True, "player_slot": 1},
                ],
                "output_target_index": None,
            }
        return {"status": "ok", "target_index": 1}

    mock_ipc["response"] = responder
    result = runner.invoke(app, ["controller", "target", "1"])
    assert result.exit_code == 0
    assert ("controller.target.set", {"index": 1}) in mock_ipc["calls"]
    assert "Controle 1" in result.output


def test_target_slot_nao_conectado_erro_claro(mock_ipc: dict[str, Any]) -> None:
    def responder(method: str, params: dict[str, Any] | None) -> Any:
        if method == "daemon.state_full":
            return {
                "controllers": [{"index": 0, "connected": True, "player_slot": 2}],
                "output_target_index": None,
            }
        return {"status": "ok", "target_index": 0}

    mock_ipc["response"] = responder
    result = runner.invoke(app, ["controller", "target", "1"])
    assert result.exit_code == 2
    assert all(m != "controller.target.set" for m, _ in mock_ipc["calls"])
    assert "não está conectado" in result.output


def test_target_all_vira_broadcast(mock_ipc: dict[str, Any]) -> None:
    mock_ipc["response"] = {"status": "ok", "target_index": None}
    result = runner.invoke(app, ["controller", "target", "all"])
    assert result.exit_code == 0
    assert mock_ipc["calls"] == [("controller.target.set", {"index": None})]
    assert "todos" in result.output.lower()


def test_target_nao_numerico_falha(mock_ipc: dict[str, Any]) -> None:
    result = runner.invoke(app, ["controller", "target", "xyz"])
    assert result.exit_code == 2
    assert mock_ipc["calls"] == []


def test_target_zero_invalido(mock_ipc: dict[str, Any]) -> None:
    result = runner.invoke(app, ["controller", "target", "0"])
    assert result.exit_code == 2
    assert mock_ipc["calls"] == []


def test_list_mostra_controles_e_alvo(mock_ipc: dict[str, Any]) -> None:
    mock_ipc["response"] = {
        "controllers": [
            {"index": 0, "connected": True, "transport": "bt", "is_primary": True},
            {"index": 1, "connected": True, "transport": "usb", "is_primary": False},
        ],
        "output_target_index": 1,
    }
    result = runner.invoke(app, ["controller", "list"])
    assert result.exit_code == 0
    assert mock_ipc["calls"] == [("daemon.state_full", {})]
    assert "Controle 1" in result.output
    assert "Controle 2" in result.output
    assert "alvo" in result.output.lower()


def test_list_rotula_pelo_slot_quando_presente(mock_ipc: dict[str, Any]) -> None:
    mock_ipc["response"] = {
        "controllers": [
            {"index": 0, "connected": True, "transport": "bt", "is_primary": True, "player_slot": 2},
            {"index": 1, "connected": True, "transport": "usb", "player_slot": 1},
        ],
        "output_target_index": 0,
    }
    result = runner.invoke(app, ["controller", "list"])
    assert result.exit_code == 0
    assert "Controle 2 — BT" in result.output
    assert "Controle 1 — USB" in result.output
    assert "alvo de output: Controle 2" in result.output


def test_list_json(mock_ipc: dict[str, Any]) -> None:
    mock_ipc["response"] = {
        "controllers": [
            {"index": 0, "connected": True, "transport": "usb", "is_primary": True},
        ],
        "output_target_index": None,
    }
    result = runner.invoke(app, ["controller", "list", "--json"])
    assert result.exit_code == 0
    assert '"output_target_index"' in result.output


def test_list_sem_controles(mock_ipc: dict[str, Any]) -> None:
    mock_ipc["response"] = {"controllers": [], "output_target_index": None}
    result = runner.invoke(app, ["controller", "list"])
    assert result.exit_code == 1
    assert "nenhum controle" in result.output.lower()


def test_o_inventario_lista_o_pro_pelo_cabo_e_pelo_radio(mock_ipc: dict[str, Any]) -> None:
    pro = {"name": "Pro Controller", "vid": "057e", "pid": "2009", "driver": "nintendo"}

    def responder(metodo: str, _params: Any) -> Any:
        if metodo == "controller.list":
            return {"external": [{**pro, "bus": "usb"}, {**pro, "bus": "bluetooth"}]}
        return {"controllers": [], "output_target_index": None}

    mock_ipc["response"] = responder
    result = runner.invoke(app, ["controller", "list", "--external"])
    assert result.exit_code == 0
    assert mock_ipc["calls"][-1] == ("controller.list", {"external": True})
    linhas = [linha.strip() for linha in result.output.splitlines() if "057e:2009" in linha]
    assert (linhas == [
        "Pro Controller — 057e:2009 — USB — driver nintendo",
        "Pro Controller — 057e:2009 — BLUETOOTH — driver nintendo",
    ]), "plataforma.inventario"


def test_mouse_on_sem_parametros(mock_ipc: dict[str, Any]) -> None:
    mock_ipc["response"] = {"status": "ok", "enabled": True}
    result = runner.invoke(app, ["mouse", "on"])
    assert result.exit_code == 0
    assert mock_ipc["calls"] == [("mouse.emulation.set", {"enabled": True, "origin": "manual"})]
    assert "ligada" in result.output


def test_mouse_on_com_parametros(mock_ipc: dict[str, Any]) -> None:
    mock_ipc["response"] = {"status": "ok", "enabled": True}
    result = runner.invoke(app, ["mouse", "on", "--speed", "8", "--scroll-speed", "2"])
    assert result.exit_code == 0
    assert mock_ipc["calls"] == [
        ("mouse.emulation.set", {"enabled": True, "speed": 8, "scroll_speed": 2, "origin": "manual"})]


def test_mouse_on_daemon_nao_habilitou(mock_ipc: dict[str, Any]) -> None:
    mock_ipc["response"] = {"status": "failed", "enabled": False}
    result = runner.invoke(app, ["mouse", "on"])
    assert result.exit_code == 1
    assert "sem habilitar" in result.output


def test_mouse_off(mock_ipc: dict[str, Any]) -> None:
    mock_ipc["response"] = {"status": "ok", "enabled": False}
    result = runner.invoke(app, ["mouse", "off"])
    assert result.exit_code == 0
    assert mock_ipc["calls"] == [("mouse.emulation.set", {"enabled": False, "origin": "manual"})]
    assert "desligada" in result.output


def test_mouse_status_humano(mock_ipc: dict[str, Any]) -> None:
    mock_ipc["response"] = {
        "connected": True,
        "mouse_emulation": {"enabled": True, "speed": 8, "scroll_speed": 3},
    }
    result = runner.invoke(app, ["mouse", "status"])
    assert result.exit_code == 0
    assert mock_ipc["calls"] == [("daemon.state_full", {})]
    assert "ligada" in result.output
    assert "8" in result.output
    assert "3" in result.output


def test_mouse_status_json(mock_ipc: dict[str, Any]) -> None:
    mock_ipc["response"] = {
        "connected": True,
        "mouse_emulation": {"enabled": False, "speed": 6, "scroll_speed": 1},
    }
    result = runner.invoke(app, ["mouse", "status", "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload == {"enabled": False, "speed": 6, "scroll_speed": 1}


def test_mouse_status_daemon_antigo_sem_bloco(mock_ipc: dict[str, Any]) -> None:
    mock_ipc["response"] = {"connected": True}
    result = runner.invoke(app, ["mouse", "status"])
    assert result.exit_code == 1
    assert "indisponível" in result.output


def test_mouse_daemon_offline_mensagem_clara(mock_ipc: dict[str, Any]) -> None:
    mock_ipc["raise"] = FileNotFoundError("no socket")
    result = runner.invoke(app, ["mouse", "on"])
    assert result.exit_code == 3
    assert "parado" in result.output


def test_mouse_ipc_error_mensagem_clara(mock_ipc: dict[str, Any]) -> None:
    mock_ipc["raise"] = IpcError(-32003, "enabled não eh bool")
    result = runner.invoke(app, ["mouse", "on"])
    assert result.exit_code == 2
    assert "recusou" in result.output
    assert "enabled" in result.output


def test_mouse_on_speed_fora_do_range() -> None:
    result = runner.invoke(app, ["mouse", "on", "--speed", "13"])
    assert result.exit_code != 0


def test_mouse_on_scroll_fora_do_range() -> None:
    result = runner.invoke(app, ["mouse", "on", "--scroll-speed", "6"])
    assert result.exit_code != 0


class _FakeGLib:
    recorded_calls: ClassVar[list[tuple]] = []

    @classmethod
    def idle_add(cls, fn, *args):
        cls.recorded_calls.append((fn, args))
        fn(*args)
        return 0

    @classmethod
    def reset(cls) -> None:
        cls.recorded_calls.clear()


def _make_fake_glib_module() -> types.ModuleType:
    mod = types.ModuleType("gi.repository")
    mod.GLib = _FakeGLib
    return mod


@contextlib.contextmanager
def _chamada(**como: Any) -> Iterator[None]:
    with patch("hefesto_dualsense4unix.app.ipc_bridge._run_call", **como), patch.dict(
            "sys.modules", {"gi.repository": _make_fake_glib_module()}):
        yield


_GLIB_LIMPA = pytest.mark.usefixtures("_reset_glib_and_executor")


@pytest.fixture
def _reset_glib_and_executor():
    _FakeGLib.reset()
    bridge._EXECUTOR = None
    yield
    if bridge._EXECUTOR is not None:
        bridge._EXECUTOR.shutdown(wait=True)
        bridge._EXECUTOR = None


@_GLIB_LIMPA
def test_call_async_nao_bloqueia():
    bloqueio = threading.Event()

    def _run_call_lento(*_args, **_kwargs):
        bloqueio.wait(timeout=2)
        return {"connected": True}

    on_success = MagicMock(return_value=False)

    with _chamada(side_effect=_run_call_lento):
        inicio = time.monotonic()
        bridge.call_async("daemon.state_full", None, on_success=on_success)
        duracao = time.monotonic() - inicio

    bloqueio.set()

    assert duracao < 0.3


@_GLIB_LIMPA
def test_call_async_callback_sucesso():
    resultado_esperado = {"connected": True, "transport": "USB"}
    recebido: list = []

    def on_success(val: object) -> bool:
        recebido.append(val)
        return False

    with _chamada(return_value=resultado_esperado):
        bridge.call_async("daemon.state_full", None, on_success=on_success)
        if bridge._EXECUTOR:
            bridge._EXECUTOR.shutdown(wait=True)

    assert recebido == [resultado_esperado]


@_GLIB_LIMPA
def test_call_async_callback_falha_ipc_error():
    erros: list = []

    def on_success(_val: object) -> bool:
        pytest.fail("on_success não deveria ser chamado em caso de erro")
        return False

    def on_failure(exc: Exception) -> bool:
        erros.append(exc)
        return False

    excecao_esperada = IpcError(-1, "conexão timeout")

    with _chamada(side_effect=excecao_esperada):
        bridge.call_async("daemon.state_full", None, on_success=on_success, on_failure=on_failure)
        if bridge._EXECUTOR:
            bridge._EXECUTOR.shutdown(wait=True)

    assert len(erros) == 1
    assert isinstance(erros[0], IpcError)


@_GLIB_LIMPA
def test_call_async_callback_falha_file_not_found():
    erros: list = []

    def on_failure(exc: Exception) -> bool:
        erros.append(exc)
        return False

    with _chamada(side_effect=FileNotFoundError("socket não encontrado")):
        bridge.call_async("daemon.state_full", None, on_success=lambda _: False, on_failure=on_failure)
        if bridge._EXECUTOR:
            bridge._EXECUTOR.shutdown(wait=True)

    assert len(erros) == 1
    assert isinstance(erros[0], FileNotFoundError)


@_GLIB_LIMPA
def test_call_async_timeout_honrado():
    falhas: list = []

    def on_failure(exc: Exception) -> bool:
        falhas.append(exc)
        return False

    with _chamada(side_effect=IpcError(-1, "conexão timeout")):
        inicio = time.monotonic()
        bridge.call_async("daemon.state_full", None, on_success=lambda _: False, on_failure=on_failure,
                          timeout_s=0.05)
        if bridge._EXECUTOR:
            bridge._EXECUTOR.shutdown(wait=True)
        duracao = time.monotonic() - inicio

    assert falhas
    assert duracao < 1.0


@_GLIB_LIMPA
def test_run_in_thread_entrega_resultado():
    recebido: list = []

    with patch.dict("sys.modules", {"gi.repository": _make_fake_glib_module()}):
        bridge.run_in_thread(
            lambda: ["a", "b"],
            on_success=lambda val: recebido.append(val) or False,
        )
        if bridge._EXECUTOR:
            bridge._EXECUTOR.shutdown(wait=True)

    assert recebido == [["a", "b"]]


@_GLIB_LIMPA
def test_run_in_thread_on_failure_em_excecao():
    erros: list = []

    def _boom() -> object:
        raise ValueError("falha no worker")

    with patch.dict("sys.modules", {"gi.repository": _make_fake_glib_module()}):
        bridge.run_in_thread(
            _boom,
            on_success=lambda _v: False,
            on_failure=lambda exc: erros.append(exc) or False,
        )
        if bridge._EXECUTOR:
            bridge._EXECUTOR.shutdown(wait=True)

    assert len(erros) == 1
    assert isinstance(erros[0], ValueError)


def _texto(players: Any, externals: Any) -> str:
    return "\n".join(cmd_coop.linhas_de_contagem(players, externals))


class TestOsDoisNumerosNomeados:
    def test_a_mesa_do_usuario_de_06_08_diz_um_e_tres(self) -> None:
        linhas = cmd_coop.linhas_de_contagem(1, 2)
        assert linhas[0] == "jogadores pelo Hefesto: 1"
        assert linhas[1] == "controles conectados: 3, sendo 2 externos"

    def test_os_dois_rotulos_sao_distintos(self) -> None:
        texto = _texto(1, 2)
        assert "jogadores pelo Hefesto" in texto
        assert "controles conectados" in texto
        assert "jogadores ativos" not in texto

    def test_um_externo_so_fala_no_singular(self) -> None:
        assert "sendo 1 externo" in _texto(2, 1)
        assert "sendo 1 externos" not in _texto(2, 1)

    def test_a_ressalva_de_quem_numera_acompanha_o_numero(self) -> None:
        assert cmd_coop.NOTA_QUEM_NUMERA in _texto(1, 2)

    def test_sem_externo_nenhum_nao_inventa_soma(self) -> None:
        linhas = cmd_coop.linhas_de_contagem(2, 0)
        assert linhas[1] == "controles conectados: 2 (nenhum externo)"


class TestDaemonAntigoImprimeTravessao:
    def test_sem_a_chave_externals_a_mesa_e_travessao(self) -> None:
        linhas = cmd_coop.linhas_de_contagem(1, None)
        assert linhas[1] == f"controles conectados: {cmd_coop.SEM_DADO}"

    @pytest.mark.parametrize("ausente", [None, "3", 1.5, True, -1])
    def test_nenhum_valor_invalido_vira_zero(self, ausente: Any) -> None:
        texto = _texto(1, ausente)
        assert cmd_coop.SEM_DADO in texto
        assert "controles conectados: 0" not in texto
        assert "0 externos" not in texto

    def test_players_ausente_tambem_e_travessao(self) -> None:
        texto = _texto(None, 2)
        assert f"jogadores pelo Hefesto: {cmd_coop.SEM_DADO}" in texto
        assert "controles conectados: 2" not in texto


class TestABocaDeVerdade:
    def _rodar(
        self, monkeypatch: pytest.MonkeyPatch, coop: dict[str, Any]
    ) -> str:
        buffer = io.StringIO()
        monkeypatch.setattr(cmd_coop, "console", Console(file=buffer, width=200, no_color=True))

        def fake_run_call(
            method: str,
            params: dict[str, Any] | None = None,
            timeout: float | None = None,
        ) -> Any:
            assert method == "daemon.state_full"
            return {"coop": coop}

        monkeypatch.setattr("hefesto_dualsense4unix.app.ipc_bridge._run_call", fake_run_call)
        resultado = runner.invoke(app, ["coop", "status"])
        assert resultado.exit_code == 0
        return buffer.getvalue()

    def test_status_imprime_as_duas_linhas(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        saida = self._rodar(monkeypatch, {"enabled": True, "players": 1, "externals": 2})
        assert "jogadores pelo Hefesto: 1" in saida
        assert "controles conectados: 3, sendo 2 externos" in saida

    def test_status_com_daemon_antigo_nao_imprime_zero(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        saida = self._rodar(monkeypatch, {"enabled": True, "players": 1})
        assert f"controles conectados: {cmd_coop.SEM_DADO}" in saida
        assert "controles conectados: 1" not in saida
        assert "0 externos" not in saida


U = marca.UNIQS[1]


GESTOS: tuple[tuple[str, dict[str, Any]], ...] = (
    ("led.set", {"rgb": [10, 200, 30], "brightness": 0.6, "uniq": U}),
    ("trigger.set", {"side": "right", "mode": "Rigid", "params": [4, 200], "uniq": U}),
    ("trigger.reset", {"side": "right", "uniq": U}),
    ("rumble.motores.set", {"forte_pct": 40, "uniq": U}),
    ("led.player_brightness_set", {"brilho": "fraco", "uniq": U}),
    ("led.player_set", {"bits": [True, False, True, False, True], "uniq": U}),
    ("sensor.set", {"uniq": U, "giroscopio": False}),
    ("rumble.set", {"weak": 30, "strong": 30, "uniq": U}),
    ("mira.set", {"uniq": U, "inverter_vertical": True, "zona_morta_graus_s": 7}),
    ("perfil.analogicos.set", {"uniq": U, "zona_morta": 10}),
    ("perfil.ativacao.set", {"uniq": U, "longo_ms": 600}),
    ("profile.reaplicar", {"name": marca.NOME}),
    ("profile.switch", {"name": marca.NOME}),
)


COM_PRAZO_PROPRIO = frozenset({"profile.switch"})


@pytest.fixture
def mesa(tmp_path):
    import pacotes
    from pacotes import a04_iluminacao

    m = marca.Mesa(tmp_path / "mesa", pacotes, a04_iluminacao)
    m.server.store.set_active_profile(marca.NOME)
    yield m
    m.fechar()


def _rodar_o_gesto(mesa: Any, metodo: str, params: dict[str, Any],
                   monkeypatch: pytest.MonkeyPatch) -> tuple[float, int, Any, int]:

    escrita_inteira.esperar_a_fila(10.0)
    chamadas = {"fsync": 0, "replace": 0}
    fsync_original, replace_original = os.fsync, os.replace

    def contar(fd: int) -> None:
        if threading.current_thread().name != escrita_inteira.FIO_DA_DURABILIDADE:
            chamadas["fsync"] += 1
        fsync_original(fd)

    def trocar(origem: Any, destino: Any) -> None:
        if str(destino).endswith(".json"):
            chamadas["replace"] += 1
        replace_original(origem, destino)

    monkeypatch.setattr(os, "fsync", contar)
    monkeypatch.setattr(os, "replace", trocar)
    bruto = json.dumps({"jsonrpc": "2.0", "id": 1, "method": metodo,
                        "params": params}).encode() + b"\n"
    t0 = time.perf_counter()
    resposta = mesa.rodar(mesa.server._dispatch(bruto))
    ms = (time.perf_counter() - t0) * 1000
    escrita_inteira.esperar_a_fila(10.0)
    monkeypatch.setattr(os, "fsync", fsync_original)
    monkeypatch.setattr(os, "replace", replace_original)
    corpo = json.loads(resposta) if resposta else None
    return ms, chamadas["fsync"], corpo, chamadas["replace"]


def _desfecho(corpo: Any) -> str:
    erro = (corpo or {}).get("error")
    if erro:
        return f"ERRO {str(erro.get('message'))[:60]}"
    r = (corpo or {}).get("result")
    if not isinstance(r, dict):
        return "ok"
    return f"status={r.get('status')} gravado={r.get('gravado')}"


def test_o_gesto_que_grava_tem_o_prazo_de_quem_grava(
    mesa: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    linhas, curtos, gravaram = [], [], set()
    for metodo, params in GESTOS:
        ms, fsyncs, corpo, trocas = _rodar_o_gesto(mesa, metodo, params, monkeypatch)
        prazo = ipc_bridge.teto(metodo)
        linhas.append(f"{metodo:28s} {ms:8.1f} ms  fsync={fsyncs:2d}  trocas={trocas:2d}"
                      f"  teto={prazo:5.2f} s  {_desfecho(corpo)}")
        assert not (corpo or {}).get("error")
        if trocas:
            gravaram.add(metodo)
        if trocas and prazo < ipc_bridge.PRAZO_DE_QUEM_GRAVA_S:
            curtos.append(f"{metodo} (trocas={trocas}, teto {prazo} s)")
    destino = os.environ.get("MEDIDA_DO_GESTO")
    if destino:
        with open(destino, "a", encoding="utf-8") as f:
            f.write("\n".join(linhas) + "\n")
    assert not curtos
    sobram = ipc_bridge.METODOS_QUE_GRAVAM_O_PERFIL - gravaram
    assert not sobram
    assert gravaram - COM_PRAZO_PROPRIO <= ipc_bridge.METODOS_QUE_GRAVAM_O_PERFIL


def test_nenhum_gesto_espera_o_fsync_para_responder(
    mesa: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    esperaram = []
    for metodo, params in GESTOS:
        _ms, fsyncs, corpo, trocas = _rodar_o_gesto(mesa, metodo, params, monkeypatch)
        assert not (corpo or {}).get("error")
        if fsyncs:
            esperaram.append(f"{metodo} (fsync={fsyncs}, trocas={trocas})")
    assert not esperaram


GESTOS_SEM_DISCO: tuple[str, ...] = (
    "led.set", "trigger.set", "trigger.reset", "led.player_set", "led.player_brightness_set",
    "rumble.set",
)


DEMORA_DO_LACO_S = 1.2


def test_todo_metodo_do_registro_tem_o_prazo_da_sua_classe(mesa: Any) -> None:
    registro = set(mesa.server._handlers)
    proprios = set(ipc_bridge.TETOS) | {ipc_bridge.METODO_QUE_ESPERA_A_EXTENSAO}
    curtas = ipc_bridge.PERGUNTAS | ipc_bridge.ARRASTOS
    assert curtas <= registro
    linhas, curtos = [], []
    for metodo in sorted(registro):
        prazo = ipc_bridge.teto(metodo)
        classe = "pergunta" if metodo in curtas else "gesto"
        linhas.append(f"{metodo:28s} {classe:8s} teto={prazo:5.2f} s")
        if classe == "gesto" and metodo not in proprios and prazo < ipc_bridge.PRAZO_DO_GESTO_S:
            curtos.append(f"{metodo} ({prazo} s)")
        if classe == "pergunta":
            assert prazo == ipc_bridge.TETO_PADRAO_S
    destino = os.environ.get("MEDIDA_DO_GESTO")
    if destino:
        with open(destino, "a", encoding="utf-8") as f:
            f.write("\n".join(linhas) + "\n")
    assert not curtos
    for metodo in GESTOS_SEM_DISCO:
        assert ipc_bridge.teto(metodo) == ipc_bridge.PRAZO_DO_GESTO_S


def test_o_gesto_sem_disco_nao_e_recusado_quando_o_servico_demora(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    caminho = tmp_path / "s"
    monkeypatch.setattr(ipc_client, "ipc_socket_path", lambda: caminho)
    servico = _ServicoLento(caminho, DEMORA_DO_LACO_S)
    chamadas = {
        "led.set": lambda: ipc_bridge.led_set_detalhado((1, 2, 3), uniq=U) is not None,
        "trigger.set": lambda: ipc_bridge.trigger_set_detalhado(
            "right", "Rigid", [4, 200], uniq=U)[0],
        "trigger.reset": lambda: ipc_bridge.trigger_reset_detalhado("right", uniq=U)[0],
        "led.player_set": lambda: ipc_bridge.player_leds_set_detalhado(
            (True, False, True, False, True), uniq=U) is not None,
        "led.player_brightness_set": lambda: ipc_bridge.player_led_brightness_set_detalhado(
            "fraco", uniq=U) is not None,
        "rumble.set": lambda: ipc_bridge.rumble_set_checked(30, 30, uniq=U)[0],
    }
    try:
        recusados = [m for m, chamar in chamadas.items() if not chamar()]
    finally:
        servico.parar()
    assert not recusados
    assert sorted(servico.pedidos) == sorted(GESTOS_SEM_DISCO)


def test_no_laco_da_tela_o_gesto_tem_o_prazo_curto_e_sai_mudo(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from gi.repository import GLib

    caminho = tmp_path / "s"
    monkeypatch.setattr(ipc_client, "ipc_socket_path", lambda: caminho)
    servico = _ServicoLento(caminho, None)
    laco = GLib.MainLoop()
    medida: dict[str, Any] = {}

    def no_laco() -> bool:
        t0 = time.perf_counter()
        try:
            medida["desfecho"] = ipc_bridge.pedir_ao_servico("led.set", {"rgb": [1, 2, 3]})
        finally:
            medida["s"] = time.perf_counter() - t0
            laco.quit()
        return False

    GLib.idle_add(no_laco)
    try:
        laco.run()
    finally:
        servico.parar()
    assert medida["s"] < ipc_bridge.TETO_PADRAO_S + 0.5
    assert medida["desfecho"].estado == ipc_bridge.MUDO
    assert not ipc_bridge.no_laco_da_tela()


MACS = tuple(f"AA:BB:CC:00:00:0{n}" for n in range(1, 5))


TRANSPORTES = ("usb", "usb", "bt", "bt")


ATRASOS = (0.5, 0.0, 0.5, 0.0)


TETO_DO_LACO_S = 0.025


TIQUE_S = 0.005


DURACAO_S = 1.0


ESPERA_DA_FILA_S = 8.0


class _NoDeLed:
    def __init__(self, atraso: float, *, quebrado: bool = False) -> None:
        self.atraso = atraso
        self.quebrado = quebrado
        self.cores: list[tuple[int, int, int]] = []
        self.numeros: list[tuple[bool, ...]] = []
        self.horas: list[float] = []
        self.indicator_dir = "/sys/class/leds/x"

    def writable(self) -> bool:
        return True

    def set_rgb(self, r: int, g: int, b: int, *, verify: bool = False) -> bool:
        time.sleep(self.atraso)
        if self.quebrado:
            raise OSError("nó de mentira quebrado")
        self.cores.append((r, g, b))
        self.horas.append(time.monotonic())
        return True

    def set_players(self, bits: tuple[bool, ...]) -> bool:
        time.sleep(self.atraso)
        self.numeros.append(tuple(bits))
        return True

    def set_players_verified(self, bits: tuple[bool, ...]) -> bool:
        return True

    def invalidate_cache(self) -> None:
        return None

    def get_rgb(self) -> tuple[int, int, int] | None:
        return self.cores[-1] if self.cores else None


def _handle(transporte: str, atraso: float, *, quebrado: bool = False) -> SimpleNamespace:
    handle = SimpleNamespace(
        conType=SimpleNamespace(name="BT_31" if transporte == "bt" else "USB_01"),
        triggerL=DSTrigger(), triggerR=DSTrigger(), light=DSLight(), audio=DSAudio(),
        _raw_trigger_left=None, _raw_trigger_right=None, _output_muted=False,
        _escritor_da_luz=bp._EscritorDaLuz("hefesto-luz-teste"),
    )

    def _escreve(report: Any) -> int:
        time.sleep(atraso)
        if quebrado:
            raise OSError("report de mentira quebrado")
        return len(report)

    handle.writeReport = _escreve
    return handle


class _Mesa:
    def __init__(
        self,
        *,
        quebrados: tuple[bool, ...] = (False,) * 4,
        atrasos: tuple[float, ...] = ATRASOS,
    ) -> None:
        self.ctl = bp.PyDualSenseController()
        self.handles = [
            _handle(t, a, quebrado=q)
            for t, a, q in zip(TRANSPORTES, atrasos, quebrados, strict=True)
        ]
        self.ctl._handles = dict(zip(MACS, self.handles, strict=True))
        self.nos = {
            mac: _NoDeLed(a, quebrado=q)
            for mac, a, q in zip(MACS, atrasos, quebrados, strict=True)
        }
        self.ctl._sysfs = dict(self.nos)

    def esperar_a_luz(self) -> None:
        for handle in self.handles:
            assert handle._escritor_da_luz.esperar(ESPERA_DA_FILA_S)

    def fechar(self) -> None:
        for handle in self.handles:
            handle._escritor_da_luz.fechar()


@pytest.fixture
def mesa_i10() -> Iterator[_Mesa]:
    m = _Mesa()
    yield m
    m.fechar()


class _HandlersDaMesa(IpcHandlersMixin):
    def __init__(self, controller: Any) -> None:
        self.controller = controller
        self.daemon = None


async def _medir_o_laco(mandar: Any) -> float:
    store = StateStore()
    medidor = lc._MedidorDoTique(store)
    fim = time.monotonic() + DURACAO_S
    pior = 0.0

    async def ticar() -> None:
        nonlocal pior
        while time.monotonic() < fim + 0.2:
            previsto = time.monotonic() + TIQUE_S
            await asyncio.sleep(TIQUE_S)
            agora = time.monotonic()
            medidor.abrir(agora, previsto)
            pior = max(pior, agora - previsto)

    await asyncio.gather(ticar(), mandar(fim))
    return pior


async def _medir_a_cada_quadro(pedir: Any) -> None:
    async def mandar(fim: float) -> None:
        i = 0
        while time.monotonic() < fim:
            i += 1
            await pedir(i)
            await asyncio.sleep(1 / 60)

    assert await _medir_o_laco(mandar) < TETO_DO_LACO_S


def _datagrama(indice: int, cor: tuple[int, int, int]) -> bytes:
    instrucao = {"type": "RGBUpdate", "parameters": [indice, *cor]}
    return json.dumps({"instructions": [instrucao]}).encode()


def _udp(mesa_i10: _Mesa, store: StateStore) -> UdpHandler:
    return UdpHandler(
        controller=mesa_i10.ctl,
        store=store,
        rate_limiter=RateLimiter(10_000, 10_000),
        jogadores=lambda: {mac: n for n, mac in enumerate(MACS, 1)},
    )


@pytest.mark.asyncio
async def test_sessenta_rgbupdate_por_segundo_nao_param_o_laco(mesa_i10: _Mesa) -> None:
    store = StateStore()
    udp = _udp(mesa_i10, store)
    ultimas: dict[str, tuple[int, int, int]] = {}
    enviadas: dict[str, list[float]] = {mac: [] for mac in MACS}

    async def pedir(i: int) -> None:
        for indice, mac in enumerate(MACS):
            cor = (i % 256, indice, 7)
            enviadas[mac].append(time.monotonic())
            udp.handle_datagram(_datagrama(indice, cor), ("127.0.0.1", 9))
            ultimas[mac] = cor

    await _medir_a_cada_quadro(pedir)
    await asyncio.to_thread(mesa_i10.esperar_a_luz)
    for mac in MACS:
        assert mesa_i10.nos[mac].cores[-1] == ultimas[mac]
    for mac in (MACS[1], MACS[3]):
        no = mesa_i10.nos[mac]
        assert len(no.cores) >= 0.5 * len(enviadas[mac])
    assert store.snapshot().counters.get("udp.applied.RGBUpdate", 0) >= 4


@pytest.mark.asyncio
async def test_o_led_da_extensao_pelo_ipc_nao_para_o_laco_e_responde_o_que_saiu(
    mesa_i10: _Mesa,
) -> None:
    handlers = _HandlersDaMesa(mesa_i10.ctl)
    respostas: list[dict[str, Any]] = []

    async def pedir(i: int) -> None:
        pede = {"rgb": [i % 256, 1, 2], "camada": CAMADA_DA_EXTENSAO}
        respostas.extend(await asyncio.gather(
            *(handlers._handle_led_set({**pede, "uniq": mac}) for mac in (MACS[0], MACS[2]))))

    await _medir_a_cada_quadro(pedir)
    assert respostas
    assert all(r["aplicado_em"] in ([MACS[0]], [MACS[2]]) for r in respostas)


async def _medir_a_cor_de_todos(mesa: _Mesa, pintar: Any) -> None:
    handlers = _HandlersDaMesa(mesa.ctl)
    handlers._uniqs_conectados = lambda: list(MACS)  # type: ignore[method-assign]
    aplicados: list[list[str]] = []

    async def pedir(i: int) -> None:
        aplicados.append(await pintar(handlers, (i % 256, 3, 4)))

    await _medir_a_cada_quadro(pedir)
    assert aplicados and all(sorted(a) == sorted(MACS) for a in aplicados)


@pytest.mark.asyncio
async def test_a_cor_de_todos_pela_janela_nao_para_o_laco_e_chega_aos_quatro(mesa_i10: _Mesa) -> None:
    async def pintar(handlers: Any, cor: Any) -> Any:
        return (await handlers._handle_led_set({"rgb": list(cor)}))["aplicado_em"]

    await _medir_a_cor_de_todos(mesa_i10, pintar)


@pytest.mark.asyncio
async def test_o_registro_de_todos_espera_as_quatro_escritas_sem_parar_o_laco(mesa_i10: _Mesa) -> None:
    await _medir_a_cor_de_todos(mesa_i10, lambda handlers, cor: handlers._registrar_em_todos(led=cor))


@pytest.mark.asyncio
async def test_o_soltar_da_extensao_espera_a_escrita_sem_parar_o_laco(mesa_i10: _Mesa) -> None:
    handlers = _HandlersDaMesa(mesa_i10.ctl)
    await asyncio.to_thread(mesa_i10.ctl.apply_output_for, MACS[0], OutputSpec(led=(9, 9, 9)))
    await handlers._handle_led_set(
        {"rgb": [1, 2, 3], "uniq": MACS[0], "camada": CAMADA_DA_EXTENSAO}
    )

    async def mandar(fim: float) -> None:
        resposta = await handlers._handle_led_set(
            {"uniq": MACS[0], "camada": CAMADA_DA_EXTENSAO, "soltar": True}
        )
        assert resposta["aplicado_em"] == [MACS[0]]

    pior = await _medir_o_laco(mandar)
    assert pior < TETO_DO_LACO_S
    assert mesa_i10.nos[MACS[0]].cores[-1] == (9, 9, 9)


@pytest.mark.asyncio
async def test_as_luzes_de_jogador_da_extensao_saem_sem_deixar_resto(mesa_i10: _Mesa) -> None:
    ctl, pedir = mesa_i10.ctl, _HandlersDaMesa(mesa_i10.ctl)._handle_led_player_set
    perfil, partida, pedidas = (tuple(n == q for n in range(5)) for q in range(3))
    await asyncio.to_thread(ctl.apply_output_for, MACS[0], OutputSpec(player_leds=perfil))
    await asyncio.to_thread(ctl.set_coop_outputs, {MACS[2]: OutputSpec(player_leds=partida)})
    for mac, antes, camada in (MACS[0], perfil, ["player_leds"]), (MACS[2], partida, []):
        for muda in {"bits": list(pedidas)}, {"soltar": True}:
            resposta = await pedir({"uniq": mac, "camada": CAMADA_DA_EXTENSAO, **muda})
            assert resposta["aplicado_em"] == [mac]
            assert ctl.camada_da_usuaria_de(mac) == camada
        await asyncio.to_thread(mesa_i10.esperar_a_luz)
        assert mesa_i10.nos[mac].numeros[-2:] == [pedidas, antes]


A_COR_DO_JOGADOR_NAO_LE_A_EXTENSAO = "D-2112-A-LUZ-DO-DANO-NASCE-NA-COR-DO-JOGADOR-MAIS-FORTE"


@pytest.mark.asyncio
async def test_a_cor_do_jogador_e_a_do_servico_sem_a_camada_da_extensao(mesa_i10: _Mesa) -> None:
    from hefesto_dualsense4unix.mods.porta import luz_forte_no_servico

    ctl = mesa_i10.ctl
    handlers = _HandlersDaMesa(ctl)
    assert ctl.resolved_led_for(MACS[1], camadas=False) is None
    await asyncio.to_thread(ctl.apply_output_for, MACS[0], OutputSpec(led=(9, 9, 200)))
    await handlers._handle_led_set(
        {"rgb": [255, 0, 0], "uniq": MACS[0], "camada": CAMADA_DA_EXTENSAO}
    )
    assert ctl.resolved_led_for(MACS[0]) == (255, 0, 0)
    assert ctl.resolved_led_for(MACS[0], camadas=False) == (9, 9, 200)
    entradas = [{"uniq": u, "connected": True} for u in MACS[:2]]
    handlers._enrich_controllers_per_controller(entradas, None, entradas=False)
    assert entradas[0]["lightbar_rgb"] == [255, 0, 0]
    assert [e["luz_forte_do_jogador"] for e in entradas] == ["#4d4dff", None]
    assert luz_forte_no_servico(SimpleNamespace(controller=ctl), MACS[0], 1) == "#4d4dff"


@pytest.mark.asyncio
async def test_o_estado_diz_as_luzes_do_numero_que_o_aparelho_recebeu(mesa_i10: _Mesa) -> None:
    from hefesto_dualsense4unix.core.led_control import player_led_pattern

    ctl = mesa_i10.ctl
    for n, mac in enumerate(MACS, 1):
        await asyncio.to_thread(
            ctl.apply_output_for, mac, OutputSpec(player_leds=player_led_pattern(n))
        )
    coop = {MACS[3]: OutputSpec(player_leds=player_led_pattern(2))}
    await asyncio.to_thread(ctl.set_coop_outputs, coop)
    mesa_i10.esperar_a_luz()
    entradas = [{"uniq": u, "connected": True} for u in MACS]
    _HandlersDaMesa(ctl)._enrich_controllers_per_controller(entradas, None, entradas=False)
    recebidas = [list(mesa_i10.nos[mac].numeros[-1]) for mac in MACS]
    assert [e["luzes_do_numero"] for e in entradas] == recebidas
    assert recebidas == [list(player_led_pattern(n)) for n in (1, 2, 3, 2)]
    sem_controle = [{"uniq": None, "connected": True}]
    _HandlersDaMesa(ctl)._enrich_controllers_per_controller(sem_controle, None, entradas=False)
    assert sem_controle[0]["luzes_do_numero"] is None


@pytest.mark.asyncio
async def test_a_cor_que_nao_saiu_conta_o_erro_do_udp_e_a_resposta_do_ipc_nao_afirma() -> None:
    mesa_i10 = _Mesa(quebrados=(True, False, False, False))
    try:
        store = StateStore()
        udp = _udp(mesa_i10, store)
        udp.handle_datagram(_datagrama(0, (5, 5, 5)), ("127.0.0.1", 9))
        udp.handle_datagram(_datagrama(1, (6, 6, 6)), ("127.0.0.1", 9))
        resposta = await _HandlersDaMesa(mesa_i10.ctl)._handle_led_set(
            {"rgb": [4, 4, 4], "uniq": MACS[0], "camada": CAMADA_DA_EXTENSAO}
        )
        await asyncio.to_thread(mesa_i10.esperar_a_luz)
        assert resposta["aplicado_em"] == []
        assert store.snapshot().counters.get("udp.error.RGBUpdate", 0) >= 1
        assert mesa_i10.nos[MACS[1]].cores[-1] == (6, 6, 6)
    finally:
        mesa_i10.fechar()


def test_o_vigia_reafirma_os_controles_em_paralelo_fora_do_laco() -> None:
    mesa_i10 = _Mesa(atrasos=(0.5,) * 4)

    def _cronometrar(alvos: tuple[str, ...]) -> tuple[float, dict[str, bool]]:
        inicio = time.monotonic()
        resultado = mesa_i10.ctl.reafirmar_barra_e_numero(alvos)
        return time.monotonic() - inicio, resultado

    try:
        so_p3, _ = _cronometrar((MACS[2],))
        so_p4, _ = _cronometrar((MACS[3],))
        juntos, resultado = _cronometrar((MACS[2], MACS[3]))
    finally:
        mesa_i10.fechar()
    assert set(resultado.values()) == {True}
    assert so_p3 > 0.3 and so_p4 > 0.3
    assert juntos < 0.75 * (so_p3 + so_p4)


def test_o_aviso_de_modo_devolve_a_cor_pela_fila(mesa_i10: _Mesa) -> None:
    inicio = time.monotonic()
    devolvidos = mesa_i10.ctl.restaurar_lightbar_do_perfil()
    assert time.monotonic() - inicio < 0.2
    assert devolvidos == 4
    mesa_i10.esperar_a_luz()
    assert all(no.cores for no in mesa_i10.nos.values())


@pytest.mark.asyncio
async def test_o_led_de_todos_do_backend_nao_para_o_laco_e_chega_aos_quatro(mesa_i10: _Mesa) -> None:
    bits = (True, False, True, False, True)

    async def pedir(i: int) -> None:
        mesa_i10.ctl.set_led((i % 256, 1, 7))
        mesa_i10.ctl.set_player_leds(bits if i % 2 else (False, True, False, True, False))

    await _medir_a_cada_quadro(pedir)
    mesa_i10.ctl.set_led((9, 8, 7))
    mesa_i10.ctl.set_player_leds(bits)
    await asyncio.to_thread(mesa_i10.esperar_a_luz)
    for mac in MACS:
        assert mesa_i10.nos[mac].cores[-1] == (9, 8, 7)
        assert mesa_i10.nos[mac].numeros[-1] == bits


@pytest.mark.asyncio
async def test_o_padrao_de_todos_do_backend_nao_para_o_laco(mesa_i10: _Mesa) -> None:
    bits = (False, True, False, True, False)

    async def pedir(i: int) -> None:
        mesa_i10.ctl.apply_output_defaults(OutputSpec(led=(i % 256, 2, 3), player_leds=bits))

    await _medir_a_cada_quadro(pedir)
    await asyncio.to_thread(mesa_i10.esperar_a_luz)
    assert all(no.numeros and no.numeros[-1] == bits for no in mesa_i10.nos.values())


def test_o_aceso_e_o_apagado_do_aviso_de_modo_saem_os_dois_pela_fila(mesa_i10: _Mesa) -> None:
    mesa_i10.ctl.pintar_lightbar_sem_lembrar((200, 0, 0))
    mesa_i10.ctl.pintar_lightbar_sem_lembrar((0, 0, 0))
    mesa_i10.esperar_a_luz()
    for no in mesa_i10.nos.values():
        assert no.cores[-2:] == [(200, 0, 0), (0, 0, 0)]


def test_a_cor_de_todos_com_o_nó_lento_volta_antes_da_escrita(mesa_i10: _Mesa) -> None:
    inicio = time.monotonic()
    mesa_i10.ctl.set_led((1, 2, 3))
    assert time.monotonic() - inicio < 0.2
    mesa_i10.esperar_a_luz()
    assert all(no.cores[-1] == (1, 2, 3) for no in mesa_i10.nos.values())


@pytest.mark.asyncio
async def test_o_rgbupdate_e_o_playerled_sem_endereco_do_udp_nao_param_o_laco(mesa_i10: _Mesa) -> None:
    store = StateStore()
    udp = UdpHandler(
        controller=mesa_i10.ctl, store=store, rate_limiter=RateLimiter(10_000, 10_000),
        jogadores=lambda: {},
    )
    mesa_i10.ctl.is_connected = lambda: True  # type: ignore[method-assign]

    def _mandar(tipo: str, parametros: list[int]) -> None:
        instrucao = {"type": tipo, "parameters": parametros}
        udp.handle_datagram(json.dumps({"instructions": [instrucao]}).encode(), ("127.0.0.1", 9))

    async def pedir(i: int) -> None:
        _mandar("RGBUpdate", [0, i % 256, 4, 5])
        _mandar("PlayerLED", [0, 0b00100 if i % 2 else 0b01010])

    await _medir_a_cada_quadro(pedir)
    _mandar("RGBUpdate", [0, 9, 8, 7])
    _mandar("PlayerLED", [0, 0b10101])
    await asyncio.to_thread(mesa_i10.esperar_a_luz)
    for mac in MACS:
        assert mesa_i10.nos[mac].cores[-1] == (9, 8, 7)
        assert mesa_i10.nos[mac].numeros[-1] == (True, False, True, False, True)


def _linha(tamanho: int) -> bytes:
    base = {"jsonrpc": "2.0", "id": 7, "method": "daemon.status", "padding": ""}
    vazio = len(json.dumps(base)) + 1
    base["padding"] = "a" * (tamanho - vazio)
    linha = (json.dumps(base) + "\n").encode("utf-8")
    assert len(linha) == tamanho
    return linha


@pytest.fixture
async def servidor(tmp_path: Path) -> AsyncIterator[tuple[IpcServer, Path]]:
    caminho = tmp_path / "s.sock"
    srv = IpcServer(
        controller=None,  # type: ignore[arg-type]
        store=StateStore(),
        profile_manager=None,  # type: ignore[arg-type]
        socket_path=caminho,
    )
    await srv.start()
    try:
        yield srv, caminho
    finally:
        await srv.stop()


async def _enviar(caminho: Path, linha: bytes) -> bytes:
    leitor, escritor = await asyncio.open_unix_connection(str(caminho))
    try:
        escritor.write(linha)
        await escritor.drain()
        return await asyncio.wait_for(leitor.readline(), timeout=5)
    finally:
        escritor.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "tamanho",
    [MAX_PAYLOAD_BYTES + 1, 70_000, 200_000, 2_000_000],
)
async def test_pedido_acima_do_teto_recebe_o_erro(
    servidor: tuple[IpcServer, Path], tamanho: int
) -> None:
    _srv, caminho = servidor
    with structlog.testing.capture_logs() as registros:
        leitor, escritor = await asyncio.open_unix_connection(str(caminho))
        try:
            escritor.write(_linha(tamanho))
            await escritor.drain()
            resposta = await asyncio.wait_for(leitor.readline(), timeout=5)
            if tamanho > MAX_PAYLOAD_BYTES + 1024:
                assert await asyncio.wait_for(leitor.read(), timeout=5) == b""
            else:
                escritor.write(b'{"jsonrpc": "2.0", "id": 8, "method": "daemon.status"}\n')
                await escritor.drain()
                assert "result" in json.loads(await asyncio.wait_for(leitor.readline(), timeout=5))
        finally:
            escritor.close()
        await asyncio.sleep(0.05)
    assert resposta
    corpo = json.loads(resposta)
    assert corpo["error"]["code"] == CODE_INVALID_REQUEST
    assert str(MAX_PAYLOAD_BYTES) in corpo["error"]["message"]
    eventos = [r["event"] for r in registros]
    assert "ipc_payload_excede_limite" in eventos
    assert "ipc_client_error" not in eventos


@pytest.mark.asyncio
async def test_pedido_de_60_mil_segue_atendido(servidor: tuple[IpcServer, Path]) -> None:
    _srv, caminho = servidor
    resposta = await _enviar(caminho, _linha(60_000))
    corpo = json.loads(resposta)
    assert corpo.get("error", {}).get("code") != CODE_INVALID_REQUEST
    assert "result" in corpo


@pytest.mark.asyncio
async def test_a_conexao_fecha_depois_do_erro_e_a_seguinte_e_atendida(
    servidor: tuple[IpcServer, Path],
) -> None:
    _srv, caminho = servidor
    leitor, escritor = await asyncio.open_unix_connection(str(caminho))
    escritor.write(_linha(300_000))
    await escritor.drain()
    erro = json.loads(await asyncio.wait_for(leitor.readline(), timeout=5))
    assert erro["error"]["code"] == CODE_INVALID_REQUEST
    assert await asyncio.wait_for(leitor.readline(), timeout=5) == b""
    escritor.close()
    seguinte = json.loads(await _enviar(caminho, _linha(1_000)))
    assert "result" in seguinte


@pytest.mark.asyncio
async def test_a_porta_da_caixa_tambem_responde(servidor: tuple[IpcServer, Path]) -> None:
    srv, _caminho = servidor
    resposta = await _enviar(srv.socket_da_caixa, _linha(70_000))
    assert json.loads(resposta)["error"]["code"] == CODE_INVALID_REQUEST


@pytest.mark.asyncio
async def test_as_duas_portas_abrem_com_o_limite_do_teto_mais_a_folga(tmp_path: Path) -> None:
    limites: list[int] = []
    srv = IpcServer(
        controller=None,  # type: ignore[arg-type]
        store=StateStore(),
        profile_manager=None,  # type: ignore[arg-type]
        socket_path=tmp_path / "s.sock",
    )
    original = srv._serve_client

    async def espiao(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter, *args: Any, **kwargs: Any
    ) -> None:
        limites.append(getattr(reader, "_limit"))  # noqa: B009
        await original(reader, writer, *args, **kwargs)

    srv._serve_client = espiao  # type: ignore[method-assign]
    await srv.start()
    try:
        for caminho in (tmp_path / "s.sock", srv.socket_da_caixa):
            leitor, escritor = await asyncio.open_unix_connection(str(caminho))
            escritor.write(_linha(1_000))
            await escritor.drain()
            await asyncio.wait_for(leitor.readline(), timeout=5)
            escritor.close()
    finally:
        await srv.stop()
    assert limites == [MAX_PAYLOAD_BYTES + 1024] * 2


JOGO = "steam_app_1"


def _servico(pid: int, pasta: Path) -> leitor.ServicoDoLeitor:
    chaves = leitor.ChavesDaMemoria(pasta / "chaves.json")
    chaves.gravar(JOGO, True)
    return leitor.ServicoDoLeitor(pid, JOGO, chaves, buildid="100")


def _ler(endereco: float, faixa: Any = None) -> dict[str, Any]:
    pedido: dict[str, Any] = {"verbo": "ler", "entradas": [
        {"nome": "vida", "cadeia_de_ponteiros": [endereco], "tipo": "i32", "hz": 30}]}
    if faixa is not None:
        pedido["faixa"] = faixa
    return pedido


@pytest.mark.parametrize(("pedido", "frase"), [
    ({"verbo": "varrer", "tipo": "i32", "valor": 1.5}, "não cabe no tipo «i32»"),
    ({"verbo": "varrer", "tipo": "u8", "valor": 300}, "não cabe no tipo «u8»"),
    ({"verbo": "varrer", "tipo": "u8", "valor": "3"}, "não é um número"),
])
def test_o_valor_fora_do_tipo_recusa_e_o_pedido_seguinte_e_atendido(
        filho, tmp_path, pedido, frase) -> None:
    proc, valor, _ = filho
    servico = _servico(proc.pid, tmp_path)
    assert frase in servico.atender(pedido)["recusa"]
    assert servico.atender(_ler(valor))["valores"]["vida"] == VALOR


def test_a_faixa_que_nao_e_numero_recusa_e_o_pedido_seguinte_e_atendido(
        filho, tmp_path) -> None:
    proc, valor, _ = filho
    servico = _servico(proc.pid, tmp_path)
    assert "faixa de versões" in servico.atender(_ler(valor, {"min": "abc"}))["recusa"]
    assert servico.atender(_ler(valor, {"min": 50}))["valores"]["vida"] == VALOR


def test_o_refino_fora_do_tipo_recusa_e_a_varredura_segue(
        filho, tmp_path) -> None:
    proc, _, _ = filho
    servico = _servico(proc.pid, tmp_path)
    token = servico.atender({"verbo": "varrer", "tipo": "i32", "valor": VALOR})["token"]
    refino = {"verbo": "refinar", "token": token, "comparacao": "igual", "valor": 1.5}
    assert "não cabe no tipo «i32»" in servico.atender(refino)["recusa"]
    assert servico.atender({**refino, "valor": VALOR})["contagem"] >= 1


def test_a_cadeia_infinita_recusa_e_o_pedido_seguinte_e_atendido(
        filho, tmp_path) -> None:
    proc, valor, _ = filho
    servico = _servico(proc.pid, tmp_path)
    assert "linha da receita" in servico.atender(_ler(float("inf")))["recusa"]
    assert servico.atender(_ler(valor))["valores"]["vida"] == VALOR


def test_o_fracionario_cabe_so_nos_tipos_de_ponto_flutuante() -> None:
    assert leitor.valor_do_tipo("f32", 1.5) == 1.5
    assert leitor.valor_do_tipo("i8", -128) == -128
    for tipo, valor in (("i8", 128), ("u64", -1), ("f32", 1e300), ("i32", True)):
        with pytest.raises(leitor.LeituraRecusadaError):
            leitor.valor_do_tipo(tipo, valor)


def test_o_erro_que_escapa_do_pedido_vira_recusa_com_linha_no_diario(
        filho, tmp_path, monkeypatch, caplog) -> None:
    proc, valor, _ = filho
    servico = _servico(proc.pid, tmp_path)
    original = leitor.processo_do_jogo
    monkeypatch.setattr(leitor, "processo_do_jogo", lambda *a: 1 / 0)
    with caplog.at_level(logging.WARNING, logger=leitor.logger.name):
        assert "recusa" in servico.atender({"verbo": "varrer", "tipo": "i32", "valor": 7})
    assert [r.exc_info[0] for r in caplog.records if r.exc_info] == [ZeroDivisionError]
    monkeypatch.setattr(leitor, "processo_do_jogo", original)
    assert servico.atender(_ler(valor))["valores"]["vida"] == VALOR


curto = _base.curto


CABO = "aa:bb:cc:dd:ee:01"


RADIO = "aa:bb:cc:dd:ee:02"


PEDIDOS_i13 = 200


class _MesaDeDois(FakeController):
    def set_rumble_for(self, uniq: str, weak: int, strong: int) -> bool:
        return True


def _o_proc(raiz: Path, pid: int, *argv: str) -> None:
    pasta = raiz / str(pid)
    pasta.mkdir(parents=True)
    (pasta / "cmdline").write_bytes(b"\0".join(a.encode() for a in argv) + b"\0")


@pytest.fixture
def proc_de_mentira(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    raiz = tmp_path / "proc"
    raiz.mkdir()
    _o_proc(raiz, 4001, "/usr/bin/python3", "-u", "/opt/jogo/o_jogo.py", "--tela")
    _o_proc(raiz, 4002, "/usr/bin/steam_ajudante", "--x")
    monkeypatch.setattr(ipc_handlers, "_PROC", str(raiz))
    return raiz


@pytest.fixture
async def servidor_i13(tmp_path: Path) -> AsyncIterator[IpcServer]:
    fc = _MesaDeDois(transport="usb")
    fc.connect()
    store = StateStore()
    store.update_controller_state(
        ControllerState(battery_pct=75, l2_raw=0, r2_raw=0, connected=True, transport="usb")
    )
    server = IpcServer(
        controller=fc,
        store=store,
        profile_manager=ProfileManager(controller=fc, store=store),
        socket_path=tmp_path / "s.sock",
    )
    await server.start()
    try:
        yield server
    finally:
        await server.stop()


def _pares_em_ordem(pids: list[int | None]) -> Any:
    fila = list(pids)

    def par(_writer: Any) -> int | None:
        return fila.pop(0) if fila else None

    return par


def _linhas_de_vibracao(diario: list[Any]) -> list[Mapping[str, Any]]:
    return [e for e in diario if str(e.get("event", "")).startswith("vibracao_pedida")]


async def test_o_diario_diz_os_dois_chamadores_e_a_contagem_sem_crescer(
    servidor_i13: IpcServer, proc_de_mentira: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ipc_server, "_o_par_do_soquete", _pares_em_ordem([4001, 4002]))
    with capture_logs() as diario:
        async with (
            IpcClient.connect(servidor_i13.socket_path) as jogo,
            IpcClient.connect(servidor_i13.socket_path) as ajudante,
        ):
            for _ in range(PEDIDOS_i13):
                resposta = await jogo.call("rumble.set", {"weak": 0, "strong": 0, "uniq": CABO})
                await ajudante.call("rumble.set", {"weak": 0, "strong": 0, "uniq": RADIO})
    assert resposta["status"] == "ok" and resposta["weak"] == 0
    linhas = _linhas_de_vibracao(diario)
    assert len(linhas) <= 2 * 10
    primeiras = {
        (e["chamador"], e["controle"]) for e in linhas if e["event"] == "vibracao_pedida_por"
    }
    assert primeiras == {
        ("o_jogo.py", "aa:bb:cc:00:00:01"),
        ("steam_ajudante", "aa:bb:cc:00:00:02"),
    }
    contagens = [e["repeticoes"] for e in linhas if e["event"] == "vibracao_pedida_repetida"]
    assert max(contagens) >= PEDIDOS_i13 // 2
    texto = repr(linhas)
    assert "dd:ee" not in texto


async def test_mudar_o_par_escreve_outra_linha_e_fecha_a_contagem(
    servidor_i13: IpcServer, proc_de_mentira: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ipc_server, "_o_par_do_soquete", _pares_em_ordem([4001]))
    with capture_logs() as diario:
        async with IpcClient.connect(servidor_i13.socket_path) as jogo:
            for _ in range(6):
                await jogo.call("rumble.set", {"weak": 0, "strong": 0, "uniq": CABO})
            await jogo.call("rumble.set", {"weak": 90, "strong": 10, "uniq": CABO})
            await jogo.call("rumble.stop", {"uniq": CABO})
            await jogo.call("rumble.passthrough", {"enabled": True, "uniq": CABO})
            await jogo.call("rumble.motores.set", {"forte_pct": 80, "uniq": CABO})
    linhas = _linhas_de_vibracao(diario)
    eventos = [(e["event"], e["pedido"], e.get("repeticoes")) for e in linhas]
    assert eventos[:4] == [
        ("vibracao_pedida_por", "rumble.set", None),
        ("vibracao_pedida_repetida", "rumble.set", 2),
        ("vibracao_pedida_repetida", "rumble.set", 4),
        ("vibracao_pedida_repetida", "rumble.set", 5),
    ]
    assert [e[1] for e in eventos if e[0] == "vibracao_pedida_por"] == [
        "rumble.set", "rumble.set", "rumble.stop", "rumble.passthrough", "rumble.motores.set",
    ]


async def test_par_ilegivel_vale_desconhecido_e_nao_atrasa(
    servidor_i13: IpcServer, proc_de_mentira: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ipc_server, "_o_par_do_soquete", _pares_em_ordem([None, 999_999]))
    with capture_logs() as diario:
        for _ in range(2):
            async with IpcClient.connect(servidor_i13.socket_path) as cliente:
                inicio = time.perf_counter()
                resposta = await cliente.call("rumble.set", {"weak": 0, "strong": 0, "uniq": CABO})
                assert time.perf_counter() - inicio < 1.0
            assert resposta["status"] in {"ok", "recusado"}
    nomes = [e["chamador"] for e in _linhas_de_vibracao(diario)]
    assert nomes == ["desconhecido", "desconhecido"]


async def test_o_par_de_verdade_do_soquete_e_este_processo(servidor_i13: IpcServer) -> None:
    with capture_logs() as diario:
        async with IpcClient.connect(servidor_i13.socket_path) as cliente:
            await cliente.call("rumble.set", {"weak": 0, "strong": 0, "uniq": CABO})
    (linha,) = _linhas_de_vibracao(diario)
    assert linha["pid"] == os.getpid()
    assert linha["chamador"] == ipc_handlers.nome_do_processo(os.getpid())
    assert linha["chamador"] != "desconhecido"


async def test_a_extensao_pela_porta_sai_com_o_pid_do_par(
    servidor_i13: IpcServer, curto: Path
) -> None:
    async def escritor(metodo: str, pedido: dict[str, Any]) -> Any:
        return await servidor_i13._handlers[metodo](pedido)

    porta = Porta(curto / "mods.sock", EventBus(), escritor=escritor,
                  o_jogo_escreve=lambda uniq, canal: False, uniq_do_posto=lambda: CABO,
                  arbitro=lambda: fonte, apelidos=ApelidosQueLembram())
    fonte = tv.FonteDeFora(tv.Teto())
    await porta.iniciar()
    porta.registrar("ficha", "lanc", os.getpid(), ["escrever:vibracao"])
    cliente = _base._Cliente(curto / "mods.sock")
    try:
        with capture_logs() as diario:
            await asyncio.to_thread(cliente.pedir, "mod.ola", {"ficha": "ficha"})
            feito = await asyncio.to_thread(
                cliente.pedir, "vibracao.set", {"uniq": RADIO, "fraco": 0, "forte": 0})
    finally:
        cliente.fechar()
        await porta.parar()
    assert "error" not in feito
    (linha,) = [e for e in _linhas_de_vibracao(diario) if e["event"] == "vibracao_pedida_por"]
    assert linha["pid"] == os.getpid()
    assert linha["chamador"] == ipc_handlers.nome_do_processo(os.getpid()) != "interno"


async def test_o_pedido_de_dentro_do_servico_se_chama_interno(servidor_i13: IpcServer) -> None:
    with capture_logs() as diario:
        await servidor_i13._handlers["rumble.set"]({"weak": 0, "strong": 0, "uniq": RADIO})
    (linha,) = _linhas_de_vibracao(diario)
    assert (linha["chamador"], linha["pid"]) == ("interno", None)


def test_o_nome_do_interpretador_e_o_script_ou_o_modulo(
    proc_de_mentira: Path,
) -> None:
    _o_proc(proc_de_mentira, 4010, "python3.12", "-m", "hefesto_dualsense4unix.cli.app", "x")
    assert ipc_handlers.nome_do_processo(4001) == "o_jogo.py"
    assert ipc_handlers.nome_do_processo(4002) == "steam_ajudante"
    assert ipc_handlers.nome_do_processo(4010) == "hefesto_dualsense4unix.cli.app"
    assert ipc_handlers.nome_do_processo(None) == "desconhecido"
    assert ipc_handlers.nome_do_processo(31_999_999) == "desconhecido"


def test_o_par_do_soquete_ilegivel_vale_none_sem_levantar() -> None:
    sem_soquete = SimpleNamespace(get_extra_info=lambda _chave: None)
    assert ipc_server._o_par_do_soquete(sem_soquete) is None
    fechado = socket.socket(socket.AF_UNIX)
    fechado.close()
    com_fechado = SimpleNamespace(get_extra_info=lambda _chave: fechado)
    assert ipc_server._o_par_do_soquete(com_fechado) is None


@pytest.fixture
def sem_socket(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ipc_client, "ipc_socket_path", lambda: tmp_path / "nao-existe.sock")


@pytest.mark.usefixtures("sem_socket")
@pytest.mark.parametrize(
    "erro", [PermissionError(13, "negado"), ConnectionResetError(104, "caiu")],
    ids=["socket-de-outro-dono", "conexao-caida"],
)
@pytest.mark.parametrize("comando", [["speaker", "status"], ["mouse", "status"]],
                         ids=["speaker", "mouse"])
def test_so_o_socket_ausente_ou_recusado_diz_que_o_servico_parou(
    monkeypatch: pytest.MonkeyPatch, erro: OSError, comando: list[str]
) -> None:
    def _falha(*_a: object, **_k: object) -> None:
        raise erro

    monkeypatch.setattr(ipc_bridge, "_run_call", _falha)
    resultado = runner.invoke(app, comando)

    assert resultado.exit_code == 1
    assert "parado" not in resultado.output
    assert "sem resposta a tempo" in resultado.output


@pytest.mark.usefixtures("sem_socket")
def test_toda_acao_aceita_pelo_mic_aparece_na_mensagem_de_acao_invalida() -> None:
    resultado = runner.invoke(app, ["mic", "inexistente"])

    assert resultado.exit_code == 2
    dita = " ".join(resultado.output.split())
    aceitas = {
        *cmd_mic._ACTION_FLAG, *cmd_mic._ACOES_FIRMWARE, *cmd_mic._ACOES_LED,
        *cmd_mic._ACOES_BT, *cmd_mic._ACOES_DE_VALOR,
    }
    assert {"canal", "volume", "led-on", "bt-status", "release"} <= aceitas
    faltam = [acao for acao in sorted(aceitas) if acao not in dita]
    assert not faltam


NOMES = ("Cosmic Red", "Starlight Blue", "Nova Pink", "Volcanic Red")


def _controle(i: int, l2: int = 0) -> dict[str, Any]:
    return {
        "index": i, "connected": True, "transport": TRANSPORTES[i], "uniq": f"aabbcc00000{i}",
        "player_slot": i + 1, "modelo": NOMES[i], "nome_declarado": None,
        "battery_pct": 90 - 20 * i, "battery_state": "discharging",
        "inputs": {"lx": 128, "ly": 128, "rx": 128, "ry": 128, "l2_raw": l2, "r2_raw": 0,
                   "buttons": []},
    }


def _estado(n: int, l2: int = 0) -> dict[str, Any]:
    controles = [_controle(i, l2) for i in range(n)] or [
        {"connected": False, "transport": None, "is_primary": False}
    ]
    return {
        "connected": n > 0, "transport": TRANSPORTES[0] if n else None,
        "active_profile": "Ensaio", "battery_pct": 90 if n else None, "controllers": controles,
    }


class _Servico(_Servidor):
    estado: dict[str, Any]

    def _atender(self, conexao: socket.socket) -> None:
        self._abertas.append(conexao)
        for linha in conexao.makefile("rb"):
            pedido = json.loads(linha)
            self.pedidos.append(pedido["method"])
            if pedido["method"] == "daemon.state_full":
                corpo: dict[str, Any] = {"result": self.estado}
            elif pedido["method"] == "daemon.status":
                topo = {k: v for k, v in self.estado.items() if k != "controllers"}
                corpo = {"result": topo}
            elif pedido["method"] == "profile.list":
                corpo = {"result": {"profiles": []}}
            else:
                corpo = {"error": {"code": -32601, "message": "método desconhecido"}}
            resposta = {"jsonrpc": "2.0", "id": pedido["id"], **corpo}
            with contextlib.suppress(OSError):
                conexao.sendall(json.dumps(resposta).encode() + b"\n")


@pytest.fixture
def servico(monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    pasta = Path(tempfile.mkdtemp(prefix="hf", dir="/tmp"))
    caminho = pasta / "s.sock"
    monkeypatch.setattr(ipc_client, "ipc_socket_path", lambda: caminho)
    subidos: list[_Servico] = []

    def subir(n: int, l2: int = 0) -> _Servico:
        subidos.append(_Servico(caminho, estado=_estado(n, l2)))
        return subidos[-1]

    try:
        yield subir
    finally:
        for s in subidos:
            s.parar()
        with contextlib.suppress(OSError):
            caminho.unlink()
            pasta.rmdir()


@pytest.mark.parametrize("n", [0, 1, 4])
def test_o_status_mostra_uma_linha_por_controle(servico: Any, n: int) -> None:
    servico(n)

    dados = json.loads(runner.invoke(app, ["status", "--json"]).stdout)
    assert dados["active_profile"] == "Ensaio"
    assert len(dados["controllers"]) == n

    texto = runner.invoke(app, ["status"])
    assert texto.exit_code == 0
    assert texto.output.count("Controle ") == n
    for i in range(n):
        assert NOMES[i] in texto.output
        assert f"{90 - 20 * i}%" in texto.output
    assert texto.output.count("USB") == min(n, 2) and texto.output.count("BT") == max(n - 2, 0), "plataforma.inventario"


@pytest.mark.parametrize("n", [1, 4])
def test_a_bateria_mostra_a_carga_de_cada_controle(servico: Any, n: int) -> None:
    servico(n)

    dados = json.loads(runner.invoke(app, ["battery", "--json"]).stdout)
    assert [c["bateria"] for c in dados["controllers"]] == [90 - 20 * i for i in range(n)]

    texto = runner.invoke(app, ["battery"])
    assert texto.exit_code == 0
    assert [linha for linha in texto.output.splitlines() if "%" in linha] == [
        f"Controle {i + 1} ({NOMES[i]}): {90 - 20 * i}%" for i in range(n)
    ]


def test_sem_controle_a_lista_do_json_sai_vazia_e_o_rc_e_zero(servico: Any) -> None:
    servico(0)
    for comando in ("status", "battery"):
        resultado = runner.invoke(app, [comando, "--json"])
        assert resultado.exit_code == 0
        assert json.loads(resultado.stdout)["controllers"] == []


def test_o_doctor_quiet_nao_imprime_o_que_esta_certo() -> None:
    resultado = runner.invoke(app, ["doctor", "--perfis", "--quiet"])
    assert resultado.exit_code == 0
    assert "[ OK ]" not in resultado.output
    assert "== perfis" not in resultado.output

    cheio = runner.invoke(app, ["doctor", "--perfis"])
    assert "[ OK ] perfis coerentes entre si" in cheio.output


def test_o_doctor_e_a_lista_de_perfis_falam_json() -> None:
    _salvar_o_ensaio()

    doctor = json.loads(runner.invoke(app, ["doctor", "--perfis", "--json"]).stdout)
    assert doctor and {"bloco", "tag", "mensagem"} <= set(doctor[0])
    assert any(linha["tag"] == "OK" for linha in doctor)

    perfis = json.loads(runner.invoke(app, ["profile", "list", "--json"]).stdout)
    assert [p["nome"] for p in perfis] == ["Ensaio"]


@pytest.mark.asyncio
async def test_a_interface_de_terminal_mantem_uma_conexao_e_mostra_os_valores_vivos(
    servico: Any,
) -> None:
    from hefesto_dualsense4unix.tui.app import HefestoApp

    quatro = servico(4, l2=200)

    async with HefestoApp().run_test(headless=True) as pilot:
        fim = time.monotonic() + 5
        while quatro.pedidos.count("daemon.state_full") <= 5 and time.monotonic() < fim:
            await asyncio.sleep(0.05)
        await pilot.pause()
        barras = [w for w in pilot.app.screen.query(TriggerBar)]
        assert len(barras) == 8
        assert all(b.value == 200 for b in barras if b.side_label == "L2")
        assert quatro.pedidos.count("daemon.state_full") > 5

    assert quatro.conexoes == 1


CABO_i16, RADIO_i16 = "cabo", "rádio"


MESAS = {
    "p1-cabo": {"aa:bb:cc:00:00:01": CABO_i16},
    "p2-radio": {"aa:bb:cc:00:00:02": RADIO_i16},
    "p1-cabo-p3-radio": {"aa:bb:cc:00:00:01": CABO_i16, "aa:bb:cc:00:00:03": RADIO_i16},
    "quatro-misturados": {
        "aa:bb:cc:00:00:01": RADIO_i16,
        "aa:bb:cc:00:00:02": CABO_i16,
        "aa:bb:cc:00:00:03": RADIO_i16,
        "aa:bb:cc:00:00:04": CABO_i16,
    },
}


class _DaemonDoDesfecho:
    def __init__(
        self, respostas: dict[str, Any] | None = None, erro: BaseException | None = None
    ) -> None:
        self.respostas = respostas or {}
        self.erro = erro
        self.chamadas: list[tuple[str, dict[str, Any]]] = []

    @asynccontextmanager
    async def connect(self, *_a: Any, **_k: Any) -> AsyncIterator[_DaemonDoDesfecho]:
        if isinstance(self.erro, (FileNotFoundError, ConnectionError, OSError)):
            raise self.erro
        yield self

    async def call(self, metodo: str, params: dict[str, Any] | None = None, **_k: Any) -> Any:
        self.chamadas.append((metodo, dict(params or {})))
        if isinstance(self.erro, ipc_client.IpcError):
            raise self.erro
        return self.respostas.get(metodo, {})


@pytest.fixture
def daemon(monkeypatch: pytest.MonkeyPatch) -> Any:
    def _preparar(
        respostas: dict[str, Any] | None = None, erro: BaseException | None = None
    ) -> _DaemonDoDesfecho:
        falso = _DaemonDoDesfecho(respostas, erro)
        monkeypatch.setattr(ipc_client.IpcClient, "connect", falso.connect)
        return falso

    return _preparar


def _roda(*argumentos: str) -> Any:
    return CliRunner().invoke(app, list(argumentos), catch_exceptions=False)


@pytest.mark.parametrize("mesa", MESAS)
def test_o_reset_da_barra_conta_cada_controle_do_cabo_e_do_radio(daemon: Any, mesa: str) -> None:
    enviados = {chave: transporte == CABO_i16 for chave, transporte in MESAS[mesa].items()}
    falso = daemon({"lightbar.reset": {"enviados": enviados}})
    feito = _roda("lightbar-reset")
    assert falso.chamadas == [("lightbar.reset", {})]
    for chave, ok in enviados.items():
        assert f"{chave}: {'enviado' if ok else 'falhou'}" in feito.output
    assert ("Olhe a barra de luz agora" in feito.output) == any(enviados.values())
    assert feito.exit_code == 0


def test_o_reset_da_barra_num_controle_so_leva_o_uniq(daemon: Any) -> None:
    falso = daemon({"lightbar.reset": {"enviados": {"aa:bb:cc:00:00:03": True}}})
    feito = _roda("lightbar-reset", "--uniq", "aa:bb:cc:00:00:03")
    assert falso.chamadas == [("lightbar.reset", {"uniq": "aa:bb:cc:00:00:03"})]
    assert feito.exit_code == 0


@pytest.mark.parametrize("corpo", [{"enviados": {}}, {"enviados": "x"}, ["nada"]])
def test_o_reset_sem_controle_aberto_sai_com_um(daemon: Any, corpo: Any) -> None:
    daemon({"lightbar.reset": corpo})
    feito = _roda("lightbar-reset")
    assert feito.exit_code == 1
    assert "Nenhum controle com handle aberto" in feito.output


def test_o_reset_so_com_falhas_nao_manda_olhar_a_barra(daemon: Any) -> None:
    daemon({"lightbar.reset": {"enviados": {"aa:bb:cc:00:00:01": False}}})
    feito = _roda("lightbar-reset")
    assert feito.exit_code == 0
    assert "falhou" in feito.output and "Olhe a barra" not in feito.output


def test_o_reset_recusado_pelo_daemon_sai_com_dois(daemon: Any) -> None:
    daemon(erro=ipc_client.IpcError(-32003, "sem handle"))
    feito = _roda("lightbar-reset")
    assert feito.exit_code == 2 and "daemon recusou" in feito.output


def test_o_reset_com_o_daemon_fora_sai_com_tres(daemon: Any) -> None:
    daemon(erro=FileNotFoundError("sem socket"))
    feito = _roda("lightbar-reset")
    assert feito.exit_code == 3
    assert "daemon offline" in feito.output and "handle aberto" in feito.output


@pytest.mark.parametrize(("gesto", "suprimir"), [("off", True), ("OFF ", True), ("on", False)])
def test_o_led_de_jogador_manda_o_que_o_gesto_pediu(
    daemon: Any, gesto: str, suprimir: bool
) -> None:
    falso = daemon()
    feito = _roda("player-leds", gesto)
    assert falso.chamadas == [("debug.player_leds", {"suprimir": suprimir})]
    assert feito.exit_code == 0
    assert ("SUPRIMIDO" in feito.output) == suprimir
    assert ("devolvido" in feito.output) == (not suprimir)


def test_o_led_de_jogador_recusa_o_que_nao_e_on_nem_off(daemon: Any) -> None:
    falso = daemon()
    feito = _roda("player-leds", "talvez")
    assert feito.exit_code == 2 and falso.chamadas == []


def test_o_led_de_jogador_recusado_ou_fora_do_ar(daemon: Any) -> None:
    daemon(erro=ipc_client.IpcError(-32603, "falhou"))
    assert _roda("player-leds", "off").exit_code == 2
    daemon(erro=ConnectionRefusedError("recusada"))
    assert _roda("player-leds", "on").exit_code == 3


def test_o_nativo_liga_e_desliga_pelo_ipc_com_a_origem_manual(daemon: Any) -> None:
    falso = daemon({"native.mode.set": {"native_mode": True}})
    ligou = _roda("native", "on")
    assert ligou.exit_code == 0 and "LIGADO" in ligou.output
    falso.respostas["native.mode.set"] = {"native_mode": False}
    desligou = _roda("native", "off")
    assert desligou.exit_code == 0 and "DESLIGADO" in desligou.output
    assert falso.chamadas == [
        ("native.mode.set", {"enabled": True, "origin": "manual"}),
        ("native.mode.set", {"enabled": False, "origin": "manual"}),
    ]


def test_o_nativo_que_o_daemon_nao_ligou_sai_com_um(daemon: Any) -> None:
    daemon({"native.mode.set": {"native_mode": False}})
    feito = _roda("native", "on")
    assert feito.exit_code == 1 and "sem ligar" in feito.output


@pytest.mark.parametrize("mesa", MESAS)
def test_o_estado_do_nativo_vale_para_toda_mesa(daemon: Any, mesa: str) -> None:
    controles = [{"uniq": chave, "transport": t} for chave, t in MESAS[mesa].items()]
    for ligado in (True, False):
        daemon({"daemon.state_full": {"native_mode": ligado, "controllers": controles}})
        simples = _roda("native", "status")
        assert ("Modo Nativo: ligado" in simples.output) == ligado
        assert json.loads(_roda("native", "status", "--json").stdout) == {"native_mode": ligado}


def test_o_estado_do_nativo_com_corpo_que_nao_e_dicionario_diz_desligado(daemon: Any) -> None:
    daemon({"daemon.state_full": ["x"]})
    assert "desligado" in _roda("native", "status").output


@pytest.mark.parametrize(
    ("erro", "saida", "frase"),
    [
        (ipc_client.IpcError(-32003, "recusado"), 2, "daemon recusou"),
        (FileNotFoundError("sem socket"), 3, "daemon offline"),
        (ConnectionResetError("caiu"), 3, "daemon offline"),
    ],
)
def test_o_nativo_diz_o_que_aconteceu_quando_o_daemon_falha(
    daemon: Any, erro: BaseException, saida: int, frase: str
) -> None:
    daemon(erro=erro)
    feito = _roda("native", "status")
    assert feito.exit_code == saida and frase in feito.output


def test_o_nativo_com_o_prazo_vencido_diz_a_frase_do_prazo(
    daemon: Any,
) -> None:
    from hefesto_dualsense4unix.app.ipc_bridge import FRASE_DO_PRAZO_VENCIDO

    erro = ipc_client.IpcError(-32000, "prazo")
    erro.__cause__ = TimeoutError("vencido")
    daemon(erro=erro)
    feito = _roda("native", "off")
    assert feito.exit_code == 2
    assert FRASE_DO_PRAZO_VENCIDO.split(";")[0] in " ".join(feito.output.split())


def test_a_chamada_da_bandeja_devolve_o_corpo_ou_nada(daemon: Any) -> None:
    falso = daemon({"profile.list": {"profiles": [{"name": "freestyle"}]}})
    assert cmd_tray._listar_perfis() == [{"name": "freestyle"}]
    assert falso.chamadas == [("profile.list", {})]
    for corpo in ({"profiles": "x"}, ["x"]):
        daemon({"profile.list": corpo})
        assert cmd_tray._listar_perfis() == []
    for erro in (ipc_client.IpcError(-32000, "x"), FileNotFoundError("sem socket")):
        daemon(erro=erro)
        assert cmd_tray._chamar("daemon.state_full") is None
        assert cmd_tray._estado() is None


def test_o_estado_da_bandeja_so_vale_dicionario(daemon: Any) -> None:
    daemon({"daemon.state_full": {"native_mode": False}})
    assert cmd_tray._estado() == {"native_mode": False}
    daemon({"daemon.state_full": "texto"})
    assert cmd_tray._estado() is None


@pytest.mark.parametrize("mesa", MESAS)
def test_reconectar_manda_os_dois_passos_para_toda_mesa(daemon: Any, mesa: str) -> None:
    falso = daemon({"coop.sync": {"ok": True}, "identity.renumber": {"ok": True}})
    assert cmd_tray._reconectar_os_controles() is True
    assert [m for m, _ in falso.chamadas] == ["coop.sync", "identity.renumber"]
    assert falso.chamadas[0][1] == {PEDIDO_DE_RECONECTAR: True}
    daemon(erro=FileNotFoundError("sem socket"))
    assert cmd_tray._reconectar_os_controles() is False


def test_o_interruptor_de_modo_segue_o_plano_e_conta_a_falha(
    daemon: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    servico: list[str] = []
    monkeypatch.setattr(cmd_tray, "_servico", servico.append)
    falso = daemon()
    assert cmd_tray._definir_o_modo(True) is True
    assert servico == ["start"] and falso.chamadas
    servico.clear()
    assert cmd_tray._definir_o_modo(False) is True and servico == []
    daemon(erro=FileNotFoundError("sem socket"))
    assert cmd_tray._definir_o_modo(False) is False
    monkeypatch.setattr(
        "hefesto_dualsense4unix.app.actions.jogar.painel.plano_do_modo", lambda *_a, **_k: None
    )
    assert cmd_tray._definir_o_modo(True) is False


def _desfecho_i16(estado: str) -> Any:
    return ipc_bridge.Desfecho(estado, None, "")


def test_a_troca_de_perfil_so_sai_do_ipc_com_o_servico_parado(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lancados: list[list[str]] = []
    monkeypatch.setattr(subprocess, "Popen", lambda argv, **_k: lancados.append(argv))
    for estado, esperado, lancou in (
        (ipc_bridge.ATENDEU, True, 0),
        (ipc_bridge.RECUSOU, False, 0),
        (ipc_bridge.MUDO, False, 0),
        (ipc_bridge.PARADO, True, 1),
    ):
        lancados.clear()
        monkeypatch.setattr(
            ipc_bridge, "pedir_ao_servico", lambda *_a, e=estado, **_k: _desfecho_i16(e)
        )
        assert cmd_tray._trocar_de_perfil("fps") is esperado
        assert len(lancados) == lancou
    assert lancados[0][-3:] == ["profile", "activate", "fps"]

    def _sem_python(*_a: Any, **_k: Any) -> None:
        raise FileNotFoundError("sem python")

    monkeypatch.setattr(subprocess, "Popen", _sem_python)
    assert cmd_tray._trocar_de_perfil("fps") is False


class _Bandeja:
    sobe = True
    parou = False

    def __init__(self, **_k: Any) -> None:
        pass

    def start(self) -> bool:
        return self.sobe

    def stop(self) -> None:
        type(self).parou = True


@pytest.fixture
def bandeja(monkeypatch: pytest.MonkeyPatch) -> Any:
    from hefesto_dualsense4unix.app import tray

    gtk = types.SimpleNamespace(main_quit=lambda: None, main=lambda: None)
    repositorio = types.ModuleType("gi.repository")
    repositorio.Gtk = gtk  # type: ignore[attr-defined]
    gi = types.ModuleType("gi")
    gi.require_version = lambda *_a: None  # type: ignore[attr-defined]
    gi.repository = repositorio  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "gi", gi)
    monkeypatch.setitem(sys.modules, "gi.repository", repositorio)
    monkeypatch.setattr(tray, "AppTray", _Bandeja)
    monkeypatch.setattr(tray, "probe_gi_availability", lambda: (True, ""))
    monkeypatch.setattr(cmd_tray, "bandeja_desligada_pela_escolha", lambda: False)
    soltas: list[bool] = []
    monkeypatch.setattr(cmd_tray, "soltar_a_vez", lambda: soltas.append(True))
    monkeypatch.setattr(cmd_tray, "tomar_a_vez", lambda: True)
    _Bandeja.sobe, _Bandeja.parou = True, False
    return types.SimpleNamespace(gtk=gtk, soltas=soltas)


def test_a_bandeja_que_ja_tem_dono_sai_com_zero(
    bandeja: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cmd_tray, "tomar_a_vez", lambda: False)
    with pytest.raises(typer.Exit) as saiu:
        cmd_tray.tray_cmd()
    assert saiu.value.exit_code == 0 and not _Bandeja.parou


def test_a_bandeja_que_nao_sobe_solta_a_vez_e_sai_com_tres(bandeja: Any) -> None:
    _Bandeja.sobe = False
    with pytest.raises(typer.Exit) as saiu:
        cmd_tray.tray_cmd()
    assert saiu.value.exit_code == 3 and bandeja.soltas == [True]


def test_a_bandeja_que_sobe_para_e_solta_a_vez_ao_sair_ate_no_ctrl_c(bandeja: Any) -> None:
    cmd_tray.tray_cmd()
    assert _Bandeja.parou and bandeja.soltas == [True]
    _Bandeja.parou = False
    bandeja.soltas.clear()

    def _ctrl_c() -> None:
        raise KeyboardInterrupt

    bandeja.gtk.main = _ctrl_c
    cmd_tray.tray_cmd()
    assert _Bandeja.parou and bandeja.soltas == [True]


def test_a_bandeja_sem_hospedeiro_diz_e_o_processo_fica(
    capsys: pytest.CaptureFixture[str],
) -> None:
    cmd_tray._sem_hospedeiro()
    assert "StatusNotifierWatcher" in capsys.readouterr().out


TRIGGER_MESA_VAZIA: dict[str, Any] = {"status": "ok", "aplicado_em": [], "guardado_em": []}


TRIGGER_UM_APLICOU_UM_GUARDOU: dict[str, Any] = {
    "status": "ok",
    "aplicado_em": ["e8:47:3a:00:00:f6"],
    "guardado_em": ["aa:bb:cc:00:00:66"],
}


LED_MESA_VAZIA: dict[str, Any] = {"status": "ok", "aplicado_em": [], "guardado_em": []}


PLAYER_LEDS_GUARDADO: dict[str, Any] = {
    "status": "ok",
    "bits": [True, False, False, False, False],
    "aplicado_em": [],
    "guardado_em": ["e8:47:3a:00:00:f6"],
}


MIC_VOLUME_SEM_FONTE: dict[str, Any] = {"status": "sem_fonte", "fonte": None, "volume": None}


MIC_VOLUME_ROTA_GLOBAL: dict[str, Any] = {
    "status": "ok",
    "fonte": "alsa_input.usb-Sony_Wireless_Controller-00.analog-stereo",
    "volume": 62,
    "por_uniq": False,
}


MIC_VOLUME_ALVO_HONRADO: dict[str, Any] = dict(MIC_VOLUME_ROTA_GLOBAL, por_uniq=True)


MIC_SET_SEM_CONTROLE: dict[str, Any] = {
    "status": "sem_controle",
    "audio": None,
    "mic_mudo_desejado": True,
}


SPEAKER_SEM_CONTROLE: dict[str, Any] = {"status": "sem_controle", "speaker": None}


RUMBLE_POLICY_OK: dict[str, Any] = {"status": "ok", "policy": "economia"}


TRIGGER_RECUSADO: dict[str, Any] = {
    "status": "recusado",
    "motivo": "O Modo Nativo está ligado e o jogo manda nos gatilhos",
}


class _Espiao:
    def __init__(self, resposta: Any) -> None:
        self.resposta = resposta
        self.chamadas: list[tuple[str, dict[str, Any] | None]] = []

    def __call__(
        self, method: str, params: dict[str, Any] | None = None, timeout: Any = None
    ) -> Any:
        self.chamadas.append((method, params))
        if isinstance(self.resposta, BaseException):
            raise self.resposta
        return self.resposta


@pytest.fixture
def daemon_diz(monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]

    def _instalar(resposta: Any) -> _Espiao:
        espiao = _Espiao(resposta)
        monkeypatch.setattr(ipc_bridge, "_run_call", espiao)
        return espiao

    return _instalar


class TestGatilhoEntregaOsDestinos:
    def test_mesa_vazia_chega_como_zero_destinos(self, daemon_diz) -> None:  # type: ignore[no-untyped-def]
        daemon_diz(TRIGGER_MESA_VAZIA)

        ok, motivo, corpo = ipc_bridge.trigger_set_detalhado("left", "SimpleRigid", [5])

        assert ok is True
        assert motivo is None
        assert corpo == TRIGGER_MESA_VAZIA
        assert ipc_bridge.destinos_da_aplicacao(corpo) == ([], [])

    def test_destinos_separam_o_que_saiu_do_que_ficou_guardado(
        self, daemon_diz
    ) -> None:  # type: ignore[no-untyped-def]
        daemon_diz(TRIGGER_UM_APLICOU_UM_GUARDOU)

        _ok, _motivo, corpo = ipc_bridge.trigger_set_detalhado(
            "right", "Rigid", [0, 8, 8], uniq="e8:47:3a:00:00:f6"
        )

        assert ipc_bridge.destinos_da_aplicacao(corpo) == (
            ["e8:47:3a:00:00:f6"],
            ["aa:bb:cc:00:00:66"],
        )

    def test_o_pedido_e_identico_ao_da_porta_antiga(self, daemon_diz) -> None:  # type: ignore[no-untyped-def]
        espiao = daemon_diz(TRIGGER_MESA_VAZIA)

        ipc_bridge.trigger_set_detalhado("left", "Rigid", [1, 2], uniq="aa:bb:cc:00:00:ff")
        ipc_bridge.trigger_set_checked("left", "Rigid", [1, 2], uniq="aa:bb:cc:00:00:ff")

        assert espiao.chamadas[0] == espiao.chamadas[1]
        assert espiao.chamadas[0] == (
            "trigger.set",
            {
                "side": "left",
                "mode": "Rigid",
                "params": [1, 2],
                "uniq": "aa:bb:cc:00:00:ff",
            },
        )

    def test_recusa_no_corpo_vira_motivo(self, daemon_diz) -> None:  # type: ignore[no-untyped-def]
        daemon_diz(TRIGGER_RECUSADO)

        ok, motivo, corpo = ipc_bridge.trigger_set_detalhado("left", "Off", [])

        assert motivo == TRIGGER_RECUSADO["motivo"]
        assert corpo == TRIGGER_RECUSADO
        assert ok is True

    def test_parametro_invalido_continua_separado_de_daemon_morto(
        self, daemon_diz
    ) -> None:  # type: ignore[no-untyped-def]
        daemon_diz(IpcError(CODE_INVALID_PARAMS, "Fim deve ser maior que Início"))

        assert ipc_bridge.trigger_set_detalhado("left", "Rigid", [8, 2]) == (
            False,
            "Fim deve ser maior que Início",
            None,
        )

    def test_daemon_offline_nao_inventa_corpo(self, daemon_diz) -> None:  # type: ignore[no-untyped-def]
        daemon_diz(FileNotFoundError("socket ausente"))

        assert ipc_bridge.trigger_set_detalhado("left", "Rigid", [2, 8]) == (False, None, None)

    def test_reset_entrega_os_mesmos_destinos(self, daemon_diz) -> None:  # type: ignore[no-untyped-def]
        espiao = daemon_diz(TRIGGER_UM_APLICOU_UM_GUARDOU)

        ok, _motivo, corpo = ipc_bridge.trigger_reset_detalhado(
            side="left", uniq="e8:47:3a:00:00:f6"
        )

        assert ok is True
        assert ipc_bridge.destinos_da_aplicacao(corpo) == (
            ["e8:47:3a:00:00:f6"],
            ["aa:bb:cc:00:00:66"],
        )
        assert espiao.chamadas[0] == (
            "trigger.reset",
            {"side": "left", "uniq": "e8:47:3a:00:00:f6"},
        )


class TestLightbarEntregaOsDestinos:
    def test_led_set_detalhado_traz_as_duas_listas(self, daemon_diz) -> None:  # type: ignore[no-untyped-def]
        espiao = daemon_diz(LED_MESA_VAZIA)

        corpo = ipc_bridge.led_set_detalhado((255, 0, 0), brightness=0.5)

        assert corpo == LED_MESA_VAZIA
        assert ipc_bridge.destinos_da_aplicacao(corpo) == ([], [])
        assert espiao.chamadas[0] == ("led.set", {"rgb": [255, 0, 0], "brightness": 0.5})

    def test_player_leds_detalhado_traz_bits_e_destinos(self, daemon_diz) -> None:  # type: ignore[no-untyped-def]
        daemon_diz(PLAYER_LEDS_GUARDADO)

        corpo = ipc_bridge.player_leds_set_detalhado(
            (True, False, False, False, False), uniq="e8:47:3a:00:00:f6"
        )

        assert corpo is not None
        assert corpo["bits"] == [True, False, False, False, False]
        assert ipc_bridge.destinos_da_aplicacao(corpo) == ([], ["e8:47:3a:00:00:f6"])

    def test_daemon_offline_volta_none_e_nao_dict_vazio(self, daemon_diz) -> None:  # type: ignore[no-untyped-def]
        daemon_diz(ConnectionRefusedError("daemon fora"))

        assert ipc_bridge.led_set_detalhado((1, 2, 3)) is None
        assert ipc_bridge.player_leds_set_detalhado((False,) * 5) is None


class TestMicrofoneEntregaAResposta:
    def test_sem_fonte_deixa_de_ser_igual_a_daemon_offline(self, daemon_diz) -> None:  # type: ignore[no-untyped-def]
        daemon_diz(MIC_VOLUME_SEM_FONTE)
        sem_fonte = ipc_bridge.mic_volume_set_detalhado(60)

        daemon_diz(FileNotFoundError("socket ausente"))
        offline = ipc_bridge.mic_volume_set_detalhado(60)

        assert sem_fonte == MIC_VOLUME_SEM_FONTE
        assert offline is None
        assert sem_fonte != offline

    def test_volume_lido_de_volta_chega(self, daemon_diz) -> None:  # type: ignore[no-untyped-def]
        daemon_diz(MIC_VOLUME_ALVO_HONRADO)

        corpo = ipc_bridge.mic_volume_set_detalhado(99, uniq="e8:47:3a:00:00:f6")

        assert corpo is not None
        assert corpo["volume"] == 62
        assert corpo["fonte"]

    def test_alvo_honrado_distingue_a_rota_global(self, daemon_diz) -> None:  # type: ignore[no-untyped-def]
        daemon_diz(MIC_VOLUME_ROTA_GLOBAL)
        global_ = ipc_bridge.mic_volume_set_detalhado(62, uniq="e8:47:3a:00:00:f6")

        daemon_diz(MIC_VOLUME_ALVO_HONRADO)
        honrado = ipc_bridge.mic_volume_set_detalhado(62, uniq="e8:47:3a:00:00:f6")

        assert ipc_bridge.alvo_honrado(global_) is False
        assert ipc_bridge.alvo_honrado(honrado) is True

    def test_alvo_honrado_nao_confunde_nao_sei_com_nao(self) -> None:
        assert ipc_bridge.alvo_honrado({"status": "ok"}) is None
        assert ipc_bridge.alvo_honrado(None) is None

    def test_mic_set_separa_sem_controle_de_offline(self, daemon_diz) -> None:  # type: ignore[no-untyped-def]
        daemon_diz(MIC_SET_SEM_CONTROLE)
        assert ipc_bridge.mic_set_detalhado(True) == MIC_SET_SEM_CONTROLE

        daemon_diz(FileNotFoundError("socket ausente"))
        assert ipc_bridge.mic_set_detalhado(True) is None

    def test_speaker_detalhado_entrega_o_corpo(self, daemon_diz) -> None:  # type: ignore[no-untyped-def]
        espiao = daemon_diz(SPEAKER_SEM_CONTROLE)

        corpo = ipc_bridge.speaker_set_detalhado(volume=80, uniq="e8:47:3a:00:00:f6")

        assert corpo == SPEAKER_SEM_CONTROLE
        assert espiao.chamadas[0] == ("speaker.set", {"volume": 80, "uniq": "e8:47:3a:00:00:f6"})

    def test_speaker_detalhado_mantem_a_guarda_do_release(self, daemon_diz) -> None:  # type: ignore[no-untyped-def]
        espiao = daemon_diz(SPEAKER_SEM_CONTROLE)

        with pytest.raises(ValueError, match="release"):
            ipc_bridge.speaker_set_detalhado(volume=80, release=True)

        assert espiao.chamadas == []


class TestOsInvolucrosDeHojeNaoMudaram:
    def test_trigger_set_checked_continua_dupla(self, daemon_diz) -> None:  # type: ignore[no-untyped-def]
        daemon_diz(TRIGGER_MESA_VAZIA)
        assert ipc_bridge.trigger_set_checked("left", "Rigid", [2, 8]) == (True, None)

        daemon_diz(IpcError(CODE_INVALID_PARAMS, "Fim <= Início"))
        assert ipc_bridge.trigger_set_checked("left", "Rigid", [8, 2]) == (False, "Fim <= Início")

    def test_trigger_set_checked_ignora_a_frase_do_corpo(self, daemon_diz) -> None:  # type: ignore[no-untyped-def]
        daemon_diz(TRIGGER_RECUSADO)
        assert ipc_bridge.trigger_set_checked("left", "Off", []) == (True, None)

    def test_trigger_set_bool_continua_bool(self, daemon_diz) -> None:  # type: ignore[no-untyped-def]
        daemon_diz(TRIGGER_MESA_VAZIA)
        assert ipc_bridge.trigger_set("left", "Rigid", [2, 8]) is True

    def test_led_e_player_leds_continuam_bool(self, daemon_diz) -> None:  # type: ignore[no-untyped-def]
        daemon_diz(LED_MESA_VAZIA)
        assert ipc_bridge.led_set((1, 2, 3)) is True
        assert ipc_bridge.player_leds_set((True,) * 5) is True

        daemon_diz(OSError("socket morto"))
        assert ipc_bridge.led_set((1, 2, 3)) is False
        assert ipc_bridge.player_leds_set((True,) * 5) is False

    def test_led_set_continua_true_com_resposta_que_nao_e_dicionario(
        self, daemon_diz
    ) -> None:  # type: ignore[no-untyped-def]
        daemon_diz(None)
        assert ipc_bridge.led_set((1, 2, 3)) is True
        assert ipc_bridge.led_set_detalhado((1, 2, 3)) is None

    @pytest.mark.parametrize(
        ("resposta", "esperado"),
        [
            ({"status": "ok", "audio": None, "mic_mudo_desejado": True}, True),
            (MIC_SET_SEM_CONTROLE, False),
            (None, False),
        ],
    )
    def test_mic_set_bool_inalterado(self, daemon_diz, resposta, esperado) -> None:  # type: ignore[no-untyped-def]
        daemon_diz(resposta)
        assert ipc_bridge.mic_set(True) is esperado

    @pytest.mark.parametrize(
        ("resposta", "esperado"),
        [
            (MIC_VOLUME_ALVO_HONRADO, True),
            (MIC_VOLUME_SEM_FONTE, False),
            (FileNotFoundError("sem socket"), False),
        ],
    )
    def test_mic_volume_set_bool_inalterado(self, daemon_diz, resposta, esperado) -> None:  # type: ignore[no-untyped-def]
        daemon_diz(resposta)
        assert ipc_bridge.mic_volume_set(60) is esperado

    @pytest.mark.parametrize(
        ("resposta", "esperado"),
        [
            ({"status": "ok", "speaker": {"volume": 80}}, True),
            (SPEAKER_SEM_CONTROLE, False),
            (ConnectionResetError("caiu"), False),
        ],
    )
    def test_speaker_set_bool_inalterado(self, daemon_diz, resposta, esperado) -> None:  # type: ignore[no-untyped-def]
        daemon_diz(resposta)
        assert ipc_bridge.speaker_set(volume=80) is esperado

    def test_speaker_set_mantem_o_valueerror(self) -> None:
        with pytest.raises(ValueError, match="release"):
            ipc_bridge.speaker_set(volume=10, release=True)

    def test_rumble_policy_set_checked_continua_dupla(self, daemon_diz) -> None:  # type: ignore[no-untyped-def]
        daemon_diz(RUMBLE_POLICY_OK)
        assert ipc_bridge.rumble_policy_set_checked("economia") == (True, None)


BLOCO_CHEIO = chr(0x2588)


BLOCO_VAZIO = chr(0x2591)


PILHA_CHEIA = chr(0x25AE)


PILHA_VAZIA = chr(0x25AF)


PONTO_GRADE = chr(0x00B7)


LARGURA_BARRA = 30


class TestTriggerBar:
    def test_zero_renderiza_barra_vazia(self):
        bar = TriggerBar("L2", 0)
        rendered = bar.render()
        assert "L2" in rendered
        assert BLOCO_VAZIO in rendered
        assert "0/255" in rendered
        assert "[green]" in rendered

    def test_meio_faixa_amarela(self):
        bar = TriggerBar("R2", 128)
        rendered = bar.render()
        assert "[yellow]" in rendered

    def test_cheio_faixa_vermelha(self):
        bar = TriggerBar("R2", 250)
        rendered = bar.render()
        assert "[red]" in rendered
        assert "250/255" in rendered

    def test_clamp_acima_de_255(self):
        bar = TriggerBar("L2", 300)
        rendered = bar.render()
        assert "255/255" in rendered

    def test_clamp_negativo(self):
        bar = TriggerBar("L2", -10)
        rendered = bar.render()
        assert "0/255" in rendered


class TestBatteryMeter:
    def test_none_mostra_interrogacao(self):
        m = BatteryMeter(None)
        rendered = m.render()
        assert "?" in rendered

    def test_100_pct_verde(self):
        m = BatteryMeter(100)
        rendered = m.render()
        assert "[green]" in rendered
        assert "100%" in rendered

    def test_14_pct_vermelho(self):
        m = BatteryMeter(14)
        rendered = m.render()
        assert "[red]" in rendered

    def test_charging_mostra_indicador(self):
        m = BatteryMeter(50, charging=True)
        rendered = m.render()
        assert "CHG" in rendered

    def test_icon_bateria_varia_com_nivel(self):
        assert BatteryMeter._icon_for_level(100) == PILHA_CHEIA * 4
        assert BatteryMeter._icon_for_level(70) == PILHA_CHEIA * 3 + PILHA_VAZIA
        assert BatteryMeter._icon_for_level(50) == PILHA_CHEIA * 2 + PILHA_VAZIA * 2
        assert BatteryMeter._icon_for_level(30) == PILHA_CHEIA + PILHA_VAZIA * 3
        assert BatteryMeter._icon_for_level(5) == PILHA_VAZIA * 4

    def test_icone_bateria_e_a_tabela_de_codepoints(self):
        assert [ord(c) for c in BatteryMeter._icon_for_level(100)] == [
            0x25AE,
            0x25AE,
            0x25AE,
            0x25AE,
        ]
        assert [ord(c) for c in BatteryMeter._icon_for_level(70)] == [
            0x25AE,
            0x25AE,
            0x25AE,
            0x25AF,
        ]
        assert [ord(c) for c in BatteryMeter._icon_for_level(5)] == [0x25AF, 0x25AF, 0x25AF, 0x25AF]

    def test_icone_sempre_tem_quatro_celulas(self):
        for nivel in range(-10, 111):
            icone = BatteryMeter._icon_for_level(nivel)
            assert len(icone) == 4
            assert set(icone) <= {PILHA_CHEIA, PILHA_VAZIA}

    def test_render_carrega_o_icone_desenhado(self):
        rendered = BatteryMeter(100).render()
        assert rendered.startswith(PILHA_CHEIA * 4 + " ")
        assert PILHA_CHEIA * 2 + PILHA_VAZIA * 2 in BatteryMeter(50).render()

    def test_valor_fora_de_range_satura(self):
        m = BatteryMeter(150)
        rendered = m.render()
        assert "100%" in rendered

        m2 = BatteryMeter(-10)
        rendered2 = m2.render()
        assert "0%" in rendered2


class TestStickPreview:
    def test_centro_renderiza_com_plus(self):
        s = StickPreview("L", 128, 128)
        rendered = s.render()
        assert "[yellow]o[/]" in rendered or "[dim]+[/]" in rendered
        assert "L" in rendered

    def test_extremos(self):
        s = StickPreview("R", 0, 0)
        rendered = s.render()
        assert "[yellow]o[/]" in rendered
        s2 = StickPreview("R", 255, 255)
        rendered2 = s2.render()
        assert "[yellow]o[/]" in rendered2

    def test_linhas_certas(self):
        s = StickPreview("L", 128, 128)
        rendered = s.render()
        lines = rendered.split("\n")
        assert len(lines) == 6

    def test_fundo_da_grade_e_o_ponto(self):
        rendered = StickPreview("L", 0, 0).render()
        assert PONTO_GRADE in rendered
        assert ord(PONTO_GRADE) == 0x00B7


def test_color_for_trigger_faixas():
    from hefesto_dualsense4unix.tui.widgets import _color_for_trigger

    assert _color_for_trigger(0) == "green"
    assert _color_for_trigger(85) == "green"
    assert _color_for_trigger(86) == "yellow"
    assert _color_for_trigger(170) == "yellow"
    assert _color_for_trigger(171) == "red"
    assert _color_for_trigger(255) == "red"


def test_color_for_battery_faixas():
    from hefesto_dualsense4unix.tui.widgets import _color_for_battery

    assert _color_for_battery(100) == "green"
    assert _color_for_battery(30) == "green"
    assert _color_for_battery(29) == "yellow"
    assert _color_for_battery(15) == "yellow"
    assert _color_for_battery(14) == "red"
    assert _color_for_battery(0) == "red"


def test_bar_progresso():
    assert _bar(0) == BLOCO_VAZIO * LARGURA_BARRA
    assert _bar(255) == BLOCO_CHEIO * LARGURA_BARRA
    mid = _bar(128)
    assert BLOCO_CHEIO in mid
    assert BLOCO_VAZIO in mid


def test_bar_e_a_tabela_de_codepoints():
    assert {ord(c) for c in _bar(0)} == {0x2591}
    assert {ord(c) for c in _bar(255)} == {0x2588}
    assert {ord(c) for c in _bar(128)} == {0x2588, 0x2591}
    assert len(_bar(128)) == LARGURA_BARRA


INSTRUMENTOS_DA_LINHA_DE_COMANDO = ("test", "lightbar-reset", "player-leds")


def _as_folhas_da_linha_de_comando() -> set[str]:
    def andar(comando: Any, caminho: list[str]) -> Iterator[str]:
        if hasattr(comando, "commands"):
            for nome, sub in comando.commands.items():
                if not getattr(sub, "hidden", False):
                    yield from andar(sub, [*caminho, nome])
        else:
            yield " ".join(caminho)

    return set(andar(typer.main.get_command(app), []))


def _os_caminhos_do_resumo(pagina: str) -> set[str]:
    resumo = pagina.split("\n## Resumo\n", 1)[1].split("\n## ", 1)[0]
    caminhos: set[str] = set()
    for linha in resumo.splitlines():
        if not linha.startswith("| `"):
            continue
        for trecho in re.findall(r"`([^`]+)`", linha.split("|")[1]):
            palavras: list[str] = []
            for palavra in trecho.split():
                if palavra[0] in "-<[…":
                    break
                palavras.append(palavra)
            if palavras:
                *antes, ultima = palavras
                caminhos |= {" ".join([*antes, alt]) for alt in ultima.split("/")}
    return caminhos


def test_o_resumo_da_linha_de_comando_traz_cada_comando_que_existe():
    pagina =(Path(__file__).resolve().parents[2] / "docs" / "usage" / "cli.md").read_text(
        encoding="utf-8"
    )
    folhas = _as_folhas_da_linha_de_comando()
    resumo = _os_caminhos_do_resumo(pagina)
    instrumento = {f for f in folhas if f.split()[0] in INSTRUMENTOS_DA_LINHA_DE_COMANDO}
    assert {"basico", "coop off", "led", "mod novo"} <= folhas
    assert not (folhas - instrumento) - resumo
    assert not resumo - folhas
    assert not instrumento & resumo
    for nome in INSTRUMENTOS_DA_LINHA_DE_COMANDO:
        assert f"`{nome}`" in pagina


def _tripode(*pede: str) -> tuple[int, dict[str, Any]]:
    resposta = runner.invoke(app, ["tripode", *pede])
    return resposta.exit_code, json.loads(resposta.stdout)


def _o_registro_do_servico(*eventos: dict[str, Any]) -> Path:
    onde = caminho_do_registro().with_name("estimulos.jsonl")
    onde.parent.mkdir(parents=True, exist_ok=True)
    registro = estimulos.RegistroDeEstimulos()
    registro.abrir(onde)
    for evento in ({"event": "daemon_starting"}, *eventos):
        registro.anotar(evento)
    assert registro.arquivo.escoar(5)
    return onde


LIGA = {"event": "controller_connected", "uniq": "aa:bb:cc:00:00:01"}
DESLIGA = {**LIGA, "event": "controller_disconnected"}


def test_o_tripode_lista_o_catalogo_do_pacote_com_os_recibos(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rc, dito = _tripode("listar")
    assert rc == 0 and len(dito["mapa"]) == len(ler_o_catalogo().chaves) == sum(dito["estados"].values()) > 0
    with (Path(__file__).resolve().parents[2] / MAPA).open(encoding="utf-8", newline="") as aberto:
        for linha, cru in zip(dito["mapa"], csv.DictReader(aberto), strict=True):
            assert linha.pop("recibos") is not None and linha == {campo: cru[campo] for campo in linha}

    monkeypatch.setattr(repo_files, "bases_de_instalacao", lambda: (tmp_path,))
    assert _tripode("listar") == (2, {"erro": "o catálogo do Trípode não veio nesta instalação"})
    (tmp_path / MAPA).parent.mkdir(parents=True)
    (tmp_path / MAPA).write_text(
        "chave,classe,estado,pares,modos,transportes,falta,conferida,cenarios\nluz,recurso,Provado,,xbox,cabo radio,,,um\n")
    (tmp_path / RECIBOS).write_text("cenario,lado,estado\num,depois,verde\n")
    rc, dito = _tripode("listar")
    assert rc == 0 and dito["estados"] == {"Provado": 1} and dito["mapa"][0]["transportes"] == "cabo radio"
    assert [(r["cenario"], r["lado"], r["estado"]) for r in dito["mapa"][0]["recibos"]] == [("um", "depois", "verde")]


@_NO_LAR
@pytest.mark.parametrize("fios", [("usb", "bt"), ("bt", "usb")])
def test_o_tripode_repete_o_que_o_servico_registrou_sem_pedir_caminho(fios: Any) -> None:
    rc, dito = _tripode("repetir")
    assert rc == 2 and "estimulos.jsonl" in dito["erro"]
    vem = [{**LIGA, "uniq": f"aa:bb:cc:00:00:0{n}", "transport": f} for n, f in enumerate(fios, 1)]
    onde = _o_registro_do_servico(*vem, DESLIGA)
    rc, dito = _tripode("repetir")
    assert rc == 0 and list(dito) == ["roteiro", "candidatas", "avisos"]
    assert [a["transporte"] for a in dito["roteiro"]["mesa"]] == ["cabo" if f == "usb" else "radio" for f in fios]
    passos = [(p["faz"], p.get("em")) for p in dito["roteiro"]["roteiro"] if p["faz"] != "tempo.passa"]
    assert passos[-3:] == [("controle.volta", 1), ("controle.volta", 2), ("controle.sai", 1)]
    (onde.parent / "d").write_text("2999-01-01T00:00:00 [info     ] luz_apagou\n")
    assert "luz_apagou (1)" in _tripode("repetir", "--diario", str(onde.parent / "d"))[1]["candidatas"][0]
    onde.rename(onde.with_name("estimulos.jsonl.1"))
    assert _tripode("repetir")[1]["roteiro"] == dito["roteiro"]
    for ruim in (("--ate", "ontem"), ("--ate", "0001-01-01"), ("--registro", "nada"), ("--diario", "nada")):
        rc, dito = _tripode("repetir", *ruim)
        assert rc == 2 and ruim[1] in dito["erro"], ruim
    rc, dito = _tripode("repetir", "--ate", "2000-01-01")
    assert rc == 2 and "antes do instante" in dito["erro"]


@_NO_LAR
def test_o_tripode_recusa_rodar_e_so_le(cena: dict[str, Any], lar: Path) -> None:
    _o_registro_do_servico({**LIGA, "transport": "usb"})
    cena["subir"]("")

    def tudo() -> Any:
        return {a: a.read_bytes() for a in lar.rglob("*") if a.is_file()}

    antes = tudo()
    for pede in (("rodar",), ("rodar", "um-cenario", "--vezes", "3"), ("rodar", "uma-fita", "--no-jogo")):
        rc, dito = _tripode(*pede)
        assert rc == 76 and "a árvore de quem desenvolve" in dito["erro"], pede
    assert _tripode("listar")[0] == _tripode("repetir")[0] == 0
    assert tudo() == antes and cena["servidor"].conexoes == _Backend.construidos == 0


class _NoPc:
    def __init__(self, pasta: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
        self.modulo = importlib.import_module("bancada.no_pc")
        self.ct = self.modulo.ct
        self.uhid, self.pasta, self.ligados, self.sem_numero, self.joga = pasta / "uhid", pasta, 0, 0, True
        self.de_fora = 0
        self.uhid.touch()
        self.tripode = importlib.import_module("bancada.tripode").main
        abrir = os.open
        monkeypatch.setattr(self.modulo, "UHID", self.uhid)
        monkeypatch.setattr(os, "open", lambda onde, modo, *a, **k: abrir(
            onde, modo | os.O_APPEND if onde == self.uhid else modo, *a, **k))
        monkeypatch.setattr(self.modulo.olhos, "perguntar_ao_servico", self.servico)
        monkeypatch.setattr(self.ct.FioUhid, "_escutar", lambda fio, fd: setattr(fio, "_fd", fd))
        monkeypatch.setattr(self.ct, "hidraw_do_endereco", lambda _endereco: None)
        monkeypatch.setattr(self.modulo.MesaNoPc, "_esperar", lambda *_: None)

    def servico(self, *_a: Any, **_k: Any) -> dict[str, Any]:
        nascidos = sorted(set(re.findall(rb"aa:bb:cc:00:00:0\d", self.uhid.read_bytes())))
        quem = [f"aa:bb:cc:11:00:0{n}" for n in range(self.ligados)] + [e.decode() for e in nascidos]
        self.sem_numero -= bool(nascidos)
        numera = self.joga and self.sem_numero < 0
        return {"gamepad_emulation": {"enabled": self.joga}, "coop": {"externals": self.de_fora}, "controllers": [
            {"uniq": e, "connected": True, "player": n if numera else None, "transport": ("usb", "bt")[n % 2]}
            for n, e in enumerate(quem, 1)] + [{"uniq": "aa:bb:cc:22:00:01", "connected": False}]}

    def roteiro(self, lugares: int, *passos: dict[str, Any], **do_aparelho: Any) -> str:
        onde = self.pasta / "roteiro.json"
        onde.write_text(json.dumps({"mesa": [{"lugar": n, **do_aparelho} for n in range(1, lugares + 1)],
                                    "roteiro": passos}))
        return str(onde)


@pytest.fixture
def no_pc(lar: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _NoPc:
    return _NoPc(tmp_path, monkeypatch)


APERTA = {"faz": "controle.botao", "em": 1, "valores": {"botao": "cross"}, "por_s": 0.01}
ESPERA_NO_PC = {"faz": "tempo.passa", "por_s": 3}


def test_no_pc_o_controle_de_teste_so_nasce_com_a_licenca_da_conferencia(
        no_pc: _NoPc, monkeypatch: pytest.MonkeyPatch) -> None:
    """D-3112-O-CONTROLE-DE-TESTE-NO-PC-NASCE-SO-POR-COMANDO-DE-QUEM-DESENVOLVE"""
    m, ct = no_pc.modulo, no_pc.ct
    with pytest.raises(m.RecusaError, match="só sai da conferência"):
        m.Licenca({1: ct.endereco_do_lugar(1)})
    licenca = m.conferir([1])
    corpo, nada = ct.ler_corpo("dualsense", "radio"), lambda *_, **__: None
    for dada, endereco in ((None, licenca.enderecos[1]), (licenca, ct.endereco_do_lugar(2))):
        with pytest.raises(m.RecusaError, match="só nasce com a licença"):
            m.FioNoPc(dada).ligar(corpo, endereco, 4, nada, nada)
    with pytest.raises(m.RecusaError, match="só pelo rádio"):
        m.FioNoPc(licenca).ligar(ct.ler_corpo("dualsense", "cabo"), licenca.enderecos[1], 4, nada, nada)
    assert no_pc.uhid.read_bytes() == b""
    with pytest.raises(ct.ForaDaVmError):
        ct.FioUhid().ligar(corpo, licenca.enderecos[1], 4, nada, nada)

    abrir, criados = os.open, []
    monkeypatch.setattr(ct, "exigir_a_vm", lambda: None)
    monkeypatch.setattr(ct.subprocess, "run", nada)
    monkeypatch.setattr(ct.os, "open", lambda _onde, modo: abrir(no_pc.uhid, modo | os.O_TRUNC))
    for fio in (ct.FioUhid(), m.FioNoPc(licenca)):
        fio.ligar(corpo, licenca.enderecos[1], 4, nada, nada)
        criados.append(no_pc.uhid.read_bytes())
        fio._largar()
    assert criados[0] == criados[1] and len(criados[0]) > 280


@pytest.mark.parametrize(("ligados", "de_fora", "pedidos", "nasce"), [
    (4, 0, 1, False), (3, 0, 2, False), (1, 0, 4, False), (2, 2, 1, False),
    (3, 0, 1, True), (2, 0, 2, True), (0, 0, 4, True), (1, 2, 1, True)])
def test_no_pc_a_mesa_nunca_passa_de_quatro_jogadores(
        no_pc: _NoPc, ligados: int, de_fora: int, pedidos: int, nasce: bool) -> None:
    no_pc.ligados, no_pc.de_fora = ligados, de_fora
    rc, dito = no_pc.modulo.responder(no_pc.roteiro(pedidos, APERTA))
    if nasce:
        assert (rc, dito["veredito"], dito["porque"]) == (0, "tocou", "")
        assert [c["jogador"] for c in dito["controles"]] == [ligados + n for n in range(1, pedidos + 1)]
    else:
        assert rc == 76 and "o limite é de 4 jogadores" in dito["porque"]
    assert bool(no_pc.uhid.read_bytes()) == nasce


def test_no_pc_a_recusa_diz_o_que_falta_e_nada_nasce(no_pc: _NoPc, monkeypatch: pytest.MonkeyPatch) -> None:
    m, um = no_pc.modulo, no_pc.roteiro(1, APERTA)
    with monkeypatch.context() as troca:
        troca.setattr(no_pc.ct, "hidraw_do_endereco", lambda e: "/dev/hidraw9" if e.endswith("01") else None)
        assert m.conferir([1, 2]).enderecos == {2: "aa:bb:cc:00:00:02", 1: "aa:bb:cc:00:00:03"}
        troca.setattr(no_pc.ct, "hidraw_do_endereco", lambda _e: "/dev/hidraw9")
        rc, dito = m.responder(um)
        assert rc == 76 and "nenhum endereço de teste está livre" in dito["porque"]
    with monkeypatch.context() as troca:
        troca.setattr(m, "UHID", no_pc.pasta / "sem")
        assert "falta o módulo uhid" in m.responder(um)[1]["porque"]
        troca.setattr(m, "UHID", no_pc.uhid)
        troca.setattr(m.os, "access", lambda *_: False)
        assert "71-uhid.rules" in m.responder(um)[1]["porque"]
    with pytest.raises(m.PedidoInvalidoError, match=r"lugar 1 .*só pelo rádio"):
        m.responder(no_pc.roteiro(1, APERTA, transporte="cabo"))

    def fora(*_a: Any, **_k: Any) -> Any:
        raise ConnectionRefusedError

    monkeypatch.setattr(m.olhos, "perguntar_ao_servico", fora)
    rc, dito = m.responder(um)
    assert rc == 76 and "o serviço do Hefesto não responde" in dito["porque"]
    assert no_pc.uhid.read_bytes() == b""


def test_no_pc_o_sigterm_solta_o_controle_e_a_ordem_sai_sem_endereco(
        no_pc: _NoPc, capsys: pytest.CaptureFixture[str]) -> None:
    fila = xdg_paths.config_dir(ensure=True) / "controllers.json"
    ordem = [{"addr": e, "kind": "dualsense", "rank": n} for n, e in enumerate(("aabbcc110000", "aabbcc000001"), 1)]
    fila.write_text(json.dumps({"order": ordem}))
    era = signal.signal(signal.SIGTERM, lambda *_: None)
    relogio = threading.Timer(0.5, os.kill, (os.getpid(), signal.SIGTERM))
    relogio.start()
    try:
        rc = no_pc.modulo.main([no_pc.roteiro(1, APERTA, ESPERA_NO_PC)])
    finally:
        relogio.join()
        signal.signal(signal.SIGTERM, era)
    cru = capsys.readouterr().out
    dito = json.loads(cru)
    assert (rc, dito["veredito"], dito["porque"]) == (76, "interrompido", "chegou o SIGTERM")
    assert [p["erro"] for p in dito["passos"]] == ["", "não terminou"]
    assert dito["fila_antes"] == dito["fila_depois"] == ["controle 1", "teste 1"]
    assert not re.search("aa:?bb:?cc", cru, re.I)
    assert no_pc.uhid.read_bytes().endswith(no_pc.ct.FioUhid.DESTRUIR.to_bytes(4, "little"))


def _no_jogo(no_pc: _NoPc, capfd: pytest.CaptureFixture[str], *pede: str) -> tuple[int, dict[str, Any]]:
    capfd.readouterr()
    rc = no_pc.tripode(["rodar", *pede])
    cru = capfd.readouterr().out
    assert not re.search("aa:?bb:?cc", cru, re.I)
    return rc, json.loads(cru)


def test_no_jogo_o_roteiro_toca_e_a_resposta_tem_o_contrato(
        no_pc: _NoPc, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    fazer = no_pc.modulo.fazer

    def fazer_e_ouvir(mesa: Any, passo: Any) -> None:
        fazer(mesa, passo)
        mesa.controles[1].fio._ouvir("saida", b"x")

    monkeypatch.setattr(no_pc.modulo, "fazer", fazer_e_ouvir)
    chega = {"faz": "controle.chega", "em": 3, "valores": {"modelo": "edge"}}
    rc, dito = _no_jogo(no_pc, capfd, no_pc.roteiro(2, APERTA, chega), "--no-jogo")
    assert rc == 0 and dito["veredito"] == "tocou" and dito["inicio"][:2] == "20"
    assert dito.keys() == {"veredito", "porque", "inicio", "controles", "passos", "escritos", "fila_antes", "fila_depois"}
    assert dito["controles"] == [{"lugar": n, "jogador": n, "modelo": m} for n, m in
                                 ((1, "dualsense"), (2, "dualsense"), (3, "edge"))]
    assert [(p["faz"], p["em"], p["erro"]) for p in dito["passos"]] == [("controle.botao", 1, ""), ("controle.chega", 3, "")]
    assert dito["escritos"] == [{"em": 1, "tipo": "saida", "quantos": 2}]


@pytest.mark.parametrize("joga", [True, False])
def test_no_jogo_o_toque_espera_o_servico_dar_o_jogador(
        no_pc: _NoPc, capfd: pytest.CaptureFixture[str], joga: bool) -> None:
    no_pc.sem_numero, no_pc.joga = 3, joga
    chega = {"faz": "controle.chega", "em": 2}
    rc, dito = _no_jogo(no_pc, capfd, no_pc.roteiro(1, APERTA, chega), "--no-jogo")
    assert rc == 0 and [c["jogador"] for c in dito["controles"]] == ([1, 2] if joga else [None, None])
    assert (no_pc.sem_numero < 0) == joga


def test_no_jogo_o_que_o_pc_nao_aceita_sai_antes_de_criar(no_pc: _NoPc, capfd: pytest.CaptureFixture[str]) -> None:
    volta = {"faz": "controle.volta", "em": 1, "valores": {"transporte": "cabo"}}
    for item, nome in (({"faz": "servico.sobe"}, "servico.sobe"), (volta, "só pelo rádio"),
                       ({"canal": "ipc.modo", "igual": "xbox"}, "ipc.modo"), ({**APERTA, "em": 2}, "no lugar 2")):
        rc, dito = _no_jogo(no_pc, capfd, no_pc.roteiro(1, APERTA, item), "--no-jogo")
        assert rc == 2 and nome in dito["erro"], item
    um = no_pc.roteiro(1, APERTA)
    for pede in (("--fio", "uhid"), ("--fio", "simulado"), ("--vezes", "0"), ("--estrito",), ("--trechos", "1:a"),
                 ("--teto-s", "0"), ("--teto-s", "inf"), (um,)):
        assert _no_jogo(no_pc, capfd, um, *pede, "--no-jogo")[0] == 2, pede
    assert _no_jogo(no_pc, capfd, um, "--teto-s", "3")[0] == 2
    assert _no_jogo(no_pc, capfd, "nada.json", "--no-jogo")[0] == 2
    assert no_pc.uhid.read_bytes() == b""


def _a_fita(no_pc: _NoPc, ultimo_us: int = 200_000, modelo: str = "edge") -> str:
    quadros = [(us, "00" * 63) for us in range(0, ultimo_us + 1, 20_000)]
    onde = no_pc.pasta / "run.json.gz"
    onde.write_bytes(gzip.compress(json.dumps({
        "modelo": modelo, "transporte": "cabo", "origem": "x", "descritor": "", "respostas": {},
        "trechos": {"um": quadros, "dois": quadros}}).encode()))
    return str(onde)


def test_no_jogo_duas_fitas_comecam_no_mesmo_zero(no_pc: _NoPc, capfd: pytest.CaptureFixture[str]) -> None:
    fita = _a_fita(no_pc)
    rc, dito = _no_jogo(no_pc, capfd, fita, "--no-jogo", "--trechos", "1:um,2:dois")
    assert rc == 0 and [(c["lugar"], c["modelo"]) for c in dito["controles"]] == [(1, "edge"), (2, "edge")]
    assert sorted((p["faz"], p["em"], p["erro"]) for p in dito["passos"]) == [("controle.gravacao", n, "") for n in (1, 2)]
    um, dois = (p["aos_s"] for p in dito["passos"])
    assert abs(um - dois) < 0.15
    for ruim in ((), ("--trechos", "1:um,1:dois"), ("--trechos", "1:tres"), ("--trechos", "um"), ("--trechos", "5:um")):
        assert _no_jogo(no_pc, capfd, fita, "--no-jogo", *ruim)[0] == 2, ruim


@pytest.mark.parametrize("da_fita", [True, False])
def test_no_jogo_o_teto_interrompe_e_solta(no_pc: _NoPc, capfd: pytest.CaptureFixture[str], da_fita: bool) -> None:
    pede = (_a_fita(no_pc, 3_000_000), "--trechos", "1:um,2:dois") if da_fita else (no_pc.roteiro(1, ESPERA_NO_PC),)
    rc, dito = _no_jogo(no_pc, capfd, *pede, "--no-jogo", "--teto-s", "0.6")
    assert (rc, dito["veredito"], dito["porque"]) == (76, "interrompido", "o teto de 0.6 s venceu")
    assert {p["erro"] for p in dito["passos"]} == {"não terminou"}
    assert no_pc.uhid.read_bytes().endswith(no_pc.ct.FioUhid.DESTRUIR.to_bytes(4, "little"))
