from __future__ import annotations

import colorsys
import math
import random
from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from hefesto_dualsense4unix.core.bateria import e_baixa
from hefesto_dualsense4unix.core.roteador_de_movimento import GRAVIDADE_MINIMA_G
from hefesto_dualsense4unix.profiles.estilos_de_jogo import DISTANCIA_MINIMA
from hefesto_dualsense4unix.profiles.schema import (
    BASES_DA_MAO_DA_LUZ,
    BASES_DE_AMBIENTE_DA_LUZ,
    BASES_DO_SOM_DA_LUZ,
    EfeitoDaLuz,
)

RGB = tuple[int, int, int]

PISO_DO_RESPIRAR = 0.08
PISO_DO_PISCAR = 0.15
PISO_DA_BATIDA = 0.25
BORDA_DO_PISCAR_S = 0.150
TETO_DO_PISCAR_HZ = 3.0
PISO_DO_PISCAR_HZ = 0.3
PISO_DA_ONDA = 0.20
LEDS_DA_ONDA = 5
LED_DO_MEIO_DA_ONDA = LEDS_DA_ONDA // 2
MEIA_LARGURA_DA_ONDA = 1.5
LIMIAR_DA_LUZINHA_DA_ONDA = 0.5
PISO_DO_RELAMPAGO = 0.20
SUBIDA_DO_RELAMPAGO_S = 0.12
DESCIDA_DO_RELAMPAGO_S = 0.30
ECO_DO_RELAMPAGO_S = 0.50
FORCA_DO_ECO = 0.7
DESCIDA_DO_ECO_S = 0.25
PISO_DA_CHAMA = 0.6
TETO_DA_CHAMA = 1.0
DESLOCAMENTO_DA_MARE = 30.0 / 360.0
VOLTA_MINIMA_DO_ARCO_IRIS_S = 8.0
DEFASAGEM_DO_ARCO_IRIS = 0.25
PISO_DO_ACENDE = 0.25
VAIVENS_DO_ACENDE_POR_S = 3.0
TETO_DO_ACENDE_POR_S = 2.0 * (1.0 - PISO_DO_ACENDE) * VAIVENS_DO_ACENDE_POR_S
MEIO_VAIVEM_DO_ACENDE_S = 1.0 / (2.0 * VAIVENS_DO_ACENDE_POR_S)
RITMO_DA_BATERIA = 2
ESTADOS_DE_CARGA_EM_DIA = frozenset({"carregando", "cheio"})
BASES_DO_RELOGIO_COMUM = frozenset(
    {"arco-iris", "mare", "aurora", "respira-em-cores"})

BASES_DE_DADO_VIVO = frozenset(
    BASES_DA_MAO_DA_LUZ + BASES_DO_SOM_DA_LUZ
    + tuple(b for b in BASES_DE_AMBIENTE_DA_LUZ if b != "aurora") + ("ondulacao",))
BASES_COM_LUZINHAS = frozenset({"estrelas", "onda", "ondulacao", "vaivem", "enche"})
COR_DO_TRIANGULO: RGB = (0, 255, 0)
COR_DO_CIRCULO: RGB = (255, 0, 0)
COR_DO_XIS: RGB = (0, 0, 255)
COR_DO_QUADRADO: RGB = (255, 105, 180)
CORES_DOS_SIMBOLOS: Mapping[str, RGB] = {
    "triangle": COR_DO_TRIANGULO,
    "circle": COR_DO_CIRCULO,
    "cross": COR_DO_XIS,
    "square": COR_DO_QUADRADO,
}
PISO_DO_REAGE = PISO_DO_ACENDE
SUBIDA_DO_REAGE_S = 0.12
SUBIDAS_DO_REAGE_POR_S = 3
VOLTAS_DO_MATIZ_POR_S = 1.0
INCLINACAO_MINIMA_G = 0.17
VOLTA_DO_TOQUE = 300.0 / 360.0

_RITMO_MAXIMO = 10


def _inteiro(valor: float) -> int:
    return max(0, min(255, round(valor)))


def _escalar(cor: RGB, fator: float) -> RGB:
    return (_inteiro(cor[0] * fator), _inteiro(cor[1] * fator), _inteiro(cor[2] * fator))


def _entre_ritmos(ritmo: int, no_mais_lento: float, no_mais_rapido: float) -> float:
    passo = (max(1, min(_RITMO_MAXIMO, ritmo)) - 1) / (_RITMO_MAXIMO - 1)
    return no_mais_lento + (no_mais_rapido - no_mais_lento) * passo


def _suave(u: float) -> float:
    u = max(0.0, min(1.0, u))
    return 0.5 - 0.5 * math.cos(math.pi * u)


def periodo_do_respirar_s(ritmo: int) -> float:
    return 10.0 / max(1, ritmo)


def frequencia_do_piscar_hz(ritmo: int) -> float:
    hz = PISO_DO_PISCAR_HZ + (max(1, ritmo) - 1) * 0.3
    return min(TETO_DO_PISCAR_HZ, hz)


def periodo_do_arco_iris_s(ritmo: int) -> float:
    return max(VOLTA_MINIMA_DO_ARCO_IRIS_S, _entre_ritmos(ritmo, 20.0, VOLTA_MINIMA_DO_ARCO_IRIS_S))


def periodo_da_batida_s(ritmo: int) -> float:
    return _entre_ritmos(ritmo, 2.5, 1.0)


def troca_da_chama_s(ritmo: int) -> float:
    return _entre_ritmos(ritmo, 3.0, 1.0)


def periodo_da_mare_s(ritmo: int) -> float:
    return _entre_ritmos(ritmo, 16.0, 8.0)


def periodo_da_onda_s(ritmo: int) -> float:
    return _entre_ritmos(ritmo, 6.0, 1.5)


def periodo_do_relampago_s(ritmo: int) -> float:
    return _entre_ritmos(ritmo, 7.0, 1.4)


def brilho_do_respirar(t: float, periodo_s: float) -> float:
    fase = (t / periodo_s) % 1.0
    return PISO_DO_RESPIRAR + (1.0 - PISO_DO_RESPIRAR) * (0.5 - 0.5 * math.cos(2 * math.pi * fase))


def brilho_do_piscar(t: float, hz: float) -> float:
    periodo = 1.0 / hz
    borda = min(BORDA_DO_PISCAR_S, periodo / 2)
    x = t % periodo
    meio = periodo / 2
    if x < meio - borda:
        return 1.0
    if x < meio:
        return 1.0 - (1.0 - PISO_DO_PISCAR) * _suave((x - (meio - borda)) / borda)
    if x < periodo - borda:
        return PISO_DO_PISCAR
    return PISO_DO_PISCAR + (1.0 - PISO_DO_PISCAR) * _suave((x - (periodo - borda)) / borda)


def _lombada(x: float, centro: float, meia_largura: float) -> float:
    distancia = abs(x - centro)
    if distancia >= meia_largura:
        return 0.0
    return 0.5 + 0.5 * math.cos(math.pi * distancia / meia_largura)


def brilho_da_batida(t: float, periodo_s: float) -> float:
    x = (t / periodo_s) % 1.0
    pico = max(_lombada(x, 0.10, 0.10), 0.8 * _lombada(x, 0.34, 0.10))
    return PISO_DA_BATIDA + (1.0 - PISO_DA_BATIDA) * pico


def brilho_da_onda(t: float, periodo_s: float, led: int = LED_DO_MEIO_DA_ONDA) -> float:
    fase = (t / periodo_s) % 1.0
    curso = LEDS_DA_ONDA - 1 + 2 * MEIA_LARGURA_DA_ONDA
    crista = -MEIA_LARGURA_DA_ONDA + fase * curso
    return PISO_DA_ONDA + (1.0 - PISO_DA_ONDA) * _lombada(led, crista, MEIA_LARGURA_DA_ONDA)


def brilhos_da_onda(t: float, periodo_s: float) -> tuple[float, ...]:
    return tuple(brilho_da_onda(t, periodo_s, led) for led in range(LEDS_DA_ONDA))


def luzinhas_da_onda(
    t: float, periodo_s: float
) -> tuple[bool, bool, bool, bool, bool] | None:
    return _luzinhas_pelo_limiar(brilhos_da_onda(t, periodo_s))


def _luzinhas_pelo_limiar(brilhos: Sequence[float]) -> tuple[bool, bool, bool, bool, bool] | None:
    corte = PISO_DA_ONDA + (1.0 - PISO_DA_ONDA) * LIMIAR_DA_LUZINHA_DA_ONDA
    a, b, c, d, e = (brilho >= corte for brilho in brilhos)
    acesas = (a, b, c, d, e)
    return acesas if any(acesas) else None


def periodo_do_vaivem_s(ritmo: int) -> float:
    return _entre_ritmos(ritmo, 8.0, 2.0)


def crista_do_vaivem(t: float, periodo_s: float) -> float:
    fase = (t / periodo_s) % 1.0
    ida = 1.0 - abs(2.0 * fase - 1.0)
    return -MEIA_LARGURA_DA_ONDA + ida * (LEDS_DA_ONDA - 1 + MEIA_LARGURA_DA_ONDA)


def brilhos_do_vaivem(t: float, periodo_s: float) -> tuple[float, ...]:
    crista = crista_do_vaivem(t, periodo_s)
    return tuple(PISO_DA_ONDA + (1.0 - PISO_DA_ONDA) * _lombada(led, crista, MEIA_LARGURA_DA_ONDA)
                 for led in range(LEDS_DA_ONDA))


def brilho_do_vaivem(t: float, periodo_s: float) -> float:
    return brilhos_do_vaivem(t, periodo_s)[LED_DO_MEIO_DA_ONDA]


PASSOS_DO_ENCHE = LEDS_DA_ONDA + 2


def passo_do_enche_s(ritmo: int) -> float:
    return _entre_ritmos(ritmo, 1.2, 0.4)


def luzinhas_do_enche(t: float, passo_s: float) -> tuple[bool, bool, bool, bool, bool] | None:
    passo = int(t / passo_s) % PASSOS_DO_ENCHE
    if passo == PASSOS_DO_ENCHE - 1:
        return None
    acesas = min(passo + 1, LEDS_DA_ONDA)
    a, b, c, d, e = (led < acesas for led in range(LEDS_DA_ONDA))
    return (a, b, c, d, e)


def brilho_do_enche(t: float, passo_s: float) -> float:
    corrido = t / passo_s
    passo = int(corrido) % PASSOS_DO_ENCHE
    u = _suave(corrido - math.floor(corrido))

    def nivel(acesas: int) -> float:
        return PISO_DA_ONDA + (1.0 - PISO_DA_ONDA) * acesas / LEDS_DA_ONDA

    if passo < LEDS_DA_ONDA:
        brilho = nivel(passo) + (nivel(passo + 1) - nivel(passo)) * u
    elif passo == LEDS_DA_ONDA:
        brilho = 1.0
    else:
        brilho = 1.0 - (1.0 - PISO_DA_ONDA) * u
    em_degraus = round(brilho * DEGRAUS_DA_BARRA_DAS_ESTRELAS) / DEGRAUS_DA_BARRA_DAS_ESTRELAS
    return max(PISO_DA_ONDA, min(1.0, em_degraus))


def luzinhas_no_instante(
    efeito: EfeitoDaLuz, t: float
) -> tuple[bool, bool, bool, bool, bool] | None:
    if efeito.base == "onda":
        return luzinhas_da_onda(t, periodo_da_onda_s(efeito.ritmo))
    if efeito.base == "vaivem":
        return _luzinhas_pelo_limiar(brilhos_do_vaivem(t, periodo_do_vaivem_s(efeito.ritmo)))
    if efeito.base == "enche":
        return luzinhas_do_enche(t, passo_do_enche_s(efeito.ritmo))
    return None


def _clarao(x: float, subida_s: float, descida_s: float) -> float:
    if x < 0.0 or x >= subida_s + descida_s:
        return 0.0
    if x < subida_s:
        return _suave(x / subida_s)
    return 1.0 - _suave((x - subida_s) / descida_s)


def brilho_do_relampago(t: float, periodo_s: float) -> float:
    x = t % periodo_s
    pico = max(
        _clarao(x, SUBIDA_DO_RELAMPAGO_S, DESCIDA_DO_RELAMPAGO_S),
        FORCA_DO_ECO * _clarao(x - ECO_DO_RELAMPAGO_S, SUBIDA_DO_RELAMPAGO_S, DESCIDA_DO_ECO_S),
    )
    return PISO_DO_RELAMPAGO + (1.0 - PISO_DO_RELAMPAGO) * pico


_MASCARA_64 = (1 << 64) - 1


def _sorteio(semente: int, k: int) -> float:
    z = (semente + (k + 1) * 0x9E3779B97F4A7C15) & _MASCARA_64
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & _MASCARA_64
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & _MASCARA_64
    z ^= z >> 31
    return z / float(1 << 64)


def _alvo_da_chama(semente: int, k: int) -> float:
    return PISO_DA_CHAMA + (TETO_DA_CHAMA - PISO_DA_CHAMA) * _sorteio(semente, k)


def brilho_da_chama(t: float, troca_s: float, semente: int) -> float:
    k = math.floor(t / troca_s)
    u = (t - k * troca_s) / troca_s
    de, para = _alvo_da_chama(semente, k), _alvo_da_chama(semente, k + 1)
    return de + (para - de) * _suave(u)


def deslocamento_da_mare(t: float, periodo_s: float) -> float:
    return DESLOCAMENTO_DA_MARE * (0.5 - 0.5 * math.cos(2 * math.pi * t / periodo_s))


def _com_o_matiz_andado(cor: RGB, fracao: float) -> RGB:
    h, s, v = colorsys.rgb_to_hsv(cor[0] / 255, cor[1] / 255, cor[2] / 255)
    r, g, b = colorsys.hsv_to_rgb((h + fracao) % 1.0, s, v)
    return (_inteiro(r * 255), _inteiro(g * 255), _inteiro(b * 255))


def _distancia(a: RGB, b: RGB) -> int:
    return sum(abs(x - y) for x, y in zip(a, b, strict=True))


def amplitude_da_mare(cores: Sequence[RGB]) -> float:
    if len(cores) < 2:
        return 1.0
    pares = [(a, b) for i, a in enumerate(cores) for b in cores[i + 1:]]
    chao = min(DISTANCIA_MINIMA, min(_distancia(a, b) for a, b in pares))
    graus = round(DESLOCAMENTO_DA_MARE * 360)
    for grau in range(1, graus + 1):
        andado = grau / 360.0
        if min(
            _distancia(_com_o_matiz_andado(a, andado), _com_o_matiz_andado(b, andado))
            for a, b in pares
        ) < chao:
            return (grau - 1) / graus
    return 1.0


def brilho_do_acende(curso: float) -> float:
    return PISO_DO_ACENDE + (1.0 - PISO_DO_ACENDE) * max(0.0, min(1.0, curso))


class BrilhoDoAcende:
    def __init__(self, curso: float = 0.0) -> None:
        self.brilho = brilho_do_acende(curso)
        self._sentido = 0
        self._virou_em = float("-inf")
        self._visto_em: float | None = None

    def andar(self, curso: float, agora: float) -> float:
        decorrido = 0.0 if self._visto_em is None else max(0.0, agora - self._visto_em)
        self._visto_em = agora
        alvo = brilho_do_acende(curso)
        sentido = (alvo > self.brilho) - (alvo < self.brilho)
        if sentido == 0:
            return self.brilho
        if sentido != self._sentido:
            if self._sentido and agora - self._virou_em < MEIO_VAIVEM_DO_ACENDE_S:
                return self.brilho
            self._sentido, self._virou_em = sentido, agora
        passo = TETO_DO_ACENDE_POR_S * decorrido
        self.brilho = min(alvo, self.brilho + passo) if sentido > 0 else max(
            alvo, self.brilho - passo)
        return self.brilho


def descida_do_reage_s(ritmo: int) -> float:
    return _entre_ritmos(ritmo, 2.0, 0.5)


def tempo_da_inclinacao_s(ritmo: int) -> float:
    return _entre_ritmos(ritmo, 0.6, 0.05)


@dataclass(frozen=True)
class Entrada:
    apertos: Mapping[str, int] | None = None
    gravidade: tuple[float, float, float] | None = None
    dedo: tuple[float, float] | None = None
    som: tuple[float, float] | None = None
    carga: tuple[int | None, str | None] | None = None
    calor: float | None = None


def _misturar(de: RGB, para: RGB, u: float) -> RGB:
    u = max(0.0, min(1.0, u))
    return (_inteiro(de[0] + (para[0] - de[0]) * u), _inteiro(de[1] + (para[1] - de[1]) * u),
            _inteiro(de[2] + (para[2] - de[2]) * u))


def _andar_o_matiz(atual: float, alvo: float, passo: float) -> float:
    falta = (alvo - atual + 0.5) % 1.0 - 0.5
    if abs(falta) <= passo:
        return alvo % 1.0
    return (atual + math.copysign(passo, falta)) % 1.0


def _matiz_na_cor(matiz: float) -> RGB:
    r, g, b = colorsys.hsv_to_rgb(matiz % 1.0, 1.0, 1.0)
    return (_inteiro(r * 255), _inteiro(g * 255), _inteiro(b * 255))


class ReageAoBotao:
    def __init__(self, base: RGB, ritmo: int) -> None:
        self._base = base
        self._descida = descida_do_reage_s(ritmo)
        self._vistos: dict[str, int] | None = None
        self._subidas: deque[float] = deque()
        self._inicio: float | None = None
        self._de: tuple[RGB, float] = (base, PISO_DO_REAGE)
        self._para: RGB = base

    def _estado(self, agora: float) -> tuple[RGB, float]:
        if self._inicio is None:
            return self._base, PISO_DO_REAGE
        dt = agora - self._inicio
        cor_de, brilho_de = self._de
        if dt < SUBIDA_DO_REAGE_S:
            u = _suave(dt / SUBIDA_DO_REAGE_S)
            return _misturar(cor_de, self._para, u), brilho_de + (1.0 - brilho_de) * u
        u = (dt - SUBIDA_DO_REAGE_S) / self._descida
        if u >= 1.0:
            return self._base, PISO_DO_REAGE
        solta = _suave(u)
        return _misturar(self._para, self._base, solta), PISO_DO_REAGE + (
            1.0 - PISO_DO_REAGE) * (1.0 - solta)

    def _apertar(self, nomes: list[str], agora: float) -> bool:
        while self._subidas and agora - self._subidas[0] >= 1.0:
            self._subidas.popleft()
        if len(self._subidas) >= SUBIDAS_DO_REAGE_POR_S:
            return False
        simbolo = next((n for n in nomes if n in CORES_DOS_SIMBOLOS), None)
        self._de = self._estado(agora)
        self._para = CORES_DOS_SIMBOLOS[simbolo] if simbolo else self._base
        self._inicio = agora
        self._subidas.append(agora)
        return True

    def andar(self, entrada: Entrada, agora: float) -> RGB:
        contagens = entrada.apertos
        if contagens is not None:
            if self._vistos is not None:
                novos = sorted(n for n, c in contagens.items() if c > self._vistos.get(n, 0))
                if novos:
                    self._apertar(novos, agora)
            self._vistos = dict(contagens)
        cor, brilho = self._estado(agora)
        return _escalar(cor, brilho)


BOTOES_DA_ESQUERDA = frozenset(
    {"dpad_up", "dpad_down", "dpad_left", "dpad_right", "l1", "l2_btn", "l3", "create"})
BOTOES_DA_DIREITA = frozenset(
    {"triangle", "circle", "cross", "square", "r1", "r2_btn", "r3", "options"})


def passo_da_ondulacao_s(ritmo: int) -> float:
    return _entre_ritmos(ritmo, 0.15, 0.06)


def origem_do_anel(nome: str) -> int:
    if nome in BOTOES_DA_ESQUERDA:
        return 0
    if nome in BOTOES_DA_DIREITA:
        return LEDS_DA_ONDA - 1
    return LED_DO_MEIO_DA_ONDA


class Ondulacao(ReageAoBotao):
    def __init__(self, base: RGB, ritmo: int) -> None:
        super().__init__(base, ritmo)
        self._passo = passo_da_ondulacao_s(ritmo)
        self._anel: tuple[int, float] | None = None

    def _apertar(self, nomes: list[str], agora: float) -> bool:
        if not super()._apertar(nomes, agora):
            return False
        nome = next((n for n in nomes if n in CORES_DOS_SIMBOLOS), nomes[0])
        self._anel = (origem_do_anel(nome), agora)
        return True

    def _luzinhas(self, agora: float) -> tuple[bool, bool, bool, bool, bool] | None:
        if self._anel is None:
            return None
        origem, inicio = self._anel
        passos = int(max(0.0, agora - inicio) / self._passo)
        if passos > max(origem, LEDS_DA_ONDA - 1 - origem):
            self._anel = None
            return None
        a, b, c, d, e = (abs(led - origem) <= passos for led in range(LEDS_DA_ONDA))
        return (a, b, c, d, e)

    def quadro(self, entrada: Entrada, agora: float) -> Quadro:
        cor = self.andar(entrada, agora)
        return Quadro(cor, self._luzinhas(agora))


class Inclinacao:
    def __init__(self, ritmo: int) -> None:
        self._tau = tempo_da_inclinacao_s(ritmo)
        self._vetor: tuple[float, float] | None = None
        self._matiz: float | None = None
        self._visto_em: float | None = None

    def andar(self, entrada: Entrada, agora: float) -> RGB:
        decorrido = 0.0 if self._visto_em is None else max(0.0, agora - self._visto_em)
        self._visto_em = agora
        g = entrada.gravidade
        if g is not None and math.sqrt(sum(c * c for c in g)) >= GRAVIDADE_MINIMA_G:
            if self._vetor is None:
                self._vetor = (g[0], g[2])
            else:
                fator = 1.0 - math.exp(-decorrido / self._tau)
                self._vetor = (
                    self._vetor[0] + fator * (g[0] - self._vetor[0]),
                    self._vetor[1] + fator * (g[2] - self._vetor[1]),
                )
            if math.hypot(*self._vetor) >= INCLINACAO_MINIMA_G:
                alvo = (math.atan2(self._vetor[0], self._vetor[1]) / (2.0 * math.pi)) % 1.0
                self._matiz = alvo if self._matiz is None else _andar_o_matiz(
                    self._matiz, alvo, VOLTAS_DO_MATIZ_POR_S * decorrido)
        if self._matiz is None:
            return (255, 255, 255)
        return _matiz_na_cor(self._matiz)


class DedoNoTouchpad:
    def __init__(self) -> None:
        self._matiz: float | None = None
        self._curso = 1.0
        self._brilho = BrilhoDoAcende(1.0)
        self._visto_em: float | None = None

    def andar(self, entrada: Entrada, agora: float) -> RGB:
        decorrido = 0.0 if self._visto_em is None else max(0.0, agora - self._visto_em)
        self._visto_em = agora
        dedo = entrada.dedo
        if dedo is not None:
            alvo = max(0.0, min(1.0, dedo[0])) * VOLTA_DO_TOQUE
            self._matiz = alvo if self._matiz is None else _andar_o_matiz(
                self._matiz, alvo, VOLTAS_DO_MATIZ_POR_S * decorrido)
            self._curso = 1.0 - max(0.0, min(1.0, dedo[1]))
        brilho = self._brilho.andar(self._curso, agora)
        if self._matiz is None:
            return _escalar((255, 255, 255), brilho)
        return _escalar(_matiz_na_cor(self._matiz), brilho)


SUBIDA_DO_SOM_S = 0.03
TEMPO_DOS_AGUDOS_S = 0.3
BRANCO_DOS_AGUDOS = 0.8


def descida_do_som_s(ritmo: int) -> float:
    return _entre_ritmos(ritmo, 1.0, 0.2)


class AoSom:
    def __init__(self, base: RGB, ritmo: int) -> None:
        self._base = base
        self._cauda = descida_do_som_s(ritmo)
        self._nivel = 0.0
        self._agudos = 0.0
        self._brilho = BrilhoDoAcende(0.0)
        self._visto_em: float | None = None

    def andar(self, entrada: Entrada, agora: float) -> RGB:
        decorrido = 0.0 if self._visto_em is None else max(0.0, agora - self._visto_em)
        self._visto_em = agora
        lido = entrada.som
        nivel, agudos = (0.0, self._agudos) if lido is None else (
            max(0.0, min(1.0, lido[0])), max(0.0, min(1.0, lido[1])))
        tempo = SUBIDA_DO_SOM_S if nivel > self._nivel else self._cauda
        self._nivel += (nivel - self._nivel) * (1.0 - math.exp(-decorrido / tempo))
        if lido is not None:
            self._agudos += (agudos - self._agudos) * (
                1.0 - math.exp(-decorrido / TEMPO_DOS_AGUDOS_S))
        cor = _misturar(self._base, (255, 255, 255), self._agudos * BRANCO_DOS_AGUDOS)
        return _escalar(cor, self._brilho.andar(self._nivel, agora))


VIZINHANCA_DA_AURORA = 40.0 / 360.0
TETO_DE_CORES_DA_AURORA = 3


def periodo_da_aurora_s(ritmo: int) -> float:
    return _entre_ritmos(ritmo, 60.0, 20.0)


def _nunca_preta(cor: RGB) -> RGB:
    return cor if max(cor) > 0 else _escalar((255, 255, 255), PISO_DO_ACENDE)


def cores_da_aurora(cores: Sequence[RGB]) -> tuple[RGB, ...]:
    if len(cores) >= 2:
        return tuple(cores[:TETO_DE_CORES_DA_AURORA])
    base = cores[0] if cores else (255, 255, 255)
    return (base, _com_o_matiz_andado(base, VIZINHANCA_DA_AURORA),
            _com_o_matiz_andado(base, -VIZINHANCA_DA_AURORA))


DEFASAGEM_DA_AURORA = 1.0 / 8.0


def cor_da_aurora(efeito: EfeitoDaLuz, t: float, lugar: int = 0) -> RGB:
    cores = cores_da_aurora(efeito.cores)
    fase = t / periodo_da_aurora_s(efeito.ritmo) - lugar * DEFASAGEM_DA_AURORA
    posicao = fase % 1.0 * len(cores)
    indice = int(posicao)
    cor = _misturar(cores[indice % len(cores)], cores[(indice + 1) % len(cores)],
                    _suave(posicao - indice))
    return _nunca_preta(cor)


CARGA_DO_VERMELHO_PCT = 10
CARGA_DO_AMARELO_PCT = 50
MATIZ_DO_AMARELO = 60.0 / 360.0
MATIZ_DO_VERDE = 120.0 / 360.0


def matiz_da_carga(pct: float) -> float:
    if pct <= CARGA_DO_VERMELHO_PCT:
        return 0.0
    if pct <= CARGA_DO_AMARELO_PCT:
        return MATIZ_DO_AMARELO * (pct - CARGA_DO_VERMELHO_PCT) / (
            CARGA_DO_AMARELO_PCT - CARGA_DO_VERMELHO_PCT)
    return MATIZ_DO_AMARELO + (MATIZ_DO_VERDE - MATIZ_DO_AMARELO) * (
        min(100.0, pct) - CARGA_DO_AMARELO_PCT) / (100.0 - CARGA_DO_AMARELO_PCT)


def cor_da_carga(pct: float) -> RGB:
    return _matiz_na_cor(matiz_da_carga(pct))


COR_SEM_LEITURA: RGB = _escalar((255, 255, 255), PISO_DO_ACENDE)


class CorDaBateria:
    def __init__(self, ritmo: int = RITMO_DA_BATERIA) -> None:
        self._periodo = periodo_do_respirar_s(ritmo)
        self._pct: int | None = None
        self._estado: str | None = None

    @property
    def sem_leitura(self) -> bool:
        return self._pct is None

    def andar(self, entrada: Entrada, agora: float) -> RGB:
        carga = entrada.carga
        if carga is not None and isinstance(carga[0], int) and 0 < carga[0] <= 100:
            self._pct, self._estado = carga
        if self._pct is None:
            return COR_SEM_LEITURA
        cor = cor_da_carga(self._pct)
        if self._estado != "carregando":
            return cor
        fase = 0.5 - 0.5 * math.cos(2.0 * math.pi * agora / self._periodo)
        return _escalar(cor, PISO_DO_ACENDE + (1.0 - PISO_DO_ACENDE) * fase)


TEMPO_DO_CALOR_S = 2.0
MATIZ_DO_FRIO = 240.0 / 360.0


def cor_do_calor(calor: float) -> RGB:
    return _matiz_na_cor((1.0 - max(0.0, min(1.0, calor))) * MATIZ_DO_FRIO)


class CorDaTemperatura:
    def __init__(self) -> None:
        self._calor: float | None = None
        self._visto_em: float | None = None

    @property
    def sem_leitura(self) -> bool:
        return self._calor is None

    def andar(self, entrada: Entrada, agora: float) -> RGB:
        decorrido = 0.0 if self._visto_em is None else max(0.0, agora - self._visto_em)
        self._visto_em = agora
        lido = entrada.calor
        if lido is not None:
            lido = max(0.0, min(1.0, lido))
            if self._calor is None:
                self._calor = lido
            else:
                self._calor += (lido - self._calor) * (
                    1.0 - math.exp(-decorrido / TEMPO_DO_CALOR_S))
        return COR_SEM_LEITURA if self._calor is None else cor_do_calor(self._calor)


@dataclass(frozen=True)
class Quadro:
    cor: RGB
    luzinhas: tuple[bool, bool, bool, bool, bool] | None = None


CINTILADA_S = (0.36, 0.8)
NUMERO_S = (0.5, 1.4)
ESTRELAS_POR_CINTILADA = (1, 3)
NIVEL_DA_BARRA_DAS_ESTRELAS = 0.3
SOBE_A_BARRA_POR_ESTRELA = 0.1
TEMPO_DA_BARRA_DAS_ESTRELAS_S = 0.4
DEGRAUS_DA_BARRA_DAS_ESTRELAS = 16


def esticar_das_estrelas(ritmo: int) -> float:
    return _entre_ritmos(ritmo, 2.5, 1.0)


class Estrelas:
    def __init__(self, base: RGB, ritmo: int, semente: int = 0) -> None:
        self._base = base
        self._rng = random.Random(semente)
        self._estica = esticar_das_estrelas(ritmo)
        self._acesas: tuple[bool, bool, bool, bool, bool] | None = None
        self._ate: float | None = None
        self._nivel = NIVEL_DA_BARRA_DAS_ESTRELAS
        self._visto_em: float | None = None

    def _proxima_fase(self, agora: float) -> None:
        if self._acesas is None:
            a = set(self._rng.sample(range(5), self._rng.randint(*ESTRELAS_POR_CINTILADA)))
            self._acesas = (0 in a, 1 in a, 2 in a, 3 in a, 4 in a)
            tempo = self._rng.uniform(*CINTILADA_S)
        else:
            self._acesas = None
            tempo = self._rng.uniform(*NUMERO_S)
        self._ate = agora + tempo * self._estica

    def quadro(self, entrada: Entrada, agora: float) -> Quadro:
        decorrido = 0.0 if self._visto_em is None else max(0.0, agora - self._visto_em)
        self._visto_em = agora
        if self._ate is None or agora >= self._ate:
            self._proxima_fase(agora)
        acesas = 0 if self._acesas is None else sum(self._acesas)
        alvo = NIVEL_DA_BARRA_DAS_ESTRELAS + SOBE_A_BARRA_POR_ESTRELA * acesas
        self._nivel += (alvo - self._nivel) * (
            1.0 - math.exp(-decorrido / TEMPO_DA_BARRA_DAS_ESTRELAS_S))
        em_degraus = (
            round(self._nivel * DEGRAUS_DA_BARRA_DAS_ESTRELAS) / DEGRAUS_DA_BARRA_DAS_ESTRELAS)
        return Quadro(_escalar(self._base, max(NIVEL_DA_BARRA_DAS_ESTRELAS, em_degraus)),
                      self._acesas)

    def andar(self, entrada: Entrada, agora: float) -> RGB:
        return self.quadro(entrada, agora).cor


EstadoDaMao = (ReageAoBotao | Ondulacao | Inclinacao | DedoNoTouchpad | AoSom | CorDaBateria
               | CorDaTemperatura | Estrelas)


def estado_da_mao(efeito: EfeitoDaLuz, semente: int = 0) -> EstadoDaMao | None:
    if efeito.base == "reage-ao-botao":
        return ReageAoBotao((efeito.cores or ((255, 255, 255),))[0], efeito.ritmo)
    if efeito.base == "ondulacao":
        return Ondulacao((efeito.cores or ((255, 255, 255),))[0], efeito.ritmo)
    if efeito.base == "inclinacao":
        return Inclinacao(efeito.ritmo)
    if efeito.base == "dedo-no-touchpad":
        return DedoNoTouchpad()
    if efeito.base == "ao-som":
        return AoSom((efeito.cores or ((255, 255, 255),))[0], efeito.ritmo)
    if efeito.base == "estrelas":
        return Estrelas((efeito.cores or ((255, 255, 255),))[0], efeito.ritmo, semente)
    if efeito.base == "cor-da-bateria":
        return CorDaBateria()
    if efeito.base == "cor-da-temperatura":
        return CorDaTemperatura()
    return None


def bateria_acabando(pct: object, estado: object) -> bool:
    return (isinstance(pct, int) and pct > 0 and e_baixa(pct)
            and estado not in ESTADOS_DE_CARGA_EM_DIA)


def matiz_do_arco_iris(t: float, ritmo: int, posicao: int = 0) -> float:
    return (t / periodo_do_arco_iris_s(ritmo) + DEFASAGEM_DO_ARCO_IRIS * posicao) % 1.0


PASSO_DO_RESPIRA_EM_CORES = 0.618
DEFASAGEM_DO_RESPIRA_EM_CORES = 0.25


def matiz_do_respira_em_cores(t: float, ritmo: int, posicao: int = 0) -> float:
    respiracao = math.floor(t / periodo_do_respirar_s(ritmo))
    return (PASSO_DO_RESPIRA_EM_CORES * respiracao + DEFASAGEM_DO_RESPIRA_EM_CORES * posicao) % 1.0


def cor_no_instante(
    efeito: EfeitoDaLuz,
    t: float,
    posicao: int = 0,
    semente: int = 0,
    amplitude: float = 1.0,
) -> RGB:
    if efeito.base == "arco-iris":
        r, g, b = colorsys.hsv_to_rgb(matiz_do_arco_iris(t, efeito.ritmo, posicao), 1.0, 1.0)
        return (_inteiro(r * 255), _inteiro(g * 255), _inteiro(b * 255))
    if efeito.base == "aurora":
        return cor_da_aurora(efeito, t, posicao)
    if efeito.base == "respira-em-cores":
        cor = _matiz_na_cor(matiz_do_respira_em_cores(t, efeito.ritmo, posicao))
        return _escalar(cor, brilho_do_respirar(t, periodo_do_respirar_s(efeito.ritmo)))
    cores = efeito.cores or ((255, 255, 255),)
    if efeito.base in BASES_DE_DADO_VIVO:
        return cores[0]
    if efeito.base == "fixa":
        return cores[0]
    if efeito.base == "chama":
        brilho = brilho_da_chama(t, troca_da_chama_s(efeito.ritmo), semente)
        return _escalar(cores[0], brilho)
    if efeito.base == "mare":
        return _com_o_matiz_andado(
            cores[0], amplitude * deslocamento_da_mare(t, periodo_da_mare_s(efeito.ritmo))
        )
    if efeito.base == "batimento":
        periodo = periodo_da_batida_s(efeito.ritmo)
        cor = cores[int(t / periodo) % len(cores)]
        return _escalar(cor, brilho_da_batida(t, periodo))
    if efeito.base == "onda":
        periodo = periodo_da_onda_s(efeito.ritmo)
        cor = cores[int(t / periodo) % len(cores)]
        return _escalar(cor, brilho_da_onda(t, periodo))
    if efeito.base == "vaivem":
        periodo = periodo_do_vaivem_s(efeito.ritmo)
        cor = cores[int(t / periodo) % len(cores)]
        return _escalar(cor, brilho_do_vaivem(t, periodo))
    if efeito.base == "enche":
        passo = passo_do_enche_s(efeito.ritmo)
        cor = cores[int(t / (passo * PASSOS_DO_ENCHE)) % len(cores)]
        return _escalar(cor, brilho_do_enche(t, passo))
    if efeito.base == "relampago":
        periodo = periodo_do_relampago_s(efeito.ritmo)
        cor = cores[int(t / periodo) % len(cores)]
        return _escalar(cor, brilho_do_relampago(t, periodo))
    if efeito.base == "piscar":
        hz = frequencia_do_piscar_hz(efeito.ritmo)
        periodo = 1.0 / hz
        borda = min(BORDA_DO_PISCAR_S, periodo / 2)
        meio_do_baixo = 0.75 * periodo - borda / 2
        cor = cores[max(0, math.floor((t + periodo - meio_do_baixo) / periodo)) % len(cores)]
        return _escalar(cor, brilho_do_piscar(t, hz))
    periodo = periodo_do_respirar_s(efeito.ritmo)
    cor = cores[int(t / periodo) % len(cores)]
    return _escalar(cor, brilho_do_respirar(t, periodo))


__all__ = [
    "BASES_COM_LUZINHAS",
    "BASES_DE_DADO_VIVO",
    "BASES_DO_RELOGIO_COMUM",
    "BORDA_DO_PISCAR_S",
    "BOTOES_DA_DIREITA",
    "BOTOES_DA_ESQUERDA",
    "CORES_DOS_SIMBOLOS",
    "COR_SEM_LEITURA",
    "DEFASAGEM_DA_AURORA",
    "DEFASAGEM_DO_ARCO_IRIS",
    "DEFASAGEM_DO_RESPIRA_EM_CORES",
    "ESTADOS_DE_CARGA_EM_DIA",
    "LEDS_DA_ONDA",
    "LED_DO_MEIO_DA_ONDA",
    "LIMIAR_DA_LUZINHA_DA_ONDA",
    "MEIO_VAIVEM_DO_ACENDE_S",
    "PASSOS_DO_ENCHE",
    "PASSO_DO_RESPIRA_EM_CORES",
    "PISO_DA_BATIDA",
    "PISO_DA_ONDA",
    "PISO_DO_ACENDE",
    "PISO_DO_PISCAR",
    "PISO_DO_RELAMPAGO",
    "PISO_DO_RESPIRAR",
    "RITMO_DA_BATERIA",
    "TETO_DO_ACENDE_POR_S",
    "TETO_DO_PISCAR_HZ",
    "VAIVENS_DO_ACENDE_POR_S",
    "AoSom",
    "BrilhoDoAcende",
    "CorDaBateria",
    "CorDaTemperatura",
    "DedoNoTouchpad",
    "Entrada",
    "EstadoDaMao",
    "Estrelas",
    "Inclinacao",
    "Ondulacao",
    "Quadro",
    "ReageAoBotao",
    "amplitude_da_mare",
    "bateria_acabando",
    "brilho_da_batida",
    "brilho_da_chama",
    "brilho_da_onda",
    "brilho_do_acende",
    "brilho_do_enche",
    "brilho_do_piscar",
    "brilho_do_relampago",
    "brilho_do_respirar",
    "brilho_do_vaivem",
    "brilhos_da_onda",
    "brilhos_do_vaivem",
    "cor_da_aurora",
    "cor_da_carga",
    "cor_do_calor",
    "cor_no_instante",
    "cores_da_aurora",
    "crista_do_vaivem",
    "descida_do_reage_s",
    "descida_do_som_s",
    "deslocamento_da_mare",
    "estado_da_mao",
    "frequencia_do_piscar_hz",
    "luzinhas_da_onda",
    "luzinhas_do_enche",
    "luzinhas_no_instante",
    "matiz_da_carga",
    "matiz_do_arco_iris",
    "matiz_do_respira_em_cores",
    "origem_do_anel",
    "passo_da_ondulacao_s",
    "passo_do_enche_s",
    "periodo_da_aurora_s",
    "periodo_da_batida_s",
    "periodo_da_mare_s",
    "periodo_da_onda_s",
    "periodo_do_arco_iris_s",
    "periodo_do_relampago_s",
    "periodo_do_respirar_s",
    "periodo_do_vaivem_s",
    "tempo_da_inclinacao_s",
    "troca_da_chama_s",
]
