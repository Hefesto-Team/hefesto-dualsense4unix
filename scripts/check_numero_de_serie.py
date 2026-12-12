#!/usr/bin/env python3
"""Nenhum NÚMERO DE SÉRIE de aparelho em arquivo versionado.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]

SERIAL = re.compile(r"(?<![0-9A-Za-z_#])([0-9A-Z]{15,20})(?![0-9A-Za-z_#])")

MINIMO_DE_LETRAS = 2
MINIMO_DE_DIGITOS = 6

ISENTO = re.compile(r"(?i)serial.de.mentira|forjado|mascarar_serial\(|so_hex")

EXCLUIR_SUFIXO = {
    ".png", ".jpg", ".jpeg", ".gif", ".ico", ".mo", ".gz", ".woff", ".woff2",
    ".pdf", ".zip", ".whl", ".so",
}


def _e_endereco_de_memoria(token: str) -> bool:
    so_hex = all(c in "0123456789ABCDEF" for c in token)
    return so_hex and "000000" in token


def _mascarado(token: str) -> bool:
    return "#" in token


def arquivos_versionados() -> list[Path]:
    saida = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=str(RAIZ), capture_output=True, text=True, check=False).stdout
    fora = []
    for nome in saida.split("\n"):
        if not nome.strip():
            continue
        p = RAIZ / nome
        if p.suffix.lower() in EXCLUIR_SUFIXO or not p.is_file():
            continue
        fora.append(p)
    return fora


def acusa(caminho: Path) -> list[str]:
    try:
        texto = caminho.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return []
    achados = []
    for n, linha in enumerate(texto.split("\n"), start=1):
        if ISENTO.search(linha):
            continue
        for m in SERIAL.finditer(linha):
            token = m.group(1)
            letras = sum(c.isalpha() for c in token)
            digitos = sum(c.isdigit() for c in token)
            if letras < MINIMO_DE_LETRAS or digitos < MINIMO_DE_DIGITOS:
                continue
            if _mascarado(token) or _e_endereco_de_memoria(token):
                continue
            try:
                rel = caminho.relative_to(RAIZ).as_posix()
            except ValueError:
                rel = caminho.as_posix()
            achados.append(f"{rel}:{n}: {token[:6]}{'…' * 1} ({len(token)} caracteres)")
    return achados


def _mascara_de_exemplo() -> str:
    sys.path.insert(0, str(RAIZ / "scripts/ensaios"))
    try:
        from cor_do_plastico import mascarar_serial
    except Exception:
        return "os SEIS primeiros ficam, o resto vira `#`"
    return mascarar_serial("AB1C05D1234567890")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--forma", action="store_true",
                   help="imprime o que este portão considera um serial e sai")
    args = p.parse_args()

    if args.forma:
        print("a forma de um serial de aparelho, para este portão:")
        print(f"  {SERIAL.pattern}")
        print(f"  com pelo menos {MINIMO_DE_LETRAS} letra(s) e "
              f"{MINIMO_DE_DIGITOS} dígito(s)")
        print(f"  a máscara: {_mascara_de_exemplo()}")
        print("  isenta-se com `serial_de_mentira` ou `FORJADO` no nome da constante")
        return 0

    violacoes: list[str] = []
    for caminho in arquivos_versionados():
        violacoes.extend(acusa(caminho))

    if not violacoes:
        print("OK: nenhum número de série de aparelho em arquivo versionado.")
        return 0

    print(f"{len(violacoes)} número(s) de série de aparelho SEM MÁSCARA:")
    for v in violacoes:
        print(f"  {v}")
    print()
    print("O serial de fábrica identifica a unidade tão bem quanto o MAC,")
    print("e a regra desta casa é sobre ARQUIVO VERSIONADO — não sobre a")
    print("palavra 'MAC'. A máscara já tem dono:")
    print(f"  {_mascara_de_exemplo()}")
    print("  (`cor_do_plastico.mascarar_serial`, seis caracteres públicos)")
    print()
    print("Se o token NÃO é serial de aparelho, ponha `FORJADO` no nome, na")
    print("MESMA linha, com a razão. Isenção sem razão é ponto cego com nome")
    print("bonito — e a marca na linha de baixo não alcança nada.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
