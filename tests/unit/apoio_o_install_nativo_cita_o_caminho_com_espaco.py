from __future__ import annotations

from pathlib import Path



RAIZ = Path(__file__).resolve().parents[2]
INSTALL = RAIZ / "install.sh"


def funcoes_das_units() -> str:
    texto = INSTALL.read_text(encoding="utf-8")
    inicio = texto.index("_palavras_para_a_unit() {\n")
    return texto[inicio:texto.index("instalar_a_partida() {\n", inicio)]


