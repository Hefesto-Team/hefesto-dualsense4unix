"""A prova botão a botão do piloto das dez abas não clica no vazio e não deixa botão de fora.

O-PILOTO-ANTIGO-DOS-CONTROLES-SE-APOSENTA-01 (29/11/2026): o piloto antigo da 02 tinha um roteiro
digitado de cliques e quatro réguas sobre ele. O `hefesto_vivo` (`--prova-no-aparelho`) não tem
roteiro: a lista de gestos sai da página publicada e do registro (`pacotes.GESTOS`), e as réguas
passam a medir isso, nos mesmos botões do som que o defeito de 29/08 deixou mortos.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.interface.pacotes.camada import PAGINAS_DA_SECAO_DOS_CONTROLES

RAIZ = Path(__file__).resolve().parents[2]
INTERFACE = RAIZ / "src" / "hefesto_dualsense4unix" / "interface"
FONTE = INTERFACE / "hefesto_vivo.py"
PAGINAS = INTERFACE / "paginas"  # (noqa-acento)
PAGINA = PAGINAS_DA_SECAO_DOS_CONTROLES[0]
PUBLICADO = PAGINAS / PAGINA
ENSAIO = RAIZ / "mockup" / PAGINA


def _pacotes() -> Any:
    if str(INTERFACE) not in sys.path:
        sys.path.insert(0, str(INTERFACE))
    from hefesto_dualsense4unix.interface import pacotes

    pacotes._carregar_tudo()
    return pacotes


def _o_que_a_prova_clica(
        alvo: Path, *, incluir_perigosos: bool) -> tuple[list[str], list[str], set[str], set[str]]:
    """O que `Piloto._provar_no_aparelho` clicaria e pularia, e os dois lados que ele junta."""
    from hefesto_dualsense4unix.interface import regua_do_mockup

    pacotes = _pacotes()
    registrados = {n for (p, n) in pacotes.GESTOS if p in (PAGINA, "*")}
    da_pagina = regua_do_mockup._gestos_cravados(alvo.read_text(encoding="utf-8"))
    perigosos = set() if incluir_perigosos else pacotes.perigosos()
    clicados, pulados = regua_do_mockup._alvos_a_clicar(
        da_pagina, registrados, PAGINA, perigosos)
    return clicados, pulados, {g.nome for g in da_pagina}, registrados


GESTOS_DO_SOM = ("mic-retorno", "volume-padrao", "volume", "rota")

GESTOS_QUE_MEXEM_NO_SOM = ("volume-padrao", "volume", "rota")


@pytest.mark.parametrize("alvo", [PUBLICADO, ENSAIO], ids=["publicado", "mockup"])
def test_a_prova_clica_todo_botao_da_coluna_do_som(alvo: Path) -> None:
    """MORDIDA 1: os quatro gestos do som entram na fila com botão na página e dono no registro.

    É o defeito de 29/08 voltando: a prova deu verde sobre dois botões que nunca clicava. A fila
    junta a página e o registro, então o gesto de um lado só ainda entra na fila e cai no vazio (sem
    dono, ou sem botão): a régua cobra os dois lados de cada gesto, além da fila.
    """
    clicados, pulados, na_pagina, registrados = _o_que_a_prova_clica(alvo, incluir_perigosos=True)
    assert not pulados, f"sem perigosos a prova não devia pular nada: {pulados}"
    for gesto in GESTOS_DO_SOM:
        assert gesto in clicados, (
            f"a prova botão a botão deixou de clicar `{gesto}` em {alvo.name}: fila {clicados}"
        )
        assert gesto in na_pagina, f"`{gesto}` está na fila e {alvo.name} não tem o botão dele"
        assert gesto in registrados, f"`{gesto}` está na fila e nenhum `@gesto` o atende"


@pytest.mark.parametrize("alvo", [PUBLICADO, ENSAIO], ids=["publicado", "mockup"])
def test_a_prova_sozinha_nao_mexe_no_som_de_quem_usa(alvo: Path) -> None:
    """MORDIDA 2: sem `--incluir-perigosos`, a rota e os dois volumes ficam de fora, declarados.

    Os três mudam o som do aparelho de quem usa; o registro os declara pelo `grava=` e a prova os
    imprime como pulados. Tire o `grava=` do `@gesto(..., "rota", ...)` e a rota entra na fila.
    """
    pacotes = _pacotes()
    clicados, pulados, _na_pagina, _registrados = _o_que_a_prova_clica(
        alvo, incluir_perigosos=False)
    for gesto in GESTOS_QUE_MEXEM_NO_SOM:
        assert gesto in pulados and gesto not in clicados, (
            f"`{gesto}` entrou na fila da prova sem `--incluir-perigosos` em {alvo.name}: a prova "
            f"mexeria no som de quem usa. Fila {clicados}"
        )
        assert pacotes.GESTOS_QUE_MEXEM.get((PAGINA, gesto), "").strip(), (
            f"`{gesto}` ficou de fora sem a razão declarada no registro"
        )


def test_todo_botao_de_rota_tem_dono_na_fileira() -> None:
    """MORDIDA 3: a fileira da página não passa o que o dono do gesto recusa."""
    from hefesto_dualsense4unix.interface.pacotes import a02_controles as a02

    declarados = set(a02.BOTOES_DA_FILEIRA_DO_SOM)
    for alvo in (PUBLICADO, ENSAIO):
        if not alvo.is_file():
            continue
        na_pagina = set(re.findall(r'data-rota="([a-z]+)"', alvo.read_text(encoding="utf-8")))
        assert na_pagina, f"{alvo.name} não tem botão de rota nenhum — a fileira sumiu?"
        sem_dono = sorted(na_pagina - declarados)
        assert not sem_dono, (
            f"{alvo.name} tem botão de rota que o gesto `rota` recusa: {sem_dono}. A prova "
            "diria «nada foi aplicado» sobre um botão que a tela mostra, e quem ler o relato "
            "concluiria que o produto está quebrado."
        )


def test_o_clique_da_prova_confessa_quando_nao_acha_o_alvo() -> None:
    """MORDIDA 4: o clique sintético da prova no aparelho devolve `NAO ACHEI NA PAGINA`.

    Um clique em alvo que não existe não pode levantar calado dentro do WebKit: o `_um_botao`
    guarda a resposta em `_onde_clicou` e o `[PROVA]` a imprime ao lado do gesto.
    """
    from hefesto_dualsense4unix.interface import hefesto_vivo

    js = hefesto_vivo.CLIQUE_COM_ALVO
    assert "NAO ACHEI NA PAGINA" in js, "o clique da prova deixou de confessar o alvo ausente"
    assert "if(!el) return" in js, "o alvo ausente voltou a seguir para o `tocar` e a levantar"
    fonte = FONTE.read_text(encoding="utf-8")
    assert "self._onde_clicou[nome] = (" in fonte, (
        "a resposta do clique não é guardada: o relato não diz onde clicou"
    )
    assert 'cabeca += f" ({onde_})"' in fonte, (
        "o `[PROVA]` não imprime onde o clique caiu: um alvo ausente some do relato"
    )
