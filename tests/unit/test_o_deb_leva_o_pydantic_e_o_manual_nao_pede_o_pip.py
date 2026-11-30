"""O `.deb` leva o pydantic 2 na venv dele, e o manual não manda instalá-lo à mão (30/11/2026).

A sprint O-DEB-LEVA-O-PYDANTIC-E-O-MANUAL-PARA-DE-PEDIR-O-PIP-01. A fonte viva é o
`scripts/build_deb.sh`: enquanto ele cria a venv (`-m venv`) e instala o produto na venv com o pip
da venv, nenhuma folha de `docs/usage/` nem o `README.md` pode mandar `pip install` do pydantic. O
trecho do manual que explica o erro cita o caminho da venv e o `/usr/bin` que o script grava.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

_RAIZ = Path(__file__).resolve().parents[2]
_SCRIPT = _RAIZ / "scripts" / "build_deb.sh"
_PYPROJECT = _RAIZ / "pyproject.toml"
_TROUBLESHOOTING = _RAIZ / "docs" / "usage" / "troubleshooting.md"

_PIP_DO_PYDANTIC = re.compile(r"pip\s+install[^`]{0,200}?pydantic", re.IGNORECASE)
_VENV_CRIADA = re.compile(r'-m\s+venv\b.*"\$\{?VENV_DIR\}?"')
_PIP_DA_VENV = re.compile(r'"\$\{?VENV_PIP\}?"\s+install\b')
_VENV_FINAL = re.compile(r'^FINAL_VENV="([^"]+)"', re.MULTILINE)
_LANCADOR = re.compile(r"/usr/bin/hefesto-dualsense4unix\b")


def _o_deb_leva_a_venv(script: str) -> bool:
    return bool(_VENV_CRIADA.search(script) and _PIP_DA_VENV.search(script))


def _as_folhas_do_manual() -> list[Path]:
    return [*sorted((_RAIZ / "docs" / "usage").glob("*.md")), _RAIZ / "README.md"]


def _as_linhas_que_pedem_o_pip(texto: str) -> list[int]:
    return [texto.count("\n", 0, m.start()) + 1 for m in _PIP_DO_PYDANTIC.finditer(texto)]


def test_o_script_ainda_cria_a_venv_e_instala_na_venv() -> None:
    assert _o_deb_leva_a_venv(_SCRIPT.read_text(encoding="utf-8")), (
        "scripts/build_deb.sh não cria a venv nem instala na venv: a régua perdeu a premissa"
    )


def test_o_pyproject_pede_o_pydantic_2() -> None:
    assert re.search(r'"pydantic>=2', _PYPROJECT.read_text(encoding="utf-8"))


@pytest.mark.parametrize("folha", _as_folhas_do_manual(), ids=lambda p: p.name)
def test_nenhuma_folha_manda_instalar_o_pydantic_a_mao(folha: Path) -> None:
    if not _o_deb_leva_a_venv(_SCRIPT.read_text(encoding="utf-8")):
        return
    linhas = _as_linhas_que_pedem_o_pip(folha.read_text(encoding="utf-8"))
    assert not linhas, (
        f"{folha.relative_to(_RAIZ)}:{linhas[0]} manda instalar o pydantic pelo pip, "
        "e o .deb já leva o pydantic 2 na venv dele (scripts/build_deb.sh)"
    )


def test_o_manual_aponta_para_onde_o_deb_grava_a_venv() -> None:
    script = _SCRIPT.read_text(encoding="utf-8")
    final = _VENV_FINAL.search(script)
    assert final is not None, "scripts/build_deb.sh sem FINAL_VENV"
    assert _LANCADOR.search(script), "scripts/build_deb.sh não grava o lançador em /usr/bin"
    manual = " ".join(_TROUBLESHOOTING.read_text(encoding="utf-8").split())
    secao = manual.split("## O pydantic do sistema é antigo", 1)[1].split("## ", 1)[0]
    assert final.group(1) in secao, f"a seção não cita {final.group(1)}"
    assert "/usr/bin" in secao, "a seção não diz que o lançador do pacote está em /usr/bin"
    assert "command -v hefesto-dualsense4unix" in secao


def test_a_regua_morde_o_conselho_antigo() -> None:
    antigo = "para o `.deb`, rode antes `pip install --user 'pydantic>=2'`.\n"
    assert _as_linhas_que_pedem_o_pip("a\nb\n" + antigo) == [3]
    assert not _as_linhas_que_pedem_o_pip("o `.deb` não pede nada antes.\n")


def test_sem_a_venv_no_script_a_premissa_cai() -> None:
    script = _SCRIPT.read_text(encoding="utf-8")
    sem_venv = script.replace("-m venv", "-m nada")
    sem_pip = script.replace('"${VENV_PIP}" install', 'echo install')
    assert sem_venv != script and sem_pip != script
    assert not _o_deb_leva_a_venv(sem_venv)
    assert not _o_deb_leva_a_venv(sem_pip)
