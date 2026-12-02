"""A palavra de prosa do transporte tem UM dono: `core/controller` (01/12/2026).

«cabo» e «rádio» com acento; o `CABO` da linha de identidade e o `radio` sem acento de prosa
saíram. A sigla curta da contagem («USB», «BT») segue com a dona da frase, por decisão de produto.
"""

from __future__ import annotations

import pytest


@pytest.mark.parametrize(
    ("entrada", "palavra", "chave"),
    [
        ("usb", "cabo", "cabo"),
        ("cabo", "cabo", "cabo"),
        ("CABO", "cabo", "cabo"),
        ("bt", "rádio", "radio"),
        ("radio", "rádio", "radio"),
        ("rádio", "rádio", "radio"),
        ("Bluetooth", "rádio", "radio"),
    ],
)
def test_a_palavra_do_transporte_vem_do_core(entrada: str, palavra: str, chave: str) -> None:
    from hefesto_dualsense4unix.core import controller

    assert controller.palavra_do_transporte(entrada) == palavra
    assert controller.chave_da_conexao_no_ipc(entrada) == chave


def test_o_transporte_que_ninguem_leu_nao_vira_palavra() -> None:
    from hefesto_dualsense4unix.core import controller

    for vazio in (None, "", "   ", "algo-novo"):
        assert controller.palavra_do_transporte(vazio) is None
        assert controller.chave_da_conexao_no_ipc(vazio) is None


def test_o_doctor_o_estado_e_a_tela_falam_a_palavra_do_dono() -> None:
    from hefesto_dualsense4unix.cli import cmd_doctor
    from hefesto_dualsense4unix.core import controller
    from hefesto_dualsense4unix.interface.conexoes import Controle

    assert cmd_doctor.palavra_do_transporte is controller.palavra_do_transporte
    assert Controle("u", 1, "cabo", 50).nome.endswith("USB")
    assert "CABO" not in Controle("u", 1, "cabo", 50).nome
    assert Controle("u", 1, "cabo", 50).pelo_radio is False
    assert Controle("u", 1, "bt", 50).pelo_radio is True
