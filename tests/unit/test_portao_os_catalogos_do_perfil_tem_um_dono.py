"""O portão dos catálogos do perfil morde (01/12/2026).

`scripts/check_catalogos_do_perfil.py` reprova o literal de strings que repete um catálogo do perfil
(todas as chaves, menos uma no máximo) fora do módulo dono. Aqui, a mordida numa árvore de mentira
e a varredura da árvore de verdade.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "check_catalogos_do_perfil.py"


def _carregar() -> Any:
    spec = importlib.util.spec_from_file_location("check_catalogos_do_perfil", SCRIPT)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


portao = _carregar()

DONO = "src/hefesto_dualsense4unix/dono.py"
CATALOGOS = {
    "letras": portao.Catalogo(frozenset({"a", "b", "c", "d"}), frozenset({DONO})),
}


def _arvore(tmp_path: Path, **modulos: str) -> Path:
    pacote = tmp_path / "src" / "hefesto_dualsense4unix"
    pacote.mkdir(parents=True)
    (pacote / "dono.py").write_text('LETRAS = ("a", "b", "c", "d")\n', encoding="utf-8")
    for nome, texto in modulos.items():
        (pacote / f"{nome}.py").write_text(texto, encoding="utf-8")
    return tmp_path


def test_o_catalogo_copiado_fora_do_dono_reprova(tmp_path: Path) -> None:
    raiz = _arvore(tmp_path, tela='LISTA = ("a", "b", "c", "d")\n')
    problemas = portao.varrer(raiz, CATALOGOS)
    assert len(problemas) == 1
    assert "tela.py:1" in problemas[0]


def test_a_copia_com_uma_chave_a_menos_tambem_reprova(tmp_path: Path) -> None:
    raiz = _arvore(tmp_path, tela='LISTA = ["a", "b", "c"]\n', outra='X = {"b", "c", "d"}\n')
    assert len(portao.varrer(raiz, CATALOGOS)) == 2


def test_o_subconjunto_pequeno_e_o_que_traz_chave_de_fora_passam(tmp_path: Path) -> None:
    texto = 'A = ("a", "b")\nB = ("a", "b", "c", "x")\nC = ("a", 1, "b", "c")\n'
    raiz = _arvore(tmp_path, tela=texto)
    assert portao.varrer(raiz, CATALOGOS) == []


def test_o_dono_pode_escrever_o_catalogo(tmp_path: Path) -> None:
    assert portao.varrer(_arvore(tmp_path), CATALOGOS) == []


def test_a_arvore_de_verdade_nao_tem_catalogo_escrito_a_mao() -> None:
    assert portao.varrer(RAIZ, portao.catalogos_do_produto(RAIZ)) == []
