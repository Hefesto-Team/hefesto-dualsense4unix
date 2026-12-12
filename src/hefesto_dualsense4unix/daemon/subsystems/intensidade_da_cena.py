from __future__ import annotations

import math
import threading
from array import array
from collections.abc import Iterable, Mapping
from typing import Any

from hefesto_dualsense4unix.profiles.estilos_de_jogo import SEM_OPINIAO

GRADUACAO_LIGADA = False

CONSTANTE_DE_TEMPO_S = 3.0
PERMANENCIA_MINIMA_S = 4.0
ENERGIA_CHEIA = 0.25
RUMBLE_CHEIO_POR_S = 3.0
DEDO_CHEIO_POR_S = 2.0

CALMA = "calma"
TENSA = "tensa"
COMBATE = "combate"
FAIXAS = (CALMA, TENSA, COMBATE)
DIVISAS = (0.25, 0.55)
HISTERESE = 0.05
FATOR_DA_FAIXA: Mapping[str, float] = {CALMA: 0.6, TENSA: 0.8, COMBATE: 1.0}
FAIXA_DO_COMECO = COMBATE
RITMO_MAIS_LENTO = 1
ESTILOS_SEM_GRADUACAO = SEM_OPINIAO

TIPO_RUMBLE = "rumble_tiro"
TIPO_DEDO = "dedo"

_SOMA_DOS_PRODUTOS = getattr(math, "sumprod", None)


def rms_do_pcm(pcm: bytes) -> float:
    amostras = array("h")
    amostras.frombytes(pcm[: len(pcm) - len(pcm) % 2])
    if not amostras:
        return 0.0
    if _SOMA_DOS_PRODUTOS is not None:
        soma = float(_SOMA_DOS_PRODUTOS(amostras, amostras))
    else:  # pragma: no cover
        soma = float(sum(x * x for x in amostras))
    return math.sqrt(soma / len(amostras)) / 32768.0


def faixa_de(valor: float, atual: str) -> str:
    baixa, alta = DIVISAS
    indice = FAIXAS.index(atual) if atual in FAIXAS else 1
    sobe = (baixa + HISTERESE, alta + HISTERESE)
    desce = (baixa - HISTERESE, alta - HISTERESE)
    while indice < 2 and valor >= sobe[indice]:
        indice += 1
    while indice > 0 and valor < desce[indice - 1]:
        indice -= 1
    return FAIXAS[indice]


def _media(antes: float, amostra: float, dt: float) -> float:
    alfa = 1.0 - math.exp(-dt / CONSTANTE_DE_TEMPO_S)
    return antes + alfa * (amostra - antes)


class IntensidadeDaCena:
    def __init__(self, graduar: bool = GRADUACAO_LIGADA) -> None:
        self.graduar = graduar
        self._trava = threading.Lock()
        self._som: tuple[float, int] = (0.0, 0)
        self._bordas: dict[str, dict[str, int]] = {TIPO_RUMBLE: {}, TIPO_DEDO: {}}
        self.totais: dict[str, int] = {TIPO_RUMBLE: 0, TIPO_DEDO: 0}
        self.esquecer()

    def esquecer(self) -> None:
        self.jogo = False
        self.ouvido = False
        self.faixa: str | None = None
        self._desde = 0.0
        self._antes: float | None = None
        self.energia = 0.0
        self.som_cru = 0.0
        self._taxas: dict[str, dict[str, float]] = {TIPO_RUMBLE: {}, TIPO_DEDO: {}}
        self.vistos: set[str] = set()
        with self._trava:
            self._som = (0.0, 0)
        for contagem in self._bordas.values():
            contagem.clear()

    def contar(self, eventos: Iterable[Any]) -> None:
        for evento in eventos:
            tipo = getattr(evento, "tipo", None)
            if not isinstance(tipo, str) or tipo not in self._bordas:
                continue
            contagem = self._bordas[tipo]
            uniq = str(getattr(evento, "uniq", ""))
            contagem[uniq] = contagem.get(uniq, 0) + 1
            self.totais[tipo] += 1
            self.vistos.add(tipo)

    def ouvir_o_som(self, pcm: bytes) -> None:
        rms = rms_do_pcm(pcm)
        with self._trava:
            soma, n = self._som
            self._som = (soma + rms * rms, n + 1)

    def andar(self, agora: float, *, jogo: bool, ouvido: bool, uniqs: Iterable[str] = ()) -> None:
        if not jogo:
            if self.jogo:
                self.esquecer()
            for contagem in self._bordas.values():
                contagem.clear()
            return
        if not self.jogo:
            self.jogo = True
            self.faixa = FAIXA_DO_COMECO
            self._desde = agora
            self._antes = agora
        self.ouvido = bool(ouvido)
        with self._trava:
            soma, n = self._som
            self._som = (0.0, 0)
        if n:
            self.som_cru = math.sqrt(soma / n)
        dt = agora - (self._antes if self._antes is not None else agora)
        self._antes = agora
        mesa = set(uniqs)
        if dt > 0:
            if self.ouvido:
                self.energia = _media(self.energia, min(1.0, self.som_cru / ENERGIA_CHEIA), dt)
            for tipo, contagem in self._bordas.items():
                taxas = self._taxas[tipo]
                for uniq in mesa | set(contagem) | set(taxas):
                    taxas[uniq] = _media(taxas.get(uniq, 0.0), contagem.get(uniq, 0) / dt, dt)
                for saiu in [u for u in taxas if u not in mesa and u not in contagem]:
                    if taxas[saiu] < 1e-3:
                        del taxas[saiu]
        for contagem in self._bordas.values():
            contagem.clear()
        atual = self.faixa or FAIXA_DO_COMECO
        valor = self.intensidade
        if valor is None:
            return
        nova = faixa_de(valor, atual)
        if nova != atual and agora - self._desde >= PERMANENCIA_MINIMA_S:
            self.faixa = nova
            self._desde = agora

    def por_segundo(self, tipo: str) -> float:
        return max(self._taxas.get(tipo, {}).values(), default=0.0)

    @property
    def intensidade(self) -> float | None:
        cheio = {TIPO_RUMBLE: RUMBLE_CHEIO_POR_S, TIPO_DEDO: DEDO_CHEIO_POR_S}
        sinais = [min(1.0, self.por_segundo(tipo) / cheio[tipo])
                  for tipo in (TIPO_RUMBLE, TIPO_DEDO) if tipo in self.vistos]
        if self.ouvido:
            sinais.append(self.energia)
        return sum(sinais) / len(sinais) if sinais else None

    def _gradua(self, estilo: Any) -> bool:
        return (self.graduar and self.jogo and self.faixa is not None
                and isinstance(estilo, str) and bool(estilo)
                and estilo not in ESTILOS_SEM_GRADUACAO)

    def fator(self, estilo: Any) -> float:
        if not self._gradua(estilo) or self.faixa is None:
            return 1.0
        return float(FATOR_DA_FAIXA[self.faixa])

    def velocidade_da_luz(self, ritmo: int, estilo: Any) -> float:
        if not self._gradua(estilo) or self.faixa is None:
            return 1.0
        ritmo = max(RITMO_MAIS_LENTO, int(ritmo))
        alvo = {CALMA: float(RITMO_MAIS_LENTO), TENSA: (RITMO_MAIS_LENTO + ritmo) / 2.0,
                COMBATE: float(ritmo)}[self.faixa]
        return min(1.0, alvo / ritmo)

    def estado(self, estilo: Any = None) -> dict[str, Any]:
        return {
            "jogo": self.jogo,
            "ouvido": self.ouvido,
            "graduando": self.graduar,
            "intensidade": None if self.intensidade is None else round(self.intensidade, 4),
            "faixa": self.faixa,
            "fator": self.fator(estilo),
            "energia": round(self.energia, 4),
            "som_cru": round(self.som_cru, 5),
            "rumble_por_s": round(self.por_segundo(TIPO_RUMBLE), 3),
            "dedo_por_s": round(self.por_segundo(TIPO_DEDO), 3),
            "bordas_do_rumble": self.totais[TIPO_RUMBLE],
            "bordas_do_dedo": self.totais[TIPO_DEDO],
        }


def estado_do_daemon(daemon: Any) -> dict[str, Any] | None:
    motor = getattr(daemon, "_tato_vivo", None)
    cena = getattr(motor, "cena", None)
    if not isinstance(cena, IntensidadeDaCena):
        return None
    from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import estilo_ativo

    return {"ligado": bool(getattr(motor, "ligado", False)),
            **cena.estado(estilo_ativo(daemon))}


__all__ = [
    "CALMA",
    "COMBATE",
    "CONSTANTE_DE_TEMPO_S",
    "DIVISAS",
    "ESTILOS_SEM_GRADUACAO",
    "FAIXAS",
    "FATOR_DA_FAIXA",
    "GRADUACAO_LIGADA",
    "PERMANENCIA_MINIMA_S",
    "RITMO_MAIS_LENTO",
    "TENSA",
    "IntensidadeDaCena",
    "estado_do_daemon",
    "faixa_de",
    "rms_do_pcm",
]
