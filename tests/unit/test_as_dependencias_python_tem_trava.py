import re
import subprocess
from pathlib import Path

import pytest
from packaging.version import Version

tomllib = pytest.importorskip("tomllib")

RAIZ = Path(__file__).resolve().parents[2]
LIB = RAIZ / "scripts" / "lib" / "saude_da_venv.sh"
LINHA = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;]+)")
PEDIDO = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:>=\s*([^\s;,]+))?")


def _canonico(nome: str) -> str:
    return re.sub(r"[-_.]+", "-", nome).lower()


def _trava() -> dict[str, list[str]]:
    achadas: dict[str, list[str]] = {}
    for linha in (RAIZ / "travas-python.txt").read_text(encoding="utf-8").splitlines():
        casou = LINHA.match(linha.strip())
        if casou:
            achadas.setdefault(_canonico(casou.group(1)), []).append(casou.group(2))
    return achadas


def _pedidos() -> list[str]:
    projeto = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    extras = projeto["optional-dependencies"]
    return [*projeto["dependencies"], *extras["emulation"], *extras["cosmic"]]


def _nome(pedido: str) -> str:
    casou = PEDIDO.match(pedido)
    assert casou, pedido
    return _canonico(casou.group(1))


def test_toda_dependencia_de_execucao_esta_travada() -> None:
    trava = _trava()
    faltam = [p for p in _pedidos() if _nome(p) not in trava]
    assert faltam == []


def test_toda_linha_da_trava_e_nome_igual_a_versao() -> None:
    linhas = [
        linha.strip()
        for linha in (RAIZ / "travas-python.txt").read_text(encoding="utf-8").splitlines()
        if linha.strip() and not linha.lstrip().startswith("#")
    ]
    assert linhas
    assert [linha for linha in linhas if not LINHA.match(linha)] == []


def test_a_trava_nao_fica_abaixo_de_nenhum_piso() -> None:
    trava = _trava()
    pisos = [
        linha.strip()
        for linha in (RAIZ / "constraints.txt").read_text(encoding="utf-8").splitlines()
        if linha.strip() and not linha.startswith("#")
    ]
    for pedido in [*pisos, *_pedidos()]:
        casou = PEDIDO.match(pedido)
        assert casou, pedido
        if not casou.group(2):
            continue
        for versao in trava.get(_canonico(casou.group(1)), []):
            assert Version(versao) >= Version(casou.group(2)), pedido


def _rodar(tmp_path: Path, nasceu: str) -> str:
    chamadas = tmp_path / "chamadas.txt"
    pip = tmp_path / "pip"
    pip.write_text(f'#!/usr/bin/env bash\nprintf "%s\\n" "$*" >> "{chamadas}"\n', encoding="utf-8")
    pip.chmod(0o755)
    travas = tmp_path / "travas.txt"
    travas.write_text("rich==15.0.0\n", encoding="utf-8")
    subprocess.run(
        ["bash", "-c", f'source "{LIB}"; instalar_as_travas "{pip}" "{travas}" {nasceu} '
                       f'"{tmp_path / "registro.log"}"'],
        check=True, timeout=30)
    return chamadas.read_text(encoding="utf-8") if chamadas.exists() else ""


def test_a_venv_que_nasceu_recebe_a_trava_sem_resolver_de_novo(tmp_path: Path) -> None:
    chamada = _rodar(tmp_path, "1")
    assert "--no-deps -r" in chamada and "travas.txt" in chamada


def test_a_venv_que_ja_existia_nao_e_rebaixada(tmp_path: Path) -> None:
    assert _rodar(tmp_path, "0") == ""
