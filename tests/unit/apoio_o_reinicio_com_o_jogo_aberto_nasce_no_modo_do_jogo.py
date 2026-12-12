from __future__ import annotations

import asyncio
import os
import time
from collections.abc import Iterator
from typing import Any

import pytest

from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.daemon import lifecycle
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems import external_mask as em
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.integrations import virtual_pad as vp
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.schema import (
    MatchAny,
    MatchCriteria,
    Profile,
    ProfileModeConfig,
)
from hefesto_dualsense4unix.testing import FakeController
from hefesto_dualsense4unix.utils import session, xdg_paths

_SALVAR_EMULACAO_REAL = session.save_gamepad_emulation
_PREFERENCIA_REAL = session.load_gamepad_preference

APPID = 9984708
JOGO = "Future Knight"
DO_USUARIO = "Desktop do Usuário"
FREESTYLE = loader.NOME_DO_PADRAO


class _Vpad:
    def __init__(self, mascara: str, identity: str | None, caminho: str | None) -> None:
        self.flavor = mascara
        self.identity = identity
        self.backend = "uhid" if vp.quer_uhid(caminho, mascara) else "uinput"
        vp._pendurar_o_caminho(self, vp.caminho_resolvido(caminho, mascara))
        self.parado = False

    def stop(self) -> None:
        self.parado = True


@pytest.fixture
def _lar(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> Iterator[list[str]]:
    for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state")):
        monkeypatch.setenv(var, str(tmp_path / sub))
    casa = xdg_paths.config_dir(ensure=True)
    if not str(casa).startswith(str(tmp_path)):
        pytest.exit(f"a régua ia ler o config_dir de verdade: {casa}", returncode=3)
    monkeypatch.setattr(session, "load_gamepad_preference", _PREFERENCIA_REAL)
    _SALVAR_EMULACAO_REAL(True, "dualsense")
    ordem: list[str] = []

    def _fabrica(flavor: Any, *, identity: Any = None, caminho: Any = None, **_kw: Any) -> _Vpad:
        ordem.append("pad")
        return _Vpad(em.mascara_efetiva(identity, flavor), identity, caminho)

    monkeypatch.setattr(vp, "make_virtual_pad", _fabrica)
    for nome, valor in {
        "_set_controller_grab": lambda d, g: None,
        "_materialize_launch_env": lambda d: None,
        "start_motion_reader": lambda d, dev: None,
        "read_primary_calibration": lambda d: None,
        "make_primary_rumble_sink": lambda d: None,
        "make_primary_replica_sinks": lambda d: {},
        "controller_allows_uhid": lambda d: True,
        "vpad_vivo": lambda dev: True,
        "_deve_promover_backend": lambda *a, **k: False,
    }.items():
        monkeypatch.setattr(gp, nome, valor)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.daemon.launch_env.materialize_launch_env", lambda daemon: None
    )
    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.steam_launch_options.steam_game_running_appid",
        lambda *a, **k: None,
    )
    sincronizar = lifecycle.Daemon._sync_game_signal

    async def _sincroniza_e_anota(self: Any) -> None:
        ordem.append("sinal")
        await sincronizar(self)

    monkeypatch.setattr(lifecycle.Daemon, "_sync_game_signal", _sincroniza_e_anota)
    yield ordem


def _o_disco(caso: str) -> str:
    loader.save_profile(Profile(
        name=FREESTYLE, match=MatchAny(),
        mode=ProfileModeConfig(kind="gamepad", caminho="dualsense"),
    ), origem="régua")
    loader.save_profile(Profile(
        name=JOGO, match=MatchCriteria(window_class=[f"steam_app_{APPID}"]), priority=80,
        mode=ProfileModeConfig(kind="gamepad", caminho="xbox"),
    ), origem="régua")
    loader.save_profile(Profile(
        name=DO_USUARIO, match=MatchCriteria(window_class=["zathura"]), priority=60,
        mode=ProfileModeConfig(kind="gamepad", caminho="dualsense"),
    ), origem="régua")
    session.save_last_profile(DO_USUARIO)
    session.save_freestyle_ligado(caso == "freestyle-ligado")
    if caso != "sem-jogo":
        appid = 999999 if caso == "jogo-sem-perfil" else APPID
        pasta = xdg_paths.launch_env_dir(ensure=True)
        (pasta / "last_run").write_text(
            f"appid={appid}\nepoch={int(time.time()) - 300}\npid={os.getpid()}\n",
            encoding="utf-8")
    return {"jogo-com-perfil": JOGO, "freestyle-ligado": FREESTYLE}.get(caso, DO_USUARIO)


def _config() -> lifecycle.DaemonConfig:
    return lifecycle.DaemonConfig(  # type: ignore[arg-type]
        poll_hz=200, ipc_enabled=False, udp_enabled=False,
        autoswitch_enabled=False, mouse_emulation_enabled=False,
        keyboard_emulation_enabled=False, ps_button_action="none",
        mic_button_toggles_system=False,
    )


async def _o_reinicio(nome: str) -> lifecycle.Daemon:
    from hefesto_dualsense4unix.profiles.manager import gerente_do_daemon

    store = StateStore()
    estado = ControllerState(
        battery_pct=80, l2_raw=0, r2_raw=0, connected=True,
        transport="usb", buttons_pressed=frozenset(),
    )
    daemon = lifecycle.Daemon(
        controller=FakeController(transport="usb", states=[estado]),
        bus=EventBus(), store=store, config=_config(),
    )
    corrida = asyncio.create_task(daemon.run())
    try:
        for _ in range(600):
            if store.active_profile == nome and store.counter("poll.tick"):
                break
            await asyncio.sleep(0.01)
        assert store.active_profile == nome, (
            f"o boot abriu em {store.active_profile!r}, e o caso pede {nome!r}")
        if not session.load_freestyle_ligado():
            jogo_na_janela = JOGO if nome == JOGO else nome
            gerente_do_daemon(daemon, store=store).activate(jogo_na_janela, origin="autoswitch")
    finally:
        daemon.stop()
        await corrida
    return daemon


