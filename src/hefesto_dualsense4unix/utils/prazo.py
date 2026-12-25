from __future__ import annotations

import asyncio
from collections.abc import Awaitable
from typing import TypeVar

Dado = TypeVar("Dado")


async def no_prazo(espera: Awaitable[Dado], timeout: float | None) -> Dado:
    if timeout is None:
        return await espera
    tarefa = asyncio.ensure_future(espera)
    try:
        if timeout > 0 and not tarefa.done():
            await asyncio.wait({tarefa}, timeout=timeout)
    except asyncio.CancelledError:
        if tarefa.cancel():
            await asyncio.wait({tarefa})
        if not tarefa.cancelled():
            tarefa.exception()
        raise
    if tarefa.done():
        return tarefa.result()
    tarefa.cancel()
    await asyncio.wait({tarefa})
    if tarefa.cancelled():
        raise asyncio.TimeoutError
    return tarefa.result()


__all__ = ["no_prazo"]
