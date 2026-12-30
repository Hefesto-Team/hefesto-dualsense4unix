from __future__ import annotations

import asyncio
import contextlib
import contextvars
import functools
import gc
import importlib
import inspect
import math
import os
import pkgutil
import signal
import sys
import threading
import time
from collections.abc import Awaitable, Callable, Coroutine
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, Literal, cast, get_args

from hefesto_dualsense4unix.core import o_dono_do_evento as _ode
from hefesto_dualsense4unix.core.controller import ControllerState, IController
from hefesto_dualsense4unix.core.ds_output_report import (
    SAIDA_L_FONE_R_ALTO_FALANTE,
    SAIDA_SO_NO_ALTO_FALANTE,
)
from hefesto_dualsense4unix.core.events import EventBus, EventTopic
from hefesto_dualsense4unix.core.ritmo_do_fio import PISO_DA_VOLTA_S
from hefesto_dualsense4unix.core.taxa_do_laco import DEFAULT_POLL_HZ, orcamento_do_tique_s
from hefesto_dualsense4unix.daemon import passos_do_laco as _passos_do_laco
from hefesto_dualsense4unix.daemon.battery_journal import (
    INTERVALO_SONDA_S,
    diario_da_bateria,
    registrar_queda_da_bateria,
)
from hefesto_dualsense4unix.daemon.passos_do_laco import (
    PassosDoLaco,
    passos_do_daemon,
    registrar_o_store_do_processo,
)
from hefesto_dualsense4unix.daemon.protocols import GravaOModo, PortaQueGrava
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems.big_picture import (
    BigPicture,
    levar_o_big_picture,
)
from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
    EMU_BLOQUEADO_POR_JOGO,
    LAUNCH_RECONCILE_INTERVAL_SEC,
    OrigemEmulacao,
    a_entrega_pode_descansar,
    ancorar_o_p1_no_aparelho,
    andar_os_acionadores,
    botoes_do_edge_no_estado,
    com_as_pecas_do_edge_de_agora,
    depois_do_p1,
    esquecer_as_pecas_do_edge_do_primario,
    fechar_o_p1_que_nasceu,
    primary_identity,
    reconciliar_as_mascaras,
    seguir_o_p1_uma_vez,
    sem_o_eixo_do_gesto,
    soltar_o_que_o_controle_segurava,
    trava_da_entrada,
)
from hefesto_dualsense4unix.daemon.subsystems.navegacao_interna import uso_geral_vale
from hefesto_dualsense4unix.daemon.subsystems.poll import (
    BATTERY_DEBOUNCE_SEC,
    BATTERY_DELTA_THRESHOLD_PCT,
    BATTERY_MIN_INTERVAL_SEC,
    BatteryDebouncer,
    abrir_a_volta_dos_gestos,
)
from hefesto_dualsense4unix.daemon.subsystems.rumble import (
    AUTO_DEBOUNCE_SEC,
    RUMBLE_POLICY_MULT,
    escrever_rumble_no_dono,
    soltar_os_que_vibram,
)
from hefesto_dualsense4unix.daemon.subsystems.vigia_do_laco import (
    POOL_DE_FUNDO,
    PoolQueDizQuem,
    nome_do_chamavel,
    rodar_no_fundo,
    vigia_ativo,
)
from hefesto_dualsense4unix.integrations.uinput_mouse import (
    DEFAULT_MOUSE_SPEED,
    DEFAULT_SCROLL_SPEED,
)
from hefesto_dualsense4unix.utils import sd_notify
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.maquina import MaquinaConfig
from hefesto_dualsense4unix.utils.prazo import no_prazo
from hefesto_dualsense4unix.utils.xdg_paths import fake_mode_enabled

if TYPE_CHECKING:
    from hefesto_dualsense4unix.daemon.launch_env import MarcaDoEscritor
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import VoltaDoModo

logger = get_logger(__name__)

INPUT_GRACE_SEC: float = 0.3

EVDEV_WATCHDOG_SEC: float = 2.0

GRAB_RECONCILE_SEC: float = 2.0

EXTERNAL_TICK_TIMEOUT_SEC: float = 10.0

EXTERNAL_TICK_MAX_TIMEOUTS: int = 2


RumblePolicy = Literal["economia", "balanceado", "max", "auto", "custom"]
RUMBLE_POLICIES: tuple[str, ...] = get_args(RumblePolicy)


def _o_par_do_pad(mode: Any | None) -> tuple[str | None, str]:
    from hefesto_dualsense4unix.integrations import virtual_pad as vp

    if mode is None:
        return None, _mascara_da_maquina()
    caminho = vp.normalizar_caminho(getattr(mode, "caminho", None))
    pedida = vp.normalizar_modo(getattr(mode, "gamepad_flavor", None))
    return caminho, pedida or vp.par_da_secao_do_gamepad(caminho, None)[1]


def _ha_pad_ou_vem_um(daemon: Any) -> bool:
    no_ar = daemon.config.gamepad_emulation_enabled and daemon._gamepad_device is not None
    return no_ar or depois_do_p1(daemon) is not None


def _caminho_vivo(daemon: Any) -> str | None:
    from hefesto_dualsense4unix.integrations.virtual_pad import caminho_resolvido

    device = getattr(daemon, "_gamepad_device", None)
    if device is None:
        return None
    return caminho_resolvido(
        getattr(getattr(daemon, "config", None), "gamepad_caminho", None),
        getattr(device, "flavor", None),
    )


def _caminho_do_dono(daemon: Any, motivo: str) -> str | None:
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import nomear_o_restart

    return nomear_o_restart(daemon, motivo)


def _velocidades_ou_as_da_sessao(
    speed: int | None, scroll: int | None
) -> tuple[int | None, int | None]:
    from hefesto_dualsense4unix.utils.session import load_mouse_preference

    if speed is None or scroll is None:
        from hefesto_dualsense4unix.profiles.o_padrao_do_computador import (
            velocidades_do_computador,
        )

        speed_pc, scroll_pc = velocidades_do_computador()
        speed = speed if speed is not None else speed_pc
        scroll = scroll if scroll is not None else scroll_pc
    if speed is None or scroll is None:
        _pref, speed_flag, scroll_flag = load_mouse_preference()
        speed = speed if speed is not None else speed_flag
        scroll = scroll if scroll is not None else scroll_flag
    return speed, scroll


def _o_modo_do_jogo_sem_arme(profile: Any, mode: Any | None) -> Any | None:
    from hefesto_dualsense4unix.profiles.manager import o_modo_do_jogo_sem_mode

    return o_modo_do_jogo_sem_mode(profile, mode, _mascara_da_maquina)


def _o_jogo_sem_mode_ganha_o_estilo(daemon: Any, mode: Any | None) -> bool:
    return mode is None and not (
        daemon._native_mode
        and getattr(daemon.store, "native_mode_origin", None) != "profile"
    )


def _o_modo_do_perfil_do_boot(
    store: Any = None, *, appid_em_cena: int | None = None,
) -> tuple[str | None, str | None, str | None]:
    from hefesto_dualsense4unix.daemon.connection import perfil_que_o_boot_restaura

    try:
        perfil = perfil_que_o_boot_restaura(store, appid_em_cena=appid_em_cena)
    except Exception:
        return None, None, None
    if perfil is None:
        return None, None, None
    nome = getattr(perfil, "name", None)
    mode = _o_modo_do_jogo_sem_arme(perfil, getattr(perfil, "mode", None))
    if getattr(mode, "kind", None) != "gamepad":
        return None, None, nome
    return (*_o_par_do_pad(mode), nome)


def _o_appid_da_evidencia(inputs: dict[str, Any]) -> int | None:
    from hefesto_dualsense4unix.daemon.launch_env import wrapper_game_running

    try:
        marker = inputs.get("marker")
        if marker is not None and wrapper_game_running(
            marker=marker,
            exit_marker=inputs.get("exit_marker"),
            pid_alive=bool(inputs.get("marker_pid_alive")),
            marker_pid=inputs.get("marker_pid"),
            exit_pid=inputs.get("exit_pid"),
            now=float(inputs.get("now") or time.time()),
        ):
            return int(marker[0])
        vivo = inputs.get("appid_de_jogo_vivo")
        if isinstance(vivo, int) and vivo > 0:
            return vivo
    except Exception:
        return None
    return None


MOTIVO_DA_AUTORIDADE = "o_jogo_devolveu_a_autoridade"
MOTIVO_DO_LANCAMENTO_QUE_CAIU = "o_lancamento_acabou_sem_o_jogo"


def _soltar_o_pad_do_lancamento(daemon: Daemon, motivo: str) -> None:
    travado = getattr(daemon, "_pad_travado_pelo_lancamento", None)
    if travado is None:
        return
    with contextlib.suppress(Exception):
        daemon._pad_travado_pelo_lancamento = None
    logger.info("pad_do_lancamento_destravado", motivo=motivo,
                appid=travado[0] if isinstance(travado, tuple) and travado else None)


def _o_lancamento_da_trava_acabou(daemon: Any, inputs: dict[str, Any]) -> bool:
    travado = getattr(daemon, "_pad_travado_pelo_lancamento", None)
    if not (isinstance(travado, tuple) and len(travado) == 2):
        return False
    try:
        marker = inputs.get("marker")
        if marker is None or int(marker[0]) != int(travado[0]) or int(marker[1]) != int(travado[1]):
            return False
        marker_pid = inputs.get("marker_pid")
        if not isinstance(marker_pid, int) or marker_pid <= 0:
            return False
        saida = inputs.get("exit_marker")
        saiu_este = (
            saida is not None
            and int(saida) >= int(travado[1])
            and inputs.get("exit_pid") == marker_pid
        )
        if bool(inputs.get("marker_pid_alive")) and not saiu_este:
            return False
        vivo = inputs.get("appid_de_jogo_vivo")
        return not (isinstance(vivo, int) and vivo == int(travado[0]))
    except Exception:
        return False


def _mascara_da_maquina() -> str:
    from hefesto_dualsense4unix.integrations.uinput_gamepad import resolver_flavor
    from hefesto_dualsense4unix.utils.session import load_gamepad_emulation

    try:
        _ligado, do_disco = load_gamepad_emulation()
    except Exception:
        do_disco = None
    escolhida = resolver_flavor(do_disco) if do_disco else None
    return escolhida or DaemonConfig.gamepad_flavor


def _a_maquina_deixa_o_pad_ligado() -> bool:
    from hefesto_dualsense4unix.utils.session import load_gamepad_preference

    try:
        ligado, _flavor = load_gamepad_preference()
    except Exception:
        return False
    return ligado is True


def _o_ramo_do_pad(
    daemon: Any, mode: Any | None, *, profile: Any | None, origin: str
) -> str:
    if daemon._native_mode:
        daemon.set_native_mode(False, reapply=False, origin="profile")
    gamepad_on = (
        daemon.config.gamepad_emulation_enabled
        and daemon._gamepad_device is not None
    )
    caminho, flavor_do_jogo = _o_par_do_pad(mode)
    flavor_atual = getattr(daemon._gamepad_device, "flavor", None)
    adiada_por_jogo = False
    if (
        not gamepad_on
        or flavor_do_jogo != _mascara_da_sessao(daemon)
        or _o_p1_vestiria(daemon, flavor_do_jogo) != flavor_atual
        or (caminho is not None and caminho != _caminho_vivo(daemon))
        or (caminho is None and _o_p1_fora_do_par_sem_caminho(daemon, flavor_do_jogo))
    ):
        adiada_por_jogo = daemon._pedir_mascara_do_perfil(
            flavor_do_jogo,
            profile=profile,
            origin=origin,
            **({"caminho": caminho} if caminho is not None else {}),
        )
    else:
        daemon._reavaliar_mascara_adiada(flavor_atual)
    return ADIADO_JOGO_ABERTO if adiada_por_jogo else APLICADO


def _mascara_da_sessao(daemon: Any) -> str:
    from hefesto_dualsense4unix.integrations.uinput_gamepad import resolver_flavor

    vale = getattr(getattr(daemon, "config", None), "gamepad_flavor", None)
    return (resolver_flavor(vale) if vale else None) or DaemonConfig.gamepad_flavor


def _o_p1_vestiria(daemon: Any, flavor_do_jogo: str) -> str:
    from hefesto_dualsense4unix.daemon.subsystems.external_mask import mascara_efetiva
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import primary_identity

    return mascara_efetiva(primary_identity(daemon), flavor_do_jogo)


def _canal_mudaria(daemon: Any, caminho: str | None) -> bool:
    from hefesto_dualsense4unix.integrations.virtual_pad import (
        caminho_do_vpad,
        quer_uhid,
    )

    device = getattr(daemon, "_gamepad_device", None)
    if device is None or caminho is None:
        return False
    mascara = getattr(device, "flavor", None)
    return quer_uhid(caminho_do_vpad(device), mascara) != quer_uhid(caminho, mascara)


class IpcIndisponivel(RuntimeError):  # noqa: N818

    def __init__(self, caminho: Path, erro: BaseException) -> None:
        self.caminho = caminho
        self.erro = erro
        super().__init__(f"o socket {caminho} não abriu: {erro}")

    def recado(self) -> str:
        if isinstance(self.erro, PermissionError):
            conserto = f"Confira o dono e a permissão da pasta:  ls -ld {self.caminho.parent}"
        else:
            conserto = f"Confira quem está com o socket:  ls -l {self.caminho}"
        return (
            "O daemon NÃO ficou no ar: o Hefesto não conseguiu abrir o socket "
            f"de conversa em {self.caminho}.\n"
            f"  {self.erro}\n"
            "Sem ele a janela, a bandeja e a CLI não falam com o daemon.\n"
            f"{conserto}"
        )


PERIODO_DA_PREFERENCIA_DO_PAD_S = 2.0


def _o_arquivo_de_mascaras_no_perfil_que_grava(store: Any) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.external_mask import (
        o_arquivo_de_mascaras_vira_o_modo,
    )
    from hefesto_dualsense4unix.profiles.manager import nome_do_perfil_que_grava

    o_arquivo_de_mascaras_vira_o_modo(
        nome_do_perfil_que_grava(getattr(store, "active_profile", None))
    )


def _o_caminho_global_do_usuario() -> str | None:
    from hefesto_dualsense4unix.utils.session import load_gamepad_caminho_com_origem

    return _a_escolha_do_usuario_sem_o_vazamento(*load_gamepad_caminho_com_origem())


def _a_preferencia_do_pad(daemon: Any, *, vazio: Any = None) -> Any:
    from hefesto_dualsense4unix.daemon.caderno_do_tique import no_caderno
    from hefesto_dualsense4unix.utils.session import load_gamepad_preference
    from hefesto_dualsense4unix.utils.xdg_paths import config_dir

    return no_caderno(daemon, "preferência do pad", None, load_gamepad_preference, vazio=vazio,
                      periodo_s=PERIODO_DA_PREFERENCIA_DO_PAD_S, muda_com=(str(config_dir()),))


@dataclass
class DaemonConfig:
    poll_hz: int = DEFAULT_POLL_HZ
    ipc_enabled: bool = True
    udp_enabled: bool = True
    udp_host: str = "127.0.0.1"
    udp_port: int = 6969
    dsu_enabled: bool = False
    dsu_port: int = 26760
    autoswitch_enabled: bool = True
    mouse_emulation_enabled: bool = False
    mouse_speed: int = DEFAULT_MOUSE_SPEED
    mouse_scroll_speed: int = DEFAULT_SCROLL_SPEED
    gamepad_emulation_enabled: bool = False
    gamepad_flavor: str = "dualsense"
    gamepad_caminho: str | None = None
    gamepad_caminho_global: str | None = None
    coop_enabled: bool = True
    keyboard_emulation_enabled: bool = True
    ps_button_action: Literal["fabrica", "steam", "none", "custom"] = "fabrica"
    ps_button_command: list[str] = field(default_factory=list)
    rumble_active: tuple[int, int] | None = None
    rumble_active_uniq: str | None = None
    rumble_active_em: float | None = None
    rumble_fixados: dict[str | None, tuple[int, int, float | None]] = field(
        default_factory=dict
    )
    rumble_dono_vibrando: str | None = None
    rumble_policy: RumblePolicy = "balanceado"
    rumble_policy_custom_mult: float = 0.7
    orcamento_da_mesa: Callable[[], str | None] | None = None
    mic_button_toggles_system: bool = True
    bt_mic_uniqs: Callable[[], frozenset[str]] | None = None
    bt_mic_recusados: Callable[[], frozenset[str]] | None = None
    metrics_enabled: bool = False
    metrics_port: int = 9090


APLICADO = "aplicado"
ADIADO_LOCK_MANUAL = "adiado_lock_manual"
IGNORADO_CATCH_ALL = "ignorado_catch_all"
IGNORADO_JANELA_DE_JOGO = "ignorado_janela_de_jogo"

LEITURA_DO_FOCO_DA_SUPRESSAO_SEC: Final = 0.25
FOLGA_FORA_DO_JOGO_SEC: Final = 0.8
SEGUIU_SEM_OPINIAO = "sem_opiniao"
SEGUIU_ESPERA = "espera"
SEGUIU_IGUAL = "igual"
SEGUIU_CALOU = "calou"
SEGUIU_SOLTOU = "soltou"
SEGUIU_SEM_LEITURA = "sem_leitura"


def _a_mascara_do_usuario_sem_o_vazamento(do_disco: object) -> str | None:
    from hefesto_dualsense4unix.integrations.uinput_gamepad import resolver_flavor
    from hefesto_dualsense4unix.utils.session import (
        MARCA_DA_MASCARA_DEVOLVIDA,
        migracao_ainda_nao_feita,
    )

    lido = resolver_flavor(do_disco) if do_disco else None
    if not migracao_ainda_nao_feita(MARCA_DA_MASCARA_DEVOLVIDA) or lido != "xbox":
        return lido
    with contextlib.suppress(Exception):
        from hefesto_dualsense4unix.utils.session import save_gamepad_emulation

        save_gamepad_emulation(True, "dualsense")
    logger.info(
        "mascara_global_devolvida_ao_default",
        era=lido,
        agora="dualsense",
        origem="desconhecida",
        migracao="única",
    )
    return "dualsense"


def _a_escolha_do_usuario_sem_o_vazamento(
    do_disco: object, origem: str | None = None
) -> str | None:
    from hefesto_dualsense4unix.integrations.virtual_pad import (
        CAMINHO_DUALSENSE,
        CAMINHO_XBOX,
        normalizar_caminho,
    )
    from hefesto_dualsense4unix.utils.session import (
        MARCA_DO_CAMINHO_DEVOLVIDO,
        ORIGEM_DA_MIGRACAO_UNICA,
        migracao_ainda_nao_feita,
    )

    lido = normalizar_caminho(do_disco)
    if origem is not None:
        return lido
    if not migracao_ainda_nao_feita(MARCA_DO_CAMINHO_DEVOLVIDO) or lido != CAMINHO_XBOX:
        return lido
    with contextlib.suppress(Exception):
        from hefesto_dualsense4unix.utils.session import save_gamepad_caminho

        save_gamepad_caminho(CAMINHO_DUALSENSE, origem=ORIGEM_DA_MIGRACAO_UNICA)
    logger.info(
        "caminho_global_devolvido_ao_default",
        era=lido,
        agora=CAMINHO_DUALSENSE,
        origem="desconhecida",
        migracao="única",
    )
    return CAMINHO_DUALSENSE
FALHOU = "falhou"

IGNORADO_SEM_CONTROLE = "ignorado_sem_controle"

ADIADO_JOGO_ABERTO = "adiado_jogo_aberto"


@dataclass
class ModoAdiado:
    mode: Any
    profile: Any
    profile_name: str | None
    origin: str
    carimbo_manual: float
    nao_antes_de: float
    esperando_jogo: bool = False


ORIGEM_GAME_SIGNAL = "game_signal"

IGNORADO_SEM_JOGO = "ignorado_sem_jogo"
IGNORADO_GESTO_DO_USUARIO = "ignorado_gesto_do_usuario"

ORIGEM_EXCLUSAO: Final = "exclusão"

STASH_DA_EXCLUSAO = "exclusão"

IGNORADO_UM_CONTROLE_SO = "ignorado_um_controle_so"



@dataclass
class ModoJogoPadrao:
    ligou_gamepad: bool
    dono_anterior: str | None
    wm_class: str


MODO_NATIVO: Final = "nativo"
MODO_DUALSENSE: Final = "dualsense"
MODO_XBOX: Final = "xbox"
MODO_NAVEGACAO: Final = "navegacao"
MODO_STEAM_INPUT: Final = "steam_input"


def modo_do_pad(vpad: Any) -> str:
    if vpad is None:
        return MODO_NATIVO
    backend = getattr(vpad, "backend", None)
    if backend == "uhid":
        return MODO_DUALSENSE
    if backend == "uinput":
        return MODO_XBOX
    return MODO_NATIVO


def modo_do_controle(
    daemon: Any, vpad: Any, *, steam_input: frozenset[int] = frozenset(),
) -> str:
    nativo = getattr(daemon, "is_native_mode", None)
    if not callable(nativo):
        return modo_do_pad(vpad)
    if nativo():
        em_cena = getattr(daemon, "appid_em_cena", None)
        return MODO_STEAM_INPUT if em_cena in steam_input else MODO_NATIVO
    modo = modo_do_pad(vpad)
    return MODO_NAVEGACAO if modo == MODO_NATIVO else modo


def o_hefesto_fala_no_modo(modo: str) -> bool:
    return modo not in (MODO_NATIVO, MODO_STEAM_INPUT)


@dataclass
class ExclusaoViva:
    chave: str
    ligou_nativo: bool
    dono_anterior: str | None


def exclusao_do_stash(stash: object) -> ExclusaoViva | None:
    anotada = stash.get(STASH_DA_EXCLUSAO) if isinstance(stash, dict) else None
    if not isinstance(anotada, dict) or not str(anotada.get("chave") or ""):
        return None
    dono = anotada.get("dono_anterior")
    return ExclusaoViva(
        chave=str(anotada["chave"]),
        ligou_nativo=True,
        dono_anterior=dono if isinstance(dono, str) else None,
    )


@dataclass
class MascaraAdiada:
    flavor: str | None
    profile_name: str | None
    anunciada: bool = False


@dataclass
class Daemon:
    controller: IController
    bus: EventBus = field(default_factory=EventBus)
    store: StateStore = field(default_factory=StateStore)
    config: DaemonConfig = field(default_factory=DaemonConfig)

    _stop_event: asyncio.Event | None = field(default_factory=asyncio.Event)
    _executor: ThreadPoolExecutor | None = None
    _executor_de_fundo: ThreadPoolExecutor | None = None
    _external_executor: ThreadPoolExecutor | None = None
    _tick_executor: ThreadPoolExecutor | None = None
    _tasks: list[asyncio.Task[Any]] = field(default_factory=list)
    _ipc_server: Any = None
    _udp_server: Any = None
    _servidor_dsu: Any = None
    _tarefa_dsu: Any = None
    _autoswitch: Any = None
    _mouse_device: Any = None
    _keyboard_device: Any = None
    _gamepad_device: Any = None
    _motion_reader: Any = None
    _hidraw_broker_client: Any = None
    _hidraw_broker_executor: Any = None
    _coop_manager: Any = None
    _fio_de_nascimento: Any = None
    _hotkey_manager: Any = None
    _emulation_suppressed: bool = False
    _tabela_no_jogo: Any = None
    _motor_acessivel: Any = None
    _acessivel_suspenso: bool = False
    _arranjo_do_perfil: str | None = None
    _arranjo_lido_no_arme: tuple[Any, tuple[Any, ...]] | None = None
    _teclado_so_no_jogo: bool = False
    _teclado_sempre: bool = False
    _teclado_global: bool | None = None
    _teclado_forcado_pelo_perfil: bool = False
    _estava_no_jogo: bool = False
    _suppress_manual_ts: float = field(default=float("-inf"))
    _suppress_from_profile: bool = False
    _supressao_do_perfil_pede: bool = False
    _supressao_de_jogo_a_soltar: bool = False
    _foco_fora_desde: float | None = None
    _foco_da_supressao_lido_em: float = field(default=float("-inf"))
    _toque_do_computador: bool = False
    _cursor_do_desktop: Any = None
    _cursor_do_toque: Any = None
    _cursores_esperam_o_login: set[str] = field(default_factory=set)
    _maos_do_tique: Any = None
    _retrato_da_navegacao: Any = None
    _navegacao_parada: bool = False
    _toque_fora_desde: float | None = None
    _foco_do_toque_lido_em: float = field(default=float("-inf"))
    _emu_manual_ts: float = field(default=float("-inf"))
    _mode_pendente: ModoAdiado | None = None
    _volta_do_modo: VoltaDoModo | None = None
    _mascara_adiada_por_jogo: MascaraAdiada | None = None
    _modo_jogo_padrao: ModoJogoPadrao | None = None
    _exclusao_viva: ExclusaoViva | None = None
    _modo_jogo_padrao_log: str = ""
    _gamepad_multi_log: str = ""
    _profile_selector: Any = None
    _native_mode: bool = False
    _native_emu_stash: dict[str, Any] = field(default_factory=dict)
    _nos_do_modo_nativo: set[str] = field(default_factory=set)
    _mode_from_profile: str | None = None
    _rumble_policy_from_profile: bool = False
    _rumble_policy_before_profile: tuple[RumblePolicy, float] | None = None
    _emu_lock: Any = field(default_factory=threading.RLock)
    _trava_da_soltura_do_nativo: Any = field(default_factory=threading.RLock)
    _p1_que_nasceu: list[Any] = field(default_factory=list)
    _metrics_subsystem: Any = None
    _mods_supervisor: Any = None
    _bt_mic_subsystem: Any = None
    _alto_falante_subsystem: Any = None
    _conexoes_subsystem: Any = None
    _reconnect_task: asyncio.Task[Any] | None = None
    _codigo_de_saida: int | None = None
    _last_auto_mult: float = field(default=0.7)
    _last_auto_change_at: float = field(default=0.0)
    _last_rebackend_ts: float = field(default=float("-inf"))
    _input_ready_at: float = field(default=0.0)
    _coop_adiantado: bool = field(default=False)
    _last_state: ControllerState | None = None
    _osk_controller: Any = None
    _touchpad_reader: Any = None
    _paused: bool = field(default=False)
    _maquina: MaquinaConfig = field(default_factory=MaquinaConfig)
    _failed_subsystems: dict[str, str] = field(default_factory=dict)
    identity_registry: Any = None
    external_registry: Any = None
    _external_led_sync: Any = None
    _external_tick_task: asyncio.Task[Any] | None = None
    _external_tick_timeouts: int = 0
    _external_tick_degraded: bool = False
    _external_tick_skipped: int = 0
    _diario_bateria: Any = None
    _external_tick_watch: Any = None
    _game_signal: Any = None
    _appid_da_evidencia: int | None = None
    _registro_de_gatilhos: Any = None
    _sentinela_de_escritor_cru: Any = None
    _cartorio_do_nascimento: Any = None
    _navegacao_interna: Any = None
    _big_picture: Any = None
    _vigia_do_sequestro: Any = None
    _launch_armed_for: tuple[int, int] | None = None
    _pad_travado_pelo_lancamento: tuple[int, float] | None = None

    async def run(self) -> None:
        sd_notify.abrir_a_fase("imports_da_subida")
        from hefesto_dualsense4unix.daemon.connection import (
            reconnect_loop,
            shutdown,
        )
        from hefesto_dualsense4unix.daemon.subsystems import subir

        loop = asyncio.get_running_loop()
        executor = ExecutorDoLaco(), getattr(loop, "_default_executor", None)
        loop.set_default_executor(executor[0])
        self.bus.bind_loop(loop)
        registrar_o_store_do_processo(self.store)
        self._install_signal_handlers(loop)
        try:
            await asyncio.to_thread(_importar_o_que_a_subida_usa)
            await asyncio.to_thread(executor[0].nascer)
        finally:
            sd_notify.fechar_a_fase("imports_da_subida")
        if self._is_stopping():
            _devolver_o_executor(loop, *executor)
            return
        sd_notify.abrir_a_fase("perfis_e_estado")
        self._executor = PoolQueDizQuem(max_workers=2, thread_name_prefix="hefesto-hid")
        self._executor_de_fundo = _pool_de_fundo()
        self._external_executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="hefesto-ext"
        )
        from hefesto_dualsense4unix.utils.session import load_paused_state
        self._paused = load_paused_state()
        from hefesto_dualsense4unix.profiles.loader import o_perfil_de_fora_do_jogo
        from hefesto_dualsense4unix.utils.session import load_freestyle_ligado
        with contextlib.suppress(Exception):
            await asyncio.to_thread(o_perfil_de_fora_do_jogo)
        self.store.set_freestyle_ligado(load_freestyle_ligado())
        self._carregar_o_modo_nativo()
        from hefesto_dualsense4unix.daemon.subsystems.bt_mic import (
            uniqs_declarados,
            uniqs_recusados,
        )
        from hefesto_dualsense4unix.profiles.o_padrao_do_computador import (
            a_tecla_do_ps_sobe_ao_computador,
            migrar_uma_vez,
        )
        from hefesto_dualsense4unix.utils.maquina import carregar_maquina
        with contextlib.suppress(Exception):
            await asyncio.to_thread(migrar_uma_vez)
        with contextlib.suppress(Exception):
            await asyncio.to_thread(a_tecla_do_ps_sobe_ao_computador)
        self._maquina = carregar_maquina()
        self.config.orcamento_da_mesa = lambda: self._maquina.orcamento.teto
        from hefesto_dualsense4unix.profiles.schema import (
            registrar_declaracao_da_mesa,
        )

        registrar_declaracao_da_mesa(lambda: self._maquina)
        if self.config.bt_mic_uniqs is None:
            self.config.bt_mic_uniqs = lambda: uniqs_declarados(self._maquina)
        if self.config.bt_mic_recusados is None:
            self.config.bt_mic_recusados = lambda: uniqs_recusados(self._maquina)
        if self._native_mode:
            self.store.set_native_mode_active(True)
        from hefesto_dualsense4unix.utils.session import load_mouse_emulation
        mouse_on, mouse_speed, mouse_scroll = load_mouse_emulation()
        if mouse_on and not self._native_mode:
            self.config.mouse_emulation_enabled = True
            from hefesto_dualsense4unix.core import limites_do_mouse as _um

            if mouse_speed is not None:
                self.config.mouse_speed = max(
                    _um.MOUSE_SPEED_MIN, min(_um.MOUSE_SPEED_MAX, int(mouse_speed)))
            if mouse_scroll is not None:
                self.config.mouse_scroll_speed = max(
                    _um.SCROLL_SPEED_MIN, min(_um.SCROLL_SPEED_MAX, int(mouse_scroll)))
        with contextlib.suppress(Exception):
            await asyncio.to_thread(_o_arquivo_de_mascaras_no_perfil_que_grava, self.store)
        from hefesto_dualsense4unix.utils.session import (
            load_gamepad_emulation,
            load_gamepad_preference,
        )
        _a_preferencia_do_pad(self, vazio=load_gamepad_preference())
        gp_enabled, gp_flavor = load_gamepad_emulation()
        if gp_enabled and not self._native_mode:
            self.config.gamepad_emulation_enabled = True
            gp_flavor = _a_mascara_do_usuario_sem_o_vazamento(gp_flavor)
            if gp_flavor:
                self.config.gamepad_flavor = gp_flavor
            self.config.mouse_emulation_enabled = False
        escolha = await asyncio.to_thread(_o_caminho_global_do_usuario)
        self.config.gamepad_caminho_global = escolha
        self._caminho_do_boot: str | None = None
        self._wire_game_signal()
        with contextlib.suppress(Exception):
            await self._sync_game_signal()
        if not self._native_mode:
            caminho_do_boot, mascara_do_boot, perfil_do_boot = await asyncio.to_thread(
                _o_modo_do_perfil_do_boot, self.store, appid_em_cena=self.appid_em_cena
            )
            self._caminho_do_boot = caminho_do_boot
            if not self.config.gamepad_emulation_enabled and await asyncio.to_thread(
                _o_pad_do_jogo_volta_no_boot, self, perfil_do_boot
            ):
                self._mode_from_profile = "gamepad"
            if mascara_do_boot is not None and self.config.gamepad_emulation_enabled:
                self.config.gamepad_flavor = mascara_do_boot
            if perfil_do_boot is not None:
                logger.info("modo_do_boot_pelo_perfil", perfil=perfil_do_boot,
                            caminho=caminho_do_boot, mascara=mascara_do_boot)
        self.config.gamepad_caminho = self._caminho_do_boot
        from hefesto_dualsense4unix.utils.session import load_keyboard_preference
        kbd_pref = load_keyboard_preference()
        if kbd_pref is not None:
            self.config.keyboard_emulation_enabled = kbd_pref
        from hefesto_dualsense4unix.daemon.subsystems.navegacao_interna import (
            NavegacaoInterna,
        )

        if self._navegacao_interna is None:
            self._navegacao_interna = NavegacaoInterna.da_sessao()
        if self._big_picture is None:
            self._big_picture = BigPicture.da_sessao()
        from hefesto_dualsense4unix.core import roteador_de_movimento as _roteador
        from hefesto_dualsense4unix.utils.session import ler_os_zeros

        _roteador.carregar_os_zeros(self.store, ler_os_zeros())
        from hefesto_dualsense4unix.utils.session import migrate_coop_optout

        migrate_coop_optout()
        logger.info("daemon_starting", poll_hz=self.config.poll_hz, paused=self._paused)
        from hefesto_dualsense4unix.utils.pedido_ao_servico import dizer_de_quem_foi_a_subida

        dizer_de_quem_foi_a_subida(logger)
        with sd_notify.fase("acl"):
            await _a_acl_do_login_antes_do_primeiro_no(self)
        try:
            if self._is_stopping():
                return
            from hefesto_dualsense4unix.integrations.virtual_pad import FioDeNascimento

            self._fio_de_nascimento = FioDeNascimento()
            tarefas = _TarefasVigiadas(self)
            self._tasks = tarefas
            tarefas.nascer("poll_loop", self._poll_loop, "laco_morreu")
            with sd_notify.fase("ipc"):
                await subir(self)
            if self._is_stopping():
                return
            if not self.config.ipc_enabled:
                _dizer_pronto()
            tarefas.append(
                loop.create_task(
                    asyncio.to_thread(self._audit_config_on_boot), name="auditoria_dos_perfis"
                )
            )
            self._check_system_on_boot()
            self._wire_identity_registry()
            self._wire_external_registry()
            self._wire_feature_opener()
            self._wire_abridor_do_handle()
            try:
                await self._run_blocking(self.controller.connect)
                if self._is_stopping():
                    return
                if _o_laco_ve_a_conexao(self):
                    from hefesto_dualsense4unix.daemon import connection as _conexao

                    _conexao.publicar_a_borda_do_primario(self, {}, None)
                    with contextlib.suppress(Exception):
                        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                            upgrade_primary_vpad_to_uhid,
                        )

                        upgrade_primary_vpad_to_uhid(self)
                    from hefesto_dualsense4unix.daemon.connection import (
                        reaplicar_som_em_todos_os_alvos,
                        restore_last_profile,
                    )

                    with contextlib.suppress(Exception):
                        await restore_last_profile(self)
                    if self._is_stopping():
                        return
                    with contextlib.suppress(Exception):
                        await reaplicar_som_em_todos_os_alvos(self)
            except Exception as exc:
                logger.warning(
                    "controller_initial_connect_failed",
                    err=str(exc),
                    exc_info=True,
                )
            with contextlib.suppress(Exception):
                from hefesto_dualsense4unix.daemon.launch_env import (
                    materialize_launch_env,
                )

                materialize_launch_env(self)
            if self._is_stopping():
                return
            await subir(self, depois_do_controle=True)
            if self._is_stopping():
                return
            tarefas.nascer(
                "reconnect_loop", functools.partial(reconnect_loop, self), "reconexao_morreu",
                guardar=functools.partial(setattr, self, "_reconnect_task"),
            )
            parada = self._stop_event
            assert parada is not None
            await parada.wait()
        finally:
            tabela_no_jogo = self._tabela_no_jogo
            if tabela_no_jogo is not None:
                with contextlib.suppress(Exception):
                    tabela_no_jogo.fechar()
                self._tabela_no_jogo = None
            from hefesto_dualsense4unix.core import acessivel

            acessivel.ACESSIVEL.soltar(motivo=acessivel.SOLTOU_PELO_LACO)
            motor_acessivel, self._motor_acessivel = self._motor_acessivel, None
            if motor_acessivel is not None:
                motor_acessivel.fechar()
            big_picture = self._big_picture
            if big_picture is not None:
                with contextlib.suppress(Exception):
                    big_picture.parar()
            try:
                await shutdown(self)
            finally:
                fio, self._fio_de_nascimento = self._fio_de_nascimento, None
                if fio is not None:
                    fio.parar()
                from hefesto_dualsense4unix.profiles.schema import (
                    registrar_declaracao_da_mesa as _soltar_a_mesa,
                )

                _soltar_a_mesa(None)
                _devolver_o_executor(loop, *executor)
                _soltar_a_memoria()
                _sair_se_o_laco_nao_volta(self)

    def stop(self) -> None:
        if self._stop_event is not None and not self._stop_event.is_set():
            from hefesto_dualsense4unix.utils.pedido_ao_servico import dizer_quem_pediu_a_parada

            dizer_quem_pediu_a_parada(logger)
            _dizer_parando_e_soltar(self._stop_event)

    def pause(self) -> None:
        if not self._paused:
            self._paused = True
            from hefesto_dualsense4unix.utils.session import save_paused_state
            save_paused_state(True)
            logger.info("daemon_paused")

    def resume(self) -> None:
        if self._paused:
            self._paused = False
            from hefesto_dualsense4unix.utils.session import save_paused_state
            save_paused_state(False)
            logger.info("daemon_resumed")

    def is_paused(self) -> bool:
        return self._paused

    def is_native_mode(self) -> bool:
        return self._native_mode

    def set_native_mode(
        self,
        enabled: bool,
        *,
        reapply: bool = True,
        restore_stash: bool = False,
        devolve_a_emulacao: bool = True,
        pela_pessoa: bool | None = None,
        origin: Literal["manual", "profile", "exclusão"],
        grava_o_modo: GravaOModo = False,
    ) -> bool:
        from hefesto_dualsense4unix.utils.session import (
            load_gamepad_emulation,
            load_mouse_emulation,
            save_native_mode,
        )

        marca = _acender_o_escritor(self, grava_o_modo if enabled else False)
        try:
            if origin == "manual":
                self._emu_manual_ts = time.monotonic()
                self._mode_from_profile = self._par_do_computador = None
            if enabled == self._native_mode:
                if enabled and grava_o_modo:
                    self.gravar_o_modo_escolhido("native", porta=grava_o_modo, marca=marca)
                return self._native_mode
            if enabled:
                m_on, m_speed, m_scroll = load_mouse_emulation()
                g_on, g_flavor = load_gamepad_emulation()
                self._native_emu_stash = {
                    "mouse": [bool(m_on), m_speed, m_scroll],
                    "gamepad": [bool(g_on), self._mascara_viva() or g_flavor],
                }
                self._native_mode = True
                self.store.set_native_mode_active(True, origin=origin)
                save_native_mode(True, emu_stash=self._native_emu_stash)
                self._exposicao_do_modo_nativo(True)
                self._release_controller_to_game(
                    origin="gesto_de_perfil"
                    if (origin == "manual" if pela_pessoa is None else pela_pessoa)
                    else "profile"
                )
            else:
                self._native_mode = False
                self._esperar_a_soltura_do_nativo()
                self.store.set_native_mode_active(False)
                save_native_mode(False)
                unmute = getattr(self.controller, "set_output_mute", None)
                if callable(unmute):
                    with contextlib.suppress(Exception):
                        unmute(False)
                self._zero_rumble_motors()
                if reapply:
                    self._reapply_last_profile()
                if devolve_a_emulacao and (reapply or restore_stash):
                    self._restore_emulation_from_stash()
                self._native_emu_stash = {}
                self._exposicao_do_modo_nativo(False)
            if origin == "manual":
                self._mode_from_profile = None
            with contextlib.suppress(Exception):
                from hefesto_dualsense4unix.daemon.launch_env import (
                    materialize_launch_env,
                )

                materialize_launch_env(self)
            logger.info("native_mode_changed", native=enabled, origin=origin)
            if enabled and grava_o_modo:
                self.gravar_o_modo_escolhido("native", porta=grava_o_modo, marca=marca)
            return self._native_mode
        finally:
            if marca is not None:
                marca.soltar_se_nao_entregue()

    def _sair_do_nativo_para_outro_modo(
        self, origin: Literal["manual", "profile"] = "manual"
    ) -> None:
        self.set_native_mode(False, origin=origin, devolve_a_emulacao=False)
        self._mode_pendente = None

    def _release_controller_to_game(self, *, origin: OrigemEmulacao = "profile") -> None:
        self.config.rumble_active = None
        self.config.rumble_active_uniq = None
        with contextlib.suppress(Exception):
            self.set_mouse_emulation(False, origin="profile")
        with contextlib.suppress(Exception):
            self.set_gamepad_emulation(False, origin=origin)
        from hefesto_dualsense4unix.utils.escrita_inteira import correr_fora_do_laco

        if _no_fio_de_um_laco() and correr_fora_do_laco(self._calar_o_controle_no_nativo):
            return
        self._calar_o_controle_no_nativo()

    def _calar_o_controle_no_nativo(self) -> None:
        with self._trava_da_soltura_do_nativo:
            soltar = getattr(self.controller, "soltar_os_gatilhos", None)
            if callable(soltar) and self._native_mode:
                try:
                    soltar(continuar=lambda: self._native_mode)
                except Exception as exc:
                    logger.warning("gatilhos_nao_soltos_no_nativo", err=str(exc))
            mute = getattr(self.controller, "set_output_mute", None)
            if callable(mute) and self._native_mode:
                with contextlib.suppress(Exception):
                    mute(True)

    def _esperar_a_soltura_do_nativo(self) -> None:
        trava = self._trava_da_soltura_do_nativo
        if trava.acquire(timeout=ESPERA_DA_SOLTURA_DO_NATIVO_S):
            trava.release()
            return
        logger.warning("soltura_do_nativo_ainda_escreve", espera_s=ESPERA_DA_SOLTURA_DO_NATIVO_S)

    def reaplicar_se_a_economia_mudou(self, antes: Any) -> bool:
        from hefesto_dualsense4unix.profiles.schema import economia_da_declaracao
        if economia_da_declaracao(antes) == economia_da_declaracao(self._maquina):
            return False
        _soltar_o_teto_de_quem_entra(self, antes)
        if self._native_mode:
            return False
        self._reapply_last_profile()
        return True

    def _reapply_last_profile(self) -> None:
        from hefesto_dualsense4unix.profiles.loader import NOME_DO_PADRAO
        from hefesto_dualsense4unix.profiles.manager import (
            gerente_do_daemon,
            o_freestyle_manda,
        )
        from hefesto_dualsense4unix.utils.session import a_escolha_do_usuario

        manda = o_freestyle_manda(self.store)
        name = (NOME_DO_PADRAO if manda else None) or self.store.active_profile or (
            a_escolha_do_usuario(freestyle_ligado=manda))
        if not name:
            return
        manager = gerente_do_daemon(
            self,
            store=self.store,
            mode_applier=getattr(self, "_mode_applier_ao_sair_do_nativo", None),
        )
        with contextlib.suppress(Exception):
            manager.activate(name, origin="system")

    def _mode_applier_ao_sair_do_nativo(
        self,
        mode: Any | None,
        *,
        profile: Any | None = None,
        origin: str = "system",
    ) -> str:
        if getattr(mode, "kind", None) == "native":
            logger.info(
                "profile_mode_skipped_saida_do_nativo",
                profile=getattr(profile, "name", None),
            )
            return IGNORADO_GESTO_DO_USUARIO
        return self.apply_profile_mode(mode, profile=profile, origin=origin)

    def _zero_rumble_motors(self) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.rumble import (
            zero_motors_on_mode_exit,
        )

        zero_motors_on_mode_exit(self)

    def _restore_emulation_from_stash(self) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import DESFECHOS_EMULACAO_ATIVA

        stash = getattr(self, "_native_emu_stash", None) or {}
        g = stash.get("gamepad") or [False, None]
        m = stash.get("mouse") or [False, None, None]
        passos = passos_do_daemon(self, "nativo")
        if g[0]:
            o_que = "pad"
            desfecho = passos.passo("volta_do_pad", lambda: self.set_gamepad_emulation_desfecho(
                True, g[1], origin="profile",
                caminho=_caminho_do_dono(self, "saida_do_modo_nativo"),
            ))
            voltou = desfecho in DESFECHOS_EMULACAO_ATIVA
        elif m[0]:
            o_que = "mouse"
            desfecho = passos.passo("volta_do_mouse", lambda: self.set_mouse_emulation(
                True, m[1], m[2], origin="profile"))
            voltou = desfecho is True
            desfecho = "falhou" if desfecho is False else desfecho
        else:
            return
        if voltou:
            return
        if desfecho is _FALHOU:
            self.store.bump("nativo.volta_falhou.excecao")
            return
        self.store.bump(f"nativo.volta_falhou.{desfecho}")
        logger.warning("modo_nativo_a_emulacao_nao_voltou", o_que=o_que, desfecho=desfecho)

    def reload_config(self, new_config: DaemonConfig) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.hotkey import (
            start_hotkey_manager,
            stop_hotkey_manager,
        )

        old = self.config
        self.config = new_config
        stop_hotkey_manager(self)
        start_hotkey_manager(self)
        if old.mouse_emulation_enabled != new_config.mouse_emulation_enabled:
            self.set_mouse_emulation(
                new_config.mouse_emulation_enabled,
                speed=new_config.mouse_speed,
                scroll_speed=new_config.mouse_scroll_speed,
                origin="profile",
            )
        if old.keyboard_emulation_enabled != new_config.keyboard_emulation_enabled:
            if new_config.keyboard_emulation_enabled:
                antes = self._keyboard_device
                self._start_keyboard_emulation()
                if antes is None and self._keyboard_device is not None:
                    self._levar_a_tabela_ao_teclado_novo()
            else:
                self._stop_keyboard_emulation()
        keys_changed = [
            k for k in new_config.__dataclass_fields__
            if getattr(old, k, None) != getattr(new_config, k)
        ]
        logger.info("daemon_config_reloaded", keys_changed=keys_changed)

    def set_mouse_emulation(
        self,
        enabled: bool,
        speed: int | None = None,
        scroll_speed: int | None = None,
        *,
        origin: Literal["manual", "profile"],
    ) -> bool:
        from hefesto_dualsense4unix.daemon.subsystems.mouse import (
            start_mouse_emulation,
            stop_mouse_emulation,
        )

        if origin == "manual":
            self._emu_manual_ts = time.monotonic()
        from hefesto_dualsense4unix.core import limites_do_mouse as _um

        if speed is not None:
            self.config.mouse_speed = max(
                _um.MOUSE_SPEED_MIN, min(_um.MOUSE_SPEED_MAX, int(speed)))
        if scroll_speed is not None:
            self.config.mouse_scroll_speed = max(
                _um.SCROLL_SPEED_MIN, min(_um.SCROLL_SPEED_MAX, int(scroll_speed)))
        with self._emu_lock:
            if enabled:
                if self._gamepad_device is not None or _ha_pad_ou_vem_um(self):
                    self._stop_gamepad_emulation(origin=origin)
                ok = start_mouse_emulation(self)
                if ok and self._mouse_device is not None:
                    self._mouse_device.set_speed(
                        mouse_speed=self.config.mouse_speed,
                        scroll_speed=self.config.mouse_scroll_speed,
                    )
                    with contextlib.suppress(Exception):
                        from hefesto_dualsense4unix.utils.session import (
                            save_mouse_emulation,
                        )

                        save_mouse_emulation(
                            True,
                            speed=self.config.mouse_speed,
                            scroll_speed=self.config.mouse_scroll_speed,
                        )
                return ok
            stop_mouse_emulation(self)
            return True

    def restore_mouse_preference(self) -> bool:
        from hefesto_dualsense4unix.utils.session import load_mouse_preference

        pref, speed, scroll_speed = load_mouse_preference()
        if pref is None:
            pref = True
        ok = self.set_mouse_emulation(pref, speed, scroll_speed, origin="profile")
        logger.info("mouse_preference_restored", enabled=pref, ok=ok)
        return bool(pref and ok)

    def _perfil_do_arranjo(self) -> Any | None:
        lido = getattr(self, "_arranjo_lido_no_arme", None)
        if lido is not None:
            return lido[0]
        try:
            from hefesto_dualsense4unix.profiles.loader import load_profile
            from hefesto_dualsense4unix.profiles.manager import (
                nome_do_perfil_que_grava,
            )

            nome = nome_do_perfil_que_grava(
                getattr(getattr(self, "store", None), "active_profile", None)
            )
            if not nome:
                return None
            from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_que_vale

            return o_que_vale(load_profile(nome))
        except Exception as exc:
            logger.warning("arranjo_do_desktop_sem_perfil", err=str(exc))
            return None

    def aplicar_o_arranjo_do_desktop(
        self,
        *,
        origin: str = "manual",
        grava_o_modo: GravaOModo = False,
        arranjo: str | None = None,
    ) -> dict[str, str]:
        marca = _acender_o_escritor(self, grava_o_modo)
        try:
            relatorio: dict[str, str] = {}
            if origin == "manual" and self._native_mode:
                self._sair_do_nativo_para_outro_modo()
            profile = self._perfil_do_arranjo()
            arranjo = self._guardar_o_arranjo(arranjo)
            tabelas = self._tabelas_do_arranjo(arranjo, profile)
            secao_mouse = getattr(profile, "mouse", None) if profile is not None else None

            speed, scroll = _velocidades_ou_as_da_sessao(
                getattr(secao_mouse, "speed", None),
                getattr(secao_mouse, "scroll_speed", None),
            )
            try:
                ok = self.set_mouse_emulation(
                    True,
                    speed,
                    scroll,
                    origin="manual" if origin == "manual" else "profile",
                )
                relatorio["mouse"] = APLICADO if ok else "falhou"
            except Exception as exc:
                relatorio["mouse"] = "falhou"
                logger.warning("arranjo_do_desktop_mouse_falhou", err=str(exc))
            mouse_vivo = bool(
                getattr(self.config, "mouse_emulation_enabled", False)
                and getattr(self, "_mouse_device", None) is not None
            )

            try:
                self._ligar_o_teclado_do_perfil(profile, sempre=True)
                relatorio["teclado_emulado"] = APLICADO
            except Exception as exc:
                relatorio["teclado_emulado"] = "falhou"
                logger.warning("arranjo_do_desktop_teclado_falhou", err=str(exc))

            if tabelas is not None:
                self._aplicar_as_tabelas(tabelas, relatorio)
            else:
                relatorio["keyboard"] = "ignorado_sem_perfil"

            try:
                self.set_emulation_suppressed(False)
                relatorio["supressao"] = APLICADO
            except Exception as exc:
                relatorio["supressao"] = "falhou"
                logger.warning("arranjo_do_desktop_supressao_falhou", err=str(exc))

            logger.info(
                "arranjo_do_desktop_aplicado",
                profile=getattr(profile, "name", None),
                arranjo=arranjo,
                origin=origin,
                mouse_vivo="ligado" if mouse_vivo else "desligado",
                **relatorio,
            )
            if grava_o_modo:
                self.gravar_o_modo_escolhido(
                    "desktop",
                    porta=grava_o_modo,
                    mouse_ligado=True if mouse_vivo else None,
                    arranjo=arranjo,
                    marca=marca,
                )
            return relatorio
        finally:
            if marca is not None:
                marca.soltar_se_nao_entregue()

    def _flag_global_do_teclado(self) -> bool:
        if self._teclado_global is None:
            self._teclado_global = bool(self.config.keyboard_emulation_enabled)
        return self._teclado_global

    def _ligar_o_teclado_do_perfil(
        self, profile: Any | None, *, sempre: bool = False
    ) -> bool | None:
        from hefesto_dualsense4unix.profiles.schema import resolver_teclado_emulado

        opina = getattr(profile, "teclado_emulado", None) is not None
        if not (sempre or opina or self._teclado_forcado_pelo_perfil):
            return None
        desejado = resolver_teclado_emulado(profile, self._flag_global_do_teclado())
        self._teclado_forcado_pelo_perfil = opina
        antes = self._keyboard_device
        if not sempre and desejado == (antes is not None):
            return desejado
        self._tabela_vem_do_chamador = True
        try:
            self.set_keyboard_emulation(desejado, persist=False)
        finally:
            self._tabela_vem_do_chamador = False
        if not sempre and desejado and antes is None and self._keyboard_device is not None:
            self._aplicar_as_tabelas(profile, None)
        return desejado

    def _devolver_as_tabelas_do_perfil(self) -> None:
        from hefesto_dualsense4unix.utils.session import ARRANJO_POINT_AND_CLICK

        profile = self._perfil_do_arranjo()
        if profile is not None and self.arranjo_do_desktop == ARRANJO_POINT_AND_CLICK:
            self._aplicar_as_tabelas(profile, None)

    def definir_o_status_da_navegacao(
        self,
        ligado: bool,
        *,
        origin: Literal["manual", "profile"],
        grava: GravaOModo = False,
    ) -> dict[str, Any]:
        ligar = bool(ligado)
        desfecho: dict[str, Any] = {
            "mouse": False, "teclado": None, "perfil": None, "gravado": False,
        }
        desfecho["mouse"] = bool(self.set_mouse_emulation(ligar, origin=origin))
        if desfecho["mouse"]:
            desfecho["teclado"] = bool(self.set_keyboard_emulation(ligar))
        if grava and desfecho["mouse"] and desfecho["teclado"]:
            from hefesto_dualsense4unix.profiles.manager import (
                gravar_a_navegacao_no_perfil_ativo,
                nome_do_perfil_que_grava,
            )

            try:
                nome = nome_do_perfil_que_grava(
                    getattr(getattr(self, "store", None), "active_profile", None)
                )
                desfecho["perfil"] = nome
                salvo = gravar_a_navegacao_no_perfil_ativo(
                    nome,
                    ligado=ligar,
                    porta=grava,
                    velocidades=(self.config.mouse_speed, self.config.mouse_scroll_speed),
                )
                desfecho["gravado"] = salvo is not None
            except Exception as exc:
                logger.warning(
                    "status_da_navegacao_nao_gravou", porta=grava, err=str(exc)
                )
        logger.info(
            "status_da_navegacao_definido",
            ligado=ligar,
            origin=origin,
            porta=grava or None,
            **desfecho,
        )
        return desfecho

    def definir_a_navegacao_interna(
        self,
        *,
        ligada: bool | None = None,
        tipo: str | None = None,
        interna: bool | None = None,
        uso_geral: bool | None = None,
        origin: Literal["manual", "profile"] = "manual",
    ) -> dict[str, Any]:
        from hefesto_dualsense4unix.daemon.subsystems.navegacao_interna import (
            NavegacaoInterna,
        )

        if self._navegacao_interna is None:
            self._navegacao_interna = NavegacaoInterna.da_sessao()
        nav = self._navegacao_interna
        nav.definir(ligada=ligada, tipo=tipo, interna=interna, uso_geral=uso_geral)
        logger.info(
            "navegacao_interna_pedida", ligada=ligada, tipo=tipo, interna=interna,
            uso_geral=uso_geral, origin=origin,
        )
        return dict(nav.bloco())

    def definir_o_big_picture(
        self,
        ligado: bool,
        *,
        na_steam: str | None = None,
        origin: Literal["manual", "profile"] = "manual",
    ) -> dict[str, Any]:
        if self._big_picture is None:
            self._big_picture = BigPicture.da_sessao()
        bp = self._big_picture
        bp.definir(ligado, na_steam)
        logger.info("big_picture_pedido", ligado=bool(ligado), na_steam=na_steam, origin=origin)
        return dict(bp.bloco(self))

    def set_mouse_speed(
        self,
        speed: int | None = None,
        scroll_speed: int | None = None,
    ) -> bool:
        from hefesto_dualsense4unix.core import limites_do_mouse as _um

        if speed is not None:
            self.config.mouse_speed = max(
                _um.MOUSE_SPEED_MIN, min(_um.MOUSE_SPEED_MAX, int(speed)))
        if scroll_speed is not None:
            self.config.mouse_scroll_speed = max(
                _um.SCROLL_SPEED_MIN, min(_um.SCROLL_SPEED_MAX, int(scroll_speed)))
        if self._mouse_device is not None:
            self._mouse_device.set_speed(
                mouse_speed=self.config.mouse_speed,
                scroll_speed=self.config.mouse_scroll_speed,
            )
        if self.config.mouse_emulation_enabled:
            with contextlib.suppress(Exception):
                from hefesto_dualsense4unix.utils.session import save_mouse_emulation

                save_mouse_emulation(
                    True,
                    speed=self.config.mouse_speed,
                    scroll_speed=self.config.mouse_scroll_speed,
                )
        return True

    def set_keyboard_emulation(self, enabled: bool, *, persist: bool = True) -> bool:
        with self._emu_lock:
            antes = self._keyboard_device
            self.config.keyboard_emulation_enabled = bool(enabled)
            if enabled:
                self._start_keyboard_emulation()
            else:
                self._stop_keyboard_emulation()
            nasceu = (
                enabled and antes is None and self._keyboard_device is not None
                and not getattr(self, "_tabela_vem_do_chamador", False))
            if persist:
                self._teclado_global = bool(enabled)
                with contextlib.suppress(Exception):
                    from hefesto_dualsense4unix.utils.session import (
                        save_keyboard_emulation,
                    )

                    save_keyboard_emulation(bool(enabled))
            ativo = self._keyboard_device is not None
            logger.info(
                "keyboard_emulation_set",
                enabled=bool(enabled),
                device_ativo=ativo,
                persistido=bool(persist),
            )
            resultado = ativo if enabled else True
        if nasceu:
            self._levar_a_tabela_ao_teclado_novo()
        return resultado

    def _levar_a_tabela_ao_teclado_novo(self) -> None:
        try:
            profile = self._perfil_do_arranjo()
            if profile is None:
                return
            self._aplicar_as_tabelas(profile, None)
            self._repor_o_point_and_click()
        except Exception as exc:
            logger.warning("teclado_novo_sem_a_tabela_do_perfil", err=str(exc))

    def set_gamepad_emulation(
        self,
        enabled: bool,
        flavor: str | None = None,
        *,
        origin: OrigemEmulacao,
        caminho: str | None = None,
        caminho_e_escolha: bool = True,
        grava_o_modo: GravaOModo = False,
    ) -> bool:
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
            DESFECHOS_EMULACAO_ATIVA,
            EMU_DESLIGADO,
            EMU_JA_ESTAVA,
        )

        desfecho = self.set_gamepad_emulation_desfecho(
            enabled, flavor, origin=origin, caminho=caminho,
            caminho_e_escolha=caminho_e_escolha, grava_o_modo=grava_o_modo,
        )
        if enabled:
            return desfecho in DESFECHOS_EMULACAO_ATIVA
        return desfecho in (EMU_DESLIGADO, EMU_JA_ESTAVA)

    def set_gamepad_emulation_desfecho(
        self,
        enabled: bool,
        flavor: str | None = None,
        *,
        origin: OrigemEmulacao,
        caminho: str | None = None,
        caminho_e_escolha: bool = True,
        grava_o_modo: GravaOModo = False,
        volta_se_falhar: bool = True,
    ) -> str:
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
            EMU_APLICADO,
            EMU_DESLIGADO,
            EMU_FALHOU,
            EMU_JA_ESTAVA,
            ORIGENS_GESTO_DO_USUARIO,
            largar_os_pads,
            start_gamepad_emulation_desfecho,
        )

        marca = _acender_o_escritor(self, grava_o_modo if enabled else False)
        try:
            volta: VoltaDoModo | None = None

            def depois_de_ligar(feito: str, *, recriou: bool) -> str:
                ok = feito in (EMU_APLICADO, EMU_JA_ESTAVA)
                if ok and recriou:
                    from hefesto_dualsense4unix.daemon.subsystems.coop import get_coop_manager

                    with self._emu_lock, contextlib.suppress(Exception):
                        get_coop_manager(self).sync(force=True, origem=origin)
                    if volta is not None and self._volta_do_modo is not volta:
                        if marca is not None:
                            marca.soltar()
                        return EMU_FALHOU
                elif ok:
                    logger.debug("gamepad_apply_identico_sem_recriacao")
                if ok:
                    self._devolver_as_tabelas_do_perfil()
                if grava_o_modo and ok:
                    self.gravar_o_modo_escolhido(
                        "gamepad",
                        caminho=caminho if caminho_e_escolha else None,
                        mascara=flavor,
                        porta=grava_o_modo,
                        marca=marca,
                    )
                elif marca is not None:
                    marca.soltar()
                return feito

            if origin == "manual":
                self._emu_manual_ts = time.monotonic()
                self._mode_from_profile = self._par_do_computador = None
                self._esquecer_mascara_adiada("gesto_manual")
            with self._emu_lock:
                if enabled:
                    if origin in ORIGENS_GESTO_DO_USUARIO:
                        self._volta_do_modo = volta = (
                            self._o_modo_de_antes(grava_o_modo) if volta_se_falhar else None
                        )
                    if self._native_mode:
                        self._sair_do_nativo_para_outro_modo(
                            "manual" if origin == "manual" else "profile"
                        )
                    device_antes = self._gamepad_device
                    desfecho = start_gamepad_emulation_desfecho(
                        self,
                        flavor=flavor,
                        origin=origin,
                        caminho=caminho,
                        caminho_e_escolha=caminho_e_escolha,
                    )
                    nascendo = depois_do_p1(self)
                    if nascendo is not None:
                        if marca is not None:
                            marca.entregar()
                        seguir_o_p1_uma_vez(nascendo, ("ligar", grava_o_modo),
                                            lambda feito: depois_de_ligar(feito, recriou=True))
                        return desfecho
                    recriou = self._gamepad_device is not device_antes
                    if desfecho == EMU_JA_ESTAVA:
                        self._volta_do_modo = None
                else:
                    tinha_device = self._gamepad_device is not None
                    largar_os_pads(self, origin=origin, persist=origin == "manual")
                    return EMU_DESLIGADO if tinha_device else EMU_JA_ESTAVA
            return depois_de_ligar(desfecho, recriou=recriou)
        finally:
            if marca is not None:
                marca.soltar_se_nao_entregue()

    def _o_modo_de_antes(self, grava: GravaOModo) -> VoltaDoModo | None:
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
            VOLTA_DO_MODO_VALE_S,
            VoltaDoModo,
            caminho_da_sessao,
        )
        from hefesto_dualsense4unix.utils.session import save_native_mode

        def ao_nativo(gravou: bool) -> None:
            self.set_native_mode(True, origin="manual", grava_o_modo=grava if gravou else False)
            self.config.gamepad_flavor, self.config.gamepad_caminho = par
            self._native_emu_stash = guardado
            save_native_mode(True, emu_stash=guardado)

        def ao_pad(gravou: bool) -> None:
            self.set_gamepad_emulation_desfecho(
                True, flavor, origin="manual", caminho=caminho,
                grava_o_modo=grava if gravou else False, volta_se_falhar=False,
            )

        def a_navegacao(gravou: bool) -> None:
            self.set_gamepad_emulation_desfecho(False, origin="manual")
            self.config.gamepad_flavor, self.config.gamepad_caminho = par
            self.aplicar_o_arranjo_do_desktop(grava_o_modo=grava if gravou else False)

        flavor, caminho = self.config.gamepad_flavor, caminho_da_sessao(self)
        par, guardado = (flavor, self.config.gamepad_caminho), self._native_emu_stash
        if self._native_mode:
            modo, voltar = "native", ao_nativo
        elif self.config.gamepad_emulation_enabled and self._gamepad_device is not None:
            modo, voltar = "gamepad", ao_pad
        elif self._mouse_device is not None:
            modo, voltar = "desktop", a_navegacao
        else:
            return self._volta_do_modo
        return VoltaDoModo(modo, voltar, time.monotonic() + VOLTA_DO_MODO_VALE_S)

    def gravar_o_modo_escolhido(
        self,
        kind: str,
        *,
        caminho: str | None = None,
        mascara: str | None = None,
        porta: PortaQueGrava,
        mouse_ligado: bool | None = None,
        arranjo: str | None = None,
        marca: MarcaDoEscritor | None = None,
    ) -> str | None:
        from hefesto_dualsense4unix.profiles import manager

        if marca is not None:
            marca.entregar()
        velocidades = (
            (self.config.mouse_speed, self.config.mouse_scroll_speed)
            if mouse_ligado is not None
            else None
        )
        try:
            feito = manager.no_fio_do_perfil(
                contextvars.copy_context().run,
                _gravar_o_modo_no_fio,
                getattr(getattr(self, "store", None), "active_profile", None),
                kind=kind,
                caminho=caminho,
                mascara=mascara,
                porta=porta,
                mouse_ligado=mouse_ligado,
                velocidades=velocidades,
                arranjo=arranjo,
                marca=marca,
            )
        except BaseException:
            if marca is not None:
                marca.soltar()
            raise
        return None if _no_fio_de_um_laco() else feito.result()

    def escolher_o_modo_unico(self, modo: object, *, porta: PortaQueGrava) -> str:
        from hefesto_dualsense4unix.integrations.virtual_pad import (
            MODOS,
            normalizar_modo,
            par_do_modo,
        )

        alvo = normalizar_modo(modo)
        if alvo is None:
            raise ValueError(
                f"modo desconhecido {modo!r} — aceito: {', '.join(MODOS)}"
            )
        caminho, mascara = par_do_modo(alvo)
        logger.info("modo_unico_pedido", modo=alvo, porta=porta)
        return self.set_gamepad_emulation_desfecho(
            True, mascara, origin="manual", caminho=caminho, grava_o_modo=porta
        )

    def set_coop_enabled(
        self,
        enabled: bool,
        *,
        origin: Literal["manual", "profile"],
    ) -> bool:
        self.config.coop_enabled = bool(enabled)
        if origin == "manual":
            self._emu_manual_ts = time.monotonic()
            self._mode_from_profile = None
            with contextlib.suppress(Exception):
                from hefesto_dualsense4unix.utils.session import save_coop_enabled

                save_coop_enabled(self.config.coop_enabled)
        from hefesto_dualsense4unix.daemon.subsystems.coop import get_coop_manager

        coop = get_coop_manager(self)
        if self.config.coop_enabled:
            coop.sync(force=True)
        else:
            coop.disable()
        logger.info(
            "coop_enabled_set",
            enabled=self.config.coop_enabled,
            players=coop.player_count(),
        )
        return self.config.coop_enabled

    def contar_controles_fisicos(self) -> int:
        describe = getattr(self.controller, "describe_controllers", None)
        if not callable(describe):
            return 0
        try:
            infos = describe()
        except Exception as exc:
            logger.debug("contagem_de_controles_falhou", err=str(exc))
            return 0
        if not isinstance(infos, list):
            return 0
        return sum(
            1
            for info in infos
            if isinstance(info, dict) and bool(info.get("connected"))
        )

    def aplicar_gamepad_para_multiplos_controles(self) -> str:
        from hefesto_dualsense4unix.daemon.state_store import (
            MANUAL_PROFILE_LOCK_SEC,
        )

        if _ha_pad_ou_vem_um(self):
            return APLICADO
        lida = _a_preferencia_do_pad(self)
        if lida is None:
            return self._log_gamepad_multi(ADIADO_LOCK_MANUAL, "preferencia_por_ler", 0)
        preferencia, _flavor = lida
        if preferencia is not None:
            return self._log_gamepad_multi(
                IGNORADO_GESTO_DO_USUARIO,
                "ligada" if preferencia else "desligada_de_proposito",
                0,
            )
        if time.monotonic() - self._emu_manual_ts < MANUAL_PROFILE_LOCK_SEC:
            return self._log_gamepad_multi(
                ADIADO_LOCK_MANUAL, "gesto_manual_recente", 0
            )
        if self._native_mode or self.store.native_mode_active:
            return self._log_gamepad_multi(IGNORADO_GESTO_DO_USUARIO, "modo_nativo", 0)
        if self._mouse_device is not None:
            return self._log_gamepad_multi(IGNORADO_GESTO_DO_USUARIO, "mouse_em_uso", 0)
        controles = self.contar_controles_fisicos()
        if controles < 2:
            return self._log_gamepad_multi(
                IGNORADO_UM_CONTROLE_SO, "menos_de_dois_controles", controles
            )
        ok = self.set_gamepad_emulation(
            True,
            origin="profile",
            caminho=_caminho_do_dono(self, "dois_controles_na_mesa"),
        )
        if not ok:
            return self._log_gamepad_multi(FALHOU, "start_recusou", controles)
        self._gamepad_multi_log = APLICADO
        logger.info(
            "gamepad_ligado_por_multiplos_controles",
            controles=controles,
            flavor=self.config.gamepad_flavor,
            coop=self.config.coop_enabled,
        )
        return APLICADO

    def _log_gamepad_multi(self, estado: str, motivo: str, controles: int) -> str:
        if self._gamepad_multi_log != estado:
            self._gamepad_multi_log = estado
            logger.info(
                "gamepad_multiplos_controles_adiado",
                estado=estado,
                motivo=motivo,
                controles=controles,
            )
        return estado

    def set_emulation_suppressed(
        self,
        value: bool | None = None,
        *,
        origin: Literal["manual", "profile"] = "manual",
        motor: bool = False,
    ) -> bool:
        from hefesto_dualsense4unix.core.acessivel import ACESSIVEL
        from hefesto_dualsense4unix.integrations.desktop_notifications import (
            notify_emulation_suppressed,
        )

        motor = motor and origin == "manual"
        com_o_motor = motor and ACESSIVEL.dono() is not None
        atual = self._acessivel_suspenso if com_o_motor else self._emulation_suppressed
        new_state = (not atual) if value is None else bool(value)
        self._emulation_suppressed = new_state
        if motor:
            self._acessivel_suspenso = new_state
        if origin == "manual":
            self._suppress_manual_ts = time.monotonic()
            self._suppress_from_profile = False
            self._supressao_do_perfil_pede = False
            self._supressao_de_jogo_a_soltar = False
        if new_state:
            self._flush_emulation_devices()
        logger.info("emulation_suppressed_changed", suppressed=new_state)
        notify_emulation_suppressed(new_state)
        return new_state

    def apply_profile_suppression(
        self,
        desired: bool,
        *,
        profile: Any | None = None,
        origin: str = "autoswitch",
    ) -> str:
        from hefesto_dualsense4unix.daemon.state_store import (
            MANUAL_PROFILE_LOCK_SEC,
        )
        from hefesto_dualsense4unix.daemon.subsystems.mouse import trocar_a_tabela_no_jogo
        from hefesto_dualsense4unix.profiles.schema import perfil_e_de_jogo

        with contextlib.suppress(Exception):
            trocar_a_tabela_no_jogo(self, profile)
        if profile is not None:
            try:
                self._ligar_o_teclado_do_perfil(profile)
            except Exception as exc:
                logger.warning("teclado_do_perfil_falhou", err=str(exc))

        now = time.monotonic()
        if origin == "manual":
            if now - self._suppress_manual_ts < MANUAL_PROFILE_LOCK_SEC:
                logger.info(
                    "profile_suppression_lock_furado_por_gesto_manual",
                    desired=desired,
                    profile=getattr(profile, "name", None),
                )
            self._suppress_manual_ts = float("-inf")
        elif now - self._suppress_manual_ts < MANUAL_PROFILE_LOCK_SEC:
            logger.info(
                "profile_suppression_skipped_manual_lock",
                desired=desired,
                remaining_sec=round(
                    MANUAL_PROFILE_LOCK_SEC - (now - self._suppress_manual_ts), 1
                ),
            )
            return ADIADO_LOCK_MANUAL
        if not desired and not self._perfil_e_catch_all(profile):
            self._supressao_de_jogo_a_soltar = (
                self._supressao_do_perfil_pede and self._emulation_suppressed
            )
            self._supressao_do_perfil_pede = False
        if desired:
            if self._perfil_e_catch_all(profile):
                logger.info(
                    "profile_suppression_skipped",
                    motivo="catch_all_sem_opiniao",
                    desired=True,
                    profile=getattr(profile, "name", None),
                )
                return IGNORADO_CATCH_ALL
            if not self._emulation_suppressed:
                self.set_emulation_suppressed(True, origin="profile")
            self._suppress_from_profile = True
            self._supressao_do_perfil_pede = origin == "launch" or perfil_e_de_jogo(profile)
            self._supressao_de_jogo_a_soltar = False
            self._foco_fora_desde = None
        elif self._emulation_suppressed and self._suppress_from_profile:
            if not self._perfil_tem_opiniao(profile):
                logger.info(
                    "profile_suppression_revert_skipped",
                    motivo="catch_all_sem_opiniao",
                    profile=getattr(profile, "name", None),
                )
                return IGNORADO_CATCH_ALL
            if self._janela_de_jogo_em_foco():
                logger.info(
                    "profile_suppression_revert_skipped",
                    motivo="janela_de_jogo_em_foco",
                    profile=getattr(profile, "name", None),
                )
                return IGNORADO_JANELA_DE_JOGO
            self.set_emulation_suppressed(False, origin="profile")
            self._suppress_from_profile = False
        return APLICADO

    def seguir_o_foco_na_supressao(self) -> str:
        pede = self._supressao_do_perfil_pede
        if not (pede or self._supressao_de_jogo_a_soltar):
            self._foco_fora_desde = None
            return SEGUIU_SEM_OPINIAO
        agora = time.monotonic()
        if agora - self._foco_da_supressao_lido_em < LEITURA_DO_FOCO_DA_SUPRESSAO_SEC:
            return SEGUIU_ESPERA
        self._foco_da_supressao_lido_em = agora
        classe = str(getattr(self.store, "window_detect_current_class", None) or "").strip()
        if not classe or classe == "unknown":
            self._foco_fora_desde = None
            return SEGUIU_SEM_LEITURA
        if self._janela_de_jogo_em_foco():
            self._foco_fora_desde = None
            if pede and not self._emulation_suppressed:
                self._a_supressao_segue_o_foco(True)
                return SEGUIU_CALOU
            return SEGUIU_IGUAL
        if not self._emulation_suppressed:
            self._foco_fora_desde = None
            return SEGUIU_IGUAL
        if self._foco_fora_desde is None:
            self._foco_fora_desde = agora
        if agora - self._foco_fora_desde < FOLGA_FORA_DO_JOGO_SEC:
            return SEGUIU_ESPERA
        self._foco_fora_desde = None
        self._a_supressao_segue_o_foco(False)
        return SEGUIU_SOLTOU

    @property
    def toque_do_computador(self) -> bool:
        return self._toque_do_computador

    def seguir_o_foco_no_toque(self) -> bool:
        agora = time.monotonic()
        if agora - self._foco_do_toque_lido_em < LEITURA_DO_FOCO_DA_SUPRESSAO_SEC:
            return self._toque_do_computador
        self._foco_do_toque_lido_em = agora
        classe = str(getattr(self.store, "window_detect_current_class", None) or "").strip()
        if not classe or classe == "unknown":
            self._toque_fora_desde = None
            return self._toque_do_computador
        from hefesto_dualsense4unix.profiles.steam_app import e_janela_do_cliente_steam

        if self._janela_de_jogo_em_foco() and not e_janela_do_cliente_steam(classe):
            self._toque_fora_desde = None
            self._toque_do_computador = False
            return False
        if self._toque_do_computador:
            return True
        if self._toque_fora_desde is None:
            self._toque_fora_desde = agora
        if agora - self._toque_fora_desde >= FOLGA_FORA_DO_JOGO_SEC:
            self._toque_fora_desde = None
            self._toque_do_computador = True
        return self._toque_do_computador

    def _a_supressao_segue_o_foco(self, suprimida: bool) -> None:
        self._emulation_suppressed = suprimida
        if suprimida:
            self._suppress_from_profile = True
            self._flush_emulation_devices()
        elif not self._supressao_do_perfil_pede:
            self._suppress_from_profile = False
            self._supressao_de_jogo_a_soltar = False
        logger.info(
            "supressao_seguiu_o_foco",
            suprimida=suprimida,
            janela=str(getattr(self.store, "window_detect_current_class", None) or ""),
        )

    def _furar_lock_de_emulacao(self, secao: str, *, agora: float) -> None:
        from hefesto_dualsense4unix.daemon.state_store import (
            MANUAL_PROFILE_LOCK_SEC,
        )

        restante = MANUAL_PROFILE_LOCK_SEC - (agora - self._emu_manual_ts)
        if restante > 0:
            logger.info(
                "profile_lock_manual_furado",
                secao=secao,
                restante_sec=round(restante, 1),
            )
        self._emu_manual_ts = float("-inf")

    def apply_profile_mouse(
        self,
        enabled: bool,
        speed: int | None,
        scroll_speed: int | None,
        *,
        origin: str = "autoswitch",
        profile: Any | None = None,
    ) -> str:
        from hefesto_dualsense4unix.daemon.state_store import (
            MANUAL_PROFILE_LOCK_SEC,
        )

        now = time.monotonic()
        if origin == "manual":
            self._furar_lock_de_emulacao("mouse", agora=now)
        elif now - self._emu_manual_ts < MANUAL_PROFILE_LOCK_SEC:
            logger.info(
                "profile_mouse_skipped_manual_lock",
                enabled=enabled,
                remaining_sec=round(
                    MANUAL_PROFILE_LOCK_SEC - (now - self._emu_manual_ts), 1
                ),
            )
            return ADIADO_LOCK_MANUAL
        nome = getattr(profile, "name", None)
        speed, scroll_speed = _velocidades_ou_as_da_sessao(speed, scroll_speed)
        mode = getattr(profile, "mode", None)
        if _o_jogo_sem_mode_ganha_o_estilo(self, mode):
            from hefesto_dualsense4unix.profiles.manager import o_modo_do_jogo_sem_mode

            mode = o_modo_do_jogo_sem_mode(profile, mode)
        if profile is not None and getattr(mode, "kind", None) != "desktop":
            self.set_mouse_speed(speed=speed, scroll_speed=scroll_speed)
            logger.info(
                "profile_mouse_aplicado", liga_desliga="nao_opina", profile=nome
            )
            return APLICADO
        if enabled and self._a_troca_automatica_espera_o_jogo(
            origin, self._gamepad_device is not None, motivo="mouse_do_perfil"
        ):
            logger.info("profile_mouse_adiado_jogo_aberto", profile=nome)
            return ADIADO_JOGO_ABERTO
        actual_on = self.config.mouse_emulation_enabled and self._mouse_device is not None
        if enabled == actual_on:
            if enabled:
                self.set_mouse_speed(speed=speed, scroll_speed=scroll_speed)
            logger.info("profile_mouse_aplicado", liga_desliga="ficou", profile=nome)
            return APLICADO
        self.set_mouse_emulation(
            enabled, speed, scroll_speed, origin="profile"
        )
        logger.info(
            "profile_mouse_aplicado",
            liga_desliga="ligou" if enabled else "desligou",
            profile=nome,
        )
        return APLICADO

    def _perfil_tem_opiniao(self, profile: Any | None) -> bool:
        if profile is None:
            return False
        e_catch_all = getattr(profile, "e_catch_all", None)
        if e_catch_all is None:
            return False
        return not e_catch_all

    @staticmethod
    def _perfil_e_catch_all(profile: Any | None) -> bool:
        return getattr(profile, "e_catch_all", None) is True

    def _janela_de_jogo_em_foco(self) -> bool:
        from hefesto_dualsense4unix.profiles.steam_app import (
            e_janela_do_cliente_steam,
            steam_appid_from_wm_class,
        )

        wm_class = str(getattr(self.store, "window_detect_current_class", None) or "")
        if steam_appid_from_wm_class(wm_class) is not None:
            return True
        if e_janela_do_cliente_steam(wm_class):
            return True
        try:
            from hefesto_dualsense4unix.daemon.subsystems.identidade_do_jogo import (
                e_janela_de_jogo,
            )

            return e_janela_de_jogo(self, wm_class)
        except Exception as exc:  # pragma: no cover
            logger.debug("catalogo_de_janelas_indisponivel", err=str(exc))
            return False

    def _a_troca_automatica_espera_o_jogo(
        self, origin: str, derruba: bool, *, motivo: str
    ) -> bool:
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
            _recriacao_bloqueada_por_jogo,
        )

        return bool(
            derruba and origin != "manual"
            and _recriacao_bloqueada_por_jogo(self, origin="profile", motivo=motivo)
        )

    def _o_modo_espera_o_jogo(self, mode: Any | None, profile: Any | None, origin: str) -> bool:
        kind = getattr(mode, "kind", None)
        if kind not in ("native", "desktop") or not self._a_troca_automatica_espera_o_jogo(
            origin, _ha_pad_ou_vem_um(self), motivo=f"modo_do_perfil:{kind}"
        ):
            return False
        self._agendar_modo_adiado(mode, profile, origin, agora=time.monotonic())
        return True

    def _o_modo_do_perfil(
        self,
        mode: Any | None,
        *,
        profile: Any | None = None,
        origin: str = "autoswitch",
    ) -> str:
        from hefesto_dualsense4unix.daemon.state_store import (
            MANUAL_PROFILE_LOCK_SEC,
        )

        kind = getattr(mode, "kind", None) if mode is not None else None
        now = time.monotonic()
        if origin == "manual":
            self._furar_lock_de_emulacao("mode", agora=now)
        elif now - self._emu_manual_ts < MANUAL_PROFILE_LOCK_SEC:
            if kind is not None:
                logger.info(
                    "profile_mode_skipped_manual_lock",
                    kind=kind,
                    remaining_sec=round(
                        MANUAL_PROFILE_LOCK_SEC - (now - self._emu_manual_ts), 1
                    ),
                )
            self._agendar_modo_adiado(mode, profile, origin, agora=now)
            return ADIADO_LOCK_MANUAL

        self._mode_pendente = None
        if origin != ORIGEM_GAME_SIGNAL:
            self._modo_jogo_padrao = None
            self._modo_jogo_padrao_log = ""

        gamepad_on = _ha_pad_ou_vem_um(self)

        if self._o_modo_espera_o_jogo(mode, profile, origin):
            return ADIADO_JOGO_ABERTO
        origem_da_troca: OrigemEmulacao = "gesto_de_perfil" if origin == "manual" else "profile"

        if kind is None:
            if not self._perfil_tem_opiniao(profile):
                logger.info(
                    "profile_mode_revert_skipped",
                    motivo="catch_all_sem_opiniao",
                    profile=getattr(profile, "name", None),
                    mode_from_profile=self._mode_from_profile,
                )
                return IGNORADO_CATCH_ALL
            par_de_antes = self.config.gamepad_caminho, self.config.gamepad_flavor
            self.config.gamepad_caminho, self.config.gamepad_flavor = _o_par_do_pad(None)
            if self._janela_de_jogo_em_foco():
                logger.info(
                    "profile_mode_revert_skipped",
                    motivo="janela_de_jogo_em_foco",
                    profile=getattr(profile, "name", None),
                    mode_from_profile=self._mode_from_profile,
                )
                return IGNORADO_JANELA_DE_JOGO
            if self._mode_from_profile == "native" and self._native_mode:
                self.set_native_mode(
                    False, reapply=False, restore_stash=True, origin="profile"
                )
            elif self._mode_from_profile == "gamepad" and gamepad_on:
                if _a_maquina_deixa_o_pad_ligado():
                    self._mode_from_profile = None
                    return _o_ramo_do_pad(self, None, profile=profile, origin=origin)
                if self._a_troca_automatica_espera_o_jogo(
                    origin, gamepad_on, motivo="modo_do_perfil:sem_modo"
                ):
                    self.config.gamepad_caminho, self.config.gamepad_flavor = par_de_antes
                    self._agendar_modo_adiado(mode, profile, origin, agora=now)
                    return ADIADO_JOGO_ABERTO
                self.set_gamepad_emulation(False, origin=origem_da_troca)
            self._mode_from_profile = None
            return APLICADO

        if kind == "native":
            if not self._native_mode:
                self.set_native_mode(True, origin="profile", pela_pessoa=origin == "manual")
            self._mode_from_profile = "native"
            return APLICADO

        if kind == "gamepad":
            resultado = _o_ramo_do_pad(self, mode, profile=profile, origin=origin)
            self._mode_from_profile = "gamepad"
            return resultado

        if self._native_mode:
            self.set_native_mode(False, reapply=False, origin="profile")
        if gamepad_on:
            self.set_gamepad_emulation(False, origin=origem_da_troca)
        self._mode_from_profile = None
        return APLICADO

    def _carregar_o_modo_nativo(self) -> None:
        from hefesto_dualsense4unix.utils.session import load_native_mode

        self._native_mode, self._native_emu_stash = load_native_mode()
        self._exclusao_viva = (
            exclusao_do_stash(self._native_emu_stash) if self._native_mode else None
        )

    def aplicar_a_exclusao(self, *, chave: str) -> str:
        if self._exclusao_viva is not None:
            return APLICADO
        from hefesto_dualsense4unix.utils.session import save_native_mode

        ligou = not self._native_mode
        dono = self._mode_from_profile
        if ligou:
            self.set_native_mode(True, origin=ORIGEM_EXCLUSAO)
            self._native_emu_stash = {
                **self._native_emu_stash,
                STASH_DA_EXCLUSAO: {"chave": chave, "dono_anterior": dono},
            }
            save_native_mode(True, emu_stash=self._native_emu_stash)
        self._exclusao_viva = ExclusaoViva(
            chave=chave, ligou_nativo=ligou, dono_anterior=dono
        )
        logger.info("exclusao_aplicada", chave=chave, ligou_nativo=ligou)
        return APLICADO

    def reverter_a_exclusao(self) -> str:
        viva = self._exclusao_viva
        if viva is None:
            return IGNORADO_SEM_JOGO
        self._exclusao_viva = None
        if viva.ligou_nativo and self._native_mode:
            self.set_native_mode(
                False, reapply=True, restore_stash=True, origin=ORIGEM_EXCLUSAO
            )
        self._mode_from_profile = viva.dono_anterior
        logger.info(
            "exclusao_revertida", chave=viva.chave, desligou_nativo=viva.ligou_nativo
        )
        return APLICADO

    def aplicar_modo_jogo_padrao(self, *, wm_class: str = "") -> str:
        from hefesto_dualsense4unix.daemon.state_store import (
            MANUAL_PROFILE_LOCK_SEC,
        )
        from hefesto_dualsense4unix.profiles.schema import (
            ProfileModeConfig,
            normalizar_gamepad_flavor,
        )

        if self.display_authority != "game":
            return self._log_modo_jogo_padrao(
                IGNORADO_SEM_JOGO, "sem_autoridade_de_jogo", wm_class
            )
        if self._modo_jogo_padrao is not None:
            return APLICADO
        if time.monotonic() - self._emu_manual_ts < MANUAL_PROFILE_LOCK_SEC:
            return self._log_modo_jogo_padrao(
                ADIADO_LOCK_MANUAL, "gesto_manual_recente", wm_class
            )
        if (
            self.store.native_mode_active
            and getattr(self.store, "native_mode_origin", None) != "profile"
        ):
            return self._log_modo_jogo_padrao(
                IGNORADO_GESTO_DO_USUARIO, "modo_nativo_manual", wm_class
            )
        gamepad_antes = _ha_pad_ou_vem_um(self)
        dono_anterior = self._mode_from_profile
        estado = self.apply_profile_mode(
            ProfileModeConfig(
                kind="gamepad",
                gamepad_flavor=normalizar_gamepad_flavor(self.config.gamepad_flavor),
            ),
            origin=ORIGEM_GAME_SIGNAL,
        )
        if estado != APLICADO:
            return self._log_modo_jogo_padrao(estado, "applier_recusou", wm_class)
        gamepad_agora = _ha_pad_ou_vem_um(self)
        self._modo_jogo_padrao = ModoJogoPadrao(
            ligou_gamepad=(gamepad_agora and not gamepad_antes),
            dono_anterior=dono_anterior,
            wm_class=wm_class,
        )
        self._modo_jogo_padrao_log = APLICADO
        logger.info(
            "profile_mode_aplicado",
            origin=ORIGEM_GAME_SIGNAL,
            kind="gamepad",
            flavor=self.config.gamepad_flavor,
            wm_class=wm_class,
            ligou_gamepad=self._modo_jogo_padrao.ligou_gamepad,
        )
        return APLICADO

    def reverter_modo_jogo_padrao(self, *, wm_class: str = "") -> str:
        from hefesto_dualsense4unix.daemon.state_store import (
            MANUAL_PROFILE_LOCK_SEC,
        )

        padrao = self._modo_jogo_padrao
        if padrao is None:
            return APLICADO
        if self._a_troca_automatica_espera_o_jogo(
            "profile", padrao.ligou_gamepad and _ha_pad_ou_vem_um(self),
            motivo="modo_do_jogo_padrao",
        ):
            return ADIADO_JOGO_ABERTO
        self._modo_jogo_padrao = None
        self._modo_jogo_padrao_log = ""
        if time.monotonic() - self._emu_manual_ts < MANUAL_PROFILE_LOCK_SEC:
            logger.info(
                "modo_jogo_padrao_solto",
                motivo="gesto_manual_recente",
                wm_class=wm_class,
            )
            return ADIADO_LOCK_MANUAL
        gamepad_on = _ha_pad_ou_vem_um(self)
        desligou = False
        if padrao.ligou_gamepad and gamepad_on:
            self.set_gamepad_emulation(False, origin="profile")
            desligou = True
        if self._mode_from_profile == "gamepad":
            self._mode_from_profile = padrao.dono_anterior
        logger.info(
            "modo_jogo_padrao_solto",
            motivo="janela_fora_do_jogo",
            wm_class=wm_class,
            de=padrao.wm_class,
            desligou_gamepad=desligou,
        )
        return APLICADO

    def _log_modo_jogo_padrao(self, estado: str, motivo: str, wm_class: str) -> str:
        if self._modo_jogo_padrao_log != estado:
            self._modo_jogo_padrao_log = estado
            logger.info(
                "modo_jogo_padrao_adiado",
                estado=estado,
                motivo=motivo,
                wm_class=wm_class,
            )
        return estado

    def _pedir_mascara_do_perfil(
        self,
        flavor: str | None,
        *,
        profile: Any | None,
        origin: str,
        caminho: str | None = None,
    ) -> bool:
        if origin != "manual" and self._mascara_ja_adiada_por_jogo(flavor):
            return True
        origem_emulacao: OrigemEmulacao = (
            "gesto_de_perfil" if origin == "manual" else "profile"
        )
        desfecho = self.set_gamepad_emulation_desfecho(
            True,
            flavor,
            origin=origem_emulacao,
            **cast("dict[str, Any]", {"caminho": caminho} if caminho is not None else {}),
        )
        if desfecho != EMU_BLOQUEADO_POR_JOGO:
            self._esquecer_mascara_adiada(desfecho)
            return False
        self._registrar_mascara_adiada(flavor, profile=profile)
        return True

    def _mascara_viva(self) -> str | None:
        vivo = getattr(self._gamepad_device, "flavor", None)
        if isinstance(vivo, str) and vivo:
            return vivo
        return None

    def _mascara_ja_adiada_por_jogo(self, flavor: str | None) -> bool:
        adiada = self._mascara_adiada_por_jogo
        if adiada is None:
            return False
        if self.display_authority != "game":
            self._esquecer_mascara_adiada("jogo_saiu_da_frente")
            return False
        if adiada.flavor != flavor:
            adiada.flavor = flavor
            logger.debug(
                "profile_mode_mascara_adiada_atualizada",
                pedida=flavor,
                vigente=getattr(self._gamepad_device, "flavor", None),
            )
        return True

    def _reavaliar_mascara_adiada(self, flavor_atual: str | None) -> None:
        adiada = self._mascara_adiada_por_jogo
        if adiada is None:
            return
        if self.display_authority != "game":
            self._esquecer_mascara_adiada("jogo_saiu_da_frente")
        elif adiada.flavor == flavor_atual:
            self._esquecer_mascara_adiada("convergiu")

    def _registrar_mascara_adiada(
        self, flavor: str | None, *, profile: Any | None
    ) -> None:
        anterior = self._mascara_adiada_por_jogo
        if anterior is not None and anterior.anunciada:
            anterior.flavor = flavor
            return
        adiada = MascaraAdiada(
            flavor=flavor,
            profile_name=getattr(profile, "name", None),
            anunciada=True,
        )
        self._mascara_adiada_por_jogo = adiada
        logger.warning(
            "profile_mode_mascara_adiada_jogo_aberto",
            pedida=flavor,
            vigente=getattr(self._gamepad_device, "flavor", None),
            profile=adiada.profile_name,
        )

    def _esquecer_mascara_adiada(self, motivo: str) -> None:
        adiada = self._mascara_adiada_por_jogo
        if adiada is None:
            return
        self._mascara_adiada_por_jogo = None
        logger.info(
            "profile_mode_mascara_adiada_encerrada",
            motivo=motivo,
            pedida=adiada.flavor,
            vigente=getattr(self._gamepad_device, "flavor", None),
        )

    def _agendar_modo_adiado(
        self, mode: Any | None, profile: Any | None, origin: str, *, agora: float
    ) -> None:
        from hefesto_dualsense4unix.daemon.state_store import (
            MANUAL_PROFILE_LOCK_SEC,
        )

        anterior = self._mode_pendente
        pendencia = ModoAdiado(
            mode=mode,
            profile=profile,
            profile_name=getattr(profile, "name", None),
            origin=origin,
            carimbo_manual=self._emu_manual_ts,
            nao_antes_de=self._emu_manual_ts + MANUAL_PROFILE_LOCK_SEC,
        )
        self._mode_pendente = pendencia
        logger.info(
            "profile_mode_deferred",
            kind=getattr(mode, "kind", None),
            profile=pendencia.profile_name,
            origin=origin,
            expira_em_sec=round(max(0.0, pendencia.nao_antes_de - agora), 1),
            substituiu=(anterior.profile_name if anterior is not None else None),
        )

    def _modo_seria_destrutivo(self, mode: Any | None) -> bool:
        kind = getattr(mode, "kind", None) if mode is not None else None
        gamepad_on = (
            self.config.gamepad_emulation_enabled and self._gamepad_device is not None
        )
        if kind == "gamepad":
            caminho, flavor_do_jogo = _o_par_do_pad(mode)
            flavor_atual = getattr(self._gamepad_device, "flavor", None)
            canal_mudaria = _canal_mudaria(self, caminho)
            return bool(
                gamepad_on
                and (
                    _o_p1_vestiria(self, flavor_do_jogo) != flavor_atual
                    or canal_mudaria
                )
            )
        return bool(_ha_pad_ou_vem_um(self) or self._native_mode)

    def _drenar_modo_pendente(self) -> None:
        pendencia = self._mode_pendente
        if pendencia is None:
            return
        agora = time.monotonic()
        if agora < pendencia.nao_antes_de:
            return
        if self._emu_manual_ts != pendencia.carimbo_manual:
            self._mode_pendente = None
            logger.info(
                "profile_mode_pendencia_descartada",
                motivo="gesto_manual_novo",
                profile=pendencia.profile_name,
            )
            return
        ativo = self.store.active_profile
        if pendencia.profile_name is not None and ativo != pendencia.profile_name:
            self._mode_pendente = None
            logger.info(
                "profile_mode_pendencia_descartada",
                motivo="perfil_ativo_mudou",
                profile=pendencia.profile_name,
                ativo=ativo,
            )
            return
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
            _recriacao_bloqueada_por_jogo,
        )

        if self._modo_seria_destrutivo(pendencia.mode) and _recriacao_bloqueada_por_jogo(
            self, origin="pendencia", motivo="modo_pendente"
        ):
            if not pendencia.esperando_jogo:
                pendencia.esperando_jogo = True
                logger.info(
                    "profile_mode_pendencia_aguardando_jogo",
                    profile=pendencia.profile_name,
                    kind=getattr(pendencia.mode, "kind", None),
                )
            return
        self._mode_pendente = None
        self.apply_profile_mode(
            pendencia.mode, profile=pendencia.profile, origin="pendencia"
        )
        if getattr(pendencia.mode, "kind", None) == "desktop" and pendencia.profile is not None:
            mouse = getattr(pendencia.profile, "mouse", None)
            self.apply_profile_mouse(
                getattr(mouse, "enabled", True), getattr(mouse, "speed", None),
                getattr(mouse, "scroll_speed", None),
                origin="pendencia", profile=pendencia.profile,
            )
        logger.info(
            "profile_mode_pendencia_aplicada",
            profile=pendencia.profile_name,
            kind=getattr(pendencia.mode, "kind", None),
            origin=pendencia.origin,
        )

    def apply_profile_rumble_policy(
        self,
        policy: str | None,
        custom_mult: float | None = None,
        *,
        profile: Any | None = None,
        origin: str = "autoswitch",
    ) -> str:
        from hefesto_dualsense4unix.daemon.state_store import (
            MANUAL_PROFILE_LOCK_SEC,
        )

        now = time.monotonic()
        if origin == "manual":
            self._furar_lock_de_emulacao("rumble_policy", agora=now)
        elif now - self._emu_manual_ts < MANUAL_PROFILE_LOCK_SEC:
            if policy is not None:
                logger.info(
                    "profile_rumble_policy_skipped_manual_lock",
                    policy=policy,
                    remaining_sec=round(
                        MANUAL_PROFILE_LOCK_SEC - (now - self._emu_manual_ts), 1
                    ),
                )
            return ADIADO_LOCK_MANUAL

        if policy is None:
            if self._rumble_policy_from_profile:
                if self._perfil_e_catch_all(profile):
                    logger.info(
                        "profile_rumble_policy_revert_skipped",
                        motivo="catch_all_sem_opiniao",
                        profile=getattr(profile, "name", None),
                    )
                    return IGNORADO_CATCH_ALL
                if self._janela_de_jogo_em_foco():
                    logger.info(
                        "profile_rumble_policy_revert_skipped",
                        motivo="janela_de_jogo_em_foco",
                        profile=getattr(profile, "name", None),
                    )
                    return IGNORADO_JANELA_DE_JOGO
                before = self._rumble_policy_before_profile
                if before is not None:
                    self.config.rumble_policy = before[0]
                    self.config.rumble_policy_custom_mult = before[1]
                    logger.info(
                        "profile_rumble_policy_reverted",
                        policy=before[0],
                        mult=before[1],
                    )
                self._rumble_policy_from_profile = False
                self._rumble_policy_before_profile = None
                self._seed_rumble_mult_observability()
                self._reapply_rumble_policy_to_active()
            return APLICADO

        if policy not in RUMBLE_POLICIES:
            logger.warning("profile_rumble_policy_invalida", policy=policy)
            return FALHOU
        policy_lit = cast("RumblePolicy", policy)

        if not self._rumble_policy_from_profile:
            self._rumble_policy_before_profile = (
                self.config.rumble_policy,
                self.config.rumble_policy_custom_mult,
            )
        desired_mult = (
            max(0.0, min(2.0, float(custom_mult)))
            if custom_mult is not None
            else self.config.rumble_policy_custom_mult
        )
        changed = (
            self.config.rumble_policy != policy_lit
            or self.config.rumble_policy_custom_mult != desired_mult
        )
        self.config.rumble_policy = policy_lit
        self.config.rumble_policy_custom_mult = desired_mult
        self._rumble_policy_from_profile = True
        self._seed_rumble_mult_observability()
        if changed:
            logger.info(
                "profile_rumble_policy_applied",
                policy=policy_lit,
                mult=(
                    desired_mult
                    if policy_lit == "custom"
                    else RUMBLE_POLICY_MULT.get(policy_lit)
                ),
                custom_mult=desired_mult,
            )
            self._reapply_rumble_policy_to_active()
        return APLICADO

    def apply_profile_rumble_passthrough(self, passthrough: bool) -> None:
        if not passthrough:
            return
        if self.config.rumble_active is None:
            return
        soltos = soltar_os_que_vibram(self.config)
        if not soltos:
            return
        from hefesto_dualsense4unix.daemon.subsystems.rumble import devolver_os_motores_ao_jogo

        devolver_os_motores_ao_jogo(self, soltos)
        logger.info("profile_rumble_passthrough_released")

    def apply_profile_speaker(
        self,
        volume: int,
        muted: bool = False,
        *,
        uniq: str | None = None,
        origin: str = "autoswitch",
        rota: int | None = None,
    ) -> str:
        if volume is None:
            logger.warning("profile_speaker_sem_volume_recusado", origin=origin)
            return FALHOU
        setter = getattr(self.controller, "set_speaker_volume", None)
        if not callable(setter):
            logger.debug("profile_speaker_backend_sem_suporte", origin=origin)
            return IGNORADO_SEM_CONTROLE
        if rota == SAIDA_SO_NO_ALTO_FALANTE:
            logger.info("profile_speaker_rota_sem_botao", de=rota,
                        para=SAIDA_L_FONE_R_ALTO_FALANTE, uniq=uniq, origin=origin)
            rota = SAIDA_L_FONE_R_ALTO_FALANTE
        alvo = max(0, min(255, int(volume)))
        try:
            ok = bool(setter(alvo, muted=bool(muted), uniq=uniq, rota=rota))
        except Exception as exc:
            logger.warning(
                "profile_speaker_apply_failed",
                volume=alvo,
                muted=bool(muted),
                uniq=uniq,
                rota=rota,
                err=str(exc),
            )
            return FALHOU
        if not ok:
            logger.debug(
                "profile_speaker_sem_controle", uniq=uniq, origin=origin
            )
            return IGNORADO_SEM_CONTROLE
        logger.info(
            "profile_speaker_applied",
            volume=alvo,
            muted=bool(muted),
            uniq=uniq,
            rota=rota,
            origin=origin,
        )
        return APLICADO

    def apply_profile_mic(
        self,
        volume: int | None = None,
        muted: bool | None = None,
        *,
        uniq: str | None = None,
        origin: str = "autoswitch",
    ) -> str:
        if volume is None and muted is None:
            logger.debug("profile_mic_sem_opiniao_noop", origin=origin)
            return IGNORADO_SEM_CONTROLE
        from hefesto_dualsense4unix.profiles.manager import GANHO_PEDIDO, PEDIDOS_DO_VOLUME_DO_MIC

        escreveu = False
        falhou = False
        pediu = volume is not None
        if volume is not None:
            PEDIDOS_DO_VOLUME_DO_MIC.pedir(
                uniq or "", (getattr(self, "controller", None), int(volume), uniq, origin)
            )
        if muted is not None:
            setter = getattr(self.controller, "set_microphone_mute", None)
            if not callable(setter):
                logger.debug("profile_mic_backend_sem_suporte", origin=origin)
            else:
                try:
                    if bool(setter(bool(muted), uniq=uniq)):
                        escreveu = True
                        logger.info(
                            "profile_mic_mute_applied",
                            muted=bool(muted),
                            uniq=uniq,
                            origin=origin,
                        )
                    else:
                        logger.debug(
                            "profile_mic_sem_controle", uniq=uniq, origin=origin
                        )
                except Exception as exc:
                    falhou = True
                    logger.warning(
                        "profile_mic_mute_apply_failed",
                        muted=muted,
                        uniq=uniq,
                        origin=origin,
                        err=str(exc),
                    )
        if escreveu:
            return APLICADO
        if falhou:
            return FALHOU
        return GANHO_PEDIDO if pediu else IGNORADO_SEM_CONTROLE

    def mark_rumble_policy_manual(self) -> None:
        self._emu_manual_ts = time.monotonic()
        self._rumble_policy_from_profile = False
        self._rumble_policy_before_profile = None

    def _seed_rumble_mult_observability(self) -> None:
        policy = self.config.rumble_policy
        if policy == "custom":
            self._last_auto_mult = float(self.config.rumble_policy_custom_mult)
        elif policy in RUMBLE_POLICY_MULT:
            self._last_auto_mult = RUMBLE_POLICY_MULT[policy]

    def _reapply_rumble_policy_to_active(self) -> None:
        active = self.config.rumble_active
        if active is None:
            return
        from hefesto_dualsense4unix.daemon.ipc_rumble_policy import (
            apply_rumble_policy,
        )

        with contextlib.suppress(Exception):
            eff_weak, eff_strong = apply_rumble_policy(self, active[0], active[1])
            escrever_rumble_no_dono(
                self.controller,
                self.config.rumble_active_uniq,
                eff_weak,
                eff_strong,
            )

    def _flush_emulation_devices(self) -> None:
        kbd = self._keyboard_device
        if kbd is not None:
            with contextlib.suppress(Exception):
                kbd.dispatch(frozenset())
        mouse = self._mouse_device
        if mouse is not None:
            with contextlib.suppress(Exception):
                mouse.dispatch(
                    lx=128, ly=128, rx=128, ry=128, l2=0, r2=0, buttons=frozenset()
                )


    def _start_hotkey_manager(self) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.hotkey import start_hotkey_manager

        start_hotkey_manager(self)


    def _start_mouse_emulation(self) -> bool:
        from hefesto_dualsense4unix.daemon.subsystems.mouse import start_mouse_emulation

        return start_mouse_emulation(self)


    def _start_gamepad_emulation(self) -> bool:
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import start_gamepad_emulation

        return start_gamepad_emulation(
            self,
            flavor=self.config.gamepad_flavor,
            origin="profile",
            caminho=getattr(self, "_caminho_do_boot", None),
        )

    def _stop_gamepad_emulation(self, *, origin: str = "profile") -> None:
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import largar_os_pads

        largar_os_pads(self, origin=origin, persist=True)

    def _dispatch_gamepad_emulation(self, state: Any, buttons_pressed: frozenset[str]) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import dispatch_gamepad

        dispatch_gamepad(self, state, buttons_pressed)

    def _start_keyboard_emulation(self) -> bool:
        from hefesto_dualsense4unix.daemon.subsystems.keyboard import start_keyboard_emulation

        return start_keyboard_emulation(self)

    def _stop_keyboard_emulation(self) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.keyboard import stop_keyboard_emulation

        stop_keyboard_emulation(self)

    def _dispatch_keyboard_emulation(self, buttons_pressed: frozenset[str]) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.keyboard import dispatch_keyboard

        dispatch_keyboard(self, buttons_pressed)

    def _dispatch_so_a_saida_do_modo_jogo(self, buttons_pressed: frozenset[str]) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.mouse import entregar_so_a_saida_ao_teclado

        device = self._keyboard_device
        if device is None:
            return
        entregar_so_a_saida_ao_teclado(self, device, buttons_pressed)

    def _prime_keyboard_emulation(self, buttons_pressed: frozenset[str]) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.keyboard import prime_keyboard

        prime_keyboard(self, buttons_pressed)

    def _reassert_rumble(self, now: float) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.rumble import reassert_rumble

        reassert_rumble(self, now)

    async def _start_ipc(self) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.ipc import start_ipc

        await _dizer_pronto_depois_de(start_ipc(self))
        if self._ipc_server is not None:
            self._ipc_server.aquecer_as_leituras()

    async def _start_dsu(self) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.dsu import start_dsu

        await start_dsu(self)

    async def _stop_dsu(self) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.dsu import stop_dsu

        await stop_dsu(self)

    async def _start_udp(self) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.udp import start_udp

        await start_udp(self)

    async def _start_autoswitch(self) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.autoswitch import start_autoswitch

        await start_autoswitch(self)


    async def _start_mods(self) -> None:
        supervisor_do_servico = await asyncio.to_thread(_a_fabrica_do_supervisor)
        supervisor = supervisor_do_servico(self)
        if supervisor is None:
            return
        await supervisor.iniciar()
        self._mods_supervisor = supervisor

    async def _stop_mods(self) -> None:
        supervisor, self._mods_supervisor = self._mods_supervisor, None
        if supervisor is not None:
            with contextlib.suppress(Exception):
                await supervisor.parar()

    async def _start_metrics(self) -> None:
        from hefesto_dualsense4unix.daemon.context import DaemonContext
        from hefesto_dualsense4unix.daemon.subsystems.metrics import MetricsSubsystem

        ms = MetricsSubsystem(daemon=self)
        if not ms.is_enabled(self.config):
            return

        ctx = DaemonContext(
            controller=self.controller,
            bus=self.bus,
            store=self.store,
            config=self.config,
            executor=self._executor,
        )
        await ms.start(ctx)
        self._metrics_subsystem = ms

    async def _start_bt_mic(self) -> None:
        from hefesto_dualsense4unix.daemon.context import DaemonContext
        from hefesto_dualsense4unix.daemon.subsystems.bt_mic import BtMicSubsystem

        bm = BtMicSubsystem(daemon=self)
        if not bm.is_enabled(self.config):
            return

        ctx = DaemonContext(
            controller=self.controller,
            bus=self.bus,
            store=self.store,
            config=self.config,
            executor=self._executor,
        )
        await bm.start(ctx)
        self._bt_mic_subsystem = bm

    async def _start_alto_falante(self) -> None:
        from hefesto_dualsense4unix.daemon.context import DaemonContext
        from hefesto_dualsense4unix.daemon.subsystems.alto_falante import (
            AltoFalanteSubsystem,
        )

        af = AltoFalanteSubsystem(daemon=self)
        if not af.is_enabled(self.config):
            return

        ctx = DaemonContext(
            controller=self.controller,
            bus=self.bus,
            store=self.store,
            config=self.config,
            executor=self._executor,
        )
        await af.start(ctx)
        self._alto_falante_subsystem = af

    async def _stop_alto_falante(self) -> None:
        if self._alto_falante_subsystem is not None:
            subsystem = self._alto_falante_subsystem
            self._alto_falante_subsystem = None
            await subsystem.stop()

    async def _start_conexoes(self) -> None:
        from hefesto_dualsense4unix.daemon.context import DaemonContext
        from hefesto_dualsense4unix.daemon.subsystems.conexoes import (
            ConexoesSubsystem,
        )

        vigia = ConexoesSubsystem()
        if not vigia.is_enabled(self.config):
            return
        ctx = DaemonContext(
            controller=self.controller,
            bus=self.bus,
            store=self.store,
            config=self.config,
            executor=self._executor,
        )
        await vigia.start(ctx)
        self._conexoes_subsystem = vigia

    async def _stop_conexoes(self) -> None:
        if self._conexoes_subsystem is not None:
            subsystem = self._conexoes_subsystem
            self._conexoes_subsystem = None
            await subsystem.stop()

    async def _stop_bt_mic(self) -> None:
        if self._bt_mic_subsystem is not None:
            subsystem = self._bt_mic_subsystem
            self._bt_mic_subsystem = None
            await subsystem.stop()

    async def reconciliar_bt_mic(self) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.bt_mic import BtMicSubsystem

        quer = BtMicSubsystem().is_enabled(self.config)
        try:
            if quer and self._bt_mic_subsystem is None:
                await self._start_bt_mic()
            elif not quer and self._bt_mic_subsystem is not None:
                await self._stop_bt_mic()
        except Exception as exc:
            logger.warning("bt_mic_reconciliacao_de_gesto_falhou", err=str(exc))

    async def _stop_metrics(self) -> None:
        if self._metrics_subsystem is not None:
            await self._metrics_subsystem.stop()
            self._metrics_subsystem = None

    def _caminho_do_socket(self) -> Path:
        servidor = self._ipc_server
        caminho = getattr(servidor, "socket_path", None)
        if caminho is not None:
            return Path(caminho)
        from hefesto_dualsense4unix.utils.xdg_paths import ipc_socket_name, runtime_dir

        return runtime_dir() / ipc_socket_name()

    async def _safe_start(
        self,
        name: str,
        starter: Callable[[], Any],
        essencial: Callable[[Exception], Exception] | None = None,
    ) -> None:
        if self._is_stopping():
            return
        try:
            result = starter()
            if inspect.isawaitable(result):
                await result
        except Exception as exc:
            self._failed_subsystems[name] = str(exc)
            logger.error(
                "subsystem_start_failed", subsystem=name, err=str(exc), exc_info=True
            )
            if essencial is not None:
                raise essencial(exc) from exc

    def _audit_config_on_boot(self) -> None:
        try:
            from hefesto_dualsense4unix.profiles.loader import audit_profiles

            invalid = audit_profiles()
            if not invalid:
                return
            logger.warning(
                "config_audit_invalid_profiles",
                count=len(invalid),
                profiles=[name for name, _err in invalid],
            )
        except Exception as exc:
            logger.debug("config_audit_failed", err=str(exc))

    def _check_system_on_boot(self) -> None:
        try:
            from hefesto_dualsense4unix.core.system_check import (
                avisar_da_infra_no_boot,
            )

            threading.Thread(
                target=avisar_da_infra_no_boot, name="aviso-da-infra", daemon=True
            ).start()
        except Exception as exc:
            logger.debug("system_check_failed", err=str(exc))

    def _evdev_buttons_once(self) -> frozenset[str]:
        from hefesto_dualsense4unix.daemon.subsystems.poll import evdev_buttons_once

        return evdev_buttons_once(self)

    def _dispatch_mouse_emulation(self, state: Any, buttons_pressed: frozenset[str]) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.mouse import dispatch_mouse

        dispatch_mouse(self, state, buttons_pressed)

    def _wire_identity_registry(self) -> None:
        if not hasattr(self.controller, "set_auto_output_provider"):
            return
        try:
            from hefesto_dualsense4unix.daemon.subsystems.identity import (
                get_identity_registry,
                make_auto_output_provider,
            )

            registry = get_identity_registry()
            registry.load()
            self.identity_registry = registry
            self.controller.set_auto_output_provider(
                make_auto_output_provider(registry)
            )
            logger.info("identity_registry_wired")
        except Exception as exc:
            logger.warning("identity_registry_wire_failed", err=str(exc))

    def _sync_identity_registry(self) -> None:
        registry = self.identity_registry
        if registry is None:
            return
        describe = getattr(self.controller, "describe_controllers", None)
        if not callable(describe):
            return
        try:
            infos = describe()
            uniqs = [
                info["uniq"]
                for info in infos
                if isinstance(info, dict)
                and info.get("connected")
                and isinstance(info.get("uniq"), str)
            ]
            registry.sync_connected(uniqs)
        except Exception as exc:
            logger.debug("identity_sync_falhou", err=str(exc))

    def _seguir_a_carta(self) -> None:
        seguir = getattr(self.controller, "seguir_a_carta", None)
        if not callable(seguir):
            return
        try:
            seguir()
        except Exception as exc:
            logger.warning("seguir_a_carta_falhou", err=str(exc))

    def _amostrar_bateria(self, agora: float) -> None:
        describe = getattr(self.controller, "describe_controllers", None)
        if not callable(describe):
            return
        try:
            infos = describe()
            if not isinstance(infos, list):
                return
            diario_da_bateria(self).observar(infos, agora)
        except Exception as exc:
            logger.debug("bateria_amostra_falhou", err=str(exc))


    def _wire_external_registry(self) -> None:
        if self.identity_registry is None:
            return
        try:
            from hefesto_dualsense4unix.daemon.subsystems.external_identity import (
                ExternalIdentityRegistry,
                ExternalLedSync,
            )

            registry = ExternalIdentityRegistry()
            registry.load()
            self.external_registry = registry
            self._external_led_sync = ExternalLedSync(self, registry)
            self.identity_registry.set_external_reserve_provider(
                lambda: set(registry.snapshot().values())
            )
            logger.info("external_registry_wired")
        except Exception as exc:
            logger.warning("external_registry_wire_failed", err=str(exc))

    def _schedule_external_tick(self) -> None:
        if self._external_led_sync is None:
            return
        if self._external_tick_degraded:
            watch = self._external_tick_watch
            if watch is None:
                from hefesto_dualsense4unix.core.evdev_reader import InputDirWatch

                watch = InputDirWatch()
                self._external_tick_watch = watch
                watch.poll()
                return
            if not watch.poll():
                return
            logger.info("external_tick_recuperado", motivo="input_dir_change")
            self._external_tick_degraded = False
            self._external_tick_timeouts = 0
        task = self._external_tick_task
        if task is not None and not task.done():
            self._external_tick_skipped += 1
            return
        self._external_tick_task = asyncio.create_task(
            self._sync_external_leds(), name="external_led_tick"
        )

    async def _sync_external_leds(self) -> None:
        sync = self._external_led_sync
        if sync is None:
            return
        try:
            await no_prazo(
                self._run_external_blocking(sync.tick),
                timeout=EXTERNAL_TICK_TIMEOUT_SEC,
            )
        except asyncio.TimeoutError:
            self._external_tick_timeouts += 1
            log = (
                logger.warning
                if self._external_tick_timeouts == 1
                else logger.error
            )
            log(
                "external_tick_pendurado",
                timeout_sec=EXTERNAL_TICK_TIMEOUT_SEC,
                consecutivos=self._external_tick_timeouts,
            )
            if self._external_tick_timeouts >= EXTERNAL_TICK_MAX_TIMEOUTS:
                self._external_tick_degraded = True
                logger.info(
                    "external_tick_degradado",
                    consecutivos=self._external_tick_timeouts,
                    instrucao=(
                        "inventário de externos congelado até o próximo "
                        "hotplug em /dev/input; ver doctor/reiniciar o serviço"
                    ),
                )
        except Exception as exc:
            passos_do_daemon(self, "led_externo").falhou("tique", exc)
        else:
            self._external_tick_timeouts = 0
            passos_do_daemon(self, "led_externo").deu_certo("tique")


    @property
    def appid_em_cena(self) -> int | None:
        if self.display_authority != "game":
            return None
        appid = self._appid_da_evidencia
        return appid if isinstance(appid, int) and appid > 0 else None

    @property
    def display_authority(self) -> str:
        signal = self._game_signal
        return signal.authority if signal is not None else "unknown"

    def _wire_game_signal(self) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.game_signal import GameSignal

        self._game_signal = GameSignal()
        if not hasattr(self.controller, "set_game_authority_provider"):
            return
        try:
            self.controller.set_game_authority_provider(
                lambda: self._game_signal.authority
            )
            quem_segura = getattr(self.controller, "set_quem_segura_o_pad", None)
            if callable(quem_segura):
                quem_segura(self._jogos_nos_pads)
            logger.info("game_signal_wired")
        except Exception as exc:
            logger.warning("game_signal_wire_failed", err=str(exc))

    def _wire_feature_opener(self) -> None:
        if not hasattr(self.controller, "set_feature_opener"):
            return
        try:
            from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
                make_broker_opener,
            )

            self.controller.set_feature_opener(make_broker_opener(self))
            logger.info("feature_opener_wired")
        except Exception as exc:
            logger.warning("feature_opener_wire_failed", err=str(exc))

    def _wire_abridor_do_handle(self) -> None:
        if not hasattr(self.controller, "set_abridor_do_handle"):
            return
        try:
            from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
                make_abridor_do_handle,
            )

            self.controller.set_abridor_do_handle(make_abridor_do_handle(self))
            logger.info("abridor_do_handle_wired")
        except Exception as exc:
            logger.warning("abridor_do_handle_wire_failed", err=str(exc))

    def _nos_do_modo_nativo_vivos(self) -> set[str]:
        nos = getattr(self, "_nos_do_modo_nativo", None)
        if not isinstance(nos, set):
            nos = set()
            self._nos_do_modo_nativo = nos
        return nos

    @staticmethod
    def _no_de_fisico_esta_aberto(no: str) -> bool:
        from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
            nos_de_entrada_do_hidraw,
        )

        try:
            if not os.access(no, os.R_OK | os.W_OK):
                return False
            return all(
                os.access(entrada, os.R_OK | os.W_OK)
                for entrada in nos_de_entrada_do_hidraw(no)
            )
        except OSError:
            return False

    def _exposicao_do_modo_nativo(self, ligar: bool) -> None:
        self._reconciliar_exposicao_do_modo_nativo(ligar=ligar)

    def _reconciliar_exposicao_do_modo_nativo(
        self, *, ligar: bool | None = None
    ) -> None:
        with contextlib.suppress(Exception):
            if ligar is None:
                ligar = bool(getattr(self, "_native_mode", False))
            segurados = self._nos_do_modo_nativo_vivos()
            anteriores = set(segurados)
            alvo: set[str] = set()
            if ligar:
                nos_fn = getattr(self.controller, "nos_hidraw_por_uniq", None)
                if callable(nos_fn):
                    alvo = {
                        no
                        for no in (nos_fn() or {}).values()
                        if isinstance(no, str) and no.startswith("/dev/hidraw")
                    }
            if not alvo and not anteriores:
                return
            from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
                broker_call_nonblocking,
                broker_client_for,
            )

            client = broker_client_for(self)

            def _pedido(no_alvo: str, expor: bool) -> Any:
                if expor:
                    return lambda: client.expor(no_alvo, entradas=True)
                return lambda: client.desexpor(no_alvo)

            segurados.clear()
            segurados.update(alvo)
            for no in sorted(anteriores - alvo):
                broker_call_nonblocking(self, _pedido(no, False))
            for no in sorted(alvo - anteriores):
                broker_call_nonblocking(self, _pedido(no, True))
            for no in sorted(alvo & anteriores):
                if self._no_de_fisico_esta_aberto(no):
                    continue
                broker_call_nonblocking(self, _pedido(no, True))

    def _any_game_session_open(self) -> bool:
        return any(bool(getattr(vpad, "game_open", False)) for vpad in _os_pads_virtuais(self))

    def _jogos_nos_pads(self) -> dict[str, Any]:
        from hefesto_dualsense4unix.integrations.quem_segura_o_pad import leitor_do_dono

        return leitor_do_dono(self)(_os_pads_por_alvo(self))

    def _processo_no_pad(self) -> str | None:
        jogos = self._jogos_nos_pads()
        guardar = getattr(self.controller, "set_jogos_nos_pads", None)
        if callable(guardar):
            guardar(jogos)
        segurador = next(iter(jogos.values()), None)
        return (segurador.nome or str(segurador.pid)) if segurador is not None else None

    def _manager_de_selecao(self) -> Any:
        if self._profile_selector is None:
            from hefesto_dualsense4unix.profiles.manager import ProfileManager

            self._profile_selector = ProfileManager(
                controller=self.controller, store=self.store
            )
        return self._profile_selector

    def _profile_rule_matches_game(
        self,
        wm_class: str | None,
        wm_name: str | None = None,
        exe_basename: str | None = None,
    ) -> bool:
        if not (wm_class or wm_name or exe_basename):
            return False
        janela: dict[str, object] = {"wm_class": wm_class or ""}
        if wm_name:
            janela["wm_name"] = wm_name
        if exe_basename:
            janela["exe_basename"] = exe_basename
        profile = self._manager_de_selecao().select_for_window(janela)
        if profile is None:
            return False
        mode = getattr(profile, "mode", None)
        match = getattr(profile, "match", None)
        return (
            mode is not None
            and getattr(mode, "kind", None) == "gamepad"
            and getattr(match, "type", None) == "criteria"
        )

    def _gather_game_signal_inputs(self) -> dict[str, Any]:
        from hefesto_dualsense4unix.daemon.launch_env import (
            pid_is_alive,
            read_last_exit_marker,
            read_last_exit_pid,
            read_last_run_marker,
            read_last_run_pid,
        )
        from hefesto_dualsense4unix.integrations.steam_launch_options import (
            steam_game_running_appid,
        )

        mono_now = time.monotonic()
        window_healthy = self.store.window_detect_healthy
        window_class_current = self.store.window_detect_current_class
        window_name_current = self.store.window_detect_current_name
        window_exe_current = self.store.window_detect_current_exe
        seen_at = self.store.game_window_seen_at
        window_seen_age = (mono_now - seen_at) if seen_at is not None else None
        marker = read_last_run_marker()
        marker_pid = read_last_run_pid()
        exit_marker = read_last_exit_marker()
        exit_pid = read_last_exit_pid()
        marker_pid_alive = pid_is_alive(marker_pid)
        return {
            "window_healthy": window_healthy,
            "window_class_current": window_class_current,
            "window_seen_age": window_seen_age,
            "profile_rule_match": self._profile_rule_matches_game(
                window_class_current, window_name_current, window_exe_current
            ),
            "marker": marker,
            "marker_pid_alive": marker_pid_alive,
            "marker_pid": marker_pid,
            "exit_marker": exit_marker,
            "exit_pid": exit_pid,
            "appid_de_jogo_vivo": steam_game_running_appid(),
            "processo_no_pad": self._processo_no_pad(),
            "session_open": self._any_game_session_open(),
            "now": time.time(),
        }

    async def _sync_game_signal(self) -> None:
        signal = self._game_signal
        if signal is None:
            return
        from hefesto_dualsense4unix.daemon.subsystems.game_signal import classify

        inputs: dict[str, Any] | None = None
        try:
            inputs = await rodar_no_fundo(self, self._gather_game_signal_inputs)
        except Exception as exc:
            logger.warning("game_signal_degradado", motivo=str(exc))
            anterior = signal.authority
            signal.mark_degraded(str(exc))
            self._appid_da_evidencia = None
        else:
            anterior = signal.authority
            raw = classify(**inputs)
            appid = self._appid_da_evidencia = _o_appid_da_evidencia(inputs)
            pad = _so_o_pad(inputs, raw)
            sessao = bool(inputs["session_open"])
            signal.evaluate(raw, session_open=sessao, appid=appid, processo_no_pad=pad)
        novo = signal.authority
        if anterior == "game" and novo == "daemon":
            _soltar_o_pad_do_lancamento(self, MOTIVO_DA_AUTORIDADE)
        if (
            inputs is not None
            and novo != "game"
            and _o_lancamento_da_trava_acabou(self, inputs)
        ):
            _soltar_o_pad_do_lancamento(self, MOTIVO_DO_LANCAMENTO_QUE_CAIU)
        if novo == anterior:
            return
        signal.na_borda(self, anterior, novo)

    def encerrar_a_autoridade_do_jogo(self, evidencia: str) -> bool:
        signal = self._game_signal
        if signal is None or not signal.encerrar(evidencia):
            return False
        _soltar_o_pad_do_lancamento(self, MOTIVO_DA_AUTORIDADE)
        signal.na_borda(self, "game", "daemon")
        return True


    _steam_jogo_task: asyncio.Task[Any] | None = None
    _game_signal_task: asyncio.Task[Any] | None = None

    def _schedule_steam_jogo_tick(self) -> None:
        task = self._steam_jogo_task
        if task is not None and not task.done():
            return
        self._steam_jogo_task = asyncio.create_task(
            self._sondar_steam_jogo(), name="steam_jogo_tick"
        )

    async def _sondar_steam_jogo(self) -> None:
        from hefesto_dualsense4unix.integrations.steam_launch_options import (
            steam_game_running_appid,
        )

        try:
            appid = await rodar_no_fundo(self, steam_game_running_appid)
        except Exception as exc:
            logger.debug("steam_jogo_sonda_falhou", err=str(exc))
            return
        with contextlib.suppress(Exception):
            self.store.set_steam_jogo_appid(appid)


    async def _poll_loop(self) -> None:
        period = 1.0 / max(1, self.config.poll_hz)
        from hefesto_dualsense4unix.daemon.subsystems.bateria_da_mesa import BateriaDaMesa

        bateria = BateriaDaMesa()
        loop = asyncio.get_running_loop()
        next_rumble_assert_at: float = 0.0
        grab_reconcile_next_at: float = 0.0
        relogios = _RelogiosLentos(loop.time())
        medidor = _MedidorDoTique(
            self.store, pool=getattr(self, "_executor", None), poll_hz=self.config.poll_hz,
            fundo=getattr(self, "_executor_de_fundo", None))
        aperto = _o_aperto_do_laco(self)
        passos = _PassosDoLaco(self.store)
        cura_do_evdev = CuraDoEvdev(self, passos)
        from hefesto_dualsense4unix.daemon.subsystems.coop import get_coop_manager
        previous_buttons: frozenset[str] = frozenset()
        was_connected = False
        alimentou_o_desktop = False

        def alimentar_o_desktop(agora: bool) -> None:
            nonlocal alimentou_o_desktop
            if alimentou_o_desktop and not agora:
                from hefesto_dualsense4unix.daemon.subsystems.mouse import (
                    soltar_os_virtuais_do_desktop,
                )

                with trava_da_entrada(self):
                    soltar_os_virtuais_do_desktop(self)
            alimentou_o_desktop = agora

        def esquecer_a_leitura_publicada() -> None:
            self.store.clear_controller_state()
            self._last_state = None

        def terminar_o_tique(tick_started: float) -> None:
            assentado = tick_started >= self._input_ready_at
            retidos = frozenset[str]() if assentado else _RETIDOS_NO_ASSENTAMENTO
            adianta = assentado and (
                self._coop_adiantado or get_coop_manager(self).nasceu_um_no_para_quem_espera()
            )
            if adianta:
                self._coop_adiantado = False
                relogios.adiantar("coop", tick_started)
            vencidos = relogios.vencidos(tick_started, retidos=retidos)
            for nome in vencidos:
                if nome == "identidade":
                    self._sync_identity_registry()
                    self._seguir_a_carta()
                    try:
                        ancorar_o_p1_no_aparelho(self)
                    except Exception as exc:
                        logger.warning("pad_do_p1_ancorar_falhou", err=str(exc))
                    passos.passo("coop_gamepad", self.aplicar_gamepad_para_multiplos_controles)
                elif nome == "bateria":
                    self._amostrar_bateria(tick_started)
                elif nome == "led_externo":
                    self._schedule_external_tick()
                elif nome == "sinal_de_jogo":
                    _agendar_o_sinal_de_jogo(self)
                elif nome == "steam_jogo":
                    self._schedule_steam_jogo_tick()
                elif nome == "exposicao_nativa":
                    self._reconciliar_exposicao_do_modo_nativo()
                elif nome == "modo_pendente":
                    passos.passo("modo_pendente", self._drenar_modo_pendente)
                elif nome == "launch":
                    from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                        _reconciliar_launch,
                    )

                    _reconciliar_launch(self)
                elif nome == "coop":
                    with passos.isolado("coop_sync"):
                        get_coop_manager(self).sync()
                    try:
                        reconciliar_as_mascaras(self)
                    except Exception as exc:
                        logger.warning("mascara_reconciliacao_falhou", err=str(exc))
            medidor.registrar(loop.time() - tick_started, vencidos)
            _gravar_medida(self.store, "poll.tique.ultimo_ms", round(time.time() * 1000))
            vigia = vigia_ativo()
            if vigia is not None:
                vigia.tique()

        while not self._is_stopping():
            tick_started = loop.time()
            medidor.abrir(tick_started, aperto.levar_o_previsto())
            abrir_a_volta_dos_gestos(self)
            andar_os_acionadores(self)
            grace_passed = tick_started >= self._input_ready_at
            if grace_passed:
                with passos.isolado("coop_repasse"):
                    get_coop_manager(self).forward_all()
                fechar_o_p1_que_nasceu(self)
            if not self.controller.is_connected():
                _largar_a_navegacao(self)
                if was_connected:
                    esquecer_a_leitura_publicada()
                    soltar_o_que_o_controle_segurava(self)
                was_connected = False
                previous_buttons = frozenset()
                with passos.isolado("big_picture"):
                    levar_o_big_picture(self, None, frozenset())
                terminar_o_tique(tick_started)
                stop_event = self._stop_event
                assert stop_event is not None
                espera = _a_espera_sem_controle(self, relogios, loop.time(), period)
                if await _esperar_o_relogio(self, stop_event, espera):
                    break
                continue
            try:
                state = await self._run_tick_blocking(self.controller.read_state)
            except Exception as exc:
                _largar_a_navegacao(self)
                if passos.falhou("leitura", exc):
                    registrar_queda_da_bateria(self, "poll_read_failed", tick_started)
                    if was_connected:
                        esquecer_a_leitura_publicada()
                    quem = primary_identity(self)
                    soltar_o_que_o_controle_segurava(self, quem)
                    queda = {"reason": str(exc), "uniq": quem}
                    from hefesto_dualsense4unix.daemon.connection import publicar_a_borda

                    publicar_a_borda(self, EventTopic.CONTROLLER_DISCONNECTED, queda)
                    with passos.isolado("big_picture"):
                        levar_o_big_picture(self, None, frozenset())
                terminar_o_tique(tick_started)
                stop_event = self._stop_event
                assert stop_event is not None
                with contextlib.suppress(asyncio.TimeoutError):
                    await _esperar_o_tique(self, stop_event, period)
                    break
                continue
            passos.deu_certo("leitura")

            if not was_connected:
                self._input_ready_at = tick_started + INPUT_GRACE_SEC
                was_connected = True
                logger.info(
                    "input_settling_started",
                    grace_sec=INPUT_GRACE_SEC,
                    transport=state.transport,
                )

            self.store.update_controller_state(state)
            self._last_state = state
            self.bus.publish(EventTopic.STATE_UPDATE, state)
            self.store.bump("poll.tick")

            if tick_started >= next_rumble_assert_at:
                with passos.isolado("rumble"):
                    self._reassert_rumble(tick_started)
                next_rumble_assert_at = tick_started + 0.200

            cura_do_evdev.no_tique(tick_started)

            if tick_started >= grab_reconcile_next_at:
                grab_reconcile_next_at = tick_started + GRAB_RECONCILE_SEC
                from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                    reconciliar_grab_do_primario,
                )

                passos.passo("grab_do_primario", lambda: reconciliar_grab_do_primario(self))

            buttons_pressed = self._evdev_buttons_once()
            current_buttons = state.buttons_pressed
            from hefesto_dualsense4unix.daemon.subsystems.poll import com_os_acionadores_nas_maos
            grace_passed = tick_started >= self._input_ready_at
            from hefesto_dualsense4unix.daemon.subsystems.mouse import atender_ao_acessivel

            with passos.isolado("acessivel"):
                atender_ao_acessivel(self, grace_passed and not self._paused)
            gamepad_dispatched = False
            if grace_passed and self._gamepad_device is not None:
                with passos.isolado("pad"):
                    self._dispatch_gamepad_emulation(state, buttons_pressed)
                gamepad_dispatched = True
            buttons_pressed, state = com_os_acionadores_nas_maos(self, buttons_pressed, state)
            input_ready = grace_passed and not self._paused and not self._native_mode
            if not input_ready:
                _largar_a_navegacao(self)
                if self._native_mode and grace_passed and not self._paused:
                    from hefesto_dualsense4unix.daemon.subsystems.poll import (
                        observar_os_atalhos,
                    )

                    with passos.isolado("atalhos_no_nativo"):
                        observar_os_atalhos(
                            self, buttons_pressed, now=tick_started,
                            gatilhos_do_posto=(state.l2_raw, state.r2_raw),
                        )
                self._toque_do_computador = False
                alimentar_o_desktop(False)
                from hefesto_dualsense4unix.daemon.subsystems.mouse import (
                    despachar_no_jogo as _largar_a_tabela,
                )
                from hefesto_dualsense4unix.daemon.subsystems.mouse import (
                    soltar_o_cursor,
                    soltar_o_touchpad_do_desktop,
                )

                if self._cursor_do_desktop:
                    soltar_o_touchpad_do_desktop(self)

                _largar_a_tabela(self, state, frozenset(), no_jogo=False)
                soltar_o_cursor(self)
                if self._touchpad_reader is not None:
                    from hefesto_dualsense4unix.daemon.subsystems.mouse import (
                        discard_touchpad_motion,
                    )

                    discard_touchpad_motion(self)
                if self._keyboard_device is not None:
                    from hefesto_dualsense4unix.daemon.subsystems.mouse import (
                        botoes_para_o_teclado,
                    )

                    self._prime_keyboard_emulation(botoes_para_o_teclado(
                        self, buttons_pressed | botoes_do_edge_no_estado(state)))
                previous_buttons = current_buttons
                self.store.bump("input.settling.tick")
                from hefesto_dualsense4unix.mods.porta import topicos_de_todo_controle_no_servico
                topicos_de_todo_controle_no_servico(self, state, current_buttons, buttons_pressed)
                bateria.publicar(self, state, tick_started)
                from hefesto_dualsense4unix.mods.porta import movimento_de_todo_controle_no_servico
                movimento_de_todo_controle_no_servico(self, state)
                terminar_o_tique(tick_started)
                elapsed = loop.time() - tick_started
                sleep_for = period - elapsed
                if sleep_for > 0:
                    stop_event = self._stop_event
                    assert stop_event is not None
                    with contextlib.suppress(asyncio.TimeoutError):
                        await _esperar_o_tique(self, stop_event, sleep_for)
                        break
                continue

            emu_buttons, emu_l2, emu_r2 = _as_maos_do_primario(self, buttons_pressed, state)
            with passos.isolado("foco_da_supressao"):
                self.seguir_o_foco_na_supressao()
            from hefesto_dualsense4unix.core.acessivel import ACESSIVEL
            from hefesto_dualsense4unix.daemon.subsystems.mouse import (
                botoes_com_os_gatilhos,
                botoes_para_o_teclado,
                despachar_no_jogo,
            )

            com_o_acessivel = ACESSIVEL.vale() is not None
            emu_active = (
                not self._emulation_suppressed and uso_geral_vale(self) and not com_o_acessivel)

            emu_buttons = botoes_com_os_gatilhos(emu_buttons, emu_l2, emu_r2)
            alimentar_o_desktop(emu_active and not gamepad_dispatched)
            if gamepad_dispatched:
                _largar_a_navegacao(self)
                from hefesto_dualsense4unix.daemon.subsystems.mouse import (
                    dispatch_touchpad_no_desktop,
                    soltar_o_touchpad_do_desktop,
                )

                toque_no_computador = False
                if not emu_active:
                    self._toque_do_computador = False
                else:
                    with passos.isolado("foco_do_toque"):
                        toque_no_computador = self.seguir_o_foco_no_toque()
                with passos.isolado("toque_no_desktop"):
                    if toque_no_computador:
                        dispatch_touchpad_no_desktop(self)
                    else:
                        soltar_o_touchpad_do_desktop(self)
            else:
                self._toque_do_computador = False
                if self._cursor_do_desktop is not None:
                    from hefesto_dualsense4unix.daemon.subsystems.mouse import (
                        soltar_o_touchpad_do_desktop,
                    )

                    soltar_o_touchpad_do_desktop(self, destruir=True)
            if not gamepad_dispatched:
                from hefesto_dualsense4unix.daemon.subsystems.mouse import RetratoDaNavegacao

                retrato = RetratoDaNavegacao(emu_active, com_o_acessivel)
                _navegar_no_tique(self, state, emu_buttons, (emu_l2, emu_r2), retrato, passos)

            despachar_no_jogo(
                self, state, emu_buttons, no_jogo=gamepad_dispatched, gatilhos=(emu_l2, emu_r2))

            from hefesto_dualsense4unix.daemon.subsystems.poll import observar_os_atalhos

            with passos.isolado("atalhos"):
                observar_os_atalhos(
                    self, buttons_pressed, now=tick_started,
                    gatilhos_do_posto=(state.l2_raw, state.r2_raw),
                )

            pressed_now = current_buttons - previous_buttons
            released_now = previous_buttons - current_buttons
            for name in sorted(pressed_now):
                self.bus.publish(EventTopic.BUTTON_DOWN, {"button": name, "pressed": True})
                self.store.bump("button.down.emitted")
            for name in sorted(released_now):
                self.bus.publish(EventTopic.BUTTON_UP, {"button": name, "pressed": False})
                self.store.bump("button.up.emitted")
            previous_buttons = current_buttons
            from hefesto_dualsense4unix.mods.porta import topicos_de_todo_controle_no_servico

            topicos_de_todo_controle_no_servico(self, state, current_buttons, buttons_pressed)

            bateria.publicar(self, state, tick_started)
            from hefesto_dualsense4unix.mods.porta import movimento_de_todo_controle_no_servico

            movimento_de_todo_controle_no_servico(self, state)

            terminar_o_tique(tick_started)
            elapsed = loop.time() - tick_started
            sleep_for = period - elapsed
            if sleep_for > 0:
                stop_event = self._stop_event
                assert stop_event is not None
                with contextlib.suppress(asyncio.TimeoutError):
                    await _esperar_o_tique(self, stop_event, sleep_for)
                    break

        cura_do_evdev.desligar()
        tick_task = self._external_tick_task
        if tick_task is not None and not tick_task.done():
            tick_task.cancel()
        steam_task = self._steam_jogo_task
        if steam_task is not None and not steam_task.done():
            steam_task.cancel()
        sinal_task = self._game_signal_task
        if sinal_task is not None and not sinal_task.done():
            sinal_task.cancel()


    def _install_signal_handlers(self, loop: asyncio.AbstractEventLoop) -> None:
        for sig in (signal.SIGINT, signal.SIGTERM):
            with contextlib.suppress(NotImplementedError):
                loop.add_signal_handler(sig, self.stop)

    async def _run_blocking(self, fn: Callable[..., Any], *args: Any) -> Any:
        assert self._executor is not None, "executor não inicializado"
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._executor, fn, *args)

    async def _run_fundo(self, fn: Callable[..., Any], *args: Any) -> Any:
        if self._executor_de_fundo is None:
            if self._is_stopping():
                raise RuntimeError("o serviço está parando")
            self._executor_de_fundo = _pool_de_fundo()
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._executor_de_fundo, fn, *args)

    async def _run_external_blocking(self, fn: Callable[..., Any], *args: Any) -> Any:
        assert self._external_executor is not None, (
            "external executor não inicializado"
        )
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._external_executor, fn, *args)

    async def _run_tick_blocking(self, fn: Callable[..., Any], *args: Any) -> Any:
        if self._tick_executor is None:
            self._tick_executor = ThreadPoolExecutor(
                max_workers=1, thread_name_prefix="hefesto-tique"
            )
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._tick_executor, fn, *args)

    def _is_stopping(self) -> bool:
        return self._stop_event is not None and self._stop_event.is_set()

    def _arm_input_grace(self) -> None:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        self._input_ready_at = loop.time() + INPUT_GRACE_SEC


    _central_do_radio: Any = None

    async def _start_central_do_radio(self) -> None:
        if fake_mode_enabled():
            return
        from hefesto_dualsense4unix.integrations.central_do_radio import CentralDoRadio

        central = CentralDoRadio(movimento=self._movimento_para_a_central)
        self._central_do_radio = central
        await asyncio.to_thread(central.ligar)
        central.comecar_a_faxina()

    def _movimento_para_a_central(self, uniq: str) -> float | None:
        servidor = self._ipc_server
        garantir = getattr(servidor, "_garantir_sensor_hub", None)
        if not callable(garantir):
            return None
        hz = garantir().hz_do_movimento(uniq)
        return float(hz) if isinstance(hz, (int, float)) and not isinstance(hz, bool) else None

    def _garantir_sensor_hub(self) -> Any:
        garantir = getattr(self._ipc_server, "_garantir_sensor_hub", None)
        if not callable(garantir):
            return HUB_AUSENTE
        return garantir()

    def _garantir_cursor_do_toque(self) -> Any:
        from hefesto_dualsense4unix.daemon.subsystems.mouse import o_cursor_do_toque

        return o_cursor_do_toque(self, "_cursor_do_toque")

    async def _start_ouvido_do_usb(self) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.ouvido_do_usb import start_ouvido_do_usb

        start_ouvido_do_usb(self)

    @property
    def arranjo_do_desktop(self) -> str:
        return self._arranjo_do_perfil or self._arranjo_da_sessao()

    def _arranjo_da_sessao(self) -> str:
        guardado: str | None = getattr(self, "_arranjo_do_desktop", None)
        if guardado is None:
            from hefesto_dualsense4unix.utils.session import load_arranjo_do_desktop

            guardado = load_arranjo_do_desktop()
            self._arranjo_do_desktop = guardado
        return guardado

    def _guardar_o_arranjo(self, arranjo: str | None) -> str:
        from hefesto_dualsense4unix.utils.session import (
            ARRANJOS_DO_DESKTOP,
            save_arranjo_do_desktop,
        )

        if arranjo in ARRANJOS_DO_DESKTOP:
            self._arranjo_do_perfil = None
            if arranjo != self._arranjo_da_sessao():
                save_arranjo_do_desktop(str(arranjo))
                self._arranjo_do_desktop = str(arranjo)
        return self.arranjo_do_desktop

    def _tabelas_do_arranjo(self, arranjo: str, base: Any | None) -> Any | None:
        from hefesto_dualsense4unix.utils.session import ARRANJO_POINT_AND_CLICK

        if arranjo != ARRANJO_POINT_AND_CLICK:
            return base
        from hefesto_dualsense4unix.profiles import loader
        from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_computador

        escolha = getattr(getattr(base, "mouse", None), "point_and_click", None)
        if not escolha:
            mouse_do_computador = getattr(o_computador().global_, "mouse", None)
            escolha = getattr(mouse_do_computador, "point_and_click", None)
        quem, _, resto = str(escolha or "molde:point_and_click").partition(":")
        try:
            if quem == "computador":
                from hefesto_dualsense4unix.profiles.o_padrao_do_computador import (
                    o_arranjo_do_point_and_click,
                )

                fonte = o_arranjo_do_point_and_click()
            elif quem == "perfil":
                fonte = self._vista_do_point_and_click(resto.strip())
            else:
                chave = resto if resto in loader.MOLDE_POR_CHAVE else "point_and_click"
                fonte = loader.perfil_do_molde(chave, loader.MOLDE_POR_CHAVE[chave].nome)
        except Exception as exc:
            logger.warning("point_and_click_sem_tabela", escolha=escolha, err=str(exc))
            return base
        tabelas = {"button_actions": fonte.button_actions, "key_bindings": fonte.key_bindings}
        return base.model_copy(update=tabelas) if base is not None else fonte

    def _vista_do_point_and_click(self, nome: str) -> Any:
        from hefesto_dualsense4unix.profiles.loader import load_profile
        from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_que_vale
        from hefesto_dualsense4unix.profiles.slug import find_by_slug

        lido = self._arranjo_lido_no_arme
        if lido is None:
            return o_que_vale(load_profile(nome))
        perfil = find_by_slug(nome, lido[1])
        if perfil is None:
            raise FileNotFoundError(f"perfil não encontrado: {nome}")
        return o_que_vale(perfil)

    def _aplicar_as_tabelas(self, profile: Any, relatorio: dict[str, str] | None) -> None:
        try:
            from hefesto_dualsense4unix.profiles.manager import ProfileManager

            gerente = ProfileManager(
                controller=self.controller,
                store=self.store,
                keyboard_device_provider=lambda: getattr(self, "_keyboard_device", None),
                mouse_device_provider=lambda: getattr(self, "_mouse_device", None),
            )
            gerente.apply_keyboard(profile, relatorio=relatorio)
            gerente.apply_button_actions(profile, relatorio=relatorio)
        except Exception as exc:
            if relatorio is not None:
                relatorio["keyboard"] = "falhou"
            logger.warning("arranjo_do_desktop_teclas_falharam", err=str(exc))

    def _no_desktop(self) -> bool:
        return not self._native_mode and not _ha_pad_ou_vem_um(self)

    def _repor_o_point_and_click(self) -> bool:
        from hefesto_dualsense4unix.utils.session import ARRANJO_POINT_AND_CLICK

        try:
            if not self._no_desktop() or self.arranjo_do_desktop != ARRANJO_POINT_AND_CLICK:
                return False
            tabelas = self._tabelas_do_arranjo(
                ARRANJO_POINT_AND_CLICK, self._perfil_do_arranjo())
            if tabelas is None:
                return False
            self._aplicar_as_tabelas(tabelas, None)
            logger.info("point_and_click_reposto", perfil=getattr(tabelas, "name", None))
            return True
        except Exception as exc:
            logger.warning("point_and_click_nao_reposto", err=str(exc))
            return False

    def apply_profile_mode(
        self,
        mode: Any | None,
        *,
        profile: Any | None = None,
        origin: str = "autoswitch",
    ) -> str:
        from hefesto_dualsense4unix.utils.session import ARRANJOS_DO_DESKTOP

        if _o_jogo_sem_mode_ganha_o_estilo(self, mode):
            mode = _o_modo_do_jogo_sem_arme(profile, mode)
        do_perfil = getattr(mode, "arranjo", None)
        self._arranjo_do_perfil = (
            do_perfil
            if getattr(mode, "kind", None) == "desktop" and do_perfil in ARRANJOS_DO_DESKTOP
            else None
        )
        resultado = self._o_modo_do_perfil(mode, profile=profile, origin=origin)
        self._repor_o_point_and_click()
        return resultado


CAMPOS_DO_TETO_DA_ECONOMIA: Final[tuple[str, ...]] = (
    "led", "player_led_brightness", "trigger_left", "trigger_right",
)


def _soltar_o_teto_de_quem_entra(daemon: Any, antes: Any) -> None:
    from hefesto_dualsense4unix.profiles.schema import economia_da_declaracao

    mesa_antes, ligados_antes = economia_da_declaracao(antes)
    mesa, ligados = economia_da_declaracao(daemon._maquina)
    if mesa and mesa_antes:
        return
    entraram: frozenset[str] | None = None if mesa else ligados - ligados_antes
    if entraram is not None and not entraram:
        return
    soltar = getattr(getattr(daemon, "controller", None), "clear_user_output_fields", None)
    if callable(soltar):
        with contextlib.suppress(Exception):
            soltar(entraram, CAMPOS_DO_TETO_DA_ECONOMIA)


class _HubAusente:
    def velocidade_do_movimento(self, uniq: str) -> None:
        return None

    def angulo_do_movimento(self, uniq: str) -> None:
        return None

    def aceleracao_do_movimento(self, uniq: str) -> None:
        return None

    def toque_da_peca(self, uniq: str) -> None:
        return None

    def amostra_do_dsu(self, uniq: str) -> None:
        return None

    def segurar_o_dedo(self, uniq: str) -> None:
        return None


HUB_AUSENTE = _HubAusente()


INTERVALO_MINIMO_DA_VOLTA_S = PISO_DA_VOLTA_S


JANELA_DO_MEDIDOR_DO_TIQUE: Final[int] = 512

RELOGIOS_LENTOS: Final[tuple[tuple[str, float, float], ...]] = (
    ("identidade", 2.0, 0.00),
    ("steam_jogo", 2.0, 0.00),
    ("modo_pendente", 1.0, 0.05),
    ("coop", 2.0, 0.20),
    ("launch", LAUNCH_RECONCILE_INTERVAL_SEC, 0.30),
    ("sinal_de_jogo", 2.0, 0.50),
    ("led_externo", 2.0, 0.70),
    ("exposicao_nativa", 2.0, 1.10),
    ("bateria", INTERVALO_SONDA_S, 1.50),
)

_RETIDOS_NO_ASSENTAMENTO: Final[frozenset[str]] = frozenset({"coop"})


class _RelogiosLentos:
    __slots__ = ("_periodo", "_proximo")

    def __init__(self, desde: float) -> None:
        self._periodo = {nome: periodo for nome, periodo, _fase in RELOGIOS_LENTOS}
        self._proximo = {nome: desde + fase for nome, _periodo, fase in RELOGIOS_LENTOS}

    def adiantar(self, nome: str, agora: float) -> None:
        self._proximo[nome] = min(self._proximo.get(nome, agora), agora)

    def vencidos(self, agora: float, *, retidos: frozenset[str] = frozenset()) -> list[str]:
        vencidos: list[str] = []
        for nome, proximo in self._proximo.items():
            if agora < proximo or nome in retidos:
                continue
            vencidos.append(nome)
            periodo = self._periodo[nome]
            self._proximo[nome] = proximo + periodo * (int((agora - proximo) / periodo) + 1)
        return vencidos



_FALHOU: Final = _passos_do_laco.FALHOU
_PassosDoLaco = PassosDoLaco


TETO_DE_MORTES_SEGUIDAS: Final[int] = 5
RECUO_DO_LACO_S: Final[float] = 0.5
TETO_DO_RECUO_DO_LACO_S: Final[float] = 8.0
VIDA_QUE_ZERA_AS_MORTES_S: Final[float] = 60.0
CODIGO_DO_LACO_QUE_NAO_VOLTA: Final[int] = 70


@dataclass
class _LacoComDono:
    fabrica: Callable[[], Coroutine[Any, Any, Any]]
    evento: str
    guardar: Callable[[asyncio.Task[Any]], Any] | None
    mortes: int = 0
    nasceu_em: float = 0.0


class _TarefasVigiadas(list["asyncio.Task[Any]"]):
    def __init__(self, daemon: Any) -> None:
        super().__init__()
        self._daemon = daemon
        self._donos: dict[str, _LacoComDono] = {}

    def append(self, tarefa: asyncio.Task[Any]) -> None:
        super().append(tarefa)
        tarefa.add_done_callback(self._terminou)

    def nascer(
        self,
        nome: str,
        fabrica: Callable[[], Coroutine[Any, Any, Any]],
        evento: str,
        *,
        guardar: Callable[[asyncio.Task[Any]], Any] | None = None,
    ) -> asyncio.Task[Any]:
        dono = self._donos.setdefault(nome, _LacoComDono(fabrica, evento, guardar))
        return self._lancar(nome, dono)

    def _lancar(self, nome: str, dono: _LacoComDono) -> asyncio.Task[Any]:
        laco = asyncio.get_running_loop()
        tarefa: asyncio.Task[Any] = laco.create_task(dono.fabrica(), name=nome)
        dono.nasceu_em = laco.time()
        self.append(tarefa)
        if dono.guardar is not None:
            dono.guardar(tarefa)
        return tarefa

    def _terminou(self, tarefa: asyncio.Task[Any]) -> None:
        if tarefa.cancelled() or self._daemon._is_stopping():
            return
        exc = tarefa.exception()
        if exc is None:
            return
        nome = tarefa.get_name()
        dono = self._donos.get(nome)
        if dono is None:
            logger.error("tarefa_morreu", tarefa=nome, err=str(exc), exc_info=exc)
            return
        self.remove(tarefa)
        laco = tarefa.get_loop()
        if laco.time() - dono.nasceu_em >= VIDA_QUE_ZERA_AS_MORTES_S:
            dono.mortes = 0
        dono.mortes += 1
        logger.error(dono.evento, mortes=dono.mortes, err=str(exc), exc_info=exc)
        if dono.mortes > TETO_DE_MORTES_SEGUIDAS:
            logger.error("laco_nao_volta", tarefa=nome, mortes=dono.mortes)
            self._daemon._codigo_de_saida = CODIGO_DO_LACO_QUE_NAO_VOLTA
            self._daemon.stop()
            return
        recuo = min(RECUO_DO_LACO_S * 2 ** (dono.mortes - 1), TETO_DO_RECUO_DO_LACO_S)
        laco.call_later(recuo, self._relancar, nome, dono)

    def _relancar(self, nome: str, dono: _LacoComDono) -> None:
        if not self._daemon._is_stopping():
            self._lancar(nome, dono)


def _sair_se_o_laco_nao_volta(daemon: Any) -> None:
    codigo = getattr(daemon, "_codigo_de_saida", None)
    if codigo is not None:
        raise SystemExit(codigo)


def _gravar_medida(store: Any, nome: str, valor: int) -> None:
    store.bump(nome, valor - store.counter(nome))


def _no_fio_de_um_laco() -> bool:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


def _gravar_o_modo_no_fio(
    ativo: str | None, *, kind: str, marca: MarcaDoEscritor | None = None, **modo: Any
) -> str | None:
    try:
        return _gravar_o_modo_sob_a_trava(ativo, kind=kind, **modo)
    finally:
        if marca is not None:
            marca.soltar()


def _acender_o_escritor(daemon: Any, porta: object) -> MarcaDoEscritor | None:
    from hefesto_dualsense4unix.daemon import launch_env

    return launch_env.acender_o_escritor(daemon, porta)


def _gravar_o_modo_sob_a_trava(ativo: str | None, *, kind: str, **modo: Any) -> str | None:
    from hefesto_dualsense4unix.daemon import launch_env
    from hefesto_dualsense4unix.profiles.manager import (
        gravar_o_modo_escolhido_no_computador,
        gravar_o_modo_no_perfil_ativo,
        nome_do_perfil_que_grava,
        o_modo_vai_ao_computador,
        sob_a_trava_do_perfil,
    )

    nome = nome_do_perfil_que_grava(ativo)
    try:
        appid = launch_env.launch_session_appid()
    except Exception as exc:
        logger.warning(
            "modo_escolhido_nao_gravou", kind=kind, porta=modo.get("porta"), err=str(exc)
        )
        return None
    if o_modo_vai_ao_computador(nome, appid):
        try:
            sob_a_trava_do_perfil(
                gravar_o_modo_escolhido_no_computador, nome, kind=kind,
                caminho=modo.get("caminho"), mascara=modo.get("mascara"),
                arranjo=modo.get("arranjo"))
        except Exception as exc:
            logger.warning(
                "modo_escolhido_nao_foi_ao_computador", kind=kind, porta=modo.get("porta"),
                err=str(exc))
    try:
        salvo = sob_a_trava_do_perfil(
            gravar_o_modo_no_perfil_ativo,
            nome,
            kind=kind,
            appid_do_jogo=appid,
            steam_input=appid is not None and appid in launch_env.steam_input_appids(),
            **modo,
        )
    except Exception as exc:
        logger.warning(
            "modo_escolhido_nao_gravou", kind=kind, porta=modo.get("porta"), err=str(exc)
        )
        return None
    return getattr(salvo, "name", None)


VAGAS_DO_FUNDO = 6


def _pool_de_fundo() -> PoolQueDizQuem:
    return PoolQueDizQuem(
        max_workers=VAGAS_DO_FUNDO, thread_name_prefix="hefesto-fundo", rotulo=POOL_DE_FUNDO
    )


VAGAS_DO_LACO = 16
ESPERA_DO_EXECUTOR_CHEIO_S = 0.1
ESPERA_DA_SOLTURA_DO_NATIVO_S = 3.0


def _nome_da_chamada(fn: Any) -> str:
    while isinstance(fn, functools.partial):
        de_quem = getattr(fn.func, "__self__", None)
        fn = fn.args[0] if isinstance(de_quem, contextvars.Context) and fn.args else fn.func
    return nome_do_chamavel(fn)


class ExecutorDoLaco(ThreadPoolExecutor):
    def __init__(self, vagas: int = VAGAS_DO_LACO) -> None:
        super().__init__(max_workers=vagas, thread_name_prefix="hefesto-laco")
        self.vagas = vagas
        self._ocupantes: dict[int, str] = {}

    def nascer(self) -> None:
        juntos = threading.Barrier(self.vagas)

        def _encontrar() -> None:
            with contextlib.suppress(threading.BrokenBarrierError):
                juntos.wait(1.0)

        for _ in range(self.vagas - 1):
            self.submit(_encontrar)
        _encontrar()

    def submit(self, fn: Callable[..., Any], /, *args: Any, **kwargs: Any) -> Any:
        ocupantes = list(self._ocupantes.values())
        ocupantes = sorted(set(ocupantes)) if len(ocupantes) >= self.vagas else []
        return super().submit(
            self._rodar, _nome_da_chamada(fn), time.monotonic(), ocupantes, fn, *args, **kwargs)

    def _rodar(
        self, nome: str, chegou: float, ocupantes: list[str], fn: Callable[..., Any], /,
        *args: Any, **kwargs: Any,
    ) -> Any:
        espera = time.monotonic() - chegou
        if espera > ESPERA_DO_EXECUTOR_CHEIO_S:
            logger.warning("executor_do_laco_cheio", esperou=nome, ms=round(espera * 1000),
                           ocupado_por=ocupantes, vagas=self.vagas)
        fio = threading.get_ident()
        self._ocupantes[fio] = nome
        try:
            return fn(*args, **kwargs)
        finally:
            self._ocupantes.pop(fio, None)


def _devolver_o_executor(
    laco: asyncio.AbstractEventLoop, executor: ExecutorDoLaco, anterior: Any,
) -> None:
    executor.shutdown(wait=False, cancel_futures=True)
    if getattr(laco, "_default_executor", None) is executor:
        vars(laco)["_default_executor"] = anterior


@dataclass(frozen=True)
class FiosDeUmDono:
    prefixos: tuple[str, ...]
    dono: str
    quantos: int = 1


FIOS_FIXOS_DO_SERVICO: tuple[FiosDeUmDono, ...] = (
    FiosDeUmDono(("hefesto-laco",), "o executor do laço (asyncio.to_thread)", VAGAS_DO_LACO),
    FiosDeUmDono(("hefesto-fundo",), "o pool de fundo do laço", VAGAS_DO_FUNDO),
    FiosDeUmDono(("hefesto-hid",), "o pool da entrada", 2),
    FiosDeUmDono(("hefesto-caderno",), "os cadernos do tique e do lançamento", 2),
    FiosDeUmDono(("hefesto-ext",), "o pool dos controles de fora"),
    FiosDeUmDono(("hefesto-tique",), "o pool do tique"),
    FiosDeUmDono(("hefesto-perfil",), "o fio do perfil"),
    FiosDeUmDono(("hefesto-broker",), "o cliente do broker do hidraw"),
    FiosDeUmDono(("hefesto-autoswi",), "a troca automática de perfil"),
    FiosDeUmDono(("hefesto-btmic-s",), "o supervisor do microfone pelo rádio"),
    FiosDeUmDono(("hefesto-btmic-f",), "as fontes do microfone pelo rádio"),
    FiosDeUmDono(("hefesto-som-flu",), "os fluxos do alto-falante"),
    FiosDeUmDono(("hefesto-som-sup",), "o supervisor do alto-falante"),
    FiosDeUmDono(("hefesto-som-vig",), "o vigia do alto-falante"),
    FiosDeUmDono(("hefesto-sensor-",), "o hub dos sensores"),
    FiosDeUmDono(("hefesto-nascime",), "o nascimento do pad virtual"),
    FiosDeUmDono(("hefesto-lancame",), "o lançamento dos jogos"),
    FiosDeUmDono(("hefesto-lancado",), "o lançador do som"),
    FiosDeUmDono(("hefesto-entrada",), "a entrega da entrada aos pads"),
    FiosDeUmDono(("hefesto-entrega",), "o processo que entrega o controle ao jogo"),
    FiosDeUmDono(("hefesto-dsu",), "o servidor DSU"),
    FiosDeUmDono(("hefesto-conexoe",), "o vigia das conexões"),
    FiosDeUmDono(("hefesto-central",), "a central do rádio"),
    FiosDeUmDono(("hefesto-bluez",), "o BlueZ pelo D-Bus"),
    FiosDeUmDono(("hefesto-aviso-d",), "o aviso de modo e de movimento"),
    FiosDeUmDono(("hefesto-watchdo",), "o watchdog do laço"),
    FiosDeUmDono(("hefesto-vigia-d",), "o vigia do laço"),
    FiosDeUmDono(("registro-do-ser",), "o registro do serviço"),
    FiosDeUmDono(("registro-de-est",), "o registro de estímulos"),
    FiosDeUmDono(("agregado-do-dia",), "as linhas repetidas do diário"),
    FiosDeUmDono(("nivel_do_microf",), "o nível do microfone"),
    FiosDeUmDono(("tato-ouvido-do-",), "o ouvido do jogo do tato vivo"),
    FiosDeUmDono(("mods-diario-",), "o diário do mod que roda"),
    FiosDeUmDono(("hefesto-touchpa",), "o toque que vira teclado e cursor"),
    FiosDeUmDono(("gmain", "gdbus", "pool-spawner"), "o GLib do D-Bus", 3),
)

FIOS_DE_CADA_CONTROLE: tuple[FiosDeUmDono, ...] = (
    FiosDeUmDono(("hefesto-uhid-p", "hefesto-ff-", "hefesto-pad-usb"), "o pad virtual do jogador"),
    FiosDeUmDono(("hefesto-report-",), "a leitura do relatório do controle"),
    FiosDeUmDono(("hefesto-luz-hid",), "a luz do controle"),
    FiosDeUmDono(("hefesto-motion-",), "o movimento do controle"),
    FiosDeUmDono(("hefesto-evdev",), "o evdev do controle"),
    FiosDeUmDono(("som-caixa-", "som-radio-"), "o alto-falante do controle"),
    FiosDeUmDono(("hefesto-btmic-", "hefesto-ouvido-"),
                 "o microfone do controle no rádio, ou o ouvido da vibração dele no cabo"),
    FiosDeUmDono(("canal-do-mic-",), "o canal do microfone do controle"),
)

FIOS_DE_PASSAGEM: tuple[FiosDeUmDono, ...] = (
    FiosDeUmDono(("hefesto-autor-d", "hefesto-ds-init", "hefesto-ds-abri"),
                 "a abertura e a escrita do controle", 0),
    FiosDeUmDono(("radio-afh", "identidade-", "fabrica-"),
                 "os pedidos ao rádio e à identidade do controle", 0),
    FiosDeUmDono(("aviso-da-infra",), "o aviso da infraestrutura", 0),
    FiosDeUmDono(("hefesto-mudo-do",), "o mudo dos canais do microfone pelo rádio", 0),
    FiosDeUmDono(("hefesto-nos-do-",), "a descoberta dos nós do coop", 0),
    FiosDeUmDono(("hefesto-quem-jo",), "a pergunta de quem joga no pad que espera", 0),
    FiosDeUmDono(("hefesto-acionad",), "os acionadores do pad", 0),
    FiosDeUmDono(("hefesto-governa", "radio-sinal"),
                 "o governador e o sinal do rádio", 0),
    FiosDeUmDono(("hefesto-metrics",), "as métricas", 0),
    FiosDeUmDono(("hefesto-volume-", "energia_do_som", "hefesto-ondas-d", "hefesto-escoa-o"),
                 "o som do controle", 0),
    FiosDeUmDono(("hefesto-o-decla", "hefesto-semeadu"),
                 "o censo dos lançadores e a semeadura dos perfis", 0),
    FiosDeUmDono(("trava-da-lista",), "a cura por estrada", 0),
    FiosDeUmDono(("hefesto-busca-d",), "a busca de controle para parear", 0),
    FiosDeUmDono(("tato-ouvido-lei",), "o leitor do ouvido do jogo", 0),
    FiosDeUmDono(("hefesto-leitor-",), "o leitor do pad virtual", 0),
    FiosDeUmDono(("hefesto-giro-e-",), "o giroscópio do controle, enquanto alguém pede", 0),
    FiosDeUmDono(("mods-preparo-", "hefesto-atalhos", "vitrine-busca"),
                 "o preparo, os atalhos e a vitrine dos mods", 0),
    FiosDeUmDono(("durabilidade-do", "gravador-do-est"), "a gravação do estado em disco", 0),
    FiosDeUmDono(("quem-pediu-a-pa", "de-quem-foi-a-s"), "quem pediu a parada e a subida", 0),
    FiosDeUmDono(("hefesto-lido-fo",), "a leitura do sysfs fora do laço", 0),
    FiosDeUmDono(("hefesto-herdado",), "os descritores herdados que ninguém pediu", 0),
    FiosDeUmDono(("hefesto-fontes",), "a abertura das fontes do cursor", 0),
    FiosDeUmDono(("hefesto-consult",), "a consulta do som na eleição do microfone", 0),
    FiosDeUmDono(("receptores-2-4g",), "o vigia dos receptores sem fio", 0),
    FiosDeUmDono(("hefesto-ruido-u",), "a leitura do USB 3.0 ao lado dos adaptadores", 0),
)


@dataclass(frozen=True)
class TetoDeFios:
    fixos: int
    por_controle: int

    def para(self, controles: int) -> int:
        return self.fixos + self.por_controle * max(controles, 0)


FIO_PRINCIPAL = 1

TETO_DE_FIOS_EM_REPOUSO = TetoDeFios(
    fixos=FIO_PRINCIPAL + sum(f.quantos for f in FIOS_FIXOS_DO_SERVICO),
    por_controle=sum(f.quantos for f in FIOS_DE_CADA_CONTROLE),
)


def dono_do_fio(nome: str) -> FiosDeUmDono | None:
    achados = [
        (len(prefixo), fios)
        for fios in (*FIOS_FIXOS_DO_SERVICO, *FIOS_DE_CADA_CONTROLE, *FIOS_DE_PASSAGEM)
        for prefixo in fios.prefixos
        if nome.startswith(prefixo)
    ]
    return max(achados, key=lambda a: a[0])[1] if achados else None



def fios_sem_dono(fios: dict[int, str], pid: int) -> list[tuple[str, str]]:
    principal = fios.get(pid)
    nomes = sorted({nome.rstrip("0123456789") for tid, nome in fios.items()
                    if tid != pid and nome != principal and dono_do_fio(nome) is None})
    return [("[WARN]", f"fios sem dono na tabela: {', '.join(nomes)}")] if nomes else []


CONTROLES_SEM_RESPOSTA = 4


def linha_do_teto_de_fios(fios: dict[int, str], pid: int, controles: int | None) -> tuple[str, str]:
    quantos = CONTROLES_SEM_RESPOSTA if controles is None else controles
    teto = TETO_DE_FIOS_EM_REPOUSO.para(quantos)
    de_quem = (f"até {quantos} controles" if controles is None
               else f"{quantos} {'controle' if quantos == 1 else 'controles'}")
    if len(fios) <= teto:
        return ("[INFO]", f"fios do serviço: {len(fios)} no teto de {teto} para {de_quem}")
    cresceram = ", ".join(os_fios_que_cresceram(fios, pid, quantos)) or "nenhum prefixo"
    return ("[WARN]", (
        f"fios do serviço: {len(fios)} acima do teto de {teto} para {de_quem}; "
        f"cresceram {cresceram}"
    ))


def os_fios_que_cresceram(fios: dict[int, str], pid: int, controles: int) -> list[str]:
    principal = fios.get(pid)
    conta: dict[FiosDeUmDono | str, int] = {}
    for tid, nome in fios.items():
        if tid == pid:
            continue
        chave = "sem nome" if nome == principal else dono_do_fio(nome)
        chave = chave or f"sem dono {nome.rstrip('0123456789')}"
        conta[chave] = conta.get(chave, 0) + 1
    cresceram = []
    for chave, quantos in conta.items():
        if isinstance(chave, str):
            cresceram.append(f"{chave} ({quantos})")
            continue
        cabe = chave.quantos * (controles if chave in FIOS_DE_CADA_CONTROLE else 1)
        if quantos > cabe:
            cresceram.append(f"{chave.prefixos[0]} ({quantos} de {cabe})")
    return sorted(cresceram)


class CuraDoEvdev:
    def __init__(self, daemon: Any, passos: PassosDoLaco) -> None:
        self._daemon = daemon
        self._passos = passos
        self._dono: Any = None
        self._soltar: Callable[[], None] | None = None
        self._em_voo: asyncio.Task[None] | None = None
        self._de_novo = False
        self._proxima = 0.0

    def no_tique(self, agora: float) -> None:
        dono = _ode.dono_armado()
        if dono is not self._dono:
            self._trocar_de_dono(dono)
        if dono is None and agora >= self._proxima:
            self._proxima = agora + EVDEV_WATCHDOG_SEC
            self.pedir()

    def _trocar_de_dono(self, dono: Any) -> None:
        if self._soltar is not None:
            self._soltar()
            self._soltar = None
        self._dono = dono
        if dono is not None:
            laco = asyncio.get_running_loop()

            def ouvir() -> None:
                with contextlib.suppress(RuntimeError):
                    laco.call_soon_threadsafe(self.pedir)

            self._soltar = dono.ouvir(ouvir)

    def pedir(self) -> None:
        if self._em_voo is not None:
            self._de_novo = True
            return
        if getattr(self._daemon.controller, "heal_evdev_if_stale", None) is None:
            return
        self._em_voo = asyncio.get_running_loop().create_task(self._curar(), name="cura_do_evdev")

    async def _curar(self) -> None:
        try:
            while True:
                self._de_novo = False
                controle = self._daemon.controller
                if getattr(controle, "heal_evdev_if_stale", None) is None:
                    return
                reabriu = await self._passos.passo_async(
                    "heal_evdev",
                    functools.partial(self._daemon._run_blocking, controle.heal_evdev_if_stale),
                )
                if reabriu is not _FALHOU and reabriu:
                    self._daemon.store.bump("evdev.watchdog.reopen")
                if not self._de_novo:
                    return
        finally:
            self._em_voo = None

    def desligar(self) -> None:
        self._trocar_de_dono(None)
        if self._em_voo is not None and not self._em_voo.done():
            self._em_voo.cancel()


class _MedidorDoTique:
    __slots__ = (
        "_atrasos", "_duracoes", "_fundo", "_maior_intervalo", "_orcamento_s", "_pior_por_relogio",
        "_pool", "_store",
        "_tique_anterior",
    )

    def __init__(
        self, store: Any, pool: Any = None, poll_hz: int = DEFAULT_POLL_HZ, fundo: Any = None
    ) -> None:
        self._store = store
        self._orcamento_s = orcamento_do_tique_s(poll_hz)
        self._pool = pool if isinstance(pool, PoolQueDizQuem) else None
        self._fundo = fundo if isinstance(fundo, PoolQueDizQuem) else None
        self._duracoes: list[float] = []
        self._pior_por_relogio: dict[str, float] = {}
        self._atrasos: list[float] = []
        self._maior_intervalo = 0.0
        self._tique_anterior: float | None = None

    def abrir(self, agora: float, previsto: float | None) -> None:
        if self._tique_anterior is not None:
            self._maior_intervalo = max(self._maior_intervalo, agora - self._tique_anterior)
        self._tique_anterior = agora
        if previsto is not None:
            self._atrasos.append(max(agora - previsto, 0.0))

    def registrar(self, duracao_s: float, relogios: list[str]) -> None:
        self._store.bump("poll.tique.medidos")
        if duracao_s > self._orcamento_s:
            self._store.bump("poll.tique.estouros")
        self._duracoes.append(duracao_s)
        for nome in relogios or ["entrada"]:
            if duracao_s > self._pior_por_relogio.get(nome, 0.0):
                self._pior_por_relogio[nome] = duracao_s
        if len(self._duracoes) >= JANELA_DO_MEDIDOR_DO_TIQUE:
            self._fechar_a_janela()

    def _do_atraso(self) -> dict[str, int]:
        medidas: dict[str, int] = {}
        if self._atrasos:
            ordenados = sorted(self._atrasos)
            p99 = ordenados[min(len(ordenados) - 1, int(len(ordenados) * 0.99))]
            medidas["poll.tique.atraso_p99_us"] = round(p99 * 1e6)
            medidas["poll.tique.atraso_pior_us"] = round(ordenados[-1] * 1e6)
        if self._maior_intervalo > 0.0:
            medidas["poll.tique.intervalo_pior_us"] = round(self._maior_intervalo * 1e6)
        for pool in (self._pool, self._fundo):
            if pool is not None:
                medidas.update(pool.colher_a_janela())
        self._atrasos.clear()
        self._maior_intervalo = 0.0
        return medidas

    def _fechar_a_janela(self) -> None:
        ordenadas = sorted(self._duracoes)
        p99 = ordenadas[min(len(ordenadas) - 1, int(len(ordenadas) * 0.99))]
        _gravar_medida(self._store, "poll.tique.p99_us", round(p99 * 1e6))
        _gravar_medida(self._store, "poll.tique.pior_us", round(ordenadas[-1] * 1e6))
        for nome, _periodo, _fase in RELOGIOS_LENTOS:
            _gravar_medida(
                self._store,
                f"poll.tique.relogio.{nome}",
                round(self._pior_por_relogio.get(nome, 0.0) * 1e6),
            )
        _gravar_medida(
            self._store,
            "poll.tique.relogio.entrada",
            round(self._pior_por_relogio.get("entrada", 0.0) * 1e6),
        )
        medidas = self._do_atraso()
        vigia = vigia_ativo()
        if vigia is not None:
            vigia.publicar(dict(medidas))
            medidas.update(vigia.medidas())
        for nome, valor in medidas.items():
            _gravar_medida(self._store, nome, valor)
        self._duracoes.clear()
        self._pior_por_relogio.clear()


_PACOTES_DO_SERVICO: tuple[str, ...] = tuple(
    f"hefesto_dualsense4unix.{nome}"
    for nome in ("core", "daemon", "integrations", "mods", "profiles", "utils")
)
_MODULOS_AVULSOS_DO_SERVICO: tuple[str, ...] = (
    "hefesto_dualsense4unix.app.actions.atos_da_bandeja",
    "hefesto_dualsense4unix.app.actions.atualizador",
    "hefesto_dualsense4unix.app.actions.external_controllers",
    "hefesto_dualsense4unix.app.actions.trigger_specs",
    "hefesto_dualsense4unix.app.actions.troca_no_fim_do_jogo",
    "hefesto_dualsense4unix.app.gui_prefs",
    "hefesto_dualsense4unix.broker.hidraw_broker",
)


def _importar_o_que_a_subida_usa() -> None:
    nomes = list(_MODULOS_AVULSOS_DO_SERVICO)
    for pacote in _PACOTES_DO_SERVICO:
        try:
            modulo = importlib.import_module(pacote)
        except Exception as exc:
            logger.warning("subida_nao_importou", modulo=pacote, err=str(exc))
            continue
        nomes += [
            achado.name
            for achado in pkgutil.walk_packages(
                modulo.__path__, f"{pacote}.",
                onerror=lambda nome: logger.warning("subida_nao_importou", modulo=nome),
            )
        ]
    for nome in nomes:
        try:
            importlib.import_module(nome)
        except Exception as exc:
            logger.warning("subida_nao_importou", modulo=nome, err=str(exc))


def _a_fabrica_do_supervisor() -> Callable[[Any], Any]:
    from hefesto_dualsense4unix.mods.supervisor import supervisor_do_servico

    return supervisor_do_servico


def _agendar_o_sinal_de_jogo(daemon: Any) -> None:
    tarefa = getattr(daemon, "_game_signal_task", None)
    if tarefa is not None and not tarefa.done():
        return
    daemon._game_signal_task = asyncio.create_task(
        _corpo_do_sinal_de_jogo(daemon), name="game_signal_tick"
    )


async def _corpo_do_sinal_de_jogo(daemon: Any) -> None:
    try:
        await daemon._sync_game_signal()
    except Exception as exc:
        logger.warning("game_signal_tique_falhou", err=str(exc))
    await _a_troca_que_o_jogo_adiou(daemon)


async def _a_troca_que_o_jogo_adiou(
    daemon: Any, *, relogio: Callable[[], float] = time.monotonic
) -> None:
    from hefesto_dualsense4unix.app.actions import troca_no_fim_do_jogo as troca

    try:
        if not await asyncio.to_thread(troca.troca_pendente):
            return
        espera = getattr(daemon, "_espera_da_troca", None)
        if espera is None:
            espera = troca.EsperaSemJogo()
            daemon._espera_da_troca = espera
        jogo = await asyncio.to_thread(troca._jogo_aberto, daemon)
        if not espera.fechou_de_vez(jogo, relogio()):
            return
        espera.zerar()
        itens = troca.colher_a_troca()
        if not itens:
            return
        try:
            await asyncio.to_thread(troca.disparar, itens)
        except Exception:
            troca.devolver_a_troca(itens)
            raise
    except Exception as exc:
        logger.warning("troca_no_fim_do_jogo_falhou", err=str(exc))


def _o_movimento_vai_ao_stick(daemon: Any, uniq: str | None) -> bool:
    from hefesto_dualsense4unix.core import roteador_de_movimento as roteador

    store = getattr(daemon, "store", None)
    if store is None:
        return False
    arranjo = roteador.da_peca(store, uniq, roteador.ativo(store))
    return arranjo is not None and roteador.virtual_aceso(arranjo)


ESPERA_DO_FIO_DA_ENTRADA_S: Final[float] = 0.25
ATRASO_DA_VOLTA_S: Final[float] = 0.016
INTERVALO_DO_AVISO_DE_ATRASO_S: Final[float] = 1.0
JANELA_DO_REPOUSO_S: Final[float] = 1.0
DESCANSO_DEPOIS_DE_S: Final[float] = 1.0
PASSO_DO_DESCANSO_S: Final[float] = 0.1


def _o_periodo_do_repouso(daemon: Any) -> float:
    hz = getattr(getattr(daemon, "config", None), "poll_hz", None)
    if isinstance(hz, (int, float)) and not isinstance(hz, bool) and hz > 0:
        return 1.0 / hz
    return 1.0 / DEFAULT_POLL_HZ


class _FioDaEntrada:
    __slots__ = (
        "_acordado", "_acordado_em", "_comecou", "_daemon", "_descansa", "_dito_em", "_em_volta",
        "_fio", "_laco", "_mexeu_em", "_onde", "_repouso_ate", "_ultima")

    def __init__(self, laco: asyncio.AbstractEventLoop, daemon: Any) -> None:
        self._laco = laco
        self._daemon = daemon
        self._acordado = threading.Event()
        self._acordado_em = self._comecou = self._ultima = self._mexeu_em = time.monotonic()
        self._descansa = False
        self._dito_em = self._repouso_ate = -math.inf
        self._em_volta: float | None = None
        self._onde: tuple[float, str] | None = None
        self._fio = threading.Thread(
            target=self._correr, name="hefesto-entrada", daemon=True)
        self._fio.start()

    def acordar(self) -> None:
        self._mexeu_em = time.monotonic()
        self._descansa = False
        self._tocar()

    def sair_do_descanso(self) -> None:
        if self._descansa:
            self.acordar()

    def _periodo(self) -> float:
        return PASSO_DO_DESCANSO_S if self._descansa else _o_periodo_do_repouso(self._daemon)

    def _ver_se_descansa(self) -> None:
        if self._ultima - self._mexeu_em < DESCANSO_DEPOIS_DE_S:
            self._descansa = False
            return
        self._descansa = True
        pode = False
        with contextlib.suppress(Exception):
            pode = a_entrega_pode_descansar(self._daemon)
        if not pode:
            self._descansa = False

    def _tocar(self) -> None:
        if not self._acordado.is_set():
            self._acordado_em = time.monotonic()
        self._acordado.set()

    def acordar_o_repouso(self) -> None:
        agora = time.monotonic()
        self._repouso_ate = agora + JANELA_DO_REPOUSO_S
        if agora - self._ultima >= self._periodo() / (1 if self._descansa else 2):
            self._tocar()

    def vivo(self) -> bool:
        return self._fio.is_alive()

    def olhar(self) -> None:
        desde = self._em_volta
        if self._acordado.is_set():
            desde = self._acordado_em if desde is None else desde
        if desde is None or self._onde is not None or time.monotonic() - desde <= ATRASO_DA_VOLTA_S:
            return
        quadro = sys._current_frames().get(self._fio.ident or -1)
        if quadro is not None:
            nome = Path(quadro.f_code.co_filename).name
            self._onde = (desde, f"{nome}:{quadro.f_lineno}:{quadro.f_code.co_name}")

    def _de_pe(self) -> bool:
        if self._laco.is_closed():
            return False
        parada = getattr(self._daemon, "_stop_event", None)
        return not (isinstance(parada, asyncio.Event) and parada.is_set())

    def _o_passo_que_vem(self) -> float:
        if self._descansa or getattr(self._daemon, "_retrato_da_navegacao", None) is None:
            return math.inf
        passo = _passo_do_cursor(self._daemon).proximo
        return passo if passo > self._comecou else math.inf

    def _correr(self) -> None:
        while self._de_pe():
            agora = time.monotonic()
            prazo, passo = math.inf, self._o_passo_que_vem()
            if agora < self._repouso_ate:
                prazo = self._ultima + self._periodo()
                prazo = min(prazo, passo)
            if self._acordado.wait(min(ESPERA_DO_FIO_DA_ENTRADA_S, max(0.0, prazo - agora))):
                self._acordado.clear()
                pedido = self._acordado_em
            elif time.monotonic() >= prazo:
                pedido = prazo
            else:
                continue
            self._em_volta = inicio = max(
                pedido, min(self._ultima + INTERVALO_MINIMO_DA_VOLTA_S, passo))
            cedo = inicio - time.monotonic()
            if cedo > 0:
                time.sleep(cedo)
            cpu = time.thread_time()
            self._comecou = time.monotonic()
            _volta_do_aperto(self._daemon)
            self._ultima, self._em_volta = time.monotonic(), None
            self._ver_se_descansa()
            onde, self._onde = self._onde, None
            self._dizer_o_atraso(self._ultima - inicio, time.thread_time() - cpu,
                                 onde[1] if onde and onde[0] in (pedido, inicio) else "")

    def _dizer_o_atraso(self, atraso: float, cpu: float, onde: str = "") -> None:
        quem = trava_da_entrada(self._daemon).levar_o_preso()
        cedo_demais = self._ultima - self._dito_em < INTERVALO_DO_AVISO_DE_ATRASO_S
        if atraso <= ATRASO_DA_VOLTA_S or cedo_demais:
            return
        self._dito_em = self._ultima
        sozinha = "a_volta" if cpu >= atraso / 2 else "gil"
        logger.warning("entrada_volta_atrasada", ms=round(atraso * 1000, 1),
                       cpu_ms=round(cpu * 1000, 1), quem=quem or sozinha, onde=onde)


class _OAperto:
    __slots__ = ("fio", "laco", "previsto")

    def __init__(self, laco: asyncio.AbstractEventLoop, daemon: Any = None) -> None:
        from hefesto_dualsense4unix.core.evdev_reader import definir_o_despertador
        from hefesto_dualsense4unix.integrations.virtual_pad import definir_quem_tira_do_descanso

        self.laco = laco
        self.previsto: float | None = None
        self.fio = _FioDaEntrada(laco, daemon)
        vigia = vigia_ativo()
        if vigia is not None:
            vigia.olhar_tambem("entrada", self.fio.olhar)
        definir_o_despertador(
            self.fio.acordar, lambda uniq: _o_movimento_vai_ao_stick(daemon, uniq))
        definir_quem_tira_do_descanso(self.fio.sair_do_descanso)

    def levar_o_previsto(self) -> float | None:
        previsto, self.previsto = self.previsto, None
        return previsto


def _o_aperto_do_laco(daemon: Any) -> _OAperto:
    laco = asyncio.get_running_loop()
    aperto = getattr(daemon, "_o_aperto_do_laco", None)
    if not isinstance(aperto, _OAperto) or aperto.laco is not laco or not aperto.fio.vivo():
        aperto = _OAperto(laco, daemon)
        daemon._o_aperto_do_laco = aperto
    return aperto


async def _esperar_o_tique(daemon: Any, stop_event: asyncio.Event, timeout: float) -> None:
    aperto = _o_aperto_do_laco(daemon)
    aperto.previsto = aperto.laco.time() + timeout
    await asyncio.wait_for(stop_event.wait(), timeout=timeout)


def _o_primario_agora(daemon: Any, estado: Any) -> tuple[Any, frozenset[str]]:
    leitor = getattr(daemon.controller, "_evdev", None)
    if leitor is None or not leitor.is_available():
        return estado, daemon._evdev_buttons_once()
    snap = leitor.snapshot()
    fresco = replace(estado, **{
        campo: getattr(snap, de, getattr(estado, campo)) for campo, de in _O_QUE_O_LEITOR_DA})
    return fresco, frozenset(snap.buttons_pressed)


_O_QUE_O_LEITOR_DA: Final = (
    ("l2_raw", "l2_raw"), ("r2_raw", "r2_raw"), ("raw_lx", "lx"), ("raw_ly", "ly"),
    ("raw_rx", "rx"), ("raw_ry", "ry"))


def _dizer_as_demoras(so: Callable[[str], bool] | None = None) -> None:
    from hefesto_dualsense4unix.core.demora_do_aperto import DEMORAS
    from hefesto_dualsense4unix.core.formas_do_endereco import mascarar_endereco

    for linha in DEMORAS.entregue(so):
        linha["controle"] = mascarar_endereco(linha["controle"]) or linha["controle"]
        logger.info("aperto_ate_o_jogo_minuto", **linha)


def _o_primario_da_demora(daemon: Any) -> str:
    from hefesto_dualsense4unix.core.demora_do_aperto import chave_do_leitor

    return chave_do_leitor(getattr(getattr(daemon, "controller", None), "_evdev", None))


def _volta_do_aperto(daemon: Any) -> None:
    if time.monotonic() < getattr(daemon, "_input_ready_at", 0.0):
        from hefesto_dualsense4unix.core.demora_do_aperto import DEMORAS

        DEMORAS.descartar()
        return
    from hefesto_dualsense4unix.daemon.subsystems.coop import get_coop_manager
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import dispatch_gamepad

    with passos_do_daemon(daemon, "entrada").isolado("volta"):
        daemon.store.bump("poll.volta_do_aperto")
        get_coop_manager(daemon).forward_all(manter=False)
        estado = getattr(daemon, "_last_state", None)
        if (
            daemon._gamepad_device is not None
            and estado is not None
            and daemon.controller.is_connected()
        ):
            estado, botoes = _o_primario_agora(daemon, estado)
            dispatch_gamepad(daemon, estado, botoes, manter=False)
            _dizer_as_demoras()
        elif _navegar_no_fio(daemon, estado):
            _dizer_as_demoras()
        else:
            primario = _o_primario_da_demora(daemon)
            _dizer_as_demoras(lambda c: c != primario)


def _as_maos_do_primario(
    daemon: Any, botoes: frozenset[str], estado: Any,
) -> tuple[frozenset[str], int, int]:
    botoes = botoes | botoes_do_edge_no_estado(estado)
    emu, l2, r2 = botoes, estado.l2_raw, estado.r2_raw
    gerente = getattr(daemon, "_hotkey_manager", None)
    if gerente is not None:
        quem = primary_identity(daemon)
        bloqueados = gerente.combo_buttons_active(botoes, de=quem, gatilhos=(l2, r2))
        if bloqueados:
            emu = botoes - bloqueados
        l2, r2 = sem_o_eixo_do_gesto(daemon, quem, botoes, (l2, r2), l2, r2)
    navegacao = getattr(daemon, "_navegacao_interna", None)
    if navegacao is not None:
        emu = navegacao.calar_o_alt_tab(emu, mouse_ligado=daemon.config.mouse_emulation_enabled)
    return emu, l2, r2


class _PassoDoCursor:
    __slots__ = ("proximo",)

    def __init__(self) -> None:
        self.proximo = -math.inf

    def vez(self, agora: float, periodo: float) -> bool:
        if agora < self.proximo:
            return False
        self.proximo = max(self.proximo + periodo, agora + periodo / 2)
        return True


def _passo_do_cursor(daemon: Any) -> _PassoDoCursor:
    passo = getattr(daemon, "_passo_do_cursor", None)
    if not isinstance(passo, _PassoDoCursor):
        passo = _PassoDoCursor()
        daemon._passo_do_cursor = passo
    return passo


def _largar_a_navegacao(daemon: Any) -> None:
    if getattr(daemon, "_retrato_da_navegacao", None) is None:
        return
    with trava_da_entrada(daemon):
        daemon._retrato_da_navegacao = None
        esquecer_as_pecas_do_edge_do_primario(daemon)


def _navegar_no_tique(
    daemon: Any, state: Any, emu_buttons: frozenset[str], gatilhos: tuple[int, int],
    retrato: Any, passos: Any,
) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import a_entrega_acordou
    from hefesto_dualsense4unix.daemon.subsystems.mouse import entregar_a_navegacao, o_dedo_no_toque
    from hefesto_dualsense4unix.integrations.virtual_pad import tirar_do_descanso

    with trava_da_entrada(daemon):
        mudou = getattr(daemon, "_retrato_da_navegacao", None) != retrato
        daemon._retrato_da_navegacao = retrato
    if mudou or o_dedo_no_toque(daemon):
        tirar_do_descanso()
    if a_entrega_acordou(daemon):
        return
    esquecer_as_pecas_do_edge_do_primario(daemon)
    entregar_a_navegacao(daemon, state, emu_buttons, gatilhos, retrato, passos)
    if daemon._mouse_device is not None and retrato.ativa:
        _dizer_as_demoras(_o_primario_da_demora(daemon).__eq__)


def _navegar_no_fio(daemon: Any, estado: Any) -> bool:
    from hefesto_dualsense4unix.daemon.subsystems.mouse import (
        botoes_com_os_gatilhos,
        entregar_a_navegacao,
    )
    from hefesto_dualsense4unix.daemon.subsystems.poll import com_os_acionadores_nas_maos

    if getattr(daemon, "_retrato_da_navegacao", None) is None or estado is None:
        return False
    if not daemon.controller.is_connected():
        return False
    with trava_da_entrada(daemon):
        retrato = daemon._retrato_da_navegacao
        if retrato is None:
            return False
        estado, botoes = _o_primario_agora(
            daemon, com_as_pecas_do_edge_de_agora(daemon, estado))
        botoes, estado = com_os_acionadores_nas_maos(daemon, botoes, estado)
        emu, l2, r2 = _as_maos_do_primario(daemon, botoes, estado)
        emu = botoes_com_os_gatilhos(emu, l2, r2)
        cursor = _passo_do_cursor(daemon).vez(time.monotonic(), _o_periodo_do_repouso(daemon))
        entregar_a_navegacao(
            daemon, estado, emu, (l2, r2), retrato, passos_do_daemon(daemon, "entrada"),
            cursor=cursor)
    return True


def _o_pad_do_jogo_volta_no_boot(daemon: Any, perfil_do_boot: str | None) -> bool:
    from hefesto_dualsense4unix.daemon.connection import o_jogo_que_o_boot_restaura

    perfil = o_jogo_que_o_boot_restaura(
        getattr(daemon, "store", None), appid_em_cena=getattr(daemon, "appid_em_cena", None)
    )
    mode = _o_modo_do_jogo_sem_arme(perfil, getattr(perfil, "mode", None))
    if getattr(mode, "kind", None) != "gamepad":
        return False
    daemon.config.gamepad_emulation_enabled = True
    daemon.config.mouse_emulation_enabled = False
    logger.info("o_pad_do_jogo_volta_no_boot", perfil=perfil_do_boot)
    return True


def _assentar_depois_da_coleta_cheia(fase: str, dados: dict[str, Any]) -> None:
    if fase == "stop" and dados.get("generation") == 2:
        gc.freeze()


def _assentar_a_memoria() -> None:
    gc.collect()
    gc.freeze()
    if _assentar_depois_da_coleta_cheia not in gc.callbacks:
        gc.callbacks.append(_assentar_depois_da_coleta_cheia)


def _soltar_a_memoria() -> None:
    while _assentar_depois_da_coleta_cheia in gc.callbacks:
        gc.callbacks.remove(_assentar_depois_da_coleta_cheia)
    gc.unfreeze()


def _dizer_pronto() -> None:
    _assentar_a_memoria()
    if sd_notify.pronto():
        logger.info("servico_pronto_avisado")


async def _dizer_pronto_depois_de(partida: Awaitable[None]) -> None:
    await partida
    _dizer_pronto()


def _dizer_parando_e_soltar(parada: asyncio.Event) -> None:
    sd_notify.parando()
    parada.set()


def _o_p1_fora_do_par_sem_caminho(daemon: Any, flavor_do_jogo: str) -> bool:
    from hefesto_dualsense4unix.daemon.subsystems.external_mask import vpad_ficou_para_tras

    if getattr(daemon.config, "gamepad_caminho", None):
        return True
    device = getattr(daemon, "_gamepad_device", None)
    return device is not None and vpad_ficou_para_tras(
        getattr(device, "flavor", None), primary_identity(daemon), flavor_do_jogo,
        vpad=device, caminho=None,
    )


def _os_pads_virtuais(daemon: Any) -> list[Any]:
    vpads: list[Any] = []
    primary = getattr(daemon, "_gamepad_device", None)
    if primary is not None:
        vpads.append(primary)
    players = getattr(getattr(daemon, "_coop_manager", None), "_players", None)
    if isinstance(players, dict):
        for player in players.values():
            vpad = getattr(player, "vpad", None)
            if vpad is not None:
                vpads.append(vpad)
    return vpads


def _os_pads_por_alvo(daemon: Any) -> dict[str, Any]:
    pads: dict[str, Any] = {}
    primary = getattr(daemon, "_gamepad_device", None)
    if primary is not None:
        pads[primary_identity(daemon) or "#p1"] = primary
    players = getattr(getattr(daemon, "_coop_manager", None), "_players", None)
    if isinstance(players, dict):
        for indice, player in enumerate(list(players.values())):
            vpad = getattr(player, "vpad", None)
            if vpad is None:
                continue
            identidade = getattr(player, "identity", None)
            chave = identidade if isinstance(identidade, str) and identidade else f"#{indice}"
            pads[chave if chave not in pads else f"#{indice}"] = vpad
    return pads


def _so_o_pad(inputs: dict[str, Any], raw: str) -> str | None:
    from hefesto_dualsense4unix.daemon.subsystems.game_signal import classify

    pad = inputs.get("processo_no_pad")
    if raw != "game" or not pad:
        return None
    return pad if classify(**{**inputs, "processo_no_pad": None}) != "game" else None


def ha_jogo_em_cena(daemon: Any) -> bool:
    if getattr(daemon, "display_authority", None) == "game":
        return True
    appid = getattr(daemon, "appid_em_cena", None)
    return isinstance(appid, int) and not isinstance(appid, bool) and appid > 0


__all__ = [
    "AUTO_DEBOUNCE_SEC",
    "BATTERY_DEBOUNCE_SEC",
    "BATTERY_DELTA_THRESHOLD_PCT",
    "BATTERY_MIN_INTERVAL_SEC",
    "DEFAULT_POLL_HZ",
    "FIOS_DE_CADA_CONTROLE",
    "FIOS_DE_PASSAGEM",
    "FIOS_FIXOS_DO_SERVICO",
    "RUMBLE_POLICY_MULT",
    "TETO_DE_FIOS_EM_REPOUSO",
    "VAGAS_DO_LACO",
    "BatteryDebouncer",
    "Daemon",
    "DaemonConfig",
    "ExecutorDoLaco",
    "FiosDeUmDono",
    "TetoDeFios",
    "dono_do_fio",
    "fios_sem_dono",
    "linha_do_teto_de_fios",
    "os_fios_que_cresceram",
]


TETO_DO_SONO_SEM_CONTROLE_S: Final[float] = 1.0


def _o_laco_ve_a_conexao(daemon: Any) -> bool:
    from hefesto_dualsense4unix.daemon.connection import o_laco_ve_a_conexao

    return o_laco_ve_a_conexao(daemon)


def _o_proximo_relogio(relogios: _RelogiosLentos) -> float | None:
    return min(relogios._proximo.values(), default=None)


def _ha_quem_servir_sem_controle(daemon: Any) -> bool:
    from hefesto_dualsense4unix.daemon.subsystems.coop import get_coop_manager
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
        a_ponte_tem_acionador_aberto,
        o_p1_que_nasce,
    )

    try:
        jogadores = get_coop_manager(daemon).player_count()
    except Exception:
        logger.debug("laco_sem_controle_sem_o_coop", exc_info=True)
        return True
    return (
        jogadores > 1
        or a_ponte_tem_acionador_aberto(daemon)
        or o_p1_que_nasce(daemon) is not None
    )


def _a_espera_sem_controle(
    daemon: Any, relogios: _RelogiosLentos, agora: float, period: float
) -> float:
    if _ha_quem_servir_sem_controle(daemon):
        return period
    proximo = _o_proximo_relogio(relogios)
    falta = TETO_DO_SONO_SEM_CONTROLE_S if proximo is None else proximo - agora
    return min(TETO_DO_SONO_SEM_CONTROLE_S, max(period, falta))


async def _esperar_o_relogio(daemon: Any, stop_event: asyncio.Event, timeout: float) -> bool:
    from hefesto_dualsense4unix.daemon.connection import o_sinal_da_mesa

    sinal = o_sinal_da_mesa(daemon)
    if not sinal.is_set():
        aperto = _o_aperto_do_laco(daemon)
        aperto.previsto = aperto.laco.time() + timeout
        esperas = {asyncio.ensure_future(stop_event.wait()), asyncio.ensure_future(sinal.wait())}
        try:
            await asyncio.wait(esperas, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for espera in esperas:
                espera.cancel()
        if sinal.is_set():
            aperto.previsto = None
    sinal.clear()
    return stop_event.is_set()


PASSOS_DOS_NOS_VIRTUAIS = ("mouse", "gamepad", "keyboard")


async def _a_acl_do_login_antes_do_primeiro_no(daemon: Any) -> None:
    from hefesto_dualsense4unix.integrations.a_acl_do_login import (
        NOS_DO_LOGIN,
        PRAZO_DA_ACL_DO_LOGIN_S,
        esperar_a_acl_do_login,
    )

    na_frente = await asyncio.to_thread(
        esperar_a_acl_do_login, NOS_DO_LOGIN, PRAZO_DA_ACL_DO_LOGIN_S
    )
    parada = daemon._stop_event
    if parada is not None:
        daemon._o_olhar_da_acl = asyncio.get_running_loop().create_task(
            _os_nos_virtuais_seguem_a_frente(daemon, parada, na_frente), name="a_acl_do_login"
        )


async def _os_nos_virtuais_seguem_a_frente(
    daemon: Any, parada: asyncio.Event, na_frente: bool
) -> None:
    from hefesto_dualsense4unix.integrations.a_acl_do_login import NOS_DO_LOGIN, olhar_a_frente

    async def _na_borda(chegou: bool) -> None:
        if chegou:
            await _os_nos_virtuais_quando_a_acl_chegar(daemon)
        else:
            await _os_nos_virtuais_quando_a_acl_sair(daemon)

    await olhar_a_frente(NOS_DO_LOGIN, parada, _na_borda, estava_na_frente=na_frente)


async def _os_nos_virtuais_quando_a_acl_chegar(daemon: Any) -> None:
    from hefesto_dualsense4unix.daemon.subsystems import SUBSYSTEM_REGISTRY

    teclado_antes = getattr(daemon, "_keyboard_device", None)
    mouse_antes = getattr(daemon, "_mouse_device", None)
    subidos: list[str] = []
    for passo in SUBSYSTEM_REGISTRY:
        partida = passo.partida
        if passo.nome not in PASSOS_DOS_NOS_VIRTUAIS or partida is None:
            continue
        if passo.quando is not None and not passo.quando(daemon.config):
            continue
        try:
            resultado = partida(daemon)
            if inspect.isawaitable(resultado):
                await resultado
        except Exception as exc:
            logger.warning("acl_do_login_passo_falhou", passo=passo.nome, err=str(exc))
            continue
        subidos.append(passo.nome)
    from hefesto_dualsense4unix.daemon.subsystems.mouse import (
        reerguer_os_cursores_do_toque,
        trocar_a_tabela_no_jogo,
    )

    try:
        subidos += reerguer_os_cursores_do_toque(daemon)
    except Exception as exc:
        logger.warning("acl_do_login_cursor_nao_voltou", err=str(exc))
    try:
        trocar_a_tabela_no_jogo(daemon, daemon._perfil_do_arranjo())
    except Exception as exc:
        logger.warning("acl_do_login_tabela_nao_voltou", err=str(exc))
    if (teclado_antes is None and getattr(daemon, "_keyboard_device", None) is not None) or (
            mouse_antes is None and getattr(daemon, "_mouse_device", None) is not None):
        daemon._levar_a_tabela_ao_teclado_novo()
    logger.info("acl_do_login_chegou_depois", passos=subidos)


async def _os_nos_virtuais_quando_a_acl_sair(daemon: Any) -> None:
    from hefesto_dualsense4unix.daemon.subsystems import SUBSYSTEM_REGISTRY

    config = daemon.config
    antes = dict(getattr(config, "__dict__", {}))
    parados: list[str] = []
    try:
        for passo in SUBSYSTEM_REGISTRY:
            parada = passo.parada
            if passo.nome not in PASSOS_DOS_NOS_VIRTUAIS or parada is None:
                continue
            try:
                resultado = parada(daemon)
                if inspect.isawaitable(resultado):
                    await resultado
            except Exception as exc:
                logger.warning("acl_do_login_parada_falhou", passo=passo.nome, err=str(exc))
                continue
            parados.append(passo.nome)
    finally:
        for nome, valor in antes.items():
            if getattr(config, nome, valor) is not valor:
                setattr(config, nome, valor)
        _os_pares_privados_saem(daemon)
    logger.info("acl_do_login_saiu", passos=parados)


def _os_pares_privados_saem(daemon: Any) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import _largar_o_p1_que_nasce
    from hefesto_dualsense4unix.daemon.subsystems.mouse import soltar_o_touchpad_do_desktop

    fechos = [functools.partial(_largar_o_p1_que_nasce, daemon),
              functools.partial(soltar_o_touchpad_do_desktop, daemon, destruir=True)]
    for nome, verbo in (("_coop_manager", "desmontar_na_saida_da_frente"),
                        ("_tabela_no_jogo", "fechar"), ("_motor_acessivel", "fechar"),
                        ("_big_picture", "parar")):
        fechar = getattr(getattr(daemon, nome, None), verbo, None)
        if callable(fechar):
            fechos.append(fechar)
    for fechar in fechos:
        try:
            fechar()
        except Exception as exc:
            logger.warning("acl_do_login_par_privado_nao_fechou", err=str(exc))
