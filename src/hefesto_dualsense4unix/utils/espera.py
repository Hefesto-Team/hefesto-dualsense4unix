from __future__ import annotations

import errno
import math
import select
from collections.abc import Sequence
from typing import Any

__all__ = ["caido_ou_acordado", "prontos_ou_acordado", "prontos_para_ler"]

_LER = select.POLLIN | select.POLLPRI


def _descritor(alvo: Any) -> int:
    return alvo if isinstance(alvo, int) else int(alvo.fileno())


def prontos_para_ler(alvos: Sequence[Any], prazo_s: float | None) -> list[Any]:
    return _esperar([(alvo, _LER) for alvo in alvos], prazo_s)


def _esperar(alvos: Sequence[tuple[Any, int]], prazo_s: float | None) -> list[Any]:
    espera = select.poll()
    por_descritor: dict[int, Any] = {}
    for alvo, mascara in alvos:
        fd = _descritor(alvo)
        if fd < 0:
            raise ValueError(f"descritor negativo: {fd}")
        espera.register(fd, mascara)
        por_descritor[fd] = alvo
    prazo_ms = None if prazo_s is None else max(0, math.ceil(prazo_s * 1000))
    prontos: list[Any] = []
    for fd, evento in espera.poll(prazo_ms):
        if evento & select.POLLNVAL:
            raise OSError(errno.EBADF, f"descritor fechado: {fd}")
        prontos.append(por_descritor[fd])
    return prontos


def prontos_ou_acordado(fd: Any, despertador: int, prazo_s: float | None) -> list[Any]:
    return prontos_para_ler([fd, despertador] if despertador >= 0 else [fd], prazo_s)


def caido_ou_acordado(fd: Any, despertador: int, prazo_s: float | None) -> list[Any]:
    alvos = [(fd, 0), (despertador, _LER)] if despertador >= 0 else [(fd, 0)]
    return _esperar(alvos, prazo_s)
