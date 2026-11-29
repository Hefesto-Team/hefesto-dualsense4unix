"""Toda variável de ambiente que um documento de uso cita é lida pelo produto e vale
(OS-DOCUMENTOS-DE-USO-DIZEM-O-QUE-O-PRODUTO-FAZ-HOJE-01).

O guia dos atalhos contava «hoje são seis» e listava uma variável que `daemon/main.py` lia, mas
que nunca valia, porque o único chamador do `run_daemon` passava o `--poll-hz`. O texto mandava
ajustar uma coisa que não ajustava; a variável saiu, e a taxa tem uma porta só
(`test_a_taxa_do_servico_tem_uma_porta_so.py`).

O QUE A RÉGUA CONFERE: cada `HEFESTO_DUALSENSE4UNIX_*` citada em `docs/usage` existe em `src/`
como primeiro argumento de uma leitura do ambiente.

MORDIDA: cite uma variável inventada no `hotkeys.md`, e a régua reprova.
"""

from __future__ import annotations

import ast
import pathlib
import re

RAIZ = pathlib.Path(__file__).resolve().parents[2]
USO = RAIZ / "docs" / "usage"
FONTES = RAIZ / "src" / "hefesto_dualsense4unix"
VARIAVEL = re.compile(r"HEFESTO_DUALSENSE4UNIX_[A-Z0-9_]+")
LEITORES = {"getenv", "get", "numero_do_ambiente"}


def _citadas() -> dict[str, list[str]]:
    achadas: dict[str, list[str]] = {}
    for doc in sorted(USO.glob("*.md")):
        for nome in set(VARIAVEL.findall(doc.read_text(encoding="utf-8"))):
            achadas.setdefault(nome, []).append(doc.name)
    return achadas


def _lidas() -> set[str]:
    nomes: set[str] = set()
    for fonte in FONTES.rglob("*.py"):
        try:
            arvore = ast.parse(fonte.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        constantes = {
            alvo.id: no.value.value
            for no in arvore.body
            if isinstance(no, ast.Assign)
            and isinstance(no.value, ast.Constant)
            and isinstance(no.value.value, str)
            for alvo in no.targets
            if isinstance(alvo, ast.Name)
        }
        for no in ast.walk(arvore):
            argumento: ast.expr | None = None
            if isinstance(no, ast.Call) and no.args:
                alvo_da_chamada = no.func
                leitor = (
                    alvo_da_chamada.attr
                    if isinstance(alvo_da_chamada, ast.Attribute)
                    else getattr(alvo_da_chamada, "id", "")
                )
                if leitor in LEITORES:
                    argumento = no.args[0]
            elif isinstance(no, ast.Subscript):
                argumento = no.slice
            valor: object = None
            if isinstance(argumento, ast.Constant):
                valor = argumento.value
            elif isinstance(argumento, ast.Name):
                valor = constantes.get(argumento.id)
            if isinstance(valor, str) and VARIAVEL.fullmatch(valor):
                nomes.add(valor)
    return nomes


def test_toda_variavel_citada_em_docs_usage_e_lida_em_src() -> None:
    lidas = _lidas()
    sem_leitor = {n: docs for n, docs in _citadas().items() if n not in lidas}
    assert not sem_leitor, f"documento de uso cita variável que nada lê: {sem_leitor}"
