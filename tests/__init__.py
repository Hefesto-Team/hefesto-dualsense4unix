from __future__ import annotations

import contextlib
import errno
import os
import pwd
import sys
from collections.abc import Callable, Iterable, Mapping
from typing import Any

NOME_DO_PRODUTO = "hefesto-dualsense4unix"

VARS_DO_XDG: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("XDG_CONFIG_HOME", (".config",)),
    ("XDG_DATA_HOME", (".local", "share")),
    ("XDG_CACHE_HOME", (".cache",)),
    ("XDG_STATE_HOME", (".local", "state")),
)

DIRS_DO_PRODUTO = tuple((*padrao, NOME_DO_PRODUTO) for _var, padrao in VARS_DO_XDG)

_GUARDA_DESLIGADA_ENV = "HEFESTO_SEM_GUARDA_DO_REAL"

GUARDA_PORTAO = "CANARIO-FS-01 PORTÃO"

_FLAGS_DE_ESCRITA = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND

_ESCRITAS_PELO_PRIMEIRO = frozenset({
    "os.mkdir", "os.rmdir", "os.remove", "os.truncate", "os.utime", "os.chmod", "os.chown",
    "shutil.rmtree",
})

_ESCRITAS_PELO_SEGUNDO = frozenset({"os.symlink", "os.link"})


def as_duas_formas(caminhos: Iterable[str]) -> tuple[str, ...]:
    formas: dict[str, None] = {}
    for caminho in caminhos:
        formas[os.path.normpath(caminho)] = None
        formas[os.path.realpath(caminho)] = None
    return tuple(formas)


class GuardaDoReal:
    def __init__(self, pastas: list[str], prefixos: list[str]) -> None:
        self.pastas = as_duas_formas(pastas)
        self.prefixos = as_duas_formas(prefixos)
        self.recusas: list[str] = []

    def somar(self, pastas: Iterable[str], prefixos: Iterable[str]) -> None:
        self.pastas = as_duas_formas([*self.pastas, *pastas])
        self.prefixos = as_duas_formas([*self.prefixos, *prefixos])

    def protege(self, caminho: str) -> bool:
        return any(self._cobre(forma) for forma in (caminho, os.path.realpath(caminho)))

    def _cobre(self, caminho: str) -> bool:
        if any(caminho == p or caminho.startswith(p + os.sep) for p in self.pastas):
            return True
        return any(caminho.startswith(p) for p in self.prefixos)

    @staticmethod
    def _caminho(alvo: Any) -> str | None:
        if isinstance(alvo, (str, bytes, os.PathLike)):
            texto = os.fsdecode(os.fspath(alvo))
        else:
            return None
        if "hefesto" not in texto or texto.startswith("\0"):
            return None
        if not os.path.isabs(texto):
            try:
                texto = os.path.join(os.getcwd(), texto)
            except OSError:
                return None
        return os.path.normpath(texto)

    def __call__(self, evento: str, args: tuple[Any, ...]) -> None:
        if evento == "open":
            if len(args) < 3 or not isinstance(args[2], int) or not args[2] & _FLAGS_DE_ESCRITA:
                return
            alvos = args[:1]
        elif evento in ("socket.connect", "socket.bind"):
            alvos = args[1:2]
        elif evento == "os.rename":
            alvos = args[:2]
        elif evento in _ESCRITAS_PELO_SEGUNDO:
            alvos = args[1:2]
        elif evento in _ESCRITAS_PELO_PRIMEIRO:
            alvos = args[:1]
        else:
            return
        for alvo in alvos:
            caminho = self._caminho(alvo)
            if caminho is None or not self.protege(caminho):
                continue
            caso = os.environ.get("PYTEST_CURRENT_TEST", "fora de um caso")
            self.recusas.append(f"{evento} {caminho} ({caso})")
            if evento == "socket.connect":
                recusa = "a suíte não fala com o serviço real"
                raise ConnectionRefusedError(errno.ECONNREFUSED, recusa, caminho)
            raise PermissionError(errno.EACCES, "a suíte não escreve no lar real", caminho)


GUARDAS: list[Callable[[str, tuple[Any, ...]], None]] = []


def _auditar(evento: str, args: tuple[Any, ...]) -> None:
    for guarda in GUARDAS:
        guarda(evento, args)


sys.addaudithook(_auditar)

_DO_REAL = GuardaDoReal([], [])


def pastas_do_produto(lar: str, ambiente: Mapping[str, str]) -> set[str]:
    pastas = {os.path.join(lar, *folha) for folha in DIRS_DO_PRODUTO}
    for var, _padrao in VARS_DO_XDG:
        bruto = (ambiente.get(var) or "").strip()
        if bruto:
            pastas.add(os.path.join(bruto, NOME_DO_PRODUTO))
    return pastas


def armar_a_guarda(pastas: Iterable[str], prefixos: Iterable[str]) -> list[GuardaDoReal]:
    if os.environ.get(_GUARDA_DESLIGADA_ENV) == "1":
        return []
    _DO_REAL.somar(pastas, prefixos)
    if _DO_REAL not in GUARDAS:
        GUARDAS.append(_DO_REAL)
    return [_DO_REAL]


def _armar_no_import() -> None:
    uid = os.getuid()
    pastas: set[str] = set()
    prefixos = [f"/run/user/{uid}/hefesto"]
    with contextlib.suppress(KeyError):
        pastas |= pastas_do_produto(pwd.getpwuid(uid).pw_dir, {})
    if "pytest" in sys.modules and "PYTEST_CURRENT_TEST" not in os.environ:
        pastas |= pastas_do_produto(os.environ.get("HOME") or os.path.expanduser("~"), os.environ)
        if runtime := (os.environ.get("XDG_RUNTIME_DIR") or "").strip():
            prefixos.append(os.path.join(runtime, "hefesto"))
    armar_a_guarda(pastas, prefixos)


_armar_no_import()
