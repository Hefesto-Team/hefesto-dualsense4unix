"""O motor do alto-falante virtual — o encoder, o sink, os arranjos e a ponte.

SOM-QUE-SAI-01, rota corrigida em 06/09/2026. Espelho de saída do
:mod:`integrations.dualsense_bt_audio`, que é a metade de ENTRADA e **não é
tocada por este módulo** — ele importa dela, nunca a edita.

O SOM SAI PELO RÁDIO DESDE 10/09/2026, E A LIÇÃO FICA
------------------------------------------------------
Pelo ``0x35`` de 334 B, com UM quadro Opus por report (:data:`ARRANJO_035`,
que é o :data:`ARRANJO_PADRAO`): 70 s contínuos pelo alto-falante, com a
orelha dela, e o som CALA com o CRC invertido. Quem escreve no controle é a
:class:`PonteDeSomPorRadio`, uma por controle no rádio, e quem a sobe é o
subsystem (``daemon/subsystems/alto_falante._casar_as_pontes``).

A lição que o mapa guarda tem nome (``audio.saida_dedicada@dualsense``):
a FALÁCIA DO CANAL QUE RESPONDE — concluir que, porque um canal responde, ele
FAZ o que se esperava dele. Ela segurou o som em ``não`` até a orelha dela
ouvir o CONTEÚDO, em 10/09, e segura o degrau do produto em ``MONTOU`` até a
bancada ouvir o caminho inteiro: o nó, a ponte e o controle. Quem conta o som
pelo rádio conta pelo degrau e pela data, que estão no :data:`ARRANJO_035`.

O QUE FALTAVA, E ERA NOMEADO PELO PRÓPRIO MAPA
-----------------------------------------------
``audio.alto_falante@dualsense``.radio_codigo_ref listava três dívidas com
endereço, e as três estão pagas neste arquivo:

1. **o ENCODER** — ``dualsense_bt_audio.py`` prototipa só o decodificador;
   ``opus_encoder_create`` e ``opus_encode`` não apareciam em linha nenhuma
   de ``src/``. Ver :class:`CodificadorOpus`;
2. **o SINK** — a ponte de entrada publica uma SOURCE de captura
   (``module-pipe-source``) e não existia caminho de SAÍDA nenhum. Ver
   :class:`SinkVirtualPipeWire`;
3. **o ARRANJO** — as duas fontes publicadas descrevem o ``0x39`` e DIVERGEM
   (:data:`ARRANJOS`); o que tocou foi um terceiro, :data:`ARRANJO_035`. O
   parágrafo abaixo diz os três.

OS DOIS ARRANJOS DE FORA, E O QUE TOCOU
---------------------------------------
As duas fontes descrevem o MESMO report — id ``0x39``, 547 bytes, CRC nos
quatro últimos — e discordam sobre onde, dentro dele, mora o áudio:

===================  ==========================  ==========================
                     (A) DS5Dongle               (B) Senshi
===================  ==========================  ==========================
AudioControl         tag em [2], ``len`` 6       tag em [2], ``len`` 7
háptico              [10..139] (dois de 64 B)    [413..542], no FIM
áudio                [140..541] (dois de 200 B)  [11..412] (400 B)
CRC-32               [543..546]                  [543..546]
===================  ==========================  ==========================

**O Senshi não é testemunha independente:** ele cita o DS5Dongle
(``DualSenseBtReportBuilder.kt:76``) — leu a mesma fonte e chegou a outro
arranjo. **E NENHUM DOS DOIS TOCOU:** o ensaio de 10/09, com a orelha dela,
achou o ``0x35`` de 334 B com um quadro só. Os dois ficam montáveis pelo mesmo
PCM, para ensaio (`scripts/ensaios/o_som_que_sai.py` os monta lado a lado); o
produto não os usa.

AS TRÊS RESSALVAS QUE VIAJAM COM O ACHADO
------------------------------------------
Do mapa, ``audio.alto_falante@dualsense``.radio_ressalva, e nenhuma é enfeite:

(a) **o alto-falante interno é MONO**, medido em 16/08/2026 no ensaio
    ``sfx-tres-saidas-quatro-canais``: canal 0 → fone L, canal 1 → fone R ou
    alto-falante interno sem fone, canais 2 e 3 → nada. O encoder do
    DS5Dongle é ESTÉREO (``opus_encoder_create(48000, 2, …)``), e o estéreo
    casa com a rota de FONE (tag ``0x16``), não com o alto-falante interno
    (tag ``0x13``). Por isso :data:`CANAIS_DO_ENCODER` é 2 **e a tag é
    argumento**: os 200 bytes por quadro são o que o formato exige, e a ponte
    manda a tag do alto-falante (``BLOCO_SPEAKER``, a do report que tocou);
(b) **o byte [2] tem três leituras** — o DS5Dongle o lê como tag TLV
    ``0x11|0x80`` (= 0x91), e ``plataforma.escada_de_output@dualsense`` mediu
    o ``common`` de 47 B obedecendo em [3..49] com ``report[2] = 0x10``, SEM
    o bit 7. No ``0x35`` a disputa ficou respondida em 10/09: o ``[2]`` é a
    tag ``0x91``. Fora dele ela continua aberta, e o ``common`` fica fora;
(c) **o DS5Dongle é um DONGLE** — fala L2CAP direto e nunca toca
    ``/dev/hidraw``. Ele prova "report HID de saída", não "hidraw".

O QUE ESTE MÓDULO **NÃO** FAZ, E TEM DONO
------------------------------------------
* **não decide quando escrever.** O caminho dele até o aparelho é UM, a
  :class:`PonteDeSomPorRadio`, e quem a sobe é o subsystem; o resto monta;
* **não mexe em rota, volume nem pré-amplificador** — isso é de
  ``core/backend_pydualsense.py`` e de ``app/audio_saida.py``, e o segundo
  está em ``nao_toca:`` desta sprint. O nó virtual é **por onde o áudio
  entra**; o que o firmware faz com ele depois tem dono, e não é este;
* **não escolhe o degrau para regime.** A decisão dela
  (``D-0609-O-NO-DE-SOM-VIVE-COM-O-CONTROLE``) deixava ``0x32`` contra
  ``0x39`` para *depois do D5*, e a orelha dela achou o terceiro em 10/09: o
  ``0x35`` é o :data:`ARRANJO_PADRAO`. A escolha do degrau pelo tamanho do
  payload desceu para o ensaio que a usava (``scripts/ensaios/o_som_que_sai.py``,
  O-ALTO-FALANTE-TEM-UM-CAMINHO-SO-01, 28/09/2026): o produto escreve um degrau
  só, e o do arranjo.
"""

from __future__ import annotations

import contextlib
import ctypes
import errno as _errno
import json
import os
import shutil
import subprocess
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from hefesto_dualsense4unix.core import ds_output_report as rep
from hefesto_dualsense4unix.core.ds_output_report import (
    BT_CRC_SEED,
    BT_TAG,
    COMMON_LEN,
    bt_crc32,
)
from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
    BLOCO_AUDIO_CONTROL,
    BLOCO_DUPLO,
    BLOCO_HAPTICS,
    BLOCO_PRESENTE,
    BLOCO_SPEAKER,
    MIC_TAXA_HZ,
    OpusIndisponivelError,
)
from hefesto_dualsense4unix.integrations.fontes_de_captura import so_hex
from hefesto_dualsense4unix.integrations.storm_doctor import gesto_de_instalar
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# A escada de output por rádio — uma TABELA, e nunca aritmética
# ---------------------------------------------------------------------------

#: Tamanho TOTAL do report (com o byte de id em [0]) de cada degrau da escada
#: de output por Bluetooth.
#:
#: LIDO DO DESCRITOR do aparelho dela em 11/08/2026, e com testemunha externa
#: desde 31/08: a suíte de regressão do kernel (bentiss/hid-tools,
#: ``hidtools/device/sony_gamepad.py:1733-1770``) declara os mesmos nove
#: números. Ver ``audio.alto_falante@dualsense``.radio_evidencia.
#:
#: **A ESCADA NÃO É UNIFORME, e é aqui que a aritmética mata.** São oito
#: passos de +64 e **um último de +21**. Quem escrever
#: ``78 + 64 * (id - 0x31)`` — que é a fórmula que a palavra "escada" convida
#: a escrever — obtém **590 bytes para o 0x39, contra os 547 declarados**.
#: O report sai 43 bytes maior, o CRC-32 cai fora do lugar, e o firmware
#: descarta CALADO: sem erro, sem log, sem retorno. *"Não faz nada e não
#: reclama"* é o sintoma mais caro de depurar desta casa, e ele é
#: indistinguível de *"o protocolo está errado"*.
TAMANHO_DO_DEGRAU: dict[int, int] = {
    0x31: 78,
    0x32: 142,
    0x33: 206,
    0x34: 270,
    0x35: 334,
    0x36: 398,
    0x37: 462,
    0x38: 526,
    0x39: 547,
}

#: O ``0x31`` é do KERNEL — ele é o único degrau que declara Output E Input
#: (``0x91,0x02`` seguido de ``0x81,0x02``), e é por ele que o
#: ``hid-playstation`` fala. A disciplina do nibble de sequência da metade de
#: entrada é estrutural pela mesma razão: nós usamos OUTRO id. E a saída
#: escreve MUITO mais que a entrada, então a razão vale ainda mais aqui.
DEGRAU_DO_KERNEL = 0x31

#: Os três bytes de envelope: [0] id, [1] seq<<4, [2] seletor de bloco.
ENVELOPE_BYTES = 3

#: O CRC-32 mora nos QUATRO ÚLTIMOS bytes do report, seja ele de 78 ou de 547.
CRC_BYTES = 4

#: Onde o ``common`` de 47 bytes mora quando ele está presente: [3..49].
#: MEDIDO em 15/08/2026 (``plataforma.escada_de_output@dualsense``): o mesmo
#: ``common`` mandado por 0x31, 0x32 e 0x39 acendeu a cor pedida na lightbar,
#: com o olho dela, por rádio. É a única parte do corpo do degrau que esta
#: casa mediu.
OFFSET_DO_COMMON = 3

#: Onde o áudio começa quando o ``common`` de 47 B é PRESERVADO: logo depois
#: dele. Derivado, nunca digitado — ver :func:`montar_com_o_common_preservado`.
OFFSET_APOS_O_COMMON = OFFSET_DO_COMMON + COMMON_LEN


def orcamento_do_degrau(degrau: int) -> int:
    """Quantos bytes de payload cabem NESTE degrau depois do ``common``.

    Total menos os 3 de envelope, os 47 do ``common`` e os 4 do CRC. Dá 24 no
    ``0x31``, 88 no ``0x32`` e **493** no ``0x39``.

    Levanta ``KeyError`` para degrau que não existe — de propósito. Um degrau
    inventado devolvendo um número plausível é como se monta um report que o
    firmware descarta em silêncio.
    """
    return TAMANHO_DO_DEGRAU[degrau] - ENVELOPE_BYTES - COMMON_LEN - CRC_BYTES


#: O orçamento de cada degrau, derivado da tabela — nunca digitado à mão.
ORCAMENTO_DO_DEGRAU: dict[int, int] = {
    degrau: orcamento_do_degrau(degrau) for degrau in TAMANHO_DO_DEGRAU
}


# ---------------------------------------------------------------------------
# O codificador Opus — o mesmo .so, o mesmo ctypes, zero pacote novo
# ---------------------------------------------------------------------------

#: MEDIDO nesta árvore em 06/09/2026: a ``libopus 1.4`` do sistema exporta
#: ``opus_encoder_create``, ``opus_encode``, ``opus_encoder_ctl`` e
#: ``opus_encoder_destroy``. O codificador é o MESMO ``.so`` que o
#: decodificador da metade de entrada já usa — nenhuma dependência nova.
_SONAMES_OPUS = ("libopus.so.0", "libopus.so")

#: ``opus_defines.h``. ``AUDIO`` (e não ``VOIP``) porque o que passa por aqui
#: é som de jogo, não voz — o encoder da entrada é problema do firmware, este
#: é nosso.
OPUS_APPLICATION_AUDIO = 2049
OPUS_SET_BITRATE_REQUEST = 4002
OPUS_SET_VBR_REQUEST = 4006
OPUS_OK = 0

#: 48 kHz, o mesmo da metade de entrada (``MIC_TAXA_HZ``) e o que a referência
#: canônica descreve da porta dedicada do PS5.
TAXA_DO_ENCODER = MIC_TAXA_HZ

#: DOIS canais, e não é detalhe. A rota do firmware é POR CANAL:
#: ``OUTPUT_PATH_SEL`` tem o valor 2 = *"L → fone, R → alto-falante"*, o caso
#: que ela descreveu (som do jogo no fone, efeito no alto-falante), e a rota 2
#: obedeceu em 15/08/2026 (ensaio ``sfx-rota2-sem-fone``, com a orelha dela).
#: **Com um nó mono esse caso é inexprimível.** Ver a ressalva (a) do
#: cabeçalho: o alto-falante INTERNO é mono e come o canal R; quem é estéreo é
#: a rota de fone.
CANAIS_DO_ENCODER = 2

#: Quadro de 10 ms, igual ao da entrada: 480 amostras a 48 kHz.
AMOSTRAS_POR_QUADRO = 480

#: PCM de um quadro: 480 x 2 canais x 2 bytes = 1920 bytes.
BYTES_DE_PCM_POR_QUADRO = AMOSTRAS_POR_QUADRO * CANAIS_DO_ENCODER * 2

#: **160 kbps em CBR, e o número não é gosto: ele é o que fecha a conta.**
#: 160000 bits/s x 10 ms / 8 = **exatamente 200 bytes**, que é o ``len`` que
#: as DUAS fontes declaram para o bloco de áudio do ``0x39``. É a mesma
#: configuração lida no DS5Dongle (``src/audio.cpp:473-481``: estéreo, quadro
#: de 10 ms, CBR 160 kbps). Trocar por VBR faria o quadro variar de tamanho e
#: o bloco de 200 bytes deixaria de fechar — o formato é de tamanho fixo.
BITRATE_DO_ENCODER = 160000

#: O tamanho do quadro Opus que os dois arranjos exigem.
BYTES_POR_QUADRO_OPUS = 200

_LIB_OPUS_ENC: ctypes.CDLL | None = None
_LOCK_OPUS_ENC = threading.Lock()


def _carregar_libopus_encoder() -> ctypes.CDLL:
    """Carrega e prototipa os símbolos de ENCODER da libopus, uma vez.

    **Handle próprio, e de propósito.** ``dualsense_bt_audio._carregar_libopus``
    prototipa só o decodificador, e aquele módulo está fora da posse desta
    sprint. Um ``ctypes.CDLL`` novo é outro objeto Python sobre a MESMA ``.so``
    já mapeada pelo processo: os ``argtypes`` moram no objeto, então nenhum
    dos dois escreve por cima do outro. É o mesmo cuidado que o lock daquele
    módulo documenta, do outro lado.
    """
    global _LIB_OPUS_ENC
    if _LIB_OPUS_ENC is not None:
        return _LIB_OPUS_ENC
    with _LOCK_OPUS_ENC:
        if _LIB_OPUS_ENC is not None:
            return _LIB_OPUS_ENC
        lib: ctypes.CDLL | None = None
        for soname in _SONAMES_OPUS:
            try:
                lib = ctypes.CDLL(soname)
                break
            except OSError:
                continue
        if lib is None:
            raise OpusIndisponivelError(
                f"libopus não encontrada ({gesto_de_instalar('opus')})"
            )
        lib.opus_encoder_create.restype = ctypes.c_void_p
        lib.opus_encoder_create.argtypes = [
            ctypes.c_int32,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_int),
        ]
        lib.opus_encoder_destroy.restype = None
        lib.opus_encoder_destroy.argtypes = [ctypes.c_void_p]
        lib.opus_encode.restype = ctypes.c_int32
        lib.opus_encode.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_int16),
            ctypes.c_int,
            ctypes.c_char_p,
            ctypes.c_int32,
        ]
        # `opus_encoder_ctl` é VARIÁDICA: prototipar `argtypes` aqui obrigaria
        # uma assinatura por request, então só o retorno é fixado.
        #
        # A FRASE QUE ESTAVA AQUI ERA FALSA, E ELA MATAVA O DAEMON — medido em
        # 10/09/2026. Ela dizia *"ctypes já passa int como int no ABI desta
        # plataforma"*. **Sem `argtypes`, ctypes passa um `int` do Python como
        # C `int` de 32 BITS** — e `opus_encoder_create` devolve um `c_void_p`,
        # que chega ao Python como um `int` de 64.
        #
        # Na thread PRINCIPAL isso passa por sorte: o heap do `brk` fica abaixo
        # de 4 GB e a truncagem não perde byte nenhum. **Numa thread de
        # trabalho, não**: o glibc aloca numa arena própria, acima de 4 GB.
        # Medido nesta máquina::
        #
        #     thread principal  0x00001ac2da40 -> 0x1ac2da40   (cabe)
        #     thread de trabalho 0x706a50000ba0 -> 0x50000ba0   (PERDE)
        #
        # O ponteiro morto chega em C e o processo INTEIRO cai com
        # `Segmentation fault`. Ninguém tinha visto porque, até 10/09, todo
        # `CodificadorOpus` desta casa nascia na thread principal — a
        # `PonteDeSomPorRadio` é a primeira a construí-lo dentro de uma thread.
        #
        # A cura é envelopar o ponteiro em `ctypes.c_void_p` em TODA chamada
        # variádica; ver `CodificadorOpus._ctl`. Régua:
        # `tests/unit/test_o_ponteiro_do_opus_atravessa_a_thread.py`.
        lib.opus_encoder_ctl.restype = ctypes.c_int
        _LIB_OPUS_ENC = lib
        return lib


class CodificadorOpus:
    """PCM ``s16le`` de 10 ms → um quadro Opus de tamanho FIXO.

    Levanta :class:`OpusIndisponivelError` na construção quando a ``libopus``
    não está no sistema (o mesmo contrato do decodificador da entrada): quem
    chama trata isso como *"o nó não sobe"*, nunca como exceção a propagar
    para a interface.

    **O tamanho fixo é o contrato, e é ele que faz o bloco de 200 bytes
    fechar.** Ver :data:`BITRATE_DO_ENCODER`.
    """

    def __init__(
        self,
        *,
        taxa_hz: int = TAXA_DO_ENCODER,
        canais: int = CANAIS_DO_ENCODER,
        bitrate_bps: int = BITRATE_DO_ENCODER,
        amostras_por_quadro: int = AMOSTRAS_POR_QUADRO,
    ) -> None:
        self._lib = _carregar_libopus_encoder()
        erro = ctypes.c_int(0)
        ponteiro = self._lib.opus_encoder_create(
            taxa_hz, canais, OPUS_APPLICATION_AUDIO, ctypes.byref(erro)
        )
        if not ponteiro or erro.value != OPUS_OK:
            raise OpusIndisponivelError(f"opus_encoder_create falhou: {erro.value}")
        self._enc: int | None = ponteiro
        self.canais = canais
        self.taxa_hz = taxa_hz
        self.amostras_por_quadro = amostras_por_quadro
        self.bitrate_bps = bitrate_bps
        # CBR: `OPUS_SET_VBR(0)` ANTES do bitrate. Com VBR ligado o quadro
        # varia de tamanho e o bloco de 200 bytes deixa de fechar.
        self._ctl(OPUS_SET_VBR_REQUEST, 0)
        self._ctl(OPUS_SET_BITRATE_REQUEST, bitrate_bps)
        self._saida = ctypes.create_string_buffer(4000)

    def _ctl(self, request: int, valor: int) -> int:
        """`opus_encoder_ctl` com o ponteiro ENVELOPADO — dono único da chamada.

        **O envelope é a cura, não estilo.** `opus_encoder_ctl` é variádica e
        não tem `argtypes`; sem `ctypes.c_void_p` em volta, o ponteiro do
        encoder vai como C `int` de 32 bits e perde os bytes altos quando o
        glibc aloca acima de 4 GB — que é o que acontece em toda thread de
        trabalho. O processo cai com `Segmentation fault`.

        Ter UM lugar que faz esta chamada é o que impede a próxima pessoa de
        acrescentar um `ctl` cru e reintroduzir a falha em silêncio.
        """
        return int(
            self._lib.opus_encoder_ctl(
                ctypes.c_void_p(self._enc), int(request), ctypes.c_int32(int(valor))
            )
        )

    @property
    def bytes_de_pcm_por_quadro(self) -> int:
        """Quantos bytes de PCM ``s16le`` um quadro consome."""
        return self.amostras_por_quadro * self.canais * 2

    def codificar(self, pcm: bytes) -> bytes | None:
        """Um quadro de PCM → um quadro Opus. None quando a libopus recusa.

        Recusa também PCM de tamanho errado, e isso é a cura de um modo de
        falha real: ``opus_encode`` recebe o número de AMOSTRAS, não de bytes,
        e passar um buffer curto com a contagem certa faria a libopus ler
        memória fora do buffer. O tamanho é conferido aqui, uma vez, em vez de
        confiar em quem chama.
        """
        if self._enc is None:
            return None
        if len(pcm) != self.bytes_de_pcm_por_quadro:
            return None
        buffer_pcm = (ctypes.c_int16 * (self.amostras_por_quadro * self.canais))()
        ctypes.memmove(buffer_pcm, pcm, len(pcm))
        n = self._lib.opus_encode(
            self._enc,
            buffer_pcm,
            self.amostras_por_quadro,
            self._saida,
            len(self._saida),
        )
        if n <= 0:
            return None
        return bytes(self._saida.raw[:n])

    def close(self) -> None:
        """Libera o codificador. Idempotente."""
        if self._enc is not None:
            with contextlib.suppress(Exception):
                self._lib.opus_encoder_destroy(self._enc)
            self._enc = None

    def __enter__(self) -> CodificadorOpus:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


# ---------------------------------------------------------------------------
# Os DOIS arranjos do corpo do 0x39 — registrados, não escolhidos
# ---------------------------------------------------------------------------

#: Tag TLV do bloco de FONE. O bloco de alto-falante interno (``0x13``) já
#: tinha nome em ``dualsense_bt_audio.BLOCO_SPEAKER``, declarado desde 25/07 e
#: **sem um único caminho de escrita** — este módulo é o primeiro. O do fone
#: nasce aqui porque a ressalva (a) o exige: o encoder estéreo casa com esta
#: tag, não com a do alto-falante interno.
BLOCO_FONE = 0x16


def tag_tlv(tag: int, *, duplo: bool = False) -> int:
    """O byte de tag da cadeia TLV: ``tag | presente [| duplo]``.

    ``BLOCO_PRESENTE`` (bit 7) e ``BLOCO_DUPLO`` (bit 6) vêm da metade de
    ENTRADA — dono único, nunca redigitados. Confere com o que o mapa registra
    do Senshi: o bloco háptico dele é ``0xD2|0x40``, e ``0x12 | 0x80 | 0x40``
    é exatamente ``0xD2``.
    """
    valor = tag | BLOCO_PRESENTE
    if duplo:
        valor |= BLOCO_DUPLO
    return valor


@dataclass(frozen=True)
class Arranjo:
    """Um dos dois candidatos ao corpo do ``0x39``, com a procedência colada.

    Os offsets são LEITURA DE FONTE EXTERNA, não medição desta bancada — é o
    que ``de_onde_sei`` diz, e ele viaja com o objeto para que nenhum relatório
    possa citar um destes números sem citar de onde ele veio.
    """

    nome: str
    fonte: str
    degrau: int
    #: [n] da tag do bloco AudioControl e o ``len`` que a fonte declara.
    pos_tag_controle: int
    len_controle: int
    #: [n] da tag do bloco de áudio, o ``len`` de cada quadro e onde eles vão.
    pos_tag_audio: int
    len_audio: int
    pos_audio: int
    quadros_de_audio: int
    #: [n] da tag do bloco háptico e onde os dois sub-blocos de 64 B vão.
    pos_tag_haptico: int
    len_haptico: int
    pos_haptico: int
    de_onde_sei: str = "leitura de fonte externa — NÃO medido nesta bancada"
    #: A cadência de ENVIO **medida**, em segundos. `None` = ninguém mediu, e o
    #: chamador cai no nominal (:attr:`quadros_de_audio` x 10 ms). Ela existe
    #: porque o nominal ESTAVA ERRADO: o `0x35` carrega um quadro de 10 ms mas
    #: o aparelho o consome a cada **10,667 ms** (512/48000), e alimentá-lo a
    #: 10 ms daria 100 quadros/s num aparelho que come 93,75.
    intervalo_de_envio_s: float | None = None
    #: O valor do bloco de controle deste arranjo leva um CONTADOR DE QUADROS
    #: que o chamador tem de avançar (o `[10]` do `0x35`). Quando `True`,
    #: :class:`BombaDeSomPeloRadio` monta o bloco a cada report em vez de
    #: mandar o mesmo `controle` fixo — sem isso o contador ficaria em zero e o
    #: firmware perderia a conta dos quadros.
    controle_conta_quadros: bool = False
    #: O bloco háptico vai com a tag DUPLA (dois sub-blocos de
    #: :attr:`len_haptico`) ou com a simples (um bloco de :attr:`len_haptico`)?
    #: As duas fontes externas descrevem o dobro; **o que VIBROU nesta bancada
    #: em 18/09/2026 foi o simples** — tag ``0x92``, ``len`` 64, 64 bytes. Quem
    #: mede ganha o default do seu arranjo, não do campo.
    haptico_duplo: bool = True
    #: Este corpo PRESERVA o ``common`` em [3..49] e o ``[2] = 0x10``, em vez de
    #: pôr a tag do AudioControl no byte [2]. Ver
    #: :func:`montar_com_o_common_preservado` — e note que ele não é leitura de
    #: fonte externa nenhuma: é o envelope que ESTA bancada mediu.
    common_preservado: bool = False

    @property
    def bytes_de_audio(self) -> int:
        """Quantos bytes de Opus o arranjo carrega no total."""
        return self.len_audio * self.quadros_de_audio

    @property
    def tamanho(self) -> int:
        return TAMANHO_DO_DEGRAU[self.degrau]

    def montar(
        self,
        quadros: Sequence[bytes],
        *,
        seq: int = 0,
        tag_audio: int = BLOCO_SPEAKER,
        controle: bytes = b"",
        haptico: bytes = b"",
        common: bytes | None = None,
    ) -> bytes:
        """O report inteiro, com o CRC-32 já no lugar. Levanta em vez de mentir.

        ``quadros`` são os quadros Opus, um por sub-bloco. Cada um é copiado
        para a sua janela e o resto dela fica em zero — um quadro CBR fecha
        exatos :data:`BYTES_POR_QUADRO_OPUS` bytes, e um menor é aceito com o
        resto zerado para que o ensaio possa montar report com PCM curto sem
        precisar de outro caminho de código.

        **O CRC é o do PRODUTO** (``bt_crc32``, semente ``0xA2``), nunca uma
        tabela montada à mão. E ele bate com a fonte: o DS5Dongle semeia o
        CRC dele com ``0xEADA2D49``, que é ``zlib.crc32(b"\\xa2")`` —
        conferido nesta árvore em 06/09/2026.
        """
        if len(quadros) != self.quadros_de_audio:
            raise ValueError(
                f"{self.nome} quer {self.quadros_de_audio} quadros, veio {len(quadros)}"
            )
        if self.common_preservado:
            # UM DONO SÓ para este corpo: a função é a implementação, e este
            # ramo só a chama. Uma segunda montagem aqui seria a régua paralela
            # que esta casa já pagou onze vezes.
            return montar_com_o_common_preservado(
                quadros,
                bytes(COMMON_LEN) if common is None else common,
                degrau=self.degrau,
                seq=seq,
                tag_audio=tag_audio,
                len_audio=self.len_audio,
            )
        for quadro in quadros:
            if len(quadro) > self.len_audio:
                raise ValueError(
                    f"quadro de {len(quadro)} B não cabe em {self.len_audio} B"
                )
        pkt = bytearray(self.tamanho)
        pkt[0] = self.degrau
        pkt[1] = (int(seq) & 0x0F) << 4
        # AudioControl.
        pkt[self.pos_tag_controle] = tag_tlv(BLOCO_AUDIO_CONTROL)
        pkt[self.pos_tag_controle + 1] = self.len_controle
        valor = controle[: self.len_controle]
        pkt[self.pos_tag_controle + 2 : self.pos_tag_controle + 2 + len(valor)] = valor
        # Háptico (dois sub-blocos do tamanho declarado) — SÓ SE O ARRANJO O
        # DECLARAR. A guarda nasceu com o `ARRANJO_035` em 10/09/2026: um
        # arranjo sem háptico traz `pos_tag_haptico=0`, e escrever a tag ali
        # sobrescreveria o BYTE DE ID em [0] com `0xD2`. O report sairia com o
        # id errado, o firmware o descartaria calado, e o sintoma seria o
        # silêncio de sempre — indistinguível de payload errado.
        if self.len_haptico:
            pkt[self.pos_tag_haptico] = tag_tlv(BLOCO_HAPTICS, duplo=self.haptico_duplo)
            pkt[self.pos_tag_haptico + 1] = self.len_haptico
            quantos = 2 if self.haptico_duplo else 1
            corpo = haptico[: self.len_haptico * quantos]
            pkt[self.pos_haptico : self.pos_haptico + len(corpo)] = corpo
        # Áudio — SÓ SE O ARRANJO O DECLARAR, pela mesma razão da guarda do
        # háptico: um arranjo sem áudio traz `pos_tag_audio=0`, e escrever a
        # tag ali sobrescreveria o BYTE DE ID em [0]. O report sairia com o id
        # errado, o firmware o descartaria calado, e o sintoma seria o silêncio
        # — indistinguível de payload errado. O arranjo da háptica (0x32) é o
        # primeiro que não leva áudio nenhum.
        if not self.quadros_de_audio:
            crc_so_haptico = bt_crc32(pkt[: self.tamanho - CRC_BYTES], seed=BT_CRC_SEED)
            pkt[self.tamanho - CRC_BYTES :] = crc_so_haptico.to_bytes(4, "little")
            return bytes(pkt)
        pkt[self.pos_tag_audio] = tag_tlv(tag_audio, duplo=self.quadros_de_audio > 1)
        pkt[self.pos_tag_audio + 1] = self.len_audio
        for i, quadro in enumerate(quadros):
            comeco = self.pos_audio + i * self.len_audio
            pkt[comeco : comeco + len(quadro)] = quadro
        crc = bt_crc32(pkt[: self.tamanho - CRC_BYTES], seed=BT_CRC_SEED)
        pkt[self.tamanho - CRC_BYTES :] = crc.to_bytes(4, "little")
        return bytes(pkt)


#: (A) awalol/DS5Dongle@17385f8beeef17129f0b39d9e5fc2195ea89b322 —
#: ``src/audio.cpp:30-33`` e ``:118-173``. O áudio vem DEPOIS do háptico.
ARRANJO_DS5DONGLE = Arranjo(
    nome="ds5dongle",
    fonte=(
        "awalol/DS5Dongle@17385f8beeef17129f0b39d9e5fc2195ea89b322 "
        "src/audio.cpp:30-33, :118-173 (CRC em src/utils.h:126-137)"
    ),
    degrau=0x39,
    pos_tag_controle=2,
    len_controle=6,
    pos_tag_haptico=10,
    len_haptico=64,
    pos_haptico=12,
    pos_tag_audio=140,
    len_audio=200,
    pos_audio=142,
    quadros_de_audio=2,
)

#: (B) TechAntohere/Senshi@1de83a58f5ea29d12d06c2a38d4d7641090d49ff —
#: ``…/settings/DualSenseBtReportBuilder.kt:959-1014``. O MESMO id, o MESMO
#: tamanho, o MESMO CRC — e o arranjo interno ESPELHADO: o áudio vem primeiro
#: e o háptico vai para o fim. Diverge também no ``len`` do AudioControl (7,
#: contra 6). **Não é testemunha independente:** cita o DS5Dongle em ``:76``.
ARRANJO_SENSHI = Arranjo(
    nome="senshi",
    fonte=(
        "TechAntohere/Senshi@1de83a58f5ea29d12d06c2a38d4d7641090d49ff "
        ".../settings/DualSenseBtReportBuilder.kt:63-70, :76, :959-1014"
    ),
    degrau=0x39,
    pos_tag_controle=2,
    len_controle=7,
    pos_tag_audio=11,
    len_audio=200,
    pos_audio=13,
    quadros_de_audio=2,
    pos_tag_haptico=413,
    len_haptico=64,
    pos_haptico=415,
)

#: Os dois, na ordem em que o mapa os registra. **Registrados sem escolher** —
#: quem escolhe é a orelha dela no ensaio de bancada.
ARRANJOS: tuple[Arranjo, ...] = (ARRANJO_DS5DONGLE, ARRANJO_SENSHI)

#: (C) O TERCEIRO CORPO, e ele **não entra em** :data:`ARRANJOS` de propósito.
#: Aquela tupla é *"os candidatos de fonte externa, registrados sem escolher"*;
#: este aqui não é leitura de código alheio nenhum — é o ENVELOPE QUE ESTA
#: BANCADA MEDIU obedecendo por rádio (o `common` de 47 B por 0x32 e 0x39
#: acendendo a cor na lightbar, com o olho dela, 15/08/2026), com o Opus
#: pendurado nos 493 bytes que sobram. Misturá-lo com os outros dois apagaria
#: a diferença de procedência que este módulo inteiro existe para proteger.
#:
#: **ELE É A METADE *COM* DE UM PAR COM/SEM**, e a razão está em
#: :func:`montar_com_o_common_preservado`: as seis passadas do ensaio variaram
#: a TAG e o ARRANJO, e nenhuma variou o byte [2] — que é a única parte do
#: corpo do degrau que esta casa mediu importar.
ARRANJO_COMMON_PRIMEIRO = Arranjo(
    nome="common-preservado",
    fonte=(
        "esta bancada — plataforma.escada_de_output@dualsense, 15/08/2026: o "
        "`common` de 47 B por 0x32 e 0x39 acendeu a cor na lightbar por rádio, "
        "com o olho dela. NÃO é leitura de fonte externa."
    ),
    degrau=0x39,
    # [2] é o tag obrigatório 0x10, e NÃO uma tag de AudioControl: o valor do
    # bloco de controle viaja DENTRO do common (volume em [4..7], pré-amp em
    # [37]), que é como o 0x31 do produto já o manda.
    pos_tag_controle=2,
    len_controle=0,
    pos_tag_audio=OFFSET_APOS_O_COMMON,
    len_audio=BYTES_POR_QUADRO_OPUS,
    pos_audio=OFFSET_APOS_O_COMMON + 2,
    quadros_de_audio=2,
    # Sem bloco háptico: ele é o que os dois arranjos externos declaram, e
    # acrescentá-lo aqui introduziria uma segunda variável no par.
    pos_tag_haptico=0,
    len_haptico=0,
    pos_haptico=0,
    de_onde_sei=(
        "MEDIDO nesta bancada quanto ao envelope ([2]=0x10 e o common em "
        "[3..49]); a POSIÇÃO DO OPUS depois dele é hipótese não medida"
    ),
    common_preservado=True,
)

# ---------------------------------------------------------------------------
# (D) O ARRANJO QUE TOCA — e ele não é candidato: é o MEDIDO
# ---------------------------------------------------------------------------

#: Os SETE bytes do valor do bloco `0x11` (AudioControl) do `0x35`, em [4..10].
#: O `len_controle` do arranjo é 7 porque são estes: um de enables, cinco de
#: `audio_buffer_length`, um de contador de quadros.
BYTES_DO_CONTROLE_035 = 7

#: Os 64 bytes do bloco háptico: 32 amostras por canal, int8, estéreo, a 3 kHz.
#: O dono da CONTA que os produz é :mod:`integrations.haptica_bt`; aqui só o
#: tamanho, porque é ele que dimensiona o report.
BYTES_DO_BLOCO_HAPTICO = 64

#: Os quadros de 48 kHz que um bloco de 3 kHz consome: 512, os mesmos 10,667 ms
#: do quadro Opus. É a conta de :mod:`integrations.haptica_bt` (FATOR vezes 32).
QUADROS_POR_BLOCO_HAPTICO = 512
#: O endpoint da háptica tem QUATRO canais: 1-2 a voz, 3-4 os motores.
CANAIS_DA_HAPTICA = 4

#: O primeiro byte do bloco `0x11`: sete bits de enable. **O bit 0 é o
#: MICROFONE** — `0xFE` o deixa de fora, `0xFF` o liga junto. Medido em
#: 10/09/2026: com `0xFF` o microfone entra no mesmo report que leva o som.
ENABLES_SEM_MIC = 0xFE
ENABLES_COM_MIC = 0xFF

#: O `audio_buffer_length` que TOCOU. O outro valor que as fontes mostram
#: (`40 40 40 40 40`) não foi medido nesta bancada.
BUFFER_QUE_TOCOU = bytes((0x00, 0x00, 0x00, 0x00, 0xFF))

#: A CADÊNCIA MEDIDA, em segundos: 512 amostras a 48 kHz. **Não são 10 ms nem
#: 20 ms**, e a diferença é o defeito que segurou esta casa por nove passadas —
#: o aparelho consome 93,75 quadros/s, e 20 ms alimentam 100.
INTERVALO_DE_ENVIO_035 = 512 / 48_000

#: A TAXA DA FONTE DO SOM: 45 000 Hz, derivada e não digitada. Cada report do
#: `0x35` lê 480 amostras da fonte, e o aparelho as toca em 10,667 ms; a fonte
#: que entrega 480 amostras nesse tempo anda a 45 000 Hz. O PipeWire faz o
#: 512→480 no fluxo do gravador, e a ponte, que não dorme, sai a 93,75/s no
#: relógio do jogo. O Opus continua a 48 kHz (:data:`TAXA_DO_ENCODER`).
#:
#: A-PONTE-DO-SOM-ANDA-NO-RITMO-DO-CONTROLE-01, 29/09/2026: com a fonte a
#: 48 kHz a ponte mandava 100 reports/s (medido: 100,3/s no `acl_tx` do
#: adaptador e 100,0/s no kprobe de 27/09) a um aparelho que consome 93,75, e
#: o som no alto-falante cortava a cada ~3 s. A prova 0 (29/09, 06h52) ouviu o
#: tom de 1300 Hz sair em 1219,4 Hz: o aparelho toca 480 amostras em 10,667 ms.
TAXA_DA_FONTE_DO_SOM = round(AMOSTRAS_POR_QUADRO / INTERVALO_DE_ENVIO_035)

#: A taxa de cada fonte da ponte, pelo PAPEL. A regra é uma só: taxa da fonte x
#: 512/48000 = o que o report lê dela. O som alimenta o quadro Opus de 480
#: amostras; a háptica alimenta o bloco de 512 quadros
#: (:data:`QUADROS_POR_BLOCO_HAPTICO`), que a 48 kHz já anda a 93,75/s.
TAXA_DA_FONTE_POR_PAPEL: dict[str, int] = {
    "som": TAXA_DA_FONTE_DO_SOM,
    "haptica": TAXA_DO_ENCODER,
}


def taxa_da_fonte(papel: str) -> int:
    """A taxa em que a fonte deste ``papel`` tem de entregar. 48 kHz se o papel é outro."""
    return TAXA_DA_FONTE_POR_PAPEL.get(papel, TAXA_DO_ENCODER)


def controle_de_audio_035(
    *,
    contador_de_quadros: int,
    com_microfone: bool = False,
    buffer: bytes = BUFFER_QUE_TOCOU,
) -> bytes:
    """Os sete bytes do bloco `0x11` do `0x35`, prontos para `Arranjo.montar`.

    ``contador_de_quadros`` conta **QUADROS de áudio**, não reports — e a
    distinção não é preciosismo: um report do `0x35` leva um quadro, mas um
    arranjo de dois quadros avançaria o contador de dois em dois. Contar
    reports aqui daria a metade do valor, e o firmware perderia a conta.
    """
    if len(buffer) != 5:
        raise ValueError(f"o audio_buffer_length tem 5 bytes, veio {len(buffer)}")
    return bytes(
        (ENABLES_COM_MIC if com_microfone else ENABLES_SEM_MIC, *buffer,
         int(contador_de_quadros) & 0xFF)
    )


#: (D) **O ARRANJO QUE FEZ O SOM SAIR** — 10/09/2026, na bancada dela: setenta
#: segundos contínuos pelo alto-falante do DualSense, por rádio, sem um corte, e
#: com a mordida do CRC provando que o som veio deste report.
#:
#: **ELE NÃO ENTRA EM** :data:`ARRANJOS`, e a razão é a mesma do
#: `common-preservado`: aquela tupla é *"os candidatos de fonte externa,
#: registrados sem escolher"*. Este aqui não é candidato — **é o medido**, e
#: misturá-lo apagaria a diferença de procedência que este módulo protege.
#:
#: **AS DUAS FONTES EXTERNAS ESTAVAM AS DUAS ERRADAS.** O DS5Dongle e o Senshi
#: descrevem o `0x39` de 547 B com DOIS quadros; o que toca é o `0x35` de 334 B
#: com UM. As nove passadas de áudio desta casa bateram todas no `0x39`.
#:
#: **O layout encaixa no** :class:`Arranjo` **genérico sem exceção nenhuma:**
#: `pos_tag_controle=2` põe a tag em [2], o `len` 7 em [3] e os sete bytes do
#: valor em [4..10] — que são exatamente enables, `audio_buffer_length` e o
#: contador de quadros. A tag de áudio cai em [11], o `len` 200 em [12] e o
#: quadro em [13..212]. Nada é caso especial.
ARRANJO_035 = Arranjo(
    nome="0x35",
    fonte=(
        "ESTA BANCADA, 10/09/2026 — o alto-falante tocou por rádio, 70 s "
        "contínuos, com a orelha dela e a mordida do CRC. O layout é o do "
        "`HeadsetPlayMusic` de awalol/dualsense-bt-haptics, e o achado [8.19] "
        "da pesquisa de 31/08 já trazia o tamanho: «0x35 com 334 (CRC em "
        "330..333)»."
    ),
    degrau=0x35,
    pos_tag_controle=2,
    len_controle=BYTES_DO_CONTROLE_035,
    pos_tag_audio=11,
    len_audio=BYTES_POR_QUADRO_OPUS,
    pos_audio=13,
    quadros_de_audio=1,
    # SEM bloco háptico. `Arranjo.montar` tem guarda para isto desde 10/09 —
    # sem ela, `pos_tag_haptico=0` sobrescreveria o byte de id.
    pos_tag_haptico=0,
    len_haptico=0,
    pos_haptico=0,
    de_onde_sei=(
        "MEDIDO NESTA BANCADA, 10/09/2026, com som audível: 70 s contínuos "
        "pelo alto-falante, alcance testado, e o som CALA com o CRC invertido"
    ),
    intervalo_de_envio_s=INTERVALO_DE_ENVIO_035,
    controle_conta_quadros=True,
)

#: Os três por nome — é este dicionário que o ensaio consulta em `--arranjo`.
#: O terceiro entra AQUI e não em :data:`ARRANJOS` para que `--arranjo
#: common-preservado` exista sem que os dois candidatos externos deixem de ser
#: só dois (quem os monta lado a lado é o ensaio,
#: ``scripts/ensaios/o_som_que_sai.montar_pelos_dois_arranjos``).
#: (E) **O ARRANJO QUE FEZ O MOTOR VIBRAR PELO RÁDIO** — 18/09/2026, com a mão
#: dela: primeiro com senoide, depois com o PCM do FICTICIO03 saindo do endpoint
#: de 4 canais ("se eu atirei x vezes vibrou x vezes", 2161 reports, zero
#: recusas).
#:
#: **ELE NÃO ENTRA EM** :data:`ARRANJOS` pela mesma razão do `0x35`: aquela
#: tupla guarda os candidatos de fonte externa registrados sem escolher. Este é
#: o medido.
#:
#: O layout, byte a byte: ``[0]`` id `0x32`, ``[1]`` seq<<4, ``[2]`` tag `0x91`
#: com ``len`` 7 e os sete bytes do AudioControl em [4..10], ``[11]`` tag
#: `0x92` com ``len`` 64 e o bloco em [13..76], CRC-32 nos quatro últimos.
#:
#: **SEM O BLOCO `0x91` NÃO VIBRA** — medido na mesma bancada, e é por isso que
#: o arranjo declara o controle. E o bloco háptico é o SIMPLES (64 bytes), não
#: o dobrado que as duas fontes externas descrevem.
#:
#: **ELE NÃO LEVA ÁUDIO — e isto é limite DESTE arranjo, não do aparelho.**
#:
#: CORREÇÃO DE FATO, 22/09/2026, apontada por ela: *"sim já foi medido veja
#: como corrigimos isso"*.  <!-- noqa-acento: citação literal dela -->
#: Esta nota dizia *"pôr voz e vibração no MESMO report do rádio é coisa que
#: esta casa ainda não mediu"*, e quem a lia concluía que o controle não sabe
#: fazer os dois. Não é o que a bancada diz.
#:
#: **MEDIDO EM 18/09/2026, 01h15-01h35, com a mão dela** — a passada AZUL de
#: `HAPTICA-POR-RADIO-01` (`docs/process/sprints/arquivados/`, tabela do P1):
#: o `0x35`, o MESMO report que a ponte do alto-falante já escreve, com o
#: bloco `0x11` e o bloco háptico — **vibrou**.
#:
#: **E É AQUI QUE A LEITURA FÁCIL ERRA — ela me pegou em 22/09.** O `montar`
#: daquele ensaio (`scripts/ensaios/historico/a_haptica_pelo_radio.py`) põe o bloco
#: háptico em `[11]` tag, `[12]` len, `[13..76]` corpo. O :data:`ARRANJO_035`
#: põe o ÁUDIO em `[11]` tag, `[12]` len, `[13..212]` corpo. **É o mesmo
#: assento.** A vibração que vibrou sentou onde o som viaja: a passada azul
#: provou que o envelope do `0x35` aceita o bloco háptico, e NÃO que os dois
#: cabem juntos — eles nunca estiveram no mesmo report.
#:
#: Os 117 bytes zerados em [213..278] que a sprint cita são LEITURA DE LAYOUT,
#: não medição. **A passada que falta é essa:** Opus em [13..212] e bloco
#: háptico em [213..278], no mesmo report, com a orelha e a mão dela. Enquanto
#: ela não existir, «um ou outro» é o que esta casa sabe — e o P4 (*"pôr o
#: bloco `0x92` no mesmo report do som"*) não pode ser ligado só por leitura.
#:
#: Por isso :mod:`daemon.subsystems.alto_falante` escolhe UM arranjo por
#: controle (`ARRANJO_HAPTICA_032` no modo háptica, :data:`ARRANJO_035` no
#: modo som), e isso está certo até a medição existir.
#:
#: Pelo cabo os dois já viajam juntos — é um stream de quatro canais, 1-2 a voz
#: e 3-4 os motores (:data:`CANAIS_DA_HAPTICA`).
ARRANJO_HAPTICA_032 = Arranjo(
    nome="0x32-háptica",
    fonte=(
        "ESTA BANCADA, 18/09/2026 — o motor voice-coil vibrou por rádio, com a "
        "mão dela, primeiro com senoide e depois com o PCM do FICTICIO03."
    ),
    degrau=0x32,
    pos_tag_controle=2,
    len_controle=BYTES_DO_CONTROLE_035,
    pos_tag_audio=0,
    len_audio=0,
    pos_audio=0,
    quadros_de_audio=0,
    pos_tag_haptico=11,
    len_haptico=BYTES_DO_BLOCO_HAPTICO,
    pos_haptico=13,
    haptico_duplo=False,
    intervalo_de_envio_s=INTERVALO_DE_ENVIO_035,
    controle_conta_quadros=True,
)


ARRANJO_POR_NOME: dict[str, Arranjo] = {
    a.nome: a for a in (*ARRANJOS, ARRANJO_COMMON_PRIMEIRO, ARRANJO_035)
}

#: **O ARRANJO PADRÃO DO PRODUTO desde 10/09/2026.** Quem manda som por rádio
#: sem dizer qual arranjo quer recebe o que TOCA, não um dos candidatos. Os
#: outros três continuam alcançáveis por nome, para ensaio.
ARRANJO_PADRAO = ARRANJO_035


def montar_com_o_common_preservado(
    quadros: Sequence[bytes],
    common: bytes,
    *,
    degrau: int = 0x39,
    seq: int = 0,
    tag_audio: int = BLOCO_SPEAKER,
    len_audio: int = BYTES_POR_QUADRO_OPUS,
) -> bytes:
    """O corpo do degrau com o ``[2] = 0x10`` e o ``common`` em [3..49] INTACTO.

    **NÃO É UM TERCEIRO CANDIDATO DE FONTE EXTERNA, e a diferença é o ponto
    inteiro desta função.** Os dois de :data:`ARRANJOS` são leitura de código
    alheio; este corpo é o ENVELOPE QUE ESTA BANCADA MEDIU obedecendo por
    rádio, com o Opus pendurado depois dele.

    **A VARIÁVEL QUE NINGUÉM TINHA VARIADO, medida em 08/09/2026.** As seis
    passadas do ensaio variaram a TAG (0x13/0x16) e o ARRANJO
    (ds5dongle/senshi) e não variaram o byte [2] — que é a única parte do corpo
    do degrau que esta casa mediu importar::

        0x31 do produto           : [2]=0x10   <- o ÚNICO valor medido obedecendo
        0x39 ds5dongle 0x13 e 0x16: [2]=0x91
        0x39 senshi    0x13 e 0x16: [2]=0x91

    :data:`OFFSET_DO_COMMON` diz, citando a medição de 15/08/2026, que o
    ``common`` de 47 bytes mora em [3..49] — e para ele cair ali o [2] tem de
    ser ``0x10``. Os dois arranjos escrevem a tag do AudioControl (``0x91``)
    exatamente nesse byte, **sobrescrevendo o único valor que esta bancada já
    viu o firmware aceitar**. O kernel aceita a escrita de qualquer jeito (ele
    não lê o corpo): 251 reports, zero recusa, silêncio — sintoma idêntico ao
    das seis passadas. É a ressalva (b) do mapa, aberta desde 31/08/2026.

    **ISTO NÃO PROVA NADA SOZINHO — ele é a metade COM de um par com/sem.**
    Rodado contra as passadas de ``[2] = 0x91``, é o que separa *"o arranjo
    está errado"* de *"o aparelho não faz"*. Só a orelha dela decide, e o
    ensaio (`scripts/ensaios/o_som_que_sai.py`) continua parando em ``rc=3``
    sem ``--eu-estou-ouvindo``.

    **E ELE NÃO ESCREVE NADA.** Monta bytes e devolve; quem põe no fio é a
    bomba, que nasce seca.

    O ``common`` vem de fora de propósito, e quem o monta para o ENSAIO é
    :func:`common_de_audio` — cujos offsets e bits saem todos de
    :mod:`~hefesto_dualsense4unix.core.ds_output_report`, o dono deles.

    **FATO SUBSTITUÍDO — 08/09/2026.** Esta linha dizia *"quem o monta é
    `build_bt_report`, o dono dele"*, e era falso nos dois sentidos:
    ``build_bt_report`` **envolve** um ``common`` que recebe pronto, não o
    monta, e o caminho que ela vai rodar (``BombaDeSomPeloRadio._montar``) não
    passava ``common`` nenhum — o corpo saía com **47 zeros**, medido. Ver
    :func:`common_de_audio` e :class:`BombaDeSomPeloRadio`.
    """
    if len(common) != COMMON_LEN:
        raise ValueError(
            f"o `common` tem de ter {COMMON_LEN} B medidos, veio com {len(common)}"
        )
    tamanho = TAMANHO_DO_DEGRAU[degrau]
    cabe = orcamento_do_degrau(degrau)
    preciso = len(quadros) * len_audio + 2  # +2: a tag e o `len` do bloco
    if preciso > cabe:
        raise ValueError(
            f"{len(quadros)} quadro(s) de {len_audio} B não cabem nos {cabe} B "
            f"livres do degrau 0x{degrau:02x}"
        )
    for quadro in quadros:
        if len(quadro) > len_audio:
            raise ValueError(f"quadro de {len(quadro)} B não cabe em {len_audio} B")
    pkt = bytearray(tamanho)
    pkt[0] = degrau
    pkt[1] = (int(seq) & 0x0F) << 4
    pkt[2] = BT_TAG
    pkt[OFFSET_DO_COMMON : OFFSET_DO_COMMON + COMMON_LEN] = common
    pkt[OFFSET_APOS_O_COMMON] = tag_tlv(tag_audio, duplo=len(quadros) > 1)
    pkt[OFFSET_APOS_O_COMMON + 1] = len_audio
    for i, quadro in enumerate(quadros):
        comeco = OFFSET_APOS_O_COMMON + 2 + i * len_audio
        pkt[comeco : comeco + len(quadro)] = quadro
    crc = bt_crc32(pkt[: tamanho - CRC_BYTES], seed=BT_CRC_SEED)
    pkt[tamanho - CRC_BYTES :] = crc.to_bytes(4, "little")
    return bytes(pkt)


#: O volume de alto-falante que ela OUVIU, com a orelha dela, em 15/08/2026:
#: `speaker volume 85` = *"bep bep bep"*; `speaker volume 0` = *"mudo"*. Não é
#: escolha nossa — é o único número desta bancada com veredito de orelha.
VOLUME_QUE_ELA_OUVIU = 85


def common_de_audio(
    *,
    volume: int = VOLUME_QUE_ELA_OUVIU,
    rota: int = rep.SAIDA_SO_NO_ALTO_FALANTE,
    preamp: int = rep.SP_PREAMP_GAIN_PADRAO,
) -> bytes:
    """O ``common`` de 47 B que PEDE rota, volume e pré-amp. Para o ENSAIO.

    **INSTRUMENTO, não promessa — nota de 28/09/2026.** O produto não o chama:
    o ``0x35`` da ponte não leva ``common`` (:data:`ARRANJO_035`). Quem chama
    são os ensaios do rádio e as réguas da bomba e do governador, que o
    importam deste módulo; por isso ele mora aqui, com nome e assinatura fixos.

    **POR QUE ELE EXISTE, e o defeito que ele fecha é de 08/09/2026.** O
    terceiro corpo dizia carregar *"o `common` de 47 B idêntico ao do 0x31 do
    produto em [3..49]"*, e isso valia só para a chamada DIRETA que as réguas
    fazem — elas passam o ``common`` na mão. O caminho do ensaio vai por
    :meth:`BombaDeSomPeloRadio.um_report`, que chamava ``arranjo.montar`` **sem
    `common`**, e o ramo ``common_preservado`` caía no
    ``bytes(COMMON_LEN)`` do valor omitido. Medido: ``[3..49]`` saía com
    **47 zeros**::

        common no 0x31 do produto : flag0 e flag1 ligados, volume e rota pedidos
        common no corpo do ensaio : todos os 47 bytes em zero — pede NADA

    Um ``common`` zerado tem os bits de validação em zero, então ele **não pede
    nada** — e sair pedindo nada é o pior desfecho possível para um par
    com/sem: se ela não ouvir, ninguém saberá dizer se o firmware sequer
    entendeu o corpo. O terceiro corpo existe para separar *"o arranjo está
    errado"* de *"o aparelho não faz"*, e um envelope inerte não separa nada.

    **O QUE O MAPA JÁ SABIA, e o ensaio ignorava** (``audio.alto_falante*``):
    são TRÊS campos, não um — rota (``common[7]``), volume (``common[5]``) e
    pré-amp (``common[37]``) —, e **por rádio o kernel nunca escreve nenhum
    deles** (o gatilho é USB-only, ``hid-playstation.c``). Quem não os mandar
    no próprio report não os tem.

    **NENHUM OFFSET E NENHUM BIT É DIGITADO AQUI.** Os cinco saem de
    :mod:`~hefesto_dualsense4unix.core.ds_output_report`, que é o dono deles —
    a regra da casa: *o nome mora com quem o lê, e quem o escreve LÊ de lá*. É
    por isso que este envelope é o mesmo que o produto pede pelos mesmos
    valores, e é isso que a régua confere.

    **O ``common[7]`` NÃO É ESCRITO INTEIRO**, e a cicatriz é de 02/08/2026:
    ele carrega a rota (bits 4-5) **e o caminho do microfone**, e escrever o
    byte com base zero fez o `parec` do microfone dela cair de 131.072 bytes
    para **zero**. A base é :data:`~…ds_output_report.AUDIO_CONTROL_BASE_SEGURA`.

    **NÃO ESCREVE NADA.** Monta 47 bytes e devolve.
    """
    common = bytearray(COMMON_LEN)
    common[0] = rep.VALID_FLAG0_SPEAKER_VOLUME | rep.VALID_FLAG0_AUDIO_PATH
    common[1] = rep.VALID_FLAG1_AUDIO_CONTROL2_ENABLE
    common[rep.COMMON_SPEAKER_VOLUME] = min(
        max(0, int(volume)), rep.TETO_SPEAKER_VOLUME
    )
    common[rep.COMMON_AUDIO_PATH] = rep.AUDIO_CONTROL_BASE_SEGURA | (
        (int(rota) << rep.OUTPUT_PATH_SEL_SHIFT) & rep.OUTPUT_PATH_SEL_MASK
    )
    common[rep.COMMON_AUDIO_CONTROL2] = int(preamp) & rep.SP_PREAMP_GAIN_MASK
    return bytes(common)


# ---------------------------------------------------------------------------
# O sink virtual do PipeWire — um nó por controle, e o nome NÃO tem transporte
# ---------------------------------------------------------------------------

#: ``module-null-sink`` e não ``module-pipe-sink``, e a razão não é elegância.
#: Com o null-sink, no CABO o monitor do nó pode ser ligado direto ao sink USB
#: do controle (``libpipewire-module-loopback.so``, presente nesta máquina) e
#: **nenhum byte de áudio entra no Python**. O pipe-sink obrigaria o PCM dela a
#: dar uma volta pelo nosso processo inclusive no cabo, onde o caminho nativo
#: já é bom — latência e risco de subcorrida comprados por nada.
#:
#: MEDIDO nesta máquina em 06/09/2026: ``module-null-sink``, ``module-pipe-sink``
#: e ``module-pipe-source`` estão os três na camada de compatibilidade Pulse do
#: PipeWire (``libpipewire-module-protocol-pulse.so``), e a
#: ``libpipewire-module-loopback.so`` existe.
_MODULO_NULL_SINK = "module-null-sink"

#: Prefixo do nome do nó: ``hefesto_som_<hex6>``, onde ``<hex6>`` são os SEIS
#: últimos dígitos hex do MAC do controle.
#:
#: **O NOME NÃO PODE CARREGAR O TRANSPORTE, e é a sprint inteira.** O defeito
#: que este nó existe para matar é: ela tira o cabo no meio da partida e o
#: dispositivo de saída que o jogo escolheu DESAPARECE do sistema. Um nome com
#: "usb" ou "bt" dentro reintroduz o defeito com outra roupa — o mesmo
#: controle mudaria de nó ao trocar de braço. É a mesma lição que
#: ``PREFIXO_SOURCE_CANAL_DO_MIC`` já pagou do lado do microfone.
#:
#: E ele é DIFERENTE do prefixo do microfone de propósito: ``hefesto_mic_`` é
#: um nó de captura, este é de saída, e ``fontes_de_captura.sinks_dualsense``
#: nunca deve devolver um pelo outro.
PREFIXO_SINK_DO_SOM = "hefesto_som_"

#: Seis dígitos hex — os três últimos octetos do MAC. Mesma régua de
#: identidade do canal do microfone.
HEX_DO_SUFIXO = 6

#: ``priority.session`` BAIXA: o controle **não** vira a saída padrão do
#: sistema sozinho. É decisão dela, tomada por delegação em 06/09/2026
#: (``D-0609-O-NO-DE-SOM-VIVE-COM-O-CONTROLE``: *"no cabo não vira saída
#: padrão"*), e é o mesmo princípio que a entrada já segue — *"o controle fica
#: mexendo no microfone"* foi sintoma real.
#:
#: MEDIDO nesta máquina em 06/09/2026 (``LC_ALL=C pactl list sinks``), com dois
#: DualSense no cabo::
#:
#:     alsa_output.pci-…hdmi-stereo                        696
#:     alsa_output.pci-…iec958-stereo                      736
#:     alsa_output.usb-…DualSense…analog-surround-40       1109
#:     alsa_output.usb-…DualSense…-00.2.analog-surround-40 1109
#:
#: O menor sink REAL desta máquina é 696. O invariante é que o nó virtual
#: nunca ganhe do menor deles, e 10 está uma ordem de grandeza abaixo de
#: qualquer saída plausível — não é um número mágico, é o piso.
PRIORIDADE_SESSAO_DO_SOM = 10

#: **FATO SUBSTITUÍDO em 09/09/2026.** Esta constante se chamava
#: ``DESCRICAO_PROVISORIA`` e valia ``"Alto-falante do controle"`` — um rótulo
#: neutro, "até ela decidir". **Ela decidiu** (*"4a"*,
#: ``D-0909-OS-NOS-SE-CHAMAM-ALTO-FALANTE-E-MICROFONE-DO-CONTROLE-N``), e o
#: provisório virou o nome: «Alto-falante do Controle N», com o número do
#: ASSENTO. Quem monta o rótulo com número é :func:`descricao_do_alto_falante`,
#: no fim deste módulo; esta constante é a metade SEM número e sem o sufixo da
#: Sony, que :func:`rotulo_do_alto_falante` acrescenta (forma A, 23/09/2026).
#:
#: O par com «Microfone do Controle N»
#: (``dualsense_bt_audio.NOME_DO_MICROFONE_DO_CONTROLE``) está em
#: ``docs/A-LINGUA-DESTA-CASA-o-glossario-que-a-tela-e-o-codigo-falam.md``.
NOME_DO_ALTO_FALANTE_DO_CONTROLE = "Alto-falante do Controle"

_TIMEOUT_PACTL_S = 5.0

_DIRS_PIPEWIRE = (
    "/usr/lib/x86_64-linux-gnu/pipewire-0.3",
    "/usr/lib64/pipewire-0.3",
    "/usr/lib/pipewire-0.3",
)


def nome_do_sink(uniq: str) -> str:
    """``hefesto_som_<hex6>`` a partir do ``uniq`` do controle. "" se ilegível.

    **A identidade vem do CONTROLE, nunca do transporte nem do nó ``hidrawN``.**
    O ``uniq`` é o que sobrevive a hotplug, a renumeração de jogador e à troca
    do ``hidrawN``; o transporte não sobrevive a tirar o cabo, que é o gesto
    que esta sprint existe para não quebrar.

    "" quando o ``uniq`` não tem hex bastante: sem endereço não há de quem seja
    o nó, e publicar um nó anônimo seria pior que não publicar — dois controles
    disputariam o mesmo nome.
    """
    rabo = so_hex(str(uniq))
    if len(rabo) < HEX_DO_SUFIXO:
        return ""
    return f"{PREFIXO_SINK_DO_SOM}{rabo[-HEX_DO_SUFIXO:]}"


def sufixo_do_sink_do_som(nome: str) -> str:
    """Rabo hex do MAC no nome do nó de som — "" se não for um.

    É o LEITOR do nome que :func:`nome_do_sink` escreve, e o único: quem
    pergunta *"este sink é o nó de um controle?"* pergunta aqui
    (``app/audio_saida.e_saida_de_controle``, desde 28/09/2026), em vez de
    casar o prefixo à mão.

    Recorta o prefixo ANTES de filtrar hex, e a ordem não é detalhe: o próprio
    ``hefesto_som_`` tem letras hex dentro (``e``, ``f``), e passar o nome
    inteiro por :func:`so_hex` produziria um "MAC" com lixo do prefixo grudado
    na frente — casamento por acaso, que é o defeito que a régua do microfone
    já documenta.
    """
    baixa = nome.lower()
    if not baixa.startswith(PREFIXO_SINK_DO_SOM):
        return ""
    resto = baixa[len(PREFIXO_SINK_DO_SOM) :]
    if len(resto) < HEX_DO_SUFIXO or so_hex(resto) != resto:
        return ""
    return resto


def propriedades_do_sink(descricao: str, lugar: int | None = None) -> str:
    """O argumento ``sink_properties=`` do ``load-module`` — ENTRE ASPAS DUPLAS.

    **AS ASPAS SÃO A CURA**, e a lição é da metade de entrada, paga em 06/09/2026: o
    parser do ``pipewire-pulse`` corta o valor no primeiro ESPAÇO quando ele não vem entre
    aspas duplas — só a primeira propriedade chegava, pela metade, e a ``priority.session``
    NUNCA chegava ao nó, com a régua dando verde porque lia o argv em vez do nó. Aqui seria
    pior: sem a prioridade o nó nasceria com o padrão do servidor (2000 medido lá) e o
    alto-falante do controle viraria a saída do sistema sozinho — o que a decisão dela recusa.
    O nome da Sony (``vestido_de_dualsense.campos_do_nome``, a forma A) mora AQUI, e não em
    quem chama, porque são dois os que publicam o nó: um que o esquecesse daria dois nós.
    """
    from hefesto_dualsense4unix.integrations.dualsense_bt_audio import campo_do_lugar
    from hefesto_dualsense4unix.integrations.vestido_de_dualsense import campos_do_nome
    return (
        'sink_properties="'
        + " ".join(
            (
                f"device.description='{descricao}'",
                f"priority.session={PRIORIDADE_SESSAO_DO_SOM}",
                "device.icon_name=audio-speakers",
                *campos_do_nome(),
                *campo_do_lugar(lugar),
            )
        )
        + '"'
    )


def _rodar(argv: list[str]) -> str | None:
    """Roda um comando curto e devolve o stdout (None em qualquer falha).

    Nunca ``shell=True`` e sempre com prazo: um ``pactl`` pendurado não segura o
    nó, e o prazo estourado põe o SERVIDOR em recuo (:func:`_o_recuo`).

    ``LC_ALL=C`` porque o ``pactl`` desta máquina TRADUZ, e esta casa já
    respondeu *"nenhum controle com placa de áudio"* sobre um sistema que tinha
    uma, em 15/08/2026, exatamente por ler saída traduzida.

    A LEITURA PERGUNTA AO RETRATO ANTES (`integrations/retrato_do_som`): no
    daemon é ele quem responde, e o «não sei» dele volta como ``None``.
    """
    from hefesto_dualsense4unix.integrations import retrato_do_som

    resposta = retrato_do_som.responder(argv)
    if resposta is not None:
        return resposta if isinstance(resposta, str) else None
    if shutil.which(argv[0]) is None:
        return None
    try:
        proc = subprocess.run(
            argv,
            timeout=_TIMEOUT_PACTL_S,
            capture_output=True, text=True, check=False,
            env={**os.environ, "LC_ALL": "C"},
        )
    except (OSError, subprocess.SubprocessError) as exc:
        _anotar_o_prazo(argv, exc)
        return None
    finally:
        retrato_do_som.escreveu(argv)
    if proc.returncode != 0:
        return None
    _anotar_a_resposta(argv)
    return proc.stdout


def rodar_pactl(argv: list[str]) -> str | None:
    """Porta pública de :func:`_rodar`, para o ensaio perguntar ao servidor.

    O ensaio precisa LER o nó (``pactl list sinks``, ``get-default-sink``) para
    conferir o que de fato chegou lá. Ele podia montar o próprio ``subprocess``
    — e aí teria a própria política de idioma, de timeout e de ``shell``, que é
    como esta casa fabrica um segundo dono para a mesma pergunta. Uma porta é
    mais barata que uma segunda régua.
    """
    return _rodar(argv)


class SinkVirtualPipeWire:
    """O nó de saída de UM controle, publicado no PipeWire por ``pactl``.

    Molde: :class:`~integrations.dualsense_bt_audio.SourceVirtualPipeWire`, a
    irmã de ENTRADA, virada ao contrário. Ciclo de vida idêntico,
    ``load-module``/``unload-module``, e a mesma armadilha do ``wireplumber``
    parado do outro lado.

    **O nó não sabe o que é transporte, e é esse o contrato inteiro.** O nome
    vem do ``uniq``; o cabo, o rádio e o "não tem para onde ir" acontecem por
    baixo dele. É o mesmo contrato do gamepad virtual, que é o precedente que
    ela citou: o jogo escolhe um dispositivo, não um transporte.
    """

    def __init__(
        self,
        *,
        uniq: str,
        descricao: str | None = None,
        taxa_hz: int = TAXA_DO_ENCODER,
        canais: int = CANAIS_DO_ENCODER,
        runner: Callable[[list[str]], str | None] | None = None,
        rota: RotaDoNo | None = None,
        lugar: int | None = None,
    ) -> None:
        self.uniq = str(uniq)
        self.nome = nome_do_sink(uniq)
        self.descricao = descricao or descricao_do_alto_falante(uniq)
        #: O LUGAR à mesa (``hefesto.lugar``), do mesmo dono do assento que dá
        #: o N do rótulo, e lido no mesmo instante que ele.
        if lugar is None:
            from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
                numero_do_assento,
            )

            lugar = numero_do_assento(self.uniq)
        self.lugar = lugar
        self.taxa_hz = taxa_hz
        self.canais = canais
        self.runner = _com_o_recuo(runner or _rodar)
        #: Para onde este nó entrega, e a frase quando não entrega. ``None`` é
        #: *"ninguém resolveu a rota"* e vale como recusa — nunca como "entrega
        #: em algum lugar". Ver :meth:`iniciar`.
        self.rota = rota
        self._module_id: str | None = None
        #: Os ids dos ``module-loopback`` que ESTE nó carregou, na ordem em que
        #: subiram. Descarregados na ordem INVERSA, e só os que ele carregou:
        #: derrubar um loopback alheio é derrubar o som de outra pessoa.
        self._rotas: list[str] = []

    # -- ciclo de vida ----------------------------------------------------

    @property
    def module_id(self) -> str | None:
        """O id do módulo carregado, ou None se o nó não está de pé."""
        return self._module_id

    def iniciar(self) -> bool:
        """Carrega o ``module-null-sink`` E a rota dele. False = não deu.

        Recusa sem nome: um ``uniq`` ilegível não vira nó. Ausência é resposta.

        **O NÓ SOBE MESMO SEM ROTA, e é decisão DELA de 08/09/2026**
        (``D-0809-O-NO-DE-SOM-POR-CONTROLE-VIVE-SEMPRE``, palavra dela
        *"concordo com as 5"*): *"nó que some quebra o jogo que o escolheu"*. O
        que vai e volta é a ROTA, não o nó. **FATO SUBSTITUÍDO:** até 07/09 a
        casa escrevia o contrário — *"sem rota não se carrega módulo nenhum"*
        (a invariante 4 do plano da janela, que morava em
        ``app/audio_saida`` até 28/09/2026, e a régua
        ``tests/unit/test_o_no_de_som_nao_nasce_sumidouro.py``) — porque a
        decisão então valendo era a de 06/09, *"o nó vive só enquanto há
        controle"*, tomada por DELEGAÇÃO e declarada reversível numa frase. Ela
        reverteu. O que sobra da invariante 4, e continua de pé, é a metade que
        importa: **um nó sem rota tem de DIZER que não tem para onde ir** —
        :attr:`rota` carrega a frase, e quem a mostra é a tela.
        """
        if self._module_id is not None:
            return True
        if not self.nome:
            logger.info("som_sem_identidade", uniq=self.uniq)
            return False
        # Sem `pactl`, com o servidor em recuo, ou com a sondagem sem resposta: nada sai.
        if not _o_servidor_atende(self.runner, self.nome):
            return False
        saida = self.runner(
            [
                "pactl",
                "load-module",
                _MODULO_NULL_SINK,
                f"sink_name={self.nome}",
                "format=s16le",
                f"rate={self.taxa_hz}",
                f"channels={self.canais}",
                propriedades_do_sink(self.descricao, self.lugar),
            ]
        )
        linhas = [ln.strip() for ln in (saida or "").splitlines() if ln.strip()]
        if not linhas or not linhas[-1].isdigit():
            logger.warning("som_load_module_falhou", saida=(saida or "")[:200])
            return False
        self._module_id = linhas[-1]
        logger.info("som_sink_publicado", sink=self.nome, module_id=self._module_id)
        self._ligar_a_rota()
        return True

    def _ligar_a_rota(self) -> None:
        """Carrega os ``module-loopback`` desta rota. Silencioso quando não há.

        São até DOIS, e eles respondem a perguntas diferentes:

        * **a saída** — o monitor do nó para o alto-falante DAQUELE controle. É
          o que faz o som que entra no nó sair no plástico;
        * **a fonte «mix»** — o monitor da saída padrão do sistema PARA o nó. É
          o *«HDMI completo»* dela: o que a TV recebe, o controle recebe junto.
          Em ``sfx`` este segundo não existe, e o nó fica livre para a corrente
          que o jogo mandar — que é o padrão do cabo por decisão dela
          (``D-0809-NO-CABO-O-PADRAO-DO-SOM-E-SFX``).

        Um loopback que não sobe **não derruba o nó**: o nó publicado com o som
        do jogo mudo ainda é o dispositivo que o jogo escolheu, e derrubá-lo
        aqui traria de volta exatamente o defeito que ele existe para matar.
        """
        rota = self.rota
        if rota is None or not rota.tem_rota:
            return
        for argv in _enquanto_o_servidor_atende(argv_das_rotas(self.nome, rota)):
            saida = self.runner(list(argv))
            linhas = [ln.strip() for ln in (saida or "").splitlines() if ln.strip()]
            if not linhas or not linhas[-1].isdigit():
                logger.info("som_rota_nao_subiu", sink=self.nome, argv=" ".join(argv))
                continue
            self._rotas.append(linhas[-1])
            logger.info("som_rota_ligada", sink=self.nome, module_id=linhas[-1])

    def religar(self, rota: RotaDoNo | None) -> bool:
        """Troca a ROTA deste nó **sem tirar o nó do lugar**. ``True`` = mexeu.

        É ``D-0809-O-NO-DE-SOM-POR-CONTROLE-VIVE-SEMPRE`` escrita em código:
        *"o que vai e volta é a ROTA, e o nó fica"*. O ``module-null-sink`` não
        é tocado — ele guarda o nome, o id e o lugar na lista de saída dela —,
        e o que desce e sobe são os ``module-loopback``.

        **POR QUE NÃO DERRUBAR E REFAZER O NÓ**, que seria uma linha mais
        curta: o jogo escolheu ``hefesto_som_<hex6>``. Tirá-lo do servidor por
        um instante é tirar o dispositivo debaixo dele — o defeito que este
        módulo inteiro existe para matar. Quem chama isto é a varredura, de 5
        em 5 s; um nó que renasce a cada varredura é pior que a escolha presa
        que este método existe para soltar.

        **A COMPARAÇÃO É POR :func:`assinatura_da_rota`**, e o que ela deixa de
        fora é metade do valor — leia lá. Rota de assinatura igual não mexe em
        nada, e é por isso que a varredura pode chamar isto sempre.

        Com o nó ainda no chão a rota só é GUARDADA: :meth:`iniciar` a liga
        quando ele subir, e carregar um ``module-loopback`` para um sink que
        não existe é o ``paplay --device=`` que esta casa já pagou.
        """
        if rota is None or assinatura_da_rota(rota) == assinatura_da_rota(self.rota):
            return False
        if self._module_id is None:
            self.rota = rota
            return False
        anterior = self.rota
        # A rota velha cai ANTES da nova subir, e só a que ESTE nó carregou —
        # a mesma regra de `parar`. Deixar as duas de pé somaria o mix ao mix.
        for module_id in reversed(self._rotas):
            self.runner(["pactl", "unload-module", module_id])
        self._rotas.clear()
        self.rota = rota
        logger.info(
            "som_rota_religada",
            sink=self.nome,
            de=(anterior.fonte if anterior is not None else "?"),
            para=rota.fonte,
            por_onde=rota.por_onde,
        )
        self._ligar_a_rota()
        return True

    def parar(self) -> None:
        """Descarrega a rota e o módulo, nessa ordem. Idempotente.

        **A rota cai ANTES do nó**, e não é estética: um ``module-loopback``
        cuja ponta some é um módulo órfão no servidor de áudio dela, e foi
        assim que 52 sinks fantasma entraram no PipeWire dela em 07/09.
        """
        for module_id in reversed(self._rotas):
            self.runner(["pactl", "unload-module", module_id])
        self._rotas.clear()
        if self._module_id is None:
            return
        self.runner(["pactl", "unload-module", self._module_id])
        logger.info("som_sink_removido", sink=self.nome)
        self._module_id = None

    # -- leitura ----------------------------------------------------------

    def estado(self) -> str | None:
        """``RUNNING`` / ``IDLE`` / ``SUSPENDED`` do nó, PERGUNTADO ao servidor.

        None = não deu para saber. **"Não sei" não é "ninguém está tocando"**,
        e quem chama trata os dois diferente.

        Lê, nunca lembra: o estado tem UM dono — o servidor de som —, e guardar
        aqui o que se pediu como se fosse o que está valendo é o hábito que já
        fez esta tela parecer mentirosa quando ela nunca mentiu.
        """
        if self._module_id is None or _o_recuo().mudo():
            return None
        saida = self.runner(["pactl", "list", "sinks", "short"])
        for linha in (saida or "").splitlines():
            campos = linha.split("\t")
            if len(campos) > _COLUNA_DO_ESTADO and campos[1].strip() == self.nome:
                return campos[_COLUNA_DO_ESTADO].strip()
        return None

    def monitor(self) -> str:
        """O nome do monitor deste nó — de onde o PCM é lido."""
        return f"{self.nome}.monitor" if self.nome else ""

    def __enter__(self) -> SinkVirtualPipeWire:
        self.iniciar()
        return self

    def __exit__(self, *_exc: object) -> None:
        self.parar()


#: A quinta coluna de ``pactl list sinks short``, separada por TAB. Medido do
#: lado da entrada e vale igual aqui: o campo de formato tem ESPAÇOS dentro
#: (``s16le 2ch 48000Hz``), então quebrar a linha por espaço em branco devolve
#: ``2ch`` no lugar do estado.
_COLUNA_DO_ESTADO = 4


# ---------------------------------------------------------------------------
# A BOMBA — o que faltava entre o nó e o fio, e ela não afirma som nenhum
# ---------------------------------------------------------------------------

#: Quantos quadros Opus um report do arranjo escolhido carrega vezes 10 ms.
#: Não é constante: sai do arranjo (`Arranjo.quadros_de_audio`), porque os dois
#: candidatos carregam dois quadros e um terceiro arranjo poderia carregar
#: outro número. Fica aqui só como nome do que a conta significa.
MS_POR_QUADRO = 10

#: O nibble de sequência do envelope de rádio dá a volta em 16. **Ele não é
#: enfeite**, e o preço de errar já foi pago nesta casa por escrito
#: (`core/backend_pydualsense.writeReport`): *"o firmware descarta o report
#: fora de sequência e o log diz 'escrito'"*. Um fluxo de áudio escreve ~100
#: reports por segundo — sem rotação, do segundo em diante todos repetiriam o
#: mesmo `seq` e o aparelho jogaria fora tudo menos o primeiro, com o nosso
#: lado contando 100 "escritas aceitas" por segundo.
VOLTA_DA_SEQUENCIA = 16

#: Tocadores de leitura crua do monitor de um nó, na ordem de preferência, com
#: o modelo de argumentos. Os dois entregam **s16le** em `stdout`, na taxa e
#: nos canais que o chamador pede (`--rate`, `--channels`): o PipeWire converte
#: no próprio fluxo, e nenhuma conversão nossa fica no meio. A taxa é a do
#: PAPEL (:func:`taxa_da_fonte`): 45 000 Hz para o som, que o aparelho toca a
#: 480 amostras por 10,667 ms, e 48 kHz para a háptica.
#:
#: `pw-record` primeiro por ser o nativo do PipeWire (o `parec` passa pela
#: camada de compatibilidade Pulse e já mordeu esta casa uma vez, no
#: `sink_properties` cortado no espaço).
#:
#: **O `--raw` DO `pw-record` É O QUE FAZ O `stdout` SER SÓ PCM** — 02/10/2026,
#: a queixa dela de 01/10 (*háptica por áudio não funcionou no BT*). Sem ele, o
#: `pw-record` escreve um cabeçalho AU de 24 bytes antes do PCM. Medido num
#: PipeWire 1.6.8 privado (o mesmo binário da máquina dela, sem tocar no
#: servidor dela): `64 6e 73 2e 18 00 00 00 ff ff ff ff 03 00 00 00 80 bb 00 00
#: 04 00 00 00`, 11 bytes não nulos, e o PCM depois dele; com `--raw`, o PCM
#: começa no byte 0. Cada gravador novo entregava esses bytes como o primeiro
#: bloco do monitor, e o :data:`OUVIDO` os ouvia como SINAL por um segundo
#: inteiro. A ponte que subia em háptica dava o alto-falante por tocando, e
#: descia em 10 a 18 ms: no modo Xbox o rumble voltava aos motores do HID, sem
#: o ganho da háptica; com o jogo mandando háptica, a ponte alternava entre o
#: som e a háptica a cada segundo, sem um bloco háptico no ar.
GRAVADORES_DO_MONITOR: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "pw-record",
        ("--raw", "--target={fonte}", "--rate={taxa}", "--channels={canais}",
         "--format=s16", "--latency={latencia_ms}ms", "-P", "node.name={rotulo}",
         "-"),
    ),
    (
        "parec",
        ("--device={fonte}", "--rate={taxa}", "--channels={canais}",
         "--format=s16le", "--raw", "--latency-msec={latencia_ms}",
         "--client-name={rotulo}"),
    ),
)

#: A LATÊNCIA QUE SE PEDE AO GRAVADOR DO MONITOR — medida em 18/09/2026, com os
#: três controles no rádio e o tom tocando num nó só, pelas escritas do daemon:
#:
#:     parec sem --latency-msec  → o som sai no rádio 1,79 a 2,04 s depois do jogo
#:
#: É o fragmento padrão do `parec` (quase dois segundos), o mesmo que a casa
#: mediu no microfone em 06/09 (`canal_do_microfone._LATENCIA_DO_ALIMENTADOR_MS`).
#: Num jogo, o tiro soava dois segundos depois do tiro, e a vibração por áudio
#: passa por esta mesma tabela. O `pw-record` nasce com 100 ms, e o número vai
#: explícito nos dois para que o caminho escolhido não mude o atraso.
LATENCIA_DO_GRAVADOR_MS = 40


def serial_do_no(nome: str) -> int | None:
    """O ``object.serial`` do nó chamado ``nome``, ou ``None``.

    SOM-ECO-02 (16/09/2026) — e é o número que faz o ``pw-record`` acertar o
    alvo. O ``object.serial`` é o mesmo índice que o ``pactl`` publica na
    coluna 1 de ``list sinks short``: medido nesta máquina, o sink
    ``hefesto_som_…`` tem ``id=46`` e ``object.serial=75833``, e é o 75833 que
    o ``pactl`` mostra. **O ``id`` NÃO serve** — ver a tabela em
    :func:`argv_do_gravador`.

    Aceita o nome do SINK ou o do monitor dele (``<sink>.monitor``): o serial é
    o do sink nos dois casos, e o ``pw-record`` mirado nele entrega o monitor.

    Best-effort e silenciosa: sem ``pactl``, com o servidor em recuo ou com o nó
    ausente, devolve ``None`` — e o chamador cai no gravador que acerta pelo
    NOME. Ausência aqui nunca vira "use a fonte padrão".

    Pelo :func:`_rodar` do módulo desde 28/09/2026: um `subprocess` próprio
    aqui era o único leitor do módulo que não passava pelo retrato do som.
    """
    if not nome:
        return None
    alvo = nome[: -len(".monitor")] if nome.endswith(".monitor") else nome
    saida = _rodar(["pactl", "list", "sinks", "short"])
    if saida is None:
        return None
    for linha in saida.splitlines():
        campos = linha.split("\t")
        if len(campos) >= 2 and campos[1] == alvo:
            try:
                return int(campos[0])
            except ValueError:
                return None
    return None


def o_servidor_e_o_pipewire(
    runner: Callable[[list[str]], str | None] | None = None,
) -> bool:
    """Quem responde ao ``pactl`` é o ``pipewire-pulse``? ``False`` se não sei.

    INSTALL-UNIVERSAL (18/09/2026). :func:`serial_do_no` lê o índice da coluna 1
    do ``pactl`` e o entrega ao ``pw-record`` como ``object.serial`` — o que só
    é verdade no ``pipewire-pulse``. Numa máquina com PulseAudio no som e o
    PipeWire rodando ao lado para a tela, com o ``pw-record`` instalado (arranjo
    plausível de distro LTS; NÃO medido nesta casa), o índice do PulseAudio
    mira um nó qualquer do grafo do PipeWire, ou nenhum — e alvo que não
    resolve cai na fonte PADRÃO, que é a forma exata do eco da SOM-ECO-02. Ali
    o ``parec`` acerta pelo nome.

    Pergunta em ``LC_ALL=C`` (o :func:`rodar_pactl` garante): a chave
    ``Server Name`` é traduzida. Sem resposta é ``False``, e o ``parec`` assume.
    """
    correr: Any = runner or rodar_pactl
    for linha in (correr(["pactl", "info"]) or "").splitlines():
        chave, _, valor = linha.partition(":")
        if chave.strip() == "Server Name":
            return "pipewire" in valor.lower()
    return False


def rotulo_do_gravador(*, uniq: str, papel: str = "som") -> str:
    """O nome que damos ao NOSSO nó de gravação. Único por controle E POR PAPEL.

    **O `id_do_no` SAIU DA ASSINATURA em 20/09/2026, e ele era o defeito.**
    A redação anterior recebia o nome do nó e fazia
    ``id_do_no.rsplit("_", 1)[-1]`` — regra escrita quando o único nome que
    passava por aqui era ``hefesto_som_<hex6>``, onde o último pedaço É o
    hex6. Dois dias depois a ponte da háptica começou a mandar pela mesma
    porta o nome do ENDPOINT, que termina em ``...HiFi__Speaker__sink``: o
    último pedaço virou literalmente ``sink``, e os três controles do rádio
    passaram a publicar o MESMO ``node.name`` — ``hefesto-ponte-sink``.

    O preço foi medido no aparelho, com o FICTICIO03 aberto e a mesa de quatro:
    a conferência desta mesma casa junta todo nó com aquele nome, devolve o
    Link do mais velho, vê "nó errado" e mata o gravador certo. Em 4 min 37 s,
    **270 execuções por controle** — e só o primeiro a subir vibrou, porque no
    instante em que ELE foi conferido ainda não havia Link e a resposta foi
    "não sei", que passa. A mão dela leu isso como *"só mandou pro player 3"*.

    **Por isso o dono agora é o `uniq`, e não o texto do nome.** É a regra
    desta casa — *quando um valor tem dono, pergunte ao dono* —, e a mesma
    que o `casar-no-com-controle-por-rotulo-e-cura-errada` já cobrava. O
    ``papel`` separa os dois gravadores do MESMO controle: a ponte do rádio
    sobe um para o som e outro para a háptica, e sem ele os dois colidiriam
    pelo mesmo caminho que acabou de custar a vibração de dois controles.

    SOM-ECO-02 — ele existe para a conferência ter por onde pegar. O PipeWire
    **não expõe o PID** do processo (medido: `application.process.id` vem
    `None` para o `pw-record`, e nenhuma outra chave do `pw-dump` carrega o
    número), então casar o gravador pelo processo é impossível por esse
    caminho. Casar pelo NOME DO BINÁRIO seria pior: numa mesa de quatro há um
    `pw-record` por controle, e a conferência devolveria o alvo do vizinho — a
    mesma família do `casar-no-com-controle-por-rotulo-e-cura-errada`.

    Então o identificador é NOSSO, e carrega o nó do controle: um rótulo por
    peça, que o `pw-dump` devolve em `node.name`. Medido nos dois gravadores —
    `pw-record -P node.name=…` e `parec --client-name=…` publicam o mesmo nome.
    """
    from hefesto_dualsense4unix.integrations.endpoint_de_haptica import (
        marca_do_controle,
    )

    marca = marca_do_controle(uniq)
    # AUSÊNCIA É RESPOSTA: sem `uniq` não há identidade, e devolver um nome
    # genérico recriaria a colisão que esta função existe para matar. O
    # chamador trata o vazio como "não subo gravador".
    if not marca:
        return ""
    return f"hefesto-ponte-{marca}-{papel}"


def argv_do_gravador(
    fonte: str,
    *,
    taxa: int = TAXA_DO_ENCODER,
    canais: int = CANAIS_DO_ENCODER,
    rotulo: str = "hefesto-ponte",
    propriedades: Sequence[str] = (),
) -> list[str]:
    """O comando que lê PCM cru do monitor de um nó. `[]` se não há tocador.

    ``propriedades`` são ``chave=valor`` a mais para o nó do gravador (o
    ``-P`` do ``pw-record``, o ``--property`` do ``parec``). Quem as usa é o
    ouvido da placa do cabo (:data:`RECUO_PROIBIDO_DO_OUVIDO`); a ponte segue
    sem nenhuma.

    A fonte vai como ARGUMENTO próprio e nunca por texto de comando (nada de
    ``shell=True``, invariante do projeto), e ela vai **explícita e não
    vazia**: `--target=` vazio no `pw-record` cai na fonte padrão do sistema, e
    o instrumento leria o som da máquina inteira achando que lia o do nó.

    **A GUARDA ACIMA COBRIA O CASO ERRADO — SOM-ECO-02, 16/09/2026.**

    ``if not fonte`` pega a string VAZIA. Não pega o nome que o PipeWire **não
    resolve para um nó ativo** — e o resultado é o mesmo, sem aviso nenhum.
    Medido nesta máquina, com o sink do controle em ``suspended`` (que é o
    estado normal quando ninguém está tocando som):

        pw-record --target=hefesto_som_…       -> hefesto_mic_…:capture_MONO
        pw-record --target=hefesto_som_….monitor -> hefesto_mic_…:capture_MONO
        pw-record --target=46      (o `id`)    -> hefesto_mic_…:capture_MONO
        pw-record --target=75833   (o serial)  -> hefesto_som_…:monitor_FL   OK
        parec     --device=hefesto_som_….monitor -> hefesto_som_…:monitor_FL OK

    **O QUE ISSO CUSTOU A ELA:** a fonte padrão desta máquina é o microfone do
    controle, então a ponte de som pelo rádio vinha lendo a VOZ DELA e mandando
    ao alto-falante do próprio controle. Era o eco que ela relatou — *"o que eu
    falo a caixa de som repete e dá eco"* —, com o atraso da ida e volta pela
    ponte. E era por isso que no CABO não havia eco: no cabo não existe esta
    ponte. O ``ECHO_CANCEL`` do firmware (`SOM-ECO-01`, hoje de manhã) cancelava
    só o SEGUNDO salto — o que saía do alto-falante e reentrava no microfone —,
    e por isso ela mediu *"melhorou mas ainda existe"*.

    A cura é o ARGUMENTO, não o programa: o ``pw-record`` continua sendo o
    primeiro (é o nativo do PipeWire), agora mirado pelo ``object.serial``. Sem
    serial, o ``parec`` assume — ele acerta pelo nome, e um gravador que acerta
    vale mais que a preferência por qual camada ele usa.

    **Isto NÃO basta sozinho**, e a outra metade está em
    :func:`conferir_o_alvo_do_gravador`: o serial é resolvido antes de o
    processo subir, e o nó pode sumir no meio. Pedir sem conferir o que veio é a
    mesma forma do defeito que esta função acabou de curar.
    """
    if not fonte:
        return []
    for binario, modelo in GRAVADORES_DO_MONITOR:
        if shutil.which(binario) is None:
            continue
        # `pw-record` SÓ com o serial; sem ele, deixa o `parec` assumir. E o
        # serial SÓ quando quem responde ao `pactl` é o `pipewire-pulse`: o
        # índice do `pactl` é o `object.serial` do PipeWire ali e em nenhum
        # outro lugar — ver :func:`o_servidor_e_o_pipewire`.
        if binario == "pw-record":
            serial = serial_do_no(fonte) if o_servidor_e_o_pipewire() else None
            if serial is None:
                continue
            argv = [binario, *(m.format(fonte=str(serial), taxa=taxa,
                                        canais=canais, rotulo=rotulo,
                                        latencia_ms=LATENCIA_DO_GRAVADOR_MS)
                               for m in modelo)]
            if propriedades:
                # O `-P` é UM texto de propriedades: as nossas vão junto do nome.
                indice = argv.index(f"node.name={rotulo}")
                argv[indice] = " ".join((argv[indice], *propriedades))
            return argv
        return [binario, *(m.format(fonte=fonte, taxa=taxa, canais=canais,
                                    rotulo=rotulo,
                                    latencia_ms=LATENCIA_DO_GRAVADOR_MS)
                           for m in modelo),
                *(f"--property={p}" for p in propriedades)]
    return []


def conferir_o_alvo_do_gravador(rotulo: str) -> str | None:
    """A que nó de ORIGEM o gravador chamado `rotulo` se ligou. ``None``=não sei.

    SOM-ECO-02, a metade que morde. O :func:`argv_do_gravador` resolve o
    ``object.serial`` ANTES de o processo subir, e entre resolver e conectar o
    nó pode sumir, mudar de serial ou nascer outro com o mesmo nome. Quando o
    alvo não resolve, o PipeWire liga o gravador à FONTE PADRÃO **sem erro
    nenhum** — e a fonte padrão da máquina dela é o microfone do controle. Foi
    assim que a ponte passou a mandar a voz dela ao alto-falante do próprio
    controle. **Pedir sem conferir o que veio é a forma exata do defeito que
    esta cura desfaz.**

    O casamento é pelo `rotulo` que NÓS demos ao nó (ver
    :func:`rotulo_do_gravador`), porque o PipeWire não expõe o PID e o nome do
    binário se repete por controle.

    A ligação sai do `Link`, e os campos vêm do ``info`` e não do ``props`` —
    medido no `pw-dump` desta máquina: um Link traz ``input-node-id`` e
    ``output-node-id`` prontos, e ler pelas PORTAS custaria um segundo
    cruzamento para chegar ao mesmo lugar.

    ``None`` nunca quer dizer "está certo": sem ``pw-dump``, com ele em recuo ou
    com a saída ilegível, quem chama trata como **não conferido** e diz isso no
    journal. Derrubar a ponte por não ter conseguido OLHAR trocaria um defeito
    raro por um mudo garantido.
    """
    if not rotulo:
        return None
    try:
        proc = subprocess.run(
            ["pw-dump"], capture_output=True, text=True, timeout=3.0, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if getattr(proc, "returncode", 1) != 0:
        return None
    try:
        objetos = json.loads(proc.stdout or "[]")
    except (ValueError, TypeError):
        return None

    nomes: dict[int, str] = {}
    meus: set[int] = set()
    for o in objetos:
        if o.get("type") != "PipeWire:Interface:Node":
            continue
        props = (o.get("info") or {}).get("props") or {}
        nome = str(props.get("node.name") or "")
        ident = o.get("id")
        if not isinstance(ident, int):
            continue
        nomes[ident] = nome
        if nome == rotulo:
            meus.add(ident)
    if not meus:
        return None

    for o in objetos:
        if o.get("type") != "PipeWire:Interface:Link":
            continue
        info = o.get("info") or {}
        if info.get("input-node-id") in meus:
            origem = info.get("output-node-id")
            if isinstance(origem, int):
                return nomes.get(origem) or None
    return None


#: OS ERRNOS QUE DIZEM «A FILA ESTÁ CHEIA AGORA» — RADIO-AFOGADO-02,
#: 22/09/2026, e eles só chegam num kernel que tem voz.
#:
#: O `uhid.ko` de fábrica descarta CALADO: `uhid_queue()` é `void`, faz
#: `kfree(ev)` com um `hid_warn` e `uhid_hid_output_raw()` devolve `count`
#: assim mesmo. Medido nesta máquina em 22/09: 80 escritas, 80 «sucessos», 53
#: descartes no diário do kernel — e o produto sem um único sinal.
#:
#: Com o patch de contrapressão (`uhid_queue` devolvendo `-EAGAIN` e
#: `uhid_hid_output_raw` propagando), a mesma prova dá 29 aceitas e 51
#: recusadas. Aí o `os.write` levanta `BlockingIOError`, e é ESTE conjunto que
#: o separa de *"o aparelho sumiu"*.
#:
#: **Ceder não custa ar.** A escrita recusada não põe um byte no rádio — é
#: exatamente o freio que faltava, e por isso ceder é seguir, não desistir.
FILA_CHEIA_DO_KERNEL: frozenset[int] = frozenset(
    {_errno.EAGAIN, _errno.EWOULDBLOCK, _errno.ENOBUFS}
)

#: O TETO DE CEDER — GOVERNADOR-DO-RADIO-01, 23/09/2026. Ceder por mais que
#: isto, SEM UMA escrita aceita no meio, não é congestão: é consumidor parado
#: (o `bluetoothd` que não drena o `/dev/uhid`, a família 2B). Sem o teto a
#: bomba cedia PARA SEMPRE sobre um aparelho mudo, lendo parada como engasgo —
#: a ressalva do estudo de 23/09 à RADIO-AFOGADO-02. Passado o teto, a ponte
#: cai com o motivo dito, e a ponte sob demanda a religa quando houver som.
#:
#: O MESMO número vale para o governador (`daemon/subsystems/
#: governador_do_radio.py`), que cede NA FONTE: a física é uma só.
TETO_DE_CEDER_S = 2.0

#: O motivo da ponte que caiu pelo teto — o que a tela e o diário dizem.
MOTIVO_FILA_PARADA = "o Bluetooth não drena o adaptador deste controle"


@dataclass
class ContagemDaBomba:
    """O que a bomba mediu. **Nenhum destes números é "saiu som".**

    A distinção que dá nome ao campo mais importante está no mapa
    (``audio.saida_dedicada.payload_do_degrau@dualsense``) e é a razão de este
    dataclass existir em vez de um contador solto:

        ``os.write()`` num hidraw devolve sucesso quando o **KERNEL** aceita a
        entrega; ele NÃO espera veredito do firmware. Em 15/08 o kernel aceitou
        até um pacote de tamanho errado que era o controle negativo.

    Por isso o campo se chama :attr:`escritas_aceitas_pelo_kernel`, e não
    "reports entregues": quem lê o relatório tem de tropeçar na ressalva antes
    de conseguir citar o número.
    """

    pcm_lido: int = 0
    pcm_curto: int = 0
    quadros_opus: int = 0
    quadros_recusados: int = 0
    reports_montados: int = 0
    escritas_aceitas_pelo_kernel: int = 0
    escritas_recusadas: int = 0
    #: Quadros que a FILA DO KERNEL recusou por estar cheia — e que por isso
    #: não custaram um byte de ar. Ver :data:`FILA_CHEIA_DO_KERNEL`. Ele fica
    #: em ZERO com o `uhid` de fábrica, que descarta calado: o número só
    #: existe onde o kernel tem voz.
    quadros_cedidos_por_fila_cheia: int = 0
    #: Quadros que o GOVERNADOR mandou ceder NA FONTE, antes da fila do
    #: kernel, porque o adaptador não estava escoando (GOVERNADOR-DO-RADIO-01).
    #: Separado do de cima: aquele é o kernel dizendo «cheia»; este é o
    #: contador do adaptador dizendo «não saiu».
    quadros_cedidos_ao_governador: int = 0
    bytes_escritos: int = 0
    segundos: float = 0.0
    #: Blocos hápticos montados, e quantos deles saíram MUDOS (todas as
    #: amostras em zero). A distinção é o que separa *"a ponte não roda"* de
    #: *"o jogo não mandou vibração"* — os dois se leem como "não vibrou".
    blocos_hapticos: int = 0
    hapticos_mudos: int = 0
    #: O maior valor absoluto que já foi para um motor, em int8 (0..127).
    pico_haptico: int = 0
    #: Reports LIDOS e não mandados: silêncio exato nos canais que o arranjo
    #: leva (A-HAPTICA-DO-RADIO-OBEDECE-AO-SINAL-DO-JOGO-01). É o número do
    #: rádio livre — no menu de um jogo, ele cresce e os montados não.
    reports_calados: int = 0

    @property
    def reports_por_segundo(self) -> float:
        """A cadência REAL, medida — não a nominal de 100 Hz do encoder."""
        return (self.reports_montados / self.segundos) if self.segundos > 0 else 0.0

    @property
    def bytes_por_segundo(self) -> float:
        """A banda que este arranjo pede do rádio. É o número do D5 dela."""
        return (self.bytes_escritos / self.segundos) if self.segundos > 0 else 0.0

    def linhas(self) -> list[str]:
        """O relatório, com a ressalva colada no número que ela protege."""
        return [
            f"  PCM lido do nó ............. {self.pcm_lido} B",
            f"  leituras curtas (completadas com silêncio) {self.pcm_curto}",
            f"  quadros Opus ............... {self.quadros_opus}",
            f"  quadros que o encoder recusou {self.quadros_recusados}",
            f"  blocos hápticos ............ {self.blocos_hapticos}"
            f" ({self.hapticos_mudos} mudos, pico {self.pico_haptico}/127)",
            f"  reports montados ........... {self.reports_montados}"
            f"  ({self.reports_por_segundo:.1f}/s)",
            f"  calados por silêncio ....... {self.reports_calados}",
            f"  escritas ACEITAS PELO KERNEL {self.escritas_aceitas_pelo_kernel}",
            f"  escritas recusadas ......... {self.escritas_recusadas}",
            f"  bytes no fio ............... {self.bytes_escritos} B"
            f"  ({self.bytes_por_segundo / 1024:.1f} KiB/s)",
            "  ATENÇÃO: 'aceitas pelo kernel' NÃO é 'o firmware obedeceu', e",
            "  nada aqui é medição de som. Quem mede som é a orelha dela.",
        ]


class BombaDeSomPeloRadio:
    """Do monitor do nó ao fio: lê PCM, codifica, monta o degrau e escreve.

    **É a peça que faltava entre as duas metades que já existiam.** O encoder
    (:class:`CodificadorOpus`) e o nó (:class:`SinkVirtualPipeWire`) nasceram
    na SOM-QUE-SAI-01 de 06/09; o arranjo (:class:`Arranjo`) monta o report.
    Ninguém, até aqui, ligava os três em regime — e sem isso o nó publicado é
    um sumidouro, que é o defeito que
    ``tests/unit/test_o_no_de_som_nao_nasce_sumidouro.py`` trava.

    O QUE ELA **NÃO** DECIDE, e a lista é o valor de ler isto
    ---------------------------------------------------------
    * **não escolhe o arranjo.** Ele é argumento obrigatório. As duas fontes
      publicadas divergem sobre onde o áudio mora dentro do ``0x39``, e uma
      delas cita a outra — escolher aqui seria inventar o caminho. Quem escolhe
      é a orelha dela, no ensaio de bancada;
    * **não escolhe o degrau para regime.** O degrau sai do arranjo. A decisão
      dela (``D-0609-O-NO-DE-SOM-VIVE-COM-O-CONTROLE``) é *só depois do D5*,
      com o número de banda na mesa — e :attr:`ContagemDaBomba.bytes_por_segundo`
      é justamente esse número, que é para o que ela serve;
    * **não afirma que saiu som.** Ver :class:`ContagemDaBomba`.

    E ELA NASCE SECA (``seco=True``), que é o padrão
    ------------------------------------------------
    Seca, ela faz a conta inteira — lê, codifica, monta, conta — e **não
    escreve um byte no aparelho**. É o modo em que a bomba pode ser medida com
    ela na bancada sem que nada saia no fio, e é o modo em que a suíte roda.
    Molhar exige um `escritor` explícito de quem chama: sem ele, mesmo
    ``seco=False`` não escreve, porque não há para onde.
    """

    def __init__(
        self,
        *,
        arranjo: Arranjo,
        fonte: Callable[[int], bytes],
        escritor: Callable[[bytes], int] | None = None,
        codificador: Any = None,
        tag_audio: int = BLOCO_SPEAKER,
        seco: bool = True,
        common: bytes | None = None,
        com_microfone: bool | Callable[[], bool] = False,
        fonte_haptica: Callable[[int], bytes] | None = None,
        conversor: Any = None,
        vaga: Any = None,
        relogio: Callable[[], float] | None = None,
        so_com_sinal: bool = False,
        ganho_da_haptica: float | Callable[[], float] = 1.0,
    ) -> None:
        # O `common` É OBRIGATÓRIO PARA O CORPO QUE O PRESERVA — 08/09/2026.
        #
        # Sem ele o ramo `common_preservado` de `Arranjo.montar` caía no
        # `bytes(COMMON_LEN)` do valor omitido e o corpo saía com 47 ZEROS,
        # medido. Um `common` zerado tem os bits de validação apagados, logo
        # não pede rota, não pede volume e não pede pré-amp — e o mapa diz que
        # por rádio o kernel não escreve nenhum dos três. O corpo ia ao fio
        # pedindo NADA, num ensaio cujo desfecho é a orelha dela.
        #
        # Recusar é a regra da casa: *ausência é resposta*. Deixar o padrão
        # zerado passar seria um instrumento dando VERMELHO sobre nada — a
        # mesma família dos que dão verde, com o sinal trocado, e mais cara,
        # porque quem paga é a orelha dela numa passada que não mediu nada.
        if arranjo.common_preservado and common is None:
            raise ValueError(
                f"o arranjo {arranjo.nome!r} preserva o `common` em [3..49] e "
                "a bomba não recebeu nenhum — um `common` zerado não pede rota, "
                "volume nem pré-amp, e o corpo iria ao fio pedindo NADA. Passe "
                "`common=alto_falante_bt.common_de_audio()`"
            )
        if common is not None and len(common) != COMMON_LEN:
            raise ValueError(
                f"o `common` tem de ter {COMMON_LEN} B medidos, veio com {len(common)}"
            )
        self.arranjo = arranjo
        self.fonte = fonte
        self.escritor = escritor
        self.tag_audio = tag_audio
        self.seco = bool(seco) or escritor is None
        #: O envelope de [3..49]. `None` = o arranjo não o preserva e o corpo
        #: dele põe a tag do AudioControl no byte [2].
        self.common = common
        self._codificador = codificador
        #: Está cedendo quadros à fila cheia do kernel AGORA? Lembrado só para
        #: o aviso sair na BORDA — a 93,75 escritas por segundo, um aviso por
        #: quadro seria a enxurrada de volta, no journal em vez de no rádio.
        self._cedendo = False
        #: Desde quando a fila cheia cede SEM uma escrita aceita no meio — o
        #: relógio do :data:`TETO_DE_CEDER_S`. `None` fora de uma rajada.
        self._cedendo_desde: float | None = None
        self._relogio = relogio or time.monotonic
        #: A VAGA do governador (`daemon/subsystems/governador_do_radio.Vaga`),
        #: quando a ponte subiu por ele. Ela diz se é para ceder NA FONTE, e
        #: conta as escritas aceitas — o lado «nosso» do déficit. `None` = sem
        #: governador (o ensaio de bancada), e a bomba escreve como sempre.
        self.vaga = vaga
        #: A ponte caiu pelo teto: o adaptador parou de drenar. Quem lê é a
        #: ponte, para dizer o motivo certo em vez de «escrita recusada».
        self.fila_parada = False
        self._seq = 0
        #: QUADROS de áudio já mandados — não reports. O `[10]` do `0x35` conta
        #: quadros, e um arranjo de dois quadros avança de dois em dois.
        self._quadros_mandados = 0
        #: O bit 0 dos enables. Ligado, o microfone entra no MESMO report que
        #: leva o som — medido em 10/09/2026.
        #:
        #: **ELE É PERGUNTADO A CADA REPORT, e não congelado na construção** —
        #: 10/09/2026, queixa dela. Um `bool` fixo aqui vale para sempre, e o
        #: estado do microfone muda ENQUANTO a ponte está de pé: ela aperta o
        #: botão, e daí em diante todo report do som contradiz o gesto. Com
        #: 93,75 reports por segundo, um `0xFE` congelado é o microfone sendo
        #: desligado noventa e três vezes por segundo.
        self.com_microfone = com_microfone
        #: A fonte do PCM da HÁPTICA — o monitor do endpoint de quatro canais
        #: que o jogo abre. Separada da fonte do som de propósito: são dois
        #: nós diferentes, com donos diferentes (a saída da máquina para o
        #: controle CONTRA o alto-falante que o JOGO enxerga).
        self.fonte_haptica = fonte_haptica
        #: O conversor 48 kHz/4 canais → bloco de 64 B. Preguiçoso: uma bomba
        #: montada e nunca rodada não precisa dele.
        self._conversor = conversor
        #: O GANHO DA HÁPTICA DESTE CONTROLE (O-GANHO-DA-HAPTICA-TEM-DONO-01),
        #: em fator linear, aplicado no conversor antes do int8. Um chamável é
        #: perguntado a cada bloco, como o microfone: o arraste dela vale já.
        self.ganho_da_haptica = ganho_da_haptica
        self._blocos: list[bytes] = []
        #: O RÁDIO SÓ LEVA O QUE TEM SINAL — A-HAPTICA-DO-RADIO-OBEDECE-AO-
        #: SINAL-DO-JOGO-01, 28/09/2026. Ligado, o report de silêncio exato nos
        #: canais que o arranjo leva não é montado nem escrito; depois do
        #: último com sinal vai UM de silêncio, e o rádio fica livre. Quem liga
        #: é a :class:`PonteDeSomPorRadio` do produto; a bomba nasce desligada
        #: porque o ensaio de bancada manda exatamente o que pediu, silêncio
        #: inclusive. Ver :meth:`_vale_mandar`.
        self.so_com_sinal = bool(so_com_sinal)
        #: O último report MANDADO levou sinal? É o que faz o silêncio seguinte
        #: ir ao rádio uma vez, e só uma.
        self._mandou_sinal = False
        #: Desde quando o rádio está calado por silêncio COM a fila cedendo:
        #: o relógio do :data:`TETO_DE_CEDER_S` para aí e volta a andar na
        #: próxima tentativa (:meth:`escrever`). `None` fora de uma pausa.
        self._calado_desde: float | None = None
        self.contagem = ContagemDaBomba()

    # -- a conta ----------------------------------------------------------

    def quer_o_microfone(self) -> bool:
        """O bit 0 dos enables DESTE report. Nunca levanta.

        Aceita as duas formas de :attr:`com_microfone` — o `bool` de quem já
        sabe, e o chamável de quem PERGUNTA a cada report. O segundo é o do
        produto: quem responde é o subsystem do microfone, e a resposta muda
        no meio da ponte.

        Uma exceção aqui não pode calar o som: quem chama está no laço de
        envio, a 93,75 reports por segundo, e um oráculo que explodiu é um
        *"não sei"* — que vale `False`, o estado em que o aparelho já estava.
        """
        quer = self.com_microfone
        if not callable(quer):
            return bool(quer)
        try:
            return bool(quer())
        except Exception:  # pragma: no cover - defensivo
            logger.debug("som_radio_oraculo_do_mic_ilegivel", exc_info=True)
            return False

    @property
    def bytes_de_pcm_por_report(self) -> int:
        """Quanto PCM cru um report deste arranjo consome."""
        return BYTES_DE_PCM_POR_QUADRO * self.arranjo.quadros_de_audio

    @property
    def ms_por_report(self) -> int:
        """Quantos milissegundos de som um report deste arranjo carrega."""
        return MS_POR_QUADRO * self.arranjo.quadros_de_audio

    @property
    def relogio(self) -> Callable[[], float]:
        """O relógio desta bomba: o do teto de ceder e o da linha de saída da ponte."""
        return self._relogio

    @property
    def taxa_da_fonte_hz(self) -> int:
        """A taxa em que a fonte tem de entregar para andar no ritmo deste arranjo.

        A regra da ponte (:data:`TAXA_DA_FONTE_POR_PAPEL`), vista do arranjo:
        o que um report lê da fonte, dividido pelo intervalo em que o aparelho
        o toca. No `0x35` são 480 amostras em 10,667 ms, 45 000 Hz; num arranjo
        sem cadência medida, o nominal dá 48 kHz; no da háptica, 512 quadros
        em 10,667 ms, 48 kHz. Quem sintetiza som para esta bomba (o ensaio de
        bancada) o sintetiza nesta taxa, ou o tom sai 6,25% grave.
        """
        amostras = (
            self.bytes_de_pcm_por_report // (2 * CANAIS_DO_ENCODER)
            or QUADROS_POR_BLOCO_HAPTICO
        )
        return round(amostras / self.intervalo_de_envio_s)

    def _codificar(self, pcm: bytes) -> bytes | None:
        """O quadro Opus, ou None se a libopus recusou. Encoder preguiçoso.

        Preguiçoso porque construir o :class:`CodificadorOpus` carrega a
        `libopus` por `ctypes`: uma bomba montada e nunca rodada — a da suíte,
        e a do dublê — não pode exigir a biblioteca da máquina.
        """
        if self._codificador is None:
            self._codificador = CodificadorOpus()
        quadro = self._codificador.codificar(pcm)
        return quadro if quadro is None else bytes(quadro)

    # -- o ciclo ----------------------------------------------------------

    def um_report(self) -> bytes | None:
        """Lê o PCM de UM report, codifica, monta e devolve os bytes.

        `None` quando a fonte secou (leitura vazia) — é assim que o laço para
        sem exceção quando o gravador morre ou o arquivo acaba.

        **Leitura curta não é descartada, é completada com silêncio e CONTADA.**
        Descartar faria o fim de todo fluxo sumir sem número; completar em
        silêncio, sem contar, faria a bomba parecer sã com a fonte agonizando.
        """
        haptico = b""
        if self.arranjo.len_haptico and self.fonte_haptica is not None:
            bloco = self._bloco_haptico()
            if bloco is None:
                return None
            haptico = bloco
        pedido = self.bytes_de_pcm_por_report
        pcm = self.fonte(pedido) if pedido else b""
        if not pcm and pedido:
            return None
        self.contagem.pcm_lido += len(pcm)
        if len(pcm) < pedido:
            self.contagem.pcm_curto += 1
            pcm = pcm + b"\x00" * (pedido - len(pcm))
        if self.so_com_sinal and not self._vale_mandar(haptico, pcm):
            # Nada é montado: sem Opus, sem CRC, e a sequência e o contador de
            # quadros não andam — para o firmware, o fluxo só PAUSOU.
            self.contagem.reports_calados += 1
            return b""
        quadros: list[bytes] = []
        for i in range(self.arranjo.quadros_de_audio):
            pedaco = pcm[i * BYTES_DE_PCM_POR_QUADRO : (i + 1) * BYTES_DE_PCM_POR_QUADRO]
            quadro = self._codificar(pedaco)
            if quadro is None:
                self.contagem.quadros_recusados += 1
                return b""
            self.contagem.quadros_opus += 1
            quadros.append(quadro)
        # O `common` ATRAVESSA — e é isto que faz o corpo do ensaio ser o
        # mesmo que as réguas medem. Sem esta linha o `common=` do construtor
        # ficaria guardado e nunca chegaria ao fio: a cura pela metade, que é
        # como o defeito de 08/09 nasceu (a afirmação valia na chamada direta
        # e não no caminho que ela roda).
        report = self.arranjo.montar(
            quadros,
            seq=self._seq,
            tag_audio=self.tag_audio,
            common=self.common,
            controle=self._controle_deste_report(),
            haptico=haptico,
        )
        self._seq = (self._seq + 1) % VOLTA_DA_SEQUENCIA
        # Sem áudio, o contador do bloco `0x11` anda por REPORT: ele existe
        # para o firmware não perder a conta dos quadros que consome, e no
        # arranjo da háptica cada report É um quadro de 10,667 ms.
        self._quadros_mandados += self.arranjo.quadros_de_audio or 1
        self.contagem.reports_montados += 1
        return report

    def _vale_mandar(self, haptico: bytes, pcm: bytes) -> bool:
        """Este report vai ao rádio? Sinal, ou o silêncio que fecha o último sinal.

        A-HAPTICA-DO-RADIO-OBEDECE-AO-SINAL-DO-JOGO-01, 28/09/2026. **O
        CRITÉRIO É O DO ARRANJO**: o sinal se procura nos canais que ESTE
        report leva, e não num canal fixo. No arranjo da háptica
        (:data:`ARRANJO_HAPTICA_032`) é o bloco que :mod:`haptica_bt` montou
        dos canais 3-4 do endpoint, os motores; no do alto-falante
        (:data:`ARRANJO_035`) é o PCM do nó de som, os canais 1-2. Um critério
        fixo nos motores calaria o alto-falante de todo controle em modo som.

        **SILÊNCIO É ZERO EXATO**, e isso é medido: o FICTICIO03 no menu manda
        RMS e pico 0 nos quatro canais dos quatro endpoints (27/09). Um bloco
        háptico que a conversão para int8 arredonda para zero também não mexe
        o motor, e também não vai.

        **DEPOIS DO ÚLTIMO SINAL VAI UM SILÊNCIO** — os dados já são zero, e o
        report montado deles é o :func:`haptica_bt.bloco_de_silencio` no
        motor e o quadro mudo no alto-falante: o motor para no zero em vez de
        ficar no último valor, e o rádio volta a ficar livre.
        """
        if haptico.count(0) < len(haptico) or pcm.count(0) < len(pcm):
            self._mandou_sinal = True
            return True
        if self._mandou_sinal:
            self._mandou_sinal = False
            return True
        # A PAUSA PARA O RELÓGIO DO TETO, E NÃO O ZERA. O teto de ceder
        # (:data:`TETO_DE_CEDER_S`) mede o tempo TENTANDO escrever sem uma
        # escrita aceita: contar a cena quieta derrubaria a ponte no primeiro
        # tiro depois dela, e zerar o relógio a cada respiro entre dois tiros
        # deixaria o adaptador parado passar por vivo para sempre — a ponte
        # de pé e muda, que é o que o teto existe para derrubar.
        if self._cedendo and self._calado_desde is None:
            self._calado_desde = self._relogio()
        return False

    @property
    def bytes_de_pcm_da_haptica(self) -> int:
        """O PCM cru de UM bloco háptico: 512 quadros de 4 canais s16le."""
        return QUADROS_POR_BLOCO_HAPTICO * 2 * CANAIS_DA_HAPTICA

    def _bloco_haptico(self) -> bytes | None:
        """O próximo bloco de 64 B, ou None quando a fonte secou.

        **A FONTE DA HÁPTICA É O RELÓGIO QUANDO NÃO HÁ ÁUDIO**, e isso não é
        detalhe de implementação: a leitura do monitor bloqueia até existirem
        512 quadros, que são os 10,667 ms de um report. Quem dá o ritmo é o
        jogo. Um `sleep` nosso em cima disso só acrescentaria deriva.
        """
        if self._conversor is None:
            from hefesto_dualsense4unix.integrations.haptica_bt import ConversorDeHaptica

            self._conversor = ConversorDeHaptica()
        while not self._blocos:
            if self.fonte_haptica is None:
                return None
            pcm = self.fonte_haptica(self.bytes_de_pcm_da_haptica)
            if not pcm:
                return None
            ganho = self.ganho_da_haptica
            with contextlib.suppress(Exception):
                self._conversor.ganho = float(ganho() if callable(ganho) else ganho)
            self._blocos.extend(self._conversor.alimentar(pcm))
        bloco = self._blocos.pop(0)
        self.contagem.blocos_hapticos += 1
        pico = max((b - 256 if b > 127 else b) for b in bloco) if bloco else 0
        pico = max(pico, -min((b - 256 if b > 127 else b) for b in bloco)) if bloco else 0
        if pico == 0:
            self.contagem.hapticos_mudos += 1
        elif pico > self.contagem.pico_haptico:
            self.contagem.pico_haptico = pico
        return bloco

    def _controle_deste_report(self) -> bytes:
        """Os bytes do bloco de controle, montados por report quando ele conta.

        Vazio para os arranjos que não contam quadros — é o que eles já
        recebiam, e mudar isso mexeria no corpo que as réguas deles medem.
        """
        if not self.arranjo.controle_conta_quadros:
            return b""
        return controle_de_audio_035(
            contador_de_quadros=self._quadros_mandados,
            com_microfone=self.quer_o_microfone(),
        )

    @property
    def intervalo_de_envio_s(self) -> float:
        """O intervalo entre reports, em segundos — o MEDIDO quando existe.

        **O nominal está errado para o `0x35`, e essa é a razão deste caminho.**
        Um quadro Opus carrega 480 amostras, e o aparelho as toca em 10,667 ms
        (512/48000): alimentá-lo a 10 ms daria 100 quadros/s num aparelho que
        come 93,75, que é a taxa de estouro pela qual esta casa passou nove
        vezes.

        **Quem a lê é o** :meth:`rodar`, pelo ``dormir`` da fonte sem ritmo, o
        :attr:`taxa_da_fonte_hz` e o ensaio de bancada que dá ritmo ao timbre.
        A ponte do produto não dorme: quem dá a cadência a ela é a TAXA da
        fonte (:data:`TAXA_DA_FONTE_DO_SOM`), e esta propriedade é a mesma
        conta vista do outro lado.
        """
        medido = self.arranjo.intervalo_de_envio_s
        if medido is not None:
            return float(medido)
        return self.ms_por_report / 1000.0

    def escrever(self, report: bytes) -> bool:
        """Entrega o report ao escritor. **Seco, devolve True sem escrever.**

        O `True` do modo seco não é mentira e não polui a contagem: ele diz *"a
        bomba seguiu"*, e o número que a pessoa vai citar é
        :attr:`ContagemDaBomba.escritas_aceitas_pelo_kernel`, que só sobe
        quando um byte de verdade saiu.

        **E O `True` DA FILA CHEIA É A MESMA COISA — RADIO-AFOGADO-02,
        22/09/2026.** O valor devolvido responde *"a ponte segue?"*, nunca *"o
        byte chegou?"*, e a diferença passou a importar no dia em que o kernel
        ganhou voz: ver :data:`FILA_CHEIA_DO_KERNEL`.

        **MAS CEDER TEM TETO — GOVERNADOR-DO-RADIO-01, 23/09/2026.** Ver
        :data:`TETO_DE_CEDER_S`: passado ele sem uma escrita aceita, o `False`
        volta, e a ponte cai com :attr:`fila_parada` ligado. E a :attr:`vaga`
        do governador fala ANTES do kernel: com o adaptador sem escoar, o
        quadro é cedido na fonte e nem chega à fila.
        """
        if self.seco or self.escritor is None:
            return True
        vaga = self.vaga
        if vaga is not None:
            if vaga.derrubar:
                # O governador mediu o adaptador parado por mais que o teto:
                # consumidor parado, não congestão. A ponte cai aqui.
                self.fila_parada = True
                return False
            if vaga.cedendo:
                # O adaptador não está escoando o que já foi escrito: o quadro
                # é cedido NA FONTE, antes de encher a fila do kernel.
                self.contagem.quadros_cedidos_ao_governador += 1
                return True
        # A PAUSA DO JOGO NÃO CONTA NO TETO (ver :meth:`_vale_mandar`): o
        # começo da contagem anda o que a cena quieta durou, e a pausa fica
        # fora dela.
        calado_desde, self._calado_desde = self._calado_desde, None
        if calado_desde is not None and self._cedendo_desde is not None:
            self._cedendo_desde += max(0.0, self._relogio() - calado_desde)
        try:
            escritos = int(self.escritor(report))
        except OSError as erro:
            if erro.errno in FILA_CHEIA_DO_KERNEL:
                # A FILA ESTÁ CHEIA AGORA — e isto NÃO é o aparelho sumindo.
                # Cede o quadro e segue: um quadro de áudio a menos é um
                # estalo; derrubar a ponte é o controle mudo até a próxima
                # volta. E ceder não custa ar nenhum — a escrita recusada não
                # põe um byte no rádio, que é justamente o freio que faltava.
                self.contagem.quadros_cedidos_por_fila_cheia += 1
                agora = self._relogio()
                if not self._cedendo or self._cedendo_desde is None:
                    self._cedendo = True
                    self._cedendo_desde = agora
                    logger.info("som_radio_cedendo_a_fila_cheia", erro=str(erro))
                elif agora - self._cedendo_desde > TETO_DE_CEDER_S:
                    # O TETO: dois segundos sem uma escrita aceita não é
                    # engasgo, é o `bluetoothd` sem drenar. Ceder para sempre
                    # deixaria a ponte muda de pé — derruba e diz por quê.
                    self.fila_parada = True
                    cedendo_s = round(agora - self._cedendo_desde, 3)
                    logger.warning(
                        "som_radio_fila_parada",
                        cedendo_s=cedendo_s,
                        cedidos=self.contagem.quadros_cedidos_por_fila_cheia,
                    )
                    if vaga is not None:
                        vaga.fila_parada(cedendo_s)
                    return False
                return True
            self.contagem.escritas_recusadas += 1
            logger.info("som_escrita_recusada", erro=str(erro))
            return False
        if self._cedendo:
            self._cedendo = False
            self._cedendo_desde = None
            logger.info(
                "som_radio_voltou_a_caber",
                cedidos=self.contagem.quadros_cedidos_por_fila_cheia,
            )
        self.contagem.escritas_aceitas_pelo_kernel += 1
        self.contagem.bytes_escritos += escritos
        if vaga is not None:
            vaga.contar_escrita()
        return True

    def rodar(
        self,
        *,
        segundos: float,
        agora: Callable[[], float] | None = None,
        dormir: Callable[[float], None] | None = None,
    ) -> ContagemDaBomba:
        """O laço, por `segundos` de relógio. Devolve a contagem.

        **O ritmo é o da FONTE, e não um `sleep` nosso.** `pw-record` entrega
        no tempo real do nó: pedir os 1920 bytes de um report bloqueia até o nó
        ter tocado 480 amostras na taxa da fonte — 10,667 ms a
        :data:`TAXA_DA_FONTE_DO_SOM`, 10 ms a 48 kHz. Um `sleep` por cima disso
        somaria dois relógios e produziria subcorrida — a mesma classe de
        defeito do lado da entrada. O `dormir` existe só para a fonte que NÃO
        tem ritmo próprio (um arquivo, um dublê), e por omissão ele não é
        chamado.
        """
        relogio = agora or time.monotonic
        comeco = relogio()
        limite = comeco + max(0.0, float(segundos))
        while relogio() < limite:
            report = self.um_report()
            if report is None:
                break
            if report and not self.escrever(report):
                break
            if dormir is not None:
                dormir(self.intervalo_de_envio_s)
        self.contagem.segundos = relogio() - comeco
        return self.contagem


def fonte_de_arquivo(fd: int) -> Callable[[int], bytes]:
    """Uma fonte de PCM que lê de um descritor já aberto (pipe, arquivo).

    Lê **até completar** o pedido, e só devolve curto quando o descritor
    realmente acabou: um `read()` de pipe devolve o que já chegou, e um único
    `read` por report cortaria todo quadro em pedaços de tamanho variável — o
    encoder recusaria cada um deles e a bomba contaria 100% de recusa sobre uma
    fonte sã.
    """

    def _ler(quantos: int) -> bytes:
        pedacos: list[bytes] = []
        faltam = quantos
        while faltam > 0:
            try:
                pedaco = os.read(fd, faltam)
            except OSError:
                break
            if not pedaco:
                break
            pedacos.append(pedaco)
            faltam -= len(pedaco)
        return b"".join(pedacos)

    return _ler


def fonte_com_ritmo(
    fonte: Callable[[int], bytes],
    *,
    ms_por_report: float,
    agora: Callable[[], float] | None = None,
    dormir: Callable[[float], None] | None = None,
) -> Callable[[int], bytes]:
    """Dá RITMO a uma fonte que não tem — e sem ela o ensaio vira uma inundação.

    **INSTRUMENTO, não promessa — nota de 28/09/2026.** O produto não o chama:
    a ponte lê o monitor do nó por ``pw-record``, que já entrega no tempo real
    (:func:`fonte_do_monitor_do_no`). Quem chama é o ensaio de bancada e a
    régua do governador, que o importam deste módulo com nome e assinatura
    fixos.

    **O DEFEITO QUE ELA MATA, medido em 07/09/2026 antes de qualquer escrita.**
    A bomba anda no ritmo da fonte, e isso é certo para o monitor de um nó do
    PipeWire: pedir 20 ms de som bloqueia 20 ms. Uma fonte SINTÉTICA (o timbre
    do ensaio de bancada, um arquivo já em memória) não bloqueia nada — ela
    devolve na hora. Medido nesta árvore: a montagem fecha **2.660 reports por
    segundo**, contra os **50/s** que o degrau ``0x39`` pede. Sem ritmo, quatro
    segundos de ensaio jogariam ~10.600 reports e ~5,8 MB no enlace de rádio —
    **53 vezes** o necessário, num rádio que carrega os outros controles dela.

    Isso não seria um ensaio: seria uma inundação medindo a fila do kernel.

    **O RELÓGIO É DE PRAZO, NÃO DE SONO.** Dormir ``ms_por_report`` depois de
    cada quadro soma o tempo de codificar e escrever ao intervalo, e o fluxo
    atrasa um pouco a cada volta — 2.660/s vira algo abaixo de 50/s, com deriva
    que cresce. Aqui cada quadro tem um PRAZO absoluto e o sono é o que falta
    para ele; quadro atrasado não dorme nada, e o próximo prazo não se perde.
    """
    relogio = agora or time.monotonic
    esperar = dormir or time.sleep
    intervalo = max(0.0, ms_por_report / 1000.0)
    prazo = {"t": 0.0}

    def _ler(quantos: int) -> bytes:
        if prazo["t"] == 0.0:
            prazo["t"] = relogio()
        else:
            falta = prazo["t"] - relogio()
            if falta > 0:
                esperar(falta)
        prazo["t"] += intervalo
        return fonte(quantos)

    return _ler


def escritor_de_hidraw(fd: int) -> Callable[[bytes], int]:
    """Um escritor que entrega no hidraw aberto em `fd`.

    Ele existe para que :class:`BombaDeSomPeloRadio` **não conheça o hidraw**:
    quem abre o nó (e quem decide se abre pelo broker ou por `os.open`) é o
    ensaio, que é onde moram a recusa por transporte e a conferência do MAC.
    """

    def _escrever(dados: bytes) -> int:
        return os.write(fd, dados)

    return _escrever


# ---------------------------------------------------------------------------
# Diagnóstico — por que o nó sobe, ou por que não sobe
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Diagnostico:
    """Um fato por linha. O molde do *"ausência é resposta"* da entrada."""

    controles: list[str]
    libopus: str | None
    pactl: bool
    null_sink: bool
    loopback: bool

    @property
    def pronto(self) -> bool:
        return bool(self.controles) and self.pactl and self.null_sink

    @property
    def impedimentos(self) -> list[str]:
        faltas: list[str] = []
        if not self.controles:
            faltas.append("nenhum DualSense na lista — sem controle não há nó de som")
        if not self.pactl:
            faltas.append("pactl ausente — sem PipeWire/PulseAudio não há onde publicar")
        if self.pactl and not self.null_sink:
            faltas.append(
                "module-null-sink indisponível no servidor de áudio "
                "(libpipewire-module-protocol-pulse.so)"
            )
        if not self.libopus:
            faltas.append(
                "libopus ausente — o nó sobe, mas nada pode ser codificado "
                f"para o rádio ({gesto_de_instalar('opus')})"
            )
        if self.pactl and not self.loopback:
            faltas.append(
                "libpipewire-module-loopback.so ausente — no cabo o monitor do "
                "nó não pode ser ligado ao sink do controle"
            )
        return faltas


def _tem_modulo_pulse(nome: str) -> bool:
    """O nome do módulo está na camada de compatibilidade Pulse do PipeWire?

    ``pactl list modules short`` só lista o que está CARREGADO; carregar um
    módulo só para descobrir se ele existe seria mexer no som dela para
    responder uma pergunta de diagnóstico. Procurar o nome dentro do ``.so`` é
    a mesma técnica que a entrada usa para o ``module-pipe-source``.
    """
    alvo = nome.encode("ascii")
    for pasta in _DIRS_PIPEWIRE:
        so = Path(pasta) / "libpipewire-module-protocol-pulse.so"
        try:
            if alvo in so.read_bytes():
                return True
        except OSError:
            continue
    return False


def _tem_so_pipewire(arquivo: str) -> bool:
    return any(Path(d).joinpath(arquivo).exists() for d in _DIRS_PIPEWIRE)


def versao_libopus() -> str | None:
    """Versão da libopus, ou None se ela não estiver no sistema."""
    try:
        lib = _carregar_libopus_encoder()
        lib.opus_get_version_string.restype = ctypes.c_char_p
        bruto = lib.opus_get_version_string()
        return str(bytes(bruto).decode("utf-8", "replace"))
    except Exception:
        # Inclui `OpusIndisponivelError` e qualquer .so exótica que não exporte
        # o símbolo: um diagnóstico nunca derruba quem o chama.
        return None


def diagnosticar(uniqs: Sequence[str] | None = None) -> Diagnostico:
    """Fotografa as pré-condições do nó sem mexer em nada (só leitura).

    **DIAGNÓSTICO DE BANCADA — nota de 28/09/2026.** Quem chama é o ensaio
    ``scripts/ensaios/o_som_que_sai.py --sink``. O produto pergunta o que
    precisa a :func:`a_ponte_do_radio_pode_subir` e a
    :func:`ha_gravador_de_monitor`; o laudo (:class:`Diagnostico`) fica aqui
    porque a frase da libopus dele tem régua própria.
    """
    if uniqs is None:
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
            nos_dualsense_bluetooth,
        )

        uniqs = [str(getattr(no, "uniq", "")) for no in nos_dualsense_bluetooth()]
    tem_pactl = shutil.which("pactl") is not None
    return Diagnostico(
        controles=[u for u in uniqs if u],
        libopus=versao_libopus(),
        pactl=tem_pactl,
        null_sink=tem_pactl and _tem_modulo_pulse(_MODULO_NULL_SINK),
        loopback=tem_pactl and _tem_so_pipewire("libpipewire-module-loopback.so"),
    )


# ---------------------------------------------------------------------------
# A ROTA DO NÓ — «onde este nó entrega?», e a pergunta tem UM dono
#
# POR QUE ELA MORA AQUI E NÃO EM `app/audio_saida.py`, onde nasceu:
# **o daemon não importa nada de `app/`**, e a régua é `grep -r "from
# hefesto_dualsense4unix.app" src/…/daemon/` devolvendo zero
# (`integrations/fontes_de_captura.py`, que fez este mesmo movimento em
# 01/09). Quem precisa da rota é o `AltoFalanteSubsystem`; deixar a resposta
# em `app/` obrigaria o daemon a escrever a SEGUNDA, e duas verdades sobre a
# mesma pergunta é como esta casa fabrica divergência silenciosa. O molde é o
# `app/usb_pai.py` → `integrations/usb_pai.py`: o dono muda de endereço.
#
# O PLANO DA JANELA SAIU EM 28/09/2026 (O-ALTO-FALANTE-TEM-UM-CAMINHO-SO-01).
# `app/audio_saida.py` reexportava esta seção e montava um SEGUNDO plano de
# publicação do nó (`plano_de_publicacao`, `argv_para_publicar_o_no`), que
# ninguém executava: o nó de cada controle tem um dono do ciclo de vida, o
# `AltoFalanteSubsystem` por :class:`SinkVirtualPipeWire`. A janela continua
# importando daqui o que usa (`sink_do_controle`, as frases da rota).
#
# ESTE BLOCO FICA NO FIM DO MÓDULO DE PROPÓSITO: o `docs/data/mapa-controles.csv`
# cita este arquivo por `arquivo:LINHA` (`:268`, `:455`, `:523`), e código novo
# enfiado acima daquelas linhas envelhece a citação inteira. Há portão que
# reprova: `citacoes-de-linha`.
# ---------------------------------------------------------------------------

#: As duas FONTES que ela nomeou em 08/09/2026: *"os somns seja hdmi completo
#: seja o canal do sfx caindo pra cada controle"*. <!-- noqa-acento: citação literal dela -->
#:
#: * ``mix`` — o *«HDMI completo»*: o mix inteiro da saída padrão do sistema
#:   cai também no controle, por um ``module-loopback`` do monitor dela;
#: * ``sfx`` — só o que o jogo mandar para o nó DAQUELE controle. O nó fica
#:   livre, e nenhum loopback de entrada é carregado.
#: Quem sabe dizer a `fonte` (`mix`/`sfx`) de um controle. O
#: `AltoFalanteSubsystem` o instala ao subir e o retira ao descer, no mesmo
#: padrão de gancho do numerador de assento e do ouvinte do microfone.
#:
#: **POR QUE UM GANCHO E NÃO UMA LEITURA:** quem PERGUNTA é o `state_full`, que
#: roda a cada tique; quem SABE lê o perfil ativo do disco e mantém cache por
#: `(nome, mtime)`. Uma segunda leitura de perfil no laço do IPC seria a
#: tempestade de syscalls que esta casa já pagou uma vez — e, pior, um segundo
#: dono da mesma resposta.
_DIZEDOR_DA_FONTE: Callable[[str], str] | None = None


def registrar_dizedor_da_fonte(
    dizedor: Callable[[str], str] | None,
) -> Callable[[str], str] | None:
    """Instala quem sabe a `fonte` de um `uniq`. Devolve o anterior."""
    global _DIZEDOR_DA_FONTE
    anterior = _DIZEDOR_DA_FONTE
    _DIZEDOR_DA_FONTE = dizedor
    return anterior


def fonte_publicada(uniq: str) -> str:
    """A `fonte` deste controle para a TELA — `""` quando ninguém sabe dizer.

    `""` não é `sfx`: é *"não perguntei a ninguém"*, e a tela o traduz em
    "nenhum botão aceso" em vez de acender o padrão. Acender `sfx` sem saber
    seria a tela afirmando uma escolha que ela não fez.

    Nunca levanta: quem chama é o `state_full`.
    """
    dizedor = _DIZEDOR_DA_FONTE
    if dizedor is None or not uniq:
        return ""
    try:
        fonte = dizedor(uniq)
    except Exception:  # pragma: no cover - defensivo
        logger.debug("fonte_do_controle_ilegivel", uniq=uniq, exc_info=True)
        return ""
    return fonte if fonte in (FONTE_MIX, FONTE_SFX) else ""


FONTE_MIX = "mix"
FONTE_SFX = "sfx"

#: O padrão quando o perfil não diz nada. **Decisão DELA, 08/09/2026**
#: (``D-0809-NO-CABO-O-PADRAO-DO-SOM-E-SFX``, palavra dela: *"concordo com as
#: 5"*): com ``mix`` por padrão o controle viraria saída de todo o som do PC
#: sozinho, que é a regra que esta casa já recusou.
FONTE_PADRAO = FONTE_SFX

# ---------------------------------------------------------------------------
# A PONTE HOST -> CONTROLE POR RÁDIO — uma por controle
# ---------------------------------------------------------------------------


def a_ponte_do_radio_sabe_montar() -> bool:
    """O Hefesto sabe montar o pacote de áudio que o controle entende sem fio?

    **SIM DESDE 10/09/2026**, e esta função existe porque a resposta mudou.
    Até então o produto respondia *não* em três lugares — a frase da tela, a
    recusa de :func:`rota_do_no` e a célula do mapa —, e a razão era verdadeira:
    ninguém sabia qual dos nove degraus carregava áudio.

    Agora sabe: :data:`ARRANJO_035`, medido com som audível por 70 s.

    **Ela não pergunta se a ponte SOBE** — isso depende da `libopus`, do hidraw
    e do controle estar na mesa. Pergunta se o CONHECIMENTO existe, que é outra
    coisa e era exatamente o que faltava.
    """
    return True


def ha_gravador_de_monitor() -> bool:
    """Existe NESTA MÁQUINA um programa capaz de ler o monitor de um nó?

    **RADIO-AFOGADO-01, 22/09/2026.** Gêmea de
    :func:`a_ponte_do_radio_pode_subir` e pela mesma razão dela: desde que a
    ponte passou a nascer sob demanda, alguém precisa responder *"esta máquina
    CONSEGUE ter ponte?"* antes de a primeira nota tocar — e a `libopus` não é
    a única coisa que falta numa máquina recém-instalada.

    Sem o `pw-record` nem o `parec`, :func:`argv_do_gravador` devolve `[]` e a
    ponte nunca sobe. Publicar o nó de som de um controle no rádio ali seria
    publicar um `module-null-sink` que aceita o áudio e o joga fora — o
    sumidouro que `tests/unit/test_o_no_de_som_nao_nasce_sumidouro.py` trava
    desde 07/09.

    Pergunta só pelo PROGRAMA, que é o que não muda com o nó: se o gravador
    subir e não achar a fonte, quem responde é
    :func:`fonte_do_monitor_do_no`, e o subsystem lembra a recusa.
    """
    return any(shutil.which(binario) is not None
               for binario, _modelo in GRAVADORES_DO_MONITOR)


def a_ponte_do_radio_pode_subir() -> tuple[bool, str]:
    """Esta máquina consegue subir a ponte AGORA? `(pode, por quê não)`.

    Separada de :func:`a_ponte_do_radio_sabe_montar` de propósito: *"não sei
    montar"* e *"sei, mas falta a libopus nesta máquina"* pedem recados
    diferentes, e juntá-las foi o que fez a tela dizer, por semanas, que o
    aparelho não podia — quando quem não podia éramos nós.
    """
    try:
        _carregar_libopus_encoder()
    except OpusIndisponivelError as erro:
        return False, str(erro)
    return True, ""


def sink_esta_tocando(
    nome: str,
    runner: Callable[[list[str]], str | None] | None = None,
    *,
    na_duvida: bool = False,
) -> bool:
    """O sink tem stream tocando AGORA? É por aqui que se sabe se o jogo usa.

    O endpoint da háptica fica publicado o tempo todo — nó que some quebra o
    jogo que o escolheu, decisão dela de 08/09 —, mas o escritor do controle é
    UM SÓ: enquanto o jogo não estiver tocando nele, quem manda no fio é o
    caminho do alto-falante.

    **QUEM TOCA É UM SINK-INPUT, NÃO O ESTADO DO SINK — 18/09/2026.** A
    pergunta era o `RUNNING` do sink, e no PipeWire um LEITOR segura o nó em
    `RUNNING` — a casa mediu isso com o `parec` na source do cabo
    (`canal_do_microfone`), e o monitor de um sink é lido do mesmo jeito. No
    modo háptica a própria ponte lê o monitor deste endpoint: fechado o jogo, o
    sink seguia `RUNNING` por nossa causa, a ponte nunca voltava ao som e o
    alto-falante do controle ficava mudo até reconectar. O nosso gravador é
    source-output; stream TOCANDO no sink é sink-input, e só o jogo o cria. A
    coluna 2 de `list short sink-inputs` é o índice do sink, o mesmo da coluna
    1 de `list short sinks`, no `pipewire-pulse` e no PulseAudio.

    **SERVIDOR MUDO NÃO É "NINGUÉM TOCA".** O ``None`` do runner é o prazo
    estourado ou o `pactl` que falhou: não se sabe. ``na_duvida`` é a
    resposta nesse caso. O modo da ponte usa o padrão, ``False``: na dúvida, o
    fio volta ao alto-falante. Quem pergunta para DERRUBAR o nó (a reancoragem
    do subsystem) passa ``True``: na dúvida, o nó fica, porque derrubá-lo com o
    jogo aberto nele é o que a decisão de 08/09 proíbe. Resposta VAZIA não é
    dúvida: o servidor respondeu que não há sink ou que não há stream.
    """
    if not nome:
        return False
    tocando = sinks_que_tocam([nome], runner, na_duvida=None)
    if tocando is None:
        return na_duvida
    return nome in tocando


#: O SINAL DURA ISTO DEPOIS DO ÚLTIMO BLOCO QUE O TROUXE — é a histerese da
#: A-HAPTICA-POR-AUDIO-E-O-ALTO-FALANTE-CHEGAM-AO-RADIO-01 (29/09/2026). Trocar
#: o modo da ponte custa 255 ms (medido em 22/09); sem esta janela, uma cena com
#: tiro e fala trocaria a ponte a cada bloco. Um segundo cobre a pausa entre
#: duas frases e devolve a vibração logo depois da última.
JANELA_DO_SINAL_S = 1.0

#: Sem bloco lido há mais que isto, ninguém escuta o nó: a resposta é «não
#: sei» (``None``), e não «mudo». Uma ponte que troca de modo fica ~255 ms sem
#: gravador; o gravador a 93,75 leituras por segundo entrega um bloco a cada
#: 10,7 ms.
SURDO_S = 0.5


def tem_sinal_no_pcm(pcm: bytes, *, canais: int = CANAIS_DO_ENCODER) -> bool:
    """O bloco de PCM s16le tem sinal nos canais que o controle toca?

    **SILÊNCIO É ZERO EXATO**, a regra de :meth:`BombaDeSomPeloRadio._vale_mandar`.
    No nó do som (dois canais) vale qualquer amostra. No endpoint de quatro
    canais valem só os TRASEIROS (3-4, os motores): é o que a ponte em háptica
    leva ao rádio (:mod:`haptica_bt`), e som nos canais da frente não vibra
    nada.
    """
    if canais != CANAIS_DA_HAPTICA:
        return pcm.count(0) < len(pcm)
    quadro = 2 * CANAIS_DA_HAPTICA
    inteiro = len(pcm) - len(pcm) % quadro
    if inteiro <= 0:
        return False
    amostras = memoryview(pcm)[:inteiro].cast("h")
    traseiros = amostras[2::4].tobytes() + amostras[3::4].tobytes()
    return traseiros.count(0) < len(traseiros)


class OuvidoDosNos:
    """O DONO de «este nó tem sinal agora?» — um só, para todo chamador.

    A-HAPTICA-POR-AUDIO-E-O-ALTO-FALANTE-CHEGAM-AO-RADIO-01, 29/09/2026. O
    modo da ponte do rádio era escolhido pelo FLUXO ABERTO
    (:func:`sink_esta_tocando`): um jogo que abre o alto-falante e a háptica do
    controle e toca só no alto-falante (a Forja, em toda sala) deixava a ponte
    em háptica, e o alto-falante mudo pelo rádio. *Tocando é ter sinal, e não
    ter fluxo* — a tese da A-HAPTICA-DO-RADIO-OBEDECE-AO-SINAL-DO-JOGO-01, que
    curou o envio e deixou a escolha no fluxo.

    **QUEM ESCUTA É A PONTE**: ela lê o monitor dos dois nós do controle (um
    para o rádio, o outro só para ouvir) e cada bloco lido passa por
    :meth:`ouvir` (:func:`fonte_que_ouve`). Ler é local e não gasta fatia de
    rádio. A resposta tem três valores: ``True`` (sinal há menos de
    :data:`JANELA_DO_SINAL_S`), ``False`` (escutado e mudo) e ``None`` (ninguém
    escuta o nó há mais de :data:`SURDO_S`: não se sabe).

    **A TROCA ACORDA A VOLTA**: quem se inscreve em :meth:`escutar` é avisado
    quando um nó passa de mudo a sinal ou de sinal a mudo, no fio de quem leu.
    O subsystem se inscreve pelo método, com referência fraca: um subsystem
    que morreu sai da lista sozinho.
    """

    def __init__(self, relogio: Callable[[], float] | None = None) -> None:
        self._relogio = relogio or time.monotonic
        self._trava = threading.Lock()
        #: ``{nó: quando o último bloco com sinal foi lido}``.
        self._ultimo_sinal: dict[str, float] = {}
        #: ``{nó: quando o último bloco foi lido}``, com ou sem sinal.
        self._ultima_leitura: dict[str, float] = {}
        #: ``{nó: o estado avisado da última vez}`` — a borda é o que acorda.
        self._estado: dict[str, bool] = {}
        self._quem_ouve: list[Any] = []

    def escutar(self, aviso: Callable[[str], Any]) -> None:
        """Inscreve ``aviso(nó)`` para a troca de sinal. Método entra por referência fraca."""
        import weakref

        ref: Any
        try:
            ref = weakref.WeakMethod(aviso)
        except TypeError:

            def ref() -> Callable[[str], Any]:  # a função solta fica viva
                return aviso

        with self._trava:
            self._quem_ouve.append(ref)

    def ouvir(self, no: str, com_sinal: bool) -> None:
        """Um bloco do monitor de ``no`` foi lido. Nunca levanta."""
        if not no:
            return
        agora = self._relogio()
        with self._trava:
            self._ultima_leitura[no] = agora
            if com_sinal:
                self._ultimo_sinal[no] = agora
            ultimo = self._ultimo_sinal.get(no)
            estado = ultimo is not None and agora - ultimo < JANELA_DO_SINAL_S
            mudou = self._estado.get(no, False) != estado
            self._estado[no] = estado
            avisos = list(self._quem_ouve) if mudou else []
        vivos = []
        for ref in avisos:
            aviso = ref()
            if aviso is None:
                continue
            vivos.append(ref)
            try:
                aviso(no)
            except Exception:  # quem é avisado nunca derruba quem lê
                logger.debug("sinal_aviso_falhou", no=no, exc_info=True)
        if mudou:
            logger.debug("sinal_do_no_mudou", no=no, com_sinal=estado)
            with self._trava:
                self._quem_ouve = [r for r in self._quem_ouve if r() is not None]

    def tem_sinal(self, no: str) -> bool | None:
        """``True`` com sinal agora, ``False`` escutado e mudo, ``None`` ninguém escuta."""
        if not no:
            return None
        agora = self._relogio()
        with self._trava:
            lido = self._ultima_leitura.get(no)
            ultimo = self._ultimo_sinal.get(no)
        if ultimo is not None and agora - ultimo < JANELA_DO_SINAL_S:
            return True
        if lido is None or agora - lido > SURDO_S:
            return None
        return False


#: O ouvido do processo: as pontes escrevem, o subsystem pergunta.
OUVIDO = OuvidoDosNos()


def fonte_que_ouve(
    fonte: Callable[[int], bytes], no: str, *, canais: int = CANAIS_DO_ENCODER
) -> Callable[[int], bytes]:
    """A mesma fonte, e cada bloco que ela entrega passa pelo :data:`OUVIDO`.

    Sem ``no`` a fonte volta intacta: o ensaio de bancada e as réguas antigas
    montam a ponte sem nome de nó, e nada muda para elas.
    """
    if not no:
        return fonte

    def _ler(quantos: int) -> bytes:
        pcm = fonte(quantos)
        if pcm:
            OUVIDO.ouvir(no, tem_sinal_no_pcm(pcm, canais=canais))
        return pcm

    return _ler


#: O ouvido da placa do cabo não recua para a fonte padrão: quando a placa some
#: (o cabo saiu), o fluxo de captura sem estas duas seria religado pelo
#: WirePlumber à fonte padrão, que nesta casa é o microfone do controle, e a luz
#: «no ar» acenderia com a voz dela. São as mesmas do tocador do rumble
#: (``endpoint_de_haptica.argv_do_tocador``).
RECUO_PROIBIDO_DO_OUVIDO: tuple[str, ...] = (
    "node.dont-reconnect=true",
    "node.dont-fallback=true",
)

#: A taxa em que o ouvido da placa lê o monitor: ele só pergunta «há sinal nos
#: motores?», e 8 kHz respondem isso com um sexto dos bytes de 48 kHz. Zero
#: exato reamostrado continua zero exato.
TAXA_DO_OUVIDO_DA_PLACA = 8_000


class OuvidoDaPlaca:
    """Escuta o monitor da placa de UM controle no cabo, só para o :data:`OUVIDO`.

    O-GANHO-DA-HAPTICA-TEM-DONO-01, item 8 (02/10/2026): a luz «no ar» diz se
    há háptica chegando a ESTE controle agora. No rádio quem escuta é a ponte;
    no cabo não há ponte, e quem toca na placa é o jogo direto (pelo nome) ou o
    laço do lugar. O monitor da placa vê os dois, depois do volume de cada
    fluxo (o portão do laço inclusive) e antes do volume da placa (o ganho, que
    a resposta pergunta ao dono à parte).

    Nada vai a lugar nenhum: os blocos passam por :func:`fonte_que_ouve` e são
    jogados fora. O gravador nasce preso ao pai e é colhido no :meth:`descer`,
    pelo mesmo dono das pontes (``filho_de_som``).
    """

    def __init__(
        self,
        *,
        placa: str,
        uniq: str,
        abrir: Callable[[list[str]], Any] | None = None,
    ) -> None:
        self.placa = placa
        self.uniq = uniq
        self._abrir = abrir
        self._proc: Any = None
        self._fio: threading.Thread | None = None
        self._parar = threading.Event()
        self.motivo = ""

    @property
    def vivo(self) -> bool:
        fio = self._fio
        return fio is not None and fio.is_alive()

    def subir(self) -> bool:
        """Sobe o gravador e o fio que o lê. Idempotente; ``False`` diz o motivo."""
        if self.vivo:
            return True
        fonte, proc, motivo = fonte_do_monitor_do_no(
            self.placa,
            uniq=self.uniq,
            papel="placa",
            abrir=self._abrir,
            taxa=TAXA_DO_OUVIDO_DA_PLACA,
            canais=CANAIS_DA_HAPTICA,
            propriedades=RECUO_PROIBIDO_DO_OUVIDO,
        )
        if fonte is None:
            self.motivo = motivo
            return False
        self._proc = proc
        self._parar = threading.Event()
        ouvir = fonte_que_ouve(fonte, self.placa, canais=CANAIS_DA_HAPTICA)
        tamanho = (TAXA_DO_OUVIDO_DA_PLACA // 100) * 2 * CANAIS_DA_HAPTICA
        parar = self._parar

        def _escutar() -> None:
            try:
                while not parar.is_set():
                    if not ouvir(tamanho):
                        return
            except Exception:  # o ouvido nunca derruba o subsystem
                logger.debug("haptica_ouvido_da_placa_caiu", exc_info=True)

        self._fio = threading.Thread(
            target=_escutar, name="hefesto-ouvido-da-placa", daemon=True
        )
        self._fio.start()
        return True

    def descer(self) -> None:
        """Para o fio e colhe o gravador. Idempotente, nunca levanta."""
        from hefesto_dualsense4unix.integrations.filho_de_som import (
            derrubar_leitor_de_pipe,
        )

        self._parar.set()
        proc, self._proc = self._proc, None
        fio, self._fio = self._fio, None
        if proc is not None:
            with contextlib.suppress(Exception):
                derrubar_leitor_de_pipe(proc, leitor=fio)


#: O PISO DOS MOTORES no sink de 4 canais do DualSense — HAPTICA-CABO-VOLUME-01
#: (Z2), medido no aparelho dela em 19/09/2026 com o controle NO CABO:
#:
#:     repouso            tremor =   20
#:     40% (como nasce)   tremor =   67
#:     100%               tremor = 1093     <- 16x mais forte
#:
#: O WirePlumber dá **40% nos quatro canais** a todo sink novo (-23,88 dB), e
#: os canais 3-4 são os MOTORES: a háptica do DualSense viaja como áudio nos
#: traseiros. Nenhuma linha do produto pedia outra coisa, então a vibração dos
#: jogos da Sony saía 16x mais fraca — **em qualquer computador**, porque o
#: valor vem do servidor de som e não do nosso código.
PISO_DOS_MOTORES = 100


def volumes_do_sink(nome: str, runner: Callable[[list[str]], str | None] | None = None
                    ) -> list[int] | None:
    """Os volumes por canal deste sink, em por cento. ``None`` = não se sabe."""
    correr: Any = runner or rodar_pactl
    saida = correr(["pactl", "list", "sinks"])
    if saida is None:
        return None
    dentro = False
    for linha in saida.splitlines():
        crua = linha.strip()
        if crua.startswith("Name:"):
            dentro = crua.split(":", 1)[1].strip() == nome
            continue
        if dentro and crua.startswith("Volume:"):
            achados = []
            for parte in crua.split(":", 1)[1].split(","):
                for pedaco in parte.split("/"):
                    pedaco = pedaco.strip()
                    if pedaco.endswith("%"):
                        with contextlib.suppress(ValueError):
                            achados.append(int(pedaco[:-1]))
                        break
            return achados or None
    return None


def garantir_motores_audiveis(
    nome: str, runner: Callable[[list[str]], str | None] | None = None
) -> bool:
    """Levanta os canais TRASEIROS do sink ao piso. True = havia o que levantar.

    HAPTICA-CABO-VOLUME-01 (Z2), 19/09/2026 — o espelho de
    `audio_saida.garantir_saida_audivel`, que faz o mesmo para o MUTE e nasceu
    do mesmo tipo de achado: o produto obedecia e o servidor de som calava.

    **SÓ OS TRASEIROS, E OS DA FRENTE NUNCA SÃO TOCADOS**, e a razão não é
    cautela — é que são coisas diferentes:

    ===============  ==========================  =============================
    canais           o que são                   quem escolhe o valor
    ===============  ==========================  =============================
    1-2 (frente)     o alto-falante do controle  **ELA**, e o produto respeita
    3-4 (traseiros)  os MOTORES da vibração      a aba Vibração, por HID
    ===============  ==========================  =============================

    Ninguém escolhe "o volume dos motores" no mixer do sistema: a intensidade
    da vibração tem dono próprio no produto. Levantar os traseiros não atropela
    escolha nenhuma — é o mesmo raciocínio do mute de 04/08, onde um estado
    herdado de outra sessão não é uma opinião sobre o pedido de agora.

    **NÃO É IDEMPOTENTE POR TEIMOSIA:** só escreve quando algum traseiro está
    ABAIXO do piso. O valor persiste no WirePlumber, então age uma vez por
    sink e cala. Sem essa guarda, uma reconciliação a cada 5 s viraria uma
    escrita a cada 5 s.
    """
    volumes = volumes_do_sink(nome, runner)
    if not volumes or len(volumes) < 4:
        return False  # sink estéreo ou servidor mudo: não é caso deste piso
    frente, traseiros = volumes[:2], volumes[2:4]
    if min(traseiros) >= PISO_DOS_MOTORES:
        return False
    correr: Any = runner or rodar_pactl
    correr([
        "pactl", "set-sink-volume", nome,
        f"{frente[0]}%", f"{frente[1]}%",
        f"{PISO_DOS_MOTORES}%", f"{PISO_DOS_MOTORES}%",
    ])
    logger.info(
        "haptica_motores_levantados",
        sink=nome, eram=traseiros, agora=PISO_DOS_MOTORES, frente=frente,
    )
    return True


def sinks_com_motores(runner: Callable[[list[str]], str | None] | None = None
                      ) -> list[str]:
    """Os sinks de QUATRO canais do DualSense que estão no servidor de som.

    HAPTICA-CABO-VOLUME-01, 19/09/2026 — e esta varredura existe porque a
    primeira volta da cura chamou `nome_do_sink(uniq)`, que devolve
    ``hefesto_som_<uniq>``: o null-sink de SOM por rádio, de DOIS canais. Ele
    não tem motor nenhum, e a cura não mexeu em nada. **O nome do sink que tem
    motores não é derivável do `uniq`** — são dois, de origens diferentes:

    ===================================  ==========================================
    sink                                 quem o cria
    ===================================  ==========================================
    ``alsa_output.usb-Sony_…-00…sink``   o ALSA, quando o controle chega pelo CABO
    ``alsa_output.usb-…HEFESTO…-00…``    o produto (`EndpointDeHaptica`), para o Wine
    ===================================  ==========================================

    Perguntar ao SERVIDOR quais têm quatro canais alcança os dois sem adivinhar
    nome, e é a regra desta casa: *quando um valor tem dono, a régua pergunta ao
    dono*.
    """
    correr: Any = runner or rodar_pactl
    saida = correr(["pactl", "list", "short", "sinks"])
    if not saida:
        return []
    achados = []
    for linha in saida.splitlines():
        campos = linha.split("\t")
        if len(campos) < 5:
            continue
        nome, formato = campos[1], campos[3]
        if "4ch" not in formato:
            continue
        if "Sony" in nome or "DualSense" in nome or "HEFESTO" in nome:
            achados.append(nome)
    return achados


def sinks_que_tocam(
    nomes: Iterable[str],
    runner: Callable[[list[str]], str | None] | None = None,
    *,
    na_duvida: set[str] | None = None,
) -> set[str] | None:
    """Quais destes sinks têm stream tocando AGORA — **numa passada só**.

    HAPTICA-RADIO-INICIO-01, 19/09/2026. Esta é a forma plural de
    :func:`sink_esta_tocando`, e ela existe por um número: cada resposta custa
    DOIS `pactl` (`list short sinks` e `list short sink-inputs`), medidos em
    2,9 ms e 2,6 ms nesta máquina. Perguntando um por um, a volta de quatro
    controles gasta OITO subprocessos; perguntando de uma vez, gasta DOIS — o
    custo deixa de crescer com o número de controles na mesa.

    É isso que torna o vigia de modo possível sem multiplicar as chamadas ao
    servidor de som, que é a ressalva escrita na sprint.

    ``None`` = **não se sabe** (prazo estourado, `pactl` que falhou), e é
    diferente de conjunto vazio, que é o servidor respondendo *"ninguém toca"*.
    Quem chama decide o que fazer com a dúvida — `sink_esta_tocando` devolve o
    ``na_duvida`` dele, e a volta do alto-falante NÃO MEXE em ponte nenhuma.
    """
    fluxos = fluxos_por_sink(nomes, runner)
    if fluxos is None:
        return na_duvida
    return {nome for nome, clientes in fluxos.items() if clientes}


#: O cliente que o `pactl list short sink-inputs` imprime para o fluxo sem
#: programa por trás (um `module-loopback`, por exemplo): o `PA_INVALID_INDEX`.
SEM_CLIENTE = "-"


def fluxos_por_sink(
    nomes: Iterable[str],
    runner: Callable[[list[str]], str | None] | None = None,
) -> dict[str, tuple[str, ...]] | None:
    """``{sink: (cliente de cada fluxo que toca nele, …)}`` — numa passada de dois `pactl`.

    A forma de :func:`sinks_que_tocam` que diz também DE QUEM é cada fluxo
    (A-HAPTICA-DO-RADIO-OBEDECE-AO-SINAL-DO-JOGO-01): a coluna 3 da linha
    curta de ``sink-inputs`` é o índice do CLIENTE no servidor, e o fluxo sem
    cliente sai como :data:`SEM_CLIENTE`. Só os sinks pedidos que existem
    entram; ``None`` é «não sei», como sempre.

    **O DONO SE DIZ PELO CLIENTE, E NÃO PELO PID** — medido em 28/09/2026 no
    servidor desta máquina (PipeWire 1.6.8, ``pactl list clients``): para
    todo cliente do protocolo do PulseAudio, a credencial ``pipewire.sec.pid``
    é o PID do próprio ``pipewire-pulse`` (o mesmo nos clientes do ``winepulse``,
    do SDL e do ``pactl``), e o ``application.process.id`` é o que o programa
    DECLARA — num sandbox, o PID de dentro dele. O índice do cliente é o
    servidor falando de quem está conectado a ele, e não se repete.
    """
    alvos = {n for n in nomes if n}
    if not alvos:
        return {}
    correr: Any = runner or rodar_pactl
    sinks = correr(["pactl", "list", "short", "sinks"])
    if sinks is None:
        return None
    #: índice do sink -> nome, só para os alvos. A coluna 2 de `sink-inputs` é
    #: o índice do sink, o mesmo da coluna 1 de `sinks` — no `pipewire-pulse`
    #: e no PulseAudio.
    por_indice: dict[str, str] = {}
    for linha in sinks.splitlines():
        campos = linha.split("\t")
        if len(campos) > 1 and campos[1] in alvos:
            por_indice[campos[0].strip()] = campos[1]
    if not por_indice:
        return {}
    entradas = correr(["pactl", "list", "short", "sink-inputs"])
    if entradas is None:
        return None
    fluxos: dict[str, list[str]] = {nome: [] for nome in por_indice.values()}
    for linha in entradas.splitlines():
        campos = linha.split("\t")
        if len(campos) > 1:
            alvo = por_indice.get(campos[1].strip())
            if alvo is not None:
                cliente = campos[2].strip() if len(campos) > 2 else ""
                fluxos[alvo].append(cliente or SEM_CLIENTE)
    return {nome: tuple(clientes) for nome, clientes in fluxos.items()}


def donos_dos_fluxos(
    nomes: Iterable[str],
    runner: Callable[[list[str]], str | None] | None = None,
) -> frozenset[str] | None:
    """Os clientes do servidor que tocam nestes sinks — a partida do jogo.

    A-HAPTICA-DO-RADIO-OBEDECE-AO-SINAL-DO-JOGO-01. O fluxo sem cliente
    (:data:`SEM_CLIENTE`, um módulo do próprio servidor) não é jogo e não
    entra. ``None`` é «não sei».
    """
    fluxos = fluxos_por_sink(nomes, runner)
    if fluxos is None:
        return None
    return frozenset(
        cliente
        for clientes in fluxos.values()
        for cliente in clientes
        if cliente and cliente != SEM_CLIENTE
    )


def clientes_conectados(
    runner: Callable[[list[str]], str | None] | None = None,
) -> frozenset[str] | None:
    """Os índices dos clientes conectados ao servidor de som agora. ``None`` = não sei.

    É por aqui que a partida sabe se o jogo que abriu o fluxo ainda vive,
    sem PID e sem ``/proc``: a coluna 1 de ``pactl list short clients``. O
    retrato do som não fotografa os clientes — cada ``pactl`` é um —, então
    esta leitura sai pela porta dele e custa UM ``pactl`` por volta, e só
    quando chega um dono novo ou quando a partida está aberta sem fluxo nos
    endpoints (o jogo que fechou o fluxo, ou fechou). Com o fluxo do jogo de
    pé, nenhum.
    """
    correr: Any = runner or rodar_pactl
    saida = correr(["pactl", "list", "short", "clients"])
    if saida is None:
        return None
    return frozenset(
        linha.split("\t", 1)[0].strip()
        for linha in saida.splitlines()
        if linha.strip()
    )


def fonte_do_monitor_do_no(
    id_do_no: str,
    *,
    uniq: str,
    papel: str = "som",
    abrir: Callable[[list[str]], Any] | None = None,
    taxa: int | None = None,
    canais: int = CANAIS_DO_ENCODER,
    propriedades: Sequence[str] = (),
) -> tuple[Callable[[int], bytes] | None, Any, str]:
    """`(fonte de PCM, processo, motivo)` lendo o monitor do nó DAQUELE controle.

    A fonte é o `.monitor` do `module-null-sink` que o `SinkVirtualPipeWire`
    publica — ou seja, **o que o jogo mandou para aquele controle**, e nada
    mais. Um `--target` vazio cairia na saída padrão do sistema e o controle
    tocaria o som da máquina inteira; `argv_do_gravador` recusa isso.

    **A TAXA VEM DO PAPEL quando o chamador não a dá** —
    A-PONTE-DO-SOM-ANDA-NO-RITMO-DO-CONTROLE-01, 29/09/2026. A ponte não
    dorme: quem lhe dá a cadência é o gravador, e a cadência tem de ser a do
    aparelho. O papel «som» lê o monitor a :data:`TAXA_DA_FONTE_DO_SOM`
    (45 000 Hz, 93,75 reports/s); o «haptica», a 48 kHz, que já anda a 93,75
    com o bloco de 512 quadros. Ver :func:`taxa_da_fonte`. A 48 kHz o som ia a
    100 reports/s, e o alto-falante do controle cortava a cada ~3 s.

    O processo volta junto porque quem sobe tem de poder derrubar: um
    `pw-record` órfão continua lendo o monitor depois de a ponte cair.

    **ELE NASCE PRESO AO PAI e o ramo sem `stdout` o COLHE — SOM-TRAVA-NA-
    QUEDA-01, 13/09/2026.** O lançamento é o do dono único,
    :func:`~hefesto_dualsense4unix.integrations.filho_de_som.lancar_leitor`,
    com `PR_SET_PDEATHSIG`: sem ele, um daemon morto por SIGKILL com o gravador
    ocioso deixava o `pw-record` com `ppid 1`. E um gravador sem `stdout` não
    tem quem o leia nem quem o derrube: ele é colhido aqui, antes de voltar.
    """
    from hefesto_dualsense4unix.integrations.filho_de_som import (
        derrubar_leitor_de_pipe,
        lancar_leitor,
    )

    if not id_do_no:
        return None, None, "o controle não tem nó de som publicado"
    rotulo = rotulo_do_gravador(uniq=uniq, papel=papel)
    if not rotulo:
        return None, None, "sem `uniq` não há rótulo único para o gravador"
    argv = argv_do_gravador(
        f"{id_do_no}.monitor",
        rotulo=rotulo,
        taxa=taxa_da_fonte(papel) if taxa is None else taxa,
        canais=canais,
        propriedades=propriedades,
    )
    if not argv:
        return None, None, "nem `pw-record` nem `parec` nesta máquina"
    lancar = abrir or lancar_leitor
    try:
        proc = lancar(argv)
    except OSError as erro:
        return None, None, f"não consegui abrir o gravador do monitor: {erro}"
    saida = getattr(proc, "stdout", None)
    if saida is None:
        como = derrubar_leitor_de_pipe(proc)
        logger.info(
            "som_gravador_sem_saida_colhido",
            codigo=como.codigo,
            por=como.por,
            ms=como.ms,
        )
        return None, None, "o gravador subiu sem `stdout`"

    # SOM-ECO-02 (16/09/2026) — A CONFERÊNCIA, e ela é a metade que morde.
    #
    # `argv_do_gravador` resolve o `object.serial` ANTES de o processo subir, e
    # entre resolver e conectar o nó pode sumir. Quando o alvo não resolve, o
    # PipeWire liga o gravador à FONTE PADRÃO **sem erro nenhum** — e a fonte
    # padrão desta máquina é o microfone do controle. Foi assim que a ponte
    # passou a mandar a VOZ DELA para o alto-falante do próprio controle.
    #
    # Então não basta pedir certo: tem de conferir o que veio. Um gravador
    # ligado ao nó errado é DERRUBADO aqui — som nenhum é melhor que a voz dela
    # voltando, e o caminho de cima já sabe seguir sem ponte.
    #
    # `None` do conferidor é "não conferido", NUNCA "está certo": sem `pw-link`,
    # com ele em recuo ou com a saída ilegível, a ponte SOBE e o journal diz que
    # ninguém olhou. Derrubar a ponte por não ter conseguido olhar trocaria um
    # defeito raro por um mudo garantido.
    ligado_a = conferir_o_alvo_do_gravador(rotulo)
    if ligado_a is None:
        logger.info("som_gravador_alvo_nao_conferido", no=id_do_no, rotulo=rotulo)
    elif id_do_no not in ligado_a:
        logger.warning(
            "som_gravador_no_alvo_errado",
            pedido=id_do_no,
            ligado_a=ligado_a,
            detalhe=(
                "o PipeWire deu a fonte padrão no lugar do monitor pedido; "
                "seguir tocaria essa fonte no alto-falante do controle "
                "(SOM-ECO-02)"
            ),
        )
        derrubar_leitor_de_pipe(proc)
        return None, None, (
            f"o gravador ligou-se a `{ligado_a}` e não ao monitor de `{id_do_no}`"
        )
    return fonte_de_arquivo(saida.fileno()), proc, ""


class PonteDeSomPorRadio:
    """Do monitor do nó ao alto-falante do controle, por rádio. Uma por controle.

    **É a peça que faltava**, e a lista do que já existia mostra o tamanho dela:
    :class:`CodificadorOpus` codifica desde 06/09, :class:`SinkVirtualPipeWire`
    publica o nó desde 06/09, :class:`BombaDeSomPeloRadio` monta e escreve, e
    :data:`ARRANJO_035` diz o layout desde 10/09. Ninguém ligava os quatro por
    controle — e sem isso o nó publicado era um sumidouro.

    **A IDENTIDADE É O ``uniq``, NUNCA O ``hidrawN``.** O número do nó muda a
    cada reconexão; o endereço do controle não. É a mesma regra que
    :func:`sink_do_controle` já segue no cabo.

    Ela **não decide** se deve subir: quem decide é o subsystem, com a lista de
    controles na mão. Ela sobe, roda e desce.
    """

    def __init__(
        self,
        *,
        uniq: str,
        abrir_hidraw: Callable[[], int | None],
        fonte_de_pcm: Callable[[int], bytes],
        arranjo: Arranjo | None = None,
        rota: int = BLOCO_SPEAKER,
        com_microfone: bool | Callable[[], bool] = False,
        seco: bool = False,
        gravador: Any | None = None,
        fonte_de_haptica: Callable[[int], bytes] | None = None,
        gravador_da_haptica: Any | None = None,
        vaga: Any = None,
        so_com_sinal: bool = True,
        relogio: Callable[[], float] | None = None,
        no_do_som: str = "",
        no_da_haptica: str = "",
        ganho_da_haptica: float | Callable[[], float] = 1.0,
    ) -> None:
        self.uniq = uniq
        #: O ganho da háptica deste controle, repassado VIVO à bomba (o dono é
        #: `daemon.ganho_da_haptica`).
        self.ganho_da_haptica = ganho_da_haptica
        #: OS DOIS NÓS QUE ESTA PONTE ESCUTA — A-HAPTICA-POR-AUDIO-E-O-ALTO-
        #: FALANTE-CHEGAM-AO-RADIO-01, 29/09/2026. Cada bloco lido de um deles
        #: vai ao :data:`OUVIDO`, e é por ele que o subsystem escolhe o modo pelo
        #: SINAL. A fonte que o arranjo não leva ao rádio é lida por um fio
        #: próprio (:meth:`_escutar`) só para ouvir. Vazio = não se escuta.
        self._no_do_som = no_do_som
        self._no_da_haptica = no_da_haptica
        #: O fio que lê a fonte que o arranjo não leva — o ouvido do outro nó.
        self._ouvinte: threading.Thread | None = None
        #: A PONTE DO PRODUTO SÓ ESCREVE O QUE TEM SINAL — A-HAPTICA-DO-RADIO-
        #: OBEDECE-AO-SINAL-DO-JOGO-01, 28/09/2026. Ela escuta o monitor o
        #: tempo todo (ler é local e não gasta rádio), e o silêncio do jogo não
        #: vai ao ar: foi a ponte de pé em silêncio, a 100 reports por segundo
        #: (a fonte a 48 kHz), que afogou o rádio em 22/09. Ver
        #: :meth:`BombaDeSomPeloRadio._vale_mandar`.
        self.so_com_sinal = bool(so_com_sinal)
        #: O relógio da bomba, repassado a ela. É por ele que o laço conta o
        #: tempo de pé e as leituras por segundo da linha de saída; `None` é o
        #: `time.monotonic`. Existe para a régua dar o tempo sem esperar por ele.
        self._relogio = relogio
        #: A VAGA que o governador deu a esta ponte (GOVERNADOR-DO-RADIO-01).
        #: A ponte diz a ele quando SUBIU e quando DESCEU — é o que o diário
        #: conta por adaptador —, e a bomba a consulta a cada quadro. `None` =
        #: sem governador, como no ensaio de bancada.
        self._vaga = vaga
        self._abrir_hidraw = abrir_hidraw
        self._fonte = fonte_de_pcm
        #: A fonte da HÁPTICA, quando este controle tem endpoint publicado. Ela
        #: entra na MESMA bomba de propósito: dois escritores no mesmo controle
        #: disputam o nibble de sequência e os enables, e foi assim que o
        #: microfone ficou desligado 93 vezes por segundo em 10/09.
        self._fonte_da_haptica = fonte_de_haptica
        #: O `pw-record` do monitor da háptica, colhido junto com o do som.
        self._gravador_da_haptica = gravador_da_haptica
        self.arranjo = arranjo or ARRANJO_PADRAO
        self.rota = rota
        #: Repassado à bomba sem `bool()`: um chamável tem de chegar VIVO lá,
        #: senão `bool(f)` o congela em `True` — a função existe, logo é
        #: verdadeira — e o microfone ficaria ligado para sempre.
        self.com_microfone = com_microfone
        self._seco = bool(seco)
        self._bomba: BombaDeSomPeloRadio | None = None
        self._thread: threading.Thread | None = None
        #: O `pw-record` do monitor, quando a fonte veio de um. Ele morre com a
        #: ponte: um gravador órfão continua lendo o monitor do nó depois de a
        #: ponte cair, e o próximo `subir()` acharia a fonte já consumida.
        self._gravador: Any | None = gravador
        #: Como o gravador morreu no último `descer()` (`filho_de_som.ComoMorreu`),
        #: para o diário e para a régua. `None` = ainda não desceu com gravador.
        self.como_morreu_o_gravador: Any | None = None
        #: O SINAL É POR CORRIDA, NUNCA REUSADO — cura de 10/09/2026. Um
        #: `Event` só, com `clear()` no `subir()`, RESSUSCITA a thread da
        #: corrida anterior que ainda não morreu: ela testa `not
        #: _parar.is_set()` e volta a bombear, no fd da corrida NOVA.
        self._parar: threading.Event | None = None
        #: Por que a ponte não subiu. Vazio enquanto ela está de pé — a tela e
        #: o log leem daqui em vez de adivinhar.
        self.motivo: str = ""

    def esta_de_pe(self) -> bool:
        """A ponte está no ar para ESTE controle, **e continuará**?

        É este o callable que :func:`rota_do_no` recebe em ``ponte_do_radio``,
        e é ele que decide se o nó do PipeWire publica rota.

        **DESCENDO NÃO É DE PÉ — 10/09/2026.** A thread viva não basta: depois
        de um `descer()` cujo `join` estourou, ela ainda respira mas já foi
        mandada parar, e vai sair no próximo tique. Responder *de pé* ali fazia
        duas coisas erradas de uma vez: o nó publicava rota para um som que não
        vai mais sair, e `subir()` devolvia `True` sem subir nada — a chamada
        parava no atalho do topo e a corrida morria em seguida, calada.

        Quem precisa saber se a THREAD ainda respira — para não abrir um fd por
        cima dela — pergunta a `_corrida_viva`, e é o que `subir()` faz.
        """
        parar = self._parar
        return self._corrida_viva() and (parar is None or not parar.is_set())

    def _corrida_viva(self) -> bool:
        """A thread da última corrida ainda respira? (Mesmo já mandada parar.)"""
        thread = self._thread
        return thread is not None and thread.is_alive()

    def subir(self) -> bool:
        """Abre o hidraw, monta a bomba e põe o laço numa thread. Idempotente."""
        if self.esta_de_pe():
            return True
        # A CORRIDA ANTERIOR AINDA ESTÁ MORRENDO — 10/09/2026, e subir por cima
        # dela é o defeito. `descer()` desiste do `join` depois do prazo, e uma
        # thread presa num `read` bloqueante da fonte continua viva: abrir um fd
        # novo aqui dava ao kernel o MESMO número recém-liberado, e as duas
        # corridas passavam a escrever no mesmo descritor, ao dobro da cadência.
        if self._corrida_viva():
            self.motivo = (
                "a ponte anterior deste controle ainda está descendo; "
                "não subo por cima dela"
            )
            logger.info("som_radio_ponte_anterior_viva", uniq=self.uniq)
            return False
        pode, porque = a_ponte_do_radio_pode_subir()
        if not pode:
            self.motivo = porque
            logger.info("som_radio_ponte_sem_opus", uniq=self.uniq, motivo=porque)
            return False
        fd = self._abrir_hidraw()
        if fd is None:
            self.motivo = "não consegui abrir o hidraw deste controle"
            logger.info("som_radio_ponte_sem_hidraw", uniq=self.uniq)
            return False
        parar = threading.Event()
        self._parar = parar
        # AS DUAS FONTES PASSAM PELO OUVIDO — A-HAPTICA-POR-AUDIO-E-O-ALTO-
        # FALANTE-CHEGAM-AO-RADIO-01. A que o arranjo leva ao rádio é lida pela
        # bomba; a outra, por um fio só de escuta (:meth:`_escutar`), que também
        # esvazia o cano do gravador que ninguém lia no modo da háptica.
        fonte_do_som = fonte_que_ouve(self._fonte, self._no_do_som)
        fonte_da_haptica = (
            fonte_que_ouve(
                self._fonte_da_haptica, self._no_da_haptica, canais=CANAIS_DA_HAPTICA
            )
            if self._fonte_da_haptica is not None
            else None
        )
        haptica_no_ar = bool(self.arranjo.len_haptico)
        self._bomba = BombaDeSomPeloRadio(
            arranjo=self.arranjo,
            fonte=fonte_do_som,
            escritor=escritor_de_hidraw(fd),
            tag_audio=self.rota,
            seco=self._seco,
            com_microfone=self.com_microfone,
            fonte_haptica=fonte_da_haptica if haptica_no_ar else None,
            vaga=self._vaga,
            so_com_sinal=self.so_com_sinal,
            relogio=self._relogio,
            ganho_da_haptica=self.ganho_da_haptica,
        )
        # O fd e o sinal VÃO COM A THREAD, e é isso que impede a corrida velha
        # de escrever (ou de fechar) o descritor da corrida nova.
        self._thread = threading.Thread(
            target=self._laco,
            args=(fd, parar),
            name=f"som-radio-{self.uniq[:6]}",
            daemon=True,
        )
        self._thread.start()
        so_ouvir, tamanho = (
            (fonte_do_som if self._no_do_som else None, BYTES_DE_PCM_POR_QUADRO)
            if haptica_no_ar
            else (
                fonte_da_haptica if self._no_da_haptica else None,
                QUADROS_POR_BLOCO_HAPTICO * 2 * CANAIS_DA_HAPTICA,
            )
        )
        self._ouvinte = None
        if so_ouvir is not None:
            self._ouvinte = threading.Thread(
                target=self._escutar,
                args=(so_ouvir, tamanho, parar),
                name=f"som-ouvido-{self.uniq[:6]}",
                daemon=True,
            )
            self._ouvinte.start()
        self.motivo = ""
        if self._vaga is not None:
            self._vaga.subiu(
                "vibracao" if self.arranjo is ARRANJO_HAPTICA_032 else "som"
            )
        # A SUBIDA NÃO DIZ CADÊNCIA — 29/09/2026. Esta linha imprimia
        # `reports_por_segundo=93.75`, que era a constante do arranjo e não o
        # que a ponte fazia: em 27/09 ela disse 93,75 sobre uma ponte a 100/s,
        # e ninguém viu. O número medido sai na linha de saída do `_laco`.
        logger.info(
            "som_radio_ponte_de_pe",
            uniq=self.uniq,
            arranjo=self.arranjo.nome,
        )
        return True

    def _laco(self, fd: int, parar: threading.Event) -> None:
        """O laço da bomba, até mandarem parar ou a fonte secar.

        **O ritmo é o da FONTE, e o laço não dorme**: o monitor do nó entrega
        no tempo real, e pedir um report bloqueia até o nó ter tocado as
        amostras dele na taxa do gravador. É a taxa que põe a ponte na cadência
        do aparelho (:data:`TAXA_DA_FONTE_DO_SOM`, 93,75 reports/s); um
        `sleep` aqui somaria um segundo relógio ao do jogo.

        **AO SAIR, ELE DIZ O QUE FEZ** (`som_radio_ponte_saiu`): os segundos
        de pé, as leituras da fonte por segundo (os reports calados inclusive:
        é o ritmo que a fonte impôs), as escritas que o kernel aceitou e os
        quadros cedidos. É o número que a próxima bancada lê, contado pelo
        relógio da bomba.
        """
        bomba = self._bomba
        if bomba is None:
            os.close(fd)
            self._soltar_a_vaga("a ponte não montou a bomba")
            return
        por_que = "a ponte desceu"
        relogio = bomba.relogio
        comeco = relogio()
        leituras = 0
        try:
            while not parar.is_set():
                report = bomba.um_report()
                if report is None:
                    logger.info("som_radio_fonte_secou", uniq=self.uniq)
                    por_que = "a fonte do som secou"
                    break
                leituras += 1
                if report and not bomba.escrever(report):
                    if bomba.fila_parada:
                        # O TETO DE CEDER (GOVERNADOR-DO-RADIO-01): não é o
                        # aparelho sumindo, é o adaptador sem drenar. O motivo
                        # certo fica na ponte, e a ponte sob demanda a religa.
                        self.motivo = MOTIVO_FILA_PARADA
                        por_que = MOTIVO_FILA_PARADA
                        logger.info("som_radio_ponte_caiu_na_fila_parada", uniq=self.uniq)
                    else:
                        por_que = "a escrita foi recusada"
                        logger.info("som_radio_escrita_recusada", uniq=self.uniq)
                    break
        finally:
            # O FD É DESTA CORRIDA, e ela fecha o DELA. Fechar `self._fd` aqui
            # era o quarto elo do defeito de 10/09: a thread velha, ao sair,
            # fechava o descritor que a ponte NOVA tinha acabado de abrir.
            try:
                os.close(fd)
            except OSError:
                logger.debug("som_radio_fd_ja_fechado", uniq=self.uniq)
            self._dizer_o_que_fez(bomba, por_que, comeco, leituras)
            # A VAGA SAI COM A CORRIDA, e só com ela: enquanto a thread
            # respira, a ponte ainda pode pôr bytes no ar.
            self._soltar_a_vaga(por_que)

    def _escutar(
        self, fonte: Callable[[int], bytes], tamanho: int, parar: threading.Event
    ) -> None:
        """Lê a fonte que o arranjo não leva ao rádio, só para o :data:`OUVIDO`.

        Nada vai ao fio: o escritor do controle continua sendo UM, o laço da
        bomba. Sai quando mandam parar ou quando a fonte seca (o gravador foi
        colhido no :meth:`descer`).
        """
        try:
            while not parar.is_set():
                if not fonte(tamanho):
                    break
        except Exception:  # o ouvido nunca derruba a ponte
            logger.debug("som_radio_ouvido_caiu", uniq=self.uniq, exc_info=True)

    def _dizer_o_que_fez(
        self, bomba: BombaDeSomPeloRadio, por_que: str, comeco: float, leituras: int
    ) -> None:
        """A linha de saída da ponte, com o que se contou. Nunca levanta.

        O relógio é lido AQUI DENTRO, e não na chamada: ela mora no `finally`
        do laço, antes de a vaga voltar ao governador, e um relógio que
        levantasse ali deixaria a vaga presa.
        """
        try:
            segundos = bomba.relogio() - comeco
            contagem = bomba.contagem
            contagem.segundos = segundos
            logger.info(
                "som_radio_ponte_saiu",
                uniq=self.uniq,
                arranjo=self.arranjo.nome,
                por_que=por_que,
                segundos_de_pe=round(segundos, 3),
                leituras=leituras,
                leituras_por_segundo=round(leituras / segundos, 2) if segundos > 0 else 0.0,
                escritas_aceitas=contagem.escritas_aceitas_pelo_kernel,
                calados=contagem.reports_calados,
                cedidos=(
                    contagem.quadros_cedidos_por_fila_cheia
                    + contagem.quadros_cedidos_ao_governador
                ),
            )
        except Exception:  # o diário nunca derruba a ponte
            logger.debug("som_radio_saida_nao_contada", uniq=self.uniq, exc_info=True)

    def _soltar_a_vaga(self, por_que: str) -> None:
        """Devolve a vaga ao governador. Idempotente, nunca levanta."""
        vaga = self._vaga
        if vaga is None:
            return
        try:
            vaga.soltar(por_que)
        except Exception:  # o diário nunca derruba a ponte
            logger.debug("som_radio_vaga_nao_saiu", uniq=self.uniq, exc_info=True)

    def terminou_sozinha(self) -> bool:
        """A corrida acabou SEM que alguém mandasse descer?

        A fonte secou, a escrita foi recusada, ou o teto de ceder derrubou a
        ponte (:data:`MOTIVO_FILA_PARADA`). O subsystem recolhe a ponte que
        terminou sozinha para a ponte sob demanda poder subir de novo, em vez
        de guardar para sempre uma ponte morta no lugar da viva.
        """
        thread = self._thread
        parar = self._parar
        return (
            thread is not None
            and not thread.is_alive()
            and (parar is None or not parar.is_set())
        )

    def descer(self, *, esperar_s: float = 1.0) -> bool:
        """Para o laço e espera a thread juntar. Idempotente.

        Devolve `True` se a corrida acabou de verdade. `False` diz que a thread
        NÃO morreu no prazo — e aí a ponte continua se declarando de pé, de
        propósito: `esta_de_pe()` lendo `is_alive()` é o que impede um `subir()`
        seguinte de abrir um fd por cima de uma corrida ainda viva.

        **QUEM FECHA O FD É A THREAD**, no `finally` do laço. Fechá-lo aqui,
        depois de um `join` que estourou, entregava ao kernel um número que a
        corrida viva ainda usava — e o próximo `open` de qualquer parte do
        daemon receberia esse mesmo número, com os 334 B do report indo para
        dentro dele.

        **O GRAVADOR É COLHIDO AQUI, e não só avisado — SOM-TRAVA-NA-QUEDA-01,
        13/09/2026.** Até esta data este método só mandava `terminate` ao
        `pw-record`. Na queda do controle o laço já saiu (a escrita no hidraw
        foi recusada), ninguém lê o cano, ele enche em 0,34 s, e o SIGTERM fica
        pendente para sempre: medido no estudo da sprint, este método voltava
        em 0 ms com o gravador vivo, e o gravador sobrevivia ao nó. Quem
        derruba agora é
        :func:`~hefesto_dualsense4unix.integrations.filho_de_som.derrubar_leitor_de_pipe`,
        na ordem medida: TERM, `join` desta thread com `esperar_s`, o `stdout`
        fechado SÓ com o laço já parado (SIGPIPE em 1,1 ms), `wait`, KILL,
        `join` de novo. Com o laço vivo o `stdout` não fecha, pela mesma razão
        do fd do hidraw acima. Como ele morreu vai para o diário.
        """
        from hefesto_dualsense4unix.integrations.filho_de_som import (
            derrubar_leitor_de_pipe,
        )

        parar = self._parar
        if parar is not None:
            parar.set()
        gravador, self._gravador = self._gravador, None
        # O GRAVADOR DA HÁPTICA MORRE JUNTO, e pela mesma razão do outro: um
        # `pw-record` órfão continua lendo o monitor depois de a ponte cair, e
        # o próximo `subir()` acharia a fonte já consumida. Ele é colhido
        # ANTES, porque quem segura a thread é a leitura bloqueante — e no
        # arranjo da háptica a fonte que bloqueia é esta.
        #
        # O GRAVADOR QUE SÓ SE ESCUTA (A-HAPTICA-POR-AUDIO-E-O-ALTO-FALANTE-
        # CHEGAM-AO-RADIO-01) tem por leitor o fio do ouvido, e não o laço: o
        # `stdout` dele só fecha com o ouvido parado, pela regra do passo 3 do
        # `filho_de_som` — um fd fechado sob uma leitura viva pode renascer
        # como o cano de outra ponte.
        ouvinte = self._ouvinte
        haptica_no_ar = bool(self.arranjo.len_haptico)
        haptico, self._gravador_da_haptica = self._gravador_da_haptica, None
        if haptico is not None:
            derrubar_leitor_de_pipe(
                haptico, leitor=None if haptica_no_ar else ouvinte, junta_s=esperar_s
            )
            logger.info("haptica_radio_gravador_colhido", uniq=self.uniq)
        thread = self._thread
        if gravador is not None:
            como = derrubar_leitor_de_pipe(
                gravador, leitor=ouvinte if haptica_no_ar else thread, junta_s=esperar_s
            )
            self.como_morreu_o_gravador = como
            logger.info(
                "som_radio_gravador_colhido",
                uniq=self.uniq,
                codigo=como.codigo,
                por=como.por,
                ms=como.ms,
                insistiu=como.insistiu,
            )

        if thread is None:
            # Nunca correu: a vaga, se havia, sai aqui — a corrida que a
            # soltaria não existe.
            self._soltar_a_vaga("a ponte não subiu")
            return True
        if thread.is_alive() and (gravador is None or haptica_no_ar):
            thread.join(timeout=esperar_s)
        if thread.is_alive():
            logger.info(
                "som_radio_ponte_nao_desceu", uniq=self.uniq, esperou_s=esperar_s
            )
            return False
        self._thread = None
        self._parar = None
        return True

    @property
    def contagem(self) -> ContagemDaBomba | None:
        """A contagem da bomba — `None` se ela nunca subiu."""
        return self._bomba.contagem if self._bomba is not None else None


#: Rádio, e a ponte host→controle não está de pé NESTE MOMENTO. **Não é falha
#: do aparelho** — o alto-falante existe, ela já o OUVIU pelo cabo (rota 3,
#: orelha dela, 02/08/2026) e **pelo rádio** (70 s contínuos, 10/09/2026).
#:
#: **A FRASE ANTERIOR CADUCOU EM 10/09/2026, e ela dizia uma coisa falsa.** O
#: texto era: *"o Hefesto sabe por qual canal mandar, mas ainda não sabe montar
#: o pacote de áudio que o controle entende sem fio"*. **Ele sabe** — é o
#: :data:`ARRANJO_035`, medido com som audível. Enquanto a frase viveu, a tela
#: dela atribuía ao aparelho um limite que era nosso.
#:
#: A frase de hoje diz o que é verdade: o caminho existe, e a ponte deste
#: controle não está no ar agora. Quando a razão for conhecida (falta a
#: `libopus`, o hidraw não abriu), quem a tem é
#: :attr:`PonteDeSomPorRadio.motivo` — e ela é mais precisa que este texto.
MOTIVO_NO_SEM_PONTE_NO_RADIO = (
    "o som do PC ainda não está saindo neste controle pelo rádio — o caminho "
    "existe e já foi ouvido, e o que falta é a ponte deste controle subir. "
    "Ligue-o no cabo para ouvir por ele enquanto isso."
)

#: E O CASO EM QUE O CONHECIMENTO NÃO EXISTISSE — a frase que a tela mostraria
#: se :func:`a_ponte_do_radio_sabe_montar` voltasse a responder `False`. Ela é
#: a frase que viveu até 10/09/2026, guardada aqui com a razão certa: *não é o
#: aparelho que não pode; somos nós que não sabemos*. Enquanto ela existir
#: como constante, ninguém precisa redigitá-la de memória — e a diferença
#: entre os dois recados fica ONDE ela pertence, que é no código que decide.
MOTIVO_NO_SEM_SABER_MONTAR = (
    "o Hefesto ainda não sabe montar o pacote de áudio que este controle "
    "entende sem fio. Não é limite do aparelho: ligue-o no cabo para ouvir "
    "por ele enquanto isso."
)

#: Cabo, e o sistema não publicou placa de som atribuível a este controle. É o
#: caso do controle recém-ligado, e o do cabo que só alimenta.
MOTIVO_NO_SEM_PLACA_NO_CABO = (
    "o sistema ainda não publicou a placa de som deste controle, e sem ela não "
    "há por onde o som entrar. Reconecte o cabo do controle."
)

#: Nem assento nem controle: não há nó nenhum de que falar.
MOTIVO_NO_SEM_ASSENTO = (
    "este controle ainda não tem um lugar de jogador, e o alto-falante leva o "
    "número do lugar. Reconecte o controle."
)

#: Por onde o nó entrega, quando entrega. ``""`` é "não entrega".
POR_CABO = "cabo"
POR_RADIO = "radio"

#: Os dois transportes, com a palavra do sysfs (a da TELA é *cabo* e *rádio*).
TRANSPORTE_CABO = "usb"
TRANSPORTE_RADIO = "bt"

#: Toda palavra que esta casa usa para dizer *"este controle está no ar"* —
#: e são QUATRO, escritas em lugares diferentes por gente diferente.
#:
#: **ISTO NASCEU DE UM DEFEITO MEDIDO EM 09/09/2026**, na primeira passada seca
#: com os quatro DualSense dela na mesa. ``daemon/subsystems/alto_falante
#: .ControleNaLista.transporte`` diz ``"rádio"`` (a palavra da TELA, com
#: acento); ``app/audio_saida`` diz ``"bt"`` (a palavra do ``state_full``). O
#: ``rota_do_no`` comparava com UMA delas, então os dois controles do rádio
#: caíam no ramo do CABO e recebiam a frase errada:
#:
#:     "o sistema ainda não publicou a placa de som deste controle (…)
#:      Reconecte o cabo do controle."
#:
#: — mandando ela mexer num cabo que não existe, quando a verdade é que a ponte
#: de rádio ainda não monta o pacote de áudio. **A frase certa é a metade do
#: valor do nó sem rota**, e uma comparação de texto a trocava em silêncio.
_PALAVRAS_DE_RADIO = frozenset({"bt", "radio", "rádio", "bluetooth"})


def e_radio(transporte: str) -> bool:
    """Este transporte é o rádio? Aceita as quatro palavras da casa.

    Peneira e não tabela de tradução de propósito: a pergunta que esta camada
    faz é binária, e uma tabela convidaria alguém a guardar a palavra traduzida
    — que é como o transporte entra na identidade do nó, o defeito que ele
    existe para não ter.
    """
    return str(transporte or "").strip().lower() in _PALAVRAS_DE_RADIO

#: Os canais do sink do controle por onde o alto-falante interno toca. O mapa
#: (``docs/data/mapa-controles.csv``, ``audio.alto_falante@dualsense``,
#: ``cabo_canal``) registra: *canais 1-2 do sink
#: ``alsa_output.usb-...analog-surround-40``*. Numa placa ``surround-40`` os
#: canais 1 e 2 são ``front-left`` e ``front-right`` — é este o nome que o
#: PipeWire entende, e por isso o número da célula vira nome aqui, sem virar
#: uma segunda verdade.
CANAIS_DO_ALTO_FALANTE = "front-left,front-right"


@dataclass(frozen=True)
class RotaDoNo:
    """Para onde o nó entrega — e, quando não entrega, a frase que diz por quê.

    NÃO É ``bool``: um ``False`` cru vira "não aconteceu nada" na tela, que é o
    silêncio que ela reclamou.
    """

    tem_rota: bool
    sink: str = ""
    por_onde: str = ""
    motivo: str = ""
    fonte: str = FONTE_PADRAO
    monitor_do_mix: str = ""


def assinatura_da_rota(rota: RotaDoNo | None) -> tuple[bool, str, str, str]:
    """A identidade ESTÁVEL de uma rota: mudou isto, a fiação é outra.

    Quem a usa é :meth:`SinkVirtualPipeWire.religar`, para responder *"o que
    está ligado ainda é o que o perfil pede?"* sem tocar no nó quando a
    resposta é sim.

    **O QUE FICA DE FORA É METADE DO VALOR DESTA FUNÇÃO.**

    ``monitor_do_mix`` fica de fora, e a razão é medida: ele é o monitor da
    SAÍDA PADRÃO do sistema. Muda quando ela troca o som da TV para o fone, e
    vira ``""`` sempre que o servidor de som hesita
    (:func:`monitor_da_saida_padrao` recusa em recuo). Compará-lo poria a
    varredura a religar o nó a cada troca de saída dela — e, com o servidor
    soluçando, a derrubar o ``module-loopback`` que estava funcionando por
    causa de um ``""`` de dois segundos.

    ``motivo`` fica de fora pela mesma família: é TEXTO para a tela, e frase
    nova não é fiação nova.

    **O QUE ISSO DEIXA ABERTO, escrito para ninguém descobrir sozinho:** um nó
    que nasceu em ``mix`` com o servidor mudo não achou monitor, logo não ligou
    o loopback do mix, e a assinatura dele já diz ``mix`` — a varredura não vai
    religá-lo. Ele espera a próxima troca dela. O preço do contrário seria
    religar a cada soluço do servidor, que custa o som que está tocando.
    """
    if rota is None:
        return (False, "", "", "")
    return (
        bool(rota.tem_rota),
        str(rota.por_onde or ""),
        str(rota.sink or ""),
        str(rota.fonte or ""),
    )


def _sink_proprio_vivo(uniq: str, saida_curta: str) -> str:
    """``hefesto_som_<hex6>`` deste controle, se ele estiver na lista viva.

    Lê a MESMA saída de ``pactl list sinks short`` que o chamador já pediu — não
    há segunda leitura do servidor. O nome vem de :func:`nome_do_sink`, o dono
    único, e a conferência é por campo exato: um ``in`` na string casaria
    ``hefesto_som_0000f0`` dentro de ``hefesto_som_0000f0.monitor`` de uma lista
    de sources, e o monitor não é lugar para onde se manda som.
    """
    nome = nome_do_sink(uniq)
    if not nome:
        return ""
    for linha in saida_curta.splitlines():
        campos = linha.split("\t")
        if len(campos) >= 2 and campos[1].strip() == nome:
            return nome
    return ""


def sink_do_controle(
    uniq: str,
    uniqs_na_mesa: Sequence[str] = (),
    *,
    runner: Callable[[list[str]], str | None] | None = None,
) -> str:
    """O sink de SAÍDA deste controle — ``""`` quando não dá para saber.

    Quem DECIDE é ``fontes_de_captura.escolher_sink``; aqui só se juntam os
    ingredientes (a lista viva de sinks e o casamento por dispositivo USB).
    Escrever uma segunda regra de atribuição seria dar ao alto-falante do
    controle errado o som do PC.

    ``""`` é resposta honesta e frequente: é o RÁDIO.
    """
    from hefesto_dualsense4unix.integrations.fontes_de_captura import (
        CasamentoUSB,
        escolher_sink,
        sinks_dualsense,
    )

    if not uniq:
        return ""
    if _o_recuo().mudo():  # o servidor em recuo: o «não sei» vem sem esperar o prazo
        return ""
    ler = runner if runner is not None else _rodar
    curtos = ler(["pactl", "list", "sinks", "short"]) or ""
    # O NÓ QUE ESTA CASA PUBLICA CONTA COMO PLACA — 10/09/2026, queixa dela.
    # Antes desta linha a resposta pelo RÁDIO era `""` *enquanto o som do PC
    # saía pelo controle*: a ponte 0x35 lê o monitor de `hefesto_som_<hex6>`,
    # que o `AltoFalanteSubsystem` cria por controle, e três lugares que
    # perguntam "qual é o sink deste controle?" só sabiam dos `alsa_output` da
    # Sony. Daí a frase «este controle não publica placa de som» na tela dela
    # com a música tocando, o "Todo o som do PC" recusando e a onda do
    # alto-falante sem leitura — tudo pela mesma pergunta mal respondida.
    #
    # É RECUO, e não preferência: no CABO quem manda continua sendo
    # `escolher_sink` sobre as placas de verdade, porque lá o nó do Hefesto é
    # só a boca de um `module-loopback` que termina naquela mesma placa.
    proprio = _sink_proprio_vivo(uniq, curtos)
    sinks = sinks_dualsense(curtos)
    if not sinks:
        return proprio
    conhecidos = list(uniqs_na_mesa) or [uniq]
    usb: CasamentoUSB | None = None
    with contextlib.suppress(Exception):
        from hefesto_dualsense4unix.integrations.usb_pai import (
            nos_e_sysfs,
            usb_pai_por_no,
            usb_pai_por_uniq,
        )

        longa = ler(["pactl", "list", "sinks"]) or ""
        if longa.strip():
            usb = CasamentoUSB(
                por_uniq=usb_pai_por_uniq(conhecidos),
                por_no=usb_pai_por_no(nos_e_sysfs(longa)),
            )
    return escolher_sink(sinks, uniq, conhecidos, usb) or proprio


def monitor_da_saida_padrao(
    *, runner: Callable[[list[str]], str | None] | None = None
) -> str:
    """O monitor da saída padrão do sistema — a fonte do «HDMI completo».

    ``""`` quando o servidor não responde, e o ``""`` é recusa: ligar um
    loopback com origem vazia é o mesmo defeito do ``paplay --device=`` que
    este produto já pagou — o comando é aceito e o som vai para outro lugar.
    """
    if _o_recuo().mudo():  # o servidor em recuo: a mesma recusa, sem esperar o prazo
        return ""
    ler = runner if runner is not None else _rodar
    padrao = (ler(["pactl", "get-default-sink"]) or "").strip()
    if not padrao or padrao.startswith("@"):
        return ""
    return f"{padrao}.monitor"


def o_mix_fecha_laco(id_do_no: str, sink: str, monitor: str) -> bool:
    """Ligar o mix deste monitor ao nó realimentaria o próprio som? PURA.

    O «No controle e na TV» é um ``module-loopback`` do monitor da SAÍDA PADRÃO
    para o nó. Na máquina dela a saída padrão é o HDMI e o fio é inofensivo;
    numa máquina em que a saída padrão é o PRÓPRIO controle, o fio fecha um
    laço de realimentação, e não havia trava em lugar nenhum:

    * no rádio, ``hefesto_som_X.monitor → hefesto_som_X`` — a saída padrão é o
      nó (ela escolheu «Alto-falante do Controle N» nas configurações de som);
    * no cabo, ``D.monitor → hefesto_som_X → D`` — a saída padrão é a placa USB
      do controle, que o WirePlumber elege sozinho (``priority.session`` 1109,
      acima do HDMI e da placa-mãe) ou que vence quando o fone está plugado nele.

    **SÓ ESSES DOIS FECHAM CICLO**, e a trava não vai além deles: o monitor do
    nó ou da placa de OUTRO controle termina no alto-falante DESTE, sem voltar.
    Recusar ``hefesto_som_*`` ou qualquer placa de DualSense tiraria o mix de
    quem joga com a saída num controle e o som no outro.

    Inferido da leitura do código, não medido na orelha — a mesa dela não
    reproduz o caso, porque a saída padrão lá é o HDMI.
    """
    if not monitor:
        return False
    if id_do_no and monitor == f"{id_do_no}.monitor":
        return True
    return bool(sink) and monitor == f"{sink}.monitor"


#: O último monitor recusado por laço, por controle. Existe só para o aviso sair
#: UMA vez por mudança: :func:`rota_do_no` roda a cada varredura de nó vivo
#: (``RECONCILIA_S``), e a mesma linha a cada cinco segundos enterraria o resto
#: do journal enquanto a saída padrão dela continuar sendo o controle.
_LACO_AVISADO: dict[str, str] = {}


def _mix_sem_laco(uniq: str, sink: str, monitor: str) -> str:
    """O monitor do mix, ou ``""`` quando ele fecharia laço com este nó."""
    chave = so_hex(str(uniq)) or str(uniq)
    if not o_mix_fecha_laco(nome_do_sink(uniq), sink, monitor):
        _LACO_AVISADO.pop(chave, None)
        return monitor
    if _LACO_AVISADO.get(chave) != monitor:
        _LACO_AVISADO[chave] = monitor
        logger.info(
            "som_mix_recusado_por_laco", uniq=uniq, monitor=monitor, sink=sink or None
        )
    return ""


def rota_do_no(
    uniq: str,
    transporte: str = TRANSPORTE_CABO,
    uniqs_na_mesa: Sequence[str] = (),
    *,
    fonte: str = FONTE_PADRAO,
    ponte_do_radio: Callable[[], bool] | None = None,
    runner: Callable[[list[str]], str | None] | None = None,
) -> RotaDoNo:
    """Onde este nó entrega o áudio — ou a frase de por que ele não entrega.

    **No cabo** ele entrega nos canais 1-2 do sink USB DAQUELE controle, e quem
    resolve o sink é :func:`sink_do_controle` — pela identidade, nunca pelo
    texto do nome. Um ``startswith("alsa_output.usb-")`` aqui entrega o som do
    P2 no alto-falante do P1 assim que há dois no cabo.

    **No rádio** ele entrega à ponte host→controle quando ela existir —
    ``ponte_do_radio`` é quem responde se ela está de pé. ``None`` é o estado
    de hoje e o padrão de propósito: enquanto o payload dos degraus de OUTPUT
    por rádio não estiver identificado, quem chamar sem passar nada recebe a
    recusa honesta, e não um silêncio.
    """
    fonte = fonte if fonte in (FONTE_MIX, FONTE_SFX) else FONTE_PADRAO
    monitor = (
        monitor_da_saida_padrao(runner=runner) if fonte == FONTE_MIX else ""
    )
    if not uniq:
        return RotaDoNo(False, motivo=MOTIVO_NO_SEM_ASSENTO, fonte=fonte)
    if e_radio(transporte):
        if ponte_do_radio is not None and ponte_do_radio():
            # O mix que fecharia laço sai daqui com o monitor VAZIO e um aviso
            # no log, sem frase nova para a tela: `motivo` é texto dela. Ver
            # `o_mix_fecha_laco`, e a limitação herdada em `argv_das_rotas`.
            return RotaDoNo(
                True,
                por_onde=POR_RADIO,
                fonte=fonte,
                monitor_do_mix=_mix_sem_laco(uniq, "", monitor),
            )
        # DOIS «NÃO» DIFERENTES, E A TELA TEM DE SABER QUAL É — 10/09/2026.
        # *"não sei montar o pacote"* e *"sei, e a ponte deste controle não
        # está no ar"* pedem recados diferentes: o primeiro é limite NOSSO, o
        # segundo é estado de agora. Juntá-los foi o que fez a tela dela
        # atribuir ao aparelho, por semanas, um limite que era do produto.
        motivo = (
            MOTIVO_NO_SEM_PONTE_NO_RADIO
            if a_ponte_do_radio_sabe_montar()
            else MOTIVO_NO_SEM_SABER_MONTAR
        )
        return RotaDoNo(False, motivo=motivo, fonte=fonte)
    alvo = sink_do_controle(uniq, uniqs_na_mesa, runner=runner)
    if not alvo:
        return RotaDoNo(False, motivo=MOTIVO_NO_SEM_PLACA_NO_CABO, fonte=fonte)
    return RotaDoNo(
        True,
        sink=alvo,
        por_onde=POR_CABO,
        fonte=fonte,
        monitor_do_mix=_mix_sem_laco(uniq, alvo, monitor),
    )


def argv_para_ligar_o_no(id_do_no: str, sink: str) -> tuple[str, ...]:
    """O comando que leva o que entrar no nó até o alto-falante do controle."""
    return (
        "pactl",
        "load-module",
        "module-loopback",
        f"source={id_do_no}.monitor",
        f"sink={sink}",
        f"channel_map={CANAIS_DO_ALTO_FALANTE}",
    )


def argv_para_ligar_o_mix(id_do_no: str, monitor: str) -> tuple[str, ...]:
    """O comando que faz o mix inteiro do PC cair TAMBÉM neste controle.

    É o *«HDMI completo»* dela: a origem é o monitor da SAÍDA PADRÃO, e o
    destino é o nó do controle. O sentido é o contrário do de
    :func:`argv_para_ligar_o_no`, e trocar os dois manda o som do controle para
    a televisão dela.
    """
    return (
        "pactl",
        "load-module",
        "module-loopback",
        f"source={monitor}",
        f"sink={id_do_no}",
    )


def argv_das_rotas(id_do_no: str, rota: RotaDoNo) -> tuple[tuple[str, ...], ...]:
    """Os ``module-loopback`` desta rota, na ordem em que sobem — () se não há.

    A SAÍDA primeiro e a FONTE depois, e a ordem é medida em consequência: com
    o mix entrando antes de haver por onde sair, o PCM do sistema inteiro fica
    parado no nó por um instante. Sem rota, tupla vazia — o nó existe e não
    engole nada de ninguém.

    **A TRAVA DO LAÇO MORA AQUI**, e não só em :func:`rota_do_no`: esta é a
    função pura por onde passa quem liga a rota
    (:meth:`SinkVirtualPipeWire._ligar_a_rota`), e uma ``RotaDoNo`` montada à
    mão chega aqui sem ter passado por lá. Ver :func:`o_mix_fecha_laco`. (O
    segundo chamador, o plano da janela em ``app/audio_saida``, saiu em
    28/09/2026: ninguém o executava.)

    **A LIMITAÇÃO HERDADA, escrita para ninguém descobrir sozinho:**
    :func:`assinatura_da_rota` ignora ``monitor_do_mix``, então um nó que foi
    religado com o mix recusado por laço não religa sozinho quando ela devolve a
    saída padrão à TV — ele espera a próxima troca de fonte dela. É o mesmo
    caso, já documentado lá, do nó que nasceu em ``mix`` com o servidor mudo.
    """
    if not id_do_no or not rota.tem_rota:
        return ()
    comandos: list[tuple[str, ...]] = []
    if rota.sink:
        comandos.append(argv_para_ligar_o_no(id_do_no, rota.sink))
    if (
        rota.fonte == FONTE_MIX
        and rota.monitor_do_mix
        and not o_mix_fecha_laco(id_do_no, rota.sink, rota.monitor_do_mix)
    ):
        comandos.append(argv_para_ligar_o_mix(id_do_no, rota.monitor_do_mix))
    return tuple(comandos)


def descricao_do_alto_falante(uniq: str) -> str:
    """«Alto-falante do Controle N (DualSense Wireless Controller)», sem o endereço dela.

    A forma — com o sufixo da Sony desde 23/09/2026 — é de
    :func:`rotulo_do_alto_falante`; aqui só se resolve o assento.

    Gêmea de ``dualsense_bt_audio.descricao_do_microfone``, e o gêmeo não é
    coincidência: o assento vem do MESMO numerador
    (``dualsense_bt_audio.numero_do_assento``), instalado por gancho pelo
    subsystem que estiver de pé. Escrever um segundo numerador aqui poria o
    mesmo controle no assento 2 na lista de entrada e no 3 na de saída.

    **Sem número não se inventa número.** Uma lista com dois «Alto-falante do
    Controle 1» mente sobre qual é qual; uma com dois «Alto-falante do
    Controle» só diz que o assento ainda não é sabido.

    **ISTO RESPONDE «AGORA», E O NÓ GUARDA «QUANDO NASCEU»** — e confundir as
    duas coisas foi o defeito que ela ouviu em 20/09/2026, em teste cego: o
    «Alto-falante do Controle 3» saía no Player 1. O ``device.description`` de
    um ``module-null-sink`` é fixado no ``load-module`` e **não se reescreve**
    (não há ``update-sink-proplist`` no ``pactl`` do PipeWire — medido). Quem
    mantém o rótulo do nó VIVO igual ao que esta função responde é
    ``daemon/subsystems/alto_falante.GerenciadorDeNosDeSom._o_rotulo_envelheceu``,
    que republica o nó; a regra de quando isso vale está em
    ``dualsense_bt_audio.rotulo_envelheceu``.
    """
    from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
        numero_do_assento,
    )

    numero = numero_do_assento(str(uniq or ""))
    return rotulo_do_alto_falante(numero)


def rotulo_do_alto_falante(numero: int | None) -> str:
    """A FORMA A — «Alto-falante do Controle N (DualSense Wireless Controller)».

    **Decisão dela de 23/09/2026** (A-FORJA-VALIDA-O-SOM-01, E6): o nome dela
    fica na frente, e o sufixo é o ``iProduct`` da Sony, a string que um jogo
    procura. Sob Proton esta string É o nome do endpoint
    (``winepulse.drv/pulse.c``, ``get_device_name``); sem o sufixo o nó existe e
    jogo nenhum o reconhece. A mesma forma vale para o microfone
    (``dualsense_bt_audio.descricao_do_microfone``), os quatro controles, o
    cabo e o BT.

    UM DONO da grafia: quem nomeia o nó é :func:`descricao_do_alto_falante`
    (o daemon, pelo ``uniq``). O segundo caminho, o da janela pelo assento
    (``app/audio_saida.nome_do_alto_falante``), saiu em 28/09/2026 com o plano
    que ninguém executava; duas grafias seriam dois nomes para o mesmo nó.

    ``None``, ``bool`` e número que não seja positivo valem como *"não sei o
    assento"*: sem número não se inventa número.
    """
    from hefesto_dualsense4unix.integrations.vestido_de_dualsense import (
        com_o_nome_da_sony,
    )

    base = NOME_DO_ALTO_FALANTE_DO_CONTROLE
    if isinstance(numero, int) and not isinstance(numero, bool) and numero > 0:
        base = f"{base} {numero}"
    return com_o_nome_da_sony(base)


# ---------------------------------------------------------------------------
# O RECUO DO SERVIDOR — SOM-RECUO-01 (13/09/2026)
#
# NO FIM DO MÓDULO de propósito: o mapa e o `docs/data/ensaios.csv` citam
# linhas deste arquivo, e código novo enfiado lá em cima envelhece as citações.
# ---------------------------------------------------------------------------

if TYPE_CHECKING:
    from hefesto_dualsense4unix.integrations.dualsense_bt_audio import RecuoDoPactl

#: A SONDAGEM do som: a pergunta mais barata que o ``pipewire-pulse`` responde,
#: e a mesma com que quem coordena mediu o travamento de 13/09/2026 (``pactl
#: info`` com rc=124). Só sai quando um recuo VENCEU sem resposta desde então —
#: ver :func:`_o_servidor_atende`.
_SONDAGEM = ("pactl", "info")


def _o_recuo() -> RecuoDoPactl:
    """O recuo do SERVIDOR de som — o MESMO objeto do microfone, lido na hora.

    **Ser o mesmo é a cura.** O servidor é um só: um recuo só do microfone
    deixava o som batendo na mesma porta a cada 10 s (os números estão em
    ``dualsense_bt_audio.RecuoDoPactl``). Um prazo estourado aqui cala o
    microfone no ciclo seguinte, e o dele cala este.

    Lido NA HORA, nunca copiado para um global deste módulo: a régua troca o
    ``dualsense_bt_audio.PACTL`` por um de relógio de mentira, e um ``from …
    import PACTL`` no topo congelaria o objeto de antes.
    """
    from hefesto_dualsense4unix.integrations import dualsense_bt_audio

    return dualsense_bt_audio.PACTL


def _e_pactl(argv: Sequence[str]) -> bool:
    """O recuo é do servidor de som: só o ``pactl`` entra nele."""
    return bool(argv) and argv[0] == "pactl"


def _anotar_o_prazo(argv: Sequence[str], exc: BaseException) -> None:
    """O `_rodar` viu uma exceção: se foi o PRAZO de um `pactl`, o recuo fica sabendo."""
    if _e_pactl(argv) and isinstance(exc, subprocess.TimeoutExpired):
        _o_recuo().estourou()


def _anotar_a_resposta(argv: Sequence[str]) -> None:
    """Um `pactl` saiu com rc=0: o servidor atende, e o recuo acaba."""
    if _e_pactl(argv):
        _o_recuo().respondeu()


def _com_o_recuo(
    runner: Callable[[list[str]], str | None],
) -> Callable[[list[str]], str | None]:
    """O `runner` de um nó, contando ao recuo do servidor o que houve com cada pergunta.

    O contrato mora em ``RecuoDoPactl.perguntar``, e o recuo é o de
    :func:`_o_recuo`, lido a cada pergunta.
    """

    def _perguntar(argv: list[str]) -> str | None:
        return _o_recuo().perguntar(runner, argv)

    return _perguntar


def _o_servidor_atende(runner: Callable[[list[str]], str | None], nome: str) -> bool:
    """Pode sair um `load-module` agora? O mesmo desenho do microfone.

    Três recusas, nesta ordem: sem ``pactl`` no sistema; o recuo em curso (nem
    se pergunta); e, com um recuo VENCIDO sem resposta desde então, a
    :data:`_SONDAGEM` que não respondeu. Sem recuo nenhum não há sondagem: o
    caminho de todo dia não ganha pergunta a mais.

    **O `parar()` NÃO passa por aqui, e é decisão:** o microfone deixa o módulo
    para ``VarredorDeCanaisOrfaos`` quando o servidor está mudo, e o som não
    tem varredor. Um ``module-null-sink`` deixado para trás é o fantasma de
    07/09/2026, e o prazo do descarregamento se paga uma vez por queda, não por
    ciclo.
    """
    if shutil.which("pactl") is None:
        logger.info("som_sem_pactl")
        return False
    recuo = _o_recuo()
    if recuo.mudo():
        logger.debug("som_pactl_mudo_nao_carrego", sink=nome, espera_s=recuo.espera_s)
        return False
    if recuo.espera_s > 0 and runner(list(_SONDAGEM)) is None:
        logger.debug("som_sondagem_sem_resposta", sink=nome, espera_s=recuo.espera_s)
        return False
    return True


def _enquanto_o_servidor_atende(
    comandos: Iterable[tuple[str, ...]],
) -> Iterator[tuple[str, ...]]:
    """Os comandos da rota, um a um, até um prazo estourado pôr o servidor em recuo.

    O nó já subiu quando a rota começa. Um `module-loopback` que estoura o prazo
    não pode ser seguido pelo segundo, que esperaria mais 5 s na mesma fila.
    """
    for argv in comandos:
        if _o_recuo().mudo():
            logger.debug("som_rota_espera_o_pactl", argv=" ".join(argv))
            return
        yield argv


__all__ = [
    "AMOSTRAS_POR_QUADRO",
    "ARRANJOS",
    "ARRANJO_035",
    "ARRANJO_COMMON_PRIMEIRO",
    "ARRANJO_DS5DONGLE",
    "ARRANJO_PADRAO",
    "ARRANJO_POR_NOME",
    "ARRANJO_SENSHI",
    "BITRATE_DO_ENCODER",
    "BLOCO_FONE",
    "BUFFER_QUE_TOCOU",
    "BYTES_DE_PCM_POR_QUADRO",
    "BYTES_POR_QUADRO_OPUS",
    "CANAIS_DO_ALTO_FALANTE",
    "CANAIS_DO_ENCODER",
    "CRC_BYTES",
    "DEGRAU_DO_KERNEL",
    "ENABLES_COM_MIC",
    "ENABLES_SEM_MIC",
    "ENVELOPE_BYTES",
    "FILA_CHEIA_DO_KERNEL",
    "FONTE_MIX",
    "FONTE_PADRAO",
    "FONTE_SFX",
    "GRAVADORES_DO_MONITOR",
    "HEX_DO_SUFIXO",
    "INTERVALO_DE_ENVIO_035",
    "JANELA_DO_SINAL_S",
    "LATENCIA_DO_GRAVADOR_MS",
    "MOTIVO_FILA_PARADA",
    "MOTIVO_NO_SEM_ASSENTO",
    "MOTIVO_NO_SEM_PLACA_NO_CABO",
    "MOTIVO_NO_SEM_PONTE_NO_RADIO",
    "MOTIVO_NO_SEM_SABER_MONTAR",
    "MS_POR_QUADRO",
    "NOME_DO_ALTO_FALANTE_DO_CONTROLE",
    "OFFSET_APOS_O_COMMON",
    "OFFSET_DO_COMMON",
    "ORCAMENTO_DO_DEGRAU",
    "OUVIDO",
    "POR_CABO",
    "POR_RADIO",
    "PREFIXO_SINK_DO_SOM",
    "PRIORIDADE_SESSAO_DO_SOM",
    "RECUO_PROIBIDO_DO_OUVIDO",
    "SURDO_S",
    "TAMANHO_DO_DEGRAU",
    "TAXA_DA_FONTE_DO_SOM",
    "TAXA_DA_FONTE_POR_PAPEL",
    "TAXA_DO_ENCODER",
    "TAXA_DO_OUVIDO_DA_PLACA",
    "TETO_DE_CEDER_S",
    "TRANSPORTE_CABO",
    "TRANSPORTE_RADIO",
    "VOLTA_DA_SEQUENCIA",
    "VOLUME_QUE_ELA_OUVIU",
    "Arranjo",
    "BombaDeSomPeloRadio",
    "CodificadorOpus",
    "ContagemDaBomba",
    "Diagnostico",
    "OuvidoDaPlaca",
    "OuvidoDosNos",
    "PonteDeSomPorRadio",
    "RotaDoNo",
    "SinkVirtualPipeWire",
    "a_ponte_do_radio_pode_subir",
    "a_ponte_do_radio_sabe_montar",
    "argv_das_rotas",
    "argv_do_gravador",
    "argv_para_ligar_o_mix",
    "argv_para_ligar_o_no",
    "assinatura_da_rota",
    "common_de_audio",
    "conferir_o_alvo_do_gravador",
    "controle_de_audio_035",
    "descricao_do_alto_falante",
    "diagnosticar",
    "e_radio",
    "escritor_de_hidraw",
    "fonte_com_ritmo",
    "fonte_de_arquivo",
    "fonte_do_monitor_do_no",
    "fonte_que_ouve",
    "ha_gravador_de_monitor",
    "monitor_da_saida_padrao",
    "montar_com_o_common_preservado",
    "nome_do_sink",
    "o_mix_fecha_laco",
    "o_servidor_e_o_pipewire",
    "orcamento_do_degrau",
    "propriedades_do_sink",
    "rodar_pactl",
    "rota_do_no",
    "rotulo_do_alto_falante",
    "rotulo_do_gravador",
    "serial_do_no",
    "sink_do_controle",
    "so_hex",
    "sufixo_do_sink_do_som",
    "tag_tlv",
    "taxa_da_fonte",
    "tem_sinal_no_pcm",
    "versao_libopus",
]
