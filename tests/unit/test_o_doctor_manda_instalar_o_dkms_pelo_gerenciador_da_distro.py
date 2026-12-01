"""Sem o ``dkms``, o doctor dá o comando de instalar do gerenciador da distro.

Os avisos do ``hid-nintendo`` e do ``rtw88_usb`` mandavam rodar ``sudo apt install dkms`` em
qualquer distro, enquanto o ``hid-playstation`` já perguntava ao ``_dkms_como_instalar`` do
``scripts/dkms_lib.sh``. O ``PATH`` do subprocesso só tem as ferramentas básicas e um dublê do
gerenciador: o ``apt-get`` e o ``dkms`` da máquina que roda a suíte ficam de fora.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
DOCTOR = RAIZ / "scripts" / "doctor.sh"
FERRAMENTAS = ("bash", "cat", "dirname", "sed", "awk", "grep", "tr", "head", "uname", "id", "env")


def _path_com(tmp: Path, gerenciador: str | None) -> Path:
    alvo = tmp / "bin"
    alvo.mkdir()
    for nome in FERRAMENTAS:
        origem = shutil.which(nome)
        if origem:
            (alvo / nome).symlink_to(origem)
    if gerenciador:
        (alvo / gerenciador).write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        (alvo / gerenciador).chmod(0o755)
    return alvo


@pytest.mark.parametrize(
    "checagem", ["check_hefesto_hid_nintendo_dkms", "check_hefesto_rtw88_usb_dkms"]
)
@pytest.mark.parametrize(
    ("gerenciador", "esperado", "proibido"),
    [
        ("pacman", "sudo pacman -S --needed dkms", "apt"),
        ("dnf", "sudo dnf install dkms", "apt"),
        ("apt-get", "sudo apt install dkms", "pacman"),
        (None, "instale o dkms pela sua distribuição", "sudo"),
    ],
)
def test_o_aviso_do_dkms_ausente_fala_o_gerenciador_da_distro(
    tmp_path: Path, checagem: str, gerenciador: str | None, esperado: str, proibido: str
) -> None:
    binario = _path_com(tmp_path, gerenciador)

    feito = subprocess.run(
        [str(binario / "bash"), "-c", f'source "{DOCTOR}"; QUIET=0; {checagem}'],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        env={"PATH": str(binario), "HOME": str(tmp_path)},
    )

    linha = next((x for x in feito.stdout.splitlines() if "dkms ausente" in x), "")
    assert esperado in linha, feito.stdout + feito.stderr
    assert proibido not in linha.split("(opcional:", 1)[-1], linha
