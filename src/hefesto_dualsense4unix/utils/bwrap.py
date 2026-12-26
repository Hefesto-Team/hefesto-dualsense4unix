from __future__ import annotations

import functools
import subprocess

from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)


@functools.lru_cache(maxsize=4)
def _ajuda_do_bwrap(bwrap: str) -> str:
    try:
        ajuda = subprocess.run([bwrap, "--help"], capture_output=True, text=True, check=False)
    except OSError as exc:
        logger.info("mods_bwrap_sem_ajuda", bwrap=bwrap, err=str(exc))
        return ""
    return ajuda.stdout + ajuda.stderr


def bwrap_aceita_o_tamanho(bwrap: str) -> bool:
    return "--size BYTES" in _ajuda_do_bwrap(bwrap)


def bwrap_monta_pelo_descritor(bwrap: str) -> bool:
    return "--bind-fd" in _ajuda_do_bwrap(bwrap)
