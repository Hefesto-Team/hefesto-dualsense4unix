from __future__ import annotations

import asyncio
import contextlib
from typing import TYPE_CHECKING, Any

from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:  # pragma: no cover
    from hefesto_dualsense4unix.daemon.protocols import DaemonProtocol

logger = get_logger(__name__)


def _bordas(backend: Any) -> dict[str, tuple[Any, ...]]:
    ler = getattr(backend, "bordas_do_mic", None)
    if not callable(ler):
        return {}
    try:
        valor = ler()
    except Exception as exc:  # pragma: no cover
        logger.warning("mic_da_mesa_leitura_falhou", err=str(exc))
        return {}
    return valor if isinstance(valor, dict) else {}


async def mic_da_mesa_loop(daemon: DaemonProtocol) -> None:
    from hefesto_dualsense4unix.core.events import EventTopic
    from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import _acordar_com

    laco = asyncio.get_running_loop()
    relogio = laco.time
    sino = asyncio.Event()

    def _tocar() -> None:
        with contextlib.suppress(RuntimeError):
            laco.call_soon_threadsafe(sino.set)

    visto: dict[str, int] = {}
    ultimo_por_uniq: dict[str, float] = {}
    nasceu_em = relogio()
    repiques = 0
    ouvido: Any = None
    desfazer: Any = None
    inscrever = getattr(daemon.bus, "subscribe", None)
    filas = [
        (topico, inscrever(topico))
        for topico in (EventTopic.CONTROLLER_CONNECTED, EventTopic.CONTROLLER_DISCONNECTED)
        if callable(inscrever)
    ]
    for _topico, fila in filas:
        _acordar_com(fila, sino.set)
    try:
        while not daemon._is_stopping():
            for _topico, fila in filas:
                while not fila.empty():
                    fila.get_nowait()
            backend = getattr(daemon, "controller", None)
            if backend is not ouvido:
                if callable(desfazer):
                    desfazer()
                ouvir = getattr(backend, "ouvir_o_mic", None)
                desfazer = ouvir(_tocar) if callable(ouvir) else None
                ouvido = backend
            if backend is not None:
                repiques = await _uma_leitura(
                    daemon, backend, relogio(), nasceu_em, visto, ultimo_por_uniq, repiques
                )
            await sino.wait()
            sino.clear()
    finally:
        if callable(desfazer):
            desfazer()
        for topico, fila in filas:
            daemon.bus.unsubscribe(topico, fila)


async def _uma_leitura(
    daemon: DaemonProtocol,
    backend: Any,
    agora: float,
    nasceu_em: float,
    visto: dict[str, int],
    ultimo_por_uniq: dict[str, float],
    repiques: int,
) -> int:
    from hefesto_dualsense4unix.daemon.lifecycle import INPUT_GRACE_SEC
    from hefesto_dualsense4unix.daemon.subsystems.hotkey import MIC_SOSSEGO_S

    atual = await asyncio.to_thread(_bordas, backend)
    for uniq in list(visto):
        if uniq not in atual:
            visto.pop(uniq, None)
            ultimo_por_uniq.pop(uniq, None)
    for uniq, borda in atual.items():
        seq, mudo, quando = borda[:3]
        em_voo = bool(borda[3]) if len(borda) > 3 else False
        anterior = visto.get(uniq)
        visto[uniq] = seq
        if anterior is None or seq == anterior:
            continue
        if (agora - nasceu_em) < INPUT_GRACE_SEC:
            logger.debug("mic_da_mesa_carencia", uniq=uniq)
            continue
        desde = agora - ultimo_por_uniq.get(uniq, float("-inf"))
        if desde < MIC_SOSSEGO_S:
            repiques += 1
            logger.debug(
                "mic_da_mesa_repique_engolido", uniq=uniq, desde_s=round(desde, 3)
            )
            continue
        ultimo_por_uniq[uniq] = agora
        logger.info(
            "mic_da_mesa_borda",
            uniq=uniq,
            mudo=mudo,
            seq=seq,
            repiques_engolidos=repiques,
        )
        repiques = 0
        daemon.bus.publish(
            _TOPICO,
            {"uniq": uniq, "mudo": mudo, "seq": seq, "em": quando, "em_voo": em_voo},
        )
    return repiques


def start_mic_da_mesa(daemon: DaemonProtocol) -> None:
    task = asyncio.create_task(mic_da_mesa_loop(daemon), name="mic_da_mesa_loop")
    daemon._tasks.append(task)
    logger.info("mic_da_mesa_iniciado")


def _topico() -> str:
    from hefesto_dualsense4unix.core.events import EventTopic

    return str(EventTopic.MIC_DA_MESA)


_TOPICO = _topico()


__all__ = ["mic_da_mesa_loop", "start_mic_da_mesa"]
