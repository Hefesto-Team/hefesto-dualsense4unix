"""A máscara pega o endereço na forma do UPower (A-MASCARA-PEGA-O-ENDERECO-NA-FORMA-DO-UPOWER-01).

O caminho de objeto do UPower liga os seis octetos por ``o``: ``battery_`` e o endereço. A forma
entra na segunda camada do ``formas_do_endereco`` (a que roda sempre, com ou sem conhecidos), com
a máscara da casa nos octetos 4 e 5. O endereço é forjado (faixa ``aa:bb:cc``) e montado por
``join``, para o arquivo não carregar a forma pronta.

MORDIDA: tirar o ``_DO_UPOWER.sub`` do ``_pela_forma`` reprova os testes da forma.
"""
from __future__ import annotations

import pytest

from hefesto_dualsense4unix.core.formas_do_endereco import mascarar

OCTETOS = ["aa", "bb", "cc", "11", "22", "33"]
MASCARADOS = ["aa", "bb", "cc", "00", "00", "33"]


def _no_upower(octetos: list[str], prefixo: str = "battery_") -> str:
    return prefixo + "o".join(octetos)


def test_o_endereco_na_forma_do_upower_sai_mascarado() -> None:
    caminho = "/org/freedesktop/UPower/devices/" + _no_upower(OCTETOS, "ps_controller_battery_")
    saida = mascarar(caminho)
    assert saida == "/org/freedesktop/UPower/devices/" + _no_upower(
        MASCARADOS, "ps_controller_battery_"
    )
    assert "11o22" not in saida


def test_com_o_endereco_nos_conhecidos_tambem_sai_mascarado() -> None:
    texto = f"item {_no_upower(OCTETOS)} fim"
    assert mascarar(texto, ["aa:bb:cc:11:22:33"]) == f"item {_no_upower(MASCARADOS)} fim"


def test_a_grafia_dos_octetos_se_preserva() -> None:
    maiusculos = [o.upper() for o in OCTETOS]
    saida = mascarar(_no_upower(maiusculos, "BATTERY_"))
    assert saida == _no_upower([o.upper() for o in MASCARADOS], "BATTERY_")


def test_as_outras_formas_na_mesma_linha_seguem_mascaradas() -> None:
    texto = f"{_no_upower(OCTETOS)} | dev_AA_BB_CC_11_22_33 | aabbcc112233"
    saida = mascarar(texto)
    assert "11o22" not in saida
    assert "11_22" not in saida
    assert "112233" not in saida


@pytest.mark.parametrize(
    "texto",
    [
        "battery_monitor_oo_foo",
        "battery_low",
        "battery_" + "o".join(OCTETOS[:5]),
        "battery_booboo_boo_boo",
        "ps_controller_battery_level",
    ],
)
def test_battery_com_palavra_comum_nao_muda(texto: str) -> None:
    assert mascarar(texto) == texto


def test_sem_o_prefixo_battery_a_forma_nao_vale() -> None:
    texto = "o".join(OCTETOS)
    assert mascarar(texto) == texto
