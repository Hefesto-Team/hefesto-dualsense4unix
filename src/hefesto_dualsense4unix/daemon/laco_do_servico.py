"""laco_do_servico.py — o laço do serviço confere de que fio vem cada pedido de agenda.

``call_soon``/``call_later``/``call_at`` não são seguros entre fios: o ``heapq`` do
``_scheduled`` mexido por dois fios troca e duplica ponteiros sem contar referências, e a
volta seguinte do laço lê um timer já solto (a queda de 06/12/2026, SIGSEGV no ``heappop``
do ``_run_once``). O asyncio só confere o fio no modo debug; aqui confere sempre.
O-LACO-DO-SERVICO-NAO-ACEITA-AGENDA-DE-OUTRO-FIO-01.
"""
from __future__ import annotations

import asyncio
import heapq
import threading
import traceback
from collections.abc import Callable
from contextvars import Context
from typing import Any

from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

_RAIZ_DO_PACOTE = "hefesto_dualsense4unix"


class AgendaDeOutroFio(RuntimeError):  # noqa: N818
    """Pedido de agenda ao laço feito de outro fio, no laço estrito (os testes)."""


class LacoDoServico(asyncio.SelectorEventLoop):
    """Laço que confere o fio de quem agenda.

    De outro fio, o pedido segue pelo ``call_soon_threadsafe`` (o timer entra no heap no fio
    do laço) e o diário diz uma vez por lugar quem chamou: o serviço não cai. ``estrito``
    recusa com :class:`AgendaDeOutroFio`, o jeito da régua.
    """

    estrito = False

    def __init__(self) -> None:
        super().__init__()
        self._lugares_avisados: set[tuple[str, int]] = set()

    def _de_outro_fio(self) -> bool:
        dono = self._thread_id  # type: ignore[attr-defined]
        return dono is not None and dono != threading.get_ident()

    def _denunciar(self, metodo: str) -> None:
        pilha = traceback.extract_stack()
        de_fora = [q for q in pilha if q.filename != __file__ and "/asyncio/" not in q.filename]
        quem = de_fora[-1] if de_fora else pilha[-1]
        lugar = (quem.filename, quem.lineno or 0)
        if self.estrito:
            raise AgendaDeOutroFio(
                f"{metodo} de outro fio ({threading.current_thread().name}) em "
                f"{quem.filename}:{quem.lineno}; use call_soon_threadsafe")
        if lugar in self._lugares_avisados:
            return
        self._lugares_avisados.add(lugar)
        logger.error("laco_agendado_de_outro_fio", metodo=metodo,
                     fio=threading.current_thread().name,
                     onde=f"{quem.filename.rsplit(_RAIZ_DO_PACOTE + '/', 1)[-1]}:{quem.lineno}")

    def call_soon(  # type: ignore[override]
        self, callback: Callable[..., object], *args: Any, context: Context | None = None
    ) -> asyncio.Handle:
        if self._de_outro_fio():
            self._denunciar("call_soon")
            return self.call_soon_threadsafe(callback, *args, context=context)
        return super().call_soon(callback, *args, context=context)

    def call_at(  # type: ignore[override]
        self, when: float, callback: Callable[..., object], *args: Any,
        context: Context | None = None,
    ) -> asyncio.TimerHandle:
        if self._de_outro_fio():
            self._denunciar("call_at")
            timer = asyncio.TimerHandle(when, callback, args, self, context)
            self.call_soon_threadsafe(self._entrar_no_heap, timer)
            return timer
        return super().call_at(when, callback, *args, context=context)

    def _entrar_no_heap(self, timer: asyncio.TimerHandle) -> None:
        if timer.cancelled():
            return
        heapq.heappush(self._scheduled, timer)  # type: ignore[attr-defined]
        timer._scheduled = True  # type: ignore[attr-defined]


__all__ = ["AgendaDeOutroFio", "LacoDoServico"]
