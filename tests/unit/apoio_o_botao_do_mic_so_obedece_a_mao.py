from __future__ import annotations

from typing import Any

import pytest

from hefesto_dualsense4unix.core import backend_pydualsense as bp
from hefesto_dualsense4unix.core import physical_report_reader as prr
from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.integrations.dualsense_bt_audio import STATUS_MIC_MUDO

_PERIODO_S = 1.0 / 250.0

MUDO = STATUS_MIC_MUDO
LIVRE = 0x00

_QUATRO = ("aabbcc000001", "aabbcc000002", "aabbcc000003", "aabbcc000004")


@pytest.fixture(autouse=True)
def _relogio(monkeypatch: pytest.MonkeyPatch) -> None:
    marca = {"agora": 0.0}

    def _andar() -> float:
        marca["agora"] += _PERIODO_S
        return marca["agora"]

    monkeypatch.setattr(bp, "_relogio_da_borda", _andar)


class _Handle(bp._PinnedPyDualSense):
    def __new__(cls) -> Any:
        return object.__new__(cls)

    def __init__(self) -> None:
        self._audio_status = None
        self._mic_mute_desejado = None
        self.zerar_estado_da_borda_do_mic()

    def readInput(self, in_report: Any) -> None:  # noqa: N802
        del in_report


def _report(transporte: str, *, status: int, botao: bool) -> bytes:
    if transporte == "cabo":
        corpo = bytearray(64)
        corpo[0] = prr.INPUT_REPORT_USB
        base = 1
    else:
        corpo = bytearray(prr.INPUT_REPORT_BT_SIZE)
        corpo[0] = prr.INPUT_REPORT_BT
        base = 2
    corpo[base + prr.JACK_STATUS_OFFSET] = status
    if botao:
        corpo[base + prr.BUTTONS2_OFFSET] |= prr.MIC_BUTTON_BIT
    if transporte == "radio":
        crc = prr.bt_crc32(bytes(corpo[:-4]), seed=prr.BT_INPUT_CRC_SEED)
        corpo[-4:] = crc.to_bytes(4, "little")
    return bytes(corpo)


def _segurar(
    h: Any, transporte: str, *, status: int, botao: bool = False, s: float = 1.0
) -> None:
    for _ in range(max(1, round(s / _PERIODO_S))):
        h._consumir_report(_report(transporte, status=status, botao=botao))


def _apertar(h: Any, transporte: str, *, antes: int, depois: int | None = None) -> None:
    fim = antes if depois is None else depois
    _segurar(h, transporte, status=antes, botao=True, s=0.02)
    _segurar(h, transporte, status=fim, botao=True, s=0.06)
    _segurar(h, transporte, status=fim, botao=False, s=1.0)


class _LockFalso:
    def __enter__(self) -> None:
        return None

    def __exit__(self, *_: Any) -> None:
        return None


def _backend(handles: dict[str, Any]) -> Any:
    b = bp.PyDualSenseController.__new__(bp.PyDualSenseController)
    b._handles = handles
    b._abrindo = {}
    b._io_lock = _LockFalso()
    b._mic_mute_by_uniq = {}
    return b


def _seq(backend: Any, uniq: str) -> int:
    return int(backend.bordas_do_mic()[uniq][0])


_TRANSPORTES = pytest.mark.parametrize("transporte", ["cabo", "radio"])


class _Daemon:
    def __init__(self, controller: Any) -> None:
        self.bus = EventBus()
        self.controller = controller
        self._parando = False

    def _is_stopping(self) -> bool:
        return self._parando


