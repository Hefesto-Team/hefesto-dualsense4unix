#!/usr/bin/env python3
"""check_a_fonte_gera_a_tela.py [ref…] [--publicada] — monta a árvore só com o que o git guarda na ref e gera a tela.
"""
from __future__ import annotations

import argparse
import io
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
GERAR = "src/hefesto_dualsense4unix/interface/gerar.py"
TETO_S = 300
CONHECIDAS = {"v0.9.5.9": ("assets/control-svg/steam.svg", "27/12/2026", "0.9.6.0")}


def _git(raiz: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(raiz), *args], capture_output=True, check=True).stdout


def a_publicada(raiz: Path) -> str:
    linhas = _git(raiz, "for-each-ref", "--sort=-creatordate",
                  "--format=%(if)%(contents:signature)%(then)%(refname:strip=2)%(end)", "refs/tags/v[0-9]*")
    return next((linha for linha in linhas.decode().splitlines() if linha), "")


def erro_da_fonte(raiz: Path, ref: str) -> str:
    with tempfile.TemporaryDirectory(prefix="hef-fonte-") as pasta:
        with tarfile.open(fileobj=io.BytesIO(_git(raiz, "archive", "--format=tar", ref))) as pacote:
            pacote.extractall(pasta, filter="data")
        ambiente = {c: v for c, v in os.environ.items() if not c.startswith(("PYTHON", "HEFESTO_"))}
        feito = subprocess.run(
            [sys.executable, str(Path(pasta, GERAR))], cwd=pasta, capture_output=True, text=True, check=False,
            timeout=TETO_S, env={**ambiente, "PYTHONDONTWRITEBYTECODE": "1"})
        if feito.returncode == 0:
            return ""
        return ((feito.stderr or feito.stdout).strip().splitlines() or ["sem saída"])[-1].replace(pasta, "")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ref", nargs="*")
    p.add_argument("--publicada", action="store_true", help="confere também a tag assinada mais recente")
    p.add_argument("--raiz", type=Path, default=RAIZ)
    a = p.parse_args(argv)
    refs = a.ref or ([] if a.publicada else ["HEAD"])
    tag = ""
    if a.publicada:
        tag = a_publicada(a.raiz)
        if not tag:
            print("não medido: nenhuma tag assinada neste clone (git fetch --tags)", file=sys.stderr)
            return 75
        refs.append(tag)
    ruins = 0
    for ref in refs:
        erro = erro_da_fonte(a.raiz, ref)
        falta, desde, cura = CONHECIDAS.get(ref, ("", "", "")) if ref == tag else ("", "", "")
        conhecido = bool(falta) and falta in erro
        ruins += bool(erro) and not conhecido
        nota = f" (conhecido desde {desde}; a cura sai na {cura})" if conhecido else ""
        print(f"{ref}: {'a tela não sai da fonte: ' + erro + nota if erro else 'a tela sai da fonte'}")
    return 1 if ruins else 0


if __name__ == "__main__":
    sys.exit(main())
