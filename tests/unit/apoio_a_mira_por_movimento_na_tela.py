from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.core.virtual_motion import REGISTRO
from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
from hefesto_dualsense4unix.daemon.lifecycle import Daemon
from hefesto_dualsense4unix.daemon.sensor_hub import SensorHub
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.profiles.schema import (
    MatchAny,
    Profile,
    ProfileMovimentoConfig,
)
from hefesto_dualsense4unix.testing import FakeController

_P1, _P2, _P3, _P4 = (
    "aa:bb:cc:00:00:01",
    "aa:bb:cc:00:00:02",
    "aa:bb:cc:00:00:03",
    "aa:bb:cc:00:00:04",
)


@pytest.fixture(autouse=True)
def _registro_limpo() -> Iterator[None]:
    REGISTRO.limpar()
    yield
    REGISTRO.limpar()


class _LeitorDoNo:
    def __init__(self, giro: tuple[float, float, float]) -> None:
        self._giro = giro

    def start(self) -> bool:
        return True

    def stop(self) -> None:
        pass

    def snapshot(self) -> Any:
        return SimpleNamespace(x=self._giro[0], y=self._giro[1], z=self._giro[2])

    def accel_snapshot(self) -> Any:
        return SimpleNamespace(x=0.0, y=1.0, z=0.0)

    def consume_angulo(self) -> tuple[tuple[float, float, float], float]:
        return (self._giro[0] * 0.01, self._giro[1] * 0.01, self._giro[2] * 0.01), 0.01


def _hub(giro_por_uniq: dict[str, tuple[float, float, float]]) -> SensorHub:
    hub = SensorHub(
        motion_factory=lambda uniq, node: _LeitorDoNo(giro_por_uniq[uniq]),
        touch_factory=lambda uniq, node: _LeitorDoNo((0.0, 0.0, 0.0)),
        gamepad_factory=lambda uniq, node: _LeitorDoNo((0.0, 0.0, 0.0)),
        descobrir_motion=lambda: {u: Path(f"/dev/input/event-{u}") for u in giro_por_uniq},
        descobrir_touch=dict,
        descobrir_gamepad=dict,
        auto_manutencao=False,
    )
    hub._watch = SimpleNamespace(poll=lambda: False)
    return hub


def _mesa_de_verdade(
    tmp_path: Path, transporte: str, hub: SensorHub
) -> tuple[Daemon, IpcServer]:
    controle = FakeController(transport=transporte)  # type: ignore[arg-type]
    controle.primary_uniq = _P1  # type: ignore[attr-defined]
    daemon = Daemon(controller=controle)
    gerente = ProfileManager(controller=controle, store=daemon.store)
    servidor = IpcServer(
        controller=controle,
        store=daemon.store,
        profile_manager=gerente,
        socket_path=tmp_path / "mira.sock",
        daemon=daemon,
    )
    servidor._sensor_hub = hub
    daemon._ipc_server = servidor
    gerente.apply_movimento(
        Profile(
            name="Com mira",
            match=MatchAny(type="any"),
            movimento=ProfileMovimentoConfig(destino="analogico_direito"),
        )
    )
    return daemon, servidor


def _estado(transporte: str) -> ControllerState:
    return ControllerState(
        battery_pct=100, l2_raw=0, r2_raw=0, connected=True, transport=transporte  # type: ignore[arg-type]
    )


@pytest.fixture
def perfis(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from hefesto_dualsense4unix.profiles import loader as loader_module

    alvo = tmp_path / "profiles"
    alvo.mkdir()

    def _dir(ensure: bool = False) -> Path:
        if ensure:
            alvo.mkdir(parents=True, exist_ok=True)
        return alvo

    monkeypatch.setattr(loader_module, "profiles_dir", _dir)
    return alvo


def _servidor_com_perfil(tmp_path: Path, perfil: Profile | None = None) -> IpcServer:
    from hefesto_dualsense4unix.profiles.loader import save_profile

    perfil = perfil or Profile(name="Ensaio", match=MatchAny(type="any"))
    save_profile(perfil)
    _daemon, servidor = _mesa_de_verdade(tmp_path, "usb", _hub({}))
    servidor.profile_manager.apply_movimento(perfil)
    servidor.store.set_active_profile(perfil.name)
    return servidor


def _mira_set(servidor: IpcServer, **params: Any) -> dict[str, Any]:
    import asyncio

    return asyncio.run(servidor._handlers["mira.set"](params))


_RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_RAIZ / "src" / "hefesto_dualsense4unix" / "interface"))


