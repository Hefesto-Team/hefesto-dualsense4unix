from __future__ import annotations

import contextlib
import math
import os
import selectors
import struct
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from hefesto_dualsense4unix.integrations.nivel_do_microfone import (
    MUDEZ_S,
    Fluxo,
    abrir_fluxo,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

BARRAS = 14

PISO_PCT = 16

DB_DO_PISO = -60.0

_TAM_AMOSTRA = 4

_LOTE_BYTES = 4096

_ESPERA_DO_SELETOR_S = 0.2

_ESPERA_APOS_MORTE_S = 2.0

_LIGADO = [False]


def ligar(ligado: bool = True) -> None:
    _LIGADO[0] = bool(ligado)
    if not _LIGADO[0]:
        parar_o_de_sempre()


@dataclass
class _Canal:
    no: str
    fluxo: Fluxo
    picos: list[float] = field(default_factory=list)
    resto: bytearray = field(default_factory=bytearray)
    ultimo_dado: float = 0.0


class OndasDeSom:
    def __init__(
        self,
        *,
        abrir: Callable[[str, str], Fluxo | None] = abrir_fluxo,
        agora: Callable[[], float] = time.monotonic,
        barras: int = BARRAS,
        piso_pct: int = PISO_PCT,
        db_do_piso: float = DB_DO_PISO,
        mudez_s: float = MUDEZ_S,
        automatico: bool = True,
    ) -> None:
        self._abrir = abrir
        self._agora = agora
        self._barras = max(1, int(barras))
        self._piso = max(0, min(100, int(piso_pct)))
        self._db_do_piso = db_do_piso if db_do_piso < 0 else DB_DO_PISO
        self._mudez_s = mudez_s
        self._automatico = automatico
        self._lock = threading.RLock()
        self._desejado: dict[str, str] = {}
        self._canais: dict[str, _Canal] = {}
        self._proxima_tentativa: dict[str, float] = {}
        self._seletor = selectors.DefaultSelector()
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None


    def seguir(self, alvos: Mapping[str, str]) -> None:
        with self._lock:
            self._desejado = {k: v for k, v in alvos.items() if k}
        if self._automatico and _LIGADO[0]:
            self._garantir_thread()

    def alturas(self, no: str) -> tuple[int, ...] | None:
        agora = self._agora()
        with self._lock:
            canal = self._canais.get(no)
            if canal is None or not canal.picos:
                return None
            if (agora - canal.ultimo_dado) >= self._mudez_s:
                return None
            picos = list(canal.picos)
        faltam = self._barras - len(picos)
        if faltam > 0:
            return tuple([self._piso] * faltam + [self._pct(p) for p in picos])
        return tuple(self._pct(p) for p in picos[-self._barras:])

    def parar(self) -> None:
        self._parar.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=3.0)
        self._thread = None
        with self._lock:
            self._desejado = {}
            for no in list(self._canais):
                self._fechar(no)

    def __enter__(self) -> OndasDeSom:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.parar()


    def _pct(self, pico: float) -> int:
        if pico != pico or pico <= 0.0:
            return self._piso
        db = 20.0 * math.log10(pico)
        fatia = max(0.0, min(1.0, (db - self._db_do_piso) / -self._db_do_piso))
        return round(self._piso + fatia * (100 - self._piso))


    def bombear(self, timeout_s: float = _ESPERA_DO_SELETOR_S) -> None:
        self._reconciliar()
        for chave, _mascara in self._seletor.select(timeout=timeout_s):
            self._comer(str(chave.data), self._agora())

    def _rodar(self) -> None:  # pragma: no cover
        while not self._parar.is_set():
            try:
                self.bombear()
            except Exception as exc:
                logger.warning("ondas_de_som_volta_falhou", err=str(exc))
                time.sleep(_ESPERA_DO_SELETOR_S)

    def _garantir_thread(self) -> None:
        with self._lock:
            if self._thread is not None or self._parar.is_set():
                return
            self._thread = threading.Thread(
                target=self._rodar, name="hefesto-ondas-de-som", daemon=True
            )
        self._thread.start()


    def _reconciliar(self) -> None:
        agora = self._agora()
        with self._lock:
            desejado = dict(self._desejado)
            for no, canal in list(self._canais.items()):
                if no not in desejado or not canal.fluxo.vivo():
                    self._fechar(no)
            faltam = [
                (n, u) for n, u in desejado.items() if n not in self._canais
            ]
        if not _LIGADO[0]:
            return
        for no, uniq in faltam:
            if agora < self._proxima_tentativa.get(no, 0.0):
                continue
            self._abrir_canal(no, uniq, agora)

    def _abrir_canal(self, no: str, uniq: str, agora: float) -> None:
        fluxo = self._abrir(no, uniq)
        if fluxo is None:
            self._proxima_tentativa[no] = agora + _ESPERA_APOS_MORTE_S
            return
        canal = _Canal(no=no, fluxo=fluxo, ultimo_dado=agora)
        try:
            self._seletor.register(fluxo.fd, selectors.EVENT_READ, no)
        except (KeyError, ValueError, OSError) as exc:  # pragma: no cover
            logger.warning("ondas_de_som_seletor_recusou", no=no, err=str(exc))
            fluxo.parar()
            self._proxima_tentativa[no] = agora + _ESPERA_APOS_MORTE_S
            return
        with self._lock:
            self._canais[no] = canal
        self._proxima_tentativa.pop(no, None)
        logger.info("ondas_de_som_abriu", no=no, uniq=uniq)

    def _fechar(self, no: str) -> None:
        canal = self._canais.pop(no, None)
        if canal is None:
            return
        with contextlib.suppress(KeyError, ValueError, OSError):
            self._seletor.unregister(canal.fluxo.fd)
        canal.fluxo.parar()
        logger.info("ondas_de_som_fechou", no=no)

    def _comer(self, no: str, agora: float) -> None:
        with self._lock:
            canal = self._canais.get(no)
        if canal is None:
            return
        try:
            dados = os.read(canal.fluxo.fd, _LOTE_BYTES)
        except (BlockingIOError, InterruptedError):
            return
        except OSError:
            dados = b""
        if not dados:
            with self._lock:
                self._fechar(no)
            self._proxima_tentativa[no] = agora + _ESPERA_APOS_MORTE_S
            logger.info("ondas_de_som_fluxo_morreu", no=no)
            return
        canal.resto += dados
        inteiras = len(canal.resto) // _TAM_AMOSTRA
        if not inteiras:
            return
        with self._lock:
            for i in range(inteiras):
                canal.picos.append(
                    struct.unpack_from("<f", canal.resto, i * _TAM_AMOSTRA)[0]
                )
            del canal.resto[: inteiras * _TAM_AMOSTRA]
            if len(canal.picos) > self._barras * 2:
                del canal.picos[: len(canal.picos) - self._barras * 2]
            canal.ultimo_dado = agora


_DE_SEMPRE: list[OndasDeSom | None] = [None]


def o_de_sempre() -> OndasDeSom:
    atual = _DE_SEMPRE[0]
    if atual is None:
        atual = OndasDeSom()
        _DE_SEMPRE[0] = atual
    return atual


def parar_o_de_sempre() -> None:
    atual = _DE_SEMPRE[0]
    if atual is not None:
        atual.parar()


__all__ = [
    "BARRAS",
    "DB_DO_PISO",
    "PISO_PCT",
    "OndasDeSom",
    "ligar",
    "o_de_sempre",
    "parar_o_de_sempre",
]
