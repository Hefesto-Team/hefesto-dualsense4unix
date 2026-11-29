"""O registro dos fios da interface: o único lugar que sabe quais correm.

Só a biblioteca padrão, para quem nasce antes da janela (o diário de `abrir.py`) alcançá-lo
sem importar as abas. `pacotes/fios.py` solta por ele, e os fios com o endereço no nome
(`mesa_viva`, `a05_vibracao`) e o diário registram o `Thread` que montaram.
"""
from __future__ import annotations

import contextlib
import threading
import weakref

_SOLTOS: weakref.WeakSet[threading.Thread] = weakref.WeakSet()


def registrar(fio: threading.Thread) -> threading.Thread:
    """Anota o fio, ainda por nascer, e o devolve para quem vai chamar `start`."""
    with contextlib.suppress(TypeError):
        _SOLTOS.add(fio)
    return fio


def vivos() -> list[threading.Thread]:
    """Os fios registrados que ainda correm."""
    return [fio for fio in list(_SOLTOS) if getattr(fio, "is_alive", lambda: False)()]
