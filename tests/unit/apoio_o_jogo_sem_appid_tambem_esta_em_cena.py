from __future__ import annotations

from types import SimpleNamespace
from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
from hefesto_dualsense4unix.testing.fake_controller import FakeController


MACS = ("aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02", "aa:bb:cc:00:00:03", "aa:bb:cc:00:00:04")


MESAS = {
    "4 cabos": ("usb", "usb", "usb", "usb"),
    "3 cabos e 1 rádio": ("usb", "usb", "usb", "bt"),
    "2 e 2": ("bt", "usb", "bt", "usb"),
    "1 cabo e 3 rádios": ("bt", "bt", "usb", "bt"),
    "4 rádios": ("bt", "bt", "bt", "bt"),
}


def _servico(transportes: tuple[str, ...], autoridade: str, appid: int | None) -> Daemon:
    d = Daemon(controller=FakeController(transport=transportes[0]),  # type: ignore[arg-type]
               config=DaemonConfig())
    d.controller.primary_uniq = MACS[0]  # type: ignore[attr-defined]
    d._game_signal = SimpleNamespace(authority=autoridade)
    d._appid_da_evidencia = appid
    d._coop_manager = SimpleNamespace(_players={
        mac: SimpleNamespace(reader=None, vpad=None, motion_reader=None, transport=via)
        for mac, via in zip(MACS[1:], transportes[1:], strict=True)})
    numeros = {mac: n for n, mac in enumerate(MACS, start=1)}
    d.identity_registry = SimpleNamespace(
        numero_da_lampada=lambda uniq, assign=True: numeros[uniq])
    return d
