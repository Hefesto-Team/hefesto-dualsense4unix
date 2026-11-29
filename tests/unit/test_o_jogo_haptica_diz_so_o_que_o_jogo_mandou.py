"""O-JOGO-HAPTICA-DIZ-SO-O-QUE-O-JOGO-MANDOU-01 (D-2911-O-JOGO-HAPTICA-DIZ-SO-O-QUE-O-JOGO-MANDOU).

O ``jogo.haptica`` é o envelope do monitor do nó de háptica, e é nesse nó que o Hefesto toca a
própria mistura (o rumble convertido, os lados dos gatilhos, o corpo e o toque das extensões).
O tocador do produto (``TocadorDoRumble``, o código real, sem dublê da mistura) anota o que
escreve, o monitor de mentira soma o jogo ao que o tocador escreveu e chega ao leitor com atraso
(4 blocos de 10 ms), e o envelope do controle diz só o que o jogo mandou.

AS MORDIDAS (executadas na implementação, com o md5 conferido na volta):

* o tocador sem anotar o que escreve → ``test_o_que_o_hefesto_toca_sozinho_nao_vira_jogo`` e os
  outros reprovam (``test_a_regua_enxerga_o_eco_quando_o_tocador_nao_anota`` prova que a régua
  vê o eco sem a cura);
* o envelope sem descontar (``proprio=None`` na espia) → as mesmas reprovam;
* o desconto sem a folga (resíduo da conta lido como jogo) →
  ``test_o_resto_da_conta_nao_vira_jogo`` reprova;
* o desconto sem olhar para trás (só o bloco do instante) →
  ``test_o_atraso_do_monitor_nao_deixa_o_proprio_vazar`` reprova;
* o desconto pelo primeiro controle (sem a chave do controle) →
  ``test_o_proprio_de_um_controle_nao_cala_o_jogo_de_outro`` reprova;
* o cabo sem o ganho do laço no próprio (o laço multiplica os motores por ``G`` entre o tocador e
  o monitor da placa, e o ``G`` de fábrica é 1,5) → ``test_no_cabo_o_ganho_do_laco_...`` reprova
  nos dois sentidos: acima de 1 o eco volta, abaixo de 1 o jogo some.
"""
from __future__ import annotations

import math
from array import array
from collections.abc import Callable, Iterator
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from hefesto_dualsense4unix.core.events import EventBus, EventTopic
from hefesto_dualsense4unix.integrations import alto_falante_bt as afb
from hefesto_dualsense4unix.integrations import endpoint_de_haptica as ep
from hefesto_dualsense4unix.integrations import envelope_da_haptica as eh

DONO = "aa:bb:cc:00:00:01"
OUTRO = "aa:bb:cc:00:00:02"
TAXA = 48_000
BLOCO = ep.QUADROS_POR_BLOCO
PASSO_S = BLOCO / TAXA
ATRASO = 4
T0 = 1000.0


class _Relogio:
    def __init__(self) -> None:
        self.agora = T0

    def monotonic(self) -> float:
        return self.agora

    def __call__(self) -> float:
        return self.agora


@pytest.fixture
def relogio(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Relogio]:
    r = _Relogio()
    monkeypatch.setattr(eh, "time", SimpleNamespace(monotonic=r.monotonic))
    eh._PROPRIO.clear()
    yield r
    eh._PROPRIO.clear()


def _daemon() -> Any:
    return SimpleNamespace(
        bus=EventBus(),
        identity_registry=SimpleNamespace(numero_da_lampada=lambda uniq, assign=True: 1),
    )


def _tocador(relogio: _Relogio, via: float = 1.0) -> ep.TocadorDoRumble:
    """O tocador de verdade, sem fio nem processo: o teste dirige os blocos."""
    tocador = ep.TocadorDoRumble(
        "marca", relogio=relogio, argv_de=lambda s, r: [], ganho_da_via=lambda d: via
    )
    tocador._fim.set()
    return tocador


def _corpo(amplitude: float, hz: float, de: int) -> array[float]:
    return array("f", (
        amplitude * math.sin(2 * math.pi * hz * (de + i) / TAXA) for i in range(BLOCO)
    ))


class _Mistura:
    """O que o Hefesto toca: o rumble, os lados, o corpo e o toque, cada um ligável."""

    def __init__(self, nivel: tuple[int, int] = (0, 0), lados: tuple[int, int] = (0, 0),
                 corpo: float = 0.0, toque: float = 0.0) -> None:
        self.nivel, self.lados, self.corpo, self.toque = nivel, lados, corpo, toque


class _Monitor:
    """O monitor do nó: o tocador de verdade escreve um bloco por pedido e o leitor ouve outro.

    O relógio anda um bloco por pedido; o leitor recebe a soma do que o tocador escreveu com o
    jogo, ``atraso`` blocos depois. ``proprio_ate`` é o bloco em que o tocador cala; ``ganho`` é o
    quanto o monitor lê o que foi escrito (o resto da conta, ou o laço do cabo); ``decimar`` baixa
    a taxa (o cabo); ``via`` é o ganho que o tocador conhece para o teto da mistura.
    """

    def __init__(
        self,
        relogio: _Relogio,
        mistura: _Mistura,
        jogo: Callable[[int], float] | float,
        passos: int,
        *,
        dono: str = DONO,
        proprio_ate: int | None = None,
        ganho: float = 1.0,
        decimar: int = 1,
        atraso: int = ATRASO,
        hz_do_jogo: float = 100.0,
        via: float = 1.0,
    ) -> None:
        self.relogio, self.mistura, self.passos, self.dono = relogio, mistura, passos, dono
        self.jogo = jogo if callable(jogo) else (lambda _k, v=jogo: v)
        self.proprio_ate = passos if proprio_ate is None else proprio_ate
        self.ganho, self.decimar, self.atraso, self.hz = ganho, decimar, atraso, hz_do_jogo
        self.tocador = _tocador(relogio, via)
        self.fila: list[np.ndarray] = []
        self.k = 0
        self.antes = (0, 0)
        self.fase = 0
        relogio.agora = T0

    def _escrever(self, k: int) -> np.ndarray:
        m, sink = self.mistura, "no"
        if k >= self.proprio_ate:
            return np.zeros((BLOCO, 4))
        if any(m.nivel):
            self.tocador.levar(m.nivel[0], m.nivel[1], sink=sink, dono=self.dono)
        if any(m.lados):
            self.tocador.levar_os_lados(*m.lados, sink=sink, dono=self.dono)
        if m.corpo:
            self.tocador.levar_o_corpo(
                _corpo(m.corpo, 60.0, k * BLOCO), "centro", sink=sink, dono=self.dono,
                fonte="teste",
            )
        if m.toque and k == 0:
            self.tocador.tocar_o_toque(m.toque, "centro", 400, sink=sink, dono=self.dono)
        bloco = self.tocador.proximo_bloco(m.nivel, self.antes, self.fase)
        self.antes = m.nivel
        self.fase = (self.fase + BLOCO) % ep.QUADROS_DO_CICLO
        quadros = np.frombuffer(bloco, dtype=ep._FLOAT32_LE).reshape(-1, 4)
        return quadros.astype(np.float64)

    def __call__(self, _n: int) -> bytes:
        k = self.k
        self.k += 1
        if k >= self.passos + self.atraso:
            return b""
        self.relogio.agora = T0 + k * PASSO_S
        if k < self.passos:
            quadros = self._escrever(k) * self.ganho
            nivel_do_jogo = self.jogo(k)
            if nivel_do_jogo:
                onda = nivel_do_jogo * np.sin(
                    2 * np.pi * self.hz * (k * BLOCO + np.arange(BLOCO)) / TAXA
                )
                quadros[:, 2] += onda
                quadros[:, 3] += onda
            self.fila.append(quadros)
        self.relogio.agora += 0.001
        if k < self.atraso:
            return _s16(np.zeros((BLOCO, 4)), self.decimar)
        return _s16(self.fila[k - self.atraso], self.decimar)


def _s16(quadros: np.ndarray, decimar: int = 1) -> bytes:
    pontos = np.clip(quadros[::decimar] * 32767.0, -32768, 32767).astype("<i2")
    return pontos.tobytes()


def _dizer(daemon: Any) -> Callable[[], list[list[float]]]:
    fila = daemon.bus.subscribe(EventTopic.JOGO_HAPTICA)

    def _tudo() -> list[list[float]]:
        saida: list[list[float]] = []
        while not fila.empty():
            saida.append(fila.get_nowait()["intensidade"])
        return saida

    return _tudo


def _maior(eventos: list[list[float]]) -> tuple[float, float]:
    return (
        max((e[0] for e in eventos), default=0.0),
        max((e[1] for e in eventos), default=0.0),
    )


def _correr_no_cabo(
    monitor: _Monitor, monkeypatch: pytest.MonkeyPatch, laco: float = 1.0, uniq: str = DONO
) -> list[list[float]]:
    """O ouvido da placa de verdade; ``laco`` é o ganho que o laço do cabo põe nos motores."""
    daemon = _daemon()
    dizer = _dizer(daemon)
    monkeypatch.setattr(
        afb, "fonte_do_monitor_do_no", lambda no, **kw: (monitor, f"gravador:{no}", "")
    )
    monkeypatch.setattr(eh, "_ganho_do_laco", lambda _uniq: laco)
    ouvido = eh.ouvido_da_placa(afb.OuvidoDaPlaca, "placa-de-mentira", uniq, daemon)
    assert ouvido.subir()
    ouvido._fio.join(timeout=10)
    ouvido.descer()
    return dizer()


def _correr_no_radio(monitor: _Monitor, uniq: str = DONO, ganho: float = 1.0) -> list[list[float]]:
    daemon = _daemon()
    dizer = _dizer(daemon)
    fonte = eh.espiar_a_haptica(
        daemon, uniq, monitor, taxa=TAXA, ganho=lambda: ganho, vai=lambda: True
    )
    for _ in range(monitor.passos + monitor.atraso + 1):
        fonte(0)
    return dizer()


MISTURAS = {
    "rumble": _Mistura(nivel=(200, 200)),
    "lados": _Mistura(lados=(255, 255)),
    "corpo": _Mistura(corpo=0.7),
    "toque": _Mistura(toque=1.0),
    "tudo": _Mistura(nivel=(150, 250), lados=(200, 120), corpo=0.5, toque=1.0),
}


@pytest.mark.parametrize("nome", sorted(MISTURAS))
def test_o_que_o_hefesto_toca_sozinho_nao_vira_jogo(relogio: _Relogio, nome: str) -> None:
    """D-2911-O-JOGO-HAPTICA-DIZ-SO-O-QUE-O-JOGO-MANDOU."""
    monitor = _Monitor(relogio, MISTURAS[nome], 0.0, 120)

    eventos = _correr_no_radio(monitor)

    assert max(float(np.abs(b[:, 2:]).max()) for b in monitor.fila) > 0.05, "a mistura saiu muda"
    assert _maior(eventos) == (0.0, 0.0), f"o que o Hefesto tocou ({nome}) virou jogo: {eventos}"


@pytest.mark.parametrize("nome", sorted(MISTURAS))
def test_o_jogo_em_silencio_com_a_mistura_toda_publica_zero_no_cabo(
    relogio: _Relogio, monkeypatch: pytest.MonkeyPatch, nome: str
) -> None:
    monitor = _Monitor(relogio, MISTURAS[nome], 0.0, 120, decimar=6)

    eventos = _correr_no_cabo(monitor, monkeypatch, uniq=DONO.upper())

    assert max(float(np.abs(b[:, 2:]).max()) for b in monitor.fila) > 0.05, "a mistura saiu muda"
    assert _maior(eventos) == (0.0, 0.0), f"no cabo, o que o Hefesto tocou ({nome}) virou jogo"


def test_o_jogo_vibrando_no_cabo_publica_o_nivel_do_jogo(
    relogio: _Relogio, monkeypatch: pytest.MonkeyPatch
) -> None:
    monitor = _Monitor(relogio, MISTURAS["tudo"], 0.6, 160, decimar=6)

    esquerdo, direito = _maior(_correr_no_cabo(monitor, monkeypatch))

    assert 0.4 <= esquerdo <= 0.7 and 0.4 <= direito <= 0.7, (esquerdo, direito)


@pytest.mark.parametrize("laco", [1.5, 2.0])
@pytest.mark.parametrize("nome", ["corpo", "tudo"])
def test_no_cabo_o_ganho_do_laco_nao_devolve_o_eco(
    relogio: _Relogio, monkeypatch: pytest.MonkeyPatch, nome: str, laco: float
) -> None:
    """O laço do cabo põe ``G`` nos motores depois do tocador: a placa ouve o próprio vezes G."""
    monitor = _Monitor(relogio, MISTURAS[nome], 0.0, 120, decimar=6, ganho=laco, via=laco)

    eventos = _correr_no_cabo(monitor, monkeypatch, laco=laco)

    assert _maior(eventos) == (0.0, 0.0), f"no cabo com o laço em {laco}, {nome} virou jogo"


@pytest.mark.parametrize("laco", [0.3, 0.5, 1.5])
def test_no_cabo_o_ganho_do_laco_nao_cala_o_jogo(
    relogio: _Relogio, monkeypatch: pytest.MonkeyPatch, laco: float
) -> None:
    """O jogo também passa pelo laço: a placa o ouve vezes ``G``, e é isso que sai."""
    monitor = _Monitor(
        relogio, MISTURAS["tudo"], 0.4 * laco, 160, decimar=6, ganho=laco, via=laco
    )

    esquerdo, direito = _maior(_correr_no_cabo(monitor, monkeypatch, laco=laco))

    alvo = 0.4 * laco
    assert 0.6 * alvo <= esquerdo <= 1.25 * alvo + 0.04, (laco, esquerdo)
    assert 0.6 * alvo <= direito <= 1.25 * alvo + 0.04, (laco, direito)


def test_o_jogo_sozinho_passa_inteiro(relogio: _Relogio) -> None:
    esquerdo, direito = _maior(_correr_no_radio(_Monitor(relogio, _Mistura(), 0.5, 120)))

    assert 0.45 <= esquerdo <= 0.6 and 0.45 <= direito <= 0.6, (esquerdo, direito)


def test_o_jogo_vibrando_junto_publica_o_nivel_do_jogo_e_nao_a_soma(relogio: _Relogio) -> None:
    monitor = _Monitor(relogio, MISTURAS["tudo"], 0.6, 160)

    esquerdo, direito = _maior(_correr_no_radio(monitor))

    soma = max(float(np.abs(b[:, 2]).max()) for b in monitor.fila)
    assert soma > 0.9, "a soma do jogo com a mistura devia passar do jogo sozinho"
    assert 0.4 <= esquerdo <= 0.7 and 0.4 <= direito <= 0.7, (esquerdo, direito)


def test_o_jogo_que_comeca_no_meio_do_corpo_aparece_e_o_que_calou_some(relogio: _Relogio) -> None:
    monitor = _Monitor(
        relogio, MISTURAS["corpo"], lambda k: 0.6 if 60 <= k < 120 else 0.0, 200
    )

    eventos = _correr_no_radio(monitor)

    assert _maior(eventos[:1]) != (0.0, 0.0), "o jogo que começou não apareceu"
    assert eventos[-1] == [0.0, 0.0], "o jogo calou e o envelope seguiu dizendo vibração"
    assert 0.4 <= _maior(eventos)[0] <= 0.7


def test_no_radio_o_ganho_vale_sobre_o_que_sobra_do_jogo(relogio: _Relogio) -> None:
    com_jogo = _Monitor(relogio, MISTURAS["corpo"], 0.6, 160)
    esquerdo, _ = _maior(_correr_no_radio(com_jogo, ganho=0.5))

    so_o_proprio = _correr_no_radio(_Monitor(relogio, MISTURAS["corpo"], 0.0, 160), ganho=0.5)

    assert 0.25 <= esquerdo <= 0.35, esquerdo
    assert _maior(so_o_proprio) == (0.0, 0.0)


def test_o_atraso_do_monitor_nao_deixa_o_proprio_vazar(relogio: _Relogio) -> None:
    """O tocador escreve adiante do que o leitor ouve: o fim do que ele tocou não vaza."""
    monitor = _Monitor(relogio, _Mistura(nivel=(255, 255)), 0.0, 80, proprio_ate=20, atraso=8)

    eventos = _correr_no_radio(monitor)

    assert _maior(eventos) == (0.0, 0.0), eventos


def test_o_resto_da_conta_nao_vira_jogo(relogio: _Relogio) -> None:
    """O monitor lê o próprio um pouco acima do que o tocador escreveu: isso não é jogo."""
    monitor = _Monitor(relogio, MISTURAS["corpo"], 0.0, 120, ganho=1.1)

    assert _maior(_correr_no_radio(monitor)) == (0.0, 0.0)


def test_o_proprio_de_um_controle_nao_cala_o_jogo_de_outro(relogio: _Relogio) -> None:
    do_dono = _Monitor(relogio, MISTURAS["tudo"], 0.0, 120, dono=DONO)
    do_outro = _Monitor(relogio, _Mistura(), 0.5, 120, dono=OUTRO)

    def juntos(n: int) -> bytes:
        do_dono(n)
        return do_outro(n)

    daemon = _daemon()
    dizer = _dizer(daemon)
    fonte = eh.espiar_a_haptica(daemon, OUTRO, juntos, taxa=TAXA)
    for _ in range(125):
        fonte(0)

    esquerdo, direito = _maior(dizer())
    assert 0.45 <= esquerdo <= 0.6 and 0.45 <= direito <= 0.6, (esquerdo, direito)


def test_o_controle_pelos_digitos_do_endereco_casa_com_o_dono_do_tocador(
    relogio: _Relogio,
) -> None:
    monitor = _Monitor(relogio, MISTURAS["corpo"], 0.0, 120, dono=DONO)

    assert _maior(_correr_no_radio(monitor, uniq=DONO.upper().replace(":", ""))) == (0.0, 0.0)


def test_o_proprio_velho_nao_cala_o_jogo_que_vem_depois(relogio: _Relogio) -> None:
    eh.anotar_o_proprio(DONO, 0.5, 0.5, relogio.agora)

    relogio.agora += eh.OLHAR_PARA_TRAS_S + 0.05

    assert eh.o_proprio_de(DONO, relogio.agora) == eh.ZERO


def test_a_regua_enxerga_o_eco_quando_o_tocador_nao_anota(
    relogio: _Relogio, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A mordida, dentro da própria prova: sem o que o tocador anota, o próprio vira jogo."""
    monkeypatch.setattr(eh, "anotar_o_proprio", lambda *a, **k: None)

    esquerdo, direito = _maior(_correr_no_radio(_Monitor(relogio, MISTURAS["tudo"], 0.0, 120)))

    assert esquerdo > 0.3 and direito > 0.3, (esquerdo, direito)


def test_o_envelope_sem_o_desconto_diz_o_eco(relogio: _Relogio) -> None:
    monitor = _Monitor(relogio, MISTURAS["corpo"], 0.0, 120)
    saiu: list[eh.Nivel] = []
    envelope = eh.EnvelopeDaHaptica(
        lambda n, t: saiu.append(n), taxa=TAXA, relogio=relogio, proprio=None
    )
    for _ in range(125):
        pcm = monitor(0)
        if pcm:
            envelope.alimentar(pcm)

    assert max(n[0] for n in saiu) > 0.3, "a régua não viu o eco que o desconto cura"


def test_o_tocador_diz_o_que_escreve_nos_canais_dos_motores(relogio: _Relogio) -> None:
    monitor = _Monitor(relogio, _Mistura(nivel=(0, 255)), 0.0, 10)
    for _ in range(10):
        monitor(0)

    esquerdo, direito = eh.o_proprio_de(DONO, relogio.agora)

    assert direito == 0.0 < esquerdo <= eh.ESCALA_DO_S16 ** 2


def test_o_ganho_do_laco_e_o_do_controle_que_o_laco_do_cabo_aplica(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.daemon.ganho_da_haptica import GANHO

    pedidos: list[str | None] = []

    def fator(uniq: str | None) -> float:
        pedidos.append(uniq)
        return 1.7 if uniq == DONO else float("nan")

    monkeypatch.setattr(GANHO, "fator", fator)

    assert eh._ganho_do_laco(DONO) == 1.7
    assert eh._ganho_do_laco(OUTRO) == 1.0
    assert pedidos == [DONO, OUTRO]
