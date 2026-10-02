"""Ciclo de vida do daemon: orquestrador slim (ADR-015).

O daemon é composto por:
  - 1 IController (real ou fake) conectado ao dispositivo.
  - 1 EventBus global.
  - 1 StateStore global.
  - Tasks async: poll_loop e subsystems opcionais.

Daemon.run() orquestra connect → subsystems → run_until_stopped → shutdown.
Toda lógica interna foi extraída para src/hefesto_dualsense4unix/daemon/subsystems/.

Backcompat (REFACTOR-LIFECYCLE-01): todos os nomes públicos que existiam antes
do refactor são reexportados aqui para que imports externos continuem funcionando
sem alteração.
"""
from __future__ import annotations

import asyncio
import contextlib
import inspect
import os
import signal
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Final, Literal, cast, get_args

from hefesto_dualsense4unix.core.controller import ControllerState, IController
from hefesto_dualsense4unix.core.ds_output_report import (
    SAIDA_L_FONE_R_ALTO_FALANTE,
    SAIDA_SO_NO_ALTO_FALANTE,
)
from hefesto_dualsense4unix.core.events import EventBus, EventTopic
from hefesto_dualsense4unix.daemon.battery_journal import (
    INTERVALO_SONDA_S,
    diario_da_bateria,
    registrar_queda_da_bateria,
)
from hefesto_dualsense4unix.daemon.protocols import GravaOModo, PortaQueGrava
from hefesto_dualsense4unix.daemon.state_store import StateStore

#: VERDADE-01: o vocabulário de desfecho da emulação (`EMU_*`) e a origem
#: aceita moram no subsystem que os produz — aqui só se importa o que as
#: assinaturas deste módulo precisam nomear. `subsystems.gamepad` não importa
#: nada deste módulo em tempo de execução (só sob `TYPE_CHECKING`), então o
#: import direto não fecha ciclo.
from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
    EMU_BLOQUEADO_POR_JOGO,
    OrigemEmulacao,
    reconciliar_as_mascaras,
)

# ---------------------------------------------------------------------------
# Reexportações de backcompat — NÃO remover (testes importam diretamente).
# ---------------------------------------------------------------------------
from hefesto_dualsense4unix.daemon.subsystems.poll import (
    BATTERY_DEBOUNCE_SEC,
    BATTERY_DELTA_THRESHOLD_PCT,
    BATTERY_MIN_INTERVAL_SEC,
    BatteryDebouncer,
)
from hefesto_dualsense4unix.daemon.subsystems.rumble import (
    AUTO_DEBOUNCE_SEC,
    RUMBLE_POLICY_MULT,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.maquina import MaquinaConfig

logger = get_logger(__name__)

DEFAULT_POLL_HZ = 60

#: Período de assentamento (settling/grace) pós-conexão em segundos
#: (BUG-DAEMON-CONNECT-GHOST-INPUT-01). Enquanto ativo, o poll loop continua
#: lendo estado/bateria e publicando STATE_UPDATE, mas NÃO despacha
#: teclado/mouse/hotkey nem publica BUTTON_DOWN/UP. Cobre a janela em que o
#: HID-raw ainda está cru (ex.: micBtn fantasma) e o snapshot evdev ainda
#: popula após o plug — barrando o mute fantasma e os "comandos aleatórios"
#: na origem. ~0.3s é compromisso entre cobrir o settling do firmware e a
#: latência percebida até o input ficar responsivo.
INPUT_GRACE_SEC: float = 0.3

#: FEAT-DSX-EVDEV-WATCHDOG-01: intervalo entre checagens de "node de evdev
#: obsoleto" no poll loop. Cada checagem escaneia /dev/input, então não roda
#: todo tick; 2s é folgado o bastante para não pesar e rápido para recuperar o
#: controle logo após uma re-enumeração (storm -71 / replug).
EVDEV_WATCHDOG_SEC: float = 2.0

#: GRAB-DOBRADO-01: intervalo entre retomadas do `EVIOCGRAB` do primário quando
#: ele está `failed`. Mesmo ritmo do `coop.sync` — que é quem já dava esse
#: retry aos jogadores SECUNDÁRIOS e nunca ao P1 —, e pela mesma razão: dois
#: segundos de input dobrado é o que o co-op já aceitava como teto, e o custo
#: por tick sem falha é uma comparação de float mais uma de string.
GRAB_RECONCILE_SEC: float = 2.0

#: HANG-01 (Sprint 2026-07-19): teto de espera do tick de LED dos externos
#: (`ExternalLedSync.tick`, executado no pool DEDICADO `hefesto-ext`, ver
#: `_external_executor`). Medido ao vivo (16:08:56, PID 2835): uma
#: "debandada" (mass-unplug) faz `discover_external_gamepads` abrir/fechar
#: TODOS os nodes de /dev/input em rajada, e um wedge de GIL do CPython sob
#: esse churn de threads pode nunca devolver o controle a Python — sem
#: timeout, o poll loop ficava suspenso PARA SEMPRE em
#: `await self._run_blocking(sync.tick)` (zero read_state, zero logs, zero
#: watchdog). A THREAD presa NÃO é recuperável (é um wedge de baixo nível, não
#: uma trava lógica nossa) — o trade-off aceito é vazar o(s) worker(s) do
#: pool `hefesto-ext`.
#: CORREÇÃO PÓS-AUDITORIA (20/07): a 1ª versão deste fix rodava `sync.tick`
#: no MESMO `self._executor` ("hefesto-hid", 2 workers) do qual `read_state`
#: (SEM wait_for), `_gather_game_signal_inputs` e o watchdog evdev também
#: dependem — 2 timeouts consecutivos (o guard de reentrância permite um 2º
#: agendamento porque a task asyncio já retorna "done" ao capturar o
#: TimeoutError, mesmo com a thread ainda presa) vazavam os 2 workers do
#: MESMO pool que o poll loop usa pra ler o controle — reproduzindo o hang
#: original, só que adiado por ~2x este timeout em vez de instantâneo. Agora
#: `sync.tick` roda em `self._external_executor`, um pool PRÓPRIO e ISOLADO —
#: o pior caso vaza só ali, nunca no pool de que `read_state` depende. 10s é
#: folgado para uma enumeração normal (10-40ms) e curto o bastante para o
#: daemon nunca parecer morto por mais que isso.
EXTERNAL_TICK_TIMEOUT_SEC: float = 10.0

#: HANG-01: timeouts CONSECUTIVOS do tick de externos a partir dos quais o
#: daemon PARA de agendar `discover` (inventário congela; `external_led` para
#: de atualizar) até o próximo `input_dir_change` do `InputDirWatch` — evita
#: empilhar uma task nova a cada ~2s em cima de um pool cujo(s) worker(s) já
#: podem estar presos (dobrar/triplicar o vazamento em vez de conter em 1).
EXTERNAL_TICK_MAX_TIMEOUTS: int = 2


# ---------------------------------------------------------------------------
# DaemonConfig
# ---------------------------------------------------------------------------

#: FEAT-RUMBLE-POLICY-PROFILE-01: políticas válidas de intensidade de rumble.
#: Fonte única para `DaemonConfig.rumble_policy` e para a validação defensiva
#: em `Daemon.apply_profile_rumble_policy` (o schema de perfil replica o
#: Literal para não importar o daemon — sem ciclo de import).
RumblePolicy = Literal["economia", "balanceado", "max", "auto", "custom"]
RUMBLE_POLICIES: tuple[str, ...] = get_args(RumblePolicy)


# ---------------------------------------------------------------------------
# O CAMINHO — MODO-DE-CONEXAO-01, 13/09/2026
# ---------------------------------------------------------------------------
# Funções de MÓDULO, e não métodos, de propósito: `apply_profile_mode` e
# `_modo_seria_destrutivo` são exercidos por réguas que os chamam sobre daemons
# dublados (`lifecycle.Daemon.apply_profile_mode(dublê, …)`), e um método novo
# no `self` quebraria cada um desses dublês por um detalhe de leitura.
def _caminho_da_secao(mode: Any) -> str | None:
    """O caminho que a seção `mode` de um perfil pede, ou ``None`` = sem opinião."""
    from hefesto_dualsense4unix.integrations.virtual_pad import normalizar_caminho

    return normalizar_caminho(getattr(mode, "caminho", None))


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
    """O modo da sessão para um restart que não escolhe modo, e o nome dele.

    O-MODO-XBOX-NAO-E-QUEDA-02 (28/09/2026): fachada de
    `gamepad.nomear_o_restart`, o dono único. Função de módulo pela razão das
    vizinhas: as réguas exercem os métodos sobre daemons dublados.
    """
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import nomear_o_restart

    return nomear_o_restart(daemon, motivo)


def _velocidades_ou_as_da_sessao(
    speed: int | None, scroll: int | None
) -> tuple[int | None, int | None]:
    """``(speed, scroll_speed)`` do perfil; o que faltar sai do computador, e depois da sessão.

    O-MOUSE-SEGUE-A-NAVEGACAO-01 (29/09/2026): o recuo que o arranjo e a
    ativação de um perfil de Navegação sem a seção `mouse` fazem, com UM dono.
    A flag é a preferência da máquina (`utils.session.load_mouse_preference`);
    nunca um default digitado aqui.
    """
    from hefesto_dualsense4unix.utils.session import load_mouse_preference

    if speed is None or scroll is None:
        # O COMPUTADOR ANTES DA SESSÃO (O-QUE-E-DO-COMPUTADOR-NAO-MUDA-COM-O-JOGO-01):
        # a velocidade dela é do computador, e a flag volta a ser só a memória
        # da sessão, para quem nunca escolheu.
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


def _o_perfil_diz_navegacao(profile: Any) -> bool:
    """O perfil tem a seção `mode` com ``kind == "desktop"``? Nunca levanta.

    O-MOUSE-SEGUE-A-NAVEGACAO-01 (29/09/2026): é o perfil que tem autoridade
    sobre o liga/desliga do mouse na ativação (`Daemon.apply_profile_mouse`) e
    que liga o mouse mesmo sem a seção `mouse` (`ProfileManager.apply_emulation`).
    """
    return getattr(getattr(profile, "mode", None), "kind", None) == "desktop"


def _o_modo_do_perfil_do_boot(
    store: Any = None, *, appid_em_cena: int | None = None,
) -> tuple[str | None, str | None, str | None]:
    """``(caminho, máscara, nome)`` do perfil que o boot restaura, ou vazios.

    O-MODO-XBOX-NAO-E-QUEDA-02, item 3. Só a seção `mode` de `kind="gamepad"`
    opina (é o ramo do `apply_profile_mode` que liga o pad); `native`/`desktop`
    continuam com os flags do boot (BUG-BOOT-RESTORE-FLIPS-EMULATION-01).
    `appid_em_cena`: o jogo aberto na hora do boot (A-TRAVA-DO-JOGO-ABERTO-TEM-
    UM-DONO-01), a mesma pergunta do restauro. Nunca levanta.
    """
    from hefesto_dualsense4unix.daemon.connection import perfil_que_o_boot_restaura
    from hefesto_dualsense4unix.integrations.uinput_gamepad import resolver_flavor

    try:
        perfil = perfil_que_o_boot_restaura(store, appid_em_cena=appid_em_cena)
    except Exception:
        return None, None, None
    if perfil is None:
        return None, None, None
    nome = getattr(perfil, "name", None)
    mode = getattr(perfil, "mode", None)
    if getattr(mode, "kind", None) != "gamepad":
        return None, None, nome
    bruta = getattr(mode, "gamepad_flavor", None)
    mascara = resolver_flavor(bruta) if bruta else None
    return _caminho_da_secao(mode), mascara, nome


def _o_appid_da_evidencia(inputs: dict[str, Any]) -> int | None:
    """O appid do jogo pela evidência do sinal: o marcador vivo, ou o processo.

    A mesma conta da evidência 3 e da 4 do `game_signal.classify`
    (`launch_env.wrapper_game_running`, e o `appid_de_jogo_vivo` da varredura
    canônica). Pura e sem I/O: as entradas são as que o
    `Daemon._gather_game_signal_inputs` já leu. Nunca levanta.
    """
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


def _soltar_o_pad_do_lancamento(daemon: Any) -> None:
    """O jogo devolveu a autoridade: a trava do lançamento acaba aqui.

    A-TRAVA-DO-JOGO-ABERTO-TEM-UM-DONO-01 (01/10/2026). A trava do lançamento
    (`launch_env._travar_o_pad_que_o_jogo_vai_abrir`) segura o pad do `exec`
    até a janela dizer `game`, e só o lançamento seguinte a soltava: depois de
    o jogo fechar, toda troca automática do pad (a volta à escolha dela, a
    reconciliação das máscaras, o co-op que converge) seguia recusada até o
    próximo jogo. Com o jogo de volta à mesa do daemon, não há aparelho que o
    jogo tenha aberto para proteger.
    """
    travado = getattr(daemon, "_pad_travado_pelo_lancamento", None)
    if travado is None:
        return
    with contextlib.suppress(Exception):
        daemon._pad_travado_pelo_lancamento = None
    logger.info("pad_do_lancamento_destravado", motivo="o_jogo_devolveu_a_autoridade",
                appid=travado[0] if isinstance(travado, tuple) and travado else None)


def _mascara_da_maquina() -> str:
    """A máscara que ELA escolheu para a máquina, ou a de fábrica da sessão.

    A-MASCARA-SEGUE-O-ESTADO-01 (25/09/2026). É o que o jogo sem opinião de
    máscara veste. O flag só é escrito por gesto dela que diz a máscara (ponto
    2 da MASCARA-CONTAGIO-01), então é a escolha dela e nunca a de um jogo.
    Sem flag, vale o `DaemonConfig.gamepad_flavor` (`dualsense`), e não o
    `normalize_flavor(None)`: o `DEFAULT_FLAVOR` daquele módulo é o `xbox`
    legado, e foi medindo que isso apareceu. Lido do disco a cada ativação,
    para um gesto novo dela valer no perfil seguinte sem reiniciar nada.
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
    """A preferência dela, no disco, é o pad virtual LIGADO? Nunca levanta.

    O-MODO-SE-GRAVA-ONDE-ELE-MUDA-01 (01/10/2026). É a base para onde volta o
    modo que um perfil ligou, quando o perfil seguinte não tem `mode`: só o
    `True` do `gamepad_emulation.flag` (o gesto dela) segura o pad. O
    desligado de propósito e o «nunca decidiu» seguem o caminho de antes.
    """
    from hefesto_dualsense4unix.utils.session import load_gamepad_preference

    try:
        ligado, _flavor = load_gamepad_preference()
    except Exception:
        return False
    return ligado is True


def _o_ramo_do_pad(
    daemon: Any, mode: Any | None, *, profile: Any | None, origin: str
) -> str:
    """O pad de pé no caminho e na máscara da seção — `None` é a da máquina.

    O ramo `kind="gamepad"` do `Daemon.apply_profile_mode`, e também a volta
    à base quando um perfil sem `mode` sucede um que ligou o pad com a
    preferência dela de pé (O-MODO-SE-GRAVA-ONDE-ELE-MUDA-01, 01/10/2026).
    Quem chama já passou pela trava de gesto manual. Não mexe na posse
    (`_mode_from_profile`): quem decide isso é o chamador.
    """
    if daemon._native_mode:
        # Sem reapply: o perfil ATUAL acabou de aplicar triggers/LEDs;
        # re-aplicar o last_profile/stash desfaria a ativação corrente.
        daemon.set_native_mode(False, reapply=False, origin="profile")
    gamepad_on = (
        daemon.config.gamepad_emulation_enabled
        and daemon._gamepad_device is not None
    )
    flavor = getattr(mode, "gamepad_flavor", None)
    # A-MASCARA-SEGUE-O-ESTADO-01 (25/09/2026): `None` é "sem opinião de
    # máscara", e sem opinião a máscara do jogo é a da MÁQUINA (a escolha
    # dela, `_mascara_da_maquina`), nunca a que o jogo anterior deixou na
    # sessão. Até aqui o `None` não pedia nada e o `xbox` do Future
    # Knight seguia vestido no FICTICIO03, sem giroscópio.
    flavor_do_jogo = flavor if flavor is not None else _mascara_da_maquina()
    flavor_atual = getattr(daemon._gamepad_device, "flavor", None)
    # MODO-DE-CONEXAO-01 (13/09/2026): a seção `mode` também diz o
    # CAMINHO, e ele é pedido pela mesma porta da máscara. `None` é "sem
    # opinião": o de fábrica (CAMINHO-CONTAGIO-01), e nunca o do perfil
    # anterior; a escolha global dela fica (só o gesto dela a grava).
    caminho = _caminho_da_secao(mode)
    adiada_por_jogo = False
    if (
        not gamepad_on
        or flavor_do_jogo != _mascara_da_sessao(daemon)
        or _o_p1_vestiria(daemon, flavor_do_jogo) != flavor_atual
        or (caminho is not None and caminho != _caminho_vivo(daemon))
        # O dono ainda com o caminho de OUTRO perfil (conferência da
        # O-MODO-XBOX-NAO-E-QUEDA-02): o start sem opinião o limpa, e só
        # recria o pad se o canal mudar.
        or (caminho is None and getattr(daemon.config, "gamepad_caminho", None))
    ):
        adiada_por_jogo = daemon._pedir_mascara_do_perfil(
            flavor_do_jogo,
            profile=profile,
            origin=origin,
            **({"caminho": caminho} if caminho is not None else {}),
        )
    else:
        # Este perfil não pede troca nenhuma (a máscara vigente já é a
        # dele). Isso NÃO encerra por si a divergência de OUTRO perfil:
        # no journal de 19/08 duas janelas se revezavam, e quem pedia a
        # máscara vigente apagaria o latch a tempo de a outra reabrir o
        # mesmo pedido recusado na volta seguinte.
        daemon._reavaliar_mascara_adiada(flavor_atual)
    return ADIADO_JOGO_ABERTO if adiada_por_jogo else APLICADO


def _mascara_da_sessao(daemon: Any) -> str:
    """A máscara do jogo que a sessão vale agora (a que os sem cartão herdam)."""
    from hefesto_dualsense4unix.integrations.uinput_gamepad import resolver_flavor

    vale = getattr(getattr(daemon, "config", None), "gamepad_flavor", None)
    return (resolver_flavor(vale) if vale else None) or DaemonConfig.gamepad_flavor


def _o_p1_vestiria(daemon: Any, flavor_do_jogo: str) -> str:
    """A máscara que o boneco do P1 vestiria com `flavor_do_jogo`, cartão incluído."""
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


@dataclass
class DaemonConfig:
    poll_hz: int = DEFAULT_POLL_HZ
    auto_reconnect: bool = True
    reconnect_backoff_sec: float = 2.0
    ipc_enabled: bool = True
    udp_enabled: bool = True
    udp_host: str = "127.0.0.1"
    udp_port: int = 6969
    autoswitch_enabled: bool = True
    # FEAT-MOUSE-01
    mouse_emulation_enabled: bool = False
    mouse_speed: int = 6
    mouse_scroll_speed: int = 1
    # FEAT-DSX-GAMEPAD-FLAVOR-01 — gamepad virtual integrado ao daemon (1 leitor
    # → fan-out, sem o conflito de 2 leitores do `emulate xbox360` avulso).
    # Mutuamente exclusivo com mouse_emulation: ligar o gamepad desliga o mouse
    # (jogar = controle vai pro jogo, não pro cursor). flavor: ds|xbox|nintendo.
    gamepad_emulation_enabled: bool = False
    # HARMONIA-MASK-01 (22/07, decisão da mantenedora): default dualsense — o
    # vpad é DualSense Edge por arquitetura (UHID-04) e a máscara dualsense
    # foi validada em jogo real (Ficticio07/Mad King/Ficticio03). Este default só
    # governa instalação nova/flag ausente: `gamepad_emulation.flag` persiste
    # a escolha da usuária e vence sempre (load_gamepad_emulation, abaixo).
    # (Histórico: era "xbox" desde SPRINT-GAME-RUMBLE-01, de antes da máscara
    # dualsense vibrar — superado pela validação da Onda Harmonia.)
    gamepad_flavor: str = "dualsense"
    # MODO-DE-CONEXAO-01 (13/09/2026) — O CAMINHO, ao lado da máscara e separado
    # dela: `"dualsense"` (o canal próprio do DualSense, vpad uhid) ou `"xbox"`
    # (o canal comum, vpad uinput). `None` = ninguém escolheu, e o caminho sai da
    # máscara como saía antes (`virtual_pad.caminho_resolvido`). Quem escreve é
    # `gamepad._guardar_o_caminho`, depois de o aparelho alcançar o pedido.
    #
    # O-CAMINHO-NAO-VAZA-01 (17/09/2026) — ESTE É O CANAL VIVO, o que o vpad do
    # P1 está VESTINDO. Quem lê (tela, `launch_env`, `hotkey._ponte_viva`, o
    # co-op) quer o de pé, e por isso ele acompanha TODO start. Ele NÃO é
    # herança: um jogo sem opinião que o lesse pegaria o canal do jogo anterior.
    gamepad_caminho: str | None = None
    # A ESCOLHA DELA, e ela vale em todo jogo: só o gesto MANUAL escreve aqui, e
    # é a única herança de um start sem opinião (`gamepad.py`, o `caminho_pedido`).
    # O boot a relê de `gamepad_caminho.flag`. Perfil, autoswitch, hotplug e o
    # restore do boot nunca a tocam — era isso que fazia o `"xbox"` de UM jogo
    # virar lei sobre os que não opinam.
    gamepad_caminho_global: str | None = None
    # FEAT-DSX-COOP-LOCAL-01 — co-op local: cada controle físico vira um jogador
    # (P1, P2, …) com seu próprio gamepad virtual, em vez do modo "N controles, 1
    # player" (broadcast). Só tem efeito com a emulação de gamepad ligada + 2+
    # controles.
    #
    # COOP-SEM-INTERRUPTOR-01 (06/08/2026) — NOTA DATADA. O default era `False`,
    # e o motivo escrito aqui era *"preserva o uso de reserva/troca de
    # controle"*. Esse motivo CADUCOU POR DECISÃO DELA, tomada mais de uma vez:
    # *"todos e tudo no Hefesto tem que tá com o permitir co-op ligado (…) se eu
    # conecto 4 controles no PC eu espero, com 4 pessoas jogando, que cada um
    # controle o próprio personagem. Ninguém esperaria controlar o mesmo
    # personagem com cada controle."* Quem quer um controle de reserva o deixa
    # DESCONECTADO — não precisa de flag para isso, e a flag custava um co-op
    # que não subia sozinho na máquina de quem nunca ouviu falar dela.
    #
    # Este dataclass é o ÚNICO piso desde 06/08: o boot deixou de reler o
    # opt-out (`utils/session.load_coop_enabled` virou lápide) justamente para
    # que arrancar este `True` REPROVE — antes, `run()` forçava `True` logo
    # adiante e um teste de boot passava com a cura arrancada.
    coop_enabled: bool = True
    # FEAT-KEYBOARD-EMULATOR-01 — emula teclado virtual a partir de botões
    # do DualSense.
    #
    # EMULACAO-NO-JOGO-01 (29/07): o campo deixou de ser config MORTA. Até aqui
    # nada o desligava — sem gate de criação no subsystem, sem flag em disco,
    # sem IPC — e o R1 (Alt+Tab no mapa default) trocava de aplicativo dentro da
    # partida dela; 9 de 9 pressionamentos medidos no journal caíram dentro de
    # `steam_input_vpad_suspenso`. Agora: `subsystems/keyboard.py` recusa criar o
    # device com o campo False (molde de `subsystems/mouse.py`),
    # `keyboard_emulation.flag` persiste a escolha dela (lida no boot, abaixo em
    # `run`) e `keyboard.emulation.set` alterna em runtime.
    #
    # O default fica True DE PROPÓSITO (decisão registrada na sprint): desligar o
    # teclado desliga também o teclado virtual do sistema em L3/R3 e as três
    # regiões do touchpad (`core/keyboard_mappings.py`) — quem usa o controle
    # como teclado de acessibilidade perderia tudo isso num upgrade silencioso.
    # A cura do sintoma dela não depende deste default: ela vem do gate de
    # despacho por "jogo com autoridade" (ver `_jogo_no_controle_do_desktop`).
    keyboard_emulation_enabled: bool = True
    # FEAT-HOTKEY-STEAM-01
    ps_button_action: Literal["steam", "none", "custom"] = "steam"
    ps_button_command: list[str] = field(default_factory=list)
    # FEAT-EMULATION-GAMEMODE-LONGPRESS-01 — ms de hold do PS para alternar o
    # modo-jogo (supressão da emulação mouse/teclado). 0 = desliga o gesto (PS
    # então só faz a ação solo, ex. abrir Steam). Default 0: o modo jogo é só
    # pelo combo PS+Options; o long-press de 1000ms causava toggle ACIDENTAL
    # quando o toque de "abrir Steam" passava de ~1s.
    ps_long_press_ms: int = 0
    # BUG-RUMBLE-APPLY-IGNORED-01
    rumble_active: tuple[int, int] | None = None
    #: MESA-CHEIA-05 (E0) — o DONO do par acima: o MAC do controle em que ele
    #: foi fixado, ou None para "a mesa inteira" (o alvo era "Todos", ou o
    #: alvo não tem MAC estável).
    #:
    #: **Por que o par não bastava.** `rumble_active` é um valor só para o
    #: daemon inteiro e o destino dele era o `_output_target_key` do backend —
    #: um ponteiro MUTÁVEL. Ela fixava 160/220 no Controle 2, trocava o seletor
    #: para o 3 por outro motivo qualquer e, 200 ms depois, o `reassert_rumble`
    #: marretava o Controle 3 com o valor do 2: o par fixado MIGRAVA de dono
    #: por um gesto que não fala de vibração.
    #:
    #: Guardar o endereço junto do valor é o que faz o reassert reescrever
    #: NAQUELE controle (via `set_rumble_for`, a rota por MAC que já existia e
    #: só o co-op e o force-feedback usavam). Isto NÃO é a D-4: a intensidade
    #: continua sendo uma só para a máquina — o que deixa de acontecer é a
    #: migração de dono.
    rumble_active_uniq: str | None = None
    #: QUANDO ALGUÉM DISSE "AINDA ESTOU SEGURANDO" — A-TELA-QUE-TRAVA-02,
    #: 15/09/2026. `monotonic` do último `rumble.set`/`rumble.stop`, ou `None`.
    #:
    #: Passado `subsystems/rumble.TETO_DO_RUMBLE_FIXADO_S` sem um carimbo novo, o
    #: `reassert_rumble` devolve os motores ao JOGO. É a rede para a janela que
    #: MORRE com o "Testar" ligado — até 15/09 isso deixava o jogo sem vibração
    #: até ela reabrir a aba Vibração e clicar em "Parar", e nada na tela dizia
    #: por quê, porque a tela já não estava lá.
    #:
    #: Quem rebate é `interface/pacotes/a05_vibracao._bater_o_coracao_do_teste`,
    #: a cada 1 s enquanto a janela vive. A ordem dela: *"o testar e parar é
    #: sobre o teste naquele momento isso nao interfere in game"*  (noqa-acento: dela)
    rumble_active_em: float | None = None
    #: MESA-CHEIA-05 (E0, terceira rodada) — o controle que está vibrando POR
    #: NOSSA CONTA neste instante, ou None quando nenhum está.
    #:
    #: **Por que o dono não bastava.** Guardar o endereço fez o par parar de
    #: migrar — mas a mudança de dono passou a ABANDONAR quem vibrava. Medido
    #: em 14/08 contra `git archive HEAD`, com os quatro controles: ela fixa
    #: 160/220 no Controle 2, move o seletor para o 3 e clica «Parar» (ou
    #: aplica outro par). Nos dois mundos os zeros vão para o 3 e o 2 continua
    #: em 220/160 — mas no HEAD o reassert seguia o seletor, e **voltar o
    #: seletor ao 2 o silenciava**; com o dono congelado, voltar o seletor
    #: deixou de significar coisa alguma e o 2 vibra para sempre.
    #:
    #: Este campo é a rota de volta: o `reassert_rumble` compara quem vibra
    #: com o dono de agora e, quando o par troca de controle, **zera o
    #: abandonado antes de escrever no novo**. A §5 da sprint, pelo nome: *"a
    #: volta ao neutro vale tanto quanto a ida"*.
    #:
    #: Transitório como o par: não é lido nem escrito em disco, e vale só
    #: enquanto o daemon vive.
    rumble_dono_vibrando: str | None = None
    # FEAT-RUMBLE-POLICY-01
    rumble_policy: RumblePolicy = "balanceado"
    rumble_policy_custom_mult: float = 0.7
    # CONFIG-05 (22/08/2026) — o teto de ORÇAMENTO da mesa, que
    # `core.rumble._effective_mult` aplica por `min()` sobre os campos acima.
    #
    # É uma FONTE (chamável), não uma cópia da chave, e a diferença é o gesto
    # do "Aplicar": o `machine.declare` relê o `maquina.json` e REBINDA
    # `daemon._maquina` (`ipc_handlers.py:7694`), então uma cópia tirada no boot
    # ficaria velha no instante exato em que ela acabou de escolher — e o teto
    # novo só valeria no próximo início do Hefesto. Com a fonte, o próximo
    # cálculo de vibração já lê a declaração nova, sem tique nem invalidação.
    #
    # `None` = ninguém fiou a fonte (dublê de teste, daemon construído à mão),
    # e o cálculo entende isso como "nenhum teto" — nunca como teto de 100 %.
    # Quem fia é `run()`, ao lado da leitura do `maquina.json`.
    orcamento_da_mesa: Callable[[], str | None] | None = None
    # FEAT-HOTKEY-MIC-01, reescrito por MIC-DA-MESA-ELEICAO-01 (01/09/2026).
    #
    # O NOME FICOU, o SIGNIFICADO MUDOU, e o significado velho era este:
    # "o botão de mic alterna o MUTE do microfone padrão do sistema". Decisão
    # dela: *"O botão de silenciar é confuso e mexendo com ambos os canais de
    # áudio é péssimo."*
    #
    # Hoje ligado quer dizer: o botão do microfone é NOSSO, e apertá-lo ELEGE o
    # canal de captura DAQUELE controle como microfone padrão do sistema
    # (`integrations/eleicao_de_microfone.py`), acendendo o LED dele quando a
    # eleição é CONFERIDA. Não muta nada — o mudo do firmware continua sendo do
    # `hid-playstation`, que alterna na borda do botão físico.
    #
    # Desligado, não elegemos e não acendemos.
    #
    # FRASE CORRIGIDA em 02/09/2026 (auditoria). Aqui se lia que, desligado,
    # "o kernel segue dono do mudo E da luz do próprio controle, que é o
    # contrato de fábrica". A segunda metade era FALSA depois da primeira
    # eleição: a posse do `common[8]` é grudenta e só cai por
    # `set_microphone_led(None)`. Medido sobre o `_build_common` desta árvore —
    # depois de uma eleição, `flag1&0x01=1` e `common[8]=1`, e desligar o
    # interruptor não mexia em nenhum dos dois.
    #
    # O caminho é reentrante em runtime (`daemon/ipc_draft_applier.py` escreve
    # este campo sem restart), então a cena é real: ela joga, aperta o mic, e
    # depois carrega um perfil de gravação com `mic.button_toggles_system:
    # false` — a luz ficava congelada no que a última eleição deixou.
    #
    # HOJE A FRASE É VERDADE PORQUE O CÓDIGO A CUMPRE: o applier chama
    # `hotkey.devolver_a_luz_ao_kernel` na transição ligado -> desligado, e aí
    # sim o kernel volta a mandar no mudo E na luz. A porta de emergência
    # (`hefesto-dualsense4unix mic led-release`) continua existindo para quem
    # tomar a posse por outro caminho.
    mic_button_toggles_system: bool = True
    # BT-MIC-REGISTRY-01 + QUATRO-MICROFONES-01 (22/08/2026) — ponte de
    # microfone por Bluetooth (Opus tunelado em HID), POR CONTROLE. OPT-IN por
    # privacidade: ver o cabeçalho de `daemon/subsystems/bt_mic.py`, que também
    # explica por que aqui havia um `bool` e por que ele não sustentava a mesa
    # de quatro que ela pediu.
    #
    # É uma FONTE (chamável) pela mesma razão do `orcamento_da_mesa` logo acima:
    # o `machine.declare` REBINDA `daemon._maquina` no "Aplicar", e uma cópia
    # tirada no boot ficaria velha no instante em que ela acabou de escolher.
    # `None` = ninguém fiou a fonte (dublê de teste, daemon à mão), e isso vale
    # como "nenhum microfone pedido" — nunca como "todos".
    #
    # `HEFESTO_DUALSENSE4UNIX_BT_MIC=1` continua valendo, e vale para TODOS os
    # controles: é o caminho à mão, e quem o exporta pede a mesa inteira.
    bt_mic_uniqs: Callable[[], frozenset[str]] | None = None
    #: Os `uniq` que ela DESLIGOU — a única coisa que tira um microfone do ar
    #: depois da inversão de 18/09/2026 (ordem dela: *"todos os controles tem
    #: que nascer com tudo mic, giroscopio e afins"*). Chamável pela MESMA razão
    #: da irmã acima: o `machine.declare` rebinda `daemon._maquina` no "Aplicar",
    #: e uma cópia tirada no boot ficaria velha no instante da escolha.
    bt_mic_recusados: Callable[[], frozenset[str]] | None = None
    # FEAT-METRICS-01
    metrics_enabled: bool = False
    metrics_port: int = 9090
    # FEAT-PLUGIN-01 — opt-in: código de usuário arbitrário, desativado por padrão.
    plugins_enabled: bool = False


# ---------------------------------------------------------------------------
# R-03 — resultado de cada seção de perfil e pendência de modo
# ---------------------------------------------------------------------------

#: R-03 (auditoria 23/07): vocabulário ÚNICO devolvido pelos appliers de perfil
#: (`apply_profile_mouse`, `apply_profile_suppression`, `apply_profile_mode`,
#: `apply_profile_rumble_policy`). Até aqui todos devolviam `None` e engoliam a
#: seção em silêncio quando o lock de gesto manual estava ativo — a ativação era
#: commitada, o IPC respondia sucesso e NADA reaplicava depois. O retorno é o
#: canal por onde `ProfileManager.activate` monta o relatório e o
#: `profile.switch` conta a verdade para a GUI.
#:
#:   - ``"aplicado"``            — a seção foi honrada (inclusive o no-op
#:                                 idempotente: o estado pedido já valia);
#:   - ``"adiado_lock_manual"``  — o lock de gesto manual (30 s) barrou AGORA;
#:                                 só a seção `mode` agenda pendência de retry;
#:   - ``"ignorado_catch_all"``  — R-02: catch-all não tem autoridade para
#:                                 reverter (ausência de regra ≠ ordem);
#:   - ``"ignorado_janela_de_jogo"`` — R-02: reverter modo/supressão com jogo em
#:                                 foco é absurdo, seja qual for o perfil;
#:   - ``"falhou"``              — o applier levantou (o manager carimba).
APLICADO = "aplicado"
ADIADO_LOCK_MANUAL = "adiado_lock_manual"
IGNORADO_CATCH_ALL = "ignorado_catch_all"
IGNORADO_JANELA_DE_JOGO = "ignorado_janela_de_jogo"


def _a_mascara_dela_sem_o_vazamento(do_disco: object) -> str | None:
    """A máscara dela lida do disco, com o `xbox` do vazamento devolvido.

    MASCARA-CONTAGIO-01, ponto 3, 21/09/2026 — **irmã exata de
    :func:`_a_escolha_dela_sem_o_vazamento`, logo abaixo**, no outro eixo. A
    ordem dela de 19/09 nomeava os dois: *"sim tudo dualsense, tudo ligado
    mascara dualsense por default mas esse vazamento me preocupa"*.
    <!-- noqa-acento: citação literal dela -->

    O `gamepad_emulation.flag` da máquina dela diz `xbox` — e não por escolha
    dela para todos os jogos. Os pontos 1 e 2 desta sprint fecharam as DUAS
    portas que o escreviam sem pedido: o perfil do Future Knight promovendo a
    máscara dele a padrão da máquina, e o chip «Sony DualSense» re-carimbando o
    valor da memória a cada clique. O arquivo ficou com um valor que ninguém
    pediu, e todo controle sem entrada no registro nasce dele.

    **SÓ O VALOR QUE O VAZAMENTO ESCREVE É DEVOLVIDO**, e a assimetria é a
    mesma da irmã: `xbox` é a única máscara que as duas portas carimbavam sem
    ela pedir, e é a que tira giroscópio, acelerômetro e touchpad do jogo. Um
    `dualsense` no arquivo não precisa de conserto — já é o default.

    **E NENHUMA TELA ESCREVE `xbox` AQUI, medido em 21/09.** O chip de modo da
    aba Jogar não manda `flavor` desde MODO-DE-CONEXAO-01 (13/09) e o chip do
    CARTÃO usa `gamepad.mask.set`, que grava no registro por aparelho
    (`controller_masks.json` — os quatro dela em `dualsense`). O único caminho
    intencional é a CLI (`cli/cmd_gamepad.py:76`, com `--flavor`).

    **UMA VEZ, e não a cada boot**, pela marca `MARCA_DA_MASCARA_DEVOLVIDA`
    (O-MODO-XBOX-NAO-E-QUEDA-02, 27/09/2026). Até ali a docstring dizia que a
    volta seguinte lia `dualsense` e não fazia nada, e isso só valia enquanto
    ela não escolhesse Xbox: com a escolha, cada boot a desfazia.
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
    # A origem do `xbox` no arquivo não se mede daqui: o diário diz que foi a
    # migração única, e não uma causa (O-MODO-XBOX-NAO-E-QUEDA-02).
    logger.info(
        "mascara_global_devolvida_ao_default",
        era=lido,
        agora="dualsense",
        origem="desconhecida",
        migracao="única",
    )
    return "dualsense"


def _a_escolha_dela_sem_o_vazamento(
    do_disco: object, origem: str | None = None
) -> str | None:
    """A escolha dela lida do disco, com o `xbox` do vazamento devolvido.

    CAMINHO-CONTAGIO-01, ponto 3 do escopo de 19/09/2026.

    O `gamepad_caminho.flag` da máquina dela diz `xbox` desde 18/09 às 11:18 —
    e não por escolha dela para todos os jogos, mas porque o PS + R3 dentro do
    FICTICIO04 gravava nos dois lugares (o ponto 1 desta sprint fechou a
    porta). O arquivo ficou com um valor que ninguém pediu, e o ponto 2 já fez
    com que ninguém NASÇA dele — mas a tela continua mostrando `xbox` como
    «a escolha dela», que é uma afirmação falsa sobre a pessoa.

    **SÓ O VALOR QUE O VAZAMENTO ESCREVE É DEVOLVIDO**, e a assimetria é de
    propósito: `xbox` é o único caminho que o gesto carimbava globalmente sem
    ela pedir, e é o que desliga giroscópio, acelerômetro e touchpad. Um
    `dualsense` no arquivo não precisa de conserto — ele já é o default —, e
    apagar um valor que ela tenha escolhido de propósito seria atropelar a
    escolha em nome de consertá-la.

    **UMA VEZ, e não a cada boot**, pela marca `MARCA_DO_CAMINHO_DEVOLVIDO`
    (O-MODO-XBOX-NAO-E-QUEDA-02, 27/09/2026). Até ali a docstring dizia que a
    volta seguinte lia `dualsense` e não fazia nada, e isso só valia enquanto
    ela não escolhesse Xbox: com a escolha (o PS + R3 fora do jogo), cada boot
    a desfazia.

    **E SÓ O VALOR SEM ORIGEM** (28/09/2026): o gesto fora do jogo grava
    `origem=gesto_fora_do_jogo` desde esta sprint, e esse `xbox` é a escolha
    dela, nunca o vazamento. O arquivo antigo, só com o caminho, é o legado de
    18/09, e só ele é devolvido.
    """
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

#: SOM-02/E4: a seção não foi escrita porque NÃO HÁ controle para escrever
#: (nenhum handle para o `uniq` pedido, ou nada conectado). Estado próprio, e
#: não `FALHOU`, porque nada quebrou: o controle está fora da mesa. Distinguir
#: importa no relatório que a GUI mostra — "falhou" mandaria procurar defeito
#: onde só falta o cabo.
IGNORADO_SEM_CONTROLE = "ignorado_sem_controle"

#: VERDADE-01 (18/08): a seção `mode` foi honrada em tudo, MENOS na máscara — o
#: gate R-04 recusou recriar o vpad porque há jogo com a autoridade de exibição,
#: e recriá-lo arrancaria o controle da mão dela no meio da partida. O estado é
#: ESTÁVEL, não um retry: a divergência (perfil pede `xbox`, o vivo é
#: `dualsense`) fica registrada em `_mascara_adiada_por_jogo` e ESPERA o jogo
#: devolver a autoridade, em vez de ser pedida de novo a cada volta.
#:
#: Antes disto o applier devolvia `"aplicado"` sobre uma troca RECUSADA — foi
#: essa mentira que encheu o journal de 19/08 (03:0x) com
#: `vpad_recriacao_bloqueada_por_jogo` alternando as duas máscaras enquanto ela
#: jogava FICTICIO04.
ADIADO_JOGO_ABERTO = "adiado_jogo_aberto"


@dataclass
class ModoAdiado:
    """Pendência ÚNICA da seção `mode` adiada pelo lock de gesto manual (R-03).

    Sempre SOBRESCRITA, nunca enfileirada: se dois perfis forem ativados dentro
    da mesma janela de lock, quem vale é o último — enfileirar aplicaria um modo
    que já não corresponde ao perfil ativo.

    A variante "não gravar `_current_profile` no autoswitch para ele tentar de
    novo" foi REJEITADA na consolidação da auditoria: com o poll de 2 Hz ela
    faria `_activate` rodar ~60x em 30 s, reescrevendo gatilhos/LEDs e
    `reset_output_overrides` a cada tick — exatamente o flap que o MISC-08
    removeu. Aqui a ativação é commitada normalmente e só o `mode` fica
    pendente, drenado UMA vez pelo `_poll_loop`.

    Por que SÓ o `mode` tem pendência (e mouse/supressão/política de rumble
    apenas REPORTAM o adiamento): `mode` é o eixo que a usuária sente — máscara
    do vpad e co-op, o que faz o jogo funcionar a 4 — e o único cuja perda dura
    a sessão inteira. Um retry por eixo multiplicaria os caminhos assíncronos
    capazes de mexer no estado do controle sem gesto dela; os outros três voltam
    a ser avaliados na próxima ativação de perfil, que é barata e frequente.

    Campos:
      - `carimbo_manual` — valor de `_emu_manual_ts` na criação. Se o carimbo
        MUDAR, houve gesto manual NOVO (mais recente que o perfil) e a pendência
        é descartada: a última palavra é dela, não do perfil de meia hora atrás.
      - `nao_antes_de` — `carimbo_manual + MANUAL_PROFILE_LOCK_SEC`; antes disso
        o lock ainda protege o gesto dela.
      - `esperando_jogo` — dedupe do log de espera (o dreno roda a ~1 Hz).
    """

    mode: Any
    profile: Any
    profile_name: str | None
    origin: str
    carimbo_manual: float
    nao_antes_de: float
    esperando_jogo: bool = False


#: MODO-01/B3: origem da ativação de modo que veio do SINAL DE JOGO — nenhum
#: perfil mandou, o daemon é que reconheceu o jogo. Vocabulário próprio (e não
#: "autoswitch") porque é isso que aparece no journal e é por ele que se
#: distingue, meses depois, "o perfil do jogo ligou o modo" de "ninguém tinha
#: perfil e o daemon ligou o modo padrão".
ORIGEM_GAME_SIGNAL = "game_signal"

#: MODO-01/B3: dois estados que só o modo jogo PADRÃO produz, no dialeto
#: `IGNORADO_*` do vocabulário acima. Não entram naquele conjunto porque nunca
#: aparecem no relatório de ativação de um perfil — este eixo não tem perfil.
#:
#:   - ``IGNORADO_SEM_JOGO`` — a autoridade de exibição não é `game`. Não é
#:     recusa: é "ainda não" (o sinal leva até ~2 s para virar) ou "não é jogo".
#:   - ``IGNORADO_GESTO_DELA`` — a decisão já é dela e é mais específica que um
#:     default (Modo Nativo manual).
IGNORADO_SEM_JOGO = "ignorado_sem_jogo"
IGNORADO_GESTO_DELA = "ignorado_gesto_dela"

#: OS-LANCADORES-IGUAIS-E-A-LISTA-DE-EXCLUSAO-01, E3 (21/09/2026): a origem do
#: Modo Nativo que a LISTA DE EXCLUSÃO ligou. O jogo em foco está na lista, e
#: ele vê o controle como se o Hefesto não estivesse instalado — que é
#: exatamente o que o Modo Nativo já faz: gatilhos soltos na mesa inteira,
#: vibração do jogo, emulação desligada, o físico exposto ao jogo.
ORIGEM_EXCLUSAO: Final = "exclusão"

#: A chave do stash do Modo Nativo em que a exclusão anota a POSSE. O stash é
#: o JSON que já atravessa um reinício do daemon; sem a anotação, um daemon
#: reiniciado com o jogo excluído aberto leria o modo como gesto dela, e o
#: controle ficaria solto depois de o jogo sair do foco.
STASH_DA_EXCLUSAO = "exclusão"

#: AUTO-01.1: o auto-ligar da emulação não agiu porque não há segundo controle
#: na mesa. Estado próprio (e não `IGNORADO_SEM_JOGO`) porque é o caso NORMAL de
#: quem joga sozinho — nada aconteceu de errado, simplesmente não há co-op a
#: preparar. Ver `Daemon.aplicar_gamepad_para_multiplos_controles`.
IGNORADO_UM_CONTROLE_SO = "ignorado_um_controle_so"

#: EMULACAO-NO-JOGO-01: por que a emulação de DESKTOP (mouse/teclado) está calada
#: mesmo sem o modo jogo ligado. Vocabulário PÚBLICO — sai no journal e no bloco
#: `keyboard_emulation.bloqueio` do `daemon.status`/`daemon.state_full`, e é por
#: ele que a aba Emulação explica à usuária o que está acontecendo.
#:
#:   - ``CALADA_VPAD_SUSPENSO`` — a exceção do Steam Input tirou o vpad de cena
#:     para este jogo (`subsystems/gamepad.steam_input_vpad_suspenso`). O jogo
#:     assumiu o controle: emitir Alt+Tab aqui é o defeito medido de 29/07.
CALADA_VPAD_SUSPENSO = "vpad_suspenso_pelo_steam_input"


@dataclass
class ModoJogoPadrao:
    """O modo jogo que o SINAL DE JOGO ligou, sem perfil nenhum (MODO-01/B3).

    Existe para que soltar o modo ao sair do jogo seja EXATO — desligar só o
    que este daemon ligou, e devolver o eixo de modo a quem era dono antes.
    Sem esta memória a cura viraria a próxima queixa: na máquina dela o gamepad
    virtual já vive LIGADO (flag em disco), e um "reverter" ingênuo o desligaria
    ao fechar o jogo, deixando-a sem controle nenhum no desktop.

    Campos:
      - `ligou_gamepad` — o vpad estava DESLIGADO e fomos nós que o ligamos. Só
        neste caso a saída do jogo o desliga de volta.
      - `dono_anterior` — valor de `_mode_from_profile` antes de nós. Aplicar o
        modo jogo padrão carimba `"gamepad"` nesse campo (é o mesmo applier de
        perfil), e deixá-lo carimbado depois daria a um perfil de desktop
        qualquer a autoridade de reverter um modo que nenhum perfil ligou.
      - `wm_class` — a janela que motivou o pedido; só para o journal.
    """

    ligou_gamepad: bool
    dono_anterior: str | None
    wm_class: str


@dataclass
class ExclusaoViva:
    """O Modo Nativo que a lista de exclusão ligou (E3), e só ele.

    Mesma razão do :class:`ModoJogoPadrao`: soltar ao sair do foco tem de ser
    EXATO. Se o Modo Nativo já estava ligado — por gesto dela ou por perfil —
    a exclusão não o ligou, e ao sair não o desliga (`ligou_nativo`).
    """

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
    """A máscara que o perfil pediu e o gate R-04 recusou (VERDADE-01, 18/08).

    Não é fila de retry — é o oposto dela. Enquanto o jogo tem a autoridade de
    exibição, TODA troca automática de máscara está proibida (recriar o vpad
    arranca o controle da mão dela no meio da partida, medido em 23/07), então
    insistir só produz o laço que encheu o journal de 19/08: pedido recusado,
    retorno mentindo "aplicado", quem chamou tentando de novo na volta seguinte.

    Aqui a divergência vira ESTADO: fica registrada, é dita UMA vez no journal e
    espera. O latch morre na borda em que o jogo devolve a autoridade — aí um
    pedido novo passa pelo gate normalmente — e em qualquer desfecho que não
    seja bloqueio (aplicou, já estava, gesto dela).

    Campos:
      - `flavor` — a máscara PEDIDA (a vigente é a do `_gamepad_device`);
      - `profile_name` — quem pediu, só para o journal;
      - `anunciada` — o aviso já saiu no journal neste episódio.
    """

    flavor: str | None
    profile_name: str | None
    anunciada: bool = False


# ---------------------------------------------------------------------------
# Daemon (orquestrador)
# ---------------------------------------------------------------------------


@dataclass
class Daemon:
    """Orquestrador do daemon. API pública preservada (REFACTOR-LIFECYCLE-01).

    Atributos públicos (mantidos para backcompat de testes):
      controller, bus, store, config, _hotkey_manager, _audio, _mouse_device,
      _ipc_server, _udp_server, _autoswitch, _last_auto_mult, _last_auto_change_at.
    """

    controller: IController
    bus: EventBus = field(default_factory=EventBus)
    store: StateStore = field(default_factory=StateStore)
    config: DaemonConfig = field(default_factory=DaemonConfig)

    _stop_event: asyncio.Event | None = None
    _executor: ThreadPoolExecutor | None = None
    # HANG-01 (correção pós-auditoria 20/07): pool DEDICADO e ISOLADO do tick
    # de LED dos externos (`ExternalLedSync.tick`, via `_sync_external_leds`)
    # — nunca compartilhado com `_executor`. Um wedge de GIL travando a única
    # thread deste pool não pode mais esgotar o pool de que `read_state`/
    # `_gather_game_signal_inputs`/o watchdog evdev dependem (ver comentário
    # de `EXTERNAL_TICK_TIMEOUT_SEC`).
    _external_executor: ThreadPoolExecutor | None = None
    _tasks: list[asyncio.Task[Any]] = field(default_factory=list)
    _ipc_server: Any = None
    _udp_server: Any = None
    _autoswitch: Any = None
    _mouse_device: Any = None
    _keyboard_device: Any = None
    # FEAT-DSX-GAMEPAD-FLAVOR-01 — UinputGamepad criado em runtime por
    # start_gamepad_emulation; None quando o gamepad virtual está desligado.
    _gamepad_device: Any = None
    # GYRO-01 — PhysicalReportReader do vpad do P1 (espelho de motion: hidraw
    # do físico → forward_motion). Criado/parado por start/stop_motion_reader
    # junto do vpad uhid; None com a emulação desligada ou no fallback uinput.
    _motion_reader: Any = None
    # BROKER-01 — lease-cliente do broker root hide-hidraw
    # (`integrations.hidraw_broker_client.HidrawBrokerClient`). Criado sob
    # demanda por `broker_client_for` (lazy, lock de módulo); a conexão É a
    # lease (EOF restaura tudo). None até o 1º hide/open; o shutdown fecha e
    # zera explicitamente.
    _hidraw_broker_client: Any = None
    # Achados Onda S #5/#6/#10 — executor DEDICADO (1 worker, FIFO) das
    # operações hide/restore do broker (`broker_call_nonblocking`): I/O de
    # socket com timeout de 2 s jamais roda na thread do event loop. Lazy
    # (criado no 1º uso a partir do loop); o shutdown o desliga com
    # `cancel_futures=True` antes de fechar a lease.
    _hidraw_broker_executor: Any = None
    # FEAT-DSX-COOP-LOCAL-01 — CoopManager: jogadores secundários (P2+) do co-op
    # local. Criado sob demanda por `get_coop_manager`; None até o 1º uso.
    _coop_manager: Any = None
    _hotkey_manager: Any = None
    # FEAT-EMULATION-GAMEMODE-LONGPRESS-01: quando True, o poll loop não despacha
    # mouse/teclado (devices ficam vivos; hotkeys seguem ativos). Alternado pelo
    # long-press do PS. Transitório — não persiste entre boots.
    _emulation_suppressed: bool = False
    # FEAT-POINT-AND-CLICK-01: instante (time.monotonic) do último toggle MANUAL
    # do modo-jogo (hotkey PS+Options, IPC `daemon.emulation.suppress`, GUI).
    # -inf = nunca houve toggle manual (boot). Consultado por
    # `apply_profile_suppression`: perfil não mexe na supressão dentro da
    # janela de MANUAL_PROFILE_LOCK_SEC após um gesto manual.
    _suppress_manual_ts: float = field(default=float("-inf"))
    # FEAT-POINT-AND-CLICK-01: True quando a supressão ATUAL foi ligada (ou
    # adotada) por um perfil com suppress_desktop_emulation=True. Perfis sem o
    # campo só LIBERAM a supressão quando este flag é True — toggle manual da
    # usuária nunca é revertido por autoswitch/troca de perfil.
    _suppress_from_profile: bool = False
    # EMULACAO-NO-JOGO-01: motivo pelo qual a emulação de DESKTOP está calada
    # porque o JOGO tem o controle ("" = não está calada por jogo). É o estado do
    # episódio: serve de dedup do log (o poll loop passa aqui a 60 Hz) e de borda
    # para o flush/prime dos devices virtuais. Ver
    # `_jogo_no_controle_do_desktop`.
    _emu_calada_motivo: str = ""
    # EMULACAO-NO-JOGO-01: já logamos, NESTE episódio, que havia botão
    # pressionado com o jogo no controle. Sem esta dedup a linha sairia a cada
    # tick enquanto ela segurasse R1 dentro da partida.
    _emu_calada_botoes_logados: bool = False
    # BUG-PROFILE-MOUSE-KILLS-GAMEPAD-01: instante (time.monotonic) do último
    # toggle MANUAL da EMULAÇÃO (mouse ou gamepad via IPC/GUI/CLI/hotkey). -inf =
    # nunca. Consultado por `apply_profile_mouse`: um perfil não liga/desliga a
    # emulação dentro de MANUAL_PROFILE_LOCK_SEC após um gesto manual — não
    # sequestra um gamepad virtual ligado na mão no meio do jogo.
    _emu_manual_ts: float = field(default=float("-inf"))
    # R-03 (auditoria 23/07): seção `mode` que o lock acima adiou, aguardando o
    # dreno do `_poll_loop` (`_drenar_modo_pendente`). UMA só, sempre
    # sobrescrita — ver `ModoAdiado`. None = nada pendente.
    _mode_pendente: ModoAdiado | None = None
    # VERDADE-01 (18/08): a máscara que um perfil pediu e o gate R-04 recusou
    # porque há jogo com a autoridade. None = nada divergindo. Enquanto vale, o
    # applier NÃO repete o pedido — ver `MascaraAdiada`.
    _mascara_adiada_por_jogo: MascaraAdiada | None = None
    # MODO-01/B3: o modo jogo que o SINAL DE JOGO ligou, sem perfil nenhum.
    # None = não há modo jogo padrão de pé. Ver `ModoJogoPadrao`.
    _modo_jogo_padrao: ModoJogoPadrao | None = None
    # OS-LANCADORES-IGUAIS-E-A-LISTA-DE-EXCLUSAO-01, E3: o Modo Nativo que a
    # lista de exclusão ligou. None = nenhum jogo excluído em foco.
    _exclusao_viva: ExclusaoViva | None = None
    # MODO-01/B3: último estado LOGADO de `aplicar_modo_jogo_padrao`. O
    # autoswitch pede a 2 Hz enquanto o jogo está em foco; sem esta chave, os
    # ~30 s de espera do lock de gesto manual virariam 60 linhas no journal.
    _modo_jogo_padrao_log: str = ""
    # AUTO-01.1: último estado LOGADO de
    # `aplicar_gamepad_para_multiplos_controles` (o tick lento pede a cada 2 s).
    # Mesma dedup, mesma razão do campo acima.
    _gamepad_multi_log: str = ""
    # MODO-01/B5: `ProfileManager` de LEITURA, cacheado. Ver
    # `_manager_de_selecao` — a instância nova a cada tique zerava a dedup do
    # veto R-21 e o journal levava 1 linha a cada 2 s.
    _profile_selector: Any = None
    # FEAT-NATIVE-MODE-01: Modo Nativo ativo ("release total" do controle). Não
    # persiste no dataclass — é restaurado do flag no boot. O poll loop gateia o
    # dispatch por este flag (independente de pause/resume).
    _native_mode: bool = False
    # Estado de emulação (mouse/gamepad) capturado ANTES do Modo Nativo, para
    # restaurar ao desligar (o release apaga os flags próprios).
    _native_emu_stash: dict[str, Any] = field(default_factory=dict)
    # O-NO-NASCE-FECHADO-01 (auditoria de 20/09/2026): os `/dev/hidrawN` que a
    # exposição do Modo Nativo segura AGORA. É a contabilidade que faz a
    # exposição seguir o APARELHO em vez do instante — ver
    # `_reconciliar_exposicao_do_modo_nativo`. Leia sempre por
    # `_nos_do_modo_nativo_vivos()`: os dublês da suíte nascem de
    # `Daemon.__new__` e não têm campo nenhum.
    _nos_do_modo_nativo: set[str] = field(default_factory=set)
    # FEAT-PROFILE-MODE-01: qual MODO o perfil ativo ligou ("native"|"gamepad"|
    # None). Perfis sem seção `mode` só revertem modo cuja origem foi PERFIL —
    # gesto manual da usuária nunca é derrubado por autoswitch (mesma semântica
    # do `_suppress_from_profile`).
    _mode_from_profile: str | None = None
    # FEAT-RUMBLE-POLICY-PROFILE-01: True quando a política de rumble VIGENTE
    # foi aplicada por um perfil (`apply_profile_rumble_policy`). Perfis sem
    # opinião (rumble.policy=None) só revertem política cuja origem foi
    # PERFIL — gesto manual da usuária (IPC rumble.policy_set/policy_custom)
    # nunca é derrubado por autoswitch (paridade com `_mode_from_profile`).
    _rumble_policy_from_profile: bool = False
    # Política global vigente ANTES de o 1º perfil-com-opinião mexer, como
    # par (policy, custom_mult) — é para ela que um perfil sem opinião
    # reverte. None = nenhum perfil mexeu na política.
    _rumble_policy_before_profile: tuple[RumblePolicy, float] | None = None
    # BUG-EMU-DEVICE-RACE-01: serializa as transições de device de emulação
    # (start/stop de mouse e gamepad virtuais). A wave passou a chamar
    # set_mouse_emulation também da thread do executor (hotkey de ciclo via
    # _run_blocking(activate)), concorrendo com a thread do event loop (IPC/
    # autoswitch); o check-then-act sem lock em start_mouse_emulation podia criar
    # 2 devices uinput e vazar 1. RLock (reentrante: set_mouse_emulation chama
    # _stop_gamepad_emulation na mesma thread).
    _emu_lock: Any = field(default_factory=threading.RLock)
    _audio: Any = None
    _plugins_subsystem: Any = None
    # FEAT-METRICS-01: MetricsSubsystem (servidor HTTP Prometheus) ou None.
    # Instanciado por `_start_metrics` quando metrics_enabled; None até o 1º uso.
    _metrics_subsystem: Any = None
    # BT-MIC-REGISTRY-01: BtMicSubsystem (ponte de microfone por Bluetooth) ou
    # None. OPT-IN — só é instanciado quando `bt_mic_uniqs` traz ao menos um
    # `uniq` (a declaração dela) ou a env var está ligada; um microfone que sobe
    # sozinho com o daemon é inaceitável. Sobe e desce no meio da sessão pelo
    # `reconciliar_bt_mic`, que o "Aplicar" da aba Configurações chama.
    _bt_mic_subsystem: Any = None
    # SOM-FIADO-01: AltoFalanteSubsystem (o nó de som por controle) ou None.
    # SEM opt-in, ao contrário do `bt_mic`: um alto-falante não escuta, e a
    # privacidade não entra nesta conta. Ver `_start_alto_falante`.
    _alto_falante_subsystem: Any = None
    # CONEXAO-ZUMBI-01: ConexoesSubsystem (o vigia do link que conecta e não
    # vira controle) ou None. LIGADO por default — ver `_start_conexoes`.
    _conexoes_subsystem: Any = None
    # BUG-DAEMON-NO-DEVICE-FATAL-01 — task de probe de conexão em background
    # (substitui connect_with_retry bloqueante no boot). Cancelada em shutdown.
    _reconnect_task: asyncio.Task[Any] | None = None
    _last_auto_mult: float = field(default=0.7)
    _last_auto_change_at: float = field(default=0.0)
    # VPAD-01/VPAD-02: instante (time.monotonic) da última tentativa de trocar
    # o backend do vpad do P1 (uinput→uhid); -inf = nunca tentou. O cooldown
    # (`gamepad.REBACKEND_COOLDOWN_SEC`) é UM SÓ para a promoção do hotplug
    # (reconnect_loop) e a re-seleção pela GUI: o precheck `uhid_available()`
    # não pega o uhid que aceita o CREATE2 mas nunca faz bind (kernel sem
    # hid_playstation) — sem a trava, cada borda derrubaria e recriaria o vpad
    # uinput que funciona (input drop em loop no meio do jogo).
    _last_rebackend_ts: float = field(default=float("-inf"))
    # BUG-DAEMON-CONNECT-GHOST-INPUT-01 — instante (loop.time()) a partir do
    # qual o input emulado volta a ser despachado após uma (re)conexão. Setado
    # pelo poll loop na borda desconectado→conectado e rearmado em reconexão.
    # Enquanto loop.time() < _input_ready_at, BUTTON_DOWN/UP + dispatch de
    # teclado/mouse/hotkey ficam suprimidos (settling/grace). 0.0 = sem grace
    # pendente (estado inicial, antes da 1ª conexão; o poll loop só arma o
    # grace ao detectar a borda de conexão).
    _input_ready_at: float = field(default=0.0)
    # CLUSTER-IPC-STATE-PROFILE-01 (Bug A) — cache do último estado lido pelo
    # _poll_loop. Permite que `daemon.state_full` reflita o tick atual em vez
    # de só o snapshot do StateStore (que pode estar estagnado em fallback HID
    # se o evdev_reader não conectou). Atualizado 1x por tick em _poll_loop;
    # zerado em shutdown.
    _last_state: ControllerState | None = None
    # FEAT-KEYBOARD-EMULATOR-01: criados em runtime por start_keyboard_emulation
    # (OSK helper + touchpad reader). Declarados aqui para satisfazer mypy
    # strict via DaemonProtocol (PYDANTIC-PROTOCOL-DAEMON-01).
    _osk_controller: Any = None
    _touchpad_reader: Any = None
    # FEAT-DAEMON-PAUSE-RESUME-01: pausado, o poll loop segue lendo estado/
    # bateria e publicando STATE_UPDATE, mas NÃO despacha input (gatilhos/
    # teclado/mouse/hotkey) nem publica BUTTON_DOWN/UP — daemon vivo, sem afetar
    # o sistema. Reusa o gate do grace-period; persistido via utils.session.
    _paused: bool = field(default=False)
    # CONFIG-03 (22/08/2026): o que ELA declarou sobre a mesa (`maquina.json`),
    # lido uma vez no boot. `field()` porque o default é mutável, e um modelo
    # vazio em vez de `None` porque "não sei" é o estado normal deste campo, não
    # a ausência dele — quem consultar não precisa de guarda.
    _maquina: MaquinaConfig = field(default_factory=MaquinaConfig)
    # FEAT-DAEMON-RESILIENT-SUBSYSTEMS-01: subsystems que falharam ao iniciar
    # (nome -> erro). Um subsystem quebrado é isolado aqui em vez de derrubar o
    # daemon (poll/IPC/perfis seguem). Exposto para diagnóstico (doctor/status).
    _failed_subsystems: dict[str, str] = field(default_factory=dict)
    # COR-01/COR-03: registro de identidade MAC→slot de sessão ("Controle N"
    # estável + cor automática por controle). Fiado em `run()` SÓ quando o
    # backend suporta o provider (`set_auto_output_provider`) — com o
    # FakeController fica None e nada de controllers.json é lido/escrito
    # (testes herméticos). O reconcile roda no tick lento do poll loop.
    identity_registry: Any = None
    # EXT-04: registro de identidade dos controles EXTERNOS (uniq→slot global
    # de co-op, namespace `externals` do controllers.json) + aplicador de LED
    # do tick lento. Fiados JUNTO com o identity_registry (backend real) —
    # com o FakeController ficam None: nenhuma enumeração de /dev/input nem
    # escrita de LED em teste/smoke (hermeticidade por construção).
    external_registry: Any = None
    _external_led_sync: Any = None
    # HANG-01: task auxiliar do tick de LED dos externos — `_sync_external_
    # leds` deixou de ser aguardado inline pelo poll loop (ver `_schedule_
    # external_tick`). None = nenhum tick em voo agora.
    _external_tick_task: asyncio.Task[Any] | None = None
    # HANG-01: timeouts CONSECUTIVOS do tick (zerado por um tick que termina
    # dentro do prazo). >= EXTERNAL_TICK_MAX_TIMEOUTS degrada.
    _external_tick_timeouts: int = 0
    # HANG-01: True após degradar (2+ timeouts seguidos) — o poll loop para
    # de chamar `_schedule_external_tick` até o `InputDirWatch` observar
    # mudança real em /dev/input (replug: o inventário pode ter mudado).
    _external_tick_degraded: bool = False
    # HANG-01: ciclos do poll loop que PULARAM o agendamento porque o tick
    # anterior ainda não tinha terminado (guard de reentrância) — só
    # observabilidade, nunca lido por lógica de gate.
    _external_tick_skipped: int = 0
    # PROTOCOLO-QUEDA-01 (07/08): `battery_journal.DiarioDaBateria` — quem
    # escreve a carga no journal. Criado no 1º uso por `diario_da_bateria`
    # (espelho do `get_coop_manager`); None até a primeira sonda.
    _diario_bateria: Any = None
    # HANG-01: watch barato de /dev/input (mesma classe do EVDEV_WATCHDOG)
    # usado só para destravar a degradação; criado sob demanda.
    _external_tick_watch: Any = None
    # NUMA-01: casca do sinal "jogo real ativo" (`game`|`daemon`|`unknown`) —
    # ao contrário de identity/external_registry, SEMPRE nasce (mesmo com
    # FakeController): é ela quem sustenta o contrato público
    # `display_authority`. Só a INJEÇÃO no backend (`set_game_authority_
    # provider`) é gateada por `hasattr` — sem o método, o backend fica
    # byte-idêntico ao HEAD (fail-safe da síntese da Onda N).
    _game_signal: Any = None
    # A-TRAVA-DO-JOGO-ABERTO-TEM-UM-DONO-01: o appid da evidência do sinal (o
    # marcador do lançador vivo, ou o processo do jogo), lido a cada avaliação.
    # Quem o lê é `appid_em_cena`, que só o devolve com o jogo na autoridade.
    _appid_da_evidencia: int | None = None
    # GATILHO-DA-COR-01: o `core.gatilho_fim_de_sequencia.RegistroDeGatilhos`
    # deste daemon — as reafirmações "no fim da sequência" por nome —, ou None
    # até a primeira consulta. Mora no daemon, e não no `reconnect_loop`,
    # porque cada gatilho tem VÁRIOS armadores (o tick de hotplug, a transição
    # do sinal de jogo, e o co-op quando ele entrar) e UM SÓ relógio. Criado
    # sob demanda por `connection.registro_de_gatilhos_de`.
    _registro_de_gatilhos: Any = None
    # ESCRITOR-CRU-01: o `core.escritor_cru.SentinelaDeEscritorCru` deste
    # daemon — a última FOTO de quem mais segura o `hidraw` de cada controle
    # (hoje só a Steam é reconhecida) —, ou None até a primeira consulta. Mora
    # aqui pela mesma razão do registro acima: quem SONDA é o tique do
    # `reconnect_loop` e quem LÊ é também a aba Status, e duas fotos dariam
    # duas verdades sobre a mesma mesa. Criado sob demanda por
    # `connection.sentinela_de_escritor_cru_de`.
    _sentinela_de_escritor_cru: Any = None
    # SINAL-NO-NASCIMENTO-01: o `integrations.sinal_da_barra.CartorioDoNascimento`
    # deste daemon — o veredito de COMO cada conexão viva nasceu, carimbado no
    # tique de hotplug —, ou None até a primeira consulta. Mora aqui, e POR
    # INSTÂNCIA, porque a BARRA-MUDA-01 mediu instâncias travadas e sãs
    # convivendo na mesma máquina, no mesmo adaptador, no mesmo minuto: um
    # veredito global apagaria a distinção que a medição produziu. Criado sob
    # demanda por `connection.cartorio_do_nascimento_de`.
    _cartorio_do_nascimento: Any = None
    # STEAM-NO-FISICO-01: a `core.escritor_cru.VigiaDoSequestro` deste daemon —
    # quem mais segura o hidraw de cada controle, e quando a barra e o número
    # foram reescritos pela última vez —, ou None até a primeira consulta. Uma
    # por daemon: duas vigias reescreveriam a barra em dobro. Criada sob
    # demanda por `connection.vigia_do_sequestro_de`.
    _vigia_do_sequestro: Any = None

    # ------------------------------------------------------------------
    # Ciclo de vida público
    # ------------------------------------------------------------------

    async def run(self) -> None:
        """Entry point: subsystems → reconnect_loop em background → wait → shutdown.

        BUG-DAEMON-NO-DEVICE-FATAL-01: a tentativa inicial de conexão deixou
        de ser bloqueante. Subsystems (IPC, UDP, autoswitch, hotkey, plugins)
        sobem ANTES do `reconnect_loop`, garantindo que o socket IPC exista
        em ≤5s mesmo sem hardware plugado. Plug do controle posterior é
        detectado pelo probe e dispara `restore_last_profile` uma única vez.
        """
        from hefesto_dualsense4unix.daemon.connection import (
            reconnect_loop,
            shutdown,
        )
        from hefesto_dualsense4unix.daemon.subsystems.hotkey import (
            start_hotkey_manager,
            start_mic_hotkey,
        )
        from hefesto_dualsense4unix.daemon.subsystems.luz_do_mic import start_luz_do_mic
        from hefesto_dualsense4unix.daemon.subsystems.ouvinte_do_som import (
            start_ouvinte_do_som,
        )

        loop = asyncio.get_running_loop()
        self.bus.bind_loop(loop)
        self._stop_event = asyncio.Event()
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="hefesto-hid")
        # HANG-01: pool próprio p/ o tick de externos — NUNCA o mesmo de cima
        # (ver comentário de `_external_executor` e `EXTERNAL_TICK_TIMEOUT_
        # SEC`; 1 worker basta, o guard de reentrância nunca deixa 2 ticks
        # concorrentes de verdade).
        self._external_executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="hefesto-ext"
        )
        self._install_signal_handlers(loop)
        # FEAT-DAEMON-PAUSE-RESUME-01: retoma pausado se a sessão anterior
        # terminou pausada (o poll loop nasce respeitando _paused).
        from hefesto_dualsense4unix.utils.session import load_paused_state
        self._paused = load_paused_state()
        # O-FREESTYLE-E-UMA-CAMADA-SO-01: o Modo Freestyle atravessa o reboot
        # (a prova 5 da sprint). A leitura migra, uma vez, o cadeado de 23/07.
        # É memória carregada do disco, e não escrita: por isso o setter cru, e
        # não o `ligar_o_freestyle`, que regravaria o que acabou de ler.
        #
        # A SEMEADURA VEM ANTES (01/10/2026, `D-2909-O-HEFESTO-ABRE-NA-ESCOLHA-
        # DELA`, itens 7 e 8): ela roda as renomeações do perfil padrão e, logo
        # depois delas, a migração da escolha dela, que acende o botão da
        # máquina nova. Lida depois, a memória nasceria apagada com o disco
        # aceso, e o primeiro boot da máquina nova abriria sem perfil.
        from hefesto_dualsense4unix.profiles.loader import o_perfil_de_fora_do_jogo
        from hefesto_dualsense4unix.utils.session import load_freestyle_ligado
        with contextlib.suppress(Exception):
            o_perfil_de_fora_do_jogo()
        self.store.set_freestyle_ligado(load_freestyle_ligado())
        # FEAT-NATIVE-MODE-01: se a sessão anterior terminou em Modo Nativo, sobe
        # SOLTO — o controle fica com o jogo. Implica pausado e NÃO restaura
        # emulação nem re-aplica perfil (os `not self._native_mode` abaixo e o
        # gate em `restore_last_profile`).
        self._carregar_o_modo_nativo()
        # CONFIG-03 (22/08/2026): a declaração de MESA do `maquina.json`. Ler no
        # boot, ao lado dos outros flags de disco, e NÃO a cada consulta: o
        # arquivo é da mesa, muda por gesto dela e nunca por trás do daemon.
        # A leitura nunca levanta (ver `carregar_maquina`), então não precisa de
        # `_safe_start` nem de try — arquivo corrompido sobe como "não sei".
        from hefesto_dualsense4unix.daemon.subsystems.bt_mic import (
            uniqs_declarados,
            uniqs_recusados,
        )

        # O PADRÃO DO COMPUTADOR NASCE DO FREESTYLE, uma vez
        # (O-QUE-E-DO-COMPUTADOR-NAO-MUDA-COM-O-JOGO-01, 01/10/2026): depois das
        # renomeações do perfil de fora do jogo, e antes de a memória ler o
        # `maquina.json` que ela escreve.
        from hefesto_dualsense4unix.profiles.o_padrao_do_computador import migrar_uma_vez
        from hefesto_dualsense4unix.utils.maquina import carregar_maquina
        with contextlib.suppress(Exception):
            migrar_uma_vez()
        self._maquina = carregar_maquina()
        # CONFIG-05 (22/08/2026): o primeiro consumidor da declaração, e é o
        # teto de orçamento. A config leva a FONTE, não o valor — o `lambda`
        # fecha sobre `self`, então o rebind de `_maquina` que o
        # `machine.declare` faz no "Aplicar" já vale no cálculo seguinte. Ver o
        # campo `DaemonConfig.orcamento_da_mesa`.
        self.config.orcamento_da_mesa = lambda: self._maquina.orcamento.teto
        # O-MODO-ECONOMIA-POR-CONTROLE-01 (25/09/2026): o terceiro consumidor
        # da declaração, e é a economia de bateria — a da mesa inteira
        # («Bateria longa», o `orcamento.teto` acima) e a de cada controle
        # (`controles[<uniq>].economia`). Mesma disciplina: a fonte fecha sobre
        # `self`, então o rebind do `machine.declare` vale na próxima ativação
        # do perfil. Ver `profiles.schema.economia_da_mesa`.
        from hefesto_dualsense4unix.profiles.schema import (
            registrar_declaracao_da_mesa,
        )

        registrar_declaracao_da_mesa(lambda: self._maquina)
        # QUATRO-MICROFONES-01 (22/08/2026): o segundo consumidor, e é a ponte
        # de microfone POR CONTROLE. Mesma disciplina — a fonte fecha sobre
        # `self`, então o "Aplicar" vale sem reiniciar o daemon.
        #
        # Só quando NINGUÉM a fiou: `None` é o contrato de "não há fonte", e
        # sobrescrever uma fonte que já veio montada apagaria a única forma de
        # exercer o gate sem escrever um `maquina.json` no disco de quem roda a
        # bateria. O `orcamento_da_mesa` acima não precisa da guarda porque o
        # teto tem valor de catálogo; um microfone não tem — ele tem endereço.
        if self.config.bt_mic_uniqs is None:
            self.config.bt_mic_uniqs = lambda: uniqs_declarados(self._maquina)
        # A RECUSA, fiada do mesmo jeito e pela mesma razão (18/09/2026). A
        # guarda do `None` também é a mesma: quem já montou a própria fonte
        # está exercendo o gate sem escrever um `maquina.json` no disco.
        if self.config.bt_mic_recusados is None:
            self.config.bt_mic_recusados = lambda: uniqs_recusados(self._maquina)
        if self._native_mode:
            # O gate de dispatch é o próprio _native_mode (consultado no poll
            # loop); não força _paused (evita conflatar com o pause manual).
            self.store.set_native_mode_active(True)
            # O-NO-NASCE-FECHADO-01 (auditoria de 20/09/2026, bloqueante 1): a
            # EXPOSIÇÃO do físico não entra aqui, e não é esquecimento. Neste
            # ponto do boot o backend ainda não abriu handle nenhum — o
            # `nos_hidraw_por_uniq` devolveria vazio e um pedido aqui seria
            # verde sobre nada. Quem expõe é
            # `_reconciliar_exposicao_do_modo_nativo`, no tique lento do
            # `_poll_loop`, que reencontra os nós quando eles existirem.
            # CHAMAR `set_native_mode(True)` AQUI NÃO RESOLVERIA: ele tem
            # early-return de idempotência (`if enabled == self._native_mode`)
            # e `_native_mode` acabou de ser lido do disco como True.
        # FEAT-MOUSE-PERSIST-01: restaura a emulação de mouse se a sessão anterior
        # a deixou ligada — antes o toggle voltava ao default (off) a cada restart
        # do daemon (reboot, takeover, reload). Só liga; nunca força off.
        # FEAT-MOUSE-CURSOR-FEEL-01 (A5): restaura também speed/scroll do flag
        # JSON, com clamp ao contrato (1-12 / 1-5); flag legado sem velocidades
        # (`"1\n"`) mantém os defaults da config.
        from hefesto_dualsense4unix.utils.session import load_mouse_emulation
        mouse_on, mouse_speed, mouse_scroll = load_mouse_emulation()
        if mouse_on and not self._native_mode:
            self.config.mouse_emulation_enabled = True
            # A FAIXA TEM DONO — `integrations/uinput_mouse.py`. Este terceiro
            # par de literais escapou da primeira varredura de 01/09/2026 e só
            # apareceu quando a régua das citações de linha obrigou a reler o
            # arquivo inteiro. Três cópias de um número é como a tela passou a
            # dizer "De 1 a 10" sobre uma faixa que vai a 12.
            from hefesto_dualsense4unix.integrations import uinput_mouse as _um

            if mouse_speed is not None:
                self.config.mouse_speed = max(
                    _um.MOUSE_SPEED_MIN, min(_um.MOUSE_SPEED_MAX, int(mouse_speed)))
            if mouse_scroll is not None:
                self.config.mouse_scroll_speed = max(
                    _um.SCROLL_SPEED_MIN, min(_um.SCROLL_SPEED_MAX, int(mouse_scroll)))
        # FEAT-DSX-GAMEPAD-FLAVOR-01: restaura o gamepad virtual (liga + flavor)
        # se a sessão anterior o deixou ligado. Mútua exclusão: o gamepad tem
        # precedência sobre o mouse (jogar = controle vai pro jogo).
        from hefesto_dualsense4unix.utils.session import load_gamepad_emulation
        gp_enabled, gp_flavor = load_gamepad_emulation()
        if gp_enabled and not self._native_mode:
            self.config.gamepad_emulation_enabled = True
            # MASCARA-CONTAGIO-01, ponto 3: a flag é a ESCOLHA DELA, e o `xbox`
            # que as duas portas fechadas carimbavam é devolvido aqui, UMA vez.
            gp_flavor = _a_mascara_dela_sem_o_vazamento(gp_flavor)
            if gp_flavor:
                self.config.gamepad_flavor = gp_flavor
            self.config.mouse_emulation_enabled = False
        # MODO-DE-CONEXAO-01: o CAMINHO que ela escolheu volta com o boot, lido
        # do arquivo ao lado da flag (o formato da flag não mudou). A
        # normalização mora em `_a_escolha_dela_sem_o_vazamento` desde 19/09,
        # junto com a devolução do `xbox` que o gesto no jogo carimbava.
        from hefesto_dualsense4unix.utils.session import (
            load_gamepad_caminho_com_origem,
        )

        # O-CAMINHO-NAO-VAZA-01: a flag é a ESCOLHA DELA, e vai para o slot da
        # escolha. O `gamepad_caminho` (o canal VIVO) acompanha junto porque no
        # boot, antes de qualquer perfil, os dois são a mesma coisa — e a tela
        # tem de ter o que dizer antes de o primeiro vpad nascer.
        escolha_dela = _a_escolha_dela_sem_o_vazamento(*load_gamepad_caminho_com_origem())
        self.config.gamepad_caminho_global = escolha_dela
        # O-MODO-XBOX-NAO-E-QUEDA-02, item 3 (28/09/2026): o boot aplica o modo
        # do perfil que o restore vai ativar, UMA vez, antes do primeiro pad —
        # com ou sem foco X. O slot da sessão (o dono) nasce com o modo desse
        # perfil, e não com a escolha dela de fora do jogo: ninguém nasce do
        # arquivo global (CAMINHO-CONTAGIO-01), e o start do boot o limparia de
        # qualquer jeito. Sem perfil que opine, o slot nasce vazio, como antes.
        self._caminho_do_boot: str | None = None
        # A-TRAVA-DO-JOGO-ABERTO-TEM-UM-DONO-01 (01/10/2026): O SINAL ANTES DO
        # PAD. Medido em 30/09: o «Reiniciar» com o Future Knight aberto subiu o
        # pad do P1 às 03:06:47 no modo de fora do jogo, o sinal só foi fiado às
        # 03:06:50 e subiu às 03:06:51, e às 03:06:59 a trava passou a proteger
        # um modo que ninguém escolheu para aquele jogo. Agora o sinal nasce e é
        # avaliado aqui, antes do modo do boot e do primeiro pad; o marcador do
        # lançador e o processo do jogo não dependem do leitor de janela.
        self._wire_game_signal()
        with contextlib.suppress(Exception):
            await self._sync_game_signal()
        if not self._native_mode:
            caminho_do_boot, mascara_do_boot, perfil_do_boot = _o_modo_do_perfil_do_boot(
                self.store, appid_em_cena=self.appid_em_cena
            )
            self._caminho_do_boot = caminho_do_boot
            if mascara_do_boot is not None and self.config.gamepad_emulation_enabled:
                self.config.gamepad_flavor = mascara_do_boot
            if perfil_do_boot is not None:
                logger.info(
                    "modo_do_boot_pelo_perfil",
                    perfil=perfil_do_boot,
                    caminho=caminho_do_boot,
                    mascara=mascara_do_boot,
                )
        self.config.gamepad_caminho = self._caminho_do_boot
        # EMULACAO-NO-JOGO-01: restaura a PREFERÊNCIA de teclado emulado. Ao lado
        # do mouse e do gamepad de propósito — é a superfície que faltava (o
        # teclado era o único dos três sem flag em disco, e por isso o único que
        # não tinha como ser desligado). Três valores: `None` = nunca configurada
        # e o default da config vale (compat: continua ligado); `True`/`False` =
        # decisão DELA e vence o default, inclusive um default vindo do env.
        # Best-effort por construção (o load nunca levanta).
        from hefesto_dualsense4unix.utils.session import load_keyboard_preference
        kbd_pref = load_keyboard_preference()
        if kbd_pref is not None:
            self.config.keyboard_emulation_enabled = kbd_pref
        # FEAT-DSX-COOP-LOCAL-01 / LEIGO-01: apaga o opt-out gravado por versão
        # antiga (`coop_disabled.flag`) — one-shot, com marker próprio.
        #
        # COOP-SEM-INTERRUPTOR-01 (06/08/2026): aqui havia também
        # `if load_coop_enabled(): self.config.coop_enabled = True`. Saiu, e a
        # remoção é a entrega, não faxina: com ela, o piso do co-op passa a ter
        # UM dono só (`DaemonConfig.coop_enabled`, agora `True`). Enquanto o
        # boot forçava `True` aqui, arrancar o default do dataclass não reprovava
        # teste nenhum — a cura tinha um sósia.
        from hefesto_dualsense4unix.utils.session import migrate_coop_optout

        migrate_coop_optout()
        logger.info("daemon_starting", poll_hz=self.config.poll_hz, paused=self._paused)
        try:
            self._tasks = [asyncio.create_task(self._poll_loop(), name="poll_loop")]
            # FEAT-DAEMON-RESILIENT-SUBSYSTEMS-01: cada subsystem sobe isolado —
            # uma falha é registrada em _failed_subsystems e o boot segue
            # (poll/IPC/perfis sobrevivem a um subsystem quebrado).
            if self.config.ipc_enabled:
                await self._safe_start("ipc", self._start_ipc)
            if self.config.udp_enabled:
                await self._safe_start("udp", self._start_udp)
            if self.config.autoswitch_enabled:
                await self._safe_start("autoswitch", self._start_autoswitch)
            if self.config.mouse_emulation_enabled:
                await self._safe_start("mouse", self._start_mouse_emulation)
            if self.config.gamepad_emulation_enabled:
                await self._safe_start("gamepad", self._start_gamepad_emulation)
            if self.config.keyboard_emulation_enabled:
                await self._safe_start("keyboard", self._start_keyboard_emulation)
            await self._safe_start("hotkey", lambda: start_hotkey_manager(self))
            if self.config.mic_button_toggles_system:
                await self._safe_start("mic_hotkey", lambda: start_mic_hotkey(self))
            # LUZ-DO-MIC-01 (PEÇA C): a luz do botão de microfone diz QUEM TE
            # ESCUTA. SEM GATE de propósito — a sprint exige que um `install.sh`
            # limpo entregue a luz funcionando, "sem passo manual e sem flag"
            # (§5.3b e PEÇA E item 4). O laço degrada sozinho quando as peças
            # irmãs não estão no ar (ver o docstring do módulo).
            await self._safe_start("luz_do_mic", lambda: start_luz_do_mic(self))
            # O-SOM-DO-SISTEMA-E-O-DA-TELA-01 (21/09/2026): o daemon passa a
            # ESCUTAR o servidor de som. Sem gate, pelo mesmo motivo da luz: o
            # pedido dela é *"sincronia com os canais de saida de som e entrada
            # de som do sistema operacional"*, e uma sincronia que precisa de
            # flag não é sincronia. O laço degrada sozinho — sem `pactl` no
            # PATH ele tenta, falha, espera e tenta de novo, sem derrubar nada.
            #
            # AQUI E NÃO ANTES: ele não é dono de nenhum nó, só observa. Subir
            # cedo faria a primeira leitura pegar o servidor de som antes de o
            # `bt_mic` e o `alto_falante` publicarem os nós deles, e a primeira
            # resposta da tela seria um mundo sem o controle dela.
            await self._safe_start(
                "ouvinte_do_som", lambda: start_ouvinte_do_som(self))
            # BT-MIC-REGISTRY-01: ponte de microfone por Bluetooth. O gate de
            # opt-in vive DENTRO do starter (`is_enabled`) — desligado, ele
            # devolve sem instanciar nada. Sobe aqui, ao lado do resto do
            # mundo de microfone e antes dos plugins (código de usuário).
            await self._safe_start("bt_mic", self._start_bt_mic)
            # SOM-FIADO-01: o nó de som por controle. Sobe LOGO DEPOIS do
            # microfone porque as duas metades leem a mesma lista de sysfs, e
            # na ordem inversa o som cai antes do IPC — o mesmo motivo do
            # `bt_mic`, do outro lado do áudio.
            await self._safe_start("alto_falante", self._start_alto_falante)
            # CONEXAO-ZUMBI-01: o vigia do link que conecta e NÃO vira controle. Sobe
            # depois do som porque lê o sysfs e o BlueZ por conta própria, e, na ordem
            # inversa, cai antes do IPC: o último a olhar a mesa não pode ser o primeiro
            # a acordar. Nome ASCII, como o dos irmãos. MOVER-UM-POR-VEZ-01: a central
            # do rádio vem logo depois, e abre o dono do BlueZ no arranque.
            await self._safe_start("conexoes", self._start_conexoes)  # (noqa-acento): nome ASCII
            await self._safe_start("central_do_radio", self._start_central_do_radio)
            await self._safe_start("plugins", self._start_plugins)
            # FEAT-METRICS-01: sobe o servidor de métricas Prometheus (gate
            # interno respeita metrics_enabled). Antes nunca era iniciado —
            # metrics_enabled/metrics_port eram config morta.
            await self._safe_start("metrics", self._start_metrics)
            # FEAT-CONFIG-AUDIT-BOOT-01: valida os perfis no boot e avisa se houver
            # corrompidos (em vez de só pulá-los silenciosamente no fallback).
            self._audit_config_on_boot()
            # FEAT-SYSTEM-AUTOREPAIR-BOOT-01: detecta infra quebrada (udev/WirePlumber)
            # e AVISA o comando de reparo — nunca roda sudo sozinho.
            self._check_system_on_boot()
            # COR-01/COR-03: fiação do registro de identidade + provider de
            # cor automática ANTES do connect inicial — o 1º reconcile do
            # backend (`_reapply_desired`) já resolve com o provider e os
            # slots restaurados do disco (a cor nasce certa no mesmo tick de
            # hotplug, D1). Fora do caminho quente (o load é um read único).
            self._wire_identity_registry()
            # EXT-04: identidade + LED dos externos, no MESMO gate de backend
            # real do identity_registry (fake => tudo desligado).
            self._wire_external_registry()
            # NUMA-01: o sinal "jogo real ativo" nasce no começo do `run`,
            # antes do modo do boot e do primeiro pad (A-TRAVA-DO-JOGO-ABERTO-
            # TEM-UM-DONO-01): ver o bloco do `_caminho_do_boot`.
            # S-5: opener broker-aware da leitura de calibração 0x05 — sem ele
            # o `read_calibration` dá EACCES no hidraw ESCONDIDO (promoção
            # VPAD-02, respawn de coop) e o vpad herda calibração canônica
            # (drift do gyro). Mesmo gate de backend real dos wirings acima.
            self._wire_feature_opener()
            # O-NO-NASCE-FECHADO-01: a fábrica de exposição do nó, e ela tem
            # de vir ANTES do connect abaixo — é o primeiro `_open_one` que
            # precisa dela. Com a regra udev da cura e sem este wiring, o
            # `hidapi.Device(path=…)` volta EACCES para TODOS os controles.
            self._wire_exposicao_do_no()
            # BUG-DAEMON-NO-DEVICE-FATAL-01: tentativa inicial best-effort.
            # No caminho real, se o controle estiver ausente, o backend
            # PyDualSenseController.connect() trata "No device detected" em
            # silencio (offline-OK). Outros erros (permissão hidraw, USB
            # transitório) sao logados aqui e o reconnect_loop reassume em
            # background. No caminho FAKE, conecta imediatamente.
            try:
                await self._run_blocking(self.controller.connect)
                if self.controller.is_connected():
                    transport = self.controller.get_transport()
                    self.bus.publish(
                        EventTopic.CONTROLLER_CONNECTED, {"transport": transport}
                    )
                    logger.info("controller_connected", transport=transport)
                    # SPRINT-UHID-VPAD-01 + VPAD-03: com o blueprint canônico o
                    # vpad do P1 já nasce uhid no boot (isto aqui é no-op no
                    # caminho feliz). A chamada fica como REDE DE SEGURANÇA:
                    # recupera um vpad que degradou para uinput por razão
                    # transitória (ex.: /dev/uhid sem ACL na 1ª sessão).
                    with contextlib.suppress(Exception):
                        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                            upgrade_primary_vpad_to_uhid,
                        )

                        upgrade_primary_vpad_to_uhid(self)
                    # FEAT-COSMIC-NOTIFICATIONS-01: opt-in via env var.
                    with contextlib.suppress(Exception):
                        from hefesto_dualsense4unix.integrations.desktop_notifications import (
                            notify_controller_connected,
                        )
                        notify_controller_connected(transport or "usb")
                    from hefesto_dualsense4unix.daemon.connection import (
                        reaplicar_som_em_todos_os_alvos,
                        restore_last_profile,
                    )

                    with contextlib.suppress(Exception):
                        await restore_last_profile(self)
                    # O CONTROLE QUE JÁ ESTAVA NA MESA (18/09/2026): o único
                    # caminho de conexão sem `reaplicar_som_em_todos_os_alvos`.
                    # O `reconnect_loop` tira a foto DEPOIS deste connect, e
                    # quem já estava aqui nunca vira borda — no journal dela,
                    # nenhuma partida de 18/09 teve `mic_nasceu_no_ar`. Numa
                    # máquina nova é o primeiro caso: o `install.sh` reinicia o
                    # daemon com o controle plugado e o microfone ficava MUDO.
                    # Mesmo gesto e mesma idempotência da primeira conexão do
                    # `reconnect_loop`; o nascimento não segura a partida.
                    with contextlib.suppress(Exception):
                        await reaplicar_som_em_todos_os_alvos(self)
            except Exception as exc:
                logger.warning(
                    "controller_initial_connect_failed",
                    err=str(exc),
                    exc_info=True,
                )
            # ENV-VELHA-NO-BOOT-01 (10/08/2026): materializa o launch_env no
            # BOOT, e não só nas transições.
            #
            # Ela perguntou, com o defeito na mão: *"temos soluções que não
            # dependam desse feito manual? Tipo mais automático de fato?"*.
            # Tinha razão, e o buraco era estrutural: TODOS os gatilhos de
            # `materialize_launch_env` eram de TRANSIÇÃO — start/stop do
            # gamepad, Modo Nativo, co-op, os handlers de IPC. Nenhum no start
            # do daemon. Provado no disco dela em 10/08: apaguei o
            # `steam_app_3357650.env`, reiniciei o daemon, e o arquivo NÃO
            # voltou.
            #
            # O preço aparecia exatamente no pior momento — quando a cura acabou
            # de entrar. O daemon subia com o código novo e continuava servindo
            # ao wrapper o arquivo escrito pelo daemon ANTIGO, até ela conectar
            # o controle. É a versão em arquivo do `[[o-daemon-vivo-e-mais-velho-
            # que-o-codigo]]`: quem estava velho não era o processo, era o que
            # ele tinha deixado no disco. Foi assim que a cura do
            # TRES-CONTROLES-01 nasceu inerte na máquina dela.
            #
            # Aqui, no fim do boot, porque é onde o estado já é o real: modo,
            # máscara, backends e perfil restaurado. Antes disto o conteúdo
            # sairia de um estado provisório, e regravar com dado provisório é
            # pior que não regravar. `suppress` porque a regra desta função vale
            # inteira: materialização quebrada nunca derruba o start.
            with contextlib.suppress(Exception):
                from hefesto_dualsense4unix.daemon.launch_env import (
                    materialize_launch_env,
                )

                materialize_launch_env(self)
            # Reconnect probe em background — não bloqueia o boot e cobre
            # transicoes onlineoffline em runtime.
            self._reconnect_task = asyncio.create_task(
                reconnect_loop(self), name="reconnect_loop"
            )
            self._tasks.append(self._reconnect_task)
            await self._stop_event.wait()
        finally:
            try:
                await shutdown(self)
            finally:
                # A fonte da economia registrada no boot fecha sobre ESTE
                # daemon: parado, ele não responde mais pela mesa. Sem isto um
                # daemon da suíte, já parado, seguiria dizendo a economia da
                # mesa dele à ativação de perfil do teste seguinte.
                from hefesto_dualsense4unix.profiles.schema import (
                    registrar_declaracao_da_mesa as _soltar_a_mesa,
                )

                _soltar_a_mesa(None)

    def stop(self) -> None:
        """Sinaliza parada; idempotente."""
        if self._stop_event is not None and not self._stop_event.is_set():
            logger.info("daemon_stop_requested")
            self._stop_event.set()

    def pause(self) -> None:
        """Pausa o despacho de input (FEAT-DAEMON-PAUSE-RESUME-01).

        O daemon segue vivo: lê estado/bateria, publica STATE_UPDATE e atende o
        IPC, mas para de despachar gatilhos/teclado/mouse/hotkey e de publicar
        BUTTON_DOWN/UP. Idempotente; persiste para retomar pausado após restart.
        """
        if not self._paused:
            self._paused = True
            from hefesto_dualsense4unix.utils.session import save_paused_state
            save_paused_state(True)
            logger.info("daemon_paused")

    def resume(self) -> None:
        """Retoma o despacho de input. Idempotente.

        O baseline de botões ficou sincronizado durante a pausa (o poll loop
        seguiu primando o edge-tracker e atualizando previous_buttons), então
        botões segurados ao retomar não disparam — só após soltar e
        re-pressionar (mesma garantia do fim do grace-period).
        """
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

        FEAT-NATIVE-MODE-01. Para jogar Ficticio07 & cia com os gatilhos adaptativos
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
        flagrado ao vivo no Ficticio07: alt-tab → nativo off → gamepad nunca
        voltava).

        NOTA (BUG-NATIVE-* da auditoria): o Modo Nativo NÃO usa mais `pause()` —
        gateia o dispatch pelo próprio flag. Assim `daemon.resume` não "des-solta"
        o controle e um pause manual anterior não é pisado.

        `grava_o_modo` (O-MODO-SE-GRAVA-ONDE-ELE-MUDA-01, 29/09/2026): a porta
        da escolha dela. LIGANDO, o modo `native` vai ao perfil ativo por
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

        if origin == "manual":
            # FEAT-PROFILE-MODE-01: gesto manual de Modo Nativo entra na mesma
            # janela de respeito dos toggles de emulação — um perfil (autoswitch)
            # não liga/desliga o nativo por 30s após a usuária mexer na mão.
            self._emu_manual_ts = time.monotonic()
            # R-02/C6: a POSSE do eixo de modo passa para a usuária aqui, ANTES
            # do early-return de idempotência abaixo. A limpeza que já existia
            # no fim da função é inalcançável quando `enabled` não muda — e aí
            # o flag "modo veio de perfil" ficava pendurado: passados os 30 s do
            # carimbo, o primeiro perfil sem `mode` revertia o que ela ligou na
            # mão. Carimbo e posse andam juntos, sempre.
            self._mode_from_profile = None
        if enabled == self._native_mode:
            if enabled and grava_o_modo:
                self.gravar_o_modo_escolhido("native", porta=grava_o_modo)
            return self._native_mode
        if enabled:
            # Captura o estado de emulação ANTES do release (o release apaga os
            # flags próprios). BUG-NATIVE-DESTROYS-GAMEPAD-01.
            m_on, m_speed, m_scroll = load_mouse_emulation()
            g_on, g_flavor = load_gamepad_emulation()
            # MASCARA-PERSISTE-01 (22/08/2026): o LIGA/DESLIGA continua vindo do
            # disco (é a preferência dela, R-07), mas a MÁSCARA vem do vpad
            # VIVO. Eram dois fatos num par só, e o disco só conhece o do gesto
            # manual: com a flag em `xbox` e o perfil do jogo em `dualsense`,
            # entrar e sair do Modo Nativo devolvia `xbox` — a máscara do perfil
            # morria numa transição que ela nem pediu.
            self._native_emu_stash = {
                "mouse": [bool(m_on), m_speed, m_scroll],
                "gamepad": [bool(g_on), self._mascara_viva() or g_flavor],
            }
            self._native_mode = True
            self.store.set_native_mode_active(True, origin=origin)
            save_native_mode(True, emu_stash=self._native_emu_stash)
            # O-NO-NASCE-FECHADO-01: o pedido de exposição vai ANTES do
            # release. O release desce até o `restore` do ungrab, e com o nó
            # nascendo fechado esse caminho FECHA — pedir depois seria abrir,
            # fechar e deixar o jogo achar a porta trancada.
            self._exposicao_do_modo_nativo(True)
            self._release_controller_to_game()
        else:
            self._native_mode = False
            self.store.set_native_mode_active(False)
            save_native_mode(False)
            # FEAT-NATIVE-OUTPUT-MUTE-01: desmuta ANTES do reapply — o
            # perfil/rumble/LED re-aplicados precisam chegar ao controle.
            unmute = getattr(self.controller, "set_output_mute", None)
            if callable(unmute):
                with contextlib.suppress(Exception):
                    unmute(False)
            # HARM-16: quem estava vibrando era o JOGO (escrevendo direto no
            # hidraw, com o nosso output mutado). Ao sair, ninguém zera esses
            # motores: `rumble_active` está em passthrough (None), então o
            # reassert do poll loop é no-op e a vibração fica FIXA para sempre.
            self._zero_rumble_motors()
            if reapply:
                self._reapply_last_profile()
            if reapply or restore_stash:
                self._restore_emulation_from_stash()
            self._native_emu_stash = {}
            # O-NO-NASCE-FECHADO-01: solta a exposição DEPOIS de o grab
            # voltar. Soltar antes deixaria uma fresta entre o nó fechar e o
            # daemon reassumir — curta, mas é exatamente o tipo de janela que
            # esta cura existe para não ter.
            self._exposicao_do_modo_nativo(False)
        if origin == "manual":
            self._mode_from_profile = None
        # DEDUP-04: o Modo Nativo muda o conteúdo das envs de launch
        # (sem DISABLE/IGNORE — o jogo fala com o hidraw do FÍSICO,
        # GUERRA-01). Os hooks de start/stop do gamepad não cobrem o caso
        # "nativo ligado com emulação já desligada", então regrava aqui, no
        # fim da transição inteira.
        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.daemon.launch_env import (
                materialize_launch_env,
            )

            materialize_launch_env(self)
        logger.info("native_mode_changed", native=enabled, origin=origin)
        if enabled and grava_o_modo:
            self.gravar_o_modo_escolhido("native", porta=grava_o_modo)
        return self._native_mode

    def _release_controller_to_game(self) -> None:
        """Neutraliza a saída do hefesto no controle (FEAT-NATIVE-MODE-01)."""
        from hefesto_dualsense4unix.core.trigger_effects import build_from_name

        # Gatilhos Off/Off: o hefesto não impõe resistência; o jogo sobrescreve.
        with contextlib.suppress(Exception):
            off = build_from_name("Off", [])
            self.controller.set_trigger("left", off)
            self.controller.set_trigger("right", off)
        # Rumble passthrough: reassert_rumble pula quando rumble_active é None.
        self.config.rumble_active = None
        self.config.rumble_active_uniq = None
        # Emulação off: libera grab de evdev / device uinput. origin="profile"
        # de propósito: desligar a emulação no release NÃO é um gesto manual da
        # usuária — se carimbasse `_emu_manual_ts`, o lock de 30s BLOQUEARIA o
        # restore ao desligar (BUG-NATIVE-RELEASE-LOCKS-RESTORE-01).
        with contextlib.suppress(Exception):
            self.set_mouse_emulation(False, origin="profile")
        with contextlib.suppress(Exception):
            self.set_gamepad_emulation(False, origin="profile")
        # FEAT-NATIVE-OUTPUT-MUTE-01: release TOTAL inclui o output HID — sem
        # isto o keepalive do report_thread pisoteava o rumble/gatilhos/LED que
        # o JOGO escrevia no hidraw (rumble morto no Ficticio07, ao vivo).
        mute = getattr(self.controller, "set_output_mute", None)
        if callable(mute):
            with contextlib.suppress(Exception):
                mute(True)

    def reaplicar_se_a_economia_mudou(self, antes: Any) -> bool:
        """Reaplica o perfil ativo quando a economia da declaração mudou.

        O-MODO-ECONOMIA-POR-CONTROLE-01 (25/09/2026). A economia — a da mesa
        («Bateria longa») e a de cada controle — é lida na ATIVAÇÃO do perfil;
        um ``machine.declare`` que a muda rebinda ``_maquina`` e o aparelho só
        a sentiria na próxima troca de janela. Quem rebinda chama isto com a
        declaração de ANTES: se a economia mudou, o perfil corrente é
        reaplicado pela rota de sempre (``_reapply_last_profile``, origem
        ``system``), e o clique dela chega à luz, ao gatilho e à vibração na
        hora. Nada muda para quem declarou outra coisa (a antena, a cor).

        Em Modo Nativo não reaplica: o controle está com o jogo, e a saída do
        nativo reaplica o perfil com a economia nova — e a camada dela já solta.
        """
        from hefesto_dualsense4unix.profiles.schema import economia_da_declaracao
        if economia_da_declaracao(antes) == economia_da_declaracao(self._maquina):
            return False
        _soltar_o_teto_de_quem_entra(self, antes)  # o teto fica por cima dela
        if self._native_mode:
            return False
        self._reapply_last_profile()
        return True

    def _reapply_last_profile(self) -> None:
        """Re-ativa o perfil corrente ao sair do Modo Nativo (gatilhos/teclado).

        PERFIL-03: prefere `store.active_profile` (o perfil ATIVO — inclusive
        um escolhido pelo autoswitch pela janela em foco) e só cai na escolha
        dela quando não há ativo em memória. A ativação vai com
        `origin="system"`: sair do nativo não é escolha nova de perfil e NÃO
        regrava a escolha.

        NOTA DATADA — 01/10/2026, `D-2909-O-HEFESTO-ABRE-NA-ESCOLHA-DELA`: a
        segunda perna era o `session.json` cru; passou a ser o dono
        (`utils.session.a_escolha_dela`), que nunca responde o Freestyle
        desligado, e que diz «sem escolha» em vez de um nome que não carrega.
        """
        from hefesto_dualsense4unix.profiles.loader import NOME_DO_PADRAO
        from hefesto_dualsense4unix.profiles.manager import (
            gerente_do_daemon,
            o_freestyle_manda,
        )
        from hefesto_dualsense4unix.utils.session import a_escolha_dela

        # O-FREESTYLE-E-UMA-CAMADA-SO-01: com o Modo Freestyle ligado, é ele
        # que volta — o `session.json` pode apontar um perfil de jogo que o
        # `activate` recusaria, e a saída do Nativo ficaria sem perfil nenhum.
        manda = o_freestyle_manda(self.store)
        name = (NOME_DO_PADRAO if manda else None) or self.store.active_profile or (
            a_escolha_dela(freestyle_ligado=manda))
        if not name:
            return
        # A-FÁBRICA-COM-UM-CLIENTE-01/E1 (26/08/2026): esta rota montava o
        # gerente À MÃO e entregava SEIS dos sete appliers — faltava o
        # `rumble_passthrough_applier`, e applier ausente NÃO levanta: a seção
        # `rumble.passthrough` era ignorada em silêncio, com a ativação
        # respondendo sucesso. O efeito é o dela: com o Modo Nativo ligado ela
        # testa os motores pela aba Rumble (o "Aplicar" FIXA a vibração em
        # `config.rumble_active`) e desliga o Modo Nativo — gatilhos, LEDs,
        # máscara do vpad, política de vibração, alto-falante e microfone
        # voltam ao que o perfil manda; a vibração do JOGO, não, porque a
        # fixação continua de pé e `apply_game_rumble` ignora o FF do jogo.
        # A cura é vir da FÁBRICA, que é a lista única dos sete: uma lista à
        # mão aqui foi exatamente como esta rota derivou, duas vezes.
        # Herdadas, e as duas continuam valendo:
        # - PERFIL-REESCRITO-NA-PARTIDA-01 (05/08/2026), item 6: máscara do
        #   vpad, política de rumble e volume do alto-falante — as três seções
        #   que esta rota já perdeu uma vez, e que a fábrica agora garante;
        # - PERFIL-GUARDA-O-MIC-01 (18/08/2026): o volume do microfone volta
        #   com o perfil, e o mudo NÃO — ele é do controle, e ativação de
        #   perfil nenhuma o escreve (O-MUDO-E-DO-CONTROLE-01).
        #
        # O `mode_applier` vai EMBRULHADO, e o embrulho é a nota datada da
        # decisão que estava aqui: a FEAT-PROFILE-MODE-01 tirou o applier
        # inteiro porque um `last_profile` com `mode.kind=native` seria
        # religado na hora (o `_native_mode` já é False quando chegamos
        # aqui — `set_native_mode` o zera antes do reapply), e sair do
        # nativo viraria um laço. Aquilo continua verdade e continua
        # barrado; o que não se justifica é o preço colateral — perder
        # `gamepad`/`desktop` e a reversão do modo por causa do caso
        # `native`. O embrulho barra SÓ o `native`, e é o único desvio
        # NOMEADO que a fábrica aceita.
        #
        # `getattr` no embrulho pelo mesmo motivo das outras rotas
        # (`subsystems/autoswitch.py`, `subsystems/ipc.py`): este método é
        # chamado desligado da instância por dublês da suíte, e um atributo
        # ausente não pode derrubar a saída do Modo Nativo — sem o applier,
        # a seção volta a ser ignorada, que é o comportamento histórico.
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
        """`apply_profile_mode` menos o `kind="native"` (item 6 da leva de 05/08).

        Usado SÓ pelo `_reapply_last_profile`, que roda ao DESLIGAR o Modo
        Nativo. Religar o nativo aqui seria desfazer o gesto que acabou de
        acontecer — `set_native_mode(False)` já zerou `_native_mode`, então o
        applier veria "nativo desligado, o perfil pede nativo" e o ligaria de
        volta no mesmo instante. É a razão pela qual a FEAT-PROFILE-MODE-01
        tirou o applier inteiro desta rota; a diferença é que agora só o caso
        `native` paga.

        As demais seções de `mode` seguem: `gamepad` devolve a máscara/co-op do
        perfil, `desktop` limpa, e `mode=None` reverte o que outro perfil tinha
        ligado. `IGNORADO_GESTO_DELA` é o estado certo do vocabulário — a
        decisão já é dela, e é mais específica que o que o perfil pede.
        """
        if getattr(mode, "kind", None) == "native":
            logger.info(
                "profile_mode_skipped_saida_do_nativo",
                profile=getattr(profile, "name", None),
            )
            return IGNORADO_GESTO_DELA
        return self.apply_profile_mode(mode, profile=profile, origin=origin)

    def _zero_rumble_motors(self) -> None:
        """Zera os motores ao SAIR de um modo (HARM-16). Thin wrapper."""
        from hefesto_dualsense4unix.daemon.subsystems.rumble import (
            zero_motors_on_mode_exit,
        )

        zero_motors_on_mode_exit(self)

    def _restore_emulation_from_stash(self) -> None:
        """Restaura a emulação capturada antes do Modo Nativo (FEAT-NATIVE-MODE-01).

        Gamepad tem precedência sobre mouse (mesma regra do boot: jogar = controle
        vai pro jogo). Roda DEPOIS de `_reapply_last_profile` para vencer uma seção
        mouse do perfil (o estado pré-nativo da usuária manda).
        BUG-NATIVE-DESTROYS-GAMEPAD-01.
        """
        stash = getattr(self, "_native_emu_stash", None) or {}
        g = stash.get("gamepad") or [False, None]
        m = stash.get("mouse") or [False, None, None]
        if g[0]:
            with contextlib.suppress(Exception):
                # O modo é o do dono da sessão (O-MODO-XBOX-NAO-E-QUEDA-02): a
                # volta do Modo Nativo não escolhe caminho.
                self.set_gamepad_emulation(
                    True,
                    g[1],
                    origin="profile",
                    caminho=_caminho_do_dono(self, "saida_do_modo_nativo"),
                )
        elif m[0]:
            with contextlib.suppress(Exception):
                self.set_mouse_emulation(
                    True, m[1], m[2], origin="profile"
                )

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
            # ORIGEM-QUE-MENTE-01: aplicar config nova é reconciliação.
            self.set_mouse_emulation(
                new_config.mouse_emulation_enabled,
                speed=new_config.mouse_speed,
                scroll_speed=new_config.mouse_scroll_speed,
                origin="profile",
            )
        if old.keyboard_emulation_enabled != new_config.keyboard_emulation_enabled:
            if new_config.keyboard_emulation_enabled:
                self._start_keyboard_emulation()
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
        """Liga/desliga emulação de mouse e atualiza velocidades. Usado pelo IPC.

        BUG-PROFILE-MOUSE-KILLS-GAMEPAD-01: `origin` distingue o gesto MANUAL
        (IPC/GUI/CLI/hotkey — default, preserva todos os callers) da aplicação
        por PERFIL (`apply_profile_mouse`). Manual carimba `_emu_manual_ts`,
        travando o applier de perfil por `MANUAL_PROFILE_LOCK_SEC`.
        """
        from hefesto_dualsense4unix.daemon.subsystems.mouse import (
            start_mouse_emulation,
            stop_mouse_emulation,
        )

        if origin == "manual":
            self._emu_manual_ts = time.monotonic()
        # A FAIXA TEM DONO desde 01/09/2026 — `integrations/uinput_mouse.py`.
        # Os quatro `min()` desta classe eram literais, e a tela da aba
        # Navegação escrevia um terceiro par (a dica dizia 'De 1 a 10' nas
        # duas linhas, e nas duas estava errada).
        from hefesto_dualsense4unix.integrations import uinput_mouse as _um

        if speed is not None:
            self.config.mouse_speed = max(
                _um.MOUSE_SPEED_MIN, min(_um.MOUSE_SPEED_MAX, int(speed)))
        if scroll_speed is not None:
            self.config.mouse_scroll_speed = max(
                _um.SCROLL_SPEED_MIN, min(_um.SCROLL_SPEED_MAX, int(scroll_speed)))
        # BUG-EMU-DEVICE-RACE-01: serializa a transição de device (create/destroy)
        # para não colidir com set_gamepad_emulation/outra thread.
        with self._emu_lock:
            if enabled:
                # FEAT-DSX-GAMEPAD-FLAVOR-01: mútua exclusão — ligar o mouse
                # desliga o gamepad virtual (e libera o grab do controle).
                if self._gamepad_device is not None:
                    self._stop_gamepad_emulation()
                ok = start_mouse_emulation(self)
                if ok and self._mouse_device is not None:
                    self._mouse_device.set_speed(
                        mouse_speed=self.config.mouse_speed,
                        scroll_speed=self.config.mouse_scroll_speed,
                    )
                    # FEAT-MOUSE-CURSOR-FEEL-01 (A5): com device JÁ vivo,
                    # start_mouse_emulation retorna cedo sem persistir — re-salva
                    # o flag para que "ligar de novo com speed nova" sobreviva a
                    # restart (no start de verdade a escrita é redundante).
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
        """Aplica a preferência de mouse persistida (HARM-06). Retorna se ligou.

        É o que faz "Controlar o PC" ser um modo de verdade, e não só o
        desligar dos outros dois: entrar nele devolve o cursor conforme a última
        escolha da usuária. Sem isto o controle ficava sem função NENHUMA até
        alguém achar a aba Mouse.

        Nunca configurada (flag ausente) liga por default — a alternativa é o
        controle mudo. "Desligado de propósito" é respeitado, e é por isso que
        `load_mouse_preference` distingue os dois casos.

        A leitura mora aqui, no daemon, porque é ele quem grava a preferência —
        um segundo leitor na GUI seria um segundo dono do mesmo conceito.
        """
        from hefesto_dualsense4unix.utils.session import load_mouse_preference

        pref, speed, scroll_speed = load_mouse_preference()
        if pref is None:
            pref = True
        # ORIGEM-QUE-MENTE-01: restaurar preferência salva é reconciliação.
        ok = self.set_mouse_emulation(pref, speed, scroll_speed, origin="profile")
        logger.info("mouse_preference_restored", enabled=pref, ok=ok)
        return bool(pref and ok)

    def _perfil_do_arranjo(self) -> Any | None:
        """O perfil ATIVO carregado do disco, ou ``None`` — nunca levanta.

        Quem responde "em que perfil estamos" é
        `profiles.manager.nome_do_perfil_que_grava`, o MESMO resolvedor que o
        clique no chip e o PS + R3 usam para GRAVAR o modo. Um segundo
        resolvedor aqui seria um segundo dono de *"que perfil está valendo"* —
        e a casa já pagou por isso.

        O caminho do arquivo NUNCA é escrito aqui: o nome sai do
        `store.active_profile` e o carregador é o do pacote de perfis.
        """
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
    ) -> dict[str, str]:
        """Carrega no aparelho o que a aba Navegação gravou no perfil ATIVO.

        POINT-AND-CLICK-01 (17/09/2026), pela ordem dela olhando a aba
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
        supressão. *A escolha dela morria antes do aparelho* — aqui pela
        variante mais cara: o produto perguntava ao arquivo de sessão quando
        devia perguntar ao perfil.

        **NÃO REIMPLEMENTA NADA.** As teclas e os botões vão pelo MESMO
        aplicador que `ProfileManager.activate` já injeta —
        `ProfileManager.apply_keyboard`, `ProfileManager.apply_button_actions`.
        E NÃO chama `activate()`: aquele caminho termina em `profile_switch`, o
        daemon reaplica o perfil INTEIRO, e a barra de luz que ela DESLIGOU
        acende de novo sem nada na tela dizer que ia acontecer (medido em 03/09,
        `a03_gatilhos._gravar_so_o_gatilho`).

        A ORDEM DAS SEÇÕES, e ela não é arbitrária:

        1. **mouse** — ENTRAR NA NAVEGAÇÃO LIGA O MOUSE, pelas duas portas (o
           chip e o PS + R3), com as velocidades do perfil, ou da flag de
           sessão quando o perfil não tem a seção. É a
           D-2909-A-NAVEGACAO-LIGA-O-MOUSE (O-MOUSE-SEGUE-A-NAVEGACAO-01,
           29/09/2026): o chip obedecia ao ``mouse.enabled`` do perfil, e o
           ``{false, 6, 1}`` que ele lia tinha a forma do estado vivo copiado,
           não de uma escolha dela — ela entrou no modo «controle vira mouse»
           e o cursor não andou. O PS + R3 ligava pelo socorro
           (``forcar_mouse``), e as duas portas faziam o contrário uma da
           outra. O ``enabled`` do perfil segue valendo na ATIVAÇÃO de um perfil
           que diz Navegação (:meth:`apply_profile_mouse`), e enquanto ela
           estiver na Navegação.
        2. **key_bindings** e **button_actions** — o teclado virtual recebe o
           que ela escreveu, com os mesmos `botoes_calados`.
        3. **teclado_emulado** — `schema.resolver_teclado_emulado` é a
           precedência PURA da T14 (24/08/2026), escrita, testada e até hoje
           **sem um único chamador de ativação real**. Ligá-la aqui é o lugar
           certo: é o único ponto do produto em que o teclado emulado tem
           contexto.
        4. **supressão** — ``set_emulation_suppressed(False)``, o que o PS + R3
           já faz. É ela que gateia o dispatch de mouse/teclado no laço do poll:
           sem derrubá-la a ponte sobe MUDA. O ``suppress_desktop_emulation`` do
           perfil **não** é aplicado por aqui — quem responde por ele é
           :meth:`apply_profile_suppression` na ATIVAÇÃO, com o lock manual de
           30 s, e um segundo escritor faria os dois discordarem.

        O TECLADO NÃO É RELIGADO PELA ENTRADA
        (D-2909-A-NAVEGACAO-NAO-RELIGA-O-TECLADO): ele tem uma lista dona dele
        (a «Função do teclado» da aba Navegação), e o «Desativado» dela é
        escolha legítima. O item 3 acima segue a precedência da T14.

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
        :meth:`gravar_o_modo_escolhido`. A ``origin`` não serve de sinal: ela é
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
        relatorio: dict[str, str] = {}
        profile = self._perfil_do_arranjo()
        secao_mouse = getattr(profile, "mouse", None) if profile is not None else None

        # A ENTRADA LIGA O MOUSE (D-2909-A-NAVEGACAO-LIGA-O-MOUSE). Um ramo só:
        # as velocidades do perfil, e sem a seção as da flag de sessão — o
        # recuo que já existia, e nunca um segundo default digitado aqui.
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
        # Lido do device, e nunca do pedido. Por `getattr`, porque o método
        # promete não levantar.
        mouse_vivo = bool(
            getattr(self.config, "mouse_emulation_enabled", False)
            and getattr(self, "_mouse_device", None) is not None
        )

        if profile is not None:
            try:
                from hefesto_dualsense4unix.profiles.manager import ProfileManager

                # OS MESMOS PROVIDERS DO RESTORE DE BOOT (`connection.py`): o
                # device é resolvido NA HORA, porque o teclado sobe depois do
                # IPC e é recriado a cada reconexão. Nenhum applier de emulação
                # vai injetado — o mouse já foi tratado acima, e injetá-lo aqui
                # criaria o segundo escritor da mesma seção.
                gerente = ProfileManager(
                    controller=self.controller,
                    store=self.store,
                    keyboard_device_provider=lambda: getattr(
                        self, "_keyboard_device", None
                    ),
                    mouse_device_provider=lambda: getattr(self, "_mouse_device", None),
                )
                gerente.apply_keyboard(profile, relatorio=relatorio)
                gerente.apply_button_actions(profile, relatorio=relatorio)
            except Exception as exc:
                relatorio["keyboard"] = "falhou"
                logger.warning("arranjo_do_desktop_teclas_falharam", err=str(exc))
        else:
            relatorio["keyboard"] = "ignorado_sem_perfil"

        try:
            from hefesto_dualsense4unix.profiles.schema import (
                resolver_teclado_emulado,
            )
            from hefesto_dualsense4unix.utils.session import (
                load_keyboard_preference,
            )

            flag = load_keyboard_preference()
            if flag is None:
                flag = bool(self.config.keyboard_emulation_enabled)
            desejado = resolver_teclado_emulado(profile, bool(flag))
            self.set_keyboard_emulation(bool(desejado), persist=False)
            relatorio["teclado_emulado"] = APLICADO
        except Exception as exc:
            relatorio["teclado_emulado"] = "falhou"
            logger.warning("arranjo_do_desktop_teclado_falhou", err=str(exc))

        try:
            self.set_emulation_suppressed(False)
            relatorio["supressao"] = APLICADO
        except Exception as exc:
            relatorio["supressao"] = "falhou"
            logger.warning("arranjo_do_desktop_supressao_falhou", err=str(exc))

        logger.info(
            "arranjo_do_desktop_aplicado",
            profile=getattr(profile, "name", None),
            origin=origin,
            mouse_vivo="ligado" if mouse_vivo else "desligado",
            **relatorio,
        )
        if grava_o_modo:
            self.gravar_o_modo_escolhido(
                "desktop",
                porta=grava_o_modo,
                mouse_ligado=True if mouse_vivo else None,
            )
        return relatorio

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

        Com ``grava`` (a porta da escolha dela), ``mouse.enabled`` e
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

    def set_mouse_speed(
        self,
        speed: int | None = None,
        scroll_speed: int | None = None,
    ) -> bool:
        """Atualiza velocidades da emulação SEM ligar/desligar (speed-only).

        BUG-MOUSE-GUI-SYNC-01 (A4): rota dos sliders da GUI — nunca faz
        start/stop nem CRIA o flag de emulação. Com device vivo aplica na
        hora; sem device só atualiza a config (vale quando ligar). Religar a
        emulação (e matar o gamepad virtual) por slider é impossível aqui.

        FEAT-MOUSE-CURSOR-FEEL-01 (A5): com a emulação JÁ LIGADA, re-persiste
        o flag existente com as velocidades novas — mudança de speed com o
        mouse ligado tem que sobreviver a restart. Com a emulação desligada
        nada é escrito (criar o flag aqui religaria a emulação no boot — a
        regressão exata do A4).
        """
        from hefesto_dualsense4unix.integrations import uinput_mouse as _um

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
        que o mouse dela já estava honestamente desligado. Retorna o estado
        efetivo ao final (o pedido pode falhar por /dev/uinput).

        `persist=False` existe para o restore do boot e para os testes: o
        caminho normal (gesto dela) grava `keyboard_emulation.flag` para que a
        escolha atravesse restart/reboot — era exatamente o que faltava, já que
        o default da config é True e voltava a valer a cada boot.

        NÃO carimba `_emu_manual_ts` (diferente de `set_mouse_emulation`): não há
        applier de perfil para o teclado, então o carimbo só serviria para
        congelar por 30 s a aplicação de modo/mouse de perfil por causa de um
        toggle que nada tem a ver com eles.

        Desligar aqui tira também o teclado virtual do sistema (L3/R3) e as três
        regiões do touchpad — quem chama pela interface tem de dizer isso a ela.
        """
        # BUG-EMU-DEVICE-RACE-01: mesma serialização de set_mouse_emulation —
        # o IPC roda no event loop e o boot/reload na thread do executor.
        with self._emu_lock:
            self.config.keyboard_emulation_enabled = bool(enabled)
            if enabled:
                self._start_keyboard_emulation()
            else:
                self._stop_keyboard_emulation()
            if persist:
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
            # Ligar só é "ok" com device de pé; desligar sempre alcança o estado
            # pedido (`stop_keyboard_emulation` é idempotente e best-effort).
            return ativo if enabled else True

    # ORIGEM-QUE-MENTE-01 (08/08/2026): `origin` NÃO tem default, e é
    # keyword-only. O default antigo era `"manual"`, e isso fazia o daemon
    # ler a AUSÊNCIA de informação como a mão dela — quem esquecesse o
    # parâmetro era promovido a gesto humano.
    #
    # O que isso custou, MEDIDO: com o Ficticio07 aberto e marcado na allowlist
    # do Steam Input, um cliente reconciliando estado chamou o setter sem
    # `origin`; o portão JOGO-01 (`gamepad.py`, `if origin != "manual"`)
    # deixou passar, o gamepad virtual voltou com o grab e o esconde-esconde
    # pulados, e o jogo passou a ver o físico E o virtual. Ela fotografou um
    # "Jogador 3" fantasma. Ver JOGADOR-3-FANTASMA-01.
    #
    # E o ramo `origin == "manual"` ainda carimba `_emu_manual_ts`, que cala
    # o perfil por 30 s: o cliente distraído não só furava o portão como
    # silenciava o autoswitch depois.
    #
    # Sem default, o `mypy` obriga cada chamador a DECLARAR o que é. Silêncio
    # deixa de ser resposta.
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
        sem caminho — vale para o pad e nunca chega ao arquivo global dela.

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

    # ORIGEM-QUE-MENTE-01 (08/08/2026): aqui também sem default. Este é o corpo
    # que atravessa o portão JOGO-01 (`gamepad.py`, `if origin != "manual"`) —
    # deixar `= "manual"` reabriria pela porta de trás a mina que a fachada
    # acima fechou: um chamador distraído promovido a gesto dela, com o jogo da
    # allowlist aberto, e o "Jogador 3" fantasma de volta.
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
        escolha dela (ver `gamepad.start_gamepad_emulation_desfecho`).

        `grava_o_modo` (O-MODO-SE-GRAVA-ONDE-ELE-MUDA-01, 29/09/2026): a porta
        da escolha dela. Ligando, com o desfecho `aplicado` ou `ja_estava`, o
        modo `gamepad` vai ao perfil ativo por :meth:`gravar_o_modo_escolhido`,
        FORA do `_emu_lock` — o disco não segura a próxima troca. O caminho vai
        quando é escolha (`caminho_e_escolha`); sem ele, o do perfil fica.
        `falhou` não grava, porque o aparelho não mudou; e o `ja_estava` grava,
        porque o clique no chip aceso conserta um perfil que divergiu.

        VERDADE-01 (18/08). Devolve o vocabulário `EMU_*` de
        `daemon.subsystems.gamepad`: `"aplicado"`, `"ja_estava"`,
        `"bloqueado_por_jogo"`, `"recusado_steam_input"`, `"falhou"` (pedido de
        ligar) e `"desligado"`/`"ja_estava"` (pedido de desligar).

        A distinção que faltava é `"bloqueado_por_jogo"`: o gate R-04 recusa
        recriar o vpad com jogo aberto e a emulação segue ATIVA com a máscara
        anterior — indistinguível de "aplicou" para quem só lia o bool. Sem ela,
        `apply_profile_mode` dizia `mode=aplicado` sobre uma troca recusada e
        pedia de novo na volta seguinte, num laço que destruía e recriava o vpad
        assim que a autoridade do jogo piscava (journal de 19/08 03:0x).
        """
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
            EMU_APLICADO,
            EMU_DESLIGADO,
            EMU_JA_ESTAVA,
            start_gamepad_emulation_desfecho,
            stop_gamepad_emulation,
        )

        if origin == "manual":
            self._emu_manual_ts = time.monotonic()
            # R-02/C6: gesto manual toma a POSSE do eixo de modo — paridade com
            # `_suppress_from_profile` (set_emulation_suppressed) e
            # `_rumble_policy_from_profile` (mark_rumble_policy_manual), que já
            # faziam isso. Sem esta linha, o carimbo protegia por só 30 s: depois
            # o primeiro perfil sem seção `mode` — quase todos os dela — chamava
            # `set_gamepad_emulation(False, origin="profile")` sobre um vpad que
            # ela tinha ligado na mão.
            self._mode_from_profile = None
            # VERDADE-01: o gesto dela é a palavra mais nova — uma máscara que
            # um perfil deixou adiada não tem mais o que esperar.
            self._esquecer_mascara_adiada("gesto_manual")
        # BUG-EMU-DEVICE-RACE-01: mesma serialização do set_mouse_emulation.
        with self._emu_lock:
            if enabled:
                # HARM-01: a MESMA saída que a GUI já pede no passo 1 do plano
                # dela (`native.mode.set False`) — não uma segunda semântica de
                # "sair do nativo". Quando a GUI manda o passo, este vira no-op
                # (o setter é idempotente). O restore do stash que ele dispara
                # não reentra aqui: `_native_mode` já é False quando roda.
                if self._native_mode:
                    # VERDADE-01: `gesto_de_perfil` vale só para o gate R-04 do
                    # vpad; no eixo do Modo Nativo ele é o que sempre foi —
                    # perfil. Mapear aqui mantém `native_mode_origin` intacto
                    # (é ele que protege o "Jogar direto (Sony)" MANUAL dela).
                    self.set_native_mode(
                        False, origin="manual" if origin == "manual" else "profile"
                    )
                # BT-04(b): `origin` segue até o gate da promoção uinput→uhid —
                # só o gesto manual da usuária recria um vpad degradado; o
                # apply de perfil/autoswitch (a cada troca de janela) nunca.
                # MISC-08 item 3 (2026-07-18): assinatura ANTES do apply — um
                # apply IDÊNTICO (mesmo flavor, mesmo device) não pode custar
                # teardown+respawn de vpad nenhum. Ao vivo, recriar os vpads
                # mid-game invalidou os handles do jogo (a Steam nunca reabriu
                # o hidraw do vpad P1). O `start_gamepad_emulation` já é
                # no-op por (flavor, backend); o guard aqui poupa também o
                # ciclo FORÇADO do co-op (que reescreve player-LEDs via sysfs
                # a cada força — ruído de escrita sem mudança nenhuma).
                device_antes = self._gamepad_device
                desfecho = start_gamepad_emulation_desfecho(
                    self,
                    flavor=flavor,
                    origin=origin,
                    caminho=caminho,
                    caminho_e_escolha=caminho_e_escolha,
                )
                ok = desfecho in (EMU_APLICADO, EMU_JA_ESTAVA)
                # SPRINT-GAME-RUMBLE-01: repropaga a máscara recém-aplicada aos
                # vpads de co-op já criados. Trocar o flavor não muda /dev/input,
                # então o watch do coop não dispara sozinho — force=True roda o
                # ciclo cheio e o teardown por flavor-mismatch recria cada
                # secundário com a nova máscara (senão P2+ ficam no flavor antigo,
                # com rumble morto e prompts divergentes do P1).
                if ok and self._gamepad_device is not device_antes:
                    from hefesto_dualsense4unix.daemon.subsystems.coop import (
                        get_coop_manager,
                    )

                    # A-TRAVA-DO-JOGO-ABERTO-TEM-UM-DONO-01: a origem do pedido
                    # do P1 segue para o juiz do co-op. Um P1 morto que renasce
                    # sozinho com o jogo aberto (origem automática) não leva
                    # junto o secundário VIVO que ficou para trás da máscara.
                    with contextlib.suppress(Exception):
                        get_coop_manager(self).sync(force=True, origem=origin)
                elif ok:
                    # Config efetiva não mudou: nenhum vpad foi recriado e o
                    # co-op segue no ciclo normal (~2s) do poll loop.
                    logger.debug("gamepad_apply_identico_sem_recriacao")
            else:
                # HARM-16: o zero dos motores vem de dentro do stop (parar o
                # vpad é o que deixa o motor sem dono), não de um passo extra.
                # R-07: só gesto manual apaga a preferência em disco. Um perfil
                # sem seção `mode` desligando o gamepad fazia `flag.unlink()` —
                # e no boot seguinte não nascia vpad nenhum, obrigando a religar
                # tudo na mão. O runtime continua desligando; a PREFERÊNCIA
                # sobrevive.
                tinha_device = self._gamepad_device is not None
                stop_gamepad_emulation(self, persist=(origin == "manual"))
                # Desligar é sempre alcançado (o stop é idempotente): o desfecho
                # só separa "parei o vpad que existia" de "já não havia vpad".
                return EMU_DESLIGADO if tinha_device else EMU_JA_ESTAVA
        # O APARELHO PRIMEIRO, O PERFIL DEPOIS, e fora do lock.
        if grava_o_modo and ok:
            self.gravar_o_modo_escolhido(
                "gamepad",
                caminho=caminho if caminho_e_escolha else None,
                porta=grava_o_modo,
            )
        return desfecho

    def gravar_o_modo_escolhido(
        self,
        kind: str,
        *,
        caminho: str | None = None,
        porta: PortaQueGrava,
        mouse_ligado: bool | None = None,
    ) -> str | None:
        """O modo que ela escolheu vai ao perfil ATIVO. Devolve o nome, ou None.

        O-MODO-SE-GRAVA-ONDE-ELE-MUDA-01 (29/09/2026): QUEM TROCA O MODO GRAVA O
        MODO. A escolha feita pelo chip da aba Jogar era gravada pela janela,
        depois da resposta: com quatro controles a troca leva ~2,9 s, a janela
        desiste aos 2,0 s, e o modo nunca chegava ao perfil — o Freestyle dela
        seguiu em Xbox depois do «Sony DualSense» das 01:43 de 29/09. O PS + R3
        gravava no daemon, e o cartão também. Agora há um escritor só, aqui, e
        os três setters do modo o chamam depois do aparelho, só quando a porta
        diz que é escolha dela (`grava_o_modo`).

        O perfil é o de :func:`manager.nome_do_perfil_que_grava` (o ativo: com o
        Freestyle ligado, o Freestyle; desligado, o do jogo que vale ou a
        escolha dela; «sem escolha», nenhum), e a regra da seção é a do dono,
        :func:`manager.secao_do_modo_com_o_caminho`: o modo não escreve a
        máscara, e nada mudou, nada se grava. `porta` vai ao `profile_salvo`.

        `mouse_ligado` (O-MOUSE-SEGUE-A-NAVEGACAO-01): a entrada na Navegação
        grava, na MESMA gravação, o ``mouse.enabled`` que ela deixou de pé,
        pela regra do dono (`manager.secao_do_mouse_da_navegacao`), com as
        velocidades vivas quando o perfil não tinha a seção.

        NUNCA LEVANTA: o aparelho já trocou, e um `.json` ilegível não pode
        transformar a troca em recusa.
        """
        from hefesto_dualsense4unix.profiles.manager import (
            gravar_o_modo_no_perfil_ativo,
            nome_do_perfil_que_grava,
        )

        try:
            nome = nome_do_perfil_que_grava(
                getattr(getattr(self, "store", None), "active_profile", None)
            )
            # As velocidades vivas só entram quando há mouse a gravar: a troca
            # de pad não lê a seção do mouse, e não depende dela.
            velocidades = (
                (self.config.mouse_speed, self.config.mouse_scroll_speed)
                if mouse_ligado is not None
                else None
            )
            salvo = gravar_o_modo_no_perfil_ativo(
                nome,
                kind=kind,
                caminho=caminho,
                porta=porta,
                mouse_ligado=mouse_ligado,
                velocidades=velocidades,
            )
        except Exception as exc:
            logger.warning(
                "modo_escolhido_nao_gravou", kind=kind, porta=porta, err=str(exc)
            )
            return None
        return getattr(salvo, "name", None)

    def vestir_a_mascara_do_aparelho(self, uniq: str) -> str:
        """A máscara que o cartão acabou de gravar passa a valer COM O VPAD DE PÉ.

        MODO-DE-CONEXAO-01, §D.6 (13/09/2026). Medido pelo estudo da sprint: o
        `gamepad.mask.set` gravava o registro e o perfil e **não recriava o
        vpad** — o cartão acendia «Xbox 360» e o jogo continuava recebendo o
        DualSense; e reativar o perfil também não recriava, porque
        `apply_profile_mode` compara o `mode.gamepad_flavor`, não a máscara
        efetiva. Nada aplicava a máscara do cartão com o jogo aberto, e a regra
        dela é *"eles precisam funcionar durante o jogo"*.

        O ATO MORA AQUI, e o handler só o chama: a máscara é gesto dela, logo
        `origin="manual"` — a origem que a trava R-04 deixa passar com o jogo
        aberto. O P1 é o vpad desta classe (`start_gamepad_emulation_desfecho`,
        que compara a máscara efetiva e só recria se ela mudou); os outros são
        do co-op, e o ciclo FORÇADO recria só quem ficou para trás
        (`external_mask.vpad_ficou_para_tras`).

        Devolve o desfecho `EMU_*` do P1, ``"coop"`` para um secundário, ou
        ``""`` quando não há vpad de pé — e aí nada é ligado: escolher máscara
        não liga o Hefesto.
        """
        from hefesto_dualsense4unix.daemon.subsystems.external_mask import (
            mesma_identidade,
        )
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import primary_identity

        if not (
            self.config.gamepad_emulation_enabled and self._gamepad_device is not None
        ):
            return ""
        if mesma_identidade(uniq, primary_identity(self)):
            # O cartão escolhe MÁSCARA, e o modo segue o do dono da sessão
            # (O-MODO-XBOX-NAO-E-QUEDA-02, 28/09/2026): até aqui o start sem
            # caminho limpava o slot, e o Xbox da sessão voltava DualSense com
            # um clique no cartão.
            return self.set_gamepad_emulation_desfecho(
                True,
                origin="manual",
                caminho=_caminho_do_dono(self, "mascara_do_cartao"),
                caminho_e_escolha=False,
            )
        from hefesto_dualsense4unix.daemon.subsystems.coop import get_coop_manager

        # A-TRAVA-DO-JOGO-ABERTO-TEM-UM-DONO-01: a máscara do cartão (ou do
        # PS + L3) de um secundário é gesto dela, e o dono da trava diz a
        # linha de quem recriou com o jogo aberto.
        with contextlib.suppress(Exception):
            get_coop_manager(self).sync(force=True, origem="manual")
        return "coop"

    def set_coop_enabled(
        self,
        enabled: bool,
        *,
        origin: Literal["manual", "profile"],
    ) -> bool:
        """Liga o co-op local (FEAT-DSX-COOP-LOCAL-01). Usado pelo IPC.

        Reconcilia na hora: ligar sobe os jogadores secundários (se gamepad on +
        2+ controles). Retorna o estado efetivo de `coop_enabled`.

        COOP-SEM-INTERRUPTOR-01 (06/08/2026) — NOTA DATADA: o ramo `False` desta
        função ficou INALCANÇÁVEL pelas superfícies de comando. `coop.set` recusa
        `enabled:false` antes de chegar aqui (é lá que mora a política, com a
        razão legível), o perfil parou de governar o campo e a CLI explica em vez
        de desligar. O ramo continua escrito porque o setter é o mecanismo — e
        porque a suspensão legítima do co-op (Steam Input) NÃO passa por ele:
        ela chama `CoopManager.disable()` direto, sem tocar na flag, e é isso que
        faz o co-op voltar sozinho quando o jogo fecha.

        A persistência virou lápide junto: `save_coop_enabled` não grava mais
        opt-out nenhum (só apaga o que versão antiga deixou).
        """
        self.config.coop_enabled = bool(enabled)
        if origin == "manual":
            self._emu_manual_ts = time.monotonic()
            # R-02/C6: idem `set_gamepad_emulation` — o co-op é parte do mesmo
            # eixo do modo, então ligá-lo na mão também toma a posse.
            self._mode_from_profile = None
            # FEAT-COOP-DEFAULT-ON-01: só gesto MANUAL persiste a escolha —
            # perfil ligando/desligando co-op não pode virar opt-out da usuária.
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
        que sem ela alimenta o cursor em vez do jogo.

        Backend sem a API (fake/legado) ou payload estranho devolve 0: na
        dúvida, não há segundo controle e nada liga sozinho.
        """
        describe = getattr(self.controller, "describe_controllers", None)
        if not callable(describe):
            return 0
        try:
            infos = describe()
        except Exception as exc:  # nunca derrubar o poll loop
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
           por tique depois que a automação agiu ou que ela mesma ligou);
        2. **preferência persistida** — `load_gamepad_preference` distingue
           "nunca decidiu" de "DESLIGOU de propósito" (AUTO-01.1 no
           `utils.session`). Qualquer decisão gravada — ligada ou desligada —
           tira a automação de cena para sempre; ela existe só para quem nunca
           disse nada. Sem essa distinção, o "Controlar o PC" que ela acabou de
           escolher voltaria a ser "Jogar pelo Hefesto" em ~2 s;
        3. **lock de gesto manual (30 s)** — invariante forte do projeto: gesto
           dela cria trava de 30 s e nada reverte nesse período. Aqui o pedido
           apenas ESPERA (o tick lento repete, e ele entra quando o lock
           vencer), como no `aplicar_modo_jogo_padrao`;
        4. **Modo Nativo** — o controle está SOLTO para o jogo de propósito;
        5. **emulação de mouse VIVA** — ela está usando o controle como mouse
           agora (modo desktop, ou perfil com seção `mouse`). Ligar o vpad aqui
           derrubaria o mouse pela exclusão mútua e, no tique seguinte, o perfil
           o religaria: um flap sem fim entre cursor e vpad. Dois controles na
           mesa não são autorização para arrancar o cursor da mão dela;
        6. **um controle só** — nada a fazer.

        Chama com `origin="profile"` de propósito: NÃO é gesto dela, então não
        carimba `_emu_manual_ts` (não trava perfil nenhum por 30 s) e **não
        persiste** preferência (R-07 — só o gesto manual escreve em disco). A
        automação fica fora do disco por construção: se ela desligar depois, o
        opt-out vale para sempre; se nunca mexer, o daemon reavalia a cada boot.

        Retorno: o vocabulário de `APLICADO`/`ADIADO_LOCK_MANUAL`/`IGNORADO_*`,
        com o log deduplicado por estado (`_gamepad_multi_log`) — o pedido chega
        a cada 2 s e não pode virar enxurrada no journal.
        """
        from hefesto_dualsense4unix.daemon.state_store import (
            MANUAL_PROFILE_LOCK_SEC,
        )
        from hefesto_dualsense4unix.utils.session import load_gamepad_preference

        if self.config.gamepad_emulation_enabled and self._gamepad_device is not None:
            return APLICADO
        preferencia, _flavor = load_gamepad_preference()
        if preferencia is not None:
            return self._log_gamepad_multi(
                IGNORADO_GESTO_DELA,
                "ligada" if preferencia else "desligada_de_proposito",
                0,
            )
        if time.monotonic() - self._emu_manual_ts < MANUAL_PROFILE_LOCK_SEC:
            return self._log_gamepad_multi(
                ADIADO_LOCK_MANUAL, "gesto_manual_recente", 0
            )
        if self._native_mode or self.store.native_mode_active:
            return self._log_gamepad_multi(IGNORADO_GESTO_DELA, "modo_nativo", 0)
        if self._mouse_device is not None:
            return self._log_gamepad_multi(IGNORADO_GESTO_DELA, "mouse_em_uso", 0)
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
        """Loga o estado do auto-ligar do gamepad 1x por episódio (AUTO-01.1).

        Mesmo padrão — e mesma razão — do `_log_modo_jogo_padrao`: o pedido roda
        no tick lento (~2 s) e, sem a dedup, uma espera de 30 s pelo lock de
        gesto manual viraria 15 linhas no journal, e "ela desligou de propósito"
        viraria uma linha a cada 2 s para sempre.
        """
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
    ) -> bool:
        """Liga/desliga a supressão da emulação de mouse/teclado (modo jogo).

        FEAT-EMULATION-GAMEMODE-LONGPRESS-01. `value=None` faz toggle; caso
        contrário, define explicitamente. Os devices uinput permanecem vivos —
        só o despacho no poll loop é pulado, e os hotkeys continuam ativos.
        Notifica o usuário e retorna o novo estado (True = emulação suprimida).

        FEAT-POINT-AND-CLICK-01: `origin` distingue o gesto MANUAL da usuária
        (hotkey/IPC/GUI — default, preserva todos os callers existentes) da
        aplicação por PERFIL (`apply_profile_suppression`). Toggle manual
        carimba `_suppress_manual_ts` e zera `_suppress_from_profile` — a
        partir daí perfis não revertem a escolha (ver
        `apply_profile_suppression`).
        """
        from hefesto_dualsense4unix.integrations.desktop_notifications import (
            notify_emulation_suppressed,
        )

        new_state = (not self._emulation_suppressed) if value is None else bool(value)
        self._emulation_suppressed = new_state
        if origin == "manual":
            self._suppress_manual_ts = time.monotonic()
            self._suppress_from_profile = False
        if new_state:
            # FEAT-EMULATION-GAMEMODE-FLUSH-01: ao suprimir, solta tudo que estiver
            # pressionado nos devices virtuais — senão um modificador (ex.: Meta de
            # 'options' no PS+Options) fica preso, já que o poll loop para de
            # despachar e nunca envia o release.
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
           `ficticio07_nativo` do disco dela) criava um estado do qual nenhum
           outro catch-all conseguia sair.
        3. **desired=False** — LIBERA a supressão apenas se ela veio de perfil
           (`_suppress_from_profile`). Supressão de origem manual (lock já
           expirado, sem perfil que a adotasse) permanece intocada: quem ligou
           na mão, desliga na mão.

        R-03 (auditoria 23/07): `origin` é a origem da ATIVAÇÃO do perfil
        (`ProfileManager.activate`), não a do toggle. Com ``origin="manual"``
        (profile.switch pela GUI/CLI ou PS+D-pad) o item 1 é FURADO e o carimbo
        é consumido: escolher um perfil na mão é gesto MAIS NOVO que o modo-jogo
        que ela alternou segundos antes. Retorno: ver o vocabulário em
        `APLICADO`/`ADIADO_LOCK_MANUAL`/`IGNORADO_*`.
        """
        from hefesto_dualsense4unix.daemon.state_store import (
            MANUAL_PROFILE_LOCK_SEC,
        )

        now = time.monotonic()
        if origin == "manual":
            if now - self._suppress_manual_ts < MANUAL_PROFILE_LOCK_SEC:
                logger.info(
                    "profile_suppression_lock_furado_por_gesto_manual",
                    desired=desired,
                    profile=getattr(profile, "name", None),
                )
            # Consome o carimbo: sem isto, a supressão que ESTE perfil vai
            # ligar/liberar travaria o perfil seguinte por mais 30 s.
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
        if desired:
            # PERFIL-REESCRITO-NA-PARTIDA-01 (leva de 05/08), item 2: a
            # supressão era uma armadilha de MÃO ÚNICA. Só o ramo que LIBERA
            # tinha o gate de catch-all (logo abaixo, R-02); o ramo que LIGA
            # aceitava a ordem de qualquer perfil — inclusive de um catch-all,
            # que por definição chegou porque NENHUMA regra casou.
            #
            # O resultado está no disco dela hoje: `ficticio07_nativo` é catch-all
            # e tem `suppress_desktop_emulation: true`. Ele LIGA a supressão de
            # mouse/teclado; e como nenhum outro catch-all tem autoridade para
            # liberar, o estado não sai mais — a emulação de desktop fica morta
            # até um gesto manual dela ou um perfil ESPECÍFICO aparecer.
            #
            # A cura é a simetria, e ela vale nas duas leituras: se ausência de
            # regra não é ordem para LIBERAR, também não é ordem para LIGAR.
            #
            # NOTA DATADA — 09/08/2026 (MODO-JOGO-VONTADE-DELA-01). Este gate
            # deixou de ser só a cura do disco de 05/08: ele virou a CONDIÇÃO de
            # uma entrega da janela. Até hoje a aba Emulação RECUSAVA guardar
            # `suppress: true` num perfil catch-all, e a recusa se justificava
            # por escrito com a ausência deste gate — mas ele já existia desde
            # 05/08, e a janela nunca foi avisada. Decisão dela em 09/08 ("a
            # vontade na GUI prevalece sempre"): o gesto dela passa a ser
            # guardado, porque cinco dos perfis dela são catch-all e para ela
            # isso era "liguei e não ficou salvo". Consequência: a partir de
            # hoje há `suppress: true` em catch-all no disco dela DE PROPÓSITO,
            # e quem impede aquilo de virar mouse e teclado suspensos no
            # desktop, em toda ativação (o restauro do boot inclusive), são
            # estas seis linhas. Arrancá-las devolve o alçapão, agora com mais
            # arquivos para abri-lo — a mordida está em
            # `test_modo_jogo_a_vontade_dela_prevalece.py`.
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
        elif self._emulation_suppressed and self._suppress_from_profile:
            # R-02: mesma regra do modo — LIBERAR a supressão é uma decisão, e
            # um catch-all não tem autoridade para tomá-la. Sem esta guarda, o
            # `vitoria` (suppress=False, o default) soltava a emulação de
            # desktop dentro do jogo: o mouse/teclado emulado voltava a
            # disputar com o jogo enquanto ela jogava.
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

    def _furar_lock_de_emulacao(self, secao: str, *, agora: float) -> None:
        """R-03: consome o carimbo de gesto manual da EMULAÇÃO (`_emu_manual_ts`).

        Chamado pelos appliers quando a ativação veio com ``origin="manual"`` —
        `profile.switch` (GUI/CLI/applet) ou o ciclo por PS+D-pad. A regra é de
        ORDEM, não de hierarquia: o lock existe para o perfil não sequestrar o
        que ela acabou de fazer na mão; quando o gesto mais novo é justamente
        "ative este perfil", o perfil É a vontade dela e furar o lock é o certo.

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
        """Aplica a seção `mouse` de um perfil recém-ativado (BUG-PROFILE-MOUSE-
        KILLS-GAMEPAD-01). Injetado como `mouse_applier` nas rotas de ativação
        (IPC switch, autoswitch, hotkey de ciclo). NÃO é usado no restore do
        boot (lá os flags persistidos governam — ver connection.py).

        Semântica (espelha `apply_profile_suppression`):

        1. **Lock manual** — se a usuária mexeu na emulação (mouse OU gamepad)
           manualmente há menos de `MANUAL_PROFILE_LOCK_SEC`, o perfil NÃO toca
           no estado: não sequestra um gamepad virtual ligado na mão no meio do
           jogo (o bug original: focar um ScummVM matava o gamepad).
        2. **Idempotente** — só chama `set_mouse_emulation` quando o estado
           muda; com o mouse já no estado desejado e ligado, atualiza apenas as
           velocidades (evita destruir/recriar o device a cada tick do
           autoswitch e o tear-down repetido do gamepad).
        3. `origin="profile"` — não re-carimba o lock manual. (O `origin` do
           parâmetro é outro eixo: é a origem da ATIVAÇÃO do perfil — R-03.)

        R-03: ativação com ``origin="manual"`` FURA o item 1 e consome o carimbo
        (`_furar_lock_de_emulacao`). Retorno: vocabulário `APLICADO`/
        `ADIADO_LOCK_MANUAL`.

        SÓ O PERFIL QUE DIZ NAVEGAÇÃO OPINA SOBRE O LIGA/DESLIGA —
        O-MOUSE-SEGUE-A-NAVEGACAO-01 (29/09/2026), commit 1. O `profile` vem do
        `ProfileManager.apply_emulation`, como o do `mode_applier`. Com
        ``mode.kind == "desktop"`` o ``enabled`` vale, como sempre. Com qualquer
        outro perfil (de pad, de Nativo, ou sem `mode`) só as velocidades
        entram: fora da Navegação quem desliga o mouse é a exclusão mútua do
        modo, e dentro dela um perfil sem opinião de modo não tem autoridade
        para desligá-lo (a regra do R-02 para o modo, aplicada ao mouse). Era o
        pad que renascia: o Freestyle com ``mouse.enabled: true`` e
        ``kind: gamepad`` ligava o mouse, a exclusão mútua derrubava o pad, e o
        `mode_applier` logo depois o levantava de novo, com o co-op recriando
        os secundários. ``profile=None`` (chamador direto, dublê) é o
        comportamento de antes.

        A PALAVRA DO RETORNO NÃO MUDA: a aba Perfis lê qualquer outra como seção
        que não entrou (`profiles_actions.relato_da_ativacao`). O que aconteceu
        com o liga/desliga vai ao diário, em `profile_mouse_aplicado`.

        VELOCIDADE ``None`` é o perfil que diz Navegação e não tem a seção
        `mouse` (commit 2): ele liga, como a entrada pelo chip, com as
        velocidades da flag de sessão (`_velocidades_ou_as_da_sessao`).
        """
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
        if profile is not None and not _o_perfil_diz_navegacao(profile):
            self.set_mouse_speed(speed=speed, scroll_speed=scroll_speed)
            logger.info(
                "profile_mouse_aplicado", liga_desliga="nao_opina", profile=nome
            )
            return APLICADO
        # BUG-PROFILE-MOUSE-IDEMPOTENT-STALE-CONFIG-01: o estado REAL de "ligado"
        # é config E device vivo. No boot, run() seta config=True do flag ANTES do
        # start; se start_mouse_emulation falha (uinput indisponível no boot),
        # fica config=True/_mouse_device=None. Confiar só na config faria o ramo
        # idempotente pular a (re)criação e o mouse nunca ligaria apesar do perfil
        # pedir. Checar o device restaura a auto-recuperação por ativação de perfil.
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
        """False quando o perfil é catch-all (`MatchAny` ou criteria vazio).

        R-02 (auditoria 23/07). Um catch-all não é "o perfil deste app": é o
        que sobra quando NENHUMA regra casou. Tratar a ausência de opinião dele
        como ordem de reverter era o que desligava o vpad no meio da partida do
        Jogo Fictício 11 — jogo sem perfil próprio cai no `vitoria`, que tem
        `mode=null`, e o ramo de reversão executava
        `set_gamepad_emulation(False, origin="profile")` com o jogo em foco.

        `getattr` defensivo: os dublês de teste injetam appliers e perfis
        parciais, e a ausência do atributo não pode virar exceção no meio de
        uma ativação. Na dúvida (sem `match` legível) o perfil é tratado como
        SEM opinião — fail-safe: não derruba o modo da usuária.
        """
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
        CLIENTE (`steam`) respondia `False`. Como o perfil de desktop dela casa
        com `steam` no `window_class`, alternar para a Steam no meio da partida
        autorizava a reversão de modo e **destruía o vpad**; o jogo, que já
        tinha enumerado aquele nó, ficava com um descritor órfão e um controle
        que não se mexe.

        Medido em 17/08 com par fechado, mesma máquina, mesmo minuto::

            profile activate "Ficticio04"  ->  /dev/hidraw4 NASCE
            profile activate "Navegação"    ->  /dev/hidraw4 SOME

        A pergunta desta guarda nunca foi "isto é um jogo?", e sim "reverter
        para desktop AGORA seria absurdo?". Com um jogo aberto atrás dela, a
        janela da Steam é o lugar mais comum de se estar durante a partida —
        conferir um preço, ler uma conquista — e reverter ali é absurdo pelo
        mesmo critério que já protegia o `steam_app_<id>`.

        **O preço, e ela decidiu pagá-lo (17/08):** com a Steam em foco, o modo
        vindo de PERFIL não reverte, mesmo sem jogo nenhum atrás. Na prática
        isso mantém o vpad de pé enquanto ela navega na Steam, que é o estado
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
        # **O TERCEIRO DEGRAU: O JOGO QUE NÃO É DA STEAM — 21/09/2026,
        # LANCADOR-AGNOSTICO-01, ordem dela.** *"O PROJETO E SUAS FEATURES
        # DEVEM FUNCIONAR INDEPENDENTE DO LANÇADOR SER STEAM. QUALQUER OUTRO
        # LANÇADOR O FUNCIONAMENTO SEGUE IGUAL."*
        #
        # Os dois degraus acima respondem `False` para um jogo NATIVO Linux do
        # Heroic ou do Lutris, e para toda ROM de emulador. E o que esse
        # `False` custa está medido logo acima, na VPAD-NA-JANELA-DA-STEAM-01:
        # com ele, um perfil de desktop pode reverter o modo e **destruir o
        # vpad no meio da partida** — o jogo fica com um descritor órfão e um
        # controle que não se mexe.
        #
        # O jogo lançado por `umu` (Heroic/Lutris/Bottles com Proton) já cai no
        # PRIMEIRO degrau, porque anuncia `steam_app_<N>`; este degrau é para o
        # resto, e a pergunta que ele faz é a que sempre interessou: **«esta
        # janela é de um jogo que ela TEM?»**, sem mencionar lançador nenhum.
        #
        # O catálogo é o mesmo que a aba Perfis consulta, e é memoizado por
        # assinatura de biblioteca — não há leitura de disco por tique.
        # NUNCA LEVANTA: quem chama decide operação de vpad, e o lado seguro de
        # uma falha de disco é o comportamento que já existia.
        try:
            from hefesto_dualsense4unix.integrations.jogos_locais import (
                jogo_da_janela,
                jogos_de_janela,
            )

            return jogo_da_janela(wm_class, jogos_de_janela()) is not None
        except Exception as exc:  # pragma: no cover - disco hostil
            logger.debug("catalogo_de_janelas_indisponivel", err=str(exc))
            return False

    def _jogo_no_controle_do_desktop(self) -> str | None:
        """Motivo para CALAR a emulação de desktop, ou None se ela pode falar.

        EMULACAO-NO-JOGO-01 (a queixa de 29/07: *"inicio o jogo e ele quando
        aperto r1 muda de app ao invés de funcionar no jogo"*).

        Até aqui a exclusão mútua do poll loop era `if not gamepad_dispatched:` —
        a AUSÊNCIA do vpad lida como PERMISSÃO para o mouse/teclado de desktop
        entrar. Mas a exceção do Steam Input derruba o vpad DE PROPÓSITO
        (`subsystems/gamepad.py`, `steam_input_vpad_suspenso`) quando um jogo da
        allowlist abre — logo a proteção virava a porta de entrada do Alt+Tab
        dentro da partida. Medido no journal dela: 9 de 9 pressionamentos de R1
        em 7 dias caíram dentro de uma janela de suspensão, zero fora, com o
        `_gamepad_device` em None por ~97 minutos num único dia.

        A pergunta certa é "há jogo com autoridade?", e este predicado responde.
        Hoje ele tem UM termo, e a escolha do sinal é o coração da sprint:

        - ``steam_input_vpad_suspenso`` — **usado**. Leitura de flag em memória
          (caminho quente), True pelo episódio INTEIRO, encerrada pelo vigia a
          1 Hz. Cobre exatamente o regime medido.
        - ``display_authority == "game"`` — **recusado**, e não por preguiça: o
          sinal é sticky e tem defeito CONHECIDO E NÃO CORRIGIDO (cai de `game`
          para `daemon` ~30 s depois com o jogo ainda aberto — ver
          `reverter_modo_jogo_padrao`). Os R1 dela saíram 4,5 min depois da
          suspensão: a queda religaria o Alt+Tab no meio da partida, isto é, a
          cura falharia justamente no caso que a motivou. E na saída do jogo a
          stickiness deixaria mouse/teclado mudos por até 30 s — ela sentiria
          como "o controle morreu".
        - ``_janela_de_jogo_em_foco`` (leitura CRUA) — **recusado por ora**. Ele
          libera na hora e não decai, mas o ganho marginal é pequeno (com o vpad
          de pé o `gamepad_dispatched` já exclui o desktop) e o custo é real:
          calaria o `point_and_click` DENTRO de jogo Steam — o único perfil dela
          com `key_bindings` próprio e `mouse.enabled: true`, cujo propósito é
          justamente usar o controle como mouse/teclado num jogo. Não há medição
          de que ela não o use assim; a decisão é dela.

        Risco residual declarado: jogo nativo/Lutris/Heroic e jogo Steam FORA da
        allowlist com o vpad desligado continuam descobertos. Nesses casos o vpad
        de pé é o que exclui o desktop, e é o regime normal na máquina dela.
        """
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
            steam_input_vpad_suspenso,
        )

        if steam_input_vpad_suspenso(self):
            return CALADA_VPAD_SUSPENSO
        return None

    def _calar_emulacao_de_desktop(
        self, motivo: str, buttons_pressed: frozenset[str]
    ) -> None:
        """Fecha o gate do desktop porque o jogo assumiu (EMULACAO-NO-JOGO-01).

        Três coisas, todas de borda (o poll loop passa aqui a 60 Hz):

        1. **Solta o que estiver preso.** Na primeira borda do episódio chama
           `_flush_emulation_devices` — o MESMO motivo do flush de
           `set_emulation_suppressed`: se o gate fechar com R1 segurado, o
           `KEY_LEFTALT` fica preso porque ninguém mais envia o release. No
           journal dela isso durou 18 s numa noite e 33 s na outra, e o que
           soltou a tecla foi ela clicando no modo jogo.
        2. **Drena o touchpad** (B4): sem despacho de mouse ninguém consome o
           `_accum_dx/dy` e o cursor pularia ao religar.
        3. **Deixa rastro NOMEADO** no journal, deduplicado por episódio. Antes
           saía um `key_binding_emit` neutro que não dizia que era dentro do
           jogo; agora sai `emulacao_de_desktop_calada_no_jogo` uma vez, e
           `teclado_no_jogo_bloqueado` na primeira vez em que havia botão
           pressionado de fato (a 60 Hz, sem a dedup, seriam 60 linhas/s).
        """
        if self._emu_calada_motivo != motivo:
            self._emu_calada_motivo = motivo
            self._emu_calada_botoes_logados = False
            self._flush_emulation_devices()
            logger.info(
                "emulacao_de_desktop_calada_no_jogo",
                motivo=motivo,
                teclado_ativo=self._keyboard_device is not None,
                mouse_ativo=self._mouse_device is not None,
                modo_jogo=self._emulation_suppressed,
            )
        if (
            not self._emu_calada_botoes_logados
            and buttons_pressed
            and self._keyboard_device is not None
            and not self._emulation_suppressed
        ):
            self._emu_calada_botoes_logados = True
            logger.info(
                "teclado_no_jogo_bloqueado",
                motivo=motivo,
                botoes=sorted(buttons_pressed),
            )
        if self._touchpad_reader is not None:
            from hefesto_dualsense4unix.daemon.subsystems.mouse import (
                discard_touchpad_motion,
            )

            discard_touchpad_motion(self)

    def _liberar_emulacao_de_desktop(self, buttons_pressed: frozenset[str]) -> None:
        """Reabre o gate do desktop ao fim do episódio (EMULACAO-NO-JOGO-01).

        Semeia o edge-tracker do teclado com o baseline ATUAL (`prime`, zero
        emissão) antes de voltar a despachar: sem isso, um botão que ela já
        estivesse segurando na borda de saída viraria um press NOVO — um Alt+Tab
        fantasma no instante em que o jogo fecha. É a mesma cura do
        BUG-DAEMON-CONNECT-GHOST-INPUT-01, reusada.
        """
        motivo = self._emu_calada_motivo
        self._emu_calada_motivo = ""
        self._emu_calada_botoes_logados = False
        if self._keyboard_device is not None:
            self._prime_keyboard_emulation(buttons_pressed)
        logger.info("emulacao_de_desktop_liberada", motivo_anterior=motivo)

    def apply_profile_mode(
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
          consome o carimbo: o gesto mais novo dela é "ative este perfil".
        - Origem automática (autoswitch/system) **adia**: a ativação segue
          commitada normalmente — nada de flap a 2 Hz — e a seção fica numa
          pendência ÚNICA (`ModoAdiado`) que o `_poll_loop` drena UMA vez,
          quando o lock vencer. Era esta a queixa medida: ela mexia na máscara,
          abria o Ficticio07 em menos de 30 s, o `mode` do perfil era pulado em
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

        # Passou do lock: ESTA aplicação é mais nova que qualquer pendência
        # guardada antes (inclusive a que estamos drenando agora mesmo).
        self._mode_pendente = None
        # MODO-01/B3: um PERFIL mexendo no modo toma a posse do eixo — o modo
        # jogo padrão (que existe só para quando ninguém opina) deixa de ter o
        # que soltar. Sem esta linha, `reverter_modo_jogo_padrao` desfaria mais
        # tarde uma decisão que passou a ser do perfil.
        if origin != ORIGEM_GAME_SIGNAL:
            self._modo_jogo_padrao = None
            self._modo_jogo_padrao_log = ""

        gamepad_on = (
            self.config.gamepad_emulation_enabled and self._gamepad_device is not None
        )

        if kind is None:
            # R-02 (auditoria 23/07): "sem opinião" NÃO é ordem de reverter
            # quando quem chegou é um catch-all. Jogo sem perfil próprio cai no
            # `vitoria` (MatchAny, mode=null) e o ramo abaixo desligava o vpad
            # COM O JOGO EM FOCO — zero controles no meio da partida. Duas
            # guardas independentes, ambas fail-safe:
            #   1. catch-all nunca reverte (ausência de regra ≠ ordem);
            #   2. com janela de jogo em foco, nenhum perfil reverte modo —
            #      cobre o caso em que uma regra específica casa por engano
            #      (ex.: regex solto) enquanto ela joga.
            # Reversão legítima continua acontecendo: perfil `criteria` de
            # desktop (Navegação no Firefox) e `kind="desktop"` explícito.
            if not self._perfil_tem_opiniao(profile):
                logger.info(
                    "profile_mode_revert_skipped",
                    motivo="catch_all_sem_opiniao",
                    profile=getattr(profile, "name", None),
                    mode_from_profile=self._mode_from_profile,
                )
                return IGNORADO_CATCH_ALL
            # A-MASCARA-SEGUE-O-ESTADO-01 (25/09/2026): 23 dos 29 perfis dela
            # não têm seção `mode`. O jogo deles não opina sobre a máscara, e a
            # dele é a da MÁQUINA, não a que o jogo anterior deixou. Aqui só se
            # escreve a da sessão; quem veste os bonecos é o juiz
            # `gamepad.reconciliar_as_mascaras`, com a R-04 inteira no caminho.
            # O catch-all fica de fora (acima): ele não é o perfil de jogo
            # nenhum, e as duas janelas que se revezavam em 19/08 fariam a
            # máscara ir e voltar.
            self.config.gamepad_flavor = _mascara_da_maquina()
            if self._janela_de_jogo_em_foco():
                logger.info(
                    "profile_mode_revert_skipped",
                    motivo="janela_de_jogo_em_foco",
                    profile=getattr(profile, "name", None),
                    mode_from_profile=self._mode_from_profile,
                )
                return IGNORADO_JANELA_DE_JOGO
            # Perfil sem opinião: reverte só o que veio de perfil.
            if self._mode_from_profile == "native" and self._native_mode:
                # restore_stash: devolve o gamepad/co-op que a usuária tinha
                # ANTES do jogo (sem re-aplicar last_profile — o perfil novo
                # acabou de aplicar os triggers/LEDs dele).
                self.set_native_mode(
                    False, reapply=False, restore_stash=True, origin="profile"
                )
            # LEIGO-01: sair do gamepad NÃO desliga o co-op — desligar o gamepad
            # já desmonta os jogadores (`CoopManager.should_be_active`), e zerar
            # a preferência aqui a deixava desligada pela sessão inteira, sem
            # caminho de volta agora que o checkbox saiu da tela. Mesma decisão
            # do `mode_transition.plan_mode_transition` (desktop).
            elif self._mode_from_profile == "gamepad" and gamepad_on:
                # O-MODO-SE-GRAVA-ONDE-ELE-MUDA-01 (01/10/2026): reverter é
                # voltar à BASE da máquina, e não abaixo dela. Medido às
                # 22:40:34 de 01/10: o «Ativar» do Bail or Jail (sem `mode`)
                # depois do Freestyle (gamepad) parou o pad com o
                # `gamepad_emulation.flag` dela dizendo `dualsense`, e o
                # controle caiu no mouse e teclado. Com a preferência dela de
                # pé, o pad fica, no caminho e na máscara da máquina.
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
            # CADA CONTROLE É UM JOGADOR, e o perfil não opina sobre isso:
            # quem liga dois controles quer dois jogadores. O co-op vive num
            # dono só, `DaemonConfig.coop_enabled`.
            # A POSSE do eixo é do perfil mesmo com a máscara adiada — ele
            # opinou, e quem opina é dono. O que ficou em aberto é só a máscara.
            self._mode_from_profile = "gamepad"
            return resultado

        # kind == "desktop": declaração explícita — limpa qualquer modo.
        # LEIGO-01: o co-op fica de fora da limpeza pelo mesmo motivo do ramo
        # `kind is None` — desligar o gamepad abaixo já desmonta os jogadores, e
        # a preferência tem de sobreviver ao app de desktop para o co-op voltar
        # sozinho no próximo jogo.
        if self._native_mode:
            self.set_native_mode(False, reapply=False, origin="profile")
        if gamepad_on:
            self.set_gamepad_emulation(False, origin="profile")
        self._mode_from_profile = None
        return APLICADO

    def _carregar_o_modo_nativo(self) -> None:
        """O Modo Nativo da sessão anterior, e a posse da exclusão junto.

        Saiu de dentro do `run()` em 21/09/2026 (E3 da
        OS-LANCADORES-IGUAIS-E-A-LISTA-DE-EXCLUSAO-01) para a régua poder
        chamá-lo: a posse que a exclusão anota no stash só vale se ESTE passo a
        ler. Sem ele, um daemon reiniciado com o jogo excluído em foco leria o
        modo como gesto dela e deixaria o controle solto depois do jogo.
        """
        from hefesto_dualsense4unix.utils.session import load_native_mode

        self._native_mode, self._native_emu_stash = load_native_mode()
        self._exclusao_viva = (
            exclusao_do_stash(self._native_emu_stash) if self._native_mode else None
        )

    def aplicar_a_exclusao(self, *, chave: str) -> str:
        """O jogo em foco está na lista de exclusão: o Hefesto fica fora dele.

        OS-LANCADORES-IGUAIS-E-A-LISTA-DE-EXCLUSAO-01, E3. A frase da sprint é
        *"o jogo excluído vê o controle como se o Hefesto não estivesse
        instalado"*, e a peça que faz isso já existe: o Modo Nativo (release
        total — gatilhos Off na mesa inteira, vibração do jogo, emulação
        desligada e guardada, saída muda, o físico exposto ao jogo pelo
        broker). A exclusão o liga com a origem dela e ANOTA a posse no stash.

        Chamada pelo `AutoSwitcher` a cada tique com a janela excluída em
        foco — idempotente. O lock de gesto manual NÃO adia: a exclusão é
        tudo-ou-nada (D-2109-A-EXCLUSAO-E-TUDO-OU-NADA), e um gesto de modo
        dela de 20 s atrás não pode fazer o jogo que ela excluiu abrir com o
        Hefesto na frente.
        """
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
        """O jogo excluído saiu do foco: devolve o que a exclusão tirou.

        Só desliga o Modo Nativo se foi a exclusão que o ligou; a saída
        re-aplica o perfil corrente e restaura a emulação do stash — é o mesmo
        caminho de quem sai do Modo Nativo pela tela.
        """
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
        """Liga o MODO JOGO PADRÃO — é um jogo e nenhum perfil opina (MODO-01/B3).

        A cura do buraco desta sprint. A regra R-21 (`ProfileManager
        .select_for_window`) recusa dar autoridade a um perfil catch-all sobre
        janela de jogo — e tinha razão própria: um genérico de DESKTOP entrando
        num jogo era o ping-pong `vitoria``Navegação` a cada 18-28 s, com
        lightbar/gatilhos/rumble mudando no meio da partida. O que faltava é que
        ela trocou *"o catch-all entra num jogo"* por *"NINGUÉM entra num jogo"*
        e não pôs nada no lugar: o daemon registrava `game_signal_transition
        de=daemon para=game` e não fazia nada com isso. Esta função ACRESCENTA a
        metade que faltava — o veto continua de pé, e o modo jogo liga sozinho
        **sem trocar de perfil**.

        Chamada pelo `AutoSwitcher` a cada tique enquanto o motivo da seleção for
        `MOTIVO_JOGO_SEM_PERFIL_PROPRIO`; por isso todas as guardas são baratas e
        silenciosas, e o log é deduplicado por estado (`_modo_jogo_padrao_log`).
        Na ordem:

        1. **autoridade de exibição** — só com `display_authority == "game"`. É o
           sinal que já correlaciona janela + marker do wrapper + pid vivo
           (NUMA-01); a `wm_class` sozinha não basta para ligar vpad.
        2. **já aplicado** — idempotente: um pedido por episódio de jogo.
        3. **lock de gesto manual (30 s)** — invariante forte do projeto: gesto
           dela cria trava de 30 s e nada reverte nesse período. Aqui o pedido
           só ESPERA (o autoswitch repete a 2 Hz e o modo entra quando o lock
           vencer); deliberadamente NÃO usa a pendência `ModoAdiado`, que é o
           canal do modo de um PERFIL e morre quando o perfil ativo muda.

        NOTA DATADA — 28/09/2026 (O-FREESTYLE-E-UMA-CAMADA-SO-01). O cadeado,
        que congelava só o PERFIL, não era consultado. Saiu; o Modo Freestyle
        manda também no modo quando TEM a seção `mode`, e quem respeita é o
        chamador: ligado, o `AutoSwitcher` só pede este modo se o Freestyle não
        diz o modo (`_modo_jogo_padrao_sob_o_freestyle`).

        Retorno: o vocabulário de `APLICADO`/`ADIADO_LOCK_MANUAL`/`IGNORADO_*`.
        """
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
        # Modo Nativo MANUAL ("Conexão Nativa (Sony)") já É a resposta dela para
        # "como quero jogar": o controle está SOLTO para o jogo, de propósito.
        # Sem esta guarda, o modo jogo padrão o derrubaria assim que o lock de
        # 30 s vencesse — trocando a escolha explícita dela por um default. É a
        # mesma exceção, pelo mesmo predicado, que o `AutoSwitcher._activate` já
        # fazia; nativo ligado por PERFIL não conta (aquele é automatismo, não
        # gesto).
        if (
            self.store.native_mode_active
            and getattr(self.store, "native_mode_origin", None) != "profile"
        ):
            return self._log_modo_jogo_padrao(
                IGNORADO_GESTO_DELA, "modo_nativo_manual", wm_class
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
        """Solta o modo jogo padrão ao sair do jogo (MODO-01/B3).

        Chamada pelo `AutoSwitcher` quando há EVIDÊNCIA POSITIVA de outra janela
        — não quando o sinal sticky decai. A diferença importa: o `game_signal`
        cai de `game` para `daemon` ~30 s depois com o jogo ainda aberto (o gate
        de foco do B4, registrado e não corrigido nesta sprint), e desligar o
        vpad por causa disso seria o pior desfecho possível.

        Desliga o gamepad SÓ se fomos nós que o ligamos (`ligou_gamepad`), e
        devolve `_mode_from_profile` a quem era dono antes. Na máquina dela o
        vpad já vive ligado por flag em disco: reverter "o modo" ali significa
        soltar a POSSE do eixo, não derrubar o controle dela.

        O lock de gesto manual de 30 s vale aqui também — se ela mexeu no modo
        agora, a última palavra é dela e o daemon apenas abre mão da posse.
        """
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
        # Devolve o eixo de modo a quem era dono antes de nós: sem isto, o
        # `"gamepad"` que o applier carimbou daria a um perfil de desktop
        # qualquer autoridade para reverter um modo que nenhum perfil ligou.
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
        """Loga o estado do pedido de modo jogo padrão 1x por episódio (B3/B5).

        O pedido chega a 2 Hz (poll do autoswitch); só a MUDANÇA de estado vira
        linha no journal. Mesmo padrão — e mesma razão — do
        `AutoSwitcher._log_freestyle_uma_vez` e do veto R-21 no `ProfileManager`.
        """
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
        """Pede ao vpad a máscara do perfil. True = ADIADA porque há jogo aberto.

        VERDADE-01 (18/08) — o ponto em que o laço morre. Três coisas, nesta
        ordem:

        1. **não repetir**: se este daemon já foi recusado pelo gate R-04 e o
           jogo SEGUE com a autoridade, o pedido nem chega ao subsystem. Sem
           isto, `aplicar_modo_jogo_padrao` (2 Hz) e cada troca de janela do
           autoswitch reabriam a mesma recusa, e era essa insistência — não o
           gate — que virava destruir/recriar vpad assim que a autoridade
           piscava;
        2. **dizer uma vez**: o aviso sai no journal no primeiro bloqueio do
           episódio, com a máscara pedida e a vigente;
        3. **esquecer**: qualquer desfecho que não seja bloqueio (aplicou, já
           estava, gesto dela, recusa da allowlist) apaga o latch — a próxima
           divergência é episódio novo.

        `origin` é o da ATIVAÇÃO do perfil (`"manual"` = ela ativou o perfil na
        mão, pela GUI/applet ou pelo PS+D-pad). Só esse caso vira
        `"gesto_de_perfil"` na emulação, a origem que o gate R-04 reconhece como
        vontade dela — ver `ORIGENS_GESTO_DELA`. As rotas automáticas têm
        origens próprias (`"autoswitch"`, `"launch"`, `"pendencia"`,
        `"game_signal"`, `"system"`), então a distinção é segura hoje.

        Ressalva para quem vier depois: `ProfileManager.activate` tem
        `origin="manual"` por DEFAULT (para um caller novo nunca silenciar um
        gesto real). Um caminho automático que esqueça o parâmetro passa a
        atravessar o gate R-04 — se você está escrevendo um, passe a origem.
        """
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
            # **A CHAMADA A `_gravar_mascara_do_perfil` SAIU — MASCARA-CONTAGIO-01,
            # 21/09/2026.** A razão inteira está na NOTA DATADA daquele método,
            # logo abaixo. Em uma linha: a máscara que UM jogo pede não pode
            # virar o padrão da MÁQUINA, porque a volta não existe — perfil sem
            # `mode.gamepad_flavor` saía pela porta sem desfazer nada, e o
            # `xbox` do Future Knight virou lei sobre os outros 28 perfis dela.
            self._esquecer_mascara_adiada(desfecho)
            return False
        self._registrar_mascara_adiada(flavor, profile=profile)
        return True

    def _mascara_viva(self) -> str | None:
        """A máscara que o vpad está VESTINDO agora — ou None se não há vpad.

        A config sozinha não serve: ela guarda a máscara PEDIDA, e o gate R-04
        recusa trocas com jogo aberto (a config avança, o vpad não). Quem
        pergunta aqui quer o que o jogo está vendo.
        """
        vivo = getattr(self._gamepad_device, "flavor", None)
        if isinstance(vivo, str) and vivo:
            return vivo
        return None

    def _gravar_mascara_do_perfil(self, flavor: str | None) -> None:
        """MASCARA-PERSISTE-01 — e a NOTA DATADA que a substituiu.

        **ESTE MÉTODO NÃO ESCREVE MAIS NADA — MASCARA-CONTAGIO-01, 21/09/2026.**
        Ele fica, sem chamador e sem corpo, porque a decisão que o criou foi
        MEDIDA e o preço dela está pago: quem o apagasse faria a próxima pessoa
        remedir o mesmo dia. O que caducou é o LUGAR, não o problema.

        O QUE ELE FAZIA, e por que era legítimo em 22/08/2026. Decisão dela:
        *"a máscara deveria ficar independente do jogo, até que eu mude na
        interface novamente."* Medido no journal daquele dia: o perfil do
        Ficticio07 pedia `dualsense`, o lançamento aplicava, e o
        `gamepad_emulation.flag` continuava com o `xbox` do último gesto manual
        — TODO restart do daemon voltava para `xbox`, e com ele sumiam touchpad,
        giroscópio e acelerômetro. **Não era fechar o jogo que revertia**; era a
        borda de processo, porque o disco nunca aprendia a máscara do perfil.

        O QUE ELE CAUSOU, medido na máquina dela em 21/09 com os arquivos na
        mão:

            gamepad_emulation.flag ......... xbox   (o padrão da MÁQUINA)
            controller_masks.json .......... os quatro em dualsense
            future_knight.json ............. mode.gamepad_flavor: "xbox"
            ficticio03.json .................. mode.gamepad_flavor: null

        `future_knight.json` é o ÚNICO dos 29 perfis dela com máscara declarada.
        Ao ativá-lo, este método promoveu a escolha de UM JOGO a padrão da
        MÁQUINA — e **a volta não existe**: um perfil com `gamepad_flavor: null`
        saía na primeira linha (`if not flavor: return`) sem desfazer nada. O
        FICTICIO03 nunca escolheu Xbox e abria em Xbox. A queixa dela: *"ALGUMAS
        VEZES ALTEREI O MODO DE CONEXÃO DOS CONTROLES E MÁSCARAS MAS ALGO O MUDA
        NOVAMENTE PRA XBOX SEMPRE QUE EU O INICIO."*

        **É A MESMA CLASSE DO CAMINHO-CONTAGIO-01 (19/09), no outro eixo** — e a
        ordem dela daquele dia já nomeava os dois: *"sim tudo dualsense, tudo
        ligado mascara dualsense por default mas esse vazamento me preocupa"*.
        <!-- noqa-acento: citação literal dela -->
        Só o eixo do CAMINHO foi feito; o da MÁSCARA ficou de pé dois dias.

        POR QUE A DECISÃO DE 22/08 NÃO SE PERDE. Ela pedia que a máscara
        sobrevivesse ao restart. Isso hoje é entregue por
        `controllers[uniq].mascara` (MASCARA-NO-PERFIL-01, 09/09/2026, POSTERIOR
        e mais específica): a máscara vive no PRÓPRIO perfil, é aplicada por
        `apply_controller_mascaras` e persiste no registro por aparelho, que
        VENCE o global em `mascara_efetiva`. Em 22/08 esse registro não existia
        — o flag global era o único lugar que havia, e era por isso que a cura
        daquele dia tinha de passar por ele.

        **O MÉTODO CONTINUA AQUI E CONTINUA VAZIO DE PROPÓSITO:** é onde a régua
        `test_a_mascara_de_um_jogo_nao_vira_padrao_da_maquina` morde, e é o
        endereço que o journal e as seis páginas que o citam abrem.
        """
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
            # Outro perfil, outra máscara: o latch segue de pé (o gate recusaria
            # igual), mas o registro passa a apontar o pedido mais novo.
            adiada.flavor = flavor
            logger.debug(
                "profile_mode_mascara_adiada_atualizada",
                pedida=flavor,
                vigente=getattr(self._gamepad_device, "flavor", None),
            )
        return True

    def _reavaliar_mascara_adiada(self, flavor_atual: str | None) -> None:
        """Encerra o latch quando a divergência REALMENTE deixou de existir.

        Duas saídas, e só elas: o jogo devolveu a autoridade (aí um pedido novo
        passa pelo gate), ou a máscara vigente virou a que estava pendurada.
        """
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
        """Guarda a pendência ÚNICA de `mode` adiada pelo lock (R-03).

        Sobrescreve sempre: dentro de uma mesma janela de 30 s o autoswitch pode
        passar por vários perfis (alt-tab), e aplicar os intermediários depois
        seria pior que não aplicar nada. O nome do perfil vem do OBJETO — neste
        ponto `store.active_profile` ainda é o perfil ANTERIOR, porque
        `ProfileManager.activate` só o grava depois de `apply_emulation`.
        """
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
        """True se aplicar `mode` AGORA pararia/recriaria o vpad do P1.

        R-03/R-04: recriar vpad com o jogo rodando invalida os handles que ele
        já abriu (medido ao vivo — a Steam nunca reabre o hidraw do vpad P1), e
        é o pior desfecho possível para o dreno da pendência. Por isso o dreno
        usa o sinal STICKY (`display_authority`) e não a janela crua: para
        operação destrutiva, fail-safe é NÃO destruir; para reverter modo ao
        desktop, o sinal certo é a leitura crua (`_janela_de_jogo_em_foco`,
        R-02, decisão 3 do plano).

        Não é destrutivo: ligar o gamepad do zero, re-aplicar o MESMO flavor
        (`start_gamepad_emulation` já é no-op por (flavor, backend)) e mexer só
        no co-op/gatilhos/LEDs.
        """
        kind = getattr(mode, "kind", None) if mode is not None else None
        gamepad_on = (
            self.config.gamepad_emulation_enabled and self._gamepad_device is not None
        )
        if kind == "gamepad":
            flavor = getattr(mode, "gamepad_flavor", None)
            # A-MASCARA-SEGUE-O-ESTADO-01: a mesma regra do `apply_profile_mode`
            # (sem opinião = a máscara da máquina), e a comparação é com o que o
            # P1 VESTIRIA, cartão incluído.
            flavor_do_jogo = flavor if flavor is not None else _mascara_da_maquina()
            flavor_atual = getattr(self._gamepad_device, "flavor", None)
            # MODO-DE-CONEXAO-01: trocar de CANAL também recria o vpad do P1.
            # Trocar só o nome do caminho, com o mesmo canal, não recria nada.
            return bool(
                gamepad_on
                and (
                    _o_p1_vestiria(self, flavor_do_jogo) != flavor_atual
                    or _canal_mudaria(self, _caminho_da_secao(mode))
                )
            )
        # kind None (reversão), "desktop" e "native" derrubam o que estiver de pé.
        return bool(gamepad_on or self._native_mode)

    def _drenar_modo_pendente(self) -> None:
        """Aplica — UMA vez — a seção `mode` que o lock manual adiou (R-03).

        Chamado pelo `_poll_loop` a ~1 Hz (uma comparação de float por tick
        quando não há pendência). Quatro guardas, nesta ordem:

          1. o lock ainda protege o gesto dela → espera;
          2. o carimbo MUDOU → houve gesto manual novo, mais recente que o
             perfil: a pendência morre (a última palavra é dela);
          3. o perfil ativo já não é o que originou a pendência → morre
             (aplicar modo de perfil obsoleto é o risco declarado do retry);
          4. o jogo está com a autoridade de exibição e a aplicação seria
             destrutiva → segura a pendência até a primeira borda em que a
             autoridade sair de "game" (log 1x, senão sairiam ~1 linha/s).
             Quem responde é o dono da trava
             (`gamepad._recriacao_bloqueada_por_jogo`, `origin="pendencia"`),
             desde a A-TRAVA-DO-JOGO-ABERTO-TEM-UM-DONO-01 (01/10/2026).
        """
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
        # Limpa ANTES de aplicar: `apply_profile_mode` só re-agenda se o lock
        # estiver ativo de novo (não está — guarda 1), então nada reentra aqui.
        self._mode_pendente = None
        logger.info(
            "profile_mode_pendencia_aplicada",
            profile=pendencia.profile_name,
            kind=getattr(pendencia.mode, "kind", None),
            origin=pendencia.origin,
        )
        self.apply_profile_mode(
            pendencia.mode, profile=pendencia.profile, origin="pendencia"
        )

    def apply_profile_rumble_policy(
        self,
        policy: str | None,
        custom_mult: float | None = None,
        *,
        profile: Any | None = None,
        origin: str = "autoswitch",
    ) -> str:
        """Aplica a política de rumble de um perfil recém-ativado
        (FEAT-RUMBLE-POLICY-PROFILE-01). Injetado como `rumble_policy_applier`
        nas rotas de ativação (IPC switch, autoswitch, hotkey de ciclo e
        restore do boot — a política não tem flag persistido próprio, então o
        perfil é a única fonte para restaurá-la).

        Semântica (espelha `apply_profile_mode`):

        1. **Lock manual** — gesto manual há menos de `MANUAL_PROFILE_LOCK_SEC`
           congela: o perfil não mexe na política. O gesto manual DA POLÍTICA
           é o IPC `rumble.policy_set`/`rumble.policy_custom`, que carimba o
           mesmo `_emu_manual_ts` dos toggles de emulação (via
           `mark_rumble_policy_manual`).
        2. **policy=None (perfil sem opinião)** — REVERTE apenas política que
           outro PERFIL aplicou: volta ao par (policy, custom_mult) vigente
           ANTES de o 1º perfil-com-opinião mexer. Política de origem manual
           fica intocada.
           PERFIL-REESCRITO-NA-PARTIDA-01 (05/08), item 3: e a reversão passa
           pelas MESMAS DUAS guardas do `mode` e da supressão —
           `catch_all_sem_opiniao` e `janela_de_jogo_em_foco`. Este applier era
           o único irmão sem nenhuma delas, e o preço apareceu no journal dela:
           um `profile_rumble_policy_reverted` DENTRO da sessão de jogo, com a
           vibração do jogo mudando por causa de um perfil que só passou por
           ali. A doutrina R-02 não tem por que valer para dois eixos e não
           para o terceiro: ausência de regra não é ordem, em nenhum deles.
        3. **policy preenchida** — guarda a política anterior (1ª intervenção
           de perfil), grava no `DaemonConfig` e re-aplica o rumble ATIVO via
           `apply_rumble_policy` para efeito imediato. Se a política vigente
           já era a pedida (gesto manual antigo, lock expirado), o perfil a
           ADOTA — mesma UX do `apply_profile_suppression`.

        Idempotente: re-ativação do mesmo perfil (tick do autoswitch) não
        re-aplica nem loga de novo.

        R-03: ativação com ``origin="manual"`` fura o item 1 e consome o carimbo
        (`_furar_lock_de_emulacao`) — mesma regra de ordem dos outros appliers.
        """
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
            # Perfil sem opinião: reverte só política que veio de perfil.
            if self._rumble_policy_from_profile:
                # PERFIL-REESCRITO-NA-PARTIDA-01, item 3: as duas guardas que o
                # `mode` (`apply_profile_mode`) e a supressão
                # (`apply_profile_suppression`) já tinham, e que faltavam aqui.
                # Ficam DENTRO do `if` de propósito: sem política de perfil de
                # pé não há reversão nenhuma a barrar, e devolver
                # `ignorado_*` para um no-op encheria o relatório da GUI de
                # recusa onde nada seria feito de todo jeito.
                #
                # A guarda de catch-all usa a forma de evidência POSITIVA
                # (`_perfil_e_catch_all`) e não a negação de
                # `_perfil_tem_opiniao`: para um `Profile` de verdade as duas
                # são idênticas — que é o caso de TODA ativação, porque
                # `apply_emulation` sempre passa `profile=` —, e diferem só
                # quando ninguém disse quem mandou. Aqui a guarda é NOVA, e
                # tomar o silêncio de um chamador direto (CLI, dublê) como
                # recusa mudaria o comportamento de quem nunca teve guarda
                # nenhuma, sem uma medição que peça isso.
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
            # Defensivo: o schema do perfil já rejeita, mas o applier é
            # público — política desconhecida não pode corromper a config.
            logger.warning("profile_rumble_policy_invalida", policy=policy)
            return FALHOU
        policy_lit = cast("RumblePolicy", policy)

        if not self._rumble_policy_from_profile:
            # 1ª intervenção de perfil: guarda a política vigente para o
            # perfil-sem-opinião reverter depois.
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
            # MISC-08 item 1 (2026-07-18): o campo `mult` carregava o
            # custom_mult vigente (0.7 default) mesmo em política fixa —
            # "mult=0.7 policy=max" no journal parecia atenuação real do
            # rumble. Loga o mult EFETIVO da política aplicada (para "auto"
            # não há valor fixo: é resolvido por bateria a cada tick).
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
        """Aplica `rumble.passthrough` de um perfil recém-ativado (SPRINT-GAME-RUMBLE-01).

        passthrough=True (default de TODO perfil) devolve a vibração ao JOGO:
        solta o rumble FIXADO pela GUI (`rumble_active=None`) e zera os motores
        uma vez. Sem isto, um "Aplicar"/"Parar" na aba Rumble deixava o rumble
        travado e `apply_game_rumble` ignorava o FF do jogo mesmo com a máscara
        Xbox correta — a segunda metade do "testei os motores e o jogo não vibra".

        Só age quando há rumble fixado em valor NÃO-ZERO (`rumble_active` com
        weak/strong > 0 — o caso do "Aplicar"/teste que deixou motor ligado). Em
        passthrough já ativo é no-op.

        M2 (auditoria): NÃO desfaz o silêncio DELIBERADO (`rumble_active == (0,0)`,
        o "Parar" da GUI). Antes, como todo perfil tem `passthrough=True`, um
        alt-tab/PS+dpad/reconexão logo após "Parar" religava o passthrough e o
        jogo voltava a sacudir o controle — contrariando o gesto da usuária. O
        silêncio fixo é intencional e sobrevive à troca de perfil; para devolver
        ao jogo, a usuária usa "Devolver ao jogo" (ou aplica um rumble de teste).
        """
        if not passthrough:
            return
        active = self.config.rumble_active
        if active is None:
            return
        if active == (0, 0):
            # Silêncio deliberado (botão "Parar") — preserva; não religa o jogo.
            return
        self.config.rumble_active = None
        self.config.rumble_active_uniq = None
        with contextlib.suppress(Exception):
            self.controller.set_rumble(weak=0, strong=0)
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
        perfil que não pediu nada é a queixa "a config que eu deixo nunca é
        respeitada", do lado do som).

        POR QUE ISTO FALA DIRETO COM O BACKEND, e não pelo `speaker.set` do IPC
        (a armadilha desta entrega, e a razão de a chamada estar aqui e não lá):
        o handler `_handle_speaker_set` arma a categoria manual `"audio"`
        (`_marcar_audio_manual`, decisão da E3) — que é EXATAMENTE a trava que
        `ProfileManager.apply_speaker` consulta para NÃO escrever. Um applier de
        perfil que passasse por aquele caminho armaria a trava na primeira
        ativação e todas as seguintes seriam descartadas em silêncio: o perfil
        pararia de funcionar depois do primeiro uso. A trava é o registro de um
        gesto DELA; perfil reaplicado não é gesto dela e não pode carimbá-la.

        Pelo mesmo eixo, o lock de 30 s de `_emu_manual_ts` (mouse/modo/política
        de rumble) NÃO é consultado aqui: o gesto manual de áudio tem trava
        própria, por categoria, e ela já foi consultada rio acima. Empilhar o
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
            # Nunca um `set_speaker_volume` sem volume — ver a docstring. A
            # anotação diz `int`; a guarda existe para o chamador que não a lê.
            logger.warning("profile_speaker_sem_volume_recusado", origin=origin)
            return FALHOU
        setter = getattr(self.controller, "set_speaker_volume", None)
        if not callable(setter):
            logger.debug("profile_speaker_backend_sem_suporte", origin=origin)
            return IGNORADO_SEM_CONTROLE
        # A ROTA 3 DO PERFIL CHEGA AO APARELHO COMO 2 — 22/09/2026, pedido
        # dela: *"ligar o mic e o autofalante dos demais controles pra
        # refletirem de fato as escolhas do user na interface"*. O «Só no
        # controle» (3) perdeu o botão em 21/09 (O-TERCEIRO-NOME-DELA-01), e o
        # perfil só carrega a camada 2 (`ProfileSpeakerConfig.rota`): o 3 vindo
        # daqui é sempre a metade — o firmware esperando todo o som do PC, e o
        # PC tocando em outro lugar —, que nenhum botão da fileira acende.
        # Medido na mesa dela: a peça do P2, de 21/09 às 11:38, deixava o
        # cartão dele sem botão aceso ao lado do P1 em «Sons do jogo». O 2 é o
        # botão que diz o que o plástico toca. O arquivo NÃO é reescrito, e o
        # `speaker.set` do IPC e da CLI (que não passa por aqui) segue gravando 3.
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
            # Sem handle para este `uniq` (controle ausente/desconectado). Não é
            # falha: é a ausência do controle, dita com esse nome.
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
        este método), que a trava manual de áudio não está armada, e se o
        `muted` atravessa. Desde a O-MUDO-E-DO-CONTROLE-01 o mudo é do controle
        e mora no `maquina.json`: ativação de perfil nenhuma o leva, e o único
        `muted` que chega aqui é o `True` do dono, pelo replug
        (`reapply_mic_on_connect`, `origin="replug"`). Aqui `muted=None`
        significa **não mexer no mudo**, e é o caso de toda ativação de perfil.

        DUAS CAMADAS, e por isso duas escritas separadas (a mesma separação que
        `mic.set` e `mic.volume.set` mantêm no IPC — juntá-las faria o produto
        prometer uma coisa e entregar outra):

        - `volume` tem DOIS DEGRAUS desde 09/09/2026 (MIC-VOLUME-02, decisão
          dela `D-0909-O-VOLUME-DO-MIC-LIGA-O-BYTE-DO-APARELHO`): o ganho da
          FONTE de captura no PipeWire (camada 1) **e** o `common[6]` do
          aparelho, por `set_microphone_volume`. É a fonte no sistema que torna
          a feature universal — ela existe no cabo e no rádio —, e é o byte do
          aparelho que faz o número da tela ser o que a pessoa ouve do outro
          lado. **FATO SUBSTITUÍDO:** esta linha dizia que *"o DualSense não
          expõe registrador de ganho de microfone em transporte nenhum"*; o
          `hid-playstation` desta máquina NOMEIA o campo (`mic_volume`,
          `0x0 - 0x40`) e a bancada dela mediu a captura mudando com ele, no
          cabo (`docs/data/ensaios.csv`,
          `folha-mic-volume-o-byte-age-cabo-0909`).
          `sem_fonte` NÃO é falha — por Bluetooth sem a ponte de áudio de pé não
          existe fonte de captura nenhuma, e dizer "aplicado" ali seria mentir.
          **E o byte do aparelho só sai quando a fonte saiu**, de propósito: um
          "aplicado" pela metade é o que faz esta casa remedir o mesmo defeito.
        - `muted` é o mudo do FIRMWARE do controle (camada 3), o único que apaga
          a luz vermelha do microfone e o único que tira o botão físico dela
          enquanto vigora.

        POR QUE ISTO FALA DIRETO COM O BACKEND, e não pelos handlers do IPC:
        pela MESMA razão do `apply_profile_speaker` — `mic.set`/`mic.volume.set`
        armam a categoria manual `"audio"` (desde 18/08/2026), que é
        exatamente a trava que `ProfileManager.apply_mic` consulta para NÃO
        escrever. Um applier de perfil que passasse por lá armaria a trava na
        primeira ativação e todas as seguintes seriam descartadas em silêncio.
        A trava é o registro de um gesto DELA; perfil reaplicado não é gesto
        dela e não pode carimbá-la.

        Vocabulário de retorno (R-03): `APLICADO`, `IGNORADO_SEM_CONTROLE`
        (não havia fonte de captura nem handle para escrever — nada foi feito e
        ninguém mentiu "aplicado") e `FALHOU`.
        """
        if volume is None and muted is None:
            logger.debug("profile_mic_sem_opiniao_noop", origin=origin)
            return IGNORADO_SEM_CONTROLE
        escreveu = False
        falhou = False
        if volume is not None:
            try:
                from hefesto_dualsense4unix.integrations.audio_control import (
                    definir_volume_da_captura,
                    fonte_de_captura_do_controle,
                    fonte_de_captura_do_uniq,
                )

                # QUANDO HÁ `uniq`, A FONTE É DAQUELE CONTROLE — e não a
                # primeira da lista. É a costura que o próprio esquema pede em
                # `ControllerMicOverride._o_que_ainda_nao_tem_caminho_por_peca`,
                # que hoje RECUSA o `volume` por peça na borda com esta razão:
                # com dois DualSense no cabo há DUAS placas de som
                # (MIC-DA-MESA-CHEIA-01), e a rota global mandaria o volume ao
                # microfone do vizinho.
                #
                # NÃO HÁ QUEDA PARA A ROTA GLOBAL quando o `uniq` não resolve, e
                # isso é a metade que importa: cair para a primeira fonte da
                # lista seria escrever no controle errado — exatamente o
                # estrago que esta linha existe para impedir. Sem fonte daquele
                # controle, ninguém escreve e ninguém diz "aplicado".
                fonte = (fonte_de_captura_do_uniq(uniq) if uniq
                         else fonte_de_captura_do_controle())
                if not fonte:
                    # Rádio sem a ponte de áudio: não há onde escrever. Não é
                    # falha, é a ausência da fonte — dita com esse nome.
                    logger.debug("profile_mic_sem_fonte", origin=origin, uniq=uniq)
                elif definir_volume_da_captura(int(volume), fonte=fonte):
                    escreveu = True
                    # O SEGUNDO DEGRAU DO MESMO CAMPO — MIC-VOLUME-02
                    # (09/09/2026), decisão dela (`D-0909-O-VOLUME-DO-MIC-LIGA-
                    # O-BYTE-DO-APARELHO`). **A cura cobre TODOS os chamadores,
                    # e este é o segundo**: ligar o byte só no `mic.volume.set`
                    # faria o gesto dela valer e o PERFIL dela não — o número
                    # voltaria ao disco, seria reaplicado, e metade dele ficaria
                    # pelo caminho na próxima troca de janela. Esta casa já pagou
                    # esse preço duas vezes num dia só.
                    aparelho = getattr(
                        getattr(self, "controller", None),
                        "set_microphone_volume", None)
                    if callable(aparelho):
                        with contextlib.suppress(Exception):
                            aparelho(int(volume), uniq=uniq)
                    logger.info(
                        "profile_mic_volume_applied",
                        volume=int(volume),
                        fonte=fonte,
                        origin=origin,
                    )
                else:
                    falhou = True
            except Exception as exc:
                falhou = True
                logger.warning(
                    "profile_mic_volume_apply_failed",
                    volume=volume,
                    origin=origin,
                    err=str(exc),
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
                        # Sem handle para este `uniq`: ausência de controle,
                        # não falha.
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
        return FALHOU if falhou else IGNORADO_SEM_CONTROLE

    def mark_rumble_policy_manual(self) -> None:
        """Registra gesto MANUAL na política de rumble
        (FEAT-RUMBLE-POLICY-PROFILE-01).

        Chamado pelos handlers IPC `rumble.policy_set`/`rumble.policy_custom`:
        carimba `_emu_manual_ts` (lock de 30s — perfis não pisam a escolha
        recente da usuária, paridade com os toggles de emulação) e limpa a
        origem "perfil" (a política vigente passa a ser manual; perfil sem
        opinião não a reverte mais — quem mexeu na mão, desfaz na mão).
        """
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
        fora de propósito: o valor dela é resolvido por bateria (com
        debounce) no próximo cômputo.
        """
        policy = self.config.rumble_policy
        if policy == "custom":
            self._last_auto_mult = float(self.config.rumble_policy_custom_mult)
        elif policy in RUMBLE_POLICY_MULT:
            self._last_auto_mult = RUMBLE_POLICY_MULT[policy]

    def _reapply_rumble_policy_to_active(self) -> None:
        """Re-aplica a política vigente ao rumble ATIVO (efeito imediato).

        Sem rumble fixado (`rumble_active=None`, passthrough) é no-op — o
        multiplicador da política é aplicado na entrada de cada write
        (`rumble.set`/reassert do poll loop). Best-effort: falha de hardware
        não aborta a ativação do perfil.
        """
        active = self.config.rumble_active
        if active is None:
            return
        from hefesto_dualsense4unix.daemon.ipc_rumble_policy import (
            apply_rumble_policy,
        )
        from hefesto_dualsense4unix.daemon.subsystems.rumble import (
            escrever_rumble_no_dono,
        )

        with contextlib.suppress(Exception):
            eff_weak, eff_strong = apply_rumble_policy(self, active[0], active[1])
            # MESA-CHEIA-05 (E0): o par tem dono, e trocar a POLÍTICA não é
            # gesto de trocar de controle — escreve em quem o par é, não em
            # quem está no seletor agora.
            escrever_rumble_no_dono(
                self.controller,
                self.config.rumble_active_uniq,
                eff_weak,
                eff_strong,
            )

    def _flush_emulation_devices(self) -> None:
        """Solta todas as teclas/botões dos devices virtuais (mouse+teclado).

        Idempotente e best-effort. Usado ao ligar a supressão (modo jogo) para
        não deixar modificador/click preso, e disponível p/ limpeza defensiva.
        """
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

    # ------------------------------------------------------------------
    # Métodos privados preservados para backcompat de testes
    # ------------------------------------------------------------------

    def _start_hotkey_manager(self) -> None:
        """Thin wrapper — backcompat para testes que chamam daemon._start_hotkey_manager()."""
        from hefesto_dualsense4unix.daemon.subsystems.hotkey import start_hotkey_manager

        start_hotkey_manager(self)

    def _stop_hotkey_manager(self) -> None:
        """Thin wrapper — backcompat."""
        from hefesto_dualsense4unix.daemon.subsystems.hotkey import stop_hotkey_manager

        stop_hotkey_manager(self)

    def _start_mouse_emulation(self) -> bool:
        """Thin wrapper — backcompat."""
        from hefesto_dualsense4unix.daemon.subsystems.mouse import start_mouse_emulation

        return start_mouse_emulation(self)

    def _stop_mouse_emulation(self) -> None:
        """Thin wrapper — backcompat."""
        from hefesto_dualsense4unix.daemon.subsystems.mouse import stop_mouse_emulation

        stop_mouse_emulation(self)

    def _start_gamepad_emulation(self) -> bool:
        """Thin wrapper — gamepad virtual (FEAT-DSX-GAMEPAD-FLAVOR-01).

        R-07: `origin="profile"` de propósito. Este é o restore do BOOT — ele
        LÊ a flag persistida e a reaplica; não é gesto novo da usuária. Com o
        default "manual" ele regravaria em disco o que acabou de ler (inócuo
        hoje, mas é a mesma confusão de origem que fazia o perfil apagar a
        escolha dela).
        """
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import start_gamepad_emulation

        # O-MODO-XBOX-NAO-E-QUEDA-02, item 3: o primeiro pad nasce no modo do
        # perfil que o boot restaura (`run`), e não precisa renascer quando o
        # autoswitch ou o restore o ativarem.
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

    def _prime_keyboard_emulation(self, buttons_pressed: frozenset[str]) -> None:
        """Thin wrapper — semeia o edge-tracker do teclado sem emitir.

        Chamado pelo poll loop durante o settling pós-conexão
        (BUG-DAEMON-CONNECT-GHOST-INPUT-01).
        """
        from hefesto_dualsense4unix.daemon.subsystems.keyboard import prime_keyboard

        prime_keyboard(self, buttons_pressed)

    def _reassert_rumble(self, now: float) -> None:
        """Thin wrapper — backcompat e chamado pelo poll loop."""
        from hefesto_dualsense4unix.daemon.subsystems.rumble import reassert_rumble

        reassert_rumble(self, now)

    async def _start_ipc(self) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.ipc import start_ipc

        await start_ipc(self)

    async def _start_udp(self) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.udp import start_udp

        await start_udp(self)

    async def _start_autoswitch(self) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.autoswitch import start_autoswitch

        await start_autoswitch(self)

    def _start_mic_hotkey(self) -> None:
        """Thin wrapper — backcompat."""
        from hefesto_dualsense4unix.daemon.subsystems.hotkey import start_mic_hotkey

        start_mic_hotkey(self)

    async def _start_plugins(self) -> None:
        """Inicializa o PluginsSubsystem se plugins_enabled ou env var ativo."""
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

    async def _stop_plugins(self) -> None:
        """Para o PluginsSubsystem de forma limpa."""
        if self._plugins_subsystem is not None:
            await self._plugins_subsystem.stop()
            self._plugins_subsystem = None

    async def _start_metrics(self) -> None:
        """Inicializa o MetricsSubsystem se metrics_enabled (FEAT-METRICS-01).

        Espelha `_start_plugins`: o `MetricsSubsystem.start` espera um
        `DaemonContext` (não é um starter sem-arg), então montamos o contexto
        aqui. O gate `is_enabled(config)` é respeitado — o servidor HTTP só
        sobe quando `metrics_enabled=True`.
        """
        from hefesto_dualsense4unix.daemon.context import DaemonContext
        from hefesto_dualsense4unix.daemon.subsystems.metrics import MetricsSubsystem

        ms = MetricsSubsystem()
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
        """Sobe o BtMicSubsystem se o opt-in estiver ligado (BT-MIC-REGISTRY-01).

        A ponte de microfone por Bluetooth existia inteira
        (`integrations/dualsense_bt_audio.py`, validada ao vivo gravando WAV) e
        o subsystem que a embrulha existia — mas NINGUÉM o iniciava: o
        `SUBSYSTEM_REGISTRY` é declarativo e é este `run()` que sobe as coisas.
        O gate documentado (`HEFESTO_DUALSENSE4UNIX_BT_MIC=1`) portanto não
        ligava nada no daemon, e a ponte só existia pelo CLI `mic bt`.

        Espelha `_start_metrics`/`_start_plugins`: monta o `DaemonContext`,
        respeita `is_enabled(config)` e devolve INERTE (sem thread, sem
        `pactl`, sem importar libopus) quando o opt-in está desligado — que é
        o default. Um erro aqui vira `_failed_subsystems["bt_mic"]` pelo
        `_safe_start` do chamador; o boot segue.
        """
        from hefesto_dualsense4unix.daemon.context import DaemonContext
        from hefesto_dualsense4unix.daemon.subsystems.bt_mic import BtMicSubsystem

        # `daemon=self` É O QUE FAZ O NÓ TER O NÚMERO DO CARTÃO — TRES-CONTAS-
        # PARA-UM-NUMERO-01 (12/09/2026). O «Controle N» de «Microfone do
        # Controle N» sai de `subsystems/base.numero_do_assento_na_mesa`, que
        # pede o `player_slot` ao `identity_registry` — e quem tem o registro é
        # o daemon. **Entra o daemon e não o registro** porque
        # `_wire_identity_registry()` roda DEPOIS deste `_safe_start`: passar
        # `self.identity_registry` aqui congelaria `None`, e o nó nasceria com a
        # conta velha pela sessão inteira.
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
        `module-loopback`** — quatro entradas mudas na lista de som dela.

        * a rota do CABO chegou em 09/09 (SOM-POR-CONTROLE-01): o nó recebe
          uma `RotaDoNo` e sobe o `module-loopback` junto quando ela existe;
        * a rota do RÁDIO chegou em 10/09: o som saiu de verdade pelo report
          `0x35`, e `AltoFalanteSubsystem._casar_as_pontes` constrói uma
          `PonteDeSomPorRadio` por controle;
        * e a guarda que fecha o par vive em `GerenciadorDeNosDeSom.
          reconciliar`: **sem rota, sem nó**. Quem não entrega não é
          publicado, então o sumidouro não pode nascer nem por acidente.

        A régua que trava tudo isto é
        `tests/unit/test_o_no_de_som_nao_nasce_sumidouro.py`, e ela mede o
        PRODUTO — sobe um `Daemon` de verdade e conta o que foi ao `pactl`.

        Espelha `_start_bt_mic`: um erro aqui vira
        `_failed_subsystems["alto_falante"]` pelo `_safe_start` do chamador, e
        o boot segue. Som que não sobe não pode derrubar o resto da mesa.
        """
        from hefesto_dualsense4unix.daemon.context import DaemonContext
        from hefesto_dualsense4unix.daemon.subsystems.alto_falante import (
            AltoFalanteSubsystem,
        )

        # `daemon=self`: o MESMO motivo do `_start_bt_mic` acima — o «Controle
        # N» de «Alto-falante do Controle N» vem do `identity_registry`, pelo
        # daemon, e a leitura é tardia porque a fiação do registro é posterior a
        # este `_safe_start`.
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
        """Derruba os nós de som e as pontes de rádio. Idempotente.

        Sem isto, os `module-null-sink` ficam na lista de som DELA depois de o
        daemon morrer — e cada ponte segura um fd de hidraw e um `pw-record`.
        """
        if self._alto_falante_subsystem is not None:
            subsystem = self._alto_falante_subsystem
            self._alto_falante_subsystem = None
            await subsystem.stop()

    async def _start_conexoes(self) -> None:
        """Sobe o vigia das conexões de rádio (CONEXAO-ZUMBI-01).

        LIGADO POR DEFAULT, e isso é a ordem dela de 18/09/2026: *"o produto
        precisa ser inteligente pra evitar problemas como esse"*. O gate mora
        dentro do subsystem (`is_enabled`), e só a variável de ambiente
        `HEFESTO_DUALSENSE4UNIX_CONEXAO_ZUMBI=0` o desliga.

        Espelha `_start_alto_falante`: um erro aqui vira
        `_failed_subsystems` deste vigia pelo `_safe_start` do chamador, e o
        boot segue. Um vigia que não sobe não pode derrubar a mesa.
        """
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
        """Para o vigia das conexões. Idempotente.

        Sem isto a thread do vigia continua olhando a mesa — e chamando `sudo`
        — depois de o daemon ter morrido.
        """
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
        """Casa o subsystem com o que a declaração da mesa pede AGORA.

        QUATRO-MICROFONES-01 (22/08/2026). Sem isto, o "Aplicar" só valeria no
        próximo início do Hefesto — que é a forma mais cara do defeito-mãe desta
        casa: a escolha dela gravada em disco e nenhum efeito na mesa.

        Três casos, e o terceiro é o que faz o "por controle" funcionar:

        * pediu o primeiro microfone com o subsystem no chão → SOBE;
        * desligou o último com ele de pé → DESCE, o que derruba as pontes e
          desliga o microfone em cada controle;
        * trocou QUAL controle, com o subsystem já de pé → nada a fazer aqui: o
          laço relê a fonte a cada varredura e a próxima reconciliação derruba a
          ponte de quem saiu e sobe a de quem entrou.

        Pública (sem `_`) porque quem a chama é o handler `machine.declare`, de
        fora da classe. Nunca levanta: o "Aplicar" já gravou, e uma falha de
        ponte não pode virar "não consegui gravar" na tela dela.
        """
        from hefesto_dualsense4unix.daemon.subsystems.bt_mic import BtMicSubsystem

        quer = BtMicSubsystem().is_enabled(self.config)
        try:
            if quer and self._bt_mic_subsystem is None:
                await self._start_bt_mic()
            elif not quer and self._bt_mic_subsystem is not None:
                await self._stop_bt_mic()
        except Exception as exc:  # best-effort: o gesto de gravar já terminou
            logger.warning("bt_mic_reconciliacao_de_gesto_falhou", err=str(exc))

    async def _stop_metrics(self) -> None:
        """Para o MetricsSubsystem de forma limpa. Idempotente."""
        if self._metrics_subsystem is not None:
            await self._metrics_subsystem.stop()
            self._metrics_subsystem = None

    async def _safe_start(self, name: str, starter: Callable[[], Any]) -> None:
        """Inicia um subsystem isolando falhas (FEAT-DAEMON-RESILIENT-SUBSYSTEMS-01).

        Se `starter` levantar (dep nativa ausente, permissão negada, porta em
        uso...), registra o erro em `_failed_subsystems` e segue — um subsystem
        quebrado não derruba o daemon. Aceita starters síncronos e assíncronos.
        """
        try:
            result = starter()
            if inspect.isawaitable(result):
                await result
        except Exception as exc:
            self._failed_subsystems[name] = str(exc)
            logger.error(
                "subsystem_start_failed", subsystem=name, err=str(exc), exc_info=True
            )

    def _audit_config_on_boot(self) -> None:
        """Valida os perfis no boot e avisa o usuário se houver corrompidos
        (FEAT-CONFIG-AUDIT-BOOT-01). Best-effort: nunca derruba o boot.
        """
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
            with contextlib.suppress(Exception):
                from hefesto_dualsense4unix.integrations.desktop_notifications import (
                    notify_config_errors,
                )

                notify_config_errors(invalid)
        except Exception as exc:
            logger.debug("config_audit_failed", err=str(exc))

    def _check_system_on_boot(self) -> None:
        """Detecta problemas de infra no boot (udev/WirePlumber) e AVISA o comando
        de reparo (FEAT-SYSTEM-AUTOREPAIR-BOOT-01). Nunca roda sudo/reparo sozinho.
        Best-effort: nunca derruba o boot.

        BUG-SYSTEM-CHECK-BOOT-SPAM-01: a notificação visual é silenciada por
        default (`HEFESTO_DUALSENSE4UNIX_SYSTEM_WARNINGS_NOTIFY=0`). O usuário
        reclamava de receber aviso "tem algo não instalado" toda vez que ligava
        o PC (WirePlumber pinava o DualSense como mic padrão — coisa que ele
        já sabia, mas não queria ser lembrado a cada login). O log em `warning`
        permanece — quem quiser pode rodar `journalctl --user -u
        hefesto-dualsense4unix.service | grep system_check_warning` para ver.
        Para reativar a notify, setar a env var para "1".
        """
        try:
            from hefesto_dualsense4unix.core.system_check import system_warnings

            infra_warnings = system_warnings()
            if not infra_warnings:
                return
            for detail in infra_warnings:
                logger.warning("system_check_warning", detail=detail)
            notify_enabled = os.environ.get(
                "HEFESTO_DUALSENSE4UNIX_SYSTEM_WARNINGS_NOTIFY", ""
            ).strip() in ("1", "true", "yes")
            if not notify_enabled:
                return
            with contextlib.suppress(Exception):
                from hefesto_dualsense4unix.integrations.desktop_notifications import (
                    notify_system_warnings,
                )

                notify_system_warnings(infra_warnings)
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

    # ------------------------------------------------------------------
    # Identidade dos controles (COR-01/COR-03)
    # ------------------------------------------------------------------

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
        except Exception as exc:  # nunca derrubar o poll loop
            logger.debug("identity_sync_falhou", err=str(exc))

    def _seguir_a_carta(self) -> None:
        """O primário segue a carta 1, no tique lento (O-MODO-XBOX-NAO-E-QUEDA-02).

        O backend elege no `connect()`, e com a mesa parada o `connect()` só
        roda a cada ~30 s: o número que ela troca na aba Controles e a lâmpada
        que o registro dá no boot não mexem em `/dev/input`. Quem responde é o
        backend (`seguir_a_carta`); backend sem a pergunta (o Fake) fica como
        está. Nunca derruba o poll loop.
        """
        seguir = getattr(self.controller, "seguir_a_carta", None)
        if not callable(seguir):
            return
        try:
            seguir()
        except Exception as exc:
            logger.warning("seguir_a_carta_falhou", err=str(exc))

    def _amostrar_bateria(self, agora: float) -> None:
        """Sonda a carga de cada controle e deixa no journal o que valer linha.

        PROTOCOLO-QUEDA-01 (07/08/2026), entrega 1: até aqui o daemon LIA a
        bateria a cada tique e não escrevia uma linha — a hipótese mais forte
        para as nove quedas de link (a carga acabando) era indecidível por falta
        de instrumento. Quem decide a cadência e a máscara do endereço é o
        `battery_journal`; aqui só entregamos a leitura barata do backend
        (`describe_controllers`, os mesmos getattrs do tique lento) e o relógio
        do tique.

        Roda ANTES do gate de conexão do poll loop, pelo mesmo motivo do
        `_sync_identity_registry`: é a transição para ZERO controles que mais
        interessa, e depois do gate ela nunca seria vista.

        Nunca derruba o poll loop: leitura de sysfs falha por corrida (o nó some
        entre o `exists` e o `read`) e isso é rotina, não defeito.
        """
        describe = getattr(self.controller, "describe_controllers", None)
        if not callable(describe):
            return
        try:
            infos = describe()
            if not isinstance(infos, list):
                return
            diario_da_bateria(self).observar(infos, agora)
        except Exception as exc:  # nunca derrubar o poll loop
            logger.debug("bateria_amostra_falhou", err=str(exc))

    # ------------------------------------------------------------------
    # Identidade + LED dos controles EXTERNOS (EXT-04)
    # ------------------------------------------------------------------

    def _wire_external_registry(self) -> None:
        """Cria o registro de externos + o aplicador de LED do tick lento.

        EXT-04: gate = `identity_registry` já fiado (backend real). Com o
        FakeController fica tudo None — nenhuma enumeração de /dev/input,
        nenhuma escrita de LED, nenhum controllers.json em teste/smoke.
        Best-effort: falha loga warning e o daemon segue (externos ficam sem
        número, como um kernel sem a regra udev 79).
        """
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
            # EXT-04: numeração global ÚNICA — o registro dos DualSense passa a
            # pular os slots já reservados pelos externos ao numerar um
            # DualSense novo (evita duas frentes acenderem o mesmo "Controle
            # N" no co-op misto). Mão dupla do `reserve` que os externos já
            # leem do lado DualSense; ninguém renumera quem já tem slot.
            self.identity_registry.set_external_reserve_provider(
                lambda: set(registry.snapshot().values())
            )
            logger.info("external_registry_wired")
        except Exception as exc:
            logger.warning("external_registry_wire_failed", err=str(exc))

    def _schedule_external_tick(self) -> None:
        """Agenda o tick de LED dos externos como TASK auxiliar (HANG-01).

        Chamado pelo poll loop a cada ~2s; NUNCA aguarda o tick — antes disto
        o `await self._sync_external_leds()` inline suspendia o POLL LOOP
        INTEIRO para sempre se `sync.tick()` travasse no executor (mecanismo
        do incidente 19/07 16:08: zero read_state, zero logs, zero watchdog,
        por 10 minutos). Guard de reentrância: se a task anterior ainda não
        terminou, pula este ciclo (só conta — nunca empilha 2 ticks
        concorrentes brigando pelo mesmo `ExternalLedSync`).

        Degradado (2+ timeouts consecutivos em `_sync_external_leds`): fica
        mudo até o `InputDirWatch` observar uma mudança REAL em /dev/input —
        aí destrava e volta a agendar (o replug pode ter corrigido o que
        travou o worker, ou pelo menos justifica tentar de novo).
        """
        if self._external_led_sync is None:
            return
        if self._external_tick_degraded:
            watch = self._external_tick_watch
            if watch is None:
                from hefesto_dualsense4unix.core.evdev_reader import InputDirWatch

                watch = InputDirWatch()
                self._external_tick_watch = watch
                watch.poll()  # baseline — não destrava no MESMO tick que degradou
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
        """Corpo da TASK do tick de LED dos externos (HANG-01).

        EXT-04 item 3: o `tick()` enumera /dev/input (10-40 ms) e escreve
        sysfs, então roda no executor DEDICADO (`_run_external_blocking`,
        pool `hefesto-ext`) — NUNCA no `self._executor` ("hefesto-hid") de
        que `read_state`/`_gather_game_signal_inputs`/o watchdog evdev
        dependem — sob `asyncio.wait_for`: a THREAD presa não é recuperável
        (é um wedge de baixo nível do CPython sob churn extremo de threads,
        não uma trava lógica nossa — trade-off aceito do projeto, mesmo
        espírito do `INIT_TIMEOUT_SEC` de `backend_pydualsense.py`: vaza o
        worker do pool `hefesto-ext`, isolado do pool que o poll loop usa
        pra ler o controle). Correção pós-auditoria: a versão anterior
        reusava `self._executor` — 2 timeouts consecutivos (possíveis pelo
        guard de reentrância, que só olha a task asyncio "done", não o
        worker) esgotavam os 2 workers do MESMO pool do `read_state`,
        reproduzindo o hang original de forma adiada. 1º timeout: WARNING;
        2º+ CONSECUTIVO: ERROR + degrada (`_schedule_external_tick` para de
        agendar até o próximo hotplug). Nunca propaga exceção para o
        chamador (`asyncio.create_task` — uma exceção aqui viraria
        "exception never retrieved" silencioso, então capturamos tudo).
        """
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
        except Exception as exc:  # nunca derrubar o poll loop
            logger.debug("external_led_sync_falhou", err=str(exc))
        else:
            self._external_tick_timeouts = 0

    # ------------------------------------------------------------------
    # Sinal "jogo real ativo" (NUMA-01)
    # ------------------------------------------------------------------

    @property
    def appid_em_cena(self) -> int | None:
        """O appid do jogo aberto AGORA, com o jogo na autoridade; senão ``None``.

        A-TRAVA-DO-JOGO-ABERTO-TEM-UM-DONO-01 (01/10/2026). É a evidência que o
        sinal acabou de ler (o marcador do lançador com o pid vivo, ou o
        processo do jogo), e só vale enquanto o sinal diz `game`. Quem
        pergunta é o boot e o restauro (`connection.perfil_que_o_boot_restaura`):
        com um jogo aberto na hora do boot, o pad e o perfil são os do jogo.
        """
        if self.display_authority != "game":
            return None
        appid = self._appid_da_evidencia
        return appid if isinstance(appid, int) and appid > 0 else None

    @property
    def display_authority(self) -> str:
        """Autoridade de exibição CORRENTE ('game'|'daemon'|'unknown').

        NUMA-01 — contrato PÚBLICO explícito (síntese da Onda N: "sem
        `getattr` de privado no consumidor"). 'unknown' quando o
        `GameSignal` ainda não foi fiado (antes de `run()`, ou backend sem
        `set_game_authority_provider` — mesmo default fail-safe do sinal).
        """
        signal = self._game_signal
        return signal.authority if signal is not None else "unknown"

    def _wire_game_signal(self) -> None:
        """Cria o `GameSignal` (NUMA-01) e injeta a autoridade no backend real.

        Diferente de `_wire_identity_registry`/`_wire_external_registry`: o
        objeto `GameSignal` SEMPRE nasce (mesmo com FakeController) — é ele
        quem sustenta `display_authority`. Só a injeção no controller
        (`set_game_authority_provider`) é gateada por `hasattr` (padrão
        `set_auto_output_provider`, acima): sem o método, o backend fica
        byte-idêntico ao HEAD — fail-safe da síntese ("remover 1 linha
        desliga a onda inteira" — aqui seria remover a chamada abaixo).
        """
        from hefesto_dualsense4unix.daemon.subsystems.game_signal import GameSignal

        self._game_signal = GameSignal()
        if not hasattr(self.controller, "set_game_authority_provider"):
            return
        try:
            self.controller.set_game_authority_provider(
                lambda: self._game_signal.authority
            )
            logger.info("game_signal_wired")
        except Exception as exc:
            logger.warning("game_signal_wire_failed", err=str(exc))

    def _wire_feature_opener(self) -> None:
        """S-5: injeta o opener broker-aware no backend p/ a calibração 0x05.

        Gate por `hasattr` (FakeController não tem o setter → no-op, testes
        herméticos). `make_broker_opener` tenta o broker (fd root via
        SCM_RIGHTS, funciona com o nó ESCONDIDO) e cai no `os.open` por
        caminho quando o broker está ausente. Best-effort: falha aqui loga e
        o backend segue com `os.open` (comportamento histórico).
        """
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

    def _wire_exposicao_do_no(self) -> None:
        """O-NO-NASCE-FECHADO-01: injeta a fábrica de exposição no backend.

        Sem ela, com a regra udev da cura instalada, o `hidapi.Device(path=…)`
        do handle de controle volta `EACCES` para TODOS os controles — é o
        único bloqueador real da cura, e a casa já escreveu isso em
        `daemon/connection.py`. Mesmo molde do `_wire_feature_opener`: gate
        por `hasattr` (FakeController fica de fora) e best-effort.
        """
        if not hasattr(self.controller, "set_exposicao_do_no"):
            return
        try:
            from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
                make_exposicao_factory,
            )

            self.controller.set_exposicao_do_no(make_exposicao_factory(self))
            logger.info("exposicao_do_no_wired")
        except Exception as exc:
            logger.warning("exposicao_do_no_wire_failed", err=str(exc))

    def _nos_do_modo_nativo_vivos(self) -> set[str]:
        """Os nós que a exposição do Modo Nativo segura AGORA. Dono único.

        O `Daemon` é dataclass e o campo `_nos_do_modo_nativo` é declarado lá
        em cima — mas a suíte constrói dublês por `Daemon.__new__`, que pula o
        `__init__` e não tem campo nenhum. Um `getattr` no ponto de uso
        resolveria, e foi assim que esta casa já criou estado que diverge: com
        quatro pontos de uso, um deles esquece o default. Aqui há UM dono, e
        ele se garante sozinho.
        """
        nos = getattr(self, "_nos_do_modo_nativo", None)
        if not isinstance(nos, set):
            nos = set()
            self._nos_do_modo_nativo = nos
        return nos

    def no_exposto_pelo_modo_nativo(self, path: str) -> bool:
        """`path` está aberto por causa do Modo Nativo, e tem de continuar?

        Quem pergunta é o `make_exposicao_factory`, a fábrica do `with` que o
        `_open_one` do backend usa para abrir o handle de controle
        (`hidapi.Device(path=…)`, que não aceita fd).

        POR QUE A PERGUNTA EXISTE. A lease de exposição do broker é por
        CONEXÃO: o pedido do Modo Nativo e o `with` transitório do `_open_one`
        saem do MESMO cliente, logo da mesma conexão, logo do mesmo `held`. O
        `unexpose` do `finally` acharia o nó no `held`, veria `refcount == 1`
        e mandaria o nó para o REPOUSO — fechando, no meio do Modo Nativo, o
        nó que o jogo está usando. A reconciliação do tique reabriria em até
        2 s, e 2 s é exatamente a janela que a Steam usa.

        Então o `with` vira no-op quando o nó já está aberto pelo modo: não
        expõe (já está) e não desexpõe (não foi ele que pediu).
        """
        return path in self._nos_do_modo_nativo_vivos()

    @staticmethod
    def _no_de_fisico_esta_aberto(no: str) -> bool:
        """O nó responde a QUEM VAI ABRIR — o jogo, com o uid dela.

        Pergunta ao APARELHO, não à lembrança. É o que separa «o broker acha
        que expôs» de «o nó está aberto»: num replug o `/dev/hidrawN` renasce
        `0600 root` pela regra udev, e se o número for o mesmo a contabilidade
        do broker continua dizendo «exposto» sobre um nó que já não está.

        HIDE-SO-O-HIDRAW-02 (24/09/2026): no Modo Nativo o jogo recebe os
        QUATRO nós de entrada também (o evdev e o joydev do aparelho), e eles
        renascem fechados pela regra 72 do mesmo jeito. O nó só está aberto
        quando o hidraw E cada nó de entrada respondem.
        """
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
        """Abre (ou solta) o físico para o JOGO enquanto o Modo Nativo dura.

        O-NO-NASCE-FECHADO-01, item 2 do que faltava. No Modo Nativo quem abre
        o `/dev/hidraw` do físico é o JOGO, por caminho e com o uid dela —
        pelo SDL/HIDAPI dele ou pelo winebus do Proton, que dá hidraw à
        família Sony por default. São processos de TERCEIRO: não há fd a
        passar, não há wrapper a instrumentar, e o `hefesto-launch.sh` só
        repassa env. Com o nó nascendo fechado, a única cura possível é o
        broker pôr a ACL de volta enquanto o modo estiver ligado.

        Até 20/09/2026 essa exposição vinha DE CARONA: `set_gamepad_emulation
        (False)` descia até o `restore` do ungrab, que caía no ramo «não
        rastreado» do broker. Funcionava por acidente, não por desenho — e com
        o nó fechado aquele ramo passa a FECHAR, que é o certo.

        É o GESTO — o instante em que o modo liga ou desliga. Quem o mantém
        vivo no tempo é `_reconciliar_exposicao_do_modo_nativo`, no tique.
        """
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

        A CURA NÃO PRECISOU DE PEÇA NOVA, e é por isso que ela cabe aqui: quem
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
                """Fecha sobre `no_alvo` de VERDADE — a lambda no laço não fecha.

                Uma `lambda: client.expor(no)` dentro do `for` lê o `no` da
                ÚLTIMA volta quando o executor a chama: os quatro controles
                virariam quatro pedidos para o mesmo nó. O truque do argumento
                com default resolveria, mas é o mesmo defeito escrito de um
                jeito que o mypy não consegue inferir; a fábrica resolve os
                dois.
                """
                if expor:
                    # HIDE-SO-O-HIDRAW-02: «só o Modo Nativo devolve» — o
                    # pedido dele leva os nós de entrada junto com o hidraw.
                    return lambda: client.expor(no_alvo, entradas=True)
                return lambda: client.desexpor(no_alvo)

            # O conjunto vivo passa a ser o alvo ANTES dos pedidos: os pedidos
            # vão para o executor (Onda S #6/#10 — I/O de socket nunca na
            # thread do event loop) e o tique seguinte não pode reencontrar a
            # contabilidade de antes e pedir tudo de novo.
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
        """Agregado `game_open` de TODOS os vpads (P1 + co-op, NUMA-01).

        Usado SÓ para modular a histerese da queda em `GameSignal.evaluate`
        — veto permanente honrado: sessão uhid JAMAIS alimenta `classify`
        (é o mecanismo do incidente 14:42: o cliente Steam também abre
        sessão). Espelha a varredura de vpads de `launch_env._snapshot`.
        """
        vpads: list[Any] = []
        primary = self._gamepad_device
        if primary is not None:
            vpads.append(primary)
        players = getattr(self._coop_manager, "_players", None)
        if isinstance(players, dict):
            for player in players.values():
                vpad = getattr(player, "vpad", None)
                if vpad is not None:
                    vpads.append(vpad)
        return any(bool(getattr(vpad, "game_open", False)) for vpad in vpads)

    def _manager_de_selecao(self) -> Any:
        """`ProfileManager` de LEITURA do daemon, cacheado (MODO-01/B5).

        Era uma instância NOVA a cada tique do sinal de jogo (~2 s). Como a
        deduplicação do veto R-21 é um campo de INSTÂNCIA
        (`_ultimo_veto_catch_all`), ela nascia zerada toda vez e o
        `profile_select_catch_all_sem_autoridade_em_jogo` saía a 0,5 Hz — 12
        linhas idênticas, exatamente 2,00 s de intervalo, medidas no journal com
        o jogo aberto. A dedup existia e nunca valia.

        Só leitura: nenhum applier é injetado de propósito. Este manager escolhe
        perfil para RESPONDER uma pergunta (`_profile_rule_matches_game`), nunca
        para ativar — quem ativa é o manager do subsystem de autoswitch, com os
        appliers todos fiados.

        EMPATE-01 (27/07): o `store` do daemon vai junto. Ele nascia com um
        `StateStore` próprio e VAZIO, então este seletor não sabia qual perfil
        está ativo — e o desempate por incumbente
        (`ProfileManager._melhor_candidato`) ficaria cego justo no caminho do
        SINAL DE JOGO, que é onde a resposta importa. Passar o store é leitura:
        nada aqui chama `activate()`, que é quem escreve nele.
        """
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
        Ela chegava aqui com `wm_class` e mais nada, e o `MatchCriteria` é um E
        entre os campos preenchidos com alvo ausente reprovando por decisão
        escrita (`profiles/schema.py`, `_casa_sem_caixa`) — então qualquer perfil
        com `window_title_regex` ou `process_name` devolvia False SEMPRE, sem
        erro nenhum. Medido nos 15 perfis do disco dela: dos seis perfis de jogo,
        um só casava aqui, e por uma `wm_class` `steam_app_*` que a evidência
        nº 1 já pegava sozinha — a evidência nº 2 era letra morta.

        Tradeoff registrado (o mesmo que a AUTOMATISMO-MORTO-01 discute no
        cadeado, por outra porta): com o título valendo, um regex solto de
        título passa a poder declarar "é jogo" a partir de uma janela que não é
        jogo — medido no disco dela, uma aba de navegador chamada "Portal 2"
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
        """Reúne TODA evidência de `classify()` (NUMA-01) — roda no executor.

        O I/O de disco (marker do wrapper, perfis) e a sondagem de pid
        moram AQUI, nunca no provider injetado (que precisa ser leitura de
        bool cacheado, zero I/O — contrato de
        `backend_pydualsense.set_game_authority_provider`). Propaga
        qualquer exceção para o chamador (`_sync_game_signal`), que
        degrada para `unknown` (fail-safe).

        SINAL-DE-JOGO-01/E4 (26/08/2026): a quarta evidência — o PROCESSO do
        jogo vivo — entra aqui, e é a única que não depende do detector de
        janela nem do wrapper. **A casa já sabia e o produto não fazia:** a
        `steam_game_running_appid` responde essa pergunta desde 08/08, o
        próprio daemon já a chamava no MESMO tique lento (`_sondar_steam_jogo`,
        ABA-DO-JOGO-01, para a aba da janela) e o sinal de jogo a ignorava.

        **Custo por tique: zero a mais.** A varredura tem memória de 5 s
        (`VALIDADE_DA_VARREDURA_S`, BG-03) e as duas chamadas do tique caem na
        mesma foto; o positivo, ao contrário do negativo, é reconfirmado toda
        vez, então nada aqui vira sticky (veto do módulo `game_signal`).

        **Por que não ler `store.steam_jogo_lido`**, que a sonda já publica:
        aquele campo GUARDA a última resposta boa quando a sonda falha, e uma
        evidência que não decai prende a autoridade em `game` para sempre —
        exatamente o veto do `window_detect_last_class`.
        """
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
        # Correção pós-auditoria da Onda N: `marker_pid`/`exit_pid` correlacionam
        # um `last_exit` (arquivo GLOBAL) ao MESMO launch do `last_run` corrente
        # — sem isso, o `last_exit` tardio de um launch concorrente que falhou o
        # próprio `exec` invalidaria um `last_run` legítimo e mais novo (ver
        # `wrapper_game_running`).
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
            "session_open": self._any_game_session_open(),
            "now": time.time(),
        }

    async def _sync_game_signal(self) -> None:
        """Tick lento (~2s) do sinal "jogo real ativo" (NUMA-01).

        É esta fiação que ATIVA o gate NUMA-02/03 (dormente sem ela — os
        3684 testes da suíte REPLICA-03 passam byte-idênticos sem
        provider). Todo I/O mora em `_gather_game_signal_inputs` (roda no
        executor); a classificação em si (`classify` + histerese) é pura e
        barata, direto no event loop. Callbacks de transição são
        best-effort (`contextlib.suppress`) — falha de um passo não aborta
        o tick nem o outro callback.
        """
        signal = self._game_signal
        if signal is None:
            return
        from hefesto_dualsense4unix.daemon.subsystems.game_signal import classify

        anterior = signal.authority
        try:
            inputs = await self._run_blocking(self._gather_game_signal_inputs)
        except Exception as exc:
            logger.warning("game_signal_degradado", motivo=str(exc))
            signal.mark_degraded(str(exc))
            self._appid_da_evidencia = None
        else:
            raw = classify(**inputs)
            signal.evaluate(raw, session_open=bool(inputs["session_open"]))
            self._appid_da_evidencia = _o_appid_da_evidencia(inputs)
        novo = signal.authority
        if novo == anterior:
            return
        if anterior == "game" and novo == "daemon":
            _soltar_o_pad_do_lancamento(self)
        # GATILHO-DA-COR-01 (escolha dela, 12/08): a rajada de repintura da
        # Steam é por EVENTO, e a conexão é só o evento mais visível — abrir e
        # fechar jogo também a provoca. Esta transição É o "jogo abrindo/
        # fechando" que o produto já detecta (o mesmo sinal que governa o
        # `launch_env`), então é aqui que se ARMA. Quem espera a sequência
        # sossegar e escreve é o `reconnect_loop`, com o MESMO debounce das
        # conexões — um só gatilho, uma só repintura por rajada.
        # Sem gate de Modo Nativo, e nem na escrita desde 23/09/2026: a luz e o
        # número são do Hefesto no Nativo também
        # (`D-2309-NO-NATIVO-A-LUZ-E-O-NUMERO-SAO-DO-HEFESTO`), e o
        # `reescrever_lightbar_por_hidraw` escreve sob o `_output_mute`.
        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.daemon.connection import (
                armar_gatilho_da_cor_por_evento,
            )

            armar_gatilho_da_cor_por_evento(self, f"game_signal:{anterior}->{novo}")
        if novo == "daemon":
            with contextlib.suppress(Exception):
                defend = getattr(self.controller, "defend_display", None)
                if callable(defend):
                    defend()
        elif anterior == "daemon":
            with contextlib.suppress(Exception):
                replay = getattr(self.controller, "replay_retained_game_outputs", None)
                if callable(replay):
                    replay()

    # ------------------------------------------------------------------
    # ABA-DO-JOGO-01: há jogo da Steam aberto AGORA? (o fato passa a viajar)
    # ------------------------------------------------------------------

    #: Task da sonda por jogo da Steam. `pgrep` é subprocesso: um tique que ainda
    #: não voltou não pode ganhar companhia a cada 2 s. Molde (e ponto de
    #: cancelamento na saída do poll loop) do `_external_tick_task`.
    _steam_jogo_task: asyncio.Task[Any] | None = None

    def _schedule_steam_jogo_tick(self) -> None:
        """Tique lento (~2 s) da pergunta *"há jogo da Steam aberto?"*.

        ABA-DO-JOGO-01 (10/08/2026). Nenhuma capacidade nova: quem responde é a
        `steam_game_running_appid`, que existe desde 08/08 (RELANCAR-AGORA-01) e
        até hoje só era chamada por gesto dela, dentro da janela. O que muda é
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
        aba exatamente como ela estava. O contrário — tratar "não consegui
        perguntar" como "não há jogo" — sumiria com a aba debaixo dela no meio da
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
            appid = await self._run_blocking(steam_game_running_appid)
        except Exception as exc:  # sonda muda: o último fato continua valendo
            logger.debug("steam_jogo_sonda_falhou", err=str(exc))
            return
        with contextlib.suppress(Exception):
            self.store.set_steam_jogo_appid(appid)

    # ------------------------------------------------------------------
    # Poll loop (permanece aqui: testes fazem monkeypatch de daemon._poll_loop)
    # ------------------------------------------------------------------

    async def _poll_loop(self) -> None:
        period = 1.0 / max(1, self.config.poll_hz)
        battery = BatteryDebouncer()
        loop = asyncio.get_running_loop()
        next_rumble_assert_at: float = 0.0
        evdev_watchdog_next_at: float = 0.0
        # GRAB-DOBRADO-01: retomada do `EVIOCGRAB` do primário, no mesmo ritmo
        # do retry que o co-op já dava aos secundários (~2 s). Sem ela, uma
        # recusa transitória (troca de primário, Steam Input, replug) deixava o
        # P1 DOBRADO no jogo até o próximo replug ou restart do daemon.
        grab_reconcile_next_at: float = 0.0
        # FEAT-DSX-COOP-LOCAL-01: reconcilia os jogadores secundários (P2+) a cada
        # ~2s (enumerar evdevs todo tick é caro); o forward roda todo tick.
        coop_sync_next_at: float = 0.0
        # COR-01: reconcilia o registro de identidade (slots de sessão) a cada
        # ~2s. ANTES do gate de conexão de propósito: é este reconcile que
        # observa a sessão ESVAZIAR (zero controles → reservas expiram, D2) —
        # depois do gate ele nunca rodaria desconectado. Custo por tick: uma
        # comparação de float; o describe (getattrs) só no tick lento.
        identity_sync_next_at: float = 0.0
        # EXT-04: LED dos EXTERNOS no tick lento do daemon (leitura IPC virou
        # pura). Também ANTES do gate de conexão: o 8BitDo/Pro Controller
        # merece número mesmo sem nenhum DualSense plugado. No-op sem fiação
        # (backend fake) — custo por tick: uma comparação de float.
        external_led_next_at: float = 0.0
        # NUMA-01: sinal "jogo real ativo" no MESMO tick lento (~2s), TAMBÉM
        # antes do gate de conexão — o marker do wrapper e a janela do jogo
        # independem do controle estar plugado neste instante.
        game_signal_next_at: float = 0.0
        # ABA-DO-JOGO-01: sonda por jogo da Steam aberto, no MESMO tick lento e
        # pela MESMA razão de vir antes do gate de conexão — o jogo dela pode
        # estar aberto com o DualSense carregando na mesa, e a aba "No jogo" tem
        # de contar isso do mesmo jeito.
        steam_jogo_next_at: float = 0.0
        # PROTOCOLO-QUEDA-01: sonda da bateria, no MESMO intervalo do diário
        # (`INTERVALO_SONDA_S`, 30 s) — pedir mais vezes não adiantaria nada: o
        # `DiarioDaBateria.observar` se gateia pelo próprio relógio e devolveria
        # sem ler. Custo por tick sem sonda: uma comparação de float.
        battery_journal_next_at: float = 0.0
        # R-03: dreno da pendência de `mode` adiada pelo lock de gesto manual.
        # ~1 Hz (o lock é de 30 s — precisão de segundo basta) e TAMBÉM antes do
        # gate de conexão: um blip de link BT não pode fazer o modo do perfil
        # sumir de vez, que é justamente a queixa que o R-03 cura. Custo por
        # tick sem pendência: uma comparação de float.
        mode_pending_next_at: float = 0.0
        # O-NO-NASCE-FECHADO-01 (auditoria de 20/09/2026): a exposição do Modo
        # Nativo, reconciliada no MESMO tique lento e TAMBÉM antes do gate de
        # conexão — pela razão dos seis blocos acima e por uma própria: é com
        # o controle FORA da mesa que a lease tem de ser solta. Custo por
        # tique fora do Modo Nativo: uma comparação de float.
        exposicao_nativa_next_at: float = 0.0
        from hefesto_dualsense4unix.daemon.subsystems.coop import get_coop_manager
        from hefesto_dualsense4unix.daemon.subsystems.quem_mexe import anotar_o_primario
        previous_buttons: frozenset[str] = frozenset()
        # BUG-DAEMON-CONNECT-GHOST-INPUT-01: rastreia a borda
        # desconectado→conectado. Começa False (boot pode ser sem hardware);
        # vira True na 1ª leitura bem-sucedida, quando armamos o grace.
        was_connected = False

        def esquecer_a_leitura_publicada() -> None:
            """A mesa vazia no store e no `_last_state` (ONDA0-Z5/T1).

            UM DONO, DUAS PORTAS (27/09/2026). A queda chega a este laço pelo
            `is_connected()` que vira `False` (probe/unplug) OU pela leitura que
            levanta no meio do `read_state` — que é como um controle que some de
            vez aparece primeiro (`DiarioDaBateria.registrar_queda`). Só a
            primeira porta limpava: pela segunda, `was_connected` voltava a
            `False` sem apagar nada, e o daemon seguia dizendo a última leitura
            boa para uma mesa vazia. Medido no CI (corrida 36354426805) e num
            clone limpo: `test_borda_de_queda_limpa_o_estado_publicado` caía
            quando o `disconnect()` pousava com a leitura em voo no executor.
            """
            self.store.clear_controller_state()
            self._last_state = None

        while not self._is_stopping():
            tick_started = loop.time()
            if tick_started >= identity_sync_next_at:
                identity_sync_next_at = tick_started + 2.0
                self._sync_identity_registry()
                # O-MODO-XBOX-NAO-E-QUEDA-02, item 4: o posto de P1 segue a
                # carta 1 que o registro acabou de dar — antes do co-op, que
                # põe cada secundário no boneco da carta dele.
                self._seguir_a_carta()
                # AUTO-01.1: dois controles na mesa ligam a emulação sozinhos —
                # sem ela o co-op não existe e os quatro DualSense viram um
                # cursor só. Aqui, no MESMO tique do reconcile de identidade,
                # porque as duas coisas leem a mesma fonte barata
                # (`describe_controllers`) e porque isto TAMBÉM precisa rodar
                # antes do gate de conexão: é o segundo controle que interessa,
                # e a leitura do backend não depende do primário estar lendo
                # estado neste instante. Nunca derruba o poll loop.
                with contextlib.suppress(Exception):
                    self.aplicar_gamepad_para_multiplos_controles()
            if tick_started >= battery_journal_next_at:
                battery_journal_next_at = tick_started + INTERVALO_SONDA_S
                self._amostrar_bateria(tick_started)
            if tick_started >= external_led_next_at:
                external_led_next_at = tick_started + 2.0
                # HANG-01: nunca mais `await` inline — só AGENDA a task (o
                # poll loop segue SEMPRE, mesmo se o tick anterior travar).
                self._schedule_external_tick()
            if tick_started >= game_signal_next_at:
                game_signal_next_at = tick_started + 2.0
                await self._sync_game_signal()
            if tick_started >= steam_jogo_next_at:
                steam_jogo_next_at = tick_started + 2.0
                # ABA-DO-JOGO-01: AGENDA (não espera) — ver
                # `_schedule_steam_jogo_tick`, no molde do tique dos externos.
                self._schedule_steam_jogo_tick()
            if tick_started >= exposicao_nativa_next_at:
                exposicao_nativa_next_at = tick_started + 2.0
                # É AQUI que o Modo Nativo sobrevive a um reinício do daemon e
                # a um replug — os dois bloqueantes da auditoria de 20/09. O
                # boot NÃO chama `set_native_mode` (lê o flag do disco direto
                # em `_native_mode`), então a exposição não pode depender do
                # gesto; e a lease aponta para um `/dev/hidrawN` que o replug
                # refaz FECHADO. Nunca derruba o poll loop.
                self._reconciliar_exposicao_do_modo_nativo()
            if tick_started >= mode_pending_next_at:
                mode_pending_next_at = tick_started + 1.0
                # R-03: DEPOIS do `_sync_game_signal` de propósito — a guarda de
                # "jogo com a autoridade" tem de ler a autoridade deste tick, não
                # a de dois segundos atrás.
                with contextlib.suppress(Exception):
                    self._drenar_modo_pendente()
            # JOGADOR-2-REFEM-01 (10/08/2026): o co-op SOBE PARA CÁ, para antes
            # do gate de conexão — o sexto bloco a fazer essa viagem, pela mesma
            # razão dos cinco acima.
            #
            # O DEFEITO, medido lendo o laço: `coop.sync()` e `coop.forward_all()`
            # moravam DEPOIS do `if not self.controller.is_connected(): continue`.
            # Cada jogador secundário tem o SEU próprio controle físico e o SEU
            # próprio gamepad virtual, e nenhum dos dois depende do primário — mas
            # o `continue` levava tudo junto. Com o DualSense do P1 fora da mesa
            # (bateria, cabo solto, blip de BT), o jogador 2 ficava sem input no
            # meio da partida, sem uma linha no journal explicando.
            #
            # É o mesmo raciocínio já escrito para o LED dos externos duas telas
            # acima — *"o 8BitDo/Pro Controller merece número mesmo sem nenhum
            # DualSense plugado"* —, e vale ainda mais aqui: número é cosmética,
            # input é o produto.
            #
            # O `grace_passed` do primário continua sendo o gate, e sobe junto:
            # ele é o anti-ghost-input da conexão (`_input_ready_at`), um relógio
            # que segue correndo depois do unplug — então desconectar não o
            # rearma, e o P2 não paga o settling de um controle que nem está lá.
            grace_passed = tick_started >= self._input_ready_at
            if grace_passed:
                coop = get_coop_manager(self)
                if tick_started >= coop_sync_next_at:
                    coop.sync()
                    # A-MASCARA-SEGUE-O-ESTADO-01: no mesmo compasso, o juiz dos
                    # quatro bonecos pergunta ao estado se algum veste a máscara
                    # errada (o P1 não tinha quem perguntasse).
                    try:
                        reconciliar_as_mascaras(self)
                    except Exception as exc:  # nunca derruba o poll loop
                        logger.warning("mascara_reconciliacao_falhou", err=str(exc))
                    coop_sync_next_at = tick_started + 2.0
                coop.forward_all()
            # BUG-DAEMON-NO-DEVICE-FATAL-01: se o controller ainda não está
            # conectado (boot sem hardware ou pós-unplug), pula o tick
            # silenciosamente. O `reconnect_loop` cuida de retentar; quando
            # conectar, o tick seguinte volta a ler estado normalmente.
            if not self.controller.is_connected():
                # ONDA0-Z5/T1: BORDA de queda (conectado → desconectado) —
                # `was_connected` ainda guarda o valor de ANTES deste `if`.
                # Escreve "mesa vazia" no store e apaga `_last_state` (o slot
                # que `daemon.state_full` prioriza, CLUSTER-IPC-STATE-PROFILE-01)
                # UMA vez por borda, nunca a cada tick — o laço roda a 100 Hz
                # e reescrever `None` sobre `None` seria ruído. Sem isto, os
                # três handlers de estado (`daemon.status`, `state_full`,
                # `controller.list`) discordavam entre si porque dois deles
                # liam a última leitura boa e nunca souberam que ela caducou
                # (ONDA0-Z5 §2.2-2.3, medido: `connected: true, bt, 75%` com
                # zero controles na mesa). Quem apaga é
                # `esquecer_a_leitura_publicada`, o dono das duas portas.
                if was_connected:
                    esquecer_a_leitura_publicada()
                # BUG-DAEMON-CONNECT-GHOST-INPUT-01: desconexão detectada via
                # is_connected() (probe/unplug). Zera o baseline e rearma a
                # borda para que a próxima conexão refaça o settling.
                was_connected = False
                previous_buttons = frozenset()
                stop_event = self._stop_event
                assert stop_event is not None
                with contextlib.suppress(asyncio.TimeoutError):
                    await _esperar_o_tique(self, stop_event, period)
                    break
                continue
            try:
                state = await self._run_blocking(self.controller.read_state)
            except Exception as exc:
                logger.warning("poll_read_failed", err=str(exc), exc_info=True)
                # PROTOCOLO-QUEDA-01: a última carga conhecida ANTES de qualquer
                # reconexão. É o dado que transforma o próximo "desligou sozinho"
                # em resposta — e este caminho (erro de leitura) é o irmão do
                # `probe_offline` de `daemon/connection.py`.
                registrar_queda_da_bateria(self, "poll_read_failed", tick_started)
                # A MESMA BORDA, PELA OUTRA PORTA — ver `esquecer_a_leitura_publicada`.
                # Antes do `break` e do `reconnect`: depois do primeiro o laço
                # acabou, depois do segundo `was_connected` já é `False` — e o
                # store repetia a última leitura boa até o controle voltar.
                if was_connected:
                    esquecer_a_leitura_publicada()
                self.bus.publish(EventTopic.CONTROLLER_DISCONNECTED, {"reason": str(exc)})
                if self.config.auto_reconnect:
                    from hefesto_dualsense4unix.daemon.connection import reconnect

                    previous_buttons = frozenset()
                    was_connected = False
                    await reconnect(self)
                    continue
                break

            # BUG-DAEMON-CONNECT-GHOST-INPUT-01: borda desconectado→conectado.
            # Esta é a 1ª leitura após (re)conectar. Arma o grace-period: até
            # `_input_ready_at`, todo input emulado fica suprimido (ver gate
            # `input_ready` abaixo). O baseline de `previous_buttons` e do
            # edge-tracker do teclado é semeado a cada tick do grace (abaixo),
            # cobrindo o HID-raw cru (ex.: micBtn) e o snapshot evdev ainda
            # populando.
            if not was_connected:
                self._input_ready_at = tick_started + INPUT_GRACE_SEC
                was_connected = True
                logger.info(
                    "input_settling_started",
                    grace_sec=INPUT_GRACE_SEC,
                    transport=state.transport,
                )

            self.store.update_controller_state(state)
            # CLUSTER-IPC-STATE-PROFILE-01 (Bug A): publica o último state
            # no slot `_last_state` para `daemon.state_full` consumir
            # (em paralelo ao store, que mantém snapshot consolidado).
            self._last_state = state
            self.bus.publish(EventTopic.STATE_UPDATE, state)
            self.store.bump("poll.tick")

            if tick_started >= next_rumble_assert_at:
                self._reassert_rumble(tick_started)
                next_rumble_assert_at = tick_started + 0.200

            # FEAT-DSX-EVDEV-WATCHDOG-01: cross-check HID x evdev. Chegamos aqui só
            # com o HID conectado (gate acima) e lendo estado — se o evdev reader
            # ficou preso num node OBSOLETO (re-enumeração pós storm -71 / replug
            # rápido) sem receber ENODEV, o read_loop zumbi não levanta erro e o
            # controle fica "morto" sem sinal. Forçamos reabrir. IDLE-SAFE: só
            # dispara por TROCA real de node, nunca por ociosidade. Throttle p/
            # não escanear /dev/input todo tick; offload via _run_blocking.
            if tick_started >= evdev_watchdog_next_at:
                evdev_watchdog_next_at = tick_started + EVDEV_WATCHDOG_SEC
                heal = getattr(self.controller, "heal_evdev_if_stale", None)
                if heal is not None:
                    with contextlib.suppress(Exception):
                        if await self._run_blocking(heal):
                            self.store.bump("evdev.watchdog.reopen")

            # GRAB-DOBRADO-01: irmão do watchdog acima, e do retry que o co-op
            # já dava aos secundários. O watchdog cura o node OBSOLETO (troca de
            # nó); este cura o node CERTO com o `EVIOCGRAB` RECUSADO — o estado
            # que ficava `failed` para sempre porque `_reapply_grab` só roda no
            # (re)open e `_set_controller_grab` só no start da emulação. Sem
            # reabrir nada: uma comparação de string quando está tudo bem.
            if tick_started >= grab_reconcile_next_at:
                grab_reconcile_next_at = tick_started + GRAB_RECONCILE_SEC
                with contextlib.suppress(Exception):
                    from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                        reconciliar_grab_do_primario,
                    )

                    reconciliar_grab_do_primario(self)

            buttons_pressed = self._evdev_buttons_once()
            current_buttons = state.buttons_pressed

            # FEAT-DSX-GAMEPAD-ALWAYS-LIVE-01: o forward pro gamepad virtual é a
            # ROTA do controle pro JOGO — precisa sobreviver TANTO ao 'pause'
            # (daemon.pause) QUANTO ao 'modo jogo' (_emulation_suppressed). Antes
            # o dispatch do gamepad morava DENTRO dos dois gates de emulação de
            # DESKTOP: o `continue` do gate de pausa (abaixo) ocorria antes dele,
            # e ele ainda exigia `emu_active` (não-suprimido). Resultado: entrar
            # em modo jogo, pausar, ou renascer pausado no boot deixava o controle
            # MORTO no jogo — o controle físico fica EVIOCGRAB-grabado (gamepad =
            # fonte única) e o virtual parava de receber input = real escondido +
            # virtual mudo. Agora o gamepad é despachado AQUI, gateado SÓ pelo
            # grace-period (anti-ghost-input), com os botões CRUS: o jogo quer
            # PS/Options/dpad crus; a subtração de combo (abaixo) é proteção
            # contra vazamento pro DESKTOP e não se aplica ao gamepad.
            #
            # RELÊ o grace, e isto NÃO é linha repetida: desde a
            # JOGADOR-2-REFEM-01 (10/08/2026) o `grace_passed` também é calculado
            # lá em cima, antes do gate de conexão, para o co-op. Entre um ponto
            # e outro está a borda desconectado→conectado, que ARMA um grace novo
            # (`_input_ready_at = tick_started + INPUT_GRACE_SEC`). Apagar esta
            # linha por parecer duplicada faria o primário despachar com o valor
            # de ANTES da borda — ou seja, sem o settling anti-ghost, que é o
            # defeito inteiro que o BUG-DAEMON-CONNECT-GHOST-INPUT-01 curou.
            grace_passed = tick_started >= self._input_ready_at
            if grace_passed:
                # A-HAPTICA-QUEM-JOGA-01: a mão no controle do posto, com o que
                # este tique JÁ leu. Sem jogo aberto, um `getattr`.
                anotar_o_primario(self, state, buttons_pressed)
            gamepad_dispatched = False
            if grace_passed and self._gamepad_device is not None:
                self._dispatch_gamepad_emulation(state, buttons_pressed)
                if self._touchpad_reader is not None:
                    from hefesto_dualsense4unix.daemon.subsystems.mouse import (
                        discard_touchpad_motion,
                    )

                    discard_touchpad_motion(self)
                gamepad_dispatched = True

            # FEAT-DSX-COOP-LOCAL-01: o co-op local — repassar cada controle
            # SECUNDÁRIO ao SEU gamepad virtual (P2+) — morava AQUI, e subiu para
            # antes do gate de conexão em 10/08/2026 (JOGADOR-2-REFEM-01). O
            # comportamento é o mesmo em tudo o que este bloco garantia:
            # sobrevive a pause e ao modo jogo (é rota pro jogo), é gateado só
            # pelo grace, e a reconciliação segue throttada em ~2 s. O que mudou
            # é que ele deixou de ser refém do controle do P1 estar plugado.
            # A leitura do primário continua abaixo, onde sempre esteve.

            # BUG-DAEMON-CONNECT-GHOST-INPUT-01: gate de assentamento. Enquanto
            # `loop.time() < _input_ready_at`, NÃO despacha teclado/mouse/hotkey
            # nem publica BUTTON_DOWN/UP. Continua lendo estado, atualizando o
            # store e publicando STATE_UPDATE/bateria normalmente. Durante o
            # grace, mantemos `previous_buttons` sincronizado ao estado atual e
            # semeamos o edge-tracker do teclado SEM emitir, de modo que ao fim
            # do settling botões fantasma/segurados na conexão sejam o baseline
            # (só disparam quando soltos e re-pressionados).
            # FEAT-DAEMON-PAUSE-RESUME-01: além do grace, respeita _paused — mas
            # isso gateia mouse/teclado/hotkey/edges; o gamepad já foi despachado
            # acima e NÃO é congelado por pausa/supressão.
            # FEAT-NATIVE-MODE-01: o Modo Nativo congela o mesmo dispatch pelo
            # próprio flag (não via pause), então `daemon.resume` NÃO "des-solta"
            # o controle enquanto o Modo Nativo estiver ativo.
            input_ready = grace_passed and not self._paused and not self._native_mode
            if not input_ready:
                # FEAT-PARITY-REVIEW-01 (touchpad/nativo): enquanto o input está
                # congelado (Modo Nativo, pausa ou grace-period) ninguém drena o
                # touchpad. Sem isto o _accum_dx/dy do TouchpadReader cresce a
                # sessão inteira e vira um SALTO de cursor quando a emulação de
                # mouse volta (a saída do Nativo restaura o mouse do stash). Drena
                # a cada tick — no-op quando não há touchpad reader.
                if self._touchpad_reader is not None:
                    from hefesto_dualsense4unix.daemon.subsystems.mouse import (
                        discard_touchpad_motion,
                    )

                    discard_touchpad_motion(self)
                if self._keyboard_device is not None:
                    self._prime_keyboard_emulation(buttons_pressed)
                previous_buttons = current_buttons
                self.store.bump("input.settling.tick")
                if battery.should_emit(state.battery_pct, tick_started):
                    self.bus.publish(EventTopic.BATTERY_CHANGE, state.battery_pct)
                    battery.mark_emitted(state.battery_pct, tick_started)
                    self.store.bump("battery.change.emitted")
                    if self._plugins_subsystem is not None:
                        self._plugins_subsystem.dispatch_battery_change(state.battery_pct)
                elapsed = loop.time() - tick_started
                sleep_for = period - elapsed
                if sleep_for > 0:
                    stop_event = self._stop_event
                    assert stop_event is not None
                    with contextlib.suppress(asyncio.TimeoutError):
                        await _esperar_o_tique(self, stop_event, sleep_for)
                        break
                continue

            # FEAT-HOTKEY-COMBO-NO-LEAK-01: não despacha à emulação de DESKTOP os
            # botões de um combo de hotkey em formação (PS+Options, PS+dpad).
            # Senão 'options'→Meta (e dpad→setas) vazam pro desktop ao usar o
            # combo, e se a supressão ligar no mesmo tick o release nunca é
            # enviado → o modificador trava ("Control/Meta sempre segurado").
            emu_buttons = buttons_pressed
            if self._hotkey_manager is not None:
                blocked = self._hotkey_manager.combo_buttons_active(buttons_pressed)
                if blocked:
                    emu_buttons = buttons_pressed - blocked

            # Mouse/teclado de DESKTOP: gateados por emu_active (modo jogo) e só
            # quando o gamepad NÃO foi despachado (exclusão mútua — com o gamepad
            # ligado, o controle vai pro jogo, não pro cursor/teclado).
            #
            # EMULACAO-NO-JOGO-01: o `not gamepad_dispatched` NÃO basta, e nunca
            # bastou. Ele lê a ausência do vpad como permissão, e a exceção do
            # Steam Input derruba o vpad de propósito com o jogo aberto — a
            # proteção virava a porta de entrada do Alt+Tab do R1 dentro da
            # partida (9/9 episódios medidos no journal dela). O termo novo
            # pergunta "há jogo com autoridade?" em vez de "o vpad despachou?".
            # Ele apenas ESTREITA o predicado (nunca alarga: alargar reabriria o
            # "real escondido + virtual mudo" registrado acima).
            emu_active = not self._emulation_suppressed
            motivo_jogo = (
                self._jogo_no_controle_do_desktop() if not gamepad_dispatched else None
            )
            if motivo_jogo is not None:
                self._calar_emulacao_de_desktop(motivo_jogo, emu_buttons)
            elif self._emu_calada_motivo:
                self._liberar_emulacao_de_desktop(emu_buttons)
            if not gamepad_dispatched and motivo_jogo is None:
                if self._mouse_device is not None and emu_active:
                    self._dispatch_mouse_emulation(state, emu_buttons)
                elif self._touchpad_reader is not None:
                    # B4: emulação off/suprimida → descarta o movimento do
                    # touchpad acumulado, senão o cursor pula ao religar.
                    from hefesto_dualsense4unix.daemon.subsystems.mouse import (
                        discard_touchpad_motion,
                    )

                    discard_touchpad_motion(self)

                if self._keyboard_device is not None and emu_active:
                    self._dispatch_keyboard_emulation(emu_buttons)

            # OS ATALHOS DO PS LEEM OS BOTÕES DE CADA CONTROLE NA MESA, cada um
            # com o aperto dele (`poll.botoes_de_cada_controle`, desde o item 5
            # da O-MODO-XBOX-NAO-E-QUEDA-02). O vpad do P1 recebeu
            # `buttons_pressed` lá em cima, e só ele.
            from hefesto_dualsense4unix.daemon.subsystems.poll import observar_os_atalhos

            observar_os_atalhos(self, buttons_pressed, now=tick_started)

            if self._plugins_subsystem is not None:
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

            if battery.should_emit(state.battery_pct, tick_started):
                self.bus.publish(EventTopic.BATTERY_CHANGE, state.battery_pct)
                battery.mark_emitted(state.battery_pct, tick_started)
                self.store.bump("battery.change.emitted")
                if self._plugins_subsystem is not None:
                    self._plugins_subsystem.dispatch_battery_change(state.battery_pct)

            elapsed = loop.time() - tick_started
            sleep_for = period - elapsed
            if sleep_for > 0:
                stop_event = self._stop_event
                assert stop_event is not None
                with contextlib.suppress(asyncio.TimeoutError):
                    await _esperar_o_tique(self, stop_event, sleep_for)
                    break

        # HANG-01: ao sair do poll loop (stop pedido ou erro fatal), não
        # deixa a task do tick de externos pendurada — best-effort (só pede
        # o cancelamento; ninguém aqui espera por ela, `shutdown()` já cancela
        # `_tasks` e derruba o executor).
        tick_task = self._external_tick_task
        if tick_task is not None and not tick_task.done():
            tick_task.cancel()
        # ABA-DO-JOGO-01: a sonda da Steam é agendada pelo mesmo laço e sai pela
        # mesma porta — best-effort, igual à de cima.
        steam_task = self._steam_jogo_task
        if steam_task is not None and not steam_task.done():
            steam_task.cancel()

    # ------------------------------------------------------------------
    # Helpers internos
    # ------------------------------------------------------------------

    def _install_signal_handlers(self, loop: asyncio.AbstractEventLoop) -> None:
        for sig in (signal.SIGINT, signal.SIGTERM):
            with contextlib.suppress(NotImplementedError):
                loop.add_signal_handler(sig, self.stop)

    async def _run_blocking(self, fn: Callable[..., Any], *args: Any) -> Any:
        assert self._executor is not None, "executor não inicializado"
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._executor, fn, *args)

    async def _run_external_blocking(self, fn: Callable[..., Any], *args: Any) -> Any:
        """Como `_run_blocking`, mas no pool DEDICADO `hefesto-ext` (HANG-01).

        Isola o tick de LED dos externos (`_sync_external_leds`) do pool
        `hefesto-hid` de que `read_state`/`_gather_game_signal_inputs`/o
        watchdog evdev dependem — um wedge aqui vaza no máximo o(s)
        worker(s) deste pool próprio, nunca aquele.
        """
        assert self._external_executor is not None, (
            "external executor não inicializado"
        )
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._external_executor, fn, *args)

    def _is_stopping(self) -> bool:
        return self._stop_event is not None and self._stop_event.is_set()

    def _arm_input_grace(self) -> None:
        """Rearma o período de assentamento pós-conexão (BUG-DAEMON-CONNECT-
        GHOST-INPUT-01).

        Usado por `connection.reconnect`/`reconnect_loop` na transição online
        para garantir que o input emulado fique suprimido por `INPUT_GRACE_SEC`
        mesmo quando o poll loop não chega a observar `is_connected() == False`
        entre o unplug e o replug (ex.: reconexão rápida via probe). Encapsula
        a constante e o relógio do event loop para não vazar aritmética de
        tempo para `connection.py`.

        Best-effort fora de um event loop (ex.: chamado em teardown): se não
        houver loop rodando, não há grace a armar.
        """
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        self._input_ready_at = loop.time() + INPUT_GRACE_SEC

    # =================================================================
    # MOVER-UM-POR-VEZ-01 (23/09/2026): a central do rádio
    # =================================================================
    #
    # No fim da classe porque este arquivo é citado por número de linha, e
    # código novo no meio deslocaria as âncoras. O campo mora aqui pela mesma
    # razão: num dataclass, um campo com default depois dos métodos é um campo.

    #: CentralDoRadio (mover, parear, equilibrar e conferir) ou None — no modo
    #: falso ela não sobe: um daemon de fumaça não pareia nada no rádio dela.
    _central_do_radio: Any = None

    async def _start_central_do_radio(self) -> None:
        """Sobe a central e abre o dono do BlueZ — decisão de quem coordena, 23/09.

        O primeiro ``bluez_dbus.dono()`` abre o Gio de forma síncrona (até ~5 s
        no pior caso), e pagá-lo aqui, num fio, é o que impede o primeiro gesto
        dela de pagá-lo. Um erro vira ``_failed_subsystems`` pelo ``_safe_start``.
        """
        if os.environ.get("HEFESTO_DUALSENSE4UNIX_FAKE") == "1":
            return
        from hefesto_dualsense4unix.integrations.central_do_radio import CentralDoRadio

        central = CentralDoRadio(movimento=self._movimento_para_a_central)
        self._central_do_radio = central
        await asyncio.to_thread(central.ligar)
        # A-SOBRA-DO-BOND-SAI-SOZINHA-01: a chave que um mover feito pela
        # metade deixou num adaptador em que o controle não mora sai sozinha.
        central.comecar_a_faxina()

    def _movimento_para_a_central(self, uniq: str) -> float | None:
        """Os Hz do nó de movimento deste controle AGORA, pelo ``SensorHub`` do IPC
        — o dono do número (AR-MEDIDO-01). ``None`` = não sei."""
        servidor = self._ipc_server
        garantir = getattr(servidor, "_garantir_sensor_hub", None)
        if not callable(garantir):
            return None
        hz = garantir().hz_do_movimento(uniq)
        return float(hz) if isinstance(hz, (int, float)) and not isinstance(hz, bool) else None

    def _garantir_sensor_hub(self) -> Any:
        """O ``SensorHub`` da sessão — o MESMO do IPC —, para a mira do tique.

        A-MIRA-POR-MOVIMENTO-NA-TELA-01, 23/09/2026. **A MIRA NUNCA ANDOU NO
        PRODUTO, e a causa é esta ausência.** O motor
        (`gamepad.aplicar_o_movimento`) pergunta
        ``getattr(daemon, "_garantir_sensor_hub", None)`` e, sem resposta,
        devolve os quatro eixos intactos. Quem chama o motor são os dois laços
        do tique — `dispatch_gamepad(self, …)` e `CoopManager.forward_all` —, e
        os dois passam ESTE objeto. O método só existia no `IpcServer`. Três
        dublês de daemon, em dezessete réguas da MOVIMENTO-EM-QUALQUER-MASCARA-01,
        penduravam `SimpleNamespace(_garantir_sensor_hub=lambda: hub)`: o dublê
        tinha o que o daemon real não tem, e a mira ficou verde sem nunca mover
        um eixo. A régua que monta o `Daemon` real é
        `tests/unit/test_a_mira_por_movimento_na_tela.py`.

        UM HUB SÓ POR SESSÃO, e é o do IPC: dois hubs abririam dois leitores no
        mesmo nó «Motion Sensors» e duas máquinas de `EVIOCGRAB` brigando pelo
        interruptor de sensor dela. O irmão logo acima
        (`_movimento_para_a_central`) já pergunta ao mesmo dono.

        SEM SERVIDOR (o instante antes de o IPC subir, ou um IPC que caiu) a
        resposta é :data:`HUB_AUSENTE`: as duas torneiras dele dizem ``None``,
        que para o motor é *"sem movimento desta peça"*, e os eixos saem como
        entraram. Devolver ``None`` faria o motor tropeçar em
        ``None.velocidade_do_movimento`` e registrar um aviso por tique — 60 por
        segundo no journal dela.
        """
        garantir = getattr(self._ipc_server, "_garantir_sensor_hub", None)
        if not callable(garantir):
            return HUB_AUSENTE
        return garantir()

    def _garantir_cursor_do_toque(self) -> Any:
        """O cursor que o touchpad move pelo Hefesto — um por sessão, ou ``None``.

        NO-MODO-XBOX-TUDO-FUNCIONA-01 (28/09/2026), o arranjo «o touchpad move o
        cursor» da resposta dela. Com o controle virtual de pé não há mouse
        emulado (a exclusão mútua da Navegação), e o dedo precisa de um nó que
        o computador leia como ponteiro: nasce aqui, na primeira vez que uma
        peça o pede (`gamepad.aplicar_o_toque`), e sai com o controle virtual
        ou quando ninguém mais o quer (`gamepad.soltar_o_cursor_do_toque`).

        Mora no daemon concreto, como o `_garantir_sensor_hub`: o motor o pede
        por `getattr`, e um daemon de teste sem ele não cria nó nenhum. Um
        `start()` que falha vira ``False`` — *"tentei"* —, para o tique não
        tentar criar um nó por quadro; a saída do controle virtual o zera.
        """
        cursor = getattr(self, "_cursor_do_toque", None)
        if cursor is not None:
            return cursor or None
        from hefesto_dualsense4unix.integrations.uinput_mouse import CursorDoToque

        novo = CursorDoToque()
        if not novo.start():
            # `Any`: o mesmo atributo guarda o nó, o ``False`` do «tentei» e o
            # ``None`` da saída (`daemon.protocols.DaemonProtocol`).
            self._cursor_do_toque: Any = False
            return None
        self._cursor_do_toque = novo
        return novo


#: Os campos da saída por controle que a economia põe no teto — a luz, o
#: degrau das luzes de número e os dois gatilhos (`profiles.schema.
#: A_ECONOMIA_EM_CADA_PECA`; a vibração não é campo da saída).
CAMPOS_DO_TETO_DA_ECONOMIA: Final[tuple[str, ...]] = (
    "led", "player_led_brightness", "trigger_left", "trigger_right",
)


def _soltar_o_teto_de_quem_entra(daemon: Any, antes: Any) -> None:
    """Solta da camada da usuária o teto de quem ENTRA na economia.

    O TETO FICA POR CIMA DA CAMADA DELA (26/09/2026,
    A-GESTAO-DOS-CONTROLES-NO-PRODUTO-01). A reativação `system` de
    :meth:`Daemon.reaplicar_se_a_economia_mudou` não solta a camada da
    usuária, e o que o «Aplicar» deixou nela atravessava: com a economia
    ligada DEPOIS de um «Aplicar», o P2 ficava a 70% e no Médio. Quem entra na
    economia solta, só nele, os campos que ela põe no teto
    (:data:`CAMPOS_DO_TETO_DA_ECONOMIA`), e a ativação o publica na camada do
    PERFIL com o teto — o mesmo lugar em que o «Aplicar» põe o controle em
    economia (`DraftApplier._publicar_a_economia`), pelo mesmo dono do teto
    (`manager._perfil_na_economia`). O que ela escolheu está no perfil (as
    abas gravam no clique), e é o que a ativação republica.

    A «Bateria Longa» da mesa que liga agora solta todo controle; a que já
    estava ligada não solta ninguém (todos já estavam no teto). Quem SAI da
    economia não solta nada: o ajuste dela volta a valer por cima.

    Mora no fim do módulo, e o método a chama numa linha que ocupou uma linha
    em branco, de propósito: as citações `arquivo:linha` deste arquivo (no
    `docs/data/mapa-controles.csv` e em outros módulos) não andam por causa
    desta cura.
    """
    from hefesto_dualsense4unix.profiles.schema import economia_da_declaracao

    mesa_antes, ligados_antes = economia_da_declaracao(antes)
    mesa, ligados = economia_da_declaracao(daemon._maquina)
    if mesa and mesa_antes:
        return
    entraram: frozenset[str] | None = None if mesa else ligados - ligados_antes
    if entraram is not None and not entraram:
        return
    # `getattr` duplo: o gancho do `machine.declare` roda também num daemon
    # ainda sem controle (e na régua do gancho, que não o monta).
    soltar = getattr(getattr(daemon, "controller", None), "clear_user_output_fields", None)
    if callable(soltar):
        with contextlib.suppress(Exception):
            soltar(entraram, CAMPOS_DO_TETO_DA_ECONOMIA)


class _HubAusente:
    """O hub que ainda não há: as duas torneiras do roteador respondem ``None``.

    ``None`` é a resposta que o `SensorHub` já dá a *"não há leitor para esta
    peça"* (`velocidade_do_movimento`, `angulo_do_movimento`), e é por isso que
    o motor a trata sem um `if` a mais.
    """

    def velocidade_do_movimento(self, uniq: str) -> None:
        return None

    def angulo_do_movimento(self, uniq: str) -> None:
        return None

    def aceleracao_do_movimento(self, uniq: str) -> None:
        return None

    def toque_da_peca(self, uniq: str) -> None:
        return None


#: Um só, sem estado: é resposta, não recurso.
HUB_AUSENTE = _HubAusente()


# ---------------------------------------------------------------------------
# O APERTO ACORDA O TIQUE — O-BOTAO-CHEGA-AO-JOGO-COMO-ELE-E-01-NA-HORA (02/10/2026)
# ---------------------------------------------------------------------------
#
# As três esperas do `_poll_loop` (o controle fora da mesa, o assentamento e o
# fim do tique) chamam `_esperar_o_tique` no lugar do
# `asyncio.wait_for(stop_event.wait(), timeout=...)`, com o mesmo contrato:
# volta quando a parada chega e levanta `asyncio.TimeoutError` quando o prazo
# acaba. No meio, o aperto que o leitor avisa (`evdev_reader.definir_o_despertador`)
# acorda uma volta SÓ DO JOGO (`_volta_do_aperto`): o P1 e os jogadores 2 a 4
# recebem o botão na hora. O resto (o `poll.tick`, a bateria, os atalhos do PS,
# o mouse e o teclado emulados) fica no relógio do período, porque há quem conte
# voltas como tempo: o cursor do mouse emulado anda `velocidade / poll_hz` por
# volta (`uinput_mouse.py`).
#
# Funções de módulo, e não métodos, no fim do arquivo: o dublê do laço roda o
# `_poll_loop` de produção, e toda leitura nova de `self.` lá dentro exigiria
# um irmão nele (`test_o_duble_do_poll_loop_acompanha_o_produto.py`); e as
# citações `lifecycle.py:N` de cima não andam.

#: Duas voltas do jogo nunca a menos disto: no máximo 250 por segundo, com
#: quantos controles houver.
INTERVALO_MINIMO_DA_VOLTA_S = 0.004


class _OAperto:
    """O evento do aperto de UM laço, e a hora da última volta do jogo."""

    __slots__ = ("evento", "laco", "ultima_volta")

    def __init__(self, laco: asyncio.AbstractEventLoop) -> None:
        from hefesto_dualsense4unix.core.evdev_reader import definir_o_despertador

        self.laco = laco
        self.evento = asyncio.Event()
        self.ultima_volta = laco.time()
        evento = self.evento

        def acordar() -> None:
            # Roda na thread do leitor: só agenda o `set` no laço, e nada depois
            # de o laço fechar (o daemon parado não deixa o leitor levantar).
            if not laco.is_closed():
                laco.call_soon_threadsafe(evento.set)

        definir_o_despertador(acordar)


def _o_aperto_do_laco(daemon: Any) -> _OAperto:
    """O `_OAperto` do laço que roda agora, ligado ao despertador do leitor."""
    laco = asyncio.get_running_loop()
    aperto = getattr(daemon, "_o_aperto_do_laco", None)
    if not isinstance(aperto, _OAperto) or aperto.laco is not laco:
        aperto = _OAperto(laco)
        daemon._o_aperto_do_laco = aperto
    return aperto


async def _esperar_o_tique(daemon: Any, stop_event: asyncio.Event, timeout: float) -> None:
    """A espera do laço, que acorda com a parada OU com o aperto.

    Volta quando a parada chega; levanta `asyncio.TimeoutError` quando o prazo
    acaba, como o `asyncio.wait_for(stop_event.wait(), timeout)` que ela
    substitui. Cada aperto avisado no meio roda `_volta_do_aperto`, nunca a
    menos de `INTERVALO_MINIMO_DA_VOLTA_S` da volta anterior (a do relógio
    conta: ela acabou de rodar quando a espera começa) nem da próxima volta do
    relógio, que então leva o aperto ela mesma.
    """
    aperto = _o_aperto_do_laco(daemon)
    laco = aperto.laco
    prazo = laco.time() + timeout
    aperto.ultima_volta = laco.time()
    parada = laco.create_task(stop_event.wait())
    try:
        while True:
            resto = prazo - laco.time()
            if resto <= 0:
                raise asyncio.TimeoutError
            acordou = laco.create_task(aperto.evento.wait())
            try:
                await asyncio.wait(
                    (parada, acordou), timeout=resto, return_when=asyncio.FIRST_COMPLETED
                )
            finally:
                acordou.cancel()
            if stop_event.is_set():
                return
            if not aperto.evento.is_set():
                continue  # o prazo acabou
            aperto.evento.clear()
            cedo = aperto.ultima_volta + INTERVALO_MINIMO_DA_VOLTA_S - laco.time()
            if cedo > 0:
                await asyncio.wait((parada,), timeout=min(cedo, max(prazo - laco.time(), 0.0)))
                if stop_event.is_set():
                    return
            if prazo - laco.time() < INTERVALO_MINIMO_DA_VOLTA_S:
                continue  # a volta do relógio está mais perto que o teto: ela leva
            _volta_do_aperto(daemon)
            aperto.ultima_volta = laco.time()
    finally:
        parada.cancel()


def _volta_do_aperto(daemon: Any) -> None:
    """A volta que o aperto acorda: SÓ o caminho do jogo. Nunca levanta.

    Os mesmos portões do tique: o assentamento da conexão (`_input_ready_at`)
    segura os dois; o P1 só com o vpad de pé, a leitura do último tique e o
    controle na mesa. O `dispatch_gamepad` lê os botões do retrato do leitor
    (O-BOTAO-CHEGA-AO-JOGO-COMO-ELE-E-01), e o analógico é o do último tique.
    """
    try:
        if asyncio.get_running_loop().time() < daemon._input_ready_at:
            return
        from hefesto_dualsense4unix.daemon.subsystems.coop import get_coop_manager

        daemon.store.bump("poll.volta_do_aperto")
        get_coop_manager(daemon).forward_all()
        estado = getattr(daemon, "_last_state", None)
        if (
            daemon._gamepad_device is not None
            and estado is not None
            and daemon.controller.is_connected()
        ):
            daemon._dispatch_gamepad_emulation(estado, daemon._evdev_buttons_once())
    except Exception as exc:  # a volta acordada nunca derruba o laço
        logger.debug("volta_do_aperto_falhou", err=str(exc))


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
