"""Handlers JSON-RPC do `IpcServer` (AUDIT-FINDING-IPC-SERVER-SPLIT-01).

Separado de `ipc_server.py` para manter o dispatcher de IO enxuto (<500 LOC)
e concentrar a lógica de cada método em um único lugar. Exposto como mixin
`IpcHandlersMixin` — `IpcServer` herda dele e o dispatcher continua
registrando os handlers em `__post_init__` via `self._handle_*`.

Helper `DraftApplier` extrai as 4 seções do `profile.apply_draft` (leds,
triggers, rumble, mouse) em métodos isolados, reduzindo o tamanho do handler
orquestrador para muito abaixo do limite de 100 LOC por método.
"""
from __future__ import annotations

import asyncio
import contextlib
import inspect
import json
import os
import time
from collections.abc import Callable
from dataclasses import asdict, replace
from typing import TYPE_CHECKING, Any, Literal, cast

from hefesto_dualsense4unix.core import escritor_cru as _escritor_cru
from hefesto_dualsense4unix.core.trigger_effects import build_from_name
from hefesto_dualsense4unix.core.trigger_effects import off as trigger_off
from hefesto_dualsense4unix.daemon.ipc_draft_applier import DraftApplier
from hefesto_dualsense4unix.daemon.ipc_rumble_policy import (
    apply_rumble_policy,
    uniq_do_alvo_de_output,
)
from hefesto_dualsense4unix.daemon.subsystems import recado_do_microfone
from hefesto_dualsense4unix.integrations import sinal_da_barra as _sinal_da_barra
from hefesto_dualsense4unix.integrations.no_do_vpad import (
    NO_DESCONHECIDO,
    no_ainda_vale,
    resolver_no_do_vpad,
)
from hefesto_dualsense4unix.profiles.schema import (
    MOTOR_PCT_PADRAO,
    RUMBLE_CUSTOM_MULT_MAX,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger


def _config_que_viaja(cfg: object) -> dict[str, Any]:
    """`asdict(cfg)` sem os campos que não atravessam JSON.

    DEFEITO VIVO, achado em 03/09/2026 lendo o journal do daemon dela:

        ipc_client_error  err='Object of type function is not JSON serializable'

    `daemon.reload` FAZIA O TRABALHO — `reload_config` roda, a config nova
    vale — e a resposta NUNCA CHEGAVA: o `asdict` do `DaemonConfig` arrasta o
    `orcamento_da_mesa`, que em runtime é uma `lambda` que o daemon injeta, e
    `json.dumps` explode em cima dela. O cliente fica pendurado até o timeout, e
    o daemon cospe um traceback de 40 linhas no journal.

    **O PIOR DESFECHO NÃO É O ERRO — É O TRABALHO FEITO SEM RESPOSTA.** Quem
    chama não sabe se recarregou; quem tenta de novo recarrega duas vezes.

    POR QUE NÃO SE LISTA O CAMPO A EXCLUIR: uma lista de nomes envelheceria no
    dia em que o `DaemonConfig` ganhasse o oitavo applier — e envelheceria em
    silêncio, porque só o journal acusaria. Aqui se PERGUNTA ao `json`: o que
    ele não sabe serializar não viaja, e o nome do campo sai no lugar com a
    marca, para quem lê a resposta saber que algo ficou de fora e o quê.
    """
    fora: dict[str, Any] = {}
    for chave, valor in asdict(cfg).items():  # type: ignore[call-overload]
        try:
            json.dumps(valor)
        except (TypeError, ValueError):
            fora[chave] = "<não viaja por IPC>"
            continue
        fora[chave] = valor
    return fora


def _caminho_publicado(daemon: object) -> str | None:
    """O MODO de pé, na forma que a tela lê — MODO-DE-CONEXAO-01, 13/09/2026.

    O escolhido (`config.gamepad_caminho`) ou, sem escolha, o de fábrica
    (`dualsense`, CAMINHO-CONTAGIO-01). ``None`` só sem config legível (um
    daemon dublado sem nada).

    NOTA DATADA — 27/09/2026 (O-MODO-XBOX-NAO-E-QUEDA-02): sem escolha, isto
    publicava o caminho que sai da máscara do pad do P1. Com o cartão do P1 em
    Xbox e os outros três em DualSense no `uhid`, o chip de modo dizia «Xbox»
    para a mesa inteira. O modo, a máscara e a conexão são três eixos: a
    máscara de cada controle sai em `por_aparelho`, e o modo não se deduz dela.
    """
    from hefesto_dualsense4unix.integrations.virtual_pad import (
        CAMINHO_DUALSENSE,
        normalizar_caminho,
    )

    cfg = getattr(daemon, "config", None)
    if cfg is None:
        return None
    return normalizar_caminho(getattr(cfg, "gamepad_caminho", None)) or CAMINHO_DUALSENSE


def _mascaras_por_aparelho(handlers: object) -> dict[str, str]:
    """`{uniq: máscara efetiva}` para cada controle conectado agora.

    MASCARA-NA-TELA-01, 03/09/2026 — o pedido é dela: *"é uma máscara por
    controle. Mesmo caso do anterior."*

    O REGISTRO JÁ EXISTIA. `external_mask.mascara_efetiva` decide desde
    15/08/2026 (MÁSCARA-POR-JOGADOR-01, decisão dela) e é consultada na criação
    de todo gamepad virtual; os três degraus do daemon que faltavam —
    `virtual_pad`, `coop` e `gamepad` — fecharam em 29/08. **O que nunca
    chegou foi a TELA:** `mesa_viva` lia o `flavor` da SESSÃO e escrevia o
    mesmo valor nos quatro cartões, então a escolha por aparelho vivia no disco
    e não aparecia em lugar nenhum.

    A HERANÇA NÃO SE REESCREVE AQUI: quem não tem escolha registrada recebe a
    máscara da sessão, e é `mascara_efetiva` quem diz isso. Repetir a regra
    neste arquivo faria duas verdades sobre o mesmo fato — e a daqui
    envelheceria no dia em que a herança mudasse.

    NUNCA LEVANTA. Um registro que não abre não pode derrubar o `state_full`
    inteiro: sem ele a tela mostra a máscara da sessão, que é o comportamento
    de antes deste campo existir.
    """
    fora: dict[str, str] = {}
    try:
        from hefesto_dualsense4unix.daemon.subsystems.external_mask import (
            mascara_efetiva,
        )

        daemon_cfg = getattr(getattr(handlers, "daemon", None), "config", None)
        da_sessao = str(getattr(daemon_cfg, "gamepad_flavor", "dualsense"))
        describe = getattr(getattr(handlers, "controller", None),
                           "describe_controllers", None)
        if not callable(describe):
            return fora
        for entrada in describe() or ():
            if not isinstance(entrada, dict) or not entrada.get("connected"):
                continue
            uniq = str(entrada.get("uniq") or "")
            if not uniq:
                continue
            fora[uniq] = str(mascara_efetiva(uniq, da_sessao))
    except Exception:  # pragma: no cover - defesa; ver a docstring
        return fora
    return fora


if TYPE_CHECKING:
    from hefesto_dualsense4unix.core.controller import IController
    from hefesto_dualsense4unix.daemon.protocols import DaemonProtocol, GravaOModo
    from hefesto_dualsense4unix.daemon.state_store import StateStore


def _porta_que_grava(origem: str) -> GravaOModo:
    """A porta que o setter do modo recebe: ``"ipc"`` para o pedido à mão.

    O-MODO-SE-GRAVA-ONDE-ELE-MUDA-01 (29/09/2026). Todo pedido pelo socket é
    da porta ``"ipc"`` — a janela, a bandeja e a linha de comando —, e só o
    que DIZ ``origin: "manual"`` é escolha dela: o silêncio é reconciliação
    (ORIGEM-QUE-MENTE-01) e não grava perfil nenhum.
    """
    return "ipc" if origem == "manual" else False


def origem_do_pedido(params: dict[str, Any] | None) -> Literal["manual", "profile"]:
    """A origem declarada pelo cliente. Silêncio = automático, nunca "manual".

    ORIGEM-QUE-MENTE-01 (08/08/2026). Os setters do daemon tinham `origin`
    com default `"manual"`, e o protocolo IPC não expunha o campo — então o
    daemon lia a AUSÊNCIA de informação como a mão dela, e um cliente que
    apenas reconciliava estado era promovido a gesto humano.

    O custo, MEDIDO: com o Ficticio07 aberto e marcado na allowlist do Steam
    Input, isso furou o portão JOGO-01 (`gamepad.py`, `if origin != "manual"`),
    devolveu o gamepad virtual com o grab e o esconde-esconde pulados, e o jogo
    passou a ver o controle físico E o virtual. Ela fotografou um "Jogador 3"
    fantasma. Ver JOGADOR-3-FANTASMA-01.

    A regra aqui é assimétrica de propósito, e é a inversão do default antigo:
    **"manual" só quando o cliente DIZ que é manual.** Errar para "profile"
    custa, no pior caso, um gesto dela que não fura o portão — e o produto lhe
    diz por quê. Errar para "manual", como antes, custa o controle dela no meio
    da partida.
    """
    bruto = (params or {}).get("origin")
    if bruto is None:
        return "profile"
    if bruto not in ("manual", "profile"):
        raise ValueError("'origin' precisa ser 'manual' ou 'profile'")
    return cast('Literal["manual", "profile"]', bruto)


logger = get_logger(__name__)


def _as_str_or_none(value: Any) -> str | None:
    """Normaliza campos informativos do state_full para str | None.

    Blindagem de serialização: com daemon/controller dublados em teste
    (MagicMock), um getattr devolve um mock — que estoura no json.dumps do
    servidor. Só strings reais passam; o resto vira None.
    """
    return value if isinstance(value, str) else None


#: STATUS-01: TTL (s) da leitura sysfs por nó LED no enriquecimento do
#: `state_full`. O tick da GUI é 10 Hz (`LIVE_POLL_INTERVAL_MS=100`) e
#: `multi_intensity`/`brightness` são I/O de arquivo — sem o cache seriam até
#: 20 opens/s POR CONTROLE. Cor de lightbar com 1 s de frescor é imperceptível.
_LIGHTBAR_READ_TTL_SEC = 1.0

#: Fix cross-cutting U x G/HANG-01 (2026-07-20, MEDIUM): teto (s) para
#: `identity.renumber` adquirir os `RLock` de instância de
#: `lock_for_renumber`. O MESMO lock é tomado por `ExternalLedSync.tick()`
#: (via `sync_connected`→`_save_locked`, I/O de disco) rodando no pool
#: dedicado `hefesto-ext` sob `EXTERNAL_TICK_TIMEOUT_SEC` — se aquele worker
#: travar segurando o lock, um `acquire()` sem teto aqui bloquearia o ÚNICO
#: event loop do daemon para sempre (zero read_state, zero rumble, zero
#: watchdog), a mesma classe de incidente que HANG-01 foi desenhado para
#: conter. `asyncio.wait_for` devolve erro ao IPC em vez de pendurar o loop.
_IDENTITY_RENUMBER_LOCK_TIMEOUT_SEC = 5.0

#: COOP-SEM-INTERRUPTOR-01 (06/08/2026): a razão que o `coop.set` devolve a
#: quem pede para DESLIGAR o co-op. Texto único, e é dela: *"se eu conecto 4
#: controles no PC eu espero, com 4 pessoas jogando, que cada um controle o
#: próprio personagem. Ninguém esperaria controlar o mesmo personagem com cada
#: controle."* Fica aqui, e não em `subsystems/coop.py`, porque é POLÍTICA da
#: superfície de comando — o mecanismo (grab, vpad por jogador, player-LED)
#: não mudou uma linha.
COOP_SEMPRE_LIGADO_MOTIVO = (
    "o co-op local é sempre ligado: cada controle conectado é um jogador. "
    "Para um controle de reserva, deixe-o desconectado."
)



def _pontes_confirmadas_seguro() -> dict[str, Any]:
    """As pontes confirmadas, e NUNCA uma exceção.

    O `state_full` é lido pela janela a cada tique; uma leitura de disco que
    levante aqui apagaria a aba inteira por causa de um perfil malformado. O
    padrão é o dos vizinhos deste arquivo: devolve vazio e segue.
    """
    try:
        from hefesto_dualsense4unix.profiles import manager as _pm

        fn = getattr(_pm, "pontes_confirmadas", None)
        if fn is None:
            return {}
        return dict(fn() or {})
    except Exception:
        return {}


class _RenumberAuthorityChangedError(Exception):
    """F3: um jogo abriu enquanto o renumber esperava os locks — abortar.

    Levantada por `_renumber_locked` (na thread do `to_thread`) quando a
    re-checagem de autoridade pós-acquire vê `display_authority == 'game'`.
    No caminho normal vira `{"ok": False, "reason": "sessao_de_jogo_aberta"}`;
    na thread-zumbi de um `lock_timeout` já respondido, morre silenciosa —
    que é exatamente o objetivo (o compact atrasado não roda).
    """


class _NumeroAlvoAusenteError(Exception):
    """PLAYER-01: pediram um número para um controle que não está na mesa.

    O número EXIBIDO só existe para quem está presente (NUM-01: é a
    colocação entre os presentes). Atribuir número a um ausente seria
    ressuscitar o defeito que a NUM-01 curou — um endereço desligado
    segurando um número e empurrando quem está jogando para cima. Vira
    ``{"ok": False, "reason": "controle_ausente"}``: falha VISÍVEL, nunca
    escrita silenciosa.
    """


class _NumeroForaDaMesaError(Exception):
    """PLAYER-01: pediram um número maior do que a quantidade de presentes.

    Carrega o teto real para a resposta poder dizê-lo (a janela pode ter
    desenhado quatro botões um instante antes de um controle cair). Vira
    ``{"ok": False, "reason": "numero_fora_da_mesa", "max": N}``.
    """

    def __init__(self, maximo: int) -> None:
        super().__init__(f"numero fora da mesa (max={maximo})")
        self.maximo = maximo


#: GUI-05 item 3: TTL (s) da leitura do marker `last_run` do wrapper no
#: `state_full` — leitura de arquivo, mesma justificativa do cache acima.
_WRAPPER_MARKER_TTL_SEC = 2.0

#: BG-02 (25/08/2026): TTL (s) das pontes confirmadas NO TIQUE do `state_full`.
#:
#: Aqui a leitura é a mais cara deste arquivo: `manager.pontes_confirmadas`
#: chama `load_all_profiles()`, que varre `profiles_dir()` e abre CADA `.json`
#: sob `FileLock`. Sem teto, publicar o carimbo no `state_full` significaria a
#: biblioteca inteira de perfis lida do disco 10 a 20 vezes por segundo dentro
#: do ÚNICO event loop do daemon — o preço que o `_LIGHTBAR_READ_TTL_SEC`
#: existe para não pagar, multiplicado pelo número de perfis dela.
#:
#: 5 s é folgado de propósito: o carimbo só muda quando um perfil é salvo ou
#: uma ponte é confirmada, e os dois são GESTO. Quem precisa da resposta exata
#: no instante seguinte ao gesto — a caixa do jogo na aba Perfis — continua
#: perguntando por `daemon.status`, que NÃO passa por este cache.
_PONTES_CONFIRMADAS_TTL_SEC = 5.0


# ---------------------------------------------------------------------------
# CONTROLE-QUE-NAO-ENTROU-01 (09/08/2026): o controle que está LIGADO e que o
# sistema não conseguiu entregar ao Hefesto.
#
# Medido na máquina dela em 09/08: dois DualSense ligados e pareados, e a
# janela mostrava UM. O driver do kernel abortou o segundo na probe
# (`probe with driver playstation failed`) — e um controle assim conecta no
# rádio, acende a luz do próprio firmware e NÃO tem hidraw, nem nó de LED, nem
# dispositivo de entrada. Como `describe_controllers` devolve uma entrada por
# HANDLE ABERTO, ele simplesmente não existe para nós; a aba Início chegava a
# escrever "Nenhum controle conectado." para um controle ligado e pareado.
#
# Ele NÃO é um controle desconectado (está no rádio) e NÃO é um externo (não
# tem `/dev/input` para o inventário de externos enumerar): é um TERCEIRO
# estado, e era ele que o produto não sabia representar.
#
# A REGRA É DE UM DONO SÓ, e o dono é `scripts/bt_rebind_orphans.sh` — a cura
# que roda de 2 em 2 minutos pela vigia `bt_health_watchdog.sh`. O que está
# aqui é a MESMA leitura, para EXIBIR o que aquele script vai tentar curar; se
# os dois discordarem, a janela promete uma cura que não vem. É por isso que o
# teste desta leva confere estas três constantes contra o texto do script.
# ---------------------------------------------------------------------------

#: Onde o kernel lista os devices HID. Parametrizável só como COSTURA DE
#: TESTE (a suíte aponta para um diretório temporário) — em produção o default
#: é o que vale, exatamente como no script.
_HID_DEVICES_DIR = "/sys/bus/hid/devices"

#: Barramento 0005 = Bluetooth. É o único onde a contenção de probe medida
#: acontece, e é o que exclui por construção o gamepad virtual do próprio
#: Hefesto, que nasce por uhid no barramento 0003.
_HID_ORFAO_BUS = "0005"

#: Vendor 054C = Sony — o dono é o driver `playstation`. Device órfão de
#: qualquer outro fabricante é problema de outra pessoa, e o script não o toca.
_HID_ORFAO_VID = "054C"

#: TTL (s) da varredura do sysfs no `state_full`. O tick da GUI é 10 Hz e este
#: é um fato que muda por gesto humano (ligar/desligar controle) — sem o cache
#: seriam 10 `listdir` por segundo para responder a mesma pergunta. Mesmo
#: padrão e mesmo número do cache do marker do wrapper, logo acima.
_HID_ORFAOS_TTL_SEC = 2.0

#: QUEM-SEGURA-O-NOSSO-NO-01: TTL (s) da varredura de `/sys/class/input` que
#: resolve `evdev`/`hidraw` de cada vpad, e só SEM o dono do evento armado (a
#: janela, a CLI, a suíte). No daemon, a resposta vale até um nó nascer ou
#: sumir (O-REPOUSO-ESPERA-O-EVENTO-01, família 1): com este TTL e a bandeja
#: perguntando a cada 3 s, toda pergunta varria tudo de novo. Nos dois
#: caminhos o cache é re-conferido a cada leitura por `no_ainda_vale`, um
#: `stat` que não abre nada: o evento (ou o TTL) cobre o nó que APARECEU, e o
#: `stat` cobre o nó que MUDOU de inode.
_NO_DO_VPAD_TTL_SEC = 2.0


def _e_dualsense_por_bluetooth(id_do_device: str) -> bool:
    """O nome do diretório é ``BUS:VID:PID.INSTANCIA`` — ex. ``0005:054C:0CE6.000F``.

    Mesmo `_e_candidato` do `bt_rebind_orphans.sh`, traduzido: barramento
    Bluetooth **e** vendor Sony. O `upper()` no vendor repete o `tr a-f A-F`
    do script — o kernel escreve em maiúsculas, mas a comparação não pode
    depender disso.
    """
    partes = id_do_device.split(":")
    if len(partes) < 3:
        return False
    return partes[0] == _HID_ORFAO_BUS and partes[1].upper() == _HID_ORFAO_VID


def dualsense_sem_driver(devices_dir: str | None = None) -> list[str]:
    """Os DualSense presentes no sistema e SEM driver — a lista de ids do sysfs.

    O critério é o do `bt_rebind_orphans.sh`, e é cirúrgico: **órfão é o que
    NÃO tem o symlink `driver`**. Um controle que perdeu a probe fica em
    `/sys/bus/hid/devices` sem `driver`, e por isso sem hidraw, sem input, sem
    LED e sem bateria — invisível para todo o resto do produto.

    ``devices_dir=None`` resolve `_HID_DEVICES_DIR` **na hora da chamada**, e
    não no `def`: assim a constante do módulo continua sendo o único lugar
    onde o caminho está escrito, e a suíte a troca por um diretório temporário
    sem precisar mexer no default da função.

    Devolve lista vazia quando o diretório não existe ou não pode ser lido:
    este caminho roda dentro do `state_full`, e um `OSError` aqui derrubaria a
    aba Status inteira por causa da linha menos importante dela.
    """
    alvo = devices_dir if devices_dir is not None else _HID_DEVICES_DIR
    try:
        entradas = sorted(os.listdir(alvo))
    except OSError:
        return []
    achados: list[str] = []
    for id_do_device in entradas:
        # `os.path.exists` e não `lexists`: o `[[ -e ]]` do script SEGUE o
        # symlink, e as duas leituras têm de dizer a mesma coisa.
        if os.path.exists(os.path.join(alvo, id_do_device, "driver")):
            continue  # tem driver: o sistema o adotou, nada a dizer
        if _e_dualsense_por_bluetooth(id_do_device):
            achados.append(id_do_device)
    return achados


def _visto_ha_s(vp: Any) -> dict[str, float]:
    """O ``visto_ha_s`` do vpad, saneado para o payload de IPC.

    PAINEL-DA-VERDADE-01/E1. O `getattr` com default existe pelo motivo de
    sempre neste arquivo: o vpad pode ser um `uinput` (que não tem hidraw e
    portanto não tem o que carimbar) ou um dublê de teste — e o `state_full`
    nunca pode morrer por causa de um campo de telemetria.

    Os valores são forçados a `float` e os não-numéricos caem fora: o payload
    vira JSON, e um valor exótico aqui derrubaria a serialização inteira por
    causa da linha menos importante dela.
    """
    cru = getattr(vp, "visto_ha_s", None)
    if not isinstance(cru, dict):
        return {}
    return {
        str(k): float(v)
        for k, v in cru.items()
        if isinstance(v, (int, float)) and not isinstance(v, bool)
    }


def _audio_do_jogo_amostra(vp: Any) -> dict[str, int] | None:
    """A amostra de áudio do vpad, saneada para o payload de IPC.

    PARIDADE-SONY-01 — o dado que destranca a E2: quais dos quatro bytes de
    `common[4..7]` o jogo escreveu, e com que valores.

    Mesmas duas defesas do `_visto_ha_s` logo acima, e pelos mesmos motivos: o
    vpad pode ser um `uinput` (sem hidraw, nada a amostrar) ou um dublê de
    teste, e o `state_full` não pode morrer pela linha menos importante dele.
    Valores exóticos caem fora antes de virarem JSON.
    """
    cru = getattr(vp, "audio_do_jogo_amostra", None)
    if not isinstance(cru, dict):
        return None
    return {
        str(k): int(v)
        for k, v in cru.items()
        if isinstance(v, (int, float)) and not isinstance(v, bool)
    }


def _par_de_motores(cru: Any) -> list[int] | None:
    """Um par (weak, strong) do vpad saneado para o payload, ou None.

    RUMBLE-QUE-NAO-SE-SENTE-01. Mesmas defesas dos dois helpers acima: o vpad
    pode ser um `uinput` (que não tem esta propriedade) ou um dublê de teste
    devolvendo `MagicMock`, e o `state_full` não pode morrer por causa de uma
    linha de diagnóstico. Sai como `list` porque JSON não tem tupla — e o
    consumidor (aba Rumble) já trata os dois casos.
    """
    if not isinstance(cru, tuple) or len(cru) != 2:
        return None
    if not all(isinstance(v, int) and not isinstance(v, bool) for v in cru):
        return None
    return [int(cru[0]), int(cru[1])]


def _contador_do_vpad(vp: Any, nome: str) -> int:
    """Um contador cumulativo do vpad, com tipagem ESTRITA; 0 quando não há.

    ORFAOS-QUE-VOLTAM-01. Os contadores vizinhos usam ``int(getattr(...) or 0)``
    e isso basta para eles, porque um número a mais num diagnóstico só engana
    quem está lendo o log. Estes dois não: ``motion_forwards`` decide a FRASE
    do card (é ele que separa "o giroscópio parou" de "nunca começou"), e
    ``int()`` de um `MagicMock` devolve **1** — um vpad dublado, ou um uinput
    que não tem a property, publicaria "já fluiu uma vez" e a tela diria
    "parou" num caminho que nunca existiu.

    A disciplina é a mesma que o `motion_streaming` deste payload já aplica, e
    pelo mesmo motivo escrito lá: um MagicMock nunca vira dado.
    """
    valor = getattr(vp, nome, 0)
    if isinstance(valor, bool) or not isinstance(valor, int):
        return 0
    return valor


def _idade_ou_none(cru: Any) -> float | None:
    """Uma idade em segundos saneada para o payload, ou None.

    MOTOR-QUE-NAO-SE-VE-01. `None` significa **nunca aconteceu**, e é
    diferente de `0.0`, que é "acabou de acontecer" — a mesma distinção que o
    `visto_ha_s` faz omitindo a categoria. Publicar zero para "nunca" apagaria
    a diferença e faria a tela dizer que os motores acabaram de girar num vpad
    que nunca vibrou.
    """
    if isinstance(cru, bool) or not isinstance(cru, (int, float)):
        return None
    return float(cru)


def _jack_do_vpad(vp: Any) -> dict[str, bool] | None:
    """O `jack` do vpad (fone/microfone/mudo) saneado para o payload, ou None.

    JACK-QUE-NAO-LIGOU-01. Mesmas defesas dos helpers acima: o vpad pode ser
    um `uinput` (que não tem report 0x01 e portanto não tem byte 53) ou um
    dublê devolvendo `MagicMock`, e o `state_full` não pode morrer por causa
    de uma linha de diagnóstico. `None` = este vpad não fala de jack.
    """
    cru = getattr(vp, "jack", None)
    if not isinstance(cru, dict):
        return None
    return {
        str(k): bool(v) for k, v in cru.items() if isinstance(v, bool)
    }


def _bateria_do_vpad(vp: Any) -> dict[str, Any] | None:
    """A bateria que o vpad ANUNCIA ao jogo, saneada para o payload, ou None.

    BATERIA-QUE-NAO-CHEGOU-01. Mesmas defesas do `_jack_do_vpad`: o vpad pode
    ser um `uinput` (que não tem report 0x01 nem byte 52) ou um dublê de teste
    devolvendo `MagicMock`, e o `state_full` não pode morrer por causa de uma
    linha de diagnóstico.

    `pct` é `None` quando o vpad está em `_STATUS_DESCONHECIDO` — o "não sei"
    honesto do byte, que é diferente de zero e não pode virar zero aqui: zero
    é bateria crítica, e "não sei" é justamente o estado que existe para não
    acender alerta nenhum.
    """
    cru = getattr(vp, "bateria_anunciada", None)
    if not isinstance(cru, tuple) or len(cru) != 2:
        return None
    pct, carregando = cru
    if pct is not None and (isinstance(pct, bool) or not isinstance(pct, int)):
        return None
    if not isinstance(carregando, bool):
        return None
    return {"pct": pct, "carregando": carregando}


def _amostra_de_descarte(cru: Any) -> dict[str, int] | None:
    """(flag0, flag1, flag2, weak, strong) do último descarte, nomeado.

    RUMBLE-QUE-NAO-SE-SENTE-01 — é o dado que diz QUAL codificação de vibração
    chegou sem o gate reconhecer. Vai nomeado, e não como lista de cinco
    números, porque quem vai ler isto numa madrugada precisa saber qual byte é
    qual sem abrir o código.
    """
    if not isinstance(cru, tuple) or len(cru) != 5:
        return None
    if not all(isinstance(v, int) and not isinstance(v, bool) for v in cru):
        return None
    nomes = ("flag0", "flag1", "flag2", "weak", "strong")
    return dict(zip(nomes, (int(v) for v in cru), strict=True))


def _anel_de_vibracao(cru: Any) -> list[dict[str, Any]] | None:
    """Os últimos reports de vibração do vpad, nomeados (QUEM ESCREVEU-01).

    Cada item vira ``{ha_s, flag0, flag1, flag2, weak, strong, ramo}``. É a
    prova que os contadores não dão: *quem* escreveu o report e *o quê*. O
    caso medido em 09/08 (``plays=4`` com força zero em todas) tem dois
    autores possíveis — o jogo pelo hidraw e o ``hid_playstation`` do kernel
    traduzindo force-feedback do nó evdev —, e só os bytes os separam.

    ``None`` quando o vpad não expõe o anel (backend uinput, dublê de teste):
    lista vazia diria "nada chegou", e "não sei" é outra coisa.
    """
    if not isinstance(cru, list):
        return None
    nomes = ("ha_s", "flag0", "flag1", "flag2", "weak", "strong", "ramo")
    itens: list[dict[str, Any]] = []
    for entrada in cru:
        if not isinstance(entrada, tuple) or len(entrada) != 7:
            return None
        *numeros, ramo = entrada
        if not isinstance(ramo, str):
            return None
        if not all(
            isinstance(v, (int, float)) and not isinstance(v, bool) for v in numeros
        ):
            return None
        itens.append(dict(zip(nomes, (*numeros, ramo), strict=True)))
    return itens


def _report_estranho(cru: Any) -> dict[str, int] | None:
    """(report_id, tamanho) do último output com envelope que não lemos."""
    if not isinstance(cru, tuple) or len(cru) != 2:
        return None
    if not all(isinstance(v, int) and not isinstance(v, bool) for v in cru):
        return None
    return {"report_id": int(cru[0]), "tamanho": int(cru[1])}


def _norm_uniq(value: Any) -> str | None:
    """MAC 12-hex normalizado de uma key/serial do backend, ou None.

    Mesma normalização + guarda de comprimento do `_key_to_uniq` do backend
    (uma key de fallback por path contém dígitos hex soltos e viraria um
    pseudo-MAC sem a guarda). Vive aqui para o handler casar as keys de
    `_sysfs`/`_sysfs_written` (serial com `:`) com o `uniq` do
    `describe_controllers` sem depender de método privado do backend.
    """
    if not isinstance(value, str):
        return None
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    normalized = norm_mac(value)
    if normalized is None or len(normalized) != 12:
        return None
    return normalized


def _rgb_or_none(value: Any) -> tuple[int, int, int] | None:
    """Coerção defensiva de um RGB vindo de backend/fake para tupla de ints."""
    if not isinstance(value, (tuple, list)) or len(value) != 3:
        return None
    try:
        return (int(value[0]), int(value[1]), int(value[2]))
    except (TypeError, ValueError):
        return None


def _numero_de_exibicao(entry: dict[str, Any]) -> int:
    """Número "Controle N" de UMA entrada de ``controllers``.

    MESA-CHEIA-11/E1. É a MESMA regra de
    `app/actions/base.numero_do_controle` (slot de sessão; sem slot, posição
    1-based): o slot é a identidade estável, e é o número que a janela imprime
    no título do card. A regra mora lá porque é da interface — e `base.py`
    importa `gi`, que o daemon não pode importar. Para que as duas cópias não
    divirjam existe portão: `test_mesa_cheia_11_a_janela_conta_quatro.py`
    compara as duas sobre o payload REAL de quatro controles, onde `player_slot`
    e `player` são listas DIFERENTES ([4,1,3,2] contra [1,2,3,4]) — foi essa
    medição que mostrou que a escolha do número importa.
    """
    slot = entry.get("player_slot")
    if isinstance(slot, int) and not isinstance(slot, bool):
        return slot
    indice = entry.get("index")
    if isinstance(indice, int) and not isinstance(indice, bool):
        return indice + 1
    return 1


def controles_bt_frageis(controllers: Any, *, native_mode: bool) -> list[int]:
    """Números dos controles frágeis por BT no Modo Nativo — função pura.

    MESA-CHEIA-11/E1, e o defeito que ela corrige é FALSO NEGATIVO: a flag
    olhava só o `transport` do PRIMÁRIO, então com o Controle 1 no cabo e os
    outros três no rádio o aviso **calava justamente para os três frágeis** —
    a situação de co-op mais comum, porque o primeiro plugado é o dela.

    Frágil é cada controle CONECTADO em ``transport == "bt"`` enquanto o Modo
    Nativo está ligado (fora do Modo Nativo não há fragilidade a avisar: o
    jogo vê o gamepad virtual, não o físico). Os números saem CRESCENTES, e
    não na ordem dos handles: quem lê a frase procura o card pelo número, e
    "Controles 3 e 2" faria ela varrer a fileira duas vezes.

    Devolve `[]` — e não levanta — para `controllers` ausente ou dublado: o
    handler roda com backends de teste e com o `describe_controllers` de um
    MagicMock, e um aviso de tela nunca pode derrubar o `state_full`.
    """
    if not native_mode or not isinstance(controllers, list):
        return []
    numeros: list[int] = []
    for entry in controllers:
        if not isinstance(entry, dict):
            continue
        if not entry.get("connected"):
            continue
        transporte = entry.get("transport")
        if not isinstance(transporte, str) or transporte.lower() != "bt":
            continue
        numero = _numero_de_exibicao(entry)
        if numero not in numeros:
            numeros.append(numero)
    return sorted(numeros)


# --- 8BIT-01: inventário de gamepads externos (opt-in do controller.list) ----

#: Orçamentos da sonda "quem segura o hidraw" (opcional e degradável): pgrep
#: com timeout curto e varredura de /proc/<pid>/fd com teto de tempo — o
#: estudo mediu ~6 ms para ~4600 fds, então 0.5 s é folga patológica. A sonda
#: roda na MESMA thread do inventário (nunca no event loop).
#:
#: ESCRITOR-CRU-01: os três números moram agora em `core/escritor_cru.py`
#: (`PGREP_TIMEOUT_S`, `ORCAMENTO_DA_VARREDURA_S`, `MAX_PIDS_DA_STEAM`), junto
#: com a sonda que os usa. Estes aliases ficam porque o número medido é o
#: mesmo e quem lia daqui não precisa saber que a casa mudou.
_HOLDERS_PGREP_TIMEOUT_SEC = _escritor_cru.PGREP_TIMEOUT_S
_HOLDERS_SCAN_BUDGET_SEC = _escritor_cru.ORCAMENTO_DA_VARREDURA_S
_HOLDERS_MAX_STEAM_PIDS = _escritor_cru.MAX_PIDS_DA_STEAM


def _steam_pids() -> list[int]:
    """PIDs do processo Steam via pgrep — padrões do `steam_running` canônico.

    ESCRITOR-CRU-01: a implementação MUDOU DE CASA para
    `core/escritor_cru.py`, e este nome ficou como porta (o inventário de
    externos e a suíte o conhecem). A razão de ter uma casa só é a de sempre:
    quando o vigia da lightbar passou a fazer a MESMA pergunta que o
    inventário de externos já fazia, duas cópias seriam duas verdades sobre
    quem segura o mesmo `/dev/hidrawN`.
    """
    from hefesto_dualsense4unix.core.escritor_cru import pids_da_steam

    return pids_da_steam()


def _steam_hidraw_holders() -> dict[str, list[int]]:
    """Mapa `/dev/hidrawN` -> PIDs do Steam que seguram o nó (8BIT-01).

    Sonda OPCIONAL e degradável, restrita aos PIDs do Steam (nunca
    `/proc/*/fd` de todos os processos) — funciona sem sudo para processos do
    mesmo usuário (readlink em /proc/<pid>/fd, provado ao vivo no estudo).
    Estourou o orçamento/permissão -> devolve o que tem; quem consome trata
    ausência como "não sondado", NUNCA como "ninguém segura". Lembrete de
    honestidade do sprint: fd aberto pelo Steam é estado NORMAL, não
    assinatura de conflito.

    ESCRITOR-CRU-01: o corpo mora em `core/escritor_cru.holders_de_hidraw`
    (ver `_steam_pids` acima). Aqui sem filtro de nós — o inventário quer
    TODOS os hidraw que a Steam segura, e é ele quem cruza com os seus.
    """
    from hefesto_dualsense4unix.core.escritor_cru import holders_de_hidraw

    return holders_de_hidraw()


def _external_inventory(
    dualsense_count: int = 0,
    slot_resolver: Callable[[str | None], int | None] | None = None,
) -> list[dict[str, Any]]:
    """Inventário de externos + sonda de holders — roda FORA do event loop.

    Composição síncrona chamada via `asyncio.to_thread` pelo
    `_handle_controller_list`: a enumeração evdev custa 10-40 ms
    (PERF-MULTI-CONTROLLER-01) e a sonda faz subprocess/readlink — nada disso
    pode bloquear o loop do daemon (congelaria o input no meio do jogo).

    O campo `holders` só aparece quando a sonda RODOU e achou o Steam
    segurando aquele hidraw ({"steam_pids": [...]}); sonda falha/vazia =
    campo ausente, sem erro (não é critério de aceite do 8BIT-01).

    CLONE-01 — o campo `identity` (:data:`EXTERNAL_IDENTITY_FIELD`) é
    SEMPRE carimbado: é a identidade de APARELHO com que o daemon numerou
    aquele controle, resolvida aqui (com o sysfs à mão) e levada pronta à
    GUI. Sem ela, dois clones Nintendo-class degradados no cabo — que o
    kernel entrega com o MESMO `uniq` sintético — eram indistinguíveis do
    outro lado do JSON-RPC: mesmo botão no seletor, mesmo número.

    EXT-04 — leitura PURA: esta função NUNCA MAIS escreve LED (a escrita a
    cada poll de 4s da GUI bombardeava o firmware clone do 8BitDo até o
    hid-nintendo desregistrá-lo — `joycon_enforce_subcmd_rate` ao vivo).
    Quem numera E acende é o tick lento do daemon (`ExternalLedSync`);
    `player_slot` aqui vem do registry (via `slot_resolver`, leitura pura por
    uniq).

    NUMA-05 (fim do posicional): a opinião do `slot_resolver` é a fonte ÚNICA
    de `player_slot` — inclusive quando a opinião é "nenhuma ainda" (``None``,
    registry sem sessão pra aquele device ou exceção suprimida).

    R-24 (auditoria 25/07): o posicional `dualsense_count + índice + 1` foi
    REMOVIDO até do caminho "sem resolver". Ele sobrevivia como compat do
    daemon pré-8BIT-02, mas era um SEGUNDO espaço de numeração escrevendo no
    MESMO campo que a GUI e a CLI exibem: um DualSense sumindo do `ds_count`
    deslocava TODOS os externos de uma vez (o ponto cego do incidente de
    14:42) e o número exibido divergia do LED aceso. Sem registro não existe
    número — `None` (null honesto > número errado). `dualsense_count` fica na
    assinatura só para não quebrar chamadores; não é mais lido.
    """
    from hefesto_dualsense4unix.core.evdev_reader import discover_external_gamepads
    from hefesto_dualsense4unix.daemon.subsystems.external_identity import (
        EXTERNAL_IDENTITY_FIELD,
        identity_for_entry,
    )

    inventory = discover_external_gamepads()
    holders: dict[str, list[int]] = {}
    with contextlib.suppress(Exception):
        holders = _steam_hidraw_holders()
    for entry in inventory:
        hidraw = entry.get("hidraw")
        if holders and isinstance(hidraw, str) and hidraw in holders:
            entry["holders"] = {"steam_pids": holders[hidraw]}
        # EXT-04: a MESMA identidade que o tick usa para numerar/acender o LED
        # (`ExternalLedSync.tick`) — hoje resolvida pela função ÚNICA
        # `identity_for_entry`. Um externo SEM MAC era resolvido por uniq=None
        # (sempre None) e caía no posicional, exibindo número != do LED aceso
        # quando havia slot de DualSense reservado.
        #
        # CLONE-01: ela é CARIMBADA no payload. Aqui é o único ponto do sistema
        # que a resolve com o sysfs do aparelho à mão E fala com a GUI; deixar a
        # GUI recalcular seria pedir a ela um `realpath` em `/sys` a cada
        # repintura de botão — de outro processo, sobre um aparelho que pode já
        # ter saído — para chegar (na melhor das hipóteses) na mesma string.
        identity = identity_for_entry(entry)
        entry[EXTERNAL_IDENTITY_FIELD] = identity
        slot: int | None = None
        if slot_resolver is not None:
            # `peek` continua assign=False (leitura pura).
            with contextlib.suppress(Exception):
                raw = slot_resolver(identity)
                if isinstance(raw, int) and not isinstance(raw, bool):
                    slot = raw
        # NUMA-05/R-24: o resolver é a fonte ÚNICA, mesmo devolvendo None (sem
        # opinião ainda) ou tendo levantado (suppress acima); SEM resolver o
        # campo é `None`, nunca o posicional — não existe segundo espaço de
        # numeração.
        entry["player_slot"] = slot
    return inventory


class IpcHandlersMixin:
    """Mixin com os 19 métodos `_handle_*` do IpcServer.

    Não instanciável isolado — espera atributos `controller`, `store`,
    `profile_manager`, `daemon` providos pela classe concreta (IpcServer).
    """

    # Atributos fornecidos pela classe concreta. Declarados para o mypy.
    controller: IController
    store: StateStore
    profile_manager: Any
    daemon: DaemonProtocol

    #: STATUS-01: cache TTL das leituras sysfs de lightbar (lazy, por
    #: instância — ver `_lightbar_read_cached`). Class attribute com default
    #: None de propósito: o mixin não é dataclass, então isto NÃO vira field
    #: do `IpcServer` (não muda o __init__ dele); a instância faz shadow na
    #: primeira leitura.
    _lightbar_read_cache: (
        dict[str, tuple[float, tuple[int, int, int] | None, bool]] | None
    ) = None

    #: GUI-05 item 3: cache TTL do marker `last_run` do wrapper (leitura de
    #: arquivo — o state_full roda a 10-20 Hz) e a PRIMEIRA detecção do appid
    #: em foco (base da janela de ~120s). Mesmo padrão do cache acima: class
    #: attributes (o mixin não é dataclass) com shadow por instância no 1º uso.
    _wrapper_marker_cache: tuple[float, tuple[int, int] | None] | None = None
    _wrapper_first_seen: tuple[int, float] | None = None

    #: BG-02: cache TTL das pontes confirmadas NO TIQUE (ver
    #: `_pontes_confirmadas_no_tique` e `_PONTES_CONFIRMADAS_TTL_SEC`). Mesmo
    #: padrão dos caches acima: class attribute (o mixin não é dataclass) com
    #: shadow por instância no primeiro uso.
    _pontes_confirmadas_cache: tuple[float, dict[str, Any]] | None = None

    #: CONTROLE-QUE-NAO-ENTROU-01: cache TTL da varredura de
    #: `/sys/bus/hid/devices` (ver `dualsense_sem_driver`). Mesmo padrão dos
    #: caches acima: class attribute (o mixin não é dataclass) com shadow por
    #: instância no primeiro uso.
    _hid_orfaos_cache: tuple[float, list[str]] | None = None

    #: QUEM-SEGURA-O-NOSSO-NO-01: o nó de cada vpad (`_no_do_vpad_cached`), por
    #: `(uniq, nome)`: `(quando, ficha do dono do evento ou None, bloco)`.
    _no_do_vpad_cache: (
        dict[tuple[str, str], tuple[float, tuple[int, ...] | None, dict[str, Any]]] | None
    ) = None

    #: MASCARA-01: a task do arming de launch em voo (ver
    #: `_agendar_arming_do_launch`). Referência forte para o GC não recolher
    #: a task no meio do caminho; volta a None quando ela termina.
    _launch_arm_task: Any = None

    #: ROTA-A (02/09/2026): a IDENTIDADE DE FÁBRICA por `uniq` — `{serial,
    #: modelo}`, os dois `None` até o aparelho responder. Só a RESPOSTA entra: o
    #: serial está gravado no firmware e não muda. QUANDO perguntar de novo é da
    #: `cor_do_plastico.AgendaDaPergunta` — a mesma regra da janela, com a
    #: trava de uma pergunta em voo por controle, porque o `state_full` roda a
    #: 10 Hz e o pedido é um `SET_FEATURE` da família `0x80`. Mesmo padrão de
    #: class attribute dos caches acima (o mixin não é dataclass), com shadow
    #: por instância no primeiro uso.
    _identidade_de_fabrica_cache: dict[str, dict[str, str | None]] | None = None
    _agenda_da_identidade: Any = None

    #: S2 (sensores na aba Status): `SensorHub` lazy — os readers de
    #: giroscópio/touchpad só nascem quando alguém pede o `state_full` e
    #: morrem sozinhos quando param de ser pedidos. Mesmo padrão dos caches
    #: acima: class attribute (o mixin não é dataclass) com shadow por
    #: instância no primeiro uso.
    _sensor_hub: Any = None

    # --- perfis ----------------------------------------------------------

    async def _handle_profile_switch(self, params: dict[str, Any]) -> dict[str, Any]:
        """Aplica perfil escolhido pelo usuário (entrada manual via IPC).

        Persistência: `manager.activate(name, origin="manual")` grava a
        escolha dela pelo dono (`utils.session.gravar_a_escolha`: o
        `session.json` e o espelho `active_profile.txt`). Este handler é gesto
        MANUAL dela (GUI/CLI/bandeja/TUI). Atomicidade: se `activate` levantar,
        nenhum dos dois é tocado. NOTA DATADA — 01/10/2026: o marcador era
        escrito AQUI, depois do `activate`; o escritor passou a ser um só.

        Trava da troca à mão (Bug C): a ativação à mão a arma sem prazo
        (`profiles.manager.armar_a_trava_da_mao`), e ela solta num evento —
        outra troca dela, um jogo com perfil abrindo, o jogo em cena fechando,
        o botão «Modo Freestyle» desligado —, sempre com uma linha no diário.
        Até 01/10/2026 ela expirava sozinha em ``MANUAL_PROFILE_LOCK_SEC``
        (30 s), e a escolha caía calada pela janela em foco.

        R-03 (auditoria 23/07): a resposta passou a contar a VERDADE. Antes ela
        era `{"active_profile": nome}` mesmo quando o lock de gesto manual fazia
        os appliers descartarem `mode`/`mouse`/supressão — a GUI dizia "perfil
        ativo" com a máscara errada e nada reaplicava depois. Campos ADITIVOS
        (`secoes`, `mode_aplicado`, `motivo`, `expira_em_sec`): GUI antiga com
        daemon novo continua lendo só `active_profile`.
        """
        name = params.get("name")
        if not isinstance(name, str) or not name:
            raise ValueError("profile.switch exige 'name' string")
        relatorio: dict[str, str] = {}
        # TRAVA-QUE-SOLTA-TARDE-01 (medido ao vivo, 05/08): o clear e o lock
        # vêm ANTES do `activate`. Até aqui eles vinham depois, e a ativação
        # inteira rodava com a trava ainda armada — `manager.apply` pulava as
        # categorias travadas (emitindo `None` no `OutputSpec`) e o handler
        # respondia "ativado". A trava era limpa tarde demais para a ativação
        # que a limpou: valia só para a PRÓXIMA. No journal dela, duas
        # ativações idênticas do mesmo perfil davam resultados diferentes.
        # O caminho automático (`autoswitch.py:505-518`) sempre fez assim —
        # limpa e SÓ ENTÃO aplica; eram os dois gestos EXPLÍCITOS que estavam
        # invertidos. Ver `tests/unit/test_trava_que_solta_tarde_01.py`.
        #
        # O lock sobe junto e pelo mesmo motivo: entre soltar a trava e
        # terminar o `activate` não pode existir janela em que nem a trava nem
        # o lock suprimam o autoswitch (Bug C).
        import time as _time

        from hefesto_dualsense4unix.daemon.state_store import (
            MANUAL_PROFILE_LOCK_SEC,
        )
        lock_antes = getattr(self.store, "_manual_profile_lock_until", 0.0)
        # A TRAVA MANUAL SAIU DAQUI — 14/09/2026,
        # `D-1409-A-TRAVA-MANUAL-SAI-O-PERFIL-APLICA-TUDO`. Este gesto soltava as
        # quatro categorias antes de aplicar, e guardava as armadas para
        # rearmá-las se a ativação falhasse. Sem trava não há o que soltar nem o
        # que devolver; o lock de 30 s logo abaixo continua com as duas metades.
        # Bug C: arma lock manual; autoswitch suprime por
        # MANUAL_PROFILE_LOCK_SEC segundos.
        self.store.mark_manual_profile_lock(
            _time.monotonic() + MANUAL_PROFILE_LOCK_SEC
        )
        try:
            profile = self.profile_manager.activate(
                name, origin="manual", relatorio=relatorio
            )
        except Exception:
            # Atomicidade (a mesma que a docstring já promete ao marker): uma
            # ativação que FALHOU não é gesto cumprido, e não pode custar a ela
            # a trava que ela tinha armado — `profile.switch` com nome
            # inexistente apagaria a configuração feita na mão.
            #
            # E o LOCK volta junto: sem isto, um nome errado congelava a troca
            # automática por MANUAL_PROFILE_LOCK_SEC (30 s) sem que gesto nenhum
            # tivesse sido cumprido. Borda aberta pela própria subida do lock
            # (TRAVA-QUE-SOLTA-TARDE-01) e apontada na revisão.
            self.store.mark_manual_profile_lock(lock_antes)
            raise
        # DEDUP-04: gatilho "mudança de perfil" — perfis com `steam_app_<id>`
        # no match materializam arquivo de env próprio; a troca manual também
        # pode ter mudado modo/máscara via apply do perfil.
        if self.daemon is not None:
            with contextlib.suppress(Exception):
                from hefesto_dualsense4unix.daemon.launch_env import (
                    materialize_launch_env,
                )

                materialize_launch_env(self.daemon)
        # R-03: `mode` é a seção que a usuária SENTE (máscara do vpad + co-op).
        # Ausente no relatório = não havia applier de modo fiado (CLI/testes) —
        # aí não há o que desmentir, e o estado honesto é "aplicado".
        estado_modo = relatorio.get("mode", "aplicado")
        resposta: dict[str, Any] = {
            "active_profile": profile.name,
            "mode_aplicado": estado_modo == "aplicado",
            "secoes": dict(relatorio),
        }
        if estado_modo != "aplicado":
            resposta["motivo"] = estado_modo
            if estado_modo.startswith("adiado"):
                # Segundos até o dreno da pendência poder rodar (R-03). Só faz
                # sentido no adiamento por lock; `getattr` + isinstance porque o
                # daemon aqui pode ser um dublê (MagicMock devolve mock para
                # qualquer atributo).
                deadline = getattr(
                    getattr(self.daemon, "_mode_pendente", None), "nao_antes_de", None
                )
                if isinstance(deadline, int | float):
                    import time as _t

                    resposta["expira_em_sec"] = round(
                        max(0.0, float(deadline) - _t.monotonic()), 1
                    )
        return resposta

    async def _handle_profile_list(self, params: dict[str, Any]) -> dict[str, Any]:
        from hefesto_dualsense4unix.profiles.manager import os_perfis_de_escolher

        # O Freestyle não é perfil a escolher (a ordem dela de 02/10/2026): a
        # bandeja, a TUI e o `doctor` leem a lista daqui.
        profiles = os_perfis_de_escolher(self.profile_manager.list_profiles())
        return {
            "profiles": [
                {
                    "name": p.name,
                    "priority": p.priority,
                    # R-12 item 3: o discriminador CRU, não um ternário — com o
                    # sentinel `manual` no schema, "tudo que não é any é
                    # criteria" faria a GUI escrever "Só neste programa" num
                    # perfil que nunca ativa sozinho.
                    "match_type": getattr(p.match, "type", "criteria"),
                }
                for p in profiles
            ]
        }

    async def _handle_profile_apply_draft(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        """Aplica draft completo em ordem canonica: leds -> triggers -> rumble -> mouse.

        Cada setor é aplicado de forma best-effort pelo `DraftApplier`: falha em
        um setor loga warning mas não bloqueia os demais. Retorna lista
        ``applied`` com setores que foram aplicados com sucesso
        (FEAT-PROFILE-STATE-01) e o mapa ``failed`` (setor -> motivo curto) com
        os que NÃO entraram (APLICAR-VERDADE-01).

        ``status`` continua sendo sempre ``"ok"`` de propósito: applet, CLI e
        TUI decidem por ele e passariam a dizer "daemon offline" para uma
        seção que simplesmente falhou. A verdade nova é ADITIVA — quem quiser
        saber o que ficou de fora lê ``failed``.
        """
        applier = DraftApplier(
            controller=self.controller,
            store=self.store,
            daemon=self.daemon,
        )
        applied = applier.apply(params)
        return {"status": "ok", "applied": applied, "failed": dict(applier.failed)}

    async def _handle_profile_reaplicar(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        """O «Aplicar»: o perfil inteiro de novo aos controles, sem virar escolha.

        O-APLICAR-E-A-ATIVACAO-SAO-UMA-SO-01 (01/10/2026). A MESMA cadeia do
        `profile.switch` (`ProfileManager.reaplicar`), com todas as camadas; o
        que fica de fora é só o que é da escolha: a sessão, o marcador, o Modo
        Freestyle e a trava da troca à mão. A resposta tem a forma da do
        `profile.switch`.
        """
        name = params.get("name")
        if not isinstance(name, str) or not name:
            raise ValueError("profile.reaplicar exige 'name' string")
        relatorio: dict[str, str] = {}
        profile = self.profile_manager.reaplicar(name, relatorio=relatorio)
        # A troca do «Aplicar» também pode mudar o modo ou a máscara de um
        # jogo; o lançamento relê o que os jogos vão receber, como no switch.
        if self.daemon is not None:
            with contextlib.suppress(Exception):
                from hefesto_dualsense4unix.daemon.launch_env import (
                    materialize_launch_env,
                )

                materialize_launch_env(self.daemon)
        estado_modo = relatorio.get("mode", "aplicado")
        resposta: dict[str, Any] = {
            "active_profile": profile.name,
            "mode_aplicado": estado_modo == "aplicado",
            "secoes": dict(relatorio),
        }
        if estado_modo != "aplicado":
            resposta["motivo"] = estado_modo
        return resposta

    # --- triggers --------------------------------------------------------

    def _apply_por_uniq(
        self,
        params: dict[str, Any],
        *,
        brilho_da_cor: float | None = None,
        **campos: Any,
    ) -> str | None:
        """Aplica ``campos`` SÓ no controle do MAC ``params["uniq"]``, se houver.

        PERFIL-05 (22/07): alinha o eixo da escrita VIVA com o da persistência
        (ambos por MAC, via ``apply_output_for`` — que registra o override
        por-uniq e escreve só naquele controle).

        MESA-CHEIA-09 (E1/E2): devolve **o que o backend fez** — uma palavra de
        ``core.controller.ResultadoDeSaida`` — em vez de um booleano que só
        dizia "esta rota foi usada". ``None`` continua querendo dizer "esta
        rota NÃO se aplica" (sem ``uniq`` no pedido, ou backend sem
        ``apply_output_for``), e o chamador segue o caminho clássico por
        índice/broadcast, intacto.

        **Backend que não sabe dizer** (dublê antigo que devolve ``None``)
        vira ``"escreveu"``: é a resposta histórica, e trocá-la por "guardado"
        faria a tela dizer que ficou pendente um ajuste que o dublê aplicou.
        Quem quiser a verdade implementa o retorno.

        `brilho_da_cor` viaja com a cor do `led.set` (A-04-PERGUNTA-AO-DAEMON-VIVO-01):
        o backend o guarda ao lado dela, e é o que o `state_full` publica como
        `brilho_da_barra`. O backend de outra árvore, sem o parâmetro, recebe a
        cor igual — sem o carimbo, a tela cai no disco, como antes.
        """
        alvo = params.get("uniq")
        if not isinstance(alvo, str) or not alvo:
            return None
        apply_for = getattr(self.controller, "apply_output_for", None)
        if not callable(apply_for):
            return None
        from hefesto_dualsense4unix.core.controller import OutputSpec

        spec = OutputSpec(**campos)
        if brilho_da_cor is None:
            resultado = apply_for(alvo, spec)
        else:
            try:
                resultado = apply_for(alvo, spec, brilho_da_cor=brilho_da_cor)
            except TypeError:
                resultado = apply_for(alvo, spec)
        return resultado if isinstance(resultado, str) and resultado else "escreveu"

    @staticmethod
    def _destinos_por_uniq(resultado: str | None, uniq: str) -> tuple[list[str], list[str]]:
        """``(aplicado_em, guardado_em)`` a partir do que o backend fez.

        MESA-CHEIA-09 (E1/E2). ``aplicado_em`` passa a significar **o byte
        saiu** — a mesma coisa que já significava no ramo broadcast, onde a
        lista só tem quem está CONECTADO. Antes, no ramo por-``uniq``, ele era
        ``[uniq]`` sempre: com o controle fora da mesa a resposta afirmava
        escrita onde só houve registro, e a janela repetia a afirmação.

        ``guardado_em`` é o campo novo, e existe porque "não escreveu" tem
        DUAS causas com destinos opostos na tela: o override que ficou
        guardado e pega no hotplug (D-9 — *"Guardado — vai valer quando o
        Controle N voltar"*) e o pedido que não guardou nada (sem MAC
        estável). Sem o segundo campo, a tela teria de escolher entre chamar
        de "guardado" o que se perdeu ou de "falhou" o que ficou.

        Conserto 1.3: ``"registrado"`` passou a cobrir também o **Modo Nativo**
        (o backend guarda e o desmute aplica), e por isso a aba Gatilhos parou
        de dizer "aplicado" ali sem que nada mude aqui — este mapa já dava o
        destino certo. E ``"falhou"`` (escrita que levantou) entra nas duas
        listas VAZIAS: não escreveu, e prometer "guardado" seria mandá-la
        esperar um evento que pode nunca vir.

        Conserto 1.4: o default deixou de ser OTIMISTA. Era ``[uniq], []`` para
        QUALQUER palavra fora das listas — a sexta palavra que o backend
        aprendesse a dizer entraria calada como "aplicado", que é a mentira que
        esta sprint existe para matar. Agora só ``"escreveu"`` afirma; palavra
        desconhecida não afirma nem promete, e sai no log.
        """
        if resultado == "escreveu":
            return [uniq], []
        if resultado == "registrado":
            return [], [uniq]
        if resultado in (None, "sem_alvo", "nada_a_fazer", "falhou"):
            return [], []
        logger.warning(
            "destino_por_uniq_palavra_desconhecida", resultado=resultado, uniq=uniq
        )
        return [], []

    def _uniqs_conectados(self) -> list[str]:
        """MACs dos controles CONECTADOS, na ordem do backend.

        Fonte: ``describe_controllers`` — só getattrs baratos, sem HID I/O (a
        mesma que o ``controller.list`` usa). Lista VAZIA quando o backend não
        sabe dizer quem está na mesa (``FakeController``, backend legado) ou
        quando não há ninguém: o chamador segue pelo caminho clássico, intacto.
        """
        describe = getattr(self.controller, "describe_controllers", None)
        if not callable(describe):
            return []
        try:
            entradas = describe()
        except Exception as exc:  # observabilidade > silêncio
            logger.debug("uniqs_conectados_falhou", err=str(exc))
            return []
        if not isinstance(entradas, list):
            return []
        alvos: list[str] = []
        for entrada in entradas:
            if not isinstance(entrada, dict) or not entrada.get("connected"):
                continue
            uniq = entrada.get("uniq")
            if isinstance(uniq, str) and uniq and uniq not in alvos:
                alvos.append(uniq)
        return alvos

    def _registrar_em_todos(
        self, *, brilho_da_cor: float | None = None, **campos: Any
    ) -> list[str]:
        """Registra ``campos`` na camada da USUÁRIA de CADA controle conectado.

        BROADCAST-QUE-NAO-MENTE-01 (02/08), medido na máquina dela: ``led.set``
        SEM ``uniq`` respondia ``{"status": "ok"}`` e o sysfs NÃO mudava — os
        dois controles continuavam com a cor da paleta (azul do slot 1,
        vermelho do slot 2). Com ``uniq``, a mesma cor pegava e ficava.

        A causa é a ORDEM DAS CAMADAS do merge, não a escrita. ``set_led``
        escreve no hardware E grava o valor em ``_desired_default``
        (``_record_desired_locked`` com alvo ``None``,
        ``core/backend_pydualsense.py:3637``); o ``reassert_resolved_outputs``
        logo abaixo re-resolve por controle, e o ``_merged_desired_for_key``
        (``core/backend_pydualsense.py:8095``) põe a camada AUTOMÁTICA do slot
        (COR-03) EM CIMA do default — a paleta repinta por cima da cor que
        acabou de sair. O caminho por-``uniq`` SEMPRE funcionou pelo mesmo
        motivo, ao contrário: ``apply_output_for`` grava em ``_desired_by_uniq``,
        que no mesmo merge fica ACIMA da automática. E não adiantaria arrancar
        o reassert imediato: a defesa de exibição (NUMA-03, ``defend_display``)
        e o próximo hotplug re-resolvem pelo MESMO merge — a cor voltaria
        segundos depois em vez de instantes.

        A camada não é nova: é exatamente o que a GUI já faz desde a R-14
        (``app/actions/lightbar_actions.py:1202`` ``_enviar_led_em_todos`` —
        "Todos" vira um pedido POR MAC, "sem desligar o automático"). O que
        faltava era o DAEMON fazer o mesmo para quem não é a GUI: a CLI
        (``hefesto test lightbar``) e qualquer chamada IPC direta continuavam
        caindo no broadcast cru e recebendo um "ok" que não valia nada.

        Roda DEPOIS da escrita clássica de propósito, nesta ordem: o broadcast
        grava o default (é ele que pinta quem chegar DEPOIS, no hotplug — a
        decisão "mudei todos para azul, repluguei e um voltou verde") e limpa o
        campo dos overrides; só então cada conectado recebe de volta o MESMO
        valor, agora na camada que sobrevive ao reassert. Inverter a ordem
        apagaria o que acabamos de registrar.

        O que NÃO muda: a camada GAME continua acima desta (o fix cross-cutting
        U x N segue valendo — sob ``display_authority=='game'`` o jogo vence no
        reassert), e a camada do CO-OP continua acima para ``player_leds``.

        BROADCAST-PROIBIDO-01 (24/08/2026): este método só existe para o caso
        "Todos". Quando HÁ um alvo no seletor (presente OU ausente, com MAC
        estável), a escrita clássica que roda ANTES (``set_led``/
        ``set_player_leds``, via ``_for_each_led``/``_for_each``) já resolveu o
        MESMO ``_output_target_key`` e ``_record_desired_locked`` já registrou
        o override SÓ no MAC do alvo — presente ou ausente, é a mesma função
        que grava aqui. Rodar o laço de qualquer forma era o achado mais caro
        da frente: com o alvo AUSENTE, os três outros conectados recebiam a
        cor de qualquer jeito (o pulso do jogador 2 na mão dos outros três, o
        `_for_each_led` acertava e este laço desfazia por baixo); com o alvo
        PRESENTE, ele recebia uma segunda escrita e os outros três recebiam a
        primeira (mesmo defeito, forma mais silenciosa). Sem MAC estável (key
        por path) nem `get_output_target_uniq` nem `alvo_de_output_ausente`
        têm o que devolver — cai no comportamento histórico (documentado nos
        dois getters), que é este laço de "Todos".

        Devolve os MACs em que o registro entrou — lista vazia quando o backend
        não expõe ``apply_output_for``/``describe_controllers``, a mesa está
        vazia, ou o seletor já mira um alvo específico (nada a fazer aqui). É
        essa lista que a resposta publica em ``aplicado_em``.
        """
        apply_for = getattr(self.controller, "apply_output_for", None)
        if not callable(apply_for):
            return []
        alvo_uniq_fn = getattr(self.controller, "get_output_target_uniq", None)
        alvo_presente = alvo_uniq_fn() if callable(alvo_uniq_fn) else None
        if isinstance(alvo_presente, str) and alvo_presente:
            # A escrita clássica que roda ANTES (`set_led`/`set_player_leds`,
            # via `_for_each_led`/`_for_each`) já resolveu o MESMO
            # `_output_target_key`, escreveu FÍSICO só neste controle e já
            # registrou o override dele em `_desired_by_uniq`
            # (`_record_desired_locked` com o alvo presente). Chamar
            # `apply_output_for` de novo seria a escrita DUPLA medida no
            # §2.1(b) — só reporta o que já aconteceu.
            return [alvo_presente]
        alvo_ausente_fn = getattr(self.controller, "alvo_de_output_ausente", None)
        alvo_ausente = alvo_ausente_fn() if callable(alvo_ausente_fn) else None
        if isinstance(alvo_ausente, str) and alvo_ausente:
            # Idem: a escrita clássica já registrou o override no MAC do
            # ausente (mesmo `_record_desired_locked`) e não escreveu em
            # ninguém (`_resolver_escopo` devolve zero handles para o
            # ausente). Nada a fazer, nada a reportar em `aplicado_em`.
            return []
        alvos = self._uniqs_conectados()
        if not alvos:
            return []
        from hefesto_dualsense4unix.core.controller import OutputSpec
        from hefesto_dualsense4unix.core.led_control import DO_BROADCAST

        spec = OutputSpec(**campos)
        aplicados: list[str] = []
        for alvo in alvos:
            try:
                # A PROCEDÊNCIA VAI DECLARADA — 08/09/2026. Este laço grava a
                # MESMA cor em todo mundo de propósito, e é o único lugar do
                # produto que faz isso. Sem a declaração, o resolvedor de cor
                # única tinha de ADIVINHAR se a repetição era o "Todos" dela
                # ou duas escolhas colididas — e o palpite desfazia o
                # broadcast no tique seguinte, com o P1 acendendo a cor do
                # número do 3. Ver `core/led_control.py::cores_sem_colisao`.
                if brilho_da_cor is None:
                    apply_for(alvo, spec, procedencia_da_cor=DO_BROADCAST)
                else:
                    # O BRILHO DA COR vai junto (A-04-PERGUNTA-AO-DAEMON-VIVO-01):
                    # é o que o `state_full` publica como `brilho_da_barra`.
                    apply_for(
                        alvo, spec, procedencia_da_cor=DO_BROADCAST,
                        brilho_da_cor=brilho_da_cor,
                    )
            except TypeError:
                # Backend sem o carimbo (outra árvore, dublê de teste): a cor
                # chega igual. O `apply_output_for` do produto ainda deduz o
                # "Todos" comparando com o `_desired_default` que a escrita
                # clássica acabou de gravar — a rede de segurança do
                # `_carimbar_procedencia_locked`.
                apply_for(alvo, spec)
            except Exception as exc:
                # Um controle que recusa não pode calar os outros (mesma
                # disciplina do fan-out de `_for_each` no backend).
                logger.warning(
                    "registrar_em_todos_falhou", uniq=alvo, err=str(exc)
                )
                continue
            aplicados.append(alvo)
        return aplicados

    def _destinos_do_broadcast(self) -> tuple[list[str], list[str]]:
        """``(aplicado_em, guardado_em)`` da rota CLÁSSICA — o pedido SEM ``uniq``.

        Conserto 1.4. O ``trigger.set``/``trigger.reset`` sem ``uniq`` devolvia
        as duas listas vazias **mesmo tendo escrito**, enquanto a rota irmã
        ``led.set`` respondia ``aplicado_em`` com a mesa inteira — duas rotas
        irmãs, respostas opostas, e a tela lê as duas ("Todos" no seletor da
        aba Gatilhos manda o pedido sem ``uniq``). Aqui a rota do gatilho passa
        a dizer em QUEM pegou, com o mesmo teto de verdade do ramo por-``uniq``.

        O que este método **não** faz, e cada "não" é medido, não suposto:

        * **Não** registra nada por controle. O espelho LITERAL do ``led.set``
          seria chamar ``_registrar_em_todos``, e isso mudaria a ESCRITA, não a
          resposta: ``_record_desired_locked(None, ...)`` limpa o campo em todos
          os overrides por-uniq e SOLTA o carimbo de dono, porque "Todos" é
          gesto de NIVELAR. Medido (14/08): depois de ``apply_output_for`` o
          campo fica com dono ``usuaria``; depois de um ``set_trigger``
          broadcast o override some e o dono vira ``None``. Re-registrar por
          controle desfaria o nivelamento que a própria rota promete.
        * ``guardado_em`` só é prometido no caso do alvo AUSENTE (abaixo) —
          para "Todos" continua sem promessa por-controle: o valor foi para o
          default, sem endereço, e publicar um MAC aqui mandaria a usuária
          esperar por um controle que não é o dono do que ela pediu.
        * **Não** afirma nada em **Modo Nativo**: o ``report_thread`` está mudo
          e nenhum byte sai (CONSERTO 1.3). É onde a rota irmã ainda mente —
          medido em 14/08, ``led.set`` sem ``uniq`` com o output mutado responde
          ``aplicado_em`` com os dois MACs e ZERO byte no fio, porque
          ``_registrar_em_todos`` ignora a palavra que o backend devolve.
        * **Não** afirma quando não sabe: mesa vazia, backend que não diz quem
          está nela nem onde o seletor está, ou alvo do seletor sem MAC estável
          (key por path) devolvem as duas listas vazias — o "não sei dizer em
          quem" que o comentário do ``led.set`` já fixou.

        BROADCAST-PROIBIDO-01 (24/08/2026): antes de ler
        ``get_output_target_index`` — que MASCARA "Todos" e "alvo sumiu" no
        MESMO ``None`` (o próprio getter documenta a ambiguidade) — este
        método pergunta ``alvo_de_output_ausente``. Alvo escolhido e FORA da
        mesa devolve ``([], [alvo])``: a escrita clássica (``set_trigger``, via
        ``_for_each``/``_resolver_escopo``) não foi a ninguém, e o valor ficou
        guardado no override por-uniq dele — a mesma dupla verdade que
        ``output_alvo_ausente_noop`` já loga. Fundir os dois destinos aqui era
        exatamente a fusão que o F4 desfez um andar abaixo, só que nomeando os
        TRÊS conectados como se tivessem recebido o gatilho do jogador ausente.

        O teto de verdade é o MESMO do ramo por-``uniq``: ``_apply_trigger`` só
        arma o estado no handle (``trigger.mode``/``setForce``, sem I/O nenhum)
        e quem escreve no fio é o ``report_thread``. "Aplicado" aqui quer dizer,
        como lá, que o desejado está armado e o fio não está mudo.
        """
        alvos = self._uniqs_conectados()
        if not alvos:
            return [], []
        if self.daemon is not None and self.daemon.is_native_mode():
            return [], []
        alvo_ausente_fn = getattr(self.controller, "alvo_de_output_ausente", None)
        alvo_ausente = alvo_ausente_fn() if callable(alvo_ausente_fn) else None
        if isinstance(alvo_ausente, str) and alvo_ausente:
            return [], [alvo_ausente]
        onde_mira = getattr(self.controller, "get_output_target_index", None)
        if not callable(onde_mira):
            return [], []
        try:
            indice = onde_mira()
        except Exception as exc:  # observabilidade > silêncio
            logger.debug("destinos_do_broadcast_falhou", err=str(exc))
            return [], []
        if indice is None:
            return alvos, []
        # Seletor mirando UM controle: o `_for_each` do backend escreve só nele,
        # e afirmar a mesa inteira aqui seria a mentira antiga com outro nome.
        nomear = getattr(self.controller, "get_output_target_uniq", None)
        alvo = nomear() if callable(nomear) else None
        if not isinstance(alvo, str) or not alvo:
            return [], []
        return [alvo], []

    async def _handle_trigger_set(self, params: dict[str, Any]) -> dict[str, Any]:
        side = params.get("side")
        mode = params.get("mode")
        trigger_params = params.get("params", [])
        if side not in ("left", "right"):
            raise ValueError("trigger.set: side precisa ser 'left' ou 'right'")
        if not isinstance(mode, str):
            raise ValueError("trigger.set: mode precisa ser string")
        if not isinstance(trigger_params, list):
            raise ValueError("trigger.set: params precisa ser lista")
        effect = build_from_name(mode, trigger_params)
        # PERFIL-05: `uniq` presente = gatilho por-MAC via apply_output_for
        # (override registrado + escrita só no controle selecionado).
        campos: dict[str, Any] = (
            {"trigger_left": effect} if side == "left" else {"trigger_right": effect}
        )
        resultado = self._apply_por_uniq(params, **campos)
        if resultado is None:
            self.controller.set_trigger(side, effect)
            # Conserto 1.4: a rota clássica (sem `uniq`) respondia as duas
            # listas vazias MESMO TENDO ESCRITO — a rota irmã `led.set` dizia a
            # mesa inteira, e a tela lê as duas. Agora ela diz em quem pegou, e
            # só quando sabe; ver `_destinos_do_broadcast` para o que ela se
            # recusa a afirmar (Modo Nativo, mesa vazia, alvo sem MAC) e por que
            # `guardado_em` fica sempre vazio aqui.
            aplicado_em, guardado_em = self._destinos_do_broadcast()
        else:
            aplicado_em, guardado_em = self._destinos_por_uniq(
                resultado, str(params["uniq"])
            )
        # (a trava manual saía daqui — 14/09/2026,
        #  `D-1409-A-TRAVA-MANUAL-SAI-O-PERFIL-APLICA-TUDO`)
        # MESA-CHEIA-09 (E2): espelho do `led.set` — mesmo nome de campo, mesma
        # semântica de vazio. Era o único comando de saída que respondia
        # `{"status": "ok"}` seco, e a aba Gatilhos dizia "aplicado" em três
        # casos sem byte nenhum. Conserto 1.4 — os três da sprint são: alvo
        # DESCONECTADO, alvo SEM MAC estável, e MODO NATIVO com output mutado.
        # O comentário antigo trocava o Modo Nativo por "mesa vazia" e escondia
        # justamente o caso que só morreu no conserto 1.3 (quando
        # `apply_output_for` passou a devolver «registrado» sob o mute). Mesa
        # vazia é caso da rota CLÁSSICA, e mora em `_destinos_do_broadcast`.
        return {
            "status": "ok",
            "aplicado_em": aplicado_em,
            "guardado_em": guardado_em,
        }

    async def _handle_trigger_reset(self, params: dict[str, Any]) -> dict[str, Any]:
        """Devolve o gatilho ao perfil e LIBERA a trava manual dele (R-19).

        ABAS-06 (25/07): ``uniq`` presente = reset por-MAC, pela mesma rota do
        ``trigger.set`` (``apply_output_for``). Era o ÚNICO comando de saída da
        janela que ainda ia em broadcast: com "Controle 2" escolhido no seletor,
        "Desligar" zerava o gatilho dos QUATRO enquanto o "Aplicar" logo ao lado
        mandava para um só. O mesmo defeito já tinha sido corrigido no "Apagar"
        da aba Lightbar (R-17) e não fora replicado aqui.

        ABAS-05 (25/07): a trava manual é limpa SÓ na categoria ``trigger``. O
        clear sem categoria apagava ``led`` e ``rumble`` junto — desligar UM
        gatilho reabria a troca automática de perfil para reescrever a cor que a
        aba Lightbar tinha acabado de aplicar. É a queixa histórica "a config
        que eu deixo não fica", e a granularidade por categoria (ONDA-U/F1)
        existe exatamente para isso não acontecer: o próprio ``state_store``
        documenta que o fim do "Testar motores" não pode apagar o LED de outra
        aba — não havia razão para o botão "Desligar" dos gatilhos poder.

        Quem quer soltar TUDO de uma vez continua tendo o caminho explícito e
        rotulado: ativar um perfil (``profile.switch``), que limpa as três.
        """
        target = params.get("side", "both")
        if target not in ("left", "right", "both"):
            raise ValueError("trigger.reset: side deve ser left|right|both")
        campos: dict[str, Any] = {}
        if target in ("left", "both"):
            campos["trigger_left"] = trigger_off()
        if target in ("right", "both"):
            campos["trigger_right"] = trigger_off()
        resultado = self._apply_por_uniq(params, **campos)
        if resultado is None:
            for lado in ("left", "right"):
                if f"trigger_{lado}" in campos:
                    self.controller.set_trigger(lado, campos[f"trigger_{lado}"])
            # Conserto 1.4: mesma rota clássica do `trigger.set` — "Desligar"
            # com "Todos" no seletor também escreve, e também dizia `[]`.
            aplicado_em, guardado_em = self._destinos_do_broadcast()
        else:
            aplicado_em, guardado_em = self._destinos_por_uniq(
                resultado, str(params["uniq"])
            )
        # (a trava manual saía daqui — 14/09/2026,
        #  `D-1409-A-TRAVA-MANUAL-SAI-O-PERFIL-APLICA-TUDO`)
        # MESA-CHEIA-09 (E2): mesmo contrato do `trigger.set` — "Desligar" num
        # controle fora da mesa é GUARDADO, não aplicado.
        return {
            "status": "ok",
            "aplicado_em": aplicado_em,
            "guardado_em": guardado_em,
        }

    # --- leds ------------------------------------------------------------

    async def _handle_led_set(self, params: dict[str, Any]) -> dict[str, Any]:
        rgb = params.get("rgb")
        if not isinstance(rgb, list) or len(rgb) != 3:
            raise ValueError("led.set: rgb precisa ser lista com 3 inteiros")
        for idx, v in enumerate(rgb):
            if not isinstance(v, int) or not (0 <= v <= 255):
                raise ValueError(f"led.set: rgb[{idx}] fora de byte")
        # brightness opcional (FEAT-LED-BRIGHTNESS-01): multiplicador 0.0-1.0.
        # Ausente ou inválido -> assume 1.0 (retrocompatível com chamadas v1).
        brightness_raw = params.get("brightness", 1.0)
        try:
            brightness = float(brightness_raw)
        except (TypeError, ValueError) as exc:
            raise ValueError("led.set: brightness precisa ser numerico") from exc
        if not (0.0 <= brightness <= 1.0):
            raise ValueError(
                f"led.set: brightness fora de [0.0, 1.0]: {brightness}"
            )
        # A CONTA É DO DONO DA ESCALA (`LedSettings.apply_brightness`), com o
        # piso de D-2909-O-BRILHO-TEM-PISO — 29/09/2026. Por conta própria, o
        # gesto de brilho da aba Iluminação acendia sem o piso e o perfil
        # reaplicado, com ele.
        from hefesto_dualsense4unix.core.led_control import LedSettings

        r, g, b = LedSettings(
            lightbar=(int(rgb[0]), int(rgb[1]), int(rgb[2]))
        ).apply_brightness(brightness).lightbar
        # PERFIL-05 (22/07): com um controle selecionado no seletor, a GUI
        # manda o MAC (`uniq`) e a escrita vai por `apply_output_for` —
        # registra o override por-uniq (acima da paleta no merge, sobrevive
        # a hotplug) e escreve SÓ naquele controle. Antes, o caminho vivo por
        # índice (`_output_target_key`) caía em BROADCAST quando o alvo
        # desalinhava — "configurei o controle 2 e mudou todos".
        resultado = self._apply_por_uniq(params, brilho_da_cor=brightness, led=(r, g, b))
        guardado_em: list[str] = []
        if resultado is not None:
            # MESA-CHEIA-09 (E1): era `[uniq]` SEMPRE — com o controle fora da
            # mesa, o campo criado para o daemon parar de mentir mentia.
            aplicado_em, guardado_em = self._destinos_por_uniq(
                resultado, str(params["uniq"])
            )
        else:
            self.controller.set_led((r, g, b))
            # BROADCAST-QUE-NAO-MENTE-01 (02/08): a escrita acima grava o
            # default e pinta o hardware, mas o default fica ABAIXO da paleta
            # automática no merge — sem a linha seguinte, o reassert logo
            # abaixo repinta a cor do slot por cima e o handler responderia
            # "ok" para uma cor que nunca ficou. Ver `_registrar_em_todos`.
            aplicado_em = self._registrar_em_todos(brilho_da_cor=brightness, led=(r, g, b))
        # Fix cross-cutting U x N (2026-07-20, HIGH): `set_led` escreve CRU via
        # `_for_each_led` (gate só `_output_mute`, nunca `_game_wins`) — sem
        # isto a cor do JOGO ficava sobrescrita na hora, e a trava manual
        # logo abaixo impedia até o autoswitch corrigir no próximo alt-tab.
        # `reassert_resolved_outputs` (getattr defensivo, mesmo padrão de
        # `identity.renumber` e `DraftApplier._apply_leds`) reaplica o
        # RESOLVIDO por-controle já com a escrita acima registrada em
        # `_desired` — se `display_authority=='game'`, o merge devolve a cor
        # do jogo por cima; sem jogo com autoridade, a cor manual "gruda"
        # normalmente. O gate de N deixa de ser furável por aqui.
        reassert = getattr(self.controller, "reassert_resolved_outputs", None)
        if callable(reassert):
            reassert()
        # ONDA-U (Causa A): mesma trava de trigger.set — sem ela o
        # (a trava manual saía daqui — 14/09/2026,
        #  `D-1409-A-TRAVA-MANUAL-SAI-O-PERFIL-APLICA-TUDO`)
        # APLICAR-VERDADE-01: `status` segue sempre "ok" (applet, CLI e TUI
        # decidem por ele e passariam a dizer "daemon offline"); a verdade nova
        # é ADITIVA. `aplicado_em` diz em QUE controles a intenção ficou
        # registrada na camada que sobrevive ao reassert — vazio significa
        # "escrita global sem registro por controle" (backend sem a API
        # por-uniq, ou mesa vazia), que era justamente o caso em que o "ok"
        # mentia.
        return {
            "status": "ok",
            "aplicado_em": aplicado_em,
            "guardado_em": guardado_em,
        }

    async def _handle_led_player_set(self, params: dict[str, Any]) -> dict[str, Any]:
        """Aplica bitmask de 5 LEDs de player no controle.

        Params:
            bits: lista de 5 booleanos (LED1..LED5).
        """
        bits_raw = params.get("bits")
        if not isinstance(bits_raw, list) or len(bits_raw) != 5:
            raise ValueError("led.player_set: 'bits' precisa ser lista com exatamente 5 booleanos")
        for idx, v in enumerate(bits_raw):
            if not isinstance(v, bool):
                raise ValueError(f"led.player_set: bits[{idx}] precisa ser booleano")
        bits: tuple[bool, bool, bool, bool, bool] = (
            bits_raw[0], bits_raw[1], bits_raw[2], bits_raw[3], bits_raw[4]
        )
        # PERFIL-05: mesmo contrato do led.set — `uniq` presente = escrita
        # por-MAC via apply_output_for (só naquele controle).
        resultado = self._apply_por_uniq(params, player_leds=bits)
        guardado_em: list[str] = []
        if resultado is not None:
            aplicado_em, guardado_em = self._destinos_por_uniq(
                resultado, str(params["uniq"])
            )
        else:
            self.controller.set_player_leds(bits)
            # BROADCAST-QUE-NAO-MENTE-01: MESMO defeito do `led.set` e pela
            # MESMA razão — a numeração automática (COR-03/D7) também entra no
            # merge acima do default, então o broadcast cru era desfeito pelo
            # reassert. É o "sucesso mentiroso" que a PLAYER-01 (entrega 6) já
            # tinha diagnosticado e que a GUI resolvia RECUSANDO o pedido
            # quando não sabia quem estava conectado; aqui o daemon, que SABE,
            # registra por MAC em vez de recusar. A camada do co-op continua
            # acima desta (R-13) — ligado o co-op, o número dele segue vencendo.
            aplicado_em = self._registrar_em_todos(player_leds=bits)
        # Fix cross-cutting U x N (2026-07-20, HIGH) — mesmo raciocínio de
        # `_handle_led_set`: reassert imediato para o merge de N (jogo vence
        # sob `display_authority=='game'`) corrigir a escrita crua acima
        # antes de a trava manual abaixo bloquear o autoswitch.
        reassert = getattr(self.controller, "reassert_resolved_outputs", None)
        if callable(reassert):
            reassert()
        # (a trava manual saía daqui — 14/09/2026,
        #  `D-1409-A-TRAVA-MANUAL-SAI-O-PERFIL-APLICA-TUDO`)
        # APLICAR-VERDADE-01, mesma decisão do `led.set`: `aplicado_em` é
        # aditivo e `bits` (contrato de quem já lê a resposta) fica intacto.
        return {
            "status": "ok",
            "bits": list(bits),
            "aplicado_em": aplicado_em,
            "guardado_em": guardado_em,
        }

    async def _handle_led_player_brightness_set(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        """O brilho das cinco luzes de número: Fraco, Médio ou Forte.

        DECISÃO DELA, 24/09/2026 (`D-2409-AS-LUZES-DE-NUMERO-TEM-TRES-BRILHOS`):
        *"Fraco, Médio e Forte na linha LEDs, nascendo no Fraco"*. Quem clica é
        a linha LEDs da aba Iluminação, uma pílula por controle.

        Params:
            brilho: ``"fraco"``, ``"medio"`` ou ``"forte"`` — a PALAVRA do (noqa-acento)
                perfil. A tradução para o degrau do firmware é de
                ``core/led_control.degrau_do_brilho_das_luzes``, e a palavra
                desconhecida é recusada ali, com a lista das três.
            uniq: o MAC do controle. Presente = SÓ nele (a camada da usuária,
                pela mesma porta do ``led.player_set``); ausente = «Todos»: o
                padrão de quem chegar depois E cada conectado.

        Nos dois casos o brilho sai pelos caminhos do número, nos dois
        transportes — ver ``PyDualSenseController._levar_o_brilho_das_luzes``.
        """
        from hefesto_dualsense4unix.core.led_control import (
            BRILHOS_DAS_LUZES,
            degrau_do_brilho_das_luzes,
        )

        brilho = params.get("brilho")
        if not isinstance(brilho, str):
            palavras = ", ".join(BRILHOS_DAS_LUZES)
            raise ValueError(
                f"led.player_brightness_set: 'brilho' precisa ser um de: {palavras}"
            )
        degrau = degrau_do_brilho_das_luzes(brilho)
        resultado = self._apply_por_uniq(params, player_led_brightness=degrau)
        guardado_em: list[str] = []
        if resultado is not None:
            aplicado_em, guardado_em = self._destinos_por_uniq(
                resultado, str(params["uniq"])
            )
        else:
            from hefesto_dualsense4unix.core.controller import OutputSpec

            # «TODOS»: o padrão vale para quem chegar DEPOIS (hotplug), e cada
            # conectado recebe o MESMO degrau na camada dela — senão um
            # override por controle guardado no perfil venceria o «Todos» que
            # ela acabou de pedir.
            spec = OutputSpec(player_led_brightness=degrau)
            padrao = getattr(self.controller, "apply_output_defaults", None)
            if callable(padrao):
                padrao(spec)
            aplicado_em = []
            apply_for = getattr(self.controller, "apply_output_for", None)
            if callable(apply_for):
                for alvo in self._uniqs_conectados():
                    try:
                        if apply_for(alvo, spec) == "escreveu":
                            aplicado_em.append(alvo)
                    except Exception as exc:
                        logger.warning(
                            "brilho_das_luzes_em_todos_falhou", uniq=alvo, err=str(exc)
                        )
        return {
            "status": "ok",
            "brilho": brilho,
            "aplicado_em": aplicado_em,
            "guardado_em": guardado_em,
        }

    async def _handle_led_auto_release(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        """Devolve a luz ao automático: solta a trava manual de `"led"` — e SÓ ela.

        A-TRAVA-DO-LED-NÃO-SOLTA-01 (06/09/2026). O PAR QUE FALTAVA. Até aqui
        `led.set` e `led.player_set` ARMAVAM a trava (`:1468` e `:1524`) e
        nenhuma linha de `src/` a soltava: a única saída era ela trocar de
        perfil na mão — um gesto que a pessoa não tem como saber que precisa
        fazer. `trigger` tinha o `trigger.reset` e `rumble` tinha o
        `rumble.passthrough`; a luz não tinha nada.

        SÓ `"led"`, e o `clear` sem argumento seria a regressão do ABAS-05:
        soltar as quatro apagaria um gatilho ou uma vibração deliberada de
        outra aba. É a razão escrita da assinatura por categoria em
        `state_store.clear_manual_trigger_active`, e ela vale aqui em dobro —
        este método é chamado por UM botão de UMA aba.

        POR QUE UMA ROTA PRÓPRIA, e não um parâmetro no `led.set`: é ORDEM. O
        gesto "Automático" da aba Iluminação (`interface/pacotes/a04_iluminacao`)
        faz duas coisas, nesta ordem medida em 02/09 — larga o claim da barra
        (`lightbar.reset`) e SÓ ENTÃO pinta a cor do slot, para a barra não
        ficar preta. Essa segunda escrita é um `led.set`, que ARMA. Pendurar o
        clear em qualquer das duas o deixaria antes da escrita que o desfaz;
        pendurado aqui, ele é o ÚLTIMO ato do gesto e nada o re-arma.

        ELE NÃO ESCREVE BYTE NENHUM no controle, e é por isso que não tem
        `uniq`: a trava é do `StateStore` e não tem dono por controle
        (`_manual_override_categories` é um dicionário categoria → carimbo,
        um por daemon). Aceitar um `uniq` e ignorá-lo seria o "sucesso
        mentiroso" que a APLICAR-VERDADE-01 nomeia. `escopo` diz isso na
        resposta, em vez de deixar quem chama supor.

        Soltar a trava não pinta nada: só devolve ao `AutoSwitcher` o direito
        de decidir no próximo tique de troca de janela — que é exatamente o que
        "voltar ao automático" promete por escrito na tela.
        """
        logger.info("led_auto_release", categoria="led")
        return {"status": "ok", "categoria": "led", "escopo": "o daemon inteiro"}

    # --- identidade (numeração) -------------------------------------------

    async def _handle_identity_renumber(self, params: dict[str, Any]) -> dict[str, Any]:
        """Reordena a FILA de preferência (DualSense + externos) — ONDA-U/NUM-01.

        Cura o "sony 1 / sony 4" com só 2 controles: lugares de sessões
        anteriores continuam do MAC (D2) e nunca encolhem sozinhos. Gate:
        recusa com uma sessão de jogo ABERTA (``display_authority ==
        'game'``) — repintar o LED do controle que o jogo está usando NO
        MEIO da partida é o mesmo erro que o NUMA-03 já resolveu para o tick
        automático; aqui é uma ação EXPLÍCITA da usuária, então o gate é o
        mesmo critério, não uma cópia frouxa.

        A fila é ÚNICA entre DualSense (``identity.py``) e externos
        (``external_identity.py`` — EXT-04), então a reordenação é GLOBAL:
        junta os dois ``snapshot()``, ordena pelo lugar ATUAL (preserva a
        ORDEM RELATIVA — quem já estava na frente continua na frente) e
        reescreve 1..N: cada registro só recebe de volta a fatia de chaves
        que é dele (``ControllerIdentityRegistry.compact`` /
        ``ExternalIdentityRegistry.compact``, ambos sob o
        ``CONTROLLERS_FILE_LOCK`` de NUMA-04 via ``_save_locked``). Sem
        controle nenhum registrado (nenhum dos dois registros fiado, ou
        ambos vazios) devolve ``renumbered`` vazio — no-op seguro.

        NUM-01 mudou o SIGNIFICADO deste botão sem mudar o algoritmo, e é
        essa distinção que importa: o que ele reescreve deixou de ser o
        NÚMERO de cada controle e passou a ser o LUGAR NA FILA. O estrago
        antigo era exatamente esse acoplamento — com um DualSense desligado,
        o gesto que consertava o controle na mesa carimbava o ausente como
        "o segundo" para sempre, porque lugar e número eram o mesmo inteiro
        (foi assim que o ``controllers.json`` dela apareceu invertido no
        mesmo dia). Hoje o ausente só perde a fila; o número dele volta a
        ser calculado quando ele voltar para a mesa.

        Repintura: ``reassert_resolved_outputs`` (getattr defensivo, mesmo
        padrão do apply_draft) reafirma o LED do DualSense já com o slot
        novo; os externos são repintados pelo PRÓPRIO tick lento seguinte
        (``ExternalLedSync.tick`` compara contra o slot atualizado — sem
        precisar de escrita síncrona aqui), mas o agendamento é adiantado
        via ``daemon._schedule_external_tick`` (getattr defensivo) para não
        esperar o intervalo cheio do poll.

        Atomicidade plan→apply (fix TOCTOU, achado MEDIUM 2026-07-20): o
        span inteiro ``snapshot()`` → plano em memória → ``compact()`` roda
        com os DOIS ``RLock`` de instância (``lock_for_renumber``, quando o
        registro os expõe) tomados o tempo todo — sem isto, um
        ``slot_for(assign=True)`` concorrente (hotplug real sob o
        ``_io_lock`` do backend, ou o tick do ``ExternalLedSync``) podia ler
        o estado AINDA não-compactado entre as duas chamadas e reivindicar
        exatamente o slot-alvo que o ``compact()`` estava prestes a devolver
        a outro controle — dois "Controle 1" simultâneos. Ordem de aquisição
        fixa (identity antes de external, sempre) evita deadlock.

        CORREÇÃO NUM-01 de uma invariante MORTA: esta docstring afirmava que
        "nenhum outro caminho do código toma os dois locks ao mesmo tempo".
        Isso deixou de ser verdade quando o provider de reserva foi
        introduzido (EXT-04) — ``identity._assign_locked`` chama o provider
        dos externos JÁ segurando o próprio ``_lock``, e NUM-01 acrescentou o
        provider de presença pelo mesmo caminho. O que protege de deadlock
        não é a exclusividade (que não existe), é a HIERARQUIA, hoje
        documentada nos dois módulos: ``identity._lock`` → ``external
        _identity._lock`` → ``CONTROLLERS_FILE_LOCK``. Este handler a
        respeita; o lado externo é proibido de consultar o lado DualSense
        segurando o próprio lock (``_ds_present_ranks`` resolve antes de
        adquirir). Invariante documentada e morta é pior que invariante
        ausente: era ela que dizia "pode chamar de qualquer lugar". Getattr
        defensivo: fakes/backends antigos sem o método seguem sem a trava
        (mesmo risco de HEAD, nunca pior).

        Isolamento do lock (fix MEDIUM cross-cutting U x HANG-01, 2026-07-20):
        a aquisição dos dois ``RLock`` + o plano + o ``compact()`` rodam via
        ``asyncio.to_thread`` sob ``asyncio.wait_for`` — nunca mais direto
        neste método `async`, que é despachado no ÚNICO event loop do
        daemon. O MESMO lock de ``external_registry`` é tomado por
        ``ExternalLedSync.tick()`` (``sync_connected``→``_save_locked``, I/O
        de disco) no pool dedicado ``hefesto-ext`` sob
        ``EXTERNAL_TICK_TIMEOUT_SEC`` (HANG-01) — se aquele worker travar
        segurando o lock, um ``acquire()`` sem teto aqui pendurava o loop
        inteiro para sempre (zero ``read_state``, zero rumble, zero
        watchdog), reproduzindo a classe de incidente que o HANG-01 foi
        desenhado para conter, por um caminho novo que o fix de HANG-01 não
        cobria. Offload no executor PADRÃO do loop (não o ``hefesto-ext``
        dedicado — enfileirar atrás de um worker já travado não ajudaria) +
        timeout devolve erro ao IPC em vez de travar o daemon inteiro.
        """
        authority = (
            getattr(self.daemon, "display_authority", "unknown")
            if self.daemon is not None
            else "unknown"
        )
        if authority == "game":
            return {"ok": False, "reason": "sessao_de_jogo_aberta"}

        identity_registry = (
            getattr(self.daemon, "identity_registry", None)
            if self.daemon is not None
            else None
        )
        external_registry = (
            getattr(self.daemon, "external_registry", None)
            if self.daemon is not None
            else None
        )

        # F3 (auditoria 21/07): `asyncio.to_thread` não é cancelável — no
        # timeout o handler responde `lock_timeout`, mas a thread segue presa
        # no acquire() e o compact RODAVA depois (minutos, se preciso) mesmo
        # com jogo já aberto, repintando LEDs no meio da partida. A autoridade
        # é re-checada DENTRO dos locks, pela própria thread, no instante em
        # que ela finalmente vai compactar — o zumbi vira abort limpo.
        daemon = self.daemon

        def _authority_now() -> str:
            return (
                getattr(daemon, "display_authority", "unknown")
                if daemon is not None
                else "unknown"
            )

        try:
            renumbered = await asyncio.wait_for(
                asyncio.to_thread(
                    self._renumber_locked,
                    identity_registry,
                    external_registry,
                    authority_check=_authority_now,
                ),
                timeout=_IDENTITY_RENUMBER_LOCK_TIMEOUT_SEC,
            )
        except asyncio.TimeoutError:
            logger.warning(
                "identity_renumber_lock_timeout",
                timeout_sec=_IDENTITY_RENUMBER_LOCK_TIMEOUT_SEC,
            )
            return {"ok": False, "reason": "lock_timeout"}
        except _RenumberAuthorityChangedError:
            logger.info("identity_renumber_abortado_por_jogo")
            return {"ok": False, "reason": "sessao_de_jogo_aberta"}

        if not renumbered:
            return {"ok": True, "renumbered": {}}

        # DESPACHA E RESPONDE — ver `_despachar_repintura`. Segurar a resposta
        # até o fim da repintura estourava os 250 ms do cliente e fazia a tela
        # negar uma troca que aconteceu.
        self._despachar_repintura("identity.renumber")

        return {"ok": True, "renumbered": renumbered}

    def _despachar_repintura(self, de_onde: str) -> None:
        """Manda repintar SEM segurar a resposta — RESPOSTA-QUE-CHEGA-TARDE-01.

        Ela clicou em "Player 1" no Cosmic Red, a tela disse *"não consegui
        trocar o número"* — e o controle trocou. Palavra dela, 07/09/2026:
        *"não conseguiu trocar de numero mas trocou na vida real, esse aviso é
        mentiroso"*.

        A CONTA QUE EXPLICA: o cliente espera **250 ms**
        (`app/ipc_bridge.py:88`), e até aqui o handler repintava ANTES de
        responder — `coop.sync(force=True)`, o reassert dos quatro e o tique
        dos externos, com três dos quatro por Bluetooth. Não cabe. O daemon
        fazia o trabalho inteiro, certo, e a resposta chegava depois de a tela
        parar de ouvir; o `_safe_call` devolvia `(False, None)` e a frase
        genérica saía por cima de um sucesso.

        A REGRA QUE ISSO DEIXA: *a resposta é sobre o que foi PEDIDO, não sobre
        as consequências dele.* O número já trocou quando esta função é
        chamada — `_set_number_locked` devolveu, sob lock, e é isso que o `ok`
        afirma. A repintura é consequência: ela acontece, e o tique de 10 Hz da
        tela a mostra chegando. Segurá-la dentro da resposta transformava um
        efeito colateral lento em veredito.

        BEST-EFFORT E COM LOG: uma repintura que falhe não pode derrubar o
        handler nem desmentir o `ok` — o número trocou de qualquer jeito. Sem
        laço de eventos (chamada síncrona, dublês da suíte), roda EM LINHA,
        que é o comportamento anterior a esta cura.
        """
        try:
            laco = asyncio.get_running_loop()
        except RuntimeError:
            self._repintar_apos_renumeracao()
            return

        def _no_fio() -> None:
            try:
                # O LAÇO VAI JUNTO, e é o conserto do PASSO 3 — ver
                # `_repintar_apos_renumeracao`. Este corpo roda num WORKER
                # THREAD (`asyncio.to_thread`), onde `asyncio.create_task` não
                # existe; sem passar o laço daqui, o passo 3 morria.
                self._repintar_apos_renumeracao(laco_do_daemon=laco)
            except Exception as exc:
                logger.warning("repintura_apos_renumeracao_falhou",
                               de_onde=de_onde, err=str(exc))

        tarefa = laco.create_task(asyncio.to_thread(_no_fio))
        # A REFERÊNCIA TEM DE SOBREVIVER: uma task só referenciada pelo laço
        # pode ser coletada no meio (documentado no `asyncio`), e a repintura
        # sumiria em silêncio — que é a mesma família do defeito que esta
        # função cura. O conjunto nasce sob demanda porque isto é um MIXIN:
        # ele não tem `__init__` próprio e cravar um aqui obrigaria toda classe
        # que o usa a chamá-lo.
        em_voo = getattr(self, "_repinturas_em_voo", None)
        if em_voo is None:
            em_voo = set()
            self._repinturas_em_voo = em_voo
        em_voo.add(tarefa)
        tarefa.add_done_callback(em_voo.discard)

    def _repintar_apos_renumeracao(
        self, laco_do_daemon: asyncio.AbstractEventLoop | None = None
    ) -> None:
        """As TRÊS repinturas de quem mexeu na fila de números. Nesta ordem.

        ``laco_do_daemon`` é o laço de eventos do daemon, e ele é
        **obrigatório quando este corpo roda fora da thread do laço** — que é
        o caso normal desde a RESPOSTA-QUE-CHEGA-TARDE-01, em que
        `_despachar_repintura` o joga num `asyncio.to_thread`. Só o passo 3 o
        usa; ver o comentário lá embaixo para a medição que o exige. ``None``
        significa "estou na thread do laço, ou não há laço nenhum" — o
        caminho síncrono dos dublês da suíte.

        Compartilhada por `identity.renumber` e `identity.number.set` porque o
        defeito é o mesmo nos dois: os dois escrevem a MESMA fila
        (`identity_registry`), e é dela que sai a lâmpada de jogador —
        `_apply_coop_player_leds` → `numeros_de_jogador()` → `_numero_exibido`
        → `slot_for`.

        1. **`coop.sync(force=True)` PRIMEIRO, e a ordem é o conserto.** Com
           `coop_enabled=True` a camada do co-op fica ACIMA do override
           por-uniq no merge do backend, e ela só é republicada no FIM de um
           ciclo CHEIO de `sync()` — que o `sync` só roda com
           `self._watch.poll() or activated or grab_degraded or vpad_morto or
           retry_needed or force` (`subsystems/coop.py`). **Renumerar não é
           nenhum desses**: o `/dev/input` não muda quando alguém troca um
           número. Sem o `force`, o passo 2 reafirmava a camada VELHA e a
           lâmpada só acertava no próximo hotplug.

           MEDIDO com os dois DualSense dela e o daemon vivo, lendo
           `/sys/class/leds`:

               identity.number.set sozinho ....... o `player_slot` troca,
                                                   lâmpada NENHUMA se move
               + player_leds_set por uniq ........ o daemon responde
                                                   "aplicado_em" — e nenhuma
                                                   lâmpada se move
               + coop.sync ....................... as duas seguem o número

           **Cura a janela GTK antiga junto**, e é por isso que ela mora aqui e
           não na aba: o cabeçalho da GTK tem exatamente o mesmo defeito, e um
           ramo "chama `coop.sync` quando o co-op está mandando" do lado de
           quem CLICA seria contorno — a hipótese tem de explicar o que já
           funcionava, e o que já funcionava era o hotplug.

        2. `reassert_resolved_outputs`: o DualSense reafirma o output já com o
           número novo — agora sobre a camada fresca do passo 1.
        3. `_schedule_external_tick`: os externos são repintados pelo tick
           lento, adiantado aqui para não esperar o intervalo cheio do poll.

        Custo: o `sync(force=True)` paga uma `discover_dualsense_evdevs()`
        (~10-40 ms, PERF-MULTI-CONTROLLER-01) no event loop. É o mesmo preço
        que o handler `coop.sync` já cobra, e renumerar é gesto MANUAL e raro —
        não é caminho quente. Nada aqui pode derrubar a renumeração, que já
        aconteceu: os três passos são defensivos.
        """
        if self.daemon is not None:
            with contextlib.suppress(Exception):
                from hefesto_dualsense4unix.daemon.subsystems.coop import (
                    get_coop_manager,
                )

                get_coop_manager(self.daemon).sync(force=True)

        reassert = getattr(self.controller, "reassert_resolved_outputs", None)
        if callable(reassert):
            reassert()
        schedule_external_tick = (
            getattr(self.daemon, "_schedule_external_tick", None)
            if self.daemon is not None
            else None
        )
        if not callable(schedule_external_tick):
            return
        if laco_do_daemon is None:
            # Sem laço de quem chamou: caminho síncrono (dublês da suíte, e o
            # ramo `except RuntimeError` do `_despachar_repintura`). Roda em
            # linha, que é onde ele já rodava.
            schedule_external_tick()
            return
        # O PASSO 3 VOLTA PARA A THREAD DO LAÇO, e isto é uma CURA, não um
        # arranjo. MEDIDO no journal da bancada dela em 07/09/2026, no mesmo
        # segundo em que `identity.renumber` reescreveu o `controllers.json`:
        #
        #     repintura_apos_renumeracao_falhou de_onde=identity.renumber
        #         err='no running event loop'
        #     RuntimeWarning: coroutine 'Daemon._sync_external_leds'
        #         was never awaited
        #
        # A CONTA: `_schedule_external_tick` (`daemon/lifecycle.py`) termina em
        # `asyncio.create_task(self._sync_external_leds(), ...)`, que EXIGE um
        # laço rodando NA THREAD ATUAL. Desde a RESPOSTA-QUE-CHEGA-TARDE-01
        # este corpo roda em `asyncio.to_thread` — worker thread, laço nenhum.
        # O `create_task` levantava `RuntimeError` e a coroutine já construída
        # ficava órfã, sem nunca rodar: os LEDs dos EXTERNOS (o Pro e o 8BitDo)
        # não eram repintados depois de renumerar, e o passo 3 dos três só
        # existia no comentário. Os passos 1 e 2 rodavam — por isso as lâmpadas
        # dos DualSense acertavam e o defeito passou despercebido.
        #
        # `call_soon_threadsafe` é a única ponte legítima worker→laço, e é ela
        # que devolve o `create_task` para a thread onde ele é válido.
        try:
            laco_do_daemon.call_soon_threadsafe(schedule_external_tick)
        except RuntimeError as exc:
            # Laço já fechado (desligamento). Não pode derrubar a repintura:
            # os passos 1 e 2 já aconteceram e a renumeração já valeu.
            logger.warning("tique_externo_nao_agendado", err=str(exc))

    async def _handle_identity_number_set(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        """Atribui o NÚMERO EXIBIDO de UM controle (PLAYER-01, 25/07).

        O comando que faltava. Até aqui, o projeto inteiro não tinha nenhuma
        forma de dizer "este controle é o 2": só existia o
        ``identity.renumber``, que COMPACTA todo mundo preservando a ordem
        relativa e mora na aba Início. A mantenedora clicava em "Player 2" na
        moldura de LEDs — que é APARÊNCIA, o desenho das 5 luzinhas —
        esperando trocar a IDENTIDADE, e o rótulo da tela prometia isso. Sem
        este handler, renomear o rótulo apenas pararia de prometer o que não
        existe; com ele, a expectativa dela ("escolho o número e o cabeçalho
        acompanha") passa a ser realizável.

        Nome: fica no namespace ``identity.`` porque escreve exatamente o
        mesmo estado que o ``identity.renumber`` (a fila de preferência dos
        dois registros, sob a mesma hierarquia de locks). E é ``number``, não
        ``player``, de propósito: ``app/actions/base.py:26`` adverte que
        "jogador" é OUTRO número — o do co-op, que o daemon aloca por vpad e
        que a aba Status exibe LADO A LADO com este. Batizar o comando de
        ``player`` seria acrescentar um sexto sentido à mesma palavra, que é
        o defeito de fundo que esta sprint existe para fechar.

        Params:
            uniq: MAC normalizado do controle (o mesmo campo ``uniq`` que o
                ``state_full`` publica e que ``led.set``/``trigger.set`` já
                aceitam como alvo).
            number: número desejado, 1..N entre os PRESENTES.

        Retorno ``{"ok": True, "number": N, "changed": {key: lugar}}`` ou
        ``{"ok": False, "reason": ...}``. ``changed`` traz só quem MUDOU de
        lugar na fila (mesma disciplina do R-15 no ``renumber``: relatório
        que não infla um no-op).

        O que ele escreve (NUM-01): a fila de preferência, nunca um "número
        absoluto". O número exibido é a COLOCAÇÃO do lugar entre quem está
        presente, então atribuir o número 2 a um controle é PERMUTAR os
        lugares que os presentes já ocupam — ver ``_set_number_locked``. Os
        lugares de quem está AUSENTE ficam intocados: diferente do
        "Renumerar agora", este gesto não rebaixa ninguém que não está na
        mesa.

        Gate de jogo aberto, teto de lock, offload em ``asyncio.to_thread`` e
        re-checagem de autoridade DENTRO dos locks: os quatro são os mesmos
        do ``identity.renumber`` e pelas mesmas razões (ver a docstring
        dele). Repintar o LED do controle que o jogo está usando no meio da
        partida é o mesmo erro do NUMA-03; e um ``acquire()`` sem teto neste
        método ``async`` penduraria o ÚNICO event loop do daemon, que é a
        classe de incidente do HANG-01.
        """
        uniq_raw = params.get("uniq")
        if not isinstance(uniq_raw, str) or not uniq_raw.strip():
            raise ValueError("identity.number.set: 'uniq' precisa ser string não vazia")
        numero = params.get("number")
        if not isinstance(numero, int) or isinstance(numero, bool) or numero < 1:
            raise ValueError(
                "identity.number.set: 'number' precisa ser inteiro >= 1"
            )
        # A key do registro é canônica (12-hex minúsculo). Um handle sem MAC
        # estável (fallback por path) não normaliza — cai no valor cru, que é
        # exatamente a key VOLÁTIL que o registro usa para ele.
        alvo = _norm_uniq(uniq_raw) or uniq_raw.strip()

        authority = (
            getattr(self.daemon, "display_authority", "unknown")
            if self.daemon is not None
            else "unknown"
        )
        if authority == "game":
            return {"ok": False, "reason": "sessao_de_jogo_aberta"}

        identity_registry = (
            getattr(self.daemon, "identity_registry", None)
            if self.daemon is not None
            else None
        )
        external_registry = (
            getattr(self.daemon, "external_registry", None)
            if self.daemon is not None
            else None
        )
        daemon = self.daemon

        def _authority_now() -> str:
            return (
                getattr(daemon, "display_authority", "unknown")
                if daemon is not None
                else "unknown"
            )

        try:
            changed = await asyncio.wait_for(
                asyncio.to_thread(
                    self._set_number_locked,
                    identity_registry,
                    external_registry,
                    alvo,
                    numero,
                    authority_check=_authority_now,
                ),
                timeout=_IDENTITY_RENUMBER_LOCK_TIMEOUT_SEC,
            )
        except asyncio.TimeoutError:
            logger.warning(
                "identity_number_set_lock_timeout",
                timeout_sec=_IDENTITY_RENUMBER_LOCK_TIMEOUT_SEC,
            )
            return {"ok": False, "reason": "lock_timeout"}
        except _RenumberAuthorityChangedError:
            logger.info("identity_number_set_abortado_por_jogo")
            return {"ok": False, "reason": "sessao_de_jogo_aberta"}
        except _NumeroAlvoAusenteError:
            logger.info("identity_number_set_alvo_ausente", uniq=alvo)
            return {"ok": False, "reason": "controle_ausente"}
        except _NumeroForaDaMesaError as exc:
            logger.info(
                "identity_number_set_numero_fora_da_mesa",
                uniq=alvo,
                pedido=numero,
                maximo=exc.maximo,
            )
            return {
                "ok": False,
                "reason": "numero_fora_da_mesa",
                "max": exc.maximo,
            }

        if changed:
            # As MESMAS três repinturas do renumber, e o `coop.sync(force=True)`
            # que faltava nas duas — ver `_repintar_apos_renumeracao` para a
            # medição no `/sys/class/leds` que provou a ordem. DESPACHADAS, e
            # não esperadas: ver `_despachar_repintura`.
            self._despachar_repintura("identity.number.set")

        return {"ok": True, "number": numero, "changed": changed}

    @staticmethod
    def _set_number_locked(
        identity_registry: Any,
        external_registry: Any,
        alvo: str,
        numero: int,
        authority_check: Callable[[], str] | None = None,
    ) -> dict[str, int]:
        """Corpo BLOQUEANTE do ``identity.number.set`` — só via ``to_thread``.

        A regra, em uma frase: **trocar de lugar o alvo e quem tem o número
        pedido** — os dois, e mais ninguém.

        **CORREÇÃO DE FATO, 29/08/2026 (TROCA-DE-PLAYER-01).** Este parágrafo
        dizia "pondo o alvo na posição pedida", e o corpo fazia
        ``pop``+``insert`` — um RODÍZIO, que empurra todos entre a origem e o
        destino. A tela prometia outra coisa em dezessete lugares do mockup
        aprovado (os 16 tooltips de botão e a legenda: *"Os dois trocam, os
        outros não se mexem"*), e a palavra dela de 28/08 é *"Trocar é TROCA,
        não fila"*. Quem estava errado era o daemon.

        Por que permutar em vez de reescrever 1..N (que é o que o
        ``identity.renumber`` faz): o conjunto de lugares dos presentes é
        deixado EXATAMENTE como estava — só muda quem ocupa qual. Assim, os
        lugares de quem está ausente não são tocados nem invadidos, e o gesto
        "quero que este seja o 2" não rebaixa em silêncio um controle que
        está guardado na gaveta (o efeito colateral que o "Renumerar agora"
        tem por construção, e que a mantenedora já mediu).

        Passo a passo, com os dois registros juntos (a fila é ÚNICA entre
        DualSense e externos — EXT-04/NUM-01, e é dessa unicidade que sai a
        garantia de nunca haver dois "Controle 1"):

        1. junta os PRESENTES dos dois registros como ``(lugar, key,
           registro)`` e ordena por lugar — esta é, por definição de
           ``slot_for``, a ordem em que eles exibem 1..N; **as duas recusas
           saem daqui, antes de qualquer escrita**, porque pertinência e
           contagem não dependem da ordem;
        1a. manda o registro dos DualSense ALINHAR o gravado com a tela
           (``alinhar_gravado_com_a_tela``) — sem isso o plano é calculado
           sobre uma mesa que não é a que ela está vendo — e relê a mesa se
           algo mudou de lugar;
        2. TROCA as posições ``indice_atual`` e ``numero - 1`` dessa lista;
        3. redistribui os MESMOS lugares, na ordem crescente, para a lista
           reordenada;
        4. entrega a cada registro só a fatia de keys que é dele — do lado
           DualSense por ``escolha_da_mao``, que faz a fila do momento
           concordar com a escolha (senão o congelamento a apaga em 4,0 s);
           do lado dos externos por ``compact``, que é onde eles moram.
           Os dois persistem sob o ``CONTROLLERS_FILE_LOCK``.

        Empate de lugar entre os dois lados (só possível por corrupção do
        arquivo) desempata a favor do DualSense — a MESMA regra do
        cross-check do ``load``, do ``merged_order_payload`` e do
        ``_posicao_locked``, para a ordem gravada e a exibida nunca
        discordarem.

        Erros (todos ANTES de qualquer escrita): alvo fora dos presentes →
        :class:`_NumeroAlvoAusenteError`; número acima da quantidade de
        presentes → :class:`_NumeroForaDaMesaError`. ``authority_check`` é a
        re-checagem F3 pós-acquire, idêntica à do ``_renumber_locked``.
        """
        with contextlib.ExitStack() as locks:
            for reg in (identity_registry, external_registry):
                acquire = getattr(reg, "lock_for_renumber", None)
                if callable(acquire):
                    locks.enter_context(acquire())

            if callable(authority_check) and authority_check() == "game":
                raise _RenumberAuthorityChangedError()

            def _mesa_presente() -> list[tuple[int, int, str, Any]]:
                """Os ASSENTOS dos dois registros (ligados e guardados), por lugar."""
                mesa: list[tuple[int, int, str, Any]] = []
                for ordem_kind, registry in enumerate(
                    (identity_registry, external_registry)
                ):
                    if registry is None:
                        continue
                    conectados = _chaves_dos_assentos(registry)
                    mesa.extend(
                        (lugar, ordem_kind, key, registry)
                        for key, lugar in registry.snapshot().items()
                        if key in conectados
                    )
                mesa.sort(key=lambda e: (e[0], e[1], e[2]))
                return mesa

            presentes = _mesa_presente()

            # AS DUAS RECUSAS VÊM ANTES DE QUALQUER ESCRITA, e é de propósito:
            # nenhuma delas depende da ORDEM. "O alvo está na mesa?" é
            # pertinência e "o número cabe?" é contagem — e o alinhamento
            # abaixo é uma permutação ENTRE OS ASSENTOS, que não muda nem o
            # conjunto nem o tamanho. Validar aqui é o que mantém a promessa
            # da docstring: comando recusado não toca o `controllers.json`.
            #
            # MEDIDO em 29/08/2026, e foi assim que este defeito nasceu: com o
            # alinhamento vindo primeiro, pedir um número fora da mesa devolvia
            # `numero_fora_da_mesa` E gravava o arquivo do zero — o arquivo
            # saía de INEXISTENTE para `{Blue: 1, Cosmic: 2}` numa chamada que
            # a casa acabara de recusar.
            if not any(e[2] == alvo and _ligado(e) for e in presentes):
                raise _NumeroAlvoAusenteError()
            if _fora_da_mesa(presentes, numero):
                raise _NumeroForaDaMesaError(sum(1 for e in presentes if _ligado(e)))

            # TROCA-DE-PLAYER-01: o plano é calculado sobre O QUE ELA VÊ. O
            # lugar GRAVADO e a FILA DO MOMENTO podem discordar (D-30 — quem
            # chegou primeiro manda, o gravado só desempata), e enquanto
            # discordam o `indice_atual` abaixo aponta para a mesa errada.
            # Medido em 29/08: gravado `A=1, B=2`, ela liga o B primeiro (tela
            # `B=1, A=2`), pede o 1 para o A -> `changed={}`, nada se move,
            # `ok:true` sobre coisa nenhuma. Alinhar antes é adiantar para o
            # instante do clique o MESMO congelamento que a mesa estável faz
            # sozinha 4,0 s depois; a regra automática não muda.
            alinhar = getattr(identity_registry, "alinhar_gravado_com_a_tela", None)
            if callable(alinhar) and alinhar():
                # O alinhamento mexeu nos lugares: a mesa tem de ser relida,
                # senão o plano sai sobre a foto velha — que é exatamente o
                # defeito que ele existe para fechar.
                presentes = _mesa_presente()

            indice_atual = next(
                pos for pos, e in enumerate(presentes) if e[2] == alvo
            )

            # TROCA, não rodízio — decisão dela, 28/08/2026: *"Trocar é TROCA,
            # não fila: pôr o azul no 1 faz quem era 1 virar 2. Ninguém repete
            # número, ninguém fica sem."* (`src/hefesto_dualsense4unix/interface/aba04.py`)
            #
            # ISTO SUBSTITUI UM `pop`+`insert`, e a diferença é medida: o
            # rodízio empurra TODOS entre a origem e o destino. Com quatro na
            # mesa, dar o 1 ao último renumerava três controles; a troca mexe
            # em dois. As duas coincidem exatamente quando o salto é de UM
            # (vizinhos), que é o único caso desenhado no mockup e o único que
            # a suíte de 25/07 exercitava — por isso a divergência atravessou um
            # mês. Medido em 55 casos (mesas de 1 a 5): coincidem em 35,
            # divergem em 20, e as 20 são todas de salto >= 2.
            #
            # O que NÃO muda: o conjunto de lugares dos presentes é o mesmo
            # (só troca de dono), então o ausente continua intocado — a
            # promessa que separa este gesto do "Renumerar agora".
            lugares = [e[0] for e in presentes]
            nova_ordem = list(presentes)
            indice_alvo = numero - 1
            nova_ordem[indice_atual], nova_ordem[indice_alvo] = (
                nova_ordem[indice_alvo],
                nova_ordem[indice_atual],
            )

            mudou: dict[str, int] = {}
            por_registro: dict[int, dict[str, int]] = {}
            for pos, (lugar_atual, ordem_kind, key, registry) in enumerate(
                nova_ordem
            ):
                novo_lugar = lugares[pos]
                if novo_lugar != lugar_atual:
                    mudou[key] = novo_lugar
                por_registro.setdefault(ordem_kind, {})[key] = novo_lugar
                del registry  # a fatia é escolhida pelo índice, não pelo objeto

            if identity_registry is not None and por_registro.get(0):
                # `escolha_da_mao`, não `compact`: o `compact` escreve só o
                # lugar GRAVADO, e a própria docstring dele diz que a fila do
                # momento "NÃO é tocada aqui de propósito". Com os controles
                # chegando em ondas diferentes, escrever só o gravado deixa a
                # escolha invisível — e o congelamento a APAGA 4,0 s depois,
                # da memória e do disco. Medido em 29/08.
                aplicar = getattr(identity_registry, "escolha_da_mao", None)
                if not callable(aplicar):
                    aplicar = identity_registry.compact
                aplicar(por_registro[0])
            if external_registry is not None and por_registro.get(1):
                external_registry.compact(por_registro[1])

            return mudou

    @staticmethod
    def _connected_keys(registry: Any) -> set[str]:
        """Keys CONECTADAS de um registro de identidade (R-15), com fallback.

        Registro sem ``snapshot_connected`` (dublê de teste, versão anterior)
        devolve o ``snapshot()`` inteiro: todo mundo conta como conectado e o
        plano degrada para a compactação global do HEAD — nunca levanta e
        nunca perde controle do plano.
        """
        if registry is None:
            return set()
        fn = getattr(registry, "snapshot_connected", None)
        if callable(fn):
            with contextlib.suppress(Exception):
                return {str(key) for key in fn()}
        with contextlib.suppress(Exception):
            return {str(key) for key in registry.snapshot()}
        return set()

    @staticmethod
    def _renumber_locked(
        identity_registry: Any,
        external_registry: Any,
        authority_check: Callable[[], str] | None = None,
    ) -> dict[str, int]:
        """Corpo BLOQUEANTE de `identity.renumber` — só via `asyncio.to_thread`.

        Extraído para nunca mais rodar direto no event loop (fix MEDIUM
        cross-cutting 2026-07-20, ver docstring do chamador). Devolve
        ``{}`` quando não há controle nenhum registrado (no-op seguro,
        idêntico ao HEAD). `authority_check` (F3): re-checagem da autoridade
        de exibição APÓS adquirir os locks — se um jogo abriu enquanto a
        thread esperava (inclusive a thread-zumbi de um `lock_timeout` já
        respondido), aborta com `_RenumberAuthorityChangedError` em vez de
        repintar LEDs no meio da partida.

        R-15 (auditoria 23/07), duas correções no PLANO da compactação:

        1. **Conectado primeiro.** Compactar o mapa inteiro incluía RESERVA
           de controle offline: com o 8BitDo desligado segurando um slot
           baixo, o "Renumerar agora" era um no-op — os conectados nunca
           desciam para a faixa 1..N porque a reserva já ocupava. Agora os
           CONECTADOS (``snapshot_connected``) descem para 1..N na ordem
           relativa atual e as reservas ausentes vão para N+1..M no MESMO
           mapping. A reserva não é dropada (a promessa D2 do sprint
           cores-e-led continua: replug recupera o número), só perde a fila.
           Registro sem ``snapshot_connected`` (dublê antigo) degrada para o
           comportamento anterior — todo mundo tratado como conectado.
        2. **Só o que mudou volta em ``renumbered``.** O retorno era o plano
           INTEIRO, então uma numeração já compacta respondia "4 controle(s)
           renumerado(s)" à GUI (que conta as chaves) — sucesso ruidoso de um
           no-op. O ``compact`` de cada registro já ignora chave sem mudança;
           aqui o relatório passa a dizer a mesma verdade, e o chamador pula
           o repaint/reassert quando nada mudou.

        NUM-01 (25/07) manteve as duas e trocou o que os inteiros SIGNIFICAM:
        o plano ordena e reescreve LUGARES NA FILA, não números de jogador.
        A consequência é que o item 1 deixou de ter efeito colateral. Antes,
        empurrar o ausente para N+1..M era rebaixá-lo de verdade — ele
        exibiria aquele número no replug, e era assim que "o gesto que
        conserta um controle estraga o outro" (o arquivo dela invertido
        dentro da mesma sessão). Agora empurrar o ausente só o põe atrás na
        fila: quem está na mesa conta 1..N sem ele, e quando ele voltar o
        número dele sai da contagem de novo. O algoritmo é o MESMO; o estrago
        morreu com a separação entre identidade e posição.
        """
        with contextlib.ExitStack() as locks:
            for reg in (identity_registry, external_registry):
                acquire = getattr(reg, "lock_for_renumber", None)
                if callable(acquire):
                    locks.enter_context(acquire())

            if callable(authority_check) and authority_check() == "game":
                raise _RenumberAuthorityChangedError()

            entries: list[tuple[bool, int, str, Any]] = []
            for registry in (identity_registry, external_registry):
                if registry is None:
                    continue
                conectados = IpcHandlersMixin._connected_keys(registry)
                entries.extend(
                    # R-15: a 1ª chave da ordenação é "está offline?" — False
                    # ordena antes, então os conectados ocupam 1..N e as
                    # reservas seguem em N+1..M preservando a ordem relativa.
                    (key not in conectados, slot, key, registry)
                    for key, slot in registry.snapshot().items()
                )
            if not entries:
                return {}

            entries.sort(key=lambda entry: (entry[0], entry[1]))
            renumbered: dict[str, int] = {}
            identity_map: dict[str, int] = {}
            external_map: dict[str, int] = {}
            for novo_lugar, (_offline, lugar_atual, key, registry) in enumerate(
                entries, start=1
            ):
                if lugar_atual != novo_lugar:
                    # R-15: relatório só do que MUDOU (a GUI conta as chaves
                    # para dizer quantos controles renumerou). NUM-01: o valor
                    # é o LUGAR NA FILA — para quem está na mesa ele coincide
                    # com o número exibido (os presentes ocupam 1..N), e para
                    # quem está fora é a posição na espera.
                    renumbered[key] = novo_lugar
                if registry is identity_registry:
                    identity_map[key] = novo_lugar
                else:
                    external_map[key] = novo_lugar

            if identity_registry is not None and identity_map:
                identity_registry.compact(identity_map)
            if external_registry is not None and external_map:
                external_registry.compact(external_map)

            return renumbered

    # --- estado ----------------------------------------------------------

    async def _handle_daemon_status(self, params: dict[str, Any]) -> dict[str, Any]:
        # MASCARA-01 (19/08): este handler É o gate de vida do
        # `hefesto-launch` — o wrapper grava o marker `last_run`, chama
        # `daemon.status` e só então faz o `exec` do jogo. Logo ele é o único
        # ponto da árvore que sabe, com certeza, que um jogo está SUBINDO
        # AGORA, e é onde o arming do R-04 ("o modo do perfil passa a ser
        # armado NO LAUNCH, antes de o jogo executar") deixa de depender de
        # sorte.
        #
        # Até aqui o arming só rodava na reconciliação de 1 Hz do
        # `dispatch_gamepad` — que o `_poll_loop` gateia em
        # `_gamepad_device is not None`. Com a emulação DESLIGADA no momento
        # do launch não havia vpad, logo não havia dispatch, logo o modo do
        # perfil NUNCA era armado: o jogo subia com a máscara errada e a
        # correção tardia batia no gate R-04, que a recusa com o jogo aberto.
        self._agendar_arming_do_launch()
        snap = self.store.snapshot()
        # ONDA0-Z5/T1: `snap.controller` já vira `None` na borda de queda
        # (`StateStore.clear_controller_state`, chamado por `lifecycle.py`) —
        # é essa escrita que faz este `bool(controller and ...)` responder
        # `False` para uma mesa vazia, em vez de repetir a última leitura boa
        # para sempre (ONDA0-Z5 §2.2-2.3, medido: connected: true/bt/75% com
        # zero controles na bancada).
        #
        # NÃO migrado para ler `self.controller` (handles abertos AGORA,
        # como `controller.list`): tentado nesta sprint e revertido — não há
        # teste medindo essa divergência aqui (ao contrário do `state_full`,
        # onde CONSERTO-1.7 mede a separação de propósito), mas manter a MESMA
        # fonte (store) que `state_full` usa é o que evita as três rotas
        # voltarem a divergir por um caminho novo.
        controller = snap.controller
        return {
            "connected": bool(controller and controller.connected),
            "transport": controller.transport if controller else None,
            "active_profile": snap.active_profile,
            # PONTE-CONFIRMADA-01 (19/08/2026): a ponte que cada jogo CONFIRMOU,
            # para a janela dizer "este jogo já sabe por onde entra" sem
            # reimplementar a leitura dos perfis. É de leitura pura: quem GRAVA
            # é o `ProfileManager.confirmar_ponte`, e só o gesto dela ou a
            # escolha dela na aba de perfil o chamam. Publicar aqui é o que tira
            # o carimbo do disco e o põe na frente de quem decide.
            #
            # BG-02 (25/08): a MESMA chave viaja no `state_full` desde hoje, e
            # a leitura é a mesma função — o que difere é só o teto. Este
            # caminho é o do GESTO e continua indo ao disco, para que a caixa
            # do jogo veja o carimbo no instante seguinte a confirmá-lo; o do
            # tique paga cache (`_pontes_confirmadas_no_tique`).
            "pontes_confirmadas": _pontes_confirmadas_seguro(),
            "battery_pct": controller.battery_pct if controller else None,
            # FEAT-DAEMON-PAUSE-RESUME-01: distingue pausado (vivo, sem input) de parado.
            "paused": bool(self.daemon is not None and self.daemon.is_paused()),
            # O-FREESTYLE-E-UMA-CAMADA-SO-01: o botão «Modo Freestyle» reflete isto.
            "freestyle_ligado": bool(self.store.freestyle_ligado),
            "native_mode": bool(
                self.daemon is not None and self.daemon.is_native_mode()
            ),
            # FEAT-EMULATION-GAMEMODE-LONGPRESS-01: modo jogo (emulacao suprimida).
            "emulation_suppressed": bool(
                self.daemon is not None
                and getattr(self.daemon, "_emulation_suppressed", False)
            ),
            # EMULACAO-NO-JOGO-01: estado do teclado emulado — o interruptor que
            # ele nunca teve, mais o MOTIVO de estar calado. Mesmo bloco do
            # `state_full` (mesma razão do `window_detect_*`: duas respostas que
            # divergem são duas verdades).
            "keyboard_emulation": self._keyboard_emulation_payload(),
            # JANELA-CEGA-01: o `daemon.status` não expunha campo
            # `window_detect_*` NENHUM — quem olhava o status não tinha como
            # saber que o perfil-por-jogo estava cego. Mesmo bloco do
            # `state_full`, para as duas respostas nunca divergirem.
            **self._window_detect_payload(),
        }

    def _keyboard_emulation_payload(self) -> dict[str, Any]:
        """Bloco `keyboard_emulation` publicado por `state_full` e `daemon.status`.

        EMULACAO-NO-JOGO-01. Ela desligou "o modo mouse teclado" e o teclado
        continuou emitindo Alt+Tab dentro do jogo — porque aquele interruptor
        governa só o mouse e o teclado não tinha interruptor NENHUM, nem chave
        neste payload. As quatro chaves respondem, em ordem, às quatro perguntas
        que a aba Emulação precisa fazer:

        - `enabled`   -- o interruptor (`config.keyboard_emulation_enabled`,
                         persistido em `keyboard_emulation.flag`);
        - `device_ativo` -- o teclado virtual existe agora (`_keyboard_device`);
        - `despachando`  -- ele emitiria tecla NESTE instante (é a conjunção
                         completa do gate do poll loop);
        - `bloqueio`  -- POR QUE não emitiria: `"desligada"`, `"sem_device"`,
                         `"modo_jogo"` (a supressão que ela chama de modo jogo),
                         `"vpad_suspenso_pelo_steam_input"` (o jogo assumiu a
                         ENTRADA — o defeito medido em 29/07; a saída continua
                         do Hefesto, MEDIDO em 06/08) ou `null` quando emite.

        A quinta chave é de outra natureza e entrou em 10/08/2026
        (TECLADO-QUE-NAO-DIGITA-01):

        - `osk_disponivel` -- há teclado na tela instalado na MÁQUINA. É o que
                         decide se o L3 (`__TOGGLE_OSK__`, o de fábrica)
                         abre alguma coisa ou só avisa que não tem o que abrir —
                         e, como nenhum dos nove atalhos de fábrica digita uma
                         LETRA, é também o que decide se existe algum caminho
                         para ESCREVER TEXTO com o controle.

        Por que sai DAQUI e não de um `shutil.which` na janela: num Flatpak a
        janela olharia dentro do sandbox e responderia sobre uma máquina que não
        é a dela. O daemon é quem enxerga o host e é quem vai spawnar o
        processo — a resposta tem de vir de quem executa.

        `getattr` defensivo em tudo: daemon/config dublados em teste não precisam
        conhecer os campos novos, e este handler roda a 10-20 Hz.
        """
        daemon = self.daemon
        cfg = getattr(daemon, "config", None) if daemon is not None else None
        enabled = bool(getattr(cfg, "keyboard_emulation_enabled", False))
        device_ativo = bool(getattr(daemon, "_keyboard_device", None) is not None)
        bloqueio = self._bloqueio_da_emulacao_de_desktop(
            enabled=enabled, device_ativo=device_ativo
        )
        # Pergunta ao `_OSKController` do daemon quando ele existe (o cache dele
        # já está quente) e cai na sonda de módulo quando não existe — que é o
        # caso enquanto a emulação de teclado está desligada, justamente quando
        # a janela mais precisa saber se ligar valeria alguma coisa. As duas
        # respostas têm o mesmo TTL e a mesma ordem de candidatos.
        osk_disponivel = False
        with contextlib.suppress(Exception):
            controlador = getattr(daemon, "_osk_controller", None)
            if controlador is not None:
                osk_disponivel = bool(controlador.disponivel())
            else:
                from hefesto_dualsense4unix.daemon.subsystems.keyboard import (
                    osk_disponivel_no_sistema,
                )

                osk_disponivel = bool(osk_disponivel_no_sistema())
        return {
            "enabled": enabled,
            "device_ativo": device_ativo,
            "despachando": bloqueio is None,
            "bloqueio": bloqueio,
            "osk_disponivel": osk_disponivel,
        }

    def _bloqueio_da_emulacao_de_desktop(
        self, *, enabled: bool, device_ativo: bool
    ) -> str | None:
        """Por que a emulação de DESKTOP não emitiria agora, ou `None` se emite.

        UM DONO SÓ, e é este método. O mouse e o teclado de desktop são calados
        pela MESMA conjunção — `lifecycle._poll_loop` decide os dois no mesmo
        `if` (`emu_active = not self._emulation_suppressed`, `motivo_jogo =
        self._jogo_no_controle_do_desktop()`) e só então pergunta, para cada um,
        se o device existe. Escrever a leitura duas vezes é como as duas
        respostas divergem: o teclado dizendo "modo jogo" e o mouse dizendo
        "ligado e feliz" no mesmo instante, sobre o mesmo controle.

        Só os dois termos que DIFEREM entram por parâmetro (`enabled` é a flag
        de cada um na config; `device_ativo` é `_mouse_device` ou
        `_keyboard_device`). A ordem das respostas é a de quem lê a tela: o
        interruptor primeiro, depois o device, depois o jogo — a primeira coisa
        a consertar é a primeira que aparece.

        Vocabulário (o mesmo dos dois payloads, e o que
        `app/actions/mouse_actions.BLOQUEIO_DO_MOUSE_EM_PORTUGUES` traduz):
        `"desligada"`, `"sem_device"`, `"modo_jogo"` e o que o predicado do
        daemon devolver (hoje `"vpad_suspenso_pelo_steam_input"`).
        """
        daemon = self.daemon
        if not enabled:
            return "desligada"
        if not device_ativo:
            return "sem_device"
        if bool(getattr(daemon, "_emulation_suppressed", False)):
            return "modo_jogo"
        predicado = getattr(daemon, "_jogo_no_controle_do_desktop", None)
        if callable(predicado):
            with contextlib.suppress(Exception):
                bruto = predicado()
                return bruto if isinstance(bruto, str) else None
        return None

    def _bloqueio_do_mouse(self) -> str | None:
        """Por que o cursor NÃO andaria agora, ou `None` se ele anda.

        MOUSE-SEM-RAZÃO-01 (25/08/2026, BG-02). *"Ela liga o mouse pelo
        controle, o cursor não anda, e a aba não diz por quê."* As três razões
        reais — o interruptor desligado, a permissão de `/dev/uinput` e o modo
        jogo — o daemon conhecia uma a uma e não publicava nenhuma.

        A permissão de `uinput` entra por `device_ativo`, e é a peça que a
        janela não tem como olhar sozinha: `UinputMouseDevice.start()` falha sem
        acesso ao nó e `_mouse_device` fica `None` com o interruptor EM PÉ (a
        flag persistida religa no boot; o device não sobe). Uma sonda de
        `os.access` na janela responderia pelo processo dela — dentro de um
        Flatpak, pelo sandbox — e não por quem abre o device.

        `getattr` defensivo: daemon/config dublados em teste não conhecem os
        campos, e isto roda no caminho do `state_full` (10-20 Hz).
        """
        daemon = self.daemon
        cfg = getattr(daemon, "config", None) if daemon is not None else None
        return self._bloqueio_da_emulacao_de_desktop(
            enabled=bool(getattr(cfg, "mouse_emulation_enabled", False)),
            device_ativo=getattr(daemon, "_mouse_device", None) is not None,
        )

    def _mouse_emulation_payload(self) -> dict[str, Any]:
        """Bloco `mouse_emulation` do `state_full` — o estado E a razão.

        As três chaves de sempre são FEAT-CLI-PARITY-01 (o `mouse status` da
        CLI lê daqui). As três novas são BG-02, e são o molde do vizinho
        `_keyboard_emulation_payload`, chave por chave, de propósito:

        - `device_ativo` -- o mouse virtual existe AGORA;
        - `despachando`  -- ele moveria o cursor neste instante;
        - `bloqueio`     -- por que não moveria (ver `_bloqueio_do_mouse`).

        Chamado sob o guard `daemon_cfg is not None` do `state_full`: sem config
        acessível o bloco continua OMITIDO, e o cliente lê a ausência como
        "estado indisponível" — que é o contrato desde o FEAT-CLI-PARITY-01.
        """
        daemon_cfg = getattr(self.daemon, "config", None) if self.daemon else None
        bloqueio = self._bloqueio_do_mouse()
        return {
            "enabled": bool(getattr(daemon_cfg, "mouse_emulation_enabled", False)),
            "speed": int(getattr(daemon_cfg, "mouse_speed", 6)),
            "scroll_speed": int(getattr(daemon_cfg, "mouse_scroll_speed", 1)),
            "device_ativo": getattr(self.daemon, "_mouse_device", None) is not None,
            "despachando": bloqueio is None,
            "bloqueio": bloqueio,
        }

    def _steam_input_payload(self) -> dict[str, bool]:
        """O PAR "exceção ativa" + "vpad suspenso" (JOGO-01, Entrega 2).

        A docstring de `subsystems/gamepad.steam_input_vpad_suspenso` já descrevia
        este payload como pendência: quem for dizer à usuária por que a emulação
        aparece desligada com o jogo aberto precisa dos DOIS valores, porque eles
        distinguem os dois desfechos possíveis do opt-in —

          - `excecao_ativa=True` + `vpad_suspenso=True`  → o jogo da allowlist
            está rodando com a ENTRADA entregue a ele (é o regime em que o R1
            dela emitia Alt+Tab, e agora o que cala o desktop). Só a entrada:
            cor, gatilhos e vibração seguem sendo do Hefesto — MEDIDO em 06/08
            (`CONTROLE-SONY-MEDIDO-01`, *A INVERSÃO*), e quem escrever a frase
            da aba a partir daqui não pode prometer o contrário;
          - `excecao_ativa=True` + `vpad_suspenso=False` → o jogo da allowlist
            está rodando com o vpad DE PÉ porque a suspensão não pôde ser armada
            (ver `suspend_vpads_for_steam_input`).

        Publicado no `state_full` porque `mode_of_state` (app/actions) hoje chama
        de "Controlar o PC" exatamente o primeiro caso — `stop_gamepad_emulation`
        zera `config.gamepad_emulation_enabled` mesmo com `persist=False` — e
        deixa CINZA o único botão que curava o problema dela. A correção mora na
        GUI (dono diferente); o dado sai daqui para ela não precisar adivinhar.
        """
        daemon = self.daemon
        return {
            "excecao_ativa": bool(getattr(daemon, "_steam_input_excecao", False)),
            "vpad_suspenso": bool(
                getattr(daemon, "_steam_input_vpad_suspenso", False)
            ),
        }

    def _jogo_steam_payload(self) -> dict[str, Any]:
        """Bloco `jogo_steam` do `state_full` — o TRI-ESTADO, inteiro.

        ABA-DO-JOGO-01. `lido` é a peça que não pode faltar: sem ela, `appid:
        null` responderia "não há jogo" e "o daemon acabou de subir e ainda não
        perguntou" com a mesma palavra, e a aba "No jogo" piscaria a cada
        restart do daemon (ver `StateStore.set_steam_jogo_appid`).

        Coerção defensiva nos dois campos, e ela é o de sempre nesta função:
        store dublado por `MagicMock` devolve um mock para qualquer atributo, e
        um mock no `result` estoura na serialização JSON do IPC — não aqui, mas
        no cliente, que é onde o defeito fica caro de achar.
        """
        lido = getattr(self.store, "steam_jogo_lido", None) is True
        appid_raw = getattr(self.store, "steam_jogo_appid", None)
        appid = (
            int(appid_raw)
            if isinstance(appid_raw, int) and not isinstance(appid_raw, bool)
            else None
        )
        return {"lido": lido, "appid": appid if lido else None}

    def _window_detect_payload(self) -> dict[str, Any]:
        """Bloco `window_detect_*` publicado por `state_full` e `daemon.status`.

        FEAT-WINDOW-DETECT-DIAG-01 (backend/healthy/last_class) + JANELA-CEGA-01
        (current_class, useful_age_sec, seeing, reason). Os quatro novos existem
        porque os três antigos, sozinhos, MENTIAM: medido ao vivo em 28/07, o
        daemon publicava `last_class="Hefesto-Dualsense4Unix"` (a própria
        janela) e `healthy=True` enquanto o backend devolvia `None` a 2 Hz, com
        `get_input_focus()` em `X.NONE` nas 10 amostras. `last_class` é STICKY e
        nunca decai; `healthy` é um trinco de mão única (ver a property no
        `StateStore` para o porquê de ele NÃO poder cair ainda).

        - `current_class`  -- a leitura CRUA do último tick (inclusive
                              "unknown"/None): a classe que o detector vê AGORA;
        - `useful_age_sec` -- há quantos segundos foi a última leitura ÚTIL
                              (None = nunca houve): é ela que denuncia a
                              cegueira ao lado do sticky;
        - `seeing`         -- houve leitura útil dentro da janela de
                              `WINDOW_DETECT_BLIND_AFTER_SEC` (decai e volta);
        - `reason`         -- POR QUE a última leitura não foi útil.

        `getattr` defensivo em tudo: store dublado em teste não precisa
        conhecer os campos novos.
        """
        idade_fn = getattr(self.store, "window_detect_useful_age", None)
        idade = idade_fn() if callable(idade_fn) else None
        seeing_fn = getattr(self.store, "window_detect_seeing", None)
        return {
            "window_detect_backend": _as_str_or_none(
                getattr(self.store, "window_detect_backend", None)
            ),
            "window_detect_healthy": bool(
                getattr(self.store, "window_detect_healthy", False)
            ),
            "window_detect_last_class": _as_str_or_none(
                getattr(self.store, "window_detect_last_class", None)
            ),
            "window_detect_current_class": _as_str_or_none(
                getattr(self.store, "window_detect_current_class", None)
            ),
            "window_detect_useful_age_sec": (
                round(float(idade), 1) if isinstance(idade, (int, float)) else None
            ),
            "window_detect_seeing": (
                bool(seeing_fn()) if callable(seeing_fn) else False
            ),
            "window_detect_reason": _as_str_or_none(
                getattr(self.store, "window_detect_reason", None)
            ),
        }

    async def _handle_daemon_pause(self, params: dict[str, Any]) -> dict[str, Any]:
        """Pausa o despacho de input sem matar o daemon (FEAT-DAEMON-PAUSE-RESUME-01)."""
        self.daemon.pause()
        return {"status": "ok", "paused": True}

    async def _handle_daemon_resume(self, params: dict[str, Any]) -> dict[str, Any]:
        """Retoma o despacho de input (FEAT-DAEMON-PAUSE-RESUME-01)."""
        self.daemon.resume()
        return {"status": "ok", "paused": False}

    async def _handle_freestyle_set(self, params: dict[str, Any]) -> dict[str, Any]:
        """Liga/desliga o Modo Freestyle — o botão «Modo Freestyle» da aba Jogar.

        O-FREESTYLE-E-UMA-CAMADA-SO-01 (28/09/2026), no lugar do `autoswitch.lock`
        (o cadeado de 23/07, que cedia a todo perfil de jogo). A palavra dela:
        *«Aperto o botão do freestyle e o jogo que eu tiver jogando vai ter essa
        config independente do perfil do jogo.»*  (noqa-acento: citação dela)

        `ligado` opcional: ausente → inverte.

        **LIGAR É O «ATIVAR» DO FREESTYLE NA ABA PERFIS**, e é o mesmo caminho:
        o `profile.switch` dele, com a ativação à mão, que liga o modo SEMPRE
        (`profiles.manager`, `D-2909-O-HEFESTO-ABRE-NA-ESCOLHA-DELA`). Ligado,
        nenhum caminho automático troca o perfil.

        **DESLIGAR DEVOLVE A ESCOLHA DELA NA HORA** (item 3 da decisão), sem
        depender do leitor de janela — no COSMIC sem portal o autoswitch não
        acha janela nunca. Com jogo vivo, o jogo volta por cima
        (`origin="launch"`), e a escolha fica a de antes; sem jogo, a escolha
        (`origin="system"`); sem escolha, nenhum perfil ativo (item 10, «Fica
        sem perfil», dela em 29/09 ~20h35). A trava da troca à mão solta junto,
        com a linha no diário.
        """
        from hefesto_dualsense4unix.profiles.loader import NOME_DO_PADRAO
        from hefesto_dualsense4unix.profiles.manager import (
            o_freestyle_manda,
            soltar_a_trava_da_mao,
        )

        pedido = params.get("ligado")
        if pedido is not None and not isinstance(pedido, bool):
            raise ValueError("freestyle.set: 'ligado' precisa ser boolean")
        novo = (not o_freestyle_manda(self.store)) if pedido is None else pedido
        if novo:
            resposta = await self._handle_profile_switch({"name": NOME_DO_PADRAO})
        else:
            soltar_a_trava_da_mao(self.store, "freestyle_desligado")
            resposta = await self._o_que_volta_sem_o_freestyle()
        resposta["status"] = "ok"
        resposta["freestyle_ligado"] = o_freestyle_manda(self.store)
        logger.info("freestyle_set", ligado=resposta["freestyle_ligado"])
        return resposta

    async def _o_que_volta_sem_o_freestyle(self) -> dict[str, Any]:
        """O botão apagado: o jogo vivo, ou a escolha dela, ou nenhum perfil.

        Quem responde "que jogo está vivo" é o dono do lançamento
        (`autoswitch.jogo_do_wrapper_vivo`, o marker do wrapper com o `AppId=`
        conferido na linha de comando), e "qual é o perfil dele" é a leitura
        única (`manager.perfil_do_appid`). A janela em foco não entra: com o jogo
        em outra tela, ela não diria nada — é o caso da
        `D-2709-O-PERFIL-DO-JOGO-ENTRA-NO-LANCAMENTO`. Sem jogo vivo, a escolha
        dela (`utils.session.a_escolha_dela`). Nenhum dos dois vira escolha: o
        gerente os põe por `apagar_o_freestyle`, que desliga o modo depois de
        o perfil entrar.

        As envs do lançamento se regravam nos três casos: ligado, cada
        `steam_app_<id>.env` dizia a máscara do Freestyle
        (`launch_env._o_freestyle_que_manda`), e o próximo jogo leria no `exec`
        a máscara de um modo que ela acabou de desligar (conferência de
        28/09/2026).
        """
        from hefesto_dualsense4unix.profiles.autoswitch import jogo_do_wrapper_vivo
        from hefesto_dualsense4unix.profiles.manager import perfil_do_appid
        from hefesto_dualsense4unix.utils.session import a_escolha_dela

        perfil = None
        with contextlib.suppress(Exception):
            appid = jogo_do_wrapper_vivo()
            perfil = perfil_do_appid(appid) if appid is not None else None
        # O flag do disco ainda diz «aceso» aqui (quem o apaga é o gerente,
        # depois): a pergunta vai com o botão como ele fica.
        nome, origem = (perfil.name, "launch") if perfil is not None else (
            a_escolha_dela(freestyle_ligado=False), "system")
        relatorio: dict[str, str] = {}
        self.profile_manager.apagar_o_freestyle(nome, origin=origem, relatorio=relatorio)
        if self.daemon is not None:
            with contextlib.suppress(Exception):
                from hefesto_dualsense4unix.daemon.launch_env import (
                    materialize_launch_env,
                )

                materialize_launch_env(self.daemon)
        return {"active_profile": self.store.active_profile, "secoes": dict(relatorio)}

    async def _handle_native_mode_set(self, params: dict[str, Any]) -> dict[str, Any]:
        """Liga/desliga o Modo Nativo — "release total" do controle (FEAT-NATIVE-MODE-01).

        `enabled` opcional: ausente → toggle. Solta o controle para o jogo
        (gatilhos Off, rumble passthrough, emulação off, autoswitch/hotkey
        gateados, pausado). Desligar restaura o último perfil.

        O pedido à mão LIGANDO grava o modo `native` no perfil ativo
        (O-MODO-SE-GRAVA-ONDE-ELE-MUDA-01, 29/09/2026): o setter recebe a porta
        (`grava_o_modo`) e grava depois do aparelho — ver :func:`_porta_que_grava`.
        """
        if self.daemon is None:
            raise RuntimeError("daemon indisponível")
        raw = params.get("enabled")
        if raw is None:
            enabled = not self.daemon.is_native_mode()
        elif isinstance(raw, bool):
            enabled = raw
        else:
            raise ValueError("native.mode.set exige 'enabled' boolean ou omitido")
        origem = origem_do_pedido(params)
        if enabled and origem == "manual":
            new_state = self.daemon.set_native_mode(
                enabled, origin=origem, grava_o_modo=_porta_que_grava(origem)
            )
        else:
            new_state = self.daemon.set_native_mode(enabled, origin=origem)
        return {"status": "ok", "native_mode": bool(new_state)}

    async def _handle_daemon_state_full(self, params: dict[str, Any]) -> dict[str, Any]:
        """Estado completo pra GUI consumir a 20Hz.

        FEAT-CLI-PARITY-01: inclui bloco `mouse_emulation` com enabled/speed/
        scroll_speed para o subcomando `hefesto-dualsense4unix mouse status` consultar via IPC.
        Quando `self.daemon` for None (contextos de teste ou modos legados),
        o bloco é omitido e o cliente trata como "estado indisponível".

        CLUSTER-IPC-STATE-PROFILE-01 (Bug A): preferimos `daemon._last_state`
        (último tick do poll loop) sobre `store.snapshot().controller` quando
        ambos disponíveis. Buttons saem de `state.buttons_pressed` (já
        consolidado em `backend_pydualsense.read_state` — armadilha A-09:
        nada de novos snapshots evdev no async loop). Fallback gracioso:
        se daemon ausente (testes legados), cai em store.controller_state;
        se ambos None, devolve neutro como antes.
        """
        snap = self.store.snapshot()
        # Bug A: prioriza estado LIVE do poll loop (daemon._last_state) sobre
        # snapshot do store. Em testes legados sem daemon injetado, cai no
        # store. Em ambos cenários, evita ler `_evdev.snapshot()` aqui (já
        # consolidado em buttons_pressed pelo poll loop).
        state = (
            getattr(self.daemon, "_last_state", None) if self.daemon else None
        ) or snap.controller

        # Bug A — diagnóstico de "state estagnado" quando hardware está
        # conectado mas todos os campos chegam neutros (sticks=128, gatilhos=0,
        # buttons vazio). Indica evdev_reader não inicializado ou backend HID
        # estagnado. Threshold por chamadas IPC (não por ticks).
        stale_warn_threshold = 3
        if (
            state is not None
            and self.controller.is_connected()
            and state.raw_lx == 128
            and state.raw_ly == 128
            and state.raw_rx == 128
            and state.raw_ry == 128
            and state.l2_raw == 0
            and state.r2_raw == 0
            and not state.buttons_pressed
        ):
            stale_count = self.store.bump("state_full.stale_neutral")
            if stale_count == stale_warn_threshold:
                logger.warning(
                    "state_stale_neutral_warning",
                    state_full_calls=stale_count,
                    hint="evdev_reader pode não ter conectado; HID-raw fallback estagnado",
                )

        buttons: list[str] = sorted(state.buttons_pressed) if state else []
        # ONDA0-Z5/T1: `state` (de `daemon._last_state or snap.controller`)
        # já vira `None` na borda de queda — as duas escritas que T1
        # acrescentou em `lifecycle.py` (`store.clear_controller_state()` e
        # `self._last_state = None`). Migrar `connected`/`transport`/
        # `battery_pct` para ler `self.controller.describe_controllers()`
        # (os handles abertos AGORA) foi tentado nesta sprint e REVERTIDO:
        # `state` aqui tem propósito medido e testado — é a leitura do
        # PRIMÁRIO no último tick do poll, e CONSERTO-1.7
        # (`test_conserto_1_7_o_ramo_sem_mesa_e_o_plural_do_doctor.py`) mede
        # que ela pode DIVERGIR do transporte de cada item de `controllers`
        # (que sim vem dos handles); `native_bt_fragil` depende dessa
        # separação para saber quando confiar na lista e quando cair na
        # regra antiga (só o primário). Colapsar as duas fontes aqui
        # reprovou três testes medidos — revertido de propósito.
        result: dict[str, Any] = {
            "connected": bool(state and state.connected),
            "transport": state.transport if state else None,
            "active_profile": snap.active_profile,
            "battery_pct": state.battery_pct if state else None,
            "l2_raw": state.l2_raw if state else 0,
            "r2_raw": state.r2_raw if state else 0,
            "lx": state.raw_lx if state else 128,
            "ly": state.raw_ly if state else 128,
            "rx": state.raw_rx if state else 128,
            "ry": state.raw_ry if state else 128,
            "buttons": buttons,
            "counters": snap.counters,
            # FEAT-DAEMON-PAUSE-RESUME-01: applet/GUI distinguem pausado de parado.
            "paused": bool(self.daemon is not None and self.daemon.is_paused()),
            # O-FREESTYLE-E-UMA-CAMADA-SO-01: o botão «Modo Freestyle» reflete isto.
            "freestyle_ligado": bool(self.store.freestyle_ligado),
            "native_mode": bool(
                self.daemon is not None and self.daemon.is_native_mode()
            ),
            # FEAT-PROFILE-MODE-01: origem do nativo ("manual"|"profile"|None) e
            # qual modo o perfil ativo ligou — a GUI mostra "Nativo (pelo
            # perfil)" e o comutador da aba Início reflete a origem.
            # `_as_str_or_none` blinda contra doubles de teste (MagicMock não é
            # serializável em JSON).
            "native_mode_origin": _as_str_or_none(
                getattr(self.store, "native_mode_origin", None)
            ),
            "mode_from_profile": _as_str_or_none(
                getattr(self.daemon, "_mode_from_profile", None)
                if self.daemon is not None
                else None
            ),
            # BUG-COOP-GRAB-SILENT-FAIL-01: estado observável do EVIOCGRAB do
            # primário ("off"|"pending"|"held"|"failed") — "failed" com gamepad
            # ligado = risco de input dobrado; a GUI/doctor avisam.
            "primary_grab_state": _as_str_or_none(
                getattr(
                    getattr(self.controller, "_evdev", None), "grab_state", None
                )
            ),
            # FEAT-EMULATION-GAMEMODE-LONGPRESS-01: modo jogo (emulacao suprimida).
            "emulation_suppressed": bool(
                self.daemon is not None
                and getattr(self.daemon, "_emulation_suppressed", False)
            ),
            # EMULACAO-NO-JOGO-01: interruptor do teclado emulado + motivo de ele
            # estar calado. Ver `_keyboard_emulation_payload` (mesmo bloco do
            # `daemon.status`).
            "keyboard_emulation": self._keyboard_emulation_payload(),
            # JOGO-01 (Entrega 2, pendência da docstring de
            # `steam_input_vpad_suspenso`): o par que explica "a emulação parece
            # desligada com o jogo aberto". Ver `_steam_input_payload`.
            "steam_input": self._steam_input_payload(),
            # FEAT-WINDOW-DETECT-DIAG-01 + JANELA-CEGA-01: saúde do detector de
            # janela do autoswitch (backend, sticky, leitura CRUA, idade da
            # última leitura útil e motivo da cegueira) — ver
            # `_window_detect_payload`.
            **self._window_detect_payload(),
        }
        # NUMA-05: sinal de autoridade de exibição (NUMA-01) para GUI/doctor —
        # a mesma leitura que o `defend_display`/merge-gate do backend usam,
        # SÓ exposição (nunca decide nada aqui).
        result["game_signal"] = self._game_signal_snapshot()

        # ABA-DO-JOGO-01 (10/08/2026): há jogo da Steam aberto AGORA, e qual.
        # Vem do store (sonda de 0,5 Hz do poll loop), NUNCA de um `pgrep` daqui
        # — este handler roda a 10 Hz e um subprocesso por chamada seria o poller
        # cego que esta casa já pagou uma vez.
        #
        # As duas chaves são o TRI-ESTADO inteiro, e viajam juntas de propósito
        # (ver `StateStore.set_steam_jogo_appid`): `lido=false` é "o daemon ainda
        # não perguntou", e é diferente de `lido=true, appid=null`, que é "não há
        # jogo". Quem consome — a visibilidade da aba "No jogo" — faz coisas
        # opostas nos dois casos.
        result["jogo_steam"] = self._jogo_steam_payload()

        # PONTE-CONFIRMADA-01 + BG-02 (25/08/2026): a ponte que cada jogo já
        # CONFIRMOU, ao lado do jogo aberto agora — as duas perguntas que o
        # editor de perfil faz sobre o mesmo jogo, no mesmo estado. Publicado
        # aqui porque só existia no `daemon.status`, e o tique é onde a janela
        # já olha; ver `_pontes_confirmadas_no_tique` para o teto de leitura.
        result["pontes_confirmadas"] = self._pontes_confirmadas_no_tique()

        # FEAT-DSX-MULTI-CONTROLLER-01: lista de controles conectados (uma entrada
        # por controle físico, com transporte e qual é o primário) para a GUI, o
        # tray e o applet mostrarem "N controles" sem uma chamada IPC separada.
        describe = getattr(self.controller, "describe_controllers", None)
        if callable(describe):
            controllers = describe()
            result["controllers"] = controllers
            # LEIGO-01b: o número do jogador de cada controle vem do daemon —
            # a GUI o rotulava por POSIÇÃO na lista (idx+1), que mente quando o
            # co-op está desligado (todos são o mesmo jogador) e quando um
            # índice é reusado depois de um jogador sair. `None` = não é jogador
            # agora; a UI omite o número em vez de inventar um.
            if self.daemon is not None and isinstance(controllers, list):
                from hefesto_dualsense4unix.daemon.subsystems.coop import (
                    resolve_player_numbers,
                )

                entries = [c for c in controllers if isinstance(c, dict)]
                with contextlib.suppress(Exception):
                    for entry, number in zip(
                        entries,
                        resolve_player_numbers(self.daemon, entries),
                        strict=True,
                    ):
                        entry["player"] = number
            # STATUS-01 + COR-05 + BT-03: enriquecimento POR CONTROLE físico —
            # slot de sessão, cor da lightbar (com dono da escrita), inputs ao
            # vivo e backend/motivo do vpad por jogador. Mora AQUI (no handler,
            # a 10 Hz com cache TTL), NUNCA em `describe_controllers()` — que
            # roda no caminho quente do FF do jogo e não pode fazer I/O de
            # arquivo. O suppress é a última linha de defesa da serialização
            # (daemon/controller dublados em teste); cada seção interna já é
            # defensiva por conta própria.
            if isinstance(controllers, list):
                with contextlib.suppress(Exception):
                    self._enriquecer_e_medir_o_ar(
                        result, [c for c in controllers if isinstance(c, dict)], state
                    )

        # DEDUP-06 (achado NOVO da revisão): físico em BT + Modo Nativo é
        # estruturalmente frágil — o SDL pode não enxergar o DualSense BT nem
        # SEM launch option (o backend evdev deferencia ao HIDAPI por VID/PID e
        # o HIDAPI não lê o hidraw BT). Fora do alcance do wrapper; a GUI e o
        # doctor avisam a partir DESTA flag.
        #
        # MESA-CHEIA-11/E1 (14/08/2026) — por que este bloco MUDOU DE LUGAR:
        # ele olhava só `result["transport"]`, que é o do PRIMÁRIO, e por isso
        # calava com o Controle 1 no cabo e os outros três no rádio (falso
        # negativo). Agora ele responde POR CONTROLE, e para isso precisa da
        # lista `controllers` já montada e já enriquecida com o `player_slot` —
        # daí ter descido para depois do bloco acima.
        entradas_de_controle = result.get("controllers")
        frageis = controles_bt_frageis(
            entradas_de_controle, native_mode=result["native_mode"]
        )
        # A mesa é conhecida quando a lista existe e traz alguém conectado.
        # Backend sem `describe_controllers` (fakes, MagicMock) não sabe QUEM
        # está na mesa: aí a flag antiga — o primário — continua valendo, e a
        # lista sai VAZIA de propósito, para a janela cair no texto genérico em
        # vez de nomear um controle que ela não sabe qual é.
        conhece_a_mesa = isinstance(entradas_de_controle, list) and any(
            isinstance(e, dict) and e.get("connected") for e in entradas_de_controle
        )
        result["native_bt_fragil_controles"] = frageis
        result["native_bt_fragil"] = bool(
            frageis
            if conhece_a_mesa
            else (result["native_mode"] and result["transport"] == "bt")
        )

        # CONTROLE-QUE-NAO-ENTROU-01 (09/08/2026): fica AO LADO do bloco
        # `controllers` de propósito — é a resposta à pergunta que aquele bloco
        # não consegue responder. `controllers` tem uma entrada por handle
        # ABERTO; um controle cuja probe abortou no kernel não tem handle
        # nenhum, e some da lista sem deixar rastro. Sem esta chave, a única
        # coisa que o produto tinha a dizer sobre ele era "Nenhum controle
        # conectado.".
        result["controles_sem_driver"] = self._controles_sem_driver_payload()

        # FEAT-DSX-CONTROLLER-SELECTOR-01: índice do controle-alvo de output
        # (None = TODOS / broadcast). getattr defensivo: backends sem o método
        # (FakeController) ou controller MagicMock em teste → None.
        get_target = getattr(self.controller, "get_output_target_index", None)
        target_index: int | None = None
        if callable(get_target):
            raw_target = get_target()
            if isinstance(raw_target, int) and not isinstance(raw_target, bool):
                target_index = raw_target
        result["output_target_index"] = target_index

        # O-SOM-DO-SISTEMA-E-O-DA-TELA-01 (21/09/2026): a saída e a entrada
        # PADRÃO do sistema, como o servidor de som as diz AGORA. Ela pediu
        # *"sincronia com os canais de saida de som e entrada de som do sistema
        # operacional"*, e sem este bloco a tela não tinha como saber sequer
        # qual é a saída da máquina.
        #
        # **NÃO CUSTA UM SUBPROCESSO POR TIQUE**, e é o ponto do desenho: o
        # valor foi lido pelo `ouvinte_do_som` quando MUDOU, e mora no daemon.
        # Perguntar `pactl get-default-sink` aqui seriam dois `fork` a 10 Hz.
        from hefesto_dualsense4unix.daemon.subsystems.ouvinte_do_som import (
            som_do_sistema_payload,
        )

        result["som_do_sistema"] = som_do_sistema_payload(self.daemon)

        # Paridade CLI-GUI: expõe estado da emulação de mouse se o daemon
        # dono da IPC tiver config acessível (FEAT-CLI-PARITY-01).
        #
        # BG-02 (25/08/2026): o bloco deixou de ser só `enabled/speed/scroll` e
        # passou a dizer POR QUE o cursor não anda — ver
        # `_mouse_emulation_payload`. Mesmo molde e mesmo vocabulário do
        # `keyboard_emulation` acima, porque é o mesmo gate do poll loop.
        daemon_cfg = getattr(self.daemon, "config", None) if self.daemon else None
        if daemon_cfg is not None:
            result["mouse_emulation"] = self._mouse_emulation_payload()
            # FEAT-DSX-GAMEPAD-FLAVOR-01: estado do gamepad virtual p/ GUI/applet.
            _flavor_da_sessao = str(getattr(daemon_cfg, "gamepad_flavor", "dualsense"))
            result["gamepad_emulation"] = {
                "enabled": bool(getattr(daemon_cfg, "gamepad_emulation_enabled", False)),
                "flavor": _flavor_da_sessao,
                # A MÁSCARA EFETIVA DE CADA APARELHO — MASCARA-NA-TELA-01,
                # 03/09/2026, e o pedido é dela: *"é uma máscara por controle.
                # Mesmo caso do anterior."*
                #
                # O REGISTRO POR APARELHO EXISTE DESDE 15/08 (a decisão dela,
                # MÁSCARA-POR-JOGADOR-01) e `mascara_efetiva` já é consultada na
                # criação de todo vpad — os três degraus do daemon foram
                # fechados em 29/08 (`virtual_pad`, `coop`, `gamepad`). O que
                # faltava era a TELA: `mesa_viva` lia o `flavor` da SESSÃO e
                # repetia o mesmo valor nos quatro cartões, então a escolha por
                # aparelho existia no disco e não aparecia em lugar nenhum.
                #
                # `flavor` continua sendo o da sessão, e é ele que vale para
                # quem não escolheu — a herança é a semântica do registro, não
                # uma segunda regra escrita aqui.
                "por_aparelho": _mascaras_por_aparelho(self),
                # O CAMINHO — MODO-DE-CONEXAO-01, 13/09/2026. É por ele que o
                # chip de modo da aba Jogar acende, e não pela máscara: com o
                # cartão do P1 em Xbox 360 o chip «Sony DualSense» ficava aceso
                # porque a tela lia a máscara e caía no `flavor` da sessão. O
                # `backend` abaixo não separa o Xbox escolhido do DualSense que
                # degradou para `uinput`; este campo separa.
                "caminho": _caminho_publicado(self.daemon),
            }
            # UHID-04: backend do vpad primário VIVO ("uhid" = DualSense Edge real
            # 0x0df2, "uinput" = Xbox/fallback). O botão de Launch Options escolhe a
            # variante por aqui: só o "uhid" tem PID próprio e desduplica por
            # IGNORE_DEVICES; no flavor dualsense com backend "uinput" (uhid não
            # subiu) não há launch option que desduplique — a GUI avisa em vez de
            # prometer. ff_supported/plays saem no bloco rumble_ff abaixo.
            gp_dev = getattr(self.daemon, "_gamepad_device", None)
            if gp_dev is not None:
                with contextlib.suppress(Exception):
                    result["gamepad_emulation"]["backend"] = str(
                        getattr(gp_dev, "backend", "") or ""
                    )
                with contextlib.suppress(Exception):
                    result["gamepad_emulation"]["ff_supported"] = bool(
                        getattr(gp_dev, "ff_supported", False)
                    )
                # VPAD-05 — degradação NUNCA silenciosa: flavor dualsense em
                # backend uinput = vpad sem hidraw (vibração in-game morta) e
                # sem launch option segura. O dado honesto sai AQUI; o banner
                # da GUI (fase 2) e o doctor só consomem. `degraded_motivo` é
                # o que a factory pendurou no vpad ("uhid_indisponivel",
                # "uhid_start_falhou", "uhid_bind_falhou",
                # "uhid_vetado_pelo_chamador").
                with contextlib.suppress(Exception):
                    # MODO-DE-CONEXAO-01: e só quem PEDIU o canal do DualSense
                    # degrada. O caminho Xbox em `uinput` é a escolha dela, e a
                    # pergunta tem um dono só (`motivo_da_degradacao`).
                    from hefesto_dualsense4unix.integrations.virtual_pad import (
                        motivo_da_degradacao,
                    )

                    motivo = motivo_da_degradacao(gp_dev)
                    result["gamepad_emulation"]["degraded"] = motivo is not None
                    if motivo is not None:
                        result["gamepad_emulation"]["degraded_motivo"] = motivo
                # CANAL-SEM-VOZ-01 (17/09/2026) — CAMPO NOVO, DONO NOVO.
                #
                # `degraded` acima e `dedup_ok` abaixo respondem *"o canal caiu
                # sem ela pedir?"*, e a resposta para o caminho Xbox é NÃO —
                # PS-L3-MASCARA-01, 14/09/2026, decisão dela: o uinput do
                # caminho Xbox é ESCOLHA, não degradação. Os dois continuam
                # dizendo íntegro, como ela decidiu.
                #
                # ESTE CAMPO RESPONDE OUTRA PERGUNTA, que nenhum dos dois
                # respondia: *"o jogo está vendo um DualSense por um canal que
                # não carrega as dez linhas `uhid` do mapa?"*. Com a máscara
                # DualSense de pé e o caminho Xbox, a tela diz «Sony DualSense»
                # e o giroscópio não existe — foi o que ela mediu no FICTICIO03
                # em 17/09, e o produto não tinha onde dizer isso.
                #
                # A FRASE NA TELA NÃO É DAQUI. Ordem dela de 07/09 (portão
                # `scripts/check_a_tela_nao_confessa.py`): aqui sai o DADO, e a
                # redação de qualquer aviso é dela.
                with contextlib.suppress(Exception):
                    from hefesto_dualsense4unix.integrations import (
                        canal_sem_imu as _sem_imu,
                    )

                    sem_imu = _sem_imu.canal_sem_imu_do_vpad(gp_dev)
                    result["gamepad_emulation"]["canal_sem_imu"] = sem_imu
                    if sem_imu:
                        result["gamepad_emulation"]["canal_sem_imu_linhas"] = list(
                            _sem_imu.chaves_fora_do_ar()
                        )
            # DEDUP-06 — guard anti-veneno: `dedup_ok` agregado POR JOGADOR
            # (P1 + todos os vpads do co-op). `degraded` acima fala SÓ pelo
            # primário; um jogador do co-op em uinput com o IGNORE congelado
            # na env do jogo é AQUELE jogador com zero controle — o guard é
            # quem torna isso visível (GUI/doctor consomem daqui). O log de
            # transição (`dedup_broken`) sai na materialização do launch_env,
            # nunca aqui (o state_full roda a 20 Hz — seria flood).
            with contextlib.suppress(Exception):
                from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                    dedup_status,
                )

                dedup_ok, motivos = dedup_status(self.daemon)
                result["gamepad_emulation"]["dedup_ok"] = dedup_ok
                if motivos:
                    result["gamepad_emulation"]["dedup_motivo"] = ", ".join(motivos)
            # GUI-05 item 3 — honestidade do dedup: `wrapper_used` responde se
            # o jogo em foco (janela `steam_app_N`) PASSOU pelo hefesto-launch
            # (marker `last_run` gravado pelo wrapper, janela de ~120s até a
            # 1ª detecção do appid). true = passou; false = jogo aberto SEM o
            # wrapper (as envs de dedup nunca chegaram ao processo); null =
            # nenhum jogo detectado. O FATO 0 do estudo 2026-07-18: o
            # `dedup_ok` sozinho era falso-tranquilizante — daqui em diante um
            # jogo sem wrapper também derruba o `dedup_ok` (com motivo),
            # exceto em Modo Nativo/emulação off (não há env que importe).
            result["gamepad_emulation"]["wrapper_used"] = None
            with contextlib.suppress(Exception):
                wrapper_used = self._wrapper_used_now()
                result["gamepad_emulation"]["wrapper_used"] = wrapper_used
                if (
                    wrapper_used is False
                    and result["gamepad_emulation"].get("enabled")
                    and not result.get("native_mode")
                    and result["gamepad_emulation"].get("dedup_ok", False)
                ):
                    result["gamepad_emulation"]["dedup_ok"] = False
                    motivo_atual = result["gamepad_emulation"].get("dedup_motivo")
                    result["gamepad_emulation"]["dedup_motivo"] = (
                        f"{motivo_atual}, jogo_sem_wrapper"
                        if motivo_atual
                        else "jogo_sem_wrapper"
                    )
            # MASCARA-01 (19/08): a máscara que o PERFIL do jogo promete vs a
            # que está de pé no aparelho. Medido na madrugada de 18→19/08: o
            # perfil dizia `xbox`, a bandeira viva dizia `dualsense`, e a
            # contradição saía escrita na MESMA linha do
            # `steam_app_<appid>.env` sem que nada agisse — o melhor detector
            # de divergência da árvore era só texto. Aqui ele vira dado.
            #
            # Leitura de MEMÓRIA: quem mede é a materialização do launch_env
            # (borda de transição, `_publicar_divergencias`), nunca este
            # handler — o `state_full` roda a 10-20 Hz e ler perfis do disco
            # aqui seria I/O no caminho quente (a mesma disciplina do
            # `dedup_broken`).
            #
            # Duas chaves porque são duas perguntas: `mascara_divergente` é o
            # ALARME (o jogo está em cena AGORA e vê máscara diferente da que
            # ela escolheu); `mascara_divergencias` é a lista inteira, onde a
            # divergência de um jogo fechado é só antecipação — normal, e a
            # GUI decide se mostra.
            result["gamepad_emulation"]["mascara_divergente"] = None
            result["gamepad_emulation"]["mascara_divergencias"] = []
            with contextlib.suppress(Exception):
                from hefesto_dualsense4unix.daemon.launch_env import (
                    divergencias_publicadas,
                )

                divergencias = divergencias_publicadas(self.daemon)
                result["gamepad_emulation"]["mascara_divergencias"] = divergencias
                em_cena = [d for d in divergencias if d.get("em_cena")]
                if em_cena:
                    result["gamepad_emulation"]["mascara_divergente"] = em_cena[0]
            # PERFIL-MUDO-01 (10/08/2026): o perfil DAQUELE jogo que não entrou.
            # O daemon já sabia e só contava ao journal — quatro linhas de
            # `profile_select_catch_all_sem_autoridade_em_jogo` enquanto ela
            # jogava o Ficticio03 com o controle duplicado, e a janela muda. Aqui
            # o fato vira estado, e a janela passa a poder dizer.
            result["perfil_do_jogo_que_nao_entrou"] = self._perfil_que_nao_entrou()
            # FEAT-DSX-COOP-LOCAL-01: estado do co-op local (toggle + nº de
            # jogadores ativos) p/ GUI/applet/CLI.
            coop_mgr = getattr(self.daemon, "_coop_manager", None)
            players_raw = coop_mgr.player_count() if coop_mgr is not None else 1
            result["coop"] = {
                "enabled": bool(getattr(daemon_cfg, "coop_enabled", False)),
                # coerção defensiva: em testes o daemon pode ser MagicMock e
                # player_count() devolver um mock não-serializável.
                "players": players_raw if isinstance(players_raw, int) else 1,
            }
            # QUEM-É-QUEM-01 (15/08/2026) — o número vira TABELA.
            # `players: 4` responde "quantos"; nunca respondeu "quem". Com os
            # quatro controles dela na mesa, "o vpad do jogador 2 é alimentado
            # por qual controle?" só se respondia apertando botão em cada um,
            # quatro vezes, à mão — e o daemon SABIA a resposta o tempo todo (é
            # ele que cria cada vpad a partir de um físico). A lista sai de
            # `CoopManager.mesa`, que documenta o contrato de cada campo, a
            # decisão de privacidade do MAC e a E3 (`nome_divergente`).
            #
            # `players` FICA, e não é redundância: ele é lido pela CLI, pelo
            # applet e por `status_actions` desde a FEAT-DSX-COOP-LOCAL-01, e
            # continua sendo a contagem barata. O que muda é que agora existe
            # a lista ao lado — a chave nova nunca substitui a velha.
            #
            # Lista SEMPRE presente (vazia no pior caso): shape estável para
            # GUI/CLI/applet, que assim nunca precisam distinguir "daemon
            # antigo" de "mesa vazia" — e uma lista vazia já diz a verdade.
            result["coop"]["mesa"] = []
            if coop_mgr is not None:
                with contextlib.suppress(Exception):
                    mesa = coop_mgr.mesa()
                    if isinstance(mesa, list):
                        result["coop"]["mesa"] = [
                            item for item in mesa if isinstance(item, dict)
                        ]
            # EXT-COUNT-01 (25/07): quantos controles EXTERNOS (Nintendo Pro,
            # 8BitDo…) o daemon numerou mas NÃO adota. `coop.players` conta só
            # quem tem vpad do hefesto — com 2 DualSense e 2 Pro vivos ele diz
            # "2", e quem lê de fora conclui que só há 2 controles. Os
            # externos são read-only POR DECISÃO DE PRODUTO (numerar e acender
            # o LED certo ≠ adotar o controle), então o número certo não é
            # inflar `players`: é dizer os dois. Leitura de um `set` em
            # memória mantido pelo tick lento — ZERO enumeração de /dev/input
            # neste caminho (o state_full roda a 10 Hz).
            registro_ext = getattr(self.daemon, "external_registry", None)
            conectados = getattr(registro_ext, "snapshot_connected", None)
            if callable(conectados):
                with contextlib.suppress(Exception):
                    vistos = conectados()
                    if isinstance(vistos, (set, frozenset)):
                        result["coop"]["externals"] = len(vistos)
            # CONTAGEM-E-COOP-01 (29/07): o co-op era derrubado EM SILÊNCIO.
            # Quando um jogo da allowlist de Steam Input entra em sessão,
            # `suspend_vpads_for_steam_input` chama `CoopManager.disable()` e
            # dois ou três jogadores desaparecem sem uma palavra — `players`
            # volta a 1 no tique seguinte e a janela não tinha como distinguir
            # "ela desligou o co-op" de "o jogo derrubou o co-op".
            #
            # Duas chaves porque são duas perguntas: `derrubado_por_steam_input`
            # é o gatilho do aviso; `secundarios_derrubados` é QUANTOS jogadores
            # extras caíram (P2+; o P1 não é jogador do co-op e a queda dele já
            # tem observável próprio em `steam_input.vpad_suspenso`). Vale
            # exatamente enquanto a suspensão vale — as duas saídas dela zeram o
            # contador (ver `subsystems/gamepad.steam_input_coop_derrubados`).
            #
            # Fora do bloco `steam_input` de propósito: aquele payload é
            # travado por igualdade exata em teste de outra frente, e o fato é
            # do co-op — o lugar dele é aqui, ao lado de `players`.
            derrubados = getattr(self.daemon, "_steam_input_coop_derrubados", 0)
            if not isinstance(derrubados, int) or isinstance(derrubados, bool):
                # Blindagem de serialização (mesma do `players` acima): daemon
                # dublado por MagicMock devolveria um mock não-serializável.
                derrubados = 0
            result["coop"]["derrubado_por_steam_input"] = derrubados > 0
            result["coop"]["secundarios_derrubados"] = derrubados
            # FEAT-RUMBLE-POLICY-01: expõe política e mult efetivo ao estado.
            # L1: a observabilidade vem da ORIGEM VIVA — `daemon._last_auto_mult`,
            # o multiplicador auto mais recente, atualizado pela política que de
            # fato roda (`reassert_rumble` no poll loop / `apply_rumble_policy`
            # no rumble.set). O antigo `_rumble_engine` NÃO é instanciado no
            # daemon real (não existe esse atributo), então a leitura caía sempre
            # no fallback 1.0 — código morto. O RumbleEngine segue em uso por
            # testes/legado; só deixou de ser a fonte aqui.
            rumble_mult_applied = float(getattr(self.daemon, "_last_auto_mult", 1.0))
            result["rumble_policy"] = str(getattr(daemon_cfg, "rumble_policy", "balanceado"))
            result["rumble_policy_custom_mult"] = float(
                getattr(daemon_cfg, "rumble_policy_custom_mult", 0.7)
            )
            result["rumble_mult_applied"] = rumble_mult_applied
            # VIBRACAO-POR-MOTOR-01 (04/09/2026): a BARRA de cada motor, POR
            # PEÇA. Sem isto a aba 05 desenha a barra onde ela ESTAVA, não onde
            # ela está — grava por `rumble.motores.set` e nunca lê de volta.
            #
            # A FONTE É A MESMA QUE O MOTOR LÊ, e isso não é economia de
            # linhas: `gamepad._motores_do_perfil_ativo` é o mapa memoizado que
            # `apply_game_rumble` multiplica. Uma segunda leitura do disco aqui
            # poderia pintar um número que o motor não está usando — que é
            # exatamente o "aplicado" falso que esta casa passou 04/09
            # arrancando.
            #
            # SÓ QUEM TEM OPINIÃO ENTRA no mapa (o irmão `set_rumble_scales` faz
            # igual): peça ausente vale `rumble_motor_pct_padrao`, publicado ao
            # lado para a tela não digitar o 100.
            result["rumble_motores"] = {}
            result["rumble_motor_pct_padrao"] = MOTOR_PCT_PADRAO
            with contextlib.suppress(Exception):
                from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                    _motores_do_perfil_ativo,
                )

                result["rumble_motores"] = {
                    uniq: {"forte_pct": par[0], "fraco_pct": par[1]}
                    for uniq, par in _motores_do_perfil_ativo(self.daemon).items()
                }

            # SPRINT-GAME-RUMBLE-01: diagnóstico de rumble in-game + estado do
            # rumble. `plays` = nº de "play" de FF que o JOGO pediu nos vpads
            # (P1 + co-op) desde a criação. Em 0 durante o jogo = o jogo NÃO
            # enxerga o vpad (ex.: máscara DualSense atraindo o hidraw do
            # físico). `passthrough` (rumble_active is None) distingue "jogo
            # controla a vibração" de "fixo (teste pela GUI)" — a GUI não tinha
            # como saber em qual estado estava.
            # REPLICA-03: além do agregado (compat), expõe contadores POR VPAD
            # (`per_vpad`) — o agregado escondia QUAL vpad recebeu o quê
            # (telemetria cega do estudo 2026-07-18). `player` é o número do
            # JOGADOR dono deste vpad — ver o bloco MESA-CHEIA-12 logo abaixo.
            # GYRO-03: cada vpad viaja com o SEU espelho de motion (o
            # `PhysicalReportReader` do P1 mora em `daemon._motion_reader`;
            # o de cada jogador do co-op, em `player.motion_reader`) — é dele
            # que sai o `motion_hz` (taxa REAL de entrega ao /dev/uhid).
            vpads: list[tuple[int, Any, Any]] = []
            coop_mgr = getattr(self.daemon, "_coop_manager", None)
            # MESA-CHEIA-12 (15/08/2026): o `player` de cada bloco é o número do
            # CONTROLE que alimenta este vpad, e tem de sair da MESMA função que
            # produziu `controllers[].player` — é por esse inteiro que a GUI casa
            # card↔vpad (`controller_card._bloco_do_vpad`, dono único do
            # casamento). Enquanto o número publicado era o `player_index` cru,
            # os dois lados coincidiam por construção; agora que ele é a fila de
            # chegada, ler `player_index` aqui cruzaria os fios — o card de um
            # controle mostraria a telemetria do vpad de OUTRO. As condições
            # espelham `resolve_player_numbers`: sem co-op existe um vpad só e
            # ele é o jogador 1.
            numeros_por_mac: dict[str, int] = {}
            if (
                bool(getattr(getattr(self.daemon, "config", None), "coop_enabled", False))
                and coop_mgr is not None
            ):
                with contextlib.suppress(Exception):
                    numeros_por_mac = dict(coop_mgr.player_indexes())
            gp_device = getattr(self.daemon, "_gamepad_device", None)
            if gp_device is not None:
                primario = _as_str_or_none(
                    getattr(self.controller, "primary_uniq", None)
                )
                vpads.append(
                    (
                        int(numeros_por_mac.get(primario or "", 1) or 1),
                        gp_device,
                        getattr(self.daemon, "_motion_reader", None),
                    )
                )
            if coop_mgr is not None:
                players = getattr(coop_mgr, "_players", {})
                if isinstance(players, dict):
                    vpads.extend(
                        (
                            int(
                                numeros_por_mac.get(
                                    mac, getattr(p, "player_index", 0) or 0
                                )
                                or 0
                            ),
                            p.vpad,
                            getattr(p, "motion_reader", None),
                        )
                        for mac, p in players.items()
                        if getattr(p, "vpad", None) is not None
                    )
            ff_plays = 0
            ff_nao_nulos = 0
            ff_descartados = 0
            ff_v2 = 0
            # QUEM ESCREVEU-01: agregados dos dois silêncios que a tela lia
            # como "o jogo não pediu nada".
            ff_paradas = 0
            ff_estranhos = 0
            ff_last: tuple[int, int] = (0, 0)
            per_vpad: list[dict[str, Any]] = []
            from hefesto_dualsense4unix.daemon.subsystems.coop import (
                identidade_do_vpad,
            )

            for player_num, vp, motion_reader in vpads:
                with contextlib.suppress(Exception):
                    ff_plays += int(getattr(vp, "ff_play_count", 0) or 0)
                    # RUMBLE-QUE-NAO-SE-SENTE-01: agregados irmãos do `plays`,
                    # somados na MESMA varredura (a tela lê o total; o
                    # `per_vpad` é quem responde "qual jogador").
                    ff_nao_nulos += int(getattr(vp, "ff_nao_nulo_count", 0) or 0)
                    ff_descartados += int(getattr(vp, "ff_descartado_count", 0) or 0)
                    ff_v2 += int(getattr(vp, "ff_v2_count", 0) or 0)
                    ff_paradas += int(getattr(vp, "ff_parada_sdl_count", 0) or 0)
                    ff_estranhos += int(
                        getattr(vp, "ff_report_estranho_count", 0) or 0
                    )
                    last = getattr(vp, "ff_last_sent", None)
                    if isinstance(last, tuple) and len(last) == 2 and last != (0, 0):
                        ff_last = (int(last[0]), int(last[1]))
                with contextlib.suppress(Exception):
                    # coerção defensiva: em testes o vpad pode ser MagicMock e
                    # `backend` devolver um mock não-serializável.
                    backend = getattr(vp, "backend", None)
                    # GYRO-03: `motion_streaming` = o vpad está no modo "o
                    # reader é o relógio" (gyro/accel/touch espelhados do
                    # físico); `motion_hz` = taxa de entrega do reader (EMA,
                    # pós-throttle) — 0.0 sem reader (uinput/sem físico) ou
                    # com o fluxo parado. Tipagem estrita nas duas leituras:
                    # um MagicMock nunca vira True/taxa fantasma no payload.
                    streaming = getattr(vp, "motion_streaming", False)
                    hz_raw = getattr(motion_reader, "emit_hz", 0.0)
                    # QUEM-É-QUEM-01 / E2: o bloco passa a carregar a IDENTIDADE
                    # do nó — `vpad_uniq` (o `02:fe:…` que sai no `HID_UNIQ` do
                    # sysfs), `vpad_nome` e `vpad_indice`. O objeto sempre soube
                    # os três e nunca os publicava, e por isso `player` era a
                    # única ponte entre esta lista e `controllers[]`: um inteiro
                    # que não diz em que dispositivo do kernel olhar. Vem da
                    # MESMA função que monta o `coop.mesa` — duas descrições do
                    # mesmo vpad se afastariam na primeira mudança. O
                    # `vpad_backend` dela é descartado aqui: `backend`, logo
                    # abaixo, já é esse mesmo fato com o nome que esta lista
                    # sempre usou.
                    identidade = identidade_do_vpad(vp)
                    # QUEM-SEGURA-O-NOSSO-NO-01 (20/08/2026): o produto passa a
                    # DECLARAR qual nó do kernel ele é. O `identidade_do_vpad`
                    # acima responde "quem este vpad diz ser" (`uniq`, nome,
                    # índice) e é leitura pura do objeto; estes quatro campos
                    # respondem "onde ele está" e exigem o sysfs — por isso
                    # moram em `integrations/no_do_vpad`, atrás de cache, e não
                    # dentro daquela função, que também alimenta o `coop.mesa`.
                    #
                    # Sem isto, todo instrumento de bancada reimplementa "quem é
                    # o nosso nó": hoje são três réguas (regex de caminho no
                    # `quem_o_jogo_abre.py`, prefixo de nome na janela, `uevent`
                    # do pai no `identidade_do_vpad.py` de `scripts/`), e a
                    # lição desta casa é que uma delas envelhece calada.
                    #
                    # `ino` é o inode do **evdev**; `hidraw_ino`, o do hidraw.
                    # Os dois viajam porque o caminho sozinho é um número de
                    # fila: entre publicar `/dev/input/event22` e quem lê fazer
                    # o `stat` dele cabe a renumeração inteira. O par
                    # caminho+inode veio do MESMO instante de leitura.
                    no_do_vpad = self._no_do_vpad_cached(
                        identidade["vpad_uniq"], identidade["vpad_nome"]
                    )
                    per_vpad.append(
                        {
                            "player": player_num,
                            "vpad_uniq": identidade["vpad_uniq"],
                            "vpad_nome": identidade["vpad_nome"],
                            "vpad_indice": identidade["vpad_indice"],
                            "evdev": no_do_vpad["evdev"],
                            "hidraw": no_do_vpad["hidraw"],
                            "ino": no_do_vpad["ino"],
                            "hidraw_ino": no_do_vpad["hidraw_ino"],
                            # `game_open` = há sessão uhid ABERTA neste vpad
                            # (UHID_OPEN..CLOSE). Existe no objeto desde a
                            # NUMA-02 e nunca saiu por IPC: o daemon o agrega em
                            # `_any_game_session_open` para modular a histerese
                            # do sinal de jogo, e ninguém de fora conseguia ver
                            # POR VPAD quem estava aberto.
                            #
                            # Vale o veto permanente da NUMA-02, e ele tem de
                            # viajar com o campo: sessão aberta NÃO é evidência
                            # de jogo — o cliente Steam também abre (mecanismo
                            # do incidente 14:42). É "alguém segura este nó",
                            # nunca "o jogo recebeu".
                            #
                            # `is True` e não `bool()`: um vpad dublado por
                            # MagicMock devolve um mock truthy, e o payload
                            # afirmaria sessão aberta onde não há nenhuma.
                            "game_open": getattr(vp, "game_open", False) is True,
                            "backend": backend if isinstance(backend, str) else None,
                            "ff_play_count": int(getattr(vp, "ff_play_count", 0) or 0),
                            # RUMBLE-QUE-NAO-SE-SENTE-01: `ff_play_count` sobe
                            # na PARADA também, então sozinho ele não separa
                            # "pediu e sumiu" de "pediu zero". Estes quatro
                            # separam — ver `integrations/uhid_gamepad`.
                            "ff_nao_nulo_count": int(
                                getattr(vp, "ff_nao_nulo_count", 0) or 0
                            ),
                            "ff_maior_pedido": _par_de_motores(
                                getattr(vp, "ff_maior_pedido", None)
                            ),
                            "ff_descartado_count": int(
                                getattr(vp, "ff_descartado_count", 0) or 0
                            ),
                            "ff_descartado_amostra": _amostra_de_descarte(
                                getattr(vp, "ff_descartado_amostra", None)
                            ),
                            "ff_v2_count": int(getattr(vp, "ff_v2_count", 0) or 0),
                            # QUEM ESCREVEU-01: os três buracos que faziam
                            # "ninguém pediu nada" e "chegou e nós descartamos
                            # na porta" saírem com o MESMO painel zerado.
                            "ff_parada_sdl_count": int(
                                getattr(vp, "ff_parada_sdl_count", 0) or 0
                            ),
                            "ff_report_estranho_count": int(
                                getattr(vp, "ff_report_estranho_count", 0) or 0
                            ),
                            "ff_report_estranho_amostra": _report_estranho(
                                getattr(vp, "ff_report_estranho_amostra", None)
                            ),
                            "ff_ultimos_reports": _anel_de_vibracao(
                                getattr(vp, "ff_ultimos_reports", None)
                            ),
                            "output_count": int(getattr(vp, "output_count", 0) or 0),
                            "trigger_replicas": int(
                                getattr(vp, "trigger_replicas", 0) or 0
                            ),
                            "lightbar_replicas": int(
                                getattr(vp, "lightbar_replicas", 0) or 0
                            ),
                            "player_led_replicas": int(
                                getattr(vp, "player_led_replicas", 0) or 0
                            ),
                            "motion_streaming": (
                                streaming if isinstance(streaming, bool) else False
                            ),
                            "motion_hz": (
                                float(hz_raw)
                                if isinstance(hz_raw, (int, float))
                                and not isinstance(hz_raw, bool)
                                else 0.0
                            ),
                            # SENSOR-VIVO-01/E4: quantas vezes o clique do
                            # touchpad do físico saiu no report 0x01 do vpad —
                            # é o número que distingue "o dedo chega ao jogo"
                            # (que já acontecia) de "o clique chega ao jogo".
                            # Contador do vpad, e não do reader: o que importa
                            # é o que foi ESCRITO no /dev/uhid, não o que foi
                            # lido do físico.
                            "touchpad_clicks": int(
                                getattr(vp, "touchpad_click_count", 0) or 0
                            ),
                            # ORFAOS-QUE-VOLTAM-01 (09/08/2026) — o ESTADO ao
                            # lado da contagem. `touchpad_clicks` conta bordas;
                            # com o dedo APERTADO ele para de subir, e a tela,
                            # que decide por idade do carimbo, dizia "parou"
                            # com o botão ainda pressionado no jogo. A property
                            # `touchpad_click` existia desde a TOUCH-CLICK-01 e
                            # nunca tinha sido lida por ninguém.
                            "touchpad_pressionado": bool(
                                getattr(vp, "touchpad_click", False) is True
                            ),
                            # ORFAOS-QUE-VOLTAM-01: quantas JANELAS de motion o
                            # vpad de fato escreveu no /dev/uhid. Irmão do
                            # `motion_hz` e diferente dele: o Hz é a taxa do
                            # reader AGORA (morre em 1 s de silêncio), este é
                            # cumulativo e responde "já fluiu alguma vez?" —
                            # é ele que separa "o giroscópio nunca começou" de
                            # "o giroscópio parou", que a tela dizia igual.
                            "motion_forwards": _contador_do_vpad(
                                vp, "motion_forward_count"
                            ),
                            # JACK-QUE-NAO-LIGOU-01: o que o vpad DIZ AO JOGO
                            # sobre fone/microfone do controle (byte 53). Saía
                            # fixo em 0x00 desde sempre — o `forward_jack`
                            # existia desde 02/08 sem chamador e sem emissão.
                            "jack": _jack_do_vpad(vp),
                            "jack_forwards": _contador_do_vpad(
                                vp, "jack_forward_count"
                            ),
                            # BATERIA-QUE-NAO-CHEGOU-01: o que o vpad DIZ AO
                            # JOGO sobre a carga (byte 52). Diferente do
                            # `battery_pct` do controle FÍSICO que a aba Status
                            # já mostra: com o `forward_battery` órfão desde
                            # 15/07, o físico podia estar em 95% e o jogo lia
                            # "cheio e carregando" fixo — ou, antes disso, "5%
                            # descarregando" e alertava bateria fraca.
                            "bateria_no_jogo": _bateria_do_vpad(vp),
                            "battery_forwards": _contador_do_vpad(
                                vp, "battery_forward_count"
                            ),
                            # O-BOTAO-E-A-LUZ-DO-MICROFONE-NO-JOGO-01: os
                            # apertos do botão do microfone que SAÍRAM no
                            # report ao jogo. E, desde a A-LUZ-E-O-MUDO-DO-
                            # MICROFONE-OBEDECEM-AO-JOGO-01, a luz e o mudo que
                            # o jogo pediu e chegaram ao controle, os retidos
                            # (sem jogo) e os ecos do driver do pad, que não
                            # contam: "o jogo não viu o pad", "pediu e chegou"
                            # e "quem escreveu foi o driver" são três coisas.
                            "mic_button_forwards": _contador_do_vpad(
                                vp, "mic_button_count"
                            ),
                            **_o_microfone_do_jogo_no_vpad(vp),
                            # MOTOR-QUE-NAO-SE-VE-01: o par que foi AOS
                            # MOTORES, depois da política de intensidade. Todos
                            # os `ff_*` acima são o que o JOGO PEDIU; entre um
                            # e outro há uma multiplicação que a tela não via.
                            "rumble_no_fisico": _par_de_motores(
                                getattr(vp, "rumble_no_fisico", None)
                            ),
                            "rumble_no_fisico_ha_s": _idade_ou_none(
                                getattr(vp, "rumble_no_fisico_ha_s", None)
                            ),
                            # PAINEL-DA-VERDADE-01/E1 — o campo que faz a aba
                            # Status parar de confundir "já funcionou uma vez"
                            # com "está funcionando". Todos os contadores acima
                            # são CUMULATIVOS (zeram só no `start()`); este diz
                            # há quantos segundos cada categoria aconteceu pela
                            # última vez, e OMITE a categoria que nunca
                            # aconteceu — a tela diz frases diferentes para
                            # "parou" e para "nunca começou".
                            "visto_ha_s": _visto_ha_s(vp),
                            # PARIDADE-SONY-01 — o carimbo acima diz QUANDO o
                            # jogo pediu áudio; este diz O QUÊ. É a medição
                            # que a sprint exige antes de a E2 escrever uma
                            # linha de replicação, e sai do daemon pronta:
                            # basta ela jogar e olhar.
                            "audio_do_jogo_amostra": _audio_do_jogo_amostra(vp),
                        }
                    )
            result["rumble_ff"] = {
                "plays": ff_plays,
                # RUMBLE-QUE-NAO-SE-SENTE-01 — `plays` sozinho é ambíguo: ele
                # conta a PARADA junto com o pedido. `nao_nulos` é o número que
                # a aba Rumble usa para dizer QUAL das duas causas está viva.
                "nao_nulos": ff_nao_nulos,
                "descartados": ff_descartados,
                "v2": ff_v2,
                # QUEM ESCREVEU-01: `paradas` > 0 é PROVA de vibração viva
                # (ninguém manda parar o que nunca começou) e `estranhos` > 0 é
                # dado CHEGANDO e descartado na porta — o oposto exato da
                # conclusão "o jogo não enxergou o gamepad virtual".
                "paradas": ff_paradas,
                "estranhos": ff_estranhos,
                "last_weak": ff_last[0],
                "last_strong": ff_last[1],
                "vpads": len(vpads),
                "per_vpad": per_vpad,
            }
            # HOTKEY-EXPOSE-01 (25/07): a aba Emulação mostrava o buffer do
            # combo e o passthrough como TEXTO FIXO escrito uma vez na
            # construção do widget (`DEFAULT_BUFFER_MS` e "Não") — nunca o
            # valor em vigor. Nenhum dos dois subia no payload, então a GUI não
            # tinha como dizer a verdade nem se quisesse. A fonte é o
            # `HotkeyManager` VIVO (`daemon._hotkey_manager.config`), não os
            # defaults do módulo: `start_hotkey_manager` monta a config a
            # partir de `daemon.config` e é ela que governa o gesto.
            hotkey_cfg = getattr(
                getattr(self.daemon, "_hotkey_manager", None), "config", None
            )
            if hotkey_cfg is not None:
                buffer_ms = getattr(hotkey_cfg, "buffer_ms", None)
                passthrough = getattr(hotkey_cfg, "passthrough_in_emulation", None)
                if isinstance(buffer_ms, int) and not isinstance(buffer_ms, bool):
                    result["hotkey"] = {
                        "buffer_ms": buffer_ms,
                        "passthrough_in_emulation": bool(passthrough),
                    }
            # MIC-EXPOSE-01: o botão de mic deixa de ser campo secreto do
            # lifecycle — a GUI/CLI leem o estado efetivo daqui.
            result["mic_button_toggles_system"] = bool(
                getattr(daemon_cfg, "mic_button_toggles_system", True)
            )
            # BT-MIC-REGISTRY-01 + QUATRO-MICROFONES-01: ponte de mic por BT.
            #
            # As TRÊS chaves respondem a três perguntas diferentes, e confundi-las
            # foi o que deixou o medidor de rádio cego até 22/08/2026:
            #
            # * `enabled` — alguém PEDIU microfone (a declaração da mesa, ou a
            #   env à mão). É do processo;
            # * `running` — o subsystem está de pé AGORA. Também é do processo;
            # * `uniqs`  — de QUAIS controles a ponte está de pé. É a única das
            #   três que fala de CONTROLE, e é a que o medidor de ocupação
            #   consome (`integrations/radio_da_mesa.ocupacao_por_adaptador`,
            #   via `app/actions/config/secao_mesa.py`). Sem ela, quatro
            #   controles com uma ponte pintavam áudio nos quatro — e por isso a
            #   seção da mesa nascia lendo esta chave, com ausência virando
            #   conjunto vazio, para ligá-la ser UMA linha aqui.
            #
            # `uniqs` relata o que SUBIU, não o que foi pedido: uma ponte pedida
            # que não subiu (libopus ausente, hidraw recusado) não ocupa fatia de
            # rádio nenhuma, e pintá-la seria o produto respondendo pelo pedido
            # em vez de pelo efeito.
            from hefesto_dualsense4unix.daemon.subsystems.bt_mic import (
                habilitado_por_env,
                uniqs_pedidos,
            )

            bt_mic_sub = getattr(self.daemon, "_bt_mic_subsystem", None)
            com_ponte: list[str] = []
            motivo = ""
            if bt_mic_sub is not None:
                with contextlib.suppress(Exception):
                    com_ponte = sorted(bt_mic_sub.uniqs_com_ponte())
                with contextlib.suppress(Exception):
                    motivo = str(bt_mic_sub.motivo)
            result["bt_mic"] = {
                "enabled": bool(uniqs_pedidos(daemon_cfg)) or habilitado_por_env(),
                "running": bt_mic_sub is not None,
                "uniqs": com_ponte,
                # O que do SISTEMA segura a ponte (O-PRODUTO-EM-QUALQUER-MAQUINA-01).
                "motivo": motivo,
            }
            rumble_active = getattr(daemon_cfg, "rumble_active", None)
            result["rumble_passthrough"] = rumble_active is None
            result["rumble_active"] = (
                [int(rumble_active[0]), int(rumble_active[1])]
                if rumble_active is not None
                else None
            )

        # MIC-RECUSA-NA-TELA-01 (02/09/2026): a frase da eleição do microfone.
        #
        # FORA do `if daemon_cfg is not None` de propósito — o shape é sempre o
        # mesmo (`{"eleito": ..., "recados": {...}}`), inclusive com o daemon
        # ausente. Chave que aparece e desaparece já custou uma mentira nesta
        # casa: a `audio` sumia do `state_full` no hotplug-out e `bool(None)`
        # pintava o selo como ATIVO sobre o controle que acabara de cair
        # (`test_mic_da_mesa_o_ipc_a_tela_e_o_gesto`).
        #
        # É LEITURA PURA: `publicar` lê o eleitor da sessão sem criá-lo — este
        # handler roda a 10 Hz e instanciar estado no caminho de leitura seria
        # o relato mexendo no que ele relata.
        result["mic_da_mesa"] = recado_do_microfone.publicar(self.daemon)

        return result

    # --- STATUS-01 + COR-05 + BT-03: estado POR CONTROLE físico -----------

    def _enrich_controllers_per_controller(
        self, entries: list[dict[str, Any]], state: Any
    ) -> None:
        """Enriquece cada entrada de `controllers` com o estado POR CONTROLE.

        Campos novos (sempre presentes — shape estável para GUI/CLI/applet;
        os campos PRÉ-existentes não mudam):

        - ``serial``/``modelo``/``nome_declarado`` (ROTA-A, 02/09/2026): QUEM É
          este aparelho, e nunca a posição dele na lista. Ver
          :meth:`_identidade_publicada` — os três nascem ``None`` e só saem do
          ``None`` com fonte.
        - ``player_slot``: número de sessão do CONTROLE (COR-01/D6), do
          `identity_registry` do daemon — consulta DEFENSIVA com
          ``assign=False`` (ler estado nunca aloca slot). O registry é
          entregue por outra frente; ausente → None.
        - ``lightbar_rgb``/``lightbar_on``/``lightbar_source``: a cor efetiva
          CONHECIDA (o que está/estaria aceso), decidida pelo DONO DA ESCRITA:
          * ``"sysfs"`` — nó gravável (mapa `_sysfs` do backend) E escrito por
            nós (rastreio `_sysfs_written`, com o priming do
            `_refresh_sysfs_leds` garantindo o frescor): a leitura da classe
            LED é a verdade. SÓ neste estado ``(0, 0, 0)`` significa
            "apagada" (refutação 1 do sprint).
          * ``"desired"`` — nó não-gravável/fora do mapa (a escrita foi por
            hidraw → classe stale POR CONSTRUÇÃO) mas o backend conhece a
            última cor mandada aplicar (`resolved_led_for`).
          * ``"desconhecida"`` — nada conhecido (rgb None; NUNCA rotular de
            "apagada" — o LED pode estar brilhando o azul-kernel agora).
          Modo Nativo: a matriz NÃO muda, e a tela também não — desde a
          `D-2309-NO-NATIVO-A-LUZ-E-O-NUMERO-SAO-DO-HEFESTO` a barra é do
          Hefesto no Nativo, e o «o jogo é dono do LED» saiu da tela em
          24/09/2026 (`D-2409-NO-NATIVO-A-TELA-MOSTRA-A-COR`).

        - ``lightbar_disputada`` (ESCRITOR-CRU-01): ``True`` quando outro
          processo — hoje só a Steam é reconhecida — segura o ``hidraw``
          DESTE controle. É o aviso de que ``lightbar_rgb`` acima é a cor
          PEDIDA e pode não ser a acesa: escrita crua por hidraw não atualiza
          a classe LED, e a madrugada de 16/08 mediu o mesmo ``[0 255 0]`` com
          a barra apagada e com ela verde. Sai da FOTO do sentinela do daemon
          (tique de 30 s) — este handler não toca ``/proc``.

          Contrato de cor (D8 — divergência fundamentada, decisão do
          orquestrador da onda): expõe-se UMA cor, a efetiva conhecida
          (pós-escala de brilho — o `_DesiredOutput.led` já é pós-escala; o
          manager pré-escala na borda). O par pré/pós-brilho do D8 original
          exigiria refactor do estado desejado fora do escopo; a legibilidade
          de cor escura (objetivo do D8) é da GUI via
          `utils/color_contrast.ensure_min_contrast`.
        - ``brilho_da_barra``/``brilho_das_luzes`` (A-04-PERGUNTA-AO-DAEMON-VIVO-01):
          o brilho em que ``lightbar_rgb`` foi acesa e o degrau das luzes de
          número que o merge manda, com a camada da usuária. ``None`` = não
          sei. Ver :meth:`_brilhos_acesos`.
        - ``nascimento`` (SINAL-NO-NASCIMENTO-01/E2): como a CONEXÃO deste
          controle nasceu, ou ``None`` = **não carimbei** (nunca "limpa"). É a
          RAZÃO que faltava ao botão "A luz não acende" do card: enquanto o
          veredito condena esta instância, a tela pode dizer por quê. Sai do
          cartório que o tique de hotplug já carimbou — ver
          :meth:`_nascimento_para` para as chaves e para o custo (zero).

        - ``inputs``: ``{lx,ly,rx,ry,l2_raw,r2_raw,buttons}`` — mais as chaves
          OPCIONAIS ``gyro`` (``{x,y,z}`` em graus/s) e ``touchpad``
          (``{touching,x,y,width,height}``) quando o controle tem os nodes
          evdev correspondentes (S2, via `SensorHub`) — ou None.

          **TRÊS FONTES, nesta ordem, e a ordem é o contrato:**

          1. O PRIMÁRIO espelha o `state` do topo do payload
             (`daemon._last_state` — a MESMA fonte, nunca um snapshot evdev
             paralelo: armadilha A-09). Quando `state` é None ele fica em
             None e NÃO cai para a fonte 3: o card e o topo do payload têm de
             dizer a mesma coisa sobre o mesmo controle.
          2. Secundário que o co-op promoveu: `CoopManager.live_snapshots()`
             (leitura não-destrutiva por MAC).
          3. **STATUS-04 (04/09/2026)** — qualquer outro controle conectado:
             um `EvdevReader` PASSIVO, sem grab, do `SensorHub`
             (:meth:`_inputs_passivos`). É o que cura a mesa pela metade nos
             modos em que o co-op está desmontado — modo Nativo, emulação
             off, suspensão por Steam Input —, em que o secundário publicava
             `inputs: None` **por desenho**, não por falta de dado.

          Sem nenhuma das três → None (o card mostra "—", nunca um valor
          congelado fingindo vida).
        - ``vpad_backend``/``vpad_motivo`` (BT-03): backend real do vpad DO
          JOGADOR deste controle ("uhid" | "uinput") e o motivo quando
          degradado (máscara DualSense em uinput — `fallback_motivo` que a
          factory pendurou: "uhid_indisponivel", "uhid_start_falhou",
          "uhid_bind_falhou", "uhid_vetado_pelo_chamador"; ou "sem_uhid").
          Estende o `dedup_status` (DEDUP-06), que agrega por jogador — aqui
          o dado sai POR CONTROLE: primário → `_gamepad_device`; secundário
          promovido → o vpad dele no co-op; controle que não é jogador com
          vpad próprio (co-op off/pending/emulação off) → None. Máscara xbox
          é uinput POR DESIGN → nunca tem motivo.

        Custo: leituras sysfs no MÁXIMO 1x/s por nó (`_lightbar_read_cached`);
        o resto é leitura de atributos. Nada aqui toca hardware.
        """
        sysfs_map = getattr(self.controller, "_sysfs", None)
        written_map = getattr(self.controller, "_sysfs_written", None)
        node_by_uniq: dict[str, Any] = {}
        written_by_uniq: dict[str, tuple[int, int, int]] = {}
        if isinstance(sysfs_map, dict):
            for key, node in sysfs_map.items():
                uniq = _norm_uniq(key)
                if uniq is not None and node is not None:
                    node_by_uniq[uniq] = node
        if isinstance(written_map, dict):
            for key, raw in written_map.items():
                uniq = _norm_uniq(key)
                rgb = _rgb_or_none(raw)
                if uniq is not None and rgb is not None:
                    written_by_uniq[uniq] = rgb

        # ESCRITOR-CRU-01: o endereço com que se pergunta "quem mais segura
        # este controle?". Leitura de atributo do backend (`_pinned_path`) —
        # não re-enumera, não abre nada, não toca `/proc`: a FOTO de quem
        # segura é do sentinela do daemon, tirada no tique do reconnect_loop.
        nos_por_uniq: dict[str, str] = {}
        mapear = getattr(self.controller, "nos_hidraw_por_uniq", None)
        if callable(mapear):
            with contextlib.suppress(Exception):
                nos_por_uniq = dict(mapear() or {})

        snapshots = self._coop_live_snapshots()
        com_leitor_coop = self._coop_uniqs_com_leitor()
        vpad_by_uniq = self._coop_vpads_by_uniq()
        gp_dev = (
            getattr(self.daemon, "_gamepad_device", None)
            if self.daemon is not None
            else None
        )

        for entry in entries:
            uniq = entry.get("uniq")
            uniq = uniq if isinstance(uniq, str) and uniq else None

            entry["player_slot"] = self._player_slot_for(uniq)

            # ROTA-A: QUEM É ESTE APARELHO. Três chaves, sempre presentes,
            # sempre `None` quando não se sabe — ver `_identidade_publicada`.
            entry.update(self._identidade_publicada(entry, uniq))

            rgb, on, source = self._lightbar_for_uniq(
                uniq, node_by_uniq, written_by_uniq
            )
            entry["lightbar_rgb"] = list(rgb) if rgb is not None else None
            entry["lightbar_on"] = on
            entry["lightbar_source"] = source
            entry["lightbar_disputada"] = self._lightbar_disputada(uniq, nos_por_uniq)
            entry["nascimento"] = self._nascimento_para(uniq)
            entry.update(self._brilhos_acesos(uniq))

            if entry.get("is_primary") and state is not None:
                entry["inputs"] = self._inputs_from_state(state)
            elif uniq is not None and uniq in snapshots:
                entry["inputs"] = self._inputs_from_snapshot(snapshots[uniq])
            else:
                entry["inputs"] = self._inputs_passivos(entry, uniq, com_leitor_coop)
            self._merge_sensores(entry, uniq)
            self._merge_audio(entry, uniq)

            backend, motivo = (None, None)
            if entry.get("is_primary") and gp_dev is not None:
                backend, motivo = self._vpad_backend_motivo(gp_dev)
            elif uniq is not None and uniq in vpad_by_uniq:
                backend, motivo = vpad_by_uniq[uniq]
            entry["vpad_backend"] = backend
            entry["vpad_motivo"] = motivo

        # A DESISTÊNCIA DURA ATÉ O CONTROLE SAIR E VOLTAR: quem não está na mesa
        # recomeça do zero na próxima vez que aparecer.
        self._agenda_de_identidade().esquecer_ausentes(
            {
                str(entry["uniq"])
                for entry in entries
                if entry.get("connected") and isinstance(entry.get("uniq"), str)
            }
        )

    def _identidade_publicada(
        self, entry: dict[str, Any], uniq: str | None
    ) -> dict[str, str | None]:
        """``{serial, modelo, nome_declarado}`` deste controle. ``None`` = não sei.

        ROTA-A (02/09/2026). O defeito que ela viu: com UM controle o do cabo
        chamava-se "Starlight Blue"; com DOIS, o MESMO cabo virou "Cosmic Red".
        **O nome vinha da POSIÇÃO na lista**, porque o daemon publicava `uniq`,
        `transport`, `battery_pct`, `player`, `player_slot`, `lightbar_*`,
        `inputs`, `audio`, `speaker`, `vpad_*` — e NADA que identificasse o
        aparelho. Quem desenha a tela não tinha alternativa senão inventar.

        As três chaves, e cada uma tem fonte diferente:

        * ``nome_declarado`` — **o que ELA nomeou**, de `maquina.json`
          (`controles[<uniq>].cor`, texto livre, decisão C2). Zero I/O aqui: o
          daemon já carrega o documento em `_maquina` no boot e o REBINDA no
          "Aplicar" do `machine.declare`;
        * ``modelo`` — o nome de fábrica decodificado dos caracteres 5 e 6 do
          serial (`integrations/cor_do_plastico`);
        * ``serial`` — o serial de fábrica de 17 caracteres, cru.

        **A DISCIPLINA É `None`, e ela é o ponto inteiro desta onda.** Um
        ``modelo=None`` honesto vira travessão na tela; um modelo inventado é
        exatamente o defeito que se está curando. Não há default, não há queda
        para "DualSense", não há tabela por VID/PID.

        **POR QUE A LEITURA É DAQUI, e não de um instrumento paralelo:** ler o
        serial é um `SET_FEATURE` da família `0x80`, e a armadilha nº 3 desta
        casa é o instrumento que disputa o hidraw com o daemon e imprime
        "aplicado" sem ter aplicado. O daemon é quem tem o aparelho.

        **E POR QUE ELA NÃO ACONTECE NESTA FUNÇÃO:** este handler roda a 10 Hz.
        A leitura sai numa thread, uma em voo por `uniq`, e o tique publica o
        que já se sabe. Enquanto não voltar, sai ``None``, que é a verdade
        daquele instante.
        """
        declarado: str | None = None
        maquina = getattr(self.daemon, "_maquina", None) if self.daemon else None
        controles = getattr(maquina, "controles", None)
        if uniq and isinstance(controles, dict):
            declaracao = controles.get(uniq)
            bruto = getattr(declaracao, "cor", None)
            declarado = bruto.strip() if isinstance(bruto, str) and bruto.strip() else None

        de_fabrica = self._identidade_de_fabrica(uniq, entry)
        return {
            "serial": de_fabrica["serial"],
            "modelo": de_fabrica["modelo"],
            "nome_declarado": declarado,
        }

    def _identidade_de_fabrica(
        self, uniq: str | None, entry: dict[str, Any]
    ) -> dict[str, str | None]:
        """``{serial, modelo}`` do cache de sessão, disparando a leitura se for a hora.

        Nunca bloqueia e nunca levanta. Ver :meth:`_identidade_publicada` para o
        contrato e para a razão de a leitura sair numa thread.
        """
        vazio: dict[str, str | None] = {"serial": None, "modelo": None}
        if not uniq or not entry.get("connected"):
            return dict(vazio)
        cache = self._identidade_de_fabrica_cache
        if cache is None:
            cache = {}
            self._identidade_de_fabrica_cache = cache
        pronto = cache.get(uniq)
        if pronto is not None:
            # O que o aparelho respondeu não muda: nem a agenda é consultada.
            return dict(pronto)
        # O DONO DO CACHE É O REGISTRO DE IDENTIDADE — 29/09/2026,
        # A-LUZ-DO-CONTROLE-NUNCA-SAI-PRETA-01. A cor automática passou a vir
        # do plástico (D-2909-A-COR-AUTOMATICA-VEM-DO-PLASTICO), e o daemon
        # tem de sabê-lo sem a janela: o tique de presença pergunta a quem
        # chega, e este `state_full` lê o MESMO cache, sem uma segunda
        # pergunta ao aparelho. Sem registro armado (o mixin montado à mão, a
        # CLI) vale o caminho de sempre, logo abaixo. O `is True` e os
        # `isinstance` são a porta: um dono dublado responde qualquer atributo
        # com um objeto verdadeiro, e ele iria parar no JSON do `state_full`.
        dono = getattr(self, "daemon", None)
        registro: Any = getattr(dono, "identity_registry", None) if dono else None
        if getattr(registro, "pergunta_de_fabrica_armada", False) is True:
            achado = registro.identidade_de_fabrica(uniq)
            if achado is None:
                registro.agendar_a_pergunta_de_fabrica(uniq)
                return dict(vazio)
            serial = getattr(achado, "serial", None)
            nome = getattr(getattr(achado, "cor", None), "nome", None)
            return {
                "serial": serial if isinstance(serial, str) else None,
                "modelo": nome if isinstance(nome, str) else None,
            }
        if self._agenda_de_identidade().reservar(uniq):
            try:
                import threading

                threading.Thread(
                    target=self._perguntar_identidade,
                    args=(uniq,),
                    name=f"identidade-{uniq[:6]}",
                    daemon=True,
                ).start()
            except Exception:
                # A thread não nasceu: a pergunta não saiu, e o voo tem de ser
                # solto como falha — senão o `uniq` fica preso para sempre.
                with contextlib.suppress(Exception):
                    from hefesto_dualsense4unix.integrations.cor_do_plastico import (
                        IdentidadeDeFabrica,
                    )

                    self._agenda_de_identidade().registrar(
                        uniq, IdentidadeDeFabrica(motivo="a thread não nasceu")
                    )
        return dict(vazio)

    def _agenda_de_identidade(self) -> Any:
        """A `AgendaDaPergunta` desta instância, criada no primeiro uso."""
        agenda = getattr(self, "_agenda_da_identidade", None)
        if agenda is None:
            from hefesto_dualsense4unix.integrations.cor_do_plastico import (
                AgendaDaPergunta,
            )

            agenda = AgendaDaPergunta()
            self._agenda_da_identidade = agenda
        return agenda

    def _perguntar_identidade(self, uniq: str) -> None:
        """A leitura, fora do laço. Só a RESPOSTA entra no cache.

        A falha de agora não escreve — ela não apaga o que já se sabia — e volta
        à agenda, que decide a próxima (A-FITA-PERDEU-O-MODELO-E-A-COR-01).
        SUBSTITUÍDO em 22/09/2026 o *"Grava no cache MESMO quando não sabe"*:
        era essa gravação que prendia o ``None`` até o daemon reiniciar.
        """
        from hefesto_dualsense4unix.integrations.cor_do_plastico import (
            IdentidadeDeFabrica,
            ler_identidade_pelo_cabo,
        )

        achado = IdentidadeDeFabrica(motivo="a leitura não devolveu")
        try:
            achado = ler_identidade_pelo_cabo(uniq)
        except Exception as erro:  # defensivo — jamais derruba o daemon
            achado = IdentidadeDeFabrica(motivo=f"a leitura levantou {type(erro).__name__}")
        finally:
            if achado.definitiva:
                cache = self._identidade_de_fabrica_cache
                if cache is None:
                    cache = {}
                    self._identidade_de_fabrica_cache = cache
                cache[uniq] = {
                    "serial": achado.serial,
                    "modelo": None if achado.cor is None else achado.cor.nome,
                }
            self._agenda_de_identidade().registrar(uniq, achado)

    def _merge_sensores(self, entry: dict[str, Any], uniq: str | None) -> None:
        """Acrescenta `gyro`/`touchpad` ao `inputs` deste controle (S2).

        Campos OPCIONAIS por contrato: quem não tem o node de motion (ou o do
        touchpad) sai sem a chave, e uma GUI antiga que não conheça nenhuma
        das duas continua lendo o `inputs` de sempre. O inverso também vale —
        é por isso que a GUI nova trata a ausência como "sem sensor" em vez de
        desenhar zero, que seria repouso mentiroso.

        Só há o que mesclar quando este controle TEM leitor de inputs: sem
        ele o card inteiro já mostra "—", e pendurar sensor num controle sem
        input seria a mesma mentira com outro nome. Controle sem MAC (`uniq`
        None) não tem como ser casado com um node e fica de fora.
        """
        inputs = entry.get("inputs")
        if uniq is None or not isinstance(inputs, dict):
            return
        # As cinco linhas abaixo repetem `_garantir_sensor_hub` DE PROPÓSITO, e
        # a razão é uma régua: `test_sensores_status._HandlerFalso` exercita
        # este método fora do `IpcServer`, pendurando SÓ ele num objeto vazio.
        # Chamar um segundo método do mixin daqui faria o `AttributeError` cair
        # no `suppress` abaixo e a régua ficaria VERDE sobre um `inputs` sem
        # sensor nenhum — verde sobre nada, medido em 04/09/2026.
        hub = self._sensor_hub
        if hub is None:
            from hefesto_dualsense4unix.daemon.sensor_hub import SensorHub

            hub = SensorHub()
            self._sensor_hub = hub
        leitura: Any = None
        with contextlib.suppress(Exception):
            leitura = hub.leitura(uniq)
        if isinstance(leitura, dict):
            inputs.update(leitura)
        # SENSOR-DE-VERDADE-01: o INTERRUPTOR, ao lado do VALOR. São coisas
        # diferentes e a tela precisa das duas: a moldura continua mostrando o
        # giro (o Hefesto ainda LÊ — quem deixa de ler é o jogo), e o botão
        # pinta daqui. Sem esta chave o botão teria de adivinhar o próprio
        # estado pelo valor, e um controle parado na mesa desenharia
        # "desligado" com o sensor ligado.
        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.core.virtual_motion import REGISTRO

            estado = REGISTRO.estado(uniq)
            entry["sensores"] = {
                "giroscopio_ligado": estado.giroscopio,
                "acelerometro_ligado": estado.acelerometro,
                # Qual metade do interruptor pegou NESTA peça, para a recusa da
                # tela poder ser específica em vez de genérica.
                "grab_do_movimento": self._grab_do_movimento(hub, uniq),
            }

    @staticmethod
    def _grab_do_movimento(hub: Any, uniq: str) -> str:
        """`off|pending|held|failed|sem_reader` do nó de movimento de `uniq`.

        Via `getattr` porque o hub é dublado em régua (`_HandlerFalso` e
        amigos): um hub sem o método é "não sei", nunca uma exceção que
        derrube o `state_full` inteiro por causa de um selo.
        """
        perguntar = getattr(hub, "grab_do_movimento", None)
        if not callable(perguntar):
            return "desconhecido"
        try:
            return str(perguntar(uniq))
        except Exception:
            return "desconhecido"

    def _garantir_sensor_hub(self) -> Any:
        """O `SensorHub` desta sessão, criado no primeiro uso (S2/STATUS-04)."""
        hub = self._sensor_hub
        if hub is None:
            from hefesto_dualsense4unix.daemon.sensor_hub import SensorHub

            hub = SensorHub()
            self._sensor_hub = hub
        return hub

    def _inputs_passivos(
        self, entry: dict[str, Any], uniq: str | None, com_leitor_coop: set[str]
    ) -> dict[str, Any] | None:
        """Entrega STATUS-04: `inputs` de quem não tem NENHUMA outra fonte.

        Escrita em 17/07/2026 e adiada com razão medida — *"co-op é DEFAULT ON
        (…) no estado normal da máquina dela, TODO secundário já tem reader
        (…) O buraco real é o modo Nativo e emulação-off"*. A razão continua
        de pé (medido em 04/09/2026 com os dois DualSense dela em USB e co-op
        ligado: os dois já traziam `inputs`, e este caminho não abriu reader
        nenhum). O que caducou foi tratar o buraco como hipotético: nos modos
        em que o co-op se desmonta, metade da mesa ficava muda — e nesses
        modos ela está JOGANDO, que é quando o card importa.

        As TRÊS recusas, e cada uma evita uma mentira diferente:

        - **primário** — cair aqui seria publicar um snapshot evdev paralelo
          ao `state` do topo do payload (armadilha A-09): dois números para o
          mesmo controle no mesmo tique. `state is None` significa "o daemon
          não está lendo", e o card tem de dizer isso.
        - **desconectado** — abrir node de quem saiu da mesa.
        - **controle que o co-op já segura** (inclusive o pendente de grab,
          que o `live_snapshots` exclui de propósito): o node está sob
          `EVIOCGRAB` do reader dele e um fd passivo não recebe evento NENHUM.
          É a entrega (c) do STATUS-04 — *"ceder o leitor quando o co-op
          assume"* — e MEDIDO no hardware dela em 04/09/2026 é pior do que
          parece: o reader passivo abre sem erro e publica a posição REAL de
          repouso lida do `absinfo` (`lx=129 ly=130 rx=127 ry=130`), parada
          para sempre. Não é um zero reconhecível — é um número plausível e
          congelado, e um card alimentado por ele parece um controle que
          ninguém está tocando.

        Custo quando não há o que fazer: um `set` de MACs e três `if`. Nada de
        I/O — a descoberta e a abertura moram na thread de manutenção do hub.
        """
        if uniq is None or entry.get("is_primary") or not entry.get("connected"):
            return None
        if uniq in com_leitor_coop:
            return None
        leitura: Any = None
        with contextlib.suppress(Exception):
            leitura = self._garantir_sensor_hub().entradas(uniq)
        return leitura if isinstance(leitura, dict) else None

    def _coop_uniqs_com_leitor(self) -> set[str]:
        """MACs cujo node de gamepad o co-op já abriu (promovido OU pendente).

        Mais largo que `live_snapshots()` DE PROPÓSITO: aquele publica só quem
        tem vpad, este responde "quem está com o node na mão" — que é a
        pergunta do :meth:`_inputs_passivos`. Um jogador pendente de grab não
        aparece no primeiro e aparece aqui.
        """
        coop = (
            getattr(self.daemon, "_coop_manager", None)
            if self.daemon is not None
            else None
        )
        players = getattr(coop, "_players", None) if coop is not None else None
        if not isinstance(players, dict):
            return set()
        return {
            mac
            for mac in players
            if isinstance(mac, str) and mac and not mac.startswith("path:")
        }

    def _merge_audio(self, entry: dict[str, Any], uniq: str | None) -> None:
        """Acrescenta `audio` e `speaker` a ESTE controle (AUDIO-STATUS-01 / D4).

        Duas chaves independentes, as duas OPCIONAIS (a GUI esconde o bloco em
        vez de desenhar valor inventado — mesma disciplina do `gyro`/`touchpad`):

        - ``audio`` = ``{fone_plugado, mic_externo, mic_mudo}``. É LEITURA de
          verdade: sai do byte de estado que vem em todo report de INPUT do
          controle (o mesmo que a ponte de mic por BT já decodificava e
          consumia internamente sem nunca publicar). Ausente enquanto nenhum
          report tiver sido lido daquele controle.
        - ``audio.mic_mudo_desejado`` (MIC-USB-01) = QUEM MANDA no mudo do
          firmware, e não o que está valendo. ``true``/``false`` = o hefesto é
          o dono e está afirmando esse valor em todo report (veio de um
          `mic.set`); ``null`` = a posse é do `hid-playstation`, que alterna o
          mudo na borda do botão físico. A chave só entra quando o backend sabe
          responder (`microphone_mute_for`) — daemon/dublê sem o método deixa a
          ausência falar, como o resto do bloco. Sem ela a aba Status não tem
          como escolher entre "aperte o botão do controle" e "desmute pela
          janela": as duas frases descrevem `mic_mudo: true`, e só uma resolve.
        - ``speaker`` = ``{volume: 0-255, muted: bool}`` (+ as chaves de
          ``audio``, quando conhecidas). **Só aparece quando o hefesto é o dono
          do volume**, e a razão é dura: o DualSense NÃO devolve o volume — não
          há report de input nem feature report que o leia. Só sabemos o volume
          que NÓS mandamos. Antes de o primeiro `speaker.set` acontecer, o dono
          é o firmware e qualquer número que publicássemos aqui seria chute.

        `_enrich_controllers_per_controller` já roda dentro de um `suppress`,
        mas cada leitura é defensiva por conta própria (controller dublado em
        teste, backend sem os métodos).
        """
        status: Any = None
        status_fn = getattr(self.controller, "audio_status_for", None)
        if callable(status_fn):
            with contextlib.suppress(Exception):
                status = status_fn(uniq)
        if isinstance(status, dict):
            # MIC-USB-01: a posse do mudo do firmware viaja DENTRO de `audio`
            # (é a mesma pergunta, vista do outro lado) e só quando o backend
            # sabe respondê-la — `getattr` defensivo pelo mesmo motivo dos
            # demais: FakeController e daemon antigo não têm o método.
            dono_fn = getattr(self.controller, "microphone_mute_for", None)
            if callable(dono_fn):
                desejado: Any = None
                with contextlib.suppress(Exception):
                    desejado = dono_fn(uniq)
                status["mic_mudo_desejado"] = (
                    bool(desejado) if isinstance(desejado, bool) else None
                )
            # AS OUTRAS DUAS FACES DO MESMO ESTADO — MICROFONE-UM-ATO-01
            # (04/09/2026). O bloco `audio` publicava só o que o FIRMWARE diz;
            # o canal no sistema — que é a metade que ela nomeou, *"ele ser
            # ouvido no canal específico dele"* — não chegava à tela por
            # caminho nenhum. Sem estes três campos o selo do microfone só
            # podia pintar meia verdade, e meia verdade acesa é o verde falso.
            #
            # A LEITURA NÃO ACONTECE AQUI, e isso não é detalhe: este método
            # roda no tique do `state_full`, a 20 Hz, dentro do loop do daemon.
            # Cada resposta do PipeWire custa um subprocesso, e perguntar aqui
            # travaria o loop pelo tempo do `pactl`. Quem pergunta é o
            # `canal_do_microfone_loop`, a cada dois segundos, numa thread; o
            # que se faz aqui é ler o dicionário que ele deixou pronto.
            #
            # AUSÊNCIA FALA: enquanto aquele laço não tiver perguntado uma vez,
            # as três chaves não aparecem — a mesma disciplina do `gyro` e do
            # `touchpad`. Publicar `canal_ativo: false` sobre um canal que
            # ninguém olhou seria dizer que ele está desligado.
            from hefesto_dualsense4unix.daemon.subsystems.hotkey import (
                canal_do_microfone,
            )

            lido = canal_do_microfone(uniq)
            if isinstance(lido, dict):
                status["canal_ativo"] = bool(lido.get("canal_ativo"))
                status["canal_mudo"] = lido.get("canal_mudo")
                status["volume_captura"] = lido.get("volume_captura")
                status["canal_fonte"] = lido.get("fonte")
            # E A LUZ DO MICROFONE VAI JUNTO — 10/09/2026 (MIC-NA-TELA-01).
            # Pedido dela: *"ele aceso vai indicar que agora tá gravando
            # audio, ele captando audio vai ficar no estado de piscando"*.
            #
            # **O CONTRATO DE TRÊS ESTADOS JÁ EXISTIA**, no byte que acende a
            # luz do PLÁSTICO (`luz_do_mic.decidir`). Publicá-lo é o que faz o
            # botão da tela e a luz na mão dela dizerem a MESMA coisa; um
            # segundo ternário do lado da aba seria a mesma resposta escrita
            # duas vezes, e as duas versões divergem no primeiro dia em que
            # uma delas for corrigida.
            #
            # Leitura de `dict`, sem I/O: quem decide é o laço da luz, a 4 Hz.
            # A chave só aparece quando alguém decidiu — ausência é *"não
            # sei"*, como nas três acima.
            from hefesto_dualsense4unix.daemon.subsystems.luz_do_mic import (
                estado_da_luz_do_mic,
                quem_ouve_este_mic,
            )

            luz = estado_da_luz_do_mic(str(uniq or ""))
            if luz is not None:
                status["luz_do_mic"] = int(luz)
            # A LUZ QUE O JOGO PEDIU, só com o pedido de pé (A-LUZ-E-O-MUDO-DO-
            # MICROFONE-OBEDECEM-AO-JOGO-01); o `luz_do_mic` segue dizendo o mic.
            _a_luz_do_jogo_no_controle(status, uniq)
            # E QUEM OUVE VAI JUNTO — 19/09/2026, a outra metade da decisão
            # dela na A-LUZ-DO-MIC-ESPELHA-O-BOTAO-01. A luz passou a espelhar
            # o BOTÃO, então ela sozinha não distingue mais *"ligado"* de
            # *"ligado e alguém te ouvindo"*: quem diz QUEM, por escrito, é a
            # aba Controle (`a02_controles`, campo `mic-ressalva`).
            #
            # A LISTA JÁ ESTÁ MEDIDA, e este é o ponto: o laço da luz pergunta
            # à PEÇA A a 1 Hz e guarda. Perguntar de novo aqui seriam dois
            # `pactl` por tique de tela, dentro do laço que serve o IPC.
            #
            # A chave só aparece quando alguém perguntou — ausência é *"não
            # sei"*, e a lista VAZIA é *"medi, e não há ninguém"*. Os dois
            # viram frases diferentes na tela.
            ouvintes = quem_ouve_este_mic(str(uniq or ""))
            if ouvintes is not None:
                status["ouvintes_do_mic"] = list(ouvintes)
            entry["audio"] = status

        speaker: Any = None
        speaker_fn = getattr(self.controller, "speaker_state_for", None)
        if callable(speaker_fn):
            with contextlib.suppress(Exception):
                speaker = speaker_fn(uniq)
        if not isinstance(speaker, dict):
            return
        volume = speaker.get("volume")
        if not isinstance(volume, int) or isinstance(volume, bool):
            return
        bloco: dict[str, Any] = {
            "volume": max(0, min(255, volume)),
            "muted": bool(speaker.get("muted")),
        }
        # A ROTA ENTRA NO ESTADO — 01/09/2026, e a falta dela era uma assimetria
        # medida: o `speaker.set` RESPONDE com a rota
        # (`{"status": "ok", "speaker": {"volume": 102, "muted": false,
        # "rota": 0}}`) e o `state_full` não a publicava. Quem trocasse a saída
        # do alto-falante pela tela não conseguia ler de volta qual ficou
        # valendo — o botão mudava algo que a interface não sabia mostrar.
        #
        # `None` NÃO É ZERO aqui: a rota 0 é uma saída de verdade (fone à
        # esquerda, alto-falante à direita) e `None` é "o controle não disse".
        # Por isso a chave só entra quando existe, em vez de nascer com um
        # padrão que mentiria sobre o aparelho.
        rota = speaker.get("rota")
        if isinstance(rota, int) and not isinstance(rota, bool):
            bloco["rota"] = rota
        # A FONTE ENTRA PELA MESMA PORTA DA ROTA — 10/09/2026 (SOM-NA-TELA-01),
        # e a assimetria era a mesma: o produto OBEDECE a `speaker.fonte`
        # (`mix` = o som do PC cai também neste controle, sem sair da TV;
        # `sfx` = só o que o jogo mandar) desde a SFX-POR-CONTROLE-01, e a tela
        # não tinha como ler qual está valendo — logo, não tinha como oferecer
        # a escolha. `""` fica de fora do bloco pelo mesmo critério do `None`
        # da rota: é *"ninguém sabe dizer"*, não é `sfx`.
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            fonte_publicada,
        )

        fonte = fonte_publicada(str(uniq or ""))
        if fonte:
            bloco["fonte"] = fonte
        if isinstance(status, dict):
            bloco.update(status)
        entry["speaker"] = bloco
        # Espelha em `inputs` para a GUI achar a chave onde quer que ela leia
        # (o card lê ora `entry`, ora `entry["inputs"]`). MESMO dicionário de
        # origem, copiado — nunca duas verdades.
        inputs = entry.get("inputs")
        if isinstance(inputs, dict):
            inputs["speaker"] = dict(bloco)

    def _lightbar_for_uniq(
        self,
        uniq: str | None,
        node_by_uniq: dict[str, Any],
        written_by_uniq: dict[str, tuple[int, int, int]],
    ) -> tuple[tuple[int, int, int] | None, bool, str]:
        """(rgb, on, source) de UM controle, pelo dono da escrita (STATUS-01)."""
        if uniq is not None:
            node = node_by_uniq.get(uniq)
            if node is not None and uniq in written_by_uniq:
                rgb, node_on = self._lightbar_read_cached(node)
                if rgb is not None:
                    # `set_rgb` fixa brightness=255 e apaga por "0 0 0" — aceso
                    # de verdade = brightness > 0 E cor não-preta.
                    return rgb, bool(node_on and rgb != (0, 0, 0)), "sysfs"
                # Nó sumiu na corrida (replug) — cai para o desired abaixo.
            resolved = getattr(self.controller, "resolved_led_for", None)
            if callable(resolved):
                rgb = None
                with contextlib.suppress(Exception):
                    rgb = _rgb_or_none(resolved(uniq))
                if rgb is not None:
                    return rgb, rgb != (0, 0, 0), "desired"
        return None, False, "desconhecida"

    def _brilhos_acesos(self, uniq: str | None) -> dict[str, Any]:
        """Os dois brilhos que ESTE controle acende agora — sempre as duas chaves.

        A-04-PERGUNTA-AO-DAEMON-VIVO-01, 25/09/2026. A regra da casa é
        *pergunte ao daemon vivo, não ao perfil*, e a aba Iluminação lia os dois
        do disco. A camada da usuária (R-20) atravessa a troca AUTOMÁTICA de
        perfil, e medido na mesa de quatro real: o P3 clicado em Forte seguia
        Forte no aparelho depois do autoswitch para um perfil que diz Fraco, e
        a pílula acendia Fraco; o P1 a 60% pelo trilho seguia a 60%, e o
        trilho dizia 82%.

        - ``brilho_da_barra``: ``0.0``-``1.0``, o brilho em que a cor publicada
          em ``lightbar_rgb`` foi acesa (`brilho_da_barra_para` do backend);
        - ``brilho_das_luzes``: ``"fraco"``, ``"medio"`` ou ``"forte"``, o (noqa-acento)
          degrau das luzes de número que o merge manda ao aparelho
          (`brilho_das_luzes_para`), na palavra do perfil.

        QUEM DECIDE É O DONO DO MERGE; aqui só se lê. ``None`` é «não sei» —
        backend sem as leituras, controle sem MAC, perfil que não publicou o
        brilho, ou a cor que chegou sem ele —, e quem lê cai no disco, como
        fazia antes. Nada aqui toca hardware.
        """
        from hefesto_dualsense4unix.core.led_control import BRILHOS_DAS_LUZES

        saida: dict[str, Any] = {"brilho_da_barra": None, "brilho_das_luzes": None}
        if uniq is None:
            return saida
        barra = getattr(self.controller, "brilho_da_barra_para", None)
        if callable(barra):
            with contextlib.suppress(Exception):
                brilho = barra(uniq)
                if isinstance(brilho, (int, float)) and not isinstance(brilho, bool):
                    saida["brilho_da_barra"] = max(0.0, min(1.0, float(brilho)))
        luzes = getattr(self.controller, "brilho_das_luzes_para", None)
        if callable(luzes):
            with contextlib.suppress(Exception):
                degrau = luzes(uniq)
                if isinstance(degrau, int) and not isinstance(degrau, bool):
                    saida["brilho_das_luzes"] = next(
                        (p for p, d in BRILHOS_DAS_LUZES.items() if d == degrau), None
                    )
        return saida

    def _lightbar_disputada(
        self, uniq: str | None, nos_por_uniq: dict[str, str]
    ) -> bool:
        """True quando OUTRO processo segura o hidraw DESTE controle.

        ESCRITOR-CRU-01 — o campo existe porque a aba Status estava mentindo, e
        a mentira era honesta: com nó gravável e escrita nossa registrada, ela
        mostra a leitura de ``multi_intensity`` como "a cor efetiva". A
        madrugada de 16/08 mediu que esse valor é o mesmo `[0 255 0]` com a
        barra APAGADA e com ela VERDE — o sysfs guarda o PEDIDO, nunca o
        aceso. Enquanto houver escritor cru, o que a tela pode afirmar é *"esta
        é a cor que o Hefesto pediu"*, e é isso que este booleano diz à GUI.

        Sai da foto que o sentinela do daemon já tirou (o tique de 30 s do
        `reconnect_loop`). O status é consultado a cada segundo pela GUI —
        SONDAR `/proc` aqui seria um `pgrep` por segundo, e o defeito que essa
        sonda existe para curar não vale esse preço.

        **ESCRITOR-CRU-03 (19/09/2026): a foto é CONFERIDA, não repetida.** Ela
        era devolvida crua, e então este campo contava o passado no presente:
        medido em 19/09, a Steam levou SIGTERM, `pgrep` devolveu zero, e sete
        segundos depois o `state_full` ainda dizia ``True``. Pior, há estados
        em que ninguém zera a foto NUNCA — em Modo Nativo o vigia não sonda, e
        sem nó mapeado ele desiste antes.

        `segurado_de_fato` não sonda: ele confere se os PIDs que a foto já
        guarda ainda EXISTEM, a um `stat` em `/proc/<pid>` cada. É a diferença
        entre medir e lembrar, e só pode apagar um aviso — nunca acender um.

        ``False`` também é a resposta quando NADA foi sondado ainda. É
        deliberado e é a disciplina desta casa: ausência de sonda não é prova
        de que ninguém segura, e um aviso ligado por falta de dado treinaria a
        usuária a ignorá-lo.
        """
        if uniq is None:
            return False
        no = nos_por_uniq.get(uniq)
        if not no or self.daemon is None:
            return False
        sentinela = getattr(self.daemon, "_sentinela_de_escritor_cru", None)
        # `isinstance`, e não pato: o daemon é MagicMock em boa parte da suíte,
        # e `bool(mock.veredito.segurado(no))` é True — um aviso na tela dela
        # nascido de um dublê de teste seria a pior estreia possível.
        if not isinstance(sentinela, _escritor_cru.SentinelaDeEscritorCru):
            return False
        return bool(sentinela.veredito.segurado_de_fato(no))

    def _nascimento_para(self, uniq: str | None) -> dict[str, Any] | None:
        """Como a conexão DESTE controle nasceu; ``None`` = **não carimbei**.

        SINAL-NO-NASCIMENTO-01/E2 — a porta de IPC do cartório. O veredito já
        era tirado no tique de hotplug (`connection.carimbar_o_nascimento`) e
        vivia só dentro do daemon: a tela tinha o botão da cura ("A luz não
        acende") e não tinha a RAZÃO para oferecê-la.

        As chaves são as do `Carimbo`: ``confianca`` (`limpa`/`suspeita`/
        `nao_sei`), ``porque`` (a frase em português, pronta para a tela — e
        ela nunca diz "acesa" nem "apagada", que é o que este módulo não sabe),
        ``pede_reconexao`` (só em `suspeita` — é quando a cura se aplica),
        ``instancia`` (o sufixo `.NNNN`, a identidade da CONEXÃO), ``hw_version``
        (revisão de placa: diagnóstico, NUNCA identidade — dois controles do
        mesmo lote colidem) e ``firme`` (`False` = ainda na janela de
        nascimento; o veredito pode PIORAR no tique seguinte, nunca melhorar).

        Leitura PURA, e é ela que torna o campo pagável no tique de 1 s da GUI:
        tirar o veredito custa dois `journalctl`, e aqui ele já está tirado —
        este método lê um dicionário em memória. Nada de `/proc`, nada de
        sysfs, nenhum subprocesso.

        ``None`` é "não carimbei", e nunca "nasceu limpa". Ler a ausência como
        inocência é o defeito que a BARRA-MUDA-01 §5 nomeou. Ele sai quando o
        daemon subiu e ainda não carimbou, quando nenhum handle está aberto, e
        quando esta conexão não está no cartório.

        `isinstance`, e não pato, pela mesma razão do `_lightbar_disputada`: o
        daemon é `MagicMock` em boa parte da suíte, e `getattr(...).do_uniq(x)`
        devolveria outro mock — uma acusação na tela dela nascida de um dublê
        de teste seria a pior estreia possível.
        """
        if uniq is None or self.daemon is None:
            return None
        cartorio = getattr(self.daemon, "_cartorio_do_nascimento", None)
        if not isinstance(cartorio, _sinal_da_barra.CartorioDoNascimento):
            return None
        carimbo = cartorio.do_uniq(uniq)
        if carimbo is None:
            return None
        return {
            "confianca": str(carimbo.confianca),
            "porque": str(carimbo.porque),
            "pede_reconexao": bool(carimbo.pede_reconexao),
            "instancia": str(carimbo.instancia),
            "hw_version": str(carimbo.hw_version),
            "firme": bool(carimbo.firme),
        }

    def _lightbar_read_cached(
        self, node: Any
    ) -> tuple[tuple[int, int, int] | None, bool]:
        """Leitura (rgb, brightness>0) de um nó LED com cache TTL por nó.

        STATUS-01: o `state_full` roda a 10 Hz e `get_rgb`/`is_on` são I/O de
        arquivo — o cache garante no máximo 1 leitura/s por nó
        (`_LIGHTBAR_READ_TTL_SEC`). Keyed pelo `indicator_dir` (estável por nó
        e muda quando o kernel recria o nó — invalidação natural no replug).
        """
        cache = self._lightbar_read_cache
        if cache is None:
            cache = {}
            self._lightbar_read_cache = cache
        cache_key = str(getattr(node, "indicator_dir", "") or f"id:{id(node)}")
        now = time.monotonic()
        hit = cache.get(cache_key)
        if hit is not None and (now - hit[0]) < _LIGHTBAR_READ_TTL_SEC:
            return hit[1], hit[2]
        rgb: tuple[int, int, int] | None = None
        on = False
        with contextlib.suppress(Exception):
            rgb = _rgb_or_none(node.get_rgb())
        with contextlib.suppress(Exception):
            on = bool(node.is_on())
        if len(cache) > 64:
            # Poda defensiva: replug infinito não pode crescer sem teto (o
            # conjunto real é 1-4 nós; 64 já é patológico).
            cache.clear()
        cache[cache_key] = (now, rgb, on)
        return rgb, on

    def _player_slot_for(self, uniq: str | None) -> int | None:
        """Slot de sessão do controle `uniq` via identity_registry (COR-01/D9).

        Consulta DEFENSIVA e só-leitura (``assign=False`` — expor estado nunca
        aloca slot novo). O registry é entregue pela frente de cores/perfis;
        daemon sem o atributo (ou dublê de teste devolvendo mock) → None.
        Controle sem MAC (uniq None) nunca tem slot (D9).
        """
        if uniq is None or self.daemon is None:
            return None
        registry = getattr(self.daemon, "identity_registry", None)
        slot_for = getattr(registry, "slot_for", None) if registry is not None else None
        if not callable(slot_for):
            return None
        raw: Any = None
        with contextlib.suppress(Exception):
            raw = slot_for(uniq, assign=False)
        if isinstance(raw, int) and not isinstance(raw, bool):
            return raw
        return None

    @staticmethod
    def _inputs_from_state(state: Any) -> dict[str, Any] | None:
        """Inputs do PRIMÁRIO a partir do `state` do topo (`daemon._last_state`)."""
        try:
            return {
                "lx": int(state.raw_lx),
                "ly": int(state.raw_ly),
                "rx": int(state.raw_rx),
                "ry": int(state.raw_ry),
                "l2_raw": int(state.l2_raw),
                "r2_raw": int(state.r2_raw),
                "buttons": sorted(state.buttons_pressed),
            }
        except (AttributeError, TypeError, ValueError):
            return None

    @staticmethod
    def _inputs_from_snapshot(snap: Any) -> dict[str, Any] | None:
        """Inputs de um secundário a partir do `EvdevSnapshot` do reader dele."""
        try:
            return {
                "lx": int(snap.lx),
                "ly": int(snap.ly),
                "rx": int(snap.rx),
                "ry": int(snap.ry),
                "l2_raw": int(snap.l2_raw),
                "r2_raw": int(snap.r2_raw),
                "buttons": sorted(snap.buttons_pressed),
            }
        except (AttributeError, TypeError, ValueError):
            return None

    def _coop_live_snapshots(self) -> dict[str, Any]:
        """`CoopManager.live_snapshots()` com blindagem de dublês de teste."""
        coop = (
            getattr(self.daemon, "_coop_manager", None)
            if self.daemon is not None
            else None
        )
        live = getattr(coop, "live_snapshots", None) if coop is not None else None
        if not callable(live):
            return {}
        out: Any = None
        with contextlib.suppress(Exception):
            out = live()
        return out if isinstance(out, dict) else {}

    def _coop_vpads_by_uniq(self) -> dict[str, tuple[str | None, str | None]]:
        """MAC -> (vpad_backend, vpad_motivo) dos jogadores secundários (BT-03).

        Mesma fonte (`coop._players`, getattr defensivo) e mesmo critério de
        degradação do `dedup_status` da Fase 2 — aqui POR CONTROLE em vez de
        agregado. Jogador pendente (sem vpad) fica fora: não é jogador ainda.
        """
        coop = (
            getattr(self.daemon, "_coop_manager", None)
            if self.daemon is not None
            else None
        )
        players = getattr(coop, "_players", None) if coop is not None else None
        if not isinstance(players, dict):
            return {}
        out: dict[str, tuple[str | None, str | None]] = {}
        for mac, player in players.items():
            if not isinstance(mac, str) or mac.startswith("path:"):
                continue
            vpad = getattr(player, "vpad", None)
            if vpad is None:
                continue
            out[mac] = self._vpad_backend_motivo(vpad)
        return out

    @staticmethod
    def _vpad_backend_motivo(vpad: Any) -> tuple[str | None, str | None]:
        """(backend, motivo) de UM vpad — motivo só quando degradado (BT-03).

        Quem diz se degradou é `virtual_pad.motivo_da_degradacao`, o mesmo dono
        do `dedup_status` e do diário: a máscara DualSense no uinput quando o
        caminho é o do DualSense. O caminho Xbox em uinput é escolha dela.
        """
        from hefesto_dualsense4unix.integrations.virtual_pad import motivo_da_degradacao

        raw_backend = getattr(vpad, "backend", None)
        backend = raw_backend if isinstance(raw_backend, str) and raw_backend else None
        return backend, motivo_da_degradacao(vpad)

    # --- NUMA-05: sinal de autoridade de exibição (game/daemon/unknown) ----

    _AUTHORITY_VALUES = ("game", "daemon", "unknown")

    def _game_signal_snapshot(self) -> dict[str, Any]:
        """`game_signal` do `state_full` — quem manda na exibição AGORA.

        Contrato (NUMA-01, `daemon/lifecycle.py`): `daemon.display_authority`
        é property PÚBLICA 'game'|'daemon'|'unknown' — a MESMA leitura que o
        merge-gate do backend (`_game_wins`) e o `ExternalLedSync.tick`
        consultam, nunca uma segunda fonte da verdade. ``degradado`` é
        derivado da PRÓPRIA autoridade: ``authority == "unknown"`` já É o
        estado degradado/fail-safe da síntese da Onda N (ambiguidade —
        detector cego, marker ilegível, ou o sinal simplesmente ainda não
        foi fiado nesta versão do daemon) — nunca inventa 'game'/'daemon'.

        Diagnóstico rico opcional (evidência/motivo/timestamp da última
        transição) é best-effort via `daemon._game_signal.diagnostico()` —
        ponto de extensão forward-compatible; a casca `GameSignal` atual
        (NUMA-01) não o expõe ainda, então ``evidencia``/``motivo``/``desde``
        ficam ``None`` na prática, exceto o `motivo="sinal_nao_wireado"`
        quando `display_authority` nem existe (versão anterior ao NUMA-01).
        Exceção em `diagnostico()` não derruba o `state_full` — a
        `authority` já foi lida antes, independente do diagnóstico.
        """
        authority_raw = (
            getattr(self.daemon, "display_authority", None)
            if self.daemon is not None
            else None
        )
        wired = isinstance(authority_raw, str) and authority_raw in self._AUTHORITY_VALUES
        authority = authority_raw if wired else "unknown"

        evidencia: str | None = None
        motivo: str | None = None if wired else "sinal_nao_wireado"
        desde: float | None = None
        # unknown É o estado degradado/fail-safe por definição da síntese —
        # tanto o "não wireado" (wired=False) quanto o "classify() genuíno
        # devolveu unknown" (wired=True, authority=="unknown") contam.
        degradado = authority == "unknown"

        diag_source = (
            getattr(self.daemon, "_game_signal", None)
            if self.daemon is not None
            else None
        )
        diagnostico = getattr(diag_source, "diagnostico", None)
        if callable(diagnostico):
            with contextlib.suppress(Exception):
                raw_diag = diagnostico()
                if isinstance(raw_diag, dict):
                    evidencia = _as_str_or_none(raw_diag.get("evidencia"))
                    motivo = _as_str_or_none(raw_diag.get("motivo")) or motivo
                    desde_raw = raw_diag.get("desde")
                    if isinstance(desde_raw, (int, float)) and not isinstance(
                        desde_raw, bool
                    ):
                        desde = float(desde_raw)
                    degradado_raw = raw_diag.get("degradado")
                    if isinstance(degradado_raw, bool):
                        degradado = degradado_raw

        return {
            "authority": authority,
            "evidencia": evidencia,
            "motivo": motivo,
            "desde": desde,
            "degradado": degradado,
        }

    # --- GUI-05 item 3: honestidade do wrapper (`wrapper_used`) -----------

    #: PERFIL-MUDO-01 — cache do último cálculo, chaveado pela janela em foco.
    #: `state_full` roda a 10 Hz e `load_all_profiles()` lê o disco inteiro;
    #: sem isto seriam ~140 leituras de JSON por segundo com os 14 perfis dela.
    #: A chave é a tripla que o matcher consome, então a resposta só é
    #: recalculada quando a pergunta muda de verdade.
    _perfil_mudo_cache: tuple[tuple[str, str, str], list[dict[str, str]]] | None = None

    def _perfil_que_nao_entrou(self) -> list[dict[str, str]]:
        """Perfis que são regra DESTE jogo e mesmo assim não entraram.

        Só as regras do jogo em foco (`e_regra_deste_jogo`), e essa poda é a
        diferença entre informação e ruído: com 14 perfis no disco, doze
        "não entraram" a cada janela de desktop, e todos por funcionarem como
        deveriam. O que ela precisa ver é o perfil que ela escreveu PARA aquele
        jogo e que o jogo abriu sem.

        Fora de janela de jogo devolve `[]` sem tocar em disco: o predicado
        `e_regra_deste_jogo` exige um appid em foco, então não há resposta
        possível — e pagar `load_all_profiles()` para descobrir isso, a 10 Hz e
        com ela no desktop, seria o poller cego que esta casa já pagou uma vez.
        """
        from hefesto_dualsense4unix.daemon.launch_env import steam_appid_from_wm_class

        def _txt(nome: str) -> str:
            valor = getattr(self.store, nome, None)
            return valor if isinstance(valor, str) else ""

        wm_class = _txt("window_detect_current_class")
        if steam_appid_from_wm_class(wm_class) is None:
            self._perfil_mudo_cache = None
            return []
        chave = (wm_class, _txt("window_detect_current_name"), _txt("window_detect_current_exe"))
        cache = self._perfil_mudo_cache
        if cache is not None and cache[0] == chave:
            return cache[1]

        from hefesto_dualsense4unix.profiles.loader import load_all_profiles
        from hefesto_dualsense4unix.profiles.porque_nao_entrou import (
            frase_do_perfil_que_nao_entrou,
            perfis_que_nao_entraram,
        )

        info = {"wm_class": chave[0], "wm_name": chave[1], "exe_basename": chave[2]}
        achados = [
            {"nome": a.nome, "frase": frase_do_perfil_que_nao_entrou(a)}
            for a in perfis_que_nao_entraram(info, load_all_profiles())
            if a.e_regra_deste_jogo
        ]
        self._perfil_mudo_cache = (chave, achados)
        return achados

    def _wrapper_used_now(self) -> bool | None:
        """`wrapper_used` do momento: True/False com jogo em foco, None sem.

        Fonte da "janela de jogo": `store.window_detect_last_class` (a última
        wm_class ÚTIL do detector do autoswitch). Limitação documentada: se o
        jogo fechar direto para um desktop vazio ("unknown" não sobrescreve a
        última útil), o valor persiste até outra janela útil ganhar foco — a
        GUI já trata null como "sem jogo" e o marker segue datado.

        A PRIMEIRA detecção de cada appid é carimbada aqui (epoch) e é a base
        da janela de `WRAPPER_MARKER_WINDOW_SEC` contra o `last_run` do
        wrapper; a decisão em si é a função PURA `wrapper_used_state`.
        """
        from hefesto_dualsense4unix.daemon.launch_env import (
            steam_appid_from_wm_class,
            wrapper_used_state,
        )

        wm_class = getattr(self.store, "window_detect_last_class", None)
        appid = steam_appid_from_wm_class(
            wm_class if isinstance(wm_class, str) else None
        )
        if appid is None:
            self._wrapper_first_seen = None
            return None
        first = self._wrapper_first_seen
        if first is None or first[0] != appid:
            first = (appid, time.time())
            self._wrapper_first_seen = first
        return wrapper_used_state(
            appid=appid,
            marker=self._wrapper_marker_cached(),
            first_seen_epoch=first[1],
        )

    def _agendar_arming_do_launch(self) -> None:
        """Arma o modo do perfil quando o ping veio de um launch em curso.

        Roda FORA da resposta (`asyncio.create_task`), por duas razões medidas:

        - o gate de vida do wrapper tem timeout de **1 s**, e armar a máscara
          pode custar até `UHID_BIND_TIMEOUT_S` (0,5 s) mais o stop do vpad
          anterior. Estourar o gate faria o wrapper exportar NENHUMA env — o
          jogo abriria com o controle duplicado. A resposta sai primeiro; o
          arming acontece logo atrás, ainda antes do `exec` do jogo;
        - `create_task` mantém tudo na THREAD do event loop, que é onde o poll
          loop mexe no vpad. Um executor daria corrida com ele.

        O gate de custo é o marker `last_run` (cache TTL de 2 s, o mesmo do
        `wrapper_used`): sem marker fresco não há launch, e um `daemon.status`
        de CLI/GUI não paga nada. A idempotência por `(appid, epoch)` é do
        próprio `arm_launch_profile` — este agendamento pode repetir sem
        rearmar o mesmo launch.
        """
        if self.daemon is None:
            return
        marker = self._wrapper_marker_cached()
        if marker is None:
            return
        from hefesto_dualsense4unix.daemon.launch_env import LAUNCH_ARM_WINDOW_SEC

        if (time.time() - marker[1]) > LAUNCH_ARM_WINDOW_SEC:
            return
        if getattr(self.daemon, "_launch_armed_for", None) == marker:
            return
        with contextlib.suppress(RuntimeError):
            # A referência é guardada de propósito: task sem dono pode ser
            # coletada pelo GC no meio do caminho (o loop só guarda weakrefs),
            # e um arming que some é o defeito de volta.
            tarefa = asyncio.get_running_loop().create_task(self._armar_launch())
            self._launch_arm_task = tarefa
            tarefa.add_done_callback(lambda _t: setattr(self, "_launch_arm_task", None))

    async def _armar_launch(self) -> None:
        """Corpo do arming agendado — best-effort, nunca derruba o loop."""
        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.daemon.launch_env import arm_launch_profile

            resultado = arm_launch_profile(self.daemon)
            if isinstance(resultado, dict) and resultado.get("armado"):
                logger.info(
                    "launch_arm_pelo_ping_do_wrapper",
                    appid=resultado.get("appid"),
                    profile=resultado.get("profile"),
                    convergiu=resultado.get("convergiu"),
                    divergente=resultado.get("divergente"),
                )

    def _pontes_confirmadas_no_tique(self) -> dict[str, Any]:
        """As pontes confirmadas para o `state_full`, com cache TTL.

        BG-02 (25/08/2026). O carimbo existia só no `daemon.status` desde
        19/08, e o preço disso era medido e visível: a aba de perfil precisava
        de uma SEGUNDA ida ao daemon por gesto só para saber se aquele jogo já
        tem ponte (`app/actions/profiles_actions._buscar_as_pontes_confirmadas`
        diz isso com todas as letras). No `state_full` o editor de perfil sabe
        no MESMO estado que já lê no tique.

        A leitura crua é `_pontes_confirmadas_seguro` — a mesma que o
        `daemon.status` usa, e é isso que evita duas respostas para a mesma
        pergunta. O que muda aqui é só o TETO: ver
        `_PONTES_CONFIRMADAS_TTL_SEC` para por que o tique paga cache e o gesto
        paga o disco.
        """
        now = time.monotonic()
        hit = self._pontes_confirmadas_cache
        if hit is not None and (now - hit[0]) < _PONTES_CONFIRMADAS_TTL_SEC:
            return hit[1]
        pontes = _pontes_confirmadas_seguro()
        self._pontes_confirmadas_cache = (now, pontes)
        return pontes

    def _wrapper_marker_cached(self) -> tuple[int, int] | None:
        """Marker `last_run` com cache TTL — o state_full roda a 10-20 Hz."""
        now = time.monotonic()
        hit = self._wrapper_marker_cache
        if hit is not None and (now - hit[0]) < _WRAPPER_MARKER_TTL_SEC:
            return hit[1]
        from hefesto_dualsense4unix.daemon.launch_env import read_last_run_marker

        marker = read_last_run_marker()
        self._wrapper_marker_cache = (now, marker)
        return marker

    def _no_do_vpad_cached(
        self, uniq: str | None, nome: str | None
    ) -> dict[str, Any]:
        """`{evdev, hidraw, ino, hidraw_ino}` do vpad, preso ao evento + `stat`.

        QUEM-SEGURA-O-NOSSO-NO-01. A resposta só muda quando um nó nasce ou some
        em `/dev/input` ou nos `hidraw*` de `/dev` (as duas raízes: a entrada
        nasce antes do hidraw). Com o dono do evento armado ela vale até uma das
        duas gerações mudar (O-REPOUSO-ESPERA-O-EVENTO-01, família 1); sem ele,
        o TTL de sempre. A pergunta ao dono é pelas raízes que a varredura usa
        (`no_do_vpad`), e o dono só responde pelas que olha: a raiz desviada da
        suíte cai no TTL. O `no_ainda_vale` segue barrando o nó que mudou de
        inode.
        """
        chave = ((uniq or "").strip().casefold(), (nome or "").strip())
        if chave == ("", ""):
            return dict(NO_DESCONHECIDO)
        from hefesto_dualsense4unix.core import o_dono_do_evento as _ode
        from hefesto_dualsense4unix.integrations import no_do_vpad as _ndv

        dono = _ode.dono_armado()
        ficha = None if dono is None else dono.ficha(
            (_ndv.RAIZ_DEV_INPUT, _ode.NOMES), (_ndv.RAIZ_DEV, _ode.NOMES)
        )
        cache = self._no_do_vpad_cache
        if cache is None:
            cache = self._no_do_vpad_cache = {}
        hit, now = cache.get(chave), time.monotonic()
        valido = hit is not None and (
            hit[1] == ficha if ficha is not None else now - hit[0] < _NO_DO_VPAD_TTL_SEC
        )
        if hit is not None and valido and no_ainda_vale(hit[2]):
            return dict(hit[2])
        no = resolver_no_do_vpad(uniq=uniq, nome=nome)
        cache[chave] = (now, ficha, no)
        return dict(no)

    # --- CONTROLE-QUE-NAO-ENTROU-01: o controle ligado que não entrou ------

    def _controles_sem_driver_payload(self) -> dict[str, Any]:
        """Quantos DualSense estão ligados e o sistema NÃO conseguiu adotar.

        Derivado do SISTEMA a cada leitura (`dualsense_sem_driver`), nunca de
        um segundo campo mantido em paralelo. A distinção é a lição da
        `ESTADO-QUE-MENTE-01` (03/08), que segue aberta neste mesmo payload: o
        topo do `state_full` é mantido ao lado da lista de controles em vez de
        derivado dela, e por isso a aba afirma "Conectado · USB · 85%" com a
        mesa vazia. Este campo novo não pode nascer com o mesmo defeito.

        `ids` são os nomes de diretório do sysfs (``0005:054C:0CE6.000F`` —
        barramento, fabricante, produto e instância; **não** há MAC neles).
        Vão para o payload porque é o que o `doctor` e o log precisam citar
        para casar com a linha do `bt_rebind_orphans.sh`; a janela usa só a
        quantidade.
        """
        now = time.monotonic()
        hit = self._hid_orfaos_cache
        if hit is not None and (now - hit[0]) < _HID_ORFAOS_TTL_SEC:
            ids = hit[1]
        else:
            ids = dualsense_sem_driver()
            self._hid_orfaos_cache = (now, ids)
        return {"quantidade": len(ids), "ids": list(ids)}

    async def _handle_controller_list(self, params: dict[str, Any]) -> dict[str, Any]:
        """Lista os controles do daemon; opt-in `external` soma o inventário 8BIT-01.

        FEAT-DSX-MULTI-CONTROLLER-01: `controllers` segue com UMA entrada por
        controle físico ADOTADO (DualSense) — shape intocado. O backend real
        expõe `describe_controllers`; backends sem o método (FakeController)
        caem no resumo single-entry.

        8BIT-01 — decisão documentada: o handler é sync-fast (só leitura de
        atributos), então o inventário de gamepads EXTERNOS (read-only, todos
        os vendors) entra SÓ sob `{"external": true}` — quem não pediu não
        paga os 10-40 ms da enumeração. Mesmo sob opt-in, a enumeração roda
        FORA do event loop via `asyncio.to_thread` (pool default do loop, não
        o `daemon._executor` de 2 workers "hefesto-hid" — roubar um worker do
        HID atrasaria output de rumble/led; e `self.daemon` pode ser None).
        NADA disso entra no `state_full` (caminho quente).

        Resposta com opt-in: chave nova `external` = lista de
        `{name, vid, pid, bus, uniq, driver, evdev_path, hidraw[, holders]}`.
        Sem opt-in, a chave nem aparece (payload byte-idêntico ao legado).

        **O NÚMERO ENTRA — 18/09/2026, UM-NUMERO-SO-01.** Até aqui esta lista
        publicava o ``index`` e mais nada sobre quem é quem, enquanto o
        ``daemon.state_full`` (o mesmo daemon, a mesma mesa) publicava
        ``player_slot`` e ``player``. As duas listas discordavam, e a discordância
        foi MEDIDA na mesa dela com os quatro DualSense ligados::

            controller.list   índices  0=vermelho 1=azul  2=roxo 3=branco
            as lâmpadas       jogador  2=vermelho 1=azul  3=roxo 4=branco

        Quem lesse só esta lista chamaria de "Controle 1" o controle que acende
        **jogador 2** na mão dela. O ``index`` não é um número de jogador: é a
        ordem dos HANDLES, e a fila de identidade é outra lista sobre a mesma
        mesa (o bloco *"Listas diferentes sobre a mesma mesa"* em
        ``daemon/subsystems/base.numero_do_assento_na_mesa`` mede a mesma
        divergência pelo lado do som).

        ``player_slot`` e ``numero`` saem pelos MESMOS donos do ``state_full``
        (:meth:`_player_slot_for` e :func:`_numero_de_exibicao`) — nunca uma
        conta nova aqui, que seria a quarta. Leitura pura (``assign=False``):
        listar controle jamais aloca lugar na fila. Sem registry, ``player_slot``
        é ``None`` e ``numero`` cai no ``index + 1``, que é a regra da casa.
        """
        external_raw = params.get("external", False)
        if not isinstance(external_raw, bool):
            raise ValueError("controller.list: 'external' precisa ser boolean")
        describe = getattr(self.controller, "describe_controllers", None)
        if callable(describe):
            result: dict[str, Any] = {"controllers": describe()}
            self._carimbar_o_numero(result["controllers"])
        else:
            connected = self.controller.is_connected()
            result = {
                "controllers": [
                    {
                        "connected": connected,
                        "transport": self.controller.get_transport() if connected else None,
                    }
                ]
            }
        if external_raw:
            # 8BIT-02/EXT-04/NUMA-05: os externos numeram CONTINUANDO os
            # DualSense. A fonte do slot é o registry persistente do daemon
            # (leitura PURA — quem escreve o LED é o tick lento, nunca este
            # handler); com o registry presente, `player_slot=None` (sem
            # opinião ainda) É o resultado — nunca mais o posicional. O
            # posicional ds_count+índice+1 só sobrevive sem `daemon`/registry
            # nenhum (daemon fake/legado — compat).
            ds_count = sum(
                1
                for c in result["controllers"]
                if isinstance(c, dict) and c.get("connected")
            )
            registry = (
                getattr(self.daemon, "external_registry", None)
                if self.daemon is not None
                else None
            )
            peek = getattr(registry, "peek", None) if registry is not None else None
            resolver = peek if callable(peek) else None
            result["external"] = await asyncio.to_thread(
                _external_inventory, ds_count, resolver
            )
        return result

    def _indice_do_alvo(self, *, jogador: int | None, uniq: str | None) -> int:
        """Traduz «jogador N» / endereço para o índice dos handles.

        UM-NUMERO-SO-01. A tradução mora no DAEMON porque as duas listas são
        dele: a dos handles (``describe_controllers``) e a da fila de
        identidade (``identity_registry``). Ver a docstring de
        :meth:`_handle_controller_target_set` para o que custava não traduzir.

        RECUSA com frase quando o alvo não está na mesa. A alternativa — cair
        no broadcast — pintaria os quatro controles no gesto em que ela pediu
        UM, que é exatamente o defeito que o seletor existe para matar.
        """
        describe = getattr(self.controller, "describe_controllers", None)
        entradas = describe() if callable(describe) else []
        if not isinstance(entradas, list):
            entradas = []
        entradas = [e for e in entradas if isinstance(e, dict)]
        self._carimbar_o_numero(entradas)
        if uniq is not None:
            from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

            procurado = (norm_mac(uniq) or "").lower()
            for entrada in entradas:
                if (norm_mac(str(entrada.get("uniq") or "")) or "").lower() == procurado:
                    indice = entrada.get("index")
                    if isinstance(indice, int) and not isinstance(indice, bool):
                        return indice
            raise ValueError(
                "controller.target.set: este controle não está na mesa"
            )
        for entrada in entradas:
            if entrada.get("numero") == jogador:
                indice = entrada.get("index")
                if isinstance(indice, int) and not isinstance(indice, bool):
                    return indice
        na_mesa = sorted(
            n for n in (e.get("numero") for e in entradas) if isinstance(n, int)
        )
        raise ValueError(
            f"controller.target.set: não há Controle {jogador} na mesa"
            + (f" — há {na_mesa}" if na_mesa else "")
        )

    def _carimbar_o_numero(self, entries: Any) -> None:
        """Põe ``player_slot`` e ``numero`` em cada entrada — UM-NUMERO-SO-01.

        Os dois donos são os do ``state_full``; aqui não há conta nenhuma. O
        ``numero`` é o carimbo que faltava: ``player_slot`` pode ser ``None``
        (registry ausente, controle que ainda não estreou na fila) e quem lê
        precisaria repetir a regra de queda para saber o "Controle N". Repetir
        é como nasceram as três contas que a MESA-CHEIA-11 matou.

        Defensivo por inteiro: esta lista é publicada para a GUI, a CLI e o
        applet, e nenhum deles pode ficar sem mesa porque um registry dublado
        levantou.
        """
        if not isinstance(entries, list):
            return
        for entrada in entries:
            if not isinstance(entrada, dict):
                continue
            with contextlib.suppress(Exception):
                if not isinstance(entrada.get("player_slot"), int) or isinstance(
                    entrada.get("player_slot"), bool
                ):
                    entrada["player_slot"] = self._player_slot_for(
                        entrada.get("uniq")
                    )
                entrada["numero"] = _numero_de_exibicao(entrada)

    async def _handle_controller_target_set(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        """Define o ALVO das ações de output (FEAT-DSX-CONTROLLER-SELECTOR-01).

        Params:
            index: int (posição em `controllers`, 0 = primário) ou null (TODOS).
            jogador: int (o número que ela VÊ — 1..N) — UM-NUMERO-SO-01.
            uniq: str (o endereço do controle) — UM-NUMERO-SO-01.

        Com o alvo setado, lightbar/gatilhos/player-LED/rumble/mic-LED passam a
        mirar SÓ aquele controle — resolve o "ambos mostram Player 1". `index`
        null volta ao broadcast (padrão). Backends sem o método (FakeController,
        single-instance) são tolerados via getattr e tratados como broadcast.

        **AS DUAS PORTAS NOVAS, e a razão é a mesma queixa — 18/09/2026.** Este
        método falava só a língua dos HANDLES, e a pessoa fala a língua das
        LÂMPADAS. Na mesa dela, com os quatro ligados, ``index=0`` mira o
        controle que acende **jogador 2**: quem traduzisse "o Controle 1 dela"
        para ``index=0`` mandaria a cor para o controle errado, e a queixa
        chegaria como *"mudei a cor do 1 e mudou a do 2"*. Quem tinha de
        traduzir era o daemon, que é o dono das duas listas — não cada
        chamador, cada um com a sua cópia da conta.

        ``jogador`` e ``uniq`` resolvem para o índice interno AQUI, pelos
        mesmos donos do resto da casa (:func:`_numero_de_exibicao` sobre a
        lista carimbada por :meth:`_carimbar_o_numero`). Os três são
        MUTUAMENTE EXCLUSIVOS: mandar dois seria mandar o daemon escolher em
        que acreditar, e "escolher em silêncio" é como um clique dela vai parar
        no aparelho errado. Número que não está na mesa RECUSA com frase — não
        cai no broadcast, que pintaria os quatro quando ela pediu um.
        """
        index = params.get("index")
        jogador = params.get("jogador")
        uniq = params.get("uniq")
        # bool é subclasse de int — rejeitar True/False como índice.
        if index is not None and (isinstance(index, bool) or not isinstance(index, int)):
            raise ValueError("controller.target.set: 'index' precisa ser int ou null")
        if jogador is not None and (
            isinstance(jogador, bool) or not isinstance(jogador, int)
        ):
            raise ValueError("controller.target.set: 'jogador' precisa ser int ou null")
        if uniq is not None and not isinstance(uniq, str):
            raise ValueError("controller.target.set: 'uniq' precisa ser texto ou null")
        dados = [p for p in ("index", "jogador", "uniq") if params.get(p) is not None]
        if len(dados) > 1:
            raise ValueError(
                "controller.target.set: mande UM alvo só — "
                + ", ".join(dados)
                + " vieram juntos"
            )
        if jogador is not None or uniq is not None:
            index = self._indice_do_alvo(jogador=jogador, uniq=uniq)
        setter = getattr(self.controller, "set_output_target", None)
        if not callable(setter):
            return {"status": "ok", "target_index": None}
        effective = setter(index)
        # Coerção defensiva: backend real devolve int|None; um mock devolveria
        # outra coisa — normaliza para int|None serializável.
        target_index = (
            effective if isinstance(effective, int) and not isinstance(effective, bool) else None
        )
        return {"status": "ok", "target_index": target_index}

    # --- rumble ----------------------------------------------------------

    async def _handle_lightbar_reset(self, params: dict[str, Any]) -> dict[str, Any]:
        """Manda o Reset LED state (0x08) sob demanda — INSTRUMENTO de medição.

        LIGHTBAR-MEDIR-O-0X08-01 (08/08/2026). Ver
        `backend_pydualsense.enviar_release_leds` para as três medições que este
        caminho existe para conciliar. Em uma linha: o 0x08 devolve o claim da
        lightbar ao host, e a suspeita é que ele só TRAVA quando mandado dentro
        da janela de ~3,4 s pós-conexão. Sem um gesto sob demanda, essa
        diferença não é falsificável sem brigar com o daemon pelo hidraw.

        ``uniq`` opcional restringe a um controle. A resposta traz o que foi
        enviado por handle — ``{}`` quer dizer "nenhum handle aberto", que é
        informação, não falha.
        """
        uniq = params.get("uniq")
        if uniq is not None and not isinstance(uniq, str):
            raise ValueError("lightbar.reset: 'uniq' precisa ser texto")
        # O backend é `self.controller` (o `IController` que o IpcServer
        # carrega), não `daemon.backend` — o primeiro tiro deste instrumento
        # errou exatamente aqui, e o defeito foi útil: provou que o handler
        # levanta ANTES de escrever no controle, então uma chamada que falha
        # não gasta a medição.
        enviar = getattr(self.controller, "enviar_release_leds", None)
        if not callable(enviar):
            raise RuntimeError("backend sem suporte a lightbar.reset")
        enviados = enviar(uniq=uniq)
        return {"status": "ok", "enviados": enviados}

    async def _handle_debug_player_leds(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        """Liga/desliga a escrita do LED de JOGADOR — INSTRUMENTO de eliminação.

        LIGHTBAR-ISOLAR-OS-PLAYERS-01 (08/08/2026), hipótese dela. Ver
        `backend_pydualsense.suprimir_player_leds` para o porquê e para as
        medições que apontam para cá.

        Comutável ao vivo de propósito: o experimento anterior se perdeu porque
        o instrumento exigia reiniciar o daemon, e o restart curou a barra antes
        do gesto que se queria medir.
        """
        suprimir = params.get("suprimir")
        if not isinstance(suprimir, bool):
            raise ValueError("debug.player_leds exige 'suprimir' booleano")
        alternar = getattr(self.controller, "suprimir_player_leds", None)
        if not callable(alternar):
            raise RuntimeError("backend sem suporte a debug.player_leds")
        return {"status": "ok", "suprimir": bool(alternar(suprimir))}

    async def _handle_rumble_set(self, params: dict[str, Any]) -> dict[str, Any]:
        """Fixa a vibração; RECUSA no Modo Nativo (FEAT-RUMBLE-POLICY-01 + NATIVO-RUMBLE-01).

        Persiste (weak, strong) brutos em daemon.config.rumble_active para que
        o poll loop continue re-afirmando via _reassert_rumble. O multiplicador
        de política é aplicado antes de enviar ao hardware — tanto aqui quanto
        em _reassert_rumble.

        MESA-CHEIA-05 (E0): junto do par vai o DONO dele
        (`rumble_active_uniq`), congelado agora. Sem isso o reassert do poll
        loop reescrevia no alvo DE AGORA, e trocar o seletor levava o valor de
        um controle para outro.

        NATIVO-RUMBLE-01 (19/08/2026): no Modo Nativo o pedido é RECUSADO, com
        motivo — ver o bloco de comentário em `daemon.subsystems.rumble`. A
        forma da resposta é a mesma (`weak`/`strong` continuam lá, dizendo o que
        FICOU valendo); o que muda é o `status`, que passa a "recusado", e o
        `desfecho`, que nomeia o porquê. Mesmo desenho do `coop.set` que recusa
        desligar e do vocabulário `EMU_*` do gamepad.

        BROADCAST-PROIBIDO-01 (24/08/2026): o alvo escolhido no seletor e FORA
        da mesa também RECUSA, pela mesma ordem e o mesmo molde da recusa de
        Modo Nativo três linhas acima — `app/ipc_bridge.py:600`
        (`rumble_set_checked`) já lê esse molde, então nenhuma ponte precisa
        nascer. É o chamador de produção que faltava a
        `PyDualSenseController.alvo_de_output_ausente` (zero antes desta
        leva): sem consultar, `daemon_cfg.rumble_active` era armado e
        `set_rumble` chamado incondicionalmente, e o `_for_each_com_key` (já
        curado pelo F4) escrevia zero no ausente — mas o handler respondia
        "ok" mesmo assim, e o reassert de 5 Hz insistia num par que nunca
        chegou a lugar nenhum.
        """
        from hefesto_dualsense4unix.daemon.subsystems.rumble import (
            MOTIVO_ALVO_FORA_DA_MESA,
            MOTIVO_MODO_NATIVO_MANDA_NOS_MOTORES,
            RUMBLE_APLICADO,
            RUMBLE_RECUSADO_ALVO_AUSENTE,
            RUMBLE_RECUSADO_MODO_NATIVO,
            modo_nativo_manda_nos_motores,
        )

        weak = params.get("weak")
        strong = params.get("strong")
        if not isinstance(weak, int) or not isinstance(strong, int):
            raise ValueError("rumble.set exige 'weak' e 'strong' inteiros 0-255")
        weak = max(0, min(255, weak))
        strong = max(0, min(255, strong))
        # Persiste estado bruto antes de aplicar para o poll loop continuar re-afirmando.
        daemon_cfg = getattr(self.daemon, "config", None) if self.daemon else None
        if modo_nativo_manda_nos_motores(self.daemon):
            # A recusa vem ANTES de qualquer escrita: nem `rumble_active` (que
            # desarmaria a HARM-16), nem `set_rumble` (que armaria o handle do
            # backend e dispararia sozinho no desmute), nem a trava manual.
            par_de_pe = getattr(daemon_cfg, "rumble_active", None)
            logger.warning(
                "rumble_set_recusado_modo_nativo",
                weak=weak,
                strong=strong,
                par_de_pe=par_de_pe,
            )
            return {
                "status": "recusado",
                "desfecho": RUMBLE_RECUSADO_MODO_NATIVO,
                "motivo": MOTIVO_MODO_NATIVO_MANDA_NOS_MOTORES,
                # A verdade sobre o que FICOU, não sobre o que foi pedido.
                "weak": par_de_pe[0] if par_de_pe else 0,
                "strong": par_de_pe[1] if par_de_pe else 0,
                "passthrough": par_de_pe is None,
            }
        alvo_ausente_fn = getattr(self.controller, "alvo_de_output_ausente", None)
        alvo_ausente = alvo_ausente_fn() if callable(alvo_ausente_fn) else None
        if isinstance(alvo_ausente, str) and alvo_ausente:
            # Mesma ordem da recusa de Modo Nativo: nada é armado.
            par_de_pe = getattr(daemon_cfg, "rumble_active", None)
            logger.warning(
                "rumble_set_recusado_alvo_ausente",
                weak=weak,
                strong=strong,
                alvo=alvo_ausente,
                par_de_pe=par_de_pe,
            )
            return {
                "status": "recusado",
                "desfecho": RUMBLE_RECUSADO_ALVO_AUSENTE,
                "motivo": MOTIVO_ALVO_FORA_DA_MESA,
                "weak": par_de_pe[0] if par_de_pe else 0,
                "strong": par_de_pe[1] if par_de_pe else 0,
                "passthrough": par_de_pe is None,
            }
        if daemon_cfg is not None:
            daemon_cfg.rumble_active = (weak, strong)
            daemon_cfg.rumble_active_uniq = uniq_do_alvo_de_output(self.controller)
            # O CARIMBO DO TETO DE OCIOSIDADE — A-TELA-QUE-TRAVA-02, 15/09/2026.
            # É a hora em que alguém disse "eu ainda estou segurando". Passado
            # `rumble.TETO_DO_RUMBLE_FIXADO_S` sem um novo, o reassert devolve
            # os motores ao jogo. Ver a prosa em
            # `daemon/subsystems/rumble.reassert_rumble`.
            daemon_cfg.rumble_active_em = time.monotonic()
        # Aplica política antes de enviar ao hardware.
        eff_weak, eff_strong = apply_rumble_policy(self.daemon, weak, strong)
        self.controller.set_rumble(weak=eff_weak, strong=eff_strong)
        # (a trava manual saía daqui — 14/09/2026,
        #  `D-1409-A-TRAVA-MANUAL-SAI-O-PERFIL-APLICA-TUDO`)
        return {
            "status": "ok",
            "desfecho": RUMBLE_APLICADO,
            "weak": weak,
            "strong": strong,
        }

    async def _handle_rumble_stop(self, params: dict[str, Any]) -> dict[str, Any]:
        """Para o rumble e fixa (0, 0); no Modo Nativo SOLTA o par (NATIVO-RUMBLE-01).

        Zera os motores imediatamente e atualiza daemon.config.rumble_active para
        (0, 0) de forma que o poll loop re-afirme o silêncio, evitando que outro
        write HID re-ative motores inadvertidamente. Use rumble.passthrough para
        liberar controle completo ao jogo.

        MESA-CHEIA-05 (E0): o silêncio deliberado também tem dono — quem
        mandou calar UM controle não mandou calar o que entrar no seletor
        depois.

        MESA-CHEIA-05 (E0, terceira rodada) — **e cala quem está vibrando, não
        só quem está no seletor.** Medido em 14/08 contra `git archive HEAD`,
        com os quatro controles: ela fixa 160/220 no Controle 2, move o seletor
        para o 3 e clica «Parar». Os zeros iam para o 3 e o **2 continuava em
        220/160**; antes de o par ter dono, voltar o seletor ao 2 o silenciava,
        e com o dono congelado voltar o seletor deixou de significar coisa
        alguma — o gesto criava um beco sem saída. «Parar» quer dizer *cale o
        que está vibrando*, então o dono anterior leva os zeros ANTES de o
        endereço passar para o seletor de agora. A §5 da sprint, pelo nome: *"a
        volta ao neutro vale tanto quanto a ida"*.

        NATIVO-RUMBLE-01 (19/08/2026) — **dentro do Modo Nativo o "Parar" SOLTA
        o par em vez de fixar (0,0)**, e este era o caminho mais traiçoeiro dos
        três: `(0,0)` não é `None`, então o silêncio deliberado desarmava a
        HARM-16 exatamente igual a um par de vibração — a usuária clicava
        "Parar" achando que estava calando o controle, e era esse clique que
        deixava o motor do jogo girando na SAÍDA do modo.

        Recusar em bloco, como o `rumble.set` faz, seria pior: um par fixado
        antes do modo ficaria armado apesar de ela ter pedido silêncio, e
        dispararia na saída. Soltar o par (`None`, o mesmo estado do
        `rumble.passthrough`) atende o que dá para atender — o Hefesto para de
        mandar vibração — mantém a HARM-16 armada para zerar o hardware na
        saída, e diz em voz alta o que NÃO consegue fazer: calar o motor que o
        jogo está tocando pelo hidraw. **Ponto em aberto para ela:** a
        alternativa é recusar este gesto igual aos outros; a medição de 19/08
        levantou a pergunta e não a respondeu.
        """
        # Import local, e o motivo foi MEDIDO em 14/08 (não é o ciclo do
        # reassert — no topo importa sem ciclo nenhum, nas cinco ordens de
        # entrada que testei): hoje `import ...daemon.ipc_handlers` carrega
        # ZERO módulos de `daemon.subsystems`, e puxar um deles executa o
        # `subsystems/__init__.py`, que importa TODOS — bt_mic, metrics,
        # plugins, udp, gamepad. Um handler de rumble não paga essa conta no
        # import de quem só quer falar IPC.
        from hefesto_dualsense4unix.daemon.subsystems.rumble import (
            MOTIVO_MODO_NATIVO_SOLTOU_O_PAR,
            RUMBLE_PARADO,
            RUMBLE_SOLTO_NO_MODO_NATIVO,
            modo_nativo_manda_nos_motores,
            silenciar_dono_abandonado,
        )

        daemon_cfg = getattr(self.daemon, "config", None) if self.daemon else None
        dono_de_agora = uniq_do_alvo_de_output(self.controller)
        if modo_nativo_manda_nos_motores(self.daemon):
            par_solto = getattr(daemon_cfg, "rumble_active", None)
            if daemon_cfg is not None:
                daemon_cfg.rumble_active = None
                daemon_cfg.rumble_active_uniq = None
                daemon_cfg.rumble_dono_vibrando = None
            # O handle do backend vai a zero de propósito, mesmo mutado: o valor
            # armado SOBREVIVE ao mute e dispara sozinho no desmute (medido em
            # 19/08 — o report de saída carregava os motores da usuária). Zerar
            # aqui é o que impede o par solto de voltar pela porta do backend.
            with contextlib.suppress(Exception):
                self.controller.set_rumble(weak=0, strong=0)
            logger.warning(
                "rumble_stop_soltou_o_par_no_modo_nativo",
                par_solto=par_solto,
            )
            return {
                "status": "ok",
                "desfecho": RUMBLE_SOLTO_NO_MODO_NATIVO,
                "motivo": MOTIVO_MODO_NATIVO_SOLTOU_O_PAR,
                "passthrough": True,
            }
        if daemon_cfg is not None:
            par_velho = getattr(daemon_cfg, "rumble_active", None)
            dono_velho = getattr(daemon_cfg, "rumble_active_uniq", None)
            daemon_cfg.rumble_active = (0, 0)
            daemon_cfg.rumble_active_uniq = dono_de_agora
            # O CARIMBO VALE PARA O SILÊNCIO TAMBÉM — A-TELA-QUE-TRAVA-02.
            # Um `(0, 0)` fixo que ninguém rebate é um jogo mudo, e a regra dela
            # de 15/09/2026 é que o "Parar" só para o TESTE: para calar a
            # vibração no jogo ela zera o slicer do motor ou o degrau do perfil.
            daemon_cfg.rumble_active_em = time.monotonic()
            # Só quem vibrava por NOSSA conta é resgatado: par nenhum (o jogo
            # dirige) ou par (0,0) (já calado) não abandonam ninguém.
            if par_velho is not None and any(par_velho):
                silenciar_dono_abandonado(self.controller, dono_velho, dono_de_agora)
            # O par de agora é (0,0): ninguém mais vibra por nossa conta, e a
            # anotação do poll loop não pode ficar rançosa cobrando um resgate
            # que este gesto já pagou.
            daemon_cfg.rumble_dono_vibrando = None
        self.controller.set_rumble(weak=0, strong=0)
        # (a trava manual saía daqui — 14/09/2026,
        #  `D-1409-A-TRAVA-MANUAL-SAI-O-PERFIL-APLICA-TUDO`)
        return {"status": "ok", "desfecho": RUMBLE_PARADO}

    async def _handle_rumble_passthrough(self, params: dict[str, Any]) -> dict[str, Any]:
        """Libera controle de rumble para jogo/UDP (BUG-RUMBLE-APPLY-IGNORED-01).

        Zera daemon.config.rumble_active, desativando a re-asserção do poll loop.
        O jogo retoma controle via UDP ou emulação Xbox360. Use rumble.set para
        retomar controle manual.

        Params:
            enabled: bool — True = habilitar passthrough (zerar rumble_active).
                            False = sem efeito; para fixar valores use rumble.set.

        ONDA-U (Causa A, fix HIGH 2026-07-20 — "trava sem fim"): `rumble.set`/
        `rumble.stop` armam `mark_manual_trigger_active()` (silêncio ou valor
        fixo são overrides DELIBERADOS, que devem sobreviver a uma troca de
        foco — mesma semântica de `trigger.set`). Mas este handler é o gesto
        SIMÉTRICO de liberação ("Devolver ao jogo" da aba Rumble e o fim do
        "Testar motores" em `_rumble_test_stop`, que sempre termina chamando
        `rumble_passthrough(True)`) — o único par de `clear_manual_trigger_
        active()` do repo vivia em `profile.switch`/`trigger.reset`; sem este
        `elif`, armar aqui TAMBÉM deixava a trava permanentemente ligada (sem
        timeout, sem indicador na GUI) até a usuária ir na aba Perfis clicar
        "Ativar" — silenciando o autoswitch por engano numa ação pensada para
        NÃO deixar rastro. `enabled=False` é documentado como sem efeito (nem
        rumble_active é tocado) — não mexe na trava por coerência.
        """
        enabled = params.get("enabled")
        if not isinstance(enabled, bool):
            raise ValueError("rumble.passthrough exige 'enabled' boolean")
        if enabled:
            daemon_cfg = getattr(self.daemon, "config", None) if self.daemon else None
            if daemon_cfg is not None:
                daemon_cfg.rumble_active = None
                # MESA-CHEIA-05 (E0): sem par fixado não há dono a lembrar.
                daemon_cfg.rumble_active_uniq = None
            # F1 (auditoria 21/07): limpa SÓ a categoria "rumble" — o fim do
        return {"status": "ok", "passthrough": enabled}

    async def _handle_rumble_policy_set(self, params: dict[str, Any]) -> dict[str, Any]:
        """Altera política global de intensidade de rumble (FEAT-RUMBLE-POLICY-01).

        Params:
            policy: "economia" | "balanceado" | "max" | "auto" | "custom"
        """
        policy = params.get("policy")
        valid_policies = ("economia", "balanceado", "max", "auto", "custom")
        if policy not in valid_policies:
            raise ValueError(
                f"rumble.policy_set: policy deve ser um de {valid_policies}"
            )
        daemon_cfg = getattr(self.daemon, "config", None) if self.daemon else None
        if daemon_cfg is None:
            raise ValueError("daemon não disponível para alterar política de rumble")
        daemon_cfg.rumble_policy = policy
        # FEAT-RUMBLE-POLICY-PROFILE-01: gesto MANUAL da usuária na política —
        # carimba o lock de 30s e limpa a origem "perfil" (um perfil sem
        # opinião não reverte mais o que ela escolheu na mão).
        self._mark_rumble_policy_manual()
        logger.info("rumble_policy_alterada", policy=policy)
        return {"status": "ok", "policy": policy}

    async def _handle_rumble_policy_custom(self, params: dict[str, Any]) -> dict[str, Any]:
        """Define política "custom" com multiplicador explícito (FEAT-RUMBLE-POLICY-01).

        Params:
            mult: float 0.0-2.0 (acima de 1.0 AMPLIFICA o que o jogo pediu)

        HARM-19: a faixa era `0.0-1.0` aqui e `0.0-2.0` no esquema de perfil
        (`RumbleConfig.custom_mult`), com o slider da GUI indo até 200% — três
        donos, três faixas. O slider manda `valor/100`, então de 101% em diante a
        usuária recebia um erro de validação (que a aba ainda reportava como
        "daemon offline?"). Alinhado ao esquema, que é quem documenta a intenção:
        o `BUG-RUMBLE-CUSTOM-MULT-CAP-01` subiu o slider para 200% justamente
        porque "o schema aceita custom_mult até 2.0" — e esqueceu deste handler.
        """
        mult_raw = params.get("mult")
        try:
            mult = float(mult_raw)  # type: ignore[arg-type]
        except (TypeError, ValueError) as exc:
            raise ValueError("rumble.policy_custom: 'mult' precisa ser float") from exc
        if not (0.0 <= mult <= RUMBLE_CUSTOM_MULT_MAX):
            raise ValueError(
                f"rumble.policy_custom: mult fora de [0.0, {RUMBLE_CUSTOM_MULT_MAX}]: {mult}"
            )
        daemon_cfg = getattr(self.daemon, "config", None) if self.daemon else None
        if daemon_cfg is None:
            raise ValueError("daemon não disponível para alterar política de rumble")
        daemon_cfg.rumble_policy = "custom"
        daemon_cfg.rumble_policy_custom_mult = mult
        # FEAT-RUMBLE-POLICY-PROFILE-01: gesto MANUAL — mesma razão do
        # rumble.policy_set acima.
        self._mark_rumble_policy_manual()
        logger.info("rumble_policy_custom_definida", mult=mult)
        return {"status": "ok", "mult": mult}

    @staticmethod
    def _chave_de_peca_que_grava(alvo: str) -> str | None:
        """A chave sob a qual é SEGURO gravar no perfil, ou `None`.

        **`norm_mac` sozinho não serve para GRAVAR, e isto foi medido em
        04/09/2026** pela régua desta sprint. A docstring dele promete `None`
        *"quando não há nenhum dígito hex (ex.: `key` que é um `path`)"*, e a
        promessa não se cumpre para um path que POR ACASO tem letras hex:
        ``norm_mac("path:/dev/input/event9")`` devolve ``"adeee9"`` — uma chave
        que parece boa e que motor nenhum casa. Para LER, isso é inofensivo (a
        chave simplesmente não bate, e `a08_conexoes._so_hex` já registra que
        *"as duas erram, e errar de um jeito só é o ponto"*); para GRAVAR é o
        defeito mais caro desta casa, porque a escolha dela vai para o disco e
        **some calada**.

        As duas condições, e as duas são verificáveis:

        - **doze dígitos hex** — é o que um MAC é. Um `path:` ou um
          `usb-0000:00:14.0-3` não passa;
        - **não é vpad** (`02fe…`, `broker.hidraw_broker.VPAD_UNIQ_PREFIX`) —
          o gamepad virtual não é uma peça de plástico e não tem motor próprio.

        Recusar em voz alta é a direção certa do erro: um endereço de forma
        inesperada vira `sem_endereco` com motivo, e não um override fantasma.

        A REGRA MUDOU DE CASA, NÃO DE CONTEÚDO — TROCA-DENTRO-DO-JOGO-01,
        14/09/2026: ela mora em `profiles/manager.chave_de_peca_que_grava`, ao
        lado do gravador do modo e do da máscara, porque agora há gesto que
        grava sem passar por este mixin. Uma segunda cópia seria a próxima a
        divergir — e esta é a chave que faz a escolha dela sumir calada.
        """
        from hefesto_dualsense4unix.profiles.manager import chave_de_peca_que_grava

        return chave_de_peca_que_grava(alvo)

    def _perfil_que_grava(self) -> str | None:
        """Em que perfil uma escolha POR PEÇA vai ser gravada — `None` quando nenhum.

        A-PERNA-QUE-FALTA-01, 11/09/2026. **DUAS PERNAS, e a segunda é a do
        próprio boot deste daemon.**

        O QUE ESTA FUNÇÃO CURA, e foi medido na conferência da
        `O-SALVAR-DA-JOGAR-01`: com `self.store.active_profile` em `None` e os
        marcadores em disco valendo — *o estado da máquina dela*, descrito em
        `profiles_actions.perfil_que_esta_valendo` — os três gravadores deste
        arquivo respondiam `sem_perfil` e **não gravavam byte nenhum**. O
        `gamepad.mask.set` fazia isso CALADO: o registro de sessão guardava a
        máscara, a tela acendia o chip, e o `.json` do perfil ficava
        byte-idêntico. Amanhã a escolha não estava lá.

        A SEGUNDA PERNA NÃO INVENTA POLÍTICA NOVA — `utils/session.
        resolve_boot_profile` é o MESMO resolvedor que `daemon/connection.py`
        usa para restaurar o perfil ao ligar (`session.json` + o marker
        `active_profile.txt`, com a regra de desempate escrita lá). Curar aqui é
        devolver a simetria que o boot já tem, não criar uma terceira leitura —
        e é por isso que `utils/session.py` não é tocado.

        **O NOME DO DISCO SÓ VALE SE ELE CARREGAR**, e esta guarda é a razão de
        a função existir em vez de três `or resolve_boot_profile()`. A docstring
        do resolvedor avisa: *"esta função só resolve NOMES — não valida se o
        perfil carrega"*, e quem cobre marker órfão é o `restore_last_profile`.
        Sem a confirmação, um marker apontando para um perfil apagado trocaria o
        `sem_perfil` calado de hoje por um `FileNotFoundError` estourando no
        meio de um gesto dela — que é piorar, não curar.

        NUNCA LEVANTA: quem chama é rota de escrita de um clique. Uma exceção
        aqui derrubaria o gesto inteiro por causa de um arquivo de sessão, que é
        a doença que o `nome_do_ativo` da interface já trata do outro lado.
        """
        # A REGRA MUDOU DE CASA, NÃO DE CONTEÚDO — MODO-DE-CONEXAO-01, 13/09/2026.
        # O PS + R3 passou a gravar no perfil ativo e não passa por este mixin;
        # uma segunda cópia das duas pernas ali seria a próxima a divergir.
        from hefesto_dualsense4unix.profiles.manager import nome_do_perfil_que_grava

        return nome_do_perfil_que_grava(getattr(self.store, "active_profile", None))

    async def _handle_rumble_motores_set(self, params: dict[str, Any]) -> dict[str, Any]:
        """`rumble.motores.set` — a barra de CADA motor, no perfil (VIBRACAO-POR-MOTOR-01).

        Params: ``{uniq?: str, forte_pct?: int, fraco_pct?: int}`` — 0 a 100.
        `uniq` omitido = o primário; campo omitido = **não mexe naquela barra**.

        A DECISÃO É DELA, 04/09/2026, e veio fora das três opções que eu ofereci
        (eu perguntei se a barra mandava o par `rumble.set` agora ou virava
        leitura):

            *"os slcers do botão esquerdo e direito (forte e fraco) se
            multiplicam (interagem com os botões economia, moderado,máximo, se
            eu tiver 150% do perfil de vibração e as duas linhas estiverem 100
            entao a vibração dos 2 será 150%, mas se so a do motor fraco tiver
            100 e a outrqa 50% então será 150 em um e 75% no outro entende?"*
            <!-- noqa-acento: citação literal dela -->

        **A barra não é um comando: é POLÍTICA.** Por isso ela vai para o
        PERFIL, ao lado do degrau daquela peça, e não para o `DaemonConfig`.
        `rumble.set {weak, strong}` continua sendo o comando de tremer agora, e
        este método não o chama — são camadas diferentes, pela mesma razão que
        separa `mic.set` de `mic.volume.set`.

        POR QUE É UM MÉTODO DO DAEMON, e não a tela gravando o perfil sozinha
        (que é como o teto por controle faz, em `a08_conexoes.teto_da_vibracao`):
        **o daemon MEMOIZA o mapa por peça**, chaveado pelo nome do perfil
        (`daemon.subsystems.gamepad._motores_do_perfil_ativo` — o FF do jogo
        chega a centenas de Hz e ler o disco por report seria uma tempestade de
        syscalls). Uma gravação de fora do daemon deixaria a barra nova valendo
        **só na próxima troca de perfil**, com a tela dizendo "aplicado" sobre
        um motor que não mudou. A linha que fecha isso é uma só, e está logo
        abaixo: `daemon._rumble_motores_pct = None`.

        100 EM AMBAS APAGA OS CAMPOS em vez de gravar `100`, e é a mesma regra
        de `_com_o_teto`: no aparelho "escreveu 100" e "não escreveu" são
        idênticos (fator 1,0), então guardar o override só deixaria no disco uma
        opinião que o motor ignora — e uma chave a mais para um hefesto antigo
        (`extra="forbid"`) recusar num downgrade. A seção `rumble` inteira só
        cai quando ela fica vazia: o degrau daquela peça (`policy`) mora ali e
        não é deste gesto.

        NADA MUDOU = NÃO REGRAVA. Um `save_profile` troca a data do arquivo e
        faz o daemon reaplicar o perfil; no meio de uma partida isso não é de
        graça. Mesma decisão de `_com_o_teto`.

        A FAIXA É DA BORDA DO ESQUEMA, e não digitada aqui: quem recusa o 101 é
        `ControllerRumbleOverride`, com a frase que EXPLICA por que a barra não
        passa de 100 (ela é o SEGUNDO fator; quem amplifica é o degrau). Uma
        segunda faixa neste handler seria o HARM-19 renascendo — foi exatamente
        assim que `rumble.policy_custom` e o esquema divergiram em 0,0-1,0 contra
        0,0-2,0, com a usuária levando erro de validação a partir de 101 %.
        """
        from hefesto_dualsense4unix.daemon.ganho_da_haptica import GANHO
        from hefesto_dualsense4unix.profiles.o_padrao_do_computador import (
            chave_no_perfil,
            gravar_pelo_gesto,
        )
        from hefesto_dualsense4unix.profiles.schema import (
            HAPTICA_PCT_MAX,
            HAPTICA_PCT_PADRAO,
            MOTOR_PCT_MAX,
            ControllerOverrides,
            ControllerRumbleOverride,
            pct_da_haptica,
        )

        pedidos: dict[str, int] = {}
        # O GANHO DA HÁPTICA (O-GANHO-DA-HAPTICA-TEM-DONO-01) vai no MESMO
        # pedido, com o mesmo contrato: omitido não mexe. A faixa é a dele.
        for campo, chave_ipc, teto in (
            ("motor_forte_pct", "forte_pct", MOTOR_PCT_MAX),
            ("motor_fraco_pct", "fraco_pct", MOTOR_PCT_MAX),
            ("haptica_pct", "haptica_pct", HAPTICA_PCT_MAX),
        ):
            if chave_ipc not in params:
                continue
            valor = params.get(chave_ipc)
            if not isinstance(valor, int) or isinstance(valor, bool):
                raise ValueError(
                    f"rumble.motores.set: '{chave_ipc}' precisa ser inteiro 0-{teto}"
                )
            pedidos[campo] = valor
        if not pedidos:
            raise ValueError(
                "rumble.motores.set exige ao menos um de 'forte_pct', "
                "'fraco_pct' ou 'haptica_pct' — campo omitido NÃO mexe naquela barra"
            )
        uniq = params.get("uniq")
        if uniq is not None and not isinstance(uniq, str):
            raise ValueError("rumble.motores.set: 'uniq' precisa ser string ou omitido")
        # A BORDA DECIDE A FAIXA. Validar aqui, antes de tocar em disco, para
        # que o 101 morra com a frase do esquema em vez de meio perfil gravado.
        ControllerRumbleOverride.model_validate(pedidos)

        alvo = uniq or self._uniq_do_primario()
        if not alvo:
            return {
                "status": "sem_controle",
                "uniq": None,
                "motivo": (
                    "não há controle na mesa para guardar a barra de motor — a "
                    "barra é POR PEÇA, e cair no primeiro da lista é o que "
                    "faria a mesa cheia escrever sempre no mesmo"
                ),
            }
        chave = self._chave_de_peca_que_grava(alvo)
        if not chave:
            return {
                "status": "sem_endereco",
                "uniq": alvo,
                "motivo": (
                    f"{alvo!r} não é um endereço de rádio de uma peça de "
                    "plástico — sem MAC não há como mirar uma peça, e gravar "
                    "sob uma chave que o motor nunca casa faria a escolha "
                    "sumir calada"
                ),
            }
        # AS DUAS PERNAS — ver `_perfil_que_grava`. O store calado com um perfil
        # valendo no disco é o estado da máquina dela, e aqui ele custava a
        # barra de motor que ela acabou de arrastar.
        #
        # ONDE GRAVA (O-QUE-E-DO-COMPUTADOR-NAO-MUDA-COM-O-JOGO-01): a barra é
        # do cartão «Vibração», que é do computador. Vai ao perfil só quando
        # ele já sobrepõe a vibração deste controle; senão, ao `maquina.json`.
        # Sem perfil ativo, também ao computador: já não é «não grava».
        nome = self._perfil_que_grava() or ""
        visto: dict[str, Any] = {}

        def _com_as_barras(perfil: Any) -> Any:
            atuais = dict(perfil.controllers or {})
            original = chave_no_perfil(perfil, chave)
            dele = atuais.get(original) or ControllerOverrides()
            antes = dele.rumble
            # `model_fields_set` e não os valores: é ele que separa "escreveu
            # 100" de "não escreveu", e é ele que o `exclude_unset` do save lê.
            campos = dict(antes.model_dump(exclude_unset=True)) if antes is not None else {}
            for campo, valor in pedidos.items():
                padrao = HAPTICA_PCT_PADRAO if campo == "haptica_pct" else MOTOR_PCT_PADRAO
                if valor == padrao:
                    campos.pop(campo, None)  # o padrão = sem opinião: a chave sai
                else:
                    campos[campo] = valor
            novo = ControllerRumbleOverride.model_validate(campos) if campos else None
            visto["novo"] = novo
            antes_campos = (
                dict(antes.model_dump(exclude_unset=True)) if antes is not None else None
            )
            if antes_campos == (dict(campos) if campos else None):
                return None
            visto["gravado"] = True
            atuais[original] = dele.model_copy(update={"rumble": novo})
            return perfil.model_copy(update={"controllers": atuais})

        onde, _ = gravar_pelo_gesto("vibracao", nome, _com_as_barras, uniq=chave,
                                    origem="rumble.motores.set")
        efetivos = self._pcts_efetivos(visto.get("novo"))
        haptica = pct_da_haptica(visto.get("novo"))
        if not visto.get("gravado"):
            logger.info("rumble_motores_sem_mudanca", uniq=chave, perfil=nome, onde=onde)
            return {
                "status": "ok",
                "uniq": alvo,
                "perfil": nome or None,
                "onde": onde,
                "gravado": False,
                "forte_pct": efetivos[0],
                "fraco_pct": efetivos[1],
                "haptica_pct": haptica,
            }
        # A LINHA QUE FAZ A BARRA VALER AGORA. Sem ela o mapa memoizado do
        # `gamepad._motores_do_perfil_ativo` continua sendo o de antes, e a
        # barra nova só entraria na próxima troca de perfil — a tela diria
        # "aplicado" sobre um motor que não mudou, que é a família de defeito
        # mais cara desta casa. O import é tardio pela razão medida em 14/08
        # (ver `_handle_rumble_stop`): puxar um módulo de `daemon.subsystems`
        # executa o `__init__` que importa TODOS eles, e o `state_full` já paga
        # essa conta — aqui ela é rara, uma vez por gesto dela.
        if self.daemon is not None:
            from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                esquecer_motores_do_perfil,
            )

            esquecer_motores_do_perfil(self.daemon)
        # O dono do ganho relê no MESMO ato: a ponte do rádio o pergunta a cada
        # bloco, e a placa do cabo o recebe na próxima volta do som.
        GANHO.ler_do_daemon(self.daemon, forcar=True)
        logger.info(
            "rumble_motores_gravados",
            uniq=chave,
            perfil=nome,
            onde=onde,
            forte_pct=efetivos[0],
            fraco_pct=efetivos[1],
            haptica_pct=haptica,
        )
        return {
            "status": "ok",
            "uniq": alvo,
            "perfil": nome or None,
            "onde": onde,
            "gravado": True,
            "forte_pct": efetivos[0],
            "fraco_pct": efetivos[1],
            "haptica_pct": haptica,
        }

    async def _handle_sensor_set(self, params: dict[str, Any]) -> dict[str, Any]:
        """`sensor.set` — desliga giroscópio e acelerômetro DE VERDADE.

        Params: ``{uniq?: str, giroscopio?: bool, acelerometro?: bool}``.
        `uniq` omitido = o primário; campo omitido = **não mexe naquele
        sensor**. Decisão dela, 04/09/2026, depois de eu recomendar virar
        leitura:

            *"ele tem que funcionar de verdade. ambos independente do modo e
            da mascara."* <!-- noqa-acento: citação literal dela -->

        O ATO INTEIRO SÃO TRÊS ESCRITAS, e a ordem é o contrato:

        1. **o registro vivo** (`core/virtual_motion.REGISTRO`) — é ele que o
           caminho do report consulta a ~250 Hz, e é o que faz a escolha valer
           AGORA. Primeiro porque é o único que o jogo sente;
        2. **o perfil** (`ControllerOverrides.sensores`) — é o que faz a
           escolha sobreviver ao replug e à troca de perfil;
        3. **o `EVIOCGRAB`** no nó "Motion Sensors", pelo `SensorHub` — o
           braço que alcança quem lê evdev direto.

        A RESPOSTA DIZ QUAL METADE PEGOU, e essa é a entrega tanto quanto o
        interruptor. A medição de 04/09/2026 (SDL 2.30 headless, um DualSense
        no cabo), corrigida pela SENSORES-NO-JOGO-02 (13/09/2026, §1), diz:

        * o zero em Modo Virtual era da libSDL2 2.30.0 do sistema; nas bibliotecas
          dos runtimes da Steam o vpad expõe os dois sensores, e o SDL pareia o nó
          «Motion Sensors» pelo `uniq` — e os bytes do vpad são os deste daemon;
        * em **Nativo** o giro chega ao SDL pelo **`hidraw`** do FÍSICO — e ali o
          daemon não está no caminho, porque o kernel entrega o report direto.

        Logo, em Nativo o alcance é PARCIAL, e a resposta o diz com todas as
        letras em vez de responder "aplicado" sobre um giro que continua
        chegando — que é exatamente o verde falso que esta sprint existe para
        não cometer.
        """
        from hefesto_dualsense4unix.core.virtual_motion import REGISTRO
        from hefesto_dualsense4unix.profiles.schema import (
            ControllerOverrides,
            ControllerSensoresOverride,
        )

        pedidos: dict[str, bool] = {}
        for campo in ("giroscopio", "acelerometro"):
            if campo not in params:
                continue
            valor = params.get(campo)
            if not isinstance(valor, bool):
                raise ValueError(
                    f"sensor.set: '{campo}' precisa ser boolean — true liga o "
                    "sensor para o jogo, false o desliga"
                )
            pedidos[campo] = valor
        if not pedidos:
            raise ValueError(
                "sensor.set exige ao menos um de 'giroscopio' ou "
                "'acelerometro' — campo omitido NÃO mexe naquele sensor"
            )
        uniq = params.get("uniq")
        if uniq is not None and not isinstance(uniq, str):
            raise ValueError("sensor.set: 'uniq' precisa ser string ou omitido")

        alvo = uniq or self._uniq_do_primario()
        if not alvo:
            return {
                "status": "sem_controle",
                "uniq": None,
                "motivo": (
                    "não há controle na mesa para desligar sensor — o "
                    "interruptor é POR PEÇA, e cair no primeiro da lista é o "
                    "que faria a mesa cheia desligar sempre o mesmo giro"
                ),
            }
        chave = self._chave_de_peca_que_grava(alvo)
        if not chave:
            return {
                "status": "sem_endereco",
                "uniq": alvo,
                "motivo": (
                    f"{alvo!r} não é um endereço de rádio de uma peça de "
                    "plástico — sem MAC não há como mirar um sensor, e "
                    "desligar sob uma chave que o report nunca casa faria a "
                    "escolha sumir calada"
                ),
            }

        # (1) O REGISTRO VIVO, e ele vem primeiro: é o único que o jogo sente.
        estado = REGISTRO.definir(
            chave,
            giroscopio=pedidos.get("giroscopio"),
            acelerometro=pedidos.get("acelerometro"),
        )

        # (2) O GUARDADO. Os sensores são do cartão «Sensores», que é do
        # computador (O-QUE-E-DO-COMPUTADOR-NAO-MUDA-COM-O-JOGO-01): vão ao
        # perfil só quando ele já sobrepõe os sensores deste controle; senão,
        # ao `maquina.json`. Sem perfil ativo, também ao computador: o
        # interruptor sobrevive ao replug do mesmo jeito.
        from hefesto_dualsense4unix.profiles.o_padrao_do_computador import (
            chave_no_perfil,
            gravar_pelo_gesto,
        )

        nome = self._perfil_que_grava() or ""  # as duas pernas — `_perfil_que_grava`
        visto: dict[str, Any] = {}

        def _com_os_sensores(perfil: Any) -> Any:
            atuais = dict(perfil.controllers or {})
            original = chave_no_perfil(perfil, chave)
            dele = atuais.get(original) or ControllerOverrides()
            antes = dele.sensores
            campos = dict(antes.model_dump(exclude_unset=True)) if antes else {}
            for campo, valor in pedidos.items():
                if valor:
                    campos.pop(campo, None)  # ligado = sem opinião: a chave sai
                else:
                    campos[campo] = False
            novo = ControllerSensoresOverride.model_validate(campos) if campos else None
            antes_campos = dict(antes.model_dump(exclude_unset=True)) if antes else None
            # NADA MUDOU = NÃO REGRAVA. Uma gravação troca a data do arquivo e
            # faz o daemon reaplicar; no meio de uma partida isso não é de
            # graça. Mesma decisão de `rumble.motores.set`.
            if antes_campos == (dict(campos) if campos else None):
                return None
            visto["gravado"] = True
            atuais[original] = dele.model_copy(update={"sensores": novo})
            return perfil.model_copy(update={"controllers": atuais})

        onde, _ = gravar_pelo_gesto("sensores", nome, _com_os_sensores, uniq=chave,
                                    origem="sensor.set")
        gravado = bool(visto.get("gravado"))

        # (3) O BRAÇO EVDEV. O hub reconcilia sozinho a cada volta de 1 s, mas
        # esperar essa volta faria a resposta descrever um grab que ainda não
        # existe — e a resposta é o instrumento de quem vai medir.
        hub = self._garantir_sensor_hub()
        with contextlib.suppress(Exception):
            hub.reconciliar()
        grab = self._grab_do_movimento(hub, chave)

        nativo = bool(
            self.daemon is not None and getattr(self.daemon, "is_native_mode", bool)()
        )
        alcance = {
            # O que o jogo recebe do VPAD: os bytes são nossos, então aqui o
            # desligamento é completo — e não existe em Nativo, onde não há vpad.
            "report": "nao_se_aplica" if nativo else "aplicado",
            # O que quem lê o nó evdev recebe.
            "evdev": grab,
        }
        ressalva: str | None = None
        if nativo and not estado.tudo_ligado:
            ressalva = (
                "Modo Nativo: o jogo lê o movimento pelo hidraw do controle "
                "FÍSICO, e nesse caminho o daemon não escreve byte nenhum — o "
                "kernel entrega o report direto. O sensor fica escondido de "
                "quem lê o nó evdev, e continua chegando a quem lê pelo hidraw "
                "(o SDL lê por ali). Para desligar de verdade, o Modo Virtual."
            )
        elif not estado.tudo_ligado and grab not in ("held", "pending"):
            ressalva = (
                f"o nó de movimento não ficou exclusivo (grab={grab}): o jogo "
                "não recebe mais o sensor pelo vpad, mas quem ler o nó evdev "
                "do controle físico ainda o vê"
            )

        logger.info(
            "sensor_set",
            uniq=chave,
            perfil=nome,
            onde=onde,
            gravado=gravado,
            giroscopio=estado.giroscopio,
            acelerometro=estado.acelerometro,
            grab=grab,
            nativo=nativo,
        )
        return {
            "status": "ok",
            "uniq": alvo,
            "perfil": nome or None,
            "onde": onde,
            "gravado": gravado,
            "giroscopio": estado.giroscopio,
            "acelerometro": estado.acelerometro,
            "alcance": alcance,
            "ressalva": ressalva,
        }

    @staticmethod
    def _pcts_efetivos(rumble: Any) -> tuple[int, int]:
        """`(forte_pct, fraco_pct)` que passam a valer — 100 quando sem opinião.

        A CONTA É DO ESQUEMA (`schema.pcts_dos_motores`), e não deste arquivo:
        é ele que define o que "campo não escrito" vale, e uma segunda grafia do
        default divergiria no primeiro dia em que ele mudasse.
        """
        from hefesto_dualsense4unix.profiles.schema import pcts_dos_motores

        return pcts_dos_motores(rumble)

    def _mark_rumble_policy_manual(self) -> None:
        """Propaga o gesto manual de política de rumble ao daemon.

        FEAT-RUMBLE-POLICY-PROFILE-01: delega a `Daemon.mark_rumble_policy_manual`
        (carimbo de `_emu_manual_ts` + limpeza da origem "perfil") via getattr —
        daemons dublados em teste (MagicMock/enxutos) não têm o método e o
        handler segue funcionando.
        """
        mark_manual = getattr(self.daemon, "mark_rumble_policy_manual", None)
        if callable(mark_manual):
            mark_manual()

    # --- daemon / mouse / plugins ----------------------------------------

    async def _handle_daemon_reload(self, params: dict[str, Any]) -> dict[str, Any]:
        """Aplica overrides parciais de config em runtime (REFACTOR-DAEMON-RELOAD-01).

        Params:
            config_overrides: dict com subset de campos de DaemonConfig.
                              Chaves inexistentes em DaemonConfig sao rejeitadas.

        Retorna:
            {status: "ok", config: <novo DaemonConfig como dict>}

        Erros:
            ValueError se daemon não disponível, ou se override contém chave
            desconhecida em DaemonConfig.
        """
        if self.daemon is None:
            raise ValueError("daemon não disponível para reload")

        from hefesto_dualsense4unix.daemon.lifecycle import DaemonConfig

        overrides = params.get("config_overrides", {})
        if not isinstance(overrides, dict):
            raise ValueError("daemon.reload: 'config_overrides' deve ser objeto")

        # Validação antecipada: rejeita chaves que não existem em DaemonConfig.
        known_fields = set(DaemonConfig.__dataclass_fields__)
        unknown = set(overrides) - known_fields
        if unknown:
            raise ValueError(
                f"daemon.reload: campos desconhecidos em config_overrides: {sorted(unknown)}"
            )

        new_cfg = replace(self.daemon.config, **overrides)
        self.daemon.reload_config(new_cfg)
        # DEDUP-04: gatilho "mudança de config" da materialização das envs de
        # launch (o override pode ter trocado máscara/emulação sem passar
        # pelos hooks de start/stop).
        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.daemon.launch_env import (
                materialize_launch_env,
            )

            materialize_launch_env(self.daemon)
        return {"status": "ok", "config": _config_que_viaja(new_cfg)}

    async def _handle_launch_env_refresh(
        self, _params: dict[str, Any]
    ) -> dict[str, Any]:
        """Rematerializa as envs de launch do wrapper (DEDUP-04) sob demanda.

        Gatilho que os hooks de transição NÃO cobrem (achado MED da revisão
        adversarial da Fase 2): criar/editar/apagar perfil pela GUI grava
        DIRETO no disco (processo da GUI) e o daemon nunca fica sabendo — o
        `steam_app_<appid>.env` de antecipação ficaria ausente/rançoso
        exatamente na PRIMEIRA sessão do jogo novo (perfil nativo recém-criado
        + launch em seguida = IGNORE congelado + autoswitch derrubando a
        emulação = zero controles). A GUI chama este método best-effort após
        save/delete/import de perfil; daemon dublado sem materialização
        responde `failed` em vez de estourar.
        """
        if self.daemon is None:
            return {"status": "failed"}
        from hefesto_dualsense4unix.daemon.launch_env import materialize_launch_env

        materialize_launch_env(self.daemon)
        return {"status": "ok"}

    async def _handle_speaker_set(self, params: dict[str, Any]) -> dict[str, Any]:
        """`speaker.set` — volume/mudo/devolução do alto-falante (D4 + SOM-02).

        Params: ``{volume?: 0-255, muted?: bool, rota?: 0-3,
        fonte?: "mix"|"sfx", release?: bool, uniq?: str}``.
        `uniq` escolhe o controle (MAC normalizado); omitido = o primário —
        **menos para a `fonte`**, que é por controle e recusa o pedido sem
        endereço.

        AS DUAS CAMADAS, E ELAS NÃO SE CONFUNDEM: a ``rota`` é o byte do
        firmware (por onde o PLÁSTICO toca o que saiu do nó) e a ``fonte`` é o
        PipeWire (o que ENTRA no nó). Um pedido só de ``fonte`` não toma a
        posse do volume e não manda byte nenhum ao aparelho; a resposta traz
        ``fonte`` com o que ficou valendo, e a chave não aparece quando
        ninguém a executou.

        Escrever é o ÚNICO jeito de o volume ser conhecido: o controle não tem
        caminho de leitura para esse registrador. A primeira chamada faz o
        hefesto assumir a posse dos bytes de volume do report de saída — antes
        dela o firmware é o dono e o daemon não toca no bloco (AUDIO-OWNER-01).
        Por isso `daemon.state_full` só passa a trazer a chave `speaker` DEPOIS
        de um `speaker.set`: até lá, publicar um número seria inventá-lo.

        `release: true` (SOM-02/E3) DEVOLVE a posse: os quatro bytes voltam a
        "sem dono", os bits de áudio do flag0 saem zerados e a chave `speaker`
        some do estado. O que ele devolve é o CONTROLE, não o valor — o firmware
        conserva o último número que mandamos, porque ninguém pode ler qual era
        o de antes.

        POR QUE `release` É CHAVE PRÓPRIA, e não `muted: null` como no `mic.set`:
        aqui `muted` é OPCIONAL e a ausência já significa "não mexer"; lá a
        chave é obrigatória e a ausência é erro. Reaproveitar o `null` daria
        DUAS leituras para o mesmo payload — o `{}` seria ao mesmo tempo "não
        mexer no mudo" e "devolver a posse".

        PRECEDÊNCIA (decidida na SOM-02, entrega 3): `release` junto de
        `volume`/`muted` é ERRO DE VALIDAÇÃO, não uma ordem com vencedor. A
        mistura não tem significado honesto — "pare de mandar E mande isto" —, e
        escolher um vencedor em silêncio esconderia um chamador confuso. São
        dois pedidos, e quem quer os dois manda dois.
        """
        volume = params.get("volume")
        muted = params.get("muted")
        release = params.get("release")
        uniq = params.get("uniq")
        rota = params.get("rota")
        fonte = params.get("fonte")
        if rota is not None:
            # SOM-ROTA-01/E3 — o caso do Zelda em um byte: `rota=2` manda o
            # canal esquerdo para o fone/TV e o DIREITO para o alto-falante do
            # controle. Ela descreveu assim: *"o speaker do controle faz os
            # barulhos da espada do Link enquanto na tela tem o som normal do
            # jogo"*.
            #
            # A faixa é 0-3 e o erro é de VALIDAÇÃO, não clamp: os quatro
            # valores significam coisas diferentes, e escolher um vizinho em
            # silêncio mandaria o áudio para outro lugar que não o pedido.
            if not isinstance(rota, int) or isinstance(rota, bool):
                raise ValueError("speaker.set: 'rota' precisa ser int 0-3")
            if not 0 <= rota <= 3:
                raise ValueError(
                    "speaker.set: 'rota' fora de 0-3 (0=estéreo no fone, "
                    "1=mono no fone, 2=L no fone e R no alto-falante, "
                    "3=só no alto-falante)"
                )
        if volume is not None:
            if not isinstance(volume, int) or isinstance(volume, bool):
                raise ValueError("speaker.set: 'volume' precisa ser int 0-255")
            if not 0 <= volume <= 255:
                raise ValueError("speaker.set: 'volume' fora de 0-255")
        if muted is not None and not isinstance(muted, bool):
            raise ValueError("speaker.set: 'muted' precisa ser boolean ou omitido")
        if release is not None and not isinstance(release, bool):
            raise ValueError("speaker.set: 'release' precisa ser boolean ou omitido")
        if uniq is not None and not isinstance(uniq, str):
            raise ValueError("speaker.set: 'uniq' precisa ser string ou omitido")
        if fonte is not None:
            # A `fonte` É A CAMADA 1, E ELA FALTAVA AQUI — 20/09/2026,
            # `O-BOTAO-ENTREGA-O-QUE-PROMETE-01`. A `rota` logo acima escolhe
            # por onde o PLÁSTICO toca o que saiu do nó; a `fonte` escolhe o
            # que ENTRA nele. São camadas diferentes de propósito
            # (`profiles/schema.SpeakerOverrides.fonte` escreve a separação por
            # extenso), e a tela só tinha como pedir a segunda.
            #
            # O QUE ISSO CUSTAVA: a escolha dela ia ao perfil e o daemon só a
            # lia do perfil ATIVO. Sem perfil ativo, ou antes do "Salvar", o
            # nó ficava no padrão e o clique dela não movia uma nota de som.
            # Medido em 20/09 às 04:30, com ela de ouvido: *"so saiu na tv."*
            #
            # TIPO FECHADO, como a `rota`: os dois nomes têm UM dono
            # (`integrations.alto_falante_bt.FONTE_MIX`/`FONTE_SFX`) e um valor
            # que `rota_do_no` não saiba tratar não chega ao nó. A lista sai do
            # dono em vez de ser digitada aqui — digitá-la é como as duas
            # divergem no dia em que nascer um terceiro modo.
            from hefesto_dualsense4unix.integrations.alto_falante_bt import (
                FONTE_MIX,
                FONTE_SFX,
            )

            if not isinstance(fonte, str) or fonte not in (FONTE_MIX, FONTE_SFX):
                raise ValueError(
                    f"speaker.set: 'fonte' precisa ser {FONTE_SFX!r} (só o que "
                    f"o jogo mandar para este controle) ou {FONTE_MIX!r} (todo "
                    f"o som da máquina cai nele também)"
                )
        if release and (
            volume is not None
            or muted is not None
            or rota is not None
            or fonte is not None
        ):
            raise ValueError(
                "speaker.set: 'release' não combina com 'volume'/'muted' — "
                "devolver a posse e mandar um valor na mesma chamada não tem "
                "significado honesto; mande dois pedidos"
            )

        if release:
            return await self._speaker_release(uniq)

        # A `fonte` VAI PRIMEIRO, e ela NÃO passa pelo backend: quem a executa é
        # o subsystem do som, que é o dono do nó daquele controle. Ela vem antes
        # do bloco de volume para que uma recusa de posse não deixe a escolha da
        # camada 1 pelo caminho — as duas são pedidos independentes no mesmo
        # payload, como a `rota` e o `volume` já eram.
        fonte_feita: str | None = None
        if fonte is not None:
            fonte_feita = self._speaker_fonte(uniq, str(fonte))

        # UM PEDIDO SÓ DE `fonte` PARA AQUI. Chamar `set_speaker_volume` sem
        # volume e sem mudo TOMA A POSSE e manda ZERO — a armadilha 1 da SOM-02,
        # medida. Assumir a posse do alto-falante porque ela escolheu por onde o
        # som entra no nó seria calar o controle no clique.
        if volume is None and muted is None and rota is None:
            corpo: dict[str, Any] = {
                "status": "ok" if fonte_feita else "sem_controle",
                "speaker": self._speaker_estado(uniq),
            }
            if fonte_feita:
                corpo["fonte"] = fonte_feita
            return corpo

        # O suporte do backend vem ANTES da guarda abaixo: num backend que nem
        # tem o método, "sem suporte" é a resposta verdadeira e "sem volume
        # conhecido" seria uma consequência dela vestida de causa.
        setter = getattr(self.controller, "set_speaker_volume", None)
        if not callable(setter):
            raise ValueError("backend sem suporte a volume de alto-falante")

        # SOM-02 (armadilha 2, medida): mudo como PRIMEIRA escrita tranca o
        # alto-falante em zero e o próprio mudo não o solta — o `muted=False`
        # restauraria uma preferência que vale 0. Sem volume conhecido, o pedido
        # é recusado com o caminho dito por extenso, em vez de virar um
        # `{'volume': 0, 'muted': True}` do qual não se sai. O backend recusa de
        # novo, na raiz (`set_speaker_volume`); aqui a recusa vira MENSAGEM, que
        # é o que o `status` sozinho não conseguiria dizer sem mentir
        # "sem_controle" para um controle que está conectado.
        sem_volume_conhecido = self._speaker_estado(uniq) is None
        if muted is not None and volume is None and sem_volume_conhecido:
            raise ValueError(
                "speaker.set: 'muted' sem volume conhecido — mande um 'volume' "
                "antes (mudo como primeira escrita tranca o alto-falante em "
                "zero e o próprio mudo não o solta)"
            )
        # A `rota` só é repassada QUANDO VEIO, e o kwarg nem aparece na
        # chamada sem ela. Duas razões, e a segunda é de contrato:
        #
        # 1. o backend trata `None` como "não tome a posse do common[7]", e é
        #    assim que o caminho do microfone (que mora no mesmo byte)
        #    continua intocado por omissão;
        # 2. o backend é TROCÁVEL (ADR-001), e um parâmetro novo não pode
        #    virar exigência retroativa para quem implementa a interface. Só
        #    quem pede a rota precisa de um backend que a conheça — e aí o
        #    `TypeError` é a resposta certa, não um silêncio.
        extras: dict[str, Any] = {} if rota is None else {"rota": rota}
        ok = bool(setter(volume, muted=muted, uniq=uniq, **extras))
        corpo = {
            "status": "ok" if ok else "sem_controle",
            "speaker": self._speaker_estado(uniq),
        }
        if fonte_feita:
            corpo["fonte"] = fonte_feita
        return corpo

    def _speaker_fonte(self, uniq: str | None, fonte: str) -> str | None:
        """Entrega a `fonte` ao dono do nó, e devolve a que ficou valendo.

        `None` = ninguém executou: daemon sem o subsystem do som de pé (é o
        caso do `FakeController` e do daemon antigo), ou um valor que o dono
        recusou. Ausência é resposta, e é a mesma disciplina de todo o bloco de
        áudio deste arquivo — `getattr` defensivo, nunca `hasattr` seguido de
        chamada.

        SEM `uniq` NÃO HÁ NÓ. A `fonte` é por controle desde a
        SFX-POR-CONTROLE-01: aplicá-la ao primário porque o pedido veio sem
        endereço poria o som da máquina no ouvido do jogador errado, que é a
        família de defeito do `_handle_for(None)` (18/09/2026).
        """
        sub = getattr(self.daemon, "_alto_falante_subsystem", None)
        escolher = getattr(sub, "escolher_a_fonte", None)
        # O `valendo` sai do MESMO `getattr` defensivo do `escolher`, e não de
        # `sub.fonte_escolhida`: o subsystem é `Any | None` para o mypy, e ler o
        # atributo direto é a chamada em `None` que a guarda logo abaixo existe
        # para impedir. Duas leituras com disciplinas diferentes no mesmo bloco
        # é como um `None` atravessa a guarda do irmão.
        valendo = getattr(sub, "fonte_escolhida", None)
        if not uniq or not callable(escolher) or not callable(valendo):
            return None
        try:
            if not escolher(uniq, fonte):
                return None
            return str(valendo(uniq))
        except Exception:  # pragma: no cover - defensivo
            logger.debug("som_fonte_nao_escolhida", uniq=uniq, exc_info=True)
            return None

    async def _speaker_release(self, uniq: str | None) -> dict[str, Any]:
        """Devolve a posse dos bytes de volume (SOM-02/E3) e relê o estado.

        A releitura tem de sair `None`: `speaker_state_for` devolve None assim
        que o byte do alto-falante fica sem dono, e o `_merge_audio` só publica
        dicionário — é assim que a chave `speaker` SOME do `daemon.state_full` e
        a janela volta a dizer "não ajustado" no tique seguinte.
        """
        soltar = getattr(self.controller, "release_speaker_volume", None)
        if not callable(soltar):
            raise ValueError("backend sem suporte a devolução do alto-falante")
        ok = bool(soltar(uniq=uniq))
        return {
            "status": "ok" if ok else "sem_controle",
            "speaker": self._speaker_estado(uniq),
        }

    def _speaker_estado(self, uniq: str | None) -> dict[str, Any] | None:
        """Leitura tolerante do `speaker_state_for` (None = sem volume conhecido).

        `getattr` defensivo pelo mesmo motivo do resto do bloco de áudio:
        FakeController e daemon antigo não têm o método, e ausência é resposta.
        """
        leitor = getattr(self.controller, "speaker_state_for", None)
        if not callable(leitor):
            return None
        estado: Any = None
        with contextlib.suppress(Exception):
            estado = leitor(uniq)
        return estado if isinstance(estado, dict) else None

    # A TRAVA DE `audio` SAIU — 14/09/2026,
    # `D-1409-A-TRAVA-MANUAL-SAI-O-PERFIL-APLICA-TUDO`. Aqui morava o método que
    # armava a categoria a cada `speaker.set` (volume, mudo e devolução da
    # posse), para o perfil reaplicado não retomar a posse que ela soltara.
    # Nenhum caminho lê a trava desde a decisão dela; a razão por extenso está
    # em `profiles/manager.apply`.

    async def _handle_mic_set(self, params: dict[str, Any]) -> dict[str, Any]:
        """`mic.set` — mudo do microfone no FIRMWARE do controle (MIC-USB-01).

        Params: ``{muted: bool|null, uniq?: str}``. `uniq` escolhe o controle
        (MAC normalizado, mesmo roteamento por-uniq de `led.set`/`rumble.set`);
        omitido = o primário.

        POR QUE ESTE MÉTODO EXISTE. Em 25/07 o microfone da mantenedora estava
        mudo por TRÊS camadas empilhadas, e a aba Status dizia a verdade o
        tempo todo. Curadas as duas primeiras (o `mute:true` persistido por
        rota no estado do WirePlumber e o perfil da placa preso no iec958 —
        que capta —, ambas agora no `doctor --fix`), sobrou a terceira: o firmware do
        controle. O backend já tinha `set_microphone_mute` desde o
        AUDIO-OWNER-01, mas ele NÃO estava exposto em lugar nenhum — entre os
        31 métodos do IPC havia `speaker.set` e não havia `mic.set`. O único
        jeito de desmutar era apertar o botão físico do controle.

        OS TRÊS ESTADOS, e por que `False` não é "não mexer":

          - ``muted: true``  — MUTA: passamos a mandar o bit `MIC_MUTE` ligado,
            com o `POWER_SAVE_CONTROL_ENABLE` asserido, em todo report;
          - ``muted: false`` — DESMUTA: mandamos o mesmo campo com o bit
            apagado. É uma ORDEM, e enquanto ela vigorar o botão físico não
            manda mais — nós somos os donos do registrador;
          - ``muted: null``  — DEVOLVE A POSSE ao `hid-playstation`, que é
            quem alterna o mudo na borda do botão físico. O bit de validação
            sai apagado do report e o firmware conserva o que tinha.

        Confundir o segundo com o terceiro foi exatamente o defeito dos dois
        escritores do byte de mute (commit `3d9bb7e`): o keepalive do upstream
        mandava `common[9]=0x00` — ou seja, "desmuta" — a 60 Hz por cima do
        kernel, e o botão do controle parecia não funcionar. Por isso a chave
        `muted` é OBRIGATÓRIA aqui: omiti-la levanta erro em vez de virar um
        `False` silencioso. Quem chama tem de dizer o que quer.

        A resposta traz o estado LIDO (`audio`, do byte que vem no report de
        INPUT) e a posse (`mic_mudo_desejado`). O `audio` pode estar um report
        atrás da escrita — ele é a leitura do que o firmware DECLARA, não o eco
        do que acabamos de mandar; a aba Status converge no tick seguinte.

        PONTO DE FIAÇÃO DA GUI (deliberadamente não fiado nesta sprint): o
        botão de microfone da aba Status deve chamar
        `app.ipc_bridge.mic_set(...)` de dentro de
        `app/actions/status_actions.py`, no mesmo lugar em que o medidor de
        `app/mic_monitor.py` já é montado, e reler `daemon.state_full` para
        pintar o selo — nunca guardar o valor mandado como se fosse leitura.
        """
        if "muted" not in params:
            raise ValueError(
                "mic.set: 'muted' é obrigatório — true muta, false desmuta, "
                "null devolve a posse ao kernel"
            )
        muted = params.get("muted")
        uniq = params.get("uniq")
        if muted is not None and not isinstance(muted, bool):
            raise ValueError("mic.set: 'muted' precisa ser boolean ou null")
        if uniq is not None and not isinstance(uniq, str):
            raise ValueError("mic.set: 'uniq' precisa ser string ou omitido")
        setter = getattr(self.controller, "set_microphone_mute", None)
        if not callable(setter):
            raise ValueError("backend sem suporte a mudo de microfone")
        ok = bool(setter(muted, uniq=uniq))
        estado: Any = None
        leitor = getattr(self.controller, "audio_status_for", None)
        if callable(leitor):
            with contextlib.suppress(Exception):
                estado = leitor(uniq)
        return {
            "status": "ok" if ok else "sem_controle",
            "audio": estado if isinstance(estado, dict) else None,
            "mic_mudo_desejado": muted,
        }

    async def _handle_mic_canal_set(self, params: dict[str, Any]) -> dict[str, Any]:
        """`mic.canal.set` — O ATO INTEIRO do microfone (MICROFONE-UM-ATO-01).

        Params: ``{ligado: bool, uniq?: str}``. `uniq` omitido = o primário.

        POR QUE ESTE MÉTODO EXISTE, e o conceito é DELA. Havia `mic.set` (o
        mudo do FIRMWARE) e havia a eleição do canal no PipeWire, e as duas
        eram gestos separados que se contradiziam. Eu levei isso a ela como
        *"duas camadas se contradizem"* e ofereci três arranjos que GUARDAVAM
        a contradição; ela recusou os três:

            *"tá errado o conceito da coisa. o botão é pra ligar o microfone e
            ele ser ouvido no canal específico dele."*

        Não são duas camadas com duas verdades — é UM ato, e ele só está feito
        quando as duas metades estão feitas. Quem o executa é
        `daemon/subsystems/hotkey.ligar_o_microfone`, **a mesma função** que a
        borda do botão do plástico chama: uma função, dois chamadores.

        **A CONTRADIÇÃO ERA MEDÍVEL, e foi medida em 04/09/2026 na bancada.**
        Um `mic.set {muted: false}` pela tela mudava o bit no firmware, o laço
        das bordas via a mudança e ELEGIA o canal por efeito colateral — o
        microfone padrão do sistema dela trocava sem que método nenhum tivesse
        dito isso, e a resposta do `mic.set` não trazia uma palavra a respeito.
        O acoplamento existia; o que não existia era o ato declarado.

        **NÃO CONSULTA O MODO**, que é a segunda regra dela:

            *"o botão fisico do mic se ligado no  # noqa-acento: citação dela
            microfone ele fica ligado tambem.  # noqa-acento: citação dela
            indepente se  # noqa-acento: citação dela
        nativo ou virtual"*.  # noqa-acento: citação literal dela

        O que muda com o Modo Nativo não é o caminho, é o que o aparelho
        aceita: lá o hidraw é do jogo e o daemon não escreve nada nele
        (FEAT-NATIVE-OUTPUT-MUTE-01). Medido no mesmo dia: `mic.set` respondeu
        ``{"status": "ok"}`` com o `mic_mudo` do aparelho PARADO. Por isso a
        resposta daqui separa `canal_feito` de `firmware_pedido`, e o
        `status` só é `"ok"` quando as duas metades aconteceram — responder
        "ok" sobre meio ato é o verde falso que esta casa passou 04/09 inteiro
        arrancando.
        """
        if "ligado" not in params:
            raise ValueError(
                "mic.canal.set: 'ligado' é obrigatório — true liga o microfone "
                "deste controle no canal dele, false o desliga"
            )
        ligado = params.get("ligado")
        if not isinstance(ligado, bool):
            raise ValueError("mic.canal.set: 'ligado' precisa ser boolean")
        uniq = params.get("uniq")
        if uniq is not None and not isinstance(uniq, str):
            raise ValueError("mic.canal.set: 'uniq' precisa ser string ou omitido")
        if self.daemon is None:
            raise RuntimeError("daemon indisponível")
        alvo = uniq or self._uniq_do_primario()
        if not alvo:
            return {
                "status": "sem_controle",
                "uniq": None,
                "ligado": ligado,
                "motivo": (
                    "não há controle na mesa para ligar o microfone — o ato "
                    "precisa de um endereço, e cair no primeiro da lista é o "
                    "que faria a mesa cheia eleger sempre o mesmo"
                ),
            }
        from hefesto_dualsense4unix.daemon.subsystems.hotkey import ligar_o_microfone

        ato = await ligar_o_microfone(self.daemon, alvo, ligado=ligado)
        return ato.como_corpo()

    def _uniq_do_alvo_de_saida(self) -> str | None:
        """O endereço do alvo de `controller.target.set`, ou `None` para TODOS.

        Dono único da pergunta *"ela apontou para alguém?"*, e ele existe
        separado de :meth:`_uniq_do_primario` porque os dois caminhos que o
        consultam querem quedas DIFERENTES quando a resposta é `None`:

        * os atos por controle (`sensor.set`, `mic.canal.set`,
          `rumble.motores.set`) caem no primário — a conveniência de quem tem
          um controle só;
        * o `mic.volume.set` cai na ROTA GLOBAL do servidor de som, que não é
          a mesma coisa: é a fonte padrão do sistema, e trocá-la pelo primário
          mudaria o gesto de quem tem um controle só (ver a docstring dele).

        Misturar os dois seria a cura larga demais — a que conserta a queixa e
        quebra o caso de um controle.
        """
        alvo = getattr(self.controller, "get_output_target_uniq", None)
        if not callable(alvo):
            return None
        with contextlib.suppress(Exception):
            escolhido = alvo()
            if isinstance(escolhido, str) and escolhido:
                return escolhido
        return None

    def _uniq_do_primario(self) -> str | None:
        """Em quem o ato cai quando ela não disse o endereço.

        **O ALVO DE SAÍDA ENTROU — 18/09/2026, UM-NUMERO-SO-01, e ele vem
        primeiro.** MEDIDO na mesa dela com os quatro DualSense: mandar
        `controller.target.set` e depois `sensor.set` devolvia o MESMO `uniq`
        as quatro vezes — o do primário. O seletor não alcançava este caminho,
        e a queixa dela foi exatamente essa: *"a mudança dos leds e afins não
        foram aplicadas pros demais controles do app (deveriam ser 4)"*.

        **Havia DUAS línguas de alvo dentro do mesmo daemon**, e a pessoa não
        tinha como saber qual botão falava qual:

        =============================================  ===================
        `led.set` · `rumble.set` · `trigger.*`         o alvo de saída
        `speaker.set`
        `sensor.set` · `mic.canal.set`                 **o primário, sempre**
        `rumble.motores.set`
        =============================================  ===================

        A ordem agora é uma só, e ela vai do mais explícito ao menos: o `uniq`
        do próprio pedido (resolvido pelo chamador), depois o alvo de saída
        DESTA sessão, e só então o primário — que continua sendo a conveniência
        de quem tem um controle só, que é como este método nasceu.

        Resolver aqui, e não dentro de cada ato, mantém cada ato com uma regra
        só — e é o que fez esta cura alcançar os três chamadores de uma vez.
        """
        escolhido = self._uniq_do_alvo_de_saida()
        if escolhido:
            return escolhido
        listar = getattr(self.controller, "describe_controllers", None)
        if not callable(listar):
            return None
        with contextlib.suppress(Exception):
            for entrada in listar() or []:
                if not isinstance(entrada, dict):
                    continue
                if not entrada.get("connected"):
                    continue
                endereco = entrada.get("uniq")
                if isinstance(endereco, str) and endereco:
                    return endereco
        return None

    async def _handle_mic_led_set(self, params: dict[str, Any]) -> dict[str, Any]:
        """`mic.led.set` — o LED do botão de mudo, e a DEVOLUÇÃO da posse dele.

        Params: ``{aceso: bool|null, uniq?: str}``, no molde exato do
        `mic.set`. `uniq` omitido = o primário.

        MIC-DA-MESA-ELEICAO-01 (01/09/2026) — POR QUE ESTE MÉTODO EXISTE.

        O `common[8]` (LED) e o `common[9]` (mudo) são campos SEPARADOS, com
        bits de autorização diferentes (`MIC_MUTE_LED_CONTROL_ENABLE` 0x01 e
        `POWER_SAVE_CONTROL_ENABLE` 0x02). Acender o LED **não muta nada** — é
        por isso que a inversão que ela pediu (*"aceso = o mic está
        funcionando"*) cabe sem escrever uma linha no byte do mudo, e por isso
        as três recusas medidas (BT-E-VPAD-01, MIC-BT-DONO-01,
        MIC-DOIS-DONOS-01) continuam inteiras: as três são sobre o `common[9]`.

        OS TRÊS ESTADOS, e `false` NÃO é `null`:

          - ``aceso: true``  — ACENDE, e a posse do byte passa a ser nossa;
          - ``aceso: false`` — APAGA. É uma ORDEM, e enquanto ela vigorar o
            kernel não manda mais na luz;
          - ``aceso: null``  — DEVOLVE A POSSE ao `hid-playstation`, que
            escreve `mute_button_led = ds->mic_muted` a cada borda do botão
            (`hid-playstation.c:1538-1540`). O bit `0x01` do flag1 sai apagado
            e `common[8]` viaja inerte. **Antes de soltar, a luz é REPINTADA
            com o mudo de fato** (LUZ-DO-MIC-01 §2): o kernel não repinta em
            regime, só na borda do botão, então largar o byte deixava a luz
            presa no último valor que escrevemos — *"ambos tão ligados. e
            ficaram."* Quem repinta é o backend
            (`core/backend_pydualsense.py`, `_repintar_antes_de_soltar`), e é
            de propósito que seja lá: assim os três caminhos da devolução (este
            IPC, o `mic led-release` da CLI e o desligamento do daemon) ganham
            a repintura por um só lugar, e este handler continua fazendo UMA
            chamada ao backend.

        Confundir o segundo com o terceiro é o defeito do commit `3d9bb7e`, no
        byte vizinho: "apaga" mandado a 60 Hz por cima do kernel. Por isso
        `aceso` é chave OBRIGATÓRIA — omiti-la levanta erro em vez de virar um
        `False` silencioso.

        Esta é a PORTA DE EMERGÊNCIA da inversão: sem ela, tomada a posse do
        LED numa sessão, a única forma de o kernel voltar a mandar na luz seria
        ela desligar o controle.
        """
        if "aceso" not in params:
            raise ValueError(
                "mic.led.set: 'aceso' é obrigatório — true acende, false apaga, "
                "null devolve a posse ao kernel"
            )
        aceso = params.get("aceso")
        uniq = params.get("uniq")
        # O NÍVEL entra por aqui (02/09/2026). Um `int` 0..255 é aceito além do
        # boolean porque a decisão dela pede DUAS informações na mesma luz —
        # aceso fraco = canal vivo, aceso forte = microfone padrão do sistema —
        # e `bool` não sabe carregar isso. Para `true`/`false`/`null` nada muda:
        # `bool` é subclasse de `int` e o caminho é o mesmo de antes.
        # QUANTOS níveis o aparelho de fato distingue ainda é medição em aberto
        # (`scripts/ensaios/nivel_do_led_do_mic.py`); esta porta só deixa de
        # esmagar o valor no caminho.
        if aceso is not None and not isinstance(aceso, int):
            raise ValueError(
                "mic.led.set: 'aceso' precisa ser boolean, int 0-255 ou null"
            )
        if isinstance(aceso, int) and not isinstance(aceso, bool) and not 0 <= aceso <= 255:
            raise ValueError("mic.led.set: 'aceso' como nível vai de 0 a 255")
        if uniq is not None and not isinstance(uniq, str):
            raise ValueError("mic.led.set: 'uniq' precisa ser string ou omitido")
        setter = getattr(self.controller, "set_microphone_led", None)
        if not callable(setter):
            raise ValueError("backend sem suporte a LED de microfone")
        ok = bool(setter(aceso, uniq=uniq))
        return {"status": "ok" if ok else "sem_controle", "aceso": aceso}

    async def _handle_mic_volume_set(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        """`mic.volume.set` — volume da CAPTURA no sistema (MIC-VOLUME-01).

        Params: ``{volume: int 0-100, uniq?: str}``.

        **Camada diferente do `mic.set`, e por isso um método diferente.** O
        `mic.set` mexe no MUDO do firmware (camada 3): é o único que apaga a luz
        vermelha do microfone, e enquanto vigorar o botão físico do controle
        deixa de valer. Este aqui mexe no ganho da FONTE no PipeWire (camada 1):
        não toca no firmware, não tira o botão físico, não apaga luz nenhuma.
        Somar os dois num método só faria a interface prometer uma coisa e
        entregar outra.

        **Por que ele é universal**, que era o pedido dela — *"independente de
        saber se tá via bt ou via cabo, o app deve ser inteligente pra saber
        qual caminho usar"*: o que existe nos dois transportes é uma fonte de
        captura no sistema, e quem a encontra é
        `integrations/audio_control.fonte_de_captura_do_controle` — no cabo, o
        source ALSA do controle; no rádio, o source publicado pela ponte de
        áudio. Quem chama não escolhe caminho.

        **FATO SUBSTITUÍDO EM 09/09/2026.** Esta docstring dizia que *"o
        DualSense não expõe registrador de ganho de microfone em transporte
        nenhum"*, e era com essa frase que ela justificava mexer SÓ na fonte do
        sistema. **O registrador existe**: é o `common[6]`, que o
        `hid-playstation` desta máquina NOMEIA (`mic_volume`, `0x0 - 0x40`), e
        a bancada dela mediu a captura mudando com ele no cabo — *"Deu certo.
        funciona"* (`docs/data/ensaios.csv`,
        `folha-mic-volume-o-byte-age-cabo-0909`). O que a frase tinha de certo
        continua de pé e é o que sustenta a UNIVERSALIDADE: a fonte no sistema é
        o degrau que vale nos dois transportes, e o byte do aparelho é medido só
        no cabo. Por isso os dois, e nesta ordem.

        **`sem_fonte` não é falha, é resposta.** Por Bluetooth, sem a ponte de
        pé, não existe fonte de captura nenhuma (medido em 16/08/2026: `pactl
        list cards` traz só as duas placas da máquina). A interface precisa
        dessa resposta para deixar o controle deslizante INSENSÍVEL com a dica
        explicando — um controle que aceita o gesto e não faz nada é a tela
        mentindo, e um controle cinza não promete nada.

        **O `uniq` ROTEIA desde 20/08/2026 (MIC-DA-MESA-CHEIA-01).** Até então
        esta docstring dizia que não, apoiada na premissa de que *"há uma fonte
        de captura por máquina para o controle, não uma por controle"* — e essa
        premissa a própria casa já havia derrubado: com dois DualSense no cabo há
        DUAS placas de som, cada uma pendurada no seu dispositivo USB, e foi
        exatamente por isso que `usb_pai_por_uniq` nasceu em 15/08. O medidor de
        cada card já casava certo; só este controle deslizante não casava, e o
        gesto ia para a primeira placa da lista — o microfone de outra pessoa.

        **E A QUEDA PARA A ROTA GLOBAL ACABOU — ONDA5-02-01, 06/09/2026.** Aqui
        estava escrito que *"quando o alvo não se resolve a rota global continua
        valendo, e o campo `por_uniq` diz qual das duas foi usada, para a tela
        não precisar adivinhar"*. **Ela adivinhava certo e o gesto continuava
        errado.** A palavra dela, sobre este caminho:

            *"Esse erro não deveria acontecer. Deveria ser só pro controle em
            questao. Parece um bug"* — 02-Q8

        Com endereço, agora não há rota global: se a fonte daquele controle não
        se resolve, a resposta é ``sem_fonte`` e ninguém escreve em placa
        nenhuma. **O `por_uniq` FICA na resposta** — ele deixa de poder disparar
        contra ESTE daemon e continua sendo a última trava contra um daemon
        INSTALADO mais velho que a janela, que é o caso que aconteceu de verdade
        em 04/09 com o `mic.canal.set`.

        A REGRA JÁ ESTAVA ESCRITA UM ARQUIVO AO LADO: `lifecycle.py`, na
        aplicação de perfil, recusa cair para a primeira da lista desde 03/09.
        Duas réguas sobre a mesma pergunta com dois vereditos é como esta casa
        fabrica divergência silenciosa — e a porta que ficara aberta era
        justamente a que ela CLICA.

        **SEM A MESA ISTO SERIA REGRESSÃO**, e é por isso que os dois passos são
        um só: a mesa de UM controle com `pactl list sources` ilegível resolvia
        pela rota global (certa por acaso) e passaria a responder ``sem_fonte``.
        A mesa entra por `recado_do_microfone.mesa_de_agora`, a única leitura de
        "tem card na tela", e com ela a regra 4 do `escolher_fonte` (um-para-um)
        responde o mesmo caso — certo por REGRA. `None` dali é "não perguntei", e
        mantém o comportamento de antes.

        Sem `uniq` (quem tem um controle só e não manda endereço) a rota global
        continua valendo, que é o que ela sempre foi: a conveniência de uma mesa
        de um.
        """
        if "volume" not in params:
            raise ValueError("mic.volume.set: 'volume' é obrigatório (0-100)")
        volume = params.get("volume")
        if isinstance(volume, bool) or not isinstance(volume, int):
            raise ValueError("mic.volume.set: 'volume' precisa ser inteiro")
        if not (0 <= volume <= 100):
            raise ValueError("mic.volume.set: 'volume' fora de 0-100")
        uniq = params.get("uniq")
        if uniq is not None and not isinstance(uniq, str):
            raise ValueError("mic.volume.set: 'uniq' precisa ser string ou omitido")
        # O ALVO DE SAÍDA, quando ela não mandou endereço — 18/09/2026. MEDIDO
        # na mesa dela: com os quatro ligados, este ato devolvia a MESMA fonte
        # as quatro vezes, porque sem `uniq` ele ia direto à rota global. O
        # seletor não alcançava daqui. **A queda sem alvo NÃO muda**: continua
        # sendo a rota global, que é o gesto de quem tem um controle só.
        if not uniq:
            uniq = self._uniq_do_alvo_de_saida()

        from hefesto_dualsense4unix.integrations.audio_control import (
            definir_volume_da_captura,
            fonte_de_captura_do_controle,
            fonte_de_captura_do_uniq,
            volume_da_captura,
        )

        # MIC-DA-MESA-CHEIA-01 (20/08/2026): o `uniq` deixou de ser decorativo.
        # Com dois DualSense no cabo há DUAS placas de som, e a rota global
        # devolve a PRIMEIRA — o microfone de outra pessoa.
        #
        # ONDA5-02-01 (06/09/2026): **e quando o alvo NÃO se resolve, ninguém
        # escreve.** O `if fonte is None: fonte = fonte_de_captura_do_controle()`
        # que estava aqui era a queda que ela chamou de bug — o consolo de um
        # endereço que não resolveu, entregue à primeira placa da lista.
        #
        # A MESA É O QUE IMPEDE QUE ISTO SEJA REGRESSÃO: sem ela, a mesa de um
        # controle com o `pactl` ilegível perderia a resposta que a rota global
        # dava por acaso; com ela, a regra 4 do `escolher_fonte` (um-para-um) a
        # dá por regra. `mesa_de_agora` é a ÚNICA leitura de "tem card na tela"
        # desta casa, e o `None` dela ("não perguntei", backend que não sabe
        # listar) mantém o comportamento de antes desta data.
        if uniq:
            fonte = fonte_de_captura_do_uniq(
                uniq, mesa=recado_do_microfone.mesa_de_agora(self.daemon))
            if not fonte:
                # `por_uniq: True` é a VERDADE aqui, e não um consolo: o pedido
                # foi tratado como endereçado do começo ao fim — nada foi
                # escrito na placa de ninguém. Devolver `False` faria a tela
                # confessar "mexi no microfone de outra pessoa" sobre um gesto
                # que não mexeu em microfone nenhum.
                return {"status": "sem_fonte", "fonte": None, "volume": None,
                        "por_uniq": True}
            por_uniq = True
        else:
            # A ROTA GLOBAL, INTEIRA, para quem não manda endereço. Ela nunca
            # foi o defeito; o defeito era ela ser o consolo de um endereço que
            # não resolveu.
            fonte = fonte_de_captura_do_controle()
            por_uniq = False
        if not fonte:
            return {"status": "sem_fonte", "fonte": None, "volume": None}
        ok = definir_volume_da_captura(volume, fonte=fonte)
        # O SEGUNDO DEGRAU DO MESMO CAMPO — MIC-VOLUME-02 (09/09/2026), decisão
        # dela (`D-0909-O-VOLUME-DO-MIC-LIGA-O-BYTE-DO-APARELHO`, *"3-c"*).
        # Acima está o ganho da FONTE no sistema; aqui, o `common[6]` do
        # aparelho, que a bancada dela mediu obedecendo no cabo — *"Deu certo.
        # funciona"* (`docs/data/ensaios.csv`,
        # `folha-mic-volume-o-byte-age-cabo-0909`). Um campo, dois degraus, para
        # o número da tela ser o que a pessoa ouve do outro lado.
        #
        # ELE VEM DEPOIS DA FONTE, E SÓ QUANDO A FONTE ACONTECEU: o `sem_fonte`
        # acima devolve ANTES de chegar aqui, de propósito. `sem_fonte` é o que
        # deixa o controle deslizante INSENSÍVEL na tela, e escrever o byte do
        # aparelho por baixo de um controle cinza seria a tela prometendo nada e
        # o aparelho mudando de ganho — o mesmo engano, do outro lado.
        aparelho = None
        escritor = getattr(self.controller, "set_microphone_volume", None)
        if callable(escritor):
            try:
                aparelho = bool(escritor(volume, uniq=uniq))
            except Exception as exc:  # pragma: no cover - defensivo
                aparelho = False
                logger.warning("mic_volume_aparelho_falhou", err=str(exc))
        return {
            "status": "ok" if ok else "erro",
            "fonte": fonte,
            "volume": volume_da_captura(fonte=fonte),
            # A tela precisa saber SE o alvo foi honrado. Sem este campo, um
            # gesto que caiu na rota global (mesa cheia, sysfs ilegível) parece
            # idêntico a um que acertou o controle escolhido — e é justamente a
            # diferença entre mexer no microfone dela e no de outra pessoa.
            "por_uniq": por_uniq,
            # O SEGUNDO DEGRAU, respondido — MIC-VOLUME-02. `True` = o
            # `common[6]` daquele controle recebeu o byte; `False` = não havia
            # handle para escrever; `None` = o backend não tem a porta (dublê,
            # ou daemon instalado mais velho que esta janela). **É DIAGNÓSTICO,
            # não recado de tela**: a tela não confessa dívida nossa (decisão
            # dela, 07/09) e um "só metade aplicou" no controle deslizante seria
            # exatamente isso. Quem precisa deste campo é o log e quem depura.
            "aparelho": aparelho,
        }

    async def _handle_mouse_emulation_set(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        """Liga/desliga emulação de mouse+teclado (FEAT-MOUSE-01).

        Params:
            enabled: bool (opcional — ausente ativa a rota speed-only)
            speed: int 1-12 (opcional)
            scroll_speed: int 1-5 (opcional)

        Sem ``enabled`` (BUG-MOUSE-GUI-SYNC-01 A4): atualiza SÓ as velocidades
        na config e no device vivo (se existir), sem start/stop e sem persistir
        o flag — os sliders da GUI não conseguem religar uma emulação desligada.

        BG-02 (25/08/2026) — **a recusa passa a ter motivo.** Quando a resposta
        é `failed`, ela leva também `bloqueio`, e é ele que
        `app/actions/mouse_actions.frase_da_recusa_do_mouse` traduz para a
        statusbar. Sem o campo, aquela função caía em `RECUSA_SEM_MOTIVO` — *"O
        Hefesto recusou o pedido e não disse por quê"* — e a tabela
        `BLOQUEIO_DO_MOUSE_EM_PORTUGUES`, commitada e pronta desde 25/08, não
        era alcançada por ninguém.

        O campo só viaja no `failed` de propósito: aqui `bloqueio` responde
        *"por que a resposta foi NÃO"*, e num `ok` não houve não. O `bloqueio`
        que descreve o ESTADO — ligado e mesmo assim calado, por modo jogo ou
        pelo Steam Input — é o do bloco `mouse_emulation` do `state_full`, que
        a aba lê no tique.
        """
        enabled = params.get("enabled")
        if enabled is not None and not isinstance(enabled, bool):
            raise ValueError("mouse.emulation.set: 'enabled' precisa ser boolean ou omitido")
        speed = params.get("speed")
        scroll_speed = params.get("scroll_speed")
        if speed is not None and not isinstance(speed, int):
            raise ValueError("mouse.emulation.set: 'speed' precisa ser int")
        if scroll_speed is not None and not isinstance(scroll_speed, int):
            raise ValueError("mouse.emulation.set: 'scroll_speed' precisa ser int")

        if self.daemon is None:
            raise ValueError("daemon não disponível para alterar emulação de mouse")

        if enabled is None:
            ok = self.daemon.set_mouse_speed(speed=speed, scroll_speed=scroll_speed)
            resposta: dict[str, Any] = {
                "status": "ok" if ok else "failed",
                "enabled": bool(
                    getattr(self.daemon.config, "mouse_emulation_enabled", False)
                ),
            }
            if not ok:
                resposta["bloqueio"] = self._bloqueio_do_mouse()
            return resposta

        ok = self.daemon.set_mouse_emulation(
            enabled=enabled,
            speed=speed,
            scroll_speed=scroll_speed,
            origin=origem_do_pedido(params),
        )
        resposta = {"status": "ok" if ok else "failed", "enabled": enabled and ok}
        if not ok:
            resposta["bloqueio"] = self._bloqueio_da_recusa_do_mouse(enabled)
        return resposta

    def _bloqueio_da_recusa_do_mouse(self, pedia_ligar: bool) -> str | None:
        """POR QUE o daemon disse não ao liga/desliga do mouse, lido depois do fato.

        Um dono para os dois métodos que ligam o mouse à mão:
        `mouse.emulation.set` e `desktop.status.set` (o «Status do Modo»,
        O-MOUSE-SEGUE-A-NAVEGACAO-01).
        """
        bloqueio = self._bloqueio_do_mouse()
        if pedia_ligar and bloqueio == "desligada":
            # LIGAR falhou: `start_mouse_emulation` só marca
            # `mouse_emulation_enabled` DEPOIS de o device subir, então a
            # leitura pós-fato responde "desligada" — que é devolver o
            # pedido dela como motivo do próprio pedido. O que falhou foi o
            # device (`UinputMouseDevice.start()`), e é ele que a frase tem
            # de nomear: sem permissão em `/dev/uinput` o texto certo manda
            # abrir a aba Sistema, e "desligada" mandaria ligar o que ela
            # acabou de tentar ligar.
            bloqueio = "sem_device"
        return bloqueio

    async def _handle_mouse_emulation_restore(
        self, _params: dict[str, Any]
    ) -> dict[str, Any]:
        """Restaura a emulação de mouse conforme a preferência persistida (HARM-06).

        Params: nenhum — quem sabe qual é a preferência é o daemon, que a
        gravou. É o passo que faz "Controlar o PC" LIGAR o mouse em vez de só
        desligar gamepad/nativo; entra na transição de modo
        (`app/actions/mode_transition.py`), nunca em um botão solto.

        Daemon dublado em teste (sem o método) responde `failed` em vez de
        estourar: o modo desktop continua valendo sem o mouse.
        """
        if self.daemon is None:
            raise ValueError("daemon não disponível para restaurar emulação de mouse")
        restore = getattr(self.daemon, "restore_mouse_preference", None)
        if not callable(restore):
            return {"status": "failed", "enabled": False}
        enabled = bool(restore())
        return {"status": "ok", "enabled": enabled}

    async def _handle_desktop_arranjo_apply(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        """Carrega no aparelho o que a aba Navegação gravou no perfil ATIVO.

        POINT-AND-CLICK-01 (17/09/2026). É o TERCEIRO passo da transição para o
        `MODE_DESKTOP`, no lugar do `mouse.emulation.restore` — que lia a flag
        de sessão da máquina e descartava as cinco coisas que a aba Navegação
        grava no perfil. Toda a política mora em
        `Daemon.aplicar_o_arranjo_do_desktop`, em cópia única; aqui não há
        regra nenhuma a repetir.

        Params:
            origin: "manual"|"profile" — a origem da ATIVAÇÃO, que é o que fura
                o lock de 30 s do gesto manual. **O silêncio é "profile"**
                (ORIGEM-QUE-MENTE-01): quem quer o gesto dela tem de DECLARAR,
                e é o que o plano da transição de modo faz.

        Resposta: ``{"status": "ok", "arranjo": {seção: estado}}`` — o relatório
        inteiro, e não um `bool`. A distinção entre *"não havia o que aplicar"*
        e *"não deu"* é o que o botão que responde calado não tem.

        A ENTRADA LIGA O MOUSE (O-MOUSE-SEGUE-A-NAVEGACAO-01, 29/09/2026,
        D-2909-A-NAVEGACAO-LIGA-O-MOUSE): o `forcar_mouse` do PS + R3 saiu, e
        as duas portas fazem o mesmo. Um cliente antigo que o mande não muda
        nada: a chave é ignorada.

        Daemon dublado em teste (sem o método) responde `failed` em vez de
        estourar: o modo desktop continua valendo sem o arranjo.
        """
        if self.daemon is None:
            raise ValueError("daemon não disponível para aplicar o arranjo do desktop")
        aplicar = getattr(self.daemon, "aplicar_o_arranjo_do_desktop", None)
        if not callable(aplicar):
            return {"status": "failed", "arranjo": {}}
        origem = origem_do_pedido(params)
        # O PEDIDO À MÃO GRAVA O MODO `desktop` NO PERFIL ATIVO
        # (O-MODO-SE-GRAVA-ONDE-ELE-MUDA-01): é o terceiro passo do chip
        # «Navegação», e a porta diz que é escolha dela.
        modo: dict[str, Any] = (
            {"grava_o_modo": _porta_que_grava(origem)} if origem == "manual" else {}
        )
        arranjo = aplicar(origin=origem, **modo)
        return {"status": "ok", "arranjo": dict(arranjo or {})}

    async def _handle_desktop_status_set(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        """O «Status do Modo» da aba Navegação: mouse e teclado, e o perfil.

        O-MOUSE-SEGUE-A-NAVEGACAO-01 (29/09/2026), commit 3. O interruptor
        chamava `mouse.emulation.set` e `keyboard.emulation.set` e gravava o
        perfil pela janela; agora chama este método uma vez, e o ato e a
        gravação moram em `Daemon.definir_o_status_da_navegacao`.

        Params:
            enabled: bool (obrigatório)
            origin: "manual"|"profile" — só o pedido que DIZ ``manual`` grava
                ``mouse.enabled`` e ``teclado_emulado`` no perfil ativo; o
                silêncio é reconciliação (ORIGEM-QUE-MENTE-01).

        Resposta: ``{"status", "enabled", "mouse_emulation",
        "keyboard_emulation", "perfil", "gravado"}``. Os dois blocos são os do
        `state_full`, cada um com o `status` do seu lado, para a janela seguir
        dizendo por que não deu: o do mouse leva o `bloqueio` DA RECUSA quando
        falhou (a leitura de `mouse.emulation.set`); o do teclado diz
        ``nao_tentado`` quando o mouse falhou antes dele.
        """
        enabled = params.get("enabled")
        if not isinstance(enabled, bool):
            raise ValueError("desktop.status.set exige 'enabled' boolean")
        if self.daemon is None:
            raise ValueError("daemon não disponível para o Status do Modo")
        definir = getattr(self.daemon, "definir_o_status_da_navegacao", None)
        if not callable(definir):
            raise ValueError("daemon sem suporte ao Status do Modo")
        origem = origem_do_pedido(params)
        desfecho = definir(enabled, origin=origem, grava=_porta_que_grava(origem))

        mouse_ok = bool(desfecho.get("mouse"))
        bloco_do_mouse = {
            **self._mouse_emulation_payload(),
            "status": "ok" if mouse_ok else "failed",
        }
        if not mouse_ok:
            bloco_do_mouse["bloqueio"] = self._bloqueio_da_recusa_do_mouse(enabled)
        teclado = desfecho.get("teclado")
        bloco_do_teclado = {
            **self._keyboard_emulation_payload(),
            "status": "nao_tentado" if teclado is None else ("ok" if teclado else "failed"),
        }
        ok = mouse_ok and bool(teclado)
        return {
            "status": "ok" if ok else "failed",
            "enabled": bool(enabled and ok),
            "mouse_emulation": bloco_do_mouse,
            "keyboard_emulation": bloco_do_teclado,
            "perfil": desfecho.get("perfil"),
            "gravado": bool(desfecho.get("gravado")),
        }

    async def _handle_keyboard_emulation_set(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        """Liga/desliga a emulação de TECLADO (EMULACAO-NO-JOGO-01).

        Params:
            enabled: bool (obrigatório)

        Molde do `mouse.emulation.set`, e a razão de existir é a queixa dela de
        29/07: ela desligou "o modo mouse teclado", o mouse obedeceu (tem flag em
        disco desde o FEAT-MOUSE-PERSIST-01) e o teclado seguiu emitindo Alt+Tab
        no R1 dentro da partida — não havia lugar nenhum onde desligá-lo.

        Resposta: `{"status": "ok"|"failed", "enabled": bool, "keyboard_emulation":
        {...}}` — o bloco é o MESMO de `daemon.status`/`daemon.state_full`
        (`_keyboard_emulation_payload`), para a janela não precisar de uma segunda
        chamada só para saber se o device subiu.

        Aviso que a interface tem de repassar: desligar tira também o teclado
        virtual do sistema em L3/R3 e as três regiões do touchpad.
        """
        enabled = params.get("enabled")
        if not isinstance(enabled, bool):
            raise ValueError("keyboard.emulation.set exige 'enabled' boolean")
        if self.daemon is None:
            raise ValueError("daemon não disponível para alterar o teclado emulado")
        setter = getattr(self.daemon, "set_keyboard_emulation", None)
        if not callable(setter):
            raise ValueError("daemon sem suporte a alternar o teclado emulado")
        ok = bool(setter(enabled))
        return {
            "status": "ok" if ok else "failed",
            "enabled": bool(enabled and ok),
            "keyboard_emulation": self._keyboard_emulation_payload(),
        }

    async def _handle_gamepad_mask_set(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        """A máscara de UM aparelho: `gamepad.mask.set {uniq, flavor}`.

        MASCARA-NA-TELA-01, 03/09/2026 — o pedido é dela: *"é uma máscara por
        controle. Mesmo caso do anterior."*

        ESTE ERA O ÚNICO DEGRAU QUE FALTAVA, e o próprio `external_mask` o
        nomeava desde 15/08/2026: *"Falta também o lado da escrita: quem grava a
        escolha dela é a rota IPC, que ainda só conhece a máscara da sessão."*
        Os outros três — `virtual_pad`, `coop` e `gamepad` — fecharam em 29/08.
        `set_mask` e `clear_mask` existiam no registro e não tinham UM chamador
        em `src/`.

        **O GESTO GRAVA NO PERFIL DESDE 08/09/2026** (MASCARA-NO-PERFIL-01,
        decisão dela: *"pode entrar sim"*). A forma do gesto **não mudou** — o
        chip do cartão continua chamando `gamepad.mask.set {uniq, flavor}` —, e
        o que mudou é onde a escolha para: `controllers[uniq].mascara` do perfil
        ATIVO, que é a mesma estrada que o `rumble.motores.set` já usava. Não
        nasceu uma segunda.

        SÃO DUAS ESCRITAS, e a ordem é o contrato:

        1. **o registro vivo** (`external_mask.registro_de_mascaras`) — é ele
           que `mascara_efetiva` consulta na criação de todo vpad e no tique do
           co-op, e é o que faz a escolha valer AGORA. Sem esta escrita, a
           máscara nova só entraria na próxima ativação de perfil, com a tela
           dizendo "aplicado" sobre um vpad que não mudou;
        2. **o perfil ativo**, que é o DONO — é o que faz a escolha sobreviver à
           troca de perfil e voltar amanhã.

        SEM PERFIL ATIVO (ou com um `uniq` que não é MAC de peça) a escrita 2
        não acontece e a 1 acontece do mesmo jeito: a resposta diz `gravado:
        false` com o `motivo`, em vez de recusar o gesto inteiro. Recusar
        deixaria a tela sem máscara nenhuma em uma máquina sem perfil, que é
        pior que uma escolha que dura a sessão.

        `flavor` VAZIO LIMPA a escolha, e o aparelho volta a herdar a do perfil.
        É a mesma semântica de `ControllerOverrides`: campo em branco = sem
        opinião. Sem isso não haveria como desfazer uma escolha pela tela — e
        um registro em que só se entra é uma armadilha.

        A RECUSA É EM VOZ ALTA, pela mesma razão do irmão de baixo: a
        `normalizar_mascara` do `external_mask` é estrita, e o que ela não
        reconhece devolve `None` — que aqui vira erro, não `xbox` calado.

        O QUE ESTE MÉTODO NÃO PROMETE, e está medido no `external_mask`:
        **ninguém verificou** se um jogo aceita dois vpads com máscaras
        diferentes ao mesmo tempo. O registro guarda a escolha; se o jogo
        embaralha os jogadores, isso é um aviso na tela, não um defeito nosso.

        A ROTA É A CASCA — TROCA-DENTRO-DO-JOGO-01, 14/09/2026. O ato mora em
        `external_mask.escolher_a_mascara`, e é o MESMO que o gesto PS + L3
        chama. Enquanto ele morava aqui, o gesto o alcançava por
        `daemon._ipc_server._handle_gamepad_mask_set` — um método privado achado
        por string. Lá também mudou a ORDEM: o perfil só recebe a escolha depois
        de o aparelho vestir, como o PS + R3 já fazia com o modo.
        """
        from hefesto_dualsense4unix.daemon.subsystems.external_mask import (
            escolher_a_mascara,
        )

        uniq = str(params.get("uniq") or "").strip()
        if not uniq:
            raise ValueError(
                "gamepad.mask.set exige 'uniq' — a máscara é de UM aparelho, e "
                "sem o endereço dele a escrita iria para o registro errado")

        return escolher_a_mascara(
            self.daemon, uniq, params.get("flavor"), store=self.store
        )

    async def _handle_gamepad_emulation_set(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        """Liga/desliga o gamepad virtual e define a máscara (FEAT-DSX-GAMEPAD-FLAVOR-01).

        Params:
            enabled: bool (obrigatório)
            flavor: "dualsense" | "xbox" | "nintendo" (07/09/2026) e os sinônimos
                de `FLAVOR_SINONIMOS` ("sony", "ps5", "ps", "playstation", "ds",
                "xbox360", "x360", "xinput", "switch", "pro", "procon") — opcional;
                ausente mantém a máscara atual. Nome fora dessa lista é
                **recusado** (`ValueError` → `invalid params`), nunca convertido
                em xbox por default (ver o comentário no corpo).

        Achado Onda S #6 — decisão registrada (desenho §9): o setter continua
        sendo chamado direto (síncrono) porque a parte BLOQUEANTE da cadeia —
        `_broker_sync_grab` → `client.hide/restore_all`, até ~4 s com broker
        lento — foi movida para o executor dedicado do broker
        (`broker_call_nonblocking`). Envolver o setter INTEIRO em
        `asyncio.to_thread` manteria o hide/restore bloqueando o start/stop
        dentro do worker (contra o §9) e criaria corrida real: o
        `coop.sync(force=True)` do setter passaria a mutar `_players` numa
        thread concorrente ao `coop.sync()` do poll loop (sem lock).
        """
        enabled = params.get("enabled")
        if not isinstance(enabled, bool):
            raise ValueError("gamepad.emulation.set exige 'enabled' boolean")
        flavor = params.get("flavor")
        if flavor is not None and not isinstance(flavor, str):
            raise ValueError("gamepad.emulation.set: 'flavor' precisa ser string")
        if flavor is not None:
            # NOME DESCONHECIDO É ERRO, NÃO DEFAULT (10/08/2026).
            #
            # Aqui embaixo o `normalize_flavor` é TOLERANTE: o que ele não
            # reconhece vira `DEFAULT_FLAVOR` == "xbox". Medido em runtime:
            # `--flavor sony` (a palavra dela) e `--flavor nintendo` chegavam ao
            # vpad como Xbox — a máscara OPOSTA à pedida no primeiro caso —, o
            # daemon respondia `status: "ok"` e devolvia `flavor: "xbox"` como se
            # fosse o pedido atendido. "sony"/"ps5" viraram sinônimos legítimos
            # (`FLAVOR_SINONIMOS`, e `nintendo` desde 07/09); o resto RECUSA em voz alta, senão a
            # tolerância do normalizador segue transformando erro de digitação em
            # troca silenciosa de máscara. Mesma lição do `or "xbox"` do editor de
            # perfis (ESCOLHE-DELA-VENCE-01, E1) e da `normalizar_mascara`
            # estrita do `external_mask`.
            #
            # A recusa vive AQUI, no portão de entrada de gente (GUI/CLI/applet
            # falam por este método), e não dentro do `normalize_flavor`: os
            # chamadores internos DEPENDEM do fallback — `uhid_gamepad.for_flavor`
            # lê "não é dualsense, logo não é meu" do default xbox, e
            # `coop`/`gamepad`/`virtual_pad` precisam de uma máscara sempre, até
            # com config de disco corrompida. Endurecer o normalizador quebraria
            # esses caminhos; endurecer o portão não toca em nenhum.
            from hefesto_dualsense4unix.integrations.uinput_gamepad import (
                nomes_de_flavor_aceitos,
                resolver_flavor,
            )

            if resolver_flavor(flavor) is None:
                aceitos = ", ".join(nomes_de_flavor_aceitos())
                raise ValueError(
                    f"gamepad.emulation.set: máscara desconhecida {flavor!r} — "
                    f"aceito: {aceitos}"
                )
        # O CAMINHO — MODO-DE-CONEXAO-01, 13/09/2026. É o que o chip de modo da
        # aba Jogar manda desde a cura (`mode_transition.plan_mode_transition`),
        # e ele NÃO é máscara: o `flavor` acima continua sendo a máscara, e é
        # por ele que a CLI fala. Recusa em voz alta pela mesma lição do
        # `flavor`: um nome desconhecido virar caminho por default é troca
        # silenciosa de aparelho.
        caminho = params.get("caminho")
        if caminho is not None:
            from hefesto_dualsense4unix.integrations.virtual_pad import (
                CAMINHOS,
                normalizar_caminho,
            )

            if normalizar_caminho(caminho) is None:
                raise ValueError(
                    f"gamepad.emulation.set: caminho desconhecido {caminho!r} — "
                    f"aceito: {', '.join(CAMINHOS)}"
                )
            caminho = normalizar_caminho(caminho)
        if self.daemon is None:
            raise ValueError("daemon não disponível para alterar o gamepad virtual")

        # O `caminho` só vai quando veio: quem não o manda (a CLI, o applet)
        # continua chamando o setter com a assinatura de sempre.
        modo: dict[str, Any] = {"caminho": caminho} if caminho is not None else {}
        # O-FREESTYLE-E-UMA-CAMADA-SO-01 (28/09/2026), a porta que a conferência
        # da O-MODO-XBOX-NAO-E-QUEDA-02 achou: LIGAR SEM CAMINHO PERGUNTA O MODO
        # AO DONO. O chip «Jogar pelo Hefesto», saindo da Conexão Nativa, liga o
        # pad sem dizer o modo, e o start sem opinião não herda de lugar nenhum
        # (CAMINHO-CONTAGIO-01): subia DualSense com o perfil ativo em Xbox — o
        # Freestyle dela entre eles. O dono do modo é o perfil ativo. Não é
        # escolha nova dela, e por isso não vai para o arquivo global dela
        # (`caminho_e_escolha=False`).
        if enabled and caminho is None:
            do_dono = self._caminho_do_perfil_ativo()
            if do_dono is not None:
                modo = {"caminho": do_dono, "caminho_e_escolha": False}
        origem = origem_do_pedido(params)
        # O PEDIDO À MÃO LIGANDO GRAVA O MODO NO PERFIL ATIVO
        # (O-MODO-SE-GRAVA-ONDE-ELE-MUDA-01, 29/09/2026). Quem gravava o chip
        # era a janela, depois da resposta: com quatro controles a troca passa
        # do teto dela e a escolha não chegava ao perfil. O setter grava depois
        # do aparelho, e só com o desfecho `aplicado` ou `ja_estava`.
        if enabled and origem == "manual":
            modo["grava_o_modo"] = _porta_que_grava(origem)
        ok = self.daemon.set_gamepad_emulation(
            enabled=enabled,
            flavor=flavor,
            origin=origem,
            **modo,
        )
        active_flavor = getattr(self.daemon.config, "gamepad_flavor", None)
        resposta: dict[str, Any] = {
            "status": "ok" if ok else "failed",
            "enabled": enabled and ok,
            "flavor": active_flavor,
        }
        # O caminho volta a quem o pediu; quem não o manda recebe a resposta de
        # sempre.
        if caminho is not None:
            resposta["caminho"] = _caminho_publicado(self.daemon)
        return resposta

    def _caminho_do_perfil_ativo(self) -> str | None:
        """O MODO que o perfil ativo declara (`dualsense`/`xbox`), ou ``None``.

        O dono é a seção `mode` do perfil que está valendo, a mesma que o
        lançamento, o autoswitch e o boot aplicam
        (O-MODO-XBOX-NAO-E-QUEDA-02). Só o `kind="gamepad"` tem modo: a
        Navegação e o Nativo não dizem por qual canal o pad sobe, e ali vale o
        padrão da máquina, como antes. Nunca levanta: perfil que não se lê é
        "não sei", e "não sei" é o comportamento de sempre.
        """
        from hefesto_dualsense4unix.integrations.virtual_pad import normalizar_caminho

        nome = getattr(getattr(self, "store", None), "active_profile", None)
        if not isinstance(nome, str) or not nome:
            return None
        try:
            mode = self.profile_manager.get(nome).mode
        except Exception:
            return None
        if getattr(mode, "kind", None) != "gamepad":
            return None
        return normalizar_caminho(getattr(mode, "caminho", None))

    async def _handle_coop_set(self, params: dict[str, Any]) -> dict[str, Any]:
        """Liga o co-op local; RECUSA desligar (FEAT-DSX-COOP-LOCAL-01).

        Params: enabled: bool (obrigatório). Com o gamepad virtual ativo + 2+
        controles, cada controle é um jogador (P1, P2, …).

        COOP-SEM-INTERRUPTOR-01 (06/08/2026, decisão da mantenedora): *"todos e
        tudo no Hefesto tem que tá com o permitir co-op ligado (…) se eu conecto
        4 controles no PC eu espero, com 4 pessoas jogando, que cada um controle
        o próprio personagem"*. O método SOBREVIVE porque a forma é contrato
        vivo (a CLI lê ``result["players"]``, e o "ligar" continua sendo o ciclo
        que reconcilia os jogadores), mas ``enabled: false`` passa a ser
        recusado EM VOZ ALTA — ``status: "recusado"`` com motivo legível, nunca
        um "ok" mentiroso. Quem quer um controle de reserva o deixa
        desconectado; quem quer suspender o co-op por Steam Input usa
        ``CoopManager.disable()``, que não depende desta flag.

        Achado Onda S #6: mesma decisão do `_handle_gamepad_emulation_set` —
        o hide/restore por jogador (`_broker_hide_player`/`_broker_restore_
        player`) roda no executor dedicado via `broker_call_nonblocking`; o
        setter em si fica no event loop (mover `coop.sync` para thread
        criaria corrida com o `sync` do poll loop em `_players`).
        """
        enabled = params.get("enabled")
        if not isinstance(enabled, bool):
            raise ValueError("coop.set exige 'enabled' boolean")
        if self.daemon is None:
            raise ValueError("daemon não disponível para alterar o co-op")
        if not enabled:
            # A forma do retorno é a MESMA (`players` continua lá): quem chama
            # não quebra, mas também não é enganado — `status` diz "recusado" e
            # `enabled` diz a verdade sobre o estado que ficou.
            coop_recusa = getattr(self.daemon, "_coop_manager", None)
            players_recusa = (
                coop_recusa.player_count() if coop_recusa is not None else 1
            )
            logger.warning(
                "coop_set_desligar_recusado",
                motivo="coop_sempre_ligado",
                players=players_recusa,
            )
            return {
                "status": "recusado",
                "enabled": True,
                "players": players_recusa,
                "motivo": COOP_SEMPRE_LIGADO_MOTIVO,
            }
        effective = self.daemon.set_coop_enabled(
            enabled, origin=origem_do_pedido(params)
        )
        coop = getattr(self.daemon, "_coop_manager", None)
        players = coop.player_count() if coop is not None else 1
        return {"status": "ok", "enabled": bool(effective), "players": players}

    async def _handle_coop_sync(self, params: dict[str, Any]) -> dict[str, Any]:
        """Roda UM ciclo cheio de reconciliação do co-op (`sync(force=True)`).

        COOP-SEM-INTERRUPTOR-01, entrega 5 (06/08/2026). Antes desta entrega o
        ciclo FORÇADO só existia em dois lugares automáticos (a troca de máscara
        em `set_gamepad_emulation` e a volta da exceção de Steam Input em
        `resume_vpads_after_steam_input`) e num gesto que ia sair da tela — o
        botão "Preparar co-op", que o disparava de carona no `coop.set`. Sem
        dono próprio, tirar o botão tiraria dela o ÚNICO gesto de recuperação do
        jogador que nasce e morre em dois segundos
        (COOP-QUE-NÃO-DESMONTA-01): o ciclo normal do poll loop só reenumera
        quando /dev/input muda, e um grab recusado ou um vpad morto podem
        esperar o próximo hotplug para sempre.

        Não liga nem desliga nada: não toca `config.coop_enabled`, não persiste
        preferência e não toma a posse do eixo `mode` (ao contrário do
        `coop.set`, que é gesto manual). Com o co-op inativo — sem gamepad
        virtual, ou dentro da exceção de Steam Input — `should_be_active()` é
        False e o ciclo apenas desmonta o que sobrou, que é o comportamento
        correto: reconciliar nunca ressuscita o que o jogo suspendeu.

        Retorno: ``{status: "ok", players: N, active: bool}``.
        """
        del params  # sem parâmetros: o gesto é "reconcilie agora".
        if self.daemon is None:
            raise ValueError("daemon não disponível para reconciliar o co-op")
        from hefesto_dualsense4unix.daemon.subsystems.coop import get_coop_manager

        coop = get_coop_manager(self.daemon)
        coop.sync(force=True)
        players = coop.player_count()
        return {
            "status": "ok",
            "players": players if isinstance(players, int) else 1,
            "active": bool(coop.should_be_active()),
        }

    async def _handle_emulation_suppress(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        """Liga/desliga o modo jogo (suprime emulação mouse/teclado).

        FEAT-EMULATION-GAMEMODE-LONGPRESS-01. Param opcional `suppressed` (bool)
        define explicitamente; ausente faz toggle. Espelha o gesto de long-press
        do PS — usado por GUI/applet/CLI.
        """
        if self.daemon is None:
            raise ValueError("daemon não disponível para alterar modo jogo")
        suppressed = params.get("suppressed")
        if suppressed is not None and not isinstance(suppressed, bool):
            raise ValueError("emulation.suppress: 'suppressed' precisa ser bool")
        new_state = self.daemon.set_emulation_suppressed(suppressed)
        return {"status": "ok", "emulation_suppressed": new_state}

    async def _handle_machine_declare(
        self, params: dict[str, Any]
    ) -> dict[str, Any]:
        """Grava no `maquina.json` o que ela DECLAROU sobre a mesa (CONFIG-03).

        A aba Configurações é o lugar do que o Hefesto **não tem como medir** —
        altura da antena, linha de visada, o que é o rádio vizinho, o modo da
        chave física de um controle genérico, a cor do plástico quando a leitura
        do firmware falha. Este é o único gesto que escreve aquele arquivo.

        Params: `{"maquina": {...}}`, uma declaração **parcial** no formato do
        `MaquinaConfig` (`utils/maquina.py`). Parcial de propósito: cada seção
        da aba manda só o que mudou, e a fusão acontece contra o disco sob o
        lock — assim duas seções da mesma janela não se apagam.

        Retorno `{"ok": True}` ou `{"ok": False, "reason": ...}`, com três
        motivos: `declaracao_invalida`, `versao_desconhecida` e
        `falha_ao_gravar`.

        **`descartados`** (CONFIG-06, 23/08/2026) entra no sucesso quando o
        `maquina.json` em disco tinha CAMPO de topo com valor que o schema
        recusa: a gravação resgata o resto e deixa aquele campo para trás
        (`utils/maquina.py:_o_que_ainda_vale`), e a lista é o único jeito de a
        janela dizer O QUE se perdeu em vez de apagar calado. A chave é
        **aditiva e só aparece quando há algo a dizer**: lista vazia não vai no
        corpo, porque "descartei zero campos" é ruído — e assim o
        `{"ok": True}` de sempre continua sendo o corpo do caso comum. Nomes
        CRUS do schema; a tradução para o rótulo da tela é da ponte da GUI
        (`_CAMPOS_DA_MAQUINA`, `app/ipc_bridge.py`), pela mesma razão do
        `_MOTIVOS_MAQUINA`: o daemon não conhece o texto da janela.

        **Toda recusa vem no CORPO, nunca como erro JSON-RPC**, e as três pela
        mesma razão: a ponte da GUI usa `_safe_call`, que colapsa erro de
        protocolo e daemon morto em `(False, None)` — a janela anunciaria
        "daemon offline?" para uma recusa de um daemon vivíssimo. É a doutrina
        do commit `d614d04` ("o daemon recusa, e diz por quê"). A frase de tela
        mora do lado da GUI (`_MOTIVOS_MAQUINA`, `app/ipc_bridge.py`): o daemon
        não conhece o texto da janela.

        `versao_desconhecida` é a recusa que importa: um `maquina.json` escrito
        por uma versão futura não é lido **nem sobrescrito**, e os bytes ficam
        intactos. Escolha de alguém não se destrói para registrar outra.

        Fora do `daemon.state_full` de propósito — aquilo é o tique de 20 Hz, e
        a declaração muda por gesto dela, não por quadro.
        """
        from hefesto_dualsense4unix.utils.maquina import (
            carregar_maquina,
            gravar_maquina_com_descartes,
        )

        declaracao = params.get("maquina")
        if not isinstance(declaracao, dict):
            return {"ok": False, "reason": "declaracao_invalida"}
        try:
            # Disco em thread: o handler roda no loop do daemon, e o
            # read-modify-write pega um lock de módulo que outra thread pode
            # estar segurando.
            #
            # A variante `_com_descartes` e não a `gravar_maquina`: o embrulho
            # estreita o resultado para `bool` e joga fora justamente a lista
            # que a janela precisa mostrar.
            resultado = await asyncio.to_thread(
                gravar_maquina_com_descartes, declaracao
            )
        except ValueError as exc:  # `ValidationError` do pydantic herda daqui
            logger.info("machine_declare_recusada_schema", err=str(exc))
            return {"ok": False, "reason": "declaracao_invalida"}
        except OSError as exc:
            logger.warning("machine_declare_falha_de_escrita", err=str(exc))
            return {"ok": False, "reason": "falha_ao_gravar"}
        if not resultado.gravou:
            return {"ok": False, "reason": "versao_desconhecida"}
        # O daemon vivo passa a valer o que está no disco. Relê em vez de
        # aproveitar o payload: o que vale é o documento FUNDIDO, não o pedaço
        # que este pedido trouxe.
        #
        # `DaemonProtocol` (`daemon/protocols.py:46`) não declara `_maquina`, e
        # declarar lá é de quem CONSOME a declaração: enquanto nenhum handler a
        # consulta, seria contrato sem leitor.
        vivo: Any = self.daemon
        antes = getattr(vivo, "_maquina", None)
        vivo._maquina = await asyncio.to_thread(carregar_maquina)
        # A ECONOMIA VALE NA HORA — O-MODO-ECONOMIA-POR-CONTROLE-01 (25/09/2026).
        # A economia (a da mesa e a de cada controle) é lida na ativação do
        # perfil; sem isto o clique dela só chegaria à luz, ao gatilho e à
        # vibração na próxima troca de janela. O dono da decisão (mudou ou não)
        # é `lifecycle.reaplicar_se_a_economia_mudou`; a falha dele não pode
        # derrubar a declaração, que já está no disco.
        with contextlib.suppress(Exception):
            vivo.reaplicar_se_a_economia_mudou(antes)
        # QUATRO-MICROFONES-01 (22/08/2026): o "Aplicar" tem de VALER agora.
        #
        # O rebind acima já faz a fonte `DaemonConfig.bt_mic_uniqs` devolver o
        # conjunto novo, e o laço do subsystem relê a fonte a cada varredura —
        # mas isso só resolve a troca de QUAL controle. Ligar o PRIMEIRO
        # microfone com o subsystem no chão, ou desligar o ÚLTIMO com ele de pé,
        # precisa de alguém que suba e desça o subsystem, e é este o gesto.
        #
        # Sem esta chamada a escolha dela só valeria no próximo início do
        # Hefesto — a forma mais cara do defeito-mãe desta casa, e a mesma que
        # esta sprint veio fechar.
        reconciliar = getattr(vivo, "reconciliar_bt_mic", None)
        if callable(reconciliar):
            try:
                _reconciliacao = reconciliar()
                if inspect.isawaitable(_reconciliacao):
                    await _reconciliacao
            except Exception as exc:  # a gravação já terminou; a ponte é extra
                logger.warning("machine_declare_bt_mic_nao_reconciliou", err=str(exc))
        if resultado.descartados:
            return {"ok": True, "descartados": list(resultado.descartados)}
        return {"ok": True}

    async def _handle_plugin_list(self, params: dict[str, Any]) -> list[dict[str, Any]]:
        """Lista plugins carregados no daemon (FEAT-PLUGIN-01).

        Retorna lista de dicts com: name, profile_match, disabled, classe.
        Requer plugins_enabled=True no daemon ou HEFESTO_DUALSENSE4UNIX_PLUGINS_ENABLED=1.
        """
        ps = getattr(self.daemon, "_plugins_subsystem", None) if self.daemon else None
        if ps is None:
            return []
        result: list[dict[str, Any]] = ps.list_plugins()
        return result

    async def _handle_plugin_reload(self, params: dict[str, Any]) -> dict[str, Any]:
        """Recarrega plugins do disco (FEAT-PLUGIN-01).

        Descarrega todos os plugins atuais, recarrega do diretório configurado
        e retorna o numero de plugins carregados.
        """
        from hefesto_dualsense4unix.daemon.context import DaemonContext

        ps = getattr(self.daemon, "_plugins_subsystem", None) if self.daemon else None
        if ps is None:
            raise ValueError("plugins não habilitados neste daemon")

        ctx = DaemonContext(
            controller=self.controller,
            bus=getattr(self.daemon, "bus", None),  # type: ignore[arg-type]
            store=self.store,
            config=getattr(self.daemon, "config", None),
            executor=getattr(self.daemon, "_executor", None),
        )
        total = ps.reload(ctx)
        return {"status": "ok", "total": total}

    # =================================================================
    # AR-MEDIDO-01 (23/09/2026), R10 e R11 dela — o ar no `state_full`
    # =================================================================
    #
    # MORA NO FIM DA CLASSE DE PROPÓSITO: este arquivo é citado por NÚMERO DE
    # LINHA em mais de cem lugares da casa, e código novo no meio dele
    # deslocaria todas as âncoras de baixo. O gancho no `state_full` é uma
    # troca linha por linha (`_enriquecer_e_medir_o_ar`).

    #: O medidor de ar dos adaptadores (`integrations/ar_do_adaptador`), o
    #: cache do `HID_PHYS` por controle e o do AFH. Mesmo padrão do
    #: `_sensor_hub`: class attribute com shadow por instância no primeiro uso;
    #: a régua os injeta.
    _medidor_de_ar: Any = None
    _adaptadores_em_cache: tuple[float, frozenset[str], dict[str, str]] | None = None
    _afh_evitados: dict[str, tuple[int, ...] | None] | None = None
    _afh_lido_em: float = float("-inf")
    _afh_em_voo: bool = False
    _ler_afh: Any = None

    def _enriquecer_e_medir_o_ar(
        self, result: dict[str, Any], entries: list[dict[str, Any]], state: Any
    ) -> None:
        """O enriquecimento POR CONTROLE e, depois dele, o ar.

        STATUS-01 + COR-05 + BT-03: `_enrich_controllers_per_controller` — slot
        de sessão, cor da lightbar, inputs ao vivo, backend do vpad. AR-MEDIDO-01:
        :meth:`_merge_radio` (os Hz MEDIDOS de cada controle) e o
        ``result["radio_ar"]`` (as pontes contra o limite e o AFH, por
        adaptador). Cada metade no SEU suppress: um defeito no rádio não pode
        apagar o enriquecimento, nem o contrário.
        """
        with contextlib.suppress(Exception):
            self._enrich_controllers_per_controller(entries, state)
        with contextlib.suppress(Exception):
            self._merge_radio(entries)
            result["radio_ar"] = self._ar_por_adaptador(entries)
        # O PADRÃO DO GANHO DA HÁPTICA, ao lado do ganho de cada controle que o
        # `_merge_radio` publica: a tela liga a linha nele, e não num digitado.
        from hefesto_dualsense4unix.profiles.schema import HAPTICA_PCT_PADRAO

        result["haptica_pct_padrao"] = HAPTICA_PCT_PADRAO
        with contextlib.suppress(Exception):
            result["radio_governador"] = self._o_governador_publica()
        with contextlib.suppress(Exception):
            result["radio_central"] = self._a_central_publica(entries)
        with contextlib.suppress(Exception):
            self._merge_mira(entries)

    @staticmethod
    def _hz_ou_none(valor: Any) -> float | None:
        """Um Hz publicável, ou ``None`` — bool e texto não são taxa."""
        if isinstance(valor, bool) or not isinstance(valor, (int, float)):
            return None
        return float(valor)

    #: O `HID_PHYS` muda só quando um controle troca de adaptador; reler o
    #: sysfs a cada tique de 10 Hz seria custo sem notícia.
    _ADAPTADOR_TTL_S = 2.0
    #: O AFH é um comando ao rádio (de leitura). Um a cada dez segundos por
    #: enlace é o bastante para uma régua que muda com o Wi-Fi da casa.
    _AFH_PERIODO_S = 10.0

    def _merge_radio(self, entries: list[dict[str, Any]]) -> None:
        """Quatro chaves por controle, SEMPRE presentes, ``None`` = não sei.

        - ``adaptador``: o endereço do adaptador, do ``HID_PHYS`` do hidraw
          (``radio_da_mesa.adaptador_por_uniq``); ``None`` no cabo ou sem
          endereço legível;
        - ``hz_movimento``: pacotes/s do nó de movimento AGORA
          (``SensorHub.hz_do_movimento``), nos dois transportes;
        - ``hz_voz``: quadros de voz/s da ponte do microfone no rádio
          (``BtMicSubsystem.hz_de_voz``);
        - ``ponte_do_radio``: ``"som"``/``"haptica"`` quando a ponte daquele
          controle está NO AR (``AltoFalanteSubsystem.pontes_de_pe``).
        """
        from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

        def chave(valor: Any) -> str:
            return (norm_mac(str(valor)) or "") if isinstance(valor, str) else ""

        no_radio = [
            e["uniq"] for e in entries
            if e.get("transport") == "bt" and isinstance(e.get("uniq"), str) and e["uniq"]
        ]
        enderecos = self._adaptadores_do_radio(no_radio)
        hub = self._sensor_hub
        if hub is None:
            from hefesto_dualsense4unix.utils.xdg_paths import fake_mode_enabled

            if not fake_mode_enabled():
                hub = self._garantir_sensor_hub()
        voz = getattr(getattr(self.daemon, "_bt_mic_subsystem", None), "hz_de_voz", None)
        pontes: dict[str, str] = {}
        pontes_fn = getattr(
            getattr(self.daemon, "_alto_falante_subsystem", None), "pontes_de_pe", None
        )
        if callable(pontes_fn):
            with contextlib.suppress(Exception):
                pontes = {chave(u): m for u, m in dict(pontes_fn()).items() if chave(u)}
        perguntar_hz = getattr(hub, "hz_do_movimento", None)
        from hefesto_dualsense4unix.daemon.ganho_da_haptica import GANHO

        nativo = False
        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.daemon.subsystems import rumble

            nativo = bool(rumble.modo_nativo_manda_nos_motores(self.daemon))
        no_ar_fn = getattr(
            getattr(self.daemon, "_alto_falante_subsystem", None), "haptica_no_ar", None
        )
        for entry in entries:
            uniq = entry.get("uniq") if isinstance(entry.get("uniq"), str) else None
            radio = entry.get("transport") == "bt"
            vivo = bool(uniq) and entry.get("connected", True) is not False
            entry["adaptador"] = (enderecos.get(uniq) or None) if radio and uniq else None
            hz: Any = None
            if vivo and callable(perguntar_hz):
                with contextlib.suppress(Exception):
                    hz = perguntar_hz(uniq)
            entry["hz_movimento"] = self._hz_ou_none(hz)
            hz_voz: Any = None
            if vivo and radio and callable(voz):
                with contextlib.suppress(Exception):
                    hz_voz = voz(uniq)
            entry["hz_voz"] = self._hz_ou_none(hz_voz)
            modo = pontes.get(chave(uniq)) if radio and uniq else None
            entry["ponte_do_radio"] = modo if modo in ("som", "haptica") else None
            # O GANHO DA HÁPTICA, do dono (O-GANHO-DA-HAPTICA-TEM-DONO-01), e
            # se o Hefesto está no caminho: no Nativo pelo rádio sem a ponte, o
            # jogo escreve no hidraw e o ganho não alcança.
            entry["haptica_pct"] = GANHO.pct(uniq)
            entry["haptica_alcanca"] = not (radio and nativo and modo is None)
            # O QUE VALE E O QUE CHEGA (O-GANHO-DA-HAPTICA-TEM-DONO-01, itens 8 e
            # 11, 02/10/2026): o ganho sob o teto da Economia, e se há háptica
            # chegando a ESTE controle agora (a luz «no ar»), do subsystem do som.
            entry["haptica_vale_pct"] = GANHO.pct_que_vale(uniq)
            no_ar = False
            if vivo and callable(no_ar_fn):
                with contextlib.suppress(Exception):
                    no_ar = no_ar_fn(uniq) is True
            entry["haptica_no_ar"] = no_ar

    def _adaptadores_do_radio(self, uniqs: list[str]) -> dict[str, str]:
        """``{uniq: endereço do adaptador | ""}``, relido no máximo a cada 2 s."""
        from hefesto_dualsense4unix.integrations import radio_da_mesa

        agora = time.monotonic()
        alvo = frozenset(uniqs)
        cache = self._adaptadores_em_cache
        if cache is not None and cache[1] == alvo and agora - cache[0] < self._ADAPTADOR_TTL_S:
            return cache[2]
        enderecos = radio_da_mesa.adaptador_por_uniq(sorted(alvo)) if alvo else {}
        self._adaptadores_em_cache = (agora, alvo, dict(enderecos))
        return dict(enderecos)

    def _ar_por_adaptador(self, entries: list[dict[str, Any]]) -> dict[str, Any]:
        """``state_full["radio_ar"]``: o orçamento de ar por adaptador.

        Sai de ``radio_da_mesa.orcamento_por_adaptador`` — o dono. Aqui só se
        junta o que o daemon mede: as chaves de :meth:`_merge_radio`, a
        amostra de ar e o AFH.

        **O AMOSTRADOR TEM UM DONO — GOVERNADOR-DO-RADIO-01, 23/09/2026.** Até
        esta data este método criava um ``MedidorDeAr`` próprio, e o daemon
        passaria a ter DOIS — o daemon e o governador fotografando o mesmo
        contador em janelas diferentes, cada um com a sua verdade. Agora a
        amostra é a do governador (``AltoFalanteSubsystem.governador``), que
        mede a cada 250 ms. Sem governador — ou no modo falso, onde ele não
        mede — não há amostra: «não sei», nunca um segundo medidor.
        ``_medidor_de_ar`` fica como porta da régua, que injeta um dublê.
        """
        from hefesto_dualsense4unix.integrations import radio_da_mesa

        amostra: Any = None
        medidor = self._medidor_de_ar
        if medidor is not None:
            amostra = medidor.amostrar()
        else:
            governador = self._o_governador()
            if governador is not None:
                amostra = governador.ultima_amostra()
        ar: dict[str, Any] | None = None
        if amostra is not None:
            ar = {e: a for e, a in dict(amostra).items() if e}
            self._talvez_ler_o_afh(ar)
        orcamento = radio_da_mesa.orcamento_por_adaptador(
            entries,
            ar=ar,
            canais_evitados=dict(self._afh_evitados or {}),
        )
        return {endereco: o.publicar() for endereco, o in orcamento.items()}

    def _talvez_ler_o_afh(self, ar: dict[str, Any]) -> None:
        """Pergunta o AFH de cada enlace numa thread, no máximo a cada 10 s.

        O ``Read AFH Channel Map`` espera o ``Command Complete`` do rádio, e
        esperar dentro deste handler seguraria o laço do daemon — daí a
        thread, uma em voo por vez. O resultado entra no próximo tique.
        """
        agora = time.monotonic()
        if self._afh_em_voo or agora - self._afh_lido_em < self._AFH_PERIODO_S:
            return
        ler = self._ler_afh
        if ler is None:
            from hefesto_dualsense4unix.utils.xdg_paths import fake_mode_enabled

            if fake_mode_enabled():
                return
            from hefesto_dualsense4unix.integrations.ar_do_adaptador import ler_mapa_afh

            ler = ler_mapa_afh
        self._afh_em_voo = True
        self._afh_lido_em = agora
        leituras = dict(ar)

        def perguntar() -> None:
            from hefesto_dualsense4unix.integrations.ar_do_adaptador import (
                canais_evitados_pelo_adaptador,
                mapas_afh_do_adaptador,
            )

            evitados: dict[str, tuple[int, ...] | None] = {}
            try:
                for endereco, leitura in leituras.items():
                    evitados[endereco] = canais_evitados_pelo_adaptador(
                        mapas_afh_do_adaptador(leitura, ler=ler)
                    )
                self._afh_evitados = evitados
            except Exception:  # pragma: no cover - defensivo, jamais derruba o daemon
                logger.debug("radio_afh_nao_lido", exc_info=True)
            finally:
                self._afh_em_voo = False

        try:
            import threading

            threading.Thread(target=perguntar, name="radio-afh", daemon=True).start()
        except Exception:
            self._afh_em_voo = False

    # =================================================================
    # GOVERNADOR-DO-RADIO-01 (23/09/2026), R3 e R4 dela
    # =================================================================
    #
    # No fim da classe pela mesma razão do bloco de cima: este arquivo é
    # citado por número de linha, e código novo no meio deslocaria as âncoras.

    def _o_governador(self) -> Any:
        """O governador do rádio, que mora no subsystem do som — ou ``None``."""
        subsystem = getattr(self.daemon, "_alto_falante_subsystem", None)
        return getattr(subsystem, "governador", None)

    def _o_governador_publica(self) -> dict[str, Any]:
        """``state_full["radio_governador"]``: as pontes com a marca «além do
        limite», quem está cedendo, e os pedidos que a tela tem de perguntar."""
        governador = self._o_governador()
        if governador is None:
            return {}
        publicado = governador.publicar()
        return dict(publicado) if isinstance(publicado, dict) else {}

    async def _handle_radio_ponte_ligar_aqui(self, params: dict[str, Any]) -> dict[str, Any]:
        """«Ligar aqui»: a ponte deste controle sobe além do limite do adaptador.

        É a resposta dela à pergunta da tela quando a terceira ponte pediu vaga
        num adaptador cheio (R3), e a ponte sobe marcada «além do limite» (R4).
        Vale para o controle NESTE adaptador; movido, a pergunta volta. A ponte
        sobe em até meio segundo: o subsystem do som acorda a volta.
        """
        uniq = params.get("uniq")
        if not isinstance(uniq, str) or not uniq.strip():
            raise ValueError("radio.ponte.ligar_aqui pede `uniq` do controle")
        governador = self._o_governador()
        if governador is None:
            return {"status": "sem_governador", "uniq": uniq}
        ligou = await asyncio.to_thread(governador.ligar_aqui, uniq.strip())
        return {"status": "ok" if ligou else "sem_adaptador", "uniq": uniq}

    # =================================================================
    # MOVER-UM-POR-VEZ-01 (23/09/2026): a central do rádio
    # =================================================================
    #
    # No fim da classe pela mesma razão dos blocos de cima: este arquivo é
    # citado por número de linha.

    def _a_central(self) -> Any:
        """A central do rádio, que o daemon sobe no arranque — ou ``None``."""
        return getattr(self.daemon, "_central_do_radio", None)

    def _a_central_publica(self, entries: list[dict[str, Any]]) -> dict[str, Any]:
        """``state_full["radio_central"]``: os movimentos (``esperando``,
        ``chegou``, ``nao_chegou``) e a proposta do «Equilibrar», UMA ou nenhuma.

        ``entries`` já passou pelo :meth:`_merge_radio`: cada controle traz o
        ``adaptador`` do ``HID_PHYS`` e a ``ponte_do_radio`` — é o que a proposta
        pesa. Nunca abre o dono do BlueZ nem espera o rádio: o tique não pode.
        """
        central = self._a_central()
        if central is None:
            return {}
        publicado = central.publicar(entries)
        return dict(publicado) if isinstance(publicado, dict) else {}

    async def _handle_radio_mover(self, params: dict[str, Any]) -> dict[str, Any]:
        """«Mover» um aparelho para um adaptador, ou o «Conectar» (D8).

        ``aparelho``: o endereço (``aa:bb:…``) ou o ``uniq`` de 12 hex — o que o
        «Equilibrar» publica em ``proposta.controle``. Sem ele, é o «Conectar»:
        a janela abre no destino com mais vaga de ponte, e o controle que ela
        segurar em PS + Create é o que chega. ``destino``: o endereço do
        adaptador; sem ele, a D8 escolhe.

        Volta assim que a trava do rádio vem — no máximo 5 s de espera, decisão
        de quem coordena —, com o movimento «esperando»; o resto segue num fio e
        chega pelo ``state_full["radio_central"]``. ``status: "ocupado"`` é a
        recusa, e ela tem DUAS causas com a mesma resposta: a trava do rádio não
        veio no prazo do gesto, ou OUTRO MOVIMENTO ESTÁ EM CURSO — um por vez
        (``central_do_radio.MOTIVO_OCUPADO``). Nas duas o botão treme, sem
        recado, e nada mudou; a tela já apaga os botões de mover enquanto um
        movimento espera (``a08_conexoes._ocupado``), e esta recusa é a segunda
        trava, para o pedido que chega entre dois tiques.
        """
        from hefesto_dualsense4unix.integrations.central_do_radio import MOTIVO_OCUPADO

        aparelho = params.get("aparelho")
        destino = params.get("destino")
        if aparelho is not None and not isinstance(aparelho, str):
            raise ValueError("radio.mover: `aparelho` é o endereço do aparelho")
        if destino is not None and not isinstance(destino, str):
            raise ValueError("radio.mover: `destino` é o endereço do adaptador")
        central = self._a_central()
        if central is None:
            return {"status": "sem_central"}
        if aparelho and aparelho.strip():
            movimento = await asyncio.to_thread(
                central.comecar_a_mover, aparelho.strip(), destino or None
            )
        else:
            movimento = await asyncio.to_thread(central.comecar_a_conectar, destino or None)
        status = "ocupado" if movimento.motivo == MOTIVO_OCUPADO else "ok"
        return {"status": status, "movimento": movimento.publicar()}

    # =================================================================
    # A-MIRA-POR-MOVIMENTO-NA-TELA-01 (24/09/2026): o chip «Mira Virtual»
    # =================================================================
    #
    # No fim da classe porque este arquivo é citado por número de linha em
    # mais de cem lugares, e código novo no meio deslocaria as âncoras.

    #: O que `mira.set` aceita além do `uniq`: o chip, os dois deslizantes e,
    #: desde a A-MIRA-POR-MOVIMENTO-NA-TELA-02 (palavra dela de 24/09/2026,
    #: «entram as duas»), o «Só enquanto eu segurar» e os dois «Inverter». O
    #: resto do arranjo (eixo, teto, pixels por grau) mora no perfil: o IPC não
    #: abre uma porta que a tela não tem.
    _CAMPOS_DA_MIRA = ("ligada", "sensibilidade", "zona_morta_graus_s",
                       "gatilho", "inverter_horizontal", "inverter_vertical",
                       "inclinacao", "toque")

    def _merge_mira(self, entries: list[dict[str, Any]]) -> None:
        """``entry["mira"]`` de cada controle: o chip e o bloco da Calibrar.

        ``{ligada, destino, sensibilidade, zona_morta_graus_s, gatilho,
        inverter_horizontal, inverter_vertical}`` do que vale AGORA para aquela
        peça — a MESMA pergunta que o tique faz
        (`roteador_de_movimento.da_peca`), e não uma segunda leitura do disco:
        duas leituras podem divergir, e a tela pintaria o que o motor não usa.
        Os ajustes vêm de `parametros_da_peca`, que responde também com a mira
        APAGADA — o «Ignorar tremor até» dela não some quando o chip apaga.
        `gatilho` é `None` quando a mira anda sempre. Controle sem endereço
        fica sem a chave.
        """
        from hefesto_dualsense4unix.core import roteador_de_movimento as rot

        store = getattr(self, "store", None)
        mesa = rot.ativo(store)
        for entry in entries:
            uniq = entry.get("uniq")
            if not isinstance(uniq, str) or not uniq:
                continue
            vale = rot.da_peca(store, uniq, mesa)
            numeros = rot.parametros_da_peca(store, uniq)
            # A MIRA É O GIRO: desde 28/09 (NO-MODO-XBOX-TUDO-FUNCIONA-01) o
            # `da_peca` devolve também a peça que só toca ou só inclina, e o chip
            # da Mira lê o giro, e só ele. O toque e a inclinação vêm ao lado.
            mira = vale if vale is not None and vale.ligado else None
            entry["mira"] = {
                "ligada": mira is not None,
                "destino": mira.destino if mira is not None else rot.DESTINO_NENHUM,
                "toque": vale.toque if vale is not None else rot.DESTINO_NENHUM,
                "inclinacao": vale.acelerometro if vale is not None else rot.DESTINO_NENHUM,
                "sensibilidade": numeros.sensibilidade,
                "zona_morta_graus_s": numeros.zona_morta_graus_s,
                "gatilho": numeros.gatilho,
                "inverter_horizontal": numeros.inverter_horizontal,
                "inverter_vertical": numeros.inverter_vertical,
            }

    async def _handle_mira_set(self, params: dict[str, Any]) -> dict[str, Any]:
        """`mira.set` — o chip «Mira Virtual» e os ajustes da Calibrar, POR CONTROLE.

        Params: ``{uniq?: str, ligada?: bool, sensibilidade?: 1-12,
        zona_morta_graus_s?: 0-60, gatilho?: str | null,
        inverter_horizontal?: bool, inverter_vertical?: bool,
        inclinacao?: "nenhum" | "analogico_esquerdo" | "analogico_direito",
        toque?: "nenhum" | "cursor" | "zonas"}``. Os dois últimos são de 28/09
        (NO-MODO-XBOX-TUDO-FUNCIONA-01): o chip da inclinação de cada analógico
        e o do touchpad (o do computador, o cursor ou as zonas). `uniq` omitido
        = o alvo de saída, e sem ele o primário (`_uniq_do_primario`); campo
        omitido = **não mexe naquele campo**. A palavra dela, 23/09/2026:
        *"Usar os movimentos do controle como mira (analógico R), pra pessoas
        com deficiência motora"* — ``ligada`` é o destino
        ``analogico_direito``, e ``false`` o apaga com opinião (``nenhum``): a
        peça que apagou o chip não mira nem pela mira do perfil. ``gatilho`` é
        o «Só enquanto eu segurar» (``null`` = a mira anda sempre; o PS é
        recusado pelo esquema), e os dois ``inverter_*`` são os «Inverter» —
        A-MIRA-POR-MOVIMENTO-NA-TELA-02, palavra dela de 24/09/2026.

        AS DUAS ESCRITAS, e a ordem é o contrato do `sensor.set`:

        1. **o perfil** (`ControllerOverrides.movimento`, só os campos escritos)
           — é o que faz a escolha sobreviver ao replug e à troca de perfil. Sem
           perfil a escolha ainda VALE, só não sobrevive, e a resposta diz
           ``gravado: false``;
        2. **o vivo** — o mapa por peça do `store` (`definir_da_peca`) e o
           filtro do report (`sincronizar_o_filtro`): no próximo quadro o tique
           mira por esta peça, e o giro nativo sai da janela dela.

        EM MODO NATIVO O CHIP NÃO GRAVA — palavra dela de 24/09/2026
        (`D-2409-NO-NATIVO-A-MIRA-FICA-CINZA`): *"A exceção do nativo todo o
        resto deve ter mira Virtual"*.  <!-- noqa-acento: citação literal dela -->
        No Nativo não há gamepad virtual onde a mira escreva — o jogo lê o
        controle físico direto —, e o pedido que traz ``ligada`` é RECUSADO
        inteiro, sem escrita nenhuma, com ``status: "nativo"``. A guarda mora
        AQUI, e não só no cinza da tela: o chip lê o estado de um tique atrás, e
        qualquer outro cliente do soquete fala direto com esta função. Os
        ajustes sem ``ligada`` (os da Calibrar) continuam gravando no Nativo —
        não acendem mira nenhuma e valem quando o modo voltar —, e o
        ``alcance`` diz ``nao_se_aplica``.
        """
        from hefesto_dualsense4unix.core import roteador_de_movimento as rot
        from hefesto_dualsense4unix.profiles.schema import (
            ControllerOverrides,
            ProfileMovimentoConfig,
        )

        desconhecidos = sorted(set(params) - {"uniq", *self._CAMPOS_DA_MIRA})
        if desconhecidos:
            raise ValueError(
                f"mira.set não conhece {desconhecidos}: a tela oferece o chip "
                "(`ligada`), os dois deslizantes (`sensibilidade`, "
                "`zona_morta_graus_s`), o `gatilho`, os dois `inverter_*`, a "
                "`inclinacao` e o `toque`, e o resto do arranjo mora no perfil"
            )
        pedidos: dict[str, Any] = {}
        if "ligada" in params:
            ligada = params["ligada"]
            if not isinstance(ligada, bool):
                raise ValueError(
                    "mira.set: 'ligada' precisa ser boolean — true acende a mira "
                    "no analógico direito, false a apaga"
                )
            pedidos["destino"] = (
                rot.DESTINO_ANALOGICO_DIREITO if ligada else rot.DESTINO_NENHUM
            )
        if "sensibilidade" in params:
            valor = params["sensibilidade"]
            if isinstance(valor, bool) or not isinstance(valor, int):
                raise ValueError("mira.set: 'sensibilidade' é um inteiro de 1 a 12")
            pedidos["sensibilidade"] = valor
        if "zona_morta_graus_s" in params:
            valor = params["zona_morta_graus_s"]
            if isinstance(valor, bool) or not isinstance(valor, (int, float)):
                raise ValueError(
                    "mira.set: 'zona_morta_graus_s' é o «Ignorar tremor até», "
                    "em graus por segundo"
                )
            pedidos["zona_morta_graus_s"] = float(valor)
        if "gatilho" in params:
            valor = params["gatilho"]
            if valor is not None and not isinstance(valor, str):
                raise ValueError(
                    "mira.set: 'gatilho' é o botão do «Só enquanto eu segurar», "
                    "ou null para a mira andar sempre"
                )
            # O VAZIO É O `null`: a lista da tela manda "" na opção «Sempre».
            # Quem diz se o botão serve é o esquema, logo abaixo — e ele recusa
            # o PS, que é a saída de emergência dela.
            pedidos["gatilho"] = valor or None
        for lado in ("inverter_horizontal", "inverter_vertical"):
            if lado in params:
                valor = params[lado]
                if not isinstance(valor, bool):
                    raise ValueError(f"mira.set: '{lado}' precisa ser boolean")
                pedidos[lado] = valor
        # O TOQUE E A INCLINAÇÃO — NO-MODO-XBOX-TUDO-FUNCIONA-01 (28/09/2026), a
        # resposta dela de ~16h50. A tela tem um chip «Inclinação» embaixo de
        # CADA analógico: o pedido diz qual dos dois ela move (`nenhum` apaga),
        # e o do toque escolhe entre o computador, o cursor e as zonas.
        if "inclinacao" in params:
            valor = params["inclinacao"]
            if not isinstance(valor, str) or valor not in rot.DESTINOS_DA_INCLINACAO:
                raise ValueError(
                    "mira.set: 'inclinacao' é um de "
                    f"{', '.join(rot.DESTINOS_DA_INCLINACAO)} — o analógico que a "
                    "inclinação move, ou nenhum"
                )
            pedidos["acelerometro"] = valor
        if "toque" in params:
            valor = params["toque"]
            if valor not in rot.TOQUES:
                raise ValueError(
                    f"mira.set: 'toque' é um de {', '.join(rot.TOQUES)} — o "
                    "touchpad do computador, o cursor ou as zonas"
                )
            pedidos["toque"] = valor
        if not pedidos:
            raise ValueError(
                f"mira.set exige ao menos um de {', '.join(self._CAMPOS_DA_MIRA)} "
                "— campo omitido NÃO mexe na mira"
            )
        uniq = params.get("uniq")
        if uniq is not None and not isinstance(uniq, str):
            raise ValueError("mira.set: 'uniq' precisa ser string ou omitido")

        alvo = uniq or self._uniq_do_primario()
        if not alvo:
            return {
                "status": "sem_controle",
                "uniq": None,
                "motivo": (
                    "não há controle na mesa para mirar — a mira é POR PEÇA, e "
                    "cair no primeiro da lista faria a mesa cheia mirar sempre "
                    "com o mesmo controle"
                ),
            }
        chave = self._chave_de_peca_que_grava(alvo)
        if not chave:
            return {
                "status": "sem_endereco",
                "uniq": alvo,
                "motivo": (
                    f"{alvo!r} não é um endereço de rádio de uma peça de "
                    "plástico — sem MAC não há como mirar por um controle"
                ),
            }

        # O NATIVO RECUSA O CHIP, e ANTES de qualquer escrita — ver a docstring.
        # O pedido inteiro volta sem tocar no disco nem no vivo: gravar os
        # outros campos e recusar só o chip deixaria uma resposta que diz
        # "recusei" com metade escrita.
        nativo = bool(
            self.daemon is not None and getattr(self.daemon, "is_native_mode", bool)()
        )
        # Os três chips acendem uma rota que precisa do controle virtual.
        if nativo and {"ligada", "inclinacao", "toque"} & set(params):
            logger.info("mira_set_recusado_no_nativo", uniq=chave)
            return {
                "status": "nativo",
                "uniq": alvo,
                "motivo": (
                    "Modo Nativo: o jogo lê o controle físico direto e não há "
                    "gamepad virtual onde a mira escreva — o chip não grava"
                ),
            }

        # A BORDA É O ESQUEMA, e ela vem ANTES de qualquer escrita: a faixa de
        # cada campo, e o teto acima do tremor. Nada vai ao disco torto.
        nome = self._perfil_que_grava()
        perfil: Any = None
        escritos: dict[str, Any] = {}
        if nome:
            from hefesto_dualsense4unix.profiles.loader import load_profile

            perfil = load_profile(nome)
            dele = (perfil.controllers or {}).get(chave)
            antes = getattr(dele, "movimento", None)
            escritos = dict(antes.model_dump(exclude_unset=True)) if antes else {}
        campos = {**escritos, **pedidos}
        try:
            secao = ProfileMovimentoConfig.model_validate(campos)
            # A peça por cima da MESMA mira da mesa que a ativação vai usar:
            # a do perfil que grava; sem perfil, o que já vale para ela.
            mesa = (perfil.movimento if perfil is not None
                    else rot.parametros_da_peca(self.store, chave))
            arranjo = rot.arranjo_da_peca(mesa, secao)
        except ValueError as exc:  # `ValidationError` e `ArranjoRecusadoError`
            raise ValueError(f"mira.set recusado: {exc}") from exc

        # (1) O PERFIL. Nada mudou = não regrava — um `save_profile` troca a
        # data do arquivo e faz o daemon reaplicar o perfil no meio da partida.
        gravado = False
        if perfil is not None and escritos != campos:
            from hefesto_dualsense4unix.profiles.loader import save_profile

            atuais = dict(perfil.controllers or {})
            dele = atuais.get(chave) or ControllerOverrides()
            atuais[chave] = dele.model_copy(update={"movimento": secao})
            save_profile(perfil.model_copy(update={"controllers": atuais}))
            gravado = True

        # (2) O VIVO: o mapa por peça e o filtro do report.
        rot.definir_da_peca(self.store, chave, arranjo)
        rot.sincronizar_o_filtro(self.store)

        ressalva: str | None = None
        if nativo:
            ressalva = (
                "Modo Nativo: o jogo lê o controle FÍSICO direto e não há gamepad "
                "virtual onde a mira escreva. Os ajustes ficam guardados e valem "
                "quando o modo voltar a Virtual ou Xbox."
            )
        logger.info(
            "mira_set",
            uniq=chave,
            perfil=nome,
            gravado=gravado,
            ligada=arranjo.ligado,
            sensibilidade=arranjo.sensibilidade,
            zona_morta_graus_s=arranjo.zona_morta_graus_s,
            gatilho=arranjo.gatilho,
            inverter_horizontal=arranjo.inverter_horizontal,
            inverter_vertical=arranjo.inverter_vertical,
            toque=arranjo.toque,
            acelerometro=arranjo.acelerometro,
            nativo=nativo,
        )
        return {
            "status": "ok",
            "uniq": alvo,
            "perfil": nome if isinstance(nome, str) else None,
            "gravado": gravado,
            "ligada": arranjo.ligado,
            "sensibilidade": arranjo.sensibilidade,
            "zona_morta_graus_s": arranjo.zona_morta_graus_s,
            "gatilho": arranjo.gatilho,
            "inverter_horizontal": arranjo.inverter_horizontal,
            "inverter_vertical": arranjo.inverter_vertical,
            "toque": arranjo.toque,
            "inclinacao": arranjo.acelerometro,
            "alcance": {"tique": "nao_se_aplica" if nativo else "aplicado"},
            "ressalva": ressalva,
        }

    async def _handle_haptica_testar(self, params: dict[str, Any]) -> dict[str, Any]:
        """`haptica.testar` — o botão «Háptica» da aba Vibração, num controle.

        A-ABA-VIBRACAO-TEM-O-SENSOR-HAPTICO-E-DOIS-TESTES-01 (02/10/2026).
        Params: ``{uniq: str, ligado: bool}``. Ligado, o tocador do aparelho
        daquele controle toca o par de teste (``alto_falante.PAR_DO_TESTE_DA_HAPTICA``)
        no endpoint dele, com o ganho da linha «Sensor Háptico»; desligado,
        cala. A janela rebate o ligado a cada segundo, e o teste que ninguém
        rebate solta sozinho. Mora no fim da classe para nenhuma citação
        ``arquivo:linha`` deste arquivo andar.

        Responde ``{status, uniq, ligado, leva}``: ``leva`` diz se o caminho
        até o controle está de pé agora (o laço do cabo, a ponte do rádio em
        háptica). ``sem_som`` quando o subsystem do som não está no ar.
        """
        uniq = params.get("uniq")
        if not isinstance(uniq, str) or not uniq.strip():
            raise ValueError("haptica.testar exige 'uniq': o teste é de um controle")
        ligado = params.get("ligado")
        if not isinstance(ligado, bool):
            raise ValueError("haptica.testar exige 'ligado' verdadeiro ou falso")
        sub = getattr(self.daemon, "_alto_falante_subsystem", None)
        testar = getattr(sub, "testar_a_haptica", None)
        if not callable(testar):
            return {
                "status": "sem_som",
                "motivo": "o som do Hefesto não está no ar; reinicie o serviço",
            }
        resposta = testar(uniq.strip(), ligado)
        return dict(resposta) if isinstance(resposta, dict) else {"status": "sem_som"}

    # =================================================================
    # O-CONECTAR-E-UM-INTERRUPTOR-01 (30/09/2026): o «Procurar» da aba Conexões
    # =================================================================
    #
    # No fim da classe, pela mesma regra do `mira.set`: este arquivo é citado
    # por número de linha em mais de cem lugares.

    async def _handle_radio_busca_set(self, params: dict[str, Any]) -> dict[str, Any]:
        """O «Procurar»: liga ou desliga a busca do rádio, com valor absoluto.

        ``{ligada: bool, destino?: "aa:bb:…"}`` →
        ``{status, busca: {adaptador, desde, ate} | null}``. Ligada, é o
        «Conectar» sem aparelho no destino (sem ele, a D8), até ela desligar ou
        até o teto de 120 s; desligada, a janela fecha agora e o movimento acaba
        «desligada», que não é falha. Pedir o estado que já vale responde ``ok``
        sem tocar no rádio. A central roda num fio (``asyncio.to_thread``): o
        laço do serviço não espera o D-Bus (``central_do_radio.ligar_a_busca``).
        """
        ligada = params.get("ligada")
        destino = params.get("destino")
        if not isinstance(ligada, bool):
            raise ValueError("radio.busca.set: `ligada` é true ou false")
        if destino is not None and not isinstance(destino, str):
            raise ValueError("radio.busca.set: `destino` é o endereço do adaptador")
        central = self._a_central()
        if central is None:
            return {"status": "sem_central", "busca": None}
        resposta = await asyncio.to_thread(
            central.ligar_a_busca, ligada, (destino or "").strip() or None)
        return dict(resposta)

    async def _handle_radio_dispensar(self, params: dict[str, Any]) -> dict[str, Any]:
        """O X do «Não Conectou»: o movimento acabado do aparelho sai da publicação.

        ``{aparelho: "aa:bb:…"}`` → ``{status, dispensado}``. A dispensa morava na
        janela e voltava quando ela fechava e abria o Hefesto
        (ESQUECER-E-LIMPAR-AS-CONEXOES-01, cura 2); agora toda janela lê a mesma.
        Nunca tira um «esperando» (``ocupado``). Não toca no rádio.
        """
        aparelho = params.get("aparelho")
        if not isinstance(aparelho, str) or not aparelho.strip():
            raise ValueError("radio.dispensar: `aparelho` é o endereço do aparelho")
        central = self._a_central()
        if central is None:
            return {"status": "sem_central", "dispensado": False}
        atual = central.movimento_de(aparelho)
        if atual is not None and atual.em_curso:
            return {"status": "ocupado", "dispensado": False}
        return {"status": "ok", "dispensado": central.dispensar(aparelho) is not None}


# ---------------------------------------------------------------------------
# A MESA QUE ELA VÊ, para a troca do `identity.number.set`
# (O-ASSENTO-GUARDADO-NAO-ANDA-01, conferência de 24/09/2026).
#
# MORAM AQUI EMBAIXO DE PROPÓSITO: o corpo do `_set_number_locked` mudou três
# linhas no lugar, e nenhuma linha andou — mais de cem citações `arquivo:linha`
# deste arquivo moram em planilhas e pacotes de outras frentes.
# ---------------------------------------------------------------------------


def _chaves_dos_assentos(registry: Any) -> set[str]:
    """As chaves com ASSENTO na mesa de ``registry``: as ligadas e as guardadas.

    TROCA-DE-PLAYER-01 já dizia que o plano é calculado sobre O QUE ELA VÊ, e
    com um lugar guardado ela vê um buraco: o P2 fora, o P3 continua 3. Um
    plano só com os ligados indexava ``numero - 1`` numa mesa fechada — pedir
    o 3 para o P4 mandava o P3 para 2, e não para 4 —, e recusava o 4 que a
    aba oferecia como troca. Com o assento guardado na lista, o índice É o
    número da tela, e a troca é com quem tem o número pedido, mesmo que seja o
    lugar de quem saiu.

    O lugar guardado se lê pela API pública dos dois registros
    (``lugares_da_mesa`` são os postos dos ligados e dos guardados). Registro
    sem ela — dublê, versão anterior — fica com os ligados, que é a regra de
    antes.
    """
    ligados = IpcHandlersMixin._connected_keys(registry)
    lugares = getattr(registry, "lugares_da_mesa", None)
    if not callable(lugares):
        return ligados
    try:
        na_mesa = {int(r) for r in lugares()}
        postos = registry.snapshot().items()
    except Exception:
        return ligados
    return ligados | {str(k) for k, r in postos if r in na_mesa}


def _ligado(entrada: tuple[int, int, str, Any]) -> bool:
    """A entrada da mesa é de um controle LIGADO (e não de um lugar guardado)."""
    return entrada[2] in IpcHandlersMixin._connected_keys(entrada[3])


def _fora_da_mesa(mesa: list[tuple[int, int, str, Any]], numero: int) -> bool:
    """O número pedido não cabe — a MESMA conta do botão cinza da aba 04.

    A aba desenha o número como fora da mesa quando ele passa da quantidade de
    ligados E ninguém ligado o tem (``a04_iluminacao.um_botao_de_player``). Um
    número acima da conta que um ligado tem é troca; um que só um lugar
    guardado tem, ou que ninguém tem, é recusa — o daemon e a tela dizem a
    mesma coisa.
    """
    if numero <= sum(1 for e in mesa if _ligado(e)):
        return False
    return numero > len(mesa) or not _ligado(mesa[numero - 1])


def _amostra_da_luz_do_mic(cru: Any) -> int | None:
    """O `common[8]` do último pedido de luz do jogo, ou None (nunca um mock)."""
    if isinstance(cru, bool) or not isinstance(cru, int):
        return None
    return int(cru)


def _o_microfone_do_jogo_no_vpad(vp: Any) -> dict[str, Any]:
    """As chaves do microfone do jogo no bloco de um pad virtual.

    A-LUZ-E-O-MUDO-DO-MICROFONE-OBEDECEM-AO-JOGO-01: o pad dublado (ou o
    `uinput`, que não tem microfone) publica `0` e `None`, nunca um dublê.
    """
    mudo = getattr(vp, "mic_mudo_do_jogo_amostra", None)
    return {
        "mic_led_do_jogo": _contador_do_vpad(vp, "mic_led_do_jogo"),
        "mic_led_do_jogo_amostra": _amostra_da_luz_do_mic(
            getattr(vp, "mic_led_do_jogo_amostra", None)
        ),
        "mic_mudo_do_jogo": _contador_do_vpad(vp, "mic_mudo_do_jogo"),
        "mic_mudo_do_jogo_amostra": mudo if isinstance(mudo, bool) else None,
        "mic_eco_do_driver": _contador_do_vpad(vp, "mic_eco_do_driver"),
        "mic_do_jogo_retido": _contador_do_vpad(vp, "mic_do_jogo_retido"),
    }


def _a_luz_do_jogo_no_controle(status: dict[str, Any], uniq: Any) -> None:
    """`luz_do_mic_do_jogo` no `audio` do controle, só com o pedido de pé."""
    from hefesto_dualsense4unix.daemon.subsystems.luz_do_mic import luz_do_mic_do_jogo

    do_jogo = luz_do_mic_do_jogo(str(uniq or ""))
    if do_jogo is not None:
        status["luz_do_mic_do_jogo"] = int(do_jogo)


__all__ = ["DraftApplier", "IpcHandlersMixin"]
