"""O gancho do ruff acha o executável em toda árvore, com o PATH do sistema.

O-GANCHO-DO-RUFF-ACHA-O-EXECUTAVEL-EM-TODA-ARVORE-01 (29/11/2026). O gancho `ruff-check` rodava
`ruff check` pelo PATH e reprovava, na worktree de agente (sem `.venv`), por não achar o
executável. Agora ele roda `scripts/ruff-da-arvore.sh`: a `.venv` da árvore do commit, senão a da
primeira árvore do mesmo repositório que a tem, senão o PATH. Tudo de mentira: o repositório e o
`ruff` são de `tmp_path`; o PATH leva só o `git`.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "ruff-da-arvore.sh"
CONFIG = RAIZ / ".pre-commit-config.yaml"

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="sem git")


def _git(onde: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(onde), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                   check=True, capture_output=True)


def _ruff_de_mentira(pasta: Path, quem: str) -> None:
    binario = pasta / "bin" / "ruff"
    binario.parent.mkdir(parents=True, exist_ok=True)
    binario.write_text(f"#!/bin/sh\necho {quem} \"$@\"\n", encoding="utf-8")
    binario.chmod(0o755)


def _arvore_com_script(onde: Path) -> None:
    (onde / "scripts").mkdir(exist_ok=True)
    shutil.copy(SCRIPT, onde / "scripts" / "ruff-da-arvore.sh")


def _rodar(onde: Path, path_extra: str = "") -> subprocess.CompletedProcess[str]:
    git = Path(shutil.which("git") or "git").parent
    ambiente = {"PATH": f"{path_extra}:{git}" if path_extra else str(git), "HOME": str(onde)}
    return subprocess.run(["bash", "scripts/ruff-da-arvore.sh", "check", "a.py"], cwd=onde,
                          env=ambiente, capture_output=True, text=True, check=False)


@pytest.fixture
def duas_arvores(tmp_path: Path) -> tuple[Path, Path]:
    principal, filha = tmp_path / "principal", tmp_path / "filha"
    principal.mkdir()
    _git(principal, "init", "-q")
    _git(principal, "commit", "-q", "--allow-empty", "-m", "base")
    _git(principal, "worktree", "add", "-q", str(filha), "-b", "voo")
    _arvore_com_script(principal)
    _arvore_com_script(filha)
    return principal, filha


def test_a_worktree_sem_venv_usa_o_ruff_da_arvore_que_tem(duas_arvores: tuple[Path, Path]) -> None:
    """MORDIDA: o script só com `exec ruff "$@"` — a worktree sem `.venv` não acha o executável."""
    principal, filha = duas_arvores
    _ruff_de_mentira(principal / ".venv", "DA-PRINCIPAL")
    feito = _rodar(filha)
    assert feito.returncode == 0, feito.stderr
    assert feito.stdout.strip() == "DA-PRINCIPAL check a.py"


def test_a_arvore_com_venv_usa_a_propria(duas_arvores: tuple[Path, Path]) -> None:
    """MORDIDA: tirar o ramo da `.venv` do topo — vale a da primeira árvore da lista."""
    principal, filha = duas_arvores
    _ruff_de_mentira(principal / ".venv", "DA-PRINCIPAL")
    _ruff_de_mentira(filha / ".venv", "DA-FILHA")
    assert _rodar(filha).stdout.strip() == "DA-FILHA check a.py"
    assert _rodar(principal).stdout.strip() == "DA-PRINCIPAL check a.py"


def test_sem_venv_em_arvore_nenhuma_vale_o_ruff_do_path(
        duas_arvores: tuple[Path, Path], tmp_path: Path) -> None:
    _, filha = duas_arvores
    _ruff_de_mentira(tmp_path / "sistema", "DO-PATH")
    assert _rodar(filha, str(tmp_path / "sistema" / "bin")).stdout.strip() == "DO-PATH check a.py"


def test_o_gancho_do_pre_commit_roda_pelo_script_da_arvore() -> None:
    """MORDIDA: voltar o `entry` para `ruff check` — o gancho depende do PATH de quem comita."""
    texto = CONFIG.read_text(encoding="utf-8")
    bloco = texto.split("- id: ruff-check", 1)[1].split("- id:", 1)[0]
    assert "entry: bash scripts/ruff-da-arvore.sh check" in bloco, bloco
    assert os.access(SCRIPT, os.X_OK)
