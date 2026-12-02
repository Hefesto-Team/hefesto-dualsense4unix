"""Os quatro controles de exemplo do desenho são os da `monta.MESA`, com o plástico do CSV."""
from __future__ import annotations

import pathlib
import re
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))

MOCKUP = RAIZ / "mockup"


def test_os_quatro_controles_de_exemplo_sao_os_da_mesa_em_toda_a_parte() -> None:
    from hefesto_dualsense4unix.interface import janela_do_imersao, monta
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08

    nomes = tuple(c["nome"] for c in monta.MESA)
    assert nomes == janela_do_imersao.PLASTICOS
    desenho = (MOCKUP / "08-conexoes.html").read_text(encoding="utf-8")
    assert "#b5232e" not in desenho, "o Cosmic Red digitado voltou: o dono é o CSV das cores"
    radio = (MOCKUP / "mapa-do-radio.html").read_text(encoding="utf-8")
    for c in monta.MESA:
        achado = rf"^aparelho,P{c['jogador']},[^,]*,controle,(#[0-9a-f]{{6}}),.*?,([^,]*),mic"
        linha = re.search(achado, radio, re.M)
        assert linha, f"o mapa do rádio perdeu o P{c['jogador']}"
        assert linha.group(2) == c["nome"]
        assert linha.group(1) == a08._hex_do_plastico(c["cor"])
