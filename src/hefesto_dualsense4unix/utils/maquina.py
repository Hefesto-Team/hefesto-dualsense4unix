from __future__ import annotations

import contextlib
import errno
import json
import os
import re
import threading
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any, Final, Literal, NamedTuple

from filelock import FileLock
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializationInfo,
    SerializerFunctionWrapHandler,
    ValidationError,
    computed_field,
    field_validator,
    model_serializer,
    model_validator,
)

from hefesto_dualsense4unix.profiles.schema import (
    ControllerOverrides,
    LedsConfig,
    ModoDaAba,
    Profile,
    ProfileAnalogicosConfig,
    ProfileAtivacaoConfig,
    ProfileCursorConfig,
    ProfileModeConfig,
    ProfileMouseConfig,
    ProfileSpeakerConfig,
    RumbleConfig,
    TriggersConfig,
)
from hefesto_dualsense4unix.profiles.slug import slugify
from hefesto_dualsense4unix.utils.escrita_inteira import (
    PedidoQueGrava,
    anotar_a_falha,
    escrever_inteiro,
    gravar_sem_parar_o_laco,
    no_fio_do_laco,
    quem_pede,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.lugar import (
    FORMA_DO_CAMINHO,
    FORMA_DO_NO,
    barramentos_que_trocaram,
    caminho_do_lado_20,
    lugar_reapontado,
    no_do_caminho,
    no_no_barramento,
    reconhecer_os_controladores,
)
from hefesto_dualsense4unix.utils.lugar import caminho_do_no as caminho_do_no
from hefesto_dualsense4unix.utils.lugar import caminhos_do_lugar as caminhos_do_lugar
from hefesto_dualsense4unix.utils.lugar import lugar_de as lugar_de
from hefesto_dualsense4unix.utils.lugar import lugar_do_caminho as lugar_do_caminho
from hefesto_dualsense4unix.utils.lugar import lugar_do_no as lugar_do_no
from hefesto_dualsense4unix.utils.lugar import partes_do_lugar as partes_do_lugar
from hefesto_dualsense4unix.utils.rotulo_da_entrada import (
    FRASE_DO_NOME_COMPRIDO,
    MAXIMO_DO_NOME_DA_ENTRADA,
    nome_que_vale,
)

logger = get_logger(__name__)

_MAQUINA_FILE = "maquina.json"

_MAQUINA_INVALIDO_SUFIXO = ".invalido"

_SUFIXO_DO_ILEGIVEL = ".ilegivel-"

MAQUINA_SCHEMA_VERSION = 1

VERSION_FIELD = "version"

MAQUINA_FILE_LOCK = threading.Lock()

MAQUINA_AVISO_LOCK = threading.Lock()

PLACA_FIELD = "placa"

SECOES_DESTE_COMPUTADOR: Final = ("mapa", "mesa", "adaptadores")

RAIZ_DO_SYS_ENV: Final = "HEFESTO_RAIZ_DO_SYS"

_SUFIXO_DE_OUTRA_PLACA = ".de-outra-placa"

_SUFIXO_DA_GUARDA_DEVOLVIDA = ".devolvida"

_SUFIXO_DA_GUARDA_APOSENTADA = ".aposentada"

CONTROLADORES_USB_FIELD: Final = "controladores_usb"

BARRAMENTOS_USB_FIELD: Final = "barramentos_usb"

_CAMPOS_DO_USB_DAQUI: Final = (CONTROLADORES_USB_FIELD, BARRAMENTOS_USB_FIELD)

_CLASSE_DO_CONTROLADOR_USB = "0x0c03"

_PLACAS_LIDAS: dict[str, dict[str, Any] | None] = {}

_FAMILIAS_LIDAS: dict[str, tuple[tuple[str, ...], dict[str, str]]] = {}

_CHAVE_DE_CONTROLE = re.compile(r"^[0-9a-f]{12}$")

_OCTETO_SINTETIZADO = "02"

_CHAVE_DE_RADIO = re.compile(r"^[0-9a-f]{4}:[0-9a-f]{4}$")

_CAMINHO_DE_BARRAMENTO = FORMA_DO_CAMINHO

_NUMERO_DE_ENTRADA = re.compile(r"^[0-9]{1,3}[a-z]?$")

_MAXIMO_DE_FACES = 8
_MAXIMO_DE_ENTRADAS = 64
_MAXIMO_DE_APARELHOS = 256

_NO_DE_ENTRADA = FORMA_DO_NO

_MAXIMO_DE_NOS_POR_ENTRADA = 4

_CHAVE_DE_ORDEM = re.compile(r"^[a-z][a-z0-9_]{0,63}$")

_DATA_ISO = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")

_MAXIMO_DO_ARRANJO = 256

_DOZE_HEX = re.compile(r"[0-9a-fA-F]{12}")

_SLUG_DO_PERFIL = re.compile(r"^[a-z0-9_]{1,128}$")


TIPOS_DE_RADIO: tuple[tuple[str, str], ...] = (
    ("wifi", "Wi-Fi"), ("teclado", "Teclado"), ("mouse", "Mouse"), ("controle", "Controle"),
    ("volante", "Volante"), ("fone", "Fone"), ("caixa_de_som", "Caixa de som"),
    ("microfone", "Microfone"), ("webcam", "Webcam"), ("receptor", "Receptor 2.4G"),
    ("celular", "Celular"), ("relogio", "Relógio"), ("balanca", "Balança"),
    ("pulseira", "Pulseira"), ("pessoal", "Pessoal"), ("outro", "Outro aparelho"),
)
RESPOSTA_NAO_SEI: tuple[str, str] = ("nao_sei", "Não sei")

LUGARES_DE_FABRICA: Final[dict[str, str]] = {
    "frente": "Frente do gabinete",
    "atras": "Atrás do gabinete",
    "topo": "Topo do gabinete",
    "lateral": "Lateral do gabinete",
    "hub": "Num hub ou extensão",
    "monitor": "No monitor",
    "escrivaninha": "Na escrivaninha",
    "outro": "Outro lugar",
}
ID_DO_LUGAR_DE_FABRICA: Final[dict[str, str]] = {
    nome: ident for ident, nome in LUGARES_DE_FABRICA.items()
}
CAMPO_DO_ID_DA_FACE: Final = "id"


class RadioDeclarado(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tipo: (
        Literal[
            "wifi", "teclado", "mouse", "controle", "volante", "fone", "caixa_de_som",
            "microfone", "webcam", "receptor", "celular", "relogio", "balanca", "pulseira",
            "pessoal", "outro",
        ]
        | None
    ) = None
    apelido: str | None = None
    banda: list[int] | None = None
    banda_em: str = ""

    @field_validator("banda")
    @classmethod
    def _banda_dentro_da_regua(cls, valor: list[int] | None) -> list[int] | None:
        if valor is None:
            return None
        if len(valor) != 2 or not 0 <= valor[0] < valor[1] <= 79:
            raise ValueError("banda é [ini, fim) dentro dos 79 canais")
        return valor

    @field_validator("banda_em")
    @classmethod
    def _banda_em_so_a_data(cls, valor: str) -> str:
        if valor and not _DATA_ISO.match(valor):
            raise ValueError(f"data {valor!r} não é AAAA-MM-DD")
        return valor


class OrdemDispensada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quando: str = ""
    arranjo: str = ""

    @field_validator("quando")
    @classmethod
    def _so_a_data(cls, valor: str) -> str:
        if valor and not _DATA_ISO.match(valor):
            raise ValueError(f"data {valor!r} não é AAAA-MM-DD")
        return valor

    @field_validator("arranjo")
    @classmethod
    def _assinatura_sem_identidade(cls, valor: str) -> str:
        if len(valor) > _MAXIMO_DO_ARRANJO:
            raise ValueError("assinatura de arranjo longa demais")
        if _DOZE_HEX.search(valor):
            raise ValueError(
                "assinatura de arranjo com cara de serial ou endereço"
            )
        return valor


class MesaDeclarada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    altura_da_antena: Literal["acima", "abaixo"] | None = None
    linha_de_visada: Literal["livre", "com_gente"] | None = None
    radios: dict[str, RadioDeclarado] = Field(default_factory=dict)
    ordens_dispensadas: dict[str, OrdemDispensada] = Field(default_factory=dict)

    @field_validator("ordens_dispensadas")
    @classmethod
    def _chave_de_ordem_e_o_slug_da_regra(
        cls, valor: dict[str, OrdemDispensada]
    ) -> dict[str, OrdemDispensada]:
        for chave in valor:
            if not _CHAVE_DE_ORDEM.match(chave):
                raise ValueError(
                    f"chave de ordem {chave!r} não é o slug de uma regra "
                    "(minúsculas ASCII e sublinhado)"
                )
        return valor

    @field_validator("radios")
    @classmethod
    def _chave_de_radio_e_vid_pid(
        cls, valor: dict[str, RadioDeclarado]
    ) -> dict[str, RadioDeclarado]:
        for chave in valor:
            if not _CHAVE_DE_RADIO.match(chave):
                raise ValueError(
                    f"chave de rádio {chave!r} não é 'vid:pid' em hex minúsculo"
                )
        return valor


class FaceDeclarada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: str = ""
    portas: list[str] = Field(default_factory=list)
    perto: bool = False
    alto: bool = False

    @model_validator(mode="before")
    @classmethod
    def _o_identificador_da_o_nome_que_falta(cls, valor: Any) -> Any:
        if not isinstance(valor, Mapping) or CAMPO_DO_ID_DA_FACE not in valor:
            return valor
        corpo = {campo: dado for campo, dado in valor.items() if campo != CAMPO_DO_ID_DA_FACE}
        ident = valor[CAMPO_DO_ID_DA_FACE]
        if not corpo.get("nome") and isinstance(ident, str) and ident in LUGARES_DE_FABRICA:
            corpo["nome"] = LUGARES_DE_FABRICA[ident]
        return corpo

    @field_validator("portas")
    @classmethod
    def _numeros_de_entrada(cls, valor: list[str]) -> list[str]:
        for numero in valor:
            if not _NUMERO_DE_ENTRADA.match(numero):
                raise ValueError(
                    f"número de entrada {numero!r} não é até três dígitos com "
                    "uma letra opcional"
                )
        return valor


class PortaDeclarada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lugar: str | None = None
    filha_de: str | None = None
    nos: list[str] = Field(default_factory=list)
    liga: Literal["hub"] | None = None
    extensor: bool | None = None
    usb: Literal[2, 3] | None = None
    nome: str | None = None
    sem_resposta: Literal[True] | None = Field(
        default=None,
        description=(
            "A entrada que quem usa anotou e que nunca respondeu: número, nome e face, "
            "sem lugar nem nós. A ausência é «respondeu»; a primeira medida de verdade, com "
            "o mesmo nome, adota o número e apaga o sinal."
        ),
    )

    @model_validator(mode="before")
    @classmethod
    def _o_extensor_de_antes_e_a_chave(cls, valor: Any) -> Any:
        if not isinstance(valor, Mapping) or valor.get("liga") != "extensor":
            return valor
        corpo = dict(valor)
        corpo["liga"] = None
        corpo["extensor"] = True
        return corpo

    @model_validator(mode="before")
    @classmethod
    def _o_caminho_vira_o_buraco(cls, valor: Any) -> Any:
        if not isinstance(valor, Mapping) or "caminho" not in valor:
            return valor
        corpo = dict(valor)
        caminho = corpo.pop("caminho")
        nos = corpo.get("nos")
        nos = list(nos) if isinstance(nos, list) else []
        if caminho is None:
            corpo["nos"] = []
            return corpo
        if not isinstance(caminho, str) or not _CAMINHO_DE_BARRAMENTO.match(caminho):
            raise ValueError(
                f"caminho {caminho!r} não é o nome do kernel "
                "('3-1.1.4': barramento, traço, e a cadeia de portas)"
            )
        no = no_do_caminho(caminho)
        if no in nos or caminho == caminho_do_lado_20(nos):
            return corpo
        corpo["nos"] = [no]
        corpo["lugar"] = None
        return corpo

    @computed_field  # type: ignore[prop-decorator]
    @property
    def caminho(self) -> str | None:
        return caminho_da_porta(self) or None

    @field_validator("lugar")
    @classmethod
    def _lugar_e_o_do_metal(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        partes = partes_do_lugar(valor)
        if partes is None or not partes[1]:
            raise ValueError(
                f"lugar {valor!r} não é o de uma entrada na grafia do ID_PATH do "
                "udev (o controlador PCI e as portas: utils/lugar.FORMA_DO_LUGAR)"
            )
        return valor

    @field_validator("filha_de")
    @classmethod
    def _filha_de_e_numero_de_entrada(cls, valor: str | None) -> str | None:
        if valor is not None and not _NUMERO_DE_ENTRADA.match(valor):
            raise ValueError(
                f"número de entrada {valor!r} não é até três dígitos com uma "
                "letra opcional"
            )
        return valor

    @field_validator("nome")
    @classmethod
    def _nome_aparado(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        limpo = valor.strip()
        if not limpo:
            return None
        if len(limpo) > MAXIMO_DO_NOME_DA_ENTRADA:
            raise ValueError(f"{FRASE_DO_NOME_COMPRIDO} ({len(limpo)} caracteres)")
        return limpo

    @field_validator("nos")
    @classmethod
    def _nos_sao_nomes_de_kernel(cls, valor: list[str]) -> list[str]:
        if len(valor) > _MAXIMO_DE_NOS_POR_ENTRADA:
            raise ValueError(
                f"{len(valor)} nós numa entrada só, e o teto é "
                f"{_MAXIMO_DE_NOS_POR_ENTRADA}"
            )
        for no in valor:
            if not _NO_DE_ENTRADA.match(no):
                raise ValueError(
                    f"nó de entrada {no!r} não é o nome do kernel "
                    "('usb1-port5' ou '3-1-port2': o hub, traço, 'port' e o "
                    "número)"
                )
        if len(set(valor)) != len(valor):
            raise ValueError(f"nó repetido na mesma entrada: {valor!r}")
        return valor


CALCULADOS_DA_ENTRADA: frozenset[str] = frozenset(PortaDeclarada.model_computed_fields)

_SEM_OS_CALCULADOS: dict[str, Any] = {
    "mapa": {"portas": {"__all__": set(CALCULADOS_DA_ENTRADA)}}
}


class MapaDaMesa(BaseModel):
    model_config = ConfigDict(extra="forbid")

    faces: list[FaceDeclarada] = Field(default_factory=list)
    portas: dict[str, PortaDeclarada] = Field(default_factory=dict)
    fora: list[str] = Field(default_factory=list)

    @field_validator("faces")
    @classmethod
    def _teto_de_faces(cls, valor: list[FaceDeclarada]) -> list[FaceDeclarada]:
        if len(valor) > _MAXIMO_DE_FACES:
            raise ValueError(
                f"{len(valor)} faces declaradas, e o teto é {_MAXIMO_DE_FACES}"
            )
        return valor

    @field_validator("portas")
    @classmethod
    def _chave_e_numero_de_entrada(
        cls, valor: dict[str, PortaDeclarada]
    ) -> dict[str, PortaDeclarada]:
        for chave in valor:
            if not _NUMERO_DE_ENTRADA.match(chave):
                raise ValueError(
                    f"número de entrada {chave!r} não é até três dígitos com "
                    "uma letra opcional"
                )
        return valor

    @field_validator("fora")
    @classmethod
    def _fora_sao_lugares_de_entrada(cls, valor: list[str]) -> list[str]:
        vistos: list[str] = []
        for lugar in valor:
            partes = partes_do_lugar(lugar)
            if partes is None or not partes[1]:
                raise ValueError(
                    f"lugar {lugar!r} não é o de uma entrada na grafia do ID_PATH "
                    "do udev (utils/lugar.FORMA_DO_LUGAR)"
                )
            if lugar not in vistos:
                vistos.append(lugar)
        if len(vistos) > _MAXIMO_DE_ENTRADAS:
            raise ValueError(
                f"{len(vistos)} lugares fora de alcance, e o teto é {_MAXIMO_DE_ENTRADAS}"
            )
        return vistos

    @model_validator(mode="after")
    def _teto_de_entradas(self) -> MapaDaMesa:
        numeros = {numero for face in self.faces for numero in face.portas}
        numeros.update(self.portas)
        if len(numeros) > _MAXIMO_DE_ENTRADAS:
            raise ValueError(
                f"{len(numeros)} entradas declaradas, e o teto é "
                f"{_MAXIMO_DE_ENTRADAS}"
            )
        return self


_TETO_DA_ORDEM_DOS_ADAPTADORES = 63


class AdaptadorDeclarado(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: str | None = None
    ordem: int | None = Field(default=None, ge=0, le=_TETO_DA_ORDEM_DOS_ADAPTADORES)


TIPOS_DO_APARELHO = (
    "controle", "fone", "caixa", "teclado", "mouse", "celular", "relogio", "acessorio", "outro",
)


class AparelhoDeclarado(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tipo: Literal[
        "controle", "fone", "caixa", "teclado", "mouse", "celular", "relogio", "acessorio",
        "outro",
    ] | None = None


_CHAVE_DO_ACIONADOR = re.compile(r"^[0-9a-f]{4}:[0-9a-f]{4}:[0-9a-f]{8}$")
_MAXIMO_DE_ACIONADORES = 16
_MAXIMO_DE_TECLAS = 64
_TECLA_MAXIMA_DO_KERNEL = 0x2FF
_CODIGO_DA_TECLA = re.compile(r"^[0-9]{1,3}$")
_MAXIMO_DO_NOME_DO_ACIONADOR = 128


def chave_do_acionador(vendor: object, product: object, nome: object, fisico: object) -> str:
    import hashlib

    def _hex4(valor: object) -> str:
        texto = str(valor or "").strip().lower().removeprefix("0x")
        try:
            return f"{int(texto, 16) & 0xFFFF:04x}" if texto else "0000"
        except ValueError:
            return "0000"

    resumo = hashlib.sha1(f"{nome or ''}\0{fisico or ''}".encode(),
                          usedforsecurity=False).hexdigest()[:8]
    return f"{_hex4(vendor)}:{_hex4(product)}:{resumo}"


RAIZ_DAS_ENTRADAS = "/sys/class/input"


class AparelhoDeEntrada(NamedTuple):
    evento: str
    nome: str
    fisico: str
    vendor: str
    product: str

    @property
    def chave(self) -> str:
        return chave_do_acionador(self.vendor, self.product, self.nome, self.fisico)


def _ler_do_sys(caminho: Any) -> str:
    try:
        return str(caminho.read_text(encoding="utf-8", errors="replace")).strip()
    except OSError:
        return ""


FRASE_SEM_PERMISSAO_DE_LER: Final = (
    "o sistema não deixa ler este aparelho, nem pelo serviço do Hefesto: "
    "rode «hefesto-dualsense4unix doctor» para ver o que falta")
FRASE_O_APARELHO_NAO_ABRE: Final = (
    "este aparelho não abre agora: confira se ele continua ligado e tente de novo")

FRASE_O_APARELHO_NAO_FOI_AUTORIZADO: Final = (
    "este aparelho ainda não foi autorizado: «Esperar a próxima tecla» pede a senha de "
    "administrador uma vez")
FRASE_FALTA_O_POLKIT: Final = "Falta o polkit para autorizar este aparelho"
FRASE_A_SENHA_NAO_VEIO: Final = (
    "o aparelho não foi autorizado: a senha de administrador não foi dada")
RECUSA_DE_QUEM_NAO_FOI_AUTORIZADO = "reject_nao_autorizado"
AJUDANTES_DO_ACIONADOR: Final = (
    "/usr/local/lib/hefesto-dualsense4unix/acionador-raiz",
    "/usr/lib/hefesto-dualsense4unix/acionador-raiz",
)
AJUDANTE_DO_ACIONADOR: Final = AJUDANTES_DO_ACIONADOR[0]
_PRAZO_DA_SENHA_S = 300.0

_PRAZO_DO_BROKER_DO_ACIONADOR_S = 0.5


class SemPermissaoDeLerError(PermissionError):
    def __str__(self) -> str:
        return FRASE_SEM_PERMISSAO_DE_LER


class AparelhoNaoAbreError(OSError):
    def __str__(self) -> str:
        return FRASE_O_APARELHO_NAO_ABRE


class AcionadorNaoAutorizadoError(SemPermissaoDeLerError):
    def __str__(self) -> str:
        return FRASE_O_APARELHO_NAO_FOI_AUTORIZADO


def autorizar_o_acionador(
    chave: str, teclas: Iterable[int] | None = None, *, pkexec: str | None = None,
    ajudante: str | None = None, rodar: Callable[..., Any] | None = None,
) -> str | None:
    import shutil
    import subprocess

    codigos = None if teclas is None else sorted({int(t) for t in teclas})
    if _CHAVE_DO_ACIONADOR.match(chave) is None or (
            codigos is not None and (
                not codigos or len(codigos) > _MAXIMO_DE_TECLAS
                or not all(0 <= c <= _TECLA_MAXIMA_DO_KERNEL for c in codigos))):
        return FRASE_O_APARELHO_NAO_ABRE
    ajudante = ajudante or next(
        (a for a in AJUDANTES_DO_ACIONADOR if os.access(a, os.X_OK)), AJUDANTE_DO_ACIONADOR)
    pkexec = pkexec or shutil.which("pkexec")
    if pkexec is None:
        return FRASE_FALTA_O_POLKIT
    if not os.access(ajudante, os.X_OK):
        return FRASE_SEM_PERMISSAO_DE_LER
    entrada = chave if codigos is None else f"{chave} {','.join(str(c) for c in codigos)}"
    try:
        feito = (rodar or subprocess.run)(
            [pkexec, ajudante, "autorizar"], input=f"{entrada}\n", text=True,
            capture_output=True, timeout=_PRAZO_DA_SENHA_S, check=False)
    except (OSError, subprocess.SubprocessError):
        return FRASE_A_SENHA_NAO_VEIO
    return None if feito.returncode == 0 else FRASE_A_SENHA_NAO_VEIO


def retirar_o_acionador_autorizado(chave: str) -> None:
    from hefesto_dualsense4unix.integrations.hidraw_broker_client import HidrawBrokerClient

    cliente = HidrawBrokerClient(timeout_s=_PRAZO_DO_BROKER_DO_ACIONADOR_S)
    try:
        cliente.retirar_acionador(chave)
    except Exception as exc:
        logger.debug("acionador_retirar_falhou", err=str(exc))
    finally:
        cliente.close()


def frase_da_recusa_de_ler(erro: OSError) -> str:
    return (FRASE_SEM_PERMISSAO_DE_LER if isinstance(erro, PermissionError)
            else FRASE_O_APARELHO_NAO_ABRE)


class AparelhoRetransmitido:
    def __init__(self, ponta: Any, caminho: str) -> None:
        self.path = caminho
        self._sock = ponta
        self._sock.setblocking(False)
        self._fila: list[Any] = []
        self._apertadas: set[int] = set()

    @property
    def fd(self) -> int:
        return int(self._sock.fileno())

    def _puxar(self) -> None:
        import errno
        import struct
        from types import SimpleNamespace

        from hefesto_dualsense4unix.utils.espera import prontos_para_ler

        quadro = struct.Struct("llHHi")
        if not prontos_para_ler([self._sock], 0):
            return
        dado = self._sock.recv(quadro.size * 128)
        if not dado:
            raise OSError(errno.ENODEV, "o broker encerrou o fluxo do aparelho", self.path)
        util = len(dado) - len(dado) % quadro.size
        for sec, usec, tipo, codigo, valor in quadro.iter_unpack(dado[:util]):
            if tipo == 1:
                (self._apertadas.discard if valor == 0 else self._apertadas.add)(codigo)
            self._fila.append(SimpleNamespace(
                sec=sec, usec=usec, type=tipo, code=codigo, value=valor))

    def read_one(self) -> Any:
        if not self._fila:
            self._puxar()
        return self._fila.pop(0) if self._fila else None

    def active_keys(self) -> list[int]:
        return sorted(self._apertadas)

    def grab(self) -> None:
        self._sock.send(b"G")

    def ungrab(self) -> None:
        self._sock.send(b"U")

    def close(self) -> None:
        self._sock.close()


def _aparelho_retransmitido(fd: int, caminho: str) -> AparelhoRetransmitido:
    import errno
    import socket

    ponta = socket.socket(fileno=fd)
    if ponta.type != socket.SOCK_SEQPACKET:
        ponta.detach()
        raise OSError(errno.EPROTOTYPE, "o broker serviu um fd que não é o fluxo do aparelho")
    return AparelhoRetransmitido(ponta, caminho)


def _pedir_o_acionador_ao_broker(
    no: str, chave: str, aprender: bool = False
) -> tuple[int | None, str]:
    from hefesto_dualsense4unix.integrations.hidraw_broker_client import HidrawBrokerClient

    cliente = HidrawBrokerClient(timeout_s=_PRAZO_DO_BROKER_DO_ACIONADOR_S)
    try:
        resposta = cliente.abrir_acionador(no, chave, aprender=aprender)
    except Exception as exc:
        resposta = (None, str(exc))
    finally:
        cliente.close()
    return resposta


def abrir_o_aparelho_de_entrada(
    evento: str, *,
    aprender: bool = False,
    pedir_ao_broker: Callable[..., int | tuple[int | None, str] | None] | None = None,
) -> Any:
    import evdev

    caminho = f"/dev/input/{evento}"
    try:
        return evdev.InputDevice(caminho)
    except PermissionError as exc:
        recusa = exc
    except OSError as exc:
        raise AparelhoNaoAbreError(exc.errno, FRASE_O_APARELHO_NAO_ABRE, caminho) from exc
    chave = next((a.chave for a in aparelhos_de_entrada() if a.evento == evento), None)
    pedir = pedir_ao_broker or _pedir_o_acionador_ao_broker
    resposta = None if chave is None else (
        pedir(caminho, chave, aprender) if aprender else pedir(caminho, chave))
    fd, motivo = resposta if isinstance(resposta, tuple) else (resposta, "")
    if fd is None:
        if RECUSA_DE_QUEM_NAO_FOI_AUTORIZADO in motivo:
            raise AcionadorNaoAutorizadoError(recusa.errno, FRASE_O_APARELHO_NAO_FOI_AUTORIZADO,
                                              caminho) from recusa
        raise SemPermissaoDeLerError(recusa.errno, FRASE_SEM_PERMISSAO_DE_LER,
                                     caminho) from recusa
    try:
        return _aparelho_retransmitido(fd, caminho)
    except OSError as exc:
        with contextlib.suppress(OSError):
            os.close(fd)
        raise AparelhoNaoAbreError(exc.errno, FRASE_O_APARELHO_NAO_ABRE, caminho) from exc


def aparelhos_de_entrada(raiz: Any = None) -> list[AparelhoDeEntrada]:
    base = Path(RAIZ_DAS_ENTRADAS if raiz is None else raiz)
    try:
        nos = sorted(base.glob("event*"), key=lambda n: (len(n.name), n.name))
    except OSError:
        return []
    achados = []
    for no in nos:
        dentro = no / "device"
        achados.append(AparelhoDeEntrada(
            evento=no.name, nome=_ler_do_sys(dentro / "name"),
            fisico=_ler_do_sys(dentro / "phys"),
            vendor=_ler_do_sys(dentro / "id" / "vendor"),
            product=_ler_do_sys(dentro / "id" / "product")))
    return achados


_BARRAMENTO_USB = 3
_TECLA_A = 30


def _bits_de(texto: str) -> int:
    import ctypes

    largura = ctypes.sizeof(ctypes.c_ulong) * 8
    palavras = texto.split()
    try:
        return sum(int(p, 16) << (largura * n) for n, p in enumerate(reversed(palavras)))
    except ValueError:
        return 0


def _nao_e_aparelho_de_verdade(no: Path) -> bool:
    try:
        pasta = (no / "device").resolve()
    except OSError:
        return False
    if "virtual" in pasta.parts:
        return True
    for dir_ in (pasta, *list(pasta.parents)[:6]):
        if (dir_ / "idVendor").exists():
            return _ler_do_sys(dir_ / "removable") == "fixed"
    return False


def acionadores_possiveis(raiz: Any = None) -> list[AparelhoDeEntrada]:
    base = Path(RAIZ_DAS_ENTRADAS if raiz is None else raiz)
    grupos: dict[str, AparelhoDeEntrada] = {}
    for a in aparelhos_de_entrada(base):
        dentro = base / a.evento / "device"
        if _bits_de(_ler_do_sys(dentro / "id" / "bustype")) != _BARRAMENTO_USB:
            continue
        if not _bits_de(_ler_do_sys(dentro / "capabilities" / "key")) >> _TECLA_A & 1:
            continue
        if _nao_e_aparelho_de_verdade(base / a.evento):
            continue
        grupos.setdefault(a.fisico.rsplit("/input", 1)[0] or a.evento, a)
    return list(grupos.values())


class AcionadorDeclarado(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: str | None = None
    controle: str | None = None
    teclas: dict[str, str] = Field(default_factory=dict)

    @field_validator("nome")
    @classmethod
    def _nome_curto(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        limpo = valor.strip()[:_MAXIMO_DO_NOME_DO_ACIONADOR]
        return limpo or None

    @field_validator("controle")
    @classmethod
    def _controle_e_a_chave_de_um_controle(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        if not _CHAVE_DE_CONTROLE.match(valor) or valor.startswith(_OCTETO_SINTETIZADO):
            raise ValueError(f"controle {valor!r} não é a chave de um controle")
        return valor

    @field_validator("teclas", mode="before")
    @classmethod
    def _tecla_e_codigo_e_o_botao_e_do_pad(cls, valor: Any) -> Any:
        if not isinstance(valor, Mapping):
            return valor
        from hefesto_dualsense4unix.core.remapeamento_de_botao import REMAPEAVEIS

        vivas = {str(k): v for k, v in valor.items() if v is not None}
        if len(vivas) > _MAXIMO_DE_TECLAS:
            raise ValueError(f"{len(vivas)} teclas num acionador, e o teto é {_MAXIMO_DE_TECLAS}")
        for codigo, botao in vivas.items():
            if not _CODIGO_DA_TECLA.match(codigo) or int(codigo) > 0x2FF:
                raise ValueError(f"tecla {codigo!r} não é um código do evdev")
            if botao not in REMAPEAVEIS:
                raise ValueError(f"{botao!r} não é um botão do pad ({', '.join(REMAPEAVEIS)})")
        return vivas


CAMPOS_QUE_SAIRAM_DO_CONTROLE: Final = frozenset({"apoia"})

class ControleDeclarado(BaseModel):
    model_config = ConfigDict(extra="forbid")

    modo: Literal["xinput", "dinput", "switch"] | None = None
    botoes: Literal["xbox", "nintendo"] | None = None
    cor: str | None = None
    microfone: bool | None = None
    economia: bool | None = None
    microfone_mudo: bool | None = None
    nome: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _sem_os_campos_que_sairam(cls, bruto: Any) -> Any:
        if isinstance(bruto, Mapping) and CAMPOS_QUE_SAIRAM_DO_CONTROLE & bruto.keys():
            return {k: v for k, v in bruto.items() if k not in CAMPOS_QUE_SAIRAM_DO_CONTROLE}
        return bruto

    @field_validator("nome")
    @classmethod
    def _nome_aparado_e_do_tamanho_do_alias(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        limpo = valor.strip()
        if not limpo:
            return None
        if len(limpo.encode("utf-8")) > _MAXIMO_DO_NOME_DO_CONTROLE:
            raise ValueError(
                f"nome de {len(limpo.encode('utf-8'))} bytes não cabe no Alias do "
                f"Bluetooth (até {_MAXIMO_DO_NOME_DO_CONTROLE})"
            )
        return limpo

    @field_validator("cor")
    @classmethod
    def _cor_aparada_do_tamanho_e_sem_controle(cls, valor: str | None) -> str | None:
        if valor is None:
            return None
        limpo = valor.strip()
        if not limpo:
            return None
        if len(limpo.encode("utf-8")) > _MAXIMO_DO_NOME_DO_CONTROLE:
            raise ValueError(f"cor de {len(limpo.encode('utf-8'))} bytes passa de "
                             f"{_MAXIMO_DO_NOME_DO_CONTROLE}")
        if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in limpo):
            raise ValueError("cor com caractere de controle")
        return limpo


_MAXIMO_DO_NOME_DO_CONTROLE = 248


_CHAVE_DE_LANCADOR = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}\Z")

_MAXIMO_DE_LANCADORES = 32


class LancadorDeclarado(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rotulo: str
    atalhos: tuple[str, ...] = ()
    comandos: tuple[str, ...] = ()

    @field_validator("rotulo")
    @classmethod
    def _o_rotulo_e_o_nome_do_cartao(cls, valor: str) -> str:
        limpo = valor.strip()
        if not limpo:
            raise ValueError(
                "um lançador declarado sem rótulo vira um cartão sem nome na "
                "tela, e nada nele diz de que lançador se trata"
            )
        if len(limpo) > 60:
            raise ValueError(
                f"rótulo de {len(limpo)} caracteres não cabe no topo do cartão, "
                "que divide a linha com o selo e a contagem"
            )
        return limpo

    @field_validator("atalhos", "comandos")
    @classmethod
    def _nada_de_agulha_vazia(cls, valor: tuple[str, ...]) -> tuple[str, ...]:
        limpas = tuple(dict.fromkeys(x.strip() for x in valor if x.strip()))
        if len(limpas) > 16:
            raise ValueError(
                f"{len(limpas)} agulhas para um lançador só — cada uma custa um "
                "`stat` por pasta a cada busca, e a lista existe para dizer onde "
                "ele está, não para varrer o disco"
            )
        return limpas

    @model_validator(mode="after")
    def _sem_agulha_nao_ha_o_que_procurar(self) -> LancadorDeclarado:
        if not self.atalhos and not self.comandos:
            raise ValueError(
                f"o lançador {self.rotulo!r} não diz onde procurar: sem um "
                "`.desktop` em `atalhos` nem um comando em `comandos` a busca "
                "nunca o acha, e o cartão dele diz «não localizei» para sempre"
            )
        return self


class OrcamentoDeclarado(BaseModel):
    model_config = ConfigDict(extra="forbid")

    teto: Literal["economia", "balanceado", "max", "auto"] | None = None


class GestoDeclarado(BaseModel):
    model_config = ConfigDict(extra="forbid")

    faz: str
    script: str | None = None
    removido: bool | None = None
    tecla: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _so_o_script_guarda_caminho_e_so_o_nada_guarda_tecla(cls, valor: Any) -> Any:
        from hefesto_dualsense4unix.core.acoes_do_gesto import NADA, SCRIPT

        if not isinstance(valor, Mapping):
            return valor
        sobra = {c for c, do_ato in (("script", SCRIPT), ("tecla", NADA))
                 if valor.get("faz") != do_ato}
        return {k: v for k, v in valor.items() if k not in sobra}

    @field_validator("tecla")
    @classmethod
    def _a_tecla_e_das_que_o_ps_digita(cls, valor: str | None) -> str | None:
        from hefesto_dualsense4unix.core.acoes_de_botao import ACOES, o_ps_digita
        from hefesto_dualsense4unix.profiles.schema import _e_combinacao_de_teclas

        if valor is not None and not (
                o_ps_digita(valor) and (valor in ACOES or _e_combinacao_de_teclas(valor))):
            raise ValueError(f"o PS não digita {valor!r}")
        return valor

    @model_validator(mode="after")
    def _o_token_e_o_caminho_tem_forma(self) -> GestoDeclarado:
        from hefesto_dualsense4unix.core.acoes_do_gesto import (
            MAXIMO_DO_CAMINHO,
            SCRIPT,
            ato_conhecido,
        )

        if not ato_conhecido(self.faz):
            raise ValueError(f"o gesto não sabe fazer {self.faz!r}")
        if self.faz != SCRIPT:
            return self
        caminho = self.script or ""
        if (not caminho.startswith("/") or "\0" in caminho
                or len(caminho) > MAXIMO_DO_CAMINHO):
            raise ValueError(
                "o script precisa de um caminho absoluto, escolhido no seletor")
        return self


SECOES_DO_CONTROLE_NO_COMPUTADOR: tuple[str, ...] = (
    "leds", "speaker", "mic", "rumble", "sensores", "ativacao", "analogicos",
    "triggers",
)

CAMPOS_DO_CONTROLE_NO_COMPUTADOR: dict[str, tuple[str, ...]] = {"triggers": ("intensidade",)}

CAMPOS_GUARDADOS_POR_CONTROLE_NO_COMPUTADOR: dict[str, tuple[str, ...]] = {
    "triggers": ("intensidade", "left", "right")}

CAMPOS_GLOBAIS_DO_GATILHO_NO_COMPUTADOR: tuple[str, ...] = ("modo",)


class MouseDoComputador(BaseModel):
    model_config = ConfigDict(extra="forbid")

    speed: int | None = None
    scroll_speed: int | None = None
    point_and_click: str | None = None

    @model_validator(mode="after")
    def _a_faixa_e_a_do_perfil(self) -> MouseDoComputador:
        campos = {c: getattr(self, c) for c in ("speed", "scroll_speed", "point_and_click")
                  if getattr(self, c) is not None}
        ProfileMouseConfig(enabled=False, **campos)
        return self


class ArranjoDoComputador(BaseModel):
    model_config = ConfigDict(extra="forbid")

    button_actions: dict[str, str] | None = None
    key_bindings: dict[str, list[str]] | None = None

    @model_validator(mode="after")
    def _pelas_regras_do_perfil(self) -> ArranjoDoComputador:
        Profile.model_validate({"name": "computador", "match": {"type": "any"},
                                "button_actions": self.button_actions,
                                "key_bindings": self.key_bindings})
        return self


class ComputadorGlobal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    leds: LedsConfig | None = None
    rumble: RumbleConfig | None = None
    speaker: ProfileSpeakerConfig | None = None
    mouse: MouseDoComputador | None = None
    button_actions: dict[str, str] | None = None
    key_bindings: dict[str, list[str]] | None = None
    teclado_emulado: bool | None = None
    teclado_so_no_jogo: bool | None = None
    teclado_sempre: bool | None = None
    tabela_no_jogo: bool | None = None
    ativacao: ProfileAtivacaoConfig | None = None
    analogicos: ProfileAnalogicosConfig | None = None
    cursor: ProfileCursorConfig | None = None
    triggers: TriggersConfig | None = None
    controles_modo: ModoDaAba | None = None
    mode: ProfileModeConfig | None = None
    arranjo_do_point_and_click: ArranjoDoComputador | None = None

    @field_validator("triggers")
    @classmethod
    def _do_gatilho_global_so_o_modo(cls, valor: TriggersConfig | None) -> TriggersConfig | None:
        if valor is not None:
            do_jogo = sorted(
                c for c in valor.model_fields_set
                if c not in CAMPOS_GLOBAIS_DO_GATILHO_NO_COMPUTADOR)
            if do_jogo:
                raise ValueError(
                    f"o gatilho global traz {do_jogo}, que são do jogo e não do computador")
        return valor

    @model_validator(mode="after")
    def _botoes_e_teclas_pelo_dono(self) -> ComputadorGlobal:
        if self.button_actions is None and self.key_bindings is None:
            return self
        Profile.model_validate({
            "name": "computador",
            "match": {"type": "any"},
            "button_actions": self.button_actions,
            "key_bindings": self.key_bindings,
        })
        return self


MARCAS_DO_COMPUTADOR: tuple[str, ...] = ("migrado", "ps_global")


class ComputadorDeclarado(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    global_: ComputadorGlobal = Field(default_factory=ComputadorGlobal, alias="global")
    controles: dict[str, ControllerOverrides] = Field(default_factory=dict)
    migrado: bool | None = None
    ps_global: bool | None = None

    @field_validator("controles", mode="before")
    @classmethod
    def _chave_e_a_identidade_e_none_esquece(cls, valor: Any) -> Any:
        if not isinstance(valor, Mapping):
            return valor
        vivos = {k: v for k, v in valor.items() if v is not None}
        if len(vivos) > _MAXIMO_DE_ENTRADAS:
            raise ValueError(
                f"{len(vivos)} controles no computador, e o teto é {_MAXIMO_DE_ENTRADAS}")
        for chave in vivos:
            if not isinstance(chave, str) or not _CHAVE_DE_CONTROLE.match(chave):
                raise ValueError(
                    f"chave de controle {chave!r} não é a identidade do controle "
                    "(doze hex minúsculos, sem separador)")
        return vivos

    @field_validator("controles")
    @classmethod
    def _so_o_que_e_do_computador(
        cls, valor: dict[str, ControllerOverrides]
    ) -> dict[str, ControllerOverrides]:
        for chave, entrada in valor.items():
            do_jogo = sorted(
                c for c in entrada.model_fields_set
                if c not in SECOES_DO_CONTROLE_NO_COMPUTADOR
                and getattr(entrada, c) is not None
            )
            for secao, so_estes in CAMPOS_GUARDADOS_POR_CONTROLE_NO_COMPUTADOR.items():
                parte = getattr(entrada, secao, None)
                if parte is not None:
                    do_jogo += sorted(f"{secao}.{c}" for c in parte.model_fields_set
                                      if c not in so_estes)
            if do_jogo:
                raise ValueError(
                    f"o controle {chave} traz {do_jogo}, que são do jogo e não do computador")
        return valor

    @model_serializer(mode="wrap")
    def _so_o_que_foi_declarado(
        self, handler: SerializerFunctionWrapHandler, info: SerializationInfo
    ) -> Any:
        modo = "json" if info.mode_is_json() else "python"
        saida: dict[str, Any] = {}
        do_global = self.global_.model_dump(mode=modo, exclude_unset=True)
        if do_global:
            saida["global"] = do_global
        controles = {
            chave: dados
            for chave, entrada in self.controles.items()
            if (dados := entrada.model_dump(mode=modo, exclude_unset=True))
        }
        if controles:
            saida["controles"] = controles
        for marca in MARCAS_DO_COMPUTADOR:
            if getattr(self, marca) is not None:
                saida[marca] = getattr(self, marca)
        return saida


class MaquinaConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: Literal[1] = 1
    mesa: MesaDeclarada = Field(default_factory=MesaDeclarada)
    controles: dict[str, ControleDeclarado] = Field(default_factory=dict)
    orcamento: OrcamentoDeclarado = Field(default_factory=OrcamentoDeclarado)
    mapa: MapaDaMesa = Field(default_factory=MapaDaMesa)
    lancadores: dict[str, LancadorDeclarado] = Field(default_factory=dict)
    adaptadores: dict[str, AdaptadorDeclarado] = Field(default_factory=dict)
    aparelhos: dict[str, AparelhoDeclarado] = Field(default_factory=dict)
    acionadores: dict[str, AcionadorDeclarado] = Field(default_factory=dict)
    gestos: dict[str, GestoDeclarado] = Field(default_factory=dict)
    computador: ComputadorDeclarado = Field(default_factory=ComputadorDeclarado)
    perfil_por_jogo: dict[str, bool] = Field(default_factory=dict)
    comandos_dos_eventos: dict[str, str] = Field(default_factory=dict)

    @field_validator("comandos_dos_eventos", mode="before")
    @classmethod
    def _chave_e_o_slug_e_none_esquece_o_comando(cls, valor: Any) -> Any:
        if not isinstance(valor, Mapping):
            return valor
        vivos = {k: v for k, v in valor.items() if v is not None}
        for chave in vivos:
            if not isinstance(chave, str) or not _SLUG_DO_PERFIL.match(chave):
                raise ValueError(f"chave de comando {chave!r} não é o slug de um perfil")
        return vivos

    @field_validator("perfil_por_jogo")
    @classmethod
    def _chave_do_perfil_por_jogo(cls, valor: dict[str, bool]) -> dict[str, bool]:
        if len(valor) > _MAXIMO_DE_LANCADORES:
            raise ValueError(f"{len(valor)} lançadores na chave do perfil, e o teto é "
                             f"{_MAXIMO_DE_LANCADORES}")
        for chave in valor:
            if not _CHAVE_DE_LANCADOR.match(chave):
                raise ValueError(f"chave de lançador {chave!r} não é a de um cartão da aba 07")
        return valor

    @field_validator("controles")
    @classmethod
    def _chave_de_controle_e_mac_de_hardware(
        cls, valor: dict[str, ControleDeclarado]
    ) -> dict[str, ControleDeclarado]:
        for chave in valor:
            if not _CHAVE_DE_CONTROLE.match(chave):
                raise ValueError(
                    f"chave de controle {chave!r} não é MAC de hardware "
                    "(doze hex minúsculos, sem separador)"
                )
            if chave.startswith(_OCTETO_SINTETIZADO):
                raise ValueError(
                    f"chave de controle {chave!r} é endereço SINTETIZADO — "
                    "dois clones recebem o mesmo, e gravá-lo funde dois aparelhos"
                )
        return valor

    @field_validator("lancadores", mode="before")
    @classmethod
    def _o_none_e_o_esquecimento(cls, valor: Any) -> Any:
        if not isinstance(valor, Mapping):
            return valor
        vivos = {k: v for k, v in valor.items() if v is not None}
        if len(vivos) > _MAXIMO_DE_LANCADORES:
            raise ValueError(
                f"{len(vivos)} lançadores declarados, e o teto é "
                f"{_MAXIMO_DE_LANCADORES}"
            )
        for chave in vivos:
            if not isinstance(chave, str) or not _CHAVE_DE_LANCADOR.match(chave):
                raise ValueError(
                    f"chave de lançador {chave!r} não serve como endereço de "
                    "tela — o cartão a usa em `data-lancador` e no prefixo de "
                    "cada `data-campo`, então a chave é minúscula, sem espaço e sem "
                    "aspas (a-z, 0-9, `-` e `_`, até 32)"
                )
        return vivos

    @field_validator("adaptadores", mode="before")
    @classmethod
    def _chave_e_o_endereco_e_none_esquece(cls, valor: Any) -> Any:
        if not isinstance(valor, Mapping):
            return valor
        vivos = {k: v for k, v in valor.items() if v is not None}
        if len(vivos) > _MAXIMO_DE_ENTRADAS:
            raise ValueError(
                f"{len(vivos)} adaptadores declarados, e o teto é {_MAXIMO_DE_ENTRADAS}"
            )
        for chave in vivos:
            if not isinstance(chave, str) or not _CHAVE_DE_CONTROLE.match(chave):
                raise ValueError(
                    f"chave de adaptador {chave!r} não é endereço "
                    "(doze hex minúsculos, sem separador)"
                )
        return vivos

    @field_validator("aparelhos", mode="before")
    @classmethod
    def _chave_e_o_endereco_e_none_esquece_o_aparelho(cls, valor: Any) -> Any:
        if not isinstance(valor, Mapping):
            return valor
        vivos = {k: v for k, v in valor.items() if v is not None}
        if len(vivos) > _MAXIMO_DE_APARELHOS:
            raise ValueError(
                f"{len(vivos)} aparelhos declarados, e o teto é {_MAXIMO_DE_APARELHOS}"
            )
        for chave in vivos:
            if not isinstance(chave, str) or not _CHAVE_DE_CONTROLE.match(chave):
                raise ValueError(
                    f"chave de aparelho {chave!r} não é endereço "
                    "(doze hex minúsculos, sem separador)"
                )
        return vivos

    @field_validator("acionadores", mode="before")
    @classmethod
    def _chave_do_acionador_e_none_esquece(cls, valor: Any) -> Any:
        if not isinstance(valor, Mapping):
            return valor
        vivos = {k: v for k, v in valor.items() if v is not None}
        if len(vivos) > _MAXIMO_DE_ACIONADORES:
            raise ValueError(
                f"{len(vivos)} acionadores declarados, e o teto é {_MAXIMO_DE_ACIONADORES}")
        for chave in vivos:
            if not isinstance(chave, str) or not _CHAVE_DO_ACIONADOR.match(chave):
                raise ValueError(f"chave de acionador {chave!r} não é vvvv:pppp:hhhhhhhh")
        return vivos

    @field_validator("gestos", mode="before")
    @classmethod
    def _gesto_conhecido_e_none_devolve_o_de_fabrica(cls, valor: Any) -> Any:
        if not isinstance(valor, Mapping):
            return valor
        from hefesto_dualsense4unix.core.acoes_do_gesto import (
            DO_PS_SOZINHO,
            GESTO_DO_PS,
            TODOS_OS_GESTOS,
            de_fabrica,
            extensao_do_ato,
        )

        vivos = {k: v for k, v in valor.items() if v is not None}
        for chave, declarado in vivos.items():
            if chave not in TODOS_OS_GESTOS:
                raise ValueError(f"{chave!r} não é um dos gestos do controle")
            tirado = (declarado.get("removido") if isinstance(declarado, Mapping)
                      else getattr(declarado, "removido", None))
            if tirado and (not de_fabrica(chave, {"gestos": vivos}) or chave in DO_PS_SOZINHO):
                raise ValueError(f"{chave!r} não é um gesto de fábrica que se remove")
            faz = (declarado.get("faz") if isinstance(declarado, Mapping)
                   else getattr(declarado, "faz", None))
            if chave == GESTO_DO_PS and extensao_do_ato(faz) is not None:
                raise ValueError("o PS sozinho não faz o ato de uma extensão")
            tecla = (declarado.get("tecla") if isinstance(declarado, Mapping)
                     else getattr(declarado, "tecla", None))
            if chave != GESTO_DO_PS and tecla is not None:
                raise ValueError(f"{chave!r} não digita tecla: só o PS sozinho")
        return vivos


def entradas_do_mapa(mapa: MapaDaMesa) -> frozenset[str]:
    numeros = {numero for face in mapa.faces for numero in face.portas}
    numeros.update(mapa.portas)
    return frozenset(numeros)


def entrada_do_lugar(maquina: MaquinaConfig, lugar: str) -> str | None:
    if not lugar:
        return None
    achadas = [numero for numero, porta in maquina.mapa.portas.items() if porta.lugar == lugar]
    return achadas[0] if len(achadas) == 1 else None


def lugar_da_entrada(maquina: MaquinaConfig, numero: str) -> str | None:
    porta = maquina.mapa.portas.get(numero)
    if porta is None or not porta.lugar:
        return None
    return porta.lugar if entrada_do_lugar(maquina, porta.lugar) == numero else None


def _pelos_nos_e_pelo_lugar(
    porta: PortaDeclarada, controladores: Mapping[int, str] | None
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    pelos_nos = tuple(c for c in map(caminho_do_no, porta.nos) if c)
    if not porta.lugar or not controladores:
        return pelos_nos, ()
    return pelos_nos, caminhos_do_lugar(porta.lugar, controladores)


def caminho_da_porta(
    porta: PortaDeclarada, controladores: Mapping[int, str] | None = None
) -> str:
    pelos_nos, do_lugar = _pelos_nos_e_pelo_lugar(porta, controladores)
    if not do_lugar:
        return caminho_do_lado_20(porta.nos)
    if set(pelos_nos) <= set(do_lugar):
        return do_lugar[0]
    return next((c for c in do_lugar if c in pelos_nos), do_lugar[0])


def caminhos_da_porta(
    porta: PortaDeclarada, controladores: Mapping[int, str] | None = None
) -> tuple[str, ...]:
    principal = caminho_da_porta(porta, controladores)
    pelos_nos, do_lugar = _pelos_nos_e_pelo_lugar(porta, controladores)
    if do_lugar and not set(do_lugar) & set(pelos_nos):
        return (principal,)
    return tuple(dict.fromkeys(c for c in (principal, *pelos_nos) if c))


_ANTES_DA_MIGRACAO_SUFIXO = ".com-os-lugares"


def migrar_o_documento(bruto: Mapping[str, Any]) -> dict[str, Any]:
    documento: dict[str, Any] = _copia_funda(dict(bruto))
    documento.pop("luz", None)
    lugares = documento.pop("lugares", None)
    mapa = documento.get("mapa")
    if isinstance(lugares, Mapping) and lugares:
        bloqueados = _levar_os_lugares(documento, lugares)
        if bloqueados:
            documento["lugares"] = bloqueados
        mapa = documento.get("mapa")
    if isinstance(mapa, dict) and isinstance(mapa.get("portas"), dict):
        for numero, porta in mapa["portas"].items():
            if isinstance(porta, dict) and "caminho" in porta:
                _o_caminho_vira_no(numero, porta)
        _o_extensor_vira_a_chave(mapa["portas"])
    return documento


def _o_extensor_vira_a_chave(portas: dict[str, Any]) -> None:
    for numero, porta in list(portas.items()):
        if not isinstance(porta, dict) or porta.get("liga") != "extensor":
            continue
        porta.pop("liga")
        porta["extensor"] = True
        ponta = portas.get(f"{numero}a")
        if not isinstance(ponta, dict) or ponta.get("filha_de") != numero:
            continue
        for campo in ("nos", "usb", "lugar", "liga", "nome"):
            if ponta.get(campo) and not porta.get(campo):
                porta[campo] = ponta[campo]
        for outra in portas.values():
            if isinstance(outra, dict) and outra.get("filha_de") == f"{numero}a":
                outra["filha_de"] = numero
        del portas[f"{numero}a"]


def _levar_os_lugares(documento: dict[str, Any], lugares: Mapping[Any, Any]) -> dict[str, Any]:
    mapa = documento.get("mapa")
    if not isinstance(mapa, dict):
        mapa = {}
    portas = mapa.get("portas")
    if not isinstance(portas, dict):
        portas = {}
    bruto_das_faces = mapa.get("faces")
    faces: list[Any] = bruto_das_faces if isinstance(bruto_das_faces, list) else []
    no_desenho = {n for n in portas if isinstance(n, str)} | {
        n
        for face in faces
        if isinstance(face, Mapping) and isinstance(face.get("portas"), list)
        for n in face["portas"]
        if isinstance(n, str)
    }

    def caminho_de(numero: str) -> str | None:
        porta = portas.get(numero)
        caminho = porta.get("caminho") if isinstance(porta, Mapping) else None
        return caminho if isinstance(caminho, str) and caminho else None

    def nome_proprio(numero: str) -> str | None:
        porta = portas.get(numero)
        nome = porta.get("nome") if isinstance(porta, Mapping) else None
        return nome_que_vale(numero, nome if isinstance(nome, str) else None)

    dos_lugares = {
        lugar: dele
        for lugar, dele in lugares.items()
        if isinstance(lugar, str) and isinstance(dele, Mapping)
    }
    pretendentes: dict[str, list[str]] = {}
    for lugar, dele in dos_lugares.items():
        entrada = dele.get("entrada")
        if isinstance(entrada, str) and entrada:
            pretendentes.setdefault(entrada, []).append(lugar)

    bloqueados: dict[str, Any] = {}
    fora = [x for x in mapa.get("fora") or [] if isinstance(x, str)] if isinstance(
        mapa.get("fora"), list) else []
    nomes: dict[str, str] = {}
    em_casa: dict[str, str] = {}
    andaram: list[tuple[str, str]] = []
    sem_entrada: list[str] = []
    for lugar, dele in dos_lugares.items():
        partes = partes_do_lugar(lugar)
        de_entrada = partes is not None and bool(partes[1])
        entrada = dele.get("entrada") if isinstance(dele.get("entrada"), str) else None
        nome = dele.get("nome") if isinstance(dele.get("nome"), str) else None
        if dele.get("fora") is True and de_entrada and lugar not in fora:
            fora.append(lugar)
        if not entrada or not de_entrada:
            if nome and nome.strip():
                sem_entrada.append(nome.strip())
            continue
        vale = nome_que_vale(entrada, nome)
        testemunha = dele.get("caminho") if isinstance(dele.get("caminho"), str) else None
        caminho = caminho_de(entrada)
        if not (
            entrada in no_desenho
            and len(pretendentes.get(entrada, ())) == 1
            and (caminho is None or caminho == testemunha)
        ):
            if vale is not None:
                sem_entrada.append(vale)
            if testemunha:
                andaram.append((lugar, testemunha))
            continue
        if vale is not None and nome_proprio(entrada) is None:
            if len(vale) > MAXIMO_DO_NOME_DA_ENTRADA:
                logger.warning(
                    "maquina_migracao_bloqueada_nome_comprido",
                    entrada=entrada,
                    caracteres=len(vale),
                    teto=MAXIMO_DO_NOME_DA_ENTRADA,
                )
                bloqueados[lugar] = _copia_funda(dict(dele))
                continue
            nomes[entrada] = vale
        em_casa[entrada] = lugar

    amarras: dict[str, list[str]] = {entrada: [lugar] for entrada, lugar in em_casa.items()}
    for lugar, testemunha in andaram:
        destinos = [n for n in sorted(portas) if caminho_de(n) == testemunha]
        if len(destinos) == 1 and destinos[0] not in em_casa:
            amarras.setdefault(destinos[0], []).append(lugar)

    mexeu = False
    for numero, dele_lugares in amarras.items():
        if len(dele_lugares) == 1 and isinstance(portas.setdefault(numero, {}), dict):
            portas[numero]["lugar"] = dele_lugares[0]
            mexeu = True
    for numero, vale in nomes.items():
        if isinstance(portas.setdefault(numero, {}), dict):
            portas[numero]["nome"] = vale
            mexeu = True
    if fora:
        mapa["fora"] = fora
        mexeu = True
    if mexeu:
        mapa["portas"] = portas
        documento["mapa"] = mapa
    if sem_entrada:
        logger.info(
            "maquina_migracao_tirou_o_nome_de_lugar_sem_entrada",
            quantos=len(sem_entrada),
            nomes=sorted(set(sem_entrada)),
        )
    return bloqueados


def _o_caminho_vira_no(numero: str, porta: dict[str, Any]) -> None:
    caminho = porta.get("caminho")
    if caminho is None:
        porta.pop("caminho")
        return
    no = no_do_caminho(caminho) if isinstance(caminho, str) else ""
    if not no:
        return
    nos = porta.get("nos")
    nos = [x for x in nos if isinstance(x, str)] if isinstance(nos, list) else []
    if no not in nos:
        if len(nos) >= _MAXIMO_DE_NOS_POR_ENTRADA:
            logger.warning("maquina_migracao_caminho_sem_vaga_nos_nos", entrada=numero)
        else:
            porta["nos"] = [*nos, no]
    porta.pop("caminho")


def _trava_entre_processos() -> FileLock:
    caminho = caminho_da_maquina()
    return FileLock(str(caminho.with_name(caminho.name + ".lock")))


def caminho_da_maquina() -> Path:
    from hefesto_dualsense4unix.utils.xdg_paths import config_dir

    return config_dir(ensure=True) / _MAQUINA_FILE


def fundir_declaracao(
    base: Mapping[str, Any] | None, declaracao: Mapping[str, Any]
) -> dict[str, Any]:
    fundido: dict[str, Any] = _copia_funda(base or {})
    for chave, valor in declaracao.items():
        anterior = fundido.get(chave)
        if isinstance(valor, Mapping) and isinstance(anterior, Mapping):
            fundido[chave] = fundir_declaracao(anterior, valor)
        else:
            fundido[chave] = _copia_funda(valor) if isinstance(valor, Mapping) else valor
    return fundido


def carregar_maquina() -> MaquinaConfig:
    try:
        bruto = _ler_documento()
        if bruto is None:
            return MaquinaConfig()
        if bruto.get(VERSION_FIELD) != MAQUINA_SCHEMA_VERSION:
            logger.debug("maquina_versao_desconhecida", versao=bruto.get(VERSION_FIELD))
            return MaquinaConfig()
        bruto = _migrar_no_disco(bruto)
        return MaquinaConfig.model_validate(_so_o_que_o_schema_conhece(bruto))
    except ValidationError as exc:
        logger.debug("maquina_documento_invalido_campo_a_campo", err=str(exc))
        if bruto is None:
            return MaquinaConfig()
        try:
            atual, descartados = _o_que_ainda_vale(bruto)
        except Exception as exc2:
            logger.debug("maquina_resgate_campo_a_campo_falhou", err=str(exc2))
            return MaquinaConfig()
        if descartados:
            logger.warning(
                "maquina_load_descartou_campos", descartados=list(descartados)
            )
        return atual
    except Exception as exc:
        logger.debug("maquina_load_falhou", err=str(exc))
    return MaquinaConfig()


SERVIDOR_DSU_PORTA_PADRAO: Final = 26760


class ServidorDsuDeclarado(NamedTuple):
    ligado: bool
    porta: int


def servidor_dsu_declarado() -> ServidorDsuDeclarado:
    padrao = ServidorDsuDeclarado(True, SERVIDOR_DSU_PORTA_PADRAO)
    try:
        bruto = _ler_documento()
        if bruto is None or bruto.get(VERSION_FIELD) != MAQUINA_SCHEMA_VERSION:
            return padrao
        campo = bruto.get("servidor_dsu")
        if not isinstance(campo, Mapping):
            return padrao
        porta = campo.get("porta")
        if not isinstance(porta, int) or isinstance(porta, bool) or not 1 <= porta <= 65535:
            porta = SERVIDOR_DSU_PORTA_PADRAO
        return ServidorDsuDeclarado(campo.get("ligado") is not False, porta)
    except Exception as exc:
        logger.debug("maquina_servidor_dsu_falhou", err=str(exc))
        return padrao


class ResultadoDaGravacao(NamedTuple):
    gravou: bool
    descartados: tuple[str, ...]


def gravar_maquina(declaracao: Mapping[str, Any]) -> bool:
    return gravar_maquina_com_descartes(declaracao).gravou


def gravar_o_computador(computador: Mapping[str, Any]) -> bool:
    return gravar_maquina_com_descartes(
        {"computador": dict(computador)}, substituir=("computador",)
    ).gravou


def gravar_rascunho_da_mesa(declaracao: Mapping[str, Any]) -> bool:
    return gravar_maquina({"mesa": dict(declaracao)})


def gravar_maquina_com_descartes(
    declaracao: Mapping[str, Any], *, substituir: Sequence[str] = ()
) -> ResultadoDaGravacao:
    MaquinaConfig.model_validate(dict(declaracao))
    mudanca = _Mudanca(_copia_funda(declaracao), tuple(substituir))
    if no_fio_do_laco():
        return _prometer_a_mudanca(mudanca)
    with _trava_entre_processos(), MAQUINA_FILE_LOCK:
        _cumprir_as_mudancas_sob_a_trava()
        return _gravar_a_mudanca_sob_a_trava(mudanca)


class _Mudanca(NamedTuple):
    declaracao: dict[str, Any]
    substituir: tuple[str, ...]
    pedidos: tuple[PedidoQueGrava, ...] = ()


@dataclass
class _MaquinaPrometida:
    documento: dict[str, Any]
    mudancas: list[_Mudanca]


_TRAVA_DO_PROMETIDO = threading.Lock()
_O_QUE_VAI_AO_DISCO: dict[str, _MaquinaPrometida] = {}


def _prometer_a_mudanca(mudanca: _Mudanca) -> ResultadoDaGravacao:
    caminho = caminho_da_maquina()
    if not os.access(caminho.parent, os.W_OK):
        raise PermissionError(errno.EACCES, os.strerror(errno.EACCES), str(caminho.parent))
    try:
        bruto = _o_documento_que_se_pode_mudar()
    except _DocumentoIlegivelError:
        bruto = {}
    if bruto is None:
        return ResultadoDaGravacao(False, ())
    conta = _a_conta_da_mudanca(bruto, mudanca)
    mudanca = mudanca._replace(pedidos=quem_pede())
    with _TRAVA_DO_PROMETIDO:
        prometida = _O_QUE_VAI_AO_DISCO.get(str(caminho))
        if prometida is None:
            _O_QUE_VAI_AO_DISCO[str(caminho)] = _MaquinaPrometida(conta.documento, [mudanca])
        else:
            prometida.documento = conta.documento
            prometida.mudancas.append(mudanca)
    gravar_sem_parar_o_laco(f"maquina:{caminho}", _cumprir_as_mudancas)
    return ResultadoDaGravacao(True, conta.descartados)


def _cumprir_as_mudancas() -> None:
    with _trava_entre_processos(), MAQUINA_FILE_LOCK:
        _cumprir_as_mudancas_sob_a_trava()


def _cumprir_as_mudancas_sob_a_trava() -> None:
    chave = str(caminho_da_maquina())
    while True:
        with _TRAVA_DO_PROMETIDO:
            prometida = _O_QUE_VAI_AO_DISCO.get(chave)
            if prometida is None:
                return
            if not prometida.mudancas:
                del _O_QUE_VAI_AO_DISCO[chave]
                return
            mudanca = prometida.mudancas.pop(0)
        gravou = False
        try:
            gravou = _gravar_a_mudanca_sob_a_trava(mudanca).gravou
        except Exception as exc:
            logger.warning(
                "maquina_nao_gravada", campos=sorted(mudanca.declaracao), err=str(exc)[:200])
        if not gravou:
            anotar_a_falha("maquina_nao_gravada", mudanca.pedidos)


def _o_documento_que_se_pode_mudar(*, do_disco: bool = False) -> dict[str, Any] | None:
    try:
        bruto = (_ler_do_disco_ou_levantar() if do_disco else _ler_o_documento_ou_levantar()) or {}
    except OSError as exc:
        logger.warning(
            "maquina_save_recusado_arquivo_nao_lido",
            caminho=str(caminho_da_maquina()),
            err=str(exc)[:200],
        )
        return None
    if bruto and bruto.get(VERSION_FIELD) != MAQUINA_SCHEMA_VERSION:
        logger.warning(
            "maquina_save_recusado_schema_desconhecido",
            versao_arquivo=bruto.get(VERSION_FIELD),
        )
        return None
    return bruto


class _Conta(NamedTuple):
    documento: dict[str, Any]
    descartados: tuple[str, ...]
    migrou: bool
    de_outra_placa: dict[str, Any] | None
    guardas: GuardasDaRenumeracao
    recusa: ValidationError | None


def _a_conta_da_mudanca(bruto: dict[str, Any], mudanca: _Mudanca) -> _Conta:
    migrado = migrar_o_documento(bruto) if bruto else bruto
    placa = placa_daqui()
    conferido, de_outra_placa = conferir_a_placa(migrado, placa)
    conferido, guardas = devolver_a_guarda_da_renumeracao(conferido, placa)
    descartados: tuple[str, ...] = ()
    recusa: ValidationError | None = None
    try:
        atual = MaquinaConfig.model_validate(_so_o_que_o_schema_conhece(conferido))
    except ValidationError as exc:
        recusa = exc
        atual, descartados = _o_que_ainda_vale(conferido)
    base = atual.model_dump(mode="json", exclude=_SEM_OS_CALCULADOS)
    for campo in mudanca.substituir:
        base.pop(campo, None)
    fundido = MaquinaConfig.model_validate(fundir_declaracao(base, mudanca.declaracao))
    documento = {
        campo: valor
        for campo, valor in conferido.items()
        if campo not in MaquinaConfig.model_fields
    }
    documento.update(_podar(fundido.model_dump(mode="json", exclude=_SEM_OS_CALCULADOS)))
    documento[VERSION_FIELD] = MAQUINA_SCHEMA_VERSION
    if (
        placa is not None
        and PLACA_FIELD not in documento
        and not _secoes_deste_computador(conferido)
        and _secoes_deste_computador(documento)
    ):
        documento[PLACA_FIELD] = _copia_funda(placa)
    if placa is not None and not _controladores_do_mapa(conferido.get("mapa")):
        documento.pop(BARRAMENTOS_USB_FIELD, None)
        documento = _nos_barramentos_de_hoje(documento)
    return _Conta(documento, descartados, migrado != bruto, de_outra_placa, guardas, recusa)


def _gravar_a_mudanca_sob_a_trava(mudanca: _Mudanca) -> ResultadoDaGravacao:
    try:
        bruto = _o_documento_que_se_pode_mudar(do_disco=True)
    except _DocumentoIlegivelError as exc:
        _guardar_o_ilegivel(exc.caminho)
        bruto = {}
    if bruto is None:
        return ResultadoDaGravacao(False, ())
    conta = _a_conta_da_mudanca(bruto, mudanca)
    if conta.migrou:
        _guardar_a_copia_de_antes_da_migracao()
    if conta.de_outra_placa is not None:
        try:
            _guardar_o_de_outra_placa(conta.de_outra_placa)
        except OSError as exc:
            logger.warning("maquina_save_recusado_de_outra_placa", err=str(exc)[:200])
            return ResultadoDaGravacao(False, ())
    if conta.recusa is not None:
        _guardar_os_bytes_recusados()
        logger.warning(
            "maquina_documento_em_disco_invalido",
            err=str(conta.recusa),
            descartados=list(conta.descartados),
        )
    _escrever(conta.documento)
    _marcar_as_guardas(conta.guardas)
    logger.debug("maquina_gravada", campos=sorted(mudanca.declaracao))
    return ResultadoDaGravacao(True, conta.descartados)


def chave_do_controle(endereco: object) -> str | None:
    if not isinstance(endereco, str):
        return None
    chave = endereco.strip().lower().replace(":", "").replace("-", "")
    if not _CHAVE_DE_CONTROLE.match(chave) or chave.startswith(_OCTETO_SINTETIZADO):
        return None
    return chave


def chave_do_adaptador(endereco: object) -> str | None:
    if not isinstance(endereco, str):
        return None
    chave = endereco.strip().lower().replace(":", "").replace("-", "")
    return chave if _CHAVE_DE_CONTROLE.match(chave) else None


def nome_dado_ao_adaptador(maquina: MaquinaConfig | None, endereco: object) -> str:
    chave = chave_do_adaptador(endereco)
    if maquina is None or chave is None:
        return ""
    declarado = (maquina.adaptadores or {}).get(chave)
    return str(getattr(declarado, "nome", "") or "")


def ordem_dos_adaptadores(maquina: MaquinaConfig | None) -> list[str]:
    if maquina is None:
        return []
    postos = [
        (declarado.ordem, chave)
        for chave, declarado in (maquina.adaptadores or {}).items()
        if declarado.ordem is not None
    ]
    return [chave for _ordem, chave in sorted(postos)]


def guardar_ordem_dos_adaptadores(enderecos: Sequence[str]) -> list[str]:
    novas: list[str] = []
    for endereco in enderecos:
        chave = chave_do_adaptador(endereco)
        if chave is not None and chave not in novas:
            novas.append(chave)
    for chave in ordem_dos_adaptadores(carregar_maquina()):
        if chave not in novas:
            novas.append(chave)
    novas = novas[: _TETO_DA_ORDEM_DOS_ADAPTADORES + 1]
    if not novas:
        return []
    declaracao = {"adaptadores": {chave: {"ordem": i} for i, chave in enumerate(novas)}}
    try:
        gravou = gravar_maquina(declaracao)
    except (ValueError, OSError) as exc:
        logger.warning("maquina_ordem_dos_adaptadores_nao_gravou", err=str(exc)[:200])
        return []
    return novas if gravou else []


def a_maquina_se_le() -> bool:
    try:
        return _o_documento_que_se_pode_mudar() is not None
    except _DocumentoIlegivelError:
        return False


def nomes_dos_controles(maquina: MaquinaConfig) -> dict[str, str]:
    return {
        chave: declarado.nome
        for chave, declarado in (maquina.controles or {}).items()
        if declarado.nome
    }


def gravar_o_nome_do_controle(endereco: str, nome: str | None) -> bool:
    chave = chave_do_controle(endereco)
    if chave is None:
        return False
    valor = (nome or "").strip() or None
    try:
        return gravar_maquina({"controles": {chave: {"nome": valor}}})
    except (ValueError, OSError) as exc:
        logger.warning("maquina_nome_do_controle_nao_gravou", err=str(exc)[:200])
        return False


def mudo_do_microfone(
    endereco: object, maquina: MaquinaConfig | None = None
) -> bool | None:
    chave = chave_do_controle(endereco)
    if chave is None:
        return None
    if maquina is None:
        maquina = carregar_maquina()
    declarado = (maquina.controles or {}).get(chave)
    valor = getattr(declarado, "microfone_mudo", None)
    return valor if isinstance(valor, bool) else None


def gravar_o_mudo_do_microfone(endereco: object, mudo: bool) -> bool:
    chave = chave_do_controle(endereco)
    if chave is None:
        return False
    try:
        if mudo_do_microfone(chave) is bool(mudo):
            return True
        return gravar_maquina({"controles": {chave: {"microfone_mudo": bool(mudo)}}})
    except (ValueError, OSError) as exc:
        logger.warning("maquina_mudo_do_microfone_nao_gravou", err=str(exc)[:200])
        return False


def chave_do_comando(nome: object) -> str | None:
    if not isinstance(nome, str):
        return None
    try:
        chave = slugify(nome)
    except ValueError:
        chave = ""
    return chave if _SLUG_DO_PERFIL.match(chave) else None


def comando_do_evento(nome: object, maquina: MaquinaConfig | None = None) -> str:
    chave = chave_do_comando(nome)
    if chave is None:
        return ""
    if maquina is None:
        maquina = carregar_maquina()
    return maquina.comandos_dos_eventos.get(chave, "")


def gravar_os_comandos_dos_eventos(por_nome: Mapping[str, str | None]) -> bool:
    mudanca: dict[str, str | None] = {}
    for nome, comando in por_nome.items():
        chave = chave_do_comando(nome)
        if chave is None:
            return False
        mudanca[chave] = (comando or "").strip() or None
    try:
        return gravar_maquina({"comandos_dos_eventos": mudanca})
    except (ValueError, OSError) as exc:
        logger.warning("maquina_comando_do_evento_nao_gravou", err=str(exc)[:200])
        return False


def _copia_funda(no: Any) -> Any:
    if isinstance(no, Mapping):
        return {chave: _copia_funda(valor) for chave, valor in no.items()}
    return no


def _so_o_que_o_schema_conhece(bruto: Mapping[str, Any]) -> dict[str, Any]:
    return {
        campo: valor
        for campo, valor in bruto.items()
        if campo in MaquinaConfig.model_fields
    }


def _o_que_ainda_vale(bruto: Mapping[str, Any]) -> tuple[MaquinaConfig, tuple[str, ...]]:
    salvo = _so_o_que_o_schema_conhece(bruto)
    descartados = tuple(
        campo
        for campo in salvo
        if campo != VERSION_FIELD and not _campo_isolado_passa(campo, salvo[campo])
    )
    for campo in descartados:
        resgatado = _O_RESGATE_POR_DENTRO.get(campo, _nada_se_resgata)(salvo[campo])
        if resgatado is not None and _campo_isolado_passa(campo, resgatado):
            salvo[campo] = resgatado
        else:
            del salvo[campo]
    return MaquinaConfig.model_validate(salvo), descartados


def _campo_isolado_passa(campo: str, valor: Any) -> bool:
    try:
        MaquinaConfig.model_validate(
            {VERSION_FIELD: MAQUINA_SCHEMA_VERSION, campo: valor}
        )
    except ValidationError:
        return False
    return True


def _nada_se_resgata(_valor: Any) -> Any:
    return None


def _passa(modelo: type[BaseModel], valor: Any) -> bool:
    try:
        modelo.model_validate(valor)
    except ValidationError:
        return False
    return True


def _so_os_campos_que_passam(
    modelo: type[BaseModel], valor: Mapping[str, Any]
) -> dict[str, Any]:
    return {
        chave: dado
        for chave, dado in valor.items()
        if isinstance(chave, str) and _passa(modelo, {chave: dado})
    }


def _a_entrada_que_ainda_vale(porta: Any) -> Any:
    if _passa(PortaDeclarada, porta):
        return porta
    if not isinstance(porta, Mapping):
        return None
    limpa = _so_os_campos_que_passam(PortaDeclarada, porta)
    return limpa if limpa and _passa(PortaDeclarada, limpa) else None


def _a_face_que_ainda_vale(face: Any) -> Any:
    if _passa(FaceDeclarada, face):
        return face
    if not isinstance(face, Mapping):
        return None
    limpa = _so_os_campos_que_passam(FaceDeclarada, face)
    numeros = face.get("portas")
    if isinstance(numeros, list):
        limpa["portas"] = [
            n for n in numeros if isinstance(n, str) and _NUMERO_DE_ENTRADA.match(n)
        ]
    return limpa if limpa and _passa(FaceDeclarada, limpa) else None


def _o_mapa_que_ainda_vale(mapa: Any) -> dict[str, Any] | None:
    if not isinstance(mapa, Mapping):
        return None
    saida: dict[str, Any] = {}
    faces = mapa.get("faces")
    if isinstance(faces, list):
        saida["faces"] = [
            vale for face in faces if (vale := _a_face_que_ainda_vale(face)) is not None
        ]
    portas = mapa.get("portas")
    if isinstance(portas, Mapping):
        saida["portas"] = {
            numero: vale
            for numero, porta in portas.items()
            if isinstance(numero, str)
            and _NUMERO_DE_ENTRADA.match(numero)
            and (vale := _a_entrada_que_ainda_vale(porta)) is not None
        }
    return saida


_O_RESGATE_POR_DENTRO: dict[str, Callable[[Any], Any]] = {
    "mapa": _o_mapa_que_ainda_vale,
    "gestos": lambda gestos: (
        {k: v for k, v in gestos.items() if _campo_isolado_passa("gestos", {k: v})}
        if isinstance(gestos, Mapping) else None
    ),
    "computador": lambda computador: _o_computador_que_ainda_vale(computador),
    "controles": lambda controles: _os_controles_que_ainda_valem(controles),
}


def _os_controles_que_ainda_valem(controles: Any) -> dict[str, Any] | None:
    if not isinstance(controles, Mapping):
        return None
    saida: dict[str, Any] = {}
    for chave, entrada in controles.items():
        if not isinstance(entrada, Mapping):
            continue
        campos = _so_os_campos_que_passam(ControleDeclarado, entrada)
        if _campo_isolado_passa("controles", {chave: campos}):
            saida[chave] = campos
    return saida or None


def _o_computador_que_ainda_vale(computador: Any) -> dict[str, Any] | None:
    if not isinstance(computador, Mapping):
        return None
    saida: dict[str, Any] = {}
    do_global = computador.get("global")
    if isinstance(do_global, Mapping):
        saida["global"] = _so_os_campos_que_passam(ComputadorGlobal, do_global)
    controles = computador.get("controles")
    if isinstance(controles, Mapping):
        saida["controles"] = {
            chave: entrada
            for chave, entrada in controles.items()
            if _campo_isolado_passa("computador", {"controles": {chave: entrada}})
        }
    saida.update({m: computador[m] for m in MARCAS_DO_COMPUTADOR
                  if isinstance(computador.get(m), bool)})
    return saida


def _migrar_no_disco(bruto: dict[str, Any]) -> dict[str, Any]:
    placa = placa_daqui()
    migrado, _ = conferir_a_placa(migrar_o_documento(bruto), placa)
    migrado, guardas = devolver_a_guarda_da_renumeracao(migrado, placa)
    if migrado == bruto and not guardas.aposentadas:
        return bruto
    if no_fio_do_laco():
        gravar_sem_parar_o_laco(
            f"maquina-migrada:{caminho_da_maquina()}", partial(_levar_a_migracao, bruto))
        return migrado
    try:
        with _trava_entre_processos(), MAQUINA_FILE_LOCK:
            _cumprir_as_mudancas_sob_a_trava()
            agora = _ler_documento()
            if agora is None or agora.get(VERSION_FIELD) != MAQUINA_SCHEMA_VERSION:
                return migrado
            de_um_registro = migrar_o_documento(agora)
            conferido, de_outra_placa = conferir_a_placa(de_um_registro, placa)
            migrado, guardas = devolver_a_guarda_da_renumeracao(conferido, placa)
            if migrado != agora:
                if de_um_registro != agora:
                    _guardar_a_copia_de_antes_da_migracao()
                    logger.info("maquina_migrada_para_um_registro_por_entrada")
                if de_outra_placa is not None:
                    _guardar_o_de_outra_placa(de_outra_placa)
                _escrever(migrado)
            _marcar_as_guardas(guardas)
    except Exception as exc:
        logger.warning("maquina_migracao_nao_gravou", err=str(exc)[:200])
    return migrado


def _levar_a_migracao(bruto: dict[str, Any]) -> None:
    _migrar_no_disco(bruto)


def _raiz_do_sys() -> str:
    return os.environ.get(RAIZ_DO_SYS_ENV) or "/sys"


def placa_daqui() -> dict[str, Any] | None:
    raiz = os.environ.get(RAIZ_DO_SYS_ENV) or ""
    if raiz in _PLACAS_LIDAS:
        return _PLACAS_LIDAS[raiz]
    from hefesto_dualsense4unix.integrations.censo_do_gabinete import (
        ler_a_placa,
        serve_para_esta_placa,
    )

    lida = (
        ler_a_placa(raiz_dmi_id=os.path.join(raiz, "class", "dmi", "id"))
        if raiz
        else ler_a_placa()
    )
    placa = {campo: lida[campo] for campo in ("fabricante", "modelo")}
    legivel = placa if serve_para_esta_placa({PLACA_FIELD: placa}, placa) else None
    _PLACAS_LIDAS[raiz] = legivel
    return legivel


def familias_dos_controladores_usb() -> dict[str, str] | None:
    raiz = Path(_raiz_do_sys()) / "bus" / "pci" / "devices"
    try:
        nomes = tuple(sorted(os.listdir(raiz)))
    except OSError as exc:
        logger.debug("maquina_pci_nao_lido", raiz=str(raiz), err=str(exc)[:200])
        return None
    if not nomes:
        return None
    lida = _FAMILIAS_LIDAS.get(str(raiz))
    if lida is not None and lida[0] == nomes:
        return dict(lida[1])
    familias = {
        nome.lower(): _familia_do_pci(raiz / nome)
        for nome in nomes
        if _ler_do_sys(raiz / nome / "class").lower().startswith(_CLASSE_DO_CONTROLADOR_USB)
    }
    _FAMILIAS_LIDAS[str(raiz)] = (nomes, familias)
    return dict(familias)


def _familia_do_pci(pasta: Path) -> str:
    vendor, device = (
        _ler_do_sys(pasta / campo).lower().removeprefix("0x") for campo in ("vendor", "device")
    )
    return f"{vendor}:{device}" if _CHAVE_DE_RADIO.match(f"{vendor}:{device}") else ""


def _secoes_deste_computador(documento: Mapping[str, Any]) -> dict[str, Any]:
    return {secao: documento[secao] for secao in SECOES_DESTE_COMPUTADOR if documento.get(secao)}


def _controladores_do_mapa(mapa: Any) -> frozenset[str]:
    if not isinstance(mapa, Mapping):
        return frozenset()
    lugares: list[Any] = []
    portas = mapa.get("portas")
    if isinstance(portas, Mapping):
        lugares.extend(p.get("lugar") for p in portas.values() if isinstance(p, Mapping))
    fora = mapa.get("fora")
    if isinstance(fora, list):
        lugares.extend(fora)
    return frozenset(
        partes[0]
        for lugar in lugares
        if isinstance(lugar, str) and (partes := partes_do_lugar(lugar)) is not None
    )


def _familias_gravadas(documento: Mapping[str, Any]) -> dict[str, str]:
    gravadas = documento.get(CONTROLADORES_USB_FIELD)
    if not isinstance(gravadas, Mapping):
        return {}
    return {
        endereco: familia
        for endereco, familia in gravadas.items()
        if isinstance(endereco, str) and isinstance(familia, str)
    }


def _mapa_reapontado(mapa: Any, novos: Mapping[str, str]) -> Any:
    if not isinstance(mapa, Mapping):
        return mapa
    reapontado = _copia_funda(dict(mapa))
    portas = reapontado.get("portas")
    if isinstance(portas, dict):
        for porta in portas.values():
            if isinstance(porta, dict) and isinstance(porta.get("lugar"), str):
                porta["lugar"] = lugar_reapontado(porta["lugar"], novos)
    fora = reapontado.get("fora")
    if isinstance(fora, list):
        reapontado["fora"] = [
            lugar_reapontado(lugar, novos) if isinstance(lugar, str) else lugar for lugar in fora
        ]
    return reapontado


def _barramentos_gravados(documento: Mapping[str, Any]) -> dict[int, str]:
    gravados = documento.get(BARRAMENTOS_USB_FIELD)
    if not isinstance(gravados, Mapping):
        return {}
    return {
        int(numero): endereco
        for numero, endereco in gravados.items()
        if isinstance(numero, str) and numero.isdecimal() and isinstance(endereco, str)
    }


def _o_buraco_existe(lugar: str, hoje: Mapping[int, str], raiz_usb: str) -> bool:
    return any(
        "." not in caminho or os.path.exists(os.path.join(raiz_usb, caminho.rpartition(".")[0]))
        for caminho in caminhos_do_lugar(lugar, hoje)
    )


def _nos_do_buraco_de_hoje(
    portas: Mapping[str, Any], hoje: Mapping[int, str], raiz_usb: str
) -> dict[str, list[str]]:
    velhas = {
        numero: porta
        for numero, porta in portas.items()
        if porta["nos"] and porta.get("lugar")
        and porta["lugar"] not in {lugar_do_no(no, hoje) for no in porta["nos"]}
        and _o_buraco_existe(porta["lugar"], hoje, raiz_usb)
    }
    if not velhas:
        return {}
    from hefesto_dualsense4unix.integrations.entradas_do_gabinete import furos, listar_entradas

    buracos = furos(listar_entradas(raiz_usb=raiz_usb))
    trocados: dict[str, list[str]] = {}
    for numero, porta in velhas.items():
        do_lugar = [
            furo.nos for furo in buracos
            if porta["lugar"] in {lugar_do_no(no, hoje) for no in furo.nos}
        ]
        if do_lugar:
            do_tamanho = [nos for nos in do_lugar if len(nos) == len(porta["nos"])]
            trocados[numero] = list((do_tamanho or do_lugar)[0])
    return {
        numero: nos if list(trocados.values()).count(nos) == 1
        else [no for no in nos if lugar_do_no(no, hoje) == velhas[numero]["lugar"]]
        for numero, nos in trocados.items()
    }


def _nos_barramentos_de_hoje(
    documento: dict[str, Any], enderecos: Mapping[str, str] | None = None
) -> dict[str, Any]:
    from hefesto_dualsense4unix.integrations.mesa_de_radio import controladores_dos_barramentos

    if not _controladores_do_mapa(documento.get("mapa")):
        return documento
    raiz_usb = os.path.join(_raiz_do_sys(), "bus", "usb", "devices")
    hoje = controladores_dos_barramentos(raiz_usb=raiz_usb)
    if not hoje:
        return documento
    declaradas = documento["mapa"].get("portas")
    portas = {
        numero: porta
        for numero, porta in (declaradas if isinstance(declaradas, Mapping) else {}).items()
        if isinstance(porta, Mapping) and isinstance(porta.get("nos"), list)
        and all(isinstance(no, str) for no in porta["nos"])
    }
    novos = enderecos or {}
    antes = {
        bus: novos.get(pci, pci) for bus, pci in _barramentos_gravados(documento).items()
    }
    trocas = barramentos_que_trocaram(antes, hoje)
    trocados = {
        numero: [no_no_barramento(no, trocas) for no in porta["nos"]]
        for numero, porta in portas.items()
    }
    trocados |= _nos_do_buraco_de_hoje(
        {numero: {**porta, "nos": trocados[numero]} for numero, porta in portas.items()},
        hoje, raiz_usb)
    vivo = dict(documento)
    if any(nos != portas[numero]["nos"] for numero, nos in trocados.items()):
        vivo["mapa"] = _copia_funda(dict(documento["mapa"]))
        for numero, nos in trocados.items():
            vivo["mapa"]["portas"][numero]["nos"] = nos
        logger.info("maquina_mapa_seguiu_a_renumeracao_dos_barramentos",
                    trocas={de: para for de, para in trocas.items() if de != para})
    vivo[BARRAMENTOS_USB_FIELD] = {
        str(bus): pci
        for bus, pci in sorted({**{trocas[b]: p for b, p in antes.items()}, **hoje}.items())
    }
    return vivo


def _nos_enderecos_vivos(
    documento: dict[str, Any], vivos: Mapping[str, str] | None
) -> dict[str, Any] | None:
    do_mapa = _controladores_do_mapa(documento.get("mapa"))
    if not do_mapa or vivos is None:
        return None
    novos = reconhecer_os_controladores(do_mapa, vivos, _familias_gravadas(documento))
    if novos is None:
        return None
    andaram = {antes: depois for antes, depois in novos.items() if antes != depois}
    vivo = dict(documento)
    if andaram:
        vivo["mapa"] = _mapa_reapontado(documento["mapa"], andaram)
        logger.info("maquina_mapa_seguiu_a_renumeracao_do_pci", andaram=andaram)
    familias = {endereco: familia for endereco, familia in vivos.items() if familia}
    if familias:
        vivo[CONTROLADORES_USB_FIELD] = familias
    dos_barramentos = set(_barramentos_gravados(documento).values())
    return _nos_barramentos_de_hoje(vivo, reconhecer_os_controladores(
        dos_barramentos, vivos, _familias_gravadas(documento)) or andaram)


def _placa_gravada(documento: Mapping[str, Any]) -> dict[str, Any] | None:
    gravada = documento.get(PLACA_FIELD)
    if not isinstance(gravada, Mapping):
        return None
    for campo in ("fabricante", "modelo"):
        fato = gravada.get(campo)
        valor = fato.get("valor") if isinstance(fato, Mapping) else None
        if not isinstance(valor, str) or not valor:
            return None
    return dict(gravada)


def conferir_a_placa(
    documento: dict[str, Any],
    placa: Mapping[str, Any] | None,
    controladores: Callable[[], Mapping[str, str] | None] = familias_dos_controladores_usb,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    if placa is None:
        return documento, None
    from hefesto_dualsense4unix.integrations.censo_do_gabinete import serve_para_esta_placa

    secoes = _secoes_deste_computador(documento)
    gravada = _placa_gravada(documento)
    do_mapa = _controladores_do_mapa(documento.get("mapa"))
    if gravada is not None:
        if serve_para_esta_placa({PLACA_FIELD: gravada}, dict(placa)):
            vivos = controladores() if do_mapa else None
            if vivos is None:
                return documento, None
            return (_nos_enderecos_vivos(documento, vivos)
                    or _nos_barramentos_de_hoje(documento)), None
        de_outra_placa = secoes
    elif not secoes:
        return documento, None
    else:
        vivos = controladores() if do_mapa else {}
        if vivos is None:
            return documento, None
        reconhecido = _nos_enderecos_vivos(documento, vivos)
        if reconhecido is not None:
            documento = reconhecido
        de_outra_placa = (
            secoes if do_mapa and reconhecido is None and not do_mapa & set(vivos) else {}
        )
    deste = (*de_outra_placa, *_CAMPOS_DO_USB_DAQUI) if de_outra_placa else ()
    conferido = {campo: valor for campo, valor in documento.items() if campo not in deste}
    conferido[PLACA_FIELD] = _copia_funda(placa)
    if not de_outra_placa:
        return conferido, None
    guardado = {VERSION_FIELD: documento.get(VERSION_FIELD), **de_outra_placa}
    guardado.update({c: documento[c] for c in _CAMPOS_DO_USB_DAQUI if c in documento})
    if gravada is not None:
        guardado[PLACA_FIELD] = gravada
    return conferido, guardado


def _guardas_de_outra_placa() -> list[Path]:
    origem = caminho_da_maquina()
    base = origem.name + _SUFIXO_DE_OUTRA_PLACA
    try:
        nomes = os.listdir(origem.parent)
    except OSError:
        return []
    achadas: list[tuple[int, Path]] = []
    for nome in nomes:
        resto = nome.removeprefix(base + "-")
        if nome == base:
            achadas.append((1, origem.with_name(nome)))
        elif resto != nome and resto.isdigit():
            achadas.append((int(resto), origem.with_name(nome)))
    return [guarda for _, guarda in sorted(achadas, reverse=True)]


def _ler_a_guarda(guarda: Path) -> dict[str, Any] | None:
    try:
        guardado = json.loads(guarda.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        logger.debug("maquina_guarda_nao_lida", guarda=str(guarda), err=str(exc)[:200])
        return None
    return guardado if isinstance(guardado, dict) else None


class GuardasDaRenumeracao(NamedTuple):
    devolvidas: list[Path]
    aposentadas: list[Path]


def devolver_a_guarda_da_renumeracao(
    documento: dict[str, Any],
    placa: Mapping[str, Any] | None,
    controladores: Callable[[], Mapping[str, str] | None] = familias_dos_controladores_usb,
) -> tuple[dict[str, Any], GuardasDaRenumeracao]:
    nada = GuardasDaRenumeracao([], [])
    faltam = [secao for secao in SECOES_DESTE_COMPUTADOR if not documento.get(secao)]
    gravada = _placa_gravada(documento)
    if placa is None or gravada is None:
        return documento, nada
    from hefesto_dualsense4unix.integrations.censo_do_gabinete import serve_para_esta_placa

    if not serve_para_esta_placa({PLACA_FIELD: gravada}, dict(placa)):
        return documento, nada
    devolvidas: list[Path] = []
    aposentadas: list[Path] = []
    vivos: Mapping[str, str] | None = None
    for guarda in _guardas_de_outra_placa():
        guardado = _ler_a_guarda(guarda)
        if (
            guardado is None
            or PLACA_FIELD in guardado
            or guardado.get(VERSION_FIELD) != documento.get(VERSION_FIELD)
        ):
            continue
        do_mapa = _controladores_do_mapa(guardado.get("mapa"))
        if not do_mapa:
            continue
        vivos = controladores() if vivos is None else vivos
        if vivos is None:
            break
        novos = reconhecer_os_controladores(do_mapa, vivos, _familias_gravadas(guardado))
        if novos is None:
            continue
        trazidas = [secao for secao in faltam if guardado.get(secao)]
        if not trazidas:
            aposentadas.append(guarda)
            continue
        documento = dict(documento)
        if "mapa" in trazidas:
            documento.pop(BARRAMENTOS_USB_FIELD, None)
            if dos_barramentos := _barramentos_gravados(guardado):
                documento[BARRAMENTOS_USB_FIELD] = {
                    str(bus): novos.get(pci, pci) for bus, pci in dos_barramentos.items()}
        for secao in trazidas:
            documento[secao] = (
                _mapa_reapontado(guardado[secao], novos)
                if secao == "mapa"
                else _copia_funda(guardado[secao])
            )
        faltam = [secao for secao in faltam if secao not in trazidas]
        devolvidas.append(guarda)
    if devolvidas:
        documento = _nos_enderecos_vivos(documento, vivos) or documento
    return documento, GuardasDaRenumeracao(devolvidas, aposentadas)


def _marcar_as_guardas(guardas: GuardasDaRenumeracao) -> None:
    for lista, sufixo in (
        (guardas.devolvidas, _SUFIXO_DA_GUARDA_DEVOLVIDA),
        (guardas.aposentadas, _SUFIXO_DA_GUARDA_APOSENTADA),
    ):
        for guarda in lista:
            alvo = guarda.with_name(guarda.name + sufixo)
            n = 2
            while alvo.exists():
                alvo = guarda.with_name(f"{guarda.name}{sufixo}-{n}")
                n += 1
            try:
                os.rename(guarda, alvo)
            except OSError as exc:
                logger.warning("maquina_guarda_nao_marcada", guarda=str(guarda),
                               err=str(exc)[:200])
                continue
            logger.warning("maquina_guarda_da_renumeracao_marcada", marcada_em=str(alvo))


def _guardar_o_de_outra_placa(guardado: Mapping[str, Any]) -> Path:
    origem = caminho_da_maquina()
    base = origem.name + _SUFIXO_DE_OUTRA_PLACA
    payload = json.dumps(guardado, ensure_ascii=False, indent=2, sort_keys=True).encode()
    n = 1
    while True:
        alvo = origem.with_name(base if n == 1 else f"{base}-{n}")
        n += 1
        if alvo.exists():
            if _os_mesmos_bytes(alvo, payload):
                return alvo
            continue
        fd = os.open(alvo, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(payload)
        except BaseException:
            with contextlib.suppress(OSError):
                alvo.unlink()
            raise
        break
    logger.warning(
        "maquina_de_outra_placa_guardada",
        guardado_em=str(alvo),
        secoes=sorted(set(guardado) & set(SECOES_DESTE_COMPUTADOR)),
    )
    return alvo


def _os_mesmos_bytes(caminho: Path, payload: bytes) -> bool:
    try:
        return caminho.read_bytes() == payload
    except OSError as exc:
        logger.debug("maquina_de_outra_placa_nao_lida", caminho=str(caminho), err=str(exc)[:200])
        return False


def _guardar_a_copia_de_antes_da_migracao() -> None:
    origem = caminho_da_maquina()
    alvo = origem.parent / (origem.name + _ANTES_DA_MIGRACAO_SUFIXO)
    with contextlib.suppress(OSError):
        if not alvo.exists():
            escrever_inteiro(alvo, origem.read_bytes())


def _guardar_os_bytes_recusados() -> None:
    origem = caminho_da_maquina()
    with contextlib.suppress(OSError):
        alvo = origem.parent / (origem.name + _MAQUINA_INVALIDO_SUFIXO)
        escrever_inteiro(alvo, origem.read_bytes())


def _podar(no: Any) -> Any:
    if not isinstance(no, dict):
        return no
    podado: dict[str, Any] = {}
    for chave, valor in no.items():
        filho = _podar(valor)
        if filho is None or filho == {} or filho == []:
            continue
        podado[chave] = filho
    return podado


class _DocumentoIlegivelError(ValueError):
    def __init__(self, caminho: Path, motivo: str) -> None:
        super().__init__(f"{caminho}: {motivo}")
        self.caminho = caminho
        self.motivo = motivo


_ILEGIVEIS_AVISADOS: dict[str, tuple[int, int]] = {}


def _ler_o_documento_ou_levantar() -> dict[str, Any] | None:
    with _TRAVA_DO_PROMETIDO:
        prometida = _O_QUE_VAI_AO_DISCO.get(str(caminho_da_maquina()))
        if prometida is not None:
            return dict(_copia_funda(prometida.documento))
    return _ler_do_disco_ou_levantar()


def _ler_do_disco_ou_levantar() -> dict[str, Any] | None:
    caminho = caminho_da_maquina()
    try:
        with caminho.open(encoding="utf-8") as fh:
            bruto = json.load(fh)
    except FileNotFoundError:
        return None
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise _DocumentoIlegivelError(caminho, type(exc).__name__) from exc
    if not isinstance(bruto, dict):
        raise _DocumentoIlegivelError(caminho, f"documento {type(bruto).__name__}")
    return bruto


def _ler_documento() -> dict[str, Any] | None:
    try:
        return _ler_o_documento_ou_levantar()
    except _DocumentoIlegivelError as exc:
        try:
            estado = exc.caminho.stat()
            assinatura = (estado.st_mtime_ns, estado.st_size)
        except OSError:
            assinatura = (-1, -1)
        with MAQUINA_AVISO_LOCK:
            novo = _ILEGIVEIS_AVISADOS.get(str(exc.caminho)) != assinatura
            _ILEGIVEIS_AVISADOS[str(exc.caminho)] = assinatura
        if novo:
            logger.warning(
                "maquina_ilegivel", caminho=str(exc.caminho), motivo=exc.motivo
            )
        return None
    except OSError as exc:
        logger.debug("maquina_nao_lida", err=str(exc))
        return None


def _guardar_o_ilegivel(caminho: Path) -> Path:
    base = f"{caminho.name}{_SUFIXO_DO_ILEGIVEL}{time.strftime('%Y%m%d-%H%M%S')}"
    destino = caminho.with_name(base)
    n = 2
    while destino.exists():
        destino = caminho.with_name(f"{base}-{n}")
        n += 1
    os.replace(caminho, destino)
    logger.warning(
        "maquina_ilegivel_guardado", caminho=str(caminho), guardado_em=str(destino)
    )
    return destino


def _a_face_para_o_disco(face: Any) -> Any:
    nome = face.get("nome") if isinstance(face, dict) else None
    if not isinstance(nome, str) or nome not in ID_DO_LUGAR_DE_FABRICA:
        return face
    return {**face, CAMPO_DO_ID_DA_FACE: ID_DO_LUGAR_DE_FABRICA[nome]}


def _com_o_identificador_das_faces(documento: dict[str, Any]) -> dict[str, Any]:
    mapa = documento.get("mapa")
    if not isinstance(mapa, dict) or not isinstance(mapa.get("faces"), list):
        return documento
    faces = [_a_face_para_o_disco(face) for face in mapa["faces"]]
    return {**documento, "mapa": {**mapa, "faces": faces}}


def _escrever(documento: dict[str, Any]) -> None:
    escrever_inteiro(
        caminho_da_maquina(),
        json.dumps(_com_o_identificador_das_faces(documento),
                   ensure_ascii=False, indent=2, sort_keys=True),
        no_disco_depois=True,
    )
