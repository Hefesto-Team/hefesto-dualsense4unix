from __future__ import annotations

import os
import re
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass

from hefesto_dualsense4unix.integrations import bluez_dbus
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

REENUMERA_EM_S = 10.0
DEBOUNCE_S = 5.0
ESPERA_DO_DIARIO_S = 4.0
QUEDAS_QUE_SOFREM = 3
JANELA_S = 24 * 3600.0
MINUTOS_EM_HORAS = 60

COMANDO = ["journalctl", "-k", "-b", "-o", "short-monotonic", "--no-pager"]

_TEMPO = re.compile(r"^\[\s*(?P<t>\d+(?:\.\d+)?)\]")
_NASCEU = re.compile(
    r"usb (?P<no>\d+-[\d.]+): New USB device found, "
    r"idVendor=(?P<vid>[0-9a-fA-F]{4}), idProduct=(?P<pid>[0-9a-fA-F]{4})"
)
_SUMIU = re.compile(r"usb (?P<no>\d+-[\d.]+): USB disconnect")


@dataclass(frozen=True)
class Quedas:
    n: int
    ultima_min: int


def quedas_do_diario(texto: str, agora_s: float) -> dict[str, Quedas]:
    moradores: dict[str, str] = {}
    sumiu_em: dict[str, float] = {}
    quedas: dict[str, list[float]] = {}
    for linha in texto.splitlines():
        marca = _TEMPO.match(linha)
        if not marca:
            continue
        quando = float(marca.group("t"))
        achou = _NASCEU.search(linha)
        if achou:
            chave = f"usb:{achou.group('vid').lower()}:{achou.group('pid').lower()}"
            moradores[achou.group("no")] = chave
            partiu = sumiu_em.pop(chave, None)
            if partiu is not None and quando - partiu <= REENUMERA_EM_S:
                lista = quedas.setdefault(chave, [])
                if not lista or partiu - lista[-1] >= DEBOUNCE_S:
                    lista.append(partiu)
            continue
        foi = _SUMIU.search(linha)
        if foi:
            chave = moradores.pop(foi.group("no"), "")
            if chave:
                sumiu_em[chave] = quando
    saida: dict[str, Quedas] = {}
    for chave, lista in quedas.items():
        recentes = [partiu for partiu in lista if agora_s - partiu <= JANELA_S]
        if recentes:
            saida[chave] = Quedas(
                n=len(recentes), ultima_min=max(1, round((agora_s - recentes[-1]) / 60)))
    return saida


def ler_as_quedas(
    executor: Callable[[list[str]], str | None] | None = None,
    agora: Callable[[], float] = time.monotonic,
) -> dict[str, Quedas] | None:
    if executor is not None:
        texto = executor(list(COMANDO))
    elif bluez_dbus.a_suite_esta_rodando():
        return None
    else:
        ambiente = dict(os.environ)
        ambiente["LC_ALL"] = "C"
        try:
            feito = subprocess.run(
                COMANDO, capture_output=True, text=True, timeout=ESPERA_DO_DIARIO_S,
                check=False, env=ambiente,
            )
        except (OSError, subprocess.SubprocessError) as erro:
            logger.debug("diario_do_kernel_nao_lido", erro=type(erro).__name__)
            return None
        texto = feito.stdout if feito.returncode == 0 else None
    if not texto:
        return None
    return quedas_do_diario(texto, agora())


def em_palavras(q: Quedas) -> str:
    ultima = (f"{round(q.ultima_min / 60)} h" if q.ultima_min >= MINUTOS_EM_HORAS
              else f"{q.ultima_min} min")
    return f"caiu {q.n}× em {round(JANELA_S / 3600)} h · última há {ultima}"  # noqa: RUF001


def nivel(q: Quedas) -> str:
    return "sofrendo" if q.n >= QUEDAS_QUE_SOFREM else "apertada"


__all__ = [
    "COMANDO",
    "DEBOUNCE_S",
    "JANELA_S",
    "QUEDAS_QUE_SOFREM",
    "REENUMERA_EM_S",
    "Quedas",
    "em_palavras",
    "ler_as_quedas",
    "nivel",
    "quedas_do_diario",
]
