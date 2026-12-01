"""Sem hospedeiro da bandeja, o doctor diz o que ligar no ambiente de quem usa.

O aviso do ``check_bandeja`` só sabia a cura do COSMIC, e era o que o Linux Mint (Cinnamon), o
GNOME e o KDE liam. No Cinnamon quem hospeda o ``org.kde.StatusNotifierWatcher`` é o
``xapp-sn-watcher``, e o pacote dele tem um nome em cada família (medido nos contêineres do
Mint 22, do Arch e do Fedora 42 em 30/11/2026). O ``PATH`` do subprocesso não tem ``busctl``: o
barramento da máquina que roda a suíte fica de fora.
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


def _aviso_da_bandeja(tmp: Path, ambiente: str, gerenciador: str | None) -> str:
    binario = _path_com(tmp, gerenciador)
    feito = subprocess.run(
        [str(binario / "bash"), "-c", f'source "{DOCTOR}"; QUIET=0; check_bandeja'],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        env={"PATH": str(binario), "HOME": str(tmp), "XDG_CURRENT_DESKTOP": ambiente},
    )
    linha = next((x for x in feito.stdout.splitlines() if "StatusNotifierWatcher" in x), "")
    assert linha, feito.stdout + feito.stderr
    return linha


@pytest.mark.parametrize(
    ("gerenciador", "comando"),
    [
        ("apt-get", "sudo apt install xapp-sn-watcher"),
        ("pacman", "sudo pacman -S --needed xapp"),
        ("dnf", "sudo dnf install xapps"),
        (None, "instale o xapp-sn-watcher pela sua distribuição"),
    ],
)
def test_no_cinnamon_o_doctor_manda_ligar_o_xapp_sn_watcher(
    tmp_path: Path, gerenciador: str | None, comando: str
) -> None:
    linha = _aviso_da_bandeja(tmp_path, "X-Cinnamon", gerenciador)
    assert "xapp-sn-watcher" in linha and comando in linha, linha
    assert "COSMIC" not in linha, linha


@pytest.mark.parametrize(
    ("ambiente", "cura"),
    [
        ("COSMIC", "«Área de status»"),
        ("ubuntu:GNOME", "extensão de indicadores"),
        ("KDE", "«Bandeja do sistema»"),
        ("XFCE", "área de notificação"),
    ],
)
def test_cada_ambiente_le_a_sua_cura_e_so_o_cosmic_le_a_do_cosmic(
    tmp_path: Path, ambiente: str, cura: str
) -> None:
    linha = _aviso_da_bandeja(tmp_path, ambiente, "apt-get")
    assert cura in linha, linha
    assert ("COSMIC" in linha) == (ambiente == "COSMIC"), linha
