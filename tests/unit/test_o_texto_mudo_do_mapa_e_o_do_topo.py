"""O `--texto-mudo` e o `--comment` do Mapa e da calibragem são os do topo, com 4,5:1."""
from __future__ import annotations

import pathlib
import re
import sys

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))

MOCKUP = RAIZ / "mockup"


def _luz(hexa: str) -> float:
    hexa = hexa.lstrip("#")
    canais = []
    for i in (0, 2, 4):
        c = int(hexa[i:i + 2], 16) / 255
        canais.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * canais[0] + 0.7152 * canais[1] + 0.0722 * canais[2]


def _contraste(a: str, b: str) -> float:
    x, y = sorted((_luz(a), _luz(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def _token(arquivo: str, nome: str) -> str:
    texto = (MOCKUP / arquivo).read_text(encoding="utf-8")
    achado = re.search(rf"--{nome}:\s*([^;]+);", texto)
    assert achado, f"{arquivo} não declara --{nome}"
    return achado.group(1).strip()


@pytest.mark.parametrize("arquivo", ["mapa-do-controle.html", "calibrar-sensores.html"])
@pytest.mark.parametrize("nome", ["texto-mudo", "comment"])
def test_o_mapa_e_a_calibragem_leem_o_texto_mudo_do_topo(arquivo: str, nome: str) -> None:
    from hefesto_dualsense4unix.interface.tokens_do_topo import token_do_topo

    assert _token(arquivo, nome) == token_do_topo(nome)


@pytest.mark.parametrize("nome", ["texto-mudo", "comment"])
def test_o_texto_mudo_do_mapa_passa_de_4_5_por_1(nome: str) -> None:
    mudo = _token("mapa-do-controle.html", nome)
    fundo = _token("mapa-do-controle.html", "app-bg")
    assert _contraste(mudo, fundo) >= 4.5, f"--{nome} {mudo} contra {fundo}"
