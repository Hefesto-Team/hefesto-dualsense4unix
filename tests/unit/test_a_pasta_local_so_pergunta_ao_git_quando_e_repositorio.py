"""A pasta local que não é repositório não pergunta ao git, que subiria ao repositório de cima.

O-INSTALADOR-NAO-PERGUNTA-AO-GIT-DE-PASTA-QUE-NAO-E-REPOSITORIO-01: ``instalar`` de uma pasta local
rodava ``git rev-parse HEAD`` mesmo sem ``.git`` na pasta; o git achava o repositório de cima e o
registro guardava o commit de outro código, e a escuta da máquina acusava ``roda git`` numa
extensão que nem estava em repositório. Só a pasta com ``.git`` pergunta; a sem ``.git`` fica sem
commit.

A MORDIDA: tire o teste de ``.git`` do ``_commit_da_pasta`` e a pasta de dentro de um repositório
passa a devolver o commit do de cima e a chamar o git.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from hefesto_dualsense4unix.mods import instalador
from hefesto_dualsense4unix.mods.instalador import Lugares

IDENTIDADE = {
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@exemplo.invalid",
    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@exemplo.invalid",
    "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null",
}


@pytest.fixture(autouse=True)
def _identidade_do_git(monkeypatch: pytest.MonkeyPatch) -> None:
    for chave, valor in IDENTIDADE.items():
        monkeypatch.setenv(chave, valor)


def _repositorio(pasta: Path) -> str:
    pasta.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", str(pasta)], check=True)
    subprocess.run(["git", "-C", str(pasta), "commit", "-q", "--allow-empty", "-m", "raiz",
                    "--no-gpg-sign"], check=True)
    feito = subprocess.run(["git", "-C", str(pasta), "rev-parse", "HEAD"], check=True,
                           capture_output=True, text=True)
    return feito.stdout.strip()


def _extensao(pasta: Path) -> Path:
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "hefesto-mod.json").write_text(json.dumps({
        "id": "tema-de-teste", "nome": "Tema de teste", "versao": "1.0.0",  # (noqa-acento)
        "api": ">=2,<3", "licenca": "MIT", "tipos": ["tema"], "tema": {},
        "permissoes": [], "descricao": "Muda um detalhe.", "opcoes": [],  # (noqa-acento)
    }), encoding="utf-8")
    return pasta


def test_a_pasta_dentro_de_um_repositorio_nao_herda_o_commit_dele(tmp_path: Path) -> None:
    _repositorio(tmp_path / "repo")
    assert instalador._commit_da_pasta(_extensao(tmp_path / "repo" / "ext")) == ""


def test_a_pasta_que_e_repositorio_devolve_o_proprio_commit(tmp_path: Path) -> None:
    esperado = _repositorio(tmp_path / "ext")
    assert instalador._commit_da_pasta(tmp_path / "ext") == esperado


def test_instalar_pasta_comum_nao_chama_o_git(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    chamadas: list[list[str]] = []
    de_verdade = instalador._git

    def _espiao(args, **kwargs):  # type: ignore[no-untyped-def]
        chamadas.append(list(args))
        return de_verdade(args, **kwargs)

    monkeypatch.setattr(instalador, "_git", _espiao)
    lg = Lugares(codigo=tmp_path / "codigo", dados=tmp_path / "dados",  # (noqa-acento)
                 registro=tmp_path / "config" / "mods.json",
                 estado=tmp_path / "run" / "mods-estado.json")
    _repositorio(tmp_path / "repo")

    instalador.instalar(str(_extensao(tmp_path / "repo" / "ext")), lugares=lg)

    assert chamadas == []
