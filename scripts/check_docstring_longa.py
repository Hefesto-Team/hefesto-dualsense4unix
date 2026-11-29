#!/usr/bin/env python3
"""A catraca da docstring longa: o texto de docstring acima de 10 linhas só desce.

A docstring diz o contrato (o que o módulo faz, por que, e para onde olhar). A
história da decisão mora em ``docs/research/o-porque-dos-modulos.md`` e nos
documentos de tema. O que esta catraca impede é o caminho de volta: a narração
que a dieta de código tirou dos comentários e que reaparece, linha a linha, dentro
de uma docstring.

A medida é o total de linhas, em ``src/``, ``tests/`` e ``scripts/`` (um piso para cada), das
docstrings de módulo, classe e função que passam de ``LIMITE`` linhas (contadas pelo ``ast``, texto
cru: comentário e string que não são docstring não contam; o arquivo que o git ignora também não,
porque o CI não o tem). O piso mora em ``docs/data/a-catraca-da-docstring-longa.json`` e é o motor
de ``scripts/catraca.py``: um número que sobe reprova e diz o ARQUIVO que subiu; o que desce passa
e pede a descida do piso, que o motor regrava sozinho.

Para subir de propósito: ``--forcar-piso docstring-longa «razão»``.
"""

from __future__ import annotations

import ast
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

from catraca import (
    Catraca,
    Censo,
    Medida,
    executar,
    montar_argumentos,
)

PACOTE = Path("src/hefesto_dualsense4unix")
TESTES = Path("tests")
SCRIPTS = Path("scripts")
CADERNO = Path("docs/data/a-catraca-da-docstring-longa.json")
LIMITE = 10
NOME = "docstring-longa"
NOME_DOS_TESTES = "docstring-longa-testes"
NOME_DOS_SCRIPTS = "docstring-longa-scripts"

_COM_DOCSTRING = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)


def docstrings_longas(fonte: str, limite: int = LIMITE) -> list[tuple[str, int]]:
    """``(nome, linhas)`` de cada docstring do texto com mais de ``limite`` linhas."""
    try:
        arvore = ast.parse(fonte)
    except SyntaxError:
        return []
    achadas: list[tuple[str, int]] = []
    for no in ast.walk(arvore):
        if not isinstance(no, _COM_DOCSTRING):
            continue
        texto = ast.get_docstring(no, clean=False)
        if texto is None:
            continue
        linhas = len(texto.splitlines())
        if linhas > limite:
            achadas.append((getattr(no, "name", "<módulo>"), linhas))
    return achadas


def ignorados_pelo_git(raiz: Path, pastas: Sequence[str]) -> set[str]:
    """Os arquivos de ``pastas`` que o git ignora, relativos a ``raiz``; vazio fora de um repositório."""
    feito = subprocess.run(
        ["git", "-C", str(raiz), "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--", *pastas],
        capture_output=True, text=True, check=False,
    )
    if feito.returncode != 0:
        return set()
    return {r for r in feito.stdout.split("\0") if r}


def censo_das_docstrings(raiz: Path, pacote: Path = PACOTE) -> Censo:
    """O total de linhas em docstrings longas de ``pacote``, sem o que o git ignora; cada arquivo em ``por_item``."""
    base = raiz / pacote
    ignorados = ignorados_pelo_git(raiz, [pacote.as_posix()]) if base.is_dir() else set()
    arquivos = [
        p for p in (sorted(base.rglob("*.py")) if base.is_dir() else [])
        if p.relative_to(raiz).as_posix() not in ignorados
    ]
    por_item: dict[str, int] = {}
    for p in arquivos:
        try:
            fonte = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        soma = sum(linhas for _nome, linhas in docstrings_longas(fonte))
        if soma:
            por_item[p.relative_to(base).as_posix()] = soma
    return Censo(
        numero=sum(por_item.values()),
        universo=len(arquivos),
        por_item=por_item,
        nota=f"linhas em docstrings de mais de {LIMITE} linhas, em {pacote}",
    )


def _medida(nome: str, pacote: Path) -> Medida:
    return Medida(
        nome,
        f"linhas em docstrings de mais de {LIMITE} linhas, em {pacote}",
        lambda raiz: censo_das_docstrings(raiz, pacote),
        "linhas",
    )


MEDIDAS = (
    _medida(NOME, PACOTE),
    _medida(NOME_DOS_TESTES, TESTES),
    _medida(NOME_DOS_SCRIPTS, SCRIPTS),
)


def main(argv: list[str] | None = None) -> int:
    p = montar_argumentos((__doc__ or "").split("\n", 1)[0])
    a = p.parse_args(argv)
    raiz = Path(a.raiz) if a.raiz else RAIZ
    catraca = Catraca(raiz / CADERNO, MEDIDAS, raiz)
    return executar(catraca, a, "A catraca da docstring longa")


if __name__ == "__main__":
    raise SystemExit(main())
