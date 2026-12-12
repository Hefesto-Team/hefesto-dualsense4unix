from __future__ import annotations

import contextlib
from pathlib import Path

from hefesto_dualsense4unix.utils.xdg_paths import runtime_dir

MARCA_DO_PARAR = "servico-parado-pela-aba-sistema"


def marca_do_parar() -> Path:
    return runtime_dir() / MARCA_DO_PARAR


def lembrar_o_parar(parado: bool) -> None:
    marca = marca_do_parar()
    with contextlib.suppress(OSError):
        if parado:
            marca.parent.mkdir(parents=True, exist_ok=True)
            marca.touch()
        else:
            marca.unlink(missing_ok=True)
