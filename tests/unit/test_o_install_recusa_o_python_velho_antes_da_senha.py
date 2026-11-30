"""O-INSTALL-RECUSA-O-PYTHON-VELHO-ANTES-DA-SENHA-E-DIZ-QUAL-PEDIR-01: antes da senha.

O trecho do `install.sh` entre a escolha do formato e o `acquire_sudo` roda aqui de verdade,
com um Python de mentira que diz a versão e um `acquire_sudo` que grava a chamada.
MORDIDAS (a rodar em 30/11): tirar a chamada de `conferir_o_python_do_sistema` reprova o caso
do 3.9 (o `acquire_sudo` é chamado); trocar `menor < 10` por `menor < 9` reprova o 3.9.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
FONTE = (RAIZ / "install.sh").read_text(encoding="utf-8")


def _trecho_antes_da_senha() -> str:
    inicio = FONTE.index('readonly PYTHON_MINIMO="3.10"')
    marca = "\nacquire_sudo\n"
    return FONTE[inicio:FONTE.index(marca, inicio) + len(marca)]


def _dubles(tmp_path: Path, lida: str | None) -> Path:
    py = tmp_path / "python-de-mentira"
    if lida is None:
        py.write_text("#!/bin/sh\nexit 127\n", encoding="utf-8")
    else:
        py.write_text(f"#!/bin/sh\nprintf '%s\\n' '{lida}'\n", encoding="utf-8")
    py.chmod(0o755)
    return py


def _rodar(tmp_path: Path, lida: str | None, formato: str = "native",
           ensaio: int = 0) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    py = _dubles(tmp_path, lida)
    senha = tmp_path / "senha-pedida"
    roteiro = "\n".join([
        "set -euo pipefail",
        "die() { printf '\\nERRO: %s\\n' \"$*\" >&2; exit 1; }",
        f"python_do_sistema() {{ printf '%s\\n' '{py}'; }}",
        f"acquire_sudo() {{ printf 'pediu\\n' >> '{senha}'; }}",
        f"FORMAT='{formato}'\nDRY_RUN={ensaio}",
        _trecho_antes_da_senha(),
        "printf 'passou da senha\\n'",
    ])
    feito = subprocess.run(
        ["bash", "-c", roteiro], capture_output=True, text=True, timeout=30, check=False,
        env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path),
             "XDG_RUNTIME_DIR": str(tmp_path / "run")},
    )
    pedidos = senha.read_text(encoding="utf-8").splitlines() if senha.exists() else []
    return feito, pedidos


@pytest.mark.parametrize("lida", ["3.9", "3.8", "2.7"])
@pytest.mark.parametrize("ensaio", [0, 1])
def test_o_python_velho_para_antes_da_senha_e_diz_as_duas_versoes(
    tmp_path: Path, lida: str, ensaio: int
) -> None:
    feito, pedidos = _rodar(tmp_path, lida, ensaio=ensaio)
    assert feito.returncode != 0, feito
    assert pedidos == []
    assert "passou da senha" not in feito.stdout
    assert f"Python {lida}" in feito.stderr and "3.10" in feito.stderr, feito.stderr
    assert "nenhuma senha foi pedida" in feito.stderr


@pytest.mark.parametrize("lida", ["3.10", "3.12", "3.13", "4.0"])
def test_o_python_que_serve_passa_e_a_senha_e_pedida(tmp_path: Path, lida: str) -> None:
    feito, pedidos = _rodar(tmp_path, lida)
    assert feito.returncode == 0, feito
    assert pedidos == ["pediu"]


def test_o_python_que_nao_roda_para_antes_da_senha(tmp_path: Path) -> None:
    feito, pedidos = _rodar(tmp_path, None)
    assert feito.returncode != 0, feito
    assert pedidos == []
    assert "não roda" in feito.stderr and "3.10" in feito.stderr


def test_o_flatpak_nao_passa_pela_conferencia(tmp_path: Path) -> None:
    feito, pedidos = _rodar(tmp_path, "3.9", formato="flatpak")
    assert feito.returncode == 0, feito
    assert pedidos == ["pediu"]


def test_a_conferencia_vem_depois_do_formato_e_antes_do_unico_pedido_de_senha() -> None:
    chamada = '[[ "${FORMAT}" == "flatpak" ]] || conferir_o_python_do_sistema\n'
    assert FONTE.count(chamada) == 1
    escolhido = FONTE.index("Formato escolhido")
    assert escolhido < FONTE.index(chamada) < FONTE.index("\nacquire_sudo\n")
    assert FONTE.count("\nacquire_sudo\n") == 1
