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
    from types import SimpleNamespace

    from hefesto_dualsense4unix.daemon.subsystems.chegada import nota_da_unidade
    from hefesto_dualsense4unix.integrations.cor_do_plastico import TABELA, cor_do_nome
    from hefesto_dualsense4unix.profiles.formas_de_haptica import NOTAS_DA_ASSINATURA

    texto = (RAIZ / "docs/data/cores-do-dualsense.csv").read_text(encoding="utf-8")
    linhas = [ln for ln in texto.splitlines() if ln.strip() and not ln.startswith("#")]
    com_nota = {r["id"]: int(r["nota_hz"]) for r in csv.DictReader(linhas) if r["nota_hz"].strip()}
    assert com_nota == {
        "starlight-blue": 150, "white": 165, "cosmic-red": 180, "galactic-purple": 195}
    assert {c.id: c.nota_hz for c in TABELA.values() if c.nota_hz} == com_nota
    assert set(com_nota.values()) <= set(NOTAS_DA_ASSINATURA), "uma nota sem forma de háptica"

    def daemon_com(cor: object) -> SimpleNamespace:
        return SimpleNamespace(identity_registry=SimpleNamespace(
            identidade_de_fabrica=lambda uniq: SimpleNamespace(cor=cor)))

    assert nota_da_unidade(daemon_com(cor_do_nome("Cosmic Red")), "u") == 180
    assert nota_da_unidade(daemon_com(cor_do_nome("Nova Pink")), "u") is None
