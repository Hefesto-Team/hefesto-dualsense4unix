from __future__ import annotations

import sys
from typing import Any
from unittest.mock import MagicMock

import pytest

from hefesto_dualsense4unix.integrations.uinput_mouse import (
    DEFAULT_POLL_HZ,
    UinputMouseDevice,
)


def _fake_uinput_module() -> MagicMock:
    mod = MagicMock()
    for i, name in enumerate(
        (
            "REL_X", "REL_Y", "REL_WHEEL", "REL_HWHEEL",
            "BTN_LEFT", "BTN_RIGHT", "BTN_MIDDLE",
            "KEY_UP", "KEY_DOWN", "KEY_LEFT", "KEY_RIGHT",
            "KEY_ENTER", "KEY_ESC",
        )
    ):
        setattr(mod, name, (1, i))
    return mod


def _started_device(
    monkeypatch: pytest.MonkeyPatch,
    poll_hz: int = DEFAULT_POLL_HZ,
) -> tuple[UinputMouseDevice, MagicMock, MagicMock]:
    fake_mod = _fake_uinput_module()
    fake_device = MagicMock()
    fake_mod.Device.return_value = fake_device
    monkeypatch.setitem(sys.modules, "uinput", fake_mod)
    dev = UinputMouseDevice(poll_hz=poll_hz)
    assert dev.start() is True
    return dev, fake_mod, fake_device


def _rel_sum(fake_device: MagicMock, code: Any) -> int:
    return sum(
        c[1][1] for c in fake_device.method_calls
        if c[0] == "emit" and c[1][0] == code
    )


