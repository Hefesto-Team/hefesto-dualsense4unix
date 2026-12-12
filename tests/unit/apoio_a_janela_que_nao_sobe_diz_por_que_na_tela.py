from __future__ import annotations

import subprocess
from pathlib import Path


RAIZ = Path(__file__).resolve().parents[2]
INSTALL = RAIZ / "install.sh"
SISTEMA_PY = Path("/usr/bin/python3")


def _versao_do_sistema() -> tuple[int, int]:
    saida = subprocess.run(
        [str(SISTEMA_PY), "-c", "import sys;print(sys.version_info[0], sys.version_info[1])"],
        capture_output=True, text=True, check=True, timeout=30,
    )
    maior, menor = saida.stdout.split()
    return int(maior), int(menor)


def _venv(pasta: Path, *, doente: bool) -> Path:
    venv = pasta / ".venv"
    (venv / "bin").mkdir(parents=True)
    maior, menor = _versao_do_sistema()
    if doente:
        versao = f"{maior}.{menor - 1}.9"
        (venv / "lib" / f"python{maior}.{menor - 1}").mkdir(parents=True)
    else:
        versao = f"{maior}.{menor}.0"
    (venv / "pyvenv.cfg").write_text(f"home = /usr/bin\nversion = {versao}\n", encoding="utf-8")
    (venv / "bin/python").symlink_to(SISTEMA_PY)
    return venv


def _definicoes_do_install() -> str:
    texto = INSTALL.read_text(encoding="utf-8")
    inicio = texto.index("readonly PARTIDA_DIR=")
    fim = texto.index("anotar_o_pedido_ao_servico() {", inicio)
    return 'DAEMON_UNIT_NAME="hefesto-dualsense4unix.service"\n' + texto[inicio:fim]


def _bloco_da_presenca() -> str:
    texto = INSTALL.read_text(encoding="utf-8")
    corpo = texto.index("PRESENCA_UNIT_SRC=")
    fim = texto.index('\nif [[ "${SKIP_KERNEL_WATCH}" -eq 1 ]]; then', corpo)
    return texto[corpo:fim]


def _rodar_o_install_de_mentira(
    pasta: Path, venv: Path, *, com_presenca: bool
) -> tuple[Path, subprocess.CompletedProcess[str]]:
    casa = pasta / "casa"
    casa.mkdir(parents=True)
    falsos = pasta / "bin"
    falsos.mkdir()
    systemctl = falsos / "systemctl"
    systemctl.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    systemctl.chmod(0o755)
    unidades = casa / ".config" / "systemd" / "user"
    roteiro = (
        "set -euo pipefail\n"
        'warn() { printf "WARN: %s\\n" "$*"; }\n'
        '_faria() { printf "FARIA: %s\\n" "$*"; }\n'
        f"SKIP_SYSTEMD=0\nDRY_RUN=0\nROOT_DIR='{RAIZ}'\nVENV_DIR='{venv}'\nAPP_ID=x\n"
        f"DAEMON_USER_UNIT_DIR='{unidades}'\n"
        f"{_definicoes_do_install()}\n"
        + (f"{_bloco_da_presenca()}\n" if com_presenca else "instalar_a_partida\n")
    )
    feito = subprocess.run(
        ["bash", "-c", roteiro], capture_output=True, text=True, timeout=60, check=False,
        env={"PATH": f"{falsos}:/usr/bin:/bin", "HOME": str(casa)},
    )
    assert feito.returncode == 0, feito.stdout + feito.stderr
    return casa, feito


