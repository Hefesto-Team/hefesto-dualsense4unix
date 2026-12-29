from __future__ import annotations

import contextlib
import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from bancada.contrato import Cenario, Leitura
from bancada.corpo import Corpo, medir_o_som
from bancada.olhos import OlhoDosEscritos, SaidaRecusadaError, abrir_saida

CANAIS_DA_PLACA, ESQUERDO, DIREITO, FUNDO_DO_CABO = 4, 2, 3, 32767
FOLGA_DA_ORDEM_S = 0.02


def placas_do_cabo() -> dict[int, Any]:
    from bancada.som import MESA

    return {lugar: placa for lugar in tuple(MESA.controles()) if (placa := MESA.placa(lugar)) and placa.viva}


class OlhoDoCorpo(OlhoDosEscritos):
    canais = frozenset({"sente.vibra", "sente.motor.esquerdo", "sente.motor.direito", "sente.corta"})

    def __init__(self, escritos: Callable[[float], Sequence[Any]] | None = None,
                 placas: Callable[[], Mapping[int, Any]] = placas_do_cabo) -> None:
        super().__init__(escritos)
        self._placas = placas
        self.corpos: dict[int, Corpo] = {}
        self._fila: list[tuple[float, int, str, bytes]] = []
        self._ouvido: dict[int, float] = {}
        self._anotados: dict[int, int] = {}
        self._ultimo: dict[tuple[int, str], Any] = {}

    def comecar(self, cenario: Cenario) -> None:
        super().comecar(cenario)
        self._comeco = self._desde
        self._fila = []
        for guardado in (self.corpos, self._ouvido, self._anotados, self._ultimo):
            guardado.clear()

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]:
        with self._puxa:
            time.sleep(max(0.0, min(desde + FOLGA_DA_ORDEM_S - time.monotonic(), FOLGA_DA_ORDEM_S)))
            self._puxar(time.monotonic() - FOLGA_DA_ORDEM_S)
        lidas = self.caderno.ler(canal, em, 0.0)
        antes = {x.em: Leitura(canal, x.em, x.valor, desde) for x in lidas if x.instante < desde}
        return [*antes.values(), *(x for x in lidas if x.instante >= desde)]

    def _puxar(self, ate: float) -> None:
        self._fila += [(e.instante, e.em, e.tipo, e.dados) for e in self._novos()]
        for em, placa in self._placas().items():
            for instante, som in placa.pedacos(self._ouvido.get(em, self._comeco)):
                self._ouvido[em] = instante
                self._fila.append((instante, em, "som", som))
        prontos = sorted((x for x in self._fila if x[0] <= ate), key=lambda x: x[0])
        self._fila = [x for x in self._fila if x[0] > ate]
        for pronto in prontos:
            self._mover(*pronto)
        for em, corpo in self.corpos.items():
            corpo.passar(ate)
            self._anotar(em, corpo)

    def _mover(self, instante: float, em: int, tipo: str, dados: bytes) -> None:
        corpo = self.corpos.setdefault(em, Corpo())
        if tipo == "som":
            x = memoryview(dados).cast("h")
            corpo.som_dos_motores(instante, *medir_o_som(
                x[DIREITO::CANAIS_DA_PLACA], x[ESQUERDO::CANAIS_DA_PLACA], FUNDO_DO_CABO))
        elif tipo == "saiu":
            corpo.desligar(instante)
        else:
            with contextlib.suppress(SaidaRecusadaError):
                corpo.escrito(instante, abrir_saida(dados))

    def _anotar(self, em: int, corpo: Corpo) -> None:
        for sentido in corpo.historia[self._anotados.get(em, 0):]:
            for canal, valor in (("sente.vibra", sentido.vibra), ("sente.corta", sentido.cortou),
                                 ("sente.motor.esquerdo", round(sentido.motor_esquerdo, 3)),
                                 ("sente.motor.direito", round(sentido.motor_direito, 3))):
                if self._ultimo.get((em, canal)) != valor:
                    self._ultimo[em, canal] = valor
                    self.caderno.anotar(canal, em, valor, sentido.instante)
        self._anotados[em] = len(corpo.historia)
