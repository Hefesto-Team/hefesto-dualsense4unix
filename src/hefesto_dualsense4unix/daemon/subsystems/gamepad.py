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
  - **A marca esconde o FÍSICO; ela não tira o Hefesto da frente**
    (ESCONDER-EM-VEZ-DE-SAIR-01, 09/08/2026 — decisão dela). Um controle
    duplicado se cura por dois lados: escondendo o virtual (o produto saindo de
    cena) ou escondendo o físico (o produto ficando). O caminho escolhido é o
    segundo, e o mecanismo é o MESMO na direção contrária — o `hide` do broker
    de hidraw, que é o estado canônico desta casa desde sempre.

    NOTA DATADA — o que morreu aqui em 09/08, e a medição que o matou: até esta
    data a exceção soltava o grab, mandava o broker `restore_all` e **suspendia
    os gamepads virtuais** (`suspend_vpads_for_steam_input`). Curava o duplicado
    com UM controle e derrubava o jogador 2 junto, porque o jogador 2 **é** um
    gamepad virtual — `coop_derrubado_pela_excecao_steam_input`, vinte
    ocorrências no journal dela em 08/08. O raciocínio antigo não estava errado
    sobre o duplicado; estava errado sobre o preço, que ninguém tinha declarado.
    As funções da suspensão continuam neste arquivo, documentadas e testadas,
    mas **fora do caminho da exceção** — ver `suspend_vpads_for_steam_input`.
  - **A exceção mexe na ENTRADA, e só nela** (NOTA DATADA, 07/08/2026): a casa
    dizia *"o Hefesto sai da frente"*, e a medição dela de 06/08
    (`docs/process/sprints/arquivados/2026-08-06-CONTROLE-SONY-MEDIDO-01-o-experimento-que-decide-metade-da-doutrina.md`,
    seção *A INVERSÃO*, grau MEDIDO) mostrou que a frase é meia verdade.
    **Nenhum caminho fecha o handle de saída**: os chamadores de
    `steam_input_excecao_ativa` estão todos NESTE arquivo, nenhum em `core/`, e
    por isso lightbar, gatilhos, vibração e LED de jogador seguem sendo
    escritos no físico durante a exceção inteira. Com o Jogo Fictício 11 aberto,
    os gatilhos dela seguraram duros e o vermelho dela ficou. Com a inversão de
    09/08 isso deixou de ser meia verdade e virou verdade inteira: a entrada
    também continua sendo do Hefesto.
"""
from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING, Any, Literal

from hefesto_dualsense4unix.profiles.schema import MOTOR_PCT_PADRAO
from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:
    from hefesto_dualsense4unix.daemon.lifecycle import DaemonConfig
    from hefesto_dualsense4unix.daemon.protocols import DaemonProtocol
    from hefesto_dualsense4unix.integrations.virtual_pad import VirtualPad

logger = get_logger(__name__)

#: VPAD-01/VPAD-02: cooldown (s) COMPARTILHADO entre as duas bordas de rebackend
#: do vpad do P1 (uinput→uhid): a promoção do hotplug (`reconnect_loop`) e o
#: "botão de força" da GUI (re-selecionar DualSense). O precheck
#: `uhid_available()` pega o uhid quebrado ANTES do device existir (nó ausente,
#: sem ACL); não pega o que aceita o CREATE2 e nunca faz bind (kernel sem
#: `hid_playstation`, MAC duplicado). Sem a trava, cada reconexão BT (frequente
#: nesta máquina) ou clique repetido na GUI derrubaria e recriaria o vpad
#: uinput que FUNCIONA — input drop em loop no meio do jogo. O apply de
#: perfil/autoswitch nem chega ao cooldown: o latch do BT-04(b) veta a promoção
#: por origem automática em `_deve_promover_backend`.
REBACKEND_COOLDOWN_SEC = 30.0

#: R-04/R-06 (auditoria 23/07): período (s) da reconciliação de LAUNCH que o
#: `dispatch_gamepad` dispara — arming do modo do perfil pelo marker do wrapper
#: e liga/desliga da exceção de Steam Input. Custo por tick sem vencimento: uma
#: comparação de float (o mesmo padrão dos throttles do `_poll_loop`). 1 Hz é a
#: cadência do dreno de pendência do R-03 e é folgada para o que se mede aqui:
#: o wrapper grava o marker segundos antes de o jogo enumerar controles.
LAUNCH_RECONCILE_INTERVAL_SEC = 1.0

#: JOGO-01: período (s) do VIGIA da exceção de Steam Input — a task que assume a
#: reconciliação de launch enquanto o vpad está suspenso. Ela existe porque o
#: tick canônico (`dispatch_gamepad`) é chamado pelo poll loop SÓ quando
#: `daemon._gamepad_device is not None` (`lifecycle._poll_loop`): retirar o vpad
#: apagaria a própria reconciliação que teria de trazê-lo de volta, e a usuária
#: ficaria sem gamepad virtual até reiniciar o daemon. Mesma cadência do
#: `LAUNCH_RECONCILE_INTERVAL_SEC` de propósito — é o MESMO trabalho, só que por
#: outro carregador enquanto o vpad não existe.
STEAM_INPUT_VIGIA_INTERVAL_SEC = 1.0

# ---------------------------------------------------------------------------
# VERDADE-01 — o desfecho de um pedido de emulação
# ---------------------------------------------------------------------------

#: VERDADE-01 (18/08): `start_gamepad_emulation` devolvia **True** para três
#: desfechos diferentes — aplicou, já estava e foi RECUSADO pelo gate R-04 — e
#: quem chamava não tinha como distinguir. Efeito medido na noite de 18→19/08:
#: o autoswitch registrava `mode=aplicado` numa troca RECUSADA, acreditava ter
#: convergido e pedia de novo na volta seguinte; como a divergência entre o
#: perfil (`xbox`) e o vivo (`dualsense`) nunca sumia, o pedido se repetia e o
#: journal encheu de `vpad_recriacao_bloqueada_por_jogo` alternando as duas
#: máscaras enquanto ela jogava.
#:
#: O vocabulário é de STRING e espelha o dos appliers de perfil
#: (`daemon.lifecycle`: `"aplicado"`/`"adiado_lock_manual"`/`"ignorado_*"`) —
#: é o padrão desta árvore para retorno rico legível no journal:
#:
#:   - ``"aplicado"``            — o vpad foi criado/recriado com a máscara pedida;
#:   - ``"ja_estava"``           — no-op idempotente (mesma máscara, backend são);
#:   - ``"bloqueado_por_jogo"``  — R-04: recriar AGORA arrancaria o controle do
#:                                 jogo aberto. A emulação segue ATIVA, com a
#:                                 máscara ANTERIOR;
#:   - ``"recusado_steam_input"``— JOGO-01: apply automático num appid da
#:                                 allowlist, onde o dispositivo do jogo era o
#:                                 físico. NOTA DATADA — 09/08/2026
#:                                 (ESCONDER-EM-VEZ-DE-SAIR-01): essa premissa
#:                                 se inverteu (no jogo marcado o dispositivo é
#:                                 o vpad), o gate caiu, e HOJE nenhum caminho
#:                                 devolve este desfecho. O nome fica porque é
#:                                 vocabulário publicado (`__all__`, e o
#:                                 `lifecycle` o cita); quem o reintroduzir tem
#:                                 de derrubar antes o teste
#:                                 `test_apply_automatico_volta_a_ser_aceito_no_jogo_marcado`;
#:   - ``"falhou"``              — a factory não devolveu device nenhum;
#:   - ``"desligado"``           — o pedido era desligar e o vpad foi parado.
EMU_APLICADO = "aplicado"
EMU_JA_ESTAVA = "ja_estava"
EMU_BLOQUEADO_POR_JOGO = "bloqueado_por_jogo"
EMU_RECUSADO_STEAM_INPUT = "recusado_steam_input"
EMU_FALHOU = "falhou"
EMU_DESLIGADO = "desligado"

#: Os desfechos em que a emulação está ATIVA ao final — o que o `bool` histórico
#: de `start_gamepad_emulation`/`set_gamepad_emulation` sempre quis dizer
#: ("ativo ao final", não "aplicou o pedido"). O bool continua sendo isto, byte
#: a byte; quem precisa da verdade inteira lê o desfecho.
DESFECHOS_EMULACAO_ATIVA = frozenset(
    {EMU_APLICADO, EMU_JA_ESTAVA, EMU_BLOQUEADO_POR_JOGO}
)

#: VERDADE-01: as origens que são GESTO DELA e por isso nunca são barradas pelo
#: gate R-04 (a última palavra é sempre da usuária).
#:
#:   - ``"manual"`` — o toggle/máscara na GUI, no applet, na CLI ou no IPC;
#:   - ``"gesto_de_perfil"`` — ela ATIVOU um perfil na mão (`profile.switch` da
#:     GUI/applet ou o PS+D-pad no controle). `apply_profile_mode` só carimba
#:     esta origem quando recebeu `origin="manual"`, que nas rotas de ativação
#:     é exclusivamente gesto dela — autoswitch, launch, sinal de jogo e dreno
#:     de pendência têm origens próprias. É "profile" em TODO o resto (não
#:     grava preferência em disco, não promove backend, não fura a exceção de
#:     Steam Input): a diferença é só quem tem autoridade sobre o vpad vivo.
ORIGENS_GESTO_DELA = frozenset({"manual", "gesto_de_perfil"})

#: A-TRAVA-DO-JOGO-ABERTO-TEM-UM-DONO-01 (01/10/2026): as origens que recriam o
#: pad com o jogo aberto, cada uma com a decisão DELA que a autoriza. Toda outra
#: origem é automática e espera o jogo fechar. Quem pergunta é
#: :func:`_recriacao_bloqueada_por_jogo`, o dono da pergunta; o
#: `ORIGENS_GESTO_DELA` acima fica como leitura das duas primeiras.
#:
#:   - ``"manual"`` e ``"gesto_de_perfil"`` — o gesto dela (o cartão, o
#:     «Aplicar», o chip, o PS + R3, o PS + L3, o perfil ativado à mão);
#:   - ``"ordem_do_coop"`` — a carta renumerada na aba, a carta menor que chega
#:     depois da maior, e o prazo do lugar guardado que venceu (os secundários;
#:     o P1 é fixo na ordem com o jogo aberto).
ORIGENS_QUE_PASSAM_COM_O_JOGO: dict[str, str] = {
    "manual": "D-A-MASCARA-POR-CONTROLE-VALE-NO-APLICAR",
    "gesto_de_perfil": "D-A-MASCARA-POR-CONTROLE-VALE-NO-APLICAR",
    "ordem_do_coop": "D-2309-FORA-DE-ORDEM-SE-RECRIA-NA-HORA",
}

#: Origem de emulação aceita por `start_gamepad_emulation`/`set_gamepad_emulation`.
OrigemEmulacao = Literal["manual", "profile", "gesto_de_perfil"]


class GamepadSubsystem:
    """Subsystem que gerencia o gamepad virtual. Espelha MouseSubsystem."""

    name = "gamepad"

    async def start(self, ctx: Any) -> None:
        """Cria o device virtual se gamepad_emulation_enabled=True.

        Idempotente: retorna sem erro se já existe. Lê o flavor da config.
        DEDUP-04: materializa o `launch_env/` também quando a emulação está
        DESLIGADA no boot — sem isso o wrapper leria um `default.env` rançoso
        da sessão anterior (ex.: com IGNORE de um vpad que não existe mais).
        O ramo LIGADO cobre os dois desfechos: sucesso e falha total do start
        regravam o arquivo dentro de `start_gamepad_emulation` — TODO boot
        reescreve o launch_env com o estado real.
        """
        cfg = ctx.config
        daemon = getattr(ctx, "daemon", ctx)
        if not getattr(cfg, "gamepad_emulation_enabled", False):
            _materialize_launch_env(daemon)
            return
        # ORIGEM-QUE-MENTE-01: boot de subsistema NUNCA é gesto dela. E o modo é
        # o do perfil que o boot restaura (O-MODO-XBOX-NAO-E-QUEDA-02, item 3).
        start_gamepad_emulation(
            daemon,
            flavor=getattr(cfg, "gamepad_flavor", None),
            origin="profile",
            caminho=getattr(daemon, "_caminho_do_boot", None),
        )

    async def stop(self) -> None:  # pragma: no cover - simetria de protocolo
        # O teardown real fica a cargo de stop_gamepad_emulation no shutdown do
        # daemon (que tem a referência ao device). Aqui é no-op seguro.
        return

    def is_enabled(self, config: DaemonConfig) -> bool:
        return bool(getattr(config, "gamepad_emulation_enabled", False))


def _materialize_launch_env(daemon: DaemonProtocol) -> None:
    """Regrava as envs de launch do wrapper (DEDUP-04) — sempre best-effort.

    Chamado nas bordas de transição do vpad (start/stop cobrem troca de
    máscara, promoção uhid<->uinput e liga/desliga por perfil). NUNCA pode
    derrubar a emulação: a falha vira log e o wrapper degrada sozinho.

    IGNORE-NO-FIM-DA-SEQUENCIA-01 (12/08/2026): escrever AGORA continua sendo
    certo — o arquivo tem de descrever a mesa deste instante, e deixá-lo velho
    durante a subida faria um jogo lançado no meio dela ler o estado de outra
    sessão. O que faltava era a outra metade: **armar o relógio do sossego**,
    para que a decisão seja reavaliada depois do ÚLTIMO evento da rajada, e não
    só durante ela. A borda escreve; o sossego confere.
    """
    with contextlib.suppress(Exception):
        from hefesto_dualsense4unix.daemon.launch_env import (
            armar_rematerializacao,
            materialize_launch_env,
        )

        materialize_launch_env(daemon)
        armar_rematerializacao(daemon, motivo="borda de vpad do P1")


def _set_evdev_grab(daemon: DaemonProtocol, grab: bool) -> None:
    """Só o EVIOCGRAB do evdev físico, com resultado OBSERVÁVEL.

    Extraído de `_set_controller_grab` (R-06): a exceção de Steam Input por
    appid precisa soltar/retomar o grab SEM passar pela composição
    grab+broker do caller (lá o `restore` do broker é chamado com `grab=False`
    sobre o nó do P1 — E2 —, o que é o que queremos ao ENTRAR na exceção mas
    não ao SAIR dela). Nunca propaga exceção: em FAKE mode / sem device, o
    gamepad ainda funciona. Falha de EVIOCGRAB deixa de ser silenciosa
    (BUG-COOP-GRAB-SILENT-FAIL-01): loga warning e conta no store — a
    GUI/doctor podem apontar "input dobrado".
    """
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
    """Grab/ungrab do evdev do controle físico + hide/restore do hidraw.

    Sem isso, o jogo veria o controle cru (js0) + o virtual = input dobrado. O
    grab faz o daemon ser o leitor exclusivo do evdev real (ele já é o leitor),
    escondendo o controle cru dos clientes evdev (SDL2).

    NOTA DATADA — 09/08/2026 (ESCONDER-EM-VEZ-DE-SAIR-01). Aqui havia um desvio
    do R-06: *"com a exceção de Steam Input ATIVA o grab de entrada é PULADO —
    a exceção existe justamente para o jogo ver o controle físico"*. A premissa
    caducou por decisão dela: a marca do Steam Input passou a significar
    **esconder o físico**, e não entregá-lo. O grab volta a valer em todo jogo,
    marcado ou não, e é justamente ele que faz o jogo marcado ver UM dispositivo
    por controle em vez de dois. O log `gamepad_grab_pulado_steam_input`
    (que aparece na linha do tempo do JOGADOR-3-FANTASMA-01, 08/08) deixou de
    existir por isso — não porque alguém o silenciou.
    """
    _set_evdev_grab(daemon, grab)
    # BROKER-01: hide/restore do hidraw colado ao EVIOCGRAB — fora do
    # suppress acima (falha de grab não silencia o broker) e com o próprio
    # suppress lá dentro. A colocação aqui dá DE GRAÇA a regra da troca de
    # flavor: `release_grab=False` nem passa por esta função ⇒ o físico segue
    # escondido durante a recriação do vpad (sem janela para SDL/winebus).
    _broker_sync_grab(daemon, grab)


def _broker_sync_grab(daemon: DaemonProtocol, grab: bool) -> None:
    """Hide/restore do hidraw do físico colado ao EVIOCGRAB (BROKER-01).

    Best-effort SEMPRE: broker ausente/quebrado ⇒ log debug (no cliente) e a
    emulação segue — o invariante "duplicado > zero controles" proíbe que
    qualquer falha aqui derrube start/stop. Gates: backend com `hidraw_path`
    (só o pydualsense — FakeController do smoke fica fora) e, no hide, fora
    do Modo Nativo. O restore (nó do P1, E2) não tem gate: expor nunca é errado.

    Achados Onda S #6/#10: a operação do broker (I/O de socket, até ~4 s com
    broker lento) vai via `broker_call_nonblocking` — os setters de IPC
    (`gamepad.emulation.set`) chamam esta função NA thread do event loop e o
    hide/restore jamais pode congelar o daemon inteiro (§9 do desenho:
    "hide/restore best-effort jamais bloqueiam start/stop da emulação").
    Os gates (nativo, resolução do nó) seguem inline — são leituras baratas.
    """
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
            # NOTA DATADA — 09/08/2026 (ESCONDER-EM-VEZ-DE-SAIR-01). Havia aqui
            # o segundo desvio do R-06: *"esconder o hidraw do físico é
            # exatamente o que tornava a allowlist inerte — a Steam precisa LER
            # o hidraw para entregar o DualSense pela API dela"*. O raciocínio
            # continua correto sobre a Steam; o que mudou é o que a marca PEDE.
            # Decisão dela: o jogo marcado passa a ver o controle do Hefesto, e
            # quem entrega cor, gatilhos e vibração continua sendo o Hefesto —
            # logo o hidraw do físico fica escondido também nele. O log
            # `broker_hide_pulado_steam_input` morreu junto com o desvio.
            node = hidraw_fn()
            if isinstance(node, str) and node:
                broker_call_nonblocking(daemon, lambda: client.hide(node))
        elif isinstance(node := hidraw_fn(), str) and node:  # E2: o nó do P1
            broker_call_nonblocking(daemon, lambda: client.restore(node))


#: GRAB-DOBRADO-01: de quantas em quantas tentativas FALHADAS o journal repete
#: que o primário continua dobrado. A reconciliação roda a cada ~2 s
#: (`GRAB_RECONCILE_SEC` no poll loop), então 30 ≈ um aviso por minuto: o
#: bastante para a linha do tempo do journal registrar a duração do estrago, e
#: pouco o bastante para não afogar o journal dela numa partida inteira.
GRAB_AVISO_A_CADA: int = 30


def reconciliar_grab_do_primario(daemon: DaemonProtocol) -> bool:
    """Retoma o `EVIOCGRAB` do primário quando ele ficou `failed`.

    GRAB-DOBRADO-01 (15/08/2026) — o defeito, medido no journal dela
    ----------------------------------------------------------------
    Em 14/08 às 15:54:58 o primário trocou de controle (`evdev_reopen_requested
    reason=retarget` → `controller_primary_bound transport=bt`) e o
    `_reapply_grab` do reader levou `[Errno 16]` no nó novo. **O estado ficou
    `failed` até o fim daquele daemon.** Com o vpad de pé isso é input DOBRADO
    no jogo para o P1: o `EVIOCGRAB` é o que impede o evdev físico de chegar ao
    jogo, o broker esconde só o `hidraw`, e o jogo passa a receber cada comando
    duas vezes.

    Por que só o PRIMÁRIO — e é isto que explica o que JÁ funcionava
    ---------------------------------------------------------------
    Um EBUSY transitório no evdev de um **secundário** se cura sozinho: o
    `CoopManager.sync` procura `grab_state == "failed"` a cada ciclo, derruba o
    jogador (`coop_player_grab_failed_retry`) e o respawna — e o vpad dele nem
    chega a nascer sem grab confirmado (BUG-COOP-GRAB-PENDING-VPAD-01). O
    primário não tinha nada disso: `_set_controller_grab(daemon, True)` só é
    chamado no **start** da emulação, e o `_reapply_grab` só no **(re)open** do
    node. Sem troca de node e sem toggle da emulação, ninguém tentava de novo —
    e o vpad do P1, ao contrário do de um secundário, segue de pé com o grab
    recusado. Mesma recusa transitória, dois destinos: o secundário se recupera
    em um tique, o primário fica dobrado até o próximo replug ou restart. É a
    razão de o restart "curar" e de o defeito parecer intermitente.

    Esta função é o irmão que faltava do retry do co-op: idempotente, barata
    (uma comparação de string quando está tudo bem) e **sem poder destrutivo** —
    não derruba nem recria device nenhum, no molde de
    `esconder_o_fisico_para_o_jogo` (`PARTIDA-PICOTADA-01`).

    Os gates são os MESMOS do estado canônico
    -----------------------------------------
    Modo Nativo, emulação desligada ou vpad morto ⇒ **não pega nada**. O
    invariante mais antigo da casa é *duplicado > zero controles*: grabar o
    físico sem um virtual vivo para devolvê-lo ao jogo deixaria a mesa sem
    controle nenhum, que é exatamente o estrago relatado ao vivo na GUERRA-01.

    Retorna True **só** quando o grab foi retomado NESTA chamada.
    """
    # A DETECÇÃO é o gate da CURA, e de propósito: `grab_do_primario_dobrado`
    # já é a conta das duas metades (grab recusado E vpad vivo), que são
    # exatamente os gates canônicos do hide — emulação ligada e vpad VIVO.
    # Escrever a mesma condição duas vezes seria a próxima divergência.
    if not grab_do_primario_dobrado(daemon):
        return False
    evdev = getattr(getattr(daemon, "controller", None), "_evdev", None)
    setter = getattr(evdev, "set_grab", None)
    if not callable(setter):
        return False
    # O terceiro gate canônico, que não é da detecção: no Modo Nativo o
    # dispositivo do jogo é o FÍSICO, por escolha dela. Lá o dobrado existe
    # (e a detecção o diz, honestamente), mas a cura NÃO é grabar.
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
        # Device fechado (o loop do reader ainda não reabriu). Não há fd físico
        # emitindo, logo não há duplicação AGORA — e o `_reapply_grab` do open
        # é quem decide o próximo estado. Nada a avisar.
        _grab_falhas_set(daemon, 0)
        return False
    falhas = _grab_falhas(daemon) + 1
    _grab_falhas_set(daemon, falhas)
    if store is not None:
        with contextlib.suppress(Exception):
            store.bump("gamepad.grab.retry_failed")
    if falhas == 1 or falhas % GRAB_AVISO_A_CADA == 0:
        # O journal tinha UMA linha, no instante da recusa, e depois silêncio —
        # meia hora de input dobrado ficava indistinguível de meio segundo.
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
    """O P1 está chegando DOBRADO no jogo agora? (detecção, GRAB-DOBRADO-01)

    True = há vpad vivo do P1 **e** o `EVIOCGRAB` do evdev físico dele foi
    recusado — as duas metades do estrago juntas. Ler só `primary_grab_state`
    não bastava para nenhuma superfície decidir: `failed` com a emulação
    desligada é inofensivo (não há virtual concorrendo), e é por isso que a
    aba Início já fazia esse `and` na mão. Aqui a conta tem um dono só.
    """
    evdev = getattr(getattr(daemon, "controller", None), "_evdev", None)
    if getattr(evdev, "grab_state", None) != "failed":
        return False
    if not getattr(getattr(daemon, "config", None), "gamepad_emulation_enabled", False):
        return False
    return _vpad_vivo(daemon)


def steam_input_excecao_ativa(daemon: Any) -> bool:
    """True enquanto a exceção de Steam Input por appid estiver valendo (R-06).

    Leitura de um flag em memória (`_steam_input_excecao`), NUNCA de disco: esta
    função é gate de caminhos quentes (grab, hide, rehide) e não pode pagar I/O.
    Quem lê o marker/janela e move o flag é `sync_steam_input_exception`, na
    reconciliação throttada de 1 Hz.
    """
    return bool(getattr(daemon, "_steam_input_excecao", False))


def sync_steam_input_exception(
    daemon: DaemonProtocol, *, now: float | None = None
) -> bool:
    """Liga/desliga a exceção de Steam Input por appid. True = ativa (R-06).

    O que a marca do Steam Input faz, desde 09/08/2026
    -------------------------------------------------
    **Esconde o controle FÍSICO do jogo marcado e mantém os virtuais de pé**
    (ESCONDER-EM-VEZ-DE-SAIR-01, decisão dela). O jogo enxerga um dispositivo
    por controle — o do Hefesto —, e cor, gatilhos, vibração e numeração
    continuam sendo nossos. É o mesmo estado canônico de qualquer outro jogo,
    reforçado na borda de entrada por `esconder_o_fisico_para_o_jogo`.

    NOTA DATADA — o que esta função fazia até 08/08, e por que morreu
    ----------------------------------------------------------------
    Ela era o "Modo Nativo por appid": na borda de entrada soltava o grab,
    pedia `restore_all` ao broker e **suspendia os gamepads virtuais**; na
    saída, devolvia tudo. Cada peça tinha medição por trás e nenhuma delas era
    boba:

    - **R-06 (23/07)** — a allowlist era INERTE: o daemon grabava e escondia o
      hidraw, e o jogo cuja via oficial de DualSense é a API Steamworks não
      achava controle nenhum da Sony;
    - **JOGO-01 (25/07)** — expor o físico COM o vpad de pé é o duplicado: o
      Jogo Fictício 11 enumerava js0=vpad e js2=físico e repartia os dois entre
      dois jogadores. Daí a suspensão do vpad.

    O que ninguém tinha declarado é o preço, e ele foi MEDIDO na máquina dela em
    08/08: **o jogador 2 é um gamepad virtual.** Derrubar os virtuais para curar
    o duplicado do jogador 1 derruba o jogador 2 junto —
    `coop_derrubado_pela_excecao_steam_input`, vinte ocorrências num dia.

    A decisão dela fecha a conta pelo outro lado: *"a allowlist do Steam Input
    NÃO tira o Hefesto da frente"*. O duplicado tem duas curas — esconder o
    virtual ou esconder o físico — e a segunda custa o jogador 2, a primeira
    não. O mecanismo é o mesmo `hide`/`restore` do broker, na direção contrária.

    Só age nas BORDAS (o flag em memória guarda o estado anterior): sem borda,
    a função é uma comparação e nada de I/O de grab/broker.
    """
    from hefesto_dualsense4unix.daemon.launch_env import steam_input_exception_appid

    appid = steam_input_exception_appid(daemon, now=now)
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
    # CINTO, não caminho (ESCONDER-EM-VEZ-DE-SAIR-01): a exceção não suspende
    # mais vpad nenhum, então isto devolve False e cai nos gates canônicos
    # abaixo. Fica porque a suspensão ainda TEM outra entrada viva — o gesto
    # dela de religar a emulação na mão sobre uma suspensão herdada de um
    # daemon que subiu antes desta cura —, e sair da exceção com o flag
    # pendurado deixaria a janela avisando de um estrago encerrado.
    if resume_vpads_after_steam_input(daemon):
        return False
    # Saída da exceção: retoma o estado canônico SÓ se ele valeria agora — os
    # mesmos gates do rehide (emulação ligada, vpad VIVO, fora do Modo Nativo).
    # Sem isso, fechar o jogo da allowlist com a emulação desligada grabaria um
    # controle que ninguém pediu.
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
    """Borda de ENTRADA da marca: garante o físico escondido e os virtuais de pé.

    True = o esconderijo está garantido agora. ESCONDER-EM-VEZ-DE-SAIR-01,
    09/08/2026 — é esta função que substitui as três demolições da borda antiga
    (ungrab + `restore_all` + `suspend_vpads_for_steam_input`).

    **Não cria, não destrói e não recria device nenhum**, e isso é requisito, não
    coincidência: a `PARTIDA-PICOTADA-01` (08/08) mediu oito ciclos de
    suspender/retomar vpad no meio da partida dela, todos disparados por um
    tique cego, e a lição foi que a borda desta exceção não pode ter poder
    destrutivo. Aqui ela tem exatamente o poder de reafirmar o estado canônico:
    EVIOCGRAB no evdev do físico + `hide` do hidraw de cada físico com vpad vivo.
    Idempotente por construção — os dois são operações "deixe assim", não
    "alterne".

    **Os gates são os MESMOS do estado canônico** (`rehide_physical_hidraw`), e
    a razão é o invariante mais antigo desta casa: *duplicado > zero controles*.
    Esconder o físico só é seguro quando existe um virtual vivo para devolvê-lo
    ao jogo. Modo Nativo, emulação desligada ou vpad morto ⇒ **não esconde
    nada** e diz por quê no journal; a marca não pode deixá-la sem controle
    nenhum por causa de uma caixinha que ela clicou semanas atrás.

    **Metade do trabalho não é daqui, e é honesto dizer isso.** O EVIOCGRAB
    impede o físico de PRODUZIR entrada, mas não o apaga da enumeração do SDL —
    quem o apaga é o `SDL_GAMECONTROLLER_IGNORE_DEVICES` do
    `steam_app_<appid>.env`, que o jogo lê UMA vez, na abertura
    (`assets/hefesto-launch.sh`, `exec env "$@"`). Por isso a marca só vale
    inteira no próximo lançamento do jogo — o que o toast da caixinha já diz —
    e por isso `_materialize_launch_env` é chamado aqui: a env do appid tem de
    estar gravada com a verdade de agora antes do próximo `exec`.
    """
    if daemon.is_native_mode():
        # Modo Nativo é a escolha dela de que o dispositivo do jogo é o físico.
        # Esconder aqui é o "zero controles" relatado ao vivo em GUERRA-01.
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
    # Achados Onda S #6/#10: I/O de socket do broker JAMAIS no event loop —
    # `sync_steam_input_exception` é chamada do tick do dispatch. Mesmo
    # despachante que a borda antiga usava para o `restore_all`.
    with contextlib.suppress(Exception):
        from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
            broker_call_nonblocking,
        )

        broker_call_nonblocking(daemon, lambda: rehide_physical_hidraw(daemon))
    _materialize_launch_env(daemon)
    logger.info("steam_input_fisico_escondido", appid=appid)
    return True


def steam_input_vpad_suspenso(daemon: Any) -> bool:
    """True quando o vpad está fora de cena por causa da allowlist (JOGO-01).

    Leitura de flag em memória, como `steam_input_excecao_ativa` — e pelo mesmo
    motivo (é gate de caminho quente). É a resposta honesta para a pergunta que
    a aba Emulação precisa fazer ("por que a emulação aparece desligada com o
    jogo aberto?"): a emulação não foi desligada, o **controle virtual** foi
    recolhido neste jogo, para o jogo enxergar um dispositivo só.

    **A frase da aba Emulação não pode dizer mais que isso** (NOTA DATADA,
    07/08/2026): a versão antiga desta docstring escrevia *"ela SAIU DA FRENTE
    deste jogo"*, e quem lesse aquilo escreveria na tela um texto que a medição
    dela de 06/08 refuta pela metade (`CONTROLE-SONY-MEDIDO-01`, *A INVERSÃO*).
    Só a entrada é recolhida; cor, gatilhos e vibração continuam sendo do
    Hefesto durante a exceção inteira.

    Superfície pendente (Entrega 2 da sprint JOGO-01, fora desta frente porque a
    GUI está com outro dono): quem for ligar a frase na aba Emulação lê ISTO
    junto de `steam_input_excecao_ativa` — o par ("exceção ativa", "vpad
    suspenso") distingue os dois estados possíveis do opt-in: o jogo da
    allowlist rodando com a entrada entregue a ele (os dois True) e o jogo da
    allowlist rodando com o vpad de pé porque a suspensão não pôde ser armada
    (primeiro True, segundo False — ver `suspend_vpads_for_steam_input`).
    """
    return bool(getattr(daemon, "_steam_input_vpad_suspenso", False))


def steam_input_coop_derrubados(daemon: Any) -> int:
    """Quantos CONTROLES do co-op saíram da mesa na suspensão (0 = nenhum).

    CONTAGEM-E-COOP-01 (29/07). Conta SECUNDÁRIOS (P2, P3, P4) — o P1 não é
    jogador do co-op, ele é o vpad primário, e a queda dele já tem observável
    próprio (`steam_input_vpad_suspenso`). Somar os dois num número só faria
    "co-op de três" virar "4" na tela.

    NOTA DATADA — 09/08/2026 (AVISO-FALSO-DO-COOP-01). Até aqui este número era
    "quantos gamepads virtuais o teardown recolheu", e por isso a janela
    acusava *"1 jogador saiu"* com os dois controles dela listados logo abaixo,
    conectados: a caixinha de Steam Input recolhe vpad a cada entrada em sessão
    (20 vezes num dia no journal dela) e nenhuma delas era um controle saindo
    da mesa. O número do journal continua sendo o dos vpads — é o fato de
    engenharia; este, que é o que a JANELA lê, passou a ser o dos CONTROLES
    (`coop.secundarios_fora_da_mesa`).

    Leitura de um inteiro em memória, como as duas irmãs deste módulo, e pelo
    mesmo motivo (é consumida pelo `state_full`, que roda a 10 Hz) — a
    enumeração é paga no tique lento do co-op, nunca aqui. Vive
    exatamente enquanto a suspensão vive: as DUAS saídas dela (a borda de saída
    da exceção e o gesto manual de religar a emulação) zeram junto com o flag —
    um número pendurado depois de o co-op voltar mandaria a janela avisar de um
    estrago que já acabou.
    """
    valor = getattr(daemon, "_steam_input_coop_derrubados", 0)
    return valor if isinstance(valor, int) and not isinstance(valor, bool) else 0


def coop_sentados_na_suspensao(daemon: Any) -> tuple[str, ...]:
    """Identidades (MAC) dos secundários que a suspensão em curso derrubou.

    AVISO-FALSO-DO-COOP-01. Vazio quando não há suspensão com co-op derrubado —
    e é esse vazio que faz a reavaliação do tick não custar nada no caso comum.
    Só strings entram: dublê de teste com `MagicMock` no lugar do dict devolveria
    objetos que não são identidade de coisa nenhuma.
    """
    macs = getattr(daemon, "_steam_input_coop_caidos", ())
    if not isinstance(macs, (tuple, list, set, frozenset)):
        return ()
    return tuple(mac for mac in macs if isinstance(mac, str))


def reavaliar_coop_fora_da_mesa(daemon: Any, presentes: Iterable[str]) -> int:
    """Recalcula o número do aviso e o publica no daemon. Devolve o novo valor.

    AVISO-FALSO-DO-COOP-01, o CONTRAPESO. A borda de entrada da suspensão não
    mede (lá o teardown não desconecta ninguém — ver
    `suspend_vpads_for_steam_input`); quem mede é o tique lento do co-op,
    `CoopManager._reavaliar_a_mesa_suspensa`, que passa em `presentes` a MESMA
    enumeração que sentou cada secundário. Quando um controle DELA cair de
    verdade no meio da partida, a identidade dele some de `presentes`, o número
    sobe e o aviso aparece — que é a metade sem a qual esta cura trocaria um
    defeito por outro pior.

    Sem suspensão com gente sentada não mexe em nada: devolve o que já estava
    publicado.
    """
    from hefesto_dualsense4unix.daemon.subsystems.coop import secundarios_fora_da_mesa

    sentados = coop_sentados_na_suspensao(daemon)
    if not sentados:
        return steam_input_coop_derrubados(daemon)
    antes = steam_input_coop_derrubados(daemon)
    agora = secundarios_fora_da_mesa(sentados, presentes)
    daemon._steam_input_coop_derrubados = agora
    if agora != antes:
        # INFO nos dois sentidos: é o aviso da janela acendendo ou apagando, e
        # foi a ausência deste registro que fez o defeito durar um dia inteiro.
        logger.info(
            "coop_controles_fora_da_mesa",
            antes=antes,
            agora=agora,
            secundarios_suspensos=len(sentados),
        )
    return agora


async def _vigia_da_excecao_steam_input(daemon: DaemonProtocol) -> None:
    """Reconciliação de launch a 1 Hz enquanto o vpad está suspenso (JOGO-01).

    NOTA DATADA — 09/08/2026 (ESCONDER-EM-VEZ-DE-SAIR-01): a vigia nasce junto
    com a suspensão e a suspensão saiu do caminho da marca, então na prática ela
    não é mais armada. Continua aqui porque é o par indissociável da suspensão
    (ver `_armar_vigia_da_excecao`: não se suspende sem quem devolva) e porque
    com a inversão o beco sem saída que ela cobre deixou de existir — com o vpad
    de pé, o `dispatch_gamepad` segue chamando `_reconciliar_launch` sozinho.

    O tick canônico (`_reconciliar_launch`, chamado por `dispatch_gamepad`) só
    existe com vpad: `lifecycle._poll_loop` gateia o dispatch em
    `self._gamepad_device is not None`. Suspender o vpad sem esta task seria um
    beco sem saída — nada mais leria o marker do wrapper, a exceção nunca se
    encerraria e o gamepad virtual só voltaria com restart do daemon.

    Roda o MESMO `_reconciliar_launch` (throttle e arming inclusos), na thread
    do event loop, exatamente como o dispatch faria. Termina sozinha na primeira
    volta em que a exceção não estiver mais ativa (a própria reconciliação
    devolve o vpad) ou quando o daemon entra em shutdown; nunca propaga exceção.
    """
    try:
        while not _daemon_parando(daemon):
            await asyncio.sleep(STEAM_INPUT_VIGIA_INTERVAL_SEC)
            if not steam_input_excecao_ativa(daemon):
                return
            with contextlib.suppress(Exception):
                _reconciliar_launch(daemon)
            if not steam_input_excecao_ativa(daemon):
                return
    except asyncio.CancelledError:  # pragma: no cover - shutdown do daemon
        raise
    finally:
        daemon._steam_input_vigia = None  # type: ignore[attr-defined]


def _daemon_parando(daemon: Any) -> bool:
    """True quando o daemon já está em shutdown (tolerante a dublês)."""
    fn = getattr(daemon, "_is_stopping", None)
    if not callable(fn):
        return False
    try:
        return bool(fn())
    except Exception:
        return False


def _armar_vigia_da_excecao(daemon: DaemonProtocol) -> bool:
    """Cria a task-vigia da exceção. False = não há como trazer o vpad de volta.

    JOGO-01 — este é o gate de segurança da Entrega 1: a suspensão do vpad SÓ
    acontece quando existe quem a desfaça. Sem event loop rodando (daemon
    dublado em teste, uso do módulo fora do daemon) a task não nasce, a suspensão
    é abortada e a decisão fica no journal — degradar para o comportamento antigo
    (físico exposto COM o vpad de pé, ou seja, o duplicado) é ruim, mas deixar a
    usuária sem gamepad virtual até reiniciar o daemon é pior e não é reversível
    por ela.

    Idempotente: vigia viva devolve True sem criar outra. A task entra em
    `daemon._tasks` quando a lista existe (mesmo padrão do `start_mic_hotkey`),
    para o shutdown do daemon cancelá-la junto com o resto.
    """
    if getattr(daemon, "_steam_input_vigia", None) is not None:
        return True
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        logger.warning("steam_input_vigia_sem_event_loop")
        return False
    try:
        task = loop.create_task(
            _vigia_da_excecao_steam_input(daemon), name="steam_input_excecao"
        )
    except Exception as exc:  # pragma: no cover - loop fechando no meio
        logger.warning("steam_input_vigia_falhou", err=str(exc))
        return False
    daemon._steam_input_vigia = task  # type: ignore[attr-defined]
    tasks = getattr(daemon, "_tasks", None)
    if isinstance(tasks, list):
        tasks.append(task)
    return True


def suspend_vpads_for_steam_input(
    daemon: DaemonProtocol, *, appid: int | None = None
) -> bool:
    """Retira o gamepad virtual de cena pelo tempo do jogo da allowlist (JOGO-01).

    NOTA DATADA — 09/08/2026 (ESCONDER-EM-VEZ-DE-SAIR-01): **fora do caminho da
    marca do Steam Input.** Nenhuma borda da exceção chama mais esta função.
    Ela fica inteira, com o raciocínio abaixo intacto, por três motivos: o
    raciocínio tinha medição por trás e não se apaga decisão medida; o co-op
    lê o estado que ela publica (`AVISO-FALSO-DO-COOP-01`); e um daemon que
    subiu ANTES desta cura pode estar com uma suspensão de pé agora — as saídas
    (`resume_vpads_after_steam_input` e o gesto manual em
    `start_gamepad_emulation`) continuam sendo o caminho de volta dele.

    O preço que este texto nunca declarou, e que a matou: **o jogador 2 é um
    gamepad virtual.** O parágrafo abaixo diz que "o vpad é o duplicado" — é
    verdade para o P1 e é falso para o P2, que não duplica nada, é o único
    dispositivo daquela pessoa. Medido em 08/08 na máquina dela:
    `coop_derrubado_pela_excecao_steam_input`, vinte ocorrências.

    True = suspendeu de verdade. O princípio da sprint é "um controle físico
    produz exatamente UM dispositivo de jogo": nos appids da allowlist esse
    dispositivo é o FÍSICO (é ele que a Steam entrega ao jogo, com os gatilhos
    adaptativos da API Steamworks), então o vpad — que em qualquer outro jogo é
    o único — aqui é o duplicado que o jogo distribui entre dois jogadores.

    O que cai, e por quê:

    - **jogadores de co-op ANTES do P1**: cada secundário segura o EVIOCGRAB e o
      hide do hidraw do SEU controle, e `CoopManager.disable()` é quem devolve os
      dois. Derrubar o P1 primeiro faria o `should_be_active()` do co-op virar
      False no tick seguinte e o teardown aconteceria de qualquer forma — mas
      até lá o jogo já teria enumerado quatro vpads órfãos;
    - **vpad do P1** por `stop_gamepad_emulation(persist=False,
      release_grab=False)`: `persist=False` porque a PREFERÊNCIA dela não mudou
      (a mesma regra do R-07/HARM-06 — só gesto manual escreve em disco), e
      `release_grab=False` porque a borda de entrada da exceção já soltou o grab
      e restaurou o hidraw; repetir seria I/O de broker à toa.

      NOTA DATADA — 09/08/2026: o motivo do `release_grab=False` caducou junto
      com a borda antiga, que era quem soltava o grab. O parâmetro continua
      False, e agora por uma razão MAIS forte: com o físico escondido, soltar o
      grab aqui reexporia ao jogo um controle que a marca acabou de esconder.

    O `gamepad_emulation_enabled=False` que o stop deixa em memória não é efeito
    colateral: é ele que cala os revivedores automáticos (o ramo VPAD-09 de
    `upgrade_primary_vpad_to_uhid`) enquanto o jogo roda. O disco continua
    dizendo "ligada", então qualquer desfecho anormal (daemon morto sujo, reboot)
    devolve o vpad no boot seguinte.

    Nunca suspende sem vigia (ver `_armar_vigia_da_excecao`) e nunca suspende o
    que não existe: sem vpad de pé, não há duplicado a remover.

    O ciclo do vpad roda sob `_emu_lock` (RLock), como toda superfície que
    cria/derruba device: a promoção do hotplug (`connection.reconnect_loop`)
    entra pelo executor, numa THREAD diferente desta, e destruir o vpad no meio
    de um `wait_for_bind` alheio deixaria device órfão. `nullcontext` cobre o
    daemon dublado que não tem o lock.
    """
    if steam_input_vpad_suspenso(daemon):
        return False
    device = getattr(daemon, "_gamepad_device", None)
    coop = getattr(daemon, "_coop_manager", None)
    jogadores = getattr(coop, "_players", None) or {}
    if device is None and not jogadores:
        return False
    if not _armar_vigia_da_excecao(daemon):
        logger.warning(
            "steam_input_vpad_mantido_de_pe",
            appid=appid,
            motivo="sem_vigia_para_devolver_o_vpad",
        )
        return False
    flavor = getattr(device, "flavor", None) or getattr(
        daemon.config, "gamepad_flavor", None
    )
    # Contado ANTES do teardown: `CoopManager.disable()` esvazia o MESMO dict a
    # que `jogadores` aponta, e um log de "jogadores_coop=0" na linha que acabou
    # de derrubar quatro jogadores seria uma mentira difícil de perceber.
    n_jogadores = len(jogadores)
    # AVISO-FALSO-DO-COOP-01: as IDENTIDADES, não só a contagem. É contra elas
    # que se pergunta, agora e a cada reavaliação, se o CONTROLE saiu da mesa —
    # depois do `disable()` o dict está vazio e não haveria mais a quem
    # perguntar. Cópia (`tuple`), porque `jogadores` é o MESMO dict que o
    # teardown esvazia.
    sentados = tuple(jogadores)
    daemon._steam_input_vpad_suspenso = True  # type: ignore[attr-defined]
    # Máscara a devolver — `None` quando não havia vpad do P1 para derrubar (só
    # jogadores de co-op órfãos, estado que o `should_be_active()` do co-op não
    # deveria permitir). A devolução NÃO inventa um vpad que não existia antes.
    daemon._steam_input_flavor_suspenso = (  # type: ignore[attr-defined]
        flavor if device is not None else None
    )
    # E o modo em que o pad nasceu, pela mesma razão (O-MODO-XBOX-NAO-E-QUEDA-02):
    # a volta sem caminho não opina, e o Xbox do perfil voltaria DualSense.
    from hefesto_dualsense4unix.integrations.virtual_pad import caminho_do_vpad

    daemon._steam_input_caminho_suspenso = (  # type: ignore[attr-defined]
        caminho_do_vpad(device) if device is not None else None
    )
    with getattr(daemon, "_emu_lock", contextlib.nullcontext()):
        if coop is not None:
            with contextlib.suppress(Exception):
                coop.disable()
        if device is not None:
            stop_gamepad_emulation(daemon, persist=False, release_grab=False)
    # CONTAGEM-E-COOP-01 (29/07): o co-op caía EM SILÊNCIO. `coop.disable()`
    # desmonta os secundários três linhas acima e o único vestígio era o campo
    # `jogadores_coop` de um log cujo NOME fala de vpad — entrar na exceção de
    # Steam Input de um jogo desligava dois ou três jogadores e nada, em lugar
    # nenhum, dizia isso a ela. Agora o fato tem nome próprio no journal E sai
    # publicado no `state_full` (`coop.derrubado_por_steam_input`), para a
    # janela poder avisar. A LÓGICA da queda não mudou uma linha: mexer no
    # gatilho encosta na exceção de Steam Input, que é o caminho do defeito do
    # R1 curado na onda 2.
    #
    # Medido pelo RESIDUAL (antes menos o que sobrou), não por `n_jogadores`:
    # `coop.disable()` roda sob `suppress(Exception)` e um teardown que estoura
    # no meio deixa jogadores de pé — declarar "derrubei 3" nesse caso seria a
    # mesma classe de mentira que o log de "jogadores_coop=0".
    de_pe = set(getattr(coop, "_players", None) or {}) if coop is not None else set()
    restantes = len(de_pe)
    caidos = tuple(mac for mac in sentados if mac not in de_pe)
    derrubados = len(caidos)
    # AVISO-FALSO-DO-COOP-01 (09/08/2026): `derrubados` conta VPADS recolhidos e
    # segue sendo o número do journal — é o fato de engenharia, e foi ele que
    # deixou medir o defeito (20 ocorrências num dia na máquina dela). O que a
    # JANELA publica virou outra pergunta: quantos desses jogadores perderam
    # também o CONTROLE FÍSICO. Recolher vpad não é ninguém saindo da mesa, e o
    # aviso vermelho dizia que era, com os dois controles dela listados logo
    # abaixo, conectados. Ver `coop.secundarios_fora_da_mesa`.
    #
    # Na BORDA o número nasce 0 sem medir, e isso não é suposição: o teardown
    # daqui solta grabs e fecha gamepads virtuais — não desconecta controle
    # nenhum. Quem mede é o tique do co-op
    # (`CoopManager._reavaliar_a_mesa_suspensa`), assim que o /dev/input
    # acusar mudança; e um aviso deste peso não pode acender por ausência de
    # dado, então enquanto não há medição ele fica calado.
    daemon._steam_input_coop_caidos = caidos  # type: ignore[attr-defined]
    daemon._steam_input_coop_derrubados = 0  # type: ignore[attr-defined]
    logger.info(
        "steam_input_vpad_suspenso",
        appid=appid,
        flavor=flavor,
        jogadores_coop=n_jogadores,
    )
    if derrubados:
        # WARNING, não info: é perda de função que ela não pediu — três
        # jogadores viram um. O `restantes` acusa o teardown parcial.
        logger.warning(
            "coop_derrubado_pela_excecao_steam_input",
            appid=appid,
            secundarios_derrubados=derrubados,
            secundarios_restantes=restantes,
        )
    store = getattr(daemon, "store", None)
    if store is not None:
        with contextlib.suppress(Exception):
            store.bump("gamepad.steam_input.vpad_suspenso")
        if derrubados:
            # `suppress` próprio: um bump que estoura não pode engolir o outro.
            with contextlib.suppress(Exception):
                store.bump("gamepad.steam_input.coop_derrubado")
    return True


def resume_vpads_after_steam_input(daemon: DaemonProtocol) -> bool:
    """Devolve o gamepad virtual quando o jogo da allowlist sai (JOGO-01).

    True = o vpad voltou (ou a suspensão foi encerrada sem ter o que devolver).
    Chamada na borda de SAÍDA da exceção, depois de `_steam_input_excecao` já
    ser False — a ordem importa: o gate de `start_gamepad_emulation` recusa
    apply automático enquanto a exceção estiver de pé, e ele recusaria também
    esta devolução.

    `origin="profile"` de propósito, pela mesma razão do R-07: a preferência em
    disco nunca foi tocada na suspensão, e reescrevê-la agora seria o Hefesto
    "decidindo" por ela um estado que ela não pediu. A máscara restaurada é a
    que estava valendo quando o jogo abriu.

    Modo Nativo entrando no meio da sessão vence: ali o físico é o dispositivo
    por escolha dela, e ressuscitar o vpad recriaria o duplicado do outro lado.
    A suspensão é encerrada mesmo assim (o estado não pode ficar pendurado); o
    caminho canônico do Modo Nativo é quem manda a partir daí.
    """
    if not steam_input_vpad_suspenso(daemon):
        return False
    flavor = getattr(daemon, "_steam_input_flavor_suspenso", None)
    caminho = getattr(daemon, "_steam_input_caminho_suspenso", None)
    daemon._steam_input_vpad_suspenso = False  # type: ignore[attr-defined]
    daemon._steam_input_flavor_suspenso = None  # type: ignore[attr-defined]
    daemon._steam_input_caminho_suspenso = None  # type: ignore[attr-defined]
    # CONTAGEM-E-COOP-01: o aviso do co-op derrubado morre com a suspensão, aqui
    # e em TODAS as saídas dela — inclusive nas que devolvem antes do
    # `coop.sync(force=True)` do fim (Modo Nativo, "não havia vpad"). Zerar só no
    # caminho felizmente-completo deixaria a janela avisando de um estrago
    # encerrado. Ver `steam_input_coop_derrubados`.
    derrubados_antes = steam_input_coop_derrubados(daemon)
    daemon._steam_input_coop_derrubados = 0  # type: ignore[attr-defined]
    # AVISO-FALSO-DO-COOP-01: a lista dos sentados morre junto com o número, e
    # pelo mesmo motivo — deixá-la de pé faria o tick do co-op reabrir a conta
    # de uma suspensão encerrada e ressuscitar o aviso sozinho.
    daemon._steam_input_coop_caidos = ()  # type: ignore[attr-defined]
    if derrubados_antes:
        # Nome do fato EXATO: o aviso acabou. "Devolvido" seria mentira nas
        # saídas que não recriam o co-op (Modo Nativo, "não havia vpad") — quem
        # recria é o `coop.sync(force=True)` do fim desta função.
        logger.info(
            "steam_input_coop_aviso_encerrado",
            secundarios_derrubados=derrubados_antes,
        )
    nativo = False
    with contextlib.suppress(Exception):
        nativo = bool(daemon.is_native_mode())
    if nativo:
        logger.info("steam_input_vpad_nao_retomado", motivo="modo_nativo")
        return True
    if not isinstance(flavor, str) or not flavor:
        # Não havia vpad do P1 quando a exceção entrou (ver a máscara gravada na
        # suspensão): devolver aqui seria CRIAR um device que ela não tinha.
        logger.info("steam_input_vpad_nao_retomado", motivo="nao_havia_vpad")
        return True
    logger.info("steam_input_vpad_retomado", flavor=flavor)
    store = getattr(daemon, "store", None)
    if store is not None:
        with contextlib.suppress(Exception):
            store.bump("gamepad.steam_input.vpad_retomado")
    # `_emu_lock` pelo mesmo motivo da suspensão: criar device é operação
    # serializada com as outras superfícies (IPC/GUI/hotplug).
    # O MODO É O DO DONO (O-MODO-XBOX-NAO-E-QUEDA-02, 28/09/2026): a foto que a
    # suspensão tirou só vai ao diário quando discorda dele — um perfil que
    # entrou no meio escreveu o modo novo no dono, e a foto é do de antes.
    caminho_do_dono = nomear_o_restart(daemon, "volta_do_steam_input")
    if caminho is not None and caminho != caminho_do_dono:
        logger.info(
            "volta_do_steam_input_segue_o_dono",
            caminho_da_suspensao=caminho,
            caminho=caminho_do_dono,
        )
    with getattr(daemon, "_emu_lock", contextlib.nullcontext()):
        start_gamepad_emulation(
            daemon, flavor=flavor, origin="profile", caminho=caminho_do_dono
        )
        # O conjunto de jogadores foi a zero na suspensão; o ciclo normal do
        # co-op (~2 s no poll loop) recria os secundários sozinho, mas
        # `force=True` faz o P2+ voltar no mesmo instante que o P1 em vez de
        # dois segundos depois — no co-op de quatro, dois segundos são a
        # diferença entre "voltou" e "sumiu".
        coop = getattr(daemon, "_coop_manager", None)
        if coop is not None:
            with contextlib.suppress(Exception):
                coop.sync(force=True)
    return True


def vpad_vivo(device: Any) -> bool:
    """VIDA de UM objeto vpad, não existência (lição 6/#17 da auditoria).

    uhid só conta como vivo com `_started` não-False (o UHID_STOP de um probe
    que recusou derruba o device sem destruir o objeto Python —
    `uhid_gamepad._handle_event`); uinput/fakes sem o atributo contam como
    vivos enquanto o objeto existir; None nunca é vivo. Achado Onda S #1: o
    gate vale para o vpad do P1 E para o de CADA jogador de co-op — esconder
    o físico de quem só tem vpad morto é o caminho direto para ZERO controles.
    """
    if device is None:
        return False
    return getattr(device, "_started", None) is not False


def _vpad_vivo(daemon: DaemonProtocol) -> bool:
    """VIDA do vpad do P1 (gate do rehide/hide do primário) — ver `vpad_vivo`."""
    return vpad_vivo(getattr(daemon, "_gamepad_device", None))


def rehide_physical_hidraw(daemon: DaemonProtocol) -> None:
    """Re-hide de TODOS os hidraw físicos com vpad vivo (P1 + jogadores co-op).

    BROKER-01 §2.2: nó recriado pelo replug/wake BT NASCE VISÍVEL (rule 70 +
    uaccess re-aplicados pelo udev) — o broker confere o fs e escreve o que
    difere mesmo para nó já rastreado (lição 2: idempotência só em memória
    mentiria), então chamar isto a cada reconciliação online do
    `reconnect_loop` converge sozinho, e com os nós parados não escreve nada.
    SEMPRE via executor DEDICADO do broker (`broker_executor_for`, corretor
    final achado #6): o cliente faz I/O de socket com timeout de 2 s por nó —
    nunca no event loop E nunca no pool compartilhado 'hefesto-hid' de
    read_state (o padrão que o HANG-01 baniu). Gates espelham o hide do grab: emulação
    ligada, fora do Modo Nativo, backend com `hidraw_path` — esses três valem
    para a mesa inteira. O gate de vpad VIVO (não só existente) é **por nó**:
    o vpad do P1 responde pelo nó do P1 e o vpad de cada jogador de co-op
    responde pelo dele (BORDA-DE-QUEDA-01, abaixo). Jogador de co-op sem vpad
    vivo ou externo (`path:*`) NUNCA autoriza hide do próprio nó.
    """
    if daemon.is_native_mode():
        return
    # NOTA DATADA — 09/08/2026 (ESCONDER-EM-VEZ-DE-SAIR-01). O terceiro e último
    # desvio do R-06 morreu aqui: *"sem este gate a reconciliação online (a cada
    # ≤30 s) desfaria a exceção sozinha no meio do jogo da allowlist — o físico
    # voltaria a 0600 e a Steam perderia o hidraw que ela acabou de ganhar"*.
    # Com a inversão, a reconciliação online passou a ser AMIGA da marca: é ela
    # que reesconde o nó que o replug/wake BT recriou visível no meio da partida
    # (§2.2 do BROKER-01). Não há mais nada a desfazer.
    if not getattr(daemon.config, "gamepad_emulation_enabled", False):
        return
    hidraw_fn = getattr(daemon.controller, "hidraw_path", None)
    if not callable(hidraw_fn):
        return
    nodes: set[str] = set()
    # BORDA-DE-QUEDA-01 (26/08/2026): o gate do P1 guarda SÓ o nó do P1.
    # Ele estava no TOPO da função, antes do laço dos secundários: com o vpad
    # do Jogador 1 morto (UHID_STOP de um probe, uhid derrubado), a função
    # inteira devolvia — e os jogadores 2, 3 e 4, cada um com o vpad DELE bem
    # vivo, tinham o físico reaparecendo VISÍVEL a cada replug/wake BT. O jogo
    # passava a ver físico + vpad de cada um: os controles duplicados, que é o
    # defeito histórico mais caro desta casa. Cada jogador é guardado pelo vpad
    # DELE (`vpad_vivo` no laço abaixo) — o do P1 nunca respondeu pelos outros.
    if _vpad_vivo(daemon):
        node = hidraw_fn()
        if isinstance(node, str) and node:
            nodes.add(node)
    coop = getattr(daemon, "_coop_manager", None)
    players = getattr(coop, "_players", None) or {}
    # S-6 (auditoria 21/07): snapshot — esta função roda no executor do broker
    # enquanto o coop.sync (event loop) pode mutar o dict; iterar a view viva
    # é RuntimeError engolido pelo suppress do caller = rehide do ciclo perdido.
    for identity, player in list(players.items()):
        # Achado Onda S #1: VIDA do vpad do jogador, não existência — um uhid
        # derrubado por UHID_STOP (`_started=False`) com o objeto Python vivo
        # NÃO autoriza esconder o físico dele (lição 6/#17, agora para P2+).
        if not vpad_vivo(getattr(player, "vpad", None)) or identity.startswith("path:"):
            continue  # jogador sem vpad VIVO nunca autoriza hide
        n = hidraw_fn(identity)
        if isinstance(n, str) and n:
            nodes.add(n)
    if not nodes:
        return  # nada a esconder: não vale abrir lease de broker à toa
    from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
        broker_client_for,
    )

    client = broker_client_for(daemon)
    for n in sorted(nodes):
        client.hide(n)


def _game_rumble_mult(daemon: DaemonProtocol, now: float) -> float:
    """Multiplicador da política global de rumble para o rumble do JOGO.

    É O DEGRAU DA COLUNA, e só ele. **Quem escreve no motor NÃO chama esta
    função** — chama :func:`_mults_por_motor`, que compõe este degrau com a
    barra de cada motor (VIBRACAO-POR-MOTOR-01, 04/09/2026). Chamá-la direto
    entregaria o degrau sem a barra dela, que é o defeito que a régua
    `tests/unit/test_cada_motor_tem_o_seu_multiplicador.py` vigia por AST.

    FEAT-VPAD-FF-PASSTHROUGH-01: o FF do vpad passa pela MESMA política
    (economia/balanceado/max/auto/custom) do slider "Intensidade global" —
    espelho fiel de `subsystems.rumble.reassert_rumble` (bateria do snapshot
    do store + `_effective_mult` com o estado de debounce compartilhado do
    daemon). Duplicado aqui de propósito: o reassert é do caminho do rumble
    FIXADO e este é do rumble do jogo; a fonte canônica do cálculo segue
    sendo `core.rumble._effective_mult`.
    """
    from hefesto_dualsense4unix.core.rumble import _effective_mult
    from hefesto_dualsense4unix.daemon.subsystems.rumble import AUTO_DEBOUNCE_SEC

    battery_pct = 50  # fallback neutro (igual ao reassert)
    try:
        ctrl = daemon.store.snapshot().controller
        if ctrl is not None and ctrl.battery_pct is not None:
            battery_pct = int(ctrl.battery_pct)
    except Exception:
        logger.debug("game_rumble_state_read_fallback", exc_info=True)
    mult, daemon._last_auto_mult, daemon._last_auto_change_at = _effective_mult(
        config=daemon.config,
        battery_pct=battery_pct,
        now=now,
        last_auto_mult=daemon._last_auto_mult,
        last_auto_change_at=daemon._last_auto_change_at,
        auto_debounce_sec=AUTO_DEBOUNCE_SEC,
    )
    return mult


def _chave_da_peca(uniq: str | None) -> str | None:
    """MAC normalizado do jeito que o perfil chaveia `controllers`, ou `None`.

    A CONTA É DE `core.sysfs_leds.norm_mac`, o dono da chave — e não se
    reescreve aqui. A primeira versão desta função era um
    `.replace(":", "").replace("-", "").lower()` à mão, ou seja, uma SEGUNDA
    grafia da mesma regra: as duas concordam sobre MAC e discordam sobre texto
    que não é MAC (`"usb-0000:00:14.0-3"` vira `"usb00000014.03"` numa e
    `"b0000001403"` na outra), e é dessa divergência que nasce a chave que
    nunca casa. É a mesma cura que a `a08_conexoes._so_hex` recebeu em 02/09.

    Normalizar importa porque o modo de falha é SILENCIOSO: um endereço com
    dois-pontos não casa chave nenhuma, o mapa fica mudo, e a tela diz
    "aplicado" sobre um motor que não mudou.
    """
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    return norm_mac(uniq)


def _motores_do_perfil_ativo(daemon: Any) -> dict[str, tuple[int, int]]:
    """`{uniq: (forte_pct, fraco_pct)}` do perfil ATIVO, memoizado pelo nome.

    POR QUE MEMOIZADO, e o número é medido: o FF do jogo chega a centenas de
    Hz (`core/rumble` abre com isso), e ler o disco por report seria uma
    tempestade de syscalls no caminho mais quente do daemon. O cache é
    `(nome_do_perfil, mapa, selo do maquina.json)` guardado no próprio daemon, no molde de
    `_grab_retry_falhas` e `_steam_input_coop_derrubados` — os dois atributos
    que este arquivo já cria em runtime.

    **QUEM GRAVAR A BARRA INVALIDA O CACHE**, e é uma linha:
    `daemon._rumble_motores_pct = None`. Sem ela a barra nova só vale na
    próxima troca de perfil. É o que o método `rumble.motores.set` de
    `daemon/ipc_handlers.py` tem de fazer ao gravar — RELATADO, porque aquele
    arquivo não é desta posse (ver a entrega desta sprint).

    Perfil ilegível não levanta: cai em mapa vazio, que é "ninguém opinou", e
    o rumble do jogo continua exatamente como era. Vibração é caminho quente e
    transitório — derrubá-lo por um JSON torto seria trocar um ajuste perdido
    por um jogo sem vibração.
    """
    nome = getattr(getattr(daemon, "store", None), "active_profile", None)
    if not isinstance(nome, str) or not nome:
        nome = None
    selo = _selo_da_maquina_a_cada_segundo()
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

        # O padrão do computador por baixo do perfil, e sozinho sem perfil
        # (O-QUE-E-DO-COMPUTADOR-NAO-MUDA-COM-O-JOGO-01).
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


#: ``(quando, selo)`` do ``maquina.json``: o FF do jogo chega a centenas de Hz,
#: e o ``stat`` do arquivo vai no máximo uma vez por segundo.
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


def esquecer_motores_do_perfil(daemon: Any) -> None:
    """Derruba o mapa memoizado das barras — **a linha que faz a barra valer AGORA**.

    Quem grava a barra (`daemon/ipc_handlers._handle_rumble_motores_set`) chama
    isto no MESMO ato. Sem ela o mapa continua sendo o de antes e a barra nova
    só entraria na próxima troca de perfil, com a tela dizendo "aplicado" sobre
    um motor que não mudou — a família de defeito mais cara desta casa.

    Mora AQUI, e não como um `daemon._rumble_motores_pct = None` escrito no
    handler, por duas razões que andam juntas: o cache é desta função (quem o
    lê e quem o esquece ficam à vista um do outro), e `daemon` é `Any` só neste
    arquivo — o `DaemonProtocol` não declara o atributo, que nasce em runtime
    como `_grab_retry_falhas` e `_steam_input_coop_derrubados`. O handler
    escrevendo direto no atributo levava um `attr-defined` do mypy, e calá-lo
    com um `cast` seria esconder a mesma coisa em vez de nomeá-la.
    """
    with contextlib.suppress(Exception):
        daemon._rumble_motores_pct = None


def _pcts_dos_motores(daemon: Any, target_uniq: str | None) -> tuple[int, int]:
    """`(forte_pct, fraco_pct)` da peça mirada — `(100, 100)` sem opinião.

    `target_uniq is None` devolve o par neutro, e a razão é a MESMA disciplina
    do BROADCAST-PROIBIDO-01 logo abaixo: **sem endereço não há peça**, e uma
    barra por peça aplicada a um destino que ninguém nomeou seria a promessa
    do jogador 2 chegando no controle do jogador 1. Byte-idêntico ao que era
    antes de 04/09/2026 nesse caso.
    """
    chave = _chave_da_peca(target_uniq)
    if chave is None:
        return (MOTOR_PCT_PADRAO, MOTOR_PCT_PADRAO)
    par = _motores_do_perfil_ativo(daemon).get(chave)
    if par is None:
        return (MOTOR_PCT_PADRAO, MOTOR_PCT_PADRAO)
    return par


def _mults_por_motor(
    daemon: DaemonProtocol, now: float, target_uniq: str | None
) -> tuple[float, float]:
    """`(mult_fraco, mult_forte)` — o DEGRAU da coluna VEZES a barra de cada motor.

    A CONTA DELA, 04/09/2026, com os números dela:

        efetivo(motor) = degrau x barra(motor)

        degrau 150 %, fraca 100 %, forte 100 %  ->  150 % e 150 %
        degrau 150 %, fraca 100 %, forte  50 %  ->  150 % e  75 %

    **É O ÚNICO LUGAR ONDE A MULTIPLICAÇÃO ACONTECE.** Se ela aparecesse em
    dois, um dos dois envelheceria sozinho — e a barra é justamente o tipo de
    ajuste que só se percebe errado com a mão no plástico.

    E ELA COMPÕE COM O TETO POR CONTROLE em vez de apagá-lo: o teto do card do
    cabo (`08-conexoes`) vira fator por uniq em
    `profiles/manager._controllers_to_rumble_scales` e é aplicado um andar
    ABAIXO, dentro do backend (`_escalar_rumble`, sobre o par já escrito). Os
    dois se multiplicam na ordem degrau → barra → teto, e nenhum come o outro.
    """
    degrau = _game_rumble_mult(daemon, now)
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
    multiplicação da política de intensidade, e ela era invisível: em
    `economia` (0,3) um pedido de 1 vira ZERO e a tela continuava dizendo
    "vibração chegando". Chamador que ignora o retorno continua correto (era
    o contrato até aqui).

    FEAT-VPAD-FF-PASSTHROUGH-01. Decisões (documentadas):
      - `rumble_active` FIXADO manual VENCE: com rumble fixado (usuária
        testando os motores pela GUI), o FF do jogo é IGNORADO — o reassert
        de 200ms manteria o valor fixado de qualquer forma; ignorar evita
        briga de escrita HID. Em passthrough (`rumble_active is None`) o
        reassert é no-op e o FF do jogo manda sozinho.
      - A política global de intensidade é aplicada AQUI (mesmo multiplicador
        do reassert) — o slider vale também para o rumble do jogo.
      - VIBRACAO-POR-MOTOR-01 (04/09/2026): e o degrau não vai sozinho — cada
        motor leva a SUA barra, `efetivo(motor) = degrau x barra(motor)`. Os
        dois `mult` abaixo saem de :func:`_mults_por_motor`, e por isso `weak`
        e `strong` podem sair com fatores diferentes do MESMO controle: é o
        caso dela, `degrau 150 · fraca 100 · forte 50 → 150 % e 75 %`. Sem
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
        Quando ela o leva até o controle, os motores do HID ficam em ZERO —
        o bit que pede rumble ao firmware cala a háptica por áudio — e o par
        devolvido é o que chegou pela háptica. Sem ``vpad`` (os chamadores de
        antes) nada muda.
    """
    if daemon.config.rumble_active is not None:
        # Rumble fixado manual vence o FF do jogo — e a háptica fina dele.
        _levar_a_haptica_fina(daemon, vpad, target_uniq, 0, 0)
        return None
    controller = daemon.controller
    mult_fraco, mult_forte = _mults_por_motor(daemon, time.monotonic(), target_uniq)
    weak_eff = max(0, min(255, round(weak * mult_fraco)))
    strong_eff = max(0, min(255, round(strong * mult_forte)))
    motores = (weak_eff, strong_eff)
    if _levar_a_haptica_fina(
        daemon,
        vpad,
        target_uniq,
        weak_eff,
        strong_eff,
        reaplicar=lambda: apply_game_rumble(
            daemon, weak, strong, target_uniq=target_uniq, vpad=vpad
        ),
    ):
        motores = (0, 0)

    # Any: o targeting por-uniq é opcional no backend (só o PyDualSense o
    # tem; IController/FakeController não) — o gate é o callable() abaixo.
    rumble_for: Any = getattr(controller, "set_rumble_for", None)
    if target_uniq is not None:
        # Um endereço foi pedido: mira ou descarta — NUNCA broadcast
        # (BROADCAST-PROIBIDO-01). É a mesma decisão dos três irmãos.
        if callable(rumble_for):
            try:
                if rumble_for(target_uniq, *motores):
                    return (weak_eff, strong_eff)
            except Exception as exc:
                logger.warning("game_rumble_target_failed", err=str(exc), target=target_uniq)
                return None
        # MAC pedido não casou nenhum handle (ou backend sem a API por-uniq)
        # → descarta com log, nunca broadcast.
        logger.debug("game_rumble_sem_alvo_descartado", target=target_uniq)
        return None
    try:
        controller.set_rumble(weak=weak_eff, strong=strong_eff)
    except Exception as exc:
        logger.warning("game_rumble_failed", err=str(exc))
        return None
    return (weak_eff, strong_eff)


def _levar_a_haptica_fina(
    daemon: Any,
    vpad: Any,
    target_uniq: str | None,
    weak: int,
    strong: int,
    *,
    reaplicar: Callable[[], object] | None = None,
) -> bool:
    """O rumble do pad SEM háptica vai à háptica fina do lugar. True = ela leva.

    NO-MODO-XBOX-TUDO-FUNCIONA-01, parte 4, 29/09/2026. Só o pad ``uinput``
    converte: ele é o pad de todo cartão no modo Xbox (o Xbox 360 vestido), e
    o do cartão Xbox ou Nintendo no modo DualSense — o jogo não tem canal de
    háptica nenhum ali, só os dois motores. O pad ``uhid`` é um DualSense para
    o jogo, e o jogo escolhe sozinho entre o rumble e a háptica dele.

    O pad que não converte manda ZERO ao dono: o tocador que tocava o rumble
    daquele controle (o pad que acabou de sair do ``uinput``, o rumble fixado
    pela tela) cala. Sem endereço não há lugar, e nada se pergunta.
    """
    if not isinstance(target_uniq, str) or not target_uniq:
        return False
    alto_falante = getattr(daemon, "_alto_falante_subsystem", None)
    levar = getattr(alto_falante, "levar_o_rumble", None)
    if not callable(levar):
        return False
    converte = getattr(vpad, "backend", None) == "uinput"
    try:
        leva = levar(
            target_uniq,
            weak if converte else 0,
            strong if converte else 0,
            reaplicar=reaplicar if converte else None,
        )
    except Exception as exc:  # a háptica fina nunca derruba o rumble do jogo
        logger.debug("haptica_fina_do_rumble_falhou", err=str(exc))
        return False
    return converte and leva is True


def apply_game_trigger(
    daemon: DaemonProtocol,
    side: str,
    block: bytes,
    *,
    target_uniq: str | None = None,
) -> None:
    """Aplica no físico o trigger effect que o JOGO escreveu no vpad (REPLICA-03).

    Sem broadcast de propósito (diferente do rumble): replicar um efeito de
    gatilho em TODOS os controles pintaria o jogador errado. Sem MAC alvo ou
    sem a API por-uniq no backend (FakeController), a réplica é descartada com
    log — nunca degrada para broadcast.
    """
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

    CADUCOU em 23/09/2026 o «o número NO CONTROLE é o que o JOGO atribuiu»: por
    decisão dela o número é do Hefesto, e `set_game_output_for` o recusa.
    O que o jogo escreveu é CONTADO antes, a cada mudança (o fim do módulo).
    """
    if target_uniq is not None:
        _o_numero_que_o_jogo_escreveu(daemon, bits, target_uniq)
    fn: Any = getattr(daemon.controller, "set_game_output_for", None)
    if target_uniq is None or not callable(fn):
        logger.debug("game_player_leds_sem_alvo_descartado", target=target_uniq)
        return
    try:
        fn(target_uniq, player_leds=bits)
    except Exception as exc:
        logger.warning("game_player_leds_failed", err=str(exc), target=target_uniq)


def end_game_output_session(
    daemon: DaemonProtocol, *, target_uniq: str | None = None
) -> None:
    """Fim da sessão uhid do jogador: devolve perfil/paleta/co-op (REPLICA-03)."""
    _esquecer_o_numero_do_jogo(daemon, target_uniq)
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
    # O-NUMERO-DO-JOGADOR-SE-REORGANIZA-NA-HORA-E-O-JOGO-VE-01, cura 2: ``player``
    # é o número da carta; o índice de alocação do co-op vai em campo próprio.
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
        14/09/2026: o uinput do caminho Xbox é ESCOLHA dela, não degradação, e não
        entra (o vpad carrega o caminho em que nasceu, `caminho_do_vpad`);
      - emulação ligada SEM device (start falhou): `vpad_ausente`.

    Só leitura de atributos — nunca propaga exceção pro `state_full` (getattr
    defensivo em tudo; daemons dublados de teste não têm coop/store).
    """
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
    if getattr(device, "flavor", None) != "dualsense":
        return True, []
    motivos: list[str] = []
    motivo_do_p1 = motivo_da_degradacao(device)
    if motivo_do_p1 is not None:
        motivos.append(motivo_do_p1)
    coop = getattr(daemon, "_coop_manager", None)
    players = getattr(coop, "_players", None)
    if isinstance(players, dict):
        for player in players.values():
            vpad = getattr(player, "vpad", None)
            if vpad is None or motivo_da_degradacao(vpad) is None:
                continue
            motivos.append(f"jogador_{_rotulo_do_jogador(coop, player)}_uinput")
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


def _autoridade_do_jogo(daemon: Any) -> bool:
    """True SÓ quando o sinal STICKY diz que o jogo tem a autoridade (R-04).

    Contradição 3 da §5 do plano — são DOIS sinais para DUAS decisões, e
    fundi-los quebra um dos dois lados:

    - **operação destrutiva** (recriar/parar vpad) lê `display_authority`, que
      é sticky por ~30 s: fail-safe aqui é NÃO destruir, então segurar o gesto
      por mais alguns segundos depois de o jogo perder o foco é exatamente o
      erro que queremos cometer;
    - **reversão de modo para desktop** lê a janela CRUA
      (`lifecycle._janela_de_jogo_em_foco`, R-02): lá o sticky congelaria a
      reversão legítima ao fechar o jogo.

    Ausência do atributo (dublês de teste, daemon antigo) e qualquer leitura
    não-`"game"` NÃO bloqueiam: o risco declarado do R-04 é o gate largo demais
    fazer o perfil não valer NUNCA — que agrava a queixa que ele veio curar.
    """
    return getattr(daemon, "display_authority", "unknown") == "game"


def _recriacao_bloqueada_por_jogo(
    daemon: DaemonProtocol, *, origin: str, motivo: str
) -> bool:
    """True quando destruir/recriar o vpad AGORA arrancaria o controle do jogo.

    R-04 (auditoria 23/07). Medido ao vivo: recriar o vpad com o jogo já
    rodando invalida os handles que ele abriu — a Steam nunca reabre o hidraw
    do vpad do P1 — e o resultado é "abri o jogo e os controles morreram no
    meio da partida". Quem dispara essa recriação sem ela pedir é o caminho
    automático (perfil/autoswitch/hotplug), e é só ele que este gate segura:

    - ``origin == "manual"`` NUNCA é bloqueado. Trocar de máscara com o jogo
      aberto é uma escolha legítima dela (o botão de força do VPAD-02 vive
      disso); a última palavra é sempre da usuária;
    - com o R-04 completo o caso praticamente some: o modo do perfil passa a
      ser armado NO LAUNCH (`launch_env.arm_launch_profile`), antes de o jogo
      executar, e a aplicação tardia vira no-op por idempotência.

    Nunca silencioso: warning no journal + contador no store, para o gesto
    recusado ter rastro (a mesma disciplina do `rebackend_suprimido_por_*`).

    VERDADE-01 (18/08): o warning sai UMA vez por episódio de bloqueio, não a
    cada volta. Na noite de 18→19/08 o journal encheu de
    `vpad_recriacao_bloqueada_por_jogo` alternando `dualsense->xbox` e
    `xbox->dualsense` porque quem chamava lia True e tentava de novo; o latch
    (`_bloqueio_recriacao_episodio`) morre sozinho na borda em que o jogo perde
    a autoridade, então um bloqueio NOVO volta a ser gritado. O contador do
    store continua subindo a cada recusa — ele é a frequência, o log é o fato.

    UM DONO SÓ — A-TRAVA-DO-JOGO-ABERTO-TEM-UM-DONO-01 (01/10/2026). A pergunta
    «posso recriar com o jogo aberto?» se fazia em cinco lugares, de três
    jeitos, e o juiz da máscara do co-op não perguntava. Agora todo destruidor
    de pad pergunta aqui:

    - as origens de :data:`ORIGENS_QUE_PASSAM_COM_O_JOGO` passam, e com o jogo
      na autoridade dizem uma linha (`pad_recriado_com_o_jogo_aberto
      origem=… decisao=… motivo=…`): até aqui o gesto passava calado, e achar
      quem recriou às 03:07:09 de 30/09 custou juntar cinco eventos;
    - toda outra origem espera, e o aviso sai UMA vez por origem por episódio
      (o latch é um conjunto, e não uma vaga): com `reconciliacao`,
      `coop_tique` e `profile` se revezando no mesmo episódio, uma vaga só
      rearmaria o aviso a cada troca, e o diário encheria como em 18→19/08.
    """
    decisao = ORIGENS_QUE_PASSAM_COM_O_JOGO.get(origin)
    if decisao is not None:
        if _autoridade_do_jogo(daemon):
            logger.info(
                "pad_recriado_com_o_jogo_aberto",
                origem=origin,
                decisao=decisao,
                motivo=motivo,
            )
        return False
    # O lançamento já vestiu o pad, e o jogo está para abrir — ou já abriu —
    # mesmo quando a janela ainda não disse `game`. Recriar nesse vão é o
    # mesmo arranque de handle que o R-04 segura depois. O gesto dela passou
    # na linha de cima. A trava é do `arm_launch_profile`, e um lançamento
    # novo a solta ANTES de vestir o pad dele, senão o arming se bloqueava.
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
        # Borda de saída: o jogo devolveu a autoridade — o próximo bloqueio é
        # um episódio novo e merece linha própria no journal.
        with contextlib.suppress(Exception):
            daemon._bloqueio_recriacao_episodio = None  # type: ignore[attr-defined]
        return False
    # O episódio guarda as ORIGENS, não os motivos: a noite de 18→19/08
    # alternava `dualsense->xbox` e `xbox->dualsense` no mesmo laço, e chavear
    # pelo motivo deixaria as duas linhas se revezando para sempre. O motivo de
    # cada recusa segue no DEBUG.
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
    """`chave` (uma origem, ou o lançamento) ainda não foi dita neste episódio?

    O episódio é o conjunto em `_bloqueio_recriacao_episodio`, e acaba na
    borda em que o jogo devolve a autoridade (:func:`_recriacao_bloqueada_por_jogo`
    o zera). Anota a chave e devolve True na primeira vez; False nas outras.
    """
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
    """Reconciliação de LAUNCH throttada a 1 Hz (R-04 arming + R-06 exceção).

    Chamada do `dispatch_gamepad` — ou seja, do poll loop, ao lado do dreno de
    pendência do R-03 e com a mesma disciplina de throttle. Duas coisas, ambas
    best-effort e nenhuma delas podendo derrubar o dispatch do controle:

    1. `arm_launch_profile` — aplica o modo do perfil quando o marker do
       wrapper mostra um launch em curso (R-04), idempotente por `(appid,
       epoch)`;
    2. `sync_steam_input_exception` — liga/desliga a exceção por appid (R-06).

    IGNORE-NO-FIM-DA-SEQUENCIA-01 (12/08/2026) acrescentou a terceira, que é o
    lado "disparar quando sossega" do padrão: `vigiar_a_mesa` arma o relógio
    quando a mesa mudou sem borda que materializasse (o caso medido: três
    jogadores registrados com o grab pendente, físicos=4 e vpads=1 por dez
    segundos), e `rematerializar_se_sossegou` reavalia a cobertura e regrava
    quando a rajada termina.

    **Ressalva honesta:** esta reconciliação é chamada do `dispatch_gamepad`, ou
    seja, do poll loop. No journal de 12/08 o poll loop ficou MUDO das 00:15:32
    às 00:15:41 — e um vigia que anda no relógio do loop não anda quando o loop
    não anda. O sossego cura a decisão tomada cedo demais; não cura loop parado,
    que é defeito de outro dono e continua aberto.

    Decisão registrada: o lugar canônico deste par é a cadência do `_poll_loop`
    (`lifecycle.py`), junto de `_drenar_modo_pendente`. Ele mora aqui porque é
    o ponto de 1 Hz alcançável a partir deste subsystem; a semântica é a mesma
    e o custo por tick sem vencimento é uma comparação de float.
    """
    try:
        agora = time.monotonic()
        if agora < getattr(daemon, "_launch_reconcile_next_at", 0.0):
            return
        daemon._launch_reconcile_next_at = (  # type: ignore[attr-defined]
            agora + LAUNCH_RECONCILE_INTERVAL_SEC
        )
    except Exception:
        # Daemon dublado/imutável (ou carimbo corrompido): sem throttle não há
        # reconciliação — e o dispatch do controle, que é a ROTA do jogo, NUNCA
        # pode cair por causa de um extra. Mesma disciplina do `_materialize_
        # launch_env`: falha aqui vira ausência de recurso, nunca input morto.
        logger.debug("launch_reconcile_throttle_indisponivel", exc_info=True)
        return
    with contextlib.suppress(Exception):
        from hefesto_dualsense4unix.daemon.launch_env import arm_launch_profile

        arm_launch_profile(daemon)
    with contextlib.suppress(Exception):
        sync_steam_input_exception(daemon)
    with contextlib.suppress(Exception):
        from hefesto_dualsense4unix.daemon.launch_env import (
            rematerializar_se_sossegou,
            vigiar_a_mesa,
        )

        # Ordem deliberada: vigiar ANTES de disparar. Um relógio armado neste
        # mesmo tique não vence agora (a janela é de 0,6 s e o tique é de 1 s),
        # então o disparo acontece no PRÓXIMO — nunca no mesmo instante em que
        # a mudança foi notada, que seria decidir durante a sequência de novo.
        vigiar_a_mesa(daemon)
        rematerializar_se_sossegou(daemon)


def _rebackend_em_cooldown(daemon: DaemonProtocol, now: float) -> bool:
    """True se a última tentativa de rebackend está a menos de um cooldown.

    O carimbo (`daemon._last_rebackend_ts`) é um só para as duas bordas
    (hotplug e re-seleção pela GUI) de propósito: o modo de falha que a trava
    cobre — uhid que aceita o CREATE2 mas nunca faz bind — é o mesmo nos dois
    caminhos, e alternar entre eles não pode burlar o cooldown.
    """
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
      é uinput por escolha dela; o pad renasce no caminho em que nasceu;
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
    # NOTA DATADA — 09/08/2026 (ESCONDER-EM-VEZ-DE-SAIR-01). Havia aqui um gate
    # que recusava a rede de segurança do vpad durante a exceção: *"durante a
    # exceção não há vpad a salvar — o dispositivo do jogo é o físico"*. A
    # premissa inverteu-se. Agora o dispositivo do jogo marcado É o vpad, e um
    # vpad que morreu no meio da partida (reconexão BT, o cenário mais provável
    # desta máquina) precisa da rede MAIS no jogo marcado do que fora dele —
    # sem ele, o físico segue escondido e ela fica com zero controles.
    if not controller_allows_uhid(daemon):
        return False  # backend fake: nunca registrar um Edge real (VPAD-08)
    if device is None:
        # VPAD-09: sem device NENHUM. Se a emulação está desligada por escolha,
        # não há o que reviver; se está ligada na config, o start do boot
        # falhou inteiro (ex.: EACCES na race da ACL) e ninguém mais tenta.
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
        # ORIGEM-QUE-MENTE-01: revive pós-falha é rede de segurança, não gesto.
        # O caminho é o do dono da sessão (O-MODO-XBOX-NAO-E-QUEDA-02): sem ele
        # o start não opina, e o modo que o perfil escolheu voltava ao DualSense.
        return start_gamepad_emulation(
            daemon,
            origin="profile",
            caminho=nomear_o_restart(daemon, "revive_pos_falha_total"),
        )
    # O uinput do modo Xbox é escolha dela, não queda (O-MODO-XBOX-NAO-E-QUEDA-02):
    # a pergunta tem um dono só, e ele lê a máscara, o canal e o caminho.
    if motivo_da_degradacao(device) is None:
        return False
    if not uhid_available():
        return False  # uhid segue quebrado: derrubar o uinput seria só input drop
    # R-04: a promoção abaixo destrói e recria o vpad. A docstring desta função
    # sempre admitiu que "o jogo aberto PERDE o vpad por um instante" e julgou
    # o preço aceitável; a medição de 23/07 mostrou que não é um instante — a
    # Steam não reabre o handle e o jogo fica sem controle o resto da sessão.
    # Com o jogo na autoridade, a recuperação de uma degradação (que no pior
    # caso custa vibração) não pode custar o controle inteiro. Fora do jogo a
    # promoção segue igual, e o hotplug seguinte tenta de novo.
    if _recriacao_bloqueada_por_jogo(daemon, origin="hotplug", motivo="promocao_uhid"):
        return False
    now = time.monotonic()
    if _rebackend_em_cooldown(daemon, now):
        # A tentativa anterior (desta borda OU da re-seleção na GUI — o
        # carimbo é um só) acabou de recriar o device e voltou ao uinput:
        # insistir agora seria o input drop em loop que a ressalva do
        # VPAD-01 proíbe. Nunca silencioso: o motivo fica no journal.
        logger.info("rebackend_suprimido_por_cooldown", origem="hotplug")
        return False
    daemon._last_rebackend_ts = now

    logger.info("vpad_promovendo_para_uhid", motivo="vpad degradado com uhid disponível")
    # `persist=False`: a preferência não mudou, só o backend. `release_grab=False`:
    # soltar o grab aqui devolveria o controle físico ao jogo no meio da troca.
    stop_gamepad_emulation(daemon, persist=False, release_grab=False)
    # ORIGEM-QUE-MENTE-01: promoção de backend é manutenção interna.
    #
    # `flavor=None`, e NÃO `"dualsense"` (MÁSCARA-POR-JOGADOR-01, 29/08/2026).
    # A linha acima diz *"a preferência não mudou, só o backend"* — e um flavor
    # cravado na chamada dizia o contrário: `start_gamepad_emulation_desfecho`
    # grava o que recebe em `config.gamepad_flavor`. Até a máscara por aparelho
    # existir isso era inofensivo (só se chegava aqui com `device.flavor ==
    # "dualsense"`, o que implicava a sessão já em dualsense, e a atribuição era
    # no-op). Com ela, o P1 pode estar em `dualsense` POR ESCOLHA DELE numa
    # sessão `xbox` — e a promoção de backend viraria a máscara da SESSÃO para
    # dualsense, contaminando a GUI, o disco e todo secundário que herda o valor
    # global no `_flavor()` do co-op. `None` faz a chamada ler
    # `config.gamepad_flavor` (a da sessão, intacta) enquanto `mascara_efetiva`
    # devolve a escolha do aparelho para o vpad — que é o uhid que esta função
    # veio buscar. O gate lá em cima já garantiu que a efetiva é dualsense.
    #
    # E o caminho é o do dono da sessão, pelo mesmo motivo: sem ele o start não
    # opina, e o modo da sessão (o do perfil em foco) voltava ao default. Até
    # 28/09 era o do pad que caiu, uma segunda fonte que só coincidia com o
    # dono enquanto ninguém mudava de modo (O-MODO-XBOX-NAO-E-QUEDA-02).
    return start_gamepad_emulation(
        daemon, origin="profile", caminho=nomear_o_restart(daemon, "promocao_uhid")
    )


def primary_identity(daemon: DaemonProtocol) -> str | None:
    """MAC canônico do controle PRIMÁRIO, ou None (MÁSCARA-POR-JOGADOR-01).

    A identidade que o `external_mask` usa como chave é a MESMA que o resto da
    casa já usa para o P1: `backend.primary_uniq` — o uniq do evdev, o mesmo
    que `core.evdev_reader.discover_dualsense_evdevs` devolve para os
    secundários e que o `sysfs_leds` lê como HID_UNIQ. Reconstruí-la aqui seria
    a segunda implementação que `ExternalMaskRegistry._key` existe para evitar.

    **None não é falha, é a resposta honesta** *"não sei de quem é este vpad"*,
    e é o que o `make_virtual_pad` interpreta como "use a máscara do jogo".
    Cai aqui em três casos reais e todos já existiam: backend sem a
    propriedade (`FakeController` do `run.sh --fake`), daemon offline no boot
    (o vpad sobe ANTES do `controller.connect()` — invariante VPAD-03/BT-01), e
    a key de fallback por path, que o `primary_uniq` já devolve como None desde
    a auditoria M3 (`backend_pydualsense.py:4259-4284`), justamente porque um
    pseudo-MAC furava o guard anti-input-dobrado do co-op.
    """
    uniq = getattr(getattr(daemon, "controller", None), "primary_uniq", None)
    return uniq if isinstance(uniq, str) and uniq else None


def read_primary_calibration(daemon: DaemonProtocol) -> bytes | None:
    """Feature 0x05 do controle PRIMÁRIO para o vpad do P1 (GYRO-01).

    Best-effort por contrato: backend sem `read_calibration` (FakeController),
    daemon offline (o vpad sobe antes do `controller.connect` no boot) ou
    falha de leitura devolvem None e o vpad fica no 0x05 canônico — o
    invariante "vpad sempre nasce" nunca depende do físico.
    """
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
    """Sobe o espelho de motion do P1 (GYRO-01): hidraw do físico → vpad.

    Só existe no caminho uhid (o uinput não tem `forward_motion` — é evdev
    puro) e só quando o backend expõe `hidraw_path` (o FakeController não tem
    físico para espelhar). O `path_provider` re-resolve o hidraw do PRIMÁRIO
    a cada (re)abertura — hotplug/retarget convergem sem recriar o reader; o
    `attach_motion_reader` do backend fecha o ciclo cutucando o reader na
    troca de primário (`_recompute_primary`).
    """
    stop_motion_reader(daemon)  # idempotência: nunca dois readers no mesmo P1
    if getattr(device, "backend", None) != "uhid":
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

    # BROKER-01 §6.3: opener broker-aware — o reader reabre o hidraw via fd
    # do broker root (funciona com o nó ESCONDIDO pelo hide do grab) e cai em
    # os.open por caminho quando o broker está ausente (comportamento de hoje).
    reader = PhysicalReportReader(
        path_provider=_primary_hidraw, vpad=device, opener=make_broker_opener(daemon)
    )
    if not reader.start():  # pragma: no cover - start() atual nunca falha
        return
    daemon._motion_reader = reader
    attach: Any = getattr(daemon.controller, "attach_motion_reader", None)
    if callable(attach):
        with contextlib.suppress(Exception):
            attach(reader)
    logger.info("motion_reader_spawned", player=1)


def stop_motion_reader(daemon: DaemonProtocol) -> None:
    """Para o espelho de motion do P1 (idempotente).

    Chamado ANTES do `device.stop()` em `stop_gamepad_emulation`: o reader
    escreve no /dev/uhid do vpad e não pode sobreviver ao fd do device.
    """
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
    """Anota no vpad o par que FOI AOS MOTORES (MOTOR-QUE-NAO-SE-VE-01).

    Dono único da anotação, e função de módulo por isso: os dois sinks (o do
    P1 aqui e o de cada jogador do co-op em `CoopManager`) escrevem no MESMO
    campo, e dois jeitos de escrevê-lo divergiriam na primeira mudança — a
    classe de defeito registrada nesta casa.

    ``efetivo is None`` NÃO anota: é o rumble fixado pela GUI vencendo o do
    jogo, ou uma escrita recusada pelo backend. Registrar zero ali seria dizer
    "os motores receberam parada" quando o que houve foi "ninguém escreveu".

    Vpad ausente ou sem o método degrada calado — é o mesmo contrato
    duck-typed do `forward_motion`: no caminho uinput não há o que anotar, e
    os dublês de teste não precisam conhecer o método.
    """
    if efetivo is None or vpad is None:
        return
    anotar = getattr(vpad, "registrar_rumble_no_fisico", None)
    if anotar is None:
        return
    with contextlib.suppress(Exception):
        anotar(efetivo[0], efetivo[1])


def make_primary_rumble_sink(daemon: DaemonProtocol) -> Callable[[int, int], None]:
    """Sink de FF do vpad do P1 → rumble físico do controle PRIMÁRIO.

    FEAT-VPAD-FF-PASSTHROUGH-01: o MAC do primário é resolvido NA HORA do
    rumble (`primary_uniq` muda em hotplug); com o co-op ativo isso garante
    que o rumble do P1 não sacode o controle dos outros jogadores. Backend
    sem `primary_uniq` (ex.: FakeController) cai em broadcast.

    MOTOR-QUE-NAO-SE-VE-01: o vpad é lido AQUI, na hora do rumble, e não
    capturado na criação do sink — o sink nasce ANTES do vpad (ele é argumento
    do construtor), e uma referência capturada seria eternamente None.
    """

    def _sink(weak: int, strong: int) -> None:
        uniq = getattr(daemon.controller, "primary_uniq", None)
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
        # BT-04(b): apply automático (perfil/autoswitch) com vpad degradado é
        # no-op SEMPRE. DEBUG de propósito: o autoswitch flapando reaplicaria
        # a cada troca de janela e um INFO viraria spam no journal; o rastro
        # visível para a usuária é o badge de degradação do VPAD-05.
        logger.debug("rebackend_suprimido_por_origem_automatica", origem=origin)
        return False
    if not controller_allows_uhid(daemon):
        return False  # backend fake: nunca registrar um Edge real (VPAD-08)
    if not uhid_available():
        return False  # uhid segue quebrado: derrubar o uinput seria só input drop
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

    O-CAMINHO-NAO-VAZA-01, 17/09/2026. A herança é a ESCOLHA DELA
    (`config.gamepad_caminho_global`, o que o boot relê de
    `gamepad_caminho.flag`), nunca o caminho da sessão que está correndo.

    ATÉ 17/09 ESTA RESPOSTA SAÍA DE `config.gamepad_caminho` — o slot da SESSÃO
    —, e era o vazamento inteiro: o `"xbox"` que o perfil do FICTICIO04 pede
    ficava lá e virava lei sobre os 29 perfis que não opinam. O FICTICIO03, que
    não tem sequer seção `mode`, abria em uinput, e com ele iam embora as dez
    linhas do mapa que só existem no caminho DualSense — a IMU entre elas. A
    queixa dela: *"joguei um jogo com controle por movimento e na hora do vamos
    ver o controle não deu resposta"*.

    É função nomeada, e não uma linha embutida, para a régua poder MORDER o
    ponto exato: `test_o_caminho_nao_vaza_entre_jogos` repõe aqui a leitura
    velha e o laço de produção inteiro roda por cima dela.

    E AGORA NÃO HERDA DE LUGAR NENHUM — CAMINHO-CONTAGIO-01, ponto 2 do escopo
    de 19/09/2026, e é ordem dela:

        *"sim tudo dualsense, tudo ligado mascara dualsense por default mas
        esse vazamento me preocupa"*  <!-- noqa-acento: citação literal dela -->

    A O-CAMINHO-NAO-VAZA-01 mudou a FONTE da herança — do slot da sessão para a
    escolha dela — e o vazamento voltou por outra porta: o `gamepad_caminho.flag`
    é escrito por TODO gesto manual, e o PS + R3 dentro de um jogo é manual.
    Medido em 18/09: um aperto no FICTICIO04 carimbou `xbox` no arquivo
    global, e **26 dos 29 perfis não têm `mode.caminho`** — herdaram todos, o
    FICTICIO03 entre eles, com giroscópio e touchpad fora do jogo.

    **A CURA NÃO É UMA FONTE MELHOR, É NENHUMA FONTE.** Enquanto um start sem
    opinião herdar de qualquer lugar, existe um lugar a envenenar; a terceira
    porta seria achada pela terceira vez. O caminho DualSense é o que tem TODAS
    as features (UHID: giroscópio, acelerômetro e touchpad chegam ao jogo), e é
    o default que a ordem dela de 17/09 já pedia — *"os jogos e perfis tem que
    iniciar com todas as features ativadas por default"*.

    O `gamepad_caminho_global` CONTINUA EXISTINDO e continua sendo escrito: ele
    é o que a tela mostra como escolha dela e o que o `--status` relata. O que
    mudou é que ninguém NASCE dele.

    **DEVOLVER ``None`` É O QUE ENTREGA «TUDO DUALSENSE», E NÃO CRAVAR
    `dualsense`** — medido em 19/09, e a diferença aparece num caso só, que é
    justamente o dela. ``None`` significa *"ninguém escolheu"*, e quem lê
    aplica `virtual_pad.caminho_resolvido`, que responde pela MÁSCARA:

        caminho_resolvido(None, "dualsense")  ->  dualsense   (UHID: tudo ligado)
        caminho_resolvido(None, "xbox")       ->  xbox

    A máscara nasce `dualsense`, então o default É DualSense para todo perfil
    que não opina — que é o FICTICIO03 e os outros 25. Cravar `dualsense` aqui
    daria o mesmo resultado nesse caso e um resultado ERRADO no outro: com o
    cartão do P1 em «Xbox 360» (escolha dela, máscara `xbox`), o slot passaria
    a dizer `dualsense` sobre um aparelho que `quer_uhid` mantém em uinput — a
    tela afirmando DualSense sobre um vpad Xbox. É o F7 desta casa, o produto
    dizendo uma coisa e fazendo outra, e foi a premissa de
    `test_com_o_cartao_em_xbox_360_o_chip_acende_o_escolhido_e_nao_a_mascara`
    que o revelou.
    """
    return None


def _ha_jogo_em_foco(daemon: DaemonProtocol) -> bool:
    """Há uma janela de jogo em foco AGORA? — CAMINHO-CONTAGIO-01, 19/09/2026.

    Fachada sobre `lifecycle._janela_de_jogo_em_foco`, que é quem tem o
    detector (e reconhece o cliente Steam junto dos `steam_app_<id>`, pela
    VPAD-NA-JANELA-DA-STEAM-01). Existe como função nomeada pela mesma razão do
    `_caminho_a_herdar` logo acima: a régua morde o ponto exato.

    **NUNCA LEVANTA, e falha para `False`** — quem chama é a rota de escrita de
    um gesto dela, e o lado seguro aqui é ESCREVER o global. Perder uma escolha
    dela é pior que um vazamento que o ponto 2 já tornou inofensivo.
    """
    olhar = getattr(daemon, "_janela_de_jogo_em_foco", None)
    if not callable(olhar):
        return False
    try:
        return bool(olhar())
    except Exception as exc:  # pragma: no cover — detector de janela é frágil
        logger.debug("jogo_em_foco_indisponivel", err=str(exc))
        return False


#: Sentinela de `_guardar_o_caminho`: *"o da sessão é o que o chamador pediu"*.
#: Existe porque ``None`` é um VALOR aqui — *"ninguém escolheu"* — e precisa
#: chegar ao slot para limpá-lo. Um default ``None`` engoliria a limpeza.
_O_MESMO_QUE_O_PEDIDO: Any = object()


def _guardar_o_caminho(
    daemon: DaemonProtocol,
    caminho: str | None,
    *,
    origin: OrigemEmulacao,
    da_sessao: Any = _O_MESMO_QUE_O_PEDIDO,
) -> None:
    """Anota o CAMINHO — e são DOIS lugares, porque são DUAS perguntas.

    MODO-DE-CONEXAO-01, 13/09/2026, corrigido pela O-CAMINHO-NAO-VAZA-01
    (17/09/2026).

    `config.gamepad_caminho` responde *"qual caminho vale NESTA sessão"* — é dele
    que vivem a tela (`ipc_handlers._caminho_publicado`), as envs do wrapper
    (`launch_env`), o ciclo do PS + R3 (`hotkey._ponte_viva`) e os secundários
    (`coop._caminho`). Guarda o caminho ESCOLHIDO, nunca um derivado da máscara:
    ``None`` é o valor *"ninguém escolheu"*, e quem lê aplica
    `virtual_pad.caminho_resolvido` por conta própria.

    `config.gamepad_caminho_global` responde *"o que ELA escolheu, para valer em
    todo jogo"* — é o que o boot relê de `gamepad_caminho.flag`, e é o único
    lugar de onde um start sem opinião pode herdar. Só o gesto MANUAL escreve
    aqui, pela mesma R-07 que governa o liga/desliga logo abaixo.

    A SEPARAÇÃO É A CURA, e o defeito que ela mata foi medido no disco dela em
    17/09/2026: `ficticio04.json` e `future_knight.json` pedem
    `"caminho": "xbox"`; `ficticio03.json` não tem seção `mode` nenhuma; e o
    `gamepad_caminho.flag` diz `dualsense` — a escolha dela nunca foi xbox. Com
    UM slot só, o apply do FICTICIO04 carimbava `"xbox"` e o FICTICIO03 o
    herdava na volta seguinte, caía em uinput e perdia a IMU inteira, que é a
    queixa *"joguei um jogo com controle por movimento e na hora do vamos ver o
    controle não deu resposta"*. Decisão dela ao ver a causa: *"deveria ficar só
    pra aquele jogo do perfil não?"*

    NOTA DATADA — 17/09/2026, e ela CADUCA meia linha de 13/09. Esta docstring
    dizia *"quem não manda caminho não apaga o que estava"*, e o corpo obedecia:
    um pedido sem opinião retornava cedo e deixava o slot intacto. Era certo num
    mundo de UM slot — apagar ali teria apagado a escolha dela junto. Com a
    escolha dela morando em `gamepad_caminho_global`, o retorno cedo virou
    exatamente o vazamento: era ele que segurava o `"xbox"` do jogo anterior
    para o jogo seguinte e para os três secundários. Agora o slot ACOMPANHA a
    sessão, e limpar não perde nada.
    """
    from hefesto_dualsense4unix.integrations.virtual_pad import normalizar_caminho

    # O DA SESSÃO — sempre, e para qualquer origem, INCLUSIVE para limpar.
    pedido = caminho if da_sessao is _O_MESMO_QUE_O_PEDIDO else da_sessao
    daemon.config.gamepad_caminho = normalizar_caminho(pedido)
    # A ESCOLHA DELA — só o gesto manual. Perfil, boot, autoswitch e hotplug
    # nunca escrevem aqui.
    escolhido = normalizar_caminho(caminho)
    if escolhido is None or origin != "manual":
        return
    # E O GESTO DENTRO DE UM JOGO FICA NO JOGO — CAMINHO-CONTAGIO-01, ponto 1
    # do escopo de 19/09/2026. Decisão dela: *"tá mas isso é claramente um
    # vazamento."*  <!-- noqa-acento: citação literal dela -->
    #
    # O PS + R3 num jogo grava DUAS vezes: no perfil daquele jogo, que é a
    # decisão dela, e neste arquivo global, que vale para todos. Medido no log
    # de 18/09, 11:18:21 — um aperto no FICTICIO04 virou lei sobre 26 jogos.
    #
    # A GUARDA É A JANELA, e não "gravou num perfil": o gesto no desktop também
    # grava num perfil (o da área de trabalho), e ali escrever no global é o
    # comportamento certo — é onde ela escolhe para valer em todo jogo. A
    # pergunta que separa os dois é *"há um jogo aberto agora?"*, e ela já tem
    # dono nesta casa: `lifecycle._janela_de_jogo_em_foco`, leitura CRUA da
    # janela em foco (o sticky de 30 s congelaria o desktop logo após fechar o
    # jogo).
    #
    # FALHA PARA O LADO DE ESCREVER: sem o detector, ou com ele levantando, o
    # global é escrito como antes. A perda de uma escolha dela é pior que um
    # vazamento que o ponto 2 já tornou inofensivo — ninguém mais nasce daqui.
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

        # A ORIGEM VAI JUNTO (O-MODO-XBOX-NAO-E-QUEDA-02, item (a)): é ela que
        # separa, no boot, a escolha dela do `xbox` sem origem de 18/09.
        save_gamepad_caminho(escolhido, origem=ORIGEM_DO_GESTO_FORA_DO_JOGO)


def caminho_da_sessao(daemon: Any) -> str | None:
    """O MODO que vale nesta sessão — o dono único que todo restart lê.

    O-MODO-XBOX-NAO-E-QUEDA-02 (28/09/2026), item 1 da cura consolidada. O
    slot da sessão (`config.gamepad_caminho`) é escrito por quem ESCOLHE o
    modo: o perfil ativado (o lançamento, o autoswitch, o boot) e o gesto dela.
    Quem só RECRIA o pad (a ordem do co-op, o revive, a volta do Steam Input, a
    promoção, o juiz das máscaras, o cartão, a saída do Modo Nativo, a
    automação de dois controles) lê daqui e não escolhe nada.

    Medido na sessão dela de 27/09 às 21h07 e às 23h28: o lançamento do
    FICTICIO03 pôs o pad em DualSense e, segundos depois, um restart o devolveu
    ao Xbox sem que o diário dissesse quem pediu. Cada restart tinha a sua
    fonte (a foto da suspensão, o caminho do pad velho, nenhuma).
    """
    from hefesto_dualsense4unix.integrations.virtual_pad import normalizar_caminho

    return normalizar_caminho(getattr(getattr(daemon, "config", None), "gamepad_caminho", None))


def nomear_o_restart(daemon: Any, motivo: str) -> str | None:
    """O restart diz quem o pediu, e devolve o caminho do dono.

    Todo restart do pad do P1 passa por aqui antes do start: o diário ganha
    `p1_reerguido motivo=<quem>`, e é a resposta que faltou em 27/09
    («nenhum evento diz quem pediu», L2 do FICTICIO03).
    """
    caminho = caminho_da_sessao(daemon)
    logger.info("p1_reerguido", motivo=motivo, caminho=caminho)
    return caminho


def reerguer_o_p1(daemon: Any, *, motivo: str, flavor: str | None = None) -> str:
    """Recria o pad do P1 no modo da sessão e devolve o desfecho `EMU_*`.

    O dono dos restarts de manutenção: `origin="profile"` (não é gesto dela,
    ORIGEM-QUE-MENTE-01), a máscara da sessão quando `flavor` é ``None``, e o
    caminho do dono (:func:`caminho_da_sessao`), que não é escolha e não vai
    para o arquivo dela.
    """
    return start_gamepad_emulation_desfecho(
        daemon,
        flavor,
        origin="profile",
        caminho=nomear_o_restart(daemon, motivo),
    )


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
    virar gesto dela, e foi assim que nasceu o "Jogador 3" fantasma (pedido sem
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
) -> str:
    """Cria o gamepad virtual com a máscara `flavor` e DIZ o que aconteceu.

    `caminho_e_escolha=False` (O-MODO-XBOX-NAO-E-QUEDA-02, 28/09/2026): o
    `caminho` veio do dono da sessão (:func:`caminho_da_sessao`) e não de uma
    escolha, então vale para o pad e para o slot e nunca chega ao arquivo dela,
    nem com `origin="manual"` (o gesto do cartão escolhe máscara, não modo).

    MODO-DE-CONEXAO-01 (13/09/2026): `caminho` é o MODO de conexão
    (`virtual_pad.CAMINHO_DUALSENSE` · `CAMINHO_XBOX`), e ele NÃO é a máscara.
    ``None`` = o chamador não opina, e vale a ESCOLHA DELA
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
    gate R-04 o reconhece como gesto dela.

    NOTA DATADA — 09/08/2026 (ESCONDER-EM-VEZ-DE-SAIR-01). Aqui havia a trava da
    JOGO-01: *"com a exceção de Steam Input ATIVA, todo apply AUTOMÁTICO é
    recusado — nos appids da allowlist o dispositivo do jogo é o físico, e o
    autoswitch recriaria o vpad que a suspensão acabou de retirar"*. Ela existia
    para PROTEGER a suspensão, e a suspensão saiu do caminho da marca: no jogo
    marcado o dispositivo do jogo passou a ser o vpad. Recusar o apply do perfil
    ali seria recusar justamente o dispositivo que a marca promete entregar. O
    ramo que encerra uma suspensão HERDADA continua abaixo, agora guardado pelo
    flag da suspensão e não pela exceção: ele existe para o daemon que subiu
    ANTES desta cura e está com uma suspensão de pé agora. Deixou de ser só o
    gesto dela — QUALQUER apply passa a encerrá-la, e tem de ser assim, porque
    do contrário a suspensão herdada sobreviveria até ela lembrar de clicar no
    botão. Por isso a origem foi para dentro do log.
    """
    from hefesto_dualsense4unix.daemon.subsystems.coop import (
        numero_do_nome_do_primario,
    )
    from hefesto_dualsense4unix.daemon.subsystems.external_mask import mascara_efetiva
    from hefesto_dualsense4unix.integrations.uinput_gamepad import normalize_flavor
    from hefesto_dualsense4unix.integrations.virtual_pad import (
        caminho_do_vpad,
        caminho_resolvido,
        make_virtual_pad,
        motivo_da_degradacao,
        normalizar_caminho,
        o_aparelho_mudou,
        quer_uhid,
    )

    key = normalize_flavor(
        flavor if flavor is not None else getattr(daemon.config, "gamepad_flavor", None)
    )
    # MÁSCARA-POR-JOGADOR-01 (29/08/2026) — SÃO DUAS MÁSCARAS, e confundi-las
    # destrói dado dela. `key` é a máscara do JOGO/da SESSÃO: é ela que vai para
    # `config.gamepad_flavor` e para o `save_gamepad_emulation` lá embaixo.
    # `mascara_do_p1` é o que o vpad do P1 VESTE — a escolha do aparelho quando
    # existe, herdando `key` quando não. Carimbar a escolha de um aparelho como
    # se fosse a máscara da sessão apagaria a escolha dela do disco e ainda
    # contaminaria todo secundário (o co-op herda `config.gamepad_flavor` em
    # `_flavor()`), que é o defeito de 22/08 do Ficticio07 pelo avesso.
    identity = primary_identity(daemon)
    mascara_do_p1 = mascara_efetiva(identity, key)
    # MODO-DE-CONEXAO-01 (13/09/2026) — O TERCEIRO TERMO, E ELE NÃO É MÁSCARA.
    # O caminho pedido é o do chamador; sem ele, o que ela já escolheu. O canal
    # (`uhid` ou `uinput`) sai do PAR caminho + máscara efetiva
    # (`virtual_pad.quer_uhid`), num dono só para o P1 e os secundários.
    caminho_pedido = normalizar_caminho(caminho) or _caminho_a_herdar(daemon)
    uhid_pedido = quer_uhid(caminho_pedido, mascara_do_p1)

    if steam_input_vpad_suspenso(daemon):
        # Alguém pediu o vpad sobre uma suspensão herdada: ele volta AGORA e a
        # suspensão morre aqui (senão a saída da exceção tentaria devolver um
        # vpad que já está de pé).
        #
        # A ORIGEM vai no log, não a palavra "gesto_manual" (que era o que
        # estava escrito aqui até 09/08, quando só o gesto dela chegava neste
        # ramo). Agora o apply automático do perfil também chega — a trava que
        # o recusava morreu com a inversão —, e carimbar "gesto_manual" num
        # apply de autoswitch seria o journal contando quem fez a coisa errado,
        # justamente no registro que se lê para descobrir por que o vpad voltou.
        logger.info("steam_input_vpad_retomado", motivo="apply", origem=origin)
        daemon._steam_input_vpad_suspenso = False  # type: ignore[attr-defined]
        daemon._steam_input_flavor_suspenso = None  # type: ignore[attr-defined]
        # CONTAGEM-E-COOP-01: a SEGUNDA saída da suspensão. O aviso do co-op
        # derrubado tem de morrer aqui também — senão a janela seguiria
        # avisando depois de ela mesma religar a emulação na mão.
        coop_derrubado_antes = steam_input_coop_derrubados(daemon)
        daemon._steam_input_coop_derrubados = 0  # type: ignore[attr-defined]
        # AVISO-FALSO-DO-COOP-01: ver a saída irmã em
        # `resume_vpads_after_steam_input` — a lista morre com o número.
        daemon._steam_input_coop_caidos = ()  # type: ignore[attr-defined]
        if coop_derrubado_antes:
            logger.info(
                "steam_input_coop_aviso_encerrado",
                secundarios_derrubados=coop_derrubado_antes,
                motivo="apply",
                origem=origin,
            )

    existing = daemon._gamepad_device
    if existing is not None:
        # A comparação é contra `mascara_do_p1`, NUNCA contra `key`: o vpad
        # nasceu vestindo a máscara efetiva, e comparar com a do jogo faria um
        # P1 com máscara própria divergir a cada apply — teardown+respawn em
        # TODO Aplicar, que é exatamente a recriação que a R-04 mediu como
        # "abri o jogo e o controle morreu no meio da partida". Sem esta linha
        # a corrente ligada vira churn de vpad; é o coração do risco.
        #
        # E O CANAL ENTRA NA COMPARAÇÃO — MODO-DE-CONEXAO-01, 13/09/2026. Só a
        # máscara decidia o `ja_estava`, e o chip «Xbox» com o cartão do P1 em
        # DualSense caía aqui: a máscara efetiva não muda, a função voltava
        # ANTES de gravar nada, o piloto escrevia «aplicado» e o jogo seguia
        # recebendo o mesmo aparelho. O canal é comparado, e não o nome do
        # caminho: com máscara Xbox 360 os dois caminhos dão o mesmo vpad, e
        # recriá-lo seria arrancar o controle do jogo por nada.
        # A promoção uinput→uhid (VPAD-02) só vale para quem PEDE o uhid: o
        # uinput do caminho Xbox não é degradação, é a escolha dela.
        # E O APARELHO (o juiz pelo aparelho, NO-MODO-XBOX, 28/09): o mesmo
        # `virtual_pad.o_aparelho_mudou` do juiz do co-op, ou o P1 entra em laço.
        mesmo_canal = (
            quer_uhid(caminho_do_vpad(existing), mascara_do_p1) == uhid_pedido
            and not o_aparelho_mudou(existing, caminho_pedido, mascara_do_p1)
        )
        if (
            getattr(existing, "flavor", None) == mascara_do_p1
            and mesmo_canal
            and not (
                uhid_pedido
                and _deve_promover_backend(daemon, existing, mascara_do_p1, origin)
            )
        ):
            # `caminho_pedido`, e não `caminho`: o da sessão é o que o perfil
            # opinou OU, sem opinião, a escolha dela — e ``None`` quando não há
            # nem uma nem outra, o que LIMPA o slot (O-CAMINHO-NAO-VAZA-01).
            _guardar_o_caminho(
                daemon,
                caminho if caminho_e_escolha else None,
                origin=origin,
                da_sessao=caminho_pedido,
            )
            # A-MASCARA-SEGUE-O-ESTADO-01 (25/09/2026): o boneco do P1 já veste
            # a máscara certa (o cartão dele venceu), mas a da SESSÃO é a que os
            # secundários sem cartão herdam. Sem esta linha ela ficava com a
            # sobra do jogo anterior, e o P2 seguia em Xbox atrás de um P1 certo.
            daemon.config.gamepad_flavor = key
            return EMU_JA_ESTAVA
        # R-04: daqui para baixo o vpad VIVO seria destruído e recriado. Com o
        # jogo segurando a autoridade de exibição isso arranca o controle da
        # mão dela no meio da partida — e é o desfecho que a queixa "abro o
        # jogo e a config nunca é respeitada" descreve pelo avesso. Vpad já
        # MORTO (uhid derrubado por UHID_STOP) não entra: não há o que perder,
        # e recriar é a única chance de o jogo ter controle.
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
            # A emulação SEGUE ativa (com a máscara ANTERIOR) — por isso o bool
            # da fachada continua True: ele diz "ativo ao final", não "aplicou
            # o pedido". VERDADE-01: aqui o desfecho é nomeado, e é por ele que
            # `apply_profile_mode` para de repetir um pedido já recusado.
            return EMU_BLOQUEADO_POR_JOGO
        # Flavor mudou — ou mesma máscara com backend degradado e uhid de
        # volta (VPAD-02): recria sem repersistir/regrab intermediário.
        stop_gamepad_emulation(daemon, persist=False, release_grab=False)

    # Mútua exclusão: o controle vai pro jogo, não pro cursor.
    # HARM-06: `persist=False` — a preferência de mouse da usuária sobrevive ao
    # modo jogo. Gravar "off" aqui fazia o round-trip desktop->gamepad->desktop
    # apagá-la e o controle voltava do jogo sem função nenhuma.
    if getattr(daemon, "_mouse_device", None) is not None:
        from hefesto_dualsense4unix.daemon.subsystems.mouse import stop_mouse_emulation

        stop_mouse_emulation(daemon, persist=False)

    # FEAT-VPAD-FF-PASSTHROUGH-01: o rumble que o JOGO pedir no vpad volta
    # para os motores do controle físico primário.
    # SPRINT-UHID-VPAD-01 + VPAD-03/BT-01: a factory prefere o backend uhid
    # (DualSense com hidraw de verdade = vibração in-game na máscara DualSense)
    # e cai no uinput sozinha quando o uhid não sobe. O blueprint é o canônico
    # embutido: o vpad nasce uhid Edge JÁ NO BOOT, mesmo com o
    # `_safe_start("gamepad")` rodando antes do `controller.connect()` e mesmo
    # sem controle nenhum conectado. `allow_uhid` veta o uhid no backend fake
    # (VPAD-08 — o smoke não pode plantar um Edge real no kernel).
    # REPLICA-03: além do rumble, o output completo do jogo (gatilhos
    # adaptativos, lightbar, player-LEDs) volta ao físico do P1 pelos sinks
    # de replicação; o de fim-de-sessão devolve perfil/paleta no UHID_CLOSE.
    # GYRO-01: o 0x05 do físico primário calibra o motion espelhado no vpad
    # (None → canônico; ver `read_primary_calibration`).
    device: VirtualPad | None = make_virtual_pad(
        key,
        # MÁSCARA-POR-JOGADOR-01: o MAC do P1. A factory resolve
        # `mascara_efetiva(identity, key)` — o mesmo valor de `mascara_do_p1`
        # acima, e por isso a idempotência fecha.
        identity=identity,
        rumble_sink=make_primary_rumble_sink(daemon),
        # A-MESMA-LINGUA-01 (07/09/2026): o número que vai DENTRO do nome do
        # vpad é o da CARTA, perguntado ao dono da fila. Estava cravado em 1, e
        # na bancada dela o primário era o SEGUNDO da fila — o nó nascia
        # `Hefesto P1` para um controle que a interface inteira chama de 2.
        # Sem mesa de quem perguntar (boot antes do connect, primário sem MAC)
        # a resposta é 1, o valor de sempre — e é justamente aí que o MAC do
        # vpad ainda deriva do número, então ele não se move. Ver
        # `coop.numero_do_nome_do_primario`.
        player=numero_do_nome_do_primario(daemon),
        allow_uhid=controller_allows_uhid(daemon),
        calibration_0x05=read_primary_calibration(daemon),
        # MODO-DE-CONEXAO-01: o caminho decide o canal junto com a máscara.
        caminho=caminho_pedido,
        **make_primary_replica_sinks(daemon),
    )
    if device is None:
        logger.warning("gamepad_emulation_start_failed", flavor=key)
        # DEDUP-04 (achado HIGH da revisão adversarial da Fase 2): a falha
        # TOTAL do start também é uma transição de estado. Sem regravar aqui,
        # um `default.env` rançoso da sessão anterior (com IGNORE) sobrevive a
        # um daemon que morreu SUJO (SIGKILL/OOM) e voltou sem conseguir subir
        # vpad nenhum (ex.: /dev/uhid E /dev/uinput sem ACL — classe já vista
        # nesta máquina pela ordem das regras udev >=73): daemon VIVO passa no
        # gate do wrapper, o IGNORE esconde o físico e não existe vpad = ZERO
        # controles NO LAUNCH. O `_snapshot` com `_gamepad_device=None` compõe
        # o arquivo seguro (só o preload de shaders).
        _materialize_launch_env(daemon)
        return EMU_FALHOU

    daemon._gamepad_device = device
    # A pergunta é ao VPAD, pela máscara que ele veste e pelo caminho em que
    # nasceu, e mora em `motivo_da_degradacao`: perguntar pela máscara do jogo
    # acusaria degradação num P1 marcado como xbox numa sessão dualsense, e o
    # caminho Xbox em uinput é a escolha dela (MODO-DE-CONEXAO-01).
    motivo_da_queda = motivo_da_degradacao(device)
    if motivo_da_queda is not None:
        # VPAD-05 — fallback NUNCA silencioso: além do motivo que a factory já
        # logou, o degrau vira contador no store (doctor) e o `state_full` expõe
        # `gamepad_emulation.degraded`/`degraded_motivo` para a GUI. getattr
        # defensivo: daemons dublados em teste não têm store.
        store = getattr(daemon, "store", None)
        if store is not None:
            with contextlib.suppress(Exception):
                store.bump("gamepad.uhid.fallback")
        # BT-03: a degradação do P1 é uma transição anunciada (log + bus).
        notify_vpad_degradado(daemon, player=1, motivo=motivo_da_queda)
    # GYRO-01: com o vpad uhid de pé, o gyro/accel/touchpad do físico passa a
    # fluir pelo espelho de report (thread própria; no fallback uinput é no-op).
    start_motion_reader(daemon, device)
    daemon.config.gamepad_emulation_enabled = True
    daemon.config.gamepad_flavor = key
    # MODO-DE-CONEXAO-01: o caminho, e não a máscara do chip. `key` segue sendo a
    # máscara da sessão — o chip de modo não a manda mais.
    _guardar_o_caminho(
        daemon,
        caminho if caminho_e_escolha else None,
        origin=origin,
        da_sessao=caminho_pedido,
    )
    _set_controller_grab(daemon, True)
    # R-07 (auditoria 23/07): SÓ gesto manual persiste a preferência em disco.
    # A regra já estava escrita em dois lugares deste mesmo módulo/eixo —
    # HARM-06 no mouse ("a preferência da usuária sobrevive ao modo jogo") e
    # FEAT-COOP-DEFAULT-ON-01 no co-op ("perfil ligando/desligando não pode
    # virar opt-out da usuária") — mas o gamepad gravava sem olhar o `origin`.
    # Efeito medido: ela escolhia Xbox, abria o Ficticio07 (cujo perfil pede
    # dualsense) e a flag em disco virava `dualsense`; a escolha dela sumia sem
    # ela ter tocado em nada, e voltava assim no boot seguinte.
    #
    # MASCARA-PERSISTE-01 (22/08/2026) — NOTA DATADA, e ela NÃO muda esta
    # linha: no eixo da MÁSCARA a decisão dela passou a ser *"a máscara deveria
    # ficar independente do jogo, até que eu mude na interface novamente"*, e
    # quem grava a máscara de um perfil é `Daemon._gravar_mascara_do_perfil`,
    # uma camada acima. É lá porque só lá se sabe que um PERFIL pediu: aqui
    # `origin="profile"` cobre também o restore do boot, o hotplug e o
    # subsystem subindo — nenhum deles é gesto de ninguém. O que esta guarda
    # segue protegendo, inteiro, é o eixo do LIGA/DESLIGA (AUTO-01.1): perfil
    # nenhum cria ou apaga o flag, então o opt-out dela é permanente.
    if origin == "manual":
        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.utils.session import (
                load_gamepad_preference,
                save_gamepad_emulation,
            )

            # **O GESTO QUE NÃO FALA DE MÁSCARA NÃO ESCREVE MÁSCARA** —
            # MASCARA-CONTAGIO-01, 21/09/2026, ponto 2.
            #
            # Esta linha gravava `key`, e `key` cai em `config.gamepad_flavor`
            # quando o gesto vem SEM `flavor` (`:2354`). Desde MODO-DE-CONEXAO-01
            # (13/09) **os chips de modo da aba Jogar vêm todos sem flavor** —
            # eles mudam o CAMINHO —, e o `mode_transition` só põe a chave
            # quando ela existe (`app/actions/mode_transition.py:115`). Efeito
            # medido na máquina dela: o gesto com que ela diz «Sony DualSense»
            # re-carimbava o `xbox` que já estava em memória, no disco, a cada
            # clique. **O latch se realimentava pelo gesto que existia para
            # desfazê-lo.**
            #
            # Quem escreve máscara agora é quem TROUXE máscara: a CLI
            # (`cli/cmd_gamepad.py:76`, quando ela digita `--flavor`) e qualquer
            # chamador futuro que passe o campo. Medido em 21/09: nenhuma tela
            # do produto manda `flavor` neste método — o chip do CARTÃO usa
            # `gamepad.mask.set`, que grava no registro por aparelho.
            #
            # **O EIXO DO LIGA/DESLIGA CONTINUA INTEIRO** (AUTO-01.1): sem
            # `flavor`, reescrevemos o `True` com a máscara que JÁ ESTÁ NO
            # DISCO. Omitir a escrita apagaria a preferência de ligado que a
            # R-07 existe para proteger; escrever `key` inventaria opinião.
            if flavor is not None:
                save_gamepad_emulation(True, key)
            else:
                _preferencia, gravada = load_gamepad_preference()
                save_gamepad_emulation(True, gravada)
    # DEDUP-04: gatilho "transição de backend/máscara" da materialização — o
    # wrapper hefesto-launch decide as envs pelo que fica gravado aqui.
    _materialize_launch_env(daemon)
    # As DUAS máscaras no journal: `flavor` é a da sessão (a que ficou gravada)
    # e `mascara_do_p1` é a que o vpad vestiu. Quando divergem, o motivo é a
    # escolha deste aparelho — e quem lê o log depois precisa ver as duas para
    # não caçar um defeito que é a decisão dela funcionando.
    logger.info(
        "gamepad_emulation_started",
        flavor=key,
        mascara_do_p1=mascara_do_p1,
        caminho=caminho_resolvido(caminho_pedido, mascara_do_p1),
        identity=identity,
    )
    return EMU_APLICADO


def reconciliar_as_mascaras(daemon: Any) -> str | None:
    """Todo boneco veste a máscara efetiva de AGORA: o P1 e os secundários.

    A-MASCARA-SEGUE-O-ESTADO-01 (25/09/2026). Medido na máquina dela depois do
    boot: o Future Knight (único perfil com máscara global, `xbox`) entrou às
    00h00m44 e o boneco do P1 nasceu Xbox. O FICTICIO03 abriu às 00h05m31 com os
    quatro cartões em `dualsense`, e o boneco seguiu Xbox até ela desistir, sem
    giroscópio e sem acelerômetro. Quem decidia o boneco do P1 era só o evento
    que PEDIA máscara, comparando a global do perfil; os cartões chegam depois
    do modo, e ninguém voltava a olhar. Os secundários já tinham o juiz
    (`vpad_ficou_para_tras`, no `coop.sync`); o P1 não.

    Aqui é o juiz dos quatro, chamado pelo laço do daemon no compasso do
    co-op: vale para todo perfil, todo gesto, todo modo e transporte, e para
    de um a quatro jogadores, porque pergunta ao estado e não ao evento. A
    única espera é a R-04: com o jogo na autoridade ninguém é recriado na mão
    dela, e o tique seguinte a ele sair converge sozinho.

    A-TRAVA-DO-JOGO-ABERTO-TEM-UM-DONO-01 (01/10/2026): a espera pergunta ao
    dono (:func:`_recriacao_bloqueada_por_jogo`, `origin="reconciliacao"`), e
    SÓ quando há boneco para trás. Lendo o sinal antes, como até aqui, o dono
    diria a espera em toda partida sem nada a recriar, e o contador subiria a
    cada tique (~2 s).

    Devolve o desfecho quando refez o boneco do P1, ou ``None``.
    """
    from hefesto_dualsense4unix.daemon.subsystems.external_mask import (
        mascara_efetiva,
        vpad_ficou_para_tras,
    )

    cfg = getattr(daemon, "config", None)
    if not getattr(cfg, "gamepad_emulation_enabled", False):
        return None
    if getattr(daemon, "_native_mode", False) or steam_input_vpad_suspenso(daemon):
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
    daemon: DaemonProtocol, *, persist: bool = True, release_grab: bool = True
) -> None:
    """Para e descarta o gamepad virtual. Idempotente.

    `persist=False` e `release_grab=False` são usados na troca de flavor (a
    recriação imediata reaplica ambos).

    HARM-16: zerar os motores é CONSEQUÊNCIA de parar o vpad, e por isso mora
    aqui. Era responsabilidade de cada caller lembrar, e um esqueceu: o
    `set_mouse_emulation(True)` derruba o gamepad pela exclusão mútua e o
    controle ficava vibrando para sempre (em passthrough o reassert do poll loop
    é no-op — ver `zero_motors_on_mode_exit`). Com o zero aqui, um caller novo
    não tem como esquecer. Vale também para a troca de flavor e o shutdown: o
    dono do FF (o jogo, via vpad) some nos dois, e o motor não pode ficar ligado
    no vácuo — quem tem rumble FIXO pela aba Rumble não é afetado (no-op).
    """
    # GYRO-01: o reader morre ANTES do vpad — ele escreve no /dev/uhid do
    # device e pararia num fd fechado/reciclado se a ordem invertesse.
    stop_motion_reader(daemon)
    tinha_device = daemon._gamepad_device is not None
    if tinha_device:
        with contextlib.suppress(Exception):
            daemon._gamepad_device.stop()
        daemon._gamepad_device = None
    # Sem device (ex.: falha no start) o resto ainda roda: config/flag/grab
    # coerentes valem em qualquer caso.
    daemon.config.gamepad_emulation_enabled = False
    if release_grab:
        _set_controller_grab(daemon, False)
        # O cursor do toque (NO-MODO-XBOX, 28/09) sai com o controle virtual; a
        # troca de máscara (`release_grab=False`) o mantém, porque volta já.
        soltar_o_cursor_do_toque(daemon)
    if persist:
        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.utils.session import save_gamepad_emulation

            save_gamepad_emulation(False)
    from hefesto_dualsense4unix.daemon.subsystems.rumble import zero_motors_on_mode_exit

    zero_motors_on_mode_exit(daemon)
    # DEDUP-04: sem vpad o wrapper não pode mais anunciar IGNORE — regrava as
    # envs de launch com o estado real (o `persist=False` da troca de flavor
    # regrava de novo no start seguinte; escrever 2x é barato e idempotente).
    _materialize_launch_env(daemon)
    if tinha_device:
        logger.info("gamepad_emulation_stopped")
    # AVISO-DE-MODO-01. A guarda é `release_grab`, e NÃO `persist` — foi
    # conferido nos cinco chamadores, porque errar aqui faz a barra piscar âmbar
    # num modo em que ela nunca esteve:
    #
    # - `persist` significa "a PREFERÊNCIA dela mudou" (R-07:
    #   `persist=(origin == "manual")`), não "o vpad vai voltar já". O release
    #   do Modo Nativo desliga a emulação com `origin="profile"`, ou seja
    #   `persist=False` — e é justamente a troca que tem de piscar BRANCO;
    # - `release_grab=False` é o carimbo dos TRÊS chamadores que recriam o vpad
    #   no instante seguinte (troca de máscara em `start_gamepad_emulation_
    #   desfecho`, promoção uinput→uhid em `upgrade_primary_vpad_to_uhid` e a
    #   suspensão por Steam Input): soltar o grab no meio devolveria o físico ao
    #   jogo, e por isso nenhum deles solta. É o sinal exato de "isto não é uma
    #   parada, é um passo".
    #
    # O shutdown (`connection.py`) fica de fora pelo `_daemon_parando`: ali o
    # vpad cai porque o produto está saindo, não porque o modo mudou.
    if release_grab and not _daemon_parando(daemon):
        _avisar_troca_de_modo(daemon)


def _avisar_troca_de_modo(daemon: DaemonProtocol) -> None:
    """Dispara o aviso de modo na lightbar. AVISO-DE-MODO-01 (19/08/2026).

    Fina de propósito: a decisão inteira (qual é o modo, qual é a cor, se
    mudou, e a piscada numa thread) mora em
    `daemon/subsystems/hotkey.avisar_troca_de_modo`. Aqui fica só o GATILHO,
    porque é este arquivo que tem o ponto por onde toda troca passa.

    **Os dois pontos, e por que são estes dois.** Ela troca de modo por quatro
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


# F1-REMAPEAR (13/09/2026): o import da troca de botões mora AQUI, e não no
# topo, de propósito. No topo ele empurrava as funções que o mapa de canais
# (`docs/data/mapa-controles.csv`, que não é desta sprint) cita por número de
# linha. O nome só é lido quando o tique roda, então a posição não muda nada.
from hefesto_dualsense4unix.core.remapeamento_de_botao import (  # noqa: E402
    GATILHOS as GATILHOS_DO_JOGO,
)
from hefesto_dualsense4unix.core.remapeamento_de_botao import (  # noqa: E402
    ativo as remapeamento_ativo,
)
from hefesto_dualsense4unix.core.remapeamento_de_botao import (  # noqa: E402
    traduzir as traduzir_remapeamento,
)
from hefesto_dualsense4unix.core.roteador_de_movimento import (  # noqa: E402
    ativo as roteador_ativo,
)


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
    """O giroscópio do físico vira deslocamento no que o jogo já lê.

    NUNCA LEVANTA, e não é zelo: quem chama é o tique que leva o controle ao
    jogo. Uma exceção aqui cairia no `except` do `dispatch_gamepad`, que
    registra um warning e **pula o forward inteiro** — os sticks, os botões e
    os gatilhos dela morreriam no jogo por causa de uma mira. Em qualquer
    tropeço, os quatro eixos voltam como entraram.

    **A ORDEM DAS LINHAS É A ENTREGA, e ela foi corrigida pelo advogado do
    diabo antes de a primeira linha entrar (§9 da sprint).** O acumulador de
    ângulo DRENA antes dos portões, não depois: os três portões abaixo
    retornam cedo, e um `consume_angulo()` atrás deles deixaria o ângulo
    crescer enquanto o gatilho estivesse solto. Medido no papel: um arranjo de
    mouse com gatilho, solto por dez segundos com o controle na mão, despejaria
    o percurso inteiro no primeiro tique em que ela apertasse — uma virada de
    câmera de milhares de pixels num quadro. Drenando antes, o que o portão
    barra é DESCARTADO, que é o comportamento que a mão dela espera.

    **O `uniq` É PARÂMETRO, E ESSA É A ENTREGA DE 21/09/2026 (tarde).** A
    primeira redação perguntava `primary_identity(daemon)` aqui dentro, e com
    isso a mira valia **só no controle 1**: os jogadores 2 a 4 passam por
    `coop.CoopManager.forward_all`, que tem laço próprio. Eu declarei isso como
    dívida e ela recusou, com todas as letras: *"cara nenhuma solução pode ser
    feita só pro p1"*.

    Ela está certa, e a razão é o que o produto É: um roteador de adaptação
    para quem adapta o controle à própria deficiência. Uma feature de
    acessibilidade que só alcança o P1 obriga a pessoa a ser o P1 — e quem
    escolhe a ordem da mesa é o jogo, não ela. **Trave a classe, não a
    instância** (ordem dela, 16/09).

    Recebendo o `uniq`, os dois laços chamam ESTA função, e cada controle lê o
    próprio giroscópio, o próprio interruptor de sensor e o próprio gatilho.

    OS TRÊS PORTÕES, nesta ordem, e cada um evita um defeito conhecido:

    1. **O gatilho**, perguntado na LÍNGUA DO LEITOR. `arranjo.gatilho` guarda
       o id da TELA (`l2`), e `botoes` fala o vocabulário do leitor evdev
       (`l2_btn`) — `GATILHOS` é o dicionário que já existe para essa exata
       tradução, e sem ele a mira com gatilho nunca dispararia. E a pergunta é
       feita aos botões ORIGINAIS, não aos que o remapeamento faz o jogo ver:
       perguntar aos traduzidos ligaria a mira pelo botão errado no dia em que
       ela trocasse dois botões de lugar.
    2. **O sensor desligado por ELA.** `virtual_motion.REGISTRO` é o dono do
       estado vivo dos sensores por peça de plástico. Se ela desligou o
       giroscópio daquele controle, o roteador não tem o que rotear — ignorar o
       registro faria o interruptor dela mentir, que é o defeito que o
       `sensor.set` existe para não cometer.
    3. **A fonte.** Sem identidade do primário (`primary_identity` devolve
       `None` no boot, no `--fake` e no fallback por path) ou sem reader de
       motion, não há movimento: os eixos voltam intactos.

    **NA NAVEGAÇÃO TODO DESTINO É O CURSOR** — A-MIRA-NA-NAVEGACAO-01,
    24/09/2026 (`D-2409-NA-NAVEGACAO-O-GIRO-VIRA-CURSOR`). ``na_navegacao`` é
    o `mouse.mover_o_cursor_pelo_giro` chamando: ali não há controle virtual,
    e os analógicos são o cursor e a roda do próprio mouse. O arranjo da peça
    e o da mesa passam pelo `roteador.para_o_cursor`, e o resto é ESTE motor,
    na ordem de sempre — a drenagem antes dos portões, o gatilho, o sensor
    dela, a zona morta medida na velocidade.

    **E O ÂNGULO DE UM SILÊNCIO NÃO É MOVIMENTO** (`roteador.angulo_do_tique`):
    a primeira drenagem depois de meio segundo sem drenar é o acumulado de
    quando ninguém drenava, e sai como nada. Vale para o cursor, que só a
    Navegação alcança: o esquema lê o «mouse» do perfil como o analógico direito.
    """
    try:
        if not uniq:
            # SEM IDENTIDADE NÃO HÁ O QUE DRENAR: o acumulador vive no reader,
            # e o reader se acha pelo uniq. É o único caminho em que o ângulo
            # segue crescendo — e ele tem teto próprio
            # (`MotionSensorReader._TETO_DO_ANGULO_GRAUS`), que é exatamente o
            # campo que existe para o consumidor que não drena.
            return lx, ly, rx, ry
        # `getattr` e não o atributo direto: `_garantir_sensor_hub` mora no
        # daemon concreto, não no `DaemonProtocol` — e um daemon de teste sem
        # ele tem de degradar para "sem mira", nunca derrubar o forward.
        garantir = getattr(daemon, "_garantir_sensor_hub", None)
        if garantir is None:
            return lx, ly, rx, ry
        hub = garantir()
        from hefesto_dualsense4unix.core import roteador_de_movimento as roteador

        # A PEÇA DECIDE — A-MIRA-POR-MOVIMENTO-NA-TELA-01: o chip «Mira Virtual»
        # de cada controle, por cima da mira do perfil. `None` = esta não mira.
        store = getattr(daemon, "store", None)
        peca = roteador.da_peca(store, uniq, arranjo)
        if na_navegacao:
            # A NAVEGAÇÃO: o mesmo arranjo, com o cursor por destino — ver o
            # docstring. Antes da drenagem, porque é o destino que a pede.
            arranjo = roteador.para_o_cursor(arranjo)
            peca = roteador.para_o_cursor(peca) if peca is not None else None
        # A DRENAGEM, ANTES DE TUDO — inclusive do portão da peça. Ver o
        # parágrafo do docstring: a peça de chip apagado numa mesa de cursor
        # DESCARTA o ângulo, em vez de guardá-lo para um salto.
        quer_angulo = arranjo.quer_angulo or (peca is not None and peca.quer_angulo)
        angulo = hub.angulo_do_movimento(uniq) if quer_angulo else None
        if angulo is not None:
            angulo = roteador.angulo_do_tique(store, uniq, angulo, time.monotonic())
        if peca is None:
            return lx, ly, rx, ry
        arranjo = peca

        gatilho = arranjo.gatilho
        if gatilho is not None and GATILHOS_DO_JOGO.get(gatilho, gatilho) not in botoes:
            return lx, ly, rx, ry
        from hefesto_dualsense4unix.core.virtual_motion import REGISTRO

        sensores = REGISTRO.estado(uniq)
        # A INCLINAÇÃO (NO-MODO-XBOX-TUDO-FUNCIONA-01, 28/09): o acelerômetro no
        # analógico, depois do mesmo gatilho e com o mesmo interruptor dela.
        if arranjo.inclina and sensores.acelerometro and not na_navegacao:
            lx, ly, rx, ry = _a_inclinacao(hub, store, arranjo, uniq, lx, ly, rx, ry)
        if not arranjo.ligado or not sensores.giroscopio:
            return lx, ly, rx, ry

        velocidade = hub.velocidade_do_movimento(uniq)
        if velocidade is None:
            return lx, ly, rx, ry

        if arranjo.quer_angulo:
            # O destino «mouse» quer o ÂNGULO percorrido, e a zona morta se
            # mede na VELOCIDADE: um controle parado com deriva percorre ângulo
            # de verdade, e é esse ângulo que faz o cursor passear sozinho.
            if angulo is None:
                return lx, ly, rx, ry
            if roteador.deflexao(velocidade, arranjo) == (0, 0):
                return lx, ly, rx, ry
            mouse = getattr(daemon, "_mouse_device", None)
            if mouse is not None:
                dx, dy = roteador.pixels(angulo, arranjo)
                mouse.emit_gyro_move(dx, dy)
            return lx, ly, rx, ry

        dh, dv = roteador.deflexao(velocidade, arranjo)
        if dh == 0 and dv == 0:
            return lx, ly, rx, ry
        if arranjo.destino == roteador.DESTINO_ANALOGICO_ESQUERDO:
            lx, ly = roteador.misturar(lx, ly, dh, dv)
        else:
            rx, ry = roteador.misturar(rx, ry, dh, dv)
        return lx, ly, rx, ry
    except Exception as exc:
        logger.warning("roteador_de_movimento_falhou", err=str(exc))
        return lx, ly, rx, ry


def dispatch_gamepad(
    daemon: DaemonProtocol, state: Any, buttons_pressed: frozenset[str]
) -> None:
    """Repassa o estado do controle ao gamepad virtual.

    Chamado pelo poll loop a cada tick quando _gamepad_device != None.
    Não relança exceções — falhas viram warning.

    R-04/R-06: a reconciliação de launch roda ANTES do forward e o `device` é
    lido DEPOIS dela de propósito — o arming pode ter recriado o vpad (troca de
    máscara pedida pelo perfil do jogo, ainda sem janela e portanto sem o gate
    destrutivo), e despachar no objeto antigo escreveria num fd já fechado.
    """
    _reconciliar_launch(daemon)
    # AVISO-DE-MODO-01: ANTES do `return` do device ausente, e sem throttle. O
    # custo por tique é uma comparação de string; o que ele compra é a barra
    # dizendo o modo com a latência de um tique, e não de um segundo.
    _avisar_troca_de_modo(daemon)
    device = daemon._gamepad_device
    if device is None:
        return
    # O-BOTAO-CHEGA-AO-JOGO-COMO-ELE-E-01: os botões do JOGO saem do retrato que
    # este tique lê do leitor do primário, junto com a contagem de apertos da
    # MESMA leitura; o aperto que começou e acabou entre dois tiques volta pela
    # contagem (`_apertos_do_primario`, no fim do módulo).
    buttons_pressed, soltos = _apertos_do_primario(daemon, device, buttons_pressed)
    # UDP-TRIGGER-THRESHOLD-01: a deadzone que um mod UDP pediu na porta 6969
    # (`TriggerThreshold`) vale AQUI — na fronteira entre o controle físico e o
    # pad emulado, o mesmo ponto em que o protocolo UDP dos mods a aplica. Corte seco, sem
    # reescala: abaixo do limiar o jogo lê zero, no limiar em diante o valor
    # bruto passa intacto. 0/0 (o padrão) é passagem direta, byte a byte igual
    # ao que era antes. getattr defensivo: daemon/store de teste sem o campo
    # degradam para "sem deadzone" em vez de derrubar o dispatch.
    store = getattr(daemon, "store", None)
    limiar_l, limiar_r = getattr(store, "udp_trigger_thresholds", (0, 0))
    try:
        l2 = state.l2_raw if state.l2_raw >= limiar_l else 0
        r2 = state.r2_raw if state.r2_raw >= limiar_r else 0
        botoes = buttons_pressed
        # O TOQUE (NO-MODO-XBOX-TUDO-FUNCIONA-01, 28/09): as zonas do touchpad
        # apertam botões ANTES da troca e da Mira — são a mão dela, e o L2 da
        # zona liga o «Só enquanto eu segurar» como o L2 do plástico.
        arranjo = roteador_ativo(store)
        uniq = primary_identity(daemon) if arranjo is not None else None
        if arranjo is not None:
            botoes, l2 = aplicar_o_toque(daemon, arranjo, uniq=uniq, botoes=botoes, l2=l2)
        if getattr(daemon, "_cursor_do_toque", None):
            _conferir_o_cursor_do_toque(daemon, store)
        da_mao = botoes
        # F1-REMAPEAR (13/09/2026): a troca botão a botão do perfil entra AQUI,
        # logo antes do `forward_buttons`, e só muda o que o JOGO vê. O PS, os
        # gestos, o atalho e o teclado e o mouse emulados leem o
        # `buttons_pressed` original no laço do daemon. O `if` é a régua de
        # custo: sem troca o jogo recebe o MESMO objeto, sem alocar nada.
        troca = remapeamento_ativo(store)
        if troca:
            botoes, l2, r2 = traduzir_remapeamento(botoes, l2, r2, troca)
        lx, ly = state.raw_lx, state.raw_ly
        rx, ry = state.raw_rx, state.raw_ry
        # MOVIMENTO-EM-QUALQUER-MASCARA-01 (21/09/2026): a mira por movimento
        # entra AQUI, no irmão exato do ponto em que a troca botão a botão
        # entra antes do `forward_buttons` — e pela mesma razão medida: este é
        # o único caminho do controle até o jogo, e tudo o que NÃO é o jogo (o
        # PS, os cinco gestos, o atalho, o teclado e o mouse emulados) lê o
        # `buttons_pressed` ORIGINAL no laço do daemon. Logo a mira muda só o
        # que o jogo vê, e o PS continua sendo a saída de emergência.
        #
        # O `if` é a régua de custo: sem arranjo, o tique paga UM `getattr`.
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
        device.forward_analog(lx=lx, ly=ly, rx=rx, ry=ry, l2=l2, r2=r2)
        if soltos:
            # Primeiro o quadro com o aperto que já soltou, na MÃO e com a troca
            # do perfil; depois o de agora. Só o conjunto de botões sai duas vezes.
            com_soltos = da_mao | soltos
            if troca:
                com_soltos = traduzir_remapeamento(com_soltos, l2, r2, troca)[0]
            device.forward_buttons(com_soltos)
        device.forward_buttons(botoes)
        # FEAT-VPAD-FF-PASSTHROUGH-01: drena o FF (rumble do jogo) do vpad e
        # repassa ao controle físico. getattr defensivo: fakes/devices sem
        # pump_ff degradam sem crash.
        pump = getattr(device, "pump_ff", None)
        if pump is not None:
            pump()
    except Exception as exc:
        logger.warning("gamepad_dispatch_failed", err=str(exc))


# ---------------------------------------------------------------------------
# O TOQUE E A INCLINAÇÃO — NO-MODO-XBOX-TUDO-FUNCIONA-01, 28/09/2026
# ---------------------------------------------------------------------------
#
# A resposta dela de ~16h50: o touchpad move o cursor ou vira botões em zonas, e
# a inclinação vira analógico, por perfil de jogo, um chip por controle. A regra
# é pura e mora em `core/roteador_de_movimento.py`; aqui é o motor, chamado pelos
# dois laços do tique (`dispatch_gamepad` para o P1, `coop.forward_all` para os
# jogadores 2 a 4) com o `uniq` de cada controle. Mora no fim do módulo para as
# citações `arquivo:linha` de cima não andarem.


def _a_inclinacao(
    hub: Any,
    store: Any,
    arranjo: Any,
    uniq: str,
    lx: int,
    ly: int,
    rx: int,
    ry: int,
) -> tuple[int, int, int, int]:
    """O acelerômetro da peça somado ao analógico do arranjo. Nunca levanta.

    O hub que não sabe ler o acelerômetro (o `HUB_AUSENTE`, os dublês) é
    *"sem leitura"*: os eixos saem como entraram.
    """
    from hefesto_dualsense4unix.core import roteador_de_movimento as roteador

    perguntar = getattr(hub, "aceleracao_do_movimento", None)
    acel = perguntar(uniq) if callable(perguntar) else None
    if acel is None:
        return lx, ly, rx, ry
    neutro = roteador.neutro_da_inclinacao(store, uniq, acel, time.monotonic())
    dh, dv = roteador.deflexao_da_inclinacao(acel, neutro, arranjo)
    if dh == 0 and dv == 0:
        return lx, ly, rx, ry
    if arranjo.acelerometro == roteador.DESTINO_ANALOGICO_DIREITO:
        rx, ry = roteador.misturar(rx, ry, dh, dv)
    else:
        lx, ly = roteador.misturar(lx, ly, dh, dv)
    return lx, ly, rx, ry


def _dedos_do_toque(estado: Any) -> list[tuple[int, int, int]]:
    """Os dedos apoiados como `(identidade, x, y)`, do `TouchState` do leitor.

    Os slots do kernel quando o leitor os lê (MULTITOQUE-01); sem eles, o dedo
    do resumo, e só se há toque. Nenhum dedo inventado.
    """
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
) -> tuple[frozenset[str], int]:
    """O touchpad da peça `uniq` vira botões (zonas) ou cursor. Nunca levanta.

    NO-MODO-XBOX-TUDO-FUNCIONA-01 (28/09/2026), a resposta dela de ~16h50: os
    DOIS arranjos, por perfil de jogo, por controle, e ela valida.

    - **Zonas** (`TOQUE_ZONAS`): o dedo apoiado aperta o direcional, o L1 ou o
      L2 (`roteador.botoes_das_zonas`), para quem não os alcança. Os botões
      entram no conjunto da MÃO, antes da troca de botões e da Mira: o L2 da
      zona leva a força cheia ao gatilho e liga o «Só enquanto eu segurar»
      como o L2 do plástico.
    - **Cursor** (`TOQUE_CURSOR`): o dedo move o cursor pelo Hefesto, com a
      sensibilidade do arranjo, e o clique do touchpad é o botão esquerdo. O nó
      do cursor é um só para a mesa (`Daemon._garantir_cursor_do_toque`): duas
      peças no cursor somam, como duas mãos no mesmo mouse.

    Nos dois, o nó do touchpad da peça fica grabado pelo hub enquanto o tique
    perguntar (`SensorHub.toque_da_peca`): o dedo deixa de mover o ponteiro do
    computador pelo libinput, e cada toque tem um dono só. Sem rota, esta
    função devolve o MESMO conjunto e o mesmo L2 — o tique não aloca nada.
    """
    try:
        if not uniq:
            return botoes, l2
        from hefesto_dualsense4unix.core import roteador_de_movimento as roteador

        store = getattr(daemon, "store", None)
        peca = roteador.da_peca(store, uniq, arranjo)
        if peca is None or peca.toque != roteador.TOQUE_CURSOR:
            # A peça que saiu do cursor com o dedo apertado solta o botão.
            _largar_o_clique(daemon, uniq)
        if peca is None or not peca.toca:
            return botoes, l2
        garantir = getattr(daemon, "_garantir_sensor_hub", None)
        if garantir is None:
            return botoes, l2
        perguntar = getattr(garantir(), "toque_da_peca", None)
        leitura = perguntar(uniq) if callable(perguntar) else None
        if leitura is None:
            # O leitor sumiu (o controle caiu): o clique dele não fica preso.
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
            if dx or dy:
                cursor.mover(*roteador.pixels_do_toque(dx, dy, peca))
            cursor.clicar(uniq, bool(clicado))
        return botoes, l2
    except Exception as exc:
        logger.warning("roteador_do_toque_falhou", err=str(exc))
        return botoes, l2


def _largar_o_clique(daemon: Any, uniq: str) -> None:
    """O clique da peça `uniq` sai do botão do cursor, se o nó existe. Nunca levanta.

    Conferência de 28/09: o clique só soltava quando a MESMA peça dizia
    «soltei», e o nó do cursor é um ponteiro do computador — o botão preso
    arrasta tudo o que ela tocar depois, com o mouse de verdade também.
    """
    cursor = getattr(daemon, "_cursor_do_toque", None)
    if not cursor:
        return
    with contextlib.suppress(Exception):
        cursor.clicar(uniq, False)


def _conferir_o_cursor_do_toque(daemon: Any, store: Any) -> None:
    """O nó do cursor só fica de pé enquanto alguma peça o quer. Nunca levanta.

    Chamado pelo tique do P1 enquanto o nó existe: sem peça nenhuma no cursor
    (`roteador.quer_cursor`), ele sai; com dono, o clique de quem parou de dar
    notícia solta (`CursorDoToque.conferir`) — o jogador que saiu do laço no
    meio de um arrasto não volta para dizer «soltei».
    """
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


# ---------------------------------------------------------------------------
# O MICROFONE OBEDECE AO JOGO — A-LUZ-E-O-MUDO-DO-MICROFONE-OBEDECEM-AO-JOGO-01
# (29/09/2026, D-2909-O-MICROFONE-OBEDECE-AO-JOGO, que revoga a recusa)
# ---------------------------------------------------------------------------
#
# Com pad virtual DualSense, a luz e o mudo do microfone que o jogo pede vão
# ao controle DAQUELE jogador, P1 a P4, cabo e rádio. Este aplicador não
# escreve no aparelho: ele publica `MIC_DO_JOGO`, e quem aplica são os donos de
# sempre (a luz, o `luz_do_mic`; o mudo, o `hotkey`). Um segundo escritor da
# luz seria pintado por cima pelo laço dela no tique seguinte.

#: Os controles cujo pedido retido já foi dito no journal neste episódio.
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
    """Leva ao dono o pedido do microfone do jogo. `True` = aplicado.

    - Endereço que não é MAC descarta com log, nunca difunde
      (BROADCAST-PROIBIDO-01), e devolve `None`: descartado não é retido.
    - Sob `display_authority == "daemon"` (evidência positiva de que quem
      escreve é o cliente Steam, sem jogo, NUMA-02) o pedido fica RETIDO, e o
      journal o diz uma vez por episódio: é a regra da barra. O `solta` passa
      sempre.
    - Senão publica `MIC_DO_JOGO` com o `em` (`time.monotonic`, o relógio da
      borda do botão). O `publish` é seguro fora do laço do daemon.
    """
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
    """Os dois ralos do microfone de UM pad virtual; `alvo` diz o controle na hora.

    As chaves casam com os kwargs de `make_virtual_pad`, como as da
    REPLICA-03. O `solta` (a luz `None`) vai a CADA controle que recebeu luz
    na sessão, e não ao alvo do instante: o primário pode ter trocado no meio
    do jogo, e a luz ficou com quem a recebeu (é o que o `_session_end` faz
    com a barra).
    """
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
    """Destrói o cursor do toque da sessão, se houver. Idempotente.

    Chamado quando o controle virtual sai (`stop_gamepad_emulation`) e quando
    nenhuma peça leva mais o toque ao cursor (`_conferir_o_cursor_do_toque`): um ponteiro
    sem dono não fica de pé.
    """
    cursor = getattr(daemon, "_cursor_do_toque", None)
    if cursor is None:
        return
    if cursor is not False:
        with contextlib.suppress(Exception):
            cursor.stop()
    daemon._cursor_do_toque = None



# ---------------------------------------------------------------------------
# O NÚMERO NO DIÁRIO — O-NUMERO-DO-JOGADOR-SE-REORGANIZA-NA-HORA-E-O-JOGO-VE-01
# ---------------------------------------------------------------------------
#
# No fim do módulo pela razão de sempre: o mapa de canais cita as funções de
# cima por número de linha.


def _rotulo_do_jogador(coop: Any, player: Any) -> str:
    """O ``N`` do ``jogador_N_uinput``: o número da carta, como o nome e a lâmpada.

    Cura 2 da sprint (02/10/2026): era o ``player_index``, o índice de
    ALOCAÇÃO do vpad, e o aviso da tela («o jogador N caiu») apontava o
    controle de outra pessoa sempre que a fila andou. Quem responde é o co-op
    (`CoopManager.numero_do_diario`); sem ele, o índice; sem índice, ``?``.
    """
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


#: Onde o último par (jogo, Hefesto) de cada controle fica, no próprio daemon.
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
    """Diz no diário o número que o jogo escreveu nas lâmpadas, a cada mudança. Nunca levanta.

    A cura 3 da sprint (02/10/2026). A recusa do backend
    (`game_output_recusado_o_hefesto_numera`, a `D-2309-O-HEFESTO-MANDA-NO-NUMERO`)
    diz o valor UMA vez por controle e por sessão do pad: em 29/09 o lobby da
    Forja das 15:19 escreveu «jogador 1» no pad do P2 e o diário não disse
    nada, porque a linha daquele controle tinha sido gasta às 12:34:59. Aqui o
    padrão vira número pelo tradutor único (`numero_do_desenho`: a tabela do
    `hid-playstation`, 0 apagado, ``?`` fora dela), o número do Hefesto vem do
    dono (`numero_da_lampada`) e a linha sai quando o PAR muda. A recusa não
    muda: quem decide o aparelho continua sendo o backend.
    """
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
    except Exception as exc:  # o instrumento nunca derruba a réplica
        logger.debug("o_numero_que_o_jogo_escreveu_falhou", err=str(exc))


def _esquecer_o_numero_do_jogo(daemon: Any, target_uniq: str | None) -> None:
    """O fim da sessão do pad zera a marca: o próximo jogo é dito desde a primeira escrita."""
    if target_uniq is None:
        return
    marcas = getattr(daemon, _ATRIBUTO_DO_NUMERO_DO_JOGO, None)
    if isinstance(marcas, dict):
        marcas.pop(target_uniq, None)


# ---------------------------------------------------------------------------
# O APERTO QUE JÁ SOLTOU — O-BOTAO-CHEGA-AO-JOGO-COMO-ELE-E-01 (02/10/2026)
# ---------------------------------------------------------------------------
#
# O caminho do botão até o jogo é um retrato por tique (16,7 ms a 60 Hz), sem
# memória do que aconteceu entre dois retratos: medido com o leitor de verdade,
# um aperto de 10 ms some em 4 de 10 fases, um de 5 ms em 7 de 10. O leitor
# conta as bordas (`EvdevSnapshot.apertos`), e quem entrega ao jogo compara com
# a contagem que já viu: o nome cuja contagem cresceu e que não está apertado
# agora é um aperto que já soltou, e o tique o entrega antes do de agora. Os
# dois laços chamam daqui: o do P1 (`dispatch_gamepad`) e o dos jogadores 2 a
# 4 (`coop.CoopManager.forward_all`). No fim do módulo para as citações de cima
# não andarem.


class ApertosVistos:
    """A contagem de apertos que um pad virtual já recebeu, por par (leitor, pad).

    O REBASE, que segura a entrada fantasma: a contagem vista se refaz, sem
    virar aperto, quando o leitor ou o pad virtual muda (o pad que acabou de
    nascer, o que o arming recriou), quando a contagem desce (leitor novo) ou
    quando o `daemon._input_ready_at` mudou desde a última entrega (quem arma o
    assentamento da conexão, o BUG-DAEMON-CONNECT-GHOST-INPUT-01). Sem isso, o
    aperto feito durante o assentamento, ou antes de o pad do co-op nascer,
    chegaria ao jogo no primeiro tique depois — a entrada fantasma que o grace
    existe para matar.

    Dois apertos do mesmo botão no mesmo tique viram um (decisão técnica: a
    mão não faz dois apertos em 16 ms).
    """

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
            return frozenset()  # a contagem desceu: é outro leitor
        return frozenset(
            nome
            for nome, vezes in contagem.items()
            if vezes > antes.get(nome, 0) and nome not in apertados
        )


#: Onde a contagem vista do P1 fica, no próprio daemon.
_ATRIBUTO_DOS_APERTOS_DO_P1 = "_apertos_vistos_do_p1"


def _apertos_do_primario(
    daemon: Any, device: Any, buttons_pressed: frozenset[str]
) -> tuple[frozenset[str], frozenset[str]]:
    """(os botões de agora, os que já soltaram), lidos do retrato do primário.

    O leitor é o que o `poll.evdev_buttons_once` lê (`controller._evdev`), e a
    contagem e o conjunto saem da MESMA leitura: com o conjunto de uma leitura
    e a contagem de outra, um aperto que chegou entre as duas viraria «já
    soltou» e depois «apertado» — dois apertos no jogo. Sem leitor disponível
    (o FakeController, os dublês) os botões são os que o laço passou e nada
    volta pela contagem. Nunca levanta.
    """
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
    except Exception as exc:  # a rota do jogo nunca cai por uma conta
        logger.debug("apertos_do_primario_falhou", err=str(exc))
        return buttons_pressed, frozenset()


__all__ = [
    "DESFECHOS_EMULACAO_ATIVA",
    "EMU_APLICADO",
    "EMU_BLOQUEADO_POR_JOGO",
    "EMU_DESLIGADO",
    "EMU_FALHOU",
    "EMU_JA_ESTAVA",
    "EMU_RECUSADO_STEAM_INPUT",
    "LAUNCH_RECONCILE_INTERVAL_SEC",
    "ORIGENS_GESTO_DELA",
    "ORIGENS_QUE_PASSAM_COM_O_JOGO",
    "REBACKEND_COOLDOWN_SEC",
    "STEAM_INPUT_VIGIA_INTERVAL_SEC",
    "GamepadSubsystem",
    "anotar_rumble_no_vpad",
    "aplicar_o_toque",
    "apply_game_lightbar",
    "apply_game_mic",
    "apply_game_player_leds",
    "apply_game_rumble",
    "apply_game_trigger",
    "dedup_status",
    "dispatch_gamepad",
    "end_game_output_session",
    "esconder_o_fisico_para_o_jogo",
    "esquecer_motores_do_perfil",
    "make_primary_replica_sinks",
    "make_primary_rumble_sink",
    "notify_vpad_degradado",
    "ralos_do_mic",
    "read_primary_calibration",
    "rehide_physical_hidraw",
    "resume_vpads_after_steam_input",
    "soltar_o_cursor_do_toque",
    "start_gamepad_emulation",
    "start_gamepad_emulation_desfecho",
    "start_motion_reader",
    "steam_input_coop_derrubados",
    "steam_input_excecao_ativa",
    "steam_input_vpad_suspenso",
    "stop_gamepad_emulation",
    "stop_motion_reader",
    "suspend_vpads_for_steam_input",
    "sync_steam_input_exception",
    "upgrade_primary_vpad_to_uhid",
    "vpad_vivo",
]
