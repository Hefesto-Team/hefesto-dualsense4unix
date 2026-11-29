"""D-1911-A-SESSAO-NASCE-DENTRO-DE-UM-ORCAMENTO-DE-CONTEXTO: o gerado e a cópia saem da busca."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

RAIZ = Path(__file__).resolve().parents[2]


def _desenho() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "_o_desenho_da_busca", RAIZ / "scripts" / "check_o_desenho_aprovado.py")
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["_o_desenho_da_busca"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


def _arvore(tmp_path: Path) -> tuple[Path, Path, Path]:
    ensaio, publicado = tmp_path / "mockup", tmp_path / "publicado"
    ensaio.mkdir()
    publicado.mkdir()
    (ensaio / "01-igual.html").write_text("<p>a</p>\n", encoding="utf-8")
    (publicado / "01-igual.html").write_text("<p>a</p>\n", encoding="utf-8")
    (ensaio / "02-diferente.html").write_text("<p>b</p>\n", encoding="utf-8")
    (publicado / "02-diferente.html").write_text("<p>velho</p>\n", encoding="utf-8")
    (ensaio / "03-so-no-desenho.html").write_text("<p>c</p>\n", encoding="utf-8")
    return tmp_path, ensaio, publicado


def test_o_ignore_lista_o_gerado_e_so_o_desenho_igual_ao_publicado(tmp_path: Path) -> None:
    raiz, ensaio, publicado = _arvore(tmp_path)
    linhas = _desenho().conteudo_do_ignore(raiz, ensaio, publicado).splitlines()
    listadas = [linha for linha in linhas if not linha.startswith("#")]
    assert listadas == ["docs/specs.html", "mockup/01-igual.html"]


def test_mockup_igual_fora_da_lista_reprova(tmp_path: Path) -> None:
    raiz, ensaio, publicado = _arvore(tmp_path)
    faltam, sobram = _desenho().divergencia_do_ignore("docs/specs.html\n", raiz, ensaio, publicado)
    assert faltam == ["mockup/01-igual.html"] and sobram == []


def test_mockup_diferente_dentro_da_lista_reprova(tmp_path: Path) -> None:
    raiz, ensaio, publicado = _arvore(tmp_path)
    texto = "docs/specs.html\nmockup/01-igual.html\nmockup/02-diferente.html\n"
    faltam, sobram = _desenho().divergencia_do_ignore(texto, raiz, ensaio, publicado)
    assert faltam == [] and sobram == ["mockup/02-diferente.html"]


def test_o_publicar_regrava_a_parte_do_ignore(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    raiz, ensaio, publicado = _arvore(tmp_path)
    desenho = _desenho()
    monkeypatch.setattr(desenho, "RAIZ", raiz)
    monkeypatch.setattr(desenho, "ENSAIO", ensaio)
    monkeypatch.setattr(desenho, "PUBLICADO", publicado)
    monkeypatch.setattr(desenho, "IGNORE", raiz / ".ignore")
    monkeypatch.setattr(desenho, "DECLARACOES", ensaio / "DIVERGENCIAS.md")
    assert desenho.regravar_o_ignore() is True
    assert desenho.regravar_o_ignore() is False
    escrito = (raiz / ".ignore").read_text(encoding="utf-8")
    assert desenho.divergencia_do_ignore(escrito, raiz, ensaio, publicado) == ([], [])
    assert "mockup/02-diferente.html" not in (raiz / ".ignore").read_text(encoding="utf-8")
    assert desenho.publicar(["02"]) == 0
    assert "mockup/02-diferente.html" in (raiz / ".ignore").read_text(encoding="utf-8")


def test_a_pagina_em_trabalho_listada_nao_reprova_e_a_sem_declaracao_sim(tmp_path: Path) -> None:
    raiz, ensaio, publicado = _arvore(tmp_path)
    texto = "docs/specs.html\nmockup/01-igual.html\nmockup/02-diferente.html\n"
    desenho = _desenho()
    assert desenho.divergencia_que_reprova(
        texto, raiz, ensaio, publicado, em_trabalho={"02-diferente.html"}) == ([], [])
    assert desenho.divergencia_que_reprova(
        texto, raiz, ensaio, publicado, em_trabalho=set()) == ([], ["mockup/02-diferente.html"])
    assert desenho.divergencia_que_reprova(
        "docs/specs.html\n", raiz, ensaio, publicado,
        em_trabalho={"01-igual.html"}) == (["mockup/01-igual.html"], [])


def test_o_ignore_da_arvore_de_verdade_esta_em_dia() -> None:
    texto = (RAIZ / ".ignore").read_text(encoding="utf-8")
    faltam, sobram = _desenho().divergencia_que_reprova(texto)
    assert (faltam, sobram) == ([], []), (
        "o `.ignore` diverge da árvore: rode `scripts/check_o_desenho_aprovado.py --ignore`")
    assert "docs/specs.html" in texto.splitlines()
