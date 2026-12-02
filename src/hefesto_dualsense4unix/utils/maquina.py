"""``maquina.json`` — o que a MESA é, declarado por quem a montou."""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import re
import threading
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, Final, Literal, NamedTuple

from filelock import FileLock, Timeout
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
from hefesto_dualsense4unix.utils.escrita_inteira import escrever_inteiro
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.lugar import (
    FORMA_DO_CAMINHO,
    FORMA_DO_NO,
    caminho_do_lado_20,
    lugar_reapontado,
    no_do_caminho,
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


class RadioDeclarado(BaseModel):
    """Um aparelho vizinho que divide a faixa de 2,4 GHz com os controles."""

    model_config = ConfigDict(extra="forbid")

    tipo: (
        Literal["wifi", "teclado", "mouse", "webcam", "caixa_de_som", "outro"] | None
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
    """Uma recomendação que o usuário mandou calar — e o arranjo em que a recomendação calou."""

    model_config = ConfigDict(extra="forbid")

    quando: str = ""
    arranjo: str = ""

    @field_validator("quando")
    @classmethod
    def _so_a_data(cls, valor: str) -> str:
        """Só a data, em ISO. Hora não acrescenta nada e é um dado a mais."""
        if valor and not _DATA_ISO.match(valor):
            raise ValueError(f"data {valor!r} não é AAAA-MM-DD")
        return valor

    @field_validator("arranjo")
    @classmethod
    def _assinatura_sem_identidade(cls, valor: str) -> str:
        """Teto de tamanho, e nenhuma sequência com cara de endereço."""
        if len(valor) > _MAXIMO_DO_ARRANJO:
            raise ValueError("assinatura de arranjo longa demais")
        if _DOZE_HEX.search(valor):
            raise ValueError(
                "assinatura de arranjo com cara de serial ou endereço"
            )
        return valor


class MesaDeclarada(BaseModel):
    """Onde a antena está — o que nenhum barramento sabe.

    Corpo humano absorve 2,4 GHz, e nem a altura nem o obstáculo aparecem em
    lugar nenhum do sistema. As duas escolhas existem para que o exame da mesa
    possa explicar um alcance ruim em vez de apenas medi-lo.

    ``ordens_dispensadas`` mora aqui, e não no ``gui_preferences.json``, porque
    dispensar uma ordem é uma afirmação sobre a TOPOLOGIA desta casa — o mesmo
    assunto de ``radios`` e ``altura_da_antena``. O arquivo da janela é da
    JANELA, e dar dois donos possíveis ao mesmo fato é o defeito que a
    CONFIGURAÇÕES-FECHA-01 acabou de curar.
    """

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
        """A chave é o slug da regra, e ``extra="forbid"`` não protege chave."""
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
    """Um conjunto de entradas que a pessoa enxerga JUNTO — "Frente", "Hub"."""

    model_config = ConfigDict(extra="forbid")

    nome: str = ""
    portas: list[str] = Field(default_factory=list)
    perto: bool = False
    alto: bool = False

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
    """Uma entrada do gabinete, pelo número DO USUÁRIO — e tudo o que se sabe da entrada.

    UM REGISTRO SÓ (A-ENTRADA-TEM-UM-REGISTRO-SO-01, 28/09/2026). A entrada
    morava em dois: aqui (o ``caminho`` de barramento deste boot, os nós, o
    nome) e em ``lugares[L]`` (a amarra pelo lugar, com uma cópia do caminho
    como «testemunha»). Todo o resto (a testemunha, as três conferências da
    amarra, a migração preguiçosa do nome, a ordem da troca) existia para
    manter os dois de acordo, e em 26/09 uma troca feita fora do produto
    mexeu num e não no outro. Agora a entrada guarda o ``lugar``, e o
    ``lugares`` saiu do esquema (a migração é :func:`migrar_o_documento`).

    ``lugar`` É A IDENTIDADE, E O ``caminho`` NÃO SE GUARDA
    -------------------------------------------------------

    ``lugar`` é o controlador PCI mais a cadeia de portas (``utils/lugar``, a
    grafia do ``ID_PATH`` do udev): o lugar do metal, que não muda entre boots.
    O caminho de barramento (``3-1.1.4``) carrega o número do barramento, que
    é a ORDEM em que os controladores sobem, e muda com um kernel novo ou uma
    placa a mais. Ele se CALCULA na leitura (:func:`caminho_da_porta`, com os
    controladores deste boot). O :attr:`caminho` deste modelo é o que os nós
    dizem, para quem lê sem a leitura do barramento na mão, e nunca vai ao
    disco.

    Uma declaração que ainda fala em ``caminho`` (o rascunho do mapa da aba
    Conexões, a janela de calibração) continua valendo: o caminho vira o nó
    do buraco (:meth:`_o_caminho_vira_o_buraco`).

    ``filha_de`` é o número da entrada que hospeda a EXTENSÃO. Cabo de extensão
    passivo não tem descritor USB — o dongle na ponta enumera como se estivesse
    na entrada do hub, e nenhuma leitura de ``/sys``, hoje ou nunca, distingue
    os dois casos. Quem sabe é o usuário, porque o usuário disse; não há detecção e não há
    palpite.

    O nome é ``filha_de`` e não "mãe" por construção: "mãe" escrito sem acento
    dentro de string é exatamente o que o portão de acentuação reprova (ver o
    cabeçalho deste módulo).

    ``nos`` É O QUE ALCANÇA A ENTRADA **VAZIA**
    -------------------------------------------

    ``nos`` nomeia o BURACO (``usb1-port5``), e o nó do buraco responde
    ``state=not attached`` com o buraco vazio — MEDIDO em 25/08/2026: 38 nós de
    entrada, todos respondendo ``state`` e ``connect_type``, com e
    sem aparelho. Os nós carregam o número do barramento do boot em que foram
    lidos: com o ``lugar`` na mão, é ele que responde onde a entrada está.

    A lista tem DOIS elementos quando o buraco é 3.x e o kernel publicou o
    ``peer``: um buraco USB 3.0 tem um nó no hub-raiz 2.0 e outro no 3.x, e o
    DualSense (que é 2.0) sempre enumera no lado 2.0. Sem a lista, o produto
    acha que são dois buracos e manda a pessoa se ajoelhar atrás do gabinete
    duas vezes pelo mesmo furo.

    **Entrada vazia não tem entrada aqui.** ``_podar`` tira ``None`` e vazio do
    documento antes de escrever, e a ausência é a resposta "aqui não tem nada"
    — a mesma gramática de "não sei" do arquivo inteiro.
    """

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
        """``liga: extensor`` (até 04/10/2026) é a chave ``extensor`` — a leitura aceita as duas."""
        if not isinstance(valor, Mapping) or valor.get("liga") != "extensor":
            return valor
        corpo = dict(valor)
        corpo["liga"] = None
        corpo["extensor"] = True
        return corpo

    @model_validator(mode="before")
    @classmethod
    def _o_caminho_vira_o_buraco(cls, valor: Any) -> Any:
        """``caminho`` é palavra de quem ESCREVE, e vira o nó do buraco."""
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
        """O caminho do aparelho 2.0 neste buraco, PELOS NÓS — ``None`` sem nó.

        Não vai ao disco (quem grava tira os campos calculados). Quem tem a
        leitura do barramento na mão pergunta a :func:`caminho_da_porta` com os
        controladores deste boot, que é o que responde depois de um boot que
        trocou a ordem dos barramentos.
        """
        return caminho_da_porta(self) or None

    @field_validator("lugar")
    @classmethod
    def _lugar_e_o_do_metal(cls, valor: str | None) -> str | None:
        """O lugar de uma ENTRADA, com a cadeia de portas: ``pci-X`` sozinho é o"""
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
        """Espaço em volta sai; nome vazio é ``None``; até 24 caracteres."""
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
    """O gabinete do usuário, desenhado por ele — o que ``/sys`` não tem como saber."""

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
        """Lugares de entrada, sem repetir, e com o teto das entradas."""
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
    """Um adaptador Bluetooth pelo ENDEREÇO: o nome que o usuário deu a ele.

    ``D-2609-O-ADAPTADOR-TEM-NOME-PROPRIO`` (26/09/2026), pedido para separar
    o nome das entradas do nome dos dispositivos, que se confundiam.
    Revoga a herança da D3: com o adaptador levando o nome da porta, as
    entradas que o usuário numerou no Mapear viraram adaptadores «15» e «13». O
    nome é do APARELHO e vai com ele de porta em porta; o da entrada fica em
    :class:`PortaDeclarada`. O ``Alias`` do BlueZ é a projeção deste campo, e
    quem a escreve é o ``bt_active_mode.sh`` — o escritor único do ``Alias``.

    É O ÚNICO NOME DO ADAPTADOR desde a A-ENTRADA-TEM-UM-REGISTRO-SO-01
    (28/09/2026): os nomes que o adaptador herdava da porta (a D3) ainda
    moravam em ``lugares`` («Centro», «Esquerda», «Direita», contra o «Meio»
    daqui), e saíram na migração (:func:`migrar_o_documento`).

    E A ORDEM DA CAIXA DELE também mora aqui desde então: a posição em que
    o usuário o arrastou na Conexões (25/09/2026: segurar a área do conector e
    arrastar para mudar a ordem entre eles). A ordem morava no
    ``gui_preferences.json``, pela chave do LUGAR (a D3): o terceiro registro
    do mesmo adaptador, e uma chave que mudava quando ele mudava de porta.

    """

    model_config = ConfigDict(extra="forbid")

    nome: str | None = None
    ordem: int | None = Field(default=None, ge=0, le=_TETO_DA_ORDEM_DOS_ADAPTADORES)


TIPOS_DO_APARELHO = (
    "controle", "fone", "caixa", "teclado", "mouse", "celular", "relogio", "acessorio", "outro",
)


class AparelhoDeclarado(BaseModel):
    """O que um aparelho do Bluetooth é, pela palavra da pessoa e pelo ENDEREÇO dele.

    O Bluetooth nem sempre diz o tipo (``Icon``, ``Class`` e ``Appearance`` ausentes), e a linha
    ficava com «?» para sempre. A escolha da pessoa vence a adivinhação e sobrevive à releitura.
    """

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
    """A identidade de um aparelho de entrada, pelo que o kernel diz dele, sem endereço nenhum."""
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
    """Um nó ``eventN`` de ``/sys/class/input``, pelo que o kernel diz dele."""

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
    """O ``PermissionError`` da abertura do nó, dito pela frase do que fazer."""

    def __str__(self) -> str:
        return FRASE_SEM_PERMISSAO_DE_LER


class AparelhoNaoAbreError(OSError):
    """O ``OSError`` da abertura do nó que não é de permissão, dito pela frase do aparelho."""

    def __str__(self) -> str:
        return FRASE_O_APARELHO_NAO_ABRE


class AcionadorNaoAutorizadoError(SemPermissaoDeLerError):
    """O broker serve só o aparelho da lista do root, e a chave deste não está na lista."""

    def __str__(self) -> str:
        return FRASE_O_APARELHO_NAO_FOI_AUTORIZADO


def autorizar_o_acionador(
    chave: str, teclas: Iterable[int] | None = None, *, pkexec: str | None = None,
    ajudante: str | None = None, rodar: Callable[..., Any] | None = None,
) -> str | None:
    """Pela senha de administrador (``pkexec``), abre a lista do root para ``chave``.

    Sem ``teclas``, abre o bilhete de aprender a PRÓXIMA tecla (vale uma tecla e dois minutos);
    com ``teclas``, grava esses códigos na lista. A lista só cresce por aqui.

    Devolve a frase do que faltou, ou None quando a lista aceitou."""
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
    """Pede ao broker que tire ``chave`` da lista (só estreita, sem senha); best effort."""
    from hefesto_dualsense4unix.integrations.hidraw_broker_client import HidrawBrokerClient

    cliente = HidrawBrokerClient(timeout_s=_PRAZO_DO_BROKER_DO_ACIONADOR_S)
    try:
        cliente.retirar_acionador(chave)
    except Exception as exc:
        logger.debug("acionador_retirar_falhou", err=str(exc))
    finally:
        cliente.close()


def frase_da_recusa_de_ler(erro: OSError) -> str:
    """A frase de quem usa para a abertura recusada: a da permissão, ou a do aparelho."""
    return (FRASE_SEM_PERMISSAO_DE_LER if isinstance(erro, PermissionError)
            else FRASE_O_APARELHO_NAO_ABRE)


class AparelhoRetransmitido:
    """O aparelho de entrada que o broker lê e retransmite: só as teclas declaradas chegam.

    Tem a forma que a ponte dos acionadores e a espera da tecla usam do ``evdev.InputDevice``
    (``fd``, ``read_one``, ``active_keys``, ``grab``, ``ungrab``, ``close``), sobre a ponta
    ``SOCK_SEQPACKET`` do fluxo do broker. O ``SYN_DROPPED`` não chega: o broker o resolve e manda
    a diferença das teclas. Leitura em fim de fluxo levanta ``OSError`` (o aparelho saiu)."""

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
        """O próximo evento, ou ``None`` se nada chegou."""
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
    """O fluxo que o broker serviu (a ponta do socket), no formato do leitor do daemon.

    Na recusa (``OSError``), o ``fd`` segue aberto: fechá-lo é de quem chamou."""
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
    """``(fd, motivo)`` do fluxo pelo ``open`` do broker, numa conexão curta; fd None = recusado."""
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
    """O ``/dev/input/<evento>`` aberto pelo evdev, sem prender (quem prende é a ponte, no jogo).

    O nó que o sistema não deixa abrir se pede ao broker pela identidade do aparelho (a
    :func:`chave_do_acionador` que o ``/sys`` diz dele): o broker lê o nó e retransmite só as
    teclas declaradas (:class:`AparelhoRetransmitido`); a permissão do nó não muda e nenhum fd de
    evdev sai dele. ``aprender`` pede a próxima tecla, qualquer uma, e só vale com o bilhete que a
    senha abre (:func:`autorizar_o_acionador` sem teclas). Sem o fluxo, levanta
    ``SemPermissaoDeLerError`` (a frase do que fazer); o nó que some ou não abre levanta
    ``AparelhoNaoAbreError``, com a frase dele."""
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
    """Os nós de evento que o kernel lista, sem abrir nenhum (só ``/sys``)."""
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
    """O mapa de bits de ``capabilities/key``: palavras de ``unsigned long`` em hex, a de cima
    primeiro."""
    import ctypes

    largura = ctypes.sizeof(ctypes.c_ulong) * 8
    palavras = texto.split()
    try:
        return sum(int(p, 16) << (largura * n) for n, p in enumerate(reversed(palavras)))
    except ValueError:
        return 0


def _nao_e_aparelho_de_verdade(no: Path) -> bool:
    """O nó que o kernel marca como soldado na máquina (``removable`` = ``fixed``) ou que nasceu em
    ``/sys/devices/virtual`` (um remapeador ou um ``uinput`` se diz USB sem ser)."""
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
    """Um nó por aparelho USB removível que tem tecla de teclado, sem abrir nenhum (só ``/sys``).

    Fica o aparelho que é teclado (``KEY_A`` no mapa de teclas) no barramento USB e fora do que o
    kernel marca como soldado ou virtual; o mouse, a webcam, os botões do sistema, o touchpad e o
    controle de jogo não têm a tecla. Os nós do mesmo caminho físico (um teclado tem vários
    ``eventN``) viram uma linha só, a do primeiro com a tecla."""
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
    """Um aparelho de entrada que vira fonte de botões de um controle (a linha dele na Conexões).

    ``controle`` é a chave do controle que recebe as teclas (doze hex, a mesma de ``controles``);
    ``teclas`` vai do código da tecla no evdev ao botão do pad virtual daquele controle, um dos
    ``core/remapeamento_de_botao.REMAPEAVEIS``. ``nome`` é o que o kernel diz do aparelho, para a
    tela; quem o acha de novo é a chave. ``{"teclas": {c: None}}`` esquece uma tecla.
    """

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


class ControleDeclarado(BaseModel):
    """O que um controle não anuncia sobre si.

    ``modo`` é a chave física do 8BitDo e afins, escolhida ANTES de ligar e que o
    aparelho não informa. ``botoes`` é só o desenho que aparece na tela — nada é
    remapeado no controle. ``cor`` é texto no arquivo, mas a tela só oferece os nomes
    de fábrica (a lista da Conexões): um nome escrito à mão aqui aparece lá, e não pinta
    nada se o mapa não o conhece. **Eram
    SEIS até 25/08/2026, e passaram a ser TODOS desde a LEX-5**, que trocou a fileira de
    botões por busca — ver ``app/actions/external_controllers.py``,
    ``cores_para_busca``. O número não volta a aparecer aqui de propósito: o
    dono da lista é ``integrations/cor_do_plastico.NOMES_DE_FABRICA``, que desde
    25/09/2026 LÊ o ``docs/data/cores-do-dualsense.csv`` — os sete nomes que ele
    devia ao mapa (``ONDA-CONEXOES-12``) chegaram com a
    O-CONTROLE-NUNCA-VISTO-TEM-NOME-E-COR-01.

    ``cor`` guarda a DECLARAÇÃO do usuário, e só essa. A cor LIDA do aparelho nunca
    chega aqui: em 29/08/2026 mediu-se que a cor lida não é persistida em lugar nenhum
    — ``_chegou_a_cor`` a guarda em memória de sessão e a janela reaprende do
    zero a cada abertura.

    ``microfone`` é a ponte de mic por Bluetooth DAQUELE controle
    (``QUATRO-MICROFONES-01``, 22/08/2026, decisão do produto: por controle). Mora
    aqui, e não no perfil, pela razão do cabeçalho de
    ``daemon/subsystems/bt_mic.py``: um microfone que liga ao trocar de jogo é
    exatamente a surpresa que aquele módulo recusa.

    **OS TRÊS VALORES MUDARAM DE SIGNIFICADO EM 18/09/2026**, por ordem de produto:
    todo controle nasce com tudo, microfone, giroscópio e o resto.

    ==========  =====================================================
    ``None``    ninguém disse nada → **o microfone LIGA**. É um
                DualSense; ter microfone é fato do aparelho.
    ``False``   o usuário desligou. É o ÚNICO registro de que disse não, e
                é o que impede o produto de religar no próximo boot.
    ``True``    ligado — como sempre foi, para quem já declarou.
    ==========  =====================================================

    **FATO SUBSTITUÍDO, e a razão dele continua de pé com outro nome.** Esta
    linha dizia *"Só ``True`` chega ao disco; desligar escreve ``None``, porque
    'nunca pedi' e 'não quero' deixam a ponte no chão do mesmo jeito — e um
    ``false`` gravado seria um valor de catálogo para o silêncio"*. Era verdade
    enquanto o default FOSSE o silêncio. Invertido o default, ``None`` deixou
    de ser um jeito de desligar: seria o botão que não desliga. O medo que a
    regra velha protegia — o default entrando disfarçado de escolha do usuário — hoje
    se protege pelo outro lado: é o ``false`` no disco que impede o produto de
    decidir sozinho por cima do usuário.
    """

    model_config = ConfigDict(extra="forbid")

    modo: Literal["xinput", "dinput", "switch"] | None = None
    botoes: Literal["xbox", "nintendo"] | None = None
    cor: str | None = None
    microfone: bool | None = None
    economia: bool | None = None
    microfone_mudo: bool | None = None
    nome: str | None = None
    apoia: str | None = None

    @field_validator("apoia")
    @classmethod
    def _apoia_e_a_chave_de_um_controle(cls, valor: str | None) -> str | None:
        """O controle que este apoia, como a chave de ``controles`` (doze hex); vazio é ``None``."""
        if valor is None:
            return None
        if not valor.strip():
            return None
        chave = chave_do_controle(valor)
        if chave is None:
            raise ValueError("apoia: não é o endereço de um controle")
        return chave

    @field_validator("nome")
    @classmethod
    def _nome_aparado_e_do_tamanho_do_alias(cls, valor: str | None) -> str | None:
        """Espaço em volta sai; nome vazio é ``None`` — "o usuário não deu nome"."""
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
        """O nome dado ao plástico: aparado, até 248 bytes e sem caractere de controle."""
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
    """Um lançador ou emulador que o USUÁRIO acrescentou — ou onde um de fábrica está."""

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
        """Um lançador sem ``atalhos`` **e** sem ``comandos`` é INACHÁVEL."""
        if not self.atalhos and not self.comandos:
            raise ValueError(
                f"o lançador {self.rotulo!r} não diz onde procurar: sem um "
                "`.desktop` em `atalhos` nem um comando em `comandos` a busca "
                "nunca o acha, e o cartão dele diz «não localizei» para sempre"
            )
        return self


class OrcamentoDeclarado(BaseModel):
    """O teto da mesa inteira — as abas seguem mandando, só não passam daqui.

    A chave é ``max``, nunca o rótulo ``"Máximo"``: o valor é o mesmo de
    ``profiles/schema.py:34`` (``RUMBLE_CUSTOM_MULT_MAX``), e o rótulo de tela sai de
    ``_POLICY_LABEL`` (``app/actions/rumble_actions.py:68-73``). Gravar o rótulo faria o
    ``extra="forbid"`` recusar o DOCUMENTO INTEIRO, e o sintoma na tela seria
    "não consegui gravar", não "valor inválido".
    """

    model_config = ConfigDict(extra="forbid")

    teto: Literal["economia", "balanceado", "max", "auto"] | None = None


class GestoDeclarado(BaseModel):
    """O que o usuário escolheu para UM gesto do controle (OS-GESTOS-DO-CONTROLE-01).

    ``faz`` é um token de ``core/acoes_do_gesto.ACOES``; ``script`` é o caminho
    do arquivo escolhido, e só existe com ``faz == "script"``. A forma é
    conferida aqui; a conferência do ARQUIVO (dono, permissão, ``#!``) é de
    ``acoes_do_gesto.conferir_o_script``, que a tela chama ao escolher e o
    daemon chama ao rodar — o disco muda entre as duas, e o esquema não lê
    disco.
    """

    model_config = ConfigDict(extra="forbid")

    faz: str
    script: str | None = None
    removido: bool | None = None

    @model_validator(mode="before")
    @classmethod
    def _so_o_script_guarda_caminho(cls, valor: Any) -> Any:
        """Trocar o script por outro ato larga o caminho."""
        from hefesto_dualsense4unix.core.acoes_do_gesto import SCRIPT

        if isinstance(valor, Mapping) and valor.get("faz") != SCRIPT and "script" in valor:
            return {k: v for k, v in valor.items() if k != "script"}
        return valor

    @model_validator(mode="after")
    def _o_token_e_o_caminho_tem_forma(self) -> GestoDeclarado:
        from hefesto_dualsense4unix.core.acoes_do_gesto import (
            ACOES,
            MAXIMO_DO_CAMINHO,
            SCRIPT,
        )

        if self.faz not in ACOES:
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
    "leds", "speaker", "mic", "rumble", "sensores", "ativacao", "analogicos",  # (noqa-acento)
    "triggers",
)

CAMPOS_DO_CONTROLE_NO_COMPUTADOR: dict[str, tuple[str, ...]] = {"triggers": ("intensidade",)}

CAMPOS_GUARDADOS_POR_CONTROLE_NO_COMPUTADOR: dict[str, tuple[str, ...]] = {
    "triggers": ("intensidade", "left", "right")}

CAMPOS_GLOBAIS_DO_GATILHO_NO_COMPUTADOR: tuple[str, ...] = ("modo",)


class MouseDoComputador(BaseModel):
    """As velocidades do mouse emulado e o perfil de point and click; o liga é do jogo."""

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
    """O arranjo do Point and click do próprio computador: botões e teclas, sem perfil."""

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
    """O «todo controle» do computador: o que vale em todo controle, e no novo."""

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
        """O efeito é de cada controle: do gatilho global, o computador guarda só o modo."""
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
        """Os botões e as teclas passam pelas regras do perfil, que é o dono de ambos."""
        if self.button_actions is None and self.key_bindings is None:
            return self
        Profile.model_validate({
            "name": "computador",
            "match": {"type": "any"},
            "button_actions": self.button_actions,
            "key_bindings": self.key_bindings,
        })
        return self


class ComputadorDeclarado(BaseModel):
    """O padrão do computador: ``global`` e cada controle pela identidade."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    global_: ComputadorGlobal = Field(default_factory=ComputadorGlobal, alias="global")
    controles: dict[str, ControllerOverrides] = Field(default_factory=dict)
    migrado: bool | None = None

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
        if self.migrado is not None:
            saida["migrado"] = self.migrado
        return saida


class MaquinaConfig(BaseModel):
    """O documento inteiro. Nasce todo em "não sei", e é assim que ele é útil."""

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
        """A chave é o slug do perfil; ``{"comandos_dos_eventos": {s: None}}`` esquece o comando."""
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
        """``{"lancadores": {"x": None}}`` **APAGA** o ``x``. É o único desfazer."""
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
        """A chave é o endereço em doze hex; ``{"adaptadores": {c: None}}`` esquece."""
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
        """A chave é o endereço em doze hex; ``{"aparelhos": {c: None}}`` esquece a escolha."""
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
        """A chave é a :func:`chave_do_acionador`; ``{"acionadores": {c: None}}`` esquece."""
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
        """A chave é um gesto do controle; ``{"gestos": {g: None}}`` esquece a escolha.

        Os de fábrica e os novos (`acoes_do_gesto.TODOS_OS_GESTOS`). Só um gesto de fábrica com
        combo pode ser ``removido``: o PS sozinho não é combo, e o novo sai por ``None``.
        """
        if not isinstance(valor, Mapping):
            return valor
        from hefesto_dualsense4unix.core.acoes_do_gesto import (
            GESTO_DO_PS,
            GESTOS,
            TODOS_OS_GESTOS,
        )

        vivos = {k: v for k, v in valor.items() if v is not None}
        for chave, declarado in vivos.items():
            if chave not in TODOS_OS_GESTOS:
                raise ValueError(f"{chave!r} não é um dos gestos do controle")
            tirado = (declarado.get("removido") if isinstance(declarado, Mapping)
                      else getattr(declarado, "removido", None))
            if tirado and (chave not in GESTOS or chave == GESTO_DO_PS):
                raise ValueError(f"{chave!r} não é um gesto de fábrica que se remove")
        return vivos


def entradas_do_mapa(mapa: MapaDaMesa) -> frozenset[str]:
    """Todo número de entrada do desenho — das faces e das entradas avulsas."""
    numeros = {numero for face in mapa.faces for numero in face.portas}
    numeros.update(mapa.portas)
    return frozenset(numeros)


def entrada_do_lugar(maquina: MaquinaConfig, lugar: str) -> str | None:
    """O número DO USUÁRIO para este lugar — ``None`` quando nenhuma entrada o guarda."""
    if not lugar:
        return None
    achadas = [numero for numero, porta in maquina.mapa.portas.items() if porta.lugar == lugar]
    return achadas[0] if len(achadas) == 1 else None


def lugar_da_entrada(maquina: MaquinaConfig, numero: str) -> str | None:
    """O lugar que a entrada ``numero`` guarda — o inverso de :func:`entrada_do_lugar`."""
    porta = maquina.mapa.portas.get(numero)
    if porta is None or not porta.lugar:
        return None
    return porta.lugar if entrada_do_lugar(maquina, porta.lugar) == numero else None


def caminho_da_porta(
    porta: PortaDeclarada, controladores: Mapping[int, str] | None = None
) -> str:
    """O caminho do aparelho 2.0 nesta entrada NESTE boot — ``""`` quando não se sabe."""
    if porta.lugar and controladores:
        do_lugar = caminhos_do_lugar(porta.lugar, controladores)
        if do_lugar:
            return do_lugar[0]
    return caminho_do_lado_20(porta.nos)


def caminhos_da_porta(
    porta: PortaDeclarada, controladores: Mapping[int, str] | None = None
) -> tuple[str, ...]:
    """Os caminhos em que um aparelho desta entrada pode estar agora."""
    principal = caminho_da_porta(porta, controladores)
    pelos_nos = [c for c in (caminho_do_no(no) for no in porta.nos) if c]
    if principal and principal != caminho_do_lado_20(porta.nos):
        return (principal,)
    return tuple(dict.fromkeys([c for c in (principal, *pelos_nos) if c]))


_ANTES_DA_MIGRACAO_SUFIXO = ".com-os-lugares"


def migrar_o_documento(bruto: Mapping[str, Any]) -> dict[str, Any]:
    """O documento com UM registro por entrada. Pura, inteira e idempotente.

    Leva o que morava em ``lugares`` para dentro do ``mapa``, e o ``caminho``
    de cada entrada para os ``nos``:

    1. A AMARRA QUE VALE: ``lugares[L].entrada = N`` vira
       ``mapa.portas[N].lugar = L`` quando o ``mapa`` concorda com a amarra — as
       conferências que a leitura sem controladores fazia a cada pergunta
       (``entrada_do_lugar`` até 28/09), feitas uma vez: a entrada está no
       desenho, nenhum outro lugar diz ser essa entrada, e a entrada não tem caminho ou
       tem o da testemunha (``lugares[L].caminho``). Sem testemunha e com
       caminho, "não sei": a cadeia de portas sozinha confunde duas
       portas-raiz de mesmo número em controladores diferentes
       (ENTRADA-A-ENTRADA-02), e o Mapear reaprende o lugar.
    2. A AMARRA QUE ANDOU: a testemunha que o ``mapa`` pôs noutra entrada (o
       buraco andou sem a amarra, como na troca feita fora do produto em
       26/09) leva a amarra para a ENTRADA, que é o que o reparo à mão fez.
    3. O NOME de verdade da amarra que vale vai para ``portas[N].nome``, se a
       posição ainda não tem nome próprio (o nome é da posição,
       D-2609-O-NOME-E-DA-POSICAO) — a mesma relação que a reserva da leitura
       usava, então a tela não muda. O número usado como nome
       (``nome_que_vale`` = ``None``) não vai. Um nome de mais de 24
       caracteres BLOQUEIA a migração daquele lugar, que fica em ``lugares``
       como estava, e o log diz qual entrada: nada se trunca calado.
    4. O «NÃO ALCANÇO» (``fora``) vai para ``mapa.fora``.
    5. O NOME DE UM LUGAR SEM ENTRADA QUE VALHA sai, e o log diz quais: é o
       nome que o adaptador herdava da porta (a D3, revogada em 26/09; o dele
       mora em ``adaptadores``), ou o de uma amarra caducada, que a tela já não
       mostrava. A cópia de antes (``.com-os-lugares``) os guarda.
    6. O ``caminho`` de cada entrada vira o nó do buraco
       (``utils/lugar.no_do_caminho``) e sai: ele se calcula na leitura. O de
       forma torta fica, para o esquema o recusar com o resgate de sempre.

    Sem ``lugares`` e sem ``caminho``, devolve uma cópia igual.
    """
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
    """``liga: extensor`` vira ``extensor: true``, e a ponta antiga se funde na entrada.

    O extensor deixou de ser «o que tem na entrada» (04/10/2026): é uma chave da porta, e o
    aparelho que está ali continua dito ali. A entrada-filha que o desenho antigo criava
    para a ponta (``Na``, ``filha_de = N``) não tem mais o que guardar: o aparelho enumera no
    buraco da ``N``, então os nós, o lugar, a velocidade, o hub e o nome que só a ponta tinha
    passam para a ``N`` quando a ``N`` não os tem, quem pendia da ponta passa a pender da ``N``, e
    a ponta sai. Nada fica só na cópia de antes, que não se refaz se outra migração já a
    escreveu. Idempotente.
    """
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
    """Os passos 1 a 5 de :func:`migrar_o_documento`. Devolve os bloqueados."""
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
    """O passo 6 de :func:`migrar_o_documento`, numa entrada."""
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


def _trava_entre_processos(*, esperar: bool = True) -> contextlib.AbstractContextManager[object]:
    """O ``FileLock`` de ``maquina.json.lock``: o ciclo ler-fundir-gravar de um processo inteiro.

    O serviço e a janela gravam o mesmo documento; a trava de fio (``MAQUINA_FILE_LOCK``) entra
    por dentro desta. Sem ``esperar``, a trava ocupada levanta ``filelock.Timeout`` na hora.
    """
    caminho = caminho_da_maquina()
    trava = FileLock(str(caminho.with_name(caminho.name + ".lock")))
    return trava.acquire(blocking=esperar)


def _no_laco_asyncio() -> bool:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


def caminho_da_maquina() -> Path:
    """Path do ``maquina.json`` — import LAZY de ``config_dir``.

    Lazy porque resolver ``config_dir()`` no topo do módulo mata o monkeypatch da
    bateria: ``app/gui_prefs.py:19`` é a cicatriz exata dessa escolha, e é por essa escolha
    que aquele módulo é inisolável em teste.
    """
    from hefesto_dualsense4unix.utils.xdg_paths import config_dir

    return config_dir(ensure=True) / _MAQUINA_FILE


def fundir_declaracao(
    base: Mapping[str, Any] | None, declaracao: Mapping[str, Any]
) -> dict[str, Any]:
    """``base`` com ``declaracao`` por cima, fundindo dicionário com dicionário."""
    fundido: dict[str, Any] = _copia_funda(base or {})
    for chave, valor in declaracao.items():
        anterior = fundido.get(chave)
        if isinstance(valor, Mapping) and isinstance(anterior, Mapping):
            fundido[chave] = fundir_declaracao(anterior, valor)
        else:
            fundido[chave] = _copia_funda(valor) if isinstance(valor, Mapping) else valor
    return fundido


def carregar_maquina() -> MaquinaConfig:
    """A declaração do disco. **Nunca levanta** — no pior caso, tudo em "não sei"."""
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
    """O que o ``maquina.json`` diz do servidor DSU: ligado ou não, e a porta."""

    ligado: bool
    porta: int


def servidor_dsu_declarado() -> ServidorDsuDeclarado:
    """``"servidor_dsu": {"ligado": bool, "porta": int}``, campo de topo do documento.

    **Nasce ligado**: ausente, ``null``, torto ou ilegível vale ligado na 26760;
    só ``"ligado": false`` desliga. É uma chave que o schema não conhece de
    propósito, e por isso não sobe a ``version``: ``_so_o_que_o_schema_conhece``
    a ignora na leitura e a gravação a devolve ao arquivo. **Nunca levanta.**
    """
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
    """O que a gravação fez — ``gravou`` e o que a gravação teve de deixar para trás."""

    gravou: bool
    descartados: tuple[str, ...]


def gravar_maquina(declaracao: Mapping[str, Any]) -> bool:
    """:func:`gravar_maquina_com_descartes` sem a lista — ``True`` = gravou."""
    return gravar_maquina_com_descartes(declaracao).gravou


def gravar_o_computador(computador: Mapping[str, Any]) -> bool:
    """Troca o padrão do computador INTEIRO pelo ``computador`` dado."""
    return gravar_maquina_com_descartes(
        {"computador": dict(computador)}, substituir=("computador",)
    ).gravou


def gravar_rascunho_da_mesa(declaracao: Mapping[str, Any]) -> bool:
    """Grava a seção ``mesa`` como RASCUNHO — sem o gesto de "Aplicar" atrás."""
    return gravar_maquina({"mesa": dict(declaracao)})


def gravar_maquina_com_descartes(
    declaracao: Mapping[str, Any], *, substituir: Sequence[str] = ()
) -> ResultadoDaGravacao:
    """Funde a declaração PARCIAL no documento do disco, sob a trava entre processos."""
    MaquinaConfig.model_validate(dict(declaracao))
    with _trava_entre_processos(), MAQUINA_FILE_LOCK:
        try:
            bruto = _ler_o_documento_ou_levantar() or {}
        except _DocumentoIlegivelError as exc:
            _guardar_o_ilegivel(exc.caminho)
            bruto = {}
        except OSError as exc:
            logger.warning(
                "maquina_save_recusado_arquivo_nao_lido",
                caminho=str(caminho_da_maquina()),
                err=str(exc)[:200],
            )
            return ResultadoDaGravacao(False, ())
        if bruto and bruto.get(VERSION_FIELD) != MAQUINA_SCHEMA_VERSION:
            logger.warning(
                "maquina_save_recusado_schema_desconhecido",
                versao_arquivo=bruto.get(VERSION_FIELD),
            )
            return ResultadoDaGravacao(False, ())
        if bruto:
            migrado = migrar_o_documento(bruto)
            if migrado != bruto:
                _guardar_a_copia_de_antes_da_migracao()
                bruto = migrado
        placa = placa_daqui()
        bruto, de_outra_placa = conferir_a_placa(bruto, placa)
        if de_outra_placa is not None:
            try:
                _guardar_o_de_outra_placa(de_outra_placa)
            except OSError as exc:
                logger.warning("maquina_save_recusado_de_outra_placa", err=str(exc)[:200])
                return ResultadoDaGravacao(False, ())
        bruto, guardas = devolver_a_guarda_da_renumeracao(bruto, placa)
        descartados: tuple[str, ...] = ()
        try:
            atual = MaquinaConfig.model_validate(_so_o_que_o_schema_conhece(bruto))
        except ValidationError as exc:
            _guardar_os_bytes_recusados()
            atual, descartados = _o_que_ainda_vale(bruto)
            logger.warning(
                "maquina_documento_em_disco_invalido",
                err=str(exc),
                descartados=list(descartados),
            )
        base = atual.model_dump(mode="json", exclude=_SEM_OS_CALCULADOS)
        for campo in substituir:
            base.pop(campo, None)
        fundido = MaquinaConfig.model_validate(fundir_declaracao(base, declaracao))
        documento = {
            campo: valor
            for campo, valor in bruto.items()
            if campo not in MaquinaConfig.model_fields
        }
        documento.update(
            _podar(fundido.model_dump(mode="json", exclude=_SEM_OS_CALCULADOS))
        )
        documento[VERSION_FIELD] = MAQUINA_SCHEMA_VERSION
        if (
            placa is not None
            and PLACA_FIELD not in documento
            and not _secoes_deste_computador(bruto)
            and _secoes_deste_computador(documento)
        ):
            documento[PLACA_FIELD] = _copia_funda(placa)
        _escrever(documento)
        _marcar_as_guardas(guardas)
        logger.debug("maquina_gravada", campos=sorted(declaracao))
    return ResultadoDaGravacao(True, descartados)


def chave_do_controle(endereco: object) -> str | None:
    """``aa:bb:…`` ou doze hex → a chave de ``controles`` (doze hex minúsculos)."""
    if not isinstance(endereco, str):
        return None
    chave = endereco.strip().lower().replace(":", "").replace("-", "")
    if not _CHAVE_DE_CONTROLE.match(chave) or chave.startswith(_OCTETO_SINTETIZADO):
        return None
    return chave


def chave_do_adaptador(endereco: object) -> str | None:
    """``AA:BB:…`` → a chave de ``adaptadores`` (doze hex minúsculos), ou ``None``."""
    if not isinstance(endereco, str):
        return None
    chave = endereco.strip().lower().replace(":", "").replace("-", "")
    return chave if _CHAVE_DE_CONTROLE.match(chave) else None


def nome_dado_ao_adaptador(maquina: MaquinaConfig | None, endereco: object) -> str:
    """O nome que o usuário deu a este adaptador — ``""`` quando não deu."""
    chave = chave_do_adaptador(endereco)
    if maquina is None or chave is None:
        return ""
    declarado = (maquina.adaptadores or {}).get(chave)
    return str(getattr(declarado, "nome", "") or "")


def ordem_dos_adaptadores(maquina: MaquinaConfig | None) -> list[str]:
    """As chaves dos adaptadores na ordem que o usuário arrastou, de cima para baixo."""
    if maquina is None:
        return []
    postos = [
        (declarado.ordem, chave)
        for chave, declarado in (maquina.adaptadores or {}).items()
        if declarado.ordem is not None
    ]
    return [chave for _ordem, chave in sorted(postos)]


def guardar_ordem_dos_adaptadores(enderecos: Sequence[str]) -> list[str]:
    """Grava a ordem que o usuário arrastou, pelo ENDEREÇO de cada adaptador."""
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


def nomes_dos_controles(maquina: MaquinaConfig) -> dict[str, str]:
    """``{chave de controle: o nome que o usuário deu}`` — só quem tem nome."""
    return {
        chave: declarado.nome
        for chave, declarado in (maquina.controles or {}).items()
        if declarado.nome
    }


def gravar_o_nome_do_controle(endereco: str, nome: str | None) -> bool:
    """Grava (ou, com ``None``/vazio, esquece) o nome que o usuário deu. **Nunca levanta.**"""
    chave = chave_do_controle(endereco)
    if chave is None:
        return False
    valor = (nome or "").strip() or None
    try:
        return gravar_maquina({"controles": {chave: {"nome": valor}}})
    except (ValueError, OSError) as exc:
        logger.warning("maquina_nome_do_controle_nao_gravou", err=str(exc)[:200])
        return False


def apoios_declarados(maquina: MaquinaConfig | None) -> dict[str, str]:
    """``{chave de quem apoia: chave de quem é apoiado}``; só o par que se sustenta.

    Um controle não apoia a si mesmo, e quem apoia outro não é apoiado por um terceiro: o
    primeiro par (na ordem das chaves) vence e o que o contradiz fica de fora.
    """
    if maquina is None:
        return {}
    pedidos = {
        chave: declarado.apoia
        for chave, declarado in sorted((maquina.controles or {}).items())
        if declarado.apoia and declarado.apoia != chave
    }
    pares: dict[str, str] = {}
    for apoio, principal in pedidos.items():
        if apoio in pares.values() or principal in pares:
            continue
        pares[apoio] = principal
    return pares


def mudo_do_microfone(
    endereco: object, maquina: MaquinaConfig | None = None
) -> bool | None:
    """O mudo que o usuário deixou no microfone DESTE controle. **Nunca levanta.**"""
    chave = chave_do_controle(endereco)
    if chave is None:
        return None
    if maquina is None:
        maquina = carregar_maquina()
    declarado = (maquina.controles or {}).get(chave)
    valor = getattr(declarado, "microfone_mudo", None)
    return valor if isinstance(valor, bool) else None


def gravar_o_mudo_do_microfone(endereco: object, mudo: bool) -> bool:
    """Grava o mudo do microfone deste controle. **Nunca levanta.**"""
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
    """A chave de ``comandos_dos_eventos``: o slug do nome, o arquivo que o produto grava e lê."""
    if not isinstance(nome, str):
        return None
    try:
        chave = slugify(nome)
    except ValueError:
        chave = ""
    return chave if _SLUG_DO_PERFIL.match(chave) else None


def comando_do_evento(nome: object, maquina: MaquinaConfig | None = None) -> str:
    """O «Meu comando» que este computador guarda para o perfil ``nome``. **Nunca levanta.**"""
    chave = chave_do_comando(nome)
    if chave is None:
        return ""
    if maquina is None:
        maquina = carregar_maquina()
    return maquina.comandos_dos_eventos.get(chave, "")


def gravar_os_comandos_dos_eventos(por_nome: Mapping[str, str | None]) -> bool:
    """Grava ``{nome do perfil: comando}``; vazio ou ``None`` esquece. **Nunca levanta.**"""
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
    """Cópia dos dicionários aninhados, para a fusão nunca escrever no de origem."""
    if isinstance(no, Mapping):
        return {chave: _copia_funda(valor) for chave, valor in no.items()}
    return no


def _so_o_que_o_schema_conhece(bruto: Mapping[str, Any]) -> dict[str, Any]:
    """O documento sem as chaves de topo que uma versão futura acrescentou."""
    return {
        campo: valor
        for campo, valor in bruto.items()
        if campo in MaquinaConfig.model_fields
    }


def _o_que_ainda_vale(bruto: Mapping[str, Any]) -> tuple[MaquinaConfig, tuple[str, ...]]:
    """O documento sem os CAMPOS que o schema recusa — o resto sobrevive."""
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
    """Cada campo validado sozinho no ``modelo``: o torto e o desconhecido saem."""
    return {
        chave: dado
        for chave, dado in valor.items()
        if isinstance(chave, str) and _passa(modelo, {chave: dado})
    }


def _a_entrada_que_ainda_vale(porta: Any) -> Any:
    """A entrada sem o campo torto; ``None`` quando nada da entrada sobra de pé."""
    if _passa(PortaDeclarada, porta):
        return porta
    if not isinstance(porta, Mapping):
        return None
    limpa = _so_os_campos_que_passam(PortaDeclarada, porta)
    return limpa if limpa and _passa(PortaDeclarada, limpa) else None


def _a_face_que_ainda_vale(face: Any) -> Any:
    """A face sem o campo torto e sem o número de entrada torto."""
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
    """O ``mapa`` com cada entrada e cada face resgatadas uma a uma."""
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
    """Cada controle com os campos que passam sozinhos; ``None`` quando nenhum fica de pé.

    O campo torto de um controle (um ``cor`` com caractere de controle) sai sozinho: o resto
    daquele controle e os outros controles seguem declarados."""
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
    """O ``computador`` com cada seção global e cada controle validados sozinhos."""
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
    if isinstance(computador.get("migrado"), bool):
        saida["migrado"] = computador["migrado"]
    return saida


def _migrar_no_disco(bruto: dict[str, Any]) -> dict[str, Any]:
    """:func:`migrar_o_documento` e :func:`conferir_a_placa` na leitura, e o arquivo regravado.

    A regravação relê e grava sob a trava entre processos. Dentro do laço asyncio, nenhuma
    espera pela trava de outro (``D-3110-O-LACO-DO-DAEMON-NUNCA-ESPERA-TRAVA-DE-OUTRO``): ocupada, a
    leitura devolve o migrado sem gravar, e a próxima leitura fora do laço grava.
    """
    placa = placa_daqui()
    migrado, _ = conferir_a_placa(migrar_o_documento(bruto), placa)
    migrado, guardas = devolver_a_guarda_da_renumeracao(migrado, placa)
    if migrado == bruto and not guardas.aposentadas:
        return bruto
    try:
        with _trava_entre_processos(esperar=not _no_laco_asyncio()), MAQUINA_FILE_LOCK:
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
    except Timeout:
        logger.debug("maquina_migracao_espera_a_trava_de_outro")
    except Exception as exc:
        logger.warning("maquina_migracao_nao_gravou", err=str(exc)[:200])
    return migrado


def _raiz_do_sys() -> str:
    return os.environ.get(RAIZ_DO_SYS_ENV) or "/sys"


def placa_daqui() -> dict[str, Any] | None:
    """O fabricante e o modelo da placa-mãe, lidos uma vez por processo; ``None`` se não se leem.

    Sem ``HEFESTO_RAIZ_DO_SYS``, a raiz do DMI é a do ``ler_a_placa``, o dono da raiz.
    """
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
    """O ``vendor:device`` de cada controlador USB vivo, pelo PCI; ``None`` sem ``/sys/bus/pci``."""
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
    """O controlador PCI de cada ``lugar`` do mapa: das entradas e do ``fora``."""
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


def _nos_enderecos_vivos(
    documento: dict[str, Any], vivos: Mapping[str, str] | None
) -> dict[str, Any] | None:
    """O documento no endereço vivo de cada controlador do mapa; ``None`` sem reconhecê-los."""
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
    return vivo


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
    """O documento que vale nesta placa, e o que ele trouxe de outra (``None`` se nada).

    O ``mapa``, a ``mesa`` e os ``adaptadores`` descrevem o computador. Com a
    ``placa`` gravada diferente da lida, os três saem. Sem ``placa`` gravada, o
    mapa é o juiz: os controladores dele reconhecidos aqui pelo que a renumeração
    do PCI não muda (``utils/lugar.reconhecer_os_controladores``) ficam, com os
    lugares nos endereços vivos; nenhum reconhecido e nenhum endereço vivo, os três
    saem. Placa ou ``/sys/bus/pci`` que não se leem não carimbam e não esvaziam.
    """
    if placa is None:
        return documento, None
    from hefesto_dualsense4unix.integrations.censo_do_gabinete import serve_para_esta_placa

    secoes = _secoes_deste_computador(documento)
    gravada = _placa_gravada(documento)
    do_mapa = _controladores_do_mapa(documento.get("mapa"))
    if gravada is not None:
        if serve_para_esta_placa({PLACA_FIELD: gravada}, dict(placa)):
            vivos = controladores() if do_mapa else None
            return _nos_enderecos_vivos(documento, vivos) or documento, None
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
    deste = (*de_outra_placa, CONTROLADORES_USB_FIELD) if de_outra_placa else ()
    conferido = {campo: valor for campo, valor in documento.items() if campo not in deste}
    conferido[PLACA_FIELD] = _copia_funda(placa)
    if not de_outra_placa:
        return conferido, None
    guardado = {VERSION_FIELD: documento.get(VERSION_FIELD), **de_outra_placa}
    if CONTROLADORES_USB_FIELD in documento:
        guardado[CONTROLADORES_USB_FIELD] = documento[CONTROLADORES_USB_FIELD]
    if gravada is not None:
        guardado[PLACA_FIELD] = gravada
    return conferido, guardado


def _guardas_de_outra_placa() -> list[Path]:
    """As guardas ``.de-outra-placa`` ao lado do documento, da mais nova para a mais velha."""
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
    """As guardas que voltaram ao documento e as que serviriam, mas ele já tem as seções."""

    devolvidas: list[Path]
    aposentadas: list[Path]


def devolver_a_guarda_da_renumeracao(
    documento: dict[str, Any],
    placa: Mapping[str, Any] | None,
    controladores: Callable[[], Mapping[str, str] | None] = familias_dos_controladores_usb,
) -> tuple[dict[str, Any], GuardasDaRenumeracao]:
    """O documento com o que a renumeração do PCI tirou dele, e o destino de cada guarda.

    Serve só a guarda sem ``placa`` (tirada pelo mapa, não pela troca de placa), com o
    documento gravado nesta placa e TODOS os controladores do mapa guardado reconhecidos aqui;
    cada seção volta só se o documento não a tem. Depois de o documento ser gravado, a guarda
    devolvida ganha o sufixo ``.devolvida`` e a que serviria sem ter o que trazer (nenhuma seção
    guardada falta ao documento) ganha ``.aposentada``: nenhuma volta mais, e a seção esvaziada
    depois segue vazia. A guarda que não se reconhece aqui fica.
    """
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
    """Grava o que veio de outra placa ao lado, em ``.de-outra-placa``, sem sobrescrever.

    A mesma guarda já gravada não ganha outro arquivo: a leitura que não regrava o
    ``maquina.json`` (disco cheio, dois processos na mesma primeira leitura) volta aqui.
    """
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
    """Copia o arquivo de antes da migração para ``maquina.json.com-os-lugares``."""
    origem = caminho_da_maquina()
    alvo = origem.parent / (origem.name + _ANTES_DA_MIGRACAO_SUFIXO)
    with contextlib.suppress(OSError):
        if not alvo.exists():
            escrever_inteiro(alvo, origem.read_bytes())


def _guardar_os_bytes_recusados() -> None:
    """Copia o documento recusado para ``maquina.json.invalido``."""
    origem = caminho_da_maquina()
    with contextlib.suppress(OSError):
        alvo = origem.parent / (origem.name + _MAQUINA_INVALIDO_SUFIXO)
        escrever_inteiro(alvo, origem.read_bytes())


def _podar(no: Any) -> Any:
    """Tira do documento o que é silêncio: ``None``, dicionário e lista vazios."""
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
    """O ``maquina.json`` existe e não se lê como um objeto JSON."""

    def __init__(self, caminho: Path, motivo: str) -> None:
        super().__init__(f"{caminho}: {motivo}")
        self.caminho = caminho
        self.motivo = motivo


_ILEGIVEIS_AVISADOS: dict[str, tuple[int, int]] = {}


def _ler_o_documento_ou_levantar() -> dict[str, Any] | None:
    """O objeto JSON do disco; ``None`` só quando o arquivo NÃO EXISTE.

    Levanta :class:`_DocumentoIlegivelError` quando o conteúdo não se lê como objeto
    e deixa passar o ``OSError`` (permissão, disco): quem escreve precisa saber
    a diferença entre «ausente», «ilegível» e «não consegui olhar».
    """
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
    """O JSON do disco quando ele é um objeto; ``None`` em qualquer outro caso.

    O ilegível sai no diário uma vez por processo e por mudança do arquivo
    (``maquina_ilegivel``, com o caminho): a leitura segue em «não sei», e a
    gravação é quem guarda o arquivo antes de escrever por cima.
    """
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
    """Move o arquivo ilegível para o lado (``<nome>.ilegivel-<data>``)."""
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


def _escrever(documento: dict[str, Any]) -> None:
    """O documento inteiro no disco, ou o de antes intacto (:func:`escrever_inteiro`)."""
    escrever_inteiro(
        caminho_da_maquina(),
        json.dumps(documento, ensure_ascii=False, indent=2, sort_keys=True),
        no_disco_depois=True,
    )
