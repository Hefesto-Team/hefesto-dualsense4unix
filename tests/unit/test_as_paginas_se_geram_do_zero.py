from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.conftest import exigir_gi_real

exigir_gi_real("importa o `interface.hefesto_vivo`, que carrega o GTK")

from hefesto_dualsense4unix.integrations.uinput_keyboard import SUPPORTED_KEYS
from hefesto_dualsense4unix.interface import gerar
from hefesto_dualsense4unix.interface.hefesto_vivo import monta
from hefesto_dualsense4unix.interface.pacotes import a13_mapa_do_controle as a13

RAIZ = Path(__file__).resolve().parents[2]


def test_do_zero_saem_todas_iguais_as_da_casa(tmp_path: Path) -> None:
    assert gerar.garantir(tmp_path) is True
    assert gerar.garantir(tmp_path) is False
    for nome in gerar.PAGINAS.values():
        assert (tmp_path / nome).read_bytes() == (gerar.PASTA / nome).read_bytes(), nome
    assert set(monta.as_abas_do_produto()) <= set(gerar.PAGINAS.values())


def test_so_se_gera_quando_falta_ou_quando_a_fonte_mudou(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    feitas: list[Path] = []
    monkeypatch.setattr(gerar, "gerar", feitas.append)
    for nome in gerar.PAGINAS.values():
        (tmp_path / nome).write_text("x")
    assert gerar.garantir(tmp_path, em_dia=True) is False
    os.utime(tmp_path / gerar.BASE, (1, 1))
    assert gerar.garantir(tmp_path) is False
    assert gerar.garantir(tmp_path, em_dia=True) is True
    (tmp_path / gerar.BASE).unlink()
    assert gerar.garantir(tmp_path) is True
    assert feitas == [tmp_path, tmp_path]


def test_a_pagina_que_nao_sai_diz_qual_foi(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(gerar.PAGINAS, "modulo_que_nao_existe", "99-nada.html")
    with pytest.raises(gerar.PaginaQueNaoSaiuError, match=r"99-nada\.html"):
        gerar._rodar("modulo_que_nao_existe", tmp_path / "s")


def test_a_pasta_de_onde_se_chama_nao_entra_no_caminho_dos_modulos(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "json.py").write_text("raise SystemExit('módulo plantado')\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(["", ".", os.environ.get("PYTHONPATH", "")]))
    assert gerar._rodar("calibrar", tmp_path / "s").is_file()


def test_a_pagina_sai_mesmo_quando_o_pip_tira_o_projeto_do_caminho(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "sitecustomize.py").write_text(
        f"import sys\nsys.path = [p for p in sys.path if p != {str(RAIZ / 'src')!r}]\n")
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join([str(tmp_path), os.environ.get("PYTHONPATH", "")]))
    assert gerar._rodar("calibrar", tmp_path / "s").is_file()


def test_toda_tecla_da_pagina_do_mapa_e_tecla_que_o_teclado_virtual_aceita() -> None:
    assert set(a13.CODIGO_DA_TECLA.values()) <= set(SUPPORTED_KEYS)


def test_o_pacote_leva_as_paginas_que_o_git_ignora() -> None:
    tomllib = pytest.importorskip("tomllib")
    constroi = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))
    hatch = constroi["tool"]["hatch"]["build"]
    assert hatch["artifacts"] == ["src/hefesto_dualsense4unix/interface/paginas/*.html"]
    gancho = hatch["hooks"]["custom"]["path"]
    assert (RAIZ / gancho).is_file()
    assert gancho in hatch["targets"]["sdist"]["only-include"]
    if shutil.which("git") is None or not (RAIZ / ".git").exists():
        pytest.skip("sem git")
    pasta = gerar.PASTA.relative_to(RAIZ)
    ignoradas = subprocess.run(
        ["git", "check-ignore", *(str(pasta / n) for n in gerar.PAGINAS.values())],
        cwd=RAIZ, capture_output=True, text=True, check=False).stdout.split()
    assert len(ignoradas) == len(gerar.PAGINAS)
