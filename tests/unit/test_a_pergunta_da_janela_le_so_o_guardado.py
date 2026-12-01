"""A pergunta da janela lê só o guardado: o fio do laço não abre o ``/sys``, o HCI nem o broker.

O-SYSFS-E-O-BROKER-SAEM-DO-FIO-DO-LACO-01. Quatro controles (cabo, rádio, cabo, rádio), a central
do rádio ligada ao dono do BlueZ e o broker que veste o pad; cem perguntas do estado e dez
``controller.list`` pelo despacho do servidor. Mordidas: ``DonoVivo._enderecos_do_kernel`` e
``_lugares`` lendo direto; ``_o_broker_atende`` perguntando ao broker no laço.
"""
from __future__ import annotations

import asyncio
import json
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
from hefesto_dualsense4unix.integrations import bluez_dbus as bd
from hefesto_dualsense4unix.integrations.central_do_radio import CentralDoRadio
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.testing import FakeController
from tests.unit import bluez_de_mentira as bm

PERGUNTAS_DO_ESTADO = 100
LISTAS = 10
DEMORA_S = 0.05
ROUPA_DO_DUALSENSE = 0x0CE6
_OS_QUATRO = tuple(f"aabbcc00000{n}" for n in range(1, 5))
_TRANSPORTES = ("usb", "bt", "usb", "bt")


class _Sonda:
    """Anota o que abre arquivo no fio do laço, e quem chama cada leitor de mentira, por fio."""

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
                           flavor="dualsense", product=ROUPA_DO_DUALSENSE)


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
    daemon.roupa_do_pad = ROUPA_DO_DUALSENSE
    daemon._hidraw_broker_client = SimpleNamespace(
        is_available=_SONDA.leitor("broker", True, sysfs))
    daemon._broker_atende_visto = (time.monotonic() - 60.0, True)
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
    assert "result" in corpo, corpo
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
    }, f"o fio do laço leu o kernel, o sysfs ou o broker: {sonda.leituras}"
    assert sonda.aberturas == [], f"o fio do laço abriu arquivo: {sonda.aberturas[:10]}"
    assert sonda.leituras.get("broker"), "o broker não foi perguntado nem fora do laço"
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
    assert no_laco.lugar == "pci-0000:0c:00.3-usb-0:1.4", "o laço não leu o guardado de agora"
