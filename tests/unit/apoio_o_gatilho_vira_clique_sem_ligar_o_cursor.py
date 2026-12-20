from __future__ import annotations

import sys
import types
from typing import Any

import pytest

from hefesto_dualsense4unix.core import acoes_de_botao as acoes
from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.integrations.uinput_mouse import UinputMouseDevice

CENTRO = dict(lx=128, ly=128, rx=128, ry=128)


class _Ev:
    def __init__(self, nome: str) -> None:
        self.nome = nome


class _UinputGravador(types.ModuleType):
    def __init__(self) -> None:
        super().__init__("uinput")
        self.capacidades: list[str] = []
        self.saiu: list[tuple[str, int]] = []

    def __getattr__(self, nome: str) -> Any:
        if nome.startswith(("KEY_", "BTN_", "REL_")):
            return _Ev(nome)
        raise AttributeError(nome)

    def Device(self, caps: Any, name: str = "") -> Any:  # noqa: N802
        self.capacidades = [c.nome for c in caps]
        mod = self

        class _Dev:
            def emit(self, ev: Any, valor: int, syn: bool = True) -> None:
                mod.saiu.append((ev.nome, valor))

            def syn(self) -> None:
                pass

            def destroy(self) -> None:
                pass

        return _Dev()


@pytest.fixture
def uinput(monkeypatch: pytest.MonkeyPatch) -> _UinputGravador:
    mod = _UinputGravador()
    monkeypatch.setitem(sys.modules, "uinput", mod)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.uinput_keyboard.fake_mode_enabled", lambda: False)
    return mod


def _mouse(uinput: _UinputGravador, escolhas: dict[str, str] | None) -> UinputMouseDevice:
    dev = UinputMouseDevice()
    assert dev.start()
    if escolhas is not None:
        do_mouse, _teclado, _sem = acoes.resolver(escolhas)
        dev.set_button_actions(do_mouse, acoes.botoes_calados(escolhas))
    return dev


def _estado(**campos: int) -> ControllerState:
    base = dict(battery_pct=80, connected=True, transport="usb", l2_raw=0, r2_raw=0)
    return ControllerState(**{**base, **campos})  # type: ignore[arg-type]


P2 = "aa:bb:cc:00:00:02"


class _UinputPorDevice(types.ModuleType):
    def __init__(self) -> None:
        super().__init__("uinput")
        self.saiu: dict[str, list[tuple[str, int]]] = {}

    def __getattr__(self, nome: str) -> Any:
        if nome.startswith(("KEY_", "BTN_", "REL_")):
            return _Ev(nome)
        raise AttributeError(nome)

    def Device(self, caps: Any, name: str = "") -> Any:  # noqa: N802
        gravado = self.saiu.setdefault(name, [])

        class _Dev:
            def emit(self, ev: Any, valor: int, syn: bool = True) -> None:
                gravado.append((ev.nome, valor))

            def syn(self) -> None:
                pass

            def destroy(self) -> None:
                pass

        return _Dev()


class _OskDeMentira:
    def __init__(self) -> None:
        self.toques: list[tuple[str, str]] = []

    def dispatch_token(self, token: str, fase: str) -> None:
        self.toques.append((token, fase))


def _saidas(mod: _UinputPorDevice) -> tuple[list[tuple[str, int]], list[tuple[str, int]]]:
    from hefesto_dualsense4unix.integrations.uinput_keyboard import DEVICE_NAME as TECLADO
    from hefesto_dualsense4unix.integrations.uinput_mouse import DEVICE_NAME as MOUSE

    return mod.saiu.get(MOUSE, []), mod.saiu.get(TECLADO, [])


