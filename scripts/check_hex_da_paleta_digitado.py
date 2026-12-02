#!/usr/bin/env python3
"""A catraca do hex da paleta digitado: a cor que o `:root` de `topo.html` já nomeia não se escreve de novo."""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from catraca import Catraca, Censo, Medida, executar, montar_argumentos

CADERNO = "docs/data/a-catraca-do-hex-da-paleta.json"
TOPO = "src/hefesto_dualsense4unix/interface/topo.html"
INTERFACE = "src/hefesto_dualsense4unix/interface"
NOME = "hex-da-paleta-digitado-no-gerador"

_HEX = re.compile(r"#[0-9a-fA-F]{6}\b")
_RAIZ_DO_TOPO = re.compile(r":root\s*\{(.*?)\}", re.S)
_TOKEN = re.compile(r"--([\w-]+)\s*:\s*(#[0-9a-fA-F]{6})\s*;")


def hex_da_paleta(raiz: Path) -> dict[str, str]:
    """Cada hex que o `:root` do topo nomeia, minúsculo, com o nome do token."""
    topo = (raiz / TOPO).read_text(encoding="utf-8")
    achado = _RAIZ_DO_TOPO.search(topo)
    if achado is None:
        return {}
    return {valor.lower(): nome for nome, valor in _TOKEN.findall(achado.group(1))}


def _docstrings(arvore: ast.AST) -> set[int]:
    achadas: set[int] = set()
    for no in ast.walk(arvore):
        if isinstance(no, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            primeiro = no.body[0] if no.body else None
            if isinstance(primeiro, ast.Expr) and isinstance(primeiro.value, ast.Constant):
                achadas.add(id(primeiro.value))
    return achadas


def censo_do_hex(raiz: Path) -> Censo:
    paleta = hex_da_paleta(raiz)
    pasta = raiz / INTERFACE
    fontes = sorted(pasta.glob("*.py")) + sorted((pasta / "pacotes").glob("*.py"))
    por_item: dict[str, int] = {}
    for fonte in fontes:
        arvore = ast.parse(fonte.read_text(encoding="utf-8"))
        docs = _docstrings(arvore)
        conta = 0
        for no in ast.walk(arvore):
            if isinstance(no, ast.Constant) and isinstance(no.value, str) and id(no) not in docs:
                conta += sum(1 for h in _HEX.findall(no.value) if h.lower() in paleta)
        if conta:
            por_item[str(fonte.relative_to(pasta))] = conta
    return Censo(numero=sum(por_item.values()), universo=len(fontes), por_item=por_item)


MEDIDAS = (
    Medida(NOME, "hex da paleta da casa, já nomeado no `:root` de topo.html, digitado num gerador",
           censo_do_hex, "hex"),
)


def main(argv: list[str] | None = None) -> int:
    p = montar_argumentos((__doc__ or "").split("\n", 1)[0])
    a = p.parse_args(argv)
    raiz = Path(a.raiz) if a.raiz else RAIZ
    return executar(Catraca(raiz / CADERNO, MEDIDAS, raiz), a, "A catraca do hex da paleta")


if __name__ == "__main__":
    raise SystemExit(main())
