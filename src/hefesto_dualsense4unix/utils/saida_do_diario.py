from __future__ import annotations

import contextlib
import os


def escreve_no_diario() -> bool:
    dito = os.environ.get("JOURNAL_STREAM", "")
    for fd in (1, 2):
        with contextlib.suppress(OSError):
            marca = os.fstat(fd)
            if dito == f"{marca.st_dev}:{marca.st_ino}":
                return True
    return False
