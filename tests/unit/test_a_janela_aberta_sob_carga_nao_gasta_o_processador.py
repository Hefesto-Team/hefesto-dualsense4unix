"""A JANELA ABERTA NÃO GASTA O PROCESSADOR, com a máquina ocupada.

A-JANELA-ABERTA-NAO-GASTA-O-PROCESSADOR-01.

O cenário que reprovou em 28/09 (a 08 com um controle), com o laço do GTK parado ou lento, e
com o teto de fase de 1 s. O ajudante está em `janela_aberta_comum.py`
(A-JANELA-ABERTA-CABE-NA-PARTE-01).
"""
from __future__ import annotations

import pathlib
from types import SimpleNamespace
from typing import Any

import pytest

from tests.unit.janela_aberta_comum import (
    CARGAS,
    TIQUE_REAL_MS,
    TIQUES_POR_FASE,
    _a_aba_quieta_nao_e_muda,
    _a_escondida_nao_trabalha,
    _com_carga,
    _correr,
    _janela_escondida,
    _nominal_s,
    _o_teste_para_escondido,
    _passo_s,
    _passos_entre,
    _roteiro_esconde_e_volta,
    _roteiro_so_o_giro,
    _so_o_giro_vai,
    publicar_as_de_hoje,
)


NO_TEMPO_REAL = "buraco"

PINTURA_LENTA_S = 0.15


@pytest.fixture(scope="module")
def publicado_de_hoje(tmp_path_factory: pytest.TempPathFactory) -> pathlib.Path:
    return publicar_as_de_hoje(tmp_path_factory)


@pytest.fixture(scope="module", params=sorted(CARGAS))
def sob_carga(request: pytest.FixtureRequest,
              publicado_de_hoje: pathlib.Path) -> SimpleNamespace:
    """A 08 com um controle — o cenário que reprovou em 28/09 —, com a carga pedida."""
    fora = _correr(publicado_de_hoje, "08-conexoes.html", 1,
                   _com_carga(_roteiro_esconde_e_volta, **CARGAS[request.param]),
                   tempo_real=request.param == NO_TEMPO_REAL)
    fora.pagina, fora.n, fora.carga = "08-conexoes.html", 1, request.param
    return fora


def test_r1_sob_carga_a_janela_escondida_mede_o_mesmo(sob_carga: Any) -> None:
    """Com o laço do GTK parado ou lento, a R1 e a largada continuam verdes."""
    fora = sob_carga
    _a_escondida_nao_trabalha(fora)
    _o_teste_para_escondido(fora)
    de, _ate = _janela_escondida(fora)
    fim = fora.marcos["esconde"] + _nominal_s(TIQUES_POR_FASE, fora)
    relogio = _passos_entre(fora, de, fim)
    esperados = _nominal_s(TIQUES_POR_FASE, fora) / _passo_s(fora)
    assert len(relogio) < 0.8 * esperados, (
        f"a carga {fora.carga!r} não atrasou o laço: o roteiro juntou {len(relogio)} passos "
        f"de {esperados:.0f}, e esta régua não provaria nada")


@pytest.fixture(scope="module")
def sob_carga_com_teto_curto(publicado_de_hoje: pathlib.Path) -> SimpleNamespace:
    """O buraco de 28/09 com um teto de fase de 1 s (0,1 s na cadência acelerada): passa fome."""
    fora = _correr(publicado_de_hoje, "08-conexoes.html", 1,
                   _com_carga(_roteiro_esconde_e_volta, **CARGAS["buraco"]),
                   teto_da_fase_s=0.1)
    fora.pagina, fora.n = "08-conexoes.html", 1
    return fora


def test_r1_o_teto_batido_diz_que_foi_a_maquina(sob_carga_com_teto_curto: Any) -> None:
    """A fase que bate o teto anota a fome, e a R1 reprova dizendo a causa."""
    fora = sob_carga_com_teto_curto
    tiques, segundos, _buraco = fora.famintas["escondida"]
    assert tiques < TIQUES_POR_FASE and segundos >= fora.teto_da_fase_s, fora.famintas
    with pytest.raises(AssertionError, match=(
            r"a fase escondida juntou \d+ de 40 tiques em \d+,\d s \(maior buraco: "
            r"\d+,\d s\): o laço do GTK andou devagar demais para medir")):
        _a_escondida_nao_trabalha(fora)


def _a_pintura_ficou_lenta(fora: Any) -> None:
    """A pintura segurada passou de um tique do produto: senão a régua não provou nada."""
    voltas = [(volta - envio) * 1000.0 for envio, volta in fora.voos if volta is not None]
    assert voltas and min(voltas) > TIQUE_REAL_MS, (
        f"a pintura segurada voltou em {min(voltas, default=0.0):.0f} ms, e a máquina cheia "
        f"simulada leva mais que {TIQUE_REAL_MS} ms")


@pytest.fixture(scope="module")
def aba_quieta_com_a_pintura_lenta(publicado_de_hoje: pathlib.Path) -> SimpleNamespace:
    """A 01 com dois controles, esconde e volta, com cada pintura voltando em 150 ms."""
    fora = _correr(publicado_de_hoje, "01-jogar.html", 2, _roteiro_esconde_e_volta,
                   atraso_da_pintura_s=PINTURA_LENTA_S)
    fora.pagina, fora.n = "01-jogar.html", 2
    return fora


def test_a_aba_quieta_com_a_pintura_lenta_nao_e_muda(
        aba_quieta_com_a_pintura_lenta: Any) -> None:
    """O WebKit de uma máquina cheia demora a pintar, e a aba quieta continua não sendo muda."""
    _a_pintura_ficou_lenta(aba_quieta_com_a_pintura_lenta)
    _a_aba_quieta_nao_e_muda(aba_quieta_com_a_pintura_lenta)


@pytest.fixture(scope="module")
def so_o_giro_com_a_pintura_lenta(publicado_de_hoje: pathlib.Path) -> SimpleNamespace:
    """A 01 com dois controles e só o giroscópio mexendo, com cada pintura voltando em 150 ms."""
    return _correr(publicado_de_hoje, "01-jogar.html", 2, _roteiro_so_o_giro, anda="giro",
                   atraso_da_pintura_s=PINTURA_LENTA_S)


def test_o_giro_com_a_pintura_lenta_pinta_todo_giro_novo(
        so_o_giro_com_a_pintura_lenta: Any) -> None:
    """Com a pintura lenta, menos tiques ficam livres, e cada um deles pinta o giro novo."""
    _a_pintura_ficou_lenta(so_o_giro_com_a_pintura_lenta)
    _so_o_giro_vai(so_o_giro_com_a_pintura_lenta)
