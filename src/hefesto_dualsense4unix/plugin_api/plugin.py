from __future__ import annotations

from abc import ABC
from typing import TYPE_CHECKING, ClassVar

if TYPE_CHECKING:
    from hefesto_dualsense4unix.core.controller import ControllerState
    from hefesto_dualsense4unix.plugin_api.context import PluginContext


class Plugin(ABC):
    name: str
    profile_match: ClassVar[list[str]] = []


    def on_load(self, ctx: PluginContext) -> None:  # noqa: B027
        ...

    def on_unload(self) -> None:  # noqa: B027
        ...


    def on_tick(self, state: ControllerState) -> None:  # noqa: B027
        ...

    def on_button_down(self, name: str) -> None:  # noqa: B027
        ...

    def on_battery_change(self, pct: int) -> None:  # noqa: B027
        ...

    def on_profile_change(self, from_name: str | None, to_name: str) -> None:  # noqa: B027
        ...


__all__ = ["Plugin"]
