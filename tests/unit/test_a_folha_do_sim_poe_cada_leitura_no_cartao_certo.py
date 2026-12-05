"""A folha do «sim» põe cada leitura no cartão certo.

Sprint A-FOLHA-DO-SIM-POE-CADA-LEITURA-NO-CARTAO-CERTO-01, decisão
D-0512-A-FOLHA-DO-SIM-GANHA-O-CARTAO-LE-DO-COMPUTADOR: cada ``ler:`` do manifesto tem o cartão
declarado em ``GRUPO_DA_LEITURA``, o que a tabela não conhece levanta erro, e todo ``ler:sistema.*``
vai para «Lê do computador», que só se desenha quando a extensão o pede.
"""
from __future__ import annotations

import re

import pytest

from hefesto_dualsense4unix.interface import desenho_da_experimental as exp
from hefesto_dualsense4unix.mods import manifesto
from tests.unit.test_o_sim_da_extensao_se_le_inteiro import _cartoes


def _cartao_esperado(topico: str) -> str:
    if topico.startswith("sistema."):
        return "computador"
    return "jogo" if topico.startswith("jogo.") or topico == "perfil.jogo" else "controle"


def test_todo_topico_de_leitura_tem_o_cartao_declarado() -> None:
    """Mordida: tire um tópico da tabela e veja o nome dele no erro."""
    for topico in manifesto.TOPICOS_DE_LEITURA:
        assert topico in exp.GRUPO_DA_LEITURA, f"ler:{topico} sem cartão na folha do «sim»"
        assert exp.grupo_do_sim(f"ler:{topico}") == _cartao_esperado(topico), topico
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

    D-0512-A-FOLHA-DO-SIM-GANHA-O-CARTAO-LE-DO-COMPUTADOR, e a metade que segue de
    D-3011-A-FOLHA-DO-SIM-TEM-LUGAR-PARA-O-SOM-DO-COMPUTADOR.
    """
    with pytest.raises(KeyError, match="ler:inventado"):
        exp.grupo_do_sim("ler:inventado")
    with pytest.raises(KeyError, match="ler:inventado"):
        exp.sim_miolo_html("Tema", "", [("ler:inventado", "Ler.")], "tema")


def test_o_som_do_computador_vai_para_le_do_computador() -> None:
    """D-0512-A-FOLHA-DO-SIM-GANHA-O-CARTAO-LE-DO-COMPUTADOR: o cartão logo depois de «Lê do jogo».

    Mordida: devolva o ``sistema.som`` a «controle» e a frase volta ao cartão que mente."""
    frase = manifesto.o_que_a_permissao_deixa("ler:sistema.som")
    cartoes = _cartoes(exp.sim_miolo_html("Tema", "", [("ler:sistema.som", frase)], "tema"))
    assert cartoes == {"Lê do computador": [frase]}
    ordem = [g[0] for g in exp.GRUPOS_DO_SIM]
    assert ordem.index("computador") == ordem.index("jogo") + 1


def test_sem_leitura_do_computador_o_cartao_nao_se_desenha() -> None:
    """O cartão vazio não custa nada a quem não pede o som do computador."""
    pedidos = [("ler:estado", "Ler."), ("ler:jogo.som", "Ouvir.")]
    miolo = exp.sim_miolo_html("Tema", "", pedidos, "t")
    assert "Lê do computador" not in miolo


def _colunas(miolo: str) -> list[list[str]]:
    return [re.findall(r'sim-tit">.*?</svg>([^<]+)</span>', c)
            for c in miolo.split('<div class="sim-col">')[1:]]


def test_o_cartao_a_mais_vai_para_a_coluna_mais_curta() -> None:
    """Os três primeiros um por coluna; o resto na coluna mais curta, sem empilhar na primeira.

    Mordida: devolva o «resto na primeira coluna» e a folha do desenho, com cinco cartões, põe o
    «Muda no controle» debaixo do «Lê do controle»."""
    pedidos = [(x, x) for x in exp.PEDIDOS_DO_SIM_DO_DESENHO]
    colunas = _colunas(exp.sim_miolo_html("Modo imersão", "", pedidos, "imersao"))
    assert colunas == [["Lê do controle", "Rede"], ["Lê do jogo"],
                       ["Lê do computador", "Muda no controle"]]
    sem_o_som = [p for p in pedidos if p[0] != "ler:sistema.som"]
    assert _colunas(exp.sim_miolo_html("Modo imersão", "", sem_o_som, "imersao")) == [
        ["Lê do controle", "Rede"], ["Lê do jogo"], ["Muda no controle"]]
