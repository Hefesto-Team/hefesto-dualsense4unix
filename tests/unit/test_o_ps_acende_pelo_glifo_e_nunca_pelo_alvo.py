"""O PS da aba Conexões acende pelo glifo, nunca pelo círculo do alvo do clique.

O grupo do PS tem só o alvo do clique, um círculo `sem-tinta` menor que o glifo e fora do centro
dele. As réguas avaliam o CSS gerado (o visto do teste e o brilho do acionador) contra o desenho
publicado da página, com um casador do tamanho do que o gerador escreve.

A MORDIDA: pintar o `.peca` do PS em `css_dos_vistos`, ou tirar o glifo de `onde_a_peca_acende`,
reprova estas réguas.
"""
from __future__ import annotations

import pathlib
import re
import xml.etree.ElementTree as ET
from typing import Any

import pytest

PAGINA = (pathlib.Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix"
          / "interface" / "paginas" / "08-conexoes.html")  # (noqa-acento)
FORMAS = ("path", "circle", "rect", "ellipse", "polygon", "polyline", "line")
_PARTE = re.compile(r"#[\w-]+|\.[\w-]+|:not\(\.[\w-]+\)|[a-z]+")


@pytest.fixture
def a08() -> Any:
    from tests.conftest import exigir_gi_real

    exigir_gi_real("importa `interface.pacotes.a08_conexoes`, que carrega o GTK")
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes

    return a08_conexoes


def _desenho(janela: str) -> ET.Element:
    """O `<svg>` do DualSense dentro da janela `janela` da página publicada."""
    pagina = PAGINA.read_text(encoding="utf-8")
    trecho = pagina[pagina.index(f'id="{janela}"'):]
    trecho = trecho[trecho.index("<svg"):]
    fim = trecho.index("</svg>") + len("</svg>")
    return ET.fromstring(trecho[:fim])


def _local(no: ET.Element) -> str:
    return no.tag.rsplit("}", 1)[-1]


def _classes(no: ET.Element) -> set[str]:
    return set((no.get("class") or "").split())


def _casa(no: ET.Element, composto: str) -> bool:
    partes = _PARTE.findall(composto)
    assert "".join(partes) == composto, f"seletor fora do casador: {composto!r}"
    for p in partes:
        if p.startswith("#") and no.get("id") != p[1:]:
            return False
        if p.startswith(".") and p[1:] not in _classes(no):
            return False
        if p.startswith(":not(") and p[6:-1] in _classes(no):
            return False
        if p[0].isalpha() and _local(no) != p:
            return False
    return True


def _pais(raiz: ET.Element) -> dict[ET.Element, ET.Element]:
    return {filho: pai for pai in raiz.iter() for filho in pai}


def _casados(raiz: ET.Element, seletor: str, fora: str) -> list[ET.Element]:
    compostos = seletor.split()
    assert compostos and compostos[0] == fora, (seletor, fora)
    compostos = compostos[1:]
    pais = _pais(raiz)
    achados = []
    for no in raiz.iter():
        if not _casa(no, compostos[-1]):
            continue
        resto, acima = compostos[:-1], pais.get(no)
        while resto and acima is not None:
            if _casa(acima, resto[-1]):
                resto = resto[:-1]
            acima = pais.get(acima)
        if not resto:
            achados.append(no)
    return achados


def _regras(css: str) -> list[tuple[list[str], str]]:
    return [([s.strip() for s in sel.split(",")], decl)
            for sel, decl in re.findall(r"([^{}]+)\{([^{}]*)\}", css)]


def _tem_tinta(no: ET.Element) -> bool:
    """Algo que se vê: uma forma com tinta, sem ser o alvo `sem-tinta`."""
    return any(_local(f) in FORMAS and "sem-tinta" not in _classes(f)
               and (f.get("fill") or "") != "none" for f in no.iter())


def _conferir(css: str, raiz: ET.Element, fora: str, prefixo: str, pecas: list[str]) -> None:
    acesos: set[str] = set()
    for seletores, decl in _regras(css):
        for seletor in seletores:
            casados = _casados(raiz, seletor, fora)
            assert casados, f"{seletor!r} não acende nada no desenho"
            if "fill:" in decl or "color:" in decl:
                pintados = [n.get("id") or _local(n) for n in casados
                            if "sem-tinta" in _classes(n)]
                assert not pintados, (
                    f"{seletor!r} pinta o alvo sem tinta do clique: um disco desalinhado do glifo")
            if any(k in decl for k in ("filter:", "fill:", "color:")) and any(
                    _tem_tinta(no) for no in casados):
                acesos.update(t[1:] for t in re.findall(r"#[\w-]+", seletor))
    for peca in pecas:
        visto = {f"{prefixo}{peca}", f"{prefixo}glifo-{peca}"} & acesos
        assert visto, f"o brilho de `{peca}` não cai em nada que se vê (acesos: {sorted(acesos)})"


def test_cada_botao_visto_acende_no_que_se_ve_e_o_alvo_nunca_se_pinta(a08: Any) -> None:
    from hefesto_dualsense4unix.core.curva_do_analogico import BOTOES_DO_TESTE

    raiz = _desenho("testar-controle")
    for botao in BOTOES_DO_TESTE:
        peca = a08.PECA_DO_BOTAO_DO_TESTE.get(botao, botao)
        _conferir(a08.css_dos_vistos(frozenset({botao})), raiz, "#testar-controle",
                  a08.PREFIXO_DO_TESTE, [peca])
    todas = [a08.PECA_DO_BOTAO_DO_TESTE.get(b, b) for b in BOTOES_DO_TESTE]
    _conferir(a08.css_dos_vistos(frozenset(BOTOES_DO_TESTE)), raiz, "#testar-controle",
              a08.PREFIXO_DO_TESTE, todas)


def test_o_ps_visto_acende_o_glifo_dele(a08: Any) -> None:
    css = a08.css_dos_vistos(frozenset({"ps"}))
    raiz = _desenho("testar-controle")
    halo = [s for sel, decl in _regras(css) if "filter:" in decl for s in sel]
    glifos = [n for s in halo for n in _casados(raiz, s, "#testar-controle")
              if n.get("id") == f"{a08.PREFIXO_DO_TESTE}glifo-ps"]
    assert glifos and _tem_tinta(glifos[0])
    cor = [s for sel, decl in _regras(css) if "color:#bd93f9" in decl for s in sel]
    assert [n for s in cor for n in _casados(raiz, s, "#testar-controle")
            if n.get("id") == f"{a08.PREFIXO_DO_TESTE}glifo-ps"], (
        "o PS visto não pinta o glifo com a cor do visto: ele sumiria entre os acesos")


def test_o_ensaio_da_pagina_publicada_nao_pinta_o_alvo_do_ps(a08: Any) -> None:
    pagina = PAGINA.read_text(encoding="utf-8")
    estilo = re.search(r'<style data-campo="teste-brilho"[^>]*>([^<]*)</style>', pagina)
    assert estilo is not None
    m, entrada = a08.medida_do_ensaio()
    ficha = a08.ficha_do_teste(m, entrada, "", a08.SEGUNDOS_DO_REPOUSO)
    assert estilo.group(1) == a08.css_dos_vistos(ficha.vistos), (
        "a página publicada não traz o brilho do gerador: publique a 08 de novo")
    _conferir(estilo.group(1), _desenho("testar-controle"), "#testar-controle",
              a08.PREFIXO_DO_TESTE, [])


def test_o_ps_no_acionador_acende_o_glifo(a08: Any) -> None:
    rascunho = a08._Rascunho(alvo="aa:bb:cc:00:00:a1", chave="a1", nome="Acionador",
                             controle="aabbcc000001", teclas=[[30, "Tecla 1", "ps"]])
    css = a08.css_do_brilho(rascunho)
    _conferir(css, _desenho("acionador"), "#acionador", a08.PREFIXO_DA_PECA["dualsense"],
              ["ps"])
