from __future__ import annotations

import contextlib
import contextvars
import ctypes
import errno as _errno
import fcntl
import os
import select
import shutil
import subprocess
import termios
import threading
import time
from collections import deque
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from hefesto_dualsense4unix.core import ds_output_report as rep
from hefesto_dualsense4unix.core.ds_output_report import (
    AUDIO_OUTPUT_REPORT_ID,
    AUDIO_OUTPUT_REPORT_LEN,
    BT_CRC_SEED,
    BT_REPORT_ID,
    BT_REPORT_LEN,
    BT_TAG,
    COMMON_LEN,
    bt_crc32,
)
from hefesto_dualsense4unix.core.relogio_da_conexao import RELOGIO, SOM
from hefesto_dualsense4unix.integrations import porta_do_som
from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
    BLOCO_AUDIO_CONTROL,
    BLOCO_DUPLO,
    BLOCO_HAPTICS,
    BLOCO_PRESENTE,
    BLOCO_SET_STATE,
    BLOCO_SPEAKER,
    MIC_TAXA_HZ,
    PREFIXO_DA_MARCA_DO_APARELHO,
    SEM_MEMORIA,
    OpusIndisponivelError,
)
from hefesto_dualsense4unix.integrations.fontes_de_captura import so_hex
from hefesto_dualsense4unix.integrations.haptica_bt import (
    QUADROS_DA_FRENTE_NO_SOM,
    QUADROS_POR_BLOCO,
    TAXA_DE_ENTRADA,
    SeparadorDaFrente,
    somar_com_saturacao,
    tem_sinal_na_frente,
)
from hefesto_dualsense4unix.integrations.separador_do_som import HORIZONTE_DO_SILENCIO_S
from hefesto_dualsense4unix.integrations.storm_doctor import gesto_de_instalar
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)


TAMANHO_DO_DEGRAU: dict[int, int] = {
    BT_REPORT_ID: BT_REPORT_LEN,
    AUDIO_OUTPUT_REPORT_ID: AUDIO_OUTPUT_REPORT_LEN,
    0x33: 206,
    0x34: 270,
    0x35: 334,
    0x36: 398,
    0x37: 462,
    0x38: 526,
    0x39: 547,
}


ENVELOPE_BYTES = 3

CRC_BYTES = 4

OFFSET_DO_COMMON = 3

OFFSET_APOS_O_COMMON = OFFSET_DO_COMMON + COMMON_LEN


def orcamento_do_degrau(degrau: int) -> int:
    return TAMANHO_DO_DEGRAU[degrau] - ENVELOPE_BYTES - COMMON_LEN - CRC_BYTES


ORCAMENTO_DO_DEGRAU: dict[int, int] = {
    degrau: orcamento_do_degrau(degrau) for degrau in TAMANHO_DO_DEGRAU
}


_SONAMES_OPUS = ("libopus.so.0", "libopus.so")

OPUS_APPLICATION_AUDIO = 2049
OPUS_SET_BITRATE_REQUEST = 4002
OPUS_SET_VBR_REQUEST = 4006
OPUS_OK = 0

TAXA_DO_ENCODER = MIC_TAXA_HZ

CANAIS_DO_ENCODER = 2

AMOSTRAS_POR_QUADRO = QUADROS_DA_FRENTE_NO_SOM

BYTES_DE_PCM_POR_QUADRO = AMOSTRAS_POR_QUADRO * CANAIS_DO_ENCODER * 2

BITRATE_DO_ENCODER = 160000

BYTES_POR_QUADRO_OPUS = 200

_LIB_OPUS_ENC: ctypes.CDLL | None = None
_LOCK_OPUS_ENC = threading.Lock()


def _carregar_libopus_encoder() -> ctypes.CDLL:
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
        lib.opus_encoder_ctl.restype = ctypes.c_int
        _LIB_OPUS_ENC = lib
        return lib


class CodificadorOpus:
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
        self._ctl(OPUS_SET_VBR_REQUEST, 0)
        self._ctl(OPUS_SET_BITRATE_REQUEST, bitrate_bps)
        self._saida = ctypes.create_string_buffer(4000)

    def _ctl(self, request: int, valor: int) -> int:
        return int(
            self._lib.opus_encoder_ctl(
                ctypes.c_void_p(self._enc), int(request), ctypes.c_int32(int(valor))
            )
        )

    @property
    def bytes_de_pcm_por_quadro(self) -> int:
        return self.amostras_por_quadro * self.canais * 2

    def codificar(self, pcm: bytes) -> bytes | None:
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
        if self._enc is not None:
            with contextlib.suppress(Exception):
                self._lib.opus_encoder_destroy(self._enc)
            self._enc = None

    def __enter__(self) -> CodificadorOpus:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


def tag_tlv(tag: int, *, duplo: bool = False) -> int:
    valor = tag | BLOCO_PRESENTE
    if duplo:
        valor |= BLOCO_DUPLO
    return valor


@dataclass(frozen=True)
class Arranjo:
    nome: str
    fonte: str
    degrau: int
    pos_tag_controle: int
    len_controle: int
    pos_tag_audio: int
    len_audio: int
    pos_audio: int
    quadros_de_audio: int
    pos_tag_haptico: int
    len_haptico: int
    pos_haptico: int
    de_onde_sei: str = "leitura de fonte externa — NÃO medido"
    intervalo_de_envio_s: float | None = None
    controle_conta_quadros: bool = False
    haptico_duplo: bool = True
    common_preservado: bool = False

    @property
    def bytes_de_audio(self) -> int:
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
        if len(quadros) != self.quadros_de_audio:
            raise ValueError(
                f"{self.nome} quer {self.quadros_de_audio} quadros, veio {len(quadros)}"
            )
        if self.common_preservado:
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
        pkt[self.pos_tag_controle] = tag_tlv(BLOCO_AUDIO_CONTROL)
        pkt[self.pos_tag_controle + 1] = self.len_controle
        valor = controle[: self.len_controle]
        pkt[self.pos_tag_controle + 2 : self.pos_tag_controle + 2 + len(valor)] = valor
        if self.len_haptico:
            pkt[self.pos_tag_haptico] = tag_tlv(BLOCO_HAPTICS, duplo=self.haptico_duplo)
            pkt[self.pos_tag_haptico + 1] = self.len_haptico
            quantos = 2 if self.haptico_duplo else 1
            corpo = haptico[: self.len_haptico * quantos]
            pkt[self.pos_haptico : self.pos_haptico + len(corpo)] = corpo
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

ARRANJOS: tuple[Arranjo, ...] = (ARRANJO_DS5DONGLE, ARRANJO_SENSHI)

ARRANJO_COMMON_PRIMEIRO = Arranjo(
    nome="common-preservado",
    fonte=(
        "plataforma.escada_de_output@dualsense, 15/08/2026: o "
        "`common` de 47 B por 0x32 e 0x39 acendeu a cor na lightbar por rádio, "
        "a olho. NÃO é leitura de fonte externa."
    ),
    degrau=0x39,
    pos_tag_controle=2,
    len_controle=0,
    pos_tag_audio=OFFSET_APOS_O_COMMON,
    len_audio=BYTES_POR_QUADRO_OPUS,
    pos_audio=OFFSET_APOS_O_COMMON + 2,
    quadros_de_audio=2,
    pos_tag_haptico=0,
    len_haptico=0,
    pos_haptico=0,
    de_onde_sei=(
        "MEDIDO quanto ao envelope ([2]=0x10 e o common em "
        "[3..49]); a POSIÇÃO DO OPUS depois dele é hipótese não medida"
    ),
    common_preservado=True,
)


BYTES_DO_CONTROLE_035 = 7

BYTES_DO_BLOCO_HAPTICO = 64

QUADROS_POR_BLOCO_HAPTICO = QUADROS_POR_BLOCO
CANAIS_DA_HAPTICA = 4

ENABLES_SEM_MIC = 0xFE
ENABLES_COM_MIC = 0xFF

BUFFER_QUE_TOCOU = bytes((0x00, 0x00, 0x00, 0x00, 0xFF))

INTERVALO_DE_ENVIO_035 = QUADROS_POR_BLOCO / TAXA_DE_ENTRADA

TAXA_DA_FONTE_DO_SOM = round(AMOSTRAS_POR_QUADRO / INTERVALO_DE_ENVIO_035)

TAXA_DA_FONTE_POR_PAPEL: dict[str, int] = {
    "som": TAXA_DA_FONTE_DO_SOM,
    "haptica": TAXA_DO_ENCODER,
}


def taxa_da_fonte(papel: str) -> int:
    return TAXA_DA_FONTE_POR_PAPEL.get(papel, TAXA_DO_ENCODER)


def controle_de_audio_035(
    *,
    contador_de_quadros: int,
    com_microfone: bool = False,
    buffer: bytes = BUFFER_QUE_TOCOU,
) -> bytes:
    if len(buffer) != 5:
        raise ValueError(f"o audio_buffer_length tem 5 bytes, veio {len(buffer)}")
    return bytes(
        (ENABLES_COM_MIC if com_microfone else ENABLES_SEM_MIC, *buffer,
         int(contador_de_quadros) & 0xFF)
    )


ARRANJO_035 = Arranjo(
    nome="0x35",
    fonte=(
        "MEDIDO em 10/09/2026 — o alto-falante tocou por rádio, 70 s "
        "contínuos, com a orelha e a mordida do CRC. O layout é o do "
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
    pos_tag_haptico=0,
    len_haptico=0,
    pos_haptico=0,
    de_onde_sei=(
        "MEDIDO em 10/09/2026, com som audível: 70 s contínuos "
        "pelo alto-falante, alcance testado, e o som CALA com o CRC invertido"
    ),
    intervalo_de_envio_s=INTERVALO_DE_ENVIO_035,
    controle_conta_quadros=True,
)

DEGRAU_COMBINADO = 0x36
POS_TAG_CONTROLE_COMBINADO = 2
LEN_ESTADO_COMBINADO = 63
MENOR_DEGRAU_DA_HAPTICA = 0x33
MENOR_DEGRAU_DO_SOM = 0x35
PICO_INAUDIVEL = 33
QUADROS_DA_CAUDA_DO_SOM = 24
QUADROS_GUARDADOS_PELO_CONTROLE = 17
TETO_ANTES_DO_CODIFICADOR = round(32767 * 10 ** (-1 / 20))
PICO_QUE_NAO_SE_SENTE = 1
BLOCOS_DA_CAUDA_DA_HAPTICA = 8
CEDIDOS_QUE_CALAM_A_HAPTICA = 4
O_SOM_DO_MOTOR_FIRMA_S = 0.3
FALHA_DO_SOM_DO_MOTOR_S = 0.06
FALHA_QUE_A_PONTE_COBRE_S = 0.3
FALHA_QUE_DEVOLVE_O_MOTOR_S = 0.15
ADIANTE_DO_MOTOR_S = 4 * INTERVALO_DE_ENVIO_035


def degrau_que_cabe(bytes_dos_blocos: int, *, com_som: bool) -> int:
    piso = MENOR_DEGRAU_DO_SOM if com_som else MENOR_DEGRAU_DA_HAPTICA
    precisa = POS_TAG_CONTROLE_COMBINADO + bytes_dos_blocos + CRC_BYTES
    return next(
        degrau for degrau, tamanho in sorted(TAMANHO_DO_DEGRAU.items())
        if degrau >= piso and tamanho >= precisa
    )


def pico_do_bloco(bloco: bytes) -> int:
    return max((min(b, 256 - b) for b in bloco), default=0)


def pico_do_pcm(pcm: bytes) -> int:
    amostras = memoryview(pcm[: len(pcm) & ~1]).cast("h")
    return max(max(amostras), -min(amostras)) if len(amostras) else 0


def montar_relatorio_combinado(
    *,
    seq: int,
    controle: bytes,
    common: bytes | None = None,
    haptico: bytes | None = None,
    quadro_de_som: bytes | None = None,
    tag_som: int = BLOCO_SPEAKER,
) -> bytes:
    if len(controle) != BYTES_DO_CONTROLE_035:
        raise ValueError(
            f"o 0x11 tem {BYTES_DO_CONTROLE_035} B, veio com {len(controle)}"
        )
    if common is not None and len(common) != COMMON_LEN:
        raise ValueError(f"o `common` tem {COMMON_LEN} B, veio com {len(common)}")
    if haptico is not None and len(haptico) != BYTES_DO_BLOCO_HAPTICO:
        raise ValueError(
            f"o bloco háptico tem {BYTES_DO_BLOCO_HAPTICO} B, veio com {len(haptico)}"
        )
    if quadro_de_som is not None and len(quadro_de_som) > BYTES_POR_QUADRO_OPUS:
        raise ValueError(
            f"quadro de {len(quadro_de_som)} B não cabe em {BYTES_POR_QUADRO_OPUS} B"
        )
    blocos: list[tuple[int, int, bytes]] = [
        (BLOCO_AUDIO_CONTROL, BYTES_DO_CONTROLE_035, controle)
    ]
    if common is not None:
        blocos.append((BLOCO_SET_STATE, LEN_ESTADO_COMBINADO, common))
    if haptico is not None:
        blocos.append((BLOCO_HAPTICS, BYTES_DO_BLOCO_HAPTICO, haptico))
    if quadro_de_som is not None:
        blocos.append((tag_som, BYTES_POR_QUADRO_OPUS, quadro_de_som))
    degrau = degrau_que_cabe(
        sum(2 + tamanho_do_bloco for _, tamanho_do_bloco, _ in blocos),
        com_som=quadro_de_som is not None,
    )
    tamanho = TAMANHO_DO_DEGRAU[degrau]
    pkt = bytearray(tamanho)
    pkt[0] = degrau
    pkt[1] = (int(seq) & 0x0F) << 4
    pos = POS_TAG_CONTROLE_COMBINADO
    for tag, tamanho_do_bloco, dados in blocos:
        pkt[pos] = tag_tlv(tag)
        pkt[pos + 1] = tamanho_do_bloco
        pkt[pos + 2 : pos + 2 + len(dados)] = dados
        pos += 2 + tamanho_do_bloco
    crc = bt_crc32(pkt[: tamanho - CRC_BYTES], seed=BT_CRC_SEED)
    pkt[tamanho - CRC_BYTES :] = crc.to_bytes(4, "little")
    return bytes(pkt)


@dataclass
class RelatorioCombinado:
    com_microfone: bool = False
    contador: int = 0
    seq: int = 0

    def relatorio_do_quadro(
        self,
        *,
        quadro_de_som: bytes | None = None,
        haptico: bytes | None = None,
        common: bytes | None = None,
        tag_som: int = BLOCO_SPEAKER,
    ) -> bytes:
        relatorio = montar_relatorio_combinado(
            seq=self.seq,
            controle=controle_de_audio_035(
                contador_de_quadros=self.contador, com_microfone=self.com_microfone
            ),
            common=common,
            haptico=haptico,
            quadro_de_som=quadro_de_som,
            tag_som=tag_som,
        )
        self.contador = (self.contador + 1) & 0xFF
        self.seq = (self.seq + 1) & 0x0F
        return relatorio


def montar_com_o_common_preservado(
    quadros: Sequence[bytes],
    common: bytes,
    *,
    degrau: int = 0x39,
    seq: int = 0,
    tag_audio: int = BLOCO_SPEAKER,
    len_audio: int = BYTES_POR_QUADRO_OPUS,
) -> bytes:
    if len(common) != COMMON_LEN:
        raise ValueError(
            f"o `common` tem de ter {COMMON_LEN} B medidos, veio com {len(common)}"
        )
    tamanho = TAMANHO_DO_DEGRAU[degrau]
    cabe = orcamento_do_degrau(degrau)
    preciso = len(quadros) * len_audio + 2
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


VOLUME_QUE_O_USUARIO_OUVIU = 85


def common_de_audio(
    *,
    volume: int = VOLUME_QUE_O_USUARIO_OUVIU,
    rota: int = rep.SAIDA_SO_NO_ALTO_FALANTE,
    preamp: int = rep.SP_PREAMP_GAIN_PADRAO,
) -> bytes:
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


_MODULO_NULL_SINK = "module-null-sink"

PREFIXO_SINK_DO_SOM = "hefesto_som_"


PRIORIDADE_SESSAO_DO_SOM = 10

NOME_DO_ALTO_FALANTE_DO_CONTROLE = "Alto-falante"

_TIMEOUT_PACTL_S = 5.0

ORCAMENTO_DO_STOP_S = 10.0
_FIM_DO_ORCAMENTO: contextvars.ContextVar[float | None] = contextvars.ContextVar(
    "fim_do_orcamento_do_stop", default=None
)
relogio_do_orcamento: Callable[[], float] = time.monotonic
_COBRE_O_ATRASO: contextvars.ContextVar[Callable[[], float | None] | None] = (
    contextvars.ContextVar("cobre_o_atraso_da_ponte", default=None)
)
QUIETA_ANTES_DO_REPOUSO_S = HORIZONTE_DO_SILENCIO_S + 0.5
GUARDA_DO_REPOUSO_S = 0.25
GUARDA_COM_A_HAPTICA_NA_PONTE_S = 0.05


class RepousoDaPonte:
    def __init__(self) -> None:
        self._acordou = threading.Event()
        self.fontes: set[Callable[[threading.Event | None], bool]] = set()

    def acordar(self) -> None:
        self._acordou.set()

    def esperar(self, quantas: int, guarda: float) -> bool:
        if len(self.fontes) < quantas:
            return False
        try:
            if any([soa(self._acordou) for soa in self.fontes]):
                return False
            self._acordou.wait(guarda)
            return True
        finally:
            for soa in self.fontes:
                soa(None)
            self._acordou.clear()


_REPOUSO: contextvars.ContextVar[RepousoDaPonte | None] = contextvars.ContextVar(
    "repouso_da_ponte", default=None
)


def soa_o_pcm(pcm: bytes | bytearray) -> bool:
    return bool(pcm.strip(b"\0\x80"))


def fim_do_orcamento_do_stop(segundos: float = ORCAMENTO_DO_STOP_S) -> float:
    return relogio_do_orcamento() + segundos


def no_orcamento_do_stop(fim: float, passo: Callable[[], object]) -> None:
    marca = _FIM_DO_ORCAMENTO.set(fim)
    try:
        passo()
    finally:
        _FIM_DO_ORCAMENTO.reset(marca)


def _prazo_do_pactl() -> float | None:
    fim = _FIM_DO_ORCAMENTO.get()
    if fim is None:
        return _TIMEOUT_PACTL_S
    restante = fim - relogio_do_orcamento()
    return min(_TIMEOUT_PACTL_S, restante) if restante > 0 else None


def _fica_para_a_varredura(sink: str, module_id: str | None = None) -> bool:
    if not _o_recuo().mudo() and _prazo_do_pactl() is not None:
        return False
    logger.warning("som_ficou_para_a_varredura", sink=sink, module_id=module_id or "-")
    return True


def nome_do_sink(uniq: str) -> str:
    from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
        marca_do_aparelho,
    )

    marca = marca_do_aparelho(str(uniq))
    return f"{PREFIXO_SINK_DO_SOM}{marca}" if marca else ""


def sufixo_do_sink_do_som(nome: str) -> str:
    from hefesto_dualsense4unix.integrations.fontes_de_captura import (
        identidade_depois_do_prefixo,
    )

    return identidade_depois_do_prefixo(nome, PREFIXO_SINK_DO_SOM)


def propriedades_do_sink(descricao: str, controle: str | None = None) -> str:
    from hefesto_dualsense4unix.integrations.dualsense_bt_audio import campo_do_controle
    from hefesto_dualsense4unix.integrations.vestido_de_dualsense import campos_do_nome
    return (
        'sink_properties="'
        + " ".join(
            (
                f"device.description='{descricao}'",
                f"priority.session={PRIORIDADE_SESSAO_DO_SOM}",
                "device.icon_name=audio-speakers",
                *campos_do_nome(),
                *campo_do_controle(controle),
            )
        )
        + '"'
    )


def _rodar(argv: list[str]) -> str | None:
    from hefesto_dualsense4unix.integrations import retrato_do_som

    prazo = _prazo_do_pactl()
    if prazo is None:
        logger.debug("som_orcamento_do_stop_vencido", argv=" ".join(argv[:3]))
        return None
    resposta = retrato_do_som.responder(argv)
    if resposta is not None:
        return resposta if isinstance(resposta, str) else None
    try:
        proc = porta_do_som.rodar_o_comando_do_som(argv, prazo=prazo)
    except (OSError, subprocess.SubprocessError):
        return None
    if proc is None or proc.returncode != 0:
        return None
    _anotar_a_resposta(argv)
    return proc.stdout


def rodar_pactl(argv: list[str]) -> str | None:
    return _rodar(argv)


_MODULO_LOOPBACK = "module-loopback"

ModuloDeSom = tuple[str, str, str]


def modulos_do_servidor(
    runner: Callable[[list[str]], str | None] | None = None,
) -> list[ModuloDeSom] | None:
    saida = (runner or _rodar)(["pactl", "list", "short", "modules"])
    if saida is None:
        return None
    achados: list[ModuloDeSom] = []
    for linha in saida.splitlines():
        partes = linha.split("\t")
        if len(partes) < 2 or not partes[0].strip().isdigit():
            continue
        achados.append((partes[0].strip(), partes[1].strip(),
                        partes[2] if len(partes) > 2 else ""))
    return achados or None


def _nome_do_sink_do_som_no(modulo: str, argumentos: str) -> str:
    for pedaco in argumentos.split():
        chave, _, valor = pedaco.partition("=")
        if modulo == _MODULO_NULL_SINK and chave == "sink_name":
            alvo = valor
        elif modulo == _MODULO_LOOPBACK and chave == "source":
            alvo = valor.removesuffix(".monitor")
        elif modulo == _MODULO_LOOPBACK and chave == "sink":
            alvo = valor
        else:
            continue
        if alvo.startswith(PREFIXO_SINK_DO_SOM):
            return alvo
    return ""


def _as_pontas(argumentos: str) -> tuple[str, str]:
    pontas = dict(p.partition("=")[::2] for p in argumentos.split() if "=" in p)
    return pontas.get("source", ""), pontas.get("sink", "")


def modulos_do_no(modulos: Iterable[ModuloDeSom], nome: str) -> list[ModuloDeSom]:
    seus = [m for m in modulos if nome and _nome_do_sink_do_som_no(m[1], m[2]) == nome]
    return sorted(seus, key=lambda m: m[1] == _MODULO_NULL_SINK)


def varrer_nos_orfaos(
    vivos: Iterable[str],
    runner: Callable[[list[str]], str | None] | None = None,
    *,
    modulos: Sequence[ModuloDeSom] | None = None,
) -> list[str]:
    chamar = runner or _rodar
    if modulos is None and _fica_para_a_varredura("orfaos"):
        return []
    lidos = modulos_do_servidor(chamar) if modulos is None else list(modulos)
    if lidos is None:
        return []
    mantidos = {v for v in vivos if v}
    caidos: list[str] = []
    orfaos = [
        m for m in lidos
        if (dono := _nome_do_sink_do_som_no(m[1], m[2])) and dono not in mantidos
    ]
    for module_id, _modulo, _args in sorted(orfaos, key=lambda m: m[1] == _MODULO_NULL_SINK):
        if _fica_para_a_varredura("orfaos", module_id):
            break
        chamar(["pactl", "unload-module", module_id])
        caidos.append(module_id)
    if caidos:
        logger.info("som_nos_orfaos_derrubados", quantos=len(caidos))
    return caidos


class SinkVirtualPipeWire:
    def __init__(
        self,
        *,
        uniq: str,
        descricao: str | None = None,
        taxa_hz: int = TAXA_DO_ENCODER,
        canais: int = CANAIS_DO_ENCODER,
        runner: Callable[[list[str]], str | None] | None = None,
        rota: RotaDoNo | None = None,
        caixa: Callable[..., Any] | None = None,
        relogio: Callable[[], float] | None = None,
    ) -> None:
        self.uniq = str(uniq)
        self.nome = nome_do_sink(uniq)
        self.descricao = descricao or descricao_do_alto_falante(uniq)
        self.taxa_hz = taxa_hz
        self.canais = canais
        self.runner = _com_o_recuo(runner or _rodar)
        self.rota = rota
        self._module_id: str | None = None
        self._rotas: list[str] = []
        self._fios: dict[str, tuple[str, str]] = {}
        self._fabrica_da_caixa = caixa
        self._relogio = relogio or time.monotonic
        self._caixa: Any = None
        self._caixa_recusada_em: float | None = None


    @property
    def module_id(self) -> str | None:
        return self._module_id

    def iniciar(self) -> bool:
        if self._module_id is not None:
            if self.no_ar() is not False:
                return True
            logger.warning("som_sink_sumiu_por_fora", sink=self.nome, module_id=self._module_id)
            self._esquecer_o_que_sumiu()
        if not self.nome:
            logger.info("som_sem_identidade", uniq=self.uniq)
            return False
        if not _o_servidor_atende(self.runner, self.nome):
            return False
        self._derrubar_o_que_sobrou()
        if _o_recuo().mudo():
            logger.debug("som_pactl_mudo_nao_carrego", sink=self.nome)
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
                propriedades_do_sink(self.descricao, self.uniq),
            ]
        )
        linhas = [ln.strip() for ln in (saida or "").splitlines() if ln.strip()]
        if not linhas or not linhas[-1].isdigit():
            logger.warning("som_load_module_falhou", saida=(saida or "")[:200])
            return False
        self._module_id = linhas[-1]
        logger.info("som_sink_publicado", sink=self.nome, module_id=self._module_id)
        porta_do_som.baixar_o_que_nasceu_acima_de_cem("sinks", self.nome, self.runner)
        self._ligar_a_rota()
        self._passar_a_escolha_do_usuario()
        return True

    def no_ar(self, modulos: Sequence[ModuloDeSom] | None = None) -> bool | None:
        if self._module_id is None:
            return False
        lidos = modulos_do_servidor(self.runner) if modulos is None else modulos
        if lidos is None:
            return None
        return any(
            module_id == self._module_id and modulo == _MODULO_NULL_SINK
            and _nome_do_sink_do_som_no(modulo, argumentos) == self.nome
            for module_id, modulo, argumentos in lidos
        )

    def _esquecer_o_que_sumiu(self) -> None:
        self._descer_a_caixa()
        for module_id in reversed(self._rotas):
            self.runner(["pactl", "unload-module", module_id])
        self._rotas.clear()
        self._fios.clear()
        self._module_id = None

    def _derrubar_o_que_sobrou(self) -> None:
        lidos = modulos_do_servidor(self.runner)
        for module_id, _modulo, _args in modulos_do_no(lidos or (), self.nome):
            self.runner(["pactl", "unload-module", module_id])
            logger.info("som_orfao_derrubado", sink=self.nome, module_id=module_id)

    def _passar_a_escolha_do_usuario(self) -> None:
        from hefesto_dualsense4unix.integrations.eleicao_de_microfone import (
            passar_a_escolha_gravada_ao_nome_novo,
        )

        with contextlib.suppress(Exception):
            passar_a_escolha_gravada_ao_nome_novo(
                self.uniq, self.nome, prefixo=PREFIXO_SINK_DO_SOM, saida=True
            )

    def _ligar_a_rota(self) -> None:
        rota = self._casar_a_caixa(self.rota)
        if rota is None or not rota.tem_rota:
            return
        for argv in _enquanto_o_servidor_atende(argv_das_rotas(self.nome, rota)):
            self._subir_o_fio(argv)

    def caixa_de_pe(self) -> bool:
        caixa = self._caixa
        return caixa is None or bool(caixa.viva())

    def prazo(self) -> float | None:
        recusada = self._caixa_recusada_em
        return None if recusada is None else recusada + RECUSA_DA_CAIXA_S

    def _descer_a_caixa(self) -> None:
        caixa, self._caixa = self._caixa, None
        if caixa is None:
            return
        caixa.descer()
        logger.info("som_caixa_separada_desceu", sink=self.nome)

    def _a_rota_pede_so_efeitos(self) -> bool:
        rota = self.rota
        return bool(rota is not None and rota.so_efeitos)

    def _casar_a_caixa(self, rota: RotaDoNo | None) -> RotaDoNo | None:
        quer = rota is not None and rota.tem_rota and bool(rota.sink)
        caixa = self._caixa
        if rota is None or not quer:
            self._descer_a_caixa()
            return rota
        if caixa is not None and caixa.sink == rota.sink and caixa.viva():
            return replace(rota, pela_caixa=True)
        if caixa is not None:
            caiu = caixa.sink == rota.sink
            self._descer_a_caixa()
            if caiu:
                self._caixa_recusada_em = self._relogio()
                logger.info("som_caixa_separada_caiu", sink=self.nome, motivo=caixa.motivo)
        recusada = self._caixa_recusada_em
        if recusada is not None and self._relogio() - recusada < RECUSA_DA_CAIXA_S:
            return replace(rota, so_efeitos=False)
        fabrica = self._fabrica_da_caixa or CaixaQueSeparaNoCabo
        nova = fabrica(
            uniq=self.uniq, no=self.nome, sink=rota.sink, so_efeitos=self._a_rota_pede_so_efeitos
        )
        if nova.subir():
            self._caixa = nova
            self._caixa_recusada_em = None
            return replace(rota, pela_caixa=True)
        nova.descer()
        self._caixa_recusada_em = self._relogio()
        logger.info("som_caixa_separada_nao_subiu", sink=self.nome, motivo=nova.motivo)
        return replace(rota, so_efeitos=False)

    def _subir_o_fio(self, argv: Sequence[str]) -> bool:
        saida = self.runner(list(argv))
        linhas = [ln.strip() for ln in (saida or "").splitlines() if ln.strip()]
        if not linhas or not linhas[-1].isdigit():
            logger.info("som_rota_nao_subiu", sink=self.nome, argv=" ".join(argv))
            return False
        self._rotas.append(linhas[-1])
        self._fios[linhas[-1]] = _as_pontas(" ".join(argv[3:]))
        logger.info("som_rota_ligada", sink=self.nome, module_id=linhas[-1])
        RELOGIO.marcar(self.uniq, SOM)
        return True

    def _fios_de_pe(
        self, modulos: Sequence[ModuloDeSom] | None
    ) -> dict[str, tuple[str, str]]:
        if modulos is None:
            return {i: self._fios[i] for i in self._rotas if i in self._fios}
        meus: dict[str, tuple[str, str]] = {}
        for module_id, modulo, argumentos in modulos:
            if modulo != _MODULO_LOOPBACK:
                continue
            source, sink = _as_pontas(argumentos)
            saida = source == f"{self.nome}.monitor" and not sink.startswith(
                PREFIXO_SINK_DO_SOM
            )
            if sink == self.nome or saida:
                meus[module_id] = (source, sink)
        return meus

    def religar(
        self, rota: RotaDoNo | None, modulos: Sequence[ModuloDeSom] | None = None
    ) -> bool:
        if rota is None:
            return False
        if self._module_id is None:
            self.rota = rota
            return False
        if _o_recuo().mudo():
            logger.debug("som_pactl_mudo_nao_religo", sink=self.nome)
            return False
        caixa_antes = self._caixa
        efetiva = self._casar_a_caixa(rota) or rota
        caixa_mudou = self._caixa is not caixa_antes
        de_pe = self._fios_de_pe(modulos)
        pedidos = {
            _as_pontas(" ".join(argv[3:])): argv for argv in argv_das_rotas(self.nome, efetiva)
        }
        mix_sem_saber = (
            rota.tem_rota and rota.fonte == FONTE_MIX and rota.monitor_do_mix is None
        )
        sobram: list[str] = []
        vistos: set[tuple[str, str]] = set()
        for module_id, pontas in de_pe.items():
            fica = pontas in pedidos or (mix_sem_saber and pontas[1] == self.nome)
            if not fica or pontas in vistos:
                sobram.append(module_id)
            vistos.add(pontas)
        faltam = [argv for pontas, argv in pedidos.items() if pontas not in vistos]
        anterior, self.rota = self.rota, rota
        vivos = set(de_pe) if modulos is not None else set(self._rotas)
        self._rotas = [i for i in self._rotas if i in vivos]
        if not sobram and not faltam:
            return caixa_mudou
        for module_id in sobram:
            if _o_recuo().mudo():
                return True
            self.runner(["pactl", "unload-module", module_id])
            self._esquecer_o_fio(module_id)
        for argv in _enquanto_o_servidor_atende(faltam):
            self._subir_o_fio(argv)
        logger.info(
            "som_rota_religada",
            sink=self.nome,
            de=(anterior.fonte if anterior is not None else "?"),
            para=rota.fonte,
            por_onde=rota.por_onde,
            desceram=len(sobram),
            subiram=len(faltam),
        )
        return True

    def _esquecer_o_fio(self, module_id: str) -> None:
        with contextlib.suppress(ValueError):
            self._rotas.remove(module_id)
        self._fios.pop(module_id, None)

    def parar(self) -> None:
        self._descer_a_caixa()
        rotas, self._rotas = list(self._rotas), []
        self._fios.clear()
        module_id, self._module_id = self._module_id, None
        for rota_id in reversed(rotas):
            if _fica_para_a_varredura(self.nome, rota_id):
                return
            self.runner(["pactl", "unload-module", rota_id])
        if module_id is None or _fica_para_a_varredura(self.nome, module_id):
            return
        self.runner(["pactl", "unload-module", module_id])
        logger.info("som_sink_removido", sink=self.nome)
        self._conferir_que_saiu()

    def _conferir_que_saiu(self) -> None:
        if _fica_para_a_varredura(self.nome):
            return
        restou = modulos_do_no(modulos_do_servidor(self.runner) or (), self.nome)
        for module_id, _modulo, _args in restou:
            self.runner(["pactl", "unload-module", module_id])
        if restou:
            logger.warning("som_sink_nao_saiu_de_primeira", sink=self.nome, quantos=len(restou))


    def estado(self) -> str | None:
        if self._module_id is None or _o_recuo().mudo():
            return None
        saida = self.runner(["pactl", "list", "sinks", "short"])
        for linha in (saida or "").splitlines():
            campos = linha.split("\t")
            if len(campos) > _COLUNA_DO_ESTADO and campos[1].strip() == self.nome:
                return campos[_COLUNA_DO_ESTADO].strip()
        return None

    def monitor(self) -> str:
        return f"{self.nome}.monitor" if self.nome else ""

    def __enter__(self) -> SinkVirtualPipeWire:
        self.iniciar()
        return self

    def __exit__(self, *_exc: object) -> None:
        self.parar()


_COLUNA_DO_ESTADO = 4
RECUSA_DA_CAIXA_S = 30.0


MS_POR_QUADRO = 10

VOLTA_DA_SEQUENCIA = 16

GRAVADORES_DO_MONITOR: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "pw-record",
        ("--raw", "--target={fonte}", "--rate={taxa}", "--channels={canais}",
         "--format=f32", "--latency={latencia_ms}ms", "-P", "node.name={rotulo}",
         "-"),
    ),
    (
        "parec",
        ("--device={fonte}", "--rate={taxa}", "--channels={canais}",
         "--format=float32le", "--raw", "--latency-msec={latencia_ms}",
         "--client-name={rotulo}"),
    ),
)

LATENCIA_DO_GRAVADOR_MS = 40


def serial_do_no(nome: str) -> int | None:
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
    correr: Any = runner or rodar_pactl
    for linha in (correr(["pactl", "info"]) or "").splitlines():
        chave, _, valor = linha.partition(":")
        if chave.strip() == "Server Name":
            return "pipewire" in valor.lower()
    return False


def rotulo_do_gravador(*, uniq: str, papel: str = "som") -> str:
    from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
        marca_do_aparelho,
    )

    marca = marca_do_aparelho(uniq)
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
    achar: Callable[[str], str | None] = shutil.which,
) -> list[str]:
    if not fonte:
        return []
    propriedades = tuple(dict.fromkeys((*RECUO_PROIBIDO_DO_OUVIDO, *propriedades)))
    for binario, modelo in GRAVADORES_DO_MONITOR:
        if achar(binario) is None:
            continue
        if binario == "pw-record":
            serial = serial_do_no(fonte) if o_servidor_e_o_pipewire() else None
            if serial is None:
                continue
            partes = (
                modelo
                if porta_do_som.aceita_raw_no_pipewire(binario, achar)
                else tuple(m for m in modelo if m != "--raw")
            )
            argv = [binario, *(m.format(fonte=str(serial), taxa=taxa,
                                        canais=canais, rotulo=rotulo,
                                        latencia_ms=LATENCIA_DO_GRAVADOR_MS)
                               for m in partes)]
            if propriedades:
                indice = argv.index(f"node.name={rotulo}")
                argv[indice] = " ".join((argv[indice], *propriedades))
            return argv
        return [binario, *(m.format(fonte=fonte, taxa=taxa, canais=canais,
                                    rotulo=rotulo,
                                    latencia_ms=LATENCIA_DO_GRAVADOR_MS)
                           for m in modelo),
                *(f"--property={p}" for p in propriedades)]
    return []


@dataclass(frozen=True)
class OrigemDoGravador:
    ident: int
    serial: int | None
    nome: str


def _serial_do_grafo(props: Mapping[str, Any]) -> int | None:
    bruto = props.get("object.serial")
    if isinstance(bruto, bool):
        return None
    if isinstance(bruto, int):
        return bruto
    texto = str(bruto or "").strip()
    return int(texto) if texto.isdigit() else None


def origem_no_grafo(objetos: object, rotulo: str) -> OrigemDoGravador | None:
    if not rotulo or not isinstance(objetos, list):
        return None
    nos: dict[int, OrigemDoGravador] = {}
    meus: set[int] = set()
    for o in objetos:
        if not isinstance(o, dict) or o.get("type") != "PipeWire:Interface:Node":
            continue
        props = (o.get("info") or {}).get("props") or {}
        ident = o.get("id")
        if not isinstance(ident, int) or not isinstance(props, Mapping):
            continue
        nome = str(props.get("node.name") or "")
        nos[ident] = OrigemDoGravador(ident, _serial_do_grafo(props), nome)
        if nome == rotulo:
            meus.add(ident)
    if not meus:
        return None
    for o in objetos:
        if not isinstance(o, dict) or o.get("type") != "PipeWire:Interface:Link":
            continue
        info = o.get("info") or {}
        if info.get("input-node-id") in meus:
            origem = info.get("output-node-id")
            if isinstance(origem, int):
                return nos.get(origem)
    return None


def origem_do_gravador(
    rotulo: str, ler_o_grafo: Callable[[], str | None] | None = None
) -> OrigemDoGravador | None:
    if not rotulo:
        return None
    objetos = porta_do_som.lista_do_json((ler_o_grafo or porta_do_som.ler_o_grafo)())
    return origem_no_grafo(objetos, rotulo) if objetos is not None else None


def conferir_o_alvo_do_gravador(rotulo: str) -> str | None:
    origem = origem_do_gravador(rotulo)
    return (origem.nome or None) if origem is not None else None


FILA_CHEIA_DO_KERNEL: frozenset[int] = frozenset(
    {_errno.EAGAIN, _errno.EWOULDBLOCK, _errno.ENOBUFS}
)

TETO_DE_CEDER_S = 2.0

A_FONTE_SECOU = "a fonte do som secou"

MOTIVO_FILA_PARADA = "o Bluetooth não drena o adaptador deste controle"


@dataclass
class ContagemDaBomba:
    pcm_lido: int = 0
    pcm_curto: int = 0
    quadros_opus: int = 0
    quadros_recusados: int = 0
    reports_montados: int = 0
    escritas_aceitas_pelo_kernel: int = 0
    escritas_recusadas: int = 0
    quadros_cedidos_por_fila_cheia: int = 0
    quadros_cedidos_ao_governador: int = 0
    bytes_escritos: int = 0
    segundos: float = 0.0
    blocos_hapticos: int = 0
    hapticos_mudos: int = 0
    pico_haptico: int = 0
    hapticos_no_fio: int = 0
    reports_calados: int = 0
    quadros_com_frente: int = 0
    quadros_repostos: int = 0

    @property
    def reports_por_segundo(self) -> float:
        return (self.reports_montados / self.segundos) if self.segundos > 0 else 0.0

    @property
    def bytes_por_segundo(self) -> float:
        return (self.bytes_escritos / self.segundos) if self.segundos > 0 else 0.0

    def linhas(self) -> list[str]:
        return [
            f"  PCM lido do nó ............. {self.pcm_lido} B",
            f"  leituras curtas (completadas com silêncio) {self.pcm_curto}",
            f"  quadros Opus ............... {self.quadros_opus}",
            f"  quadros que o encoder recusou {self.quadros_recusados}",
            f"  blocos hápticos ............ {self.blocos_hapticos}"
            f" ({self.hapticos_mudos} mudos, pico {self.pico_haptico}/127,"
            f" {self.hapticos_no_fio} no fio)",
            f"  reports montados ........... {self.reports_montados}"
            f"  ({self.reports_por_segundo:.1f}/s)",
            f"  calados por silêncio ....... {self.reports_calados}",
            f"  quadros com a frente do endpoint somada {self.quadros_com_frente}",
            f"  escritas ACEITAS PELO KERNEL {self.escritas_aceitas_pelo_kernel}",
            f"  escritas recusadas ......... {self.escritas_recusadas}",
            f"  bytes no fio ............... {self.bytes_escritos} B"
            f"  ({self.bytes_por_segundo / 1024:.1f} KiB/s)",
            "  ATENÇÃO: 'aceitas pelo kernel' NÃO é 'o firmware obedeceu', e",
            "  nada aqui é medição de som. Quem mede som é a orelha.",
        ]


PedidoDeTrocaDaHaptica = tuple[Callable[[int], bytes] | None, threading.Event]
ESPERA_PELA_TROCA_DA_HAPTICA_S = 0.5


def o_gravador_ja_entrega(gravador: Any, prazo_s: float) -> bool:
    numero = getattr(getattr(gravador, "stdout", None), "fileno", None)
    if numero is None:
        return True
    try:
        pronto, _, _ = select.select([numero()], [], [], prazo_s)
    except (OSError, ValueError):
        return True
    return bool(pronto)


class BombaDeSomPeloRadio:
    def __init__(
        self,
        *,
        fonte: Callable[[int], bytes],
        escritor: Callable[[bytes], int] | None = None,
        codificador: Any = None,
        tag_audio: int = BLOCO_SPEAKER,
        seco: bool = True,
        common: bytes | None = None,
        com_microfone: bool | Callable[[], bool] = False,
        fonte_haptica: Callable[[int], bytes] | None = None,
        leva_a_haptica: bool | Callable[[], bool] = True,
        conversor: Any = None,
        vaga: Any = None,
        relogio: Callable[[], float] | None = None,
        so_com_sinal: bool = False,
        ganho_da_haptica: float | Callable[[], float] = 1.0,
        separador_do_som: Any = None,
        uniq: str = "",
        ao_sair_a_haptica: Callable[[], object] | None = None,
        pede_vibracao: Callable[[], bool] | None = None,
    ) -> None:
        if common is not None and len(common) != COMMON_LEN:
            raise ValueError(
                f"o `common` tem de ter {COMMON_LEN} B medidos, veio com {len(common)}"
            )
        self.fonte = fonte
        self.uniq = uniq
        self.escritor = escritor
        self.tag_audio = tag_audio
        self.seco = bool(seco) or escritor is None
        self.common: bytes | None = None if common is None else bytes(common)
        self._codificador = codificador
        self._cedendo = False
        self._cedendo_desde: float | None = None
        self._relogio = relogio or time.monotonic
        self.vaga = vaga
        self.fila_parada = False
        self.com_microfone = com_microfone
        self.fonte_haptica = fonte_haptica
        self.leva_a_haptica = leva_a_haptica
        self._conversor = conversor
        self.ganho_da_haptica = ganho_da_haptica
        self._blocos: list[bytes] = []
        self._frente_do_quadro = b""
        self._frentes: list[bytes] = []
        self._separador = SeparadorDaFrente()
        self.so_com_sinal = bool(so_com_sinal)
        self._cauda_do_som = 0
        self._som_calado = 0
        self._som_ja_foi = False
        self._a_repor: deque[bytes] = deque()
        self._fim_no_controle = 0.0
        self._folgas: deque[float] = deque(maxlen=QUADROS_DA_CAUDA_DO_SOM)
        self._ganho_do_teto = 1.0
        self._cauda_da_haptica = 0
        self._haptica_com_sinal = False
        self._calado_desde: float | None = None
        self._escritor_do_relatorio = RelatorioCombinado()
        self.contagem = ContagemDaBomba()
        self.separador_do_som = separador_do_som
        self._trocas_da_haptica: deque[PedidoDeTrocaDaHaptica] = deque()
        self.ao_sair_a_haptica = ao_sair_a_haptica
        self.pede_vibracao = pede_vibracao
        self.a_haptica_saiu = False
        self._com_vibracao: bytes | None = None
        self._cedidos_da_haptica = 0
        self._som_do_motor = (float("-inf"), float("-inf"))
        self._ultimo_do_motor = (b"", float("-inf"))
        self._o_motor_falha_desde: float | None = None
        self._fim_do_motor = 0.0
        self._cobertos = 0
        self._quietos = 0
        self.repouso = RepousoDaPonte()

    def pedir_a_troca_da_haptica(
        self, fonte: Callable[[int], bytes] | None
    ) -> PedidoDeTrocaDaHaptica:
        pedido = (fonte, threading.Event())
        self._trocas_da_haptica.append(pedido)
        self.repouso.acordar()
        return pedido

    def desistir_da_troca_da_haptica(self, pedido: PedidoDeTrocaDaHaptica) -> bool:
        try:
            self._trocas_da_haptica.remove(pedido)
        except ValueError:
            return False
        return True

    def _aplicar_as_trocas_da_haptica(self) -> None:
        while self._trocas_da_haptica:
            try:
                fonte, aplicada = self._trocas_da_haptica.popleft()
            except IndexError:
                return
            self.fonte_haptica = fonte
            self.repouso.fontes.clear()
            self._blocos.clear()
            self._frentes.clear()
            self._frente_do_quadro = b""
            self.a_haptica_saiu = False
            self._com_vibracao = None
            aplicada.set()

    def quer_o_microfone(self) -> bool:
        quer = self.com_microfone
        if not callable(quer):
            return bool(quer)
        try:
            return bool(quer())
        except Exception:  # pragma: no cover
            logger.debug("som_radio_oraculo_do_mic_ilegivel", exc_info=True)
            return False

    def a_haptica_vai(self) -> bool:
        leva = self.leva_a_haptica
        if not callable(leva):
            return bool(leva)
        try:
            return bool(leva())
        except Exception:  # pragma: no cover
            logger.debug("som_radio_oraculo_da_haptica_ilegivel", exc_info=True)
            return False

    @property
    def bytes_de_pcm_por_report(self) -> int:
        return BYTES_DE_PCM_POR_QUADRO

    @property
    def ms_por_report(self) -> int:
        return MS_POR_QUADRO

    @property
    def relogio(self) -> Callable[[], float]:
        return self._relogio


    def _codificar(self, pcm: bytes) -> bytes | None:
        if self._codificador is None:
            self._codificador = CodificadorOpus()
        quadro = self._codificador.codificar(pcm)
        return quadro if quadro is None else bytes(quadro)

    def um_report(self) -> bytes | None:
        if self._a_repor:
            return self._a_repor.popleft()
        self._descansar()
        haptico: bytes | None = None
        while True:
            self._aplicar_as_trocas_da_haptica()
            if self.fonte_haptica is None:
                break
            haptico = self._bloco_haptico()
            if haptico is not None:
                break
            if not self._trocas_da_haptica:
                return None
        pedido = self.bytes_de_pcm_por_report
        pcm = self.fonte(pedido)
        if not pcm:
            return None
        self.contagem.pcm_lido += len(pcm)
        if len(pcm) < pedido:
            self.contagem.pcm_curto += 1
            pcm = pcm + b"\x00" * (pedido - len(pcm))
        pcm = self._so_o_efeito(pcm)
        pcm = self._com_a_frente(pcm)
        som_vai = self._o_som_vai(pcm)
        bloco = self._o_bloco_da_haptica(haptico)
        if bloco is not None and not som_vai and self._a_ponte_ja_cobriu():
            bloco = None
        if not som_vai and self._som_ja_foi:
            self._som_calado = min(self._som_calado, QUADROS_GUARDADOS_PELO_CONTROLE) + 1
        self._quietos = self._quietos + 1 if not som_vai and bloco is None else 0
        if self._quietos:
            self.contagem.reports_calados += 1
            if self._cedendo and self._calado_desde is None:
                self._calado_desde = self._relogio()
            return b""
        quadro: bytes | None = None
        if som_vai:
            self._repor_o_silencio()
            quadro = self._codificar(self._no_teto(pcm))
            if quadro is None:
                self.contagem.quadros_recusados += 1
                return b""
            self.contagem.quadros_opus += 1
            self._contar_no_controle()
        report = self._montar(quadro, bloco)
        vibra = bloco is not None and pico_do_bloco(bloco) > PICO_QUE_NAO_SE_SENTE
        self._com_vibracao = report if vibra and self._a_ponte_tira_dos_bytes() else None
        if vibra:
            self._contar_o_motor()
        else:
            self._cobertos = 0
        if self._a_repor:
            self._a_repor.append(report)
            return self._a_repor.popleft()
        return report

    def _descansar(self) -> None:
        if self._quietos * INTERVALO_DE_ENVIO_035 < QUIETA_ANTES_DO_REPOUSO_S:
            return
        if self._o_motor_vai_pelo_som():
            return
        guarda = GUARDA_COM_A_HAPTICA_NA_PONTE_S if self.a_haptica_saiu else GUARDA_DO_REPOUSO_S
        if not self.repouso.esperar(1 + (self.fonte_haptica is not None), guarda):
            self._quietos = 0

    def _montar(self, quadro: bytes | None, bloco: bytes | None) -> bytes:
        if bloco is not None:
            self.contagem.hapticos_no_fio += 1
        self._escritor_do_relatorio.com_microfone = self.quer_o_microfone()
        report = self._escritor_do_relatorio.relatorio_do_quadro(
            quadro_de_som=quadro,
            haptico=bloco,
            common=self._o_estado_do_quadro(bloco),
            tag_som=self.tag_audio,
        )
        self.contagem.reports_montados += 1
        return report

    def _contar_o_motor(self) -> None:
        agora = self._relogio()
        fim = max(self._fim_do_motor, agora) + INTERVALO_DE_ENVIO_035
        self._fim_do_motor = min(fim, agora + ADIANTE_DO_MOTOR_S)

    def cobrir_o_atraso(self) -> float | None:
        if not (self._o_motor_vai_pelo_som() and self.a_haptica_vai()):
            return None
        folga = INTERVALO_DE_ENVIO_035 if self._o_motor_falha_desde is None else 0.0
        falta = self._fim_do_motor + folga - self._relogio()
        if falta > 0:
            return falta
        bloco = self._o_bloco_que_cobre_a_falha()
        if bloco is not None and self.escrever(self._montar(None, bloco)):
            self._cobertos += 1
            self._contar_o_motor()
        return INTERVALO_DE_ENVIO_035

    def _a_ponte_ja_cobriu(self) -> bool:
        adiante = self._fim_do_motor - self._relogio()
        if not self._cobertos or adiante < ADIANTE_DO_MOTOR_S - INTERVALO_DE_ENVIO_035 / 2:
            return False
        self._cobertos -= 1
        return True

    def _contar_no_controle(self) -> None:
        agora = self._relogio()
        inicio = max(self._fim_no_controle, agora)
        self._folgas.append(inicio - agora)
        self._fim_no_controle = inicio + INTERVALO_DE_ENVIO_035

    def _no_teto(self, pcm: bytes) -> bytes:
        pico = pico_do_pcm(pcm)
        antes = self._ganho_do_teto
        if pico <= TETO_ANTES_DO_CODIFICADOR and antes >= 1.0:
            return pcm
        import numpy as np

        alvo = min(1.0, TETO_ANTES_DO_CODIFICADOR / pico) if pico else 1.0
        quadros = len(pcm) // (2 * CANAIS_DO_ENCODER)
        amostras = np.frombuffer(pcm, dtype="<i2", count=quadros * CANAIS_DO_ENCODER)
        if alvo < antes or not quadros:
            depois = alvo
            ganhos = np.full(quadros, alvo)
        else:
            depois = min(alvo, antes + quadros / (TAXA_DA_FONTE_DO_SOM * SOLTURA_DO_LIMITADOR_S))
            ganhos = np.linspace(antes, depois, quadros, endpoint=False)
        self._ganho_do_teto = depois
        limitado = amostras.reshape(quadros, CANAIS_DO_ENCODER) * ganhos[:, None]
        return bytes(limitado.astype("<i2").tobytes()) + pcm[quadros * 2 * CANAIS_DO_ENCODER:]

    def _repor_o_silencio(self) -> None:
        calados, self._som_calado = self._som_calado, 0
        ja_foi, self._som_ja_foi = self._som_ja_foi, True
        if not ja_foi or not 0 < calados <= QUADROS_GUARDADOS_PELO_CONTROLE:
            return
        piso = min(self._folgas, default=0.0)
        restante = max(0.0, self._fim_no_controle - self._relogio())
        perdidos = int((piso - restante) / INTERVALO_DE_ENVIO_035 + 1e-6)
        self._escritor_do_relatorio.com_microfone = self.quer_o_microfone()
        silencio = bytes(self.bytes_de_pcm_por_report)
        repostos = 0
        for _ in range(min(calados, max(0, perdidos))):
            quadro = self._codificar(silencio)
            if quadro is None:
                break
            self._a_repor.append(
                self._escritor_do_relatorio.relatorio_do_quadro(
                    quadro_de_som=quadro, common=self.common, tag_som=self.tag_audio
                )
            )
            self._contar_no_controle()
            self.contagem.quadros_repostos += 1
            repostos += 1
        if repostos:
            logger.info("som_radio_pausa_reposta", uniq=self.uniq, quadros=repostos,
                calados=calados, folga_ms=round(piso * 1000, 1))

    def _o_estado_do_quadro(self, bloco: bytes | None) -> bytes | None:
        if bloco is not None and self._a_ponte_tira_dos_bytes():
            return estado_da_haptica(self.common)
        return self.common

    def _a_ponte_tira_dos_bytes(self) -> bool:
        return self.a_haptica_saiu or self._o_motor_falha_desde is None

    def _so_o_efeito(self, pcm: bytes) -> bytes:
        separador = self.separador_do_som
        if separador is None:
            return pcm
        try:
            return bytes(separador.processar(pcm))
        except Exception:  # pragma: no cover
            logger.debug("som_radio_separador_falhou", exc_info=True)
            return pcm

    def _com_a_frente(self, pcm: bytes) -> bytes:
        frente, self._frente_do_quadro = self._frente_do_quadro, b""
        if not frente:
            return pcm
        somado = somar_com_saturacao(pcm, frente)
        if somado is not pcm:
            self.contagem.quadros_com_frente += 1
        return somado

    def _o_som_vai(self, pcm: bytes) -> bool:
        if not self.so_com_sinal:
            return True
        if pico_do_pcm(pcm) >= PICO_INAUDIVEL:
            self._cauda_do_som = QUADROS_DA_CAUDA_DO_SOM
            return True
        if self._cauda_do_som > 0:
            self._cauda_do_som -= 1
            return True
        return False

    def _o_bloco_da_haptica(self, haptico: bytes | None) -> bytes | None:
        if haptico is None:
            return None
        from hefesto_dualsense4unix.integrations.haptica_bt import bloco_de_silencio

        if not self.a_haptica_vai():
            if self._haptica_com_sinal:
                self._haptica_com_sinal = False
                return bloco_de_silencio()
            return None
        sente = pico_do_bloco(haptico) > PICO_QUE_NAO_SE_SENTE
        if not sente and self._o_motor_vai_pelo_som():
            return self._o_bloco_que_cobre_a_falha()
        self._o_motor_falha_desde = None
        if not self._o_som_do_motor_firmou(haptico):
            return None
        if sente:
            self._ultimo_do_motor = (haptico, self._relogio())
        if not self.so_com_sinal or sente:
            self._cauda_da_haptica = BLOCOS_DA_CAUDA_DA_HAPTICA
        if self._cauda_da_haptica > 0 and haptico.count(0) < len(haptico):
            self._cauda_da_haptica -= 1
            self._haptica_com_sinal = True
            return haptico
        if self._haptica_com_sinal or not self.so_com_sinal:
            self._haptica_com_sinal = False
            return bloco_de_silencio()
        return None

    def _o_bloco_que_cobre_a_falha(self) -> bytes | None:
        agora, (ultimo, quando) = self._relogio(), self._ultimo_do_motor
        if self._o_motor_falha_desde is None:
            self._o_motor_falha_desde = agora
        if agora - self._o_motor_falha_desde > FALHA_QUE_DEVOLVE_O_MOTOR_S:
            self._a_haptica_mudou(saiu=False)
        if agora - quando <= FALHA_QUE_A_PONTE_COBRE_S:
            return ultimo
        if not self.a_haptica_saiu:
            self._o_motor_falha_desde = None
        return None

    def _o_motor_vai_pelo_som(self) -> bool:
        if not self.a_haptica_saiu and self._o_motor_falha_desde is None:
            return False
        return self.pede_vibracao is not None and self.pede_vibracao()

    def _a_haptica_mudou(self, *, saiu: bool) -> None:
        if saiu == self.a_haptica_saiu:
            return
        self.a_haptica_saiu = saiu
        if self.ao_sair_a_haptica is not None:
            self.ao_sair_a_haptica()

    def _o_som_do_motor_firmou(self, haptico: bytes) -> bool:
        if self.a_haptica_saiu or self.pede_vibracao is None or not self.pede_vibracao():
            return True
        if pico_do_bloco(haptico) <= PICO_QUE_NAO_SE_SENTE:
            return False
        agora, (desde, ultimo) = self._relogio(), self._som_do_motor
        if agora - ultimo > FALHA_DO_SOM_DO_MOTOR_S:
            desde = agora
        self._som_do_motor = (desde, agora)
        return agora - desde >= O_SOM_DO_MOTOR_FIRMA_S

    @property
    def bytes_de_pcm_da_haptica(self) -> int:
        return QUADROS_POR_BLOCO_HAPTICO * 2 * CANAIS_DA_HAPTICA

    def _bloco_haptico(self) -> bytes | None:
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
            self._frentes.extend(self._separador.alimentar(pcm))
        bloco = self._blocos.pop(0)
        self._frente_do_quadro = self._frentes.pop(0) if self._frentes else b""
        self.contagem.blocos_hapticos += 1
        pico = max((b - 256 if b > 127 else b) for b in bloco) if bloco else 0
        pico = max(pico, -min((b - 256 if b > 127 else b) for b in bloco)) if bloco else 0
        if pico == 0:
            self.contagem.hapticos_mudos += 1
        elif pico > self.contagem.pico_haptico:
            self.contagem.pico_haptico = pico
        return bloco

    @property
    def intervalo_de_envio_s(self) -> float:
        return INTERVALO_DE_ENVIO_035

    def _anotar_a_haptica(self, report: bytes, *, saiu: bool) -> None:
        if report is not self._com_vibracao:
            return
        self._cedidos_da_haptica = 0 if saiu else self._cedidos_da_haptica + 1
        espera = 0 < self._cedidos_da_haptica < CEDIDOS_QUE_CALAM_A_HAPTICA
        if not espera:
            self._a_haptica_mudou(saiu=saiu)

    def escrever(self, report: bytes) -> bool:
        if self.seco or self.escritor is None:
            return True
        vaga = self.vaga
        if vaga is not None:
            if vaga.derrubar:
                self.fila_parada = True
                return False
            if vaga.cedendo:
                self.contagem.quadros_cedidos_ao_governador += 1
                self._anotar_a_haptica(report, saiu=False)
                return True
        calado_desde, self._calado_desde = self._calado_desde, None
        if calado_desde is not None and self._cedendo_desde is not None:
            self._cedendo_desde += max(0.0, self._relogio() - calado_desde)
        try:
            escritos = int(self.escritor(report))
        except OSError as erro:
            if erro.errno in FILA_CHEIA_DO_KERNEL:
                self.contagem.quadros_cedidos_por_fila_cheia += 1
                self._anotar_a_haptica(report, saiu=False)
                agora = self._relogio()
                if not self._cedendo or self._cedendo_desde is None:
                    self._cedendo = True
                    self._cedendo_desde = agora
                    logger.info("som_radio_cedendo_a_fila_cheia", erro=str(erro))
                elif agora - self._cedendo_desde > TETO_DE_CEDER_S:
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
        self._anotar_a_haptica(report, saiu=True)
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


FOLGA_DO_GRAVADOR_S = 0.1


def fonte_sem_represa(fd: int, *, teto: int, alinhamento: int) -> Callable[[int], bytes]:
    meu = os.dup(fd)
    guardado = bytearray()
    chegou = threading.Condition()
    estado = {"fim": False, "teto": max(teto - teto % alinhamento, alinhamento)}
    vigia: threading.Event | None = None

    def _soa(quem: threading.Event | None) -> bool:
        nonlocal vigia
        with chegou:
            vigia = quem
            return quem is not None and (bool(estado["fim"]) or soa_o_pcm(guardado))

    def _escoar() -> None:
        try:
            while True:
                try:
                    pedaco = os.read(meu, 65536)
                except OSError:
                    break
                if not pedaco:
                    break
                with chegou:
                    guardado.extend(pedaco)
                    sobra = len(guardado) - estado["teto"]
                    if sobra > 0:
                        del guardado[: sobra + (-sobra) % alinhamento]
                    if vigia is not None and soa_o_pcm(pedaco):
                        vigia.set()
                    chegou.notify()
        finally:
            with contextlib.suppress(OSError):
                os.close(meu)
            with chegou:
                estado["fim"] = True
                if vigia is not None:
                    vigia.set()
                chegou.notify()

    threading.Thread(target=_escoar, name="hefesto-escoa-o-gravador", daemon=True).start()

    def _ler(quantos: int) -> bytes:
        repouso = _REPOUSO.get()
        if repouso is not None:
            repouso.fontes.add(_soa)
        cobrir = _COBRE_O_ATRASO.get()
        espera = None if cobrir is None else 0.0
        while True:
            with chegou:
                estado["teto"] = max(estado["teto"], 2 * quantos - (2 * quantos) % alinhamento)
                if chegou.wait_for(lambda: len(guardado) >= quantos or estado["fim"], espera):
                    pedaco = bytes(guardado[:quantos])
                    del guardado[:quantos]
                    return pedaco
            espera = None if cobrir is None else cobrir()

    return _ler


SOLTURA_DO_LIMITADOR_S = 0.3


def fonte_limitada(
    fonte: Callable[[int], bytes],
    *,
    taxa: int,
    canais: int = CANAIS_DO_ENCODER,
) -> Callable[[int], bytes]:
    import numpy as np

    estado = {"ganho": 1.0}
    volta_por_quadro = 1.0 / (taxa * SOLTURA_DO_LIMITADOR_S)

    def _ler(quantos: int) -> bytes:
        bruto = fonte(quantos * 2)
        bruto = bruto[: len(bruto) - len(bruto) % (4 * canais)]
        if not bruto:
            return b""
        som = np.frombuffer(bruto, dtype="<f4")
        pico = float(np.abs(som).max())
        if not np.isfinite(pico):
            som = np.nan_to_num(som, nan=0.0, posinf=1.0, neginf=-1.0)
            pico = float(np.abs(som).max())
        antes = estado["ganho"]
        if pico <= 1.0 and antes >= 1.0:
            return bytes(np.rint(som * 32767.0).astype("<i2").tobytes())
        quadros = len(som) // canais
        alvo = min(1.0, 1.0 / pico) if pico > 0.0 else 1.0
        if alvo < antes:
            ganhos = np.full(quadros, alvo)
            depois = alvo
        else:
            depois = min(alvo, antes + volta_por_quadro * quadros)
            ganhos = np.linspace(antes, depois, quadros, endpoint=False)
        estado["ganho"] = depois
        limitado = som.reshape(quadros, canais) * ganhos[:, None]
        return bytes(np.clip(np.rint(limitado * 32767.0), -32768, 32767).astype("<i2").tobytes())

    return _ler


def fonte_com_ritmo(
    fonte: Callable[[int], bytes],
    *,
    ms_por_report: float,
    agora: Callable[[], float] | None = None,
    dormir: Callable[[float], None] | None = None,
) -> Callable[[int], bytes]:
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
    def _escrever(dados: bytes) -> int:
        return os.write(fd, dados)

    return _escrever


@dataclass(frozen=True)
class Diagnostico:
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
    alvo = nome.encode("ascii")
    for pasta in porta_do_som.diretorios_de_modulos():
        so = Path(pasta) / "libpipewire-module-protocol-pulse.so"
        try:
            if alvo in so.read_bytes():
                return True
        except OSError:
            continue
    return False


def _tem_so_pipewire(arquivo: str) -> bool:
    return porta_do_som.tem_modulo(arquivo)


def versao_libopus() -> str | None:
    try:
        lib = _carregar_libopus_encoder()
        lib.opus_get_version_string.restype = ctypes.c_char_p
        bruto = lib.opus_get_version_string()
        return str(bytes(bruto).decode("utf-8", "replace"))
    except Exception:
        return None


def diagnosticar(uniqs: Sequence[str] | None = None) -> Diagnostico:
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


_DIZEDOR_DA_FONTE: Callable[[str], str] | None = None


def registrar_dizedor_da_fonte(
    dizedor: Callable[[str], str] | None,
) -> Callable[[str], str] | None:
    global _DIZEDOR_DA_FONTE
    anterior = _DIZEDOR_DA_FONTE
    _DIZEDOR_DA_FONTE = dizedor
    return anterior


def fonte_publicada(uniq: str) -> str:
    dizedor = _DIZEDOR_DA_FONTE
    if dizedor is None or not uniq:
        return ""
    try:
        fonte = dizedor(uniq)
    except Exception:  # pragma: no cover
        logger.debug("fonte_do_controle_ilegivel", uniq=uniq, exc_info=True)
        return ""
    return fonte if fonte in (FONTE_MIX, FONTE_SFX) else ""


FONTE_MIX = "mix"
FONTE_SFX = "sfx"

FONTE_PADRAO = FONTE_SFX


def a_ponte_do_radio_sabe_montar() -> bool:
    return True


def ha_gravador_de_monitor() -> bool:
    return any(shutil.which(binario) is not None
               for binario, _modelo in GRAVADORES_DO_MONITOR)


def a_ponte_do_radio_pode_subir() -> tuple[bool, str]:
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
    if not nome:
        return False
    tocando = sinks_que_tocam([nome], runner, na_duvida=None)
    if tocando is None:
        return na_duvida
    return nome in tocando


JANELA_DO_SINAL_S = 1.0

SURDO_S = 0.5


def tem_sinal_no_pcm(pcm: bytes, *, canais: int = CANAIS_DO_ENCODER) -> bool:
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
    def __init__(self, relogio: Callable[[], float] | None = None) -> None:
        self._relogio = relogio or time.monotonic
        self._trava = threading.Lock()
        self._ultimo_sinal: dict[str, float] = {}
        self._ultima_leitura: dict[str, float] = {}
        self._estado: dict[str, bool] = {}
        self._quem_ouve: list[Any] = []

    def escutar(self, aviso: Callable[[str], Any]) -> None:
        import weakref

        ref: Any
        try:
            ref = weakref.WeakMethod(aviso)
        except TypeError:

            def ref() -> Callable[[str], Any]:
                return aviso

        with self._trava:
            self._quem_ouve.append(ref)

    def ouvir(self, no: str, com_sinal: bool) -> None:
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
            except Exception:
                logger.debug("sinal_aviso_falhou", no=no, exc_info=True)
        if mudou:
            logger.debug("sinal_do_no_mudou", no=no, com_sinal=estado)
            with self._trava:
                self._quem_ouve = [r for r in self._quem_ouve if r() is not None]

    def tem_sinal(self, no: str) -> bool | None:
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


OUVIDO = OuvidoDosNos()


def no_da_frente(no: str) -> str:
    return f"{no}#frente" if no else ""


def fonte_que_ouve(
    fonte: Callable[[int], bytes], no: str, *, canais: int = CANAIS_DO_ENCODER
) -> Callable[[int], bytes]:
    if not no:
        return fonte

    def _ler(quantos: int) -> bytes:
        pcm = fonte(quantos)
        if pcm:
            OUVIDO.ouvir(no, tem_sinal_no_pcm(pcm, canais=canais))
            if canais == CANAIS_DA_HAPTICA:
                OUVIDO.ouvir(no_da_frente(no), tem_sinal_na_frente(pcm, canais))
        return pcm

    return _ler


RECUO_PROIBIDO_DO_OUVIDO: tuple[str, ...] = (
    "node.dont-reconnect=true",
    "node.dont-fallback=true",
    *SEM_MEMORIA,
)

CAPTURA_PASSIVA: tuple[str, ...] = ("node.passive=true",)

TAXA_DO_OUVIDO_DA_PLACA = 8_000


class OuvidoDoNo:
    propriedades: tuple[str, ...] = RECUO_PROIBIDO_DO_OUVIDO

    def __init__(
        self,
        *,
        no: str,
        uniq: str,
        canais: int = CANAIS_DA_HAPTICA,
        papel: str = "ouvido",
        abrir: Callable[[list[str]], Any] | None = None,
    ) -> None:
        self.no = no
        self.uniq = uniq
        self.canais = int(canais)
        self.papel = papel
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
        if self.vivo:
            return True
        fonte, proc, motivo = fonte_do_monitor_do_no(
            self.no,
            uniq=self.uniq,
            papel=self.papel,
            abrir=self._abrir,
            taxa=TAXA_DO_OUVIDO_DA_PLACA,
            canais=self.canais,
            propriedades=self.propriedades,
        )
        if fonte is None:
            self.motivo = motivo
            return False
        self._proc = proc
        self._parar = threading.Event()
        ouvir = fonte_que_ouve(fonte, self.no, canais=self.canais)
        tamanho = (TAXA_DO_OUVIDO_DA_PLACA // 100) * 2 * self.canais
        parar = self._parar

        def _escutar() -> None:
            try:
                while not parar.is_set():
                    if not ouvir(tamanho):
                        return
            except Exception:
                logger.debug("som_ouvido_do_no_caiu", papel=self.papel, exc_info=True)

        self._fio = threading.Thread(
            target=_escutar, name=f"hefesto-ouvido-{self.papel}", daemon=True
        )
        self._fio.start()
        return True

    def descer(self) -> None:
        from hefesto_dualsense4unix.integrations.filho_de_som import (
            derrubar_leitor_de_pipe,
        )

        self._parar.set()
        proc, self._proc = self._proc, None
        fio, self._fio = self._fio, None
        if proc is not None:
            with contextlib.suppress(Exception):
                derrubar_leitor_de_pipe(proc, leitor=fio)


class OuvidoDaPlaca(OuvidoDoNo):
    propriedades = (*RECUO_PROIBIDO_DO_OUVIDO, *CAPTURA_PASSIVA)

    def __init__(
        self,
        *,
        placa: str,
        uniq: str,
        abrir: Callable[[list[str]], Any] | None = None,
    ) -> None:
        super().__init__(
            no=placa, uniq=uniq, canais=CANAIS_DA_HAPTICA, papel="placa", abrir=abrir
        )
        self.placa = placa


PISO_DOS_MOTORES = 100

_PLACAS_COMO_ESTAVAM: dict[str, list[int]] = {}
_TRAVA_DAS_PLACAS = threading.Lock()


def volumes_do_sink(nome: str, runner: Callable[[list[str]], str | None] | None = None
                    ) -> list[int] | None:
    correr: Any = runner or rodar_pactl
    return porta_do_som.volumes_do_no("sinks", nome, correr)


def garantir_a_placa_cheia(
    nome: str, runner: Callable[[list[str]], str | None] | None = None
) -> bool:
    volumes = volumes_do_sink(nome, runner)
    if not volumes or len(volumes) < 4:
        return False
    if all(v == PISO_DOS_MOTORES for v in volumes[:4]):
        return False
    if "HEFESTO" not in nome:
        with _TRAVA_DAS_PLACAS:
            _PLACAS_COMO_ESTAVAM.setdefault(nome, list(volumes[:4]))
    subir_sem_salto(nome, volumes[:4], PISO_DOS_MOTORES, runner)
    logger.info("som_placa_cheia", sink=nome, eram=volumes[:4], agora=PISO_DOS_MOTORES)
    return True


DEGRAUS_DA_SUBIDA = (25, 50, 75)

PASSO_DA_SUBIDA_S = 0.02


def subir_sem_salto(
    nome: str,
    eram: Sequence[int],
    alvo: int,
    runner: Callable[[list[str]], str | None] | None = None,
) -> None:
    correr: Any = runner or rodar_pactl
    eram = list(eram)
    if any(v < alvo for v in eram) and sinks_que_tocam([nome], correr, na_duvida={nome}):
        for degrau in DEGRAUS_DA_SUBIDA:
            if degrau < alvo and any(v < degrau for v in eram):
                correr(["pactl", "set-sink-volume", nome, *[f"{max(v, degrau)}%" for v in eram]])
                time.sleep(PASSO_DA_SUBIDA_S)
    correr(["pactl", "set-sink-volume", nome, *[f"{alvo}%"] * len(eram)])


def devolver_as_placas(
    runner: Callable[[list[str]], str | None] | None = None,
) -> list[str]:
    with _TRAVA_DAS_PLACAS:
        placas = dict(_PLACAS_COMO_ESTAVAM)
        _PLACAS_COMO_ESTAVAM.clear()
    correr: Any = runner or rodar_pactl
    devolvidas: list[str] = []
    for nome, eram in placas.items():
        if _o_recuo().mudo():
            break
        try:
            correr(["pactl", "set-sink-volume", nome, *[f"{v}%" for v in eram]])
        except Exception as exc:
            logger.warning("som_placa_nao_devolvida", sink=nome, err=str(exc))
            continue
        devolvidas.append(nome)
        logger.info("som_placa_devolvida", sink=nome, agora=eram)
    return devolvidas


def sinks_com_motores(runner: Callable[[list[str]], str | None] | None = None
                      ) -> list[str]:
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
    fluxos = fluxos_por_sink(nomes, runner)
    if fluxos is None:
        return na_duvida
    return {nome for nome, clientes in fluxos.items() if clientes}


SEM_CLIENTE = "-"


def fluxos_por_sink(
    nomes: Iterable[str],
    runner: Callable[[list[str]], str | None] | None = None,
) -> dict[str, tuple[str, ...]] | None:
    alvos = {n for n in nomes if n}
    if not alvos:
        return {}
    correr: Any = runner or rodar_pactl
    sinks = correr(["pactl", "list", "short", "sinks"])
    if sinks is None:
        return None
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
    fluxos = fluxos_por_sink(nomes, runner)
    if fluxos is None:
        return None
    return frozenset(
        cliente
        for clientes in fluxos.values()
        for cliente in clientes
        if cliente and cliente != SEM_CLIENTE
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
    from hefesto_dualsense4unix.integrations.filho_de_som import (
        derrubar_leitor_de_pipe,
        lancar_leitor,
    )

    if not id_do_no:
        return None, None, "o controle não tem nó de som publicado"
    rotulo = rotulo_do_gravador(uniq=uniq, papel=papel)
    if not rotulo:
        return None, None, "sem `uniq` não há rótulo único para o gravador"
    taxa = taxa_da_fonte(papel) if taxa is None else taxa
    argv = argv_do_gravador(
        f"{id_do_no}.monitor",
        rotulo=rotulo,
        taxa=taxa,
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
    sem_represa = fonte_sem_represa(
        saida.fileno(), teto=int(taxa * FOLGA_DO_GRAVADOR_S) * canais * 4, alinhamento=canais * 4)
    return fonte_limitada(sem_represa, taxa=taxa, canais=canais), proc, ""


TAXA_DA_CAIXA_NO_CABO = TAXA_DE_ENTRADA
LATENCIA_DO_TOCADOR_DA_CAIXA_MS = 20
BYTES_POR_LEITURA_DA_CAIXA = AMOSTRAS_POR_QUADRO * CANAIS_DO_ENCODER * 2
RECUO_PROIBIDO_DA_CAIXA: tuple[str, ...] = (
    "node.dont-fallback=true",
    "node.dont-reconnect=true",
    *SEM_MEMORIA,
    "channelmix.upmix=false",
)


def argv_do_tocador_da_caixa(
    sink: str,
    rotulo: str,
    *,
    achar: Callable[[str], str | None] = shutil.which,
    serial_de: Callable[[str], int | None] | None = None,
) -> list[str]:
    if not sink or not rotulo:
        return []
    if achar("pacat") is not None:
        return [
            "pacat", "--playback", "--raw", f"--device={sink}",
            f"--rate={TAXA_DA_CAIXA_NO_CABO}", f"--channels={CANAIS_DO_ENCODER}",
            "--format=s16le", f"--channel-map={CANAIS_DO_ALTO_FALANTE}",
            f"--latency-msec={LATENCIA_DO_TOCADOR_DA_CAIXA_MS}", "--volume=65536",
            f"--client-name={rotulo}", f"--stream-name={rotulo}",
            f"--property=node.name={rotulo}",
            *(f"--property={p}" for p in RECUO_PROIBIDO_DA_CAIXA),
        ]
    if achar("pw-cat") is not None and o_servidor_e_o_pipewire():
        serial = (serial_de or serial_do_no)(sink)
        if serial is not None:
            raw = ("--raw",) if porta_do_som.aceita_raw_no_pipewire("pw-cat", achar) else ()
            return [
                "pw-cat", "--playback", *raw, f"--target={serial}",
                f"--rate={TAXA_DA_CAIXA_NO_CABO}", f"--channels={CANAIS_DO_ENCODER}",
                "--format=s16", "--channel-map=FL,FR",
                f"--latency={LATENCIA_DO_TOCADOR_DA_CAIXA_MS}ms", "--volume=1.0",
                "-P", " ".join((f"node.name={rotulo}", f"media.name={rotulo}",
                                *RECUO_PROIBIDO_DA_CAIXA)),
                "-",
            ]
    return []


VOLTAS_DA_SOBRA_DA_CAIXA = 32
SOBRA_QUE_SAI_NO_SILENCIO = BYTES_POR_LEITURA_DA_CAIXA
SOBRA_QUE_SAI_SEMPRE = 4 * BYTES_POR_LEITURA_DA_CAIXA
AVISO_DA_SOBRA_DA_CAIXA_S = 60.0


def som_esperando_no_cano(fd: int) -> int:
    esperando = ctypes.c_int(0)
    try:
        fcntl.ioctl(fd, termios.FIONREAD, esperando)
    except OSError:
        return 0
    return int(esperando.value)


ATRASO_DO_CABO_COM_RADIO_MS = 140
_O_RADIO_TOCA_JUNTO = threading.Event()


def marcar_o_radio_junto(junto: bool) -> None:
    if junto:
        _O_RADIO_TOCA_JUNTO.set()
    else:
        _O_RADIO_TOCA_JUNTO.clear()


def espera_do_cabo_em_bytes() -> int:
    if not _O_RADIO_TOCA_JUNTO.is_set():
        return 0
    return ATRASO_DO_CABO_COM_RADIO_MS * BYTES_POR_LEITURA_DA_CAIXA // 10


class EsperaDoCabo:
    def __init__(self) -> None:
        self._guardado = bytearray()

    def passar(self, bloco: bytes, alvo: int) -> bytes:
        self._guardado += bloco
        sobra = len(self._guardado) - alvo
        if sobra <= 0:
            return b""
        if sobra > len(bloco):
            del self._guardado[: sobra - len(bloco)]
            sobra = len(bloco)
        sai = bytes(self._guardado[:sobra])
        del self._guardado[:sobra]
        return sai


class SobraDaCaixa:
    def __init__(self) -> None:
        self._vistas: deque[int] = deque(maxlen=VOLTAS_DA_SOBRA_DA_CAIXA)
        self.fora = 0

    def sai(self, esperando: int, bloco: bytes) -> bool:
        self._vistas.append(int(esperando))
        if len(self._vistas) < VOLTAS_DA_SOBRA_DA_CAIXA:
            return False
        firme = min(self._vistas)
        if firme < SOBRA_QUE_SAI_NO_SILENCIO:
            return False
        if firme < SOBRA_QUE_SAI_SEMPRE and bloco != bytes(len(bloco)):
            return False
        self._vistas = deque(
            (max(0, vista - len(bloco)) for vista in self._vistas),
            maxlen=VOLTAS_DA_SOBRA_DA_CAIXA,
        )
        self.fora += len(bloco)
        return True

    def fora_ms(self) -> int:
        return self.fora * 10 // BYTES_POR_LEITURA_DA_CAIXA


def lancar_tocador(argv: Sequence[str]) -> subprocess.Popen[bytes]:
    from hefesto_dualsense4unix.integrations.filho_de_som import lancar_filho

    return lancar_filho(
        argv, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class CaixaQueSeparaNoCabo:
    def __init__(
        self,
        *,
        uniq: str,
        no: str,
        sink: str,
        so_efeitos: bool | Callable[[], bool] = True,
        lancar_gravador: Callable[[list[str]], Any] | None = None,
        lancar_o_tocador: Callable[[list[str]], Any] | None = None,
        argv_tocador: Callable[[str, str], list[str]] | None = None,
        espera: Callable[[], int] = espera_do_cabo_em_bytes,
    ) -> None:
        self.uniq = str(uniq)
        self.no = str(no)
        self.sink = str(sink)
        self.so_efeitos = so_efeitos
        self._espera = espera
        self._lancar_gravador = lancar_gravador
        self._lancar_o_tocador = lancar_o_tocador or lancar_tocador
        self._argv_tocador = argv_tocador or argv_do_tocador_da_caixa
        self._gravador: Any = None
        self._tocador: Any = None
        self._thread: threading.Thread | None = None
        self._parar = threading.Event()
        self.motivo = ""

    def viva(self) -> bool:
        thread = self._thread
        return thread is not None and thread.is_alive() and not self._parar.is_set()

    def subir(self) -> bool:
        from hefesto_dualsense4unix.integrations.filho_de_som import derrubar_leitor_de_pipe

        if self.viva():
            return True
        separador = separador_da_caixa(TAXA_DA_CAIXA_NO_CABO, self.so_efeitos)
        if separador is None:
            self.motivo = "o separador não monta nesta máquina"
            return False
        rotulo = rotulo_do_gravador(uniq=self.uniq, papel="caixa")
        argv = self._argv_tocador(self.sink, f"{rotulo}-saida") if rotulo else []
        if not argv:
            self.motivo = "nem `pw-cat` nem `pacat` para tocar na placa"
            return False
        fonte, gravador, motivo = fonte_do_monitor_do_no(
            self.no,
            uniq=self.uniq,
            papel="caixa",
            abrir=self._lancar_gravador,
            taxa=TAXA_DA_CAIXA_NO_CABO,
            propriedades=CAPTURA_PASSIVA,
        )
        if fonte is None:
            if gravador is not None:
                derrubar_leitor_de_pipe(gravador)
            self.motivo = motivo
            return False
        try:
            tocador = self._lancar_o_tocador(argv)
        except OSError as erro:
            derrubar_leitor_de_pipe(gravador)
            self.motivo = f"não consegui abrir o tocador da caixa: {erro}"
            return False
        entrada = getattr(tocador, "stdin", None)
        if entrada is None:
            derrubar_leitor_de_pipe(gravador)
            derrubar_leitor_de_pipe(tocador)
            self.motivo = "o tocador da caixa subiu sem `stdin`"
            return False
        self._gravador, self._tocador = gravador, tocador
        self._parar = threading.Event()
        self._thread = threading.Thread(
            target=self._laco,
            args=(fonte, entrada.fileno(), separador, self._parar),
            name=f"som-caixa-{so_hex(self.uniq)[:6]}",
            daemon=True,
        )
        self._thread.start()
        self.motivo = ""
        logger.info("som_caixa_separada_de_pe", uniq=self.uniq, sink=self.sink)
        return True

    def _laco(
        self,
        fonte: Callable[[int], bytes],
        saida: int,
        separador: Any,
        parar: threading.Event,
    ) -> None:
        por_que = "a caixa desceu"
        sobra = SobraDaCaixa()
        espera = EsperaDoCabo()
        avisado = float("-inf")
        try:
            while not parar.is_set():
                pcm = fonte(BYTES_POR_LEITURA_DA_CAIXA)
                if not pcm:
                    por_que = "o gravador do nó secou"
                    break
                bloco = espera.passar(separador.processar(pcm), self._espera())
                if not bloco:
                    continue
                if sobra.sai(som_esperando_no_cano(saida), bloco):
                    agora = time.monotonic()
                    if agora - avisado >= AVISO_DA_SOBRA_DA_CAIXA_S:
                        avisado = agora
                        logger.info(
                            "som_caixa_devolveu_o_atraso", uniq=self.uniq, ms=sobra.fora_ms())
                    continue
                dados = memoryview(bloco)
                while dados:
                    escritos = os.write(saida, dados)
                    dados = dados[escritos:]
        except OSError:
            por_que = "o tocador da placa fechou"
        finally:
            parar.set()
            logger.info("som_caixa_separada_saiu", uniq=self.uniq, por_que=por_que)

    def descer(self) -> None:
        from hefesto_dualsense4unix.integrations.filho_de_som import (
            ESPERA_PELO_FIM_S,
            derrubar_leitor_de_pipe,
        )

        self._parar.set()
        gravador, self._gravador = self._gravador, None
        tocador, self._tocador = self._tocador, None
        thread, self._thread = self._thread, None
        if thread is threading.current_thread():
            thread = None
        if tocador is not None:
            tocador.terminate()
        if gravador is not None:
            derrubar_leitor_de_pipe(gravador, leitor=thread)
        if thread is not None:
            thread.join(timeout=ESPERA_PELO_FIM_S)
        if tocador is not None:
            entrada = getattr(tocador, "stdin", None)
            if entrada is not None and (thread is None or not thread.is_alive()):
                entrada.close()
            derrubar_leitor_de_pipe(tocador)


def separador_da_caixa(taxa_hz: int, so_efeitos: bool | Callable[[], bool]) -> Any:
    if so_efeitos is False:
        return None
    from hefesto_dualsense4unix.integrations.separador_do_som import (
        SeparadorDoSom,
        o_separador_cabe_aqui,
    )

    if not o_separador_cabe_aqui():
        logger.info("som_caixa_sem_separador", motivo="o numpy não está nesta máquina")
        return None
    try:
        return SeparadorDoSom(taxa_hz, canais=CANAIS_DO_ENCODER, so_efeitos=so_efeitos)
    except Exception:  # pragma: no cover
        logger.warning("som_caixa_separador_nao_montou", exc_info=True)
        return None


class PonteDeSomPorRadio:
    RELATORIO = f"0x{DEGRAU_COMBINADO:02x}"

    def __init__(
        self,
        *,
        uniq: str,
        abrir_hidraw: Callable[[], int | None],
        fonte_de_pcm: Callable[[int], bytes],
        rota: int = BLOCO_SPEAKER,
        com_microfone: bool | Callable[[], bool] = False,
        seco: bool = False,
        gravador: Any | None = None,
        fonte_de_haptica: Callable[[int], bytes] | None = None,
        gravador_da_haptica: Any | None = None,
        leva_a_haptica: bool | Callable[[], bool] = True,
        vaga: Any = None,
        tipo: str = "som",
        so_com_sinal: bool = True,
        relogio: Callable[[], float] | None = None,
        no_do_som: str = "",
        no_da_haptica: str = "",
        ganho_da_haptica: float | Callable[[], float] = 1.0,
        so_efeitos: bool | Callable[[], bool] = False,
        ao_sair_a_haptica: Callable[[], object] | None = None,
        pede_vibracao: Callable[[], bool] | None = None,
    ) -> None:
        self.uniq = uniq
        self.ao_sair_a_haptica = ao_sair_a_haptica
        self.pede_vibracao = pede_vibracao
        self.ganho_da_haptica = ganho_da_haptica
        self.so_efeitos = so_efeitos
        self._no_do_som = no_do_som
        self._no_da_haptica = no_da_haptica
        self.so_com_sinal = bool(so_com_sinal)
        self._relogio = relogio
        self._vaga = vaga
        self.tipo = tipo
        self._abrir_hidraw = abrir_hidraw
        self._fonte = fonte_de_pcm
        self._fonte_da_haptica = fonte_de_haptica
        self._gravador_da_haptica = gravador_da_haptica
        self.leva_a_haptica = leva_a_haptica
        self.rota = rota
        self.com_microfone = com_microfone
        self._seco = bool(seco)
        self._bomba: BombaDeSomPeloRadio | None = None
        self._thread: threading.Thread | None = None
        self._gravador: Any | None = gravador
        self.como_morreu_o_gravador: Any | None = None
        self._parar: threading.Event | None = None
        self.motivo: str = ""

    @property
    def le_a_haptica(self) -> bool:
        return self._fonte_da_haptica is not None

    def esta_de_pe(self) -> bool:
        parar = self._parar
        return self._corrida_viva() and (parar is None or not parar.is_set())

    def a_haptica_saiu(self) -> bool:
        bomba = self._bomba
        return bomba is not None and bomba.a_haptica_saiu

    def trocar_a_haptica(
        self,
        *,
        fonte: Callable[[int], bytes] | None,
        gravador: Any | None,
        no: str,
        esperar_s: float = ESPERA_PELA_TROCA_DA_HAPTICA_S,
    ) -> bool:
        from hefesto_dualsense4unix.integrations.filho_de_som import (
            derrubar_leitor_de_pipe,
        )

        bomba = self._bomba
        if bomba is None or not self.esta_de_pe():
            return False
        if not o_gravador_ja_entrega(gravador, esperar_s):
            return False
        ouvida = (
            None if fonte is None else fonte_que_ouve(fonte, no, canais=CANAIS_DA_HAPTICA)
        )
        pedido = bomba.pedir_a_troca_da_haptica(ouvida)
        if not pedido[1].wait(esperar_s) and bomba.desistir_da_troca_da_haptica(pedido):
            return False
        pedido[1].wait(esperar_s)
        antigo, self._gravador_da_haptica = self._gravador_da_haptica, gravador
        self._fonte_da_haptica = fonte
        self._no_da_haptica = no
        if antigo is not None:
            derrubar_leitor_de_pipe(antigo)
            logger.info("haptica_radio_gravador_colhido", uniq=self.uniq)
        return True

    def _corrida_viva(self) -> bool:
        thread = self._thread
        return thread is not None and thread.is_alive()

    def subir(self) -> bool:
        if self.esta_de_pe():
            return True
        if self._corrida_viva():
            self.motivo = (
                "a ponte anterior deste controle ainda está descendo; "
                "não subo enquanto isso"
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
        self._acabou = False
        fonte_da_haptica = (
            fonte_que_ouve(
                self._fonte_da_haptica, self._no_da_haptica, canais=CANAIS_DA_HAPTICA
            )
            if self._fonte_da_haptica is not None
            else None
        )
        self._bomba = BombaDeSomPeloRadio(
            fonte=fonte_que_ouve(self._fonte, self._no_do_som),
            escritor=escritor_de_hidraw(fd),
            tag_audio=self.rota,
            seco=self._seco,
            com_microfone=self.com_microfone,
            fonte_haptica=fonte_da_haptica,
            leva_a_haptica=self.leva_a_haptica,
            vaga=self._vaga,
            so_com_sinal=self.so_com_sinal,
            relogio=self._relogio,
            ganho_da_haptica=self.ganho_da_haptica,
            separador_do_som=separador_da_caixa(TAXA_DA_FONTE_DO_SOM, self.so_efeitos),
            uniq=self.uniq,
            ao_sair_a_haptica=self.ao_sair_a_haptica,
            pede_vibracao=self.pede_vibracao,
        )
        self._thread = threading.Thread(
            target=self._laco,
            args=(fd, parar),
            name=f"som-radio-{self.uniq[:6]}",
            daemon=True,
        )
        self._thread.start()
        self.motivo = ""
        if self._vaga is not None:
            self._vaga.subiu(self.tipo)
        logger.info(
            "som_radio_ponte_de_pe",
            uniq=self.uniq,
            relatorio=self.RELATORIO,
            le_a_haptica=self.le_a_haptica,
        )
        return True

    def _laco(self, fd: int, parar: threading.Event) -> None:
        bomba = self._bomba
        if bomba is None:
            os.close(fd)
            self._soltar_a_vaga("a ponte não montou a bomba")
            return
        _COBRE_O_ATRASO.set(bomba.cobrir_o_atraso)
        _REPOUSO.set(bomba.repouso)
        por_que = "a ponte desceu"
        relogio = bomba.relogio
        comeco = relogio()
        leituras = 0
        try:
            while not parar.is_set():
                report = bomba.um_report()
                if report is None:
                    if parar.is_set():
                        break
                    logger.info("som_radio_fonte_secou", uniq=self.uniq)
                    por_que = A_FONTE_SECOU
                    break
                leituras += 1
                caiu = getattr(self._vaga, "derrubar", False)
                if (report or caiu) and not bomba.escrever(report):
                    if bomba.fila_parada:
                        self.motivo = MOTIVO_FILA_PARADA
                        por_que = MOTIVO_FILA_PARADA
                        logger.info("som_radio_ponte_caiu_na_fila_parada", uniq=self.uniq)
                    else:
                        por_que = "a escrita foi recusada"
                        logger.info("som_radio_escrita_recusada", uniq=self.uniq)
                    break
        finally:
            try:
                os.close(fd)
            except OSError:
                logger.debug("som_radio_fd_ja_fechado", uniq=self.uniq)
            self._dizer_o_que_fez(bomba, por_que, comeco, leituras)
            self._acabou = True
            self._soltar_a_vaga(por_que)

    def _dizer_o_que_fez(
        self, bomba: BombaDeSomPeloRadio, por_que: str, comeco: float, leituras: int
    ) -> None:
        try:
            segundos = bomba.relogio() - comeco
            contagem = bomba.contagem
            contagem.segundos = segundos
            logger.info(
                "som_radio_ponte_saiu",
                uniq=self.uniq,
                relatorio=self.RELATORIO,
                por_que=por_que,
                segundos_de_pe=round(segundos, 3),
                leituras=leituras,
                leituras_por_segundo=round(leituras / segundos, 2) if segundos > 0 else 0.0,
                escritas_aceitas=contagem.escritas_aceitas_pelo_kernel,
                quadros_de_som=contagem.quadros_opus,
                hapticos_no_fio=contagem.hapticos_no_fio,
                calados=contagem.reports_calados,
                repostos=contagem.quadros_repostos,
                cedidos=(
                    contagem.quadros_cedidos_por_fila_cheia
                    + contagem.quadros_cedidos_ao_governador
                ),
            )
        except Exception:
            logger.debug("som_radio_saida_nao_contada", uniq=self.uniq, exc_info=True)

    def _soltar_a_vaga(self, por_que: str) -> None:
        vaga = self._vaga
        if vaga is None:
            return
        try:
            vaga.soltar(por_que)
        except Exception:
            logger.debug("som_radio_vaga_nao_saiu", uniq=self.uniq, exc_info=True)

    def levou_algo(self) -> bool:
        bomba = self._bomba
        if bomba is None:
            return False
        contagem = bomba.contagem
        return contagem.quadros_opus > 0 or contagem.hapticos_no_fio > 0

    def terminou_sozinha(self) -> bool:
        thread = self._thread
        parar = self._parar
        return (
            thread is not None
            and (self._acabou or not thread.is_alive())
            and (parar is None or not parar.is_set())
        )

    def descer(self, *, esperar_s: float = 1.0) -> bool:
        from hefesto_dualsense4unix.integrations.filho_de_som import (
            derrubar_leitor_de_pipe,
        )

        parar = self._parar
        if parar is not None:
            parar.set()
        if self._bomba is not None:
            self._bomba.repouso.acordar()
        gravador, self._gravador = self._gravador, None
        haptico, self._gravador_da_haptica = self._gravador_da_haptica, None
        thread = self._thread
        if haptico is not None:
            derrubar_leitor_de_pipe(haptico, leitor=thread, junta_s=esperar_s)
            logger.info("haptica_radio_gravador_colhido", uniq=self.uniq)
        if gravador is not None:
            como = derrubar_leitor_de_pipe(gravador, leitor=thread, junta_s=esperar_s)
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
            self._soltar_a_vaga("a ponte não subiu")
            return True
        if thread.is_alive() and gravador is None:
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
        return self._bomba.contagem if self._bomba is not None else None


MOTIVO_NO_SEM_PONTE_NO_RADIO = (
    "o som do PC ainda não está saindo neste controle pelo rádio — o caminho "
    "existe e já foi ouvido, e o que falta é a ponte deste controle subir. "
    "Ligue-o no cabo para ouvir por ele enquanto isso."
)

MOTIVO_NO_SEM_SABER_MONTAR = (
    "o Hefesto ainda não sabe montar o pacote de áudio que este controle "
    "entende sem fio. Não é limite do aparelho: ligue-o no cabo para ouvir "
    "por ele enquanto isso."
)

MOTIVO_NO_SEM_PLACA_NO_CABO = (
    "o sistema ainda não publicou a placa de som deste controle, e sem a placa não "
    "há por onde o som entrar. Reconecte o cabo do controle."
)

MOTIVO_NO_SEM_ASSENTO = (
    "este controle ainda não tem um lugar de jogador, e o alto-falante leva o "
    "número do lugar. Reconecte o controle."
)

POR_CABO = "cabo"
POR_RADIO = "radio"

TRANSPORTE_CABO = "usb"
TRANSPORTE_RADIO = "bt"

_PALAVRAS_DE_RADIO = frozenset({"bt", "radio", "rádio", "bluetooth"})


def e_radio(transporte: str) -> bool:
    return str(transporte or "").strip().lower() in _PALAVRAS_DE_RADIO

CANAIS_DO_ALTO_FALANTE = "front-left,front-right"


@dataclass(frozen=True)
class RotaDoNo:
    tem_rota: bool
    sink: str = ""
    por_onde: str = ""
    motivo: str = ""
    fonte: str = FONTE_PADRAO
    monitor_do_mix: str | None = ""
    so_efeitos: bool = False
    pela_caixa: bool = False


def _sink_proprio_vivo(uniq: str, saida_curta: str) -> str:
    nome = nome_do_sink(uniq)
    if not nome:
        return ""
    for linha in saida_curta.splitlines():
        campos = linha.split("\t")
        if len(campos) >= 2 and campos[1].strip() == nome:
            return nome
    return ""


def e_no_de_vibracao(nome: str) -> bool:
    return f"_HEFESTO{PREFIXO_DA_MARCA_DO_APARELHO}" in str(nome or "")


def sink_do_controle(
    uniq: str,
    uniqs_na_mesa: Sequence[str] = (),
    *,
    runner: Callable[[list[str]], str | None] | None = None,
) -> str:
    from hefesto_dualsense4unix.integrations.fontes_de_captura import (
        CasamentoUSB,
        escolher_sink,
        sinks_dualsense,
    )

    if not uniq:
        return ""
    if _o_recuo().mudo():
        return ""
    ler = runner if runner is not None else _rodar
    curtos = ler(["pactl", "list", "sinks", "short"]) or ""
    proprio = _sink_proprio_vivo(uniq, curtos)
    sinks = [s for s in sinks_dualsense(curtos) if not e_no_de_vibracao(s)]
    if not sinks:
        return proprio
    conhecidos = list(uniqs_na_mesa) or [uniq]
    usb: CasamentoUSB | None = None
    with contextlib.suppress(Exception):
        from hefesto_dualsense4unix.integrations.usb_pai import (
            usb_pai_por_no,
            usb_pai_por_uniq,
        )

        sysfs = porta_do_som.sysfs_por_no("sinks", ler)
        if sysfs:
            usb = CasamentoUSB(
                por_uniq=usb_pai_por_uniq(conhecidos),
                por_no=usb_pai_por_no(sysfs),
            )
    return escolher_sink(sinks, uniq, conhecidos, usb) or proprio


def saida_muda_do_controle(
    uniq: str,
    uniqs_na_mesa: Sequence[str] = (),
    *,
    runner: Callable[[list[str]], str | None] | None = None,
) -> bool | None:
    ler = runner if runner is not None else _rodar
    sink = sink_do_controle(uniq, uniqs_na_mesa, runner=ler)
    if not sink:
        return None
    return porta_do_som.muted_de_saida(ler(["pactl", "get-sink-mute", sink]) or "")


def monitor_da_saida_padrao(
    *, runner: Callable[[list[str]], str | None] | None = None
) -> str | None:
    if _o_recuo().mudo():
        return None
    ler = runner if runner is not None else _rodar
    padrao = (ler(["pactl", "get-default-sink"]) or "").strip()
    if not padrao or padrao.startswith("@"):
        return None
    return f"{padrao}.monitor"


def o_mix_fecha_laco(id_do_no: str, sink: str, monitor: str | None) -> bool:
    if not monitor:
        return False
    if id_do_no and monitor == f"{id_do_no}.monitor":
        return True
    return bool(sink) and monitor == f"{sink}.monitor"


_LACO_AVISADO: dict[str, str] = {}


def _mix_sem_laco(uniq: str, sink: str, monitor: str | None) -> str | None:
    chave = so_hex(str(uniq)) or str(uniq)
    if monitor is None or not o_mix_fecha_laco(nome_do_sink(uniq), sink, monitor):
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
    so_efeitos: bool = False,
) -> RotaDoNo:
    from hefesto_dualsense4unix.integrations.separador_do_som import o_separador_cabe_aqui

    fonte = fonte if fonte in (FONTE_MIX, FONTE_SFX) else FONTE_PADRAO
    so_efeitos = bool(so_efeitos) and o_separador_cabe_aqui()
    monitor: str | None = (
        monitor_da_saida_padrao(runner=runner) if fonte == FONTE_MIX else ""
    )
    if not uniq:
        return RotaDoNo(False, motivo=MOTIVO_NO_SEM_ASSENTO, fonte=fonte)
    if e_radio(transporte):
        if ponte_do_radio is not None and ponte_do_radio():
            return RotaDoNo(
                True,
                por_onde=POR_RADIO,
                fonte=fonte,
                monitor_do_mix=_mix_sem_laco(uniq, "", monitor),
                so_efeitos=so_efeitos,
            )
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
        so_efeitos=so_efeitos,
    )


def argv_para_ligar_o_no(id_do_no: str, sink: str) -> tuple[str, ...]:
    return (
        "pactl",
        "load-module",
        "module-loopback",
        f"source={id_do_no}.monitor",
        f"sink={sink}",
        f"channel_map={CANAIS_DO_ALTO_FALANTE}",
    )


def argv_para_ligar_o_mix(id_do_no: str, monitor: str) -> tuple[str, ...]:
    return (
        "pactl",
        "load-module",
        "module-loopback",
        f"source={monitor}",
        f"sink={id_do_no}",
    )


def argv_das_rotas(id_do_no: str, rota: RotaDoNo) -> tuple[tuple[str, ...], ...]:
    if not id_do_no or not rota.tem_rota:
        return ()
    comandos: list[tuple[str, ...]] = []
    if rota.sink and not (rota.so_efeitos or rota.pela_caixa):
        comandos.append(argv_para_ligar_o_no(id_do_no, rota.sink))
    if (
        rota.fonte == FONTE_MIX
        and rota.monitor_do_mix
        and not o_mix_fecha_laco(id_do_no, rota.sink, rota.monitor_do_mix)
    ):
        comandos.append(argv_para_ligar_o_mix(id_do_no, rota.monitor_do_mix))
    return tuple(comandos)


def descricao_do_alto_falante(uniq: str) -> str:
    from hefesto_dualsense4unix.integrations.dualsense_bt_audio import (
        numero_do_assento,
    )
    from hefesto_dualsense4unix.integrations.vestido_de_dualsense import rotulo_da_peca

    dono = str(uniq or "")
    return rotulo_da_peca(NOME_DO_ALTO_FALANTE_DO_CONTROLE, dono, numero_do_assento(dono))


if TYPE_CHECKING:
    from hefesto_dualsense4unix.integrations.dualsense_bt_audio import RecuoDoPactl

_SONDAGEM = ("pactl", "info")


def _o_recuo() -> RecuoDoPactl:
    from hefesto_dualsense4unix.integrations import dualsense_bt_audio

    return dualsense_bt_audio.PACTL


def _e_pactl(argv: Sequence[str]) -> bool:
    return bool(argv) and argv[0] == "pactl"


def _anotar_a_resposta(argv: Sequence[str]) -> None:
    if _e_pactl(argv):
        _o_recuo().respondeu()


def _com_o_recuo(
    runner: Callable[[list[str]], str | None],
) -> Callable[[list[str]], str | None]:

    def _perguntar(argv: list[str]) -> str | None:
        return _o_recuo().perguntar(runner, argv)

    return _perguntar


def _o_servidor_atende(runner: Callable[[list[str]], str | None], nome: str) -> bool:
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
    for argv in comandos:
        if _o_recuo().mudo():
            logger.debug("som_rota_espera_o_pactl", argv=" ".join(argv))
            return
        yield argv


FLAGS_DO_MOTOR_NO_COMMON = (
    rep.VALID_FLAG0_COMPATIBLE_VIBRATION | rep.VALID_FLAG0_HAPTICS_SELECT
)
BYTES_DO_MOTOR_NO_COMMON = (2, 3)


def estado_da_haptica(common: bytes | None = None) -> bytes:
    if common is None:
        return bytes(COMMON_LEN)
    if len(common) != COMMON_LEN:
        raise ValueError(
            f"o `common` tem de ter {COMMON_LEN} B medidos, veio com {len(common)}"
        )
    saida = bytearray(common)
    saida[0] &= ~FLAGS_DO_MOTOR_NO_COMMON & 0xFF
    saida[rep.COMMON_VALID_FLAG2] &= ~rep.VALID_FLAG2_COMPATIBLE_VIBRATION2 & 0xFF
    for indice in BYTES_DO_MOTOR_NO_COMMON:
        saida[indice] = 0
    return bytes(saida)


PREFIXOS_DO_NO_DO_HEFESTO: tuple[str, ...] = ("hefesto_", "hefesto-")

CLASSES_DE_SAIDA: tuple[str, ...] = ("Audio/Sink", "Audio/Duplex")

CLASSES_DE_ESCUTA: tuple[str, ...] = ("Stream/Input/Audio",)

CHAVE_DO_PADRAO_EFETIVO = "default.audio.sink"
CHAVE_DO_PADRAO_ESCOLHIDO = "default.configured.audio.sink"

TETO_DO_HISTORICO = 64


def e_no_do_hefesto(nome: str) -> bool:
    return str(nome or "").strip().lower().startswith(PREFIXOS_DO_NO_DO_HEFESTO)


def so_vira_padrao_por_escolha(nome: str) -> bool:
    from hefesto_dualsense4unix.integrations.fontes_de_captura import MARCADORES_DUALSENSE

    alvo = str(nome or "").strip().lower()
    return e_no_do_hefesto(alvo) or any(marca in alvo for marca in MARCADORES_DUALSENSE)


@dataclass(frozen=True)
class LigacaoDoGrafo:

    de: str
    ate: str
    dono: str


@dataclass(frozen=True)
class VereditoDoGrafo:

    ligacoes: tuple[LigacaoDoGrafo, ...]
    padrao: str
    escolhido: str
    saidas: tuple[tuple[str, int], ...]
    soltos: tuple[tuple[int, str], ...] = ()

    @property
    def sobras(self) -> tuple[LigacaoDoGrafo, ...]:
        return tuple(lig for lig in self.ligacoes if not lig.dono)

    @property
    def padrao_eleito_sozinho(self) -> bool:
        return so_vira_padrao_por_escolha(self.padrao) and self.padrao != self.escolhido


def _nome_do_metadado(valor: Any) -> str:
    import json

    if isinstance(valor, str):
        try:
            valor = json.loads(valor)
        except ValueError:
            return ""
    if isinstance(valor, Mapping):
        nome = valor.get("name")
        return nome if isinstance(nome, str) else ""
    return ""


def _prioridade_do_no(props: Mapping[str, Any]) -> int:
    for chave in ("priority.session", "priority.driver"):
        valor = str(props.get(chave, "")).strip()
        if valor.removeprefix("-").isdecimal():
            return int(valor)
    return 0


def _portas_fora(aparelhos: Mapping[int, Any], props: Mapping[str, Any]) -> bool:
    aparelho, dispositivo = (str(props.get(c, "")) for c in ("device.id", "card.profile.device"))
    if not aparelho.isdecimal() or not dispositivo.isdecimal():
        return False
    return any(
        isinstance(rota, Mapping) and str(rota.get("device")) == dispositivo
        and rota.get("available") == "no"
        for rota in aparelhos.get(int(aparelho)) or ()
    )


def _identidades(ident: int, props: Mapping[str, Any]) -> frozenset[str]:
    valores = (props.get("node.name"), props.get("object.serial"), ident)
    return frozenset(str(v) for v in valores if v not in (None, ""))


CHAVES_DO_ALVO: tuple[str, ...] = ("target.object", "node.target")

CHAVE_DE_SEGUIR_O_PADRAO = "target.node"

DONO_DO_PADRAO_ESCOLHIDO = "a saída padrão escolhida"


def _alvos(props: Mapping[str, Any], movido: Iterable[str] = ()) -> frozenset[str]:
    valores = [props.get(chave) for chave in CHAVES_DO_ALVO]
    return frozenset(str(v) for v in (*valores, *movido) if v not in (None, "", -1, "-1"))


def _alvo_do_metadado(valor: Any) -> str:
    if isinstance(valor, Mapping):
        valor = valor.get("name")
    return "" if valor in (None, "", -1) else str(valor)


def _dono_da_ligacao(
    o: tuple[int, Mapping[str, Any]],
    n: tuple[int, Mapping[str, Any]],
    modulos_pedidos: Mapping[str, str],
    movidos: Mapping[int, frozenset[str]],
    escolhido_vivo: str,
) -> str:
    (id_o, de), (id_n, ate) = o, n
    nome_de = str(de.get("node.name") or "")
    if e_no_do_hefesto(nome_de):
        return f"o Hefesto ({nome_de})"
    if ate.get("media.class") in CLASSES_DE_ESCUTA:
        return f"o Hefesto ({ate.get('node.name')})"
    alvos_de = _alvos(de, movidos.get(id_o, ()))
    seguiu = not alvos_de and bool(escolhido_vivo) and ate.get("node.name") == escolhido_vivo
    modulo = de.get("pulse.module.id")
    if modulo not in (None, ""):
        return modulos_pedidos.get(str(modulo), "") or (DONO_DO_PADRAO_ESCOLHIDO if seguiu else "")
    if alvos_de & _identidades(id_n, ate):
        return f"pedido por {de.get('application.name') or nome_de or id_o}"
    if _alvos(ate, movidos.get(id_n, ())) & _identidades(id_o, de):
        return f"pedido por {ate.get('node.name') or id_n}"
    return DONO_DO_PADRAO_ESCOLHIDO if seguiu else ""


def julgar_o_grafo(
    texto: str | None, modulos_pedidos: Mapping[str, str]
) -> VereditoDoGrafo | None:
    from hefesto_dualsense4unix.integrations.porta_do_som import lista_do_json

    objetos = lista_do_json(texto)
    if objetos is None:
        return None
    nos: dict[int, Mapping[str, Any]] = {}
    aparelhos: dict[int, Any] = {}
    pares: list[tuple[int, int]] = []
    padrao = escolhido = ""
    movidos: dict[int, frozenset[str]] = {}
    seguem: set[int] = set()
    presos: set[int] = set()
    for obj in objetos:
        tipo = obj.get("type")
        bruto = obj.get("info")
        info: Mapping[str, Any] = bruto if isinstance(bruto, Mapping) else {}
        if tipo == "PipeWire:Interface:Node" and isinstance(obj.get("id"), int):
            props = info.get("props")
            nos[obj["id"]] = props if isinstance(props, Mapping) else {}
        elif tipo == "PipeWire:Interface:Device" and isinstance(obj.get("id"), int):
            params = info.get("params")
            aparelhos[obj["id"]] = params.get("Route") if isinstance(params, Mapping) else ()
        elif tipo == "PipeWire:Interface:Link":
            saida, entrada = info.get("output-node-id"), info.get("input-node-id")
            par = (saida, entrada)
            if isinstance(saida, int) and isinstance(entrada, int) and par not in pares:
                pares.append((saida, entrada))
        elif tipo == "PipeWire:Interface:Metadata":
            props = obj.get("props")
            if not isinstance(props, Mapping) or props.get("metadata.name") != "default":
                continue
            for item in obj.get("metadata") or ():
                if not isinstance(item, Mapping):
                    continue
                sujeito = item.get("subject")
                if isinstance(sujeito, int) and sujeito and item.get("key") in CHAVES_DO_ALVO:
                    alvo = _alvo_do_metadado(item.get("value"))
                    movidos[sujeito] = movidos.get(sujeito, frozenset()) | {alvo} - {""}
                if isinstance(sujeito, int) and item.get("key") == "target.object":
                    presos.add(sujeito)
                elif isinstance(sujeito, int) and item.get("key") == CHAVE_DE_SEGUIR_O_PADRAO:
                    seguem |= {sujeito} if str(item.get("value")) == "-1" else set()
                if sujeito not in (0, None):
                    continue
                if item.get("key") == CHAVE_DO_PADRAO_EFETIVO:
                    padrao = _nome_do_metadado(item.get("value"))
                elif item.get("key") == CHAVE_DO_PADRAO_ESCOLHIDO:
                    escolhido = _nome_do_metadado(item.get("value"))
    ligacoes = []
    escolhido_vivo = padrao if padrao and padrao == escolhido else ""
    for id_o, id_n in pares:
        ate = nos.get(id_n, {})
        if not e_no_do_hefesto(str(ate.get("node.name") or "")):
            continue
        de = nos.get(id_o, {})
        ligacoes.append(LigacaoDoGrafo(
            de=str(de.get("node.name") or id_o),
            ate=str(ate.get("node.name")),
            dono=_dono_da_ligacao(
                (id_o, de), (id_n, ate), modulos_pedidos, movidos, escolhido_vivo),
        ))
    saidas = tuple(
        (str(p.get("node.name")), _prioridade_do_no(p))
        for p in nos.values()
        if p.get("media.class") in CLASSES_DE_SAIDA and p.get("node.name")
        and not _portas_fora(aparelhos, p)
    )
    so_por_escolha = {
        str(chave): nome for p in nos.values()
        if p.get("media.class") in CLASSES_DE_SAIDA
        and so_vira_padrao_por_escolha(nome := str(p.get("node.name") or ""))
        for chave in (nome, p.get("object.serial"))
    }
    soltos = tuple(
        (fluxo, so_por_escolha[alvo]) for fluxo in sorted(seguem - presos)
        if (alvo := str(nos.get(fluxo, {}).get("target.object"))) in so_por_escolha
    )
    return VereditoDoGrafo(tuple(ligacoes), padrao, escolhido, saidas, soltos)


def modulos_pedidos_no_servidor(modulos: Iterable[ModuloDeSom] | None) -> dict[str, str]:
    return {
        module_id: f"módulo {module_id} do servidor ({dono})"
        for module_id, modulo, argumentos in (modulos or ())
        if (dono := _nome_do_sink_do_som_no(modulo, argumentos))
    }


def historico_das_saidas(ler: Callable[[str], str | None] | None = None) -> list[str]:
    if ler is None:
        from hefesto_dualsense4unix.core.system_check import escolha_configurada_do_wireplumber

        ler = escolha_configurada_do_wireplumber
    historico: list[str] = []
    for indice in range(-1, TETO_DO_HISTORICO):
        chave = CHAVE_DO_PADRAO_ESCOLHIDO + ("" if indice < 0 else f".{indice}")
        try:
            valor = ler(chave)
        except Exception:
            return historico
        if not valor:
            break
        historico.append(valor.strip())
    return historico


def padrao_sem_o_hefesto(
    veredito: VereditoDoGrafo,
    historico: Sequence[str],
    de_controle: Iterable[str] = (),
) -> str:
    de_pe = {nome for nome, _p in veredito.saidas}
    fora = set(de_controle)
    for nome in historico:
        if nome in de_pe and not so_vira_padrao_por_escolha(nome) and nome not in fora:
            return nome
    candidatas = [
        (prioridade, nome) for nome, prioridade in veredito.saidas
        if not so_vira_padrao_por_escolha(nome) and nome not in fora
    ]
    return max(candidatas)[1] if candidatas else ""


def argv_do_padrao_efetivo(nome: str) -> list[str]:
    import json

    return [
        "pw-metadata", "-n", "default", "0", CHAVE_DO_PADRAO_EFETIVO,
        json.dumps({"name": nome}), "Spa:String:JSON",
    ]


def argv_de_prender_de_novo(fluxo: int) -> list[str]:
    return ["pw-metadata", "-n", "default", "-d", str(fluxo), CHAVE_DE_SEGUIR_O_PADRAO]


def tirar_o_hefesto_do_padrao(
    veredito: VereditoDoGrafo | None,
    historico: Sequence[str],
    de_controle: Iterable[str] = (),
    runner: Callable[[list[str]], str | None] | None = None,
) -> str:
    if veredito is None or not veredito.padrao_eleito_sozinho:
        return ""
    destino = padrao_sem_o_hefesto(veredito, historico, de_controle)
    if destino == veredito.padrao:
        return ""
    if not destino:
        logger.info("som_no_do_hefesto_no_padrao_sem_destino", no=veredito.padrao)
        return ""
    (runner or _rodar)(argv_do_padrao_efetivo(destino))
    logger.info(
        "som_no_do_hefesto_saiu_do_padrao",
        no=veredito.padrao, para=destino, escolhido=veredito.escolhido or None,
    )
    return destino


def modulos_pedidos_do_no(no: Any) -> dict[str, str]:
    nome = str(getattr(no, "nome", "") or "")
    pedidos = {str(i): f"a rota de {nome} (módulo {i})" for i in list(getattr(no, "_rotas", ()))}
    module_id = getattr(no, "module_id", None)
    if module_id is not None:
        pedidos[str(module_id)] = f"o nó {nome} (módulo {module_id})"
    return pedidos


__all__ = [
    "AMOSTRAS_POR_QUADRO",
    "ARRANJOS",
    "ARRANJO_035",
    "ARRANJO_COMMON_PRIMEIRO",
    "ARRANJO_DS5DONGLE",
    "ARRANJO_SENSHI",
    "ATRASO_DO_CABO_COM_RADIO_MS",
    "BITRATE_DO_ENCODER",
    "BUFFER_QUE_TOCOU",
    "BYTES_DE_PCM_POR_QUADRO",
    "BYTES_POR_QUADRO_OPUS",
    "CANAIS_DO_ALTO_FALANTE",
    "CANAIS_DO_ENCODER",
    "CAPTURA_PASSIVA",
    "CRC_BYTES",
    "DEGRAU_COMBINADO",
    "ENABLES_COM_MIC",
    "ENABLES_SEM_MIC",
    "ENVELOPE_BYTES",
    "FILA_CHEIA_DO_KERNEL",
    "FONTE_MIX",
    "FONTE_PADRAO",
    "FONTE_SFX",
    "GRAVADORES_DO_MONITOR",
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
    "ORCAMENTO_DO_STOP_S",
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
    "TETO_ANTES_DO_CODIFICADOR",
    "TETO_DE_CEDER_S",
    "TRANSPORTE_CABO",
    "TRANSPORTE_RADIO",
    "VOLTA_DA_SEQUENCIA",
    "VOLUME_QUE_O_USUARIO_OUVIU",
    "Arranjo",
    "BombaDeSomPeloRadio",
    "CodificadorOpus",
    "ContagemDaBomba",
    "Diagnostico",
    "LigacaoDoGrafo",
    "OrigemDoGravador",
    "OuvidoDaPlaca",
    "OuvidoDoNo",
    "OuvidoDosNos",
    "PonteDeSomPorRadio",
    "RelatorioCombinado",
    "RotaDoNo",
    "SinkVirtualPipeWire",
    "VereditoDoGrafo",
    "a_ponte_do_radio_pode_subir",
    "a_ponte_do_radio_sabe_montar",
    "argv_das_rotas",
    "argv_do_gravador",
    "argv_do_padrao_efetivo",
    "argv_para_ligar_o_mix",
    "argv_para_ligar_o_no",
    "common_de_audio",
    "conferir_o_alvo_do_gravador",
    "controle_de_audio_035",
    "descricao_do_alto_falante",
    "devolver_as_placas",
    "diagnosticar",
    "e_no_de_vibracao",
    "e_no_do_hefesto",
    "e_radio",
    "escritor_de_hidraw",
    "fim_do_orcamento_do_stop",
    "fonte_com_ritmo",
    "fonte_de_arquivo",
    "fonte_do_monitor_do_no",
    "fonte_limitada",
    "fonte_que_ouve",
    "fonte_sem_represa",
    "ha_gravador_de_monitor",
    "historico_das_saidas",
    "julgar_o_grafo",
    "modulos_pedidos_do_no",
    "modulos_pedidos_no_servidor",
    "monitor_da_saida_padrao",
    "montar_com_o_common_preservado",
    "montar_relatorio_combinado",
    "no_da_frente",
    "no_orcamento_do_stop",
    "nome_do_sink",
    "o_mix_fecha_laco",
    "o_servidor_e_o_pipewire",
    "orcamento_do_degrau",
    "origem_do_gravador",
    "origem_no_grafo",
    "padrao_sem_o_hefesto",
    "propriedades_do_sink",
    "rodar_pactl",
    "rota_do_no",
    "rotulo_do_gravador",
    "saida_muda_do_controle",
    "serial_do_no",
    "sink_do_controle",
    "so_hex",
    "so_vira_padrao_por_escolha",
    "sufixo_do_sink_do_som",
    "tag_tlv",
    "taxa_da_fonte",
    "tem_sinal_no_pcm",
    "tirar_o_hefesto_do_padrao",
    "versao_libopus",
]
