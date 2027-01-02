from __future__ import annotations

import asyncio
import contextlib
import contextvars
import functools
import os
import subprocess as _sp
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final

from hefesto_dualsense4unix.core import modos
from hefesto_dualsense4unix.core.acoes_de_botao import o_ps_digita
from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.daemon.subsystems import navegacao_interna, recado_do_microfone
from hefesto_dualsense4unix.integrations import fora_do_servico, ponte_tentativa
from hefesto_dualsense4unix.integrations.eleicao_de_microfone import (
    EleitorDeMicrofone,
    ResultadoDaEleicao,
    dizer_no_ar,
    esquecer_a_palavra,
    palavra_no_ar,
    recusa_de_quem_nao_elegeu,
)
from hefesto_dualsense4unix.integrations.porta_do_som import muted_de_saida
from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:
    from hefesto_dualsense4unix.daemon.protocols import DaemonProtocol

logger = get_logger(__name__)

MIC_SOSSEGO_S = 1.0


def _digitar_o_ps(daemon: Any, token: str) -> bool:
    teclado = getattr(daemon, "_keyboard_device", None)
    if teclado is None:
        logger.info("ps_digita_sem_teclado", token=token)
        return False
    if not getattr(teclado, "is_active", lambda: True)():
        logger.info("ps_digita_teclado_parado", token=token)
        return False
    seq = tuple(token.split("+"))
    with getattr(teclado, "_escrita_trava", contextlib.nullcontext()):
        antes = dict(getattr(teclado, "bindings", None) or {})
        try:
            teclado.bindings = {**antes, "ps": seq}
            teclado._emit_sequence_press("ps")
            teclado._emit_sequence_release("ps")
        except Exception as exc:
            logger.warning("ps_digita_falhou", token=token, err=str(exc))
            return False
        finally:
            teclado.bindings = antes
    logger.info("ps_digitou", token=token, teclas=list(seq))
    return True


def _a_metade_da_maquina(cfg: Any, do_computador: Any = None) -> str:
    from hefesto_dualsense4unix.core import acoes_do_gesto as ag

    if do_computador is not None and getattr(do_computador, "declarada", False):
        da_maquina = str(do_computador.faz)
    else:
        degrau = str(getattr(cfg, "ps_button_action", "fabrica"))
        da_maquina = {"fabrica": ag.PADRAO[ag.GESTO_DO_PS], "steam": ag.ABRIR_A_STEAM,
                      "none": ag.NADA}.get(degrau, degrau)
    return da_maquina


def _o_jogo_fica_com_o_ps() -> bool:
    appid = _jogo_aberto_agora()
    if appid is None:
        return False
    logger.info("hotkey_ps_solo_skip_jogo_vivo", appid=appid, sinal="wrapper")
    return True


def _a_acao_da_maquina(da_maquina: str, comando: Any, **ato: Any) -> None:
    if _o_jogo_fica_com_o_ps():
        return
    from hefesto_dualsense4unix.core import acoes_do_gesto as ag

    gesto = ato.get("gesto") or ag.GESTO_DO_PS
    logger.info("gesto_fez", gesto=gesto, acao=da_maquina, **_de_quem(ato.get("quem")))
    if da_maquina == ag.ABRIR_A_STEAM:
        from hefesto_dualsense4unix.integrations.steam_launcher import open_or_focus_steam

        open_or_focus_steam()
        return
    if da_maquina != "custom":
        atos = ato.get("atos")
        if atos is not None:
            atos.fazer_pelo_ps(da_maquina, ato.get("escolha"), ato.get("quem"),
                               ato.get("laco"), ato.get("contexto"), gesto)
        return
    from hefesto_dualsense4unix.integrations.ambiente_do_jogo import ambiente_limpo

    try:
        abertura = fora_do_servico.abrir(
            comando, env=ambiente_limpo(os.environ), popen=_sp.Popen
        )
    except Exception as exc:
        logger.warning("hotkey_ps_solo_custom_falhou", err=str(exc))
        return
    logger.info(
        "hotkey_ps_solo_custom_aberto",
        caminho=abertura.caminho,
        unidade=abertura.unidade,
        motivo=abertura.motivo,
    )


@dataclass
class _GestoDoPs:
    fazer: Any
    fio: fora_do_servico.FioDeTrabalho

    def __call__(self) -> None:
        self.fazer()

    def esperar(self, teto: float | None = None) -> bool:
        return self.fio.esperar(teto)


def build_ps_solo_callback(daemon: DaemonProtocol, atos: Any = None) -> Any:
    fio = fora_do_servico.FioDeTrabalho(
        "hefesto-acao-do-ps",
        ao_falhar=lambda erro: logger.warning("hotkey_ps_solo_acao_falhou", err=str(erro)),
    )
    quem_atende: list[Any] = [atos]

    def _on_ps_solo() -> None:
        cfg = daemon.config
        do_computador = _o_ps_do_computador(daemon)
        tecla = do_computador.tecla
        digita = o_ps_digita(tecla) and navegacao_interna.uso_geral_vale(daemon)
        da_maquina = _a_metade_da_maquina(cfg, do_computador)
        if da_maquina == _NADA_DO_GESTO and not digita:
            return
        store = getattr(daemon, "store", None)
        if store is not None and getattr(store, "native_mode_active", False):
            logger.info("hotkey_ps_solo_skip_native_mode")
            return
        if getattr(daemon, "_emulation_suppressed", False):
            logger.info("hotkey_ps_solo_skip_modo_jogo")
            return
        if getattr(daemon, "display_authority", None) == "game":
            logger.info("hotkey_ps_solo_skip_jogo_vivo", sinal="autoridade")
            return
        if digita:
            if not _o_jogo_fica_com_o_ps():
                _digitar_o_ps(daemon, tecla)
            return
        comando: Any = None
        if da_maquina == "custom":
            comando = cfg.ps_button_command
            if not comando:
                logger.warning("hotkey_ps_solo_custom_sem_comando")
                return
        ato = _o_ato_do_ps_para_o_fio(daemon, quem_atende, do_computador)
        if not fio.disparar(lambda: _a_acao_da_maquina(da_maquina, comando, **ato)):
            logger.info("hotkey_ps_solo_acao_em_voo", acao=da_maquina)

    return _GestoDoPs(fazer=_on_ps_solo, fio=fio)


PONTE_DUALSENSE = modos.NO_SERVICO_DUALSENSE
PONTE_XBOX = modos.NO_SERVICO_XBOX
PONTE_MOUSE_TECLADO = modos.NO_SERVICO_NAVEGACAO
CICLO_DE_PONTES: tuple[str, ...] = modos.giro_do_r3()

MODO_STEAM_INPUT = modos.NO_SERVICO_STEAM_INPUT
MODO_NATIVO = modos.NO_SERVICO_NATIVO
MODO_NINTENDO = modos.NO_SERVICO_NINTENDO

CORES_DO_MODO: dict[str, tuple[int, int, int]] = modos.cores_do_servico()
COR_AVISO_RISCO = (255, 0, 0)
PULSO_SEG = 0.14

_NUNCA_ANUNCIADO = object()

_AVISO_EM_CURSO = threading.Lock()


def _o_p1_em_voo(daemon: DaemonProtocol) -> tuple[str, str | None, bool] | None:
    coop = getattr(daemon, "_coop_manager", None)
    contar = getattr(coop, "o_p1_que_nasce", None)
    if not callable(contar):
        return None
    em_voo = contar()
    if em_voo is None:
        return None
    return (str(em_voo[0]), em_voo[1], bool(em_voo[2]))


def ponte_atual(daemon: DaemonProtocol) -> str:
    from hefesto_dualsense4unix.integrations.uinput_gamepad import normalize_flavor
    from hefesto_dualsense4unix.integrations.virtual_pad import caminho_resolvido

    device = getattr(daemon, "_gamepad_device", None)
    if device is None:
        em_voo = _o_p1_em_voo(daemon)
        if em_voo is None:
            return PONTE_MOUSE_TECLADO
        return caminho_resolvido(em_voo[1], normalize_flavor(em_voo[0]))
    return caminho_resolvido(
        getattr(getattr(daemon, "config", None), "gamepad_caminho", None),
        normalize_flavor(getattr(device, "flavor", None)),
    )


def proxima_ponte(atual: str) -> str:
    return modos.seguinte_no_giro(atual)


async def _sinalizar_lightbar(
    daemon: DaemonProtocol, cores: list[tuple[tuple[int, int, int], float]]
) -> None:
    pintar = getattr(daemon.controller, "pintar_lightbar_sem_lembrar", None)
    for cor, segundos in cores:
        if pintar is not None:
            with contextlib.suppress(Exception):
                await daemon._run_blocking(pintar, cor)
        if segundos > 0:
            await asyncio.sleep(segundos)
    devolver = getattr(daemon.controller, "restaurar_lightbar_do_perfil", None)
    if devolver is None:
        devolver = getattr(daemon.controller, "reassert_resolved_outputs", None)
    if devolver is not None:
        with contextlib.suppress(Exception):
            await daemon._run_blocking(devolver)


def modo_vigente(daemon: DaemonProtocol) -> str:
    store = getattr(daemon, "store", None)
    if store is not None and getattr(store, "native_mode_active", False):
        return MODO_NATIVO
    with contextlib.suppress(Exception):
        checar = getattr(daemon, "is_native_mode", None)
        if callable(checar) and bool(checar()):
            return MODO_NATIVO
    with contextlib.suppress(Exception):
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
            steam_input_excecao_ativa,
        )

        if steam_input_excecao_ativa(daemon):
            return MODO_STEAM_INPUT
    ponte = ponte_atual(daemon)
    if ponte == PONTE_MOUSE_TECLADO:
        return ponte
    em_voo = _o_p1_em_voo(daemon) if getattr(daemon, "_gamepad_device", None) is None else None
    if em_voo is not None:
        from hefesto_dualsense4unix.integrations.virtual_pad import modo_do_par

        mascara = modo_do_par(em_voo[1], em_voo[0])
    else:
        mascara = mascara_atual(daemon)
    return MODO_NINTENDO if mascara == MODO_NINTENDO else ponte


def secao_do_modo_vigente(daemon: DaemonProtocol) -> dict[str, Any]:
    from hefesto_dualsense4unix.integrations.virtual_pad import modo_do_par, par_do_modo

    if modo_vigente(daemon) == MODO_NATIVO:
        return {"kind": "native"}
    if ponte_atual(daemon) == PONTE_MOUSE_TECLADO:
        return {"kind": "desktop", "arranjo": getattr(daemon, "arranjo_do_desktop", None)}
    em_voo = _o_p1_em_voo(daemon) if getattr(daemon, "_gamepad_device", None) is None else None
    modo = modo_do_par(em_voo[1], em_voo[0]) if em_voo is not None else mascara_atual(daemon)
    caminho, mascara = par_do_modo(modo)
    return {"kind": "gamepad", "caminho": caminho, "mascara": mascara}


LE_A_STEAM = "steam"
LE_O_HEFESTO = "hefesto"
QUEM_LE_O_CONTROLE: dict[str, str] = {
    MODO_NATIVO: LE_A_STEAM,
    MODO_STEAM_INPUT: LE_A_STEAM,
    PONTE_DUALSENSE: LE_O_HEFESTO,
    PONTE_XBOX: LE_O_HEFESTO,
    PONTE_MOUSE_TECLADO: LE_O_HEFESTO,
    MODO_NINTENDO: LE_O_HEFESTO,
}


def quem_le_o_controle(daemon: DaemonProtocol) -> str:
    try:
        modo = modo_vigente(daemon)
    except Exception:
        return LE_O_HEFESTO
    return QUEM_LE_O_CONTROLE.get(modo, LE_O_HEFESTO)


def _carimbar_o_anuncio(daemon: DaemonProtocol, modo: str) -> None:
    with contextlib.suppress(Exception):
        daemon._modo_anunciado = modo  # type: ignore[attr-defined]


def _disparar_piscada(
    daemon: DaemonProtocol, cor: tuple[int, int, int], *, modo: str
) -> bool:
    piscar = getattr(getattr(daemon, "controller", None), "piscar_aviso_de_modo", None)
    if not callable(piscar):
        logger.debug("aviso_de_modo_sem_backend", modo=modo)
        return False
    if not _AVISO_EM_CURSO.acquire(blocking=False):
        logger.debug("aviso_de_modo_sobreposto", modo=modo)
        return False

    def _correr() -> None:
        try:
            escritas = piscar(cor)
        except Exception as exc:
            logger.warning("aviso_de_modo_falhou", modo=modo, err=str(exc))
            return
        finally:
            _AVISO_EM_CURSO.release()
        logger.info(
            "aviso_de_modo_piscado", modo=modo, cor=cor, controles_escritos=escritas
        )

    threading.Thread(
        target=_correr, name="hefesto-aviso-de-modo", daemon=True
    ).start()
    return True


def avisar_troca_de_modo(daemon: DaemonProtocol) -> str | None:
    modo = modo_vigente(daemon)
    anterior = getattr(daemon, "_modo_anunciado", _NUNCA_ANUNCIADO)
    if modo == anterior:
        return None
    if anterior is _NUNCA_ANUNCIADO:
        _carimbar_o_anuncio(daemon, modo)
        logger.debug("aviso_de_modo_primeira_leitura", modo=modo)
        return None
    cor = CORES_DO_MODO.get(modo)
    if cor is None:
        logger.warning("aviso_de_modo_sem_cor", modo=modo, de=anterior)
        _carimbar_o_anuncio(daemon, modo)
        return None
    if not _disparar_piscada(daemon, cor, modo=modo):
        return None
    _carimbar_o_anuncio(daemon, modo)
    logger.info("aviso_de_modo_trocado", de=anterior, para=modo, cor=cor)
    return modo


def _aplicar_ponte(daemon: DaemonProtocol, alvo: str) -> bool:
    if alvo in (MODO_NATIVO, MODO_STEAM_INPUT):
        nativo = getattr(daemon, "set_native_mode", None)
        if not callable(nativo):
            logger.warning("ponte_sem_setter_do_nativo")
            return False
        return bool(nativo(True, origin="manual", grava_o_modo="controle"))
    if alvo == MODO_NINTENDO:
        escolher = getattr(daemon, "escolher_o_modo_unico", None)
        if not callable(escolher):
            logger.warning("modo_unico_sem_escritor")
            return False
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import DESFECHOS_EMULACAO_ATIVA

        return escolher(alvo, porta="controle") in DESFECHOS_EMULACAO_ATIVA
    setter = getattr(daemon, "set_gamepad_emulation", None)
    if setter is None:
        logger.warning("ponte_sem_setter_de_gamepad")
        return False
    if alvo in (PONTE_DUALSENSE, PONTE_XBOX):
        from hefesto_dualsense4unix.integrations.virtual_pad import par_do_modo

        caminho, mascara = par_do_modo(alvo)
        return bool(
            setter(True, mascara, origin="manual", caminho=caminho, grava_o_modo="controle")
        )
    setter(False, origin="manual")
    arranjo = getattr(daemon, "aplicar_o_arranjo_do_desktop", None)
    if not callable(arranjo):
        logger.warning("ponte_sem_arranjo_do_desktop")
        return True
    from hefesto_dualsense4unix.utils.session import ARRANJO_NAVEGACAO

    with contextlib.suppress(Exception):
        arranjo(origin="manual", grava_o_modo="controle", arranjo=ARRANJO_NAVEGACAO)
    return True


def _o_jogo_na_lista_do_steam_input(appid: int | None) -> bool:
    if appid is None:
        return False
    from hefesto_dualsense4unix.integrations.steam_input_ponte import ler_allowlist

    try:
        return str(appid) in ler_allowlist()
    except Exception as exc:
        logger.warning("ponte_lista_do_steam_input_ilegivel", err=str(exc))
        return False


def modo_da_barra(daemon: DaemonProtocol, appid: int | None = None) -> str:
    modo = modo_vigente(daemon)
    if modo == MODO_NATIVO and _o_jogo_na_lista_do_steam_input(appid):
        return MODO_STEAM_INPUT
    return modo


def _a_steam_segue_o_modo(daemon: DaemonProtocol, appid: int | None, alvo: str) -> None:
    if appid is None:
        return
    from hefesto_dualsense4unix.integrations import steam_input_do_modo

    alvo_do_jogo = str(appid)
    ligar = alvo == MODO_STEAM_INPUT
    status = steam_input_do_modo.a_vontade(alvo_do_jogo, ligar)
    if status in steam_input_do_modo.FALHAS_DA_VONTADE or status == steam_input_do_modo.NADA_MUDOU:
        logger.info("ponte_steam_input_sem_mudanca", appid=alvo_do_jogo, status=status)
        return
    from hefesto_dualsense4unix.daemon.launch_env import materialize_launch_env

    try:
        materialize_launch_env(daemon)
    except Exception as erro:
        logger.warning("ponte_steam_input_ambiente_nao_refeito", appid=alvo_do_jogo, erro=str(erro))
    resultado = steam_input_do_modo.a_ponte(alvo_do_jogo, ligar)
    logger.info(
        "ponte_steam_input_seguiu_o_modo", appid=alvo_do_jogo, ligar=ligar,
        lista=status, vdf=str(resultado[0]) if isinstance(resultado, tuple) else str(resultado),
    )


async def _bloqueante(fazer: Callable[[], Any]) -> Any:
    return await asyncio.to_thread(fazer)


def _appid_do_jogo_da_vez(daemon: DaemonProtocol) -> int | None:
    from hefesto_dualsense4unix.daemon.launch_env import appid_do_jogo_da_vez

    return appid_do_jogo_da_vez(daemon)


def build_next_bridge_callback(daemon: DaemonProtocol) -> Any:
    ultimo_aperto = [0]

    async def _ciclar_ponte() -> None:
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
            DESFECHOS_EMULACAO_ATIVA,
            depois_do_p1,
            esperar_o_p1_que_nasce,
        )

        store = getattr(daemon, "store", None)
        ultimo_aperto[0] += 1
        este_aperto = ultimo_aperto[0]
        appid = _appid_do_jogo_da_vez(daemon)
        atual = await _bloqueante(lambda: modo_da_barra(daemon, appid))
        jogo_no_controle = getattr(daemon, "display_authority", "unknown") == "game"

        alvo = proxima_ponte(atual)
        pulados_da_barra: list[str] = []
        if alvo == MODO_STEAM_INPUT and appid is None:
            pulados_da_barra.append(alvo)
            alvo = proxima_ponte(alvo)

        passo = None
        if atual in (PONTE_DUALSENSE, PONTE_XBOX, PONTE_MOUSE_TECLADO):
            with contextlib.suppress(Exception):
                passo = ponte_tentativa.avancar_por_gesto(
                    daemon, jogo_vivo=jogo_no_controle
                )
        degrau_da_escada = None
        if passo is not None and passo.caminho == alvo:
            degrau_da_escada = passo.degrau

        logger.info(
            "ponte_troca_pedida_por_gesto",
            de=atual,
            para=alvo,
            jogo_com_autoridade=jogo_no_controle,
            escada=passo.motivo if passo is not None else None,
            pulados=pulados_da_barra,
        )

        for pulado in pulados_da_barra:
            cor_pulada = CORES_DO_MODO.get(pulado)
            if cor_pulada is None:
                continue
            await _sinalizar_lightbar(
                daemon,
                [
                    (cor_pulada, PULSO_SEG * 2),
                    ((0, 0, 0), PULSO_SEG),
                    (cor_pulada, PULSO_SEG * 2),
                    ((0, 0, 0), PULSO_SEG),
                ],
            )

        if jogo_no_controle:
            await _sinalizar_lightbar(
                daemon,
                [
                    (COR_AVISO_RISCO, PULSO_SEG),
                    ((0, 0, 0), PULSO_SEG),
                    (COR_AVISO_RISCO, PULSO_SEG),
                    ((0, 0, 0), PULSO_SEG),
                ],
            )

        ok = _aplicar_ponte(daemon, alvo)
        desfecho = await esperar_o_p1_que_nasce(daemon, depois_do_p1(daemon))
        if ultimo_aperto[0] != este_aperto:
            logger.info("ponte_do_gesto_cedida_ao_aperto_seguinte", pedida=alvo)
            return
        if desfecho is not None and desfecho not in DESFECHOS_EMULACAO_ATIVA:
            ok = False
        with contextlib.suppress(Exception):
            await _bloqueante(lambda: _a_steam_segue_o_modo(daemon, appid, alvo))
        efetiva = await _bloqueante(lambda: modo_da_barra(daemon, appid))
        if degrau_da_escada is not None and efetiva == alvo:
            with contextlib.suppress(Exception):
                ponte_tentativa.degrau_subiu(daemon, degrau_da_escada)
        if efetiva == alvo and alvo in (PONTE_DUALSENSE, PONTE_XBOX, PONTE_MOUSE_TECLADO):
            with contextlib.suppress(Exception):
                ponte_tentativa.gesto_deixou_de_pe(
                    daemon,
                    appid=appid,
                    caminho=efetiva,
                    jogo_vivo=jogo_no_controle,
                )
        logger.info(
            "ponte_trocada_por_gesto",
            de=atual,
            para=alvo,
            efetiva=efetiva,
            ok=ok,
            jogo_com_autoridade=jogo_no_controle,
        )
        if store is not None:
            with contextlib.suppress(Exception):
                store.bump("hotkey.ponte.cycled")

        if ok and efetiva == alvo:
            if alvo == MODO_STEAM_INPUT and _disparar_piscada(
                daemon, CORES_DO_MODO[alvo], modo=alvo
            ):
                _carimbar_o_anuncio(daemon, modo_vigente(daemon))
            return
        logger.warning("ponte_nao_subiu", pedida=alvo, efetiva=efetiva, retorno=ok)
        await _sinalizar_lightbar(daemon, _pulsos_de_falha())

    return _ciclar_ponte


def build_profile_cycle_callback(
    daemon: DaemonProtocol, direction: int, trava: asyncio.Lock | None = None
) -> Any:
    trava_do_ciclo = trava if trava is not None else asyncio.Lock()

    async def _cycle() -> None:
        import time as _time

        from hefesto_dualsense4unix.daemon.state_store import MANUAL_PROFILE_LOCK_SEC
        from hefesto_dualsense4unix.profiles.manager import gerente_do_daemon, os_perfis_de_escolher

        store = getattr(daemon, "store", None)
        if store is not None and getattr(store, "native_mode_active", False):
            logger.info("profile_cycle_skip_native_mode")
            return

        async with trava_do_ciclo:
            manager = gerente_do_daemon(daemon, store=daemon.store)
            profiles = os_perfis_de_escolher(await daemon._run_blocking(manager.list_profiles))
            if len(profiles) < 2:
                logger.info("profile_cycle_skip", n=len(profiles))
                return
            names = [p.name for p in profiles]
            active = daemon.store.active_profile
            idx = names.index(active) if active in names else 0
            target = names[(idx + direction) % len(names)]

            pintar = getattr(daemon.controller, "pintar_lightbar_sem_lembrar", None)
            devolver = getattr(daemon.controller, "restaurar_lightbar_do_perfil", None)
            if pintar is not None:
                with contextlib.suppress(Exception):
                    await daemon._run_blocking(pintar, (255, 255, 255))
            try:
                if pintar is not None:
                    await asyncio.sleep(0.12)
                lock_antes = getattr(daemon.store, "_manual_profile_lock_until", 0.0)
                daemon.store.mark_manual_profile_lock(
                    _time.monotonic() + MANUAL_PROFILE_LOCK_SEC
                )
                try:
                    profile = await daemon._run_blocking(
                        functools.partial(manager.activate, target, origin="manual")
                    )
                except Exception:
                    daemon.store.mark_manual_profile_lock(lock_antes)
                    raise
            finally:
                if pintar is not None and devolver is not None:
                    with contextlib.suppress(Exception):
                        await daemon._run_blocking(devolver)
            logger.info("profile_cycled", direction=direction, to=profile.name)

    return _cycle


def gestos_dos_acessorios_valem(daemon: Any) -> Callable[[str | None], Any]:
    from hefesto_dualsense4unix.core.events import EventTopic
    from hefesto_dualsense4unix.integrations.gestos_dos_acessorios import Opcoes

    lido: list[Any] = [None, None]

    def valem(_de: str | None) -> Opcoes | None:
        bus = getattr(daemon, "bus", None)
        ultimo = getattr(bus, "ultimo", None)
        estado = ultimo(EventTopic.ACESSORIOS_ESTADO) if callable(ultimo) else None
        if not isinstance(estado, dict) or not estado.get("aparelhos"):
            return None
        if lido[0] is not estado:
            lido[0], lido[1] = estado, Opcoes.de(estado.get("ajustes"))
        opcoes: Opcoes = lido[1]
        if getattr(daemon, "_native_mode", False) and not opcoes.gestos_no_nativo:
            return None
        return opcoes

    return valem


def dizer_o_gesto_dos_acessorios(daemon: Any) -> Callable[[str | None, str, float], None]:
    from hefesto_dualsense4unix.core.events import EventTopic
    from hefesto_dualsense4unix.daemon.subsystems.vibracao_do_jogo import _jogador_de

    def dizer(de: str | None, gesto: str, valor: float) -> None:
        publicar = getattr(getattr(daemon, "bus", None), "publish", None)
        if not callable(publicar):
            return
        publicar(
            EventTopic.ACESSORIOS_GESTO,
            {"uniq": de, "jogador": _jogador_de(daemon, de), "gesto": gesto, "valor": valor},
        )
        logger.info("acessorio_gesto", gesto=gesto, valor=valor, **_de_quem(de))

    return dizer


def start_hotkey_manager(daemon: DaemonProtocol) -> None:
    from hefesto_dualsense4unix.integrations.hotkey_daemon import (
        DEFAULT_COMBO_NEXT,
        DEFAULT_COMBO_PONTE,
        DEFAULT_COMBO_PREV,
        HotkeyConfig,
        HotkeyManager,
    )

    hotkey_config = HotkeyConfig(
        next_profile=DEFAULT_COMBO_NEXT,
        prev_profile=DEFAULT_COMBO_PREV,
        next_bridge=DEFAULT_COMBO_PONTE,
    )
    atos = _AtosDoGesto(daemon)
    from hefesto_dualsense4unix.core import filtro_de_botao

    daemon._hotkey_manager = HotkeyManager(
        on_ps_solo=build_ps_solo_callback(daemon, atos),
        on_modo_jogo=atos.callback("ps_options"),
        on_next=atos.callback("ps_cima"),
        on_prev=atos.callback("ps_baixo"),
        on_next_bridge=atos.callback("ps_r3"),
        on_next_mask=atos.callback("ps_l3"),
        on_saida=atos.saida,
        config=hotkey_config,
        ps_travado_de=lambda de: filtro_de_botao.ps_travado_ms(
            getattr(daemon, "store", None), de),
        gestos_valem=gestos_dos_acessorios_valem(daemon),
        on_gesto=dizer_o_gesto_dos_acessorios(daemon),
        combos_da_maquina=lambda: _os_combos_da_maquina(daemon),
        on_gesto_da_maquina=lambda chave: atos.callback(chave)(), **o_atalho_no_detector(daemon),
    )
    logger.info(
        "hotkey_manager_started",
        ps_button_action=daemon.config.ps_button_action,
        next_prev_combos="ps+dpad_up / ps+dpad_down",
        ponte_combo="ps+r3", mascara_combo="ps+l3",
        gestos=atos.resumo(),
    )


def _os_combos_da_maquina(daemon: Any) -> dict[str, tuple[str, ...]]:
    from hefesto_dualsense4unix.core import acoes_do_gesto as ag
    from hefesto_dualsense4unix.daemon.subsystems.navegacao_interna import da_navegacao

    maquina = getattr(daemon, "_maquina", None)
    nav = da_navegacao(daemon)
    foco = nav is not None and bool(nav.foco_vivo())
    feitos = getattr(daemon, "_combos_da_maquina_feitos", None)
    if feitos is not None and feitos[0] is maquina and feitos[1] == foco:
        return dict(feitos[2])
    onde = ag.onde_nasce_a_trava(maquina)
    if onde != getattr(daemon, "_onde_nasce_a_trava", "ps_triangle"):
        daemon._onde_nasce_a_trava = onde
        logger.info("trava_da_navegacao_noutro_gesto", gesto=onde or "nenhum",
                    motivo="o PS + Triângulo já tem um ato gravado")
    combos = ag.combos_ativos(maquina)
    if not foco:
        escolhas = ag.tabela(maquina)
        combos = {c: b for c, b in combos.items() if escolhas[c].faz != ag.TRAVAR_A_NAVEGACAO}
    with contextlib.suppress(AttributeError):
        daemon._combos_da_maquina_feitos = (maquina, foco, combos)
    return dict(combos)


def stop_hotkey_manager(daemon: DaemonProtocol) -> None:
    daemon._hotkey_manager = None


def start_mic_do_jogo(daemon: DaemonProtocol) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.mic_da_mesa import start_mic_da_mesa

    start_mic_da_mesa(daemon)
    daemon._tasks.append(
        asyncio.create_task(mic_do_jogo_loop(daemon), name=mic_do_jogo_loop.__name__)
    )
    logger.info("mic_do_jogo_iniciado")


def start_mic_hotkey(daemon: DaemonProtocol) -> None:
    daemon._tasks.append(
        asyncio.create_task(mic_button_loop(daemon), name=mic_button_loop.__name__)
    )
    tarefa_do_canal = asyncio.create_task(
        canal_do_microfone_loop(daemon), name="canal_do_microfone_loop"
    )
    daemon._tasks.append(tarefa_do_canal)
    logger.info("mic_hotkey_iniciado")


CANAL_TTL_S: float = 30.0

CONFERE_O_AR_S: float = 2.0

_O_QUE_MUDA_A_MESA: tuple[str, ...] = ("controller.connected", "controller.disconnected")


def _o_fio_de_fundo(daemon: Any) -> Any:
    import inspect

    fundo = getattr(daemon, "_run_fundo", None)
    if inspect.iscoroutinefunction(fundo):
        return fundo
    return getattr(daemon, "_run_blocking", None)


def _fila_da_escolha(daemon: Any) -> asyncio.Lock:
    fila = getattr(daemon, "_fila_da_escolha_do_mic", None)
    if not isinstance(fila, asyncio.Lock):
        fila = asyncio.Lock()
        daemon._fila_da_escolha_do_mic = fila
    return fila


async def _escolher_na_vez(daemon: Any, fn: Callable[..., Any], *args: Any) -> Any:
    async with _fila_da_escolha(daemon):
        return await _o_fio_de_fundo(daemon)(fn, *args)


def _ouvir_a_mesa(daemon: Any, sino: asyncio.Event) -> list[tuple[str, asyncio.Queue[Any]]]:
    from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import _acordar_com

    inscrever = getattr(getattr(daemon, "bus", None), "subscribe", None)
    filas: list[tuple[str, asyncio.Queue[Any]]] = []
    if not callable(inscrever):
        return filas
    for topico in _O_QUE_MUDA_A_MESA:
        try:
            fila = inscrever(topico)
        except Exception as exc:
            logger.debug("canal_do_mic_sem_fila", topico=topico, err=str(exc))
            continue
        if isinstance(fila, asyncio.Queue):
            _acordar_com(fila, sino.set)
            filas.append((topico, fila))
    return filas

_CANAL_POR_UNIQ: dict[str, dict[str, Any]] = {}


def canal_do_microfone(uniq: str | None) -> dict[str, Any] | None:
    if not uniq:
        return None
    lido = _CANAL_POR_UNIQ.get(uniq)
    return dict(lido) if isinstance(lido, dict) else None


def _ler_o_canal(uniq: str) -> dict[str, Any]:
    from hefesto_dualsense4unix.integrations.audio_control import (
        fonte_de_captura_do_uniq,
        volume_da_captura,
    )
    from hefesto_dualsense4unix.integrations.eleicao_de_microfone import fonte_ativa
    from hefesto_dualsense4unix.integrations.retrato_do_som import sem_perguntar

    with sem_perguntar():
        fonte = None
        with contextlib.suppress(Exception):
            fonte = fonte_de_captura_do_uniq(uniq)
        if not fonte:
            return {"fonte": None, "canal_ativo": False, "canal_mudo": None,
                    "volume_captura": None}
        ativa = None
        with contextlib.suppress(Exception):
            ativa = fonte_ativa()
        volume = None
        with contextlib.suppress(Exception):
            volume = volume_da_captura(fonte=fonte)
        return {
            "fonte": fonte,
            "canal_ativo": bool(ativa) and ativa == fonte,
            "canal_mudo": _fonte_esta_muda(fonte),
            "volume_captura": volume,
        }


def _a_saida_muda_do_retrato(uniq: str, mesa: tuple[str, ...]) -> bool | None:
    from hefesto_dualsense4unix.integrations.alto_falante_bt import saida_muda_do_controle
    from hefesto_dualsense4unix.integrations.retrato_do_som import sem_perguntar

    with sem_perguntar():
        return saida_muda_do_controle(uniq, mesa)


def _fonte_esta_muda(fonte: str) -> bool | None:
    import subprocess

    from hefesto_dualsense4unix.integrations.porta_do_som import rodar_o_comando_do_som

    try:
        r = _mudo_pelo_retrato(fonte) or rodar_o_comando_do_som(
            ["pactl", "get-source-mute", fonte], prazo=2.0
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if r is None or r.returncode != 0:
        return None
    return muted_de_saida(r.stdout or "")


async def canal_do_microfone_loop(daemon: DaemonProtocol) -> None:
    sino = asyncio.Event()
    filas = _ouvir_a_mesa(daemon, sino)
    primeira = True
    try:
        while not daemon._is_stopping():
            if not primeira:
                await _esperar_o_som_mudar(CANAL_TTL_S, daemon, sino)
            primeira = False
            for _topico, fila in filas:
                while not fila.empty():
                    fila.get_nowait()
            uniqs = _uniqs_conectados(daemon)
            if not uniqs:
                _a_mesa_vazia_esquece_o_canal(daemon)
                continue
            for uniq in uniqs:
                if daemon._is_stopping():
                    return
                with contextlib.suppress(Exception):
                    _CANAL_POR_UNIQ[uniq] = lido = await _ler_o_canal_deste(daemon, uniq)
                    lido["saida_muda"] = await _o_fio_de_fundo(daemon)(
                        _a_saida_muda_do_retrato, uniq, tuple(uniqs))
            for fora in [u for u in _CANAL_POR_UNIQ if u not in uniqs]:
                _CANAL_POR_UNIQ.pop(fora, None)
            await _conferir_no_prazo(daemon, uniqs)
    finally:
        desinscrever = getattr(getattr(daemon, "bus", None), "unsubscribe", None)
        if callable(desinscrever):
            for topico, fila in filas:
                desinscrever(topico, fila)


async def mic_button_loop(daemon: DaemonProtocol) -> None:
    from hefesto_dualsense4unix.core.events import EventTopic

    queue = daemon.bus.subscribe(EventTopic.MIC_DA_MESA)
    try:
        while not daemon._is_stopping():
            payload = await queue.get()
            uniq = payload.get("uniq")
            if not isinstance(uniq, str) or not uniq:
                logger.warning("mic_da_mesa_sem_endereco")
                continue
            if not getattr(daemon.config, "mic_button_toggles_system", True):
                logger.debug("mic_hotkey_desligado_por_config")
                continue
            mudo = bool(payload.get("mudo"))
            ligado = _o_que_a_borda_pede(daemon, uniq, mudo)
            em = _instante_da_borda(payload.get("em"))
            resposta = _a_resposta_do_jogo(uniq, em)
            if resposta is not None:
                ligado = not resposta
                logger.info("mic_ato_segue_o_jogo", uniq=uniq, ligado=ligado)
            try:
                await ligar_o_microfone(
                    daemon,
                    uniq,
                    ligado=ligado,
                    em=em,
                    escrita_em_voo=bool(payload.get("em_voo")),
                )
            except Exception as exc:
                logger.warning("mic_hotkey_falhou", err=str(exc))
    finally:
        daemon.bus.unsubscribe(EventTopic.MIC_DA_MESA, queue)


def _o_que_a_borda_pede(daemon: DaemonProtocol, uniq: str, mudo: bool) -> bool:
    if not mudo:
        return True

    if _eleitor(daemon).eleito is not None:
        return False
    if not _no_ar_da_sessao(daemon).esta(uniq):
        logger.info("mic_da_mesa_fase_reancorada", uniq=uniq)
        return True
    return False


CONFIRMACAO_DO_MUDO_S: float = 3.0

PASSO_DA_CONFIRMACAO_S: float = 0.1


def _relogio() -> float:
    import time

    return time.monotonic()


@dataclass(frozen=True)
class MetadeDoAto:
    feita: bool
    motivo: str = ""


@dataclass(frozen=True)
class AtoDoMicrofone:
    uniq: str
    ligado: bool
    canal_no_sistema: MetadeDoAto
    firmware: MetadeDoAto
    ativo: str | None = None

    @property
    def feito(self) -> bool:
        return self.canal_no_sistema.feita and self.firmware.feita

    @property
    def motivo(self) -> str:
        faltou = [
            m.motivo
            for m in (self.canal_no_sistema, self.firmware)
            if not m.feita
        ]
        return " · ".join(f for f in faltou if f)

    def como_corpo(self) -> dict[str, Any]:
        return {
            "status": "ok" if self.feito else "incompleto",
            "uniq": self.uniq,
            "ligado": self.ligado,
            "canal_feito": self.canal_no_sistema.feita,
            "canal_motivo": self.canal_no_sistema.motivo,
            "firmware_pedido": self.firmware.feita,
            "firmware_motivo": self.firmware.motivo,
            "ativo": self.ativo,
            "motivo": self.motivo,
        }


async def ligar_o_microfone(
    daemon: DaemonProtocol,
    uniq: str,
    *,
    ligado: bool,
    em: float | None = None,
    escrita_em_voo: bool = False,
) -> AtoDoMicrofone:
    from hefesto_dualsense4unix.daemon.subsystems.luz_do_mic import a_pessoa_mandou

    a_pessoa_mandou(uniq, em)
    no_sistema, ativo = await _metade_do_canal(daemon, uniq, ligado)
    firmware = await _metade_do_firmware(
        daemon, uniq, ligado, escrita_em_voo=escrita_em_voo
    )
    ato = AtoDoMicrofone(
        uniq=uniq,
        ligado=ligado,
        canal_no_sistema=no_sistema,
        firmware=firmware,
        ativo=ativo,
    )
    logger.info(
        "mic_ato",
        uniq=uniq,
        ligado=ligado,
        feito=ato.feito,
        canal=no_sistema.feita,
        firmware=firmware.feita,
        motivo=ato.motivo,
    )
    await _o_disco_guarda_o_ato(daemon, ato)
    return ato


async def _o_disco_guarda_o_ato(daemon: DaemonProtocol, ato: AtoDoMicrofone) -> None:
    if not (ato.canal_no_sistema.feita or ato.firmware.feita):
        logger.info("mic_ato_nao_gravado", uniq=ato.uniq, motivo="nada_ficou_de_pe")
        return
    from hefesto_dualsense4unix.utils.maquina import (
        chave_do_controle,
        gravar_o_mudo_do_microfone,
    )

    chave = chave_do_controle(str(ato.uniq or ""))
    if chave is None:
        logger.info("mic_ato_nao_gravado", uniq=ato.uniq, motivo="sem_endereco_de_controle")
        return
    mudo = not ato.ligado
    try:
        gravou = await _o_fio_de_fundo(daemon)(gravar_o_mudo_do_microfone, chave, mudo)
    except Exception as exc:
        logger.warning("mic_ato_nao_gravado", uniq=chave, motivo="erro", err=str(exc))
        return
    if gravou:
        logger.info("mic_mudo_gravado_no_controle", uniq=chave, mudo=mudo)
    else:
        logger.info("mic_ato_nao_gravado", uniq=chave, motivo="o_disco_recusou")


async def _metade_do_canal(
    daemon: DaemonProtocol, uniq: str, ligado: bool
) -> tuple[MetadeDoAto, str | None]:
    antes = palavra_no_ar(uniq)
    dizer_no_ar(uniq, ligado)
    resultado = await _eleger_ou_devolver(daemon, uniq, not ligado)
    if resultado is None:
        _devolver_a_palavra(uniq, antes, ligado)
        return (
            MetadeDoAto(False, "o canal deste controle não foi tocado"),
            None,
        )
    if not resultado.ok:
        _devolver_a_palavra(uniq, antes, ligado)
    return (
        MetadeDoAto(bool(resultado.ok), "" if resultado.ok else resultado.motivo),
        resultado.ativo,
    )


def _devolver_a_palavra(uniq: str, antes: bool | None, ligado: bool) -> None:
    if not ligado:
        return
    if antes is None:
        esquecer_a_palavra(uniq)
    else:
        dizer_no_ar(uniq, antes)
    logger.info("mic_da_mesa_palavra_desfeita", uniq=uniq, voltou_para=antes)


async def _metade_do_firmware(
    daemon: DaemonProtocol,
    uniq: str,
    ligado: bool,
    *,
    recado: bool = True,
    escrita_em_voo: bool = False,
) -> MetadeDoAto:
    mudo_desejado = not ligado
    controller = getattr(daemon, "controller", None)
    leitor = getattr(controller, "audio_status_for", None)
    estado: Any = None
    if callable(leitor):
        with contextlib.suppress(Exception):
            estado = leitor(uniq)
    mudo_agora = estado.get("mic_mudo") if isinstance(estado, dict) else None
    if (
        not escrita_em_voo
        and isinstance(mudo_agora, bool)
        and mudo_agora == mudo_desejado
        and _a_posse_nao_desdiz(controller, uniq, mudo_desejado)
    ):
        return MetadeDoAto(True)
    setter = getattr(controller, "set_microphone_mute", None)
    if not callable(setter):
        return MetadeDoAto(
            False, "este controle não expõe o mudo do microfone ao Hefesto"
        )
    ok = False
    with contextlib.suppress(Exception):
        ok = bool(await daemon._run_blocking(_mutar, setter, mudo_desejado, uniq))
    if not ok:
        return MetadeDoAto(False, MOTIVO_FIRMWARE_REPRESADO)
    _agendar_a_devolucao_da_posse(daemon, uniq, mudo_desejado, recado=recado)
    return MetadeDoAto(True)


def _a_posse_nao_desdiz(controller: Any, uniq: str, mudo_desejado: bool) -> bool:
    leitor = getattr(controller, "microphone_mute_for", None)
    if not callable(leitor):
        return True
    posse: Any = None
    with contextlib.suppress(Exception):
        posse = leitor(uniq)
    return posse is None or (isinstance(posse, bool) and posse == mudo_desejado)


def _a_posse_ainda_e_deste_ato(controller: Any, uniq: str, mudo_desejado: bool) -> bool:
    leitor = getattr(controller, "microphone_mute_for", None)
    if not callable(leitor):
        return True
    posse: Any = None
    with contextlib.suppress(Exception):
        posse = leitor(uniq)
    return isinstance(posse, bool) and posse == mudo_desejado


def _mutar(setter: Any, muted: bool | None, uniq: str) -> bool:
    return bool(setter(muted, uniq=uniq))


def _agendar_a_devolucao_da_posse(
    daemon: DaemonProtocol, uniq: str, mudo_desejado: bool, *, recado: bool = True
) -> None:
    with contextlib.suppress(Exception):
        task = asyncio.create_task(
            _confirmar_e_devolver(daemon, uniq, mudo_desejado, recado=recado),
            name=f"mic_ato_confirma_{uniq}",
        )
        daemon._tasks.append(task)


async def _confirmar_e_devolver(
    daemon: DaemonProtocol, uniq: str, mudo_desejado: bool, *, recado: bool = True
) -> None:
    controller = getattr(daemon, "controller", None)
    leitor = getattr(controller, "audio_status_for", None)
    devolver = getattr(controller, "set_microphone_mute", None)
    if not (callable(leitor) and callable(devolver)):
        return
    esperou = 0.0
    while esperou < CONFIRMACAO_DO_MUDO_S:
        await asyncio.sleep(PASSO_DA_CONFIRMACAO_S)
        esperou += PASSO_DA_CONFIRMACAO_S
        if daemon._is_stopping():
            return
        if not _a_posse_ainda_e_deste_ato(controller, uniq, mudo_desejado):
            logger.info("mic_ato_superado", uniq=uniq, mudo_desejado=mudo_desejado)
            return
        estado: Any = None
        with contextlib.suppress(Exception):
            estado = leitor(uniq)
        lido = estado.get("mic_mudo") if isinstance(estado, dict) else None
        if isinstance(lido, bool) and lido == mudo_desejado:
            with contextlib.suppress(Exception):
                await daemon._run_blocking(_mutar, devolver, None, uniq)
            logger.info(
                "mic_ato_posse_devolvida", uniq=uniq, esperou_s=round(esperou, 2)
            )
            return
    logger.info("mic_ato_represado", uniq=uniq, mudo_desejado=mudo_desejado)
    if not recado:
        return
    with contextlib.suppress(Exception):
        recado_do_microfone.anotar(
            daemon,
            uniq,
            gesto="recusa",
            ok=False,
            motivo=MOTIVO_FIRMWARE_REPRESADO,
        )


MOTIVO_FIRMWARE_REPRESADO: Final[str] = (
    "o microfone foi ligado no canal deste controle, mas o Hefesto não "
    "conseguiu escrever o mudo no aparelho — enquanto um jogo estiver com o "
    "controle (Modo Nativo) quem manda no plástico é ele, e o pedido fica "
    "guardado até o Hefesto poder escrever"
)


async def _eleger_ou_devolver(
    daemon: DaemonProtocol, uniq: str, mudo: bool
) -> ResultadoDaEleicao:
    eleitor = _eleitor(daemon)
    dono_antes = eleitor.eleito
    no_ar = _no_ar_da_sessao(daemon)
    fora_do_padrao = not _mesmo_controle(eleitor.eleito, uniq)
    if mudo:
        if fora_do_padrao and not no_ar.esta(uniq):
            dono = eleitor.eleito
            mesa = recado_do_microfone.mesa_de_agora(daemon)
            if dono is not None and mesa and dono not in mesa:
                dono = None
            recusa = recusa_de_quem_nao_elegeu(dono)
            logger.info(
                "mic_da_mesa_mudo_de_quem_nao_elegeu",
                uniq=uniq,
                eleito=eleitor.eleito,
                dono_na_mesa=dono,
                motivo=recusa.motivo,
            )
            recado_do_microfone.anotar(
                daemon,
                uniq,
                gesto="recusa",
                ok=False,
                motivo=recusa.motivo,
                eleito=dono,
            )
            acender_outro = getattr(daemon.controller, "set_mic_led", None)
            if callable(acender_outro):
                await daemon._run_blocking(_acender, acender_outro, False, uniq)
            return recusa
        resultado: ResultadoDaEleicao
        if fora_do_padrao:
            resultado = ResultadoDaEleicao(ok=True)
        else:
            resultado = await _passar_o_padrao_ou_devolver(daemon, eleitor, no_ar, uniq)
        aceso = _mesmo_controle(eleitor.eleito, uniq)
        if not aceso:
            no_ar.saiu(uniq)
    else:
        conectados = _uniqs_conectados(daemon)
        resultado = await _escolher_na_vez(
            daemon, eleitor.eleger_o_controle, uniq, conectados
        )
        aceso = bool(resultado.ok)
        if resultado.ok:
            no_ar.entrou(uniq)
    logger.info(
        "mic_da_mesa_eleicao",
        uniq=uniq,
        mudo=mudo,
        ok=resultado.ok,
        ativo=resultado.ativo,
        motivo=resultado.motivo,
    )
    recado_do_microfone.anotar(
        daemon,
        uniq,
        gesto="devolver" if mudo else "eleger",
        ok=bool(resultado.ok),
        motivo=resultado.motivo,
        ativo=resultado.ativo,
        eleito=eleitor.eleito,
    )
    acender = getattr(daemon.controller, "set_mic_led", None)
    if callable(acender):
        await daemon._run_blocking(_acender, acender, aceso, uniq)
        await _apagar_a_luz_de_quem_perdeu_o_canal(
            daemon, acender, dono_antes=dono_antes, quem_tocou=uniq, eleitor=eleitor
        )
    return resultado


async def _apagar_a_luz_de_quem_perdeu_o_canal(
    daemon: DaemonProtocol,
    acender: Any,
    *,
    dono_antes: str | None,
    quem_tocou: str,
    eleitor: Any,
) -> None:
    antes = norm_mac(dono_antes) or dono_antes
    tocou = norm_mac(quem_tocou) or quem_tocou
    eleito_agora = norm_mac(eleitor.eleito) or eleitor.eleito
    if dono_antes is None or antes == tocou:
        return
    if eleito_agora == antes:
        return
    if _no_ar_da_sessao(daemon).esta(dono_antes):
        logger.info(
            "mic_da_mesa_ex_dono_continua_no_ar",
            ex_dono=dono_antes,
            por=quem_tocou,
            eleito_agora=eleitor.eleito,
        )
        return
    logger.info(
        "mic_da_mesa_luz_do_ex_dono_apagada",
        ex_dono=dono_antes,
        por=quem_tocou,
        eleito_agora=eleitor.eleito,
    )
    esquecer_a_palavra(dono_antes)
    await daemon._run_blocking(_acender, acender, False, dono_antes)


def _acender(acender: Any, aceso: bool, uniq: str) -> None:
    try:
        acender(aceso, uniq=uniq)
    except TypeError:
        logger.warning("mic_da_mesa_led_sem_endereco", uniq=uniq)
        acender(aceso)


def _a_consulta_ainda_vale(daemon: DaemonProtocol, uniq: str | None) -> bool:
    if daemon._is_stopping() is True:
        return False
    mesa = recado_do_microfone.mesa_de_agora(daemon) if uniq else None
    return mesa is None or any(_mesmo_controle(uniq, m) for m in mesa)


def _eleitor(daemon: DaemonProtocol) -> Any:
    eleitor = getattr(daemon, "_eleitor_de_microfone", None)
    if eleitor is None:
        eleitor = EleitorDeMicrofone(
            ainda_vale=functools.partial(_a_consulta_ainda_vale, daemon)
        )
        daemon._eleitor_de_microfone = eleitor  # type: ignore[attr-defined]
    return eleitor


def _uniqs_conectados(daemon: DaemonProtocol) -> list[str]:
    descrever = getattr(daemon.controller, "describe_controllers", None)
    if not callable(descrever):
        return []
    try:
        itens = descrever()
    except Exception:  # pragma: no cover
        return []
    out: list[str] = []
    for item in itens if isinstance(itens, list) else []:
        uniq = item.get("uniq") if isinstance(item, dict) else None
        if isinstance(uniq, str) and uniq:
            out.append(uniq)
    return out


def _mesmo_controle(a: str | None, b: str | None) -> bool:
    if not a or not b:
        return False
    return (norm_mac(a) or a) == (norm_mac(b) or b)


class MicrofonesNoAr:
    LEITURAS_SEM_CANAL_ATE_SAIR: int = 2

    def __init__(self) -> None:
        self._ordem: list[str] = []
        self._sem_canal: dict[str, int] = {}
        self._canal_visto: set[str] = set()

    @staticmethod
    def _chave(uniq: str) -> str:
        return norm_mac(uniq) or uniq

    def entrou(self, uniq: str) -> None:
        chave = self._chave(uniq)
        self._ordem = [u for u in self._ordem if self._chave(u) != chave]
        self._ordem.append(uniq)
        self._sem_canal.pop(chave, None)
        self._canal_visto.discard(chave)

    def saiu(self, uniq: str) -> bool:
        chave = self._chave(uniq)
        antes = len(self._ordem)
        self._ordem = [u for u in self._ordem if self._chave(u) != chave]
        self._sem_canal.pop(chave, None)
        self._canal_visto.discard(chave)
        return len(self._ordem) != antes

    def esta(self, uniq: str | None) -> bool:
        if not uniq:
            return False
        chave = self._chave(uniq)
        return any(self._chave(u) == chave for u in self._ordem)

    def todos(self) -> list[str]:
        return list(self._ordem)

    def do_mais_novo_ao_mais_velho(self, exceto: str) -> list[str]:
        chave = self._chave(exceto)
        return [u for u in reversed(self._ordem) if self._chave(u) != chave]

    def anotar_leitura(
        self, uniq: str, publicado: bool | None, *, na_mesa: bool | None = None
    ) -> bool:
        chave = self._chave(uniq)
        if publicado is None:
            return False
        if publicado:
            self._sem_canal.pop(chave, None)
            self._canal_visto.add(chave)
            return False
        if na_mesa is not False and chave not in self._canal_visto:
            return False
        vezes = self._sem_canal.get(chave, 0) + 1
        self._sem_canal[chave] = vezes
        return vezes >= self.LEITURAS_SEM_CANAL_ATE_SAIR


def _no_ar_da_sessao(daemon: Any) -> MicrofonesNoAr:
    no_ar = getattr(daemon, "_microfones_no_ar", None)
    if not isinstance(no_ar, MicrofonesNoAr):
        no_ar = MicrofonesNoAr()
        daemon._microfones_no_ar = no_ar
    return no_ar


def _o_firmware_esta_mudo(daemon: DaemonProtocol, uniq: str) -> bool:
    leitor = getattr(getattr(daemon, "controller", None), "audio_status_for", None)
    if not callable(leitor):
        return False
    try:
        estado = leitor(uniq)
    except Exception:
        logger.debug("mic_nascimento_leitura_do_mudo_falhou", exc_info=True)
        return False
    mudo = estado.get("mic_mudo") if isinstance(estado, dict) else None
    return mudo is True


async def _o_controle_pede_silencio(daemon: DaemonProtocol, uniq: str) -> bool:
    controller = getattr(daemon, "controller", None)
    if controller is None:
        return False
    try:
        from hefesto_dualsense4unix.profiles.manager import ProfileManager

        manager = ProfileManager(controller=controller)
        correr = getattr(daemon, "_run_blocking", None)
        if callable(correr):
            return bool(await correr(manager.o_controle_pede_silencio, uniq))
        return bool(manager.o_controle_pede_silencio(uniq))
    except Exception:
        logger.debug("mic_nascimento_leitura_do_mudo_do_controle_falhou", exc_info=True)
        return False


def _fila_do_nascimento(daemon: Any) -> asyncio.Lock:
    fila = getattr(daemon, "_fila_do_nascimento_do_mic", None)
    if not isinstance(fila, asyncio.Lock):
        fila = asyncio.Lock()
        daemon._fila_do_nascimento_do_mic = fila
    return fila


async def nascer_no_ar(daemon: DaemonProtocol, uniq: str) -> bool:
    if not uniq or not norm_mac(str(uniq)):
        logger.debug("mic_nascimento_sem_endereco", uniq=uniq)
        return False
    async with _fila_do_nascimento(daemon):
        return await _nascer_no_ar_na_vez(daemon, uniq)


def _o_usuario_desligou_este_microfone(daemon: DaemonProtocol, uniq: str) -> bool:
    from hefesto_dualsense4unix.daemon.subsystems.bt_mic import uniqs_negados

    chave = norm_mac(str(uniq)) or ""
    return bool(chave) and chave in uniqs_negados(getattr(daemon, "config", None))


def _a_escolha_gravada_e_deste_controle(uniq: str, conectados: list[str]) -> str | None:
    from hefesto_dualsense4unix.core import system_check
    from hefesto_dualsense4unix.integrations import eleicao_de_microfone
    from hefesto_dualsense4unix.integrations.fontes_de_captura import (
        escolher_fonte,
        fontes_dualsense,
        identidade_no_nome,
    )

    gravada = system_check.fonte_configurada_do_wireplumber()
    if not gravada or not fontes_dualsense(f"0\t{gravada}"):
        return None
    mesa = [*(c for c in conectados if c and not _mesmo_controle(c, uniq)), uniq]
    usb = None if identidade_no_nome(gravada) else eleicao_de_microfone.casamento_usb_agora(mesa)
    return gravada if escolher_fonte([gravada], uniq, mesa, usb) == gravada else None


async def _a_escolha_gravada_e_deste(daemon: DaemonProtocol, uniq: str) -> str | None:
    correr = _o_fio_de_fundo(daemon)
    conectados = recado_do_microfone.mesa_de_agora(daemon) or []
    try:
        if callable(correr):
            gravada = await correr(_a_escolha_gravada_e_deste_controle, uniq, conectados)
        else:
            gravada = _a_escolha_gravada_e_deste_controle(uniq, conectados)
    except Exception as exc:
        logger.debug("mic_nascimento_escolha_gravada_ilegivel", uniq=uniq, err=str(exc))
        return None
    return gravada if isinstance(gravada, str) and gravada else None


async def _nascer_no_ar_na_vez(daemon: DaemonProtocol, uniq: str) -> bool:
    if _o_usuario_desligou_este_microfone(daemon, uniq):
        logger.info("mic_nasce_calado_por_recusa", uniq=uniq)
        dizer_no_ar(uniq, False)
        return False
    if await _o_controle_pede_silencio(daemon, uniq):
        logger.info("mic_nasce_calado_pelo_controle", uniq=uniq)
        dizer_no_ar(uniq, False)
        return False
    if _o_firmware_esta_mudo(daemon, uniq):
        logger.info("mic_nasce_calado_por_gesto", uniq=uniq)
        dizer_no_ar(uniq, False)
        return False
    no_ar = _no_ar_da_sessao(daemon)
    eleitor = _eleitor(daemon)
    adotado = None
    if eleitor.eleito is None:
        adotado = await _a_escolha_gravada_e_deste(daemon, uniq)
        if adotado:
            eleitor.eleito = uniq
            eleitor.fonte_do_eleito = adotado
    dizer_no_ar(uniq, True)
    if not no_ar.esta(uniq):
        no_ar.entrou(uniq)
    logger.info("mic_nasceu_no_ar", uniq=uniq, padrao_da_maquina=False, adotado=bool(adotado),
                feito=True)
    return True


_NASCIMENTOS_EM_VOO: set[asyncio.Task[bool]] = set()


async def _nascimento_best_effort(daemon: DaemonProtocol, uniq: str) -> bool:
    try:
        return await nascer_no_ar(daemon, uniq)
    except Exception:
        logger.warning("mic_nascimento_falhou", uniq=uniq, exc_info=True)
        return False


def agendar_o_nascimento_do_microfone(
    daemon: DaemonProtocol, *, uniq: str | None
) -> asyncio.Task[bool] | None:
    if not uniq:
        return None
    try:
        laco = asyncio.get_running_loop()
    except RuntimeError:
        logger.debug("mic_nascimento_sem_laco", uniq=uniq)
        return None
    tarefa = laco.create_task(_nascimento_best_effort(daemon, uniq))
    _NASCIMENTOS_EM_VOO.add(tarefa)
    tarefa.add_done_callback(_NASCIMENTOS_EM_VOO.discard)
    return tarefa


def _quem_herda_o_padrao(
    daemon: DaemonProtocol, no_ar: MicrofonesNoAr, *, exceto: str | None
) -> list[str]:
    ordem = (
        no_ar.do_mais_novo_ao_mais_velho(exceto)
        if exceto
        else list(reversed(no_ar.todos()))
    )
    if not ordem:
        return []
    mesa = recado_do_microfone.mesa_de_agora(daemon)
    if not mesa:
        return ordem
    return [u for u in ordem if any(_mesmo_controle(u, m) for m in mesa)]


async def _passar_o_padrao_ou_devolver(
    daemon: DaemonProtocol, eleitor: Any, no_ar: MicrofonesNoAr, uniq: str
) -> ResultadoDaEleicao:
    ordem = _quem_herda_o_padrao(daemon, no_ar, exceto=uniq)
    conectados = _uniqs_conectados(daemon) if ordem else []
    resultado: ResultadoDaEleicao = await _escolher_na_vez(
        daemon, eleitor.passar_o_padrao, ordem, conectados, uniq
    )
    return resultado


def _o_herdeiro_e_de_quem_esta_no_ar(
    herdeiro: str, no_ar: list[str], mesa: list[str]
) -> bool | None:
    from hefesto_dualsense4unix.integrations import eleicao_de_microfone
    from hefesto_dualsense4unix.integrations.fontes_de_captura import (
        escolher_fonte,
        identidade_no_nome,
    )

    if not no_ar:
        return False
    todos = list(mesa) or list(no_ar)
    usb = None
    if not identidade_no_nome(herdeiro):
        usb = eleicao_de_microfone.casamento_usb_agora(todos)
        if usb is None:
            return None
    return any(escolher_fonte([herdeiro], uniq, todos, usb) == herdeiro for uniq in no_ar)


async def passar_o_padrao_do_no_morto(
    daemon: DaemonProtocol,
    eleitor: Any,
    herdeiro: str | None,
    *,
    herdeiro_e_de_controle: bool,
) -> ResultadoDaEleicao | None:
    no_ar = _no_ar_da_sessao(daemon)
    if herdeiro_e_de_controle and herdeiro:
        mesa = recado_do_microfone.mesa_de_agora(daemon) or []
        do_ar: bool | None = await _o_fio_de_fundo(daemon)(
            _o_herdeiro_e_de_quem_esta_no_ar, herdeiro, no_ar.todos(), list(mesa)
        )
        if do_ar is not False:
            logger.info(
                "mic_da_mesa_herdeiro_fica",
                herdeiro=herdeiro,
                no_ar=do_ar,
            )
            return None
    ordem = _quem_herda_o_padrao(daemon, no_ar, exceto=None)
    conectados = _uniqs_conectados(daemon) if ordem else []
    resultado: ResultadoDaEleicao = await _escolher_na_vez(
        daemon, eleitor.passar_o_padrao, ordem, conectados
    )
    return resultado


async def _ler_o_canal_deste(daemon: DaemonProtocol, uniq: str) -> dict[str, Any]:
    lido: dict[str, Any] = await _o_fio_de_fundo(daemon)(_ler_o_canal, uniq)
    if lido.get("fonte") and _no_ar_da_sessao(daemon).esta(uniq):
        lido["canal_ativo"] = True
    return lido


async def _conferir_quem_saiu_do_ar(daemon: DaemonProtocol, uniqs: list[str]) -> list[str]:
    no_ar = _no_ar_da_sessao(daemon)
    if not no_ar.todos():
        return []
    try:
        from hefesto_dualsense4unix.integrations.eleicao_de_microfone import (
            canal_publicado,
        )

        mesa = recado_do_microfone.mesa_de_agora(daemon)
        sairam: list[str] = []
        for uniq in no_ar.todos():
            na_mesa = any(_mesmo_controle(uniq, m) for m in mesa) if mesa else None
            lido = next(
                (v for k, v in _CANAL_POR_UNIQ.items() if _mesmo_controle(k, uniq)), None
            )
            publicado: bool | None
            if na_mesa is False:
                publicado = False
            elif isinstance(lido, dict) and lido.get("fonte"):
                publicado = True
            else:
                resposta = await _o_fio_de_fundo(daemon)(canal_publicado, uniq, list(uniqs))
                publicado = resposta if isinstance(resposta, bool) else None
            if not no_ar.anotar_leitura(uniq, publicado, na_mesa=na_mesa):
                continue
            no_ar.saiu(uniq)
            esquecer_a_palavra(uniq)
            acender = getattr(daemon.controller, "set_mic_led", None)
            if na_mesa is not False and callable(acender):
                await daemon._run_blocking(_acender, acender, False, uniq)
            logger.info("mic_da_mesa_saiu_do_ar_de_fato", uniq=uniq, na_mesa=na_mesa)
            sairam.append(uniq)
        return sairam
    except Exception as exc:
        logger.warning("mic_da_mesa_conferencia_do_ar_falhou", err=str(exc))
        return []


def _pulsos_de_falha() -> list[tuple[tuple[int, int, int], float]]:
    return [
        (COR_AVISO_RISCO, PULSO_SEG),
        ((0, 0, 0), PULSO_SEG),
        (COR_AVISO_RISCO, PULSO_SEG),
        ((0, 0, 0), PULSO_SEG),
        (COR_AVISO_RISCO, PULSO_SEG * 3),
    ]


def mascara_atual(daemon: DaemonProtocol, uniq: str | None = None) -> str:
    del uniq
    from hefesto_dualsense4unix.integrations.virtual_pad import (
        CAMINHO_DUALSENSE,
        caminho_do_vpad,
        modo_do_par,
    )
    from hefesto_dualsense4unix.integrations.virtual_pad import MODOS as MODOS_UNICOS

    cfg = getattr(daemon, "config", None)
    escolhido = getattr(cfg, "gamepad_caminho", None)
    pad = getattr(daemon, "_gamepad_device", None)
    vivo = getattr(pad, "flavor", None)
    if vivo not in MODOS_UNICOS:
        return modo_do_par(escolhido, getattr(cfg, "gamepad_flavor", None))
    if caminho_do_vpad(pad) == CAMINHO_DUALSENSE:
        return modo_do_par(CAMINHO_DUALSENSE, vivo)
    return modo_do_par(escolhido, vivo)


_O_QUE_O_CANAL_LE: tuple[str, ...] = ("sources", "server")

_MARCA_DO_CANAL: list[int | None] = [None]


async def _esperar_o_som_mudar(
    prazo: float, daemon: Any = None, sino: asyncio.Event | None = None
) -> None:
    from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

    armado = getattr(daemon, "_canal_conferir_em", None)
    if isinstance(armado, float):
        prazo = min(prazo, max(0.0, armado - asyncio.get_running_loop().time()))
        _armar_a_conferencia(daemon, None)
    vista = _MARCA_DO_CANAL[0]
    if vista is None:
        vista = RETRATO.marca(_O_QUE_O_CANAL_LE)
    if sino is None:
        _MARCA_DO_CANAL[0] = await RETRATO.esperar_async(vista, prazo, _O_QUE_O_CANAL_LE)
        return
    if not sino.is_set():
        espera = asyncio.ensure_future(RETRATO.esperar_async(vista, prazo, _O_QUE_O_CANAL_LE))
        acorde = asyncio.ensure_future(sino.wait())
        try:
            await asyncio.wait({espera, acorde}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            espera.cancel()
            acorde.cancel()
    sino.clear()
    _MARCA_DO_CANAL[0] = RETRATO.marca(_O_QUE_O_CANAL_LE)


def _armar_a_conferencia(daemon: Any, hora: float | None) -> None:
    armado = getattr(daemon, "_canal_conferir_em", None)
    if hora is not None and isinstance(armado, float) and armado <= hora:
        return
    try:
        daemon._canal_conferir_em = hora
    except (AttributeError, TypeError) as exc:
        logger.debug("canal_do_mic_sem_hora", err=str(exc))


async def _conferir_no_prazo(daemon: Any, uniqs: list[str]) -> list[str]:
    agora = asyncio.get_running_loop().time()
    conferido = getattr(daemon, "_canal_conferido_em", None)
    if isinstance(conferido, float) and agora - conferido < CONFERE_O_AR_S:
        _armar_a_conferencia(daemon, conferido + CONFERE_O_AR_S)
        return []
    with contextlib.suppress(Exception):
        daemon._canal_conferido_em = agora
    sairam = await _conferir_quem_saiu_do_ar(daemon, uniqs)
    no_ar = getattr(daemon, "_microfones_no_ar", None)
    if isinstance(no_ar, MicrofonesNoAr) and no_ar._sem_canal:
        _armar_a_conferencia(daemon, agora + CONFERE_O_AR_S)
    return sairam


def _mudo_pelo_retrato(fonte: str) -> _sp.CompletedProcess[str] | None:
    from hefesto_dualsense4unix.integrations import retrato_do_som

    pergunta = ["pactl", "get-source-mute", fonte]
    resposta = retrato_do_som.responder(pergunta)
    if resposta is None:
        return None
    if isinstance(resposta, str):
        return _sp.CompletedProcess(pergunta, 0, stdout=resposta, stderr="")
    return _sp.CompletedProcess(pergunta, 1, stdout="", stderr="")


_MUDO_DO_JOGO: dict[str, tuple[float, bool]] = {}


def _instante_da_borda(em: Any) -> float | None:
    if isinstance(em, (int, float)) and not isinstance(em, bool):
        return float(em)
    return None


def _a_resposta_do_jogo(uniq: str, em_da_borda: float | None) -> bool | None:
    from hefesto_dualsense4unix.daemon.subsystems.luz_do_mic import chave_do_mic

    chave = chave_do_mic(uniq)
    pedido = _MUDO_DO_JOGO.get(chave) if chave else None
    if pedido is None or em_da_borda is None:
        return None
    quando, mudo = pedido
    return mudo if quando >= em_da_borda else None


async def o_jogo_pede_o_mudo(
    daemon: DaemonProtocol, uniq: str, mudo: bool, em: float
) -> MetadeDoAto | None:
    from hefesto_dualsense4unix.daemon.subsystems.luz_do_mic import (
        chave_do_mic,
        quando_a_pessoa_mandou,
    )

    chave = chave_do_mic(uniq) or uniq
    _MUDO_DO_JOGO[chave] = (em, bool(mudo))
    quando_mandou = quando_a_pessoa_mandou(uniq)
    if quando_mandou is not None and em < quando_mandou:
        logger.info("mic_mudo_do_jogo_velho", uniq=chave, mudo=mudo)
        return None
    if mudo:
        dizer_no_ar(chave, False)
    elif palavra_no_ar(chave) is False:
        esquecer_a_palavra(chave)
    firmware = await _metade_do_firmware(
        daemon, chave, not mudo, recado=False
    )
    logger.info("mic_mudo_do_jogo", uniq=chave, mudo=mudo, feito=firmware.feita)
    return firmware


async def mic_do_jogo_loop(daemon: DaemonProtocol) -> None:
    from hefesto_dualsense4unix.core.events import EventTopic
    from hefesto_dualsense4unix.daemon.subsystems.luz_do_mic import chave_do_mic

    queue = daemon.bus.subscribe(EventTopic.MIC_DO_JOGO)
    try:
        while not daemon._is_stopping():
            payload = await queue.get()
            if not isinstance(payload, dict):
                continue
            chave = chave_do_mic(payload.get("uniq"))
            if chave is None:
                continue
            if payload.get("solta"):
                _MUDO_DO_JOGO.pop(chave, None)
                continue
            mudo = payload.get("mudo")
            if not isinstance(mudo, bool):
                continue
            em = _instante_da_borda(payload.get("em"))
            try:
                await o_jogo_pede_o_mudo(
                    daemon, chave, mudo, em if em is not None else _relogio()
                )
            except Exception as exc:
                logger.warning("mic_mudo_do_jogo_falhou", uniq=chave, err=str(exc))
    finally:
        daemon.bus.unsubscribe(EventTopic.MIC_DO_JOGO, queue)


def _a_mesa_vazia_esquece_o_canal(daemon: Any) -> None:
    _CANAL_POR_UNIQ.clear()
    with contextlib.suppress(Exception):
        daemon._canal_conferido_em = None
    _armar_a_conferencia(daemon, None)


_NADA_DO_GESTO = "nada"


def _de_quem(quem: str | None) -> dict[str, str]:
    return {"de": quem} if quem else {}


def _o_ps_do_computador(daemon: Any) -> Any:
    from hefesto_dualsense4unix.core import acoes_do_gesto as ag

    return ag.tabela(getattr(daemon, "_maquina", None))[ag.GESTO_DO_PS]


def _jogo_aberto_agora() -> int | None:
    try:
        from hefesto_dualsense4unix.profiles.autoswitch import jogo_do_wrapper_vivo

        return jogo_do_wrapper_vivo()
    except Exception as exc:
        logger.debug("jogo_aberto_ilegivel", err=str(exc))
        return None


def _o_laco_de_agora() -> asyncio.AbstractEventLoop | None:
    try:
        return asyncio.get_running_loop()
    except RuntimeError:
        return None


def _o_ato_do_ps_para_o_fio(
    daemon: Any, quem_atende: list[Any], do_computador: Any
) -> dict[str, Any]:
    from hefesto_dualsense4unix.daemon.subsystems.poll import quem_segura_os_atalhos

    if quem_atende[0] is None:
        quem_atende[0] = _AtosDoGesto(daemon)
    return {
        "atos": quem_atende[0],
        "escolha": do_computador,
        "quem": quem_segura_os_atalhos(daemon),
        "laco": _o_laco_de_agora(),
        "contexto": contextvars.copy_context(),
    }


class _AtosDoGesto:
    def __init__(self, daemon: Any) -> None:
        self.daemon = daemon
        self._tarefas: set[asyncio.Task[Any]] = set()
        trava_do_ciclo = asyncio.Lock()
        self._corrotinas: dict[str, Any] = {
            "perfil_seguinte": build_profile_cycle_callback(daemon, +1, trava_do_ciclo),
            "perfil_anterior": build_profile_cycle_callback(daemon, -1, trava_do_ciclo),
            "modo_seguinte": build_next_bridge_callback(daemon),
        }
        self._fios: dict[str, fora_do_servico.FioDeTrabalho] = {}

    def escolha(self, gesto: str) -> Any:
        return self._tabela()[gesto]

    def resumo(self) -> dict[str, str]:
        return {g: e.faz for g, e in self._tabela().items()}

    def _tabela(self) -> dict[str, Any]:
        from hefesto_dualsense4unix.core import acoes_do_gesto as ag

        return ag.tabela(getattr(self.daemon, "_maquina", None), _extensoes_com_gesto(self.daemon))

    def _fio(self, gesto: str) -> fora_do_servico.FioDeTrabalho:
        fio = self._fios.get(gesto)
        if fio is None:
            fio = self._fios[gesto] = fora_do_servico.FioDeTrabalho(
                f"hefesto-gesto-{gesto}",
                ao_falhar=lambda erro: logger.warning(
                    "gesto_falhou", gesto=gesto, err=str(erro)),
            )
        return fio

    def callback(self, gesto: str) -> Any:
        from hefesto_dualsense4unix.daemon.subsystems.poll import quem_segura_os_atalhos

        def _ato() -> Any:
            escolha = self.escolha(gesto)
            quem = quem_segura_os_atalhos(self.daemon)
            logger.info("gesto_fez", gesto=gesto, acao=escolha.faz, **_de_quem(quem))
            return self.fazer(gesto, escolha, quem)

        _ato.__name__ = f"ato_do_gesto_{gesto}"
        return _ato

    def saida(self) -> Any:
        from hefesto_dualsense4unix.core import acoes_do_gesto as ag
        from hefesto_dualsense4unix.daemon.subsystems.poll import quem_segura_os_atalhos

        gesto = ag.GESTO_DE_SEGURAR
        escolha = self.escolha(gesto)
        faz = escolha.faz
        if faz in (ag.NADA, ag.TRAVAR_A_NAVEGACAO, *ag.VALEM_COM_O_JOGO):
            quem = quem_segura_os_atalhos(self.daemon)
            logger.info("gesto_fez", gesto=gesto, acao=faz, **_de_quem(quem))
            return self.fazer(gesto, escolha, quem)
        if getattr(self.daemon, "_native_mode", False) is True:
            logger.info("gesto_calado_no_nativo", gesto=gesto, acao=faz)
            return None
        if getattr(self.daemon, "display_authority", None) == "game":
            logger.info("hotkey_ps_solo_skip_jogo_vivo", sinal="autoridade", gesto=gesto)
            return None
        ato = _o_ato_do_ps_para_o_fio(self.daemon, [self], escolha)
        if not self._fio(gesto).disparar(
                lambda: _a_acao_da_maquina(faz, None, gesto=gesto, **ato)):
            logger.info("gesto_em_voo", gesto=gesto, acao=faz)
        return None

    def fazer(self, gesto: str, escolha: Any, quem: str | None) -> Any:
        faz = escolha.faz
        if faz == _NADA_DO_GESTO:
            return None
        if faz == "travar_a_navegacao":
            from hefesto_dualsense4unix.daemon.subsystems.navegacao_interna import (
                alternar_pelo_gesto,
            )

            alternar_pelo_gesto(self.daemon, quem)
            return None
        if faz != "modo_seguinte" and getattr(self.daemon, "_native_mode", False) is True:
            logger.info("gesto_calado_no_nativo", gesto=gesto, acao=faz)
            return None
        from hefesto_dualsense4unix.core.acoes_do_gesto import extensao_do_ato

        mod_id = extensao_do_ato(faz)
        if mod_id is not None:
            _avisar_a_extensao(self.daemon, gesto, mod_id, quem)
            return None
        if faz == "suspender_mouse_e_teclado":
            self.daemon.set_emulation_suppressed(motor=True)
            return None
        if faz == "sair_do_modo_jogo":
            self.daemon.set_emulation_suppressed(False)
            return None
        corrotina = self._corrotinas.get(faz)
        if corrotina is not None:
            return corrotina()
        if not self._fio(gesto).disparar(lambda: self.fazer_no_fio(gesto, escolha, quem)):
            logger.info("gesto_em_voo", gesto=gesto, acao=faz)
        return None

    def fazer_no_fio(self, gesto: str, escolha: Any, quem: str | None) -> None:
        faz = escolha.faz
        if faz == "abrir_a_steam":
            from hefesto_dualsense4unix.integrations.steam_launcher import open_or_focus_steam

            open_or_focus_steam()
            return
        ato_da_bandeja = _ATO_DA_BANDEJA.get(faz)
        if ato_da_bandeja is not None:
            _abrir_o_ato_da_bandeja(ato_da_bandeja, gesto)
            return
        if faz == "script":
            _rodar_o_script_do_gesto(self.daemon, gesto, escolha.script, quem)
            return
        logger.warning("gesto_sem_atendente", gesto=gesto, acao=faz)

    def fazer_pelo_ps(
        self,
        faz: str,
        escolha: Any,
        quem: str | None,
        laco: asyncio.AbstractEventLoop | None,
        contexto: contextvars.Context | None,
        gesto: str = "ps",
    ) -> None:
        from hefesto_dualsense4unix.core import acoes_do_gesto as ag

        if faz not in self._corrotinas and ag.extensao_do_ato(faz) is None and faz not in (
            "suspender_mouse_e_teclado", "sair_do_modo_jogo", "travar_a_navegacao"
        ):
            self.fazer_no_fio(gesto, escolha, quem)
            return
        ctx = contexto if contexto is not None else contextvars.copy_context()

        def _no_laco() -> None:
            resultado = self.fazer(gesto, escolha, quem)
            if asyncio.iscoroutine(resultado):
                from hefesto_dualsense4unix.integrations.hotkey_daemon import (
                    lancar_a_corrotina_do_gesto,
                )

                lancar_a_corrotina_do_gesto(gesto, resultado, self._tarefas, de=quem)

        if laco is not None and not laco.is_closed():
            laco.call_soon_threadsafe(_no_laco, context=ctx)
            return
        resultado = ctx.run(self.fazer, gesto, escolha, quem)
        if asyncio.iscoroutine(resultado):
            ctx.run(asyncio.run, resultado)


_ATO_DA_BANDEJA: dict[str, str] = {
    "abrir_o_hefesto": "abrir",
    "reiniciar_o_servico": "reiniciar",
    "parar_o_servico": "parar",
}


def _abrir_o_ato_da_bandeja(ato: str, gesto: str) -> None:
    from hefesto_dualsense4unix.app.actions.atos_da_bandeja import argv_do_ato
    from hefesto_dualsense4unix.integrations.ambiente_do_jogo import ambiente_limpo

    try:
        abertura = fora_do_servico.abrir(
            argv_do_ato(ato), env=ambiente_limpo(os.environ),
            aplicativo=f"hefesto-{ato}", popen=_sp.Popen,
        )
    except Exception as exc:
        logger.warning("gesto_da_bandeja_falhou", gesto=gesto, ato=ato, err=str(exc))
        return
    logger.info("gesto_da_bandeja_aberto", gesto=gesto, ato=ato,
                caminho=abertura.caminho, unidade=abertura.unidade)


def _quem_e_por_onde(daemon: Any, quem: str | None) -> tuple[int | None, str | None]:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
    from hefesto_dualsense4unix.daemon.subsystems.base import numero_do_assento_na_mesa

    try:
        lista = getattr(getattr(daemon, "controller", None), "describe_controllers", None)
        conectados = [c for c in (lista() if callable(lista) else []) if c.get("connected")]
    except Exception as exc:
        logger.debug("gesto_sem_a_mesa", err=str(exc))
        return None, None
    chave = norm_mac(quem) if quem else None
    dele = next((c for c in conectados
                 if chave and norm_mac(str(c.get("uniq") or "")) == chave), None)
    if dele is None:
        dele = next((c for c in conectados if c.get("is_primary")), None)
    if dele is None:
        return None, None
    jogador = None
    if dele.get("uniq"):
        with contextlib.suppress(Exception):
            jogador = numero_do_assento_na_mesa(conectados, str(dele["uniq"]), daemon=daemon)
    transporte = dele.get("transport")
    return jogador, (str(transporte) if transporte in ("usb", "bt") else None)


def _extensoes_com_gesto(daemon: Any) -> frozenset[str]:
    from hefesto_dualsense4unix.mods.manifesto import gestos_das_extensoes

    try:
        lugares = getattr(getattr(daemon, "_mods_supervisor", None), "lugares", None)
        return frozenset(g["mod"] for g in gestos_das_extensoes(lugares))
    except Exception as exc:
        logger.debug("gestos_das_extensoes_ilegiveis", err=str(exc))
        return frozenset()


def _avisar_a_extensao(daemon: Any, gesto: str, mod_id: str, quem: str | None) -> None:
    porta = getattr(getattr(daemon, "_mods_supervisor", None), "porta", None)
    jogador, transporte = _quem_e_por_onde(daemon, quem)
    try:
        enviado = bool(porta is not None
                       and porta.gesto(mod_id, jogador=jogador, transporte=transporte))
    except Exception as exc:
        logger.warning("gesto_da_extensao_falhou", gesto=gesto, mod=mod_id, err=str(exc))
        return
    logger.info("gesto_da_extensao", gesto=gesto, mod=mod_id, enviado=enviado,
                jogador=jogador, transporte=transporte, **_de_quem(quem))


def _o_script_falhou(nome: str, motivo: str, gesto: str) -> None:
    from hefesto_dualsense4unix.integrations.desktop_notifications import notify

    logger.warning("gesto_script_falhou", gesto=gesto, script=nome, motivo=motivo)
    with contextlib.suppress(Exception):
        notify(summary="O script do controle não rodou", body=f"{nome}: {motivo}.",
               icon="dialog-warning", timeout_ms=6000)


def _rodar_o_script_do_gesto(
    daemon: Any, gesto: str, caminho: str | None, quem: str | None
) -> None:
    from hefesto_dualsense4unix.core import acoes_do_gesto as ag
    from hefesto_dualsense4unix.integrations.ambiente_do_jogo import ambiente_limpo

    nome = ag.nome_do_script(caminho)
    motivo = ag.conferir_o_script(caminho or "")
    if motivo is not None:
        _o_script_falhou(nome, motivo, gesto)
        return
    real = os.path.realpath(str(caminho))
    env = ambiente_limpo(os.environ)
    jogador, transporte = _quem_e_por_onde(daemon, quem)
    if jogador is not None:
        env[ag.VARIAVEL_DO_JOGADOR] = str(jogador)
    if transporte is not None:
        env[ag.VARIAVEL_DO_TRANSPORTE] = transporte
    desfecho = fora_do_servico.rodar_e_esperar(
        [real], env=env, teto_s=ag.TETO_DO_SCRIPT_S, aplicativo=nome)
    if desfecho.estourou:
        _o_script_falhou(nome, f"passou de {ag.TETO_DO_SCRIPT_S} s e foi parado", gesto)
    elif not desfecho.rodou:
        _o_script_falhou(nome, "não consegui rodar", gesto)
    elif desfecho.saiu_com not in (0, None):
        _o_script_falhou(nome, f"saiu com o código {desfecho.saiu_com}", gesto)
    else:
        logger.info("gesto_script_rodou", gesto=gesto, script=nome,
                    caminho=desfecho.caminho, jogador=jogador, transporte=transporte)


GESTO_DO_ATALHO = "atalho_da_extensao"


def o_atalho_no_detector(daemon: Any) -> dict[str, Any]:
    from hefesto_dualsense4unix.core import ativacao_de_botao

    aplicados: list[Any] = [None]

    def atalhos() -> Any:
        store = getattr(daemon, "store", None)
        supervisor = getattr(daemon, "_mods_supervisor", None)
        pergunta = getattr(supervisor, "atalhos_de_agora", None)
        agora = pergunta() if callable(pergunta) else ativacao_de_botao.atalhos_de(None)
        if agora is not aplicados[0]:
            aplicados[0] = agora
            ativacao_de_botao.definir_os_atalhos(store, agora)
        return agora

    def fazer(quem: str | None, mod_id: str, *, so_desligar: bool = False) -> Any:
        return fazer_o_atalho_da_extensao(daemon, quem, mod_id, so_desligar=so_desligar)

    return {
        "atalhos_das_extensoes": atalhos,
        "prazo_do_longo_s": lambda de: ativacao_de_botao.longo_s_de(
            getattr(daemon, "store", None), de),
        "on_atalho_da_extensao": fazer,
    }


def fazer_o_atalho_da_extensao(
    daemon: Any, quem: str | None, mod_id: str, *, so_desligar: bool = False
) -> Any:
    acao = "desligar_a_extensao" if so_desligar else "ligar_ou_desligar_a_extensao"
    logger.info("gesto_fez", gesto=GESTO_DO_ATALHO, acao=acao, mod=mod_id, **_de_quem(quem))
    if getattr(daemon, "_native_mode", False) is True:
        logger.info("gesto_calado_no_nativo", gesto=GESTO_DO_ATALHO, acao=acao)
        return None
    alternar = getattr(getattr(daemon, "_mods_supervisor", None), "alternar_a_chave", None)
    if not callable(alternar):
        logger.info("gesto_sem_atendente", gesto=GESTO_DO_ATALHO, acao=acao)
        return None
    return alternar(mod_id, so_desligar=so_desligar)


__all__ = [
    "CANAL_TTL_S",
    "CICLO_DE_PONTES",
    "CONFIRMACAO_DO_MUDO_S",
    "CORES_DO_MODO",
    "GESTO_DO_ATALHO",
    "LE_A_STEAM",
    "LE_O_HEFESTO",
    "MIC_SOSSEGO_S",
    "MODO_NATIVO",
    "MODO_STEAM_INPUT",
    "MOTIVO_FIRMWARE_REPRESADO",
    "PONTE_DUALSENSE",
    "PONTE_MOUSE_TECLADO",
    "PONTE_XBOX",
    "QUEM_LE_O_CONTROLE",
    "AtoDoMicrofone",
    "MetadeDoAto",
    "MicrofonesNoAr",
    "avisar_troca_de_modo",
    "build_next_bridge_callback",
    "build_profile_cycle_callback",
    "build_ps_solo_callback",
    "canal_do_microfone",
    "canal_do_microfone_loop",
    "fazer_o_atalho_da_extensao",
    "ligar_o_microfone",
    "mic_button_loop",
    "mic_do_jogo_loop",
    "modo_vigente",
    "o_atalho_no_detector",
    "o_jogo_pede_o_mudo",
    "passar_o_padrao_do_no_morto",
    "ponte_atual",
    "proxima_ponte",
    "quem_le_o_controle",
    "secao_do_modo_vigente",
    "start_hotkey_manager",
    "start_mic_do_jogo",
    "start_mic_hotkey",
    "stop_hotkey_manager",
]
