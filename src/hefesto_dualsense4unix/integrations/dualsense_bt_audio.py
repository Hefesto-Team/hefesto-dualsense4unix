from __future__ import annotations

import contextlib
import ctypes
import fcntl
import hashlib
import hmac
import json
import os
import select
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from functools import partial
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
from hefesto_dualsense4unix.integrations.filho_de_som import lancar_filho
from hefesto_dualsense4unix.integrations.fontes_de_captura import (
    PREFIXO_SOURCE_PONTE_BT,
)
from hefesto_dualsense4unix.integrations.porta_do_som import (
    baixar_o_que_nasceu_acima_de_cem,
    rodar_o_comando_do_som,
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
    return (
        len(raw) == INPUT_REPORT_BT_SIZE
        and raw[0] == INPUT_REPORT_BT
        and bool(raw[1] & INPUT_FLAG_AUDIO)
    )


def frame_opus_do_report(
    raw: bytes | bytearray, *, validar_crc: bool = True
) -> bytes | None:
    if not eh_report_de_audio(raw):
        return None
    if validar_crc:
        esperado = int.from_bytes(raw[74:78], "little")
        if bt_crc32(raw[:74], seed=BT_INPUT_CRC_SEED) != esperado:
            return None
    return bytes(raw[MIC_OPUS_OFFSET : MIC_OPUS_OFFSET + MIC_OPUS_LEN])


def status_de_audio(raw: bytes | bytearray) -> int | None:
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
    caminho: str
    uniq: str
    produto: int

    @property
    def nome_curto(self) -> str:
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

_OPUS_ESQUECER = 4028


class DecodadorOpus:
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

    def esquecer(self) -> None:
        if self._dec is not None:
            self._lib.opus_decoder_ctl(self._dec, _OPUS_ESQUECER)

    def close(self) -> None:
        if self._dec is not None:
            with contextlib.suppress(Exception):
                self._lib.opus_decoder_destroy(self._dec)
            self._dec = None

    def __enter__(self) -> DecodadorOpus:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


class OpusIndisponivelError(RuntimeError):
    ...


_LIB_OPUS: ctypes.CDLL | None = None
_LOCK_OPUS = threading.Lock()


def _carregar_libopus() -> ctypes.CDLL:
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
        lib.opus_decoder_ctl.restype = ctypes.c_int
        lib.opus_decoder_ctl.argtypes = [ctypes.c_void_p, ctypes.c_int]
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
    try:
        bruto = _carregar_libopus().opus_get_version_string()
        return str(bytes(bruto).decode("utf-8", "replace"))
    except Exception:
        return None


_MODULO_PIPE_SOURCE = "module-pipe-source"

_MODULO_DO_FILHO = "libpipewire-module-pipe-tunnel"

_ESPERA_PELA_FIFO_S = 3.0

_PASSO_DA_FIFO_S = 0.05

_ESPERA_PELO_FIM_DO_FILHO_S = 2.0

_ESPERA_PELO_ORFAO_S = 1.0

_PASSO_DO_ORFAO_S = 0.02


PRIORIDADE_SESSAO_DA_PONTE = 1500

_FIFO_BYTES = 8192

_TIMEOUT_PACTL_S = 5.0

ESTADO_COM_OUVINTE = "RUNNING"
ESTADO_SEM_OUVINTE = "IDLE"

_COLUNA_DO_ESTADO = 4

_COLUNA_DOS_ARGS = 2

_F_SETPIPE_SZ = getattr(fcntl, "F_SETPIPE_SZ", 1031)

_ANEL_DO_FILHO = 1 << 22

_CANO_DA_LAVAGEM = 1 << 20

_PRAZO_DA_LAVAGEM_S = 1.0
_FILHO_PARADO_S = 0.05

_DITO_ANTES_DE_CHEGAR_S = 0.04

_QUADROS_NA_ESPERA = 100
MIC_QUADRO_S = MIC_AMOSTRAS_POR_QUADRO / MIC_TAXA_HZ

_VEZ_DO_FILHO_LER_S = 0.02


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
    for caminho in arquivos:
        try:
            texto = Path(caminho).read_text(encoding="ascii").strip().lower()
        except (OSError, UnicodeDecodeError):
            texto = ""
        if len(texto) == 32 and all(ch in "0123456789abcdef" for ch in texto):
            return bytes.fromhex(texto)
    return None


def _a_chave_do_arquivo(arquivo: Path) -> bytes | None:
    with contextlib.suppress(OSError, ValueError):
        guardada = bytes.fromhex(arquivo.read_text(encoding="ascii").strip())
        if len(guardada) == 32:
            return guardada
    return None


def _criar_a_chave_sem_vencedor(arquivo: Path, chave: bytes) -> None:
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
    from hefesto_dualsense4unix.integrations.quem_ouve_o_microfone import (
        PREFIXO_PROPRIEDADE_HEFESTO,
    )

    marca = marca_do_aparelho(uniq)
    return (f"{PREFIXO_PROPRIEDADE_HEFESTO}controle={marca}",) if marca else ()


SEM_MEMORIA: tuple[str, ...] = ("state.restore-props=false", "state.restore-target=false")


def sem_memoria() -> dict[str, str]:
    return dict(campo.split("=", 1) for campo in SEM_MEMORIA)


def propriedades_da_source(descricao: str, controle: str | None = None) -> dict[str, str]:
    return {
        "node.description": descricao,
        "device.description": descricao,
        "priority.session": str(PRIORIDADE_SESSAO_DA_PONTE),
        "device.icon_name": "audio-input-microphone",
        **dict(campo.split("=", 1) for campo in campo_do_controle(controle)),
    }


def _posicoes(canais: int) -> str:
    return {1: "[ MONO ]", 2: "[ FL FR ]"}.get(canais, "")


def conf_da_fonte(
    nome: str, fifo: str, taxa_hz: int, canais: int, propriedades: dict[str, str]
) -> str:
    def q(valor: str) -> str:
        return json.dumps(valor, ensure_ascii=False)

    props = " ".join(f"{chave} = {q(valor)}" for chave, valor in
                     {"node.name": nome, **propriedades}.items())
    posicao = _posicoes(canais)
    formato = (f"audio.format = S16LE audio.rate = {int(taxa_hz)} audio.channels = {int(canais)}"
               + (f" audio.position = {posicao}" if posicao else ""))
    return "\n".join([
        "context.properties = { log.level = 0 }",
        "context.spa-libs = {",
        "    audio.convert.* = audioconvert/libspa-audioconvert",
        "    support.* = support/libspa-support",
        "}",
        "context.modules = [",
        "    { name = libpipewire-module-rt args = { } flags = [ ifexists nofail ] }",
        "    { name = libpipewire-module-protocol-native }",
        "    { name = libpipewire-module-client-node }",
        "    { name = libpipewire-module-adapter }",
        f"    {{ name = {_MODULO_DO_FILHO}",
        "        args = {",
        "            tunnel.mode = source",
        f"            pipe.filename = {q(fifo)}",
        f"            {formato}",
        f"            stream.props = {{ {props} node.pause-on-idle = false }}",
        "        }",
        "    }",
        "]",
        "",
    ])


def _lancar_o_filho(argv: list[str]) -> Any:
    return lancar_filho(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL)


def _espera_do_filho(quedas: int) -> float:
    return min(RECUO_TETO_S, RECUO_PISO_S * (1 << max(0, min(quedas - 1, 16))))


def _derrubar_o_filho(proc: Any) -> None:
    try:
        if proc.poll() is not None:
            return
        proc.terminate()
        try:
            proc.wait(timeout=_ESPERA_PELO_FIM_DO_FILHO_S)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=_ESPERA_PELO_FIM_DO_FILHO_S)
    except Exception:
        logger.warning("bt_mic_filho_nao_parou", exc_info=True)


def _linha_de_comando(pid: str, raiz: Path) -> list[str]:
    try:
        bruto = (raiz / pid / "cmdline").read_bytes()
    except OSError:
        return []
    return [parte.decode("utf-8", "replace") for parte in bruto.split(b"\0") if parte]


def _pai_de(pid: str, raiz: Path) -> str:
    try:
        texto = (raiz / pid / "stat").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    campos = texto.rsplit(")", 1)[-1].split()
    return campos[1] if len(campos) > 1 else ""


def _do_hefesto(pid: str, raiz: Path) -> bool:
    return any("hefesto" in parte for parte in _linha_de_comando(pid, raiz))


def filhos_orfaos(conf: str, *, raiz: Path | None = None) -> list[int]:
    from hefesto_dualsense4unix.integrations.steam_launch_options import _raiz_dos_processos

    raiz = raiz or Path(_raiz_dos_processos())
    achados: list[int] = []
    try:
        entradas = [e.name for e in raiz.iterdir() if e.name.isdigit()]
    except OSError:
        return achados
    for pid in entradas:
        argv = _linha_de_comando(pid, raiz)
        if len(argv) != 3 or Path(argv[0]).name != "pipewire" or argv[1:] != ["-c", conf]:
            continue
        pai = _pai_de(pid, raiz)
        if pai == str(os.getpid()) or (pai and _do_hefesto(pai, raiz)):
            continue
        achados.append(int(pid))
    return achados


def _matar_os_filhos_orfaos(nome: str, conf: str) -> None:
    vivos = set(filhos_orfaos(conf))
    for sinal in (signal.SIGTERM, signal.SIGKILL):
        for pid in sorted(vivos):
            with contextlib.suppress(OSError):
                os.kill(pid, sinal)
                logger.warning("bt_mic_filho_orfao_morto", source=nome, pid=pid, sinal=sinal.name)
        for passo in range(int(_ESPERA_PELO_ORFAO_S / _PASSO_DO_ORFAO_S) + 1):
            if not vivos:
                return
            if passo:
                time.sleep(_PASSO_DO_ORFAO_S)
            vivos &= set(filhos_orfaos(conf))
    if vivos:
        logger.warning("bt_mic_filho_orfao_nao_saiu", source=nome, pids=sorted(vivos))


class SourceVirtualPipeWire:
    def __init__(
        self,
        *,
        nome: str,
        descricao: str,
        taxa_hz: int = MIC_TAXA_HZ,
        canais: int = MIC_CANAIS,
        runner: Callable[[list[str]], str | None] | None = None,
        controle: str | None = None,
        lancar: Callable[[list[str]], Any] | None = None,
    ) -> None:
        self.nome = nome
        self.descricao = descricao
        self.controle = controle
        self.taxa_hz = taxa_hz
        self.canais = canais
        self.runner = _com_recuo(runner or _rodar)
        self.descartes = 0
        self._lancar = lancar
        self._processo: Any = None
        self._conf: str | None = None
        self._nasceu = float("-inf")
        self._morte_dita = False
        self._quedas = 0
        self._proxima = 0.0
        self._fifo: str | None = None
        self._fd: int | None = None
        self._na_espera: deque[tuple[float, bytes]] = deque(maxlen=_QUADROS_NA_ESPERA)
        self._calada = False
        self._disse = False
        self._por_lavar = 0
        self._marca_do_retrato: int | None = None
        self._sem_ninguem = False
        self._ouvida = False
        self._aviso_de_quem_saiu = 0.0

    @property
    def module_id(self) -> str | None:
        return None if self._processo is None else str(self._processo.pid)


    def _modulos_do_servidor_com_este_nome(self) -> list[str]:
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
        if self._processo is not None:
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
        self._conf = str(Path(self._fifo).with_suffix(".conf"))
        _matar_os_filhos_orfaos(self.nome, self._conf)
        from hefesto_dualsense4unix.integrations import microfone_filtrado

        o_do_canal = microfone_filtrado.descricao_do_canal(self.nome, self.descricao)
        self._nasceu = time.monotonic()
        self._morte_dita = False
        try:
            Path(self._conf).write_text(
                conf_da_fonte(self.nome, self._fifo, self.taxa_hz, self.canais,
                              propriedades_da_source(o_do_canal, self.controle)),
                encoding="utf-8")
            self._processo = (self._lancar or _lancar_o_filho)(["pipewire", "-c", self._conf])
        except Exception as exc:
            logger.warning("bt_mic_filho_nao_subiu", source=self.nome, err=str(exc))
            self.parar()
            return False
        if not self._abrir_a_fifo_do_filho():
            self.parar()
            return False
        logger.info("bt_mic_source_publicada", source=self.nome, pid=self.module_id)
        baixar_o_que_nasceu_acima_de_cem("sources", self.nome, self.runner)
        return True

    def _abrir_a_fifo_do_filho(self) -> bool:
        for _ in range(int(_ESPERA_PELA_FIFO_S / _PASSO_DA_FIFO_S)):
            if self._abrir_fifo():
                return True
            if self._processo is None or self._processo.poll() is not None:
                return False
            time.sleep(_PASSO_DA_FIFO_S)
        return self._abrir_fifo()

    def no_ar(self) -> bool | None:
        agora = time.monotonic()
        rc = None if self._processo is None else self._processo.poll()
        if self._processo is not None and rc is None:
            visto = self.fonte_no_ar(self.nome)
            if visto is not False:
                return visto
            if agora - self._nasceu < RECUO_PISO_S:
                return None
        elif self._processo is not None:
            self._dizer_a_morte(rc, agora)
        return None if agora < self._proxima else False

    def _dizer_a_morte(self, rc: int | None, agora: float) -> None:
        if self._morte_dita:
            return
        self._morte_dita = True
        logger.warning("bt_mic_filho_morreu", source=self.nome, rc=rc,
                       viveu_s=round(agora - self._nasceu, 1))

    def fonte_no_ar(self, nome: str) -> bool | None:
        if pactl_mudo():
            return None
        saida = self.runner(["pactl", "list", "sources", "short"])
        if saida is None:
            return None
        campos = (linha.split("\t") for linha in saida.splitlines())
        return any(len(c) > 1 and c[1].strip() == nome for c in campos)

    def renascer(self) -> bool:
        agora = time.monotonic()
        if agora < self._proxima:
            return False
        self._quedas = self._quedas + 1 if agora - self._nasceu < 2 * RECUO_TETO_S else 1
        self._proxima = agora + _espera_do_filho(self._quedas)
        self.parar()
        return self.iniciar()

    def parar(self) -> None:
        if self._processo is not None:
            _derrubar_o_filho(self._processo)
            self._processo = None
            logger.info("bt_mic_source_removida", source=self.nome)
        self._perder_a_fifo()
        for caminho in (self._fifo, self._conf):
            if caminho is not None:
                with contextlib.suppress(OSError):
                    os.unlink(caminho)
        self._fifo = None
        self._conf = None
        self._disse = False
        self._por_lavar = 0

    def estado(self) -> str | None:
        from hefesto_dualsense4unix.integrations import microfone_filtrado, porta_do_som
        from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

        if self._processo is None or pactl_mudo():
            return None
        nos: dict[str, tuple[str, str]]
        ler_fluxos: Callable[[], Any]
        if RETRATO.vivo:
            nos = {n.nome: (str(n.indice), n.estado) for n in RETRATO.ja_sabidos("sources")}
            ler_fluxos = partial(RETRATO.ja_sabidos, "source-outputs")
        else:
            nos = {
                campos[1].strip(): (campos[0].strip(), campos[_COLUNA_DO_ESTADO].strip())
                for linha in (self.runner(["pactl", "list", "sources", "short"]) or "").splitlines()
                if len(campos := linha.split("\t")) > _COLUNA_DO_ESTADO
            }
            ler_fluxos = partial(porta_do_som.ler_fluxos, "source-outputs", self.runner)
        if self.nome not in nos:
            return None
        indice, estado = nos[self.nome]
        voz = nos.get(microfone_filtrado.nome_da_voz(self.nome), ("", ""))[0]
        ouvem = {
            f.propriedades.get("node.name")
            for f in ler_fluxos() or ()
            if f.alvo in (indice, voz or indice) and not f.corked
        }
        da_casa = {microfone_filtrado.entrada_do_filtro(self.nome),
                   microfone_filtrado.escoadouro_da_voz(self.nome)}
        if ouvem - da_casa:
            return ESTADO_COM_OUVINTE
        if voz and ouvem and estado.upper() == ESTADO_COM_OUVINTE:
            return ESTADO_SEM_OUVINTE
        return estado

    def escrever(self, pcm: bytes) -> bool:
        if self._fd is None and not self._abrir_fifo():
            return False
        fd = self._fd
        if fd is None:
            return False
        self._na_espera.append((time.monotonic(), pcm))
        if self._ninguem_ouve():
            self.calar()
            return False
        if not self._lavou():
            return False
        prazo = 0.0
        if self._calada:
            pcm = self._o_que_quem_chegou_perdeu()
            if not pcm:
                return False
            prazo = _VEZ_DO_FILHO_LER_S
        self._calada = False
        self._disse = True
        self._na_espera.clear()
        try:
            while pcm and _tem_lugar_no_cano(fd, prazo):
                pcm = pcm[os.write(fd, pcm):]
        except OSError:
            self._perder_a_fifo()
            return False
        if pcm:
            self.descartes += 1
        return not pcm

    def descansa(self) -> bool:
        if (self._fd is None and not self._abrir_fifo()) or not self._ninguem_ouve():
            return False
        self.calar()
        return True

    def guardar(self, ditos: Iterable[tuple[float, bytes]]) -> None:
        self._na_espera.extend(ditos)

    def _ninguem_ouve(self) -> bool:
        from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

        if not RETRATO.vivo:
            self._marca_do_retrato = None
            self._ouvida = True
            return False
        marca = RETRATO.marca(O_QUE_MUDA_O_OUVINTE)
        if marca != self._marca_do_retrato:
            self._marca_do_retrato = marca
            estado = self.estado()
            self._sem_ninguem = estado is not None and estado.upper() != ESTADO_COM_OUVINTE
            if self._sem_ninguem:
                self._aviso_de_quem_saiu = RETRATO.avisado_em("source-outputs")
        self._ouvida = self._ouvida or not self._sem_ninguem
        return self._sem_ninguem and RETRATO.chegou_alguem_em() is None

    def calar(self) -> None:
        from hefesto_dualsense4unix.integrations import microfone_filtrado

        self._calada = True
        if self._disse:
            self._disse = False
            self._por_lavar = _ANEL_DO_FILHO + _FIFO_BYTES
            self._tirar_a_voz_do_cano()
            self._lavou()
            if self._ouvida:
                self._ouvida = False
                microfone_filtrado.escoar(self.nome)
        else:
            self._lavou()

    def _lavou(self) -> bool:
        if not self._por_lavar:
            return True
        if self._fd is None:
            self._abrir_fifo()
        if self._fd is None:
            return False
        try:
            self._por_lavar = _lavar_o_anel(self._fd, self._por_lavar)
        except OSError:
            self._perder_a_fifo()
        return not self._por_lavar

    def _tirar_a_voz_do_cano(self) -> None:
        if self._fifo is None:
            return
        with contextlib.suppress(OSError):
            leitor = os.open(self._fifo, os.O_RDONLY | os.O_NONBLOCK)
            try:
                while os.read(leitor, _FIFO_BYTES):
                    pass
            finally:
                os.close(leitor)

    def _o_que_quem_chegou_perdeu(self) -> bytes:
        from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

        aviso = RETRATO.chegou_alguem_em() or RETRATO.avisado_em("source-outputs")
        if aviso <= self._aviso_de_quem_saiu:
            return self._na_espera[-1][1]
        desde = aviso + _DITO_ANTES_DE_CHEGAR_S
        return b"".join(pcm for quando, pcm in self._na_espera if quando >= desde)

    def _perder_a_fifo(self) -> None:
        if self._fd is not None:
            with contextlib.suppress(OSError):
                os.close(self._fd)
            self._fd = None
        self._marca_do_retrato = None
        self._na_espera.clear()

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
        _medir_o_cano(fd, _FIFO_BYTES)
        self._fd = fd
        return True


def _medir_o_cano(fd: int, tamanho: int) -> None:
    with contextlib.suppress(OSError):
        fcntl.fcntl(fd, _F_SETPIPE_SZ, tamanho)


def _tem_lugar_no_cano(fd: int, prazo_s: float) -> bool:
    espera = select.poll()
    espera.register(fd, select.POLLOUT)
    return bool(espera.poll(prazo_s * 1000))


def _lavar_o_anel(fd: int, falta: int) -> int:
    if not _tem_lugar_no_cano(fd, 0.0):
        return falta
    _medir_o_cano(fd, _CANO_DA_LAVAGEM)
    zeros = memoryview(bytes(_CANO_DA_LAVAGEM))
    limite = time.monotonic() + _PRAZO_DA_LAVAGEM_S
    while falta > 0 and time.monotonic() < limite and _tem_lugar_no_cano(fd, _FILHO_PARADO_S):
        falta -= os.write(fd, zeros[:falta])
    _medir_o_cano(fd, _FIFO_BYTES)
    return falta


def _rodar(argv: list[str]) -> str | None:
    if (resposta := _pelo_retrato(argv)) is not None:
        return resposta if isinstance(resposta, str) else None
    try:
        proc = rodar_o_comando_do_som(argv, prazo=_TIMEOUT_PACTL_S)
    except Exception as exc:
        logger.debug("bt_mic_comando_falhou", argv=argv[0], err=str(exc))
        return None
    if proc is None:
        return None
    if proc.returncode != 0:
        logger.debug("bt_mic_comando_rc", argv=argv[0], rc=proc.returncode, err=proc.stderr[:200])
        return None
    return proc.stdout


_SELECT_TIMEOUT_S = 0.25

_REARME_S = 2.0

_REARME_MIN_INTERVALO_S = 2.0

_RELATOS_POR_IDA = 64

_OLHAR_NA_SOURCE_S = 1.0

GUARDA_SEM_OUVINTE_S = 5.0

LOTE_SEM_OUVINTE_S = 0.04

O_QUE_MUDA_O_OUVINTE = ("sources", "source-outputs")

_ESVAZIAR_NO_MAXIMO = 128


@dataclass(frozen=True)
class EstatisticaMic:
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
        if self.quadros_input <= 0:
            return 0.0
        return 100.0 * self.input_mudos / self.quadros_input


class PonteMicBluetooth:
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
        self._vez_da_palavra = 0
        self._ultimo_olhar_na_source = 0.0
        self._stats = EstatisticaMic(source=self._nome_source)
        self._por_decodificar: deque[tuple[float, bytes]] = deque(maxlen=_QUADROS_NA_ESPERA)
        self._lidos = memoryview(bytearray(_RELATOS_POR_IDA * INPUT_REPORT_BT_SIZE))
        self._vagas = [self._lidos[i:i + INPUT_REPORT_BT_SIZE]
                       for i in range(0, len(self._lidos), INPUT_REPORT_BT_SIZE)]


    @property
    def nome_source(self) -> str:
        return self._nome_source

    @property
    def mic_no_ar(self) -> bool:
        return self._mic_pedido is True

    def terminou_sozinha(self) -> bool:
        thread = self._thread
        return thread is not None and not thread.is_alive() and not self._parar_evt.is_set()

    def estatistica(self) -> EstatisticaMic:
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
        if self._pedido_do_usuario is ligado:
            return
        self._pedido_do_usuario = ligado
        self._vez_da_palavra += 1
        _acordar_quem_dorme()

    def iniciar(self) -> bool:
        if self._thread is not None and self._thread.is_alive():
            return True
        try:
            self._dec = self._decodificador_injetado or DecodadorOpus()
        except OpusIndisponivelError as exc:
            logger.info("bt_mic_sem_libopus", err=str(exc))
            return False
        try:
            self._fd = self._opener(self.no.caminho)
            os.set_blocking(self._fd, False)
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
        self._parar_evt.set()
        _acordar_quem_dorme()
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
        while not self._parar_evt.is_set():
            fd = self._fd
            if fd is None:
                return
            if self._talvez_seguir_a_source() is not True:
                if not self._dormir_sem_ouvinte(fd):
                    return
                continue
            if self._a_source_descansa():
                if not self._ouvir_sem_decodificar(fd):
                    return
                continue
            try:
                prontos = prontos_para_ler([fd], _SELECT_TIMEOUT_S)
            except OSError as exc:
                logger.info("bt_mic_select_falhou", err=str(exc))
                return
            if not prontos:
                self._talvez_rearmar()
                continue
            try:
                relatos = self._ler_os_relatos(fd)
            except BlockingIOError:
                continue
            except OSError as exc:
                logger.info("bt_mic_hidraw_perdido", no=self.no.caminho, err=str(exc))
                return
            if not relatos:
                return
            pcm = b"".join(map(self._processar, relatos))
            if pcm and self._source is not None:
                self._source.escrever(pcm)
            if self._stats.mudo is not True:
                self._talvez_rearmar()

    def _ler_os_relatos(self, fd: int) -> list[bytes]:
        lidos = bytes(self._lidos[:os.readv(fd, self._vagas)])
        return [lidos[i:i + INPUT_REPORT_BT_SIZE]
                for i in range(0, len(lidos), INPUT_REPORT_BT_SIZE)]

    def _a_source_descansa(self) -> bool:
        source = self._source
        descansa = getattr(source, "descansa", None)
        if callable(descansa) and descansa():
            return True
        if self._por_decodificar:
            dec = self._dec
            dec.esquecer()
            source.guardar([(quando, pcm) for quando, quadro in self._por_decodificar
                            if (pcm := dec.decodificar(quadro)) is not None])
            self._por_decodificar.clear()
        return False

    def _ouvir_sem_decodificar(self, fd: int) -> bool:
        from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

        palavra = self._vez_da_palavra

        def ainda() -> bool:
            return (not self._parar_evt.is_set() and palavra == self._vez_da_palavra
                    and RETRATO.chegou_alguem_em() is None)

        RETRATO.esperar(RETRATO.marca(O_QUE_MUDA_O_OUVINTE), LOTE_SEM_OUVINTE_S,
                        O_QUE_MUDA_O_OUVINTE, ainda)
        relatos: list[bytes] = []
        try:
            relatos = self._ler_os_relatos(fd)
            if not relatos:
                return False
        except BlockingIOError:
            pass
        except OSError as exc:
            logger.info("bt_mic_hidraw_perdido", no=self.no.caminho, err=str(exc))
            return False
        agora = time.monotonic()
        falas = [raw for raw in relatos if raw[0] == INPUT_REPORT_BT and raw[1] & INPUT_FLAG_AUDIO]
        quadros = [quadro for raw in falas if (quadro := frame_opus_do_report(raw)) is not None]
        for atras, quadro in zip(range(len(quadros) - 1, -1, -1), quadros, strict=True):
            self._por_decodificar.append((agora - atras * MIC_QUADRO_S, quadro))
        if quadros:
            self._ultimo_audio = agora
        estados = [e for raw in relatos if (e := status_de_audio(raw)) is not None]
        do_controle: dict[str, bool] = {} if not estados else {
            "mudo": bool(estados[-1] & STATUS_MIC_MUDO),
            "fone_plugado": bool(estados[-1] & STATUS_FONE_PLUGADO),
        }
        if relatos:
            self._bump(
                quadros_audio=len(quadros),
                quadros_invalidos=len(falas) - len(quadros),
                quadros_input=len(estados),
                input_mudos=sum(bool(e & STATUS_MIC_MUDO) for e in estados),
                **do_controle,
            )
        if self._stats.mudo is not True:
            self._talvez_rearmar()
        return True

    def _dormir_sem_ouvinte(self, fd: int) -> bool:
        from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

        if self._source is not None:
            self._source.calar()
        marca = RETRATO.marca(O_QUE_MUDA_O_OUVINTE)
        palavra = self._vez_da_palavra

        def ainda() -> bool:
            return (not self._parar_evt.is_set() and palavra == self._vez_da_palavra
                    and not self._chega_alguem())

        if self._olhar_agora() is True or not ainda():
            return True
        prazo = GUARDA_SEM_OUVINTE_S if RETRATO.vivo else _OLHAR_NA_SOURCE_S
        limite = time.monotonic() + prazo
        while (falta := limite - time.monotonic()) > 0:
            if RETRATO.esperar(marca, falta, O_QUE_MUDA_O_OUVINTE, ainda) != marca:
                break
            if not ainda():
                break
        if self._parar_evt.is_set():
            return True
        self._ultimo_olhar_na_source = float("-inf")
        return self._esvaziar(fd)

    def _olhar_agora(self) -> bool | None:
        self._ultimo_olhar_na_source = float("-inf")
        return self._talvez_seguir_a_source()

    def _esvaziar(self, fd: int) -> bool:
        if self._dec is not None:
            self._dec.esquecer()
        for _ in range(_ESVAZIAR_NO_MAXIMO):
            try:
                if not prontos_para_ler([fd], 0):
                    return True
                relatos = self._ler_os_relatos(fd)
            except BlockingIOError:
                return True
            except OSError as exc:
                logger.info("bt_mic_hidraw_perdido", no=self.no.caminho, err=str(exc))
                return False
            if not relatos:
                return False
            for raw in relatos:
                if raw[0] != INPUT_REPORT_BT or len(raw) < 2 or not raw[1] & INPUT_FLAG_AUDIO:
                    self._processar(raw)
        return True

    def _processar(self, raw: bytes) -> bytes:
        if raw[0] != INPUT_REPORT_BT:
            return b""
        if raw[1] & INPUT_FLAG_AUDIO:
            quadro = frame_opus_do_report(raw)
            if quadro is None:
                self._bump(quadros_invalidos=1)
                return b""
            self._ultimo_audio = time.monotonic()
            dec = self._dec
            if dec is None:
                return b""
            pcm: bytes | None = dec.decodificar(quadro)
            if pcm is None:
                self._bump(quadros_invalidos=1)
                return b""
            self._bump(quadros_audio=1)
            return pcm
        status = status_de_audio(raw)
        if status is None:
            return b""
        mudo = bool(status & STATUS_MIC_MUDO)
        self._bump(
            quadros_input=1,
            input_mudos=1 if mudo else 0,
            mudo=mudo,
            fone_plugado=bool(status & STATUS_FONE_PLUGADO),
        )
        return b""

    def _talvez_seguir_a_source(self, agora: float | None = None) -> bool | None:
        source = self._source
        if source is None:
            return self._mic_pedido
        pedido_do_usuario = self._pedido_do_usuario
        if pedido_do_usuario is not None:
            self._pedir_mic(pedido_do_usuario)
            return self._mic_pedido
        if self._chega_alguem():
            self._ultimo_olhar_na_source = float("-inf")
            self._pedir_mic(True)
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

    def _chega_alguem(self) -> bool:
        from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

        return (self._pedido_do_usuario is None and RETRATO.chegou_alguem_em() is not None
                and RETRATO.vivo)

    def _pedir_mic(self, ligar: bool) -> None:
        if self._mic_pedido is ligar:
            return
        self._mic_pedido = ligar
        self._ultimo_audio = time.monotonic()
        self._escrever_pedido(ligar=ligar)

    def _talvez_rearmar(self) -> None:
        if self._mic_pedido is not True:
            return
        agora = time.monotonic()
        if agora - self._ultimo_audio < _REARME_S:
            return
        if agora - self._ultimo_rearme < _REARME_MIN_INTERVALO_S:
            return
        self._ultimo_rearme = agora
        self._ultimo_audio = agora
        self._escrever_pedido(ligar=True, linha="bt_mic_pedido_repetido")
        self._bump(rearmes=1)


    def _escrever_pedido(self, *, ligar: bool, linha: str = "bt_mic_pedido") -> bool:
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
        logger.info(linha, no=self.no.caminho, ligar=ligar, seq=self._seq)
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
        source = self._source
        if source is None or not self._canal_e_nosso:
            return False
        de_agora = descricao_do_microfone(self.no.uniq)
        no_ar = getattr(source, "descricao", "")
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
        do_novo = getattr(novo, "descricao", "")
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
        if self._source is None or not self._canal_e_nosso:
            return ""
        return str(getattr(self.no, "uniq", "") or "")


def _acordar_quem_dorme() -> None:
    from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

    RETRATO.acordar()


def _com(stats: EstatisticaMic, **campos: Any) -> EstatisticaMic:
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
    ...


_TITULAR_DA_LEASE = _TitularDaLease()


def _por_que_a_ponte_caiu(ponte: Any, no: NoDualSenseBT) -> str | None:
    terminou = getattr(ponte, "terminou_sozinha", None)
    if callable(terminou) and terminou():
        return "terminou"
    da_ponte = norm_mac(str(getattr(getattr(ponte, "no", None), "uniq", "") or ""))
    do_no = norm_mac(str(no.uniq or ""))
    if da_ponte and do_no and da_ponte != do_no:
        return "outro_controle"
    return None


class GerenciadorMicBluetooth:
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
        return self._acordar.wait(segundos)

    def parar(self) -> None:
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
                "processo do microfone virtual indisponível "
                "(pipewire ou libpipewire-module-pipe-tunnel.so ausente)"
            )
        return faltas


def diagnosticar() -> Diagnostico:
    tem_pactl = shutil.which("pactl") is not None
    pipe_source = False
    if tem_pactl:
        from hefesto_dualsense4unix.integrations import porta_do_som

        pipe_source = shutil.which("pipewire") is not None and porta_do_som.tem_modulo(
            f"{_MODULO_DO_FILHO}.so")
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


NOME_DO_MICROFONE_DO_CONTROLE = "Microfone"

_NUMERADOR_DE_ASSENTO: Callable[[str], int | None] | None = None


_OUVINTE_DO_MICROFONE: Callable[[str], bool] | None = None


def registrar_ouvinte_do_microfone(
    ouvinte: Callable[[str], bool] | None,
) -> Callable[[str], bool] | None:
    global _OUVINTE_DO_MICROFONE
    anterior = _OUVINTE_DO_MICROFONE
    _OUVINTE_DO_MICROFONE = ouvinte
    return anterior


def o_microfone_esta_no_ar(uniq: str) -> bool:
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
    global _NUMERADOR_DE_ASSENTO
    anterior = _NUMERADOR_DE_ASSENTO
    _NUMERADOR_DE_ASSENTO = numerador
    return anterior


def numero_do_assento(uniq: str) -> int | None:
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


def o_assento_ainda_vem(uniq: str) -> bool:
    return _NUMERADOR_DE_ASSENTO is not None and numero_do_assento(uniq) is None


def descricao_do_microfone(uniq: str) -> str:
    from hefesto_dualsense4unix.integrations.vestido_de_dualsense import rotulo_da_peca

    return rotulo_da_peca(NOME_DO_MICROFONE_DO_CONTROLE, uniq, numero_do_assento(uniq))


def numero_do_rotulo(rotulo: str) -> int | None:
    from hefesto_dualsense4unix.integrations.vestido_de_dualsense import (
        sem_o_nome_da_sony,
    )

    ultimo = sem_o_nome_da_sony(rotulo).rsplit(" ", 1)[-1]
    if not ultimo.isascii() or not ultimo.isdigit():
        return None
    numero = int(ultimo)
    return numero if numero > 0 else None


def rotulo_envelheceu(no_ar: str, de_agora: str) -> bool:
    de_agora = str(de_agora or "")
    if numero_do_rotulo(de_agora) is None:
        return False
    return str(no_ar or "") != de_agora


RECUO_PISO_S = 5.0

RECUO_TETO_S = 60.0


class RecuoDoPactl:
    def __init__(self, *, relogio: Callable[[], float] = time.monotonic) -> None:
        self._relogio = relogio
        self._lock = threading.Lock()
        self._espera_s = 0.0
        self._ate = 0.0
        self._mudo_desde: float | None = None
        self._recusas = 0

    @property
    def espera_s(self) -> float:
        with self._lock:
            return self._espera_s

    def estourou(
        self, *, comando: str, prazo_s: float, esperou_s: float, no_ar: int, fio: str
    ) -> None:
        with self._lock:
            if self._espera_s <= 0:
                self._espera_s = RECUO_PISO_S
            else:
                self._espera_s = min(RECUO_TETO_S, self._espera_s * 2)
            agora = self._relogio()
            self._ate = agora + self._espera_s
            if self._mudo_desde is None:
                self._mudo_desde = agora
            espera = self._espera_s
        logger.warning(
            "pactl_mudo", comando=comando, prazo_s=round(prazo_s, 2),
            esperou_s=round(esperou_s, 2), no_ar=no_ar, fio=fio, espera_s=espera)

    def respondeu(self) -> None:
        with self._lock:
            estava = self._espera_s > 0
            desde, recusas = self._mudo_desde, self._recusas
            mudo_por_s = self._relogio() - desde if desde is not None else 0.0
            self._limpar()
        if estava:
            logger.info("pactl_voltou", mudo_por_s=round(mudo_por_s, 2), recusou=recusas)

    def mudo(self) -> bool:
        with self._lock:
            mudo = self._relogio() < self._ate
            if mudo:
                self._recusas += 1
            return mudo

    def falta_s(self) -> float:
        with self._lock:
            return max(0.0, self._ate - self._relogio()) if self._ate else 0.0

    def perguntar(
        self, runner: Callable[[list[str]], str | None], argv: list[str]
    ) -> str | None:
        saida = runner(argv)
        if saida is not None:
            self.respondeu()
        return saida

    def _limpar(self) -> None:
        self._espera_s = 0.0
        self._ate = 0.0
        self._mudo_desde = None
        self._recusas = 0

    def zerar(self) -> None:
        with self._lock:
            self._limpar()


PACTL = RecuoDoPactl()


def pactl_mudo() -> bool:
    return PACTL.mudo()


def falta_do_recuo_do_pactl() -> float:
    return PACTL.falta_s()


def _com_recuo(
    runner: Callable[[list[str]], str | None],
) -> Callable[[list[str]], str | None]:

    def _perguntar(argv: list[str]) -> str | None:
        return PACTL.perguntar(runner, argv)

    return _perguntar


def _orfaos_se_o_pactl_responde(source: SourceVirtualPipeWire) -> list[str] | None:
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


@dataclass(frozen=True)
class ModuloDeCaptura:
    module_id: str
    nome: str
    fifo: str


def modulos_de_captura_da_casa(
    runner: Callable[[list[str]], str | None] | None = None,
) -> list[ModuloDeCaptura] | None:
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
    if not module_id or shutil.which("pactl") is None or pactl_mudo():
        return False
    return _com_recuo(runner or _rodar)(["pactl", "unload-module", module_id]) is not None


def _pelo_retrato(argv: list[str]) -> object:
    from hefesto_dualsense4unix.integrations import retrato_do_som

    return retrato_do_som.responder(argv)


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
    "SEM_MEMORIA",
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
    "conf_da_fonte",
    "descarregar_modulo",
    "descricao_do_microfone",
    "diagnosticar",
    "eh_report_de_audio",
    "filhos_orfaos",
    "frame_opus_do_report",
    "marca_do_aparelho",
    "modulos_de_captura_da_casa",
    "montar_pedido_de_mic",
    "nos_dualsense_bluetooth",
    "numero_do_assento",
    "numero_do_rotulo",
    "o_assento_ainda_vem",
    "o_microfone_esta_no_ar",
    "pactl_mudo",
    "propriedades_da_source",
    "registrar_numerador_de_assento",
    "registrar_ouvinte_do_microfone",
    "rotulo_envelheceu",
    "sem_memoria",
    "status_de_audio",
    "versao_libopus",
]
