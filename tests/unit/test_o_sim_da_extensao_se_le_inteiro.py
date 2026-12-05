"""O «sim» da extensão se lê inteiro.

Sprint O-SIM-DA-EXTENSAO-SE-LE-INTEIRO-01.

Medido em 06/11/2026: o aviso e as permissões moravam na dica da chave (280 px, sem rolagem, sem
clique): 685 px de altura para o Modo imersão numa janela de 855, e o consentimento ficava onde
não se lê. A cura: a chave da extensão que pede o «sim» abre uma folha por cima da aba, com o
aviso no alto, as permissões em cartões por grupo (Lê do controle, Lê do jogo, Muda no controle,
Rede, e Outras para o que o desenho não nomeia) e o «Aceitar e ligar» no rodapé, que liga. A dica
da chave fica curta. Genérico: nenhuma prova cita extensão de verdade.

MORDIDAS (29/11/2026, executadas sobre a cura e devolvidas):

- o ``_armar_o_sim`` que devolve sempre ``None`` reprova
  ``test_o_clique_na_chave_abre_a_folha_com_o_aviso_e_cada_permissao``;
- o botão tirado do ``sim_miolo_html`` reprova ``test_o_aceitar_e_ligar_mora_dentro_da_folha``;
- o ``GESTO_DO_SIM`` trocado por ``ligar-modificacao`` na chave reprova
  ``test_a_chave_que_pede_o_sim_abre_a_folha_e_a_dica_fica_curta``;
- o cartão que corta a lista em dez reprova
  ``test_a_extensao_de_22_permissoes_mostra_as_22_sem_cortar``;
- o ``grava=`` tirado do gesto ``ver-o-sim-da-modificacao`` reprova
  ``test_o_gesto_do_sim_declara_que_grava`` (o gesto que não tem o que ler liga pela chave, e a
  régua de clique o tomaria por inofensivo).
"""
from __future__ import annotations

import re
from typing import Any

from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import (  # noqa: F401
    _a07,
    _entrada,
    _fonte,
    _Ponte,
    ctx,
    lar,
)

_AVISO = "Extensão independente. Jogue só o que você comprou."
_PERMISSOES = ("ler:estado", "ler:jogo.vibracao", "escrever:luz", "rede:local")
_PEDIDOS_DO_DESENHO = exp.PEDIDOS_DO_SIM_DO_DESENHO


def _folha(carga: dict[str, Any]) -> str:
    return carga["blocos"]["#sim-janela"]


def _cartoes(miolo: str) -> dict[str, list[str]]:
    achados: dict[str, list[str]] = {}
    for cartao in re.findall(r'<div class="ac-card">.*?</ul></div>', miolo, re.S):
        titulo = re.search(r'</svg>([^<]+)</span><span class="ac-sub">(\d+)<', cartao)
        itens = re.findall(r"<li>([^<]*)</li>", cartao)
        assert titulo and int(titulo.group(2)) == len(itens), "a contagem do cartão mente"
        achados[titulo.group(1)] = itens
    return achados


def test_a_chave_que_pede_o_sim_abre_a_folha_e_a_dica_fica_curta() -> None:
    """D-2911-O-SIM-DA-EXTENSAO-SE-LE-NUMA-FOLHA."""
    ext = exp.Extensao("t", "Tema", "Muda as cores.", "#", ligada=False, pede="Usa a rede.")
    html = exp.extensao_html(ext)
    assert f'href="{exp.JANELA_DO_SIM}"' in html
    assert f'data-gesto="{exp.GESTO_DO_SIM}"' in html
    assert 'data-gesto="ligar-modificacao"' not in html
    assert f'data-dica="{exp.DICA_DO_SIM}"' in html and "Usa a rede." not in html
    assert len(exp.DICA_DO_SIM) <= 60


def test_a_chave_desligada_sem_o_que_ler_segue_ligando_direto() -> None:
    ext = exp.Extensao("t", "Tema", "Muda as cores.", "#", ligada=False)
    html = exp.extensao_html(ext)
    assert 'data-gesto="ligar-modificacao"' in html and exp.GESTO_DO_SIM not in html


def test_cada_pedido_cai_no_cartao_do_grupo_dele() -> None:
    esperado = {
        "ler:estado": "controle", "ler:botoes": "controle", "ler:modo.aba": "controle",
        "ler:microfone.nivel": "controle", "ler:sistema.som": "computador",
        "ler:jogo.vibracao": "jogo",
        "ler:perfil.jogo": "jogo", "ler:jogo.tela": "jogo", "escrever:luz": "muda",
        "escrever:mira": "muda", "rede:nenhuma": "rede", "rede:internet": "rede",
        "bluetooth": "outras", "lancador": "outras", "tema": "outras",
        "comando:retroarch --menu": "outras", "aparelho:hidraw:054c:0ce6": "outras",
    }
    for pedido, grupo in esperado.items():
        assert exp.grupo_do_sim(pedido) == grupo, pedido


def test_a_folha_do_desenho_traz_os_cinco_cartoes_com_a_contagem() -> None:
    miolo = exp.sim_miolo_html(
        "Modo imersão", exp.AVISO_DO_SIM_DO_DESENHO,
        [(x, x.upper()) for x in _PEDIDOS_DO_DESENHO], "imersao")
    cartoes = _cartoes(miolo)
    assert sorted(cartoes) == sorted(
        ["Lê do controle", "Lê do jogo", "Lê do computador", "Muda no controle", "Rede"])
    assert sum(len(v) for v in cartoes.values()) == len(_PEDIDOS_DO_DESENHO)
    assert exp.AVISO_DO_SIM_DO_DESENHO in miolo


def test_o_aceitar_e_ligar_mora_dentro_da_folha() -> None:
    miolo = exp.sim_miolo_html("Tema", _AVISO, [("ler:estado", "Ler.")], "tema")
    rodape = miolo.split('<div class="tn-rod">', 1)[1]
    assert 'data-gesto="ligar-modificacao" data-v="tema"' in rodape
    assert f">{exp.ROTULO_DO_SIM}</a>" in rodape and f">{exp.ROTULO_DE_CANCELAR}</a>" in rodape
    topo = miolo.split('<div class="tn-corpo">', 1)[1].split('<div class="sim-grade">', 1)[0]
    assert _AVISO in topo


def test_sem_aviso_a_folha_nao_traz_a_faixa_do_aviso() -> None:
    assert "sim-atencao" not in exp.sim_miolo_html("Tema", "", [("ler:estado", "Ler.")], "tema")


def test_o_clique_na_chave_abre_a_folha_com_o_aviso_e_cada_permissao(
        lar, ctx, tmp_path) -> None:  # noqa: F811
    a07 = _a07()
    from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import _instalar

    _instalar(a07, ctx, _fonte(tmp_path, permissoes=_PERMISSOES, extra={"aviso": _AVISO}))
    lista = a07._a_pintura_agora(ctx)["blocos"][".ext-lista"]
    assert f'data-gesto="{exp.GESTO_DO_SIM}"' in lista
    carga = a07.ver_o_sim_da_modificacao(ctx, {"v": "toque"}, _Ponte())
    assert carga.get("armou") is True and _entrada(lar, "toque").ligada is False
    folha = _folha(carga)
    assert _AVISO in folha and "Ler os botões" in folha
    assert "Usar a rede desta casa." in folha
    assert 'data-gesto="ligar-modificacao" data-v="toque"' in folha
    dica = carga["blocos"][".ext-lista"].split(f'data-gesto="{exp.GESTO_DO_SIM}"', 1)[1]
    dica = dica.split('data-dica="', 1)[1].split('"', 1)[0]
    assert dica == exp.DICA_DO_SIM and _AVISO not in dica


def test_o_aceitar_e_ligar_da_folha_liga_e_a_folha_sai_da_pintura(
        lar, ctx, tmp_path) -> None:  # noqa: F811
    a07 = _a07()
    from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import _instalar

    _instalar(a07, ctx, _fonte(tmp_path, permissoes=_PERMISSOES, extra={"aviso": _AVISO}))
    a07.ver_o_sim_da_modificacao(ctx, {"v": "toque"}, _Ponte())
    feito = a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    entrada = _entrada(lar, "toque")
    assert feito["recado"] == "Toque ligada." and entrada.ligada is True
    assert entrada.aviso_aceito == _AVISO
    assert "#sim-janela" not in feito["blocos"]


def test_o_ligar_sem_ter_visto_a_folha_continua_so_armando(lar, ctx, tmp_path) -> None:  # noqa: F811
    a07 = _a07()
    from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import _instalar

    _instalar(a07, ctx, _fonte(tmp_path, permissoes=_PERMISSOES))
    primeiro = a07.ligar_modificacao(ctx, {"v": "toque"}, _Ponte())
    assert primeiro.get("armou") is True and _entrada(lar, "toque").ligada is False


def test_a_extensao_que_nao_pede_nada_liga_pelo_gesto_da_folha(lar, ctx, tmp_path) -> None:  # noqa: F811
    a07 = _a07()
    from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import _instalar

    _instalar(a07, ctx, _fonte(tmp_path, permissoes=()))
    feito = a07.ver_o_sim_da_modificacao(ctx, {"v": "toque"}, _Ponte())
    assert feito.get("armou") is None and _entrada(lar, "toque").ligada is True


def test_a_extensao_de_23_permissoes_mostra_as_23_sem_cortar() -> None:
    frases = [(p, f"Frase {i} do pedido {p}.") for i, p in enumerate(_PEDIDOS_DO_DESENHO)]
    assert len(frases) == 23
    miolo = exp.sim_miolo_html("Modo imersão", exp.AVISO_DO_SIM_DO_DESENHO, frases, "imersao")
    for _p, frase in frases:
        assert frase in miolo
    assert sum(len(v) for v in _cartoes(miolo).values()) == 23
    longa = [(f"escrever:x{i}", f"Frase longa {i}.") for i in range(15)]
    um_so = _cartoes(exp.sim_miolo_html("Tema", "", longa, "tema"))
    assert [len(v) for v in um_so.values()] == [15], "o cartão cortou a lista"


def test_a_janela_da_folha_nasce_na_pagina_e_o_desenho_a_traz() -> None:
    assert "aceitar" in exp.JANELAS
    telas = exp.telas()
    assert 'id="aceitar"' in telas and 'id="sim-janela"' in telas
    assert "Aceitar e ligar · Modo imersão" in telas
    assert "{{SIM}}" not in telas


def test_o_gesto_do_sim_declara_que_grava() -> None:
    from hefesto_dualsense4unix.interface import pacotes

    _a07()
    assert ("07-lancadores.html", exp.GESTO_DO_SIM) in pacotes.perigosos(), (
        "sem nada a ler, o gesto liga pela chave: grava como o ligar-modificacao")
