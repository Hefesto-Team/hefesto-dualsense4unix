"""A troca do analógico por gesto (acorde e toque), pura: uma :class:`Troca` por controle."""
from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from typing import Final

JANELA_DO_ACORDE_S: Final = 0.08

SOLTA: Final = "solta"
ESPERANDO: Final = "esperando"
VALENDO: Final = "valendo"
NO_ACORDE: Final = "no_acorde"

_NADA: Final[frozenset[str]] = frozenset()


@dataclass(frozen=True)
class Gesto:
    """As peças do acorde, os toques que alternam, a janela e se o acorde consome as peças."""

    acorde: tuple[str, ...] = ()
    toques: frozenset[str] = _NADA
    janela_s: float = JANELA_DO_ACORDE_S
    consome: bool = True

    @property
    def vazio(self) -> bool:
        return not self.acorde and not self.toques


@dataclass(frozen=True)
class Passo:
    """O tique: o analógico trocado, as peças que não agem e as que disparam uma vez."""

    trocado: bool = False
    consumidas: frozenset[str] = _NADA
    pulsos: frozenset[str] = _NADA


SEM_TROCA: Final = Passo()


class Troca:
    """A peça do acorde que consome está solta, esperando a outra (o toque curto vira pulso),
    valendo (age, sem formar acorde) ou no acorde (calada até soltar)."""

    def __init__(self) -> None:
        self._pecas: dict[str, str] = {}
        self._desde: dict[str, float] = {}
        self._alternado = False
        self._tocados: frozenset[str] = _NADA

    @property
    def alternado(self) -> bool:
        return self._alternado

    def soltar(self) -> None:
        self._pecas.clear()
        self._desde.clear()
        self._alternado = False
        self._tocados = _NADA

    def passo(self, gesto: Gesto, apertadas: Collection[str], agora: float) -> Passo:
        """Um tique, com as peças apertadas agora (o gatilho já decidido pelo dono dele)."""
        if gesto.vazio:
            return SEM_TROCA
        tocados = gesto.toques & frozenset(apertadas)
        if tocados - self._tocados:
            self._alternado = not self._alternado
        self._tocados = tocados
        if not gesto.acorde:
            return Passo(self._alternado, tocados)
        if not gesto.consome:
            return Passo(self._alternado or all(p in apertadas for p in gesto.acorde), tocados)
        pulsos = self._andar_o_acorde(gesto, apertadas, agora)
        estados = [self._pecas.get(p, SOLTA) for p in gesto.acorde]
        formado = all(e == NO_ACORDE for e in estados)
        consumidas = frozenset(
            p for p, e in zip(gesto.acorde, estados, strict=True) if e in (ESPERANDO, NO_ACORDE))
        return Passo(self._alternado or formado, consumidas | tocados, pulsos)

    def _andar_o_acorde(
        self, gesto: Gesto, apertadas: Collection[str], agora: float,
    ) -> frozenset[str]:
        pecas, desde = self._pecas, self._desde
        pulsos: set[str] = set()
        for peca in gesto.acorde:
            estado = pecas.get(peca, SOLTA)
            if estado == SOLTA or peca in apertadas:
                continue
            if estado == ESPERANDO:
                pulsos.add(peca)
            pecas[peca] = SOLTA
            desde.pop(peca, None)
        for peca in gesto.acorde:
            if pecas.get(peca) == ESPERANDO and agora - desde[peca] >= gesto.janela_s - 1e-9:
                pecas[peca] = VALENDO
        chegaram = [p for p in gesto.acorde if p in apertadas and pecas.get(p, SOLTA) == SOLTA]
        for peca in chegaram:
            pecas[peca] = ESPERANDO
            desde[peca] = agora
        if chegaram:
            estados = [pecas.get(p, SOLTA) for p in gesto.acorde]
            if VALENDO in estados:
                for peca in chegaram:
                    pecas[peca] = VALENDO
            elif SOLTA not in estados:
                for peca in gesto.acorde:
                    pecas[peca] = NO_ACORDE
        return frozenset(pulsos)


__all__ = [
    "ESPERANDO",
    "JANELA_DO_ACORDE_S",
    "NO_ACORDE",
    "SEM_TROCA",
    "SOLTA",
    "VALENDO",
    "Gesto",
    "Passo",
    "Troca",
]
