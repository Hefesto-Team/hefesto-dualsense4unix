"""Subsystem Gamepad — gamepad virtual (DualSense/Xbox).

FEAT-DS-GAMEPAD-FLAVOR-01. Integra o bridge — antes um processo CLI avulso
(`emulate xbox360`) que abria um SEGUNDO leitor do mesmo controle e causava
input duplicado/perdido — ao daemon como subsystem. Agora há UM leitor evdev
(o do daemon) que faz fan-out para mouse/teclado/gamepad.

Política:
  - **Mutuamente exclusivo com a emulação de mouse**: ligar o gamepad desliga o
    mouse (jogar = o controle vai pro jogo, não pro cursor do desktop). O poll
    loop, quando o gamepad está ativo, NÃO despacha mouse/teclado.
  - **Máscara (flavor)**: `dualsense`, `nintendo` (Switch Pro, 07/09/2026) ou `xbox` (fallback
    p/ jogos XInput-only). Quem escolhe o BACKEND por trás da máscara (uhid ou
    uinput) é `integrations/virtual_pad.make_virtual_pad`, com o fallback e o
    motivo logado num lugar só — este subsystem não sabe em qual está.
  - **Grab do controle físico** (best-effort): enquanto o gamepad virtual está
    ativo, o daemon faz EVIOCGRAB no evdev do controle real para o jogo enxergar
    SÓ o device virtual (senão veria o controle cru + o virtual = input dobrado,
    BUG-DS-GAMEPAD-DOUBLE-INPUT-01). Liberado ao desligar.
  - **Persistência**: liga/desliga + flavor sobrevivem a restart/reboot via
    `utils.session` (igual ao mouse).
  - **Force-feedback do jogo** (FEAT-VPAD-FF-PASSTHROUGH-01): o vpad do P1
    nasce com um `rumble_sink` que devolve o rumble pedido pelo JOGO ao
    controle físico PRIMÁRIO, passando pela mesma política global de
    intensidade do reassert. `dispatch_gamepad` bombeia o FF a cada tick.
  - **Um controle físico = UM dispositivo de jogo** (JOGO-01): a allowlist do
    Steam Input escolhe QUAL dispositivo o jogo enxerga, nunca QUANTOS.
  - **A marca esconde o FÍSICO; não tira o Hefesto da frente**
    (ESCONDER-EM-VEZ-DE-SAIR-01, 09/08/2026 — decisão de produto). Um controle
    duplicado se cura por dois lados: escondendo o virtual (o produto saindo de
    cena) ou escondendo o físico (o produto ficando). O caminho escolhido é o
    segundo, e o mecanismo é o MESMO na direção contrária — o `hide` do broker
    de hidraw, que é o estado canônico desta casa desde sempre.

    NOTA DATADA — o que morreu aqui em 09/08, e a medição que o matou: até esta
    data a exceção soltava o grab, mandava o broker `restore_all` e **suspendia
    os gamepads virtuais** (`suspend_vpads_for_steam_input`). Curava o duplicado
    com UM controle e derrubava o jogador 2 junto, porque o jogador 2 **é** um
    gamepad virtual — `coop_derrubado_pela_excecao_steam_input`, vinte
    ocorrências no journal em 08/08. O raciocínio antigo não estava errado
    sobre o duplicado; estava errado sobre o preço, que ninguém tinha declarado.
    As funções da suspensão saíram em 02/10/2026 (O-CODIGO-SEM-CHAMADOR-LIGA-OU-SAI-01):
    sem chamador desde 09/08, o flag que as duas armavam nunca podia ser verdade.
  - **A exceção mexe na ENTRADA, e só na entrada** (NOTA DATADA, 07/08/2026): a casa
    dizia «o Hefesto sai da frente», e a medição de 06/08
    (a sprint `CONTROLE-SONY-MEDIDO-01`,
    seção *A INVERSÃO*, grau MEDIDO) mostrou que a frase é meia verdade.
    **Nenhum caminho fecha o handle de saída**: os chamadores de
    `steam_input_excecao_ativa` estão todos NESTE arquivo, nenhum em `core/`, e
    por isso lightbar, gatilhos, vibração e LED de jogador seguem sendo
    escritos no físico durante a exceção inteira. Com o jogo aberto,
    os gatilhos seguraram duros e o vermelho escolhido ficou. Com a inversão de
    09/08 isso deixou de ser meia verdade e virou verdade inteira: a entrada
    também continua sendo do Hefesto.
"""
from __future__ import annotations

import contextlib
import functools
import os
import re
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, Literal, cast

from hefesto_dualsense4unix.core.evdev_reader import BOTOES_DO_EDGE
from hefesto_dualsense4unix.core.numeros_da_sony import ROUPA_PADRAO, roupa_normalizada
from hefesto_dualsense4unix.daemon.passos_do_laco import LACO_DO_POLL, passos_do_daemon
from hefesto_dualsense4unix.daemon.protocolo_do_ipc import PRAZO_DO_P1_QUE_NASCE_S
from hefesto_dualsense4unix.daemon.subsystems.vibracao_do_jogo import (
    bater_a_vibracao,
    dizer_a_vibracao,
    esquecer_a_vibracao,
)
from hefesto_dualsense4unix.profiles.schema import MOTOR_PCT_PADRAO
from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:
    from hefesto_dualsense4unix.daemon.launch_env import FolhaDoLancamento
    from hefesto_dualsense4unix.daemon.protocols import DaemonProtocol
    from hefesto_dualsense4unix.integrations.virtual_pad import VirtualPad

logger = get_logger(__name__)

REBACKEND_COOLDOWN_SEC = 30.0

LAUNCH_RECONCILE_INTERVAL_SEC = 1.0


EMU_APLICADO = "aplicado"
EMU_JA_ESTAVA = "ja_estava"
EMU_BLOQUEADO_POR_JOGO = "bloqueado_por_jogo"
EMU_RECUSADO_STEAM_INPUT = "recusado_steam_input"
EMU_FALHOU = "falhou"
EMU_DESLIGADO = "desligado"

_PASSO_DA_ESPERA_DO_P1_S = 0.01

DESFECHOS_EMULACAO_ATIVA = frozenset(
    {EMU_APLICADO, EMU_JA_ESTAVA, EMU_BLOQUEADO_POR_JOGO}
)

ORIGENS_GESTO_DO_USUARIO = frozenset({"manual", "gesto_de_perfil"})

ORIGENS_QUE_PASSAM_COM_O_JOGO: dict[str, str] = {
    "manual": "D-A-MASCARA-POR-CONTROLE-VALE-NO-APLICAR",
    "gesto_de_perfil": "D-A-MASCARA-POR-CONTROLE-VALE-NO-APLICAR",
    "ordem_do_coop": "D-2309-FORA-DE-ORDEM-SE-RECRIA-NA-HORA",
}

OrigemEmulacao = Literal["manual", "profile", "gesto_de_perfil"]


def _materialize_launch_env(daemon: DaemonProtocol) -> None:
    """Regrava as envs de launch do wrapper (DEDUP-04) — sempre best-effort."""
    with contextlib.suppress(Exception):
        from hefesto_dualsense4unix.daemon.launch_env import (
            armar_rematerializacao,
            materialize_launch_env,
        )

        materialize_launch_env(daemon)
        armar_rematerializacao(daemon, motivo="borda de vpad do P1")


def _set_evdev_grab(daemon: DaemonProtocol, grab: bool) -> None:
    """Só o EVIOCGRAB do evdev físico, com resultado OBSERVÁVEL."""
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
    """Grab/ungrab do evdev do controle físico + hide/restore do hidraw."""
    _set_evdev_grab(daemon, grab)
    _broker_sync_grab(daemon, grab)


def _broker_sync_grab(daemon: DaemonProtocol, grab: bool) -> None:
    """Hide/restore do hidraw do físico colado ao EVIOCGRAB (BROKER-01)."""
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
                broker_call_nonblocking(daemon, lambda: client.hide(node))
        elif isinstance(node := hidraw_fn(), str) and node:
            broker_call_nonblocking(daemon, lambda: client.restore(node))


GRAB_AVISO_A_CADA: int = 30


def reconciliar_grab_do_primario(daemon: DaemonProtocol) -> bool:
    """Retoma o `EVIOCGRAB` do primário quando ele ficou `failed`."""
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
    """Quantas retomadas seguidas do grab do primário já falharam."""
    n = getattr(daemon, "_grab_retry_falhas", 0)
    return n if isinstance(n, int) else 0


def _grab_falhas_set(daemon: Any, n: int) -> None:
    with contextlib.suppress(Exception):
        daemon._grab_retry_falhas = n


def grab_do_primario_dobrado(daemon: Any) -> bool:
    """O P1 está chegando DOBRADO no jogo agora? (detecção, GRAB-DOBRADO-01)"""
    evdev = getattr(getattr(daemon, "controller", None), "_evdev", None)
    if getattr(evdev, "grab_state", None) != "failed":
        return False
    if not getattr(getattr(daemon, "config", None), "gamepad_emulation_enabled", False):
        return False
    return _vpad_vivo(daemon)


def steam_input_excecao_ativa(daemon: Any) -> bool:
    """True enquanto a exceção de Steam Input por appid estiver valendo (R-06)."""
    return bool(getattr(daemon, "_steam_input_excecao", False))


def sync_steam_input_exception(
    daemon: DaemonProtocol,
    *,
    now: float | None = None,
    folha: FolhaDoLancamento | None = None,
) -> bool:
    """Liga/desliga a exceção de Steam Input por appid. True = ativa (R-06).

    O que a marca do Steam Input faz, desde 09/08/2026
    -------------------------------------------------
    **Esconde o controle FÍSICO do jogo marcado e mantém os virtuais de pé**
    (ESCONDER-EM-VEZ-DE-SAIR-01, decisão de produto). O jogo enxerga um dispositivo
    por controle — o do Hefesto —, e cor, gatilhos, vibração e numeração
    continuam sendo nossos. É o mesmo estado canônico de qualquer outro jogo,
    reforçado na borda de entrada por `esconder_o_fisico_para_o_jogo`.

    NOTA DATADA — o que esta função fazia até 08/08, e por que morreu
    ----------------------------------------------------------------
    A exceção era o "Modo Nativo por appid": na borda de entrada soltava o grab,
    pedia `restore_all` ao broker e **suspendia os gamepads virtuais**; na
    saída, devolvia tudo. Cada peça tinha medição por trás e nenhuma das peças era
    boba:

    - **R-06 (23/07)** — a allowlist era INERTE: o daemon grabava e escondia o
      hidraw, e o jogo cuja via oficial de DualSense é a API Steamworks não
      achava controle nenhum da Sony;
    - **JOGO-01 (25/07)** — expor o físico COM o vpad de pé é o duplicado: o
      O jogo enumerava js0=vpad e js2=físico e repartia os dois entre
      dois jogadores. Daí a suspensão do vpad.

    O que ninguém tinha declarado é o preço, e ele foi MEDIDO no ensaio em
    08/08: **o jogador 2 é um gamepad virtual.** Derrubar os virtuais para curar
    o duplicado do jogador 1 derruba o jogador 2 junto —
    `coop_derrubado_pela_excecao_steam_input`, vinte ocorrências num dia.

    A decisão de produto fecha a conta pelo outro lado: a allowlist do Steam Input
    NÃO tira o Hefesto da frente. O duplicado tem duas curas — esconder o
    virtual ou esconder o físico — e a segunda custa o jogador 2, a primeira
    não. O mecanismo é o mesmo `hide`/`restore` do broker, na direção contrária.

    Só age nas BORDAS (o flag em memória guarda o estado anterior): sem borda,
    a função é uma comparação e nada de I/O de grab/broker.
    """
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
    """Borda de ENTRADA da marca: garante o físico escondido e os virtuais de pé."""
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
    """True quando o daemon já está em shutdown (tolerante a dublês)."""
    fn = getattr(daemon, "_is_stopping", None)
    if not callable(fn):
        return False
    try:
        return bool(fn())
    except Exception:
        return False


def vpad_vivo(device: Any) -> bool:
    """VIDA de UM objeto vpad, não existência (lição 6/#17 da auditoria)."""
    if device is None:
        return False
    if getattr(device, "_started", None) is not False:
        return True
    return getattr(device, "gadget_enumerando", False) is True


def _vpad_vivo(daemon: DaemonProtocol) -> bool:
    """VIDA do vpad do P1 (gate do rehide/hide do primário) — ver `vpad_vivo`."""
    return vpad_vivo(getattr(daemon, "_gamepad_device", None))


def rehide_physical_hidraw(daemon: DaemonProtocol) -> None:
    """Re-hide de TODOS os hidraw físicos com vpad vivo (P1 + jogadores co-op)."""
    if daemon.is_native_mode():
        return
    if not getattr(daemon.config, "gamepad_emulation_enabled", False):
        return
    hidraw_fn = getattr(daemon.controller, "hidraw_path", None)
    if not callable(hidraw_fn):
        return
    nodes: set[str] = set()
    if _vpad_vivo(daemon):
        node = hidraw_fn()
        if isinstance(node, str) and node:
            nodes.add(node)
    coop = getattr(daemon, "_coop_manager", None)
    players = getattr(coop, "_players", None) or {}
    for identity, player in list(players.items()):
        if not vpad_vivo(getattr(player, "vpad", None)) or identity.startswith("path:"):
            continue
        n = hidraw_fn(identity)
        if isinstance(n, str) and n:
            nodes.add(n)
    if not nodes:
        return
    from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
        broker_client_for,
    )

    client = broker_client_for(daemon)
    for n in sorted(nodes):
        client.hide(n)


def _game_rumble_mult(
    daemon: DaemonProtocol, now: float, uniq: str | None = None
) -> float:
    """A força do controle ``uniq`` (``None``: o primário) para o rumble do JOGO.

    Sai do funil único (`ipc_rumble_policy.forca_para`): a política com a
    bateria DELE, o fator da peça dele e o teto do orçamento por último.
    """
    from hefesto_dualsense4unix.daemon.ipc_rumble_policy import forca_para

    return forca_para(daemon, uniq, now)


def _chave_da_peca(uniq: str | None) -> str | None:
    """MAC normalizado do jeito que o perfil chaveia `controllers`, ou `None`."""
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    return norm_mac(uniq)


def _motores_do_perfil_ativo(daemon: Any) -> dict[str, tuple[int, int]]:
    """`{uniq: (forte_pct, fraco_pct)}` do perfil ATIVO, memoizado pelo nome."""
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
    """O selo do ``maquina.json``, relido no máximo uma vez por segundo. Nunca levanta."""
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
    """`{uniq: degrau}` das peças do perfil ATIVO que escolheram o degrau, memoizado."""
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
    """O degrau que vale para a peça: o que O usuário escolheu, ou o global do daemon."""
    chave = _chave_da_peca(target_uniq)
    propria = _politicas_do_perfil_ativo(daemon).get(chave) if chave else None
    if propria:
        return propria
    politica = getattr(getattr(daemon, "config", None), "rumble_policy", None)
    return politica if isinstance(politica, str) else None


def esquecer_motores_do_perfil(daemon: Any) -> None:
    """Derruba o mapa memoizado das barras — **a linha que faz a barra valer AGORA**."""
    with contextlib.suppress(Exception):
        daemon._rumble_motores_pct = None
        daemon._rumble_politicas = None


def _pcts_dos_motores(daemon: Any, target_uniq: str | None) -> tuple[int, int]:
    """`(forte_pct, fraco_pct)` da peça mirada — `(100, 100)` sem opinião.

    **Em Padrão as barras não se aplicam** (04/10/2026): o jogo chega como
    mandou, e o que o usuário guardou nas barras fica no perfil, esperando o dia em
    que escolher Economia ou Máximo.
    """
    from hefesto_dualsense4unix.core.rumble import vale_o_padrao

    chave = _chave_da_peca(target_uniq)
    if chave is None or vale_o_padrao(_degrau_da_peca(daemon, target_uniq)):
        return (MOTOR_PCT_PADRAO, MOTOR_PCT_PADRAO)
    par = _motores_do_perfil_ativo(daemon).get(chave)
    if par is None:
        return (MOTOR_PCT_PADRAO, MOTOR_PCT_PADRAO)
    return par


def _mults_por_motor(
    daemon: DaemonProtocol, now: float, target_uniq: str | None
) -> tuple[float, float]:
    """`(mult_fraco, mult_forte)` — o DEGRAU da coluna VEZES a barra de cada motor.

    A CONTA DO USUÁRIO, 04/09/2026, com os números do ensaio:

        efetivo(motor) = degrau x barra(motor)

        degrau 150 %, fraca 100 %, forte 100 %  ->  150 % e 150 %
        degrau 150 %, fraca 100 %, forte  50 %  ->  150 % e  75 %

    **É O ÚNICO LUGAR ONDE A MULTIPLICAÇÃO ACONTECE.** Se a multiplicação aparecesse em
    dois, um dos dois envelheceria sozinho — e a barra é justamente o tipo de
    ajuste que só se percebe errado com a mão no plástico.

    O DEGRAU é a força DAQUELE controle (:func:`_game_rumble_mult`, o funil
    único): a bateria dele, o fator da peça dele e o teto do orçamento já
    estão nele. A barra, que não passa de 100 %, só o reparte entre os motores.
    """
    degrau = _game_rumble_mult(daemon, now, target_uniq)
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
    """Aplica no controle FÍSICO o rumble vindo do jogo (FF do vpad).

    Devolve o par (weak, strong) EFETIVO que foi escrito no controle, ou
    ``None`` quando nada foi escrito (rumble fixado pela GUI vencendo, ou
    escrita recusada pelo backend). MOTOR-QUE-NAO-SE-VE-01, 09/08/2026: o
    valor de retorno é o único jeito de o vpad — e por ele a aba Status —
    saber o que chegou aos motores. Entre o pedido do jogo e este par há a
    multiplicação da política de intensidade, e era invisível: em
    `economia` (0,3) um pedido de 1 vira ZERO e a tela continuava dizendo
    "vibração chegando". Chamador que ignora o retorno continua correto (era
    o contrato até aqui).

    FEAT-VPAD-FF-PASSTHROUGH-01. Decisões (documentadas):
      - O par FIXADO manual VENCE, no controle dele: com rumble fixado
        (usuária testando os motores pela GUI), o FF do jogo para AQUELE
        controle é IGNORADO — o reassert de 200ms manteria o valor fixado de
        qualquer forma; ignorar evita briga de escrita HID. Os outros
        controles seguem com o jogo (`rumble.par_fixado_vale_para`,
        03/10/2026). Em passthrough (`rumble_active is None`) o reassert é
        no-op e o FF do jogo manda sozinho.
      - A política global de intensidade é aplicada AQUI (mesmo multiplicador
        do reassert) — o slider vale também para o rumble do jogo.
      - VIBRACAO-POR-MOTOR-01 (04/09/2026): e o degrau não vai sozinho — cada
        motor leva a SUA barra, `efetivo(motor) = degrau x barra(motor)`. Os
        dois `mult` abaixo saem de :func:`_mults_por_motor`, e por isso `weak`
        e `strong` podem sair com fatores diferentes do MESMO controle: é o
        caso do ensaio, `degrau 150 · fraca 100 · forte 50 → 150 % e 75 %`. Sem
        barra escrita no perfil os dois fatores são o degrau, e o par é
        byte-idêntico ao que era.
      - `target_uniq` (MAC) mira o controle de UM jogador via a API por-uniq
        do backend (`set_rumble_for`, PERFIL-01) — SEM o flip transitório do
        seletor global (`set_output_target`) que existia antes: o flip corria
        com o executor multi-thread (max_workers=2) e, com o estado desejado
        keyed pelo alvo lido na hora, uma escrita da GUI intercalada
        persistiria config no controle errado. O seletor da usuária nunca é
        tocado.
      - BROADCAST-PROIBIDO-01 (24/08/2026): a decisão passou a ser a MESMA dos
        três irmãos deste arquivo (`apply_game_trigger`, `apply_game_lightbar`,
        `apply_game_player_leds`) — `target_uniq` **pedido** (não-`None`) e não
        casado (ou backend sem a API por-uniq) **descarta com log, nunca
        broadcast**: replicar o pulso do jogador 2 nos outros três é o próprio
        defeito que esta invariante existe para proibir. A ressalva que
        continua valendo: `target_uniq is None` **não** é o mesmo caso — um
        backend sem `primary_uniq` (ex.: `FakeController`) ou uma mesa de um
        controle só nunca pediu endereço, e ali broadcast e mira são a mesma
        coisa. A recusa vale só quando um endereço FOI pedido e não casou.
      - NO-MODO-XBOX-TUDO-FUNCIONA-01, parte 4 (29/09/2026): com ``vpad`` o
        pad ``uinput`` (o que só tem os dois motores para o jogo), o par
        efetivo vai também à háptica fina do lugar (:func:`_levar_a_haptica_fina`).
        Quando a háptica fina o leva até o controle, os motores do HID ficam em ZERO —
        o bit que pede rumble ao firmware cala a háptica por áudio — e o par
        devolvido é o que chegou pela háptica. Sem ``vpad`` (os chamadores de
        antes) nada muda.
      - A-FORCA-DA-VIBRACAO-DE-CADA-CONTROLE-SAI-DE-UM-FUNIL-SO-COM-A-BATERIA-
        DELE-E-O-TETO-01 (09/10/2026): a força é a do controle que recebe
        (:func:`_mults_por_motor`). Sem ``target_uniq`` e sem ``vpad``, numa
        mesa que se escreve por controle, o pedido vai a cada um que o
        ``set_rumble`` alcançaria, com a força dele.
      - A vibração de cada controle vira evento (13/10/2026): cada
        pedido, inclusive o que o par fixado vence, vira o evento ``jogo.vibracao`` com
        o par pedido e o efetivo (`vibracao_do_jogo`); a batida de 250 ms sai do tique.
    """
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
    mult_fraco, mult_forte = _mults_por_motor(daemon, time.monotonic(), target_uniq)
    weak_eff = max(0, min(255, round(weak * mult_fraco)))
    strong_eff = max(0, min(255, round(strong * mult_forte)))
    motores = (weak_eff, strong_eff)
    pelo_audio = _levar_a_haptica_fina(
        daemon,
        vpad,
        target_uniq,
        weak_eff,
        strong_eff,
        reaplicar=lambda: apply_game_rumble(
            daemon, weak, strong, target_uniq=target_uniq, vpad=vpad
        ),
        cru=(weak, strong),
    )
    if pelo_audio:
        motores = (0, 0)
    chegou = (weak_eff, strong_eff)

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
    """Escreve o par no controle (por endereço, quando pedido). ``None`` = nada foi escrito."""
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
    """O rumble do pad SEM háptica vai à háptica fina do lugar. True = a háptica leva.

    ``weak``/``strong`` são o par escalado pela barra; ``cru``, o pedido do jogo (a borda e
    o lado do tiro saem dele). O pad ``uinput`` converte sempre; o ``uhid`` só onde o motor do
    report não serve (a háptica tocando ou a ponte do rádio de pé), e anota o rumble (``vivo``)
    para a volta reaplicá-lo na borda. Quem não converte manda ZERO ao dono.
    """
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
    """O motor do report não serve a este controle agora (háptica tocando, ponte do rádio)?"""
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
    """Aplica no físico o trigger effect que o JOGO escreveu no vpad (REPLICA-03).

    Sem broadcast de propósito (rumble é diferente): um efeito de gatilho em TODOS os controles
    pintaria o jogador errado. Sem MAC alvo ou sem a API por-uniq (FakeController), a réplica é
    descartada com log. O que o jogo escreveu sai também como o evento ``jogo.gatilho``.
    """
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
    """Aplica no físico a cor de lightbar que o JOGO pintou no vpad (REPLICA-03)."""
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
    """Oferece ao físico os player-LEDs que o JOGO acendeu no vpad (REPLICA-03).

    O desenho sem lâmpada nenhuma não é número: vai ao diário e não chega a controle nenhum,
    nem retido, e cada um segue com o número que mostra
    (D-2311-O-ZERO-DO-JOGO-NAO-APAGA-O-NUMERO).
    """
    if target_uniq is not None:
        _o_numero_do_jogo(daemon, bits, target_uniq)
    if not any(bits):
        logger.debug("game_player_leds_sem_numero_descartado", target=target_uniq)
        return
    fn: Any = getattr(daemon.controller, "set_game_output_for", None)
    if target_uniq is None or not callable(fn):
        logger.debug("game_player_leds_sem_alvo_descartado", target=target_uniq)
        return
    try:
        fn(target_uniq, player_leds=bits)
    except Exception as exc:
        logger.warning("game_player_leds_failed", err=str(exc), target=target_uniq)


def end_game_output_session(daemon: DaemonProtocol, *, target_uniq: str | None = None) -> None:
    """Fim da sessão uhid do jogador: devolve perfil/paleta/co-op (REPLICA-03)."""
    _esquecer_o_numero_e_a_luz_de_fora(daemon, target_uniq)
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
    """Sinks de replicação do vpad do P1 → físico PRIMÁRIO (REPLICA-03).

    Espelho de `make_primary_rumble_sink`: o MAC do primário é resolvido NA
    HORA de cada réplica (`primary_uniq` muda em hotplug). As chaves do dict
    casam com os kwargs de `make_virtual_pad`/`UhidDualSense` de propósito —
    o call site desempacota com `**`.

    O CLOSE encerra a sessão de CADA controle que recebeu réplica, não só o
    primário do INSTANTE do CLOSE: o primário pode ter caído/trocado no BT no
    meio do jogo (reconexão BT é frequente nesta máquina), e a camada GAME
    grudou no controle que RECEBEU a cor — não no primário atual. Encerrar só
    o `primary_uniq` corrente vazaria a camada game no controle original, que
    voltaria como TOPO do merge no reconnect (a mesma writer-war/paleta
    corrompida que o REPLICA-03 mata). Por isso lembramos todo uniq replicado
    na sessão e devolvemos CADA um. Tudo roda na thread de poll (sem lock).
    """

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
    """Anuncia a TRANSIÇÃO "vpad deste jogador nasceu degradado" (BT-03).

    Duas saídas, ambas best-effort e nunca fatais:

    - log estruturado ``vpad_degradado`` — a fonte de verdade nesta máquina é
      o stdout do daemon (roda ``--foreground`` fora do systemd; ver "Precisão
      de linguagem" do sprint BT: nenhum critério pode depender do journal);
    - ``daemon.bus.publish("vpad.degraded", ...)`` — o EventBus é a infra de
      notificação existente (``core/events.py``). O tópico vai como literal
      documentado porque `EventTopic` está fora da fronteira desta frente
      (promover a constante quando `events.py` entrar em escopo); publicar num
      tópico sem assinantes é no-op barato por construção do bus.

    Chamado SÓ na borda de criação degradada (P1 em `start_gamepad_emulation`;
    secundários em `CoopManager._promote_player`) — nunca no `state_full` a
    10 Hz (seria flood, a mesma regra do `dedup_broken` do DEDUP-06).
    """
    campos = {"indice": indice} if indice is not None else {}
    logger.warning("vpad_degradado", player=player, motivo=motivo, **campos)
    bus = getattr(daemon, "bus", None)
    if bus is None:
        return
    with contextlib.suppress(Exception):
        bus.publish("vpad.degraded", {"player": player, "motivo": motivo})


def dedup_status(daemon: DaemonProtocol) -> tuple[bool, list[str]]:
    """(dedup_ok, motivos) agregados POR JOGADOR — o guard DEDUP-06.

    `dedup_ok=True` significa: um jogo lançado AGORA com o IGNORE congelado na
    env não deixa NENHUM jogador sem controle utilizável. A agregação é por
    jogador de propósito (exigência da revisão): no co-op cada vpad nasce do
    hidraw daquele controle e cai individualmente em uinput/0ce6 — um único
    jogador degradado com o IGNORE congelado é AQUELE jogador com zero
    controle, e um `dedup_ok` só-do-P1 mentiria.

    Estados:
      - emulação desligada / Modo Nativo: nenhum IGNORE materializado → ok
        (o launch_env já omite o IGNORE nesses estados);
      - máscara xbox: o vpad é uinput 045e POR DESIGN — o IGNORE cirúrgico do
        físico Sony nunca o esconde (invariante VPAD-06) → ok;
      - máscara dualsense: ok SÓ se o vpad do P1 e TODOS os vpads do co-op
        estão em uhid. Motivos: `fallback_motivo` do P1 (ou `sem_uhid`) e
        `jogador_<N>_uinput` por jogador degradado. NOTA DATADA — PS-L3-MASCARA-01,
        14/09/2026: o uinput do caminho Xbox é ESCOLHA do usuário, não degradação, e não
        entra (o vpad carrega o caminho em que nasceu, `caminho_do_vpad`);
      - emulação ligada SEM device (start falhou): `vpad_ausente`.

    Só leitura de atributos — nunca propaga exceção pro `state_full` (getattr
    defensivo em tudo; daemons dublados de teste não têm coop/store).
    """
    from hefesto_dualsense4unix.integrations.virtual_pad import (
        a_roupa_mudou,
        motivo_da_degradacao,
    )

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
    if getattr(device, "flavor", None) != "dualsense":
        return True, []
    motivos: list[str] = []
    motivo_do_p1 = motivo_da_degradacao(device)
    if motivo_do_p1 is not None:
        motivos.append(motivo_do_p1)
    efetiva: list[int] = []

    def _sem_o_dono(vpad: Any) -> bool:
        if not a_roupa_mudou(vpad, ROUPA_PADRAO):
            return False
        if not efetiva:
            efetiva.append(a_roupa_que_o_pad_veste(daemon))
        return a_roupa_mudou(vpad, efetiva[0])

    if _sem_o_dono(device):
        motivos.append("roupa_sem_o_dono")
    coop = getattr(daemon, "_coop_manager", None)
    players = getattr(coop, "_players", None)
    if isinstance(players, dict):
        for player in players.values():
            vpad = getattr(player, "vpad", None)
            if vpad is None:
                continue
            if motivo_da_degradacao(vpad) is not None:
                motivos.append(f"jogador_{_rotulo_do_jogador(coop, player)}_uinput")
            elif _sem_o_dono(vpad):
                motivos.append(f"jogador_{_rotulo_do_jogador(coop, player)}_roupa_sem_o_dono")
    return not motivos, motivos


def controller_allows_uhid(daemon: DaemonProtocol) -> bool:
    """True quando o backend do controle é o real (pydualsense) — uhid liberado.

    VPAD-08: o modo FAKE (`run.sh --fake`, usado em smoke NA MÁQUINA da usuária)
    não pode registrar um DualSense Edge REAL no kernel — a Steam enxergaria um
    controle fantasma. O único backend com `hidraw_path` no repo é o pydualsense
    (`backend_pydualsense.py`); `FakeController`/`IController` não têm o método,
    e essa é a declaração explícita de "sem uhid" que a factory recebe em
    `allow_uhid`. Não confundir com "controle conectado": o blueprint do vpad é
    o canônico embutido (VPAD-03/BT-01) e o uhid sobe mesmo sem físico nenhum —
    este gate é sobre o BACKEND, não sobre o hardware do momento.
    """
    return callable(getattr(daemon.controller, "hidraw_path", None))


BROKER_ATENDE_VALE_S = 2.0


_PERGUNTANDO_AO_BROKER: set[int] = set()
_TRAVA_DA_PERGUNTA_AO_BROKER = threading.Lock()


def _o_broker_atende(daemon: Any) -> bool:
    """O broker esconde o físico agora (`HidrawBrokerClient.is_available`)?

    A resposta vale `BROKER_ATENDE_VALE_S`. No fio do laço a vencida segue valendo e a pergunta
    nova vai a um fio, uma por vez: o laço não lê o socket do broker. Só a primeira pergunta, sem
    resposta guardada, sai na hora.
    """
    from hefesto_dualsense4unix.utils.escrita_inteira import no_fio_do_laco

    visto = getattr(daemon, "_broker_atende_visto", None)
    if isinstance(visto, tuple) and len(visto) == 2:
        if time.monotonic() - visto[0] < BROKER_ATENDE_VALE_S:
            return bool(visto[1])
        if no_fio_do_laco():
            _perguntar_ao_broker_num_fio(daemon)
            return bool(visto[1])
    return _perguntar_ao_broker(daemon)


def _perguntar_ao_broker_num_fio(daemon: Any) -> None:
    chave = id(daemon)
    with _TRAVA_DA_PERGUNTA_AO_BROKER:
        if chave in _PERGUNTANDO_AO_BROKER:
            return
        _PERGUNTANDO_AO_BROKER.add(chave)

    def perguntar() -> None:
        try:
            _perguntar_ao_broker(daemon)
        finally:
            with _TRAVA_DA_PERGUNTA_AO_BROKER:
                _PERGUNTANDO_AO_BROKER.discard(chave)

    threading.Thread(target=perguntar, name="hefesto-broker-atende", daemon=True).start()


def _perguntar_ao_broker(daemon: Any) -> bool:
    """O ping de agora ao broker, guardado no daemon."""
    from hefesto_dualsense4unix.integrations.hidraw_broker_client import broker_client_for

    agora = time.monotonic()
    try:
        atende = bool(broker_client_for(daemon).is_available())
    except Exception as exc:
        logger.debug("roupa_o_broker_nao_respondeu", err=str(exc))
        atende = False
    try:
        daemon._broker_atende_visto = (agora, atende)
    except (AttributeError, TypeError):
        logger.debug("roupa_sem_lugar_para_a_resposta_do_broker")
    return atende


def _o_fisico_esta_exposto(daemon: Any) -> bool:
    """O Modo Nativo deixa o físico aberto ao jogo, e a env é quem o esconde então."""
    if getattr(daemon, "_native_mode", False) is True:
        return True
    pergunta = getattr(daemon, "is_native_mode", None)
    if not callable(pergunta):
        return False
    try:
        return bool(pergunta())
    except Exception as exc:
        logger.debug("roupa_o_modo_nativo_nao_respondeu", err=str(exc))
        return True


def a_roupa_que_o_pad_veste(daemon: Any) -> int:
    """A roupa que o pad nasce vestindo agora (D-2210-O-FISICO-SE-ESCONDE-PELO-DONO).

    A pedida (`daemon.roupa_do_pad`, padrão o Edge) só vale quando quem esconde
    o físico é o dono: o broker atendendo e nenhum físico exposto (o Modo Nativo
    fora). O pad que divide o par com o físico sai da lista da env, e sem o
    broker o jogo veria os dois; o Edge é a roupa de quem não tem essa garantia
    (duplicado é melhor que zero controles). A fábrica do P1 e a dos secundários
    e os juízes de recriação perguntam aqui, a mesma pergunta, e por isso nenhum
    recria em laço.
    """
    pedida = roupa_normalizada(getattr(daemon, "roupa_do_pad", None))
    if pedida == ROUPA_PADRAO:
        return pedida
    if _o_fisico_esta_exposto(daemon) or not _o_broker_atende(daemon):
        return ROUPA_PADRAO
    return pedida


def vestir_a_roupa(daemon: Any, roupa: object) -> list[str]:
    """Grava a roupa da sessão e recria, na hora e em sequência, todo pad que veste outra.

    É a porta que o arme do lançamento chama ANTES da trava dele: depois da porta,
    toda recriação que não é gesto do usuário espera o jogo (`_recriacao_bloqueada_por_jogo`),
    e por isso, com a trava de pé, a troca é recusada sem gravar nada. O P1 se
    recria pelo mesmo juiz do `start_gamepad_emulation_desfecho` e os secundários
    pelo do co-op (`CoopManager.vestir_a_roupa`). Devolve quem veste a roupa
    efetiva ao final: ``"p1"`` e a identidade de cada secundário.
    """
    from hefesto_dualsense4unix.integrations.virtual_pad import a_roupa_mudou

    pedida = roupa_normalizada(roupa)
    if getattr(daemon, "_pad_travado_pelo_lancamento", None) is not None:
        logger.info("roupa_recusada_pela_trava_do_lancamento", roupa=f"{pedida:04x}")
        return []
    anterior = getattr(daemon, "roupa_do_pad", None)
    daemon.roupa_do_pad = pedida
    efetiva = a_roupa_que_o_pad_veste(daemon)
    if anterior != pedida:
        logger.info("roupa_do_pad", pedida=f"{pedida:04x}", veste=f"{efetiva:04x}")
    convergiram: list[str] = []
    cfg = getattr(daemon, "config", None)
    vpad = getattr(daemon, "_gamepad_device", None)
    nascendo = o_p1_que_nasce(daemon) if vpad is None else None
    if not getattr(cfg, "gamepad_emulation_enabled", False) and nascendo is None:
        return convergiram
    if (vpad is not None and a_roupa_mudou(vpad, efetiva)) or (
        nascendo is not None and nascendo.kwargs.get("roupa") != efetiva
    ):
        with getattr(daemon, "_emu_lock", contextlib.nullcontext()):
            start_gamepad_emulation_desfecho(
                daemon,
                None,
                origin="profile",
                caminho=caminho_da_sessao(daemon),
                caminho_e_escolha=False,
            )
        vpad = getattr(daemon, "_gamepad_device", None)
    nascendo = o_p1_que_nasce(daemon) if vpad is None else None
    if (vpad is not None and not a_roupa_mudou(vpad, efetiva)) or (
        nascendo is not None and nascendo.kwargs.get("roupa") == efetiva
    ):
        convergiram.append("p1")
    coop = getattr(daemon, "_coop_manager", None)
    vestir_os_secundarios = getattr(coop, "vestir_a_roupa", None)
    if callable(vestir_os_secundarios):
        convergiram.extend(vestir_os_secundarios())
    return convergiram


def _autoridade_do_jogo(daemon: Any) -> bool:
    """True SÓ quando o sinal STICKY diz que o jogo tem a autoridade (R-04)."""
    return getattr(daemon, "display_authority", "unknown") == "game"


def _recriacao_bloqueada_por_jogo(
    daemon: DaemonProtocol, *, origin: str, motivo: str
) -> bool:
    """True quando destruir/recriar o vpad AGORA arrancaria o controle do jogo."""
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
    """`chave` (uma origem, ou o lançamento) ainda não foi dita neste episódio?"""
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
    """Reconciliação de LAUNCH (R-04 arming + R-06 exceção).

    Quem a chama é o relógio ``launch`` do `_poll_loop` (1 Hz, com fase própria),
    depois da entrada do tique: o `dispatch_gamepad` não a chama mais, porque a porta
    varre `/proc` e o encaminhamento do botão ao jogo não espera por isso. O disco é do
    fio do caderno: aqui se lê a folha pronta, e a folha que muda chama esta função.
    """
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
    """A folha nova reconcilia na hora, salvo com o serviço parando."""
    parada = getattr(daemon, "_stop_event", None)
    if parada is None or not parada.is_set():
        _reconciliar_launch(daemon)


def _rebackend_em_cooldown(daemon: DaemonProtocol, now: float) -> bool:
    """True se a última tentativa de rebackend está a menos de um cooldown."""
    carimbo = getattr(daemon, "_last_rebackend_ts", float("-inf"))
    return (now - carimbo) < REBACKEND_COOLDOWN_SEC


def upgrade_primary_vpad_to_uhid(daemon: DaemonProtocol) -> bool:
    """Recria em uhid o vpad do P1 que degradou para uinput. True = trocou.

    Pós-VPAD-03/BT-01 o vpad do P1 já NASCE uhid no boot — o blueprint canônico
    embutido não depende de controle conectado, então o caso histórico ("o
    gamepad sobe antes do `controller.connect` e caía no uinput") morreu. Esta
    função virou REDE DE SEGURANÇA: recupera o vpad que caiu no uinput por razão
    transitória (ex.: /dev/uhid ainda sem ACL na primeira sessão pós-install),
    chamada quando o controle conecta (boot em `lifecycle.run`; hotplug tardio
    no `reconnect_loop` — VPAD-01). Conservadora de propósito:

    - só age no vpad do P1 que caiu (`motivo_da_degradacao`): máscara DualSense
      no uinput com o caminho do DualSense. A máscara Xbox é uinput por design
      (o `hid_playstation` não faz bind em VID/PID da Microsoft), e o modo Xbox
      é uinput por escolha do usuário; o pad renasce no caminho em que nasceu;
    - precheck `uhid_available()` (ressalva do VPAD-01): sem ele, com o uhid
      persistentemente quebrado (permissão do nó, kernel sem `hid_playstation`),
      cada conexão destruiria e recriaria o vpad uinput que ESTÁ funcionando —
      input drop em loop com o jogo aberto;
    - cooldown compartilhado com a re-seleção da GUI (`REBACKEND_COOLDOWN_SEC`):
      o precheck não pega o uhid que aceita o CREATE2 e nunca binda — sem a
      trava, cada reconexão BT viraria o mesmo input drop em loop;
    - backend fake nunca promove (VPAD-08);
    - recria o device, então o jogo aberto PERDE o vpad por um instante. É
      aceitável porque a janela real é a recuperação de uma degradação que já
      tirou a vibração do jogo de qualquer forma.

    VPAD-09 (falha TOTAL): `_gamepad_device is None` com a emulação desejada na
    config = o boot perdeu a corrida da ACL uaccess de /dev/uhid E /dev/uinput
    contra o logind (visto ao vivo em 21/07: daemon de sessão sobe no login,
    logind aplica a ACL instantes depois; sem retry o vpad só voltava com
    restart manual). Aqui a borda de conexão REVIVE a emulação pela factory
    completa (uhid→uinput, flavor da config) — sem precheck `uhid_available()`
    (não há device funcionando para proteger; qualquer backend é melhor que
    nenhum), mas sob o MESMO cooldown (reconexão BT em rajada não vira spam).
    """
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
    """MAC canônico do controle PRIMÁRIO, ou None (MÁSCARA-POR-JOGADOR-01)."""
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
    """O último dono do posto do P1 nesta sessão (o runtime), para o pad renascer com ele."""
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
    """Grava o dono do posto do P1 no runtime da sessão; nunca levanta."""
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
    """O dono do posto agora; sem ele (o começo do daemon), o último que a sessão viu."""
    identity = primary_identity(daemon)
    if identity is None:
        return o_dono_lembrado_do_p1()
    lembrar_o_dono_do_p1(identity)
    return identity


def ancorar_o_p1_no_aparelho(daemon: DaemonProtocol) -> bool:
    """O pad do P1 segue o dono do posto de agora: a âncora do gadget vai junto.

    O-PAR-DO-PAD (12/10/2026): o pad do P1 nasce com a identidade que houver
    na hora, e no boot o ``primary_uniq`` ainda é vazio; o posto também passa
    a outro controle sem recriar o pad. Pergunta no relógio da identidade do
    laço do daemon. Sem dono resolvido, nada muda («não sei» não é «mudou»).
    """
    identity = primary_identity(daemon)
    if identity is None:
        return False
    lembrar_o_dono_do_p1(identity)
    ancorar = getattr(getattr(daemon, "_gamepad_device", None), "ancorar_no_aparelho", None)
    if not callable(ancorar):
        return False
    return bool(ancorar(identity))


def read_primary_calibration(daemon: DaemonProtocol) -> bytes | None:
    """Feature 0x05 do controle PRIMÁRIO para o vpad do P1 (GYRO-01)."""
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
    """Sobe o leitor do hidraw do P1 em todo modo: o relógio do mudo e, no uhid, o movimento.

    No Xbox o pad é uinput e não tem canal de movimento: o leitor dá só o relógio do mudo
    (`physical_report_reader.a_peca_calou`), pelo mesmo fd do broker.
    """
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

    def _primary_hidraw() -> str | None:
        try:
            path = hidraw_fn()
        except Exception:
            return None
        return path if isinstance(path, str) else None

    reader = PhysicalReportReader(
        path_provider=_primary_hidraw, vpad=device, opener=make_broker_opener(daemon)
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
    """Para o espelho de motion do P1 (idempotente)."""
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
    """Anota no vpad o par que FOI AOS MOTORES (MOTOR-QUE-NAO-SE-VE-01)."""
    if efetivo is None or vpad is None:
        return
    anotar = getattr(vpad, "registrar_rumble_no_fisico", None)
    if anotar is None:
        return
    with contextlib.suppress(Exception):
        anotar(efetivo[0], efetivo[1])


def make_primary_rumble_sink(daemon: DaemonProtocol) -> Callable[[int, int], None]:
    """Sink de FF do vpad do P1 → rumble físico do controle PRIMÁRIO."""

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
    """True quando um apply de flavor IDÊNTICO deve recriar o vpad (VPAD-02).

    Re-selecionar DualSense na GUI é o "botão de força" da promoção
    uinput→uhid: os dois backends respondem flavor 'dualsense', então o
    early-return que comparava SÓ o flavor fazia da re-seleção um no-op — não
    existia caminho pela interface para recuperar um vpad degradado. A
    comparação agora é (flavor, backend), com os MESMOS gates da promoção do
    hotplug — porque perfis/autoswitch reaplicam a emulação a cada troca de
    janela e um apply idêntico não pode recriar o device à toa:

    - backend já uhid (ou máscara xbox, uinput por design) → no-op de verdade;
    - **latch do BT-04(b)**: `origin != "manual"` NUNCA promove — o botão de
      força é gesto da USUÁRIA (1 clique = 1 tentativa). Perfis/autoswitch
      reaplicam a emulação a cada troca de janela; com o uhid quebrado por
      razão estável que o precheck não enxerga (kernel sem `hid_playstation`:
      `uhid_available()` só testa o acesso ao nó), cada apply automático
      pós-cooldown destruiria o vpad uinput que FUNCIONA e pagaria ~0,5 s de
      `wait_for_bind` com o input congelado — input drop periódico indefinido
      no meio do jogo. A recuperação automática que existe é a do hotplug
      (VPAD-01), em borda física de conexão — não em timer de janela;
    - backend fake veta (VPAD-08): recriar daria só OUTRO uinput (churn);
    - `uhid_available()`: com o uhid quebrado, derrubar o uinput que funciona
      seria input drop sem ganho nenhum;
    - cooldown compartilhado com o VPAD-01 (`REBACKEND_COOLDOWN_SEC`): o uhid
      que aceita o CREATE2 mas nunca binda passa pelo precheck — sem a trava,
      cada apply derrubaria o vpad em loop no meio do jogo. Ressalva do
      VPAD-02: esse no-op devolve True (a GUI mostra sucesso), então NÃO pode
      ser mudo — o motivo vai para o journal ("cliquei e nada" tem rastro).
    """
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
    """De onde um start SEM opinião herda o caminho — e é UM lugar só.

    O-CAMINHO-NAO-VAZA-01, 17/09/2026. A herança é a ESCOLHA DO USUÁRIO
    (`config.gamepad_caminho_global`, o que o boot relê de
    `gamepad_caminho.flag`), nunca o caminho da sessão que está correndo.

    ATÉ 17/09 ESTA RESPOSTA SAÍA DE `config.gamepad_caminho` — o slot da SESSÃO
    —, e era o vazamento inteiro: o `"xbox"` que o perfil do jogo pede
    ficava lá e virava lei sobre os 29 perfis que não opinam. O jogo, que
    não tem sequer seção `mode`, abria em uinput, e com ele iam embora as dez
    linhas do mapa que só existem no caminho DualSense — a IMU entre as dez. A
    queixa de uso: num jogo com controle por movimento, na hora de usar o
    movimento, o controle não respondeu.

    É função nomeada, e não uma linha embutida, para a régua poder MORDER o
    ponto exato: `test_o_caminho_nao_vaza_entre_jogos` repõe aqui a leitura
    velha e o laço de produção inteiro roda por cima da leitura velha.

    E AGORA NÃO HERDA DE LUGAR NENHUM — CAMINHO-CONTAGIO-01, ponto 2 do escopo
    de 19/09/2026, e é ordem de produto:

        tudo DualSense e tudo ligado, a máscara DualSense por padrão, e o
        vazamento como a preocupação a curar.

    A O-CAMINHO-NAO-VAZA-01 mudou a FONTE da herança — do slot da sessão para a
    escolha do usuário — e o vazamento voltou por outra porta: o `gamepad_caminho.flag`
    é escrito por TODO gesto manual, e o PS + R3 dentro de um jogo é manual.
    Medido em 18/09: um aperto no jogo carimbou `xbox` no arquivo
    global, e **26 dos 29 perfis não têm `mode.caminho`** — herdaram todos, o
    jogo medido entre eles, com giroscópio e touchpad fora do jogo.

    **A CURA NÃO É UMA FONTE MELHOR, É NENHUMA FONTE.** Enquanto um start sem
    opinião herdar de qualquer lugar, existe um lugar a envenenar; a terceira
    porta seria achada pela terceira vez. O caminho DualSense é o que tem TODAS
    as features (UHID: giroscópio, acelerômetro e touchpad chegam ao jogo), e é
    o default que a ordem de 17/09 já pedia — *"os jogos e perfis tem que
    iniciar com todas as features ativadas por default"*.

    O `gamepad_caminho_global` CONTINUA EXISTINDO e continua sendo escrito: ele
    é o que a tela mostra como escolha do usuário e o que o `--status` relata. O que
    mudou é que ninguém NASCE dele.

    **DEVOLVER ``None`` É O QUE ENTREGA «TUDO DUALSENSE», E NÃO CRAVAR
    `dualsense`** — medido em 19/09, e a diferença aparece num caso só, que é
    justamente o do ensaio. ``None`` significa *"ninguém escolheu"*, e quem lê
    aplica `virtual_pad.caminho_resolvido`, que responde pela MÁSCARA:

        caminho_resolvido(None, "dualsense")  ->  dualsense   (UHID: tudo ligado)
        caminho_resolvido(None, "xbox")       ->  xbox

    A máscara nasce `dualsense`, então o default É DualSense para todo perfil
    que não opina — que é o jogo e os outros 25. Cravar `dualsense` aqui
    daria o mesmo resultado nesse caso e um resultado ERRADO no outro: com o
    cartão do P1 em «Xbox 360» (escolha do usuário, máscara `xbox`), o slot passaria
    a dizer `dualsense` sobre um aparelho que `quer_uhid` mantém em uinput — a
    tela afirmando DualSense sobre um vpad Xbox. É o F7 desta casa, o produto
    dizendo uma coisa e fazendo outra, e foi a premissa de
    `test_com_o_cartao_em_xbox_360_o_chip_acende_o_escolhido_e_nao_a_mascara`
    que o revelou.
    """
    return None


def _ha_jogo_em_foco(daemon: DaemonProtocol) -> bool:
    """Há uma janela de jogo em foco AGORA? — CAMINHO-CONTAGIO-01, 19/09/2026."""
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
    """Anota o CAMINHO — e são DOIS lugares, porque são DUAS perguntas."""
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
    """O MODO que vale nesta sessão — o dono único que todo restart lê.

    O-MODO-XBOX-NAO-E-QUEDA-02 (28/09/2026), item 1 da cura consolidada. O
    slot da sessão (`config.gamepad_caminho`) é escrito por quem ESCOLHE o
    modo: o perfil ativado (o lançamento, o autoswitch, o boot) e o gesto do usuário.
    Quem só RECRIA o pad (a ordem do co-op, o revive, a volta do Steam Input, a
    promoção, o juiz das máscaras, o cartão, a saída do Modo Nativo, a
    automação de dois controles) lê daqui e não escolhe nada.

    Medido na sessão do usuário de 27/09 às 21h07 e às 23h28: o lançamento do
    jogo pôs o pad em DualSense e, segundos depois, um restart o devolveu
    ao Xbox sem que o diário dissesse quem pediu. Cada restart tinha a sua
    fonte (a foto da suspensão, o caminho do pad velho, nenhuma).
    """
    from hefesto_dualsense4unix.integrations.virtual_pad import normalizar_caminho

    return normalizar_caminho(getattr(getattr(daemon, "config", None), "gamepad_caminho", None))


def nomear_o_restart(daemon: Any, motivo: str) -> str | None:
    """O restart diz quem o pediu, e devolve o caminho do dono."""
    caminho = caminho_da_sessao(daemon)
    logger.info("p1_reerguido", motivo=motivo, caminho=caminho)
    return caminho


def reerguer_o_p1(daemon: Any, *, motivo: str, flavor: str | None = None) -> str:
    """Recria o pad do P1 no modo da sessão e devolve o desfecho `EMU_*`.

    Quem reergue é o laço do tique (a ordem do coop, a máscara reconciliada):
    com o fio de nascimento no ar, o pad novo nasce fora do tique
    (O-PAD-QUE-NASCE-NAO-PARA-O-TIQUE-DOS-OUTROS-01).
    """
    return start_gamepad_emulation_desfecho(
        daemon,
        flavor,
        origin="profile",
        caminho=nomear_o_restart(daemon, motivo),
        no_tique=True,
    )


@dataclass
class OP1QueNasce:
    """O pedido do pad do P1 que nasce pelo fio, com o que a instalação precisa.

    `kwargs` são os argumentos do `make_virtual_pad` fora a máscara (`key`) e a
    identidade, que vão à parte. `desfecho` é o `EMU_*` da instalação (``None``
    enquanto nasce), e `depois` é o que quem pediu faz com ele, no tique em que o
    pad se instala (:func:`fechar_o_p1_que_nasceu`).
    """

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
        """O que vai ao `make_virtual_pad`: máscara, caminho efetivo, roupa, identidade e uhid."""
        from hefesto_dualsense4unix.integrations.virtual_pad import caminho_resolvido

        return (
            self.key, self.identity, self.mascara_do_p1,
            caminho_resolvido(self.caminho_pedido, self.mascara_do_p1),
            self.kwargs.get("roupa"), self.kwargs.get("allow_uhid"),
        )

    def mesmo_pedido(self, outro: OP1QueNasce) -> bool:
        """O mesmo pad, pelo que sai e não pelos motivos: o que nasce vale pelo novo."""
        return self._o_pad() == outro._o_pad()

    def juntar(self, outro: OP1QueNasce) -> None:
        """O pedido igual que se junta deixa o que traz: a escolha do caminho e a origem manual."""
        if outro.caminho_e_escolha:
            self.caminho, self.caminho_e_escolha = outro.caminho, True
        if outro.origin == "manual":
            self.origin = outro.origin
        if self.flavor is None:
            self.flavor = outro.flavor


def o_p1_que_nasce(daemon: Any) -> OP1QueNasce | None:
    """O pedido do P1 que nasce pelo fio agora, ou ``None``."""
    contexto = getattr(getattr(daemon, "_coop_manager", None), "_p1_que_nasce", None)
    return contexto if isinstance(contexto, OP1QueNasce) else None


def o_p1_nasce_pelo_fio(daemon: Any, *, no_tique: bool = False) -> bool:
    """O pad do P1 pedido agora nasce no fio de nascimento?

    O-P1-QUE-NASCE-FORA-DO-TIQUE-NASCE-NO-FIO-DE-NASCIMENTO-01: quem decide é o fio em
    que o pedido roda, e não quem o pede. O laço do asyncio é o do `_poll_loop`, e
    todo pedido nele (o tique, o PS + R3, a roupa, a saída do Nativo, a IPC) segura a
    leitura de todos os controles enquanto o broker responde; fora dele (a subida,
    um executor) o pad nasce na hora, como sempre. `no_tique`: o laço do tique, que
    ainda vale sem a marca do fio (os dublês).
    """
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
    """O pedido que o `start` deixou nascendo agora: o novo, ou o igual a que se juntou."""
    contexto = o_p1_que_nasce(daemon)
    if contexto is None or contexto.desfecho is not None:
        return None
    return contexto


def fechar_o_p1_que_nasceu(daemon: Any) -> None:
    """O que quem pediu o P1 faz com o desfecho, no tique em que ele se instalou.

    O `_poll_loop` chama depois do `forward_all`, fora da fila do co-op: o
    `coop.sync` de quem ligou a emulação e o modo que se grava no perfil não rodam
    no meio da entrega.
    """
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
    """O desfecho de verdade do P1 que nasce pelo fio, sem segurar o laço.

    ``None``: nada nasce (o `start` já disse o desfecho). O pedido que outro venceu,
    ou que não se instalou no prazo, é ``"falhou"``: o pad dele não existe.
    """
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
    """Um pedido novo do P1 (ou o fim dele) vence o pad que ainda nascia."""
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
    """Cria o gamepad virtual com a máscara `flavor`. Idempotente. True = ATIVO.

    Fachada histórica de `start_gamepad_emulation_desfecho`: devolve o bool que
    sempre quis dizer "ativo ao final" — e NUNCA "aplicou o pedido", que é o
    mal-entendido que o VERDADE-01 desfez. Quem precisa distinguir aplicou de
    já-estava de bloqueado-pelo-jogo chama a versão `_desfecho`.

    `origin` é OBRIGATÓRIO e keyword-only — decisão medida de 08/08/2026
    (ORIGEM-QUE-MENTE-01): o default `"manual"` fazia o SILÊNCIO de um cliente
    virar gesto do usuário, e foi assim que nasceu o "Jogador 3" fantasma (pedido sem
    origem furava o portão JOGO-01 e ainda calava o autoswitch por 30 s). O
    VERDADE-01 (18/08) só alargou o TIPO, para caber `"gesto_de_perfil"` — não
    devolveu o default. Há portão que reprova o retorno dele.
    """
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
    """Cria o gamepad virtual com a máscara `flavor` e DIZ o que aconteceu.

    `caminho_e_escolha=False` (O-MODO-XBOX-NAO-E-QUEDA-02, 28/09/2026): o
    `caminho` veio do dono da sessão (:func:`caminho_da_sessao`) e não de uma
    escolha, então vale para o pad e para o slot e nunca chega ao arquivo do usuário,
    nem com `origin="manual"` (o gesto do cartão escolhe máscara, não modo).

    MODO-DE-CONEXAO-01 (13/09/2026): `caminho` é o MODO de conexão
    (`virtual_pad.CAMINHO_DUALSENSE` · `CAMINHO_XBOX`), e ele NÃO é a máscara.
    ``None`` = o chamador não opina, e vale a ESCOLHA DO USUÁRIO
    (`config.gamepad_caminho_global`, o que o boot relê de `gamepad_caminho.flag`)
    ou, sem escolha nenhuma, o que sai da máscara. Nunca o canal que o jogo
    anterior deixou de pé — O-CAMINHO-NAO-VAZA-01, 17/09/2026.
    A idempotência compara (máscara efetiva, canal): trocar de caminho com a
    mesma máscara RECRIA o vpad no outro canal — era o `ja_estava` desta função
    que fazia o chip «Xbox» dizer «aplicado» sem mudar nada.

    VERDADE-01: devolve o vocabulário `EMU_*` — `"aplicado"`, `"ja_estava"`,
    `"bloqueado_por_jogo"` ou `"falhou"`. Os três primeiros deixam a emulação
    ATIVA ao final (é isso, e só isso, que o bool da fachada diz).
    `"recusado_steam_input"` existe no vocabulário mas NÃO sai daqui desde
    09/08/2026 — ver a nota do ESCONDER-EM-VEZ-DE-SAIR-01 abaixo.

    `origin` é OBRIGATÓRIO aqui pela mesma razão da fachada (08/08/2026,
    ORIGEM-QUE-MENTE-01): este é o seam por onde o pedido entra de verdade, e
    um default reabriria a porta dos fundos que aquela cura fechou.

    Desliga a emulação de mouse (mútua exclusão) e faz grab do controle real.
    Idempotência por (flavor, backend): apply idêntico com backend saudável é no-op; mesma
    máscara DualSense com backend degradado (uinput) recria em uhid (VPAD-02).
    `origin` vem de `set_gamepad_emulation` (BT-04(b)): só o gesto MANUAL da
    usuária destrava a promoção por apply idêntico — perfil/autoswitch nunca
    recriam o vpad degradado (o latch anti-churn; ver `_deve_promover_backend`).
    `"gesto_de_perfil"` (VERDADE-01) conta como automático em TUDO aqui — só o
    gate R-04 o reconhece como gesto do usuário.

    NOTA DATADA — 09/08/2026 (ESCONDER-EM-VEZ-DE-SAIR-01). Aqui havia a trava da
    JOGO-01: *"com a exceção de Steam Input ATIVA, todo apply AUTOMÁTICO é
    recusado — nos appids da allowlist o dispositivo do jogo é o físico, e o
    autoswitch recriaria o vpad que a suspensão acabou de retirar"*. A suspensão existia
    para PROTEGER a suspensão, e a suspensão saiu do caminho da marca: no jogo
    marcado o dispositivo do jogo passou a ser o vpad. Recusar o apply do perfil
    ali seria recusar justamente o dispositivo que a marca promete entregar. O
    ramo que encerra uma suspensão HERDADA continua abaixo, agora guardado pelo
    flag da suspensão e não pela exceção: ele existe para o daemon que subiu
    ANTES desta cura e está com uma suspensão de pé agora. Deixou de ser só o
    gesto do usuário — QUALQUER apply passa a encerrá-la, e tem de ser assim, porque
    do contrário a suspensão herdada sobreviveria até o usuário lembrar de clicar no
    botão. Por isso a origem foi para dentro do log.
    """
    from hefesto_dualsense4unix.daemon.subsystems.coop import (
        numero_do_nome_do_primario,
    )
    from hefesto_dualsense4unix.daemon.subsystems.external_mask import mascara_efetiva
    from hefesto_dualsense4unix.integrations.uinput_gamepad import normalize_flavor
    from hefesto_dualsense4unix.integrations.virtual_pad import (
        a_roupa_mudou,
        caminho_do_vpad,
        caminho_resolvido,
        make_virtual_pad,
        normalizar_caminho,
        o_aparelho_mudou,
        quer_uhid,
    )

    key = normalize_flavor(
        flavor if flavor is not None else getattr(daemon.config, "gamepad_flavor", None)
    )
    identity = a_identidade_do_p1_que_nasce(daemon)
    mascara_do_p1 = mascara_efetiva(identity, key)
    caminho_pedido = normalizar_caminho(caminho) or _caminho_a_herdar(daemon)
    uhid_pedido = quer_uhid(caminho_pedido, mascara_do_p1)
    roupa = a_roupa_que_o_pad_veste(daemon)
    nascendo = o_p1_que_nasce(daemon)

    def gravar_o_gesto(desfecho: str) -> None:
        """O gesto manual que pôs o pad de pé vai ao arquivo do usuário; o que falhou, não."""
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
        kwargs={"roupa": roupa, "allow_uhid": controller_allows_uhid(daemon)},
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
        roupa_mudou = a_roupa_mudou(existing, roupa)
        mesmo_canal = mesmo_aparelho and not roupa_mudou
        if (
            getattr(existing, "flavor", None) == mascara_do_p1
            and mesmo_canal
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
                else f"troca_de_roupa:{roupa:04x}"
                if mesmo_aparelho and roupa_mudou
                else "troca_de_caminho:"
                f"{caminho_resolvido(caminho_pedido, mascara_do_p1)}"
            ),
        ):
            return EMU_BLOQUEADO_POR_JOGO
        stop_gamepad_emulation(daemon, persist=False, release_grab=False)

    if getattr(daemon, "_mouse_device", None) is not None:
        from hefesto_dualsense4unix.daemon.subsystems.mouse import stop_mouse_emulation

        stop_mouse_emulation(daemon, persist=False)

    carta = numero_do_nome_do_primario(daemon)
    contexto = OP1QueNasce(
        key=key,
        flavor=flavor,
        identity=identity,
        mascara_do_p1=mascara_do_p1,
        caminho=caminho,
        caminho_pedido=caminho_pedido,
        caminho_e_escolha=caminho_e_escolha,
        origin=origin,
        carta=carta,
        kwargs={
            "rumble_sink": make_primary_rumble_sink(daemon),
            "player": carta,
            "allow_uhid": controller_allows_uhid(daemon),
            "calibration_0x05": functools.partial(read_primary_calibration, daemon),
            "caminho": caminho_pedido,
            "roupa": roupa,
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
            mascara_do_p1=mascara_do_p1,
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
    """O pad do P1 nasceu (ou não): instala no daemon e devolve o desfecho `EMU_*`.

    O que quem pediu faz com o desfecho (`contexto.depois`) vai ao tique, por
    :func:`fechar_o_p1_que_nasceu`; o daemon sem o laço (um dublê) o faz aqui.
    """
    contexto.desfecho = _instalar_o_p1(daemon, device, contexto, ms)
    if contexto.depois:
        nasceram = getattr(daemon, "_p1_que_nasceu", None)
        if isinstance(nasceram, list):
            nasceram.append(contexto)
        else:
            fechar_o_p1_que_nasceu(SimpleNamespace(_p1_que_nasceu=[contexto]))
    return contexto.desfecho


def _instalar_o_p1(
    daemon: DaemonProtocol, device: VirtualPad | None, contexto: OP1QueNasce, ms: float | None
) -> str:
    from hefesto_dualsense4unix.daemon.subsystems.coop import anotar_o_nascimento
    from hefesto_dualsense4unix.integrations.virtual_pad import (
        caminho_resolvido,
        motivo_da_degradacao,
    )

    anotar_o_nascimento(daemon, ms)
    key, origin, carta = contexto.key, contexto.origin, contexto.carta
    caminho, caminho_pedido = contexto.caminho, contexto.caminho_pedido
    mascara_do_p1, identity = contexto.mascara_do_p1, contexto.identity
    if device is None:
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
    """Todo boneco veste a máscara efetiva de AGORA: o P1 e os secundários."""
    from hefesto_dualsense4unix.daemon.subsystems.external_mask import (
        mascara_efetiva,
        vpad_ficou_para_tras,
    )
    from hefesto_dualsense4unix.integrations.virtual_pad import a_roupa_mudou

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
        and (
            vpad_ficou_para_tras(
                getattr(vpad, "flavor", None),
                identity,
                flavor_do_jogo,
                vpad=vpad,
                caminho=caminho,
            )
            or a_roupa_mudou(vpad, a_roupa_que_o_pad_veste(daemon))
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
    daemon: DaemonProtocol, *, persist: bool = True, release_grab: bool = True
) -> None:
    """Para e descarta o gamepad virtual. Idempotente."""
    _largar_o_p1_que_nasce(daemon)
    stop_motion_reader(daemon)
    soltar_a_ativacao(daemon)
    parar_os_acionadores(daemon)
    tinha_device = daemon._gamepad_device is not None
    if tinha_device:
        with contextlib.suppress(Exception):
            _parar_o_pad_do_p1(daemon, daemon._gamepad_device)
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
    _materialize_launch_env(daemon)
    if tinha_device:
        logger.info("gamepad_emulation_stopped")
    if release_grab and not _daemon_parando(daemon):
        _avisar_troca_de_modo(daemon)


def _avisar_troca_de_modo(daemon: DaemonProtocol) -> None:
    """Dispara o aviso de modo na lightbar. AVISO-DE-MODO-01 (19/08/2026).

    Fina de propósito: a decisão inteira (qual é o modo, qual é a cor, se
    mudou, e a piscada numa thread) mora em
    `daemon/subsystems/hotkey.avisar_troca_de_modo`. Aqui fica só o GATILHO,
    porque é este arquivo que tem o ponto por onde toda troca passa.

    **Os dois pontos, e por que são estes dois.** O usuário troca de modo por quatro
    portas — o gesto, a janela, a CLI/IPC e o autoswitch — e o aviso tem de
    acender nas quatro. Não há função única que todas atravessem, mas há dois
    estados e cada um tem seu ponto:

    - **com vpad de pé** (máscara DualSense, máscara Xbox, Steam Input na
      frente): `dispatch_gamepad`, que o poll loop chama a cada tique. O aviso
      é level-triggered, então uma comparação de string por tique cobre
      qualquer troca, tenha vindo de onde tiver vindo, com a latência de um
      tique;
    - **sem vpad** (mouse+teclado e Modo Nativo): o fim do
      `stop_gamepad_emulation`, que é por onde os dois entram — o Modo Nativo
      inclusive, porque `lifecycle._release_controller_to_game` desliga a
      emulação ANTES de mutar a saída (`set_output_mute(True)`). Até 23/09/2026
      essa ordem era o que deixava o branco do Nativo sair; hoje a luz sai sob o
      mute (`D-2309-NO-NATIVO-A-LUZ-E-O-NUMERO-SAO-DO-HEFESTO`). A guarda de lá
      (`release_grab`, não `persist`) está explicada no próprio ponto.

    `suppress(Exception)` largo: um aviso NUNCA pode derrubar o dispatch do
    controle, que é a ROTA do jogo. Mesma disciplina do `_reconciliar_launch`.
    """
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
    """O giroscópio do físico vira deslocamento no que o jogo já lê."""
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
    """Soma a deflexão ao analógico que o arranjo move."""
    if arranjo.destino == roteador.DESTINO_ANALOGICO_ESQUERDO:
        lx, ly = roteador.misturar(lx, ly, dh, dv)
    else:
        rx, ry = roteador.misturar(rx, ry, dh, dv)
    return lx, ly, rx, ry


def _agora() -> float:
    """O relógio do laço do botão (um nome só para os testes trocarem)."""
    return time.monotonic()


def ativar_o_botao(
    store: Any,
    uniq: str | None,
    botoes: frozenset[str],
    l2: int,
    r2: int,
    soltos: frozenset[str],
) -> tuple[frozenset[str], int, int, frozenset[str]]:
    """Alternar, repetir, toque longo e duplo do controle ``uniq``: o dono único do P1 e do co-op.

    Sem modo neste controle, tudo passa intacto (o mesmo objeto).
    """
    return ativacao_de_botao.traduzir(store, uniq, botoes, l2, r2, _agora(), soltos)


def filtrar_o_botao(
    store: Any,
    uniq: str | None,
    botoes: frozenset[str],
    l2: int,
    r2: int,
    soltos: frozenset[str],
) -> tuple[frozenset[str], int, int, frozenset[str]]:
    """O tremor, o aperto mínimo e a trava do controle ``uniq``: o dono único do P1 e do co-op.

    Roda ANTES da troca de botões: o filtro mede o botão que a mão apertou, não o que a troca
    entrega. Sem filtro neste controle, tudo passa intacto (o mesmo objeto).
    """
    return filtro_de_botao.traduzir(store, uniq, botoes, l2, r2, _agora(), soltos)


def moldar_os_analogicos(
    store: Any, uniq: str | None, lx: int, ly: int, rx: int, ry: int
) -> tuple[int, int, int, int]:
    """A forma dos analógicos FÍSICOS do controle ``uniq``: o dono único do P1 e do co-op.

    Entra ANTES de `aplicar_o_movimento`: a curva é da mão, e a mira tem piso e calibração
    próprios. Sem curva neste controle, tudo passa intacto.
    """
    return curva_do_analogico.moldar_o_fisico(store, uniq, lx, ly, rx, ry)


def entregar_os_analogicos(
    store: Any, uniq: str | None, lx: int, ly: int, rx: int, ry: int, l2: int, r2: int
) -> tuple[int, int, int, int, int, int]:
    """A inversão, a troca e os gatilhos do controle ``uniq``: o dono único do P1 e do co-op.

    Entra DEPOIS de `aplicar_o_movimento`: o sentido e o lado de saída valem para o físico e
    para a mira, e o `lado_do_giro` conta com isso. Sem curva neste controle, tudo passa intacto.
    """
    return curva_do_analogico.entregar(store, uniq, lx, ly, rx, ry, l2, r2)


def soltar_a_ativacao(daemon: Any, uniq: str | None = None) -> None:
    """Solta o botão que o modo ou a trava segurava (de ``uniq`` ou de todos). Idempotente."""
    store = getattr(daemon, "store", None)
    ativacao_de_botao.esquecer(store, uniq)
    filtro_de_botao.esquecer(store, uniq)


def soltar_o_que_o_controle_segurava(daemon: Any, uniq: str | None = None) -> None:
    """Quem perdeu o controle solta tudo o que ele segurava. Idempotente; nunca levanta.

    O botão alternado, a repetição e a trava (de ``uniq``, ou de todos), toda tecla e todo
    clique do mouse e do teclado virtuais, os do desktop e os da tabela no jogo, e o pad do
    P1 em repouso: nada fica apertado no jogo nem no computador depois da queda de leitura.
    """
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
    """O `TriggerThreshold` do protocolo UDP dos mods no gatilho de `uniq`: abaixo do limiar dele, zero.

    Um dono só do corte, para o pad do P1 e o de cada jogador do co-op. Sem
    limiar guardado (ou store sem ele), o valor passa cru.
    """
    limiar_de = getattr(store, "udp_trigger_threshold_de", None)
    if not callable(limiar_de) or uniq is None:
        return l2, r2
    limiar_l, limiar_r = limiar_de(uniq)
    return (l2 if l2 >= limiar_l else 0, r2 if r2 >= limiar_r else 0)


def sem_o_gesto_do_ps(
    daemon: Any, de: str | None, botoes: frozenset[str]
) -> frozenset[str]:
    """Os botões de `de` sem os membros do gesto do PS que ele segura. Nunca levanta.

    O latch é o do `HotkeyManager` (`combo_buttons_active`), por controle: o
    mesmo que o desktop lê. O PS sozinho segue ao jogo; calam-se os OUTROS
    membros do combo (o R3 do PS + R3, o L3 do PS + L3, o direcional, o
    Options). Sem gerente de atalhos, ou com nada a calar, devolve o mesmo objeto.
    """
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
    """O ``(l2, r2)`` de `de` sem o eixo que o gesto dos acessórios segura. Nunca levanta.

    O jogo lê o gatilho pelo EIXO (``ABS_Z``/``ABS_RZ``): calar só o botão ``r2_btn`` deixaria o
    PS + R2 atirar. `botoes` são os do controle COM o PS e `cru` os eixos antes do limiar do protocolo UDP dos mods.
    """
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
    """O fim da sessão do pad (ou do jogo, sem ``target_uniq``): gatilho, envelope, limiar zeram."""
    from hefesto_dualsense4unix.daemon.subsystems.gatilho_do_jogo import esquecer_o_gatilho
    from hefesto_dualsense4unix.integrations.envelope_da_haptica import esquecer_o_envelope

    esquecer_o_gatilho(daemon, target_uniq)
    esquecer_o_envelope(daemon, target_uniq)
    _esquecer_o_limiar_do_udp(getattr(daemon, "store", None), target_uniq)


def _esquecer_o_limiar_do_udp(store: Any, target_uniq: str | None) -> None:
    """O `TriggerThreshold` que o mod do jogo pediu sai com o jogo.

    D-2511-O-LIMIAR-DO-UDP-VALE-SO-ENQUANTO-O-JOGO-ESTA-EM-CENA: com ``target_uniq`` só o limiar
    daquele controle volta a zero; sem ele, o de todos. Nunca levanta.
    """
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
    """O gatilho e a háptica do jogo no tique: o atraso do teto, a batida e o jogo que fechou.

    Quando o jogo em cena sai ou troca (`appid_em_cena`, o que o autoswitch lê para o
    `jogo.fechou`), quem tinha gatilho ou intensidade recebe o zero. Nunca levanta.
    """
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
    """A peça calou: o pad fica em repouso, só a vibração do jogo segue. Nunca levanta.

    A pergunta é a do leitor da peça (`a_peca_calou`), sem relógio no laço. O mesmo vale
    para o P1 (`dispatch_gamepad`) e do P2 ao P4 (`CoopManager.forward_all`).
    """
    from hefesto_dualsense4unix.core.physical_report_reader import (
        a_peca_calou,
        soltar_o_pad_da_peca_muda,
    )

    if not a_peca_calou(leitor):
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
_trava_das_travas = threading.Lock()
_TRAVA_SEM_DONO = threading.RLock()


def trava_da_entrada(daemon: Any) -> threading.RLock:
    """A trava do caminho da entrada deste daemon: o fio da entrada e o tique repassam um por vez.

    O caminho (mistura, remapeamento e escrita no pad, do P1 ao P4) tem dois chamadores, o fio
    que o aperto acorda e o tique do laço; a trava os põe em fila, e nenhum dos dois espera o
    laço asyncio.
    """
    trava = getattr(daemon, _ATRIBUTO_DA_TRAVA_DA_ENTRADA, None)
    if trava is not None:
        return cast(threading.RLock, trava)
    with _trava_das_travas:
        trava = getattr(daemon, _ATRIBUTO_DA_TRAVA_DA_ENTRADA, None)
        if trava is None:
            trava = threading.RLock()
            try:
                setattr(daemon, _ATRIBUTO_DA_TRAVA_DA_ENTRADA, trava)
            except (AttributeError, TypeError):
                return _TRAVA_SEM_DONO
        return cast(threading.RLock, trava)


def dispatch_gamepad(
    daemon: DaemonProtocol,
    state: Any,
    buttons_pressed: frozenset[str],
    *,
    manter: bool = True,
) -> None:
    """O pad do P1: a manutenção (só no laço) e o caminho da entrada ao pad virtual.

    ``manter=False`` é o fio da entrada: só o caminho (mistura, remapeamento e escrita), sem
    o aviso da troca de modo, a vibração e os eventos do jogo. O caminho roda sob a
    :func:`trava_da_entrada` e não toca disco, processo nem o laço asyncio.
    """
    if manter:
        _avisar_troca_de_modo(daemon)
        bater_a_vibracao(daemon)
        _bater_os_eventos_do_jogo(daemon)
    with trava_da_entrada(daemon):
        device = daemon._gamepad_device
        if device is None or _o_p1_e_do_de_fora(daemon):
            return
        if o_pad_da_peca_muda_repousa(device, getattr(daemon, "_motion_reader", None)):
            return
        buttons_pressed, soltos = _apertos_do_primario(daemon, device, buttons_pressed)
        do_edge = _os_do_edge(state)
        if do_edge:
            buttons_pressed = buttons_pressed | do_edge
        buttons_pressed = com_os_acionadores(daemon, primary_identity(daemon), buttons_pressed)
        buttons_pressed, state = com_os_apoios(
            daemon, primary_identity(daemon), buttons_pressed, state
        )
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
                    store, primary_identity(daemon), botoes, l2, r2, soltos)
            da_mao = botoes
            troca = remapeamento_da_peca(store, primary_identity(daemon))
            if troca:
                botoes, l2, r2 = traduzir_remapeamento(botoes, l2, r2, troca)
            com_modo = ativacao_de_botao.alguma(store)
            if com_modo:
                tocados = traduzir_remapeamento(soltos, 0, 0, troca)[0] if troca else soltos
                botoes, l2, r2, tocados = ativar_o_botao(
                    store, primary_identity(daemon), botoes, l2, r2, tocados)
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
    """Os dedos apoiados como `(identidade, x, y)`, do `TouchState` do leitor."""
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
    """O touchpad da peça `uniq` vira botões (zonas) ou cursor. Nunca levanta.

    O cursor segue o ajuste do cursor dos analógicos (precisão, permanência, clique travado).
    Fora do foco do jogo (`toque_do_computador`) a rota cede: o nó solta e o sistema move e clica.
    """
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
            cursor.ajudar(uniq, botoes, l2, r2)
            if dx or dy:
                cursor.mover(*roteador.pixels_do_toque(dx, dy, peca), peca=uniq)
            cursor.clicar(uniq, bool(clicado))
        return botoes, l2
    except Exception as exc:
        logger.warning("roteador_do_toque_falhou", err=str(exc))
        return botoes, l2


def _largar_o_clique(daemon: Any, uniq: str) -> None:
    """O clique da peça `uniq` sai do botão do cursor, se o nó existe. Nunca levanta."""
    cursor = getattr(daemon, "_cursor_do_toque", None)
    if not cursor:
        return
    with contextlib.suppress(Exception):
        cursor.clicar(uniq, False)


def _conferir_o_cursor_do_toque(daemon: Any, store: Any) -> None:
    """O nó do cursor só fica de pé enquanto alguma peça o quer. Nunca levanta."""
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
    """O `primary_uniq` do INSTANTE, sem entrar na conta das réplicas da sessão."""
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
    """Leva ao dono o pedido do microfone do jogo. `True` = aplicado."""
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
    """Os dois ralos do microfone de UM pad virtual; `alvo` diz o controle na hora."""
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
    """Destrói o cursor do toque da sessão, se houver. Idempotente."""
    cursor = getattr(daemon, "_cursor_do_toque", None)
    if cursor is None:
        return
    if cursor is not False:
        with contextlib.suppress(Exception):
            cursor.stop()
    daemon._cursor_do_toque = None


def _rotulo_do_jogador(coop: Any, player: Any) -> str:
    """O ``N`` do ``jogador_N_uinput``: o número da carta, como o nome e a lâmpada."""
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
    """O ``{uniq: (jogo, hefesto)}`` deste daemon, criado na primeira consulta."""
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
    """Diz no diário o número que o jogo escreveu nas lâmpadas, a cada mudança. Nunca levanta."""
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
    """O fim da sessão do pad zera a marca: o próximo jogo é dito desde a primeira escrita."""
    if target_uniq is None:
        return
    marcas = getattr(daemon, _ATRIBUTO_DO_NUMERO_DO_JOGO, None)
    if isinstance(marcas, dict):
        marcas.pop(target_uniq, None)


class ApertosVistos:
    """A contagem de apertos que um pad virtual já recebeu, por par (leitor, pad)."""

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
        """Os nomes que foram apertados E soltos desde a última entrega."""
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


_ATRIBUTO_DOS_APERTOS_DO_P1 = "_apertos_vistos_do_p1"
_OS_DO_EDGE = frozenset(BOTOES_DO_EDGE.values())


def _os_do_edge(state: Any) -> frozenset[str]:
    """As traseiras e os Fn do Edge que o estado do primário leu do hidraw dele."""
    apertados = getattr(state, "buttons_pressed", None)
    if not isinstance(apertados, frozenset):
        return frozenset()
    return apertados & _OS_DO_EDGE


def _apertos_do_primario(
    daemon: Any, device: Any, buttons_pressed: frozenset[str]
) -> tuple[frozenset[str], frozenset[str]]:
    """(os botões de agora, os que já soltaram), lidos do retrato do primário."""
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
    """A chave dos mapas memoizados das barras e dos degraus: o ``maquina.json`` e o PERFIL.

    :func:`_motores_do_perfil_ativo` e :func:`_politicas_do_perfil_ativo` se chaveiam pelo nome
    do perfil ativo e por este selo. Só o da máquina não bastava: o degrau que se clica numa
    coluna da aba 05 grava no perfil ATIVO, que segue com o mesmo nome, e o «Aplicar» não passa
    por :func:`esquecer_motores_do_perfil`; a tela dizia Máximo e o motor seguia em Padrão até
    o daemon reiniciar. O arquivo do perfil é relido no máximo uma vez por segundo, como o da
    máquina: o FF do jogo chega a centenas de Hz. Nunca levanta.
    """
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


class PonteDosAcionadores:
    """Lê os acionadores declarados e diz, por controle, os botões que as teclas deles seguram."""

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

    def andar(self, declarados: Any, jogo_em_foco: Callable[[], bool]) -> None:
        """Um tique: larga o que saiu da declaração, procura o que falta, lê e prende/solta."""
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
        for chave in list(self._abertos):
            self._ler(chave)
        for aberto in self._abertos.values():
            self._prender(aberto, self._em_jogo)

    def apertados(self, controle: object) -> frozenset[str]:
        """Os botões que as teclas dos acionadores deste controle seguram agora."""
        from hefesto_dualsense4unix.core.remapeamento_de_botao import GATILHOS, chave

        alvo = chave(controle)
        if not alvo or not self._abertos:
            return frozenset()
        botoes: set[str] = set()
        for chave_do_aparelho, aberto in list(self._abertos.items()):
            declarado = self._declarados.get(chave_do_aparelho)
            if declarado is None or getattr(declarado, "controle", None) != alvo:
                continue
            teclas = getattr(declarado, "teclas", None) or {}
            for codigo in tuple(aberto.apertadas):
                botao = teclas.get(str(codigo))
                if botao:
                    botoes.add(GATILHOS.get(botao, botao))
        return frozenset(botoes)

    def parar(self) -> None:
        """Solta e fecha todo aparelho aberto. Idempotente."""
        for chave in list(self._abertos):
            self._fechar(chave)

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
            self._abertos[chave] = _AcionadorAberto(aparelho.evento, dispositivo)
            logger.info("acionador_aberto", evento=aparelho.evento, nome=aparelho.nome)

    def _ler(self, chave: str) -> None:
        """Lê a fila; no ``SYN_DROPPED``, descarta até o ``SYN_REPORT`` e relê o kernel."""
        aberto = self._abertos[chave]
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
                else:
                    aberto.apertadas.add(int(ev.code))
        except OSError as exc:
            logger.info("acionador_saiu", evento=aberto.evento, err=str(exc))
            self._fechar(chave)

    def _prender(self, aberto: _AcionadorAberto, prender: bool) -> None:
        if aberto.preso == prender:
            return
        try:
            (aberto.dispositivo.grab if prender else aberto.dispositivo.ungrab)()
            aberto.preso = prender
        except Exception as exc:
            logger.info("acionador_grab_falhou", evento=aberto.evento, err=str(exc))
            aberto.preso = prender

    def _fechar(self, chave: str) -> None:
        aberto = self._abertos.pop(chave, None)
        if aberto is None:
            return
        if aberto.preso:
            with contextlib.suppress(OSError):
                aberto.dispositivo.ungrab()
        with contextlib.suppress(OSError):
            aberto.dispositivo.close()


_ATRIBUTO_DA_PONTE = "_ponte_dos_acionadores"


def ponte_dos_acionadores(daemon: Any) -> PonteDosAcionadores | None:
    """A ponte do daemon, criada só quando há acionador declarado (sem declaração, custo zero)."""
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
    """Um tique da ponte, pela declaração viva do daemon (o ``machine.declare`` a troca).

    Roda uma vez por volta do laço do serviço, antes do pad e do co-op, com ou sem pad e com o
    leitor do controle mudo: o prender e o soltar pelo foco do jogo não dependem da entrada.
    """
    ponte = ponte_dos_acionadores(daemon)
    if ponte is None:
        return
    with passos_do_daemon(daemon, LACO_DO_POLL).isolado("acionadores"):
        ponte.andar(getattr(getattr(daemon, "_maquina", None), "acionadores", None),
                    lambda: _ha_jogo_em_foco(daemon))


def com_os_acionadores(daemon: Any, uniq: object, botoes: frozenset[str]) -> frozenset[str]:
    """Os botões do controle ``uniq`` somados aos que os acionadores dele seguram."""
    ponte = getattr(daemon, _ATRIBUTO_DA_PONTE, None)
    if not isinstance(ponte, PonteDosAcionadores):
        return botoes
    extra = ponte.apertados(uniq)
    return botoes | extra if extra else botoes


_CENTRO_DO_ANALOGICO = 128


def _o_de_maior_desvio(a: int, b: int) -> int:
    """Dos dois valores de um analógico, o mais longe do centro (empate fica com `a`)."""
    return a if abs(a - _CENTRO_DO_ANALOGICO) >= abs(b - _CENTRO_DO_ANALOGICO) else b


def _entradas_somadas(
    botoes: frozenset[str],
    eixos: tuple[int, int, int, int, int, int],
    apoios: Iterable[tuple[frozenset[str], tuple[int, int, int, int, int, int]]],
) -> tuple[frozenset[str], tuple[int, int, int, int, int, int]]:
    """A entrada do principal somada à de quem o apoia.

    Botões em OU; cada analógico (`lx ly rx ry`) pelo maior desvio do centro; cada gatilho
    (`l2 r2`) pelo maior valor. A vibração e o gatilho adaptativo não entram: ficam no principal.
    """
    lx, ly, rx, ry, l2, r2 = eixos
    for apertados, (alx, aly, arx, ary, al2, ar2) in apoios:
        botoes = botoes | apertados
        lx, ly = _o_de_maior_desvio(lx, alx), _o_de_maior_desvio(ly, aly)
        rx, ry = _o_de_maior_desvio(rx, arx), _o_de_maior_desvio(ry, ary)
        l2, r2 = max(l2, al2), max(r2, ar2)
    return botoes, (lx, ly, rx, ry, l2, r2)


def _entrada_do_snapshot(snap: Any) -> tuple[frozenset[str], tuple[int, int, int, int, int, int]]:
    return (
        frozenset(snap.buttons_pressed),
        (snap.lx, snap.ly, snap.rx, snap.ry, snap.l2_raw, snap.r2_raw),
    )


def somar_os_apoios_no_snapshot(snap: Any, apoios: Iterable[Any]) -> Any:
    """O retrato do principal (o `EvdevSnapshot`) com a entrada dos apoios somada."""
    botoes, (lx, ly, rx, ry, l2, r2) = _entradas_somadas(
        *_entrada_do_snapshot(snap), [_entrada_do_snapshot(a) for a in apoios]
    )
    return replace(snap, buttons_pressed=botoes, lx=lx, ly=ly, rx=rx, ry=ry, l2_raw=l2, r2_raw=r2)


def com_os_apoios(
    daemon: Any, uniq: object, botoes: frozenset[str], state: Any
) -> tuple[frozenset[str], Any]:
    """Os botões e o estado do primário `uniq` somados aos dos controles que o apoiam."""
    manager = getattr(daemon, "_coop_manager", None)
    ler = getattr(manager, "snapshots_dos_apoios", None)
    if not callable(ler) or not uniq:
        return botoes, state
    try:
        apoios = ler(uniq)
        if not apoios:
            return botoes, state
        soma, (lx, ly, rx, ry, l2, r2) = _entradas_somadas(
            botoes,
            (state.raw_lx, state.raw_ly, state.raw_rx, state.raw_ry, state.l2_raw, state.r2_raw),
            [_entrada_do_snapshot(a) for a in apoios],
        )
        return soma, replace(
            state, raw_lx=lx, raw_ly=ly, raw_rx=rx, raw_ry=ry, l2_raw=l2, r2_raw=r2
        )
    except Exception as exc:
        logger.debug("apoios_do_primario_falhou", err=str(exc))
        return botoes, state


def gatilhos_dos_acionadores(daemon: Any, uniq: object, l2: int, r2: int) -> tuple[int, int]:
    """O L2 e o R2 que uma tecla do acionador segura vão inteiros (o gatilho do pad é eixo).

    Só a tecla: o gatilho apertado pela mão segue com a força da mão, e a troca dele vem depois.
    """
    from hefesto_dualsense4unix.core.remapeamento_de_botao import FORCA_CHEIA, GATILHOS

    ponte = getattr(daemon, _ATRIBUTO_DA_PONTE, None)
    teclas = ponte.apertados(uniq) if isinstance(ponte, PonteDosAcionadores) else frozenset()
    return (FORCA_CHEIA if GATILHOS["l2"] in teclas else l2,
            FORCA_CHEIA if GATILHOS["r2"] in teclas else r2)


def parar_os_acionadores(daemon: Any) -> None:
    """Solta e fecha os acionadores (o modo saiu do pad virtual ou o daemon está parando)."""
    ponte = getattr(daemon, _ATRIBUTO_DA_PONTE, None)
    if isinstance(ponte, PonteDosAcionadores):
        ponte.parar()


def _decisao_do_arme(daemon: Any) -> str | None:
    """A decisão que deixa o arme do PRÓPRIO jogo recriar o pad com a autoridade dele, ou None.

    O arme (`launch_env.arm_launch_profile`) abre `game_signal.o_arme_do_proprio_jogo` só
    quando a autoridade é do appid dele e nenhum outro jogo está vivo; aqui se confere de
    novo que a autoridade `game` de agora é desse appid.
    """
    from hefesto_dualsense4unix.daemon.subsystems.game_signal import decisao_do_arme

    return decisao_do_arme(daemon)



def _parar_o_pad_do_p1(daemon: DaemonProtocol, device: Any) -> None:
    """O pad do P1 para sem esperar o broker, e só a parada do daemon espera.

    O-P1-E-O-GADGET-TARDIO-DESCEM-PELA-FILA-DA-DESCIDA-01 (25/10/2026): o `stop`
    do pad termina a descida do gadget no próprio fio, e quem para o P1 roda no
    laço do tique (a troca de ordem do co-op, a recriação do `start`, a promoção
    ao uhid, a IPC que desliga, o mouse que liga); com o broker preso, a entrada
    de todos parava ~4 s. A descida vai à fila (`uhid_gamepad.parar_fora_do_tique`),
    que guarda a ordem do MAC e do serial; a parada do daemon espera, porque nada
    depois da parada espera a fila por ele.
    """
    if _daemon_parando(daemon):
        device.stop()
        return
    from hefesto_dualsense4unix.integrations.uhid_gamepad import parar_fora_do_tique

    parar_fora_do_tique(device)


class _PassoDoP1:
    """O passo que segue o P1, com a chave que o faz único no pedido."""

    def __init__(self, chave: object, passo: Callable[[str], None]) -> None:
        self.chave = chave
        self.passo = passo

    def __call__(self, desfecho: str) -> None:
        self.passo(desfecho)


def seguir_o_p1_uma_vez(
    contexto: OP1QueNasce, chave: object, passo: Callable[[str], None]
) -> None:
    """O que segue o P1 que nasce, uma vez por pedido, com o desfecho de verdade.

    O-GESTO-QUE-PEDE-O-P1-RESPONDE-QUANDO-ELE-EXISTE-01 (25/10/2026): o pedido igual
    em voo se junta ao primeiro (`start_gamepad_emulation_desfecho` devolve o que
    nasce), e o passo dele, de mesma `chave`, já está no pedido: roda uma vez, no
    tique em que o pad se instala (:func:`fechar_o_p1_que_nasceu`).
    """
    if any(isinstance(p, _PassoDoP1) and p.chave == chave for p in contexto.depois):
        return
    contexto.depois.append(_PassoDoP1(chave, passo))


def vibrar_o_externo(
    daemon: DaemonProtocol, motor: Any, uniq: str, weak: int, strong: int
) -> tuple[int, int] | None:
    """O rumble do jogo no controle de fora, pelo nó dele, com a força do controle que recebe."""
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


_ATRIBUTO_DA_LUZ_DE_FORA = "_luz_do_jogo_nos_de_fora"


@dataclass
class _LuzDeFora:
    """O controle de fora em que o jogo acendeu o número: o nó, o retrato de antes e o último."""

    hidraw: str
    retrato: dict[str, int]
    numero: int | None = None


def _o_numero_do_jogo(daemon: Any, bits: Any, target_uniq: str) -> None:
    """O número que o jogo acendeu no pad: dito no diário e levado ao controle de fora."""
    _o_numero_que_o_jogo_escreveu(daemon, bits, target_uniq)
    _o_numero_do_jogo_no_controle_de_fora(daemon, bits, target_uniq)


def _luzes_de_fora(daemon: Any) -> dict[str, _LuzDeFora]:
    luzes = getattr(daemon, _ATRIBUTO_DA_LUZ_DE_FORA, None)
    if isinstance(luzes, dict):
        return luzes
    novas: dict[str, _LuzDeFora] = {}
    setattr(daemon, _ATRIBUTO_DA_LUZ_DE_FORA, novas)
    return novas


def _e_um_dualsense_aberto(daemon: Any, target_uniq: str) -> bool:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    abertos: set[str | None] = set()
    for nome in ("nos_hidraw_por_uniq", "alvos_conectados"):
        fonte: Any = getattr(daemon.controller, nome, None)
        if not callable(fonte):
            continue
        achados = fonte()
        uniqs = achados.values() if nome == "alvos_conectados" else achados
        abertos.update(norm_mac(uniq) for uniq in uniqs)
    return norm_mac(target_uniq) in abertos


def _o_numero_do_jogo_no_controle_de_fora(daemon: Any, bits: Any, target_uniq: str) -> None:
    """D-0211-A-LUZ-DE-JOGADOR-E-DO-JOGO: fora da autoridade do Hefesto (o mesmo portão do
    backend), as luzes de jogador do controle de fora mostram o número que o jogo acendeu no pad
    virtual dele, e o retrato de antes volta no fim da sessão. O DualSense recebe pelo backend.
    O desenho sem lâmpada não é número e não apaga o que o controle mostra
    (D-2311-O-ZERO-DO-JOGO-NAO-APAGA-O-NUMERO)."""
    try:
        if getattr(daemon, "display_authority", "unknown") == "daemon":
            return
        if _e_um_dualsense_aberto(daemon, target_uniq):
            return
        from hefesto_dualsense4unix.core import external_leds
        from hefesto_dualsense4unix.core.backend_pydualsense import (
            _endereco_mascarado,
            numero_do_desenho,
        )

        numero = numero_do_desenho(bits)
        luzes = _luzes_de_fora(daemon)
        if not numero:
            return
        luz = luzes.get(target_uniq)
        if luz is None:
            hidraw = external_leds.hidraw_do_uniq(target_uniq)
            caminhos = external_leds.luzes_do_externo(hidraw) if hidraw else []
            if hidraw is None or not caminhos:
                return
            luz = _LuzDeFora(hidraw=hidraw, retrato=external_leds.retrato_das_luzes(caminhos))
            luzes[target_uniq] = luz
        if luz.numero == numero:
            return
        if external_leds.acender_o_numero_do_jogo(luz.hidraw, numero):
            luz.numero = numero
            logger.info(
                "luz_do_jogo_no_controle_de_fora",
                uniq=_endereco_mascarado(target_uniq) or "?",
                numero=numero,
            )
    except Exception as exc:
        logger.debug("luz_do_jogo_no_controle_de_fora_falhou", err=str(exc))


def _esquecer_o_numero_e_a_luz_de_fora(daemon: Any, target_uniq: str | None) -> None:
    """O fim da sessão do pad zera a marca do número e devolve as luzes do controle de fora."""
    _esquecer_o_numero_do_jogo(daemon, target_uniq)
    if target_uniq is None:
        return
    luzes = getattr(daemon, _ATRIBUTO_DA_LUZ_DE_FORA, None)
    luz = luzes.pop(target_uniq, None) if isinstance(luzes, dict) else None
    if luz is None or luz.numero is None:
        return
    try:
        from hefesto_dualsense4unix.core import external_leds

        external_leds.devolver_as_luzes(luz.retrato)
    except Exception as exc:
        logger.debug("luz_do_controle_de_fora_nao_voltou", err=str(exc))


__all__ = [
    "DESFECHOS_EMULACAO_ATIVA",
    "EMU_APLICADO",
    "EMU_BLOQUEADO_POR_JOGO",
    "EMU_DESLIGADO",
    "EMU_FALHOU",
    "EMU_JA_ESTAVA",
    "EMU_RECUSADO_STEAM_INPUT",
    "LAUNCH_RECONCILE_INTERVAL_SEC",
    "ORIGENS_GESTO_DO_USUARIO",
    "ORIGENS_QUE_PASSAM_COM_O_JOGO",
    "REBACKEND_COOLDOWN_SEC",
    "PonteDosAcionadores",
    "andar_os_acionadores",
    "anotar_rumble_no_vpad",
    "aplicar_o_toque",
    "apply_game_lightbar",
    "apply_game_mic",
    "apply_game_player_leds",
    "apply_game_rumble",
    "apply_game_trigger",
    "com_os_acionadores",
    "com_os_apoios",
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
    "sem_o_eixo_do_gesto",
    "sem_o_gesto_do_ps",
    "soltar_o_cursor_do_toque",
    "soltar_o_que_o_controle_segurava",
    "somar_os_apoios_no_snapshot",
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
    """O pad do P1 é de um controle de fora: o estado vazio do posto não vai a ele."""
    from hefesto_dualsense4unix.daemon.subsystems.coop import o_p1_e_do_de_fora

    return o_p1_e_do_de_fora(daemon)
