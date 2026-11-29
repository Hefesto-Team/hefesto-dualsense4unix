"""O modo lote da suíte conta as falhas: o resumo do pytest traz o que o relato procura."""
from __future__ import annotations

import pathlib
import re

RAIZ = pathlib.Path(__file__).resolve().parents[2]
SUITE = RAIZ / "scripts" / "rodar-a-suite.sh"


def test_toda_chamada_do_pytest_no_lote_resume_as_falhas_e_os_erros() -> None:
    """O relato acha as falhas pelas linhas FAILED e ERROR; sem f e E no -r, as falhas somem."""
    texto = SUITE.read_text(encoding="utf-8")
    assert re.search(r'grep -ho "\^FAILED \[\^ \]\*\\\|\^ERROR', texto)
    chamadas = [ln for ln in texto.splitlines() if "-m pytest" in ln and re.search(r"\s-r\w+", ln)]
    assert chamadas
    for ln in chamadas:
        letras = re.search(r"\s-r(\w+)", ln).group(1)
        assert "f" in letras and "E" in letras, ln.strip()
