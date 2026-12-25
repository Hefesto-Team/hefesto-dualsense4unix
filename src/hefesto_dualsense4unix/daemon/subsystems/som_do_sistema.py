from __future__ import annotations

import asyncio
import contextlib
import inspect
import math
import time
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from hefesto_dualsense4unix.core.events import tem_assinante
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.prazo import no_prazo

if TYPE_CHECKING:
    from hefesto_dualsense4unix.daemon.protocols import DaemonProtocol

logger = get_logger(__name__)

TOPICO = "sistema.som"

CHAVE = "sistema"

PASSO_S = 0.125

VIGIA_S = 0.5

RELER_A_SAIDA_S = 2.0


def _pelo_retrato(argv: list[str]) -> str | None:
    from hefesto_dualsense4unix.integrations import retrato_do_som

    resposta = retrato_do_som.responder(argv)
    return resposta if isinstance(resposta, str) else None


def _monitor_da_saida(runner: Callable[[list[str]], str | None]) -> str | None:
    from hefesto_dualsense4unix.integrations.alto_falante_bt import (
        monitor_da_saida_padrao,
    )

    return monitor_da_saida_padrao(runner=runner)


def _medidor_da_casa() -> Any:
    from hefesto_dualsense4unix.integrations.nivel_do_microfone import (
        NivelDoMicrofone,
    )

    return NivelDoMicrofone()


def nivel_de(pico: object) -> float:
    if isinstance(pico, bool) or not isinstance(pico, (int, float)):
        return 0.0
    valor = float(pico)
    if not math.isfinite(valor):
        return 0.0
    return min(1.0, max(0.0, abs(valor)))


class SomDoSistema:

    def __init__(
        self,
        bus: Any,
        *,
        novo_medidor: Callable[[], Any] = _medidor_da_casa,
        runner: Callable[[list[str]], str | None] = _pelo_retrato,
        monitor: Callable[[Callable[[list[str]], str | None]], str | None] = _monitor_da_saida,
        agora: Callable[[], float] = time.monotonic,
    ) -> None:
        self._bus = bus
        self._novo_medidor = novo_medidor
        self._runner = runner
        self._monitor = monitor
        self._agora = agora
        self._medidor: Any = None
        self._fonte: str | None = None
        self._seguida: str | None = None
        self._saida_lida_em = float("-inf")

    @property
    def medindo(self) -> bool:
        return self._medidor is not None

    def volta(self) -> float:
        if not tem_assinante(self._bus, TOPICO):
            if self._medidor is not None:
                self.fechar()
                self._publicar(0.0)
            self._saida_lida_em = float("-inf")
            return VIGIA_S
        agora = self._agora()
        if agora - self._saida_lida_em >= RELER_A_SAIDA_S:
            self._saida_lida_em = agora
            try:
                self._fonte = self._monitor(self._runner)
            except Exception as exc:
                logger.debug("som_do_sistema_sem_saida", err=str(exc))
                self._fonte = None
        if self._fonte is None:
            self.fechar()
            self._publicar(0.0)
            return PASSO_S
        if self._medidor is None:
            self._medidor = self._novo_medidor()
            self._seguida = None
        if self._seguida != self._fonte:
            self._medidor.seguir({CHAVE: self._fonte})
            if self._seguida is not None:
                logger.info("som_do_sistema_trocou_a_saida", de=self._seguida, para=self._fonte)
            self._seguida = self._fonte
        self._publicar(nivel_de(self._medidor.picos().get(CHAVE)))
        return PASSO_S

    def fechar(self) -> None:
        medidor, self._medidor, self._seguida = self._medidor, None, None
        if medidor is None:
            return
        try:
            medidor.parar()
        except Exception as exc:  # pragma: no cover
            logger.debug("som_do_sistema_parar_falhou", err=str(exc))

    def _publicar(self, nivel: float) -> None:
        self._bus.publish(TOPICO, {"t": time.monotonic(), "nivel": nivel})


async def _fora_do_laco(daemon: Any, fn: Callable[[], float]) -> float:
    fundo = getattr(daemon, "_run_fundo", None)
    if inspect.iscoroutinefunction(fundo):
        return float(await fundo(fn))
    return await asyncio.to_thread(fn)


async def som_do_sistema_loop(
    daemon: DaemonProtocol, som: SomDoSistema | None = None
) -> None:
    bus = getattr(daemon, "bus", None)
    som = som if som is not None else SomDoSistema(bus)
    laco = asyncio.get_running_loop()
    sino = asyncio.Event()

    def _tocar() -> None:
        with contextlib.suppress(RuntimeError):
            laco.call_soon_threadsafe(sino.set)

    desfazer: Any = None
    mudar = getattr(bus, "ao_mudar_os_assinantes", None)
    if callable(mudar):
        try:
            desfazer = mudar(TOPICO, _tocar)
        except Exception as exc:  # pragma: no cover
            logger.debug("som_do_sistema_sem_aviso", err=str(exc))
    try:
        while not daemon._is_stopping():
            dormir = await _fora_do_laco(daemon, som.volta)
            with contextlib.suppress(TimeoutError, asyncio.TimeoutError):
                await no_prazo(sino.wait(), timeout=dormir)
            sino.clear()
    finally:
        if callable(desfazer):
            desfazer()
        await asyncio.shield(asyncio.to_thread(som.fechar))


def start_som_do_sistema(daemon: DaemonProtocol) -> None:
    task = asyncio.create_task(som_do_sistema_loop(daemon), name="som_do_sistema_loop")
    daemon._tasks.append(task)
    logger.info("som_do_sistema_iniciado")
