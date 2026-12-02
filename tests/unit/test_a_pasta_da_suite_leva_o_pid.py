"""A pasta de saída da suíte leva o PID: duas chamadas no mesmo segundo não colidem.

O padrão era `/tmp/suite-HHMMSS`, e as três chamadas do lote do varre caíam no mesmo segundo.
A prova executa a linha do `SAIDA` do `scripts/rodar-a-suite.sh` em dois processos e confere
que os nomes diferem.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
SUITE = RAIZ / "scripts" / "rodar-a-suite.sh"


def _linha_do_saida(texto: str) -> str:
    achadas = [ln for ln in texto.splitlines() if ln.startswith("SAIDA=")]
    assert len(achadas) == 1, achadas
    return achadas[0]


def _saida_de_um_processo(linha: str) -> str:
    r = subprocess.run(
        ["bash", "-c", f'unset SAIDA; {linha}; printf %s "$SAIDA"'],
        capture_output=True,
        text=True,
        check=True,
    )
    return r.stdout


def test_duas_chamadas_no_mesmo_segundo_nao_dividem_a_pasta() -> None:
    linha = _linha_do_saida(SUITE.read_text(encoding="utf-8"))
    a, b = _saida_de_um_processo(linha), _saida_de_um_processo(linha)
    assert re.fullmatch(r"/tmp/suite-\d{6}-\d+", a), a
    assert a != b

