"""O teste do controle: as medidas que a janela da aba Conexões mostra, em funções puras.

D-2409-O-HEFESTO-NUNCA-GRAVA-A-CALIBRACAO: o desvio do analógico se corrige no computador, pela
zona morta do perfil, nunca no controle. Aqui moram as medidas (o repouso do analógico e a zona
morta que o cobre, o curso do gatilho, os botões vistos) e o conselho do firmware, que o doctor e
o teste dizem pela mesma regra, de um dono só.

AS MORDIDAS: trocar o limiar do desvio, zerar a proposta, tirar a margem ou trocar o limite do
firmware reprova uma destas réguas.
"""
from __future__ import annotations

import math

import pytest

from hefesto_dualsense4unix.cli.cmd_doctor import _linhas_do_firmware
from hefesto_dualsense4unix.core import curva_do_analogico as curva
from hefesto_dualsense4unix.core.backend_pydualsense import (
    LIMITE_DA_VIBRACAO_V2,
    conselho_do_firmware,
)

DECISAO = "D-2409-O-HEFESTO-NUNCA-GRAVA-A-CALIBRACAO"


def _repouso_a(bytes_de_desvio: int, n: int = 60) -> list[tuple[int, int]]:
    """Amostras de um analógico solto que descansa alguns bytes longe do centro, no eixo x."""
    return [(curva.CENTRO + bytes_de_desvio, curva.CENTRO)] * n


def test_o_repouso_a_6_por_cento_propoe_zona_morta_de_8() -> None:
    desvio = curva.desvio_do_repouso(_repouso_a(7))
    assert desvio is not None and 5.0 <= desvio <= 6.0, DECISAO
    assert curva.proposta_de_zona_morta(desvio) == 8
    assert curva.proposta_de_zona_morta(6.0) == 8


def test_o_analogico_centrado_nao_propoe_nada() -> None:
    centrado = [(128, 128), (129, 128), (128, 127), (127, 128)] * 20
    desvio = curva.desvio_do_repouso(centrado)
    assert desvio is not None and desvio < curva.LIMIAR_DO_DESVIO
    assert curva.proposta_de_zona_morta(desvio) is None


def test_o_limiar_separa_o_que_se_propoe_do_que_nao() -> None:
    assert curva.proposta_de_zona_morta(curva.LIMIAR_DO_DESVIO - 0.01) is None
    assert curva.proposta_de_zona_morta(curva.LIMIAR_DO_DESVIO) == (
        math.ceil(curva.LIMIAR_DO_DESVIO) + curva.MARGEM_DA_ZONA_MORTA)


def test_a_proposta_nunca_passa_do_teto_da_faixa() -> None:
    assert curva.proposta_de_zona_morta(80.0) == curva.FAIXA_DA_ZONA_MORTA[1]


def test_sem_amostra_nao_ha_medida_nem_proposta() -> None:
    assert curva.desvio_do_repouso([]) is None
    assert curva.proposta_de_zona_morta(None) is None


def test_o_toque_solto_no_meio_do_repouso_nao_contamina_a_medida() -> None:
    amostras = _repouso_a(1, 100) + [(255, 128)] * 3
    desvio = curva.desvio_do_repouso(amostras)
    assert desvio is not None and desvio < curva.LIMIAR_DO_DESVIO


def test_a_proposta_cobre_o_repouso_quando_aplicada_como_zona_morta() -> None:
    amostras = _repouso_a(7)
    zona = curva.proposta_de_zona_morta(curva.desvio_do_repouso(amostras))
    assert zona is not None
    moldada = curva.Curva(zona_interna=zona / 100.0)
    assert {curva.moldar(moldada, x, y) for x, y in amostras} == {(curva.CENTRO, curva.CENTRO)}


def test_o_curso_do_gatilho_e_o_maior_valor_visto() -> None:
    assert curva.curso_do_gatilho([]) == 0
    assert curva.curso_do_gatilho([0, 40, 200, 90]) == 200
    assert curva.curso_do_gatilho([0, 300]) == curva.GATILHO_NO_FIM


def test_os_botoes_vistos_contam_so_os_do_teste() -> None:
    vistos, total = curva.botoes_vistos([{"cross", "l1"}, {"cross"}, {"touchpad", "ps"}])
    assert (vistos, total) == (3, len(curva.BOTOES_DO_TESTE)) and total == 17


@pytest.mark.parametrize("lida", [LIMITE_DA_VIBRACAO_V2, LIMITE_DA_VIBRACAO_V2 + 1, 0x0300])
def test_firmware_no_limite_ou_acima_nao_aconselha(lida: int) -> None:
    assert conselho_do_firmware(lida, edge=False) is None


@pytest.mark.parametrize("lida", [LIMITE_DA_VIBRACAO_V2 - 1, 0x0100])
def test_firmware_abaixo_do_limite_mostra_o_conselho(lida: int) -> None:
    conselho = conselho_do_firmware(lida, edge=False)
    assert conselho is not None
    assert f"0x{lida:04x}" in conselho and "PS5" in conselho and "nunca atualiza" in conselho


def test_o_edge_e_a_versao_nao_lida_nunca_aconselham() -> None:
    assert conselho_do_firmware(0x0001, edge=True) is None
    assert conselho_do_firmware(None, edge=False) is None


def test_o_doctor_diz_o_mesmo_conselho_do_teste() -> None:
    antigo = LIMITE_DA_VIBRACAO_V2 - 1
    linhas = _linhas_do_firmware(
        [{"connected": True, "numero": 1, "transport": "usb", "firmware": antigo}])
    conselho = conselho_do_firmware(antigo, edge=False)
    assert linhas == [("[WARN]", f"controle 1 (cabo): {conselho}")]
    novo = _linhas_do_firmware(
        [{"connected": True, "numero": 2, "transport": "bt", "firmware": LIMITE_DA_VIBRACAO_V2}])
    assert novo[0][0] == "[ OK ]"
