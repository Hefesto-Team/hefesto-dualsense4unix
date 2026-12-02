"""O processo da janela devolve o GIL ao fio do GTK em 1 ms, e não nos 5 ms do Python (01/12/2026).

Medido no Python 3.12 da árvore, com dois fios de CPU em Python e a máquina com carga 20: vinte
pausas de 0,5 ms no fio principal (cada uma solta o GIL, como o `os.stat` e o IPC) custaram 403 ms
na mediana a 5 ms e 79 ms a 1 ms; é o «contexto» de 497 ms do `[tique lento]` com a máquina cheia.
Com o `os.stat` a fila é intermitente e a mediana dá zero: a régua usa a pausa, que sempre enfila.

MORDIDA: sem o `sys.setswitchinterval` em `_o_processo_da_janela`, o intervalo lá dentro é o
de fora e as duas réguas reprovam.
"""
from __future__ import annotations

import sys
import threading
import time

import pytest

from tests.conftest import exigir_gi_real

exigir_gi_real("importa `interface.hefesto_vivo`, que carrega o GTK")

from hefesto_dualsense4unix.interface import hefesto_vivo
from hefesto_dualsense4unix.interface import pacotes as pac

PADRAO_DO_PYTHON_S = 0.005
RODADAS_DO_PAR = 21
PAUSAS_DA_RODADA = 8
FATOR_DO_PAR = 1.6
FIOS_OCUPADOS = 4


@pytest.fixture
def intervalo_do_python() -> object:
    antes = sys.getswitchinterval()
    sys.setswitchinterval(PADRAO_DO_PYTHON_S)
    try:
        yield
    finally:
        sys.setswitchinterval(antes)


@pytest.fixture
def sem_a_largada(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hefesto_vivo, "_AS_ABAS_CHEGARAM", False, raising=False)
    monkeypatch.setattr(hefesto_vivo, "pacotes", pac, raising=False)


def test_dentro_da_janela_o_intervalo_e_de_um_ms_e_volta_na_saida(
        intervalo_do_python: object, sem_a_largada: None) -> None:
    with hefesto_vivo._o_processo_da_janela():
        dentro = sys.getswitchinterval()
    assert dentro <= hefesto_vivo.INTERVALO_DO_GIL_DA_JANELA_S <= 0.001, dentro
    assert sys.getswitchinterval() == pytest.approx(PADRAO_DO_PYTHON_S)


def _pausas_ms() -> float:
    t0 = time.perf_counter()
    for _ in range(PAUSAS_DA_RODADA):
        time.sleep(0.0005)
    return (time.perf_counter() - t0) * 1000


def test_com_fios_ocupados_o_fio_principal_espera_menos_dentro_da_janela(
        intervalo_do_python: object, sem_a_largada: None) -> None:
    """Razão pareada fora/dentro da janela, nos mesmos fios ocupados; o teto em ms mede a máquina.

    Medido em 02/12/2026 com um jogo aberto, cinco vezes cada: 2,0 a 5,5 com a cura, 0,7 a 1,4 sem.
    """
    parar = threading.Event()

    def ocupar() -> None:
        x = 0
        while not parar.is_set():
            for i in range(1000):
                x += i

    fios = [threading.Thread(target=ocupar, daemon=True) for _ in range(FIOS_OCUPADOS)]
    razoes: list[float] = []
    for fio in fios:
        fio.start()
    try:
        time.sleep(0.05)
        for _ in range(RODADAS_DO_PAR):
            fora = _pausas_ms()
            with hefesto_vivo._o_processo_da_janela():
                dentro = _pausas_ms()
            razoes.append(fora / dentro)
    finally:
        parar.set()
        for fio in fios:
            fio.join()
    razao = sorted(razoes)[len(razoes) // 2]
    assert razao > FATOR_DO_PAR, (
        f"pausas no fio principal: fora da janela custam {razao:.2f} vezes o que custam dentro "
        f"(o piso é {FATOR_DO_PAR})")
