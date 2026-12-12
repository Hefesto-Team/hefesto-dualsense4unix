from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any


from hefesto_dualsense4unix.core.backend_pydualsense import PyDualSenseController
from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.core.evdev_reader import EvdevReader
from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
from hefesto_dualsense4unix.daemon.lifecycle import DaemonConfig
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.profiles.manager import ProfileManager

MACS = (
    "AA:BB:CC:00:00:01",
    "AA:BB:CC:00:00:02",
    "AA:BB:CC:00:00:03",
    "AA:BB:CC:00:00:04",
)
UNIQS = tuple(m.replace(":", "").lower() for m in MACS)
BATERIAS = (90, 40, 10, 90)


class _Handle:
    def __init__(self, bateria: int, transporte: str) -> None:
        self.connected = True
        self.conType = type("CT", (), {"name": transporte})()
        self.battery = SimpleNamespace(Level=bateria, State=None)
        self.motores: list[tuple[str, int]] = []

    def setLeftMotor(self, intensidade: int) -> None:  # noqa: N802
        self.motores.append(("forte", intensidade))

    def setRightMotor(self, intensidade: int) -> None:  # noqa: N802
        self.motores.append(("fraco", intensidade))

    def par(self) -> tuple[int, int]:
        ultimos = dict(self.motores[-2:])
        return ultimos["fraco"], ultimos["forte"]


class _Mesa:
    def __init__(self, tmp_path: Path, politica: Any = "auto") -> None:
        reader = EvdevReader(device_path=None)
        reader._device_path = None
        self.backend = PyDualSenseController(evdev_reader=reader)
        self.handles = [
            _Handle(b, t) for b, t in zip(BATERIAS, ("USB", "USB", "BT", "BT"), strict=True)
        ]
        self.backend._handles = dict(zip(MACS, self.handles, strict=True))
        self.backend._primary_key = MACS[0]
        self.store = StateStore()
        self.store.update_controller_state(
            ControllerState(battery_pct=BATERIAS[0], l2_raw=0, r2_raw=0,
                            connected=True, transport="usb")
        )
        self.config = DaemonConfig()
        self.config.rumble_policy = politica
        self.daemon = SimpleNamespace(
            config=self.config,
            store=self.store,
            controller=self.backend,
            _rumble_engine=None,
            _last_auto_mult=0.7,
            _last_auto_change_at=0.0,
        )
        self.server = IpcServer(
            controller=self.backend,
            store=self.store,
            profile_manager=ProfileManager(controller=self.backend, store=self.store),
            socket_path=tmp_path / "funil.sock",
            daemon=self.daemon,
        )

    def com_orcamento(self, orcamento: str) -> None:
        self.config.orcamento_da_mesa = lambda: orcamento

    def limpar(self) -> None:
        for h in self.handles:
            h.motores.clear()


