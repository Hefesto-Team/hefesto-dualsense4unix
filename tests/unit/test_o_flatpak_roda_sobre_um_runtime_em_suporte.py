"""O Flatpak roda sobre um runtime GNOME em suporte, e a versão dele mora num lugar só.

O runtime GNOME 47 saiu de suporte em 15/10/2025 e é ele que traz o WebKitGTK da janela. A versão
mora na linha `runtime-version` do manifesto; o `flatpak.yml` e o `release.yml` a leem de lá,
reprovam runtime marcado em fim de vida no Flathub e instalam o que o manifesto pede. As
dependências Python do módulo `hefesto-deps` saem do `pyproject.toml`, sem lista redigitada, com o
piso medido do `constraints.txt` que o `install.sh` também lê.

Prova D-2911-O-FLATPAK-SOBE-PARA-O-GNOME-51 e D-2911-AS-DEPENDENCIAS-DO-FLATPAK-SAEM-DO-PYPROJECT.
"""

from __future__ import annotations

import os
import re
import stat
import subprocess
import tomllib
from pathlib import Path
from typing import Any

import pytest
import yaml

RAIZ = Path(__file__).resolve().parents[2]
MANIFESTO = RAIZ / "flatpak" / "io.github.hefesto_team.hefesto_dualsense4unix.yml"
FLUXOS = {
    "flatpak.yml": ("build-flatpak", RAIZ / ".github" / "workflows" / "flatpak.yml"),
    "release.yml": ("flatpak", RAIZ / ".github" / "workflows" / "release.yml"),
}
RUNTIMES_FORA_DE_SUPORTE = {"45", "46", "47", "48"}
RUNTIME_FIXO = re.compile(r"org\.gnome\.(Platform|Sdk)//\d+")


def _passos(arquivo: Path, job: str) -> list[dict[str, Any]]:
    jobs = yaml.safe_load(arquivo.read_text(encoding="utf-8"))["jobs"]
    passos: list[dict[str, Any]] = jobs[job]["steps"]
    return passos


def _passo(arquivo: Path, job: str, nome: str) -> dict[str, Any]:
    return next(p for p in _passos(arquivo, job) if p.get("name", "").startswith(nome))


def versao_do_manifesto() -> str:
    doc = yaml.safe_load(MANIFESTO.read_text(encoding="utf-8"))
    return str(doc["runtime-version"])


def test_o_manifesto_pede_um_runtime_gnome_em_suporte() -> None:
    """D-2911-O-FLATPAK-SOBE-PARA-O-GNOME-51."""
    assert versao_do_manifesto() not in RUNTIMES_FORA_DE_SUPORTE
    assert int(versao_do_manifesto()) >= 49


@pytest.mark.parametrize("nome", FLUXOS)
def test_nenhum_fluxo_digita_a_versao_do_runtime(nome: str) -> None:
    _job, arquivo = FLUXOS[nome]
    assert not RUNTIME_FIXO.search(arquivo.read_text(encoding="utf-8")), (
        f"{nome} escreve o número do runtime em vez de ler do manifesto"
    )


def test_o_47_devolvido_a_um_fluxo_reprova() -> None:
    """Mordida: o «47» de volta no `flatpak.yml` aparece como número digitado."""
    texto = FLUXOS["flatpak.yml"][1].read_text(encoding="utf-8")
    assert not RUNTIME_FIXO.search(texto)
    devolvido = texto.replace('"org.gnome.Platform//${VERSAO}"', "org.gnome.Platform//47")
    assert devolvido != texto
    assert RUNTIME_FIXO.search(devolvido)


RUNTIME_NO_TEXTO = re.compile(r"GNOME\s*(?://|\s)\s*\d{2}\b")


def test_o_install_nao_digita_a_versao_do_runtime() -> None:
    """A ajuda, o menu dos formatos e o passo do Flatpak dizem «sandbox GNOME», sem número."""
    texto = (RAIZ / "install.sh").read_text(encoding="utf-8")
    assert not RUNTIME_FIXO.search(texto)
    assert not RUNTIME_NO_TEXTO.search(texto), "o install.sh escreve o número do runtime GNOME"
    assert len(_textos_do_flatpak_no_install()) == 3


def _textos_do_flatpak_no_install() -> list[str]:
    linhas = (RAIZ / "install.sh").read_text(encoding="utf-8").splitlines()
    return [ln for ln in linhas if "sandbox GNOME" in ln or "GNOME//" in ln]


def test_o_47_devolvido_ao_install_reprova() -> None:
    """Mordida: o «//47» de volta em qualquer um dos três textos do install é visto como número."""
    texto = (RAIZ / "install.sh").read_text(encoding="utf-8")
    for linha in _textos_do_flatpak_no_install():
        devolvida = linha.replace("sandbox GNOME", "GNOME//47", 1)
        assert devolvida != linha
        assert RUNTIME_NO_TEXTO.search(texto.replace(linha, devolvida, 1))


@pytest.mark.parametrize("nome", FLUXOS)
def test_o_fluxo_le_a_versao_do_manifesto(nome: str, tmp_path: Path) -> None:
    job, arquivo = FLUXOS[nome]
    passo = _passo(arquivo, job, "A versão do runtime sai do manifesto")
    assert passo["id"] == "runtime"
    (tmp_path / "flatpak").mkdir()
    (tmp_path / "flatpak" / MANIFESTO.name).write_text(
        MANIFESTO.read_text(encoding="utf-8"), encoding="utf-8"
    )
    saida = tmp_path / "saida.txt"
    r = subprocess.run(
        ["bash", "-ec", passo["run"]],
        cwd=tmp_path,
        env={"PATH": os.environ["PATH"], "GITHUB_OUTPUT": str(saida)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert r.returncode == 0, r.stderr
    assert saida.read_text(encoding="utf-8").strip() == f"versao={versao_do_manifesto()}"


@pytest.mark.parametrize("nome", FLUXOS)
def test_o_fluxo_instala_o_que_o_manifesto_pede_depois_de_conferir_o_fim_de_vida(nome: str) -> None:
    job, arquivo = FLUXOS[nome]
    nomes = [p.get("name", "") for p in _passos(arquivo, job)]
    leitura = nomes.index("A versão do runtime sai do manifesto")
    conferencia = nomes.index("O runtime não pode estar em fim de vida")
    instalacao = nomes.index("Instalar o runtime GNOME do manifesto")
    assert leitura < conferencia < instalacao
    instalar = _passo(arquivo, job, "Instalar o runtime GNOME do manifesto")
    assert instalar["env"]["VERSAO"] == "${{ steps.runtime.outputs.versao }}"
    assert '"org.gnome.Platform//${VERSAO}"' in instalar["run"]
    assert '"org.gnome.Sdk//${VERSAO}"' in instalar["run"]


def _flatpak_de_mentira(pasta: Path, marca_de_fim_de_vida: bool) -> Path:
    bin_ = pasta / "bin"
    bin_.mkdir(parents=True)
    eol = (
        "   End-of-life: The GNOME runtime is no longer supported\\n"
        if marca_de_fim_de_vida
        else ""
    )
    script = bin_ / "flatpak"
    script.write_text(
        "#!/bin/sh\n"
        'printf "            ID: org.gnome.Platform\\n        Branch: $3\\n'
        f'{eol}       Subject: Export\\n"\n',
        encoding="utf-8",
    )
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    return bin_


def _rodar_a_conferencia(arquivo: Path, job: str, bin_: Path) -> subprocess.CompletedProcess[str]:
    passo = _passo(arquivo, job, "O runtime não pode estar em fim de vida")
    return subprocess.run(
        ["bash", "-ec", passo["run"]],
        env={"PATH": f"{bin_}:{os.environ['PATH']}", "VERSAO": "47"},
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize("nome", FLUXOS)
def test_runtime_marcado_em_fim_de_vida_reprova_o_fluxo(nome: str, tmp_path: Path) -> None:
    """Mordida: o `End-of-life` do Flathub (como no 47) derruba o passo; sem a marca, passa."""
    job, arquivo = FLUXOS[nome]
    morto = _rodar_a_conferencia(arquivo, job, _flatpak_de_mentira(tmp_path / "a", True))
    assert morto.returncode == 1
    assert "em fim de vida" in morto.stdout
    vivo = _rodar_a_conferencia(arquivo, job, _flatpak_de_mentira(tmp_path / "b", False))
    assert vivo.returncode == 0, vivo.stderr


def _modulo_de_dependencias(texto: str) -> dict[str, Any]:
    modulos = yaml.safe_load(texto)["modules"]
    return next(m for m in modulos if m["name"] == "hefesto-deps")


def dependencias_redigitadas(modulo: dict[str, Any]) -> list[str]:
    comandos = " ".join(str(c) for c in modulo["build-commands"])
    return re.findall(
        r"""["']?[A-Za-z][A-Za-z0-9._-]*(?:\[[a-z,]+\])?\s*(?:>=|==|~=)\s*\d[\w.]*""", comandos
    )


def test_as_dependencias_do_flatpak_saem_do_pyproject(tmp_path: Path) -> None:
    """D-2911-AS-DEPENDENCIAS-DO-FLATPAK-SAEM-DO-PYPROJECT."""
    modulo = _modulo_de_dependencias(MANIFESTO.read_text(encoding="utf-8"))
    assert dependencias_redigitadas(modulo) == []
    assert {"type": "file", "path": "../pyproject.toml"} in modulo["sources"]
    gerar = next(c for c in modulo["build-commands"] if "requisitos.txt" in c and "python3 -c" in c)
    (tmp_path / "pyproject.toml").write_bytes((RAIZ / "pyproject.toml").read_bytes())
    r = subprocess.run(
        ["bash", "-ec", gerar],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert r.returncode == 0, r.stderr
    projeto = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    extras = projeto["optional-dependencies"]
    esperado = [*projeto["dependencies"], *extras["emulation"], *extras["cosmic"]]
    assert (tmp_path / "requisitos.txt").read_text(encoding="utf-8").splitlines() == esperado
    instalar = next(c for c in modulo["build-commands"] if c.startswith("pip3 install"))
    assert "-r requisitos.txt" in instalar and "--ignore-installed" in instalar
    assert segue_o_piso_do_install(modulo)


def segue_o_piso_do_install(modulo: dict[str, Any]) -> bool:
    """O pip do `hefesto-deps` lê o `constraints.txt`, o piso medido que o `install.sh` lê."""
    instalar = next(c for c in modulo["build-commands"] if c.startswith("pip3 install"))
    install_sh = (RAIZ / "install.sh").read_text(encoding="utf-8")
    return (
        "-c constraints.txt" in instalar
        and {"type": "file", "path": "../constraints.txt"} in modulo["sources"]
        and '-c "${ROOT_DIR}/constraints.txt"' in install_sh
    )


def test_o_pip_do_flatpak_sem_o_piso_medido_reprova() -> None:
    """Mordida: sem o `-c constraints.txt`, o Flatpak deixa de seguir o piso que o install segue."""
    texto = MANIFESTO.read_text(encoding="utf-8")
    sem = texto.replace(" -c constraints.txt -r requisitos.txt", " -r requisitos.txt")
    assert sem != texto
    assert not segue_o_piso_do_install(_modulo_de_dependencias(sem))


def test_a_lista_digitada_de_volta_no_manifesto_reprova() -> None:
    """Mordida: o `pydantic>=2.0` redigitado no comando do pip é pego como piso copiado."""
    texto = MANIFESTO.read_text(encoding="utf-8")
    redigitado = texto.replace(
        "-c constraints.txt -r requisitos.txt", '-c constraints.txt "pydantic>=2.0" "evdev>=1.6"'
    )
    assert redigitado != texto
    assert dependencias_redigitadas(_modulo_de_dependencias(redigitado)) != []


def versao_do_hidapi(texto: str) -> tuple[int, ...]:
    modulos = yaml.safe_load(texto)["modules"]
    fonte = next(m for m in modulos if m["name"] == "hidapi")["sources"][0]["url"]
    achado = re.search(r"hidapi-(\d+(?:\.\d+)*)\.tar\.gz", fonte)
    assert achado, fonte
    return tuple(int(n) for n in achado.group(1).split("."))


def test_o_hidapi_do_manifesto_compila_com_o_cmake_do_sdk_novo() -> None:
    """O hidapi 0.14.0 pede `cmake_minimum_required` abaixo de 3.5, que o CMake 4 do SDK 51 recusa
    («Compatibility with CMake < 3.5 has been removed»); do 0.15.0 em diante o módulo configura."""
    assert versao_do_hidapi(MANIFESTO.read_text(encoding="utf-8")) >= (0, 15, 0)


def test_o_hidapi_antigo_devolvido_reprova() -> None:
    """Mordida: o `hidapi-0.15.0` trocado pelo `0.14.0` fica abaixo do piso."""
    texto = MANIFESTO.read_text(encoding="utf-8")
    antigo = texto.replace("hidapi-0.15.0", "hidapi-0.14.0")
    assert antigo != texto
    assert versao_do_hidapi(antigo) < (0, 15, 0)


@pytest.mark.parametrize("nome", FLUXOS)
def test_o_fluxo_prova_o_produto_dentro_do_bundle(nome: str) -> None:
    job, arquivo = FLUXOS[nome]
    nomes = [p.get("name", "") for p in _passos(arquivo, job)]
    prova = _passo(arquivo, job, "O produto importa dentro do bundle")
    assert "flatpak-builder --run flatpak-build-dir" in prova["run"]
    assert "PROVA_DO_PRODUTO" in prova["run"]
    assert nomes.index(prova["name"]) > nomes.index("Construir Flatpak")
    assert nomes.index(prova["name"]) < nomes.index("Exportar bundle .flatpak")


def test_a_prova_do_atualizador_que_o_fluxo_chama_existe() -> None:
    fonte = (
        RAIZ / "src" / "hefesto_dualsense4unix" / "app" / "actions" / "pecas_do_atualizador.py"
    ).read_text(encoding="utf-8")
    assert "PROVA_DO_PRODUTO = (" in fonte and "_find_device" in fonte
