"""O desenho e as cores têm um dono cada: a cópia digitada fora do dono é defeito.

Cada linha `desenho-*` de `docs/data/donos.csv` nomeia o dono e o padrão da cópia; o portão
`check_donos_do_desenho_e_das_cores.py` reprova o padrão em qualquer lugar do código fora do dono.
"""
from __future__ import annotations

import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "scripts"))

MOCKUP = RAIZ / "mockup"

import check_donos_do_desenho_e_das_cores as portao


def test_a_copia_digitada_nao_volta_ao_codigo() -> None:
    assert portao.copias_fora_do_dono() == []


def test_o_portao_dos_donos_morde_uma_copia_digitada(tmp_path: pathlib.Path) -> None:
    (tmp_path / "docs/data").mkdir(parents=True)
    (tmp_path / "src").mkdir()
    (tmp_path / "docs/data/donos.csv").write_text(
        'conceito,dono,padrao_de_copia\ndesenho-x,src/dono.py:X,"maxlength=""[0-9]+"""\n',
        encoding="utf-8")
    (tmp_path / "src/dono.py").write_text("X = 1\n", encoding="utf-8")
    (tmp_path / "src/outro.py").write_text('T = \'maxlength="32"\'\n', encoding="utf-8")
    assert portao.copias_fora_do_dono(tmp_path) == [
        "desenho-x: cópia em src/outro.py:1 (dono src/dono.py:X)"]
