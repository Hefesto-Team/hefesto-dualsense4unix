from __future__ import annotations

import ctypes
import errno
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

MAPAS_DO_PROCESSO = "/proc/self/maps"
SO_AO_TOCAR = 1
DE_FORA = ("/dev/", "/memfd:", "/SYSV", "/proc/", "/sys/", "/run/")
APAGADO = " (deleted)"
PRIMEIRAS_PASSADAS_S = 30.0
REPASSA_S = 300.0
SEM_MARGEM = frozenset({errno.ENOMEM, errno.EPERM, errno.EAGAIN})
DO_SISTEMA: Any = object()

Mapa = tuple[int, int]
Travar = Callable[[int, int], int]


def mapas_de_arquivo(texto: str) -> list[Mapa]:
    codigo: list[Mapa] = []
    dados: list[Mapa] = []
    for linha in texto.splitlines():
        campos = linha.split(None, 5)
        if len(campos) < 6:
            continue
        faixa, modo, _deslocamento, _disco, inode, caminho = campos
        if (inode == "0" or not caminho.startswith("/") or caminho.startswith(DE_FORA)
                or caminho.endswith(APAGADO) or len(modo) < 4 or modo[0] != "r" or modo[3] != "p"):
            continue
        inicio, _, fim = faixa.partition("-")
        (codigo if modo[2] == "x" else dados).append((int(inicio, 16), int(fim, 16)))
    return codigo + dados


def travar_do_sistema() -> Travar | None:
    try:
        chamada = ctypes.CDLL(None, use_errno=True).mlock2
    except (OSError, AttributeError):
        return None
    chamada.argtypes = (ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint)
    chamada.restype = ctypes.c_int

    def travar(inicio: int, tamanho: int) -> int:
        return 0 if chamada(inicio, tamanho, SO_AO_TOCAR) == 0 else ctypes.get_errno()

    return travar


def ler_os_mapas() -> str:
    return Path(MAPAS_DO_PROCESSO).read_text(encoding="utf-8", errors="replace")


class PaginasNoLugar:
    def __init__(
        self,
        ler: Callable[[], str] = ler_os_mapas,
        travar: Travar | None = DO_SISTEMA,
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ler, self._relogio = ler, relogio
        self._travar = travar_do_sistema() if travar is DO_SISTEMA else travar
        self._presos: set[Mapa] = set()
        self._passadas = 0
        self._proxima = 0.0
        self._sem_margem = False

    def olhar(self) -> None:
        agora = self._relogio()
        if self._travar is None or agora < self._proxima:
            return
        self._proxima = agora + (PRIMEIRAS_PASSADAS_S if self._passadas < 2 else REPASSA_S)
        self._passadas += 1
        self.segurar()

    def segurar(self) -> int:
        if self._travar is None:
            return 0
        try:
            mapas = mapas_de_arquivo(self._ler())
        except OSError:
            return 0
        self._presos &= set(mapas)
        novos = 0
        faltou = False
        for mapa in mapas:
            if mapa in self._presos:
                continue
            erro = self._travar(mapa[0], mapa[1] - mapa[0])
            if erro == 0:
                self._presos.add(mapa)
                novos += 1
            else:
                faltou = faltou or erro in SEM_MARGEM
        if novos or faltou != self._sem_margem:
            logger.info(
                "paginas_de_arquivo_no_lugar", mapas=len(self._presos), novos=novos,
                megas=round(sum(fim - inicio for inicio, fim in self._presos) / 2**20, 1),
                sem_margem=faltou)
        self._sem_margem = faltou
        return novos


__all__ = ["PaginasNoLugar", "ler_os_mapas", "mapas_de_arquivo", "travar_do_sistema"]
