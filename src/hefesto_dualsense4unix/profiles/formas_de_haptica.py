"""As formas do efeito háptico: do toque seco ao som no corpo (funções puras).

A háptica viaja como áudio de quatro canais a 48 kHz; o toque do tiro é uma forma de onda curta
somada aos canais dos atuadores: senos com um ataque e uma queda até zero. O disparo é da receita
do estilo; a forma é a escolha da pessoa, uma por controle (``efeito_haptico`` do perfil). O ganho
é o Sensor háptico, que age adiante: nada aqui lê barra nem perfil. O Som no corpo, o Grão e o
Motor de época são contínuos (o laço do tato os gera por tique). O Eco, o Grão e o Motor de época
o estilo pede e a lista da aba Vibração também mostra (20/10/2026): estão em ``ESCOLHAS``, que a
tela e o perfil validam.
"""
from __future__ import annotations

import functools
import math
from array import array
from dataclasses import dataclass

import numpy as np

from hefesto_dualsense4unix.profiles import sem_efeito as _sem_efeito

TAXA = 48_000

DO_ESTILO = "do_estilo"
SEM_EFEITO = _sem_efeito.VALOR
TOQUE = "toque"
IMPACTO = "impacto"
ESTALO = "estalo"
GUARDA = "guarda"
APARO = "aparo"
SOM_NO_CORPO = "som_no_corpo"
ECO = "eco"
GRAO = "grao"
MOTOR_DE_EPOCA = "motor_de_epoca"

ESCOLHAS: tuple[str, ...] = (
    SEM_EFEITO, DO_ESTILO, TOQUE, IMPACTO, ESTALO, GUARDA, APARO, SOM_NO_CORPO,
    ECO, GRAO, MOTOR_DE_EPOCA)

ROTULOS: dict[str, str] = {
    DO_ESTILO: "Do estilo",
    SEM_EFEITO: _sem_efeito.ROTULO,
    TOQUE: "Toque",
    IMPACTO: "Impacto",
    ESTALO: "Estalo",
    GUARDA: "Guarda",
    APARO: "Aparo",
    SOM_NO_CORPO: "Som no corpo",
    ECO: "Eco",
    GRAO: "Grão",
    MOTOR_DE_EPOCA: "Motor de época",
}

DICAS: dict[str, str] = {
    DO_ESTILO: "O que o estilo pede",
    SEM_EFEITO: "O controle não toca",
    TOQUE: "Um toque seco e curto",
    IMPACTO: "Uma pancada funda",
    ESTALO: "Um clique fino",
    GUARDA: "Metal contra metal, médio",
    APARO: "Metal agudo, mais longo",
    SOM_NO_CORPO: "O grave do jogo vira tremor",
    ECO: "Um Impacto com cauda grave",
    GRAO: "Grãos finos e rápidos, sem parar",
    MOTOR_DE_EPOCA: "O zumbido grosso do rumble antigo",
}

CONTINUAS = frozenset({SOM_NO_CORPO, GRAO, MOTOR_DE_EPOCA})

FORMAS_LONGAS = frozenset({GUARDA, APARO, ECO} | CONTINUAS)

POR_ESTILO: dict[str, str] = {
    "fps": TOQUE,
    "acao": IMPACTO,  # (noqa-acento)
    "luta": IMPACTO,
    "souls": ECO,
    "furtivo": ESTALO,
    "aventura": TOQUE,
    "terror": TOQUE,
    "corrida": SOM_NO_CORPO,
    "simulacao": GRAO,
    "esportes": IMPACTO,
    "plataforma": ESTALO,
    "ritmo": ESTALO,
    "retro": MOTOR_DE_EPOCA,
    "maratona": TOQUE,
    "point_and_click": TOQUE,
    "visual_novel": TOQUE,
}


@dataclass(frozen=True)
class Forma:
    """Senos somados (``hz``, peso; os pesos somam 1), com ataque e duração em ms."""

    componentes: tuple[tuple[int, float], ...]
    ataque_ms: int
    duracao_ms: int | None
    cauda_hz: int = 0
    cauda_ms: int = 0
    cauda_peso: float = 0.55


FORMAS: dict[str, Forma] = {
    TOQUE: Forma(((160, 1.0),), 3, None),
    IMPACTO: Forma(((60, 0.6), (160, 0.4)), 2, 80),
    ESTALO: Forma(((250, 1.0),), 1, 15),
    GUARDA: Forma(((115, 0.6), (220, 0.4)), 3, 850),
    APARO: Forma(((170, 0.5), (270, 0.5)), 3, 600),
    ECO: Forma(((60, 0.6), (160, 0.4)), 2, 380, 50, 300),
}

NOTAS_DA_ASSINATURA: tuple[int, ...] = (150, 165, 180, 195)
ASSINATURAS: dict[str, Forma] = {
    f"toque-{hz}": Forma(((hz, 1.0),), 3, None) for hz in NOTAS_DA_ASSINATURA
}


def forma_da_nota(hz: int | None) -> str:
    """A forma do Toque na nota ``hz``; o Toque de 160 Hz quando a unidade não tem nota."""
    chave = f"toque-{hz}"
    return chave if chave in ASSINATURAS else TOQUE


def amostras(
    chave: str, energia: float, duracao_ms: int | None = None, taxa: int = TAXA
) -> array[float]:
    """As amostras de UMA forma: sobe no ataque, cai até zero no fim, nunca passa de ``energia``."""
    if chave in (GRAO, MOTOR_DE_EPOCA):
        return _volta_da_continua(chave, energia, duracao_ms, taxa)
    forma = FORMAS.get(chave) or ASSINATURAS.get(chave)
    if forma is None:
        raise ValueError(
            f"forma de háptica desconhecida: {chave!r}. As que existem: "
            f"{', '.join((*FORMAS, GRAO, MOTOR_DE_EPOCA))}")
    duracao = forma.duracao_ms if forma.duracao_ms is not None else (duracao_ms or 40)
    n = max(2, round(taxa * max(1, int(duracao)) / 1000))
    forca = max(0.0, min(1.0, float(energia)))
    envelopes, ondas = _molde(chave, n, taxa)
    pares = zip(envelopes, ondas, strict=True)
    return array("f", [forca * envelope * onda for envelope, onda in pares])


@functools.lru_cache(maxsize=32)
def _molde(chave: str, n: int, taxa: int) -> tuple[array[float], array[float]]:
    """O envelope e a onda de uma forma, sem a força: a conta dos senos, feita uma vez por duração.

    O toque sai no laço do tato, no fio do daemon: a Guarda (850 ms, dois senos) custa uns 20 ms
    de conta, e refazê-la a cada tiro seguraria a entrada dos quatro controles.
    """
    forma = FORMAS.get(chave) or ASSINATURAS[chave]
    cauda = round(taxa * forma.cauda_ms / 1000) if forma.cauda_hz else 0
    corpo = max(2, n - cauda)
    ataque = max(1, min(corpo - 1, round(taxa * forma.ataque_ms / 1000)))
    passos = [(2.0 * math.pi * hz / taxa, peso) for hz, peso in forma.componentes]
    envelopes, ondas = array("d", bytes(8 * n)), array("d", bytes(8 * n))
    for i in range(min(n, corpo)):
        if i < ataque:
            envelopes[i] = i / ataque
        else:
            queda = corpo - 1 - ataque
            envelopes[i] = ((corpo - 1 - i) / queda) ** 2 if queda > 0 else 0.0
        ondas[i] = sum(peso * math.sin(passo * i) for passo, peso in passos)
    if cauda and n > corpo:
        sobe = max(1, min(cauda - 1, round(taxa * CAUDA_SOBE_MS / 1000)))
        passo_da_cauda = 2.0 * math.pi * forma.cauda_hz / taxa
        for j in range(n - corpo):
            i = corpo + j
            if j < sobe:
                envelopes[i] = forma.cauda_peso * j / sobe
            else:
                envelopes[i] = forma.cauda_peso * ((n - 1 - i) / (n - 1 - corpo - sobe)) ** 2
            ondas[i] = math.sin(passo_da_cauda * j)
    return envelopes, ondas


CAUDA_SOBE_MS = 20


def escolha_valida(valor: object) -> str | None:
    """A escolha do perfil como chave conhecida; ``None`` quando não há escolha ou não se lê.

    ``None`` é a lista que ninguém escolheu, e :func:`escolha_que_vale` diz o que vale.
    """
    return valor if isinstance(valor, str) and valor in ESCOLHAS else None


def tem_estilo(estilo: object) -> bool:
    """O perfil tem um estilo que pede efeito? O Nativo, o Personalizado e a chave que não se
    conhece são como o perfil sem estilo: a mão da pessoa manda."""
    if not isinstance(estilo, str) or not estilo:
        return False
    from hefesto_dualsense4unix.profiles.estilos_de_jogo import (
        POR_CHAVE,
        SEM_COR,
        chave_do_catalogo,
    )

    chave = chave_do_catalogo(estilo)
    return chave in POR_CHAVE and chave not in SEM_COR


def escolha_que_vale(valor: object, estilo: object,
                     escolhas: tuple[str, ...] = ESCOLHAS) -> str:
    """O que uma lista de efeito do controle vale: a escolha guardada, «—» e «Do estilo» inclusive.

    Sem escolha (ou com texto que a lista não conhece), vale «Do estilo» num perfil com estilo e
    «—» num perfil sem. O dono único das três listas (gatilho, efeito háptico e padrão dos
    motores), na tela e no daemon (D-0311-A-LISTA-SEM-ESCOLHA-SEGUE-O-ESTILO-DO-PERFIL).
    """
    if isinstance(valor, str) and valor in escolhas:
        return valor
    return DO_ESTILO if tem_estilo(estilo) else SEM_EFEITO


def forma_do_estilo(estilo: object) -> str:
    """A forma que o estilo pede; o Toque de hoje quando ele não pede nenhuma.

    A chave que saiu do catálogo (o Arco) vale pela do estilo que a recebeu.
    """
    if not isinstance(estilo, str):
        return TOQUE
    from hefesto_dualsense4unix.profiles.estilos_de_jogo import chave_do_catalogo

    return POR_ESTILO.get(str(chave_do_catalogo(estilo)), TOQUE)


def forma_que_vale(escolha: object, estilo: object, economia: bool = False) -> str | None:
    """A forma que toca de verdade, ou ``None`` quando este controle não toca.

    A escolha vale por :func:`escolha_que_vale`. O «—» não toca; «Do estilo» toca a que o estilo
    pede. ``economia`` é a Bateria longa: Guarda, Aparo e Eco viram o Toque, e as contínuas calam.
    """
    chave = escolha_que_vale(escolha, estilo)
    if chave == SEM_EFEITO:
        return None
    if chave == DO_ESTILO:
        chave = forma_do_estilo(estilo)
        if chave == SEM_EFEITO:
            return None
    if economia and chave in FORMAS_LONGAS:
        return None if chave in CONTINUAS else TOQUE
    return chave


CORTE_BAIXO_HZ = 40
CORTE_ALTO_HZ = 220
GANHO_DO_CORPO = 1.0
TETO_DO_CORPO = 0.7
_ESCALA_DO_PCM = 32768.0


_TRECHO_DO_FILTRO = 256


class _Biquad:
    """Um filtro de segunda ordem (Butterworth), com o estado entre os pedaços.

    Passa o pedaço inteiro de uma vez: em trechos de :data:`_TRECHO_DO_FILTRO` amostras, a
    resposta ao impulso dos polos e a resposta ao estado de antes, contadas uma vez; o mesmo
    resultado da recursão amostra por amostra.
    """

    def __init__(self, tipo: str, corte_hz: float, taxa: int) -> None:
        w = 2.0 * math.pi * corte_hz / taxa
        cos_w, alfa = math.cos(w), math.sin(w) / (2.0 * 0.7071067811865476)
        if tipo == "passa-baixa":
            b0 = b2 = (1.0 - cos_w) / 2.0
            b1 = 1.0 - cos_w
        else:
            b0 = b2 = (1.0 + cos_w) / 2.0
            b1 = -(1.0 + cos_w)
        a0 = 1.0 + alfa
        self.b0, self.b1, self.b2 = b0 / a0, b1 / a0, b2 / a0
        self.a1, self.a2 = (-2.0 * cos_w) / a0, (1.0 - alfa) / a0
        self.x1 = self.x2 = self.y1 = self.y2 = 0.0
        n = _TRECHO_DO_FILTRO
        impulso = np.zeros(n)
        for i in range(n):
            impulso[i] = ((1.0 if i == 0 else 0.0)
                          - self.a1 * (impulso[i - 1] if i >= 1 else 0.0)
                          - self.a2 * (impulso[i - 2] if i >= 2 else 0.0))
        self._impulso = impulso
        self._do_y1 = -self.a1 * impulso - self.a2 * np.concatenate(([0.0], impulso[:-1]))
        self._do_y2 = -self.a2 * impulso

    def passar(self, x: np.ndarray) -> np.ndarray:
        """O pedaço ``x`` filtrado, continuando de onde o pedaço anterior parou."""
        saida = np.empty(len(x))
        for de in range(0, len(x), _TRECHO_DO_FILTRO):
            trecho = x[de:de + _TRECHO_DO_FILTRO]
            n = len(trecho)
            antes = np.concatenate(([self.x2, self.x1], trecho))
            direto = self.b0 * antes[2:] + self.b1 * antes[1:-1] + self.b2 * antes[:-2]
            y = (np.convolve(direto, self._impulso[:n])[:n]
                 + self.y1 * self._do_y1[:n] + self.y2 * self._do_y2[:n])
            saida[de:de + n] = y
            self.x2, self.x1 = float(antes[-2]), float(antes[-1])
            self.y2, self.y1 = (float(y[-2]) if n > 1 else self.y1), float(y[-1])
        return saida


class FiltroDoCorpo:
    """O som do jogo (PCM estéreo, s16le) vira o grave de 40 a 220 Hz, mono, no nível do jogo.

    O ganho de entrada é :data:`GANHO_DO_CORPO`: no meio da barra do Sensor háptico (o fator 1) o
    corpo é o grave como o jogo mandou. Sem teto: o teto é do :class:`TetoDoCorpo` de cada
    controle, que limita sem quadrar a onda.
    """

    def __init__(self, taxa: int = TAXA) -> None:
        self.taxa = taxa
        self._alto = _Biquad("passa-alta", CORTE_BAIXO_HZ, taxa)
        self._baixo = _Biquad("passa-baixa", CORTE_ALTO_HZ, taxa)

    def processar(self, pcm: bytes) -> array[float]:
        """O pedaço filtrado. Meio quadro solto no fim do pedaço é descartado."""
        quadros = np.frombuffer(pcm[: len(pcm) - len(pcm) % 4], dtype="<i2").reshape(-1, 2)
        mono = quadros.sum(axis=1, dtype=np.float64) / (2.0 * _ESCALA_DO_PCM)
        filtrado = GANHO_DO_CORPO * self._baixo.passar(self._alto.passar(mono))
        return array("f", filtrado.astype(np.float32).tobytes())


FRACAO_DO_SUSTO = 0.7
SOLTURA_DO_SUSTO_S = 3.0
FREQUENCIA_DA_SOLTURA_HZ = 50


def teto_do_susto() -> float:
    """O teto do corpo antes do ganho do Sensor háptico: 70% do pico que sai no topo da barra.

    O mesmo em toda posição da barra: o ganho de cada controle vem depois (o laço do cabo, a
    ponte do rádio) e mede o corpo inteiro, do 0 ao 100, sem que o PCM corte no 100.
    """
    from hefesto_dualsense4unix.profiles.schema import HAPTICA_FATOR_MAX

    return FRACAO_DO_SUSTO * min(TETO_DO_CORPO, 1.0 / HAPTICA_FATOR_MAX)


def _curva_da_soltura(fracao: float) -> float:
    return 0.5 * (1.0 + math.cos(math.pi * min(1.0, max(0.0, fracao))))


class TetoDoCorpo:
    """O teto do Som no corpo de um controle: o som alto sai no teto, e o susto solta devagar.

    O ganho cai na hora em que o grave passa do teto e volta em :data:`SOLTURA_DO_SUSTO_S`, sem
    quadrar a onda. O som alto é o que passa do pico de antes (o teto sobre
    :data:`FRACAO_DO_SUSTO`): quando ele acaba, uma cauda grave segura o nível do teto e desce até
    zero em :data:`SOLTURA_DO_SUSTO_S`, sem passar do teto somada ao que o jogo ainda toca. O
    grave que nunca gritou não ganha cauda.
    """

    def __init__(self, teto: float | None = None, taxa: int = TAXA) -> None:
        self.teto = teto_do_susto() if teto is None else teto
        self.taxa = taxa
        self._pico = 0.0
        self._ganho = 1.0
        self._desde_o_alto: int | None = None
        self._fase = 0.0

    @property
    def soltando(self) -> bool:
        """A cauda do susto ainda soa."""
        return self._desde_o_alto is not None

    def passar(self, amostras: array[float]) -> array[float]:
        """O pedaço sob o teto, com a cauda do susto somada enquanto solta."""
        n = len(amostras)
        if not n:
            return array("f")
        teto = max(0.0, self.teto)
        valores = np.asarray(amostras, dtype=np.float64)
        entrada = float(np.abs(valores).max())
        self._pico = max(entrada, self._pico * math.exp(-n / (self.taxa * SOLTURA_DO_SUSTO_S)))
        alvo = teto / self._pico if self._pico > teto else 1.0
        antes, self._ganho = self._ganho, alvo
        if alvo <= antes:
            saida = valores * alvo
        else:
            saida = valores * (antes + (alvo - antes) / n * np.arange(n, dtype=np.float64))
        saida = saida.astype(np.float32)
        if entrada * FRACAO_DO_SUSTO > teto:
            self._desde_o_alto = 0
            return array("f", saida.tobytes())
        if self._desde_o_alto is None:
            return array("f", saida.tobytes())
        self._desde_o_alto += n
        fracao = self._desde_o_alto / (self.taxa * SOLTURA_DO_SUSTO_S)
        if fracao >= 1.0:
            self._desde_o_alto = None
            return array("f", saida.tobytes())
        cauda = teto * _curva_da_soltura(fracao) - float(np.abs(saida).max())
        if cauda <= 0.0:
            return array("f", saida.tobytes())
        giro = 2.0 * math.pi * FREQUENCIA_DA_SOLTURA_HZ / self.taxa
        fase = self._fase
        self._fase = (fase + giro * n) % (2.0 * math.pi)
        onda = np.sin(fase + giro * np.arange(n, dtype=np.float64))
        return array("f", (saida + cauda * onda).astype(np.float32).tobytes())


GRAO_MS = 6
GRAO_FOLGA_MIN_MS = 12
GRAO_FOLGA_VARIA_MS = 26
GRAO_HZ = (180, 200, 220, 240, 260)
GRAO_AMPLITUDES = (0.35, 0.48, 0.6)
_SEMENTE_DO_GRAO = 20_101_920

EPOCA_HZ_MIN = 30.0
EPOCA_HZ_MAX = 50.0
EPOCA_ARRANQUE_S = 0.120
EPOCA_PARADA_S = 0.250
_EPOCA_HARMONICA = 0.18


@functools.lru_cache(maxsize=4)
def _graos_prontos(taxa: int) -> tuple[array[float], ...]:
    """Os grãos feitos: cada um é um seno com janela de Hann; a conta se faz uma vez por taxa."""
    n = max(4, round(taxa * GRAO_MS / 1000))
    prontos = []
    for hz in GRAO_HZ:
        for pico in GRAO_AMPLITUDES:
            passo = 2.0 * math.pi * hz / taxa
            prontos.append(array("f", [
                pico * (0.5 - 0.5 * math.cos(2.0 * math.pi * i / (n - 1))) * math.sin(passo * i)
                for i in range(n)]))
    return tuple(prontos)


class GeradorDoGrao:
    """Os grãos finos e rápidos, sem parar: sempre os mesmos para a mesma semente.

    O sorteio é um congruencial (sem ``random``): o que se ouve é função da semente e de quantas
    amostras já saíram, e nenhum grão passa do teto do corpo.
    """

    def __init__(self, taxa: int = TAXA, semente: int = _SEMENTE_DO_GRAO) -> None:
        self.taxa = taxa
        self._estado = (semente % 2_147_483_646) + 1
        self._graos = _graos_prontos(taxa)
        self._resto: array[float] = array("f")

    def _sortear(self) -> int:
        self._estado = (self._estado * 48_271) % 2_147_483_647
        return self._estado

    def gerar(self, n: int) -> array[float]:
        """As próximas ``n`` amostras (mono)."""
        while len(self._resto) < n:
            sorteio = self._sortear()
            self._resto.extend(self._graos[sorteio % len(self._graos)])
            folga_ms = GRAO_FOLGA_MIN_MS + (sorteio >> 8) % GRAO_FOLGA_VARIA_MS
            self._resto.extend(array("f", bytes(4 * round(self.taxa * folga_ms / 1000))))
        saida = self._resto[:n]
        self._resto = self._resto[n:]
        return saida


class GeradorDoMotorDeEpoca:
    """O zumbido do motor de peso: segue o nível do rumble do jogo, subindo e arrastando.

    ``gerar(n, nivel)`` dá ``n`` amostras com o alvo ``nivel`` (0 a 1, a força do rumble do jogo).
    A amplitude anda até o alvo num polo só, mais devagar na subida que no corpo do toque e mais
    devagar ainda na descida; a fase não reinicia entre um pedaço e outro. Com ``nivel`` zero e a
    amplitude já no fundo, o pedaço sai todo em silêncio.
    """

    def __init__(self, taxa: int = TAXA) -> None:
        self.taxa = taxa
        self._amplitude = 0.0
        self._fase = 0.0

    @property
    def amplitude(self) -> float:
        return self._amplitude

    @property
    def calado(self) -> bool:
        """A amplitude já arrastou até o silêncio."""
        return self._amplitude < 0.005

    def gerar(self, n: int, nivel: float) -> array[float]:
        if n <= 0:
            return array("f")
        alvo = max(0.0, min(1.0, float(nivel)))
        de = self._amplitude
        tau = EPOCA_ARRANQUE_S if alvo > de else EPOCA_PARADA_S
        ate = alvo + (de - alvo) * math.exp(-(n / self.taxa) / tau)
        if ate < 0.005 and alvo == 0.0:
            ate = 0.0
        hz = EPOCA_HZ_MIN + (EPOCA_HZ_MAX - EPOCA_HZ_MIN) * max(de, ate)
        passo = 2.0 * math.pi * hz / self.taxa
        fase, degrau = self._fase, (ate - de) / n
        saida = array("f", [
            TETO_DO_CORPO * (de + degrau * i)
            * ((1.0 - _EPOCA_HARMONICA) * math.sin(fase + passo * i)
               + _EPOCA_HARMONICA * math.sin(2.0 * (fase + passo * i)))
            for i in range(n)])
        self._fase = (fase + passo * n) % (2.0 * math.pi)
        self._amplitude = ate
        return saida


def _volta_da_continua(
    chave: str, energia: float, duracao_ms: int | None, taxa: int
) -> array[float]:
    """Um trecho finito de uma contínua, para o teste: sempre o mesmo, e em zero no fim.

    O Motor de época sobe com a ``energia`` como nível do rumble por 70 % do trecho e arrasta no
    resto; o Grão é a sequência dos grãos. O fim tem 3 ms de descida até zero.
    """
    n = max(2, round(taxa * max(1, int(duracao_ms or 200)) / 1000))
    forca = max(0.0, min(1.0, float(energia)))
    if chave == GRAO:
        brutas = GeradorDoGrao(taxa).gerar(n)
        saida = array("f", [forca * x for x in brutas])
    else:
        gerador = GeradorDoMotorDeEpoca(taxa)
        corte = max(1, round(n * 0.7))
        saida = gerador.gerar(corte, forca)
        saida.extend(gerador.gerar(n - corte, 0.0))
    descida = min(n, max(2, round(taxa * 0.003)))
    for i in range(descida):
        saida[n - 1 - i] *= i / descida
    return saida


SEM_TIMBRE = frozenset({"nativo", "personalizado", "retro", "reservado"})
SEM_CORPO = frozenset({"luta", "plataforma", "ritmo", "furtivo", "esportes"})
SEM_GRAO = frozenset({"luta", "plataforma", "ritmo", "souls", "esportes"})
CORPO_HZ = 40
PESO_DA_HARMONICA = 0.33
GRAOS_DO_TIMBRE_POR_S = 40
GRAO_DO_TIMBRE_MS = 4
GANHO_DO_GRAO_DO_TIMBRE = 0.6
HZ_DO_FORTE = 60
HZ_DO_FRACO = 160


def timbre_do_rumble(
    estilo: object, forma: str | None, classe: str | None, onda: str | None = None
) -> str | None:
    """A chave do timbre de uma classe do rumble neste controle; ``None`` é o seno de hoje.

    ``forma`` é a de :func:`forma_que_vale` do controle (a escolha dele ou a do estilo).
    """
    from hefesto_dualsense4unix.integrations import classe_do_rumble as classes
    from hefesto_dualsense4unix.profiles.estilos_de_jogo import chave_do_catalogo

    if not isinstance(estilo, str) or classe is None:
        return None
    chave = str(chave_do_catalogo(estilo))
    if chave in SEM_TIMBRE or forma is None:
        return None
    if classe == classes.PERIODICO:
        return f"periodico:{onda}" if onda not in (None, classes.SENO) else None
    if classe == classes.GOLPE:
        golpe = forma if forma in FORMAS or forma in ASSINATURAS else TOQUE
        return f"golpe:{golpe}"
    if classe == classes.CONTINUO_GRAVE:
        return None if chave in SEM_CORPO else "corpo"
    if classe == classes.CONTINUO_FINO:
        return None if chave in SEM_GRAO else "grao"
    return None


def _no_ciclo(hz: int, ciclo: int, taxa: int) -> int:
    """A frequência mais próxima que fecha o ciclo do tocador (20 Hz em 2400 quadros a 48 kHz)."""
    passo = max(1, taxa // ciclo)
    return max(passo, round(hz / passo) * passo)


def _seno_do_ciclo(hz: int, ciclo: int, taxa: int) -> list[float]:
    return [math.sin(2.0 * math.pi * hz * k / taxa) for k in range(ciclo)]


def _ate_o_pico(onda: list[float]) -> list[float]:
    pico = max((abs(v) for v in onda), default=0.0)
    return [v / pico for v in onda] if pico > 0 else onda


def _onda_periodica(onda: str, hz: int, ciclo: int, taxa: int) -> list[float]:
    """A onda do jogo na frequência do canal, por cima do seno: ``|onda| >= |seno|``."""
    from hefesto_dualsense4unix.integrations import classe_do_rumble as classes

    seno = _seno_do_ciclo(hz, ciclo, taxa)
    periodo = taxa / hz
    saida: list[float] = []
    for k, s in enumerate(seno):
        sinal = 1.0 if s >= 0 else -1.0
        fase = (k % periodo) / periodo
        if onda == classes.QUADRADA:
            v = sinal
        elif onda == classes.TRIANGULO:
            tri = 1.0 - 4.0 * abs(fase - 0.25) if fase < 0.75 else 4.0 * (fase - 1.0)
            v = sinal * max(abs(s), min(1.0, abs(tri) * math.pi / 2.0))
        elif onda == classes.DENTE_QUE_SOBE:
            v = sinal * max(abs(s), (fase * 2.0) % 1.0)
        elif onda == classes.DENTE_QUE_DESCE:
            v = sinal * max(abs(s), 1.0 - (fase * 2.0) % 1.0)
        else:
            v = s
        saida.append(v)
    return saida


@functools.lru_cache(maxsize=64)
def ciclos_do_timbre(
    chave: str, ciclo: int = 2400, taxa: int = TAXA
) -> tuple[tuple[float, ...], tuple[float, ...]]:
    """O ciclo ``(forte, fraco)`` do timbre, de pico 1, na ordem dos canais 3 e 4 do bloco."""
    forte = _seno_do_ciclo(HZ_DO_FORTE, ciclo, taxa)
    fraco = _seno_do_ciclo(HZ_DO_FRACO, ciclo, taxa)
    tipo, _, nome = chave.partition(":")
    if tipo == "golpe":
        forma = FORMAS.get(nome) or ASSINATURAS.get(nome) or FORMAS[TOQUE]
        partes = [(_no_ciclo(hz, ciclo, taxa), peso) for hz, peso in forma.componentes]
        if forma.cauda_hz:
            partes.append((_no_ciclo(forma.cauda_hz, ciclo, taxa), forma.cauda_peso))
        mistura = [0.0] * ciclo
        for hz, peso in partes:
            for k, v in enumerate(_seno_do_ciclo(hz, ciclo, taxa)):
                mistura[k] += peso * v
        forte = fraco = _ate_o_pico(mistura)
    elif tipo == "corpo":
        base = _seno_do_ciclo(CORPO_HZ, ciclo, taxa)
        harmonica = _seno_do_ciclo(3 * CORPO_HZ, ciclo, taxa)
        forte = _ate_o_pico(
            [b + PESO_DA_HARMONICA * h for b, h in zip(base, harmonica, strict=True)]
        )
    elif tipo == "grao":
        a_cada = max(1, taxa // GRAOS_DO_TIMBRE_POR_S)
        largura = max(2, taxa * GRAO_DO_TIMBRE_MS // 1000)
        grao = [
            math.sin(math.pi * (k % a_cada) / largura) if k % a_cada < largura else 0.0
            for k in range(ciclo)
        ]
        fraco = [
            max(-1.0, min(1.0, s * (1.0 + GANHO_DO_GRAO_DO_TIMBRE * g)))
            for s, g in zip(fraco, grao, strict=True)
        ]
    elif tipo == "periodico":
        forte = _onda_periodica(nome, HZ_DO_FORTE, ciclo, taxa)
        fraco = _onda_periodica(nome, HZ_DO_FRACO, ciclo, taxa)
    return tuple(forte), tuple(fraco)


__all__ = [
    "APARO",
    "ASSINATURAS",
    "CONTINUAS",
    "CORPO_HZ",
    "CORTE_ALTO_HZ",
    "CORTE_BAIXO_HZ",
    "DICAS",
    "DO_ESTILO",
    "ECO",
    "ESCOLHAS",
    "ESTALO",
    "FORMAS",
    "FORMAS_LONGAS",
    "FRACAO_DO_SUSTO",
    "FREQUENCIA_DA_SOLTURA_HZ",
    "GANHO_DO_CORPO",
    "GANHO_DO_GRAO_DO_TIMBRE",
    "GRAO",
    "GRAOS_DO_TIMBRE_POR_S",
    "GRAO_DO_TIMBRE_MS",
    "GUARDA",
    "HZ_DO_FORTE",
    "HZ_DO_FRACO",
    "IMPACTO",
    "MOTOR_DE_EPOCA",
    "NOTAS_DA_ASSINATURA",
    "PESO_DA_HARMONICA",
    "POR_ESTILO",
    "ROTULOS",
    "SEM_CORPO",
    "SEM_EFEITO",
    "SEM_GRAO",
    "SEM_TIMBRE",
    "SOLTURA_DO_SUSTO_S",
    "SOM_NO_CORPO",
    "TAXA",
    "TETO_DO_CORPO",
    "TOQUE",
    "FiltroDoCorpo",
    "Forma",
    "GeradorDoGrao",
    "GeradorDoMotorDeEpoca",
    "TetoDoCorpo",
    "amostras",
    "ciclos_do_timbre",
    "escolha_que_vale",
    "escolha_valida",
    "forma_da_nota",
    "forma_do_estilo",
    "forma_que_vale",
    "tem_estilo",
    "teto_do_susto",
    "timbre_do_rumble",
]
