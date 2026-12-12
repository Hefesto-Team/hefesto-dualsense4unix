#!/usr/bin/env python3
from __future__ import annotations

import pathlib
import sys

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))


UNIQ_CABO = "aa:bb:cc:00:00:01"
UNIQ_RADIO = "aa:bb:cc:00:00:02"

CABO = {
    "uniq": UNIQ_CABO, "transport": "usb", "battery_pct": 95, "player_slot": 1,
    "vpad_backend": "uhid",
    "inputs": {
        "buttons": ["cross", "r1"], "l2_raw": 200, "r2_raw": 12,
        "lx": 125, "ly": 121, "rx": 128, "ry": 125,
        "gyro": {"x": -0.24, "y": -412.0, "z": 0.0},
        "accel": {"x": 0.116, "y": 0.948, "z": 0.204},
    },
}
SEM_LEITURA = {
    "uniq": UNIQ_RADIO, "transport": "bt", "battery_pct": 15, "player_slot": 2,
    "vpad_backend": "uhid",
}


GLIFOS = [
    "cross", "circle", "square", "triangle",
    "dpad_up", "dpad_down", "dpad_left", "dpad_right",
    "l1", "r1", "l2", "r2",
    "share", "options", "ps", "touchpad",
]
EIXOS = [
    f"{fam}-{e}{suf}"
    for fam in ("giro", "accel")
    for e in ("x", "y", "z")
    for suf in ("", "-neg", "-pos", "-cor")
]


@pytest.fixture(scope="module")
def a02():
    from pacotes import a02_controles

    return a02_controles


def test_os_glifos_acendem_os_apertados_e_apagam_o_resto(a02):
    v = a02.leitura_viva(CABO)
    acesos = {n for n in GLIFOS if v[f"glifo-{n}"]}
    assert acesos == {"cross", "r1", "l2"}


def test_o_limiar_de_l2_e_o_do_produto_e_nao_um_maior_que_zero(a02):
    from hefesto_dualsense4unix.core.ativacao_de_botao import LIMIAR_DO_GATILHO

    entrada = {"inputs": {"buttons": [], "l2_raw": LIMIAR_DO_GATILHO - 1}}
    assert a02.leitura_viva(entrada)["glifo-l2"] == ""
    entrada["inputs"]["l2_raw"] = LIMIAR_DO_GATILHO
    assert a02.leitura_viva(entrada)["glifo-l2"]


def test_o_share_acende_com_o_nome_que_o_daemon_publica(a02):
    v = a02.leitura_viva({"inputs": {"buttons": ["create"]}})
    assert v["glifo-share"], "o glifo do `share` fica morto sem o remendo do nome"


def test_os_gatilhos_dizem_a_frase_da_gtk_e_a_barra_acompanha(a02):
    v = a02.leitura_viva(CABO)
    assert v["l2-num"] == "200 / 255"
    assert v["r2-num"] == "12 / 255"
    assert v["l2-barra"] == 200 * 100 // 255
    assert v["r2-barra"] == 12 * 100 // 255


def test_os_analogicos_usam_a_frase_do_produto(a02):
    from hefesto_dualsense4unix.interface.cartao_do_controle import _markup_xy

    v = a02.leitura_viva(CABO)
    assert v["xy-l"] == _markup_xy(125, 121).replace("\n", "<br>")
    assert v["xy-r"] == _markup_xy(128, 125).replace("\n", "<br>")


def test_o_zero_do_analogico_e_o_extremo_e_nao_o_centro(a02):
    v = a02.leitura_viva({"inputs": {"lx": 0, "ly": 0}})
    assert v["xy-l"].startswith("X:  0"), v["xy-l"]


def test_os_sensores_usam_a_grafia_de_largura_fixa_da_gtk(a02):
    from hefesto_dualsense4unix.interface.sensores import texto_eixo, texto_eixo_g

    v = a02.leitura_viva(CABO)
    assert v["giro-y"] == texto_eixo(-412.0)
    assert v["accel-y"] == texto_eixo_g(0.948)


def test_a_barra_negativa_cresce_para_a_esquerda_e_a_positiva_para_a_direita(a02):
    v = a02.leitura_viva(CABO)
    assert float(v["giro-y-neg"]) > 0 and v["giro-y-pos"] == "0"
    assert v["accel-y-neg"] == "0" and float(v["accel-y-pos"]) > 0


def test_a_cor_da_barra_sai_do_dono_e_nao_daqui(a02):
    import mesa_viva

    v = a02.leitura_viva(CABO)
    assert v["giro-y-cor"] == "var(--red)"
    assert v["accel-y-cor"] == "var(--green)"
    assert v["giro-z-cor"] == mesa_viva._barra_bipolar(0.0, 500.0)["background"]


def test_sem_leitor_tudo_volta_ao_repouso_e_nao_ao_desenho(a02):
    v = a02.leitura_viva(SEM_LEITURA)
    assert not [n for n in GLIFOS if v[f"glifo-{n}"]], "um glifo ficou aceso sem leitor"
    assert v["l2-num"] == "0 / 255" and v["l2-barra"] == 0
    assert v["r2-num"] == "0 / 255" and v["r2-barra"] == 0
    assert v["xy-l"].endswith("Y:128") and v["xy-r"].endswith("Y:128")
    for campo in EIXOS:
        if campo.endswith(("-neg", "-pos")):
            assert v[campo] == "0", f"{campo} afirma uma barra sem leitura"
        elif not campo.endswith("-cor"):
            assert v[campo] == "—", f"{campo} mostra número sem leitura"


def test_o_sensor_ausente_e_diferente_do_sensor_em_zero(a02):
    ausente = a02.leitura_viva({"inputs": {"buttons": []}})
    em_zero = a02.leitura_viva({"inputs": {"gyro": {"x": 0.0, "y": 0.0, "z": 0.0}}})
    assert ausente["giro-x"] == "—"
    assert em_zero["giro-x"].strip() == "+0.0"


def test_a_ancora_do_plastico_acha_os_chips_da_fita_de_hoje():
    import aba02
    from monta import fita

    clicavel = aba02.fita_clicavel(fita(ativo="p1"))
    achados = aba02.CHIP_COM_COR.findall(clicavel)
    assert len(achados) == len(aba02.CONECTADOS), (
        f"a âncora do plástico achou {len(achados)} chip(s) na fita de hoje")
