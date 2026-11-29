"""A-MIRA-DO-GIRO-SUAVIZA-O-TREMOR-EM-VEZ-DE-CORTAR-01 (29/11/2026).

Dentro da zona a mira não zera: a média de cada controle (por tempo, nascendo do repouso)
decide, e passada a metade da zona o jogo anda devagar, no piso, que é onde o jogo começa a ler
o analógico. Abaixo do piso o jogo não lê nada, e por isso a régua daqui conta o que chega ao
jogo, nunca contagem abaixo dele. O tremor de 4 a 12 Hz abaixo da zona some na média; o gesto
rápido passa cru; o ganho cresce com a velocidade entre `ganho_minimo` e `ganho_maximo`, e o
padrão é o ganho de antes.

MORDIDAS: o corte seco de volta dentro da zona reprova o movimento lento; a média arrancada de
`_velocidade_efetiva` (o cru no lugar da média) reprova o tremor; `_ganho_da_velocidade` fixo em 1
reprova o ganho.
"""
from __future__ import annotations

import math
import random
from types import SimpleNamespace

import pytest

from hefesto_dualsense4unix.core import roteador_de_movimento as rot
from hefesto_dualsense4unix.profiles.schema import ProfileMovimentoConfig

P1 = "aa:bb:cc:00:00:01"
P2 = "aa:bb:cc:00:00:02"
TIQUE_S = 0.004
FRACAO_A_60_GRAUS_S = 0.6168


def _arranjo(**campos: object) -> rot.ArranjoDeMovimento:
    return rot.ArranjoDeMovimento(destino=rot.DESTINO_ANALOGICO_DIREITO, **campos)  # type: ignore[arg-type]


def _giro(velocidade: float) -> tuple[float, float, float]:
    return (0.0, velocidade, 0.0)


def _o_jogo_le(contagem: int, arranjo: rot.ArranjoDeMovimento) -> bool:
    return abs(contagem) >= round(arranjo.piso * rot.DEFLEXAO_MAXIMA)


def _corte_de_antes(velocidade: float, arranjo: rot.ArranjoDeMovimento) -> float:
    zona = max(rot.RUIDO_DO_GIRO_GRAUS_S, arranjo.zona_morta_graus_s)
    return 0.0 if abs(velocidade) <= zona else arranjo.piso * rot.DEFLEXAO_MAXIMA


def _serie(
    arranjo: rot.ArranjoDeMovimento, velocidades: list[float], dono: object, uniq: str = P1
) -> list[int]:
    return [
        rot.deflexao_do_tique(dono, uniq, _giro(v), arranjo, agora=passo * TIQUE_S)[0]
        for passo, v in enumerate(velocidades)
    ]


def _lento_com_ruido() -> list[float]:
    """Um movimento lento de 10 °/s com ruído de 2 °/s, durante um segundo, a 250 Hz."""
    acaso = random.Random(7)
    return [10.0 + 2.0 * acaso.uniform(-1.0, 1.0) for _ in range(250)]


def _tremor(hz: float, amplitude: float, fase: float, segundos: float = 2.0) -> list[float]:
    return [
        amplitude * math.sin(2.0 * math.pi * hz * passo * TIQUE_S + fase)
        for passo in range(int(segundos / TIQUE_S))
    ]


def test_o_movimento_lento_dentro_da_zona_chega_ao_jogo_sem_serrilhar() -> None:
    arranjo = _arranjo(zona_morta_graus_s=15.0)
    velocidades = _lento_com_ruido()
    assert not any(_corte_de_antes(v, arranjo) for v in velocidades)
    saida = _serie(arranjo, velocidades, SimpleNamespace())[100:]
    assert all(_o_jogo_le(x, arranjo) for x in saida)
    assert len({x > 0 for x in saida}) == 1
    assert max(saida) - min(saida) <= 1


@pytest.mark.parametrize("fase", [0.0, math.pi / 2.0])
@pytest.mark.parametrize("hz", [4.0, 6.0, 8.0, 12.0])
def test_o_tremor_abaixo_da_zona_some_na_media(hz: float, fase: float) -> None:
    arranjo = _arranjo(zona_morta_graus_s=15.0, sensibilidade_h=10)
    saida = _serie(arranjo, _tremor(hz, 14.5, fase), SimpleNamespace())
    assert saida == [0] * len(saida)


def test_a_metade_da_zona_e_o_primeiro_limiar() -> None:
    arranjo = _arranjo(zona_morta_graus_s=20.0)
    abaixo = _serie(arranjo, [9.5] * 250, SimpleNamespace())
    acima = _serie(arranjo, [11.0] * 250, SimpleNamespace())
    assert abaixo == [0] * 250
    assert all(_o_jogo_le(x, arranjo) for x in acima[150:])


def test_sem_media_ainda_dentro_da_zona_vale_o_corte_de_antes() -> None:
    arranjo = _arranjo()
    assert rot.deflexao_do_tique(SimpleNamespace(), P1, _giro(2.99), arranjo) == (0, 0)


def test_com_o_piso_em_zero_o_movimento_lento_ainda_anda() -> None:
    arranjo = _arranjo(zona_morta_graus_s=15.0, piso=0.0)
    saida = _serie(arranjo, _lento_com_ruido(), SimpleNamespace())[100:]
    assert abs(sum(saida)) >= len(saida)
    assert len({x > 0 for x in saida}) == 1


def test_o_gesto_rapido_passa_sem_atraso() -> None:
    arranjo = _arranjo()
    dono = SimpleNamespace()
    for passo in range(50):
        rot.deflexao_do_tique(dono, P1, _giro(1.0), arranjo, agora=passo * TIQUE_S)
    rapido = rot.deflexao_do_tique(dono, P1, _giro(60.0), arranjo, agora=50 * TIQUE_S)[0]
    sem_estado = rot.deflexao_do_tique(SimpleNamespace(), P1, _giro(60.0), arranjo)[0]
    assert rapido == sem_estado
    assert abs(rapido) == pytest.approx(FRACAO_A_60_GRAUS_S * rot.DEFLEXAO_MAXIMA, abs=1)


def test_o_ruido_do_sensor_parado_continua_sem_mover() -> None:
    arranjo = _arranjo(zona_morta_graus_s=0.0)
    dono = SimpleNamespace()
    for passo in range(100):
        assert rot.deflexao_do_tique(
            dono, P1, _giro(0.2 if passo % 2 else -0.2), arranjo, agora=passo * TIQUE_S
        ) == (0, 0)


def test_o_ganho_de_fabrica_e_o_ganho_de_antes() -> None:
    padrao = _arranjo()
    assert (padrao.ganho_minimo, padrao.ganho_maximo) == (1.0, 1.0)
    for velocidade in (4.0, 20.0, 60.0, 150.0):
        com_os_dois_em_um = _arranjo(ganho_minimo=1.0, ganho_maximo=1.0)
        assert rot._saida_do_eixo(velocidade, 4, padrao, 1.0) == rot._saida_do_eixo(
            velocidade, 4, com_os_dois_em_um, 1.0
        )


def test_o_ganho_cresce_com_a_velocidade_entre_o_minimo_e_o_maximo() -> None:
    base = _arranjo()
    cresce = _arranjo(ganho_minimo=0.5, ganho_maximo=2.0)
    lento = rot._saida_do_eixo(5.0, 4, cresce, 1.0)
    rapido = rot._saida_do_eixo(120.0, 4, cresce, 1.0)
    assert lento < rot._saida_do_eixo(5.0, 4, base, 1.0)
    assert rapido > rot._saida_do_eixo(120.0, 4, base, 1.0)


def test_cada_controle_alisa_com_a_propria_media() -> None:
    arranjo = _arranjo(zona_morta_graus_s=15.0)
    velocidades = _lento_com_ruido()
    sozinho = _serie(arranjo, velocidades, SimpleNamespace(), P1)
    dono = SimpleNamespace()
    ao_lado = []
    for passo, v in enumerate(velocidades):
        rot.deflexao_do_tique(dono, P2, _giro(-40.0), arranjo, agora=passo * TIQUE_S)
        ao_lado.append(rot.deflexao_do_tique(dono, P1, _giro(v), arranjo, agora=passo * TIQUE_S)[0])
    assert ao_lado == sozinho


def test_o_silencio_do_giro_solta_o_analogico() -> None:
    arranjo = _arranjo(zona_morta_graus_s=15.0)
    dono = SimpleNamespace()
    for passo in range(50):
        rot.deflexao_do_tique(dono, P1, _giro(30.0), arranjo, agora=passo * TIQUE_S)
    assert rot.deflexao_do_tique(dono, P1, _giro(0.0), arranjo, agora=51 * TIQUE_S) == (0, 0)


def test_a_media_nao_atravessa_a_ativacao() -> None:
    arranjo = _arranjo(zona_morta_graus_s=15.0)
    dono = SimpleNamespace()
    for passo in range(50):
        rot.deflexao_do_tique(dono, P1, _giro(10.0), arranjo, agora=passo * TIQUE_S)
    rot.zerar_o_resto(dono, P1)
    assert rot._mira_da_peca(dono, P1).suave_em == float("-inf")


def test_o_esquema_traz_os_dois_ganhos_e_so_grava_o_escrito() -> None:
    secao = ProfileMovimentoConfig()
    assert (secao.ganho_minimo, secao.ganho_maximo) == (1.0, 1.0)
    assert "ganho_minimo" not in secao.model_dump()
    escrita = ProfileMovimentoConfig(ganho_minimo=0.6, ganho_maximo=1.8)
    assert escrita.model_dump()["ganho_maximo"] == 1.8
    arranjo = rot.montar(escrita)
    assert (arranjo.ganho_minimo, arranjo.ganho_maximo) == (0.6, 1.8)
    por_peca = rot.arranjo_da_peca(escrita, ProfileMovimentoConfig(ganho_maximo=3.0))
    assert (por_peca.ganho_minimo, por_peca.ganho_maximo) == (0.6, 3.0)
    with pytest.raises(ValueError):
        ProfileMovimentoConfig(ganho_maximo=9.0)
