"""Testes da matriz de estados do daemon (BUG-DAEMON-STATUS-MISMATCH-01)."""
from __future__ import annotations

import pytest

import hefesto_dualsense4unix.utils.single_instance as si_mod
from hefesto_dualsense4unix.app.actions import daemon_actions


@pytest.mark.parametrize(
    "systemd_active, process_alive, expected_status",
    [
        (True, True, "online_systemd"),
        (False, True, "online_avulso"),
        (True, False, "iniciando"),
        (False, False, "offline"),
    ],
)
def test_daemon_status_matriz(
    monkeypatch: pytest.MonkeyPatch,
    systemd_active: bool,
    process_alive: bool,
    expected_status: str,
) -> None:
    """daemon_status() retorna o estado correto para cada combinacao da matriz."""

    def _fake_oneline(args: list[str]) -> str:
        if "is-active" in args:
            return "active" if systemd_active else "inactive"
        if "is-enabled" in args:
            return "enabled"
        return ""

    monkeypatch.setattr(daemon_actions, "systemctl_oneline", _fake_oneline)

    pid_val: int | None = 12345 if process_alive else None
    monkeypatch.setattr(daemon_actions, "read_daemon_pid", lambda: pid_val)
    monkeypatch.setattr(si_mod, "is_alive", lambda pid: process_alive)

    assert daemon_actions.daemon_status() == expected_status


@pytest.mark.parametrize(
    ("estado_da_unit", "esperado"),
    [("activating", "iniciando"), ("deactivating", "mudando"), ("reloading", "mudando")],
)
def test_os_estados_de_transicao_da_unit_valem_sem_olhar_o_processo(
    monkeypatch: pytest.MonkeyPatch, estado_da_unit: str, esperado: str
) -> None:
    monkeypatch.setattr(daemon_actions, "systemctl_oneline", lambda _args: estado_da_unit)
    monkeypatch.setattr(daemon_actions, "read_daemon_pid", lambda: 12345)
    assert daemon_actions.daemon_status() == esperado
