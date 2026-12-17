from __future__ import annotations

import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
REGRAS = RAIZ / "docs" / "REGRAS.md"
VITRINES = ("README.md", ".github/CONTRIBUTING.md")


def _titulos_do_adr() -> list[str]:
    achados = re.findall(r"^### (\d+)\. (.+)$", REGRAS.read_text(encoding="utf-8"), re.M)
    assert [int(n) for n, _ in achados] == list(range(1, len(achados) + 1))
    return [t.strip() for _, t in achados]


def _titulos_da_vitrine(caminho: str) -> list[str]:
    texto = (RAIZ / caminho).read_text(encoding="utf-8")
    secao = re.search(r"^## As dez regras\n(.*?)(?=^## |\Z)", texto, re.M | re.S)
    assert secao, f"{caminho} não tem a seção «As dez regras»"
    return [t.strip() for t in re.findall(r"^\d+\. (.+)$", secao.group(1), re.M)]


def test_as_regras_sao_dez() -> None:
    assert len(_titulos_do_adr()) == 10


@pytest.mark.parametrize("caminho", VITRINES)
def test_a_vitrine_repete_os_titulos_do_adr(caminho: str) -> None:
    assert _titulos_da_vitrine(caminho) == _titulos_do_adr()


@pytest.mark.parametrize("caminho", VITRINES)
def test_a_vitrine_aponta_o_adr(caminho: str) -> None:
    alvos = re.findall(r"\]\(([^)]*REGRAS\.md)\)", (RAIZ / caminho).read_text(encoding="utf-8"))
    assert alvos and all((RAIZ / caminho).parent.joinpath(a).resolve() == REGRAS for a in alvos)


def test_toda_regra_diz_como_se_confere_e_a_regua_citada_existe() -> None:
    texto = REGRAS.read_text(encoding="utf-8")
    blocos = re.split(r"^### \d+\. .+$", texto.split("## Consequências")[0], flags=re.M)[1:]
    assert all("**Como se confere:**" in b for b in blocos)
    citados = re.findall(r"`((?:tests|scripts|docs)/[^` ]+)`", texto)
    assert citados and not [c for c in citados if not (RAIZ / c).exists()]
    portoes = (RAIZ / "scripts" / "portoes.sh").read_text(encoding="utf-8")
    listas = re.findall(r"port(?:ão|ões)\s+((?:`[^`]+`(?:,\s+|\s+e\s+)?)+)", texto)
    nomes = [n for lista in listas for n in re.findall(r"`([^`]+)`", lista) if "/" not in n]
    assert len(nomes) >= 5 and not [n for n in nomes if f'"{n}|' not in portoes]
