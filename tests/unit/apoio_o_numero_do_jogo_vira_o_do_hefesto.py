from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
from hefesto_dualsense4unix.daemon.subsystems import external_mask  # noqa: F401
from tests.unit.apoio_steam_no_fisico_01_o_jogo_ve_p1_a_p4 import (  # noqa: F401
    P1,
    P2,
    P3,
    P4,
    nascimentos,
)


class _Registro:
    def __init__(self) -> None:
        self.numeros = {P1: 1, P2: 2, P3: 3, P4: 4}
        self.soltas = 0

    def numero_da_lampada(self, mac: str, assign: bool = False) -> int | None:
        return self.numeros.get(mac)

    slot_for = numero_da_lampada

    def liberar_as_lampadas(self) -> bool:
        self.soltas += 1
        return True


@pytest.fixture
def registro(monkeypatch: pytest.MonkeyPatch) -> _Registro:
    reg = _Registro()

    def _trocar(ids: Any, _ext: Any, alvo: str, numero: int, **_kw: Any) -> dict[str, int]:
        assert ids is reg
        dono = next(m for m, n in reg.numeros.items() if n == numero)
        reg.numeros[dono], reg.numeros[alvo] = reg.numeros[alvo], numero
        return dict(reg.numeros)

    monkeypatch.setattr(IpcHandlersMixin, "_set_number_locked", staticmethod(_trocar))
    monkeypatch.setattr(
        "hefesto_dualsense4unix.daemon.connection.armar_gatilho_da_cor_por_evento",
        lambda _d, _e: None,
    )
    return reg


def _daemon(reg: _Registro) -> Any:
    return SimpleNamespace(
        config=SimpleNamespace(coop_enabled=True, gamepad_flavor="dualsense"),
        _gamepad_device=object(),
        controller=SimpleNamespace(
            primary_uniq=P1,
            _evdev=SimpleNamespace(_device_path="/dev/input/event20"),
        ),
        identity_registry=reg,
        external_registry=None,
        _coop_manager=None,
        display_authority="daemon",
    )


