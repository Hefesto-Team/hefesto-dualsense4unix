"""A pasta de execução nunca cai no /tmp (A-PASTA-DE-EXECUCAO-NUNCA-CAI-NO-TMP-01).

O fifo da source de captura e o log do teclado na tela pedem a pasta ao dono
(``xdg_paths.runtime_dir``) e, sem a pasta, falham com a frase: nenhum nome fixo no ``/tmp``.
O ``.pid`` da bandeja saiu do ``/tmp`` antes (a trava é ``runtime_dir() / "bandeja.vez"``, aberta
com ``O_NOFOLLOW``): a régua o guarda.

MORDIDAS: devolver o ``or "/tmp"`` no ``_caminho_do_fifo`` reprova os testes do fifo; devolver o
``printf '/tmp/hefesto-osk.log'`` no ``install_osk.sh`` reprova o do teclado na tela.
"""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

from hefesto_dualsense4unix.app.actions import atos_da_bandeja
from hefesto_dualsense4unix.integrations import dualsense_bt_audio
from hefesto_dualsense4unix.integrations.dualsense_bt_audio import SourceVirtualPipeWire
from hefesto_dualsense4unix.utils import xdg_paths

RAIZ = Path(__file__).resolve().parents[2]
BASH = shutil.which("bash") or "/bin/bash"
NOME = "hefesto_mic_0000f0"


class _PlatformdirsDeMentira:
    appname = xdg_paths._APP

    def __init__(self, runtime: Path, cache: Path) -> None:
        self.user_runtime_dir = str(runtime)
        self.user_cache_dir = str(cache)


@pytest.fixture
def sem_variavel(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    pasta = tmp_path / "run" / xdg_paths._APP
    monkeypatch.setattr(xdg_paths, "_DIRS", _PlatformdirsDeMentira(pasta, tmp_path / "cache"))
    monkeypatch.setattr(xdg_paths, "_JA_CONFERIDAS", set())
    return pasta


def _source() -> SourceVirtualPipeWire:
    return SourceVirtualPipeWire(
        nome=NOME, descricao="Microfone", controle="aa:bb:cc:00:00:01", runner=lambda _a: None
    )


def test_o_fifo_sem_a_variavel_mora_na_pasta_do_dono(sem_variavel: Path) -> None:
    caminho = _source()._caminho_do_fifo()
    assert caminho == str(xdg_paths.runtime_dir() / f"hefesto-{NOME}.fifo")
    assert os.path.dirname(caminho) != "/tmp"
    assert stat.S_IMODE(sem_variavel.stat().st_mode) == 0o700


def test_o_fifo_com_a_variavel_mora_na_pasta_do_produto(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(xdg_paths, "_JA_CONFERIDAS", set())
    caminho = _source()._caminho_do_fifo()
    assert caminho == str(tmp_path / xdg_paths._APP / f"hefesto-{NOME}.fifo")


def test_pasta_que_nao_nasce_nao_carrega_modulo_nem_cai_no_tmp(
    sem_variavel: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sem_variavel.parent.write_text("arquivo no lugar da pasta", encoding="utf-8")
    chamadas: list[list[str]] = []

    def _runner(argv: list[str]) -> str | None:
        chamadas.append(argv)
        return "536870919"

    monkeypatch.setattr(dualsense_bt_audio, "_orfaos_se_o_pactl_responde", lambda _s: [])
    source = SourceVirtualPipeWire(
        nome=NOME, descricao="Microfone", controle="aa:bb:cc:00:00:01", runner=_runner
    )
    assert source._caminho_do_fifo() is None
    assert source.iniciar() is False
    assert not any("load-module" in argv for argv in chamadas)
    assert not Path(f"/tmp/hefesto-{NOME}.fifo").exists()


def test_a_bandeja_segue_com_a_vez_na_pasta_de_execucao(sem_variavel: Path) -> None:
    assert atos_da_bandeja.caminho_da_vez() == xdg_paths.runtime_dir() / "bandeja.vez"
    sem_variavel.mkdir(parents=True, exist_ok=True)
    alvo = sem_variavel.parent / "alvo-do-link"
    alvo.write_text("de quem usa", encoding="utf-8")
    (sem_variavel / "bandeja.vez").symlink_to(alvo)
    with pytest.raises(OSError):
        atos_da_bandeja.tomar_a_vez()
    assert alvo.read_text(encoding="utf-8") == "de quem usa"


def test_nenhum_dos_tres_pontos_inventa_pasta_no_tmp() -> None:
    for relativo in (
        "src/hefesto_dualsense4unix/app/actions/atos_da_bandeja.py",
        "src/hefesto_dualsense4unix/integrations/dualsense_bt_audio.py",
        "scripts/install_osk.sh",
    ):
        codigo = [
            linha
            for linha in (RAIZ / relativo).read_text(encoding="utf-8").splitlines()
            if not linha.lstrip().startswith("#")
        ]
        assert not [linha for linha in codigo if "/tmp" in linha], relativo


def test_o_teclado_na_tela_sem_mktemp_nao_escreve_no_tmp(tmp_path: Path) -> None:
    falsos = tmp_path / "bin"
    falsos.mkdir()
    for nome, corpo in (("mktemp", "exit 1"), ("sudo", "exit 0")):
        alvo = falsos / nome
        alvo.write_text(f"#!/bin/sh\n{corpo}\n", encoding="utf-8")
        alvo.chmod(0o755)
    sentinela = tmp_path / "estado" / "teclado.conf"
    ambiente = {
        "PATH": f"{falsos}:/usr/bin:/bin",
        "HOME": str(tmp_path),
        "HEFESTO_OSK_GERENCIADOR": "apt",
        "HEFESTO_OSK_INSTALADO": "nenhum",
        "HEFESTO_OSK_AMBIENTE": "outro",
        "HEFESTO_OSK_STATE": str(sentinela),
    }
    r = subprocess.run(
        [BASH, str(RAIZ / "scripts" / "install_osk.sh"), "--yes"],
        capture_output=True, text=True, env=ambiente, cwd=str(tmp_path), timeout=60,
    )
    assert r.returncode == 0, r.stderr
    assert "motivo=sem-pasta-temporaria" in sentinela.read_text(encoding="utf-8")
    assert "sem pasta temporária" in r.stderr
