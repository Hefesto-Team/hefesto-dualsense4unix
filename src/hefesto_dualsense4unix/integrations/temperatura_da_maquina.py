from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

RAIZ_DO_HWMON = Path("/sys/class/hwmon")
CHIPS_DO_PROCESSADOR = frozenset({"k10temp", "coretemp", "zenpower", "cpu_thermal"})
CHIPS_DA_PLACA_DE_VIDEO = frozenset({"amdgpu", "radeon", "nouveau", "nvidia", "i915", "xe"})
CHIPS_DE_CALOR = CHIPS_DO_PROCESSADOR | CHIPS_DA_PLACA_DE_VIDEO
FRIO_C = 30.0
FOLGA_MINIMA_C = 10.0
LIMITE_DOCUMENTADO_DO_CHIP_C = {"k10temp": 95.0, "zenpower": 95.0}
VALIDADE_S = 2.0
REDESCOBRIR_A_CADA_S = 30.0


@dataclass(frozen=True)
class Sensor:
    chip: str
    entrada: Path
    limite_c: float


def _ler_texto(caminho: Path) -> str | None:
    texto: str | None = None
    try:
        texto = caminho.read_text().strip()
    except OSError:
        texto = None
    return texto


def _ler_milli(caminho: Path) -> float | None:
    texto = _ler_texto(caminho)
    if texto is None or not texto.lstrip("-").isdigit():
        return None
    return int(texto) / 1000.0


def descobrir(raiz: Path = RAIZ_DO_HWMON) -> list[Sensor]:
    achados: list[Sensor] = []
    try:
        pastas = sorted(raiz.glob("hwmon*"))
    except OSError:
        return achados
    for pasta in pastas:
        chip = _ler_texto(pasta / "name")
        if chip not in CHIPS_DE_CALOR:
            continue
        for entrada in sorted(pasta.glob("temp*_input")):
            prefixo = entrada.name.removesuffix("_input")
            limite = _ler_milli(pasta / f"{prefixo}_crit")
            if limite is None or limite < FRIO_C + FOLGA_MINIMA_C:
                limite = _ler_milli(pasta / f"{prefixo}_max")
            if limite is None or limite < FRIO_C + FOLGA_MINIMA_C:
                limite = LIMITE_DOCUMENTADO_DO_CHIP_C.get(chip)
            if limite is None:
                continue
            achados.append(Sensor(chip, entrada, limite))
    return achados


def calor_dos(sensores: list[Sensor]) -> float | None:
    fracoes: list[float] = []
    for sensor in sensores:
        graus = _ler_milli(sensor.entrada)
        if graus is None:
            continue
        fracoes.append(max(0.0, min(1.0, (graus - FRIO_C) / (sensor.limite_c - FRIO_C))))
    return max(fracoes) if fracoes else None


def calor_da_maquina(raiz: Path = RAIZ_DO_HWMON) -> float | None:
    return calor_dos(descobrir(raiz))


class LeitorDoCalor:
    def __init__(
        self,
        raiz: Path = RAIZ_DO_HWMON,
        agora: Callable[[], float] = time.monotonic,
    ) -> None:
        self._raiz = raiz
        self._agora = agora
        self._sensores: list[Sensor] = []
        self._descoberto_em = float("-inf")
        self._lido_em = float("-inf")
        self._calor: float | None = None

    def calor(self) -> float | None:
        agora = self._agora()
        if agora - self._lido_em < VALIDADE_S:
            return self._calor
        sem_leitura = not self._sensores or self._calor is None
        if sem_leitura and agora - self._descoberto_em >= REDESCOBRIR_A_CADA_S:
            self._sensores = descobrir(self._raiz)
            self._descoberto_em = agora
            logger.debug("calor_sensores", quantos=len(self._sensores))
        self._lido_em = agora
        self._calor = calor_dos(self._sensores)
        return self._calor


__all__ = [
    "FRIO_C",
    "LeitorDoCalor",
    "Sensor",
    "calor_da_maquina",
    "calor_dos",
    "descobrir",
]
