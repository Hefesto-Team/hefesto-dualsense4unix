from __future__ import annotations

from typing import Any

from pydualsense.pydualsense import DSAudio, DSLight, DSTrigger

from hefesto_dualsense4unix.core import backend_pydualsense as bp


class _NoDeLed:
    def __init__(self) -> None:
        self.rgb_calls: list[tuple[int, int, int]] = []
        self.player_calls: list[tuple[bool, ...]] = []

    def set_rgb(self, r: int, g: int, b: int) -> bool:
        self.rgb_calls.append((r, g, b))
        return True

    def set_players(self, bits: tuple[bool, ...]) -> bool:
        self.player_calls.append(tuple(bits))
        return True

    def invalidate_cache(self) -> None:
        return None


EFEITO_DO_PERFIL = bp.TriggerEffect(mode=1, forces=(5, 200, 0, 0, 0, 0, 0))


def _handle_que_monta_o_report(transporte: str) -> Any:
    from pydualsense.enums import ConnectionType

    handle = bp._PinnedPyDualSense.__new__(bp._PinnedPyDualSense)
    handle.conType = ConnectionType.BT if transporte == "radio" else ConnectionType.USB
    handle.leftMotor = 0
    handle.rightMotor = 0
    handle._rumble_active = False
    handle._rumble_stop_pending = False
    handle._suppress_leds = False
    handle._volumes_audio = None
    handle._mic_mute_desejado = None
    handle._preamp_audio = None
    handle._raw_trigger_right = None
    handle._raw_trigger_left = None
    handle.light = DSLight()
    handle.audio = DSAudio()
    handle.triggerR = DSTrigger()
    handle.triggerL = DSTrigger()
    return handle


