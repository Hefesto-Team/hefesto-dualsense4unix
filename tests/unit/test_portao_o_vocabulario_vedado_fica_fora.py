"""O portão do vocabulário vedado morde: num repositório de mentira, com uma lista de mentira.

D-0612-O-VOCABULARIO-DAS-EXTENSOES-PROPRIAS-FICA-FORA. Os termos de verdade moram fora do git; aqui
a lista é de palavras inventadas, e a régua prova que reprova o termo no conteúdo e no nome do
arquivo, que nunca o imprime, que o caminho com `!` fica fora e que sem a lista só a exigência
reprova.

MORDIDAS (06/12/2026, md5 conferido): o ``medir`` sem a busca no nome do arquivo reprova o caso do
nome; a lista sem o `re.IGNORECASE` reprova o caso da caixa; o ``!`` ignorado reprova o caso do
caminho de fora; a falta da lista que passa com a exigência reprova o caso da exigência.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
PORTAO = RAIZ / "scripts" / "check_o_vocabulario_vedado_fica_fora.py"
VEDADOS = ("zumbaluz", r"motor\s+de\s+trevo")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    raiz = tmp_path / "repo"
    raiz.mkdir()
    _git(raiz, "init", "-q")
    _escreve(raiz, "LEIAME.md", "nada vedado aqui\n")
    return raiz


@pytest.fixture
def lista(tmp_path: Path) -> Path:
    arquivo = tmp_path / "vocabulario-vedado"
    arquivo.write_text("# termos de mentira\n" + "\n".join(VEDADOS) + "\n!docs/fora/*\n",
                       encoding="utf-8")
    return arquivo


def _ambiente(tmp_path: Path, **extra: str) -> dict[str, str]:
    lar = tmp_path / "lar"
    lar.mkdir(exist_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith("HEFESTO_")}
    return {**env, "HOME": str(lar), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
            **extra}


def _git(raiz: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=x", "-c", "user.email=x@exemplo.invalid", *args],
        cwd=raiz, check=True, capture_output=True, text=True,
        env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"},
    ).stdout.strip()


def _escreve(raiz: Path, relativo: str, texto: str) -> None:
    alvo = raiz / relativo
    alvo.parent.mkdir(parents=True, exist_ok=True)
    alvo.write_text(texto, encoding="utf-8")
    _git(raiz, "add", relativo)


def _roda(raiz: Path, *args: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(PORTAO), *args], cwd=raiz, env=env,
                          capture_output=True, text=True, check=False)


def test_o_repositorio_limpo_passa(repo: Path, lista: Path, tmp_path: Path) -> None:
    r = _roda(repo, "--lista", str(lista), env=_ambiente(tmp_path))
    assert r.returncode == 0, r.stdout
    assert "2 termo(s), nada achado" in r.stdout


def test_o_termo_no_conteudo_reprova_sem_dizer_o_termo(
        repo: Path, lista: Path, tmp_path: Path) -> None:
    """D-0612-O-VOCABULARIO-DAS-EXTENSOES-PROPRIAS-FICA-FORA, que segura a
    D-1910-O-HEFESTO-E-PARA-TODA-IDADE-E-O-RESERVADO-MORA-NA-EXTENSAO."""
    _escreve(repo, "src/modulo.py", 'ROTULO = "o ZumbaLuz liga"\n')
    _escreve(repo, "docs/a.md", "um\no motor  de trevo gira\n")
    r = _roda(repo, "--lista", str(lista), env=_ambiente(tmp_path))
    assert r.returncode == 1
    assert "src/modulo.py:1: termo nº 1 da lista" in r.stdout, r.stdout
    assert "docs/a.md:2: termo nº 2 da lista" in r.stdout, r.stdout
    assert "zumbaluz" not in r.stdout.casefold() and "trevo" not in r.stdout


def test_o_termo_no_nome_do_arquivo_reprova(repo: Path, lista: Path, tmp_path: Path) -> None:
    """D-0612-O-VOCABULARIO-DAS-EXTENSOES-PROPRIAS-FICA-FORA."""
    _escreve(repo, "tests/test_o_zumbaluz_liga.py", "x = 1\n")
    r = _roda(repo, "--lista", str(lista), env=_ambiente(tmp_path))
    assert r.returncode == 1
    assert "termo nº 1 da lista, no nome do arquivo" in r.stdout, r.stdout


def test_o_caminho_com_exclamacao_fica_fora(repo: Path, lista: Path, tmp_path: Path) -> None:
    _escreve(repo, "docs/fora/nota.md", "zumbaluz\n")
    r = _roda(repo, "--lista", str(lista), env=_ambiente(tmp_path))
    assert r.returncode == 0, r.stdout


def test_a_lista_vem_do_ambiente_ou_da_casa(repo: Path, tmp_path: Path) -> None:
    _escreve(repo, "src/modulo.py", "zumbaluz\n")
    r = _roda(repo, env=_ambiente(tmp_path, HEFESTO_VOCABULARIO_VEDADO="zumbaluz\n"))
    assert r.returncode == 1, r.stdout
    casa = tmp_path / "lar" / ".config" / "hefesto"
    casa.mkdir(parents=True)
    (casa / "vocabulario-vedado").write_text("zumbaluz\n", encoding="utf-8")
    assert _roda(repo, env=_ambiente(tmp_path)).returncode == 1


def test_sem_a_lista_so_a_exigencia_reprova(repo: Path, tmp_path: Path) -> None:
    _escreve(repo, "src/modulo.py", "zumbaluz\n")
    r = _roda(repo, env=_ambiente(tmp_path))
    assert r.returncode == 0 and "nada medido" in r.stdout
    exigido = _roda(repo, env=_ambiente(tmp_path, HEFESTO_EXIGE_VOCABULARIO_VEDADO="1"))
    assert exigido.returncode == 1, exigido.stdout
