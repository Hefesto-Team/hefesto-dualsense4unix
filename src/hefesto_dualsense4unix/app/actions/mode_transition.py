from __future__ import annotations

from typing import Any

from hefesto_dualsense4unix.integrations.uinput_gamepad import DEFAULT_FLAVOR

MODE_DESKTOP = "desktop"
MODE_GAMEPAD = "gamepad"
MODE_NATIVE = "native"


def plan_mode_transition(
    mode_id: str, flavor: str | None = None, caminho: str | None = None,
    arranjo: str | None = None,
) -> list[tuple[str, dict[str, Any]]]:
    if mode_id == MODE_NATIVE:
        return [("native.mode.set", {"enabled": True, "origin": "manual"})]
    if mode_id == MODE_GAMEPAD:
        ligar: dict[str, Any] = {"enabled": True, "origin": "manual"}
        if flavor:
            ligar["flavor"] = flavor
        if caminho:
            ligar["caminho"] = caminho
        return [
            ("native.mode.set", {"enabled": False, "origin": "manual"}),
            ("gamepad.emulation.set", ligar),
        ]
    if mode_id == MODE_DESKTOP:
        return [
            ("native.mode.set", {"enabled": False, "origin": "manual"}),
            ("gamepad.emulation.set", {"enabled": False, "origin": "manual"}),
            ("desktop.arranjo.apply", {"origin": "manual", **_o_arranjo(arranjo)}),
        ]
    raise ValueError(f"modo desconhecido: {mode_id!r}")


def _o_arranjo(arranjo: str | None) -> dict[str, str]:
    if arranjo is None:
        return {}
    from hefesto_dualsense4unix.utils.session import ARRANJOS_DO_DESKTOP

    if arranjo not in ARRANJOS_DO_DESKTOP:
        raise ValueError(f"arranjo do desktop desconhecido: {arranjo!r}")
    return {"arranjo": arranjo}


def mode_of_state(state: dict[str, Any] | None) -> str | None:
    if not isinstance(state, dict):
        return None
    if state.get("native_mode"):
        return MODE_NATIVE
    gamepad = state.get("gamepad_emulation") or {}
    if isinstance(gamepad, dict) and gamepad.get("enabled"):
        return MODE_GAMEPAD
    return MODE_DESKTOP


__all__ = [
    "DEFAULT_FLAVOR",
    "MODE_DESKTOP",
    "MODE_GAMEPAD",
    "MODE_NATIVE",
    "mode_of_state",
    "plan_mode_transition",
]
