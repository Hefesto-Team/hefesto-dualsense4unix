from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix"

TETO_DOS_QUE_PASSAM_DE_2000 = 29
TETO_DOS_QUE_PASSAM_DE_1000 = 66
TETO_DOS_QUE_ABREM_PROCESSO = 43
TETO_DOS_QUE_GRAVAM_SOLTO = 41

_ABRE_PROCESSO = re.compile(r"subprocess\.(?:run|Popen|check_output|call|check_call)\(")


def _textos() -> dict[str, str]:
    return {
        str(arquivo.relative_to(RAIZ)): arquivo.read_text(encoding="utf-8", errors="replace")
        for arquivo in RAIZ.rglob("*.py")
    }


def _maiores_que(linhas: int) -> list[str]:
    return sorted(
        f"{nome} ({len(texto.splitlines())})"
        for nome, texto in _textos().items()
        if len(texto.splitlines()) > linhas
    )


def test_nenhum_arquivo_novo_passa_de_2000_linhas():
    achados = _maiores_que(2000)
    assert len(achados) <= TETO_DOS_QUE_PASSAM_DE_2000, achados


def test_nenhum_arquivo_novo_passa_de_1000_linhas():
    achados = _maiores_que(1000)
    assert len(achados) <= TETO_DOS_QUE_PASSAM_DE_1000, achados


def test_nenhum_modulo_novo_abre_processo_por_conta_propria():
    achados = sorted(nome for nome, texto in _textos().items() if _ABRE_PROCESSO.search(texto))
    assert len(achados) <= TETO_DOS_QUE_ABREM_PROCESSO, achados


def test_nenhum_modulo_novo_grava_com_write_text():
    achados = sorted(nome for nome, texto in _textos().items() if ".write_text(" in texto)
    assert len(achados) <= TETO_DOS_QUE_GRAVAM_SOLTO, achados
