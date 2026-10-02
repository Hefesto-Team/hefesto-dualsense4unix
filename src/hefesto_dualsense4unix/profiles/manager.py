"""Gerencia perfis em memória e coordena aplicação no controle.

Responsabilidades:
  - Listar, selecionar e aplicar perfis.
  - Atualizar o `StateStore` com o nome do perfil ativo.
  - Aplicar triggers + LEDs no controle quando um perfil é ativado — via a
    API por-uniq do backend (PERFIL-01: broadcast REAL que ignora o seletor
    de alvo da GUI + substituição do mapa de overrides por-controle).

Auto-switch por janela ativa fica em `hefesto_dualsense4unix.profiles.autoswitch` (W6.2).
"""
from __future__ import annotations

import contextlib
import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

from hefesto_dualsense4unix.core.controller import IController, OutputSpec, TriggerEffect
from hefesto_dualsense4unix.core.keyboard_mappings import DEFAULT_BUTTON_BINDINGS, KeyBinding
from hefesto_dualsense4unix.core.led_control import (
    LEGADO,
    LedSettings,
    cor_escolhida,
    degrau_do_brilho_das_luzes,
)
from hefesto_dualsense4unix.core.trigger_effects import build_from_name
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.profiles.loader import (
    delete_profile,
    load_all_profiles,
    load_profile,
    save_profile,
)
from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_que_vale
from hefesto_dualsense4unix.profiles.schema import (
    CONFIRMADA_POR_GESTO,
    ControllerOverrides,
    LedsConfig,
    MatchCriteria,
    PonteConfirmada,
    Profile,
    ProfileModeConfig,
    ProfileMouseConfig,
    controles_em_economia,
    e_endereco_de_jogo,
    economia_da_mesa,
    economia_vale,
    gatilhos_do_perfil_na_economia,
    gatilhos_na_economia,
    leds_do_perfil_na_economia,
    leds_na_economia,
    normalizar_gamepad_flavor,
    vibracao_na_economia,
)
from hefesto_dualsense4unix.profiles.steam_app import steam_appid_from_wm_class
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

#: R-21 (auditoria 24/07): a doutrina do "catch_all_sem_opiniao" precisa da
#: MESMA noção de "isto é um jogo" em todo lugar que a usa, senão a divergência
#: entre os predicados vira o buraco de sempre.
#:
#: NOTA DE 05/08/2026 (UNIFICA-PREDICADO-01). Até aqui a regex era cópia local,
#: e a comparação era a única das cinco cópias com `re.IGNORECASE` — o que a
#: fazia CERTA e as outras erradas. Agora ela vem de `profiles/steam_app.py`,
#: que herdou a insensibilidade a caixa (mais o `.strip()`) justamente para
#: esta linha não perder nada na mudança: uma fonte sensível a caixa revogaria
#: o veto para uma janela `Steam_App_2111190` e devolveria o catch-all ao jogo.
#: Portão: `tests/unit/test_profile_manager.py::
#: test_veto_r21_vale_com_wm_class_em_caixa_alta`.

#: MODO-01 (B3, sprint 25/07): vocabulário do MOTIVO devolvido por
#: `select_for_window_ex`. Até aqui a seleção respondia só `Profile | None`, e o
#: `None` era ambíguo entre duas coisas que pedem reações OPOSTAS:
#:
#:   - `MOTIVO_SEM_CANDIDATO` — nenhum perfil casou com esta janela. Nada a
#:     fazer: o autoswitch retém o perfil corrente, como sempre fez.
#:   - `MOTIVO_JOGO_SEM_PERFIL_PROPRIO` — é uma janela de JOGO e nenhum perfil
#:     ESPECÍFICO opina sobre ela (o veto R-21 abaixo, ou nem candidato houve).
#:     Aqui o silêncio não é "não faça nada": o daemon SABE que há um jogo e
#:     precisa ligar o modo jogo padrão sem trocar de perfil
#:     (`Daemon.aplicar_modo_jogo_padrao`).
#:
#: Era exatamente o buraco medido: a R-21 trocou "o catch-all entra num jogo"
#: por "NINGUÉM entra num jogo" e não pôs nada no lugar — o modo jogo deixou de
#: ligar sozinho para quem não administra um perfil por jogo.
MOTIVO_SELECIONADO = "selecionado"
MOTIVO_SEM_CANDIDATO = "sem_candidato"
MOTIVO_JOGO_SEM_PERFIL_PROPRIO = "jogo_sem_perfil_proprio"

#: SOM-02/E4: a seção não entrou porque a usuária mexeu NAQUELA categoria na mão
#: e a trava (`StateStore.manual_override_categories`) está armada. Vocabulário
#: `IGNORADO_TRAVA_MANUAL` SAIU — 14/09/2026,
#: `D-1409-A-TRAVA-MANUAL-SAI-O-PERFIL-APLICA-TUDO`. Era a palavra que o
#: relatório de ativação usava para dizer *"esta seção do perfil não entrou
#: porque a trava manual a silenciou"*, e nenhuma seção é silenciada assim
#: desde a decisão dela. Uma palavra de relatório que nenhum caminho produz é
#: uma palavra que a próxima pessoa tenta explicar — ver `apply`.

#: AS SEÇÕES QUE O `apply` ESCREVE PELO CONTROLLER, e são as duas que o
#: `apply_output_defaults` leva na mesma volta. Elas existem como conjunto
#: porque o relatório de ativação precisa nomeá-las: gatilho e luz são escritos
#: direto no controller (e não por applier injetado), então, sem esta linha,
#: nunca apareceriam no relatório quando dessem CERTO — a queixa dela sobre a
#: aba Gatilhos, medida em 22/08.
#:
#: O NOME MUDOU COM A DECISÃO: ele dizia "as categorias silenciadas no apply",
#: de quando o conjunto respondia *"o que a trava manual cala aqui"*. Ele responde outra
#: pergunta desde 14/09 — *"o que este método escreve"* —, e um nome que descreve
#: um mecanismo que saiu é a forma mais barata de a próxima pessoa reintroduzi-lo.
_SECOES_DA_SAIDA = frozenset({"trigger", "led"})

#: ELO-MUDO-02 (23/08/2026): do que o CONTROLLER respondeu para o que o
#: RELATÓRIO diz. São dois vocabulários e eles não são o mesmo: o
#: `core.controller.ResultadoDeSaida` conta o que aconteceu com os BYTES
#: (`escreveu`/`registrado`/…); o relatório de ativação conta o que aconteceu
#: com a SEÇÃO do perfil, no dialeto `aplicado`/`adiado_*`/`ignorado_*`/
#: `falhou_*` que a janela, o `doctor` e o journal já leem.
#:
#: A tradução que importa é `registrado` → `adiado_sem_controle`: mesa vazia
#: não é fracasso nem sucesso. O `_desired_default` do backend guardou o pedido
#: e o hotplug o aplica quando um controle chegar — dizer `ignorado_*` ali
#: mentiria para o outro lado, prometendo que nada vai acontecer.
#:
#: Resposta ausente (`None`) NÃO está no mapa de propósito: é "este backend não
#: sabe dizer", e a leitura honesta continua sendo `aplicado` — a mesma
#: disciplina do `_estado_da_secao` logo abaixo.
_RESULTADO_PARA_RELATORIO: dict[str, str] = {
    "escreveu": "aplicado",
    "registrado": "adiado_sem_controle",
    "falhou": "falhou_escrita",
    "sem_alvo": "ignorado_sem_alvo",
    "nada_a_fazer": "ignorado_sem_pedido",
}


# --- O-FREESTYLE-E-UMA-CAMADA-SO-01 (28/09/2026) — quem decide qual perfil vale
# Ela, 27/09 à tarde: *«O freestyle nao deveria se comportar como  (noqa-acento: citação)
# qualquer outro perfil na interface? So que quando ele tivesse ativado ele
# subiria a prioridade em tudo?»* — e à noite: *«Aperto o botão do freestyle e o
# jogo que eu tiver jogando vai ter essa config independente do perfil do
# jogo.»*  (noqa-acento: citação literal dela)
#
# `D-2709-O-FREESTYLE-E-UM-PERFIL-QUE-MANDA`, que revoga a
# `D-2409-COM-O-FREESTYLE-O-JOGO-ENTRA-POR-CIMA` (o cadeado que cedia a todo
# perfil de jogo, LOCK-CEDE-01).
#
# UM LUGAR SÓ DECIDE, e é este bloco. Ligado, o Freestyle é o perfil ativo, e
# `ProfileManager.activate` RECUSA qualquer outro pedido que não venha da mão
# dela — autoswitch, lançamento, restore do boot, saída do Modo Nativo. Os
# chamadores perguntam antes (`o_freestyle_manda`) para não gastar a ativação;
# a recusa dentro do `activate` é o que garante que um caminho novo, que
# esqueça de perguntar, também não passa por cima.
#
# O GESTO DELA É O ÚNICO QUE MUDA ISSO: ativar à mão o Freestyle o liga SEMPRE,
# e ativar à mão outro perfil o desliga. O botão «Modo Freestyle» e o «Ativar»
# da aba Perfis são o mesmo gesto.
#
# NOTA DATADA — 01/10/2026, `D-2909-O-HEFESTO-ABRE-NA-ESCOLHA-DELA`. Aqui dizia
# que reativar o Freestyle que já vale não mudava o modo: as abas reativavam o
# perfil ativo a cada clique que grava, e o Freestyle desligado era o perfil de
# fora do jogo. As duas premissas caíram: o gravar-e-reaplicar passou ao
# `profile.reaplicar`, que não é escolha, e o Freestyle desligado não vale em
# lugar nenhum — o `activate` o recusa por toda origem que não é a mão dela
# (`OFreestyleDesligadoError`, logo abaixo). Com isso o chip («Perfil ativo»)
# e o botão leem a mesma coisa por construção.


class OFreestyleMandaError(RuntimeError):
    """Um caminho automático pediu outro perfil com o Freestyle ligado."""


class OFreestyleDesligadoError(RuntimeError):
    """Um caminho que não é a mão dela pediu o Freestyle com o modo desligado.

    Item 6 da `D-2909-O-HEFESTO-ABRE-NA-ESCOLHA-DELA`: o Freestyle desligado
    nunca é o `active_profile`. A guarda mora no `activate` (e no `reaplicar`,
    que roda a mesma cadeia) para valer em todo caminho, inclusive os que
    ninguém listou — o rodapé, o «voltar à de ontem» e a CLI foram três.
    """


def e_o_freestyle(nome: object) -> bool:
    """O nome aponta o Freestyle? Pelo slug, que é a identidade do arquivo."""
    from hefesto_dualsense4unix.profiles.loader import SLUG_DO_PADRAO
    from hefesto_dualsense4unix.profiles.slug import mesmo_slug

    return isinstance(nome, str) and mesmo_slug(nome, SLUG_DO_PADRAO)


def os_perfis_de_escolher(perfis: Iterable[Any]) -> list[Any]:
    """A lista que se oferece para ESCOLHER: todos os perfis, menos o Freestyle.

    A ordem dela de 02/10/2026: o Freestyle não aparece como perfil em seletor
    nenhum, ligado ou desligado — ele é o botão «Modo Freestyle» da aba Jogar.
    O arquivo continua na pasta dos perfis (é onde as abas gravam com o botão
    aceso), e quem precisa dele pelo nome o abre pelo nome; o que sai é a
    oferta. Quem pergunta: a aba Perfis, o `profile.list` do daemon (a bandeja,
    a TUI e o `doctor` leem dele) e o `profile list` da CLI.
    """
    return [p for p in perfis if not e_o_freestyle(getattr(p, "name", None))]


def o_freestyle_manda(store: object | None) -> bool:
    """O Modo Freestyle está ligado agora? Só o `True` literal do store conta.

    A memória é carregada do disco no boot (`lifecycle.Daemon.run`) e todo
    escritor passa por `ligar_o_freestyle`, que grava as duas juntas. Um dublê
    sem o atributo responde `False`: sem evidência, o comportamento de sempre.
    """
    return getattr(store, "freestyle_ligado", False) is True


def ligar_o_freestyle(store: object | None, ligado: bool) -> None:
    """O ÚNICO escritor do Modo Freestyle: a memória e o disco, juntos.

    Nunca levanta — quem chama é a ativação de um perfil, e o disco cheio não
    pode desfazer o perfil que ela escolheu. O espelho da escolha
    (`active_profile.txt`) acompanha: ligado, ele diz o Freestyle; desligado,
    o último perfil que ela ativou.
    """
    from hefesto_dualsense4unix.utils.session import (
        espelhar_a_escolha,
        save_freestyle_ligado,
    )

    antes = o_freestyle_manda(store)
    setter = getattr(store, "set_freestyle_ligado", None)
    if callable(setter):
        setter(bool(ligado))
    save_freestyle_ligado(bool(ligado))
    with contextlib.suppress(Exception):
        espelhar_a_escolha()
    if antes != bool(ligado):
        logger.info("freestyle_ligado" if ligado else "freestyle_desligado")


# --- A TROCA À MÃO FICA ATÉ UM EVENTO (01/10/2026) ---------------------------
# A medida (a) do tema «Freestyle definitivo»: a ativação à mão fica até ELA
# trocar, um jogo com perfil abrir, ou o jogo dela fechar — nunca cai calada por
# troca de janela nem por tempo. Medido no diário dela de 29/09: às 17h30min25
# ela ativou o Avatar Legends na aba Perfis, e às 17h31min19 o autoswitch o
# trocou pelo terminal em foco; o que segurava a escolha era o `manual_profile_
# lock` de 30 s (`daemon/state_store.MANUAL_PROFILE_LOCK_SEC`), que expira
# sozinho e sem linha no diário.
#
# O mecanismo é o mesmo do store, e muda o PRAZO: a ativação à mão arma a trava
# sem prazo, e quem a solta é um evento, sempre com uma linha
# (`trava_da_troca_a_mao_solta motivo=…`). Os eventos e quem os vê:
#   - outra ativação à mão — rearma (o gesto dela é a troca);
#   - o lançamento de um jogo com perfil — `ProfileManager._ativar` com a
#     origem `launch`;
#   - outro jogo com perfil em foco, ou o jogo que estava em cena fechando — o
#     `AutoSwitcher` (`profiles/autoswitch.py`), que é quem vê a janela;
#   - o botão «Modo Freestyle» desligado — o `freestyle.set`, que devolve a
#     escolha dela na hora.


def armar_a_trava_da_mao(store: object | None) -> None:
    """Arma a trava da troca à mão, sem prazo. Nunca levanta."""
    marcar = getattr(store, "mark_manual_profile_lock", None)
    if callable(marcar):
        with contextlib.suppress(Exception):
            marcar(math.inf)


def soltar_a_trava_da_mao(store: object | None, motivo: str, **contexto: object) -> bool:
    """Solta a trava da troca à mão, com a linha no diário. Devolve se estava armada.

    Uma trava já solta não escreve nada: a linha é o evento, e um tique a 2 Hz
    não pode repeti-la.
    """
    import time as _time

    ativa = getattr(store, "manual_profile_lock_active", None)
    marcar = getattr(store, "mark_manual_profile_lock", None)
    if not callable(ativa) or not callable(marcar):
        return False
    try:
        if not ativa(_time.monotonic()):
            return False
        marcar(0.0)
    except Exception:
        return False
    logger.info("trava_da_troca_a_mao_solta", motivo=motivo, **contexto)
    return True


@dataclass
class ProfileManager:
    controller: IController
    store: StateStore = field(default_factory=StateStore)
    # FEAT-KEYBOARD-PERSISTENCE-01: referência opcional ao device virtual.
    # Quando presente, `activate()` propaga o `key_bindings` resolvido para
    # o device. Typing "Any" para evitar ciclo de import com integrations.
    keyboard_device: object | None = None
    # FEAT-POINT-AND-CLICK-01 (fix A-06/A8): provider LAZY do device de teclado.
    # O manager é criado no boot ANTES de o keyboard subir (lifecycle sobe
    # IPC/autoswitch primeiro) e o device é anulado/recriado em disconnect e
    # reload — capturar a referência eager congela `None` para sempre. Os
    # callsites injetam `lambda: getattr(daemon, "_keyboard_device", None)`;
    # `apply_keyboard` resolve o provider a cada ativação. Quando presente,
    # tem precedência sobre `keyboard_device` (mantido para backcompat).
    keyboard_device_provider: Callable[[], object | None] | None = None
    # FEAT-ACOES-DE-BOTAO-01 (01/09/2026): provider LAZY do device de MOUSE,
    # pelo qual `apply_button_actions` empurra o que cada botão faz. É LAZY pela
    # mesma razão escrita acima para o teclado — o device nasce depois do
    # manager e é recriado a cada liga/desliga da emulação, então capturar a
    # referência eager congela `None` para sempre.
    # None = perfil sem quem atender; a ativação ignora a seção e DIZ isso no
    # relatório, que é diferente de "aplicou".
    mouse_device_provider: Callable[[], object | None] | None = None
    # ONDA5-06-01 (06/09/2026): O CANAL DO BOTÃO PS, que é o terceiro destino de
    # `button_actions` e o único que não é device. Recebe o token que o perfil
    # deu ao PS (`None` = o perfil não opinou, vale o degrau da máquina) e o
    # guarda EM MEMÓRIA no subsistema de hotkey, que é quem atende o `ps_solo`.
    #
    # POR QUE EMPURRAR E NÃO DEIXAR O CALLBACK LER: o `_on_ps_solo` roda inline
    # no poll loop, e o comentário dele proíbe trabalho bloqueante ali com um
    # número medido — um `pgrep` travava input, IPC e co-op por até 2 s.
    # `daemon.store.active_profile` devolve só o NOME; carregar o perfil dali
    # seria disco dentro do laço. Quem já leu o perfil é esta classe.
    #
    # NÃO SE CHAMA `*_applier` DE PROPÓSITO: os appliers são a lista fechada de
    # `APPLIERS_DO_DAEMON`, conferida contra os campos deste dataclass por
    # `tests/unit/test_a_fabrica_do_gerente_e_a_unica_lista_de_appliers.py`. Este
    # é um canal `lambda`, resolvido pela fábrica, da mesma família dos dois
    # providers acima — e pela mesma razão deles não entra naquela lista.
    ps_action_sink: Callable[[str | None], object] | None = None
    # FEAT-POINT-AND-CLICK-01: applier da seção `mouse` do perfil. Os callsites
    # injetam `daemon.set_mouse_emulation` (retorna bool — por isso o retorno é
    # `object`, não `None`). Assinatura: (enabled, speed, scroll_speed) mais o
    # `origin=` por keyword (R-03: o applier precisa saber se a ativação é gesto
    # manual dela — que fura o lock — ou automática). `Callable[..., object]`
    # pelo mesmo motivo dos outros: a assinatura tem keyword-only.
    # None = seção mouse do perfil é ignorada (CLI/testes sem daemon).
    mouse_applier: Callable[..., object] | None = None
    # FEAT-POINT-AND-CLICK-01: applier da supressão de emulação (modo-jogo)
    # por perfil. Os callsites injetam `daemon.apply_profile_suppression`, que
    # concentra a política (origem perfil vs. toggle manual + lock de 30s).
    # Recebe `profile.suppress_desktop_emulation` a cada ativação, mais o
    # `profile=` por keyword (R-02: o applier precisa saber se quem mandou tem
    # opinião ou é um catch-all).
    suppression_applier: Callable[..., object] | None = None
    # FEAT-PROFILE-MODE-01: applier da seção `mode` do perfil (nativo/gamepad/
    # desktop + co-op). Os callsites injetam `daemon.apply_profile_mode` —
    # recebe `profile.mode` (inclusive None: perfil sem opinião reverte só modo
    # ligado por OUTRO perfil) mais o `profile=` por keyword (R-02).
    # None = seção ignorada (CLI/testes sem daemon).
    mode_applier: Callable[..., object] | None = None
    # FEAT-RUMBLE-POLICY-PROFILE-01: applier da política de rumble do perfil
    # (seção `rumble.policy`/`rumble.custom_mult`). Os callsites injetam
    # `daemon.apply_profile_rumble_policy` — recebe (policy, custom_mult) a
    # cada ativação, inclusive (None, None) para perfil sem opinião (reverte
    # só política aplicada por OUTRO perfil; política manual fica), mais o
    # `origin=` por keyword (R-03). None = seção ignorada (CLI/testes sem
    # daemon).
    # PERFIL-REESCRITO-NA-PARTIDA-01 (05/08): e o `profile=` por keyword, como
    # `suppression_applier`/`mode_applier` — é o que permite ao applier recusar
    # a reversão pedida por um catch-all (R-02), a guarda que faltava só neste.
    rumble_policy_applier: Callable[..., object] | None = None
    # SPRINT-GAME-RUMBLE-01: applier da seção `rumble.passthrough` do perfil.
    # Os callsites injetam `daemon.apply_profile_rumble_passthrough` — recebe o
    # bool a cada ativação. passthrough=True (default de TODO perfil) solta o
    # rumble FIXADO pela GUI (rumble_active=None), devolvendo a vibração ao JOGO;
    # sem isto, testar os motores na GUI ("Aplicar"/"Parar") deixava o rumble
    # travado e o FF do jogo era ignorado mesmo com a máscara certa. None =
    # seção ignorada (CLI/testes sem daemon).
    rumble_passthrough_applier: Callable[[bool], None] | None = None
    # SOM-02/E4: applier da seção `speaker` do perfil (volume do alto-falante
    # e do fone do controle). Assinatura: `(volume: int, muted: bool, *,
    # uniq: str | None = None, origin: str)` — o par SEMPRE explícito, nunca
    # um `speaker.set` sem `volume` (armadilha 1 da sprint: chamada sem
    # volume toma a posse e manda ZERO).
    #
    # DIFERENÇA deliberada em relação a `mode_applier`/`rumble_policy_applier`,
    # que recebem SEMPRE a seção (inclusive None, para reverter o que outro
    # perfil ligou): aqui perfil sem a seção NÃO chama o applier. Reverter
    # áudio custaria tomar a posse dos bytes de volume por um perfil que não
    # pediu nada — o hábito que produziu "a config que eu deixo nunca é
    # respeitada". Sem opinião é silêncio, não ordem.
    #
    # None = seção ignorada (CLI/testes sem daemon).
    speaker_applier: Callable[..., object] | None = None
    # PERFIL-GUARDA-O-MIC-01 (18/08/2026): applier da seção `mic` do perfil.
    # Assinatura: `(volume: int | None, muted: bool | None, *, uniq: str | None
    # = None, origin: str)`. Pedido dela depois de o microfone ficar mudo e o
    # FICTICIO04 não ouvir nada: *"temos que salvar isso no perfil sempre"*.
    #
    # Mesmo contrato do `speaker_applier` (e não o do `mode`): perfil SEM a
    # seção não chama o applier. Sem opinião é silêncio, não ordem.
    #
    # A DIFERENÇA que este eixo tem e o alto-falante não: `muted` é o mudo do
    # FIRMWARE, o mesmo que apaga a luz vermelha do microfone — e ele é do
    # CONTROLE, não do perfil (O-MUDO-E-DO-CONTROLE-01): só o replug o leva,
    # com o valor do dono. A guarda está em `apply_mic`.
    #
    # None = seção ignorada (CLI/testes sem daemon).
    mic_applier: Callable[..., object] | None = None
    # R-21: última `wm_class` de jogo cujo veto ao catch-all já foi logado. O
    # `select_for_window` roda a 2 Hz (poll do autoswitch): sem esta chave o
    # veto viraria ~7 mil linhas/hora no journal enquanto ela joga.
    _ultimo_veto_catch_all: str | None = field(default=None, repr=False)
    # EMPATE-01 (sprint 27/07): último empate já registrado no journal, como
    # `(wm_class, nome do vencedor)`. Mesma razão do `_ultimo_veto_catch_all`
    # acima: a seleção roda a 2 Hz e o empate medido no disco dela é
    # PERMANENTE (três catch-all em prioridade 0), então logar sem dedup
    # viraria ~7 mil linhas por hora no journal enquanto ela joga.
    _ultimo_empate_logado: tuple[str, str] | None = field(default=None, repr=False)

    def list_profiles(self) -> list[Profile]:
        return load_all_profiles()

    def get(self, name: str) -> Profile:
        return load_profile(name)

    def create(self, profile: Profile) -> None:
        save_profile(profile)
        logger.info("profile_created", name=profile.name)

    def delete(self, name: str) -> None:
        delete_profile(name)
        active = self.store.active_profile
        # BUG-PROFILE-DELETE-ACTIVE-SLUG-01: `activate()` grava o DISPLAY NAME em
        # `active_profile`, mas `delete()` aceita slug OU display name. Comparar
        # as strings cruas deixava o active "preso" quando o delete vinha por
        # slug (ex.: active="Ação", name="acao" — slugs iguais, strings não).  # (noqa-acento)
        # Normalizamos AMBOS via slugify antes de comparar.
        if active is not None and self._refers_same_profile(active, name):
            self.store.set_active_profile(None)
        # Sem o arquivo, o Modo Freestyle ligado seguraria o produto sem perfil
        # nenhum: toda ativação automática seria recusada, para sempre.
        if e_o_freestyle(name):
            ligar_o_freestyle(self.store, False)
        # Item 9 da `D-2909-O-HEFESTO-ABRE-NA-ESCOLHA-DELA`: apagar o perfil que
        # ela escolheu leva a «sem escolha», e não a um nome que o boot não acha.
        from hefesto_dualsense4unix.utils.session import esquecer_a_escolha

        esquecer_a_escolha(name)
        logger.info("profile_deleted", name=name)

    @staticmethod
    def _refers_same_profile(active: str, name: str) -> bool:
        """True se `active` e `name` apontam para o mesmo perfil (compara slugs).

        O arquivo já foi removido por `delete_profile`, então NÃO dependemos do
        disco: `slugify` roda sobre as strings em memória. Tolera nomes exóticos
        que não produzem slug (ValueError) caindo na comparação literal — assim
        um active sem slug ainda é limpo quando o delete vem com a mesma string.
        """
        from hefesto_dualsense4unix.profiles.slug import slugify

        try:
            return slugify(active) == slugify(name)
        except ValueError:
            return active == name

    def activate(
        self,
        name: str,
        *,
        origin: str = "manual",
        relatorio: dict[str, str] | None = None,
    ) -> Profile:
        """Carrega, aplica triggers + LEDs + teclado + emulação e marca como ativo.

        PERFIL-03 (autoload): `origin` separa o GESTO MANUAL da usuária das
        ativações automáticas — o bug provado do sprint era o autoswitch
        reescrever `session.json` a cada troca de janela, e o boot restaurar
        "Navegação" em vez da escolha dela. Valores:

          - ``"manual"`` (default) — profile.switch via IPC (GUI/CLI/bandeja/
            TUI) e o ciclo por hotkey (PS+D-pad): É a escolha dela → grava
            pelo dono (`utils.session.gravar_a_escolha`), decide o Modo
            Freestyle e arma a trava da troca à mão (ver o bloco antes da
            classe).
          - ``"autoswitch"`` — troca automática por janela em foco: aplica e
            marca ativo, mas NÃO grava a escolha.
          - ``"launch"`` — o lançamento de um jogo com perfil: idem, e solta a
            trava da troca à mão (o jogo com perfil abriu).
          - ``"system"`` — restore de boot e de reconexão, saída do Modo
            Nativo e o botão desligado: idem, o sistema devolvendo a escolha
            não é escolha nova.

        O default "manual" é deliberado: um caller novo que esqueça o
        parâmetro preserva o comportamento histórico (gravar), nunca
        silencia um gesto real da usuária. NÃO confundir com o `origin`
        do latch de `start_gamepad_emulation` ("manual"/"profile") — são
        contratos distintos.

        R-03 (auditoria 23/07): o `origin` também SEGUE até os appliers de
        emulação — é lá que ele decide se o lock de gesto manual (30 s) é
        furado (ativação manual dela) ou vira pendência de retry (autoswitch).
        `relatorio`, quando passado, é preenchido com `seção → estado`
        (`"aplicado"`, `"adiado_lock_manual"`, `"ignorado_*"`, `"falhou"`) para
        quem precisa contar a verdade — hoje o `profile.switch` do IPC. É um
        out-param em vez de estado no manager de propósito: sem ele, o
        resultado de uma ativação disparada pela hotkey (thread do executor)
        poderia ser lido como se fosse o de outra.
        """
        return self._ativar(
            name, origin=origin, relatorio=relatorio, e_a_escolha=origin == "manual"
        )

    def reaplicar(
        self,
        name: str,
        *,
        relatorio: dict[str, str] | None = None,
    ) -> Profile:
        """O perfil inteiro de novo aos controles, sem virar a escolha dela.

        O-APLICAR-E-A-ATIVACAO-SAO-UMA-SO-01 (01/10/2026). O «Aplicar» mandava
        `profile.apply_draft` (o `DraftApplier`), que leva menos da metade do
        perfil: ficavam de fora o volume e o ganho do microfone, os sensores, a
        máscara, a mira, o modo e a política de vibração. Agora ele roda a
        MESMA cadeia da ativação, com todas as camadas.

        Os appliers recebem a origem `manual`: o «Aplicar» é gesto dela
        (`D-A-MASCARA-POR-CONTROLE-VALE-NO-APLICAR`), e com o jogo na
        autoridade a R-04 vale igual à da ativação. O que ele NÃO faz é o que
        só a escolha faz: não grava o `session.json` nem o
        `active_profile.txt`, não mexe no Modo Freestyle e não arma a trava da
        troca à mão (essa é do handler do `profile.switch`).
        """
        return self._ativar(name, origin="manual", relatorio=relatorio, e_a_escolha=False)

    def apagar_o_freestyle(
        self,
        name: str | None,
        *,
        origin: str = "system",
        relatorio: dict[str, str] | None = None,
    ) -> Profile | None:
        """O botão «Modo Freestyle» apagado: o perfil que volta, e o modo desliga.

        `D-2909-O-HEFESTO-ABRE-NA-ESCOLHA-DELA`, item 3: desligar o botão
        devolve a escolha dela na hora (`origin="system"`), ou o jogo vivo por
        cima (`origin="launch"`), sem que nenhum dos dois vire a escolha. Sem
        nada a devolver (`name` vazio), o estado é «sem escolha» (item 10):
        nenhum perfil ativo, e o controle fica com o que já tinha. O próprio
        Freestyle como `name` é «sem escolha» também: ele não volta quando o
        botão apaga (item 6).

        A ORDEM é a da invariante: o perfil que volta entra com o modo ainda
        ligado, e o modo desliga depois — o retrato do meio diz «outro perfil,
        modo ligado», nunca «Freestyle, modo desligado». Se a cadeia falhar, o
        botão apaga mesmo assim, em «sem escolha»: um botão que não apaga ao
        ser clicado é o defeito que esta casa chama de «diz aplicado sem mudar
        nada».
        """
        if name and not e_o_freestyle(name):
            try:
                return self._ativar(
                    name, origin=origin, relatorio=relatorio,
                    e_a_escolha=False, apagando_o_freestyle=True,
                )
            except Exception as exc:
                logger.warning("freestyle_apagado_sem_o_perfil_que_volta",
                               name=name, err=str(exc))
        self.store.set_active_profile(None)
        ligar_o_freestyle(self.store, False)
        return None

    def _ativar(
        self,
        name: str,
        *,
        origin: str,
        relatorio: dict[str, str] | None,
        e_a_escolha: bool,
        apagando_o_freestyle: bool = False,
    ) -> Profile:
        """A cadeia única da ativação e do «Aplicar». Ver :meth:`activate`.

        `apagando_o_freestyle`: o botão desligado devolve outro perfil com o
        modo ainda ligado; a cadeia roda, o perfil entra, e SÓ ENTÃO o modo
        desliga — nenhum retrato pega o Freestyle sem o modo (ver
        :meth:`apagar_o_freestyle`).
        """
        manda = o_freestyle_manda(self.store)
        # O-FREESTYLE-E-UMA-CAMADA-SO-01: com o Freestyle ligado, só a mão dela
        # troca de perfil. Ver o bloco antes desta classe. O «Aplicar» não é
        # escolha: com o Freestyle ligado ele só reaplica o próprio Freestyle.
        if not e_a_escolha and manda and not apagando_o_freestyle and not e_o_freestyle(name):
            logger.info("perfil_recusado_o_freestyle_manda", pedido=name, origin=origin)
            raise OFreestyleMandaError(
                f"o Modo Freestyle está ligado: {name!r} não entra por {origin!r}"
            )
        # D-2909, item 6: o Freestyle desligado nunca é o perfil ativo. Só a mão
        # dela o põe, e pondo-o liga o modo (logo abaixo).
        if not e_a_escolha and not manda and e_o_freestyle(name):
            logger.info("perfil_recusado_o_freestyle_desligado", pedido=name, origin=origin)
            raise OFreestyleDesligadoError(
                f"o Modo Freestyle está desligado: {name!r} não entra por {origin!r}"
            )
        # O-QUE-E-DO-COMPUTADOR-NAO-MUDA-COM-O-JOGO-01: aplica-se a VISTA, o
        # perfil por cima do padrão do computador. O disco não muda.
        profile = o_que_vale(load_profile(name))
        # PERFIL-REESCRITO-NA-PARTIDA-01, item 4: o `relatorio` desce até o
        # `apply` para as categorias travadas na mão entrarem nele — ver lá.
        self.apply(profile, origin=origin, relatorio=relatorio)
        self.apply_keyboard(profile, relatorio=relatorio)
        self.apply_button_actions(profile, relatorio=relatorio)
        self.apply_remapeamento(profile, relatorio=relatorio)
        self.apply_movimento(profile, relatorio=relatorio)
        self.apply_emulation(profile, origin=origin, relatorio=relatorio)
        # O modo liga ANTES de o perfil virar o ativo: nenhum retrato pega o
        # Freestyle com o botão apagado (item 6 da decisão).
        if e_a_escolha and e_o_freestyle(profile.name):
            ligar_o_freestyle(self.store, True)
        self.store.set_active_profile(profile.name)
        if apagando_o_freestyle:
            ligar_o_freestyle(self.store, False)
        reaplicacao = origin == "manual" and not e_a_escolha
        self.store.bump("profile.reaplicado" if reaplicacao else "profile.activated")
        logger.info(
            "perfil_reaplicado" if reaplicacao else "profile_activated",
            name=profile.name,
            priority=profile.priority,
            origin=origin,
        )
        if e_a_escolha:
            from hefesto_dualsense4unix.utils.session import gravar_a_escolha

            # O gesto dela decide o Modo Freestyle: o «Ativar» do Freestyle o
            # liga (acima, antes do `set_active_profile`), o de qualquer outro
            # perfil o desliga. A escolha se grava pelo dono, que deixa o
            # `last_profile` intacto quando ela escolhe o Freestyle.
            if not e_o_freestyle(profile.name):
                ligar_o_freestyle(self.store, False)
            gravar_a_escolha(profile.name)
            armar_a_trava_da_mao(self.store)
        elif origin == "launch":
            soltar_a_trava_da_mao(
                self.store, "lancamento_de_jogo_com_perfil", perfil=profile.name
            )
        # FEAT-COSMIC-NOTIFICATIONS-01: opt-in via env var
        # `HEFESTO_DUALSENSE4UNIX_DESKTOP_NOTIFICATIONS=1`. Sem isso, no-op.
        # O «Aplicar» não troca de perfil, e não avisa.
        if reaplicacao:
            return profile
        try:
            from hefesto_dualsense4unix.integrations.desktop_notifications import (
                notify_profile_activated,
            )
            notify_profile_activated(profile.name)
        except Exception:
            pass
        return profile

    def apply(
        self,
        profile: Profile,
        *,
        origin: str = "auto",
        relatorio: dict[str, str] | None = None,
    ) -> None:
        """Aplica triggers e LEDs do perfil em TODOS os controles (sem marcar ativo).

        PERFIL-01 (4P-01): a seção global vai por `apply_output_defaults` —
        broadcast REAL que IGNORA o seletor de alvo da GUI. Os setters
        clássicos respeitam o seletor, então ativar um perfil com um alvo
        selecionado (manual OU via autoswitch, que passa pela MESMA cadeia
        `activate()` → `apply()`) atingia SÓ o alvo — bug provado do sprint.
        O brilho passa pelo MESMO caminho de escala do histórico
        (`LedSettings.apply_brightness`, paridade com `apply_led_settings`).

        Na sequência, a ativação republica a CAMADA DO PERFIL no mapa de
        overrides por-controle (`reset_profile_overrides`): nada do perfil
        anterior ressuscita num replug sob o perfil novo. PERFIL-04: as
        entradas de `profile.controllers` (mapa por-MAC no JSON) entram na
        camada — controle conectado recebe na hora, desconectado fica
        REGISTRADO no mapa em memória do backend (o hotplug o aplica quando
        ele chegar; é o teste de fogo do PERFIL-05c). O brilho do override
        escala pelo MESMO caminho da seção global.

        R-20 (auditoria 23/07) — por que CAMADA e não substituição do mapa:
        `reset_output_overrides` trocava o mapa por-uniq INTEIRO, e o
        autoswitch ativa perfil a CADA troca de janela. Resultado medido no
        achado C5: o ajuste por-controle que ela acabava de fazer na GUI era
        apagado segundos depois — "as configs que eu faço não impactam
        controle a controle". Agora a ativação substitui só o que é do perfil
        e cede o campo que a usuária ajustou na mão.

        O `origin` é o botão de soltar dessa precedência: ativação MANUAL
        (ela escolhendo o perfil na GUI/CLI) é gesto mais novo que o slider
        que ela arrastou antes, então limpa a camada da usuária; ativação
        automática (autoswitch, restore de boot) nunca limpa — é dela que a
        camada precisa se defender. Default `"auto"` de propósito: caller
        novo que esqueça o parâmetro PRESERVA o ajuste dela (o erro seguro).

        Backends sem a API de camadas (FakeController e dublês de teste) caem
        no caminho histórico (`reset_output_overrides` + `apply_output_for`),
        que continua correto para quem não tem estado por-controle.

        COR-03: a ativação também configura o estado do AUTOMÁTICO (cores por
        controle) no registro de identidade — `enabled` vem de
        `profile.leds.auto_player_colors` (perfil sem seção `leds` no JSON
        valida com `LedsConfig()` → auto ON, o default do campo) e o brilho
        vigente de `profile.leds.lightbar_brightness` (a cor automática é
        escalada pelo MESMO brilho do global — D11). O provider injetado no
        backend consulta esse estado a cada resolução; a escrita física dos
        conectados acontece pelos broadcasts/reasserts desta mesma ativação.

        Mic-LED fica de fora por decisão deliberada
        (AUDIT-FINDING-PROFILE-MIC-LED-RESET-01): jamais colateral de
        profile switch.
        """
        # PERFIL-MANUAL-VENCE-01 (pedido da mantenedora, 23/07: "o ficticio07
        # deveria ser trava manual também").
        #
        # Até aqui, o perfil do JOGO limpava as três categorias de override
        # manual e reescrevia tudo. Isso está certo para o MODO (ela precisa do
        # gamepad+co-op para jogar Ficticio07 a 4) e ERRADO para a aparência: a
        # cor/gatilho/rumble que ela acabou de ajustar sumia ao abrir o jogo —
        # a queixa "a config que eu deixo nunca é respeitada".
        #
        # Os eixos são independentes e passam a ser tratados assim: o `mode`
        # continua aplicando sempre (é o que faz o jogo funcionar); as seções
        # que ela travou NA MÃO sobrevivem à ativação.
        #
        # Categoria travada = ela mexeu e o daemon carimbou
        # (`mark_manual_trigger_active`). Trocar de perfil pela GUI limpa as
        # TRÊS categorias — então isso NÃO é um estado do qual ela não consiga
        # sair. ABAS-05 (25/07): o `trigger.reset` (botão "Desligar" da aba
        # Gatilhos) também solta, mas SÓ a categoria "trigger"; antes soltava
        # as três, e desligar um gatilho reabria a troca automática para
        # reescrever a cor que a aba Lightbar tinha acabado de aplicar.
        # R-20: gesto MANUAL de trocar de perfil solta a camada por-controle
        # da usuária (ver a docstring). É o único caminho que a solta, e é o
        # que impede a precedência "manual vence perfil" de virar estado preso.
        if origin == "manual":
            soltar = getattr(self.controller, "clear_user_output_overrides", None)
            if callable(soltar):
                soltar()

        # O MODO ECONOMIA — O-MODO-ECONOMIA-POR-CONTROLE-01 (25/09/2026). Daqui
        # para baixo, a luz, o gatilho e a vibração saem da VISTA do perfil com
        # a economia já posta: a mesa em «Bateria longa» põe o teto na seção
        # global (e, por ela, em todo controle, inclusive o que chegar depois),
        # e o controle que ligou a sua o põe só nele. A vista é memória: o
        # disco continua guardando o que ela escolheu, e desligar a economia
        # devolve tudo na próxima ativação. Ver `_perfil_na_economia`.
        profile = _perfil_na_economia(
            profile, economia_da_mesa(), controles_em_economia()
        )
        left = build_from_name(profile.triggers.left.mode, profile.triggers.left.params)
        right = build_from_name(profile.triggers.right.mode, profile.triggers.right.params)
        settings = _to_led_settings(profile.leds)
        effective = settings.apply_brightness(settings.brightness_level)
        # O PRETO NÃO É COR — 22/09/2026, ordem dela. A pergunta vai à cor
        # ESCOLHIDA (antes do brilho): depois dele, um `lightbar_brightness`
        # em 0.0 também é preto, e ali o apagado é o que ela pediu. Ver
        # `led_control.cor_escolhida`.
        cor_do_global = cor_escolhida(settings.lightbar)
        self._configure_auto_player_colors(profile)
        # O PERFIL APLICA TUDO — decisão dela, 14/09/2026
        # (`D-1409-A-TRAVA-MANUAL-SAI-O-PERFIL-APLICA-TUDO`).
        #
        # Aqui morava o veto da trava manual: `None` no campo do `OutputSpec`
        # para a categoria carimbada, que é como a seção "travada" atravessava
        # a ativação sem escrever byte nenhum. Ele nasceu em 23/07 a pedido
        # dela — *"o ficticio07 deveria ser trava manual também"* — e ela o revogou
        # com estas palavras: *"eu tinha pedido pra remover todas as travas
        # manuais pra esse jogo, madjack e pro ficticio03 e pro wokong"*, *"e pra
        # qualquer outro jogo"*, *"isso nao faz sentido mais."*  # (noqa-acento): dela
        #
        # POR QUE ELA DEIXOU DE FAZER SENTIDO, e a razão é medida: a trava
        # protegia o ajuste da mão dela contra o perfil num mundo em que o
        # ajuste NÃO ia para o perfil. A interface nova grava a cada gesto
        # (decisão dela D1/D2, *"clicar já aplica e já grava"*), então o que ela
        # ajusta JÁ ESTÁ no perfil — e o perfil aplicando é exatamente o que
        # respeita o ajuste dela. A trava passou a proteger o ajuste contra o
        # arquivo que o guarda.
        #
        # O SINTOMA QUE ELA VIU, medido no journal dela em 14/09 às 22:58:34:
        # ela ajustou luz e gatilho pela interface às 22:56, o perfil foi salvo
        # com os dois, e ao abrir o Ficticio07 o `launch_perfil_ativado` trouxe
        # `{'trigger': 'ignorado_trava_manual', 'led': 'ignorado_trava_manual'}`.
        # Para ela isso se lê como *"ao iniciar o jogo ele não carrega o perfil
        # do jogo"* e *"os gatilhos tambem nao tao aplicando"*  # (noqa-acento): dela
        # — e nenhuma das duas frases fala em trava, porque a trava nunca
        # chegou à tela.
        #
        # O QUE CONTINUA PROTEGENDO A ESCOLHA DELA: a trava da troca à mão
        # (`armar_a_trava_da_mao`, no topo deste módulo), que é outro mecanismo
        # — ela guarda a escolha MANUAL DE PERFIL contra o autoswitch até um
        # evento, e não silencia seção nenhuma.
        resultado_da_saida = self.controller.apply_output_defaults(
            OutputSpec(
                trigger_left=left,
                trigger_right=right,
                led=None if cor_do_global is None else effective.lightbar,
                player_leds=settings.player_leds,
                # O BRILHO DAS LUZES DE NÚMERO de todos — o «Todos» do perfil
                # (24/09/2026, `D-2409-AS-LUZES-DE-NUMERO-TEM-TRES-BRILHOS`).
                # Perfil sem o campo valida com o Fraco, e o Hefesto manda no
                # brilho das lâmpadas também quando ninguém escolheu. A
                # exceção é o perfil que já vale aplicado de novo (o «Aplicar»,
                # O-APLICAR-E-A-ATIVACAO-SAO-UMA-SO-01): ver
                # :meth:`_o_todos_das_luzes_vai_cru`.
                player_led_brightness=(
                    degrau_do_brilho_das_luzes(profile.leds.player_led_brightness)
                    if self._o_todos_das_luzes_vai_cru(profile)
                    else None
                ),
            )
        )
        overrides = _controllers_to_specs(profile.controllers, profile.leds)
        # A PROCEDÊNCIA DA COR viaja junto com a cor (08/09/2026) — ver
        # `_controllers_to_procedencias`. Sem ela o backend não sabe se o
        # `#0000FF` do disco é a escolha dela para o número de hoje ou o
        # número de ontem congelado no arquivo.
        procedencias = _controllers_to_procedencias(profile.controllers)
        # R-20 item 2: o brilho por-controle vira ESCALA (aplicada à base do
        # merge), nunca cor materializada — publicado ANTES da camada para o
        # reassert do fim já convergir com ele. O brilho do perfil vai junto:
        # os fatores são relativos a ele, e é com os dois que a regra de cor
        # única desloca o tom no brilho de cada peça
        # (A-BARRA-NAO-ESCURECE-AO-REAPLICAR-01). A queda por `TypeError` é a
        # do `_publicar_camada`: backend de outra árvore ou dublê com a
        # assinatura antiga recebe só os fatores.
        escalas = _controllers_to_led_scales(profile.controllers, profile.leds)
        escalar = getattr(self.controller, "set_led_scales", None)
        if callable(escalar):
            try:
                # A COR DO GLOBAL vai com o brilho (conferência): sem ela, o
                # controle no global sem a paleta saía pela razão, com duas
                # truncagens — o P4 a 30% do trilho `(12,24,54)` voltava
                # `(11,23,53)` a cada perfil reaplicado.
                escalar(
                    escalas or None,
                    brilho_do_perfil=float(profile.leds.lightbar_brightness),
                    cor_do_perfil=cor_do_global,
                )
            except TypeError:
                escalar(escalas or None)
        # POR-UNIDADE-01: a intensidade de vibração por peça segue o MESMO
        # ciclo de vida da escala de brilho — publicada aqui, SUBSTITUINDO o
        # mapa inteiro (perfil sem overrides limpa o que o anterior deixou).
        escalas_rumble = _controllers_to_rumble_scales(
            profile.controllers, getattr(profile, "rumble", None)
        )
        escalar_rumble = getattr(self.controller, "set_rumble_scales", None)
        if callable(escalar_rumble):
            escalar_rumble(escalas_rumble or None)
        publicar = getattr(self.controller, "reset_profile_overrides", None)
        if callable(publicar):
            _publicar_camada(publicar, overrides, procedencias)
        else:
            # Caminho histórico (backend sem camadas): substitui o mapa e
            # escreve um a um. Correto para quem não tem estado por-controle.
            _publicar_camada(
                self.controller.reset_output_overrides, overrides, procedencias
            )
            for uniq, spec in overrides.items():
                _aplicar_com_procedencia(
                    self.controller.apply_output_for,
                    uniq,
                    spec,
                    procedencias.get(uniq, LEGADO),
                )
        # COR-03 (fix de integração, 2026-07-17): o broadcast acima escreve o
        # GLOBAL nos conectados — sem este reassert, a paleta automática só
        # apareceria no próximo replug (boot com controles presentes ficava
        # com a cor global; visto AO VIVO na validação pós-install). Converge
        # o estado físico ao RESOLVIDO por-controle (explícita > auto >
        # global). Getattr defensivo: backends sem o método (fakes) seguem.
        reassert = getattr(self.controller, "reassert_resolved_outputs", None)
        if callable(reassert):
            reassert()
        # ELO-MUDO-01/E2 (22/08/2026): AUSÊNCIA DE NOTÍCIA NÃO É NOTÍCIA.
        #
        # Até aqui o relatório só ganhava chave para as seções que passam por um
        # APPLIER injetado (`mouse`, `suppression`, `mode`, `rumble_policy`,
        # `speaker`, `mic`). O gatilho e a luz são escritos direto no controller,
        # logo acima, e por isso NUNCA apareciam quando davam certo — só quando
        # a trava manual os silenciava.
        #
        # Medido no daemon dela em 22/08, ativando o perfil do Ficticio07 pelo
        # lançamento: `secoes={'suppression': 'aplicado', 'rumble_policy':
        # 'aplicado', 'speaker': 'aplicado'}`. Gatilho e luz tinham sido
        # aplicados naquele mesmo instante e não estão na lista — quem lê conclui
        # que não entraram, que é exatamente a queixa dela sobre a aba Gatilhos.
        #
        # `setdefault` E NÃO ATRIBUIÇÃO, e a razão MUDOU em 14/09/2026 sem que a
        # linha mudasse: ele existia para preservar o `ignorado_trava_manual` que
        # o topo do método escrevia, e nenhuma seção é mais silenciada assim
        # (ver `apply`). Ele fica porque continua certo por outro motivo — quem
        # chegar aqui com a chave já escrita foi mais específico que este laço —,
        # e trocá-lo por atribuição seria apagar essa cerca junto com a trava.
        # As chaves são `trigger` e `led` no singular porque é o vocabulário que o
        # relatório de ativação já fala nos dois lados.
        #
        # ELO-MUDO-02 (23/08/2026): A PALAVRA VEM DO CONTROLLER, NÃO DAQUI.
        #
        # A versão de 22/08 escrevia `"aplicado"` FIXO, e por isso a cura da
        # ELO-MUDO-01 hospedou dentro de si o defeito que ela nomeia. Medido
        # neste repositório com o perfil `Ficticio07` dela e um controller de mesa
        # vazia (a mesma volta que o backend real dá — `_for_each` sem handles
        # loga `output_offline_noop` e retorna):
        #
        #     bytes escritos no aparelho: 0
        #     relatorio: {'led': 'aplicado', 'trigger': 'aplicado'}
        #
        # Zero byte, duas seções dizendo que entraram. Quem lê o journal — a
        # janela, o `doctor`, um agente numa sessão nova — não tem como
        # distinguir isso de uma ativação que funcionou, e foi exatamente essa
        # linha que sustentou um dia inteiro de caça a um defeito de gravação
        # de gatilho que NÃO EXISTE (os 34 perfis dela guardam `triggers`; a
        # medição que dizia o contrário perguntava por `trigger`, no singular).
        #
        # As duas seções compartilham UMA resposta porque compartilham UMA
        # chamada: `apply_output_defaults` escreve gatilho e luz na mesma volta
        # e sobre a mesma mesa. Quando a trava silencia uma delas, o
        # `setdefault` preserva o `ignorado_trava_manual` e a outra fica com o
        # veredito — que é o certo, porque o `OutputSpec` só levou a outra.
        if relatorio is not None:
            palavra = _RESULTADO_PARA_RELATORIO.get(
                resultado_da_saida if isinstance(resultado_da_saida, str) else "",
                "aplicado",
            )
            for categoria in sorted(_SECOES_DA_SAIDA):
                relatorio.setdefault(categoria, palavra)

    def _o_todos_das_luzes_vai_cru(self, profile: Profile) -> bool:
        """O «Todos» das luzes de número vai cru a todo controle nesta ativação?

        O-APLICAR-E-A-ATIVACAO-SAO-UMA-SO-01 (01/10/2026), a regra que o
        `DraftApplier._o_todos_das_luzes` já tinha para o «Aplicar» antigo. O
        `apply_output_defaults` leva o global CRU a todo handle; um controle que
        termina noutro degrau (a palavra dele, ou o Fraco da economia) passaria
        por ele antes do dele, um quadro intermediário (medido na mesa de
        quatro: o P1 no Forte passava por `[2, 0, 0]`). Com o MESMO perfil que
        já vale, o padrão do backend já é este global, e ele fica: cada
        controle recebe o seu pela camada do perfil. Na troca de perfil o
        global novo vai sempre, porque o padrão de antes é de outro perfil.
        `profile` é a vista com a economia posta.
        """
        if not self._refers_same_profile(
            str(getattr(self.store, "active_profile", "") or ""), profile.name
        ):
            return True
        global_ = profile.leds.player_led_brightness
        for override in (profile.controllers or {}).values():
            leds = getattr(override, "leds", None)
            if (
                leds is not None
                and "player_led_brightness" in leds.model_fields_set
                and leds.player_led_brightness != global_
            ):
                return False
        return True

    # `_categorias_travadas` SAIU DAQUI — 14/09/2026,
    # `D-1409-A-TRAVA-MANUAL-SAI-O-PERFIL-APLICA-TUDO`. Ela devolvia as
    # categorias carimbadas no store e tinha TRÊS leitores neste arquivo
    # (`apply`, `apply_speaker`, `apply_mic`); os três deixaram de vetar seção
    # por trava, e um método sem leitor é promessa sem caminho — o defeito que
    # o portão `casa-sabe` desta casa existe para acusar. A razão da decisão
    # está escrita por extenso em `apply`.

    @staticmethod
    def _configure_auto_player_colors(profile: Profile) -> None:
        """Propaga o toggle/brilho do automático ao registro de identidade (COR-03).

        Import lazy do singleton (`get_identity_registry`) de propósito: o
        `ProfileManager` é instanciado em ≥3 lugares (restore de boot,
        hotkey, IPC) e todos precisam configurar o MESMO estado que o
        provider do backend consulta — sem parâmetro novo em cada callsite.
        Best-effort (falha loga debug, não aborta a ativação): CLI/testes
        sem daemon configuram um singleton que ninguém consulta — inócuo e
        sem I/O (`configure` só toca memória).
        """
        try:
            from hefesto_dualsense4unix.daemon.subsystems.identity import (
                get_identity_registry,
            )

            get_identity_registry().configure(
                enabled=bool(profile.leds.auto_player_colors),
                brightness=float(profile.leds.lightbar_brightness),
            )
        except Exception as exc:
            logger.debug("auto_player_colors_configure_falhou", err=str(exc))

    def _empurrar_o_ps(self, profile: Profile) -> None:
        """A escolha do PS, entregue a quem a atende — o callback do `ps_solo`.

        A QUARTA SAÍDA de `core/acoes_de_botao` (:func:`acao_do_ps`), e ela não
        vai a device nenhum: o PS nunca chega à emulação, porque o latch do
        combo (`integrations/hotkey_daemon.py`) o subtrai de `emu_buttons`
        enquanto estiver pressionado. Quem o atende é o `ps_solo`, no release.

        `None` É PARTE DO CONTRATO e não é ausência de chamada: ele diz "o
        perfil não opinou sobre o PS", e é o que devolve o botão ao degrau da
        máquina (`DaemonConfig.ps_button_action`). Um perfil sem `button_actions`
        chega aqui igual, e é por isso que a chamada é antes da saída antecipada.

        Sem `ps_action_sink` (CLI, testes sem daemon) isto é no-op silencioso —
        a mesma disciplina dos dois providers de device.
        """
        empurrar = self.ps_action_sink
        if empurrar is None:
            return
        from hefesto_dualsense4unix.core.acoes_de_botao import acao_do_ps

        try:
            empurrar(acao_do_ps(profile.button_actions))
        except Exception as exc:
            # NÃO DERRUBA A ATIVAÇÃO, e deixa rastro: o PS é um botão entre
            # vinte e dois, e uma exceção aqui levaria junto as luzes, os
            # gatilhos e o resto do perfil dela.
            logger.warning(
                "ps_action_push_failed", profile=profile.name, err=str(exc))

    def apply_button_actions(
        self, profile: Profile, *, relatorio: dict[str, str] | None = None
    ) -> None:
        """Propaga `button_actions` do perfil aos TRÊS destinos (FEAT-ACOES-DE-BOTAO-01).

        Ele é o irmão do `apply_keyboard`, e a diferença é o alcance: aquele
        escreve os nove botões que o teclado virtual conhece; este escreve as
        vinte e duas linhas que a tela mostra, e o
        `core/acoes_de_botao.resolver()` é quem as separa entre o device de
        mouse (`BTN_*`) e o de teclado (`KEY_*` e os tokens virtuais).

        O TERCEIRO DESTINO NÃO É DEVICE (ONDA5-06-01): a linha do botão PS vai
        para o subsistema de hotkey, pelo `ps_action_sink`, porque quem a atende
        é o callback do `ps_solo` — ver :meth:`_empurrar_o_ps`.

        A ORDEM IMPORTA, e ela é: este método roda DEPOIS do `apply_keyboard`.
        Sem `button_actions` no perfil ele não toca em nada — o `None` do campo
        significa "herda o de fábrica", e o de fábrica já é o que os dois
        devices fazem. Com o campo preenchido, ele escreve por cima, e o que
        escreve é o resolvido: um botão nunca fica nos dois devices.

        OS TRÊS ESTADOS DO RELATÓRIO, como no irmão — e "sem device" NÃO é
        "aplicou" nem "falhou". É a tela podendo dizer que a escolha está no
        disco e ainda não pousou em lugar nenhum, que é a verdade quando a
        emulação de mouse está desligada.

        O BOTÃO PS É O TERCEIRO DESTINO (ONDA5-06-01), e ele é empurrado ANTES
        de qualquer saída antecipada — inclusive a do perfil sem
        `button_actions` e a do "sem device de mouse". As duas razões são
        medidas: o PS não passa por device nenhum (quem o atende é o callback do
        `ps_solo`), e um perfil que NÃO opina sobre o PS precisa apagar o que o
        perfil anterior opinou — senão a escolha do perfil de ontem continua
        digitando no perfil de hoje.

        ELE HERDA `key_bindings`, E ESSA É A CURA DE UMA PERDA SILENCIOSA —
        06/09/2026, ONDA3-MOTOR-01. Este método roda DEPOIS do `apply_keyboard`
        e reescreve o conjunto INTEIRO do teclado virtual com o que o
        `resolver()` deriva. Enquanto o `resolver()` não consultava
        `profile.key_bindings`, todo atalho que ela escreveu na janela antiga
        morria na ativação seguinte de qualquer perfil que tivesse
        `button_actions` — sem uma palavra, e com os dois campos continuando a
        aparecer no arquivo dela. Passar o campo é o elo; as três camadas e a
        precedência estão em `core/acoes_de_botao._tabela_efetiva`.

        E ELE DIZ AO DEVICE O QUE FOI CALADO, pela mesma data e pelo mesmo
        motivo: `do_mouse` não distingue "não é do mouse" de "foi calado", e o
        `set_button_actions` reconstruía o d-pad e o tap do de fábrica — seis
        botões em `— Nada —` voltavam a emitir. Quem monta a sacola é
        `core/acoes_de_botao.botoes_calados`.
        """
        self._empurrar_o_ps(profile)
        if profile.button_actions is None:
            # O MOUSE VIRTUAL VOLTA AO DE FÁBRICA (O-QUE-E-DO-COMPUTADOR-NAO-
            # MUDA-COM-O-JOGO-01): sem isto, o mapa do perfil anterior ficava no
            # device. Com a vista, só chega aqui quem nem o jogo nem o
            # computador declararam.
            self._mouse_ao_de_fabrica(profile)
            if relatorio is not None:
                relatorio["button_actions"] = "de_fabrica"
            return

        from hefesto_dualsense4unix.core.acoes_de_botao import (
            botoes_calados,
            resolver,
        )

        do_mouse, do_teclado, sem_dono = resolver(
            profile.button_actions, profile.key_bindings)
        calados = botoes_calados(profile.button_actions, profile.key_bindings)
        if sem_dono:
            # A TELA OFERECE O QUE O PRODUTO AINDA NÃO ATENDE — "Abrir a Steam",
            # "Sair do modo jogo", "Escolher um programa…" e os dois papéis de
            # eixo pedidos a um botão. Registrar é o mínimo: um perfil que os
            # carrega tem de deixar rastro, senão a escolha some no silêncio.
            logger.info(
                "button_actions_sem_atendente",
                profile=profile.name,
                botoes=sorted(sem_dono),
            )

        provider = self.mouse_device_provider
        device = provider() if provider is not None else None
        if device is None:
            if relatorio is not None:
                relatorio["button_actions"] = "ignorado_sem_device"
            return
        try:
            device.set_button_actions(  # type: ignore[attr-defined]
                do_mouse, calados)
            teclado_provider = self.keyboard_device_provider
            teclado = (teclado_provider() if teclado_provider is not None
                       else self.keyboard_device)
            if teclado is not None:
                teclado.set_bindings(  # type: ignore[attr-defined]
                    resolve_key_bindings(dict(
                        (b, list(toks)) for b, toks in do_teclado.items())))
        except Exception as exc:
            logger.warning(
                "button_actions_apply_failed", profile=profile.name, err=str(exc))
            if relatorio is not None:
                relatorio["button_actions"] = "falhou"
            return
        if relatorio is not None:
            relatorio["button_actions"] = "aplicado"

    def _mouse_ao_de_fabrica(self, profile: Profile) -> None:
        """O mapa de botões do mouse virtual de fábrica. Sem device, nada; nunca levanta."""
        provider = self.mouse_device_provider
        device = provider() if provider is not None else None
        if device is None:
            return
        try:
            # `None` é o de fábrica do device (`UinputMouseDevice.set_button_actions`).
            device.set_button_actions(None)  # type: ignore[attr-defined]
        except Exception as exc:
            logger.warning("button_actions_de_fabrica_falhou",
                           profile=profile.name, err=str(exc))

    def apply_remapeamento(
        self, profile: Profile, *, relatorio: dict[str, str] | None = None
    ) -> None:
        """Deposita a troca botão a botão do perfil no `store` (F1-REMAPEAR).

        QUEM OBEDECE SÃO OS DOIS `forward_buttons` — `gamepad.dispatch_gamepad`
        (o primário) e `coop.CoopManager.forward_all` (os secundários) —, e os
        dois leem o mapa do `store` do daemon por tique. Ver o topo de
        `core/remapeamento_de_botao.py` para por que o `store`, e não um canal
        novo da fábrica: a rota do boot monta o gerente à mão, e o `store` é o
        que TODAS as rotas passam.

        O PERFIL SEM TROCA APAGA A DO PERFIL ANTERIOR, e é por isso que o
        depósito acontece sempre — inclusive com `None`. Sem isso a troca do
        perfil de ontem continuaria valendo no jogo de hoje.

        UM MAPA QUE O MOTOR RECUSA NÃO DERRUBA A ATIVAÇÃO: o esquema já recusa
        no load, e só um `model_copy` sem validação chega aqui torto. Nesse caso
        a troca fica desligada e o journal diz por quê — as luzes, os gatilhos e
        o resto do perfil dela não pagam por uma linha.
        """
        from hefesto_dualsense4unix.core.remapeamento_de_botao import (
            definir_ativo,
            resolver,
        )

        try:
            mapa = resolver(profile.remapeamento)
        except ValueError as exc:
            logger.warning(
                "remapeamento_recusado", profile=profile.name, err=str(exc))
            mapa = {}
            if relatorio is not None:
                relatorio["remapeamento"] = "falhou"
        definir_ativo(self.store, mapa or None)
        if relatorio is not None and "remapeamento" not in relatorio:
            relatorio["remapeamento"] = "aplicado" if mapa else "de_fabrica"

    def apply_movimento(
        self, profile: Profile, *, relatorio: dict[str, str] | None = None
    ) -> None:
        """Deposita a mira por movimento do perfil no `store`.

        MOVIMENTO-EM-QUALQUER-MASCARA-01. Quem obedece é `dispatch_gamepad`,
        que lê o arranjo do `store` por tique — o mesmo canal e o mesmo motivo
        medido do `apply_remapeamento`: a rota do boot monta o gerente à mão e
        não recebe canal nenhum da fábrica, mas TODAS passam `store`.

        O PERFIL SEM ARRANJO APAGA O DO PERFIL ANTERIOR, e é por isso que o
        depósito acontece SEMPRE — inclusive com `None`. Sem isso a mira que
        ela montou para um jogo continuaria valendo no jogo seguinte, que é a
        forma exata do CAMINHO-CONTAGIO-01.

        UM ARRANJO QUE O MOTOR RECUSA NÃO DERRUBA A ATIVAÇÃO: o esquema já
        recusa no load, e só um `model_copy` sem validação chega aqui torto.
        Nesse caso a mira fica desligada e o journal diz por quê — as luzes, os
        gatilhos e o resto do perfil dela não pagam por uma linha.
        """
        from hefesto_dualsense4unix.core.roteador_de_movimento import (
            ArranjoRecusadoError,
            definir_ativo,
            definir_por_peca,
            montar,
            sincronizar_o_filtro,
        )

        # O ARRANJO DA MESA É GUARDADO INTEIRO, LIGADO OU NÃO — A-MIRA-POR-
        # MOVIMENTO-NA-TELA-01. O `ativo()` continua devolvendo `None` para o
        # desligado (o tique não muda), e a sensibilidade que o perfil escreveu
        # com a mira apagada passa a ter onde morar: é dela que a peça calada
        # herda, e é o que os deslizantes da Calibrar mostram.
        arranjo = None
        try:
            arranjo = montar(profile.movimento) if profile.movimento is not None else None
        except ArranjoRecusadoError as exc:
            logger.warning("movimento_recusado", profile=profile.name, err=str(exc))
            if relatorio is not None:
                relatorio["movimento"] = "falhou"
        definir_ativo(self.store, arranjo)
        # A MIRA POR PEÇA, SEMPRE DEPOSITADA — o mapa vazio apaga a do perfil
        # anterior, pela mesma razão do `None` logo acima.
        por_peca = _controllers_to_miras(
            profile.controllers, profile.movimento, relatorio=relatorio
        )
        definir_por_peca(self.store, por_peca)
        # A CÂMERA NÃO ANDA EM DOBRO: o braço do report fica sabendo quais
        # peças miram, e tira o giroscópio nativo da janela delas. Ver
        # `roteador_de_movimento.sincronizar_o_filtro`.
        sincronizar_o_filtro(self.store)
        ligado = arranjo is not None and arranjo.ligado
        if relatorio is not None and "movimento" not in relatorio:
            relatorio["movimento"] = "aplicado" if ligado else "desligado"
        if ligado and arranjo is not None:
            logger.info(
                "roteador_de_movimento_ligado",
                profile=profile.name,
                destino=arranjo.destino,
                gatilho=arranjo.gatilho or "sempre",
            )

    def apply_keyboard(
        self, profile: Profile, *, relatorio: dict[str, str] | None = None
    ) -> None:
        """Propaga `key_bindings` do perfil ao device virtual de teclado (A-06).

        No-op quando não há device (CLI, testes sem daemon) ou o device não
        está ativo. Spec opção (c): método público para que a chamada fique
        explícita nos pontos que têm acesso ao device.

        FEAT-POINT-AND-CLICK-01 (A8): quando `keyboard_device_provider` existe,
        ele é resolvido AQUI, a cada ativação — imune ao boot fora de ordem
        (IPC/autoswitch sobem antes do keyboard) e ao device anulado/recriado
        em disconnect/reload.

        ELO-MUDO-01/E2: e o resultado entra no `relatorio`, com os três estados
        distintos. "Sem device" NÃO é o mesmo que "aplicou" nem que "falhou":
        é a oitava seção do perfil dizendo que não tinha onde pousar, e quem
        pergunta precisa poder diferenciar isso de um erro.
        """
        provider = self.keyboard_device_provider
        device = provider() if provider is not None else self.keyboard_device
        if device is None:
            if relatorio is not None:
                relatorio["keyboard"] = "ignorado_sem_device"
            return
        resolved = _to_key_bindings(profile)
        try:
            device.set_bindings(resolved)  # type: ignore[attr-defined]
        except Exception as exc:
            logger.warning(
                "keyboard_device_apply_failed",
                profile=profile.name,
                err=str(exc),
            )
            if relatorio is not None:
                relatorio["keyboard"] = "falhou"
            return
        if relatorio is not None:
            relatorio["keyboard"] = "aplicado"

    def apply_emulation(
        self,
        profile: Profile,
        *,
        origin: str = "manual",
        relatorio: dict[str, str] | None = None,
    ) -> dict[str, str]:
        """Aplica a seção `mouse` e a supressão de modo-jogo do perfil.

        FEAT-POINT-AND-CLICK-01. Best-effort (falha loga warning, não aborta a
        ativação — paridade com `apply_keyboard`):

        - `profile.mouse` presente + `mouse_applier` injetado → as velocidades
          do perfil, e o liga/desliga só quando o perfil diz Navegação
          (`mode.kind == "desktop"`, O-MOUSE-SEGUE-A-NAVEGACAO-01). `mouse=None`
          NÃO toca no estado (comportamento v1 preservado).
        - `suppression_applier` injetado → recebe SEMPRE o valor de
          `suppress_desktop_emulation` (inclusive o default False, para que
          trocar para um perfil sem o campo LIBERE a supressão ligada por outro
          perfil). A política de "não reverter toggle manual" mora no applier
          (`Daemon.apply_profile_suppression`).

        R-03 (auditoria 23/07): `origin` (a origem da ATIVAÇÃO — "manual",
        "autoswitch", "system") vai junto a cada applier, e o retorno de cada um
        é registrado em `relatorio` como `seção → estado`. Sem esse relatório, a
        seção que o lock de gesto manual descartava sumia sem rastro: a ativação
        era commitada, o IPC respondia sucesso e a GUI mostrava o perfil ativo
        com a máscara errada. Devolve o relatório (o mesmo dict, quando passado).

        Applier de dublê que devolve `None` conta como "aplicado" — só o daemon
        real sabe adiar, e um dublê nunca deve fabricar um adiamento.

        SOM-02/E4: a seção `speaker` fecha a lista, com contrato PRÓPRIO —
        perfil sem ela não chama applier nenhum (ver `apply_speaker`).
        """
        resultado: dict[str, str] = relatorio if relatorio is not None else {}
        secao_mouse = profile.mouse
        diz_navegacao = getattr(getattr(profile, "mode", None), "kind", None) == "desktop"
        if self.mouse_applier is not None and (secao_mouse is not None or diz_navegacao):
            try:
                # O-MOUSE-SEGUE-A-NAVEGACAO-01 (29/09/2026): junto com a seção
                # vai QUEM a mandou, como no `mode_applier`. Só o perfil que diz
                # Navegação liga ou desliga o mouse; os outros aplicam as
                # velocidades (`Daemon.apply_profile_mouse`). E O PERFIL QUE DIZ
                # NAVEGAÇÃO SEM A SEÇÃO `mouse` entra pela mesma regra da entrada
                # pelo chip: liga, com as velocidades da flag de sessão
                # (`None` aqui). Sem esta perna ele entrava sem cursor: o modo
                # derrubava o pad, e o mouse, que a exclusão mútua tinha
                # desligado, ficava assim.
                resultado["mouse"] = _estado_da_secao(
                    self.mouse_applier(
                        secao_mouse.enabled if secao_mouse is not None else True,
                        secao_mouse.speed if secao_mouse is not None else None,
                        secao_mouse.scroll_speed if secao_mouse is not None else None,
                        origin=origin,
                        profile=profile,
                    )
                )
            except Exception as exc:
                resultado["mouse"] = "falhou"
                logger.warning(
                    "profile_mouse_apply_failed",
                    profile=profile.name,
                    err=str(exc),
                )
        if self.suppression_applier is not None:
            try:
                # R-02: o applier precisa saber SE o perfil tem opinião — um
                # catch-all liberando a supressão de desktop dentro do jogo é
                # ausência de regra sendo executada como ordem.
                resultado["suppression"] = _estado_da_secao(
                    self.suppression_applier(
                        profile.suppress_desktop_emulation,
                        profile=profile,
                        origin=origin,
                    )
                )
            except Exception as exc:
                resultado["suppression"] = "falhou"
                logger.warning(
                    "profile_suppression_apply_failed",
                    profile=profile.name,
                    err=str(exc),
                )
        # FEAT-PROFILE-MODE-01: o applier recebe SEMPRE a seção (inclusive
        # None) — é assim que trocar para um perfil sem opinião REVERTE o modo
        # ligado por outro perfil, respeitando gesto manual (política no
        # `Daemon.apply_profile_mode`). Ordem: por último, para que "sair do
        # nativo" não re-aplique nada por cima dos triggers/LEDs já aplicados.
        # MASCARA-NO-PERFIL-01 (08/09/2026, decisão dela): a máscara de cada
        # peça — e ANTES DO MODO, desde a O-MODO-XBOX-NAO-E-QUEDA-02 (item 2 da
        # cura consolidada, 28/09/2026).
        #
        # NOTA DATADA — 28/09/2026. Esta seção vinha POR ÚLTIMO, com a razão
        # *"é a única seção cuja aplicação pode DERRUBAR E RECRIAR o gamepad
        # virtual do jogador"*. Não é: ela só escreve o registro
        # (`controller_masks.json`), e quem recria é o `mode_applier` logo
        # abaixo (o P1, e os secundários pelo `sync(force=True)`) ou o tique do
        # co-op. O `mode_applier` decide se o P1 renasce comparando a máscara
        # que ele veste com a EFETIVA, que lê este registro — e, com a ordem de
        # antes, comparava com o cartão do perfil ANTERIOR, respondia
        # `ja_estava`, e o cartão novo chegava sem ninguém para vestir o P1.
        # Medido no Future Knight da sessão dela de 27/09 às 23h38 (G3): o P1 e
        # o P3 ficaram com a DualSense do Freestyle. E os secundários renasciam
        # duas vezes — pelo `sync(force=True)` do modo, com a máscara velha, e
        # no tique seguinte do co-op, com a nova. Agora renascem uma vez, antes
        # das seções de som, microfone e sensores.
        self.apply_controller_mascaras(profile, origin=origin, relatorio=resultado)
        if self.mode_applier is not None:
            try:
                # R-02: junto com a seção vai QUEM a mandou. Sem isso o applier
                # não distingue "o perfil do jogo mandou voltar ao desktop" de
                # "caiu num catch-all porque este jogo não tem perfil" — e a
                # segunda hipótese desligava o vpad no meio da partida.
                resultado["mode"] = _estado_da_secao(
                    self.mode_applier(
                        getattr(profile, "mode", None),
                        profile=profile,
                        origin=origin,
                    )
                )
            except Exception as exc:
                resultado["mode"] = "falhou"
                logger.warning(
                    "profile_mode_apply_failed",
                    profile=profile.name,
                    err=str(exc),
                )
        # FEAT-RUMBLE-POLICY-PROFILE-01: idem `mode` — o applier recebe SEMPRE
        # o par (policy, custom_mult), inclusive (None, None), para que trocar
        # para um perfil sem opinião REVERTA a política aplicada por outro
        # perfil. A política de reversão/lock manual mora no applier
        # (`Daemon.apply_profile_rumble_policy`).
        if self.rumble_policy_applier is not None:
            rumble_cfg = getattr(profile, "rumble", None)
            try:
                # PERFIL-REESCRITO-NA-PARTIDA-01 (leva de 05/08), item 3: junto
                # com o par vai QUEM mandou, como já ia para `suppression` e
                # `mode` (R-02). Sem isso o applier não conseguia distinguir "o
                # perfil deste jogo não quer política" de "caiu num catch-all
                # porque nenhuma regra casou" — e a segunda hipótese revertia a
                # política de rumble DENTRO da partida dela.
                resultado["rumble_policy"] = _estado_da_secao(
                    self.rumble_policy_applier(
                        getattr(rumble_cfg, "policy", None),
                        getattr(rumble_cfg, "custom_mult", None),
                        profile=profile,
                        origin=origin,
                    )
                )
            except Exception as exc:
                resultado["rumble_policy"] = "falhou"
                logger.warning(
                    "profile_rumble_policy_apply_failed",
                    profile=profile.name,
                    err=str(exc),
                )
        # SPRINT-GAME-RUMBLE-01: aplica o `rumble.passthrough` do perfil — solta
        # o rumble FIXADO pela GUI para o JOGO controlar a vibração. SEMPRE (o
        # default True cobre todo perfil); o applier só age se há rumble fixado.
        #
        # BG-07c (26/08/2026): esta seção era a única MUDA das sete. O applier
        # era chamado, o retorno descartado e a exceção engolida num
        # `logger.warning` — `resultado` não ganhava chave nenhuma. Consequência
        # medida na frase que a pessoa lê: com o passthrough falhando, o rodapé
        # dizia "Perfil aplicado ao controle." sem uma palavra sobre a vibração
        # que não voltou para o jogo. Agora ela FALA quando cai.
        #
        # E POR QUE ELA NÃO USA `_estado_da_secao` COMO OS CINCO IRMÃOS —
        # medido em 26/08, na volta da conferência. `_estado_da_secao(None)`
        # devolve `"aplicado"`, e o applier REAL desta seção
        # (`lifecycle.apply_profile_rumble_passthrough`) devolve `None` em TODOS
        # os caminhos, inclusive nos três no-op de saída antecipada — ele não
        # sabe dizer se aplicou. Como ele está SEMPRE ligado em produção
        # (`daemon/connection.py`), carimbar `"aplicado"` aqui punha uma seção
        # no `applied` de toda ativação e deixava
        # `footer_actions._mensagem_de_aplicacao` sem o caminho do `applied`
        # vazio: com o jogo aberto e o gate R-04 adiando TUDO, o rodapé dizia
        # "Aplicado, menos: mouse." onde antes dizia "Nada foi aplicado ao
        # controle." — a janela comemorando depois de nada ter chegado ao
        # controle, o defeito que a APLICAR-VERDADE-02 e a P3b existem para
        # matar. Então: só entra no relatório o que o applier SOUBE dizer (um
        # estado do vocabulário do lifecycle) ou a exceção, que é notícia de
        # verdade. Silêncio de quem não sabe continua silêncio.
        if self.rumble_passthrough_applier is not None:
            rumble_cfg = getattr(profile, "rumble", None)
            try:
                estado_passthrough = self.rumble_passthrough_applier(
                    bool(getattr(rumble_cfg, "passthrough", True))
                )
                if isinstance(estado_passthrough, str):
                    resultado["rumble_passthrough"] = estado_passthrough
            except Exception as exc:
                resultado["rumble_passthrough"] = "falhou"
                logger.warning(
                    "profile_rumble_passthrough_apply_failed",
                    profile=profile.name,
                    err=str(exc),
                )
        # SOM-02/E4: o alto-falante entra POR ÚLTIMO e só quando o perfil tem
        # opinião — ver `apply_speaker`.
        self.apply_speaker(profile, origin=origin, relatorio=resultado)
        # POR-UNIDADE-01: e DEPOIS do global, a peça que discorda dele.
        self.apply_controller_speakers(profile, origin=origin, relatorio=resultado)
        # PERFIL-GUARDA-O-MIC-01 (18/08/2026): e o microfone, com o MESMO
        # contrato do alto-falante — perfil sem a seção não chama applier
        # nenhum (ver `apply_mic`).
        self.apply_mic(profile, origin=origin, relatorio=resultado)
        # MIC-QUINTO-AJUSTE-01 (03/09/2026): e DEPOIS do global, a peça que
        # discorda dele — o mesmo par que o alto-falante já formava.
        self.apply_controller_mics(profile, origin=origin, relatorio=resultado)
        # SENSOR-DE-VERDADE-01 (04/09/2026): giroscópio e acelerômetro por
        # peça. Sem par global: o sensor NÃO tem seção no `Profile`, e não
        # tem de propósito — ligar/desligar o giro "de todo mundo" não é gesto
        # que a tela dela ofereça, e um global aqui seria um interruptor sem
        # botão que uma troca de perfil acionaria pelas costas.
        self.apply_controller_sensores(profile, origin=origin, relatorio=resultado)
        return resultado

    def apply_controller_mascaras(
        self,
        profile: Profile,
        *,
        origin: str = "manual",
        relatorio: dict[str, str] | None = None,
    ) -> dict[str, str]:
        """Aplica a MÁSCARA das UNIDADES que o perfil declara (08/09/2026).

        Decisão dela, MASCARA-NO-PERFIL-01: *"pode entrar sim"* — a máscara por
        controle entra no perfil, ao lado de luz, gatilho, vibração, som, mic e
        sensores. **A consequência que ela sentiu, e que abriu a sprint:**
        trocar de perfil trocava o modo e **não trocava a máscara** de ninguém,
        porque a máscara era da SESSÃO e sobrevivia ao perfil.

        QUEM É O DONO AGORA — e é o ponto inteiro desta entrega. O
        ``controller_masks.json`` (``daemon/subsystems/external_mask.py``)
        deixou de ser dono e virou **cache do que o perfil ativo diz**. Ele
        continua existindo, e por uma razão medida: ``mascara_efetiva`` é
        consultada na criação de todo gamepad virtual **e no tique do co-op**,
        que compara para decidir recriar. Ler o perfil do disco ali seria uma
        tempestade de syscalls — a mesma lição do
        ``gamepad._motores_do_perfil_ativo``. Então o perfil escreve no
        registro, e o registro responde em memória.

        **O PERFIL CALADO DEVOLVE AO PADRÃO — DECISÃO DELA, 09/09/2026.** A
        pergunta era *"um perfil que não fala de máscara deve devolver todo
        mundo ao padrão, ou deixar cada um como está?"*, e a resposta dela foi
        a primeira: *"Default é Hefesto dualsense padrão"*. Então esta função
        varre o registro e **apaga a máscara própria de todo controle que o
        perfil não declara** (:meth:`ExternalMaskRegistry.manter_somente`).
        Aquele controle passa a herdar o degrau de baixo — o
        ``mode.gamepad_flavor`` do perfil e, na falta dele, o
        ``DaemonConfig.gamepad_flavor``, que de fábrica é ``dualsense``. Isto
        SUBSTITUI a leitura provisória que esta docstring trazia (*"``mascara``
        ausente não mexe na máscara daquela peça"*): aqui ``None`` não é silêncio
        — é *"volte ao padrão"*, e só nesta seção.

        **O CUSTO FOI MEDIDO ANTES DE SER PAGO, e ele é pequeno** (09/09/2026,
        esta árvore). O medo escrito na entrega de ontem era *"derrubar e
        recriar os quatro vpads dela ao ativar um perfil calado"*. Não é o que
        acontece, e o número diz por quê:

        * quem derruba vpad é o laço do co-op, por ``vpad_ficou_para_tras``, e
          ele compara a máscara EFETIVA. Apagar a entrada de quem já estava no
          padrão não muda a efetiva — a comparação dá igual e o vpad **não
          cai**. Só cai o vpad de quem estava FORA do padrão, que é exatamente
          quem a decisão dela manda trazer de volta;
        * medido nos quatro assentos, com o padrão em ``dualsense``: **0 de 4**
          vpads caem quando a mesa já seguia o padrão, **1 de 4** quando um só
          estava em Xbox, **4 de 4** quando os quatro estavam. E **0 de 4**
          quando os quatro TINHAM entrada própria, mas igual ao padrão: as
          quatro entradas somem do disco e nenhum controle dela sai da partida;
        * a varredura em si custa **0,034 ms** e ZERO escrita de disco quando
          não há nada a devolver — o caso comum —, e **0,21 ms** com uma
          escrita só quando há quatro. (Mediana de 200 voltas, ``ext4``. O
          ``manter_somente`` batelha de propósito: quatro ``clear_mask``
          seguidos custariam 0,63 ms e quatro ``_save_locked``.)

        **UMA POR CONTROLE, E SÓ PARA QUEM MUDOU.** A escrita é peça a peça, na
        ordem em que o perfil as declara, e a máscara que já está valendo não é
        reescrita: ``set_mask`` só persiste quando o valor difere, e
        ``vpad_ficou_para_tras`` compara antes de derrubar. Um perfil que repete
        a máscara de três jogadores e muda a do quarto derruba UM vpad.

        Relatório: ``mascara:<uniq>`` → a máscara, uma chave por unidade, no
        mesmo formato-por-peça do ``mic:<uniq>`` e do ``sensores:<uniq>``. Quem
        foi devolvido ao padrão entra com o valor ``"padrão"``, e não com uma
        máscara: o nome do flavor herdado é do degrau de baixo, que esta função
        não conhece (ela não vê a config do daemon) e não pode fingir conhecer.
        """
        from hefesto_dualsense4unix.daemon.subsystems.external_mask import (
            registro_de_mascaras,
        )

        resultado: dict[str, str] = relatorio if relatorio is not None else {}
        registro = registro_de_mascaras()
        controllers = getattr(profile, "controllers", None) or {}
        declaradas: list[str] = []
        for uniq, cfg in controllers.items():
            mascara = getattr(cfg, "mascara", None)
            if mascara is None:
                continue
            alvo = str(uniq)
            declaradas.append(alvo)
            anterior = registro.mask_for(alvo)
            if anterior == str(mascara):
                # NÃO REPINTA QUEM NÃO MUDOU: nem uma escrita no disco, nem uma
                # linha de log. O relatório continua dizendo o que vale.
                resultado[f"mascara:{alvo}"] = str(mascara)
                continue
            if not registro.set_mask(alvo, str(mascara)):
                # A RECUSA É NOTÍCIA, e ela tem uma causa só que importa: um
                # `uniq` que o registro não resolve (o esquema já barrou o que
                # não é MAC de 12 hex, e o catálogo já barrou a máscara inválida).
                resultado[f"mascara:{alvo}"] = "recusado"
                logger.warning(
                    "profile_mascara_por_peca_recusada",
                    profile=getattr(profile, "name", None),
                    uniq=alvo,
                    origin=origin,
                    mascara=str(mascara),
                )
                continue
            resultado[f"mascara:{alvo}"] = str(mascara)
            logger.info(
                "profile_mascara_por_peca",
                profile=getattr(profile, "name", None),
                uniq=alvo,
                origin=origin,
                mascara=str(mascara),
                anterior=anterior,
            )
        # A DECISÃO DELA, e ela é a última coisa que acontece aqui: quem o
        # perfil NÃO declarou volta ao padrão. É uma varredura só, batelhada, e
        # ela devolve as chaves que perderam máscara própria — vazio no caso
        # comum, que é a mesa já seguindo o padrão.
        for chave in registro.manter_somente(declaradas):
            resultado[f"mascara:{chave}"] = "padrão"
            logger.info(
                "profile_mascara_devolvida_ao_padrao",
                profile=getattr(profile, "name", None),
                uniq=chave,
                origin=origin,
            )
        return resultado

    def apply_controller_sensores(
        self,
        profile: Profile,
        *,
        origin: str = "manual",
        relatorio: dict[str, str] | None = None,
    ) -> dict[str, str]:
        """Aplica o giroscópio/acelerômetro das UNIDADES que têm opinião.

        SENSOR-DE-VERDADE-01, decisão dela: *"ele tem que funcionar de verdade.
        ambos independente do modo e da mascara."*
        <!-- noqa-acento: citação literal dela -->

        **É o degrau que faz o interruptor sobreviver ao replug e à troca de
        perfil** — sem ele, ela desligaria o giro, o controle cairia, voltaria
        e o giro voltaria junto, calado.

        NÃO TEM APPLIER INJETÁVEL, e é a diferença deliberada em relação ao
        alto-falante e ao microfone: aqueles escrevem no APARELHO (bytes de
        volume, mudo de firmware) e por isso precisam de uma costura que os
        testes possam substituir. Este escreve num registro em memória do
        próprio processo (``core/virtual_motion.REGISTRO``), que é quem o
        caminho quente do report consulta a ~250 Hz. Injetar um dublê aqui
        substituiria justamente a coisa que se quer provar.

        SÓ QUEM TEM OPINIÃO, e o resto é silêncio: ``sensores`` ausente não
        chama nada, e campo ``None`` dentro dele não mexe naquele sensor. Um
        perfil que não pediu nada não pode desligar o giro dela por omissão —
        é a mesma regra do alto-falante, e vale mais aqui, porque o efeito de
        desligar por engano é uma mira que não obedece dentro do jogo.

        Relatório: ``sensores:<uniq>`` → ``"giro=on accel=off"``, uma chave por
        unidade, no mesmo formato-por-peça do ``mic:<uniq>``.
        """
        from hefesto_dualsense4unix.core.virtual_motion import REGISTRO

        resultado: dict[str, str] = relatorio if relatorio is not None else {}
        controllers = getattr(profile, "controllers", None)
        if not controllers:
            return resultado
        for uniq, cfg in controllers.items():
            secao = getattr(cfg, "sensores", None)
            if secao is None:
                continue
            estado = REGISTRO.definir(
                str(uniq),
                giroscopio=getattr(secao, "giroscopio", None),
                acelerometro=getattr(secao, "acelerometro", None),
            )
            resultado[f"sensores:{uniq}"] = (
                f"giro={'on' if estado.giroscopio else 'off'} "
                f"accel={'on' if estado.acelerometro else 'off'}"
            )
            logger.info(
                "profile_sensores_por_peca",
                profile=getattr(profile, "name", None),
                uniq=str(uniq),
                origin=origin,
                giroscopio=estado.giroscopio,
                acelerometro=estado.acelerometro,
            )
        return resultado

    def apply_controller_speakers(
        self,
        profile: Profile,
        *,
        origin: str = "manual",
        relatorio: dict[str, str] | None = None,
    ) -> dict[str, str]:
        """Aplica o alto-falante das UNIDADES que discordam do global (10/08).

        Ela, em 10/08/2026: *"se eu quiser fazer uma guia específica do perfil
        X pro controle branco e outra pro mesmo perfil mas pra um controle
        preto"*. O alto-falante é da peça — cada unidade tem o seu —, e a
        fiação por-``uniq`` já existia inteira e nunca fora ligada:
        ``apply_speaker`` aceita ``uniq`` desde a SOM-02/E4 e
        ``lifecycle.apply_profile_speaker`` o repassa a
        ``set_speaker_volume(uniq=...)``. Faltava o perfil ter ONDE guardar
        quem é quem — agora tem (``ControllerOverrides.speaker``).

        DEPOIS do global, e é a ordem que importa: o global já escreveu, e cada
        override reescreve apenas a SUA peça por cima. Unidade sem override
        fica com o global, que é o que "sem opinião" quer dizer aqui como em
        toda seção.

        **FATO ERRADO, SUBSTITUÍDO — 03/09/2026.** Esta linha dizia que o
        global *"escreveu em todo mundo (``uniq=None`` = broadcast)"*. Medido:
        ``set_speaker_volume(uniq=None)`` chama ``_handle_for(None)``
        (``core/backend_pydualsense.py:6780``), que devolve **o handle
        PRIMÁRIO** (``:6347-6352``) — um só, nunca todos. A família de áudio
        inteira compartilha esse ``_handle_for``, e por isso ela não se
        comporta como a barra de luz ou a vibração, que têm broadcast de
        verdade. **Consequência, e ela não é desta frente:** numa mesa de dois,
        um perfil com ``speaker`` global e SEM override não alcança o segundo
        controle. Quem consertar mexe no applier ou no backend; aqui fica a
        medição para ninguém reaprender que "o global cobre todo mundo".

        A seção do alto-falante NÃO é parcial por construção (``volume`` é
        obrigatório no esquema — SOM-02, armadilhas 1 e 2), então não há
        merge por campo a fazer: o override substitui a seção inteira daquela
        peça. Reusa ``apply_speaker`` VERBATIM através de uma vista do perfil
        (``model_copy``) para não duplicar as três guardas dela — a trava
        manual de áudio, o par volume+mudo completo e o silêncio de quem não
        pediu nada valem igual para a peça.

        Relatório: ``speaker:<uniq>`` → estado, uma chave por unidade. Chave
        distinta da ``speaker`` global de propósito, para a GUI conseguir
        dizer QUAL peça foi ignorada pela trava manual em vez de fundir tudo
        num rótulo só.
        """
        resultado: dict[str, str] = relatorio if relatorio is not None else {}
        controllers = getattr(profile, "controllers", None)
        if not controllers:
            return resultado
        for uniq, cfg in controllers.items():
            secao = getattr(cfg, "speaker", None)
            if secao is None:
                continue
            vista = profile.model_copy(update={"speaker": secao})
            estado = self.apply_speaker(vista, origin=origin, uniq=str(uniq))
            if estado is not None:
                resultado[f"speaker:{uniq}"] = estado
        return resultado

    def apply_controller_mics(
        self,
        profile: Profile,
        *,
        origin: str = "manual",
        relatorio: dict[str, str] | None = None,
    ) -> dict[str, str]:
        """Aplica o microfone das UNIDADES que discordam do global (03/09/2026).

        MIC-QUINTO-AJUSTE-01, decisão dela: o microfone vira o QUINTO ajuste por
        controle, porque é ele que faz o CANAL daquele controle funcionar — e
        com ``CANAL-POR-CONTROLE-01`` — *"4 controles os 4 tem que ter canais
        de entrada unico pra cada qual"* (noqa-acento: citação literal dela) —
        um controle no cabo e outro no rádio precisam poder ter tratamentos
        diferentes.

        IRMÃO EXATO de ``apply_controller_speakers``, e o paralelo é a entrega:
        a fiação por-``uniq`` já existia inteira e nunca fora ligada.
        ``apply_mic`` aceita ``uniq`` desde PERFIL-GUARDA-O-MIC-01 e
        ``lifecycle.apply_profile_mic`` o repassa a
        ``set_microphone_mute(uniq=...)``, que casa o MAC com o handle daquela
        peça (``_handle_for``). Faltava o perfil ter ONDE guardar quem é quem —
        agora tem (``ControllerOverrides.mic``).

        DEPOIS do global, pela mesma razão da ordem no alto-falante: o global
        escreve primeiro e cada override reescreve apenas a SUA peça por cima.
        Aqui a diferença medida importa e está escrita no irmão: o global de
        áudio (``uniq=None``) alcança **só o handle PRIMÁRIO**, não a mesa
        inteira — então, na prática, quem não é primário só é atendido pelo
        override.

        REUSA ``apply_mic`` VERBATIM através de uma vista do perfil
        (``model_copy``) para não duplicar as três guardas dela: a trava manual
        de áudio, o silêncio de quem não pediu nada e — a que mais custaria
        perder — a do mudo, que é do CONTROLE (O-MUDO-E-DO-CONTROLE-01) e que
        ativação de perfil nenhuma escreve. Uma segunda cópia dessa regra é
        como o perfil de um jogo voltaria a roubar o mudo dela no meio de uma
        gravação.

        A VISTA CARREGA UM ``ControllerMicOverride`` ONDE O ESQUEMA DECLARA UM
        ``ProfileMicConfig``, e isso é deliberado: ``apply_mic`` lê a seção
        SÓ por ``getattr(secao, "volume"/"muted", None)``, e o override é um
        subconjunto estrito do global por construção — há régua que compara os
        dois conjuntos de campos, então o dia em que ``apply_mic`` passar a ler
        um campo novo, ela acusa em vez de o valor sumir calado.

        Relatório: ``mic:<uniq>`` → estado, uma chave por unidade. Chave
        distinta da ``mic`` global de propósito, para a GUI conseguir dizer QUAL
        peça foi ignorada pela trava manual em vez de fundir tudo num rótulo só.
        """
        resultado: dict[str, str] = relatorio if relatorio is not None else {}
        controllers = getattr(profile, "controllers", None)
        if not controllers:
            return resultado
        for uniq, cfg in controllers.items():
            secao = getattr(cfg, "mic", None)
            if secao is None:
                continue
            vista = profile.model_copy(update={"mic": secao})
            estado = self.apply_mic(vista, origin=origin, uniq=str(uniq))
            if estado is not None:
                resultado[f"mic:{uniq}"] = estado
        return resultado

    def apply_speaker(
        self,
        profile: Profile,
        *,
        origin: str = "manual",
        uniq: str | None = None,
        relatorio: dict[str, str] | None = None,
    ) -> str | None:
        """Aplica a seção `speaker` do perfil (SOM-02/E4). Devolve o estado.

        As TRÊS guardas desta entrega, cada uma vinda de uma medição da sprint:

        1. **perfil sem a seção não escreve NADA.** `speaker=None` é ausência
           de opinião, e o applier nem é chamado — diferente do `mode` e da
           política de rumble, que recebem `None` para reverter o que outro
           perfil ligou. Aqui "reverter" custaria tomar a posse dos bytes de
           volume: a primeira escrita nossa faz o hefesto mandar o volume do
           alto-falante E do fone em todo report, e o DualSense não devolve o
           valor que o firmware tinha. Um perfil que não pediu nada não pode
           pagar esse preço (é a queixa "a config que eu deixo nunca é
           respeitada", do lado do áudio).
        2. **a trava manual de áudio vence o perfil.** Categoria `"audio"` do
           `StateStore` (irmã de "trigger"/"led"/"rumble"): se ela acabou de
           mexer no volume na mão, o autoswitch reaplicando o perfil a cada
           troca de janela NÃO pisa o ajuste dela — a mesma disciplina do
           PERFIL-MANUAL-VENCE-01, que trata cor e gatilho assim. Trocar de
           perfil explicitamente limpa as categorias e solta a trava.

           **NOTA DATADA — 18/08/2026.** A categoria `"audio"` deixou de ser só
           do alto-falante: o `mic.set` e o `mic.volume.set` passaram a armá-la
           também, e `apply_mic` a consulta aqui do lado. O que continua sendo
           só daqui é a razão do item 1 (a POSSE dos bytes de volume do report);
           o microfone tem razão própria, escrita em `apply_mic` — a trava
           sozinha não bastava, porque o perfil de JOGO a limpa ao entrar, e
           desde 28/09 o mudo é do controle (O-MUDO-E-DO-CONTROLE-01).
        3. **o par vai SEMPRE completo.** `volume` e `muted` juntos, nunca um
           `speaker.set` sem volume — medido: sem volume e sem preferência
           guardada a chamada toma a posse e manda ZERO, publicando
           `{'volume': 0, 'muted': True}`. O esquema já recusa a seção sem
           `volume` (ver `ProfileSpeakerConfig`); aqui o `int(...)` explícito
           é a segunda cerca, para um dublê ou um objeto parcial não
           conseguirem produzir a chamada vazia.

        Best-effort como os irmãos: falha do applier loga warning e não aborta
        a ativação. `relatorio` recebe `"speaker" → estado` para a GUI poder
        contar a verdade (inclusive `"ignorado_trava_manual"`, que sem o
        registro sumiria sem rastro — o buraco que o R-03 fechou).
        """
        resultado: dict[str, str] = relatorio if relatorio is not None else {}
        secao = getattr(profile, "speaker", None)
        if self.speaker_applier is None or secao is None:
            return None
        # O VETO DE `audio` SAIU JUNTO COM OS OUTROS DOIS — 14/09/2026,
        # `D-1409-A-TRAVA-MANUAL-SAI-O-PERFIL-APLICA-TUDO`. A razão inteira está
        # em `apply`, e a ordem dela era *"e pra qualquer outro jogo"*: uma cura
        # que cobrisse só `trigger` e `led` deixaria o alto-falante com a mesma
        # doença e a próxima pessoa remedindo o mesmo defeito.
        try:
            estado = _estado_da_secao(
                self.speaker_applier(
                    int(secao.volume),
                    bool(secao.muted),
                    uniq=uniq,
                    origin=origin,
                    # SOM-ROTA-01/perfil: o CANAL vai junto do par volume+mudo.
                    # O esquema já GUARDAVA a rota e ninguém a escrevia no
                    # controle — perfil com "Todo o som do PC" salvo ativava
                    # mudo e o som continuava saindo por onde estava. `None`
                    # (o default de quem nunca mexeu no seletor) significa
                    # NÃO TOCAR no `common[7]`, que é o mesmo byte do caminho
                    # do microfone: sem opinião continua sendo silêncio.
                    rota=getattr(secao, "rota", None),
                )
            )
        except Exception as exc:
            estado = "falhou"
            logger.warning(
                "profile_speaker_apply_failed",
                profile=profile.name,
                err=str(exc),
            )
        resultado["speaker"] = estado
        return estado

    def apply_mic(
        self,
        profile: Profile,
        *,
        origin: str = "manual",
        uniq: str | None = None,
        relatorio: dict[str, str] | None = None,
    ) -> str | None:
        """Aplica a seção `mic` do perfil (PERFIL-GUARDA-O-MIC-01, 18/08/2026).

        Pedido dela, depois de o microfone ficar mudo e o FICTICIO04 não
        ouvir nada: *"informação de microfone e som, touch, acelerômetro,
        giroscópio e afins. cara, temos que salvar isso no perfil sempre."*
        Até este dia ativar um perfil **nunca** tocava no microfone.

        Espelho disciplinado de `apply_speaker`, com as MESMAS duas primeiras
        guardas e uma terceira que é só deste eixo:

        1. **perfil sem a seção não escreve NADA.** `mic=None` é ausência de
           opinião, e o applier nem é chamado. Igual ao alto-falante, e pelo
           mesmo motivo: um perfil que não pediu nada não pode impor nada.
        2. **a trava manual de áudio vence o perfil.** Categoria `"audio"` do
           `StateStore`, a mesma que o alto-falante consome — e agora armada
           também pelo `mic.set`/`mic.volume.set` (18/08/2026). Se ela acabou
           de mexer no microfone na mão, o autoswitch reaplicando o perfil a
           cada troca de janela NÃO pisa o ajuste dela.
        3. **O MUDO NÃO É DO PERFIL — O-MUDO-E-DO-CONTROLE-01 (28/09/2026).**

        A TERCEIRA GUARDA, por extenso. A decisão é dela (resposta 9 da noite
        de 27/09): *o mudo do microfone é do controle, e vale em todo jogo*.
        Ele mora no `maquina.json` (`controles[k].microfone_mudo`), e nenhuma
        ativação de perfil o escreve — nem a troca automática, nem a
        explícita, nem o restore de boot. Um `muted` que um perfil ainda
        carregue (a migração `loader.o_mudo_do_microfone_vai_para_o_controle`
        o tira) é ignorado aqui.

        A ÚNICA PASSAGEM é o `origin="replug"`, e quem a monta é
        `reapply_mic_on_connect`, com o mudo do DONO no lugar do do perfil:
        o firmware volta ABERTO a cada conexão, e devolver o silêncio que ela
        pediu é o que o replug existe para fazer. A passagem continua
        ASSIMÉTRICA — ver o comentário no corpo.

        O `volume` aplica SEMPRE (respeitada a trava): ele é o ganho da fonte
        no PipeWire e o `common[6]`, não toca no mudo, não tira o botão físico
        do controle e não apaga luz nenhuma.

        O LED do mic continua FORA de `LedSettings`/`ControllerOverrides`: nada
        aqui o escreve por conta própria — quem o move é o firmware, ao receber
        o mudo que ELA pediu.

        **REUSADO POR PEÇA DESDE 03/09/2026** (MIC-QUINTO-AJUSTE-01): quem
        aplica o `ControllerOverrides.mic` é `apply_controller_mics`, e ele
        chama ESTE método com o `uniq` da peça em vez de repetir as guardas.
        Se você mexer aqui, mexeu nos dois — e é essa a intenção: a guarda do
        mudo não pode existir em duas cópias que divergem.

        Best-effort como os irmãos: falha do applier loga warning e não aborta
        a ativação. `relatorio` recebe `"mic" → estado`.
        """
        resultado: dict[str, str] = relatorio if relatorio is not None else {}
        secao = getattr(profile, "mic", None)
        if self.mic_applier is None or secao is None:
            return None
        volume = getattr(secao, "volume", None)
        muted = getattr(secao, "muted", None)
        # O MUDO NÃO É DO PERFIL (O-MUDO-E-DO-CONTROLE-01, 28/09/2026): só o
        # replug o leva, e o `muted` que chega por ele é o do DONO
        # (`reapply_mic_on_connect` o põe na vista). Toda ativação de perfil —
        # automática, explícita ou de boot — deixa o mudo como está.
        #
        # **O REPLUG — SOM-MIC-REPLUG-01, 16/09/2026.** Ele não é troca de
        # perfil: é o aparelho VOLTANDO, e voltando com o firmware no default
        # dele — microfone ABERTO, LED apagado. A lição do mesmo dia, do outro
        # lado do byte de áudio (`SOM-ECO-01`), vale aqui: *não escrever não é
        # o lado neutro*. Quem pediu mudo e recebe aberto **fala sem saber que
        # é ouvida**, e o produto foi quem abriu.
        #
        # A passagem é ASSIMÉTRICA, e é isso que concilia as duas decisões:
        #
        #   muted=True  -> ESCREVE. O firmware voltou aberto; devolver o mudo é
        #                  desfazer uma escolha que ninguém fez. E ACENDE o LED
        #                  vermelho, que é sinal visível — o lado seguro tem
        #                  aviso, o inseguro não tem nenhum.
        #   muted=False -> não escreve. Já é o default do firmware, então a
        #                  escrita não mudaria nada — e APAGARIA o LED, que é
        #                  exatamente o que a AUDIT-FINDING-PROFILE-MIC-LED-
        #                  RESET-01 proíbe fora de pedido explícito dela.
        #
        # Por isso a guarda mora AQUI e não no chamador: ela não pode ter duas
        # cópias que possam divergir, e um `reapply_mic_on_connect` que
        # filtrasse por conta própria seria a segunda cópia.
        muted = True if (origin == "replug" and muted is True) else None
        # O GANHO DE ENTRADA — 21/09/2026, ordem dela: *"OS DOIS SLICERS
        # REFLETEM TANTO LÁ QUANTO NO JOGO E ISSO DEVE SER SALVO."*
        #
        # ELE NÃO VAI PELO APPLIER, e não é descuido: o `mic_applier` fala com
        # o daemon, e o ganho é da PLACA ALSA daquele controle — um `amixer`
        # local, o mesmo caminho que a aba Controles usa no clique. Mandá-lo
        # pelo IPC daria um segundo vocabulário para o mesmo eixo e um segundo
        # escritor para o mesmo valor, que é a família de defeito que esta casa
        # persegue.
        #
        # **SÓ COM `uniq`**, e a razão é medida: sem o MAC não há como resolver
        # QUAL placa, e escrever na primeira que aparecer poria o ganho de um
        # controle no microfone de outro. Um perfil que guarde o ganho só na
        # seção global não o aplica — e é por isso que quem GRAVA (a aba) grava
        # sempre no `controllers[uniq]`.
        estado_do_ganho = self._aplicar_ganho_do_mic(secao, uniq, resultado)
        if volume is None and muted is None:
            # Seção que existe só pelo `button_toggles_system` (ou perfil cujo
            # `muted` acabou de ser silenciado pela guarda acima): nada a
            # escrever, e "nada a escrever" não é uma chamada vazia ao applier.
            #
            # **O GANHO SOZINHO JÁ É OPINIÃO** — devolver `None` aqui depois de
            # o ter escrito faria o relatório dizer "este perfil não tem
            # microfone" sobre um perfil que acabou de mudar o ganho dela.
            return estado_do_ganho
        # O VETO DE `audio` SAIU — 14/09/2026, mesma decisão e mesma razão do
        # irmão `apply_speaker` logo acima.
        try:
            estado = _estado_da_secao(
                self.mic_applier(
                    None if volume is None else int(volume),
                    None if muted is None else bool(muted),
                    uniq=uniq,
                    origin=origin,
                )
            )
        except Exception as exc:
            estado = "falhou"
            logger.warning(
                "profile_mic_apply_failed",
                profile=profile.name,
                err=str(exc),
            )
        resultado["mic"] = estado
        return estado

    def _aplicar_ganho_do_mic(
        self,
        secao: Any,
        uniq: str | None,
        resultado: dict[str, str],
    ) -> str | None:
        """Escreve o `gain` desta seção na placa ALSA deste controle.

        Devolve o estado para o relatório, ou `None` quando não havia o que
        escrever. Best-effort como os irmãos: uma máquina sem `amixer` ou um
        controle no rádio não abortam a ativação do perfil.

        **O RELATÓRIO DIZ A DIFERENÇA ENTRE «NÃO PEDIU» E «NÃO DEU»**, e ela
        importa: `sem_placa` é a resposta honesta do controle no rádio (a placa
        segue o transporte, medido em 15/08) e não é falha — o número fica
        guardado e vale no dia em que ele voltar ao cabo.
        """
        pedido = getattr(secao, "gain", None)
        if pedido is None:
            return None
        # IMPORT TARDIO DE PROPÓSITO. `integrations.ganho_do_microfone` puxa
        # `app.audio_saida`, e `app` importa `profiles` — no topo isto seria um
        # ciclo. Tardio ele só custa na primeira ativação que tenha ganho, e o
        # perfil sem ganho nem carrega o módulo.
        from hefesto_dualsense4unix.integrations import ganho_do_microfone
        if not uniq:
            resultado["mic:ganho"] = "sem_uniq"
            return "sem_uniq"
        try:
            ficou = ganho_do_microfone.definir(str(uniq), int(pedido), [str(uniq)])
        except Exception as exc:  # pragma: no cover - defesa
            logger.warning("profile_mic_gain_failed", uniq=uniq, err=str(exc))
            resultado[f"mic:ganho:{uniq}"] = "falhou"
            return "falhou"
        estado = "sem_placa" if ficou is None else "aplicado"
        resultado[f"mic:ganho:{uniq}"] = estado
        return estado

    def reapply_speaker_on_connect(self, uniq: str | None = None) -> str | None:
        """Reaplica o volume do perfil ATIVO quando um controle (re)conecta.

        SOM-02/E4, item 3 das medições da sprint — a armadilha 4: a posse dos
        bytes de áudio morre com o cabo. `_volumes_audio` nasce vazio em cada
        handle e CADA conexão cria um handle novo, então desconectar e
        reconectar (ou reiniciar o daemon) apaga a posse e o volume: a chave
        `speaker` some do estado e o rótulo volta a "não ajustado". Persistir
        por perfil sem este gancho faria o volume voltar ao do firmware ao
        trocar o cabo, em silêncio.

        **Só reaplica quando o perfil ativo TEM opinião sobre aquela peça** —
        sem isso voltaríamos a tomar posse sem pedido a cada replug, que é o
        defeito que a E4 inteira existe para não cometer. Sem perfil ativo, sem
        opinião nenhuma ou sem applier: devolve `None` e não escreve nada. Com
        a trava manual de áudio armada devolve `"ignorado_trava_manual"` (e
        também não escreve): se ela mexeu no volume na mão, quem manda é ela —
        a reconexão não é ocasião para o perfil retomar o campo.

        **"A SEÇÃO" ERA SÓ A GLOBAL, E ISSO ERA O DEFEITO — SOM-ROTA-03,
        16/09/2026.** Este gancho olhava apenas `profile.speaker`, a seção
        GLOBAL. Só que o alto-falante é da PEÇA — decisão dela de 10/08 — e os
        perfis dela guardam o som exclusivamente em
        `controllers[uniq].speaker`, sem global nenhuma. Medido nos dois
        perfis dela: `global_speaker: null`, e este gancho devolvendo `None`
        para todos os uniqs. Efeito: **a escolha dela nunca voltava depois de
        um replug** — a última palavra ficava sendo a da adoção
        (`ROTA_PADRAO_DO_SOM`), e o `rota 3 + mudo` que ela gravou para uma
        peça sumia em silêncio ao trocar o cabo.

        E havia o mesmo defeito com o sinal trocado: quando a global existia,
        este gancho mandava a GLOBAL para o `uniq` que voltou, ignorando o
        override daquela peça — o replug pisava o ajuste dela.

        A cura reusa o que já existia e mantém a ordem que `apply` respeita
        (global na `:992`, peça na `:994`): o override da peça, quando há,
        entra por último e vence, pela mesma vista `model_copy` que
        `apply_controller_speakers` monta. Mesma família do PERFIL-MANDA-01 e
        do SOM-ROTA-02: o desejo dela existia e morria antes do aparelho.

        `origin="system"` de propósito: reconexão é o sistema reaplicando o
        que já estava configurado, nunca um gesto novo dela (mesma leitura do
        restore de boot).
        """
        nome = getattr(getattr(self, "store", None), "active_profile", None)
        if not nome:
            return None
        try:
            profile = o_que_vale(load_profile(str(nome)))
        except Exception as exc:
            logger.warning(
                "profile_speaker_reapply_load_failed", name=str(nome), err=str(exc)
            )
            return None
        override = None
        if uniq:
            # O MESMO `norm_mac` que o esquema usa para canonizar as chaves de
            # `controllers` (schema.py:1827). Sem ele a busca falha em SILÊNCIO
            # para qualquer chamador que passe o MAC com dois-pontos — o mapa
            # guarda 12 hex, e `aa:bb:…` não bate com `aabb…`. Pego pela régua
            # desta cura, não por leitura: a primeira versão procurava cru.
            from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

            chave = norm_mac(str(uniq)) or str(uniq)
            cfg = (getattr(profile, "controllers", None) or {}).get(chave)
            override = getattr(cfg, "speaker", None) if cfg is not None else None
        global_ = getattr(profile, "speaker", None)
        if override is None and global_ is None:
            return None
        estado = None
        # A ORDEM É A DE `apply`: o global escreve primeiro e a peça reescreve
        # por cima. Sem isso o replug devolveria o global a uma peça que tem
        # opinião própria — o defeito com o sinal trocado.
        if global_ is not None:
            estado = self.apply_speaker(profile, origin="system", uniq=uniq)
        if override is not None:
            vista = profile.model_copy(update={"speaker": override})
            estado = self.apply_speaker(vista, origin="system", uniq=uniq)
        return estado

    def reapply_mic_on_connect(self, uniq: str | None = None) -> str | None:
        """Devolve o MICROFONE daquela peça quando o controle (re)conecta.

        SOM-MIC-REPLUG-01 — 16/09/2026, a primeira das sete dívidas que a régua
        das quatro pernas declarou em `volta_no_replug`, e a mais cara delas
        porque o preço de errar é de PRIVACIDADE, não de conforto::

            perna     o que a régua mediu                estado
            VOLTA     `mic.muted` sobrevive ao replug?   DÍVIDA (16/09)

        O texto da dívida era: *"o LED do mudo volta (está em `_OUTPUT_FIELDS`),
        mas o MUDO em si não: `set_microphone_mute` não é chamado por nenhum
        caminho de adoção nem de reconexão"* — medido por varredura de
        `reapply`/`on_connect`/`after_connect`, em que só o alto-falante tinha
        gancho de replug.

        **O QUE ACONTECIA:** ela deixa o microfone MUDO, tira e repõe o cabo (ou
        o daemon reabre o handle depois de um EIO), e o microfone volta ABERTO —
        porque o firmware nasce assim e ninguém escreve nada. A pessoa continua
        achando que está em silêncio. Para um produto de acessibilidade, em que
        o microfone do controle é o canal de fala de quem o usa, isto é o defeito
        mais grave desta família: **o silêncio que o produto promete e não
        entrega**.

        Espelho do `reapply_speaker_on_connect` no `volume` — mesma ordem
        (global escreve, peça reescreve por cima), mesmo `norm_mac` para
        canonizar a chave de `controllers`, mesmo best-effort. O `origin` é
        `"replug"` e não `"system"`, porque é ele que abre a passagem
        ASSIMÉTRICA do `muted` em `apply_mic` — `True` atravessa, `False` não.
        A regra mora lá, em cópia única.

        O `volume` atravessa dos dois jeitos e sempre atravessou: ele é ganho de
        captura, não mexe no LED nem tira o botão físico de ninguém.

        **O MUDO VEM DO DONO — O-MUDO-E-DO-CONTROLE-01 (28/09/2026).** A
        decisão é dela (resposta 9 da noite de 27/09): *o mudo do microfone é
        do controle, e vale em todo jogo*. Ele mora no `maquina.json`
        (`utils.maquina.mudo_do_microfone`), e é de lá que esta reconexão o lê
        — nunca do perfil ativo, que só empresta o `volume` e o `gain`. Um
        `muted` que o perfil ainda carregue é tirado da vista antes de chegar
        ao `apply_mic`: o perfil de um jogo não fala pelo silêncio dela.

        Antes do dono o mudo tinha três cópias (o perfil, a sessão do daemon e
        o aparelho), e a reconexão depois de uma troca de perfil ou de um
        restart lia a cópia errada. O restart é o caso que a cura existe para
        fechar: a sessão morria com o daemon, e o perfil que o boot restaurava
        podia dizer outra coisa.
        """
        mudo = self._mudo_do_controle(uniq)
        lido = self._mic_do_perfil_ativo(uniq)
        if lido is None:
            # Perfil sem opinião sobre o microfone: só o CALAR do dono tem o
            # que escrever (o `False` não atravessa o replug, e é o default do
            # firmware). E ele não depende de o perfil carregar: a vista vazia
            # só leva a peça, e quem decide o que atravessa continua sendo o
            # `apply_mic`, em cópia única.
            if mudo is not True:
                return None
            profile = self._perfil_ativo_carregado()
            if profile is None:
                from hefesto_dualsense4unix.profiles.schema import MatchManual

                profile = Profile(name="o mudo do controle", match=MatchManual())
            global_, override = None, None
        else:
            profile, global_, override = lido
        estado = None
        if global_ is not None:
            # A ORDEM É A DE `apply`: o global escreve e a peça reescreve por
            # cima. O global nunca leva o mudo — ele não tem endereço, e o mudo
            # é de cada controle.
            secao = global_
            if getattr(global_, "muted", None) is not None:
                secao = global_.model_copy(update={"muted": None})
            estado = self.apply_mic(
                profile.model_copy(update={"mic": secao}), origin="replug", uniq=uniq
            )
        if override is not None or mudo is not None:
            from hefesto_dualsense4unix.profiles.schema import ControllerMicOverride

            peca = override if override is not None else ControllerMicOverride()
            peca = peca.model_copy(update={"muted": mudo})
            vista = profile.model_copy(update={"mic": peca})
            escrito = self.apply_mic(vista, origin="replug", uniq=uniq)
            if escrito is not None:
                estado = escrito
        return estado

    def _mudo_do_controle(self, uniq: str | None) -> bool | None:
        """O mudo que ela deixou no microfone DESTE controle, lido do dono.

        `True` = calou; `False` = ligou; `None` = nunca disse (ou o endereço
        não é de controle), e o microfone nasce no ar. Quem escreve é
        `hotkey.ligar_o_microfone` (o botão do plástico e o 🎙 da tela), pela
        API do `utils/maquina.py`. Nunca levanta: a conexão dela não vira
        traceback por um `maquina.json` ilegível — e ilegível vale como
        «nunca disse», que é o que a leitura do dono já devolve.
        """
        if not uniq:
            return None
        from hefesto_dualsense4unix.utils.maquina import mudo_do_microfone

        try:
            return mudo_do_microfone(str(uniq))
        except Exception:  # best-effort: a conexão dela não vira traceback
            logger.debug("mic_mudo_do_controle_ilegivel", exc_info=True)
            return None

    def _perfil_ativo_carregado(self) -> Any:
        """O `Profile` ativo lido do disco, ou `None` (sem ativo, ou não carrega)."""
        nome = getattr(getattr(self, "store", None), "active_profile", None)
        if not nome:
            return None
        try:
            return o_que_vale(load_profile(str(nome)))
        except Exception as exc:
            logger.warning(
                "profile_mic_reapply_load_failed", name=str(nome), err=str(exc)
            )
            return None

    def _mic_do_perfil_ativo(
        self, uniq: str | None = None
    ) -> tuple[Any, Any, Any] | None:
        """`(perfil, mic_global, mic_da_peça)` do perfil ATIVO, ou `None`.

        UM DONO SÓ PARA A RESOLUÇÃO, e é por isso que ela saiu de dentro de
        `reapply_mic_on_connect` em 17/09/2026: o nascimento do microfone
        (`daemon/subsystems/hotkey.nascer_no_ar`) precisa da MESMA pergunta —
        *"o perfil ativo diz alguma coisa sobre o microfone desta peça?"* — e
        uma segunda escrita dela seria a terceira cópia do mapa de
        `controllers`, que é a família de defeito que esta casa já pagou onze
        vezes. Aqui não há política nenhuma: a política do `replug` continua
        inteira em `apply_mic`. O MUDO não é lido daqui — ele é do controle
        (`_mudo_do_controle`, O-MUDO-E-DO-CONTROLE-01); o perfil só empresta o
        `volume` e o `gain`.

        `None` = não há perfil ativo, ele não carrega, ou ele não tem opinião
        sobre microfone (nem global, nem da peça).

        O `norm_mac` é o MESMO que o esquema usa para canonizar as chaves de
        `controllers` (schema.py): o mapa guarda 12 hex, e `aa:bb:…` não bate
        com `aabb…` — sem ele a busca falha em SILÊNCIO.
        """
        profile = self._perfil_ativo_carregado()
        if profile is None:
            return None
        override = None
        if uniq:
            from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

            chave = norm_mac(str(uniq)) or str(uniq)
            cfg = (getattr(profile, "controllers", None) or {}).get(chave)
            override = getattr(cfg, "mic", None) if cfg is not None else None
        global_ = getattr(profile, "mic", None)
        if override is None and global_ is None:
            return None
        return profile, global_, override

    def o_controle_pede_silencio(self, uniq: str | None = None) -> bool:
        """Ela calou o microfone DESTE controle? (NASCE-LIGADO-MIC-01)

        Existe para UMA pergunta, a do nascimento: *"posso pôr este microfone
        no ar sem passar por cima de um silêncio que ela pediu?"*. Quem
        responde é o dono do mudo (`_mudo_do_controle`, o `maquina.json`),
        desde a O-MUDO-E-DO-CONTROLE-01 (28/09/2026) — e não o perfil ativo: a
        decisão dela é que o mudo é do controle e vale em todo jogo.

        **POR QUE O NASCIMENTO PERGUNTA EM VEZ DE CONFIAR NA ORDEM.** O
        `reapply_mic_on_connect` acima também leva o mudo ao aparelho, e
        bastaria correr ANTES do nascimento para o byte ficar certo. Só que os
        dois lados não escrevem a mesma camada: o `replug` escreve o
        `common[9]` do FIRMWARE, e o nascimento levanta o CANAL e o `0x32` do
        rádio — deixar a ordem decidir entregaria o canal no ar de quem pediu
        silêncio, que é o defeito da SOM-MIC-REPLUG-01 (*"o silêncio que o
        produto promete e não entrega"*) voltando pela porta da frente. E o
        aparelho confirma o byte uma volta de leitura depois (63 voltas até
        29/09): lido logo após o replug, daria o VELHO. O dono responde na hora.

        `None` no dono é *"nunca disse"* e NÃO é silêncio — quem não diz nada
        nasce ligado, que é a ordem dela de 17/09/2026: *"os jogos e perfis tem
        que iniciar com todas as features ativadas por default."* (noqa-acento:
        citação dela)

        Nunca levanta: um dono ilegível vale como *"não pediu silêncio"*, e o
        nascimento segue. O lado inseguro seria o contrário — a conexão de um
        controle virando traceback no laço do daemon.
        """
        return self._mudo_do_controle(uniq) is True

    def select_for_window(self, window_info: dict[str, object]) -> Profile | None:
        """Escolhe o perfil MAIS ESPECÍFICO que case com a janela.

        Se nenhum perfil casa (inclusive fallback), retorna None. Chamado pelo
        autoswitch em W6.2.

        MODO-01 (B3): a assinatura histórica é PRESERVADA — quem só precisa do
        perfil (o `_profile_rule_matches_game` do lifecycle, a CLI, os dublês de
        teste) continua chamando isto. Quem precisa saber POR QUE a resposta foi
        `None` usa `select_for_window_ex`, que carrega o motivo junto.
        """
        profile, _motivo = self.select_for_window_ex(window_info)
        return profile

    def select_for_window_ex(
        self, window_info: dict[str, object]
    ) -> tuple[Profile | None, str]:
        """Como `select_for_window`, mas devolve `(perfil, motivo)`.

        O motivo é um dos `MOTIVO_*` do topo do módulo. É a metade que faltava
        da R-21 (MODO-01/B3): sem ele, o autoswitch não tinha como distinguir
        "nada casou com esta janela de desktop" de "é um JOGO e ninguém opina
        sobre ele" — e a segunda é a única em que existe algo a fazer sem trocar
        de perfil (ligar o modo jogo padrão).

        R-01 (auditoria 23/07): a ordenação era só por `priority`, e por isso um
        perfil catch-all podia vencer a regra própria do jogo. É o caso medido
        no disco da usuária: `vitoria` (MatchAny, prio 5) vencia qualquer perfil
        de jogo recém-criado, que nasce com prioridade 0 — ou seja, criar o
        perfil do jogo pela GUI **não resolvia** o problema que ela tentava
        resolver.

        Agora **especificidade vem antes de prioridade**: qualquer perfil que
        casou por critério real vence qualquer catch-all. Entre perfis de mesma
        especificidade a prioridade continua decidindo, o que preserva o tuning
        50-80 dos presets (Navegação 50 < FPS 60 < Aventura 70 < Ficticio07 80).

        Deliberadamente NÃO se introduz uma escada `window_class > regex`: isso
        reordenaria perfis de critério hoje empatados e mudaria comportamento já
        validado. A distinção fina entre "casou por regex solto" e "é a regra do
        jogo" mora em `perfil_e_regra_de_jogo`, usada por quem precisa dela.

        R-21 (auditoria 24/07): o R-01 acertou a ORDEM mas não a AUTORIDADE. Com
        a janela de um jogo em foco e nenhuma regra específica para ele (o caso
        medido: Jogo Fictício 11, `steam_app_2111190`, sem perfil próprio), a
        ordenação continuava elegendo o melhor dos catch-all — o `vitoria`
        (MatchAny, prio 5). Basta alternar para a janela `steam` (que casa
        `Navegação`, prio 50) e voltar para ter o ping-pong do journal de
        22-23/07, com lightbar/gatilhos/rumble diferentes a cada 18-28 s.

        Um genérico de DESKTOP não tem autoridade sobre uma janela de JOGO:
        quando a `wm_class` em foco é `steam_app_<id>` e os ÚNICOS candidatos são
        catch-all, a resposta honesta é None ("nenhum perfil opina sobre este
        jogo") — e o autoswitch retém o perfil corrente em vez de trocar. É
        exatamente a doutrina do `catch_all_sem_opiniao` de
        `lifecycle.apply_profile_suppression`, aplicada um nível acima: lá o
        catch-all não pode REVERTER a supressão; aqui ele não pode ENTRAR.

        MODO-01 (B3): o veto CONTINUA valendo — ele tinha razão própria e não é
        revogado aqui. O que muda é que ele deixou de ser mudo: em vez de um
        `None` indistinguível de "nada casou", devolve
        `MOTIVO_JOGO_SEM_PERFIL_PROPRIO`, e é o chamador que decide o que fazer
        com a informação (ligar o modo jogo padrão, sem trocar de perfil).
        Também cobre o caso vizinho que o veto nunca alcançou: janela de jogo com
        ZERO candidatos (nem catch-all no disco) é o mesmo silêncio, pelo mesmo
        motivo.

        O `match any` NÃO ENTRA EM SELEÇÃO AUTOMÁTICA NENHUMA — 01/10/2026,
        item 5 da `D-2909-O-HEFESTO-ABRE-NA-ESCOLHA-DELA`. O veto da R-21 valia
        só em janela de jogo; no terminal o Freestyle (o único `match any` da
        casa) era eleito, e às 17h31min19 de 29/09 ele trocou a escolha dela
        pelo terminal em foco. Perfil `match any` só entra pela mão dela; numa
        janela que não é jogo, quem decide é o autoswitch, com a escolha dela
        (`utils.session.a_escolha_dela`). O `e_catch_all` fica, para os donos
        que o leem por outra razão (a supressão de desktop, a política de
        vibração, a dica do Salvar).
        """
        casaram = [p for p in load_all_profiles() if p.matches(dict(window_info))]
        candidates = [p for p in casaram if not p.e_catch_all]
        wm_class = str(window_info.get("wm_class") or "")
        # **QUALQUER LANÇADOR, NÃO SÓ A STEAM — 21/09/2026, ordem dela:**
        # *"O PROJETO E SUAS FEATURES DEVEM FUNCIONAR INDEPENDENTE DO LANÇADOR
        # SER STEAM."* Esta linha perguntava «é da Steam?» e chamava a resposta
        # de `e_janela_de_jogo`; o nome já dizia a pergunta certa e o corpo
        # respondia outra. `e_endereco_de_jogo` é o dono dessa pergunta desde a
        # UNIFICA-PREDICADO-01 (11/09) e soma o carimbo `steam_app_<id>` ao
        # cadastro que o censo dos lançadores declara.
        #
        # **O QUE ISSO MUDA PARA A STEAM: NADA.** O primeiro degrau de
        # `e_endereco_de_jogo` é literalmente o predicado que estava aqui.
        #
        # **O QUE ISSO MUDA PARA O HEROIC: o veto passa a existir.** Com um jogo
        # nativo do Heroic em foco e só catch-all no disco, a linha antiga dizia
        # "não é jogo" e deixava o `vitoria` (MatchAny, prio 5) entrar por cima
        # do perfil que ela acabou de aplicar — que é o ping-pong da R-21 (§) em
        # outro lançador. O jogo por umu já se salvava por acidente: ele anuncia
        # `steam_app_<id>` e caía no carimbo.
        e_janela_de_jogo = e_endereco_de_jogo(wm_class)
        if not candidates:
            if not e_janela_de_jogo:
                self._ultimo_veto_catch_all = None
                return None, MOTIVO_SEM_CANDIDATO
            if casaram and self._ultimo_veto_catch_all != wm_class:
                self._ultimo_veto_catch_all = wm_class
                logger.info(
                    "profile_select_catch_all_sem_autoridade_em_jogo",
                    wm_class=wm_class,
                    candidatos=sorted(p.name for p in casaram),
                )
            return None, MOTIVO_JOGO_SEM_PERFIL_PROPRIO
        self._ultimo_veto_catch_all = None
        return self._melhor_candidato(candidates, wm_class), MOTIVO_SELECIONADO

    @staticmethod
    def _chave_de_selecao(profile: Profile) -> tuple[bool, int]:
        """Chave HISTÓRICA da escolha: especificidade e, só depois, prioridade.

        Preservada exatamente como era (R-01): `not e_catch_all` primeiro, para
        que qualquer regra real vença qualquer catch-all, e a prioridade em
        seguida. Maior tupla vence.
        """
        return (not profile.e_catch_all, profile.priority)

    def _nome_do_incumbente(self) -> str | None:
        """Nome do perfil que JÁ ESTÁ ATIVO, ou None quando não há.

        EMPATE-01: a fonte é o `StateStore` — o mesmo objeto que
        `activate()` escreve. Não se consulta `session.json` de propósito: ele
        guarda a última escolha MANUAL dela, que não é necessariamente o perfil
        vigente, e lê-lo aqui somaria I/O de disco a um caminho que roda a 2 Hz.
        Quem quiser o incumbente num `ProfileManager` só-leitura injeta o store
        do daemon (é o que `Daemon._manager_de_selecao` passou a fazer).

        Tolerante a dublê: um store falso pode devolver qualquer coisa, e só
        uma string não vazia é nome de perfil.
        """
        nome = getattr(self.store, "active_profile", None)
        return nome if isinstance(nome, str) and nome else None

    def _melhor_candidato(
        self, candidates: list[Profile], wm_class: str
    ) -> Profile:
        """Elege UM candidato — e o terceiro termo do desempate é declarado.

        EMPATE-01 (sprint 27/07). Até aqui a escolha era
        `sort(key=(not catch_all, priority), reverse=True)` e nada mais. Como o
        `sort` do Python é estável e o `load_all_profiles` entrega os arquivos
        em `sorted(glob("*.json"))`, todo empate caía na ORDEM ALFABÉTICA DO
        NOME DO ARQUIVO — que não é critério de ninguém, é acidente de `glob`.
        Medido no disco dela: `ficticio03.json` e `ficticio03_2.json` são idênticos
        fora o campo `name`, ambos empatam em prioridade 5, e quem vencia era
        `Ficticio03` — enquanto o perfil que ela deixou ativo era o `Ficticio03_2`.
        É um mecanismo direto para a queixa mais antiga desta casa, *"a config
        que eu deixo nunca é respeitada"*.

        O terceiro termo é o INCUMBENTE: em empate, o perfil que já está ativo
        continua. É a escolha deliberadamente mais conservadora do leque —
        não inventa hierarquia nova (nenhuma "data de modificação", nenhum
        "perfil padrão" a mais para ela administrar), não muda nada quando não
        há empate, e o que ele faz em uma frase é: **uma disputa sem critério
        deixa de derrubar o que estava valendo**.

        Quando o incumbente não está entre os empatados, o desempate segue
        sendo o histórico (o primeiro da ordem de carga) — mudar isso mudaria
        comportamento já validado sem que ninguém tenha pedido.
        """
        melhor = max(self._chave_de_selecao(p) for p in candidates)
        empatados = [p for p in candidates if self._chave_de_selecao(p) == melhor]
        if len(empatados) == 1:
            return empatados[0]
        incumbente = self._nome_do_incumbente()
        vencedor = empatados[0]
        if incumbente is not None:
            for candidato in empatados:
                if self._refers_same_profile(incumbente, candidato.name):
                    vencedor = candidato
                    break
        chave_log = (wm_class, vencedor.name)
        if self._ultimo_empate_logado != chave_log:
            self._ultimo_empate_logado = chave_log
            logger.info(
                "profile_select_empate_resolvido",
                wm_class=wm_class,
                empatados=sorted(p.name for p in empatados),
                vencedor=vencedor.name,
                incumbente=incumbente,
                prioridade=vencedor.priority,
            )
        return vencedor

    # --- PONTE-CONFIRMADA-01: a ponte gravada, por appid --------------------

    def perfil_do_appid(self, appid: object) -> Profile | None:
        """O perfil que é a REGRA deste jogo da Steam, ou None."""
        return perfil_do_appid(appid)

    def ponte_confirmada(self, appid: object) -> PonteConfirmada | None:
        """A ponte já CONFIRMADA neste jogo, ou None = ainda não sei.

        É a pergunta que a escada faz antes de trocar qualquer coisa, e é a
        única resposta que a faz parar. `None` aqui NÃO é "nada funciona": é
        "ninguém confirmou ainda" — a mesma disciplina do
        `sem_impedimento_conhecido` do prontuário.
        """
        return ponte_confirmada_do_appid(appid)

    def confirmar_ponte(
        self,
        appid: object,
        *,
        kind: str,
        gamepad_flavor: object = None,
        steam_input: bool = False,
        por: str = CONFIRMADA_POR_GESTO,
        quando: str | None = None,
        alinhar_o_modo: bool = False,
    ) -> Profile | None:
        """Carimba a ponte no perfil do jogo e GRAVA. None = não há perfil.

        O gesto dela (PS + R3 confirmando que esta pegou) e a escolha direta na
        aba de perfil entram pela MESMA porta, com `por=` dizendo qual foi —
        ver `CONFIRMADA_POR_GESTO`/`CONFIRMADA_POR_ESCOLHA`.

        `alinhar_o_modo` acrescenta o `mode` à mesma gravação — ver
        `alinhar_o_modo_com_a_ponte`, e por que carimbar sozinho não muda o
        próximo lançamento de um perfil que já opina. Uma gravação só, porque a
        pergunta é uma só: *"a ponte que ela deixou de pé"*.

        Devolve `None`, sem escrever nada, quando o jogo não tem perfil
        próprio: inventar um perfil aqui seria criar arquivo nas costas dela, e
        o produto já tem um caminho para isso (o editor). O chamador que
        quiser criar, cria e chama de novo.
        """

        def _carimbar(profile: Profile) -> Profile:
            carimbado = carimbar_ponte(
                profile,
                kind=kind,
                gamepad_flavor=gamepad_flavor,
                steam_input=steam_input,
                por=por,
                quando=quando,
            )
            if not alinhar_o_modo:
                return carimbado
            # MODO-DE-CONEXAO-01 (13/09/2026): o carimbo segue guardando a ponte
            # como sempre guardou; o `mode` alinhado recebe o CAMINHO dela, e a
            # máscara padrão do perfil fica como estava.
            return alinhar_o_modo_com_a_ponte(
                carimbado, kind=kind, caminho=gamepad_flavor
            )

        salvo = self._gravar_no_perfil_do_appid(
            appid, _carimbar, origem="ponte_confirmada", evento="ponte_confirmada_sem_perfil"
        )
        if salvo is None:
            return None
        logger.info(
            "ponte_confirmada",
            appid=str(appid),
            profile=salvo.name,
            kind=kind,
            gamepad_flavor=salvo.ponte.gamepad_flavor if salvo.ponte else None,
            steam_input=steam_input,
            por=por,
            modo_alinhado=alinhar_o_modo,
        )
        return salvo

    def alinhar_o_modo_do_appid(
        self, appid: object, *, kind: str, caminho: object = None
    ) -> Profile | None:
        """Grava no `mode` do perfil a ponte de pé, SEM carimbar. None = sem perfil.

        DOIS APERTOS NÃO PODEM CUSTAR A PARTIDA (29/08/2026). É a metade que
        falta quando a escada para no degrau caro: ela subiu até `xbox` com dois
        gestos, o próximo degrau (`native`) não alcança um processo já rodando,
        e a tentativa é encerrada. Sem esta gravação o `xbox` **evapora** — o
        próximo lançamento arma o `mode` de antes e ela paga os mesmos gestos.

        **E de propósito NÃO carimba.** Carimbar aqui mataria o caminho para o
        Nativo: `proximo_degrau` recusa rodar havendo carimbo, e o degrau que
        ela ainda pode querer nunca mais seria oferecido. Alinhando só o `mode`,
        o próximo lançamento entrega `xbox`, a escada pergunta o degrau
        seguinte, e com o jogo ainda fora `como_subir` responde `SUBIR_AGORA` —
        o Nativo é ARMADO no lançamento, que é exatamente o que a escada já
        sabia fazer e ninguém chamava.
        """
        salvo = self._gravar_no_perfil_do_appid(
            appid,
            lambda profile: alinhar_o_modo_com_a_ponte(
                profile, kind=kind, caminho=caminho
            ),
            origem="ponte_de_pe",
            evento="ponte_de_pe_sem_perfil",
        )
        if salvo is None:
            return None
        logger.info(
            "ponte_de_pe_alinhada_no_perfil",
            appid=str(appid),
            profile=salvo.name,
            kind=kind,
            caminho=salvo.mode.caminho if salvo.mode else None,
        )
        return salvo

    @staticmethod
    def _gravar_no_perfil_do_appid(
        appid: object,
        transformar: Callable[[Profile], Profile],
        *,
        origem: str,
        evento: str,
    ) -> Profile | None:
        """O ÚNICO `save_profile` do caminho por appid. None = não há perfil.

        Os dois escritores desta seção — o carimbo e o alinhamento do `mode` —
        respondem à mesma pergunta e por isso saem pela mesma porta: duas portas
        para o mesmo fato é como esta casa fabrica duas verdades (o achado do
        `.vdf` de 16/08, e a corrida do carimbo de 28/08).
        """
        profile = perfil_do_appid(appid)
        if profile is None:
            logger.info(evento, appid=str(appid))
            return None
        novo = transformar(profile)
        save_profile(novo, origem=origem)
        return novo

    @staticmethod
    def pontes_confirmadas() -> dict[str, dict[str, object]]:
        """A forma publicada: `{appid: ponte}` — ver `pontes_confirmadas`."""
        return pontes_confirmadas()


def _appids_do_perfil(profile: Profile) -> set[int]:
    """Os appids da Steam que ESTE perfil declara como sua regra.

    Uma regra de jogo é `match.window_class = ["steam_app_<appid>"]` — o mesmo
    formato que `simple_match.from_simple_choice` escreve e que
    `perfil_e_regra_de_jogo` reconhece. Aqui a lista inteira é varrida (e não só
    o primeiro elemento, como em `simple_match._detect_steam_appid`): um perfil
    escrito à mão pode cobrir dois appids, e ignorar o segundo faria a ponte
    confirmada sumir para um jogo que o arquivo nomeia.

    Catch-all e `MatchManual` não declaram appid nenhum, por construção: quem
    chegou por acidente não confirma ponte de ninguém.
    """
    if not isinstance(profile.match, MatchCriteria):
        return set()
    achados = {
        appid
        for wc in profile.match.window_class
        if (appid := steam_appid_from_wm_class(wc)) is not None
    }
    return achados


def _chave_do_appid(appid: object) -> int | None:
    """Aceita `2054970`, `"2054970"` e `"steam_app_2054970"` — um dono só.

    Os três chegam de lugares diferentes (o estado publica `int`, a allowlist e
    o prontuário guardam `str`, a janela em foco traz a `wm_class`), e obrigar
    cada chamador a normalizar é como se cria a divergência que faz a ponte
    "sumir" só num dos caminhos.
    """
    if isinstance(appid, bool):
        return None
    if isinstance(appid, int):
        return appid if appid > 0 else None
    if isinstance(appid, str):
        texto = appid.strip()
        pela_classe = steam_appid_from_wm_class(texto)
        if pela_classe is not None:
            return pela_classe
        return int(texto) if texto.isdigit() and int(texto) > 0 else None
    return None


def perfil_do_appid(
    appid: object, *, profiles: list[Profile] | None = None
) -> Profile | None:
    """O perfil que é a regra deste appid, ou None.

    LEITURA ÚNICA (PONTE-CONFIRMADA-01, item 4). A janela, o `launch_env` e o
    prontuário precisam da MESMA resposta para "qual é o perfil deste jogo?", e
    cada um reimplementando o casamento é a receita das cinco cópias
    divergentes que o `profiles/steam_app.py` teve de unificar em 05/08.

    Empate — dois perfis nomeando o mesmo appid, que é REAL no disco dela
    (`ficticio03.json` e `ficticio03_2.json`, idênticos fora o nome): vence quem
    tem ponte confirmada, depois a maior prioridade, depois o nome em ordem.
    O primeiro termo é o que importa e é o único novo: entre um perfil que sabe
    a ponte e outro que não sabe, a resposta honesta é a de quem sabe — o
    contrário faria a escada rodar de novo num jogo já resolvido. Os outros
    dois só existem para a resposta ser DETERMINÍSTICA, e não a ordem do
    `glob`, que é o acidente que a EMPATE-01 nomeou.
    """
    alvo = _chave_do_appid(appid)
    if alvo is None:
        return None
    candidatos = [
        p
        for p in (profiles if profiles is not None else load_all_profiles())
        if alvo in _appids_do_perfil(p)
    ]
    if not candidatos:
        return None
    return max(
        candidatos,
        key=lambda p: (p.ponte is not None, p.priority, p.name),
    )


def ponte_confirmada_do_appid(
    appid: object, *, profiles: list[Profile] | None = None
) -> PonteConfirmada | None:
    """A ponte confirmada deste appid, ou None = **ainda não sei**.

    O `None` tem os dois sabores, e nenhum deles é "não funciona": o jogo não
    tem perfil próprio, ou tem e ninguém confirmou ponte nele ainda. Quem
    precisa distinguir chama `perfil_do_appid` junto.
    """
    profile = perfil_do_appid(appid, profiles=profiles)
    return profile.ponte if profile is not None else None


def pontes_confirmadas(
    profiles: list[Profile] | None = None,
) -> dict[str, dict[str, object]]:
    """`{appid: ponte}` de tudo que já foi confirmado, pronto para o estado.

    É a forma PUBLICADA (item 4 da PONTE-CONFIRMADA-01): quem monta o
    `state_full` do IPC e quem arma o lançamento não precisam abrir perfil
    nenhum nem conhecer o formato do `match` — chamam isto e leem o dicionário.
    Chave `str` porque é JSON, como o resto do estado; valor no formato do
    `PonteConfirmada.model_dump(mode="json")`.

    Só entram os appids COM carimbo. Publicar `{"2054970": null}` para todo
    jogo sem confirmação seria enviar a biblioteca inteira a 10 Hz para dizer
    "não sei" — e "não sei" já é a ausência da chave.

    O empate é resolvido por `perfil_do_appid`, e a delegação é o ponto: uma
    varredura própria aqui responderia pela ORDEM DE CARGA dos arquivos, e a
    janela passaria a mostrar uma ponte enquanto o launch armava outra para o
    mesmo jogo — divergência entre duas leituras da mesma casa, que é o defeito
    que esta frente existe para fechar. Os perfis são lidos UMA vez e passados
    adiante: a resposta é a mesma e o disco é tocado uma vez só.
    """
    todos = list(profiles if profiles is not None else load_all_profiles())
    com_carimbo = {
        appid
        for profile in todos
        if profile.ponte is not None
        for appid in _appids_do_perfil(profile)
    }
    saida: dict[str, dict[str, object]] = {}
    for appid in sorted(com_carimbo):
        ponte = ponte_confirmada_do_appid(appid, profiles=todos)
        if ponte is not None:
            saida[str(appid)] = ponte.model_dump(mode="json")
    return saida


def carimbar_ponte(
    profile: Profile,
    *,
    kind: str,
    gamepad_flavor: object = None,
    steam_input: bool = False,
    por: str = CONFIRMADA_POR_GESTO,
    quando: str | None = None,
) -> Profile:
    """Devolve uma CÓPIA do perfil com a ponte carimbada. Não grava.

    `model_copy` em vez de mutação: `Profile` é validado na borda, e a cópia
    passa pela validação de novo — um `kind` inválido morre aqui, com mensagem,
    em vez de virar um arquivo que o próximo load recusa.

    A máscara é normalizada por `normalizar_gamepad_flavor` (a mesma fronteira
    `str` solto → `Literal` fechado que o resto do daemon atravessa) e é
    DESCARTADA quando a ponte não é de gamepad: "modo nativo com máscara xbox"
    não é uma ponte, é ruído — e o esquema o recusa.
    """
    flavor = normalizar_gamepad_flavor(gamepad_flavor) if kind == "gamepad" else None
    dados: dict[str, object] = {
        "kind": kind,
        "gamepad_flavor": flavor,
        "steam_input": bool(steam_input),
        "confirmada_por": por,
    }
    if quando is not None:
        dados["confirmada_em"] = quando
    return profile.model_copy(update={"ponte": PonteConfirmada(**dados)})  # type: ignore[arg-type]


def alinhar_o_modo_com_a_ponte(
    profile: Profile, *, kind: str, caminho: object = None
) -> Profile:
    """Devolve uma CÓPIA do perfil com o `mode` igual à ponte de pé. Não grava.

    NOTA DATADA — MODO-DE-CONEXAO-01, 13/09/2026. Esta função escrevia a ponte
    em ``mode.gamepad_flavor``, a MÁSCARA, e deixou de escrever: o gesto dela
    anda por CAMINHOS (a regra dela de 13/09, citada na sprint), e o que volta
    ao perfil é ``mode.caminho``. A máscara padrão que o perfil já tinha fica
    intocada — reescrevê-la mudaria em silêncio o que o jogo vê. A regra da
    seção mora em :func:`secao_do_modo_com_o_caminho`, a mesma do chip.

    A MÁSCARA DO GESTO VOLTA PARA O PERFIL (29/08/2026). O carimbo só preenche
    o SILÊNCIO do perfil — `launch_env.arm_launch_profile` o lê apenas quando
    `mode is None`, e está escrito ali com todas as letras: *"o perfil manda"*.
    Logo, num perfil que TEM `mode`, carimbar sozinho não muda o próximo
    lançamento: ele arma o `mode` de novo, a divergência é gritada no journal, e
    ela aperta `PS + R3` outra vez.

    O preço, medido no journal dela em 7 dias: os 23 perfis de jogo dela pedem
    `dualsense`, ela joga em `xbox`, e o gesto foi apertado **24 vezes**. O
    carimbo não alcançava isso porque não é ele que arma.

    **Só o gesto DELA chama esta função** (`ponte_tentativa`, pelos dois
    caminhos do `tique_da_escada`), e é isso que a separa de *"trocar o modo de
    um jogo dela sem ela pedir"*: ela pediu, com o controle na mão.

    Os campos que já estavam no `mode` são PRESERVADOS: a troca de máscara não
    tem por que devolver o resto da seção ao default.
    Perfil SEM `mode` ganha um — é o que impede a ponte que ela acabou de subir
    de evaporar no fechamento do jogo, e o `kind`/`flavor` vêm da ponte de pé,
    não de um palpite.

    O `ProfileModeConfig` é RECONSTRUÍDO, e não `model_copy`ado: `model_copy`
    do pydantic v2 não revalida, e um `kind` fora da faixa viraria um arquivo
    que o próximo load recusa — o perfil dela deixando de abrir por causa de
    uma máscara. Aqui ele morre na borda, como no `carimbar_ponte` acima.
    """
    secao = secao_do_modo_com_o_caminho(profile.mode, kind=kind, caminho=caminho)
    return profile.model_copy(update={"mode": secao})


def secao_do_modo_com_o_caminho(
    atual: ProfileModeConfig | None, *, kind: str, caminho: object = None
) -> ProfileModeConfig:
    """A seção `mode` depois de o MODO mudar — o ESCRITOR ÚNICO do caminho.

    MODO-DE-CONEXAO-01, 13/09/2026. Um dono, dois chamadores: a escolha dela
    (:func:`gravar_o_modo_no_perfil_ativo`, pelo escritor do daemon, que o chip
    da aba Jogar e o PS + R3 alcançam desde a O-MODO-SE-GRAVA-ONDE-ELE-MUDA-01)
    e o alinhamento da escada (:func:`alinhar_o_modo_com_a_ponte`). Dois
    escritores para o mesmo campo é como o que ela escolhe numa porta some
    quando ela mexe na outra.

    A regra:

    * ``kind="gamepad"`` grava o ``caminho`` quando há um, e **não toca**
      ``gamepad_flavor`` — o modo não escreve a máscara (§D.1 da sprint);
    * os outros modos zeram só o ``caminho``: a máscara padrão fica. A poda de
      antes (*"JSON limpo"*) a apagava a cada Navegação do PS + R3 (13/09);
    * os demais campos que já estavam na seção são PRESERVADOS.

    RECONSTRUÍDO, e não `model_copy`ado: `model_copy` do pydantic v2 não
    revalida, e um `kind` fora da faixa viraria um arquivo que o próximo load
    recusa.
    """
    from hefesto_dualsense4unix.integrations.virtual_pad import normalizar_caminho

    campos: dict[str, object] = {} if atual is None else atual.model_dump()
    campos["kind"] = kind
    if kind == "gamepad":
        escolhido = normalizar_caminho(caminho)
        if escolhido is not None:
            campos["caminho"] = escolhido
    else:
        # A máscara padrão não é do modo, e a Navegação não a apaga (§D.1).
        campos["caminho"] = None
    return ProfileModeConfig(**campos)  # type: ignore[arg-type]


def nome_do_perfil_que_grava(do_daemon: object) -> str | None:
    """Em que perfil uma escolha do MOMENTO vai ser gravada — `None` quando nenhum.

    A regra é a da A-PERNA-QUE-FALTA-01 (11/09/2026), escrita no daemon em
    `IpcHandlersMixin._perfil_que_grava`, e desde 13/09/2026 ela mora AQUI: o PS +
    R3 também grava no perfil ativo (MODO-DE-CONEXAO-01, §D.4), e o gesto não
    passa pelo handler. Duas pernas: o nome que o daemon sabe
    (`store.active_profile`, que o chamador lê e passa em ``do_daemon``) e, sem
    ele, a escolha dela (`utils/session.resolve_boot_profile`, que pergunta a
    `a_escolha_dela`) — só se o perfil CARREGAR. «Sem escolha» é `None`, e o
    gesto recusa com o recado que aponta a aba Perfis.

    NUNCA LEVANTA: quem chama é rota de escrita de um gesto dela.
    """
    if isinstance(do_daemon, str) and do_daemon:
        return do_daemon
    try:
        from hefesto_dualsense4unix.profiles.loader import load_profile as _carregar
        from hefesto_dualsense4unix.utils.session import resolve_boot_profile

        do_disco = resolve_boot_profile()
        if not isinstance(do_disco, str) or not do_disco:
            return None
        _carregar(do_disco)  # só a confirmação; quem grava recarrega
    except Exception as exc:
        logger.debug("perfil_que_grava_sem_perna_de_disco", err=str(exc))
        return None
    return do_disco


def secao_do_mouse_da_navegacao(
    atual: ProfileMouseConfig | None,
    *,
    ligado: bool,
    velocidades: tuple[int, int] | None = None,
) -> ProfileMouseConfig:
    """A seção `mouse` depois de a Navegação ligar ou desligar o mouse — o dono.

    O-MOUSE-SEGUE-A-NAVEGACAO-01 (29/09/2026). Dois chamadores, uma regra: a
    entrada à mão na Navegação (que grava ``enabled: true`` junto com o modo,
    :func:`gravar_o_modo_no_perfil_ativo`) e o «Status do Modo» da aba
    Navegação (:func:`gravar_a_navegacao_no_perfil_ativo`). Só o ``enabled``
    muda; as velocidades que a seção já tinha FICAM (quem as escreve são as
    duas barras da aba). O perfil sem a seção ganha uma com as velocidades
    VIVAS (``velocidades``), que são as que o mouse está usando: a mesma
    leitura que a janela fazia (`a06_navegacao._secao_do_mouse`). Sem elas,
    as do esquema.

    RECONSTRUÍDA, e não `model_copy`ada, pela razão de
    :func:`secao_do_modo_com_o_caminho`: o pydantic v2 não revalida no
    `model_copy`.
    """
    if atual is not None:
        campos: dict[str, object] = atual.model_dump()
    elif velocidades is not None:
        campos = _velocidades_que_nao_sao_do_computador(velocidades)
    else:
        campos = {}
    campos["enabled"] = bool(ligado)
    return ProfileMouseConfig(**campos)  # type: ignore[arg-type]


def _velocidades_que_nao_sao_do_computador(
    velocidades: tuple[int, int],
) -> dict[str, object]:
    """As velocidades vivas que a seção nova leva: só as que o computador não guarda.

    O-QUE-E-DO-COMPUTADOR-NAO-MUDA-COM-O-JOGO-01. A velocidade é do computador,
    e as vivas SÃO as dele quando ele as declara. Copiá-las para a seção nova
    do jogo fazia o jogo sobrepor o cartão do mouse sem ela pedir: a marca
    virava o nome do jogo, e mudar a velocidade no PC deixava de chegar a ele
    (medido na conferência de 02/10/2026, entrando na Navegação à mão). O
    campo que o computador guarda fica no de fábrica do esquema, que não é
    escolha (``o_padrao_do_computador.escolhas_globais_do_jogo``), e a vista
    põe o do computador por baixo. Sem o do computador, a viva entra, como
    antes (O-MOUSE-SEGUE-A-NAVEGACAO-01).
    """
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import (
        velocidades_do_computador,
    )

    do_computador = velocidades_do_computador()
    return {
        campo: viva
        for campo, viva, do_pc in zip(
            ("speed", "scroll_speed"), velocidades, do_computador, strict=True)
        if do_pc is None
    }


def gravar_o_modo_no_perfil_ativo(
    nome: str | None,
    *,
    kind: str,
    caminho: object = None,
    porta: str,
    mouse_ligado: bool | None = None,
    velocidades: tuple[int, int] | None = None,
) -> Profile | None:
    """O modo escolhido vai ao perfil ATIVO, na hora. None = não gravou.

    MODO-DE-CONEXAO-01, §D.4 (13/09/2026), pela palavra dela: *"inclusive o
    ps +r3 e isso fica setado no perfil"*. Até aqui o gesto só deixava rastro
    depois de 180 s de jogo aberto, e no perfil do JOGO; agora ele grava no
    perfil que está valendo logo que o aparelho confirma, sem esperar e sem
    precisar de jogo.

    UM CHAMADOR SÓ — O-MODO-SE-GRAVA-ONDE-ELE-MUDA-01 (29/09/2026):
    `Daemon.gravar_o_modo_escolhido`, que os três setters do modo chamam
    depois do aparelho. O chip da aba Jogar gravava pela janela, e só com a
    resposta no prazo; o PS + R3 gravava por aqui, com `origem="ps_r3"` fixo,
    e o diário dizia PS + R3 sobre um clique. Agora a `porta` (``"ipc"`` ou
    ``"controle"``) vai ao `profile_salvo` e à linha
    `modo_escolhido_gravado_no_perfil`.

    `mouse_ligado` (O-MOUSE-SEGUE-A-NAVEGACAO-01, 29/09/2026): a entrada à mão
    na Navegação grava, NA MESMA GRAVAÇÃO, o ``mouse.enabled`` que ela deixou
    de pé (:func:`secao_do_mouse_da_navegacao`); ``None`` não toca a seção.

    NADA MUDOU, NADA SE GRAVA: o `.json` dela não ganha uma versão idêntica a
    cada aperto repetido.
    """
    if not nome:
        return None
    profile = load_profile(nome)
    antes = profile.mode
    depois = secao_do_modo_com_o_caminho(antes, kind=kind, caminho=caminho)
    mudou: dict[str, Any] = {}
    if antes is None or antes.model_dump() != depois.model_dump():
        mudou["mode"] = depois
    if mouse_ligado is not None:
        mouse = secao_do_mouse_da_navegacao(
            profile.mouse,
            ligado=mouse_ligado,
            velocidades=velocidades,
        )
        if profile.mouse is None or profile.mouse.model_dump() != mouse.model_dump():
            mudou["mouse"] = mouse
    if not mudou:
        return profile
    novo = profile.model_copy(update=mudou)
    save_profile(novo, origem=porta)
    logger.info(
        "modo_escolhido_gravado_no_perfil",
        profile=novo.name,
        kind=kind,
        caminho=depois.caminho,
        porta=porta,
        **({"mouse_enabled": mudou["mouse"].enabled} if "mouse" in mudou else {}),
    )
    return novo


def gravar_a_navegacao_no_perfil_ativo(
    nome: str | None,
    *,
    ligado: bool,
    porta: str,
    velocidades: tuple[int, int] | None = None,
) -> Profile | None:
    """O «Status do Modo» vai ao perfil ATIVO: ``mouse.enabled`` e ``teclado_emulado``.

    O-MOUSE-SEGUE-A-NAVEGACAO-01 (29/09/2026), commit 3. O interruptor da aba
    Navegação liga e desliga mouse E teclado, e a janela gravava os dois pela
    própria mão depois das duas respostas (`a06_navegacao._guardar_no_perfil`):
    quem gravava era quem não tinha aplicado. Agora um chamador só,
    `Daemon.definir_o_status_da_navegacao`, depois do aparelho.

    Os dois lados vão NA MESMA GRAVAÇÃO (a decisão D2 de 05/09/2026): gravar só
    o mouse deixaria o perfil dizendo *mouse desligado, teclado ligado*, um
    estado que o interruptor não sabe produzir. Desde 01/10/2026 o lado do
    teclado vai pelo dono do cartão do computador (o perfil, só quando ele já
    sobrepõe o teclado), e o ``mouse.enabled``, que é do jogo, fica aqui.
    A seção do mouse sai do dono, :func:`secao_do_mouse_da_navegacao`: só o
    ``enabled`` muda, e as velocidades que a seção já tinha ficam.

    NADA MUDOU, NADA SE GRAVA. None = não havia perfil a gravar.
    """
    if not nome:
        return None
    profile = load_profile(nome)
    mouse = secao_do_mouse_da_navegacao(
        profile.mouse, ligado=ligado, velocidades=velocidades
    )
    mudou: dict[str, Any] = {}
    if profile.mouse is None or profile.mouse.model_dump() != mouse.model_dump():
        mudou["mouse"] = mouse
    # O TECLADO É DO COMPUTADOR (O-QUE-E-DO-COMPUTADOR-NAO-MUDA-COM-O-JOGO-01):
    # vai ao perfil só quando ele já sobrepõe o cartão do teclado; nos outros
    # casos, ao computador, pelo dono. O ``mouse.enabled`` fica no perfil: é do
    # jogo (``DO_JOGO``).
    from hefesto_dualsense4unix.profiles import o_padrao_do_computador as opc

    if opc.onde_grava("teclado", profile) == opc.JOGO:
        if profile.teclado_emulado is not bool(ligado):
            mudou["teclado_emulado"] = bool(ligado)
    elif opc.o_computador().global_.teclado_emulado is not bool(ligado):
        opc.gravar("teclado", {"teclado_emulado": bool(ligado)}, perfil_ativo=nome,
                   origem=porta)
    if not mudou:
        return profile
    novo = profile.model_copy(update=mudou)
    save_profile(novo, origem=porta)
    logger.info(
        "status_da_navegacao_gravado_no_perfil",
        profile=novo.name,
        ligado=bool(ligado),
        porta=porta,
        secoes=sorted(mudou),
    )
    return novo


def chave_de_peca_que_grava(alvo: str) -> str | None:
    """A chave sob a qual é SEGURO gravar a escolha de UMA peça, ou `None`.

    A REGRA MUDOU DE CASA, NÃO DE CONTEÚDO — TROCA-DENTRO-DO-JOGO-01,
    14/09/2026, pelo mesmo motivo que trouxe o `nome_do_perfil_que_grava` para
    cá em 13/09: o gesto não passa pelo handler do socket, e uma segunda cópia
    lá seria a próxima a divergir. O texto de origem está em
    `IpcHandlersMixin._chave_de_peca_que_grava`, que agora chama esta.

    As duas condições, e as duas são verificáveis:

    - **doze dígitos hex** — é o que um MAC é. Um `path:` ou um
      `usb-0000:00:14.0-3` não passa. `norm_mac` sozinho NÃO serve para gravar
      (medido em 04/09/2026): ``norm_mac("path:/dev/input/event9")`` devolve
      ``"adeee9"``, uma chave que parece boa e que peça nenhuma casa;
    - **não é vpad** (`02fe…`, `broker.hidraw_broker.VPAD_UNIQ_PREFIX`) — o
      gamepad virtual não é uma peça de plástico.
    """
    from hefesto_dualsense4unix.broker.hidraw_broker import VPAD_UNIQ_PREFIX
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    chave = norm_mac(alvo)
    if not chave or len(chave) != 12:
        return None
    if chave.startswith(VPAD_UNIQ_PREFIX):
        return None
    return chave


def gravar_a_mascara_no_perfil_ativo(
    nome: str | None, *, chave: str | None, mascara: str | None
) -> tuple[str | None, bool, str | None]:
    """A máscara de UMA peça no perfil ATIVO — a irmã de `gravar_o_modo_no_perfil_ativo`.

    Devolve ``(nome do perfil, gravou?, motivo de não ter gravado)``. O motivo é
    `None` quando gravou — e é ele que a tela mostra em vez de um "aplicado"
    sobre nada.

    MASCARA-NO-PERFIL-01 (08/09/2026) escreveu isto dentro do handler do socket;
    a TROCA-DENTRO-DO-JOGO-01 (14/09/2026) trouxe para cá, junto do modo, porque
    agora existem DOIS gestos que gravam sem passar pelo socket (o chip da aba
    Jogar pelo IPC, e o PS + L3 pelo controle).

    NADA MUDOU = NÃO REGRAVA. Um `save_profile` troca a data do arquivo e faz o
    daemon reaplicar o perfil inteiro; no meio de uma partida isso não é de
    graça — a reaplicação passa por `apply_controller_mascaras`, e é justamente
    ela que pode derrubar vpad.

    A ENTRADA VAZIA SOME DO MAPA: um `uniq` apontando para `{}` no JSON faria a
    próxima leitura achar que aquela peça tem opinião, e a coluna "Ajuste
    próprio" da aba Perfis acenderia sobre nada.
    """
    from hefesto_dualsense4unix.profiles.schema import ControllerOverrides

    if not chave:
        return None, False, "sem_endereco"
    if not nome:
        return None, False, "sem_perfil"
    perfil = load_profile(nome)
    atuais = dict(perfil.controllers or {})
    dele = atuais.get(chave) or ControllerOverrides()
    if getattr(dele, "mascara", None) == mascara:
        return nome, False, "sem_mudanca"
    novo = dele.model_copy(update={"mascara": mascara})
    if all(
        getattr(novo, campo, None) is None for campo in ControllerOverrides.model_fields
    ):
        atuais.pop(chave, None)
    else:
        atuais[chave] = novo
    save_profile(perfil.model_copy(update={"controllers": atuais or None}))
    logger.info(
        "gamepad_mascara_gravada_no_perfil", uniq=chave, perfil=nome, mascara=mascara
    )
    return nome, True, None


def _estado_da_secao(valor: object) -> str:
    """Normaliza o retorno de um applier de perfil (R-03).

    O daemon real devolve o vocabulário de `daemon.lifecycle`
    (`"aplicado"`, `"adiado_lock_manual"`, `"ignorado_*"`). Dublês de teste,
    a CLI e appliers de terceiros devolvem `None`/bool — e nesse caso a leitura
    honesta é "aplicado": quem não sabe adiar não pode fabricar um adiamento no
    relatório que a GUI vai mostrar.
    """
    return valor if isinstance(valor, str) else "aplicado"


def resolve_key_bindings(
    raw: dict[str, list[str]] | None,
) -> dict[str, KeyBinding]:
    """Resolve um mapping CRU de key_bindings (button→tokens) para o device.

    Mesmas regras de `_to_key_bindings`, mas recebe o mapping cru em vez de um
    `Profile` — usado por `profile.apply_draft` (DraftApplier) para empurrar os
    bindings editados na aba Teclado ao device vivo sem reativar o perfil do
    disco (BUG-FOOTER-APPLY-IGNORA-KEYBINDINGS-01).

    Regras (FEAT-KEYBOARD-PERSISTENCE-01):
    - `None` → herda `DEFAULT_BUTTON_BINDINGS` completo.
    - `{}` → vazio (teclado silencioso; usuário removeu todos os bindings).
    - dict parcial → override isolado; **não mescla com defaults**.
    """
    if raw is None:
        return dict(DEFAULT_BUTTON_BINDINGS)
    return {button: tuple(tokens) for button, tokens in raw.items()}


def _to_key_bindings(profile: Profile) -> dict[str, KeyBinding]:
    """Resolve `Profile.key_bindings` em mapping pronto para o device.

    Converte `list[str]` do schema em `tuple[str, ...]` (KeyBinding). Delega a
    resolução das regras (None/{}/parcial) a `resolve_key_bindings`.
    """
    return resolve_key_bindings(profile.key_bindings)


def _controllers_to_specs(
    controllers: dict[str, ControllerOverrides] | None,
    global_leds: LedsConfig | None = None,
) -> dict[str, OutputSpec]:
    """Converte o mapa `controllers` do perfil em `OutputSpec` por MAC.

    PERFIL-04 (sprint perfis-por-controle): o vocabulário parcial se
    preserva — seção ausente no override (`None`) vira campo `None` no spec
    ("sem opinião": o merge POR CAMPO do backend herda o padrão broadcast).

    Fix do review (2026-07-16, MED): a parcialidade vale também DENTRO da
    seção — só campos EXPLICITAMENTE escritos no JSON (``model_fields_set``
    do pydantic) entram no spec; campo não escrito vira ``None`` e herda o
    global no merge do backend, em paridade com o applier IPC. Antes, os
    defaults do schema densificavam os campos ausentes (player-LEDs todos
    apagados, brilho 1.0, gatilho ``Off``) e pisavam o global do controle —
    a resolução-por-objeto refutada pelo sprint doc, um nível abaixo.

    Cor e brilho formam UM campo no backend (o RGB pré-escalado); quando o
    override escreve a COR, o brilho é resolvido de ``global_leds`` (a seção
    global do perfil) AQUI na borda e escala o RGB pelo MESMO caminho da
    seção global (`LedSettings.apply_brightness`): o que fica registrado no
    mapa do backend — e reaplicado no hotplug — é a cor JÁ escalada, em
    paridade com o broadcast. Entradas sem nenhum campo escrito são puladas.

    R-20 item 2 (auditoria 23/07): override que escreve SÓ o brilho deixou
    de virar cor. Antes ele resolvia `lightbar` do global só para poder
    escalar — e, como o override por-uniq vence a camada AUTOMÁTICA, ajustar
    o brilho de um controle MATAVA a cor do slot dele (o achado
    `brilho-por-controle-materializa-cor-global`). Esse caso sai daqui e vai
    para `_controllers_to_led_scales`, que registra um FATOR aplicado sobre a
    BASE do merge (o global e a automática), nunca sobre este override — a cor
    daqui já sai escalada, e o fator por cima dela era o brilho entrando duas
    vezes (A-BARRA-NAO-ESCURECE-AO-REAPLICAR-01).
    """
    out: dict[str, OutputSpec] = {}
    for uniq, cfg in (controllers or {}).items():
        trigger_left: TriggerEffect | None = None
        trigger_right: TriggerEffect | None = None
        if cfg.triggers is not None:
            lados = cfg.triggers.model_fields_set
            if "left" in lados:
                trigger_left = build_from_name(
                    cfg.triggers.left.mode, cfg.triggers.left.params
                )
            if "right" in lados:
                trigger_right = build_from_name(
                    cfg.triggers.right.mode, cfg.triggers.right.params
                )
        led: tuple[int, int, int] | None = None
        player_leds: tuple[bool, bool, bool, bool, bool] | None = None
        brilho_das_luzes: int | None = None
        if cfg.leds is not None:
            campos = cfg.leds.model_fields_set
            if "lightbar" in campos or _brilho_materializa_cor(cfg, global_leds):
                rgb = (
                    cfg.leds.lightbar
                    if "lightbar" in campos or global_leds is None
                    else global_leds.lightbar
                )
                brilho = (
                    cfg.leds.lightbar_brightness
                    if "lightbar_brightness" in campos or global_leds is None
                    else global_leds.lightbar_brightness
                )
                settings = LedSettings(
                    lightbar=rgb, brightness_level=float(brilho)
                )
                # O PRETO NÃO É COR, e aqui ele era a peça inteira: a do
                # controle dela guardava `[0,0,0]` e apagava a barra em toda
                # conexão. Ver `led_control.cor_escolhida` — `None` devolve o
                # controle à paleta automática do número.
                led = (
                    None
                    if cor_escolhida(rgb) is None
                    else settings.apply_brightness(settings.brightness_level).lightbar
                )
            if "player_leds" in campos:
                player_leds = _to_led_settings(cfg.leds).player_leds
            # O BRILHO DAS LUZES DE NÚMERO DESTE CONTROLE — a linha LEDs da aba
            # Iluminação grava aqui (24/09/2026). Só quando foi escrito: um
            # override que fala de cor não densifica o brilho, que continua o
            # do global.
            if "player_led_brightness" in campos:
                brilho_das_luzes = degrau_do_brilho_das_luzes(
                    cfg.leds.player_led_brightness
                )
        if (
            trigger_left is None
            and trigger_right is None
            and led is None
            and player_leds is None
            and brilho_das_luzes is None
        ):
            continue
        out[uniq] = OutputSpec(
            trigger_left=trigger_left,
            trigger_right=trigger_right,
            led=led,
            player_leds=player_leds,
            player_led_brightness=brilho_das_luzes,
        )
    return out


def _controllers_na_economia(
    controllers: dict[str, ControllerOverrides] | None,
    profile: Profile,
    mesa: bool,
    em_economia: frozenset[str] = frozenset(),
) -> dict[str, ControllerOverrides]:
    """O mapa por controle com a economia posta em quem ela vale.

    O-MODO-ECONOMIA-POR-CONTROLE-01 (25/09/2026). ``em_economia`` são os
    ``uniq`` cujo controle ligou a sua economia (``maquina.json`` →
    ``controles[<uniq>].economia``, :func:`controles_em_economia`), e ``mesa``
    é o Perfil Global de Bateria em «Bateria longa». Para cada peça, pergunta
    ao dono da regra (:func:`economia_vale`) e devolve a luz, os gatilhos e a
    vibração dela no teto (:func:`leds_na_economia`,
    :func:`gatilhos_na_economia`, :func:`vibracao_na_economia`). Quem leva ao
    aparelho são os três conversores de sempre — ``_controllers_to_specs``,
    ``_controllers_to_led_scales`` e ``_controllers_to_rumble_scales`` —, que
    recebem este mapa em vez do do disco.

    A peça que ligou a economia e que o perfil não cita ENTRA no mapa: a
    economia é do controle, não do perfil, e vale em todo jogo.

    Com a MESA em economia, a seção global já saiu no teto
    (:func:`_perfil_na_economia`), então a peça só põe no teto o que ELA
    escreveu; sem a mesa, a peça que ligou a sua herda do perfil o que não
    escreveu, e põe no teto também.
    """
    herdar = not mesa
    rumble = getattr(profile, "rumble", None)
    politica = getattr(rumble, "policy", None)
    custom = getattr(rumble, "custom_mult", None)
    todos: dict[str, ControllerOverrides] = dict(controllers or {})
    for uniq in sorted(em_economia):
        todos.setdefault(uniq, ControllerOverrides())
    out: dict[str, ControllerOverrides] = {}
    for uniq, cfg in todos.items():
        if not economia_vale(uniq in em_economia, mesa):
            out[uniq] = cfg
            continue
        out[uniq] = cfg.model_copy(
            update={
                "leds": leds_na_economia(
                    cfg.leds, profile.leds if herdar else None
                ),
                "triggers": gatilhos_na_economia(
                    cfg.triggers, profile.triggers if herdar else None
                ),
                "rumble": vibracao_na_economia(
                    cfg.rumble, politica, custom, mesa=mesa
                ),
            }
        )
    return out


def _perfil_na_economia(
    profile: Profile,
    mesa: bool,
    em_economia: frozenset[str] = frozenset(),
) -> Profile:
    """A VISTA do perfil que vai ao aparelho, com a economia posta.

    ``mesa`` é o Perfil Global de Bateria em «Bateria longa»
    (``schema.economia_da_mesa``): a seção global da luz e dos gatilhos vai no
    teto, e com ela todo controle que não escreveu a sua — inclusive o que se
    conectar depois, porque o hotplug aplica o padrão desta ativação. A
    vibração da mesa não é posta aqui: o funil já a corta
    (``core.rumble._effective_mult``), e pôr de novo cortaria duas vezes.

    Mesa e controles sem economia devolvem O MESMO objeto — a ativação de quem
    não ligou nada é byte-idêntica à de antes desta sprint.
    """
    if not mesa and not em_economia:
        return profile
    update: dict[str, Any] = {
        "controllers": _controllers_na_economia(
            profile.controllers, profile, mesa, em_economia
        ),
    }
    if mesa:
        update["leds"] = leds_do_perfil_na_economia(profile.leds)
        update["triggers"] = gatilhos_do_perfil_na_economia(profile.triggers)
    return profile.model_copy(update=update)


def _controllers_to_procedencias(
    controllers: dict[str, ControllerOverrides] | None,
) -> dict[str, object]:
    """PARA QUAL NÚMERO cada cor do perfil foi escolhida (`{uniq: procedência}`).

    O par de `_controllers_to_specs`, e ele nasceu em 08/09/2026 com o campo
    `LedsConfig.lightbar_para_o_numero`. A decisão de produto do dia:
    *"quando o número daquele aparelho muda, a cor gravada é FÓSSIL e sai
    sozinha, caindo de volta na paleta automática"*.

    Só entra quem escreveu a COR (`lightbar` em `model_fields_set`) — brilho
    sozinho não materializa cor (R-20 item 2) e não tem procedência a
    declarar. Override que escreveu a cor SEM o campo novo entra como
    ``LEGADO``: é todo perfil anterior a este dia, e o resolvedor volta a
    provar fóssil pela forma para eles (`core/led_control.py::_e_fossil`).
    """
    out: dict[str, object] = {}
    for uniq, cfg in (controllers or {}).items():
        if cfg.leds is None or "lightbar" not in cfg.leds.model_fields_set:
            continue
        numero = cfg.leds.lightbar_para_o_numero
        out[uniq] = LEGADO if numero is None else int(numero)
    return out


def _publicar_camada(
    publicar: Any,
    overrides: dict[str, OutputSpec],
    procedencias: dict[str, object],
) -> None:
    """Publica a camada de overrides levando a procedência, quando ela cabe.

    `TypeError` é a queda, e não um `inspect.signature`: backend de outra
    árvore, dublê de teste e `FakeController` implementam a porta com a
    assinatura antiga, e a cor continua chegando neles — só sem o carimbo,
    que é exatamente o estado `LEGADO`. Chamar e cair é mais barato e mais
    honesto que interrogar a assinatura de um objeto que pode ser um `Mock`
    (que aceita QUALQUER assinatura e engoliria o argumento em silêncio).
    """
    try:
        publicar(overrides or None, procedencias=procedencias or None)
    except TypeError:
        publicar(overrides or None)


def _aplicar_com_procedencia(
    aplicar: Any, uniq: str, spec: OutputSpec, procedencia: object
) -> None:
    """`apply_output_for` com o carimbo, e a MESMA queda do `_publicar_camada`.

    Sem o carimbo aqui, o caminho histórico (backend sem camadas) reescrevia
    a cor do perfil pela porta que carimba "escolha de agora" — e um fóssil
    do disco viraria escolha viva no ato de ser carregado.
    """
    try:
        aplicar(uniq, spec, procedencia_da_cor=procedencia)
    except TypeError:
        aplicar(uniq, spec)


def _brilho_materializa_cor(
    cfg: ControllerOverrides, global_leds: LedsConfig | None
) -> bool:
    """True quando o brilho por-controle ainda precisa virar cor (R-20 item 2).

    Só no caso degenerado: a escala relativa é `brilho_do_controle /
    brilho_global`, e com brilho global 0 (ou sem seção global para comparar)
    a cor resolvida JÁ é preta — não há o que escalar de volta. Aí materializar
    é a única forma honesta de honrar o pedido dela, e o custo (perder a cor
    automática daquele controle) é o comportamento antigo, restrito a um canto
    que ninguém alcança sem zerar o brilho do perfil inteiro.
    """
    if cfg.leds is None or "lightbar_brightness" not in cfg.leds.model_fields_set:
        return False
    return global_leds is None or float(global_leds.lightbar_brightness) <= 0.0


def _controllers_to_led_scales(
    controllers: dict[str, ControllerOverrides] | None,
    global_leds: LedsConfig | None = None,
) -> dict[str, float]:
    """Escala de brilho POR CONTROLE do perfil (R-20 item 2).

    Devolve `{uniq: fator}` para todo override que escreveu
    `lightbar_brightness`. O fator é RELATIVO ao brilho global —
    `brilho_do_controle / brilho_global` — porque a cor que ele escala (o
    global do perfil ou a paleta automática do slot) já vem escalada pelo
    global; multiplicar de novo pelo absoluto escureceria duas vezes.

    O BACKEND O APLICA SÓ NA BASE, nunca no override (`_scaled_led`), e por
    isso o override que também escreveu a COR entra aqui desde 25/09/2026
    (A-BARRA-NAO-ESCURECE-AO-REAPLICAR-01): a cor dele já saiu escalada da
    borda e o fator não a toca, mas a base dele é a cor do número, e é para
    ela que o controle volta quando a cor gravada é fóssil ou é o preto, que
    não é cor. Sem o fator, o fóssil do P2 a 50% voltava à cor do número no
    brilho do perfil, e o preto gravado com 30% acendia a paleta a 82%.

    Fator 1.0 não entra — é "sem opinião", e uma entrada inócua no mapa só
    custaria uma cópia de `_DesiredOutput` a cada resolução.
    """
    out: dict[str, float] = {}
    if global_leds is None:
        return out
    base = float(global_leds.lightbar_brightness)
    if base <= 0.0:
        # Degenerado: `_brilho_materializa_cor` cobre esse caso na outra ponta.
        return out
    for uniq, cfg in (controllers or {}).items():
        if cfg.leds is None:
            continue
        if "lightbar_brightness" not in cfg.leds.model_fields_set:
            continue
        fator = float(cfg.leds.lightbar_brightness) / base
        if fator == 1.0:
            continue
        out[uniq] = fator
    return out


#: Política de intensidade que o daemon assume quando NINGUÉM opinou — o
#: default de `DaemonConfig.rumble_policy`. É o denominador honesto do fator
#: por unidade num perfil sem seção `rumble.policy` própria: sem opinião
#: global, o que o hardware recebe é o "balanceado" do daemon.
_RUMBLE_POLICY_PADRAO = "balanceado"


def _mult_da_politica(policy: str | None, custom_mult: float | None) -> float | None:
    """Multiplicador de uma política FIXA de rumble, ou None se não há.

    Fonte única: a MESMA tabela `RUMBLE_POLICY_MULT` que o daemon usa
    (`daemon.subsystems.rumble`), com import lazy — `profiles/` não importa
    `daemon/` no topo. `auto` devolve None de propósito: ele não é um número,
    é uma função da bateria (ver `ControllerRumbleOverride`).
    """
    if policy is None:
        return None
    if policy == "custom":
        return None if custom_mult is None else float(custom_mult)
    from hefesto_dualsense4unix.daemon.subsystems.rumble import RUMBLE_POLICY_MULT

    return RUMBLE_POLICY_MULT.get(policy)


def fator_da_unidade(
    policy_da_peca: str | None,
    policy_global: str | None,
    custom_da_peca: float | None = None,
    custom_global: float | None = None,
) -> float | None:
    """O fator RELATIVO que uma peça registra contra o global do PERFIL.

    É o corpo da conta de :func:`_controllers_to_rumble_scales`, extraído em
    01/09/2026 porque a TELA precisava do mesmo número para dizer o que chega ao
    motor (`gui.aba_conexoes.forca_no_motor`). Enquanto ele estivesse só dentro
    do laço, a tela teria de reescrevê-lo — e o `?` da aba Conexões passou uma
    leva inteira afirmando "o global vale Sem teto" justamente por não ter de
    onde ler este denominador.

    ``None`` = não dá para calcular: política fora da tabela, ou base móvel (o
    global em ``auto``, cujo degrau muda com a bateria a cada tique). O
    denominador é a política do PRÓPRIO perfil quando ele tem uma; sem opinião,
    é o ``balanceado`` que o daemon assume.

    **NÃO é o que chega ao motor**: o valor que sai daqui multiplica o que a
    política VIVA do daemon já deixou passar (`core.rumble.forca_do_global`).
    Os dois "globais" são coisas diferentes, e confundi-los é o defeito que esta
    função existe para não deixar repetir.
    """
    base = _mult_da_politica(policy_global or _RUMBLE_POLICY_PADRAO, custom_global)
    if base is None or base <= 0.0:
        return None
    mult = _mult_da_politica(policy_da_peca, custom_da_peca)
    return None if mult is None else mult / base


def _controllers_to_rumble_scales(
    controllers: dict[str, ControllerOverrides] | None,
    global_rumble: Any | None = None,
) -> dict[str, float]:
    """Escala de VIBRAÇÃO por controle do perfil (POR-UNIDADE-01, 10/08/2026).

    Devolve `{uniq: fator}` — o mesmo contrato, campo por campo, de
    `_controllers_to_led_scales`, e pela MESMA razão de desenho: o valor que
    chega ao `set_rumble` do backend JÁ vem escalado pela política GLOBAL
    (`apply_rumble_policy` faz isso em todo caminho de rumble), então o que a
    unidade registra tem de ser RELATIVO — `mult_da_unidade / mult_global` —,
    senão a peça escalaria duas vezes.

    O denominador é a política do PRÓPRIO perfil quando ele tem uma; sem
    opinião global, é o `balanceado` que o daemon assume. Com o global em
    `auto`, o denominador é um número que muda com a bateria a cada tick — e
    aí a entrada é PULADA, com log: um fator contra denominador móvel faria a
    peça vibrar de forma imprevisível, e prometer isso seria pior do que não
    entregar. (O `auto` por unidade já é recusado na borda do esquema.)

    Fator 1.0 não entra — é "sem opinião", igual ao irmão dos LEDs.
    """
    out: dict[str, float] = {}
    policy_global = getattr(global_rumble, "policy", None) or _RUMBLE_POLICY_PADRAO
    custom_global = getattr(global_rumble, "custom_mult", None)
    base = _mult_da_politica(policy_global, custom_global)
    for uniq, cfg in (controllers or {}).items():
        if cfg.rumble is None:
            continue
        campos = cfg.rumble.model_fields_set
        if "policy" not in campos:
            continue
        if _mult_da_politica(cfg.rumble.policy, cfg.rumble.custom_mult) is None:
            continue
        if base is None or base <= 0.0:
            logger.info(
                "escala_de_vibracao_pulada_base_movel",
                uniq=uniq,
                policy_global=policy_global,
            )
            continue
        # A CONTA É DE :func:`fator_da_unidade`, e não deste laço — 01/09/2026.
        # A tela do teto por controle precisa do MESMO número para dizer o que
        # chega ao motor, e enquanto ele morasse aqui dentro ela o reescreveria.
        fator = fator_da_unidade(
            cfg.rumble.policy, policy_global, cfg.rumble.custom_mult, custom_global
        )
        if fator is None or fator == 1.0:
            continue
        out[uniq] = fator
    return out


def _to_led_settings(leds: LedsConfig) -> LedSettings:
    """Converte `LedsConfig` (schema de perfil) em `LedSettings` (camada de hardware).

    Propaga todos os campos relevantes: lightbar RGB, brightness_level
    e player_leds. Armadilha A-06 resolvida para brightness (FEAT-LED-BRIGHTNESS-02).
    """
    player_leds_tuple: tuple[bool, bool, bool, bool, bool] = (
        leds.player_leds[0],
        leds.player_leds[1],
        leds.player_leds[2],
        leds.player_leds[3],
        leds.player_leds[4],
    )
    return LedSettings(
        lightbar=leds.lightbar,
        brightness_level=float(leds.lightbar_brightness),
        player_leds=player_leds_tuple,
    )



#: Os SETE appliers que um `ProfileManager` de daemon precisa para aplicar as
#: sete seções de perfil que passam por injeção — `mouse`, `suppression`,
#: `mode`, `rumble.policy`, `rumble.passthrough`, `speaker` e `mic`. A lista é
#: o contrato, e existe como dado — não como sete linhas repetidas em cada
#: rota — porque a repetição já custou uma leva.
#:
#: (Gatilho, luz e teclado NÃO estão aqui: o `apply`/`apply_keyboard` escreve
#: os três direto no controller, sem applier injetado.)
#:
#: Cada item é `(parâmetro do construtor, atributo do daemon)`. O
#: `keyboard_device_provider` fica de fora porque não é um atributo: é um
#: `lambda` que resolve o device a cada ativação (o manager nasce antes de o
#: teclado subir, e capturar a referência agora congelaria `None` para sempre).
APPLIERS_DO_DAEMON: tuple[tuple[str, str], ...] = (
    ("mouse_applier", "apply_profile_mouse"),
    ("suppression_applier", "apply_profile_suppression"),
    ("mode_applier", "apply_profile_mode"),
    ("rumble_policy_applier", "apply_profile_rumble_policy"),
    ("rumble_passthrough_applier", "apply_profile_rumble_passthrough"),
    ("speaker_applier", "apply_profile_speaker"),
    ("mic_applier", "apply_profile_mic"),
)


#: A SEÇÃO DE PERFIL que cada applier atende, no vocabulário do arquivo do
#: perfil (`profiles/schema.py::Profile`) — e não no do construtor.
#:
#: POR QUE ESTE MAPA EXISTE (BG-07, 25/08/2026). `APPLIERS_DO_DAEMON` sabe
#: QUEM injeta e de ONDE vem, e não sabe dizer O QUE fica sem dono quando um
#: par sai da lista. Sem isto, a única frase possível diante de uma ausência é
#: *"falta `rumble_passthrough_applier`"* — que é o nome do parâmetro, não o
#: nome da coisa que ela deixa de sentir. **Applier ausente não levanta: a
#: seção é ignorada em silêncio**, e uma ausência que não pode ser NOMEADA é
#: ausência que ninguém nota.
#:
#: Cada valor é o caminho do campo no `Profile` — `rumble` aparece duas vezes
#: porque UM campo do esquema é DUAS seções com appliers distintos e contratos
#: distintos (`policy` reverte o que outro perfil ligou; `passthrough` só
#: solta o que a GUI fixou).
#:
#: Portão: `tests/unit/test_toda_secao_de_perfil_tem_quem_a_aplique.py`, que
#: confere este mapa contra os campos do `Profile` E contra o que a fábrica
#: entrega de fato — e reprova nomeando a SEÇÃO órfã.
SECAO_DO_APPLIER: dict[str, str] = {
    "mouse_applier": "mouse",
    "suppression_applier": "suppress_desktop_emulation",
    "mode_applier": "mode",
    "rumble_policy_applier": "rumble.policy",
    "rumble_passthrough_applier": "rumble.passthrough",
    "speaker_applier": "speaker",
    "mic_applier": "mic",
}


#: Sentinela de "não informado" para o `mode_applier` da fábrica. Precisa ser
#: distinta de `None` porque `None` é uma escolha LEGÍTIMA e medida — ver o
#: docstring de `gerente_do_daemon`.
HERDA_DO_DAEMON: Any = object()


def _canal_do_ps(daemon: Any) -> Callable[[str | None], None]:
    """O `lambda` que leva a escolha do PS ao subsistema que atende o `ps_solo`.

    LAZY POR DUAS RAZÕES, e as duas são medidas. A primeira é a mesma dos dois
    providers de device: o manager nasce antes de o daemon estar de pé, e
    resolver agora congelaria o estado de agora. A segunda é o import — `core`
    e `profiles` são importáveis sem daemon (é o que mantém o gerador da tela e
    a CLI leves), e um `from ...daemon.subsystems.hotkey import ...` no topo
    deste arquivo arrastaria o daemon inteiro para dentro dos dois.

    `daemon=None` é rota legítima (CLI e dublês que passam `controller=` por
    fora): o canal existe e não faz nada, que é o mesmo contrato do applier
    ausente — a seção é ignorada, e ninguém levanta.
    """

    def _empurra(token: str | None) -> None:
        if daemon is None:
            return
        from hefesto_dualsense4unix.daemon.subsystems.hotkey import definir_acao_do_ps

        definir_acao_do_ps(daemon, token)

    return _empurra


def gerente_do_daemon(
    daemon: Any,
    *,
    controller: Any = None,
    store: Any = None,
    mode_applier: Any = HERDA_DO_DAEMON,
) -> ProfileManager:
    """O ``ProfileManager`` COMPLETO de uma rota do daemon — uma fonte só.

    POR QUE ESTA FUNÇÃO EXISTE, e o defeito que ela fecha (22/08/2026). Cada
    rota montava o próprio manager à mão, com a sua lista de appliers, e **uma
    delas derivou**: a nota ``PERFIL-REESCRITO-NA-PARTIDA-01`` item 6
    (``daemon/lifecycle.py``) conta que a rota de saída do Modo Nativo nascia
    sem três appliers, e que o efeito era ela desligar o Modo Nativo e ver
    gatilhos e LEDs voltarem enquanto a máscara do vpad, a política de vibração
    e o volume do alto-falante ficavam como o jogo os deixou.

    **Applier ausente não levanta: a seção é ignorada em silêncio.** É esse o
    formato do defeito, e é o que faz a lista repetida ser perigosa em vez de
    apenas feia — a rota nova nasce funcionando "quase", e o "quase" só aparece
    no aparelho dela.

    Todos os acessos são ``getattr`` com default ``None``, e isso é contrato:
    este construtor é chamado por dublês da suíte e por rotas de CLI que não
    têm daemon nenhum, e um atributo ausente ali não pode derrubar a ativação —
    a seção volta a ser ignorada, que é o comportamento histórico. Vale também
    para o ``daemon`` inteiro: as rotas que sobem por ``DaemonContext`` passam
    ``daemon=None`` quando não há daemon, e por isso ``controller`` e ``store``
    podem vir por fora.

    **O que MUDOU em 25/08/2026 (BG-07): a ausência PARCIAL deixou de ser
    muda.** O contrato acima continua inteiro — nenhuma seção passou a
    derrubar ativação, nenhum `getattr` virou obrigatório —, mas um gerente
    que sai daqui com ALGUNS appliers e não com todos escreve uma linha de
    aviso no journal nomeando as SEÇÕES órfãs (ver
    :func:`_avisa_secoes_sem_applier`). Nenhum applier é o contrato da CLI e
    dos dublês, e segue calado; todos é a rota sã. Faltar METADE é a forma do
    defeito, e era exatamente a metade que nunca deixava rastro.

    ``mode_applier`` É O ÚNICO DESVIO DECLARADO, e é nomeado de propósito.
    A fábrica não aceita ``**sobrescritas``: um saco genérico ao lado da lista
    é a lista à mão de volta, com outro nome. Divergência que se justifique
    vira PARÂMETRO NOMEADO aqui, com o porquê escrito — e o portão
    ``test_a_fabrica_do_gerente_e_a_unica_lista_de_appliers`` reprova quem
    montar o ``ProfileManager`` direto para fugir desta porta.

    Só a seção ``mode`` precisou dela, e por duas medições distintas:

    - **allowlist do Steam Input** (``daemon/launch_env.py``): o jogo está na
      allowlist, o Steam Input já fala com o vpad, e o Hefesto não pode
      disputar o gamepad. Passa um ``mode_applier`` EMBRULHADO que barra o
      ``kind`` e deixa a máscara passar. ``mode_applier=None`` foi a primeira
      versão e está REFUTADA (22/08/2026): barrar a seção inteira levava junto
      o ``gamepad_flavor``, que não é disputa nenhuma. ``None`` continua sendo
      um valor aceito e explícito — quem o passar está dizendo "esta rota não
      aplica a seção ``mode``", e a sentinela existe justamente para que esse
      pedido não seja confundido com "não opinei";
    - **saída do Modo Nativo** (``daemon/lifecycle.py::_reapply_last_profile``):
      precisa de um ``mode_applier`` embrulhado que barre só o
      ``kind="native"``, senão o perfil religaria na hora o modo que ela acabou
      de desligar. Esta rota ainda NÃO vem da fábrica — é a E1 aberta da
      ``A-FÁBRICA-COM-UM-CLIENTE-01``, e é por isso que ela hoje passa 6 dos 7
      appliers.
    """
    argumentos: dict[str, Any] = {
        "controller": controller if controller is not None else daemon.controller,
        "keyboard_device_provider": lambda: getattr(daemon, "_keyboard_device", None),
        # FEAT-ACOES-DE-BOTAO-01: o irmão do de cima, e ele entra AQUI porque é
        # aqui que a maioria das rotas monta o manager. Sem esta linha o campo
        # `button_actions` do perfil existiria, gravaria e nunca acenderia nada
        # — a cura escrita e nunca ligada, que é o defeito mais caro desta casa.
        "mouse_device_provider": lambda: getattr(daemon, "_mouse_device", None),
        # ONDA5-06-01: e o TERCEIRO destino, que não é device. Entra aqui pela
        # mesma razão dos dois acima — é aqui que a maioria das rotas monta o
        # manager, e sem esta linha o `button_actions["ps"]` seria gravado,
        # validado e nunca chegaria a quem o atende.
        "ps_action_sink": _canal_do_ps(daemon),
    }
    if store is not None:
        argumentos["store"] = store
    for parametro, atributo in APPLIERS_DO_DAEMON:
        argumentos[parametro] = getattr(daemon, atributo, None)
    if mode_applier is not HERDA_DO_DAEMON:
        argumentos["mode_applier"] = mode_applier
    _avisa_secoes_sem_applier(
        argumentos,
        declarados=(
            () if mode_applier is HERDA_DO_DAEMON else ("mode_applier",)
        ),
    )
    return ProfileManager(**argumentos)


def _controllers_to_miras(
    controllers: dict[str, Any] | None,
    movimento_do_perfil: Any,
    *,
    relatorio: dict[str, str] | None = None,
) -> dict[str, Any]:
    """A mira por movimento de CADA peça que tem opinião — `{chave: arranjo}`.

    A-MIRA-POR-MOVIMENTO-NA-TELA-01 (23/09/2026). O chip «Mira Virtual» mora no
    cartão de cada controle, e o que ele grava é ``ControllerOverrides.
    movimento``; esta função é quem o LÊ por peça (e a régua
    `test_perfil_por_controle_o_campo_espera_o_caminho` a cobra por isso).

    CAMPO A CAMPO POR CIMA DO PERFIL: a peça que só escreveu o destino herda do
    perfil a sensibilidade e o tremor (`roteador_de_movimento.arranjo_da_peca`).

    O VALOR É O ARRANJO INTEIRO, inclusive desligado — é ele que guarda os
    números dos deslizantes. Um arranjo que o motor recusa vira ``None`` para
    AQUELA peça (desligada, com o motivo no journal e ``"falhou"`` no
    relatório): as outras três não pagam por uma linha torta.
    """
    from hefesto_dualsense4unix.core.roteador_de_movimento import (
        ArranjoRecusadoError,
        arranjo_da_peca,
    )

    mapa: dict[str, Any] = {}
    for uniq, cfg in (controllers or {}).items():
        secao = getattr(cfg, "movimento", None)
        if secao is None:
            continue
        try:
            mapa[str(uniq)] = arranjo_da_peca(movimento_do_perfil, secao)
        except ArranjoRecusadoError as exc:
            logger.warning("movimento_da_peca_recusado", uniq=str(uniq), err=str(exc))
            mapa[str(uniq)] = None
            if relatorio is not None:
                relatorio[f"movimento:{uniq}"] = "falhou"
    return mapa


def _avisa_secoes_sem_applier(
    argumentos: dict[str, Any],
    *,
    declarados: tuple[str, ...] = (),
) -> list[str]:
    """Faz BARULHO quando a fábrica monta um gerente PELA METADE (BG-07).

    O defeito desta família, em uma linha: **applier ausente não levanta — a
    seção é ignorada em silêncio**. A rota nasce funcionando "quase", o "quase"
    só aparece no aparelho dela, e o journal não guarda uma linha sequer sobre
    a seção que não foi aplicada. Foi assim que a saída do Modo Nativo passou
    de 05/08 a 25/08 devolvendo tudo menos a vibração.

    QUANDO ELE FALA, e o critério é a FORMA do defeito, não a contagem:

    - o daemon entregou TODOS → silêncio. É a rota sã;
    - o daemon não entregou NENHUM → silêncio, e não é descuido. É contrato
      escrito no docstring de `gerente_do_daemon`: rotas de CLI e dublês da
      suíte sobem sem daemon (`daemon=None`, `controller`/`store` por fora),
      e ali "seção ignorada" é o comportamento histórico e desejado;
    - o daemon entregou ALGUNS → **é este o formato do defeito**, e o aviso
      nomeia as SEÇÕES órfãs, não os parâmetros: o que ela sente é
      `rumble.passthrough`, não `rumble_passthrough_applier`.

    ``declarados`` é a lista dos appliers que o CHAMADOR informou de propósito
    — hoje só o `mode_applier`, o único desvio nomeado da fábrica. `None` ali
    é escolha medida (ver o docstring de `gerente_do_daemon`), e chamar de
    ausência uma escolha explícita seria alarme falso — o defeito que esta casa
    mede desde a `O-PORTAO-QUE-NAO-MEDE-O-QUE-PROMETE`. Eles saem da conta
    inteira: nem contam como ausentes, nem como presentes.

    Devolve as seções órfãs (ordenadas) para quem quiser conferir sem ler log.
    """
    considerados = [
        parametro
        for parametro, _atributo in APPLIERS_DO_DAEMON
        if parametro not in declarados
    ]
    ausentes = [
        parametro for parametro in considerados if argumentos.get(parametro) is None
    ]
    orfas = sorted(
        SECAO_DO_APPLIER.get(parametro, parametro) for parametro in ausentes
    )
    if ausentes and len(ausentes) < len(considerados):
        logger.warning(
            "gerente_com_secao_sem_applier",
            secoes=orfas,
            appliers=sorted(ausentes),
        )
    return orfas


__all__ = [
    "APPLIERS_DO_DAEMON",
    "HERDA_DO_DAEMON",
    "MOTIVO_JOGO_SEM_PERFIL_PROPRIO",
    "MOTIVO_SELECIONADO",
    "MOTIVO_SEM_CANDIDATO",
    "SECAO_DO_APPLIER",
    "OFreestyleMandaError",
    "ProfileManager",
    "_controllers_to_led_scales",
    "_controllers_to_procedencias",
    "_controllers_to_specs",
    "_estado_da_secao",
    "_to_key_bindings",
    "_to_led_settings",
    "e_o_freestyle",
    "gerente_do_daemon",
    "ligar_o_freestyle",
    "o_freestyle_manda",
    "os_perfis_de_escolher",
    "resolve_key_bindings",
]
