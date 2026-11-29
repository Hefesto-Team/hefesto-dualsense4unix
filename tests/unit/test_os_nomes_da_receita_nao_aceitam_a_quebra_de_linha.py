"""Os nomes da receita não aceitam a quebra de linha.

OS-NOMES-DA-RECEITA-NAO-ACEITAM-A-QUEBRA-DE-LINHA-01 (29/11/2026).

Medido em 29/11/2026: ``NOME_DA_ENTRADA`` (``leitor_do_estado``) e ``NOME_DA_REGIAO``
(``tela_do_jogo``) fechavam em ``$`` e eram lidos por ``.match``; ``$`` casa antes de uma quebra de
linha no fim, então ``"vida\\n"`` passava. É o padrão que o manifesto já curou (376b89a53).

A régua pergunta às duas formas e às duas funções que as usam, com o nome limpo e com a quebra
no fim (``\\n``, ``\\r\\n`` e ``\\r``): a limpa passa, a suja recusa com a frase do nome.

MORDIDA: devolver o ``$`` à definição de qualquer uma das duas formas reprova a forma e a função
que a lê, nomeando o nome sujo que passou.
"""
from __future__ import annotations

import pytest

from hefesto_dualsense4unix.integrations import leitor_do_estado as leitor
from hefesto_dualsense4unix.integrations import tela_do_jogo as tela

SUJOS = ("vida\n", "vida\r\n", "vida\r", "vi\nda", "\nvida")


def _entrada(nome: str) -> dict[str, object]:
    return {"nome": nome, "modulo": "", "cadeia_de_ponteiros": [16, 8],  # (noqa-acento)
            "tipo": "u32", "hz": 10}


def _regiao(nome: str) -> dict[str, object]:
    return {"nome": nome, "x": 0.1, "y": 0.1, "largura": 0.1, "altura": 0.1,
            "cor": [10, 20, 30]}


@pytest.mark.parametrize("forma", [leitor.NOME_DA_ENTRADA, tela.NOME_DA_REGIAO],
                         ids=["entrada", "regiao"])
def test_a_forma_aceita_o_nome_limpo_e_recusa_a_quebra_de_linha(forma: object) -> None:
    for limpo in ("vida", "a", "mana_2", "a" + "b" * 31):
        assert forma.match(limpo), limpo  # type: ignore[attr-defined]
    for nome in (*SUJOS, "a" + "b" * 32, "Vida", "1vida", ""):
        assert not forma.match(nome), repr(nome)  # type: ignore[attr-defined]


@pytest.mark.parametrize("nome", SUJOS)
def test_a_receita_da_memoria_recusa_o_nome_com_quebra_de_linha(nome: str) -> None:
    assert leitor.entradas_da_receita([_entrada("vida")])[0].nome == "vida"
    with pytest.raises(leitor.LeituraRecusadaError, match="não serve para um valor"):
        leitor.entradas_da_receita([_entrada(nome)])


@pytest.mark.parametrize("nome", SUJOS)
def test_a_receita_da_tela_recusa_o_nome_com_quebra_de_linha(nome: str) -> None:
    assert tela.regioes_da_receita([_regiao("vida")])[0].nome == "vida"
    with pytest.raises(tela.TelaRecusadaError, match="não serve para uma região"):
        tela.regioes_da_receita([_regiao(nome)])
