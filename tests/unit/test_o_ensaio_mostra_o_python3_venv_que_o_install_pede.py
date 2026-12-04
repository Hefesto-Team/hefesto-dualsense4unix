"""O ensaio mostra o ``python3-venv`` que o install pede, e o install cala o texto cru do venv.

Num apt sem o ``python3-venv`` (o Ubuntu de fábrica, o Mint cru), o ``ensurepip`` falta: o install
de verdade cai em «módulo venv ausente» e instala o pacote, e o ensaio prometia o plano completo
sem esse pedido root. O bloco do passo 2, recortado do ``install.sh``, roda aqui com um ``python3``
de mentira sem o ``ensurepip`` e o ``run_pkg`` de verdade no modo de ensaio.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from tests.unit.test_install_garante_deps_em_qualquer_familia import (
    BASH,
    INSTALL,
    PRELUDO,
    _bin_falso,
)

_INICIO = 'if [[ "${DRY_RUN:-0}" -eq 1 ]] && [[ ! -d "${VENV_DIR}" ]]; then\n'
_TEXTO_DO_VENV = "The virtual environment was not created successfully: ensurepip is not available"


def _recorte() -> str:
    inicio = INSTALL.index(_INICIO)
    return INSTALL[inicio:INSTALL.index("\nfi\n", inicio) + 4]


def _python_sem_ensurepip(tmp_path: Path) -> Path:
    py = tmp_path / "python3"
    vez = tmp_path / "vez"
    py.write_text(
        "#!/usr/bin/env bash\n"
        'case "$*" in\n'
        '  *"import ensurepip"*) exit 1 ;;\n'
        f'  *"-m venv"*) [ -e "{vez}" ] && exit 0\n'
        f'    touch "{vez}"; echo "{_TEXTO_DO_VENV}"; exit 1 ;;\n'
        "esac\n",
        encoding="utf-8",
    )
    py.chmod(0o755)
    return py


def _rodar(tmp_path: Path, ensaio: bool) -> subprocess.CompletedProcess[str]:
    binario = _bin_falso(tmp_path)
    roteiro = "\n".join([
        PRELUDO,
        '_faria() { printf "FARIA %s\\n" "$*"; }',
        '_faria_root() { printf "FARIA (root) %s\\n" "$*"; }',
        '_nao_faria() { printf "NÃO FARIA %s\\n" "$*"; }',
        f'DRY_RUN={1 if ensaio else 0}',
        f'VENV_DIR="{tmp_path / "venv"}"',
        f'_VENV_PYTHON="{_python_sem_ensurepip(tmp_path)}"',
        _recorte(),
    ])
    return subprocess.run(
        [BASH, "-c", roteiro], capture_output=True, text=True, timeout=60, check=False,
        env={"PATH": f"{binario}:/usr/bin:/bin", "HOME": str(tmp_path),
             "HEFESTO_FAMILIA_PACOTES": "apt", "LOG_PKG": str(tmp_path / "pkg.log")},
    )


def test_o_ensaio_sem_ensurepip_mostra_o_python3_venv(tmp_path: Path) -> None:
    """MORDIDA: o ramo do ensaio só planejava «criar o venv», sem o pacote root."""
    feito = _rodar(tmp_path, ensaio=True)
    assert feito.returncode == 0, feito.stdout + feito.stderr
    assert "FARIA (root) instalar pacote(s) com apt: python3-venv" in feito.stdout, feito.stdout
    assert not (tmp_path / "pkg.log").exists(), "o ensaio chamou o gerenciador de pacotes"


def test_o_install_nao_imprime_o_texto_cru_do_venv(tmp_path: Path) -> None:
    """MORDIDA: o ``2>/dev/null`` não calava o texto do venv, que sai no stdout."""
    feito = _rodar(tmp_path, ensaio=False)
    assert feito.returncode == 0, feito.stdout + feito.stderr
    assert "módulo venv ausente" in feito.stdout, feito.stdout
    assert _TEXTO_DO_VENV not in feito.stdout + feito.stderr, feito.stdout
