"""A suíte não pergunta ao ``/proc`` real se há jogo aberto.

``quem_o_jogo_le.ha_jogo_aberto`` lê o ``/proc``, o ``/sys`` e o ``/dev`` da máquina, e a guarda do
``steam_game_running`` não a cobre. A cura é um fixture de sessão em ``tests/conftest.py`` que
aponta as raízes para pastas vazias; quem quer um jogo monta o seu de mentira. A régua espia o
``os`` e o ``open`` do leitor e confere que a pergunta do produto, sem dublê, não toca nenhum
caminho da máquina: vale para qualquer coisa aberta, e nenhum processo com a assinatura de jogo
nasce na sessão, onde o serviço de quem usa o veria como jogo de verdade.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import (
    quem_o_jogo_le,
    reposicao_dos_lancadores,
    uhid_gamepad,
)

DA_MAQUINA = ("/proc", "/sys", "/dev")

ESPIADOS = ("listdir", "scandir", "readlink", "stat", "lstat")


def _da_maquina(caminho: object) -> str | None:
    if isinstance(caminho, bytes):
        caminho = caminho.decode("utf-8", "replace")
    if not isinstance(caminho, (str, os.PathLike)):
        return None
    texto = os.fspath(caminho)
    if not isinstance(texto, str):
        return None
    return texto if any(texto == r or texto.startswith(r + "/") for r in DA_MAQUINA) else None


class _OsEspiado:
    """O ``os`` de verdade, com o caminho de cada leitura anotado quando é da máquina."""

    def __init__(self, lidos: list[str]) -> None:
        self._lidos = lidos

    def __getattr__(self, nome: str) -> Any:
        original = getattr(os, nome)
        if nome not in ESPIADOS:
            return original
        return _anotando(original, self._lidos)


def _anotando(original: Callable[..., Any], lidos: list[str]) -> Callable[..., Any]:
    def espiado(caminho: Any = ".", *args: Any, **kwargs: Any) -> Any:
        achado = _da_maquina(caminho)
        if achado is not None:
            lidos.append(achado)
        return original(caminho, *args, **kwargs)

    return espiado


@pytest.fixture()
def lidos_da_maquina(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    lidos: list[str] = []
    modulos: tuple[ModuleType, ...] = (quem_o_jogo_le, reposicao_dos_lancadores)
    for modulo in modulos:
        monkeypatch.setattr(modulo, "os", _OsEspiado(lidos))
        monkeypatch.setattr(modulo, "open", _anotando(open, lidos), raising=False)
    yield lidos


@pytest.mark.parametrize(
    "raiz",
    [
        (quem_o_jogo_le, "RAIZ_PROC", "/proc"),
        (quem_o_jogo_le, "RAIZ_SYS", "/sys"),
        (quem_o_jogo_le, "RAIZ_DEV", "/dev"),
        (reposicao_dos_lancadores, "RAIZ_PROC", "/proc"),
    ],
    ids=["leitor-proc", "leitor-sys", "leitor-dev", "reposicao-proc"],
)
def test_as_raizes_do_leitor_do_jogo_sao_pastas_vazias_na_suite(
    raiz: tuple[object, str, str],
) -> None:
    """MORDIDA: sem o fixture de sessão, as raízes voltam a ser as da máquina."""
    modulo, nome, da_maquina = raiz
    atual = getattr(modulo, nome)
    assert atual != da_maquina, f"{nome} aponta a {da_maquina} da máquina"
    assert Path(atual).is_dir() and os.listdir(atual) == [], f"{nome} não é uma pasta vazia"


def test_o_espiao_ve_a_leitura_do_proc_da_maquina(
    lidos_da_maquina: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """O instrumento vale: com a raiz na máquina, a pergunta lê o ``/proc`` e o espião vê."""
    monkeypatch.setattr(quem_o_jogo_le, "RAIZ_PROC", "/proc")
    monkeypatch.setattr(quem_o_jogo_le, "RAIZ_SYS", "/sys")
    quem_o_jogo_le.ha_jogo_aberto()
    assert "/proc" in lidos_da_maquina, lidos_da_maquina
    assert any(c.startswith("/sys") for c in lidos_da_maquina), lidos_da_maquina


def test_a_pergunta_do_produto_nao_le_a_maquina(lidos_da_maquina: list[str]) -> None:
    """MORDIDA: sem o fixture, a pergunta sem dublê lê o ``/proc`` e o ``/sys`` da máquina."""
    assert quem_o_jogo_le.ha_jogo_aberto() is False
    assert uhid_gamepad.JOGO_ABERTO() is False
    assert lidos_da_maquina == [], f"a pergunta leu a máquina: {sorted(set(lidos_da_maquina))}"


def test_o_teste_que_quer_um_jogo_monta_o_seu(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """O jogo de mentira entra por uma raiz própria: a suíte não impede, só não o inventa."""
    proc = tmp_path / "proc"
    (proc / "4242").mkdir(parents=True)
    (proc / "4242" / "environ").write_bytes(b"SteamGameId=9900480\0")
    (proc / "4242" / "comm").write_text("jogo\n", encoding="utf-8")
    (proc / "4242" / "cmdline").write_bytes(b"jogo\0")
    (proc / "4242" / "stat").write_text("4242 (jogo) S 1 1 1 0 0\n", encoding="utf-8")
    assert quem_o_jogo_le.ha_jogo_aberto(str(proc), meu_pid=1) is True
    monkeypatch.setattr(quem_o_jogo_le, "RAIZ_PROC", str(proc))
    assert quem_o_jogo_le.ha_jogo_aberto(meu_pid=1) is True
