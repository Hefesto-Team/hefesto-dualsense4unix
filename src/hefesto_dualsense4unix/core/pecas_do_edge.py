from __future__ import annotations

from typing import Any

from hefesto_dualsense4unix.core.evdev_reader import BOTOES_DO_EDGE
from hefesto_dualsense4unix.core.volta_do_leitor import apertados_desde_a_leitura
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)


def do_controle(handle: Any, *, colher: bool = True) -> frozenset[str]:
    if getattr(handle, "is_edge", False) is not True:
        return frozenset()
    if colher:
        return apertados_desde_a_leitura(handle, BOTOES_DO_EDGE)
    estado = getattr(handle, "state", None)
    return frozenset(n for c, n in BOTOES_DO_EDGE.items() if getattr(estado, c, None) is True)


def de(controle: Any, uniq: str, *, colher: bool) -> frozenset[str]:
    ler = getattr(controle, "botoes_do_edge", None)
    if not callable(ler):
        return frozenset()
    try:
        return frozenset(ler(uniq, colher=colher))
    except Exception as exc:
        logger.debug("botoes_do_edge_sem_leitura", err=str(exc))
        return frozenset()


def juntar_ao_estado(entrada: dict[str, Any], controle: Any, uniq: str | None) -> None:
    lidas = entrada.get("inputs")
    if entrada.get("edge") is not True or uniq is None or not isinstance(lidas, dict):
        return
    na_mao = de(controle, uniq, colher=False)
    if na_mao:
        entrada["inputs"] = {**lidas, "buttons": sorted(na_mao | set(lidas.get("buttons") or ()))}


__all__ = ["de", "do_controle", "juntar_ao_estado"]
