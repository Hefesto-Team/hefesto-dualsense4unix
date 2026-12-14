import os
import subprocess
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "rodar-a-suite.sh"


def _pasta(raiz: Path, nome: str, horas: float) -> Path:
    pasta = raiz / nome
    (pasta / "dentro").mkdir(parents=True)
    (pasta / "dentro" / "lote-000.log").write_text("FAILED x\n")
    quando = time.time() - horas * 3600
    os.utime(pasta, (quando, quando))
    return pasta


def _rodar(raiz: Path, usuario: str) -> None:
    ambiente = {**os.environ, "RAIZ_DO_TMP": str(raiz), "LISTAR_O_WEBKIT": "1", "USER": usuario}
    feito = subprocess.run(
        ["bash", str(SCRIPT), "tests/conftest.py"],
        cwd=RAIZ, env=ambiente, capture_output=True, text=True, timeout=60,
    )
    assert feito.returncode == 0, feito.stderr


def test_a_pasta_de_mais_de_um_dia_some_e_a_de_hoje_fica(tmp_path):
    tmp_path = tmp_path / "tmp"
    tmp_path.mkdir()
    velha = _pasta(tmp_path, "suite-velha1", 30)
    nova = _pasta(tmp_path, "suite-nova01", 2)
    outra = _pasta(tmp_path, "outra-coisa", 30)
    _rodar(tmp_path, os.environ.get("USER") or subprocess.run(
        ["id", "-un"], capture_output=True, text=True).stdout.strip())
    assert not velha.exists()
    assert nova.exists()
    assert outra.exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["outra-coisa", "suite-nova01"]


def test_a_pasta_velha_de_outro_usuario_fica(tmp_path):
    velha = _pasta(tmp_path, "suite-velha2", 30)
    _rodar(tmp_path, "root")
    assert velha.exists()
