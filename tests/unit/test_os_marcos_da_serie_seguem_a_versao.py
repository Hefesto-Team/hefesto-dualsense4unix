from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
COPIAS = (
    "pyproject.toml",
    ".github/repositorio.yml",
    "scripts/check_version_consistency.py",
    "scripts/release/_comum.py",
    "scripts/release/versao.py",
    "scripts/github/aplicar.py",
)


def _rodar(arvore: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, *args], cwd=arvore, capture_output=True, text=True,
                          check=False, timeout=60)


def _marcos_repetidos(texto: str, numero: str) -> str:
    blocos = re.split(r"(?m)^(?=  - titulo:)", texto)
    return "".join(re.sub(r"\d+(?:\.\d+){2,3}", numero, b) if re.search(r"recebe: (feita|aberta)\b", b)
                   else b for b in blocos)


@pytest.fixture
def arvore(tmp_path: Path) -> Path:
    raiz = tmp_path / "arvore"
    for rel in COPIAS:
        (raiz / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(RAIZ / rel, raiz / rel)
    pyproject = raiz / "pyproject.toml"
    pyproject.write_text(re.sub(r'(?m)^version\s*=\s*"[^"]+"', 'version = "0.9.5.7"',
                                pyproject.read_text(encoding="utf-8"), count=1), encoding="utf-8")
    repo = raiz / ".github/repositorio.yml"
    repo.write_text(_marcos_repetidos(repo.read_text(encoding="utf-8"), "0.9.5.7"), encoding="utf-8")
    return raiz


def _titulos(arvore: Path) -> dict[str, list[str]]:
    import yaml

    dados = yaml.safe_load((arvore / ".github/repositorio.yml").read_text(encoding="utf-8"))
    achados: dict[str, list[str]] = {}
    for m in dados["milestones"]:
        if m.get("recebe") in ("feita", "aberta"):
            achados.setdefault(m["recebe"], []).append(str(m["titulo"]))
    return achados


def test_a_regua_reprova_o_marco_fora_da_conta_da_versao(arvore: Path) -> None:
    assert _titulos(arvore) == {"feita": ["0.9.5.7"], "aberta": ["0.9.5.7"]}
    r = _rodar(arvore, "scripts/check_version_consistency.py")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "`feita`" in r.stdout and "0.9.5.8" in r.stdout
    assert "`aberta`" in r.stdout and "0.9.5.9" in r.stdout


def test_gravar_a_versao_grava_os_marcos_da_serie_e_a_regua_aceita(arvore: Path) -> None:
    r = _rodar(arvore, "scripts/release/versao.py", "--raiz", str(arvore), "gravar", "0.9.5.8",
               "--data", "2026-12-14")
    assert r.returncode == 0, r.stdout + r.stderr
    assert _titulos(arvore) == {"feita": ["0.9.5.9"], "aberta": ["0.9.5.10"]}
    texto = (arvore / ".github/repositorio.yml").read_text(encoding="utf-8")
    assert "sai na versão 0.9.5.9." in texto and "para a versão 0.9.5.10." in texto
    r = _rodar(arvore, "scripts/check_version_consistency.py")
    assert r.returncode == 0, r.stdout + r.stderr


def test_acertar_os_marcos_cura_o_arquivo_com_titulo_repetido(arvore: Path) -> None:
    for args in (("init", "-q"), ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                                  "--allow-empty", "-m", "base"), ("tag", "v0.9.5.7")):
        subprocess.run(["git", "-C", str(arvore), *args], check=True, capture_output=True)
    r = _rodar(arvore, "scripts/github/aplicar.py", "--acertar-os-marcos",
               "--arquivo", str(arvore / ".github/repositorio.yml"), "--tags-de", str(arvore))
    assert r.returncode == 0, r.stdout + r.stderr
    assert _titulos(arvore) == {"feita": ["0.9.5.8"], "aberta": ["0.9.5.9"]}
    assert _rodar(arvore, "scripts/check_version_consistency.py").returncode == 0
