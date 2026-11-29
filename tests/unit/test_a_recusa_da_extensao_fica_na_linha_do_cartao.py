"""A recusa de ligar e a de atualizar ficam na linha do cartão da extensão.

Sprint A-RECUSA-DA-EXTENSAO-FICA-NA-LINHA-DO-CARTAO-01.

Medido em 29/11/2026, no ``_resposta`` da 07 (``pacotes/a07_lancadores.py``): só o instalar
guardava a recusa (``_MEXIDA.recusa_do_instalar``, a marca «Não instalou» ao lado do campo). Ligar
e atualizar recusavam pelo diário e pela piscada do botão (``voltouDoVoo``, 1,5 s): a linha da
extensão no ``.ext-lista`` saía sem marca, e a pessoa ficava sem o motivo.

A cura, na origem: ``_marcando_a_recusa`` guarda a palavra e a frase por extensão, e
``desenho_da_experimental.extensao_html`` põe a marca ao lado da versão, no molde do
``tm-recusa`` do instalar, com a frase inteira na dica, até o próximo gesto sobre a extensão.

D-2911-A-RECUSA-DA-EXTENSAO-FICA-NA-LINHA-DO-CARTAO: a palavra do ligar é «Não ligou» (a do
desenho escolhido) e a do atualizar é «Não atualizou», a mesma forma curta (por delegação, a
validar pelo usuário).

MORDIDAS (29/11/2026, executadas sobre a cura e devolvidas):

- o ``_marcando_a_recusa`` que não guarda a recusa (``_MEXIDA.recusa_da_extensao[...] = ...``
  apagado) reprova os casos do ligar, do atualizar e da mesa mista;
- o ``_recusa_da_extensao`` que devolve ``""`` reprova os mesmos;
- o ``pop`` que limpa a marca no começo do gesto, apagado, reprova
  ``test_o_proximo_gesto_apaga_a_marca``;
- a regra ``.ext-lista .tm-recusa`` tirada do ``experimental.css`` reprova
  ``test_a_marca_da_linha_tem_a_cor_do_desenho``.
"""
# ruff: noqa: F811
from __future__ import annotations

import pathlib
import re

import pytest

from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import (  # noqa: F401
    _a07,
    _fonte,
    _Ponte,
    ctx,
    lar,
)

RAIZ = pathlib.Path(__file__).resolve().parents[2]
CSS = RAIZ / "src" / "hefesto_dualsense4unix" / "interface" / "experimental" / "experimental.css"

MARCA = re.compile(
    r'<span class="ext-ver">[^<]*</span>'
    r'<span class="tm-recusa" tabindex="0" data-dica="([^"]*)">([^<]*)</span></span>')


def _linha(html: str, mod_id: str) -> str:
    """O trecho de ``.ext-lista`` da extensão pedida."""
    partes = re.split(r'(?=<div class="ext" data-modificacao=)', html)
    achadas = [p for p in partes if f'data-modificacao="{mod_id}"' in p.split("\n", 1)[0]]
    assert achadas, f"a linha de {mod_id} não está na lista"
    return achadas[0]


def _lista(a07, ctx) -> str:
    return a07.pacote(ctx)["blocos"][".ext-lista"]


def _instalar(a07, ctx, tmp_path: pathlib.Path, mod_id: str, nome: str) -> pathlib.Path:
    pasta = _fonte(tmp_path, mod_id, nome=nome)
    a07.instalar_modificacao(ctx, {"forma": {"mod-endereco": str(pasta)}}, _Ponte())
    return pasta


def _estragar_o_manifesto_instalado(lar, mod_id: str) -> str:
    """O manifesto da cópia instalada deixa de ler: o ``ligar`` recusa. Devolve o original."""
    caminho = lar.codigo / mod_id / "hefesto-mod.json"
    original = caminho.read_text(encoding="utf-8")
    caminho.write_text("{ isto não é json", encoding="utf-8")
    return original


def test_o_ligar_que_recusa_deixa_a_marca_ao_lado_da_versao(lar, ctx, tmp_path) -> None:
    """D-2911-A-RECUSA-DA-EXTENSAO-FICA-NA-LINHA-DO-CARTAO."""
    a07 = _a07()
    _instalar(a07, ctx, tmp_path, "toque", "Toque")
    _estragar_o_manifesto_instalado(lar, "toque")
    assert not MARCA.search(_linha(_lista(a07, ctx), "toque")), "marca antes do gesto"
    with pytest.raises(RuntimeError) as recusa:
        a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    achada = MARCA.search(_linha(_lista(a07, ctx), "toque"))
    assert achada is not None, "a recusa do ligar não chegou à linha do cartão"
    assert achada.group(2) == "Não ligou"
    assert achada.group(1) == str(recusa.value).replace('"', "&quot;")
    assert achada.group(1), "a dica vem sem o motivo"


def test_a_chave_que_pede_o_sim_e_recusa_antes_da_folha_tambem_deixa_a_marca(
        lar, ctx, tmp_path) -> None:
    """O primeiro clique da chave de quem pede permissão abre a folha do «sim»; se o manifesto
    não lê, a recusa vem ali, e é a mesma do ligar."""
    a07 = _a07()
    a07.instalar_modificacao(
        ctx, {"forma": {"mod-endereco": str(_fonte(tmp_path, permissoes=("rede:local",)))}},
        _Ponte())
    _estragar_o_manifesto_instalado(lar, "toque")
    with pytest.raises(RuntimeError):
        a07.ver_o_sim_da_modificacao(ctx, {"v": "toque"}, _Ponte())
    achada = MARCA.search(_linha(_lista(a07, ctx), "toque"))
    assert achada is not None and achada.group(2) == "Não ligou"


def test_a_marca_e_so_da_extensao_que_recusou(lar, ctx, tmp_path) -> None:
    a07 = _a07()
    _instalar(a07, ctx, tmp_path, "toque", "Toque")
    _instalar(a07, ctx, tmp_path, "luz", "Luz")
    _estragar_o_manifesto_instalado(lar, "toque")
    with pytest.raises(RuntimeError):
        a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    lista = _lista(a07, ctx)
    assert MARCA.search(_linha(lista, "toque"))
    assert "tm-recusa" not in _linha(lista, "luz")


def test_o_proximo_gesto_apaga_a_marca(lar, ctx, tmp_path) -> None:
    a07 = _a07()
    _instalar(a07, ctx, tmp_path, "toque", "Toque")
    original = _estragar_o_manifesto_instalado(lar, "toque")
    with pytest.raises(RuntimeError):
        a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    assert MARCA.search(_linha(_lista(a07, ctx), "toque"))
    (lar.codigo / "toque" / "hefesto-mod.json").write_text(original, encoding="utf-8")
    a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    assert "tm-recusa" not in _lista(a07, ctx), "a marca ficou depois do ligar que deu certo"


def test_o_atualizar_que_recusa_deixa_a_marca_ao_lado_da_versao(lar, ctx, tmp_path) -> None:
    a07 = _a07()
    pasta = _instalar(a07, ctx, tmp_path, "toque", "Toque")
    (pasta / "hefesto-mod.json").write_text("{ isto não é json", encoding="utf-8")
    with pytest.raises(RuntimeError) as recusa:
        a07.mais_da_modificacao(ctx, {"v": "toque:atualizar"}, _Ponte())
    achada = MARCA.search(_linha(_lista(a07, ctx), "toque"))
    assert achada is not None, "a recusa do atualizar não chegou à linha do cartão"
    assert achada.group(2) == "Não atualizou"
    assert achada.group(1) == str(recusa.value).replace('"', "&quot;")


def test_a_dica_da_marca_vai_escapada(lar, ctx, tmp_path) -> None:
    a07 = _a07()
    _instalar(a07, ctx, tmp_path, "toque", "Toque")
    _estragar_o_manifesto_instalado(lar, "toque")
    a07._MEXIDA.recusa_da_extensao["toque"] = ("Não ligou", '"><b>x</b>')
    linha = _linha(_lista(a07, ctx), "toque")
    assert "<b>x</b>" not in linha and "&lt;b&gt;x" in linha


def test_a_marca_de_extensao_que_saiu_nao_volta_com_o_mesmo_id(lar, ctx, tmp_path) -> None:
    a07 = _a07()
    _instalar(a07, ctx, tmp_path, "toque", "Toque")
    a07._MEXIDA.recusa_da_extensao["toque"] = ("Não ligou", "motivo")
    a07.mais_da_modificacao(ctx, {"v": "toque:remover"}, _Ponte())
    a07.mais_da_modificacao(ctx, {"v": "toque:remover"}, _Ponte())
    assert "toque" not in a07._MEXIDA.recusa_da_extensao
    _instalar(a07, ctx, tmp_path, "toque", "Toque")
    assert "tm-recusa" not in _lista(a07, ctx)


@pytest.mark.parametrize("mesa", [
    [],
    [("usb", 1)],
    [("bt", 2), ("usb", 3)],
    [("usb", 1), ("bt", 2), ("usb", 3), ("bt", 4)],
    [("bt", 1), ("bt", 2), ("bt", 3), ("bt", 4)],
])
def test_a_linha_diz_o_mesmo_com_qualquer_mesa_de_controles(lar, tmp_path, mesa) -> None:
    """P1 a P4, cabo e rádio, toda mistura: o quadro das extensões não depende de controle
    nenhum, e a marca da recusa sai igual."""
    import sys

    sys.path.insert(0, str(RAIZ / "src" / "hefesto_dualsense4unix" / "interface"))
    import pacotes

    a07 = _a07()
    contexto = pacotes.Contexto(
        state={"controllers": [{"uniq": f"aa:bb:cc:00:00:0{n}", "transport": t, "player": n}
                               for t, n in mesa]},
        mesa=[], conectados=[f"aa:bb:cc:00:00:0{n}" for _, n in mesa], estados={})
    _instalar(a07, contexto, tmp_path, "toque", "Toque")
    _estragar_o_manifesto_instalado(lar, "toque")
    with pytest.raises(RuntimeError):
        a07.ligar_modificacao(contexto, {"v": "toque"}, _Ponte())
    achada = MARCA.search(_linha(_lista(a07, contexto), "toque"))
    assert achada is not None and achada.group(2) == "Não ligou"


def test_a_marca_da_linha_tem_a_cor_do_desenho() -> None:
    css = CSS.read_text(encoding="utf-8")
    regra = re.search(r"(\.ext-instalar \.tm-recusa,\.ext-lista \.tm-recusa)\s*\{([^}]*)\}", css)
    assert regra is not None, "a marca da linha da extensão não tem regra"
    assert "var(--orange)" in regra.group(2) and "var(--red)" not in regra.group(2)
