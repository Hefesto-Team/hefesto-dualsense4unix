"""A aba desligada mostra a faixa com o botão Ligar.

Sprint A-ABA-DESLIGADA-MOSTRA-A-FAIXA-COM-O-BOTAO-LIGAR-01.

A aba cuja chave (a opção ``ligado`` de rótulo igual ao nome do grupo) está apagada nasce com uma
faixa no alto: a frase curta que o manifesto declara na opção (``desligada``) e o botão «Ligar»,
que faz o que o pontinho faz (mesmo gesto, mesmo pedido). Sem a frase, ou com a aba ligada, a
faixa não nasce. Genérico: nenhuma prova cita extensão de verdade.

MORDIDAS (29/11/2026, executadas sobre a cura e devolvidas):

- o ``_faixa_da_aba`` que devolve vazio reprova os testes da faixa na janela e no desenho;
- o ``desligada=x.desligada or ""`` arrancado do ``a07_lancadores`` reprova
  ``test_a_janela_do_produto_nasce_com_a_faixa_e_o_ligar_acende_a_aba``;
- o ``data-gesto`` tirado do botão reprova ``test_o_ligar_da_faixa_faz_o_que_o_pontinho_faz``;
- o teto ``FRASE_DA_ABA_DESLIGADA`` tirado do manifesto reprova
  ``test_o_manifesto_aceita_a_frase_na_opcao_ligado_e_recusa_a_longa``.
"""
from __future__ import annotations

import re
from typing import Any

import pytest

from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from hefesto_dualsense4unix.mods.manifesto import (
    FRASE_DA_ABA_DESLIGADA,
    Opcao,
)
from tests.unit.test_a_aba_lancadores_ganha_as_modificacoes import (  # noqa: F401
    _a07,
    _fonte,
    _instalar,
    ctx,
    lar,
)
from tests.unit.test_a_coluna_agora_e_o_parar_tudo_vem_do_servico import _Ponte

ESTADO = "publicar:acessorios.estado"
FRASE = "Toques desligados"
OPCOES = [
    {"id": "controle", "rotulo": "Controle", "tipo": "ligado",
     "padrao": False, "grupo": "Controle", "desligada": FRASE},  # (noqa-acento)
    {"id": "forca", "rotulo": "Força", "tipo": "deslizante", "minimo": 0,  # (noqa-acento)
     "maximo": 100, "passo": 5, "padrao": 100, "grupo": "Controle"},  # (noqa-acento)
    {"id": "avisar", "rotulo": "Avisar", "tipo": "ligado",
     "padrao": True, "grupo": "Geral"},  # (noqa-acento)
]
VIVO = {"ligado": True, "conexoes": [], "aparelhos": []}  # (noqa-acento)


def _chave(valor: bool, desligada: str = FRASE) -> exp.OpcaoDaJanela:
    return exp.OpcaoDaJanela("toque", "controle", "Controle", "ligado", valor, (), "Controle",
                             desligada=desligada)


def _faixa(html: str) -> str | None:
    achado = re.search(r'<div class="mj-aba-faixa".*?</div>', html, re.S)
    return achado.group(0) if achado else None


def test_chave_apagada_com_a_frase_nasce_com_a_faixa_e_o_ligar() -> None:
    """D-2911-A-ABA-DESLIGADA-MOSTRA-A-FAIXA-E-O-LIGAR."""
    faixa = exp._faixa_da_aba(1, _chave(False))
    assert 'role="status"' in faixa and f"<span>{FRASE}</span>" in faixa
    assert re.search(r">Ligar</button>", faixa)
    assert faixa.startswith('<div class="mj-aba-faixa" id="mod-faixa-da-aba-1"')


def test_chave_acesa_ou_sem_a_frase_nao_traz_a_faixa() -> None:
    assert exp._faixa_da_aba(1, _chave(True)) == ""
    assert exp._faixa_da_aba(1, _chave(False, desligada="")) == ""
    assert exp._faixa_da_aba(1, None) == ""


def test_o_ligar_da_faixa_faz_o_que_o_pontinho_faz() -> None:
    chave = _chave(False)
    faixa = exp._faixa_da_aba(0, chave)
    bolinha = exp._bolinha_da_aba(0, chave)
    for atributo in ("data-gesto", "data-v", "data-ligado"):
        pedido = re.search(rf'{atributo}="([^"]*)"', bolinha)
        assert pedido and f'{atributo}="{pedido.group(1)}"' in faixa, atributo
    assert 'data-ligado="1"' in faixa


def test_a_faixa_vem_antes_das_linhas_apagadas_na_mesma_aba() -> None:
    linhas = exp._linhas_da_aba(0, [], _chave(False))
    assert linhas.index("mj-aba-faixa") < linhas.index('class="mj-da-chave apagada"')
    assert "mj-aba-faixa" not in exp._linhas_da_aba(0, [], _chave(True))


def test_o_manifesto_aceita_a_frase_na_opcao_ligado_e_recusa_a_longa() -> None:
    base: dict[str, Any] = {"id": "controle", "rotulo": "Controle", "tipo": "ligado"}
    assert Opcao.model_validate({**base, "desligada": FRASE}).desligada == FRASE
    with pytest.raises(ValueError, match="desligada"):
        Opcao.model_validate({**base, "desligada": "x" * (FRASE_DA_ABA_DESLIGADA + 1)})


def test_o_manifesto_recusa_a_frase_fora_da_opcao_ligado() -> None:
    with pytest.raises(ValueError, match="aba desligada"):
        Opcao.model_validate({"id": "forca", "rotulo": "Força", "tipo": "numero",
                              "desligada": FRASE})


def test_a_janela_do_produto_nasce_com_a_faixa_e_o_ligar_acende_a_aba(lar, ctx, tmp_path) -> None:  # noqa: F811
    a07 = _a07()
    _instalar(a07, ctx, _fonte(tmp_path, permissoes=(ESTADO,), opcoes=OPCOES,
                               extra={"agora": ["aparelhos"]}))
    html = a07.configurar_modificacao(ctx, {"v": "toque"}, _Ponte(VIVO))["blocos"]["#mod-janela"]
    faixa = _faixa(html)
    assert faixa and FRASE in faixa and 'data-v="toque:controle"' in faixa
    assert 'class="mj-da-chave apagada"' in html

    a07.guardar_opcao_da_modificacao(
        ctx, {"v": "toque:controle", "ligado": "1", "evento": "click"}, _Ponte(VIVO))
    depois = a07.configurar_modificacao(ctx, {"v": "toque"}, _Ponte(VIVO))["blocos"]["#mod-janela"]
    assert _faixa(depois) is None, "ligada pela faixa, a aba ainda mostra a faixa"
    assert 'class="mj-da-chave"' in depois and "apagada" not in re.search(
        r'<div class="mj-da-chave[^"]*"', depois).group(0)


def test_a_janela_em_cartoes_tambem_traz_a_faixa(lar, ctx, tmp_path) -> None:  # noqa: F811
    a07 = _a07()
    _instalar(a07, ctx, _fonte(tmp_path, permissoes=(), opcoes=OPCOES))
    html = a07.configurar_modificacao(ctx, {"v": "toque"}, _Ponte(VIVO))["blocos"]["#mod-janela"]
    assert _faixa(html) and FRASE in html


def test_o_desenho_da_07_mostra_a_faixa_na_aba_controle() -> None:
    html = exp.miolo_do_desenho_da_extensao()
    assert _faixa(html) and FRASE in html
