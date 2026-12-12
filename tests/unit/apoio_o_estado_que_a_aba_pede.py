from __future__ import annotations

from types import SimpleNamespace
from typing import Any


from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
from hefesto_dualsense4unix.daemon.lifecycle import Daemon
from hefesto_dualsense4unix.testing import FakeController


DEMANDA = frozenset({"leitura", "entradas", "hz_do_movimento", "velocidade_do_movimento",
                     "angulo_do_movimento", "aceleracao_do_movimento", "amostra_do_dsu",
                     "toque_da_peca"})

P1 = "aa:bb:cc:00:00:01"
P2 = "02:fe:00:00:00:02"


class _HubQueConta:
    def __init__(self) -> None:
        self.chamadas: list[str] = []

    def __getattr__(self, nome: str) -> Any:
        if nome.startswith("_"):
            raise AttributeError(nome)

        def perguntar(*_a: Any, **_k: Any) -> Any:
            self.chamadas.append(nome)
            return {"gyro": {"x": 0, "y": 0, "z": 0}} if nome == "leitura" else None

        return perguntar

    def demanda(self) -> list[str]:
        return [n for n in self.chamadas if n in DEMANDA]


class _Handlers(IpcHandlersMixin):
    def __init__(self, daemon: Any) -> None:
        self.daemon = daemon
        self.store = daemon.store
        self.controller = daemon.controller


def _handlers() -> tuple[_Handlers, _HubQueConta, list[str]]:
    controller = FakeController(transport="usb")
    controller.describe_controllers = lambda: [  # type: ignore[attr-defined]
        {"uniq": P1, "connected": True, "transport": "bt", "is_primary": False, "index": 0},
        {"uniq": P2, "connected": True, "transport": "usb", "is_primary": False, "index": 1},
    ]
    daemon = Daemon(controller=controller)
    outros: list[str] = []
    daemon._alto_falante_subsystem = SimpleNamespace(  # type: ignore[attr-defined]
        haptica_no_ar=lambda _u: outros.append("haptica_no_ar") or True,
        pontes_de_pe=lambda: {})
    daemon._bt_mic_subsystem = SimpleNamespace(  # type: ignore[attr-defined]
        hz_de_voz=lambda _u: outros.append("hz_de_voz") or 50.0)
    h = _Handlers(daemon)
    hub = _HubQueConta()
    h._sensor_hub = hub
    h._monitor_de_receptores = SimpleNamespace(
        publicar=lambda: outros.append("receptores") or {"usb:1:2": {}})
    return h, hub, outros


