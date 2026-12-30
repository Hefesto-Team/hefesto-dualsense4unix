#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

if __package__ in (None, ""):
    sys.path[0] = str(Path(__file__).resolve().parents[1])

from bancada.contrato import (
    ANTES,
    CURA_ARRANCADA,
    DEPOIS,
    RAIZ,
    RECIBOS,
    Cenario,
    Passo,
    Recibos,
    a_cura,
    e_verde,
    ler_recibos,
    somas_dos_cenarios,
)
from bancada.mapa import ler_cenarios

DEFEITOS = RAIZ / "docs" / "data" / "defeitos-da-bancada.csv"
PASSOS = ("repete", "curado", "provado", "guardado")
COLUNAS = ("defeito", "nome", "cenario", *PASSOS)
SIM = "sim"
SEM_A_CURA = "-sem-a-cura"
LETRAS_DO_NOME = 23


def _as_curas(cenario: Cenario) -> list[Mapping[str, str]]:
    return [*cenario.guarda, *(i.valores for i in cenario.roteiro if isinstance(i, Passo) and i.faz == CURA_ARRANCADA)]


def _no_codigo(cura: Mapping[str, str]) -> bool:
    try:
        arquivo, trecho, _ = a_cura(cura)
        return trecho in (RAIZ / arquivo).read_text(encoding="utf-8")
    except (LookupError, OSError):
        return False


def _na_ficha(cura: Mapping[str, str]) -> bool:
    try:
        return "ficha" in cura and bool(a_cura(cura))
    except (LookupError, OSError):
        return False


def _o_que_corre(cenario: Cenario) -> set[str]:
    return {json.dumps({c: v for c, v in vars(i).items() if c not in ("morde", "ate_s")}, sort_keys=True, default=str)
            for i in cenario.roteiro if not (isinstance(i, Passo) and i.faz == CURA_ARRANCADA)}


def _inteiros(cenario: Cenario, todos: Sequence[Cenario]) -> list[str]:
    pede, meu_nome = _o_que_corre(cenario), cenario.id.removesuffix(SEM_A_CURA)
    return [cenario.id, *(c.id for c in todos if not c.reproduz and (c.id == meu_nome or pede <= _o_que_corre(c)))]


def _vale(recibos: Recibos, somas: Mapping[str, str], nome: str, lado: str) -> bool:
    recibo = recibos.get((nome, lado))
    return bool(recibo) and e_verde(recibo) and recibo["soma"] == somas.get(nome)


def os_passos(cenario: Cenario, todos: Sequence[Cenario], recibos: Recibos, somas: Mapping[str, str]) -> dict[str, str]:
    curas = _as_curas(cenario)
    feito = {
        "repete": _vale(recibos, somas, cenario.id, ANTES),
        "curado": bool(curas) and all(map(_no_codigo, curas)),
        "provado": any(_vale(recibos, somas, nome, DEPOIS) for nome in _inteiros(cenario, todos)),
        "guardado": any(map(_na_ficha, curas)),
    }
    return {passo: SIM if feito[passo] else "" for passo in PASSOS}


def montar(cenarios: Sequence[Cenario], recibos: Recibos, somas: Mapping[str, str],
           nomes: Mapping[str, str]) -> list[dict[str, str]]:
    por_defeito: dict[str, list[dict[str, str]]] = {}
    for cenario in sorted((c for c in cenarios if c.reproduz), key=lambda c: c.id):
        por_defeito.setdefault(cenario.reproduz, []).append({
            "defeito": cenario.reproduz, "nome": nomes.get(cenario.reproduz, ""), "cenario": cenario.id,
            **os_passos(cenario, cenarios, recibos, somas)})
    return [max(linhas, key=lambda x: sum(bool(x[p]) for p in PASSOS)) for _, linhas in sorted(por_defeito.items())]


def em_csv(linhas: Iterable[Mapping[str, str]]) -> str:
    saida = io.StringIO()
    escritor = csv.DictWriter(saida, COLUNAS, lineterminator="\n")
    escritor.writeheader()
    escritor.writerows(linhas)
    return saida.getvalue()


def ler_nomes(texto: str) -> dict[str, str]:
    return {x["defeito"]: x["nome"] for x in csv.DictReader(io.StringIO(texto))}


def ruins_dos_nomes(linhas: Sequence[Mapping[str, str]]) -> list[str]:
    diz = [f"{x['defeito']}: sem nome curto; escreva um na coluna «nome» de {DEFEITOS.name}" for x in linhas if not x["nome"]]
    diz += [f"{x['defeito']}: o nome «{x['nome']}» tem {len(x['nome'])} letras e cabem {LETRAS_DO_NOME}"
            for x in linhas if len(x["nome"]) > LETRAS_DO_NOME]
    return diz + [f"dois defeitos com o nome «{nome}»" for nome, n in Counter(x["nome"] for x in linhas).items() if nome and n > 1]


def main(argv: Sequence[str] | None = None) -> int:
    analise = argparse.ArgumentParser(prog="defeitos.py")
    analise.add_argument("ordem", choices=("gerar", "conferir"))
    ordem = analise.parse_args(argv).ordem
    cenarios, ruins = ler_cenarios()
    velho = DEFEITOS.read_text(encoding="utf-8") if DEFEITOS.is_file() else ""
    linhas = montar(cenarios, ler_recibos(RECIBOS), somas_dos_cenarios(), ler_nomes(velho))
    novo, ruins = em_csv(linhas), [*ruins, *ruins_dos_nomes(linhas)]
    if ordem == "gerar":
        DEFEITOS.write_text(novo, encoding="utf-8")
    elif novo != velho:
        ruins.append("a lista de defeitos está defasada: rode python3 scripts/bancada/defeitos.py gerar")
    print("\n".join(ruins) or f"defeitos: {len(linhas)}, {sum(all(x[p] for p in PASSOS) for x in linhas)} completos")
    return int(bool(ruins))


if __name__ == "__main__":
    sys.exit(main())
