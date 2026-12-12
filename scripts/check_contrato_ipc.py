#!/usr/bin/env python3
import ast
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SERVIDOR = RAIZ / "src/hefesto_dualsense4unix/daemon/ipc_server.py"
DOCUMENTO = RAIZ / "docs/protocol/ipc-unix-socket.md"


def do_codigo() -> set[tuple[str, str]]:
    return {
        (chave.value, valor.attr)
        for no in ast.walk(ast.parse(SERVIDOR.read_text(encoding="utf-8")))
        if isinstance(no, ast.Assign)
        and isinstance(no.value, ast.Dict)
        and any(isinstance(a, ast.Attribute) and a.attr == "_handlers" for a in no.targets)
        for chave, valor in zip(no.value.keys, no.value.values, strict=True)
        if isinstance(chave, ast.Constant) and isinstance(valor, ast.Attribute)
    }


def do_documento() -> set[tuple[str, str]]:
    return set(re.findall(r"(?m)^\| `([^`]+)` \| `(_handle_\w+)` \|", DOCUMENTO.read_text(encoding="utf-8")))


def main() -> int:
    codigo, documento = do_codigo(), do_documento()
    if not codigo:
        print("nenhum método lido do código: o conferidor quebrou")
        return 1
    for metodo, funcao in sorted(codigo - documento):
        print(f"falta no documento: {metodo} ({funcao})")
    for metodo, funcao in sorted(documento - codigo):
        print(f"não existe mais no código: {metodo} ({funcao})")
    return int(codigo != documento)


if __name__ == "__main__":
    sys.exit(main())
