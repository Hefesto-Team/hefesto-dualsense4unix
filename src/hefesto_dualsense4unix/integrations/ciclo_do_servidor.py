from __future__ import annotations

import math
from collections import deque

CICLOS_DA_MEDIDA = 8

CICLOS_ATE_PERDER = 1.6

ESPERA_DO_CICLO_S = 0.002

CICLO_QUE_TEM_DE_CABER = 0.9


class CicloDoServidor:
    def __init__(self, bytes_por_s: int) -> None:
        self._bytes_por_s = bytes_por_s
        self._ultimo: float | None = None
        self._ciclos: deque[float] = deque(maxlen=CICLOS_DA_MEDIDA)
        self.perde_em_s = math.inf

    def cano_que_falta(self, agora: float, espera_s: float, cano: int) -> int:
        if espera_s < ESPERA_DO_CICLO_S:
            return 0
        ultimo, self._ultimo = self._ultimo, agora
        if ultimo is None:
            return 0
        passou = agora - ultimo
        ciclo = sorted(self._ciclos)[len(self._ciclos) // 2] if self._ciclos else 0.0
        medido = len(self._ciclos) >= CICLOS_DA_MEDIDA // 2
        self._ciclos.append(passou)
        self.perde_em_s = CICLOS_ATE_PERDER * ciclo if medido else math.inf
        cabe = cano >= CICLO_QUE_TEM_DE_CABER * ciclo * self._bytes_por_s
        return 0 if cabe or not medido or passou < self.perde_em_s else 2 * cano

    def cano_que_basta(self, cano: int, piso: int) -> int:
        if len(self._ciclos) < CICLOS_DA_MEDIDA // 2:
            return cano
        ciclo = sorted(self._ciclos)[len(self._ciclos) // 2]
        while cano // 2 >= max(piso, CICLO_QUE_TEM_DE_CABER * ciclo * self._bytes_por_s):
            cano //= 2
        return cano


class CanoAprendido:
    def __init__(self, piso: int) -> None:
        self._piso = piso
        self._saida = ""
        self._cano = piso

    def para(self, saida: str) -> int:
        return self._cano if saida == self._saida else self._piso

    def guardar(self, saida: str, cano: int, ciclo: CicloDoServidor) -> None:
        self._saida, self._cano = saida, ciclo.cano_que_basta(cano, self._piso)


__all__ = ["CanoAprendido", "CicloDoServidor"]
