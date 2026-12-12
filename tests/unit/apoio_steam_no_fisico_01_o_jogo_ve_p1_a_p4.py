from __future__ import annotations

from types import SimpleNamespace
from typing import Any, ClassVar

import pytest


P1 = "aabbcc000001"
P2 = "aabbcc000002"
P3 = "aabbcc000003"
P4 = "aabbcc000004"

CARTAS = {P1: 1, P2: 2, P3: 3, P4: 4}

EVDEVS = {
    P1: "/dev/input/event20",
    P4: "/dev/input/event21",
    P2: "/dev/input/event22",
    P3: "/dev/input/event23",
}


class _Leitor:
    pendentes: ClassVar[set[str]] = set()

    def __init__(self, device_path: Any = None, target_uniq: str | None = None) -> None:
        self.device_path = device_path
        self.target_uniq = target_uniq
        self.grab_state = "off"
        self.snap = SimpleNamespace(
            lx=128, ly=128, rx=128, ry=128, l2_raw=0, r2_raw=0,
            buttons_pressed=frozenset(),
        )

    def start(self) -> bool:
        return True

    def set_grab(self, grab: bool) -> bool:
        if grab and self.target_uniq in type(self).pendentes:
            self.grab_state = "pending"
            return True
        self.grab_state = "held" if grab else "off"
        return True

    def stop(self) -> None:
        return None

    def snapshot(self) -> Any:
        return self.snap


class _Vpad:
    def __init__(self, identidade: str) -> None:
        self.identidade = identidade
        self.flavor = "dualsense"

    def stop(self) -> None:
        return None

    def forward_analog(self, **_kw: int) -> None:
        return None

    def forward_buttons(self, _pressed: frozenset[str]) -> None:
        return None

    def pump_ff(self) -> None:
        return None


@pytest.fixture
def nascimentos(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    ordem: list[str] = []
    _Leitor.pendentes = set()
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.evdev_reader.InputDirWatch.poll", lambda self: True
    )
    monkeypatch.setattr("hefesto_dualsense4unix.core.evdev_reader.EvdevReader", _Leitor)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.evdev_reader.discover_dualsense_evdevs",
        lambda: dict(EVDEVS),
    )

    def _nasce(_flavor: Any, *, identity: str | None = None, **_kw: Any) -> _Vpad:
        ordem.append(str(identity))
        return _Vpad(str(identity))

    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.virtual_pad.make_virtual_pad", _nasce
    )
    monkeypatch.setattr(
        "hefesto_dualsense4unix.daemon.launch_env.materialize_launch_env",
        lambda daemon: None,
    )
    monkeypatch.setattr("hefesto_dualsense4unix.core.sysfs_leds.discover", lambda: {})
    return ordem


def _daemon(cartas: dict[str, int] | None = CARTAS) -> Any:
    registro = (
        SimpleNamespace(numero_da_lampada=lambda mac, assign=False: cartas.get(mac))
        if cartas is not None
        else None
    )
    return SimpleNamespace(
        config=SimpleNamespace(coop_enabled=True, gamepad_flavor="dualsense"),
        _gamepad_device=object(),
        controller=SimpleNamespace(
            primary_uniq=P1,
            _evdev=SimpleNamespace(_device_path="/dev/input/event20"),
        ),
        identity_registry=registro,
        _coop_manager=None,
    )


