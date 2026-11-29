"""O install não oferece o AppImage com janela, que parava de abrir fora da pasta de build.

O AppImage da janela nascia de uma venv (não relocável): o AppRun apontava para o caminho absoluto
da pasta de build e para o python3.12 de quem construiu. O formato saiu do instalador, o construtor
foi apagado, e `--format=appimage` diz o formato portátil com janela, o Flatpak.

Prova D-2911-O-INSTALL-NAO-OFERECE-APPIMAGE-COM-JANELA.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
INSTALL = RAIZ / "install.sh"
CONSTRUTOR_DA_JANELA = RAIZ / "scripts" / "build_appimage_gui.sh"
DA_PROVA = Path(__file__).name


def _rodar(*args: str, stdin: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(INSTALL), *args], input=stdin, capture_output=True, text=True, timeout=60,
        env={"PATH": os.environ["PATH"], "HOME": "/nonexistent"}, cwd=RAIZ,
    )


def test_o_construtor_da_janela_nao_existe_mais() -> None:
    """D-2911-O-INSTALL-NAO-OFERECE-APPIMAGE-COM-JANELA."""
    assert not CONSTRUTOR_DA_JANELA.exists()


def test_nenhum_arquivo_do_repositorio_chama_o_construtor_da_janela() -> None:
    achados = subprocess.run(
        ["git", "grep", "-l", "-F", "-e", "build_appimage_gui", "--", ".",
         ":!docs/process", ":!docs/research", ":!docs/data", ":!docs/specs.html",
         f":!tests/unit/{DA_PROVA}", ":!.github/workflows/ci.yml"],
        cwd=RAIZ, capture_output=True, text=True,
    ).stdout.split()
    assert achados == [], achados


def test_a_ajuda_nao_cita_o_formato() -> None:
    proc = _rodar("--help")
    assert proc.returncode == 0
    assert "appimage" not in proc.stdout.lower()


def test_o_formato_appimage_sai_com_2_e_aponta_o_flatpak() -> None:
    for argumento in (["--format=appimage"], ["--appimage"]):
        proc = _rodar(*argumento, "--dry-run")
        assert proc.returncode == 2, (argumento, proc.stderr)
        assert "--flatpak" in proc.stderr
        assert "nada foi instalado" in proc.stderr


def test_o_formato_invalido_lista_so_os_tres() -> None:
    proc = _rodar("--format=zip")
    assert proc.returncode == 2
    assert "native|flatpak|deb" in proc.stderr


def test_o_menu_lista_os_tres_formatos_e_o_tres_e_o_deb() -> None:
    texto = INSTALL.read_text(encoding="utf-8")
    assert "3) deb " in texto
    assert "3) appimage" not in texto
    assert "format_appimage" not in texto

