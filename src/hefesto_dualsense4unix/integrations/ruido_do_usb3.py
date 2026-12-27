from __future__ import annotations

import contextlib
import math
import os
import threading
import time
from collections.abc import Callable

from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.integrations.conexao_zumbi import adaptadores_na_mesa
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

RAIZES = ("/sys/bus/usb/devices", "/sys/class/bluetooth")

Retrato = frozenset[tuple[str, int]]

SEM_ENDERECO_RELE_EM_S = 10.0


def ler_os_ruidosos() -> tuple[frozenset[str], bool]:
    from hefesto_dualsense4unix.integrations.censo_do_barramento import ler_o_barramento
    from hefesto_dualsense4unix.integrations.entradas_do_gabinete import listar_entradas
    from hefesto_dualsense4unix.integrations.mesa_de_radio import adaptadores_bluetooth
    from hefesto_dualsense4unix.integrations.ordens_da_mesa import (
        Leitura,
        radios_largos_por_adaptador,
    )

    pares = radios_largos_por_adaptador(
        Leitura(censo=ler_o_barramento(), entradas=listar_entradas()))
    nos = {adaptador.no for _largo, adaptador in pares}
    if not nos:
        return frozenset(), True
    na_mesa = adaptadores_na_mesa()
    enderecos = {norm_mac(na_mesa.get(a.interface, "")) for a in adaptadores_bluetooth()
                 if a.no in nos}
    completo = len(enderecos) == len(nos) and None not in enderecos
    return frozenset(e for e in enderecos if e), completo


def retrato_do_barramento() -> Retrato:
    visto: set[tuple[str, int]] = set()
    for raiz in RAIZES:
        with contextlib.suppress(OSError), os.scandir(raiz) as entradas:
            visto.update((e.path, e.inode()) for e in entradas)
    return frozenset(visto)


class RuidoDoUsb3:
    def __init__(
        self,
        ler: Callable[[], tuple[frozenset[str], bool]] = ler_os_ruidosos,
        retrato: Callable[[], Retrato] = retrato_do_barramento,
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ler, self._retrato, self._relogio = ler, retrato, relogio
        self._trava = threading.Lock()
        self._visto: Retrato | None = None
        self._vale_ate = 0.0
        self._ruidosos: frozenset[str] = frozenset()

    def adaptadores(self, *, esperar: bool = True) -> frozenset[str]:
        agora = self._retrato()
        if self._vale(agora):
            return self._ruidosos
        if esperar:
            return self._reler(agora)
        if not self._trava.locked():
            threading.Thread(
                target=self._reler, args=(agora,), name="hefesto-ruido-usb3", daemon=True
            ).start()
        return self._ruidosos

    def _vale(self, agora: Retrato) -> bool:
        return agora == self._visto and self._relogio() < self._vale_ate

    def _reler(self, agora: Retrato) -> frozenset[str]:
        with self._trava:
            if self._vale(agora):
                return self._ruidosos
            try:
                lidos, completo = self._ler()
            except Exception:
                logger.warning("ruido_do_usb3_nao_leu", exc_info=True)
                return self._ruidosos
            if lidos != self._ruidosos:
                logger.info("adaptadores_ao_lado_de_usb3", quantos=len(lidos))
            self._ruidosos, self._visto = lidos, agora
            self._vale_ate = (
                math.inf if completo else self._relogio() + SEM_ENDERECO_RELE_EM_S)
            return lidos


RUIDO = RuidoDoUsb3()


__all__ = ["RUIDO", "RuidoDoUsb3", "ler_os_ruidosos", "retrato_do_barramento"]
