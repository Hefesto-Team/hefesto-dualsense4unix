#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(1, str(Path(__file__).resolve().parents[2] / "src"))

from bancada import contrato
from bancada.contrato import CURA_ARRANCADA, FICHAS, FORA_DO_PRODUTO, Cenario, Espera, Passo, a_cura, decide_o_resultado, lados_de, ler_cenario

VERDE, INVALIDO = 0, 2
TRAVAM = ("mudou", "guarda", "arranca")
ACONSELHAM = ("evento", "mapa")
SO_GENTE = frozenset({"humano", "pousado"})
DO_DIARIO = "unidade.diario"
FONTE = "src/"
SALTOS = 2
ENTRE_ASPAS = re.compile(r"""["']([^"'\s]+)["']""")
IMPORTA = re.compile(r"^[ \t]*(?:from[ \t]+([\w.]+)[ \t]+import[ \t]+(\([^)]*\)|.+)|import[ \t]+(.+))$", re.M)
PALAVRA = re.compile(r"[\w.]+")
DA_ABA = re.compile(r"/interface/(?:aba|pacotes/a)(\d\d)(?:_|\.py$)")


class PedidoInvalidoError(ValueError):
    pass


def o_que_mudou(base: str) -> list[str]:
    comeco = contrato.git("merge-base", base, "HEAD").strip()
    if not comeco:
        raise PedidoInvalidoError(f"a base «{base}» não se acha nesta árvore")
    ditos = (contrato.git("diff", "--name-only", "--no-renames", "-z", comeco)
             + contrato.git("ls-files", "--others", "--exclude-standard", "-z"))
    return sorted({*ditos.split("\0")} - {""})


def onde_mora(cura: Mapping[str, Any]) -> str:
    try:
        return a_cura(cura)[0]
    except (LookupError, OSError):
        return f"{FICHAS}/{cura.get('ficha', '')}.json"


def no_mapa(arquivo: str) -> str:
    aba = DA_ABA.search(arquivo)
    return f"aba {aba[1]}" if aba else arquivo


def do_mapa() -> dict[str, set[str]]:
    achados: dict[str, set[str]] = {}
    if contrato.MAPA.is_file():
        with contrato.MAPA.open(encoding="utf-8", newline="") as aberto:
            for linha in csv.DictReader(aberto):
                for onde in linha["onde"].split():
                    achados.setdefault(no_mapa(onde), set()).update(linha["cenarios"].split())
    return achados


def o_que_escreve(arquivo: str) -> set[str]:
    caminho = contrato.RAIZ / arquivo
    if not arquivo.startswith(FONTE) or not caminho.is_file():
        return set()
    return {*ENTRE_ASPAS.findall(caminho.read_text(encoding="utf-8", errors="replace"))}


def camadas_de(cenario: Cenario, caminho: str, mudados: set[str], escritos: Mapping[str, set[str]],
               mapa: Mapping[str, set[str]]) -> dict[str, list[str]]:
    eventos = {i.igual for i in cenario.roteiro
               if isinstance(i, Espera) and i.canal == DO_DIARIO and isinstance(i.igual, str)}
    arrancadas = [i.valores for i in cenario.roteiro if isinstance(i, Passo) and i.faz == CURA_ARRANCADA]
    achados = {
        "mudou": {caminho} & mudados,
        "guarda": {onde_mora(c) for c in cenario.guarda} & mudados,
        "arranca": {onde_mora(c) for c in arrancadas} & mudados,
        "evento": {a for a, nomes in escritos.items() if nomes & eventos},
        "mapa": {a for a in mudados if cenario.id in mapa.get(no_mapa(a), ())},
    }
    return {camada: sorted(arquivos) for camada, arquivos in achados.items() if arquivos}


def quem_importa() -> dict[str, set[str]]:
    fonte = contrato.RAIZ / FONTE
    modulos = {".".join(p.relative_to(fonte).with_suffix("").parts).removesuffix(".__init__"): p for p in fonte.rglob("*.py")}
    chegam: dict[str, set[str]] = {}
    for caminho in modulos.values():
        pasta = caminho.relative_to(fonte).parent.parts
        ditos: set[str] = set()
        for de, nomes, soltos in IMPORTA.findall(caminho.read_text(encoding="utf-8", errors="replace")):
            acima = len(de) - len(de.lstrip("."))
            de = ".".join((*(pasta[:len(pasta) - acima + 1] if acima else ()), *filter(None, [de.lstrip(".")])))
            ditos |= {de, *(f"{de}.{n}" for n in PALAVRA.findall(nomes))} if de else {*PALAVRA.findall(soltos)}
        for alvo in {modulos[n] for n in ditos if n in modulos} - {caminho}:
            chegam.setdefault(alvo.relative_to(contrato.RAIZ).as_posix(), set()).add(
                caminho.relative_to(contrato.RAIZ).as_posix())
    return chegam


def importado_por(arquivo: str, chegam: Mapping[str, set[str]], mapa: Mapping[str, set[str]]) -> list[dict[str, Any]]:
    vistos, borda, achados = {arquivo}, {arquivo}, []
    for salto in range(1, SALTOS + 1):
        borda = {q for a in borda for q in chegam.get(a, ())} - vistos
        vistos |= borda
        achados += [{"onde": a, "saltos": salto, "cenarios": sorted(mapa[no_mapa(a)])}
                    for a in sorted(borda) if mapa.get(no_mapa(a))]
    return achados


def alcance(arquivos: Iterable[str]) -> dict[str, Any]:
    mudados, mapa = {*arquivos}, do_mapa()
    escritos = {a: nomes for a in mudados if (nomes := o_que_escreve(a))}
    chamados = []
    for arquivo in sorted((contrato.RAIZ / FORA_DO_PRODUTO[0]).glob("*.json")):
        cenario = ler_cenario(arquivo)
        if camadas := camadas_de(cenario, arquivo.relative_to(contrato.RAIZ).as_posix(), mudados, escritos, mapa):
            chamados.append({"cenario": cenario.id, "nivel": cenario.nivel, "trava": any(c in TRAVAM for c in camadas),
                             "lados": [*lados_de(cenario)], "camadas": camadas})
    com_camada = {a for c in chamados for da_camada in c["camadas"].values() for a in da_camada}
    fora_do_mapa = [a for a in sorted(mudados) if a.startswith(FONTE) and a.endswith(".py") and not mapa.get(no_mapa(a))]
    chegam = quem_importa() if fora_do_mapa else {}
    return {
        "mudados": sorted(mudados),
        "cenarios": [c for c in chamados if c["nivel"] not in SO_GENTE],
        "so_gente": [c for c in chamados if c["nivel"] in SO_GENTE],
        "sem_cenario": [a for a in sorted(mudados - com_camada) if decide_o_resultado(a)],
        "importado_por": {a: quem for a in fora_do_mapa if (quem := importado_por(a, chegam, mapa))},
    }


def responder(pedido: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    return VERDE, alcance(o_que_mudou(pedido.mudou))


def main(argumentos: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="a porta do Trípode: um verbo, e a resposta em JSON")
    verbos = ap.add_subparsers(dest="verbo", required=True)
    do_alcance = verbos.add_parser("alcance", help="os cenários que uma mudança chama, por camada")
    do_alcance.add_argument("--mudou", metavar="BASE", required=True)
    try:
        rc, resposta = responder(ap.parse_args(argumentos))
    except ValueError as erro:
        rc, resposta = INVALIDO, {"erro": str(erro)}
    print(json.dumps(resposta, ensure_ascii=False, indent=1))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
