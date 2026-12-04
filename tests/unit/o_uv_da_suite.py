"""O `uv` da suíte: o do interpretador que roda os testes e, na falta dele, o do PATH.

Não é arquivo de teste. O CI instala o `.[dev]` numa venv cujo `bin` fica fora do PATH: quem
procura o `uv` só no PATH não acha o que o pip pôs ali, e o teste de pacote pula calado. A sonda
`sem-uv` do `scripts/check_pulos_esperados.py` usa a mesma regra.
"""

from __future__ import annotations

import importlib.util
import shutil
import sys


def o_uv_da_suite() -> list[str] | None:
    """O comando do `uv`, ou `None` quando não há nenhum."""
    if importlib.util.find_spec("uv") is not None:
        return [sys.executable, "-m", "uv"]
    no_path = shutil.which("uv")
    return [no_path] if no_path else None
