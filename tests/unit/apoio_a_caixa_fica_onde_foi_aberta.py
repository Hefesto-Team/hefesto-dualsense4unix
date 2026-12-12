from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from tests.unit.radio_de_mentira import QUARTO, SALA, VARANDA
from tests.unit.apoio_o_conectar_pareia_no_adaptador_escolhido import (
    preparar_a_tela,
    preparar_o_diario,
)

CHIP = re.compile(r'<button class="op" aria-pressed="(true|false)"[^>]*'
                  r'data-gesto="escolher-adaptador" data-alvo="([0-9A-F]{12})"')
TRES = (SALA, QUARTO, VARANDA)
PARES = [(busca, do_usuario) for busca in TRES for do_usuario in TRES if busca != do_usuario]


@pytest.fixture()
def diario(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return preparar_o_diario(tmp_path, monkeypatch)


@pytest.fixture()
def a08(monkeypatch: pytest.MonkeyPatch) -> Any:
    return preparar_a_tela(monkeypatch)


CARTAO = re.compile(r'<div class="lugar[" ]')


def _cartao(sala: str, lid: str) -> str:
    comecos = [m.start() for m in CARTAO.finditer(sala)]
    inicio = max(c for c in comecos if c < sala.index(f'data-id="{lid}"'))
    fim = next((c for c in comecos if c > inicio), len(sala))
    return sala[inicio:fim]


