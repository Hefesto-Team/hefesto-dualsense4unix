from __future__ import annotations

import os
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]


def test_o_shellcheck_recebe_um_arquivo_por_chamada(tmp_path: Path) -> None:
    registro = tmp_path / "chamadas"
    falso = tmp_path / "shellcheck"
    falso.write_text('#!/bin/sh\nshift 2\necho "$#" >> "$REGISTRO"\n', encoding="utf-8")
    falso.chmod(0o755)
    ambiente = {**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "REGISTRO": str(registro)}
    feito = subprocess.run(
        ["bash", "scripts/portoes.sh", "--so", "shellcheck"],
        cwd=RAIZ, env=ambiente, capture_output=True, text=True, timeout=120, check=False,
    )
    assert feito.returncode == 0, feito.stdout + feito.stderr
    chamadas = registro.read_text(encoding="utf-8").split()
    assert len(chamadas) > 10 and set(chamadas) == {"1"}
