from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import cura_por_estrada as cpe

_PONTE = {
    "SDL_GAMECONTROLLER_IGNORE_DEVICES": "0x054c/0x0ce6",
    "SDL_JOYSTICK_HIDAPI": "0",
    "SDL_GAMECONTROLLER_USE_BUTTON_LABELS": "0",
    "PROTON_DISABLE_HIDRAW": "0x054C/0x0CE6",
    "__GL_SHADER_DISK_CACHE": "1",
    "__GL_SHADER_DISK_CACHE_SKIP_CLEANUP": "1",
    "SDL_ACCELEROMETER_AS_JOYSTICK": "0",
    "PROTON_KEEP_SONY_AUDIO_ENDPOINT_VISIBLE": "1",
    "PROTON_ENABLE_MHWILDS_USB_AUDIO": "1",
}


@pytest.fixture(autouse=True)
def _as_extensoes_de_caixa_ligadas(monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.unit.as_caixas_das_extensoes import ligar

    ligar(monkeypatch)

SRC = Path(cpe.__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def _lar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    lar = tmp_path / "lar"
    lar.mkdir()
    monkeypatch.setenv("HOME", str(lar))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(lar / ".config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(lar / ".local" / "state"))
    monkeypatch.setenv("XDG_DATA_HOME", str(lar / ".local" / "share"))
    from hefesto_dualsense4unix.utils.xdg_paths import launch_env_dir

    amb = launch_env_dir(ensure=True)
    (amb / "default.env").write_text("".join(f"{k}={v}\n" for k, v in _PONTE.items()))
    return lar


def _ambiente(lar: Path) -> dict[str, str]:
    return {**os.environ, "HOME": str(lar), "XDG_CONFIG_HOME": str(lar / ".config"),
            "XDG_STATE_HOME": str(lar / ".local/state"),
            "XDG_DATA_HOME": str(lar / ".local/share"), "PYTHONPATH": str(SRC),
            "PYTHONDONTWRITEBYTECODE": "1"}


def _esperar_o_arquivo(alvo: Path, processo: subprocess.Popen[str], teto: float = 20.0) -> None:
    prazo = time.monotonic() + teto
    while not alvo.exists():
        assert processo.poll() is None, processo.communicate()
        assert time.monotonic() < prazo, f"o outro processo não chegou a {alvo.name}"
        time.sleep(0.01)


_SEGURA_A_TRAVA = """
import fcntl, os, sys, time
from pathlib import Path
trava, pronto, fim = (Path(x) for x in sys.argv[1:4])
trava.parent.mkdir(parents=True, exist_ok=True)
fd = os.open(trava, os.O_RDWR | os.O_CREAT, 0o600)
fcntl.flock(fd, fcntl.LOCK_EX)
pronto.touch()
prazo = time.monotonic() + 30
while not fim.exists() and time.monotonic() < prazo:
    time.sleep(0.01)
"""


