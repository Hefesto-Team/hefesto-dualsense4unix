#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
KIT = RAIZ / "src" / "hefesto_dualsense4unix" / "mods" / "kit"
O_QUE_VAI = ((KIT / "hefesto_mod.py", "hefesto_mod.py"), (KIT / "molde" / "ci.yml.molde", ".github/workflows/ci.yml"))


def o_que_muda(pasta: Path) -> list[tuple[Path, Path]]:
    return [(origem, pasta / destino) for origem, destino in O_QUE_VAI
            if not (pasta / destino).is_file() or (pasta / destino).read_bytes() != origem.read_bytes()]


def principal(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Leva a conferência a uma extensão que já existe: o kit e o fluxo do GitHub.")
    ap.add_argument("pastas", nargs="+", type=Path)
    ap.add_argument("--valer", action="store_true", help="grava; sem isto, só mostra o que mudaria")
    a = ap.parse_args(argv)
    ruim = 0
    for pasta in a.pastas:
        if not (pasta / "hefesto-mod.json").is_file():
            print(f"{pasta}: não é uma extensão (falta o hefesto-mod.json); nada mudou")
            ruim = 1
            continue
        muda = o_que_muda(pasta)
        if not muda:
            print(f"{pasta}: já tem a conferência em dia")
        for origem, destino in muda:
            if a.valer:
                destino.parent.mkdir(parents=True, exist_ok=True)
                destino.write_bytes(origem.read_bytes())
            print(f"{pasta}: {'gravei' if a.valer else 'mudaria'} {destino.relative_to(pasta)}")
        if muda and a.valer:
            print(f"{pasta}: confira com `python3 hefesto_mod.py conferir` e grave com um commit seu")
    return ruim


if __name__ == "__main__":
    sys.exit(principal())
