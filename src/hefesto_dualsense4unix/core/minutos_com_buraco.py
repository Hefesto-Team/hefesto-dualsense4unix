from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable

from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

VALIDADE_DOS_MINUTOS_S = 600.0

MINUTOS_QUE_REPETEM = 2

PACOTES_DE_QUEM_NAO_RECEBE = 3


class MinutosComBuraco:
    def __init__(self, relogio: Callable[[], float] = time.monotonic) -> None:
        self._relogio = relogio
        self._trava = threading.Lock()
        self._minutos: dict[str, deque[tuple[float, int]]] = {}

    def anotar(self, uniq: str, *, recebidos: int | None, sinal: int | None) -> None:
        chave = norm_mac(uniq)
        if not chave or recebidos is None or sinal is None:
            return
        if recebidos > PACOTES_DE_QUEM_NAO_RECEBE:
            return
        with self._trava:
            self._minutos.setdefault(
                chave, deque(maxlen=MINUTOS_QUE_REPETEM)).append((self._relogio(), sinal))

    def repetidos(self, *, acima_de_dbm: int) -> frozenset[str]:
        desde = self._relogio() - VALIDADE_DOS_MINUTOS_S
        with self._trava:
            return frozenset(
                uniq for uniq, minutos in self._minutos.items()
                if len(minutos) == MINUTOS_QUE_REPETEM
                and all(quando >= desde and sinal > acima_de_dbm for quando, sinal in minutos))


MINUTOS = MinutosComBuraco()


__all__ = ["MINUTOS", "MinutosComBuraco"]
