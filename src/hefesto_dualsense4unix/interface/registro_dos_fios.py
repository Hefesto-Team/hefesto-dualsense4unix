"""O registro dos fios da interface: só a biblioteca padrão, para o `abrir.py` o alcançar."""
from __future__ import annotations

import contextlib
import threading
import weakref

_SOLTOS: weakref.WeakSet[threading.Thread] = weakref.WeakSet()


def registrar(fio: threading.Thread) -> threading.Thread:
    """Anota o fio, ainda por nascer, e o devolve."""
    with contextlib.suppress(TypeError):
        _SOLTOS.add(fio)
    return fio


def vivos() -> list[threading.Thread]:
    """Os fios registrados que ainda correm."""
    return [fio for fio in list(_SOLTOS) if getattr(fio, "is_alive", lambda: False)()]
