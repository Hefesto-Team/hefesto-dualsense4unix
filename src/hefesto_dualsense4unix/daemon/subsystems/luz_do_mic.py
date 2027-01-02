from __future__ import annotations

import asyncio
import contextlib
import importlib
import inspect
import time
from typing import TYPE_CHECKING, Any

from hefesto_dualsense4unix.core.backend_pydualsense import microfone_chega_sem_ponte
from hefesto_dualsense4unix.core.bateria import e_baixa
from hefesto_dualsense4unix.core.events import EventTopic, tem_assinante
from hefesto_dualsense4unix.integrations.retrato_do_som import sem_perguntar
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.prazo import no_prazo

if TYPE_CHECKING:  # pragma: no cover
    from hefesto_dualsense4unix.daemon.protocols import DaemonProtocol

logger = get_logger(__name__)
APAGADA: int = 0
ACESA: int = 1
PISCANDO: int = 2
PISCANDO_LENTO: int = 3
MICROFONE_ABERTO: frozenset[int] = frozenset({ACESA, PISCANDO, PISCANDO_LENTO})
PEGOU, SEM_CONTROLE, RECUSA_DO_MICROFONE_ABERTO = "ok", "sem_controle", "microfone_aberto"

_DECIDIDO: dict[str, int] = {}


def estado_da_luz_do_mic(uniq: str) -> int | None:
    return _DECIDIDO.get(str(uniq or ""))


def _lembrar_o_estado(uniq: str, alvo: int | None) -> None:
    chave = str(uniq or "")
    if not chave:
        return
    if alvo is None:
        _DECIDIDO.pop(chave, None)
    else:
        _DECIDIDO[chave] = int(alvo)


_OUVINTES: dict[str, list[str]] = {}


def quem_ouve_este_mic(uniq: str) -> list[str] | None:
    return _OUVINTES.get(str(uniq or ""))


def _lembrar_quem_ouve(uniq: str, ouvintes: list[str] | None) -> None:
    chave = str(uniq or "")
    if not chave:
        return
    if ouvintes is None:
        _OUVINTES.pop(chave, None)
    else:
        _OUVINTES[chave] = [str(x) for x in ouvintes]

REDE_S: float = 30.0

SEM_RETRATO_S: float = 1.0

RITMO_DO_NIVEL_S: float = 0.25

_O_QUE_A_LUZ_LE: tuple[str, ...] = ("source-outputs", "sources")

SEGURA_A_BORDA_S: float = 1.0

SEM_RESPOSTA_ATE_SOLTAR_S: float = 3.0

MODULO_DE_QUEM_OUVE: str = "hefesto_dualsense4unix.integrations.quem_ouve_o_microfone"
NOME_DE_QUEM_OUVE: str = "quem_ouve_agora"

MODULO_DO_NIVEL: str = "hefesto_dualsense4unix.integrations.nivel_do_microfone"
NOME_DO_MEDIDOR: str = "NivelDoMicrofone"


def decidir(
    *,
    mudo: bool | None,
    captando: bool | None,
    bateria_pct: int | None,
) -> int | None:
    if mudo is True:
        return APAGADA
    if mudo is None:
        return None
    if captando is True:
        if bateria_pct is not None and e_baixa(bateria_pct):
            return PISCANDO_LENTO
        return PISCANDO
    return ACESA


def _a_medir(
    mesa: list[str],
    ouvintes_por_uniq: dict[str, Any] | None,
    transportes: dict[str, str],
    mudos: dict[str, bool | None],
    assinado: bool = False,
) -> list[str]:
    com_ouvinte = set(_com_ouvinte(ouvintes_por_uniq))
    escolhidos: list[str] = []
    for uniq in mesa:
        if mudos.get(uniq) is not False:
            continue
        if assinado or uniq in com_ouvinte or microfone_chega_sem_ponte(transportes.get(uniq)):
            escolhidos.append(uniq)
    return escolhidos


def _posse_do_mudo(backend: Any, uniq: str) -> bool | None:
    ler = getattr(backend, "microphone_mute_for", None)
    if not callable(ler):
        return None
    try:
        valor = ler(uniq)
    except Exception as exc:  # pragma: no cover
        logger.warning("luz_do_mic_posse_falhou", uniq=uniq, err=str(exc))
        return None
    return valor if isinstance(valor, bool) else None


def _segura_a_borda(
    backend: Any, uniq: str, segura_desde: dict[str, float], agora: float
) -> bool:
    desde = segura_desde.get(uniq)
    if desde is None:
        return False
    if _posse_do_mudo(backend, uniq) is None and (agora - desde) < SEGURA_A_BORDA_S:
        return True
    segura_desde.pop(uniq, None)
    return False


def _mudo(backend: Any, uniq: str) -> bool | None:
    posse = _posse_do_mudo(backend, uniq)
    if posse is not None:
        return posse
    ler = getattr(backend, "audio_status_for", None)
    if not callable(ler):
        return None
    try:
        estado = ler(uniq)
    except Exception as exc:  # pragma: no cover
        logger.warning("luz_do_mic_mudo_falhou", uniq=uniq, err=str(exc))
        return None
    if not isinstance(estado, dict):
        return None
    valor = estado.get("mic_mudo")
    return valor if isinstance(valor, bool) else None


def _baterias(backend: Any) -> dict[str, int]:
    descrever = getattr(backend, "describe_controllers", None)
    if not callable(descrever):
        return {}
    try:
        itens = descrever()
    except Exception as exc:  # pragma: no cover
        logger.warning("luz_do_mic_bateria_falhou", err=str(exc))
        return {}
    if not isinstance(itens, list):
        return {}
    out: dict[str, int] = {}
    for item in itens:
        if not isinstance(item, dict):
            continue
        uniq = item.get("uniq")
        carga = item.get("battery_pct")
        if isinstance(uniq, str) and uniq and isinstance(carga, int):
            out[uniq] = carga
    return out


def _transportes(backend: Any) -> dict[str, str]:
    descrever = getattr(backend, "describe_controllers", None)
    if not callable(descrever):
        return {}
    try:
        itens = descrever()
    except Exception as exc:  # pragma: no cover
        logger.warning("luz_do_mic_transporte_falhou", err=str(exc))
        return {}
    if not isinstance(itens, list):
        return {}
    out: dict[str, str] = {}
    for item in itens:
        if not isinstance(item, dict):
            continue
        uniq = item.get("uniq")
        transporte = item.get("transport")
        if isinstance(uniq, str) and uniq and isinstance(transporte, str):
            out[uniq] = transporte
    return out


def _da_peca(caminho: str, nome: str, cache: dict[str, Any]) -> Any:
    chave = f"{caminho}:{nome}"
    if chave in cache:
        return cache[chave]
    achado = None
    try:
        modulo = importlib.import_module(caminho)
    except Exception as exc:
        logger.info("luz_do_mic_peca_ausente", modulo=caminho, err=str(exc))
        modulo = None
    if modulo is not None:
        candidata = getattr(modulo, nome, None)
        if callable(candidata):
            achado = candidata
            logger.info("luz_do_mic_peca_ligada", modulo=caminho, nome=nome)
        else:
            logger.warning("luz_do_mic_peca_sem_funcao", modulo=caminho, nome=nome)
    cache[chave] = achado
    return achado


def _o_fio_de_fundo(daemon: Any) -> Any:
    fundo = getattr(daemon, "_run_fundo", None)
    if inspect.iscoroutinefunction(fundo):
        return fundo
    return getattr(daemon, "_run_blocking", None)


async def _fora_do_laco(daemon: Any, fn: Any, *args: Any) -> Any:
    correr = _o_fio_de_fundo(daemon)
    if callable(correr):
        try:
            return await correr(fn, *args)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.debug("luz_do_mic_sem_executor", err=str(exc))
    return fn(*args)


def _quem_ouve(uniqs: list[str], cache: dict[str, Any]) -> dict[str, Any] | None:
    funcao = _da_peca(MODULO_DE_QUEM_OUVE, NOME_DE_QUEM_OUVE, cache)
    if funcao is None:
        return None
    try:
        with sem_perguntar():
            valor = funcao(uniqs)
    except Exception as exc:
        logger.warning(
            "luz_do_mic_peca_falhou", modulo=MODULO_DE_QUEM_OUVE, err=str(exc)
        )
        return None
    return valor if isinstance(valor, dict) else None


def _com_ouvinte(ouvintes_por_uniq: dict[str, Any] | None) -> list[str]:
    if not ouvintes_por_uniq:
        return []
    return [
        uniq
        for uniq, clientes in ouvintes_por_uniq.items()
        if isinstance(uniq, str) and isinstance(clientes, (list, tuple)) and clientes
    ]


def _fontes_para(uniqs: list[str], mesa: list[str]) -> dict[str, str]:
    return _fontes(uniqs, mesa, crua=False)


def _fontes_cruas_para(uniqs: list[str], mesa: list[str]) -> dict[str, str]:
    return _fontes(uniqs, mesa, crua=True)


def _fontes(uniqs: list[str], mesa: list[str], *, crua: bool) -> dict[str, str]:
    if not uniqs:
        return {}
    try:
        from hefesto_dualsense4unix.integrations.eleicao_de_microfone import (
            casamento_usb_agora,
            fontes_de_captura_agora,
        )
        from hefesto_dualsense4unix.integrations.fontes_de_captura import (
            escolher_fonte,
            escolher_fonte_crua,
        )
    except Exception as exc:  # pragma: no cover
        logger.warning("luz_do_mic_sem_reguas_de_fonte", err=str(exc))
        return {}
    escolher = escolher_fonte_crua if crua else escolher_fonte
    try:
        with sem_perguntar():
            fontes = fontes_de_captura_agora()
            if not fontes:
                return {}
            usb = casamento_usb_agora(mesa)
        achadas: dict[str, str] = {}
        for uniq in uniqs:
            fonte = escolher(fontes, uniq, mesa, usb)
            if fonte:
                achadas[uniq] = fonte
        return achadas
    except Exception as exc:
        logger.warning("luz_do_mic_fonte_falhou", err=str(exc))
        return {}


def _medidor(cache: dict[str, Any]) -> Any:
    if "medidor" in cache:
        return cache["medidor"]
    classe = _da_peca(MODULO_DO_NIVEL, NOME_DO_MEDIDOR, cache)
    instancia = None
    if classe is not None:
        try:
            instancia = classe()
        except Exception as exc:
            logger.warning("luz_do_mic_medidor_recusou", err=str(exc))
    cache["medidor"] = instancia
    return instancia


def _seguir(medidor: Any, alvos: dict[str, str]) -> None:
    if medidor is None:
        return
    seguir = getattr(medidor, "seguir", None)
    if not callable(seguir):
        return
    try:
        seguir(alvos)
    except Exception as exc:
        logger.warning("luz_do_mic_seguir_falhou", err=str(exc))


def _captando(medidor: Any) -> dict[str, Any] | None:
    if medidor is None:
        return None
    ler = getattr(medidor, "captando", None)
    if not callable(ler):
        return None
    try:
        valor = ler()
    except Exception as exc:
        logger.warning("luz_do_mic_nivel_falhou", err=str(exc))
        return None
    return valor if isinstance(valor, dict) else None


def _pedir_os_picos(medidor: Any, a_cada_s: float | None) -> None:
    pedir = getattr(medidor, "avisar_os_picos", None)
    if not callable(pedir):
        return
    try:
        pedir(a_cada_s)
    except Exception as exc:
        logger.debug("luz_do_mic_picos_sem_aviso", err=str(exc))


def _picos(medidor: Any) -> dict[str, Any]:
    ler = getattr(medidor, "picos", None)
    if not callable(ler):
        return {}
    try:
        valor = ler()
    except Exception as exc:
        logger.warning("luz_do_mic_picos_falharam", err=str(exc))
        return {}
    return valor if isinstance(valor, dict) else {}


def _o_jogo_le(mesa: list[str]) -> dict[str, bool | None]:
    from hefesto_dualsense4unix.integrations.nivel_do_microfone import o_jogo_le

    try:
        return o_jogo_le(_fontes_para(mesa, mesa))
    except Exception as exc:
        logger.warning("luz_do_mic_o_jogo_le_falhou", err=str(exc))
        return {}


def niveis_do_microfone(
    mesa: list[str],
    picos: dict[str, Any],
    mudos: dict[str, bool | None],
    do_jogo: dict[str, bool | None],
    t: float,
) -> list[dict[str, Any]]:
    cargas = []
    for uniq in mesa:
        mudo = mudos.get(uniq)
        pico = picos.get(uniq)
        nivel = 0.0 if mudo or not isinstance(pico, (int, float)) else float(pico)
        cargas.append({
            "uniq": uniq, "nivel": nivel, "mudo": mudo, "do_jogo": do_jogo.get(uniq), "t": t,
        })
    return cargas


def _parar_medidor(medidor: Any) -> None:
    if medidor is None:
        return
    parar = getattr(medidor, "parar", None)
    if not callable(parar):
        return
    try:
        parar()
    except Exception as exc:  # pragma: no cover
        logger.warning("luz_do_mic_medidor_nao_parou", err=str(exc))


def _escrever(backend: Any, uniq: str, valor: int | None) -> bool:
    escrever = getattr(backend, "set_microphone_led", None)
    if not callable(escrever):
        logger.warning("luz_do_mic_sem_backend", uniq=uniq)
        return False
    try:
        escrever(valor, uniq=uniq)
    except TypeError:
        logger.warning("luz_do_mic_sem_endereco", uniq=uniq)
        with contextlib.suppress(Exception):
            escrever(valor)
    except Exception as exc:  # pragma: no cover
        logger.warning("luz_do_mic_escrita_falhou", uniq=uniq, err=str(exc))
        return False
    return True


def _devolver(
    backend: Any,
    uniqs: list[str],
    escrito: dict[str, int],
    posse: set[str],
) -> int:
    alvos = [uniq for uniq in uniqs if uniq in posse]
    if backend is None or not alvos:
        return 0
    for uniq in alvos:
        _escrever(backend, uniq, None)
        escrito.pop(uniq, None)
        posse.discard(uniq)
    logger.info("luz_do_mic_posse_devolvida", controles=len(alvos))
    return len(alvos)


def _inscrever(bus: Any, topico: str) -> Any:
    inscrever = getattr(bus, "subscribe", None)
    if not callable(inscrever):
        return None
    try:
        return inscrever(topico)
    except Exception as exc:
        logger.debug("luz_do_mic_sem_fila", topico=topico, err=str(exc))
        return None


def _esvaziar(fila: Any) -> None:
    while fila is not None:
        try:
            fila.get_nowait()
        except Exception:
            return


def _ouvir(fonte: Any, nome: str, aviso: Any) -> Any:
    ouvir = getattr(fonte, nome, None)
    if not callable(ouvir):
        return None
    try:
        desfazer = ouvir(aviso)
    except Exception as exc:
        logger.debug("luz_do_mic_sem_aviso", fonte=nome, err=str(exc))
        return None
    return desfazer if callable(desfazer) else None


def _desfazer(desfazer: Any) -> None:
    if not callable(desfazer):
        return
    try:
        desfazer()
    except Exception as exc:
        logger.debug("luz_do_mic_desfazer_falhou", err=str(exc))


async def _dormir(sino: asyncio.Event, falta: float) -> None:
    if not sino.is_set():
        with contextlib.suppress(TimeoutError, asyncio.TimeoutError):
            await no_prazo(sino.wait(), timeout=max(0.0, falta))
    sino.clear()


async def luz_do_mic_loop(daemon: DaemonProtocol) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import _acordar_com
    from hefesto_dualsense4unix.integrations import retrato_do_som

    retrato = retrato_do_som.RETRATO
    laco = asyncio.get_running_loop()
    relogio = laco.time
    sino = asyncio.Event()
    sino.set()

    def _tocar(*_args: object) -> None:
        with contextlib.suppress(RuntimeError):
            laco.call_soon_threadsafe(sino.set)

    marca_vista: int | None = None
    escrito: dict[str, int] = {}
    posse: set[str] = set()
    segura_desde: dict[str, float] = {}
    sem_resposta_desde: dict[str, float] = {}
    cache_das_pecas: dict[str, Any] = {}
    ouvintes_por_uniq: dict[str, Any] | None = None
    perguntei_em = float("-inf")
    medidor: Any = None
    medidor_avisa = False
    picos_pedidos: bool | None = None
    seguidos: tuple[list[str], bool] | None = None
    o_jogo_ouve: dict[str, bool | None] = {}
    jogo_lido_em = float("-inf")
    volta_em = float("-inf")
    ritmo = False
    backend_ouvido: Any = None
    desfazeres: dict[str, Any] = {}

    bus = getattr(daemon, "bus", None)
    filas = {
        topico: _inscrever(bus, topico)
        for topico in (
            _TOPICO_DA_BORDA, _TOPICO_DO_JOGO, str(EventTopic.CONTROLLER_CONNECTED),
            str(EventTopic.CONTROLLER_DISCONNECTED), str(EventTopic.BATTERY_CHANGE),
        )
    }
    for aberta in filas.values():
        if aberta is not None:
            _acordar_com(aberta, sino.set)
    fila, fila_do_jogo = filas[_TOPICO_DA_BORDA], filas[_TOPICO_DO_JOGO]
    mudar_os_assinantes = getattr(bus, "ao_mudar_os_assinantes", None)
    if callable(mudar_os_assinantes):
        try:
            desfazeres["assinantes"] = mudar_os_assinantes(EventTopic.MICROFONE_NIVEL, _tocar)
        except Exception as exc:
            logger.debug("luz_do_mic_sem_aviso", fonte="assinantes", err=str(exc))

    async def _vigiar_o_retrato() -> None:
        vista = retrato.marca(_O_QUE_A_LUZ_LE)
        while True:
            nova = await retrato.esperar_async(vista, REDE_S, _O_QUE_A_LUZ_LE)
            if nova != vista:
                vista = nova
                sino.set()

    vigia = laco.create_task(_vigiar_o_retrato(), name="luz_do_mic_retrato")

    try:
        while not daemon._is_stopping():
            horas = [volta_em + REDE_S]
            horas += [d + SEGURA_A_BORDA_S for d in segura_desde.values()]
            horas += [d + SEM_RESPOSTA_ATE_SOLTAR_S for d in sem_resposta_desde.values()]
            if not retrato.vivo:
                horas.append(perguntei_em + SEM_RETRATO_S)
            if ritmo:
                horas.append(volta_em + RITMO_DO_NIVEL_S)
            hora = min([h for h in horas if h > volta_em] or [volta_em + REDE_S])
            await _dormir(sino, hora - relogio())
            for topico in _OS_QUE_SO_ACORDAM:
                _esvaziar(filas.get(topico))
            agora = volta_em = relogio()
            ritmo = False
            backend = getattr(daemon, "controller", None)
            if backend is None:
                continue
            if backend is not backend_ouvido:
                _desfazer(desfazeres.pop("botao", None))
                desfazeres["botao"] = _ouvir(backend, "ouvir_o_mic", _tocar)
                backend_ouvido = backend

            if fila is not None:
                while True:
                    try:
                        evento = fila.get_nowait()
                    except asyncio.QueueEmpty:
                        break
                    except Exception:  # pragma: no cover
                        break
                    alvo = evento.get("uniq") if isinstance(evento, dict) else None
                    if isinstance(alvo, str) and alvo:
                        escrito.pop(alvo, None)
                        posse.add(alvo)
                        segura_desde[alvo] = agora
                        a_pessoa_mandou(alvo, evento.get("em"))
            for chave in _drenar_o_jogo(fila_do_jogo):
                for uniq in [u for u in escrito if chave_do_mic(u) == chave]:
                    escrito.pop(uniq, None)

            mesa = mesa_de_agora(daemon)
            if mesa is None:
                continue
            for uniq in [u for u in escrito if u not in mesa] + [
                u for u in posse if u not in mesa
            ]:
                escrito.pop(uniq, None)
                _lembrar_o_estado(uniq, None)
                _lembrar_quem_ouve(uniq, None)
                posse.discard(uniq)
                segura_desde.pop(uniq, None)
                sem_resposta_desde.pop(uniq, None)

            marca = retrato.marca(_O_QUE_A_LUZ_LE)
            perguntar = marca != marca_vista or (
                not retrato.vivo and (agora - perguntei_em) >= SEM_RETRATO_S
            )
            if perguntar:
                ouvintes_por_uniq = await _fora_do_laco(
                    daemon, _quem_ouve, mesa, cache_das_pecas
                )
                perguntei_em = agora
                marca_vista = marca
                seguidos = None
            mudos = {uniq: _mudo(backend, uniq) for uniq in mesa}
            assinado = tem_assinante(bus, EventTopic.MICROFONE_NIVEL)
            a_medir = _a_medir(
                mesa, ouvintes_por_uniq, _transportes(backend), mudos, assinado)
            if (a_medir, assinado) != seguidos:
                seguidos = (a_medir, assinado)
                if a_medir and medidor is None:
                    medidor = _medidor(cache_das_pecas)
                    desfazeres["medidor"] = _ouvir(medidor, "ao_mudar", _tocar)
                    medidor_avisa = desfazeres["medidor"] is not None
                if medidor is not None:
                    _seguir(
                        medidor,
                        await _fora_do_laco(
                            daemon, _fontes_para if assinado else _fontes_cruas_para,
                            a_medir, mesa),
                    )
            if medidor_avisa and picos_pedidos is not assinado:
                picos_pedidos = assinado
                _pedir_os_picos(medidor, RITMO_DO_NIVEL_S if assinado else None)
            ritmo = medidor is not None and not medidor_avisa and bool(a_medir or assinado)
            captando_por_uniq = _captando(medidor)
            baterias = _baterias(backend)
            if assinado:
                if perguntar or jogo_lido_em == float("-inf"):
                    o_jogo_ouve = await _fora_do_laco(daemon, _o_jogo_le, mesa) or {}
                    jogo_lido_em = agora
                for carga in niveis_do_microfone(
                        mesa, _picos(medidor), mudos, o_jogo_ouve, time.monotonic()):
                    daemon.bus.publish(EventTopic.MICROFONE_NIVEL, carga)
            else:
                o_jogo_ouve, jogo_lido_em = {}, float("-inf")

            for uniq in mesa:
                ouvintes = None
                if ouvintes_por_uniq is not None:
                    bruto = ouvintes_por_uniq.get(uniq)
                    ouvintes = list(bruto) if isinstance(bruto, (list, tuple)) else None
                _lembrar_quem_ouve(uniq, ouvintes)
                if _segura_a_borda(backend, uniq, segura_desde, agora):
                    continue
                captando = None
                if captando_por_uniq is not None:
                    bruto_b = captando_por_uniq.get(uniq)
                    captando = bruto_b if isinstance(bruto_b, bool) else None
                decidido = decidir(
                    mudo=mudos.get(uniq),
                    captando=captando,
                    bateria_pct=baterias.get(uniq),
                )

                _lembrar_o_estado(uniq, decidido)
                de_fora, do_jogo = luz_do_mic_de_fora(uniq), luz_do_mic_do_jogo(uniq)
                if de_fora == APAGADA and decidido in MICROFONE_ABERTO:
                    de_fora = None
                    _LUZ_DE_FORA.pop(chave_do_mic(uniq) or "", None)
                    logger.info("luz_do_mic_de_fora_cede_ao_microfone", uniq=uniq)
                alvo = (de_fora if de_fora is not None
                        else do_jogo if do_jogo is not None else decidido)
                if alvo is None:
                    if uniq not in posse:
                        sem_resposta_desde.pop(uniq, None)
                        continue
                    desde = sem_resposta_desde.setdefault(uniq, agora)
                    if (agora - desde) >= SEM_RESPOSTA_ATE_SOLTAR_S:
                        logger.info("luz_do_mic_sem_resposta", uniq=uniq)
                        _devolver(backend, [uniq], escrito, posse)
                        sem_resposta_desde.pop(uniq, None)
                    continue

                sem_resposta_desde.pop(uniq, None)
                if escrito.get(uniq) == alvo and uniq in posse:
                    continue
                if await _fora_do_laco(daemon, _escrever, backend, uniq, alvo):
                    escrito[uniq] = alvo
                    posse.add(uniq)
                    logger.info("luz_do_mic_escrita", uniq=uniq, estado=alvo)
    finally:
        vigia.cancel()
        for chave in list(desfazeres):
            _desfazer(desfazeres.pop(chave))
        try:
            desinscrever = getattr(bus, "unsubscribe", None)
            if callable(desinscrever):
                for topico, aberta in filas.items():
                    if aberta is not None:
                        with contextlib.suppress(Exception):
                            desinscrever(topico, aberta)
            with contextlib.suppress(Exception):
                _devolver(getattr(daemon, "controller", None), sorted(posse), escrito, posse)
        finally:
            await asyncio.shield(asyncio.to_thread(_parar_medidor, medidor))


def start_luz_do_mic(daemon: DaemonProtocol) -> None:
    task = asyncio.create_task(luz_do_mic_loop(daemon), name="luz_do_mic_loop")
    daemon._tasks.append(task)
    logger.info("luz_do_mic_iniciado")


def _topico_da_borda() -> str:
    from hefesto_dualsense4unix.core.events import EventTopic

    return str(EventTopic.MIC_DA_MESA)


_TOPICO_DA_BORDA = _topico_da_borda()


def _topico_do_jogo() -> str:
    from hefesto_dualsense4unix.core.events import EventTopic

    return str(EventTopic.MIC_DO_JOGO)


_TOPICO_DO_JOGO = _topico_do_jogo()

_OS_QUE_SO_ACORDAM: tuple[str, ...] = tuple(
    str(t) for t in (
        EventTopic.CONTROLLER_CONNECTED, EventTopic.CONTROLLER_DISCONNECTED,
        EventTopic.BATTERY_CHANGE,
    )
)


def mesa_de_agora(daemon: Any) -> list[str] | None:
    from hefesto_dualsense4unix.daemon.subsystems.recado_do_microfone import (
        mesa_de_agora as _mesa,
    )

    return _mesa(daemon)


_LUZ_DO_JOGO: dict[str, tuple[int, float]] = {}

_A_PESSOA_MANDOU_EM: dict[str, float] = {}

_LUZ_DE_FORA: dict[str, int] = {}


def chave_do_mic(uniq: str | None) -> str | None:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    chave = norm_mac(uniq)
    if chave is None or len(chave) != 12:
        return None
    return chave


def luz_do_mic_do_jogo(uniq: str | None) -> int | None:
    chave = chave_do_mic(uniq)
    pedido = _LUZ_DO_JOGO.get(chave) if chave else None
    return None if pedido is None else pedido[0]


def luz_do_mic_de_fora(uniq: str | None) -> int | None:
    chave = chave_do_mic(uniq)
    return _LUZ_DE_FORA.get(chave) if chave else None


def de_fora_pede_a_luz(daemon: Any, uniq: str | None, aceso: bool | None) -> str:
    chave = chave_do_mic(uniq)
    mesa = mesa_de_agora(daemon) or []
    na_mesa = [u for u in mesa if chave is not None and chave_do_mic(u) == chave]
    if chave is None or not na_mesa:
        if chave is not None:
            _LUZ_DE_FORA.pop(chave, None)
        return SEM_CONTROLE
    if aceso is None:
        if _LUZ_DE_FORA.pop(chave, None) is None:
            return PEGOU
    else:
        mudo = _mudo(getattr(daemon, "controller", None), na_mesa[0])
        aberto = decidir(mudo=mudo, captando=None, bateria_pct=None) in MICROFONE_ABERTO
        if aceso is False and aberto:
            logger.info("luz_do_mic_de_fora_recusada", uniq=chave, motivo="microfone_aberto")
            return RECUSA_DO_MICROFONE_ABERTO
        _LUZ_DE_FORA[chave] = ACESA if aceso else APAGADA
    publicar = getattr(getattr(daemon, "bus", None), "publish", None)
    if callable(publicar):
        publicar(EventTopic.MIC_DO_JOGO, {"uniq": chave, "de_fora": True})
    logger.info("luz_do_mic_de_fora", uniq=chave, aceso=aceso)
    return PEGOU


def a_pessoa_mandou(uniq: str | None, em: float | None = None) -> None:
    chave = chave_do_mic(uniq)
    if chave is None:
        return
    quando = _instante(em)
    if quando > _A_PESSOA_MANDOU_EM.get(chave, float("-inf")):
        _A_PESSOA_MANDOU_EM[chave] = quando
    pedido = _LUZ_DO_JOGO.get(chave)
    if pedido is not None and pedido[1] <= _A_PESSOA_MANDOU_EM[chave]:
        _LUZ_DO_JOGO.pop(chave, None)
        logger.info("luz_do_mic_volta_ao_usuario", uniq=chave)


def quando_a_pessoa_mandou(uniq: str | None) -> float | None:
    chave = chave_do_mic(uniq)
    return _A_PESSOA_MANDOU_EM.get(chave) if chave else None


def _instante(em: Any) -> float:
    import time

    if isinstance(em, (int, float)) and not isinstance(em, bool):
        return float(em)
    return time.monotonic()


def _o_jogo_pede_a_luz(chave: str, valor: int, em: float) -> bool:
    if em <= _A_PESSOA_MANDOU_EM.get(chave, float("-inf")):
        logger.info("luz_do_mic_pedido_velho_do_jogo", uniq=chave, luz=valor)
        return False
    _LUZ_DO_JOGO[chave] = (int(valor), em)
    return True


def _drenar_o_jogo(fila: Any) -> list[str]:
    mudaram: list[str] = []
    if fila is None:
        return mudaram
    while True:
        try:
            evento = fila.get_nowait()
        except asyncio.QueueEmpty:
            break
        except Exception:  # pragma: no cover
            break
        if not isinstance(evento, dict):
            continue
        chave = chave_do_mic(evento.get("uniq"))
        if chave is None:
            continue
        if evento.get("solta"):
            if _LUZ_DO_JOGO.pop(chave, None) is not None:
                logger.info("luz_do_mic_o_jogo_soltou", uniq=chave)
                mudaram.append(chave)
            continue
        luz = evento.get("luz")
        if isinstance(luz, bool) or not isinstance(luz, int):
            continue
        if _o_jogo_pede_a_luz(chave, luz, _instante(evento.get("em"))):
            logger.info("luz_do_mic_do_jogo", uniq=chave, luz=luz)
            mudaram.append(chave)
    return mudaram


__all__ = [
    "ACESA",
    "APAGADA",
    "MICROFONE_ABERTO",
    "MODULO_DE_QUEM_OUVE",
    "MODULO_DO_NIVEL",
    "NOME_DE_QUEM_OUVE",
    "NOME_DO_MEDIDOR",
    "PISCANDO",
    "PISCANDO_LENTO",
    "RECUSA_DO_MICROFONE_ABERTO",
    "REDE_S",
    "RITMO_DO_NIVEL_S",
    "SEGURA_A_BORDA_S",
    "SEM_RESPOSTA_ATE_SOLTAR_S",
    "SEM_RETRATO_S",
    "a_pessoa_mandou",
    "chave_do_mic",
    "de_fora_pede_a_luz",
    "decidir",
    "luz_do_mic_de_fora",
    "luz_do_mic_do_jogo",
    "luz_do_mic_loop",
    "quando_a_pessoa_mandou",
    "start_luz_do_mic",
]
