from __future__ import annotations

import re
from pathlib import Path

PASTA = Path(__file__).resolve().parent
DECLARA = re.compile(r"^(?:ESTIMULOS|OBSERVADORES)[ \t]*[:=]", re.M)
DE_UM_GRUPO = "extra_"


def as_pecas(pasta: Path | None = None) -> list[str]:
    achadas = [a.stem for a in (pasta or PASTA).glob("*.py") if DECLARA.search(a.read_text(encoding="utf-8"))]
    return sorted(achadas, key=lambda nome: (nome.startswith(DE_UM_GRUPO), nome))
