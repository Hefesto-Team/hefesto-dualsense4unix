"""Ciclo de vida do daemon: orquestrador slim (ADR-015)."""
from __future__ import annotations

import asyncio
import contextlib
import contextvars
import functools
import importlib
import inspect
import math
import os
import pkgutil
import signal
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
from hefesto_dualsense4unix.core.numeros_da_sony import ROUPA_PADRAO, roupa_normalizada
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
    ancorar_o_p1_no_aparelho,
    andar_os_acionadores,
    depois_do_p1,
    fechar_o_p1_que_nasceu,
    primary_identity,
    reconciliar_as_mascaras,
    seguir_o_p1_uma_vez,
    sem_o_eixo_do_gesto,
    soltar_o_que_o_controle_segurava,
    vestir_a_roupa,
)
from hefesto_dualsense4unix.daemon.subsystems.navegacao_interna import uso_geral_vale
from hefesto_dualsense4unix.daemon.subsystems.poll import (
    BATTERY_DEBOUNCE_SEC,
    BATTERY_DELTA_THRESHOLD_PCT,
    BATTERY_MIN_INTERVAL_SEC,
    BatteryDebouncer,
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
    rodar_no_fundo,
    vigia_ativo,
)
from hefesto_dualsense4unix.integrations.uinput_mouse import (
    DEFAULT_MOUSE_SPEED,
    DEFAULT_SCROLL_SPEED,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.maquina import MaquinaConfig
from hefesto_dualsense4unix.utils.xdg_paths import fake_mode_enabled

if TYPE_CHECKING:
    from hefesto_dualsense4unix.daemon.launch_env import MarcaDoEscritor

logger = get_logger(__name__)

INPUT_GRACE_SEC: float = 0.3

EVDEV_WATCHDOG_SEC: float = 2.0

GRAB_RECONCILE_SEC: float = 2.0

EXTERNAL_TICK_TIMEOUT_SEC: float = 10.0

EXTERNAL_TICK_MAX_TIMEOUTS: int = 2


RumblePolicy = Literal["economia", "balanceado", "max", "auto", "custom"]
RUMBLE_POLICIES: tuple[str, ...] = get_args(RumblePolicy)


def _o_par_do_pad(mode: Any | None) -> tuple[str | None, str]:
    """``(caminho, máscara)`` do pad: os da seção, e sem máscara, a do dono da regra
    (``par_da_secao_do_gamepad``: o DualSense em todo computador); sem seção, a da máquina."""
    from hefesto_dualsense4unix.integrations import virtual_pad as vp

    if mode is None:
        return None, _mascara_da_maquina()
    caminho = vp.normalizar_caminho(getattr(mode, "caminho", None))
    pedida = vp.normalizar_modo(getattr(mode, "gamepad_flavor", None))
    return caminho, pedida or vp.par_da_secao_do_gamepad(caminho, None)[1]


def _caminho_vivo(daemon: Any) -> str | None:
    """O caminho em que o vpad do P1 está AGORA — ``None`` sem vpad."""
    from hefesto_dualsense4unix.integrations.virtual_pad import caminho_resolvido

    device = getattr(daemon, "_gamepad_device", None)
    if device is None:
        return None
    return caminho_resolvido(
        getattr(getattr(daemon, "config", None), "gamepad_caminho", None),
        getattr(device, "flavor", None),
    )


def _caminho_do_dono(daemon: Any, motivo: str) -> str | None:
    """O modo da sessão para um restart que não escolhe modo, e o nome dele."""
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import nomear_o_restart

    return nomear_o_restart(daemon, motivo)


def _velocidades_ou_as_da_sessao(
    speed: int | None, scroll: int | None
) -> tuple[int | None, int | None]:
    """``(speed, scroll_speed)`` do perfil; o que faltar sai do computador, e depois da sessão."""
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
    """O ``mode`` que vale (`profiles.manager.o_modo_do_jogo_sem_mode`), na máscara da máquina.

    O jogo aberto por fora do lançador não arma a ponte, e o perfil sem ``mode`` herdava o
    modo em vigor, a Navegação fora do jogo.
    """
    from hefesto_dualsense4unix.profiles.manager import o_modo_do_jogo_sem_mode

    return o_modo_do_jogo_sem_mode(profile, mode, _mascara_da_maquina)


def _o_jogo_sem_mode_ganha_o_estilo(daemon: Any, mode: Any | None) -> bool:
    """O perfil sem ``mode`` ganha o do estilo, no modo e no mouse; o Nativo do usuário fica."""
    return mode is None and not (
        daemon._native_mode
        and getattr(daemon.store, "native_mode_origin", None) != "profile"
    )


def _o_modo_do_perfil_do_boot(
    store: Any = None, *, appid_em_cena: int | None = None,
) -> tuple[str | None, str | None, str | None]:
    """``(caminho, máscara, nome)`` do perfil que o boot restaura (:func:`_o_par_do_pad`)."""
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
    """O appid do jogo pela evidência do sinal: o marcador vivo, ou o processo."""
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
    """A trava do lançamento acaba aqui, e o diário diz por quê (`motivo`).

    O dono das duas solturas do sinal: a borda `game -> daemon`
    (`MOTIVO_DA_AUTORIDADE`) e o lançamento que acabou sem o jogo
    (`MOTIVO_DO_LANCAMENTO_QUE_CAIU`). A do lançamento seguinte
    (`launch_env._soltar_a_trava_do_lancamento`) fica fora: a trava nova nasce
    logo depois da antiga.
    """
    travado = getattr(daemon, "_pad_travado_pelo_lancamento", None)
    if travado is None:
        return
    with contextlib.suppress(Exception):
        daemon._pad_travado_pelo_lancamento = None
    logger.info("pad_do_lancamento_destravado", motivo=motivo,
                appid=travado[0] if isinstance(travado, tuple) and travado else None)
    if roupa_normalizada(getattr(daemon, "roupa_do_pad", None)) != ROUPA_PADRAO:
        try:
            vestir_a_roupa(daemon, ROUPA_PADRAO)
        except Exception as exc:
            logger.warning("roupa_nao_voltou_ao_edge", motivo=motivo, err=str(exc))


def _o_lancamento_da_trava_acabou(daemon: Any, inputs: dict[str, Any]) -> bool:
    """O lançamento que armou a trava acabou sem o jogo abrir? Na dúvida, não.

    Só é «acabou» quando o marcador lido é o DESTA trava (mesmo appid e mesmo
    epoch), o lançamento dele tem fim provado (o PID do wrapper morto, ou a saída
    anotada para o mesmo PID) e a varredura não vê processo de jogo com o appid
    do marcador. Marcador de outro lançamento, sem PID, ilegível, ou jogo vivo pela
    varredura: a trava fica. A janela de 900 s do `wrapper_game_running` não
    entra: o marcador velho com o PID vivo e sem saída é o jogo de janela sem
    classe que ainda roda, não um lançamento que acabou.
    """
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
    """A máscara que O usuário escolheu para a máquina, ou a de fábrica da sessão.

    A-MASCARA-SEGUE-O-ESTADO-01 (25/09/2026). É o que o jogo sem opinião de
    máscara veste. O flag só é escrito por gesto do usuário que diz a máscara (ponto
    2 da MASCARA-CONTAGIO-01), então é a escolha do usuário e nunca a de um jogo.
    Sem flag, vale o `DaemonConfig.gamepad_flavor` (`dualsense`), e não o
    `normalize_flavor(None)`: o `DEFAULT_FLAVOR` daquele módulo é o `xbox`
    legado, e foi medindo que isso apareceu. Lido do disco a cada ativação,
    para um gesto novo do usuário valer no perfil seguinte sem reiniciar nada.
    """
    from hefesto_dualsense4unix.integrations.uinput_gamepad import resolver_flavor
    from hefesto_dualsense4unix.utils.session import load_gamepad_emulation

    try:
        _ligado, do_disco = load_gamepad_emulation()
    except Exception:
        do_disco = None
    escolhida = resolver_flavor(do_disco) if do_disco else None
    return escolhida or DaemonConfig.gamepad_flavor


def _a_maquina_deixa_o_pad_ligado() -> bool:
    """A preferência do usuário, no disco, é o pad virtual LIGADO? Nunca levanta."""
    from hefesto_dualsense4unix.utils.session import load_gamepad_preference

    try:
        ligado, _flavor = load_gamepad_preference()
    except Exception:
        return False
    return ligado is True


def _o_ramo_do_pad(
    daemon: Any, mode: Any | None, *, profile: Any | None, origin: str
) -> str:
    """O pad de pé no par da seção (:func:`_o_par_do_pad`): `None` é a máscara da máquina."""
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
    """A máscara do modo único que a sessão vale agora."""
    from hefesto_dualsense4unix.integrations.uinput_gamepad import resolver_flavor

    vale = getattr(getattr(daemon, "config", None), "gamepad_flavor", None)
    return (resolver_flavor(vale) if vale else None) or DaemonConfig.gamepad_flavor


def _o_p1_vestiria(daemon: Any, flavor_do_jogo: str) -> str:
    """A máscara que o boneco do P1 vestiria com `flavor_do_jogo` (a do modo único)."""
    from hefesto_dualsense4unix.daemon.subsystems.external_mask import mascara_efetiva
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import primary_identity

    return mascara_efetiva(primary_identity(daemon), flavor_do_jogo)


def _canal_mudaria(daemon: Any, caminho: str | None) -> bool:
    """Pedir `caminho` agora trocaria o CANAL do vpad do P1 (uhid ↔ uinput)?"""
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
    """O socket de conversa não abriu: o daemon não deve ficar no ar sem ele."""

    def __init__(self, caminho: Path, erro: BaseException) -> None:
        self.caminho = caminho
        self.erro = erro
        super().__init__(f"o socket {caminho} não abriu: {erro}")

    def recado(self) -> str:
        """O quê, por quê e o que fazer, para o terminal e o diário."""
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
    """O arquivo de máscaras vira o modo do perfil que grava; lê e grava o disco, fora do laço."""
    from hefesto_dualsense4unix.daemon.subsystems.external_mask import (
        o_arquivo_de_mascaras_vira_o_modo,
    )
    from hefesto_dualsense4unix.profiles.manager import nome_do_perfil_que_grava

    o_arquivo_de_mascaras_vira_o_modo(
        nome_do_perfil_que_grava(getattr(store, "active_profile", None))
    )


def _o_caminho_global_do_usuario() -> str | None:
    """O caminho global gravado, com o vazamento devolvido; lê e grava o disco, fora do laço."""
    from hefesto_dualsense4unix.utils.session import load_gamepad_caminho_com_origem

    return _a_escolha_do_usuario_sem_o_vazamento(*load_gamepad_caminho_com_origem())


def _a_preferencia_do_pad(daemon: Any, *, vazio: Any = None) -> Any:
    """A preferência persistida do pad, do caderno do tique; `vazio` é a que a subida leu."""
    from hefesto_dualsense4unix.daemon.caderno_do_tique import no_caderno
    from hefesto_dualsense4unix.utils.session import load_gamepad_preference

    return no_caderno(
        daemon, "preferência do pad", None, load_gamepad_preference,
        periodo_s=PERIODO_DA_PREFERENCIA_DO_PAD_S, vazio=vazio)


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
    ps_button_action: Literal["steam", "none", "custom"] = "steam"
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
    plugins_enabled: bool = False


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
    """A máscara do usuário lida do disco, com o `xbox` do vazamento devolvido.

    MASCARA-CONTAGIO-01, ponto 3, 21/09/2026 — **irmã exata de
    :func:`_a_escolha_do_usuario_sem_o_vazamento`, logo abaixo**, no outro eixo. A
    ordem de 19/09 nomeava os dois: tudo DualSense e tudo ligado, a máscara
    DualSense por padrão, e o vazamento como a preocupação a curar.


    O `gamepad_emulation.flag` da máquina do usuário diz `xbox` — e não por escolha
    do usuário para todos os jogos. Os pontos 1 e 2 desta sprint fecharam as DUAS
    portas que o escreviam sem pedido: o perfil do Future Knight promovendo a
    máscara dele a padrão da máquina, e o chip «Sony DualSense» re-carimbando o
    valor da memória a cada clique. O arquivo ficou com um valor que ninguém
    pediu, e todo controle sem entrada no registro nasce dele.

    **SÓ O VALOR QUE O VAZAMENTO ESCREVE É DEVOLVIDO**, e a assimetria é a
    mesma da irmã: `xbox` é a única máscara que as duas portas carimbavam sem
    pedido, e é a que tira giroscópio, acelerômetro e touchpad do jogo. Um
    `dualsense` no arquivo não precisa de conserto — já é o default.

    **QUEM ESCREVE `xbox` AQUI É A ESCOLHA DO USUÁRIO**: desde a
    D-2710-O-MODO-E-UM-SO-PARA-TODOS-OS-CONTROLES o modo é um par (caminho, máscara),
    e o escritor único (`Daemon.escolher_o_modo_unico`) leva a máscara junto, do chip,
    do PS + L3, do PS + R3 e da CLI. O que esta migração devolve é só o valor de antes
    da marca.

    **UMA VEZ, e não a cada boot**, pela marca `MARCA_DA_MASCARA_DEVOLVIDA`
    (O-MODO-XBOX-NAO-E-QUEDA-02, 27/09/2026). Até ali a docstring dizia que a
    volta seguinte lia `dualsense` e não fazia nada, e isso só valia enquanto
    o usuário não escolhesse Xbox: com a escolha, cada boot a desfazia.
    """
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
    """A escolha do usuário lida do disco, com o `xbox` do vazamento devolvido."""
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
    """Pendência ÚNICA da seção `mode` adiada pelo lock de gesto manual (R-03).

    Sempre SOBRESCRITA, nunca enfileirada: se dois perfis forem ativados dentro
    da mesma janela de lock, quem vale é o último — enfileirar aplicaria um modo
    que já não corresponde ao perfil ativo.

    A variante "não gravar `_current_profile` no autoswitch para ele tentar de
    novo" foi REJEITADA na consolidação da auditoria: com o poll de 2 Hz a variante
    faria `_activate` rodar ~60x em 30 s, reescrevendo gatilhos/LEDs e
    `reset_output_overrides` a cada tick — exatamente o flap que o MISC-08
    removeu. Aqui a ativação é commitada normalmente e só o `mode` fica
    pendente, drenado UMA vez pelo `_poll_loop`.

    Por que SÓ o `mode` tem pendência (e mouse/supressão/política de rumble
    apenas REPORTAM o adiamento): `mode` é o eixo que a usuária sente — máscara
    do vpad e co-op, o que faz o jogo funcionar a 4 — e o único cuja perda dura
    a sessão inteira. Um retry por eixo multiplicaria os caminhos assíncronos
    capazes de mexer no estado do controle sem gesto do usuário; os outros três voltam
    a ser avaliados na próxima ativação de perfil, que é barata e frequente.

    Campos:
      - `carimbo_manual` — valor de `_emu_manual_ts` na criação. Se o carimbo
        MUDAR, houve gesto manual NOVO (mais recente que o perfil) e a pendência
        é descartada: a última palavra é de produto, não do perfil de meia hora atrás.
      - `nao_antes_de` — `carimbo_manual + MANUAL_PROFILE_LOCK_SEC`; antes disso
        o lock ainda protege o gesto do usuário.
      - `esperando_jogo` — dedupe do log de espera (o dreno roda a ~1 Hz).
    """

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
    """O modo jogo que o SINAL DE JOGO ligou, sem perfil nenhum (MODO-01/B3)."""

    ligou_gamepad: bool
    dono_anterior: str | None
    wm_class: str


MODO_NATIVO: Final = "nativo"
MODO_DUALSENSE: Final = "dualsense"
MODO_XBOX: Final = "xbox"
MODO_NAVEGACAO: Final = "navegacao"
MODO_STEAM_INPUT: Final = "steam_input"
ESTILO_NATIVO: Final = "nativo"


def modo_do_pad(vpad: Any) -> str:
    """O modo em que o controle está, pelo pad virtual que o jogo vê."""
    if vpad is None:
        return MODO_NATIVO
    backend = getattr(vpad, "backend", None)
    if backend == "uhid":
        return MODO_DUALSENSE
    if backend == "uinput":
        return MODO_XBOX
    return MODO_NATIVO


def modo_do_controle(
    daemon: Any, vpad: Any, *, estilo: str | None = None,
    steam_input: frozenset[int] = frozenset(),
) -> str:
    """O modo da aba Jogar: a pergunta única do Nativo, que só o chip e o estilo Nativo respondem.

    O estilo Nativo só vale com o jogo em cena. Pad nenhum com o Modo Nativo ligado é o chip Nativo,
    ou o Steam Input quando o jogo está na lista; pad nenhum com ele desligado é a Navegação.
    """
    if estilo == ESTILO_NATIVO and ha_jogo_em_cena(daemon):
        return MODO_NATIVO
    nativo = getattr(daemon, "is_native_mode", None)
    if not callable(nativo):
        return modo_do_pad(vpad)
    if nativo():
        em_cena = getattr(daemon, "appid_em_cena", None)
        return MODO_STEAM_INPUT if em_cena in steam_input else MODO_NATIVO
    modo = modo_do_pad(vpad)
    return MODO_NAVEGACAO if modo == MODO_NATIVO else modo


def o_hefesto_fala_no_modo(modo: str) -> bool:
    """``False`` no Modo Nativo: o jogo fala com o aparelho, e nada do Hefesto fala por cima.

    No Steam Input a Steam é dona do físico, e o que não passa por ele fica com o motor do tato.
    """
    return modo not in (MODO_NATIVO, MODO_STEAM_INPUT)


@dataclass
class ExclusaoViva:
    """O Modo Nativo que a lista de exclusão ligou (E3), e só ele."""

    chave: str
    ligou_nativo: bool
    dono_anterior: str | None


def exclusao_do_stash(stash: object) -> ExclusaoViva | None:
    """A posse que a exclusão anotou no stash do Modo Nativo, ou None."""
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
    """A máscara que o perfil pediu e o gate R-04 recusou (VERDADE-01, 18/08)."""

    flavor: str | None
    profile_name: str | None
    anunciada: bool = False


@dataclass
class Daemon:
    """Orquestrador do daemon. API pública preservada (REFACTOR-LIFECYCLE-01).

    Atributos públicos (mantidos para backcompat de testes):
      controller, bus, store, config, _hotkey_manager, _mouse_device,
      _ipc_server, _udp_server, _autoswitch, _last_auto_mult, _last_auto_change_at.
    """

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
    _motor_de_acessivel: Any = None
    _acessivel_suspensa: bool = False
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
    _maos_do_tique: Any = None
    _toque_fora_desde: float | None = None
    _foco_do_toque_lido_em: float = field(default=float("-inf"))
    _emu_manual_ts: float = field(default=float("-inf"))
    _mode_pendente: ModoAdiado | None = None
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
    _p1_que_nasceu: list[Any] = field(default_factory=list)
    _plugins_subsystem: Any = None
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
    roupa_do_pad: int | None = None


    async def run(self) -> None:
        """Entry point: subsystems → reconnect_loop em background → wait → shutdown."""
        from hefesto_dualsense4unix.daemon.connection import (
            reconnect_loop,
            shutdown,
        )
        from hefesto_dualsense4unix.daemon.subsystems import subir

        loop = asyncio.get_running_loop()
        self.bus.bind_loop(loop)
        registrar_o_store_do_processo(self.store)
        self._install_signal_handlers(loop)
        await asyncio.to_thread(_importar_o_que_a_subida_usa)
        if self._is_stopping():
            return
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
        from hefesto_dualsense4unix.profiles.o_padrao_do_computador import migrar_uma_vez
        from hefesto_dualsense4unix.utils.maquina import carregar_maquina
        with contextlib.suppress(Exception):
            await asyncio.to_thread(migrar_uma_vez)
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
        try:
            if self._is_stopping():
                return
            from hefesto_dualsense4unix.integrations.virtual_pad import FioDeNascimento

            self._fio_de_nascimento = FioDeNascimento()
            tarefas = _TarefasVigiadas(self)
            self._tasks = tarefas
            tarefas.nascer("poll_loop", self._poll_loop, "laco_morreu")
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
                if self.controller.is_connected():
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
            motor_acessivel, self._motor_de_acessivel = self._motor_de_acessivel, None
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
                _sair_se_o_laco_nao_volta(self)

    def stop(self) -> None:
        """Sinaliza parada; idempotente."""
        if self._stop_event is not None and not self._stop_event.is_set():
            from hefesto_dualsense4unix.utils.pedido_ao_servico import dizer_quem_pediu_a_parada

            dizer_quem_pediu_a_parada(logger)
            _dizer_parando_e_soltar(self._stop_event)

    def pause(self) -> None:
        """Pausa o despacho de input (FEAT-DAEMON-PAUSE-RESUME-01)."""
        if not self._paused:
            self._paused = True
            from hefesto_dualsense4unix.utils.session import save_paused_state
            save_paused_state(True)
            logger.info("daemon_paused")

    def resume(self) -> None:
        """Retoma o despacho de input. Idempotente."""
        if self._paused:
            self._paused = False
            from hefesto_dualsense4unix.utils.session import save_paused_state
            save_paused_state(False)
            logger.info("daemon_resumed")

    def is_paused(self) -> bool:
        """True se o despacho de input está pausado."""
        return self._paused

    def is_native_mode(self) -> bool:
        """True se o Modo Nativo está ativo (controle solto para o jogo)."""
        return self._native_mode

    def set_native_mode(
        self,
        enabled: bool,
        *,
        reapply: bool = True,
        restore_stash: bool = False,
        origin: Literal["manual", "profile", "exclusão"],
        grava_o_modo: GravaOModo = False,
    ) -> bool:
        """Liga/desliga o Modo Nativo — "release total" do controle.

        FEAT-NATIVE-MODE-01. Para jogar com os gatilhos adaptativos
        NATIVOS da Sony (dirigidos pelo jogo), sem o hefesto no meio.

        `enabled=True`: solta o controle — gatilhos Off/Off (o jogo impõe os
        seus), rumble em passthrough (`rumble_active=None`, o hefesto não
        re-asserta), emulação de mouse E gamepad desligada (libera grab/uinput) —
        o ESTADO de emulação é guardado (stash) para restaurar depois. Gate
        `native_mode_active` (autoswitch/hotkey NÃO re-aplicam perfil). O poll
        loop consulta `_native_mode` DIRETAMENTE (não via `pause()`), então o
        dispatch fica congelado independente de pause/resume. Persiste flag+stash.

        `enabled=False`: limpa o gate, zera os motores (o jogo não é mais o dono
        do rumble — HARM-16), re-ativa o último perfil (gatilhos/rumble) e
        restaura a emulação do stash (gamepad tem precedência sobre mouse).
        `reapply=False` quando o chamador NÃO quer o last_profile re-aplicado
        (reversão por perfil: o perfil novo acabou de aplicar triggers/LEDs).
        `restore_stash=True` com `reapply=False` restaura SÓ a emulação do
        stash (BUG-NATIVE-REVERT-DROPS-STASH-01: a reversão por
        perfil-sem-opinião deixava a usuária SEM gamepad ao sair do jogo —
        flagrado ao vivo no jogo: alt-tab → nativo off → gamepad nunca
        voltava).

        NOTA (BUG-NATIVE-* da auditoria): o Modo Nativo NÃO usa mais `pause()` —
        gateia o dispatch pelo próprio flag. Assim `daemon.resume` não "des-solta"
        o controle e um pause manual anterior não é pisado.

        `grava_o_modo` (O-MODO-SE-GRAVA-ONDE-ELE-MUDA-01, 29/09/2026): a porta
        da escolha do usuário. LIGANDO, o modo `native` vai ao perfil ativo por
        :meth:`gravar_o_modo_escolhido`, também com o Nativo já ligado (o
        clique no «Desligado» aceso conserta um perfil que divergiu). A saída
        do Nativo não grava: quem grava é o modo que entra.

        Idempotente. Retorna o novo estado.
        """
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
                self._release_controller_to_game()
            else:
                self._native_mode = False
                self.store.set_native_mode_active(False)
                save_native_mode(False)
                unmute = getattr(self.controller, "set_output_mute", None)
                if callable(unmute):
                    with contextlib.suppress(Exception):
                        unmute(False)
                self._zero_rumble_motors()
                if reapply:
                    self._reapply_last_profile()
                if reapply or restore_stash:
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

    def _release_controller_to_game(self) -> None:
        """Neutraliza a saída do hefesto no controle (FEAT-NATIVE-MODE-01).

        O gatilho de todos sai pelo dono do backend depois da queda do vpad (que devolve o efeito
        do perfil) e antes do mudo, que cala a volta de escrita
        (QUEM-SOLTA-O-CONTROLE-SOLTA-O-GATILHO-DE-TODOS-01).
        """
        self.config.rumble_active = None
        self.config.rumble_active_uniq = None
        with contextlib.suppress(Exception):
            self.set_mouse_emulation(False, origin="profile")
        with contextlib.suppress(Exception):
            self.set_gamepad_emulation(False, origin="profile")
        soltar = getattr(self.controller, "soltar_os_gatilhos", None)
        if callable(soltar):
            try:
                soltar()
            except Exception as exc:
                logger.warning("gatilhos_nao_soltos_no_nativo", err=str(exc))
        mute = getattr(self.controller, "set_output_mute", None)
        if callable(mute):
            with contextlib.suppress(Exception):
                mute(True)

    def reaplicar_se_a_economia_mudou(self, antes: Any) -> bool:
        """Reaplica o perfil ativo quando a economia da declaração mudou."""
        from hefesto_dualsense4unix.profiles.schema import economia_da_declaracao
        if economia_da_declaracao(antes) == economia_da_declaracao(self._maquina):
            return False
        _soltar_o_teto_de_quem_entra(self, antes)
        if self._native_mode:
            return False
        self._reapply_last_profile()
        return True

    def _reapply_last_profile(self) -> None:
        """Re-ativa o perfil corrente ao sair do Modo Nativo (gatilhos/teclado)."""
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
        """`apply_profile_mode` menos o `kind="native"` (item 6 da leva de 05/08)."""
        if getattr(mode, "kind", None) == "native":
            logger.info(
                "profile_mode_skipped_saida_do_nativo",
                profile=getattr(profile, "name", None),
            )
            return IGNORADO_GESTO_DO_USUARIO
        return self.apply_profile_mode(mode, profile=profile, origin=origin)

    def _zero_rumble_motors(self) -> None:
        """Zera os motores ao SAIR de um modo (HARM-16). Thin wrapper."""
        from hefesto_dualsense4unix.daemon.subsystems.rumble import (
            zero_motors_on_mode_exit,
        )

        zero_motors_on_mode_exit(self)

    def _restore_emulation_from_stash(self) -> None:
        """Restaura a emulação capturada antes do Modo Nativo (FEAT-NATIVE-MODE-01).

        O pad ou o mouse que não volta se diz: ``warning`` com o desfecho e o contador
        ``nativo.volta_falhou.<desfecho>``; a exceção vai ao dono dos passos (laço ``nativo``)
        e conta ``nativo.volta_falhou.excecao``.
        """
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
        """Aplica nova configuração em runtime sem reiniciar o daemon."""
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
        """Liga/desliga emulação de mouse e atualiza velocidades. Usado pelo IPC."""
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
                if self._gamepad_device is not None:
                    self._stop_gamepad_emulation()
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
        """Aplica a preferência de mouse persistida (HARM-06). Retorna se ligou."""
        from hefesto_dualsense4unix.utils.session import load_mouse_preference

        pref, speed, scroll_speed = load_mouse_preference()
        if pref is None:
            pref = True
        ok = self.set_mouse_emulation(pref, speed, scroll_speed, origin="profile")
        logger.info("mouse_preference_restored", enabled=pref, ok=ok)
        return bool(pref and ok)

    def _perfil_do_arranjo(self) -> Any | None:
        """O perfil ATIVO carregado do disco, ou ``None`` — nunca levanta.

        Durante o arme vale o que ele leu fora do laço (`launch_env._o_arranjo_lido`).
        """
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
        """Carrega no aparelho o arranjo do `desktop`: a Navegação ou o Point and click.

        POINT-AND-CLICK-01 (17/09/2026), pela ordem de produto olhando a aba
        principal: *"o modo point and click é o modo navegação (…) Ele ativa o
        modo configurado lá."* A primeira metade já existia — o chip
        **Navegação** entra em ``MODE_DESKTOP`` e grava ``mode.kind`` no perfil
        desde o MODO-DE-CONEXAO-01. A segunda metade é este método.

        O QUE HAVIA NO LUGAR DELE, e por que era o defeito: o terceiro passo do
        plano era `mouse.emulation.restore`, que chama
        :meth:`restore_mouse_preference` e lê a **flag de sessão no disco** —
        um arquivo único da máquina, que não abre perfil nenhum. Entrar no modo
        descartava, em silêncio, as CINCO coisas que a aba Navegação grava:
        ``mouse``, ``teclado_emulado``, ``key_bindings``, ``button_actions`` e a
        supressão. *A escolha do usuário morria antes do aparelho* — aqui pela
        variante mais cara: o produto perguntava ao arquivo de sessão quando
        devia perguntar ao perfil.

        **NÃO REIMPLEMENTA NADA.** As teclas e os botões vão pelo MESMO
        aplicador que `ProfileManager.activate` já injeta —
        `ProfileManager.apply_keyboard`, `ProfileManager.apply_button_actions`.
        E NÃO chama `activate()`: aquele caminho termina em `profile_switch`, o
        daemon reaplica o perfil INTEIRO, e a barra de luz que o usuário DESLIGOU
        acende de novo sem nada na tela dizer que ia acontecer (medido em 03/09,
        `a03_gatilhos._gravar_so_o_gatilho`).

        A ORDEM DAS SEÇÕES, e não é arbitrária:

        1. **mouse** — ENTRAR NA NAVEGAÇÃO LIGA O MOUSE, pelas duas portas (o
           chip e o PS + R3), com as velocidades do perfil, ou da flag de
           sessão quando o perfil não tem a seção. É a
           D-2909-A-NAVEGACAO-LIGA-O-MOUSE (O-MOUSE-SEGUE-A-NAVEGACAO-01,
           29/09/2026): o chip obedecia ao ``mouse.enabled`` do perfil, e o
           ``{false, 6, 1}`` que ele lia tinha a forma do estado vivo copiado,
           não de uma escolha do usuário — o usuário entrou no modo «controle vira mouse»
           e o cursor não andou. O PS + R3 ligava pelo socorro
           (``forcar_mouse``), e as duas portas faziam o contrário uma da
           outra. O ``enabled`` do perfil segue valendo na ATIVAÇÃO de um perfil
           que diz Navegação (:meth:`apply_profile_mouse`), e enquanto o usuário
           estiver na Navegação.
        2. **teclado_emulado** — `schema.resolver_teclado_emulado` é a
           precedência PURA da T14 (24/08/2026). Roda ANTES das tabelas, para o
           device de teclado já estar de pé quando as tabelas chegarem; é o mesmo
           caminho da ativação (:meth:`_ligar_o_teclado_do_perfil`).
        3. **key_bindings** e **button_actions** — o teclado virtual recebe o
           que o usuário escreveu, com os mesmos `botoes_calados`.
        4. **supressão** — ``set_emulation_suppressed(False)``, o que o PS + R3
           já faz. É a supressão que gateia o dispatch de mouse/teclado no laço do poll:
           sem derrubá-la a ponte sobe MUDA. O ``suppress_desktop_emulation`` do
           perfil **não** é aplicado por aqui — quem responde por ele é
           :meth:`apply_profile_suppression` na ATIVAÇÃO, com o lock manual de
           30 s, e um segundo escritor faria os dois discordarem.

        O TECLADO NÃO É RELIGADO PELA ENTRADA
        (D-2909-A-NAVEGACAO-NAO-RELIGA-O-TECLADO): ele tem uma lista dona dele
        (a «Função do teclado» da aba Navegação), e o «Desativado» da lista é
        escolha legítima. O item 2 acima segue a precedência da T14.

        O TECLADO NÃO PERSISTE AQUI (``persist=False``), e é o contrário do que
        o PS + R3 fazia até hoje: gravar o valor RESOLVIDO em
        ``keyboard_emulation.flag`` faria a opinião do PERFIL virar a
        preferência GLOBAL, e a precedência da T14 deixaria de existir na
        ativação seguinte — o perfil que dissesse ``true`` uma vez mandaria para
        sempre, inclusive nos perfis sem opinião.

        QUEM GRAVA O MODO É A PORTA, E NÃO A ORIGEM (O-MODO-SE-GRAVA-ONDE-ELE-
        MUDA-01, 29/09/2026). Com ``grava_o_modo`` (o chip pelo
        ``desktop.arranjo.apply {origin: manual}`` e o PS + R3), o modo
        ``desktop`` vai ao perfil ativo depois do arranjo, por
        :meth:`gravar_o_modo_escolhido`. A ``origin`` não serve de sinal: é
        ``"manual"`` por padrão aqui, e quem chama o arranjo direto não escolheu
        modo nenhum. E NA MESMA GRAVAÇÃO vai o que a entrada ligou:
        ``mouse.enabled: true``, quando o mouse ficou de pé
        (O-MOUSE-SEGUE-A-NAVEGACAO-01). Assim o disco, o chip e o «Status do
        Modo» dizem a mesma coisa depois de cada entrada.

        O DIÁRIO DIZ O ESTADO: ``arranjo_do_desktop_aplicado`` leva
        ``mouse_vivo=ligado|desligado``, lido do device depois do setter, e não
        do pedido. A chave ``mouse`` do relatório segue no vocabulário do
        applier (``aplicado``, ``falhou``).

        Devolve ``seção → estado`` no vocabulário de
        :meth:`apply_profile_suppression` (``aplicado`` · ``adiado_lock_manual``
        · ``ignorado_*``), porque quem pergunta precisa distinguir *"não havia o
        que aplicar"* de *"não deu"*. NUNCA LEVANTA: falhar em carregar o
        arranjo não é falhar em entrar no modo.
        """
        marca = _acender_o_escritor(self, grava_o_modo)
        try:
            relatorio: dict[str, str] = {}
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
        """A «Função do teclado» da máquina, da memória: a ativação roda no laço e não lê o disco.

        É a config que o boot trouxe do `keyboard_emulation.flag`, lida uma vez, antes de qualquer
        perfil mudar a config; o gesto que grava a escolha (:meth:`set_keyboard_emulation` com
        `persist`) troca o valor. O perfil que liga ou desliga o teclado muda
        `config.keyboard_emulation_enabled`, e o perfil seguinte, sem opinião, precisa ver o global
        e não o rastro do anterior.
        """
        if self._teclado_global is None:
            self._teclado_global = bool(self.config.keyboard_emulation_enabled)
        return self._teclado_global

    def _ligar_o_teclado_do_perfil(
        self, profile: Any | None, *, sempre: bool = False
    ) -> bool | None:
        """O teclado virtual segue o `teclado_emulado` do perfil, pela precedência da T14.

        `schema.resolver_teclado_emulado`: o perfil com opinião vence a «Função do teclado» da
        máquina. A ativação, o `profile.reaplicar` e o arranjo do desktop chegam aqui pelo mesmo
        caminho. O device que nasce aqui recebe na hora as `key_bindings` do perfil, porque o
        gerente as aplica antes de saber se ele existe. Perfil sem opinião não toca no teclado,
        salvo para devolvê-lo ao global quando o perfil anterior o forçou; `sempre` é o arranjo,
        que decide a cada entrada. A opinião não vira preferência da máquina (`persist=False`).
        Devolve o estado pedido, ou `None` quando o perfil não pediu nada.
        """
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
        """Saindo do `desktop` para o gamepad, o teclado volta à tabela do perfil ativo.

        O teclado do desktop digita com o jogo aberto, e a tabela do Point and click não entra nele.
        """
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
        """O «Status do Modo» da aba Navegação: mouse e teclado, e o perfil depois.

        O-MOUSE-SEGUE-A-NAVEGACAO-01 (29/09/2026), commit 3. O interruptor
        mandava `mouse.emulation.set` e `keyboard.emulation.set` e gravava
        ``mouse.enabled`` e ``teclado_emulado`` no perfil ativo pela janela,
        depois das duas respostas. É a forma que a O-MODO-SE-GRAVA-ONDE-ELE-MUDA-01
        curou para o modo: quem gravava era quem não tinha aplicado. Agora o ato
        e a gravação moram aqui, e a janela chama uma vez (`desktop.status.set`).

        A ORDEM É A DE ANTES, e tem razão: o MOUSE PRIMEIRO, porque é ele que tem
        exclusão mútua com o pad virtual; se ele falhar, o teclado não é tocado
        e não fica ligado sozinho. O teclado vai com o `persist` do
        `keyboard.emulation.set` (o padrão do setter): a flag de sessão segue
        guardando a escolha do interruptor, como sempre guardou.

        Com ``grava`` (a porta da escolha do usuário), ``mouse.enabled`` e
        ``teclado_emulado`` vão ao perfil ativo NA MESMA GRAVAÇÃO, por
        :func:`manager.gravar_a_navegacao_no_perfil_ativo`, e só se os DOIS
        lados chegaram: um teclado recusado não deixa meio-passo no disco.

        Devolve ``{"mouse": bool, "teclado": bool | None, "perfil": str | None,
        "gravado": bool}`` — ``teclado`` é ``None`` quando não foi tentado.
        O portão do modo (só vale na Navegação) é da tela, que o conhece e diz
        a frase; este método não o repete. NUNCA LEVANTA na gravação: o
        aparelho já mudou.
        """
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
        """Liga ou desliga a Navegação Interna, troca o tipo, ou acende e apaga as pílulas
        Interna e Uso geral de «Permitir navegação» (`navegacao.interna.set`).

        A Interna é da máquina e não do perfil (`D-2909-A-NAVEGACAO-INTERNA-E-DA-JANELA`), e a
        flag de sessão guarda a escolha. Ligar a Interna NÃO mexe no mouse (D-20).

        Devolve o bloco ``navegacao`` do `state_full`. Tipo desconhecido levanta.
        """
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
        """Liga ou desliga o Modo Big Picture e guarda, com ``na_steam`` (``None``: como estava).

        A-ABA-NAVEGACAO-FAZ-O-QUE-DIZ-E-O-MODO-STEAM-NAVEGA-O-BIG-PICTURE-01. A lista
        «Modo Big Picture na Steam» da aba Navegação chama aqui
        (`navegacao.big_picture.set`). É da máquina, não do perfil, como a Interna:
        trocar de perfil não a desliga. Devolve o bloco ``{ligado, agindo, quem_le, na_steam}``.
        """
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
        """Atualiza velocidades da emulação SEM ligar/desligar (speed-only)."""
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
        """Liga/desliga a emulação de TECLADO. Usado pelo IPC `keyboard.emulation.set`.

        EMULACAO-NO-JOGO-01. É o interruptor que o teclado nunca teve — e ele
        tem dentes: desligar DESTRÓI o device virtual (via
        `stop_keyboard_emulation`), então o gate do poll loop
        (`_keyboard_device is not None`) fecha por consequência, do mesmo jeito
        que o mouse do usuário já estava honestamente desligado. Retorna o estado
        efetivo ao final (o pedido pode falhar por /dev/uinput).

        `persist=False` existe para o restore do boot e para os testes: o
        caminho normal (gesto do usuário) grava `keyboard_emulation.flag` para que a
        escolha atravesse restart/reboot — era exatamente o que faltava, já que
        o default da config é True e voltava a valer a cada boot.

        NÃO carimba `_emu_manual_ts` (diferente de `set_mouse_emulation`): o perfil chega ao
        teclado por :meth:`_ligar_o_teclado_do_perfil`, sem lock de 30 s, então o carimbo só
        serviria para congelar a aplicação de modo/mouse de perfil por causa de um toggle que
        nada tem a ver com eles.

        Desligar aqui tira também o teclado virtual do sistema (L3/R3) e as três
        regiões do touchpad — quem chama pela interface tem de dizer isso a quem usa.
        """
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
        """O teclado que nasce com um perfil valendo recebe a tabela dele (`key_bindings` e
        `button_actions`), e o Point and click, se de pé, volta por cima; sem perfil, o de fábrica.
        Quem já tem o perfil na mão (`_ligar_o_teclado_do_perfil`) leva a tabela sem ler o disco.
        O-TECLADO-LIGADO-PELA-TELA-RECEBE-A-TABELA-DO-PERFIL-01."""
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
        """Liga/desliga o gamepad virtual e define a máscara. Usado pelo IPC.

        MODO-DE-CONEXAO-01 (13/09/2026): `caminho` é o MODO de conexão, e é o
        que o chip da aba Jogar e o PS + R3 mandam. Quem não o manda (a CLI, com
        o `--flavor` que continua sendo máscara) não mexe no caminho.

        `caminho_e_escolha=False` (O-FREESTYLE-E-UMA-CAMADA-SO-01, 28/09/2026):
        o `caminho` veio do perfil ativo, perguntado pelo `gamepad.emulation.set`
        sem caminho — vale para o pad e nunca chega ao arquivo global do usuário.

        Fachada de `set_gamepad_emulation_desfecho` — o bool diz **ativo (ou
        parado) ao final**, nunca "aplicou o pedido". VERDADE-01 (18/08): era
        essa confusão que fazia o autoswitch registrar `mode=aplicado` numa
        troca de máscara RECUSADA pelo gate R-04 e tentar de novo na volta
        seguinte; quem precisa da verdade inteira chama a versão `_desfecho`.

        FEAT-DSX-GAMEPAD-FLAVOR-01. `flavor` em ('dualsense','xbox','nintendo'); None mantém
        o atual. Ligar desliga a emulação de mouse (mútua exclusão) e SAI do Modo
        Nativo (idem).

        BUG-PROFILE-MOUSE-KILLS-GAMEPAD-01: um `gamepad on` manual carimba
        `_emu_manual_ts` — assim um perfil point-and-click focado logo em seguida
        (autoswitch) NÃO mata o gamepad ligado na mão (lock de 30s).

        HARM-01: sair do nativo antes de ligar o vpad é garantido AQUI porque o
        daemon é o único ponto por onde todas as superfícies passam (GUI, applet,
        CLI, perfil, hotkey, autoswitch) — a CLI não pode importar o
        `app.actions.mode_transition` sem arrastar GTK. Sem isto, um `gamepad on`
        com o nativo ligado deixava os dois ligados juntos: o físico grabado pelo
        vpad e o dispatch congelado pelo gate do nativo = jogo sem controle
        nenhum. O caminho inverso (`native.mode.set True` com o vpad ligado) já
        era coberto pelo `_release_controller_to_game`.
        """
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
    ) -> str:
        """O mesmo pedido de `set_gamepad_emulation`, dizendo o que ACONTECEU.

        `caminho_e_escolha=False`: o `caminho` é o do dono da sessão, e não uma
        escolha do usuário (ver `gamepad.start_gamepad_emulation_desfecho`).

        `grava_o_modo` (O-MODO-SE-GRAVA-ONDE-ELE-MUDA-01, 29/09/2026): a porta da escolha do
        usuário. Ligando, com o desfecho `aplicado` ou `ja_estava`, o modo `gamepad` vai ao perfil
        ativo por :meth:`gravar_o_modo_escolhido`, FORA do `_emu_lock` — o disco não segura a
        próxima troca. O caminho vai quando é escolha (`caminho_e_escolha`); sem ele, o do perfil
        fica. `falhou` não grava, porque o aparelho não mudou; e o `ja_estava` grava, porque o
        clique no chip aceso conserta um perfil que divergiu.

        VERDADE-01 (18/08). Devolve o vocabulário `EMU_*` de
        `daemon.subsystems.gamepad`: `"aplicado"`, `"ja_estava"`,
        `"bloqueado_por_jogo"`, `"recusado_steam_input"`, `"falhou"` (pedido de
        ligar) e `"desligado"`/`"ja_estava"` (pedido de desligar).

        A distinção que faltava é `"bloqueado_por_jogo"`: o gate R-04 recusa recriar o vpad com jogo
        aberto e a emulação segue ATIVA com a máscara anterior — indistinguível de "aplicou" para
        quem só lia o bool. Sem o motivo, `apply_profile_mode` dizia `mode=aplicado` sobre uma troca
        recusada e pedia de novo na volta seguinte, num laço que destruía e recriava o vpad assim
        que a autoridade do jogo piscava (journal de 19/08 03:0x).
        """
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
            EMU_APLICADO,
            EMU_DESLIGADO,
            EMU_JA_ESTAVA,
            start_gamepad_emulation_desfecho,
            stop_gamepad_emulation,
        )

        marca = _acender_o_escritor(self, grava_o_modo if enabled else False)
        try:
            def depois_de_ligar(feito: str, *, recriou: bool) -> None:
                """O que segue o pad de pé: o co-op, as tabelas do perfil e o modo gravado.

                Roda depois do `start`, ou no tique em que o P1 que nasceu pelo fio se
                instalou (`gamepad.fechar_o_p1_que_nasceu`), com o desfecho de verdade.
                """
                ok = feito in (EMU_APLICADO, EMU_JA_ESTAVA)
                if ok and recriou:
                    from hefesto_dualsense4unix.daemon.subsystems.coop import get_coop_manager

                    with self._emu_lock, contextlib.suppress(Exception):
                        get_coop_manager(self).sync(force=True, origem=origin)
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

            if origin == "manual":
                self._emu_manual_ts = time.monotonic()
                self._mode_from_profile = self._par_do_computador = None
                self._esquecer_mascara_adiada("gesto_manual")
            with self._emu_lock:
                if enabled:
                    if self._native_mode:
                        self.set_native_mode(
                            False, origin="manual" if origin == "manual" else "profile"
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
                else:
                    tinha_device = self._gamepad_device is not None
                    stop_gamepad_emulation(self, persist=(origin == "manual"))
                    return EMU_DESLIGADO if tinha_device else EMU_JA_ESTAVA
            depois_de_ligar(desfecho, recriou=recriou)
            return desfecho
        finally:
            if marca is not None:
                marca.soltar_se_nao_entregue()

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
        """O modo que o usuário escolheu vai ao perfil ATIVO. Devolve o nome, ou None.

        Escritor único: os três setters do modo o chamam depois do aparelho, só com a porta da
        escolha do usuário. O perfil é o de :func:`manager.nome_do_perfil_que_grava`, e nada
        mudou, nada se grava. A gravação vai ao fio único do perfil, na ordem dos gestos, sob a
        trava de `mudar_o_perfil`: no fio do laço o gesto não espera o disco e devolve ``None``.
        Nunca levanta: o aparelho já trocou.

        `marca`: a do escritor, acesa antes da derrubada do pad; sai quando o corpo grava ou falha.
        """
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
        """O modo único de TODOS os controles: o escritor só, do IPC, do PS + L3 e do PS + R3.

        D-2710-O-MODO-E-UM-SO-PARA-TODOS-OS-CONTROLES. O modo é o par (caminho, máscara) de
        :func:`~hefesto_dualsense4unix.integrations.virtual_pad.par_do_modo`: DualSense é o
        caminho ``dualsense`` com a máscara ``dualsense`` (``uhid``), Xbox é o ``xbox`` com o
        ``xbox``, Nintendo Pro é a máscara ``nintendo`` sem caminho (``uinput``). O pedido
        entra pelo :meth:`set_gamepad_emulation_desfecho` com ``origin="manual"`` (a origem
        que a trava do jogo aberto deixa passar), o P1 recria quando o par mudou, o co-op
        recria os secundários que ficaram para trás, e o par vai ao perfil ativo pela
        ``porta``. Escolher o modo ENTRA no modo: o pad liga, como o chip e o PS + R3 sempre
        fizeram. Modo desconhecido levanta ``ValueError``. Devolve o desfecho ``EMU_*``.
        """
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
        """Liga o co-op local (FEAT-DSX-COOP-LOCAL-01). Usado pelo IPC."""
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
        """Quantos controles FÍSICOS o backend enxerga conectados agora (AUTO-01.1).

        Fonte: `describe_controllers` do backend — os mesmos getattrs baratos
        (sem HID I/O, sem varrer /dev/input) que o `_sync_identity_registry` já
        consome no tick lento. `discover_dualsense_evdevs` daria a mesma
        resposta e custaria 10-40 ms de enumeração por chamada: é justamente o
        que o PERF-MULTI-CONTROLLER-01 tirou do event loop.

        Controles EXTERNOS (8BitDo, Pro Controller) NÃO entram na conta, e isso
        é decisão: eles já chegam ao jogo como gamepad nativo (8BIT-02) e não
        dependem de gamepad virtual nenhum — a emulação existe para o DualSense,
        que sem a emulação alimenta o cursor em vez do jogo.

        Backend sem a API (fake/legado) ou payload estranho devolve 0: na
        dúvida, não há segundo controle e nada liga sozinho.
        """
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
        """Liga a emulação de gamepad quando há DOIS ou mais controles (AUTO-01.1).

        A queixa que isto cura: numa instalação nova, quatro DualSense plugados
        alimentam **um cursor só**. `DaemonConfig.gamepad_emulation_enabled`
        nasce `False`, o gate do co-op (`CoopManager.should_be_active`) exige o
        vpad do P1 de pé, e por isso o `coop_enabled=True` (o piso do
        `DaemonConfig`, desde 06/08) é decorativo sozinho: sem emulação não
        existe jogador 2. O caminho para os quatro
        jogadores passava por abrir um terminal ou caçar a aba certa.

        Um segundo controle na mesa é a declaração de intenção mais clara que
        existe — ninguém pluga dois DualSense para os dois moverem o mesmo
        cursor. Então o daemon liga a emulação sozinho, UMA vez, e só nas
        condições em que isso não pisa em decisão de ninguém. Na ordem
        (todas as guardas são baratas: isto roda no tick lento, ~2 s):

        1. **já ligada** — idempotente e é a saída do estado normal (um `and`
           por tique depois que a automação agiu ou que o usuário mesmo ligou);
        2. **preferência persistida** — `load_gamepad_preference` distingue
           "nunca decidiu" de "DESLIGOU de propósito" (AUTO-01.1 no
           `utils.session`). Qualquer decisão gravada — ligada ou desligada —
           tira a automação de cena para sempre; a automação existe só para quem nunca
           disse nada. Sem essa distinção, o "Controlar o PC" que o usuário acabou de
           escolher voltaria a ser "Jogar pelo Hefesto" em ~2 s;
        3. **lock de gesto manual (30 s)** — invariante forte do projeto: gesto
           do usuário cria trava de 30 s e nada reverte nesse período. Aqui o pedido
           apenas ESPERA (o tick lento repete, e ele entra quando o lock
           vencer), como no `aplicar_modo_jogo_padrao`;
        4. **Modo Nativo** — o controle está SOLTO para o jogo de propósito;
        5. **emulação de mouse VIVA** — o usuário está usando o controle como mouse
           agora (modo desktop, ou perfil com seção `mouse`). Ligar o vpad aqui
           derrubaria o mouse pela exclusão mútua e, no tique seguinte, o perfil
           o religaria: um flap sem fim entre cursor e vpad. Dois controles na
           mesa não são autorização para arrancar o cursor da mão do usuário;
        6. **um controle só** — nada a fazer.

        Chama com `origin="profile"` de propósito: NÃO é gesto do usuário, então não
        carimba `_emu_manual_ts` (não trava perfil nenhum por 30 s) e **não
        persiste** preferência (R-07 — só o gesto manual escreve em disco). A
        automação fica fora do disco por construção: se o usuário desligar depois, o
        opt-out vale para sempre; se nunca mexer, o daemon reavalia a cada boot.

        Retorno: o vocabulário de `APLICADO`/`ADIADO_LOCK_MANUAL`/`IGNORADO_*`,
        com o log deduplicado por estado (`_gamepad_multi_log`) — o pedido chega
        a cada 2 s e não pode virar enxurrada no journal.
        """
        from hefesto_dualsense4unix.daemon.state_store import (
            MANUAL_PROFILE_LOCK_SEC,
        )

        if self.config.gamepad_emulation_enabled and self._gamepad_device is not None:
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
        """Loga o estado do auto-ligar do gamepad 1x por episódio (AUTO-01.1)."""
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
        """Liga/desliga a supressão do mouse e teclado; a manual com `motor` vale para uma mão."""
        from hefesto_dualsense4unix.core.acessivel import ACESSIVEL
        from hefesto_dualsense4unix.integrations.desktop_notifications import (
            notify_emulation_suppressed,
        )

        motor = motor and origin == "manual"
        com_o_motor = motor and ACESSIVEL.dono() is not None
        atual = self._acessivel_suspensa if com_o_motor else self._emulation_suppressed
        new_state = (not atual) if value is None else bool(value)
        self._emulation_suppressed = new_state
        if motor:
            self._acessivel_suspensa = new_state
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
        """Aplica `suppress_desktop_emulation` de um perfil recém-ativado.

        FEAT-POINT-AND-CLICK-01. Injetado como `suppression_applier` do
        `ProfileManager` — chamado a CADA ativação de perfil (IPC, autoswitch,
        hotkey de ciclo, restore no boot), sempre com o valor do campo
        (inclusive o default False).

        Semântica escolhida (documentada aqui como fonte canônica):

        1. **Lock manual** — se a usuária alternou o modo-jogo manualmente
           (PS+Options, IPC, GUI) há menos de ``MANUAL_PROFILE_LOCK_SEC``
           (30s, mesma constante do lock de perfil manual), o perfil NÃO mexe
           na supressão em NENHUMA direção (nem liga, nem libera). Log
           informativo e retorno.
        2. **desired=True** — liga a supressão (idempotente: só chama o setter
           se o estado muda, evitando flush/notificação repetidos a cada tick
           do autoswitch) e marca origem "perfil". Se a supressão já estava
           ligada por gesto manual ANTIGO (lock expirado), o perfil a ADOTA:
           ao sair do jogo, o perfil do desktop libera — é a UX esperada do
           autoswitch dono do estado após a janela de respeito.
           PERFIL-REESCRITO-NA-PARTIDA-01 (05/08): **catch-all não liga**, pela
           mesma razão pela qual ele não libera (item 3) — ver o comentário no
           corpo. Sem essa metade, um catch-all com `suppress: true` (o
           `jogo_nativo` do disco do usuário) criava um estado do qual nenhum
           outro catch-all conseguia sair.
        3. **desired=False** — LIBERA a supressão apenas se a supressão veio de perfil
           (`_suppress_from_profile`). Supressão de origem manual (lock já
           expirado, sem perfil que a adotasse) permanece intocada: quem ligou
           na mão, desliga na mão.

        R-03 (auditoria 23/07): `origin` é a origem da ATIVAÇÃO do perfil
        (`ProfileManager.activate`), não a do toggle. Com ``origin="manual"``
        (profile.switch pela GUI/CLI ou PS+D-pad) o item 1 é FURADO e o carimbo
        é consumido: escolher um perfil na mão é gesto MAIS NOVO que o modo-jogo
        que o usuário alternou segundos antes. Retorno: ver o vocabulário em
        `APLICADO`/`ADIADO_LOCK_MANUAL`/`IGNORADO_*`.
        """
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
        """A supressão de um perfil de jogo vale só com o jogo em foco (leitura crua do foco).

        Fora do jogo, depois de `FOLGA_FORA_DO_JOGO_SEC`, solta; o foco de volta cala. Só vira
        `_emulation_suppressed`: não toca o pad virtual. Segue o pedido de perfil de jogo ou do
        lançamento; o gesto manual o zera até a próxima troca de perfil. Sem leitura útil do foco
        (detector cego, `unknown`, nenhuma leitura ainda) nada muda: não saber não é estar fora do
        jogo. Devolve `SEGUIU_*`.
        """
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
        """Com o pad virtual de pé, se o touchpad é do computador agora; quem decide é o laço."""
        return self._toque_do_computador

    def seguir_o_foco_no_toque(self) -> bool:
        """Com o pad virtual de pé, de quem é o touchpad: True é do computador (cursor e clique).

        Fora da janela de jogo (foco cru, como na supressão), passada a `FOLGA_FORA_DO_JOGO_SEC`;
        o jogo em foco o devolve ao pad na hora. A janela do cliente da Steam não toma o toque.
        Sem foco legível nada muda.
        """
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
        """Vira a supressão pelo foco, sem notificação do desktop e sem tocar o pad virtual."""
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
        """R-03: consome o carimbo de gesto manual da EMULAÇÃO (`_emu_manual_ts`).

        Chamado pelos appliers quando a ativação veio com ``origin="manual"`` —
        `profile.switch` (GUI/CLI/applet) ou o ciclo por PS+D-pad. A regra é de
        ORDEM, não de hierarquia: o lock existe para o perfil não sequestrar o
        que o usuário acabou de fazer na mão; quando o gesto mais novo é justamente
        "ative este perfil", o perfil É a vontade do usuário e furar o lock é o certo.

        Zerar o carimbo (em vez de só ignorá-lo) é a segunda metade da cura: o
        perfil que acabou de entrar mexe na máscara/co-op via
        `set_*(origin="profile")` — que não re-carimba —, mas um carimbo VELHO
        sobrevivente continuaria bloqueando o PRÓXIMO perfil (o autoswitch ao
        abrir o jogo, por exemplo) por até 30 s. Um log por ativação: quem furar
        primeiro zera, os appliers seguintes já veem `-inf`.
        """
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
        """Aplica a seção `mouse` de um perfil recém-ativado (BUG-PROFILE-MOUSE-"""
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
        """False quando o perfil é catch-all (`MatchAny` ou criteria vazio)."""
        if profile is None:
            return False
        e_catch_all = getattr(profile, "e_catch_all", None)
        if e_catch_all is None:
            return False
        return not e_catch_all

    @staticmethod
    def _perfil_e_catch_all(profile: Any | None) -> bool:
        """True SÓ com evidência POSITIVA de que o perfil é catch-all.

        PERFIL-REESCRITO-NA-PARTIDA-01, item 2. É o irmão de
        `_perfil_tem_opiniao`, e a diferença entre os dois É a resposta na
        DÚVIDA — por isso são dois predicados e não uma negação:

        - ao reverter `mode`/supressão, a dúvida vale "sem opinião"
          (`_perfil_tem_opiniao`): aquelas guardas são antigas, todos os seus
          chamadores já passam `profile=`, e não reverter é o fail-safe;
        - aqui a dúvida NÃO bloqueia. Perfil ausente é o chamador direto
          (dublês da suíte, CLI) e `e_catch_all` ausente é um objeto parcial —
          nos dois casos a leitura honesta é "não sei se chegou por acidente",
          e uma guarda NOVA não pode transformar esse silêncio em recusa para
          quem nunca teve guarda nenhuma.

        Para um `Profile` de verdade os dois predicados coincidem, e em
        produção o perfil SEMPRE chega: `ProfileManager.apply_emulation` passa
        `profile=` a cada ativação. Usado ao LIGAR a supressão (item 2 da leva)
        e ao reverter a política de rumble (item 3).
        """
        return getattr(profile, "e_catch_all", None) is True

    def _janela_de_jogo_em_foco(self) -> bool:
        """True quando a janela em foco AGORA é de um JOGO — de qualquer lançador.

        R-02, decisão 3 do plano: leitura CRUA da janela, deliberadamente
        diferente do `display_authority` (que é sticky por 30 s). Aqui a
        pergunta é "reverter para desktop agora seria absurdo?", e para isso o
        sinal sticky congelaria a reversão legítima ao sair do jogo. O sinal
        sticky continua sendo o certo para operação DESTRUTIVA (recriar/parar
        vpad), onde fail-safe é não destruir.

        VPAD-NA-JANELA-DA-STEAM-01 (17/08/2026) — **o cliente Steam conta.**
        Até aqui esta guarda só reconhecia `steam_app_<id>`, e a janela do
        CLIENTE (`steam`) respondia `False`. Como o perfil de desktop do usuário casa
        com `steam` no `window_class`, alternar para a Steam no meio da partida
        autorizava a reversão de modo e **destruía o vpad**; o jogo, que já
        tinha enumerado aquele nó, ficava com um descritor órfão e um controle
        que não se mexe.

        Medido em 17/08 com par fechado, mesma máquina, mesmo minuto::

            profile activate "Jogo um"  ->  /dev/hidraw4 NASCE
            profile activate "Navegação"    ->  /dev/hidraw4 SOME

        A pergunta desta guarda nunca foi "isto é um jogo?", e sim "reverter
        para desktop AGORA seria absurdo?". Com um jogo aberto atrás da janela, a
        janela da Steam é o lugar mais comum de se estar durante a partida —
        conferir um preço, ler uma conquista — e reverter ali é absurdo pelo
        mesmo critério que já protegia o `steam_app_<id>`.

        **O preço, e o usuário decidiu pagá-lo (17/08):** com a Steam em foco, o modo
        vindo de PERFIL não reverte, mesmo sem jogo nenhum atrás. Na prática
        isso mantém o vpad de pé enquanto o usuário navega na Steam, que é o estado
        normal desta máquina. Fora da Steam (Firefox, terminal) a reversão
        continua imediata, e é por isso que o teste que finca a política de
        23/07 — `test_perfil_especifico_fora_de_jogo_reverte_normalmente`, que
        usa `firefox` — continua verde: esta mudança fecha um buraco, não abre
        a política.
        """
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
            from hefesto_dualsense4unix.integrations.jogos_locais import (
                jogo_da_janela,
                jogos_de_janela_prontos,
            )

            return jogo_da_janela(wm_class, jogos_de_janela_prontos()) is not None
        except Exception as exc:  # pragma: no cover
            logger.debug("catalogo_de_janelas_indisponivel", err=str(exc))
            return False

    def _o_modo_do_perfil(
        self,
        mode: Any | None,
        *,
        profile: Any | None = None,
        origin: str = "autoswitch",
    ) -> str:
        """Aplica a seção `mode` de um perfil recém-ativado (FEAT-PROFILE-MODE-01).

        Injetado como `mode_applier` nas rotas de ativação (IPC switch,
        autoswitch, hotkey de ciclo). NÃO usado no restore do boot (lá os flags
        persistidos governam — ver connection.py). É o que faz as features
        COEXISTIREM: o perfil do jogo em foco decide o modo, em vez de toggles
        globais brigando.

        Semântica (espelha `apply_profile_suppression`/`apply_profile_mouse`):

        1. **Lock manual** — gesto manual (gamepad/mouse/nativo/co-op) há menos
           de `MANUAL_PROFILE_LOCK_SEC` congela: o perfil não mexe no modo.
        2. **mode=None (perfil sem opinião)** — REVERTE apenas modo que outro
           PERFIL ligou (`_mode_from_profile`); estado de origem manual fica.
        3. **kind="native"** — liga o Modo Nativo (release total) com origem
           perfil; sair do foco (outro perfil ativar) reverte pelo item 2.
        4. **kind="gamepad"** — desliga nativo-de-perfil se preciso, liga o
           gamepad com a máscara pedida e sincroniza o co-op ao campo `coop`.
           VERDADE-01: se o gate R-04 recusar a troca de máscara porque há jogo
           com a autoridade, o resto da seção vale, a divergência fica guardada
           (`_pedir_mascara_do_perfil`) e o retorno é `ADIADO_JOGO_ABERTO` — não
           `APLICADO`, que era a mentira que fazia o chamador tentar de novo.
        5. **kind="desktop"** — declaração explícita: desliga nativo/gamepad
           mesmo os de origem manual JÁ EXPIRADA do lock (o perfil está
           dizendo "este app é desktop puro").

        LEIGO-01: a PREFERÊNCIA de co-op nunca é desligada por perfil que sai do
        gamepad (itens 2 e 5) — sem gamepad não há jogadores para desmontar, e
        zerá-la aqui deixaria o co-op morto pelo resto da sessão.

        Idempotente por checagem de estado antes de cada setter (autoswitch
        re-ativa o mesmo perfil sem flap).

        R-03 (auditoria 23/07) — o item 1 deixou de ser um buraco negro:

        - ``origin="manual"`` (profile.switch / PS+D-pad) **fura** o lock e
          consome o carimbo: o gesto mais novo do usuário é "ative este perfil".
        - Origem automática (autoswitch/system) **adia**: a ativação segue
          commitada normalmente — nada de flap a 2 Hz — e a seção fica numa
          pendência ÚNICA (`ModoAdiado`) que o `_poll_loop` drena UMA vez,
          quando o lock vencer. Era esta a queixa medida: o usuário mexia na máscara,
          abria o jogo em menos de 30 s, o `mode` do perfil era pulado em
          silêncio e a máscara ficava errada a SESSÃO INTEIRA, com a GUI
          mostrando o perfil ativo como se tudo tivesse valido.
        """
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

        gamepad_on = (
            self.config.gamepad_emulation_enabled and self._gamepad_device is not None
        )

        if kind is None:
            if not self._perfil_tem_opiniao(profile):
                logger.info(
                    "profile_mode_revert_skipped",
                    motivo="catch_all_sem_opiniao",
                    profile=getattr(profile, "name", None),
                    mode_from_profile=self._mode_from_profile,
                )
                return IGNORADO_CATCH_ALL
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
                self.set_gamepad_emulation(False, origin="profile")
            self._mode_from_profile = None
            return APLICADO

        if kind == "native":
            if not self._native_mode:
                self.set_native_mode(True, origin="profile")
            self._mode_from_profile = "native"
            return APLICADO

        if kind == "gamepad":
            resultado = _o_ramo_do_pad(self, mode, profile=profile, origin=origin)
            self._mode_from_profile = "gamepad"
            return resultado

        if self._native_mode:
            self.set_native_mode(False, reapply=False, origin="profile")
        if gamepad_on:
            self.set_gamepad_emulation(False, origin="profile")
        self._mode_from_profile = None
        return APLICADO

    def _carregar_o_modo_nativo(self) -> None:
        """O Modo Nativo da sessão anterior, e a posse da exclusão junto."""
        from hefesto_dualsense4unix.utils.session import load_native_mode

        self._native_mode, self._native_emu_stash = load_native_mode()
        self._exclusao_viva = (
            exclusao_do_stash(self._native_emu_stash) if self._native_mode else None
        )

    def aplicar_a_exclusao(self, *, chave: str) -> str:
        """O jogo em foco está na lista de exclusão: o Hefesto fica fora dele."""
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
        """O jogo excluído saiu do foco: devolve o que a exclusão tirou."""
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
        """Liga o MODO JOGO PADRÃO — é um jogo e nenhum perfil opina (MODO-01/B3)."""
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
        gamepad_antes = (
            self.config.gamepad_emulation_enabled and self._gamepad_device is not None
        )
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
        gamepad_agora = (
            self.config.gamepad_emulation_enabled and self._gamepad_device is not None
        )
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
        """Solta o modo jogo padrão ao sair do jogo (MODO-01/B3)."""
        from hefesto_dualsense4unix.daemon.state_store import (
            MANUAL_PROFILE_LOCK_SEC,
        )

        padrao = self._modo_jogo_padrao
        if padrao is None:
            return APLICADO
        self._modo_jogo_padrao = None
        self._modo_jogo_padrao_log = ""
        if time.monotonic() - self._emu_manual_ts < MANUAL_PROFILE_LOCK_SEC:
            logger.info(
                "modo_jogo_padrao_solto",
                motivo="gesto_manual_recente",
                wm_class=wm_class,
            )
            return ADIADO_LOCK_MANUAL
        gamepad_on = (
            self.config.gamepad_emulation_enabled and self._gamepad_device is not None
        )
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
        """Loga o estado do pedido de modo jogo padrão 1x por episódio (B3/B5)."""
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
        """Pede ao vpad a máscara do perfil. True = ADIADA porque há jogo aberto."""
        if self._mascara_ja_adiada_por_jogo(flavor):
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
        """A máscara que o vpad está VESTINDO agora — ou None se não há vpad."""
        vivo = getattr(self._gamepad_device, "flavor", None)
        if isinstance(vivo, str) and vivo:
            return vivo
        return None

    def _gravar_mascara_do_perfil(self, flavor: str | None) -> None:
        """MASCARA-PERSISTE-01 — e a NOTA DATADA que a substituiu."""
        return

    def _mascara_ja_adiada_por_jogo(self, flavor: str | None) -> bool:
        """True se um pedido de máscara já foi recusado e o jogo segue na frente.

        O latch NÃO é chaveado pela máscara pedida, e isso é a lição do journal
        de 19/08: duas janelas se revezando (o perfil do jogo e o de uma janela
        invisível da Steam) pediam `xbox` e `dualsense` alternadamente, e um
        latch por máscara deixaria as duas passarem a cada volta. Com jogo na
        frente, NENHUMA troca automática de máscara é possível — o latch só
        guarda qual é a última pedida, para o diagnóstico dizer a verdade.
        """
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
        """Encerra o latch quando a divergência REALMENTE deixou de existir."""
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
        """Grava a divergência e a anuncia UMA vez (VERDADE-01)."""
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
        """Apaga o latch da máscara adiada — a divergência deixou de existir."""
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
        """Guarda a pendência ÚNICA de `mode` adiada pelo lock (R-03)."""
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
        """True se aplicar `mode` AGORA pararia/recriaria o vpad do P1."""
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
        return bool(gamepad_on or self._native_mode)

    def _drenar_modo_pendente(self) -> None:
        """Aplica — UMA vez — a seção `mode` que o lock manual adiou (R-03)."""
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
        """Aplica a política de rumble de um perfil recém-ativado"""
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
        """Aplica `rumble.passthrough` de um perfil recém-ativado (SPRINT-GAME-RUMBLE-01)."""
        if not passthrough:
            return
        if self.config.rumble_active is None:
            return
        soltos = soltar_os_que_vibram(self.config)
        if not soltos:
            return
        for dono in soltos:
            with contextlib.suppress(Exception):
                escrever_rumble_no_dono(self.controller, dono, 0, 0)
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
        """Aplica a seção `speaker` de um perfil recém-ativado (SOM-02/E4).

        Injetado como `speaker_applier` do `ProfileManager` nas rotas de
        ativação (IPC `profile.switch`, autoswitch, ciclo por hotkey e restore
        de boot) e consumido por `ProfileManager.apply_speaker` /
        `reapply_speaker_on_connect`, que já decidiram, ANTES de chegar aqui,
        que há opinião a aplicar: perfil sem a seção não chama este método (sem
        opinião é silêncio, não ordem — tomar a posse dos bytes de áudio por um
        perfil que não pediu nada é a queixa de que a configuração do usuário
        nunca é respeitada, do lado do som).

        POR QUE ISTO FALA DIRETO COM O BACKEND, e não pelo `speaker.set` do IPC
        (a armadilha desta entrega, e a razão de a chamada estar aqui e não lá):
        o handler `_handle_speaker_set` arma a categoria manual `"audio"`
        (`_marcar_audio_manual`, decisão da E3) — que é EXATAMENTE a trava que
        `ProfileManager.apply_speaker` consulta para NÃO escrever. Um applier de
        perfil que passasse por aquele caminho armaria a trava na primeira
        ativação e todas as seguintes seriam descartadas em silêncio: o perfil
        pararia de funcionar depois do primeiro uso. A trava é o registro de um
        gesto do usuário; perfil reaplicado não é gesto do usuário e não pode carimbá-la.

        Pelo mesmo eixo, o lock de 30 s de `_emu_manual_ts` (mouse/modo/política
        de rumble) NÃO é consultado aqui: o gesto manual de áudio tem trava
        própria, por categoria, e já foi consultada rio acima. Empilhar o
        lock de emulação faria mexer no mouse silenciar o volume do perfil por
        meio minuto, sem que ninguém tivesse tocado no som.

        `volume` é OBRIGATÓRIO e vai sempre junto do `muted` (armadilha 1,
        medida: `set_speaker_volume` sem volume e sem preferência guardada toma
        a posse e manda ZERO, publicando `{'volume': 0, 'muted': True}`). O
        esquema do perfil já recusa a seção sem volume e o manager faz
        `int(secao.volume)`; a guarda abaixo é a terceira cerca, para um dublê
        ou um chamador novo não conseguirem produzir a chamada vazia.

        Vocabulário de retorno (R-03): `APLICADO`, `IGNORADO_SEM_CONTROLE`
        (nenhum handle para o `uniq` — nada foi escrito e ninguém mentiu
        "aplicado") e `FALHOU`.

        `rota` é o CANAL de saída (SOM-ROTA-01) e vem do `speaker.rota` do
        perfil. `None` — o default, e o que todo perfil de antes desta linha
        carrega — quer dizer **não tocar no `common[7]`**: aquele byte guarda a
        rota de saída (bits 4-5) E o caminho do microfone (o resto), e
        escrevê-lo inteiro apagaria o caminho do mic em silêncio. Quem preserva
        os outros bits é o `_byte_da_rota` do backend, que lê o valor vigente
        do handle antes de trocar só os dois bits da rota.

        **E A ROTA 3 CHEGA AO APARELHO COMO 2** — 22/09/2026, a razão está no
        corpo. Só por aqui: o `speaker.set` do IPC continua escrevendo o 3.
        """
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
        """Aplica a seção `mic` de um perfil recém-ativado (18/08/2026).

        PERFIL-GUARDA-O-MIC-01. Injetado como `mic_applier` do `ProfileManager`
        e consumido por `ProfileManager.apply_mic`, que já decidiu, ANTES de
        chegar aqui: que há opinião a aplicar (perfil sem a seção não chama
        este método) e se o
        `muted` atravessa. Desde a O-MUDO-E-DO-CONTROLE-01 o mudo é do controle
        e mora no `maquina.json`: ativação de perfil nenhuma o leva, e o único
        `muted` que chega aqui é o `True` do dono, pelo replug
        (`reapply_mic_on_connect`, `origin="replug"`). Aqui `muted=None`
        significa **não mexer no mudo**, e é o caso de toda ativação de perfil.

        DUAS CAMADAS, e por isso duas escritas separadas (a mesma separação que
        `mic.set` e `mic.volume.set` mantêm no IPC — juntá-las faria o produto
        prometer uma coisa e entregar outra):

        - `volume` tem DOIS DEGRAUS desde 09/09/2026 (MIC-VOLUME-02, decisão
          de produto `D-0909-O-VOLUME-DO-MIC-LIGA-O-BYTE-DO-APARELHO`): o ganho da
          FONTE de captura no PipeWire (camada 1) **e** o `common[6]` do
          aparelho, por `set_microphone_volume`. É a fonte no sistema que torna
          a feature universal — existe no cabo e no rádio —, e é o byte do
          aparelho que faz o número da tela ser o que a pessoa ouve do outro
          lado. **FATO SUBSTITUÍDO:** esta linha dizia que *"o DualSense não
          expõe registrador de ganho de microfone em transporte nenhum"*; o
          `hid-playstation` desta máquina NOMEIA o campo (`mic_volume`,
          `0x0 - 0x40`) e o ensaio mediu a captura mudando com ele, no
          cabo (`docs/data/ensaios.csv`,
          `folha-mic-volume-o-byte-age-cabo-0909`).
          `sem_fonte` NÃO é falha — por Bluetooth sem a ponte de áudio de pé não
          existe fonte de captura nenhuma, e dizer "aplicado" ali seria mentir.
          **E o byte do aparelho só sai quando a fonte saiu**, de propósito: um
          "aplicado" pela metade é o que faz esta casa remedir o mesmo defeito.
        - `muted` é o mudo do FIRMWARE do controle (camada 3), o único que apaga
          a luz vermelha do microfone e o único que tira o botão físico do microfone
          enquanto vigora.

        POR QUE ISTO FALA DIRETO COM O BACKEND, e não pelos handlers do IPC:
        pela MESMA razão do `apply_profile_speaker` — `mic.set`/`mic.volume.set`
        armam a categoria manual `"audio"` (desde 18/08/2026), que é
        exatamente a trava que `ProfileManager.apply_mic` consulta para NÃO
        escrever. Um applier de perfil que passasse por lá armaria a trava na
        primeira ativação e todas as seguintes seriam descartadas em silêncio.
        A trava é o registro de um gesto do usuário; perfil reaplicado não é gesto
        do usuário e não pode carimbá-la.

        Vocabulário de retorno (R-03): `APLICADO`, `IGNORADO_SEM_CONTROLE`
        (não havia fonte de captura nem handle para escrever — nada foi feito e
        ninguém mentiu "aplicado") e `FALHOU`.
        """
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
        """Registra gesto MANUAL na política de rumble"""
        self._emu_manual_ts = time.monotonic()
        self._rumble_policy_from_profile = False
        self._rumble_policy_before_profile = None

    def _seed_rumble_mult_observability(self) -> None:
        """Sincroniza `_last_auto_mult` com o mult efetivo da política vigente.

        MISC-08 item 1 (2026-07-18): `daemon._last_auto_mult` é a fonte do
        `rumble_mult_applied` do state_full, mas só era atualizado quando um
        caminho de rumble de fato COMPUTAVA (`reassert_rumble` exige rumble
        fixado; `_game_rumble_mult` exige FF do jogo). Em passthrough ocioso,
        aplicar um perfil com política fixa deixava o campo preso no default
        0.7 — ao vivo, `policy=max` + `rumble_mult_applied=0.7` no state_full
        parecia atenuação real do rumble do jogo. Política "auto" fica de
        fora de propósito: o valor da política é resolvido por bateria (com
        debounce) no próximo cômputo.
        """
        policy = self.config.rumble_policy
        if policy == "custom":
            self._last_auto_mult = float(self.config.rumble_policy_custom_mult)
        elif policy in RUMBLE_POLICY_MULT:
            self._last_auto_mult = RUMBLE_POLICY_MULT[policy]

    def _reapply_rumble_policy_to_active(self) -> None:
        """Re-aplica a política vigente ao rumble ATIVO (efeito imediato)."""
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
        """Solta todas as teclas/botões dos devices virtuais (mouse+teclado)."""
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
        """Thin wrapper — backcompat para testes que chamam daemon._start_hotkey_manager()."""
        from hefesto_dualsense4unix.daemon.subsystems.hotkey import start_hotkey_manager

        start_hotkey_manager(self)


    def _start_mouse_emulation(self) -> bool:
        """Thin wrapper — backcompat."""
        from hefesto_dualsense4unix.daemon.subsystems.mouse import start_mouse_emulation

        return start_mouse_emulation(self)


    def _start_gamepad_emulation(self) -> bool:
        """Thin wrapper — gamepad virtual (FEAT-DSX-GAMEPAD-FLAVOR-01)."""
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import start_gamepad_emulation

        return start_gamepad_emulation(
            self,
            flavor=self.config.gamepad_flavor,
            origin="profile",
            caminho=getattr(self, "_caminho_do_boot", None),
        )

    def _stop_gamepad_emulation(self) -> None:
        """Thin wrapper — para o gamepad virtual e libera o grab."""
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import stop_gamepad_emulation

        stop_gamepad_emulation(self)

    def _dispatch_gamepad_emulation(self, state: Any, buttons_pressed: frozenset[str]) -> None:
        """Thin wrapper — chamado pelo poll loop a cada tick."""
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import dispatch_gamepad

        dispatch_gamepad(self, state, buttons_pressed)

    def _start_keyboard_emulation(self) -> bool:
        """Thin wrapper — wire-up A-07 para FEAT-KEYBOARD-EMULATOR-01."""
        from hefesto_dualsense4unix.daemon.subsystems.keyboard import start_keyboard_emulation

        return start_keyboard_emulation(self)

    def _stop_keyboard_emulation(self) -> None:
        """Thin wrapper — backcompat e cleanup."""
        from hefesto_dualsense4unix.daemon.subsystems.keyboard import stop_keyboard_emulation

        stop_keyboard_emulation(self)

    def _dispatch_keyboard_emulation(self, buttons_pressed: frozenset[str]) -> None:
        """Thin wrapper — chamado pelo poll loop a cada tick."""
        from hefesto_dualsense4unix.daemon.subsystems.keyboard import dispatch_keyboard

        dispatch_keyboard(self, buttons_pressed)

    def _dispatch_so_a_saida_do_modo_jogo(self, buttons_pressed: frozenset[str]) -> None:
        """Com a emulação suprimida, só o botão de «Sair do modo jogo» chega ao teclado virtual.

        O teclado recebe o conjunto já filtrado: a borda dele aperta a saída uma vez, e toda outra
        tecla segue calada (e solta, se estava apertada).
        """
        from hefesto_dualsense4unix.daemon.subsystems.mouse import entregar_so_a_saida_ao_teclado

        device = self._keyboard_device
        if device is None:
            return
        entregar_so_a_saida_ao_teclado(self, device, buttons_pressed)

    def _prime_keyboard_emulation(self, buttons_pressed: frozenset[str]) -> None:
        """Thin wrapper — semeia o edge-tracker do teclado sem apertar."""
        from hefesto_dualsense4unix.daemon.subsystems.keyboard import prime_keyboard

        prime_keyboard(self, buttons_pressed)

    def _reassert_rumble(self, now: float) -> None:
        """Thin wrapper — backcompat e chamado pelo poll loop."""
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


    async def _start_plugins(self) -> None:
        """Inicializa o PluginsSubsystem se ``plugins_enabled`` (``hefesto plugin ligar``)."""
        from hefesto_dualsense4unix.daemon.context import DaemonContext
        from hefesto_dualsense4unix.daemon.subsystems.plugins import PluginsSubsystem

        ps = PluginsSubsystem()
        if not ps.is_enabled(self.config):
            return

        ctx = DaemonContext(
            controller=self.controller,
            bus=self.bus,
            store=self.store,
            config=self.config,
            executor=self._executor,
        )
        await ps.start(ctx)
        self._plugins_subsystem = ps


    async def _start_mods(self) -> None:
        """O supervisor das modificações (ADR-021): obedece ao ``mods.json``.

        O módulo se importa numa thread: o pydantic dos manifestos custa dezenas
        de milissegundos no disco frio, e o laço de 60 Hz já está girando.
        """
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
        """Inicializa o MetricsSubsystem se metrics_enabled (FEAT-METRICS-01)."""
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
        """Sobe o BtMicSubsystem se o opt-in estiver ligado (BT-MIC-REGISTRY-01)."""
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
        """Sobe o nó de som de cada DualSense — SOM-FIADO-01 (10/09/2026).

        POR QUE ELE FICOU FORA ATÉ HOJE, e os dois motivos MORRERAM
        -----------------------------------------------------------
        `daemon/subsystems/__init__.py` registrava a razão: o subsystem
        publicava um `module-null-sink` por controle e **nenhum
        `module-loopback`** — quatro entradas mudas na lista de som do usuário.

        * a rota do CABO chegou em 09/09 (SOM-POR-CONTROLE-01): o nó recebe
          uma `RotaDoNo` e sobe o `module-loopback` junto quando a rota existe;
        * a rota do RÁDIO chegou em 10/09: o som saiu de verdade pelo report
          `0x35`, e `AltoFalanteSubsystem._casar_as_pontes` constrói uma
          `PonteDeSomPorRadio` por controle;
        * e a guarda que fecha o par vive em `GerenciadorDeNosDeSom.
          reconciliar`: **sem rota, sem nó**. Quem não entrega não é
          publicado, então o sumidouro não pode nascer nem por acidente.

        A régua que trava tudo isto é
        `tests/unit/test_o_no_de_som_nao_nasce_sumidouro.py`, e mede o
        PRODUTO — sobe um `Daemon` de verdade e conta o que foi ao `pactl`.

        Espelha `_start_bt_mic`: um erro aqui vira
        `_failed_subsystems["alto_falante"]` pelo `_safe_start` do chamador, e
        o boot segue. Som que não sobe não pode derrubar o resto da mesa.
        """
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
        """Derruba os nós de som e as pontes de rádio. Idempotente."""
        if self._alto_falante_subsystem is not None:
            subsystem = self._alto_falante_subsystem
            self._alto_falante_subsystem = None
            await subsystem.stop()

    async def _start_conexoes(self) -> None:
        """Sobe o vigia das conexões de rádio (CONEXAO-ZUMBI-01)."""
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
        """Para o vigia das conexões. Idempotente."""
        if self._conexoes_subsystem is not None:
            subsystem = self._conexoes_subsystem
            self._conexoes_subsystem = None
            await subsystem.stop()

    async def _stop_bt_mic(self) -> None:
        """Para o BtMicSubsystem (DESLIGA o mic de cada controle). Idempotente."""
        if self._bt_mic_subsystem is not None:
            subsystem = self._bt_mic_subsystem
            self._bt_mic_subsystem = None
            await subsystem.stop()

    async def reconciliar_bt_mic(self) -> None:
        """Casa o subsystem com o que a declaração da mesa pede AGORA."""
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
        """Para o MetricsSubsystem de forma limpa. Idempotente."""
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
        """Inicia um subsystem isolando falhas (FEAT-DAEMON-RESILIENT-SUBSYSTEMS-01).

        `essencial` devolve a exceção com que o `run()` termina quando este
        subsistema não sobe; sem ele, a falha só entra no diário. Com a parada pedida, nada parte.
        """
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
        """Valida os perfis no boot e avisa o usuário se houver corrompidos"""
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
        """Detecta problemas de infra no boot e AVISA o comando de reparo
        (FEAT-SYSTEM-AUTOREPAIR-BOOT-01). Nunca roda sudo/reparo sozinho.
        Best-effort: nunca derruba o boot, e roda num fio próprio.

        O aviso vai ao log em `warning` (`journalctl --user -u
        hefesto-dualsense4unix.service | grep system_check_warning`); a cura
        da casa que uma atualização desfez vai também à notificação, uma vez
        por kernel (A-ABA-SISTEMA-DIZ-QUANDO-A-ATUALIZACAO-DESFEZ-UMA-CURA-01).
        """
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
        """Thin wrapper — backcompat para testes que acessam o método diretamente."""
        from hefesto_dualsense4unix.daemon.subsystems.poll import evdev_buttons_once

        return evdev_buttons_once(self)

    def _dispatch_mouse_emulation(self, state: Any, buttons_pressed: frozenset[str]) -> None:
        """Thin wrapper — backcompat para testes que acessam o método diretamente."""
        from hefesto_dualsense4unix.daemon.subsystems.mouse import dispatch_mouse

        dispatch_mouse(self, state, buttons_pressed)

    def _wire_identity_registry(self) -> None:
        """Cria o registro de identidade e injeta o provider de cor no backend.

        COR-01/COR-03: SÓ quando o backend suporta a injeção
        (`set_auto_output_provider` — o PyDualSenseController real). Com o
        FakeController fica tudo desligado: `identity_registry` permanece
        None, nenhum `controllers.json` é lido/escrito e o reconcile do poll
        loop é no-op — testes/smoke herméticos por construção. Best-effort:
        falha aqui loga warning e o daemon segue (LEDs caem no broadcast
        histórico).
        """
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
        """Reconcilia o registro com os controles conectados (tick lento ~2s).

        COR-01 (D2): marca desconectados (slot vira RESERVA do MAC) — por isso
        roda TAMBÉM offline (o gate de `is_connected` do poll loop não pode
        engolir a transição para zero controles). Fonte do conjunto:
        `describe_controllers` do backend (getattrs baratos, sem HID I/O) —
        nunca no caminho quente por evento. No-op sem registro (backend fake)
        ou sem a API.

        R-24 (auditoria 25/07): a ORDEM importa agora. O `sync_connected`
        passou a ATRIBUIR slot a quem chegou sem número (era só o provider de
        cor que atribuía, e enquanto ele não rodava o piso lido pelos
        EXTERNOS valia 0 — o Pro Nintendo abocanhava o slot 1 e os DualSense
        nasciam 2 e 3). Isto aqui montava um `set`, que numeraria por hash;
        agora entrega a ordem de `describe_controllers` (primário primeiro),
        que é a mesma ordem que a GUI e a CLI listam.
        """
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
        """O primário segue a carta 1, no tique lento (O-MODO-XBOX-NAO-E-QUEDA-02)."""
        seguir = getattr(self.controller, "seguir_a_carta", None)
        if not callable(seguir):
            return
        try:
            seguir()
        except Exception as exc:
            logger.warning("seguir_a_carta_falhou", err=str(exc))

    def _amostrar_bateria(self, agora: float) -> None:
        """Sonda a carga de cada controle e deixa no journal o que valer linha."""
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
        """Cria o registro de externos + o aplicador de LED do tick lento."""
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
        """Agenda o tick de LED dos externos como TASK auxiliar (HANG-01)."""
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
        """Corpo da TASK do tick de LED dos externos (HANG-01)."""
        sync = self._external_led_sync
        if sync is None:
            return
        try:
            await asyncio.wait_for(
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
        """O appid do jogo aberto AGORA, com o jogo na autoridade; senão ``None``."""
        if self.display_authority != "game":
            return None
        appid = self._appid_da_evidencia
        return appid if isinstance(appid, int) and appid > 0 else None

    @property
    def display_authority(self) -> str:
        """Autoridade de exibição CORRENTE ('game'|'daemon'|'unknown')."""
        signal = self._game_signal
        return signal.authority if signal is not None else "unknown"

    def _wire_game_signal(self) -> None:
        """Cria o `GameSignal` (NUMA-01) e injeta a autoridade no backend real."""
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
        """S-5: injeta o opener broker-aware no backend p/ a calibração 0x05."""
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
        """O-NO-NASCE-FECHADO-01: injeta no backend o abridor do handle (o fd do broker)."""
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
        """Os nós que a exposição do Modo Nativo segura AGORA. Dono único."""
        nos = getattr(self, "_nos_do_modo_nativo", None)
        if not isinstance(nos, set):
            nos = set()
            self._nos_do_modo_nativo = nos
        return nos

    @staticmethod
    def _no_de_fisico_esta_aberto(no: str) -> bool:
        """O nó responde a QUEM VAI ABRIR — o jogo, com o uid de quem usa."""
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
        """Abre (ou solta) o físico para o JOGO enquanto o Modo Nativo dura."""
        self._reconciliar_exposicao_do_modo_nativo(ligar=ligar)

    def _reconciliar_exposicao_do_modo_nativo(
        self, *, ligar: bool | None = None
    ) -> None:
        """A exposição do Modo Nativo segue o APARELHO, não o instante.

        AUDITORIA DA O-NO-NASCE-FECHADO-01 (20/09/2026), bloqueantes 1 e 2 —
        e os dois eram o MESMO defeito: a exposição era um ato único, disparado
        pelo gesto de ligar o modo. Um ato único não sobrevive a nada.

        1. **Não sobrevivia a REINICIAR o daemon.** No boot, `start()` lê o
           modo do disco (`load_native_mode`) e escreve o flag direto em
           `_native_mode` + `store` — `set_native_mode()` NÃO é chamado, e o
           early-return de idempotência dele (`if enabled == self._native_mode`)
           faz com que religar o modo pela tela também não chame. Resultado
           com a cura instalada: rebootar em Modo Nativo deixava o nó
           `0600 root` e o jogo levava `EACCES`, sem conserto pela interface.
        2. **Não sobrevivia a um REPLUG.** A lease apontava para um
           `/dev/hidrawN` CONCRETO. Cabo↔rádio, hub, controle que dorme: o nó
           renasce fechado pela regra udev e não há notificação udev→broker.
           Se o número mudasse, a lease ficava pendurada num nó morto; se
           fosse o mesmo, a contabilidade do broker seguia dizendo «exposto».

        A CURA NÃO PRECISOU DE PEÇA NOVA, e é por isso que cabe aqui: quem
        já sabe do aparelho a cada 2 s é o `_poll_loop`, e quem já reaplica a
        ACL sem acreditar em memória é o próprio broker — o `_cmd_expose`
        SEMPRE confere o fs e escreve o que difere antes de contabilizar («um
        nó recriado com o mesmo `hidrawN` nasceu FECHADO pela regra udev, e o
        estado em memória não é prova de nada»). Faltava alguém PERGUNTAR de
        novo. É este laço.

        TRÊS ATOS, nesta ordem, e nenhum é o mesmo:
          1. SOLTAR o que saiu da mesa — ou tudo, quando o modo desliga;
          2. EXPOR o que entrou;
          3. REAFIRMAR o que renasceu fechado — medido no nó (`os.access`),
             não na lembrança. Sem isto o replug que devolve o MESMO número
             passa despercebido.

        O custo por tique com tudo em ordem: um `os.access` por controle. O
        `_logar_transicao` do cliente já rebaixa reafirmação a `debug`, então
        isto não volta a encher o journal como o `hidraw_broker_hidden` de
        15/08 (717 linhas em 2 h 51).

        Best-effort integral: broker ausente ⇒ nada acontece e o modo segue
        (numa máquina sem a cura, o nó já está aberto).
        """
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
                """Fecha sobre `no_alvo` de VERDADE — a lambda no laço não fecha."""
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
        """Agregado `game_open` de TODOS os vpads (P1 + co-op, NUMA-01)."""
        return any(bool(getattr(vpad, "game_open", False)) for vpad in _os_pads_virtuais(self))

    def _jogos_nos_pads(self) -> dict[str, Any]:
        """``{identidade do físico: Segurador}`` de cada pad que um jogo segura (o do dono)."""
        from hefesto_dualsense4unix.integrations.quem_segura_o_pad import leitor_do_dono

        return leitor_do_dono(self)(_os_pads_por_alvo(self))

    def _processo_no_pad(self) -> str | None:
        """O nome do primeiro jogo que segura um pad virtual, ou ``None``.

        A resposta por pad da mesma varredura fica no backend, para a abertura do portão.
        """
        jogos = self._jogos_nos_pads()
        guardar = getattr(self.controller, "set_jogos_nos_pads", None)
        if callable(guardar):
            guardar(jogos)
        segurador = next(iter(jogos.values()), None)
        return (segurador.nome or str(segurador.pid)) if segurador is not None else None

    def _manager_de_selecao(self) -> Any:
        """`ProfileManager` de LEITURA do daemon, cacheado (MODO-01/B5)."""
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
        """NUMA-01 evidência #2: a janela corrente casa regra de jogo do
        autoswitch (`mode.kind == "gamepad"`, match ESPECÍFICO — não o
        `MatchAny` catch-all do perfil fallback). Cobre GOG/Heroic fora da
        Steam pelo MESMO mecanismo de seleção do autoswitch
        (`ProfileManager.select_for_window`). Best-effort: qualquer falha
        ao carregar perfis do disco devolve False — o chamador
        (`_gather_game_signal_inputs`) já roda protegido por try/except no
        tick.

        SINAL-DE-JOGO-01 (31/07): a pergunta passou a levar a janela INTEIRA.
        A pergunta chegava aqui com `wm_class` e mais nada, e o `MatchCriteria` é um E
        entre os campos preenchidos com alvo ausente reprovando por decisão
        escrita (`profiles/schema.py`, `_casa_sem_caixa`) — então qualquer perfil
        com `window_title_regex` ou `process_name` devolvia False SEMPRE, sem
        erro nenhum. Medido nos 15 perfis do disco do usuário: dos seis perfis de jogo,
        um só casava aqui, e por uma `wm_class` `steam_app_*` que a evidência
        nº 1 já pegava sozinha — a evidência nº 2 era letra morta.

        Tradeoff registrado (o mesmo que a AUTOMATISMO-MORTO-01 discute no
        cadeado, por outra porta): com o título valendo, um regex solto de
        título passa a poder declarar "é jogo" a partir de uma janela que não é
        jogo — medido no disco do usuário, uma aba de navegador chamada "Portal 2"
        casa o `coop_local` (prioridade 75, `mode: gamepad`, só título) e vence
        o `Navegação` (prioridade 50). Aqui o consumidor é o sinal de EXIBIÇÃO,
        não a troca de perfil; quem quiser fechar isso mexe no perfil, não neste
        probe.
        """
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
        """Reúne TODA evidência de `classify()` (NUMA-01) — roda no executor."""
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
        """Tick lento (~2s) do sinal "jogo real ativo" (NUMA-01)."""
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
        """Encerra a autoridade `game` agora, pela borda `game -> daemon` do tique.

        Quem chama é o arme de um lançamento sem outro jogo vivo (`launch_env`): a soltura
        e a borda são as do tique, nenhuma cópia. O `anterior` do tique é lido DEPOIS da
        varredura, e por isso ele vê a volta a `game` se o arme encerrou durante a varredura.
        """
        signal = self._game_signal
        if signal is None or not signal.encerrar(evidencia):
            return False
        _soltar_o_pad_do_lancamento(self, MOTIVO_DA_AUTORIDADE)
        signal.na_borda(self, "game", "daemon")
        return True


    _steam_jogo_task: asyncio.Task[Any] | None = None
    _game_signal_task: asyncio.Task[Any] | None = None

    def _schedule_steam_jogo_tick(self) -> None:
        """Tique lento (~2 s) da pergunta *"há jogo da Steam aberto?"*.

        ABA-DO-JOGO-01 (10/08/2026). Nenhuma capacidade nova: quem responde é a
        `steam_game_running_appid`, que existe desde 08/08 (RELANCAR-AGORA-01) e
        até hoje só era chamada por gesto do usuário, dentro da janela. O que muda é
        que o fato passa a VIAJAR — o daemon o publica no store, o `state_full` o
        leva, e a janela deixa de ter que adivinhar.

        **Por que no daemon e não na janela**, que já tem executor próprio: a
        pergunta é uma varredura de `/proc` e as respostas seriam idênticas em
        três consumidores (janela, applet, CLI). Uma sonda a 0,5 Hz no daemon
        serve os três; três sondas a 0,5 Hz cada seriam a mesma resposta paga
        três vezes.

        **Por que agendado e não `await` inline** (HANG-01, a lição do tique dos
        externos, escrito duas telas acima): `pgrep` é `fork`+`exec`, e um `fork`
        que engasga — memória apertada, `/proc` gigante — pendura QUEM ESPERAR.
        O poll loop é a rota do controle para o jogo e não pode ficar pendurado
        por uma pergunta de cosmética de aba. Aqui ele só AGENDA; se a sonda
        anterior não voltou, este tique simplesmente não acontece.

        Falha é silêncio de propósito: sem resposta, `set_steam_jogo_appid` não é
        chamado, o `steam_jogo_lido` do store fica como está, e a janela mantém a
        aba exatamente como estava. O contrário — tratar "não consegui
        perguntar" como "não há jogo" — sumiria com a aba debaixo de quem usa no meio da
        partida, que é o oposto do pedido.
        """
        task = self._steam_jogo_task
        if task is not None and not task.done():
            return
        self._steam_jogo_task = asyncio.create_task(
            self._sondar_steam_jogo(), name="steam_jogo_tick"
        )

    async def _sondar_steam_jogo(self) -> None:
        """Corpo da TASK da sonda (ABA-DO-JOGO-01). Ver `_schedule_steam_jogo_tick`."""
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
            """O mouse e o teclado do desktop soltam tudo na borda em que o laço os larga."""
            nonlocal alimentou_o_desktop
            if alimentou_o_desktop and not agora:
                from hefesto_dualsense4unix.daemon.subsystems.mouse import (
                    soltar_os_virtuais_do_desktop,
                )

                soltar_os_virtuais_do_desktop(self)
            alimentou_o_desktop = agora

        def esquecer_a_leitura_publicada() -> None:
            """A mesa vazia no store e no `_last_state` (ONDA0-Z5/T1)."""
            self.store.clear_controller_state()
            self._last_state = None

        def terminar_o_tique(tick_started: float) -> None:
            """A manutenção do tique, DEPOIS da entrada, e a medida dele.

            Cada relógio lento tem fase própria (`RELOGIOS_LENTOS`), então um
            tique carrega poucos deles; a entrada (ler, `forward_all`,
            `dispatch_gamepad`) já foi ao jogo quando este corpo roda. O que
            demora de verdade (o sinal do jogo, a sonda da Steam, o LED
            externo) sai do fio em tarefa.
            """
            assentado = tick_started >= self._input_ready_at
            retidos = frozenset[str]() if assentado else _RETIDOS_NO_ASSENTAMENTO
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
            andar_os_acionadores(self)
            grace_passed = tick_started >= self._input_ready_at
            if grace_passed:
                with passos.isolado("coop_repasse"):
                    get_coop_manager(self).forward_all()
                fechar_o_p1_que_nasceu(self)
            if not self.controller.is_connected():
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
                with contextlib.suppress(asyncio.TimeoutError):
                    await _esperar_o_tique(self, stop_event, period)
                    break
                continue
            try:
                state = await self._run_tick_blocking(self.controller.read_state)
            except Exception as exc:
                if passos.falhou("leitura", exc):
                    registrar_queda_da_bateria(self, "poll_read_failed", tick_started)
                    if was_connected:
                        esquecer_a_leitura_publicada()
                    quem = primary_identity(self)
                    soltar_o_que_o_controle_segurava(self, quem)
                    queda = {"reason": str(exc), "uniq": quem}
                    self.bus.publish(EventTopic.CONTROLLER_DISCONNECTED, queda)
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

            grace_passed = tick_started >= self._input_ready_at
            from hefesto_dualsense4unix.daemon.subsystems.mouse import atender_a_acessivel

            with passos.isolado("acessivel"):
                atender_a_acessivel(self, grace_passed and not self._paused)
            gamepad_dispatched = False
            if grace_passed and self._gamepad_device is not None:
                with passos.isolado("pad"):
                    self._dispatch_gamepad_emulation(state, buttons_pressed)
                gamepad_dispatched = True

            input_ready = grace_passed and not self._paused and not self._native_mode
            if not input_ready:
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

                    self._prime_keyboard_emulation(botoes_para_o_teclado(self, buttons_pressed))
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

            emu_buttons = buttons_pressed
            emu_l2, emu_r2 = state.l2_raw, state.r2_raw
            if self._hotkey_manager is not None:
                blocked = self._hotkey_manager.combo_buttons_active(
                    buttons_pressed,
                    de=primary_identity(self),
                    gatilhos=(state.l2_raw, state.r2_raw),
                )
                if blocked:
                    emu_buttons = buttons_pressed - blocked
                emu_l2, emu_r2 = sem_o_eixo_do_gesto(
                    self, primary_identity(self), buttons_pressed,
                    (state.l2_raw, state.r2_raw), emu_l2, emu_r2,
                )
            navegacao = getattr(self, "_navegacao_interna", None)
            if navegacao is not None:
                emu_buttons = navegacao.calar_o_alt_tab(
                    emu_buttons, mouse_ligado=self.config.mouse_emulation_enabled
                )

            with passos.isolado("foco_da_supressao"):
                self.seguir_o_foco_na_supressao()
            from hefesto_dualsense4unix.core.acessivel import ACESSIVEL
            from hefesto_dualsense4unix.daemon.subsystems.mouse import (
                botoes_com_os_gatilhos,
                botoes_para_o_teclado,
                despachar_no_jogo,
            )

            com_acessivel = ACESSIVEL.vale() is not None
            emu_active = (
                not self._emulation_suppressed and uso_geral_vale(self) and not com_acessivel)

            emu_buttons = botoes_com_os_gatilhos(emu_buttons, emu_l2, emu_r2)
            alimentar_o_desktop(emu_active and not gamepad_dispatched)
            if gamepad_dispatched:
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
                with passos.isolado("big_picture"):
                    if com_acessivel:
                        levar_o_big_picture(self, None, frozenset())
                    else:
                        emu_buttons = levar_o_big_picture(self, None, emu_buttons)[0]
                maos = None
                if emu_active:
                    from hefesto_dualsense4unix.daemon.subsystems.mouse import (
                        maos_do_computador,
                    )

                    with passos.isolado("maos_do_tique"):
                        maos = maos_do_computador(self, state, emu_buttons, (emu_l2, emu_r2))
                self._maos_do_tique = maos
                from hefesto_dualsense4unix.daemon.subsystems.mouse import (
                    clique_escolhido_no_desktop,
                )

                with passos.isolado("clique_escolhido"):
                    clique_escolhido_no_desktop(self, maos)
                if self._mouse_device is not None and emu_active:
                    with passos.isolado("mouse"):
                        self._dispatch_mouse_emulation(state, emu_buttons)
                else:
                    from hefesto_dualsense4unix.daemon.subsystems.mouse import (
                        discard_touchpad_motion,
                        soltar_o_cursor,
                        soltar_o_mouse,
                    )

                    if emu_active:
                        soltar_o_mouse(self)
                    else:
                        soltar_o_cursor(self)
                    if self._touchpad_reader is not None:
                        discard_touchpad_motion(self)

                if emu_active:
                    from hefesto_dualsense4unix.daemon.subsystems.mouse import (
                        teclas_do_analogico_no_desktop,
                    )

                    teclas_do_analogico_no_desktop(self, state, maos)

                if self._keyboard_device is not None:
                    with passos.isolado("teclado"):
                        no_teclado = botoes_para_o_teclado(self, emu_buttons, maos)
                        if com_acessivel:
                            self._prime_keyboard_emulation(no_teclado)
                        elif not emu_active:
                            self._dispatch_so_a_saida_do_modo_jogo(no_teclado)
                        elif self._teclado_so_no_jogo:
                            self._prime_keyboard_emulation(no_teclado)
                        else:
                            self._dispatch_keyboard_emulation(no_teclado)

            self._maos_do_tique = None
            despachar_no_jogo(
                self, state, emu_buttons, no_jogo=gamepad_dispatched, gatilhos=(emu_l2, emu_r2))

            from hefesto_dualsense4unix.daemon.subsystems.poll import observar_os_atalhos

            with passos.isolado("atalhos"):
                observar_os_atalhos(
                    self, buttons_pressed, now=tick_started,
                    gatilhos_do_posto=(state.l2_raw, state.r2_raw),
                )

            if self._plugins_subsystem is not None:
                with passos.isolado("plugins"):
                    active_profile = self.store.active_profile
                    self._plugins_subsystem.tick(state, active_profile)

            pressed_now = current_buttons - previous_buttons
            released_now = previous_buttons - current_buttons
            for name in sorted(pressed_now):
                self.bus.publish(EventTopic.BUTTON_DOWN, {"button": name, "pressed": True})
                self.store.bump("button.down.emitted")
                if self._plugins_subsystem is not None:
                    self._plugins_subsystem.dispatch_button_down(name)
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
        """Como `_run_blocking`, no pool `hefesto-fundo` das sondas (quem segura o hidraw, o sinal
        de jogo, a Steam): o `connect` e a escrita no controle nunca esperam a sonda
        (O-POOL-DA-ENTRADA-SO-LEVA-ENTRADA-01)."""
        if self._executor_de_fundo is None:
            if self._is_stopping():
                raise RuntimeError("o serviço está parando")
            self._executor_de_fundo = _pool_de_fundo()
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._executor_de_fundo, fn, *args)

    async def _run_external_blocking(self, fn: Callable[..., Any], *args: Any) -> Any:
        """Como `_run_blocking`, mas no pool DEDICADO `hefesto-ext` (HANG-01)."""
        assert self._external_executor is not None, (
            "external executor não inicializado"
        )
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._external_executor, fn, *args)

    async def _run_tick_blocking(self, fn: Callable[..., Any], *args: Any) -> Any:
        """Como `_run_blocking`, mas no fio DEDICADO `hefesto-tique`, de um pedido por vez.

        A leitura do tique não entra na fila do pool das varreduras e das conexões
        (D-2511-O-TIQUE-LE-O-CONTROLE-NUM-FIO-SO-DELE). O fio nasce no primeiro pedido.
        """
        if self._tick_executor is None:
            self._tick_executor = ThreadPoolExecutor(
                max_workers=1, thread_name_prefix="hefesto-tique"
            )
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._tick_executor, fn, *args)

    def _is_stopping(self) -> bool:
        return self._stop_event is not None and self._stop_event.is_set()

    def _arm_input_grace(self) -> None:
        """Rearma o período de assentamento pós-conexão (BUG-DAEMON-CONNECT-"""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        self._input_ready_at = loop.time() + INPUT_GRACE_SEC


    _central_do_radio: Any = None

    async def _start_central_do_radio(self) -> None:
        """Sobe a central e abre o dono do BlueZ — decisão registrada, 23/09."""
        if fake_mode_enabled():
            return
        from hefesto_dualsense4unix.integrations.central_do_radio import CentralDoRadio

        central = CentralDoRadio(movimento=self._movimento_para_a_central)
        self._central_do_radio = central
        await asyncio.to_thread(central.ligar)
        central.comecar_a_faxina()

    def _movimento_para_a_central(self, uniq: str) -> float | None:
        """Os Hz do nó de movimento deste controle AGORA, pelo ``SensorHub`` do IPC"""
        servidor = self._ipc_server
        garantir = getattr(servidor, "_garantir_sensor_hub", None)
        if not callable(garantir):
            return None
        hz = garantir().hz_do_movimento(uniq)
        return float(hz) if isinstance(hz, (int, float)) and not isinstance(hz, bool) else None

    def _garantir_sensor_hub(self) -> Any:
        """O ``SensorHub`` da sessão — o MESMO do IPC —, para a mira do tique."""
        garantir = getattr(self._ipc_server, "_garantir_sensor_hub", None)
        if not callable(garantir):
            return HUB_AUSENTE
        return garantir()

    def _garantir_cursor_do_toque(self) -> Any:
        """O cursor que o touchpad move pelo Hefesto — um por sessão, ou ``None``."""
        cursor = getattr(self, "_cursor_do_toque", None)
        if cursor is not None:
            return cursor or None
        from hefesto_dualsense4unix.integrations.uinput_mouse import CursorDoToque

        novo = CursorDoToque()
        if not novo.start():
            self._cursor_do_toque: Any = False
            return None
        self._cursor_do_toque = novo
        return novo

    async def _start_ouvido_do_usb(self) -> None:
        """A-CADEIA-USB-SE-RECONHECE-EM-QUALQUER-PC-01: o que entra, sai, volta e muda de
        velocidade no barramento vai ao ``usb-diario.jsonl``."""
        from hefesto_dualsense4unix.daemon.subsystems.ouvido_do_usb import start_ouvido_do_usb

        start_ouvido_do_usb(self)

    @property
    def arranjo_do_desktop(self) -> str:
        """O arranjo do modo `desktop`: ``navegacao`` ou ``point_and_click``.

        O do perfil ativo (`mode.arranjo`, que o estilo de jogo escreve) e, sem ele, o guardado
        na sessão. O «Point and click» e a «Navegação» são o mesmo modo do serviço com tabelas de
        botões diferentes; o `state_full` o publica como ``desktop_arranjo``.
        """
        return self._arranjo_do_perfil or self._arranjo_da_sessao()

    def _arranjo_da_sessao(self) -> str:
        """O último arranjo que um gesto escolheu, guardado na sessão."""
        guardado: str | None = getattr(self, "_arranjo_do_desktop", None)
        if guardado is None:
            from hefesto_dualsense4unix.utils.session import load_arranjo_do_desktop

            guardado = load_arranjo_do_desktop()
            self._arranjo_do_desktop = guardado
        return guardado

    def _guardar_o_arranjo(self, arranjo: str | None) -> str:
        """Grava o arranjo pedido (um valor fora da lista é ignorado) e devolve o que vale.

        O arranjo pedido é o gesto mais novo: vale por cima do arranjo do perfil ativo.
        """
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
        """O perfil cujas tabelas de botões o arranjo aplica, ou ``None`` sem o que aplicar.

        Na ``navegacao``, o perfil ativo (as linhas da aba Navegação). No ``point_and_click``, o
        «Perfil jogo - navegação» (`mouse.point_and_click`): o molde dá os `button_actions` dele,
        e um perfil salvo dá os `button_actions` e os `key_bindings`. O resto segue o perfil ativo.
        """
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
        """A vista do perfil `nome`; durante o arme, da lista que ele leu fora do laço."""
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
        """`key_bindings` e `button_actions` de ``profile`` nos dois devices, pelos appliers."""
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
        """O serviço está no modo `desktop`: sem Modo Nativo e sem o gamepad virtual de pé."""
        gamepad_on = self.config.gamepad_emulation_enabled and self._gamepad_device is not None
        return not self._native_mode and not gamepad_on

    def _repor_o_point_and_click(self) -> bool:
        """Depois de uma ativação, o `desktop` no Point and click volta à tabela dele.

        A ativação (o autoswitch, o boot, a troca de perfil) escreve nos devices as tabelas do
        perfil, que são as da Navegação; com o Point and click de pé, a tabela dele volta por cima.
        Nunca levanta.
        """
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
        """A seção `mode` do perfil (:meth:`_o_modo_do_perfil`), e o Point and click por cima.

        É o último applier da ativação, depois das tabelas do perfil: no `desktop` com o arranjo
        ``point_and_click``, a tabela do «Perfil jogo - navegação» volta. O arranjo é o do perfil
        (`mode.arranjo`) e, sem ele, o da sessão (D-2710-O-POINT-AND-CLICK-E-ESTILO-COM-A-TABELA-
        DA-06).
        """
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
    """Solta da camada da usuária o teto de quem ENTRA na economia."""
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
    """O hub que ainda não há: as duas torneiras do roteador respondem ``None``."""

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
    """Os relógios lentos do tique, cada um na grade da sua fase."""

    __slots__ = ("_periodo", "_proximo")

    def __init__(self, desde: float) -> None:
        self._periodo = {nome: periodo for nome, periodo, _fase in RELOGIOS_LENTOS}
        self._proximo = {nome: desde + fase for nome, _periodo, fase in RELOGIOS_LENTOS}

    def vencidos(self, agora: float, *, retidos: frozenset[str] = frozenset()) -> list[str]:
        """Os relógios que vencem em ``agora``, rearmados na grade (a fase fica).

        Um relógio ``retido`` segue vencido e não é rearmado: dispara no primeiro
        tique em que sair da retenção.
        """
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
    """O laço que renasce: quem o cria, a linha da morte, e a conta das mortes seguidas."""

    fabrica: Callable[[], Coroutine[Any, Any, Any]]
    evento: str
    guardar: Callable[[asyncio.Task[Any]], Any] | None
    mortes: int = 0
    nasceu_em: float = 0.0


class _TarefasVigiadas(list["asyncio.Task[Any]"]):
    """As tarefas do serviço: a que morre com exceção fora da parada vai ao diário com a pilha.

    Todo ``append`` vigia a tarefa (os subsistemas acrescentam as deles aqui). O laço nascido por
    :meth:`nascer` tem dono: morto, sai da lista e renasce com o recuo dobrando de
    ``RECUO_DO_LACO_S`` até ``TETO_DO_RECUO_DO_LACO_S``; a morte além de
    ``TETO_DE_MORTES_SEGUIDAS`` para o serviço com ``CODIGO_DO_LACO_QUE_NAO_VOLTA``, e o systemd o
    reinicia. Uma vida de ``VIDA_QUE_ZERA_AS_MORTES_S`` zera a conta.
    """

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
        """Lança o laço ``nome`` com dono; ``evento`` é a linha da morte no diário."""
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
    """O laço que não voltou sai com código de falha: o systemd reinicia ou chama a presença."""
    codigo = getattr(daemon, "_codigo_de_saida", None)
    if codigo is not None:
        raise SystemExit(codigo)


def _gravar_medida(store: Any, nome: str, valor: int) -> None:
    """Põe ``valor`` no contador ``nome`` (a medida, não a soma). Só o laço escreve."""
    store.bump(nome, valor - store.counter(nome))


def _no_fio_de_um_laco() -> bool:
    """Este fio roda um laço agora? Quem está nele não pode esperar disco."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


def _gravar_o_modo_no_fio(
    ativo: str | None, *, kind: str, marca: MarcaDoEscritor | None = None, **modo: Any
) -> str | None:
    """O corpo de `Daemon.gravar_o_modo_escolhido`, no fio do perfil. Nunca levanta.

    Solta a `marca` do escritor ao gravar e ao falhar, e o `finally` cobre qualquer saída.
    """
    try:
        return _gravar_o_modo_sob_a_trava(ativo, kind=kind, **modo)
    finally:
        if marca is not None:
            marca.soltar()


def _acender_o_escritor(daemon: Any, porta: object) -> MarcaDoEscritor | None:
    """A marca do escritor do modo, acesa antes da derrubada do pad velho; None sem `porta`."""
    from hefesto_dualsense4unix.daemon import launch_env

    return launch_env.acender_o_escritor(daemon, porta)


def _gravar_o_modo_sob_a_trava(ativo: str | None, *, kind: str, **modo: Any) -> str | None:
    from hefesto_dualsense4unix.daemon import launch_env
    from hefesto_dualsense4unix.profiles.manager import (
        gravar_o_modo_escolhido_no_computador,
        gravar_o_modo_no_perfil_ativo,
        nome_do_perfil_que_grava,
        sob_a_trava_do_perfil,
    )

    nome = nome_do_perfil_que_grava(ativo)
    try:
        sob_a_trava_do_perfil(
            gravar_o_modo_escolhido_no_computador, nome, kind=kind,
            caminho=modo.get("caminho"), mascara=modo.get("mascara"), arranjo=modo.get("arranjo"))
    except Exception as exc:
        logger.warning(
            "modo_escolhido_nao_foi_ao_computador", kind=kind, porta=modo.get("porta"),
            err=str(exc))
    try:
        appid = launch_env.launch_session_appid()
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


def _pool_de_fundo() -> PoolQueDizQuem:
    return PoolQueDizQuem(max_workers=1, thread_name_prefix="hefesto-fundo", rotulo=POOL_DE_FUNDO)


class CuraDoEvdev:
    """O leitor de evdev preso num nó velho se cura só depois do evento «`/dev/input` mudou».

    O tique nunca espera a cura: o ouvinte do dono do evento a agenda no pool da entrada, uma só
    em voo, e o evento que chega no meio da cura pede mais uma. Sem dono armado (kernel sem
    ``inotify``), o relógio de ``EVDEV_WATCHDOG_SEC`` é a rede, também sem ``await`` no tique
    (O-POOL-DA-ENTRADA-SO-LEVA-ENTRADA-01).
    """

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
    """Mede cada tique do `_poll_loop` e o publica nos contadores, só ao fechar a janela.

    ``poll.tique.medidos`` e ``estouros`` (acima do período do poll, 16,7 ms a 60 Hz) somam a
    cada tique; ``p99_us``, ``pior_us`` e ``relogio.<nome>`` valem a última janela. O corpo
    não vê o laço parado: quem vê é o atraso (``atraso_p99_us`` e ``atraso_pior_us``, o acordar
    real contra o previsto), o maior intervalo entre tiques (``intervalo_pior_us``) e a maior
    fila do pool das varreduras (``espera_pool_pior_us``; a leitura do tique corre fora do
    pool, no fio ``hefesto-tique``). A janela esquece; o que vale desde a subida é
    ``poll.laco.*`` e ``poll.pool.*``.
    """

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
        """O começo do tique: ``previsto`` é o prazo da espera; sem espera, não há atraso."""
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
        """O atraso, o intervalo e a fila da janela; medida que não houve não sai como zero."""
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
    for nome in ("core", "daemon", "integrations", "mods", "plugin_api", "profiles", "utils")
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
    """Todo módulo que o serviço importa de dentro de função, fora do fio do laço.

    O import preguiçoso no laço custou 16 s numa subida com o disco ocupado, e a parada só mudava
    de módulo: quem sobra frio paga o disco no tique ou no gesto. Módulo que não sobe aqui segue
    pelo import de quem o usa, que diz o erro.
    """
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
    """A porta das modificações, importada só quando o serviço a abre.

    O ``from … import`` fica no corpo, e não num ``importlib.import_module``
    com o nome em texto, para que o caminho do serviço ao supervisor seja
    import de verdade: lido pelo mypy e pelo mapa do que o produto alcança.
    """
    from hefesto_dualsense4unix.mods.supervisor import supervisor_do_servico

    return supervisor_do_servico


def _agendar_o_sinal_de_jogo(daemon: Any) -> None:
    """Agenda o tique do sinal de jogo como TAREFA, como a sonda da Steam.

    O `_gather_game_signal_inputs` roda no executor (varre `/proc`, lê os
    marcadores); o tique só agenda, e se o anterior não voltou este não nasce.
    """
    tarefa = getattr(daemon, "_game_signal_task", None)
    if tarefa is not None and not tarefa.done():
        return
    daemon._game_signal_task = asyncio.create_task(
        _corpo_do_sinal_de_jogo(daemon), name="game_signal_tick"
    )


async def _corpo_do_sinal_de_jogo(daemon: Any) -> None:
    """O corpo da tarefa do sinal de jogo: a falha vai ao diário, não ao laço."""
    try:
        await daemon._sync_game_signal()
    except Exception as exc:
        logger.warning("game_signal_tique_falhou", err=str(exc))
    await _a_troca_que_o_jogo_adiou(daemon)


async def _a_troca_que_o_jogo_adiou(
    daemon: Any, *, relogio: Callable[[], float] = time.monotonic
) -> None:
    """O install com jogo em cena adiou a troca; com o jogo fechado, a troca sai fora do serviço.

    Fechado de vez é a ``EsperaSemJogo`` da troca: o intervalo entre um jogo e o seguinte não
    conta. O disparo que falha devolve a pendência.
    """
    from hefesto_dualsense4unix.app.actions import troca_no_fim_do_jogo as troca
    from hefesto_dualsense4unix.integrations import uhid_gamepad

    try:
        if not await asyncio.to_thread(troca.troca_pendente):
            return
        espera = getattr(daemon, "_espera_da_troca", None)
        if espera is None:
            espera = troca.EsperaSemJogo()
            daemon._espera_da_troca = espera
        jogo = await asyncio.to_thread(uhid_gamepad.JOGO_ABERTO)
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
    """O quadro de movimento da peça ``uniq`` chega ao stick do jogo? Nunca levanta.

    Sim quando o arranjo que vale para a peça (o da peça, ou o da mesa) mistura o giro ou a
    inclinação num analógico (``virtual_aceso``): o stick e o giro saem do mesmo instante.
    O giro no cursor não conta, e sem arranjo o movimento segue só a manutenção.
    """
    from hefesto_dualsense4unix.core import roteador_de_movimento as roteador

    store = getattr(daemon, "store", None)
    if store is None:
        return False
    arranjo = roteador.da_peca(store, uniq, roteador.ativo(store))
    return arranjo is not None and roteador.virtual_aceso(arranjo)


ESPERA_DO_FIO_DA_ENTRADA_S: Final[float] = 0.25


class _FioDaEntrada:
    """O fio que leva o aperto ao pad sem passar pelo laço asyncio.

    O leitor acorda este fio (o despertador do ``evdev_reader``) num aperto ou num eixo que
    andou; o fio roda :func:`_volta_do_aperto`, no máximo uma vez a cada
    ``INTERVALO_MINIMO_DA_VOLTA_S``. Sai quando o laço fecha ou o daemon para.
    """

    __slots__ = ("_acordado", "_daemon", "_fio", "_laco")

    def __init__(self, laco: asyncio.AbstractEventLoop, daemon: Any) -> None:
        self._laco = laco
        self._daemon = daemon
        self._acordado = threading.Event()
        self._fio = threading.Thread(
            target=self._correr, name="hefesto-entrada", daemon=True)
        self._fio.start()

    def acordar(self) -> None:
        self._acordado.set()

    def vivo(self) -> bool:
        return self._fio.is_alive()

    def _de_pe(self) -> bool:
        if self._laco.is_closed():
            return False
        parada = getattr(self._daemon, "_stop_event", None)
        return not (isinstance(parada, asyncio.Event) and parada.is_set())

    def _correr(self) -> None:
        ultima = -math.inf
        while self._de_pe():
            if not self._acordado.wait(ESPERA_DO_FIO_DA_ENTRADA_S):
                continue
            self._acordado.clear()
            cedo = ultima + INTERVALO_MINIMO_DA_VOLTA_S - time.monotonic()
            if cedo > 0:
                time.sleep(cedo)
            _volta_do_aperto(self._daemon)
            ultima = time.monotonic()


class _OAperto:
    """O fio da entrada de UM laço, ligado ao despertador do leitor, e o prazo da espera."""

    __slots__ = ("fio", "laco", "previsto")

    def __init__(self, laco: asyncio.AbstractEventLoop, daemon: Any = None) -> None:
        from hefesto_dualsense4unix.core.evdev_reader import definir_o_despertador

        self.laco = laco
        self.previsto: float | None = None
        self.fio = _FioDaEntrada(laco, daemon)
        definir_o_despertador(
            self.fio.acordar, lambda uniq: _o_movimento_vai_ao_stick(daemon, uniq))

    def levar_o_previsto(self) -> float | None:
        """O prazo da última espera, uma vez só: o tique sem espera não tem atraso a medir."""
        previsto, self.previsto = self.previsto, None
        return previsto


def _o_aperto_do_laco(daemon: Any) -> _OAperto:
    """O `_OAperto` do laço que roda agora, com o fio da entrada de pé."""
    laco = asyncio.get_running_loop()
    aperto = getattr(daemon, "_o_aperto_do_laco", None)
    if not isinstance(aperto, _OAperto) or aperto.laco is not laco or not aperto.fio.vivo():
        aperto = _OAperto(laco, daemon)
        daemon._o_aperto_do_laco = aperto
    return aperto


async def _esperar_o_tique(daemon: Any, stop_event: asyncio.Event, timeout: float) -> None:
    """A espera do laço até a parada ou o prazo; o aperto vai ao jogo pelo fio da entrada."""
    aperto = _o_aperto_do_laco(daemon)
    aperto.previsto = aperto.laco.time() + timeout
    await asyncio.wait_for(stop_event.wait(), timeout=timeout)


def _o_primario_agora(daemon: Any, estado: Any) -> tuple[Any, frozenset[str]]:
    """O estado do primário com os eixos e os botões do snapshot do leitor de AGORA.

    O ``_last_state`` é o do último tique: os botões o leitor atualiza na hora, os eixos
    ficariam até 16,7 ms atrás. Os outros jogadores já saem do ``snapshot()`` do leitor
    (``forward_all``); o primário sai do mesmo lugar, e o ``_last_state`` fica para o estado
    completo do IPC. Sem leitor disponível, o estado do tique e os botões de sempre.
    """
    leitor = getattr(daemon.controller, "_evdev", None)
    if leitor is None or not leitor.is_available():
        return estado, daemon._evdev_buttons_once()
    snap = leitor.snapshot()
    fresco = replace(
        estado,
        l2_raw=snap.l2_raw,
        r2_raw=snap.r2_raw,
        raw_lx=snap.lx,
        raw_ly=snap.ly,
        raw_rx=snap.rx,
        raw_ry=snap.ry,
    )
    return fresco, frozenset(snap.buttons_pressed)


def _volta_do_aperto(daemon: Any) -> None:
    """A volta que o aperto acorda, no fio da entrada: SÓ o repasse ao jogo. Nunca levanta.

    O relógio é o ``time.monotonic`` (o mesmo do laço asyncio), sem pedir o laço: a volta
    anda com o laço parado. A manutenção do co-op e do pad fica no tique.
    """
    if time.monotonic() < getattr(daemon, "_input_ready_at", 0.0):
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


def _o_pad_do_jogo_volta_no_boot(daemon: Any, perfil_do_boot: str | None) -> bool:
    """O perfil de jogo que o boot restaura pede o gamepad? Então o pad nasce ligado.

    D-1410-O-PERFIL-FICA-NO-ULTIMO-JOGO (14/10/2026): medido no reinício do
    serviço, o perfil do último jogo voltava e o gamepad não, porque o flag em
    disco é o da escolha de fora do jogo (o modo que o jogo liga não o grava).
    Só o perfil de jogo (`connection.o_jogo_que_o_boot_restaura`, o em cena ou o
    último) liga; a escolha e o Freestyle seguem nos flags
    (BUG-BOOT-RESTORE-FLIPS-EMULATION-01), e o flag em disco não muda.
    """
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


def _dizer_pronto() -> None:
    """O `start` do `Type=notify` só volta com isto; o dono do aviso é `utils/sd_notify`."""
    from hefesto_dualsense4unix.utils import sd_notify

    if sd_notify.pronto():
        logger.info("servico_pronto_avisado")


async def _dizer_pronto_depois_de(partida: Awaitable[None]) -> None:
    """O `READY=1` sai logo depois de o soquete do IPC escutar, antes do resto da lista."""
    await partida
    _dizer_pronto()


def _dizer_parando_e_soltar(parada: asyncio.Event) -> None:
    from hefesto_dualsense4unix.utils import sd_notify

    sd_notify.parando()
    parada.set()


def _o_p1_fora_do_par_sem_caminho(daemon: Any, flavor_do_jogo: str) -> bool:
    """O P1 de pé fora do par sem caminho: o slot da sessão tem um, ou o juiz das máscaras o recria.

    O perfil sem seção `mode` zera o slot antes do ramo do pad, e o pad nascido no caminho
    escolhido do perfil anterior só aparece na pergunta do juiz (`vpad_ficou_para_tras`).
    """
    from hefesto_dualsense4unix.daemon.subsystems.external_mask import vpad_ficou_para_tras

    if getattr(daemon.config, "gamepad_caminho", None):
        return True
    device = getattr(daemon, "_gamepad_device", None)
    return device is not None and vpad_ficou_para_tras(
        getattr(device, "flavor", None), primary_identity(daemon), flavor_do_jogo,
        vpad=device, caminho=None,
    )


def _os_pads_virtuais(daemon: Any) -> list[Any]:
    """Todo pad virtual de pé: o do P1 e os do co-op."""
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
    """Todo pad virtual de pé pela identidade do físico: o P1 pelo primário, o co-op pelo jogador.

    O pad sem identidade entra por uma chave de posição, que conta para o produto e não casa alvo.
    """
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
    """O processo no pad quando só ele deu `game`: a transição diz quem a deu."""
    from hefesto_dualsense4unix.daemon.subsystems.game_signal import classify

    pad = inputs.get("processo_no_pad")
    if raw != "game" or not pad:
        return None
    return pad if classify(**{**inputs, "processo_no_pad": None}) != "game" else None


def ha_jogo_em_cena(daemon: Any) -> bool:
    """Um jogo está em cena: o sinal de jogo deu a autoridade ao jogo, com appid ou sem."""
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
    "RUMBLE_POLICY_MULT",
    "BatteryDebouncer",
    "Daemon",
    "DaemonConfig",
]
