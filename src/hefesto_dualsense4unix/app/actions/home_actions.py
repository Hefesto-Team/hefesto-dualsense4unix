"""Aba Início — comutador de MODO do sistema + controles + desligar de verdade.

FEAT-GUI-HOME-TAB-01. A primeira aba responde as três perguntas que a interface
antiga espalhava por quatro lugares:

1. "Em que modo o sistema está?" — comutador Desktop / Jogo (gamepad) / Jogo
   nativo, com a máscara (DualSense/Xbox) quando faz sentido. Reflete também o
   modo ligado POR PERFIL (FEAT-PROFILE-MODE-01). LEIGO-01: não há mais toggle
   de co-op — cada controle é um jogador, sempre; a aba só INFORMA quantos.
2. "Quais controles estão conectados?" — um card por controle físico, com
   transporte, jogador (P1/P2…, o número que o JOGO vê — LEIGO-01b), bateria e o
   aviso de grab degradado (input dobrado). LEIGO-02: o fim do MAC saiu do card
   — ela distingue os controles pela COR da luz e pelo LED de jogador, não por
   um hash que não está escrito em lugar nenhum do aparelho.
2b. "Por onde o jogo está recebendo o controle, e a minha escolha chegou?" —
   PONTE-NA-TELA-01, a linha "Ponte com o jogo" e o aviso de divergência de
   máscara, os dois logo abaixo de "O jogo vê o controle como:".
3. "Como desligo o hefesto DE VERDADE?" — botão dedicado que para o daemon e
   NÃO o religa ao reabrir/atualizar a GUI (diferente do "Desligar o Hefesto"
   da aba Sistema, que o `ensure_daemon_running` ressuscitava sem avisar).

Todo widget é montado em código dentro de `tab_home_box` (Glade só reserva o
container) — padrão dos widgets dinâmicos, imune ao bug de popup do cosmic-comp
(botões sempre visíveis, sem dropdown).
"""
from __future__ import annotations

import contextlib
import re
import time
from collections.abc import Sequence
from typing import Any, Final

from hefesto_dualsense4unix.app.actions.base import (
    WidgetAccessMixin,
    numero_do_controle,
)
from hefesto_dualsense4unix.app.actions.mode_transition import (
    MODE_DESKTOP,
    MODE_GAMEPAD,
    MODE_IPC_TIMEOUT_S,
    MODES,
    STATE_IPC_TIMEOUT_S,
    mode_of_state,
)

# AGORA-E-DEPOIS-01: os textos do "depois" moram no módulo puro — a aba Início e
# o diálogo do rodapé dizem as mesmas palavras porque leem a mesma fonte, e o
# teste os alcança sem abrir janela nenhuma. (O `apply_mode` saiu deste import
# junto com o IPC dos cliques: quem aplica agora é o rodapé.)
from hefesto_dualsense4unix.app.actions.relancar import (
    TOAST_ESCOLHA_ANOTADA,
    TOAST_ESCOLHA_DESFEITA,
    texto_do_pendente,
)
from hefesto_dualsense4unix.app.draft_config import DraftConfig
from hefesto_dualsense4unix.app.ipc_bridge import call_async
from hefesto_dualsense4unix.integrations.steam_launch_options import juntar_rotulos
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

#: Intervalo do poller da aba Início (só age com a aba visível).
HOME_POLL_INTERVAL_MS = 2000

#: AVISO-VIVO-01: prazo de validade do latch `_home_inflight` — três ticks do
#: poller. O latch existe para não empilhar chamadas de estado, mas sem prazo
#: uma chamada que NUNCA volta (daemon morto no meio do `state_full`) o prendia
#: para sempre e a aba congelava em silêncio: sem erro, sem banner, só parada.
#: Passado o prazo a chamada em voo é dada como perdida e uma nova sai. O prazo
#: é conferido no próprio tick, por carimbo de tempo — sem thread nem timer novo.
HOME_INFLIGHT_TIMEOUT_S = 3 * HOME_POLL_INTERVAL_MS / 1000.0

#: Id do Glade da aba Início. É por ele que o poller pergunta se está à vista —
#: nunca pelo número da página (EST-10).
ABA_INICIO = "tab_home_box"


def id_da_pagina(pagina: Any) -> str | None:
    """Id do Glade de uma página do notebook, desembrulhando o rolador.

    ``_wrap_notebook_pages_in_scroll`` envolve oito das nove páginas num
    ``GtkScrolledWindow``, que por sua vez pode inserir um ``GtkViewport`` entre
    ele e a página — então o widget que o notebook devolve NÃO é a página do
    Glade, e sem desembrulhar nenhuma aba seria reconhecida.

    Devolve ``None`` para o que não é ``Gtk.Buildable`` (dublê de teste), em vez
    de levantar.

    Mora neste módulo por causa do grafo de import: ``status_actions`` importa
    ``home_actions`` (nunca o contrário) e ``app.py`` importa os dois — é o
    único ponto onde os três chegam sem ciclo.
    """
    from gi.repository import Gtk

    alvo = pagina
    if isinstance(alvo, Gtk.ScrolledWindow):
        filho = alvo.get_child()
        if isinstance(filho, Gtk.Viewport):
            filho = filho.get_child()
        if filho is not None:
            alvo = filho
    if not isinstance(alvo, Gtk.Buildable):
        return None
    nome = Gtk.Buildable.get_name(alvo)
    return str(nome) if nome is not None else None


def id_da_pagina_corrente(notebook: Any) -> str | None:
    """Id do Glade da página à vista — o que os pollers têm de perguntar.

    EST-10: identificar a aba pelo ÍNDICE passa a apontar para a aba errada, em
    silêncio, no dia em que alguém inserir, remover ou reordenar uma página no
    Glade — sem exceção, sem log, só o relógio errado rodando na aba errada. O
    id do Glade não muda quando a ordem ou o rótulo mudam.
    """
    if notebook is None:
        return None
    indice = notebook.get_current_page()
    if not isinstance(indice, int) or indice < 0:
        return None
    return id_da_pagina(notebook.get_nth_page(indice))


#: HARM-01: a folga da troca de modo mora em `mode_transition` (dono único) —
#: aqui ela vale também para o co-op e a máscara, que criam/desmontam os mesmos
#: uinput e não cabem nos 0.25s default do call_async.
_MODE_IPC_TIMEOUT_S = MODE_IPC_TIMEOUT_S

#: HARM-15: o refresh também não cabe nos 0.25s default do call_async — sem folga
#: o `_fail` pintava a aba inteira de "Daemon desligado" com o daemon VIVO. Vem de
#: `mode_transition` (dono único): a aba Mouse lê o MESMO state_full para saber o
#: modo e precisa exatamente da mesma folga.
_STATE_IPC_TIMEOUT_S = STATE_IPC_TIMEOUT_S

# UX-MODE-TERMS-01: rótulos pela AÇÃO da usuária ("o que o controle faz
# agora"), não pela tecnologia — "gamepad virtual"/"nativo" viravam jargão.
#
# UX-MODE-TERMS-02 (06/08/2026, decisão dela, literal: *"Jogar direto é péssimo
# também. Já tinha pedido pra deixarmos: Conexão Nativa (Sony)"*): o terceiro
# rótulo era "Jogar direto (Sony)" e CADUCOU. Ele dizia o gesto ("jogar") e não
# a coisa — os outros dois já dizem para ONDE o controle fala ("o PC", "o
# Hefesto"), e "direto" não completava a frase. "Conexão Nativa (Sony)" nomeia
# o que de fato acontece: o Hefesto solta o controle e o jogo fala com o
# DualSense físico, sem intermediário (docs/usage/modos.md).
#
# É SÓ o rótulo: o id `native` continua sendo chave de perfil, do IPC e da CLI
# (`native on`) — renomeá-lo quebraria perfil salvo em disco. Esta lista é a
# frase-dona; a aba Perfis (`profiles_actions._MODE_KIND_ITEMS`) e o applet
# COSMIC (`packaging/cosmic-applet/src/app.rs`, `let entries`) repetem os mesmos
# rótulos, e o `test_vocabulario_das_quatro_superficies.py` reprova quem mudar
# um lado só.
_MODE_ITEMS = [
    ("desktop", "Controlar o PC"),
    ("gamepad", "Jogar pelo Hefesto"),
    ("native", "Conexão Nativa (Sony)"),
]

# LEIGO-02: "(vibra)"/"(sem vibrar)" eram verdade enquanto a máscara DualSense
# não vibrava; com o vpad uhid (SPRINT-UHID-VPAD-01) as duas vibram, então o
# rótulo antigo virou MENTIRA. O que resta de diferença é o que a usuária vê na
# tela do jogo: os desenhos dos botões. Xbox segue na lista porque há jogos que
# só entendem XInput.
_FLAVOR_ITEMS = [
    ("xbox", "Xbox 360"),
    ("dualsense", "DualSense (botões PlayStation)"),
    ("nintendo", "Nintendo Pro (botões da Nintendo)"),
]

_MODE_DESCRIPTIONS = {
    # NOTA DATADA (MODO-QUE-NAO-CONTROLA-01, 09/08/2026): esta frase mandava
    # para "as abas Mouse e Teclado", e essas duas abas NÃO EXISTEM desde a
    # PALAVRA-01 (28/07, pedido dela: o nome curto) — as duas colunas moram numa
    # aba só, "Navegação" (`tab_navegacao_dsx` no glade, com `tab_mouse` e
    # `tab_keyboard` como os boxes de dentro). Caducou naquele dia e ficou
    # apontando para um lugar que a janela não tem — o que só apareceu agora,
    # porque a linha logo abaixo passou a dizer ONDE ligar o mouse e as duas
    # não podiam divergir.
    "desktop": (
        "O controle vira mouse/teclado do computador (ajustes na aba "
        "Navegação)."
    ),
    # LEIGO-02: a recomendação de 3 linhas ("use a máscara Xbox 360 e cole as
    # opções da Steam") existia só para contornar a máscara DualSense que não
    # vibrava. O SPRINT-UHID-VPAD-01 curou isso (o gamepad virtual é um
    # DualSense de verdade via /dev/uhid, e vibra) — o trade-off morreu com ele,
    # e a frase que o explicava morre junto.
    "gamepad": (
        "Escolha certa para quase todos os jogos: o Hefesto acende as luzes, "
        "faz o controle vibrar e dá um jogador para cada controle."
    ),
    # NOTA DATADA (ONDA5-01-02, 06/09/2026) — A PROFECIA SAIU DAQUI, e ela
    # precisou de TRÊS palavras dela, em três dias diferentes, para cair:
    #
    #   31/08/2026 — *"o modo nativo já existe ali (…) e se eu quiser desligar
    #     modo hefesto clico em desligado e o modo nativo fica online. Qualquer
    #     coisa fora isso tá incorreta."* A interface nova encolheu o texto
    #     naquele dia (`interface/aba01.py`, a constante `INTERRUPTOR`); esta
    #     janela não foi junto, e as duas passaram uma semana divergindo.
    #   04/09/2026 — a leitura de PO do OITAVO CONFLITO: a tela pode dizer o
    #     ESTADO MEDIDO, nunca a consequência que ninguém mediu. É o que o
    #     `interface/frases_que_ela_baniu` conta, e o que ele guarda.
    #   05/09/2026 — *"Não me lembro disso acontecer. E não deveria."*
    #
    # O QUE SAIU, e as duas metades são banidas por medição, não por gosto:
    # os gatilhos que endureceriam e os jogos que derrubariam o controle.
    # **Os trechos NÃO se digitam aqui** — eles moram nos índices 0 e 2 de
    # `interface.frases_que_ela_baniu.FRASES_BANIDAS`, e uma cópia neste
    # comentário faria deste arquivo a primeira ocorrência de novo.
    #
    # CAIU JUNTO o comentário do SPRINT-GAME-RUMBLE-01, que explicava o
    # travamento pelo canal de áudio (haptics do PS5). Ele era a CAUSA de um
    # efeito que ensaio nenhum desta casa mede — sem a frase, ficou sem objeto.
    #
    # A CHAVE NÃO SE APAGA: `_MODE_DESCRIPTIONS.get(...)` é lido seco em
    # `_render_home` e em `_on_home_mode_changed`, e apagar a chave escreveria
    # string VAZIA na tela — trocar uma frase errada por nenhuma não é o que
    # ela pediu. O texto que fica é o da interface nova, palavra por palavra:
    # as duas janelas passam a dizer a mesma coisa.
    "native": (
        "Modo Nativo: o Hefesto sai do meio e o jogo fala direto com o "
        "controle."
    ),
}

#: O que a aba diz quando o Hefesto está PARADO. Substitui a descrição do modo,
#: não a acompanha: com o produto em pausa, "o Hefesto acende as luzes, faz o
#: controle vibrar e dá um jogador para cada controle" é uma promessa que nada
#: está cumprindo.
#:
#: PROVISÓRIO — decisão dela (texto de tela é palavra dela).
#: CLASSE DE TELA: ESTRUTURAL — estado novo.
#: A FRASE MANDAVA PARA UMA ABA QUE NÃO EXISTE — substituída em 06/09/2026,
#: achado da `JOGAR-O-QUE-FALTA-01`. Ela dizia *"ou a aba Emulação"*, e a
#: interface nova tem dez abas: Jogar, Controles, Gatilhos, Iluminação,
#: Vibração, Navegação, Lançadores, Conexões, Sistema e Perfis. É a forma que o
#: glossário desta casa proíbe com todas as letras — *qualquer frase que mande a
#: pessoa procurar um botão ou uma janela que não existe*.
#:
#: O botão foi MEDIDO: quem retoma o serviço é o botão da aba Sistema que diz
#: `Retomar` com a pausa ativa (`pacotes/a09_sistema.py:2703`, `RETOMAR`). O
#: interruptor da aba Jogar NÃO serve — ele é Ligado/Desligado entre o gamepad
#: do Hefesto e o modo nativo, e nunca chama `daemon.pause`/`daemon.resume`
#: (decisão dela, 31/08/2026, escrita no gesto `hefesto`).
TEXTO_EM_PAUSA: Final[str] = (
    "O Hefesto está em pausa: nada disto está acontecendo agora — sem luzes, "
    "sem vibração e sem os seus ajustes. O controle segue funcionando nos "
    "jogos como um controle comum. Para voltar, use o atalho do controle "
    "(PS + Options) ou o botão “Retomar”, na aba Sistema."
)


def texto_da_pausa(state: dict[str, Any] | None) -> str | None:
    """O produto está PARADO? — função pura (I4, 25/08/2026).

    O ``_render_home`` tinha exatamente DOIS estados: daemon vivo e daemon
    morto. Com o Hefesto em pausa — decisão tomada noutra aba, ou noutra
    sessão — o payload continua ``connected: true`` e a aba pintava o caminho
    feliz inteiro, prometendo luz, vibração e um jogador por controle enquanto
    nada disso acontecia.

    A regra da casa, e é a que separa este estado do offline: **sem daemon é
    "não sei"; em pausa é "sei, e está parado" — nunca o verde.**

    Só o ``True`` LITERAL acende, a mesma disciplina do ``wrapper_used``: chave
    ausente (daemon antigo) ou valor de outro tipo não viram aviso.

    O MESMO campo que a aba Emulação já lê (`emulation_actions`, o rótulo "O
    Hefesto está em pausa") — uma fonte só, nunca duas leituras do mesmo fato
    que possam discordar.
    """
    if not isinstance(state, dict):
        return None
    return TEXTO_EM_PAUSA if state.get("paused") is True else None


# LEIGO-02: o glossário enfileirava 4 conceitos, dois deles mortos — "Pausar"
# não é mais botão de lugar nenhum e "Conexão Nativa (Sony)" já é um dos botões
# logo acima (com descrição própria). Sobram os dois que a aba NÃO explica por
# si: o "Modo jogo" (que mora em outra aba) e o desligar de verdade.
# ONDA-U (U1): o "ligar de novo" deixou de mandar pra aba Sistema — o mesmo
# botão vira "Ligar o Hefesto" nesta própria aba (toggle in-place).
_GLOSSARY = (
    "Modo jogo (aba Emulação): pausa só o mouse/teclado, sem soltar o "
    "controle.  ·  "
    'Desligar Hefesto: para tudo até você clicar em "Ligar o Hefesto" aqui '
    "mesmo, nesta aba."
)

# ONDA-U (U1): rótulos do botão único de energia da aba Início — ele TROCA de
# texto/ação conforme o daemon está online ou offline (nunca dois botões).
_BTN_LABEL_ONLINE = "Desligar Hefesto (voltar ao Linux puro)"
_BTN_LABEL_OFFLINE = "Ligar o Hefesto"


def autoswitch_lock_text(state: dict[str, Any] | None) -> str:
    """Frase do cadeado da troca de perfil — função PURA (UX-05).

    Vazia quando destravado (nada a explicar: é o comportamento normal). Com o
    cadeado ligado, diz as duas metades da política LOCK-CEDE-01, porque as
    duas surpreendem quem só vê o efeito:

    1. o que ela pediu — o perfil escolhido FICA, nada troca por janela;
    2. o que continua valendo — o jogo que TEM perfil próprio ainda entra
       (senão "o modo jogo não ativa" volta a ser um mistério sem causa).

    O nome do perfil ativo entra quando ALGUÉM sabe dizer qual é: "o perfil não
    troca sozinho" sem dizer QUAL perfil ficou é meia informação.

    P1 (25/08/2026) — o dono da pergunta. Esta linha lia `state["active_profile"]`
    direto, e na máquina dela esse campo é ``null`` enquanto o marcador em disco
    diz ``Ficticio07``: a frase saía sem o nome, e a aba Perfis, ao lado, mostrava
    o nome em verde. Quatro superfícies, duas respostas, o mesmo fato
    (§2.1/1 da sprint). Agora quem responde é `perfil_que_esta_valendo` —
    daemon primeiro, disco como segunda perna DECLARADA —, e o silêncio ficou
    reservado para o caso em que ninguém sabe.

    **Import adiado de propósito:** `profiles_actions` importa deste módulo
    (`texto_do_custo_da_mascara`), então um import no topo fecharia o ciclo.
    """
    if not state or not state.get("autoswitch_locked"):
        return ""
    from hefesto_dualsense4unix.app.actions.profiles_actions import (
        perfil_que_esta_valendo,
    )

    ativo = perfil_que_esta_valendo(state).nome
    alvo = f" — vale o perfil “{ativo}”" if ativo else ""
    return (
        f"Cadeado ligado: o perfil não troca sozinho{alvo}. "
        "Jogos com perfil próprio ainda entram; qualquer outra janela é ignorada."
    )


#: O que o botão «Modo Freestyle» NÃO vai fazer
#: quando o mecanismo que ela governa está cego.
#:
#: PROVISÓRIO — decisão dela (o texto exato é palavra dela, PROVA-DE-TELA-01).
#: CLASSE DE TELA: ESTRUTURAL — linha nova onde antes não havia nada.
TEXTO_DETECTOR_CEGO: Final[str] = (
    "O Hefesto não está conseguindo ver qual programa está na frente, então o "
    "perfil não vai trocar sozinho de qualquer jeito — isto não é escolha sua. "
    "A aba Sistema diz por quê."
)


def texto_do_cadeado_cego(state: dict[str, Any] | None) -> str:
    """O mecanismo do cadeado está cego? — função PURA (I11, 25/08/2026).

    O botão «Modo Freestyle» governa a troca
    automática POR JANELA. **Na máquina dela, medido em 23/08/2026**, essa
    troca está cega — ``window_detect_seeing=False``,
    ``reason='sem_conexao_x'`` — e o produto ainda publica
    ``window_detect_healthy=True``. Com a caixa desmarcada, que é o padrão, a
    linha ao lado era **vazia**: a aba não dizia nem que o mecanismo existia,
    nem que ele tinha parado.

    Devolve ``""`` quando não há o que dizer, e a AUSÊNCIA DA CHAVE conta como
    "não sei" — nunca como "está cego". Um daemon mais velho não afirma nada
    sobre um detector que ele não publica, e acender um aviso a partir de
    payload incompleto é o alarme falso que os outros avisos desta aba evitam
    de propósito.

    **Isto NÃO conserta o vigia.** O ``healthy=True`` mentindo é da Z7
    (`NO-MEU-FUNCIONA-01`); esta função faz a aba parar de calar, e só.

    POR QUE UMA FUNÇÃO NOVA, e não uma linha dentro de `autoswitch_lock_text`
    ------------------------------------------------------------------------

    Porque o retorno de `autoswitch_lock_text` tem DOIS consumidores com
    contratos diferentes: a linha da aba e — por BORDA, quando o valor muda —
    o toast do rodapé (`_render_home`, AVISO-VIVO-01). Enfiar a cegueira ali
    faria o rodapé anunciar o detector toda vez que ele piscasse, que é ruído
    sobre um fato que já está escrito na tela. Duas perguntas, dois valores: é
    a mesma lei que separou ``orcamento_em_vigor`` de ``orcamento_na_tela``.
    """
    if not isinstance(state, dict) or "window_detect_seeing" not in state:
        return ""
    return "" if state.get("window_detect_seeing") else TEXTO_DETECTOR_CEGO


def _mode_label(mode_id: object) -> str:
    """Rótulo do modo como a usuária o lê no botão (LEIGO-02) — função pura.

    Os toasts ecoavam o id interno ("gamepad", "native"): palavras que não
    aparecem em lugar nenhum da interface. O fallback devolve o próprio id para
    um modo desconhecido (payload de daemon mais novo) ser visível em vez de
    virar texto vazio.
    """
    return dict(_MODE_ITEMS).get(str(mode_id), str(mode_id))


#: MASCARA-CUSTO-01 (01/08) — o que cada máscara CUSTA, em uma frase.
#:
#: Função pura, no padrão de `vpad_degradation_text`, para que a aba Início e
#: a aba Emulação nunca digam coisas diferentes sobre o mesmo fato.
#:
#: O fato, medido pela auditoria de 01/08: com a máscara Xbox o gamepad virtual
#: é uinput, que declara 8 eixos e 11 botões — **não há onde pôr giroscópio nem
#: touchpad**, e `integrations/virtual_pad.py` recusa o uhid para qualquer
#: sabor que não seja `dualsense`. Não é bug, é a API do Xbox 360; o que faltava
#: era a tela dizer isso.
#:
#: Vibração, microfone e alto-falante NÃO estão na lista de perdas de propósito:
#: a vibração funciona nas duas máscaras, e microfone e alto-falante nem passam
#: pelo gamepad (são PipeWire, e seguem valendo em qualquer máscara).
#:
#: NOTA DATADA — 22/08/2026 (MASCARA-QUE-GRUDA-01): a lista era de DOIS e o
#: descritor tem TRÊS buracos. O `acelerômetro` entrou, e não é frase nova: os
#: 8 eixos do vpad uinput são ABS_X/Y/RX/RY/Z/RZ/HAT0X/HAT0Y (`uinput_gamepad.py`,
#: contados um a um) — nenhum é IMU, então o acelerômetro cai junto com o
#: giroscópio. É a mesma medição de `c9859ff`, que nomeia os três. Ela pediu que
#: o perfil guardasse acelerômetro (18/08), então a palavra já é do léxico dela.
TEXTO_CUSTO_MASCARA_XBOX: Final[str] = (
    "Nesta máscara o jogo não recebe giroscópio, acelerômetro nem touchpad — o "
    "controle de Xbox não tem esses três, então não há onde eles caberem. "
    "Vibração, microfone e alto-falante continuam funcionando. Escolha "
    "DualSense se o jogo usa mira por movimento ou o touchpad como botão."
)


#: O preço da máscara Nintendo Pro (07/09/2026), e ele é MAIOR que o do Xbox:
#: os três buracos daquela mais um quarto que é dela sozinha.
#:
#: O QUARTO É MEDIDO, não suposto. O Pro Controller **não tem gatilho
#: analógico**: o `hid-nintendo` registra `ABS_X/Y/RX/RY` e mais nada
#: (`joycon_config_left_stick`/`_right_stick`), e ZL/ZR são os botões
#: `BTN_TL2`/`BTN_TR2` (`procon_button_mappings`, lido no fonte C em
#: `assets/dkms/hid-nintendo/hid-nintendo.c`). Imitar o aparelho obriga a
#: imitar o buraco: sob esta máscara o L2/R2 chega ao jogo como ligado ou
#: desligado, sem meio-termo.
#:
#: Giroscópio, acelerômetro e touchpad caem pelo mesmo motivo do Xbox — o
#: aparelho imitado não os tem por onde entregar. Vibração continua: o Pro tem
#: `FF_RUMBLE` de verdade (`joycon_config_rumble`), e a SDL confirmou o vpad
#: com `SDL_GameControllerHasRumble = 1` (medido em 07/09/2026).
#:
#: E HÁ UM QUINTO, que esta frase escondeu até 07/09/2026 e que é PIOR que os
#: outros quatro porque *parece funcionar*: fora do lançador do Hefesto os
#: quatro botões da frente chegam TROCADOS AOS PARES. Medido nesta máquina
#: consultando a libSDL2 (2.30.0) pelo GUID das TRÊS máscaras que o produto
#: emite, com e sem a env que o `daemon.launch_env.compose_env` materializa
#: (`SDL_GAMECONTROLLER_USE_BUTTON_LABELS=0`):
#:
#:     057e:2009 (nintendo) sem a env -> a:b1,b:b0,x:b2,y:b3
#:     057e:2009 (nintendo) com  =0   -> a:b0,b:b1,x:b3,y:b2
#:     045e:028e (xbox)     -> a:b0,b:b1,x:b2,y:b3  nos DOIS
#:     054c:0df2 (dualsense)-> a:b0,b:b1,x:b3,y:b2  nos DOIS
#:
#: O mapeamento de fábrica da SDL para o Pro traz
#: `hint:SDL_GAMECONTROLLER_USE_BUTTON_LABELS:=1` — a etiqueta da Nintendo, em
#: que confirmar fica à DIREITA. Com o vpad de pé isso significa X (Cruz) -> B
#: e Círculo -> A, ou seja, confirmar vira voltar em todo jogo aberto por fora
#: do `hefesto-launch.sh`. **É a única máscara do catálogo com essa
#: dependência**: Xbox e DualSense entregam o mesmo mapa com ou sem a env.
#:
#: Por isso a frase abaixo diz o quinto preço. Declarar quatro e calar este
#: seria a metade errada — "o preço, declarado E NÃO ESCONDIDO" aplicado só ao
#: que não constrange, e um jogo com confirmar/cancelar trocados é pior para
#: quem joga que um chip cinza, porque não acusa nada.
TEXTO_CUSTO_MASCARA_NINTENDO: Final[str] = (
    "Nesta máscara o jogo não recebe giroscópio, acelerômetro nem touchpad, e "
    "os gatilhos L2/R2 chegam como botão — apertado ou solto, sem meio-termo: "
    "o controle da Nintendo não tem gatilho analógico. Abra o jogo pelo "
    "Hefesto: aberto por fora, os quatro botões da frente chegam trocados aos "
    "pares — o X (Cruz) vira Cancelar e o Círculo vira Confirmar —, porque no "
    "controle da Nintendo o confirmar fica à direita, e esta é a única "
    "máscara em que isso acontece. Vibração, microfone e alto-falante "
    "continuam funcionando. Escolha DualSense se o jogo usa mira por "
    "movimento, o touchpad como botão ou aceleração pelo gatilho."
)


def texto_do_custo_da_mascara(flavor: object) -> str:
    """A frase de preço da máscara; ``""`` quando não há preço a dizer.

    Devolve vazio para `dualsense` (nada se perde) e para valor desconhecido
    ou ausente — inventar um aviso a partir de payload incompleto seria a
    mesma família de erro que o `or "xbox"` que esta casa já removeu daqui.
    """
    if flavor == "xbox":
        return TEXTO_CUSTO_MASCARA_XBOX
    if flavor == "nintendo":
        return TEXTO_CUSTO_MASCARA_NINTENDO
    return ""


def _flavor_label(flavor_id: object) -> str:
    """Idem para a aparência do controle no jogo ("xbox" → "Xbox 360")."""
    return dict(_FLAVOR_ITEMS).get(str(flavor_id), str(flavor_id))


# UX-03 (SPRINT-UX-AUTOSWITCH-01): texto do banner de degradação do vpad.
# "Reconecte o controle" foi REFUTADO pela revisão adversarial — a promoção
# uinput→uhid só acontece no boot do daemon (único call site do
# `upgrade_primary_vpad_to_uhid` é o connect, `lifecycle.py`), então reconectar
# NÃO cura nada; o conselho honesto é reiniciar o Hefesto pela aba Sistema.
VPAD_DEGRADED_TEXT = (
    "O gamepad virtual subiu no modo simples: a vibração e a separação do "
    "controle físico não estão garantidas. Reinicie o Hefesto na aba Sistema."
)

# DEDUP-06: um jogador do co-op degradado em uinput com o jogo aberto sob o
# IGNORE congelado é AQUELE jogador com zero controle — o banner do primário
# não o cobria (a dedup quebrada voltava a ser silenciosa, o que o item P0
# proíbe). Sempre banner inline, nunca popover (cosmic-epoch#2497).
#
# MESA-CHEIA-11/E2 (14/08/2026): este texto é o FALLBACK, não a regra. O daemon
# sempre soube QUAL jogador caiu (`jogador_<N>_uinput`, em
# `daemon/subsystems/gamepad.py:dedup_status`) e a janela jogava o número fora —
# com a mesa cheia ela mandava a usuária testar quatro controles um por um para
# reencontrar o que o payload já dizia. Esta frase só sobra quando o rótulo veio
# sem número (`jogador_?_uinput`: o co-op sem `player_index`).
VPAD_COOP_DEGRADED_TEXT = (
    "O gamepad virtual de um dos jogadores do co-op subiu no modo simples: "
    "aquele jogador pode ficar sem vibração — e sem controle, se o jogo foi "
    "aberto com a desduplicação ligada. Reinicie o Hefesto na aba Sistema."
)

#: MESA-CHEIA-11/E2: o consertado do banner do co-op fica NUM LUGAR SÓ (a regra
#: de execução da D-9), para que trocar a palavra seja uma linha e não uma
#: caçada por strings. `{quem}` é só a LISTA de números ("3", "2 e 3") — a
#: palavra "Jogador"/"Jogadores" já está no molde, e é o que se troca aqui.
_COOP_DEGRADED_UM = (
    "O gamepad virtual do Jogador {quem} subiu no modo simples: esse jogador "
    "pode ficar sem vibração — e sem controle, se o jogo foi aberto com a "
    "desduplicação ligada. Reinicie o Hefesto na aba Sistema."
)
_COOP_DEGRADED_VARIOS = (
    "Os gamepads virtuais dos Jogadores {quem} subiram no modo simples: esses "
    "jogadores podem ficar sem vibração — e sem controle, se o jogo foi aberto "
    "com a desduplicação ligada. Reinicie o Hefesto na aba Sistema."
)

#: Rótulo que o daemon emite por jogador degradado. O `?` é real e previsto:
#: `dedup_status` usa `str(indice) if isinstance(indice, int) else "?"`.
_JOGADOR_DEGRADADO_RE = re.compile(r"\bjogador_(\d+)_uinput\b")


def jogadores_degradados(motivo: object) -> list[int]:
    """Números dos jogadores citados no ``dedup_motivo`` — função pura.

    O campo chega como lista separada por vírgula (`", ".join(motivos)` em
    `daemon/ipc_handlers.py`), e pode misturar motivos do primário
    (`sem_uhid`), do wrapper (`jogo_sem_wrapper`) e dos jogadores do co-op.
    Devolve só os números, sem repetição; entrada que não for texto, ou sem
    nenhum `jogador_<N>_uinput`, devolve lista vazia — e é isso que faz o
    chamador cair no texto genérico em vez de inventar um número.

    Os números saem **CRESCENTES**, e não na ordem de chegada, pela mesma regra
    que a entrega irmã desta sprint escreveu na função de banner ao lado
    (`daemon/ipc_handlers.controles_bt_frageis`, MESA-CHEIA-11/E1): quem lê a
    frase procura o card pelo número, e uma lista fora de ordem a faria varrer a
    fileira duas vezes. E a ordem de chegada FICA fora de ordem sozinha: o
    `dedup_status` itera `players.values()` (ordem de entrada no dict) e o
    `CoopManager._next_player_index` REUSA o índice de quem saiu, então o
    jogador que entra no lugar do P2 leva o "2" para o FIM da frase
    ("Jogadores 3, 4 e 2"). O custo é só este: a frase deixa de contar a ordem
    em que os jogadores caíram — que é dado que ela não usa para achar o card.
    """
    if not isinstance(motivo, str):
        return []
    vistos: set[int] = set()
    for achado in _JOGADOR_DEGRADADO_RE.finditer(motivo):
        vistos.add(int(achado.group(1)))
    return sorted(vistos)


def texto_coop_degradado(jogadores: Sequence[int]) -> str:
    """Banner do co-op NOMEANDO quem caiu; genérico quando não há número.

    MESA-CHEIA-11/E2 — a entrega mais barata da onda: o dado já viajava no
    `state_full`, e a janela dizia "um dos jogadores" para uma mesa de quatro.
    """
    numeros = [n for n in jogadores if isinstance(n, int) and not isinstance(n, bool)]
    if not numeros:
        return VPAD_COOP_DEGRADED_TEXT
    quem = juntar_rotulos([str(n) for n in numeros])
    molde = _COOP_DEGRADED_UM if len(numeros) == 1 else _COOP_DEGRADED_VARIOS
    return molde.format(quem=quem)


# DEDUP-06 (achado novo da revisão): Modo Nativo com o físico em Bluetooth é
# estruturalmente frágil — o SDL pode não enxergar o DualSense BT nem sem
# launch option (o backend evdev deferencia ao HIDAPI, que não lê o hidraw BT).
NATIVE_BT_FRAGIL_TEXT = (
    "Modo Nativo com o controle em Bluetooth: alguns jogos não enxergam o "
    "DualSense por BT (limite do SDL). Se o jogo não vir o controle, use o "
    "cabo USB ou volte para a emulação de gamepad."
)

_NATIVE_BT_FRAGIL_UM = (
    "Modo Nativo com o Controle {quem} em Bluetooth: alguns jogos não o "
    "enxergam (limite do SDL). Se o jogo não vir esse controle, ligue-o no "
    "cabo USB ou volte para a emulação de gamepad."
)
_NATIVE_BT_FRAGIL_VARIOS = (
    "Modo Nativo com os Controles {quem} em Bluetooth: alguns jogos não os "
    "enxergam (limite do SDL). Se o jogo não vir esses controles, ligue-os no "
    "cabo USB ou volte para a emulação de gamepad."
)


def controles_bt_frageis(state: dict[str, Any] | None) -> list[int]:
    """Números dos controles frágeis por BT no Modo Nativo, do ``state_full``.

    MESA-CHEIA-11/E1. Quem decide QUAIS é o daemon
    (`daemon/ipc_handlers.controles_bt_frageis`), porque é ele que enxerga a
    mesa inteira; aqui só se lê a lista publicada, com a mesma defesa dos
    outros leitores de payload.

    **Lista vazia não quer dizer "nenhum frágil"** — quer dizer "não sei quais",
    e é o que um daemon antigo (sem a chave) ou um backend sem
    `describe_controllers` devolve. Por isso quem chama continua olhando também
    o booleano `native_bt_fragil`: o aviso acende, só que sem nomes.

    Ordena de novo o que o daemon já ordenou (`sorted(numeros)`, no fim do
    `daemon/ipc_handlers.controles_bt_frageis`). Não é desconfiança do daemon: é
    que esta é a ÚLTIMA parada antes do olho dela, e a regra "os números saem
    crescentes" tem de valer mesmo quando quem publicou o payload for um daemon
    diferente do que está no fonte de hoje (install editable: o daemon vivo é
    mais velho que o código). Custo: uma ordenação de no máximo quatro números.
    """
    if not isinstance(state, dict):
        return []
    numeros = state.get("native_bt_fragil_controles")
    if not isinstance(numeros, list):
        return []
    return sorted(n for n in numeros if isinstance(n, int) and not isinstance(n, bool))


def texto_native_bt_fragil(numeros: Sequence[int]) -> str:
    """Banner do BT frágil NOMEANDO os controles; genérico sem número.

    MESA-CHEIA-11/E1 — o número é o do CONTROLE (`numero_do_controle`: o slot
    de sessão), que é como o card se identifica no título e como o cabeçalho
    lista o alvo. Não é o número do JOGADOR: no payload real de 14/08 os dois
    divergem (slots [4, 1, 3, 2] contra jogadores [1, 2, 3, 4]), e quem ela
    precisa achar para trocar o cabo é o card, não o slot do jogo.
    """
    validos = [n for n in numeros if isinstance(n, int) and not isinstance(n, bool)]
    if not validos:
        return NATIVE_BT_FRAGIL_TEXT
    quem = juntar_rotulos([str(n) for n in validos])
    molde = _NATIVE_BT_FRAGIL_UM if len(validos) == 1 else _NATIVE_BT_FRAGIL_VARIOS
    return molde.format(quem=quem)


# GUI-05 item 3 (honestidade do dedup): texto do banner "jogo sem wrapper".
# Discreto e pro leigo — diz a consequência (duplicar) e o que o PRODUTO faz,
# sem jargão de env/vdf.
#
# ELA MANDAVA COPIAR, E O BOTÃO NÃO EXISTE — decisão dela, 05/09/2026 (`07-Q2`):
# *"O produto aplica ela"*. A frase terminava em *"Copie as opções na aba
# Sistema."*, e a aba Sistema da interface nova tem doze botões e nenhum copia
# coisa alguma (`grep -c Copiar interface/paginas/09-sistema.html` = 0). O
# Hefesto não explica a própria falha: ele a conserta. Ela recusou as TRÊS
# opções que lhe foram oferecidas (só o fato · apontar o Consertar · duas
# frases) e respondeu com uma quarta, que é a única que age.
#
# A PROMESSA É MEDIDA, E POR ISSO TRAZ A CONDIÇÃO — 06/09/2026, ONDA5-07-03.
# Quem repõe é a carona (`carona_do_wrapper.passada`), e ela NÃO tem relógio
# próprio: pega carona nos gestos de perfil, nas duas janelas — a estável por
# `profile_writer.pegar_carona_no_gesto(GESTO_SALVAR)`, a nova por
# `interface/pacotes/perfil.com_a_carona`, que o rodapé das dez abas chama no
# Aplicar, no Salvar Perfil e no Importar (ONDA5-07-02). Com a Steam aberta o
# reparo é adiado (`sentinela_do_wrapper._como_reparar`), e por isso a condição
# está ESCRITA. Uma promessa sem ela — *"reponho assim que a Steam fechar"* —
# dependeria de uma vigia que a interface nova só armava por clique dela na
# aba Lançadores (a `_VigiaDaSteam`, que saiu em 21/09/2026); prometer isso
# aqui seria prometer o que ninguém cumpria.
#
# "ATALHO DE INICIALIZAÇÃO" É A PALAVRA DA TELA e `hefesto-launch` é a da casa
# (`docs/A-LINGUA-DESTA-CASA`, §2). E os dois botões que a frase nomeia — os
# rótulos "Aplicar" e "Salvar Perfil" — estão no rodapé, que é das DEZ abas da
# interface nova: em qualquer aba onde este aviso acenda, os dois estão à
# vista. É o que mantém UMA frase com UM dono certa em toda tela que a mostre,
# e é o contrário da frase velha, que mandava a um botão inexistente.
WRAPPER_MISSING_TEXT = (
    "O jogo está rodando sem o atalho de inicialização — controles podem "
    "duplicar. Reponho o atalho no próximo Aplicar ou Salvar Perfil, com a "
    "Steam fechada."
)


def wrapper_banner_text(state: dict[str, Any] | None) -> str | None:
    """Texto do banner "jogo sem wrapper"; ``None`` quando não há aviso.

    Contrato do `state_full.gamepad_emulation.wrapper_used` (produzido pelo
    daemon cruzando o marker do `hefesto-launch` com a janela steam_app):

    - ``False`` = há jogo aberto E ele NÃO passou pelo wrapper → banner;
    - ``True`` = o jogo abriu pelo wrapper → sem banner;
    - ``None``/ausente = sem jogo aberto, ou daemon antigo sem o campo →
      sem banner (nunca alarme falso por payload incompleto).

    Só o ``False`` LITERAL acende — função pura, consumida pelas abas Início
    e Status (mesmo desenho do `vpad_degradation_text`).
    """
    if not isinstance(state, dict):
        return None
    gamepad = state.get("gamepad_emulation")
    if not isinstance(gamepad, dict):
        return None
    if gamepad.get("wrapper_used") is False:
        return WRAPPER_MISSING_TEXT
    return None


def appid_do_jogo_em_foco(state: dict[str, Any] | None) -> str:
    """O appid da Steam do jogo que está na frente, ou "" — função pura.

    A mesma derivação que a aba Lançadores faz (`a07_lancadores._appid_em_foco`)
    e que o diálogo da janela estável usa (`launch_wrapper_dialog.py:81`): a
    classe da janela vira appid por `steam_appid_from_wm_class`.
    """
    if not isinstance(state, dict):
        return ""
    from hefesto_dualsense4unix.app.actions import launch_wrapper_dialog as _lwd

    classe = state.get("window_detect_current_class") or state.get(
        "window_detect_last_class"
    )
    return _lwd.extract_steam_appid(classe) or ""


def ela_ja_respondeu_sobre(appid: str) -> bool:
    """Ela já disse "eu sei, deixa assim" sobre este jogo? — as DUAS recusas.

    São duas listas e as duas contam, porque as duas são ela dizendo a mesma
    coisa: `launch_dialog_dismissed.json` ("Não perguntar para este jogo") e
    `jogos_sem_wrapper.txt` ("Tirar daqui").

    Best-effort de propósito: qualquer falha de disco devolve ``False`` — na
    dúvida, o aviso aparece. Esconder um aviso por causa de um erro de leitura
    é pior que mostrá-lo duas vezes.

    ELA TOCA O DISCO, E O CUSTO ESTÁ MEDIDO — 06/09/2026, ONDA5-07-03. Duas
    leituras de arquivo por chamada, e quem chama é a pintura da aba Jogar, dez
    vezes por segundo (`jogar/painel.AVISOS_DA_TELA`). A
    `a07_lancadores.calados` avisa, por escrito, que reler duas listas a cada
    tique é *"disco na thread da janela"* — e o número diz que este caminho não
    o sente: **0,050 ms por tique** com os dois arquivos existindo e povoados,
    contra 2,85 ms de mediana do tique inteiro. Duas razões, e as duas são de
    desenho: `aviso_do_wrapper` só chega aqui quando há **jogo aberto sem o
    atalho** (o caso raro), e sem appid a função devolve na primeira linha, sem
    abrir nada. Trocar isto por uma vigia em segundo plano custaria uma thread e
    um TTL para poupar 0,05 ms — e deixaria a Início e a Status, que não têm
    tique, dependendo de um relógio da janela.
    """
    if not appid:
        return False
    from hefesto_dualsense4unix.app.actions import launch_wrapper_dialog as _lwd
    from hefesto_dualsense4unix.integrations import steam_launch_options as _slo

    alvo = str(appid)
    with contextlib.suppress(Exception):
        if alvo in {str(a) for a in _lwd.load_dismissed_appids()}:
            return True
    with contextlib.suppress(Exception):
        if alvo in {str(a) for a in _slo.ler_jogos_sem_wrapper()}:
            return True
    return False


def aviso_do_wrapper(state: dict[str, Any] | None) -> str | None:
    """O banner "jogo sem wrapper", CALADO quando ela já respondeu. **UM dono.**

    Nasceu em 05/09/2026, e a razão é um defeito medido: ela dispensava o aviso
    na aba Lançadores e **três outras telas continuavam acusando** — a Início, a
    Status e a coluna Atenção da aba Jogar
    (`app/actions/jogar/painel.py:649`), porque as três chamavam
    `wrapper_banner_text` direto, sem consultar lista nenhuma.

    A decisão dela, 05/09/2026 (pergunta `07-Q3`): *"as duas recusas calam
    tudo"*. E a `a07_lancadores.calados` já dizia, por escrito, que a conta
    precisava de um dono para a outra metade não a redigitar.

    `wrapper_banner_text` continua puro e continua existindo: ele responde
    *"há jogo sem wrapper agora?"*. Esta função responde a pergunta que as telas
    de fato fazem — *"há algo a dizer a ela sobre isso?"* — e é ela que as
    telas chamam.

    O SILÊNCIO MORA AQUI, E NÃO NO PACOTE DA ABA — ONDA5-07-03, 06/09/2026. A
    sprint desenhava a cura como um parâmetro nomeado em
    `jogar/painel.avisos_do_estado`, com a aba Jogar entregando a lista lida
    pela vigia da aba Lançadores. **O caminho que ficou é melhor por uma razão
    medida:** com a conta dentro da função dona, a BANCADA
    (`interface/jogar_vivo.py`, que chama `avisos_do_estado` em dois pontos)
    mede exatamente o que o produto mostra, sem ninguém ter de lembrar de
    passar a lista. Um dublê mais frouxo que a função real já envenenou outro
    arquivo por ordem de teste, em 04/09; um parâmetro que a bancada esquece de
    passar seria a mesma família de defeito.
    """
    texto = wrapper_banner_text(state)
    if texto is None:
        return None
    if ela_ja_respondeu_sobre(appid_do_jogo_em_foco(state)):
        return None
    return texto


def texto_do_radio_fragil(state: dict[str, Any] | None) -> str | None:
    """O aviso de rádio frágil no Modo Nativo, ou ``None``. **UM dono.**

    Extraído de `vpad_degradation_text` em 25/08/2026
    (PERFIS-ABRE-O-QUE-GUARDA-01/§P8) porque ganhou a **segunda** aba: a Perfis
    é quem OFERECE o Modo Nativo (um dos quatro botões do editor) e não dizia
    uma palavra sobre a fragilidade — `native_bt_fragil` tinha leitor num
    arquivo só, medido com `grep -rln` em 24/08. Duas leitoras e uma frase
    escrita duas vezes é exatamente como esta casa ganhou os oito pares da F5;
    então a decisão virou função com nome, e as duas a chamam.

    O comportamento é o mesmo, byte a byte: a LISTA manda quando existe (nomeia
    quem está frágil) e o booleano continua acendendo o aviso genérico, que é o
    que um daemon mais VELHO que esta janela sabe dizer — install editable
    deixa os dois convivendo até o próximo start (MESA-CHEIA-11/E1).
    """
    if not isinstance(state, dict):
        return None
    frageis = controles_bt_frageis(state)
    if frageis or state.get("native_bt_fragil") is True:
        return texto_native_bt_fragil(frageis)
    return None


def vpad_degradation_text(state: dict[str, Any] | None) -> str | None:
    """Texto do banner de degradação do vpad; ``None`` quando não há aviso.

    UX-03: o `state_full.gamepad_emulation` expõe `backend` ("uhid" = DualSense
    Edge real com hidraw; "uinput" = fallback sem hidraw). Máscara DualSense no
    backend uinput significa vibração in-game morta e separação do controle
    físico não garantida — sem o banner, a usuária conclui que "o hefesto não
    funciona". Função pura (padrão `_flavor_label`), consumida pelas abas
    Início e Status.

    DEDUP-06 (o guard anti-veneno): o banner também fala pelos jogadores do
    co-op — `dedup_ok=False` com motivo `jogador_N_uinput` acende o aviso
    mesmo com o vpad primário saudável — e pelo estado BT+Nativo
    (`native_bt_fragil` do state_full, hoje acompanhado da lista
    `native_bt_fragil_controles`), que tem aviso próprio e NOMEIA quais.

    Sem alarme falso: backend ausente/"" é transitório real (vpad subindo, o
    `_gamepad_device` ainda None — o `ipc_handlers` só emite a chave com device
    vivo) e NÃO acende o banner; `dedup_motivo="vpad_ausente"` idem (mesmo
    transitório visto pelo guard); máscara xbox em uinput é o desenho normal;
    fora do modo gamepad não há vpad a avaliar.
    """
    if not isinstance(state, dict):
        return None
    # §P8 (25/08/2026): a decisão do rádio frágil saiu daqui e virou
    # `texto_do_radio_fragil`, porque a aba Perfis passou a precisar da MESMA
    # frase. O banner desta aba não mudou — ele só parou de ser o dono.
    do_radio = texto_do_radio_fragil(state)
    if do_radio is not None:
        return do_radio
    if mode_of_state(state) != MODE_GAMEPAD:
        return None
    gamepad = state.get("gamepad_emulation")
    if not isinstance(gamepad, dict):
        return None
    if gamepad.get("flavor") != "dualsense":
        return None
    # O-MODO-XBOX-NAO-E-QUEDA-02 (27/09/2026): quem diz se o pad caiu é o
    # daemon (`degraded`, de `motivo_da_degradacao`). Ler `backend == "uinput"`
    # aqui acendia o aviso de queda sobre o modo Xbox que ela escolheu.
    if gamepad.get("degraded") is True:
        return VPAD_DEGRADED_TEXT
    motivo = gamepad.get("dedup_motivo")
    if (
        gamepad.get("dedup_ok") is False
        and isinstance(motivo, str)
        and "jogador" in motivo
    ):
        # MESA-CHEIA-11/E2: o gatilho continua sendo o mesmo ("jogador" no
        # motivo, o que cobre o `jogador_?_uinput` sem número); o que mudou é
        # que o texto passa a dizer QUAL, quando o daemon disse.
        return texto_coop_degradado(jogadores_degradados(motivo))
    return None


#: COOP-SEM-INTERRUPTOR-01 (06/08/2026): rótulo do botão que era "Renumerar
#: agora". Ele deixou de ser só faxina de numeração: agora RECONCILIA os
#: jogadores primeiro (`coop.sync`) e compacta a numeração depois
#: (`identity.renumber`). A troca de nome é a entrega 5 do roteiro — sem ela,
#: tirar "Preparar co-op" da tela tiraria dela o único gesto capaz de trazer de
#: volta o jogador que nasce e morre em dois segundos.
RECONCILIAR_LABEL = "Reconciliar jogadores"

# ONDA-U (U2/U10) + COOP-SEM-INTERRUPTOR-01 (06/08): texto exibido quando há
# jogo aberto. NOTA DATADA — até 06/08/2026 este aviso DESABILITAVA o botão,
# porque o gesto era só `identity.renumber` e o daemon o recusa com jogo aberto
# (repintar o LED do controle em uso no meio da partida é o erro que a NUMA-03
# fechou). Com a reconciliação dos jogadores no mesmo botão, desabilitar
# passaria a esconder o gesto EXATAMENTE quando ela mais precisa dele — o P2 cai
# DURANTE a partida. Então o aviso vira o que sempre deveria ter sido: uma
# explicação do que NÃO vai acontecer, com o botão de pé.
RECONCILIAR_JOGO_ABERTO_TEXT = (
    "Com o jogo aberto os jogadores voltam, mas a numeração não muda — "
    "evita repintar o controle em uso no meio da partida."
)


def jogo_com_autoridade(state: dict[str, Any] | None) -> bool:
    """O jogo está com a autoridade de exibição AGORA? — função pura.

    Uma fonte só (``state_full.game_signal.authority == "game"``) para as três
    coisas desta aba que dependem dela: o aviso do "Reconciliar jogadores", o
    motivo da divergência de máscara (PONTE-NA-TELA-01) e o ``_jogo_aberto``
    que a aba Perfis lê. É o MESMO critério que o daemon usa no gate R-04
    (`subsystems/gamepad._recriacao_bloqueada_por_jogo` → `_autoridade_do_jogo`)
    e no handler de ``identity.renumber``: nunca uma segunda fonte da verdade.

    Sinal ausente/desconhecido devolve ``False`` — sem alarme falso.
    """
    if not isinstance(state, dict):
        return False
    game_signal = state.get("game_signal")
    if not isinstance(game_signal, dict):
        return False
    return bool(game_signal.get("authority") == "game")


def _reconciliar_gate_text(state: dict[str, Any] | None) -> str | None:
    """Aviso do "Reconciliar jogadores"; ``None`` = nada a dizer — função pura
    (padrão ``vpad_degradation_text``/``wrapper_banner_text``).

    Espelha o MESMO critério do handler de ``identity.renumber``
    (``display_authority == 'game'`` via ``state_full.game_signal.
    authority``, lido por `jogo_com_autoridade`) — nunca uma segunda fonte da
    verdade; se o daemon ainda não fiou o sinal (``game_signal`` ausente/
    authority desconhecida), não há aviso (sem alarme falso).
    """
    if not isinstance(state, dict):
        return None
    return RECONCILIAR_JOGO_ABERTO_TEXT if jogo_com_autoridade(state) else None


# MODO-QUE-NAO-CONTROLA-01 (09/08/2026) — medido com ela ao vivo, às 23h50.
#
# Ela escolheu "Controlar o PC", clicou no "Aplicar" e relatou: *"cliquei em
# aplicar e nada"*. O modo ENTROU (o journal prova: `native_mode_changed
# native=False`, `gamepad_controller_grab state=off`, `mouse_preference_restored
# enabled=False ok=True`) — e o controle não movia o cursor, porque a
# preferência de mouse persistida dela estava desligada.
#
# O daemon fez o certo, e continua fazendo: `mouse.emulation.restore` RESTAURA a
# preferência dela (HARM-06), não impõe uma. Ligar o mouse por conta própria
# atropelaria o interruptor que ela mesma desligou na aba Navegação — e "a
# vontade na GUI prevalece sempre" (decisão dela, 09/08) vale para o gesto do
# interruptor tanto quanto para o gesto do modo.
#
# O que estava errado era o SILÊNCIO: o modo cujo nome promete controlar o PC
# entrava sem controlar nada e nenhuma superfície dizia por quê. Ela só
# descobriu quando alguém leu o journal por ela.
#
# Estas frases são o mesmo padrão do `_reconciliar_gate_text` logo acima: dizem
# o que NÃO vai acontecer e onde é o botão — sem impedir gesto nenhum. E são o
# espelho do `mouse_actions.MODE_GATE_HINT`, que já mandava a usuária de lá para
# cá ("Só dá para ligar o mouse em \"Controlar o PC\" (aba Início)"); faltava a
# volta.
TEXTO_DESKTOP_SEM_MOUSE: Final[str] = (
    "Você está em \"Controlar o PC\", mas o mouse emulado está desligado — o "
    "controle não move o cursor. Ligue \"Emular mouse\" na aba Navegação."
)

TEXTO_DESKTOP_SEM_TECLADO: Final[str] = (
    "Você está em \"Controlar o PC\", mas o teclado emulado está desligado — o "
    "controle não digita. Ligue \"Emular teclado\" na aba Navegação."
)

TEXTO_DESKTOP_SEM_MOUSE_NEM_TECLADO: Final[str] = (
    "Você está em \"Controlar o PC\", mas o mouse e o teclado emulados estão "
    "desligados — o controle não move o cursor nem digita. Ligue os dois na "
    "aba Navegação."
)


def texto_do_desktop_sem_emulacao(
    state: dict[str, Any] | None,
    *,
    modo_exibido: object = None,
    modo_mudou_agora: bool = False,
) -> str | None:
    """Aviso do "Controlar o PC" calado; ``None`` = nada a dizer — função pura.

    MODO-QUE-NAO-CONTROLA-01. Mesmo desenho de `vpad_degradation_text` e
    `wrapper_banner_text`: quem decide é uma função sem GTK e sem daemon, e a
    aba só escreve o que ela devolve.

    As três condições, e cada uma existe para não acender alarme falso:

    1. **o modo VIGENTE é desktop** (`mode_of_state`) — em "Jogar pelo Hefesto"
       e no Modo Nativo o mouse está desligado pela exclusão mútua do daemon, o
       que é o desenho normal e não tem nada de errado;
    2. **o modo EXIBIDO também é desktop** — com uma escolha pendente de SAIR do
       desktop, avisar sobre o modo que ela está deixando responderia a pergunta
       errada (a caixa mostra a escolha dela, não o vigente: AGORA-E-DEPOIS-01);
    3. **o modo não mudou NESTE tique** — a transição para desktop dispara três
       IPCs e o `mouse.emulation.restore` é o ÚLTIMO deles. Julgar a emulação no
       mesmo tique em que o modo mudou acenderia o aviso enquanto a cura ainda
       está em voo, e ele sumiria sozinho 2 s depois. Um aviso que pisca é
       ruído; este espera um tique e só fala do que ficou de pé.

    Só o ``False`` LITERAL acende, para mouse e teclado: bloco ausente (daemon
    antigo, payload incompleto) ou chave ausente não viram aviso — a mesma
    disciplina do ``wrapper_used``.

    O teclado entra aqui pela mesma razão que o mouse: "Controlar o PC" promete
    mouse E teclado (`_MODE_DESCRIPTIONS["desktop"]`), e o teclado emulado tem
    interruptor próprio na mesma aba Navegação desde a EMULACAO-NO-JOGO-01. A
    diferença é que o "off" do teclado é SEMPRE gesto dela — nenhum caminho
    automático escreve `keyboard_emulation_enabled` (só o boot, lendo o flag
    dela, e o `keyboard.emulation.set`) —, então aqui não há nem a dúvida que o
    mouse tem.
    """
    if not isinstance(state, dict):
        return None
    if modo_mudou_agora:
        return None
    if mode_of_state(state) != MODE_DESKTOP:
        return None
    if modo_exibido is not None and modo_exibido != MODE_DESKTOP:
        return None
    mouse = state.get("mouse_emulation")
    teclado = state.get("keyboard_emulation")
    mouse_off = isinstance(mouse, dict) and mouse.get("enabled") is False
    teclado_off = isinstance(teclado, dict) and teclado.get("enabled") is False
    if mouse_off and teclado_off:
        return TEXTO_DESKTOP_SEM_MOUSE_NEM_TECLADO
    if mouse_off:
        return TEXTO_DESKTOP_SEM_MOUSE
    if teclado_off:
        return TEXTO_DESKTOP_SEM_TECLADO
    return None


def reconciliar_toast(jogadores: object, resultado_renumber: object) -> str:
    """Frase única do "Reconciliar jogadores" — função pura (06/08/2026).

    Um clique, dois passos, UM toast: anunciar duas vezes o mesmo gesto seria
    ruído, e anunciar só um deles esconderia metade do que aconteceu. A ordem
    da frase é a ordem dos passos — jogadores primeiro (é o que ela veio
    buscar), numeração depois (é acabamento).

    ``resultado_renumber`` é o retorno cru do ``identity.renumber`` (ou ``None``
    quando o IPC do acabamento falhou): a recusa por jogo aberto NÃO vira falha
    do gesto, pela mesma razão do ``reported_step_index`` — com os jogadores já de
    pé, um toast de erro seria a interface mentindo.
    """
    n = jogadores if isinstance(jogadores, int) and not isinstance(jogadores, bool) else None
    cabeca = (
        f"Jogadores reconciliados — {n} jogador(es)."
        if n is not None
        else "Jogadores reconciliados."
    )
    if not isinstance(resultado_renumber, dict):
        return f"{cabeca} Não consegui conferir a numeração."
    if not resultado_renumber.get("ok"):
        if resultado_renumber.get("reason") == "sessao_de_jogo_aberta":
            return f"{cabeca} A numeração só muda com o jogo fechado."
        return f"{cabeca} Não consegui compactar a numeração."
    renumerados = resultado_renumber.get("renumbered")
    quantos = len(renumerados) if isinstance(renumerados, dict) else 0
    if quantos:
        return f"{cabeca} Numeração compactada em {quantos} controle(s)."
    return f"{cabeca} A numeração já estava compacta."


# --- PONTE-NA-TELA-01: a divergência e a ponte, escritas na aba -------------
#
# Os dois defeitos de tela medidos na noite de 18→19/08/2026, com o jogo
# FICTICIO04 aberto:
#
# 1. ela escolheu "Xbox 360" no seletor "O jogo vê o controle como:", e a
#    janela seguiu dizendo que estava tudo certo enquanto o aparelho continuava
#    DualSense. O gate R-04 do daemon (`_recriacao_bloqueada_por_jogo`) tinha
#    RECUSADO a troca — destruir/recriar o vpad com o jogo segurando os handles
#    arranca o controle da mão dela no meio da partida — e nada na tela disse
#    isso. Pior: o rodapé anunciou desfecho de sucesso sobre a recusa, porque
#    `set_gamepad_emulation` devolve o MESMO ``True`` para "apliquei", "já
#    estava" e "recusei" (o contrato de retorno é "ativo ao final", não
#    "apliquei o pedido" — está escrito no próprio `start_gamepad_emulation`);
# 2. a janela não dizia por ONDE o jogo estava recebendo o controle.
#
#    CORREÇÃO DE FATO — 25/08/2026 (I6, ramo 2). Este parágrafo dizia: *"com a
#    exceção de Steam Input ativa o vpad é suspenso, `gamepad_emulation.enabled`
#    cai para False e `mode_of_state` chama isso de Controlar o PC — a aba
#    mostrava o modo desktop com o jogo jogando pelo espelho da Steam"*. Aquilo
#    era verdade até **09/08/2026**, e a decisão dela naquele dia
#    (ESCONDER-EM-VEZ-DE-SAIR-01) trocou o mecanismo: a exceção passou a
#    ESCONDER O FÍSICO e a MANTER O VPAD DE PÉ, então a emulação NÃO cai, o modo
#    NÃO vira desktop, e quem alimenta o jogo durante a exceção continua sendo o
#    gamepad do Hefesto (medição em jogo de 11/08: zero espelhos da Steam —
#    `docs/protocol/pilha-steam-input-xpad-sdl.md`, §2.4-bis).
#
#    O defeito de ONDE continuou existindo, e é o que esta aba curou: a linha da
#    ponte respondia sobre o VPAD e a pessoa lia como resposta sobre o JOGO —
#    daí o verde com a mesa vazia (I6, o veredito que faltava).
#
# A voz é a do diagnóstico da aba Sistema (`descrever_deteccao_de_janela`):
# prefixo fixo, o veredito em cor, e a frase em português de quem usa. As cores
# são as mesmas três de lá e do cartão "Saúde do sistema".

#: Verde/laranja do diagnóstico da aba Sistema (`daemon_actions`, mesmo par).
_COR_OK = "#50fa7b"
_COR_AVISO = "#ffb86c"

#: Prefixo fixo da linha da ponte. "Ponte" é palavra DELA (18/08): "o Hefesto é
#: a construção de todas as pontes, de forma que usemos sempre todas as
#: features do DualSense".
PONTE_PREFIXO = "Ponte com o jogo: "

#: Prefixo da linha de divergência, no mesmo formato ("assunto: veredito —
#: explicação") do `PONTE_PREFIXO` e do detector de janela da aba Sistema.
DIVERGENCIA_PREFIXO = "Sua escolha: "


def _escapar(texto: object) -> str:
    """Escapa markup Pango. Os rótulos de máscara são literais, mas o
    `_flavor_label` devolve o id CRU para uma máscara desconhecida (payload de
    daemon mais novo) — e um `&` ali viraria markup inválido, que o GTK recusa
    inteiro: a linha sumiria da tela em vez de mostrar o id estranho.
    """
    return (
        str(texto)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def mascara_viva(state: dict[str, Any] | None) -> str | None:
    """A máscara que o gamepad virtual VIVO está usando; ``None`` = não sei.

    Duas fontes, nesta ordem:

    1. um campo explícito do daemon, se ele existir. A leitura é por
       ``getattr``/``get`` tolerante porque a lane do daemon publica esse campo
       em paralelo a esta: com um daemon que ainda não o traz, a função
       simplesmente cai no item 2 em vez de estourar;
    2. o ``backend``, que já existe e já é publicado. ``backend == "uhid"``
       implica máscara DualSense e não pode ser outra coisa: o
       `virtual_pad._try_uhid` recusa o uhid para Xbox de saída ("Xbox não é
       trabalho do uhid" — o `hid_playstation` só faz bind em produto Sony).

    ``backend == "uinput"`` é AMBÍGUO de propósito (Xbox normal ou DualSense
    degradado usam o mesmo backend) e devolve ``None``: dizer "não sei" é o
    comportamento honesto, e quem chama trata o ``None`` como "sem divergência
    a afirmar". Enquanto o campo explícito não existir, a divergência é medida
    contra `gamepad_emulation.flavor` — que serve, porque o daemon só grava
    `config.gamepad_flavor` DEPOIS de o vpad novo nascer
    (`subsystems/gamepad.py:2556`); uma troca recusada pelo gate volta com a
    máscara antiga no payload.
    """
    if not isinstance(state, dict):
        return None
    gamepad = state.get("gamepad_emulation")
    if not isinstance(gamepad, dict):
        return None
    for chave in ("flavor_vivo", "live_flavor", "flavor_ativo"):
        valor = gamepad.get(chave)
        if isinstance(valor, str) and valor:
            return valor
    if gamepad.get("backend") == "uhid":
        return "dualsense"
    return None


def mascara_do_aparelho(state: dict[str, Any] | None) -> str | None:
    """A máscara que o JOGO vê agora; ``None`` = não sei (offline/sem vpad).

    O explícito (`mascara_viva`) vence; sem ele vale o `gamepad_emulation.
    flavor` do payload, que é `config.gamepad_flavor` — gravado só depois de o
    vpad novo existir, e portanto ainda o ANTIGO quando o gate recusa a troca.
    """
    viva = mascara_viva(state)
    if viva:
        return viva
    if not isinstance(state, dict):
        return None
    gamepad = state.get("gamepad_emulation")
    if not isinstance(gamepad, dict):
        return None
    valor = gamepad.get("flavor")
    return valor if isinstance(valor, str) and valor else None


#: As duas origens possíveis de uma máscara "escolhida" — I3 (25/08/2026).
#:
#: São DOIS FATOS diferentes, e a frase que os confundia acusava a pessoa de um
#: gesto que ela não deu: com a fonte 1 morta (§2.2c da sprint), a divergência
#: era SEMPRE medida contra `draft.source_mode.gamepad_flavor` — a máscara do
#: PERFIL, que entra sozinho pelo autoswitch — e a tela dizia "você escolheu
#: Xbox 360" sobre um valor que ela nunca clicou.
FONTE_GESTO_DELA: Final[str] = "gesto"
FONTE_PERFIL: Final[str] = "perfil"

#: Prefixo da linha quando a máscara veio do PERFIL, e não do dedo dela. Mesmo
#: formato dos outros ("assunto: veredito — explicação").
#:
#: PROVISÓRIO — decisão dela. CLASSE DE TELA: ESTRUTURAL.
DIVERGENCIA_DO_PERFIL_PREFIXO: Final[str] = "O perfil ativo: "


def mascara_divergente_do_daemon(
    state: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """A divergência que o daemon apontou para o jogo EM CENA; ``None`` se não há.

    I3 (25/08/2026). O daemon publica isto desde a MASCARA-01
    (`daemon/ipc_handlers.py`, `gamepad_emulation.mascara_divergente`) e a
    janela **não tinha um leitor** — `grep -rn "mascara_divergente" src/` só
    achava o escritor. Ele é o ALARME: o jogo está em cena AGORA e vê máscara
    diferente da que o perfil dele pede. A lista irmã
    (`mascara_divergencias`) é antecipação de jogo fechado, e esta função
    deliberadamente NÃO a lê — mostrar divergência de jogo que não está aberto
    seria aviso sobre coisa que não está em uso.

    Shape publicado: ``{appid, profile, mascara_perfil, mascara_viva, motivo,
    em_cena}``. Leitura defensiva em tudo: payload de outro formato devolve
    ``None`` em vez de estourar dentro de um render.
    """
    if not isinstance(state, dict):
        return None
    gamepad = state.get("gamepad_emulation")
    if not isinstance(gamepad, dict):
        return None
    alarme = gamepad.get("mascara_divergente")
    return alarme if isinstance(alarme, dict) and alarme else None


def texto_da_divergencia(
    escolhida: object,
    no_aparelho: object,
    *,
    jogo_aberto: bool,
    fonte: object = FONTE_GESTO_DELA,
    perfil: object = None,
) -> str | None:
    """A frase da divergência entre o que ela escolheu e o que o jogo vê.

    ``None`` quando não há divergência a mostrar — inclusive quando falta uma
    das duas pontas: afirmar divergência sem saber as duas máscaras seria o
    alarme falso que os outros banners desta aba evitam de propósito.

    Duas frases porque são duas verdades diferentes:

    - **com o jogo aberto** o Hefesto RECUSOU a troca de propósito (gate R-04),
      e a recusa tem cura conhecida: fechar e abrir o jogo. A frase diz o
      motivo, senão a recusa vira "o Hefesto não obedece";
    - **sem jogo aberto** não há gate nenhum — a escolha simplesmente não
      chegou, e o que resta a dizer é a verdade nua mais o gesto que tenta de
      novo.

    ``fonte`` E ``perfil`` — I3 (25/08/2026), e são a metade que faltava
    ---------------------------------------------------------------------

    Duas verdades viraram QUATRO frases, porque quem pediu a máscara também é
    fato. Com a fonte 1 morta (`_home_flavor_pedido` sem escritor — §2.2c da
    sprint), a divergência era sempre medida contra
    ``draft.source_mode.gamepad_flavor``, que é **a máscara do PERFIL** — e o
    perfil entra sozinho pelo autoswitch. A tela dizia *"você escolheu Xbox
    360"* sobre um valor que ela nunca clicou, e quatro dos perfis desta casa
    pedem ``xbox`` (MASCARA-QUE-GRUDA-01).

    ``FONTE_GESTO_DELA`` mantém "você escolheu"; ``FONTE_PERFIL`` nomeia o
    perfil. O default continua sendo o gesto — quem não declara a origem está
    afirmando a mesma coisa que afirmava antes, e nenhum chamador antigo passa
    a mentir por causa desta mudança.

    Devolve MARKUP, e o veredito vai colorido por `<span>` em vez de por classe
    de CSS. Não é preferência: `.hefesto-dualsense4unix-window label
    { color: #f8f8f2 }` (`theme.css:470`, especificidade 0,1,1) vence
    `.hefesto-dualsense4unix-status-warn` (0,1,0), e a própria `theme.css`
    documenta essa armadilha no BUG-GUI-FOOTER-LABEL-BRANCO-01. Medido na foto
    offscreen desta leva: o aviso saía #f8f8f2, indistinguível do texto ao
    lado. O `descrever_deteccao_de_janela` da aba Sistema já usa `<span>` pelo
    mesmo motivo — é a voz da casa para diagnóstico, e é a que funciona.
    """
    if not isinstance(escolhida, str) or not escolhida:
        return None
    if not isinstance(no_aparelho, str) or not no_aparelho:
        return None
    if escolhida == no_aparelho:
        return None
    quero = _escapar(_flavor_label(escolhida))
    tenho = _escapar(_flavor_label(no_aparelho))
    # I3 (25/08/2026): quem PEDIU decide a voz. "Você escolheu" só sobre gesto
    # dela; vindo do perfil, a frase nomeia o perfil — porque o perfil entra
    # sozinho pelo autoswitch e acusar a pessoa de um gesto que ela não deu é
    # pior que não dizer nada.
    if fonte == FONTE_PERFIL:
        nome = _escapar(perfil) if isinstance(perfil, str) and perfil else None
        quem = f"o perfil “{nome}” pede" if nome else "o perfil ativo pede"
        prefixo = DIVERGENCIA_DO_PERFIL_PREFIXO
    else:
        quem = "você escolheu"
        prefixo = DIVERGENCIA_PREFIXO
    if jogo_aberto:
        return (
            prefixo
            + f'<span foreground="{_COR_AVISO}">ainda não chegou ao '
            f"aparelho</span> — {quem} {quero}; o jogo aberto ainda vê "
            f"{tenho}. Trocar agora arrancaria o controle do jogo no meio da "
            "partida, então a escolha vale quando o jogo fechar e abrir "
            "de novo."
        )
    return (
        prefixo
        + f'<span foreground="{_COR_AVISO}">não chegou ao aparelho</span> — '
        f"{quem} {quero}; o Hefesto está com {tenho}. Escolha de novo."
    )


def controles_na_mesa(state: dict[str, Any] | None) -> int:
    """Quantos controles CONECTADOS o daemon reporta — função pura.

    O filtro por ``connected`` não é escolha desta função: é o do produto.
    ``describe_controllers`` devolve UMA entrada com ``connected=False`` quando
    não há controle nenhum, e a aba filtra exatamente assim desde a
    HARM-CARD-FANTASMA-01. Contar sem o filtro daria "1 controle" com a mesa
    vazia — que é o card fantasma de volta, por outra porta.

    Uma contagem, um lugar: a linha da ponte (I6) e o frame de Controles têm de
    concordar sobre quantos controles há, senão a aba volta a dizer duas coisas
    no mesmo instante — que é o defeito que esta onda inteira existe para
    fechar.
    """
    if not isinstance(state, dict):
        return 0
    entradas = state.get("controllers") or []
    return len(
        [c for c in entradas if isinstance(c, dict) and c.get("connected")]
    )


def texto_da_ponte(state: dict[str, Any] | None) -> str:
    """Markup da linha "Ponte com o jogo" — função pura, voz da aba Sistema.

    Responde a pergunta que a janela inteira não respondia: **por onde o jogo
    está recebendo o controle agora?** A ordem das perguntas é a ordem em que
    uma resposta invalida a seguinte:

    1. sem daemon não há o que afirmar (mesma disciplina do `autoswitch_lock_
       text`: offline é "não sei", nunca "nenhuma");
    2. Modo Nativo — o físico vai para o jogo e o Hefesto não está no caminho;
    3. gamepad do Hefesto, dizendo QUAL máscara o jogo vê — e, com a mesa
       vazia, dizendo que a ponte está de pé e sem quem a atravesse;
    4. nenhuma — e aí a frase aponta o botão que constrói uma.

    ERAM CINCO, e a segunda saiu — I6, ramo 2, 25/08/2026
    -----------------------------------------------------

    A pergunta que saiu era *"exceção de Steam Input com o vpad suspenso"*, e a
    frase dela dizia: *"pelo Steam Input — neste jogo a Steam entrega os botões,
    e o Hefesto segue cuidando dos gatilhos, da cor e da vibração."* Ela nunca
    apareceu na tela, e não pode voltar como estava. Três medições, nesta ordem:

    1. **A condição é inalcançável** — `VPAD-SUSPENSO-MORTO-01`/E1, MEDIDO em
       25/08/2026: `daemon._steam_input_vpad_suspenso` só anda para `False`
       desde o commit `d8022ea` (09/08/2026), e esta era uma das CINCO leituras
       de produção de um valor impossível. O portão que guarda o achado é
       `tests/unit/test_portao_o_par_com_metade_ligada.py`.
    2. **Trocar a condição por `excecao_ativa` sozinho — a saída recomendada
       para o PAR — publicaria aqui uma frase que a medição derruba.** Desde a
       `ESCONDER-EM-VEZ-DE-SAIR-01` (09/08/2026, decisão dela: *a allowlist do
       Steam Input NÃO tira o Hefesto da frente*), a exceção **esconde o
       físico** (`esconder_o_fisico_para_o_jogo`) e **mantém o vpad de pé**. Ou
       seja: na exceção quem alimenta o jogo continua sendo o gamepad do
       Hefesto — o oposto do que a frase dizia.
    3. **E há medição em jogo, não só leitura de código** —
       `docs/protocol/pilha-steam-input-xpad-sdl.md`, §2.4-bis, MEDIDO em
       11/08/2026 com um appid da allowlist DELA em sessão: **zero espelhos**
       da Steam no sistema, os dois vpads do Hefesto de pé, quatro controles
       com jogador e vibração, e o aceite dela. A Steam não estava entregando
       botão nenhum.

    Logo, com a exceção ativa, a resposta verdadeira é a da terceira pergunta —
    que é a que a aba já dá. **Silêncio aqui não é buraco:** quem tem a fita da
    exceção de Steam Input é a aba Emulação (`markup_status_steam_input`), e é
    lá que ela é nomeada.

    O que fica em aberto, e é DELA: se a Início deve NOMEAR a exceção (algo
    como "…e a Steam está no meio neste jogo"). É texto novo na primeira tela,
    e texto de tela é palavra dela — PROVA-DE-TELA-01.
    """
    if not isinstance(state, dict):
        return PONTE_PREFIXO + "não sei — o Hefesto está desligado."
    if state.get("native_mode"):
        return (
            PONTE_PREFIXO
            + f'<span foreground="{_COR_OK}">direto (Sony)</span> — o jogo fala '
            "com o DualSense sem o Hefesto no meio."
        )
    gamepad = state.get("gamepad_emulation")
    if isinstance(gamepad, dict) and gamepad.get("enabled"):
        # I6 (25/08/2026) — O VEREDITO QUE FALTAVA: a ponte de pé sem quem a
        # atravesse. MEDIDO na bancada de 23/08 com ZERO DualSense na casa: o
        # frame de Controles dizia "Nenhum controle conectado." e esta linha,
        # logo acima, dizia em VERDE "pelo Hefesto — o jogo recebe o controle".
        # A função respondia sobre o VPAD e a pessoa lia como resposta sobre o
        # JOGO. É a forma exata do defeito F7 nesta aba: o estado vazio pintado
        # com a cor do estado bom.
        #
        # A ordem das perguntas NÃO muda — isto é uma bifurcação DENTRO da
        # pergunta do gamepad, e vem antes de nomear a máscara porque não há a
        # quem a máscara se aplique.
        if not controles_na_mesa(state):
            return (
                PONTE_PREFIXO
                + f'<span foreground="{_COR_AVISO}">de pé, e vazia</span> — o '
                "gamepad do Hefesto está montado, e não há nenhum controle "
                "ligado para alimentá-lo. Ligue um controle para o jogo "
                "receber alguma coisa."
            )
        no_aparelho = mascara_do_aparelho(state)
        visto = (
            _escapar(_flavor_label(no_aparelho)) if no_aparelho else "um controle"
        )
        return (
            PONTE_PREFIXO
            + f'<span foreground="{_COR_OK}">pelo Hefesto</span> — o jogo '
            f"recebe o controle do gamepad do Hefesto, e o vê como {visto}."
        )
    return (
        PONTE_PREFIXO
        + f'<span foreground="{_COR_AVISO}">nenhuma</span> — nenhum jogo está '
        'recebendo controle do Hefesto. Escolha "Jogar pelo Hefesto" para o '
        "jogo ver um controle."
    )


#: Os desfechos distinguíveis de um `gamepad.emulation.set`. Os três primeiros
#: são o contrato que a lane do daemon está construindo em paralelo; os dois
#: últimos são desta janela — "falhou" já existia (status "failed") e "incerto"
#: é o que sobra quando o daemon do outro lado do socket é antigo demais para
#: dizer qualquer das coisas acima.
DESFECHO_APLICADO = "aplicado"
DESFECHO_JA_ESTAVA = "ja_estava"
DESFECHO_BLOQUEADO = "bloqueado_por_jogo"
DESFECHO_FALHOU = "falhou"
DESFECHO_INCERTO = "incerto"

#: Aliases aceitos no payload para o mesmo desfecho — a lane do daemon pode
#: nomear a chave em português ou em inglês, e esta janela não pode passar a
#: mentir por causa de uma letra. O que NÃO se aceita é inferir "aplicado" de
#: um campo que não existe: sem informação o desfecho é "incerto".
_ALIASES_DE_DESFECHO = {
    "aplicado": DESFECHO_APLICADO,
    "applied": DESFECHO_APLICADO,
    "ja_estava": DESFECHO_JA_ESTAVA,
    "já_estava": DESFECHO_JA_ESTAVA,
    "already": DESFECHO_JA_ESTAVA,
    "no_op": DESFECHO_JA_ESTAVA,
    "bloqueado_por_jogo": DESFECHO_BLOQUEADO,
    "blocked_by_game": DESFECHO_BLOQUEADO,
    "recusado_por_jogo": DESFECHO_BLOQUEADO,
    "adiado_jogo_aberto": DESFECHO_BLOQUEADO,
    "falhou": DESFECHO_FALHOU,
    "failed": DESFECHO_FALHOU,
}


def desfecho_da_troca(resultado: Any, *, pedida: object = None) -> str:
    """Desfecho de um ``gamepad.emulation.set`` — função pura.

    A raiz do defeito 1 é que `set_gamepad_emulation` devolve **True** para
    três desfechos diferentes (apliquei / já estava / recusei pelo gate R-04) e
    o handler traduz isso em ``status: "ok"``. Quem chamava lia o "ok" e
    anunciava sucesso sobre uma recusa.

    A leitura tem duas camadas, e a segunda é o que faz esta cura valer HOJE,
    sem esperar o daemon:

    1. o campo distinguível, quando o payload o traz (``desfecho``/``outcome``,
       nos aliases acima). É o contrato que a outra lane está montando; aqui
       ele é consumido defensivamente — chave ausente não é erro;
    2. a **máscara devolvida**. O handler já responde ``flavor: config.
       gamepad_flavor``, e o daemon só grava esse campo DEPOIS de o vpad novo
       nascer: uma troca recusada volta com a máscara ANTIGA. Comparar o que
       voltou com o que foi pedido separa "aplicou" de "não aplicou" com o
       payload que já existe. Era só ninguém olhar para o campo.

    ``incerto`` é devolvido quando nada disso está disponível — e quem chama
    tem de escolher uma frase que não afirme sucesso.
    """
    if not isinstance(resultado, dict):
        return DESFECHO_INCERTO
    for chave in ("desfecho", "outcome"):
        bruto = resultado.get(chave)
        if isinstance(bruto, str) and bruto:
            conhecido = _ALIASES_DE_DESFECHO.get(bruto.strip().lower())
            if conhecido is not None:
                return conhecido
    if resultado.get("status") == "failed":
        return DESFECHO_FALHOU
    devolvida = resultado.get("flavor")
    if isinstance(pedida, str) and pedida and isinstance(devolvida, str) and devolvida:
        return DESFECHO_APLICADO if devolvida == pedida else DESFECHO_BLOQUEADO
    return DESFECHO_INCERTO


def toast_da_troca_de_mascara(desfecho: str, pedida: object) -> str:
    """A frase do rodapé para cada desfecho — função pura.

    O que esta função existe para impedir: o rodapé dizer "pronto" sobre uma
    troca recusada. Cada desfecho tem uma frase própria, e a do bloqueio diz o
    motivo E o caminho — a mesma disciplina do `RECONCILIAR_JOGO_ABERTO_TEXT`.
    """
    alvo = _flavor_label(pedida)
    if desfecho == DESFECHO_BLOQUEADO:
        return (
            f"Ainda não: o jogo aberto está com o controle. {alvo} vale quando "
            "o jogo fechar e abrir de novo."
        )
    if desfecho == DESFECHO_JA_ESTAVA:
        return f"Nada a mudar — o jogo já via: {alvo}"
    if desfecho == DESFECHO_FALHOU:
        return f"Não consegui trocar para {alvo} — o jogo continua como estava."
    if desfecho == DESFECHO_INCERTO:
        # Sem dado que sustente "pronto", a frase descreve o que a janela
        # REALMENTE sabe (o pedido saiu) e manda ela conferir na linha que
        # agora responde isso.
        return f"Pedi a troca para {alvo} — confira em “Ponte com o jogo”."
    return f"O jogo agora vê: {alvo}"


#: O vocabulário de transporte DA TELA, e ele tem UM dono: esta tabela.
#:
#: I9 (25/08/2026). Medido no §2.2h da sprint: QUATRO dialetos para o mesmo
#: fato, na mesma janela — a Início dizia `USB`/`BT`, os externos `cabo`/`BT`, a
#: Configurações `Rádio em uso`, e o mapa, que é o PORTÃO, `cabo`/`rádio`.
#: Nenhum deles estava errado sozinho; juntos ensinavam que são coisas
#: diferentes.
#:
#: A I9 FOI REVOGADA POR ELA EM 21/09/2026, e a revogação veio em dois tempos,
#: com a janela aberta na frente dela. Primeiro a caixa: *"cabo e bt escrito em
#: minúsculo. Escreva: Cabo ou BT"*; <!-- noqa-acento: citação literal dela -->
#: e depois, vendo a fita inteira, a palavra: *"USB e BT é muito bom"*.
#:
#: **O QUE A I9 MEDIU CONTINUA MEDIDO** — quatro dialetos na mesma janela é
#: defeito, e um dono só é a cura. O que caiu foi a ESCOLHA da palavra: o
#: argumento de 25/08 era que "USB"/"BT" não são palavras de quem quer jogar.
#: A dona da tela discordou olhando para ela, e é a única medição que decide
#: isto. O dono segue sendo esta tabela.
#:
#: **E A DIVERGÊNCIA COM O DESENHO FECHOU DE GRAÇA:** a mesa do mockup
#: (`interface/monta.MESA`) sempre disse `USB`/`BT`, e o produto dizia
#: `cabo`/`rádio`. Eram duas telas com duas línguas, e a `A-PALAVRA-MESA-SAI-01`
#: existia para escolher uma. Ela escolheu.
#:
#: `cabo`/`rádio` continua sendo a língua do MAPA DE CANAIS
#: (`docs/data/mapa-controles.csv`), que é DADO e não tela.
_PALAVRA_DO_TRANSPORTE: Final[dict[str, str]] = {
    "usb": "USB",
    "cabo": "USB",
    "bt": "BT",
    "bluetooth": "BT",
    "radio": "BT",
    "rádio": "BT",
}

#: O que se diz quando o daemon não disse por onde o controle fala. "?" era o
#: que a aba mostrava, e "?" não é resposta — é a tela encolhendo os ombros.
PALAVRA_DE_TRANSPORTE_DESCONHECIDO: Final[str] = "não sei por onde"


def palavra_do_transporte(transporte: object) -> str:
    """O transporte na língua do mapa de canais — função pura (I9).

    Valor que o mapa não conhece volta CRU, e não vira "não sei": um transporte
    novo (um daemon mais recente) tem de aparecer na tela para alguém o ver, em
    vez de ser escondido atrás de uma frase genérica. Só a AUSÊNCIA de valor
    cai na frase de "não sei".
    """
    if transporte is None or transporte == "":
        return PALAVRA_DE_TRANSPORTE_DESCONHECIDO
    bruto = str(transporte).strip()
    return _PALAVRA_DO_TRANSPORTE.get(bruto.lower(), bruto)


#: O aviso do card quando o Hefesto NÃO conseguiu ficar com o controle só para
#: si. Duas metades: a linha, que fica à vista, e o porquê, que só aparece no
#: hover — o mesmo desenho da fita apagada do cabeçalho, e pela mesma razão:
#: a fileira tem até quatro cards, e o aviso mora DENTRO de um deles.
#:
#: I9 (25/08/2026), a metade que estava bloqueada. Até hoje a linha dizia
#: *"Grab falhou — input pode dobrar no jogo"*: `grab` é o nome da chamada de
#: sistema que falhou (`EVIOCGRAB`), e `input` é o que ela chama de botão. Numa
#: tela para quem quer jogar, isso conta o que aconteceu com o KERNEL e cala o
#: que aconteceu com ELA.
#:
#: A frase só pôde nascer agora porque dependia de duas medições, e as duas
#: existem:
#:
#: 1. **o que o jogo continua vendo** — `ESCONDE-SÓ-O-HIDRAW-01`, MEDIDO nesta
#:    bancada em 25/08/2026: o `hide` do broker age em UMA superfície
#:    (`/dev/hidraw*`) e o mesmo controle mora em TRÊS; `event*` e `js*` seguem
#:    alcançáveis. O `EVIOCGRAB` é o que impede o físico de PRODUZIR entrada
#:    nessas duas — logo, com ele recusado, quem enumerar `/dev/input` acha o
#:    controle dobrado. A duplicação não é hipótese: é o que sobra;
#: 2. **o que fazer** — `GRAB-DOBRADO-01`, MEDIDO em 15/08/2026: as quatro
#:    recusas do journal (13, 14 e 15/08) trazem **Errno 16**, que só existe
#:    quando OUTRO leitor já tem o dispositivo — quem, não está provado, e por
#:    isso a frase não acusa ninguém. O daemon retoma sozinho a cada
#:    `GRAB_RECONCILE_SEC` = 2 s (`daemon/lifecycle.py:90`), e o que curou na
#:    medição daquele dia foi reiniciar o Hefesto.
#:
#: PROVISÓRIO — decisão dela (o texto exato é palavra dela, PROVA-DE-TELA-01).
#: CLASSE DE TELA: ESTRUTURAL — frase reescrita, e um hover onde não havia.
AVISO_DE_GRAB_LINHA: Final[str] = "O jogo pode receber cada botão duas vezes"

#: O porquê, no hover. Diz o que é, o que causa e o que fazer — nessa ordem, e
#: sem nomear culpado que a medição não nomeou.
AVISO_DE_GRAB_PORQUE: Final[str] = (
    "Outro programa pegou este controle antes e não solta, então o Hefesto não "
    "conseguiu ficar com ele só para si. Enquanto isso durar, o jogo pode "
    "enxergar o controle físico E o do Hefesto ao mesmo tempo. O Hefesto tenta "
    "de novo sozinho a cada 2 segundos; se o aviso não sair, feche os outros "
    "programas que usam controle e ligue o Hefesto de novo."
)


def aviso_de_grab(
    grab_state: object, *, is_primary: bool, gamepad_on: bool
) -> tuple[str, str] | None:
    """A linha e o porquê do aviso de duplicação — função pura (I9).

    Devolve ``(linha, porquê)`` ou ``None`` quando não há o que avisar. A
    CONDIÇÃO mora aqui junto do texto de propósito: ela é a parte que já estava
    certa (`is_primary and gamepad_on and grab_state == "failed"`) e tirá-la do
    meio do montador de widgets é o que torna a frase testável sem GTK.

    Só ``"failed"`` acende. ``"pending"`` é o estado de quem ainda não abriu o
    dispositivo — acender ali seria alarme na partida inteira de quem acabou de
    ligar o controle. E o aviso é do PRIMÁRIO com o gamepad de pé: sem gamepad
    do Hefesto no caminho não há segundo dispositivo para dobrar com o físico.
    """
    if not is_primary or not gamepad_on:
        return None
    if grab_state != "failed":
        return None
    return AVISO_DE_GRAB_LINHA, AVISO_DE_GRAB_PORQUE


def _format_controller_subtitle(
    transport: object, *, is_primary: bool, battery_pct: object
) -> str:
    """Linha secundária do card de controle (função pura — testável sem GTK).

    FEAT-STATE-PER-CONTROLLER-01: acrescenta a bateria ("· 87%") quando o
    daemon a reportou para ESTE controle; None/ausente fica de fora (nada de
    "0%" falso em controle recém-plugado). `bool` é rejeitado (subclasse de
    int) por blindagem contra payload malformado.
    """
    parts = [palavra_do_transporte(transport)]
    if is_primary:
        parts.append("primário")
    if isinstance(battery_pct, int) and not isinstance(battery_pct, bool):
        parts.append(f"{battery_pct}%")
    return "  ·  ".join(parts)


def _format_external_title(entry: dict[str, Any]) -> str:
    """Título do card de um externo — "Controle 3 — 8BitDo" (I5, 25/08/2026).

    O número é o SLOT GLOBAL de co-op, que é o mesmo que o Hefesto escreve no
    LED de player do próprio controle: sem ele, a GUI e o aparelho diriam
    números diferentes sobre a mesma coisa. A marca vem de
    ``external_controllers.brand_of``, que é a dona da palavra — copiar o nome
    para cá criaria um segundo dono e faria esta aba dizer "Pro Controller"
    sobre um 8BitDo no dia em que a outra aprendesse a desmentir o VID.

    ``None`` de slot vira "—" (NUMA-05: nulo honesto vale mais que número
    errado), pela função da casa que já decide isso.
    """
    from hefesto_dualsense4unix.app.actions.external_controllers import (
        brand_of,
        slot_label,
        slot_of,
    )

    slot = slot_of(entry, 0, 0)
    marca = brand_of(entry)
    return f"Controle {slot_label(slot)} — {marca}"


def _format_external_subtitle(entry: dict[str, Any]) -> str:
    """Linha secundária do card de um externo, no MESMO formato do adotado.

    Mesma pontuação e mesmo vocabulário de transporte do card do DualSense — é
    o mesmo frame, e dois dialetos lado a lado é o defeito de forma que a I9
    fecha. A segunda metade diz o que o Hefesto NÃO faz com este aparelho, que
    é a informação que a pessoa procura ao ver um controle que não acende.

    PROVISÓRIO — decisão dela.
    """
    bus = entry.get("bus")
    return "  ·  ".join([palavra_do_transporte(bus), "o Hefesto só vê"])


def externos_na_mesa(
    state: dict[str, Any] | None, cache: Sequence[dict[str, Any]] = ()
) -> list[dict[str, Any]]:
    """Os controles que o Hefesto VÊ e não adota — I5 (25/08/2026).

    Duas fontes, nesta ordem, e a primeira é a que a foto usa:

    1. ``state_full["external"]``, quando o payload o trouxer. **Medido por
       leitura de código em 25/08/2026: o `daemon.state_full` de HOJE não
       publica essa chave** — ela existe só na resposta de ``controller.list
       {"external": true}``. Isto resolve a hipótese 3 do §2.5 da sprint ("o
       daemon publica `external` quando há um externo na mesa?"): **não
       publica**, e o `external=null` medido na bancada não distinguia as duas
       coisas porque a chave nunca existiu ali. O ramo fica porque é por ele
       que o dublê da foto alimenta a aba, e porque um daemon mais novo que
       passe a publicá-la é atendido sem uma linha a mais;
    2. o inventário que a própria aba pediu ao daemon no tique lento
       (``_maybe_fetch_externos``), que é como a aba Configurações e a aba
       Status já fazem — a enumeração de evdev mais a sonda de holders custa
       10-40 ms e um subprocess, e não pode entrar no caminho quente.

    Lista vazia é "não há" **ou** "ainda não perguntei", e quem chama trata as
    duas do mesmo jeito: não desenha card nenhum. A diferença só importaria
    para acusar ausência, e esta aba não acusa.
    """
    if isinstance(state, dict):
        do_payload = state.get("external")
        if isinstance(do_payload, list):
            return [e for e in do_payload if isinstance(e, dict)]
    return [e for e in (cache or ()) if isinstance(e, dict)]


def _format_players_hint(
    controllers: list[dict[str, Any]],
    externos: Sequence[dict[str, Any]] = (),
) -> str:
    """Frase que substituiu o checkbox de co-op (LEIGO-01) — função pura.

    Só fala quando há o que dizer: com um controle só não existe pergunta a
    responder. E só afirma "N jogadores" quando o daemon de fato numerou N
    jogadores distintos (campo `player`) — enquanto o segundo jogador não subiu,
    o jogo ainda vê um gamepad só e a frase seria mentira.

    I5 (25/08/2026) — A CONTA PASSOU A CONTAR QUEM ESTÁ NA MESA
    ------------------------------------------------------------

    A Início não lia ``external`` e não desenhava um único controle externo
    (§2.2g da sprint). Com dois DualSense e um 8BitDo na mesa, esta aba dizia
    "2 controles = 2 jogadores" enquanto a aba Configurações mostrava TRÊS
    cards. Era a pergunta dela — *"o produto funciona com 4 controles ao mesmo
    tempo?"* — respondida com **não, a primeira tela nem os enxerga**.

    A frase distingue os dois grupos, e a distinção NÃO é cosmética: o §6 desta
    sprint proíbe somar o externo na conta de jogadores sem qualificar,
    porque ``plataforma.vpad@sn30`` está em ``existe: desconhecido`` no mapa de
    canais. O que se afirma é o que se mediu — quantos estão na mesa, e quais
    o Hefesto adotou.

    PROVISÓRIO — decisão dela: o texto exato é palavra dela (PROVA-DE-TELA-01).
    """
    validos = [e for e in externos if isinstance(e, dict)]
    players = {
        c.get("player")
        for c in controllers
        if isinstance(c.get("player"), int) and not isinstance(c.get("player"), bool)
    }
    if validos:
        total = len(controllers) + len(validos)
        if total < 2:
            return ""
        quantos_veem = (
            f"{len(validos)} que ele só vê"
            if len(validos) > 1
            else "1 que ele só vê"
        )
        pelo_hefesto = (
            f"{len(controllers)} pelo Hefesto ({len(players)} jogadores)"
            if len(players) >= 2
            else f"{len(controllers)} pelo Hefesto"
        )
        return f"{total} controles ligados: {pelo_hefesto} e {quantos_veem}"
    if len(controllers) < 2:
        return ""
    if len(players) < 2:
        return ""
    return f"{len(controllers)} controles = {len(players)} jogadores"


# LÁPIDE — COOP-SEM-INTERRUPTOR-01 (06/08/2026). Aqui moravam o rótulo
# (`COOP_PREP_LABEL_BASE`), as três frases (`COOP_PREP_HINT_*`) e as duas
# funções puras (`coop_prep_label`/`coop_prep_hint`) do botão "Preparar co-op"
# da AUTO-01.2. Todas descreviam a mesma pergunta — *"o que acontece se eu
# clicar agora?"* — e a pergunta deixou de existir: cada controle conectado já
# é um jogador, sempre. Quem conta os jogadores hoje é `_format_players_hint`,
# acima, e a contagem vem do `daemon.state_full` (campo `player` por controle,
# resolvido por `subsystems/coop.resolve_player_numbers`) — nunca de um cache
# de outra aba.


def _format_controller_title(entry: dict[str, Any]) -> str:
    """Título do card: "Controle 2 — P3" (função pura).

    Recebe a ENTRY inteira, não o número já resolvido: o defeito que isto
    corrige não estava na formatação e sim em quem chamava — o call site
    passava a posição no loop (`idx + 1`), e com um controle só a aba Início
    dizia "Controle 1" enquanto o cabeçalho dizia "Sony 3" sobre esse mesmo
    controle. Com a entry aqui dentro, a origem do número entra no contrato da
    função e o teste cobre os dois.

    LEIGO-01b: o número do JOGADOR vem do daemon e pode divergir do número do
    controle (índices são reusados quando alguém sai e outro entra). Sem número
    de jogador (modo desktop/nativo, jogador ainda subindo) o card só se
    identifica, em vez de inventar um "P" que o jogo não confirma.
    """
    name = f"Controle {numero_do_controle(entry)}"
    player = entry.get("player")
    if isinstance(player, int) and not isinstance(player, bool):
        return f"{name} — P{player}"
    return name


# --- PERFIL-SALVA-TUDO-01/E3: o gesto de MODO chega ao RASCUNHO --------------
#
# A queixa dela, 29/07: *"temos o perfil do jogo tipo ficticio03, aí em todas as
# abas fiz alterações e salvei o perfil, aí essas configs de outras abas não
# ficam salvas"*. A onda 2 construiu o lugar de guardar
# (`DraftConfig.with_mode`/`with_suppress`) e deixou escrito que não havia UM
# escritor: `grep -c 'self\.draft'` valia 0 nas abas Início e Emulação. Modo,
# máscara, co-op e "modo jogo" iam só para o estado VIVO do daemon, e o
# "Salvar Perfil" gravava `mode: null` em cima do trabalho dela
# (`ficticio03_2.json`, medido no disco dela).
#
# A LINHA QUE NÃO PODE SER CRUZADA (HARM-05, e é a razão pela qual a onda 2
# parou aqui de propósito): REGISTRAR não é APLICAR. Quem aplica o modo ao vivo
# é `mode_transition.apply_mode` (e a supressão, `daemon.emulation.suppress`),
# pelo gesto dela e só por ele. O miolo (`_coop_do_rascunho`, `rascunho_com_modo`)
# é função PURA — não toca IPC nem widget — e o único ponto de escrita
# (`registrar_modo_no_rascunho`) não faz nada além de trocar o rascunho da janela:
# eles só anotam o que JÁ está de pé, para o "Salvar Perfil" do rodapé persistir.
# Se um escritor destes disparar aplicação, um toque num gatilho (que também mexe
# no rascunho) passa a poder recriar o vpad ou suspender a emulação no meio da
# partida — exatamente o estrago que o HARM-05 documenta na seção `mouse` do
# "Aplicar". O portão que tranca isso é
# `tests/unit/test_perfil_salva_tudo_registrar_nao_e_aplicar.py`, por AST, para
# valer também onde não há GTK.
#
# Por que aqui, e não na aba Emulação: a Início é a dona do MODO desde o HARM-01
# (`mode_transition`); a Emulação importa daqui em vez de ter cópia própria.


def _coop_do_rascunho(draft: DraftConfig | None) -> bool | None:
    """O ``coop`` que o perfil de origem já dizia, ou ``None`` se ele não diz.

    Sem isto, registrar o modo por causa de uma troca de MÁSCARA carimbaria o
    default do esquema (``coop=True``) num perfil que dizia ``coop: false`` — a
    aba não tem seletor de co-op, então ela nunca pediu essa mudança. É a mesma
    disciplina do passthrough de ``controllers`` no ``to_profile``: o que a
    janela não edita, ela não reescreve.
    """
    if draft is None:
        return None
    origem = draft.source_mode
    if origem is None:
        return None
    valor = (
        origem.get("coop")
        if isinstance(origem, dict)
        else getattr(origem, "coop", None)
    )
    return bool(valor) if isinstance(valor, bool) else None


def rascunho_com_modo(
    draft: DraftConfig | None,
    *,
    kind: str,
    flavor: object = None,
) -> DraftConfig | None:
    """Rascunho com o MODO dela registrado. Pura: NÃO aplica nada (E3).

    ``kind`` é um dos ``mode_transition.MODES`` — os mesmos três ids dos botões
    da Início, que por construção já são o vocabulário de
    ``ProfileModeConfig.kind``. Id desconhecido devolve o rascunho INTACTO em vez
    de levantar: um modo novo tem de passar por `plan_mode_transition` (que
    levanta) antes de existir aqui, e registrar lixo no rascunho seria pior que
    não registrar.

    ``flavor`` só vale no modo gamepad e atravessa `normalizar_gamepad_flavor`
    (MODO-01): máscara desconhecida vira ``None``, que no applier significa
    "mantém a atual" — nunca recriar o vpad por causa de um id que ninguém
    O ``coop`` do perfil de origem é SEMPRE preservado (`_coop_do_rascunho`) —
    a janela nunca o edita. COOP-SEM-INTERRUPTOR-01 (06/08/2026): havia aqui um
    parâmetro ``coop`` para o único gesto que o escrevia na mão, o botão
    "Preparar co-op". O botão saiu (o co-op deixou de ser opção) e o parâmetro
    foi junto: um argumento que ninguém mais passa é a mesma dívida que esta
    casa persegue — código que ficou depois de o motivo morrer.
    """
    if draft is None or kind not in MODES:
        return draft
    from hefesto_dualsense4unix.profiles.schema import (
        ProfileModeConfig,
        normalizar_gamepad_flavor,
    )

    secao: dict[str, Any] = {"kind": kind}
    if kind == MODE_GAMEPAD:
        secao["gamepad_flavor"] = normalizar_gamepad_flavor(flavor)
    efetivo = _coop_do_rascunho(draft)
    if efetivo is not None:
        secao["coop"] = efetivo
    return draft.with_mode(ProfileModeConfig.model_validate(secao))


def reconciliar_pendente(janela: Any) -> dict[str, str]:
    """A escolha dela MENOS o que o daemon já alcançou. Devolve o que sobra.

    AGORA-E-DEPOIS-01 (08/08/2026). Uma pendência só existe enquanto DIVERGE do
    vigente: se o daemon chegou ao que ela escolheu — por esta janela, pela CLI,
    pelo applet ou por uma troca de perfil —, não há mais nada a aplicar, e
    manter a linha "vai mudar para:" na tela seria a janela prometendo uma
    mudança que já aconteceu.

    Roda no `_render_home` (a cada tique) e no clique, com a MESMA regra nos
    dois lugares porque é a MESMA pergunta. Escreve em ``_escolha_pendente`` de
    propósito: a limpeza tem de sobreviver ao retorno, senão a próxima leitura
    ressuscita o que este tique acabou de dar por resolvido.

    Função de MÓDULO pelas duas razões já pagas por esta base em
    `registrar_modo_no_rascunho`: o rodapé precisa do MESMO reconciliador que a
    Início (um método em cada mixin seriam dois donos, sombreados em silêncio
    pela MRO da `HefestoApp`), e chamada entre mixins quebra dublê PARCIAL de
    teste — o `_HomeStub` copia handlers avulsos, sem o resto da classe.
    """
    pendente = dict(getattr(janela, "_escolha_pendente", None) or {})
    if "modo" in pendente and pendente["modo"] == getattr(
        janela, "_modo_vigente_do_daemon", None
    ):
        pendente.pop("modo")
    # O TERCEIRO CAMPO — MODO-DE-CONEXAO-01, 13/09/2026. O chip de modo da aba
    # Jogar pede um CAMINHO (`"dualsense"` · `"xbox"`), e ele se compara com o
    # caminho vivo que o daemon publica — nunca com a máscara. Comparado com a
    # máscara, o chip «Xbox» com o cartão em DualSense deixava na linha um
    # «Vai mudar para: Xbox» que não sumia nunca.
    if "caminho" in pendente and pendente["caminho"] == getattr(
        janela, "_caminho_vigente_do_daemon", None
    ):
        pendente.pop("caminho")
    if "mascara" in pendente and pendente["mascara"] == getattr(
        janela, "_mascara_vigente_do_daemon", None
    ):
        pendente.pop("mascara")
    janela._escolha_pendente = pendente or None
    return pendente


def render_pendente(janela: Any, *, visivel: bool = True) -> None:
    """Escreve (ou apaga) a linha do que ela escolheu e ainda não aplicou.

    ``visivel=False`` esconde a linha SEM tocar na escolha — é o que o ramo
    offline usa: sem daemon não há como aplicar, mas o que ela decidiu não pode
    evaporar por causa de um engasgo de IPC.

    Sem o rótulo montado (dublê de teste, aba nunca instalada) reconcilia
    assim mesmo e volta: o estado da escolha é verdade do modelo, não do widget.
    """
    pendente = reconciliar_pendente(janela)
    label = getattr(janela, "_home_pendente_label", None)
    if label is None:
        return
    texto = texto_do_pendente(
        modo=_mode_label(pendente["modo"]) if "modo" in pendente else None,
        mascara=(
            _flavor_label(pendente["mascara"]) if "mascara" in pendente else None
        ),
    )
    if texto:
        label.set_text(texto)
    label.set_visible(visivel and bool(texto))


def marcar_escolha(janela: Any, campo: str, valor: str) -> None:
    """Grava a escolha dela — e **não aplica nada**.

    AGORA-E-DEPOIS-01. Este é o passo 2 do plano, e a coisa que ela NÃO faz é a
    entrega: nenhum IPC sai daqui. Quem aplica é o "Aplicar" do rodapé, que é
    onde a mudança sai — e é lá que o diálogo de relançamento pergunta UMA vez,
    em vez de a cada clique de seletor.
    """
    pendente = dict(getattr(janela, "_escolha_pendente", None) or {})
    pendente[campo] = valor
    janela._escolha_pendente = pendente
    render_pendente(janela)
    # Depois da reconciliação: se ela voltou ao que já está valendo, a pendência
    # se desfez sozinha e o rodapé tem de dizer ISSO.
    ficou = bool(getattr(janela, "_escolha_pendente", None))
    toast = getattr(janela, "_status_toast", None)
    if callable(toast):
        toast("home", TOAST_ESCOLHA_ANOTADA if ficou else TOAST_ESCOLHA_DESFEITA)


def registrar_modo_no_rascunho(
    janela: Any, kind: str, flavor: object = None
) -> None:
    """Anota na janela o modo que ela acabou de aplicar. Único ponto de escrita.

    Função de MÓDULO, e não método de mixin, por duas medições desta base:

    1. as duas abas precisam do MESMO escritor, e um método em cada mixin seria
       dois donos — com os dois mixins na MESMA classe (`HefestoApp`), nomes
       iguais se sombreariam pela MRO em silêncio;
    2. chamada entre mixins quebra dublê PARCIAL de teste: a onda 2 pagou esse
       preço e o `_HomeStub` de `test_auto01_um_clique_em_vez_de_dez` copia
       handlers avulsos da Início, sem o resto da classe. Uma função não depende
       da montagem do dublê.

    ``getattr`` no rascunho pelo mesmo motivo dos outros escritores
    (`mouse_actions`, `triggers_actions`): janela sem `draft` (dublê, bootstrap
    ainda em voo) não pode virar `AttributeError` dentro do callback do IPC.
    """
    draft = getattr(janela, "draft", None)
    if draft is None:
        return
    novo = rascunho_com_modo(draft, kind=kind, flavor=flavor)
    if novo is not None:
        janela.draft = novo


def lembrar_mascara_recusada(janela: Any, mascara: object) -> None:
    """Guarda a máscara que ela pediu e o daemon NÃO entregou. Escritor único.

    INÍCIO NÃO MENTE-01 / I2 (25/08/2026). O campo ``_home_flavor_pedido``
    existe desde a PONTE-NA-TELA-01 e é a ÚNICA memória de um pedido que o
    daemon recusou — e, medido no §2.2c da sprint, **ninguém o escrevia com
    valor**: em ``src/`` havia só o nascimento (``= None``) e a limpeza
    (``= None``), e os únicos escritores de verdade eram quatro linhas de
    teste.

    O preço na tela era exato: o ``_render_home`` reescreve o seletor com o
    valor do daemon a cada 2 s, então a escolha recusada dela sumia da tela em
    dois segundos, sem uma palavra — e a linha de divergência, que é quem a
    contaria, não tinha o que ler.

    Função de MÓDULO, e não método de mixin, pelas três razões já pagas por
    esta base em ``registrar_modo_no_rascunho`` e
    ``recolher_escolha_pendente_no_rascunho``: dois mixins da mesma classe se
    sombreariam pela MRO; chamada entre mixins quebra dublê PARCIAL de teste; e
    quem chama é o RODAPÉ, que não é a aba dona do campo — se ele o escrevesse
    por conta própria seria o segundo escritor.

    Só grava máscara de verdade: ``None``, ``""`` ou não-texto não viram
    pedido. Um pedido vazio acenderia a divergência contra nada.
    """
    if not isinstance(mascara, str) or not mascara:
        return
    janela._home_flavor_pedido = mascara
    logger.info("home_lembrou_mascara_recusada", mascara=mascara)


def recolher_escolha_pendente_no_rascunho(janela: Any) -> dict[str, str] | None:
    """Leva ao rascunho o que ela marcou na Início e ainda não aplicou.

    A-INICIO-TAMBEM-SALVA-01 (10/08/2026), pedido dela, literal:

        *"eu ir de uma aba pra outra depois de alterar todas as anteriores mas
        eu clicar em salvar somente na última. ele vai salvar na última aba
        todas as informações passadas."*

    MEDIDO na bancada em 10/08: com UM "Salvar Perfil" no fim, sete das oito
    abas chegavam ao arquivo. Falhava só a Início. A razão é a AGORA-E-DEPOIS-01
    (08/08): clicar no seletor de modo deixou de aplicar e passou a só MARCAR a
    escolha em ``_escolha_pendente``, e o único caminho de lá até o rascunho era
    o callback de sucesso do botão VERDE
    (``footer_actions._aplicar_escolha_pendente``). Quem salvasse sem o verde
    gravava ``mode: null`` em cima do que acabara de escolher — a queixa do
    ``ficticio03_2.json``, pela última porta que ainda estava aberta.

    **REGISTRAR NÃO É APLICAR** (HARM-05), e aqui a linha é mais fina do que de
    costume, então fica escrita: daqui não sai IPC nenhum. Este recolhimento
    prepara o que vai para o DISCO; quem muda a máquina continua sendo o verde,
    e só ele. Pela mesma razão a pendência **não é limpa**: ela descreve o que o
    daemon ainda não alcançou, e depois de um Salvar isso continua verdadeiro.

    O DEGRAU DE TRÁS do ``kind`` é a MESMA expressão do "Aplicar"
    (``footer_actions._aplicar_escolha_pendente``): a escolha dela, ou o vigente
    do daemon quando ela mexeu só na máscara. Duas leituras do mesmo fato não
    podem discordar. E **sem nenhum dos dois não se escreve nada**: o esquema não
    aceita máscara sem ``kind`` (``profiles/schema.ProfileModeConfig``), mas
    carimbar um default nosso aqui criaria um SEGUNDO dono do valor — o defeito
    que a AUTO-01.3 enterrou. Falha para o lado de não inventar.

    Função de MÓDULO e delegando ao escritor único pelas duas razões já pagas
    por esta base (ver ``registrar_modo_no_rascunho``): dois mixins na mesma
    classe se sombreariam pela MRO, e chamada entre mixins quebra dublê PARCIAL
    de teste. Aqui vale uma terceira: quem chama é o RODAPÉ, que não é a aba
    dona do modo — se ele escrevesse o rascunho por conta própria seria o
    segundo escritor que o portão de AST existe para impedir.

    Devolve o que FOI registrado — ``{"modo": ...}`` mais ``"mascara"`` quando
    há —, ou ``None`` quando não havia nada a recolher. O rodapé usa isso para
    o toast dizer a verdade sobre o que acabou de acontecer; e o que se devolve
    é lido **de volta do rascunho**, nunca do que se pediu, porque só o rascunho
    sabe o que sobreviveu à normalização (máscara fora do modo gamepad, por
    exemplo, é descartada por ``rascunho_com_modo``).
    """
    pendente = dict(getattr(janela, "_escolha_pendente", None) or {})
    if not pendente:
        return None
    kind = pendente.get("modo") or getattr(janela, "_modo_vigente_do_daemon", None)
    if not kind:
        logger.info("salvar_recolhe_pendencia_sem_modo_conhecido")
        return None
    flavor = pendente.get("mascara") or getattr(
        janela, "_mascara_vigente_do_daemon", None
    )
    antes = getattr(janela, "draft", None)
    registrar_modo_no_rascunho(janela, kind, flavor)
    depois = getattr(janela, "draft", None)
    if depois is antes:
        # Rascunho ausente (dublê, bootstrap ainda em voo) ou ``kind`` que o
        # `rascunho_com_modo` não conhece: nada foi escrito, nada a anunciar.
        return None
    secao = getattr(depois, "source_mode", None)
    registrado: dict[str, str] = {"modo": str(getattr(secao, "kind", "") or "")}
    sabor = getattr(secao, "gamepad_flavor", None)
    if sabor:
        registrado["mascara"] = str(sabor)
    logger.info("salvar_recolheu_pendencia", **registrado)
    return registrado


class HomeActionsMixin(WidgetAccessMixin):
    """Mixin da aba Início (página 0 do notebook)."""

    #: O-DESLIGADO-DE-ONTEM-01: última leitura do opt-out de gamepad no disco.
    #: Ele é um arquivo-flag (`gamepad_disabled.flag`) e muda por GESTO dela, o
    #: que é raro; o `_render_home` roda junto do estado, a cada tique. Ler o
    #: disco ali dentro seria um `stat()` por repintura para responder uma
    #: pergunta que muda uma vez por sessão — o poller cego que esta casa já
    #: pagou uma vez (104 % de um núcleo). Quem atualiza é o tique lento.
    _home_opt_out_cache: bool = False

    def install_home_tab(self) -> None:
        """Monta o conteúdo dinâmico da aba Início. Idempotente."""
        from gi.repository import GLib, Gtk

        box = self._get("tab_home_box")
        if box is None or getattr(self, "_home_installed", False):
            return
        self._home_installed = True
        self._home_guard = False
        self._home_inflight = False
        # AGORA-E-DEPOIS-01 (08/08/2026): o que ELA escolheu e ainda não
        # aplicou. `None` = nada pendente, e a caixa espelha o vigente do
        # daemon, exatamente como sempre fez. Chaves possíveis: "modo" e
        # "mascara" — os dois campos cujo efeito só chega ao jogo na ABERTURA.
        #
        # Isto NÃO revoga a AUTO-01.3 ("o dono da máscara é o DAEMON, a GUI só
        # ECOA"): não há dois donos do MESMO valor. Há o valor VIGENTE (do
        # daemon, que a caixa continua ecoando quando não há pendência) e o
        # valor ESCOLHIDO (dela, que mora aqui até o "Aplicar" do rodapé).
        #
        # A declaração de tipo mora em `base.WidgetAccessMixin` (o rodapé também
        # toca este campo, e dois mixins da mesma classe não podem declará-lo
        # cada um do seu jeito); aqui é só a partida de cada sessão da aba.
        self._escolha_pendente = None
        # O vigente do daemon, guardado no mesmo tique do `_render_home` —
        # é contra ele que uma escolha se cancela sozinha (escolher o que já
        # está valendo não é pendência nenhuma). O do modo mora em
        # `_modo_vigente_do_daemon`, que a aba Perfis já usava.
        self._mascara_vigente_do_daemon: str | None = None
        # AVISO-VIVO-01: quando a chamada em voo saiu (relógio monotônico) —
        # é o que dá prazo de validade ao latch acima.
        self._home_inflight_since = 0.0
        # AVISO-VIVO-01: última frase de ESTADO que o rodapé recebeu desta aba.
        # `None` = ainda não escrevemos nenhuma (não há afirmação nossa a
        # desfazer); `""` = escrevemos e depois limpamos.
        self._home_lock_toast: str | None = None
        # I5 (25/08/2026): o inventário de externos e o teto do pedido.
        self._home_externos = []
        self._home_externos_ts = 0.0
        self._home_externos_inflight = False

        # --- Banner: degradação do vpad (UX-03) -----------------------------
        # Rótulo simples e sempre inline no topo da aba — nada de popup nem
        # popover (cosmic-epoch#2497 fecha qualquer popup no COSMIC). Invisível
        # por padrão; o `_render_home` liga/desliga a partir do
        # `gamepad_emulation.backend` do state_full (`vpad_degradation_text`).
        vpad_banner = Gtk.Label(label="")
        vpad_banner.set_xalign(0.0)
        vpad_banner.set_line_wrap(True)
        vpad_banner.get_style_context().add_class(
            "hefesto-dualsense4unix-status-warn"
        )
        vpad_banner.set_no_show_all(True)
        vpad_banner.set_visible(False)
        self._home_vpad_banner = vpad_banner
        box.pack_start(vpad_banner, False, False, 0)

        # --- Banner: a emulação está desligada por escolha ANTERIOR ---------
        # O-DESLIGADO-DE-ONTEM-01 (10/08/2026). Mesmo desenho dos dois vizinhos.
        # Ele existe porque o estado mais confuso deste produto não é o
        # quebrado — é o inerte por decisão antiga: nada falha, nada avisa, e o
        # giroscópio simplesmente não chega ao jogo. Ver
        # `aviso_de_opt_out_antigo`.
        opt_out_banner = Gtk.Label(label="")
        opt_out_banner.set_xalign(0.0)
        opt_out_banner.set_line_wrap(True)
        opt_out_banner.set_max_width_chars(96)
        opt_out_banner.get_style_context().add_class(
            "hefesto-dualsense4unix-status-warn"
        )
        opt_out_banner.set_no_show_all(True)
        opt_out_banner.set_visible(False)
        self._home_opt_out_banner = opt_out_banner
        box.pack_start(opt_out_banner, False, False, 0)

        # --- Banner: jogo aberto SEM o wrapper (GUI-05 item 3) --------------
        # Mesmo desenho do banner do vpad: label inline, invisível por padrão;
        # o `_render_home` liga/desliga a partir do
        # `gamepad_emulation.wrapper_used` do state_full (`wrapper_banner_text`).
        wrapper_banner = Gtk.Label(label="")
        wrapper_banner.set_xalign(0.0)
        wrapper_banner.set_line_wrap(True)
        wrapper_banner.get_style_context().add_class(
            "hefesto-dualsense4unix-status-warn"
        )
        wrapper_banner.set_no_show_all(True)
        wrapper_banner.set_visible(False)
        self._home_wrapper_banner = wrapper_banner
        box.pack_start(wrapper_banner, False, False, 0)

        # LÁPIDE — COOP-SEM-INTERRUPTOR-01 (06/08/2026): aqui morava a fiação do
        # "Preparar co-op" (o único widget que vinha do Glade nesta aba, e que
        # este trecho re-posicionava abaixo dos banners). Ver a lápide do
        # `main.glade`: preparar o co-op deixou de ser gesto porque o co-op
        # deixou de ser opção. Com isto a aba Início passa a ser 100% código.

        # --- Frame: modo do sistema ---------------------------------------
        from hefesto_dualsense4unix.app.widgets.segmented_selector import (
            SegmentedSelector,
        )

        # AGORA-E-DEPOIS-01 (08/08/2026): a caixa se chamava "O que o controle
        # faz agora" — e era MENTIRA, no defeito 8 da OITO-DEFEITOS-01. Nada do
        # que está aqui dentro vale agora: o jogo lê a configuração UMA VEZ, na
        # abertura (`assets/hefesto-launch.sh:320`, `exec env "$@"`), então modo
        # e máscara só o alcançam quando ele abre. Cor, brilho, gatilho,
        # vibração e microfone — esses sim mudam na hora — moram em outras abas.
        #
        # O nome sai do desenho que ela aprovou em 08/08, e deriva do produto:
        # ela recusa vocabulário novo que não venha do que já existe.
        frame_mode = Gtk.Frame(label="Quando o jogo abrir")
        mode_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        mode_box.set_margin_top(10)
        mode_box.set_margin_bottom(10)
        mode_box.set_margin_start(12)
        mode_box.set_margin_end(12)

        # O rótulo do CAMPO desceu do frame para cá, e isso não é cosmética: a
        # frase "O que o controle faz agora" é o nome do seletor em três páginas
        # da documentação (`docs/usage/modos.md`, `interface.md`, `quickstart.md`)
        # e no texto do diálogo de relançamento (`relancar.frase_da_mudanca`).
        # Perdê-la deixaria as quatro órfãs; aqui ela continua nomeando
        # exatamente o que sempre nomeou — o seletor logo abaixo.
        modo_label = Gtk.Label(label="O que o controle faz agora:")
        modo_label.set_xalign(0.0)
        mode_box.pack_start(modo_label, False, False, 0)

        # wrap=True: FlowBox — lado a lado em janela larga, empilha na estreita
        # (sem estourar o frame sob tiling do COSMIC).
        selector = SegmentedSelector(wrap=True)
        selector.set_items(_MODE_ITEMS)
        selector.connect("changed", self._on_home_mode_changed)
        self._home_mode_selector = selector
        mode_box.pack_start(selector, False, False, 0)

        desc = Gtk.Label(label="")
        desc.set_xalign(0.0)
        desc.set_line_wrap(True)
        desc.get_style_context().add_class("dim-label")
        self._home_mode_desc = desc
        mode_box.pack_start(desc, False, False, 0)

        # MODO-QUE-NAO-CONTROLA-01 (09/08/2026): logo ABAIXO da descrição do
        # modo, porque é a continuação dela — a descrição promete "o controle
        # vira mouse/teclado do computador" e esta linha diz quando essa
        # promessa não está de pé. Mesmo desenho dos banners de vpad/wrapper
        # (label inline, `no_show_all` para o `show_all()` do build não desfazer
        # o que o `_render_home` mandou), e a mesma classe de aviso da linha do
        # pendente: é ressalva, não erro — o modo entrou.
        desktop_aviso = Gtk.Label(label="")
        desktop_aviso.set_xalign(0.0)
        desktop_aviso.set_line_wrap(True)
        desktop_aviso.set_max_width_chars(100)
        desktop_aviso.get_style_context().add_class(
            "hefesto-dualsense4unix-status-warn"
        )
        desktop_aviso.set_no_show_all(True)
        desktop_aviso.set_visible(False)
        self._home_desktop_aviso = desktop_aviso
        mode_box.pack_start(desktop_aviso, False, False, 0)

        # BUG-HOME-MASK-CLIP-01: co-op e máscara em LINHAS separadas — na mesma
        # HBox o seletor de máscara estourava a largura do frame e era cortado
        # na borda direita (visto ao vivo 2026-07-13). A linha própria dá ao
        # seletor a largura toda para os 2 botões.
        opts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        # LEIGO-01: onde havia um checkbox de co-op agora só há INFORMAÇÃO.
        # Ninguém pluga dois controles esperando que os dois movam o MESMO
        # personagem, então não existe escolha a oferecer — cada controle é um
        # jogador, sempre. O texto é preenchido no _render_home a partir dos
        # jogadores que o daemon reporta; com um controle só, fica vazio.
        players_hint = Gtk.Label(label="")
        players_hint.set_xalign(0.0)
        players_hint.set_line_wrap(True)
        players_hint.get_style_context().add_class("dim-label")
        self._home_players_hint = players_hint
        opts.pack_start(players_hint, False, False, 0)

        mask_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        # UX (auditoria): rotula pela CONSEQUÊNCIA, não pela tecnologia.
        flavor_label = Gtk.Label(label="O jogo vê o controle como:")
        mask_row.pack_start(flavor_label, False, False, 0)
        flavor = SegmentedSelector(wrap=True)
        flavor.set_items(_FLAVOR_ITEMS)
        flavor.connect("changed", self._on_home_flavor_changed)
        self._home_flavor_selector = flavor
        mask_row.pack_start(flavor, True, True, 0)
        opts.pack_start(mask_row, False, False, 0)

        # MASCARA-CUSTO-01 (01/08): o preço da máscara, dito ANTES do clique.
        #
        # A pergunta dela, literal: *"não sei se o alto-falante, giroscópio,
        # microfone e touchpad na hora de jogar um jogo na Steam vão estar
        # funcionando. Elas precisam funcionar."* A auditoria respondeu com
        # número: com a máscara Xbox o giroscópio e o touchpad **não existem
        # na API** — o gamepad virtual vira uinput, que declara 8 eixos e 11
        # botões e não tem onde pôr IMU nem dedo
        # (`integrations/uinput_gamepad.py`; `virtual_pad.py` recusa o uhid
        # para qualquer sabor que não seja `dualsense`).
        #
        # Isso não era um defeito escondido: era uma escolha sem etiqueta de
        # preço. Seis dos oito perfis de jogo desta casa pediam Xbox, e nada na
        # tela dizia o que se perdia. Agora diz, e diz no lugar do gesto.
        custo = Gtk.Label(label="")
        custo.set_xalign(0.0)
        custo.set_line_wrap(True)
        custo.set_max_width_chars(100)
        custo.get_style_context().add_class("dim-label")
        self._home_flavor_custo = custo
        opts.pack_start(custo, False, False, 0)

        self._home_gamepad_opts = opts
        mode_box.pack_start(opts, False, False, 0)

        # PONTE-NA-TELA-01: as duas linhas que faltavam, imediatamente ABAIXO do
        # "O jogo vê o controle como:" — é onde o olho dela já está quando faz a
        # única escolha desta aba, e é a resposta à pergunta seguinte ("por onde
        # o jogo recebe isso?"). Mandar essa resposta para a aba Status custaria
        # uma troca de aba a cada clique.
        #
        # Fora da `opts` de propósito: a `opts` some fora do modo gamepad, e a
        # ponte tem de continuar respondendo no Modo Nativo e no Steam Input —
        # que são justamente os modos em que a aba mais enganava.
        ponte = Gtk.Label(label="")
        ponte.set_xalign(0.0)
        ponte.set_line_wrap(True)
        self._home_ponte_label = ponte
        mode_box.pack_start(ponte, False, False, 0)

        # A divergência usa o mesmo desenho dos banners de vpad/wrapper — label
        # inline, `no_show_all` para o `show_all()` do build não desfazer o
        # estado que o `_render_home` manda, nada de popup/popover no COSMIC
        # (cosmic-epoch#2497). O que muda é a COR: aqui ela vem por markup
        # (`texto_da_divergencia`), não por `hefesto-dualsense4unix-status-warn`
        # — a classe perde para `.hefesto-dualsense4unix-window label` em
        # especificidade, e o aviso saía branco (ver a docstring da função).
        divergencia = Gtk.Label(label="")
        divergencia.set_xalign(0.0)
        divergencia.set_line_wrap(True)
        divergencia.set_no_show_all(True)
        divergencia.set_visible(False)
        self._home_divergencia_banner = divergencia
        mode_box.pack_start(divergencia, False, False, 0)

        # PONTE-NA-TELA-01 + AGORA-E-DEPOIS-01 (fusão de 19/08/2026): a máscara
        # que ela APLICOU por esta aba nesta sessão — não a que ela marcou. As
        # duas coisas deixaram de ser a mesma em 08/08, quando o clique no
        # seletor passou a só MARCAR (`marcar_escolha`) e a aplicação foi para o
        # "Aplicar" do rodapé; marcar aqui um "pedido" no clique acenderia a
        # divergência sobre uma escolha que ela ainda nem mandou aplicar — em
        # cima da linha do pendente, que já diz isso com as palavras certas.
        # Fica escrito e é lido: é o rodapé (`footer_actions`) que tem o
        # desfecho do IPC na mão e o dono deste campo. Sem ele, a divergência
        # ainda se sustenta pelo rascunho (ver `_mascara_escolhida_por_ela`).
        self._home_flavor_pedido: str | None = None

        # AGORA-E-DEPOIS-01: a linha do que ela escolheu e ainda não aplicou.
        # Fica FORA do `opts` de propósito: uma pendência de modo ("Controlar o
        # PC") existe quando a caixa da máscara está escondida, e dentro do
        # `opts` ela sumiria junto — a pessoa clicaria e não veria prova nenhuma
        # de que o clique registrou, que é o defeito que esta linha existe para
        # não criar. Texto pela função pura `relancar.texto_do_pendente`.
        pendente = Gtk.Label(label="")
        pendente.set_xalign(0.0)
        pendente.set_line_wrap(True)
        # Mesmo desenho dos banners de vpad/wrapper: `no_show_all` para o
        # `show_all()` do build não desfazer o que o `_render_home` mandou.
        pendente.set_no_show_all(True)
        pendente.set_visible(False)
        pendente.get_style_context().add_class(
            "hefesto-dualsense4unix-status-warn"
        )
        self._home_pendente_label = pendente
        mode_box.pack_start(pendente, False, False, 0)

        origin = Gtk.Label(label="")
        origin.set_xalign(0.0)
        origin.get_style_context().add_class("dim-label")
        self._home_origin_label = origin
        mode_box.pack_start(origin, False, False, 0)

        # FEAT-AUTOSWITCH-LOCK-01 (pedido da mantenedora, 23/07): o cadeado da
        # troca automática de perfil. Marcado = "usa o perfil que EU escolhi,
        # não troca sozinho quando eu abrir um jogo" — vale para qualquer
        # app. Diferente do Modo Nativo (que solta
        # o controle) e do pause (que para tudo): aqui só a DECISÃO de perfil
        # congela; gamepad/co-op/rumble seguem. O estado vem do daemon no
        # _render_home; o toggle persiste e vale na hora.
        lock_check = Gtk.CheckButton(
            label="Modo Freestyle"
        )
        # A PALAVRA MUDOU NOS DOIS DONOS — 11/09/2026, proposta A3-014,
        # aprovada por ela. O rótulo ao lado já diz «Trava o perfil ativo», e
        # *"congela a troca automática"* era a terceira palavra para a mesma
        # coisa na mesma linha. A gêmea é `a01_jogar.CADEADO_DICA`, e
        # `test_a_palavra_do_cadeado_e_a_que_ela_ja_leu` cobra as duas iguais.
        lock_check.set_tooltip_text(
            "O perfil ativo continua valendo mesmo quando você abre outro "
            "jogo. Desligue para o Hefesto voltar a escolher sozinho."
        )
        lock_check.connect("toggled", self._on_home_autoswitch_lock_toggled)
        self._home_autoswitch_lock = lock_check
        mode_box.pack_start(lock_check, False, False, 0)

        # UX-05 (auditoria 24/07): o cadeado tinha EFEITO visível e CAUSA
        # invisível. Na máquina dela a flag estava ligada desde 24/07 20:42 e o
        # que ela via era "o modo jogo não ativa" — o marcador do checkbox é uma
        # caixinha de 16 px que ninguém relê depois de marcar. Esta linha diz,
        # em texto, o que está acontecendo AGORA e o que continua acontecendo
        # (a exceção da regra de jogo, LOCK-CEDE-01), preenchida no
        # `_render_home` a partir do estado do daemon; some quando destravado.
        lock_hint = Gtk.Label(label="")
        lock_hint.set_xalign(0.0)
        lock_hint.set_line_wrap(True)
        lock_hint.get_style_context().add_class("dim-label")
        # Mesmo desenho dos banners de vpad/wrapper: `no_show_all` para o
        # `show_all()` do build não desfazer o estado que o `_render_home` manda.
        lock_hint.set_no_show_all(True)
        lock_hint.set_visible(False)
        self._home_autoswitch_lock_hint = lock_hint
        mode_box.pack_start(lock_hint, False, False, 0)

        frame_mode.add(mode_box)
        box.pack_start(frame_mode, False, False, 0)

        # --- Frame: controles conectados -----------------------------------
        frame_ctrl = Gtk.Frame(label="Controles")
        ctrl_frame_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)

        ctrl_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        # Cards de tamanho IGUAL (homogeneous): sem isso o card do primário
        # (linha extra "primário") ficava mais largo que o dos demais.
        ctrl_box.set_homogeneous(True)
        ctrl_box.set_margin_top(10)
        ctrl_box.set_margin_start(12)
        ctrl_box.set_margin_end(12)
        self._home_controllers_box = ctrl_box
        ctrl_frame_box.pack_start(ctrl_box, False, False, 0)

        # ONDA-U (U2/U10) + COOP-SEM-INTERRUPTOR-01 (06/08): "Reconciliar
        # jogadores" — reconcilia o co-op (`coop.sync`, ciclo cheio) e depois
        # compacta a numeração de exibição (DualSense + externos,
        # `identity.renumber`) para 1..N preservando a ordem relativa. Fica
        # junto dos cards: é aqui que jogador e numeração aparecem ("sony 1 /
        # sony 4" com só 2 controles, ou o P2 que sumiu no meio da partida).
        reconciliar_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        reconciliar_row.set_margin_start(12)
        reconciliar_row.set_margin_end(12)
        reconciliar_row.set_margin_bottom(10)
        reconciliar_btn = Gtk.Button(label=RECONCILIAR_LABEL)
        reconciliar_btn.set_tooltip_text(
            "Confere os jogadores do co-op e traz de volta quem caiu (grab "
            "recusado, controle re-enumerado), e depois arruma a numeração "
            "1..N. Pode clicar com o jogo aberto: só a numeração espera."
        )
        reconciliar_btn.connect("clicked", self._on_home_reconciliar_clicked)
        self._home_reconciliar_btn = reconciliar_btn
        reconciliar_row.pack_start(reconciliar_btn, False, False, 0)
        reconciliar_hint = Gtk.Label(label="")
        reconciliar_hint.set_xalign(0.0)
        reconciliar_hint.set_line_wrap(True)
        reconciliar_hint.get_style_context().add_class("dim-label")
        self._home_reconciliar_hint = reconciliar_hint
        reconciliar_row.pack_start(reconciliar_hint, False, False, 0)
        ctrl_frame_box.pack_start(reconciliar_row, False, False, 0)

        frame_ctrl.add(ctrl_frame_box)
        box.pack_start(frame_ctrl, False, False, 0)

        # --- Frame: sessão (desligar de verdade) ---------------------------
        frame_sess = Gtk.Frame(label="Sessão")
        sess_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        sess_box.set_margin_top(10)
        sess_box.set_margin_bottom(10)
        sess_box.set_margin_start(12)
        sess_box.set_margin_end(12)

        shutdown_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        # ONDA-U (U1): botão ÚNICO — o `_render_home` troca rótulo/estilo
        # entre "Desligar"/"Ligar" conforme o daemon está online/offline; o
        # clique sempre passa por `_on_home_power_clicked` (dispatcher).
        shutdown_btn = Gtk.Button(label=_BTN_LABEL_ONLINE)
        shutdown_btn.get_style_context().add_class("destructive-action")
        shutdown_btn.connect("clicked", self._on_home_power_clicked)
        self._home_shutdown_btn = shutdown_btn
        self._home_offline = False
        shutdown_row.pack_start(shutdown_btn, False, False, 0)
        sess_status = Gtk.Label(label="")
        sess_status.set_xalign(0.0)
        self._home_session_label = sess_status
        shutdown_row.pack_start(sess_status, False, False, 0)
        sess_box.pack_start(shutdown_row, False, False, 0)

        hint = Gtk.Label(label=_GLOSSARY)
        hint.set_xalign(0.0)
        hint.set_line_wrap(True)
        hint.get_style_context().add_class("dim-label")
        sess_box.pack_start(hint, False, False, 0)

        frame_sess.add(sess_box)
        box.pack_start(frame_sess, False, False, 0)
        box.show_all()

        # Poller: só age com a aba Início à vista (identificada pelo id do Glade).
        GLib.timeout_add(HOME_POLL_INTERVAL_MS, self._tick_home_state)

    # --- refresh ----------------------------------------------------------

    def _tick_home_state(self) -> bool:
        notebook = self._get("main_notebook")
        if notebook is not None and id_da_pagina_corrente(notebook) == ABA_INICIO:
            # O-DESLIGADO-DE-ONTEM-01: o opt-out sai do disco AQUI, no tique, e
            # não no `_render_home` — uma leitura por ciclo, e só com a aba à
            # vista. `suppress` porque um flag ilegível não pode derrubar a aba:
            # sem leitura, não há aviso, que é o mesmo silêncio de antes e nunca
            # pior que ele.
            with contextlib.suppress(Exception):
                from hefesto_dualsense4unix.utils.session import (
                    load_gamepad_preference,
                )

                preferencia, _flavor = load_gamepad_preference()
                self._home_opt_out_cache = preferencia is False
            # I5 (25/08/2026): o inventário de externos, no tique LENTO e com
            # teto próprio — nunca no caminho quente. A enumeração de evdev
            # mais a sonda de holders custa 10-40 ms e um subprocess, e a aba
            # Status já paga esse preço no lugar certo (`_maybe_fetch_externals`).
            self._maybe_fetch_externos()
            self._refresh_home_tab()
        return True  # timer permanente

    #: I5: o inventário de externos que a aba desenhou por último. Só ANOTADO
    #: aqui — quem o cria é `install_home_tab`, como todo estado desta aba: uma
    #: lista como default de classe seria compartilhada por toda instância.
    #: Vazio nasce e vazio fica enquanto ninguém responder — a lista vazia não
    #: é afirmação de ausência, e por isso ninguém acusa nada com ela.
    _home_externos: list[dict[str, Any]]

    #: Quando o inventário foi pedido pela última vez (relógio monotônico) e se
    #: há um pedido em voo. Mesmo par, mesmo teto e mesma razão do
    #: `status_actions._maybe_fetch_externals`.
    _home_externos_ts: float
    _home_externos_inflight: bool

    #: Teto entre dois pedidos de inventário. Quatro segundos, o mesmo da aba
    #: Status — e o tique desta aba é de dois, então na prática ela pergunta a
    #: cada dois tiques.
    EXTERNOS_THROTTLE_S = 4.0

    def _maybe_fetch_externos(self) -> None:
        """Pede o inventário de externos ao daemon, com teto. I5 (25/08/2026).

        Por que um IPC a mais, e não uma chave a mais no ``state_full``:
        **medido por leitura de código** — o ``daemon.state_full`` não publica
        ``external`` (só ``coop.externals``, que é uma CONTAGEM e não diz
        quem), e o ``state_full`` roda a 10-20 Hz. Enfiar a enumeração de evdev
        ali dentro poria um subprocess no caminho quente do input, que é o
        oposto do que esta casa aceita. A aba Configurações e a aba Status já
        resolvem isso do mesmo jeito, pelo mesmo motivo.

        Falha em silêncio: sem resposta a aba desenha o que já tinha, que é o
        comportamento de antes desta cura e nunca pior que ele.
        """
        agora = time.monotonic()
        # `getattr` pelo mesmo motivo do resto desta aba: dublê parcial de
        # teste não passa pelo `install_home_tab`, e um atributo novo aqui já
        # derrubou 51 testes de cinco arquivos uma vez.
        if getattr(self, "_home_externos_inflight", False):
            return
        if agora - getattr(self, "_home_externos_ts", 0.0) < self.EXTERNOS_THROTTLE_S:
            return
        self._home_externos_ts = agora
        self._home_externos_inflight = True

        def _ok(resultado: Any) -> bool:
            self._home_externos_inflight = False
            bruto = resultado.get("external") if isinstance(resultado, dict) else None
            self._home_externos = (
                [e for e in bruto if isinstance(e, dict)]
                if isinstance(bruto, list)
                else []
            )
            return False

        def _fail(_exc: Exception) -> bool:
            self._home_externos_inflight = False
            return False

        call_async(
            "controller.list",
            {"external": True},
            _ok,
            _fail,
            # Folga grande de propósito: o inventário enumera TODOS os
            # /dev/input e roda a sonda de holders (subprocess). O default de
            # 0,25 s do `call_async` estouraria sempre. Mesmo teto da Status.
            timeout_s=3.0,
        )

    def _refresh_home_tab(self) -> None:
        """Reconcilia o comutador/cards com o estado VIVO do daemon.

        AVISO-VIVO-01: o latch `_home_inflight` tem PRAZO. Sem prazo, uma
        chamada que nunca voltou o deixava ligado para sempre e a aba parava de
        reconciliar em silêncio — foi o que fez uma reconciliação de 2 s levar
        78 s na tela. Passado `HOME_INFLIGHT_TIMEOUT_S` a chamada anterior é
        dada como perdida e uma nova sai; o relógio é lido aqui mesmo, no tick.

        A resposta atrasada da chamada abandonada só desliga o latch de novo
        (`_ok`/`_fail`), o que no pior caso adianta um refresh — nunca trava.
        """
        if not getattr(self, "_home_installed", False):
            return
        agora = time.monotonic()
        if getattr(self, "_home_inflight", False):
            desde = getattr(self, "_home_inflight_since", 0.0)
            if agora - desde < HOME_INFLIGHT_TIMEOUT_S:
                return
            logger.warning(
                "aba Início: a leitura de estado não voltou em %.1fs — "
                "soltando a trava e tentando de novo",
                agora - desde,
            )
        self._home_inflight = True
        self._home_inflight_since = agora

        def _ok(state: Any) -> bool:
            self._home_inflight = False
            if isinstance(state, dict):
                self._render_home(state)
            return False

        def _fail(_exc: Exception) -> bool:
            self._home_inflight = False
            self._render_home(None)
            return False

        call_async("daemon.state_full", None, _ok, _fail,
                   timeout_s=_STATE_IPC_TIMEOUT_S)

    def _render_home(self, state: dict[str, Any] | None) -> None:
        from gi.repository import Gtk

        offline = state is None
        # AVISO-VIVO-01: o rodapé passa a descrever o ESTADO, não o último
        # clique. O toast do cadeado era o registro de "o que eu pedi uma vez" e
        # sobrevivia ao estado: com o cadeado religado por fora da janela, o
        # rodapé seguiu minutos escrito "Troca automática de perfil LIBERADA"
        # enquanto o texto de causa, logo acima, dizia o contrário.
        #
        # Contexto "home" DE PROPÓSITO (e não um contexto próprio): é nele que
        # o handler do cadeado deixa a frase, e na Gtk.Statusbar o `pop` de um
        # contexto meu não apagaria a dele — apenas faria a mensagem antiga
        # RESSURGIR de baixo da pilha. Para não comer o toast das outras ações
        # ("Numeração compactada...", "Co-op pronto."), a escrita é por BORDA:
        # só quando a frase de estado MUDA de valor — e nesse instante o que
        # estava escrito ali já está velho de qualquer jeito.
        aviso_estado = autoswitch_lock_text(state)
        anterior = getattr(self, "_home_lock_toast", None)
        if aviso_estado != anterior:
            self._home_lock_toast = aviso_estado
            # `getattr` defensivo pelo mesmo motivo do cadeado/co-op: os dublês
            # de teste do `_render_home` não montam a statusbar inteira.
            toast = getattr(self, "_status_toast", None)
            if toast is not None and (aviso_estado or anterior):
                toast("home", aviso_estado)
        selector = self._home_mode_selector
        self._home_guard = True
        try:
            if offline:
                self._home_session_label.set_text("O Hefesto está desligado.")
                selector.set_sensitive(False)
                self._home_players_hint.set_text("")
                self._home_flavor_selector.set_sensitive(False)
                # BUG-HOME-OFFLINE-STALE-01: sem limpar, descrição/origem/
                # opções do gamepad ficavam do último estado online.
                self._home_mode_desc.set_text("")
                self._home_origin_label.set_text("")
                self._home_gamepad_opts.set_visible(False)
                # AGORA-E-DEPOIS-01: sem daemon não há como aplicar, então a
                # linha do pendente sai da tela — mas a ESCOLHA fica guardada
                # em `_escolha_pendente`: o daemon volta e ela reaparece
                # inteira. Apagar a escolha aqui perderia, num engasgo de IPC,
                # o que a pessoa acabou de decidir.
                render_pendente(self, visivel=False)
                # UX-03: offline não é degradação do vpad — o banner some junto.
                self._home_vpad_banner.set_visible(False)
                # GUI-05: idem para o aviso "jogo sem wrapper".
                self._home_wrapper_banner.set_visible(False)
                # MODO-QUE-NAO-CONTROLA-01: sem daemon não há modo nem emulação
                # a julgar — "não sei" não pode virar "o mouse está desligado".
                _desktop_aviso = getattr(self, "_home_desktop_aviso", None)
                if _desktop_aviso is not None:
                    _desktop_aviso.set_visible(False)
                # PONTE-NA-TELA-01: offline a ponte é "não sei" (a função pura
                # escreve isso), e não há divergência a afirmar — sem daemon não
                # se sabe o que o aparelho está fazendo.
                #
                # `getattr` no MÉTODO, e não chamada direta: os dublês parciais
                # de `_render_home` copiam handlers avulsos da mixin, e a lição
                # já escrita algumas linhas abaixo ("um atributo novo aqui
                # derrubou 51 testes de cinco arquivos") vale igual para um
                # método novo — 28 testes de dois arquivos, medidos na fusão de
                # 19/08/2026. Na janela de verdade a mixin sempre o tem.
                _ponte = getattr(self, "_render_ponte_e_divergencia", None)
                if _ponte is not None:
                    _ponte(None)
                self._render_home_controllers([])
                # ONDA-U (U1): toggle in-place — o botão de "Desligar" vira
                # "Ligar o Hefesto" bem aqui, nada de mandar pra aba Sistema.
                self._home_offline = True
                self._home_shutdown_btn.set_label(_BTN_LABEL_OFFLINE)
                self._home_shutdown_btn.get_style_context().remove_class(
                    "destructive-action"
                )
                self._home_shutdown_btn.get_style_context().add_class(
                    "suggested-action"
                )
                # ONDA-U (U2/U10): sem daemon, "Reconciliar jogadores" não tem
                # quem atenda o IPC.
                self._home_reconciliar_btn.set_sensitive(False)
                self._home_reconciliar_hint.set_text("")
                # FEAT-AUTOSWITCH-LOCK-01: sem daemon, o cadeado não tem estado.
                _lock = getattr(self, "_home_autoswitch_lock", None)
                if _lock is not None:
                    _lock.set_sensitive(False)
                # UX-05: idem para a frase — offline não é "destravado", é
                # "não sei"; afirmar qualquer das duas coisas seria mentira.
                _lock_hint = getattr(self, "_home_autoswitch_lock_hint", None)
                if _lock_hint is not None:
                    _lock_hint.set_text("")
                    _lock_hint.set_visible(False)
                return
            assert state is not None
            selector.set_sensitive(True)
            self._home_flavor_selector.set_sensitive(True)
            # FEAT-AUTOSWITCH-LOCK-01: reflete o cadeado do daemon (sob guard —
            # set_active emite "toggled", que reenviaria o IPC em loop).
            _lock = getattr(self, "_home_autoswitch_lock", None)
            if _lock is not None:
                _lock.set_sensitive(True)
                _lock.set_active(bool(state.get("autoswitch_locked", False)))
            # UX-05: a CAUSA fica visível junto do efeito, em texto.
            _lock_hint = getattr(self, "_home_autoswitch_lock_hint", None)
            if _lock_hint is not None:
                # I11 (25/08/2026): a linha passa a ter DUAS metades, e a
                # segunda fala mesmo com o cadeado destravado — que é o estado
                # padrão, e o estado em que a linha era vazia. O cadeado diz o
                # que ELA escolheu; o detector diz o que não vai acontecer de
                # qualquer jeito, e que não é escolha dela.
                aviso_lock = " ".join(
                    parte
                    for parte in (
                        autoswitch_lock_text(state),
                        texto_do_cadeado_cego(state),
                    )
                    if parte
                )
                _lock_hint.set_text(aviso_lock)
                _lock_hint.set_visible(bool(aviso_lock))
            self._home_session_label.set_text("")
            # ONDA-U (U1): online devolve o botão único ao estado "Desligar".
            self._home_offline = False
            self._home_shutdown_btn.set_label(_BTN_LABEL_ONLINE)
            self._home_shutdown_btn.get_style_context().remove_class(
                "suggested-action"
            )
            self._home_shutdown_btn.get_style_context().add_class(
                "destructive-action"
            )
            # COOP-SEM-INTERRUPTOR-01 (06/08): com daemon vivo o botão fica
            # SEMPRE de pé — jogo aberto só ganha a frase que diz o que não vai
            # acontecer (a numeração). Ver `RECONCILIAR_JOGO_ABERTO_TEXT`: o
            # gesto de trazer o jogador de volta é justamente o de partida
            # aberta, e desabilitá-lo ali o esconderia na hora exata do defeito.
            aviso_reconciliar = _reconciliar_gate_text(state)
            self._home_reconciliar_btn.set_sensitive(True)
            self._home_reconciliar_hint.set_text(aviso_reconciliar or "")

            gamepad = state.get("gamepad_emulation") or {}
            # HARM-01: a leitura do modo também tem um dono só — a Emulação
            # deriva do MESMO payload pela MESMA regra, então as duas abas não
            # podem mais discordar sobre em que modo o sistema está.
            mode = mode_of_state(state) or "desktop"
            # AGORA-E-DEPOIS-01: os dois vigentes do daemon são gravados AQUI,
            # antes de qualquer coisa que os leia. A máscara vem do mesmo
            # payload, umas linhas abaixo — subi-la para cá é o que permite
            # reconciliar a pendência no MESMO tique em que o daemon mudou, em
            # vez de um tique depois (2 s de tela mostrando escolha vencida).
            flavor = gamepad.get("flavor")
            if isinstance(flavor, str) and flavor:
                self._mascara_vigente_do_daemon = flavor
            # MODO-QUE-NAO-CONTROLA-01: o modo do tique ANTERIOR, lido antes de
            # ser sobrescrito na linha seguinte. É com ele que o aviso do
            # desktop calado sabe que a transição acabou de acontecer e que o
            # `mouse.emulation.restore` — o ÚLTIMO dos três IPCs do plano —
            # ainda pode estar em voo. Ver `texto_do_desktop_sem_emulacao`.
            modo_anterior = getattr(self, "_modo_vigente_do_daemon", None)
            self._modo_vigente_do_daemon = mode
            # A guarda do valor. Enquanto não há pendência os seletores
            # espelham o daemon, como sempre; com pendência eles mostram a
            # ESCOLHA DELA, e este tique não a sobrescreve. Sem isto o desenho
            # inteiro cai: `_render_home` roda a cada 2 s, e a escolha dela
            # voltaria sozinha antes de ela alcançar o botão "Aplicar".
            pendente = reconciliar_pendente(self)
            modo_exibido = pendente.get("modo") or mode
            selector.set_active_id(modo_exibido)
            # I4 (25/08/2026) — O TERCEIRO ESTADO. Em pausa, a promessa do modo
            # SAI da tela e a frase da pausa entra no lugar dela. Não é banner
            # ao lado: enquanto o produto está parado, "o Hefesto acende as
            # luzes, faz o controle vibrar e dá um jogador para cada controle"
            # não é uma promessa com ressalva — é uma promessa que nada está
            # cumprindo, e deixá-la na tela ao lado do aviso faria a aba dizer
            # duas coisas no mesmo instante (o defeito desta onda inteira).
            aviso_pausa = texto_da_pausa(state)
            self._home_mode_desc.set_text(
                aviso_pausa or _MODE_DESCRIPTIONS.get(modo_exibido, "")
            )
            # MODO-QUE-NAO-CONTROLA-01: e, logo abaixo da descrição, a ressalva
            # — "Controlar o PC" de pé com o mouse (ou o teclado) emulado
            # desligado. Quem decide é a função pura; a aba só escreve.
            aviso_desktop = texto_do_desktop_sem_emulacao(
                state,
                modo_exibido=modo_exibido,
                modo_mudou_agora=modo_anterior != mode,
            )
            _desktop_aviso = getattr(self, "_home_desktop_aviso", None)
            if _desktop_aviso is not None:
                if aviso_desktop:
                    _desktop_aviso.set_text(aviso_desktop)
                _desktop_aviso.set_visible(bool(aviso_desktop))
            # E a VISIBILIDADE junto. AGORA-E-DEPOIS-01 §9, decisão 2 —
            # REVISTA por ela em 08/08 à noite, VENDO a tela:
            #
            #   *"a máscara volta ao que era. Não temos que burocratizar aí.
            #    Clico hefesto, a máscara aparece, clico em jogar xbox ou
            #    dualsense e ao clicar em aplicar lá embaixo o efeito aplica de
            #    fato. só isso"*
            #
            # A primeira versão fazia esta linha ler `mode` (o do daemon), e o
            # efeito na tela dela foi o pior possível: clicou em "Jogar pelo
            # Hefesto", o botão acendeu e a caixa da máscara **sumiu** — porque
            # o daemon ainda estava em desktop. Ler "a máscara ainda não cabe
            # aqui" exige saber que o modo é pendente; o que se lê é "a máscara
            # sumiu", que é outra coisa.
            #
            # Agora a caixa segue a ESCOLHA: um "Aplicar" só, com modo e máscara
            # decididos juntos — que é como ela usa a janela.
            self._home_gamepad_opts.set_visible(modo_exibido == "gamepad")
            self._home_gamepad_opts.set_no_show_all(modo_exibido != "gamepad")

            # AUTO-01.3: o dono da máscara é o DAEMON — a GUI só ECOA o que ele
            # reporta (`gamepad_emulation.flavor`, presente sempre que o daemon
            # está vivo). O `or "xbox"` que estava aqui era um segundo dono do
            # valor: com o campo ausente a aba mostrava Xbox e, no clique
            # seguinte, MANDAVA Xbox — trocando a máscara do daemon por causa de
            # um payload incompleto. Sem valor conhecido, o seletor fica como
            # está e o plano de transição sai sem o campo (ver
            # `plan_mode_transition`), preservando a máscara vigente.
            # (o `flavor` foi lido acima, junto do modo — AGORA-E-DEPOIS-01.)
            # A mesma guarda do modo, para o mesmo defeito: sem ela a máscara
            # escolhida voltaria à do daemon no tique seguinte.
            mascara_exibida = pendente.get("mascara") or (
                flavor if isinstance(flavor, str) and flavor else None
            )
            if mascara_exibida:
                self._home_flavor_selector.set_active_id(mascara_exibida)
            # MASCARA-CUSTO-01: o preço da máscara, embaixo do seletor — e é o
            # preço do que a caixa MOSTRA. Com uma máscara pendente, mostrar o
            # custo da vigente responderia a pergunta errada: ela está decidindo
            # sobre a nova, e é o preço DELA que precisa estar na mesa.
            custo = getattr(self, "_home_flavor_custo", None)
            if custo is not None:
                texto = texto_do_custo_da_mascara(mascara_exibida)
                custo.set_text(texto)
                custo.set_visible(bool(texto))
                custo.set_no_show_all(not texto)

            # UX-03: banner de degradação do vpad — visível SÓ quando a máscara
            # DualSense caiu no backend uinput (função pura decide; backend
            # ausente/"" é transitório e não acende nada).
            aviso_vpad = vpad_degradation_text(state)
            if aviso_vpad:
                self._home_vpad_banner.set_text(aviso_vpad)
            self._home_vpad_banner.set_visible(bool(aviso_vpad))

            # GUI-05 item 3: banner "jogo sem wrapper" — só o False LITERAL de
            # `gamepad_emulation.wrapper_used` acende (função pura decide).
            aviso_wrapper = aviso_do_wrapper(state)  # cala o que ela já dispensou
            if aviso_wrapper:
                self._home_wrapper_banner.set_text(aviso_wrapper)
            self._home_wrapper_banner.set_visible(bool(aviso_wrapper))

            # O-DESLIGADO-DE-ONTEM-01: a leitura do flag é I/O, e por isso vem
            # do cache do tique lento (`_home_opt_out_cache`), nunca a cada
            # repintura — o `_render_home` roda junto do estado e não pode virar
            # um `stat()` por quadro.
            aviso_opt_out = aviso_de_opt_out_antigo(
                state,
                opt_out=bool(getattr(self, "_home_opt_out_cache", False)),
                conectados=len(
                    [
                        c
                        for c in (state.get("controllers") or [])
                        if isinstance(c, dict) and c.get("connected")
                    ]
                ),
            )
            # `getattr` e não acesso direto: os dublês de teste desta aba montam
            # só os widgets que o caso deles precisa, e um atributo novo aqui
            # derrubou 51 testes de cinco arquivos na primeira versão desta cura.
            # É a lição já escrita para `registrar_modo_no_rascunho` — código de
            # aba tem de sobreviver a dublê parcial, senão cada widget novo cobra
            # um pedágio em arquivos que não têm nada a ver com ele.
            banner_opt_out = getattr(self, "_home_opt_out_banner", None)
            if banner_opt_out is not None:
                if aviso_opt_out:
                    banner_opt_out.set_text(aviso_opt_out)
                banner_opt_out.set_visible(bool(aviso_opt_out))

            # PONTE-NA-TELA-01: qual ponte está de pé, e — quando a escolha dela
            # não chegou ao aparelho — a divergência, com o motivo. `getattr`
            # pelo mesmo motivo do ramo offline (dublê parcial).
            _ponte = getattr(self, "_render_ponte_e_divergencia", None)
            if _ponte is not None:
                _ponte(state)

            origin_bits: list[str] = []
            if state.get("native_mode") and state.get("native_mode_origin") == "profile":
                origin_bits.append("Nativo ligado pelo perfil ativo")
            if state.get("mode_from_profile") == "gamepad":
                origin_bits.append("Gamepad ligado pelo perfil ativo")
            # LEIGO-01: a contagem de jogadores saiu daqui — dizia "co-op: N
            # jogador(es)" (jargão) e agora mora na frase do próprio bloco do
            # gamepad, contada a partir dos jogadores que o daemon numerou.
            self._home_origin_label.set_text(" · ".join(origin_bits))

            # HARM-CARD-FANTASMA-01: `describe_controllers` devolve UMA entrada
            # com connected=False quando não há nenhum controle — sem filtrar, a
            # aba inventava um card "Controle 1 — P1 · ?" com o cabo na mesa. A
            # aba Status (_connected_controllers) e o applet já filtravam; a
            # Início era a única que não.
            connected = [
                c
                for c in (state.get("controllers") or [])
                if isinstance(c, dict) and c.get("connected")
            ]
            # COOP-SEM-INTERRUPTOR-01 (06/08): esta frase é o que ficou no
            # lugar do botão "Preparar co-op" — e a contagem sai dos MESMOS
            # controles conectados que os cards mostram (`state_full`), uma
            # fonte só, nunca o cache assíncrono de outra aba.
            # I5 (25/08/2026): a mesa inteira, e não só quem o Hefesto adotou.
            externos = externos_na_mesa(state, getattr(self, "_home_externos", ()))
            self._home_players_hint.set_text(
                _format_players_hint(connected, externos)
            )
            # QUEM-DÁ-O-JOGADOR-2-01 (08/08/2026): a caixinha do Steam Input, na
            # aba Perfis, precisa saber quantos controles há para avisar que a
            # marca troca o dono do jogador 2 — e o toast dela é SÍNCRONO, sem
            # tempo de perguntar ao daemon. Guardar aqui é de graça: esta função
            # já recebe o estado, já filtrou os conectados, e roda a cada tique.
            # Uma contagem só, num lugar só, para as duas abas não divergirem.
            self._controles_conectados = len(connected)
            # RELANCAR-01 (08/08/2026): a aba Perfis precisa saber se há jogo
            # aberto para decidir se pergunta antes de mudar a entrada — e o
            # toast dela é SÍNCRONO. Guardar aqui usa o MESMO critério que
            # `reconciliar_aviso` já usa (`game_signal.authority == "game"`),
            # em vez de sondar processo com dois `pgrep` de 5 s que
            # congelariam a janela. Uma fonte da verdade, não duas.
            # PONTE-NA-TELA-01 (19/08): a leitura literal do `game_signal` que
            # morava aqui virou `jogo_com_autoridade` — a MESMA função que o
            # aviso do "Reconciliar jogadores" e a divergência de máscara usam.
            # Eram três cópias da mesma condição; a terceira que divergisse
            # viraria a segunda fonte da verdade que todas elas juram evitar.
            # RELANCAR-NO-BOTAO-01: o modo vigente, para o "Salvar este
            # perfil" saber se o perfil salvo MUDA o que o jogo vê. Mesma
            # fonte da aba Início — nunca uma segunda verdade.
            # AGORA-E-DEPOIS-01: reusa o `mode` já derivado acima em vez de
            # derivá-lo de novo. Duas chamadas de `mode_of_state` no mesmo tique
            # não podem discordar hoje, mas são duas leituras onde cabe uma — e
            # a pendência agora depende deste valor para saber se a escolha dela
            # ainda diverge do que está valendo.
            self._modo_vigente_do_daemon = mode
            self._jogo_aberto = jogo_com_autoridade(state)
            self._render_home_controllers(
                connected,
                grab_state=state.get("primary_grab_state"),
                gamepad_on=bool(gamepad.get("enabled")),
                externos=externos,
            )
            # AGORA-E-DEPOIS-01: a linha do pendente é reescrita a cada tique,
            # como todo o resto desta aba. Isso não é desperdício — é o que faz
            # a pendência SUMIR sozinha quando o daemon alcança a escolha dela
            # por outro caminho (a CLI, o applet, a troca de perfil).
            render_pendente(self)
            # Gtk referenciado para manter o import local óbvio (sem uso direto
            # neste ramo; os cards usam via _render_home_controllers).
            _ = Gtk
        finally:
            self._home_guard = False

    def _mascara_escolhida_por_ela(self) -> str | None:
        """A máscara que ELA pediu, sem perguntar ao daemon (PONTE-NA-TELA-01).

        Duas fontes, nesta ordem — as duas são gesto dela, e a mais recente
        ganha:

        1. o pedido APLICADO nesta sessão (`_home_flavor_pedido`). É a única
           memória de um pedido que o daemon não atendeu: o `_render_home`
           reescreve o seletor com o valor do daemon a cada tique, então sem
           isto a escolha dela sumiria da tela em 2 segundos. Quem grava é o
           "Aplicar" do rodapé, que é quem tem o desfecho do IPC na mão desde a
           AGORA-E-DEPOIS-01 (08/08) — aqui o campo é só lido;
        2. a seção `mode` do rascunho do perfil (`draft.source_mode`), que é
           onde o "Aplicar" e o "Salvar Perfil" gravam a máscara. Foi essa a
           divergência medida na noite de 18→19/08: o perfil dizia
           `gamepad_flavor="xbox"` e o aparelho estava `dualsense`.

        O que NÃO entra aqui é a pendência (`_escolha_pendente`): ela é o que
        ela MARCOU e ainda não mandou aplicar, e já tem linha própria na tela
        (`render_pendente`). Lê-la como divergência acusaria o Hefesto de não
        obedecer uma ordem que ninguém deu.

        `getattr` em tudo pelo mesmo motivo do `registrar_modo_no_rascunho`:
        janela sem `draft` (dublê de teste, bootstrap em voo) não pode virar
        `AttributeError` dentro de um render.
        """
        mascara, _fonte = self._mascara_escolhida_com_fonte()
        return mascara

    def _mascara_escolhida_com_fonte(self) -> tuple[str | None, str]:
        """A mesma máscara da função acima, e DE ONDE ela veio (I3, 25/08/2026).

        Devolve ``(mascara, fonte)`` com ``fonte`` em
        ``FONTE_GESTO_DELA``/``FONTE_PERFIL``. Sem máscara a fonte é o gesto,
        por convenção — não há frase a escrever, e o valor não é lido.

        Existe porque a frase da divergência precisa saber QUEM pediu: a fonte
        1 é o dedo dela; a 2 é o perfil, que entra sozinho pelo autoswitch.
        Confundir as duas é acusar a pessoa de um gesto que ela não deu, que é
        o defeito que a I3 fecha.

        A função de UMA resposta continua existindo e delega para esta: ela tem
        chamador em dublê parcial de teste, e duas implementações da mesma
        leitura seriam dois donos.
        """
        pedido = getattr(self, "_home_flavor_pedido", None)
        if isinstance(pedido, str) and pedido:
            return pedido, FONTE_GESTO_DELA
        draft = getattr(self, "draft", None)
        origem = getattr(draft, "source_mode", None) if draft is not None else None
        if origem is None:
            return None, FONTE_GESTO_DELA
        valor = (
            origem.get("gamepad_flavor")
            if isinstance(origem, dict)
            else getattr(origem, "gamepad_flavor", None)
        )
        if isinstance(valor, str) and valor:
            return valor, FONTE_PERFIL
        return None, FONTE_GESTO_DELA

    def _render_ponte_e_divergencia(self, state: dict[str, Any] | None) -> None:
        """Pinta a linha da ponte e o aviso de divergência (PONTE-NA-TELA-01).

        Só widget: as duas frases saem de funções puras (`texto_da_ponte`,
        `texto_da_divergencia`), como o resto dos avisos desta aba. `getattr`
        defensivo nos dois labels porque os dublês de `_render_home` nos testes
        montam só os widgets que conhecem — a aba inteira não pode cair porque
        um deles falta.
        """
        ponte = getattr(self, "_home_ponte_label", None)
        if ponte is not None:
            ponte.set_markup(texto_da_ponte(state))
        banner = getattr(self, "_home_divergencia_banner", None)
        if banner is None:
            return
        no_aparelho = mascara_do_aparelho(state)
        # O pedido é PENDÊNCIA, não preferência: assim que o aparelho passa a
        # dizer a mesma coisa, ele morre. Sem isto um pedido antigo e já
        # atendido acusaria divergência falsa na próxima troca vinda de outro
        # lugar (a aba Perfis, o autoswitch) — a aba passaria a mentir para o
        # outro lado, que é o defeito de sempre com o sinal trocado.
        pedido = getattr(self, "_home_flavor_pedido", None)
        if pedido and no_aparelho and pedido == no_aparelho:
            self._home_flavor_pedido = None
        # Fora do modo gamepad não há máscara valendo: no Modo Nativo quem
        # entrega o controle é o físico, e cobrar a máscara ali seria aviso
        # sobre coisa que não está em uso. Mesmo gate do
        # `vpad_degradation_text`.
        #
        # CORREÇÃO DE FATO — 25/08/2026: esta linha citava também "a exceção de
        # Steam Input" como caso em que o vpad não entrega. Desde a
        # ESCONDER-EM-VEZ-DE-SAIR-01 (09/08/2026) é o contrário — a exceção
        # esconde o FÍSICO e mantém o vpad de pé, o modo continua sendo gamepad
        # e a máscara continua valendo. Nada muda no código: o gate sempre foi
        # `mode_of_state`, e é ele que continua decidindo.
        # I3 (25/08/2026): duas leituras, e o daemon tem a palavra sobre o jogo
        # em cena. `mascara_divergente` é o ALARME que ele já publicava e que
        # esta janela nunca leu — quando ele existe, quem nomeia o perfil é o
        # daemon (que enxerga o jogo aberto) e não o rascunho da janela.
        escolhida, fonte = self._mascara_escolhida_com_fonte()
        alarme = mascara_divergente_do_daemon(state)
        perfil = None
        if alarme is not None:
            do_perfil = alarme.get("mascara_perfil")
            if isinstance(do_perfil, str) and do_perfil:
                escolhida, fonte = do_perfil, FONTE_PERFIL
                perfil = alarme.get("profile")
        aviso = (
            texto_da_divergencia(
                escolhida,
                no_aparelho,
                jogo_aberto=jogo_com_autoridade(state),
                fonte=fonte,
                perfil=perfil,
            )
            if mode_of_state(state) == MODE_GAMEPAD
            else None
        )
        if aviso:
            banner.set_markup(aviso)
        banner.set_visible(bool(aviso))

    def _render_home_controllers(
        self,
        controllers: list[dict[str, Any]],
        *,
        grab_state: str | None = None,
        gamepad_on: bool = False,
        externos: Sequence[dict[str, Any]] = (),
    ) -> None:
        from gi.repository import Gtk

        box = self._home_controllers_box
        for child in box.get_children():
            box.remove(child)
        # I5 (25/08/2026): os externos entram no MESMO frame, DEPOIS dos
        # adotados. A ordem é a do número de jogador (os adotados ocupam 1..N e
        # os externos continuam a fila), e é a mesma que o LED de player mostra
        # — a fileira lê como a mesa.
        #
        # O card é montado AQUI, na mesma gramática visual dos adotados, e não
        # com o `ExternalCard` da aba Configurações. A razão é medida e vale
        # registro: aquele widget é um `Gtk.Frame` com seletor de jogador e
        # seletor de modo que ESCREVEM, e trazê-lo para cá daria à primeira
        # tela um poder de edição que ela nunca teve — decisão de produto, e
        # dela. Além disso a fileira passaria a ter DUAS gramáticas de card lado
        # a lado (o `Gtk.Box` daqui e o `Gtk.Frame` de lá), que é exatamente o
        # que a regra "aba nova copia a gramática visual das antigas" evita. O
        # que NÃO se copia é o vocabulário: marca, slot e transporte saem das
        # funções donas (`external_controllers`, `palavra_do_transporte`).
        validos = [e for e in externos if isinstance(e, dict)]
        if not controllers and not validos:
            empty = Gtk.Label(label="Nenhum controle conectado.")
            empty.get_style_context().add_class("dim-label")
            box.pack_start(empty, False, False, 0)
            box.show_all()
            return
        for ctrl in controllers:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            card.get_style_context().add_class("hefesto-dualsense4unix-card")
            card.set_margin_end(6)
            is_primary = bool(ctrl.get("is_primary"))
            title = Gtk.Label()
            # LEIGO-01b: nem o número do jogador nem o do controle saem da
            # posição na lista — o primeiro vem do daemon, o segundo do slot de
            # sessão, o mesmo que o resto da GUI mostra.
            name = _format_controller_title(ctrl)
            title.set_markup(f"<b>{name}</b>" if is_primary else name)
            title.set_xalign(0.0)
            card.pack_start(title, False, False, 0)
            sub = Gtk.Label(
                label=_format_controller_subtitle(
                    ctrl.get("transport"),
                    is_primary=is_primary,
                    battery_pct=ctrl.get("battery_pct"),
                )
            )
            sub.set_xalign(0.0)
            sub.get_style_context().add_class("dim-label")
            card.pack_start(sub, False, False, 0)
            # LEIGO-02: aqui saía o fim do MAC ("…0000f0"). Ele não serve a
            # nenhuma tarefa dela: o número não está gravado no controle
            # físico, então não há como casar card com aparelho por ele. Quem
            # distingue os controles na mesa é a COR da lightbar e o LED de
            # jogador — o card já mostra o número do jogador.
            # I9 (25/08/2026): a CONDIÇÃO e o TEXTO saíram daqui para
            # `aviso_de_grab` — função pura, testável sem GTK. A linha dizia
            # "Grab falhou — input pode dobrar no jogo", que é o que aconteceu
            # com o kernel; agora diz o que acontece com ela, e o porquê vai no
            # hover, sem custar um pixel da fileira.
            aviso = aviso_de_grab(
                grab_state, is_primary=is_primary, gamepad_on=gamepad_on
            )
            if aviso is not None:
                linha, porque = aviso
                warn = Gtk.Label(label=linha)
                warn.set_xalign(0.0)
                warn.set_tooltip_text(porque)
                warn.get_style_context().add_class("hefesto-dualsense4unix-status-err")
                card.pack_start(warn, False, False, 0)
            box.pack_start(card, True, True, 0)
        for ext in validos:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            card.get_style_context().add_class("hefesto-dualsense4unix-card")
            card.set_margin_end(6)
            title = Gtk.Label()
            title.set_markup(_escapar(_format_external_title(ext)))
            title.set_xalign(0.0)
            card.pack_start(title, False, False, 0)
            sub = Gtk.Label(label=_format_external_subtitle(ext))
            sub.set_xalign(0.0)
            sub.get_style_context().add_class("dim-label")
            card.pack_start(sub, False, False, 0)
            box.pack_start(card, True, True, 0)
        box.show_all()

    # --- handlers -----------------------------------------------------------

    def _on_home_mode_changed(self, selector: Any) -> None:
        # "changed" do SegmentedSelector é sem argumentos (como GtkComboBox);
        # o id ativo vem de get_active_id() — BUG-HOME-SEGMENTED-SIGNATURE-01.
        mode_id = selector.get_active_id()
        if getattr(self, "_home_guard", False) or not mode_id:
            return
        # A descrição acompanha o botão que ela acabou de clicar — ela descreve
        # o que ESTÁ ESCOLHIDO, não o que está valendo, e é o único retorno
        # imediato junto da linha do pendente.
        self._home_mode_desc.set_text(_MODE_DESCRIPTIONS.get(mode_id, ""))
        # AGORA-E-DEPOIS-01 (08/08/2026): aqui saíam `apply_mode(...)` e o
        # registro no rascunho. Os dois foram para o "Aplicar" do rodapé — o
        # botão verde, que é o gesto que ela usa para fechar a edição:
        #
        #   *"talvez fosse interessante isso aparecer somente quando clicarmos
        #    no botão final em aplicar, o botão verde — dessa forma eu posso
        #    passar em todas as abas e isso entra na alteração do perfil ativo"*
        #
        # O clique só MARCA. É o que desfaz o defeito 2 da OITO-DEFEITOS-01 (a
        # máscara perguntando a cada clique): sem aplicação não há o que
        # perguntar, e a pergunta passa a existir uma vez só, onde a mudança
        # sai. E é o que desfaz o 8: a caixa deixa de misturar o que É com o que
        # VAI SER.
        #
        # O `_home_guard` continua indispensável e não foi substituído por isto:
        # ele impede que o `set_active_id` do próprio `_render_home` entre aqui
        # como se fosse clique dela — o que gravaria uma "pendência" igual ao
        # vigente a cada 2 segundos.
        marcar_escolha(self, "modo", mode_id)

    def _on_home_flavor_changed(self, selector: Any) -> None:
        flavor_id = selector.get_active_id()
        if getattr(self, "_home_guard", False) or not flavor_id:
            return
        # O gate lê o seletor de MODO, que com pendência mostra a escolha dela:
        # quem marcou "Controlar o PC" e ainda não aplicou não está escolhendo
        # máscara nenhuma — a máscara só existe dentro de "Jogar pelo Hefesto".
        mode = self._home_mode_selector.get_active_id()
        if mode != "gamepad":
            return
        # AGORA-E-DEPOIS-01: idem ao modo — aqui saíam o `gamepad.emulation.set`
        # e o `_perguntar_antes_de_relancar`. A pergunta não sumiu: ela migrou
        # para o "Aplicar" (`footer_actions._aplicar_escolha_pendente`), onde a
        # decisão dela está COMPLETA — modo e máscara escolhidos — em vez de
        # interromper no meio da escolha.
        #
        # PONTE-NA-TELA-01 (19/08/2026), a metade que este handler NÃO faz mais:
        # a cura contra o toast que dizia "O jogo agora vê: Xbox 360" sobre uma
        # troca RECUSADA nasceu aqui, no `_done` deste IPC — que já não mora
        # nesta aba. Ela não se perdeu: virou as funções puras
        # `desfecho_da_troca`/`toast_da_troca_de_mascara`, publicadas no
        # `__all__` para quem HOJE tem a resposta do daemon na mão (o "Aplicar"
        # do rodapé) ler o desfecho em vez de presumir sucesso do `status: "ok"`
        # — que é o mesmo para "apliquei", "já estava" e "recusei". Enquanto o
        # rodapé não as chamar, quem conta a verdade na tela é a linha de
        # divergência, que compara a escolha dela com a máscara do aparelho a
        # cada tique.
        marcar_escolha(self, "mascara", flavor_id)

    def _on_home_autoswitch_lock_toggled(self, check: Any) -> None:
        """FEAT-AUTOSWITCH-LOCK-01: liga/desliga o cadeado da troca automática.

        Guard `_home_guard`: o `_render_home` chama `set_active` para refletir o
        daemon, e isso emite "toggled" — sem o guard, cada tick reenviaria o IPC.
        """
        if getattr(self, "_home_guard", False):
            return
        from hefesto_dualsense4unix.app import ipc_bridge

        desejado = bool(check.get_active())

        def _fim(resultado: Any) -> bool:
            # O daemon devolve o estado efetivo; se veio None (offline), a
            # próxima renderização reconverge com o estado real.
            if resultado is None:
                self._status_toast(
                    # «cadeado» era o segundo nome da caixa que o rótulo ao
                    # lado chama de «Trava» — A3-022, 11/09/2026. A gêmea é
                    # `a01_jogar.CADEADO_RECUSA`.
                    "home", "O Hefesto está desligado: a trava não foi aplicada."
                )
            else:
                self._status_toast(
                    "home",
                    "Troca automática de perfil CONGELADA — o perfil que você "
                    "escolheu fica." if resultado else
                    "Troca automática de perfil LIBERADA — o Hefesto volta a "
                    "escolher o perfil ao abrir cada jogo.",
                )
            return False

        ipc_bridge.run_in_thread(
            lambda: ipc_bridge.autoswitch_lock_set(desejado), on_success=_fim
        )

    def _on_home_reconciliar_clicked(self, _button: object) -> None:
        """"Reconciliar jogadores": ``coop.sync`` e, em seguida, ``identity.renumber``.

        COOP-SEM-INTERRUPTOR-01, entrega 5 (06/08/2026). NOTA DATADA: até aqui
        este botão se chamava "Renumerar agora" e disparava um método só. Ele
        herdou o gesto de recuperação que morreu com o botão "Preparar co-op" —
        o ciclo FORÇADO do co-op, que é o único capaz de trazer de volta o
        jogador cujo grab foi recusado ou cujo vpad morreu sem que /dev/input
        mudasse (COOP-QUE-NÃO-DESMONTA-01).

        Os dois passos são ENCADEADOS, não paralelos, e a ordem é a entrega:
        renumerar antes de reconciliar compactaria uma mesa que ainda não está
        completa. O `coop.sync` é quem reporta a falha de IPC (é o passo que
        responde "meus jogadores voltaram?"); a recusa do `identity.renumber`
        com jogo aberto NÃO vira erro — com os jogadores já de pé seria a
        interface mentindo, a mesma regra do ``reported_step_index``.

        Contrato fixado com o daemon: ``coop.sync {}`` ->
        ``{status, players, active}``; ``identity.renumber {}`` ->
        ``{ok: true, renumbered: {uniq: slot}}`` | ``{ok: false, reason}``.
        """

        def _sync_ok(resultado_sync: Any) -> bool:
            jogadores = (
                resultado_sync.get("players")
                if isinstance(resultado_sync, dict)
                else None
            )

            def _renumber_ok(resultado: Any) -> bool:
                self._status_toast("home", reconciliar_toast(jogadores, resultado))
                self._refresh_home_tab()
                return False

            def _renumber_fail(_exc: Exception) -> bool:
                # O acabamento falhou, a reconciliação não: o toast diz os dois.
                self._status_toast("home", reconciliar_toast(jogadores, None))
                self._refresh_home_tab()
                return False

            call_async(
                "identity.renumber",
                {},
                _renumber_ok,
                _renumber_fail,
                timeout_s=_MODE_IPC_TIMEOUT_S,
            )
            return False

        def _sync_fail(_exc: Exception) -> bool:
            self._status_toast(
                "home",
                "Não consegui reconciliar — o Hefesto pode estar desligado.",
            )
            return False

        call_async("coop.sync", {}, _sync_ok, _sync_fail, timeout_s=_MODE_IPC_TIMEOUT_S)

    def _on_home_power_clicked(self, button: object) -> None:
        """Dispatcher do botão único de energia da aba Início (ONDA-U, U1).

        Offline: reusa o MESMO caminho de ``on_daemon_start``
        (``DaemonActionsMixin`` — ``systemctl --user start`` em thread
        worker, com toast e reset do flag ``_user_stopped_daemon``) — nada de
        duplicar a lógica de subir o daemon. ``getattr`` defensivo (mesmo
        padrão de ``_edit_uniq`` em ``lightbar_actions``): os dois mixins só
        convivem de fato na instância composta (``HefestoApp``), nunca
        isolados nos testes. Online: mantém o fluxo de confirmação existente
        (``_on_home_shutdown_clicked``). O estado vem de ``self._home_offline``,
        mantido pelo ``_render_home``.
        """
        if getattr(self, "_home_offline", False):
            start = getattr(self, "on_daemon_start", None)
            if callable(start):
                start(button)
            return
        self._on_home_shutdown_clicked(button)

    def _on_home_shutdown_clicked(self, _button: object) -> None:
        """Desliga o daemon DE VERDADE (com confirmação não-bloqueante)."""
        from gi.repository import Gtk

        window = self._get("main_window")
        dialog = Gtk.MessageDialog(
            transient_for=window,
            modal=True,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.YES_NO,
            text="Desligar o Hefesto?",
        )
        # GUI-05/P5: sem a classe de tema o diálogo herdava o claro do sistema
        # (precedente: gui_dialogs._apply_app_theme).
        with contextlib.suppress(Exception):
            dialog.get_style_context().add_class("hefesto-dualsense4unix-window")
        dialog.format_secondary_text(
            "O controle continua funcionando nos jogos, mas sem luzes, sem "
            "gatilhos e sem os seus ajustes.\n"
            "Esta janela continua aberta e NÃO liga o Hefesto de novo sozinha "
            # ONDA-U (U1): "Ligar o Hefesto" agora é o MESMO botão desta aba
            # (toggle in-place) — o aviso não manda mais pra aba Sistema.
            "— para ligar de novo, clique em \"Ligar o Hefesto\" aqui mesmo, "
            "nesta aba."
        )

        def _on_response(dlg: Any, response: int) -> None:
            dlg.destroy()
            if response != Gtk.ResponseType.YES:
                return
            # FEAT-GUI-HOME-TAB-01: o ensure_daemon_running respeita este flag —
            # sem ele, reabrir/atualizar a GUI ressuscitava o daemon parado.
            self._user_stopped_daemon = True

            def _worker_ok(result: Any) -> bool:
                # BUG-HOME-SHUTDOWN-FALSE-OK-01: systemctl com rc!=0 (sem
                # sessão systemd, daemon avulso) NÃO desligou nada — o toast
                # não pode mentir nem armar o _user_stopped_daemon à toa.
                rc = getattr(result, "returncode", 1)
                if rc == 0:
                    self._status_toast(
                        "home", "Hefesto desligado — controle no modo puro do Linux"
                    )
                else:
                    self._user_stopped_daemon = False
                    err = (getattr(result, "stderr", b"") or b"").decode(
                        "utf-8", "replace"
                    ).strip()
                    logger.warning("home_shutdown_falhou", erro=err)
                    self._status_toast(
                        "home",
                        "Não consegui desligar o Hefesto — tente pela aba "
                        "Sistema.",
                    )
                self._refresh_home_tab()
                return False

            from hefesto_dualsense4unix.app.ipc_bridge import run_in_thread

            def _stop() -> Any:
                import subprocess

                return subprocess.run(
                    ["systemctl", "--user", "stop", "hefesto-dualsense4unix.service"],
                    capture_output=True,
                    timeout=10,
                    check=False,
                )

            run_in_thread(_stop, _worker_ok, lambda _e: False)

        dialog.connect("response", _on_response)
        # DIALOGO-QUE-MATA-A-JANELA-01, segunda metade (06/08/2026): um
        # `dialog.show()` cru num diálogo `modal=True` instala o grab do GTK e,
        # se a janela não chegar ao servidor, prende a janela dela inteira —
        # clique, tecla e o "X" do gerenciador, os três. MEDIDO por verificação
        # adversarial (0/0/0 contra 2/1/1 no controle). Não bloquear NÃO salva:
        # quem prende é a modalidade, não o laço.
        from hefesto_dualsense4unix.app import gui_dialogs as _gd

        _gd.mostrar_dialogo_assincrono(dialog, nome="home_desligar_hefesto")


__all__ = [
    "ABA_INICIO",
    "DESFECHO_APLICADO",
    "DESFECHO_BLOQUEADO",
    "DESFECHO_FALHOU",
    "DESFECHO_INCERTO",
    "DESFECHO_JA_ESTAVA",
    "DIVERGENCIA_DO_PERFIL_PREFIXO",
    "DIVERGENCIA_PREFIXO",
    "FONTE_GESTO_DELA",
    "FONTE_PERFIL",
    "HOME_POLL_INTERVAL_MS",
    "PALAVRA_DE_TRANSPORTE_DESCONHECIDO",
    "PONTE_PREFIXO",
    "RECONCILIAR_JOGO_ABERTO_TEXT",
    "RECONCILIAR_LABEL",
    "TEXTO_DESKTOP_SEM_MOUSE",
    "TEXTO_DESKTOP_SEM_MOUSE_NEM_TECLADO",
    "TEXTO_DESKTOP_SEM_TECLADO",
    "TEXTO_DETECTOR_CEGO",
    "TEXTO_EM_PAUSA",
    "VPAD_DEGRADED_TEXT",
    "WRAPPER_MISSING_TEXT",
    "HomeActionsMixin",
    "appid_do_jogo_em_foco",
    "aviso_do_wrapper",
    "controles_bt_frageis",
    "controles_na_mesa",
    "desfecho_da_troca",
    "ela_ja_respondeu_sobre",
    "externos_na_mesa",
    "id_da_pagina",
    "id_da_pagina_corrente",
    "jogadores_degradados",
    "jogo_com_autoridade",
    "lembrar_mascara_recusada",
    "mascara_divergente_do_daemon",
    "mascara_do_aparelho",
    "mascara_viva",
    "palavra_do_transporte",
    "reconciliar_toast",
    "texto_coop_degradado",
    "texto_da_divergencia",
    "texto_da_pausa",
    "texto_da_ponte",
    "texto_do_cadeado_cego",
    "texto_do_desktop_sem_emulacao",
    "texto_do_radio_fragil",
    "texto_native_bt_fragil",
    "toast_da_troca_de_mascara",
    "vpad_degradation_text",
    "wrapper_banner_text",
]


def aviso_de_opt_out_antigo(
    state: dict[str, Any] | None, *, opt_out: bool, conectados: int
) -> str | None:
    """O produto está inerte por uma escolha ANTIGA dela. ``None`` = nada a dizer.

    O-DESLIGADO-DE-ONTEM-01 (10/08/2026). Ela: *"o touchpad não tá funcionando e
    o giroscópio não funciona também e se tão no modo nativo ou hefesto dualsense,
    deveriam funcionar por default"*.

    O QUE FOI MEDIDO na máquina dela, com o controle no cabo e 85 % de bateria:

        native_mode: False | emulacao: False | vpads vivos: 0 | perfil: nenhum
        ~/.config/hefesto-dualsense4unix/gamepad_disabled.flag  ->  09/08 23:50

    O flag é opt-out **explícito e permanente** — o daemon o respeita a cada
    boot e diz por quê a cada dois segundos no journal
    (``motivo=desligada_de_proposito``). É a regra R-07, e ela está certa: só o
    gesto manual escreve preferência em disco, e uma automação não pode desfazer
    o que a dona mandou.

    O QUE ESTAVA ERRADO era o silêncio, e o preço dele foi grande: sem gamepad
    virtual não há por onde o giroscópio chegar ao jogo, e ela passou a noite
    concluindo que o **produto** estava quebrado. O que a tela mostrava —
    "Controlar o PC" — é a verdade, e é insuficiente: diz o QUE está valendo e
    não que isso veio de uma decisão de ontem que continua valendo hoje.

    Some no instante em que ela troca de modo, e não reaparece enquanto o gesto
    novo estiver de pé: é aviso de estado, nunca um pedido repetido.

    Sem controle na mesa devolve ``None``: aí não há nada para atravessar, e o
    aviso seria ruído sobre um problema que não existe agora.
    """
    if not isinstance(state, dict) or not opt_out or conectados < 1:
        return None
    if state.get("native_mode"):
        return None
    gamepad = state.get("gamepad_emulation")
    if isinstance(gamepad, dict) and gamepad.get("enabled"):
        return None
    return (
        "O controle está em “Controlar o PC” porque a emulação foi desligada "
        "numa sessão anterior, e essa escolha vale até você mudá-la. Enquanto "
        "estiver assim, o giroscópio e a vibração não chegam a jogo nenhum — "
        "escolha “Jogar pelo Hefesto” ou “Conexão Nativa (Sony)” aqui em cima."
    )
