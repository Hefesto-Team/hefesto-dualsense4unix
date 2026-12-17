from __future__ import annotations

import subprocess

from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

__all__ = ["fonte_do_controle"]


def fonte_do_controle(uniq: str, *, saida_pactl: str = "") -> str | None:
    from hefesto_dualsense4unix.integrations import retrato_do_som
    from hefesto_dualsense4unix.integrations.fontes_de_captura import (
        escolher_fonte,
        fontes_dualsense,
    )
    from hefesto_dualsense4unix.integrations.porta_do_som import rodar_o_comando_do_som

    saida = saida_pactl
    lista = ["pactl", "list", "short", "sources"]
    do_retrato = retrato_do_som.responder(lista) if not saida else None
    if do_retrato is not None:
        saida = do_retrato if isinstance(do_retrato, str) else ""
    elif not saida:
        try:
            proc = rodar_o_comando_do_som(lista, prazo=5)
        except (OSError, subprocess.SubprocessError):
            return None
        if proc is None:
            return None
        saida = proc.stdout
    if not saida:
        return None
    return escolher_fonte(fontes_dualsense(saida), str(uniq), [str(uniq)])
