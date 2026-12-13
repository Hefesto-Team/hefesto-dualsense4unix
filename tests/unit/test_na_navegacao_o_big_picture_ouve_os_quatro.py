from __future__ import annotations

import asyncio
import gc
import inspect
import sys
import time
import types
from collections.abc import Iterator
from typing import Any, Literal
from unittest.mock import MagicMock

import pytest

from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
from hefesto_dualsense4unix.daemon.subsystems import big_picture as dono
from hefesto_dualsense4unix.daemon.subsystems import mouse as sub_mouse
from hefesto_dualsense4unix.integrations.uinput_keyboard import UinputKeyboardDevice
from hefesto_dualsense4unix.testing import FakeController
from hefesto_dualsense4unix.utils.session import NA_STEAM_BIG_PICTURE, NA_STEAM_PADRAO

P1 = "aa:bb:cc:00:00:01"
P2 = "aa:bb:cc:00:00:02"
P3 = "aa:bb:cc:00:00:03"
P4 = "aa:bb:cc:00:00:04"
QUATRO = (P1, P2, P3, P4)
IDS = ("p1", "p2", "p3", "p4")
BP = dono.NOME_DO_TECLADO


class _Ev:
    def __init__(self, nome: str) -> None:
        self.nome = nome


class _Uinput(types.ModuleType):

    def __init__(self) -> None:
        super().__init__("uinput")
        self.saiu: list[tuple[str, str, int]] = []

    def __getattr__(self, nome: str) -> Any:
        if nome.startswith(("KEY_", "BTN_", "REL_", "ABS_")):
            return _Ev(nome)
        raise AttributeError(nome)

    def Device(self, caps: Any, name: str = "", **_: Any) -> Any:  # noqa: N802
        mod = self

        class _Dev:
            def emit(self, ev: Any, valor: int, syn: bool = True) -> None:
                mod.saiu.append((name, getattr(ev, "nome", str(ev)), valor))

            def syn(self) -> None:
                pass

            def destroy(self) -> None:
                pass

        return _Dev()


@pytest.fixture(autouse=True)
def _o_daemon_de_cada_caso_sai_com_ele() -> Iterator[None]:
    yield
    gc.collect()


@pytest.fixture
def uinput(monkeypatch: pytest.MonkeyPatch) -> _Uinput:
    mod = _Uinput()
    monkeypatch.setitem(sys.modules, "uinput", mod)
    return mod


def _estado(transporte: Literal["usb", "bt"]) -> ControllerState:
    return ControllerState(
        battery_pct=80, connected=True, transport=transporte, l2_raw=0, r2_raw=0)


def _parado() -> dict[str, int]:
    return {"lx": 128, "ly": 128, "rx": 128, "ry": 128, "l2_raw": 0, "r2_raw": 0}


class _Mesa:

    def __init__(
        self, monkeypatch: pytest.MonkeyPatch, uinput: _Uinput, *,
        transporte: Literal["usb", "bt"] = "usb",
        mouse: bool = True, na_steam: str = NA_STEAM_BIG_PICTURE, janela: str = "steam",
        ligado: bool = True,
    ) -> None:
        self.aperta: dict[str, set[str]] = {u: set() for u in QUATRO}
        self.na_mesa: list[str] = list(QUATRO)
        self.tiques = 0
        self.uinput = uinput
        monkeypatch.setattr("hefesto_dualsense4unix.daemon.lifecycle.INPUT_GRACE_SEC", 0.0)
        mesa = self

        class _Snap:
            @property
            def buttons_pressed(self) -> list[str]:
                mesa.tiques += 1
                return sorted(mesa.aperta[P1])

        fc = FakeController(transport=transporte,
                            states=[_estado(transporte)])
        evdev = MagicMock()
        evdev.is_available.return_value = True
        evdev.snapshot.side_effect = lambda: _Snap()
        fc._evdev = evdev  # type: ignore[attr-defined]
        fc.primary_uniq = P1  # type: ignore[attr-defined]
        fc.alvos_conectados = lambda: {  # type: ignore[attr-defined]
            f"/dev/hidraw{i}": u for i, u in enumerate(mesa.na_mesa)}
        self.daemon = Daemon(
            controller=fc,
            config=DaemonConfig(
                poll_hz=1000, ipc_enabled=False, udp_enabled=False,
                autoswitch_enabled=False, mouse_emulation_enabled=mouse,
                keyboard_emulation_enabled=False,
            ),
        )
        self.daemon.store.record_window_detect_read("x11", janela)
        self.daemon._big_picture = dono.BigPicture(ligado=ligado, na_steam=na_steam)
        self.teclado = UinputKeyboardDevice()
        assert self.teclado.start()
        self.daemon._keyboard_device = self.teclado
        if mouse:
            from hefesto_dualsense4unix.integrations.uinput_mouse import UinputMouseDevice

            self.daemon._mouse_device = UinputMouseDevice(poll_hz=1000)
            assert self.daemon._mouse_device.start()
        monkeypatch.setattr(
            "hefesto_dualsense4unix.daemon.subsystems.poll._snapshots_do_coop", lambda d: {})
        monkeypatch.setattr(
            "hefesto_dualsense4unix.daemon.subsystems.poll._sentados_no_coop",
            lambda d: frozenset())
        monkeypatch.setattr(
            "hefesto_dualsense4unix.daemon.subsystems.poll._entradas_do_hub",
            lambda d: lambda uniq: {"buttons": sorted(mesa.aperta[uniq]), **_parado()})
        self._tarefa: asyncio.Task[Any] | None = None

    async def __aenter__(self) -> _Mesa:
        self._tarefa = asyncio.create_task(self.daemon.run())
        prazo = time.monotonic() + 10.0
        while self.daemon._reconnect_task is None and time.monotonic() < prazo:
            await asyncio.sleep(0.005)
        assert self.daemon._reconnect_task is not None, (
            "o run() não chegou ao fim da subida: o perfil reposto mudaria o mouse no meio")
        await self.passam_tiques(3)
        self.uinput.saiu.clear()
        return self

    async def __aexit__(self, *_: object) -> None:
        self.daemon.stop()
        assert self._tarefa is not None
        await self._tarefa

    async def passam_tiques(self, n: int = 4) -> None:
        alvo = self.tiques + n
        prazo = time.monotonic() + 5.0
        while self.tiques < alvo and time.monotonic() < prazo:
            await asyncio.sleep(0.005)
        assert self.tiques >= alvo, "o laço não andou"

    async def aperta_e_solta(self, quem: str, botao: str) -> None:
        self.aperta[quem] = {botao}
        await self.passam_tiques()
        self.aperta[quem] = set()
        await self.passam_tiques()

    def do_big_picture(self) -> list[tuple[str, int]]:
        return [(ev, v) for nome, ev, v in self.uinput.saiu if nome == BP]

    def do_computador(self) -> list[tuple[str, int]]:
        return [(ev, v) for nome, ev, v in self.uinput.saiu if nome != BP]


GESTOS = ("cross", "circle", "dpad_down")
TECLA = {"cross": "KEY_ENTER", "circle": "KEY_ESC", "dpad_down": "KEY_DOWN"}


@pytest.mark.asyncio
@pytest.mark.parametrize("mouse", [True, False], ids=["com-mouse", "sem-mouse"])
@pytest.mark.parametrize("transporte", ["usb", "bt"])
@pytest.mark.parametrize("quem", QUATRO, ids=IDS)
async def test_1_a_cruz_confirma_o_circulo_volta_e_a_seta_anda_um_passo(
    monkeypatch: pytest.MonkeyPatch, uinput: _Uinput, quem: str,
    transporte: Literal["usb", "bt"], mouse: bool,
) -> None:
    async with _Mesa(monkeypatch, uinput, transporte=transporte, mouse=mouse) as mesa:
        for botao in GESTOS:
            mesa.uinput.saiu.clear()
            await mesa.aperta_e_solta(quem, botao)
            assert mesa.do_big_picture() == [(TECLA[botao], 1), (TECLA[botao], 0)], (
                f"o {botao} do {quem} deu {mesa.do_big_picture()} no Big Picture")
            assert mesa.do_computador() == [], (
                f"o {botao} do {quem} saiu também no computador: {mesa.do_computador()}")


@pytest.mark.asyncio
async def test_1_dois_controles_ao_mesmo_tempo_somam_e_soltam_cada_um(
    monkeypatch: pytest.MonkeyPatch, uinput: _Uinput,
) -> None:
    async with _Mesa(monkeypatch, uinput) as mesa:
        mesa.aperta[P2] = {"cross"}
        await mesa.passam_tiques()
        mesa.aperta[P4] = {"cross"}
        await mesa.passam_tiques()
        mesa.aperta[P2] = set()
        await mesa.passam_tiques()
        assert ("KEY_ENTER", 0) not in mesa.do_big_picture(), (
            "o P2 soltou o Enter que o P4 ainda segura")
        mesa.aperta[P4] = set()
        await mesa.passam_tiques()
        assert mesa.do_big_picture()[-1] == ("KEY_ENTER", 0)


@pytest.mark.asyncio
@pytest.mark.parametrize("quem", (P2, P3, P4), ids=IDS[1:])
async def test_2_o_controle_que_sai_com_a_cruz_apertada_solta_e_o_que_volta_entrega(
    monkeypatch: pytest.MonkeyPatch, uinput: _Uinput, quem: str,
) -> None:
    async with _Mesa(monkeypatch, uinput) as mesa:
        mesa.aperta[quem] = {"cross"}
        await mesa.passam_tiques()
        assert mesa.do_big_picture()[-1] == ("KEY_ENTER", 1)
        mesa.na_mesa.remove(quem)
        mesa.daemon.store.record_window_detect_read("x11", "firefox")
        await mesa.passam_tiques(3)
        assert mesa.do_big_picture()[-1] == ("KEY_ENTER", 0), (
            f"o {quem} saiu e o Enter dele ficou preso")
        mesa.daemon.store.record_window_detect_read("x11", "steam")
        mesa.na_mesa.append(quem)
        mesa.uinput.saiu.clear()
        await mesa.passam_tiques()
        assert mesa.do_big_picture()[-1] == ("KEY_ENTER", 1), f"o {quem} voltou e não confirma"
        mesa.aperta[quem] = set()
        await mesa.passam_tiques()
        assert mesa.do_big_picture()[-1] == ("KEY_ENTER", 0)


async def _o_que_o_computador_recebe(
    monkeypatch: pytest.MonkeyPatch, uinput: _Uinput, quem: str, **mesa_kw: Any,
) -> tuple[list[tuple[str, int]], list[tuple[str, int]]]:
    async with _Mesa(monkeypatch, uinput, **mesa_kw) as mesa:
        for botao in GESTOS:
            await mesa.aperta_e_solta(quem, botao)
        return mesa.do_big_picture(), mesa.do_computador()


@pytest.mark.asyncio
@pytest.mark.parametrize("quem", QUATRO, ids=IDS)
async def test_3_com_a_steam_atras_o_mouse_e_o_teclado_seguem_como_hoje(
    monkeypatch: pytest.MonkeyPatch, uinput: _Uinput, quem: str,
) -> None:
    bp, computador = await _o_que_o_computador_recebe(
        monkeypatch, uinput, quem, janela="firefox")
    _, de_hoje = await _o_que_o_computador_recebe(
        monkeypatch, uinput, quem, janela="firefox", ligado=False)
    assert bp == []
    assert computador == de_hoje and computador, f"com a Steam atrás o {quem} mudou no mouse"


@pytest.mark.asyncio
@pytest.mark.parametrize("quem", QUATRO, ids=IDS)
async def test_4_no_steam_padrao_nenhum_controle_entrega_tecla_ao_big_picture(
    monkeypatch: pytest.MonkeyPatch, uinput: _Uinput, quem: str,
) -> None:
    bp, computador = await _o_que_o_computador_recebe(
        monkeypatch, uinput, quem, na_steam=NA_STEAM_PADRAO)
    _, de_hoje = await _o_que_o_computador_recebe(monkeypatch, uinput, quem, ligado=False)
    assert bp == [], f"no Steam padrão o {quem} entregou tecla ao Big Picture"
    assert computador == de_hoje and computador


@pytest.mark.asyncio
@pytest.mark.parametrize("sem_leitor", ["suspensa-sem-teclado", "pad-de-pe-sem-tabela"])
@pytest.mark.parametrize("quem", (P2, P3, P4), ids=IDS[1:])
async def test_6_sem_mouse_teclado_nem_tabela_que_os_leia_os_outros_entregam(
    monkeypatch: pytest.MonkeyPatch, uinput: _Uinput, quem: str, sem_leitor: str,
) -> None:
    mesa = _Mesa(monkeypatch, uinput)
    if sem_leitor == "suspensa-sem-teclado":
        mesa.daemon._emulation_suppressed = True
        mesa.daemon._keyboard_device = None
    else:
        mesa.daemon._gamepad_device = MagicMock()
        sem_pad: Any = lambda state, buttons_pressed: None  # noqa: E731
        mesa.daemon._dispatch_gamepad_emulation = sem_pad  # type: ignore[method-assign]
    async with mesa:
        await mesa.aperta_e_solta(quem, "cross")
        assert mesa.do_big_picture() == [("KEY_ENTER", 1), ("KEY_ENTER", 0)], (
            f"{sem_leitor}: a Cruz do {quem} deu {mesa.do_big_picture()} no Big Picture")


def test_5_a_leitura_unica_passa_pelo_gancho_antes_do_modo_do_botao() -> None:
    fonte = inspect.getsource(sub_mouse._maos_dos_outros)
    assert "levar_o_big_picture" in fonte or "_ao_big_picture" in fonte, (
        "os outros controles chegam ao mouse sem passar pelo Big Picture")


@pytest.mark.asyncio
@pytest.mark.parametrize("transporte", ["usb", "bt"])
@pytest.mark.parametrize("quem", (P2, P3, P4), ids=IDS[1:])
async def test_7_com_o_servico_pausado_os_outros_soltam_e_calam(
    monkeypatch: pytest.MonkeyPatch, uinput: _Uinput, quem: str,
    transporte: Literal["usb", "bt"],
) -> None:
    async with _Mesa(monkeypatch, uinput, transporte=transporte) as mesa:
        mesa.aperta[quem] = {"cross"}
        await mesa.passam_tiques()
        assert mesa.do_big_picture()[-1] == ("KEY_ENTER", 1)
        mesa.daemon._paused = True
        await mesa.passam_tiques()
        assert mesa.do_big_picture()[-1] == ("KEY_ENTER", 0), (
            f"pausado, o Enter do {quem} ficou preso")
        mesa.aperta[quem] = set()
        await mesa.passam_tiques()
        mesa.uinput.saiu.clear()
        for botao in GESTOS:
            await mesa.aperta_e_solta(quem, botao)
        assert mesa.do_big_picture() == [], (
            f"pausado, o {quem} deu {mesa.do_big_picture()} no Big Picture")


@pytest.mark.asyncio
@pytest.mark.parametrize("quem", (P2, P3, P4), ids=IDS[1:])
async def test_8_com_o_modo_acessivel_valendo_os_outros_soltam_e_calam(
    monkeypatch: pytest.MonkeyPatch, uinput: _Uinput, quem: str,
) -> None:
    from hefesto_dualsense4unix.core import acessivel

    pedido = acessivel.ler({acessivel.CAMPO_MAO: "direita", "ate_ms": 2000}, cps_maximo=20)
    assert pedido is not None
    try:
        async with _Mesa(monkeypatch, uinput) as mesa:
            mesa.aperta[quem] = {"cross"}
            await mesa.passam_tiques()
            assert mesa.do_big_picture()[-1] == ("KEY_ENTER", 1)
            acessivel.ACESSIVEL.pedir("ext-teste", pedido)
            await mesa.passam_tiques()
            assert acessivel.ACESSIVEL.vale() is not None
            assert mesa.do_big_picture()[-1] == ("KEY_ENTER", 0), (
                f"com o Modo acessível, o Enter do {quem} ficou preso")
            mesa.aperta[quem] = set()
            await mesa.passam_tiques()
            mesa.uinput.saiu.clear()
            acessivel.ACESSIVEL.pedir("ext-teste", pedido)
            await mesa.aperta_e_solta(quem, "cross")
            assert acessivel.ACESSIVEL.vale() is not None
            assert mesa.do_big_picture() == [], (
                f"com o Modo acessível, o {quem} deu {mesa.do_big_picture()} no Big Picture")
    finally:
        acessivel.ACESSIVEL.soltar()


@pytest.mark.asyncio
@pytest.mark.parametrize("quem", (P2, P3, P4), ids=IDS[1:])
async def test_9_quem_o_co_op_leva_pelo_pad_nao_entrega_de_novo_pela_leitura_dos_outros(
    monkeypatch: pytest.MonkeyPatch, uinput: _Uinput, quem: str,
) -> None:
    mesa = _Mesa(monkeypatch, uinput)

    def _vivos(_: Any) -> dict[str, Any]:
        return {quem: types.SimpleNamespace(buttons_pressed=sorted(mesa.aperta[quem]),
                                            **_parado())}

    monkeypatch.setattr(
        "hefesto_dualsense4unix.daemon.subsystems.poll._snapshots_do_coop", _vivos)
    mesa.daemon._gamepad_device = MagicMock()
    sem_pad: Any = lambda state, buttons_pressed: None  # noqa: E731
    mesa.daemon._dispatch_gamepad_emulation = sem_pad  # type: ignore[method-assign]
    async with mesa:
        await mesa.aperta_e_solta(quem, "cross")
        assert mesa.do_big_picture() == [], (
            f"o {quem} sentado no co-op deu {mesa.do_big_picture()} pela leitura dos outros")
