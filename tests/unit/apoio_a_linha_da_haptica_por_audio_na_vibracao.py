from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest


from hefesto_dualsense4unix.profiles import loader as loader_module
from tests.unit.apoio_cada_motor_tem_o_seu_multiplicador import (
    _Handlers,
)

UNIQ = "aa:bb:cc:00:00:01"


class _PonteQueGrava:
    def __init__(self, handlers: _Handlers) -> None:
        self.h = handlers
        self.pedidos: list[dict[str, Any]] = []

    def rumble_motores_set(self, **k: Any) -> tuple[bool, dict[str, Any]]:
        import asyncio

        self.pedidos.append(k)
        return True, asyncio.run(self.h._handle_rumble_motores_set(dict(k)))


@pytest.fixture
def perfis(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    alvo = tmp_path / "profiles"
    alvo.mkdir()

    def _dir(ensure: bool = False) -> Path:
        if ensure:
            alvo.mkdir(parents=True, exist_ok=True)
        return alvo

    monkeypatch.setattr(loader_module, "profiles_dir", _dir)
    return alvo


