#!/usr/bin/env python3
"""check_numeros_da_sony.py — os números da Sony têm um dono só (`core/numeros_da_sony.py`).

O VID e os PIDs do DualSense estavam escritos à mão em quinze módulos, com conjuntos que divergiam.
A catraca conta as LINHAS de `src/**/*.py` com o literal `0x…` fora do dono; a segunda conta as
constantes de texto ou inteiras (pela árvore sintática, sem docstring) com a forma em texto da
identidade: o hex de Sony, Microsoft e Nintendo, o `02fe` do `uniq`, o `hefesto-vpad` do `phys`.
Os AVULSOS (o broker e os módulos que o instalador roda como script só com a biblioteca padrão)
não importam o pacote: ficam fora das duas contas, e o teste da árvore prende a cópia ao dono.
O piso de cada conta só desce: acima reprova (copie do dono); abaixo também, pedindo para BAIXAR.
Sem `src/`: «NÃO MEDIDO», que não é verde.
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
from pathlib import Path

RAIZ_PADRAO = Path(__file__).resolve().parents[1]

DONO = "src/hefesto_dualsense4unix/core/numeros_da_sony.py"

AVULSOS = frozenset(
    "src/hefesto_dualsense4unix/" + caminho
    for caminho in (
        "broker/hidraw_broker.py",
        "integrations/audio_ks_dualsense.py",
        "integrations/exame_da_mesa.py",
        "integrations/kernel_cmdline.py",
        "integrations/quem_o_jogo_le.py",
        "integrations/steam_launch_options.py",
        "utils/memoria_dos_controles.py",
    )
)

FORA_DA_CONTA = AVULSOS | {DONO}

PISO = 5

PISO_DO_TEXTO = 14

LITERAL = re.compile(r"0x054[cC]|0x0[cC][eE]6|0x0[dD][fF]2")

FORMA_EM_TEXTO = re.compile(
    r"(?i)(?<![0-9a-f])(054c|0ce6|0df2|045e|028e|057e|05c4|09cc|02fe)(?![0-9a-f])|hefesto-vpad"
)

INTEIROS_DO_DONO = frozenset({0x045E, 0x028E, 0x057E, 0x2009})


def linhas_com_o_literal(raiz: Path) -> list[tuple[str, int]]:
    """(caminho relativo, número da linha) de cada linha com o literal, fora do dono."""
    achados: list[tuple[str, int]] = []
    for arquivo in sorted((raiz / "src").rglob("*.py")):
        relativo = arquivo.relative_to(raiz).as_posix()
        if relativo in FORA_DA_CONTA:
            continue
        try:
            texto = arquivo.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for numero, linha in enumerate(texto.splitlines(), start=1):
            if LITERAL.search(linha):
                achados.append((relativo, numero))
    return achados


def _docstrings(arvore: ast.AST) -> set[int]:
    achados: set[int] = set()
    for no in ast.walk(arvore):
        if isinstance(no, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            corpo = no.body
            if (
                corpo
                and isinstance(corpo[0], ast.Expr)
                and isinstance(corpo[0].value, ast.Constant)
                and isinstance(corpo[0].value.value, str)
            ):
                achados.add(id(corpo[0].value))
    return achados


def linhas_com_a_forma_em_texto(raiz: Path) -> list[tuple[str, int]]:
    """(caminho relativo, número da linha) de cada constante de texto ou inteira com a forma, fora do dono."""
    achados: set[tuple[str, int]] = set()
    for arquivo in sorted((raiz / "src").rglob("*.py")):
        relativo = arquivo.relative_to(raiz).as_posix()
        if relativo in FORA_DA_CONTA:
            continue
        try:
            texto = arquivo.read_text(encoding="utf-8")
            arvore = ast.parse(texto)
        except (OSError, UnicodeDecodeError, SyntaxError):
            continue
        docstrings = _docstrings(arvore)
        for no in ast.walk(arvore):
            if not isinstance(no, ast.Constant) or id(no) in docstrings:
                continue
            valor = no.value
            if isinstance(valor, str) and FORMA_EM_TEXTO.search(valor):
                achados.add((relativo, no.lineno))
            elif isinstance(valor, int) and not isinstance(valor, bool) and valor in INTEIROS_DO_DONO:
                trecho = ast.get_source_segment(texto, no) or ""
                if trecho.lower().startswith("0x"):
                    achados.add((relativo, no.lineno))
    return sorted(achados)


def _veredito(rotulo: str, total: int, piso: int, nome_do_piso: str, por_arquivo: dict[str, int]) -> int:
    if total > piso:
        print(
            f"VERMELHO: {total} linha(s) com {rotulo} fora de {DONO} (piso {piso}). "
            "Importe do dono em vez de escrever o literal."
        )
        for relativo, quantas in sorted(por_arquivo.items()):
            print(f"  {relativo}: {quantas}")
        return 1
    if total < piso:
        print(
            f"VERMELHO: só {total} linha(s) com {rotulo} fora do dono, e o piso diz {piso}. "
            f"Baixe {nome_do_piso} para {total} em scripts/check_numeros_da_sony.py: a catraca só desce."
        )
        return 1
    print(f"ok: {total} linha(s) com {rotulo} fora do dono, em {len(por_arquivo)} arquivo(s) (piso {piso}).")
    return 0


def _por_arquivo(achados: list[tuple[str, int]]) -> dict[str, int]:
    contagem: dict[str, int] = {}
    for relativo, _ in achados:
        contagem[relativo] = contagem.get(relativo, 0) + 1
    return contagem


def main(argv: list[str] | None = None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--raiz", type=Path, default=RAIZ_PADRAO)
    analisador.add_argument("--piso", type=int, default=PISO)
    analisador.add_argument("--piso-do-texto", type=int, default=PISO_DO_TEXTO)
    analisador.add_argument("--listar", action="store_true", help="imprime cada linha achada")
    args = analisador.parse_args(argv)

    if not (args.raiz / "src").is_dir():
        print(f"NÃO MEDIDO: {args.raiz} não tem src/ para contar.")
        return 1

    achados = linhas_com_o_literal(args.raiz)
    em_texto = linhas_com_a_forma_em_texto(args.raiz)

    if args.listar:
        for relativo, numero in achados:
            print(f"{relativo}:{numero}")
        for relativo, numero in em_texto:
            print(f"{relativo}:{numero} (texto)")

    primeiro = _veredito("o número da Sony", len(achados), args.piso, "PISO", _por_arquivo(achados))
    segundo = _veredito(
        "a forma em texto da identidade", len(em_texto), args.piso_do_texto, "PISO_DO_TEXTO", _por_arquivo(em_texto)
    )
    return 1 if primeiro or segundo else 0


if __name__ == "__main__":
    sys.exit(main())
