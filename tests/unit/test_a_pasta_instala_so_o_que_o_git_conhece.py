"""A pasta instala só o que o git conhece (29/11/2026).

A sprint A-PASTA-INSTALA-SO-O-QUE-O-GIT-CONHECE-01. D-2911-A-PASTA-INSTALA-SO-O-QUE-O-GIT-CONHECE:
instalar de uma pasta que é repositório git copia a lista do ``git ls-files`` (a Lovense levava
33 MB para 1,3 MB versionados); a pasta sem git copia tudo, como antes. Medida de antes da cura
(``_copiar_a_pasta`` sobre um repositório com ``estudo/`` ignorado e um arquivo novo sem ``git
add``): a cópia trazia os dois. O instalador, o registro e o git de verdade, num lar de mentira.

MORDIDA (29/11/2026): o ``_copiar_a_pasta`` voltado ao ``copytree`` reprova os testes do
ignorado, do não rastreado e do tamanho; sem a recusa do manifesto fora do git, a pasta cai na
frase de «não tem o hefesto-mod.json», que mente.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from hefesto_dualsense4unix.mods import instalador
from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError, Lugares

ID = "so-o-versionado"
_CORPO = {"id": ID, "nome": "Só o versionado", "versao": "1.0.0", "api": ">=2,<3",  # (noqa-acento)
          "licenca": "MIT", "tipos": ["tema"], "permissoes": ["tema"],  # (noqa-acento)
          "tema": {"botoes": "esquerda"}, "descricao": "Muda um detalhe.",  # (noqa-acento)
          "opcoes": []}  # (noqa-acento)


@pytest.fixture
def lar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Lugares:
    casa = tmp_path / "casa"
    for nome, valor in (("HOME", casa), ("XDG_CONFIG_HOME", casa / "c"),
                        ("XDG_DATA_HOME", casa / "d"), ("XDG_STATE_HOME", casa / "s"),
                        ("XDG_CACHE_HOME", casa / "k"), ("XDG_RUNTIME_DIR", casa / "r")):
        valor.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(nome, str(valor))
    return Lugares.do_xdg()


def _git(pasta: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t.t", *args],
        cwd=pasta, check=True, capture_output=True)


def _pasta(raiz: Path, *, com_git: bool) -> Path:
    pasta = raiz / "fonte"
    (pasta / "estudo").mkdir(parents=True)
    (pasta / "hefesto-mod.json").write_text(json.dumps(_CORPO), encoding="utf-8")
    (pasta / "mod.py").write_text("print('v')\n", encoding="utf-8")
    (pasta / "estudo" / "grande.bin").write_bytes(b"0" * 4096)
    (pasta / ".gitignore").write_text("estudo/\n__pycache__/\n.ruff_cache/\n", encoding="utf-8")
    if com_git:
        _git(pasta, "init", "-q")
        _git(pasta, "add", "hefesto-mod.json", "mod.py", ".gitignore")
        _git(pasta, "commit", "-q", "-m", "a versão")
    (pasta / "__pycache__").mkdir()
    (pasta / "__pycache__" / "mod.pyc").write_bytes(b"x")
    (pasta / "novo.txt").write_text("sem git add\n", encoding="utf-8")
    return pasta


def _os_arquivos(raiz: Path) -> list[str]:
    return sorted(str(p.relative_to(raiz)) for p in raiz.rglob("*")
                  if p.is_file() or p.is_symlink())


def test_o_ignorado_e_o_novo_sem_git_add_nao_chegam(lar: Lugares, tmp_path: Path) -> None:
    """Prova da D-2911-A-PASTA-INSTALA-SO-O-QUE-O-GIT-CONHECE."""
    pasta = _pasta(tmp_path, com_git=True)
    instalador.instalar(str(pasta), lugares=lar)
    assert _os_arquivos(lar.codigo / ID) == [".gitignore", "hefesto-mod.json", "mod.py"]


def test_a_pasta_sem_git_copia_tudo(lar: Lugares, tmp_path: Path) -> None:
    pasta = _pasta(tmp_path, com_git=False)
    instalador.instalar(str(pasta), lugares=lar)
    assert _os_arquivos(lar.codigo / ID) == sorted([
        ".gitignore", "__pycache__/mod.pyc", "estudo/grande.bin", "hefesto-mod.json",
        "mod.py", "novo.txt"])


def test_o_tamanho_instalado_e_o_do_que_o_git_versiona(lar: Lugares, tmp_path: Path) -> None:
    pasta = _pasta(tmp_path, com_git=True)
    instalador.instalar(str(pasta), lugares=lar)
    instalado = sum(p.stat().st_size for p in (lar.codigo / ID).rglob("*") if p.is_file())
    do_git = sum((pasta / c).stat().st_size for c in (
        "hefesto-mod.json", "mod.py", ".gitignore"))
    assert instalado == do_git
    assert instalado < (pasta / "estudo" / "grande.bin").stat().st_size


def test_o_arquivo_versionado_vai_com_o_conteudo_de_agora_e_o_link_vai_como_link(
        lar: Lugares, tmp_path: Path) -> None:
    pasta = _pasta(tmp_path, com_git=True)
    (pasta / "ligacao").symlink_to("mod.py")
    _git(pasta, "add", "ligacao")
    _git(pasta, "commit", "-q", "-m", "o link")
    (pasta / "mod.py").write_text("print('editado')\n", encoding="utf-8")
    (pasta / ".gitignore").unlink()
    instalador.instalar(str(pasta), lugares=lar)
    codigo = lar.codigo / ID
    assert (codigo / "mod.py").read_text("utf-8") == "print('editado')\n"
    assert (codigo / "ligacao").is_symlink() and os.readlink(codigo / "ligacao") == "mod.py"
    assert not (codigo / ".gitignore").exists()


def test_o_manifesto_fora_do_git_recusa_dizendo_que_o_git_nao_o_conhece(
        lar: Lugares, tmp_path: Path) -> None:
    pasta = _pasta(tmp_path, com_git=True)
    _git(pasta, "rm", "-q", "--cached", "hefesto-mod.json")
    with pytest.raises(InstalacaoRecusadaError) as exc:
        instalador.instalar(str(pasta), lugares=lar)
    assert "não está no git" in str(exc.value)
    assert not (lar.codigo / ID).exists()
    assert not [p for p in lar.codigo.iterdir() if p.name.startswith(".baixando-")]


def test_a_pasta_trocada_por_atalho_para_fora_recusa_e_nao_copia_o_de_fora(
        lar: Lugares, tmp_path: Path) -> None:
    """A pasta versionada que vira um atalho para fora da extensão não leva o arquivo de fora."""
    pasta = _pasta(tmp_path, com_git=True)
    (pasta / "sub").mkdir()
    (pasta / "sub" / "f.txt").write_text("de dentro", encoding="utf-8")
    _git(pasta, "add", "sub/f.txt")
    _git(pasta, "commit", "-qm", "sub")
    fora = tmp_path / "fora"
    fora.mkdir()
    (fora / "f.txt").write_text("segredo de fora", encoding="utf-8")
    for arquivo in (pasta / "sub").iterdir():
        arquivo.unlink()
    (pasta / "sub").rmdir()
    (pasta / "sub").symlink_to(fora, target_is_directory=True)
    destino = tmp_path / "destino"
    with pytest.raises(InstalacaoRecusadaError, match="atalho para fora"):
        instalador._copiar_a_pasta(pasta, destino)
    assert not any("segredo" in f.read_text(encoding="utf-8")
                   for f in destino.rglob("*") if f.is_file() and not f.is_symlink())
