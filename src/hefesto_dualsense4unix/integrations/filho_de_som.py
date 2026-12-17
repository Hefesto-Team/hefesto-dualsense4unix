from __future__ import annotations

import concurrent.futures
import contextlib
import ctypes
import errno
import os
import queue
import shutil
import signal
import subprocess
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

ESPERA_PELO_FIM_S = 1.0

PROPRIEDADES_DE_NAO_CAIR = ("node.dont-fallback=true", "node.dont-reconnect=true")

_PR_SET_PDEATHSIG = 1


def _carregar_o_prctl() -> Any:
    try:
        return ctypes.CDLL("libc.so.6", use_errno=True).prctl
    except (OSError, AttributeError):
        return None


_PRCTL = _carregar_o_prctl()


def _morrer_com_o_pai(pai: int) -> Any:
    def antes_de_executar() -> None:
        prctl = _PRCTL
        if prctl is None:
            return
        with contextlib.suppress(Exception):
            prctl(_PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0)
        if os.getppid() != pai:
            os._exit(1)

    return antes_de_executar


_CONFERE_O_PAI = 'test "$PPID" = "$0" || exit 1; exec "$@"'


def _o_involucro() -> tuple[str, str] | None:
    setpriv, sh = shutil.which("setpriv"), shutil.which("sh")
    return (setpriv, sh) if setpriv and sh else None


def _o_programa(argv: list[str], kw: dict[str, Any]) -> str:
    ambiente = kw.get("env")
    programa = shutil.which(argv[0], path=None if ambiente is None else ambiente.get("PATH"))
    if programa is None:
        raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), argv[0])
    return programa


_Pedido = tuple[list[str], dict[str, Any], "concurrent.futures.Future[subprocess.Popen[bytes]]"]


class _Lancador:
    def __init__(self) -> None:
        self._pedidos: queue.Queue[_Pedido] = queue.Queue()
        self._trava = threading.Lock()
        self._fio: threading.Thread | None = None

    def lancar(self, argv: list[str], kw: dict[str, Any]) -> subprocess.Popen[bytes]:
        if threading.current_thread() is self._fio:
            return self._abrir(argv, kw)
        self._garantir_o_fio()
        futuro: concurrent.futures.Future[subprocess.Popen[bytes]] = concurrent.futures.Future()
        self._pedidos.put((argv, kw, futuro))
        return futuro.result()

    def _garantir_o_fio(self) -> None:
        with self._trava:
            if self._fio is None or not self._fio.is_alive():
                self._fio = threading.Thread(
                    target=self._servir, name="hefesto-lancador-de-som", daemon=True)
                self._fio.start()

    @staticmethod
    def _abrir(argv: list[str], kw: dict[str, Any]) -> subprocess.Popen[bytes]:
        involucro = _o_involucro()
        if involucro is None:
            return subprocess.Popen(argv, preexec_fn=_morrer_com_o_pai(os.getpid()), **kw)
        setpriv, sh = involucro
        return subprocess.Popen(
            [setpriv, "--pdeathsig", "KILL", sh, "-c", _CONFERE_O_PAI, str(os.getpid()),
             _o_programa(argv, kw), *argv[1:]],
            **kw)

    def _servir(self) -> None:
        while True:
            argv, kw, futuro = self._pedidos.get()
            try:
                futuro.set_result(self._abrir(argv, kw))
            except BaseException as erro:
                futuro.set_exception(erro)


_LANCADOR = _Lancador()


def lancar_filho(argv: Sequence[str], **kw: Any) -> subprocess.Popen[bytes]:
    return _LANCADOR.lancar(list(argv), kw)


def lancar_leitor(argv: Sequence[str]) -> subprocess.Popen[bytes]:
    return lancar_filho(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)


@dataclass(frozen=True)
class ComoMorreu:
    codigo: int | None
    ms: float
    insistiu: bool = False

    @property
    def por(self) -> str:
        if self.codigo is None:
            return "vivo"
        if self.codigo >= 0:
            return "saiu"
        try:
            return signal.Signals(-self.codigo).name
        except ValueError:
            return f"sinal {-self.codigo}"


def _terminar(proc: Any) -> None:
    terminar = getattr(proc, "terminate", None)
    if terminar is None:
        return
    with contextlib.suppress(Exception):
        terminar()


def _fechar_a_saida(proc: Any) -> None:
    saida = getattr(proc, "stdout", None)
    if saida is None:
        return
    with contextlib.suppress(Exception):
        saida.close()


def _esperar(proc: Any, prazo_s: float) -> int | None:
    esperar = getattr(proc, "wait", None)
    if esperar is None:
        return None
    try:
        codigo = esperar(timeout=prazo_s)
    except subprocess.TimeoutExpired:
        return None
    except Exception:
        return None
    codigo = getattr(proc, "returncode", codigo)
    return int(codigo) if codigo is not None else None


def derrubar_leitor_de_pipe(
    proc: Any,
    *,
    leitor: threading.Thread | None = None,
    junta_s: float = ESPERA_PELO_FIM_S,
    espera_s: float = ESPERA_PELO_FIM_S,
) -> ComoMorreu:
    comeco = time.monotonic()
    if proc is None:
        return ComoMorreu(codigo=None, ms=0.0)
    _terminar(proc)
    if leitor is not None and leitor.is_alive():
        leitor.join(timeout=junta_s)
    parado = leitor is None or not leitor.is_alive()
    if parado:
        _fechar_a_saida(proc)
    insistiu = False
    codigo = _esperar(proc, espera_s)
    if codigo is None:
        matar = getattr(proc, "kill", None)
        if matar is not None:
            insistiu = True
            with contextlib.suppress(Exception):
                matar()
            codigo = _esperar(proc, espera_s)
    if not parado and leitor is not None:
        leitor.join(timeout=junta_s)
    if leitor is None or not leitor.is_alive():
        _fechar_a_saida(proc)
    return ComoMorreu(
        codigo=codigo,
        ms=round((time.monotonic() - comeco) * 1000.0, 1),
        insistiu=insistiu,
    )


__all__ = [
    "ESPERA_PELO_FIM_S",
    "ComoMorreu",
    "derrubar_leitor_de_pipe",
    "lancar_filho",
    "lancar_leitor",
]
