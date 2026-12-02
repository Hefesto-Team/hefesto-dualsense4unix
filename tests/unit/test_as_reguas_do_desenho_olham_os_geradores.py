"""A régua da identidade olha os geradores e a catraca do hex da paleta digitado não sobe.
"""
from __future__ import annotations

import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "scripts"))

MOCKUP = RAIZ / "mockup"


def test_a_regua_da_identidade_olha_os_geradores_e_morde(tmp_path: pathlib.Path) -> None:
    import check_identidade_vem_de_cima as identidade

    nomes = identidade.nomes_de_colorway()
    for gerador in identidade.geradores():
        assert identidade.congelados_no_gerador(gerador, nomes) == [], gerador.name
    sujo = tmp_path / "abaXX.py"
    sujo.write_text('"""Docstring com Cosmic Red não conta."""\nMESA = ("Cosmic Red", "White")\n',
                    encoding="utf-8")
    achados = identidade.congelados_no_gerador(sujo, nomes)
    assert [a[0] for a in achados] == [2]
    assert identidade.DONO_DA_MESA == "monta.py"


def test_a_catraca_do_hex_da_paleta_morde_um_hex_digitado(tmp_path: pathlib.Path) -> None:
    import check_hex_da_paleta_digitado as catraca

    pasta = tmp_path / catraca.INTERFACE
    (pasta / "pacotes").mkdir(parents=True)
    (tmp_path / catraca.TOPO).write_text(":root{ --cyan:#8be9fd; --x:#123456; }", encoding="utf-8")
    (pasta / "aba99.py").write_text(
        '"""#8be9fd"""\nC = "color:#8BE9FD;#abcdef"\n', encoding="utf-8")
    censo = catraca.censo_do_hex(tmp_path)
    assert censo.por_item == {"aba99.py": 1}
    real = catraca.censo_do_hex(RAIZ)
    piso = catraca.Catraca(RAIZ / catraca.CADERNO, catraca.MEDIDAS, RAIZ).ler_piso(catraca.NOME)
    assert real.numero <= piso.numero, "o hex da paleta digitado subiu: use o token do topo"
