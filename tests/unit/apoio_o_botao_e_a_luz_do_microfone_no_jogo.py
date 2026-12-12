from __future__ import annotations

import os
import struct
from collections.abc import AsyncIterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.integrations import uhid_gamepad
from hefesto_dualsense4unix.integrations.uhid_gamepad import (
    UHID_INPUT2,
)
from hefesto_dualsense4unix.profiles import loader as loader_module
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.testing import FakeController


class _UhidPorFd:
    def __init__(self) -> None:
        self.proximo = 4242
        self.escritas: dict[int, list[bytes]] = {}

    def corpos(self, fd: int) -> list[bytes]:
        saida: list[bytes] = []
        for raw in list(self.escritas.get(fd, [])):
            if len(raw) < 6:
                continue
            etype, size = struct.unpack("<IH", raw[:6])
            if etype != UHID_INPUT2:
                continue
            report = raw[6 : 6 + size]
            if report and report[0] == 0x01:
                saida.append(report[1:])
        return saida


@pytest.fixture()
def uhid(monkeypatch: pytest.MonkeyPatch) -> _UhidPorFd:
    fake = _UhidPorFd()
    real_open, real_write = os.open, os.write
    real_read, real_close = os.read, os.close
    real_set_blocking = os.set_blocking

    def _eh_nosso(fd: int) -> bool:
        return fd in fake.escritas

    def _open(path: Any, *a: Any, **k: Any) -> int:
        if str(path) == uhid_gamepad.UHID_NODE:
            fd = fake.proximo
            fake.proximo += 1
            fake.escritas[fd] = []
            return fd
        return real_open(path, *a, **k)

    def _write(fd: int, data: bytes) -> int:
        if _eh_nosso(fd):
            fake.escritas[fd].append(bytes(data))
            return len(data)
        return real_write(fd, data)

    def _read(fd: int, size: int) -> bytes:
        if _eh_nosso(fd):
            raise BlockingIOError
        return real_read(fd, size)

    def _close(fd: int) -> None:
        if _eh_nosso(fd):
            return
        real_close(fd)

    def _set_blocking(fd: int, blocking: bool) -> None:
        if _eh_nosso(fd):
            return
        real_set_blocking(fd, blocking)

    monkeypatch.setattr(os, "open", _open)
    monkeypatch.setattr(os, "close", _close)
    monkeypatch.setattr(os, "set_blocking", _set_blocking)
    monkeypatch.setattr(os, "write", _write)
    monkeypatch.setattr(os, "read", _read)
    return fake


_FEATURE_09 = bytes([0x09]) + bytes.fromhex("010000ccbbaa") + bytes(13)


def _blueprint() -> dict[str, Any]:
    return {
        "descriptor": bytes([0x05, 0x01, 0x09, 0x05, 0xA1, 0x01]),
        "features": {
            0x05: bytes([0x05]) + bytes(range(40)),
            0x09: _FEATURE_09,
            0x20: bytes([0x20]) + bytes(63),
        },
    }


def _evento_de_output(corpo: bytes) -> bytes:
    report = bytes([0x02]) + corpo
    dados = bytearray(4 + uhid_gamepad.HID_MAX_DESCRIPTOR_SIZE + 2 + 1)
    dados[4 : 4 + len(report)] = report
    struct.pack_into(
        "<H", dados, 4 + uhid_gamepad.HID_MAX_DESCRIPTOR_SIZE, len(report)
    )
    return bytes(dados)


@pytest.fixture
async def servidor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, uhid: _UhidPorFd
) -> AsyncIterator[tuple[Path, Any]]:
    perfis = tmp_path / "profiles"
    perfis.mkdir()

    def _perfis(ensure: bool = False) -> Path:
        if ensure:
            perfis.mkdir(parents=True, exist_ok=True)
        return perfis

    monkeypatch.setattr(loader_module, "profiles_dir", _perfis)
    fc = FakeController(transport="usb")
    fc.connect()
    store = StateStore()
    daemon = MagicMock()
    daemon._last_state = None
    daemon.config = MagicMock(
        mouse_emulation_enabled=False,
        mouse_speed=6,
        mouse_scroll_speed=1,
        rumble_policy="balanceado",
        rumble_policy_custom_mult=0.7,
        rumble_active=None,
    )
    daemon._motion_reader = SimpleNamespace(emit_hz=0.0)
    daemon._coop_manager = None
    caminho = tmp_path / "hefesto-dualsense4unix.sock"
    server = IpcServer(
        controller=fc,
        store=store,
        profile_manager=ProfileManager(controller=fc, store=store),
        socket_path=caminho,
        daemon=daemon,
    )
    await server.start()
    try:
        yield caminho, daemon
    finally:
        await server.stop()


