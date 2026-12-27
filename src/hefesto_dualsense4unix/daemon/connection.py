from __future__ import annotations

import asyncio
import contextlib
import os
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any

from hefesto_dualsense4unix.core import escritor_cru as _escritor_cru
from hefesto_dualsense4unix.core import o_dono_do_evento as _ode
from hefesto_dualsense4unix.core import relogio_da_conexao as _relogio
from hefesto_dualsense4unix.core.escritor_cru import (
    PASSO_DA_VIGIA_S,
    PassoDaVigia,
    SentinelaDeEscritorCru,
    Veredito,
    VigiaDoSequestro,
    firma_do_no,
)
from hefesto_dualsense4unix.core.evdev_reader import InputDirWatch
from hefesto_dualsense4unix.core.events import EventTopic
from hefesto_dualsense4unix.core.formas_do_endereco import mascarar as mascarar_pelo_dono
from hefesto_dualsense4unix.core.formas_do_endereco import mascarar_endereco
from hefesto_dualsense4unix.core.gatilho_fim_de_sequencia import (
    RegistroDeGatilhos,
    Tarefa,
)
from hefesto_dualsense4unix.core.lightbar_gatilho import (
    ATRASO_APOS_A_ULTIMA_CONEXAO_S,
)
from hefesto_dualsense4unix.core.lightbar_gatilho import (
    NOME_DO_GATILHO as NOME_DO_GATILHO_DA_LIGHTBAR,
)
from hefesto_dualsense4unix.daemon import battery_journal as _diario_da_bateria
from hefesto_dualsense4unix.daemon.battery_journal import registrar_queda_da_bateria
from hefesto_dualsense4unix.daemon.protocols import DaemonProtocol
from hefesto_dualsense4unix.daemon.subsystems.vigia_do_laco import rodar_no_fundo
from hefesto_dualsense4unix.integrations.sinal_da_barra import (
    CONFIANCA_NAO_SEI,
    CartorioDoNascimento,
    Instancia,
    Leitura,
    endereco_normalizado,
    instancias_dualsense,
    mascarar,
    veredito_do_nascimento,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.prazo import no_prazo

logger = get_logger(__name__)


RECONNECT_PROBE_INTERVAL_SEC: float = 5.0

RECONNECT_ONLINE_CHECK_INTERVAL_SEC: float = 30.0

TETO_DA_VOLTA_PELO_EVENTO_SEC: float = 300.0

RECONNECT_HOTPLUG_POLL_INTERVAL_SEC: float = 2.0

PASSO_ENQUANTO_O_GATILHO_ESTA_ARMADO_SEC: float = 0.25

PASSO_ENQUANTO_UM_CONTROLE_TROCA_DE_TRANSPORTE_SEC: float = 0.5

PASSO_ENQUANTO_UMA_ABERTURA_FALTA_SEC: float = 0.25

ACOMODAR_O_EVENTO_SEC: float = 0.05

VOLTA_DEMORADA_SEC: float = 1.0


_QUEM_PEDE_A_VOLTA = frozenset({"abertura", "troca", "queda"})


class SinoDaVolta:
    def __init__(self, laco: asyncio.AbstractEventLoop) -> None:
        self._laco = laco
        self._evento = asyncio.Event()
        self.pelo = ""
        self.pede_a_volta = False

    def tocar(self, pelo: str = "") -> None:
        self.pelo = pelo
        self.pede_a_volta = self.pede_a_volta or pelo in _QUEM_PEDE_A_VOLTA
        with contextlib.suppress(RuntimeError):
            self._laco.call_soon_threadsafe(self._evento.set)

    def limpar(self) -> None:
        self._evento.clear()

    async def esperar(self, parar: asyncio.Event | None, prazo: float) -> bool:
        esperas = {asyncio.ensure_future(self._evento.wait())}
        if parar is not None:
            esperas.add(asyncio.ensure_future(parar.wait()))
        try:
            await asyncio.wait(esperas, timeout=prazo, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for espera in esperas:
                espera.cancel()
        return self._evento.is_set()


def acordar_a_volta(daemon: Any, pelo: str = "") -> None:
    sino = getattr(daemon, "_sino_da_volta", None)
    if isinstance(sino, SinoDaVolta):
        sino.tocar(pelo)


def _armar_o_sino(daemon: DaemonProtocol) -> Callable[[], None]:
    laco = asyncio.get_running_loop()
    sino = SinoDaVolta(laco)
    desfazer: list[Callable[[], object]] = []
    setattr(daemon, "_sino_da_volta", sino)  # noqa: B010
    dono = _ode.dono_armado()
    if dono is not None and dono.descritor >= 0:
        fd = dono.descritor
        desfazer.append(dono.ouvir(lambda: sino.tocar("inotify")))
        with contextlib.suppress(OSError, ValueError, NotImplementedError):
            laco.add_reader(fd, dono.drenar)
            desfazer.append(lambda: laco.remove_reader(fd))
    ouvir = getattr(getattr(daemon, "controller", None), "ouvir_as_aberturas", None)
    if callable(ouvir):
        ouvir(lambda: sino.tocar("abertura"))
        desfazer.append(lambda: ouvir(None))
    ouvir_as_quedas = getattr(getattr(daemon, "controller", None), "ouvir_as_quedas", None)
    if callable(ouvir_as_quedas):
        ouvir_as_quedas(lambda: sino.tocar("queda"))
        desfazer.append(lambda: ouvir_as_quedas(None))

    def _desfazer() -> None:
        for passo in reversed(desfazer):
            try:
                passo()
            except Exception as exc:
                logger.debug("sino_da_volta_nao_desarmou", err=str(exc))
        setattr(daemon, "_sino_da_volta", None)  # noqa: B010

    return _desfazer


async def reapply_speaker_after_connect(
    daemon: DaemonProtocol, *, uniq: str | None = None
) -> None:
    from functools import partial

    from hefesto_dualsense4unix.profiles.manager import ProfileManager, pontes_do_som_do_daemon

    applier = getattr(daemon, "apply_profile_speaker", None)
    store = getattr(daemon, "store", None)
    if applier is None or store is None:
        return
    manager = ProfileManager(
        controller=daemon.controller,
        store=store,
        speaker_applier=applier,
        som_do_estilo=pontes_do_som_do_daemon(daemon),
    )
    estado = await daemon._run_blocking(partial(manager.reapply_speaker_on_connect, uniq))
    if estado is not None:
        logger.info("speaker_reaplicado_no_connect", estado=estado, uniq=uniq)


async def reapply_mic_after_connect(
    daemon: DaemonProtocol, *, uniq: str | None = None
) -> None:
    from functools import partial

    from hefesto_dualsense4unix.profiles.manager import ProfileManager

    applier = getattr(daemon, "apply_profile_mic", None)
    store = getattr(daemon, "store", None)
    if applier is None or store is None:
        return
    manager = ProfileManager(
        controller=daemon.controller,
        store=store,
        mic_applier=applier,
    )
    estado = await daemon._run_blocking(
        partial(manager.reapply_mic_on_connect, uniq)
    )
    if estado is not None:
        logger.info("mic_reaplicado_no_connect", estado=estado, uniq=uniq)


def nascer_o_microfone_ao_conectar(
    daemon: DaemonProtocol, *, uniq: str | None = None
) -> asyncio.Task[bool] | None:
    from hefesto_dualsense4unix.daemon.subsystems.hotkey import (
        agendar_o_nascimento_do_microfone,
    )

    return agendar_o_nascimento_do_microfone(daemon, uniq=uniq)


def alvos_conectados_de(daemon: DaemonProtocol) -> dict[str, str | None] | None:
    metodo = getattr(getattr(daemon, "controller", None), "alvos_conectados", None)
    if not callable(metodo):
        return None
    try:
        alvos = metodo()
    except Exception as exc:
        logger.debug("alvos_conectados_falhou", err=str(exc), exc_info=True)
        return None
    if not isinstance(alvos, dict):
        return None
    return dict(alvos)


async def reaplicar_som_em_todos_os_alvos(daemon: DaemonProtocol) -> None:
    alvos = alvos_conectados_de(daemon)
    uniqs: list[str | None] = (
        [None] if not alvos else list(dict.fromkeys(alvos.values()))
    )
    await _ate_alguem_chegar(daemon, "som", lambda: _reaplicar_o_som(daemon, uniqs))


async def _reaplicar_o_som(daemon: DaemonProtocol, uniqs: Sequence[str | None]) -> None:
    for uniq in uniqs:
        with contextlib.suppress(Exception):
            await reapply_speaker_after_connect(daemon, uniq=uniq)
        with contextlib.suppress(Exception):
            await reapply_mic_after_connect(daemon, uniq=uniq)
        with contextlib.suppress(Exception):
            nascer_o_microfone_ao_conectar(daemon, uniq=uniq)


async def anunciar_bordas_por_alvo(
    daemon: DaemonProtocol,
    antes: dict[str, str | None],
    agora: dict[str, str | None],
    *,
    troca_de_transporte: bool = False,
) -> None:
    trocando = trocas_de_transporte_pendentes(daemon)
    if not troca_de_transporte:
        _publicar_quem_entrou(daemon, antes, agora)
    for key in [k for k in antes if k not in agora]:
        uniq = antes[key]
        if uniq in trocando:
            logger.info(
                "controle_trocando_de_transporte", uniq=_endereco_mascarado(uniq)
            )
            continue
        if publicar_a_borda(
            daemon, EventTopic.CONTROLLER_DISCONNECTED, {"reason": "alvo_sumiu", "uniq": uniq}, key
        ):
            logger.info("controller_disconnected", reason="alvo_sumiu", uniq=uniq)
    if not troca_de_transporte:
        anunciar_a_chegada(daemon, antes, agora)
    chegaram = [agora[key] for key in agora if key not in antes]
    if chegaram:
        await _ate_alguem_chegar(daemon, "som", lambda: _reaplicar_o_som(daemon, chegaram))


def _quem_entrou(
    daemon: DaemonProtocol, antes: dict[str, str | None], agora: dict[str, str | None]
) -> list[tuple[str, str]]:
    ja_estavam = {u for u in antes.values() if u}
    em_troca = getattr(getattr(daemon, "controller", None), "em_troca_de_transporte", None)
    entraram: list[tuple[str, str]] = []
    for key, uniq in agora.items():
        if key in antes or not uniq or uniq in ja_estavam:
            continue
        try:
            trocando = bool(em_troca(uniq)) if callable(em_troca) else False
        except Exception as exc:
            logger.debug("em_troca_de_transporte_falhou", err=str(exc))
            trocando = False
        if not trocando:
            entraram.append((key, uniq))
    return entraram


def _publicar_quem_entrou(
    daemon: DaemonProtocol, antes: dict[str, str | None], agora: dict[str, str | None]
) -> bool:
    transportes = transportes_dos_alvos_de(daemon) or {}
    entraram: list[tuple[str, str | None]] = [*_quem_entrou(daemon, antes, agora)]
    entraram += [(key, None) for key, uniq in agora.items() if not uniq and key not in antes]
    publicou = False
    for key, uniq in entraram:
        transport = transportes.get(key, "unknown")
        if publicar_a_borda(
            daemon, EventTopic.CONTROLLER_CONNECTED, {"transport": transport, "uniq": uniq}, key
        ):
            logger.info("controller_connected", transport=transport, uniq=_endereco_mascarado(uniq))
            publicou = True
    return publicou


def trocas_de_transporte_pendentes(daemon: DaemonProtocol) -> frozenset[str]:
    pergunta = getattr(getattr(daemon, "controller", None), "trocas_de_transporte_pendentes", None)
    if not callable(pergunta):
        return frozenset()
    try:
        return frozenset(pergunta() or ())
    except Exception as exc:
        logger.debug("trocas_de_transporte_falhou", err=str(exc))
        return frozenset()


def transportes_dos_alvos_de(daemon: DaemonProtocol) -> dict[str, str] | None:
    metodo = getattr(getattr(daemon, "controller", None), "transportes_dos_alvos", None)
    if not callable(metodo):
        return None
    try:
        transportes = metodo()
    except Exception as exc:
        logger.debug("transportes_dos_alvos_falhou", err=str(exc))
        return None
    return dict(transportes) if isinstance(transportes, dict) else None


async def reaplicar_som_de_quem_trocou_de_transporte(
    daemon: DaemonProtocol,
    alvos_antes: dict[str, str | None],
    alvos_agora: dict[str, str | None],
    transportes_antes: dict[str, str],
    transportes_agora: dict[str, str],
) -> int:
    trocaram = {
        key: uniq
        for key, uniq in alvos_agora.items()
        if key in alvos_antes
        and key in transportes_antes
        and key in transportes_agora
        and transportes_antes[key] != transportes_agora[key]
    }
    for key, uniq in trocaram.items():
        logger.info(
            "controle_trocou_de_transporte",
            uniq=_endereco_mascarado(uniq),
            antes=transportes_antes[key],
            agora=transportes_agora[key],
        )
    if trocaram:
        await anunciar_bordas_por_alvo(daemon, {}, trocaram, troca_de_transporte=True)
    return len(trocaram)


def vigia_do_cabo_de(daemon: DaemonProtocol) -> Any:
    from hefesto_dualsense4unix.integrations.o_cabo_em_espera import VigiaDoCabo

    vigia = getattr(daemon, "_vigia_do_cabo_em_espera", None)
    if isinstance(vigia, VigiaDoCabo):
        return vigia
    vigia = VigiaDoCabo()
    with contextlib.suppress(Exception):
        setattr(daemon, "_vigia_do_cabo_em_espera", vigia)  # noqa: B010
    return vigia


def _um_cabo_ficou_sem_driver(daemon: DaemonProtocol) -> bool:
    ctrl = getattr(daemon, "controller", None)
    if not callable(getattr(ctrl, "iniciar_troca_de_transporte", None)):
        return False
    from hefesto_dualsense4unix.integrations import o_cabo_em_espera

    vigia = vigia_do_cabo_de(daemon)
    return any(c.instancia not in vigia.visto_em for c in o_cabo_em_espera.cabos_em_espera())


def _o_barramento_hid_mudou(daemon: DaemonProtocol) -> bool:
    ctrl = getattr(daemon, "controller", None)
    if not callable(getattr(ctrl, "iniciar_troca_de_transporte", None)):
        return False
    from hefesto_dualsense4unix.integrations import o_cabo_em_espera

    watch = getattr(daemon, "_watch_do_barramento_hid", None)
    if not isinstance(watch, InputDirWatch):
        watch = InputDirWatch(root=o_cabo_em_espera.RAIZ_DO_BARRAMENTO_HID)
        watch.poll()
        with contextlib.suppress(Exception):
            setattr(daemon, "_watch_do_barramento_hid", watch)  # noqa: B010
        return False
    if watch.poll():
        logger.debug("barramento_hid_mudou")
        return True
    return bool(vigia_do_cabo_de(daemon).quer_olhar_de_novo(time.monotonic()))


def _a_carga_de(item: Mapping[str, Any]) -> str | None:
    from hefesto_dualsense4unix.integrations import o_cabo_em_espera as oce

    dita = item.get("battery_state")
    if isinstance(dita, str) and dita:
        return dita
    _pct, status = _diario_da_bateria.ler_no_do_kernel(
        str(item["uniq"]), raiz=_diario_da_bateria.RAIZ_POWER_SUPPLY
    )
    return oce.CARGA_PELO_NUCLEO.get(status or "")


def _quem_esta_na_mesa(descrever: Callable[[], Any]) -> tuple[dict[str, str | None], list[str]]:
    mesa = [item for item in descrever() or () if item.get("connected") and item.get("uniq")]
    no_radio = {
        str(item["uniq"]): _a_carga_de(item) for item in mesa if item.get("transport") == "bt"
    }
    return no_radio, [str(item["uniq"]) for item in mesa if item.get("transport") == "usb"]


def _quem_carrega_sem_subir(
    daemon: DaemonProtocol, agora: float
) -> list[tuple[Any, str, str]]:
    ctrl = getattr(daemon, "controller", None)
    iniciar = getattr(ctrl, "iniciar_troca_de_transporte", None)
    descrever = getattr(ctrl, "describe_controllers", None)
    if not callable(iniciar) or not callable(descrever):
        return []
    from hefesto_dualsense4unix.integrations import o_cabo_em_espera as oce

    vigia = vigia_do_cabo_de(daemon)
    try:
        no_radio, _no_cabo = _quem_esta_na_mesa(descrever)
        vigia.observar_a_carga(no_radio, agora)
        if not vigia.carregou_ha_pouco(agora) or _modo_nativo(daemon):
            return []
        if oce.impedimentos_da_troca():
            return []
        falhas = oce.falhas_de_enumeracao(agora)
    except Exception as exc:
        logger.debug("o_cabo_que_nao_subiu_leitura_falhou", err=str(exc))
        return []
    return [
        (None, uniq, falha.porta)
        for uniq, falha in vigia.quem_carrega_sem_subir(falhas, no_radio, agora)
        if iniciar(uniq, motivo="o_cabo_nao_subiu")
    ]


def _quem_passa_para_o_cabo(
    daemon: DaemonProtocol, agora: float
) -> list[tuple[Any, str, str]]:
    ctrl = getattr(daemon, "controller", None)
    iniciar = getattr(ctrl, "iniciar_troca_de_transporte", None)
    descrever = getattr(ctrl, "describe_controllers", None)
    if not callable(iniciar) or not callable(descrever):
        return []
    from hefesto_dualsense4unix.integrations import o_cabo_em_espera as oce

    vigia = vigia_do_cabo_de(daemon)
    try:
        no_radio, no_cabo = _quem_esta_na_mesa(descrever)
        cabos = oce.cabos_em_espera()
    except Exception as exc:
        logger.debug("o_cabo_em_espera_leitura_falhou", err=str(exc))
        return []
    vigia.observar_a_carga(no_radio, agora)
    vigia.observar_quem_esta_no_cabo(no_cabo)
    pendentes = vigia.observar_os_cabos(cabos, agora)
    if not pendentes:
        return []
    if _modo_nativo(daemon):
        for cabo in pendentes:
            vigia.adiar(cabo.instancia, oce.MOTIVO_MODO_NATIVO, agora)
            if vigia.primeira_vez(f"nativo:{cabo.instancia}"):
                logger.info("o_cabo_espera_o_modo_nativo", instancia=cabo.instancia)
        return []
    impedimentos = oce.impedimentos_da_troca()
    if impedimentos:
        for cabo in pendentes:
            vigia.adiar(cabo.instancia, oce.MOTIVO_SEM_A_REGRA, agora)
        if vigia.primeira_vez("impedida"):
            logger.warning("o_cabo_em_espera_impedido", motivos=impedimentos)
        return []
    pedidos: list[tuple[Any, str, str]] = []
    for cabo in pendentes:
        decisao = vigia.decidir(cabo, no_radio=no_radio, agora=agora)
        if decisao.par is None:
            if decisao.desistir:
                vigia.adiar(cabo.instancia, decisao.motivo, agora)
                if vigia.primeira_vez(f"fica:{cabo.instancia}:{decisao.motivo}"):
                    logger.info(
                        "o_cabo_em_espera_fica_no_radio",
                        instancia=cabo.instancia,
                        motivo=decisao.motivo,
                    )
            continue
        vigia.resolver(cabo.instancia)
        if iniciar(decisao.par, motivo="o_cabo_chegou"):
            _relogio.RELOGIO.marcar(decisao.par, _relogio.O_CABO_CHEGOU)
            pedidos.append((cabo, decisao.par, decisao.fonte))
    return pedidos


async def _derrubar_os_radios(
    daemon: DaemonProtocol,
    pedidos: Sequence[tuple[Any, str, str]],
    agora: float,
) -> int:
    from hefesto_dualsense4unix.integrations import o_cabo_em_espera as oce

    async def _derrubar(par: str) -> tuple[bool, str]:
        try:
            return await asyncio.to_thread(oce.derrubar_o_radio, par)
        except Exception as exc:
            return False, str(exc)

    ctrl = getattr(daemon, "controller", None)
    vigia = vigia_do_cabo_de(daemon)
    resultados = await asyncio.gather(*(_derrubar(par) for _cabo, par, _fonte in pedidos))
    passaram = 0
    for (cabo, par, fonte), (feito, motivo) in zip(pedidos, resultados, strict=True):
        if not feito:
            cancelar = getattr(ctrl, "cancelar_troca_de_transporte", None)
            if callable(cancelar):
                with contextlib.suppress(Exception):
                    cancelar(par, motivo="o_radio_nao_caiu")
            tenta_de_novo = cabo is not None and vigia.recusado(cabo.instancia, agora)
            logger.warning(
                "o_cabo_nao_assumiu",
                uniq=oce.mascarar(par),
                instancia=fonte if cabo is None else cabo.instancia,
                motivo=motivo,
                tenta_de_novo=tenta_de_novo,
            )
            continue
        vigia.derrubou(par, agora)
        passaram += 1
        if cabo is None:
            logger.info("o_cabo_nao_subiu_solta_o_radio", uniq=oce.mascarar(par), porta=fonte)
            continue
        _relogio.RELOGIO.marcar(par, _relogio.O_CABO_ASSUME)
        logger.info(
            "o_cabo_assume",
            uniq=oce.mascarar(par),
            instancia=cabo.instancia,
            fonte=fonte,
        )
    return passaram


def _passar_os_cabos_sem_segurar_a_volta(daemon: DaemonProtocol) -> None:
    agora = time.monotonic()
    _derrubar_em_fundo(daemon, _quem_passa_para_o_cabo(daemon, agora), agora)


def _soltar_quem_carrega_sem_subir(daemon: DaemonProtocol) -> None:
    agora = time.monotonic()
    _derrubar_em_fundo(daemon, _quem_carrega_sem_subir(daemon, agora), agora)


def _derrubar_em_fundo(
    daemon: DaemonProtocol, pedidos: Sequence[tuple[Any, str, str]], agora: float
) -> None:
    if not pedidos:
        return
    em_fundo: set[asyncio.Task[int]] = getattr(daemon, "_trocas_em_fundo", None) or set()
    tarefa = asyncio.create_task(_derrubar_os_radios(daemon, pedidos, agora))
    em_fundo.add(tarefa)
    setattr(daemon, "_trocas_em_fundo", em_fundo)  # noqa: B010

    def _terminou(feita: asyncio.Task[int]) -> None:
        em_fundo.discard(feita)
        if not feita.cancelled() and feita.exception() is not None:
            logger.warning("o_cabo_troca_em_fundo_falhou", err=str(feita.exception()))
        acordar_a_volta(daemon, "troca")

    tarefa.add_done_callback(_terminou)


async def _soltar_a_troca_em_fundo(daemon: DaemonProtocol) -> None:
    em_fundo = list(getattr(daemon, "_trocas_em_fundo", None) or ())
    for tarefa in em_fundo:
        tarefa.cancel()
    if em_fundo:
        await asyncio.gather(*em_fundo, return_exceptions=True)


class PortaDaVolta:
    def __init__(self, raiz_dos_nos: str) -> None:
        self._nos = InputDirWatch(root=raiz_dos_nos)
        self._ultima: dict[str, asyncio.Task[None]] = {}
        self._vivas: set[asyncio.Task[None]] = set()
        self._chegou = False

    def comecar_a_volta(self) -> None:
        self._nos.poll()
        self._chegou = False

    def alguem_chegou(self) -> bool:
        self._chegou = (self._nos.poll() and self._nos.nasceu) or self._chegou
        return self._chegou

    async def fazer(self, nome: str, obra: Callable[[], Awaitable[object]]) -> None:
        anterior = self._ultima.get(nome)

        async def _na_vez() -> None:
            if anterior is not None:
                await asyncio.wait({anterior})
            await obra()

        tarefa = self._ultima[nome] = asyncio.create_task(_na_vez())
        self._vivas.add(tarefa)
        tarefa.add_done_callback(self._vivas.discard)
        while not tarefa.done():
            if self.alguem_chegou():
                tarefa.add_done_callback(lambda feita: self._dizer_a_falha(nome, feita))
                return
            await asyncio.wait({tarefa}, timeout=ACOMODAR_O_EVENTO_SEC)
        tarefa.result()

    @staticmethod
    def _dizer_a_falha(nome: str, feita: asyncio.Task[None]) -> None:
        if not feita.cancelled() and feita.exception() is not None:
            logger.warning("obra_da_volta_falhou", obra=nome, err=str(feita.exception()))

    async def fechar(self) -> None:
        vivas = list(self._vivas)
        for tarefa in vivas:
            tarefa.cancel()
        await asyncio.gather(*vivas, return_exceptions=True)


async def _ate_alguem_chegar(
    daemon: DaemonProtocol, nome: str, obra: Callable[[], Awaitable[object]]
) -> None:
    porta = getattr(daemon, "_porta_da_volta", None)
    if isinstance(porta, PortaDaVolta):
        await porta.fazer(nome, obra)
    else:
        await obra()


def _dizer_se_a_volta_demorou(comeco: float, depois_do_connect: float) -> None:
    agora = time.monotonic()
    if agora - comeco >= VOLTA_DEMORADA_SEC:
        logger.info(
            "volta_demorou",
            connect_ms=round((depois_do_connect - comeco) * 1000),
            resto_ms=round((agora - depois_do_connect) * 1000),
        )


def _falta_abrir_alguem(daemon: DaemonProtocol) -> bool:
    pergunta = getattr(getattr(daemon, "controller", None), "falta_abrir_alguem", None)
    if not callable(pergunta):
        return False
    try:
        return pergunta() is True
    except Exception as exc:
        logger.debug("falta_abrir_alguem_falhou", err=str(exc))
        return False


def _avisar_quem_conectou(
    alvos_antes: Mapping[str, str | None],
    alvos_agora: Mapping[str, str | None] | None,
    transportes_antes: Mapping[str, str],
    transportes_agora: Mapping[str, str] | None,
) -> bool:
    agora = alvos_agora or {}
    transportes = transportes_agora or {}
    mudou = set(alvos_antes) != set(agora)
    for key, uniq in agora.items():
        transporte = transportes.get(key, "")
        if key in alvos_antes and transporte == transportes_antes.get(key, transporte):
            continue
        mudou = True
        _relogio.RELOGIO.marcar(uniq, _relogio.CONECTADO, transporte=transporte)
    return mudou


def avisar_que_a_mesa_mudou(daemon: DaemonProtocol) -> None:
    from hefesto_dualsense4unix.core.physical_report_reader import acordar_quem_recua

    acordar_quem_recua()
    for nome, metodo in (
        ("_alto_falante_subsystem", "_acordar_a_volta"),
        ("_bt_mic_subsystem", "acordar_a_volta"),
    ):
        acordar = getattr(getattr(daemon, nome, None), metodo, None)
        if callable(acordar):
            try:
                acordar("mesa")
            except Exception as exc:
                logger.debug("mesa_mudou_ouvinte_falhou", ouvinte=nome, err=str(exc))


def _o_nome_que_o_boot_restaura(store: Any, *, appid_em_cena: int | None = None) -> str | None:
    from hefesto_dualsense4unix.profiles.manager import o_freestyle_manda
    from hefesto_dualsense4unix.utils.session import (
        load_freestyle_ligado,
        o_nome_que_o_boot_restaura,
    )

    manda = o_freestyle_manda(store) if store is not None else load_freestyle_ligado()
    return o_nome_que_o_boot_restaura(freestyle_ligado=manda, appid_em_cena=appid_em_cena)


def perfil_que_o_boot_restaura(
    store: Any = None, *, appid_em_cena: int | None = None,
) -> Any | None:
    try:
        from hefesto_dualsense4unix.profiles.loader import load_profile

        nome = _o_nome_que_o_boot_restaura(store, appid_em_cena=appid_em_cena)
        return load_profile(nome) if nome else None
    except Exception:
        return None


async def devolver_os_gatilhos_do_computador(daemon: DaemonProtocol) -> None:
    from functools import partial

    from hefesto_dualsense4unix.profiles.manager import ProfileManager

    store = getattr(daemon, "store", None)
    if getattr(daemon, "_native_mode", False) or store is None:
        return
    if getattr(store, "active_profile", None):
        return
    try:
        manager = ProfileManager(controller=daemon.controller, store=store)
        await daemon._run_blocking(partial(manager.apply_gatilhos_do_computador))
    except Exception as exc:
        logger.warning("gatilhos_do_computador_no_boot_falharam", err=str(exc))
        return
    logger.info("gatilhos_do_computador_no_boot")


async def restore_last_profile(daemon: DaemonProtocol) -> None:
    try:
        from functools import partial

        from hefesto_dualsense4unix.profiles.loader import o_perfil_de_fora_do_jogo
        from hefesto_dualsense4unix.profiles.manager import (
            OutraAtivacaoEntrouError,
            ProfileManager,
            ligar_o_freestyle,
            o_freestyle_manda,
            pontes_do_som_do_daemon,
        )
        from hefesto_dualsense4unix.profiles.slug import mesmo_slug

        store = getattr(daemon, "store", None)
        if o_freestyle_manda(store) and not await asyncio.to_thread(o_perfil_de_fora_do_jogo):
            logger.warning("freestyle_ligado_sem_o_perfil", acao="desligado")
            ligar_o_freestyle(store, False)
        appid_em_cena = getattr(daemon, "appid_em_cena", None)
        if not isinstance(appid_em_cena, int) or isinstance(appid_em_cena, bool):
            appid_em_cena = None
        name = await asyncio.to_thread(
            _o_nome_que_o_boot_restaura, store, appid_em_cena=appid_em_cena)
        if not name:
            logger.info("boot_sem_escolha")
            await devolver_os_gatilhos_do_computador(daemon)
            return
        if appid_em_cena is not None:
            logger.info("boot_com_o_jogo_em_cena", appid=appid_em_cena, perfil=name)
        if getattr(daemon, "_native_mode", False):
            logger.info("last_profile_restore_skipped_native_mode", name=name)
            return

        def a_escolha_pode_entrar() -> bool:
            ja_vale = getattr(store, "active_profile", None)
            if isinstance(ja_vale, str) and ja_vale and not mesmo_slug(ja_vale, name):
                logger.info("a_escolha_nao_entra_por_cima", name=name, ja_vale=ja_vale)
                return False
            return True

        if not a_escolha_pode_entrar():
            return
        manager = ProfileManager(
            controller=daemon.controller,
            store=daemon.store,
            keyboard_device_provider=lambda: getattr(daemon, "_keyboard_device", None),
            mouse_device_provider=lambda: getattr(daemon, "_mouse_device", None),
            mouse_applier=None,
            suppression_applier=getattr(daemon, "apply_profile_suppression", None),
            mode_applier=None,
            rumble_policy_applier=getattr(daemon, "apply_profile_rumble_policy", None),
            rumble_passthrough_applier=getattr(
                daemon, "apply_profile_rumble_passthrough", None
            ),
            speaker_applier=getattr(daemon, "apply_profile_speaker", None),
            mic_applier=getattr(daemon, "apply_profile_mic", None),
            som_do_estilo=pontes_do_som_do_daemon(daemon),
        )

        try:
            await daemon._run_blocking(
                partial(manager.activate, name, origin="system", so_se=a_escolha_pode_entrar)
            )
        except OutraAtivacaoEntrouError:
            return
        except Exception as exc:
            logger.warning("last_profile_restore_failed", name=name, err=str(exc))
            return
        logger.info("last_profile_restored", name=name)
    finally:
        if (repor := getattr(daemon, "_repor_o_point_and_click", None)) is not None:
            repor()


def _broker_restore_for_recovery(daemon: DaemonProtocol) -> list[str]:
    from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
        broker_client_for,
    )

    client = broker_client_for(daemon)
    response = client.status()
    hidden = response.get("hidden") if isinstance(response, dict) else None
    restored: list[str] = []
    for node in hidden or []:
        if not isinstance(node, str) or not os.path.exists(node):
            continue
        if client.restore(node):
            restored.append(node)
    return restored


async def _restore_hidden_before_reopen(daemon: DaemonProtocol) -> None:
    with contextlib.suppress(Exception):
        from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
            broker_executor_for,
        )

        restored = await asyncio.get_running_loop().run_in_executor(
            broker_executor_for(daemon), _broker_restore_for_recovery, daemon
        )
        if restored:
            logger.info("hidraw_broker_restore_recovery", nodes=restored)


async def reconnect_loop(
    daemon: DaemonProtocol, *, input_watch: InputDirWatch | None = None
) -> None:
    from hefesto_dualsense4unix.daemon.connection import (
        restore_last_profile as _restore_last_profile,
    )

    armou = input_watch is None and _ode.armar()
    porta: PortaDaVolta | None = None
    desfazer_o_sino: Callable[[], None] | None = None
    try:
        dono = _ode.dono_armado()
        if input_watch is not None:
            watch = input_watch
        elif dono is not None:
            watch = InputDirWatch(root=dono.raiz_das_entradas)
        else:
            watch = InputDirWatch()
        nos = InputDirWatch(root=dono.raiz_dos_nos) if dono is not None else None
        with contextlib.suppress(Exception):
            setattr(daemon, "_watch_dos_hidraw", nos)  # noqa: B010
        porta = PortaDaVolta(dono.raiz_dos_nos) if dono is not None else None
        with contextlib.suppress(Exception):
            setattr(daemon, "_porta_da_volta", porta)  # noqa: B010
        registrar_gatilho_da_lightbar(daemon)
        registrar_a_chegada(daemon)
        desfazer_o_sino = _armar_o_sino(daemon)
        olhar_da_steam = vigia_dos_nos()
        if olhar_da_steam is not None:
            _escritor_cru.ligar_a_memoria_da_steam(olhar_da_steam)
        watch.poll()
        if nos is not None:
            nos.poll()

        recuo_da_abertura = PASSO_ENQUANTO_UMA_ABERTURA_FALTA_SEC
        initial_connected = bool(daemon.controller.is_connected())
        restored = was_connected = initial_connected
        alvos_antes = alvos_conectados_de(daemon) or {}
        transportes_antes = transportes_dos_alvos_de(daemon) or {}
        anunciar_a_chegada(daemon, {}, alvos_antes)
        falhando = False
        while not daemon._is_stopping():
            try:
                comeco_da_volta = time.monotonic()
                if porta is not None:
                    porta.comecar_a_volta()
                try:
                    await daemon._run_blocking(daemon.controller.connect)
                except Exception as exc:
                    logger.debug("reconnect_probe_failed", err=str(exc), exc_info=True)
                    await _restore_hidden_before_reopen(daemon)
                    await _wait_or_stop(daemon, RECONNECT_PROBE_INTERVAL_SEC)
                    continue

                depois_do_connect = time.monotonic()
                armar_gatilho_da_cor(daemon)
                armar_gatilho_da_cor_por_numeracao(daemon)
                await _ate_alguem_chegar(
                    daemon, "escritor", lambda: vigiar_escritor_cru(daemon, forcar=True)
                )
                await _ate_alguem_chegar(
                    daemon, "carimbo", lambda: carimbar_o_nascimento(daemon)
                )
                _passar_os_cabos_sem_segurar_a_volta(daemon)

                is_connected = o_laco_ve_a_conexao(daemon)
                alvos_agora = alvos_conectados_de(daemon)
                transportes_agora = transportes_dos_alvos_de(daemon)
                trocando = trocas_de_transporte_pendentes(daemon)
                falta_abrir = _falta_abrir_alguem(daemon)
                espera_da_abertura = recuo_da_abertura
                recuo_da_abertura = (
                    min(recuo_da_abertura * 2, RECONNECT_PROBE_INTERVAL_SEC)
                    if falta_abrir
                    else PASSO_ENQUANTO_UMA_ABERTURA_FALTA_SEC
                )
                if _avisar_quem_conectou(
                    alvos_antes, alvos_agora, transportes_antes, transportes_agora
                ):
                    avisar_que_a_mesa_mudou(daemon)
                if is_connected and not was_connected:
                    daemon._arm_input_grace()
                    publicar_a_borda_do_primario(daemon, alvos_antes, alvos_agora)

                    with contextlib.suppress(Exception):
                        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                            upgrade_primary_vpad_to_uhid,
                        )

                        def _promover_vpad() -> bool:
                            with getattr(daemon, "_emu_lock", contextlib.nullcontext()):
                                return upgrade_primary_vpad_to_uhid(daemon)

                        await daemon._run_blocking(_promover_vpad)
                    if not restored:
                        with contextlib.suppress(Exception):
                            await _restore_last_profile(daemon)
                        restored = True
                    await reaplicar_som_em_todos_os_alvos(daemon)
                    anunciar_a_chegada(daemon, alvos_antes, alvos_agora or {})
                    was_connected = True
                elif not is_connected and was_connected and trocando:
                    await anunciar_bordas_por_alvo(daemon, alvos_antes, alvos_agora or {})
                elif not is_connected and was_connected:
                    registrar_queda_da_bateria(
                        daemon, "probe_offline", asyncio.get_running_loop().time()
                    )
                    publicar_a_queda_de_cada_alvo(daemon, alvos_antes, alvos_agora, "probe_offline")
                    logger.info("controller_disconnected", reason="probe_offline")
                    was_connected = False
                elif alvos_agora is not None:
                    await anunciar_bordas_por_alvo(daemon, alvos_antes, alvos_agora)
                    if transportes_agora is not None:
                        await reaplicar_som_de_quem_trocou_de_transporte(
                            daemon, alvos_antes, alvos_agora, transportes_antes, transportes_agora
                        )

                if alvos_agora is not None:
                    alvos_antes = alvos_agora
                if transportes_agora is not None:
                    transportes_antes = transportes_agora

                _dizer_se_a_volta_demorou(comeco_da_volta, depois_do_connect)
                if is_connected:
                    with contextlib.suppress(Exception):
                        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                            rehide_physical_hidraw,
                        )
                        from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
                            broker_executor_for,
                        )

                        async def _reocultar(quem: Any = broker_executor_for) -> None:
                            await asyncio.get_running_loop().run_in_executor(
                                quem(daemon), rehide_physical_hidraw, daemon
                            )

                        await _ate_alguem_chegar(daemon, "reocultar", _reocultar)
                    prazo = {"falta_abrir_em": espera_da_abertura} if falta_abrir else {}
                    if await _wait_online_or_hotplug(daemon, watch, **prazo):
                        logger.info(
                            "backend_hotplug_reconcile", trigger="input_dir_change"
                        )
                else:
                    gatilho_lightbar = registro_de_gatilhos_de(daemon).obter(
                        NOME_DO_GATILHO_DA_LIGHTBAR
                    )
                    if gatilho_lightbar is not None:
                        gatilho_lightbar.desarmar()
                    _relogio.RELOGIO.varrer()
                    passo = espera_da_abertura if falta_abrir else RECONNECT_PROBE_INTERVAL_SEC
                    await _wait_or_stop(
                        daemon,
                        PASSO_ENQUANTO_UM_CONTROLE_TROCA_DE_TRANSPORTE_SEC if trocando else passo,
                    )
            except Exception as exc:
                if not falhando:
                    logger.warning("volta_da_reconexao_falhou", err=str(exc), exc_info=exc)
                falhando = True
                await _wait_or_stop(daemon, RECONNECT_PROBE_INTERVAL_SEC)
                continue
            falhando = False
    finally:
        await _soltar_a_troca_em_fundo(daemon)
        if porta is not None:
            await porta.fechar()
            with contextlib.suppress(Exception):
                setattr(daemon, "_porta_da_volta", None)  # noqa: B010
        if desfazer_o_sino is not None:
            desfazer_o_sino()
        if armou:
            _ode.desarmar()


def registro_de_gatilhos_de(daemon: DaemonProtocol) -> RegistroDeGatilhos:
    registro = getattr(daemon, "_registro_de_gatilhos", None)
    if isinstance(registro, RegistroDeGatilhos):
        return registro
    registro = RegistroDeGatilhos()
    with contextlib.suppress(Exception):
        daemon._registro_de_gatilhos = registro
    return registro


def registrar_gatilho(
    daemon: DaemonProtocol,
    nome: str,
    tarefa: Tarefa,
    *,
    atraso_s: float | None = None,
) -> None:
    with contextlib.suppress(Exception):
        registro_de_gatilhos_de(daemon).registrar(nome, tarefa, atraso_s=atraso_s)


def armar_gatilho(daemon: DaemonProtocol, nome: str, *, evento: str, quantos: int = 1) -> bool:
    registro = registro_de_gatilhos_de(daemon)
    if not registro.armar(nome, time.monotonic(), quantos=quantos):
        logger.debug("gatilho_armar_sem_registro", nome=nome, evento=evento)
        return False
    gatilho = registro.obter(nome)
    logger.info(
        "gatilho_armado",
        nome=nome,
        evento=evento,
        quantos=quantos,
        na_sequencia=gatilho.eventos_armados if gatilho else quantos,
        atraso_s=gatilho.atraso_s if gatilho else None,
    )
    return True


def registrar_gatilho_da_lightbar(daemon: DaemonProtocol) -> None:
    def _reafirmar() -> object:
        fora: dict[str, object] = {}
        escrever = getattr(daemon.controller, "reescrever_lightbar_por_hidraw", None)
        if callable(escrever):
            fora["radio"] = escrever()
        cabo = getattr(daemon.controller, "repintar_o_cabo_por_sysfs", None)
        if callable(cabo):
            with contextlib.suppress(Exception):
                fora["cabo"] = cabo()
        return fora or None

    registrar_gatilho(
        daemon,
        NOME_DO_GATILHO_DA_LIGHTBAR,
        _reafirmar,
        atraso_s=ATRASO_APOS_A_ULTIMA_CONEXAO_S,
    )


def registrar_a_chegada(daemon: DaemonProtocol) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.chegada import (
        ESPERA_S,
        NOME_DO_GATILHO,
        chegada_de,
    )

    registrar_gatilho(
        daemon, NOME_DO_GATILHO, lambda: chegada_de(daemon).tocar(), atraso_s=ESPERA_S
    )


def anunciar_a_chegada(
    daemon: DaemonProtocol,
    antes: dict[str, str | None],
    agora: dict[str, str | None],
) -> int:
    from hefesto_dualsense4unix.daemon.subsystems.chegada import NOME_DO_GATILHO, chegada_de

    novos = [uniq for _key, uniq in _quem_entrou(daemon, antes, agora)]
    if not novos:
        return 0
    chegada = chegada_de(daemon)
    for uniq in novos:
        chegada.chegou(uniq)
    registrar_a_chegada(daemon)
    armar_gatilho(daemon, NOME_DO_GATILHO, evento="controle_novo", quantos=len(novos))
    acordar_a_volta(daemon, "chegada")
    return len(novos)


async def responder_a_chegada(daemon: DaemonProtocol) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.chegada import Chegada

    chegada = getattr(daemon, "_chegada", None)
    if not isinstance(chegada, Chegada) or not chegada.falta_o_toque:
        return
    try:
        await daemon._run_blocking(chegada.responder)
    except Exception as exc:
        logger.debug("chegada_primeira_resposta_falhou", err=str(exc))


def _preparar_a_lightbar(daemon: DaemonProtocol) -> None:
    with contextlib.suppress(Exception):
        soltar = getattr(
            getattr(daemon, "identity_registry", None), "liberar_as_lampadas", None
        )
        if callable(soltar):
            soltar()
    publicar = getattr(getattr(daemon, "_coop_manager", None), "publicar_os_numeros", None)
    if callable(publicar):
        try:
            publicar(escrever=False)
        except Exception as exc:
            logger.warning("gatilho_da_cor_preparo_falhou", err=str(exc))


_PREPAROS: dict[str, Callable[[DaemonProtocol], None]] = {
    NOME_DO_GATILHO_DA_LIGHTBAR: _preparar_a_lightbar,
}


def armar_gatilho_da_cor_por_evento(daemon: DaemonProtocol, evento: str) -> None:
    registrar_gatilho_da_lightbar(daemon)
    armar_gatilho(daemon, NOME_DO_GATILHO_DA_LIGHTBAR, evento=evento)


def armar_gatilho_da_cor(daemon: DaemonProtocol) -> int:
    consumir = getattr(daemon.controller, "consumir_conexoes_bt_novas", None)
    if not callable(consumir):
        return 0
    try:
        novas = int(consumir() or 0)
    except Exception as exc:
        logger.debug("gatilho_da_cor_sinal_falhou", err=str(exc))
        return 0
    if novas <= 0:
        return 0
    armar_gatilho(
        daemon, NOME_DO_GATILHO_DA_LIGHTBAR, evento="conexao_bt_nova", quantos=novas
    )
    return novas


_ATRIBUTO_DA_NUMERACAO = "_ultima_numeracao_da_mesa"


def armar_gatilho_da_cor_por_numeracao(daemon: DaemonProtocol) -> bool:
    registro = getattr(daemon, "identity_registry", None)
    ler = getattr(registro, "numeros_da_mesa", None)
    if not callable(ler):
        return False
    try:
        agora = dict(ler() or {})
    except Exception as exc:
        logger.debug("gatilho_da_cor_numeracao_falhou", err=str(exc))
        return False
    antes = getattr(daemon, _ATRIBUTO_DA_NUMERACAO, None)
    with contextlib.suppress(Exception):
        setattr(daemon, _ATRIBUTO_DA_NUMERACAO, agora)
    if antes is None or antes == agora:
        return False
    registrar_gatilho_da_lightbar(daemon)
    armar_gatilho(
        daemon,
        NOME_DO_GATILHO_DA_LIGHTBAR,
        evento="numeracao_da_mesa_mudou",
        quantos=len(agora),
    )
    logger.info("gatilho_da_cor_por_numeracao", antes=antes, agora=agora)
    return True


def vigia_dos_nos() -> Any:
    if _ode.dono_armado() is None:
        return None
    from hefesto_dualsense4unix.integrations.quem_segura_o_pad import VigiaDosNos

    vigia = VigiaDosNos()
    return None if vigia.mexeram({}) else vigia


def _publicar_as_varreduras(daemon: DaemonProtocol) -> None:
    from hefesto_dualsense4unix.integrations import uhid_gamepad

    store = getattr(daemon, "store", None)
    if store is None:
        return
    contas = [(f"escritor_cru.{nome}", _escritor_cru.CONTAGEM[nome])
              for nome in ("varreduras", "varreduras_da_steam")]
    contas.append(("pad_usb.queda_lenta", uhid_gamepad.CONTAGEM["queda_lenta"]))
    for chave, valor in contas:
        store.bump(chave, valor - store.counter(chave))


def sentinela_de_escritor_cru_de(daemon: DaemonProtocol) -> SentinelaDeEscritorCru:
    sentinela = getattr(daemon, "_sentinela_de_escritor_cru", None)
    if isinstance(sentinela, SentinelaDeEscritorCru):
        return sentinela
    sentinela = SentinelaDeEscritorCru(vigia=vigia_dos_nos())
    with contextlib.suppress(Exception):
        daemon._sentinela_de_escritor_cru = sentinela
    return sentinela


async def vigiar_escritor_cru(daemon: DaemonProtocol, *, forcar: bool) -> int:
    with contextlib.suppress(Exception):
        if daemon.is_native_mode():
            return 0
    consumir = getattr(daemon.controller, "consumir_pinturas_de_lightbar", None)
    pinturas = 0
    if callable(consumir):
        with contextlib.suppress(Exception):
            pinturas = int(consumir() or 0)
    if not forcar and pinturas <= 0:
        return 0
    nos_por_uniq: dict[str, str] = {}
    mapear = getattr(daemon.controller, "nos_hidraw_por_uniq", None)
    if callable(mapear):
        with contextlib.suppress(Exception):
            nos_por_uniq = dict(mapear() or {})
    if not nos_por_uniq:
        return 0
    sentinela = sentinela_de_escritor_cru_de(daemon)
    nos = sorted(set(nos_por_uniq.values()))
    agora = time.monotonic()

    def _sondar() -> tuple[Veredito, tuple[str, ...]]:
        return sentinela.sondar(nos, agora, forcar=forcar)

    try:
        veredito, novos = await rodar_no_fundo(daemon, _sondar)
    except Exception as exc:
        logger.debug("escritor_cru_vigia_falhou", err=str(exc))
        return 0
    armados = 0
    if novos:
        logger.info(
            "lightbar_escritor_cru_detectado",
            nos=list(novos),
            pids=sorted({p for n in novos for p in veredito.pids(n)}),
        )
        registrar_gatilho_da_lightbar(daemon)
        if armar_gatilho(
            daemon,
            NOME_DO_GATILHO_DA_LIGHTBAR,
            evento="escritor_cru_novo",
            quantos=len(novos),
        ):
            armados += 1
    elif pinturas > 0 and veredito.algum:
        registrar_gatilho_da_lightbar(daemon)
        if armar_gatilho(
            daemon,
            NOME_DO_GATILHO_DA_LIGHTBAR,
            evento="pintura_com_escritor_cru",
            quantos=pinturas,
        ):
            armados += 1
    return armados


def vigia_do_sequestro_de(daemon: DaemonProtocol) -> VigiaDoSequestro:
    vigia = getattr(daemon, "_vigia_do_sequestro", None)
    if isinstance(vigia, VigiaDoSequestro):
        return vigia
    vigia = VigiaDoSequestro(vigia=vigia_dos_nos())
    with contextlib.suppress(Exception):
        daemon._vigia_do_sequestro = vigia
    return vigia


MARCOS_DA_REESCRITA: tuple[int, ...] = (10, 100, 1_000, 10_000, 100_000)


def _endereco_mascarado(valor: object) -> str:
    texto = str(valor)
    return mascarar_endereco(texto) or mascarar_pelo_dono(texto)


def _nascimentos_condenados_entre(
    daemon: DaemonProtocol, uniqs: Sequence[str]
) -> list[str]:
    cartorio = getattr(daemon, "_cartorio_do_nascimento", None)
    if not isinstance(cartorio, CartorioDoNascimento):
        return []
    condenados: list[str] = []
    for uniq in uniqs:
        with contextlib.suppress(Exception):
            carimbo = cartorio.do_uniq(uniq)
            if carimbo is not None and carimbo.pede_reconexao:
                condenados.append(uniq)
    return condenados


async def vigiar_o_sequestro(
    daemon: DaemonProtocol, *, agora: float | None = None
) -> int:
    vigia = vigia_do_sequestro_de(daemon)
    _publicar_as_varreduras(daemon)
    nos_por_uniq: dict[str, str] = {}
    mapear = getattr(daemon.controller, "nos_hidraw_por_uniq", None)
    if callable(mapear) and not _modo_nativo(daemon):
        with contextlib.suppress(Exception):
            nos_por_uniq = dict(mapear() or {})
    agora = time.monotonic() if agora is None else float(agora)
    nos = sorted(set(nos_por_uniq.values()))
    passo: PassoDaVigia
    try:
        sondar = vigia.quer_sondar(nos, agora)
        if sondar:
            def _passo() -> PassoDaVigia:
                return vigia.passo(nos, agora, sondar=True)

            passo = await rodar_no_fundo(daemon, _passo)
        else:
            passo = vigia.passo(nos, agora, sondar=False)
    except Exception as exc:
        logger.debug("vigia_do_sequestro_falhou", err=str(exc))
        return 0
    for no in passo.novos:
        logger.info(
            "sequestro_detectado",
            no=no,
            pids=list(passo.pids.get(no, ())),
            modo_nativo=_modo_nativo(daemon),
        )
    for no in passo.soltos:
        logger.info(
            "sequestro_encerrado",
            no=no,
            pids=list(passo.pids.get(no, ())),
            reescritas=vigia.encerrar(no),
        )
    if not passo.a_reafirmar:
        return 0
    alvos = set(passo.a_reafirmar)
    uniqs = sorted(u for u, no in nos_por_uniq.items() if no in alvos)
    reafirmar = getattr(daemon.controller, "reafirmar_barra_e_numero", None)
    if not uniqs or not callable(reafirmar):
        return 0

    def _reafirmar() -> object:
        return reafirmar(uniqs)

    try:
        resultado = await daemon._run_blocking(_reafirmar)
    except Exception as exc:
        logger.warning("vigia_do_sequestro_reafirmar_falhou", err=str(exc))
        return 0
    vigia.reafirmado(passo.a_reafirmar, agora)
    if passo.novos:
        campos: dict[str, object] = {
            "uniqs": [_endereco_mascarado(u) for u in uniqs],
            "escrita_aceita": (
                {_endereco_mascarado(k): bool(v) for k, v in resultado.items()}
                if isinstance(resultado, Mapping)
                else resultado
            ),
        }
        condenados = _nascimentos_condenados_entre(daemon, uniqs)
        if condenados:
            campos["nascimento_condenado"] = [_endereco_mascarado(u) for u in condenados]
        logger.info("sequestro_reescrito", **campos)
    for no in passo.a_reafirmar:
        reescritas = vigia.reescritas(no)
        if reescritas in MARCOS_DA_REESCRITA:
            logger.info(
                "sequestro_segue",
                no=no,
                reescritas=reescritas,
                pids=list(vigia.sequestrados.get(no, ())),
            )
    return len(uniqs)


def _modo_nativo(daemon: DaemonProtocol) -> bool:
    with contextlib.suppress(Exception):
        return bool(daemon.is_native_mode())
    return False


def cartorio_do_nascimento_de(daemon: DaemonProtocol) -> CartorioDoNascimento:
    cartorio = getattr(daemon, "_cartorio_do_nascimento", None)
    if isinstance(cartorio, CartorioDoNascimento):
        return cartorio
    cartorio = CartorioDoNascimento()
    with contextlib.suppress(Exception):
        daemon._cartorio_do_nascimento = cartorio
    return cartorio


def _nos_segurados_agora(daemon: DaemonProtocol) -> frozenset[str]:
    with contextlib.suppress(Exception):
        veredito = sentinela_de_escritor_cru_de(daemon).veredito
        if veredito.sondado:
            return frozenset(veredito.nos_segurados_de_fato())
    return frozenset()


def _uniqs_que_o_backend_segura(daemon: DaemonProtocol) -> frozenset[str]:
    mapear = getattr(daemon.controller, "nos_hidraw_por_uniq", None)
    if not callable(mapear):
        return frozenset()
    try:
        return frozenset(
            chave for chave in (endereco_normalizado(u) for u in (mapear() or {})) if chave
        )
    except Exception as exc:
        logger.debug("carimbo_do_nascimento_mapa_falhou", err=str(exc))
        return frozenset()


def _sem_sonda_no_modo_nativo(alvos: Sequence[Instancia]) -> list[Leitura]:
    return [
        Leitura(
            alvo=alvo,
            confianca=CONFIANCA_NAO_SEI,
            porque=(
                "o Modo Nativo devolve o controle à Steam e o produto não sonda "
                "quem segura o nó — não dá para saber como esta conexão nasceu"
            ),
        )
        for alvo in alvos
    ]


async def carimbar_o_nascimento(
    daemon: DaemonProtocol, *, agora: float | None = None
) -> int:
    cartorio = cartorio_do_nascimento_de(daemon)
    nossos = _uniqs_que_o_backend_segura(daemon)
    if not nossos:
        return 0
    try:
        vivas = await rodar_no_fundo(daemon, instancias_dualsense)
    except Exception as exc:
        logger.debug("carimbo_do_nascimento_sysfs_falhou", err=str(exc))
        return 0
    vivas = [alvo for alvo in vivas if endereco_normalizado(alvo.uniq) in nossos]
    agora = time.monotonic() if agora is None else float(agora)
    try:
        faltam = cartorio.observar(vivas, agora)
    except Exception as exc:  # pragma: no cover
        logger.debug("carimbo_do_nascimento_cartorio_falhou", err=str(exc))
        return 0
    if not faltam:
        return 0

    nativo = False
    with contextlib.suppress(Exception):
        nativo = bool(daemon.is_native_mode())
    if nativo:
        leituras = _sem_sonda_no_modo_nativo(faltam)
    else:
        def _diagnosticar() -> list[Leitura]:
            return veredito_do_nascimento(instancias=faltam)

        try:
            leituras = await rodar_no_fundo(daemon, _diagnosticar)
        except Exception as exc:
            logger.debug("carimbo_do_nascimento_diario_falhou", err=str(exc))
            return 0

    nos = frozenset() if nativo else _nos_segurados_agora(daemon)
    try:
        gravados = cartorio.carimbar(leituras, agora, nos_segurados=nos)
    except Exception as exc:  # pragma: no cover
        logger.debug("carimbo_do_nascimento_gravacao_falhou", err=str(exc))
        return 0
    for carimbo in gravados:
        if carimbo.pede_reconexao:
            logger.info(
                "nascimento_condenado",
                instancia=carimbo.instancia,
                uniq=mascarar(carimbo.uniq),
                hw_version=carimbo.hw_version,
                pids=list(carimbo.leitura.pids_do_escritor),
                porque=carimbo.porque,
            )
        else:
            logger.debug(
                "nascimento_carimbado",
                instancia=carimbo.instancia,
                uniq=mascarar(carimbo.uniq),
                confianca=carimbo.confianca,
                firme=carimbo.firme,
            )
    return len(gravados)


async def disparar_gatilhos_devidos(daemon: DaemonProtocol) -> int:
    registro = registro_de_gatilhos_de(daemon)
    prontos = registro.devidos(time.monotonic())
    for gatilho, eventos in prontos:
        preparo = _PREPAROS.get(gatilho.nome)
        if preparo is not None:
            preparo(daemon)
        try:
            resultado = await daemon._run_blocking(gatilho.tarefa)
        except Exception as exc:
            logger.warning("gatilho_disparo_falhou", nome=gatilho.nome, err=str(exc))
            continue
        logger.info(
            "gatilho_disparou",
            nome=gatilho.nome,
            eventos_na_sequencia=eventos,
            resultado=resultado,
        )
    return len(prontos)


def _firmas_dos_nos(daemon: DaemonProtocol) -> dict[str, tuple[int, int] | None]:
    nos: dict[str, str] = {}
    mapear = getattr(daemon.controller, "nos_hidraw_por_uniq", None)
    if callable(mapear):
        with contextlib.suppress(Exception):
            nos = dict(mapear() or {})
    return {no: firma_do_no(no) for no in sorted(set(nos.values()))}


def _permissoes_das_entradas() -> tuple[int, ...] | None:
    dono = _ode.dono_armado()
    if dono is None:
        return None
    return dono.ficha((dono.raiz_das_entradas, _ode.PERMISSOES))


async def _wait_online_or_hotplug(
    daemon: DaemonProtocol, watch: InputDirWatch, *, falta_abrir_em: float | None = None
) -> bool:
    porta = getattr(daemon, "_porta_da_volta", None)
    if isinstance(porta, PortaDaVolta) and porta.alguem_chegou():
        await _dormir_ou_parar(daemon, ACOMODAR_O_EVENTO_SEC)
        return True
    await vigiar_o_sequestro(daemon)
    pelo_evento = _ode.dono_armado() is not None
    teto = (
        TETO_DA_VOLTA_PELO_EVENTO_SEC if pelo_evento else RECONNECT_ONLINE_CHECK_INTERVAL_SEC
    )
    firmas = _firmas_dos_nos(daemon) if pelo_evento else None
    permissoes = _permissoes_das_entradas() if pelo_evento else None
    nos = getattr(daemon, "_watch_dos_hidraw", None) if pelo_evento else None
    elapsed = 0.0
    while elapsed < teto:
        step = min(
            RECONNECT_HOTPLUG_POLL_INTERVAL_SEC,
            teto - elapsed,
        )
        if registro_de_gatilhos_de(daemon).algum_armado():
            step = min(step, PASSO_ENQUANTO_O_GATILHO_ESTA_ARMADO_SEC)
        if vigia_do_sequestro_de(daemon).vigilante:
            step = min(step, PASSO_DA_VIGIA_S)
        if falta_abrir_em is not None:
            step = min(step, max(falta_abrir_em - elapsed, 0.0))
        comeco = time.monotonic()
        acordou = await _wait_or_stop(daemon, step)
        if daemon._is_stopping():
            return False
        elapsed += time.monotonic() - comeco if acordou else step
        _relogio.RELOGIO.varrer()
        await vigiar_escritor_cru(daemon, forcar=False)
        await vigiar_o_sequestro(daemon)
        await disparar_gatilhos_devidos(daemon)
        await responder_a_chegada(daemon)
        armar_gatilho_da_cor_por_numeracao(daemon)
        _soltar_quem_carrega_sem_subir(daemon)
        if watch.poll():
            return True
        if isinstance(nos, InputDirWatch) and _ode.armado() and nos.poll():
            logger.debug("volta_acordada", pelo="hidraw_novo")
            return True
        if firmas is not None and _firmas_dos_nos(daemon) != firmas:
            logger.debug("volta_acordada", pelo="firma_do_no")
            return True
        if permissoes is not None and _permissoes_das_entradas() != permissoes:
            logger.debug("volta_acordada", pelo="permissao_de_entrada")
            return True
        if _o_barramento_hid_mudou(daemon) or (acordou and _um_cabo_ficou_sem_driver(daemon)):
            return True
        sino = getattr(daemon, "_sino_da_volta", None)
        if acordou and isinstance(sino, SinoDaVolta) and sino.pede_a_volta:
            sino.pede_a_volta = False
            return True
        if falta_abrir_em is not None and elapsed >= falta_abrir_em:
            return True
    return False


async def _dormir_ou_parar(daemon: DaemonProtocol, timeout: float) -> None:
    stop_event = getattr(daemon, "_stop_event", None)
    if stop_event is None:
        await asyncio.sleep(timeout)
        return
    with contextlib.suppress(asyncio.TimeoutError):
        await no_prazo(stop_event.wait(), timeout=timeout)


async def _wait_or_stop(daemon: DaemonProtocol, timeout: float) -> bool:
    sino = getattr(daemon, "_sino_da_volta", None)
    if not isinstance(sino, SinoDaVolta):
        await _dormir_ou_parar(daemon, timeout)
        return False
    if not await sino.esperar(getattr(daemon, "_stop_event", None), timeout):
        return False
    sino.limpar()
    logger.debug("volta_acordada", pelo=sino.pelo)
    await _dormir_ou_parar(daemon, ACOMODAR_O_EVENTO_SEC)
    return True


_TETO_DA_TAREFA_S = 5.0


async def _esperar_a_tarefa_cair(task: asyncio.Future[Any]) -> None:
    relogio = asyncio.get_running_loop()
    prazo = relogio.time() + _TETO_DA_TAREFA_S
    while not task.done():
        if relogio.time() >= prazo:
            nome = getattr(task, "get_name", lambda: repr(task))()
            logger.warning("shutdown_tarefa_nao_caiu", tarefa=nome)
            return
        await asyncio.wait({task}, timeout=0.5)
        if not task.done():
            task.cancel()
    if not task.cancelled() and task.exception() is not None:
        nome = getattr(task, "get_name", lambda: repr(task))()
        logger.warning("shutdown_tarefa_caiu_com_erro", tarefa=nome, exc_info=task.exception())


async def parar_as_tarefas(daemon: DaemonProtocol) -> None:
    daemon._last_state = None
    for task in daemon._tasks:
        task.cancel()
    for task in daemon._tasks:
        await _esperar_a_tarefa_cair(task)
    daemon._reconnect_task = None


async def soltar_o_controle(daemon: DaemonProtocol) -> None:
    soltar = getattr(daemon.controller, "soltar_os_gatilhos", None)
    if callable(soltar) and not _modo_nativo(daemon):
        try:
            await daemon._run_blocking(soltar)
        except Exception as exc:
            logger.warning("gatilhos_nao_soltos_na_parada", err=str(exc))
    try:
        await daemon._run_blocking(daemon.controller.disconnect)
    except Exception as exc:
        logger.warning("controller_disconnect_failed", err=str(exc))
    if daemon._executor is not None:
        daemon._executor.shutdown(wait=False, cancel_futures=True)
        daemon._executor = None
    fundo = getattr(daemon, "_executor_de_fundo", None)
    if fundo is not None:
        fundo.shutdown(wait=False, cancel_futures=True)
        daemon._executor_de_fundo = None
    if daemon._external_executor is not None:
        daemon._external_executor.shutdown(wait=False, cancel_futures=True)
        daemon._external_executor = None
    if daemon._tick_executor is not None:
        daemon._tick_executor.shutdown(wait=False, cancel_futures=True)
        daemon._tick_executor = None
    daemon._tasks.clear()


async def shutdown(daemon: DaemonProtocol) -> None:
    from hefesto_dualsense4unix.daemon.subsystems import parar
    from hefesto_dualsense4unix.integrations.entrega_a_parte import PROCESSO

    logger.info("daemon_shutting_down")
    await parar(daemon)
    PROCESSO.parar()
    logger.info("daemon_stopped")


def o_jogo_que_o_boot_restaura(
    store: Any = None, *, appid_em_cena: int | None = None,
) -> Any | None:
    perfil = perfil_que_o_boot_restaura(store, appid_em_cena=appid_em_cena)
    nome = getattr(perfil, "name", None)
    if not nome:
        return None
    try:
        from hefesto_dualsense4unix.utils.session import o_ultimo_jogo

        do_jogo = None
        if appid_em_cena is not None:
            from hefesto_dualsense4unix.profiles.manager import perfil_do_appid

            do_jogo = perfil_do_appid(appid_em_cena)
        if (do_jogo is not None and do_jogo.name == nome) or o_ultimo_jogo() == nome:
            return perfil
    except Exception as exc:
        logger.warning("o_jogo_do_boot_nao_se_leu", perfil=nome, err=str(exc))
    return None


def _identidade_sem_endereco(daemon: DaemonProtocol, chave: str | None) -> str | None:
    pergunta = getattr(getattr(daemon, "controller", None), "identidade_sem_endereco", None)
    if not callable(pergunta):
        return None
    try:
        identidade = pergunta(chave)
    except Exception as exc:
        logger.debug("identidade_sem_endereco_falhou", err=str(exc))
        return None
    return identidade if isinstance(identidade, str) and identidade else None


def publicar_a_borda(
    daemon: DaemonProtocol, topico: str, carga: dict[str, Any], chave: str | None = None
) -> bool:
    uniq = carga.get("uniq")
    if not isinstance(uniq, str) or not uniq:
        identidade = _identidade_sem_endereco(daemon, chave)
        if identidade is None:
            logger.debug(
                "borda_sem_endereco_calada", topico=str(topico),
                **{nome: valor for nome, valor in carga.items() if nome != "uniq"},
            )
            return False
        carga = {**carga, "uniq": None, "chave": identidade}
    if topico == EventTopic.CONTROLLER_CONNECTED:
        daemon._coop_adiantado = True
    daemon.bus.publish(topico, carga)
    return True


def publicar_a_borda_do_primario(
    daemon: DaemonProtocol,
    antes: dict[str, str | None],
    agora: dict[str, str | None] | None,
) -> None:
    if agora is None:
        agora = alvos_conectados_de(daemon)
    if agora is not None and _publicar_quem_entrou(daemon, antes, agora):
        return
    controller = daemon.controller
    transport = controller.get_transport()
    uniq = getattr(controller, "primary_uniq", None)
    if publicar_a_borda(
        daemon, EventTopic.CONTROLLER_CONNECTED, {"transport": transport, "uniq": uniq}
    ):
        logger.info("controller_connected", transport=transport, uniq=_endereco_mascarado(uniq))


def publicar_a_queda_de_cada_alvo(
    daemon: DaemonProtocol,
    antes: dict[str, str | None],
    agora: dict[str, str | None] | None,
    reason: str,
) -> None:
    agora = agora or {}
    ficaram = {u for u in agora.values() if u}
    sairam: list[tuple[str | None, str | None]] = [
        (None, u) for u in dict.fromkeys(antes.values()) if u and u not in ficaram
    ]
    sairam += [(key, None) for key, u in antes.items() if not u and key not in agora]
    publicou = [
        publicar_a_borda(
            daemon, EventTopic.CONTROLLER_DISCONNECTED, {"reason": reason, "uniq": uniq}, chave
        )
        for chave, uniq in sairam
    ]
    if not any(publicou):
        uniq = getattr(daemon.controller, "primary_uniq", None)
        publicar_a_borda(
            daemon, EventTopic.CONTROLLER_DISCONNECTED, {"reason": reason, "uniq": uniq}
        )


__all__ = [
    "ACOMODAR_O_EVENTO_SEC",
    "PASSO_ENQUANTO_O_GATILHO_ESTA_ARMADO_SEC",
    "PASSO_ENQUANTO_UMA_ABERTURA_FALTA_SEC",
    "PASSO_ENQUANTO_UM_CONTROLE_TROCA_DE_TRANSPORTE_SEC",
    "RECONNECT_HOTPLUG_POLL_INTERVAL_SEC",
    "RECONNECT_ONLINE_CHECK_INTERVAL_SEC",
    "RECONNECT_PROBE_INTERVAL_SEC",
    "TETO_DA_VOLTA_PELO_EVENTO_SEC",
    "SinoDaVolta",
    "Tarefa",
    "acordar_a_volta",
    "armar_gatilho",
    "armar_gatilho_da_cor",
    "armar_gatilho_da_cor_por_evento",
    "armar_gatilho_da_cor_por_numeracao",
    "avisar_que_a_mesa_mudou",
    "disparar_gatilhos_devidos",
    "o_jogo_que_o_boot_restaura",
    "parar_as_tarefas",
    "publicar_a_borda",
    "publicar_a_borda_do_primario",
    "publicar_a_queda_de_cada_alvo",
    "reaplicar_som_de_quem_trocou_de_transporte",
    "reapply_mic_after_connect",
    "reapply_speaker_after_connect",
    "reconnect_loop",
    "registrar_gatilho",
    "registrar_gatilho_da_lightbar",
    "registro_de_gatilhos_de",
    "restore_last_profile",
    "sentinela_de_escritor_cru_de",
    "shutdown",
    "soltar_o_controle",
    "transportes_dos_alvos_de",
    "trocas_de_transporte_pendentes",
    "vigia_do_cabo_de",
    "vigia_do_sequestro_de",
    "vigiar_escritor_cru",
    "vigiar_o_sequestro",
]


def o_sinal_da_mesa(daemon: Any) -> asyncio.Event:
    laco = asyncio.get_running_loop()
    par = getattr(daemon, "_sinal_da_mesa", None)
    if isinstance(par, tuple) and len(par) == 2 and par[0] is laco:
        sinal: asyncio.Event = par[1]
        return sinal
    sinal = asyncio.Event()
    daemon._sinal_da_mesa = (laco, sinal)
    return sinal


def o_laco_ve_a_conexao(daemon: Any) -> bool:
    de_pe = bool(daemon.controller.is_connected())
    if de_pe:
        try:
            o_sinal_da_mesa(daemon).set()
        except RuntimeError:
            logger.debug("laco_sem_o_sinal_da_mesa", exc_info=True)
    return de_pe
