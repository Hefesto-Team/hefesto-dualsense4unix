"""O importar da tela aponta para o mapa que existe, e o aviso do fim traz comandos que rodam.

Medido em 02/11/2026: `medir_no_mapa()` abria `layout/mapa-do-controle.html` (a pasta `layout/` não
existe) e ninguém a chamava; o aviso do `main()` mandava rodar `python3 mapa.py` de dentro de
`scripts/tela/`, e o `mapa.py` mora em `src/hefesto_dualsense4unix/interface/`; o
`medir_subpaths.py` esperava a página por `goto` e 400 ms fixos, fora do dono da espera.

Medido em 01/12/2026: o importar passou a carregar o `origem_do_svg`, vizinho dele em
`scripts/tela/`, sem pôr a pasta no caminho; abria só quando outro teste do mesmo processo já a
tinha posto. MORDIDA: tirar do importar o `append` da própria pasta reprova os três que o carregam.
"""

from __future__ import annotations

import importlib.util
import inspect
import re
import sys
from pathlib import Path
from types import ModuleType

import pytest

RAIZ = Path(__file__).resolve().parents[2]
IMPORTAR = RAIZ / "scripts" / "tela" / "importar.py"
SUBPATHS = RAIZ / "scripts" / "tela" / "medir_subpaths.py"


def _importar() -> ModuleType:
    """Carrega o importar como faria quem o importa de fora: sem `scripts/tela` no caminho e sem
    os vizinhos dele já carregados por outro teste do mesmo processo."""
    spec = importlib.util.spec_from_file_location("importar_da_tela", IMPORTAR)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    vizinhos = {p.stem for p in IMPORTAR.parent.glob("*.py")}
    caminho = list(sys.path)
    guardados = {n: sys.modules.pop(n) for n in vizinhos & set(sys.modules)}
    sys.path[:] = [p for p in sys.path if Path(p or ".").resolve() != IMPORTAR.parent]
    try:
        sys.modules["importar_da_tela"] = modulo
        spec.loader.exec_module(modulo)
    finally:
        sys.path[:] = caminho
        sys.modules.update(guardados)
    return modulo


def _caminhos_do_aviso(aviso: str) -> list[str]:
    return [t for t in re.findall(r"\S+\.py", aviso) if not t.startswith(".venv/")]


def test_nada_das_reguas_da_tela_aponta_para_a_pasta_layout() -> None:
    """MORDIDA: devolver `R / "layout"` ao importar reprova aqui."""
    achados = [
        f"{p.relative_to(RAIZ)}:{n}"
        for p in sorted((RAIZ / "scripts" / "tela").glob("*.py"))
        for n, linha in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if "layout/" in linha or '"layout"' in linha
    ]
    assert achados == [], f"a pasta layout/ não existe: {achados}"


def test_a_funcao_que_ninguem_chamava_saiu() -> None:
    modulo = _importar()
    assert not hasattr(modulo, "medir_no_mapa")


def test_o_aviso_do_fim_traz_so_caminhos_que_existem_a_partir_da_raiz() -> None:
    """MORDIDA: `python3 mapa.py` e os `../../scripts/…` de dentro de `scripts/tela/` reprovam."""
    modulo = _importar()
    caminhos = _caminhos_do_aviso(modulo.AVISO_FINAL)
    assert caminhos, "o aviso não cita nenhum arquivo para conferir"
    assert "src/hefesto_dualsense4unix/interface/mapa.py" in caminhos
    faltam = [c for c in caminhos if c.startswith("..") or not (RAIZ / c).is_file()]
    assert faltam == [], f"o aviso manda rodar o que não existe a partir da raiz: {faltam}"
    assert "python3 mapa.py" not in modulo.AVISO_FINAL


def test_o_main_imprime_o_aviso_que_o_teste_confere() -> None:
    codigo = inspect.getsource(_importar().main)
    assert "AVISO_FINAL" in codigo, "o aviso do main não é o que o teste confere"
    assert "mapa.py" not in codigo


@pytest.mark.parametrize("velho", ["python3 mapa.py", "../../scripts/check_pecas_do_dualsense.py"])
def test_o_conferente_reprova_o_aviso_de_antes(velho: str) -> None:
    """O instrumento morde: o aviso velho tem caminho que não existe a partir da raiz."""
    caminhos = _caminhos_do_aviso(velho)
    assert caminhos
    assert any(c.startswith("..") or not (RAIZ / c).is_file() for c in caminhos)


def test_o_medir_subpaths_espera_a_pagina_pelo_dono() -> None:
    texto = SUBPATHS.read_text(encoding="utf-8")
    assert "abrir_pronta" in texto
    assert "wait_for_timeout" not in texto
