from __future__ import annotations

import contextlib
import logging
import os
import stat
from pathlib import Path

from platformdirs import PlatformDirs

from hefesto_dualsense4unix.utils import identidade

_registro = logging.getLogger(__name__)
_APP = identidade.atual().slug
_DIRS = PlatformDirs(_APP)


IPC_SOCKET_DEFAULT_NAME = "hefesto-dualsense4unix.sock"
IPC_SOCKET_ENV_VAR = "HEFESTO_DUALSENSE4UNIX_IPC_SOCKET_NAME"

FAKE_ENV_VAR = "HEFESTO_DUALSENSE4UNIX_FAKE"
IPC_SOCKET_FAKE_NAME = "hefesto-dualsense4unix-fake.sock"


def fake_mode_enabled() -> bool:
    return os.environ.get(FAKE_ENV_VAR) == "1"


def ipc_socket_name() -> str:
    explicit = os.environ.get(IPC_SOCKET_ENV_VAR, "").strip()
    if explicit and "/" not in explicit and explicit not in ("..", "."):
        return explicit
    if fake_mode_enabled():
        return IPC_SOCKET_FAKE_NAME
    return IPC_SOCKET_DEFAULT_NAME


MODO_DAS_PASTAS = 0o700
_JA_CONFERIDAS: set[str] = set()


def _do_produto(p: Path, ensure: bool) -> Path:
    if ensure:
        p.mkdir(mode=MODO_DAS_PASTAS, parents=True, exist_ok=True)
        _fechar(p)
    return p


def _fechar(p: Path) -> Path:
    chave = str(p)
    if chave in _JA_CONFERIDAS:
        return p
    try:
        modo = p.stat().st_mode
    except OSError:
        return p
    _JA_CONFERIDAS.add(chave)
    if stat.S_ISDIR(modo) and modo & 0o077:
        with contextlib.suppress(OSError):
            p.chmod(MODO_DAS_PASTAS)
    return p


def config_dir(ensure: bool = False) -> Path:
    return _do_produto(Path(_DIRS.user_config_dir), ensure)


def data_dir(ensure: bool = False) -> Path:
    return _do_produto(Path(_DIRS.user_data_dir), ensure)


def cache_dir(ensure: bool = False) -> Path:
    return _do_produto(Path(_DIRS.user_cache_dir), ensure)


def runtime_dir(ensure: bool = False) -> Path:
    declarado = os.environ.get("XDG_RUNTIME_DIR", "").strip()
    if os.path.isabs(declarado):
        p = Path(declarado) / _APP
    else:
        runtime = _DIRS.user_runtime_dir
        p = Path(runtime) if runtime else cache_dir() / "runtime"
    return _do_produto(p, ensure)


def state_dir(ensure: bool = False) -> Path:
    return _do_produto(Path(_DIRS.user_state_dir), ensure)


def fechar_as_pastas_do_produto() -> list[Path]:
    _JA_CONFERIDAS.clear()
    pastas: list[Path] = []
    for pasta in (config_dir, data_dir, cache_dir, state_dir, runtime_dir):
        try:
            pastas.append(_fechar(pasta()))
        except OSError as exc:
            _registro.debug("pasta do produto sem caminho: %s", exc)
    return pastas


def launch_env_dir(ensure: bool = False) -> Path:
    p = state_dir() / "launch_env"
    if ensure:
        p.mkdir(parents=True, exist_ok=True)
    return p


def profiles_dir(ensure: bool = False) -> Path:
    p = config_dir() / "profiles"
    if ensure:
        p.mkdir(parents=True, exist_ok=True)
    return p


WIREPLUMBER_SISTEMA_ENV_VAR = "HEFESTO_WIREPLUMBER_SISTEMA"
_WIREPLUMBER_SISTEMA = ("/usr/share/wireplumber", "/etc/wireplumber")

FORMA_CONF = "conf"
FORMA_LUA = "lua"


def wireplumber_forma() -> str:
    bruto = os.environ.get(WIREPLUMBER_SISTEMA_ENV_VAR, "").strip()
    raizes = [r for r in bruto.split(":") if r] if bruto else list(_WIREPLUMBER_SISTEMA)
    for raiz in raizes:
        base = Path(raiz)
        if (base / "main.lua.d").is_dir():
            return FORMA_LUA
        if (base / "wireplumber.conf").is_file() or (base / "wireplumber.conf.d").is_dir():
            return FORMA_CONF
    return FORMA_CONF


def _raiz_da_config(config_home: Path | None) -> Path:
    if config_home is not None:
        return config_home
    base = os.environ.get("XDG_CONFIG_HOME", "").strip()
    return Path(base) if base else Path.home() / ".config"


def wireplumber_pasta_da_forma(forma: str, config_home: Path | None = None) -> Path:
    sub = "main.lua.d" if forma == FORMA_LUA else "wireplumber.conf.d"
    return _raiz_da_config(config_home) / "wireplumber" / sub


def wireplumber_nome_do_dropin(nome_conf: str, forma: str | None = None) -> str:
    forma = forma or wireplumber_forma()
    base, _, ext = nome_conf.rpartition(".")
    if ext not in ("conf", "lua"):
        base = nome_conf
    return f"{base}.lua" if forma == FORMA_LUA else f"{base}.conf"


def wireplumber_dropin(nome_conf: str, config_home: Path | None = None) -> Path:
    forma = wireplumber_forma()
    return wireplumber_pasta_da_forma(forma, config_home) / wireplumber_nome_do_dropin(
        nome_conf, forma
    )


def wireplumber_config_dir(ensure: bool = False) -> Path:
    p = wireplumber_pasta_da_forma(wireplumber_forma())
    if ensure:
        p.mkdir(parents=True, exist_ok=True)
    return p


def ipc_socket_path() -> Path:
    return runtime_dir(ensure=True) / ipc_socket_name()


def mods_codigo_dir() -> Path:
    return data_dir() / "mods"


def mods_dados_dir() -> Path:
    return state_dir() / "mods"


def mods_da_pessoa_dir() -> Path:
    return config_dir() / "mods"


def mods_registro_path() -> Path:
    return config_dir() / "mods.json"


def mods_socket_path() -> Path:
    return runtime_dir() / "mods.sock"


def mods_estado_path() -> Path:
    return runtime_dir() / "mods-estado.json"


__all__ = [
    "FAKE_ENV_VAR",
    "FORMA_CONF",
    "FORMA_LUA",
    "IPC_SOCKET_DEFAULT_NAME",
    "IPC_SOCKET_ENV_VAR",
    "IPC_SOCKET_FAKE_NAME",
    "MODO_DAS_PASTAS",
    "WIREPLUMBER_SISTEMA_ENV_VAR",
    "cache_dir",
    "config_dir",
    "data_dir",
    "fake_mode_enabled",
    "fechar_as_pastas_do_produto",
    "ipc_socket_name",
    "ipc_socket_path",
    "launch_env_dir",
    "mods_codigo_dir",
    "mods_da_pessoa_dir",
    "mods_dados_dir",
    "mods_estado_path",
    "mods_registro_path",
    "mods_socket_path",
    "profiles_dir",
    "runtime_dir",
    "state_dir",
    "wireplumber_config_dir",
    "wireplumber_dropin",
    "wireplumber_forma",
    "wireplumber_nome_do_dropin",
    "wireplumber_pasta_da_forma",
]
