"""As ``fontes`` do leitor têm teto próprio, e não o dos ``atalhos`` e dos ``comandos``.

Sprint O-LEITOR-DO-LUTRIS-ACHA-O-PROTON-DE-TODO-JOGO-01 (lado do Hefesto).

Medido em 29/11/2026, em ``censo_dos_lancadores._fontes_do_leitor``: as ``fontes`` do leitor
dividiam com os ``atalhos`` e os ``comandos`` o mesmo teto de 16 itens (``_MAXIMO_DE_AGULHAS``), e a
extensão do Lutris já declarava 16: para a caixa enxergar as pastas dos Proton (``runners/wine`` e
``compatibilitytools.d``) e o jogo manter a janela, faltava lugar para as fontes.

A cura: ``FONTES_MAXIMAS_DO_LEITOR`` (32) para o leitor, e ``FONTES_MAXIMAS_DO_FIXADOR`` (16) para o
fixador, que escreve e mostra cada fonte no «sim».

MORDIDA (29/11/2026, executada sobre a cura e devolvida): ``_fontes_do_leitor`` com o teto dos
``atalhos`` (``_MAXIMO_DE_AGULHAS``) de volta reprova
``test_o_manifesto_com_dezesseis_atalhos_e_vinte_fontes_passa`` e
``test_o_manifesto_do_lutris_passa``.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

LUTRIS = Path("/mnt/Apate/Desenvolvimento/hefesto-mod-lutris/hefesto-mod.json")


def _bloco(fontes: list[str], *, atalhos: int = 1,
           fixador: list[str] | None = None) -> dict[str, object]:
    bloco: dict[str, object] = {
        "rotulo": "Emu",
        "atalhos": [f"org.exemplo.Emu{n}" for n in range(atalhos)],
        "comandos": [f"emu{n}" for n in range(16)],
        "leitor": {"executar": ["python3", "-I", "leitor.py"], "prazo_s": 5, "fontes": fontes},
    }
    if fixador is not None:
        bloco["fixador"] = {"executar": ["python3", "-I", "fixar.py"], "prazo_s": 5,
                            "fontes": fixador}
    return bloco


def _pastas(n: int) -> list[str]:
    return [f".config/emu/pasta{i}" for i in range(n)]


def test_o_teto_das_fontes_nao_e_o_dos_atalhos() -> None:
    """D-2911-O-TETO-DAS-FONTES-DO-LEITOR-E-PROPRIO."""
    assert censo.FONTES_MAXIMAS_DO_LEITOR > censo._MAXIMO_DE_AGULHAS
    assert censo.FONTES_MAXIMAS_DO_FIXADOR == censo._MAXIMO_DE_AGULHAS


def test_o_manifesto_com_dezesseis_atalhos_e_vinte_fontes_passa(tmp_path: Path) -> None:
    bloco = censo.lancador_da_modificacao("emu", _bloco(_pastas(20), atalhos=16), tmp_path)
    assert bloco.leitor is not None and len(bloco.leitor.fontes) == 20
    assert len(bloco.atalhos) == 16 and len(bloco.comandos) == 16


def test_as_fontes_vao_ate_o_teto_e_o_resto_recusa(tmp_path: Path) -> None:
    censo.lancador_da_modificacao("emu", _bloco(_pastas(censo.FONTES_MAXIMAS_DO_LEITOR)), tmp_path)
    with pytest.raises(ValueError, match=r"passa de 32 itens"):
        censo.lancador_da_modificacao(
            "emu", _bloco(_pastas(censo.FONTES_MAXIMAS_DO_LEITOR + 1)), tmp_path)


def test_o_teto_dos_atalhos_segue_em_dezesseis(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match=r"«atalhos» passa de 16 itens"):
        censo.lancador_da_modificacao("emu", _bloco(_pastas(2), atalhos=17), tmp_path)


def test_o_fixador_que_escreve_segue_em_dezesseis(tmp_path: Path) -> None:
    censo.lancador_da_modificacao("emu", _bloco(_pastas(2), fixador=_pastas(16)), tmp_path)
    with pytest.raises(ValueError, match=r"«fixador.fontes» passa de 16 itens"):
        censo.lancador_da_modificacao("emu", _bloco(_pastas(2), fixador=_pastas(17)), tmp_path)


def test_a_fonte_que_executa_segue_recusada_acima_de_dezesseis(tmp_path: Path) -> None:
    fontes = [*_pastas(19), ".bashrc"]
    with pytest.raises(ValueError, match=r"fora da pasta de um lançador"):
        censo.lancador_da_modificacao("emu", _bloco(fontes), tmp_path)


@pytest.mark.skipif(not LUTRIS.is_file(), reason="a extensão do Lutris não está nesta máquina")
def test_o_manifesto_do_lutris_passa(tmp_path: Path) -> None:
    manifesto = json.loads(LUTRIS.read_text(encoding="utf-8"))
    bloco = censo.lancador_da_modificacao("lutris", manifesto["lancador"], tmp_path)
    assert bloco.leitor is not None
    assert 16 < len(bloco.leitor.fontes) <= censo.FONTES_MAXIMAS_DO_LEITOR
    assert ".local/share/lutris/runners/wine" in bloco.leitor.fontes
    assert ".local/share/Steam/compatibilitytools.d" in bloco.leitor.fontes
