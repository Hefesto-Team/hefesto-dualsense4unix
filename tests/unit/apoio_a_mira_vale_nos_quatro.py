from __future__ import annotations

import time
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.core.virtual_motion import REGISTRO, chave_de_sensor
from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
from hefesto_dualsense4unix.daemon.lifecycle import Daemon
from hefesto_dualsense4unix.daemon.sensor_hub import SensorHub
from hefesto_dualsense4unix.daemon.subsystems import coop as co
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.profiles.schema import (
    ControllerOverrides,
    MatchAny,
    Profile,
    ProfileMovimentoConfig,
)
from hefesto_dualsense4unix.testing import FakeController

P1, P2, P3, P4 = (f"aa:bb:cc:00:00:0{n}" for n in range(1, 5))
QUATRO = (P1, P2, P3, P4)
TIQUE_S = 0.016
EM_PE = (0.0, 1.0, 0.0)
PARADO = (0.0, 0.0, 0.0)


@pytest.fixture(autouse=True)
def _registro_limpo() -> Iterator[None]:
    REGISTRO.limpar()
    yield
    REGISTRO.limpar()


class _Relogio:
    def __init__(self) -> None:
        self.agora = 1000.0

    def monotonic(self) -> float:
        return self.agora

    def __getattr__(self, nome: str) -> Any:
        return getattr(time, nome)


class _NoDeMovimento:
    def __init__(self) -> None:
        self.giro = PARADO
        self.acel = EM_PE

    def start(self) -> bool:
        return True

    def stop(self) -> None:
        pass

    def snapshot(self) -> Any:
        return SimpleNamespace(x=self.giro[0], y=self.giro[1], z=self.giro[2])

    def accel_snapshot(self) -> Any:
        return SimpleNamespace(x=self.acel[0], y=self.acel[1], z=self.acel[2])

    def consume_angulo(self) -> tuple[tuple[float, float, float], float]:
        gx, gy, gz = self.giro
        return (gx * TIQUE_S, gy * TIQUE_S, gz * TIQUE_S), TIQUE_S


class _Pad:
    def __init__(self) -> None:
        self.analog: list[dict[str, int]] = []

    def forward_analog(self, **eixos: int) -> None:
        self.analog.append(eixos)

    def forward_buttons(self, pressed: frozenset[str]) -> None:
        pass

    def centro(self) -> bool:
        return all(self.analog[-1][e] == 128 for e in ("lx", "ly", "rx", "ry"))


class _Mesa:
    def __init__(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        transporte: str,
        pecas: dict[str, dict[str, Any]],
        *,
        secundarios: tuple[str, ...] = (P2, P3, P4),
        mesa: dict[str, Any] | None = None,
    ) -> None:
        self.relogio = _Relogio()
        monkeypatch.setattr(gp, "time", self.relogio)
        monkeypatch.setattr(gp, "_reconciliar_launch", lambda d: None)
        monkeypatch.setattr(gp, "_avisar_troca_de_modo", lambda d: None)
        self.transporte = transporte
        self.nos = {uniq: _NoDeMovimento() for uniq in (P1, *secundarios)}
        self.botoes: dict[str, frozenset[str]] = {u: frozenset() for u in self.nos}
        self.hub = SensorHub(
            motion_factory=lambda uniq, node: self.nos[uniq],
            touch_factory=lambda uniq, node: _NoDeMovimento(),
            gamepad_factory=lambda uniq, node: _NoDeMovimento(),
            descobrir_motion=lambda: {
                chave_de_sensor(u): Path(f"/dev/input/event-{n}")
                for n, u in enumerate(self.nos)
            },
            descobrir_touch=dict,
            descobrir_gamepad=dict,
            auto_manutencao=False,
        )
        self.hub._watch = SimpleNamespace(poll=lambda: False)
        controle = FakeController(transport=transporte)  # type: ignore[arg-type]
        controle.primary_uniq = P1  # type: ignore[attr-defined]
        self.daemon = Daemon(controller=controle)
        gerente = ProfileManager(controller=controle, store=self.daemon.store)
        servidor = IpcServer(
            controller=controle,
            store=self.daemon.store,
            profile_manager=gerente,
            socket_path=tmp_path / "mira.sock",
            daemon=self.daemon,
        )
        servidor._sensor_hub = self.hub
        self.daemon._ipc_server = servidor
        gerente.apply_movimento(
            Profile(
                name="A mesa",
                match=MatchAny(type="any"),
                movimento=ProfileMovimentoConfig(**mesa) if mesa is not None else None,
                controllers={
                    chave_de_sensor(uniq): ControllerOverrides(
                        movimento=ProfileMovimentoConfig(**campos)
                    )
                    for uniq, campos in pecas.items()
                },
            )
        )
        self.coop = co.CoopManager(self.daemon)
        self.pads = {P1: _Pad()}
        self.daemon._gamepad_device = self.pads[P1]
        for n, uniq in enumerate(secundarios, start=2):
            self.pads[uniq] = _Pad()
            self.coop._players[uniq] = co._SecondaryPlayer(
                identity=uniq,
                evdev_path=f"/dev/input/event{n}",
                reader=SimpleNamespace(
                    snapshot=lambda u=uniq: SimpleNamespace(
                        lx=128, ly=128, rx=128, ry=128, l2_raw=0, r2_raw=0,
                        buttons_pressed=self.botoes[u]),
                    grab_state="held",
                ),
                player_index=n,
                vpad=self.pads[uniq],
            )
        self.tiques(2)
        self.hub.reconciliar()

    def tiques(self, quantos: int) -> None:
        estado = ControllerState(
            battery_pct=100, l2_raw=0, r2_raw=0, connected=True,
            transport=self.transporte,  # type: ignore[arg-type]
        )
        for _ in range(quantos):
            self.relogio.agora += TIQUE_S
            gp.dispatch_gamepad(self.daemon, estado, self.botoes[P1])
            self.coop.forward_all()

    def segundos(self, quantos: float) -> None:
        self.tiques(round(quantos / TIQUE_S))

    def gira(self, uniq: str, giro: tuple[float, float, float]) -> dict[str, int]:
        self.nos[uniq].giro = giro
        self.tiques(4)
        ultimo = dict(self.pads[uniq].analog[-1])
        self.nos[uniq].giro = PARADO
        self.tiques(4)
        return ultimo


