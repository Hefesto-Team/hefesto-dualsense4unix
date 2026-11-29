"""A página de instalação tem uma linha para cada arquivo que a release exige.

A lista do que a release publica mora num lugar só: o `--exigir` do `sums.py conferir` no
`release.yml`. A tabela «arquivo, para quem, como atualizar» da seção «Pacotes» de `instalacao.md`
nomeia cada padrão dele, e a página leva à página de releases.
"""

from __future__ import annotations

import re
import shlex
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[2]
RELEASE = RAIZ / ".github" / "workflows" / "release.yml"
PAGINA = RAIZ / "docs" / "usage" / "instalacao.md"
README = RAIZ / "README.md"
PAGINA_DE_RELEASES = "https://github.com/Hefesto-Team/hefesto-dualsense4unix/releases"
COLUNAS = ("Arquivo", "Para quem", "Como atualizar")


def padroes_exigidos(release: str) -> list[str]:
    """Os padrões do `--exigir` do `sums.py conferir`, na ordem do `release.yml`."""
    jobs = yaml.safe_load(release)["jobs"]
    achados: list[list[str]] = []
    for job in jobs.values():
        for passo in job.get("steps", []):
            comando = str(passo.get("run", ""))
            if "sums.py conferir" in comando and "--exigir" in comando:
                partes = shlex.split(comando.replace("\\\n", " "))
                achados.append(partes[partes.index("--exigir") + 1 :])
    assert len(achados) == 1, f"esperava um passo com o --exigir, achei {len(achados)}"
    return achados[0]


def _secao_pacotes(pagina: str) -> str:
    inicio = pagina.index("\n## Pacotes\n")
    fim = pagina.find("\n## ", inicio + 1)
    return pagina[inicio : fim if fim != -1 else len(pagina)]


def linhas_da_tabela(pagina: str) -> list[list[str]]:
    secao = _secao_pacotes(pagina)
    linhas = [ln for ln in secao.splitlines() if ln.startswith("|")]
    return [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in linhas]


def padroes_sem_linha(release: str, pagina: str) -> list[str]:
    celulas = [" ".join(re.findall(r"`([^`]+)`", ln[0])) for ln in linhas_da_tabela(pagina)]
    primeiras = " ".join(celulas)
    nomeados = set(primeiras.split())
    return [p for p in padroes_exigidos(release) if p not in nomeados]


def test_a_tabela_tem_as_tres_colunas() -> None:
    linhas = linhas_da_tabela(PAGINA.read_text(encoding="utf-8"))
    assert tuple(linhas[0]) == COLUNAS
    assert all(len(ln) == len(COLUNAS) and all(ln) for ln in linhas), "célula vazia na tabela"


def test_todo_padrao_exigido_pela_release_tem_linha_na_tabela() -> None:
    release = RELEASE.read_text(encoding="utf-8")
    faltam = padroes_sem_linha(release, PAGINA.read_text(encoding="utf-8"))
    assert not faltam, f"a tabela de instalacao.md não nomeia: {faltam}"


def test_a_lista_de_hoje_e_a_que_a_pagina_conhece() -> None:
    padroes = padroes_exigidos(RELEASE.read_text(encoding="utf-8"))
    assert {"*.deb", "*.flatpak", "*.AppImage", "*.whl", "*.tar.gz"} <= set(padroes)
    assert len(padroes) == len(set(padroes))


def test_padrao_novo_no_release_sem_linha_reprova() -> None:
    """Mordida: um padrão novo no `release.yml` de mentira aparece como o que falta na tabela."""
    release = RELEASE.read_text(encoding="utf-8")
    pagina = PAGINA.read_text(encoding="utf-8")
    assert padroes_sem_linha(release, pagina) == []
    pedido = "'LICENCA-DA-ORIGEM.txt'"
    inventado = release.replace(pedido, pedido + " '*.rpm'")
    assert inventado != release
    assert padroes_sem_linha(inventado, pagina) == ["*.rpm"]


def test_a_tabela_sem_a_linha_do_deb_reprova() -> None:
    """Mordida: tirar a linha do `.deb` da tabela faz a régua apontá-lo."""
    release = RELEASE.read_text(encoding="utf-8")
    pagina = PAGINA.read_text(encoding="utf-8")
    sem = "\n".join(ln for ln in pagina.splitlines() if not ln.startswith("| `*.deb`"))
    assert sem != pagina
    assert padroes_sem_linha(release, sem) == ["*.deb"]


def test_a_secao_leva_a_pagina_de_releases_e_a_conferencia() -> None:
    secao = _secao_pacotes(PAGINA.read_text(encoding="utf-8"))
    assert PAGINA_DE_RELEASES in secao
    assert "sha256sum -c SHA256SUMS --ignore-missing" in secao
    atestado = "gh attestation verify NOME-DO-ARQUIVO --repo Hefesto-Team/hefesto-dualsense4unix"
    assert atestado in secao
    assert "AUR ainda não tem o pacote" in secao
    assert "pypi" not in secao.lower()


def test_a_tabela_diz_como_atualizar_cada_formato() -> None:
    linhas = {ln[0]: ln[2] for ln in linhas_da_tabela(PAGINA.read_text(encoding="utf-8"))[2:]}
    assert "apt install" in linhas["`*.deb`"]
    assert "flatpak install --user" in linhas["`*.flatpak`"]
    assert "pip install -U" in linhas["`*.whl`"]
    secao = _secao_pacotes(PAGINA.read_text(encoding="utf-8"))
    assert "makepkg -si" in secao and "nix flake update" in secao and "pacotes-<versão>" in secao


def test_o_readme_leva_a_pagina_de_releases() -> None:
    readme = README.read_text(encoding="utf-8")
    assert PAGINA_DE_RELEASES in readme
    assert "instalacao.md#pacotes" in readme
