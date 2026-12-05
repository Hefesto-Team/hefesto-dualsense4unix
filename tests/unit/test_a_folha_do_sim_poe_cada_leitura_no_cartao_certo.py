"""A folha do «sim» põe cada leitura no cartão certo.

Sprint A-FOLHA-DO-SIM-POE-CADA-LEITURA-NO-CARTAO-CERTO-01.

A parte sem desenho: cada ``ler:`` do manifesto tem o cartão declarado em
``desenho_da_experimental.GRUPO_DA_LEITURA``, e o que a tabela não conhece levanta erro em vez de
cair em «Lê do controle». O ``ler:sistema.som`` fica em «Lê do controle», onde aparece hoje, até
o cartão do som do computador ter desenho escolhido.
"""
from __future__ import annotations

import pytest

from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from hefesto_dualsense4unix.mods import manifesto
from tests.unit.test_o_sim_da_extensao_se_le_inteiro import _cartoes


def _do_jogo(topico: str) -> bool:
    return topico.startswith("jogo.") or topico == "perfil.jogo"


def test_todo_topico_de_leitura_tem_o_cartao_declarado() -> None:
    """Mordida: tire um tópico da tabela e veja o nome dele no erro."""
    for topico in manifesto.TOPICOS_DE_LEITURA:
        assert topico in exp.GRUPO_DA_LEITURA, f"ler:{topico} sem cartão na folha do «sim»"
        esperado = "jogo" if _do_jogo(topico) else "controle"
        assert exp.grupo_do_sim(f"ler:{topico}") == esperado, topico
    assert set(exp.GRUPO_DA_LEITURA) == set(manifesto.TOPICOS_DE_LEITURA)
    assert set(exp.GRUPO_DA_LEITURA.values()) <= {g[0] for g in exp.GRUPOS_DO_SIM}


def test_todo_ler_que_o_manifesto_aceita_tem_o_cartao_declarado() -> None:
    """O manifesto que chega à folha passou pelo ``permissao_valida``, não pelos tópicos.

    Mordida: um ``ler:`` novo só no ``_O_QUE_DEIXA`` passa na régua dos tópicos e quebra a folha."""
    aceitos = [p for p in manifesto._O_QUE_DEIXA if p.startswith("ler:")]
    assert all(manifesto.permissao_valida(p) for p in aceitos)
    sem_cartao = [p for p in aceitos if p.removeprefix("ler:") not in exp.GRUPO_DA_LEITURA]
    assert not sem_cartao, f"{sem_cartao} sem cartão na folha do «sim»"


def test_o_ler_que_a_tabela_nao_conhece_levanta_erro() -> None:
    """Mordida: devolva o ramo ``startswith("ler:")``, e o inventado cai em «Lê do controle».

    D-3011-A-FOLHA-DO-SIM-TEM-LUGAR-PARA-O-SOM-DO-COMPUTADOR.
    """
    with pytest.raises(KeyError, match="ler:inventado"):
        exp.grupo_do_sim("ler:inventado")
    with pytest.raises(KeyError, match="ler:inventado"):
        exp.sim_miolo_html("Tema", "", [("ler:inventado", "Ler.")], "tema")


def test_o_som_do_computador_fica_em_le_do_controle() -> None:
    """D-3011-A-FOLHA-DO-SIM-TEM-LUGAR-PARA-O-SOM-DO-COMPUTADOR: até o desenho da 07."""
    frase = manifesto.o_que_a_permissao_deixa("ler:sistema.som")
    cartoes = _cartoes(exp.sim_miolo_html("Tema", "", [("ler:sistema.som", frase)], "tema"))
    assert cartoes == {"Lê do controle": [frase]}
