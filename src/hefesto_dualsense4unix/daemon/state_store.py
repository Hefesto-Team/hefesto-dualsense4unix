"""Estado atual do daemon, compartilhado entre threads (poll) e loop (consumers).

`StateStore` guarda uma snapshot consistente do controle + perfil ativo +
contadores runtime. Todas as leituras retornam cópias imutáveis
(`ControllerState` já é `frozen=True`, dicionários são copiados rasos);
escrita usa `threading.RLock` para evitar write-tearing entre poll
(executor) e reload (CLI/IPC).

Consumo típico:
    store = StateStore()
    store.update_controller_state(state)       # chamado do executor
    snap = store.snapshot()                    # chamado do loop ou CLI
    active = store.active_profile              # propriedade read-only
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass

from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.daemon.launch_env import steam_appid_from_wm_class

# CLUSTER-IPC-STATE-PROFILE-01 (Bug C): janela de supressão do autoswitch após
# escolha manual via IPC `profile.switch`. Quando o usuário ativa um perfil
# explicitamente (CLI/GUI/IPC), o autoswitch deve respeitar a escolha por
# `MANUAL_PROFILE_LOCK_SEC` segundos antes de voltar a aplicar perfil pelo
# wm_class da janela ativa. Valor canônico fixo: 30s — curto o bastante para
# não frustrar troca legítima de janela, longo o bastante para a UX "ativei
# manualmente, ele respeitou". Não-objetivo desta sprint torná-lo configurável.
MANUAL_PROFILE_LOCK_SEC: float = 30.0

# JANELA-CEGA-01 (28/07): tempo SEM NENHUMA leitura útil a partir do qual o
# detector de janela passa a se declarar CEGO (`window_detect_seeing` cai; volta
# a subir na primeira leitura útil seguinte). Cinco minutos, e não uma contagem
# de leituras, porque a contagem mentiria: o poll é de 2 Hz e nesta máquina
# (COSMIC/Wayland) o backend é sempre o `xlib`, que só enxerga XWayland — ficar
# minutos com um app Wayland NATIVO em foco produz "unknown" honesto, não
# defeito. 300 s = 600 ticks seguidos sem ver NADA: nem jogo Proton, nem Steam,
# nem a própria GUI. Isso não acontece em uso normal; acontece quando o detector
# está de fato cego. Escolhido curto o bastante para a cegueira aparecer no
# estado dentro de um café, e longo o bastante para não piscar a cada leitura.
WINDOW_DETECT_BLIND_AFTER_SEC: float = 300.0

# AS CONSTANTES DA TRAVA MANUAL SAÍRAM — 14/09/2026,
# `D-1409-A-TRAVA-MANUAL-SAI-O-PERFIL-APLICA-TUDO`.
#
# Eram duas: `MANUAL_OVERRIDE_CATEGORIES` (as quatro categorias que o carimbo
# aceitava — `trigger`, `led`, `rumble`, `audio`) e
# `MANUAL_OVERRIDE_STALE_AFTER_SEC` (o teto de seis horas de ociosidade, que era
# a única porta de saída de `led` e de `audio`). As duas descreviam um mecanismo
# que ela revogou; o que elas mediam está contado em `profiles/manager.apply`.
#
# O TETO SAIU COM A TRAVA, e não sobreviveu a ela: ele existia para que a trava
# eterna deixasse de ser eterna, e uma trava que não existe não precisa de
# prazo. `MANUAL_PROFILE_LOCK_SEC`, logo acima, é outro mecanismo e fica.

@dataclass(frozen=True)
class StoreSnapshot:
    """Snapshot consistente do estado do daemon num instante."""

    controller: ControllerState | None
    active_profile: str | None
    last_battery_pct: int | None
    counters: dict[str, int]
    # `manual_trigger_active` SAIU do snapshot em 14/09/2026 com a trava
    # que ele reportava (`D-1409-A-TRAVA-MANUAL-SAI-O-PERFIL-APLICA-TUDO`).
    # Ele nunca teve leitor fora dela: quem perguntava era o `AutoSwitcher`,
    # pela propriedade irmã, e as duas saíram juntas.


class StateStore:
    """Repositório thread-safe do estado do daemon.

    Escritas usam `RLock`; leituras retornam cópias. RLock (reentrante)
    evita deadlock se um callback dentro de `with self._lock` chamar
    outro método que também adquire o lock (ex: logging).
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._controller_state: ControllerState | None = None
        self._active_profile: str | None = None
        self._last_battery_pct: int | None = None
        self._counters: dict[str, int] = {}
        # BUG-MOUSE-TRIGGERS-01 + ONDA-U F1/F2 (auditoria 21/07): quando o
        # usuário aplica um efeito manualmente (trigger.set, led.set,
        # led.player_set, rumble.set/stop, apply_draft), marcamos override
        # ativo POR CATEGORIA ("trigger" | "led" | "rumble"). Enquanto houver
        # categoria armada, o AutoSwitcher NÃO reaplica o perfil ATIVO por
        # mudança de janela — evita que o fallback pise na edição manual.
        # Era um booleano único: o fim do "Testar motores" (passthrough)
        # limpava a trava INTEIRA e apagava overrides de LED/gatilho (F1).
        # Limpeza: profile.switch explícito limpa TUDO; rumble.passthrough
        # limpa SÓ "rumble"; trigger.reset limpa SÓ "trigger" (ABAS-05, 25/07 —
        # limpava tudo, então desligar UM gatilho reabria a troca automática
        # para reescrever a cor que a aba Lightbar acabara de aplicar); jogo com
        # perfil próprio (steam_app_*) limpa tudo ao ativar (F2, ver
        # AutoSwitcher._activate).
        # O-FREESTYLE-E-UMA-CAMADA-SO-01 (28/09/2026): o MODO FREESTYLE ligado.
        # Substitui o cadeado da troca automática (FEAT-AUTOSWITCH-LOCK-01, de
        # 23/07), que cedia a todo perfil de jogo (LOCK-CEDE-01). Ligado, o
        # Freestyle é o perfil ativo e nenhum caminho automático passa por cima
        # dele — autoswitch, lançamento, restore, máscara antecipada —, nos
        # quatro controles e nos dois transportes
        # (`D-2709-O-FREESTYLE-E-UM-PERFIL-QUE-MANDA`). Quem escreve é um dono
        # só, `profiles.manager.ligar_o_freestyle`, que grava o disco junto.
        self._freestyle_ligado: bool = False
        # CLUSTER-IPC-STATE-PROFILE-01 (Bug C): timestamp absoluto
        # (`time.monotonic`) até quando o autoswitch deve suspender por
        # escolha manual de perfil. 0.0 → lock inativo. Setado pelo handler
        # IPC `profile.switch`; consultado em `AutoSwitcher._activate`.
        self._manual_profile_lock_until: float = 0.0
        # FEAT-NATIVE-MODE-01: Modo Nativo ("release total" do controle). Enquanto
        # ativo, o AutoSwitcher NÃO ativa perfil por foco de janela e o hotkey de
        # ciclo NÃO troca de perfil — nada re-escreve gatilhos/rumble por cima do
        # jogo nativo (Ficticio07 & cia). Setado por `Daemon.set_native_mode`.
        self._native_mode_active: bool = False
        # FEAT-PROFILE-MODE-01: origem do nativo ativo ("manual" congela o
        # autoswitch; "profile" o mantém observando para reverter ao sair).
        self._native_mode_origin: str | None = None
        # FEAT-WINDOW-DETECT-DIAG-01: diagnóstico do detector de janela do
        # autoswitch. `backend` é o nome do backend efetivamente ativo
        # ("xlib" | "portal" | "wlrctl" | "null"); `healthy` segue a semântica
        # documentada em `record_window_detect_read`; `last_class` é a última
        # wm_class ÚTIL (!= "unknown") vista — permite capturar o wm_class de
        # um jogo direto do estado do daemon, sem garimpar o journal.
        self._window_detect_backend: str | None = None
        self._window_detect_healthy: bool = False
        self._window_detect_last_class: str | None = None
        # NUMA-01: leitura CRUA do tick corrente (inclusive "unknown"/None —
        # ao contrário de `_window_detect_last_class`, que só guarda a
        # última classe ÚTIL e por isso é vetada como evidência de jogo: ela
        # NUNCA decai, prenderia a autoridade em `game` para sempre após o
        # jogo fechar). `_window_detect_read_monotonic` é o relógio dessa
        # leitura; `_game_window_seen_at` é o carimbo (mesmo relógio) da
        # ÚLTIMA vez que a classe casou `steam_app_\d+` — usado pelo
        # `game_signal` para computar uma idade que DECAI.
        self._window_detect_current_class: str | None = None
        self._window_detect_read_monotonic: float | None = None
        self._game_window_seen_at: float | None = None
        # SINAL-DE-JOGO-01 (31/07): os outros dois campos da MESMA leitura de
        # janela. O detector já os entrega (`WindowInfo.as_dict` devolve
        # `wm_class`/`wm_name`/`pid`/`exe_basename`) e o matcher de perfil já os
        # aceita (`MatchCriteria.matches`), mas o store só guardava a classe —
        # então a evidência nº 2 do `game_signal` (regra de perfil) nascia
        # SEMPRE falsa para todo perfil que casa por título ou por processo.
        # Crus e regravados a CADA leitura, como o `current_class` e pelo mesmo
        # motivo: precisam DECAIR junto com ela (sticky é vetado como evidência).
        self._window_detect_current_name: str | None = None
        self._window_detect_current_exe: str | None = None
        # JANELA-CEGA-01: carimbo (`time.monotonic`) da ÚLTIMA leitura ÚTIL e
        # motivo da última leitura NÃO-útil. São eles que permitem a
        # `window_detect_seeing` CAIR — a `window_detect_healthy` é um trinco de
        # mão única por contrato (ver a property) e por isso não serve para
        # dizer se o detector enxerga AGORA.
        self._window_detect_last_useful_monotonic: float | None = None
        self._window_detect_reason: str | None = None
        # UDP-TRIGGER-THRESHOLD-01: limiar (deadzone) do gatilho analógico
        # pedido por mod UDP pela instrução UDP `TriggerThreshold`, por lado.
        # 0 = sem deadzone, que é o padrão e o que valia antes desta sprint.
        # Mora aqui — e não no `UdpHandler` — porque quem escreve (a porta
        # 6969) e quem lê (o dispatch do gamepad virtual, a cada tick) são
        # dois mundos que só se encontram pelo store.
        self._udp_trigger_thresholds: dict[str, int] = {"left": 0, "right": 0}
        # PERFIL-ADIADO-POR-JANELA-01 (09/08/2026): nome do perfil que o restore
        # de boot RECUSOU restaurar de propósito por ser escopado a uma janela
        # (RESTORE-ESCOPO-01, ver `daemon/connection.py`). None = nenhuma recusa
        # pendente.
        #
        # Existe porque `active_profile=None` respondia a DUAS perguntas muito
        # diferentes com a mesma palavra: "nenhum perfil foi configurado" e "o
        # perfil dela existe, é válido, mas está esperando a janela do jogo".
        # Medido na máquina dela: em TODO boot desde 31/07 o journal registra
        # `last_profile_restore_pulado_perfil_de_janela` (name=Ficticio03_2, depois
        # name=Ficticio07) e o `daemon.state_full` responde `active_profile: None` —
        # a recusa fica só no journal, e a janela não tem como contar a diferença.
        # O perfil volta sozinho quando o jogo abre (16 `profile_autoswitch` para
        # `Ficticio07` medidos em 08/08), então NÃO se force o restore: o que falta
        # é dizer a verdade enquanto a espera dura.
        self._perfil_adiado_por_janela: str | None = None
        # ABA-DO-JOGO-01 (10/08/2026): há jogo da Steam aberto AGORA, e qual.
        # Pedido dela, literal: *"essa aba no jogo só deveria aparecer quando
        # efetivamente eu tivesse com um jogo steam aberto"*.
        #
        # O par é um TRI-ESTADO de propósito, e o `_lido` é a peça que não pode
        # ser cortada por parecer redundante: "ainda não perguntei" e "perguntei
        # e não há jogo" respondem a MESMA pergunta com o mesmo `appid=None`, e
        # quem lê precisa contar a diferença. Sem ele a janela esconderia a aba
        # no instante em que o daemon sobe — inclusive com o jogo dela aberto —
        # e a devolveria dois segundos depois, na primeira sonda: a aba piscando
        # a cada restart do daemon, que é ruído nascido de uma cura.
        #
        # Nada de sticky: `set_steam_jogo_appid` é o dono único das duas linhas,
        # e uma leitura que FALHA não escreve nada (ver `lifecycle`) — o último
        # fato conhecido vale até a próxima resposta, nunca até o próximo susto.
        self._steam_jogo_appid: int | None = None
        self._steam_jogo_lido: bool = False
        # O-BOTAO-DO-MIC-GRAVA-NO-PERFIL-01 (25/09/2026): o ÚLTIMO ATO dela
        # sobre o microfone de cada controle, `{mac normalizado: mudo}`. O
        # disco guarda o ato no perfil ativo; isto é onde ele VALE AGORA, para
        # a troca automática de perfil não o desfazer na reconexão seguinte.
        # Some com o daemon de propósito — ver `lembrar_o_ato_do_mic`.
        self._atos_do_mic: dict[str, bool] = {}

    # --- escritas ------------------------------------------------------

    def update_controller_state(self, state: ControllerState) -> None:
        with self._lock:
            self._controller_state = state
            if state.battery_pct != self._last_battery_pct:
                self._last_battery_pct = state.battery_pct

    def clear_controller_state(self) -> None:
        """Limpa `controller` — mesa vazia, sem repetir a última leitura boa.

        ONDA0-Z5/T1: chamado pelo `lifecycle` na BORDA de queda
        (conectado → desconectado), uma vez por borda, nunca a cada tick.
        Antes desta chamada existir, `_controller_state` guardava a última
        `ControllerState` para sempre — sem escrita nenhuma na queda — e a
        bateria/transporte de um controle que já saiu da mesa continuavam
        respondendo como se ele estivesse lá (medido: `connected: true,
        transport: "bt", battery_pct: 75` com ZERO controles na bancada,
        ONDA0-Z5 §2.2-2.3). `None` aqui é o "não sei" honesto — diferente de
        escrever um `ControllerState` com campos obrigatórios (`battery_pct`,
        `transport`) sem valor honesto para "sem controle" (§3 da sprint).
        `_last_battery_pct` (debounce de `BATTERY_CHANGE`) fica de fora: é
        estado interno do detector de delta, não o fato publicado.
        """
        with self._lock:
            self._controller_state = None

    def set_active_profile(self, name: str | None) -> None:
        """Publica o perfil ativo — e ENCERRA a espera do perfil adiado.

        PERFIL-ADIADO-POR-JANELA-01: a limpeza mora aqui, e não no autoswitch,
        porque este é o ponto de estrangulamento ÚNICO por onde toda ativação
        passa (`ProfileManager.activate`, de qualquer origem: manual, autoswitch,
        system). A espera termina quando um perfil entra de verdade — foi
        exatamente o que aconteceu na máquina dela às 00:04:58, quando o
        `profile.switch` manual para `Ficticio07` apagou a pergunta.

        Limpa também no `None` (o `delete()` do perfil ativo, `manager.py:348`):
        preferimos perder a dica a exibi-la velha. O journal guarda o fato
        original de qualquer jeito.
        """
        with self._lock:
            self._active_profile = name
            self._perfil_adiado_por_janela = None

    def set_perfil_adiado_por_janela(self, name: str | None) -> None:
        """Registra que o restore de boot adiou `name` por ser de janela.

        PERFIL-ADIADO-POR-JANELA-01. Chamado por `restore_last_profile`
        (`daemon/connection.py`) nos dois pontos em que ele desiste por escopo —
        o nome resolvido e o fallback do session.json. `None` limpa.
        """
        with self._lock:
            self._perfil_adiado_por_janela = name or None

    def set_steam_jogo_appid(self, appid: int | None) -> None:
        """Publica o resultado de UMA sonda por jogo da Steam aberto.

        ABA-DO-JOGO-01. `appid` inteiro = há jogo, e é este; `None` = **sondei e
        não há jogo**. Os dois marcam `_lido`, e é essa marcação que transforma o
        `None` de "ainda não sei" em resposta — quem não conseguiu sondar
        simplesmente NÃO chama isto (`lifecycle._sync_steam_jogo_aberto` engole a
        falha), e o último fato conhecido continua valendo.

        Molde do `set_perfil_adiado_por_janela` acima, e pela mesma razão: quem
        escreve é o tique lento do daemon, quem lê é o `state_full` a 10 Hz —
        duas threads que só se encontram pelo store, então a escrita é sob lock.
        """
        with self._lock:
            self._steam_jogo_appid = (
                int(appid) if isinstance(appid, int) and not isinstance(appid, bool)
                else None
            )
            self._steam_jogo_lido = True

    def bump(self, counter: str, delta: int = 1) -> int:
        with self._lock:
            value = self._counters.get(counter, 0) + delta
            self._counters[counter] = value
            return value

    def reset_counters(self) -> None:
        with self._lock:
            self._counters.clear()

    # --- deadzone dos gatilhos pedida por mod UDP (UDP-TRIGGER-THRESHOLD-01) --

    def set_udp_trigger_threshold(self, side: str, value: int) -> None:
        """Grava o limiar do lado `side` ("left"|"right"), clampado em 0-255.

        Semântica do protocolo UDP dos mods, preservada byte a byte: o valor bruto do gatilho só
        chega ao gamepad virtual quando é **maior ou igual** ao limiar; abaixo
        dele o jogo lê zero. Corte seco, sem reescala.
        """
        if side not in ("left", "right"):
            raise ValueError(f"lado de gatilho desconhecido: {side!r}")
        with self._lock:
            self._udp_trigger_thresholds[side] = max(0, min(255, int(value)))

    def clear_udp_trigger_thresholds(self) -> None:
        """Volta os dois lados ao padrão "sem deadzone".

        Chamado pelo `ResetToUserSettings` da porta 6969: a deadzone é parte do
        que o mod mudou, e "voltar às configurações do usuário" a inclui.
        """
        with self._lock:
            self._udp_trigger_thresholds = {"left": 0, "right": 0}

    @property
    def udp_trigger_thresholds(self) -> tuple[int, int]:
        """Par `(esquerdo, direito)` dos limiares vigentes. Lido a cada tick."""
        with self._lock:
            atual = self._udp_trigger_thresholds
            return (atual["left"], atual["right"])

    # A TRAVA MANUAL POR CATEGORIA SAIU DAQUI — 14/09/2026,
    # `D-1409-A-TRAVA-MANUAL-SAI-O-PERFIL-APLICA-TUDO`.
    #
    # Moravam aqui `mark_manual_trigger_active`, `clear_manual_trigger_active`,
    # `_purgar_overrides_vencidos` e as duas leituras (`manual_trigger_active` e
    # `manual_override_categories`): o carimbo por categoria que fazia o perfil
    # do jogo pular gatilho, luz, vibração e áudio, e o teto de seis horas de
    # ociosidade que era a única porta de saída de `led` e `audio`.
    #
    # ELA REVOGOU O MECANISMO INTEIRO, e a ordem é de produto, não de caso:
    # *"eu tinha pedido pra remover todas as travas manuais pra esse jogo,
    # madjack e pro ficticio03 e pro wokong"*, *"e pra qualquer outro jogo"*,
    # *"isso nao faz sentido mais."*  # (noqa-acento): citação literal dela
    # A razão por extenso está em `profiles/manager.apply`, junto com o
    # journal que mediu o sintoma.
    #
    # O CARIMBO SAIU JUNTO COM O VETO, e não depois: um `mark_*` que nenhum
    # caminho lê é promessa sem caminho — o portão `casa-sabe` desta casa existe
    # para acusar exatamente isso, e a próxima pessoa que encontrasse o método
    # vivo concluiria que a trava ainda decide alguma coisa.
    #
    # `mark_manual_profile_lock` / `manual_profile_lock_active` FICAM, logo
    # abaixo: são outro mecanismo (30 s, escolha manual de PERFIL contra o
    # autoswitch) e nunca silenciaram seção nenhuma.

    def set_window_detect_backend(self, backend: str | None, healthy: bool) -> None:
        """Semeia o diagnóstico do detector na partida do autoswitch.

        `backend` é o nome do backend escolhido ("xlib" | "portal" | "wlrctl"
        | "null"). `healthy` inicial usa a presunção do chamador (subsystem
        autoswitch): backend "xlib" nasce saudável — ele só é escolhido com
        DISPLAY presente e cobre XWayland/Proton, o caso de uso principal;
        os demais nascem não-saudáveis até a primeira leitura útil (ver
        `record_window_detect_read`). Zera `last_class` (novo boot do
        detector = novo episódio de observação) e, junto (NUMA-01), zera
        também a classe CRUA/monotonic/`game_window_seen_at` — um boot novo
        do detector não pode herdar o carimbo de jogo do episódio anterior.

        JANELA-CEGA-01: zera igualmente o carimbo da última leitura útil e o
        motivo da última leitura não-útil — episódio novo, contabilidade nova.
        Detector recém-semeado ainda NÃO enxergou nada, então
        `window_detect_seeing` nasce False mesmo com `healthy=True` (que é
        presunção, não medição).
        """
        with self._lock:
            self._window_detect_backend = backend
            self._window_detect_healthy = healthy
            self._window_detect_last_class = None
            self._window_detect_current_class = None
            self._window_detect_current_name = None
            self._window_detect_current_exe = None
            self._window_detect_read_monotonic = None
            self._game_window_seen_at = None
            self._window_detect_last_useful_monotonic = None
            self._window_detect_reason = None

    def record_window_detect_read(
        self,
        backend: str | None,
        wm_class: str | None,
        *,
        now: float | None = None,
        reason: str | None = None,
        wm_name: str | None = None,
        exe_basename: str | None = None,
    ) -> None:
        """Registra uma leitura do detector de janela (poll do autoswitch).

        JANELA-CEGA-01: `reason` é o MOTIVO de a leitura não ter sido útil,
        vindo do backend (`XlibBackend.last_failure_reason` e irmãos, via
        `WindowReaderDiag.last_reason`) — "sem conexão X" e "sem foco X" param
        de colapsar no mesmo `None`. Guardado ao lado da leitura crua e
        publicado em `window_detect_reason`; leitura ÚTIL o zera. Só é gravado
        quando a leitura NÃO é útil: o motivo descreve a cegueira, não o
        acerto.

        Semântica de `window_detect_healthy` (documentada de propósito):
        saudável = houve ao menos UMA leitura útil (wm_class != "unknown" e
        não-vazia) desde o boot do autoswitch, OU a presunção inicial do
        backend xlib (ver `set_window_detect_backend`). Leitura "unknown"
        NÃO derruba a flag: desktop vazio também produz "unknown", então
        unknown persistente não distingue "detector cego" de "nenhuma janela
        focada" — o veredito fino de ambiente fica no doctor.sh. `backend` é
        re-gravado a cada leitura porque a cascata Wayland pode migrar em
        runtime (portal -> wlrctl -> null).

        NUMA-01: `window_detect_current_class` grava a leitura CRUA desta
        chamada a CADA vez (inclusive "unknown"/None) — ao contrário do
        `last_class` sticky acima, este é o valor que `game_signal.classify`
        consome (o sticky é VETADO como evidência: nunca decai, prenderia a
        autoridade em `game` para sempre). Quando a classe casa
        `steam_app_\\d+`, carimba `game_window_seen_at` com `now`
        (`time.monotonic()` por default, injetável para teste) — é dessa
        marca que `game_signal` deriva uma idade que DECAI.

        SINAL-DE-JOGO-01 (31/07): `wm_name` e `exe_basename` são os outros dois
        campos da MESMA leitura, guardados crus ao lado da classe para o probe
        de perfil do `game_signal` (`Daemon._profile_rule_matches_game`) poder
        perguntar ao matcher a pergunta inteira — o `MatchCriteria` é um E entre
        os campos preenchidos e alvo ausente NUNCA casa, então um perfil que
        declara `window_title_regex` ou `process_name` devolvia False sempre,
        sem erro nenhum. Eles NÃO participam de `healthy`/`last_class`/
        `game_window_seen_at`: quem define "leitura útil" continua sendo só a
        `wm_class`, porque é ela que a JANELA-CEGA-01 mediu e é ela que a
        evidência nº 1 consome. Opcionais para o chamador antigo continuar
        válido — sem eles o comportamento é byte-idêntico ao de antes.
        """
        moment = now if now is not None else time.monotonic()
        useful = bool(wm_class) and wm_class != "unknown"
        # **A NOSSA PRÓPRIA JANELA NÃO ENTRA NO STICKY — 21/09/2026.**
        #
        # `useful` responde *"o detector LEU alguma coisa?"*, e a janela do
        # Hefesto é uma leitura perfeitamente boa: a saúde do detector continua
        # subindo com ela, e é certo que suba. O sticky responde outra pergunta
        # — *"qual foi a última janela de OUTRO app?"* — e é ela que estava
        # sendo respondida errado.
        #
        # **O ESTRAGO ESTÁ NO DISCO DELA, e a casa já o citava sem ligar os
        # dois fatos:** `schema.e_endereco_de_jogo` descreve o
        # `personalizado.json` dela mirando `Hefesto-Dualsense4Unix` —
        # *"a janela DO PRODUTO, gravada ali pelo «Detectar»"*. O «Detectar» lê
        # o sticky **porque** ele devia sobreviver ao foco vir para cá quando
        # ela clica no botão; com a nossa classe promovida a sticky, o botão
        # gravava a regra da janela que ela estava olhando: a nossa.
        #
        # A doutrina é a da PARTIDA-PICOTADA-01, que `launch_env._leitura_cega`
        # já escreve: *"a janela desta própria aplicação não é evidência de
        # outro app em foco"*. Aqui ela alcança o lugar onde o valor NASCE, em
        # vez de cada um dos cinco leitores do sticky se defender sozinho.
        #
        # **O RELÓGIO NÃO VAI JUNTO, e a assimetria é o cuidado desta cura.**
        # `window_detect_useful_age`/`window_detect_seeing` perguntam *"o
        # detector enxerga AGORA?"*, e olhar para a nossa janela é enxergar.
        # Congelar o carimbo aqui faria o produto se declarar CEGO enquanto ela
        # está justamente mexendo nele — um alarme falso trocado por outro.
        #
        # Import local: `profiles.autoswitch` importa de `daemon.launch_env`,
        # que este módulo importa no topo. Subir isto fecharia o ciclo que
        # `daemon/protocols.py` existe para manter desfeito.
        entra_no_sticky = False
        if useful:
            from hefesto_dualsense4unix.profiles.autoswitch import (
                OWN_GUI_WM_CLASSES,
            )

            entra_no_sticky = str(wm_class).strip().casefold() not in (
                OWN_GUI_WM_CLASSES
            )
        with self._lock:
            self._window_detect_backend = backend
            self._window_detect_current_class = (
                wm_class if isinstance(wm_class, str) else None
            )
            self._window_detect_current_name = (
                wm_name if isinstance(wm_name, str) and wm_name else None
            )
            self._window_detect_current_exe = (
                exe_basename
                if isinstance(exe_basename, str) and exe_basename
                else None
            )
            self._window_detect_read_monotonic = moment
            if useful:
                self._window_detect_healthy = True
                self._window_detect_reason = None
                self._window_detect_last_useful_monotonic = moment
                if entra_no_sticky:
                    self._window_detect_last_class = wm_class
            else:
                self._window_detect_reason = reason
            if steam_appid_from_wm_class(
                wm_class if isinstance(wm_class, str) else None
            ) is not None:
                self._game_window_seen_at = moment

    # --- o último ato dela no microfone (O-BOTAO-DO-MIC-GRAVA-NO-PERFIL-01) --

    def lembrar_o_ato_do_mic(self, chave: str, mudo: bool) -> None:
        """Anota o último ato dela sobre o microfone DESTE controle.

        Quem escreve é o ato (`hotkey.ligar_o_microfone`: o botão do plástico e
        o 🎙 da tela), junto com a gravação no perfil ativo. Quem lê é a
        reconexão (`ProfileManager.reapply_mic_on_connect` e o nascimento, por
        `o_perfil_pede_silencio`): o ato vence o registro do perfil ativo.

        **O PERFIL CONTINUA SENDO ONDE O ATO DURA**, e isto não é uma segunda
        gravação: é a memória da SESSÃO, no molde da `_fonte_viva` do
        alto-falante. Ela existe para UMA situação — o ato foi gravado no
        perfil A, a troca automática pôs o B, e o B guarda um registro mais
        velho do mesmo controle. A troca automática não escreve o mudo
        (MIC-GRAVACAO-01), mas a reconexão seguinte leria o B e desfaria o ato
        dela. A troca EXPLÍCITA de perfil esquece a memória
        (`esquecer_atos_do_mic`), porque ela é, ela mesma, um ato dela.
        """
        with self._lock:
            self._atos_do_mic[chave] = bool(mudo)

    def ato_do_mic(self, chave: str) -> bool | None:
        """`True` = o último ato dela calou; `False` = ligou; `None` = nenhum."""
        with self._lock:
            return self._atos_do_mic.get(chave)

    def esquecer_atos_do_mic(self, chave: str | None = None) -> None:
        """Esquece o ato de UM controle, ou de todos com `chave=None`."""
        with self._lock:
            if chave is None:
                self._atos_do_mic.clear()
            else:
                self._atos_do_mic.pop(chave, None)

    # --- lock manual de profile.switch (Bug C) ------------------------

    def mark_manual_profile_lock(self, until: float) -> None:
        """Arma o lock de supressão do autoswitch até `until` (monotonic).

        Setado pelo handler IPC `profile.switch` com
        `time.monotonic() + MANUAL_PROFILE_LOCK_SEC`. Renovado a cada chamada
        (escolha mais recente vence; não acumula). NÃO é setado por
        autoswitch interno (recursão evitada), `daemon.reload`, nem
        `restore_last_profile` no boot — apenas entrada manual do usuário.
        """
        with self._lock:
            self._manual_profile_lock_until = until

    def manual_profile_lock_active(self, now: float) -> bool:
        """Retorna True se o lock manual ainda está ativo em `now`.

        `now` deve ser obtido via `time.monotonic()` (mesmo relógio usado em
        `mark_manual_profile_lock`). Após o instante de expiração, o
        autoswitch volta a operar normalmente sem precisar de reset.
        """
        with self._lock:
            return now < self._manual_profile_lock_until

    # --- leituras ------------------------------------------------------

    @property
    def controller_state(self) -> ControllerState | None:
        with self._lock:
            return self._controller_state

    @property
    def active_profile(self) -> str | None:
        """O perfil EM VIGOR agora, no daemon vivo.

        ONDA0-Z5/T13 [PROVISÓRIO — D-N, §10]: é a rota "em vigor" das três
        que respondem por "perfil ativo" na casa — as outras duas
        (`session.json`, `active_profile.txt`, ver `utils/session.py`)
        guardam "a última escolha" e podem divergir desta por decisão
        medida (restauro de perfil de janela às vezes pulado de propósito).
        """
        with self._lock:
            return self._active_profile

    @property
    def perfil_adiado_por_janela(self) -> str | None:
        """Perfil que o boot recusou restaurar por ser escopado a uma janela.

        PERFIL-ADIADO-POR-JANELA-01. Só tem valor enquanto `active_profile` é
        `None`: é o par dos dois que carrega a informação inteira —

          - `active_profile=None`, adiado=`None`   → não há perfil nenhum;
          - `active_profile=None`, adiado=`"Ficticio07"` → o perfil dela existe e
            está esperando a janela do jogo (o autoswitch o ativa quando ela
            abrir o Ficticio07);
          - `active_profile="Ficticio07"`             → entrou; nada pendente.

        Nunca é "erro": a recusa é o desenho do RESTORE-ESCOPO-01 (um perfil de
        jogo que voltasse no boot pintaria a lightbar e suprimiria a paleta
        automática com o jogo fechado). O que era defeito é ela não ter como
        saber disso.
        """
        with self._lock:
            return self._perfil_adiado_por_janela

    @property
    def steam_jogo_appid(self) -> int | None:
        """Appid do jogo da Steam aberto AGORA. Só vale com `steam_jogo_lido`.

        ABA-DO-JOGO-01. Ler este sozinho é o erro que o par existe para impedir:
        `None` aqui é "não há jogo" OU "ninguém sondou ainda", e as duas mandam
        a janela fazer coisas opostas.
        """
        with self._lock:
            return self._steam_jogo_appid

    @property
    def steam_jogo_lido(self) -> bool:
        """True depois da PRIMEIRA sonda bem-sucedida por jogo da Steam.

        ABA-DO-JOGO-01. Não volta para False: uma sonda que falha não apaga o
        que já se sabia (ver `set_steam_jogo_appid`).
        """
        with self._lock:
            return self._steam_jogo_lido

    @property
    def last_battery_pct(self) -> int | None:
        with self._lock:
            return self._last_battery_pct

    @property
    def freestyle_ligado(self) -> bool:
        """True quando o Modo Freestyle está ligado: o Freestyle manda em tudo."""
        with self._lock:
            return self._freestyle_ligado

    def set_freestyle_ligado(self, ligado: bool) -> None:
        """Só a memória. O escritor é `profiles.manager.ligar_o_freestyle`."""
        with self._lock:
            self._freestyle_ligado = bool(ligado)

    @property
    def native_mode_active(self) -> bool:
        with self._lock:
            return self._native_mode_active

    @property
    def native_mode_origin(self) -> str | None:
        """Origem do Modo Nativo ativo: "manual" | "profile" | None (inativo)."""
        with self._lock:
            return self._native_mode_origin

    def set_native_mode_active(
        self, active: bool, origin: str | None = None
    ) -> None:
        """Liga/desliga o gate do Modo Nativo (FEAT-NATIVE-MODE-01).

        Enquanto ativo com origem MANUAL, autoswitch e hotkey de ciclo NÃO
        re-aplicam perfil — o controle fica "solto" para o jogo nativo até a
        usuária desligar. Com origem "profile" (FEAT-PROFILE-MODE-01) o
        autoswitch CONTINUA observando a janela: ao focar outro app, o perfil
        seguinte reverte o nativo (senão o modo por-perfil nunca sairia).
        Setado por `Daemon.set_native_mode`.
        """
        with self._lock:
            self._native_mode_active = bool(active)
            self._native_mode_origin = origin if active else None

    @property
    def window_detect_backend(self) -> str | None:
        """Backend ativo do detector de janela (FEAT-WINDOW-DETECT-DIAG-01).

        "xlib" | "portal" | "wlrctl" | "null"; None = autoswitch nunca subiu.
        """
        with self._lock:
            return self._window_detect_backend

    @property
    def window_detect_healthy(self) -> bool:
        """Detecção de janela saudável? (FEAT-WINDOW-DETECT-DIAG-01).

        True = ao menos 1 leitura útil desde o boot do autoswitch OU presunção
        do backend xlib (semântica completa em `record_window_detect_read`).

        JANELA-CEGA-01 (28/07), AVISO EXPLÍCITO: esta flag é um TRINCO DE MÃO
        ÚNICA — sobe e não desce dentro do mesmo episódio do detector. Isso
        NÃO é descuido, é contrato: o único consumidor de decisão é
        `game_signal.classify` (via `Daemon._gather_game_signal_inputs`), onde
        `healthy=False` sem evidência de jogo classifica a autoridade de
        exibição como `unknown` em vez de `daemon` — e sob `unknown` o gate da
        camada GAME abre: a luz que o cliente Steam escrever no vpad vira camada
        do jogo (LIGHTBAR-NA-STEAM-01 só tirou o retido do replay). Fazer a flag
        decair aqui mudaria, em silêncio, a cor do controle dela no desktop.
        Quem responde "o detector enxerga AGORA?" é `window_detect_seeing()`,
        que decai e não decide nada. Trocar o consumidor do `game_signal` de
        `healthy` para `seeing` é uma leva própria, com ela vendo.
        """
        with self._lock:
            return self._window_detect_healthy

    def window_detect_useful_age(self, now: float | None = None) -> float | None:
        """Idade, em segundos, da última leitura ÚTIL — None se nunca houve.

        JANELA-CEGA-01. É o número que denuncia a cegueira: um detector que
        nunca mais viu janela nenhuma tem idade que só cresce, enquanto
        `window_detect_last_class` continua exibindo a classe sticky de
        minutos atrás como se fosse notícia fresca. `now` injetável (monotonic)
        para teste.
        """
        with self._lock:
            carimbo = self._window_detect_last_useful_monotonic
        if carimbo is None:
            return None
        momento = now if now is not None else time.monotonic()
        return max(0.0, momento - carimbo)

    def window_detect_seeing(self, now: float | None = None) -> bool:
        """O detector enxergou janela nos últimos `WINDOW_DETECT_BLIND_AFTER_SEC`?

        JANELA-CEGA-01: a resposta que `window_detect_healthy` não pode dar
        (ver o aviso naquela property). CAI depois de
        `WINDOW_DETECT_BLIND_AFTER_SEC` sem nenhuma leitura útil e VOLTA na
        primeira leitura útil seguinte. Nasce False: detector recém-semeado
        ainda não enxergou nada, e presunção não é medição. Puramente
        observável — nenhuma decisão do daemon pende deste valor.
        """
        idade = self.window_detect_useful_age(now)
        if idade is None:
            return False
        return idade < WINDOW_DETECT_BLIND_AFTER_SEC

    @property
    def window_detect_reason(self) -> str | None:
        """Motivo da última leitura NÃO-útil do detector (JANELA-CEGA-01).

        Vem do backend (ex.: "sem_conexao_x" x "sem_foco_x" x
        "foco_discorda_do_net_active"): as seis causas distintas que viravam um
        `None` só, indistinguíveis, param de se perder. None = leitura útil, ou
        nenhum motivo registrado (chamador que ainda não repassa o `reason`).
        """
        with self._lock:
            return self._window_detect_reason

    @property
    def window_detect_last_class(self) -> str | None:
        """Última wm_class ÚTIL vista pelo detector (FEAT-WINDOW-DETECT-DIAG-01).

        None = nenhuma leitura útil ainda. Serve para capturar o wm_class de
        um jogo (ex.: Ficticio07) direto do estado, sem ler o journal.
        """
        with self._lock:
            return self._window_detect_last_class

    @property
    def window_detect_current_class(self) -> str | None:
        """wm_class CRUA da ÚLTIMA leitura (NUMA-01) — inclusive "unknown"/None.

        Diferente de `window_detect_last_class` (sticky, só guarda a última
        classe ÚTIL): este é regravado a CADA leitura e é o que
        `game_signal.classify` consome — o sticky é VETADO como evidência
        de jogo (nunca decai, prenderia a autoridade em `game` para sempre).
        """
        with self._lock:
            return self._window_detect_current_class

    @property
    def window_detect_current_name(self) -> str | None:
        """Título CRU da última leitura (SINAL-DE-JOGO-01) — None se vazio.

        O par de `window_detect_current_class`, pela mesma regra: regravado a
        cada leitura, sem sticky, para o probe de perfil do `game_signal` casar
        os perfis que declaram `window_title_regex` (o `coop_local` dela é o
        caso medido: prioridade 75, `mode: gamepad`, e casa SÓ por título).
        """
        with self._lock:
            return self._window_detect_current_name

    @property
    def window_detect_current_exe(self) -> str | None:
        """Basename do executável da última leitura (SINAL-DE-JOGO-01).

        O terceiro campo do matcher (`process_name`). Sem ele, um perfil que
        declara título E processo — cinco dos seis perfis de jogo dela — segue
        falso mesmo com o título casando, porque `MatchCriteria` é um E entre os
        campos preenchidos. Vem de `/proc/<pid>/exe` no backend `xlib`; vazio
        nos backends Wayland, onde vira None e simplesmente não arma nada.
        """
        with self._lock:
            return self._window_detect_current_exe

    @property
    def game_window_seen_at(self) -> float | None:
        """Monotonic da ÚLTIMA leitura cuja classe casou `steam_app_\\d+`.

        NUMA-01: None = nunca visto (ou zerado por `set_window_detect_backend`
        — novo boot do detector). `game_signal` deriva daqui uma IDADE que
        decai — ao contrário do sticky, este carimbo permite ao sinal
        "esquecer" um jogo fechado.
        """
        with self._lock:
            return self._game_window_seen_at

    def counter(self, name: str) -> int:
        with self._lock:
            return self._counters.get(name, 0)

    def snapshot(self) -> StoreSnapshot:
        with self._lock:
            return StoreSnapshot(
                controller=self._controller_state,
                active_profile=self._active_profile,
                last_battery_pct=self._last_battery_pct,
                counters=dict(self._counters),
            )


__all__ = [
    "MANUAL_PROFILE_LOCK_SEC",
    "WINDOW_DETECT_BLIND_AFTER_SEC",
    "StateStore",
    "StoreSnapshot",
]
