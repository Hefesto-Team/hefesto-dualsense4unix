from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]


@pytest.mark.skipif(not (RAIZ / ".venv").is_dir(), reason="o run.sh pede a .venv do instalador")
def test_o_smoke_roda_num_lar_proprio(tmp_path: Path) -> None:
    casa = tmp_path / "casa"
    casa.mkdir()
    ambiente = {k: v for k, v in os.environ.items() if not k.startswith("XDG_")}
    ambiente.update(
        HOME=str(casa),
        XDG_CONFIG_HOME=str(casa / "config"),
        XDG_STATE_HOME=str(casa / "state"),
        XDG_DATA_HOME=str(casa / "data"),
        HEFESTO_DUALSENSE4UNIX_SMOKE_DURATION="0.5",
    )
    saida = subprocess.run(["bash", "run.sh", "--smoke"], cwd=RAIZ, env=ambiente,
                           capture_output=True, text=True, timeout=120)
    assert saida.returncode == 0, saida.stdout + saida.stderr
    assert "poll.tick" in saida.stdout
    assert list(casa.iterdir()) == []
