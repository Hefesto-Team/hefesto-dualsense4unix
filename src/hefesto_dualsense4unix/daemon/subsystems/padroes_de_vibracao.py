"""Os padrões de vibração da aba Vibração: Tranco, Batida, Onda, Coice, Pancada do lado, Ressoar
e Ricochete.

Um padrão é uma sequência de passos `(ms, esquerdo, direito)`, de 0 a 255 em cada motor. Quem
toca é a fila do controle: manda o par de cada passo, espera o tempo dele e, no fim, devolve a mão
ao jogo. Este módulo só sabe a forma; o envio e a espera chegam por parâmetro, e é por isso que a
régua o toca sem aparelho e sem relógio.
"""
from __future__ import annotations

from collections.abc import Callable, Collection
from typing import NamedTuple

from hefesto_dualsense4unix.profiles import sem_efeito as _sem_efeito
from hefesto_dualsense4unix.profiles.padroes_dos_motores import CHAVES as _CHAVES_DO_CATALOGO
from hefesto_dualsense4unix.profiles.padroes_dos_motores import DO_ESTILO as DO_ESTILO
from hefesto_dualsense4unix.profiles.padroes_dos_motores import ESCOLHAS as ESCOLHAS

Passo = tuple[int, int, int]

ESQUERDO = "esquerdo"
DIREITO = "direito"
AMBOS = "ambos"
MOTORES: tuple[str, ...] = (ESQUERDO, DIREITO, AMBOS)

ROTA_AUDIO = "audio"
ROTA_MOTOR = "motor"
ROTA_CALADA = "calada"

PADROES: dict[str, tuple[Passo, ...]] = {
    "batida": ((110, 255, 255), (90, 0, 0), (110, 190, 190), (520, 0, 0)),
    "onda": ((90, 60, 60), (90, 120, 120), (90, 190, 190), (90, 255, 255),
             (90, 190, 190), (90, 120, 120), (90, 60, 60), (60, 0, 0)),
    "tranco": ((150, 255, 255), (70, 0, 0), (90, 150, 150), (60, 0, 0)),
    "coice": ((60, 200, 120), (60, 0, 0)),
    "pancada_do_lado": ((90, 255, 255), (60, 0, 0)),
    "ressoar": ((90, 255, 255), (60, 200, 0), (60, 150, 0), (60, 100, 0), (60, 60, 0),
                (60, 30, 0), (60, 0, 0)),
    "ricochete": ((90, 255, 0), (120, 0, 0), (80, 0, 180), (90, 0, 0), (70, 120, 0),
                  (60, 0, 0)),
}

ROTULOS: dict[str, str] = {
    "batida": "Batida", "onda": "Onda", "tranco": "Tranco", "coice": "Coice",
    "pancada_do_lado": "Pancada do lado", "ressoar": "Ressoar", "ricochete": "Ricochete",
}

SEM_EFEITO = _sem_efeito.VALOR
DICAS: dict[str, str] = {
    DO_ESTILO: "O que o estilo pede",
    SEM_EFEITO: "Os motores não tocam efeito",
    "tranco": "Um golpe seco e um respiro",
    "batida": "Duas pancadas, como um coração",
    "onda": "Sobe e desce devagar",
    "coice": "O recuo da arma, ao soltar",
    "pancada_do_lado": "Um golpe do lado do som",
    "ressoar": "Um golpe e o grave que ressoa",
    "ricochete": "O golpe quica e perde força",
}
_CATALOGO = set(_CHAVES_DO_CATALOGO)
if set(PADROES) != _CATALOGO or set(ROTULOS) != _CATALOGO or set(DICAS) != set(ESCOLHAS):
    raise RuntimeError("os padrões dos motores não batem com profiles/padroes_dos_motores")

FORMAS_DE_CRIAR: tuple[str, ...] = ("batida", "onda", "tranco", "coice", "pancada_do_lado")
NA_SOLTURA = frozenset({"coice"})


class NaSoltura(NamedTuple):
    """Onde um padrão do estilo toca ao soltar o gatilho, e depois de quanto tempo de aperto."""

    segurado_s: float
    lado: str | None


NA_SOLTURA_DO_ESTILO: dict[tuple[str, str], NaSoltura] = {
    ("furtivo", "onda"): NaSoltura(2.0, "esquerdo"),
}


def na_soltura_do_estilo(padrao: str, estilo: object) -> NaSoltura | None:
    """A regra de soltura que o estilo dá a este padrão; ``None`` quando ele toca no aperto."""
    return NA_SOLTURA_DO_ESTILO.get((estilo, padrao)) if isinstance(estilo, str) else None


DO_LADO_DO_SOM = frozenset({"pancada_do_lado"})

TETO_MS = 2000


def escolha_valida(valor: object) -> str | None:
    """A escolha do perfil como chave conhecida; ``None`` quando não há escolha ou não se lê."""
    return valor if isinstance(valor, str) and valor in ESCOLHAS else None


POR_ESTILO: dict[str, str] = {
    "fps": "coice",
    "acao": "tranco",  # (noqa-acento)
    "luta": "pancada_do_lado",
    "souls": "tranco",
    "furtivo": "onda",
    "aventura": "onda",
    "terror": "batida",
    "esportes": "tranco",
}


def _padrao_do_estilo(estilo: object) -> str | None:
    if not isinstance(estilo, str):
        return None
    from hefesto_dualsense4unix.profiles.estilos_de_jogo import chave_do_catalogo

    return POR_ESTILO.get(str(chave_do_catalogo(estilo)))


def padrao_que_vale(
    escolha: object, estilo: object, *, sem_gatilho_adaptativo: bool = False
) -> str | None:
    """O padrão dos motores, ou ``None``: o escolhido; «Do estilo» só sem gatilho adaptativo (Pro,
    8BitDo), e no resto vai ao gatilho (:func:`padrao_no_gatilho`). A força é do chamador."""
    from hefesto_dualsense4unix.profiles.formas_de_haptica import escolha_que_vale

    escolhido = escolha_que_vale(escolha, estilo, ESCOLHAS)
    if escolhido == SEM_EFEITO:
        return None
    if escolhido != DO_ESTILO:
        return escolhido
    return _padrao_do_estilo(estilo) if sem_gatilho_adaptativo else None


def padrao_no_gatilho(escolha: object, estilo: object) -> str | None:
    """O padrão que o «Do estilo» leva ao gatilho (o do gesto e o do som), ou ``None``."""
    from hefesto_dualsense4unix.profiles.formas_de_haptica import escolha_que_vale

    if escolha_que_vale(escolha, estilo, ESCOLHAS) != DO_ESTILO:
        return None
    return _padrao_do_estilo(estilo)


def lados_do_padrao(
    padrao: str | None, estilo: object, lados_do_ritmo: Collection[str] = ()
) -> tuple[str, ...]:
    """Os gatilhos do padrão do «Do estilo»: L2 e R2, ou o da soltura, menos os do ritmo."""
    if padrao is None:
        return ()
    regra = na_soltura_do_estilo(padrao, estilo)
    base = (regra.lado,) if regra is not None and regra.lado else (ESQUERDO, DIREITO)
    return tuple(lado for lado in base if lado not in lados_do_ritmo)


def toca_na_soltura(padrao: str, estilo: object) -> bool:
    """O padrão toca ao soltar o gatilho (o Coice, a Onda do Furtivo), e não no aperto."""
    return padrao in NA_SOLTURA or na_soltura_do_estilo(padrao, estilo) is not None


def duracao_ms(padrao: str) -> int:
    """Quanto o padrão dura, em ms (a soma dos passos)."""
    return sum(ms for ms, _esq, _dir in PADROES[padrao])


def _no_motor(esquerdo: int, direito: int, motores: str) -> tuple[int, int]:
    if motores == AMBOS:
        return esquerdo, direito
    forma = max(esquerdo, direito)
    return (forma, 0) if motores == ESQUERDO else (0, forma)


def sequencia(padrao: str, motores: str = AMBOS) -> tuple[Passo, ...]:
    """Os passos do padrão no motor pedido: um lado só leva a forma inteira, e o outro fica em zero.

    Recusa o que não conhece.
    """
    if padrao not in PADROES:
        raise ValueError(f"padrão de vibração desconhecido: {padrao!r}. "
                         f"Os que existem: {', '.join(PADROES)}")
    if motores not in MOTORES:
        raise ValueError(f"motor desconhecido: {motores!r}. Os que existem: {', '.join(MOTORES)}")
    return tuple((ms, *_no_motor(esq, dir_, motores)) for ms, esq, dir_ in PADROES[padrao])


def tocar(
    padrao: str,
    motores: str,
    enviar: Callable[[int, int], None],
    esperar: Callable[[float], None],
    *,
    pontos_esquerdo: int = 100,
    pontos_direito: int = 100,
) -> None:
    """Percorre o padrão: `enviar(esquerdo, direito)` e `esperar(segundos)` a cada passo.

    `pontos_*` é a barra de cada motor (0 a 100): o padrão sai reduzido pela barra, como o
    «Testar». O silêncio final é de quem chama (devolver a mão ao jogo).
    """
    for ms, esq, dir_ in sequencia(padrao, motores):
        enviar(_reduzido(esq, pontos_esquerdo), _reduzido(dir_, pontos_direito))
        esperar(ms / 1000.0)


def _reduzido(valor: int, pontos: int) -> int:
    return max(0, min(255, round(valor * int(pontos) / 100.0)))
