#!/usr/bin/env python3
"""check_textos_de_um_dono.py: o texto que a tela escreve tem UM dono (linhas `texto.*` de `docs/data/donos.csv`).

O nome de cada botão é a coluna `nome` de `pecas-do-dualsense.csv`; a frase de cada modo de gatilho, a
`description` de `trigger_specs.PRESETS`; a palavra do transporte, `core/controller`. Reprova, em `src/**/*.py`
fora do dono: a forma de cópia declarada no registro; toda tabela literal com dois nomes de botão do CSV; toda
constante de texto que contenha a frase de um preset. Sem `src/` ou sem registro sai «NÃO MEDIDO».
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
PREFIXO = "texto."
PECAS = "docs/data/pecas-do-dualsense.csv"
TRIGGER_SPECS = f"{PACOTE}/app/actions/trigger_specs.py"
TIPOS_DE_BOTAO = {"botao", "gatilho"}
MENOR_NOME = 4
MENOR_FRASE = 25
CONTAINERS = (ast.Dict, ast.List, ast.Tuple, ast.Set)


def _arquivos(raiz: Path) -> list[Path]:
    return sorted((raiz / "src").rglob("*.py"))


def ler_o_registro(raiz: Path) -> tuple[list[dict[str, str]], list[str]]:
    caminho = raiz / REGISTRO
    if not caminho.is_file():
        return [], [f"NÃO MEDIDO: {REGISTRO} não existe."]
    with caminho.open(encoding="utf-8", newline="") as arq:
        leitor = csv.DictReader(arq)
        if leitor.fieldnames != CABECALHO:
            return [], [f"{REGISTRO}: o cabeçalho tem de ser {','.join(CABECALHO)}."]
        linhas = [{k: (v or "").strip() for k, v in linha.items()} for linha in leitor]
    return [linha for linha in linhas if linha["conceito"].startswith(PREFIXO)], []


def nomes_dos_botoes(raiz: Path) -> set[str]:
    """Os `nome` das peças que são botão, os que uma tabela escrita à mão repetiria."""
    caminho = raiz / PECAS
    if not caminho.is_file():
        return set()
    linhas = [ln for ln in caminho.read_text(encoding="utf-8").splitlines()
              if ln and not ln.startswith("#")]
    return {p["nome"] for p in csv.DictReader(linhas)
            if p.get("tipo") in TIPOS_DE_BOTAO and len(p.get("nome", "")) >= MENOR_NOME}


def frases_dos_gatilhos(raiz: Path) -> set[str]:
    """As `description` dos presets, lidas do código do dono sem importar nada."""
    caminho = raiz / TRIGGER_SPECS
    if not caminho.is_file():
        return set()
    frases: set[str] = set()
    for no in ast.walk(ast.parse(caminho.read_text(encoding="utf-8"))):
        if isinstance(no, ast.keyword) and no.arg == "description":
            for folha in ast.walk(no.value):
                if (isinstance(folha, ast.Constant) and isinstance(folha.value, str)
                        and len(folha.value) >= MENOR_FRASE):
                    frases.add(folha.value)
    return frases


def _textos(no: ast.AST) -> list[str]:
    return [n.value for n in ast.walk(no) if isinstance(n, ast.Constant) and isinstance(n.value, str)]


def _containers_maximais(arvore: ast.AST) -> list[ast.AST]:
    achados: list[ast.AST] = []

    def visitar(no: ast.AST, dentro: bool) -> None:
        eh = isinstance(no, CONTAINERS)
        if eh and not dentro:
            achados.append(no)
        for filho in ast.iter_child_nodes(no):
            visitar(filho, dentro or eh)

    visitar(arvore, False)
    return achados


def tabelas_de_nomes(raiz: Path, nomes: set[str]) -> list[str]:
    problemas: list[str] = []
    for arquivo in _arquivos(raiz):
        try:
            arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, UnicodeDecodeError):
            continue
        relativo = arquivo.relative_to(raiz).as_posix()
        for container in _containers_maximais(arvore):
            achados = sorted(set(_textos(container)) & nomes)
            if len(achados) >= 2:
                problemas.append(
                    f"{relativo}:{container.lineno}: tabela de nomes de botão escrita à mão "
                    f"({', '.join(achados[:3])}): o dono é a coluna `nome` de {PECAS}.")
    return problemas


def _docstrings(arvore: ast.AST) -> set[int]:
    achados: set[int] = set()
    for no in ast.walk(arvore):
        if isinstance(no, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            corpo = no.body
            if corpo and isinstance(corpo[0], ast.Expr) and isinstance(corpo[0].value, ast.Constant):
                achados.add(id(corpo[0].value))
    return achados


def frases_fora_do_spec(raiz: Path, frases: set[str]) -> list[str]:
    problemas: list[str] = []
    for arquivo in _arquivos(raiz):
        relativo = arquivo.relative_to(raiz).as_posix()
        if relativo == TRIGGER_SPECS:
            continue
        try:
            arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, UnicodeDecodeError):
            continue
        docstrings = _docstrings(arvore)
        for no in ast.walk(arvore):
            if isinstance(no, ast.Constant) and isinstance(no.value, str) and id(no) not in docstrings:
                for frase in frases:
                    if frase in no.value:
                        problemas.append(
                            f"{relativo}:{no.lineno}: a frase de um modo de gatilho fora do spec "
                            f"({frase[:50]}...): o dono é trigger_specs.PRESETS.")
    return problemas


def formas_de_copia(raiz: Path, linhas: list[dict[str, str]]) -> list[str]:
    problemas: list[str] = []
    vistos: set[str] = set()
    for linha in linhas:
        conceito, dono, padrao = linha["conceito"], linha["dono"], linha["padrao_de_copia"]
        if not dono or not padrao:
            problemas.append(f"{REGISTRO}: linha incompleta ({conceito}).")
            continue
        if conceito in vistos:
            problemas.append(f"{REGISTRO}: o conceito {conceito} aparece duas vezes.")
        vistos.add(conceito)
        arquivo = dono.partition(":")[0]
        if not (raiz / arquivo).is_file():
            problemas.append(f"{conceito}: o dono {arquivo} não existe.")
            continue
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
    if not linhas:
        print(f"{REGISTRO}: nenhuma linha `{PREFIXO}*`; o portão não tem o que guardar.")
        return 1

    problemas = formas_de_copia(args.raiz, linhas)
    problemas += tabelas_de_nomes(args.raiz, nomes_dos_botoes(args.raiz))
    problemas += frases_fora_do_spec(args.raiz, frases_dos_gatilhos(args.raiz))
    if problemas:
        print(f"VERMELHO: {len(problemas)} texto(s) escrito(s) de novo fora do dono:")
        for problema in problemas:
            print(f"  {problema}")
        return 1
    print(f"ok: {len(linhas)} texto(s) com dono em {REGISTRO}, nenhuma tabela de botão nem frase de gatilho refeita.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
