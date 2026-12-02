"""O campo «Nome da entrada» do desenho da 08 aceita o que o produto grava (o teto do dono)."""
from __future__ import annotations

import pathlib
import re
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))

MOCKUP = RAIZ / "mockup"


def test_o_campo_do_nome_da_entrada_aceita_o_que_o_produto_grava() -> None:
    from hefesto_dualsense4unix.utils.rotulo_da_entrada import MAXIMO_DO_NOME_DA_ENTRADA

    desenho = (MOCKUP / "08-conexoes.html").read_text(encoding="utf-8")
    achados = re.findall(r'data-linha="nome" maxlength="(\d+)"', desenho)
    assert achados, "o campo «Nome da entrada» saiu do desenho da 08"
    assert set(achados) == {str(MAXIMO_DO_NOME_DA_ENTRADA)}
