"""VIBRACAO-POR-MOTOR-01 (04/09/2026) — a barra de cada motor MULTIPLICA o degrau."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
from hefesto_dualsense4unix.profiles import loader as loader_module
from tests.unit.apoio_backend_multi_controller import (
    UNIQ_1,
    UNIQ_2,
)

BRANCO = UNIQ_1
PRETO = UNIQ_2


@pytest.fixture
def perfis(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Diretório de perfis isolado — o mesmo molde do `isolated_profiles_dir`."""
    alvo = tmp_path / "profiles"
    alvo.mkdir()

    def _dir(ensure: bool = False) -> Path:
        if ensure:
            alvo.mkdir(parents=True, exist_ok=True)
        return alvo

    monkeypatch.setattr(loader_module, "profiles_dir", _dir)
    return alvo


class _Backend:
    """Backend de mentira com a API por-uniq: guarda (uniq, weak, strong)."""

    def __init__(self, uniqs: tuple[str, ...] = (BRANCO, PRETO)) -> None:
        self._uniqs = list(uniqs)
        self.rumbles: list[tuple[str | None, int, int]] = []
        self.primary_uniq: str | None = uniqs[0] if uniqs else None

    def set_rumble_for(self, uniq: str, weak: int, strong: int) -> bool:
        if uniq not in self._uniqs:
            return False
        self.rumbles.append((uniq, weak, strong))
        return True

    def set_rumble(self, weak: int, strong: int) -> None:
        self.rumbles.append((None, weak, strong))


def _daemon(
    *,
    policy: str = "balanceado",
    perfil_ativo: str | None = None,
    battery: int = 80,
    controller: Any | None = None,
) -> Any:
    """Daemon de mentira — o mesmo molde do `test_vpad_ff_passthrough._make_daemon`,"""
    estado = SimpleNamespace(battery_pct=battery)
    return SimpleNamespace(
        config=SimpleNamespace(
            rumble_active=None,
            rumble_policy=policy,
            rumble_policy_custom_mult=0.7,
        ),
        controller=controller if controller is not None else _Backend(),
        store=SimpleNamespace(
            active_profile=perfil_ativo,
            snapshot=lambda: SimpleNamespace(controller=estado),
        ),
        _last_auto_mult=0.7,
        _last_auto_change_at=0.0,
    )


class _Store:
    """`store` de mentira: só o `active_profile` e as travas manuais."""

    def __init__(self, ativo: str | None) -> None:
        self.active_profile = ativo
        self.travas: list[str] = []

    def mark_manual_trigger_active(self, categoria: str) -> None:
        self.travas.append(categoria)


class _Handlers(IpcHandlersMixin):
    """O bastante do mixin para chamar `_handle_rumble_motores_set`."""

    def __init__(self, *, ativo: str | None, primario: str | None, policy: str = "max") -> None:
        self.store = _Store(ativo)  # type: ignore[assignment]
        self.controller = SimpleNamespace(  # type: ignore[assignment]
            describe_controllers=lambda: (
                [{"connected": True, "uniq": primario}] if primario else []
            )
        )
        self.daemon = _daemon(policy=policy, perfil_ativo=ativo)  # type: ignore[assignment]
        self.daemon.store = self.store


def _grava_ipc(h: _Handlers, **params: Any) -> dict[str, Any]:
    import asyncio

    return asyncio.run(h._handle_rumble_motores_set(params))


