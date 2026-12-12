from __future__ import annotations


from hefesto_dualsense4unix.core.evdev_reader import EvdevReader

KEY_1 = "AA:BB:CC:00:00:01"
KEY_2 = "AA:BB:CC:00:00:02"
UNIQ_1 = "aabbcc000001"
UNIQ_2 = "aabbcc000002"


def _null_evdev() -> EvdevReader:
    reader = EvdevReader(device_path=None)
    reader._device_path = None
    return reader


class _FakeTrigger:
    def __init__(self) -> None:
        self.mode: object = None
        self.forces: list[int] = [0] * 7

    def setForce(self, idx: int, value: int) -> None:  # noqa: N802
        self.forces[idx] = value


class _FakeLight:
    def __init__(self) -> None:
        self.colors: list[tuple[int, int, int]] = []
        self.playerNumber: object = None

    def setColorI(self, r: int, g: int, b: int) -> None:  # noqa: N802
        self.colors.append((r, g, b))


class _FakeAudio:
    def __init__(self) -> None:
        self.mic_led_history: list[bool] = []

    def setMicrophoneLED(self, flag: bool) -> None:  # noqa: N802
        self.mic_led_history.append(flag)


class _FakeHandle:
    def __init__(self, *, connected: bool = True, transport_name: str = "USB") -> None:
        self.connected = connected
        self.triggerL = _FakeTrigger()
        self.triggerR = _FakeTrigger()
        self.light = _FakeLight()
        self.audio = _FakeAudio()
        self.left_motor: list[int] = []
        self.right_motor: list[int] = []
        self.closed = False
        self.conType = type("CT", (), {"name": transport_name})()

    def setLeftMotor(self, intensity: int) -> None:  # noqa: N802
        self.left_motor.append(intensity)

    def setRightMotor(self, intensity: int) -> None:  # noqa: N802
        self.right_motor.append(intensity)

    def close(self) -> None:
        self.closed = True


