"""A-MIRA-DO-GIRO-SUAVIZA-O-TREMOR-EM-VEZ-DE-CORTAR-01 (29/11/2026).

Abaixo da zona a mira não zera: o filtro de dois limiares alisa o tremor (média por controle,
andando por tempo), mistura entre os limiares e deixa o gesto rápido passar cru; o ganho cresce
com a velocidade entre `ganho_minimo` e `ganho_maximo`, e o padrão é o ganho de antes.

MORDIDAS: o corte seco de volta em `_saida_do_eixo` reprova a rampa e o tremor; sem a média em
`_velocidade_efetiva` o tremor reprova; `_ganho_da_velocidade` fixo em 1 reprova o ganho.
"""
from __future__ import annotations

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


def _corte_de_antes(velocidade: float, arranjo: rot.ArranjoDeMovimento) -> float:
    zona = max(rot.RUIDO_DO_GIRO_GRAUS_S, arranjo.zona_morta_graus_s)
    return 0.0 if abs(velocidade) <= zona else arranjo.piso * rot.DEFLEXAO_MAXIMA


def _tremor(arranjo: rot.ArranjoDeMovimento, dono: object, uniq: str = P1) -> list[int]:
    """Um movimento lento de 4 °/s com ruído de 2 °/s, durante um segundo, a 250 Hz."""
    acaso = random.Random(7)
    saida: list[int] = []
    for passo in range(250):
        giro = _giro(4.0 + 2.0 * acaso.uniform(-1.0, 1.0))
        saida.append(rot.deflexao_do_tique(dono, uniq, giro, arranjo, agora=passo * TIQUE_S)[0])
    return saida


def test_o_movimento_lento_com_tremor_move_a_mira_sem_serrilhar() -> None:
    arranjo = _arranjo(zona_morta_graus_s=15.0)
    acaso = random.Random(7)
    antes = sum(
        _corte_de_antes(4.0 + 2.0 * acaso.uniform(-1.0, 1.0), arranjo) for _ in range(250)
    )
    assert antes == 0.0
    saida = _tremor(arranjo, SimpleNamespace())
    assert sum(saida) < -1000
    assert max(saida) < 0
    assert max(saida) - min(saida) <= 4


def test_o_tremor_acima_do_primeiro_limiar_e_alisado_nao_passa_inteiro() -> None:
    arranjo = _arranjo(zona_morta_graus_s=15.0)
    dono = SimpleNamespace()
    saidas = []
    for passo in range(250):
        giro = _giro(5.0 if passo % 2 else -5.0)
        saidas.append(rot.deflexao_do_tique(dono, P1, giro, arranjo, agora=passo * TIQUE_S)[0])
    assert max(abs(x) for x in saidas[100:]) <= 2


def test_o_gesto_rapido_passa_sem_atraso() -> None:
    arranjo = _arranjo()
    dono = SimpleNamespace()
    for passo in range(50):
        rot.deflexao_do_tique(dono, P1, _giro(1.0), arranjo, agora=passo * TIQUE_S)
    rapido = rot.deflexao_do_tique(dono, P1, _giro(60.0), arranjo, agora=50 * TIQUE_S)[0]
    sem_estado = rot.deflexao_do_tique(SimpleNamespace(), P1, _giro(60.0), arranjo)[0]
    assert rapido == sem_estado
    assert abs(rapido) == pytest.approx(FRACAO_A_60_GRAUS_S * rot.DEFLEXAO_MAXIMA, abs=1)


def test_a_zona_deixa_de_ser_um_degrau() -> None:
    arranjo = _arranjo()
    abaixo = abs(rot.deflexao_do_tique(SimpleNamespace(), P1, _giro(2.99), arranjo)[0])
    acima = abs(rot.deflexao_do_tique(SimpleNamespace(), P1, _giro(3.01), arranjo)[0])
    assert abs(acima - abaixo) <= 2
    assert _corte_de_antes(2.99, arranjo) == 0.0
    assert abaixo > 0


def test_a_rampa_sobe_com_a_velocidade_abaixo_da_zona() -> None:
    arranjo = _arranjo(zona_morta_graus_s=20.0)
    valores = [
        abs(rot.deflexao_do_tique(SimpleNamespace(), P1, _giro(v), arranjo)[0])
        for v in (0.1, 2.0, 6.0, 12.0, 19.0)
    ]
    assert valores[0] == 0
    assert valores == sorted(valores)
    assert valores[-1] > valores[1] > 0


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
    dono = SimpleNamespace()
    sozinho = _tremor(arranjo, SimpleNamespace(), P1)
    acaso = random.Random(7)
    ao_lado = []
    for passo in range(250):
        giro = _giro(4.0 + 2.0 * acaso.uniform(-1.0, 1.0))
        rot.deflexao_do_tique(dono, P2, _giro(-40.0), arranjo, agora=passo * TIQUE_S)
        ao_lado.append(rot.deflexao_do_tique(dono, P1, giro, arranjo, agora=passo * TIQUE_S)[0])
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
