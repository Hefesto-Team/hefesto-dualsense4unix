from __future__ import annotations

import colorsys
import csv
import os
import pathlib
import threading
import time
import unicodedata
from dataclasses import dataclass
from typing import Any, Protocol

from hefesto_dualsense4unix.core.controller import PALAVRA_DO_TRANSPORTE
from hefesto_dualsense4unix.core.numeros_da_sony import (
    PID_DUALSENSE,
    PID_DUALSENSE_EDGE,
    VENDOR_SONY,
)
from hefesto_dualsense4unix.integrations.usb_pai import RAIZ_HIDRAW
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.repo_files import encontrar_arquivo_do_repo
from hefesto_dualsense4unix.utils.texto_do_sysfs import ler_texto

logger = get_logger(__name__)
FEATURE_COMANDO = 0x80
FEATURE_RESPOSTA = 0x81

BASE_DO_SERIAL = 1
NUM_DO_SERIAL = 19

TAMANHO_DO_SERIAL = 17

FATIA_DA_COR = slice(4, 6)

MARCA_DE_RESPOSTA_BOA = 2

TAMANHO_DO_CRC = 4

SEMENTE_SET_FEATURE_BT = 0x53

TAMANHO_DO_FEATURE = 64

PARES_QUE_DESTROEM: dict[tuple[int, int], str] = {
    (1, 1): "RESETA o controle",
    (3, 2): "destrava a NVS para escrita",
    (12, 1): "GRAVA calibração de stick na memória não-volátil",
}

FAMILIA_DO_FIRMWARE = range(0xF0, 0xF8)

CAMINHO_DA_TABELA = "docs/data/cores-do-dualsense.csv"

TABELA_DAS_CORES = encontrar_arquivo_do_repo(CAMINHO_DA_TABELA) or (
    pathlib.Path(__file__).resolve().parents[3] / CAMINHO_DA_TABELA
)

_ZONAS_DO_TOM = ("casca_esq", "casca_dir")

MODELOS: dict[int, str] = {
    PID_DUALSENSE: "DualSense",
    PID_DUALSENSE_EDGE: "DualSense Edge",
}

MODELO_GENERICO = MODELOS[PID_DUALSENSE]

_GRAFIAS_DE_ANTES: dict[str, str] = {
    "spider-man 2": "Z2",
    "icon blue limited edition": "ZB",
    "ghost of yotei limited edition": "Z7",
}

FUNDO_DO_CARD = (0x28, 0x2A, 0x36)

RAZAO_DA_BORDA = 2.2

PASSOS_DA_MISTURA = 20

_BUS_USB = 0x0003
_BUS_BLUETOOTH = 0x0005

CABO = PALAVRA_DO_TRANSPORTE["usb"]
RADIO = PALAVRA_DO_TRANSPORTE["bt"]

_VID_SONY = VENDOR_SONY


class PedidoRecusadoError(Exception):
    ...


@dataclass(frozen=True)
class CorDoPlastico:
    codigo: str
    nome: str
    tom: str = ""
    id: str = ""
    nota_hz: int = 0


@dataclass(frozen=True)
class IdentidadeDeFabrica:
    serial: str | None = None
    cor: CorDoPlastico | None = None
    nao_pode: bool = False
    motivo: str = ""
    modelo: str | None = None

    @property
    def respondeu(self) -> bool:
        return self.serial is not None or self.cor is not None

    @property
    def definitiva(self) -> bool:
        return self.respondeu or self.nao_pode


@dataclass(frozen=True)
class AlvoDoControle:
    caminho: str
    transporte: str = CABO
    modelo: str = MODELO_GENERICO


class _Pedidor(Protocol):
    def __call__(self, caminho: str, pedido: bytes) -> bytes | None: ...


def ler_a_tabela(caminho: str | os.PathLike[str] | None = None) -> dict[str, CorDoPlastico]:
    alvo = pathlib.Path(caminho) if caminho is not None else TABELA_DAS_CORES
    try:
        texto = alvo.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as erro:
        logger.warning("cor_do_plastico_sem_tabela", caminho=str(alvo), erro=str(erro))
        return {}
    linhas = [ln for ln in texto.splitlines() if ln.strip() and not ln.startswith("#")]
    nomes: dict[str, tuple[str, str]] = {}
    tons: dict[str, dict[str, str]] = {}
    notas: dict[str, int] = {}
    for linha in csv.DictReader(linhas):
        codigo = (linha.get("codigo_da_cor") or "").strip().upper()
        if not codigo:
            continue
        nomes.setdefault(
            codigo, ((linha.get("id") or "").strip(), (linha.get("nome") or "").strip())
        )
        hexa = (linha.get("hex") or "").strip().lower()
        if hexa:
            tons.setdefault(codigo, {})[(linha.get("zona") or "").strip()] = hexa
        nota = (linha.get("nota_hz") or "").strip()
        if nota.isdigit():
            notas[codigo] = int(nota)
    tabela: dict[str, CorDoPlastico] = {}
    for codigo, (ident, nome) in nomes.items():
        zonas = tons.get(codigo, {})
        tom = next((zonas[z] for z in _ZONAS_DO_TOM if zonas.get(z)), "")
        tabela[codigo] = CorDoPlastico(
            codigo=codigo, nome=nome, tom=tom, id=ident, nota_hz=notas.get(codigo, 0))
    return tabela


TABELA: dict[str, CorDoPlastico] = ler_a_tabela()

NOMES_DE_FABRICA: dict[str, str] = {codigo: cor.nome for codigo, cor in TABELA.items()}

TONS: dict[str, str] = {codigo: cor.tom for codigo, cor in TABELA.items() if cor.tom}


def cor_do_codigo(codigo: str) -> CorDoPlastico | None:
    return TABELA.get((codigo or "").strip().upper())


def _sem_acento(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in decomposto if not unicodedata.combining(c)).casefold()


def cor_do_nome(nome: str) -> CorDoPlastico | None:
    procurado = _sem_acento((nome or "").strip())
    if not procurado:
        return None
    for cor in TABELA.values():
        if _sem_acento(cor.nome) == procurado:
            return cor
    antigo = _GRAFIAS_DE_ANTES.get(procurado)
    return TABELA.get(antigo) if antigo else None


def nome_do_aparelho(cor: CorDoPlastico | None, modelo: str | None = None) -> str:
    if cor is not None and cor.nome:
        return cor.nome
    return modelo or MODELO_GENERICO


def cor_do_serial(serial: str) -> CorDoPlastico | None:
    if len(serial or "") < FATIA_DA_COR.stop:
        return None
    return cor_do_codigo(serial[FATIA_DA_COR])


SATURACAO_NEUTRA = 0.15
VALOR_CLARO = 0.5

LUZ_BRANCA = (255, 255, 255)


def tom_da_luz(cor: CorDoPlastico | None) -> tuple[int, int, int] | None:
    if cor is None or not cor.tom:
        return None
    hexa = cor.tom.strip().lstrip("#")
    try:
        r, g, b = (int(hexa[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except ValueError:
        return None
    matiz, saturacao, valor = colorsys.rgb_to_hsv(r, g, b)
    if saturacao < SATURACAO_NEUTRA:
        return LUZ_BRANCA if valor >= VALOR_CLARO else None
    cheia = colorsys.hsv_to_rgb(matiz, 1.0, 1.0)
    return (round(cheia[0] * 255), round(cheia[1] * 255), round(cheia[2] * 255))


def tom_da_luz_do_nome(nome: str | None) -> tuple[int, int, int] | None:
    if not nome:
        return None
    return tom_da_luz(cor_do_nome(nome) or cor_do_codigo_por_id(nome))


def cor_do_codigo_por_id(ident: str) -> CorDoPlastico | None:
    procurado = (ident or "").strip().casefold()
    for cor in TABELA.values():
        if cor.id and cor.id.casefold() == procurado:
            return cor
    return None


def tom_para_a_borda(tom: str, *, minimo: float = RAZAO_DA_BORDA) -> str:
    from hefesto_dualsense4unix.utils.color_contrast import razao_contraste, rgb_para_hex

    bruto = (tom or "").strip().lstrip("#")
    if len(bruto) != 6:
        return ""
    try:
        rgb = (int(bruto[0:2], 16), int(bruto[2:4], 16), int(bruto[4:6], 16))
    except ValueError:
        return ""
    if razao_contraste(rgb, FUNDO_DO_CARD) >= minimo:
        return rgb_para_hex(rgb)
    for passo in range(1, PASSOS_DA_MISTURA + 1):
        parte = passo / PASSOS_DA_MISTURA
        misto = (
            round(rgb[0] + (255 - rgb[0]) * parte),
            round(rgb[1] + (255 - rgb[1]) * parte),
            round(rgb[2] + (255 - rgb[2]) * parte),
        )
        if razao_contraste(misto, FUNDO_DO_CARD) >= minimo:
            return rgb_para_hex(misto)
    return rgb_para_hex((255, 255, 255))


def montar_pedido(tamanho: int = TAMANHO_DO_FEATURE) -> bytes:
    buffer = bytearray(max(3, tamanho))
    buffer[0] = FEATURE_COMANDO
    buffer[1] = BASE_DO_SERIAL
    buffer[2] = NUM_DO_SERIAL
    return bytes(buffer)


def crc_do_pedido(comando: bytes) -> int:
    from hefesto_dualsense4unix.core.ds_output_report import bt_crc32

    return bt_crc32(comando, seed=SEMENTE_SET_FEATURE_BT)


def envelope_de_radio(pedido: bytes) -> bytes:
    if len(pedido) < 3 + TAMANHO_DO_CRC:
        raise PedidoRecusadoError(
            f"pedido curto demais para levar assinatura: {len(pedido)} bytes"
        )
    envelope = bytearray(pedido)
    corte = len(envelope) - TAMANHO_DO_CRC
    envelope[corte:] = crc_do_pedido(bytes(envelope[:corte])).to_bytes(4, "little")
    return bytes(envelope)


def conferir_pedido(buffer: bytes) -> None:
    if buffer and buffer[0] in FAMILIA_DO_FIRMWARE:
        raise PedidoRecusadoError(
            f"0x{buffer[0]:02x} está na família do FIRMWARE (0xf0-0xf7): ler, nunca escrever"
        )
    if len(buffer) < 3:
        raise PedidoRecusadoError(f"pedido curto demais: {len(buffer)} bytes")
    if buffer[0] != FEATURE_COMANDO:
        raise PedidoRecusadoError(
            f"byte 0 é 0x{buffer[0]:02x}, tinha de ser 0x{FEATURE_COMANDO:02x}"
        )
    if (buffer[1], buffer[2]) in PARES_QUE_DESTROEM:
        raise PedidoRecusadoError(
            f"o par ({buffer[1]}, {buffer[2]}) {PARES_QUE_DESTROEM[(buffer[1], buffer[2])]}"
        )
    if buffer[1] != BASE_DO_SERIAL or buffer[2] != NUM_DO_SERIAL:
        raise PedidoRecusadoError(
            f"o par ({buffer[1]}, {buffer[2]}) não é o do serial "
            f"({BASE_DO_SERIAL}, {NUM_DO_SERIAL})"
        )
    assinado = len(buffer) >= 3 + TAMANHO_DO_CRC and any(buffer[-TAMANHO_DO_CRC:])
    corte = len(buffer) - TAMANHO_DO_CRC if assinado else len(buffer)
    sujos = [i for i, valor in enumerate(buffer[3:corte], start=3) if valor]
    if sujos:
        raise PedidoRecusadoError(
            f"bytes que tinham de estar zerados vieram sujos: {sujos[:8]}"
        )
    if not assinado:
        return
    esperado = crc_do_pedido(bytes(buffer[:corte]))
    veio = int.from_bytes(buffer[corte:], "little")
    if veio != esperado:
        raise PedidoRecusadoError(
            f"a assinatura do rádio não confere: veio 0x{veio:08x}, "
            f"recalculada 0x{esperado:08x} (semente 0x{SEMENTE_SET_FEATURE_BT:02x})"
        )


def serial_de(dados: bytes) -> str | None:
    if len(dados) < 4 + TAMANHO_DO_SERIAL:
        return None
    if dados[1] != BASE_DO_SERIAL or dados[2] != NUM_DO_SERIAL:
        return None
    if dados[3] != MARCA_DE_RESPOSTA_BOA:
        return None
    return dados[4 : 4 + TAMANHO_DO_SERIAL].decode("ascii", errors="replace")


def decodificar(dados: bytes) -> CorDoPlastico | None:
    serial = serial_de(dados)
    if serial is None:
        return None
    return cor_do_serial(serial)


def _campos_do_uevent(texto: str) -> dict[str, str]:
    campos: dict[str, str] = {}
    for linha in texto.splitlines():
        chave, separador, valor = linha.partition("=")
        if separador:
            campos[chave.strip()] = valor.strip()
    return campos


def _do_hid_id(hid_id: str) -> tuple[int, int] | None:
    partes = hid_id.split(":")
    if len(partes) != 3:
        return None
    try:
        barramento, vendor, product = (int(parte, 16) for parte in partes)
    except ValueError:
        return None
    if vendor != _VID_SONY or product not in MODELOS:
        return None
    return barramento, product


def _transporte_do_dualsense(hid_id: str) -> str | None:
    achado = _do_hid_id(hid_id)
    if achado is None:
        return None
    if achado[0] == _BUS_USB:
        return CABO
    if achado[0] == _BUS_BLUETOOTH:
        return RADIO
    return None


def _e_o_nosso_vpad(campos: dict[str, str], pai: str, barramento: int) -> bool:
    from hefesto_dualsense4unix.broker.hidraw_broker import (
        _e_o_nosso_vpad as regra_do_broker,
    )

    return bool(regra_do_broker(campos, pai, barramento))


def alvo_do_controle(
    uniq: str,
    *,
    raiz: str = RAIZ_HIDRAW,
    listar: Any = os.listdir,
    ler: Any = None,
    resolver: Any = None,
) -> AlvoDoControle | None:
    procurado = (uniq or "").replace(":", "").strip().lower()
    if not procurado:
        return None
    leitor = ler if ler is not None else ler_texto
    if resolver is None:
        resolver = os.path.realpath if ler is None else (lambda caminho: caminho)
    try:
        nos = sorted(listar(raiz))
    except OSError:
        return None
    for no in nos:
        if not no.startswith("hidraw"):
            continue
        campos = _campos_do_uevent(leitor(os.path.join(raiz, no, "device", "uevent")))
        if not campos:
            continue
        endereco = campos.get("HID_UNIQ", "").replace(":", "").strip().lower()
        if endereco != procurado:
            continue
        achado = _do_hid_id(campos.get("HID_ID", ""))
        transporte = _transporte_do_dualsense(campos.get("HID_ID", ""))
        if achado is None or transporte is None:
            return None
        if _e_o_nosso_vpad(campos, str(resolver(os.path.join(raiz, no, "device"))), achado[0]):
            return None
        return AlvoDoControle(
            caminho=f"/dev/{no}", transporte=transporte, modelo=MODELOS[achado[1]]
        )
    return None


def _perguntar_ao_hidraw(
    caminho: str,
    pedido: bytes,
    *,
    abrir: Any = None,
    ioctl: Any = None,
) -> bytes | None:
    import array
    import fcntl

    from hefesto_dualsense4unix.integrations.hidraw_broker_client import abrir_hidraw

    conferir_pedido(pedido)
    tamanho = len(pedido)
    porta = abrir if abrir is not None else abrir_hidraw
    disparar = ioctl if ioctl is not None else fcntl.ioctl
    try:
        no = porta(caminho, escrita=True)
    except OSError as erro:
        logger.info("cor_do_plastico_sem_acesso", caminho=caminho, erro=str(erro))
        return None
    try:
        saida = array.array("B", pedido)
        disparar(no.fd, _hidiocsfeature(tamanho), saida, True)
        entrada = array.array("B", [0] * tamanho)
        entrada[0] = FEATURE_RESPOSTA
        lidos = disparar(no.fd, _hidiocgfeature(tamanho), entrada, True)
    except OSError as erro:
        logger.info(
            "cor_do_plastico_ioctl_falhou",
            caminho=caminho,
            porta=no.porta,
            erro=str(erro),
        )
        return None
    finally:
        no.fechar()
    if lidos <= 0:
        return None
    resposta = bytes(entrada[:lidos])
    if resposta[0] != FEATURE_RESPOSTA:
        return None
    return resposta


_IOC_ESCRITA_E_LEITURA = 3
_IOC_TIPO_HID = ord("H")
_IOC_NR_GETFEATURE = 0x07
_IOC_NR_SETFEATURE = 0x06


def _hidiocgfeature(tamanho: int) -> int:
    return (
        (_IOC_ESCRITA_E_LEITURA << 30)
        | (tamanho << 16)
        | (_IOC_TIPO_HID << 8)
        | _IOC_NR_GETFEATURE
    )


def _hidiocsfeature(tamanho: int) -> int:
    return (
        (_IOC_ESCRITA_E_LEITURA << 30)
        | (tamanho << 16)
        | (_IOC_TIPO_HID << 8)
        | _IOC_NR_SETFEATURE
    )


def ler_identidade_pelo_cabo(
    uniq: str,
    *,
    raiz: str = RAIZ_HIDRAW,
    listar: Any = os.listdir,
    ler: Any = None,
    perguntar: _Pedidor | None = None,
    resolver: Any = None,
) -> IdentidadeDeFabrica:
    alvo = alvo_do_controle(uniq, raiz=raiz, listar=listar, ler=ler, resolver=resolver)
    if alvo is None:
        return IdentidadeDeFabrica(motivo="nenhum DualSense físico com este endereço")
    pedido = montar_pedido()
    if alvo.transporte == RADIO:
        pedido = envelope_de_radio(pedido)
    conversa = perguntar if perguntar is not None else _perguntar_ao_hidraw
    try:
        resposta = conversa(alvo.caminho, pedido)
    except PedidoRecusadoError:
        logger.warning(
            "cor_do_plastico_pedido_recusado",
            caminho=alvo.caminho,
            transporte=alvo.transporte,
        )
        return IdentidadeDeFabrica(
            nao_pode=True, motivo="a trava recusou o pedido", modelo=alvo.modelo
        )
    except Exception as erro:
        logger.debug(
            "cor_do_plastico_falhou",
            caminho=alvo.caminho,
            transporte=alvo.transporte,
            erro=str(erro),
        )
        return IdentidadeDeFabrica(
            motivo=f"a conversa levantou {type(erro).__name__}", modelo=alvo.modelo
        )
    if not resposta:
        return IdentidadeDeFabrica(motivo="o aparelho não respondeu", modelo=alvo.modelo)
    serial = serial_de(resposta)
    if serial is None:
        return IdentidadeDeFabrica(
            motivo="a resposta veio sem o eco do pedido", modelo=alvo.modelo
        )
    return IdentidadeDeFabrica(serial=serial, cor=cor_do_serial(serial), modelo=alvo.modelo)


def ler_pelo_cabo(
    uniq: str,
    *,
    raiz: str = RAIZ_HIDRAW,
    listar: Any = os.listdir,
    ler: Any = None,
    perguntar: _Pedidor | None = None,
    resolver: Any = None,
) -> CorDoPlastico | None:
    return ler_identidade_pelo_cabo(
        uniq, raiz=raiz, listar=listar, ler=ler, perguntar=perguntar, resolver=resolver
    ).cor


RECUO_DA_NOVA_TENTATIVA: tuple[float, ...] = (5.0, 30.0, 120.0)


class AgendaDaPergunta:
    def __init__(
        self,
        *,
        recuo: tuple[float, ...] = RECUO_DA_NOVA_TENTATIVA,
        relogio: Any = time.monotonic,
    ) -> None:
        self._recuo = tuple(recuo)
        self._relogio = relogio
        self._trava = threading.Lock()
        self._em_voo: set[str] = set()
        self._fechados: set[str] = set()
        self._falhas: dict[str, int] = {}
        self._proxima: dict[str, float] = {}
        self._ultima: dict[str, float] = {}

    def reservar(self, uniq: str) -> bool:
        if not uniq:
            return False
        with self._trava:
            if uniq in self._em_voo or uniq in self._fechados:
                return False
            agora = self._relogio()
            quando = self._proxima.get(uniq)
            if quando is not None and agora < quando:
                return False
            ultima = self._ultima.get(uniq)
            if ultima is not None and self._recuo and agora - ultima < self._recuo[0]:
                return False
            self._em_voo.add(uniq)
            self._ultima[uniq] = agora
            return True

    def registrar(self, uniq: str, achado: IdentidadeDeFabrica) -> None:
        with self._trava:
            self._em_voo.discard(uniq)
            if achado.definitiva:
                self._fechar_travado(uniq)
                return
            falhas = self._falhas.get(uniq, 0) + 1
            self._falhas[uniq] = falhas
            if falhas > len(self._recuo):
                self._fechar_travado(uniq)
                desistiu, espera = True, None
            else:
                espera = self._recuo[falhas - 1]
                self._proxima[uniq] = self._relogio() + espera
                desistiu = False
        logger.info(
            "identidade_de_fabrica_falhou",
            uniq=uniq,
            motivo=achado.motivo,
            falhas=falhas,
            desistiu=desistiu,
            proxima_em_s=espera,
        )

    def fechar(self, uniq: str) -> None:
        with self._trava:
            self._fechar_travado(uniq)

    def esquecer_ausentes(self, vivos: set[str]) -> None:
        with self._trava:
            for uniq in list(self._fechados | set(self._falhas)):
                if uniq not in vivos:
                    self._fechados.discard(uniq)
                    self._falhas.pop(uniq, None)
                    self._proxima.pop(uniq, None)

    def _fechar_travado(self, uniq: str) -> None:
        self._fechados.add(uniq)
        self._falhas.pop(uniq, None)
        self._proxima.pop(uniq, None)
