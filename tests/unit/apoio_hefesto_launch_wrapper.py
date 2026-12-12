from __future__ import annotations

import json
import os
import socket
import threading
import time
from pathlib import Path

import pytest


_PROBE = (
    'printf "IGNORE=%s|HIDAPI=%s|HIDRAW=%s|LD=%s\\n" '
    '"$SDL_GAMECONTROLLER_IGNORE_DEVICES" "$SDL_JOYSTICK_HIDAPI" '
    '"$PROTON_DISABLE_HIDRAW" "$LD_PRELOAD"'
)


def _socket_path(runtime: Path) -> Path:
    return runtime / "hefesto-dualsense4unix" / "hefesto-dualsense4unix.sock"


_GAME_MODE_MUDO = ("system76-power", "busctl", "dbus-send")


def _path_sem_game_mode(runtime: Path) -> str:
    mudos = runtime / "game-mode-mudo"
    mudos.mkdir(exist_ok=True)
    for nome in _GAME_MODE_MUDO:
        falso = mudos / nome
        falso.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        falso.chmod(0o755)
    return f"{mudos}:{os.environ.get('PATH', '/usr/bin:/bin')}"


def _write_env_file(state_home: Path, name: str, lines: list[str]) -> None:
    target = state_home / "hefesto-dualsense4unix" / "launch_env"
    target.mkdir(parents=True, exist_ok=True)
    (target / name).write_text("\n".join(lines) + "\n", encoding="utf-8")


class _FakeDaemon:
    def __init__(self, path: Path, *, respond: bool = True) -> None:
        self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._sock.bind(str(path))
        self._sock.listen(2)
        self._respond = respond
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self) -> None:
        while not self._stop.is_set():
            try:
                self._sock.settimeout(0.2)
                conn, _ = self._sock.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            with conn:
                if not self._respond:
                    time.sleep(3.0)
                    continue
                try:
                    conn.settimeout(1.0)
                    data = conn.recv(4096)
                    if data:
                        req = json.loads(data.decode("utf-8"))
                        resp = {
                            "jsonrpc": "2.0",
                            "id": req.get("id"),
                            "result": {"connected": True},
                        }
                        conn.sendall(json.dumps(resp).encode("utf-8") + b"\n")
                except (OSError, ValueError):
                    pass

    def stop(self) -> None:
        self._stop.set()
        self._sock.close()
        self._thread.join(timeout=2)


@pytest.fixture()
def runtime(tmp_path):
    base = tmp_path / "rt"
    (base / "hefesto-dualsense4unix").mkdir(parents=True)
    return base


