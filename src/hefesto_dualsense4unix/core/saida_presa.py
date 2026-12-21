from __future__ import annotations

import errno
import os
import threading
import time
from collections.abc import Callable
from typing import Any

from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

RECUO_INICIAL_S = 10.0
RECUO_MAX_S = 300.0

_trava = threading.Lock()
_presas: dict[str, tuple[float, float]] = {}
_leram: set[str] = set()
_esperando: set[str] = set()


def chave_do_no(caminho: bytes | str | None) -> str:
    texto = caminho.decode("utf-8", "replace") if isinstance(caminho, bytes) else str(caminho or "")
    return os.path.realpath(f"/sys/class/hidraw/{os.path.basename(texto)}/device")


def calada(chave: str, agora: float) -> bool:
    presa = _presas.get(chave) if _presas else None
    if presa is None or (chave in _leram and agora >= presa[0]):
        return False
    if agora >= presa[0] and chave not in _esperando:
        with _trava:
            avisar = chave in _presas and chave not in _esperando
            _esperando.add(chave)
        if avisar:
            logger.info("saida_presa_espera_leitura", no=chave)
    return True


def leu(chave: str) -> None:
    if not _presas or chave in _leram or chave not in _presas:
        return
    with _trava:
        if chave in _presas:
            _leram.add(chave)


def _esquecer(chave: str) -> None:
    _leram.discard(chave)
    _esperando.discard(chave)


def _esquecivel(chave: str, ate: float, agora: float) -> bool:
    return ate + RECUO_MAX_S < agora and (chave in _leram or not os.path.exists(chave))


def venceu(chave: str, agora: float) -> float:
    with _trava:
        for velha in [c for c, (ate, _r) in _presas.items() if _esquecivel(c, ate, agora)]:
            del _presas[velha]
            _esquecer(velha)
        antes = _presas.get(chave)
        recuo = RECUO_INICIAL_S if antes is None else min(antes[1] * 2, RECUO_MAX_S)
        _presas[chave] = (agora + recuo, recuo)
        _esquecer(chave)
    return recuo


def saiu(chave: str) -> bool:
    if not _presas:
        return False
    with _trava:
        _esquecer(chave)
        return _presas.pop(chave, None) is not None


def escrever(chave: str, escritor: Callable[[bytes], Any], quadro: bytes) -> Any:
    try:
        escrito = escritor(quadro)
    except OSError as exc:
        if exc.errno == errno.ETIMEDOUT:
            logger.warning("saida_presa", no=chave, recuo_s=venceu(chave, time.monotonic()))
        raise
    if saiu(chave):
        logger.info("saida_voltou", no=chave)
    return escrito


def limpar() -> None:
    with _trava:
        _presas.clear()
        _leram.clear()
        _esperando.clear()
