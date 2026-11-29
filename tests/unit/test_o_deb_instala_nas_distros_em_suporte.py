"""O .deb sai para cada distro em suporte, construído e instalado na imagem limpa da própria distro.

O venv bundlado linka contra a libpython3.X do build e o control grava `Depends: python3.X`: um .deb
só instala onde a distro tem aquele Python. A release constrói e prova o pacote de cada distro da
mesma lista nos dois jobs (`deb` e `deb-install-smoke`), o nome do arquivo diz a distro, e o control
não promete uma versão aberta.

Prova D-2911-O-DEB-SAI-PARA-CADA-DISTRO-EM-SUPORTE.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

RAIZ = Path(__file__).resolve().parents[2]
RELEASE = RAIZ / ".github" / "workflows" / "release.yml"
BUILD_DEB = RAIZ / "scripts" / "build_deb.sh"
CONTROL = RAIZ / "packaging" / "debian" / "control"
POSTINST = RAIZ / "packaging" / "debian" / "postinst"
PAGINA = RAIZ / "docs" / "usage" / "instalacao.md"
CHANGELOG = RAIZ / "scripts" / "release" / "changelog.py"
DISTROS = ["ubuntu:22.04", "ubuntu:24.04", "ubuntu:26.04", "debian:12", "debian:13"]
PROMESSA_ABERTA = re.compile(
    r"a partir de\s+\d|qualquer\s+(ubuntu|debian|pop)|>=\s*\d\d\.\d\d", re.I
)


def _jobs(release: str) -> dict[str, Any]:
    jobs: dict[str, Any] = yaml.safe_load(release)["jobs"]
    return jobs


def _imagens(job: dict[str, Any]) -> list[str]:
    incluidos = job["strategy"]["matrix"]["include"]
    return [str(i["imagem"]) for i in incluidos]


def problemas_da_matriz(release: str) -> list[str]:
    """O que falta ou destoa nas duas matrizes do .deb (vazio quando está como a sprint pede)."""
    jobs = _jobs(release)
    problemas: list[str] = []
    listas = {nome: _imagens(jobs[nome]) for nome in ("deb", "deb-install-smoke")}
    if listas["deb"] != listas["deb-install-smoke"]:
        problemas.append(f"as duas matrizes diferem: {listas}")
    for nome, lista in listas.items():
        if sorted(lista) != sorted(DISTROS):
            problemas.append(f"{nome} não tem as cinco distros: {lista}")
        if jobs[nome].get("container") != "${{ matrix.imagem }}":
            problemas.append(f"{nome} não roda na imagem da distro")
    nomes = [str(i["nome"]) for i in jobs["deb"]["strategy"]["matrix"]["include"]]
    if len(set(nomes)) != len(nomes) or any(":" in n for n in nomes):
        problemas.append(f"nomes de artefato repetidos ou com dois-pontos: {nomes}")
    return problemas


def promessas_do_control(control: str) -> list[str]:
    return [m.group(0) for m in PROMESSA_ABERTA.finditer(control)]


def test_as_duas_matrizes_sao_a_mesma_lista_das_cinco_distros() -> None:
    """D-2911-O-DEB-SAI-PARA-CADA-DISTRO-EM-SUPORTE."""
    assert problemas_da_matriz(RELEASE.read_text(encoding="utf-8")) == []


def test_tirar_a_distro_do_smoke_reprova() -> None:
    """Mordida: o `debian:13` fora do smoke aparece como matriz diferente e distro faltando."""
    release = RELEASE.read_text(encoding="utf-8")
    inicio = release.index("  deb-install-smoke:")
    fim = release.index("  arch-smoke:")
    trecho = release[inicio:fim]
    sem = trecho.replace('          - {imagem: "debian:13", nome: debian-13}\n', "")
    assert sem != trecho
    problemas = problemas_da_matriz(release[:inicio] + sem + release[fim:])
    assert any("diferem" in p for p in problemas)
    assert any("deb-install-smoke não tem as cinco" in p for p in problemas)


def test_voltar_ao_runner_sem_imagem_reprova() -> None:
    """Mordida: o `deb` de volta ao runner do host (sem a imagem da distro) reprova."""
    release = RELEASE.read_text(encoding="utf-8")
    inicio = release.index("  deb:")
    fim = release.index("  deb-install-smoke:")
    sem = release[inicio:fim].replace("    container: ${{ matrix.imagem }}\n", "", 1)
    assert sem != release[inicio:fim]
    problemas = problemas_da_matriz(release[:inicio] + sem + release[fim:])
    assert any(p.startswith("deb não roda na imagem") for p in problemas)


def test_o_artefato_sobe_e_desce_pelo_mesmo_nome_por_distro() -> None:
    jobs = _jobs(RELEASE.read_text(encoding="utf-8"))
    sobe = next(p for p in jobs["deb"]["steps"] if "upload-artifact" in str(p.get("uses", "")))
    desce = next(
        p
        for p in jobs["deb-install-smoke"]["steps"]
        if "download-artifact" in str(p.get("uses", ""))
    )
    assert sobe["with"]["name"] == desce["with"]["name"]
    assert "${{ matrix.nome }}" in sobe["with"]["name"]


def test_a_imagem_limpa_nao_tem_sudo_nem_git_antes_do_checkout() -> None:
    jobs = _jobs(RELEASE.read_text(encoding="utf-8"))
    for nome in ("deb", "deb-install-smoke"):
        corpo = " ".join(str(p.get("run", "")) for p in jobs[nome]["steps"])
        assert "sudo" not in corpo, f"{nome}: o contêiner roda como root e não tem sudo"
    primeiro = jobs["deb"]["steps"][0]
    assert "apt-get install" in primeiro["run"] and "git" in primeiro["run"]
    assert "python3-venv" in primeiro["run"] and "build-essential" in primeiro["run"]
    assert "uses" in jobs["deb"]["steps"][1] and "checkout" in jobs["deb"]["steps"][1]["uses"]


def test_o_smoke_instala_o_deb_pelo_apt_e_abre_o_binario() -> None:
    jobs = _jobs(RELEASE.read_text(encoding="utf-8"))
    corpo = " ".join(str(p.get("run", "")) for p in jobs["deb-install-smoke"]["steps"])
    assert "apt-get install -y ./dist/hefesto-dualsense4unix_*_amd64_*.deb" in corpo
    assert "hefesto-dualsense4unix version" in corpo
    assert "import hidapi, pydualsense, uinput, jeepney" in corpo


def test_o_nome_do_arquivo_diz_a_distro_alem_do_python() -> None:
    texto = BUILD_DEB.read_text(encoding="utf-8")
    assert "_amd64_${PYTAG}_${DISTRO}.deb" in texto
    assert "/etc/os-release" in texto and "VERSION_ID" in texto


def test_o_build_nao_depende_do_python_do_path_ter_tomllib() -> None:
    """O 22.04 traz o Python 3.10, sem `tomllib`: a versão sai do `pyproject.toml` sem ele."""
    texto = BUILD_DEB.read_text(encoding="utf-8")
    assert "tomllib" not in texto and "tomli" not in texto


def test_o_control_nao_promete_versao_de_distro_aberta() -> None:
    control = CONTROL.read_text(encoding="utf-8")
    assert promessas_do_control(control) == []
    assert "um pacote por distribuicao" in " ".join(control.split()).lower()
    assert promessas_do_control(POSTINST.read_text(encoding="utf-8")) == []


def test_a_promessa_aberta_de_antes_reprova() -> None:
    """Mordida: a frase que o control tinha («qualquer Ubuntu/Pop! a partir de 22.04») é pega."""
    antes = " venv. Funciona em qualquer Ubuntu/Pop! a partir de 22.04 sem precisar\n"
    assert promessas_do_control(antes) != []
    assert promessas_do_control("(não requer pip install manual — qualquer Ubuntu/Pop! >= 22.04)")


def test_a_pagina_e_as_notas_da_release_dizem_as_cinco_distros() -> None:
    pagina = PAGINA.read_text(encoding="utf-8")
    linha = next(ln for ln in pagina.splitlines() if ln.startswith("| `*.deb`"))
    for distro in ("Ubuntu 22.04", "24.04", "26.04", "Debian 12", "13"):
        assert distro in linha, distro
    notas = CHANGELOG.read_text(encoding="utf-8")
    assert "Debian 12 e 13" in notas and "26.04" in notas
    assert "(22.04 e 24.04)" not in notas
