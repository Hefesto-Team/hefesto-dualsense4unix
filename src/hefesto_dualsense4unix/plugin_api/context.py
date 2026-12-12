from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import asyncio

    from hefesto_dualsense4unix.core.controller import (
        ControllerState,
        IController,
        Side,
        TriggerEffect,
    )
    from hefesto_dualsense4unix.core.events import EventBus
    from hefesto_dualsense4unix.daemon.state_store import StateStore


class ControllerProxy:
    def __init__(self, controller: IController) -> None:
        self._ctrl = controller


    def set_led(self, color: tuple[int, int, int]) -> None:
        self._ctrl.set_led(color)

    def set_trigger(self, side: Side, effect: TriggerEffect) -> None:
        self._ctrl.set_trigger(side, effect)

    def set_rumble(self, weak: int, strong: int) -> None:
        self._ctrl.set_rumble(weak, strong)

    def set_player_leds(self, bits: tuple[bool, bool, bool, bool, bool]) -> None:
        self._ctrl.set_player_leds(bits)

    def set_mic_led(self, aceso: bool) -> None:
        self._ctrl.set_mic_led(aceso)


    @property
    def is_connected(self) -> bool:
        return self._ctrl.is_connected()

    @property
    def battery_pct(self) -> int:
        return self._ctrl.get_battery()

    @property
    def transport(self) -> str:
        return self._ctrl.get_transport()

    def transporte_de(self, uniq: str) -> str | None:
        from types import SimpleNamespace

        from hefesto_dualsense4unix.daemon.connection import (
            alvos_conectados_de,
            transportes_dos_alvos_de,
        )

        daemon: Any = SimpleNamespace(controller=self._ctrl)
        alvos = alvos_conectados_de(daemon)
        if alvos is None:
            primario = getattr(self._ctrl, "primary_uniq", None)
            return self._ctrl.get_transport() if primario and uniq == primario else None
        transportes = transportes_dos_alvos_de(daemon) or {}
        return next((transportes.get(k) for k, u in alvos.items() if u == uniq), None)


class BusProxy:
    def __init__(self, bus: EventBus) -> None:
        self._bus = bus

    def subscribe(self, topic: str) -> asyncio.Queue[Any]:
        return self._bus.subscribe(topic)


class StoreProxy:
    def __init__(self, store: StateStore) -> None:
        self._store = store

    def counter(self, key: str) -> int:
        snap = self._store.snapshot()
        return snap.counters.get(key, 0)

    def snapshot(self) -> ControllerState | None:
        return self._store.snapshot().controller


@dataclass
class PluginContext:
    controller: ControllerProxy
    bus: BusProxy
    store: StoreProxy
    log: Any


def make_plugin_context(
    plugin_name: str,
    controller: IController,
    bus: EventBus,
    store: StateStore,
) -> PluginContext:
    try:
        from hefesto_dualsense4unix.utils.logging_config import get_logger as _get_logger
        _log = _get_logger(f"plugin.{plugin_name}")
    except Exception:
        _log = logging.getLogger(f"hefesto.plugin.{plugin_name}")

    return PluginContext(
        controller=ControllerProxy(controller),
        bus=BusProxy(bus),
        store=StoreProxy(store),
        log=_log,
    )


__all__ = [
    "BusProxy",
    "ControllerProxy",
    "PluginContext",
    "StoreProxy",
    "make_plugin_context",
]
