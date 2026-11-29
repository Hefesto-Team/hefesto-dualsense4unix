"""A saída do processo é o diário do systemd? O dono da pergunta, e o único."""
from __future__ import annotations

import contextlib
import os


def escreve_no_diario() -> bool:
    """A saída é o diário do systemd? O ``JOURNAL_STREAM`` (``dispositivo:inode``) é o do
    ``stdout`` ou do ``stderr`` quando a unidade escreve nele; num terminal, nunca."""
    dito = os.environ.get("JOURNAL_STREAM", "")
    for fd in (1, 2):
        with contextlib.suppress(OSError):
            marca = os.fstat(fd)
            if dito == f"{marca.st_dev}:{marca.st_ino}":
                return True
    return False
