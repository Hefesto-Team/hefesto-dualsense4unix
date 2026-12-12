from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from hefesto_dualsense4unix.app.actions import troca_no_fim_do_jogo as troca
from tests.unit.apoio_o_avanco_do_dev_so_com_commit_assinado import (
    assinar_todo_commit,
    gravar_a_lista,
)


def _git(pasta: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(pasta), *args], capture_output=True, text=True, check=True,
    ).stdout.strip()


def _commitar(pasta: Path, caminho: str, texto: str = "x\n") -> str:
    arquivo = pasta / caminho
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(texto, encoding="utf-8")
    _git(pasta, "add", caminho)
    _git(pasta, "commit", "-q", "-m", f"muda {caminho}")
    return _git(pasta, "rev-parse", "HEAD")


class Casa:
    def __init__(self, base: Path, chave: Path) -> None:
        self.base = base
        self.remoto = base / "Hefesto-Team" / "hefesto-dualsense4unix.git"
        self.remoto.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", "--bare", "-b", "dev", str(self.remoto)], check=True)
        self.autor = base / "autor"
        subprocess.run(["git", "clone", "-q", str(self.remoto), str(self.autor)], check=True,
                       capture_output=True)
        _git(self.autor, "checkout", "-q", "-B", "dev")
        gravar_a_lista(self.autor, chave)
        self.inicio = _commitar(self.autor, "README.md")
        _git(self.autor, "push", "-q", "origin", "dev")
        self.clone = base / "clone"
        subprocess.run(["git", "clone", "-q", "-b", "dev", str(self.remoto), str(self.clone)],
                       check=True, capture_output=True)

    def publicar(self, caminho: str) -> str:
        alvo = _commitar(self.autor, caminho)
        _git(self.autor, "push", "-q", "origin", "dev")
        return alvo

    def publicar_mudanca_de_lugar(self) -> str:
        _git(self.autor, "mv", "assets/uma-unit.service", "docs-uma-unit.service")
        _git(self.autor, "commit", "-q", "-m", "muda de lugar")
        _git(self.autor, "push", "-q", "origin", "dev")
        _git(self.clone, "fetch", "-q", "origin", "dev")
        return _git(self.autor, "rev-parse", "HEAD")

    def topo(self) -> str:
        return _git(self.clone, "rev-parse", "HEAD")

    def retrato(self) -> tuple[str, str, str]:
        return (self.topo(), _git(self.clone, "rev-parse", "--abbrev-ref", "HEAD"),
                _git(self.clone, "status", "--porcelain"))


@pytest.fixture
def casa(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Casa:
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_AUTHOR_NAME", "t")
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "t@t.t")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "t")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "t@t.t")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "estado"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    (tmp_path / "run").mkdir()
    from hefesto_dualsense4unix.utils import xdg_paths

    monkeypatch.setattr(xdg_paths, "state_dir", lambda ensure=False: _pasta(tmp_path / "estado"))
    monkeypatch.setattr(xdg_paths, "config_dir", lambda ensure=False: _pasta(tmp_path / "config"))
    monkeypatch.setattr(troca, "_jogo_aberto", lambda: False)
    return Casa(tmp_path, assinar_todo_commit(tmp_path, monkeypatch))


def _pasta(caminho: Path) -> Path:
    caminho.mkdir(parents=True, exist_ok=True)
    return caminho


def _sem_jogo() -> bool:
    return False


