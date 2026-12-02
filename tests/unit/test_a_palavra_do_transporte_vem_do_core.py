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


def test_a_cor_do_plastico_le_a_palavra_do_core() -> None:
    from hefesto_dualsense4unix.core import controller
    from hefesto_dualsense4unix.integrations import cor_do_plastico

    assert controller.palavra_do_transporte("usb") == cor_do_plastico.CABO
    assert controller.palavra_do_transporte("bt") == cor_do_plastico.RADIO


def test_o_registro_reprova_a_constante_que_repete_a_palavra() -> None:
    import csv
    import re
    from pathlib import Path

    registro = Path(__file__).resolve().parents[2] / "docs/data/donos.csv"
    with registro.open(encoding="utf-8", newline="") as arq:
        linha = next(x for x in csv.DictReader(arq)
                     if x["conceito"] == "texto.palavra_do_transporte")
    casa = re.compile(linha["padrao_de_copia"])
    for copia in ('CABO = "cabo"', 'RADIO = "rádio"', "RADIO: Final = 'radio'"):
        assert casa.search(copia), copia
    for outro in ('ICONE_RADIO = "radio"', 'POR_CABO = "cabo"',
                  'CABO = PALAVRA_DO_TRANSPORTE["usb"]'):
        assert not casa.search(outro), outro
