"""O passo 8 do install acha a extensão de indicadores do GNOME pelo id de cada distro.

O Ubuntu empacota a extensão como ``ubuntu-appindicators@ubuntu.com``; o Arch e o Fedora, pelo
pacote ``gnome-shell-extension-appindicator``, como ``appindicatorsupport@rgcjonas.gmail.com``
(medido no ``archlinux:latest`` em 30/11/2026). O passo só conhecia o id do Ubuntu: no Arch com a
extensão instalada e ligada ele mandava instalar pelo site. O ``gnome-extensions`` é um dublê.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from tests.unit.test_install_garante_deps_em_qualquer_familia import INSTALL, PRELUDO, _roda

ID_UBUNTU = "ubuntu-appindicators@ubuntu.com"
ID_DE_ORIGEM = "appindicatorsupport@rgcjonas.gmail.com"


def _o_passo() -> str:
    inicio = INSTALL.index('step "8/11" "GNOME: extension AppIndicator (tray icon)"')
    fim = INSTALL.index("readonly APPLET_BIN=", inicio)
    return INSTALL[inicio:fim]


def _rodar(tmp: Path, *, instaladas: list[str], ligadas: list[str], familia: str = "pacman") -> str:
    binario = tmp / "bin"
    binario.mkdir()
    log = tmp / "ligou.log"
    lista_ligadas = " ".join(ligadas) or "''"
    lista_instaladas = " ".join(instaladas) or "''"
    (binario / "gnome-extensions").write_text(
        "#!/bin/bash\n"
        'case "$1 ${2:-}" in\n'
        f"  'list --enabled') printf '%s\\n' {lista_ligadas} ;;\n"
        f"  'list ') printf '%s\\n' {lista_instaladas} ;;\n"
        f'  enable*) echo "$2" >> {log} ;;\n'
        "esac\n",
        encoding="utf-8",
    )
    (binario / "gnome-extensions").chmod(0o755)
    corpo = "\n".join(
        [
            "step() { :; }",
            '_faria() { echo "FARIA $*"; }',
            "DRY_RUN=0",
            _o_passo(),
            f'if [[ -f {log} ]]; then sed "s/^/LIGOU /" {log}; fi',
        ]
    )
    feito = _roda(
        corpo,
        preludo=PRELUDO,
        env={
            "XDG_CURRENT_DESKTOP": "GNOME",
            "HEFESTO_FAMILIA_PACOTES": familia,
            "PATH": f"{binario}:{os.environ['PATH']}",
        },
    )
    assert feito.returncode == 0, feito.stdout + feito.stderr
    return feito.stdout


@pytest.mark.parametrize("ext_id", [ID_UBUNTU, ID_DE_ORIGEM])
def test_a_extensao_ligada_de_qualquer_distro_basta(tmp_path: Path, ext_id: str) -> None:
    saida = _rodar(tmp_path, instaladas=[ext_id], ligadas=[ext_id])

    assert f"já habilitada ({ext_id})" in saida, saida
    assert "não instalada" not in saida, saida


def test_a_extensao_do_arch_instalada_e_desligada_e_ligada(tmp_path: Path) -> None:
    saida = _rodar(tmp_path, instaladas=[ID_DE_ORIGEM], ligadas=[])

    assert f"LIGOU {ID_DE_ORIGEM}" in saida, saida


@pytest.mark.parametrize(
    ("familia", "comando"),
    [
        ("pacman", "sudo pacman -S gnome-shell-extension-appindicator"),
        ("dnf", "sudo dnf install gnome-shell-extension-appindicator"),
        ("apt", "sudo apt install gnome-shell-extension-appindicator"),
    ],
)
def test_sem_extensao_diz_o_pacote_da_distro(tmp_path: Path, familia: str, comando: str) -> None:
    saida = _rodar(tmp_path, instaladas=[], ligadas=[], familia=familia)

    assert "não instalada" in saida and comando in saida, saida
    assert "LIGOU" not in saida, saida
