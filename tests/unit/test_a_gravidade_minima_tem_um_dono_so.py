"""A gravidade mínima do acelerômetro é UMA: a mira por giro e a luz de inclinação cortam juntas.

Decisão por delegação de 01/12/2026, a validar: `efeitos_de_luz` (0,3 g, de 22/10) e
`roteador_de_movimento` (0,2 g, de 29/09) tinham o mesmo nome e a mesma grandeza com valores
diferentes, e nenhum registro dizia que a diferença era de propósito. O dono é
`roteador_de_movimento`, a 0,2 g; a luz lê dele.

MORDIDA: devolver `GRAVIDADE_MINIMA_G = 0.3` a `efeitos_de_luz` reprova as três.
"""
from __future__ import annotations

import ast
import pathlib

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
SRC = RAIZ / "src" / "hefesto_dualsense4unix"
BRANCO = (255, 255, 255)


def test_a_luz_le_o_corte_do_roteador() -> None:
    from hefesto_dualsense4unix.core import roteador_de_movimento as roteador
    from hefesto_dualsense4unix.profiles import efeitos_de_luz as luz

    assert roteador.GRAVIDADE_MINIMA_G == 0.2
    assert luz.GRAVIDADE_MINIMA_G is roteador.GRAVIDADE_MINIMA_G


@pytest.mark.parametrize("mod", [0.15, 0.19, 0.21, 0.25, 0.29, 0.31, 1.0])
def test_a_luz_e_a_mira_cortam_no_mesmo_ponto(mod: float) -> None:
    from hefesto_dualsense4unix.core.roteador_de_movimento import (
        GRAVIDADE_MINIMA_G,
        _unitario,
    )
    from hefesto_dualsense4unix.profiles.efeitos_de_luz import Entrada, Inclinacao

    lado = mod / 2 ** 0.5
    vetor = (lado, 0.0, lado)
    cor = Inclinacao(10).andar(Entrada(gravidade=vetor), 1.0)
    leu_a_luz = cor != BRANCO
    leu_a_mira = _unitario(vetor) is not None
    assert leu_a_luz is leu_a_mira is (mod >= GRAVIDADE_MINIMA_G)


def test_o_nome_so_e_definido_no_dono() -> None:
    fora = []
    for arquivo in sorted(SRC.rglob("*.py")):
        if arquivo == SRC / "core" / "roteador_de_movimento.py":
            continue
        for no in ast.parse(arquivo.read_text(encoding="utf-8")).body:
            alvos = no.targets if isinstance(no, ast.Assign) else (
                [no.target] if isinstance(no, ast.AnnAssign) else [])
            fora += [f"{arquivo.relative_to(RAIZ)}:{no.lineno}" for alvo in alvos
                     if isinstance(alvo, ast.Name) and alvo.id == "GRAVIDADE_MINIMA_G"]
    assert fora == [], fora
