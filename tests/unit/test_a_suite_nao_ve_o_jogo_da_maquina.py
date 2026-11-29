"""A suíte não pergunta ao ``/proc`` real se há jogo aberto.

``quem_o_jogo_le.ha_jogo_aberto`` lê o ``/proc``, o ``/sys`` e o ``/dev`` da máquina, e a guarda do
``steam_game_running`` não a cobre. A cura é um fixture de sessão em ``tests/conftest.py`` que
aponta as raízes para pastas vazias; quem quer um jogo monta o seu de mentira. A régua põe um
processo com a assinatura de jogo VIVO na máquina e confere que a pergunta do produto, sem dublê,
segue dizendo que não há jogo.
"""

from __future__ import annotations

import os
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import (
    quem_o_jogo_le,
    reposicao_dos_lancadores,
    uhid_gamepad,
)


@pytest.fixture()
def jogo_vivo_na_maquina() -> Iterator[int]:
    """Um ``sleep`` com a assinatura ``SteamGameId`` no ambiente: o que o leitor chama de jogo."""
    ambiente = {**os.environ, "SteamGameId": "480"}
    processo = subprocess.Popen(["sleep", "60"], env=ambiente)
    try:
        fim = time.monotonic() + 5
        while time.monotonic() < fim and not Path(f"/proc/{processo.pid}/environ").exists():
            time.sleep(0.01)
        yield processo.pid
    finally:
        processo.kill()
        processo.wait()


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


def test_o_jogo_vivo_na_maquina_existe_para_quem_le_o_proc_real(jogo_vivo_na_maquina: int) -> None:
    """O instrumento vale: lido no ``/proc`` real, o ``sleep`` com a assinatura conta como jogo."""
    assert Path(f"/proc/{jogo_vivo_na_maquina}/environ").read_bytes().count(b"SteamGameId=") == 1
    assert quem_o_jogo_le.ha_jogo_aberto("/proc") is True
    assert quem_o_jogo_le.conta_como_jogo(
        "sleep", "sleep\x0060", pid=jogo_vivo_na_maquina, meu_pid=os.getpid(), raiz_proc="/proc"
    )


def test_a_pergunta_do_produto_nao_ve_o_jogo_da_maquina(jogo_vivo_na_maquina: int) -> None:
    """MORDIDA: sem o fixture, a pergunta sem dublê enxerga o ``sleep`` e responde que há jogo."""
    assert Path(f"/proc/{jogo_vivo_na_maquina}").is_dir()
    assert quem_o_jogo_le.ha_jogo_aberto() is False
    assert uhid_gamepad.JOGO_ABERTO() is False


def test_o_teste_que_quer_um_jogo_monta_o_seu(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """O jogo de mentira entra por uma raiz própria: a suíte não impede, só não o inventa."""
    proc = tmp_path / "proc"
    (proc / "4242").mkdir(parents=True)
    (proc / "4242" / "environ").write_bytes(b"SteamGameId=480\0")
    (proc / "4242" / "comm").write_text("jogo\n", encoding="utf-8")
    (proc / "4242" / "cmdline").write_bytes(b"jogo\0")
    (proc / "4242" / "stat").write_text("4242 (jogo) S 1 1 1 0 0\n", encoding="utf-8")
    assert quem_o_jogo_le.ha_jogo_aberto(str(proc), meu_pid=1) is True
    monkeypatch.setattr(quem_o_jogo_le, "RAIZ_PROC", str(proc))
    assert quem_o_jogo_le.ha_jogo_aberto(meu_pid=1) is True

