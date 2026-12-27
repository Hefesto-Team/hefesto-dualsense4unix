from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any

from pydualsense.enums import ConnectionType

from hefesto_dualsense4unix.core.atraso_da_entrada import ATRASOS
from hefesto_dualsense4unix.core.minutos_com_buraco import MINUTOS
from hefesto_dualsense4unix.core.physical_report_reader import uniq_do_hidraw
from hefesto_dualsense4unix.core.pulso_do_radio import SEM_PULSO, Pulso, pulso_do_radio
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)


BURACO_DA_ENTRADA_PISO_SEC: float = 0.05

BURACO_DA_ENTRADA_JANELA_SEC: float = 60.0


@dataclass
class _BuracoDaEntrada:
    janela_em: float | None = None
    mudo_desde: float | None = None
    voltas: int = 0
    vezes: int = 0
    pior_sec: float = 0.0
    pior_voltas: int = 0
    pior_recebidos: int | None = None
    recebidos_no_comeco: int | None = None
    uniq: str | None = None


def _pulso_do_leitor(leitor: Any, *, com_sinal: bool = False) -> Pulso:
    if getattr(leitor, "conType", None) != ConnectionType.BT:
        return SEM_PULSO
    caminho = getattr(leitor, "_pinned_path", b"") or b""
    return pulso_do_radio(os.fsdecode(caminho), com_sinal=com_sinal)


def _recebidos_no_silencio(conta: Any, pulso: Pulso) -> int | None:
    comeco = getattr(conta, "recebidos_no_comeco", None)
    if comeco is None or pulso.recebidos is None:
        return None
    return int(pulso.recebidos - comeco) & 0xFFFFFFFF


def _anotar_o_atraso(leitor: Any, conta: _BuracoDaEntrada, agora: float) -> None:
    if getattr(leitor, "conType", None) != ConnectionType.BT:
        return
    if conta.uniq is None:
        caminho = getattr(leitor, "_pinned_path", b"") or b""
        conta.uniq = uniq_do_hidraw(os.fsdecode(caminho)) or ""
    if conta.uniq:
        ATRASOS.anotar(conta.uniq, agora)


def _o_buraco_da_volta(leitor: Any, lidos: list[Any]) -> list[Any]:
    conta = getattr(leitor, "_buraco_da_entrada", None)
    if not isinstance(conta, _BuracoDaEntrada):
        conta = leitor._buraco_da_entrada = _BuracoDaEntrada()
    agora = time.monotonic()
    if conta.janela_em is None:
        conta.janela_em = agora
    if not lidos:
        conta.voltas += 1
        if conta.mudo_desde is None:
            conta.mudo_desde = agora
        elif agora - conta.mudo_desde >= BURACO_DA_ENTRADA_PISO_SEC:
            _anotar_o_atraso(leitor, conta, agora)
            if conta.recebidos_no_comeco is None:
                conta.recebidos_no_comeco = _pulso_do_leitor(leitor).recebidos
    elif conta.mudo_desde is not None:
        mudo_por = agora - conta.mudo_desde
        voltas, conta.voltas, conta.mudo_desde = conta.voltas, 0, None
        if mudo_por >= BURACO_DA_ENTRADA_PISO_SEC:
            conta.vezes += 1
            _anotar_o_atraso(leitor, conta, agora)
            if mudo_por > conta.pior_sec:
                conta.pior_sec, conta.pior_voltas = mudo_por, voltas
                conta.pior_recebidos = _recebidos_no_silencio(conta, _pulso_do_leitor(leitor))
        conta.recebidos_no_comeco = None
    if agora - conta.janela_em >= BURACO_DA_ENTRADA_JANELA_SEC:
        _fechar_a_janela_do_buraco(leitor, conta, agora)
    return lidos


def _fechar_a_janela_do_buraco(leitor: Any, conta: _BuracoDaEntrada, agora: float) -> None:
    desde = conta.janela_em if conta.janela_em is not None else agora
    vezes, pior, voltas = conta.vezes, conta.pior_sec, conta.pior_voltas
    recebidos, conta.pior_recebidos = conta.pior_recebidos, None
    conta.janela_em = agora
    conta.vezes = conta.pior_voltas = 0
    conta.pior_sec = 0.0
    if not vezes:
        return
    sinal = _pulso_do_leitor(leitor, com_sinal=True).sinal
    if conta.uniq:
        MINUTOS.anotar(conta.uniq, recebidos=recebidos, sinal=sinal)
    logger.info(
        "entrada_buraco_minuto",
        path=getattr(leitor, "_pinned_path", None),
        transporte="bt" if getattr(leitor, "conType", None) == ConnectionType.BT else "usb",
        vezes=vezes,
        pior_ms=round(pior * 1000),
        voltas_vazias_no_pior=voltas,
        no_adaptador_no_pior=recebidos,
        sinal=sinal,
        janela_s=round(agora - desde),
    )


__all__ = [
    "BURACO_DA_ENTRADA_JANELA_SEC",
    "BURACO_DA_ENTRADA_PISO_SEC",
    "_BuracoDaEntrada",
    "_anotar_o_atraso",
    "_fechar_a_janela_do_buraco",
    "_o_buraco_da_volta",
    "_pulso_do_leitor",
    "_recebidos_no_silencio",
]
