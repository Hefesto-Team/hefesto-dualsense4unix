"""O CI local roda job com `sudo`: a imagem tem o `sudo` e o `su` do root com setuid, ou nada roda.

Duas imagens de 17/11 tinham os dois do uid 1000, sem setuid (`1000 755` e `1000 777`), e todo
job com `sudo` morria em «sudo must be owned by uid 0». O `Dockerfile` firma dono e modo; o
`ci-local.sh` mede a imagem antes de qualquer job e recusa a que os traga errados. O `docker` aqui é
de mentira, com a medida que o teste manda; a imagem real foi medida à mão (relato da sprint).
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from tests.unit.test_o_ci_de_casa_e_o_do_github import (
    IMAGENS,
    RUNNER_DO_GITHUB,
    Mundo,
    _diretivas,
    _escrever_exec,
)

DOCKER_QUE_MEDE = r"""#!/usr/bin/env bash
case "$1" in
  image) exit 0 ;;
  run)
    imagem="$7"
    tabela="${FAKE_STAT:-}"
    case "$imagem" in hefesto-ci-local-22:*) tabela="${FAKE_STAT_22:-$tabela}" ;; esac
    echo "$imagem" >> "$FAKE_MEDIDAS"
    printf '%b' "$tabela"
    exit 0 ;;
esac
exit 0
"""

CERTO = "0 4755\\n0 4755\\n"


@pytest.fixture()
def mundo(tmp_path: Path) -> Mundo:
    m = Mundo(tmp_path / "mundo")
    pasta = m.arvore / "scripts" / "ci-local"
    for imagem in IMAGENS:
        shutil.copy(imagem, pasta / imagem.name)
    shutil.copy(RUNNER_DO_GITHUB, pasta / RUNNER_DO_GITHUB.name)
    _escrever_exec(m.ferramentas / "docker", DOCKER_QUE_MEDE)
    return m


def _rodar(mundo: Mundo, *args: str, **ambiente: str) -> subprocess.CompletedProcess[str]:
    return mundo.rodar(
        *args,
        CI_LOCAL_IMAGEM="",
        FAKE_MEDIDAS=str(mundo.base / "medidas.txt"),
        **ambiente,
    )


@pytest.mark.parametrize(
    ("medida", "o_que_diz"),
    [
        ("1000 755\\n1000 777\\n", "dono '1000', modo '755'"),
        ("0 755\\n0 4755\\n", "dono '0', modo '755'"),
        ("0 4755\\n1000 777\\n", "/usr/bin/su não é do root com setuid"),
        ("", "não é do root com setuid"),
        ("0 4755\\n", "não consegui medir"),
    ],
    ids=["uid-1000", "root-sem-setuid", "su-errado", "sem-medida", "so-uma-linha"],
)
def test_a_imagem_com_sudo_que_nao_e_do_root_com_setuid_recusa_antes_de_qualquer_job(
    mundo: Mundo, medida: str, o_que_diz: str
) -> None:
    """MORDIDA: sem a conferência, o job sobe e morre no passo do apt."""
    r = _rodar(mundo, "--job", "glifos", FAKE_STAT=medida)
    assert r.returncode == 2, r.stdout + r.stderr
    assert o_que_diz in r.stderr, r.stderr
    assert "nada rodou" in r.stderr
    assert not (mundo.saida / "glifos.log").exists(), "o job foi lançado numa imagem sem sudo"


def test_a_recusa_diz_como_refazer_a_imagem(mundo: Mundo) -> None:
    r = _rodar(mundo, "--job", "glifos", FAKE_STAT="1000 755\\n1000 777\\n")
    assert "docker rmi hefesto-ci-local:" in r.stderr, r.stderr


def test_a_imagem_com_sudo_do_root_com_setuid_roda_o_job(mundo: Mundo) -> None:
    """O `sudo` de hoje é um link para o `sudo.ws`: `stat -L` mede o arquivo."""
    r = _rodar(mundo, "--job", "glifos", FAKE_STAT=CERTO)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (mundo.saida / "glifos.log").exists()
    medidas = (mundo.base / "medidas.txt").read_text(encoding="utf-8").split()
    assert any(m.startswith("hefesto-ci-local:") for m in medidas), medidas


def test_a_imagem_do_ubuntu_22_04_tambem_e_medida(mundo: Mundo) -> None:
    """MORDIDA: a perna 22.04 do job `integridade` tem imagem própria e também é medida."""
    errado = "1000 755\\n1000 777\\n"
    r = _rodar(mundo, "--job", "integridade", FAKE_STAT=CERTO, FAKE_STAT_22=errado)
    assert r.returncode == 2, r.stdout + r.stderr
    assert "na imagem hefesto-ci-local-22:" in r.stderr, r.stderr
    ok = _rodar(mundo, "--job", "integridade", FAKE_STAT=CERTO, FAKE_STAT_22=CERTO)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    medidas = (mundo.base / "medidas.txt").read_text(encoding="utf-8").split()
    assert any(m.startswith("hefesto-ci-local-22:") for m in medidas), medidas


def test_a_imagem_que_quem_roda_nomeia_nao_e_medida(mundo: Mundo) -> None:
    """`CI_LOCAL_IMAGEM` é a escolha de quem roda: o roteiro mede só as imagens que monta."""
    r = mundo.rodar(
        "--job",
        "glifos",
        CI_LOCAL_IMAGEM="imagem-de-quem-roda",
        FAKE_MEDIDAS=str(mundo.base / "medidas.txt"),
        FAKE_STAT="1000 755\\n1000 777\\n",
    )
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.parametrize("dockerfile", IMAGENS, ids=lambda d: d.name)
def test_a_imagem_nasce_com_o_sudo_e_o_su_do_root_com_setuid(dockerfile: Path) -> None:
    """MORDIDA: sem o `RUN` que firma dono e modo, a imagem depende de como chegou aqui."""
    linhas = dockerfile.read_text(encoding="utf-8").splitlines()
    run = next((i for i, ln in enumerate(linhas) if ln.startswith("RUN chown root:root")), None)
    assert run is not None, "a imagem não firma o dono do sudo e do su"
    bloco = " ".join(ln.strip() for ln in linhas[run : run + 2])
    assert "chmod 4755" in bloco
    assert "readlink -f /usr/bin/sudo" in bloco and "readlink -f /usr/bin/su" in bloco
    usuario = next(i for i, ln in enumerate(linhas) if ln.startswith("USER "))
    assert run < usuario, "o dono se firma depois do USER, onde o chown não pode"
    assert _diretivas(dockerfile, "USER")[-1:] == ["runner"]
