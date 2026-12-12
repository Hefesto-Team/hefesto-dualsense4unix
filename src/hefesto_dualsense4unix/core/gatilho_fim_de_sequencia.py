from __future__ import annotations

from collections.abc import Callable

from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

Tarefa = Callable[[], object]


class GatilhoDeFimDeSequencia:
    def __init__(self, nome: str, tarefa: Tarefa, *, atraso_s: float) -> None:
        self.nome = str(nome)
        self.tarefa = tarefa
        self._atraso_s = float(atraso_s)
        self._ultimo_evento_em: float | None = None
        self._eventos = 0

    @property
    def atraso_s(self) -> float:
        return self._atraso_s

    @property
    def armado(self) -> bool:
        return self._ultimo_evento_em is not None

    @property
    def eventos_armados(self) -> int:
        return self._eventos

    def armar(self, agora: float, *, quantos: int = 1) -> None:
        self._ultimo_evento_em = float(agora)
        self._eventos += max(1, int(quantos))

    def desarmar(self) -> None:
        self._ultimo_evento_em = None
        self._eventos = 0

    def falta_para_disparar(self, agora: float) -> float | None:
        if self._ultimo_evento_em is None:
            return None
        return max(0.0, self._atraso_s - (float(agora) - self._ultimo_evento_em))

    def consumir_se_a_sequencia_acabou(self, agora: float) -> int:
        if self._ultimo_evento_em is None:
            return 0
        if float(agora) - self._ultimo_evento_em < self._atraso_s:
            return 0
        eventos = self._eventos
        self.desarmar()
        return eventos


class RegistroDeGatilhos:
    def __init__(self) -> None:
        self._gatilhos: dict[str, GatilhoDeFimDeSequencia] = {}

    def registrar(
        self, nome: str, tarefa: Tarefa, *, atraso_s: float | None = None
    ) -> GatilhoDeFimDeSequencia:
        gatilho = self._gatilhos.get(nome)
        if gatilho is None:
            if atraso_s is None:
                raise ValueError(
                    f"gatilho '{nome}' novo precisa de `atraso_s` — o número é "
                    "medido por quem registra, e este mecanismo não inventa "
                    "número de ninguém"
                )
            gatilho = GatilhoDeFimDeSequencia(nome, tarefa, atraso_s=atraso_s)
            self._gatilhos[nome] = gatilho
            logger.info("gatilho_registrado", nome=nome, atraso_s=atraso_s)
            return gatilho
        gatilho.tarefa = tarefa
        if atraso_s is not None:
            gatilho._atraso_s = float(atraso_s)
        return gatilho

    def obter(self, nome: str) -> GatilhoDeFimDeSequencia | None:
        return self._gatilhos.get(nome)

    def armar(self, nome: str, agora: float, *, quantos: int = 1) -> bool:
        gatilho = self._gatilhos.get(nome)
        if gatilho is None:
            return False
        gatilho.armar(agora, quantos=quantos)
        return True

    def algum_armado(self) -> bool:
        return any(g.armado for g in self._gatilhos.values())

    def devidos(self, agora: float) -> list[tuple[GatilhoDeFimDeSequencia, int]]:
        prontos: list[tuple[GatilhoDeFimDeSequencia, int]] = []
        for gatilho in list(self._gatilhos.values()):
            eventos = gatilho.consumir_se_a_sequencia_acabou(agora)
            if eventos:
                prontos.append((gatilho, eventos))
        return prontos


__all__ = [
    "GatilhoDeFimDeSequencia",
    "RegistroDeGatilhos",
    "Tarefa",
]
