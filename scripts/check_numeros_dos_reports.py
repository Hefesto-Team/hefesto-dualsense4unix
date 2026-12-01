#!/usr/bin/env python3
"""check_numeros_dos_reports.py — os números dos reports HID têm dois donos (`core/ds_output_report.py` e `core/physical_report_reader.py`).

O mesmo ID, tamanho ou offset de report estava escrito à mão no backend, no uhid, no áudio por rádio e no alto-falante;
um tamanho errado é descartado pelo firmware sem erro, e uma função morre só no rádio. A catraca conta as atribuições
de módulo, fora dos dois donos, cujo NOME fala de report (`*_REPORT_ID|LEN|SIZE|USB|BT`, `*_FEATURE_ID|SIZE`,
`*_PAYLOAD_SIZE`, `*_STATUS_OFFSET`, `*_BUTTONS2_OFFSET`, `COMPRIMENTO_DO_REPORT`, `TAMANHO_DO_DEGRAU`) e cujo valor traz
um inteiro escrito à mão. Atribuição que só deriva de um nome importado do dono não conta. O piso é a conta de hoje e só
desce: acima reprova (copie do dono); abaixo também, pedindo para BAIXAR o piso.

Sem `src/` não há o que contar: sai «NÃO MEDIDO» na primeira linha, que o `portoes.sh` não conta como verde.
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
from pathlib import Path

RAIZ_PADRAO = Path(__file__).resolve().parents[1]

BASE = "src/hefesto_dualsense4unix/"

DONOS = frozenset({BASE + "core/ds_output_report.py", BASE + "core/physical_report_reader.py"})

PISO = 1

NOME_DE_REPORT = re.compile(
    r"(?i)^_?(?:[a-z0-9]+_)*(?:report_(?:id|len|size|length|usb|bt)(?:_[a-z]+)?"
    r"|feature_(?:id|size|sizes)"
    r"|payload_(?:usb_)?size|status_offset|buttons2_offset)$"
    r"|^comprimento_do_report$|^tamanho_do_degrau$"
)

EXCECOES = frozenset({"GADGET_HID_READ_GET_REPORT_ID"})


def _tem_inteiro(valor: ast.AST) -> bool:
    return any(
        isinstance(no, ast.Constant) and isinstance(no.value, int) and not isinstance(no.value, bool)
        for no in ast.walk(valor)
    )


def atribuicoes_com_o_inteiro(raiz: Path) -> list[tuple[str, int, str]]:
    """(caminho relativo, linha, nome) de cada atribuição de módulo que fala de report e traz inteiro escrito."""
    achados: list[tuple[str, int, str]] = []
    for arquivo in sorted((raiz / "src").rglob("*.py")):
        relativo = arquivo.relative_to(raiz).as_posix()
        if relativo in DONOS:
            continue
        try:
            arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, SyntaxError):
            continue
        for no in arvore.body:
            if isinstance(no, ast.Assign):
                alvos, valor = no.targets, no.value
            elif isinstance(no, ast.AnnAssign) and no.value is not None:
                alvos, valor = [no.target], no.value
            else:
                continue
            for alvo in alvos:
                if (
                    isinstance(alvo, ast.Name)
                    and alvo.id not in EXCECOES
                    and NOME_DE_REPORT.search(alvo.id)
                    and _tem_inteiro(valor)
                ):
                    achados.append((relativo, no.lineno, alvo.id))
    return achados


def main(argv: list[str] | None = None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--raiz", type=Path, default=RAIZ_PADRAO)
    analisador.add_argument("--piso", type=int, default=PISO)
    analisador.add_argument("--listar", action="store_true", help="imprime cada atribuição achada")
    args = analisador.parse_args(argv)

    if not (args.raiz / "src").is_dir():
        print(f"NÃO MEDIDO: {args.raiz} não tem src/ para contar.")
        return 1

    achados = atribuicoes_com_o_inteiro(args.raiz)
    if args.listar:
        for relativo, numero, nome in achados:
            print(f"{relativo}:{numero} {nome}")

    total = len(achados)
    por_arquivo: dict[str, int] = {}
    for relativo, _, _ in achados:
        por_arquivo[relativo] = por_arquivo.get(relativo, 0) + 1
    if total > args.piso:
        print(
            f"VERMELHO: {total} atribuição(ões) de report com inteiro escrito à mão fora dos donos "
            f"(piso {args.piso}). Importe de core/ds_output_report.py ou core/physical_report_reader.py."
        )
        for relativo, quantas in sorted(por_arquivo.items()):
            print(f"  {relativo}: {quantas}")
        return 1
    if total < args.piso:
        print(
            f"VERMELHO: só {total} atribuição(ões) de report com inteiro à mão, e o piso diz {args.piso}. "
            f"Baixe PISO para {total} em scripts/check_numeros_dos_reports.py: a catraca só desce."
        )
        return 1
    print(f"ok: {total} atribuição(ões) de report com inteiro à mão fora dos donos (piso {args.piso}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
