"""Subsystem: o nó de som de CADA DualSense — e ele não sabe o que é transporte.

SOM-QUE-SAI-01. Embrulha :mod:`integrations.alto_falante_bt` no contrato
``Subsystem`` do daemon (``start``/``stop``/``is_enabled``). É fino de
propósito: toda a lógica de PipeWire, Opus e protocolo mora no módulo de
integração, que roda igual pelo CLI, pela interface ou por aqui. Espelho de
``daemon/subsystems/bt_mic.py``, a metade de ENTRADA, que **não é tocada**.

O DEFEITO QUE ELE EXISTE PARA MATAR
------------------------------------
A placa ALSA do DualSense é do **TRANSPORTE**, não da unidade — medido por
INVERSÃO em 15/08/2026, com os quatro aparelhos trocados de braço: quem foi
para o fio ganhou placa, quem foi para o ar perdeu. A consequência para quem
joga é a que esta sprint ataca: **quem joga tira o cabo no meio da partida e o
dispositivo de saída que o jogo escolheu desaparece do sistema.** Não é o som
que fica ruim — é a rota que some debaixo do jogo.

Depois deste subsystem, o jogo aponta para **um nó que não sai do lugar**: o
nome vem do ``uniq`` do controle (``hefesto_som_<marca>``), e o cabo, o rádio e
o "não tem para onde ir" acontecem por baixo dele. É o mesmo contrato do
gamepad virtual, que é o precedente citado: o jogo escolhe um
dispositivo, não um transporte (``integrations/virtual_pad.py``).

AS TRÊS DECISÕES DE PRODUTO, TODAS CURTAS
-----------------------------------------
``D-0609-O-NO-DE-SOM-VIVE-COM-O-CONTROLE`` (06/09/2026, por delegação,
reversível numa frase — ``docs/data/decisoes-de-produto.csv:213``):

1. **REVERTIDA EM 08/09/2026.** Dizia que o nó vive só enquanto há
   controle — decisão por DELEGAÇÃO, e declarada reversível numa frase. A
   reversão está em `D-0809-O-NO-DE-SOM-POR-CONTROLE-VIVE-
   SEMPRE`, com as cinco aceitas: **nó que some quebra o jogo que o
   escolheu.** O que vai e volta é a ROTA, e o nó fica;
2. **no cabo ele não vira saída padrão.** ``priority.session`` baixa
   (``integrations.alto_falante_bt.PRIORIDADE_SESSAO_DO_SOM``). Publicar o nó
   é uma coisa; mandar o som do sistema para ele é outra, e a segunda é do usuário;
3. **o degrau é o ``0x36`` combinado desde 03/10/2026**: o som e a háptica do
   controle num relatório só, com o ``0x10`` em todo quadro (provado no aparelho), e é ele que a
   ``PonteDeSomPorRadio`` que este subsystem sobe por
   controle no rádio escreve.

O QUE ELE NÃO FAZ, E É METADE DO VALOR DE LER ISTO
---------------------------------------------------
* **não escreve no aparelho do cabo.** No cabo o som é da placa USB do
  próprio controle; no rádio, :meth:`AltoFalanteSubsystem._casar_as_pontes`
  sobe uma ``PonteDeSomPorRadio`` por controle, e é a ponte que escreve o
  ``0x36`` no hidraw. A régua que fica é a da
  **FALÁCIA DO CANAL QUE RESPONDE** — concluir que, porque um canal
  responde, ele FAZ o que se esperava dele: o mapa segura o degrau em
  ``MONTOU`` até a orelha do usuário ouvir o caminho inteiro do produto
  (``audio.saida_dedicada@dualsense``, AS-FRASES-QUE-O-ENSAIO-ACHOU-01);
* **PASSOU A LIGAR — 09/09/2026, SOM-POR-CONTROLE-01.** Esta linha dizia *"não
  liga o monitor ao sink USB do controle no cabo"*, e era verdade: o
  ``module-loopback`` e o casamento por dispositivo USB estavam fora da posse
  daquela sprint. Estão dentro desta. Quem resolve a rota é
  ``integrations.alto_falante_bt.rota_do_no`` — uma pergunta, um dono;
* **não escolhe o número do rótulo.** O «Controle N» de «Alto-falante do
  Controle N» é a conta DA CASA, e este subsystem só a alcança — ver
  :meth:`AltoFalanteSubsystem.numero_do_assento` e
  ``daemon/subsystems/base.numero_do_assento_na_mesa``.

UM DONO DO CICLO DE VIDA — 28/09/2026 (O-ALTO-FALANTE-TEM-UM-CAMINHO-SO-01)
--------------------------------------------------------------------------
O nó de som de cada controle, no cabo e no rádio, de um a quatro, nasce e
morre AQUI (:class:`GerenciadorDeNosDeSom`), por
:class:`~integrations.alto_falante_bt.SinkVirtualPipeWire`. O segundo
publicador que existia — o plano da janela em ``app/audio_saida``
(``plano_de_publicacao``, ``argv_para_publicar_o_no``) — nunca foi executado
por ninguém e saiu; as invariantes dele são cobradas deste gerenciador em
``tests/unit/test_o_alto_falante_virtual_esconde_o_transporte.py``, contra um
servidor de som de mentira.

O ÓRFÃO GANHOU A ROTA, E DEPOIS GANHOU AS TRÊS LINHAS DO REGISTRO
------------------------------------------------------------------
**As duas razões de 07/09 para não o ligar caíram em 09/09**, e as duas eram
razões de verdade:

* *"sem o ``module-loopback``, o nó publicado é um sumidouro"* — agora
  :class:`~integrations.alto_falante_bt.SinkVirtualPipeWire` sobe o loopback
  junto, e a pergunta *"onde este nó entrega?"* passou a ter **um** dono
  (``integrations.alto_falante_bt.rota_do_no``). Eram duas respostas
  escritas; ficou uma;
* *"os quatro nascem com o MESMO rótulo"* — agora cada um nasce «Alto-falante
  do Controle N», com o número do ASSENTO, pelo mesmo gancho do «Microfone do
  Controle N» (decisão de 09/09, *"4a"*).

**ELE DEIXOU DE SER ÓRFÃO EM 10/09/2026 — SOM-FIADO-01.** As três linhas do
registro existem, e são as três que a receita exige:
``daemon/subsystems/__init__.py`` (a lista), ``daemon/lifecycle.py``
(o ``_safe_start("alto_falante", …)`` no ``run()``) e ``daemon/connection.py``
(o ``_stop_alto_falante`` no ``shutdown()``). Fazer só duas é a armadilha que o
``subsystems/__init__.py`` nomeia: sobe o subsystem e nunca o para, e o nó fica
na lista de saída do sistema **depois de o daemon morrer**.

**E EM 12/09/2026 O DAEMON PASSOU A ENTRAR PELO CONSTRUTOR** (TRES-CONTAS-PARA-
UM-NUMERO-01): é por ele que o «Controle N» do rótulo chega ao mesmo número do
cartão do controle, perguntando o ``player_slot`` ao ``identity_registry``.

A régua que trava o par continua sendo
``tests/unit/test_o_no_de_som_nao_nasce_sumidouro.py`` — e sempre permitiu
esta cura: não proíbe ligar o subsystem, trava o PAR — se ele subir,
o nó tem de ter rota.
"""

from __future__ import annotations

import asyncio
import contextlib
import functools
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from hefesto_dualsense4unix.core.relogio_da_conexao import HAPTICA, RELOGIO
from hefesto_dualsense4unix.daemon.ganho_da_haptica import GANHO
from hefesto_dualsense4unix.daemon.subsystems import padroes_de_vibracao
from hefesto_dualsense4unix.daemon.subsystems.base import numero_do_assento_na_mesa
from hefesto_dualsense4unix.daemon.subsystems.diario_do_corpo import (
    RECUSA_FORCA_ZERO,
    RECUSA_JOGO_NO_ENDPOINT,
    RECUSA_RADIO_CEDE,
    RECUSA_SEM_APARELHO,
    RECUSA_SEM_ENDPOINT,
    RECUSA_SEM_TOCADOR,
    TOCOU,
    DesfechoDoCorpo,
)
from hefesto_dualsense4unix.profiles import formas_de_haptica
from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:
    from hefesto_dualsense4unix.daemon.context import DaemonContext
    from hefesto_dualsense4unix.daemon.lifecycle import DaemonConfig

logger = get_logger(__name__)


def _mesmo_controle(a: object, b: object) -> bool:
    """Os dois endereços são o mesmo controle, pelos dígitos (``norm_mac``, o dono da chave)."""
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    if not a or not b:
        return False
    return (norm_mac(str(a)) or str(a).lower()) == (norm_mac(str(b)) or str(b).lower())


RECONCILIA_S = 60.0

CONFIRMA_A_SAIDA_S = 5.0

ESPERA_DA_VOLTA_S = 2.0

_O_QUE_A_VOLTA_OUVE: tuple[str, ...] = ("sinks", "sink-inputs", "server")

_O_QUE_ACORDA_A_VOLTA: tuple[str, ...] = ("sinks", "server")

RECUSA_DA_PONTE_S = 60.0

SO_EFEITOS_DE_FABRICA = True

RECUO_DO_OUVIDO_SEM_FONTE_S = 5.0

OLHAR_S = 5.0

PAR_DO_TESTE_DA_HAPTICA: tuple[int, int] = (127, 127)

ENERGIA_DO_TESTE = 1.0
DURACAO_DO_TOQUE_DO_TESTE_MS = 40
HZ_DO_GRAVE_DO_TESTE = 80
MS_DO_GRAVE_DO_TESTE = 50
MS_ENTRE_VOLTAS_DO_TESTE = 60
FRASE_SEM_EFEITO_NO_TESTE = (
    "O efeito háptico deste controle está em "
    f"«{formas_de_haptica.ROTULOS[formas_de_haptica.SEM_EFEITO]}»: "
    f"{formas_de_haptica.DICAS[formas_de_haptica.SEM_EFEITO].lower()}.")


@functools.lru_cache(maxsize=1)
def _amostras_do_teste(forma: str) -> Any:
    """Uma volta do teste: o grave do Som no corpo, ou a forma e o silêncio até a próxima."""
    from array import array

    if forma == formas_de_haptica.SOM_NO_CORPO:
        return _grave_do_teste()
    volta = formas_de_haptica.amostras(forma, ENERGIA_DO_TESTE, DURACAO_DO_TOQUE_DO_TESTE_MS)
    volta.extend(array("f", bytes(4 * (formas_de_haptica.TAXA * MS_ENTRE_VOLTAS_DO_TESTE // 1000))))
    return volta


@functools.lru_cache(maxsize=1)
def _grave_do_teste() -> Any:
    """Um trecho de grave (seno de 80 Hz, mono) no teto do susto do Som no corpo, o do jogo."""
    import math
    from array import array
    teto = formas_de_haptica.teto_do_susto()
    n = formas_de_haptica.TAXA * MS_DO_GRAVE_DO_TESTE // 1000
    passo = 2.0 * math.pi * HZ_DO_GRAVE_DO_TESTE / formas_de_haptica.TAXA
    return array("f", [teto * math.sin(passo * i) for i in range(n)])

_UNIQ_HEX = 12

TRANSPORTE_CABO = "usb"


@dataclass(frozen=True)
class ControleNaLista:
    """Um DualSense visto pelo sysfs, com o transporte AO LADO e nunca DENTRO.

    O ``transporte`` existe para o diagnóstico e para o relatório — **nunca
    para o nome do nó**. Se algum dia ele entrar na identidade, o defeito que
    este subsystem existe para matar volta com outra roupa.
    """

    uniq: str
    caminho: str
    transporte: str


class GerenciadorDeNosDeSom:
    """Sobe um nó por controle que entrou; só o ``parar`` o derruba.

    O nó fica quando o controle sai (``D-0809-O-NO-DE-SOM-POR-CONTROLE-VIVE-SEMPRE``): vai a
    rota, o ``module-null-sink`` e o id ficam, e a rota volta com o controle. **A PORTA**
    (O-NO-E-A-PONTE-DO-SOM-NAO-NASCEM-DEPOIS-DO-STOP-01): a volta e o stop partilham o
    ``_acordar`` sob a ``_trava``; fechada (:meth:`fechar`), nenhum nó nasce e o que termina
    de subir depois do fechamento desce fora de ``_nos``. :meth:`abrir` é do ``start``.
    """

    def __init__(
        self,
        *,
        fabrica: Any = None,
        fonte_por_controle: Any = None,
        ponte_do_radio_por_controle: Any = None,
        runner: Any = None,
        so_efeitos_por_controle: Any = None,
    ) -> None:
        self._runner = runner
        self._fabrica = fabrica
        self._fonte_por_controle = fonte_por_controle
        self._so_efeitos_por_controle = so_efeitos_por_controle
        self._ponte_do_radio_por_controle = ponte_do_radio_por_controle
        self._nos: dict[str, Any] = {}
        self._transportes: dict[str, str] = {}
        self._renascer: set[str] = set()
        self._acordar = threading.Event()
        self._trava = threading.RLock()

    @property
    def nos(self) -> dict[str, Any]:
        with self._trava:
            return dict(self._nos)

    def fechar(self) -> None:
        """Fecha a porta: daqui em diante nenhum nó nasce. Barato, sem ``pactl``."""
        with self._trava:
            self._acordar.set()

    def abrir(self) -> None:
        """Reabre a porta para um ``start`` novo com este mesmo gerenciador."""
        with self._trava:
            self._acordar.clear()

    def pedir_o_no_novo(self, nome: str) -> str | None:
        """O nó de nome ``nome`` renasce na próxima volta, como no reinício do serviço.

        É do ouvido do jogo: o fluxo preso a um nó cujo controle saiu e voltou segue sem PCM
        com a rota refeita, e só o nó novo o solta. Devolve o ``uniq`` do nó, ou ``None`` quando
        o nome não é de um nó desta casa.
        """
        with self._trava:
            uniq = next(
                (u for u, no in self._nos.items() if str(getattr(no, "nome", "") or "") == nome),
                None,
            )
            if uniq is not None:
                self._renascer.add(uniq)
        return uniq

    def _guardar(self, uniq: str, no: Any) -> bool:
        """O nó que subiu entra em ``_nos``; com a porta fechada, desce. True = guardou."""
        with self._trava:
            if not self._acordar.is_set():
                self._nos[uniq] = no
                return True
        with contextlib.suppress(Exception):
            no.parar()
        logger.info("som_no_tardio_derrubado", uniq=uniq)
        return False

    def _construir(
        self,
        uniq: str,
        transporte: str,
        mesa: tuple[str, ...],
        *,
        descricao: str | None = None,
    ) -> Any:
        """O nó daquele controle, JÁ com rótulo próprio e rota resolvida.

        O rótulo e a rota nascem aqui e não dentro do nó porque quem sabe a
        MESA é este gerenciador: ``sink_do_controle`` precisa da lista inteira
        de ``uniq`` para casar a placa USB certa. Com um só, dois DualSense no
        cabo entregam o som do P2 no alto-falante do P1.

        O parâmetro ``descricao``  (noqa-acento) nome de parâmetro
        existe para UM chamador — a VOLTA de :meth:`_republicar`,
        que precisa reerguer o nó com o rótulo que estava no ar, e não com o de
        agora. Sem o rótulo antigo a volta seria uma segunda tentativa do mesmo ato que
        acabou de falhar, e não um desfazer.
        """
        if self._fabrica is not None:
            return self._fabrica(uniq)
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            SinkVirtualPipeWire,
            descricao_do_alto_falante,
        )

        return SinkVirtualPipeWire(
            uniq=uniq,
            descricao=(
                descricao_do_alto_falante(uniq) if descricao is None else descricao
            ),
            rota=self._rota_de_agora(uniq, transporte, mesa),
        )

    def _rota_de_agora(self, uniq: str, transporte: str, mesa: tuple[str, ...]) -> Any:
        """A rota que este controle teria se o nó nascesse AGORA."""
        from hefesto_dualsense4unix.integrations.alto_falante_bt import rota_do_no

        return rota_do_no(
            uniq,
            transporte,
            mesa,
            fonte=self._fonte_do_no(uniq),
            ponte_do_radio=self._ponte_do_radio(uniq),
            so_efeitos=self._so_efeitos_do_no(uniq),
        )

    def _so_efeitos_do_no(self, uniq: str) -> bool:
        """A chave «Só efeitos» deste controle; sem quem a diga, o caminho sem separador."""
        if self._so_efeitos_por_controle is None:
            return False
        try:
            return bool(self._so_efeitos_por_controle(uniq))
        except Exception:  # pragma: no cover
            logger.debug("som_so_efeitos_ilegivel", uniq=uniq, exc_info=True)
            return True


    def _reafinar(
        self,
        uniq: str,
        no: Any,
        transporte: str,
        mesa: tuple[str, ...],
        modulos: Any = None,
        *,
        fora_da_lista: bool = False,
    ) -> None:
        """A rota do nó VIVO passa a ser a de agora — e o nó não sai do lugar.

        O último parâmetro é a leitura do servidor desta volta: o ``religar`` compara a
        fiação pedida com a que está de pé, e sobe a que falta.

        **O QUE ISTO CUSTA, medido e escrito para ninguém se assustar depois:**
        um :func:`rota_do_no` por nó de pé, por varredura. No cabo isso é um
        ``pactl list sinks short`` (mais o longo, quando há placa de DualSense
        na lista) e, em ``mix``, um ``pactl get-default-sink``. Com a mesa de
        quatro cheia e a volta de 5 s de antes, eram menos de um subprocesso
        por segundo. **Não é a tempestade de syscalls do mapa de motores do
        `gamepad.py`**, e o preço de não pagá-lo é a escolha do usuário presa até o
        daemon reiniciar, que é o defeito que esta sprint fechou.

        O que NÃO se lê aqui é o perfil: a fonte vem do cache por
        ``(nome, mtime)`` de :meth:`AltoFalanteSubsystem._fontes_do_perfil`.
        """
        religar = getattr(no, "religar", None)
        if self._fabrica is not None or not callable(religar):
            return
        try:
            rota = (
                self._rota_do_ausente(uniq, transporte)
                if fora_da_lista
                else self._rota_de_agora(uniq, transporte, mesa)
            )
        except Exception:
            logger.debug("som_rota_de_agora_ilegivel", uniq=uniq, exc_info=True)
            return
        if not self._vale_religar(uniq, rota, fora_da_lista=fora_da_lista):
            return
        try:
            religar(rota, modulos)
        except Exception:
            logger.debug("som_religacao_falhou", uniq=uniq, exc_info=True)

    def _rota_do_ausente(self, uniq: str, transporte: str) -> Any:
        """A rota do nó cujo controle saiu: SEM DESTINO, com o motivo que ``rota_do_no`` escreve.

        Sem ``pactl``: o ``runner`` mudo faz o ``rota_do_no`` não achar placa nem
        ponte, e o motivo sai do dono, no transporte em que o controle foi visto.
        """
        from hefesto_dualsense4unix.integrations.alto_falante_bt import rota_do_no

        return rota_do_no(
            uniq,
            transporte,
            fonte=self._fonte_do_no(uniq),
            ponte_do_radio=lambda: False,
            runner=lambda _argv: "",
        )

    def _vale_religar(self, uniq: str, rota: Any, *, fora_da_lista: bool = False) -> bool:
        """Esta rota nova merece encostar num nó que está tocando?

        Rota sem destino só vale quando o controle saiu da lista: é o único jeito
        de o nó perder a rota sem perder o lugar. Com o controle na lista, rota
        sem destino é «ainda não sei montar» e o que está de pé fica como está.
        """
        from hefesto_dualsense4unix.integrations.alto_falante_bt import nome_do_sink

        if rota is None:
            return False
        if not getattr(rota, "tem_rota", False):
            return fora_da_lista
        alvo = str(getattr(rota, "sink", "") or "")
        if alvo and alvo == nome_do_sink(uniq):
            logger.debug("som_rota_para_si_mesma", uniq=uniq, sink=alvo)
            return False
        return True


    def _o_rotulo_envelheceu(self, uniq: str, no: Any) -> bool:
        """O nome que este nó VIVO carrega ficou para trás do assento de agora?"""
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            descricao_do_alto_falante,
        )
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
            rotulo_envelheceu,
        )

        no_ar = getattr(no, "descricao", None)  # (noqa-acento)
        if not isinstance(no_ar, str) or not no_ar:
            return False
        try:
            de_agora = descricao_do_alto_falante(uniq)
        except Exception:
            logger.debug("som_rotulo_de_agora_ilegivel", uniq=uniq, exc_info=True)
            return False
        if not rotulo_envelheceu(no_ar, de_agora):
            return False
        if self._esta_tocando(no):
            logger.info(
                "som_rotulo_velho_espera_o_silencio",
                uniq=uniq,
                no_ar=no_ar,
                de_agora=de_agora,
            )
            return False
        logger.info(
            "som_rotulo_envelheceu", uniq=uniq, no_ar=no_ar, de_agora=de_agora
        )
        return True

    def _esta_tocando(self, no: Any) -> bool:
        """Alguém está mandando som para este nó AGORA — ou não dá para saber."""
        estado = getattr(no, "estado", None)
        if not callable(estado):
            return False
        try:
            atual = estado()
        except Exception:  # pragma: no cover
            return True
        if atual is None:
            return True
        return str(atual).strip().upper() == "RUNNING"

    def _ponte_do_radio(self, uniq: str) -> Any:
        """O callable que diz se a ponte DESTE controle está no ar — ou `None`."""
        if self._ponte_do_radio_por_controle is None:
            return None
        try:
            return self._ponte_do_radio_por_controle(uniq)
        except Exception:  # pragma: no cover
            logger.debug("som_ponte_do_radio_ilegivel", uniq=uniq, exc_info=True)
            return None

    def _fonte_do_no(self, uniq: str) -> str:
        """``mix`` ou ``sfx`` para este controle — o padrão de produto quando ninguém disse."""
        from hefesto_dualsense4unix.integrations.alto_falante_bt import FONTE_PADRAO

        if self._fonte_por_controle is None:
            return FONTE_PADRAO
        try:
            return self._fonte_por_controle(uniq) or FONTE_PADRAO
        except Exception:  # pragma: no cover
            logger.debug("som_fonte_ilegivel", uniq=uniq, exc_info=True)
            return FONTE_PADRAO

    def reconciliar(self, controles: list[Any] | None = None) -> None:
        """Quem está na lista ganha nó e rota; quem saiu da lista perde só a rota."""
        vistos: dict[str, str] = {}
        for item in controles or []:
            uniq = item if isinstance(item, str) else str(getattr(item, "uniq", ""))
            if not uniq or uniq in vistos:
                continue
            transporte = (
                "" if isinstance(item, str) else str(getattr(item, "transporte", ""))
            )
            vistos[uniq] = transporte
        alvos = list(vistos)
        mesa = tuple(alvos)
        if self._acordar.is_set():
            return
        modulos = self._conferir_com_o_servidor()
        for uniq, ausente in list(self._nos.items()):
            if uniq not in alvos and not self._acordar.is_set():
                self._reafinar(
                    uniq,
                    ausente,
                    self._transportes.get(uniq, TRANSPORTE_CABO),
                    mesa,
                    modulos,
                    fora_da_lista=True,
                )
        for uniq in alvos:
            if self._acordar.is_set():
                return
            transporte = vistos[uniq] or TRANSPORTE_CABO
            self._transportes[uniq] = transporte
            vivo = self._nos.get(uniq)
            with self._trava:
                renascer = uniq in self._renascer
                self._renascer.discard(uniq)
            if vivo is not None and (renascer or self._o_rotulo_envelheceu(uniq, vivo)):
                if renascer:
                    logger.info("som_no_renasce_pelo_ouvido", uniq=uniq)
                self._republicar(uniq, transporte, mesa)
            vivo = self._nos.get(uniq)
            if vivo is not None:
                self._reafinar(uniq, vivo, transporte, mesa, modulos)
                continue
            no = self._erguer(uniq, transporte, mesa)
            if no is not None:
                self._guardar(uniq, no)

    def _erguer(
        self,
        uniq: str,
        transporte: str,
        mesa: tuple[str, ...],
        *,
        descricao: str | None = None,
    ) -> Any:
        """Constrói e SOBE o nó daquele controle. `None` = não subiu, ou a porta fechou."""
        if self._acordar.is_set():
            return None
        no = self._construir(uniq, transporte, mesa, descricao=descricao)
        rota = getattr(no, "rota", None)
        if rota is not None and not getattr(rota, "tem_rota", True):
            logger.info(
                "som_no_sem_rota",
                uniq=uniq,
                motivo=str(getattr(rota, "motivo", "")),
            )
            return None
        try:
            subiu = bool(no.iniciar())
        except Exception as exc:
            logger.debug("som_no_falhou", uniq=uniq, err=str(exc))
            return None
        if not subiu:
            logger.info("som_no_nao_subiu", uniq=uniq)
            return None
        return no

    def _republicar(self, uniq: str, transporte: str, mesa: tuple[str, ...]) -> bool:
        """O nó renasce com o rótulo de agora. False = ficou exatamente como estava."""
        velho = self._nos.get(uniq)
        if velho is None:
            return False
        no_ar = getattr(velho, "descricao", None)  # (noqa-acento)
        try:
            novo = self._construir(uniq, transporte, mesa)
        except Exception:
            logger.debug("som_rotulo_novo_ilegivel", uniq=uniq, exc_info=True)
            return False
        rota = getattr(novo, "rota", None)
        if rota is not None and not getattr(rota, "tem_rota", True):
            logger.info(
                "som_rotulo_velho_espera_a_rota",
                uniq=uniq,
                motivo=str(getattr(rota, "motivo", "")),
            )
            return False
        self._derrubar(uniq)
        try:
            subiu = bool(novo.iniciar())
        except Exception as exc:
            logger.debug("som_no_falhou", uniq=uniq, err=str(exc))
            subiu = False
        if subiu:
            return self._guardar(uniq, novo)
        logger.warning("som_rotulo_velho_nao_renasceu", uniq=uniq, no_ar=str(no_ar or ""))
        de_volta = self._erguer(
            uniq, transporte, mesa, descricao=str(no_ar) if no_ar else None
        )
        if de_volta is not None:
            if self._guardar(uniq, de_volta):
                logger.info("som_no_voltou_com_o_rotulo_velho", uniq=uniq)
        else:
            logger.warning("som_no_sumiu_ao_republicar", uniq=uniq)
        return False

    def _pergunta_ao_servidor(self) -> Any:
        """O ``runner`` com que o gerenciador pergunta ao servidor; ``None`` = não pergunta.

        Com a ``fabrica`` de teste e sem ``runner`` o gerenciador não toca o
        servidor de som: os nós de mentira não têm módulo lá.
        """
        if self._runner is not None:
            return self._runner
        if self._fabrica is not None:
            return None
        from hefesto_dualsense4unix.integrations.alto_falante_bt import rodar_pactl

        return rodar_pactl

    def _conferir_com_o_servidor(self) -> Any:
        """**O servidor de som é a verdade, a memória é cache.** Devolve a leitura, ou ``None``.

        Uma pergunta por volta (``pactl list short modules``, que o retrato do
        som responde sem processo quando está vivo): o nó cujo módulo o servidor
        não tem mais sai da memória e sobe de novo na mesma volta; o nó de um
        daemon anterior, que este processo não sustenta, desce. Resposta «não sei»
        não derruba nada.
        """
        runner = self._pergunta_ao_servidor()
        if runner is None:
            return None
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            modulos_do_servidor,
            varrer_nos_orfaos,
        )

        try:
            modulos = modulos_do_servidor(runner)
        except Exception:
            logger.debug("som_modulos_ilegiveis", exc_info=True)
            return None
        if modulos is None:
            return None
        for uniq, no in list(self._nos.items()):
            no_ar = getattr(no, "no_ar", None)
            if callable(no_ar) and no_ar(modulos) is False:
                logger.warning("som_no_sumiu_por_fora", uniq=uniq)
                self._derrubar(uniq)
        vivos = [str(getattr(no, "nome", "") or "") for no in self._nos.values()]
        caidos: list[str] = []
        with contextlib.suppress(Exception):
            caidos = varrer_nos_orfaos(vivos, runner, modulos=modulos)
        return [m for m in modulos if m[0] not in caidos]

    def _derrubar(self, uniq: str) -> None:
        with self._trava:
            no = self._nos.pop(uniq, None)
        if no is None:
            return
        with contextlib.suppress(Exception):
            no.parar()
        logger.info("som_no_derrubado", uniq=uniq)

    def prazo(self) -> float | None:
        """O instante mais perto em que um nó quer a volta de novo (a caixa recusada que tenta)."""
        declarados = [getattr(no, "prazo", None) for no in list(self._nos.values())]
        prazos = [float(v) for d in declarados if callable(d) and (v := d()) is not None]
        return min(prazos) if prazos else None

    def dormir(self, segundos: float) -> bool:
        """True quando é para parar. Bloqueia num Event, nunca num sleep."""
        return self._acordar.wait(segundos)

    def parar(self) -> None:
        """Fecha a porta, derruba os nós e CONFERE no servidor que nenhum ficou. Idempotente."""
        self.fechar()
        with self._trava:
            saem = list(self._nos)
        for uniq in saem:
            self._derrubar(uniq)
        self._transportes.clear()
        runner = self._pergunta_ao_servidor()
        if runner is not None:
            from hefesto_dualsense4unix.integrations.alto_falante_bt import varrer_nos_orfaos

            with contextlib.suppress(Exception):
                restou = varrer_nos_orfaos((), runner)
                if restou:
                    logger.warning("som_nos_ficaram_no_stop", quantos=len(restou))


def _uniq_de_perfil(uniq: str) -> str:
    """O `uniq` na grafia que o PERFIL usa: doze hex minúsculos, sem separador."""
    return "".join(c for c in uniq.lower() if c in "0123456789abcdef")[:12]


def _carimbo_do_perfil(nome: str) -> Any:
    """`(mtime_ns do perfil, selo do maquina.json)` — `None` quando não dá para saber."""
    try:
        from hefesto_dualsense4unix.profiles.loader import _profile_path
        from hefesto_dualsense4unix.profiles.o_padrao_do_computador import (
            selo_da_maquina,
        )

        return (Path(_profile_path(nome)).stat().st_mtime_ns, selo_da_maquina())
    except Exception:
        return None


def _fontes_por_controle(nome: str) -> dict[str, str]:
    """`{uniq: "mix"|"sfx"}` dos overrides daquele perfil. `{}` é honesto."""
    try:
        from hefesto_dualsense4unix.profiles.loader import load_profile
        from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_que_vale

        perfil = o_que_vale(load_profile(nome))
    except Exception:
        logger.debug("som_perfil_ilegivel", perfil=nome, exc_info=True)
        return {}

    fontes: dict[str, str] = {}
    for chave, override in (getattr(perfil, "controllers", None) or {}).items():
        alto_falante = getattr(override, "speaker", None)
        fonte = getattr(alto_falante, "fonte", None)
        if fonte:
            fontes[_uniq_de_perfil(str(chave))] = str(fonte)
    return fontes


def controles_na_lista(raiz: str | None = None) -> list[ControleNaLista]:
    """Todo DualSense que o sysfs mostra, **nos dois transportes**.

    A metade de entrada só precisa dos de Bluetooth (o microfone no cabo já
    funciona sozinho); aqui a pergunta é outra e a resposta tem de ser dos
    dois lados, porque o nó existe justamente para não mudar quando o controle
    troca de braço.

    Reusa a leitura de ``uevent`` e as constantes de identidade da ENTRADA em
    vez de reimplementá-las — três instrumentos respondendo *"isto é um
    DualSense?"* de três jeitos é como esta casa já fabricou uma resposta
    errada, e o precedente tem nome (``identidade_do_vpad.py``). Os nomes com
    ``_`` são privados daquele módulo: a alternativa seria redigitar o vendor,
    os dois produtos e o parser aqui, que é a duplicação que a regra proíbe.
    Import tardio para que importar o subsystem não arraste a libopus nem o
    ``pactl`` — mesma razão do import tardio da metade de entrada.

    O pad NOSSO não é aparelho, e quem responde é o dono único
    (``pad_usb.e_hidraw_de_pad_nosso``), não o ``HID_PHYS``: o gadget em USB
    herda o ``phys`` do ``vhci_hcd`` (``usb-vhci_hcd.0-N/input0``) e passava
    por controle, com um endpoint de háptica órfão e um nó de som sem rota
    (O-PAR-DO-PAD, 12/10/2026).
    """
    from hefesto_dualsense4unix.integrations import dualsense_bt_audio as entrada
    from hefesto_dualsense4unix.integrations.pad_usb import e_hidraw_de_pad_nosso

    achados: list[ControleNaLista] = []
    raiz_da_classe = raiz or entrada._SYSFS_HIDRAW
    try:
        entradas = sorted(Path(raiz_da_classe).iterdir())
    except OSError:
        return achados
    for item in entradas:
        info = entrada._uevent(item)
        partes = info.get("HID_ID", "").split(":")
        if len(partes) != 3:
            continue
        try:
            bus, vendor, produto = (int(p, 16) for p in partes)
        except ValueError:
            continue
        if vendor != entrada._VENDOR_SONY or produto not in entrada._PRODUTOS_DUALSENSE:
            continue
        if e_hidraw_de_pad_nosso(item.name, raiz_class_hidraw=str(raiz_da_classe)):
            continue
        achados.append(
            ControleNaLista(
                uniq=info.get("HID_UNIQ", ""),
                caminho=f"/dev/{item.name}",
                transporte="rádio" if bus == entrada._BUS_BLUETOOTH else "cabo",
            )
        )
    return achados


def _de_pe(coisa: Any) -> bool:
    """A ponte, o ouvido, a caixa ou o nó segue vivo? Quem não diz, conta como vivo."""
    for nome in ("esta_de_pe", "caixa_de_pe", "viva", "vivo"):
        valor = getattr(coisa, nome, None)
        if valor is None:
            continue
        try:
            return bool(valor() if callable(valor) else valor)
        except Exception:
            return False
    return True


class AltoFalanteSubsystem:
    """Mantém um nó de som por DualSense presente, em qualquer transporte."""

    name = "alto_falante"

    _donos_da_volta: frozenset[str] | None = None
    _no_radio: frozenset[str] = frozenset()
    _o_que_a_volta_viu: frozenset[str] | None = None
    _volta_pedida: bool = False
    _pela_rede: bool = False
    _marca_da_volta: int | None = None
    _assinatura: tuple[Any, ...] | None = None
    _fim_da_volta: float = 0.0
    _a_confirmar: frozenset[str] = frozenset()
    _olhado_em: float | None = None
    _desfazer_o_aviso: Callable[[], None] | None = None
    _placas_vistas: frozenset[str] | None = None
    _aparelho_de: Mapping[str, str] = MappingProxyType({})
    _endpoint_da_ponte: Mapping[str, str] = MappingProxyType({})
    _leva_da_ponte: Mapping[str, bool] = MappingProxyType({})
    _cabo: Any = None
    _ouvidos_das_placas: Mapping[str, Any] = MappingProxyType({})
    _ouvidos_do_radio: Mapping[str, Any] = MappingProxyType({})
    _tocadores: Mapping[str, Any] = MappingProxyType({})
    _estalos: Mapping[str, Any] = MappingProxyType({})
    _vaga_da_ponte: Mapping[str, Any] = MappingProxyType({})
    _rumble_vivo: Mapping[str, tuple[Any, tuple[str | None, bool, bool, bool]]] = (
        MappingProxyType({})
    )
    _clientes_do_rumble: frozenset[str] = frozenset()
    _aparelhos_com_jogo: frozenset[str] = frozenset()
    _sem_registro_no_jogo: frozenset[str] = frozenset()
    _teste_da_haptica: Mapping[str, float] = MappingProxyType({})
    _forma_em_laco: Mapping[str, str] = MappingProxyType({})
    _teste_no_par: frozenset[str] = frozenset()
    _com_haptica_de_audio: frozenset[str] = frozenset()
    _trava_do_rumble = threading.Lock()

    governador: Any = None
    _esperando_vaga: frozenset[tuple[str, str]] = frozenset()
    _sem_ponte_porque: Mapping[str, str] = MappingProxyType({})
    _ganho_do_radio_dito: Mapping[str, int] = MappingProxyType({})

    def __init__(
        self,
        *,
        gerenciador: Any = None,
        fonte_de_controles: Any = None,
        daemon: Any = None,
        governador: Any = None,
        rota_de_saida: Any = None,
    ) -> None:
        self._daemon: Any = daemon
        self._rota_de_saida_injetada = rota_de_saida
        self._sem_rota_antes: frozenset[str] = frozenset()
        self._saida_devolvida: dict[str, tuple[str, bool]] = {}
        self._nos_que_tocam: set[str] = set()
        self._lados_por_fonte: dict[str, dict[str, tuple[int, int, float]]] = {}
        self._trava_dos_lados = threading.Lock()
        self._governador_injetado = governador
        self._gerenciador_injetado = gerenciador
        self._gerenciador: Any = None
        self._pontes: dict[str, Any] = {}
        self._endpoints: dict[str, Any] = {}
        self._modo_da_ponte: dict[str, str] = {}
        self._ponte_recusada: dict[str, float] = {}
        self._ouvido_sem_fonte: dict[str, tuple[str, float]] = {}
        self._sem_porta: dict[str, str] = {}
        self._fontes_em_cache: tuple[dict[str, str], Any] = ({}, None)
        self._fonte_viva: dict[str, str] = {}
        self._fonte_pedida: dict[str, str] = {}
        self._pc_inteiro_no_controle: frozenset[str] = frozenset()
        self._store: Any = None
        self._passos: Any = None
        self._fonte = fonte_de_controles or controles_na_lista
        self._thread: threading.Thread | None = None
        self._parar = threading.Event()
        self._porta = threading.Lock()
        self._backend: Any = None
        self._numerador_anterior: Any = Ellipsis
        self._dizedor_anterior: Any = None
        self._acordar = threading.Event()
        self._ouvinte: threading.Thread | None = None
        from hefesto_dualsense4unix.integrations.alto_falante_bt import OUVIDO

        OUVIDO.escutar(self._o_sinal_mudou)


    def is_enabled(self, config: DaemonConfig) -> bool:
        """Sempre. O nó tem de estar no ar antes de o jogo escolher a saída."""
        del config
        return True

    def alvos(self, controles: list[Any]) -> list[Any]:
        """Os controles que ganham nó — os que têm identidade legível."""
        from hefesto_dualsense4unix.integrations.alto_falante_bt import nome_do_sink

        vistos: list[Any] = []
        conhecidos: set[str] = set()
        for controle in controles:
            uniq = str(getattr(controle, "uniq", "") or "")
            if not nome_do_sink(uniq) or uniq in conhecidos:
                continue
            conhecidos.add(uniq)
            vistos.append(controle)
        return vistos

    def _controles_da_mesa(self) -> list[dict[str, Any]]:
        """``describe_controllers()`` do backend, ou ``[]`` quando ele não sabe."""
        descrever = getattr(self._backend, "describe_controllers", None)
        if not callable(descrever):
            return []
        try:
            itens = descrever()
        except Exception:  # pragma: no cover
            logger.debug("som_mesa_ilegivel", exc_info=True)
            return []
        if not isinstance(itens, list):
            return []
        return [item for item in itens if isinstance(item, dict)]

    def numero_do_assento(self, uniq: str) -> int | None:
        """O «Controle N» deste controle — o MESMO que a tela imprime no cartão.

        **A DÍVIDA DAS DUAS IMPLEMENTAÇÕES MORREU EM 12/09/2026**
        (TRES-CONTAS-PARA-UM-NUMERO-01). Esta função e a
        ``BtMicSubsystem.numero_do_assento`` eram a MESMA regra escrita duas
        vezes, e a régua que as amarrava era o que sobrava por não haver um dono
        só. Agora as duas chamam
        ``subsystems/base.numero_do_assento_na_mesa`` — e aquela função não
        conta nada: **a função pergunta o ``player_slot`` ao dono**, o
        ``identity_registry``, e aplica a regra da casa.

        Os dois rótulos que a função lê — «Alto-falante do Controle N» e «Microfone
        do Controle N» — continuam obrigados a dizer o MESMO número sobre o
        MESMO aparelho, lado a lado na mesma lista de som. Agora eles o dizem
        porque é o mesmo código, não porque duas cópias combinaram.

        E o número passou a ser o da TELA. Antes era a posição entre os
        conectados, que é a ordem dos HANDLES — no ensaio, às 22h de 09/09,
        isso batizou de «Microfone do Controle 2» o aparelho cujo cartão dizia
        P1.

        **CONTINUA NÃO SENDO ``coop.resolve_player_numbers``:** com o co-op
        desligado ele responde ``1`` para todos, e a lista do sistema ganharia quatro
        «Alto-falante do Controle 1».

        Sem daemon vivo não há número: ``None`` é *"não sei"*, e o rótulo nasce
        sem número — nunca com um inventado.
        """
        return numero_do_assento_na_mesa(
            [i for i in self._controles_da_mesa() if i.get("connected")],
            uniq,
            daemon=self._daemon,
        )

    def uniqs_com_no(self) -> frozenset[str]:
        """Os ``uniq`` cujo nó está DE PÉ agora — o efeito, não o pedido."""
        gerenciador = self._gerenciador
        if gerenciador is None:
            return frozenset()
        try:
            return frozenset(gerenciador.nos)
        except Exception:
            logger.debug("som_nos_ilegiveis", exc_info=True)
            return frozenset()

    def pontes_de_pe(self) -> dict[str, str]:
        """``{uniq: "som" | "haptica"}`` das pontes do rádio NO AR agora."""
        try:
            pontes = dict(self._pontes)
            modos = dict(self._modo_da_ponte)
        except RuntimeError:
            return {}
        saida: dict[str, str] = {}
        for uniq, ponte in pontes.items():
            modo = modos.get(uniq)
            if modo not in ("som", "haptica"):
                continue
            try:
                de_pe = bool(ponte.esta_de_pe())
            except Exception:
                continue
            if de_pe:
                saida[uniq] = modo
        return saida


    def por_que_sem_ponte(self, uniq: str) -> str | None:
        """O motivo dito da ponte que falta a este controle."""
        return next(
            (m for u, m in self._sem_ponte_porque.items() if _mesmo_controle(u, uniq)), None)

    def _fonte_do_controle(self, uniq: str) -> str:
        """`mix` ou `sfx` para ESTE controle, lido do perfil ativo."""
        from hefesto_dualsense4unix.integrations.alto_falante_bt import FONTE_PADRAO

        pedida = self._fonte_pedida.get(_uniq_de_perfil(uniq))
        if pedida:
            return pedida
        viva = self._fonte_viva.get(_uniq_de_perfil(uniq))
        if viva:
            return viva
        fontes = self._fontes_do_perfil()
        return fontes.get(_uniq_de_perfil(uniq)) or FONTE_PADRAO

    def escolher_a_fonte(self, uniq: str, fonte: str) -> bool:
        """`mix` ou `sfx` para ESTE controle, valendo no nó que já está de pé."""
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            FONTE_MIX,
            FONTE_SFX,
        )

        if fonte not in (FONTE_MIX, FONTE_SFX):
            return False
        self._fonte_viva[_uniq_de_perfil(uniq)] = fonte
        logger.info("som_fonte_escolhida", uniq=uniq, fonte=fonte)
        self._acordar_a_volta("fonte_escolhida")
        return True

    def pedir_a_fonte(self, uniq: str, fonte: str | None) -> bool:
        """A ``fonte`` que uma extensão pede para ESTE controle vale por cima da viva e da do
        perfil; ``None`` solta o pedido e volta o que valia, sem tocar na viva."""
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            FONTE_MIX,
            FONTE_SFX,
        )

        chave = _uniq_de_perfil(uniq)
        if not chave or (fonte is not None and fonte not in (FONTE_MIX, FONTE_SFX)):
            return False
        if fonte is None:
            self._fonte_pedida.pop(chave, None)
        else:
            self._fonte_pedida[chave] = fonte
        logger.info("som_fonte_pedida", uniq=uniq, fonte=fonte)
        self._acordar_a_volta("fonte_pedida")
        return True

    def fonte_escolhida(self, uniq: str) -> str:
        """A fonte que vale para este controle AGORA — a viva, ou a do perfil."""
        return self._fonte_do_controle(uniq)

    def so_efeitos(self, uniq: str) -> bool:
        """A chave «Só efeitos» deste controle: a caixa toca só o efeito do jogo.

        D-0512-OS-CANAIS-NATIVOS-TOCAM-SO-OS-EFEITOS-NO-CONTROLE: ligada de fábrica, como a dica
        dos canais nativos promete; vale em cada controle, no cabo e no rádio, e o corpo sente o
        som inteiro. Quem pediu o som do PC no controle («+ PC» ou «apenas no DualSense»,
        :meth:`_quem_pediu_o_pc_inteiro`) fica sem o separador: a tela promete a música ali.
        Nunca levanta.
        """
        return SO_EFEITOS_DE_FABRICA and _uniq_de_perfil(uniq) not in self._pc_inteiro_no_controle

    def _quem_pediu_o_pc_inteiro(self, alvos: list[Any]) -> frozenset[str]:
        """Os controles cuja caixa recebe o som INTEIRO do PC por escolha de quem joga.

        «Canais sonoros apenas no DualSense» faz do nó do controle a saída padrão (no
        rádio não há placa, e o nó é o sink dele), e a fonte ``mix`` soma o monitor da
        saída padrão ao nó. Nos dois a tela promete o som do PC no controle; o
        separador tiraria a música dele. A saída padrão vem do retrato do som, como as
        placas da volta, sem processo novo; sem resposta, fica o da volta anterior.
        """
        from hefesto_dualsense4unix.integrations import retrato_do_som
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            FONTE_MIX,
            monitor_da_saida_padrao,
            nome_do_sink,
        )

        def _pelo_retrato(argv: list[str]) -> str | None:
            resposta = retrato_do_som.responder(argv)
            return resposta if isinstance(resposta, str) else None

        monitor = monitor_da_saida_padrao(runner=_pelo_retrato)
        if monitor is None:
            return self._pc_inteiro_no_controle
        pediram: set[str] = set()
        for controle in alvos:
            uniq = str(getattr(controle, "uniq", "") or "")
            if not uniq:
                continue
            nome = nome_do_sink(uniq)
            if self._fonte_do_controle(uniq) == FONTE_MIX or (
                nome and monitor == f"{nome}.monitor"
            ):
                pediram.add(_uniq_de_perfil(uniq))
        return frozenset(pediram)

    def _fontes_do_perfil(self) -> dict[str, str]:
        """`{uniq: fonte}` do perfil ativo — e `{}` é resposta honesta."""
        from hefesto_dualsense4unix.utils.session import load_last_profile

        try:
            nome = (
                getattr(getattr(self, "_store", None), "active_profile", None)
                or load_last_profile()
            )
        except Exception:  # pragma: no cover
            nome = None
        if not nome:
            self._fontes_em_cache = ({}, None)
            return {}

        carimbo = _carimbo_do_perfil(nome)
        cacheado, chave = self._fontes_em_cache
        if chave == (nome, carimbo):
            return cacheado

        fontes = _fontes_por_controle(nome)
        self._fontes_em_cache = (fontes, (nome, carimbo))
        logger.debug("som_fontes_relidas", perfil=nome, controles=len(fontes))
        return fontes


    def _ponte_do_radio_de(self, uniq: str) -> Any:
        """O callable que diz se este controle TEM CAMINHO pelo rádio."""
        ponte = self._pontes.get(uniq)
        if ponte is not None:
            return ponte.esta_de_pe
        quando = self._ponte_recusada.get(uniq)
        if quando is not None:
            if time.monotonic() - quando < RECUSA_DA_PONTE_S:
                return None
            self._ponte_recusada.pop(uniq, None)
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            a_ponte_do_radio_pode_subir,
            ha_gravador_de_monitor,
        )

        pode, _porque = a_ponte_do_radio_pode_subir()
        if not pode or not ha_gravador_de_monitor():
            return None
        return lambda: True

    def _renovar_o_rotulo_da_haptica(self, endpoint: Any) -> None:
        """O «Háptica do Controle N» segue o número — e NUNCA com jogo aberto."""
        envelheceu = getattr(endpoint, "rotulo_envelheceu", None)
        renovar = getattr(endpoint, "renovar_o_rotulo", None)
        if not callable(envelheceu) or not callable(renovar):
            return
        try:
            if not envelheceu():
                return
            if self._a_haptica_esta_em_uso(endpoint):
                logger.debug("haptica_rotulo_velho_espera_o_jogo_fechar")
                return
            tocador = self._tocadores.get(str(getattr(endpoint, "marca", "") or ""))
            avisar = getattr(tocador, "o_no_vai_renascer", None)
            if callable(avisar):
                avisar()
            renovar()
        except Exception:
            logger.debug("haptica_rotulo_nao_renovou", exc_info=True)
        if getattr(endpoint, "module_id", "") is None:
            self._endpoints.pop(str(getattr(endpoint, "marca", "") or ""), None)

    def _a_haptica_esta_em_uso(self, endpoint: Any) -> bool:
        """Há jogo usando — ou podendo usar — o endpoint de háptica agora?"""
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            sink_esta_tocando,
        )

        nome = str(getattr(endpoint, "nome", "") or "")
        if nome and nome in {self._endpoint_da_ponte.get(u) for u in self._pontes}:
            return True
        if sink_esta_tocando(nome, na_duvida=True):
            return True
        return self._ha_jogo_aberto()

    def _ha_jogo_aberto(self) -> bool:
        """Há jogo aberto, venha de que lançador vier (``quem_o_jogo_le.ha_jogo_aberto``)."""
        from hefesto_dualsense4unix.integrations.quem_o_jogo_le import ha_jogo_aberto

        return ha_jogo_aberto()

    def _aparelhos_da_mesa(self, controles: list[Any]) -> dict[str, str]:
        """``{uniq: marca}`` de cada DualSense da mesa. Um aparelho por controle.

        A-HAPTICA-E-POR-APARELHO-01, 02/10/2026: a marca é a do aparelho
        (``dualsense_bt_audio.marca_do_aparelho``), e não o número dele. De
        28/09 a 02/10 aqui morava o ``_lugares_da_mesa``, que sentava cada
        controle num dos quatro lugares pelo número do dono; o número anda com
        a mesa, e a háptica do aparelho não anda junto. Quem não dá identidade
        (sem ``uniq`` de seis hex) fica fora: um endpoint anônimo seria de dois.
        """
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
            marca_do_aparelho,
        )

        postos: dict[str, str] = {}
        tomadas: set[str] = set()
        for uniq in sorted({str(getattr(c, "uniq", "") or "") for c in controles} - {""}):
            marca = marca_do_aparelho(uniq)
            if marca and marca not in tomadas:
                postos[uniq] = marca
                tomadas.add(marca)
        self._aparelho_de = MappingProxyType(dict(postos))
        return postos

    def _endpoint_de(self, uniq: str) -> Any:
        """O endpoint do aparelho deste controle, ou ``None``."""
        marca = self._aparelho_de.get(uniq)
        return None if marca is None else self._endpoints.get(marca)

    def _aparelhos_de_pe(self, aparelho_de: Mapping[str, str]) -> dict[str, str]:
        """``{marca: uniq}`` dos endpoints que ficam de pé nesta volta.

        Um por DualSense da mesa; o do aparelho que SAIU fica enquanto um jogo toca nele (servidor
        mudo é «toca») ou, com jogo aberto, o gadget da âncora dele segue dele (estacionado, o P1
        à espera, a troca de transporte): ``docs/research/o-porque-dos-modulos.md``.
        """
        from hefesto_dualsense4unix.integrations.alto_falante_bt import sink_esta_tocando
        from hefesto_dualsense4unix.integrations.endpoint_de_haptica import a_porta_e_dele

        de_pe = {marca: uniq for uniq, marca in aparelho_de.items()}
        for marca, endpoint in list(self._endpoints.items()):
            uniq, nome, ancora = (getattr(endpoint, k, None) for k in ("uniq", "nome", "ancora"))
            uniq, nome = str(uniq or ""), str(nome or "")
            if marca not in de_pe and (sink_esta_tocando(nome, na_duvida=True) or (
                ancora is not None and a_porta_e_dele(uniq, ancora) and self._ha_jogo_aberto())):
                de_pe[marca] = uniq
        return de_pe

    def _nos_na_ordem(
        self,
        de_pe_agora: Mapping[str, str],
        de_pe: Mapping[str, Sequence[tuple[str, str]]] | None,
    ) -> list[str]:
        """As marcas na ordem em que os nós nascem; derruba os que renascem atrás.

        O-SOM-DE-CADA-PAD-NA-ORDEM-DO-HIDRAW-01 (09/10/2026): o nó nasce na
        ordem do assento (o número do rótulo, :func:`numero_do_assento`), e o
        que ficou fora da ordem (o controle que saiu e voltou renasce no fim da
        lista) renasce atrás de quem chegou. Só sem jogo aberto, e só se nenhum
        deles toca ou alimenta uma ponte: nó que some debaixo do jogo quebra o
        jogo que o escolheu (decisão de 08/09). «Não sei» não reordena: nem o
        servidor mudo, nem o assento que pisca (``None``), nem o nó herdado de
        rótulo ilegível, que nenhuma volta derruba.
        """
        from hefesto_dualsense4unix.integrations.alto_falante_bt import sink_esta_tocando
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
            numero_do_assento,
        )
        from hefesto_dualsense4unix.integrations.endpoint_de_haptica import (
            nome_da_marca,
            plano_da_ordem,
        )

        no_servidor: dict[str, int] = {}
        for marca in de_pe_agora:
            indices = [
                int(m) for m, _c in (de_pe or {}).get(nome_da_marca(marca), ()) if m.isdigit()
            ]
            if indices:
                no_servidor[marca] = min(indices)
        na_ordem, refazer = plano_da_ordem(
            de_pe_agora,
            lambda marca: numero_do_assento(de_pe_agora.get(marca, "")),
            no_servidor if de_pe is not None else None,
        )
        plano = (tuple(na_ordem), tuple(refazer))
        if not refazer or plano == getattr(self, "_ordem_ja_refeita", None):
            self._ordem_ja_refeita = plano if refazer else None
            return na_ordem
        lido = {self._endpoint_da_ponte.get(u) for u in self._pontes}
        endpoints = [self._endpoints.get(m) for m in refazer]
        if (
            any(e is None or not getattr(e, "rotulo", "") for e in endpoints)
            or any(numero_do_assento(u) is None for u in de_pe_agora.values())
            or self._ha_jogo_aberto()
            or any(e.nome in lido or sink_esta_tocando(e.nome, na_duvida=True)
                   for e in endpoints if e is not None)
        ):
            return na_ordem
        for marca, endpoint in zip(refazer, endpoints, strict=True):
            self._o_cabo().soltar(marca)
            self._parar_o_tocador(marca)
            self._endpoints.pop(marca, None)
            if endpoint is not None:
                endpoint.parar()
        self._ordem_ja_refeita = plano
        logger.info("haptica_nos_na_ordem_dos_assentos", renascem=len(refazer))
        return na_ordem

    def _avisar_quem_o_jogo_nao_conhece(self, marca: str) -> None:
        """O endpoint que nasce com um jogo tocando: o registro do lançamento não o tem.

        A-HAPTICA-E-POR-APARELHO-01, item 5 — o preço que o usuário aceitou na
        pergunta [27]: o device KS se grava no lançamento, e o aparelho que
        chega com o jogo aberto ganha um endpoint que o jogo não conhece até
        reabrir. Uma linha por aparelho e partida, para o ensaio e o doctor
        saberem por quê. A partida é a da volta anterior: algum jogo dono de
        fluxo nos endpoints (:meth:`_donos_dos_fluxos`).
        """
        if not self._donos_da_volta or marca in self._sem_registro_no_jogo:
            return
        self._sem_registro_no_jogo = self._sem_registro_no_jogo | {marca}
        logger.info("haptica_aparelho_sem_registro_no_jogo", controle=marca)

    def _o_cabo(self) -> Any:
        """O dono dos laços do cabo, criado na primeira vez que se pede."""
        if self._cabo is None:
            from hefesto_dualsense4unix.integrations.haptica_do_cabo import HapticaDoCabo

            self._cabo = HapticaDoCabo()
        return self._cabo


    def levar_o_rumble(
        self,
        uniq: str,
        fraco: int,
        forte: int,
        *,
        reaplicar: Callable[[], object] | None = None,
        onda: str | None = None,
        vivo: bool = False,
    ) -> bool:
        """O rumble de um pad sem háptica vira háptica no endpoint do aparelho de ``uniq``.

        Toca no timbre do estilo e da forma do controle (``onda`` é a do ``FF_PERIODIC``), TAMBÉM
        com o jogo tocando no endpoint: o PipeWire soma os dois. ``vivo`` é o pad que não converte
        (zero aqui) mas vibra: a volta o reaplica quando o caminho muda.
        """
        return self._levar_ao_tocador(
            uniq, fraco, forte, reaplicar=reaplicar, onda=onda, vivo=vivo, do_jogo=True
        )

    def _levar_ao_tocador(
        self,
        uniq: str,
        fraco: int,
        forte: int,
        *,
        reaplicar: Callable[[], object] | None,
        onda: str | None,
        vivo: bool,
        do_jogo: bool,
    ) -> bool:
        if not self._tocadores and not (fraco or forte) and not vivo:
            return False
        chave = self._chave_do_rumble(uniq)
        quer = chave is not None and self._quer_o_rumble_pelo_audio(chave)
        marca = self._aparelho_de.get(chave) if chave is not None else None
        for outro, tocador in list(self._tocadores.items()):
            if any(tocador.nivel) and _mesmo_controle(tocador.dono, uniq) and (
                not quer or outro != marca
            ):
                tocador.calar()
        if not quer or chave is None or marca is None:
            if do_jogo:
                self._esquecer_o_rumble(uniq)
            return False
        if not (fraco or forte) and not self._tocadores:
            if do_jogo:
                self._anotar_o_rumble_vivo(chave, reaplicar, vivo=vivo)
            return False
        endpoint = self._endpoints.get(marca)
        tocador = self._tocador_do_aparelho(marca)
        if tocador is None:
            return False
        estilo, forma = self._o_vestido_do_rumble(chave)
        tocador.levar(
            fraco, forte, sink=str(getattr(endpoint, "nome", "") or ""), dono=chave,
            estilo=estilo, forma=forma, onda=onda,
        )
        if not do_jogo:
            return self._a_haptica_leva(chave)
        retrato = self._anotar_o_rumble_vivo(chave, reaplicar, vivo=vivo or bool(fraco or forte))
        return retrato[2]

    def _anotar_o_rumble_vivo(
        self, chave: str, reaplicar: Callable[[], object] | None, *, vivo: bool
    ) -> tuple[str | None, bool, bool, bool]:
        """Guarda (ou esquece) o rumble em curso deste controle, com o retrato do caminho."""
        retrato = self._retrato_do_rumble(chave)
        with self._trava_do_rumble:
            vivos = {u: v for u, v in self._rumble_vivo.items() if u != chave}
            if vivo:
                vivos[chave] = (reaplicar, retrato)
            self._rumble_vivo = MappingProxyType(vivos)
        return retrato

    def a_vibracao_vai_pelo_audio_em(self, uniq: str) -> bool:
        """O motor pelo report não serve a este controle agora: a vibração vai como áudio.

        A háptica toca nele (o bit do motor a calaria) ou o ``0x10`` da ponte do rádio o solta.
        """
        try:
            return any(_mesmo_controle(u, uniq) for u in self._com_haptica_de_audio) or any(
                _mesmo_controle(u, uniq) and bool(getattr(p, "esta_de_pe", lambda: False)())
                for u, p in list(self._pontes.items())
            )
        except Exception:
            return False

    def tocar_o_toque(
        self, uniq: str, energia: float, lado: str, duracao_ms: int, forma: str = "toque"
    ) -> bool:
        """Um toque do tiro, na forma pedida, no tocador do aparelho de ``uniq``.

        A-VIBRACAO-FINA-BATE-A-CADA-TIRO-01: o mesmo tocador do rumble, cabo e
        rádio pelo mesmo caminho, e só onde a háptica fina leva. Uma forma longa
        (Guarda, Aparo) pelo rádio cede quando não há fatia livre, como o estalo.
        """
        chave = self._chave_do_rumble(uniq)
        if chave is None or not self._quer_a_haptica_fina(chave):
            return False
        if forma in formas_de_haptica.FORMAS_LONGAS and self._o_radio_cede(chave):
            logger.debug("tato_toque_longo_cede_ao_radio", uniq=chave, forma=forma)
            return False
        alvo = self._o_tocador_de(chave)
        if alvo is None:
            return False
        tocador, sink = alvo
        if forma == formas_de_haptica.TOQUE:
            tocador.tocar_o_toque(energia, lado, duracao_ms, sink=sink, dono=chave)
        else:
            tocador.tocar_o_toque(energia, lado, duracao_ms, sink=sink, dono=chave, forma=forma)
        return True

    def rota_do_padrao(self, uniq: str) -> str:
        """Por onde o padrão do gatilho sai agora: uma pergunta só, para os dois lados.

        O áudio soma ao que o jogo toca, também com o jogo no endpoint; sem caminho de áudio, ou
        com o tocador recusado, vai o motor, onde o jogo manda. A Força 0 cala, e não cai para o
        motor.
        """
        if GANHO.pct(uniq) <= 0:
            return padroes_de_vibracao.ROTA_CALADA
        chave = self._chave_do_rumble(uniq)
        if (chave is None or self._o_que_falta_ao_audio(chave) is not None
                or self._o_tocador_recusou(chave)
                or not self._o_caminho_do_audio_esta_de_pe(chave)):
            return padroes_de_vibracao.ROTA_MOTOR
        return padroes_de_vibracao.ROTA_AUDIO

    def levar_os_lados(self, uniq: str, esquerdo: int, direito: int, *, fonte: str = "") -> bool:
        """O nível de cada motor no tocador do aparelho de ``uniq``, somado ao que já toca.

        Cada ``fonte`` (o padrão do gatilho, o toque de uma extensão) tem o seu par, que vale o
        prazo dos lados do tocador; em cada lado vale o mais forte: uma fonte não apaga a outra.
        """
        from hefesto_dualsense4unix.integrations.endpoint_de_haptica import VALIDADE_DOS_LADOS_S

        chave = self._chave_do_rumble(uniq)
        if chave is None or self._o_que_falta_ao_audio(chave) is not None:
            return False
        if self._o_tocador_recusou(chave):
            return False
        alvo = self._o_tocador_de(chave)
        if alvo is None:
            return False
        agora = time.monotonic()
        with self._trava_dos_lados:
            pares = {f: p for f, p in self._lados_por_fonte.get(chave, {}).items() if p[2] > agora}
            pares[fonte] = (esquerdo, direito, agora + VALIDADE_DOS_LADOS_S)
            self._lados_por_fonte[chave] = pares
            esquerdo = max(p[0] for p in pares.values())
            direito = max(p[1] for p in pares.values())
        tocador, sink = alvo
        tocador.levar_os_lados(esquerdo, direito, sink=sink, dono=chave)
        return True

    def o_que_recusa_o_corpo(self, uniq: str) -> DesfechoDoCorpo:
        """Se o corpo tocaria agora no aparelho de ``uniq``, e o motivo quando não: o mesmo que
        :meth:`tocar_o_corpo` decide, sem tocar."""
        chave = self._chave_do_rumble(uniq)
        if chave is None:
            return DesfechoDoCorpo(RECUSA_SEM_APARELHO)
        falta = self._o_que_falta_a_fina(chave)
        if falta is not None:
            return DesfechoDoCorpo(falta)
        if self._o_radio_cede(chave):
            return DesfechoDoCorpo(RECUSA_RADIO_CEDE)
        if self._o_tocador_recusou(chave):
            return DesfechoDoCorpo(RECUSA_SEM_TOCADOR)
        return TOCOU

    def _o_tocador_recusou(self, chave: str) -> bool:
        """O tocador do aparelho deste controle recusou e ainda não tenta de novo."""
        marca = self._aparelho_de.get(chave)
        tocador = self._tocadores.get(marca) if marca is not None else None
        return getattr(tocador, "recusado", False) is True

    def tocar_o_corpo(
        self, uniq: str, amostras: Any, lado: str = "centro", *, fonte: str = ""
    ) -> DesfechoDoCorpo:
        """Um pedaço da ``fonte`` do corpo no tocador do aparelho de ``uniq``, no ``lado``.

        Contínuo: cede ao rádio sem fatia livre, e só onde a háptica fina leva. Cada fonte soma
        na própria fila. O desfecho é verdadeiro quando tocou e traz o motivo quando recusou.
        """
        recusa = self.o_que_recusa_o_corpo(uniq)
        chave = self._chave_do_rumble(uniq)
        if not recusa or chave is None:
            return recusa
        alvo = self._o_tocador_de(chave)
        if alvo is None:
            return DesfechoDoCorpo(RECUSA_SEM_ENDPOINT)
        tocador, sink = alvo
        tocador.levar_o_corpo(amostras, lado, sink=sink, dono=chave, fonte=fonte)
        return TOCOU

    def refazer_o_no_do_destino(self, destino: str) -> bool:
        """O nó de som de ``destino`` renasce na próxima volta e a volta acorda; ``False`` quando
        o destino não é um nó desta casa (a saída é de outro dono)."""
        pedir = getattr(self._gerenciador, "pedir_o_no_novo", None)
        if not destino or not callable(pedir) or pedir(destino) is None:
            return False
        self._acordar_a_volta("ouvido")
        return True

    def _carimbar_a_haptica(self) -> None:
        """O relógio da conexão: quem já tem o laço da háptica de pé no cabo."""
        cabo = self._cabo
        if cabo is None:
            return
        de_pe = cabo.aparelhos()
        for uniq, marca in self._aparelho_de.items():
            if marca in de_pe:
                RELOGIO.marcar(uniq, HAPTICA)

    def _o_tocador_de(self, chave: str) -> tuple[Any, str] | None:
        """O tocador do aparelho deste controle e o nó em que ele toca."""
        marca = self._aparelho_de.get(chave)
        if marca is None:
            return None
        tocador = self._tocador_do_aparelho(marca)
        if tocador is None:
            return None
        endpoint = self._endpoints.get(marca)
        return tocador, str(getattr(endpoint, "nome", "") or "")

    def tocar_o_estalo(self, uniq: str, recorte: Any) -> bool:
        """O estalo do tiro no alto-falante do controle de ``uniq``.

        O-SOM-DO-TIRO-SAI-TAMBEM-NO-CONTROLE-01: no nó de som dele, com o volume
        que ele já escolheu; no rádio, só com fatia livre (cede quando o
        governador recusou a vaga ou a ponte está cedendo). O tocador cala
        quando o jogo toca no nó.
        """
        from hefesto_dualsense4unix.integrations.alto_falante_bt import nome_do_sink

        chave = next((u for u in self.uniqs_com_no() if _mesmo_controle(u, uniq)), None)
        if chave is None or recorte is None:
            return False
        if self._o_radio_cede(chave):
            logger.debug("tato_estalo_cede_ao_radio", uniq=chave)
            return False
        sink = nome_do_sink(chave)
        if not sink:
            return False
        tocador = self._tocador_do_estalo(sink)
        if tocador is None or getattr(tocador, "recusado", False) is True:
            return False
        tocador.tocar(recorte)
        return True

    def _o_radio_cede(self, uniq: str) -> bool:
        """Este controle está no rádio sem fatia livre para mais som?"""
        if any(_mesmo_controle(u, uniq) for u, _tipo in self._esperando_vaga):
            return True
        for dono, vaga in list(self._vaga_da_ponte.items()):
            if _mesmo_controle(dono, uniq) and dono in self._pontes:
                return bool(getattr(vaga, "cedendo", False))
        return False

    def _tocador_do_estalo(self, sink: str) -> Any:
        tocador = self._estalos.get(sink)
        if tocador is not None:
            return tocador
        from hefesto_dualsense4unix.integrations.transiente_do_jogo import TocadorDoEstalo

        with self._trava_do_rumble, self._porta:
            if self._parar.is_set():
                return None
            tocador = self._estalos.get(sink)
            if tocador is None:
                tocador = TocadorDoEstalo(sink, ao_mudar=self._acordar_a_volta)
                self._estalos = MappingProxyType({**self._estalos, sink: tocador})
        return tocador

    def _conferir_os_estalos(self) -> None:
        """O tocador do estalo de um nó que saiu sai junto."""
        if not self._estalos:
            return
        from hefesto_dualsense4unix.integrations.alto_falante_bt import nome_do_sink

        de_pe = {nome_do_sink(u) for u in self.uniqs_com_no()}
        for sink, tocador in list(self._estalos.items()):
            if sink in de_pe:
                continue
            with self._trava_do_rumble:
                self._estalos = MappingProxyType(
                    {n: t for n, t in self._estalos.items() if n != sink}
                )
            tocador.parar()

    def testar_a_haptica(self, uniq: str, ligado: bool) -> dict[str, Any]:
        """O botão «Háptica» da aba Vibração: a forma que este controle escolheu, no tocador DELE.

        A forma é a que o tiro tocaria (``tato_vivo.escolhas_ativas`` e a lista de
        :mod:`formas_de_haptica`), pelo mesmo ``tocar_o_toque``, a cada rebate da janela até o
        «Parar». «Do estilo» toca a forma do estilo; o «—» e o controle sem escolha recusam; o Som
        no corpo toca um trecho fixo de grave. O par de teste só sobra quando a forma não pode tocar
        (o rádio sem fatia livre para a forma longa, o tocador fora do ar), e a resposta diz.
        """
        chave = self._chave_do_rumble(uniq)
        if chave is None:
            return {
                "status": "sem_controle",
                "motivo": "este controle não está na mesa, ou não tem háptica",
            }
        if not ligado:
            self._soltar_o_teste_da_haptica(chave)
            return {"status": "ok", "uniq": chave, "ligado": False, "leva": False}
        forma = self._a_forma_do_teste(chave)
        if forma is None:
            if chave in self._teste_da_haptica:
                self._soltar_o_teste_da_haptica(chave)
            return {
                "status": "sem_efeito",
                "uniq": chave,
                "ligado": False,
                "leva": False,
                "motivo": FRASE_SEM_EFEITO_NO_TESTE,
            }
        with self._trava_do_rumble:
            self._teste_da_haptica = MappingProxyType(
                {**self._teste_da_haptica, chave: time.monotonic()}
            )
        resposta: dict[str, Any] = {"status": "ok", "uniq": chave, "ligado": True, "forma": forma}
        if self._a_forma_ja_esta_em_laco(chave, forma):
            resposta["leva"] = self._a_haptica_leva(chave)
            return resposta
        if self._tocar_a_forma_do_teste(chave, forma):
            if chave in self._teste_no_par:
                with self._trava_do_rumble:
                    self._teste_no_par = self._teste_no_par - {chave}
                self._tirar_o_par_do_teste(chave, tinha_o_par=True)
            resposta["leva"] = self._a_haptica_leva(chave)
        else:
            if forma in formas_de_haptica.FORMAS_LONGAS and self._o_radio_cede(chave):
                resposta["motivo_da_forma"] = "o rádio está sem fatia livre para a forma longa"
            with self._trava_do_rumble:
                self._teste_no_par = self._teste_no_par | {chave}
            resposta["leva"] = bool(self._levar_ao_tocador(
                chave, *PAR_DO_TESTE_DA_HAPTICA, reaplicar=None, onda=None, vivo=False,
                do_jogo=False,
            ))
            resposta["par"] = list(PAR_DO_TESTE_DA_HAPTICA)
        self._acordar_a_volta()
        return resposta

    def _a_forma_do_teste(self, chave: str) -> str | None:
        """A forma que o tiro tocaria neste controle agora; ``None`` quando ele não toca."""
        from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
        from hefesto_dualsense4unix.daemon.subsystems import tato_vivo

        escolha = tato_vivo.escolhas_ativas(self._daemon).get(norm_mac(chave) or "")
        return formas_de_haptica.forma_que_vale(escolha, tato_vivo.estilo_ativo(self._daemon))

    def por_onde_vai_o_rumble(self, uniq: str) -> dict[str, Any]:
        """Por onde o rumble do pad Xbox deste controle vai agora, e o porquê; nunca levanta.

        ``rota`` é ``haptica_fina`` ou ``motores_do_hid``; ``porque`` diz a condição que faltou,
        se o jogo não vibra (``sem_rumble_agora``), ou se o caminho está de pé (``leva``) ou caído.
        """
        try:
            chave = self._chave_do_rumble(uniq)
            marca = self._aparelho_de.get(chave) if chave is not None else None
            if chave is None or marca is None:
                return {"rota": "motores_do_hid", "porque": "sem_aparelho"}
            endpoint = self._endpoints.get(marca)
            if endpoint is None or getattr(endpoint, "module_id", None) is None or not getattr(
                endpoint, "nome", ""
            ):
                return {"rota": "motores_do_hid", "porque": "sem_endpoint"}
            if GANHO.pct(chave) <= 0:
                return {"rota": "motores_do_hid", "porque": "ganho_zero"}
            tocador = self._tocadores.get(marca)
            timbre = (
                tocador.timbre_de_agora()
                if tocador is not None and getattr(tocador, "dono", "") == chave
                and callable(getattr(tocador, "timbre_de_agora", None))
                else None
            )
            vivo, leva = chave in self._rumble_vivo, self._a_haptica_leva(chave)
            return {
                "rota": "haptica_fina",
                "porque": ("leva" if leva else "caminho_caido") if vivo else "sem_rumble_agora",
                "timbre": timbre,
            }
        except Exception as exc:
            logger.debug("haptica_fina_rota_ilegivel", err=str(exc))
            return {"rota": None, "porque": "ilegivel"}

    def _o_vestido_do_rumble(self, chave: str) -> tuple[str | None, str | None]:
        """O estilo do perfil ativo e a forma deste controle, que dão o timbre do rumble."""
        from hefesto_dualsense4unix.daemon.subsystems import tato_vivo

        try:
            return tato_vivo.estilo_ativo(self._daemon), self._a_forma_do_teste(chave)
        except Exception:
            logger.debug("haptica_fina_vestido_ilegivel", exc_info=True)
            return None, None

    def _a_forma_ja_esta_em_laco(self, chave: str, forma: str) -> bool:
        """O rebate da janela só renova o prazo: a forma de agora já volta no tocador dele."""
        if self._forma_em_laco.get(chave) != forma:
            return False
        alvo = self._o_tocador_de(chave)
        return alvo is not None and bool(getattr(alvo[0], "tocando_em_laco", False))

    def _tocar_a_forma_do_teste(self, chave: str, forma: str) -> bool:
        """A forma em laço no tocador do controle, até o «Parar»; ``False`` se não pôde tocar.

        O ganho da linha «Háptica por áudio» vale na volta seguinte, porque quem o aplica é o
        caminho do controle; trocar o «Efeito háptico» troca a forma no rebate seguinte.
        """
        if not self._quer_a_haptica_fina(chave):
            return False
        if forma in formas_de_haptica.FORMAS_LONGAS and self._o_radio_cede(chave):
            return False
        alvo = self._o_tocador_de(chave)
        if alvo is None:
            return False
        tocador, sink = alvo
        tocador.tocar_em_laco(_amostras_do_teste(forma), "centro", sink=sink, dono=chave,
                              forma=forma)
        with self._trava_do_rumble:
            self._forma_em_laco = MappingProxyType({**self._forma_em_laco, chave: forma})
        return True

    def _soltar_o_teste_da_haptica(self, chave: str) -> None:
        """Cala só o que o teste pôs, devolve o rumble do jogo e tira o teste da lista."""
        alvo = self._o_tocador_de(chave)
        if alvo is not None and self._forma_em_laco.get(chave):
            alvo[0].soltar_o_laco()
        with self._trava_do_rumble:
            self._forma_em_laco = MappingProxyType(
                {u: f for u, f in self._forma_em_laco.items() if u != chave}
            )
            self._teste_da_haptica = MappingProxyType(
                {u: t for u, t in self._teste_da_haptica.items() if u != chave}
            )
            tinha_o_par = chave in self._teste_no_par
            self._teste_no_par = self._teste_no_par - {chave}
        self._tirar_o_par_do_teste(chave, tinha_o_par=tinha_o_par)

    def _tirar_o_par_do_teste(self, chave: str, *, tinha_o_par: bool) -> None:
        jogo = self._rumble_vivo.get(chave)
        if jogo is None:
            self.levar_o_rumble(chave, 0, 0)
            return
        if not tinha_o_par:
            return
        reaplicar = jogo[0]
        if callable(reaplicar):
            try:
                reaplicar()
                return
            except Exception as exc:
                logger.debug("haptica_teste_devolver_o_rumble_falhou", err=str(exc))
        marca = self._aparelho_de.get(chave)
        tocador = self._tocadores.get(marca) if marca is not None else None
        if tocador is not None and any(tocador.nivel):
            tocador.calar()

    def _conferir_o_teste_da_haptica(self) -> None:
        """O teste que a janela deixou de rebater solta: o tocador não fica preso ligado."""
        if not self._teste_da_haptica:
            return
        from hefesto_dualsense4unix.daemon.subsystems.rumble import TETO_DO_RUMBLE_FIXADO_S

        agora = time.monotonic()
        for chave, quando in list(self._teste_da_haptica.items()):
            if agora - quando > TETO_DO_RUMBLE_FIXADO_S:
                logger.info("haptica_teste_solto_sem_rebate", controle=self._aparelho_de.get(chave))
                self._soltar_o_teste_da_haptica(chave)

    def _retrato_do_rumble(self, chave: str) -> tuple[str | None, bool, bool, bool]:
        """``(marca, quer o rumble pelo áudio, a háptica leva, vai pelo áudio)`` agora."""
        return (
            self._aparelho_de.get(chave),
            self._quer_o_rumble_pelo_audio(chave),
            self._a_haptica_leva(chave),
            self.a_vibracao_vai_pelo_audio_em(chave),
        )

    def _esquecer_o_rumble(self, uniq: str) -> None:
        with self._trava_do_rumble:
            if any(_mesmo_controle(u, uniq) for u in self._rumble_vivo):
                self._rumble_vivo = MappingProxyType({
                    u: v for u, v in self._rumble_vivo.items() if not _mesmo_controle(u, uniq)
                })

    def _chave_do_rumble(self, uniq: str) -> str | None:
        """O ``uniq`` na grafia da mesa (a chave de :attr:`_aparelho_de`), pelos dígitos."""
        if uniq in self._aparelho_de:
            return uniq
        for chave in list(self._aparelho_de):
            if _mesmo_controle(chave, uniq):
                return chave
        return None

    def _tocador_do_aparelho(self, marca: str) -> Any:
        """O tocador do aparelho, criado no primeiro rumble que o pede; ``None`` depois do stop."""
        tocador = self._tocadores.get(marca)
        if tocador is not None:
            return tocador
        from hefesto_dualsense4unix.integrations import endpoint_de_haptica

        with self._trava_do_rumble, self._porta:
            if self._parar.is_set():
                return None
            tocador = self._tocadores.get(marca)
            if tocador is None:
                tocador = endpoint_de_haptica.TocadorDoRumble(
                    marca, ao_mudar=self._acordar_a_volta
                )
                self._tocadores = MappingProxyType({**self._tocadores, marca: tocador})
        return tocador

    def _parar_o_tocador(self, marca: str) -> None:
        """O tocador sai ANTES do endpoint do aparelho, como o laço e a ponte."""
        tocador = self._tocadores.get(marca)
        if tocador is None:
            return
        with self._trava_do_rumble:
            self._tocadores = MappingProxyType(
                {n: t for n, t in self._tocadores.items() if n != marca}
            )
        tocador.parar()

    def _quer_o_rumble_pelo_audio(self, chave: str) -> bool:
        """O aparelho tem endpoint e a háptica dele não está em 0: o rumble pode tocar ali.

        Com o jogo tocando no endpoint ou sem ele (A-VIBRACAO-DO-CABO-ACORDA-O-MOTOR-E-DEVOLVE-
        A-HAPTICA-01): o motor só acorda no report com o bit que cala o PCM, então com o jogo
        tocando a vibração dele vai como áudio, somada à háptica dele.
        """
        return self._o_que_falta_ao_audio(chave) is None

    def _o_que_falta_ao_audio(self, chave: str) -> str | None:
        """Por que o áudio não chega a este aparelho. ``None`` = nada falta."""
        marca = self._aparelho_de.get(chave)
        if marca is None:
            return RECUSA_SEM_APARELHO
        endpoint = self._endpoints.get(marca)
        if (endpoint is None or getattr(endpoint, "module_id", None) is None
                or not getattr(endpoint, "nome", "")):
            return RECUSA_SEM_ENDPOINT
        return None if GANHO.pct(chave) > 0 else RECUSA_FORCA_ZERO

    def _o_que_falta_a_fina(self, chave: str) -> str | None:
        """Por que o que é NOSSO não toca aqui. ``None`` = nada falta."""
        if self._aparelho_de.get(chave) in self._aparelhos_com_jogo:
            return RECUSA_JOGO_NO_ENDPOINT
        return self._o_que_falta_ao_audio(chave)

    def _quer_a_haptica_fina(self, chave: str) -> bool:
        """O que é NOSSO (o toque, o corpo, o estalo): só onde o jogo não toca a háptica dele.

        O rumble não passa por aqui: a vibração do jogo soma na háptica do jogo
        (:meth:`_quer_o_rumble_pelo_audio`).
        """
        return self._o_que_falta_a_fina(chave) is None

    def _recebe_o_rumble(self, uniq: str) -> bool:
        """O tocador do aparelho deste controle está de pé tocando o rumble DELE."""
        if not self._tocadores:
            return False
        chave = self._chave_do_rumble(uniq)
        if chave is None or not self._quer_o_rumble_pelo_audio(chave):
            return False
        marca = self._aparelho_de.get(chave)
        tocador = self._tocadores.get(marca) if marca is not None else None
        return bool(tocador is not None and tocador.vivo and tocador.dono == chave)

    def _a_haptica_leva(self, chave: str) -> bool:
        """O caminho do tocador ao controle está de pé AGORA, e é o deste controle."""
        return self._recebe_o_rumble(chave) and self._o_caminho_do_audio_esta_de_pe(chave)

    def _o_caminho_do_audio_esta_de_pe(self, chave: str) -> bool:
        """Do endpoint ao controle há caminho: o laço do cabo ou a ponte do rádio."""
        marca = self._aparelho_de.get(chave)
        cabo = self._cabo
        if cabo is not None and marca is not None:
            rota = cabo.aparelhos().get(marca)
            if rota is not None and getattr(rota, "dono", "") == chave:
                return cabo.leva_os_motores(marca) is True
        ponte = self._pontes.get(chave)
        endpoint = self._endpoints.get(marca) if marca is not None else None
        if ponte is None or endpoint is None:
            return False
        if not self._a_ponte_leva_a_haptica(chave):
            return False
        if self._endpoint_da_ponte.get(chave) != getattr(endpoint, "nome", None):
            return False
        de_pe = getattr(ponte, "esta_de_pe", None)
        try:
            return bool(de_pe()) if callable(de_pe) else False
        except Exception:
            return False

    def _ver_quem_toca_nos_endpoints(self) -> None:
        """Quem toca nos endpoints além dos nossos tocadores — só com tocador na mesa."""
        if not self._tocadores:
            self._clientes_do_rumble = frozenset()
            return
        from hefesto_dualsense4unix.integrations.endpoint_de_haptica import (
            fluxos_nos_endpoints,
        )

        nomes = {
            marca: str(getattr(ep, "nome", "") or "")
            for marca, ep in list(self._endpoints.items())
        }
        try:
            lido = fluxos_nos_endpoints([n for n in nomes.values() if n])
        except Exception as exc:
            logger.debug("haptica_fina_fluxos_ilegiveis", err=str(exc))
            lido = None
        if lido is None:
            return
        nossos, com_outro = lido
        self._clientes_do_rumble = nossos
        self._aparelhos_com_jogo = frozenset(
            marca for marca, nome in nomes.items() if nome and nome in com_outro
        )

    def _conferir_os_tocadores(self, aparelho_de: Mapping[str, str]) -> None:
        """O tocador cujo dono saiu da mesa cala: não há controle a quem levá-lo."""
        for marca, tocador in list(self._tocadores.items()):
            dono = tocador.dono
            if dono and any(tocador.nivel) and aparelho_de.get(dono) != marca:
                tocador.calar()

    def _conferir_o_rumble(self) -> None:
        """Quem tem rumble vivo e viu o caminho abrir, fechar ou trocar reaplica."""
        from hefesto_dualsense4unix.daemon.battery_journal import mascarar_endereco

        for chave, (reaplicar, antes) in dict(self._rumble_vivo).items():
            agora = self._retrato_do_rumble(chave)
            if agora == antes or not callable(reaplicar):
                continue
            logger.info(
                "haptica_fina_do_rumble_mudou",
                uniq=mascarar_endereco(chave),
                controle=agora[0],
                leva=agora[2],
            )
            try:
                reaplicar()
            except Exception as exc:
                logger.debug("haptica_fina_reaplicar_falhou", err=str(exc))

    def _o_jogo_manda_nos_motores(self) -> bool:
        """No Modo Nativo o dono dos motores é o jogo, no cabo E no rádio."""
        from hefesto_dualsense4unix.daemon.subsystems import rumble

        return rumble.modo_nativo_manda_nos_motores(getattr(self, "_daemon", None))

    def _casar_o_cabo(
        self,
        controles: list[Any],
        motores: list[str] | None,
    ) -> None:
        """Um laço por DualSense no cabo, do endpoint do aparelho à placa dele.

        A-HAPTICA-CHEGA-A-QUEM-ENTRA-DEPOIS-01, itens 3 e 4, pelo aparelho desde
        a A-HAPTICA-E-POR-APARELHO-01 (02/10/2026). O laço leva ao controle o
        que o jogo toca no endpoint DELE, nos quatro canais, pelo ganho; sem
        portão de quem mexe (A-HAPTICA-E-DO-JOGO-SEM-PORTAO-DE-QUEM-MEXE-01):
        o jogo individualizado toca em cada endpoint o que é de cada um, e o
        que toca em todos chega a todos. A placa é a do dono
        (``alto_falante_bt.sink_do_controle``), e só vale se for uma placa de
        quatro canais que não é nossa (``motores``, a leitura da volta): sem
        a placa nossa o controle segue pela placa, sem laço, e o registro lhe dá o bloco
        pelo ``BUSNUM-DEVNUM`` (``audio_ks_dualsense.controles_do_registro``).

        ``motores`` ``None`` é o servidor que não respondeu: o laço de quem
        segue no cabo FICA como está — ele é um processo do
        PipeWire, e não depende do ``pipewire-pulse`` que travou. Só cai o de
        quem saiu do cabo, que o ``/sys`` diz sem perguntar ao servidor.
        """
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            e_radio,
            sink_do_controle,
        )
        from hefesto_dualsense4unix.integrations.endpoint_de_haptica import MARCA_DO_NOME
        from hefesto_dualsense4unix.integrations.haptica_do_cabo import (
            RotaDoCabo,
            alvo_do_no,
        )

        na_mesa = [str(getattr(c, "uniq", "") or "") for c in controles]
        na_mesa = [u for u in na_mesa if u]
        no_cabo = [
            str(getattr(c, "uniq", "") or "")
            for c in controles
            if not e_radio(str(getattr(c, "transporte", "") or ""))
        ]
        cabo = self._cabo
        if not [u for u in no_cabo if u] and (cabo is None or not cabo.aparelhos()):
            self._casar_os_ouvidos_das_placas({})
            return
        rotas: dict[str, Any] = {}
        if motores is None:
            antes = cabo.aparelhos() if cabo is not None else {}
            for marca, rota in antes.items():
                dono = str(getattr(rota, "dono", "") or "")
                if dono in no_cabo and self._aparelho_de.get(dono) == marca:
                    rotas[marca] = rota
            logger.debug("haptica_do_cabo_servidor_mudo", ficam=sorted(rotas))
            self._o_cabo().casar(rotas, self._ganhos_das_rotas(rotas))
            return
        placas = set(motores)
        ouvir: dict[str, str] = {}
        for uniq in no_cabo:
            placa = sink_do_controle(uniq, na_mesa) if uniq else ""
            if not placa or placa not in placas or MARCA_DO_NOME in placa:
                continue
            ouvir[uniq] = placa
            marca = self._aparelho_de.get(uniq)
            endpoint = self._endpoint_de(uniq)
            if marca is None or endpoint is None or getattr(endpoint, "module_id", None) is None:
                continue
            captura, destino = alvo_do_no(str(endpoint.nome)), alvo_do_no(placa)
            if not captura or not destino:
                continue
            rotas[marca] = RotaDoCabo(
                captura=captura, destino=destino, origem=str(endpoint.nome), dono=uniq
            )
        self._o_cabo().casar(rotas, self._ganhos_das_rotas(rotas))
        self._casar_os_ouvidos_das_placas(self._so_com_o_jogo_no_endpoint(ouvir))

    def _dizer_o_ganho_do_radio(self, vivos: Mapping[str, str]) -> None:
        """A borda do ganho da háptica de cada controle no rádio, com o ``uniq``.

        OS-QUATRO-EM-HARMONIA-01, item 6: no rádio o ganho vai na amostra da
        ponte (``ConversorDeHaptica``), e só esta linha diz quanto cada controle
        leva no fio. Uma linha por mudança, nunca por volta.
        """
        dito = dict(self._ganho_do_radio_dito)
        for uniq in vivos:
            pct = GANHO.pct_que_vale(uniq)
            if dito.get(uniq) != pct:
                dito[uniq] = pct
                logger.info("som_radio_ganho_da_haptica", uniq=uniq, pct=pct)
        self._ganho_do_radio_dito = MappingProxyType(
            {u: p for u, p in dito.items() if u in vivos}
        )

    @staticmethod
    def _ganhos_das_rotas(rotas: Mapping[str, Any]) -> dict[str, float]:
        """O ganho da háptica de cada laço, pelo controle dono da rota, e de nenhum outro."""
        return {
            marca: GANHO.fator(str(getattr(rota, "dono", "") or "") or None)
            for marca, rota in rotas.items()
        }

    def _casar_os_ouvidos_das_placas(self, ouvir: Mapping[str, str]) -> None:
        """Um ouvido por controle no cabo, na placa dele; quem saiu ou trocou de placa desce."""
        from hefesto_dualsense4unix.integrations.alto_falante_bt import OuvidoDaPlaca
        from hefesto_dualsense4unix.integrations.envelope_da_haptica import ouvido_da_placa

        vivos = dict(self._ouvidos_das_placas)
        for uniq, ouvido in list(vivos.items()):
            if ouvir.get(uniq) != getattr(ouvido, "placa", None) or not ouvido.vivo:
                vivos.pop(uniq)
                ouvido.descer()
        for uniq, placa in ouvir.items():
            if uniq in vivos:
                continue
            ouvido = ouvido_da_placa(OuvidoDaPlaca, placa, uniq, self._daemon)
            if ouvido.subir():
                vivos[uniq] = ouvido
            else:
                logger.debug("haptica_ouvido_da_placa_sem_fonte", motivo=ouvido.motivo)
        if not self._guardar_se_no_ar(
            functools.partial(setattr, self, "_ouvidos_das_placas", MappingProxyType(vivos))
        ):
            for ouvido in vivos.values():
                ouvido.descer()

    def _casar_os_ouvidos_do_radio(self, escutar: Mapping[str, tuple[str, int, str]]) -> None:
        """Um ouvido por nó aberto de quem, no Nativo, espera o som do jogo; o resto desce.

        ``escutar`` é ``{nó: (uniq, canais, papel)}`` desta volta. Quem ganhou a
        ponte, fechou o fluxo, saiu da mesa ou saiu do Nativo não está nele.
        """
        from hefesto_dualsense4unix.integrations.alto_falante_bt import OuvidoDoNo

        vivos = dict(self._ouvidos_do_radio)
        for no, ouvido in list(vivos.items()):
            pedido = escutar.get(no)
            if pedido is None or pedido[0] != ouvido.uniq or not ouvido.vivo:
                vivos.pop(no)
                ouvido.descer()
        agora = time.monotonic()
        recuo = self._ouvido_sem_fonte
        for no in [n for n, (u, _q) in recuo.items() if escutar.get(n, ("",))[0] != u]:
            recuo.pop(no)
        for no, (uniq, canais, papel) in escutar.items():
            if no in vivos:
                continue
            falhou = recuo.get(no)
            if falhou is not None and agora - falhou[1] < RECUO_DO_OUVIDO_SEM_FONTE_S:
                continue
            ouvido = OuvidoDoNo(no=no, uniq=uniq, canais=canais, papel=papel)
            if ouvido.subir():
                recuo.pop(no, None)
                vivos[no] = ouvido
            else:
                recuo[no] = (uniq, agora)
                logger.debug("som_ouvido_do_radio_sem_fonte", no=no, motivo=ouvido.motivo)
        if not self._guardar_se_no_ar(
            functools.partial(setattr, self, "_ouvidos_do_radio", MappingProxyType(vivos))
        ):
            for ouvido in vivos.values():
                ouvido.descer()

    def _guardar_se_no_ar(self, guardar: Callable[[], object]) -> bool:
        """Guarda o que a volta subiu, se o stop não passou. False = quem chama desce.

        O ``stop`` põe o ``_parar`` sob a mesma ``_porta``, e só depois tira a
        cópia do que desce: o que a volta guarda antes dele, ele vê; o que a volta
        subiu depois, não entra nos dicionários.
        """
        with self._porta:
            if self._parar.is_set():
                return False
            guardar()
            return True

    def haptica_no_ar(self, uniq: str) -> bool:
        """Há háptica chegando a ESTE controle agora? LEITURA pura, nunca levanta.

        A pergunta marca quem olha: a primeira depois de :data:`OLHAR_S` sem pergunta acorda a
        volta, que sobe o ouvido da placa (a resposta certa chega na leitura seguinte).
        """
        agora = time.monotonic()
        olhado, self._olhado_em = self._olhado_em, agora
        if olhado is None or agora - olhado >= OLHAR_S:
            self._acordar_a_volta("olhar")
        try:
            if GANHO.fator(uniq) <= 0:
                return False
            for dono, ouvido in dict(self._ouvidos_das_placas).items():
                if _mesmo_controle(dono, uniq):
                    return self._o_no_tem_sinal(str(ouvido.placa)) is True
            for dono in list(self._pontes):
                if not _mesmo_controle(dono, uniq):
                    continue
                lendo = self._endpoint_da_ponte.get(dono) or ""
                return self._a_ponte_leva_a_haptica(dono) and bool(lendo) and (
                    self._o_no_tem_sinal(lendo) is True
                )
        except Exception:
            logger.debug("haptica_no_ar_ilegivel", exc_info=True)
        return False

    def _dizer_sem_porta_propria(self, marca: str, uniq: str) -> None:
        """O aparelho sem a porta USB própria fica sem o nó da Sony, e o log diz por quê.

        Sem o gadget do pad (TODO-PAD-TEM-PORTA-PROPRIA-01), nenhum endpoint com o nome da
        Sony nasce; fora do Modo Nativo nasce o nó sem porta, só do Hefesto
        (TODAS-AS-FEATURES-VALEM-EM-TODO-MODO-LIGADO-01). A linha sai na mudança do motivo
        (:func:`pad_usb.porque_sem_porta`), porque a volta roda a cada :data:`RECONCILIA_S`.
        """
        from hefesto_dualsense4unix.integrations.pad_usb import porque_sem_porta

        motivo = porque_sem_porta(uniq)
        if self._sem_porta.get(marca) == motivo:
            return
        self._sem_porta[marca] = motivo
        logger.info("haptica_sem_porta_propria", uniq=uniq, motivo=motivo)

    def _donos_dos_fluxos(self) -> frozenset[str] | None:
        """Os clientes do servidor de som que tocam nos endpoints de háptica. ``None`` = não sei."""
        from hefesto_dualsense4unix.integrations.alto_falante_bt import donos_dos_fluxos

        nomes = [str(getattr(ep, "nome", "") or "") for ep in self._endpoints.values()]
        nomes = [n for n in nomes if n]
        if not nomes:
            return frozenset()
        try:
            donos = donos_dos_fluxos(nomes)
        except Exception as erro:
            logger.debug("haptica_donos_ilegiveis", err=str(erro))
            return None
        nossos = self._clientes_do_rumble
        if donos is not None and nossos:
            donos = frozenset(d for d in donos if d not in nossos)
        return donos

    def _casar_as_pontes(self, controles: list[Any]) -> None:
        """Os endpoints dos aparelhos, a ponte de cada controle no rádio e o laço do cabo.

        Roda na thread de reconciliação, junto com os nós — as duas coisas
        respondem à mesma lista, e separá-las abriria a janela em que o nó
        existe e a ponte não (ou o contrário). ``controles`` são os DualSense
        da mesa nos DOIS transportes: cada um tem o endpoint dele
        (A-HAPTICA-E-POR-APARELHO-01, 02/10/2026).
        """
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            CANAIS_DA_HAPTICA,
            CANAIS_DO_ENCODER,
            PonteDeSomPorRadio,
            e_radio,
            fonte_do_monitor_do_no,
            garantir_a_placa_cheia,
            nome_do_sink,
            rodar_pactl,
            sink_esta_tocando,
            sinks_com_motores,
            taxa_da_fonte,
        )
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
            o_microfone_esta_no_ar,
        )
        from hefesto_dualsense4unix.integrations.endpoint_de_haptica import (
            SEM_PORTA,
            EndpointDeHaptica,
            ancora_da_interface,
            ancora_do_gadget,
            e_sem_porta,
            endpoints_de_pe_ou_nada,
            varrer_endpoints_orfaos,
        )
        from hefesto_dualsense4unix.integrations.envelope_da_haptica import espiar_a_haptica
        from hefesto_dualsense4unix.integrations.pad_usb import a_ancora_ou_a_espera

        vivos: dict[str, str] = {}
        for c in controles:
            uniq = str(getattr(c, "uniq", "") or "")
            if uniq and e_radio(str(getattr(c, "transporte", "") or "")):
                vivos[uniq] = str(getattr(c, "caminho", "") or "")

        from hefesto_dualsense4unix.integrations.filho_de_som import (
            derrubar_leitor_de_pipe,
        )

        for uniq in [u for u in self._pontes if u not in vivos]:
            ponte = self._pontes.pop(uniq, None)
            if ponte is not None:
                ponte.descer()
                logger.info("som_ponte_derrubada", uniq=uniq)
        aparelho_de = self._aparelhos_da_mesa(controles)
        de_pe_agora = self._aparelhos_de_pe(aparelho_de)
        self._conferir_os_tocadores(aparelho_de)

        for marca in [m for m in self._endpoints if m not in de_pe_agora]:
            self._o_cabo().soltar(marca)
            self._parar_o_tocador(marca)
            endpoint = self._endpoints.pop(marca, None)
            if endpoint is not None:
                endpoint.parar()
        de_pe: dict[str, list[tuple[str, str]]] | None = None
        with contextlib.suppress(Exception):
            de_pe = endpoints_de_pe_ou_nada()
        if de_pe is not None:
            for marca in [m for m, e in self._endpoints.items() if e.no_ar(de_pe) is False]:
                logger.warning("haptica_endpoint_sumiu_por_fora_na_volta", controle=marca)
                self._o_cabo().soltar(marca)
                self._parar_o_tocador(marca)
                self._endpoints.pop(marca, None)
            com_porta = [
                m for m, u in de_pe_agora.items()
                if m in self._endpoints or ancora_do_gadget(u) is not None
            ]
            sem_porta = [
                m for m in de_pe_agora
                if e_sem_porta(getattr(self._endpoints.get(m), "ancora", None))
            ]
            with contextlib.suppress(Exception):
                caidos = set(varrer_endpoints_orfaos(
                    com_porta, de_pe=de_pe, sem_porta=sem_porta, na_mesa=de_pe_agora
                ))
                de_pe = {
                    nome: [(m, c) for m, c in instancias if m not in caidos]
                    for nome, instancias in de_pe.items()
                }

        na_ordem = self._nos_na_ordem(de_pe_agora, de_pe)
        for marca in [m for m in self._sem_porta if m not in de_pe_agora]:
            self._sem_porta.pop(marca, None)
        for marca in na_ordem:
            uniq = de_pe_agora[marca]
            atual = self._endpoints.get(marca)
            if atual is not None:
                propria = ancora_do_gadget(uniq)
                sem_porta_atual = e_sem_porta(atual.ancora)
                mesma = (
                    propria is None and not self._o_jogo_manda_nos_motores()
                    if sem_porta_atual
                    else propria is not None and propria.syspath == atual.ancora.syspath
                )
                if mesma:
                    if sem_porta_atual:
                        self._dizer_sem_porta_propria(marca, uniq)
                    self._renovar_o_rotulo_da_haptica(atual)
                    continue
                lido = {self._endpoint_da_ponte.get(u) for u in self._pontes}
                if not sem_porta_atual and (
                    atual.nome in lido or sink_esta_tocando(atual.nome, na_duvida=True)
                ):
                    continue
                self._o_cabo().soltar(marca)
                self._parar_o_tocador(marca)
                self._endpoints.pop(marca, None)
                atual.parar()
                if propria is None:
                    logger.info("haptica_endpoint_desce_sem_a_porta", controle=marca)
                else:
                    logger.info(
                        "haptica_endpoint_reancorado", controle=marca, ancora=propria.syspath
                    )
            if not uniq:
                continue
            interface, espera = a_ancora_ou_a_espera(uniq)
            propria = ancora_da_interface(interface)
            if propria is None:
                if espera:
                    logger.debug("haptica_endpoint_espera_o_gadget", controle=marca)
                    continue
                self._dizer_sem_porta_propria(marca, uniq)
                if self._o_jogo_manda_nos_motores():
                    continue
                propria = SEM_PORTA
            else:
                self._sem_porta.pop(marca, None)
            endpoint = EndpointDeHaptica(uniq=uniq, ancora=propria)
            if endpoint.iniciar():
                self._endpoints[marca] = endpoint
                if atual is None and getattr(endpoint, "module_id", None) is not None:
                    self._avisar_quem_o_jogo_nao_conhece(marca)
        if not self._donos_da_volta:
            self._sem_registro_no_jogo = frozenset()

        motores: list[str] | None = None
        with contextlib.suppress(Exception):
            respostas: list[bool] = []

            def _perguntar(argv: list[str]) -> str | None:
                saida = rodar_pactl(argv)
                respostas.append(saida is not None)
                return saida

            lidos = list(sinks_com_motores(_perguntar))
            motores = lidos if all(respostas) else None
            GANHO.ler_do_daemon(getattr(self, "_daemon", None))
            for sink_com_motor in lidos:
                if self._parar.is_set():
                    break
                garantir_a_placa_cheia(sink_com_motor)

        self._ver_quem_toca_nos_endpoints()
        self._donos_da_volta = self._donos_dos_fluxos()

        try:
            self._casar_o_cabo(controles, motores)
        except Exception:
            logger.warning("haptica_do_cabo_falhou", exc_info=True)
        self._carimbar_a_haptica()

        self._dizer_o_ganho_do_radio(vivos)
        governador = self.governador
        esperando: set[tuple[str, str]] = set()
        o_jogo_manda = self._o_jogo_manda_nos_motores()
        leva_de: dict[str, bool] = {}
        escutar: dict[str, tuple[str, int, str]] = {}
        tocam: set[str] = set()
        self._nos_que_tocam = tocam
        for uniq, caminho in vivos.items():
            morta = self._pontes.get(uniq)
            terminou = getattr(morta, "terminou_sozinha", None)
            if morta is not None and callable(terminou) and terminou() is True:
                self._pontes.pop(uniq, None)
                self._modo_da_ponte.pop(uniq, None)
                logger.info("som_ponte_terminou_sozinha", uniq=uniq, motivo=morta.motivo)
            endpoint = self._endpoint_de(uniq)
            endpoint_aberto = endpoint is not None and sink_esta_tocando(endpoint.nome)
            leva = bool(endpoint_aberto and GANHO.pct(uniq) > 0)
            leva_de[uniq] = leva
            self._leva_da_ponte = MappingProxyType({**self._leva_da_ponte, uniq: leva})
            som_toca = sink_esta_tocando(
                nome_do_sink(uniq), na_duvida=uniq in self._pontes
            )
            if som_toca:
                tocam.add(uniq)
            lendo = endpoint.nome if (endpoint_aberto and endpoint is not None) else ""
            frente_toca = self._a_frente_toca(lendo)
            if (
                lendo
                and caminho
                and not leva
                and not som_toca
                and not frente_toca
                and uniq not in self._pontes
            ):
                escutar[lendo] = (uniq, CANAIS_DA_HAPTICA, "ouvido-haptica")
            if not som_toca and not leva and not frente_toca:
                self._descer_ponte_ociosa(uniq)
                self._dizer_por_que_sem_ponte(
                    uniq,
                    self._motivo_da_ponte_ociosa(uniq, endpoint, endpoint_aberto),
                )
                continue
            tipo = "som" if (som_toca or frente_toca) else "haptica"
            if o_jogo_manda and caminho and uniq not in self._pontes:
                abertos = {
                    **({nome_do_sink(uniq): (uniq, CANAIS_DO_ENCODER, "ouvido-som")}
                       if som_toca else {}),
                    **({lendo: (uniq, CANAIS_DA_HAPTICA, "ouvido-haptica")}
                       if lendo else {}),
                }
                escutar.update(abertos)
                if not frente_toca and not any(
                    self._o_no_tem_sinal(no) is True for no in abertos
                ):
                    self._dizer_por_que_sem_ponte(
                        uniq, "no Nativo, a ponte espera sinal no som ou na vibração"
                    )
                    continue
            if uniq in self._pontes:
                lia = self._endpoint_da_ponte.get(uniq, "")
                if lia == lendo:
                    self._modo_da_ponte[uniq] = tipo
                    continue
                anterior = self._pontes.pop(uniq)
                anterior.descer()
                if lia and lendo:
                    logger.info("som_ponte_troca_de_endpoint", uniq=uniq)
                elif lendo:
                    logger.info("som_ponte_ganha_a_haptica", uniq=uniq)
                else:
                    logger.info("som_ponte_solta_a_haptica", uniq=uniq)
            if not caminho:
                continue
            vaga: Any = None
            if governador is not None:
                from hefesto_dualsense4unix.daemon.subsystems.governador_do_radio import (
                    Recusa,
                )

                try:
                    vaga = governador.pedir_vaga(uniq, tipo)
                except Exception:
                    logger.warning(
                        "governador_pedido_de_vaga_falhou", uniq=uniq, modo=tipo, exc_info=True
                    )
                    vaga = None
                if isinstance(vaga, Recusa):
                    esperando.add((uniq, tipo))
                    self._dizer_por_que_sem_ponte(
                        uniq, f"o governador do rádio recusou a vaga: {vaga.frase}"
                    )
                    continue
            fonte, gravador, motivo = fonte_do_monitor_do_no(
                nome_do_sink(uniq), uniq=uniq, papel="som"
            )
            if fonte is None:
                if vaga is not None:
                    vaga.soltar("o som não teve fonte")
                if gravador is not None:
                    derrubar_leitor_de_pipe(gravador)
                self._ponte_recusada[uniq] = time.monotonic()
                logger.info("som_ponte_sem_fonte", uniq=uniq, motivo=motivo)
                self._dizer_por_que_sem_ponte(uniq, f"o som não teve fonte: {motivo}")
                continue
            fonte_h: Any = None
            gravador_h: Any = None
            if lendo:
                fonte_h, gravador_h, motivo_h = fonte_do_monitor_do_no(
                    lendo,
                    uniq=uniq,
                    papel="haptica",
                    canais=CANAIS_DA_HAPTICA,
                )
                if fonte_h is None:
                    if gravador_h is not None:
                        derrubar_leitor_de_pipe(gravador_h)
                    gravador_h = None
                    lendo = ""
                    logger.info("haptica_sem_fonte", uniq=uniq, motivo=motivo_h)
                    if not som_toca:
                        derrubar_leitor_de_pipe(gravador)
                        if vaga is not None:
                            vaga.soltar("a vibração não teve fonte")
                        self._descer_ponte_ociosa(uniq)
                        continue
                else:
                    fonte_h = espiar_a_haptica(
                        self._daemon, uniq, fonte_h, taxa=taxa_da_fonte("haptica"),
                        ganho=functools.partial(GANHO.fator, uniq),
                        vai=functools.partial(self._a_ponte_leva_a_haptica, uniq),
                    )
            ponte = PonteDeSomPorRadio(
                uniq=uniq,
                abrir_hidraw=functools.partial(self._abrir_hidraw, caminho),
                fonte_de_pcm=fonte,
                com_microfone=functools.partial(o_microfone_esta_no_ar, uniq),
                gravador=gravador,
                fonte_de_haptica=fonte_h,
                gravador_da_haptica=gravador_h,
                leva_a_haptica=functools.partial(self._a_ponte_leva_a_haptica, uniq),
                vaga=vaga,
                tipo=tipo,
                no_do_som=nome_do_sink(uniq),
                no_da_haptica=lendo,
                ganho_da_haptica=functools.partial(GANHO.fator, uniq),
                so_efeitos=functools.partial(self.so_efeitos, uniq),
            )
            if ponte.subir():
                if not self._guardar_se_no_ar(
                    functools.partial(self._pontes.__setitem__, uniq, ponte)
                ):
                    ponte.descer()
                    logger.info("som_ponte_tardia_derrubada", uniq=uniq)
                    continue
                self._modo_da_ponte[uniq] = tipo
                self._vaga_da_ponte = MappingProxyType({**self._vaga_da_ponte, uniq: vaga})
                for no in [n for n, pedido in escutar.items() if pedido[0] == uniq]:
                    escutar.pop(no)
                self._endpoint_da_ponte = MappingProxyType({
                    **self._endpoint_da_ponte, uniq: lendo,
                })
                self._ponte_recusada.pop(uniq, None)
                self._dizer_por_que_sem_ponte(uniq, None)
            else:
                ponte.descer()
                self._ponte_recusada[uniq] = time.monotonic()
                logger.info("som_ponte_nao_subiu", uniq=uniq, motivo=ponte.motivo)
                self._dizer_por_que_sem_ponte(uniq, f"a ponte não subiu: {ponte.motivo}")
        self._casar_os_ouvidos_do_radio(escutar)
        self._leva_da_ponte = MappingProxyType(leva_de)
        self._esperando_vaga = frozenset(esperando)
        self._sem_ponte_porque = MappingProxyType(
            {u: m for u, m in self._sem_ponte_porque.items() if u in vivos}
        )
        self._vaga_da_ponte = MappingProxyType(
            {u: v for u, v in self._vaga_da_ponte.items() if u in self._pontes}
        )
        self._conferir_os_estalos()
        self._conferir_o_teste_da_haptica()
        self._dizer_a_haptica_aos_controles(controles)
        self._conferir_o_rumble()

    def _dizer_a_haptica_aos_controles(self, controles: list[Any]) -> None:
        """Quem tem a háptica por áudio tocando AGORA, dito ao controlador (só a borda).

        Tocando = o endpoint com fluxo E o caminho de pé (a ponte do rádio levando a háptica,
        o laço aberto no cabo). O conjunto se guarda mesmo sem controlador que ouça a borda:
        :meth:`a_vibracao_vai_pelo_audio_em` o lê. Servidor de som mudo deixa tudo como estava.
        """
        definir = getattr(self._backend, "set_haptica_de_audio_for", None)
        from hefesto_dualsense4unix.integrations.alto_falante_bt import sinks_que_tocam

        caminhos: dict[str, tuple[str, str, str]] = {}
        for controle in controles:
            uniq = str(getattr(controle, "uniq", "") or "")
            chave = self._chave_do_rumble(uniq) if uniq else None
            marca = self._aparelho_de.get(chave) if chave is not None else None
            endpoint = self._endpoints.get(marca) if marca is not None else None
            nome = str(getattr(endpoint, "nome", "") or "")
            if chave is not None and marca is not None and nome:
                caminhos[uniq] = (chave, marca, nome)
        tocando: set[str] | None = set()
        if caminhos:
            try:
                tocando = sinks_que_tocam({n for _c, _m, n in caminhos.values()})
            except Exception:
                tocando = None
        if tocando is None:
            return
        ativos = {
            uniq
            for uniq, (chave, marca, nome) in caminhos.items()
            if nome in tocando and self._a_haptica_chega_ao_controle(uniq, chave, marca, nome)
        }
        antes = self._com_haptica_de_audio
        for uniq in sorted({*antes, *ativos}):
            if (uniq in ativos) == (uniq in antes) or not callable(definir):
                continue
            try:
                definir(uniq, uniq in ativos)
            except Exception as exc:
                logger.debug("haptica_de_audio_nao_chegou_ao_controle", err=str(exc))
        self._com_haptica_de_audio = frozenset(ativos)

    def _a_haptica_chega_ao_controle(
        self, uniq: str, chave: str, marca: str, nome: str
    ) -> bool:
        """O caminho do endpoint ``nome`` ao controle está de pé: o laço ou a ponte."""
        cabo = self._cabo
        if cabo is not None:
            rota = cabo.aparelhos().get(marca)
            if rota is not None and getattr(rota, "dono", "") == chave:
                return cabo.leva_os_motores(marca) is True
        dono = uniq if uniq in self._pontes else chave
        ponte = self._pontes.get(dono)
        if ponte is None or not self._a_ponte_leva_a_haptica(dono):
            return False
        if self._endpoint_da_ponte.get(dono) != nome:
            return False
        de_pe = getattr(ponte, "esta_de_pe", None)
        try:
            return bool(de_pe()) if callable(de_pe) else False
        except Exception:
            return False

    def _esquecer_a_espera(self, uniq: str) -> None:
        """Quem usa respondeu «Ligar aqui»: quem esperava vaga deixa de esperar."""
        from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

        alvo = norm_mac(uniq) or uniq.lower()
        self._esperando_vaga = frozenset(
            (u, m) for u, m in self._esperando_vaga if (norm_mac(u) or u.lower()) != alvo
        )
        self._acordar_a_volta()

    def _ouvir_os_assinantes_da_haptica(self) -> None:
        """O primeiro assinante de ``jogo.haptica`` (uma extensão) e o último que sai acordam a
        volta: o ouvido da placa sobe e desce com quem o lê."""
        from hefesto_dualsense4unix.core.events import EventTopic

        registrar = getattr(getattr(self._daemon, "bus", None), "ao_mudar_os_assinantes", None)
        if callable(registrar) and self._desfazer_o_aviso is None:
            self._desfazer_o_aviso = registrar(
                EventTopic.JOGO_HAPTICA, functools.partial(self._acordar_a_volta, "assinante")
            )

    def _alguem_le_a_haptica(self) -> bool:
        """Há quem leia o ouvido da placa: um assinante de ``jogo.haptica`` ou uma tela que
        perguntou o ``haptica_no_ar`` há menos de :data:`OLHAR_S`."""
        from hefesto_dualsense4unix.core.events import EventTopic, tem_assinante

        olhado = self._olhado_em
        if olhado is not None and time.monotonic() - olhado < OLHAR_S:
            return True
        return tem_assinante(getattr(self._daemon, "bus", None), EventTopic.JOGO_HAPTICA)

    def _so_com_o_jogo_no_endpoint(self, ouvir: dict[str, str]) -> dict[str, str]:
        """Os ouvidos que a volta quer: só com leitor e com fluxo no endpoint do controle.

        Na dúvida do retrato (``None``), vale o fluxo.
        """
        from hefesto_dualsense4unix.integrations.alto_falante_bt import sinks_que_tocam

        if not ouvir or not self._alguem_le_a_haptica():
            return {}
        endpoints = {u: str(getattr(self._endpoint_de(u), "nome", "") or "") for u in ouvir}
        tocando = sinks_que_tocam([n for n in endpoints.values() if n])
        if tocando is None:
            return dict(ouvir)
        return {u: p for u, p in ouvir.items() if endpoints[u] and endpoints[u] in tocando}

    def _o_sinal_mudou(self, no: str = "") -> None:
        """A troca de sinal de um nó acorda a volta, menos a da placa de um controle no cabo:
        nenhum passo da volta a lê (só o ``haptica_no_ar``, fora da volta)."""
        placas = {str(getattr(o, "placa", "") or "") for o in self._ouvidos_das_placas.values()}
        if no and no in placas:
            return
        self._acordar_a_volta("sinal")

    def _acordar_a_volta(self, _por_quem: str = "") -> None:
        """Pede a volta AGORA, sem esperar o relógio. Nunca levanta."""
        self._volta_pedida = True
        acordar = getattr(self, "_acordar", None)
        if acordar is not None:
            acordar.set()

    def _o_no_tem_sinal(self, nome: str) -> bool | None:
        """O nó tem sinal agora? ``None`` = ninguém o escuta. Nunca levanta."""
        from hefesto_dualsense4unix.integrations.alto_falante_bt import OUVIDO

        try:
            return OUVIDO.tem_sinal(nome)
        except Exception:
            logger.debug("som_ouvido_ilegivel", no=nome, exc_info=True)
            return None

    def _a_frente_toca(self, endpoint: str) -> bool:
        """A frente (canais 1-2) deste endpoint tem sinal agora? Vazio = sem endpoint."""
        if not endpoint:
            return False
        from hefesto_dualsense4unix.integrations.alto_falante_bt import no_da_frente

        return self._o_no_tem_sinal(no_da_frente(endpoint)) is True

    def _a_ponte_leva_a_haptica(self, uniq: str) -> bool:
        """O bloco da háptica vai ao fio na ponte de ``uniq``? Lido a cada quadro."""
        return self._leva_da_ponte.get(uniq) is True

    @staticmethod
    def _motivo_da_ponte_ociosa(uniq: str, endpoint: Any, endpoint_aberto: bool) -> str:
        """Por que a ponte do rádio deste controle não tem o que levar, em uma frase."""
        if endpoint is None:
            return "o controle ainda não tem endpoint de vibração"
        if not endpoint_aberto:
            return "o jogo não abriu o som nem a vibração deste controle"
        if GANHO.pct(uniq) <= 0:
            return "a vibração deste controle está em 0"
        return "o som e a vibração deste controle estão sem sinal"

    def _dizer_por_que_sem_ponte(self, uniq: str, motivo: str | None) -> None:
        """OS-QUATRO-EM-HARMONIA-01, item 3: a borda do «sem ponte», com o controle.

        Medido em 14/10/2026 (10h42 a 10h45): o Cosmic Red pelo rádio ficou a
        rodada inteira sem ponte, e o log não dizia uma palavra; o laço caía no
        ``continue`` calado. Cada mudança de motivo vai ao log uma vez, e a ponte
        que sobe limpa o motivo (``None``).
        """
        antes = self._sem_ponte_porque.get(uniq)
        if motivo == antes:
            return
        resto = {u: m for u, m in self._sem_ponte_porque.items() if u != uniq}
        self._sem_ponte_porque = MappingProxyType(
            resto if motivo is None else {**resto, uniq: motivo}
        )
        if motivo is not None:
            logger.info("som_radio_sem_ponte", uniq=uniq, motivo=motivo)

    def _descer_ponte_ociosa(self, uniq: str) -> None:
        """A ponte de quem não tem o que tocar desce. Idempotente."""
        ponte = self._pontes.pop(uniq, None)
        self._modo_da_ponte.pop(uniq, None)
        if ponte is not None:
            ponte.descer()
            logger.info("som_ponte_ociosa_descida", uniq=uniq)

    def _abrir_hidraw(self, caminho: str) -> int | None:
        """O fd de escrita daquele nó, pelo BROKER — nunca por `os.open` cru."""
        from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
            abrir_hidraw,
        )

        try:
            return abrir_hidraw(caminho, escrita=True).fd
        except Exception:
            logger.debug("som_hidraw_nao_abriu", caminho=caminho, exc_info=True)
            return None

    async def start(self, ctx: DaemonContext) -> None:
        """Sobe a thread de reconciliação. Idempotente."""
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            registrar_dizedor_da_fonte,
        )

        self._backend = getattr(ctx, "controller", None)
        if self._thread is not None and self._thread.is_alive():
            return
        self._instalar_o_numerador()
        self._store = getattr(ctx, "store", None)
        self._gerenciador = self._gerenciador_injetado or GerenciadorDeNosDeSom(
            ponte_do_radio_por_controle=self._ponte_do_radio_de,
            fonte_por_controle=self._fonte_do_controle,
            so_efeitos_por_controle=self.so_efeitos,
        )
        abrir = getattr(self._gerenciador, "abrir", None)
        if callable(abrir):
            abrir()
        self._dizedor_anterior = registrar_dizedor_da_fonte(self._fonte_do_controle)
        if self.governador is None:
            try:
                if self._governador_injetado is not None:
                    self.governador = self._governador_injetado
                else:
                    from hefesto_dualsense4unix.daemon.subsystems.governador_do_radio import (
                        GovernadorDoRadio,
                    )

                    self.governador = GovernadorDoRadio.de_producao()
                self.governador.ao_autorizar = self._esquecer_a_espera
                self.governador.iniciar()
            except Exception:
                logger.warning("governador_do_radio_nao_subiu", exc_info=True)
                self.governador = None
        self._parar.clear()
        self._acordar.clear()
        self._ouvir_os_assinantes_da_haptica()
        self._ouvinte = threading.Thread(
            target=self._ouvir_o_retrato, name="hefesto-som-fluxos", daemon=True
        )
        self._ouvinte.start()
        self._thread = threading.Thread(
            target=self._loop, name="hefesto-som-sup", daemon=True
        )
        self._thread.start()
        logger.info("som_subsystem_iniciado")

    async def stop(self) -> None:
        """Fecha a porta, derruba as pontes, e SÓ ENTÃO os nós. Idempotente.

        A porta fecha ANTES do ``join``: a volta que passar do prazo não guarda
        mais nada, e o gerenciador não ergue nó (O-NO-E-A-PONTE-DO-SOM-NAO-
        NASCEM-DEPOIS-DO-STOP-01). O prazo do ``join`` deixa de decidir se algo vaza.
        """
        with self._porta:
            self._parar.set()
        desfazer, self._desfazer_o_aviso = self._desfazer_o_aviso, None
        if desfazer is not None:
            desfazer()
        fechar = getattr(self._gerenciador, "fechar", None)
        if callable(fechar):
            with contextlib.suppress(Exception):
                fechar()
        from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

        self._acordar.set()
        RETRATO.acordar()
        thread, ouvinte = self._thread, self._ouvinte
        self._thread = self._ouvinte = None
        for fio in (thread, ouvinte):
            if fio is not None:
                with contextlib.suppress(Exception):
                    await asyncio.to_thread(fio.join, ESPERA_DA_VOLTA_S)
        pontes = list(self._pontes.items())
        if pontes:
            await asyncio.gather(
                *(asyncio.to_thread(ponte.descer) for _uniq, ponte in pontes),
                return_exceptions=True,
            )
        for uniq, _ponte in pontes:
            self._pontes.pop(uniq, None)
        tocadores = [*self._tocadores.values(), *self._estalos.values()]
        self._tocadores = MappingProxyType({})
        self._estalos = MappingProxyType({})
        self._rumble_vivo = MappingProxyType({})
        if tocadores:
            await asyncio.gather(
                *(asyncio.to_thread(t.parar) for t in tocadores), return_exceptions=True
            )
        cabo = self._cabo
        if cabo is not None:
            with contextlib.suppress(Exception):
                await asyncio.to_thread(cabo.parar)
        ouvidos = [*self._ouvidos_das_placas.values(), *self._ouvidos_do_radio.values()]
        self._ouvidos_das_placas = MappingProxyType({})
        self._ouvidos_do_radio = MappingProxyType({})
        if ouvidos:
            await asyncio.gather(
                *(asyncio.to_thread(o.descer) for o in ouvidos), return_exceptions=True
            )
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            devolver_as_placas,
            fim_do_orcamento_do_stop,
            no_orcamento_do_stop,
            registrar_dizedor_da_fonte,
        )

        fim = fim_do_orcamento_do_stop()
        try:
            await asyncio.to_thread(no_orcamento_do_stop, fim, devolver_as_placas)
        except Exception as exc:
            logger.warning("som_placas_nao_devolvidas", err=str(exc))
        governador, self.governador = self.governador, None
        if governador is not None:
            with contextlib.suppress(Exception):
                await asyncio.to_thread(governador.parar)
        gerenciador = self._gerenciador
        if gerenciador is not None:
            with contextlib.suppress(Exception):
                await asyncio.to_thread(no_orcamento_do_stop, fim, gerenciador.parar)

        self._gerenciador = None
        self._desinstalar_o_numerador()
        registrar_dizedor_da_fonte(self._dizedor_anterior)
        self._dizedor_anterior = None
        self._dizer_a_haptica_aos_controles([])
        self._backend = None
        logger.info("som_subsystem_parado")


    def _instalar_o_numerador(self) -> None:
        """Instala o numerador de assento **só se ninguém o estiver atendendo**."""
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
            registrar_numerador_de_assento,
        )

        anterior = registrar_numerador_de_assento(self.numero_do_assento)
        if anterior is not None:
            registrar_numerador_de_assento(anterior)
            self._numerador_anterior = Ellipsis
            return
        self._numerador_anterior = anterior

    def _desinstalar_o_numerador(self) -> None:
        """Devolve o numerador anterior — e só se tiver sido ELE a instalar."""
        if self._numerador_anterior is Ellipsis:
            return
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
            registrar_numerador_de_assento,
        )

        with contextlib.suppress(Exception):
            registrar_numerador_de_assento(self._numerador_anterior)
        self._numerador_anterior = Ellipsis


    def _loop(self) -> None:
        gerenciador = self._gerenciador
        if gerenciador is None:
            return
        while not self._parar.is_set():
            if self._pela_rede and self._assinatura == self._assinatura_da_volta(gerenciador):
                self._contar("som.volta.puladas")
            else:
                from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

                self._marca_da_volta = RETRATO.marca(_O_QUE_ACORDA_A_VOLTA)
                with self._passos_da_volta().isolado("som.volta"):
                    self._reconciliar(gerenciador)
                self._contar("som.volta.voltas")
                self._fim_da_volta = time.monotonic()
                self._assinatura = self._assinatura_da_volta(gerenciador)
            if self._esperar_a_mesa_do_som(gerenciador):
                return

    def _contar(self, contador: str) -> None:
        bump = getattr(self._store, "bump", None)
        if callable(bump):
            bump(contador)

    def _assinatura_da_volta(self, gerenciador: Any) -> tuple[Any, ...] | None:
        """O que a volta leu e o que deixou de pé; ``None`` (nunca igual) sem o retrato vivo."""
        from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

        if not RETRATO.vivo:
            return None
        try:
            controles = tuple(
                sorted(
                    (str(getattr(c, "uniq", "") or ""), str(getattr(c, "transporte", "") or ""),
                     str(getattr(c, "caminho", "") or ""))
                    for c in self._fonte()
                )
            )
        except Exception:
            return None
        return (
            RETRATO.marca(_O_QUE_A_VOLTA_OUVE),
            controles,
            self._as_placas_de_agora(),
            self._o_que_segue_de_pe(gerenciador),
        )

    def _o_que_segue_de_pe(self, gerenciador: Any) -> frozenset[str]:
        """As pontes, os ouvidos e as caixas que a volta deixou de pé e seguem vivos."""
        grupos: dict[str, Mapping[str, Any]] = {
            "ponte": dict(self._pontes),
            "placa": self._ouvidos_das_placas,
            "radio": self._ouvidos_do_radio,
            "no": dict(getattr(gerenciador, "nos", {}) or {}),
        }
        return frozenset(
            f"{grupo}:{chave}"
            for grupo, coisas in grupos.items()
            for chave, coisa in list(coisas.items())
            if _de_pe(coisa)
        )

    def _proximo_prazo(self, gerenciador: Any) -> float | None:
        """O instante mais perto que alguém da volta declarou (recusa, recuo, confirmação)."""
        from hefesto_dualsense4unix.daemon.subsystems.rumble import TETO_DO_RUMBLE_FIXADO_S
        from hefesto_dualsense4unix.integrations import dualsense_bt_audio

        recusadas = list(getattr(self, "_ponte_recusada", {}).values())
        prazos = [t + RECUSA_DA_PONTE_S for t in recusadas]
        recuos = list(getattr(self, "_ouvido_sem_fonte", {}).values())
        prazos += [q + RECUO_DO_OUVIDO_SEM_FONTE_S for _u, q in recuos]
        prazos += [t + TETO_DO_RUMBLE_FIXADO_S for t in list(self._teste_da_haptica.values())]
        if self._a_confirmar:
            prazos.append(self._fim_da_volta + CONFIRMA_A_SAIDA_S)
        olhado = self._olhado_em
        if self._ouvidos_das_placas and olhado is not None:
            prazos.append(olhado + OLHAR_S)
        try:
            falta = float(dualsense_bt_audio.PACTL.falta_s())
            declarar = getattr(gerenciador, "prazo", None)
            declarado = declarar() if callable(declarar) else None
        except Exception:
            logger.debug("som_prazo_ilegivel", exc_info=True)
            falta, declarado = 0.0, None
        if falta > 0:
            prazos.append(time.monotonic() + falta)
        if declarado is not None:
            prazos.append(float(declarado))
        futuros = [p for p in prazos if p > self._fim_da_volta]
        return min(futuros) if futuros else None

    def _ouvir_o_retrato(self) -> None:
        """O ouvinte: o retrato do som mudou nas saídas ou nos fluxos, e o laço acorda."""
        from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

        marca = RETRATO.marca(_O_QUE_A_VOLTA_OUVE)
        while not self._parar.is_set():
            nova = RETRATO.esperar(marca, RECONCILIA_S, _O_QUE_A_VOLTA_OUVE)
            if nova != marca:
                marca = nova
                self._acordar.set()

    def _esperar_a_mesa_do_som(self, gerenciador: Any) -> bool:
        """Espera o evento que muda o som, ou o menor prazo declarado. True = parar.

        Quem muda o som acorda a volta: o pedido (controle, fonte, tela, sinal), as saídas e a
        saída padrão no retrato, o fluxo de um nó do rádio, a placa que nasce. O
        :data:`RECONCILIA_S` é só a rede para evento perdido; a volta acordada pela rede sem nada
        mudado (:meth:`_assinatura_da_volta`) é pulada.
        """
        from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

        self._pela_rede = False
        rede = time.monotonic() + RECONCILIA_S
        acordar = self._acordar
        while True:
            prazo = self._proximo_prazo(gerenciador)
            limite = rede if prazo is None else min(rede, prazo)
            falta = limite - time.monotonic()
            if falta <= 0:
                self._pela_rede = limite == rede
                return False
            avisado = acordar.wait(falta)
            if self._parar.is_set() or gerenciador.dormir(0.0):
                return True
            if not avisado:
                continue
            acordar.clear()
            if self._volta_pedida:
                self._volta_pedida = False
                return False
            marca = self._marca_da_volta
            if marca is not None and RETRATO.marca(_O_QUE_ACORDA_A_VOLTA) != marca:
                return False
            if self._a_mesa_do_som_mudou() or self._as_placas_mudaram():
                return False

    def _o_que_a_mesa_do_som_diz(self) -> frozenset[str] | None:
        """Quais nós dos controles do rádio têm fluxo agora. ``None`` = não sei."""
        from hefesto_dualsense4unix.integrations.alto_falante_bt import (
            nome_do_sink,
            sinks_que_tocam,
        )

        nomes = [str(getattr(ep, "nome", "") or "") for ep in self._endpoints.values()]
        nomes += [nome_do_sink(u) for u in self._no_radio]
        nomes = [n for n in nomes if n]
        if not nomes:
            return frozenset()
        try:
            tocando = sinks_que_tocam(nomes)
        except Exception as exc:
            logger.debug("som_mesa_ilegivel_no_retrato", err=str(exc))
            return None
        return None if tocando is None else frozenset(tocando)

    @staticmethod
    def _as_placas_de_agora() -> frozenset[str] | None:
        """As placas de saída de DualSense que o retrato vê. ``None`` = não sei."""
        from hefesto_dualsense4unix.integrations import retrato_do_som
        from hefesto_dualsense4unix.integrations.fontes_de_captura import sinks_dualsense

        saida = retrato_do_som.responder(["pactl", "list", "sinks", "short"])
        return frozenset(sinks_dualsense(saida)) if isinstance(saida, str) else None

    def _as_placas_mudaram(self) -> bool:
        """A placa de um controle nasceu ou sumiu desde que a volta começou?

        A placa nasce depois do `controller_connected`, no tempo do servidor de som: sem este aviso
        o nó do controle só subia na volta seguinte do relógio.
        """
        agora = self._as_placas_de_agora()
        if agora is None or agora == self._placas_vistas:
            return False
        logger.debug("som_volta_acordada_pela_placa", agora=len(agora))
        return True

    def _a_mesa_do_som_mudou(self) -> bool:
        """Algum nó dos controles do rádio abriu ou fechou fluxo desde que a volta começou?"""
        agora = self._o_que_a_mesa_do_som_diz()
        if agora is None:
            return False
        if agora == self._o_que_a_volta_viu:
            return False
        logger.debug(
            "som_volta_acordada_pelo_fluxo",
            antes=len(self._o_que_a_volta_viu or ()),
            agora=len(agora),
        )
        return True

    def _passos_da_volta(self) -> Any:
        """O isolador de passo do laço do daemon, sobre o store dele: um dono só."""
        if self._passos is None:
            from hefesto_dualsense4unix.daemon.lifecycle import _PassosDoLaco
            from hefesto_dualsense4unix.daemon.state_store import StateStore

            self._passos = _PassosDoLaco(self._store if self._store is not None else StateStore())
        return self._passos

    def _marcar_os_do_radio(self, alvos: Any) -> None:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import e_radio

        self._no_radio = frozenset(
            str(getattr(c, "uniq", "") or "")
            for c in alvos
            if e_radio(str(getattr(c, "transporte", "") or ""))
        )

    def _anotar_o_que_a_volta_viu(self, _alvos: Any) -> None:
        self._o_que_a_volta_viu = self._o_que_a_mesa_do_som_diz()

    def _anotar_as_placas(self, _alvos: Any) -> None:
        self._placas_vistas = self._as_placas_de_agora()

    def _anotar_o_pc_inteiro(self, alvos: Any) -> None:
        self._pc_inteiro_no_controle = self._quem_pediu_o_pc_inteiro(alvos)

    def _rota_de_saida(self) -> Any:
        if self._rota_de_saida_injetada is not None:
            return self._rota_de_saida_injetada
        from hefesto_dualsense4unix.app.audio_saida import RotaDeSaida

        return RotaDeSaida()

    def _cuidar_da_saida_padrao(self, gerenciador: Any, alvos: list[Any]) -> None:
        """O som do PC não fica num nó sem destino, e volta ao nó quando o controle volta.

        O nó de um controle que saiu, ou o do rádio que toca sem ponte (visto assim em duas voltas
        seguidas), não leva som a lugar nenhum: se a saída padrão é ele, devolve-a à saída de
        antes. O nó do rádio em silêncio não perde nada: a ponte só sobe quando ele toca. A saída
        que se devolveu, se ninguém a mudou, volta ao nó quando o controle volta à lista, ou
        quando a ponte dele sobe.
        """
        from hefesto_dualsense4unix.integrations.alto_falante_bt import nome_do_sink

        na_lista = {str(getattr(c, "uniq", "") or "") for c in alvos}
        sem_rota = {u for u in gerenciador.nos if u not in na_lista} | {
            u for u in self._no_radio
            if u in na_lista and u in self._nos_que_tocam
            and not any(_mesmo_controle(u, p) for p in self._pontes)
        }
        confirmados = sem_rota & self._sem_rota_antes
        self._a_confirmar = frozenset(sem_rota - self._sem_rota_antes)
        self._sem_rota_antes = frozenset(sem_rota)
        if not confirmados and not self._saida_devolvida:
            return
        rota = self._rota_de_saida()
        for uniq in sorted(confirmados - set(self._saida_devolvida)):
            devolvida = rota.devolver_a_saida_de_um_no(nome_do_sink(uniq))
            if devolvida:
                self._saida_devolvida[uniq] = (devolvida, uniq not in na_lista)
                logger.info("som_saida_devolvida", saida=devolvida)
        for uniq, (devolvida, saiu) in list(self._saida_devolvida.items()):
            if uniq not in na_lista:
                self._saida_devolvida[uniq] = (devolvida, True)
                continue
            com_ponte = any(_mesmo_controle(uniq, p) for p in self._pontes)
            if uniq in sem_rota or not (saiu or com_ponte):
                continue
            del self._saida_devolvida[uniq]
            if rota.repor_no_controle(nome_do_sink(uniq), devolvida):
                logger.info("som_saida_reposta_no_controle")

    def _reconciliar(self, gerenciador: Any) -> None:
        """Uma varredura: quem está na lista ganha nó e rota, quem saiu perde só a rota.

        Cada passo tem o seu isolamento: o que falha não cala os seguintes, e vai ao diário.
        """
        passos = self._passos_da_volta()
        alvos = None
        with passos.isolado("som.alvos"):
            alvos = self.alvos(list(self._fonte()))
        if alvos is None:
            return
        for nome, passo in (
            ("no_radio", self._marcar_os_do_radio),
            ("mesa_do_som", self._anotar_o_que_a_volta_viu),
            ("placas", self._anotar_as_placas),
            ("pc_inteiro", self._anotar_o_pc_inteiro),
            ("pontes", self._casar_as_pontes),
            ("nos", gerenciador.reconciliar),
            ("saida_padrao", functools.partial(self._cuidar_da_saida_padrao, gerenciador)),
        ):
            with passos.isolado(f"som.{nome}"):
                passo(alvos)


__all__ = [
    "RECONCILIA_S",
    "AltoFalanteSubsystem",
    "ControleNaLista",
    "GerenciadorDeNosDeSom",
    "controles_na_lista",
]
