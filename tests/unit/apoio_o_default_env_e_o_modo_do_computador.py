from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.daemon import launch_env as le
from hefesto_dualsense4unix.daemon import lifecycle
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.schema import (
    MatchAny,
    MatchCriteria,
    Profile,
    ProfileModeConfig,
)
from tests.unit.apoio_a_mascara_do_cartao_vale_com_o_vpad_de_pe import (  # noqa: F401
    P2,
    P3,
    PERFIL,
    _Daemon,
    _ensaio,
    _vpad_do,
)
from tests.unit.apoio_o_jogo_so_nasce_com_o_ambiente_do_proprio_arme import (
    APPID,
    _a_mesa_do_lancamento,
    _marker,
)


def _perfil(flavor: str) -> Profile:
    return Profile(
        name="Jogo da Régua",
        match=MatchCriteria(window_class=[f"steam_app_{APPID}"]),
        priority=90,
        mode=ProfileModeConfig(kind="gamepad", gamepad_flavor=flavor),
    )


def _armar(env_dir: Path, monkeypatch: pytest.MonkeyPatch, daemon: Any, flavor: str) -> None:
    _a_mesa_do_lancamento(env_dir, monkeypatch, _perfil(flavor), em_disco=[], lenta_s=0.0)
    monkeypatch.setattr(le, "_ESCREVENTE", None)
    _marker(env_dir)
    le.arm_launch_profile(daemon)


class _ComOJogo(_Daemon):
    def __init__(self) -> None:
        super().__init__("dualsense")
        self.bus = EventBus()

    def is_native_mode(self) -> bool:
        return bool(self._native_mode)

    def is_paused(self) -> bool:
        return False

    def apply_profile_mode(self, mode: Any, *, profile: Any = None, origin: str = "") -> str:
        desfecho = self.set_gamepad_emulation_desfecho(
            True, mode.gamepad_flavor, origin="gesto_de_perfil", caminho=mode.gamepad_flavor)
        return lifecycle.APLICADO if desfecho in gp.DESFECHOS_EMULACAO_ATIVA else desfecho

    def apply_profile_suppression(
        self, desired: bool, *, profile: Any = None, origin: str = ""
    ) -> str:
        return lifecycle.APLICADO


def _todos(d: Any) -> list[tuple[str, str]]:
    return [(v.flavor, v.backend) for v in (d._gamepad_device, _vpad_do(P2), _vpad_do(P3))]


def _o_jogo_em_xbox(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _ComOJogo:
    loader.save_profile(
        Profile(name=PERFIL, match=MatchAny(),
                mode=ProfileModeConfig(kind="gamepad", gamepad_flavor="dualsense")),
        origem="teste",
    )
    d = _ComOJogo()
    d.store = SimpleNamespace(active_profile=PERFIL)
    assert gp.start_gamepad_emulation_desfecho(
        d, None, origin="manual", caminho="dualsense") == gp.EMU_APLICADO
    d._coop_manager = CoopManager(d)  # type: ignore[arg-type]
    d._coop_manager.sync(force=True)
    computador = _todos(d)
    assert [m for m, _ in computador] == ["dualsense"] * 3, "premissa"
    _armar(tmp_path, monkeypatch, d, "xbox")
    d.display_authority = "game"
    assert [m for m, _ in _todos(d)] == ["xbox"] * 3, "premissa: o arme vestiu o Xbox nos três"
    return d


class _Mouse:
    def __init__(self) -> None:
        self.parado = False

    def stop(self) -> None:
        self.parado = True


class _NaNavegacao(_ComOJogo):
    def __init__(self) -> None:
        super().__init__()
        self.config.mouse_emulation_enabled = True
        self._mouse_device: Any = _Mouse()
        self.arranjos: list[str] = []

    def aplicar_o_arranjo_do_desktop(self, *, origin: str = "manual", **_kw: Any) -> dict[str, str]:
        assert self._gamepad_device is None, "a Navegação entrou com o pad do jogo de pé"
        self.arranjos.append(origin)
        self.config.mouse_emulation_enabled = True
        self._mouse_device = _Mouse()
        return {"mouse": lifecycle.APLICADO}


