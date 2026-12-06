"""O laço que confere o fio de quem agenda. O-LACO-DO-SERVICO-NAO-ACEITA-AGENDA-DE-OUTRO-FIO-01."""
from __future__ import annotations

import asyncio
import heapq
import sys
import threading
import traceback
from collections.abc import Callable, Coroutine
from contextvars import Context
from typing import TYPE_CHECKING, Any, TypeVar

from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

_T = TypeVar("_T")

if TYPE_CHECKING:
    from typing_extensions import TypeVarTuple, Unpack

    _Ts = TypeVarTuple("_Ts")

_RAIZ_DO_PACOTE = "hefesto_dualsense4unix"


class AgendaDeOutroFioError(RuntimeError):
    """Agenda de outro fio no laço estrito."""


class LacoDoServico(asyncio.SelectorEventLoop):
    """De outro fio, a agenda vai pelo threadsafe e o diário diz quem; ``estrito`` recusa."""

    estrito = False
    _thread_id: int | None
    _scheduled: list[asyncio.TimerHandle]

    def __init__(self) -> None:
        super().__init__()
        self._lugares_avisados: set[tuple[str, int]] = set()

    def _de_outro_fio(self) -> bool:
        dono = self._thread_id
        return dono is not None and dono != threading.get_ident()

    def _denunciar(self, metodo: str) -> None:
        pilha = traceback.extract_stack()
        de_fora = [q for q in pilha if q.filename != __file__ and "/asyncio/" not in q.filename]
        quem = de_fora[-1] if de_fora else pilha[-1]
        lugar = (quem.filename, quem.lineno or 0)
        if self.estrito:
            raise AgendaDeOutroFioError(
                f"{metodo} de outro fio ({threading.current_thread().name}) em "
                f"{quem.filename}:{quem.lineno}; use call_soon_threadsafe")
        if lugar in self._lugares_avisados:
            return
        self._lugares_avisados.add(lugar)
        logger.error("laco_agendado_de_outro_fio", metodo=metodo,
                     fio=threading.current_thread().name,
                     onde=f"{quem.filename.rsplit(_RAIZ_DO_PACOTE + '/', 1)[-1]}:{quem.lineno}")

    def call_soon(
        self, callback: Callable[[Unpack[_Ts]], object], *args: Unpack[_Ts],
        context: Context | None = None,
    ) -> asyncio.Handle:
        if self._de_outro_fio():
            self._denunciar("call_soon")
            return self.call_soon_threadsafe(callback, *args, context=context)
        return super().call_soon(callback, *args, context=context)

    def call_at(
        self, when: float, callback: Callable[[Unpack[_Ts]], object], *args: Unpack[_Ts],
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
        heapq.heappush(self._scheduled, timer)
        object.__setattr__(timer, "_scheduled", True)


def rodar_no_laco_do_servico(corrotina: Coroutine[Any, Any, _T]) -> _T:
    if sys.version_info >= (3, 12):
        return asyncio.run(corrotina, loop_factory=LacoDoServico)

    class _Politica(asyncio.DefaultEventLoopPolicy):
        def new_event_loop(self) -> asyncio.AbstractEventLoop:
            return LacoDoServico()

    de_antes = asyncio.get_event_loop_policy()
    asyncio.set_event_loop_policy(_Politica())
    try:
        return asyncio.run(corrotina)
    finally:
        asyncio.set_event_loop_policy(de_antes)


__all__ = ["AgendaDeOutroFioError", "LacoDoServico", "rodar_no_laco_do_servico"]
