#!/usr/bin/env python3
"""O vocabulário das extensões de repositório próprio não volta ao repositório do produto.
"""
from __future__ import annotations

import argparse
import fnmatch
import os
import re
import subprocess
import sys
from pathlib import Path

LISTA_PADRAO = Path.home() / ".config" / "hefesto" / "vocabulario-vedado"
ENV_LISTA = "HEFESTO_VOCABULARIO_VEDADO"
ENV_EXIGE = "HEFESTO_EXIGE_VOCABULARIO_VEDADO"


def ler_lista(texto: str) -> tuple[list[re.Pattern[str]], list[str]]:
    termos: list[re.Pattern[str]] = []
    fora: list[str] = []
    for linha in texto.splitlines():
        limpa = linha.strip()
        if not limpa or limpa.startswith("#"):
            continue
        if limpa.startswith("!"):
            fora.append(limpa[1:].strip())
        else:
            termos.append(re.compile(limpa, re.IGNORECASE))
    return termos, fora


def texto_da_lista(arquivo: Path | None) -> str | None:
    if arquivo is not None:
        return arquivo.read_text(encoding="utf-8")
    if os.environ.get(ENV_LISTA):
        return os.environ[ENV_LISTA]
    if LISTA_PADRAO.is_file():
        return LISTA_PADRAO.read_text(encoding="utf-8")
    return None


def arquivos_do_git() -> list[str]:
    r = subprocess.run(["git", "ls-files", "-z"], capture_output=True, check=False)
    if r.returncode != 0:
        sys.exit(f"vocabulario-vedado: git ls-files falhou: {r.stderr.decode(errors='replace')}")
    return sorted(filter(None, r.stdout.decode().split("\0")))


def medir(caminhos: list[str], termos: list[re.Pattern[str]], fora: list[str]) -> list[str]:
    achados: list[str] = []
    for caminho in caminhos:
        if any(fnmatch.fnmatch(caminho, f) for f in fora):
            continue
        for n, termo in enumerate(termos, 1):
            if termo.search(caminho):
                achados.append(f"{caminho}:0: termo nº {n} da lista, no nome do arquivo")
        try:
            texto = Path(caminho).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for numero, linha in enumerate(texto.splitlines(), 1):
            achados.extend(f"{caminho}:{numero}: termo nº {n} da lista"
                           for n, termo in enumerate(termos, 1) if termo.search(linha))
    return achados


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--lista", type=Path)
    args = parser.parse_args(argv)
    texto = texto_da_lista(args.lista)
    if texto is None:
        if os.environ.get(ENV_EXIGE) == "1":
            print(f"vocabulario-vedado: sem a lista ({ENV_LISTA} ou {LISTA_PADRAO}), e "
                  f"{ENV_EXIGE}=1 a exige")
            return 1
        print("vocabulario-vedado: sem a lista nesta máquina, nada medido")
        return 0
    termos, fora = ler_lista(texto)
    achados = medir(arquivos_do_git(), termos, fora)
    for achado in achados:
        print(achado)
    if achados:
        print(f"vocabulario-vedado: {len(achados)} achado(s) do vocabulário de extensão própria")
        return 1
    print(f"vocabulario-vedado: {len(termos)} termo(s), nada achado")
    return 0


if __name__ == "__main__":
    sys.exit(main())
