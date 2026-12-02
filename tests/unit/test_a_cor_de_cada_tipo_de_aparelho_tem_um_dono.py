"""A cor de cada tipo de aparelho mora numa tabela só (`dados_do_mapa.COR_NA_REGUA`/`COR_NA_SALA`).
"""
from __future__ import annotations

import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))

MOCKUP = RAIZ / "mockup"


def test_cada_tipo_de_aparelho_tem_uma_cor_so_e_a_tela_a_publica() -> None:
    from hefesto_dualsense4unix.interface import dados_do_mapa as dados
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08

    fonte_a08 = pathlib.Path(a08.__file__).read_text(encoding="utf-8")
    assert "TIPO_ACESSORIO = _dados_do_mapa.TIPO_DO_ACESSORIO" in fonte_a08, (
        "o tipo do acessório digitado de novo")
    assert a08.TIPO_ACESSORIO == dados.TIPO_DO_ACESSORIO
    desenho = (MOCKUP / "08-conexoes.html").read_text(encoding="utf-8")
    for tipo, cor in dados.COR_NA_REGUA.items():
        assert f"--c-{tipo}:{cor}" in desenho, f"--c-{tipo} não é a cor do dono"
    for tipo, cor in dados.COR_NA_SALA.items():
        assert f"--sala-{tipo}:{cor}" in desenho, f"--sala-{tipo} não é a cor do dono"
    for declarado, cor in dados.COR_POR_TIPO_DECLARADO.items():
        assert cor == dados.COR_NA_REGUA[dados.TIPO_DA_REGUA_DO_DECLARADO[declarado]], declarado


def test_a_tabela_morta_da_faixa_no_mapa_nao_volta() -> None:
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08

    assert not hasattr(a08, "PADRAO_DA_FAIXA_NO_MAPA")
    assert not hasattr(a08, "COR_DA_FAIXA_NO_MAPA")
