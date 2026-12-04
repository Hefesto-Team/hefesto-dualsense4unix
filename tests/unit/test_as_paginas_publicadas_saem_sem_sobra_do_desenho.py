"""As páginas publicadas saem sem a sobra do desenho.

Sprint A-ILUMINACAO-PUBLICADA-SAI-SEM-SOBRA-DO-DESENHO-01. Lê as páginas publicadas: todo
comentário do `<style>` abre e fecha, nenhum texto fica no lugar do seletor (o navegador
descartaria a regra seguinte junto), nenhuma traz a `<div class="nota">` da legenda do desenho,
e a frase do caso de ensaio não mora em `src/`.

MORDIDA (04/12/2026): a 04 publicada de `7944fa5ce` reprova as quatro (a página mora em `src/`); o
«O caso é o seu» devolvido a um `.py` de `src/` reprova só a última.
"""
from __future__ import annotations

import pathlib
import re

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
SRC = RAIZ / "src/hefesto_dualsense4unix"
PAGINAS = sorted((SRC / "interface/paginas").glob("*.html"))
CARACTERES_DE_SELETOR = re.compile(r"""^[A-Za-z0-9_\-.#:>+~*,()\[\]="'^$|!%@/\\\s]*$""")


def _folhas(página: pathlib.Path) -> list[str]:
    return re.findall(r"<style[^>]*>(.*?)</style>", página.read_text(encoding="utf-8"), re.S)


def _preludios(css: str) -> list[str]:
    """O texto antes de cada `{`, sem comentário e sem cadeia entre aspas."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    css = re.sub(r'"[^"]*"|\'[^\']*\'', '""', css)
    return [p.strip() for p in re.findall(r"(?:^|(?<=[{};]))([^{};]*)\{", css)]


def test_ha_paginas_publicadas() -> None:
    assert PAGINAS, "a pasta das páginas publicadas está vazia: as réguas daqui leriam nada"


@pytest.mark.parametrize("página", PAGINAS, ids=lambda p: p.name)
def test_cada_comentario_do_css_abre_e_fecha(página: pathlib.Path) -> None:
    for css in _folhas(página):
        sobra = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        assert "/*" not in sobra and "*/" not in sobra, (
            f"{página.name}: um comentário do <style> não abre ou não fecha, e o navegador "
            f"descarta a regra que vem depois: {sobra[max(0, sobra.find('*/') - 120):][:160]!r}")


@pytest.mark.parametrize("página", PAGINAS, ids=lambda p: p.name)
def test_o_css_nao_tem_prosa_fora_de_regra(página: pathlib.Path) -> None:
    prosa = [p for css in _folhas(página) for p in _preludios(css)
             if not CARACTERES_DE_SELETOR.match(p)]
    assert not prosa, f"{página.name}: texto no lugar do seletor: {prosa[0][:160]!r}"


@pytest.mark.parametrize("página", PAGINAS, ids=lambda p: p.name)
def test_a_pagina_nao_traz_a_legenda_do_desenho(página: pathlib.Path) -> None:
    assert not re.search(r'class="nota[" ]', página.read_text(encoding="utf-8")), (
        f"{página.name} traz a `<div class=\"nota\">` do desenho: o produto a esconde, mas a "
        f"revisão do desenho vai junto na página")


def test_a_frase_do_ensaio_nao_mora_em_src() -> None:
    achados = [str(f.relative_to(RAIZ)) for f in SRC.rglob("*")
               if f.suffix in {".py", ".html", ".js", ".css"}
               and "O caso é o seu" in f.read_text(encoding="utf-8")]
    assert not achados, f"a frase do caso de ensaio voltou ao produto em {achados}"
