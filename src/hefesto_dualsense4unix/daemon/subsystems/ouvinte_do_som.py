from __future__ import annotations

import asyncio
import contextlib
import shutil
from dataclasses import dataclass
from typing import Any

from hefesto_dualsense4unix.core.events import EventTopic
from hefesto_dualsense4unix.integrations import porta_do_som, retrato_do_som
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

ESPERA_PARA_RELIGAR_S: float = 3.0

TETO_DA_ESPERA_S: float = 60.0

VOLTAS_MORTAS_PARA_AVISAR: int = 2

RAJADA_S: float = 0.05

EVENTOS_QUE_IMPORTAM = ("server", "sink", "source")

_TIPOS_DO_PADRAO = frozenset(
    retrato_do_som.TIPO_DO_EVENTO[e] for e in EVENTOS_QUE_IMPORTAM)


@dataclass(frozen=True)
class SomDoSistema:
    saida: str = ""
    entrada: str = ""
    saida_nome: str = ""
    entrada_nome: str = ""

    def como_dicionario(self) -> dict[str, str]:
        return {"saida": self.saida, "entrada": self.entrada,
                "saida_nome": self.saida_nome, "entrada_nome": self.entrada_nome}


async def ler_o_padrao() -> SomDoSistema:
    return await asyncio.to_thread(_o_padrao_do_retrato)


def _o_padrao_do_retrato() -> SomDoSistema:
    retrato = retrato_do_som.RETRATO
    saida = retrato.padrao("sink") or ""
    entrada = retrato.padrao("source") or ""
    descricoes = retrato.descricoes()
    return SomDoSistema(
        saida=saida, entrada=entrada,
        saida_nome=descricoes.get(saida, ""),
        entrada_nome=descricoes.get(entrada, ""))


def _tipo_da_saida(no: porta_do_som.NoDeSom) -> str:
    nome = no.nome.lower()
    if "hefesto" in nome:
        return "hefesto"
    if nome.startswith("bluez_"):
        return "bluetooth"
    if "hdmi" in nome or "hdmi" in no.propriedades.get("alsa.id", "").lower():
        return "hdmi"
    if nome.startswith("alsa_output.usb-"):
        return "usb"
    return "computador" if nome.startswith("alsa_output.") else "outra"


def _saidas_do_retrato() -> dict[int, tuple[str, str]] | None:
    nos = retrato_do_som.RETRATO.nos("sinks")
    if nos is None:
        return None
    return {no.indice: (no.nome, _tipo_da_saida(no))
            for no in nos if not no.nome.startswith("auto_null")}


def _dizer_quem_sumiu_e_quem_voltou(
    antes: dict[int, tuple[str, str]], agora: dict[int, tuple[str, str]],
    padroes: set[str], eram_padrao: set[str],
) -> None:
    for nome, tipo in (antes[i] for i in antes if i not in agora):
        if nome in padroes:
            eram_padrao.add(nome)
        logger.info("som_saida_sumiu", estimulo="som.saida_some", tipo=tipo,
                    era_padrao=nome in padroes, origem=_origem(tipo))
    for nome, tipo in (agora[i] for i in agora if i not in antes):
        logger.info("som_saida_voltou", estimulo="som.saida_volta", tipo=tipo,
                    era_padrao=nome in eram_padrao, origem=_origem(tipo))
        eram_padrao.discard(nome)


def _origem(tipo: str) -> str:
    return "servico" if tipo == "hefesto" else "fora"


def tipo_do_evento(linha: str) -> str | None:
    partes = linha.split()
    if len(partes) < 4 or partes[0] != "Event":
        return None
    return retrato_do_som.TIPO_DO_EVENTO.get(partes[3])


async def _publicar(daemon: Any, agora: SomDoSistema) -> None:
    bus = getattr(daemon, "bus", None)
    if bus is None:
        return
    publicar = getattr(bus, "publish", None)
    if publicar is None:
        return
    resultado = publicar(EventTopic.SOM_DO_SISTEMA, agora.como_dicionario())
    if asyncio.iscoroutine(resultado):
        await resultado


async def ouvinte_do_som_loop(daemon: Any) -> None:
    sem_pactl = False
    mortas = 0
    sem_servidor = False
    try:
        while True:
            if await asyncio.to_thread(shutil.which, "pactl") is None:
                if not sem_pactl:
                    sem_pactl = True
                    retrato_do_som.RETRATO.soltar()
                    logger.info("ouvinte_do_som_sem_pactl")
                await asyncio.sleep(ESPERA_PARA_RELIGAR_S)
                continue
            if sem_pactl:
                sem_pactl = False
                logger.info("ouvinte_do_som_achou_o_pactl")
            try:
                viva = await _uma_volta(daemon, voltando=sem_servidor)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning("ouvinte_do_som_caiu", exc_info=True)
                viva = False
            if viva is False:
                mortas += 1
                if mortas >= VOLTAS_MORTAS_PARA_AVISAR and not sem_servidor:
                    sem_servidor = True
                    logger.warning("ouvinte_do_som_sem_servidor")
            else:
                mortas = 0
                sem_servidor = False
            await asyncio.sleep(min(
                TETO_DA_ESPERA_S,
                ESPERA_PARA_RELIGAR_S * 2 ** max(0, mortas - 1)))
    finally:
        retrato_do_som.RETRATO.soltar()


async def _carregar_o_retrato(retrato: retrato_do_som.RetratoDoSom) -> bool:
    completo = await asyncio.to_thread(retrato.carregar)
    if completo or retrato.algum_em_dia():
        retrato.assumir(asyncio.get_running_loop())
        return True
    return False


async def _uma_volta(daemon: Any, *, voltando: bool = False) -> bool:
    retrato = retrato_do_som.RETRATO
    proc = await porta_do_som.abrir_a_escuta_do_som()
    if proc is None:
        return False
    pendentes: set[str] = set()
    tarefas: list[asyncio.Task[None]] = []
    viva = False

    def anunciar(anterior: SomDoSistema) -> None:
        nonlocal viva
        if viva:
            return
        viva = True
        logger.info("ouvinte_do_som_voltou" if voltando else "ouvinte_do_som_ligado",
                    saida=anterior.saida, entrada=anterior.entrada,
                    retrato=retrato.vivo)

    try:
        await _carregar_o_retrato(retrato)
        anterior = await ler_o_padrao()
        saidas = await asyncio.to_thread(_saidas_do_retrato)
        lista_em_dia = True
        padroes, eram_padrao = {anterior.saida}, set[str]()
        _guardar(daemon, anterior)
        _contar_o_aviso(daemon)
        await _publicar(daemon, anterior)
        if retrato.vivo or anterior.saida or anterior.entrada:
            anunciar(anterior)

        async def aplicar() -> None:
            nonlocal anterior, saidas, lista_em_dia
            tipos = set(pendentes)
            pendentes.clear()
            tipos.update(retrato.faltando())
            await asyncio.to_thread(retrato.reler, tipos)
            if not retrato.vivo and retrato.algum_em_dia():
                retrato.assumir(asyncio.get_running_loop())
            if not tipos & _TIPOS_DO_PADRAO:
                return
            _contar_o_aviso(daemon)
            agora = await ler_o_padrao()
            de_pe = await asyncio.to_thread(_saidas_do_retrato)
            lista_em_dia = de_pe is not None
            if de_pe is not None:
                if saidas is not None:
                    _dizer_quem_sumiu_e_quem_voltou(saidas, de_pe, padroes, eram_padrao)
                saidas = de_pe
            padroes.add(agora.saida)
            if agora == anterior:
                return
            anterior = agora
            _guardar(daemon, agora)
            await _publicar(daemon, agora)
            logger.info("som_do_sistema_mudou", saida=agora.saida,
                        entrada=agora.entrada)

        async def descarregar() -> None:
            if lista_em_dia and anterior.saida:
                padroes.intersection_update({anterior.saida})
            if "server" not in pendentes:
                await asyncio.sleep(RAJADA_S)
            while pendentes:
                await aplicar()
                await asyncio.sleep(RAJADA_S)

        async def insistir() -> None:
            while not retrato.completo():
                await asyncio.sleep(ESPERA_PARA_RELIGAR_S)
                pendentes.update(retrato.faltando())
                await aplicar()

        if not retrato.completo():
            tarefas.append(asyncio.create_task(insistir()))
        vez: asyncio.Task[None] | None = None
        assert proc.stdout is not None
        async for bruto in proc.stdout:
            anunciar(anterior)
            linha = bruto.decode("utf-8", "replace").strip()
            tipo = tipo_do_evento(linha)
            if tipo is None:
                continue
            pendentes.add(tipo)
            retrato.chegou_aviso(tipo, novo=linha.split()[1] == "'new'")
            if vez is None or vez.done():
                _podar(tarefas)
                vez = asyncio.create_task(descarregar())
                tarefas.append(vez)
        for tarefa in tarefas:
            tarefa.cancel()
        await asyncio.gather(*tarefas, return_exceptions=True)
        tarefas.clear()
        if pendentes:
            await aplicar()
        return viva
    finally:
        for tarefa in tarefas:
            tarefa.cancel()
        retrato.perdeu_o_servidor()
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
        with contextlib.suppress(Exception):
            await proc.wait()


def _podar(tarefas: list[asyncio.Task[None]]) -> None:
    vivas: list[asyncio.Task[None]] = []
    for tarefa in tarefas:
        if not tarefa.done():
            vivas.append(tarefa)
        elif not tarefa.cancelled() and tarefa.exception() is not None:
            logger.warning("ouvinte_do_som_rajada_caiu", err=str(tarefa.exception()))
    tarefas[:] = vivas


def _contar_o_aviso(daemon: Any) -> None:
    avisos = getattr(daemon, "avisos_do_som", 0)
    try:
        daemon.avisos_do_som = (avisos if isinstance(avisos, int) else 0) + 1
    except (AttributeError, TypeError) as exc:
        logger.debug("ouvinte_do_som_sem_contagem", err=str(exc))


def _guardar(daemon: Any, agora: SomDoSistema) -> None:
    with contextlib.suppress(Exception):
        daemon.som_do_sistema = agora


def som_do_sistema_payload(daemon: Any) -> dict[str, Any]:
    guardado = getattr(daemon, "som_do_sistema", None)
    if not isinstance(guardado, SomDoSistema):
        return dict(SomDoSistema().como_dicionario())
    bloco: dict[str, Any] = dict(guardado.como_dicionario())
    avisos = getattr(daemon, "avisos_do_som", None)
    if isinstance(avisos, int) and not isinstance(avisos, bool):
        bloco["avisos"] = avisos
    return bloco


def start_ouvinte_do_som(daemon: Any) -> None:
    tarefa = asyncio.create_task(ouvinte_do_som_loop(daemon),
                                 name="ouvinte_do_som_loop")
    daemon._tasks.append(tarefa)
    logger.info("ouvinte_do_som_iniciado")


__all__ = [
    "ESPERA_PARA_RELIGAR_S",
    "EVENTOS_QUE_IMPORTAM",
    "RAJADA_S",
    "TETO_DA_ESPERA_S",
    "VOLTAS_MORTAS_PARA_AVISAR",
    "SomDoSistema",
    "ler_o_padrao",
    "ouvinte_do_som_loop",
    "som_do_sistema_payload",
    "start_ouvinte_do_som",
    "tipo_do_evento",
]
