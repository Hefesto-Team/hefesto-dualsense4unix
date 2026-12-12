from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon import launch_env as le
from hefesto_dualsense4unix.profiles.schema import MatchCriteria, Profile, ProfileModeConfig

APPID = 9931031
LENTA_S = 3.0
TETO_S = 1.0
_ROOT = Path(__file__).resolve().parents[2]
_WRAPPER = _ROOT / "assets" / "hefesto-launch.sh"
_PROBE = (
    'printf "IGNORE=%s|HIDAPI=%s|HIDRAW=%s\\n" '
    '"$SDL_GAMECONTROLLER_IGNORE_DEVICES" "$SDL_JOYSTICK_HIDAPI" "$PROTON_DISABLE_HIDRAW"'
)
_XBOX = [
    "# estado: native=False emulacao=True mascara=xbox backends=['uinput']",
    "SDL_JOYSTICK_HIDAPI=0",
    "PROTON_DISABLE_HIDRAW=0x054C/0x0CE6",
    "SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6,0x28de/0x11ff",
]


_BACKEND = {"xbox": "uinput", "dualsense": "uhid"}


class _Mesa:
    def __init__(self, store: Any = None, flavor: str = "xbox", veredito: str = "aplicado") -> None:
        self.config = SimpleNamespace(gamepad_emulation_enabled=True, gamepad_flavor=flavor)
        self._gamepad_device: SimpleNamespace | None = SimpleNamespace(
            backend=_BACKEND[flavor], flavor=flavor)
        self._coop_manager = None
        self.controller = SimpleNamespace()
        self.store = store
        self.aplicados: list[Any] = []
        self.pedidos_ao_fio: list[str] = []
        self.veredito = veredito

    def is_native_mode(self) -> bool:
        return False

    def is_paused(self) -> bool:
        return False

    def apply_profile_mode(self, mode: Any, *, profile: Any = None, origin: str = "") -> str:
        self.aplicados.append(mode)
        if self.veredito != "aplicado":
            return self.veredito
        if getattr(mode, "kind", None) == "gamepad":
            self.config.gamepad_emulation_enabled = False
            self._gamepad_device = None
            self.pedidos_ao_fio.append(mode.gamepad_flavor)
        return "aplicado"

    def o_fio_entrega(self) -> None:
        flavor = self.pedidos_ao_fio[-1]
        self.config.gamepad_flavor = flavor
        self.config.gamepad_emulation_enabled = True
        self._gamepad_device = SimpleNamespace(backend=_BACKEND[flavor], flavor=flavor)

    def apply_profile_suppression(
        self, desired: bool, *, profile: Any = None, origin: str = ""
    ) -> str:
        return "aplicado"


def _perfil(mode: ProfileModeConfig | None) -> Profile:
    return Profile(
        name="Jogo da Régua",
        match=MatchCriteria(window_class=[f"steam_app_{APPID}"]),
        priority=90,
        mode=mode,
    )


@pytest.fixture
def sem_escrevente(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(le, "_ESCREVENTE", None)
    yield
    escrevente = le._ESCREVENTE
    if escrevente is not None:
        le.desarmar_o_escrevente(escrevente)


class _Escritas:
    def __init__(self) -> None:
        self.acabadas = 0
        self.solta = threading.Event()

    def __call__(self) -> int:
        return self.acabadas

    def soltar(self) -> None:
        self.solta.set()


def _a_mesa_do_lancamento(
    env_dir: Path, monkeypatch: pytest.MonkeyPatch, perfil: Profile,
    em_disco: list[str] = _XBOX, lenta_s: float = LENTA_S,
) -> _Escritas:
    from hefesto_dualsense4unix.integrations import cura_por_estrada, uhid_gamepad
    from hefesto_dualsense4unix.profiles import manager

    env_dir.mkdir(parents=True, exist_ok=True)
    (env_dir / "default.env").write_text("\n".join(em_disco) + "\n", encoding="utf-8")
    monkeypatch.setattr(le, "launch_env_dir", lambda ensure=False: env_dir)
    monkeypatch.setattr(le, "_steam_profiles", lambda _daemon: [(APPID, perfil)])
    monkeypatch.setattr(le, "steam_input_appids", lambda path=None: set())
    monkeypatch.setattr(le, "_permite_uhid", lambda _daemon: True)
    monkeypatch.setattr(uhid_gamepad, "uhid_available", lambda: True)
    monkeypatch.setattr(le, "_receitas_dos_jogos", lambda: {})
    monkeypatch.setattr(le, "_jogos_do_comum", lambda _foto: {})
    monkeypatch.setattr(le, "_device_ks_nos_lancadores", lambda: None)
    monkeypatch.setattr(cura_por_estrada, "curar_todas_as_estradas", lambda: ())
    monkeypatch.setattr(
        manager, "gerente_do_daemon",
        lambda daemon, **kw: SimpleNamespace(activate=lambda *a, **k: None))
    original = le._a_parte_de_fora
    escritas = _Escritas()

    def lenta(foto: Any, devolver: Any) -> None:
        if lenta_s:
            escritas.solta.wait(lenta_s)
        original(foto, devolver)
        escritas.acabadas += 1

    monkeypatch.setattr(le, "_a_parte_de_fora", lenta)
    return escritas


def _marker(env_dir: Path) -> None:
    (env_dir / "last_run").write_text(
        f"appid={APPID}\nepoch={int(time.time())}\npid=1\n", encoding="utf-8")


def _runtime() -> Path:
    base = Path(tempfile.mkdtemp(prefix="r", dir=os.environ["XDG_RUNTIME_DIR"]))
    (base / "hefesto-dualsense4unix").mkdir()
    return base


def _sock(runtime: Path) -> Path:
    return runtime / "hefesto-dualsense4unix" / "hefesto-dualsense4unix.sock"


@pytest.fixture
def runtime() -> Iterator[Path]:
    base = _runtime()
    yield base
    shutil.rmtree(base, ignore_errors=True)


def _o_wrapper(
    runtime: Path, state_home: Path, tetos: dict[str, str] | None = None
) -> tuple[subprocess.CompletedProcess[str], float]:
    mudos = runtime / "game-mode-mudo"
    mudos.mkdir(exist_ok=True)
    lar = runtime / "lar"
    lar.mkdir(exist_ok=True)
    for nome in ("system76-power", "busctl", "dbus-send", "systemd-run"):
        falso = mudos / nome
        falso.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        falso.chmod(0o755)
    env = {
        "PATH": f"{mudos}:{os.environ.get('PATH', '/usr/bin:/bin')}",
        "HOME": str(lar),
        "XDG_CONFIG_HOME": str(lar / ".config"),
        "XDG_RUNTIME_DIR": str(runtime),
        "XDG_STATE_HOME": str(state_home),
        "SteamAppId": str(APPID),
        "HEFESTO_PLACA_ACORDADA": str(runtime / "sem-placa"),
        "HEFESTO_SYSFS": str(runtime / "sys-vazio"),
        **(tetos or {}),
    }
    t0 = time.monotonic()
    feito = subprocess.run(
        ["sh", str(_WRAPPER), "sh", "-c", _PROBE],
        env=env, capture_output=True, text=True, timeout=30, check=False)
    return feito, time.monotonic() - t0


def _env_dir(state_home: Path) -> Path:
    alvo = state_home / "hefesto-dualsense4unix" / "launch_env"
    alvo.mkdir(parents=True, exist_ok=True)
    return alvo


class _ServidorNoFio:
    def __init__(self, server: Any) -> None:
        self._server = server
        self._laco = asyncio.new_event_loop()
        self._fio = threading.Thread(target=self._laco.run_forever, daemon=True)
        self._fio.start()
        asyncio.run_coroutine_threadsafe(server.start(), self._laco).result(10)

    def parar(self) -> None:
        asyncio.run_coroutine_threadsafe(self._server.stop(), self._laco).result(10)
        self._laco.call_soon_threadsafe(self._laco.stop)
        self._fio.join(timeout=5)
        self._laco.close()


