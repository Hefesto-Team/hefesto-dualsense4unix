"""Subsystem DSU: a tabela de slots que o servidor (``daemon/servidor_dsu.py``) lê.

A tabela se monta no laço (o ``resolve_player_numbers`` e o ``_garantir_sensor_hub`` não são
seguros fora dele) e só enquanto um emulador pede: quando um controle entra ou sai e, de rede, a
cada ``INTERVALO_DA_TABELA_S`` (O-DSU-SEM-CLIENTE-DORME-01). Slot é o número que o jogo vê menos
um; controle sem número não tem slot, e o MAC que o emulador vê é o do vpad (``vpad_mac``).
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any, Final

from hefesto_dualsense4unix.core.events import EventTopic
from hefesto_dualsense4unix.core.jogadores_na_mesa import JOGADORES_NA_MESA
from hefesto_dualsense4unix.daemon.servidor_dsu import (
    PEDIDO_SEM_CLIENTE,
    PRAZO_DA_INSCRICAO_S,
    PRIMEIRO_CLIENTE,
    ULTIMO_CLIENTE,
    ServidorDsu,
    SlotDsu,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:
    from hefesto_dualsense4unix.daemon.protocols import DaemonProtocol

logger = get_logger(__name__)

INTERVALO_DA_TABELA_S: Final = 1.0
_TOPICOS_DA_MESA: Final = (EventTopic.CONTROLLER_CONNECTED, EventTopic.CONTROLLER_DISCONNECTED)
SLOTS: Final = JOGADORES_NA_MESA


def montar_a_tabela(
    daemon: Any, entradas: Sequence[Mapping[str, object]] | None = None
) -> dict[int, SlotDsu]:
    """Slot (0..3) -> controle, pelos números que o jogo vê. Roda no laço.

    Co-op desligado: o ``resolve_player_numbers`` devolve 1 para todos, e o slot
    0 fica com o primário; os outros ficam sem slot. Com o modo acessível valendo,
    nenhum controle tem slot: o toque e o movimento não vão ao emulador
    (D-0312-O-MODO-ACESSIVEL-CALA-O-CONTROLE-PARA-O-JOGO).
    """
    from hefesto_dualsense4unix.core.acessivel import ACESSIVEL
    from hefesto_dualsense4unix.daemon.subsystems.coop import resolve_player_numbers
    from hefesto_dualsense4unix.integrations.uhid_gamepad import vpad_mac

    if ACESSIVEL.vale() is not None:
        return {}
    if entradas is None:
        descrever = getattr(daemon.controller, "describe_controllers", None)
        entradas = descrever() if callable(descrever) else []
    numeros = resolve_player_numbers(daemon, entradas)
    tabela: dict[int, SlotDsu] = {}
    for entrada, numero in zip(entradas, numeros, strict=False):
        uniq = entrada.get("uniq")
        if not entrada.get("connected") or not isinstance(uniq, str) or not uniq:
            continue
        if numero is None or not 1 <= numero <= SLOTS:
            continue
        slot = numero - 1
        if slot in tabela and not entrada.get("is_primary"):
            continue
        transporte = entrada.get("transport")
        tabela[slot] = SlotDsu(
            uniq=uniq,
            mac=vpad_mac(uniq, numero),
            transport=transporte if isinstance(transporte, str) else None,
        )
    return tabela


def hub_do_laco(daemon: Any) -> Any:
    """O ``SensorHub`` da sessão (o mesmo do IPC), ou o hub ausente."""
    from hefesto_dualsense4unix.daemon.lifecycle import HUB_AUSENTE

    garantir = getattr(daemon, "_garantir_sensor_hub", None)
    if not callable(garantir):
        return HUB_AUSENTE
    return garantir()


def _publicar_uma_vez(daemon: Any, servidor: ServidorDsu) -> None:
    try:
        servidor.publicar(montar_a_tabela(daemon), hub_do_laco(daemon))
    except Exception as exc:
        logger.debug("dsu_tabela_falhou", err=str(exc))


class TabelaDoDsu:
    """A tarefa da tabela, viva só com emulador: um cliente inscrito ou um pedido sem cliente há
    menos de ``PRAZO_DA_INSCRICAO_S``. ``ouvir`` recebe o aviso do servidor, no laço."""

    def __init__(self, daemon: Any) -> None:
        self._daemon = daemon
        self.servidor: ServidorDsu | None = None
        self._com_cliente = False
        self._pedido_ate = float("-inf")
        self._acordar = asyncio.Event()
        self._tarefa: asyncio.Task[None] | None = None
        self._fechada = False

    @property
    def viva(self) -> bool:
        return self._tarefa is not None and not self._tarefa.done()

    def ouvir(self, o_que: str) -> None:
        if self._fechada:
            return
        if o_que == PRIMEIRO_CLIENTE:
            self._com_cliente = True
        elif o_que == ULTIMO_CLIENTE:
            self._com_cliente = False
        elif o_que == PEDIDO_SEM_CLIENTE:
            self._pedido_ate = asyncio.get_running_loop().time() + PRAZO_DA_INSCRICAO_S
        self._acordar.set()
        if self._quer() and not self.viva:
            self._tarefa = asyncio.get_running_loop().create_task(self._manter(), name="dsu_tabela")

    def _quer(self) -> bool:
        return not self._fechada and (
            self._com_cliente or asyncio.get_running_loop().time() < self._pedido_ate
        )

    async def _manter(self) -> None:
        bus = getattr(self._daemon, "bus", None)
        filas = [(t, bus.subscribe(t)) for t in _TOPICOS_DA_MESA] if bus is not None else []
        try:
            while self._quer() and self.servidor is not None:
                self._acordar.clear()
                _publicar_uma_vez(self._daemon, self.servidor)
                esperas = {asyncio.ensure_future(self._acordar.wait())}
                esperas |= {asyncio.ensure_future(fila.get()) for _t, fila in filas}
                try:
                    await asyncio.wait(
                        esperas, timeout=INTERVALO_DA_TABELA_S, return_when=asyncio.FIRST_COMPLETED
                    )
                finally:
                    for espera in esperas:
                        espera.cancel()
        finally:
            for topico, fila in filas:
                if bus is not None:
                    bus.unsubscribe(topico, fila)

    async def fechar(self) -> None:
        self._fechada = True
        tarefa, self._tarefa = self._tarefa, None
        if tarefa is None:
            return
        tarefa.cancel()
        try:
            with contextlib.suppress(asyncio.CancelledError):
                await tarefa
        except Exception as exc:
            logger.debug("dsu_tarefa_da_tabela_falhou", err=str(exc))


def _porta_ocupada(porta: int, exc: OSError) -> OSError:
    return OSError(
        f"a porta UDP {porta} do servidor DSU já tem dono ({exc.strerror}); "
        'troque-a em "servidor_dsu" do maquina.json, ou veja quem a usa com '
        f"`ss -ulpn 'sport = :{porta}'`"
    )


async def start_dsu(daemon: DaemonProtocol) -> None:
    """Abre a porta, publica a tabela uma vez e deixa a tarefa da tabela à espera do emulador. Porta
    ocupada levanta ``OSError``."""
    porta = int(daemon.config.dsu_port)
    laco = asyncio.get_running_loop()
    tabela = TabelaDoDsu(daemon)

    def avisar(o_que: str) -> None:
        with contextlib.suppress(RuntimeError):
            laco.call_soon_threadsafe(tabela.ouvir, o_que)

    servidor = ServidorDsu(porta=porta, store=daemon.store, avisar=avisar)
    try:
        servidor.iniciar()
    except OSError as exc:
        raise _porta_ocupada(porta, exc) from exc
    tabela.servidor = servidor
    _publicar_uma_vez(daemon, servidor)
    daemon._servidor_dsu = servidor
    daemon._tarefa_dsu = tabela


async def stop_dsu(daemon: DaemonProtocol) -> None:
    """Para a tarefa da tabela e o servidor (com o pacote neutro). Idempotente."""
    tabela, daemon._tarefa_dsu = getattr(daemon, "_tarefa_dsu", None), None
    if isinstance(tabela, TabelaDoDsu):
        await tabela.fechar()
    servidor, daemon._servidor_dsu = daemon._servidor_dsu, None
    if servidor is not None:
        try:
            await asyncio.to_thread(servidor.parar)
        except Exception as exc:
            logger.warning("dsu_parar_falhou", err=str(exc))


__all__ = [
    "TabelaDoDsu",
    "hub_do_laco",
    "montar_a_tabela",
    "start_dsu",
    "stop_dsu",
]
