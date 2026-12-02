#!/usr/bin/env python3
"""check_limiares_de_um_dono.py: cada limiar e cada número de decisão tem UM dono (`docs/data/donos.csv`).

Reprova, em `src/**/*.py`: um nome `LIMIAR_*`/`GRAVIDADE_*` definido no topo de dois módulos; e, para cada
linha do registro (`conceito,dono,padrao_de_copia`), qualquer linha FORA do dono que case o padrão de cópia
(o nome velho, o literal que a cura matou). O `dono` é `arquivo[:A/B]`: o arquivo existe e define cada
nome, no topo do `.py` ou no texto do dono que não é Python (a folha, o CSV).
Sem `src/` ou sem o registro, sai «NÃO MEDIDO», que o `portoes.sh` não conta como verde.
"""

from __future__ import annotations

import argparse
import ast
import csv
import re
import sys
from pathlib import Path

RAIZ_PADRAO = Path(__file__).resolve().parents[1]
PACOTE = "src/hefesto_dualsense4unix"
REGISTRO = "docs/data/donos.csv"
CABECALHO = ["conceito", "dono", "padrao_de_copia"]
PREFIXOS = ("LIMIAR_", "GRAVIDADE_")


def _arquivos(raiz: Path) -> list[Path]:
    return sorted((raiz / "src").rglob("*.py"))


def _nomes_de_topo(arquivo: Path) -> list[str]:
    try:
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeDecodeError):
        return []
    nomes: list[str] = []
    for no in arvore.body:
        if isinstance(no, ast.Assign):
            alvos = no.targets
        elif isinstance(no, ast.AnnAssign):
            alvos = [no.target]
        elif isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            nomes.append(no.name)
            continue
        else:
            continue
        nomes += [a.id for a in alvos if isinstance(a, ast.Name)]
    return nomes


def falta_no_dono(caminho: Path, simbolo: str) -> list[str]:
    """Os nomes de `simbolo` (separados por `/`) que o dono não define: topo do módulo, ou o texto fora do `.py`."""
    if caminho.suffix == ".py":
        presentes = set(_nomes_de_topo(caminho))
        return [nome for nome in simbolo.split("/") if nome not in presentes]
    try:
        texto = caminho.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return simbolo.split("/")
    return [nome for nome in simbolo.split("/") if nome not in texto]


def nomes_repetidos(raiz: Path) -> dict[str, list[str]]:
    """Cada nome ``LIMIAR_*``/``GRAVIDADE_*`` definido no topo de mais de um módulo."""
    onde: dict[str, set[str]] = {}
    for arquivo in _arquivos(raiz):
        relativo = arquivo.relative_to(raiz).as_posix()
        for nome in _nomes_de_topo(arquivo):
            if nome.startswith(PREFIXOS):
                onde.setdefault(nome, set()).add(relativo)
    return {nome: sorted(lugares) for nome, lugares in sorted(onde.items()) if len(lugares) > 1}


def ler_o_registro(raiz: Path) -> tuple[list[dict[str, str]], list[str]]:
    caminho = raiz / REGISTRO
    if not caminho.is_file():
        return [], [f"NÃO MEDIDO: {REGISTRO} não existe."]
    with caminho.open(encoding="utf-8", newline="") as arq:
        leitor = csv.DictReader(arq)
        if leitor.fieldnames != CABECALHO:
            return [], [f"{REGISTRO}: o cabeçalho tem de ser {','.join(CABECALHO)}."]
        linhas = [{k: (v or "").strip() for k, v in linha.items()} for linha in leitor]
    return linhas, []


def conferir_o_registro(raiz: Path, linhas: list[dict[str, str]]) -> list[str]:
    problemas: list[str] = []
    vistos: set[str] = set()
    for linha in linhas:
        conceito, dono, padrao = linha["conceito"], linha["dono"], linha["padrao_de_copia"]
        if not conceito or not dono or not padrao:
            problemas.append(f"{REGISTRO}: linha incompleta ({conceito or '?'}).")
            continue
        if conceito in vistos:
            problemas.append(f"{REGISTRO}: o conceito {conceito} aparece duas vezes.")
        vistos.add(conceito)
        arquivo, _, simbolo = dono.partition(":")
        caminho = raiz / arquivo
        if not caminho.is_file():
            problemas.append(f"{conceito}: o dono {arquivo} não existe.")
            continue
        faltam = falta_no_dono(caminho, simbolo) if simbolo else []
        if faltam:
            problemas.append(f"{conceito}: {arquivo} não define {'/'.join(faltam)}.")
        try:
            casa = re.compile(padrao)
        except re.error as exc:
            problemas.append(f"{conceito}: o padrão de cópia não compila ({exc}).")
            continue
        for fonte in _arquivos(raiz):
            relativo = fonte.relative_to(raiz).as_posix()
            if relativo == arquivo:
                continue
            try:
                texto = fonte.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            for numero, texto_da_linha in enumerate(texto.splitlines(), start=1):
                if casa.search(texto_da_linha):
                    problemas.append(
                        f"{conceito}: cópia em {relativo}:{numero}, o dono é {dono}: "
                        f"{texto_da_linha.strip()[:90]}")
    return problemas


def main(argv: list[str] | None = None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--raiz", type=Path, default=RAIZ_PADRAO)
    args = analisador.parse_args(argv)

    if not (args.raiz / "src").is_dir():
        print(f"NÃO MEDIDO: {args.raiz} não tem src/ para varrer.")
        return 1
    linhas, falhas = ler_o_registro(args.raiz)
    if falhas:
        print("\n".join(falhas))
        return 1

    problemas = [
        f"{nome} definido em {len(lugares)} módulos ({', '.join(lugares)}): um dono só."
        for nome, lugares in nomes_repetidos(args.raiz).items()
    ]
    problemas += conferir_o_registro(args.raiz, linhas)
    if problemas:
        print(f"VERMELHO: {len(problemas)} cópia(s) de um número que tem dono:")
        for problema in problemas:
            print(f"  {problema}")
        return 1
    print(f"ok: {len(linhas)} conceito(s) com dono em {REGISTRO}, nenhum limiar repetido entre módulos.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
