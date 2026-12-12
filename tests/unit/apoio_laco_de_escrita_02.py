from __future__ import annotations

import threading
import types
from typing import Any

import hidapi
import pytest

from hefesto_dualsense4unix.core import backend_pydualsense as bp


class _LoggerDeMentira:
    def __init__(self) -> None:
        self.linhas: list[tuple[str, str, dict[str, Any]]] = []

    def _guardar(self, nivel: str, evento: str, **campos: Any) -> None:
        self.linhas.append((nivel, evento, campos))

    def debug(self, evento: str, **campos: Any) -> None:
        self._guardar("debug", evento, **campos)

    def info(self, evento: str, **campos: Any) -> None:
        self._guardar("info", evento, **campos)

    def warning(self, evento: str, **campos: Any) -> None:
        self._guardar("warning", evento, **campos)

    def error(self, evento: str, **campos: Any) -> None:
        self._guardar("error", evento, **campos)

    def eventos(self, nome: str) -> list[dict[str, Any]]:
        return [campos for _n, evento, campos in self.linhas if evento == nome]


class _HidDevice:
    def __init__(self) -> None:
        self.bloqueante = True


class _DispositivoDoLaco:
    def __init__(self) -> None:
        self._device = _HidDevice()

    def _vazio(self) -> None:
        assert not self._device.bloqueante, (
            "leitura vazia com o handle bloqueante: no aparelho a leitura não voltaria"
        )


def _trocar_o_modo(dev: _HidDevice, nonblock: int) -> int:
    dev.bloqueante = not nonblock
    return 0


@pytest.fixture(autouse=True)
def _o_c_do_hidapi(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        hidapi, "hidapi", types.SimpleNamespace(hid_set_nonblocking=_trocar_o_modo)
    )


def _estado_do_cabo() -> bytes:
    return bytes([0x01]) + bytes(63)


def _handle_do_laco() -> bp._PinnedPyDualSense:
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
    inst._write_lock = threading.Lock()
    return inst


def _read_input_do_upstream(in_report: Any) -> None:
    list(in_report)[1:]


