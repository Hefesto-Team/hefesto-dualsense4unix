"""Microfone do DualSense por BLUETOOTH: Opus tunelado em HID (BT-MIC-01).

Por Bluetooth o DualSense não tem fonte de áudio (não fala A2DP/HFP/HSP): o áudio vai dentro do
HID, como quadros Opus de 10 ms no input report 0x31 (bit 1 do byte 1 = áudio), e o mic liga e
desliga pelo output report 0x32 (tag 0x11). Este módulo é a ponte em espaço de usuário,
``hidraw`` -> source virtual do PipeWire: o áudio é o relógio (nada de busy-loop), a escrita de PCM
nunca bloqueia e, sem ``libopus``, ``pactl`` ou controle em BT, ``disponivel()`` é False e nada
sobe. O protocolo medido e a história: ``docs/research/o-porque-dos-modulos.md``, seção
«dualsense_bt_audio».
"""
from __future__ import annotations

import contextlib
import ctypes
import fcntl
import hashlib
import hmac
import os
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.core.ds_output_report import (
    AUDIO_OUTPUT_REPORT_ID,
    AUDIO_OUTPUT_REPORT_LEN,
    BT_CRC_SEED,
    BT_INPUT_CRC_SEED,
    bt_crc32,
)
from hefesto_dualsense4unix.core.numeros_da_sony import (
    HID_PHYS_DO_PAD,
    PID_DUALSENSE,
    PID_DUALSENSE_EDGE,
    VENDOR_SONY,
)
from hefesto_dualsense4unix.core.physical_report_reader import (
    INPUT_FLAG_AUDIO,
    INPUT_REPORT_BT,
    INPUT_REPORT_BT_SIZE,
)
from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.integrations.fontes_de_captura import (
    PREFIXO_SOURCE_PONTE_BT,
)
from hefesto_dualsense4unix.integrations.storm_doctor import gesto_de_instalar
from hefesto_dualsense4unix.integrations.usb_pai import RAIZ_HIDRAW
from hefesto_dualsense4unix.utils.espera import prontos_para_ler
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

INPUT_FLAG_HID = 0x01

MIC_OPUS_OFFSET = 3
MIC_OPUS_LEN = 71

MIC_TAXA_HZ = 48000
MIC_CANAIS = 1
MIC_AMOSTRAS_POR_QUADRO = 480
MIC_BYTES_POR_AMOSTRA = 2
MIC_BYTES_POR_QUADRO = MIC_AMOSTRAS_POR_QUADRO * MIC_CANAIS * MIC_BYTES_POR_AMOSTRA


BLOCO_SET_STATE = 0x10
BLOCO_AUDIO_CONTROL = 0x11
BLOCO_HAPTICS = 0x12
BLOCO_SPEAKER = 0x13

BLOCO_PRESENTE = 0x80
BLOCO_DUPLO = 0x40

AUDIO_CONTROL_MIC_ON = 0b011
AUDIO_CONTROL_MIC_OFF = 0b010

INPUT_OFFSET_AUDIO_STATUS = 55
STATUS_FONE_PLUGADO = 0x01
STATUS_MIC_EXTERNO = 0x02
STATUS_MIC_MUDO = 0x04


def montar_pedido_de_mic(ligar: bool, *, seq: int = 0) -> bytes:
    """Report 0x32 completo (142 B) que LIGA ou DESLIGA o microfone por BT."""
    pkt = bytearray(AUDIO_OUTPUT_REPORT_LEN)
    pkt[0] = AUDIO_OUTPUT_REPORT_ID
    pkt[1] = (int(seq) & 0x0F) << 4
    pkt[2] = BLOCO_AUDIO_CONTROL | BLOCO_PRESENTE
    pkt[3] = 1
    pkt[4] = AUDIO_CONTROL_MIC_ON if ligar else AUDIO_CONTROL_MIC_OFF
    crc = bt_crc32(pkt[: AUDIO_OUTPUT_REPORT_LEN - 4], seed=BT_CRC_SEED)
    pkt[AUDIO_OUTPUT_REPORT_LEN - 4 :] = crc.to_bytes(4, "little")
    return bytes(pkt)


def eh_report_de_audio(raw: bytes | bytearray) -> bool:
    """True se este report de input BT carrega áudio em vez de estado de input."""
    return (
        len(raw) == INPUT_REPORT_BT_SIZE
        and raw[0] == INPUT_REPORT_BT
        and bool(raw[1] & INPUT_FLAG_AUDIO)
    )


def frame_opus_do_report(
    raw: bytes | bytearray, *, validar_crc: bool = True
) -> bytes | None:
    """Extrai os 71 bytes de Opus de um report 0x31 de áudio; None se não for."""
    if not eh_report_de_audio(raw):
        return None
    if validar_crc:
        esperado = int.from_bytes(raw[74:78], "little")
        if bt_crc32(raw[:74], seed=BT_INPUT_CRC_SEED) != esperado:
            return None
    return bytes(raw[MIC_OPUS_OFFSET : MIC_OPUS_OFFSET + MIC_OPUS_LEN])


def status_de_audio(raw: bytes | bytearray) -> int | None:
    """Byte de estado do áudio de um report de INPUT normal (None se for áudio)."""
    if len(raw) != INPUT_REPORT_BT_SIZE or raw[0] != INPUT_REPORT_BT:
        return None
    if raw[1] & INPUT_FLAG_AUDIO or not raw[1] & INPUT_FLAG_HID:
        return None
    return int(raw[INPUT_OFFSET_AUDIO_STATUS])


_BUS_BLUETOOTH = 0x05
_VENDOR_SONY = VENDOR_SONY
_PRODUTOS_DUALSENSE = (PID_DUALSENSE, PID_DUALSENSE_EDGE)
_PHYS_VPAD = HID_PHYS_DO_PAD

_SYSFS_HIDRAW = RAIZ_HIDRAW


@dataclass(frozen=True)
class NoDualSenseBT:
    """Um DualSense falando por Bluetooth, do jeito que o sysfs o descreve."""

    caminho: str
    uniq: str
    produto: int

    @property
    def nome_curto(self) -> str:
        """A marca do aparelho — o que vai no nome da source do PipeWire, sem o endereço."""
        marca = marca_do_aparelho(self.uniq)
        if marca:
            return marca
        return self.caminho.rsplit("/", 1)[-1] or "desconhecido"


def _uevent(diretorio: Path) -> dict[str, str]:
    try:
        texto = (diretorio / "device" / "uevent").read_text(encoding="utf-8")
    except OSError:
        return {}
    out: dict[str, str] = {}
    for linha in texto.splitlines():
        chave, _, valor = linha.partition("=")
        if chave:
            out[chave.strip()] = valor.strip()
    return out


def nos_dualsense_bluetooth(raiz: str | None = None) -> list[NoDualSenseBT]:
    """Todos os DualSense conectados por BT, na ordem do sysfs.

    Sem BT nenhum devolve lista vazia — é o caminho normal de quem só usa cabo,
    não um erro.

    A RAIZ SE RESOLVE NA CHAMADA, NUNCA NO `def` — cura de 10/09/2026. Esta
    assinatura era ``raiz: str = _SYSFS_HIDRAW``, e um default de função é
    avaliado no IMPORT: quem apontasse `_SYSFS_HIDRAW` para outro lugar depois
    disso — a fixture `_nenhum_hidraw_vivo_na_varredura_de_som` do
    `tests/conftest.py`, por exemplo — não alcançava esta função, que continuava
    lendo `/sys/class/hidraw` de verdade. É a *régua que mede o mundo de
    ontem*, e nesta casa essa régua já tem nome e reincidência.
    """
    raiz = raiz or _SYSFS_HIDRAW
    achados: list[NoDualSenseBT] = []
    try:
        entradas = sorted(Path(raiz).iterdir())
    except OSError:
        return achados
    for entrada in entradas:
        info = _uevent(entrada)
        hid_id = info.get("HID_ID", "")
        partes = hid_id.split(":")
        if len(partes) != 3:
            continue
        try:
            bus, vendor, product = (int(p, 16) for p in partes)
        except ValueError:
            continue
        if bus != _BUS_BLUETOOTH or vendor != _VENDOR_SONY:
            continue
        if product not in _PRODUTOS_DUALSENSE:
            continue
        if info.get("HID_PHYS", "") == _PHYS_VPAD:
            continue
        achados.append(
            NoDualSenseBT(
                caminho=f"/dev/{entrada.name}",
                uniq=info.get("HID_UNIQ", ""),
                produto=product,
            )
        )
    return achados


_SONAMES_OPUS = ("libopus.so.0", "libopus.so")

OPUS_OK = 0


class DecodadorOpus:
    """Decodificador Opus mono 48 kHz — quadro de 71 B → 480 amostras s16le."""

    def __init__(self, *, taxa_hz: int = MIC_TAXA_HZ, canais: int = MIC_CANAIS) -> None:
        self._lib = _carregar_libopus()
        erro = ctypes.c_int(0)
        ponteiro = self._lib.opus_decoder_create(taxa_hz, canais, ctypes.byref(erro))
        if not ponteiro or erro.value != OPUS_OK:
            raise OpusIndisponivelError(f"opus_decoder_create falhou: {erro.value}")
        self._dec: int | None = ponteiro
        self._canais = canais
        self._pcm = (ctypes.c_int16 * (MIC_AMOSTRAS_POR_QUADRO * canais))()

    def decodificar(self, quadro: bytes) -> bytes | None:
        """Quadro Opus → PCM s16le. None quando a libopus recusa o quadro."""
        if self._dec is None:
            return None
        n = self._lib.opus_decode(
            self._dec,
            quadro,
            len(quadro),
            self._pcm,
            MIC_AMOSTRAS_POR_QUADRO,
            0,
        )
        if n <= 0:
            return None
        return bytes(memoryview(self._pcm).cast("B")[: n * self._canais * 2])

    def close(self) -> None:
        """Libera o decodificador. Idempotente."""
        if self._dec is not None:
            with contextlib.suppress(Exception):
                self._lib.opus_decoder_destroy(self._dec)
            self._dec = None

    def __enter__(self) -> DecodadorOpus:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


class OpusIndisponivelError(RuntimeError):
    """A libopus não está instalada (ou recusou criar o decodificador)."""


_LIB_OPUS: ctypes.CDLL | None = None
_LOCK_OPUS = threading.Lock()


def _carregar_libopus() -> ctypes.CDLL:
    """Carrega e prototipa a libopus uma vez por processo (sob lock)."""
    global _LIB_OPUS
    if _LIB_OPUS is not None:
        return _LIB_OPUS
    with _LOCK_OPUS:
        if _LIB_OPUS is not None:
            return _LIB_OPUS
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
        lib.opus_decoder_create.restype = ctypes.c_void_p
        lib.opus_decoder_create.argtypes = [
            ctypes.c_int32,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_int),
        ]
        lib.opus_decoder_destroy.restype = None
        lib.opus_decoder_destroy.argtypes = [ctypes.c_void_p]
        lib.opus_decode.restype = ctypes.c_int
        lib.opus_decode.argtypes = [
            ctypes.c_void_p,
            ctypes.c_char_p,
            ctypes.c_int32,
            ctypes.POINTER(ctypes.c_int16),
            ctypes.c_int,
            ctypes.c_int,
        ]
        lib.opus_get_version_string.restype = ctypes.c_char_p
        lib.opus_get_version_string.argtypes = []
        _LIB_OPUS = lib
        return lib


def versao_libopus() -> str | None:
    """Versão da libopus, ou None se não estiver no sistema (p/ o doctor)."""
    try:
        bruto = _carregar_libopus().opus_get_version_string()
        return str(bytes(bruto).decode("utf-8", "replace"))
    except Exception:
        return None


_MODULO_PIPE_SOURCE = "module-pipe-source"

PRIORIDADE_SESSAO_DA_PONTE = 1500

_FIFO_BYTES = 8192

_TIMEOUT_PACTL_S = 5.0

ESTADO_COM_OUVINTE = "RUNNING"

_COLUNA_DO_ESTADO = 4

_COLUNA_DOS_ARGS = 2

_F_SETPIPE_SZ = getattr(fcntl, "F_SETPIPE_SZ", 1031)


PREFIXO_DA_MARCA_DO_APARELHO = "APARELHO"
LETRAS_DA_MARCA_DO_APARELHO = "GHJKMNPQRSTUVWXYZ"
TAMANHO_DA_MARCA_DO_APARELHO = 6
_HEX_MINIMOS_DA_MARCA = 6


ID_DO_APLICATIVO_DA_MARCA = hashlib.sha256(
    b"hefesto-dualsense4unix:marca-do-aparelho"
).digest()[:16]

_ARQUIVOS_DO_MACHINE_ID = ("/etc/machine-id", "/var/lib/dbus/machine-id")

_NOME_DA_CHAVE_GUARDADA = "chave-da-marca-do-aparelho"

_CHAVE_DA_MARCA: bytes | None = None
_TRAVA_DA_CHAVE = threading.Lock()


def _machine_id(arquivos: tuple[str, ...] = _ARQUIVOS_DO_MACHINE_ID) -> bytes | None:
    """Os 16 bytes do machine-id desta máquina, ou None quando ele não se lê."""
    for caminho in arquivos:
        try:
            texto = Path(caminho).read_text(encoding="ascii").strip().lower()
        except (OSError, UnicodeDecodeError):
            texto = ""
        if len(texto) == 32 and all(ch in "0123456789abcdef" for ch in texto):
            return bytes.fromhex(texto)
    return None


def _a_chave_do_arquivo(arquivo: Path) -> bytes | None:
    """Os 32 bytes da chave guardada, ou None se o arquivo falta ou não se lê inteiro."""
    with contextlib.suppress(OSError, ValueError):
        guardada = bytes.fromhex(arquivo.read_text(encoding="ascii").strip())
        if len(guardada) == 32:
            return guardada
    return None


def _criar_a_chave_sem_vencedor(arquivo: Path, chave: bytes) -> None:
    """Põe a chave no nome só se o nome está livre: o primeiro processo vence.

    O temporário nasce 0600 na mesma pasta, é escrito inteiro e vai a disco; o `os.link` o dá
    ao nome ou levanta `FileExistsError`, e o arquivo nunca aparece pela metade.
    """
    fd, temporario = tempfile.mkstemp(prefix=f".{arquivo.name}.", suffix=".tmp", dir=arquivo.parent)
    try:
        try:
            resto = memoryview((chave.hex() + "\n").encode("ascii"))
            while resto:
                resto = resto[os.write(fd, resto):]
            os.fsync(fd)
        finally:
            os.close(fd)
        os.link(temporario, arquivo)
    finally:
        Path(temporario).unlink(missing_ok=True)


def _chave_guardada() -> bytes:
    """A chave aleatória do estado do produto, para a máquina sem machine-id legível.

    O primeiro processo a criar o arquivo vence e os outros leem a chave dele. O arquivo
    ilegível vai para o lado por `os.rename` e a criação roda de novo, em duas voltas no
    máximo; sem disco, a chave fica só na memória do processo.
    """
    import secrets

    from hefesto_dualsense4unix.utils.xdg_paths import state_dir

    arquivo = state_dir(ensure=True) / _NOME_DA_CHAVE_GUARDADA
    chave = b""
    for _volta in range(2):
        guardada = _a_chave_do_arquivo(arquivo)
        if guardada is not None:
            return guardada
        chave = secrets.token_bytes(32)
        try:
            _criar_a_chave_sem_vencedor(arquivo, chave)
            return chave
        except FileExistsError:
            vencedora = _a_chave_do_arquivo(arquivo)
            if vencedora is not None:
                return vencedora
            lado = arquivo.with_name(f"{arquivo.name}.ilegivel.{os.getpid()}")
            with contextlib.suppress(OSError):
                os.rename(arquivo, lado)
                achada = _a_chave_do_arquivo(lado)
                if achada is not None:
                    with contextlib.suppress(OSError):
                        os.link(lado, arquivo)
                    return achada
        except OSError:
            return chave
    return chave or secrets.token_bytes(32)


def chave_da_marca() -> bytes:
    """A chave desta máquina para a marca do aparelho. Lida uma vez por processo.

    OS-NOS-DE-SOM-SEM-O-ENDERECO-NO-NOME-01 (02/10/2026): sem chave, a marca
    era um SHA-256 dos 12 dígitos, e quem tinha a marca e a lista dos prefixos
    da Sony tinha o endereço em 27 s (medido). Com a chave por aplicativo do
    machine-id, a mesma máquina dá a mesma marca em toda volta, todo transporte
    e todo reinstalar, e a marca não volta ao endereço fora da máquina.
    """
    global _CHAVE_DA_MARCA
    with _TRAVA_DA_CHAVE:
        if _CHAVE_DA_MARCA is None:
            maquina = _machine_id()
            if maquina is not None:
                _CHAVE_DA_MARCA = hmac.new(
                    maquina, ID_DO_APLICATIVO_DA_MARCA, hashlib.sha256
                ).digest()
            else:
                _CHAVE_DA_MARCA = _chave_guardada()
        return _CHAVE_DA_MARCA


def marca_do_aparelho(uniq: str | None, *, chave: bytes | None = None) -> str:
    """``APARELHO`` e seis letras: o resumo estável da chave de UM controle. "" = sem identidade.

    O resumo é um HMAC-SHA-256 dos dígitos do endereço com a chave da máquina
    (:func:`chave_da_marca`): igual no cabo e no rádio, e diferente em outra
    máquina. A forma (nenhuma letra hexadecimal depois do prefixo) é a mesma de
    antes, e as réguas de forma da casa não a leem como endereço.
    """
    digitos = "".join(ch for ch in str(uniq or "").lower() if ch in "0123456789abcdef")
    if len(digitos) < _HEX_MINIMOS_DA_MARCA:
        return ""
    segredo = chave_da_marca() if chave is None else chave
    resumo = hmac.new(
        segredo, f"hefesto-aparelho:{digitos}".encode("ascii"), hashlib.sha256
    ).digest()
    n = int.from_bytes(resumo[:8], "big")
    letras = []
    for _ in range(TAMANHO_DA_MARCA_DO_APARELHO):
        n, resto = divmod(n, len(LETRAS_DA_MARCA_DO_APARELHO))
        letras.append(LETRAS_DA_MARCA_DO_APARELHO[resto])
    return PREFIXO_DA_MARCA_DO_APARELHO + "".join(letras)


def campo_do_controle(uniq: str | None) -> tuple[str, ...]:
    """``hefesto.controle=<marca>``, a propriedade que diz de qual APARELHO o nó é."""
    from hefesto_dualsense4unix.integrations.quem_ouve_o_microfone import (
        PREFIXO_PROPRIEDADE_HEFESTO,
    )

    marca = marca_do_aparelho(uniq)
    return (f"{PREFIXO_PROPRIEDADE_HEFESTO}controle={marca}",) if marca else ()


def propriedades_da_source(descricao: str, controle: str | None = None) -> str:
    """O argumento `source_properties=` do `load-module` — ENTRE ASPAS DUPLAS.

    **AS ASPAS SÃO A CURA, e sem as aspas a ponte perdia DOIS fatos em silêncio.**
    O parser do `pipewire-pulse` corta o valor no primeiro ESPAÇO quando ele não
    vem entre aspas duplas — e este argumento tem três propriedades separadas
    por espaço, então só a primeira chegava, pela metade.

    MEDIDO no ensaio em 06/09/2026 (PipeWire 1.6.8), carregando os dois
    nós lado a lado e LENDO O NÓ com `pactl list sources`::

        A) como a ponte montava até hoje (sem aspas):
             description      = Microfone            ← era "Microfone DualSense BT (…)"
             priority.session = 2000                 ← o padrão do pipewire-pulse
        B) o MESMO, entre aspas duplas:
             description      = Microfone DualSense BT (aa:bb:cc:00:00:01)
             priority.session = 1500                 ← o nosso

    O 2000 do caso A não é um número nosso: é o que o servidor dá a quem não
    pede nada. Ou seja, :data:`PRIORIDADE_SESSAO_DA_PONTE` — com a medição de
    03/09 por trás e um portão de dois sítios guardando o número — **nunca
    chegou ao nó**, e o canal do rádio nascia ACIMA da captura real da placa
    (2009 é o teto medido, 2000 encosta nele) em vez de na faixa que a
    MONITOR-QUE-VENCE-01 fixou, acima do monitor mais alto medido (1109). A
    constante estava certa desde 03/09; o que não viajava era o valor.

    **E A RÉGUA QUE VIGIAVA ISSO DAVA VERDE**, porque a régua lia o ARGV e não o nó:
    ``test_o_canal_do_radio_nao_perde_para_um_monitor.py::test_a_prioridade_
    viaja_de_verdade_no_load_module`` afirma ``"priority.session=1500" in
    props[0]`` — e a string ESTÁ no argv, dentro do pedaço que o servidor
    descarta. É a forma de instrumento falso que esta casa já nomeou: *a régua
    respondia sobre outra coisa que não o produto*.
    """
    return (
        'source_properties="'
        + " ".join(
            (
                f"device.description='{descricao}'",
                f"priority.session={PRIORIDADE_SESSAO_DA_PONTE}",
                "device.icon_name=audio-input-microphone",
                *campo_do_controle(controle),
            )
        )
        + '"'
    )


class SourceVirtualPipeWire:
    """Uma source de captura publicada no PipeWire, alimentada por um fifo."""

    def __init__(
        self,
        *,
        nome: str,
        descricao: str,
        taxa_hz: int = MIC_TAXA_HZ,
        canais: int = MIC_CANAIS,
        runner: Callable[[list[str]], str | None] | None = None,
        controle: str | None = None,
    ) -> None:
        self.nome = nome
        self.descricao = descricao
        self.controle = controle
        self.taxa_hz = taxa_hz
        self.canais = canais
        self.runner = _com_recuo(runner or _rodar)
        self.descartes = 0
        self._module_id: str | None = None
        self._fifo: str | None = None
        self._fd: int | None = None


    def _modulos_do_servidor_com_este_nome(self) -> list[str]:
        """Os `module-pipe-source` que o SERVIDOR já tem com este `source_name`."""
        return self._modulos_na_lista(self.runner(["pactl", "list", "modules", "short"]))

    def _modulos_na_lista(self, saida: str | None) -> list[str]:
        achados: list[str] = []
        alvo = f"source_name={self.nome}"
        for linha in (saida or "").splitlines():
            campos = linha.split("\t")
            if len(campos) < _COLUNA_DOS_ARGS + 1:
                continue
            if campos[1].strip() != _MODULO_PIPE_SOURCE:
                continue
            if alvo in campos[_COLUNA_DOS_ARGS].split():
                achados.append(campos[0].strip())
        return achados

    def iniciar(self) -> bool:
        """Carrega o módulo e abre o fifo. False = não deu (e nada ficou de pé).

        Ordem obrigatória: o módulo PRIMEIRO. É ele quem cria o fifo e mantém a
        ponta de leitura aberta; abrir a ponta de escrita antes daria ENXIO.

        E ANTES DE TUDO, O ÓRFÃO SAI (MIC-RADIO-ORFAO-01, 07/09/2026)
        -------------------------------------------------------------
        `canal_do_microfone._DE_PE` já impedia pedir duas vezes o mesmo canal —
        mas ele é um dicionário DE PROCESSO, e por isso é cego para o módulo que
        ficou no SERVIDOR quando o processo anterior morreu (ou quando quem
        subiu foi outro: o daemon e o `mic bt` do CLI publicam o mesmo nome).

        **Medido no ensaio em 07/09/2026, com um DualSense no rádio**, e o
        modo de falha é o pior que existe — silêncio sem uma linha de log::

            módulo órfão de pé  →  escritas ok: 8 · descartes: 1342 · 100,00% de zeros
            servidor limpo      →  escritas ok: 988 · descartes: 0 · -34,8 dBFS

        A mecânica das duas metades é uma só. `iniciar()` apaga o fifo e carrega
        um SEGUNDO `module-pipe-source` com o mesmo `source_name`: o novo módulo
        cria outro inode no mesmo caminho e lê dele, mas quem continua **dono do
        nome** no grafo é o órfão, preso ao inode antigo que ninguém mais
        enche. Então quem grava por nome (`parec --device=…`, a eleição, o
        jogo) chupa o nó morto — zeros perfeitos — enquanto a ponte enche o
        inode novo até os 8 KB do pipe (**8 quadros**) e descarta todo o resto.

        Por isso a autoridade aqui é o SERVIDOR, não a tabela: perguntar a ele
        quem já tem este `source_name` e **derrubar** o que achar. Órfão é nosso
        por definição — o prefixo do nome é desta casa —, e um nó publicado que
        não pode carregar um byte é pior que nó nenhum.
        """
        if self._module_id is not None:
            return True
        orfaos = _orfaos_se_o_pactl_responde(self)
        if orfaos is None:
            return False
        for orfao in orfaos:
            self.runner(["pactl", "unload-module", orfao])
            logger.warning(
                "bt_mic_source_orfa_removida", source=self.nome, module_id=orfao
            )
        self._fifo = self._caminho_do_fifo()
        if self._fifo is None:
            return False
        with contextlib.suppress(OSError):
            os.unlink(self._fifo)
        saida = self.runner(
            [
                "pactl",
                "load-module",
                _MODULO_PIPE_SOURCE,
                f"source_name={self.nome}",
                f"file={self._fifo}",
                "format=s16le",
                f"rate={self.taxa_hz}",
                f"channels={self.canais}",
                propriedades_da_source(self.descricao, self.controle),
            ]
        )
        linhas = [ln.strip() for ln in (saida or "").splitlines() if ln.strip()]
        if not linhas or not linhas[-1].isdigit():
            logger.warning("bt_mic_load_module_falhou", saida=(saida or "")[:200])
            self._fifo = None
            return False
        self._module_id = linhas[-1]
        if not self._abrir_fifo():
            self.parar()
            return False
        logger.info(
            "bt_mic_source_publicada", source=self.nome, module_id=self._module_id
        )
        return True

    def no_ar(self) -> bool | None:
        """O módulo desta source está no SERVIDOR agora, PERGUNTADO a ele.

        ``False``: o servidor respondeu e não tem o módulo (reiniciou, ou o módulo caiu), ou a
        source nunca subiu. ``None``: o servidor não respondeu: não se sabe, e nada se refaz.
        """
        if self._module_id is None:
            return False
        if pactl_mudo():
            return None
        saida = self.runner(["pactl", "list", "modules", "short"])
        if saida is None:
            return None
        return bool(self._modulos_na_lista(saida))

    def fonte_no_ar(self, nome: str) -> bool | None:
        """O servidor lista a source ``nome`` agora. ``None``: ele não respondeu."""
        if pactl_mudo():
            return None
        saida = self.runner(["pactl", "list", "sources", "short"])
        if saida is None:
            return None
        campos = (linha.split("\t") for linha in saida.splitlines())
        return any(len(c) > 1 and c[1].strip() == nome for c in campos)

    def renascer(self) -> bool:
        """O servidor perdeu o módulo: sobe de novo pelo mesmo objeto, e quem o guarda segue."""
        if self._fd is not None:
            with contextlib.suppress(OSError):
                os.close(self._fd)
            self._fd = None
        self._module_id = None
        return self.iniciar()

    def parar(self) -> None:
        """Descarrega o módulo e fecha o fifo. Idempotente."""
        if self._fd is not None:
            with contextlib.suppress(OSError):
                os.close(self._fd)
            self._fd = None
        if self._module_id is not None:
            self._module_id = _descarregar_ou_deixar(self.runner, self.nome, self._module_id)
        if self._fifo is not None:
            with contextlib.suppress(OSError):
                os.unlink(self._fifo)
            self._fifo = None


    def estado(self) -> str | None:
        """`RUNNING` / `IDLE` / `SUSPENDED` do nó, PERGUNTADO ao servidor."""
        if self._module_id is None or pactl_mudo():
            return None
        saida = self.runner(["pactl", "list", "sources", "short"])
        for linha in (saida or "").splitlines():
            campos = linha.split("\t")
            if len(campos) > _COLUNA_DO_ESTADO and campos[1].strip() == self.nome:
                return campos[_COLUNA_DO_ESTADO].strip()
        return None


    def escrever(self, pcm: bytes) -> bool:
        """Empurra PCM para o fifo SEM bloquear. False = quadro descartado."""
        if self._fd is None and not self._abrir_fifo():
            return False
        fd = self._fd
        if fd is None:
            return False
        try:
            os.write(fd, pcm)
        except BlockingIOError:
            self.descartes += 1
            return False
        except (BrokenPipeError, OSError):
            with contextlib.suppress(OSError):
                os.close(fd)
            self._fd = None
            return False
        return True


    def _caminho_do_fifo(self) -> str | None:
        from hefesto_dualsense4unix.utils.xdg_paths import runtime_dir

        try:
            return str(runtime_dir(ensure=True) / f"hefesto-{self.nome}.fifo")
        except OSError as exc:
            logger.warning("bt_mic_fifo_sem_pasta", err=str(exc))
            return None

    def _abrir_fifo(self) -> bool:
        if self._fifo is None:
            return False
        try:
            fd = os.open(self._fifo, os.O_WRONLY | os.O_NONBLOCK)
        except OSError as exc:
            logger.debug("bt_mic_fifo_sem_leitor", fifo=self._fifo, err=str(exc))
            return False
        with contextlib.suppress(OSError):
            fcntl.fcntl(fd, _F_SETPIPE_SZ, _FIFO_BYTES)
        self._fd = fd
        return True


def _rodar(argv: list[str]) -> str | None:
    """Roda um comando curto e devolve o stdout (None em qualquer falha)."""
    if (resposta := _pelo_retrato(argv)) is not None or shutil.which(argv[0]) is None:
        return resposta if isinstance(resposta, str) else None
    try:
        proc = subprocess.run(
            argv,
            timeout=_TIMEOUT_PACTL_S,
            check=False,
            capture_output=True,
            text=True,
            env={**os.environ, "LC_ALL": "C", "LANG": "C"},
        )
    except Exception as exc:
        _anotar_o_prazo(exc)
        logger.debug("bt_mic_comando_falhou", argv=argv[0], err=str(exc))
        return None
    finally:
        _escreveu_no_retrato(argv)
    if proc.returncode != 0:
        logger.debug("bt_mic_comando_rc", argv=argv[0], rc=proc.returncode, err=proc.stderr[:200])
        return None
    return proc.stdout


_SELECT_TIMEOUT_S = 0.25

_REARME_S = 2.0

_REARME_MIN_INTERVALO_S = 2.0

_READ_LEN = 128

_OLHAR_NA_SOURCE_S = 1.0


@dataclass(frozen=True)
class EstatisticaMic:
    """Contadores da ponte — o que o `mic bt` e os testes olham."""

    quadros_audio: int = 0
    quadros_input: int = 0
    quadros_invalidos: int = 0
    quadros_descartados: int = 0
    input_mudos: int = 0
    rearmes: int = 0
    mudo: bool | None = None
    fone_plugado: bool | None = None
    source: str = ""

    @property
    def mudo_pct(self) -> float:
        """% dos reports de input em que o firmware declarou o mic MUDO."""
        if self.quadros_input <= 0:
            return 0.0
        return 100.0 * self.input_mudos / self.quadros_input


class PonteMicBluetooth:
    """Liga o mic de UM DualSense por BT e publica o áudio dele no PipeWire.

    Uso::

        ponte = PonteMicBluetooth(no)
        if ponte.iniciar():          # False = faltou libopus/pactl/hidraw
            ...                      # o áudio flui numa thread própria
            ponte.parar()            # devolve o controle ao estado anterior

    A thread fica bloqueada no `select` do hidraw: nenhum quadro é processado
    sem que o rádio o entregue, e o custo em repouso é zero. `parar()` é
    idempotente e SEMPRE manda o 0x32 de desligar — deixar o microfone de
    alguém ligado depois de fechar o programa não é opção.
    """

    def __init__(
        self,
        no: NoDualSenseBT,
        *,
        opener: Callable[[str], int] | None = None,
        decodificador: Any = None,
        source: Any = None,
        nome_source: str | None = None,
    ) -> None:
        self.no = no
        self._opener = opener or abrir_hidraw_rw
        self._decodificador_injetado = decodificador
        self._nome_source = (
            nome_source or f"{PREFIXO_SOURCE_PONTE_BT}{no.nome_curto}"
        )
        self._source = source
        self._fd: int | None = None
        self._dec: Any = None
        self._thread: threading.Thread | None = None
        self._parar_evt = threading.Event()
        self._lock = threading.Lock()
        self._seq = 0
        self._ultimo_audio = 0.0
        self._ultimo_rearme = 0.0
        self._canal_e_nosso = False
        self._mic_pedido: bool | None = None
        self._pedido_do_usuario: bool | None = None
        self._ultimo_olhar_na_source = 0.0
        self._stats = EstatisticaMic(source=self._nome_source)


    @property
    def nome_source(self) -> str:
        return self._nome_source

    @property
    def mic_no_ar(self) -> bool:
        """O microfone deste controle está PEDIDO agora — 10/09/2026."""
        return self._mic_pedido is True

    def terminou_sozinha(self) -> bool:
        """A thread do áudio morreu sem que ninguém pedisse (EIO, select falho, leitura vazia)."""
        thread = self._thread
        return thread is not None and not thread.is_alive() and not self._parar_evt.is_set()

    def estatistica(self) -> EstatisticaMic:
        """Snapshot dos contadores (barato: só lê um dataclass sob lock)."""
        with self._lock:
            stats = self._stats
        source = self._source
        if source is None:
            return stats
        return EstatisticaMic(
            quadros_audio=stats.quadros_audio,
            quadros_input=stats.quadros_input,
            quadros_invalidos=stats.quadros_invalidos,
            quadros_descartados=int(getattr(source, "descartes", 0)),
            input_mudos=stats.input_mudos,
            rearmes=stats.rearmes,
            mudo=stats.mudo,
            fone_plugado=stats.fone_plugado,
            source=stats.source,
        )

    def dizer_o_pedido_do_usuario(self, ligado: bool | None) -> None:
        """A palavra de produto sobre este microfone. `None` devolve a decisão ao ouvinte."""
        self._pedido_do_usuario = ligado

    def iniciar(self) -> bool:
        """Sobe tudo: decodificador, source, fd do hidraw, thread e o 0x32."""
        if self._thread is not None and self._thread.is_alive():
            return True
        try:
            self._dec = self._decodificador_injetado or DecodadorOpus()
        except OpusIndisponivelError as exc:
            logger.info("bt_mic_sem_libopus", err=str(exc))
            return False
        try:
            self._fd = self._opener(self.no.caminho)
        except OSError as exc:
            logger.info("bt_mic_hidraw_sem_acesso", no=self.no.caminho, err=str(exc))
            self._encerrar_decodificador()
            return False
        descricao = descricao_do_microfone(self.no.uniq)
        if self._source is None:
            self._source = self._abrir_o_canal_por_controle(descricao)
        reserva = self._source is None
        if reserva:
            self._source = SourceVirtualPipeWire(
                nome=self._nome_source,
                descricao=descricao,
                controle=self.no.uniq,
            )
        if not self._source.iniciar():
            self._fechar_fd()
            self._encerrar_decodificador()
            return False
        if reserva:
            from hefesto_dualsense4unix.integrations.eleicao_de_microfone import (
                passar_a_escolha_gravada_ao_nome_novo,
            )

            with contextlib.suppress(Exception):
                passar_a_escolha_gravada_ao_nome_novo(
                    self.no.uniq, self._nome_source, prefixo=PREFIXO_SOURCE_PONTE_BT
                )

        self._parar_evt.clear()
        self._ultimo_audio = time.monotonic()
        self._talvez_seguir_a_source()
        self._thread = threading.Thread(
            target=self._loop,
            name=f"hefesto-btmic-{self.no.nome_curto}",
            daemon=True,
        )
        self._thread.start()
        return True

    def parar(self) -> None:
        """Desliga o mic no controle, encerra a thread e remove a source."""
        self._parar_evt.set()
        thread = self._thread
        self._thread = None
        if thread is not None:
            thread.join(timeout=2.0)
        self._escrever_pedido(ligar=False)
        self._mic_pedido = False
        self._pedido_do_usuario = None
        self._fechar_fd()
        if self._source is not None:
            self._fechar_a_source()
        self._encerrar_decodificador()

    def _fechar_a_source(self) -> None:
        """Derruba o nó — pelo DONO dele, quando o dono é o canal por controle."""
        source = self._source
        if source is None:
            return
        if self._canal_e_nosso:
            try:
                from hefesto_dualsense4unix.integrations import canal_do_microfone

                canal_do_microfone.fechar(self.no.uniq)
            except Exception:
                logger.warning("bt_mic_canal_nao_fechou", no=self.no.caminho)
                source.parar()
            self._canal_e_nosso = False
            return
        source.parar()

    def _abrir_o_canal_por_controle(self, descricao: str) -> Any:
        """O nó `hefesto_mic_<marca>` DESTE controle — `None` quando não dá."""
        try:
            from hefesto_dualsense4unix.integrations import canal_do_microfone
        except Exception:  # pragma: no cover
            logger.warning("bt_mic_canal_indisponivel", exc_info=True)
            return None
        if not canal_do_microfone.nome_do_canal(self.no.uniq):
            logger.info("bt_mic_sem_identidade_usa_nome_do_transporte", no=self.no.caminho)
            return None
        ja_estava = self.no.uniq in canal_do_microfone.de_pe()
        canal = canal_do_microfone.abrir(self.no.uniq, descricao)
        if canal is None:
            logger.warning("bt_mic_canal_nao_subiu", no=self.no.caminho)
            return None
        self._canal_e_nosso = not ja_estava
        self._nome_source = canal.nome
        self._stats = EstatisticaMic(source=canal.nome)
        return canal

    def __enter__(self) -> PonteMicBluetooth:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.parar()


    def _loop(self) -> None:
        """O áudio é o relógio: bloqueia no `select`, nunca gira em falso."""
        while not self._parar_evt.is_set():
            fd = self._fd
            if fd is None:
                return
            self._talvez_seguir_a_source()
            try:
                prontos = prontos_para_ler([fd], _SELECT_TIMEOUT_S)
            except OSError as exc:
                logger.info("bt_mic_select_falhou", err=str(exc))
                return
            if not prontos:
                self._talvez_rearmar()
                continue
            try:
                raw = os.read(fd, _READ_LEN)
            except BlockingIOError:
                continue
            except OSError as exc:
                logger.info("bt_mic_hidraw_perdido", no=self.no.caminho, err=str(exc))
                return
            if not raw:
                return
            self._processar(raw)

    def _processar(self, raw: bytes) -> None:
        if raw[0] != INPUT_REPORT_BT:
            return
        if raw[1] & INPUT_FLAG_AUDIO:
            quadro = frame_opus_do_report(raw)
            if quadro is None:
                self._bump(quadros_invalidos=1)
                return
            self._ultimo_audio = time.monotonic()
            dec = self._dec
            if dec is None:
                return
            pcm = dec.decodificar(quadro)
            if pcm is None:
                self._bump(quadros_invalidos=1)
                return
            self._bump(quadros_audio=1)
            if self._source is not None:
                self._source.escrever(pcm)
            return
        status = status_de_audio(raw)
        if status is None:
            return
        mudo = bool(status & STATUS_MIC_MUDO)
        self._bump(
            quadros_input=1,
            input_mudos=1 if mudo else 0,
            mudo=mudo,
            fone_plugado=bool(status & STATUS_FONE_PLUGADO),
        )

    def _talvez_seguir_a_source(self, agora: float | None = None) -> bool | None:
        """O 0x32 segue O OUVINTE **OU** A PALAVRA DE PRODUTO — o que ficou pedido."""
        source = self._source
        if source is None:
            return self._mic_pedido
        pedido_do_usuario = self._pedido_do_usuario
        if pedido_do_usuario is not None:
            self._pedir_mic(pedido_do_usuario)
            return self._mic_pedido
        relogio = time.monotonic() if agora is None else agora
        if (
            self._mic_pedido is not None
            and relogio - self._ultimo_olhar_na_source < _OLHAR_NA_SOURCE_S
        ):
            return self._mic_pedido
        self._ultimo_olhar_na_source = relogio
        ler = getattr(source, "estado", None)
        if not callable(ler):
            if self._mic_pedido is None:
                self._pedir_mic(True)
            return self._mic_pedido
        try:
            estado = ler()
        except Exception:
            logger.debug("bt_mic_estado_ilegivel", exc_info=True)
            return self._mic_pedido
        if estado is None:
            if self._mic_pedido is None:
                self._pedir_mic(True)
            return self._mic_pedido
        self._pedir_mic(estado.strip().upper() == ESTADO_COM_OUVINTE)
        return self._mic_pedido

    def _pedir_mic(self, ligar: bool) -> None:
        """Escreve o 0x32 SÓ na borda — pedir o que já está pedido não é pedido."""
        if self._mic_pedido is ligar:
            return
        self._mic_pedido = ligar
        self._ultimo_audio = time.monotonic()
        self._escrever_pedido(ligar=ligar)

    def _talvez_rearmar(self) -> None:
        """Reenvia o 0x32 quando o áudio morre com a ponte ainda ligada."""
        if self._mic_pedido is not True:
            return
        agora = time.monotonic()
        if agora - self._ultimo_audio < _REARME_S:
            return
        if agora - self._ultimo_rearme < _REARME_MIN_INTERVALO_S:
            return
        self._ultimo_rearme = agora
        self._ultimo_audio = agora
        self._escrever_pedido(ligar=True)
        self._bump(rearmes=1)


    def _escrever_pedido(self, *, ligar: bool) -> bool:
        fd = self._fd
        if fd is None:
            return False
        self._seq = (self._seq + 1) & 0x0F
        try:
            os.write(fd, montar_pedido_de_mic(ligar, seq=self._seq))
        except OSError as exc:
            logger.info(
                "bt_mic_write_falhou", no=self.no.caminho, ligar=ligar, err=str(exc)
            )
            return False
        logger.info("bt_mic_pedido", no=self.no.caminho, ligar=ligar, seq=self._seq)
        return True

    def _bump(self, **campos: Any) -> None:
        with self._lock:
            self._stats = _com(self._stats, **campos)

    def _fechar_fd(self) -> None:
        if self._fd is not None:
            with contextlib.suppress(OSError):
                os.close(self._fd)
            self._fd = None

    def _encerrar_decodificador(self) -> None:
        dec = self._dec
        self._dec = None
        if dec is not None and hasattr(dec, "close"):
            with contextlib.suppress(Exception):
                dec.close()


    def renomear_a_source(self) -> bool:
        """O nó deste controle passa a dizer o assento de AGORA."""
        source = self._source
        if source is None or not self._canal_e_nosso:
            return False
        de_agora = descricao_do_microfone(self.no.uniq)
        no_ar = getattr(source, "descricao", "")  # (noqa-acento)
        if not rotulo_envelheceu(str(no_ar or ""), de_agora):
            return False
        try:
            from hefesto_dualsense4unix.integrations import canal_do_microfone

            novo = canal_do_microfone.renomear(self.no.uniq, de_agora)
        except Exception:
            logger.warning("bt_mic_canal_nao_renomeou", no=self.no.caminho, exc_info=True)
            return False
        if novo is None:
            logger.warning("bt_mic_canal_sumiu_ao_renomear", no=self.no.caminho)
            self._source = None
            self._canal_e_nosso = False
            return False
        self._source = novo
        do_novo = getattr(novo, "descricao", "")  # (noqa-acento)
        if str(do_novo or "") != de_agora:
            logger.warning(
                "bt_mic_canal_voltou_com_o_rotulo_velho", no=self.no.caminho
            )
            return False
        logger.info(
            "bt_mic_canal_renomeado", no=self.no.caminho, de_agora=de_agora
        )
        return True

    @property
    def uniq_do_canal_proprio(self) -> str:
        """O `uniq` cujo canal ESTA ponte abriu — `""` quando o canal é de outro."""
        if self._source is None or not self._canal_e_nosso:
            return ""
        return str(getattr(self.no, "uniq", "") or "")


def _com(stats: EstatisticaMic, **campos: Any) -> EstatisticaMic:
    """Novo snapshot: contadores SOMAM, flags SUBSTITUEM."""
    somaveis = (
        "quadros_audio",
        "quadros_input",
        "quadros_invalidos",
        "quadros_descartados",
        "input_mudos",
        "rearmes",
    )
    dados: dict[str, Any] = {
        "quadros_audio": stats.quadros_audio,
        "quadros_input": stats.quadros_input,
        "quadros_invalidos": stats.quadros_invalidos,
        "quadros_descartados": stats.quadros_descartados,
        "input_mudos": stats.input_mudos,
        "rearmes": stats.rearmes,
        "mudo": stats.mudo,
        "fone_plugado": stats.fone_plugado,
        "source": stats.source,
    }
    for chave, valor in campos.items():
        if chave in somaveis:
            dados[chave] = dados[chave] + valor
        else:
            dados[chave] = valor
    return EstatisticaMic(**dados)


def abrir_hidraw_rw(caminho: str) -> int:
    """Abre o hidraw em O_RDWR — via broker se ele estiver de pé."""
    fd: int | None = None
    with contextlib.suppress(Exception):
        from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
            broker_client_for,
        )

        fd = broker_client_for(_TITULAR_DA_LEASE).open_fd(caminho)
    if fd is not None:
        return fd
    return os.open(caminho, os.O_RDWR)


class _TitularDaLease:
    """Dono do cliente-lease do broker deste módulo."""


_TITULAR_DA_LEASE = _TitularDaLease()


def _por_que_a_ponte_caiu(ponte: Any, no: NoDualSenseBT) -> str | None:
    """A ponte da tabela já não serve ao nó que está neste caminho: a thread morreu sozinha, ou
    o caminho foi reaproveitado por outro controle. ``None`` = segue valendo."""
    terminou = getattr(ponte, "terminou_sozinha", None)
    if callable(terminou) and terminou():
        return "terminou"
    da_ponte = norm_mac(str(getattr(getattr(ponte, "no", None), "uniq", "") or ""))
    do_no = norm_mac(str(no.uniq or ""))
    if da_ponte and do_no and da_ponte != do_no:
        return "outro_controle"
    return None


class GerenciadorMicBluetooth:
    """Sobe/derruba uma `PonteMicBluetooth` por DualSense conectado em BT.

    É o objeto que o CLI e o subsystem do daemon usam. `reconciliar()` é
    idempotente e barato (uma varredura do sysfs), então dá para chamá-lo de
    tempos em tempos para pegar hotplug — mas ele NÃO tem thread própria: quem
    o usa decide a cadência, e o `dormir()` bloqueia num Event, nunca num
    sleep de laço apertado.

    **A PORTA.** Quem cria (`reconciliar`, na volta de quem o usa) e quem
    derruba (`parar`, no stop) correm em fios diferentes. Depois do `parar()`,
    `reconciliar()` não sobe ponte nenhuma, e a ponte cujo `iniciar` termina
    com a porta já fechada desce na hora (sai o 0x32 de desligar) e não entra
    no dicionário. A trava cobre só o teste da porta e o dicionário, nunca o
    `iniciar`, que fala com o rádio e pode demorar. É reentrante porque o
    CLI chama `parar()` de dentro do tratador de sinal, no mesmo fio que
    pode estar no meio de `reconciliar()`.
    """

    def __init__(self, *, fabrica: Callable[[NoDualSenseBT], Any] | None = None) -> None:
        self._fabrica = fabrica or PonteMicBluetooth
        self._pontes: dict[str, Any] = {}
        self._acordar = threading.Event()
        self._trava = threading.RLock()

    @property
    def pontes(self) -> dict[str, Any]:
        with self._trava:
            return dict(self._pontes)

    def reconciliar(self, nos: list[NoDualSenseBT] | None = None) -> None:
        """Casa as pontes vivas com os controles BT presentes agora."""
        if self._acordar.is_set():
            return
        atuais = nos if nos is not None else nos_dualsense_bluetooth()
        presentes = {no.caminho: no for no in atuais}
        with self._trava:
            saem = []
            for caminho in list(self._pontes):
                motivo = "saiu" if caminho not in presentes else _por_que_a_ponte_caiu(
                    self._pontes[caminho], presentes[caminho])
                if motivo is None:
                    continue
                if motivo != "saiu":
                    logger.warning("bt_mic_ponte_caiu", no=caminho, motivo=motivo)
                saem.append(self._pontes.pop(caminho))
        for ponte in saem:
            with contextlib.suppress(Exception):
                ponte.parar()
        for caminho, no in presentes.items():
            with self._trava:
                if self._acordar.is_set():
                    return
                if caminho in self._pontes:
                    continue
            try:
                ponte = self._fabrica(no)
                ok = ponte.iniciar()
            except Exception as exc:
                logger.warning("bt_mic_ponte_falhou", no=caminho, err=str(exc))
                continue
            if not ok:
                continue
            with self._trava:
                tardia = self._acordar.is_set()
                if not tardia:
                    self._pontes[caminho] = ponte
            if tardia:
                with contextlib.suppress(Exception):
                    ponte.parar()
                return

    def dormir(self, segundos: float) -> bool:
        """Espera bloqueando (nunca em laço apertado). True se pediram parada."""
        return self._acordar.wait(segundos)

    def parar(self) -> None:
        """Fecha a porta e derruba todas as pontes. Idempotente."""
        with self._trava:
            self._acordar.set()
            saem = list(self._pontes.values())
            self._pontes.clear()
        for ponte in saem:
            with contextlib.suppress(Exception):
                ponte.parar()

    def __enter__(self) -> GerenciadorMicBluetooth:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.parar()


@dataclass(frozen=True)
class Diagnostico:
    """Por que a ponte sobe — ou por que não sobe. Um fato por linha."""

    controles: list[NoDualSenseBT]
    libopus: str | None
    pactl: bool
    pipe_source: bool
    broker: bool

    @property
    def pronto(self) -> bool:
        return bool(self.controles) and bool(self.libopus) and self.pactl

    @property
    def impedimentos(self) -> list[str]:
        faltas: list[str] = []
        if not self.controles:
            faltas.append(
                "nenhum DualSense em Bluetooth (no cabo o mic já funciona sozinho)"
            )
        if not self.libopus:
            faltas.append(f"libopus ausente — {gesto_de_instalar('opus')}")
        if not self.pactl:
            faltas.append("pactl ausente — sem PipeWire/PulseAudio não há onde publicar")
        if self.pactl and not self.pipe_source:
            faltas.append(
                "module-pipe-source indisponível no servidor de áudio "
                "(libpipewire-module-pipe-tunnel.so)"
            )
        return faltas


def diagnosticar() -> Diagnostico:
    """Fotografa as pré-condições da ponte sem mexer em nada (só leitura)."""
    tem_pactl = shutil.which("pactl") is not None
    pipe_source = False
    if tem_pactl:
        from hefesto_dualsense4unix.integrations import porta_do_som

        pipe_source = porta_do_som.tem_modulo("libpipewire-module-pipe-tunnel.so")
    broker = False
    with contextlib.suppress(Exception):
        from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
            broker_client_for,
        )

        broker = bool(broker_client_for(_TITULAR_DA_LEASE).is_available())
    return Diagnostico(
        controles=nos_dualsense_bluetooth(),
        libopus=versao_libopus(),
        pactl=tem_pactl,
        pipe_source=pipe_source,
        broker=broker,
    )


NOME_DO_MICROFONE_DO_CONTROLE = "Microfone do Controle"

_NUMERADOR_DE_ASSENTO: Callable[[str], int | None] | None = None


_OUVINTE_DO_MICROFONE: Callable[[str], bool] | None = None


def registrar_ouvinte_do_microfone(
    ouvinte: Callable[[str], bool] | None,
) -> Callable[[str], bool] | None:
    """Instala quem sabe se o microfone de um `uniq` está no ar. Devolve o anterior."""
    global _OUVINTE_DO_MICROFONE
    anterior = _OUVINTE_DO_MICROFONE
    _OUVINTE_DO_MICROFONE = ouvinte
    return anterior


def o_microfone_esta_no_ar(uniq: str) -> bool:
    """O microfone deste controle está pedido agora — `False` quando ninguém sabe."""
    ouvinte = _OUVINTE_DO_MICROFONE
    if ouvinte is None or not uniq:
        return False
    try:
        return bool(ouvinte(uniq))
    except Exception:  # pragma: no cover
        logger.debug("ouvinte_do_microfone_ilegivel", uniq=uniq, exc_info=True)
        return False


def registrar_numerador_de_assento(
    numerador: Callable[[str], int | None] | None,
) -> Callable[[str], int | None] | None:
    """Instala quem sabe o assento de um `uniq`. Devolve o anterior."""
    global _NUMERADOR_DE_ASSENTO
    anterior = _NUMERADOR_DE_ASSENTO
    _NUMERADOR_DE_ASSENTO = numerador
    return anterior


def numero_do_assento(uniq: str) -> int | None:
    """P1..P4 deste controle, ou `None` quando ninguém sabe dizer."""
    numerador = _NUMERADOR_DE_ASSENTO
    if numerador is None or not uniq:
        return None
    try:
        numero = numerador(uniq)
    except Exception:  # pragma: no cover
        logger.debug("assento_do_microfone_ilegivel", uniq=uniq, exc_info=True)
        return None
    if isinstance(numero, bool) or not isinstance(numero, int) or numero <= 0:
        return None
    return numero


def descricao_do_microfone(uniq: str) -> str:
    """«Microfone do Controle N (DualSense Wireless Controller)», sem o endereço do controle.

    **A FORMA A, decisão de 23/09/2026** (A-FORJA-VALIDA-O-SOM-01): o
    nome do controle na frente e o ``iProduct`` da Sony atrás — a string que um jogo
    procura quando pede o microfone do controle por nome. Igual ao
    alto-falante (``alto_falante_bt.rotulo_do_alto_falante``), os quatro
    controles, o cabo e o BT; quem monta o sufixo é
    ``vestido_de_dualsense.com_o_nome_da_sony``.

    **O QUE ISTO SUBSTITUIU, e eram dois defeitos numa linha só.** Até
    09/09/2026 a ponte batizava o nó com
    ``f"Microfone DualSense BT ({self.no.uniq or self.no.caminho})"``:

    * o rótulo dizia **o transporte** — trocar o cabo pelo rádio trocava o nome
      que a pessoa vê, que é o defeito inteiro que o canal por controle existe
      para matar (`integrations/canal_do_microfone`, "o defeito é de NOME").
      O nome INTERNO já tinha sido curado em 06/09; o rótulo LEGÍVEL, que é o
      que quem usa lê no seletor de entrada de qualquer aplicativo, não veio junto;
    * e ele publicava **o MAC do controle do usuário** na lista de dispositivos de
      áudio da máquina — visível em todo aplicativo que abra um seletor de
      microfone. A máscara da casa cobre arquivo versionado; esta linha
      escapava por não ser arquivo.

    **Sem número não se inventa número.** A lista da pessoa com dois
    «Microfone do Controle 1» é pior que uma com dois «Microfone do Controle»:
    o rótulo repetido com número MENTE sobre qual é qual, e o sem número só
    diz que o assento ainda não é sabido.

    **ISTO RESPONDE «AGORA», E O NÓ GUARDA «QUANDO NASCEU»** — e o gêmeo desta
    função mentia PIOR que o do alto-falante em 20/09/2026: três dos quatro
    rótulos estavam errados, um deles sem número nenhum. Quem mantém o
    rótulo do nó vivo igual ao que esta função responde são os DONOS do canal —
    :func:`~integrations.canal_do_microfone.renomear` para o cabo e
    :meth:`PonteMicBluetooth.renomear_a_source` para o rádio —, chamados pelo
    supervisor em ``daemon/subsystems/bt_mic``. A regra de quando isso vale
    está em :func:`rotulo_envelheceu`.
    """
    from hefesto_dualsense4unix.integrations.vestido_de_dualsense import (
        com_o_nome_da_sony,
    )

    numero = numero_do_assento(uniq)
    if numero is None:
        return com_o_nome_da_sony(NOME_DO_MICROFONE_DO_CONTROLE)
    return com_o_nome_da_sony(f"{NOME_DO_MICROFONE_DO_CONTROLE} {numero}")


def numero_do_rotulo(rotulo: str) -> int | None:
    """O N de «… do Controle N» — `None` quando o rótulo não diz número.

    A leitura é a INVERSA de :func:`descricao_do_microfone` e de
    ``alto_falante_bt.descricao_do_alto_falante``, e existe porque o rótulo que
    está no ar é a única memória do assento de quando o nó NASCEU: o servidor de
    som não guarda o número em lugar nenhum além da prosa.

    Só dígitos ASCII contam. Um dígito arábico-índico (``U+0661`` e os irmãos)
    é dígito para o Python — ``isdigit()`` diz sim e ``int()`` aceita —, e um
    rótulo assim viria de outro escritor, nunca desta casa.

    **O SUFIXO DA SONY SAI ANTES DA CONTA** (forma A, 23/09/2026): com
    «(DualSense Wireless Controller)» no fim, a última palavra seria
    ``Controller)``, todo nó perderia o número, e :func:`rotulo_envelheceu`
    nunca mais republicaria nada — o rótulo voltaria a ser a fotografia do
    assento de quando o nó nasceu, que é o defeito de 20/09. Os nós que estão
    no ar com a forma de antes (sem sufixo) continuam lidos igual.
    """
    from hefesto_dualsense4unix.integrations.vestido_de_dualsense import (
        sem_o_nome_da_sony,
    )

    ultimo = sem_o_nome_da_sony(rotulo).rsplit(" ", 1)[-1]
    if not ultimo.isascii() or not ultimo.isdigit():
        return None
    numero = int(ultimo)
    return numero if numero > 0 else None


def rotulo_envelheceu(no_ar: str, de_agora: str) -> bool:
    """O rótulo que está NO AR ficou para trás do assento de agora?"""
    de_agora = str(de_agora or "")
    if numero_do_rotulo(de_agora) is None:
        return False
    return str(no_ar or "") != de_agora


RECUO_PISO_S = 5.0

RECUO_TETO_S = 60.0


class RecuoDoPactl:
    """O servidor de som parou de responder: RECUO CRESCENTE, e não laço fixo."""

    def __init__(self, *, relogio: Callable[[], float] = time.monotonic) -> None:
        self._relogio = relogio
        self._lock = threading.Lock()
        self._espera_s = 0.0
        self._ate = 0.0

    @property
    def espera_s(self) -> float:
        """A espera do recuo em curso — 0 quando o `pactl` está respondendo."""
        with self._lock:
            return self._espera_s

    def estourou(self) -> None:
        """Um `pactl` estourou o prazo: entra em recuo, ou dobra o recuo em curso."""
        with self._lock:
            if self._espera_s <= 0:
                self._espera_s = RECUO_PISO_S
            else:
                self._espera_s = min(RECUO_TETO_S, self._espera_s * 2)
            self._ate = self._relogio() + self._espera_s
            espera = self._espera_s
        logger.warning("pactl_mudo", espera_s=espera)

    def respondeu(self) -> None:
        """O `pactl` respondeu: o recuo acaba."""
        with self._lock:
            estava = self._espera_s > 0
            self._espera_s = 0.0
            self._ate = 0.0
        if estava:
            logger.info("pactl_voltou")

    def mudo(self) -> bool:
        """True enquanto o recuo não venceu."""
        with self._lock:
            return self._relogio() < self._ate

    def falta_s(self) -> float:
        """Quanto falta para o recuo vencer. 0 fora do recuo."""
        with self._lock:
            return max(0.0, self._ate - self._relogio()) if self._ate else 0.0

    def perguntar(
        self, runner: Callable[[list[str]], str | None], argv: list[str]
    ) -> str | None:
        """Uma pergunta ao servidor, contando a ESTE recuo o que houve com a pergunta."""
        try:
            saida = runner(argv)
        except subprocess.TimeoutExpired:
            self.estourou()
            return None
        if saida is not None:
            self.respondeu()
        return saida

    def zerar(self) -> None:
        """Volta ao estado de nascença SEM dizer que o servidor voltou."""
        with self._lock:
            self._espera_s = 0.0
            self._ate = 0.0


PACTL = RecuoDoPactl()


def pactl_mudo() -> bool:
    """O `pactl` está em recuo agora — nada desta casa deve perguntar nada a ele."""
    return PACTL.mudo()


def falta_do_recuo_do_pactl() -> float:
    """Quanto falta para se poder perguntar ao `pactl` de novo. 0 fora do recuo."""
    return PACTL.falta_s()


def _anotar_o_prazo(exc: BaseException) -> None:
    """O `_rodar` viu uma exceção: se foi o PRAZO, o recuo fica sabendo."""
    if isinstance(exc, subprocess.TimeoutExpired):
        PACTL.estourou()


def _com_recuo(
    runner: Callable[[list[str]], str | None],
) -> Callable[[list[str]], str | None]:
    """O `runner` de uma source, contando ao recuo o que aconteceu com cada pergunta."""

    def _perguntar(argv: list[str]) -> str | None:
        return PACTL.perguntar(runner, argv)

    return _perguntar


def _orfaos_se_o_pactl_responde(source: SourceVirtualPipeWire) -> list[str] | None:
    """Os órfãos com o nome desta source — `None` quando não se deve carregar nada."""
    if shutil.which("pactl") is None:
        logger.info("bt_mic_sem_pactl")
        return None
    if pactl_mudo():
        logger.debug("bt_mic_pactl_mudo_nao_carrego", source=source.nome, espera_s=PACTL.espera_s)
        return None
    orfaos = source._modulos_do_servidor_com_este_nome()
    if pactl_mudo():
        logger.debug("bt_mic_pactl_mudo_nao_carrego", source=source.nome, espera_s=PACTL.espera_s)
        return None
    return orfaos


def _descarregar_ou_deixar(
    runner: Callable[[list[str]], str | None], nome: str, module_id: str
) -> str | None:
    """Descarrega o módulo — ou o deixa para a varredura, com o `pactl` mudo."""
    if pactl_mudo():
        logger.warning("bt_mic_source_ficou_para_a_varredura", source=nome, module_id=module_id)
        return None
    runner(["pactl", "unload-module", module_id])
    logger.info("bt_mic_source_removida", source=nome)
    return None


@dataclass(frozen=True)
class ModuloDeCaptura:
    """Um `module-pipe-source` desta casa, do jeito que o servidor o lista."""

    module_id: str
    nome: str
    fifo: str


def modulos_de_captura_da_casa(
    runner: Callable[[list[str]], str | None] | None = None,
) -> list[ModuloDeCaptura] | None:
    """Os `module-pipe-source` com nome desta casa — `None` se o servidor não respondeu."""
    from hefesto_dualsense4unix.integrations.fontes_de_captura import (
        PREFIXO_SOURCE_CANAL_DO_MIC,
    )

    if shutil.which("pactl") is None or pactl_mudo():
        return None
    saida = _com_recuo(runner or _rodar)(["pactl", "list", "modules", "short"])
    if saida is None:
        return None
    prefixos = (PREFIXO_SOURCE_CANAL_DO_MIC, PREFIXO_SOURCE_PONTE_BT)
    achados: list[ModuloDeCaptura] = []
    for linha in saida.splitlines():
        campos = linha.split("\t")
        if len(campos) <= _COLUNA_DOS_ARGS or campos[1].strip() != _MODULO_PIPE_SOURCE:
            continue
        nome = fifo = ""
        for token in campos[_COLUNA_DOS_ARGS].split():
            if token.startswith("source_name="):
                nome = token.partition("=")[2]
            elif token.startswith("file="):
                fifo = token.partition("=")[2]
        if nome.startswith(prefixos):
            achados.append(ModuloDeCaptura(module_id=campos[0].strip(), nome=nome, fifo=fifo))
    return achados


_MODO_DE_ACESSO = 0o3


def alguem_escreve_no_fifo(caminho: str, *, raiz_proc: str = "/proc") -> bool | None:
    """Algum processo segura este fifo ABERTO PARA ESCRITA? `None` = não sei."""
    if not caminho:
        return None
    alvos = {caminho, f"{caminho} (deleted)"}
    real = os.path.realpath(caminho)
    alvos |= {real, f"{real} (deleted)"}
    try:
        pids = [p for p in os.listdir(raiz_proc) if p.isdigit()]
    except OSError:
        return None
    meu = os.getuid()
    for pid in pids:
        base = os.path.join(raiz_proc, pid)
        try:
            if os.stat(base).st_uid != meu:
                continue
            fds = os.listdir(os.path.join(base, "fd"))
        except OSError:
            continue
        for fd in fds:
            if _abre_para_escrita(base, fd, alvos):
                return True
    return False


def _abre_para_escrita(base: str, fd: str, alvos: set[str]) -> bool:
    """Este fd aponta para um dos `alvos` em ``O_WRONLY``? Ilegível vale não."""
    try:
        if os.readlink(os.path.join(base, "fd", fd)) not in alvos:
            return False
        with open(os.path.join(base, "fdinfo", fd), encoding="ascii") as info:
            for linha in info:
                if linha.startswith("flags:"):
                    return int(linha.split()[1], 8) & _MODO_DE_ACESSO == os.O_WRONLY
    except (OSError, ValueError, IndexError):
        return False
    return False


def descarregar_modulo(
    module_id: str, runner: Callable[[list[str]], str | None] | None = None
) -> bool:
    """`pactl unload-module <id>` — False quando não deu, ou o servidor está mudo."""
    if not module_id or shutil.which("pactl") is None or pactl_mudo():
        return False
    return _com_recuo(runner or _rodar)(["pactl", "unload-module", module_id]) is not None


def _pelo_retrato(argv: list[str]) -> object:
    """A LEITURA PERGUNTA AO RETRATO ANTES (`integrations/retrato_do_som`)."""
    from hefesto_dualsense4unix.integrations import retrato_do_som

    return retrato_do_som.responder(argv)


def _escreveu_no_retrato(argv: list[str]) -> None:
    """Uma escrita marca no retrato os tipos que mexe; a leitura seguinte relê."""
    from hefesto_dualsense4unix.integrations import retrato_do_som

    retrato_do_som.escreveu(argv)


__all__ = [
    "AUDIO_CONTROL_MIC_OFF",
    "AUDIO_CONTROL_MIC_ON",
    "AUDIO_OUTPUT_REPORT_ID",
    "AUDIO_OUTPUT_REPORT_LEN",
    "BLOCO_AUDIO_CONTROL",
    "BLOCO_DUPLO",
    "BLOCO_PRESENTE",
    "ESTADO_COM_OUVINTE",
    "INPUT_FLAG_AUDIO",
    "INPUT_FLAG_HID",
    "INPUT_REPORT_BT",
    "INPUT_REPORT_BT_SIZE",
    "MIC_AMOSTRAS_POR_QUADRO",
    "MIC_BYTES_POR_QUADRO",
    "MIC_CANAIS",
    "MIC_OPUS_LEN",
    "MIC_OPUS_OFFSET",
    "MIC_TAXA_HZ",
    "NOME_DO_MICROFONE_DO_CONTROLE",
    "PACTL",
    "PRIORIDADE_SESSAO_DA_PONTE",
    "RECUO_PISO_S",
    "RECUO_TETO_S",
    "STATUS_FONE_PLUGADO",
    "STATUS_MIC_MUDO",
    "DecodadorOpus",
    "Diagnostico",
    "EstatisticaMic",
    "GerenciadorMicBluetooth",
    "ModuloDeCaptura",
    "NoDualSenseBT",
    "OpusIndisponivelError",
    "PonteMicBluetooth",
    "RecuoDoPactl",
    "SourceVirtualPipeWire",
    "abrir_hidraw_rw",
    "alguem_escreve_no_fifo",
    "campo_do_controle",
    "descarregar_modulo",
    "descricao_do_microfone",
    "diagnosticar",
    "eh_report_de_audio",
    "frame_opus_do_report",
    "marca_do_aparelho",
    "modulos_de_captura_da_casa",
    "montar_pedido_de_mic",
    "nos_dualsense_bluetooth",
    "numero_do_assento",
    "numero_do_rotulo",
    "o_microfone_esta_no_ar",
    "pactl_mudo",
    "propriedades_da_source",
    "registrar_numerador_de_assento",
    "registrar_ouvinte_do_microfone",
    "rotulo_envelheceu",
    "status_de_audio",
    "versao_libopus",
]
