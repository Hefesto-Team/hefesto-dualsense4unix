#!/usr/bin/env python3
"""Cada conceito `desenho-*` de docs/data/donos.csv tem um dono, e a cópia digitada fora dele reprova."""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]

PREFIXO = "desenho-"


def linhas_do_desenho(raiz: Path = RAIZ) -> list[dict[str, str]]:
    texto = (raiz / "docs/data/donos.csv").read_text(encoding="utf-8")
    return [r for r in csv.DictReader(texto.splitlines()) if r["conceito"].startswith(PREFIXO)]


def codigo(raiz: Path = RAIZ) -> list[Path]:
    return sorted((raiz / "src").rglob("*.py")) + sorted((raiz / "scripts").glob("gerar*.py"))


def copias_fora_do_dono(raiz: Path = RAIZ) -> list[str]:
    achados: list[str] = []
    fontes = codigo(raiz)
    for linha in linhas_do_desenho(raiz):
        dono = linha["dono"].split(":")[0]
        if not (raiz / dono).exists():
            achados.append(f"{linha['conceito']}: o dono {dono} não existe")
            continue
        padrao = re.compile(linha["padrao_de_copia"])
        for fonte in fontes:
            relativo = str(fonte.relative_to(raiz))
            if relativo == dono:
                continue
            for numero, texto in enumerate(fonte.read_text(encoding="utf-8").splitlines(), 1):
                if padrao.search(texto):
                    achados.append(f"{linha['conceito']}: cópia em {relativo}:{numero} (dono {linha['dono']})")
    return achados


def main() -> int:
    achados = copias_fora_do_dono()
    print(f"{len(linhas_do_desenho())} conceitos do desenho, {len(achados)} cópia(s) fora do dono")
    for achado in achados:
        print(f"  {achado}")
    return 1 if achados else 0


if __name__ == "__main__":
    sys.exit(main())
