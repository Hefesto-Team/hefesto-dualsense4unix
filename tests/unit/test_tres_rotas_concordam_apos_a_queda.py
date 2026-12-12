from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.profiles import loader as loader_module
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.testing import FakeController


def _mk_states(n: int, transport: str = "bt") -> list[ControllerState]:
    return [
        ControllerState(
            battery_pct=80, l2_raw=0, r2_raw=0, connected=True,
            transport=transport,  # type: ignore[arg-type]
        )
        for _ in range(n)
    ]


PRAZO_S = 5.0


async def _esperar(condicao: Callable[[], bool], o_que: str, prazo_s: float = PRAZO_S) -> None:
    limite = time.monotonic() + prazo_s
    while not condicao():
        if time.monotonic() >= limite:
            pytest.fail(f"em {prazo_s:.0f} s não aconteceu: {o_que}")
        await asyncio.sleep(0.01)


@pytest.mark.asyncio
async def test_as_tres_rotas_concordam_depois_da_queda_real(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "perfis"

    def fake_profiles_dir(ensure: bool = False) -> Path:
        if ensure:
            target.mkdir(parents=True, exist_ok=True)
        return target

    monkeypatch.setattr(loader_module, "profiles_dir", fake_profiles_dir)

    fc = FakeController(transport="bt", states=_mk_states(60, "bt"))
    bus = EventBus()
    store = StateStore()
    daemon = Daemon(
        controller=fc, bus=bus, store=store,
        config=DaemonConfig(
            poll_hz=200,
            ipc_enabled=False, udp_enabled=False, autoswitch_enabled=False,
        ),
    )

    run_task = asyncio.create_task(daemon.run())
    try:
        await _esperar(
            lambda: store.snapshot().controller is not None,
            "o laço de poll publicar um tique com o controle conectado (store.controller)",
        )
        fc.desplugar()
        await _esperar(
            lambda: store.snapshot().controller is None and daemon._last_state is None,
            "o laço de poll publicar a queda (store.controller e _last_state vazios)",
        )
    except BaseException:
        daemon.stop()
        await run_task
        raise

    server = IpcServer(
        controller=fc,
        store=store,
        profile_manager=ProfileManager(controller=fc, store=store),
        socket_path=tmp_path / "hefesto-dualsense4unix.sock",
        daemon=daemon,
    )

    status = await server._handle_daemon_status({})
    state_full = await server._handle_daemon_state_full({})
    controller_list = await server._handle_controller_list({})

    daemon.stop()
    await run_task

    assert status["connected"] is False, "daemon.status"
    assert status["transport"] is None, "daemon.status"
    assert status["battery_pct"] is None, "daemon.status"

    assert state_full["connected"] is False, "daemon.state_full (topo)"
    assert state_full["transport"] is None, "daemon.state_full (topo)"
    assert state_full["battery_pct"] is None, "daemon.state_full (topo)"

    primeira = controller_list["controllers"][0]
    assert primeira["connected"] is False, "controller.list"
    assert primeira["transport"] is None, "controller.list"
