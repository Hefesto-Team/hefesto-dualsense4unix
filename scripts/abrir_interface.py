#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path

_RAIZ_TELA = str(Path(__file__).resolve().parents[1] / "src")
if _RAIZ_TELA not in sys.path:
    sys.path.insert(0, _RAIZ_TELA)


def main(argv: list[str] | None = None) -> int:
    from hefesto_dualsense4unix.interface import abrir

    return abrir.abrir(argv)


if __name__ == "__main__":
    sys.exit(main())
