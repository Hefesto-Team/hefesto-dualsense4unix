"""A nota do Toque da Chegada de cada plástico é a coluna `nota_hz` do `cores-do-dualsense.csv`.
"""
from __future__ import annotations

import csv
import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))

MOCKUP = RAIZ / "mockup"


def test_a_nota_do_toque_da_chegada_e_a_coluna_do_csv_das_cores() -> None:
    from hefesto_dualsense4unix.daemon.subsystems.chegada import NOTA_DA_COR
    from hefesto_dualsense4unix.profiles.formas_de_haptica import NOTAS_DA_ASSINATURA

    assert NOTA_DA_COR == {
        "starlight-blue": 150, "white": 165, "cosmic-red": 180, "galactic-purple": 195}
    texto = (RAIZ / "docs/data/cores-do-dualsense.csv").read_text(encoding="utf-8")
    linhas = [ln for ln in texto.splitlines() if ln.strip() and not ln.startswith("#")]
    com_nota = {r["id"]: int(r["nota_hz"]) for r in csv.DictReader(linhas) if r["nota_hz"].strip()}
    assert com_nota == NOTA_DA_COR
    assert set(com_nota.values()) <= set(NOTAS_DA_ASSINATURA), "uma nota sem forma de háptica"
