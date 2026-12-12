from __future__ import annotations

import contextlib
import threading
import weakref

_SOLTOS: weakref.WeakSet[threading.Thread] = weakref.WeakSet()


def registrar(fio: threading.Thread) -> threading.Thread:
    with contextlib.suppress(TypeError):
        _SOLTOS.add(fio)
    return fio


def vivos() -> list[threading.Thread]:
    return [fio for fio in list(_SOLTOS) if getattr(fio, "is_alive", lambda: False)()]
