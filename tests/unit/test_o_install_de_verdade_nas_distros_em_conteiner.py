"""O install de verdade (o ensaio e o real) num contêiner de cada distro, pelo P3 da escada.

O ``p3-conteiner.sh`` cobra o ``--dry-run`` limpo, o install como usuária comum, cada nome de
pacote da tabela do install no repositório da distro, nenhum comando de outro gerenciador e,
com a área de trabalho de fábrica da distro declarada, nenhuma cura do COSMIC no doctor.
Precisa de docker e rede e leva minutos: só roda com ``HEFESTO_CONTEINER_DE_VERDADE=1``, nunca na
suíte comum; ``HEFESTO_CONTEINER_REF`` escolhe a árvore. A imagem do Mint traz o os-release do
Ubuntu: o P3 instala o ``base-files`` do repositório do Mint antes de medir, e a régua cobra que
o install viu ``ID=linuxmint``. O ``rc_uninstall`` fica de fora: sem o
``systemd-udevd`` no contêiner, o ``udevadm control`` falha em toda imagem.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
P3 = RAIZ / "scripts" / "maquina-limpa" / "p3-conteiner.sh"
MARCAS = (
    "rc_ensaio=0",
    "fim_do_ensaio=1",
    "rc_install=0",
    "nomes_inexistentes=0",
    "conselhos_de_outra_familia=0",
    "conselhos_de_outro_ambiente=0",
)
IDENTIDADES = {
    "archlinux:latest": "distro=arch ",
    "linuxmintd/mint22-amd64": "distro=linuxmint 22 ",
}
IMAGENS = tuple(IDENTIDADES)


def test_o_p3_confere_cada_marca_da_regua() -> None:
    """Sem docker: o P3 imprime e cobra cada marca que a régua lê."""
    texto = P3.read_text(encoding="utf-8")
    for marca in MARCAS:
        chave = marca.split("=", 1)[0]
        assert f'echo "{chave}=' in texto, chave
        assert marca in texto, marca
    assert 'echo "distro=' in texto
    assert "base-files=" in texto


@pytest.mark.skipif(
    os.environ.get("HEFESTO_CONTEINER_DE_VERDADE") != "1" or shutil.which("docker") is None,
    reason="o install de verdade em contêiner só roda com docker e HEFESTO_CONTEINER_DE_VERDADE=1",
)
@pytest.mark.parametrize("imagem", IMAGENS)
def test_o_install_de_verdade_passa_na_distro(tmp_path: Path, imagem: str) -> None:
    saida = tmp_path / "p3"
    feito = subprocess.run(
        [
            "bash",
            str(P3),
            "--imagem",
            imagem,
            "--ref",
            os.environ.get("HEFESTO_CONTEINER_REF", "HEAD"),
            "--saida",
            str(saida),
        ],
        capture_output=True,
        text=True,
        timeout=3600,
        check=False,
    )
    nome = imagem.split(":", 1)[0].replace("/", "-")
    relato = (saida / f"p3-{nome}.txt").read_text(encoding="utf-8", errors="replace")
    linhas = set(relato.splitlines())

    faltam = [marca for marca in MARCAS if marca not in linhas]
    if not any(linha.startswith(IDENTIDADES[imagem]) for linha in linhas):
        faltam.append(IDENTIDADES[imagem])
    detalhes = re.findall(
        r"^(?:nome_inexistente|conselho_de_outra_familia|conselho_de_outro_ambiente): .*$",
        relato,
        re.M,
    )
    assert not faltam, f"{imagem}: {faltam}\n" + "\n".join(detalhes) + "\n" + feito.stdout
    assert feito.returncode == 0, feito.stdout + feito.stderr
