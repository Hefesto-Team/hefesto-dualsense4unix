from __future__ import annotations

from typing import Any

from pydualsense.enums import ConnectionType
from pydualsense.pydualsense import DSAudio, DSLight, DSTrigger

from hefesto_dualsense4unix.core import backend_pydualsense as bp

KEY_1 = "AA:BB:CC:00:00:01"
KEY_2 = "AA:BB:CC:00:00:02"

FLAG1_NO_CABO, MUDO_NO_CABO = 2, 10
FLAG1_NO_RADIO, MUDO_NO_RADIO = 4, 12


def _handle_recem_nascido(*, radio: bool = True) -> Any:
    handle = bp._PinnedPyDualSense.__new__(bp._PinnedPyDualSense)
    handle.leftMotor = 0
    handle.rightMotor = 0
    handle.light = DSLight()
    handle.audio = DSAudio()
    handle.triggerL = DSTrigger()
    handle.triggerR = DSTrigger()
    handle.conType = ConnectionType.BT if radio else ConnectionType.USB
    handle._suppress_leds = bool(radio)
    handle._rumble_active = False
    handle._rumble_stop_pending = False
    handle._bt_seq = 0
    handle._raw_trigger_left = None
    handle._raw_trigger_right = None
    handle._volumes_audio = [None, None, None, None]
    handle._preamp_audio = None
    handle._mic_led_desejado = None
    handle._mic_mute_desejado = None
    return handle


def _ctl_com(handle: Any, key: str = KEY_1) -> bp.PyDualSenseController:
    ctl = bp.PyDualSenseController()
    ctl._handles = {key: handle}
    ctl._primary_key = key
    return ctl


