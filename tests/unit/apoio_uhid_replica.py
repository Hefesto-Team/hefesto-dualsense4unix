from __future__ import annotations

import struct
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations.uhid_gamepad import (
    _GAME_REPLICA_GRACE_S,
    HID_MAX_DESCRIPTOR_SIZE,
    UHID_OPEN,
    UHID_OUTPUT,
    UHID_START,
    UhidDualSense,
)
from tests.unit.uhid_de_mentira import trocar_o_os_do_uhid

_FEATURE_09 = bytes([0x09]) + bytes.fromhex("010000ccbbaa") + bytes(13)


def _blueprint() -> dict[str, Any]:
    return {
        "descriptor": bytes([0x05, 0x01, 0x09, 0x05, 0xA1, 0x01]),
        "features": {
            0x05: bytes([0x05]) + bytes(40),
            0x09: _FEATURE_09,
            0x20: bytes([0x20]) + bytes(63),
        },
    }


class _FakeFd:
    def __init__(self) -> None:
        self.writes: list[bytes] = []
        self.reads: list[bytes] = []


@pytest.fixture()
def fake_uhid(monkeypatch: pytest.MonkeyPatch) -> _FakeFd:
    fake = _FakeFd()

    def _write(data: bytes) -> int:
        fake.writes.append(data)
        return len(data)

    def _read() -> bytes:
        if not fake.reads:
            raise BlockingIOError
        return fake.reads.pop(0)

    trocar_o_os_do_uhid(monkeypatch, ao_escrever=_write, ao_ler=_read)
    return fake


def _output_event(report: bytes) -> bytes:
    event = struct.pack("<I", UHID_OUTPUT)
    event += report.ljust(HID_MAX_DESCRIPTOR_SIZE, b"\0")[:HID_MAX_DESCRIPTOR_SIZE]
    event += struct.pack("<HB", len(report), 1)
    return event


def _evento(tipo: int) -> bytes:
    return struct.pack("<I", tipo) + bytes(8)


_BLOCO_R = bytes([0x21, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
_BLOCO_L = bytes([0x26, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1])


def _edge_report(
    *,
    flag0: int = 0,
    flag1: int = 0,
    trigger_r: bytes | None = None,
    trigger_l: bytes | None = None,
    rgb: tuple[int, int, int] | None = None,
    player_mask: int | None = None,
    weak: int = 0,
    strong: int = 0,
) -> bytes:
    body = bytearray(47)
    body[0] = flag0
    body[1] = flag1
    body[2] = weak
    body[3] = strong
    if trigger_r is not None:
        body[10:21] = trigger_r
    if trigger_l is not None:
        body[21:32] = trigger_l
    if player_mask is not None:
        body[43] = player_mask
    if rgb is not None:
        body[44:47] = bytes(rgb)
    return bytes([0x02]) + bytes(body)


class _Clock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


def _pad_em_sessao(
    fake: _FakeFd, **kwargs: Any
) -> tuple[UhidDualSense, _Clock]:
    clock = _Clock()
    pad = UhidDualSense(
        player=1, blueprint=_blueprint(), time_fn=clock, sleep_fn=lambda _s: None,
        **kwargs,
    )
    assert pad.start() is True
    fake.reads.append(_evento(UHID_START))
    fake.reads.append(_evento(UHID_OPEN))
    pad.pump_ff()
    clock.t = _GAME_REPLICA_GRACE_S + 0.5
    fake.writes.clear()
    return pad, clock


class _Sinks:
    def __init__(self) -> None:
        self.triggers: list[tuple[str, bytes]] = []
        self.cores: list[tuple[int, int, int]] = []
        self.players: list[tuple[bool, ...]] = []
        self.session_ends = 0
        self.rumbles: list[tuple[int, int]] = []

    def kwargs(self) -> dict[str, Any]:
        return {
            "trigger_sink": lambda side, block: self.triggers.append((side, block)),
            "lightbar_sink": lambda r, g, b: self.cores.append((r, g, b)),
            "player_led_sink": lambda bits: self.players.append(tuple(bits)),
            "session_end_sink": self._session_end,
            "rumble_sink": lambda w, s: self.rumbles.append((w, s)),
        }

    def _session_end(self) -> None:
        self.session_ends += 1


