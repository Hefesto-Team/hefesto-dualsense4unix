"""DEDUP-04: o wrapper `hefesto-launch` de verdade, contra sockets de verdade."""
from __future__ import annotations

import json
import os
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
_WRAPPER = _ROOT / "assets" / "hefesto-launch.sh"

_PROBE = (
    'printf "IGNORE=%s|HIDAPI=%s|HIDRAW=%s|LD=%s\\n" '
    '"$SDL_GAMECONTROLLER_IGNORE_DEVICES" "$SDL_JOYSTICK_HIDAPI" '
    '"$PROTON_DISABLE_HIDRAW" "$LD_PRELOAD"'
)


def _runtime_dir() -> Path:
    """Diretório de runtime CURTO (limite de ~108 bytes do AF_UNIX) e isolado.

    Em `/tmp`, e não no `TMPDIR`: o `TMPDIR` de quem roda pode ser longo (o do harness
    é), e o caminho do socket estoura o AF_UNIX antes do primeiro teste.
    """
    base = Path(tempfile.mkdtemp(prefix="hefl-", dir="/tmp"))
    (base / "hefesto-dualsense4unix").mkdir()
    return base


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


def _run_wrapper(
    *,
    runtime: Path,
    state_home: Path,
    appid: str | None = "9931993",
    args: list[str] | None = None,
    timeout: float = 15.0,
) -> subprocess.CompletedProcess[str]:
    env = {
        "PATH": _path_sem_game_mode(runtime),
        "HOME": os.environ.get("HOME", "/tmp"),
        "XDG_RUNTIME_DIR": str(runtime),
        "XDG_STATE_HOME": str(state_home),
    }
    if appid is not None:
        env["SteamAppId"] = appid
    cmd = ["sh", str(_WRAPPER), *(args if args is not None else ["sh", "-c", _PROBE])]
    return subprocess.run(
        cmd, env=env, capture_output=True, text=True, timeout=timeout, check=False
    )


def _write_env_file(state_home: Path, name: str, lines: list[str]) -> None:
    target = state_home / "hefesto-dualsense4unix" / "launch_env"
    target.mkdir(parents=True, exist_ok=True)
    (target / name).write_text("\n".join(lines) + "\n", encoding="utf-8")


class _FakeDaemon:
    """Servidor IPC mínimo: responde 1 linha JSON-RPC com result (ping OK)."""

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
def runtime():
    """Runtime dir curto (AF_UNIX limita o path do socket a ~108 bytes — o"""
    import shutil

    base = _runtime_dir()
    yield base
    shutil.rmtree(base, ignore_errors=True)


def test_o_wrapper_testado_nao_alcanca_o_game_mode_da_maquina(runtime, tmp_path):
    """Os três transportes do Game Mode resolvem para os dublês mudos, não os da máquina."""
    result = _run_wrapper(
        runtime=runtime,
        state_home=tmp_path,
        appid=None,
        args=["sh", "-c", 'for n in system76-power busctl dbus-send; do command -v "$n"; done'],
    )
    achados = result.stdout.split()
    mudos = f"{runtime / 'game-mode-mudo'}/"
    assert len(achados) == len(_GAME_MODE_MUDO), result.stdout
    assert all(a.startswith(mudos) for a in achados), achados


def test_daemon_vivo_exporta_as_envs_materializadas(runtime, tmp_path):
    """Critério (a): gate de vida passa => as envs do arquivo chegam ao jogo."""
    _write_env_file(
        tmp_path, "default.env",
        [
            "# materializado em teste",
            "SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6",
            "PROTON_DISABLE_HIDRAW=0x054C/0x0CE6",
        ],
    )
    daemon = _FakeDaemon(_socket_path(runtime))
    try:
        result = _run_wrapper(runtime=runtime, state_home=tmp_path)
    finally:
        daemon.stop()
    assert result.returncode == 0
    assert (
        result.stdout.strip()
        == "IGNORE=0x054c/0x0ce6|HIDAPI=|HIDRAW=0x054C/0x0CE6|LD="
    )


def test_na_caixa_so_a_porta_da_caixa_esta_a_vista_e_o_ambiente_chega(runtime, tmp_path):
    """MORDIDA: tire do wrapper a queda para ``caixa/hefesto-dualsense4unix.sock``."""
    _write_env_file(tmp_path, "default.env", ["SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6"])
    porta = runtime / "hefesto-dualsense4unix" / "caixa" / "hefesto-dualsense4unix.sock"
    porta.parent.mkdir()
    daemon = _FakeDaemon(porta)
    try:
        result = _run_wrapper(runtime=runtime, state_home=tmp_path)
    finally:
        daemon.stop()
    assert result.returncode == 0
    assert result.stdout.strip() == "IGNORE=0x054c/0x0ce6|HIDAPI=|HIDRAW=|LD="


def test_arquivo_por_appid_vence_o_default(runtime, tmp_path):
    _write_env_file(
        tmp_path, "default.env",
        ["SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6"],
    )
    _write_env_file(tmp_path, "steam_app_42.env", ["SDL_JOYSTICK_HIDAPI=0"])
    daemon = _FakeDaemon(_socket_path(runtime))
    try:
        result = _run_wrapper(runtime=runtime, state_home=tmp_path, appid="42")
    finally:
        daemon.stop()
    assert result.stdout.strip() == "IGNORE=|HIDAPI=0|HIDRAW=|LD="


def test_socket_orfao_stale_nao_exporta_nada(runtime, tmp_path):
    """Critério (d): arquivo de socket SEM listener (sobrevive a crash) —"""
    _write_env_file(
        tmp_path, "default.env",
        ["SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6"],
    )
    sock_path = _socket_path(runtime)
    stale = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    stale.bind(str(sock_path))
    stale.close()
    assert sock_path.exists()
    result = _run_wrapper(runtime=runtime, state_home=tmp_path)
    assert result.returncode == 0
    assert result.stdout.strip() == "IGNORE=|HIDAPI=|HIDRAW=|LD="


def test_daemon_morto_sem_socket_nao_exporta_nada(runtime, tmp_path):
    _write_env_file(
        tmp_path, "default.env",
        ["SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6"],
    )
    result = _run_wrapper(runtime=runtime, state_home=tmp_path)
    assert result.returncode == 0
    assert result.stdout.strip() == "IGNORE=|HIDAPI=|HIDRAW=|LD="


def test_ipc_pendurado_da_timeout_curto_e_nao_atrasa_o_launch(runtime, tmp_path):
    """Listener que aceita e nunca responde: o wrapper desiste em ~1 s"""
    _write_env_file(
        tmp_path, "default.env",
        ["SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6"],
    )
    daemon = _FakeDaemon(_socket_path(runtime), respond=False)
    inicio = time.monotonic()
    try:
        result = _run_wrapper(runtime=runtime, state_home=tmp_path)
    finally:
        daemon.stop()
    duracao = time.monotonic() - inicio
    assert result.returncode == 0
    assert result.stdout.strip() == "IGNORE=|HIDAPI=|HIDRAW=|LD="
    assert duracao < 5.0, f"launch atrasou {duracao:.1f}s — timeout não é curto"


def test_sem_steamappid_nao_exporta_nada_mesmo_com_daemon_vivo(runtime, tmp_path):
    """Atalho não-Steam (SteamAppId ausente) => fail-safe: nenhuma env."""
    _write_env_file(
        tmp_path, "default.env",
        ["SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6"],
    )
    daemon = _FakeDaemon(_socket_path(runtime))
    try:
        result = _run_wrapper(runtime=runtime, state_home=tmp_path, appid=None)
    finally:
        daemon.stop()
    assert result.stdout.strip() == "IGNORE=|HIDAPI=|HIDRAW=|LD="


def test_allowlist_barra_env_fora_da_lista(runtime, tmp_path):
    """Arquivo adulterado com LD_PRELOAD não passa do wrapper (allowlist) — e"""
    _write_env_file(
        tmp_path, "default.env",
        [
            "LD_PRELOAD=/tmp/evil.so",
            "PROTON_ENABLE_HIDRAW=1",
            "PROTON_DISABLE_HIDRAW=0x054C/0x0CE6",
        ],
    )
    daemon = _FakeDaemon(_socket_path(runtime))
    try:
        result = _run_wrapper(runtime=runtime, state_home=tmp_path)
        check = _run_wrapper(
            runtime=runtime,
            state_home=tmp_path,
            args=["sh", "-c", 'printf "ENABLE=%s\\n" "${PROTON_ENABLE_HIDRAW:-}"'],
        )
    finally:
        daemon.stop()
    assert result.stdout.strip() == "IGNORE=|HIDAPI=|HIDRAW=0x054C/0x0CE6|LD="
    assert check.stdout.strip() == "ENABLE="


def test_launch_options_do_usuario_sobrevivem_ao_wrapper(runtime, tmp_path):
    """Critério (f): `VAR=VAL %command%` pré-existente vira argumento do"""
    result = _run_wrapper(
        runtime=runtime,
        state_home=tmp_path,
        args=["VAR_DA_USUARIA=oi", "sh", "-c", 'printf "%s\\n" "$VAR_DA_USUARIA"'],
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "oi"


def _last_run(state_home: Path) -> dict[str, str]:
    marker = state_home / "hefesto-dualsense4unix" / "launch_env" / "last_run"
    out: dict[str, str] = {}
    for linha in marker.read_text(encoding="utf-8").splitlines():
        chave, _, valor = linha.partition("=")
        out[chave] = valor
    return out


def test_marker_last_run_gravado_com_appid_e_epoch(runtime, tmp_path):
    """O wrapper grava appid + epoch em chave=valor — é o que o daemon compara"""
    antes = int(time.time())
    result = _run_wrapper(runtime=runtime, state_home=tmp_path, appid="9931993")
    assert result.returncode == 0
    marker = _last_run(tmp_path)
    assert marker["appid"] == "9931993"
    assert antes <= int(marker["epoch"]) <= int(time.time()) + 1


def test_marker_last_run_independe_do_daemon_vivo(runtime, tmp_path):
    """Best-effort de propósito: o marker atesta que o jogo passou pelo"""
    assert not _socket_path(runtime).exists()
    result = _run_wrapper(runtime=runtime, state_home=tmp_path, appid="42")
    assert result.returncode == 0
    assert _last_run(tmp_path)["appid"] == "42"


def test_marker_last_run_sem_appid_nao_grava(runtime, tmp_path):
    """Atalho não-Steam (SteamAppId ausente/0) => sem marker (nada a casar"""
    for appid in (None, "0", "abc"):
        result = _run_wrapper(runtime=runtime, state_home=tmp_path, appid=appid)
        assert result.returncode == 0
    marker = tmp_path / "hefesto-dualsense4unix" / "launch_env" / "last_run"
    assert not marker.exists()


def test_marker_last_run_regravado_a_cada_launch(runtime, tmp_path):
    """Dois launches => o marker reflete o ÚLTIMO (mv atômico, nunca metade)."""
    _run_wrapper(runtime=runtime, state_home=tmp_path, appid="9900010")
    _run_wrapper(runtime=runtime, state_home=tmp_path, appid="9900020")
    marker = _last_run(tmp_path)
    assert marker["appid"] == "9900020"
    tmp_sobra = tmp_path / "hefesto-dualsense4unix" / "launch_env" / "last_run.tmp"
    assert not tmp_sobra.exists()


def _last_exit(state_home: Path) -> dict[str, str]:
    marker = state_home / "hefesto-dualsense4unix" / "launch_env" / "last_exit"
    out: dict[str, str] = {}
    for linha in marker.read_text(encoding="utf-8").splitlines():
        chave, _, valor = linha.partition("=")
        out[chave] = valor
    return out


def test_marker_last_run_grava_pid(runtime, tmp_path):
    """NUMA-01: `pid=$$` no `last_run` — o `exec env` final preserva o PID"""
    result = _run_wrapper(runtime=runtime, state_home=tmp_path, appid="9931993")
    assert result.returncode == 0
    marker = _last_run(tmp_path)
    assert marker["pid"].isdigit()
    assert int(marker["pid"]) > 0


def test_launch_normal_nao_grava_last_exit(runtime, tmp_path):
    """Caminho feliz (o `exec` no fim do wrapper SUCEDE): o handler de EXIT"""
    daemon = _FakeDaemon(_socket_path(runtime))
    try:
        result = _run_wrapper(runtime=runtime, state_home=tmp_path)
    finally:
        daemon.stop()
    assert result.returncode == 0
    marker = tmp_path / "hefesto-dualsense4unix" / "launch_env" / "last_exit"
    assert not marker.exists()


def test_exec_falhando_grava_last_exit_e_o_launch_nao_trava(runtime, tmp_path):
    """NUMA-01: PATH sem o binário `env(1)` => o `exec env "$@"` final falha"""
    import shutil

    bindir = tmp_path / "bin-sem-env"
    bindir.mkdir()
    for tool in ("sh", "date", "mkdir", "mv"):
        real_path = shutil.which(tool)
        assert real_path is not None, f"ferramenta de teste ausente: {tool}"
        (bindir / tool).symlink_to(real_path)

    env = {
        "PATH": str(bindir),
        "HOME": os.environ.get("HOME", "/tmp"),
        "XDG_RUNTIME_DIR": str(runtime),
        "XDG_STATE_HOME": str(tmp_path),
        "SteamAppId": "9931993",
    }
    antes = int(time.time())
    result = subprocess.run(
        ["sh", str(_WRAPPER), "sh", "-c", "printf jogo-abriu"],
        env=env,
        capture_output=True,
        text=True,
        timeout=10.0,
        check=False,
    )
    assert result.returncode != 0
    assert "jogo-abriu" not in result.stdout
    saida = _last_exit(tmp_path)
    assert antes <= int(saida["epoch"]) <= int(time.time()) + 1
    assert saida["pid"].isdigit()
    assert int(saida["pid"]) > 0


def test_last_exit_best_effort_com_diretorio_ilegivel(runtime, tmp_path):
    """`record_last_exit`/`record_last_run` nunca travam nem derrubam o"""
    state_home = tmp_path / "estado"
    launch_env_dir = state_home / "hefesto-dualsense4unix" / "launch_env"
    launch_env_dir.parent.mkdir(parents=True)
    launch_env_dir.parent.chmod(0o500)
    try:
        result = _run_wrapper(runtime=runtime, state_home=state_home)
    finally:
        launch_env_dir.parent.chmod(0o700)
    assert result.returncode == 0
    assert result.stdout.strip() == "IGNORE=|HIDAPI=|HIDRAW=|LD="
