from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest

from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.testing import FakeController


def _make_daemon(
    ps_button_action: str = "steam",
    ps_button_command: list[str] | None = None,
    mouse_emulation_enabled: bool = False,
) -> Daemon:
    return Daemon(
        controller=FakeController(transport="usb", states=[]),
        config=DaemonConfig(
            ps_button_action=ps_button_action,  # type: ignore[arg-type]
            ps_button_command=ps_button_command or [],
            mouse_emulation_enabled=mouse_emulation_enabled,
            ipc_enabled=False,
            udp_enabled=False,
            autoswitch_enabled=False,
        ),
    )


def _make_ipc(daemon: Daemon | None = None) -> IpcServer:
    fc = FakeController(transport="usb", states=[])
    store = StateStore()
    pm = MagicMock()
    return IpcServer(
        controller=fc,
        store=store,
        profile_manager=pm,
        daemon=daemon,
    )


def test_reload_config_none_nao_abre_steam(monkeypatch):
    from hefesto_dualsense4unix.integrations import steam_launcher as _sl

    chamadas: list[str] = []
    monkeypatch.setattr(_sl, "open_or_focus_steam", lambda **_kw: chamadas.append("steam") or True)

    daemon = _make_daemon(ps_button_action="steam")
    daemon._start_hotkey_manager()

    novo_cfg = DaemonConfig(
        ps_button_action="none",
        ipc_enabled=False,
        udp_enabled=False,
        autoswitch_enabled=False,
    )
    daemon.reload_config(novo_cfg)

    assert daemon._hotkey_manager is not None
    daemon._hotkey_manager.on_ps_solo()
    assert daemon._hotkey_manager.on_ps_solo.esperar(5.0)
    assert chamadas == [], "Steam não deve ser chamado após reload para 'none'"


def test_reload_config_steam_chama_launcher(monkeypatch):
    from hefesto_dualsense4unix.integrations import steam_launcher as _sl

    chamadas: list[str] = []
    monkeypatch.setattr(_sl, "open_or_focus_steam", lambda **_kw: chamadas.append("steam") or True)

    daemon = _make_daemon(ps_button_action="none")
    daemon._start_hotkey_manager()

    novo_cfg = DaemonConfig(
        ps_button_action="steam",
        ipc_enabled=False,
        udp_enabled=False,
        autoswitch_enabled=False,
    )
    daemon.reload_config(novo_cfg)

    daemon._hotkey_manager.on_ps_solo()
    assert daemon._hotkey_manager.on_ps_solo.esperar(5.0)
    assert chamadas == ["steam"]


def test_reload_config_recria_hotkey_manager():
    daemon = _make_daemon()
    daemon._start_hotkey_manager()
    instancia_antiga = daemon._hotkey_manager

    novo_cfg = DaemonConfig(
        ps_button_action="none",
        ipc_enabled=False,
        udp_enabled=False,
        autoswitch_enabled=False,
    )
    daemon.reload_config(novo_cfg)

    assert daemon._hotkey_manager is not instancia_antiga
    assert daemon._hotkey_manager is not None


def test_reload_config_mouse_ligado_chama_set_mouse_emulation(monkeypatch):
    daemon = _make_daemon(mouse_emulation_enabled=False)
    daemon._start_hotkey_manager()

    chamadas: list[tuple[bool, Any, Any]] = []

    def _fake_set_mouse(
        enabled: bool,
        speed: int | None = None,
        scroll_speed: int | None = None,
        **_kw: object,
    ) -> bool:
        chamadas.append((enabled, speed, scroll_speed))
        return True

    monkeypatch.setattr(daemon, "set_mouse_emulation", _fake_set_mouse)

    novo_cfg = DaemonConfig(
        mouse_emulation_enabled=True,
        mouse_speed=8,
        mouse_scroll_speed=2,
        ipc_enabled=False,
        udp_enabled=False,
        autoswitch_enabled=False,
    )
    daemon.reload_config(novo_cfg)

    assert len(chamadas) == 1
    enabled, speed, scroll_speed = chamadas[0]
    assert enabled is True
    assert speed == 8
    assert scroll_speed == 2


def test_reload_config_mouse_sem_mudanca_nao_chama_set_mouse_emulation(monkeypatch):
    daemon = _make_daemon(mouse_emulation_enabled=False)
    daemon._start_hotkey_manager()

    chamadas: list[bool] = []
    monkeypatch.setattr(
        daemon,
        "set_mouse_emulation",
        lambda enabled, **_kw: chamadas.append(enabled) or True,
    )

    novo_cfg = DaemonConfig(
        mouse_emulation_enabled=False,
        ps_button_action="none",
        ipc_enabled=False,
        udp_enabled=False,
        autoswitch_enabled=False,
    )
    daemon.reload_config(novo_cfg)

    assert chamadas == [], "set_mouse_emulation não deve ser chamado se estado não mudou"


@pytest.mark.asyncio
async def test_ipc_daemon_reload_retorna_config_atualizado():
    daemon = _make_daemon(ps_button_action="steam")
    daemon._start_hotkey_manager()

    ipc = _make_ipc(daemon=daemon)

    resultado = await ipc._handle_daemon_reload(
        {"config_overrides": {"ps_button_action": "none"}}
    )

    assert resultado["status"] == "ok"
    assert "config" in resultado
    assert resultado["config"]["ps_button_action"] == "none"
    assert daemon.config.ps_button_action == "none"


@pytest.mark.asyncio
async def test_ipc_daemon_reload_sem_overrides_preserva_config():
    daemon = _make_daemon(ps_button_action="steam")
    daemon._start_hotkey_manager()

    ipc = _make_ipc(daemon=daemon)

    resultado = await ipc._handle_daemon_reload({})

    assert resultado["status"] == "ok"
    cfg = resultado["config"]
    assert cfg["ps_button_action"] == "steam"


@pytest.mark.asyncio
async def test_ipc_daemon_reload_rejeita_campo_desconhecido():
    daemon = _make_daemon()
    daemon._start_hotkey_manager()
    ipc = _make_ipc(daemon=daemon)

    with pytest.raises(ValueError, match="campos desconhecidos"):
        await ipc._handle_daemon_reload(
            {"config_overrides": {"campo_inexistente": 42}}
        )


@pytest.mark.asyncio
async def test_ipc_daemon_reload_daemon_none_retorna_erro():
    ipc = _make_ipc(daemon=None)

    with pytest.raises(ValueError, match="daemon não disponível"):
        await ipc._handle_daemon_reload({})


@pytest.mark.asyncio
async def test_ipc_daemon_reload_config_overrides_nao_dict_rejeita():
    daemon = _make_daemon()
    daemon._start_hotkey_manager()
    ipc = _make_ipc(daemon=daemon)

    with pytest.raises(ValueError, match="deve ser objeto"):
        await ipc._handle_daemon_reload({"config_overrides": "invalido"})
