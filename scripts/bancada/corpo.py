from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import groupby
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from bancada.olhos import Saida

VIBRACAO_COMPATIVEL, SELECAO_DA_HAPTICA, VIBRACAO_NOVA = 0x01, 0x02, 0x04
ONDE_ESTA_O_FLAG2 = 38
PELOS_BYTES, PELO_SOM = "bytes", "som"
FUNDO_DE_ESCALA = 1.0
FUNDO_DO_RADIO = 127
AMOSTRAS_DO_CORTE = 3
SOM_VALE_S = 0.1


@dataclass(frozen=True)
class Sentido:
    instante: float
    modo: str
    motor_direito: float
    motor_esquerdo: float
    cortou: bool = False

    @property
    def vibra(self) -> bool:
        return self.motor_direito > 0.0 or self.motor_esquerdo > 0.0


def obedece_aos_bytes(flags0: int, flag2: int) -> bool:
    return bool(flags0 & SELECAO_DA_HAPTICA) and bool(flags0 & VIBRACAO_COMPATIVEL or flag2 & VIBRACAO_NOVA)


def medir_o_som(direito: Sequence[int], esquerdo: Sequence[int], fundo: int) -> tuple[float, float, bool]:
    lados = [[abs(amostra) for amostra in lado] for lado in (direito, esquerdo)]
    picos = [min(FUNDO_DE_ESCALA, max(lado, default=0) / fundo) for lado in lados]
    no_fundo = (sum(1 for _ in seguidas) for lado, pico in zip(lados, picos, strict=True) if pico == FUNDO_DE_ESCALA
                for cheio, seguidas in groupby(lado, key=lambda alto: alto >= fundo) if cheio)
    return picos[0], picos[1], max(no_fundo, default=0) >= AMOSTRAS_DO_CORTE


class Corpo:
    def __init__(self) -> None:
        self._modo = PELO_SOM
        self._bytes = (0, 0)
        self._som = (0.0, 0.0)
        self._som_cortou, self._som_ate = False, 0.0
        self.historia: list[Sentido] = []

    def escrito(self, instante: float, saida: Saida) -> Sentido | None:
        self.passar(instante)
        if saida.haptica:
            amostras = memoryview(saida.haptica).cast("b")
            self._guardar_o_som(instante, *medir_o_som(amostras[1::2], amostras[0::2], FUNDO_DO_RADIO))
        if saida.common:
            comum = saida.common
            com_os_bits = obedece_aos_bytes(comum[0], comum[ONDE_ESTA_O_FLAG2])
            self._modo = PELOS_BYTES if com_os_bits else PELO_SOM
            self._bytes = (comum[2], comum[3]) if com_os_bits else (0, 0)
        return self._anotar(instante) if saida.haptica or saida.common else None

    def som_dos_motores(self, instante: float, pico_direito: float, pico_esquerdo: float, cortou: bool = False) -> Sentido:
        self.passar(instante)
        self._guardar_o_som(instante, pico_direito, pico_esquerdo, cortou)
        return self._anotar(instante)

    def passar(self, ate: float) -> None:
        if any(self._som) and ate > self._som_ate:
            self._som, self._som_cortou = (0.0, 0.0), False
            self._anotar(self._som_ate)

    def desligar(self, instante: float) -> Sentido:
        self.passar(instante)
        self._modo, self._bytes, self._som, self._som_cortou = PELO_SOM, (0, 0), (0.0, 0.0), False
        return self._anotar(instante)

    def _guardar_o_som(self, instante: float, pico_direito: float, pico_esquerdo: float, cortou: bool) -> None:
        self._som, self._som_ate = (abs(pico_direito), abs(pico_esquerdo)), instante + SOM_VALE_S
        self._som_cortou = cortou or max(self._som) > FUNDO_DE_ESCALA

    def _anotar(self, instante: float) -> Sentido:
        if self._modo == PELOS_BYTES:
            sentido = Sentido(instante, PELOS_BYTES, self._bytes[0] / 255.0, self._bytes[1] / 255.0)
        else:
            sentido = Sentido(
                instante, PELO_SOM,
                min(FUNDO_DE_ESCALA, self._som[0]), min(FUNDO_DE_ESCALA, self._som[1]),
                cortou=self._som_cortou,
            )
        self.historia.append(sentido)
        return sentido

    def vibrou_entre(self, de: float, ate: float) -> bool:
        antes = [s for s in self.historia if s.instante < de][-1:]
        return any(s.vibra for s in [*antes, *(s for s in self.historia if de <= s.instante <= ate)])


def sentir(escritos: list[tuple[float, Saida]]) -> Corpo:
    corpo = Corpo()
    for instante, saida in escritos:
        corpo.escrito(instante, saida)
    return corpo
