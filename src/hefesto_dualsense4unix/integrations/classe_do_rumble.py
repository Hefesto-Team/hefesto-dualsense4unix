from __future__ import annotations

from collections import deque
from dataclasses import dataclass

GOLPE = "golpe"
MEDIO = "medio"
CONTINUO_GRAVE = "continuo_grave"
CONTINUO_FINO = "continuo_fino"
PERIODICO = "periodico"

CLASSES: tuple[str, ...] = (GOLPE, MEDIO, CONTINUO_GRAVE, CONTINUO_FINO, PERIODICO)

GOLPE_ATE_S = 0.150
CONTINUO_DESDE_S = 0.400
NIVEL_MINIMO = 8
TRECHOS_GUARDADOS = 32

SENO = "seno"
QUADRADA = "quadrada"
TRIANGULO = "triangulo"
DENTE_QUE_SOBE = "dente_que_sobe"
DENTE_QUE_DESCE = "dente_que_desce"
ONDAS: tuple[str, ...] = (SENO, QUADRADA, TRIANGULO, DENTE_QUE_SOBE, DENTE_QUE_DESCE)


@dataclass(frozen=True)
class FormaDoPeriodico:
    onda: str
    periodo_ms: int = 0
    ataque_ms: int = 0
    nivel_do_ataque: int = 0
    queda_ms: int = 0
    nivel_da_queda: int = 0


def onda_do_codigo(codigo: int, ecodes: object) -> str:
    nomes = (
        ("FF_SQUARE", QUADRADA),
        ("FF_TRIANGLE", TRIANGULO),
        ("FF_SINE", SENO),
        ("FF_SAW_UP", DENTE_QUE_SOBE),
        ("FF_SAW_DOWN", DENTE_QUE_DESCE),
    )
    for nome, onda in nomes:
        if getattr(ecodes, nome, None) == codigo:
            return onda
    return SENO


def calado(fraco: int, forte: int) -> bool:
    return max(int(fraco), int(forte)) < NIVEL_MINIMO


def _dominio(fraco: int, forte: int) -> str:
    return CONTINUO_GRAVE if int(forte) >= int(fraco) else CONTINUO_FINO


def classe_do_trecho(
    duracao_s: float, fraco: int, forte: int, onda: str | None = None
) -> str:
    if onda is not None:
        return PERIODICO
    if duracao_s <= GOLPE_ATE_S:
        return GOLPE
    if duracao_s <= CONTINUO_DESDE_S:
        return MEDIO
    return _dominio(fraco, forte)


def classe_viva(
    desde_s: float, fraco: int, forte: int, onda: str | None = None
) -> str | None:
    if calado(fraco, forte):
        return None
    if onda is not None:
        return PERIODICO
    if desde_s <= GOLPE_ATE_S:
        return GOLPE
    if desde_s <= CONTINUO_DESDE_S:
        return MEDIO
    return _dominio(fraco, forte)


class LinhaDoTempo:
    def __init__(self) -> None:
        self._inicio: float | None = None
        self._pico = (0, 0)
        self._onda: str | None = None
        self.contagem: dict[str, int] = dict.fromkeys(CLASSES, 0)
        self.ultimos: deque[tuple[str, int, int, int]] = deque(maxlen=TRECHOS_GUARDADOS)

    @property
    def inicio(self) -> float | None:
        return self._inicio

    def anotar(
        self, t: float, fraco: int, forte: int, onda: str | None = None
    ) -> str | None:
        if calado(fraco, forte):
            if self._inicio is None:
                return None
            classe = classe_do_trecho(t - self._inicio, *self._pico, onda=self._onda)
            self.contagem[classe] += 1
            self.ultimos.append((classe, round((t - self._inicio) * 1000), *self._pico))
            self._inicio, self._pico, self._onda = None, (0, 0), None
            return classe
        if self._inicio is None:
            self._inicio = t
        self._pico = (max(self._pico[0], int(fraco)), max(self._pico[1], int(forte)))
        if onda is not None:
            self._onda = onda
        return None

    def classe(self, t: float, fraco: int, forte: int, onda: str | None = None) -> str | None:
        if self._inicio is None:
            return None
        return classe_viva(t - self._inicio, fraco, forte, onda)


__all__ = [
    "CLASSES",
    "CONTINUO_DESDE_S",
    "CONTINUO_FINO",
    "CONTINUO_GRAVE",
    "DENTE_QUE_DESCE",
    "DENTE_QUE_SOBE",
    "GOLPE",
    "GOLPE_ATE_S",
    "MEDIO",
    "NIVEL_MINIMO",
    "ONDAS",
    "PERIODICO",
    "QUADRADA",
    "SENO",
    "TRECHOS_GUARDADOS",
    "TRIANGULO",
    "FormaDoPeriodico",
    "LinhaDoTempo",
    "calado",
    "classe_do_trecho",
    "classe_viva",
    "onda_do_codigo",
]
