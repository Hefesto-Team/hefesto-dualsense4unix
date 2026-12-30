from __future__ import annotations

import importlib.util
import sys
from collections.abc import Callable
from typing import Any

AMOSTRAS_DA_JANELA = 720
AMOSTRAS_DO_SALTO = 240
PISO_DA_CAIXA_HZ = 250.0
TETO_DA_PORTA_HZ = 12_000.0
SOBE_DO_HARMONICO_MS = 60.0
DESCE_DO_HARMONICO_MS = 30.0
LARGURA_DO_PERCUSSIVO_HZ = 1200.0
PESO_DO_HARMONICO = 1.5
LIMIAR_SOBRE_OS_PICOS = 1.6
JANELA_DOS_PICOS_S = 4.0
LIMIAR_SEM_HISTORIA_DB = 6.0
LIMIAR_MINIMO_DB = 2.0
FUNDO_ANTES_DO_GOLPE_MS = 50.0
PESO_DO_FUNDO = 2.0
PORTA_ABERTA_MS = 350.0
PORTA_ABERTA_NO_MAXIMO_S = 1.5
CAUDA_DO_GOLPE = 0.05
SOLTURA_DA_PORTA_MS = 60.0
TROCA_DA_CHAVE_MS = 20.0
FUNDO_SILENCIOSO_DBFS = -60.0
SILENCIO_LSB = 2
HORIZONTE_DO_SILENCIO_S = max(JANELA_DOS_PICOS_S, PORTA_ABERTA_NO_MAXIMO_S) + 0.5
LENTO_DO_GRAVE_S = 1.5
PESO_DO_GRAVE_LENTO = 4.0
APRENDE_NO_GOLPE = 0.05


def o_separador_cabe_aqui() -> bool:
    if "numpy" in sys.modules:
        return True
    try:
        return importlib.util.find_spec("numpy") is not None
    except (ImportError, ValueError):
        return False


def _np() -> Any:
    import numpy

    return numpy


class _Harmonico:
    def __init__(self, taxa_hz: int, janela: int, salto: int) -> None:
        np = _np()
        quadros_por_s = taxa_hz / salto
        sobe = 1.0 - float(np.exp(-1.0 / (SOBE_DO_HARMONICO_MS / 1000.0 * quadros_por_s)))
        self._desce = 1.0 - float(
            np.exp(-1.0 / (DESCE_DO_HARMONICO_MS / 1000.0 * quadros_por_s))
        )
        self._sobe = self._desce + (sobe - self._desce)
        self._menor_passo = np.minimum if self._sobe <= self._desce else np.maximum
        self._largura = max(3, round(LARGURA_DO_PERCUSSIVO_HZ / (taxa_hz / janela)) | 1)
        self._meia = self._largura // 2
        self._estendido = np.zeros(janela // 2 + 1 + self._largura)
        self._envoltoria: Any = None

    def acompanhar(self, modulo: Any) -> None:
        if self._envoltoria is None:
            self._envoltoria = modulo.copy()
        diferenca = modulo - self._envoltoria
        subindo = diferenca * self._sobe
        diferenca *= self._desce
        self._envoltoria += self._menor_passo(subindo, diferenca, out=diferenca)

    def mascara(self, modulo: Any) -> Any:
        meia = self._meia
        estendido = self._estendido
        estendido[: meia + 1] = modulo[0]
        estendido[meia + 1 : meia + 1 + len(modulo)] = modulo
        estendido[meia + 1 + len(modulo) :] = modulo[-1]
        acumulado = estendido.cumsum()
        quadrado = acumulado[self._largura:] - acumulado[:-self._largura]
        quadrado /= self._largura
        quadrado *= quadrado
        soma = self._envoltoria * PESO_DO_HARMONICO
        soma *= soma
        soma += quadrado
        soma += 1e-12
        quadrado /= soma
        return quadrado


class _Porta:
    _PICOS = 64

    def __init__(self, taxa_hz: int, janela: int, salto: int, soma_da_janela: float) -> None:
        np = _np()
        frequencias = np.fft.rfftfreq(janela, 1.0 / taxa_hz)
        bins = janela // 2 + 1
        dentro = np.flatnonzero(
            (frequencias >= PISO_DA_CAIXA_HZ) & (frequencias <= TETO_DA_PORTA_HZ)
        )
        self._banda = slice(int(dentro[0]), int(dentro[-1]) + 1)
        quadros_por_s = taxa_hz / salto
        self._anel = np.full((3, len(dentro)), -140.0)
        self._quantos_antes = max(4, int(FUNDO_ANTES_DO_GOLPE_MS / 1000.0 * quadros_por_s))
        self._antes = np.zeros((self._quantos_antes, bins))
        self._alturas = np.zeros(self._PICOS)
        self._quando = np.full(self._PICOS, -(10**9))
        self._proximo_pico = 0
        self._fluxo_1 = 0.0
        self._fluxo_2 = 0.0
        self._t = 0
        self._aberta_ate = -1
        self._abriu_em = -(10**9)
        self._maximo = int(PORTA_ABERTA_NO_MAXIMO_S * quadros_por_s)
        self._segura = int(PORTA_ABERTA_MS / 1000.0 * quadros_por_s)
        self._janela_dos_picos = int(JANELA_DOS_PICOS_S * quadros_por_s)
        self._soltura = float(np.exp(-1.0 / (SOLTURA_DA_PORTA_MS / 1000.0 * quadros_por_s)))
        self.envelope = 0.0
        self._fundo = np.zeros(bins)
        self._pico_do_golpe = 0.0
        amplitude = 10.0 ** (FUNDO_SILENCIOSO_DBFS / 20.0)
        self._silencio = (amplitude * soma_da_janela / 2.0) ** 2
        self._banda_antes = np.zeros(self._quantos_antes)
        self._silencio_antes = True

    def _limiar(self, t: int) -> float:
        np = _np()
        validos = self._quando > t - self._janela_dos_picos
        if int(validos.sum()) < 3:
            return LIMIAR_SEM_HISTORIA_DB
        return LIMIAR_SOBRE_OS_PICOS * float(np.median(self._alturas[validos]))

    def mascara(self, modulo: Any) -> Any:
        np = _np()
        t = self._t
        self._t += 1
        nivel = modulo[self._banda] + 1e-7
        np.log10(nivel, out=nivel)
        nivel *= 20.0
        anel = self._anel
        antes = np.maximum(np.maximum(anel[0], anel[1]), anel[2])
        referencia = antes.copy()
        meio = referencia[1:-1]
        np.maximum(meio, antes[:-2], out=meio)
        np.maximum(meio, antes[2:], out=meio)
        anel[t % 3] = nivel
        nivel -= referencia
        fluxo = float(np.add.reduce(np.maximum(nivel, 0.0, out=nivel))) / len(nivel)
        silencio_agora = (
            float(np.add.reduce(self._banda_antes)) < self._silencio * self._quantos_antes
        )
        pico = self._fluxo_1 > self._fluxo_2 and self._fluxo_1 >= fluxo and self._fluxo_1 > 0.5
        if pico and not self._silencio_antes:
            self._alturas[self._proximo_pico % self._PICOS] = self._fluxo_1
            self._quando[self._proximo_pico % self._PICOS] = t - 1
            self._proximo_pico += 1
        self._silencio_antes = silencio_agora
        self._fluxo_2, self._fluxo_1 = self._fluxo_1, fluxo
        if fluxo > LIMIAR_MINIMO_DB and t > self._aberta_ate and fluxo > self._limiar(t):
            self._fundo = PESO_DO_FUNDO * self._antes.mean(0)
            self._aberta_ate = t + self._segura
            self._abriu_em = t
            self._pico_do_golpe = 0.0
        potencia = self._antes[t % self._quantos_antes]
        np.multiply(modulo, modulo, out=potencia)
        na_banda = potencia[self._banda]
        self._banda_antes[t % self._quantos_antes] = np.add.reduce(na_banda)
        if t <= self._aberta_ate and t - self._abriu_em < self._maximo:
            sobra = na_banda - self._fundo[self._banda]
            excesso = float(np.add.reduce(np.maximum(sobra, 0.0, out=sobra)))
            self._pico_do_golpe = max(self._pico_do_golpe, excesso)
            if excesso > CAUDA_DO_GOLPE * self._pico_do_golpe:
                self._aberta_ate = max(self._aberta_ate, t + 2)
            self.envelope = 1.0
        else:
            self.envelope *= self._soltura
        if self.envelope < 1e-4:
            return None
        passa = potencia + 1e-12
        np.divide(self._fundo, passa, out=passa)
        np.subtract(1.0, passa, out=passa)
        np.maximum(passa, 0.0, out=passa)
        if self.envelope < 1.0:
            passa *= self.envelope
        return passa


class _GraveLento:
    def __init__(self, taxa_hz: int, salto: int) -> None:
        np = _np()
        self._passo = 1.0 - float(np.exp(-1.0 / (LENTO_DO_GRAVE_S * taxa_hz / salto)))
        self._lento: Any = None

    def mascara(self, grave: Any, envelope: float) -> Any:
        np = _np()
        if self._lento is None:
            self._lento = grave.copy()
        golpe = grave > PESO_DO_GRAVE_LENTO * self._lento
        separacao = np.sqrt(np.clip(
            1.0 - PESO_DO_GRAVE_LENTO * (self._lento / (grave + 1e-12)) ** 2, 0.0, 1.0))
        self._lento += self._passo * np.where(golpe, APRENDE_NO_GOLPE, 1.0) * (grave - self._lento)
        return separacao * envelope


class SeparadorDoSom:
    atalho_do_silencio = True

    def __init__(
        self,
        taxa_hz: int,
        *,
        canais: int = 2,
        so_efeitos: bool | Callable[[], bool] = True,
        janela: int = AMOSTRAS_DA_JANELA,
        salto: int = AMOSTRAS_DO_SALTO,
        grave_do_golpe: bool = False,
    ) -> None:
        np = _np()
        self.taxa_hz = int(taxa_hz)
        self.canais = max(1, int(canais))
        self.so_efeitos = so_efeitos
        self._janela_n = int(janela)
        self._salto = int(salto)
        self._cauda = self._janela_n - self._salto
        janela_raiz = np.sqrt(0.5 - 0.5 * np.cos(2 * np.pi * np.arange(janela) / janela))
        soma = np.zeros(janela)
        for deslocamento in range(0, janela, salto):
            soma += np.roll(janela_raiz**2, deslocamento)
        self._janela = janela_raiz
        self._sintese = (janela_raiz / soma.mean())
        frequencias = np.fft.rfftfreq(janela, 1.0 / self.taxa_hz)
        self._grave = slice(0, int((frequencias < PISO_DA_CAIXA_HZ).sum()))
        self._harmonico = _Harmonico(self.taxa_hz, janela, salto)
        self._porta = _Porta(self.taxa_hz, janela, salto, float(janela_raiz.sum()))
        self._grave_lento = _GraveLento(self.taxa_hz, salto) if grave_do_golpe else None
        self._passo_da_chave = min(1.0, (salto / self.taxa_hz) / (TROCA_DA_CHAVE_MS / 1000.0))
        self._ligada = self._a_chave()
        self._mistura = 1.0 if self._ligada else 0.0
        self._sinais = 0
        self._entrada: Any = None
        self._somas: Any = None
        self._saida: Any = None
        self._silencio_n = 0
        self._horizonte_n = int(HORIZONTE_DO_SILENCIO_S * self.taxa_hz)


    def _a_chave(self) -> bool:
        chave = self.so_efeitos
        if not callable(chave):
            return bool(chave)
        try:
            return bool(chave())
        except Exception:
            return bool(getattr(self, "_ligada", True))

    def _preparar(self, quantos: int) -> None:
        np = _np()
        self._sinais = quantos
        self._entrada = np.zeros((quantos, self._cauda))
        self._somas = np.zeros((quantos, self._cauda))
        self._saida = np.zeros((quantos, 0))

    def _passar_o_silencio(self, quantas: int) -> None:
        np = _np()
        if self._sinais != self.canais:
            self._preparar(self.canais)
        sobra = self._entrada.shape[1] - self._cauda + quantas
        pronto = self._saida.shape[1] + sobra // self._salto * self._salto
        cauda = self._entrada[:, : self._cauda]
        self._entrada = np.zeros((self.canais, self._cauda + sobra % self._salto))
        self._entrada[:, : self._cauda] = cauda
        self._saida = np.zeros((self.canais, max(0, pronto - quantas)))
        self._ligada = self._a_chave()
        self._mistura = 1.0 if self._ligada else 0.0

    def _andar_a_mistura(self) -> None:
        alvo = 1.0 if self._ligada else 0.0
        if self._mistura < alvo:
            self._mistura = min(alvo, self._mistura + self._passo_da_chave)
        elif self._mistura > alvo:
            self._mistura = max(alvo, self._mistura - self._passo_da_chave)

    def _mascara(self, modulo: Any) -> Any:
        separacao = self._porta.mascara(modulo)
        self._harmonico.acompanhar(modulo)
        grave = None
        if self._grave_lento is not None:
            grave = self._grave_lento.mascara(modulo[self._grave], self._porta.envelope)
        self._andar_a_mistura()
        if self._mistura <= 0.0:
            return 1.0
        if separacao is not None:
            separacao *= self._harmonico.mascara(modulo)
            separacao[self._grave] = 0.0 if grave is None else grave
        elif grave is not None:
            separacao = _np().zeros(len(modulo))
            separacao[self._grave] = grave
        if self._mistura >= 1.0:
            return 0.0 if separacao is None else separacao
        if separacao is None:
            return 1.0 - self._mistura
        return self._mistura * separacao + (1.0 - self._mistura)

    def _os_saltos(self, entrada: Any, saltos: int, canais_da_mascara: int) -> Any:
        np = _np()
        salto, janela = self._salto, self._janela_n
        quadros = np.empty((saltos, len(entrada), janela))
        for indice in range(saltos):
            comeco = indice * salto
            np.multiply(entrada[:, comeco : comeco + janela], self._janela, out=quadros[indice])
        espectros = np.fft.rfft(quadros)
        if canais_da_mascara == 1:
            modulos = np.abs(espectros[:, 0])
        else:
            canais = espectros[:, :canais_da_mascara]
            potencia = canais.real**2 + canais.imag**2
            modulos = np.sqrt(np.add.reduce(potencia, axis=1) / canais_da_mascara)
        self._ligada = self._a_chave()
        mascaras = [self._mascara(modulo) for modulo in modulos]
        somas = np.zeros((len(entrada), saltos * salto + self._cauda))
        somas[:, : self._cauda] = self._somas
        planas = all(isinstance(m, float) for m in mascaras)
        nada_passa = planas and not any(mascaras)
        tudo_passa = planas and min(mascaras) >= 1.0
        if not nada_passa:
            if not tudo_passa:
                for espectro, mascara in zip(espectros, mascaras, strict=True):
                    espectro *= mascara
                quadros = np.fft.irfft(espectros, janela)
            quadros *= self._sintese
            for indice in range(saltos):
                somas[:, indice * salto : indice * salto + janela] += quadros[indice]
        self._somas = somas[:, saltos * salto :]
        return somas[:, : saltos * salto]

    def _separar(self, sinais: Any, canais_da_mascara: int) -> Any:
        np = _np()
        if len(sinais) != self._sinais:
            self._preparar(len(sinais))
        tamanho = sinais.shape[1]
        entrada = np.concatenate((self._entrada, sinais), axis=1)
        saltos = (entrada.shape[1] - self._cauda) // self._salto
        pronto = self._saida
        if saltos:
            feito = self._os_saltos(entrada, saltos, canais_da_mascara)
            pronto = np.concatenate((pronto, feito), axis=1)
        self._entrada = entrada[:, saltos * self._salto :]
        if pronto.shape[1] < tamanho:
            falta = np.zeros((len(sinais), tamanho - pronto.shape[1]))
            pronto = np.concatenate((falta, pronto), axis=1)
        self._saida = pronto[:, tamanho:]
        return pronto[:, :tamanho]

    def separar(self, *sinais: Any, canais_da_mascara: int = 1) -> list[Any]:
        if not sinais:
            return []
        da_mascara = max(1, min(int(canais_da_mascara), len(sinais)))
        return list(self._separar(_np().vstack(sinais).astype(float), da_mascara))

    def processar(self, pcm: bytes) -> bytes:
        np = _np()
        quadro = 2 * self.canais
        util = len(pcm) - len(pcm) % quadro
        if util <= 0:
            return bytes(len(pcm))
        crus = np.frombuffer(pcm, dtype="<i2", count=util // 2)
        if self.atalho_do_silencio:
            if (
                int(np.maximum.reduce(crus)) < SILENCIO_LSB
                and int(np.minimum.reduce(crus)) > -SILENCIO_LSB
            ):
                self._silencio_n += util // quadro
                if self._silencio_n > self._horizonte_n:
                    self._passar_o_silencio(util // quadro)
                    return bytes(len(pcm))
            else:
                self._silencio_n = 0
        amostras = np.divide(crus.reshape(-1, self.canais).T, 32768.0, order="C")
        inteiros = np.multiply(self._separar(amostras, self.canais).T, 32768.0, order="C")
        np.rint(inteiros, out=inteiros)
        np.minimum(np.maximum(inteiros, -32768.0, out=inteiros), 32767.0, out=inteiros)
        inteiros[np.abs(inteiros) < SILENCIO_LSB] = 0.0
        return bytes(inteiros.astype("<i2").tobytes()) + bytes(len(pcm) - util)


__all__ = [
    "AMOSTRAS_DA_JANELA",
    "AMOSTRAS_DO_SALTO",
    "PISO_DA_CAIXA_HZ",
    "SeparadorDoSom",
    "o_separador_cabe_aqui",
]
