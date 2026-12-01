"""O ``install_fonts.sh --uninstall`` diz o comando de remover do gerenciador da distro.

Medido em 30/11/2026 no contêiner ``archlinux:latest``: o install das fontes já usava o pacman
(``ttf-jetbrains-mono``), e o uninstall mandava rodar ``sudo apt remove``, que não existe no Arch.
O ``PATH`` do subprocesso só tem as ferramentas do caso e um dublê do gerenciador.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
FONTS = RAIZ / "scripts" / "install_fonts.sh"
FERRAMENTAS = ("bash", "rm", "tr", "grep", "cat", "dirname", "env")


def _path_com(tmp: Path, gerenciador: str | None) -> Path:
    alvo = tmp / "bin"
    alvo.mkdir()
    for nome in FERRAMENTAS:
        origem = shutil.which(nome)
        assert origem, nome
        (alvo / nome).symlink_to(origem)
    duble = {
        "fc-list": "#!/bin/sh\nprintf 'JetBrains Mono\\nSpace Grotesk\\n'\n",
        "fc-cache": "#!/bin/sh\nexit 0\n",
    }
    if gerenciador:
        duble[gerenciador] = "#!/bin/sh\nexit 99\n"
    for nome, corpo in duble.items():
        (alvo / nome).write_text(corpo, encoding="utf-8")
        (alvo / nome).chmod(0o755)
    return alvo


@pytest.mark.parametrize(
    ("gerenciador", "esperado", "proibido"),
    [
        ("pacman", "sudo pacman -R ttf-jetbrains-mono", "apt"),
        ("dnf", "sudo dnf remove jetbrains-mono-fonts", "apt"),
        ("apt-get", "sudo apt remove fonts-space-grotesk-ttf fonts-jetbrains-mono", "pacman"),
        (None, "gerenciador de pacotes da sua distribuição", "sudo"),
    ],
)
def test_o_uninstall_das_fontes_fala_o_gerenciador_da_distro(
    tmp_path: Path, gerenciador: str | None, esperado: str, proibido: str
) -> None:
    lar = tmp_path / "lar"
    (lar / ".local" / "share" / "fonts" / "hefesto-dualsense4unix").mkdir(parents=True)
    binario = _path_com(tmp_path, gerenciador)

    feito = subprocess.run(
        [str(binario / "bash"), str(FONTS), "--uninstall"],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        env={"PATH": str(binario), "HOME": str(lar), "LANG": os.environ.get("LANG", "C.UTF-8")},
    )

    linha = next((x for x in feito.stdout.splitlines() if "para tirá-las" in x), "")
    assert feito.returncode == 0, feito.stderr
    assert esperado in linha, feito.stdout
    assert proibido not in linha, feito.stdout
    assert not (lar / ".local" / "share" / "fonts" / "hefesto-dualsense4unix").exists()
