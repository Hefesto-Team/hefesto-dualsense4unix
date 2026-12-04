"""Sem hospedeiro da bandeja, o doctor diz o que ligar no ambiente de quem usa.

O aviso do ``check_bandeja`` só sabia a cura do COSMIC, e era o que o Linux Mint (Cinnamon), o
GNOME e o KDE liam. No Cinnamon quem hospeda o ``org.kde.StatusNotifierWatcher`` é o
``xapp-sn-watcher``, e o pacote dele tem um nome em cada família (medido nos contêineres do
Mint 22, do Arch e do Fedora 42 em 30/11/2026). No Mint o watcher vem no ``libxapp1`` e no
``xapps-common``, e o ``xapp-sn-watcher`` do Ubuntu quebra o dpkg (04/12/2026); com o binário no
disco, não há pacote a pedir. O ``PATH`` sem ``busctl`` deixa o barramento da máquina de fora.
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


_UBUNTU = 'ID=ubuntu\nID_LIKE=debian\nVERSION_ID="24.04"\n'
_MINT = 'ID=linuxmint\nID_LIKE="ubuntu debian"\nVERSION_ID="22"\n'


def _aviso_da_bandeja(tmp: Path, ambiente: str, gerenciador: str | None,
                      os_release: str = _UBUNTU, watcher: str | None = None) -> str:
    binario = _path_com(tmp, gerenciador)
    raiz = tmp / "raiz"
    raiz.mkdir()
    if watcher:
        (raiz / watcher).parent.mkdir(parents=True)
        (raiz / watcher).write_text("#!/bin/sh\n", encoding="utf-8")
        (raiz / watcher).chmod(0o755)
    (tmp / "os-release").write_text(os_release, encoding="utf-8")
    feito = subprocess.run(
        [str(binario / "bash"), "-c", f'source "{DOCTOR}"; QUIET=0; check_bandeja'],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        env={"PATH": str(binario), "HOME": str(tmp), "XDG_CURRENT_DESKTOP": ambiente,
             "HEFESTO_RAIZ_DO_SISTEMA": str(raiz), "HEFESTO_OS_RELEASE": str(tmp / "os-release")},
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


def test_no_mint_sem_o_watcher_o_doctor_nao_pede_o_pacote_do_ubuntu(tmp_path: Path) -> None:
    """MORDIDA: o ``apt install xapp-sn-watcher`` do Ubuntu quebra o dpkg no Mint 22."""
    linha = _aviso_da_bandeja(tmp_path, "X-Cinnamon", "apt-get", os_release=_MINT)
    assert "apt install xapp-sn-watcher" not in linha, linha
    assert "sudo apt install --reinstall libxapp1 xapps-common" in linha, linha


@pytest.mark.parametrize(
    "watcher",
    ["usr/lib/x86_64-linux-gnu/xapps/xapp-sn-watcher", "usr/lib/xapps/xapp-sn-watcher",
     "usr/libexec/xapps/xapp-sn-watcher"],
)
def test_com_o_watcher_no_disco_o_doctor_so_manda_liga_lo(tmp_path: Path, watcher: str) -> None:
    """MORDIDA: com o binário já instalado, o conselho trazia um comando de pacote."""
    linha = _aviso_da_bandeja(tmp_path, "X-Cinnamon", "apt-get", os_release=_MINT,
                              watcher=watcher)
    assert "Aplicativos de inicialização e saia e entre na sessão" in linha, linha
    assert "sudo" not in linha and "instale" not in linha, linha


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
