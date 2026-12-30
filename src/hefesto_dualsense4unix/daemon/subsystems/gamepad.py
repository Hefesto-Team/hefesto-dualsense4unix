from __future__ import annotations

import contextlib
import functools
import os
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, Literal, cast

from hefesto_dualsense4unix.core.evdev_reader import BOTOES_DO_EDGE, soltar_no_kernel
from hefesto_dualsense4unix.daemon.passos_do_laco import LACO_DO_POLL, passos_do_daemon
from hefesto_dualsense4unix.daemon.protocolo_do_ipc import PRAZO_DO_P1_QUE_NASCE_S
from hefesto_dualsense4unix.daemon.subsystems.vibracao_do_jogo import (
    bater_a_vibracao,
    dizer_a_vibracao,
    esquecer_a_vibracao,
)
from hefesto_dualsense4unix.profiles.schema import MOTOR_PCT_PADRAO
from hefesto_dualsense4unix.utils.escrita_inteira import correr_fora_do_laco
from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:
    from hefesto_dualsense4unix.daemon.launch_env import FolhaDoLancamento
    from hefesto_dualsense4unix.daemon.protocols import DaemonProtocol
    from hefesto_dualsense4unix.daemon.subsystems.coop import NosVistos
    from hefesto_dualsense4unix.integrations.virtual_pad import VirtualPad

logger = get_logger(__name__)

REBACKEND_COOLDOWN_SEC = 30.0

LAUNCH_RECONCILE_INTERVAL_SEC = 1.0


EMU_APLICADO = "aplicado"
EMU_JA_ESTAVA = "ja_estava"
EMU_BLOQUEADO_POR_JOGO = "bloqueado_por_jogo"
EMU_FALHOU = "falhou"
EMU_DESLIGADO = "desligado"

_PASSO_DA_ESPERA_DO_P1_S = 0.01

DESFECHOS_EMULACAO_ATIVA = frozenset(
    {EMU_APLICADO, EMU_JA_ESTAVA, EMU_BLOQUEADO_POR_JOGO}
)

ORIGENS_GESTO_DO_USUARIO = frozenset({"manual", "gesto_de_perfil"})

ORIGENS_QUE_PASSAM_COM_O_JOGO: dict[str, str] = {
    "manual": "D-2312-O-MODO-ESCOLHIDO-VALE-NA-HORA-COM-O-JOGO-ABERTO",
    "gesto_de_perfil": "D-2312-O-MODO-ESCOLHIDO-VALE-NA-HORA-COM-O-JOGO-ABERTO",
    "ordem_do_coop": "D-2309-FORA-DE-ORDEM-SE-RECRIA-NA-HORA",
    "reconectar": "D-2012-O-RECONECTAR-COM-O-JOGO-ABERTO-RECRIA-OS-PADS-NA-ORDEM",
}
ORIGEM_DO_RECONECTAR = "reconectar"
MOTIVO_DO_MODO_ESCOLHIDO = "modo_escolhido"
VOLTA_DO_MODO_VALE_S = 10.0

OrigemEmulacao = Literal["manual", "profile", "gesto_de_perfil"]


def _materialize_launch_env(daemon: DaemonProtocol) -> None:
    if getattr(getattr(daemon, "_coop_manager", None), "a_foto_espera_os_pads", False):
        return
    with contextlib.suppress(Exception):
        from hefesto_dualsense4unix.daemon.launch_env import (
            armar_rematerializacao,
            materialize_launch_env,
        )

        materialize_launch_env(daemon)
        armar_rematerializacao(daemon, motivo="borda de vpad do P1")


def _set_evdev_grab(daemon: DaemonProtocol, grab: bool) -> None:
    controller = getattr(daemon, "controller", None)
    evdev = getattr(controller, "_evdev", None)
    setter = getattr(evdev, "set_grab", None)
    if setter is None:
        return
    with contextlib.suppress(Exception):
        ok = setter(grab)
        state = getattr(evdev, "grab_state", None)
        logger.info("gamepad_controller_grab", grab=grab, ok=ok, state=state)
        if grab and ok is False:
            store = getattr(daemon, "store", None)
            if store is not None:
                with contextlib.suppress(Exception):
                    store.bump("gamepad.grab.failed")


def _set_controller_grab(daemon: DaemonProtocol, grab: bool) -> None:
    _set_evdev_grab(daemon, grab)
    _broker_sync_grab(daemon, grab)


def esconder_o_no(daemon: Any, node: str, identity: str) -> None:
    from hefesto_dualsense4unix.integrations.hidraw_broker_client import broker_client_for

    if not isinstance(getattr(daemon, "_fisicos_sem_esconderijo", None), set):
        daemon._fisicos_sem_esconderijo = set()
    faltam: set[str] = daemon._fisicos_sem_esconderijo
    escondeu = False
    with contextlib.suppress(Exception):
        escondeu = bool(broker_client_for(daemon).hide(node))
    (faltam.discard if escondeu else faltam.add)(identity)


def _broker_sync_grab(daemon: DaemonProtocol, grab: bool) -> None:
    with contextlib.suppress(Exception):
        hidraw_fn = getattr(getattr(daemon, "controller", None), "hidraw_path", None)
        if not callable(hidraw_fn):
            return
        from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
            broker_call_nonblocking,
            broker_client_for,
        )

        client = broker_client_for(daemon)
        if grab:
            if daemon.is_native_mode():
                return
            node = hidraw_fn()
            if isinstance(node, str) and node:
                quem = primary_identity(daemon) or ""
                broker_call_nonblocking(daemon, lambda: esconder_o_no(daemon, node, quem))
        elif isinstance(node := hidraw_fn(), str) and node:
            broker_call_nonblocking(daemon, lambda: client.restore(node))


GRAB_AVISO_A_CADA: int = 30


def reconciliar_grab_do_primario(daemon: DaemonProtocol) -> bool:
    if not grab_do_primario_dobrado(daemon):
        return False
    evdev = getattr(getattr(daemon, "controller", None), "_evdev", None)
    setter = getattr(evdev, "set_grab", None)
    if not callable(setter):
        return False
    with contextlib.suppress(Exception):
        if daemon.is_native_mode():
            return False
    with contextlib.suppress(Exception):
        setter(True)
    estado = getattr(evdev, "grab_state", None)
    store = getattr(daemon, "store", None)
    if estado == "held":
        tentativas = _grab_falhas(daemon)
        _grab_falhas_set(daemon, 0)
        logger.info("gamepad_grab_recuperado", tentativas=tentativas)
        if store is not None:
            with contextlib.suppress(Exception):
                store.bump("gamepad.grab.recovered")
        return True
    if estado == "pending":
        _grab_falhas_set(daemon, 0)
        return False
    falhas = _grab_falhas(daemon) + 1
    _grab_falhas_set(daemon, falhas)
    if store is not None:
        with contextlib.suppress(Exception):
            store.bump("gamepad.grab.retry_failed")
    if falhas == 1 or falhas % GRAB_AVISO_A_CADA == 0:
        logger.warning(
            "gamepad_grab_dobrado_persiste",
            tentativas=falhas,
            path=str(getattr(evdev, "_device_path", None)),
            hint="EVIOCGRAB recusado por outro processo; o P1 chega DOBRADO no jogo",
        )
    return False


def _grab_falhas(daemon: Any) -> int:
    n = getattr(daemon, "_grab_retry_falhas", 0)
    return n if isinstance(n, int) else 0


def _grab_falhas_set(daemon: Any, n: int) -> None:
    with contextlib.suppress(Exception):
        daemon._grab_retry_falhas = n


def grab_do_primario_dobrado(daemon: Any) -> bool:
    evdev = getattr(getattr(daemon, "controller", None), "_evdev", None)
    if getattr(evdev, "grab_state", None) != "failed":
        return False
    if not getattr(getattr(daemon, "config", None), "gamepad_emulation_enabled", False):
        return False
    return _vpad_vivo(daemon)


def steam_input_excecao_ativa(daemon: Any) -> bool:
    return bool(getattr(daemon, "_steam_input_excecao", False))


def sync_steam_input_exception(
    daemon: DaemonProtocol,
    *,
    now: float | None = None,
    folha: FolhaDoLancamento | None = None,
) -> bool:
    from hefesto_dualsense4unix.daemon.launch_env import steam_input_exception_appid

    appid = steam_input_exception_appid(daemon, now=now, folha=folha)
    ativa = appid is not None
    anterior = steam_input_excecao_ativa(daemon)
    if ativa == anterior:
        return ativa
    daemon._steam_input_excecao = ativa  # type: ignore[attr-defined]
    if ativa:
        logger.info("steam_input_excecao_ativada", appid=appid)
        esconder_o_fisico_para_o_jogo(daemon, appid=appid)
        return True
    logger.info("steam_input_excecao_encerrada")
    if daemon.is_native_mode():
        return False
    if not getattr(daemon.config, "gamepad_emulation_enabled", False):
        return False
    if not _vpad_vivo(daemon):
        return False
    _set_evdev_grab(daemon, True)
    with contextlib.suppress(Exception):
        rehide_physical_hidraw(daemon)
    return False


def esconder_o_fisico_para_o_jogo(
    daemon: DaemonProtocol, *, appid: int | None = None
) -> bool:
    if daemon.is_native_mode():
        logger.info("steam_input_fisico_nao_escondido", appid=appid, motivo="modo_nativo")
        return False
    if not getattr(daemon.config, "gamepad_emulation_enabled", False):
        logger.info(
            "steam_input_fisico_nao_escondido", appid=appid, motivo="emulacao_desligada"
        )
        return False
    if not _vpad_vivo(daemon):
        logger.info(
            "steam_input_fisico_nao_escondido", appid=appid, motivo="sem_vpad_vivo"
        )
        return False
    _set_evdev_grab(daemon, True)
    with contextlib.suppress(Exception):
        from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
            broker_call_nonblocking,
        )

        broker_call_nonblocking(daemon, lambda: rehide_physical_hidraw(daemon))
    _materialize_launch_env(daemon)
    logger.info("steam_input_fisico_escondido", appid=appid)
    return True


def _daemon_parando(daemon: Any) -> bool:
    fn = getattr(daemon, "_is_stopping", None)
    if not callable(fn):
        return False
    try:
        return bool(fn())
    except Exception:
        return False


def vpad_vivo(device: Any) -> bool:
    if device is None:
        return False
    if getattr(device, "_started", None) is not False:
        return True
    return getattr(device, "gadget_enumerando", False) is True


def _vpad_vivo(daemon: DaemonProtocol) -> bool:
    return vpad_vivo(getattr(daemon, "_gamepad_device", None))


def rehide_physical_hidraw(daemon: DaemonProtocol) -> None:
    if daemon.is_native_mode():
        return
    if not getattr(daemon.config, "gamepad_emulation_enabled", False):
        return
    hidraw_fn = getattr(daemon.controller, "hidraw_path", None)
    if not callable(hidraw_fn):
        return
    nodes: dict[str, str] = {}
    if _vpad_vivo(daemon):
        node = hidraw_fn()
        if isinstance(node, str) and node:
            nodes[node] = primary_identity(daemon) or ""
    coop = getattr(daemon, "_coop_manager", None)
    players = getattr(coop, "_players", None) or {}
    for identity, player in list(players.items()):
        if not vpad_vivo(getattr(player, "vpad", None)) or identity.startswith("path:"):
            continue
        n = hidraw_fn(identity)
        if isinstance(n, str) and n:
            nodes[n] = identity
    for n in sorted(nodes):
        esconder_o_no(daemon, n, nodes[n])


def _game_rumble_mult(
    daemon: DaemonProtocol, now: float, uniq: str | None = None
) -> float:
    from hefesto_dualsense4unix.daemon.ipc_rumble_policy import forca_para

    return forca_para(daemon, uniq, now)


def _chave_da_peca(uniq: str | None) -> str | None:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    return norm_mac(uniq)


def _motores_do_perfil_ativo(daemon: Any) -> dict[str, tuple[int, int]]:
    nome = getattr(getattr(daemon, "store", None), "active_profile", None)
    if not isinstance(nome, str) or not nome:
        nome = None
    selo = _selo_do_que_vale(nome)
    cache = getattr(daemon, "_rumble_motores_pct", None)
    if (isinstance(cache, tuple) and len(cache) == 3 and cache[0] == nome
            and cache[2] == selo):
        mapa_cacheado = cache[1]
        if isinstance(mapa_cacheado, dict):
            return mapa_cacheado
    mapa: dict[str, tuple[int, int]] = {}
    try:
        from hefesto_dualsense4unix.profiles.loader import load_profile
        from hefesto_dualsense4unix.profiles.o_padrao_do_computador import (
            o_computador,
            o_que_vale,
        )
        from hefesto_dualsense4unix.profiles.schema import motores_dos_controles

        controles = (
            o_que_vale(load_profile(nome)).controllers
            if nome is not None else o_computador().controles or None
        )
        cru = motores_dos_controles(controles)
        mapa = {
            chave: par
            for uniq, par in cru.items()
            if (chave := _chave_da_peca(uniq)) is not None
        }
    except Exception:
        logger.debug("rumble_motores_perfil_ilegivel", exc_info=True)
        mapa = {}
    with contextlib.suppress(Exception):
        daemon._rumble_motores_pct = (nome, mapa, selo)
    return mapa


_SELO_DA_MAQUINA: tuple[float, Any] = (float("-inf"), None)


def _selo_da_maquina_a_cada_segundo() -> Any:
    global _SELO_DA_MAQUINA
    agora = time.monotonic()
    quando, selo = _SELO_DA_MAQUINA
    if agora - quando < 1.0:
        return selo
    with contextlib.suppress(Exception):
        from hefesto_dualsense4unix.profiles.o_padrao_do_computador import (
            selo_da_maquina,
        )

        selo = selo_da_maquina()
    _SELO_DA_MAQUINA = (agora, selo)
    return selo


def _politicas_do_perfil_ativo(daemon: Any) -> dict[str, str]:
    nome = getattr(getattr(daemon, "store", None), "active_profile", None)
    if not isinstance(nome, str) or not nome:
        nome = None
    selo = _selo_do_que_vale(nome)
    cache = getattr(daemon, "_rumble_politicas", None)
    if (isinstance(cache, tuple) and len(cache) == 3 and cache[0] == nome
            and cache[2] == selo and isinstance(cache[1], dict)):
        return cache[1]
    mapa: dict[str, str] = {}
    try:
        from hefesto_dualsense4unix.profiles.loader import load_profile
        from hefesto_dualsense4unix.profiles.o_padrao_do_computador import (
            o_computador,
            o_que_vale,
        )
        from hefesto_dualsense4unix.profiles.schema import politicas_dos_controles

        controles = (
            o_que_vale(load_profile(nome)).controllers
            if nome is not None else o_computador().controles or None
        )
        mapa = {
            chave: politica
            for uniq, politica in politicas_dos_controles(controles).items()
            if (chave := _chave_da_peca(uniq)) is not None
        }
    except Exception:
        logger.debug("rumble_politicas_perfil_ilegivel", exc_info=True)
        mapa = {}
    with contextlib.suppress(Exception):
        daemon._rumble_politicas = (nome, mapa, selo)
    return mapa


def _degrau_da_peca(daemon: Any, target_uniq: str | None) -> str | None:
    chave = _chave_da_peca(target_uniq)
    propria = _politicas_do_perfil_ativo(daemon).get(chave) if chave else None
    if propria:
        return propria
    politica = getattr(getattr(daemon, "config", None), "rumble_policy", None)
    return politica if isinstance(politica, str) else None


def esquecer_motores_do_perfil(daemon: Any) -> None:
    with contextlib.suppress(Exception):
        daemon._rumble_motores_pct = daemon._rumble_escalas = None
        daemon._rumble_politicas = None


def _pcts_dos_motores(daemon: Any, target_uniq: str | None) -> tuple[int, int]:
    from hefesto_dualsense4unix.core.rumble import vale_o_padrao

    chave = _chave_da_peca(target_uniq)
    if chave is None or vale_o_padrao(_degrau_da_peca(daemon, target_uniq)):
        return (MOTOR_PCT_PADRAO, MOTOR_PCT_PADRAO)
    par = _motores_do_perfil_ativo(daemon).get(chave)
    if par is None:
        return (MOTOR_PCT_PADRAO, MOTOR_PCT_PADRAO)
    return par


def _mults_por_motor(
    daemon: DaemonProtocol, now: float, target_uniq: str | None, degrau: float | None = None
) -> tuple[float, float]:
    degrau = _game_rumble_mult(daemon, now, target_uniq) if degrau is None else degrau
    forte_pct, fraco_pct = _pcts_dos_motores(daemon, target_uniq)
    return (degrau * fraco_pct / 100.0, degrau * forte_pct / 100.0)


def apply_game_rumble(
    daemon: DaemonProtocol,
    weak: int,
    strong: int,
    *,
    target_uniq: str | None = None,
    vpad: Any = None,
) -> tuple[int, int] | None:
    from hefesto_dualsense4unix.daemon.subsystems.rumble import par_fixado_vale_para

    if par_fixado_vale_para(daemon.config, target_uniq):
        _levar_a_haptica_fina(daemon, vpad, target_uniq, 0, 0)
        dizer_a_vibracao(daemon, target_uniq, (weak, strong), None)
        return None
    controller = daemon.controller
    if target_uniq is None and vpad is None:
        from hefesto_dualsense4unix.daemon.ipc_rumble_policy import (
            quem_recebe_sem_dono,
        )

        destinos = quem_recebe_sem_dono(controller)
        if destinos:
            pares = [
                apply_game_rumble(daemon, weak, strong, target_uniq=uniq)
                for uniq in destinos
            ]
            return pares[0]
    agora, piso = time.monotonic(), _o_piso_do_jogo(daemon, target_uniq, vpad)
    mult_fraco, mult_forte = _mults_por_motor(daemon, agora, target_uniq, piso[0])
    motores = weak_eff, strong_eff = _par_do_pedido(weak, strong, mult_fraco, mult_forte)
    na_haptica = _par_na_haptica(daemon, agora, target_uniq, (weak, strong), piso, motores)
    pelo_audio = _levar_a_haptica_fina(
        daemon,
        vpad,
        target_uniq,
        na_haptica[0],
        na_haptica[1],
        reaplicar=lambda: apply_game_rumble(
            daemon, weak, strong, target_uniq=target_uniq, vpad=vpad
        ),
        cru=(weak, strong),
    )
    if pelo_audio:
        motores = (0, 0)
    chegou = na_haptica if pelo_audio else (weak_eff, strong_eff)

    efetivo = _entregar_o_rumble(controller, target_uniq, motores, chegou)
    dizer_a_vibracao(
        daemon, target_uniq, (weak, strong), efetivo, motores=motores if target_uniq else efetivo,
    )
    return efetivo


def _entregar_o_rumble(
    controller: Any,
    target_uniq: str | None,
    motores: tuple[int, int],
    efetivo: tuple[int, int],
) -> tuple[int, int] | None:
    rumble_for: Any = getattr(controller, "set_rumble_for", None)
    if target_uniq is not None:
        if callable(rumble_for):
            try:
                if rumble_for(target_uniq, *motores):
                    return efetivo
            except Exception as exc:
                logger.warning("game_rumble_target_failed", err=str(exc), target=target_uniq)
                return None
        logger.debug("game_rumble_sem_alvo_descartado", target=target_uniq)
        return None
    try:
        controller.set_rumble(weak=efetivo[0], strong=efetivo[1])
    except Exception as exc:
        logger.warning("game_rumble_failed", err=str(exc))
        return None
    return efetivo


def _levar_a_haptica_fina(
    daemon: Any,
    vpad: Any,
    target_uniq: str | None,
    weak: int,
    strong: int,
    *,
    reaplicar: Callable[[], object] | None = None,
    cru: tuple[int, int] | None = None,
) -> bool:
    if not isinstance(target_uniq, str) or not target_uniq:
        return False
    alto_falante = getattr(daemon, "_alto_falante_subsystem", None)
    levar = getattr(alto_falante, "levar_o_rumble", None)
    if not callable(levar):
        return False
    e_xbox = getattr(vpad, "backend", None) == "uinput"
    converte = e_xbox or _a_vibracao_vai_pelo_audio(alto_falante, target_uniq)
    onda = getattr(vpad, "onda_do_periodico", None) if e_xbox else None
    extra: dict[str, Any] = {"onda": onda} if isinstance(onda, str) else {}
    vivo = bool(weak or strong) and not e_xbox
    if vivo:
        extra["vivo"] = True
    try:
        leva = levar(
            target_uniq,
            weak if converte else 0,
            strong if converte else 0,
            reaplicar=reaplicar if (converte or vivo) else None,
            **extra,
        )
    except Exception as exc:
        logger.debug("haptica_fina_do_rumble_falhou", err=str(exc))
        return False
    if e_xbox:
        from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import anotar_o_rumble
        fraco_cru, forte_cru = cru if cru is not None else (weak, strong)
        anotar_o_rumble(daemon, target_uniq, fraco_cru, forte_cru, efetivo=(weak, strong))
    return converte and leva is True


def _a_vibracao_vai_pelo_audio(alto_falante: Any, target_uniq: str) -> bool:
    pergunta = getattr(alto_falante, "a_vibracao_vai_pelo_audio_em", None)
    if not callable(pergunta):
        return False
    try:
        return pergunta(target_uniq) is True
    except Exception:
        return False


def apply_game_trigger(
    daemon: DaemonProtocol,
    side: str,
    block: bytes,
    *,
    target_uniq: str | None = None,
) -> None:
    _dizer_o_gatilho_do_jogo(daemon, target_uniq, side, block)
    fn: Any = getattr(daemon.controller, "set_game_trigger_for", None)
    if target_uniq is None or not callable(fn):
        logger.debug("game_trigger_sem_alvo_descartado", target=target_uniq)
        return
    try:
        fn(target_uniq, side, block)
    except Exception as exc:
        logger.warning("game_trigger_failed", err=str(exc), target=target_uniq)


def apply_game_lightbar(
    daemon: DaemonProtocol,
    rgb: tuple[int, int, int],
    *,
    target_uniq: str | None = None,
) -> None:
    fn: Any = getattr(daemon.controller, "set_game_output_for", None)
    if target_uniq is None or not callable(fn):
        logger.debug("game_lightbar_sem_alvo_descartado", target=target_uniq)
        return
    try:
        fn(target_uniq, led=rgb)
    except Exception as exc:
        logger.warning("game_lightbar_failed", err=str(exc), target=target_uniq)


def apply_game_player_leds(
    daemon: DaemonProtocol,
    bits: tuple[bool, bool, bool, bool, bool],
    *,
    target_uniq: str | None = None,
) -> None:
    if target_uniq is not None:
        _o_numero_que_o_jogo_escreveu(daemon, bits, target_uniq)
    logger.debug("game_player_leds_a_tela_manda", target=target_uniq)


def end_game_output_session(daemon: DaemonProtocol, *, target_uniq: str | None = None) -> None:
    _esquecer_o_numero_do_jogo(daemon, target_uniq)
    if target_uniq is not None:
        soltar_a_ativacao(daemon, target_uniq)
        from hefesto_dualsense4unix.daemon.subsystems.mouse import soltar_o_cursor

        soltar_o_cursor(daemon)
        esquecer_a_vibracao(daemon, target_uniq)
        _esquecer_os_eventos_do_jogo(daemon, target_uniq)
    fn: Any = getattr(daemon.controller, "end_game_session_for", None)
    if target_uniq is None or not callable(fn):
        logger.debug("game_session_end_sem_alvo", target=target_uniq)
        return
    try:
        fn(target_uniq)
    except Exception as exc:
        logger.warning("game_session_end_failed", err=str(exc), target=target_uniq)


def make_primary_replica_sinks(daemon: DaemonProtocol) -> dict[str, Any]:
    replicados: set[str] = set()

    def _uniq() -> str | None:
        uniq = getattr(daemon.controller, "primary_uniq", None)
        if isinstance(uniq, str) and uniq:
            replicados.add(uniq)
            return uniq
        return None

    def _session_end() -> None:
        alvos = tuple(replicados)
        replicados.clear()
        for uniq in alvos:
            end_game_output_session(daemon, target_uniq=uniq)

    return {
        "trigger_sink": lambda side, block: apply_game_trigger(
            daemon, side, block, target_uniq=_uniq()
        ),
        "lightbar_sink": lambda r, g, b: apply_game_lightbar(
            daemon, (r, g, b), target_uniq=_uniq()
        ),
        "player_led_sink": lambda bits: apply_game_player_leds(
            daemon, bits, target_uniq=_uniq()
        ),
        "session_end_sink": _session_end,
        **ralos_do_mic(daemon, lambda: _primario_da_hora(daemon)),
    }


def notify_vpad_degradado(
    daemon: DaemonProtocol, *, player: int, motivo: str, indice: int | None = None
) -> None:
    campos = {"indice": indice} if indice is not None else {}
    logger.warning("vpad_degradado", player=player, motivo=motivo, **campos)
    bus = getattr(daemon, "bus", None)
    if bus is None:
        return
    with contextlib.suppress(Exception):
        bus.publish("vpad.degraded", {"player": player, "motivo": motivo})


def dedup_status(daemon: DaemonProtocol) -> tuple[bool, list[str]]:
    from hefesto_dualsense4unix.integrations.virtual_pad import motivo_da_degradacao

    cfg = getattr(daemon, "config", None)
    enabled = bool(getattr(cfg, "gamepad_emulation_enabled", False))
    if not enabled:
        return True, []
    with contextlib.suppress(Exception):
        if bool(daemon.is_native_mode()):
            return True, []
    device = getattr(daemon, "_gamepad_device", None)
    if device is None:
        return False, ["vpad_ausente"]
    motivos: list[str] = []
    coop = getattr(daemon, "_coop_manager", None)
    players = getattr(coop, "_players", None)
    faltam: Any = getattr(daemon, "_fisicos_sem_esconderijo", None)
    faltam = faltam if isinstance(faltam, set) else set()
    if (primary_identity(daemon) or "") in faltam:
        motivos.append("fisico_sem_esconderijo_p1")
    if isinstance(players, dict):
        motivos += [
            f"fisico_sem_esconderijo_p{_rotulo_do_jogador(coop, player)}"
            for chave, player in players.items()
            if chave in faltam and getattr(player, "vpad", None) is not None
        ]
    if getattr(device, "flavor", None) != "dualsense":
        return not motivos, motivos
    motivo_do_p1 = motivo_da_degradacao(device)
    if motivo_do_p1 is not None:
        motivos.append(motivo_do_p1)
    if isinstance(players, dict):
        for player in players.values():
            vpad = getattr(player, "vpad", None)
            if vpad is None:
                continue
            if motivo_da_degradacao(vpad) is not None:
                motivos.append(f"jogador_{_rotulo_do_jogador(coop, player)}_uinput")
    return not motivos, motivos


def controller_allows_uhid(daemon: DaemonProtocol) -> bool:
    return callable(getattr(daemon.controller, "hidraw_path", None))


def _autoridade_do_jogo(daemon: Any) -> bool:
    return getattr(daemon, "display_authority", "unknown") == "game"


def _recriacao_bloqueada_por_jogo(
    daemon: DaemonProtocol, *, origin: str, motivo: str
) -> bool:
    decisao = ORIGENS_QUE_PASSAM_COM_O_JOGO.get(origin) or _decisao_do_arme(daemon)
    if decisao is not None:
        if _autoridade_do_jogo(daemon):
            logger.info(
                "pad_recriado_com_o_jogo_aberto",
                origem=origin,
                decisao=decisao,
                motivo=motivo,
            )
        return False
    if getattr(daemon, "_pad_travado_pelo_lancamento", None) is not None:
        if not _primeira_vez_no_episodio(daemon, "lancamento"):
            logger.debug(
                "vpad_recriacao_bloqueada_pelo_lancamento_repetida",
                motivo=motivo,
                origem=origin,
            )
        else:
            logger.warning(
                "vpad_recriacao_bloqueada_pelo_lancamento",
                motivo=motivo,
                origem=origin,
            )
        store = getattr(daemon, "store", None)
        if store is not None:
            with contextlib.suppress(Exception):
                store.bump("gamepad.recreate.blocked_by_launch")
        return True
    if not _autoridade_do_jogo(daemon):
        with contextlib.suppress(Exception):
            daemon._bloqueio_recriacao_episodio = None  # type: ignore[attr-defined]
        return False
    if not _primeira_vez_no_episodio(daemon, origin):
        logger.debug(
            "vpad_recriacao_bloqueada_por_jogo_repetida", motivo=motivo, origem=origin
        )
    else:
        logger.warning(
            "vpad_recriacao_bloqueada_por_jogo", motivo=motivo, origem=origin
        )
    store = getattr(daemon, "store", None)
    if store is not None:
        with contextlib.suppress(Exception):
            store.bump("gamepad.recreate.blocked_by_game")
    return True


def _primeira_vez_no_episodio(daemon: Any, chave: str) -> bool:
    vistos = getattr(daemon, "_bloqueio_recriacao_episodio", None)
    if not isinstance(vistos, set):
        vistos = set()
    if chave in vistos:
        return False
    vistos.add(chave)
    with contextlib.suppress(Exception):
        daemon._bloqueio_recriacao_episodio = vistos
    return True


def _reconciliar_launch(daemon: DaemonProtocol) -> None:
    from hefesto_dualsense4unix.daemon.launch_env import (
        FOLHA_EM_BRANCO,
        a_folha_do_relogio,
        arm_launch_profile,
        rematerializar_se_sossegou,
        vigiar_a_mesa,
    )

    folha = None
    with contextlib.suppress(Exception):
        folha = a_folha_do_relogio(
            daemon, lambda: _a_folha_mudou(daemon), LAUNCH_RECONCILE_INTERVAL_SEC
        )
        arm_launch_profile(daemon, folha=FOLHA_EM_BRANCO if folha is None else folha)
    with contextlib.suppress(Exception):
        sync_steam_input_exception(daemon, folha=FOLHA_EM_BRANCO if folha is None else folha)
    if folha is None:
        return
    with contextlib.suppress(Exception):
        vigiar_a_mesa(daemon)
        rematerializar_se_sossegou(daemon)


def _a_folha_mudou(daemon: DaemonProtocol) -> None:
    parada = getattr(daemon, "_stop_event", None)
    if parada is None or not parada.is_set():
        _reconciliar_launch(daemon)


def _rebackend_em_cooldown(daemon: DaemonProtocol, now: float) -> bool:
    carimbo = getattr(daemon, "_last_rebackend_ts", float("-inf"))
    return (now - carimbo) < REBACKEND_COOLDOWN_SEC


def upgrade_primary_vpad_to_uhid(daemon: DaemonProtocol) -> bool:
    from hefesto_dualsense4unix.integrations.uhid_gamepad import (
        UhidDualSense,
        uhid_available,
    )
    from hefesto_dualsense4unix.integrations.virtual_pad import motivo_da_degradacao

    device = getattr(daemon, "_gamepad_device", None)
    if isinstance(device, UhidDualSense):
        return False
    if not controller_allows_uhid(daemon):
        return False
    if device is None:
        if not getattr(daemon.config, "gamepad_emulation_enabled", False):
            return False
        now = time.monotonic()
        if _rebackend_em_cooldown(daemon, now):
            logger.info("rebackend_suprimido_por_cooldown", origem="revive")
            return False
        daemon._last_rebackend_ts = now
        logger.info(
            "vpad_revivendo_pos_falha_total",
            flavor=getattr(daemon.config, "gamepad_flavor", None),
        )
        return start_gamepad_emulation(
            daemon,
            origin="profile",
            caminho=nomear_o_restart(daemon, "revive_pos_falha_total"),
        )
    if motivo_da_degradacao(device) is None:
        return False
    if not uhid_available():
        return False
    if _recriacao_bloqueada_por_jogo(daemon, origin="hotplug", motivo="promocao_uhid"):
        return False
    now = time.monotonic()
    if _rebackend_em_cooldown(daemon, now):
        logger.info("rebackend_suprimido_por_cooldown", origem="hotplug")
        return False
    daemon._last_rebackend_ts = now

    logger.info("vpad_promovendo_para_uhid", motivo="vpad degradado com uhid disponível")
    stop_gamepad_emulation(daemon, persist=False, release_grab=False)
    return start_gamepad_emulation(
        daemon, origin="profile", caminho=nomear_o_restart(daemon, "promocao_uhid")
    )


def primary_identity(daemon: DaemonProtocol) -> str | None:
    uniq = getattr(getattr(daemon, "controller", None), "primary_uniq", None)
    return uniq if isinstance(uniq, str) and uniq else None


DONO_DO_P1_ENV = "HEFESTO_DONO_DO_P1"


def _arquivo_do_dono_do_p1() -> Path:
    from hefesto_dualsense4unix.utils.xdg_paths import runtime_dir

    declarado = os.environ.get(DONO_DO_P1_ENV, "").strip()
    return Path(declarado) if declarado else runtime_dir() / "dono-do-p1"


def _doze_hex(identity: object) -> bool:
    return isinstance(identity, str) and len(re.sub(r"[^0-9a-fA-F]", "", identity)) == 12


def o_dono_lembrado_do_p1() -> str | None:
    caminho = _arquivo_do_dono_do_p1()
    if not caminho.is_file():
        return None
    try:
        lido = caminho.read_text(encoding="ascii").strip()
    except (OSError, UnicodeDecodeError) as exc:
        logger.warning("dono_do_p1_ilegivel", err=str(exc))
        return None
    return lido if _doze_hex(lido) else None


_DONO_GRAVADO: tuple[Path, str] | None = None


def lembrar_o_dono_do_p1(identity: str | None) -> None:
    global _DONO_GRAVADO
    if not _doze_hex(identity):
        return
    assert identity is not None
    arquivo = _arquivo_do_dono_do_p1()
    if (arquivo, identity) == _DONO_GRAVADO:
        return
    if identity == o_dono_lembrado_do_p1():
        _DONO_GRAVADO = (arquivo, identity)
        return
    try:
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        provisorio = arquivo.with_name(f".{arquivo.name}.{os.getpid()}")
        provisorio.write_text(identity, encoding="ascii")
        os.chmod(provisorio, 0o600)
        os.replace(provisorio, arquivo)
        _DONO_GRAVADO = (arquivo, identity)
    except OSError as exc:
        logger.warning("dono_do_p1_nao_gravado", err=str(exc))


def a_identidade_do_p1_que_nasce(daemon: DaemonProtocol) -> str | None:
    identity = primary_identity(daemon)
    if identity is None:
        return o_dono_lembrado_do_p1()
    lembrar_o_dono_do_p1(identity)
    return identity


def ancorar_o_p1_no_aparelho(daemon: DaemonProtocol) -> bool:
    identity = primary_identity(daemon)
    if identity is None:
        return False
    lembrar_o_dono_do_p1(identity)
    ancorar = getattr(getattr(daemon, "_gamepad_device", None), "ancorar_no_aparelho", None)
    if not callable(ancorar):
        return False
    return bool(ancorar(identity))


def read_primary_calibration(daemon: DaemonProtocol) -> bytes | None:
    fn: Any = getattr(daemon.controller, "read_calibration", None)
    if not callable(fn):
        return None
    try:
        data = fn()
    except Exception as exc:
        logger.warning("gamepad_calibration_read_failed", err=str(exc))
        return None
    return data if isinstance(data, bytes) else None


def start_motion_reader(daemon: DaemonProtocol, device: Any) -> None:
    stop_motion_reader(daemon)
    if device is None:
        return
    hidraw_fn: Any = getattr(daemon.controller, "hidraw_path", None)
    if not callable(hidraw_fn):
        return
    from hefesto_dualsense4unix.core.physical_report_reader import (
        PhysicalReportReader,
    )
    from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
        make_broker_opener,
    )
    from hefesto_dualsense4unix.integrations.quem_segura_o_pad import quem_le_o_movimento

    def _primary_hidraw() -> str | None:
        try:
            path = hidraw_fn()
        except Exception:
            return None
        return path if isinstance(path, str) else None

    reader = PhysicalReportReader(
        path_provider=_primary_hidraw,
        vpad=device,
        opener=make_broker_opener(daemon),
        jogo_aberto=lambda: _autoridade_do_jogo(daemon),
        pad_lido=quem_le_o_movimento(daemon, device),
    )
    if not reader.start():  # pragma: no cover
        return
    daemon._motion_reader = reader
    attach: Any = getattr(daemon.controller, "attach_motion_reader", None)
    if callable(attach):
        with contextlib.suppress(Exception):
            attach(reader)
    logger.info("motion_reader_spawned", player=1)


def stop_motion_reader(daemon: DaemonProtocol) -> None:
    reader = getattr(daemon, "_motion_reader", None)
    if reader is None:
        return
    daemon._motion_reader = None
    detach: Any = getattr(daemon.controller, "attach_motion_reader", None)
    if callable(detach):
        with contextlib.suppress(Exception):
            detach(None)
    with contextlib.suppress(Exception):
        reader.stop()
    logger.info("motion_reader_stopped", player=1)


def anotar_rumble_no_vpad(vpad: Any, efetivo: tuple[int, int] | None) -> None:
    if efetivo is None or vpad is None:
        return
    anotar = getattr(vpad, "registrar_rumble_no_fisico", None)
    if anotar is None:
        return
    with contextlib.suppress(Exception):
        anotar(efetivo[0], efetivo[1])


def make_primary_rumble_sink(daemon: DaemonProtocol) -> Callable[[int, int], None]:
    def _sink(weak: int, strong: int) -> None:
        uniq = getattr(daemon.controller, "primary_uniq", None)
        if not (isinstance(uniq, str) and uniq):
            from hefesto_dualsense4unix.daemon.subsystems.coop import ralo_do_p1_de_fora

            de_fora = ralo_do_p1_de_fora(daemon)
            if de_fora is not None:
                de_fora(weak, strong)
                return
        vpad = getattr(daemon, "_gamepad_device", None)
        efetivo = apply_game_rumble(
            daemon,
            weak,
            strong,
            target_uniq=uniq if isinstance(uniq, str) and uniq else None,
            vpad=vpad,
        )
        anotar_rumble_no_vpad(vpad, efetivo)

    return _sink


def _deve_promover_backend(
    daemon: DaemonProtocol,
    existing: Any,
    key: str,
    origin: OrigemEmulacao = "manual",
) -> bool:
    from hefesto_dualsense4unix.integrations.uhid_gamepad import uhid_available

    if key != "dualsense" or getattr(existing, "backend", None) != "uinput":
        return False
    if origin != "manual":
        logger.debug("rebackend_suprimido_por_origem_automatica", origem=origin)
        return False
    if not controller_allows_uhid(daemon):
        return False
    if not uhid_available():
        return False
    now = time.monotonic()
    if _rebackend_em_cooldown(daemon, now):
        logger.info("rebackend_suprimido_por_cooldown", origem="reselecao_gui")
        return False
    daemon._last_rebackend_ts = now
    logger.info(
        "vpad_promovendo_para_uhid", motivo="re-seleção da máscara DualSense (VPAD-02)"
    )
    return True


def _caminho_a_herdar(daemon: DaemonProtocol) -> str | None:
    return None


def _ha_jogo_em_foco(daemon: DaemonProtocol) -> bool:
    olhar = getattr(daemon, "_janela_de_jogo_em_foco", None)
    if not callable(olhar):
        return False
    try:
        return bool(olhar())
    except Exception as exc:  # pragma: no cover
        logger.debug("jogo_em_foco_indisponivel", err=str(exc))
        return False


_O_MESMO_QUE_O_PEDIDO: Any = object()


def _guardar_o_caminho(
    daemon: DaemonProtocol,
    caminho: str | None,
    *,
    origin: OrigemEmulacao,
    da_sessao: Any = _O_MESMO_QUE_O_PEDIDO,
) -> None:
    from hefesto_dualsense4unix.integrations.virtual_pad import normalizar_caminho

    pedido = caminho if da_sessao is _O_MESMO_QUE_O_PEDIDO else da_sessao
    daemon.config.gamepad_caminho = normalizar_caminho(pedido)
    escolhido = normalizar_caminho(caminho)
    if escolhido is None or origin != "manual":
        return
    if _ha_jogo_em_foco(daemon):
        logger.info(
            "caminho_do_gesto_ficou_no_jogo",
            caminho=escolhido,
            motivo="janela_de_jogo_em_foco",
        )
        return
    daemon.config.gamepad_caminho_global = escolhido
    with contextlib.suppress(Exception):
        from hefesto_dualsense4unix.utils.session import (
            ORIGEM_DO_GESTO_FORA_DO_JOGO,
            save_gamepad_caminho,
        )

        save_gamepad_caminho(escolhido, origem=ORIGEM_DO_GESTO_FORA_DO_JOGO)


def caminho_da_sessao(daemon: Any) -> str | None:
    from hefesto_dualsense4unix.integrations.virtual_pad import normalizar_caminho

    return normalizar_caminho(getattr(getattr(daemon, "config", None), "gamepad_caminho", None))


def nomear_o_restart(daemon: Any, motivo: str) -> str | None:
    caminho = caminho_da_sessao(daemon)
    logger.info("p1_reerguido", motivo=motivo, caminho=caminho)
    return caminho


def reerguer_o_p1(daemon: Any, *, motivo: str, flavor: str | None = None) -> str:
    return start_gamepad_emulation_desfecho(
        daemon,
        flavor,
        origin="profile",
        caminho=nomear_o_restart(daemon, motivo),
        no_tique=True,
    )


@dataclass
class VoltaDoModo:
    modo: str
    voltar: Callable[[bool], object]
    ate: float
    ligados: set[str] = field(default_factory=set)
    falta_ler_os_nos: bool = True


@dataclass
class OP1QueNasce:
    key: str
    flavor: str | None
    identity: str | None
    mascara_do_p1: str
    caminho: str | None
    caminho_pedido: str | None
    caminho_e_escolha: bool
    origin: OrigemEmulacao
    carta: int
    kwargs: dict[str, Any] = field(default_factory=dict)
    pedido: Any = None
    desfecho: str | None = None
    depois: list[Callable[[str], None]] = field(default_factory=list)

    def _o_pad(self) -> tuple[Any, ...]:
        from hefesto_dualsense4unix.integrations.virtual_pad import caminho_resolvido

        return (
            self.key, self.identity, self.mascara_do_p1,
            caminho_resolvido(self.caminho_pedido, self.mascara_do_p1),
            self.kwargs.get("allow_uhid"),
        )

    def mesmo_pedido(self, outro: OP1QueNasce) -> bool:
        return self._o_pad() == outro._o_pad()

    def juntar(self, outro: OP1QueNasce) -> None:
        if outro.caminho_e_escolha:
            self.caminho, self.caminho_e_escolha = outro.caminho, True
        if outro.origin == "manual":
            self.origin = outro.origin
        if self.flavor is None:
            self.flavor = outro.flavor


def o_p1_que_nasce(daemon: Any) -> OP1QueNasce | None:
    contexto = getattr(getattr(daemon, "_coop_manager", None), "_p1_que_nasce", None)
    return contexto if isinstance(contexto, OP1QueNasce) else None


def o_p1_nasce_pelo_fio(daemon: Any, *, no_tique: bool = False) -> bool:
    from hefesto_dualsense4unix.integrations.virtual_pad import o_fio_de_nascimento

    if o_fio_de_nascimento(daemon) is None:
        return False
    coop = getattr(daemon, "_coop_manager", None)
    if no_tique:
        from hefesto_dualsense4unix.daemon.subsystems.coop import get_coop_manager

        return bool(get_coop_manager(daemon)._no_fio_do_laco())
    fio_do_laco = getattr(coop, "_fio_do_laco", None)
    return fio_do_laco is not None and fio_do_laco == threading.get_ident()


def depois_do_p1(daemon: Any) -> OP1QueNasce | None:
    contexto = o_p1_que_nasce(daemon)
    if contexto is None or contexto.desfecho is not None:
        return None
    return contexto


def fechar_o_p1_que_nasceu(daemon: Any) -> None:
    nasceram: list[OP1QueNasce] | None = getattr(daemon, "_p1_que_nasceu", None)
    while nasceram:
        contexto = nasceram.pop(0)
        for passo in contexto.depois:
            try:
                passo(contexto.desfecho or EMU_FALHOU)
            except Exception as exc:
                logger.warning("p1_que_nasceu_passo_falhou", err=str(exc))


async def esperar_o_p1_que_nasce(
    daemon: Any, contexto: OP1QueNasce | None, prazo_s: float = PRAZO_DO_P1_QUE_NASCE_S
) -> str | None:
    import asyncio

    if contexto is None:
        return None
    limite = time.monotonic() + prazo_s
    while contexto.desfecho is None:
        if o_p1_que_nasce(daemon) is not contexto or time.monotonic() >= limite:
            logger.info("p1_que_nasce_sem_desfecho", vencido=o_p1_que_nasce(daemon) is contexto)
            return EMU_FALHOU
        await asyncio.sleep(_PASSO_DA_ESPERA_DO_P1_S)
    return contexto.desfecho


def _largar_o_p1_que_nasce(daemon: Any) -> None:
    coop = getattr(daemon, "_coop_manager", None)
    largar = getattr(coop, "_largar_o_p1_que_nasce", None)
    if callable(largar):
        largar()


def start_gamepad_emulation(
    daemon: DaemonProtocol,
    flavor: str | None = None,
    *,
    origin: OrigemEmulacao,
    caminho: str | None = None,
) -> bool:
    return (
        start_gamepad_emulation_desfecho(daemon, flavor, origin=origin, caminho=caminho)
        in DESFECHOS_EMULACAO_ATIVA
    )


def start_gamepad_emulation_desfecho(
    daemon: DaemonProtocol,
    flavor: str | None = None,
    *,
    origin: OrigemEmulacao,
    caminho: str | None = None,
    caminho_e_escolha: bool = True,
    no_tique: bool = False,
) -> str:
    from hefesto_dualsense4unix.daemon.subsystems.external_mask import mascara_efetiva
    from hefesto_dualsense4unix.integrations.uinput_gamepad import normalize_flavor
    from hefesto_dualsense4unix.integrations.virtual_pad import (
        caminho_do_vpad,
        caminho_resolvido,
        normalizar_caminho,
        o_aparelho_mudou,
        quer_uhid,
    )

    if origin in ORIGENS_GESTO_DO_USUARIO:
        marcar_quem_estava_na_troca(daemon)
    key = normalize_flavor(
        flavor if flavor is not None else getattr(daemon.config, "gamepad_flavor", None)
    )
    identity = a_identidade_do_p1_que_nasce(daemon)
    mascara_do_p1 = mascara_efetiva(identity, key)
    caminho_pedido = normalizar_caminho(caminho) or _caminho_a_herdar(daemon)
    uhid_pedido = quer_uhid(caminho_pedido, mascara_do_p1)
    nascendo = o_p1_que_nasce(daemon)

    def gravar_o_gesto(desfecho: str) -> None:
        if desfecho != EMU_APLICADO:
            return
        if origin == "manual":
            with contextlib.suppress(Exception):
                from hefesto_dualsense4unix.utils.session import (
                    load_gamepad_preference,
                    save_gamepad_emulation,
                )

                if flavor is not None:
                    save_gamepad_emulation(True, key)
                else:
                    _preferencia, gravada = load_gamepad_preference()
                    save_gamepad_emulation(True, gravada)

    igual = OP1QueNasce(
        key=key, flavor=flavor, identity=identity, mascara_do_p1=mascara_do_p1,
        caminho=caminho, caminho_pedido=caminho_pedido,
        caminho_e_escolha=caminho_e_escolha, origin=origin, carta=0,
        kwargs={"allow_uhid": controller_allows_uhid(daemon)},
    )
    if (
        nascendo is not None
        and nascendo.desfecho is None
        and daemon._gamepad_device is None
        and nascendo.mesmo_pedido(igual)
    ):
        if origin == "manual" and nascendo.origin != "manual":
            nascendo.depois.append(gravar_o_gesto)
        nascendo.juntar(igual)
        return EMU_APLICADO
    _largar_o_p1_que_nasce(daemon)

    existing = daemon._gamepad_device
    if existing is not None:
        mesmo_aparelho = (
            quer_uhid(caminho_do_vpad(existing), mascara_do_p1) == uhid_pedido
            and not o_aparelho_mudou(existing, caminho_pedido, mascara_do_p1)
        )
        if (
            getattr(existing, "flavor", None) == mascara_do_p1
            and mesmo_aparelho
            and not (
                uhid_pedido
                and _deve_promover_backend(daemon, existing, mascara_do_p1, origin)
            )
        ):
            _guardar_o_caminho(
                daemon,
                caminho if caminho_e_escolha else None,
                origin=origin,
                da_sessao=caminho_pedido,
            )
            daemon.config.gamepad_flavor = key
            return EMU_JA_ESTAVA
        if vpad_vivo(existing) and _recriacao_bloqueada_por_jogo(
            daemon,
            origin=origin,
            motivo=(
                f"troca_de_mascara:{getattr(existing, 'flavor', None)}->{mascara_do_p1}"
                if getattr(existing, "flavor", None) != mascara_do_p1
                else "troca_de_caminho:"
                f"{caminho_resolvido(caminho_pedido, mascara_do_p1)}"
            ),
        ):
            return EMU_BLOQUEADO_POR_JOGO

    pela_pessoa = origin in ORIGENS_GESTO_DO_USUARIO
    recriar = getattr(
        getattr(daemon, "_coop_manager", None), "recriar_os_pads_na_ordem", None
    )

    def erguer() -> str:
        return _erguer_o_p1(daemon, igual, gravar_o_gesto, no_tique=no_tique)

    if pela_pessoa and callable(recriar):
        desfechos: list[str] = []
        recriar(motivo=MOTIVO_DO_MODO_ESCOLHIDO, reerguer=lambda: desfechos.append(erguer()))
        return desfechos[-1] if desfechos else EMU_FALHOU
    if existing is not None:
        stop_gamepad_emulation(
            daemon, persist=False, release_grab=False, materializar=False,
            estacionar=not pela_pessoa,
        )
    return erguer()


def _erguer_o_p1(
    daemon: DaemonProtocol, pedido: OP1QueNasce, gravar_o_gesto: Callable[[str], None],
    *, no_tique: bool,
) -> str:
    from hefesto_dualsense4unix.daemon.subsystems.coop import (
        numero_do_nome_do_primario,
    )
    from hefesto_dualsense4unix.integrations.virtual_pad import make_virtual_pad

    key, identity, origin = pedido.key, pedido.identity, pedido.origin
    if getattr(daemon, "_mouse_device", None) is not None:
        from hefesto_dualsense4unix.daemon.subsystems.mouse import stop_mouse_emulation

        stop_mouse_emulation(daemon, persist=False)

    carta = numero_do_nome_do_primario(daemon)
    contexto = OP1QueNasce(
        key=key,
        flavor=pedido.flavor,
        identity=identity,
        mascara_do_p1=pedido.mascara_do_p1,
        caminho=pedido.caminho,
        caminho_pedido=pedido.caminho_pedido,
        caminho_e_escolha=pedido.caminho_e_escolha,
        origin=origin,
        carta=carta,
        kwargs={
            "rumble_sink": make_primary_rumble_sink(daemon),
            "player": carta,
            "allow_uhid": controller_allows_uhid(daemon),
            "calibration_0x05": functools.partial(read_primary_calibration, daemon),
            "caminho": pedido.caminho_pedido,
            **make_primary_replica_sinks(daemon),
        },
    )
    if o_p1_nasce_pelo_fio(daemon, no_tique=no_tique):
        from hefesto_dualsense4unix.daemon.subsystems.coop import get_coop_manager

        if origin == "manual":
            contexto.depois.append(gravar_o_gesto)
        get_coop_manager(daemon).pedir_o_p1(contexto)
        logger.info(
            "gamepad_emulation_pedida_ao_fio",
            flavor=key,
            mascara_do_p1=pedido.mascara_do_p1,
            identity=identity,
            origin=origin,
        )
        return EMU_APLICADO
    from hefesto_dualsense4unix.integrations.virtual_pad import com_a_calibracao_lida

    device: VirtualPad | None = make_virtual_pad(
        key, identity=identity, **com_a_calibracao_lida(contexto.kwargs)
    )
    desfecho = instalar_o_p1(daemon, device, contexto, None)
    gravar_o_gesto(desfecho)
    return desfecho


def instalar_o_p1(
    daemon: DaemonProtocol, device: VirtualPad | None, contexto: OP1QueNasce, ms: float | None
) -> str:
    contexto.desfecho = _instalar_o_p1(daemon, device, contexto, ms)
    if contexto.depois:
        nasceram = getattr(daemon, "_p1_que_nasceu", None)
        if isinstance(nasceram, list):
            nasceram.append(contexto)
        else:
            fechar_o_p1_que_nasceu(SimpleNamespace(_p1_que_nasceu=[contexto]))
    if contexto.desfecho == EMU_FALHOU:
        da_troca = contexto.origin in ORIGENS_GESTO_DO_USUARIO
        quem = None if da_troca else contexto.identity or ""
        voltar_ao_modo_de_antes(daemon, gravou=False, quem=quem)
    return contexto.desfecho


def marcar_quem_estava_na_troca(daemon: Any) -> None:
    volta = getattr(daemon, "_volta_do_modo", None)
    if not isinstance(volta, VoltaDoModo):
        return
    descritos: Any = []
    with contextlib.suppress(Exception):
        descritos = daemon.controller.describe_controllers()
    volta.ligados = {str(c["uniq"]) for c in descritos if c.get("connected") and c.get("uniq")}
    volta.falta_ler_os_nos = True
    nos = getattr(getattr(daemon, "_coop_manager", None), "_nos_vistos", None)
    if nos is not None:
        os_nos_da_troca_chegaram(daemon, nos)


def os_nos_da_troca_chegaram(daemon: Any, nos: NosVistos) -> None:
    volta = getattr(daemon, "_volta_do_modo", None)
    if not isinstance(volta, VoltaDoModo) or not volta.falta_ler_os_nos:
        return
    volta.falta_ler_os_nos = False
    volta.ligados.update(nos.de_fora, (c for c in nos.dualsenses if c.startswith("path:")))


def voltar_ao_modo_de_antes(daemon: Any, *, gravou: bool, quem: str | None) -> bool:
    volta = getattr(daemon, "_volta_do_modo", None)
    if not isinstance(volta, VoltaDoModo) or time.monotonic() > volta.ate:
        return False
    if quem is not None and quem not in volta.ligados:
        logger.info("quem_chegou_depois_nao_desfaz_o_modo", identity=quem)
        return False
    daemon._volta_do_modo = None
    logger.warning("modo_escolhido_nao_subiu", volta_para=volta.modo, gravou=gravou)
    try:
        volta.voltar(gravou)
    except Exception as exc:
        logger.warning("modo_de_antes_nao_voltou", modo=volta.modo, err=str(exc))
    return True


def largar_os_pads(daemon: Any, *, origin: str, persist: bool) -> None:
    pela_pessoa = origin in ORIGENS_GESTO_DO_USUARIO
    stop_gamepad_emulation(daemon, persist=persist, estacionar=not pela_pessoa)
    if not pela_pessoa:
        return
    daemon._volta_do_modo = None
    desmontar = getattr(
        getattr(daemon, "_coop_manager", None), "desmontar_na_saida_da_frente", None
    )
    if callable(desmontar):
        desmontar(estacionar=False)


def _instalar_o_p1(
    daemon: DaemonProtocol, device: VirtualPad | None, contexto: OP1QueNasce, ms: float | None
) -> str:
    from hefesto_dualsense4unix.daemon.subsystems.coop import anotar_o_nascimento
    from hefesto_dualsense4unix.integrations import pad_usb
    from hefesto_dualsense4unix.integrations.virtual_pad import (
        caminho_resolvido,
        motivo_da_degradacao,
    )

    anotar_o_nascimento(daemon, ms)
    key, origin, carta = contexto.key, contexto.origin, contexto.carta
    caminho, caminho_pedido = contexto.caminho, contexto.caminho_pedido
    mascara_do_p1, identity = contexto.mascara_do_p1, contexto.identity
    if identity:
        pad_usb.pad_decidido(identity)
    if device is None:
        from hefesto_dualsense4unix.integrations.uinput_gamepad import a_conta_que_espera_o_login

        if a_conta_que_espera_o_login() is not None:
            logger.info(
                "gamepad_emulation_espera_o_login", flavor=key, causa="uinput_espera_o_login"
            )
        else:
            logger.warning("gamepad_emulation_start_failed", flavor=key)
        _materialize_launch_env(daemon)
        return EMU_FALHOU

    daemon._gamepad_device = device
    motivo_da_queda = motivo_da_degradacao(device)
    if motivo_da_queda is not None:
        store = getattr(daemon, "store", None)
        if store is not None:
            with contextlib.suppress(Exception):
                store.bump("gamepad.uhid.fallback")
        notify_vpad_degradado(daemon, player=carta, motivo=motivo_da_queda)
    start_motion_reader(daemon, device)
    daemon.config.gamepad_emulation_enabled = True
    daemon.config.gamepad_flavor = key
    _guardar_o_caminho(
        daemon,
        caminho if contexto.caminho_e_escolha else None,
        origin=origin,
        da_sessao=caminho_pedido,
    )
    _set_controller_grab(daemon, True)
    _materialize_launch_env(daemon)
    logger.info(
        "gamepad_emulation_started",
        flavor=key,
        mascara_do_p1=mascara_do_p1,
        caminho=caminho_resolvido(caminho_pedido, mascara_do_p1),
        identity=identity,
    )
    return EMU_APLICADO


def reconciliar_as_mascaras(daemon: Any) -> str | None:
    from hefesto_dualsense4unix.daemon.subsystems.external_mask import (
        mascara_efetiva,
        vpad_ficou_para_tras,
    )

    cfg = getattr(daemon, "config", None)
    if not getattr(cfg, "gamepad_emulation_enabled", False):
        return None
    if getattr(daemon, "_native_mode", False):
        return None
    flavor_do_jogo = getattr(cfg, "gamepad_flavor", None)
    caminho = caminho_da_sessao(daemon)
    desfecho: str | None = None
    vpad = getattr(daemon, "_gamepad_device", None)
    identity = primary_identity(daemon)
    p1_para_tras = bool(
        vpad is not None
        and vpad_vivo(vpad)
        and vpad_ficou_para_tras(
            getattr(vpad, "flavor", None),
            identity,
            flavor_do_jogo,
            vpad=vpad,
            caminho=caminho,
        )
    )
    coop = getattr(daemon, "_coop_manager", None)
    atrasado = getattr(coop, "algum_boneco_ficou_para_tras", None)
    secundario_para_tras = bool(coop is not None and callable(atrasado) and atrasado())
    if not (p1_para_tras or secundario_para_tras):
        return None
    if _recriacao_bloqueada_por_jogo(
        daemon, origin="reconciliacao", motivo="mascara_reconciliada"
    ):
        return None
    if p1_para_tras:
        logger.info(
            "mascara_do_p1_reconciliada",
            vestia=getattr(vpad, "flavor", None),
            veste=mascara_efetiva(identity, flavor_do_jogo),
        )
        with getattr(daemon, "_emu_lock", contextlib.nullcontext()):
            desfecho = reerguer_o_p1(daemon, motivo="mascara_reconciliada")
    if secundario_para_tras and coop is not None:
        coop.sync(force=True)
    return desfecho


def stop_gamepad_emulation(
    daemon: DaemonProtocol, *, persist: bool = True, release_grab: bool = True,
    materializar: bool = True, estacionar: bool = True,
) -> None:
    _largar_o_p1_que_nasce(daemon)
    stop_motion_reader(daemon)
    soltar_a_ativacao(daemon)
    parar_os_acionadores(daemon)
    tinha_device = daemon._gamepad_device is not None
    if tinha_device:
        with contextlib.suppress(Exception):
            _parar_o_pad_do_p1(daemon, daemon._gamepad_device, estacionar=estacionar)
        daemon._gamepad_device = None
    daemon.config.gamepad_emulation_enabled = False
    if release_grab:
        _set_controller_grab(daemon, False)
        soltar_o_cursor_do_toque(daemon)
    if persist:
        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.utils.session import save_gamepad_emulation

            save_gamepad_emulation(False)
    from hefesto_dualsense4unix.daemon.subsystems.rumble import zero_motors_on_mode_exit

    zero_motors_on_mode_exit(daemon)
    if materializar:
        _materialize_launch_env(daemon)
    if tinha_device:
        logger.info("gamepad_emulation_stopped")
    if release_grab and not _daemon_parando(daemon):
        _avisar_troca_de_modo(daemon)


def _avisar_troca_de_modo(daemon: DaemonProtocol) -> None:
    with contextlib.suppress(Exception):
        from hefesto_dualsense4unix.daemon.subsystems.hotkey import (
            avisar_troca_de_modo,
        )

        avisar_troca_de_modo(daemon)


from hefesto_dualsense4unix.core import (  # noqa: E402
    ativacao_de_botao,
    curva_do_analogico,
    filtro_de_botao,
)
from hefesto_dualsense4unix.core.remapeamento_de_botao import (  # noqa: E402
    GATILHOS as GATILHOS_DO_JOGO,
)
from hefesto_dualsense4unix.core.remapeamento_de_botao import (  # noqa: E402
    da_peca as remapeamento_da_peca,
)
from hefesto_dualsense4unix.core.remapeamento_de_botao import (  # noqa: E402
    traduzir as traduzir_remapeamento,
)
from hefesto_dualsense4unix.core.roteador_de_movimento import (  # noqa: E402
    ativo as roteador_ativo,
)
from hefesto_dualsense4unix.daemon.subsystems.big_picture import (  # noqa: E402
    levar_o_big_picture,
)
from hefesto_dualsense4unix.daemon.subsystems.navegacao_interna import (  # noqa: E402
    roubar_o_que_navega,
)
from hefesto_dualsense4unix.integrations.hotkey_daemon import PS_BUTTON  # noqa: E402


def aplicar_o_movimento(
    daemon: DaemonProtocol,
    arranjo: Any,
    *,
    uniq: str | None,
    lx: int,
    ly: int,
    rx: int,
    ry: int,
    botoes: frozenset[str],
    na_navegacao: bool = False,
) -> tuple[int, int, int, int]:
    try:
        if not uniq:
            return lx, ly, rx, ry
        garantir = getattr(daemon, "_garantir_sensor_hub", None)
        if garantir is None:
            return lx, ly, rx, ry
        hub = garantir()
        from hefesto_dualsense4unix.core import roteador_de_movimento as roteador

        store = getattr(daemon, "store", None)
        agora = time.monotonic()
        peca = roteador.da_peca(store, uniq, arranjo)
        if na_navegacao:
            arranjo = roteador.para_o_cursor(arranjo)
            peca = roteador.para_o_cursor(peca) if peca is not None else None
        drena = arranjo.ligado or (peca is not None and peca.ligado)
        lido = hub.angulo_do_movimento(uniq) if drena else None
        angulo = None
        if lido is not None and (arranjo.quer_angulo or (peca is not None and peca.quer_angulo)):
            angulo = roteador.angulo_do_tique(store, uniq, lido[0], agora)
        if peca is None:
            return lx, ly, rx, ry
        arranjo = peca

        destino = curva_do_analogico.lado_do_giro(store, uniq, arranjo.destino)
        if destino != arranjo.destino:
            arranjo = replace(arranjo, destino=destino)

        rampa = roteador.rampa_agora(store, uniq, agora)
        if rampa is not None and arranjo.destino in roteador.LADOS_DO_VIRTUAL:
            roteador.zerar_o_resto(store, uniq)
            dh, dv = roteador.deflexao_da_rampa(rampa)
            return _no_lado_do_arranjo(roteador, arranjo, lx, ly, rx, ry, dh, dv)

        velocidade = roteador.velocidade_do_tique(store, uniq, lido, agora)
        acel = hub.aceleracao_do_movimento(uniq) if velocidade is not None else None
        gravidade = roteador.gravidade_do_tique(store, uniq, acel, agora)
        parada = velocidade is not None and roteador.parada_agora(
            store, uniq, velocidade, acel, agora, mesmo_parado=arranjo.mesmo_parado
        )

        gatilho = arranjo.gatilho
        if gatilho is not None and GATILHOS_DO_JOGO.get(gatilho, gatilho) not in botoes:
            roteador.zerar_o_resto(store, uniq)
            return lx, ly, rx, ry
        from hefesto_dualsense4unix.core.virtual_motion import REGISTRO

        sensores = REGISTRO.estado(uniq)
        if not arranjo.ligado or not sensores.giroscopio or velocidade is None or parada:
            roteador.zerar_o_resto(store, uniq)
            return lx, ly, rx, ry

        if arranjo.quer_angulo:
            if angulo is None:
                return lx, ly, rx, ry
            if not roteador.passa_da_zona_morta(velocidade, arranjo, gravidade):
                return lx, ly, rx, ry
            mouse = getattr(daemon, "_mouse_device", None)
            if mouse is not None:
                dx, dy = roteador.pixels(
                    angulo, arranjo, roteador.PESO_DA_MIRA.ganho(uniq), gravidade
                )
                mouse.emit_gyro_move(dx, dy)
            return lx, ly, rx, ry

        dh, dv = roteador.deflexao_do_tique(
            store, uniq, velocidade, arranjo, roteador.PESO_DA_MIRA.ganho(uniq), gravidade
        )
        if dh == 0 and dv == 0:
            return lx, ly, rx, ry
        return _no_lado_do_arranjo(roteador, arranjo, lx, ly, rx, ry, dh, dv)
    except Exception as exc:
        logger.warning("roteador_de_movimento_falhou", err=str(exc))
        return lx, ly, rx, ry


def _no_lado_do_arranjo(
    roteador: Any, arranjo: Any, lx: int, ly: int, rx: int, ry: int, dh: int, dv: int
) -> tuple[int, int, int, int]:
    if arranjo.destino == roteador.DESTINO_ANALOGICO_ESQUERDO:
        lx, ly = roteador.misturar(lx, ly, dh, dv)
    else:
        rx, ry = roteador.misturar(rx, ry, dh, dv)
    return lx, ly, rx, ry


def _agora() -> float:
    return time.monotonic()


def ativar_o_botao(
    store: Any,
    uniq: str | None,
    botoes: frozenset[str],
    l2: int,
    r2: int,
    soltos: frozenset[str],
    da_abertura: frozenset[str] = frozenset(),
) -> tuple[frozenset[str], int, int, frozenset[str]]:
    return ativacao_de_botao.traduzir(
        store, uniq, botoes, l2, r2, _agora(), soltos, da_abertura=da_abertura)


def filtrar_o_botao(
    store: Any,
    uniq: str | None,
    botoes: frozenset[str],
    l2: int,
    r2: int,
    soltos: frozenset[str],
    da_abertura: frozenset[str] = frozenset(),
) -> tuple[frozenset[str], int, int, frozenset[str]]:
    return filtro_de_botao.traduzir(
        store, uniq, botoes, l2, r2, _agora(), soltos, da_abertura=da_abertura)


def segurados_na_volta(
    daemon: Any, uniq: str | None, troca: Any = None
) -> frozenset[str]:
    from hefesto_dualsense4unix.daemon.subsystems.poll import da_abertura_de

    nomes = da_abertura_de(daemon, uniq)
    return traduzir_remapeamento(nomes, 0, 0, troca)[0] if nomes and troca else nomes


def moldar_os_analogicos(
    store: Any, uniq: str | None, lx: int, ly: int, rx: int, ry: int
) -> tuple[int, int, int, int]:
    return curva_do_analogico.moldar_o_fisico(store, uniq, lx, ly, rx, ry)


def entregar_os_analogicos(
    store: Any, uniq: str | None, lx: int, ly: int, rx: int, ry: int, l2: int, r2: int
) -> tuple[int, int, int, int, int, int]:
    return curva_do_analogico.entregar(store, uniq, lx, ly, rx, ry, l2, r2)


def soltar_a_ativacao(daemon: Any, uniq: str | None = None) -> None:
    store = getattr(daemon, "store", None)
    ativacao_de_botao.esquecer(store, uniq)
    filtro_de_botao.esquecer(store, uniq)


def soltar_o_que_o_controle_segurava(daemon: Any, uniq: str | None = None) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.mouse import (
        despachar_no_jogo,
        soltar_os_virtuais_do_desktop,
    )

    soltar_a_ativacao(daemon, uniq)
    soltar_os_virtuais_do_desktop(daemon)
    despachar_no_jogo(daemon, None, frozenset(), no_jogo=False)
    device = getattr(daemon, "_gamepad_device", None)
    if device is None:
        return
    try:
        device.forward_analog(lx=128, ly=128, rx=128, ry=128, l2=0, r2=0)
        device.forward_buttons(frozenset())
    except Exception as exc:
        logger.warning("pad_do_p1_soltar_falhou", err=str(exc))


def cortar_pelo_limiar(store: Any, uniq: str | None, l2: int, r2: int) -> tuple[int, int]:
    limiar_de = getattr(store, "udp_trigger_threshold_de", None)
    if not callable(limiar_de) or uniq is None:
        return l2, r2
    limiar_l, limiar_r = limiar_de(uniq)
    return (l2 if l2 >= limiar_l else 0, r2 if r2 >= limiar_r else 0)


def sem_o_gesto_do_ps(
    daemon: Any, de: str | None, botoes: frozenset[str]
) -> frozenset[str]:
    gerente = getattr(daemon, "_hotkey_manager", None)
    calar = getattr(gerente, "combo_buttons_active", None)
    if not callable(calar):
        return botoes
    if getattr(getattr(gerente, "config", None), "passthrough_in_emulation", False):
        return botoes
    try:
        calados = frozenset(calar(botoes, de=de)) - {PS_BUTTON}
    except Exception as exc:
        logger.debug("gesto_do_ps_sem_latch", err=str(exc))
        return botoes
    return botoes - calados if calados else botoes


def sem_o_eixo_do_gesto(
    daemon: Any,
    de: str | None,
    botoes: frozenset[str],
    cru: tuple[int, int],
    l2: int,
    r2: int,
) -> tuple[int, int]:
    gerente = getattr(daemon, "_hotkey_manager", None)
    eixos = getattr(gerente, "eixos_do_gesto", None)
    if not callable(eixos):
        return l2, r2
    if getattr(getattr(gerente, "config", None), "passthrough_in_emulation", False):
        return l2, r2
    try:
        calados = eixos(botoes, cru, de=de)
    except Exception as exc:
        logger.debug("gesto_dos_acessorios_sem_latch", err=str(exc))
        return l2, r2
    return (0 if "l2" in calados else l2, 0 if "r2" in calados else r2)


def _dizer_o_gatilho_do_jogo(
    daemon: Any, target_uniq: str | None, side: str, block: bytes
) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.gatilho_do_jogo import dizer_o_gatilho

    dizer_o_gatilho(daemon, target_uniq, side, block)


def _esquecer_os_eventos_do_jogo(daemon: Any, target_uniq: str | None = None) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.gatilho_do_jogo import esquecer_o_gatilho
    from hefesto_dualsense4unix.integrations.envelope_da_haptica import esquecer_o_envelope

    esquecer_o_gatilho(daemon, target_uniq)
    esquecer_o_envelope(daemon, target_uniq)
    _esquecer_o_limiar_do_udp(getattr(daemon, "store", None), target_uniq)


def _esquecer_o_limiar_do_udp(store: Any, target_uniq: str | None) -> None:
    try:
        if target_uniq is None:
            limpar = getattr(store, "clear_udp_trigger_thresholds", None)
            if callable(limpar):
                limpar()
            return
        gravar = getattr(store, "set_udp_trigger_threshold", None)
        if callable(gravar):
            for lado in ("left", "right"):
                gravar(target_uniq, lado, 0)
    except Exception as exc:
        logger.debug("limiar_do_udp_nao_saiu", err=str(exc))


def _bater_os_eventos_do_jogo(daemon: Any) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.gatilho_do_jogo import bater_o_gatilho
    from hefesto_dualsense4unix.integrations.envelope_da_haptica import bater_o_envelope

    with passos_do_daemon(daemon, LACO_DO_POLL).isolado("eventos_do_jogo"):
        bater_o_gatilho(daemon)
        bater_o_envelope(daemon)
        appid = getattr(daemon, "appid_em_cena", None)
        appid = appid if isinstance(appid, int) and not isinstance(appid, bool) else None
        anterior = getattr(daemon, "_appid_dos_eventos_do_jogo", None)
        if appid == anterior:
            return
        daemon._appid_dos_eventos_do_jogo = appid
        if anterior is not None:
            _esquecer_os_eventos_do_jogo(daemon)


def o_pad_da_peca_muda_repousa(device: Any, leitor: Any) -> bool:
    from hefesto_dualsense4unix.core.acessivel import ACESSIVEL
    from hefesto_dualsense4unix.core.physical_report_reader import (
        a_peca_calou,
        soltar_o_pad_da_peca_muda,
    )
    from hefesto_dualsense4unix.integrations.uhid_gamepad import CAUSA_DO_ACESSIVEL

    com_o_acessivel = ACESSIVEL.vale() is not None
    causas = getattr(device, "causas_do_repouso", None)
    if isinstance(causas, frozenset) and com_o_acessivel != (CAUSA_DO_ACESSIVEL in causas):
        try:
            gesto = device.soltar_por_mudo if com_o_acessivel else device.voltar_do_mudo
            gesto(CAUSA_DO_ACESSIVEL)
        except Exception as exc:
            logger.warning("pad_repouso_do_acessivel_falhou", err=str(exc))
    if not com_o_acessivel and not a_peca_calou(leitor):
        return False
    soltar_o_pad_da_peca_muda(device)
    pump = getattr(device, "pump_ff", None)
    if callable(pump):
        try:
            pump()
        except Exception as exc:
            logger.warning("gamepad_dispatch_failed", err=str(exc))
    return True


_ATRIBUTO_DA_TRAVA_DA_ENTRADA = "_trava_da_entrada"
ESPERA_ANTES_DE_OLHAR_O_DONO_S = 0.016
_PACOTE_DO_PRODUTO = os.sep + "hefesto_dualsense4unix" + os.sep


def pilha_do_produto(ident: int, quantas: int = 4) -> str | None:
    import sys

    quadro = sys._current_frames().get(ident)
    nossas: list[str] = []
    while quadro is not None and len(nossas) < quantas:
        codigo = quadro.f_code
        if _PACOTE_DO_PRODUTO in codigo.co_filename:
            nossas.append(f"{codigo.co_name}@{Path(codigo.co_filename).name}:{quadro.f_lineno}")
        quadro = quadro.f_back
    return " < ".join(nossas) or None


class TravaDaEntrada:
    __slots__ = ("_fundo", "_presos", "_trava", "dono")

    def __init__(self) -> None:
        self._trava = threading.RLock()
        self._fundo = 0
        self._presos: dict[int, str] = {}
        self.dono: int | None = None

    def acquire(self, blocking: bool = True, timeout: float = -1) -> bool:
        if not self._trava.acquire(False) and not (blocking and self._esperar(timeout)):
            return False
        self.dono = threading.get_ident()
        self._fundo += 1
        return True

    def _esperar(self, timeout: float) -> bool:
        olhar = ESPERA_ANTES_DE_OLHAR_O_DONO_S
        if 0 <= timeout <= olhar:
            return self._trava.acquire(True, timeout)
        if self._trava.acquire(True, olhar):
            return True
        dono = self.dono
        quem = pilha_do_produto(dono) if dono is not None else None
        if quem is not None:
            self._presos[threading.get_ident()] = quem
        return self._trava.acquire(True, -1 if timeout < 0 else timeout - olhar)

    def release(self) -> None:
        if self.dono != threading.get_ident():
            raise RuntimeError("cannot release un-acquired lock")
        self._fundo -= 1
        if self._fundo == 0:
            self.dono = None
        self._trava.release()

    def levar_o_preso(self) -> str | None:
        return self._presos.pop(threading.get_ident(), None)

    def __enter__(self) -> bool:
        return self.acquire()

    def __exit__(self, *_erro: object) -> None:
        self.release()


_trava_das_travas = threading.Lock()
_TRAVA_SEM_DONO = TravaDaEntrada()


def trava_da_entrada(daemon: Any) -> TravaDaEntrada:
    trava = getattr(daemon, _ATRIBUTO_DA_TRAVA_DA_ENTRADA, None)
    if trava is not None:
        return cast(TravaDaEntrada, trava)
    with _trava_das_travas:
        trava = getattr(daemon, _ATRIBUTO_DA_TRAVA_DA_ENTRADA, None)
        if trava is None:
            trava = TravaDaEntrada()
            try:
                setattr(daemon, _ATRIBUTO_DA_TRAVA_DA_ENTRADA, trava)
            except (AttributeError, TypeError):
                return _TRAVA_SEM_DONO
        return cast(TravaDaEntrada, trava)


def a_entrega_acordou(daemon: Any) -> bool:
    fio = getattr(getattr(daemon, "_o_aperto_do_laco", None), "fio", None)
    if fio is not None and fio.vivo():
        fio.acordar_o_repouso()
        if getattr(daemon, "_entrada_sem_fio_dita", False):
            daemon._entrada_sem_fio_dita = False
        return True
    if not getattr(daemon, "_entrada_sem_fio_dita", False):
        logger.warning("entrada_sem_fio")
        with contextlib.suppress(AttributeError, TypeError):
            daemon._entrada_sem_fio_dita = True
    return False


def _ninguem_segura(leitor: Any) -> bool:
    if leitor is None or not leitor.is_available():
        return False
    foto = leitor.snapshot()
    return not (foto.buttons_pressed or foto.l2_raw or foto.r2_raw)


def a_entrega_pode_descansar(daemon: Any) -> bool:
    from hefesto_dualsense4unix.core.acessivel import ACESSIVEL

    store, controle = getattr(daemon, "store", None), getattr(daemon, "controller", None)
    ponte = getattr(daemon, _ATRIBUTO_DA_PONTE, None)
    if (
        (getattr(daemon, "_retrato_da_navegacao", None) is not None
         and not getattr(daemon, "_navegacao_parada", False))
        or getattr(daemon, "_cursor_do_toque", None)
        or ACESSIVEL.vale() is not None
        or (isinstance(ponte, PonteDosAcionadores) and ponte._abertos)
        or filtro_de_botao.alguma(store)
        or ativacao_de_botao.alguma(store)
        or roteador_ativo(store) is not None
        or any(getattr(h, "is_edge", False) is True
               for h in list(getattr(controle, "_handles", {}).values()))
    ):
        return False
    coop = getattr(daemon, "_coop_manager", None)
    mesa = [(p.reader, p.vpad) for p in list(getattr(coop, "_players", {}).values())
            if p.vpad is not None]
    if daemon._gamepad_device is not None:
        mesa.append((getattr(controle, "_evdev", None), daemon._gamepad_device))
    return all(_ninguem_segura(leitor) and pad.nada_a_entregar() for leitor, pad in mesa)


def o_que_passa_direto(
    daemon: Any, uniq: str | None, crus: frozenset[str], arranjo: Any,
    gatilhos: bool,
) -> Any:
    from hefesto_dualsense4unix.daemon.subsystems.big_picture import da_big_picture
    from hefesto_dualsense4unix.daemon.subsystems.navegacao_interna import da_navegacao
    from hefesto_dualsense4unix.integrations import entrega_a_parte as a_parte
    from hefesto_dualsense4unix.integrations.entrega_a_parte_filho import CURVA

    store = getattr(daemon, "store", None)
    if arranjo is not None:
        return a_parte.NADA
    mascara = a_parte.EIXOS
    if not (filtro_de_botao.alguma(store) or ativacao_de_botao.alguma(store)
            or remapeamento_da_peca(store, uniq)):
        if gatilhos and cortar_pelo_limiar(store, uniq, 1, 1) == (1, 1):
            mascara |= a_parte.GATILHOS
        nav, bp = da_navegacao(daemon), da_big_picture(daemon)
        if not (nav is not None and nav.age()) and not (bp is not None and bp.agindo(daemon)):
            mascara |= a_parte.BOTOES
    curva = curva_do_analogico.da_peca(store, uniq)
    dita = b""
    if curva is not None:
        troca = curva.troca != (
            bool(curva.trocar_com) and curva_do_analogico.segurado(store, uniq))
        dita = CURVA.pack(
            1, curva.zona_interna, curva.zona_externa, curva_do_analogico.CURVAS.index(curva.forma),
            curva.sensibilidade,
            sum(1 << i for i, e in enumerate(curva_do_analogico.EIXOS) if e in curva.inverter),
            troca, curva.gatilho_inicio, curva.gatilho_fim)
    return a_parte.OQuePassa(mascara, crus, dita)


def dispatch_gamepad(
    daemon: DaemonProtocol,
    state: Any,
    buttons_pressed: frozenset[str],
    *,
    manter: bool = True,
) -> None:
    if manter:
        _avisar_troca_de_modo(daemon)
        bater_a_vibracao(daemon)
        _bater_os_eventos_do_jogo(daemon)
        if a_entrega_acordou(daemon):
            return
    with trava_da_entrada(daemon):
        device = daemon._gamepad_device
        if device is None or _o_p1_e_do_de_fora(daemon):
            return
        if o_pad_da_peca_muda_repousa(device, getattr(daemon, "_motion_reader", None)):
            return
        buttons_pressed, soltos = _apertos_do_primario(daemon, device, buttons_pressed)
        crus = buttons_pressed
        do_edge, tocados_do_edge = pecas_do_edge_do_primario(daemon, device, state)
        buttons_pressed = buttons_pressed | do_edge if do_edge else buttons_pressed
        soltos = soltos | tocados_do_edge
        buttons_pressed = com_os_acionadores(
            daemon, primary_identity(daemon), buttons_pressed, device)
        com_o_ps = buttons_pressed
        buttons_pressed = sem_o_gesto_do_ps(daemon, primary_identity(daemon), buttons_pressed)
        buttons_pressed, soltos = roubar_o_que_navega(daemon, buttons_pressed, soltos)
        buttons_pressed, soltos = levar_o_big_picture(daemon, None, buttons_pressed, soltos)
        store = getattr(daemon, "store", None)
        try:
            l2, r2 = cortar_pelo_limiar(store, primary_identity(daemon), state.l2_raw, state.r2_raw)
            l2, r2 = sem_o_eixo_do_gesto(
                daemon, primary_identity(daemon), com_o_ps, (state.l2_raw, state.r2_raw), l2, r2
            )
            l2, r2 = gatilhos_dos_acionadores(daemon, primary_identity(daemon), l2, r2)
            gatilhos_crus = (l2, r2) == (state.l2_raw, state.r2_raw)
            botoes = buttons_pressed
            arranjo = roteador_ativo(store)
            uniq = primary_identity(daemon) if arranjo is not None else None
            if arranjo is not None:
                botoes, l2 = aplicar_o_toque(
                    daemon, arranjo, uniq=uniq, botoes=botoes, l2=l2, r2=r2)
            if getattr(daemon, "_cursor_do_toque", None):
                _conferir_o_cursor_do_toque(daemon, store)
            if filtro_de_botao.alguma(store):
                botoes, l2, r2, soltos = filtrar_o_botao(
                    store, primary_identity(daemon), botoes, l2, r2, soltos,
                    segurados_na_volta(daemon, primary_identity(daemon)))
            da_mao = botoes
            troca = remapeamento_da_peca(store, primary_identity(daemon))
            if troca:
                botoes, l2, r2 = traduzir_remapeamento(botoes, l2, r2, troca)
            com_modo = ativacao_de_botao.alguma(store)
            if com_modo:
                tocados = traduzir_remapeamento(soltos, 0, 0, troca)[0] if troca else soltos
                botoes, l2, r2, tocados = ativar_o_botao(
                    store, primary_identity(daemon), botoes, l2, r2, tocados,
                    segurados_na_volta(daemon, primary_identity(daemon), troca))
            lx, ly = state.raw_lx, state.raw_ly
            rx, ry = state.raw_rx, state.raw_ry
            com_curva = curva_do_analogico.alguma(store)
            if com_curva:
                lx, ly, rx, ry = moldar_os_analogicos(
                    store, primary_identity(daemon), lx, ly, rx, ry)
            if arranjo is not None:
                lx, ly, rx, ry = aplicar_o_movimento(
                    daemon,
                    arranjo,
                    uniq=uniq,
                    lx=lx,
                    ly=ly,
                    rx=rx,
                    ry=ry,
                    botoes=da_mao,
                )
            if com_curva:
                lx, ly, rx, ry, l2, r2 = entregar_os_analogicos(
                    store, primary_identity(daemon), lx, ly, rx, ry, l2, r2)
            if hasattr(device, "combinar"):
                passa = o_que_passa_direto(
                    daemon, primary_identity(daemon), crus, arranjo, gatilhos_crus)
                soltos = device.combinar(passa, soltos)
            device.forward_analog(lx=lx, ly=ly, rx=rx, ry=ry, l2=l2, r2=r2)
            if com_modo:
                if tocados:
                    device.forward_buttons(botoes | tocados)
            elif soltos:
                com_soltos = da_mao | soltos
                if troca:
                    com_soltos = traduzir_remapeamento(com_soltos, l2, r2, troca)[0]
                device.forward_buttons(com_soltos)
            device.forward_buttons(botoes)
            pump = getattr(device, "pump_ff", None)
            if pump is not None:
                pump()
        except Exception as exc:
            logger.warning("gamepad_dispatch_failed", err=str(exc))


def _dedos_do_toque(estado: Any) -> list[tuple[int, int, int]]:
    pontos = tuple(getattr(estado, "pontos", ()) or ())
    if pontos:
        return [(int(p.identidade), int(p.x), int(p.y)) for p in pontos]
    if getattr(estado, "touching", False):
        return [(-1, int(estado.x), int(estado.y))]
    return []


def aplicar_o_toque(
    daemon: DaemonProtocol,
    arranjo: Any,
    *,
    uniq: str | None,
    botoes: frozenset[str],
    l2: int,
    r2: int = 0,
) -> tuple[frozenset[str], int]:
    try:
        if not uniq:
            return botoes, l2
        if getattr(daemon, "toque_do_computador", False) is True:
            _largar_o_clique(daemon, uniq)
            return botoes, l2
        from hefesto_dualsense4unix.core import roteador_de_movimento as roteador

        store = getattr(daemon, "store", None)
        peca = roteador.da_peca(store, uniq, arranjo)
        if peca is None or peca.toque != roteador.TOQUE_CURSOR:
            _largar_o_clique(daemon, uniq)
        if peca is None or not peca.toca:
            return botoes, l2
        garantir = getattr(daemon, "_garantir_sensor_hub", None)
        if garantir is None:
            return botoes, l2
        perguntar = getattr(garantir(), "toque_da_peca", None)
        leitura = perguntar(uniq) if callable(perguntar) else None
        if leitura is None:
            _largar_o_clique(daemon, uniq)
            return botoes, l2
        estado, clicado = leitura
        dedos = _dedos_do_toque(estado)
        if peca.toque == roteador.TOQUE_ZONAS:
            apertados = roteador.botoes_das_zonas(
                ((x, y) for _dedo, x, y in dedos),
                int(getattr(estado, "largura", 0) or 0),
                int(getattr(estado, "altura", 0) or 0),
            )
            if not apertados:
                return botoes, l2
            if roteador.BOTAO_DA_ZONA_DE_BAIXO in apertados:
                from hefesto_dualsense4unix.core.remapeamento_de_botao import FORCA_CHEIA

                l2 = max(l2, FORCA_CHEIA)
            return botoes | apertados, l2
        dx, dy = roteador.delta_do_toque(store, uniq, dedos, time.monotonic())
        garantir_o_cursor = getattr(daemon, "_garantir_cursor_do_toque", None)
        cursor = garantir_o_cursor() if callable(garantir_o_cursor) else None
        if cursor is not None:
            from hefesto_dualsense4unix.integrations.uinput_mouse import ajuste_ativo

            ajuste, epoca = ajuste_ativo(store)
            cursor.definir_ajuste(ajuste, epoca)
            cursor.ajudar(
                uniq, botoes, l2, r2, da_abertura=segurados_na_volta(daemon, uniq))
            if dx or dy:
                cursor.mover(*roteador.pixels_do_toque(dx, dy, peca), peca=uniq)
            cursor.clicar(uniq, bool(clicado))
        return botoes, l2
    except Exception as exc:
        logger.warning("roteador_do_toque_falhou", err=str(exc))
        return botoes, l2


def _largar_o_clique(daemon: Any, uniq: str) -> None:
    cursor = getattr(daemon, "_cursor_do_toque", None)
    if not cursor:
        return
    with contextlib.suppress(Exception):
        cursor.clicar(uniq, False)


def _conferir_o_cursor_do_toque(daemon: Any, store: Any) -> None:
    from hefesto_dualsense4unix.core import roteador_de_movimento as roteador

    try:
        if not roteador.quer_cursor(store):
            soltar_o_cursor_do_toque(daemon)
            return
        conferir = getattr(getattr(daemon, "_cursor_do_toque", None), "conferir", None)
        if callable(conferir):
            conferir()
    except Exception as exc:
        logger.warning("cursor_do_toque_conferir_falhou", err=str(exc))


_RETIDO_JA_DITO: set[str] = set()


def _primario_da_hora(daemon: Any) -> str | None:
    uniq = getattr(getattr(daemon, "controller", None), "primary_uniq", None)
    return uniq if isinstance(uniq, str) and uniq else None


def apply_game_mic(
    daemon: Any,
    *,
    target_uniq: str | None,
    luz: int | None = None,
    mudo: bool | None = None,
    solta: bool = False,
) -> bool | None:
    from hefesto_dualsense4unix.core.events import EventTopic
    from hefesto_dualsense4unix.daemon.subsystems.luz_do_mic import chave_do_mic

    chave = chave_do_mic(target_uniq)
    if chave is None:
        logger.debug("game_mic_sem_alvo_descartado", target=target_uniq)
        return None
    evento: dict[str, Any] = {"uniq": chave, "em": time.monotonic()}
    if solta:
        evento["solta"] = True
    elif luz is not None:
        evento["luz"] = int(luz)
    elif mudo is not None:
        evento["mudo"] = bool(mudo)
    else:
        return None
    autoridade = getattr(daemon, "display_authority", "unknown")
    if not solta and autoridade == "daemon":
        if chave not in _RETIDO_JA_DITO:
            _RETIDO_JA_DITO.add(chave)
            logger.info("mic_do_jogo_retido_sem_jogo", uniq=chave, autoridade=autoridade)
        return False
    _RETIDO_JA_DITO.discard(chave)
    publicar = getattr(getattr(daemon, "bus", None), "publish", None)
    if not callable(publicar):
        logger.debug("game_mic_sem_barramento", uniq=chave)
        return None
    publicar(EventTopic.MIC_DO_JOGO, evento)
    return True


def ralos_do_mic(daemon: Any, alvo: Callable[[], str | None]) -> dict[str, Any]:
    luz_entregue_a: set[str] = set()

    def _luz(valor: int | None) -> bool | None:
        if valor is None:
            alvos = tuple(luz_entregue_a)
            luz_entregue_a.clear()
            for quem in alvos:
                apply_game_mic(daemon, target_uniq=quem, solta=True)
            return True
        uniq = alvo()
        aplicado = apply_game_mic(daemon, target_uniq=uniq, luz=valor)
        if aplicado and uniq:
            luz_entregue_a.add(uniq)
        return aplicado

    def _mudo(mudo: bool) -> bool | None:
        return apply_game_mic(daemon, target_uniq=alvo(), mudo=mudo)

    return {"mic_led_sink": _luz, "mic_mute_sink": _mudo}


def soltar_o_cursor_do_toque(daemon: Any) -> None:
    cursor = getattr(daemon, "_cursor_do_toque", None)
    if cursor is None:
        return
    if cursor is not False:
        with contextlib.suppress(Exception):
            cursor.stop()
    daemon._cursor_do_toque = None


def _rotulo_do_jogador(coop: Any, player: Any) -> str:
    indice = getattr(player, "player_index", None)
    if not isinstance(indice, int) or isinstance(indice, bool):
        return "?"
    perguntar = getattr(coop, "numero_do_diario", None)
    if callable(perguntar):
        with contextlib.suppress(Exception):
            numero = perguntar(getattr(player, "identity", None), indice)
            if isinstance(numero, int) and not isinstance(numero, bool) and numero >= 1:
                return str(numero)
    return str(indice)


_ATRIBUTO_DO_NUMERO_DO_JOGO = "_numero_que_o_jogo_escreveu"


def _marcas_do_numero_do_jogo(daemon: Any) -> dict[str, tuple[int | None, int | None]] | None:
    marcas = getattr(daemon, _ATRIBUTO_DO_NUMERO_DO_JOGO, None)
    if isinstance(marcas, dict):
        return marcas
    novas: dict[str, tuple[int | None, int | None]] = {}
    try:
        setattr(daemon, _ATRIBUTO_DO_NUMERO_DO_JOGO, novas)
    except Exception:
        return None
    return novas


def _o_numero_que_o_jogo_escreveu(daemon: Any, bits: Any, target_uniq: str) -> None:
    try:
        from hefesto_dualsense4unix.core.backend_pydualsense import (
            _endereco_mascarado,
            numero_do_desenho,
        )

        jogo = numero_do_desenho(bits)
        hefesto: int | None = None
        perguntar = getattr(getattr(daemon, "identity_registry", None), "numero_da_lampada", None)
        if callable(perguntar):
            bruto = perguntar(target_uniq, assign=False)
            if isinstance(bruto, int) and not isinstance(bruto, bool) and bruto >= 1:
                hefesto = bruto
        marcas = _marcas_do_numero_do_jogo(daemon)
        if marcas is None or marcas.get(target_uniq) == (jogo, hefesto):
            return
        marcas[target_uniq] = (jogo, hefesto)
        logger.info(
            "o_numero_que_o_jogo_escreveu",
            uniq=_endereco_mascarado(target_uniq) or "?",
            jogo="?" if jogo is None else jogo,
            hefesto=hefesto,
            concorda=jogo is not None and jogo == hefesto,
        )
    except Exception as exc:
        logger.debug("o_numero_que_o_jogo_escreveu_falhou", err=str(exc))


def _esquecer_o_numero_do_jogo(daemon: Any, target_uniq: str | None) -> None:
    if target_uniq is None:
        return
    marcas = getattr(daemon, _ATRIBUTO_DO_NUMERO_DO_JOGO, None)
    if isinstance(marcas, dict):
        marcas.pop(target_uniq, None)


class ApertosVistos:
    __slots__ = ("contagem", "leitor", "pad", "pronto_em")

    def __init__(self) -> None:
        self.leitor: Any = None
        self.pad: Any = None
        self.pronto_em: Any = None
        self.contagem: dict[str, int] = {}

    def soltos(
        self,
        *,
        leitor: Any,
        pad: Any,
        pronto_em: Any,
        apertos: Any,
        apertados: frozenset[str],
    ) -> frozenset[str]:
        contagem = apertos if isinstance(apertos, dict) else {}
        mesmo_par = (
            leitor is self.leitor and pad is self.pad and pronto_em == self.pronto_em
        )
        antes = self.contagem
        self.leitor, self.pad, self.pronto_em, self.contagem = leitor, pad, pronto_em, contagem
        if not mesmo_par or not contagem:
            return frozenset()
        if any(contagem.get(nome, 0) < vezes for nome, vezes in antes.items()):
            return frozenset()
        return frozenset(
            nome
            for nome, vezes in contagem.items()
            if vezes > antes.get(nome, 0) and nome not in apertados
        )

    def das_pecas(
        self, pecas: Any, pad: Any, pronto_em: Any
    ) -> tuple[frozenset[str], frozenset[str]]:
        return pecas.apertados, self.soltos(
            leitor=pecas.leitor, pad=pad, pronto_em=pronto_em,
            apertos=pecas.apertos, apertados=pecas.apertados)


_ATRIBUTO_DOS_APERTOS_DO_P1 = "_apertos_vistos_do_p1"
_ATRIBUTO_DAS_PECAS_DO_P1 = "_pecas_do_edge_vistas_do_p1"
_OS_DO_EDGE = frozenset(BOTOES_DO_EDGE.values())


def botoes_do_edge_no_estado(state: Any) -> frozenset[str]:
    apertados = getattr(state, "buttons_pressed", None)
    if not isinstance(apertados, frozenset):
        return frozenset()
    return apertados & _OS_DO_EDGE


def pecas_do_edge_do_primario(
    daemon: Any, device: Any, state: Any
) -> tuple[frozenset[str], frozenset[str]]:
    ler = getattr(getattr(daemon, "controller", None), "pecas_do_edge_agora", None)
    if not callable(ler):
        return botoes_do_edge_no_estado(state), frozenset()
    vistos = getattr(daemon, _ATRIBUTO_DAS_PECAS_DO_P1, None)
    if not isinstance(vistos, ApertosVistos):
        vistos = ApertosVistos()
        setattr(daemon, _ATRIBUTO_DAS_PECAS_DO_P1, vistos)
    return vistos.das_pecas(ler(), device, getattr(daemon, "_input_ready_at", None))


def esquecer_as_pecas_do_edge_do_primario(daemon: Any) -> None:
    setattr(daemon, _ATRIBUTO_DAS_PECAS_DO_P1, None)


def com_as_pecas_do_edge_de_agora(daemon: Any, state: Any) -> Any:
    na_mao, tocadas = pecas_do_edge_do_primario(daemon, None, state)
    return replace(state, buttons_pressed=(state.buttons_pressed - _OS_DO_EDGE) | na_mao | tocadas)


def _apertos_do_primario(
    daemon: Any, device: Any, buttons_pressed: frozenset[str]
) -> tuple[frozenset[str], frozenset[str]]:
    try:
        leitor = getattr(getattr(daemon, "controller", None), "_evdev", None)
        if leitor is None or not leitor.is_available():
            return buttons_pressed, frozenset()
        retrato = leitor.snapshot()
        apertados = getattr(retrato, "buttons_pressed", None)
        apertos = getattr(retrato, "apertos", None)
        if not isinstance(apertados, frozenset) or not isinstance(apertos, dict):
            return buttons_pressed, frozenset()
        vistos = getattr(daemon, _ATRIBUTO_DOS_APERTOS_DO_P1, None)
        if not isinstance(vistos, ApertosVistos):
            vistos = ApertosVistos()
            setattr(daemon, _ATRIBUTO_DOS_APERTOS_DO_P1, vistos)
        soltos = vistos.soltos(
            leitor=leitor,
            pad=device,
            pronto_em=getattr(daemon, "_input_ready_at", None),
            apertos=apertos,
            apertados=apertados,
        )
        return apertados, soltos
    except Exception as exc:
        logger.debug("apertos_do_primario_falhou", err=str(exc))
        return buttons_pressed, frozenset()


_SELOS_DOS_PERFIS: dict[str, tuple[float, Any]] = {}


def _selo_do_que_vale(nome: str | None) -> Any:
    maquina = _selo_da_maquina_a_cada_segundo()
    if nome is None:
        return (maquina, None)
    agora = time.monotonic()
    quando, selo = _SELOS_DOS_PERFIS.get(nome, (float("-inf"), None))
    if agora - quando >= 1.0:
        selo = None
        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.profiles.loader import arquivo_do_perfil

            alvo = arquivo_do_perfil(nome)
            if alvo is not None:
                st = alvo.stat()
                selo = (st.st_ino, st.st_mtime_ns, st.st_size)
        _SELOS_DOS_PERFIS[nome] = (agora, selo)
    return (maquina, selo)


PROCURAR_O_ACIONADOR_A_CADA_S = 3.0
REPEDIR_O_RECUSADO_ATE_S = 300.0
OLHAR_O_FOCO_A_CADA_S = 1.0
_EV_SYN = 0
_EV_KEY = 1
_SYN_REPORT = 0
_SYN_DROPPED = 3


@dataclass
class _AcionadorAberto:
    evento: str
    dispositivo: Any
    preso: bool = False
    apertadas: set[int] = field(default_factory=set)
    no_buraco: bool = False
    apertos: dict[int, int] = field(default_factory=dict)
    saiu: bool = False
    no_kernel: bool = False
    vez: threading.Lock = field(default_factory=threading.Lock)

    def __post_init__(self) -> None:
        self.no_kernel = self.preso

    def acertar(self) -> None:
        with self.vez:
            if self.no_kernel == self.preso:
                return
            self.no_kernel = self.preso
            try:
                if self.preso:
                    self.dispositivo.grab()
                else:
                    soltar_no_kernel(self.dispositivo)
            except Exception as exc:
                logger.info("acionador_grab_falhou", evento=self.evento, err=str(exc))

    def fechar(self) -> None:
        self.acertar()
        with contextlib.suppress(OSError):
            self.dispositivo.close()


class PonteDosAcionadores:
    def __init__(self, *, raiz: Any = None, abrir: Callable[[str], Any] | None = None,
                 relogio: Callable[[], float] | None = None) -> None:
        from hefesto_dualsense4unix.utils.maquina import abrir_o_aparelho_de_entrada

        self._raiz = raiz
        self._abrir = abrir or abrir_o_aparelho_de_entrada
        self._relogio = relogio or time.monotonic
        self._abertos: dict[str, _AcionadorAberto] = {}
        self._declarados: dict[str, Any] = {}
        self._sem_permissao: set[str] = set()
        self._recusas: dict[str, tuple[str, int, float]] = {}
        self._procurou_em: float | None = None
        self._olhou_o_foco_em: float | None = None
        self._em_jogo = False
        self._trava = threading.RLock()
        self._fio: _FioDosAcionadores | None = None
        self._vistos: dict[tuple[str, str, str], _Vista] = {}
        self._retratos: dict[tuple[str, str], frozenset[str]] = {}

    def andar(self, declarados: Any, jogo_em_foco: Callable[[], bool],
              entrega: _Entrega = None) -> None:
        vivos = {k: v for k, v in declarados.items()
                 if isinstance(k, str) and getattr(v, "teclas", None)} if isinstance(
                     declarados, dict) else {}
        self._declarados = vivos
        self._sem_permissao &= set(vivos)
        self._recusas = {c: r for c, r in self._recusas.items() if c in vivos}
        for chave in [c for c in self._abertos if c not in vivos]:
            self._fechar(chave)
        if not vivos:
            return
        agora = self._relogio()
        faltam = [c for c in vivos if c not in self._abertos]
        if faltam and (self._procurou_em is None
                       or agora - self._procurou_em >= PROCURAR_O_ACIONADOR_A_CADA_S):
            self._procurou_em = agora
            self._procurar(faltam, agora)
        if self._olhou_o_foco_em is None or agora - self._olhou_o_foco_em >= OLHAR_O_FOCO_A_CADA_S:
            self._olhou_o_foco_em = agora
            try:
                self._em_jogo = bool(jogo_em_foco())
            except Exception:
                self._em_jogo = False
        _varrer_a_ponte(self)
        for chave, aberto in list(self._abertos.items()):
            self._prender(aberto, self._em_jogo and _ha_quem_entregue_ao(self, chave, entrega))

    def apertados(self, controle: object) -> frozenset[str]:
        with self._trava:
            return _botoes_da_ponte(self, controle, lambda _chave, aberto: aberto.apertadas)

    def retrato(self, controle: object, papel: str, pad: Any = None,
                pronto_em: Any = None) -> tuple[frozenset[str], bool]:
        tocou = False

        def codigos(chave_do_aparelho: str, aberto: _AcionadorAberto) -> set[int]:
            nonlocal tocou
            vista = (chave_do_aparelho, _chave_do(controle), papel)
            antes, agora = self._vistos.get(vista), dict(aberto.apertos)
            self._vistos[vista] = (aberto, pad, pronto_em, agora)
            if antes is None or not _mesma_vista(antes, aberto, pad, pronto_em):
                return set(aberto.apertadas)
            tocados = {c for c, n in agora.items() if n > antes[3].get(c, 0)}
            tocou = tocou or bool(tocados - aberto.apertadas)
            return aberto.apertadas | tocados

        with self._trava:
            botoes = _botoes_da_ponte(self, controle, codigos)
            self._retratos[(_chave_do(controle), papel)] = botoes
        return botoes, tocou

    def parar(self) -> None:
        for chave in list(self._abertos):
            self._fechar(chave)
        fio, self._fio = self._fio, None
        if fio is not None:
            fio.parar()

    def _procurar(self, faltam: list[str], agora: float) -> None:
        from hefesto_dualsense4unix.utils.maquina import (
            FRASE_SEM_PERMISSAO_DE_LER,
            aparelhos_de_entrada,
        )

        for aparelho in aparelhos_de_entrada(self._raiz):
            chave = aparelho.chave
            if chave not in faltam or chave in self._abertos:
                continue
            recusa = self._recusas.get(chave)
            if recusa is not None and recusa[0] == aparelho.evento and agora < recusa[2] + min(
                    PROCURAR_O_ACIONADOR_A_CADA_S * 2 ** (recusa[1] - 1),
                    REPEDIR_O_RECUSADO_ATE_S):
                continue
            try:
                dispositivo = self._abrir(aparelho.evento)
            except PermissionError:
                seguidas = recusa[1] + 1 if recusa and recusa[0] == aparelho.evento else 1
                self._recusas[chave] = (aparelho.evento, seguidas, agora)
                if chave not in self._sem_permissao:
                    self._sem_permissao.add(chave)
                    logger.warning("acionador_sem_permissao", evento=aparelho.evento,
                                   nome=aparelho.nome, frase=FRASE_SEM_PERMISSAO_DE_LER)
                continue
            except Exception as exc:
                logger.info("acionador_nao_abriu", evento=aparelho.evento, err=str(exc))
                continue
            self._sem_permissao.discard(chave)
            self._recusas.pop(chave, None)
            with self._trava:
                self._abertos[chave] = _AcionadorAberto(aparelho.evento, dispositivo)
            if self._fio is not None:
                self._fio.avisar()
            elif isinstance(getattr(dispositivo, "fd", None), int):
                self._fio = _FioDosAcionadores(self)
            logger.info("acionador_aberto", evento=aparelho.evento, nome=aparelho.nome)

    def _ler(self, chave: str) -> bool:
        aberto = self._abertos[chave]
        antes = (frozenset(aberto.apertadas), sum(aberto.apertos.values()))
        try:
            while (ev := aberto.dispositivo.read_one()) is not None:
                tipo = getattr(ev, "type", None)
                if tipo == _EV_SYN and ev.code == _SYN_DROPPED:
                    aberto.no_buraco = True
                elif tipo == _EV_SYN and ev.code == _SYN_REPORT and aberto.no_buraco:
                    aberto.no_buraco = False
                    aberto.apertadas = {int(c) for c in aberto.dispositivo.active_keys()}
                if tipo != _EV_KEY or aberto.no_buraco:
                    continue
                if ev.value == 0:
                    aberto.apertadas.discard(int(ev.code))
                    continue
                if ev.value == 1:
                    aberto.apertos[int(ev.code)] = aberto.apertos.get(int(ev.code), 0) + 1
                aberto.apertadas.add(int(ev.code))
        except OSError as exc:
            logger.info("acionador_saiu", evento=aberto.evento, err=str(exc))
            aberto.saiu = True
        return aberto.saiu or antes != (frozenset(aberto.apertadas), sum(aberto.apertos.values()))

    def _prender(self, aberto: _AcionadorAberto, prender: bool) -> None:
        if aberto.preso == prender:
            return
        aberto.preso = prender
        if not correr_fora_do_laco(aberto.acertar):
            aberto.acertar()

    def _fechar(self, chave: str) -> None:
        with self._trava:
            aberto = self._abertos.pop(chave, None)
            for vista in [v for v in self._vistos if v[0] == chave]:
                del self._vistos[vista]
        if aberto is None:
            return
        if self._fio is not None:
            self._fio.largar()
        aberto.preso = False
        if not correr_fora_do_laco(aberto.fechar):
            aberto.fechar()


_ATRIBUTO_DA_PONTE = "_ponte_dos_acionadores"


def gatilhos_dos_acionadores(daemon: Any, uniq: object, l2: int, r2: int) -> tuple[int, int]:
    from hefesto_dualsense4unix.core.remapeamento_de_botao import FORCA_CHEIA, GATILHOS

    ponte = getattr(daemon, _ATRIBUTO_DA_PONTE, None)
    teclas = _ultimo_retrato(ponte, uniq) if isinstance(ponte, PonteDosAcionadores) else frozenset()
    return (FORCA_CHEIA if GATILHOS["l2"] in teclas else l2,
            FORCA_CHEIA if GATILHOS["r2"] in teclas else r2)


def parar_os_acionadores(daemon: Any) -> None:
    ponte = getattr(daemon, _ATRIBUTO_DA_PONTE, None)
    if isinstance(ponte, PonteDosAcionadores):
        ponte.parar()


def _decisao_do_arme(daemon: Any) -> str | None:
    from hefesto_dualsense4unix.daemon.subsystems.game_signal import decisao_do_arme

    return decisao_do_arme(daemon)


def _parar_o_pad_do_p1(daemon: DaemonProtocol, device: Any, *, estacionar: bool = True) -> None:
    if _daemon_parando(daemon):
        device.stop()
        return
    from hefesto_dualsense4unix.daemon.subsystems.coop import _soltar_o_pad
    from hefesto_dualsense4unix.integrations.uhid_gamepad import parar_fora_do_tique

    _soltar_o_pad(device)
    parar_fora_do_tique(device, estacionar=estacionar)


class _PassoDoP1:
    def __init__(self, chave: object, passo: Callable[[str], object]) -> None:
        self.chave = chave
        self.passo = passo

    def __call__(self, desfecho: str) -> None:
        self.passo(desfecho)


def seguir_o_p1_uma_vez(
    contexto: OP1QueNasce, chave: object, passo: Callable[[str], object]
) -> None:
    if any(isinstance(p, _PassoDoP1) and p.chave == chave for p in contexto.depois):
        return
    contexto.depois.append(_PassoDoP1(chave, passo))


def vibrar_o_externo(
    daemon: DaemonProtocol, motor: Any, uniq: str, weak: int, strong: int
) -> tuple[int, int] | None:
    try:
        mult_fraco, mult_forte = _mults_por_motor(daemon, time.monotonic(), uniq)
    except Exception:
        mult_fraco = mult_forte = 1.0
    par = (
        max(0, min(255, round(weak * mult_fraco))),
        max(0, min(255, round(strong * mult_forte))),
    )
    if not motor.vibrar(*par):
        return None
    return par


def ponte_dos_acionadores(daemon: Any) -> PonteDosAcionadores | None:
    ponte = getattr(daemon, _ATRIBUTO_DA_PONTE, None)
    if isinstance(ponte, PonteDosAcionadores):
        return ponte
    declarados = getattr(getattr(daemon, "_maquina", None), "acionadores", None)
    if not isinstance(declarados, dict) or not declarados:
        return None
    ponte = PonteDosAcionadores()
    setattr(daemon, _ATRIBUTO_DA_PONTE, ponte)
    return ponte


def andar_os_acionadores(daemon: Any) -> None:
    ponte = ponte_dos_acionadores(daemon)
    if ponte is None:
        return
    with passos_do_daemon(daemon, LACO_DO_POLL).isolado("acionadores"):
        ponte.andar(getattr(getattr(daemon, "_maquina", None), "acionadores", None),
                    lambda: _ha_jogo_em_foco(daemon),
                    lambda controle: _ha_quem_entregue(daemon, controle))
        if isinstance(ponte, PonteDosAcionadores):
            _retratar_as_maos(ponte, getattr(daemon, "_input_ready_at", None))


def com_os_acionadores(daemon: Any, uniq: object, botoes: frozenset[str], pad: Any = None,
                       *, papel: str = "pad") -> frozenset[str]:
    ponte = getattr(daemon, _ATRIBUTO_DA_PONTE, None)
    if not isinstance(ponte, PonteDosAcionadores):
        return botoes
    extra, tocou = ponte.retrato(uniq, papel, pad, getattr(daemon, "_input_ready_at", None))
    if tocou:
        _acordar_a_entrega()
    return botoes | extra if extra else botoes


def _botoes_da_ponte(ponte: PonteDosAcionadores, controle: object,
                     codigos_de: Callable[[str, _AcionadorAberto], set[int]]) -> frozenset[str]:
    from hefesto_dualsense4unix.core.remapeamento_de_botao import GATILHOS, chave

    alvo = chave(controle)
    if not alvo or not ponte._abertos:
        return frozenset()
    botoes: set[str] = set()
    for chave_do_aparelho, aberto in list(ponte._abertos.items()):
        declarado = ponte._declarados.get(chave_do_aparelho)
        if aberto.saiu or declarado is None or getattr(declarado, "controle", None) != alvo:
            continue
        teclas = getattr(declarado, "teclas", None) or {}
        for codigo in tuple(codigos_de(chave_do_aparelho, aberto)):
            botao = teclas.get(str(codigo))
            if botao:
                botoes.add(GATILHOS.get(botao, botao))
    return frozenset(botoes)


def _ultimo_retrato(
    ponte: PonteDosAcionadores, controle: object, papel: str = "pad"
) -> frozenset[str]:
    with ponte._trava:
        return ponte._retratos.get((_chave_do(controle), papel), frozenset())


def _varrer_a_ponte(ponte: PonteDosAcionadores) -> None:
    with ponte._trava:
        for chave in list(ponte._abertos):
            ponte._ler(chave)
    for chave in [c for c, aberto in list(ponte._abertos.items()) if aberto.saiu]:
        ponte._fechar(chave)


_Vista = tuple[_AcionadorAberto, Any, Any, dict[int, int]]
ESPERA_DO_FIO_DOS_ACIONADORES_S = 1.0


def _mesma_vista(antes: _Vista, aberto: _AcionadorAberto, pad: Any, pronto_em: Any) -> bool:
    return antes[0] is aberto and antes[1] is pad and antes[2] == pronto_em


PAPEL_DAS_MAOS = "mãos"

_Entrega = Callable[[str], bool] | None


def _chave_do(controle: object) -> str:
    from hefesto_dualsense4unix.core.remapeamento_de_botao import chave

    return chave(controle)


def _ha_quem_entregue_ao(ponte: PonteDosAcionadores, chave_do_aparelho: str,
                         entrega: _Entrega) -> bool:
    if entrega is None:
        return True
    controle = getattr(ponte._declarados.get(chave_do_aparelho), "controle", None)
    try:
        return bool(entrega(_chave_do(controle)))
    except Exception as exc:
        logger.debug("acionador_sem_resposta_de_quem_entrega", err=str(exc))
        return False


def _ha_quem_entregue(daemon: Any, controle: str) -> bool:
    from hefesto_dualsense4unix.daemon.subsystems.coop import o_coop_entrega_a

    if controle and controle == _chave_do(primary_identity(daemon)):
        if getattr(daemon, "_gamepad_device", None) is not None and not _o_p1_e_do_de_fora(daemon):
            return True
    elif controle and o_coop_entrega_a(daemon, controle):
        return True
    return a_emulacao_de_mouse_e_teclado_entrega(daemon)


def a_emulacao_de_mouse_e_teclado_entrega(daemon: Any) -> bool:
    from hefesto_dualsense4unix.daemon.subsystems.navegacao_interna import uso_geral_vale

    if any(bool(getattr(daemon, nome, False))
           for nome in ("_paused", "_native_mode", "_emulation_suppressed")):
        return False
    if getattr(daemon, "_mouse_device", None) is None and getattr(
            daemon, "_keyboard_device", None) is None:
        return False
    return bool(uso_geral_vale(daemon))


def _retratar_as_maos(ponte: PonteDosAcionadores, pronto_em: Any) -> None:
    controles = {_chave_do(getattr(d, "controle", None)) for d in ponte._declarados.values()}
    controles.discard("")
    with ponte._trava:
        for chave_e_papel in [k for k in ponte._retratos
                              if k[1] == PAPEL_DAS_MAOS and k[0] not in controles]:
            del ponte._retratos[chave_e_papel]
    for controle in controles:
        ponte.retrato(controle, PAPEL_DAS_MAOS, None, pronto_em)


def acionadores_nas_maos(daemon: Any, controle: object) -> frozenset[str]:
    ponte = getattr(daemon, _ATRIBUTO_DA_PONTE, None)
    if not isinstance(ponte, PonteDosAcionadores):
        return frozenset()
    return _ultimo_retrato(ponte, controle, PAPEL_DAS_MAOS)


class _FioDosAcionadores:

    def __init__(self, ponte: PonteDosAcionadores) -> None:
        self._ponte = ponte
        self._le, self._escreve = os.pipe()
        os.set_blocking(self._le, False)
        os.set_blocking(self._escreve, False)
        self._condicao = threading.Condition()
        self._pedida = 0
        self._vista = 0
        self._parando = False
        self._fio = threading.Thread(target=self._rodar, name="hefesto-acionadores", daemon=True)
        self._fio.start()

    def avisar(self) -> int:
        with self._condicao:
            self._pedida += 1
            pedida = self._pedida
        with contextlib.suppress(OSError):
            os.write(self._escreve, b"!")
        return pedida

    def largar(self) -> None:
        pedida = self.avisar()
        if threading.current_thread() is self._fio:
            return
        with self._condicao:
            self._condicao.wait_for(
                lambda: self._vista >= pedida or not self._fio.is_alive(),
                timeout=ESPERA_DO_FIO_DOS_ACIONADORES_S)

    def parar(self) -> None:
        self._parando = True
        self.avisar()
        if threading.current_thread() is not self._fio:
            self._fio.join(timeout=ESPERA_DO_FIO_DOS_ACIONADORES_S)
        for fd in (self._le, self._escreve):
            with contextlib.suppress(OSError):
                os.close(fd)

    def _fds(self) -> dict[int, str]:
        ponte = self._ponte
        with ponte._trava:
            return {fd: chave for chave, aberto in ponte._abertos.items()
                    if not aberto.saiu
                    and isinstance(fd := getattr(aberto.dispositivo, "fd", None), int)}

    def _rodar(self) -> None:
        import select

        while not self._parando:
            with self._condicao:
                pedida = self._pedida
            fds = self._fds()
            with self._condicao:
                self._vista = pedida
                self._condicao.notify_all()
            espera = select.poll()
            for fd in (self._le, *fds):
                espera.register(fd, select.POLLIN)
            try:
                prontos = {fd for fd, _ev in espera.poll(ESPERA_DO_FIO_DOS_ACIONADORES_S * 1000)}
            except OSError as exc:
                logger.debug("acionadores_poll_falhou", err=str(exc))
                continue
            if self._le in prontos:
                with contextlib.suppress(OSError):
                    while os.read(self._le, 512):
                        pass
            if self._ler([fds[fd] for fd in prontos if fd in fds]):
                _acordar_a_entrega()

    def _ler(self, chaves: list[str]) -> bool:
        ponte, mudou = self._ponte, False
        with ponte._trava:
            for chave in chaves:
                if chave in ponte._abertos and not ponte._abertos[chave].saiu:
                    mudou = ponte._ler(chave) or mudou
        return mudou


def _acordar_a_entrega() -> None:
    from hefesto_dualsense4unix.core.evdev_reader import _acordar_quem_entrega_ao_jogo

    _acordar_quem_entrega_ao_jogo()


__all__ = [
    "DESFECHOS_EMULACAO_ATIVA",
    "EMU_APLICADO",
    "EMU_BLOQUEADO_POR_JOGO",
    "EMU_DESLIGADO",
    "EMU_FALHOU",
    "EMU_JA_ESTAVA",
    "LAUNCH_RECONCILE_INTERVAL_SEC",
    "ORIGEM_DO_RECONECTAR",
    "ORIGENS_GESTO_DO_USUARIO",
    "ORIGENS_QUE_PASSAM_COM_O_JOGO",
    "REBACKEND_COOLDOWN_SEC",
    "PonteDosAcionadores",
    "TravaDaEntrada",
    "a_emulacao_de_mouse_e_teclado_entrega",
    "acionadores_nas_maos",
    "andar_os_acionadores",
    "anotar_rumble_no_vpad",
    "aplicar_o_toque",
    "apply_game_lightbar",
    "apply_game_mic",
    "apply_game_player_leds",
    "apply_game_rumble",
    "apply_game_trigger",
    "com_os_acionadores",
    "cortar_pelo_limiar",
    "dedup_status",
    "depois_do_p1",
    "dispatch_gamepad",
    "end_game_output_session",
    "esconder_o_fisico_para_o_jogo",
    "esperar_o_p1_que_nasce",
    "esquecer_motores_do_perfil",
    "fechar_o_p1_que_nasceu",
    "gatilhos_dos_acionadores",
    "make_primary_replica_sinks",
    "make_primary_rumble_sink",
    "notify_vpad_degradado",
    "o_p1_nasce_pelo_fio",
    "o_p1_que_nasce",
    "o_pad_da_peca_muda_repousa",
    "parar_os_acionadores",
    "ponte_dos_acionadores",
    "ralos_do_mic",
    "read_primary_calibration",
    "rehide_physical_hidraw",
    "seguir_o_p1_uma_vez",
    "segurados_na_volta",
    "sem_o_eixo_do_gesto",
    "sem_o_gesto_do_ps",
    "soltar_o_cursor_do_toque",
    "soltar_o_que_o_controle_segurava",
    "start_gamepad_emulation",
    "start_gamepad_emulation_desfecho",
    "start_motion_reader",
    "steam_input_excecao_ativa",
    "stop_gamepad_emulation",
    "stop_motion_reader",
    "sync_steam_input_exception",
    "trava_da_entrada",
    "upgrade_primary_vpad_to_uhid",
    "vibrar_o_externo",
    "vpad_vivo",
]


def _o_p1_e_do_de_fora(daemon: Any) -> bool:
    from hefesto_dualsense4unix.daemon.subsystems.coop import o_p1_e_do_de_fora

    return o_p1_e_do_de_fora(daemon)


def _a_economia_de(daemon: Any, uniq: str) -> tuple[bool, bool]:
    from hefesto_dualsense4unix.core.rumble import _orcamento_declarado, teto_do_orcamento
    from hefesto_dualsense4unix.profiles.schema import controles_em_economia

    mesa = teto_do_orcamento(_orcamento_declarado(getattr(daemon, "config", None))) is not None
    cartao = (_chave_da_peca(uniq) or uniq) in controles_em_economia()
    return mesa or cartao, cartao and not mesa


def _forca_sem_a_economia(daemon: Any, now: float, uniq: str) -> float:
    from hefesto_dualsense4unix.core.rumble import forca_do_controle
    from hefesto_dualsense4unix.daemon.ipc_rumble_policy import (
        ESCALA_DA_VIBRACAO,
        _bateria_para_a_forca,
        _uniq_do_primario,
        memoria_do_auto_por_controle,
        memoria_viva_do_auto,
    )
    from hefesto_dualsense4unix.daemon.lifecycle import AUTO_DEBOUNCE_SEC

    controller = getattr(daemon, "controller", None)
    alvo = _chave_da_peca(uniq) or uniq
    e_o_primario = alvo == _uniq_do_primario(controller)
    memoria = dict(memoria_do_auto_por_controle(daemon))
    if e_o_primario and alvo not in memoria:
        memoria[alvo] = memoria_viva_do_auto(daemon)
    escala = _escalas_do_perfil_ativo(daemon).get(alvo)
    mult = forca_do_controle(
        daemon.config, alvo, _bateria_para_a_forca(daemon, alvo, do_primario=e_o_primario),
        memoria, now, escala=escala, auto_debounce_sec=AUTO_DEBOUNCE_SEC, com_o_teto=False,
    )
    return mult * ESCALA_DA_VIBRACAO.de(alvo)


def _escalas_do_perfil_ativo(daemon: Any) -> dict[str, float]:
    nome = getattr(getattr(daemon, "store", None), "active_profile", None)
    nome = nome if isinstance(nome, str) and nome else None
    selo = _selo_do_que_vale(nome)
    cache = getattr(daemon, "_rumble_escalas", None)
    if isinstance(cache, tuple) and len(cache) == 3 and cache[0] == nome and cache[2] == selo:
        return dict(cache[1])
    mapa: dict[str, float] = {}
    try:
        from hefesto_dualsense4unix.profiles.loader import load_profile
        from hefesto_dualsense4unix.profiles.manager import _controllers_to_rumble_scales
        from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_computador, o_que_vale

        perfil = o_que_vale(load_profile(nome)) if nome is not None else None
        cru = _controllers_to_rumble_scales(
            perfil.controllers if perfil is not None else o_computador().controles or None,
            getattr(perfil, "rumble", None),
        )
        mapa = {chave: f for uniq, f in cru.items() if (chave := _chave_da_peca(uniq)) is not None}
    except Exception:
        logger.debug("rumble_escalas_perfil_ilegivel", exc_info=True)
    try:
        daemon._rumble_escalas = (nome, mapa, selo)
    except AttributeError:
        logger.debug("rumble_escalas_sem_memoria", exc_info=True)
    return mapa


def _o_piso_do_jogo(
    daemon: Any, target_uniq: str | None, vpad: Any
) -> tuple[float, float] | tuple[None, None]:
    if getattr(vpad, "backend", None) != "uinput" or not isinstance(target_uniq, str):
        return None, None
    if not target_uniq or not _a_economia_de(daemon, target_uniq)[0]:
        return None, None
    now = time.monotonic()
    from hefesto_dualsense4unix.core.rumble import fracao_do_jogo_na_economia
    from hefesto_dualsense4unix.daemon.ganho_da_haptica import GANHO

    com = _game_rumble_mult(daemon, now, target_uniq)
    sem = _forca_sem_a_economia(daemon, now, target_uniq)
    via = GANHO.fator(target_uniq)
    no_dedo = fracao_do_jogo_na_economia(
        com * GANHO.fator_nosso(target_uniq), sem * GANHO.fator_sem_a_economia(target_uniq)
    )
    return fracao_do_jogo_na_economia(com, sem), (no_dedo / via if via > 0.0 else 0.0)


def _par_do_pedido(weak: int, strong: int, mult_fraco: float, mult_forte: float) -> tuple[int, int]:
    return max(0, min(255, round(weak * mult_fraco))), max(0, min(255, round(strong * mult_forte)))


def _par_na_haptica(
    daemon: Any, agora: float, target_uniq: str | None, pedido: tuple[int, int],
    piso: tuple[float, float] | tuple[None, None], motores: tuple[int, int],
) -> tuple[int, int]:
    if piso[1] is None:
        return motores
    mult_fraco, mult_forte = _mults_por_motor(daemon, agora, target_uniq, piso[1])
    return _par_do_pedido(pedido[0], pedido[1], mult_fraco, mult_forte)


def a_ponte_tem_acionador_aberto(daemon: Any) -> bool:
    ponte = getattr(daemon, _ATRIBUTO_DA_PONTE, None)
    return isinstance(ponte, PonteDosAcionadores) and bool(ponte._abertos)
