from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any


from hefesto_dualsense4unix.core import backend_pydualsense as bp
from hefesto_dualsense4unix.core.controller import ControllerState, OutputSpec
from hefesto_dualsense4unix.core.led_control import (
    player_slot_color,
)
from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.profiles.manager import ProfileManager

RAIZ = Path(__file__).resolve().parents[2]

MACS = [f"AA:BB:CC:00:00:0{n}" for n in (1, 2, 3, 4)]
UNIQS = [f"aabbcc00000{n}" for n in (1, 2, 3, 4)]
RANK_DO_USUARIO = {u: n for n, u in enumerate(UNIQS, start=1)}
OVERRIDE_DO_USUARIO = {
    UNIQS[1]: player_slot_color(1),
    UNIQS[3]: player_slot_color(2),
}
GLOBAL_DO_USUARIO = (40, 80, 180)
VERDE = (0, 255, 0)


class _NoDeLed:
    def __init__(self) -> None:
        self.rgb: list[tuple[int, int, int]] = []

    def set_rgb(self, r: int, g: int, b: int, *, verify: bool = False) -> bool:
        self.rgb.append((r, g, b))
        return True

    def set_players(self, bits: Any) -> bool:
        return True

    def set_players_verified(self, bits: Any) -> bool:
        return True

    def invalidate_cache(self) -> None:
        return None


def _handle_falso() -> Any:
    from pydualsense.pydualsense import DSAudio, DSLight, DSTrigger

    return SimpleNamespace(
        connected=True, triggerL=DSTrigger(), triggerR=DSTrigger(),
        light=DSLight(), audio=DSAudio(),
        _raw_trigger_left=None, _raw_trigger_right=None,
    )


def _provider_da_identidade(ranks: dict[str, int], *, auto: bool = True) -> Any:
    def provider(uniq: str) -> Any:
        slot = ranks.get(uniq)
        if slot is None or not auto:
            return None
        return bp._DesiredOutput(led=player_slot_color(slot))

    provider.numero_do_slot = ranks.get  # type: ignore[attr-defined]
    provider.uniqs_da_mesa = lambda: list(ranks)  # type: ignore[attr-defined]
    return provider


def _mesa_de_quatro(
    tmp_path: Path,
    *,
    overrides: dict[str, tuple[int, int, int]] | None = None,
    procedencias: dict[str, object] | None = None,
    auto: bool = True,
) -> tuple[IpcServer, bp.PyDualSenseController, dict[str, _NoDeLed]]:
    ctl = bp.PyDualSenseController()
    ctl._handles = {m: _handle_falso() for m in MACS}
    nos = {m: _NoDeLed() for m in MACS}
    ctl._sysfs = dict(nos)
    ctl.set_auto_output_provider(_provider_da_identidade(RANK_DO_USUARIO, auto=auto))
    ctl.set_game_authority_provider(lambda: "daemon")
    ctl.apply_output_defaults(OutputSpec(led=GLOBAL_DO_USUARIO))
    if overrides is None:
        overrides = OVERRIDE_DO_USUARIO
    if overrides:
        ctl.reset_profile_overrides(
            {u: OutputSpec(led=c) for u, c in overrides.items()},
            procedencias=procedencias,
        )
    store = StateStore()
    store.update_controller_state(ControllerState(
        battery_pct=100, l2_raw=0, r2_raw=0, connected=True, transport="usb"))
    server = IpcServer(
        controller=ctl, store=store,
        profile_manager=ProfileManager(controller=ctl, store=store),
        socket_path=tmp_path / "cor-unica.sock")
    return server, ctl, nos


