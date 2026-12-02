"""O transiente do som do jogo: o estalo do tiro e o lado de onde ele vem.

O-TIRO-VEM-DO-LADO-CERTO-01 (08/10/2026). O motor do tato vivo só sabia «houve
um tiro»; o lado (esquerdo, direito) mora no som posicional do jogo, que chega
mais forte num canal do que no outro. Este módulo tem três peças:

* :class:`DetectorDeTransiente` (pura): PCM estéreo s16 em janelas de 5 ms, o
  envelope de cada canal, um limiar que se adapta ao fundo (a média recente
  mais um múltiplo do desvio, e um salto mínimo sobre a média), histerese e
  refratário. Sai ``(instante, lado, energia)``; o lado é a razão
  ``(R - L) / (R + L)`` do envelope na janela do estalo, e perto de zero é
  «centro».
* :func:`procurar_o_fluxo_do_jogo` (pura): entre os fluxos que tocam, o do
  processo de JOGO (os pids de :func:`quem_o_jogo_le.pids_de_jogo`), nunca o som
  do sistema inteiro, ou por que não há.
* :class:`OuvidoDoJogo`: um gravador só para a máquina, que mira o fluxo do
  jogo e entrega os transientes numa fila. Só sobe quando quem o liga quer
  (a receita pede o lado do som e há jogo); sem fluxo de jogo, fica calado.
* :class:`Recorte` e :class:`TocadorDoEstalo` (O-SOM-DO-TIRO-SAI-TAMBEM-NO-CONTROLE-01):
  o detector recorta o estalo (de 30 a 80 ms, fim em silêncio) e o tocador o
  leva ao nó de som do controle de quem atirou, calado quando o jogo toca nele.

O gravador NÃO é o :func:`alto_falante_bt.argv_do_gravador`: aquele lê o
monitor de um SINK (o alvo dele sai de ``pactl list sinks``), e o fluxo do
jogo não é sink. Os programas e o formato são os mesmos (``pw-record`` ou
``parec``, s16, a mesma latência), mirando o fluxo; e o nó nasce com o
``RECUO_PROIBIDO_DO_OUVIDO`` da ponte, porque o alvo de reserva de um gravador
é o microfone.
"""
from __future__ import annotations

import cmath
import contextlib
import fcntl
import functools
import math
import operator
import os
import shutil
import subprocess
import threading
import time
from array import array
from collections import deque
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import Enum
from typing import Any, Final

from hefesto_dualsense4unix.integrations.alto_falante_bt import (
    LATENCIA_DO_GRAVADOR_MS,
    RECUO_PROIBIDO_DO_OUVIDO,
    OrigemDoGravador,
)
from hefesto_dualsense4unix.integrations.filho_de_som import lancar_filho
from hefesto_dualsense4unix.integrations.haptica_bt import TAXA_DE_ENTRADA
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

TAXA = TAXA_DE_ENTRADA
CANAIS = 2
JANELA_S = 0.005
QUADROS_POR_JANELA = int(TAXA * JANELA_S)
BYTES_POR_JANELA = QUADROS_POR_JANELA * CANAIS * 2
ESCALA = 32768.0

TAU_DA_MEDIA_S = 0.1
TAU_DO_DESVIO_S = 0.5
SALTO = 3.0
DESVIOS = 4.0
REARMA_SALTO = 1.5
PISO = 0.02
REFRATARIO_S = 0.04
AQUECIMENTO_S = 0.1
CENTRO = 0.25
ENERGIA_CHEIA = 0.5

RECORTE_MINIMO_S = 0.03
RECORTE_MAXIMO_S = 0.08
QUEDA_DO_RECORTE = 0.25

LADO_ESQUERDO = "esquerdo"
LADO_DIREITO = "direito"
LADO_CENTRO = "centro"

_SOMA_DOS_PRODUTOS: Callable[[Any, Any], float] | None = getattr(math, "sumprod", None)


def _energia(amostras: Sequence[int]) -> float:
    """O RMS de um canal, em fração da escala cheia."""
    if not amostras:
        return 0.0
    if _SOMA_DOS_PRODUTOS is not None:
        soma = _SOMA_DOS_PRODUTOS(amostras, amostras)
    else:
        soma = sum(map(operator.mul, amostras, amostras))
    return math.sqrt(soma / len(amostras)) / ESCALA


def lado_da_razao(esquerda: float, direita: float) -> str:
    """O lado pela razão ``(R - L) / (R + L)``; perto de zero, «centro»."""
    total = esquerda + direita
    if total <= 0.0:
        return LADO_CENTRO
    razao = (direita - esquerda) / total
    if razao >= CENTRO:
        return LADO_DIREITO
    if razao <= -CENTRO:
        return LADO_ESQUERDO
    return LADO_CENTRO


def razao_do_lado(esquerda: float, direita: float) -> float:
    """O lado em número, de -1 (todo à esquerda) a 1 (todo à direita)."""
    total = esquerda + direita
    if total <= 0.0:
        return 0.0
    return max(-1.0, min(1.0, (direita - esquerda) / total))


BANDAS = 24
PONTOS_DA_IMPRESSAO = 1024
GRAVE_HZ = 40.0
AGUDO_HZ = 16_000.0
PISO_DB = -120.0


def _mel(hz: float) -> float:
    return 2595.0 * math.log10(1.0 + hz / 700.0)


def _hz(mel: float) -> float:
    return 700.0 * (math.pow(10.0, mel / 2595.0) - 1.0)


@functools.lru_cache(maxsize=4)
def _giros(pontos: int) -> tuple[complex, ...]:
    return tuple(cmath.exp(-2j * math.pi * k / pontos) for k in range(pontos // 2))


@functools.lru_cache(maxsize=4)
def _hann(pontos: int) -> tuple[float, ...]:
    return tuple(0.5 - 0.5 * math.cos(2.0 * math.pi * k / (pontos - 1)) for k in range(pontos))


@functools.lru_cache(maxsize=4)
def _filtros(pontos: int, bandas: int, taxa: int) -> tuple[tuple[tuple[int, float], ...], ...]:
    limites = [
        _hz(_mel(GRAVE_HZ) + (_mel(AGUDO_HZ) - _mel(GRAVE_HZ)) * i / (bandas + 1))
        for i in range(bandas + 2)
    ]
    passo = taxa / pontos
    filtros = []
    for b in range(bandas):
        baixo, meio, alto = limites[b], limites[b + 1], limites[b + 2]
        pesos = []
        for k in range(int(baixo / passo), min(pontos // 2, int(alto / passo) + 1) + 1):
            f = k * passo
            if baixo < f <= meio:
                pesos.append((k, (f - baixo) / (meio - baixo)))
            elif meio < f < alto:
                pesos.append((k, (alto - f) / (alto - meio)))
        if not pesos:
            perto = min(pontos // 2, round(meio / passo))
            pesos.append((perto, 1.0))
        filtros.append(tuple(pesos))
    return tuple(filtros)


def _fft(valores: Sequence[float]) -> list[complex]:
    pontos = len(valores)
    a = [complex(v) for v in valores]
    j = 0
    for i in range(1, pontos):
        bit = pontos >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j |= bit
        if i < j:
            a[i], a[j] = a[j], a[i]
    giros = _giros(pontos)
    tamanho = 2
    while tamanho <= pontos:
        meio = tamanho // 2
        salto = pontos // tamanho
        for inicio in range(0, pontos, tamanho):
            for k in range(meio):
                u = a[inicio + k]
                v = a[inicio + k + meio] * giros[k * salto]
                a[inicio + k] = u + v
                a[inicio + k + meio] = u - v
        tamanho *= 2
    return a


def bandas_log_mel(
    mono: Sequence[float], *, bandas: int = BANDAS, taxa: int = TAXA
) -> list[float]:
    """A impressão de um som: a energia em ``bandas`` faixas mel, em dB, dos graves aos agudos."""
    pontos = PONTOS_DA_IMPRESSAO
    trecho = list(mono[:pontos]) + [0.0] * max(0, pontos - len(mono))
    janela = _hann(pontos)
    espectro = _fft([v * w for v, w in zip(trecho, janela, strict=True)])
    potencia = [abs(c) ** 2 for c in espectro[: pontos // 2 + 1]]
    saida = []
    for pesos in _filtros(pontos, bandas, taxa):
        energia = sum(potencia[k] * peso for k, peso in pesos)
        db = 10.0 * math.log10(energia) if energia > 0.0 else PISO_DB
        saida.append(round(max(PISO_DB, db), 2))
    return saida


JANELAS_DO_MINIMO = round(RECORTE_MINIMO_S / JANELA_S)
JANELAS_DO_MAXIMO = round(RECORTE_MAXIMO_S / JANELA_S)


def _apagar_no_fim(janela: bytes) -> bytes:
    """A janela com o volume caindo em linha até zero: o último quadro é silêncio."""
    amostras = array("h", janela)
    quadros = len(amostras) // CANAIS
    if quadros < 2:
        return bytes(len(janela))
    for q in range(quadros):
        fator = (quadros - 1 - q) / (quadros - 1)
        for c in range(CANAIS):
            amostras[q * CANAIS + c] = int(amostras[q * CANAIS + c] * fator)
    return amostras.tobytes()


class Recorte:
    """O estalo recortado do som do jogo. Nasce no disparo e se completa depois."""

    def __init__(self, instante: float) -> None:
        self.instante = instante
        self._janelas: list[bytes] = []
        self._pico = 0.0
        self._pronto = threading.Event()
        self.pcm = b""

    @property
    def janelas(self) -> int:
        return len(self._janelas)

    @property
    def pronto(self) -> bool:
        return self._pronto.is_set()

    @property
    def duracao_s(self) -> float:
        return len(self.pcm) / (TAXA * CANAIS * 2)

    def acrescentar(self, janela: bytes, nivel: float) -> bool:
        """Mais uma janela do estalo. ``True`` quando o recorte fechou."""
        if self.pronto:
            return True
        self._janelas.append(bytes(janela))
        self._pico = max(self._pico, nivel)
        quantas = len(self._janelas)
        if quantas >= JANELAS_DO_MAXIMO or (
            quantas >= JANELAS_DO_MINIMO and nivel < QUEDA_DO_RECORTE * self._pico
        ):
            self.fechar()
            return True
        return False

    def fechar(self) -> None:
        """Fecha com a última janela apagando até o silêncio. Idempotente."""
        if self.pronto:
            return
        if self._janelas:
            self._janelas[-1] = _apagar_no_fim(self._janelas[-1])
        self.pcm = b"".join(self._janelas)
        self._janelas = []
        self._pronto.set()


def recorte_pronto(pcm: bytes, instante: float = 0.0) -> Recorte:
    """Um recorte já fechado de um PCM s16 estéreo pronto: o som curto que alguém registrou."""
    recorte = Recorte(instante)
    recorte.fechar()
    recorte.pcm = bytes(pcm)
    return recorte


@dataclass(frozen=True)
class Transiente:
    """Um estalo do som do jogo: quando, de que lado e com que força (0 a 1)."""

    instante: float
    lado: str
    energia: float
    recorte: Recorte | None = field(default=None, compare=False)
    razao: float = field(default=0.0, compare=False)


class DetectorDeTransiente:
    """O limiar que se adapta ao fundo, com histerese e refratário. Sem relógio próprio."""

    def __init__(
        self,
        *,
        refratario_s: float = REFRATARIO_S,
        salto: float = SALTO,
        desvios: float = DESVIOS,
        adapta: bool = True,
        recortar: bool = False,
        imprimir: bool = False,
    ) -> None:
        self.imprimir = imprimir
        self._imprimindo: tuple[Transiente, list[float]] | None = None
        self._impressos: list[tuple[Transiente, list[float]]] = []
        self.refratario_s = refratario_s
        self.salto = salto
        self.desvios = desvios
        self.adapta = adapta
        self.recortar = recortar
        self._aberto: Recorte | None = None
        self._alfa_media = JANELA_S / TAU_DA_MEDIA_S
        self._alfa_desvio = JANELA_S / TAU_DO_DESVIO_S
        self._sobra = b""
        self._media: float | None = None
        self._desvio = 0.0
        self._ouvido_s = 0.0
        self._armado = True
        self._ultimo: float | None = None
        self.janelas = 0

    def ouvir(self, pcm: bytes, agora: float) -> list[Transiente]:
        """Os transientes do pedaço ``pcm``, que acabou de chegar em ``agora``."""
        dados = self._sobra + pcm
        inteiras = len(dados) // BYTES_POR_JANELA
        self._sobra = dados[inteiras * BYTES_POR_JANELA:]
        if not inteiras:
            return []
        amostras = memoryview(dados[: inteiras * BYTES_POR_JANELA]).cast("h")
        achados: list[Transiente] = []
        por_janela = QUADROS_POR_JANELA * CANAIS
        for i in range(inteiras):
            janela = amostras[i * por_janela:(i + 1) * por_janela]
            esquerda = _energia(janela[0::2])
            direita = _energia(janela[1::2])
            instante = agora - (inteiras - 1 - i) * JANELA_S
            achado = self._janela(esquerda, direita, instante)
            if achado is not None:
                achados.append(achado)
            if self.recortar:
                self._recortar(achado, janela.tobytes(), max(esquerda, direita))
            if self.imprimir:
                self._imprimir(achado, janela)
        return achados

    def _imprimir(self, achado: Transiente | None, janela: Sequence[int]) -> None:
        if achado is not None:
            self._imprimindo = (achado, [])
        if self._imprimindo is None:
            return
        estalo, mono = self._imprimindo
        mono.extend((janela[k] + janela[k + 1]) / (2.0 * ESCALA) for k in range(0, len(janela), 2))
        if len(mono) >= PONTOS_DA_IMPRESSAO:
            self._imprimindo = None
            self._impressos.append((estalo, bandas_log_mel(mono)))

    def tirar_os_impressos(self) -> list[tuple[Transiente, list[float]]]:
        """Os estalos com a impressão pronta, cada um uma vez só."""
        prontos, self._impressos = self._impressos, []
        return prontos

    def _recortar(self, achado: Transiente | None, janela: bytes, nivel: float) -> None:
        """O estalo novo abre um recorte (fechando o anterior); os outros o completam."""
        if achado is not None and achado.recorte is not None:
            self.fechar_o_recorte()
            self._aberto = achado.recorte
        aberto = self._aberto
        if aberto is not None and aberto.acrescentar(janela, nivel):
            self._aberto = None

    def fechar_o_recorte(self) -> None:
        """O recorte em curso fecha onde está: o fluxo acabou, ele não fica preso."""
        aberto, self._aberto = self._aberto, None
        if aberto is not None:
            aberto.fechar()

    def _janela(self, esquerda: float, direita: float, instante: float) -> Transiente | None:
        self.janelas += 1
        nivel = max(esquerda, direita)
        if self._media is None:
            self._media = nivel
        media, desvio = self._media, self._desvio
        self._ouvido_s += JANELA_S
        if not self.adapta:
            media, desvio = PISO, 0.0
        achado: Transiente | None = None
        if self._armado:
            dispara = (
                self._ouvido_s > AQUECIMENTO_S
                and nivel >= PISO
                and nivel >= self.salto * media
                and nivel >= media + self.desvios * desvio
                and (self._ultimo is None or instante - self._ultimo >= self.refratario_s)
            )
            if dispara:
                self._armado = False
                self._ultimo = instante
                achado = Transiente(
                    instante, lado_da_razao(esquerda, direita),
                    min(1.0, nivel / ENERGIA_CHEIA),
                    Recorte(instante) if self.recortar else None,
                    razao_do_lado(esquerda, direita),
                )
        elif nivel <= REARMA_SALTO * media or nivel < PISO:
            self._armado = True
        self._media += self._alfa_media * (nivel - self._media)
        self._desvio += self._alfa_desvio * (abs(nivel - self._media) - self._desvio)
        return achado


ROTULO_DO_OUVIDO = "hefesto-tato-ouvido-do-jogo"


@dataclass(frozen=True)
class FluxoDoJogo:
    """O fluxo que o jogo toca: o índice do servidor, o serial do nó e o nome dele.

    A identidade é o ``serial`` (o ``object.serial``) e o ``ident`` (o ``object.id``,
    o id do grafo). O ``nome`` é o que o ``pactl`` entregou, e o do jogo com ™, ® ou
    acento chega vazio (``nome_perdido``): ele serve ao diário, nunca à conferência.
    O ``destino`` é a saída a que o fluxo vai (o nome, ou ``#<alvo>`` quando o servidor não
    a lista) e o ``estado_do_destino`` é o que o servidor diz dessa saída: servem ao diário da
    religada (D-2511-A-RELIGADA-DO-OUVIDO-DIZ-PARA-ONDE-O-SOM-DO-JOGO-VAI).
    """

    indice: int
    serial: int | None
    nome: str
    pid: int
    ident: int | None = None
    nome_perdido: bool = False
    pausado: bool = False
    fluxos: int = field(default=1, compare=False)
    destino: str = field(default="", compare=False)
    estado_do_destino: str = field(default="", compare=False)


MOTIVO_SEM_FLUXO = "sem_fluxo"
MOTIVO_SO_HAPTICA = "so_haptica"
MOTIVO_FLUXO_SEM_PCM = "fluxo_sem_pcm"


@dataclass(frozen=True)
class SemFluxo:
    """A procura não achou o som do jogo: o motivo e quantos fluxos o jogo tinha."""

    motivo: str
    fluxos: int = 0


def e_endpoint_da_haptica(nome: str) -> bool:
    """O nó é um endpoint da háptica desta casa (o ``HEFESTO<marca>`` do nome)."""
    from hefesto_dualsense4unix.integrations.endpoint_de_haptica import MARCA_DO_NOME

    return MARCA_DO_NOME in nome


def _inteiro_da_propriedade(propriedades: Mapping[str, str], chave: str) -> int | None:
    bruto = str(propriedades.get(chave, "")).strip()
    return int(bruto) if bruto.isdigit() else None


def _pid_do_fluxo(propriedades: Mapping[str, str]) -> int | None:
    bruto = str(propriedades.get("application.process.id", "")).strip()
    return int(bruto) if bruto.isdigit() else None


def procurar_o_fluxo_do_jogo(
    fluxos: Iterable[Any],
    pids: Iterable[int],
    destinos: Mapping[str, str] | None = None,
    padrao: str | None = None,
    estados: Mapping[str, str] | None = None,
) -> FluxoDoJogo | SemFluxo:
    """O fluxo de SOM tocado por um processo de jogo, ou por que não há.

    ``destinos`` dá o nome do nó de cada ``alvo``: o fluxo que vai a um endpoint da háptica
    (:func:`e_endpoint_da_haptica`) é a vibração do jogo, e fica fora. Entre os que sobram, o
    não pausado vem antes, e depois o que vai à saída padrão pedida. ``estados`` dá o estado
    de cada ``alvo``, que segue no fluxo achado junto com o nome do destino.
    """
    dos_jogos = set(pids)
    if not dos_jogos:
        return SemFluxo(MOTIVO_SEM_FLUXO)
    destinos = destinos or {}
    estados = estados or {}
    do_jogo = 0
    candidatos: list[tuple[tuple[bool, bool], FluxoDoJogo]] = []
    for fluxo in fluxos:
        propriedades: Mapping[str, str] = getattr(fluxo, "propriedades", {}) or {}
        pid = _pid_do_fluxo(propriedades)
        nome = str(propriedades.get("node.name", "") or "")
        if pid is None or pid not in dos_jogos or nome.startswith("hefesto"):
            continue
        do_jogo += 1
        alvo = str(getattr(fluxo, "alvo", ""))
        destino = destinos.get(alvo, "")
        if e_endpoint_da_haptica(destino):
            continue
        perdidos: frozenset[str] = getattr(fluxo, "perdidos", frozenset()) or frozenset()
        pausado = bool(getattr(fluxo, "corked", False))
        candidatos.append((
            (pausado, bool(padrao) and destino != padrao),
            FluxoDoJogo(
                indice=int(getattr(fluxo, "indice", -1)),
                serial=_inteiro_da_propriedade(propriedades, "object.serial"),
                nome=nome,
                pid=pid,
                ident=_inteiro_da_propriedade(propriedades, "object.id"),
                nome_perdido="node.name" in perdidos,
                pausado=pausado,
                destino=destino or (f"#{alvo}" if alvo else ""),
                estado_do_destino=estados.get(alvo, ""),
            ),
        ))
    if not candidatos:
        return SemFluxo(MOTIVO_SO_HAPTICA if do_jogo else MOTIVO_SEM_FLUXO, do_jogo)
    candidatos.sort(key=lambda par: par[0])
    return replace(candidatos[0][1], fluxos=do_jogo)


class SemLink(Enum):
    """O grafo respondeu sem origem: o nó do gravador está lá sem link, ou não está lá."""

    SEM_LINK = "sem_link"
    SEM_NO = "sem_no"


SEM_LINK: Final = SemLink.SEM_LINK
SEM_NO: Final = SemLink.SEM_NO


def e_o_fluxo_pedido(origem: OrigemDoGravador | str | None, fluxo: FluxoDoJogo) -> bool | None:
    """O gravador se ligou ao fluxo pedido? ``None`` = não sei.

    O-NOME-DO-JOGO-COM-ACENTO-NAO-SE-PERDE-NO-PACTL-01 (24/10/2026): compara a
    IDENTIDADE do nó, o serial e depois o id do grafo. O nome do fluxo vem do
    ``pactl``, que entrega ``(null)`` no lugar de todo texto fora do ASCII (o ™ de um
    título), e o da origem vem do ``pw-dump``, inteiro: comparar os dois calava o
    ouvido a cada volta. O nome só decide quando nenhum dos lados tem identidade e o
    do fluxo não se perdeu. Uma origem que é só um texto é uma origem sem identidade.
    """
    if origem is None:
        return None
    if isinstance(origem, str):
        serial, ident, nome = None, None, origem
    else:
        serial, ident, nome = origem.serial, origem.ident, origem.nome
    if serial is not None and fluxo.serial is not None:
        return bool(serial == fluxo.serial)
    if ident is not None and fluxo.ident is not None:
        return bool(ident == fluxo.ident)
    if nome and fluxo.nome and not fluxo.nome_perdido:
        return nome == fluxo.nome
    return None


GRAVADORES_DO_FLUXO: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "pw-record",
        ("--raw", "--target={serial}", f"--rate={TAXA}", f"--channels={CANAIS}",
         "--format=s16", "--latency={latencia_ms}ms", "-P",
         "node.name={rotulo}",
         "-"),
    ),
    (
        "parec",
        ("--monitor-stream={indice}", f"--rate={TAXA}", f"--channels={CANAIS}",
         "--format=s16le", "--raw", "--latency-msec={latencia_ms}",
         "--client-name={rotulo}"),
    ),
)


def argv_do_ouvido(
    fluxo: FluxoDoJogo,
    *,
    pipewire: bool,
    latencia_ms: int = LATENCIA_DO_GRAVADOR_MS,
    rotulo: str = ROTULO_DO_OUVIDO,
    propriedades: Sequence[str] = RECUO_PROIBIDO_DO_OUVIDO,
    achar: Callable[[str], str | None] = shutil.which,
) -> list[str]:
    """O comando que lê o PCM do fluxo do jogo. ``[]`` se não há como."""
    for binario, modelo in GRAVADORES_DO_FLUXO:
        if achar(binario) is None:
            continue
        if binario == "pw-record" and (not pipewire or fluxo.serial is None):
            continue
        argv = [binario, *(m.format(serial=fluxo.serial, indice=fluxo.indice,
                                    latencia_ms=latencia_ms, rotulo=rotulo)
                           for m in modelo)]
        if binario == "pw-record":
            indice = argv.index(f"node.name={rotulo}")
            argv[indice] = " ".join((argv[indice], *propriedades))
            return argv
        return [*argv, *(f"--property={p}" for p in propriedades)]
    return []


PROCURA_S = 5.0
VIVO_S = 1.0
PRAZO_DA_VOLTA_DO_OUVIDO_S = 1.5
PRAZO_DO_SILENCIO_S = 10.0
RECUO_TETO_S = 60.0
LINK_FIRME_S = 30.0
CONFERENCIA_SEM_EVENTO_S = 15.0
LEITURA = BYTES_POR_JANELA * 4

MOTIVO_GRAVADOR_SAIU = "gravador_saiu"
MOTIVO_LINK_CAIDO = "link_caido"
MOTIVO_FLUXO_NOVO = "fluxo_novo"
MOTIVO_SEM_PCM = "sem_pcm"
MOTIVO_ALVO_ERRADO = "alvo_errado"
RELIGADAS_ANTES_DO_DESTINO = 1


class OuvidoDoJogo:
    """Acha o fluxo do jogo, grava, detecta e enfileira. Calado sem jogo ou sem pedido."""

    def __init__(
        self,
        querer: Callable[[], bool],
        *,
        achar_o_fluxo: Callable[[], FluxoDoJogo | SemFluxo | None] | None = None,
        montar_argv: Callable[[FluxoDoJogo], list[str]] | None = None,
        abrir: Callable[[list[str]], Any] | None = None,
        derrubar: Callable[..., Any] | None = None,
        conferir_o_alvo: Callable[[str], OrigemDoGravador | SemLink | str | None] | None = None,
        marca_do_som: Callable[[], int | None] | None = None,
        relogio: Callable[[], float] = time.monotonic,
        procura_s: float = PROCURA_S,
        recortar: Callable[[], bool] | None = None,
        ao_pcm: Callable[[bytes], object] | None = None,
        publicar: Callable[[dict[str, Any]], object] | None = None,
        assinado: Callable[[], bool] | None = None,
        ao_estalo: Callable[[Transiente], object] | None = None,
        refazer_o_destino: Callable[[FluxoDoJogo], bool] | None = None,
    ) -> None:
        self._querer = querer
        self._refazer_o_destino = refazer_o_destino
        self._destino_refeito_para: int | None = None
        self._publicar = publicar
        self._ao_estalo = ao_estalo
        self._assinado = assinado or (lambda: False)
        self._ao_pcm = ao_pcm
        self._recortar = recortar or (lambda: False)
        self._achar_o_fluxo = achar_o_fluxo or achar_o_fluxo_do_jogo
        self._montar_argv = montar_argv or montar_o_argv_do_ouvido
        self._abrir = abrir
        self._derrubar = derrubar
        self._conferir_o_alvo = conferir_o_alvo or conferir_o_alvo_do_ouvido
        self._marca_do_som = marca_do_som or marca_do_som_do_ouvido
        self._origem_guardada: tuple[OrigemDoGravador, int, float] | None = None
        self._relogio = relogio
        self.procura_s = procura_s
        self._fila: deque[Transiente] = deque(maxlen=256)
        self._trava = threading.Lock()
        self._parar = threading.Event()
        self._volta: threading.Thread | None = None
        self._proc: Any = None
        self._leitor: threading.Thread | None = None
        self._fluxo: FluxoDoJogo | None = None
        self._sem_fluxo = SemFluxo(MOTIVO_SEM_FLUXO)
        self._conferido = False
        self._no_visto = False
        self._ultimo_pcm = float("-inf")
        self._ligado_em = float("-inf")
        self._motivo: str | None = None
        self._serial_de_antes: int | None = None
        self._seguidas = 0
        self._religar_em = float("-inf")
        self._ouviu_em = float("-inf")
        self._pedido_em: float | None = None
        self.pausado = False
        self.detector = DetectorDeTransiente()
        self.contadores = {"gravacoes": 0, "transientes": 0, "alvo_errado": 0, "religadas": 0}

    def comecar(self) -> None:
        """Sobe a volta de procura (idempotente). A volta dorme enquanto ninguém quer."""
        if self._volta is not None and self._volta.is_alive():
            return
        self._parar.clear()
        self._volta = threading.Thread(
            target=self._rodar, name="tato-ouvido-do-jogo", daemon=True
        )
        self._volta.start()

    def _rodar(self) -> None:
        while not self._parar.is_set():
            try:
                self.uma_volta()
            except Exception:
                logger.debug("tato_ouvido_volta_falhou", exc_info=True)
            self._parar.wait(self.procura_s)
        self._calar()

    def uma_volta(self) -> None:
        """Uma passada: cala sem pedido; sem gravador, procura; com ele, confere o link."""
        if not self._querer():
            self._calar()
            self._esquecer_a_religada()
            self._pedido_em = None
            return
        if self._pedido_em is None:
            self._pedido_em = self._relogio()
        self.detector.recortar = bool(self._recortar())
        self.detector.imprimir = self._imprimir()
        if self._proc is not None and not self._gravando():
            self._perder(MOTIVO_GRAVADOR_SAIU)
        if self._proc is None:
            if self._relogio() >= self._religar_em:
                self._ligar()
            return
        motivo = self._conferir()
        if motivo is not None and self._relogio() >= self._religar_em:
            self._perder(motivo)
            self._ligar()

    def _conferir(self) -> str | None:
        """O que obriga a refazer o gravador agora. ``None`` = nada, ou não sei.

        O link vem primeiro: o silêncio sozinho é o jogo pausado, em que o link fica de
        pé e o PCM para. Ele só pesa com o fluxo dizendo que toca. O nó que o grafo nunca
        mostrou é o gravador sem o rótulo nele (o ``parec`` no PipeWire): nada prova a surdez.
        """
        fluxo = self._fluxo
        if fluxo is None:
            return None
        self._conferido = False
        origem = self._origem_do_alvo()
        if origem is None or (origem is SEM_NO and not self._no_visto):
            return None
        self._no_visto = True
        if isinstance(origem, SemLink):
            return MOTIVO_LINK_CAIDO
        certo = e_o_fluxo_pedido(origem, fluxo)
        if certo is None:
            return None
        if not certo:
            self.contadores["alvo_errado"] += 1
            identidade = origem if isinstance(origem, OrigemDoGravador) else None
            logger.warning(
                "tato_ouvido_alvo_errado",
                alvo=identidade.nome if identidade is not None else origem,
                alvo_serial=identidade.serial if identidade is not None else None,
                fluxo=fluxo.nome, serial=fluxo.serial,
            )
            return MOTIVO_ALVO_ERRADO
        self._conferido = True
        agora = self._relogio()
        if self._ultimo_pcm > self._ligado_em:
            self._destino_refeito_para = None
        if self._ultimo_pcm > self._ligado_em and agora - self._ligado_em >= LINK_FIRME_S:
            self._seguidas = 0
            self._religar_em = float("-inf")
        if agora - max(self._ultimo_pcm, self._ligado_em) < PRAZO_DO_SILENCIO_S:
            self.pausado = False
            return None
        achado = self._achar_o_fluxo()
        if isinstance(achado, SemFluxo):
            achado = None
        self.pausado = achado is not None and achado.pausado
        if achado is None or achado.pausado:
            return None
        if achado.serial != fluxo.serial:
            return MOTIVO_FLUXO_NOVO
        self._talvez_refazer_o_destino(achado)
        return MOTIVO_SEM_PCM

    def _origem_do_alvo(self) -> OrigemDoGravador | SemLink | str | None:
        """A origem do gravador, lida do grafo só quando o som pode ter mudado.

        Com o retrato do som vivo e o PCM chegando (:attr:`ouvindo`: o link está de pé), a
        leitura do grafo inteiro (o dump e o ``json.loads`` no fio do ouvido) só corre se o
        servidor avisou mudança em nós ou fluxos desde a última conferência que achou o link de
        pé, ou se passaram :data:`CONFERENCIA_SEM_EVENTO_S`. O PCM que para relê o grafo na
        volta seguinte, como antes da guarda: a queda de link que o ``pactl subscribe`` não diga
        se vê como ``link_caido``, nunca como surdez do destino. Resposta que não é a origem de
        um link de pé nunca se guarda. Sem retrato vivo, lê toda volta.
        """
        marca = self._marca_do_som()
        agora = self._relogio()
        guardada = self._origem_guardada
        if (guardada is not None and marca is not None and guardada[1] == marca
                and agora - guardada[2] < CONFERENCIA_SEM_EVENTO_S and self.ouvindo):
            return guardada[0]
        origem = self._conferir_o_alvo(ROTULO_DO_OUVIDO)
        if isinstance(origem, OrigemDoGravador) and marca is not None:
            self._origem_guardada = (origem, marca, agora)
        else:
            self._origem_guardada = None
        return origem

    def _talvez_refazer_o_destino(self, achado: FluxoDoJogo) -> None:
        """O gravador refeito não curou e o mesmo fluxo segue tocando sem PCM: o destino dele
        ficou preso (o cabo saiu e voltou), e quem é dono das saídas o refaz, uma vez por
        episódio. Religar só o gravador não cura; o reinício do serviço, que refaz os nós, curava.
        """
        refazer = self._refazer_o_destino
        if refazer is None or self._destino_refeito_para == achado.serial:
            return
        if self._seguidas < RELIGADAS_ANTES_DO_DESTINO:
            return
        self._destino_refeito_para = achado.serial
        try:
            feito = bool(refazer(achado))
        except Exception:
            logger.debug("tato_ouvido_refazer_o_destino_falhou", exc_info=True)
            feito = False
        logger.info(
            "tato_ouvido_refaz_o_destino", feito=feito, fluxo=achado.nome, serial=achado.serial,
            destino=achado.destino, estado_do_destino=achado.estado_do_destino,
        )

    def _perder(self, motivo: str) -> None:
        self._serial_de_antes = self._fluxo.serial if self._fluxo is not None else None
        self._calar()
        self._motivo = motivo

    def _esquecer_a_religada(self) -> None:
        self._motivo = self._serial_de_antes = self._destino_refeito_para = None
        self._seguidas = 0
        self._religar_em = float("-inf")

    def _contar_a_religada(self, fluxo: FluxoDoJogo) -> None:
        motivo, self._motivo = self._motivo, None
        if motivo is None:
            return
        if motivo == MOTIVO_GRAVADOR_SAIU and fluxo.serial != self._serial_de_antes:
            motivo = MOTIVO_FLUXO_NOVO
        self.contadores["religadas"] += 1
        self._seguidas += 1
        recuo = min(RECUO_TETO_S, self.procura_s * 2 ** (self._seguidas - 1))
        self._religar_em = self._relogio() + recuo
        logger.info(
            "tato_ouvido_religado", motivo=motivo, religadas=self.contadores["religadas"],
            recuo_s=recuo, fluxo=fluxo.nome, serial=fluxo.serial,
            destino=fluxo.destino, estado_do_destino=fluxo.estado_do_destino,
        )

    def _imprimir(self) -> bool:
        return self._publicar is not None and bool(self._assinado())

    def _gravando(self) -> bool:
        poll = getattr(self._proc, "poll", None)
        return self._proc is not None and (not callable(poll) or poll() is None)

    def _ligar(self) -> None:
        fluxo = self._achar_o_fluxo()
        if fluxo is None or isinstance(fluxo, SemFluxo):
            if fluxo is not None:
                self._sem_fluxo = fluxo
            return
        argv = self._montar_argv(fluxo)
        if not argv:
            return
        abrir = self._abrir
        if abrir is None:
            from hefesto_dualsense4unix.integrations.filho_de_som import lancar_leitor

            abrir = lancar_leitor
        proc = abrir(argv)
        saida = getattr(proc, "stdout", None)
        if saida is None:
            self._derrubar_o(proc, None)
            return
        self.detector = DetectorDeTransiente(
            recortar=bool(self._recortar()), imprimir=self._imprimir())
        self._fluxo = fluxo
        self._conferido = self._no_visto = False
        self._origem_guardada = None
        self._proc = proc
        self._ligado_em = self._relogio()
        self.contadores["gravacoes"] += 1
        self._leitor = threading.Thread(
            target=self._ler, args=(saida,), name="tato-ouvido-leitor", daemon=True
        )
        self._leitor.start()
        logger.info("tato_ouvido_ligado", fluxo=fluxo.nome, serial=fluxo.serial, pid=fluxo.pid)
        self._contar_a_religada(fluxo)

    def _ler(self, saida: Any) -> None:
        while True:
            try:
                pedaco = saida.read(LEITURA)
            except (OSError, ValueError):
                logger.debug("tato_ouvido_leitura_fechou", exc_info=True)
                return
            if not pedaco:
                return
            agora = self._relogio()
            self._ultimo_pcm = self._ouviu_em = agora
            if self._ao_pcm is not None:
                try:
                    self._ao_pcm(pedaco)
                except Exception:
                    logger.debug("tato_ouvido_ao_pcm_falhou", exc_info=True)
            achados = self.detector.ouvir(pedaco, agora)
            self._publicar_os_estalos()
            if achados:
                with self._trava:
                    self._fila.extend(achados)
                    self.contadores["transientes"] += len(achados)

    def _publicar_os_estalos(self) -> None:
        publicar = self._publicar
        if publicar is None:
            return
        for estalo, bandas in self.detector.tirar_os_impressos():
            try:
                if self._ao_estalo is not None:
                    self._ao_estalo(estalo)
                publicar(carga_do_estalo(estalo, bandas))
            except Exception:
                logger.debug("tato_ouvido_publicar_falhou", exc_info=True)

    def _derrubar_o(self, proc: Any, leitor: threading.Thread | None) -> None:
        derrubar = self._derrubar
        if derrubar is None:
            from hefesto_dualsense4unix.integrations.filho_de_som import (
                derrubar_leitor_de_pipe,
            )

            derrubar = derrubar_leitor_de_pipe
        with contextlib.suppress(Exception):
            derrubar(proc, leitor=leitor, junta_s=0.5, espera_s=0.5)

    def _calar(self) -> None:
        proc, leitor = self._proc, self._leitor
        self._proc = self._leitor = self._fluxo = None
        self._origem_guardada = None
        self._ultimo_pcm = float("-inf")
        self.pausado = False
        if proc is not None:
            self._derrubar_o(proc, leitor)
            logger.info("tato_ouvido_calado")
        self.detector.fechar_o_recorte()
        with self._trava:
            self._fila.clear()

    def parar(self) -> None:
        self._parar.set()
        volta = self._volta
        if volta is not None and volta is not threading.current_thread():
            volta.join(timeout=PRAZO_DA_VOLTA_DO_OUVIDO_S)
        self._calar()
        self._esquecer_a_religada()
        self._pedido_em = None

    def por_que_surdo(self) -> tuple[str, int]:
        """O motivo da surdez de agora e quantos fluxos o jogo tinha na última procura."""
        fluxo = self._fluxo
        if self._proc is not None and fluxo is not None:
            return MOTIVO_FLUXO_SEM_PCM, fluxo.fluxos
        return self._sem_fluxo.motivo, self._sem_fluxo.fluxos

    def surdo_ha_s(self) -> float:
        """Há quantos segundos o ouvido pedido não recebe PCM; a pausa do jogo não conta."""
        desde = self._pedido_em
        if desde is None or self.pausado:
            return 0.0
        return max(0.0, self._relogio() - max(self._ouviu_em, desde))

    @property
    def ouvindo(self) -> bool:
        """O PCM do jogo está chegando agora."""
        return self._proc is not None and self._relogio() - self._ultimo_pcm < VIVO_S

    def tirar(self) -> list[Transiente]:
        with self._trava:
            achados = list(self._fila)
            self._fila.clear()
        return achados


def carga_do_estalo(estalo: Transiente, bandas: Sequence[float]) -> dict[str, Any]:
    """O que cruza a porta de um estalo: o derivado, nunca a amostra."""
    return {
        "t": estalo.instante,
        "evento": "estalo",
        "lado": round(estalo.razao, 3),
        "energia": round(estalo.energia, 3),
        "canais": CANAIS,
        "bandas": list(bandas),
    }


def achar_o_fluxo_do_jogo() -> FluxoDoJogo | SemFluxo | None:
    """O fluxo de som do jogo nesta máquina, perguntado ao servidor de som e ao ``/proc``.

    ``None`` = o servidor não respondeu; :class:`SemFluxo` diz por que o jogo não tem som.
    """
    from hefesto_dualsense4unix.integrations.alto_falante_bt import rodar_pactl
    from hefesto_dualsense4unix.integrations.porta_do_som import ler_fluxos, ler_nos
    from hefesto_dualsense4unix.integrations.quem_o_jogo_le import pids_de_jogo

    fluxos = ler_fluxos("sink-inputs", rodar_pactl)
    nos = ler_nos("sinks", rodar_pactl) if fluxos is not None else None
    if fluxos is None or nos is None:
        return None
    padrao = (rodar_pactl(["pactl", "get-default-sink"]) or "").strip() or None
    return procurar_o_fluxo_do_jogo(
        fluxos, pids_de_jogo(), {str(no.indice): no.nome for no in nos}, padrao,
        {str(no.indice): no.estado for no in nos})


def fontes_capturadas_pelo_jogo() -> frozenset[str] | None:
    """As fontes que o jogo em cena captura agora; ``None`` quando o servidor não responde."""
    from hefesto_dualsense4unix.integrations.alto_falante_bt import rodar_pactl
    from hefesto_dualsense4unix.integrations.nivel_do_microfone import fontes_que_o_jogo_le
    from hefesto_dualsense4unix.integrations.porta_do_som import ler_a_lista, ler_nos
    from hefesto_dualsense4unix.integrations.quem_o_jogo_le import pids_de_jogo

    pids = pids_de_jogo()
    if not pids:
        return frozenset()
    saida = ler_a_lista("source-outputs", rodar_pactl)
    nos = ler_nos("sources", rodar_pactl)
    if saida is None or nos is None:
        return None
    return fontes_que_o_jogo_le(saida, {no.indice: no.nome for no in nos}, pids)


def montar_o_argv_do_ouvido(fluxo: FluxoDoJogo) -> list[str]:
    from hefesto_dualsense4unix.integrations.alto_falante_bt import o_servidor_e_o_pipewire

    return argv_do_ouvido(fluxo, pipewire=o_servidor_e_o_pipewire())


def _no_grafo(objetos: Iterable[Any], rotulo: str) -> bool:
    """Há um nó com este ``node.name`` no grafo lido?"""
    return any(
        isinstance(o, dict) and o.get("type") == "PipeWire:Interface:Node"
        and ((o.get("info") or {}).get("props") or {}).get("node.name") == rotulo
        for o in objetos)


def conferir_o_alvo_do_ouvido(rotulo: str) -> OrigemDoGravador | SemLink | None:
    """A origem do gravador do ouvido, :data:`SEM_LINK` ou :data:`SEM_NO`. ``None`` = sem grafo."""
    from hefesto_dualsense4unix.integrations.alto_falante_bt import origem_no_grafo
    from hefesto_dualsense4unix.integrations.porta_do_som import ler_o_grafo, lista_do_json

    objetos = lista_do_json(ler_o_grafo())
    if not objetos:
        return None
    return origem_no_grafo(objetos, rotulo) or (SEM_LINK if _no_grafo(objetos, rotulo) else SEM_NO)


def marca_do_som_do_ouvido() -> int | None:
    """A geração do retrato nos tipos que mexem no link do gravador; ``None`` sem retrato vivo."""
    from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

    if not RETRATO.vivo:
        return None
    return RETRATO.marca(("sinks", "sources", "sink-inputs", "source-outputs"))


MARCA_DO_ESTALO = "hefesto-tato-estalo-"
QUADROS_DO_BLOCO = 480
BYTES_DO_BLOCO = QUADROS_DO_BLOCO * CANAIS * 2
_BLOCO_MUDO = bytes(BYTES_DO_BLOCO)
FOLGA_DO_ESTALO_S = 3.0
LATENCIA_DO_ESTALO_MS = 20
CANO_DO_ESTALO = 4096
PRAZO_DO_RECORTE_S = 0.2
VALIDADE_DA_GUARDA_S = 1.0
PRAZO_DO_FIO_DO_ESTALO_S = 2.0
VIGIA_DO_ESTALO_S = 1.0
PRAZO_DA_MORTE_DO_ESTALO_S = 2.0
ESPERAS_DA_CONFERENCIA_S: tuple[float, ...] = (0.3, 0.7, 1.0)
RECUO_PROIBIDO_DO_ESTALO: tuple[str, ...] = (
    *RECUO_PROIBIDO_DO_OUVIDO,
    "state.restore-target=false",
    "state.restore-props=false",
)


def rotulo_do_estalo(sink: str) -> str:
    """O ``node.name`` do tocador do estalo deste nó de som. Sem endereço: o nó não tem."""
    return f"{MARCA_DO_ESTALO}{str(sink).lower()}"


def argv_do_estalo(
    sink: str,
    rotulo: str,
    *,
    serial: int | None,
    achar: Callable[[str], str | None] = shutil.which,
) -> list[str]:
    """O comando que toca o estalo (PCM s16 estéreo) no nó ``sink``. ``[]`` = não há como."""
    if not sink or not rotulo:
        return []
    if serial is not None and achar("pw-cat") is not None:
        return [
            "pw-cat", "--playback", "--raw", f"--target={serial}",
            f"--rate={TAXA}", f"--channels={CANAIS}", "--format=s16",
            f"--latency={LATENCIA_DO_ESTALO_MS}ms", "--volume=1.0",
            "-P", " ".join((f"node.name={rotulo}", f"media.name={rotulo}",
                            *RECUO_PROIBIDO_DO_ESTALO)),
            "-",
        ]
    if achar("pacat") is not None:
        return [
            "pacat", "--playback", "--raw", f"--device={sink}",
            f"--rate={TAXA}", f"--channels={CANAIS}", "--format=s16le",
            f"--latency-msec={LATENCIA_DO_ESTALO_MS}", "--volume=65536",
            f"--client-name={rotulo}", f"--stream-name={rotulo}",
            f"--property=node.name={rotulo}",
            *(f"--property={p}" for p in RECUO_PROIBIDO_DO_ESTALO),
        ]
    return []


def outro_fluxo_no_no(nos: Iterable[Any], fluxos: Iterable[Any], sink: str, rotulo: str) -> bool:
    """Há no nó ``sink`` um fluxo que não é o do estalo? É o jogo (ou o sistema) tocando nele."""
    indices = {str(getattr(no, "indice", "")) for no in nos if getattr(no, "nome", "") == sink}
    if not indices:
        return False
    for fluxo in fluxos:
        if str(getattr(fluxo, "alvo", "")) not in indices:
            continue
        propriedades: Mapping[str, str] = getattr(fluxo, "propriedades", {}) or {}
        if rotulo in (propriedades.get("node.name"), propriedades.get("media.name")):
            continue
        return True
    return False


def o_jogo_toca_no_no(sink: str, rotulo: str) -> bool | None:
    """Pergunta ao servidor de som. ``None`` = não sei, e quem chama cala."""
    from hefesto_dualsense4unix.integrations.alto_falante_bt import rodar_pactl
    from hefesto_dualsense4unix.integrations.porta_do_som import ler_fluxos, ler_nos

    nos = ler_nos("sinks", rodar_pactl)
    if nos is None:
        return None
    fluxos = ler_fluxos("sink-inputs", rodar_pactl)
    if fluxos is None:
        return None
    return outro_fluxo_no_no(nos, fluxos, sink, rotulo)


def montar_o_argv_do_estalo(sink: str, rotulo: str) -> list[str]:
    from hefesto_dualsense4unix.integrations.alto_falante_bt import (
        o_servidor_e_o_pipewire,
        serial_do_no,
    )

    serial = serial_do_no(sink) if o_servidor_e_o_pipewire() else None
    return argv_do_estalo(sink, rotulo, serial=serial)


def conferir_o_destino_do_estalo(rotulo: str) -> str | None:
    from hefesto_dualsense4unix.integrations.endpoint_de_haptica import (
        conferir_o_destino_do_tocador,
    )

    return conferir_o_destino_do_tocador(rotulo)


class TocadorDoEstalo:
    """O estalo do tiro no nó de som de UM controle. Nunca espera, nunca levanta."""

    def __init__(
        self,
        sink: str,
        *,
        o_jogo_toca: Callable[[str, str], bool | None] | None = None,
        argv_de: Callable[[str, str], list[str]] | None = None,
        lancar: Callable[..., Any] | None = None,
        conferir: Callable[[str], str | None] | None = None,
        ao_mudar: Callable[[], object] | None = None,
        folga_s: float = FOLGA_DO_ESTALO_S,
        prazo_do_recorte_s: float = PRAZO_DO_RECORTE_S,
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        self.sink = str(sink)
        self.rotulo = rotulo_do_estalo(self.sink)
        self._o_jogo_toca = o_jogo_toca or o_jogo_toca_no_no
        self._argv_de = argv_de or montar_o_argv_do_estalo
        self._lancar: Callable[..., Any] = lancar or lancar_filho
        self._conferir = conferir or conferir_o_destino_do_estalo
        self._ao_mudar = ao_mudar
        self._folga_s = float(folga_s)
        self._prazo_do_recorte_s = float(prazo_do_recorte_s)
        self._relogio = relogio
        self._trava = threading.Lock()
        self._acordar = threading.Event()
        self._fim = threading.Event()
        self._fio: threading.Thread | None = None
        self._proc: Any = None
        from hefesto_dualsense4unix.integrations.endpoint_de_haptica import RecuoDoTocador

        self._vivo = False
        self._vivo_desde: float | None = None
        self._recuo = RecuoDoTocador(relogio)
        self._pendente: tuple[Recorte, float] | None = None
        self._tocando = b""
        self._guarda: tuple[float, bool | None] | None = None
        self.contadores = {"pedidos": 0, "tocados": 0, "calados_pelo_jogo": 0, "atrasados": 0}

    @property
    def vivo(self) -> bool:
        proc = self._proc
        return bool(self._vivo and proc is not None and proc.poll() is None)

    @property
    def recusado(self) -> bool:
        """O tocador recusou e ainda não tenta de novo: o estalo pedido agora não toca."""
        return self._recuo.vale

    @property
    def motivo_da_recusa(self) -> str:
        """Por que recusou, enquanto a recusa vale; vazio sem recusa."""
        return self._recuo.motivo if self._recuo.vale else ""

    def tocar(self, recorte: Recorte) -> None:
        """Põe o estalo na vez: o novo toma o lugar do que ainda não acabou."""
        with self._trava:
            self.contadores["pedidos"] += 1
            self._pendente = (recorte, self._relogio())
            if not self._fim.is_set() and (self._fio is None or not self._fio.is_alive()):
                self._fio = threading.Thread(
                    target=self._correr, name=f"hefesto-{self.rotulo}", daemon=True
                )
                self._fio.start()
        self._acordar.set()

    def parar(self) -> None:
        """Derruba o processo e o fio. Idempotente."""
        self._fim.set()
        self._acordar.set()
        self._matar(self._proc)
        fio = self._fio
        if fio is not None and fio is not threading.current_thread():
            fio.join(timeout=PRAZO_DO_FIO_DO_ESTALO_S)

    def _o_jogo_toca_agora(self) -> bool:
        """O jogo toca no nó do controle? Na dúvida, sim: o jogo manda."""
        agora = self._relogio()
        guarda = self._guarda
        if guarda is None or agora - guarda[0] >= VALIDADE_DA_GUARDA_S:
            try:
                resposta = self._o_jogo_toca(self.sink, self.rotulo)
            except Exception:
                resposta = None
            guarda = self._guarda = (agora, resposta)
        return guarda[1] is not False

    def proximo_bloco(self) -> bytes:
        """O trecho do estalo em curso, ou silêncio. Decide o pendente que ficou pronto."""
        with self._trava:
            pendente = self._pendente
        if pendente is not None:
            recorte, pedido_em = pendente
            if recorte.pronto:
                with self._trava:
                    if self._pendente is pendente:
                        self._pendente = None
                if self._o_jogo_toca_agora():
                    self.contadores["calados_pelo_jogo"] += 1
                else:
                    self.contadores["tocados"] += 1
                    with self._trava:
                        self._tocando = recorte.pcm
            elif self._relogio() - pedido_em > self._prazo_do_recorte_s:
                with self._trava:
                    if self._pendente is pendente:
                        self._pendente = None
                self.contadores["atrasados"] += 1
        with self._trava:
            trecho, self._tocando = (
                self._tocando[:BYTES_DO_BLOCO], self._tocando[BYTES_DO_BLOCO:]
            )
        if len(trecho) < BYTES_DO_BLOCO:
            trecho += _BLOCO_MUDO[len(trecho):]
        return trecho

    @property
    def em_curso(self) -> bool:
        return self._pendente is not None or bool(self._tocando)

    def _avisar(self) -> None:
        aviso = self._ao_mudar
        if aviso is not None:
            with contextlib.suppress(Exception):
                aviso()

    def _recusar(self, motivo: str, *, fixo: bool = False) -> None:
        espera = self._recuo.recusar(motivo, fixo=fixo)
        logger.info("tato_estalo_recusado", no=self.sink, motivo=motivo, espera_s=espera)

    def _correr(self) -> None:
        while not self._fim.is_set():
            self._acordar.wait(timeout=VIGIA_DO_ESTALO_S)
            self._acordar.clear()
            if self._fim.is_set():
                return
            if not self.em_curso:
                continue
            if self.recusado:
                with self._trava:
                    self._pendente, self._tocando = None, b""
                continue
            self._tocar()

    def _tocar(self) -> None:
        argv = self._argv_de(self.sink, self.rotulo)
        if not argv:
            self._recusar("sem_tocador", fixo=True)
            return
        try:
            proc = self._lancar(
                argv, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            logger.debug("tato_estalo_nao_subiu", no=self.sink, err=str(exc))
            self._recusar("nao_subiu")
            return
        self._proc = proc
        motivo = "silencio"
        try:
            fd = proc.stdin.fileno()
            with contextlib.suppress(OSError):
                fcntl.fcntl(fd, getattr(fcntl, "F_SETPIPE_SZ", 1031), CANO_DO_ESTALO)
            os.set_blocking(fd, False)
            motivo = self._escrever_enquanto_toca(proc, fd)
        except Exception as exc:
            logger.debug("tato_estalo_falhou", no=self.sink, err=str(exc))
            motivo = "falhou"
        finally:
            from hefesto_dualsense4unix.integrations.endpoint_de_haptica import (
                SAIDAS_SEM_RECUSA,
                motivo_da_saida,
            )

            estava_vivo = self._vivo
            desde, self._vivo_desde = self._vivo_desde, None
            self._vivo = False
            self._matar(proc)
            self._proc = None
            motivo = motivo_da_saida(
                motivo, parado=self._fim.is_set(), renovado=False,
                vivo_s=None if desde is None else self._relogio() - desde, recuo=self._recuo)
            if motivo not in SAIDAS_SEM_RECUSA:
                self._recusar(motivo)
            logger.info("tato_estalo_saiu", no=self.sink, motivo=motivo)
            if estava_vivo:
                self._avisar()

    def _escrever_enquanto_toca(self, proc: Any, fd: int) -> str:
        silencio_desde: float | None = None
        while not self._fim.is_set():
            if proc.poll() is not None:
                return "morreu"
            agora = self._relogio()
            if self.em_curso:
                silencio_desde = None
            elif silencio_desde is None:
                silencio_desde = agora
            elif agora - silencio_desde >= self._folga_s:
                return "silencio"
            fim = self._escrever(fd, self.proximo_bloco())
            if fim:
                return fim
            if not self._vivo:
                self._vivo = True
                self._vivo_desde = self._relogio()
                logger.info("tato_estalo_de_pe", no=self.sink)
                threading.Thread(
                    target=self._conferir_o_destino, args=(proc,), daemon=True,
                    name=f"hefesto-{self.rotulo}-conferencia",
                ).start()
                self._avisar()
        return "parado"

    def _escrever(self, fd: int, dados: bytes) -> str:
        """Escreve o bloco inteiro e devolve ``""``; senão, ``parado`` ou ``parou_de_ler``."""
        from hefesto_dualsense4unix.integrations.endpoint_de_haptica import escrever_o_bloco

        return escrever_o_bloco(fd, dados, self._fim, self._relogio, continuar_no_cheio=False)

    def _conferir_o_destino(self, proc: Any) -> None:
        """Ligado a outro nó que não o do controle, o tocador morre: nunca na caixa."""
        for espera in ESPERAS_DA_CONFERENCIA_S:
            if self._fim.wait(espera) or proc.poll() is not None:
                return
            try:
                destino = self._conferir(self.rotulo)
            except Exception:
                destino = None
            if destino is None:
                continue
            if destino == self.sink:
                return
            logger.warning("tato_estalo_ligado_a_outro_no", no=self.sink)
            self._recusar("ligado_a_outro_no", fixo=True)
            self._matar(proc)
            return

    @staticmethod
    def _matar(proc: Any) -> None:
        if proc is None:
            return
        with contextlib.suppress(Exception):
            proc.stdin.close()
        with contextlib.suppress(Exception):
            proc.kill()
        with contextlib.suppress(Exception):
            proc.wait(timeout=PRAZO_DA_MORTE_DO_ESTALO_S)


__all__ = [
    "GRAVADORES_DO_FLUXO",
    "MARCA_DO_ESTALO",
    "ROTULO_DO_OUVIDO",
    "SEM_LINK",
    "SEM_NO",
    "DetectorDeTransiente",
    "FluxoDoJogo",
    "OuvidoDoJogo",
    "Recorte",
    "SemLink",
    "TocadorDoEstalo",
    "Transiente",
    "achar_o_fluxo_do_jogo",
    "argv_do_estalo",
    "argv_do_ouvido",
    "conferir_o_alvo_do_ouvido",
    "e_o_fluxo_pedido",
    "lado_da_razao",
    "marca_do_som_do_ouvido",
    "montar_o_argv_do_ouvido",
    "o_jogo_toca_no_no",
    "outro_fluxo_no_no",
    "recorte_pronto",
    "rotulo_do_estalo",
]
