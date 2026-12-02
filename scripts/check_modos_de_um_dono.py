#!/usr/bin/env python3
"""check_modos_de_um_dono.py: os modos da barra da aba Jogar têm UM dono, `core/modos.py`.

Reprova, em `src/**/*.py` fora do dono:
- toda tupla, lista, conjunto ou chave de dicionário literal com duas ou mais palavras de modo
  (`dualsense`, `xbox`, `nintendo`, `nativo`/`native`, `navegacao`/`desktop`/`mouse_teclado`,
  `steam`/`steam_input`) acima do piso de cada arquivo em `docs/data/modos-fora-do-dono.csv`
  (a catraca: o piso só desce, e o arquivo que ficou abaixo dele pede o piso novo);
- toda linha que case o padrão de cópia de um conceito `modo.*` de `docs/data/donos.csv`.
Sem `src/` ou sem os registros, sai «NÃO MEDIDO», que o `portoes.sh` não conta como verde.
"""

from __future__ import annotations

import argparse
import ast
import csv
import re
import sys
from pathlib import Path

RAIZ_PADRAO = Path(__file__).resolve().parents[1]
DONO = "src/hefesto_dualsense4unix/core/modos.py"
REGISTRO = "docs/data/donos.csv"
PISO = "docs/data/modos-fora-do-dono.csv"
CABECALHO = ["conceito", "dono", "padrao_de_copia"]
CABECALHO_DO_PISO = ["arquivo", "listas"]
PREFIXO = "modo."
PALAVRAS = frozenset({
    "dualsense", "xbox", "nintendo", "nativo", "native", "navegacao", "desktop",
    "mouse_teclado", "steam", "steam_input",
})


def _fontes(raiz: Path) -> list[Path]:
    return sorted((raiz / "src").rglob("*.py"))


def listas_com_modos(arquivo: Path) -> list[tuple[int, list[str]]]:
    """``(linha, palavras)`` de cada lista literal com duas ou mais palavras de modo."""
    try:
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeDecodeError):
        return []
    achadas: list[tuple[int, list[str]]] = []
    for no in ast.walk(arvore):
        if isinstance(no, (ast.Tuple, ast.List, ast.Set)):
            itens = list(no.elts)
        elif isinstance(no, ast.Dict):
            itens = [k for k in no.keys if k is not None]
        else:
            continue
        palavras = {i.value for i in itens if isinstance(i, ast.Constant)
                    and isinstance(i.value, str)} & PALAVRAS
        if len(palavras) >= 2:
            achadas.append((no.lineno, sorted(palavras)))
    return achadas


def _ler_csv(caminho: Path, cabecalho: list[str]) -> tuple[list[dict[str, str]], str | None]:
    if not caminho.is_file():
        return [], f"NÃO MEDIDO: {caminho.name} não existe."
    with caminho.open(encoding="utf-8", newline="") as arq:
        leitor = csv.DictReader(arq)
        if leitor.fieldnames != cabecalho:
            return [], f"{caminho.name}: o cabeçalho tem de ser {','.join(cabecalho)}."
        return [{k: (v or "").strip() for k, v in linha.items()} for linha in leitor], None


def conferir_a_catraca(raiz: Path, piso: dict[str, int]) -> list[str]:
    problemas: list[str] = []
    vistos: set[str] = set()
    for fonte in _fontes(raiz):
        relativo = fonte.relative_to(raiz).as_posix()
        if relativo == DONO:
            continue
        achadas = listas_com_modos(fonte)
        permitido = piso.get(relativo, 0)
        if achadas or permitido:
            vistos.add(relativo)
        if len(achadas) > permitido:
            for linha, palavras in achadas:
                problemas.append(
                    f"{relativo}:{linha}: lista de modos escrita à mão ({', '.join(palavras)}); "
                    f"derive de {DONO} (piso do arquivo: {permitido})")
        elif len(achadas) < permitido:
            problemas.append(
                f"{relativo}: {len(achadas)} lista(s) de modos, abaixo do piso {permitido}: "
                f"desça o piso em {PISO}")
    for relativo in sorted(set(piso) - vistos):
        problemas.append(f"{PISO}: {relativo} não existe mais; tire a linha")
    return problemas


def conferir_o_registro(raiz: Path, linhas: list[dict[str, str]]) -> list[str]:
    problemas: list[str] = []
    for linha in linhas:
        conceito, dono, padrao = linha["conceito"], linha["dono"], linha["padrao_de_copia"]
        if not conceito.startswith(PREFIXO):
            continue
        arquivo, _, simbolo = dono.partition(":")
        caminho = raiz / arquivo
        if not caminho.is_file():
            problemas.append(f"{conceito}: o dono {arquivo} não existe.")
            continue
        if simbolo and not re.search(
                rf"^(def |class )?{re.escape(simbolo)}\b", caminho.read_text(encoding="utf-8"),
                re.M):
            problemas.append(f"{conceito}: {arquivo} não define {simbolo}.")
        try:
            casa = re.compile(padrao)
        except re.error as exc:
            problemas.append(f"{conceito}: o padrão de cópia não compila ({exc}).")
            continue
        for fonte in _fontes(raiz):
            relativo = fonte.relative_to(raiz).as_posix()
            if relativo == arquivo:
                continue
            for numero, texto in enumerate(fonte.read_text(encoding="utf-8").splitlines(), 1):
                if casa.search(texto):
                    problemas.append(f"{conceito}: cópia em {relativo}:{numero}, o dono é {dono}: "
                                     f"{texto.strip()[:90]}")
    return problemas


def main(argv: list[str] | None = None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--raiz", type=Path, default=RAIZ_PADRAO)
    args = analisador.parse_args(argv)
    raiz: Path = args.raiz

    if not (raiz / "src").is_dir() or not (raiz / DONO).is_file():
        print(f"NÃO MEDIDO: {raiz} não tem src/ nem o dono {DONO}.")
        return 1
    linhas, falha = _ler_csv(raiz / REGISTRO, CABECALHO)
    pisos, falha_do_piso = _ler_csv(raiz / PISO, CABECALHO_DO_PISO)
    if falha or falha_do_piso:
        print(falha or falha_do_piso)
        return 1
    if not any(linha["conceito"].startswith(PREFIXO) for linha in linhas):
        print(f"NÃO MEDIDO: {REGISTRO} não tem conceito {PREFIXO}*.")
        return 1
    piso = {p["arquivo"]: int(p["listas"]) for p in pisos}

    problemas = conferir_a_catraca(raiz, piso) + conferir_o_registro(raiz, linhas)
    if problemas:
        print(f"VERMELHO: {len(problemas)} cópia(s) dos modos fora do dono:")
        for problema in problemas:
            print(f"  {problema}")
        return 1
    print(f"ok: os modos têm um dono ({DONO}); {sum(piso.values())} lista(s) antigas no piso, "
          "nenhuma nova.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
