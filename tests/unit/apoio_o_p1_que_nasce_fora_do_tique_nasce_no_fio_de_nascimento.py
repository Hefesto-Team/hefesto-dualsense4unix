from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Callable, Coroutine, Iterator
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core import physical_report_reader as prr
from hefesto_dualsense4unix.core.evdev_reader import EvdevReader
from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
from hefesto_dualsense4unix.daemon.lifecycle import Daemon
from hefesto_dualsense4unix.daemon.subsystems import coop as coop_mod
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.integrations import virtual_pad as vp
from hefesto_dualsense4unix.profiles import loader as _loader  # noqa: F401
from hefesto_dualsense4unix.testing import FakeController

_P1 = "aabbcc000001"
_WHITE = "aabbcc000002"
_CALIB = bytes([0x05]) + bytes([0xAB]) * 40
_TIQUE_S = 1.0 / 60.0
_TIQUES_DO_WHITE = 3
_GUARDA_DO_BROKER_S = 5.0
_GUARDA_S = 2 * _GUARDA_DO_BROKER_S
_PEDIDO = "pedido"
_SOLTO = "solto"
_PRAZO = "prazo"
_ESPEROU = "esperou"
_TIQUE_DO_WHITE = "tique do White"
_TIQUE_DO_LACO = "tique com o White renascendo"
_RESPONDEU = "respondeu"


class _Pad:
    def __init__(self, identity: str | None, flavor: Any, caminho: Any) -> None:
        self.identity = identity
        self.flavor = flavor
        self.backend = "uhid"
        self.caminho = caminho
        self.entradas: list[float] = []
        self.parado = False

    def forward_buttons(self, pressed: frozenset[str]) -> None:
        self.entradas.append(time.monotonic())

    def forward_analog(self, *args: Any, **kwargs: Any) -> None:
        pass

    def forward_triggers(self, *args: Any, **kwargs: Any) -> None:
        pass

    def pump_ff(self) -> None:
        pass

    def is_active(self) -> bool:
        return not self.parado

    def stop(self) -> None:
        self.parado = True


class _Leitor(EvdevReader):
    def __init__(self) -> None:
        self._grab_state = "held"

    def set_grab(self, grab: bool) -> bool:
        return True

    def stop(self) -> None:
        pass

    def snapshot(self) -> Any:
        return SimpleNamespace(lx=128, ly=128, rx=128, ry=128, l2_raw=0, r2_raw=0,
                               buttons_pressed=frozenset(), apertos=None)


class _Ipc(IpcHandlersMixin):
    def __init__(self, daemon: Any) -> None:
        self.daemon = daemon


@pytest.fixture
def mesa(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> Iterator[SimpleNamespace]:
    from hefesto_dualsense4unix.utils import session as session_mod

    monkeypatch.setattr(session_mod, "config_dir", lambda ensure=False: tmp_path)
    monkeypatch.setattr(prr, "PhysicalReportReader", lambda **_k: None)
    for nome in ("_materialize_launch_env", "_broker_hide_player",
                 "_start_player_motion_reader", "_armar_sossego_do_launch_env"):
        monkeypatch.setattr(coop_mod.CoopManager, nome, lambda self, *a, **k: None)
    for nome in ("_set_controller_grab", "start_motion_reader", "stop_motion_reader",
                 "_materialize_launch_env", "soltar_a_ativacao", "notify_vpad_degradado"):
        monkeypatch.setattr(gp, nome, lambda *a, **k: None)
    monkeypatch.setattr(gp, "read_primary_calibration", lambda _d: None)
    monkeypatch.setattr(gp, "controller_allows_uhid", lambda _d: True)
    monkeypatch.setattr(gp, "_ha_jogo_em_foco", lambda _d: False)
    monkeypatch.setattr(gp, "make_primary_rumble_sink", lambda _d: None)
    monkeypatch.setattr(gp, "make_primary_replica_sinks", lambda _d: {})
    estado = SimpleNamespace(falhar=False, pedidos=[], pads={}, ordem=[],
                             soltar=threading.Event())
    laco = threading.current_thread()
    esperar = vp.PedidoDePad.esperar

    def _esperar(pedido: vp.PedidoDePad, prazo_s: float | None = None) -> bool:
        if threading.current_thread() is laco and not estado.soltar.is_set():
            estado.ordem.append(_ESPEROU)
        return esperar(pedido, prazo_s)

    monkeypatch.setattr(vp.PedidoDePad, "esperar", _esperar)

    def _fabrica(flavor: Any, **kwargs: Any) -> _Pad | None:
        identidade = kwargs.get("identity")
        if identidade is None:
            estado.pedidos.append(threading.current_thread().name)
            estado.ordem.append(_PEDIDO)
            if not estado.soltar.wait(_GUARDA_DO_BROKER_S):
                estado.ordem.append(_PRAZO)
            if estado.falhar:
                return None
        pad = _Pad(identidade, flavor, kwargs.get("caminho"))
        estado.pads[str(identidade)] = pad
        return pad

    monkeypatch.setattr(vp, "make_virtual_pad", _fabrica)
    daemon = Daemon(controller=FakeController())
    daemon.config.coop_enabled = True
    daemon._fio_de_nascimento = vp.FioDeNascimento()
    gravados: list[tuple[str, Any]] = []
    monkeypatch.setattr(daemon, "gravar_o_modo_escolhido", lambda modo, **_k: gravados.append(
        (modo, daemon._gamepad_device)))
    manager = coop_mod.get_coop_manager(daemon)
    coop_mod.calibration_cache(daemon)[_WHITE] = _CALIB
    white = coop_mod._SecondaryPlayer(
        identity=_WHITE, evdev_path="/dev/input/event92", reader=_Leitor(), player_index=2,
    )
    manager._players[_WHITE] = white
    m = SimpleNamespace(daemon=daemon, manager=manager, white=white, gravados=gravados,
                        estado=estado)
    _ate(m, lambda: white.vpad is not None)
    yield m
    estado.soltar.set()
    fio = daemon._fio_de_nascimento._thread
    daemon._fio_de_nascimento.parar()
    if fio is not None:
        fio.join(timeout=_GUARDA_S)
        assert not fio.is_alive(), "o fio de nascimento passou do fim do teste"


def _fechar(daemon: Any) -> None:
    fechar = getattr(gp, "fechar_o_p1_que_nasceu", None)
    if fechar is not None:
        fechar(daemon)


def _soltar(m: SimpleNamespace) -> None:
    m.estado.ordem.append(_SOLTO)
    m.estado.soltar.set()


def _tique_sem_dormir(m: SimpleNamespace) -> None:
    entradas = len(m.white.vpad.entradas) if m.white.vpad is not None else 0
    m.manager.forward_all()
    _fechar(m.daemon)
    if m.white.vpad is not None:
        m.white.vpad.forward_buttons(frozenset())
        if len(m.white.vpad.entradas) > entradas:
            m.estado.ordem.append(_TIQUE_DO_WHITE)
    else:
        m.estado.ordem.append(_TIQUE_DO_LACO)
    ordem = m.estado.ordem
    if (not m.estado.soltar.is_set() and _PEDIDO in ordem
            and _tiques(ordem[ordem.index(_PEDIDO):]) >= _TIQUES_DO_WHITE):
        _soltar(m)


def _tiques(ordem: list[str]) -> int:
    return ordem.count(_TIQUE_DO_WHITE) + ordem.count(_TIQUE_DO_LACO)


def _tique(m: SimpleNamespace) -> None:
    inicio = time.monotonic()
    _tique_sem_dormir(m)
    sobra = _TIQUE_S - (time.monotonic() - inicio)
    if sobra > 0:
        time.sleep(sobra)


def _ate(m: SimpleNamespace, pronto: Callable[[], bool], prazo_s: float = _GUARDA_S) -> None:
    limite = time.monotonic() + prazo_s
    while not pronto():
        assert time.monotonic() < limite, "o pad não nasceu no prazo"
        _tique(m)


def _antes(ordem: list[str], primeiro: str, depois: str) -> bool:
    return (primeiro in ordem and depois in ordem
            and ordem.index(primeiro) < ordem.index(depois))


def _ninguem_esperou_o_p1(m: SimpleNamespace, marco: str, quem: str) -> None:
    ordem = m.estado.ordem
    if _ESPEROU in ordem:
        if marco in ordem and ordem.index(marco) < ordem.index(_ESPEROU):
            quem = "o tique"
        pytest.fail(f"{quem} esperou o P1 no laço: esperou a entrega antes de o broker "
                    f"ser solto ({ordem})")
    if _PRAZO in ordem:
        if marco in ordem and ordem.index(marco) < ordem.index(_PRAZO):
            quem = "o tique"
        pytest.fail(f"{quem} esperou o P1 no laço: o broker respondeu pela guarda, "
                    f"sem que o tique o soltasse ({ordem})")


def _o_white_jogou_com_o_p1_em_voo(m: SimpleNamespace) -> None:
    ordem = m.estado.ordem
    assert _antes(ordem, _PEDIDO, _SOLTO), f"o broker não foi solto ({ordem})"
    jogadas = ordem[ordem.index(_PEDIDO):ordem.index(_SOLTO)].count(_TIQUE_DO_WHITE)
    assert jogadas >= _TIQUES_DO_WHITE, f"o White parou enquanto o P1 nascia ({ordem})"


def _no_laco(m: SimpleNamespace, pedido: Callable[[], Coroutine[Any, Any, Any]]) -> Any:
    async def _correr() -> Any:
        parar = asyncio.Event()

        async def _laco() -> None:
            while not parar.is_set():
                _tique_sem_dormir(m)
                await asyncio.sleep(_TIQUE_S)

        laco = asyncio.create_task(_laco())
        await asyncio.sleep(_TIQUE_S)
        try:
            return await pedido()
        finally:
            m.estado.ordem.append(_RESPONDEU)
            parar.set()
            await laco

    return asyncio.run(_correr())


def _respondeu_depois_do_pad(m: SimpleNamespace) -> None:
    _ninguem_esperou_o_p1(m, _RESPONDEU, "o laço (a IPC ou o tique)")
    assert _antes(m.estado.ordem, _SOLTO, _RESPONDEU), (
        f"a IPC respondeu antes de o pad existir ({m.estado.ordem})")
    ordem = m.estado.ordem
    assert _tiques(ordem[ordem.index(_PEDIDO):ordem.index(_SOLTO)]) >= _TIQUES_DO_WHITE, (
        f"o laço parou enquanto o P1 nascia ({ordem})")


