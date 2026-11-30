"""Subsystem Co-op local — N controles = N jogadores (FEAT-DSX-COOP-LOCAL-01)."""
from __future__ import annotations

import asyncio
import contextlib
import functools
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from itertools import pairwise
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from hefesto_dualsense4unix.core.led_control import player_led_pattern
from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from hefesto_dualsense4unix.core.evdev_reader import EvdevReader, EvdevSnapshot
    from hefesto_dualsense4unix.daemon.protocols import DaemonProtocol
    from hefesto_dualsense4unix.integrations.virtual_pad import VirtualPad

logger = get_logger(__name__)

EntradaDeFora = tuple[str, str | None, tuple[int, int] | None]

_CALIB_PRAZO_S = 2.0

ESPERA_PELA_ORDEM_S = 4.0
_PAD_A_CAMINHO_S = _CALIB_PRAZO_S + ESPERA_PELA_ORDEM_S + 4.0
_A_MESA_VALE_S = 5.0


def _texto_ou_none(valor: Any) -> str | None:
    """`str` não-vazia, ou None — blindagem de serialização do `state_full`.

    O payload roda a 10 Hz e termina em `json.dumps`; um vpad dublado por
    `MagicMock` devolveria um mock em `backend`/`mac`/`name` e derrubaria o
    servidor IPC. A mesma disciplina que o resto do `state_full` já aplica.
    """
    return valor if isinstance(valor, str) and valor else None


def _inteiro_ou_none(valor: Any) -> int | None:
    """`int` estrito (rejeita `bool` e mocks) — a mesma disciplina do texto."""
    return valor if isinstance(valor, int) and not isinstance(valor, bool) else None


def identidade_do_vpad(vpad: Any) -> dict[str, Any]:
    """O que um gamepad virtual sabe sobre si e nunca publicava (E2 do QUEM-É-QUEM-01).

    `{vpad_backend, vpad_uniq, vpad_nome, vpad_indice}`. Todas as leituras por
    `getattr` tipado: nada aqui exige um backend específico, e um vpad dublado
    por mock devolve `None` em vez de derrubar o `json.dumps` do `state_full`.

    - ``vpad_uniq`` é o MAC FORJADO que o vpad uhid VESTE (`UhidDualSense.mac`:
      o do aparelho, ou o do número quando não há identidade, e o seguinte deles
      quando outro vpad vivo já veste aquele — O-VPAD-DO-P1-NAO-REPETE-O-MAC-01)
      e que sai no `HID_UNIQ` do sysfs. É o único "nó" de um vpad uhid: nasce por
      `/dev/uhid`, sem ponteiro para /dev nem /sys. ``None`` no uinput, sem `uniq`.
    - ``vpad_indice`` é o inteiro que está DENTRO do nome do vpad, congelado
      quando aquele vpad nasceu.

      **FATO SUBSTITUÍDO — A-MESMA-LINGUA-01, 07/09/2026.** Esta linha dizia
      que ele era *"o `player_index` de ALOCAÇÃO"*, e era verdade até hoje: o
      nome nascia do índice do co-op enquanto o número publicado saía da fila
      de chegada, e os dois divergiam em 4 de 4 no ensaio. Agora o nome
      nasce da MESMA fila (:meth:`CoopManager.numero_para_o_nome`), então este
      campo é *o número da carta no instante do nascimento do vpad*.

      Ele continua existindo, e por um motivo que a cura não apaga: o nome não
      se corrige vivo (não há renomear em uhid nem em uinput), então a fila
      pode andar depois. Sem este campo, quem casasse `player == N` com
      `Hefesto P{N}` leria o dispositivo de OUTRO jogador.
    """
    return {
        "vpad_backend": _texto_ou_none(getattr(vpad, "backend", None)),
        "vpad_uniq": _texto_ou_none(getattr(vpad, "mac", None)),
        "vpad_nome": _texto_ou_none(getattr(vpad, "name", None)),
        "vpad_indice": _inteiro_ou_none(getattr(vpad, "player", None)),
    }


def _item_da_mesa(
    *,
    player: Any,
    uniq: str | None,
    is_primary: bool,
    vpad: Any,
    aguardando_grab: bool,
    apoiado_por: Sequence[str] = (),
) -> dict[str, Any]:
    """Um item de `CoopManager.mesa` — o contrato num lugar só.

    `apoiado_por` lista os controles que somam a entrada deles a este jogador; vazio, a chave
    não aparece.
    """
    numero = _inteiro_ou_none(player) or 0
    identidade = identidade_do_vpad(vpad)
    indice = identidade["vpad_indice"]
    apoios = {"apoiado_por": list(apoiado_por)} if apoiado_por else {}
    return {
        **apoios,
        "uniq": _texto_ou_none(uniq),
        "player": numero,
        "is_primary": bool(is_primary),
        **identidade,
        "aguardando_grab": bool(aguardando_grab),
        "nome_divergente": bool(indice is not None and numero and indice != numero),
    }


def calibration_cache(daemon: Any) -> dict[str, bytes]:
    """Cache de calibração 0x05 POR MAC, vivo no daemon (R-22)."""
    cache = getattr(daemon, "_calibration_by_uniq", None)
    if isinstance(cache, dict):
        return cache
    cache = {}
    with contextlib.suppress(Exception):
        daemon._calibration_by_uniq = cache
    return cache


_RELOGIO_DO_DE_FORA_TENTA_S = 10.0


@dataclass
class _SecondaryPlayer:
    """Um jogador secundário: o evdev de um controle físico + seu gamepad virtual."""

    identity: str
    evdev_path: str
    reader: EvdevReader
    player_index: int
    vpad: VirtualPad | None = None
    cedido_ao_primario: bool = False
    motion_reader: Any = None
    relogio_do_mudo: Any = None
    calou_pelo_relogio: bool = False
    a_espera: bool = False
    externo: bool = False
    no_p1: bool = False
    ralo_do_p1: Any = None


@dataclass
class _Apoio:
    """Um controle que apoia outro: o evdev dele soma ao do principal, sem pad nem número."""

    identity: str
    evdev_path: str
    reader: EvdevReader
    principal: str


@dataclass(frozen=True)
class PadEmVoo:
    """Um pad pedido ao fio do nascimento e ainda não instalado: o que a foto conta."""

    chave: str
    p1: bool
    mascara: str
    caminho: str | None
    permite_uhid: bool


class CoopManager:
    """Gerencia os jogadores secundários (P2+) do co-op local."""

    _fio_do_laco: int | None = None
    _ordem_pendente: bool = False
    _fila_do_nascimento: tuple[str, ...] = ()
    _nascendo: tuple[str, _SecondaryPlayer | None, Any] | None = None
    _instalando: tuple[str, _SecondaryPlayer | None, Any, Any] | None = None
    _p1_que_nasce: Any = None
    _descobrindo: bool = False
    _redescobrir: bool = False
    _pedido_dos_nos: tuple[bool, str | None] = (False, None)
    _nos_vistos: tuple[dict[str, Path], dict[str, EntradaDeFora]] | None = None
    _jogadores_em_falha: frozenset[tuple[str, str]] = frozenset()
    _apoios: dict[str, _Apoio] = MappingProxyType({})  # type: ignore[assignment]
    _apoios_pedidos: Mapping[str, str] = MappingProxyType({})
    _apoio_no_posto_tentado: tuple[str, str] | None = None

    def __init__(self, daemon: DaemonProtocol) -> None:
        self._daemon = daemon
        self._players: dict[str, _SecondaryPlayer] = {}
        from hefesto_dualsense4unix.core.evdev_reader import InputDirWatch

        self._watch = InputDirWatch()
        self._was_active = False
        self._leds_overridden = False
        self._camada_coop: dict[str, tuple[bool, bool, bool, bool, bool]] = {}
        self._retry_spawn = False
        self._calib_prazo: dict[str, float] = {}
        self._calib_sem_leitura: set[str] = set()
        self._backend_avisado: Any = None
        self._pronto_desde: dict[str, float] = {}
        self._mesa_do_jogo: dict[int, str] = {}
        self._recusas_do_numero: dict[str, tuple[Any, ...]] = {}
        self._pedidos_da_tela: frozenset[str] = frozenset()
        self._nascido_em: dict[str, int] = {}
        self._nascimentos = 0
        self._vpad_do_p1_visto: Any = None
        self._fio_do_laco: int | None = None
        self._ordem_pendente = False
        self._ultima_recriacao: tuple[Any, ...] | None = None
        self._ordem_travada = False
        self._p1_espera_o_jogo = False
        self._esconderijo: dict[str, bool | None] = {}
        self._hidraw_dos_externos: dict[str, str] = {}
        self._relogio_tentado_em: dict[str, float] = {}
        self._pares_de_fora: dict[str, tuple[int, int] | None] = {}
        self._apoios = {}
        self._apoios_pedidos = {}
        self._apoio_no_posto_tentado = None

    def should_be_active(self) -> bool:
        """True se o co-op deve estar ativo agora (flag + gamepad + 2+ controles)."""
        cfg = getattr(self._daemon, "config", None)
        if not bool(getattr(cfg, "coop_enabled", False)):
            return False
        return (
            getattr(self._daemon, "_gamepad_device", None) is not None
            or self._p1_que_nasce is not None
        )

    def player_count(self) -> int:
        """Total de jogadores ativos (P1 + secundários, incluindo pendentes)."""
        return 1 + len(self._players)

    def player_indexes(self) -> dict[str, int]:
        """MAC -> número do jogador que o JOGO vê (P1 no primário, P2+ nos demais)."""
        numeros = self.numeros_de_jogador()
        out: dict[str, int] = {}
        primary = self._primary_identity()
        if primary is not None and not primary.startswith("path:"):
            out[primary] = numeros.get(primary, 1)
        for mac, player in self._players.items():
            if player.vpad is not None and not mac.startswith("path:"):
                out[mac] = numeros.get(mac, player.player_index)
        return out

    def live_snapshots(self) -> dict[str, EvdevSnapshot]:
        """MAC -> snapshot AO VIVO de cada secundário promovido e de cada apoio (STATUS-01).

        É a fonte dos `inputs` por controle no estado completo e dos atalhos do PS: o nó está
        com `EVIOCGRAB`, e só por aqui se lê. O primário sai de `daemon._last_state`. Leitura
        pura (`EvdevReader.snapshot()` devolve uma cópia). Ficam fora o jogador pendente (`vpad
        is None`), a identidade `path:...` e o leitor cujo snapshot falhou.
        """
        out: dict[str, EvdevSnapshot] = {}
        leitores = [
            *((mac, p.reader) for mac, p in list(self._players.items())
              if p.vpad is not None and not self._espera(p)),
            *((mac, a.reader) for mac, a in list(self._apoios.items())),
        ]
        for mac, reader in leitores:
            if mac.startswith("path:"):
                continue
            try:
                out[mac] = reader.snapshot()
            except Exception as exc:
                logger.debug("coop_live_snapshot_falhou", identity=mac, err=str(exc))
        return out

    def mesa(self) -> list[dict[str, Any]]:
        """Um item por JOGADOR: QUAL controle físico alimenta QUAL vpad.

        QUEM-É-QUEM-01, entrega **E1** (sprint
        a sprint `QUEM-E-QUEM-01`).
        Até aqui o estado publicado dizia `coop.players: 4` — um NÚMERO. A
        pergunta de produto às 04:05 de 15/08/2026 — *"o vpad e o físico correspondem
        ao mesmo?"* — **não pôde ser lida do estado publicado**: foi paga
        apertando X em cada controle, quatro vezes, à mão (é o buraco que
        `scripts/ensaios/quem_e_quem.py` declara em voz alta: *"Nenhum arquivo
        de /sys carrega essa ligação"*).

        **A informação nunca precisou ser medida: existe aqui dentro por
        construção.** É este manager que cria o vpad de cada secundário a
        partir de um físico (`_spawn_player` → `_promote_player`), e o par
        `identity ↔ vpad` fica guardado em `_SecondaryPlayer`. O que faltava
        era publicá-lo — o defeito mais caro desta casa, "a casa sabe e o
        produto não faz", na sua forma mais barata de curar.

        **Isto é IDENTIFICAÇÃO INTERNA E DIAGNÓSTICO, não vocabulário de
        interface e não seleção de alvo — a distinção é DELIBERADA.** O alvo
        por MAC foi derrubado por decisão em 13/08/2026 como estratégia de produto
        (nenhuma aba escolhe controle por endereço, e nenhuma passa a
        escolher). O que esta lista responde é outra pergunta, a de quem
        depura: *o produto está mesmo ligando cada físico ao vpad que ele
        pensa?* A tela consome isto como DICA (tooltip) do card que a tela já lê,
        nunca como rótulo nem como seletor.

        O item, por jogador. Os dois primeiros campos repetem de propósito o
        NOME que ``controllers[]`` já usa para o mesmo fato — fato igual, nome
        igual, e quem lê casa as duas listas sem tabela de tradução:

        - ``uniq`` — o MAC do físico que alimenta este vpad, ou ``None`` quando
          a identidade é um fallback por path (não há como casar).
        - ``player`` — o número ÚNICO da mesa, de `numeros_de_jogador()`, a
          MESMA função que decide o desenho da lâmpada e o rótulo do card
          (MESA-CHEIA-12). Ler `player_index` cru aqui cruzaria os fios: ele é
          o índice de ALOCAÇÃO do vpad, e as duas ordens só coincidem por sorte.
        - ``is_primary`` — este é o P1 (vpad `daemon._gamepad_device`). Mesmo
          fato, mesmo nome que ``controllers[].is_primary``.
        - ``vpad_backend`` / ``vpad_uniq`` / ``vpad_nome`` / ``vpad_indice`` —
          a identidade do gamepad virtual, de `identidade_do_vpad` (a mesma
          função que a E2 usa no ``per_vpad``, para que as duas listas nunca
          descrevam o mesmo vpad de dois jeitos).
        - ``aguardando_grab`` — jogador registrado SEM vpad, esperando o
          EVIOCGRAB confirmar (BUG-COOP-GRAB-PENDING-VPAD-01). Sai na lista de
          propósito: o físico já está na mesa, e o desequilíbrio é o fato.
        - ``nome_divergente`` — a **E3**: `True` quando o ``player`` publicado
          e o ``vpad_indice`` que está DENTRO do nome do vpad diferem.

          **O QUE ELE SIGNIFICA MUDOU EM 07/09/2026 (A-MESMA-LINGUA-01), e a
          diferença é o ponto inteiro.** Até hoje ele dizia *"estes dois
          inteiros vêm de espaços de numeração diferentes"* — e por isso ficava
          `True` para sempre, nos quatro controles do ensaio, sem que nada
          jamais o apagasse. Agora o nome NASCE do número da carta
          (:meth:`CoopManager.numero_para_o_nome`), então o normal é `False` e
          o alarme passa a dizer uma coisa só, verificável e temporária: *a
          fila andou depois que este vpad nasceu.*

          O aviso continua sendo obrigatório porque a cura não alcança o
          depois: o nome vai no `UHID_CREATE2`/`UI_DEV_SETUP` e o kernel não
          tem operação de renomear — corrigi-lo ao vivo seria derrubar e
          recriar o nó, e o jogo veria um gamepad desconectando no meio da
          partida. Sem o aviso, casar ``player == N`` com ``Hefesto P{N}``
          leria o dispositivo de outro jogador — medição confiante e errada, a
          armadilha nº 1 daqui.

        PRIVACIDADE — o MAC do físico vai INTEIRO, e o porquê está escrito
        aqui para não ser reaberto. (1) Não é exposição nova: o mesmo endereço
        já viaja no `state_full` desde a FEAT-STATE-PER-CONTROLLER-01, em
        ``controllers[].uniq``; publicar um MAC mascarado AQUI criaria um
        segundo endereço, incapaz de casar com o primeiro, e a GUI (que casa
        card↔vpad por `uniq`) não teria como usar a lista — a cura nasceria
        morta. (2) O `state_full` só trafega no socket LOCAL do usuário
        (`ipc_server`), sob permissão de usuário. (3) A regra dura da casa é
        *"nada de MAC real em ARQUIVO VERSIONADO"*, e nenhum caminho leva
        daqui a um: o que o repositório guarda são os ensaios e os testes, e
        os dois só conhecem as faixas forjadas (`02:fe`, `aa:bb:cc`,
        `e8:47:3a`) — `scripts/check_anonymity.sh` é o portão que reprova o
        contrário. O ``vpad_uniq``, esse, é forjado por construção e não
        identifica hardware nenhum.

        Com o co-op DESLIGADO a lista tem um item só, e isso é a verdade e não
        uma amputação: fora do co-op o INPUT vem só do primário (ver o
        cabeçalho deste módulo), então nenhum outro físico alimenta vpad
        nenhum. Um item por físico ali diria o contrário.
        """
        numeros = self.numeros_de_jogador()
        itens: list[dict[str, Any]] = []
        primary = self._primary_identity()
        if primary is not None:
            itens.append(
                _item_da_mesa(
                    player=numeros.get(primary, 1),
                    uniq=None if primary.startswith("path:") else primary,
                    is_primary=True,
                    vpad=getattr(self._daemon, "_gamepad_device", None),
                    aguardando_grab=False,
                    apoiado_por=self._apoiados_por(primary),
                )
            )
        for mac, jogador in self._players.items():
            itens.append(
                _item_da_mesa(
                    player=numeros.get(mac, jogador.player_index),
                    uniq=None if mac.startswith("path:") else mac,
                    is_primary=False,
                    vpad=jogador.vpad,
                    aguardando_grab=jogador.vpad is None,
                    apoiado_por=self._apoiados_por(mac),
                )
            )
        return itens

    def _primary_evdev_path(self) -> str | None:
        ev = getattr(getattr(self._daemon, "controller", None), "_evdev", None)
        path = getattr(ev, "_device_path", None)
        return str(path) if path is not None else None

    def _primary_identity(self) -> str | None:
        """Identidade (MAC) do primário; fallback por path do reader."""
        ctrl = getattr(self._daemon, "controller", None)
        uniq = getattr(ctrl, "primary_uniq", None)
        if uniq:
            return str(uniq)
        path = self._primary_evdev_path()
        return f"path:{path}" if path else None


    def _garantir_aviso_de_primario(self) -> None:
        """Pendura o aviso de troca de primário no backend. Idempotente."""
        ctrl = getattr(self._daemon, "controller", None)
        if ctrl is None or ctrl is self._backend_avisado:
            return
        fn = getattr(ctrl, "set_primary_change_observer", None)
        if not callable(fn):
            self._backend_avisado = ctrl
            logger.debug("coop_aviso_de_primario_indisponivel")
            return
        fn(self.ceder_ao_primario)
        self._backend_avisado = ctrl
        self._pendurar_a_espera_do_posto(ctrl)

    def ceder_ao_primario(self, anterior: str | None, novo: str | None) -> None:
        """O controle `novo` virou o primário — solte-o AGORA, antes do retarget."""
        if novo is None:
            return
        _largar_o_p1_do_de_fora(self)
        if novo in self._apoios:
            self._fechar_o_apoio(novo, devolver=False)
            self._retry_spawn = True
        player = self._players.get(novo)
        if player is None or player.cedido_ao_primario:
            return
        player.cedido_ao_primario = True
        with contextlib.suppress(Exception):
            player.reader.set_grab(False)
        self._calar_o_motor_que_o_pad_deixou(novo, player)
        self._retry_spawn = True
        logger.info(
            "coop_player_cedido_ao_primario",
            identity=novo, anterior=anterior,
            **self._numero_e_indice(player),
        )

    def _calar_o_motor_que_o_pad_deixou(self, identity: str, player: Any) -> None:
        """Na cessão, antes do retarget: o motor que o pad do cedido deixou ligado para.

        Depois da troca o pad dele não fala mais com o aparelho, e o zero do jogo
        cairia no descarte; sem este, o motor ficaria preso até o pad 1 escrever.
        """
        if identity.startswith("path:"):
            return
        ultimo = getattr(player.vpad, "ff_last_sent", (0, 0))
        if not isinstance(ultimo, tuple) or tuple(ultimo) == (0, 0):
            return
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import apply_game_rumble

        with contextlib.suppress(Exception):
            apply_game_rumble(self._daemon, 0, 0, target_uniq=identity, vpad=player.vpad)

    def _recolher_os_cedidos(self) -> None:
        """Desmonta, no poll loop, os jogadores que cederam o controle ao P1.

        O pad do cedido sai sem nada apertado: a leitura dele já é do pad do P1.
        """
        for identity in [
            mac for mac, p in self._players.items() if p.cedido_ao_primario
        ]:
            if not getattr(self._players[identity], "no_p1", False):
                _soltar_o_pad(self._players[identity].vpad)
            self._isolar("cedido", identity, functools.partial(self._teardown_player, identity))

    def _isolar(self, passo: str, identity: str, fn: Callable[[], Any]) -> None:
        """Um jogador que levanta não leva os outros: a pilha vai ao diário uma vez por episódio."""
        chave = (passo, identity)
        try:
            fn()
        except Exception as exc:
            if chave not in self._jogadores_em_falha:
                self._jogadores_em_falha = self._jogadores_em_falha | {chave}
                logger.warning(
                    "coop_jogador_falhou", passo=passo, identity=identity, err=str(exc),
                    exc_info=exc,
                )
            return
        if chave in self._jogadores_em_falha:
            self._jogadores_em_falha = self._jogadores_em_falha - {chave}


    def sync(
        self, *, force: bool = False, origem: str | None = None,
        nos: tuple[dict[str, Path], dict[str, EntradaDeFora]] | None = None,
    ) -> None:
        """Reconcilia os secundários com os controles plugados. Idempotente.

        A descoberta abre e fecha todo nó de ``/dev/input``: no fio do laço a volta corre em fio
        próprio, e este `sync` renasce com ``nos`` quando a resposta chega. O pedido forçado anda
        na hora sobre os nós já vistos, e a volta confere depois.
        """
        self._garantir_aviso_de_primario()
        self._o_prazo_do_lugar_guardado_espera_o_jogo()
        if not self.should_be_active():
            self._was_active = False
            self._nos_vistos = None
            self._publicar_a_mesa(None, ativa=False)
            if self._players or self._leds_overridden:
                self.disable()
            return

        from hefesto_dualsense4unix.daemon.subsystems.gamepad import vpad_vivo

        activated = not self._was_active
        self._was_active = True
        self._arrumar_a_mesa_antes_da_ordem()
        self._promote_pending()
        self._adotar_o_numero_do_jogo()
        self._corrigir_a_ordem()
        self._seguir_os_apoios_declarados()
        retry_needed = self._retry_spawn
        self._retry_spawn = False
        grab_degraded = any(
            p.reader.grab_state == "failed" for p in self._players.values()
        )
        vpad_morto = any(
            p.vpad is not None and not vpad_vivo(p.vpad)
            for p in self._players.values()
        )
        if not (
            self._watch.poll()
            or activated
            or grab_degraded
            or vpad_morto
            or retry_needed
            or force
            or nos is not None
        ):
            self._publicar_a_mesa(None)
            self._repintar_se_o_numero_mudou()
            return
        primary = self._primary_identity()
        if _o_posto_espera_o_mac(self, primary):
            self._seguir_o_p1_emprestado(False)
            logger.debug("coop_sync_defer_primary_sem_mac", primary=primary)
            self._retry_spawn = True
            return
        achados = nos if nos is not None else self._nos_de_agora(force, origem)
        if achados is None:
            self._publicar_a_mesa(None)
            self._repintar_se_o_numero_mudou()
            return
        self._nos_vistos = achados
        vistos = achados[0]
        sozinho = not vistos and not _a_mesa_tem_dualsense(self)
        self._seguir_o_p1_emprestado(sozinho)
        if not sozinho and _o_posto_sem_mac(self, primary):
            logger.debug("coop_sync_defer_primary_sem_mac", primary=primary)
            self._retry_spawn = True
            return
        want = {mac: str(path) for mac, path in vistos.items() if mac != primary}
        dualsenses = set(want)
        externos = self._externos_escondidos(achados[1])
        want.update(externos)
        if self._o_principal_toma_o_posto_do_apoio(primary, dualsenses):
            return
        efetivos = self._apoios_efetivos(primary, dualsenses, want)
        for mac in efetivos:
            want.pop(mac, None)
        self._fechar_os_apoios_que_sairam(efetivos, vistos)
        desired_flavor = self._flavor()
        desired_caminho = self._caminho()
        desired_roupa = self._roupa() if self._players else None

        mascara_espera = origem if force else "coop_tique"
        for mac in list(self._players):
            self._isolar("sync", mac, functools.partial(
                self._reconciliar_o_jogador, mac, want.get(mac), desired_flavor,
                desired_caminho, desired_roupa, mascara_espera,
            ))

        self._abrir_os_apoios_que_entraram(efetivos, vistos)

        for mac in self._na_ordem_da_carta(want):
            if mac not in self._players:
                self._isolar("nascer", mac, functools.partial(
                    self._spawn_player,
                    mac,
                    want[mac],
                    externo=mac in externos,
                    no_p1=sozinho and mac in externos and self._o_p1_esta_livre(),
                ))
        self._sentar_o_de_fora_no_p1(sozinho)
        self._publicar_a_mesa({*dualsenses, *([primary] if primary else [])})

        self._apply_coop_player_leds()

    def _seguir_os_apoios_declarados(self) -> None:
        """O par declarado mudou (a tela gravou): o `sync` seguinte refaz a mesa."""
        from hefesto_dualsense4unix.utils.maquina import apoios_declarados

        maquina = getattr(self._daemon, "_maquina", None)
        try:
            pedidos = apoios_declarados(maquina)
        except Exception as exc:
            logger.debug("coop_apoios_declarados_falhou", err=str(exc))
            return
        if pedidos != self._apoios_pedidos:
            self._apoios_pedidos = pedidos
            self._retry_spawn = True

    def _o_principal_toma_o_posto_do_apoio(
        self, primary: str | None, dualsenses: set[str]
    ) -> bool:
        """O apoio sentado no posto do P1 troca de número com o principal dele, presente.

        A fila segue a ordem de chegada da sessão: o apoio ligado antes senta no P1 e o par
        dormiria, com o principal num jogador próprio. A troca é a do gesto da tela
        (`identity.number.set`): o principal toma o número do apoio, o posto o segue, e o `sync`
        seguinte abre o apoio. Uma tentativa por par enquanto ele dorme, só no fio do laço; o
        principal que não é DualSense não troca (o posto é de um DualSense). True = trocou, e
        este `sync` para: o seguinte já vê o principal no posto.
        """
        from hefesto_dualsense4unix.utils.maquina import chave_do_controle

        if primary is None or primary.startswith("path:") or not self._no_fio_do_laco():
            return False
        chave_principal = self._apoios_pedidos.get(chave_do_controle(primary) or "")
        principal = next(
            (m for m in sorted(dualsenses) if chave_do_controle(m) == chave_principal), None
        ) if chave_principal else None
        if principal is None:
            self._apoio_no_posto_tentado = None
            return False
        if self._apoio_no_posto_tentado == (primary, principal):
            return False
        self._apoio_no_posto_tentado = (primary, principal)
        registro = getattr(self._daemon, "identity_registry", None)
        numero_de = getattr(registro, "slot_for", None)
        if not callable(numero_de):
            return False
        from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin, _norm_uniq

        try:
            numero = numero_de(primary, assign=False)
            if not isinstance(numero, int) or isinstance(numero, bool) or numero < 1:
                return False
            trocados = IpcHandlersMixin._set_number_locked(
                registro,
                getattr(self._daemon, "external_registry", None),
                _norm_uniq(principal) or principal,
                numero,
            )
        except Exception as exc:
            logger.warning("coop_apoio_nao_cedeu_o_posto", apoio=_rotulo(primary),
                           principal=_rotulo(principal), err=type(exc).__name__)
            return False
        logger.info("coop_apoio_cedeu_o_posto", apoio=_rotulo(primary),
                    principal=_rotulo(principal), numero=numero)
        if trocados:
            self.o_numero_pedido_pela_tela(tuple(trocados))
        self._retry_spawn = True
        return True

    def _apoios_efetivos(
        self, primary: str | None, dualsenses: set[str], want: Mapping[str, str]
    ) -> dict[str, str]:
        """`{apoio: principal}` das identidades que valem agora.

        Vale o par cujo apoio é um DualSense que não é o primário e cujo principal está na
        mesa (o primário ou outro controle). Sem principal presente, o apoio volta a ser jogador.
        """
        from hefesto_dualsense4unix.utils.maquina import chave_do_controle

        por_chave: dict[str, str] = {}
        for mac in (*([primary] if primary else []), *want):
            chave = chave_do_controle(mac)
            if chave is not None:
                por_chave.setdefault(chave, mac)
        efetivos: dict[str, str] = {}
        for chave_apoio, chave_principal in self._apoios_pedidos.items():
            apoio = por_chave.get(chave_apoio)
            principal = por_chave.get(chave_principal)
            if apoio is None or principal is None or apoio == primary or apoio not in dualsenses:
                continue
            efetivos[apoio] = principal
        return efetivos

    def _fechar_os_apoios_que_sairam(
        self, efetivos: Mapping[str, str], vistos: Mapping[str, Path]
    ) -> None:
        """Quem deixou de apoiar devolve o evdev antes de o `sync` recriar o jogador dele."""
        for mac in list(self._apoios):
            apoio = self._apoios[mac]
            caminho = vistos.get(mac)
            if mac not in efetivos or caminho is None or str(caminho) != apoio.evdev_path:
                self._fechar_o_apoio(mac)
            elif apoio.principal != efetivos[mac]:
                apoio.principal = efetivos[mac]

    def _abrir_os_apoios_que_entraram(
        self, efetivos: Mapping[str, str], vistos: Mapping[str, Path]
    ) -> None:
        """Quem passou a apoiar abre o leitor depois de o jogador antigo dele descer."""
        for mac, principal in efetivos.items():
            if mac not in self._apoios and mac not in self._players:
                self._isolar("apoiar", mac, functools.partial(
                    self._abrir_o_apoio, mac, str(vistos[mac]), principal))

    def _abrir_o_apoio(self, identity: str, path: str, principal: str) -> None:
        """O evdev do apoio é pego (o jogo não o vê) e o hidraw dele sai do jogo."""
        from hefesto_dualsense4unix.core.evdev_reader import EvdevReader

        reader = EvdevReader(device_path=Path(path), target_uniq=identity)
        if not reader.start():
            logger.debug("coop_apoio_reader_indisponivel", identity=identity, evdev=path)
            self._retry_spawn = True
            return
        if not reader.set_grab(True):
            logger.warning("coop_apoio_grab_recusado", identity=identity, evdev=path)
            reader.stop()
            self._retry_spawn = True
            return
        self._apoios[identity] = _Apoio(identity, path, reader, principal)
        self._esconder_o_hidraw(identity)
        logger.info("coop_apoio_aberto", identity=identity, apoios=len(self._apoios))

    def _fechar_o_apoio(self, identity: str, *, devolver: bool = True) -> None:
        apoio = self._apoios.pop(identity, None)
        if apoio is None:
            return
        if devolver:
            self._broker_restore_player(identity)
        try:
            apoio.reader.set_grab(False)
            apoio.reader.stop()
        except Exception as exc:
            logger.warning("coop_apoio_nao_fechou_limpo", identity=identity, err=str(exc))
        logger.info("coop_apoio_fechado", identity=identity, apoios=len(self._apoios))

    def snapshots_dos_apoios(self, principal: object) -> list[EvdevSnapshot]:
        """A leitura de cada controle que apoia `principal`; o que falha na leitura fica de fora.

        O gesto do PS que o apoio segura é dele: os membros do combo e o eixo do gesto saem
        pela trava do próprio apoio antes da soma, como saem do jogador que tem pad.
        """
        saida: list[EvdevSnapshot] = []
        for apoio in list(self._apoios.values()):
            if apoio.principal != principal:
                continue
            try:
                snap = apoio.reader.snapshot()
                com_o_ps = frozenset(snap.buttons_pressed)
                l2, r2 = sem_o_eixo_do_gesto(
                    self._daemon, apoio.identity, com_o_ps, (snap.l2_raw, snap.r2_raw),
                    snap.l2_raw, snap.r2_raw,
                )
                saida.append(replace(
                    snap, buttons_pressed=sem_o_gesto_do_ps(self._daemon, apoio.identity, com_o_ps),
                    l2_raw=l2, r2_raw=r2,
                ))
            except Exception as exc:
                logger.debug("coop_apoio_snapshot_falhou", identity=apoio.identity, err=str(exc))
        return saida

    def _apoiados_por(self, identity: str | None) -> list[str]:
        return sorted(a.identity for a in self._apoios.values() if a.principal == identity)

    def _com_os_apoios(self, identity: str, snap: EvdevSnapshot) -> EvdevSnapshot:
        apoios = self.snapshots_dos_apoios(identity)
        return somar_os_apoios_no_snapshot(snap, apoios) if apoios else snap

    def _reconciliar_o_jogador(
        self, mac: str, caminho: str | None, desired_flavor: Any, desired_caminho: Any,
        desired_roupa: Any, mascara_espera: str | None,
    ) -> None:
        """Derruba, recria ou troca a roupa de UM jogador do `sync` pelo que a mesa pede agora."""
        from hefesto_dualsense4unix.daemon.subsystems.external_mask import (
            mascara_efetiva,
            vpad_ficou_para_tras,
        )
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import vpad_vivo
        from hefesto_dualsense4unix.integrations.virtual_pad import a_roupa_mudou

        player = self._players[mac]
        if self._segura_ou_espera_no_lugar(player, caminho):
            return
        proprio = None if player.no_p1 else player.vpad
        if caminho is None:
            self._teardown_player(mac)
        elif player.evdev_path != caminho:
            logger.info(
                "coop_player_node_changed",
                identity=mac,
                old=player.evdev_path,
                new=caminho,
            )
            self._teardown_player(mac)
        elif player.reader.grab_state == "failed":
            logger.warning("coop_player_grab_failed_retry", identity=mac)
            self._teardown_player(mac)
        elif proprio is not None and not vpad_vivo(proprio):
            logger.warning("coop_player_vpad_morto_respawn", identity=mac)
            self._teardown_player(mac)
        elif proprio is not None and vpad_ficou_para_tras(
            getattr(proprio, "flavor", None),
            mac,
            desired_flavor,
            vpad=proprio,
            caminho=desired_caminho,
        ):
            if self._a_mascara_espera_o_jogo(mac, mascara_espera):
                return
            logger.info(
                "coop_player_flavor_changed",
                identity=mac,
                old=getattr(player.vpad, "flavor", None),
                new=mascara_efetiva(mac, desired_flavor),
            )
            self._teardown_player(mac)
        elif proprio is not None and a_roupa_mudou(proprio, desired_roupa):
            if self._a_mascara_espera_o_jogo(mac, mascara_espera):
                return
            self._trocar_a_roupa(mac)

    def _nos_de_agora(
        self, force: bool, origem: str | None
    ) -> tuple[dict[str, Path], dict[str, EntradaDeFora]] | None:
        """Os nós da mesa agora; ``None`` quando a resposta só vem da descoberta em fio próprio."""
        try:
            laco = asyncio.get_running_loop()
        except RuntimeError:
            return descobrir_os_nos()
        self._pedido_dos_nos = (force or self._pedido_dos_nos[0], origem or self._pedido_dos_nos[1])
        if self._descobrindo:
            self._redescobrir = True
        else:
            self._descobrindo = True
            threading.Thread(
                target=self._descobrir, args=(laco,), name="hefesto-nos-do-coop", daemon=True
            ).start()
        return self._nos_vistos if force else None

    def _descobrir(self, laco: asyncio.AbstractEventLoop) -> None:
        """A volta da descoberta, fora do laço; o pedido feito durante a volta a refaz."""
        nos: tuple[dict[str, Path], dict[str, EntradaDeFora]] | None = None
        try:
            while True:
                self._redescobrir = False
                nos = descobrir_os_nos()
                if not self._redescobrir:
                    break
        except Exception as exc:
            nos = None
            logger.warning("coop_descoberta_falhou", err=str(exc))
        try:
            laco.call_soon_threadsafe(self._os_nos_chegaram, nos)
        except RuntimeError:
            self._descobrindo = False

    def _os_nos_chegaram(
        self, nos: tuple[dict[str, Path], dict[str, EntradaDeFora]] | None
    ) -> None:
        """A descoberta voltou ao laço: o `sync` que a pediu anda agora. Nunca levanta."""
        self._descobrindo = False
        force, origem = self._pedido_dos_nos
        self._pedido_dos_nos = (False, None)
        if nos is None:
            self._retry_spawn = True
            return
        try:
            self.sync(force=force, origem=origem, nos=nos)
        except Exception as exc:
            logger.warning("coop_sync_da_descoberta_falhou", err=str(exc))

    def _adotar_o_numero_do_jogo(self) -> None:
        """O número que o jogo escreveu nas lâmpadas de um pad passa a ser o do Hefesto.

        O Hefesto troca o número do aparelho com quem tinha o do jogo, e o lugar dele na
        mesa do jogo troca junto: nenhum pad renasce com o jogo aberto. Só com o jogo na
        autoridade, só no fio do laço e só entre jogadores do co-op (o P1 não troca por
        aqui). A recusa se diz uma vez por mudança (`_a_recusa_e_nova`).
        """
        marcas = getattr(self._daemon, "_numero_que_o_jogo_escreveu", None)
        self._esquecer_as_recusas(marcas)
        if not self._jogo_com_a_autoridade():
            self._pedidos_da_tela = frozenset()
            return
        if not self._no_fio_do_laco():
            return
        registro = getattr(self._daemon, "identity_registry", None)
        numero_de = getattr(registro, "slot_for", None)
        if not isinstance(marcas, dict) or not callable(numero_de):
            return
        por_chave = {_so_hex(c): c for c in self._players if not c.startswith("path:")}
        trocou = False
        for alvo_bruto, marca in sorted(dict(marcas).items()):
            jogo = marca[0] if isinstance(marca, tuple) and marca else None
            alvo = por_chave.get(_so_hex(str(alvo_bruto)))
            if alvo is None or not isinstance(jogo, int) or isinstance(jogo, bool) or jogo < 1:
                continue
            if self._trocar_pelo_numero_do_jogo(alvo, jogo, numero_de):
                trocou = True
        if not trocou:
            return
        soltar = getattr(registro, "liberar_as_lampadas", None)
        if callable(soltar):
            with contextlib.suppress(Exception):
                soltar()
        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.daemon.connection import (
                armar_gatilho_da_cor_por_evento,
            )

            armar_gatilho_da_cor_por_evento(self._daemon, "o_numero_do_jogo_adotado")
        self._apply_coop_player_leds()

    def _trocar_pelo_numero_do_jogo(
        self, alvo: str, jogo: int, numero_de: Callable[..., Any]
    ) -> bool:
        """Uma troca de :meth:`_adotar_o_numero_do_jogo`. True = o registro mudou."""
        def numero(chave: str) -> int | None:
            with contextlib.suppress(Exception):
                bruto = numero_de(chave, assign=False)
                if isinstance(bruto, int) and not isinstance(bruto, bool) and bruto >= 1:
                    return bruto
            return None

        atual = numero(alvo)
        if atual == jogo:
            self._recusas_do_numero.pop(alvo, None)
        if atual is None or atual == jogo:
            return False
        dono = next((c for c in self._players if c != alvo and numero(c) == jogo), None)
        ocupante = self._mesa_do_jogo.get(jogo - 1)
        pedidos = self._pedidos_da_tela
        if _so_hex(alvo) in pedidos or (dono is not None and _so_hex(dono) in pedidos):
            if self._a_recusa_e_nova(alvo, (jogo, atual, "pedido_da_tela")):
                logger.info(
                    "o_numero_do_jogo_nao_trocou",
                    alvo=_rotulo(alvo), jogo=jogo, hefesto=atual, motivo="pedido_da_tela",
                )
            return False
        if dono is None or ocupante == _CHAVE_DO_P1 or self._players[alvo].vpad is None:
            motivo = "o_p1" if ocupante == _CHAVE_DO_P1 else "sem_par_no_coop"
            if self._a_recusa_e_nova(alvo, (jogo, atual, motivo)):
                logger.info(
                    "o_numero_do_jogo_nao_trocou",
                    alvo=_rotulo(alvo), jogo=jogo, hefesto=atual, motivo=motivo,
                )
            return False
        from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin, _norm_uniq

        try:
            IpcHandlersMixin._set_number_locked(
                getattr(self._daemon, "identity_registry", None),
                getattr(self._daemon, "external_registry", None),
                _norm_uniq(alvo) or alvo,
                jogo,
            )
        except Exception as exc:
            if self._a_recusa_e_nova(alvo, (jogo, atual, type(exc).__name__)):
                logger.warning("o_numero_do_jogo_nao_trocou", alvo=_rotulo(alvo), jogo=jogo,
                               err=type(exc).__name__)
            return False
        self._recusas_do_numero.pop(alvo, None)
        lugar_do_alvo = next((lg for lg, c in self._mesa_do_jogo.items() if c == alvo), None)
        self._mesa_do_jogo[jogo - 1] = alvo
        if lugar_do_alvo is not None and lugar_do_alvo != jogo - 1:
            if ocupante is not None:
                self._mesa_do_jogo[lugar_do_alvo] = ocupante
            else:
                del self._mesa_do_jogo[lugar_do_alvo]
        logger.info("o_numero_do_jogo_adotado", alvo=_rotulo(alvo), jogo=jogo, hefesto=atual,
                    trocou_com=_rotulo(dono))
        return True

    def o_numero_pedido_pela_tela(self, chaves: Iterable[str]) -> frozenset[str]:
        """O número pedido pela tela vence o que o jogo escreveu nas lâmpadas até o jogo fechar.

        D-2311-O-NUMERO-DO-JOGADOR-TROCA-PELA-TELA-COM-O-JOGO-ABERTO. Devolve as chaves que
        entraram agora, para quem pediu desfazer só as suas (`esquecer_o_pedido_da_tela`). O posto
        do P1 segue o pedido na hora (`seguir_o_numero_pedido` do backend).
        """
        pedidas = frozenset(h for h in (_so_hex(str(c)) for c in chaves) if h)
        novas = pedidas - self._pedidos_da_tela
        self._pedidos_da_tela = self._pedidos_da_tela | novas
        self._o_posto_segue_o_pedido(pedidas)
        return novas

    def _o_posto_segue_o_pedido(self, chaves: frozenset[str]) -> None:
        """O primário se reelege pela carta que a tela pediu, sem esperar o tique. Nunca levanta."""
        seguir = getattr(getattr(self._daemon, "controller", None), "seguir_o_numero_pedido", None)
        if not chaves or not callable(seguir):
            return
        self._garantir_aviso_de_primario()
        try:
            seguir(chaves)
        except Exception as exc:
            logger.warning("o_posto_nao_seguiu_o_pedido", err=str(exc))

    def esquecer_o_pedido_da_tela(self, chaves: Iterable[str]) -> None:
        """O pedido recusado não segura o número do jogo."""
        self._pedidos_da_tela = self._pedidos_da_tela - frozenset(chaves)

    def _a_recusa_e_nova(self, alvo: str, recusa: tuple[Any, ...]) -> bool:
        """A recusa do número do jogo difere da última dita deste controle? Guarda-a."""
        if self._recusas_do_numero.get(alvo) == recusa:
            return False
        self._recusas_do_numero[alvo] = recusa
        return True

    def _esquecer_as_recusas(self, marcas: Any) -> None:
        """A recusa de quem saiu da mesa ou largou a marca do jogo volta a se poder dizer."""
        if not self._recusas_do_numero:
            return
        vivas = {_so_hex(str(alvo)) for alvo in marcas} if isinstance(marcas, dict) else set()
        for alvo in list(self._recusas_do_numero):
            if alvo not in self._players or _so_hex(alvo) not in vivas:
                del self._recusas_do_numero[alvo]

    @staticmethod
    def _publicar_a_mesa(vistos: Iterable[str] | None, *, ativa: bool = True) -> None:
        """O retrato da mesa para o som: quem o co-op já viu (``None`` = o mesmo de antes).

        O controle que entra com o jogo aberto aparece no sysfs antes do
        ``sync`` (até 2 s); o som espera pela porta dele enquanto o co-op, no
        ar, ainda não o viu (``pad_usb.a_ancora_ou_a_espera``).
        """
        from hefesto_dualsense4unix.integrations import pad_usb

        if ativa:
            pad_usb.a_mesa_viu(vistos, _A_MESA_VALE_S)
        else:
            pad_usb.a_mesa_saiu()

    def _a_mascara_espera_o_jogo(self, mac: str, origem: str | None) -> bool:
        """O pad deste secundário, que ficou para trás da máscara, espera o jogo?

        Pergunta ao dono da trava (`gamepad._recriacao_bloqueada_por_jogo`).
        ``origem`` ``None`` é o ciclo forçado por quem já perguntou: não espera.
        """
        if origem is None:
            return False
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
            _recriacao_bloqueada_por_jogo,
        )

        return _recriacao_bloqueada_por_jogo(
            self._daemon, origin=origem, motivo=f"mascara_do_secundario:{_rotulo(mac)}"
        )

    def _segura_na_troca_de_transporte(
        self, player: _SecondaryPlayer, no_de_agora: str | None
    ) -> bool:
        """O jogador que está TROCANDO de transporte fica com o vpad. Devolve se segurou."""
        if no_de_agora is not None and no_de_agora == player.evdev_path:
            return False
        pergunta = getattr(
            getattr(self._daemon, "controller", None), "em_troca_de_transporte", None
        )
        if not callable(pergunta):
            return False
        try:
            em_troca = bool(pergunta(player.identity))
        except Exception as exc:
            logger.debug("coop_troca_de_transporte_pergunta_falhou", err=str(exc))
            return False
        if not em_troca:
            return False
        if no_de_agora is None:
            logger.debug("coop_player_segura_na_troca", identity=player.identity)
            self._retry_spawn = True
            return True
        logger.info(
            "coop_player_reapontado_na_troca",
            identity=player.identity,
            old=player.evdev_path,
            new=no_de_agora,
        )
        player.evdev_path = no_de_agora
        with contextlib.suppress(Exception):
            player.reader.request_reopen("troca_de_transporte")
        self._broker_hide_player(player)
        return True


    def algum_boneco_ficou_para_tras(self) -> bool:
        """Algum secundário veste máscara, canal ou roupa diferente da efetiva de agora?"""
        from hefesto_dualsense4unix.daemon.subsystems.external_mask import (
            vpad_ficou_para_tras,
        )
        from hefesto_dualsense4unix.integrations.virtual_pad import a_roupa_mudou

        jogadores = list(self._players.items())
        if not jogadores:
            return False
        flavor = self._flavor()
        caminho = self._caminho()
        roupa = self._roupa()
        return any(
            player.vpad is not None
            and (
                vpad_ficou_para_tras(
                    getattr(player.vpad, "flavor", None),
                    mac,
                    flavor,
                    vpad=player.vpad,
                    caminho=caminho,
                )
                or a_roupa_mudou(player.vpad, roupa)
            )
            for mac, player in jogadores
        )

    def _roupa(self) -> int:
        """A roupa que o pad do secundário veste agora: a mesma pergunta do P1."""
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import a_roupa_que_o_pad_veste

        return a_roupa_que_o_pad_veste(self._daemon)

    def _trocar_a_roupa(self, chave: str) -> None:
        """Derruba SÓ o pad de `chave` e o pede de novo, na roupa de agora.

        O físico segue preso e escondido (`_derrubar_para_renascer`): trocar de
        roupa não é trocar de controle, e o jogador não fica um instante sem dono.
        """
        jogador = self._players.get(chave)
        if jogador is None or jogador.vpad is None:
            return
        logger.info(
            "coop_player_roupa_trocada",
            identity=chave,
            veste=f"{self._roupa():04x}",
            **self._numero_e_indice(jogador),
        )
        self._derrubar_para_renascer(chave)
        jogador = self._players.get(chave)
        if jogador is not None and jogador.vpad is None:
            self._promote_player(jogador)

    def vestir_a_roupa(self) -> list[str]:
        """Todo secundário que veste outra roupa renasce vestido, em sequência, na ordem da carta.

        A porta do `gamepad.vestir_a_roupa`, que já perguntou a trava. Devolve
        as identidades dos que vestem a roupa de agora ao final.
        """
        from hefesto_dualsense4unix.integrations.virtual_pad import a_roupa_mudou

        roupa = self._roupa()
        atrasados = [
            chave for chave, jogador in self._players.items()
            if jogador.vpad is not None and a_roupa_mudou(jogador.vpad, roupa)
        ]
        for chave in self._na_ordem_da_carta(atrasados):
            self._trocar_a_roupa(chave)
        return [
            chave for chave, jogador in self._players.items()
            if jogador.vpad is not None and not a_roupa_mudou(jogador.vpad, roupa)
        ]

    def _flavor(self) -> str:
        from hefesto_dualsense4unix.integrations.uinput_gamepad import normalize_flavor

        cfg = getattr(self._daemon, "config", None)
        return normalize_flavor(getattr(cfg, "gamepad_flavor", None))

    def _caminho(self) -> str | None:
        """O caminho escolhido (MODO-DE-CONEXAO-01), ou ``None`` = ninguém escolheu.

        O-CAMINHO-NAO-VAZA-01 (17/09/2026) — ESTA LINHA NÃO MUDOU, e a razão
        está aqui porque a leva chegou querendo mudá-la. O vazamento que levava
        a mesa inteira para o `xbox` do jogo anterior era o SLOT que a mesa lê
        ficar rançoso: `gamepad._guardar_o_caminho` nunca o limpava, então o
        jogo sem opinião herdava o canal do anterior e os três secundários
        nasciam em uinput atrás de um P1 já em uhid — sem
        `_start_player_motion_reader`, isto é, sem giroscópio para ninguém além
        do jogador 1, e sem uma linha de log dizendo por quê. Com o slot
        acompanhando a sessão, ler daqui voltou a ser correto.

        E NÃO se pergunta o canal ao vpad do P1 (`caminho_do_vpad`): a resposta
        dele é DERIVADA da máscara quando ninguém escolheu, e um P1 com cartão
        `xbox` passaria a derrubar todo secundário `dualsense` a cada tique — a
        MÁSCARA-POR-JOGADOR-01 virada do avesso. Medido: foi o que aconteceu ao
        tentar, e `test_a_mascara_do_cartao_vale_com_o_vpad_de_pe` reprovou.
        """
        from hefesto_dualsense4unix.integrations.virtual_pad import normalizar_caminho

        cfg = getattr(self._daemon, "config", None)
        return normalizar_caminho(getattr(cfg, "gamepad_caminho", None))

    def _next_player_index(self) -> int:
        """Menor índice de jogador livre (≥2).

        Estável para quem já está vivo (ninguém é renumerado) e sem duplicata:
        o índice de um jogador que saiu é reusado pelo próximo que entrar.
        """
        used = {p.player_index for p in self._players.values()}
        index = 2
        while index in used:
            index += 1
        return index

    def numero_para_o_nome(self, identity: str, fallback: int) -> int:
        """O número que vai DENTRO do nome do vpad deste controle.

        A-MESMA-LINGUA-01 (07/09/2026). Decisão de produto: os dois nomes
        falam a mesma língua.

        **A pergunta é feita ao DONO, e o dono é um só.** O número que a carta
        mostra sai de :meth:`numeros_de_jogador` — a fila de chegada
        (`identity_registry`), a MESMA função que escolhe o desenho aceso na
        barra de player e o rótulo do card desde a MESA-CHEIA-12. O nome do
        vpad passa a sair da fila também, em vez de guardar cópia do
        `player_index`. É a regra desta casa: *quando um valor tem dono, a
        régua PERGUNTA ao dono.*

        O QUE ESTAVA ERRADO, medido no ensaio em 07/09/2026 com os
        QUATRO na mesa — e era **4 de 4**, nenhum acerto por sorte:

        | aparelho                | carta | nome do vpad |
        |-------------------------|-------|--------------|
        | Cosmic Red (cabo, P1)   | 2     | `Hefesto P1` |
        | Starlight Blue (rádio)  | 4     | `Hefesto P3` |
        | Galactic Purple (rádio) | 1     | `Hefesto P4` |
        | White (cabo)            | 3     | `Hefesto P2` |

        O `state_full` publicava `nome_divergente: true` nos quatro itens da
        mesa desde a QUEM-É-QUEM-01/E3 — a casa SABIA e o produto não fazia,
        o defeito mais caro daqui, na sua forma mais barata de curar.

        `fallback` é o `player_index` (índice de ALOCAÇÃO do vpad). Ele
        continua sendo a resposta quando não há registro de identidade
        (FakeController, backend legado, dublê de teste): sem fila, o
        histórico segue intacto.

        **O NOME SÓ PODE NASCER CERTO — ele não se corrige vivo.** O nó uhid
        recebe o nome em `UHID_CREATE2` e o ABI do kernel não tem operação de
        renomear (`/usr/include/linux/uhid.h`: `CREATE2`, `DESTROY`, `START`,
        `STOP`, `OPEN`, `CLOSE`, `OUTPUT`, `GET_REPORT*`, `SET_REPORT*`,
        `INPUT2` — e nada mais); o uinput é igual, o nome vai no `UI_DEV_SETUP`
        antes do `UI_DEV_CREATE`. Renomear é DERRUBAR e RECRIAR.

        **O PREÇO DE RECRIAR, medido no journal, 07/09/2026**
        (um replug real do controle branco, `uhid_device_created` →
        `vpad_uhid_ativo` → sinks de volta → `launch_env` reassentado):

        | marco                       | atraso desde o `CREATE2` |
        |-----------------------------|--------------------------|
        | `uhid_bind_ok`              | 10,1 ms                  |
        | `vpad_uhid_ativo`           | 60,6 ms                  |
        | motion reader de volta      | 561 ms                   |
        | réplicas (lightbar/LED)     | 658 ms                   |
        | `launch_env` reassentado    | 3,1 s                    |

        E o custo que os milissegundos não contam: o jogo recebe um
        `REMOVED`+`ADDED` de gamepad — controle arrancado da mão no meio da
        partida (é a mesma R-04 que o `start_gamepad_emulation` já se recusa a
        pagar quando o jogo está com a autoridade).

        **E O PIOR NÃO É O PREÇO UNITÁRIO, É QUANTOS PAGAM.** O número da
        carta é uma COLOCAÇÃO entre os PRESENTES (`identity_registry.slot_for`:
        *"um controle cujo lugar na fila é o terceiro exibe 1 quando é o único
        ligado"*). Uma bateria que acaba no jogador 1 muda o número de TODOS os
        que vêm atrás — renomear ao vivo derrubaria os outros três vpads por
        causa de um controle que nem era deles.

        Por isso esta função é chamada na PROMOÇÃO, e o `nome_divergente` de
        :func:`_item_da_mesa` passa a significar exatamente *"a fila andou
        depois que este vpad nasceu"* — que é a única coisa que ele pode
        significar de honesto.

        **ATÉ ONDE ESTE NÚMERO CHEGA — medido em 07/09/2026, e a fronteira é
        real.** Ele chega ao nome do nó evdev, ao `/proc/bus/input/devices` e
        à API **Joystick** da SDL (`SDL_JoystickNameForIndex` devolve o nome
        certo de cada um dos quatro). Ele **NÃO chega** à API
        **GameController**, que é a que a maioria dos jogos usa:

            idx  SDL_JoystickNameForIndex   SDL_GameControllerNameForIndex
             1   ...(Hefesto P1)            ...(Hefesto P1)
             3   ...(Hefesto P2)            ...(Hefesto P1)
             5   ...(Hefesto P3)            ...(Hefesto P1)
             7   ...(Hefesto P4)            ...(Hefesto P1)

        A CAUSA, medida e não deduzida: os bytes 2-3 do GUID da SDL são o
        CRC16 do NOME, então os quatro vpads têm GUIDs diferentes; a busca de
        mapping cai de volta para o GUID com o CRC zerado, os quatro colapsam
        em `030000004c050000f20d000000810000`, e UM mapping só — o primeiro
        registrado, que carrega o nome do P1 — responde pelos quatro. O
        `SDL_GameControllerName` devolve o nome do MAPPING, não o do nó. Ver
        a medição inteira em `integrations.uinput_gamepad.NINTENDO_PROCON_NAME`.

        E `SDL_JoystickGetDevicePlayerIndex` não é saída: ele devolve a ordem
        de ENUMERAÇÃO (0..7), nunca a carta.

        **O QUE ISSO NÃO DERRUBA:** a cura continua certa e continua valendo.
        O defeito que a cura fechou era a casa falar duas línguas sobre si mesma
        — a carta dizendo 2 e o nó dizendo `Hefesto P1`, em 4 de 4. O que a
        medição acrescenta é que fazer o JOGO ler esse número é outro
        trabalho, e não se ganha trocando o nome: pede mapping por GUID
        (`SDL_GAMECONTROLLERCONFIG`) ou o `player_index` da própria SDL.
        """
        numeros = self.numeros_de_jogador()
        numero = numeros.get(identity)
        if isinstance(numero, int) and not isinstance(numero, bool) and numero >= 1:
            return numero
        return fallback

    def _externos_escondidos(
        self, externos: Mapping[str, EntradaDeFora]
    ) -> dict[str, str]:
        """Identidade -> nó evdev de cada controle de fora cujo hidraw o broker já escondeu."""
        for chave in [c for c in self._esconderijo if c not in externos and c not in self._players]:
            self._soltar_o_esconderijo(chave)
        self._pares_de_fora = {chave: entrada[2] for chave, entrada in externos.items()}
        prontos: dict[str, str] = {}
        for chave, (no, hidraw, _par) in externos.items():
            if chave not in self._esconderijo:
                self._pedir_o_esconderijo(chave, hidraw)
            if self._esconderijo.get(chave):
                prontos[chave] = no
        return prontos

    def _pedir_o_esconderijo(self, chave: str, hidraw: str | None) -> None:
        """O hidraw do controle de fora sai do jogo antes de o pad virtual dele nascer."""
        if not hidraw:
            self._esconderijo[chave] = False
            logger.info("coop_externo_sem_hidraw_fica_nativo", identity=chave)
            return
        from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
            broker_call_nonblocking,
            broker_client_for,
        )

        self._esconderijo[chave] = None
        self._hidraw_dos_externos[chave] = hidraw
        client = broker_client_for(self._daemon)

        def _esconder() -> None:
            escondeu = False
            try:
                escondeu = bool(client.hide(hidraw))
            finally:
                if chave not in self._esconderijo:
                    if escondeu:
                        client.restore(hidraw)
                else:
                    self._esconderijo[chave] = escondeu
                    self._retry_spawn = True
                    if not escondeu:
                        logger.info(
                            "coop_externo_fica_nativo_sem_esconderijo",
                            identity=chave,
                            hidraw=hidraw,
                        )

        broker_call_nonblocking(self._daemon, _esconder)

    def _soltar_o_esconderijo(self, chave: str) -> None:
        """O hidraw do controle de fora volta ao jogo (só o que foi escondido)."""
        escondido = self._esconderijo.pop(chave, None)
        hidraw = self._hidraw_dos_externos.pop(chave, None)
        if not escondido or not hidraw:
            return
        from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
            broker_call_nonblocking,
            broker_client_for,
        )

        client = broker_client_for(self._daemon)
        broker_call_nonblocking(self._daemon, lambda: client.restore(hidraw))

    def _algum_dualsense_conectado(self) -> bool:
        ctrl = getattr(self._daemon, "controller", None)
        conectado = getattr(ctrl, "is_connected", None)
        if not callable(conectado):
            return False
        try:
            return bool(conectado())
        except Exception:
            return False

    def _o_p1_esta_livre(self) -> bool:
        return getattr(self._daemon, "_gamepad_device", None) is not None and not any(
            getattr(p, "no_p1", False) for p in self._players.values()
        ) and not _o_lugar_1_guardado(self._daemon)

    def o_de_fora_no_p1(self) -> _SecondaryPlayer | None:
        """O controle de fora que dirige o pad do P1 por estar sozinho na mesa."""
        return next((p for p in self._players.values() if getattr(p, "no_p1", False)), None)

    def _sentar_o_de_fora_no_p1(self, sozinho: bool) -> None:
        """Sem DualSense e vencido todo lugar guardado, o de fora dirige o pad do P1 (D-2409):
        na carta, primeiro quem não tem pad, depois quem joga no pad próprio."""
        if not sozinho or not self._o_p1_esta_livre():
            return
        de_fora = _quem_senta_no_p1_vago(self)
        if not de_fora:
            return
        player = self._players[de_fora[0]]
        _assumir_o_p1(player)
        player.no_p1 = True
        player.player_index = 1
        if player.reader.grab_state == "held":
            self._emprestar_o_p1(player)

    def _emprestar_o_p1(self, player: _SecondaryPlayer) -> None:
        dev = getattr(self._daemon, "_gamepad_device", None)
        if dev is None:
            return
        player.vpad = dev
        player.ralo_do_p1 = self._ralo_do_rumble_do_externo(player.identity, player)
        self._pronto_desde.pop(player.identity, None)
        logger.info("coop_externo_dirige_o_p1", identity=player.identity)
        self._materialize_launch_env()

    def _seguir_o_p1_emprestado(self, sozinho: bool) -> None:
        """O de fora larga o pad do P1 quando um DualSense chega, e segue o pad recriado."""
        player = self.o_de_fora_no_p1()
        if player is None:
            return
        if not sozinho and not o_p1_fica_com_o_de_fora(self):
            self._devolver_o_p1(player)
            return
        dev = getattr(self._daemon, "_gamepad_device", None)
        if player.vpad is not None and player.vpad is not dev:
            player.vpad = dev
            player.ralo_do_p1 = (
                self._ralo_do_rumble_do_externo(player.identity, player) if dev else None
            )

    def _devolver_o_p1(self, player: _SecondaryPlayer) -> None:
        if player.a_espera:
            self._teardown_player(player.identity)
            return
        _soltar_o_pad(player.vpad)
        player.vpad = None
        player.no_p1 = False
        player.ralo_do_p1 = None
        player.player_index = self._next_player_index()
        self._retry_spawn = True
        logger.info("coop_externo_larga_o_p1", identity=player.identity)
        self._materialize_launch_env()

    def externos_sentados(self) -> int:
        """Quantos controles de fora estão sentados na mesa, com ou sem o pad virtual."""
        return sum(1 for p in self._players.values() if p.externo)

    def pares_de_fora_escondidos(self) -> tuple[tuple[int, int], ...]:
        """Os pares VID/PID dos controles de fora que o jogo pode deixar de ver pelo SDL.

        Um par entra só quando todo controle de fora com ele está sentado com o pad
        virtual vivo, e nenhum pad virtual da mesa veste o mesmo par.
        """
        from hefesto_dualsense4unix.daemon.launch_env import PAR_DA_MASCARA

        vestidos = {PAR_DA_MASCARA.get(f) for f in self._mascaras_vestidas()}
        grupos: dict[tuple[int, int], list[str]] = {}
        for chave, par in self._pares_de_fora.items():
            if par is not None:
                grupos.setdefault(par, []).append(chave)
        return tuple(
            sorted(
                par
                for par, chaves in grupos.items()
                if par not in vestidos
                and all(
                    (p := self._players.get(c)) is not None and p.externo and p.vpad is not None
                    for c in chaves
                )
            )
        )

    def _mascaras_vestidas(self) -> set[str]:
        vpads = [getattr(self._daemon, "_gamepad_device", None)]
        vpads += [p.vpad for p in self._players.values()]
        return {str(getattr(v, "flavor", "") or "") for v in vpads if v is not None}

    def _e_externo(self, identity: str) -> bool:
        return bool(getattr(self._players.get(identity), "externo", False))

    def _spawn_player(
        self, identity: str, path: str, *, externo: bool = False, no_p1: bool = False
    ) -> None:
        """Cria um jogador secundário para o controle `identity` no node `path`.

        BUG-COOP-GRAB-PENDING-VPAD-01: o vpad SÓ nasce com grab CONFIRMADO
        ("held"). Recusa imediata de EVIOCGRAB → nada é criado (retry natural
        no próximo sync, BUG-COOP-GRAB-SILENT-FAIL-01). Grab "pending" (a
        thread do reader ainda não abriu o device) → o jogador é registrado
        SEM vpad — o jogo não vê nada — e `_promote_pending` (todo tick) cria
        o vpad quando o grab confirmar.
        """
        from hefesto_dualsense4unix.core.evdev_reader import EvdevReader

        target = None if identity.startswith("path:") else identity
        reader = EvdevReader(device_path=Path(path), target_uniq=target)
        if not reader.start():
            logger.debug("coop_player_reader_unavailable", identity=identity, evdev=path)
            return
        if not reader.set_grab(True):
            logger.warning("coop_player_grab_refused", identity=identity, evdev=path)
            reader.stop()
            return
        player = _SecondaryPlayer(
            identity=identity,
            evdev_path=path,
            reader=reader,
            player_index=1 if no_p1 else self._next_player_index(),
            externo=externo,
            no_p1=no_p1,
        )
        self._players[identity] = player
        self._armar_o_relogio_do_de_fora(player)
        if not identity.startswith("path:") and not externo:
            from hefesto_dualsense4unix.integrations import pad_usb

            pad_usb.anotar_pad_a_caminho(identity, _PAD_A_CAMINHO_S)
        self._prefetch_calibration(identity)
        if reader.grab_state == "held" and self._pode_nascer_na_ordem(player):
            self._nascer_na_ordem(player)
        elif reader.grab_state == "held":
            logger.info(
                "coop_player_espera_a_ordem",
                identity=identity,
                carta=self._numero_da_carta(identity),
            )
            self._armar_sossego_do_launch_env("jogador de co-op esperando a ordem")
        else:
            logger.info(
                "coop_player_grab_pending",
                identity=identity,
                evdev=path,
                **self._numero_e_indice(player),
            )
            self._armar_sossego_do_launch_env("jogador de co-op aguardando grab")

    def _promote_pending(self) -> None:
        """Promove jogadores "aguardando grab": cria o vpad quando "held"."""
        self._rearmar_os_relogios_dos_de_fora()
        pendentes = [
            i for i, p in self._players.items() if p.vpad is None and not self._na_fila(i)
        ]
        for identity in self._na_ordem_da_carta(pendentes):
            self._isolar("promover", identity, functools.partial(self._promover_um, identity))

    def _promover_um(self, identity: str) -> None:
        """Cria o vpad de quem confirmou o grab; derruba quem o grab recusou."""
        player = self._players.get(identity)
        if player is None or player.vpad is not None or self._na_fila(identity):
            return
        state = player.reader.grab_state
        if state == "held":
            if self._pode_nascer_na_ordem(player):
                self._nascer_na_ordem(player)
        elif state == "failed":
            logger.warning(
                "coop_player_grab_failed_drop",
                identity=identity,
                evdev=player.evdev_path,
            )
            self._teardown_player(identity)
            self._retry_spawn = True

    def _make_player_rumble_sink(self, identity: str) -> Callable[[int, int], None]:
        """Sink de FF do vpad de UM jogador → rumble no controle DELE (por MAC).

        FEAT-VPAD-FF-PASSTHROUGH-01: delega em `apply_game_rumble` com
        `target_uniq=MAC` — targeting via a API por-uniq do backend
        (`set_rumble_for`, PERFIL-01, sem flip do seletor global), com a
        política global de intensidade e o respeito ao rumble fixado já
        embutidos lá. Identidade sem MAC ("path:...") não tem como casar o
        handle → broadcast (limitação documentada; não acontece com DualSense
        real).
        """
        daemon = self._daemon
        dono = self._players.get(identity)
        if dono is not None and getattr(dono, "externo", False):
            return self._ralo_do_rumble_do_externo(identity, dono)

        def _sink(weak: int, strong: int) -> None:
            from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                anotar_rumble_no_vpad,
                apply_game_rumble,
            )

            target = None if identity.startswith("path:") else identity
            if self._o_pad_sem_dono(identity, dono):
                logger.debug(
                    "coop_rumble_do_cedido_descartado", identity=identity,
                    weak=weak, strong=strong,
                )
                return
            vpad = getattr(self._players.get(identity), "vpad", None)
            efetivo = apply_game_rumble(daemon, weak, strong, target_uniq=target, vpad=vpad)
            anotar_rumble_no_vpad(vpad, efetivo)

        return _sink

    def _ralo_do_rumble_do_externo(
        self, identity: str, dono: _SecondaryPlayer
    ) -> Callable[[int, int], None]:
        """O rumble do jogo no pad virtual do controle de fora vai ao nó dele."""
        from hefesto_dualsense4unix.core.motor_do_no import MotorDoNo

        daemon = self._daemon
        motor = MotorDoNo(dono.reader)

        def _sink(weak: int, strong: int) -> None:
            from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                anotar_rumble_no_vpad,
                vibrar_o_externo,
            )

            efetivo = vibrar_o_externo(daemon, motor, identity, weak, strong)
            anotar_rumble_no_vpad(dono.vpad, efetivo)

        return _sink

    def _o_pad_sem_dono(self, identity: str, dono: Any = None) -> bool:
        """O pad deste jogador cedeu o aparelho ao P1 e se recolhe calado.

        O-PAD-CEDIDO-CALA-O-GATILHO-E-A-LUZ-TAMBEM-01: depois da cessão o aparelho
        dirige o pad 1, e NENHUMA saída do pad que cedeu (vibração, gatilho, luz,
        LED de jogador, microfone, fim de sessão) pode chegar a ele. `dono` é o
        jogador que o pad serve, guardado quando os ralos nascem: no recolhimento
        ele já saiu de `_players`, e o `stop` do pad ainda fecha a sessão.
        """
        jogador = dono if dono is not None else self._players.get(identity)
        return bool(getattr(jogador, "cedido_ao_primario", False))

    def _make_player_replica_sinks(self, identity: str) -> dict[str, Any]:
        """Sinks de replicação (REPLICA-03) do vpad de UM jogador → físico DELE.

        Espelho por-jogador do `make_primary_replica_sinks` do P1: gatilhos
        adaptativos, lightbar e player-LEDs que o JOGO escrever no vpad deste
        jogador vão para o controle da identidade dele (por MAC), e o fim da
        sessão uhid devolve perfil/paleta/co-op. Identidade sem MAC
        ("path:...") não tem alvo estável — os appliers descartam com log
        (sem broadcast: réplica no controle errado é o bug P1-lightbar).
        """
        daemon = self._daemon
        target = None if identity.startswith("path:") else identity

        def _trigger(side: str, block: bytes) -> None:
            from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                apply_game_trigger,
            )

            apply_game_trigger(daemon, side, block, target_uniq=target)

        def _lightbar(r: int, g: int, b: int) -> None:
            from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                apply_game_lightbar,
            )

            apply_game_lightbar(daemon, (r, g, b), target_uniq=target)

        def _player_leds(bits: tuple[bool, bool, bool, bool, bool]) -> None:
            from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                apply_game_player_leds,
            )

            apply_game_player_leds(daemon, bits, target_uniq=target)

        def _session_end() -> None:
            from hefesto_dualsense4unix.daemon.subsystems.gamepad import end_game_output_session

            end_game_output_session(daemon, target_uniq=target)

        ralos: dict[str, Any] = {
            "trigger_sink": _trigger,
            "lightbar_sink": _lightbar,
            "player_led_sink": _player_leds,
            "session_end_sink": _session_end,
            **ralos_do_mic(daemon, lambda: target),
        }
        dono = self._players.get(identity)

        def _calado_se_cedeu(nome: str, ralo: Callable[..., Any]) -> Callable[..., Any]:
            def _ralo(*args: Any, **kwargs: Any) -> Any:
                if self._o_pad_sem_dono(identity, dono):
                    logger.debug("coop_saida_do_cedido_descartada", identity=identity,
                                 ralo=nome)
                    return None
                return ralo(*args, **kwargs)

            return _ralo

        return {nome: _calado_se_cedeu(nome, ralo) for nome, ralo in ralos.items()}

    def _promote_player(self, player: _SecondaryPlayer) -> None:
        """Cria o vpad de um jogador com grab CONFIRMADO. Falha derruba o jogador.

        Com o fio de nascimento do daemon (o laço do tique no ar) e no fio do laço,
        o pad é PEDIDO e nasce fora dele: `_andar_a_fila` pede um por vez, na
        ordem, e instala no tique seguinte à entrega. Sem o fio (a borda, o
        dublê), nasce aqui, na hora.
        """
        from hefesto_dualsense4unix.integrations.virtual_pad import (
            make_virtual_pad,
            o_fio_de_nascimento,
        )

        if player.no_p1:
            self._emprestar_o_p1(player)
            return
        if self._na_fila(player.identity):
            return
        calib_pronta, calib = self._calibration_pronta(player.identity)
        if not calib_pronta:
            logger.debug(
                "coop_player_calibracao_pendente",
                identity=player.identity,
                **self._numero_e_indice(player),
            )
            return
        if o_fio_de_nascimento(self._daemon) is not None and self._no_fio_do_laco():
            self._fila_do_nascimento = (*self._fila_do_nascimento, player.identity)
            self._andar_a_fila()
            return
        flavor, kwargs = self._pedido_do_pad(player, calib)
        vpad = make_virtual_pad(flavor, identity=player.identity, **kwargs)
        self._instalar_o_pad(player, vpad, None)

    def _pedido_do_pad(
        self, player: _SecondaryPlayer, calib: bytes | None
    ) -> tuple[str | None, dict[str, Any]]:
        """Os argumentos do `make_virtual_pad` deste jogador, de agora, fora a identidade."""
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import controller_allows_uhid

        return self._flavor(), {
            "rumble_sink": self._make_player_rumble_sink(player.identity),
            "player": self.numero_para_o_nome(player.identity, player.player_index),
            "allow_uhid": controller_allows_uhid(self._daemon),
            "calibration_0x05": calib,
            "caminho": self._caminho(),
            "roupa": self._roupa(),
            **self._make_player_replica_sinks(player.identity),
        }

    def _na_fila(self, chave: str) -> bool:
        """O pad de `chave` foi pedido ao fio e ainda não foi instalado?"""
        if self._nascendo is not None and self._nascendo[0] == chave:
            return True
        return chave in self._fila_do_nascimento

    def _tirar_da_fila(self, chave: str) -> None:
        """`chave` sai da fila do nascimento (o que já nasce no fio, não)."""
        self._fila_do_nascimento = tuple(c for c in self._fila_do_nascimento if c != chave)

    def pedir_o_p1(self, contexto: Any) -> None:
        """O P1 pedido de novo entra na frente da fila do nascimento, antes de todo secundário.

        A fila guarda a ordem das cartas (P1, depois P2 a P4), e é a ordem da fila que mantém
        a dos nós que o jogo vê. O pedido novo toma o lugar do velho numa troca só: quem
        fotografa de outro fio nunca vê a mesa sem P1 em voo entre os dois.
        """
        self._largar_o_p1_que_nasce(no_lugar_de=contexto)
        self._fila_do_nascimento = (_CHAVE_DO_P1, *self._fila_do_nascimento)
        self._andar_a_fila()

    def o_p1_que_nasce(self) -> tuple[str, str | None, bool] | None:
        """`(máscara, caminho, permite uhid)` do pad do P1 pedido ao fio e não instalado.

        Vale da fila do nascimento até a instalação acabar; o fio que falha o tira daqui
        antes da instalação, e `None` volta a valer.
        """
        contexto = self._o_contexto_do_p1_em_voo()
        if contexto is None:
            return None
        return (
            str(contexto.mascara_do_p1),
            contexto.caminho_pedido,
            bool(contexto.kwargs.get("allow_uhid", False)),
        )

    def _o_contexto_do_p1_em_voo(self) -> Any:
        """O pedido do P1 pedido ao fio ou em instalação; o pad que falhou não conta."""
        contexto = self._p1_que_nasce
        if contexto is not None:
            return contexto
        instalando = self._instalando
        if instalando is None or instalando[0] != _CHAVE_DO_P1:
            return None
        return instalando[2] if instalando[3].pad is not None else None

    def os_pads_em_voo(self) -> tuple[PadEmVoo, ...]:
        """Os pads pedidos ao fio e ainda não instalados: o P1 e cada secundário de pé na fila.

        A leitura vai do estágio mais cedo ao mais tarde (o pedido do P1, a fila, o
        `_nascendo`, o `_instalando`), a ordem contrária à do movimento: o item que
        muda de estágio no meio da leitura aparece nos dois e nunca em nenhum. O
        secundário ainda sem `vpad` conta; quem o instalou já conta pelo `vpad` dele.
        """
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import controller_allows_uhid

        contexto = self._p1_que_nasce
        fila = self._fila_do_nascimento
        nascendo = self._nascendo
        instalando = self._instalando
        if contexto is None:
            contexto = self._o_contexto_do_p1_em_voo()
        permite = controller_allows_uhid(self._daemon)
        if contexto is not None:
            mascara = str(contexto.mascara_do_p1)
            caminho = contexto.caminho_pedido
        else:
            mascara, caminho = self._flavor(), self._caminho()
        em_voo: list[PadEmVoo] = []
        if contexto is not None:
            em_voo.append(
                PadEmVoo(
                    _CHAVE_DO_P1, True, mascara, caminho,
                    bool(contexto.kwargs.get("allow_uhid", permite)),
                )
            )
        chaves = list(fila)
        if nascendo is not None:
            chaves.append(nascendo[0])
        if instalando is not None and instalando[3].pad is not None:
            chaves.append(instalando[0])
        for chave in dict.fromkeys(chaves):
            jogador = self._players.get(chave)
            if chave == _CHAVE_DO_P1 or jogador is None or jogador.cedido_ao_primario:
                continue
            em_voo.append(PadEmVoo(chave, False, mascara, caminho, permite))
        return tuple(em_voo)

    def _largar_o_p1_que_nasce(self, no_lugar_de: Any = None) -> None:
        """Ninguém espera mais o P1 que nascia: o pedido dele sai da fila e do fio.

        Com `no_lugar_de`, o pedido novo já entra no mesmo golpe que tira o velho.
        """
        contexto, self._p1_que_nasce = self._p1_que_nasce, no_lugar_de
        self._tirar_da_fila(_CHAVE_DO_P1)
        if self._nascendo is not None and self._nascendo[0] == _CHAVE_DO_P1:
            self._nascendo[2].descartar()
            self._nascendo = None
        pedido = getattr(contexto, "pedido", None)
        if pedido is not None:
            pedido.descartar()

    def _andar_a_fila(self) -> None:
        """Instala o pad que o fio entregou e pede o próximo: um por vez, na ordem.

        O próximo pedido sai só depois que o anterior foi instalado, e é isso que
        mantém a ordem dos nós que o jogo vê (a ordem da carta é de quem pede).
        O pedido que acabou de sair não se instala na mesma volta.
        """
        if not self._no_fio_do_laco():
            return
        if self._nascendo is not None:
            chave, jogador, pedido = self._nascendo
            if not pedido.pronto:
                return
            self._instalando = (
                chave, jogador, self._p1_que_nasce if chave == _CHAVE_DO_P1 else None, pedido
            )
            self._nascendo = None
            try:
                self._entregar(chave, jogador, pedido)
            finally:
                self._instalando = None
        from hefesto_dualsense4unix.integrations.virtual_pad import o_fio_de_nascimento

        while self._fila_do_nascimento:
            fio = o_fio_de_nascimento(self._daemon)
            chave, *resto = self._fila_do_nascimento
            if chave == _CHAVE_DO_P1:
                contexto = self._p1_que_nasce
                if contexto is None or fio is None:
                    self._p1_que_nasce = None
                    self._fila_do_nascimento = tuple(resto)
                    continue
                contexto.pedido = fio.pedir(
                    contexto.key, identity=contexto.identity, **contexto.kwargs
                )
                self._nascendo = (chave, None, contexto.pedido)
                self._fila_do_nascimento = tuple(resto)
                return
            jogador = self._players.get(chave)
            if jogador is None or jogador.vpad is not None or jogador.cedido_ao_primario:
                self._fila_do_nascimento = tuple(resto)
                continue
            if fio is None:
                self._fila_do_nascimento = tuple(resto)
                self._promote_player(jogador)
                continue
            flavor, kwargs = self._pedido_do_pad(
                jogador, self._calibration_pronta(chave)[1]
            )
            self._nascendo = (chave, jogador, fio.pedir(flavor, identity=chave, **kwargs))
            self._fila_do_nascimento = tuple(resto)
            return

    def _entregar(self, chave: str, jogador: _SecondaryPlayer | None, pedido: Any) -> None:
        """O pad que o fio entregou vai a quem o pediu, se ele ainda o quer."""
        if chave == _CHAVE_DO_P1:
            contexto = self._p1_que_nasce
            if contexto is None or contexto.pedido is not pedido:
                pedido.descartar()
                return
            self._p1_que_nasce = None
            from hefesto_dualsense4unix.daemon.subsystems.gamepad import instalar_o_p1

            instalar_o_p1(self._daemon, pedido.pad, contexto, pedido.ms)
            self._acompanhar_o_p1()
            return
        if (
            jogador is None
            or self._players.get(chave) is not jogador
            or jogador.vpad is not None
            or jogador.cedido_ao_primario
        ):
            pedido.descartar()
            logger.info("coop_pad_nasceu_sem_jogador", identity=chave)
            return
        self._instalar_o_pad(jogador, pedido.pad, pedido.ms)

    def _instalar_o_pad(
        self, player: _SecondaryPlayer, vpad: VirtualPad | None, ms: float | None
    ) -> None:
        """O pad nasceu (ou não): instala no jogador, ou derruba só o jogador dele."""
        anotar_o_nascimento(self._daemon, ms)
        from hefesto_dualsense4unix.integrations import pad_usb

        pad_usb.pad_decidido(player.identity)
        if vpad is None:
            logger.warning(
                "coop_player_vpad_failed",
                identity=player.identity,
                evdev=player.evdev_path,
            )
            self._teardown_player(player.identity)
            self._retry_spawn = True
            return
        player.vpad = vpad
        self._assentar(player.identity)
        self._start_player_motion_reader(player)
        logger.info(
            "coop_player_added",
            identity=player.identity,
            evdev=player.evdev_path,
            **self._numero_e_indice(player),
            players=self.player_count(),
        )
        from hefesto_dualsense4unix.integrations.virtual_pad import motivo_da_degradacao

        motivo = motivo_da_degradacao(vpad)
        if motivo is not None:
            from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                notify_vpad_degradado,
            )

            with contextlib.suppress(Exception):
                notify_vpad_degradado(
                    self._daemon, motivo=motivo, **self._numero_e_indice(player)
                )
        self._materialize_launch_env()
        self._broker_hide_player(player)

    def _read_player_calibration(self, identity: str) -> bytes | None:
        """Feature 0x05 do físico de UM jogador (GYRO-01), ou None = canônico.

        Vista fail-safe de `_calibration_pronta`: "ainda não resolveu" vira
        None (o 0x05 canônico que o contrato do vpad já prevê). Quem PODE
        adiar — só a promoção — chama `_calibration_pronta` direto.
        """
        return self._calibration_pronta(identity)[1]

    def _calibration_pronta(self, identity: str) -> tuple[bool, bytes | None]:
        """`(resolvida?, calibração)` do jogador pelo CACHE — R-22."""
        if identity.startswith("path:") or self._e_externo(identity):
            return True, None
        cache = calibration_cache(self._daemon)
        hit = cache.get(identity)
        if hit is not None:
            return True, hit
        if identity in self._calib_sem_leitura:
            return True, None
        prazo = self._calib_prazo.get(identity)
        if prazo is None:
            self._schedule_calibration(identity)
            hit = cache.get(identity)
            if hit is not None or identity in self._calib_sem_leitura:
                self._calib_prazo.pop(identity, None)
                return True, hit
            return False, None
        if time.monotonic() < prazo:
            return False, None
        self._calib_prazo.pop(identity, None)
        self._calib_sem_leitura.add(identity)
        logger.warning("coop_calibracao_prazo_estourado", identity=identity)
        return True, None

    def _prefetch_calibration(self, identity: str) -> None:
        """Esquenta o cache do 0x05 de um jogador recém-registrado (R-22)."""
        if identity.startswith("path:") or self._e_externo(identity):
            return
        if identity in self._calib_sem_leitura or identity in self._calib_prazo:
            return
        if calibration_cache(self._daemon).get(identity) is not None:
            return
        self._schedule_calibration(identity)

    def _schedule_calibration(self, identity: str) -> None:
        """Agenda (fora do event loop) a leitura do 0x05 deste MAC — R-22."""
        from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
            broker_call_nonblocking,
        )

        self._calib_prazo[identity] = time.monotonic() + _CALIB_PRAZO_S
        broker_call_nonblocking(self._daemon, lambda: self._fill_calibration(identity))

    def _fill_calibration(self, identity: str) -> None:
        """Lê o 0x05 e preenche o cache. Roda NA THREAD DO EXECUTOR (R-22)."""
        data: Any = None
        fn = getattr(self._daemon.controller, "read_calibration", None)
        if callable(fn):
            try:
                data = fn(identity)
            except Exception as exc:
                logger.warning(
                    "coop_calibration_read_failed", identity=identity, err=str(exc)
                )
                data = None
        if isinstance(data, bytes) and data:
            calibration_cache(self._daemon)[identity] = data
        else:
            self._calib_sem_leitura.add(identity)

    def _armar_o_relogio_do_de_fora(self, player: _SecondaryPlayer) -> None:
        """O controle de fora ganha o relógio do mudo pelo nó de movimento dele.

        O DualSense calado repousa pelo `PhysicalReportReader` do hidraw; o Pro Controller e o
        8BitDo não têm hidraw para ele, e o rádio que emudece com o nó vivo deixava o pad no último
        estado. O `MotionSensorReader` do nó « (IMU)» responde `mudo` com o mesmo piso, e o
        `forward_all` o pergunta (`_o_de_fora_calou_ou_voltou`). Fica no jogador, não no pad: vale
        para o pad próprio e para o do P1 emprestado. Sem MAC, ou sem nó de movimento, o relógio
        fica ausente e o pad segue como sempre seguiu. Idempotente.
        """
        if not player.externo or player.relogio_do_mudo is not None:
            return
        if player.identity.startswith("path:"):
            return
        self._relogio_tentado_em[player.identity] = time.monotonic()
        from hefesto_dualsense4unix.core.evdev_reader import MotionSensorReader

        try:
            leitor = MotionSensorReader(target_uniq=player.identity)
            if not leitor.start():
                return
        except Exception as exc:
            logger.warning("coop_relogio_do_de_fora_nao_subiu", identity=player.identity,
                           err=str(exc))
            return
        player.relogio_do_mudo = leitor

    def _rearmar_os_relogios_dos_de_fora(self) -> None:
        """O nó de movimento que ainda não existia quando o controle de fora sentou é achado depois.

        Uma tentativa a cada ``_RELOGIO_DO_DE_FORA_TENTA_S`` por jogador sem relógio: o 8BitDo em
        X-input nunca terá o nó, e a pergunta custa uma leitura do sysfs a cada tanto, não a
        cada tique.
        """
        agora = time.monotonic()
        for player in list(self._players.values()):
            if not player.externo or player.relogio_do_mudo is not None or player.a_espera:
                continue
            tentado = self._relogio_tentado_em.get(player.identity)
            if tentado is None or agora - tentado >= _RELOGIO_DO_DE_FORA_TENTA_S:
                self._armar_o_relogio_do_de_fora(player)

    def _parar_o_relogio_do_de_fora(self, player: _SecondaryPlayer) -> None:
        """Para o relógio do mudo do controle de fora; o repouso pendente se desfaz com ele."""
        self._relogio_tentado_em.pop(player.identity, None)
        leitor, player.relogio_do_mudo = player.relogio_do_mudo, None
        if leitor is not None:
            with contextlib.suppress(Exception):
                leitor.stop()
        _o_de_fora_calou_ou_voltou(player, calou=False)

    def _start_player_motion_reader(self, player: _SecondaryPlayer) -> None:
        """Espelho de motion por jogador (GYRO-01 co-op): hidraw dele → vpad dele.

        Gates — todos ESTRUTURAIS, isto é, verdades que não mudam enquanto este
        jogador existir (fail-safe: sem reader o vpad segue com a IMU neutra):
        - vpad de pé (no uinput do Xbox o leitor dá só o relógio do mudo, sem movimento);
        - identidade com MAC (o hidraw por-uniq vem do backend pydualsense);
        - backend que expõe `hidraw_path` (o `FakeController` não tem físico).

        ESPELHO-QUE-NAO-NASCEU-01 (15/08/2026) — POR QUE NÃO SE OLHA O HANDLE
        AQUI. Havia um quarto gate: `hidraw_path(identity) is None` reprovava na
        hora, com a justificativa de que controle externo (8BitDo/Nintendo) não
        tem handle no backend e fica sem espelho por design (8BIT-02, estudo
        2026-07-19). **A decisão continua valendo; o gate é que olhava a coisa
        errada.** Ele lia uma AMOSTRA INSTANTÂNEA de um valor que muda, e a lia
        no pior instante possível: a promoção roda no tick do hotplug, enquanto
        o `_open_one` do backend ainda está no ar para aquele MAC (até
        `INIT_TIMEOUT_SEC` = 5 s por probe, e o BT chega a estourar esse teto).
        Quem perdesse essa corrida ficava sem espelho PARA SEMPRE — este método
        só é chamado uma vez, na promoção, e nada o reexecuta. Medido na mesa de
        quatro em 15/08/2026: o vpad do jogador sem espelho entregava ~0,4 Hz ao
        jogo (o poll loop de 60 Hz só emite no delta, e a janela 15..39 fica
        congelada em `_MOTION_NEUTRAL`) contra 165-196 Hz dos outros três.

        A garantia do 8BIT-02 não dependia deste gate e segue de pé sem ele: os
        secundários saem de `discover_dualsense_evdevs()`, que é fechada em
        `DUALSENSE_VENDOR`/`DUALSENSE_PIDS` — 8BitDo e Nintendo nunca chegam a
        `_players`, e um DualSense sem MAC legível cai no gate `path:` acima.

        O handle que ainda não abriu deixa de ser motivo de recusa porque o
        `PhysicalReportReader` já sabe esperar: `_run` re-resolve o
        `path_provider` a cada volta e faz backoff de 0,5 s a 5 s enquanto ele
        devolve None, na thread dele, fora do event loop. É exatamente o que o
        espelho do P1 (`subsystems/gamepad.start_motion_reader`) sempre fez — e
        é por isso que o P1 nunca sofreu deste defeito.
        """
        vpad = player.vpad
        if vpad is None:
            return
        identity = player.identity
        if identity.startswith("path:") or self._e_externo(identity):
            return
        hidraw_fn = getattr(self._daemon.controller, "hidraw_path", None)
        if not callable(hidraw_fn):
            return
        from hefesto_dualsense4unix.core.physical_report_reader import (
            PhysicalReportReader,
        )

        def _player_hidraw() -> str | None:
            try:
                path = hidraw_fn(identity)
            except Exception:
                return None
            return path if isinstance(path, str) else None

        from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
            make_broker_opener,
        )

        reader = PhysicalReportReader(
            path_provider=_player_hidraw,
            vpad=vpad,
            opener=make_broker_opener(self._daemon),
        )
        reader.start()
        player.motion_reader = reader
        logger.info(
            "coop_motion_reader_spawned",
            identity=identity,
            **self._numero_e_indice(player),
        )


    def _player_hidraw_node(self, identity: str) -> str | None:
        """`/dev/hidrawN` do físico DESTE jogador via `hidraw_path(uniq)`, ou None."""
        if identity.startswith("path:"):
            return None
        hidraw_fn = getattr(self._daemon.controller, "hidraw_path", None)
        if not callable(hidraw_fn):
            return None
        with contextlib.suppress(Exception):
            node = hidraw_fn(identity)
            return node if isinstance(node, str) and node else None
        return None

    def _broker_hide_player(self, player: _SecondaryPlayer) -> None:
        """Hide do físico do jogador — SÓ com vpad confirmado E VIVO (BROKER-01)."""
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import vpad_vivo

        if self._e_externo(player.identity) or not vpad_vivo(player.vpad):
            return
        self._esconder_o_hidraw(player.identity)

    def _esconder_o_hidraw(self, identity: str) -> None:
        """Tira o hidraw do físico `identity` da vista do jogo (o jogador com pad e o apoio)."""
        with contextlib.suppress(Exception):
            if self._daemon.is_native_mode():
                return
            node = self._player_hidraw_node(identity)
            if node is None:
                return
            from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
                broker_call_nonblocking,
                broker_client_for,
            )

            client = broker_client_for(self._daemon)
            broker_call_nonblocking(self._daemon, lambda: client.hide(node))

    def _broker_restore_player(self, identity: str) -> None:
        """Restore do físico do jogador no `_teardown_player` (best-effort)."""
        with contextlib.suppress(Exception):
            node = self._player_hidraw_node(identity)
            if node is None:
                return
            from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
                broker_call_nonblocking,
                broker_client_for,
            )

            client = broker_client_for(self._daemon)
            broker_call_nonblocking(self._daemon, lambda: client.restore(node))

    def _materialize_launch_env(self) -> None:
        """Regrava as envs do wrapper hefesto-launch (best-effort, DEDUP-04)."""
        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.daemon.launch_env import (
                armar_rematerializacao,
                materialize_launch_env,
            )

            materialize_launch_env(self._daemon)
            armar_rematerializacao(self._daemon, motivo="borda de jogador de co-op")

    def _armar_sossego_do_launch_env(self, motivo: str) -> None:
        """Arma o sossego SEM escrever — para a borda que não materializa."""
        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.daemon.launch_env import (
                armar_rematerializacao,
            )

            armar_rematerializacao(self._daemon, motivo=motivo)

    def _teardown_player(self, identity: str) -> None:
        player = self._players.pop(identity, None)
        if player is None:
            return
        externo = bool(getattr(player, "externo", False))
        from hefesto_dualsense4unix.integrations import pad_usb

        pad_usb.pad_decidido(identity)
        self._calib_prazo.pop(identity, None)
        self._calib_sem_leitura.discard(identity)
        self._pronto_desde.pop(identity, None)
        self._tirar_da_fila(identity)
        self._recusas_do_numero.pop(identity, None)
        if self._nascendo is not None and self._nascendo[0] == identity:
            self._nascendo[2].descartar()
            self._nascendo = None
        if externo:
            self._soltar_o_esconderijo(identity)
        elif not player.cedido_ao_primario:
            self._broker_restore_player(identity)
        with contextlib.suppress(Exception):
            player.reader.set_grab(False)
        with contextlib.suppress(Exception):
            player.reader.stop()
        if player.motion_reader is not None:
            with contextlib.suppress(Exception):
                player.motion_reader.stop()
            player.motion_reader = None
        self._parar_o_relogio_do_de_fora(player)
        calado = player.cedido_ao_primario
        if calado:
            logger.info("coop_cedido_recolhido_sem_parada", identity=identity)
        elif not externo:
            self._zerar_rumble_do_jogador(identity)
        if getattr(player, "no_p1", False):
            _soltar_o_pad(player.vpad)
        elif player.vpad is not None:
            if calado:
                with contextlib.suppress(Exception):
                    player.vpad.rumble_sink = None  # type: ignore[attr-defined]
            with contextlib.suppress(Exception):
                _parar_fora_do_tique(player.vpad)
        self._levantar(identity)
        if not calado:
            self._revert_single_player_led(identity)
        self._materialize_launch_env()
        logger.info("coop_player_removed", identity=identity, players=self.player_count())

    def _zerar_rumble_do_jogador(self, identity: str) -> None:
        """Manda UM report de stop ao controle que está saindo da mesa."""
        if identity.startswith("path:"):
            return
        force = getattr(self._daemon.controller, "force_rumble_stop", None)
        if not callable(force):
            return
        try:
            force(identity)
        except Exception as exc:
            logger.warning(
                "coop_rumble_stop_na_borda_falhou", identity=identity, err=str(exc)
            )


    def _apply_coop_player_leds(self) -> None:
        """Acende em cada controle o padrão canônico do SEU jogador."""
        if not self._players:
            logger.debug("coop_sem_secundario_nao_escreve_player_led")
            if self._camada_coop:
                self._publicar_camada_coop({})
            return
        padroes = {
            mac: player_led_pattern(numero)
            for mac, numero in self.numeros_de_jogador().items()
        }
        if self._publicar_camada_coop(padroes):
            return
        from hefesto_dualsense4unix.core import sysfs_leds

        nodes = self._os_nos_do_sysfs(sysfs_leds.discover)
        if nodes is None:
            return
        for mac, bits in padroes.items():
            if self._o_led_acendeu(mac, nodes.get(mac), bits):
                self._leds_overridden = True
        self._led_indisponivel &= frozenset(padroes)

    def _alvos_de_numeracao(self) -> list[tuple[str, int]]:
        """Quem recebe número nesta mesa, e o `fallback` de cada um.

        Ordem fixa e declarada — primário primeiro, depois os secundários na
        ordem em que entraram —, porque é a ordem que decide quem fica com o
        número em caso de empate dentro de `_numero_exibido`. Identidade sem
        MAC (`path:`) fica de fora: não há como casar o controle.
        """
        alvos: list[tuple[str, int]] = []
        primary = self._primary_identity()
        if primary is not None and not primary.startswith("path:"):
            alvos.append((primary, 1))
        for mac, player in self._players.items():
            if mac.startswith("path:"):
                logger.debug(
                    "coop_player_led_sem_mac",
                    identity=mac,
                    player=player.player_index,
                )
                continue
            alvos.append((mac, player.player_index))
        return alvos

    def numeros_de_jogador(self) -> dict[str, int]:
        """MAC -> número ÚNICO deste controle na mesa. FONTE ÚNICA (MESA-CHEIA-12).

        Medição de 15/08/2026, 01h00, com os QUATRO DualSense do usuário no rádio: o
        desenho aceso na barra de player NÃO era o número que o daemon
        publicava. Do `state_full` e do `/sys/class/leds` ao mesmo tempo:

        (os controles vão pelo LUGAR NA FILA; nenhum endereço real aqui)

        | controle       | `player` publicado | `player_slot` | desenho aceso |
        |----------------|--------------------|---------------|---------------|
        | 1º da fila     | 1                  | 1             | 1             |
        | 4º da fila     | 2                  | 4             | **4**         |
        | 2º da fila     | 3                  | 2             | **2**         |
        | 3º da fila     | 4                  | 3             | **3**         |

        A lâmpada acertava 4 de 4 contra o `player_slot` e 1 de 4 contra o
        `player` — porque eram DOIS espaços de numeração, cada um com o seu
        dono, e nenhum dos dois errado no seu domínio:

        - a lâmpada saía de `_numero_exibido` → `identity_registry.slot_for`,
          a FILA DE CHEGADA (`controllers.json`), colocação entre os
          presentes;
        - o `player` publicado saía de `player_indexes()` → `player_index`,
          o índice de ALOCAÇÃO do vpad do co-op (`_next_player_index`: menor
          livre ≥2, na ordem em que o co-op promoveu cada secundário).

        As duas ordens só coincidem por sorte: a do co-op é a ordem em que o
        grab confirmou nesta sessão, a da fila é a do registro de identidade.
        Um replug basta para separá-las — e nesta mesa as duas estavam separadas
        nos três secundários.

        A verdade única é a FILA DE CHEGADA, por decisão de produto (sprint
        `2026-08-14-INDICE-a-cor-do-controle-e-o-som-de-cada-jogador`: a
        ordem é a da conexão naquele momento, e essa ordem
        prevalece). A fila já governava a lâmpada e a cor automática
        (`identity.make_identity_output_provider`); a partir daqui governa
        também o número PUBLICADO — a lâmpada e o rótulo passam a ser a mesma
        função do mesmo MAC, sempre, por construção.

        D-30 / ORDEM-DE-CHEGADA-01 (15/08, 03:54) respondeu QUAL fila é essa,
        e a resposta mudou o dono do inteiro sem mudar uma linha daqui: o
        `slot_for` do registro passou a ordenar pela ordem de conexão DAQUELE
        MOMENTO (o gravado desempata quem chegou junto). A união que a
        MESA-CHEIA-12 fez continua intacta e é o que torna isso barato —
        lâmpada e rótulo são a MESMA função, então trocar a fonte de um
        trocou a do outro, sem chance de voltarem a divergir.

        Sem registro (FakeController, backend legado, dublê de teste) cada um
        cai no seu `fallback` histórico — primário 1, secundários pelo
        `player_index` —, então nada muda para quem não tem fila.
        """
        return self._numeros_em_duas_passadas()

    def _numero_exibido(self, identity: str, fallback: int, usados: set[int]) -> int:
        """Número que este controle ACENDE na barra de player (R-24).

        A lâmpada tinha DOIS espaços de numeração disputando-a e essa era a
        queixa literal ("os dois controles aparecem como player 1"):

        - o registro de identidade (`identity_registry`) dá o "Controle N" que
          a GUI, a CLI e a cor automática exibem — keyed por MAC, reservado no
          disconnect, agora estável entre boots (R-23);
        - o co-op tem o `player_index`, o índice de ALOCAÇÃO do vpad (1..N
          contíguo e REUSADO quando alguém sai — VPAD-03); o MAC e o nome do vpad
          saíram dele (E3 e A-MESMA-LINGUA-01), e ele ficou como o `fallback` dos dois.

        São coisas diferentes e as duas estão certas no seu domínio; o erro
        era acender o SEGUNDO na lâmpada. Com o primário cravado em 1 e o Pro
        Nintendo segurando o slot 1 no registro de externos, dois controles
        acendiam "player 1" ao mesmo tempo. E o `player_index` reusa o índice
        de quem saiu: P2 sai, P4 entra e herda o 2 — se P2 volta, dois "player
        2". Aqui a lâmpada passa a falar SÓ o espaço único.

        `fallback` = o `player_index` do co-op, usado quando não há registro
        (FakeController, backend legado, dublê de teste) — sem registro, nada
        muda em relação ao histórico. `usados` garante a última linha de
        defesa: número já tomado NESTA passada nunca acende duas vezes.
        """
        numero = self._numero_da_carta(identity)
        if numero is None or numero in usados:
            numero = fallback
        while numero in usados:
            numero += 1
        return numero

    def _numero_da_carta(self, identity: str) -> int | None:
        """O número da carta deste controle, perguntado ao registro — ou None."""
        registry = getattr(self._daemon, "identity_registry", None)
        lampada = (
            getattr(registry, "numero_da_lampada", None) if registry is not None else None
        )
        slot_for = getattr(registry, "slot_for", None) if registry is not None else None
        consulta = lampada if callable(lampada) else slot_for
        if callable(consulta):
            with contextlib.suppress(Exception):
                bruto = consulta(identity, assign=False)
                if isinstance(bruto, int) and not isinstance(bruto, bool) and bruto >= 1:
                    return bruto
        return None

    def _na_ordem_da_carta(self, identidades: Iterable[str]) -> list[str]:
        """As identidades na ordem do número da carta; sem número, no fim."""
        lista = list(identidades)
        sem_numero = float("inf")
        return sorted(
            lista,
            key=lambda mac: (
                n if (n := self._numero_da_carta(mac)) is not None else sem_numero
            ),
        )

    def _pode_nascer_na_ordem(self, player: _SecondaryPlayer) -> bool:
        """Este jogador PRONTO pode ganhar o vpad agora sem furar a fila?"""
        carta = self._numero_da_carta(player.identity)
        agora = time.monotonic()
        desde = self._pronto_desde.setdefault(player.identity, agora)
        if carta is None:
            return True
        na_frente = [
            outro.identity
            for outro in self._players.values()
            if outro.identity != player.identity
            and outro.vpad is None
            and not outro.cedido_ao_primario
            and outro.reader.grab_state != "failed"
            and (n := self._numero_da_carta(outro.identity)) is not None
            and n < carta
        ]
        if not na_frente:
            self._pronto_desde.pop(player.identity, None)
            return True
        if agora - desde >= ESPERA_PELA_ORDEM_S:
            logger.info(
                "coop_ordem_nao_esperou",
                identity=player.identity,
                carta=carta,
                na_frente=sorted(na_frente),
                esperou_s=round(agora - desde, 2),
            )
            self._pronto_desde.pop(player.identity, None)
            return True
        return False

    def _publicar_camada_coop(
        self, padroes: dict[str, tuple[bool, bool, bool, bool, bool]], *, escrever: bool = True
    ) -> bool:
        """Publica (ou revoga, com `{}`) a camada do co-op no backend (R-13)."""
        ctrl = getattr(self._daemon, "controller", None)
        publicar = getattr(ctrl, "set_coop_outputs", None)
        if not callable(publicar):
            return False
        if padroes == self._camada_coop:
            return True
        from hefesto_dualsense4unix.core.controller import OutputSpec

        try:
            publicar(
                {mac: OutputSpec(player_leds=bits) for mac, bits in padroes.items()}
                or None,
                **({} if escrever else {"escrever": False}),
            )
        except Exception as exc:
            logger.warning("coop_publicar_camada_falhou", err=str(exc))
            return True
        self._camada_coop, self._led_indisponivel = dict(padroes), frozenset()
        self._leds_overridden = bool(padroes)
        return True

    def _profile_player_leds(self) -> tuple[bool, bool, bool, bool, bool] | None:
        """Último padrão de player-LED aplicado pelo perfil/GUI (broadcast)."""
        ctrl = getattr(self._daemon, "controller", None)
        bits = getattr(getattr(ctrl, "_desired", None), "player_leds", None)
        if bits is None or len(bits) != 5:
            return None
        return (bool(bits[0]), bool(bits[1]), bool(bits[2]), bool(bits[3]), bool(bits[4]))

    def _resolved_player_leds(
        self, mac: str
    ) -> tuple[bool, bool, bool, bool, bool] | None:
        """Padrão de player-LED do perfil para `mac`, resolvido POR-UNIQ."""
        ctrl = getattr(self._daemon, "controller", None)
        reader = getattr(ctrl, "resolved_player_leds_for", None)
        if not callable(reader):
            return self._profile_player_leds()
        try:
            bits = reader(mac)
        except Exception as exc:
            logger.warning(
                "coop_player_led_resolucao_falhou", identity=mac, err=str(exc)
            )
            return None
        if bits is None or len(bits) != 5:
            return None
        return (bool(bits[0]), bool(bits[1]), bool(bits[2]), bool(bits[3]), bool(bits[4]))

    def _revert_single_player_led(self, mac: str) -> None:
        """Devolve UM controle (por MAC) ao padrão do perfil. Best-effort."""
        if callable(getattr(getattr(self._daemon, "controller", None),
                            "set_coop_outputs", None)):
            return
        if not self._leds_overridden or mac.startswith("path:"):
            return
        bits = self._resolved_player_leds(mac)
        if bits is None:
            return
        from hefesto_dualsense4unix.core import sysfs_leds

        try:
            node = sysfs_leds.discover().get(mac)
        except Exception:
            node = None
        if node is None or not node.set_players(bits):
            logger.debug("coop_player_led_revert_indisponivel", identity=mac)

    def _revert_player_leds(self) -> None:
        """Restaura o padrão do perfil em TODOS os controles (co-op desligado)."""
        if not self._leds_overridden:
            return
        self._leds_overridden = False
        ctrl = getattr(self._daemon, "controller", None)
        if ctrl is None:
            logger.debug("coop_player_led_revert_sem_padrao")
            return
        if self._camada_coop and self._publicar_camada_coop({}):
            return
        bits = self._profile_player_leds()
        if not callable(getattr(ctrl, "resolved_player_leds_for", None)):
            if bits is None:
                logger.debug("coop_player_led_revert_sem_padrao")
                return
            try:
                ctrl.set_player_leds(bits)
            except Exception as exc:
                logger.warning("coop_player_led_revert_falhou", err=str(exc))
            return
        if bits is not None:
            from hefesto_dualsense4unix.core.controller import OutputSpec

            try:
                ctrl.apply_output_defaults(OutputSpec(player_leds=bits))
            except Exception as exc:
                logger.warning("coop_player_led_revert_falhou", err=str(exc))
        self._reassert_overridden_player_leds(default=bits)

    def _reassert_overridden_player_leds(
        self, default: tuple[bool, bool, bool, bool, bool] | None
    ) -> None:
        """Re-escreve por-uniq (sysfs por MAC) os conectados com override efetivo."""
        ctrl = getattr(self._daemon, "controller", None)
        describe = getattr(ctrl, "describe_controllers", None)
        if not callable(describe):
            return
        try:
            infos = describe()
        except Exception as exc:
            logger.warning("coop_player_led_revert_describe_falhou", err=str(exc))
            return
        pending: list[tuple[str, tuple[bool, bool, bool, bool, bool]]] = []
        for info in infos:
            if not info.get("connected"):
                continue
            uniq = info.get("uniq")
            if not isinstance(uniq, str) or not uniq:
                continue
            bits = self._resolved_player_leds(uniq)
            if bits is None or bits == default:
                continue
            pending.append((uniq, bits))
        if not pending:
            return
        from hefesto_dualsense4unix.core import sysfs_leds

        nodes = self._os_nos_do_sysfs(sysfs_leds.discover)
        if nodes is None:
            return
        for mac, bits in pending:
            node = nodes.get(mac)
            if node is None or not node.set_players(bits):
                logger.debug("coop_player_led_revert_indisponivel", identity=mac)


    def forward_all(self, *, manter: bool = True) -> None:
        """O co-op no tique: a manutenção (só no laço) e o repasse de cada secundário ao pad dele.

        ``manter=False`` é o fio da entrada: só o repasse, que não marca o fio do laço; a
        ordem, a fila e os nascimentos ficam com o laço. O repasse roda sob a trava da entrada.
        """
        if manter:
            self._fio_do_laco = threading.get_ident()
            if self._ordem_pendente:
                self._ordem_pendente = False
                if self.should_be_active():
                    self._corrigir_a_ordem()
            self._recolher_os_cedidos()
            self._andar_a_fila()
            self._promote_pending()
        with trava_da_entrada(self._daemon):
            store = getattr(self._daemon, "store", None)
            com_modo = alguma_ativacao(store)
            com_filtro = alguma_filtro(store)
            com_curva = alguma_curva(store)
            arranjo_de_movimento = roteador_ativo(store)
            for player in list(self._players.values()):
                if player.vpad is None or self._espera(player) or player.cedido_ao_primario:
                    continue
                try:
                    leitor_do_mudo = player.motion_reader or getattr(
                        player, "relogio_do_mudo", None
                    )
                    _o_de_fora_calou_ou_voltou(player, calou=a_peca_calou(leitor_do_mudo))
                    if o_pad_da_peca_muda_repousa(player.vpad, leitor_do_mudo):
                        continue
                    snap = self._com_os_apoios(player.identity, player.reader.snapshot())
                    botoes = snap.buttons_pressed
                    do_edge = self._botoes_do_edge(player)
                    if do_edge:
                        botoes = botoes | do_edge
                    botoes = com_os_acionadores(self._daemon, player.identity, botoes)
                    l2, r2 = cortar_pelo_limiar(store, player.identity, snap.l2_raw, snap.r2_raw)
                    lx, ly, rx, ry = snap.lx, snap.ly, snap.rx, snap.ry
                    soltos = self._apertos_vistos_de(player.identity).soltos(
                        leitor=player.reader,
                        pad=player.vpad,
                        pronto_em=getattr(self._daemon, "_input_ready_at", None),
                        apertos=getattr(snap, "apertos", None),
                        apertados=botoes,
                    )
                    com_o_ps = botoes
                    botoes = sem_o_gesto_do_ps(self._daemon, player.identity, botoes)
                    l2, r2 = sem_o_eixo_do_gesto(
                        self._daemon, player.identity, com_o_ps, (snap.l2_raw, snap.r2_raw), l2, r2
                    )
                    l2, r2 = gatilhos_dos_acionadores(self._daemon, player.identity, l2, r2)
                    botoes, soltos = roubar_o_que_navega(self._daemon, botoes, soltos)
                    botoes, soltos = levar_o_big_picture(
                        self._daemon, player.identity, botoes, soltos
                    )
                    if arranjo_de_movimento is not None:
                        botoes, l2 = aplicar_o_toque(
                            self._daemon,
                            arranjo_de_movimento,
                            uniq=player.identity,
                            botoes=botoes,
                            l2=l2,
                            r2=r2,
                        )
                    if com_filtro:
                        botoes, l2, r2, soltos = filtrar_o_botao(
                            store, player.identity, botoes, l2, r2, soltos)
                    if com_curva:
                        lx, ly, rx, ry = moldar_os_analogicos(
                            store, player.identity, lx, ly, rx, ry)
                    if arranjo_de_movimento is not None:
                        lx, ly, rx, ry = aplicar_o_movimento(
                            self._daemon,
                            arranjo_de_movimento,
                            uniq=player.identity,
                            lx=lx,
                            ly=ly,
                            rx=rx,
                            ry=ry,
                            botoes=botoes,
                        )
                    da_mao = botoes
                    troca = remapeamento_da_peca(store, player.identity)
                    if troca:
                        botoes, l2, r2 = traduzir_remapeamento(botoes, l2, r2, troca)
                    if com_modo:
                        tocados = traduzir_remapeamento(soltos, 0, 0, troca)[0] if troca else soltos
                        botoes, l2, r2, tocados = ativar_o_botao(
                            store, player.identity, botoes, l2, r2, tocados)
                    if com_curva:
                        lx, ly, rx, ry, l2, r2 = entregar_os_analogicos(
                            store, player.identity, lx, ly, rx, ry, l2, r2)
                    player.vpad.forward_analog(
                        lx=lx,
                        ly=ly,
                        rx=rx,
                        ry=ry,
                        l2=l2,
                        r2=r2,
                    )
                    if com_modo:
                        if tocados:
                            player.vpad.forward_buttons(botoes | tocados)
                    elif soltos:
                        com_soltos = da_mao | soltos
                        if troca:
                            com_soltos = traduzir_remapeamento(com_soltos, l2, r2, troca)[0]
                        player.vpad.forward_buttons(com_soltos)
                    player.vpad.forward_buttons(botoes)
                    pump = getattr(player.vpad, "pump_ff", None)
                    if pump is not None:
                        pump()
                except Exception as exc:
                    logger.warning("coop_forward_failed", evdev=player.evdev_path, err=str(exc))


    def _jogo_com_a_autoridade(self) -> bool:
        """O jogo está com a autoridade (o mesmo sinal STICKY da R-04)."""
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
            _autoridade_do_jogo,
        )

        return _autoridade_do_jogo(self._daemon)

    def _o_prazo_do_lugar_guardado_espera_o_jogo(self) -> None:
        """D-3009: com o jogo na autoridade, o prazo de quem saiu não corre.

        Uma chamada por ``sync``, antes do gate do co-op ligado: a regra vale
        com um controle só, e o registro a repassa aos externos.
        """
        registro = getattr(self._daemon, "identity_registry", None)
        segurar = getattr(registro, "segurar_os_prazos", None)
        if not callable(segurar):
            return
        try:
            segurar(self._jogo_com_a_autoridade())
        except Exception as exc:
            logger.warning("lugar_guardado_sem_a_espera_do_jogo", err=str(exc))

    def _no_fio_do_laco(self) -> bool:
        """Estamos na thread do poll loop (ou ele ainda não rodou: dublês)?"""
        fio = self._fio_do_laco
        return fio is None or fio == threading.get_ident()

    def _assentar(self, chave: str) -> None:
        """Um vpad nasceu: ele toma um lugar no jogo."""
        if chave != _CHAVE_DO_P1:
            self._acompanhar_o_p1()
        self._levantar(chave)
        self._nascimentos += 1
        self._nascido_em[chave] = self._nascimentos
        if self._jogo_com_a_autoridade():
            lugar = 0
            while lugar in self._mesa_do_jogo:
                lugar += 1
        else:
            self._compactar()
            lugar = len(self._mesa_do_jogo)
        self._mesa_do_jogo[lugar] = chave

    def _levantar(self, chave: str) -> None:
        """O vpad de `chave` morreu: o lugar dele fica livre. Idempotente."""
        for lugar, quem in list(self._mesa_do_jogo.items()):
            if quem == chave:
                del self._mesa_do_jogo[lugar]
        self._nascido_em.pop(chave, None)
        if chave != _CHAVE_DO_P1:
            soltar_a_ativacao(self._daemon, chave)

    def _compactar(self) -> None:
        """Sem jogo aberto, o lugar de cada vpad é a ordem em que ele nasceu."""
        ordem = sorted(
            self._mesa_do_jogo.values(), key=lambda c: self._nascido_em.get(c, 0)
        )
        self._mesa_do_jogo = dict(enumerate(ordem))

    def _acompanhar_o_p1(self) -> None:
        """Senta, levanta ou re-senta o vpad do P1 conforme o objeto vivo hoje."""
        atual = getattr(self._daemon, "_gamepad_device", None)
        if atual is self._vpad_do_p1_visto:
            return
        self._vpad_do_p1_visto = atual
        if atual is None:
            self._levantar(_CHAVE_DO_P1)
        else:
            self._assentar(_CHAVE_DO_P1)

    def _carta_da_chave(self, chave: str) -> int | None:
        """A carta de quem está (ou vai estar) no lugar: o P1 é o primário."""
        if chave != _CHAVE_DO_P1:
            return self._numero_da_carta(chave)
        primario = self._primary_identity()
        if primario is None or primario.startswith("path:"):
            return None
        return self._numero_da_carta(primario)

    def _posto_vago(self, chave: str, autoridade: bool) -> bool:
        """`chave` é o vpad do P1 parado à espera do primário que caiu?"""
        if chave != _CHAVE_DO_P1 or not autoridade:
            return False
        primario = self._primary_identity()
        if primario is None or primario.startswith("path:"):
            return False
        return self.o_posto_do_p1_espera(primario)

    def _nascer_na_ordem(self, player: _SecondaryPlayer) -> None:
        """Dá o vpad a `player` — recriando ANTES quem ficaria fora de ordem."""
        if player.no_p1:
            self._emprestar_o_p1(player)
            return
        if not self._no_fio_do_laco():
            self._promote_player(player)
            self._ordem_pendente = True
            return
        if not self._calibration_pronta(player.identity)[0]:
            self._promote_player(player)
            return
        self._corrigir_a_ordem(nascer=player)

    def _corrigir_a_ordem(self, nascer: _SecondaryPlayer | None = None) -> None:
        """Faz o jogo ver a carta: recria quem ficou fora de ordem, e nasce `nascer`."""
        if not self._no_fio_do_laco():
            self._ordem_pendente = True
            return
        try:
            self._ordenar(nascer)
        except Exception as exc:
            logger.warning("coop_ordem_falhou", err=str(exc))
            if nascer is not None and nascer.vpad is None and (
                self._players.get(nascer.identity) is nascer
            ):
                self._promote_player(nascer)

    def _ordenar(self, nascer: _SecondaryPlayer | None) -> None:
        """O corpo de `_corrigir_a_ordem`, já na thread do laço."""
        self._acompanhar_o_p1()
        autoridade = self._jogo_com_a_autoridade()
        if not autoridade:
            self._compactar()
        chaves_novas = [nascer.identity] if nascer is not None else []
        cartas: dict[str, int] = {}
        vago = False
        for lugar, chave in [
            *self._mesa_do_jogo.items(),
            *((None, c) for c in chaves_novas),
        ]:
            carta = self._carta_da_chave(chave) or self._carta_de_quem_espera(chave, lugar)
            if carta is None and lugar is not None and self._posto_vago(chave, autoridade):
                vago = True
                carta = lugar + 1
            elif carta is None:
                if nascer is not None:
                    self._promote_player(nascer)
                return
            cartas[chave] = carta
        recriar, inteira = planejar_a_ordem(
            self._mesa_do_jogo,
            cartas,
            chaves_novas,
            fixos=self.quem_espera_no_lugar() | {_CHAVE_DO_P1} if autoridade else frozenset(),
            compacta=not autoridade,
        )
        if not autoridade:
            recriar = self._com_os_nomes_velhos(recriar, cartas)
        if vago:
            cartas_no_diario = {_rotulo(c): n for c, n in cartas.items() if c != _CHAVE_DO_P1}
        else:
            cartas_no_diario = {_rotulo(c): n for c, n in cartas.items()}
        if not vago and inteira != (not self._p1_espera_o_jogo):
            self._p1_espera_o_jogo = not inteira
            logger.info(
                "coop_ordem_do_p1_espera_o_jogo"
                if not inteira
                else "coop_ordem_do_p1_voltou",
                cartas=cartas_no_diario,
            )
        if recriar:
            assinatura = (tuple(sorted(cartas.items())), tuple(recriar))
            if assinatura == self._ultima_recriacao:
                if not self._ordem_travada:
                    self._ordem_travada = True
                    logger.warning(
                        "coop_ordem_nao_convergiu",
                        recriar=[_rotulo(c) for c in recriar],
                    )
                recriar = []
            else:
                self._ultima_recriacao = assinatura
                logger.info(
                    "coop_ordem_recriada",
                    recriar=[_rotulo(c) for c in recriar],
                    cartas=cartas_no_diario,
                    jogo=autoridade,
                )
                from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                    _recriacao_bloqueada_por_jogo,
                )

                _recriacao_bloqueada_por_jogo(
                    self._daemon,
                    origin="ordem_do_coop",
                    motivo="ordem:" + ",".join(_rotulo(c) for c in recriar),
                )
        elif not chaves_novas:
            self._ultima_recriacao = None
            self._ordem_travada = False
        for chave in recriar:
            self._derrubar_para_renascer(chave)
        for chave in sorted([*recriar, *chaves_novas], key=cartas.__getitem__):
            if chave == _CHAVE_DO_P1:
                self._reerguer_o_p1()
                continue
            jogador = self._players.get(chave)
            if jogador is not None and jogador.vpad is None:
                self._promote_player(jogador)

    def _derrubar_para_renascer(self, chave: str) -> None:
        """Derruba SÓ o vpad de `chave`: o físico segue preso e escondido."""
        if chave == _CHAVE_DO_P1:
            from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
                stop_gamepad_emulation,
            )

            stop_gamepad_emulation(self._daemon, persist=False, release_grab=False)
            self._acompanhar_o_p1()
            return
        jogador = self._players.get(chave)
        if jogador is None or jogador.vpad is None:
            return
        if jogador.motion_reader is not None:
            with contextlib.suppress(Exception):
                jogador.motion_reader.stop()
            jogador.motion_reader = None
        self._zerar_rumble_do_jogador(chave)
        _soltar_o_pad(jogador.vpad)
        with contextlib.suppress(Exception):
            _parar_fora_do_tique(jogador.vpad)
        jogador.vpad = None
        self._levantar(chave)

    def _reerguer_o_p1(self) -> None:
        """O vpad do P1 nasce de novo, com a máscara e o caminho de antes."""
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
            DESFECHOS_EMULACAO_ATIVA,
            reerguer_o_p1,
        )

        desfecho = reerguer_o_p1(self._daemon, motivo="ordem_do_coop")
        if desfecho not in DESFECHOS_EMULACAO_ATIVA:
            logger.warning("coop_ordem_o_p1_nao_voltou", desfecho=desfecho)
        self._acompanhar_o_p1()


    def disable(self) -> None:
        """Desmonta todos os secundários (solta grab, fecha uinput) e restaura"""
        for key in list(self._players):
            self._teardown_player(key)
        for key in list(self._apoios):
            self._fechar_o_apoio(key)
        for chave in list(self._esconderijo):
            self._soltar_o_esconderijo(chave)
        self._revert_player_leds()
        self._led_indisponivel = frozenset()
        self._discover_falhou = False

    def stop_all(self) -> None:
        """O daemon para: a mesa desce, e só se volta com o gadget de cada pad devolvido."""
        self.disable()
        _esperar_as_descidas()

    def _pendurar_a_espera_do_posto(self, ctrl: Any) -> None:
        """A segunda metade do `_garantir_aviso_de_primario`: a pergunta da vaga."""
        pendurar = getattr(ctrl, "set_espera_do_posto", None)
        if callable(pendurar):
            pendurar(self.o_posto_do_p1_espera)
        segurar = getattr(ctrl, "set_o_posto_fica_no_jogo", None)
        if callable(segurar):
            segurar(self.o_posto_fica_no_jogo)
        _pendurar_o_de_fora(self, ctrl)
        logger.debug("coop_aviso_de_primario_ligado")

    def o_posto_do_p1_espera(self, uniq: str) -> bool:
        """O posto do P1 que caiu ESPERA por ele? — a decisão de 24/09/2026.

        `D-2409-O-JOGO-ESPERA-O-LUGAR-GUARDADO`: com o P1
        fora dentro do prazo, o vpad do jogador 1 fica parado à espera dele e o
        P2 continua no vpad 2. São três as decisões de produto que já diziam isso —
        *o primário espera a carta 1* e *o Hefesto manda no número, sempre*
        (23/09), e a linha 17, *os outros três não trocam de número*.

        O backend pergunta sob o `_io_lock` (`_quem_senta_no_posto`), então as
        três perguntas são de memória:

        1. **o co-op está de pé** (`_o_co_op_de_pe`): cada controle tem o
           próprio vpad. Fora do co-op o outro controle é a RESERVA e assume na
           hora — é o gesto do usuário de desligar um e seguir jogando com o outro;
        2. **o jogo está com a autoridade** (o sinal pegajoso da R-04): sem
           jogo, o dono do posto de P1 também navega o PC (a aba Navegação), e
           parar o posto tiraria o mouse de quem ficou por até 30 s sem nenhum
           jogo do outro lado para seguir o número;
        3. **o lugar dele espera na mesa**
           (`ControllerIdentityRegistry.o_lugar_espera`): o prazo, a gente nova
           que refaz a mesa e o «Renumerar agora» são do registro, o mesmo dono
           do número que a tela e a lâmpada mostram.
        """
        return self.o_lugar_do_jogador_espera(uniq)

    def o_posto_fica_no_jogo(self) -> bool:
        """Com o co-op de pé e o jogo na autoridade, o posto de P1 fica com quem joga no boneco 1.

        Quem volta depois do prazo recupera o número na tela, e o boneco espera o jogo soltar
        (D-2409-O-JOGO-ESPERA-O-LUGAR-GUARDADO, D-3009-COM-O-JOGO-O-LUGAR-GUARDADO-ESPERA).
        """
        return self._o_co_op_de_pe() and self._jogo_com_a_autoridade()

    def o_lugar_do_jogador_espera(self, uniq: str) -> bool:
        """O lugar de ``uniq`` espera por ele no vpad? A mesma pergunta para os quatro.

        As três condições de :meth:`o_posto_do_p1_espera`, que é esta mesma
        pergunta aplicada ao primário; o P2 ao P4 a fazem no laço do co-op
        (`_o_lugar_espera_no_vpad`).
        """
        if not self._o_co_op_de_pe() or not self._jogo_com_a_autoridade():
            return False
        registry = getattr(self._daemon, "identity_registry", None)
        pergunta = getattr(registry, "o_lugar_espera", None)
        return callable(pergunta) and bool(pergunta(uniq))

    def _o_co_op_de_pe(self) -> bool:
        """O co-op está de pé: o vpad do P1 de agora, ou a mesa que o laço montou.

        O ato que recria o posto (o PS + R3, o chip do modo, a máscara) para o vpad
        do P1 e põe o novo sem tique no meio, e a leitura do executor que cai ali vê
        o `_gamepad_device` vazio. A mesa segue montada até o `sync` desmontá-la
        (`_was_active`), e só a flag desligada a derruba antes.
        """
        if self.should_be_active():
            return True
        cfg = getattr(self._daemon, "config", None)
        return self._was_active and bool(getattr(cfg, "coop_enabled", False))

    @staticmethod
    def _espera(player: Any) -> bool:
        """O jogador está fora da mesa, com o vpad parado à espera dele?"""
        return bool(getattr(player, "a_espera", False))

    def quem_espera_no_lugar(self) -> frozenset[str]:
        """Os secundários fora da mesa com o vpad parado à espera deles. Só leitura."""
        return frozenset(m for m, p in self._players.items() if self._espera(p))

    def _arrumar_a_mesa_antes_da_ordem(self) -> None:
        """Saem antes da ordem: os cedidos, quem esperava sem lugar e o degradado que volta."""
        self._recolher_os_cedidos()
        self._soltar_quem_nao_espera_mais()
        self.promover_os_degradados()

    def _soltar_quem_nao_espera_mais(self) -> None:
        """Desmonta quem esperava no vpad e o lugar não espera mais, antes da ordem.

        O prazo vencido, o jogo que fechou e o «Renumerar agora» são do
        registro; o vpad sai antes de `_corrigir_a_ordem`, que fecha o buraco
        no mesmo tique, como fechava quando o vpad saía na queda.
        """
        for identity in sorted(self.quem_espera_no_lugar()):
            if not self.o_lugar_do_jogador_espera(identity):
                logger.info("coop_lugar_guardado_venceu", identity=identity)
                self._teardown_player(identity)

    def _segura_ou_espera_no_lugar(
        self, player: _SecondaryPlayer, no_de_agora: str | None
    ) -> bool:
        """A troca de transporte segura primeiro; senão, o lugar guardado espera."""
        if self._segura_na_troca_de_transporte(player, no_de_agora):
            return True
        return self._o_lugar_espera_no_vpad(player, no_de_agora)

    def _o_lugar_espera_no_vpad(
        self, player: _SecondaryPlayer, no_de_agora: str | None
    ) -> bool:
        """O jogador que caiu com o lugar guardado fica com o vpad. Devolve se cuidou dele.

        `D-2410-O-LUGAR-GUARDADO-ESPERA-NOS-QUATRO` (a validar pelo usuário): a
        `D-2409` do posto do P1 vale para o P2, o P3 e o P4. Fora da mesa, o
        vpad fica parado e vivo no lugar dele no jogo; de volta com nó novo, o
        leitor reabre no mesmo vpad. Com o lugar que não espera mais, o
        `teardown` de sempre.
        """
        if player.vpad is None or player.cedido_ao_primario:
            return False
        if no_de_agora is not None and no_de_agora == player.evdev_path and not player.a_espera:
            return False
        if not self.o_lugar_do_jogador_espera(player.identity):
            return False
        if not player.a_espera:
            self._parar_no_lugar(player)
        if no_de_agora is None:
            self._retry_spawn = True
            return True
        if not self._reabrir_no_lugar(player, no_de_agora):
            self._retry_spawn = True
        return True

    def _parar_no_lugar(self, player: _SecondaryPlayer) -> None:
        """Os leitores param e o vpad recebe o quadro neutro e o fim da vibração."""
        player.a_espera = True
        paradas = [lambda: player.reader.set_grab(False), player.reader.stop]
        if player.motion_reader is not None:
            paradas.append(player.motion_reader.stop)
        for parar in paradas:
            try:
                parar()
            except Exception as exc:
                logger.warning("coop_leitor_nao_parou", identity=player.identity, err=str(exc))
        player.motion_reader = None
        self._parar_o_relogio_do_de_fora(player)
        self._zerar_rumble_do_jogador(player.identity)
        vpad = player.vpad
        if vpad is not None:
            try:
                vpad.forward_analog(lx=128, ly=128, rx=128, ry=128, l2=0, r2=0)
                vpad.forward_buttons(frozenset())
            except Exception as exc:
                logger.warning("coop_quadro_neutro_falhou", identity=player.identity,
                               err=str(exc))
        logger.info(
            "coop_player_espera_no_lugar",
            identity=player.identity,
            evdev=player.evdev_path,
            **self._numero_e_indice(player),
        )

    def _reabrir_no_lugar(self, player: _SecondaryPlayer, no: str) -> bool:
        """O físico voltou com ``no``: um leitor novo alimenta o vpad que esperou."""
        from hefesto_dualsense4unix.core.evdev_reader import EvdevReader

        target = None if player.identity.startswith("path:") else player.identity
        reader = EvdevReader(device_path=Path(no), target_uniq=target)
        if not reader.start():
            logger.debug("coop_player_reader_unavailable", identity=player.identity, evdev=no)
            return False
        if not reader.set_grab(True):
            logger.warning("coop_player_grab_refused", identity=player.identity, evdev=no)
            reader.stop()
            return False
        logger.info(
            "coop_player_volta_ao_lugar",
            identity=player.identity,
            old=player.evdev_path,
            new=no,
        )
        player.reader = reader
        player.evdev_path = no
        player.a_espera = False
        self._start_player_motion_reader(player)
        self._armar_o_relogio_do_de_fora(player)
        self._broker_hide_player(player)
        return True

    def promover_os_degradados(self) -> list[str]:
        """O vpad do P2 ao P4 que caiu no `uinput` volta ao `uhid`. Devolve quem saiu.

        A rede do P1 (`gamepad.upgrade_primary_vpad_to_uhid`) estendida aos
        secundários, com as mesmas travas: `uhid_available()`, a R-04 e o
        `REBACKEND_COOLDOWN_SEC`, este POR IDENTIDADE (a rajada de um não segura
        o outro). Quem passa sai pelo `teardown` e renasce no laço com o mesmo
        número. O pad que renasceu de uma promoção e caiu de novo com o
        `/dev/uhid` aberto (o `start` ou o bind, que a trava não vê) não tenta
        mais enquanto estiver na mesa, como o P1, que só tenta na borda.
        """
        from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
            REBACKEND_COOLDOWN_SEC,
            _recriacao_bloqueada_por_jogo,
            controller_allows_uhid,
        )
        from hefesto_dualsense4unix.integrations.uhid_gamepad import uhid_available
        from hefesto_dualsense4unix.integrations.virtual_pad import motivo_da_degradacao

        degradados = [
            (mac, motivo)
            for mac, p in self._players.items()
            if p.vpad is not None
            and not p.cedido_ao_primario
            and not self._espera(p)
            and (motivo := motivo_da_degradacao(p.vpad)) is not None
        ]
        renascidos: set[str] = self.__dict__.setdefault("_renasceu_da_promocao", set())
        sem_volta: set[str] = self.__dict__.setdefault("_promocao_sem_volta", set())
        sem_volta &= set(self._players)
        renascidos -= {m for m, p in self._players.items() if p.vpad is not None} - {
            m for m, _ in degradados
        }
        if not degradados or not controller_allows_uhid(self._daemon) or not uhid_available():
            return []
        carimbos: dict[str, float] = self.__dict__.setdefault("_promovido_em", {})
        agora = time.monotonic()
        promovidos: list[str] = []
        for mac, motivo in degradados:
            if mac in renascidos and motivo != "uhid_indisponivel":
                renascidos.discard(mac)
                sem_volta.add(mac)
                logger.info("vpad_promocao_sem_volta", motivo=motivo, identity=mac)
            if mac in sem_volta:
                continue
            if agora - carimbos.get(mac, float("-inf")) < REBACKEND_COOLDOWN_SEC:
                continue
            player = self._players[mac]
            rotulo = f"P{self.numero_para_o_nome(mac, player.player_index)}"
            if _recriacao_bloqueada_por_jogo(
                self._daemon, origin="hotplug", motivo=f"promocao_uhid:{rotulo}"
            ):
                continue
            carimbos[mac] = agora
            logger.info(
                "vpad_promovendo_para_uhid",
                motivo=motivo,
                identity=mac,
                **self._numero_e_indice(player),
            )
            self._teardown_player(mac)
            renascidos.add(mac)
            promovidos.append(mac)
        if promovidos:
            self._retry_spawn = True
        return promovidos


    def quem_alimenta_cada_vpad(self) -> dict[str, str]:
        """``{MAC que o vpad veste: identidade do físico que o alimenta}``. Só leitura."""
        alimenta: dict[str, str] = {}
        primario = self._primary_identity()
        posto = getattr(self._daemon, "_gamepad_device", None)
        mac = _texto_ou_none(getattr(posto, "mac", None))
        if mac and primario is not None and not primario.startswith("path:"):
            alimenta[mac.lower()] = primario
        for identidade, jogador in list(self._players.items()):
            if jogador.vpad is None or jogador.cedido_ao_primario:
                continue
            mac = _texto_ou_none(getattr(jogador.vpad, "mac", None))
            if mac and not identidade.startswith("path:"):
                alimenta[mac.lower()] = identidade
        return alimenta


    def _numeros_em_duas_passadas(self) -> dict[str, int]:
        """O corpo de `numeros_de_jogador`: quem tem carta fica com a carta, os outros depois."""
        alvos = self._alvos_de_numeracao()
        cartas = {mac: self._numero_da_carta(mac) for mac, _fallback in alvos}
        numeros: dict[str, int] = {}
        usados: set[int] = set()
        for mac, _fallback in alvos:
            carta = cartas[mac]
            if carta is not None and carta not in usados:
                numeros[mac] = carta
                usados.add(carta)
        for mac, fallback in alvos:
            if mac in numeros:
                continue
            numero = self._assento_guardado(mac)
            if numero is None or numero in usados:
                numero = fallback
            while numero in usados:
                numero += 1
            numeros[mac] = numero
            usados.add(numero)
        return {mac: numeros[mac] for mac, _fallback in alvos}

    def _assento_guardado(self, identity: str) -> int | None:
        """O número do assento de `identity` na mesa do registro — ou None."""
        registry = getattr(self._daemon, "identity_registry", None)
        slot_for = getattr(registry, "slot_for", None) if registry is not None else None
        if not callable(slot_for):
            return None
        bruto: Any = None
        with contextlib.suppress(Exception):
            bruto = slot_for(identity, assign=False)
        if isinstance(bruto, int) and not isinstance(bruto, bool) and bruto >= 1:
            return bruto
        return None

    def _repintar_se_o_numero_mudou(self) -> None:
        """A barra de jogador segue o número mesmo sem hotplug (G6)."""
        self.publicar_os_numeros(escrever=True)
        self._acender_quem_espera_o_no()


    _nomes_velhos_ditos: list[tuple[int, int]] | None = None

    def _nomes_que_ficaram_para_tras(self, cartas: Mapping[str, int]) -> dict[str, tuple[int, int]]:
        """Chave da mesa do jogo -> (o número no nome do vpad, o número de agora).

        O nome vai no `UHID_CREATE2` e não se troca vivo
        (:meth:`numero_para_o_nome`): um vpad que nasceu antes de a fila andar
        guarda o número de quando nasceu. Medido no ensaio de queda em
        28/09/2026, nas 24 ordens de chegada dos quatro e sem jogo: a carta 1
        sai além do prazo, a NUM-01 renumera, e os vpads do roxo e do azul
        seguem «Hefesto P3» e «Hefesto P4» com a carta dizendo 2 e 3 — a
        ordem está certa, então o co-op não os recriava. Com o jogo aberto a
        ordem já os recria (o boneco anda junto), e com o `-02` o posto do P1
        é a carta 1.

        O número de agora é o do dono do nome (:meth:`numeros_de_jogador`, o
        mesmo que :meth:`numero_para_o_nome` e o `nome_divergente` leem). O do
        nome é o `vpad_indice` de :func:`identidade_do_vpad`: o `uinput` não
        carrega número no nome e fica de fora.
        """
        numeros = self.numeros_de_jogador()
        primario = self._primary_identity()
        velhos: dict[str, tuple[int, int]] = {}
        for chave in self._mesa_do_jogo.values():
            if chave not in cartas:
                continue
            if chave == _CHAVE_DO_P1:
                vpad = getattr(self._daemon, "_gamepad_device", None)
                dono = primario
            else:
                jogador = self._players.get(chave)
                if jogador is None or jogador.cedido_ao_primario:
                    continue
                vpad, dono = jogador.vpad, chave
            if vpad is None or dono is None or dono.startswith("path:"):
                continue
            no_nome = identidade_do_vpad(vpad)["vpad_indice"]
            agora = numeros.get(dono)
            if no_nome is not None and agora is not None and no_nome != agora:
                velhos[chave] = (no_nome, agora)
        return velhos

    def _a_mesa_esta_assentada(self) -> bool:
        """Nenhum lugar guardado, todo controle com o virtual dele e a lâmpada na mesa.

        A espera da lâmpada só conta enquanto o resto da mesa está assentado: um
        lugar guardado no meio da espera zera o relógio para a saída seguinte.
        """
        if not self._sem_lugar_guardado_e_com_os_virtuais():
            self._lampada_atrasada_desde = None
            return False
        return self._a_lampada_alcancou_a_mesa()

    def _sem_lugar_guardado_e_com_os_virtuais(self) -> bool:
        """Nenhum lugar guardado, e todo controle da mesa com o virtual dele."""
        registro = getattr(self._daemon, "identity_registry", None)
        guardados = getattr(registro, "guardados", None)
        conectados = getattr(registro, "snapshot_connected", None)
        if not callable(guardados) or not callable(conectados):
            return True
        try:
            if guardados():
                return False
            na_mesa = len(conectados())
        except Exception:
            return False
        com_virtual = sum(
            1
            for jogador in self._players.values()
            if jogador.vpad is not None and not jogador.cedido_ao_primario
        )
        if (
            getattr(self._daemon, "_gamepad_device", None) is not None
            and self._primary_identity() is not None
        ):
            com_virtual += 1
        return com_virtual >= na_mesa

    _lampada_atrasada_desde: float | None = None

    def _a_lampada_alcancou_a_mesa(self) -> bool:
        """Todo controle da mesa acende o número que a mesa já lhe dá, ou a espera estourou.

        A carta que o co-op lê é a da lâmpada, que só avança quando o gatilho da
        cor solta a tabela (1,5 s depois da última mudança). Com o último lugar
        guardado vencido e a lâmpada ainda no número velho, o nome do virtual
        renascia com o número intermediário e, soltas as lâmpadas, de novo com o
        final (23/11/2026, 01h19: duas recriações em 2 s). Enquanto a lâmpada
        atrasa, a carta de quem ficou não muda; o teto da espera é o prazo do
        lugar guardado, e quem ENTRA nunca passa por aqui.
        """
        defasados = [
            identity
            for identity in self._identidades_da_mesa_do_jogo()
            if (lampada := self._numero_da_carta(identity)) is not None
            and (mesa := self._assento_guardado(identity)) is not None
            and lampada != mesa
        ]
        if not defasados:
            self._lampada_atrasada_desde = None
            return True
        from hefesto_dualsense4unix.daemon.subsystems.identity import (
            prazo_do_lugar_guardado,
        )

        agora = time.monotonic()
        if self._lampada_atrasada_desde is None:
            self._lampada_atrasada_desde = agora
        return agora - self._lampada_atrasada_desde >= prazo_do_lugar_guardado()

    def _identidades_da_mesa_do_jogo(self) -> list[str]:
        """Quem tem lugar na mesa do jogo, pela identidade do aparelho (o P1 é o primário)."""
        identidades: list[str] = []
        for chave in self._mesa_do_jogo.values():
            identidade = self._primary_identity() if chave == _CHAVE_DO_P1 else chave
            if identidade is not None and not identidade.startswith("path:"):
                identidades.append(identidade)
        return identidades

    def _com_os_nomes_velhos(self, recriar: list[str], cartas: Mapping[str, int]) -> list[str]:
        """`recriar` mais quem tem o nome velho, na ordem do jogo. Só com o jogo SOLTO."""
        if not self._a_mesa_esta_assentada():
            return recriar
        velhos = self._nomes_que_ficaram_para_tras(cartas)
        if not velhos:
            self._nomes_velhos_ditos = None
            return recriar
        piso = min(cartas[chave] for chave in velhos)
        sentados = [chave for _lugar, chave in sorted(self._mesa_do_jogo.items())]
        juntos = [c for c in sentados if c in recriar or cartas.get(c, 0) >= piso]
        nomes = sorted(velhos.values())
        if nomes != self._nomes_velhos_ditos:
            self._nomes_velhos_ditos = nomes
            logger.info("coop_nome_do_virtual_renasce", nomes=nomes, recriados=len(juntos))
        return juntos


    def numero_do_diario(self, identity: str | None, indice: int) -> int:
        """O número que o diário diz para este jogador: o da CARTA."""
        if not identity or identity.startswith("path:"):
            return indice
        return self.numero_para_o_nome(identity, indice)

    def numero_do_primario_no_diario(self) -> int:
        """O número do controle que alimenta o pad do P1, para o diário (1 sem carta)."""
        return self.numero_do_diario(self._primary_identity(), 1)

    def _numero_e_indice(self, player: _SecondaryPlayer) -> dict[str, int]:
        """Os dois campos do diário de um secundário: ``player`` (a carta) e ``indice``."""
        return {
            "player": self.numero_do_diario(player.identity, player.player_index),
            "indice": player.player_index,
        }


    def publicar_os_numeros(self, *, escrever: bool) -> bool:
        """Republica a camada do co-op com os números de agora. Devolve se mudou."""
        if not self._players:
            return False
        ctrl = getattr(self._daemon, "controller", None)
        if not callable(getattr(ctrl, "set_coop_outputs", None)):
            return False
        numeros = self.numeros_de_jogador()
        padroes = {mac: player_led_pattern(numero) for mac, numero in numeros.items()}
        if padroes == self._camada_coop:
            return False
        from hefesto_dualsense4unix.daemon.battery_journal import mascarar_endereco

        diario = logger.info if escrever else logger.debug
        diario(
            "coop_numero_repintado" if escrever else "coop_numero_republicado",
            numeros={mascarar_endereco(m): n for m, n in numeros.items()},
        )
        return self._publicar_camada_coop(padroes, escrever=escrever)


    _apertos_vistos: dict[str, Any] | None = None

    def _botoes_do_edge(self, player: _SecondaryPlayer) -> frozenset[str]:
        """As traseiras e os Fn do Edge deste jogador, que o evdev dele não traz."""
        identidade = getattr(player, "identity", None)
        if getattr(player, "externo", False) or not isinstance(identidade, str):
            return frozenset()
        if identidade.startswith("path:"):
            return frozenset()
        ler = getattr(getattr(self._daemon, "controller", None), "botoes_do_edge", None)
        if not callable(ler):
            return frozenset()
        try:
            return frozenset(ler(identidade))
        except Exception:
            return frozenset()

    def _apertos_vistos_de(self, identity: str) -> Any:
        """O `gamepad.ApertosVistos` deste jogador, criado na primeira entrega."""
        if self._apertos_vistos is None:
            self._apertos_vistos = {}
        vistos = self._apertos_vistos.get(identity)
        if vistos is None:
            vistos = self._apertos_vistos[identity] = ApertosVistos()
        return vistos

    _led_indisponivel: frozenset[str] = frozenset()

    def _o_led_acendeu(
        self, mac: str, node: Any, bits: tuple[bool, bool, bool, bool, bool]
    ) -> bool:
        """Acende pelo sysfs o padrão de ``mac``. O nó que falta se diz uma vez por borda.

        Quem espera no lugar guardado não tem lâmpada, e o ciclo cheio de cada
        tique da espera não o reaplica nem o avisa; a volta é outra borda.
        """
        if self._espera(self._players.get(mac)):
            self._led_indisponivel -= {mac}
            return False
        if node is not None and node.set_players(bits):
            self._led_indisponivel -= {mac}
            return True
        if mac not in self._led_indisponivel:
            self._led_indisponivel |= {mac}
            logger.warning("coop_player_led_indisponivel", identity=mac)
        return False

    _discover_falhou = False

    def _os_nos_do_sysfs(
        self, discover: Callable[[], dict[str, Any]]
    ) -> dict[str, Any] | None:
        """Os nós de LED do sysfs, ou ``None`` se o ``discover`` falhou.

        A falha se diz uma vez por borda, como o nó que falta: enquanto alguém
        espera no lugar guardado o ciclo cheio roda a cada tique, e o aviso saía
        em cada um. Sai de novo só depois de um ``discover`` que funcionou.
        """
        try:
            nodes = discover()
        except Exception as exc:
            if not self._discover_falhou:
                self._discover_falhou = True
                logger.warning("coop_player_led_discover_falhou", err=str(exc))
            return None
        self._discover_falhou = False
        return nodes

    def _acender_quem_espera_o_no(self) -> None:
        """O jogador presente cujo nó de LED faltou acende o número quando o nó aparece.

        No caminho do sysfs, o nó de quem volta ao lugar pode aparecer depois do
        ciclo cheio da volta, e nenhum outro ciclo cheio viria até a próxima
        mudança de mesa. Só há ``discover`` aqui enquanto alguém está em
        ``_led_indisponivel``; aceso, ele sai dali e não se reescreve.
        """
        if not self._led_indisponivel or not self._players:
            return
        ctrl = getattr(self._daemon, "controller", None)
        if callable(getattr(ctrl, "set_coop_outputs", None)):
            return
        from hefesto_dualsense4unix.core import sysfs_leds

        nodes = self._os_nos_do_sysfs(sysfs_leds.discover)
        if nodes is None:
            return
        numeros = self.numeros_de_jogador()
        self._led_indisponivel &= frozenset(numeros)
        for mac in sorted(self._led_indisponivel):
            bits = player_led_pattern(numeros[mac])
            if self._o_led_acendeu(mac, nodes.get(mac), bits):
                self._leds_overridden = True

    def _carta_de_quem_espera(self, chave: str, lugar: int | None) -> int | None:
        """O lugar do jogo de quem espera no vpad conta como a carta dele, como o posto do P1.

        A lâmpada do ausente não tem número (`numero_da_lampada` dá ``None``), e
        sem isto `_ordenar` saía cedo enquanto alguém esperava. Só com o jogo na
        autoridade, como o posto vago: sem a autoridade, quem espera fica fora dos `fixos`
        e a ordem recriaria o vpad parado; `_ordenar` sai cedo até o `sync` soltá-lo.
        """
        if lugar is None or chave not in self.quem_espera_no_lugar():
            return None
        if not self._jogo_com_a_autoridade():
            return None
        return lugar + 1


from hefesto_dualsense4unix.core.ativacao_de_botao import (  # noqa: E402
    alguma as alguma_ativacao,
)
from hefesto_dualsense4unix.core.curva_do_analogico import (  # noqa: E402
    alguma as alguma_curva,
)
from hefesto_dualsense4unix.core.filtro_de_botao import (  # noqa: E402
    alguma as alguma_filtro,
)
from hefesto_dualsense4unix.core.physical_report_reader import (  # noqa: E402
    a_peca_calou,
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
from hefesto_dualsense4unix.daemon.subsystems.gamepad import (  # noqa: E402
    ApertosVistos,
    aplicar_o_movimento,
    aplicar_o_toque,
    ativar_o_botao,
    com_os_acionadores,
    cortar_pelo_limiar,
    entregar_os_analogicos,
    filtrar_o_botao,
    gatilhos_dos_acionadores,
    moldar_os_analogicos,
    o_pad_da_peca_muda_repousa,
    ralos_do_mic,
    sem_o_eixo_do_gesto,
    sem_o_gesto_do_ps,
    soltar_a_ativacao,
    somar_os_apoios_no_snapshot,
    trava_da_entrada,
)
from hefesto_dualsense4unix.daemon.subsystems.navegacao_interna import (  # noqa: E402
    roubar_o_que_navega,
)


def _numeros_sem_vpad(
    daemon: DaemonProtocol, controllers: Sequence[Mapping[str, object]]
) -> list[int | None]:
    """O número de cada controle quando NÃO há gamepad virtual de pé.

    COOP-NA-CONEXAO-NATIVA-01 (06/09/2026), Caminho B. Sem vpad há DOIS estados
    diferentes, e até hoje os dois devolviam ``None``:

    - **Controlar o PC** (desktop): o controle mexe no PC, não há jogo do outro
      lado e não há jogador nenhum — ``None`` continua sendo a resposta certa;
    - **Conexão Nativa (Sony)**: o jogo abre o controle FÍSICO e fala direto com
      ele. Não há intermediário, mas há controle na mão de alguém, e o número
      dele **já está calculado** — o ``identity_registry`` é chaveado pelo MAC e
      não consulta modo nenhum (``daemon/lifecycle.py:4359-4360`` roda o
      ``_sync_identity_registry`` antes do gate de conexão, a cada 2 s). Era
      dado pronto que a tela não publicava.

    **A PREMISSA QUE CAIU, e estava escrita:** o docstring de
    :func:`resolve_player_numbers` dizia *"sem gamepad virtual (modo
    desktop/nativo): não existe jogador"*. Isso é verdade do desktop e falso da
    Conexão Nativa — o modo mais fiel ao aparelho era o único em que a tela
    dizia que ninguém era jogador.

    **LEITURA PURA, e o ``assign=False`` é o que a mantém assim:** perguntar o
    número não pode dar lugar na fila a ninguém. É o mesmo contrato do
    ``ipc_handlers._player_slot_for``, e é por ele que o ``player`` e o
    ``player_slot`` do payload passam a concordar neste modo, em vez de
    discordarem sem que a tela saiba por quê.

    **O ``is not True`` é literal de propósito:** com o daemon dublado por
    ``MagicMock``, ``is_native_mode()`` devolve um mock TRUTHY, e um ``if`` solto
    numeraria a mesa inteira num teste que nunca falou de modo nenhum. Mesma
    blindagem do ``isinstance(number, int)`` do irmão abaixo.

    **E O GATE DO CO-OP CONTINUA FECHADO NESTE MODO — §9 da sprint, e é decisão,
    não a metade que faltou.** Se você veio até aqui para *"ligar o co-op na
    Conexão Nativa"* abrindo o :meth:`CoopManager.should_be_active`, esse
    caminho não existe: o mecanismo do co-op desta casa é *grab do físico + um
    vpad por jogador* (``_spawn_player``), e pôr-se no meio é exatamente o que a
    Conexão Nativa dispensa — abrir aquele gate **desfaria o modo que o usuário
    pediu**, pela mesma razão que já mantém a exceção de
    ``lifecycle.py:2096-2097``. Ou o jogo conta os dois físicos sozinho, ou
    alguém tem de estar no meio (o Caminho D, que é oferta e continua sem a
    palavra de produto). A régua que trava isto é
    ``tests/unit/test_o_coop_vive_na_conexao_nativa.py``.

    **POR QUE ESTE PARÁGRAFO MORA AQUI e não lá em cima**, que é onde ele
    seria lido primeiro: ``docs/data/mapa-controles.csv`` cita
    o ``coop.py`` por FAIXA de linha, e uma linha
    acrescentada antes das seis apodrece as seis citações no portão
    ``citacoes-de-linha``. O mapa é da SPECS-A-PROCEDENCIA-01 e não se edita
    daqui — logo o topo deste arquivo está congelado para quem não o possui.
    Medido nesta leva, com o portão vermelho na mão.
    """
    vazio: list[int | None] = [None] * len(controllers)
    nativo = getattr(daemon, "is_native_mode", None)
    if not callable(nativo):
        return vazio
    ligado: Any = None
    with contextlib.suppress(Exception):
        ligado = nativo()
    if ligado is not True:
        return vazio
    registro = getattr(daemon, "identity_registry", None)
    slot_for = getattr(registro, "slot_for", None) if registro is not None else None
    if not callable(slot_for):
        return vazio
    fora: list[int | None] = []
    for ctrl in controllers:
        uniq = ctrl.get("uniq")
        if not bool(ctrl.get("connected")) or not isinstance(uniq, str):
            fora.append(None)
            continue
        bruto: Any = None
        with contextlib.suppress(Exception):
            bruto = slot_for(uniq, assign=False)
        certo = isinstance(bruto, int) and not isinstance(bruto, bool) and bruto > 0
        fora.append(bruto if certo else None)
    return fora


def resolve_player_numbers(
    daemon: DaemonProtocol, controllers: Sequence[Mapping[str, object]]
) -> list[int | None]:
    """Número do jogador que o JOGO vê, para cada controle de `controllers`."""
    if getattr(daemon, "_gamepad_device", None) is None:
        return _numeros_sem_vpad(daemon, controllers)
    connected = [bool(c.get("connected")) for c in controllers]
    coop_on = bool(getattr(getattr(daemon, "config", None), "coop_enabled", False))
    manager = getattr(daemon, "_coop_manager", None)
    if not coop_on or manager is None:
        return [1 if ok else None for ok in connected]
    index_by_mac = manager.player_indexes()
    out: list[int | None] = []
    for ctrl, ok in zip(controllers, connected, strict=True):
        uniq = ctrl.get("uniq")
        number = index_by_mac.get(uniq) if ok and isinstance(uniq, str) else None
        out.append(
            number if isinstance(number, int) and not isinstance(number, bool) else None
        )
    return out


def anotar_o_nascimento(daemon: Any, ms: float | None) -> None:
    """O tempo do nascimento que saiu do tique vai ao contador do store, para o doctor.

    `vpad.nascimento_ms_total` SOMA os nascimentos (a média é ele sobre `vpad.nascimentos`).
    `ms=None` é o pad que nasceu na borda (fora do laço), que não se conta.
    """
    store = getattr(daemon, "store", None)
    bump = getattr(store, "bump", None)
    if not callable(bump) or ms is None:
        return
    try:
        bump("vpad.nascimentos")
        bump("vpad.nascimento_ms_total", round(ms))
    except Exception as exc:
        logger.debug("vpad_nascimento_nao_contado", err=str(exc))


def descobrir_os_nos() -> tuple[dict[str, Path], dict[str, EntradaDeFora]]:
    """A descoberta inteira da mesa: os DualSense e os de fora. Abre todo nó; fora do laço."""
    from hefesto_dualsense4unix.core.evdev_reader import discover_dualsense_evdevs

    return discover_dualsense_evdevs(), externos_que_ganham_virtual()


def externos_que_ganham_virtual() -> dict[str, EntradaDeFora]:
    """Identidade -> (nó evdev, hidraw, par VID/PID) de cada Pro Controller e 8BitDo na mesa."""
    from hefesto_dualsense4unix.core.evdev_reader import ESPECIE_EXTERNAL, discover_gamepads

    return os_que_ganham_virtual(discover_gamepads(especie=ESPECIE_EXTERNAL))


def os_que_ganham_virtual(vistos: Iterable[Any]) -> dict[str, EntradaDeFora]:
    """Dos controles de fora vistos, os que entram no co-op com pad virtual.

    D-3010-OS-EXTERNOS-GANHAM-CONTROLE-VIRTUAL: o Pro Controller e o 8BitDo, só os que se
    identificam pelo endereço (o clone de endereço sintético segue nativo). O par VID/PID vai
    ``None`` quando um controle de fora que fica nativo tem o mesmo par: escondê-lo do SDL
    sumiria com o nativo.
    """
    from hefesto_dualsense4unix.app.actions.external_controllers import ganha_controle_virtual
    from hefesto_dualsense4unix.core.evdev_reader import ESPECIE_EXTERNAL

    de_fora = [gp for gp in vistos if gp.especie == ESPECIE_EXTERNAL]
    ganham = [
        gp
        for gp in de_fora
        if len(gp.identidade) == 12
        and all(c in "0123456789abcdef" for c in gp.identidade)
        and ganha_controle_virtual(gp.como_entrada_de_inventario())
    ]
    nativos = {_par_do_visto(gp) for gp in de_fora if gp not in ganham}
    return {
        gp.identidade: (
            gp.evdev_path,
            gp.hidraw,
            par if (par := _par_do_visto(gp)) not in nativos else None,
        )
        for gp in ganham
    }


def _par_do_visto(gp: Any) -> tuple[int, int] | None:
    textos = (str(gp.vid), str(gp.pid))
    if not all(0 < len(t) <= 4 and all(c in "0123456789abcdefABCDEF" for c in t) for t in textos):
        return None
    vid, pid = (int(t, 16) for t in textos)
    return (vid, pid) if vid and pid else None


def get_coop_manager(daemon: DaemonProtocol) -> CoopManager:
    """Retorna o `CoopManager` do daemon, criando-o sob demanda (lazy)."""
    manager = getattr(daemon, "_coop_manager", None)
    if manager is None:
        manager = CoopManager(daemon)
        daemon._coop_manager = manager
    return manager


def numero_do_nome_do_primario(daemon: Any, fallback: int = 1) -> int:
    """O número que vai DENTRO do nome do vpad do P1. A-MESMA-LINGUA-01."""
    manager = getattr(daemon, "_coop_manager", None)
    if not isinstance(manager, CoopManager):
        return fallback
    try:
        identity = manager._primary_identity()
        if identity is None or identity.startswith("path:"):
            return fallback
        return manager.numero_para_o_nome(identity, fallback)
    except Exception as exc:
        logger.debug("numero_do_nome_do_primario_falhou", err=str(exc))
        return fallback


_CHAVE_DO_P1 = "<p1>"


def _so_hex(valor: str) -> str:
    """A chave de comparação de um endereço: só os dígitos hex, em minúsculas."""
    return "".join(ch for ch in valor.lower() if ch in "0123456789abcdef")


def _rotulo(chave: str) -> str:
    return "p1" if chave == _CHAVE_DO_P1 else chave


def _a_mesa_depois(
    mesa: Mapping[int, str],
    recriar: Sequence[str],
    nascer: Sequence[str],
    cartas: Mapping[str, int],
    *,
    compacta: bool,
) -> dict[int, str]:
    """Lugar do jogo -> chave depois de derrubar `recriar` e nascer o resto."""
    restam = {lugar: c for lugar, c in mesa.items() if c not in recriar}
    if compacta:
        restam = dict(enumerate(c for _lugar, c in sorted(restam.items())))
    livre = 0
    for chave in sorted([*recriar, *nascer], key=cartas.__getitem__):
        while livre in restam:
            livre += 1
        restam[livre] = chave
    return dict(sorted(restam.items()))


def _em_ordem(numeros: Sequence[int]) -> bool:
    return all(a <= b for a, b in pairwise(numeros))


def _fora_do_boneco(depois: Mapping[int, str], cartas: Mapping[str, int]) -> int:
    """Quantos o jogo mexe num boneco que não é o número da carta deles."""
    return sum(1 for lugar, chave in depois.items() if lugar != cartas[chave] - 1)


def _a_faixa(
    mesa: Mapping[int, str],
    cartas: Mapping[str, int],
    nascer: Sequence[str],
    fixos: frozenset[str],
    melhor: tuple[int, list[str], bool],
) -> tuple[int, list[str], bool]:
    """O plano por FAIXA de cartas, para quando o sufixo deixa gente fora do boneco.

    Vale também na mesa fora de ordem: só entra a faixa que senta cada recriado no boneco da
    carta dele e deixa a mesa em ordem.
    """
    sentados = [c for _lugar, c in sorted(mesa.items())]
    limites = sorted({*(cartas[c] for c in sentados), *(cartas[c] for c in nascer)})
    for i, piso in enumerate(limites):
        for teto in limites[i:]:
            faixa = [c for c in sentados if piso <= cartas[c] <= teto and c not in fixos]
            depois = _a_mesa_depois(mesa, faixa, nascer, cartas, compacta=False)
            if any(lugar != cartas[c] - 1 for lugar, c in depois.items() if c in faixa):
                continue
            if not _em_ordem([cartas[c] for c in depois.values() if c not in fixos]):
                continue
            fora = _fora_do_boneco(depois, cartas)
            if (fora, len(faixa)) < (melhor[0], len(melhor[1])):
                melhor = (fora, faixa, _em_ordem([cartas[c] for c in depois.values()]))
    return melhor


def planejar_a_ordem(
    mesa: Mapping[int, str],
    cartas: Mapping[str, int],
    nascer: Sequence[str] = (),
    *,
    fixos: frozenset[str] = frozenset(),
    compacta: bool = False,
) -> tuple[list[str], bool]:
    """Quem recriar para o jogo ver as cartas em ordem — e se a ordem fecha inteira."""
    sentados = [c for _lugar, c in sorted(mesa.items())]
    lugar_de = {c: lugar for lugar, c in mesa.items()}
    limites = sorted({*(cartas[c] for c in sentados), *(cartas[c] for c in nascer)})
    candidatos = [max(limites, default=0) + 1, *reversed(limites)]
    melhor: tuple[int, list[str], bool] | None = None
    for t in candidatos:
        recriar = [c for c in sentados if cartas[c] >= t and c not in fixos]
        if melhor is not None and any(
            lugar_de[c] == cartas[c] - 1 for c in recriar if c not in melhor[1]
        ):
            break
        depois = _a_mesa_depois(mesa, recriar, nascer, cartas, compacta=compacta)
        if not _em_ordem([cartas[c] for c in depois.values() if c not in fixos]):
            continue
        fora = _fora_do_boneco(depois, cartas)
        if melhor is None or fora < melhor[0]:
            melhor = (fora, recriar, _em_ordem([cartas[c] for c in depois.values()]))
    if melhor is None:
        return [], False
    if melhor[0] and not compacta:
        melhor = _a_faixa(mesa, cartas, nascer, fixos, melhor)
    return melhor[1], melhor[2]


__all__ = [
    "CoopManager",
    "calibration_cache",
    "descobrir_os_nos",
    "get_coop_manager",
    "numero_do_nome_do_primario",
    "planejar_a_ordem",
    "player_led_pattern",
    "resolve_player_numbers",
]


def _o_de_fora_calou_ou_voltou(player: Any, *, calou: bool) -> None:
    """O relógio do mudo do controle de fora virou: o pad do uhid recebe o repouso, ou a volta.

    O pad uinput se resolve em `o_pad_da_peca_muda_repousa`, que o leva ao centro a cada tique; o
    do uhid e do gadget só repousa pelo próprio `soltar_por_mudo`, que o leitor do hidraw chama e
    o do nó de movimento não tem pad para chamar. Uma vez por virada, no jogador que a viu: quem
    não é de fora, ou não tem relógio, nunca passa por aqui. Nunca levanta.
    """
    if not getattr(player, "externo", False):
        return
    if calou == getattr(player, "calou_pelo_relogio", False):
        return
    pad = getattr(player, "vpad", None)
    if pad is None:
        return
    player.calou_pelo_relogio = calou
    logger.info(
        "coop_de_fora_calou" if calou else "coop_de_fora_voltou",
        identity=getattr(player, "identity", "?"),
    )
    virar = getattr(pad, "soltar_por_mudo" if calou else "voltar_do_mudo", None)
    if not callable(virar):
        return
    try:
        virar()
    except Exception as exc:
        logger.warning("coop_de_fora_repouso_falhou", err=str(exc))


def _soltar_o_pad(vpad: Any) -> None:
    """O pad emprestado fica de pé e sem nada apertado."""
    if vpad is None:
        return
    try:
        vpad.forward_buttons(frozenset())
        vpad.forward_analog(lx=128, ly=128, rx=128, ry=128, l2=0, r2=0)
    except Exception as exc:
        logger.warning("coop_quadro_neutro_falhou", err=str(exc))


def ralo_do_p1_de_fora(daemon: Any) -> Callable[[int, int], None] | None:
    """O ralo do rumble do pad do P1 quando um controle de fora o dirige."""
    manager = getattr(daemon, "_coop_manager", None)
    if not isinstance(manager, CoopManager):
        return None
    player = manager.o_de_fora_no_p1()
    ralo = getattr(player, "ralo_do_p1", None)
    return ralo if callable(ralo) else None


def _parar_fora_do_tique(vpad: Any) -> None:
    """O `stop` do vpad de quem sai no `sync`, que roda no laço do tique: a devolução
    do gadget ao broker vai à fila da descida (`uhid_gamepad.parar_fora_do_tique`)."""
    from hefesto_dualsense4unix.integrations.uhid_gamepad import parar_fora_do_tique

    parar_fora_do_tique(vpad)


def _esperar_as_descidas() -> None:
    """O `stop_all` espera a descida de quem saiu antes, e a dos que ele acabou de parar."""
    from hefesto_dualsense4unix.integrations.uhid_gamepad import esperar_as_descidas

    esperar_as_descidas()


def _o_lugar_1_guardado(daemon: Any) -> bool:
    """O número 1 ainda espera quem saiu; o registro que não responde conta como espera.

    Só o lugar 1 segura o pad do P1: o guardado de outro número não atrasa quem senta nele, como o
    DualSense que assume o posto. Sem registro de identidade não há lugar guardado a esperar.
    """
    pergunta = getattr(getattr(daemon, "identity_registry", None), "o_lugar_1_espera", None)
    if not callable(pergunta):
        return False
    try:
        return bool(pergunta())
    except Exception as exc:
        logger.warning("coop_lugar_guardado_ilegivel", err=str(exc))
        return True


def _quem_senta_no_p1_vago(manager: CoopManager) -> list[str]:
    """Na carta, primeiro quem não tem pad; depois quem joga no pad próprio e não espera."""
    jogadores = [(m, p) for m, p in manager._players.items() if p.externo]
    sem_pad = [m for m, p in jogadores if p.vpad is None]
    proprio = [m for m, p in jogadores if p.vpad is not None and not manager._espera(p)]
    return manager._na_ordem_da_carta(sem_pad) or manager._na_ordem_da_carta(proprio)


def _assumir_o_p1(player: Any) -> None:
    """O de fora que jogava no pad próprio larga esse pad antes de dirigir o do P1."""
    if player.vpad is None:
        return
    logger.info("coop_externo_assume_o_p1", identity=player.identity)
    try:
        _parar_fora_do_tique(player.vpad)
    except Exception as exc:
        logger.warning("coop_pad_proprio_nao_desceu", identity=player.identity, err=str(exc))
    player.vpad = None


def o_p1_fica_com_o_de_fora(manager: CoopManager) -> bool:
    """O controle de fora segue no boneco 1 quando um DualSense chega com o jogo aberto.

    O assento é do jogador, não do tipo de controle (D-3009-COM-O-JOGO-O-LUGAR-GUARDADO-ESPERA):
    quem chega senta no primeiro lugar livre; sem jogo, a carta manda.
    """
    return manager.o_de_fora_no_p1() is not None and manager.o_posto_fica_no_jogo()


def _o_posto_sem_mac(manager: CoopManager, primary: str | None) -> bool:
    """O posto sem primário espera o MAC, salvo quando o de fora segue no boneco 1."""
    if primary is not None and not primary.startswith("path:"):
        return False
    ctrl = getattr(manager._daemon, "controller", None)
    return bool(getattr(ctrl, "primary_uniq", None)) or not o_p1_fica_com_o_de_fora(manager)


def _largar_o_p1_do_de_fora(manager: CoopManager) -> None:
    """O de fora larga o pad do P1 com o quadro neutro antes do primeiro despacho do DualSense.

    O aviso de troca de primário pode vir do fio do hotplug: quem espera fora da mesa só se desmonta
    no ``sync``, no laço do tique, como os cedidos (``_recolher_os_cedidos``).
    """
    de_fora = manager.o_de_fora_no_p1()
    if de_fora is not None and not manager._espera(de_fora):
        manager._devolver_o_p1(de_fora)


def _pendurar_o_de_fora(manager: CoopManager, ctrl: Any) -> None:
    pendurar = getattr(ctrl, "set_o_p1_com_o_de_fora", None)
    if callable(pendurar):
        pendurar(lambda: o_p1_fica_com_o_de_fora(manager))


def o_p1_e_do_de_fora(daemon: Any) -> bool:
    """O pad do P1 é dirigido por um controle de fora, sem primário no backend."""
    manager = getattr(daemon, "_coop_manager", None)
    if not isinstance(manager, CoopManager):
        return False
    player = manager.o_de_fora_no_p1()
    if player is None or getattr(getattr(daemon, "controller", None), "primary_uniq", None):
        return False
    return player.vpad is not None and player.vpad is getattr(daemon, "_gamepad_device", None)


def _a_mesa_tem_dualsense(manager: CoopManager) -> bool:
    """Há DualSense na mesa, pelo backend que já sabe, sem varrer `/dev/input` no tique.

    O backend que não descreve a mesa cede a quem o co-op sentou.
    """
    if manager._algum_dualsense_conectado():
        return True
    ctrl = getattr(manager._daemon, "controller", None)
    if callable(getattr(ctrl, "describe_controllers", None)):
        return False
    return any(not p.externo for p in manager._players.values())


def _o_posto_espera_o_mac(manager: CoopManager, primary: str | None) -> bool:
    """O posto sem MAC com DualSense na mesa espera sem varrer: a varredura não muda a espera."""
    return _o_posto_sem_mac(manager, primary) and _a_mesa_tem_dualsense(manager)
