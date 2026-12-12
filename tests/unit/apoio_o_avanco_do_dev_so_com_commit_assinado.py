from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.app.actions import troca_no_fim_do_jogo as troca
from hefesto_dualsense4unix.app.actions import versao_ao_abrir as va

RAIZ = Path(__file__).resolve().parents[2]
LISTA = "assets/assinaturas/quem-assina"


def _git(pasta: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(pasta), *args], capture_output=True, text=True, check=True,
    ).stdout.strip()


def _chave(pasta: Path, nome: str) -> Path:
    caminho = pasta / "chaves" / nome
    caminho.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", nome, "-f", str(caminho)],
                   check=True, capture_output=True)
    return caminho


def _linha_da_lista(chave: Path) -> str:
    tipo, corpo = chave.with_suffix(".pub").read_text(encoding="utf-8").split()[:2]
    return f'{chave.name} namespaces="git" {tipo} {corpo}\n'


def assinar_todo_commit(base: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    chave = _chave(base, "da-casa")
    monkeypatch.delenv("SSH_AUTH_SOCK", raising=False)
    pares = (("commit.gpgsign", "true"), ("gpg.format", "ssh"), ("user.signingkey", str(chave)))
    for indice, (nome, valor) in enumerate(pares):
        monkeypatch.setenv(f"GIT_CONFIG_KEY_{indice}", nome)
        monkeypatch.setenv(f"GIT_CONFIG_VALUE_{indice}", valor)
    monkeypatch.setenv("GIT_CONFIG_COUNT", str(len(pares)))
    return chave


def gravar_a_lista(pasta: Path, *chaves: Path) -> None:
    arquivo = pasta / LISTA
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text("".join(_linha_da_lista(chave) for chave in chaves), encoding="utf-8")
    subprocess.run(["git", "-C", str(pasta), "add", LISTA], check=True)


class Casa:
    def __init__(self, base: Path, chave: Path) -> None:
        self.base = base
        self.chave = chave
        self.remoto = base / "Hefesto-Team" / "hefesto-dualsense4unix.git"
        self.remoto.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", "--bare", "-b", "dev", str(self.remoto)], check=True)
        self.autor = base / "autor"
        subprocess.run(["git", "clone", "-q", str(self.remoto), str(self.autor)], check=True,
                       capture_output=True)
        _git(self.autor, "checkout", "-q", "-B", "dev")
        self.escrever(LISTA, _linha_da_lista(chave))
        self.inicio = self.commitar(chave)
        _git(self.autor, "push", "-q", "origin", "dev")
        self.clone = base / "clone"
        subprocess.run(["git", "clone", "-q", "-b", "dev", str(self.remoto), str(self.clone)],
                       check=True, capture_output=True)

    def escrever(self, caminho: str, texto: str) -> None:
        arquivo = self.autor / caminho
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(texto, encoding="utf-8")
        _git(self.autor, "add", caminho)

    def commitar(self, chave: Path | None) -> str:
        assina = ["-c", "commit.gpgsign=true", "-c", "gpg.format=ssh",
                  "-c", f"user.signingkey={chave}"] if chave else ["-c", "commit.gpgsign=false"]
        _git(self.autor, *assina, "commit", "-q", "-m", "muda")
        return _git(self.autor, "rev-parse", "HEAD")

    def publicar(self, chave: Path | None, caminho: str = "src/um.py", texto: str = "x\n",
                 *, forcar: bool = False) -> str:
        self.escrever(caminho, texto)
        alvo = self.commitar(chave)
        _git(self.autor, "push", "-q", *(["-f"] if forcar else []), "origin", "dev")
        return alvo

    def topo(self) -> str:
        return _git(self.clone, "rev-parse", "HEAD")


@pytest.fixture
def base(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.delenv("SSH_AUTH_SOCK", raising=False)
    for papel in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{papel}_NAME", "t")
        monkeypatch.setenv(f"GIT_{papel}_EMAIL", "t@t.t")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "estado"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    (tmp_path / "run").mkdir()
    (tmp_path / "estado").mkdir()
    from hefesto_dualsense4unix.utils import xdg_paths

    monkeypatch.setattr(xdg_paths, "state_dir", lambda ensure=False: tmp_path / "estado")
    monkeypatch.setattr(troca, "_jogo_aberto", lambda: False)
    return tmp_path


@pytest.fixture
def casa(base: Path) -> Casa:
    return Casa(base, _chave(base, "da-casa"))


class Pedidos:
    def __init__(self) -> None:
        self.feitos: list[str] = []

    def disparar(self, _itens: Any) -> None:
        self.feitos.append("serviço")

    def instalar(self, _raiz: Path) -> None:
        self.feitos.append("install")


def _avancar(casa: Casa, alvo: str, pedidos: Pedidos) -> bool:
    _git(casa.clone, "fetch", "-q", "origin", "dev")
    return va.aplicar(casa.clone, alvo, jogo_aberto=lambda: False,
                      disparar=pedidos.disparar, instalar=pedidos.instalar)


