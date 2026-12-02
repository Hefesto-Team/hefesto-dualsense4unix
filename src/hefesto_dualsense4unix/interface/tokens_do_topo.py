from __future__ import annotations

import pathlib
import re

TOPO = pathlib.Path(__file__).resolve().parent / "topo.html"

_RAIZ_DO_TOPO = re.compile(r":root\s*\{(.*?)\}", re.S)


def token_do_topo(nome: str) -> str:
    raiz = _RAIZ_DO_TOPO.search(TOPO.read_text(encoding="utf-8"))
    achado = re.search(rf"--{re.escape(nome)}\s*:\s*([^;]+);", raiz.group(1)) if raiz else None
    if achado is None:
        raise KeyError(f"o `:root` de topo.html não tem o token --{nome}")
    return achado.group(1).strip()
