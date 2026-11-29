"""O nome da máquina onde se trabalha não fica escrito em arquivo versionado.

A régua de autoria já lê um termo vedado em qualquer caixa (`1 re:(?i)...`). Aqui o termo é
o `hostname` de quem roda o teste, montado em tempo de execução: o repositório não o carrega.
"""
from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
REGUA = RAIZ / "scripts" / "check_autoria.py"
NOME = socket.gethostname().split(".")[0]

pytestmark = pytest.mark.skipif(
    len(NOME) < 4, reason="nome de máquina curto demais para ser termo vedado sem falso positivo"
)


def _arvore(onde: Path) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "AUTORIA_"))}
    env.update(
        AUTORIA_VEDADOS=f"1 re:(?i){re.escape(NOME)}",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
    )
    return subprocess.run(
        [sys.executable, str(REGUA), "arvore"],
        cwd=onde, env=env, capture_output=True, text=True, check=False,
    )


def test_a_arvore_nao_carrega_o_nome_da_maquina() -> None:
    p = _arvore(RAIZ)
    assert p.returncode == 0, p.stdout[-1500:] + p.stderr[-500:]


@pytest.mark.parametrize("escrito", [NOME, NOME.lower(), NOME.upper(), f"Nintendo {NOME} #2"])
def test_a_regua_acha_o_nome_em_qualquer_caixa_e_nao_o_repete(
    tmp_path: Path, escrito: str
) -> None:
    subprocess.run(
        ["git", "init", "-q", str(tmp_path)],
        check=True, env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull},
    )
    (tmp_path / "fixture.txt").write_text(f"limpa\nalias {escrito}\n", encoding="utf-8")
    p = _arvore(tmp_path)
    assert p.returncode == 1, p.stdout + p.stderr
    assert "fixture.txt:2: termo da lista (nível 1)" in p.stdout
    assert NOME.lower() not in (p.stdout + p.stderr).lower()
