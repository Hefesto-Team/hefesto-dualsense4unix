"""A dica do rodapé nomeia o perfil ATIVO, e nunca o exemplo do desenho.

O DEFEITO, medido em 03/09/2026 pela régua do mockup e nomeado pelo juiz da
leva: as DEZ abas diziam *"Grava no perfil **Mortal Kombat**"* no ``title`` do
botão "Salvar Perfil", com ``meu_perfil`` ativo.

**O nome veio do pedido, e era um EXEMPLO.** O usuário escreveu *"'Aplicar vale
agora • Salvar Perfil grava no Mortal Kombat' isso deveria em formato de
tooltip"*, e o ``fim.html`` congelou o exemplo em vez do nome. O comentário do
próprio arquivo já dizia o que importava — *o NOME do perfil, "a informação que
faltava e lhe custou semanas"* — e era exatamente essa informação que a dica
estava errando.

**Por que isto é grave e não cosmético:** a dica aparece sobre o botão que
GRAVA NO DISCO, e nomeia com confiança um perfil que não é o ativo. Quem lê a
dica antes de clicar decide com base numa afirmação falsa.

AS DUAS METADES SÃO UMA CURA SÓ:

* o texto CONGELADO do ``fim.html`` passa a ser honesto sozinho — *"no perfil
  ativo"* —, para quem vê a página antes de o produto pintar;
* o produto o troca pelo nome de verdade, pelo alvo ``atributo``, que nasceu em
  03/09/2026 e é o que sabe escrever num ``title``.

A MORDIDA: tire ``rodape.salvar`` de :func:`pacotes.topo` e
:func:`test_a_dica_sai_com_o_nome_do_perfil_ativo` reprova; devolva o nome
literal ao ``fim.html`` e :func:`test_o_desenho_congelado_nao_nomeia_perfil`
reprova.
"""

from __future__ import annotations

import re
from typing import Any

import pytest


from hefesto_dualsense4unix.interface import onde, pacotes

PAGINAS = tuple(f"{n:02d}-" for n in range(1, 11))


class _Ctx:
    """O mínimo de ``Contexto`` que ``topo`` lê."""

    def __init__(self, ativo: str, mesa: list[dict[str, Any]] | None = None) -> None:
        self.state = {"active_profile": ativo}
        self.mesa = mesa or []


def test_a_dica_sai_com_o_nome_do_perfil_ativo() -> None:
    """Com um perfil ativo, as duas dicas o nomeiam."""
    campos = pacotes.topo(_Ctx("meu_perfil"))
    assert "meu_perfil" in campos["rodape.salvar"], campos["rodape.salvar"]
    assert "meu_perfil" in campos["rodape.exportar"], campos["rodape.exportar"]


def test_sem_perfil_ativo_nao_se_inventa_nome() -> None:
    """Sem perfil ativo, o Salvar grava no computador, e a dica diz isso, a palavra do desenho."""
    campos = pacotes.topo(_Ctx(""))
    assert campos["rodape.salvar"] == "Grava no computador.", campos["rodape.salvar"]
    assert "—" not in campos["rodape.salvar"]
    assert "o perfil ativo" in campos["rodape.exportar"]
    assert "—" not in campos["rodape.exportar"]


def test_a_dica_continua_dizendo_o_que_o_botao_faz() -> None:
    """A cura não pode ter encurtado a frase até tirar o que a frase ensina."""
    campos = pacotes.topo(_Ctx("meu_perfil"))
    assert campos["rodape.salvar"].startswith(
        "Grava no perfil meu_perfil. É onde a mudança vai cair"), campos["rodape.salvar"]
    assert ".json" in campos["rodape.exportar"]


def test_o_desenho_congelado_nao_nomeia_perfil() -> None:
    """O ``fim.html`` — o rodapé das dez — não pode trazer nome de perfil."""
    fim = (onde.AQUI / "fim.html").read_text(encoding="utf-8")
    marcacao = "\n".join(
        ln for ln in fim.splitlines() if "<button" in ln or "title=" in ln)
    assert "Mortal Kombat" not in marcacao, (
        "o rodapé congelado voltou a nomear um perfil de exemplo")
    assert "Grava no computador." in marcacao


@pytest.mark.parametrize("pagina", PAGINAS)  # (noqa-acento)
def test_nenhuma_pagina_do_ensaio_promete_o_perfil_errado(pagina: str) -> None:
    """A régua olha o DESENHO — o desenho de HOJE, que é o que tem dono aqui."""
    caminhos = sorted(onde.saida().glob(f"{pagina}*.html"))
    if not caminhos:
        pytest.skip(f"não há página no desenho para {pagina}")
    dicas = re.findall(r'title="([^"]*)"', caminhos[0].read_text(encoding="utf-8"))
    culpadas = [d for d in dicas if "perfil Mortal Kombat" in d]
    assert not culpadas, (
        f"{caminhos[0].name} promete gravar num perfil que não é o ativo: "
        f"{culpadas}. Rode o gerador daquela aba.")
