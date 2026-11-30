"""AS-FORMAS-FECHADAS-DO-MANIFESTO-NAO-ACEITAM-A-QUEBRA-DE-LINHA-01: nenhuma forma fechada do
manifesto das extensões aceita o valor com ``\\n`` no fim.

Com ``^...$`` e ``.match``, o ``$`` casa antes de um ``\\n`` final: ``"#ff0000\\n"`` passava como
cor, ``"meu-mod\\n"`` como chave e ``"abcd\\n"`` como VID. A cura está na definição de cada forma
(``\\Z`` no lugar de ``$``), então vale para todo chamador (``manifesto``, o módulo das opções,
``instalador``, ``porta``, ``maquina``).

Três réguas:

1. cada forma compilada do módulo recusa o valor limpo com ``\\n`` no fim e aceita o limpo; o
   conjunto de formas é conferido contra a tabela, e forma nova sem exemplo reprova;
2. os caminhos de verdade (a opção do manifesto, o ``validar``, ``AparelhoDeclarado``,
   ``endereco_valido``) recusam o valor com ``\\n``;
3. o valor limpo continua passando por cada caminho.

MORDIDA: devolver o ``$`` a qualquer forma (ou o ``.match`` sem o ``\\Z``) reprova a régua 1 e o
caminho de verdade na régua 2.
"""

from __future__ import annotations

import re

import pytest

from hefesto_dualsense4unix.mods import manifesto as m
from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError
from hefesto_dualsense4unix.mods.opcoes import validar
from hefesto_dualsense4unix.utils import maquina

FORMAS: dict[str, tuple[re.Pattern[str], str]] = {
    "NOME_DA_FUNCAO": (m.NOME_DA_FUNCAO, "abre_porta"),
    "COR_HEXA": (m.COR_HEXA, "#ff0000"),
    "CHAVE_DE_JOGO": (m.CHAVE_DE_JOGO, "steam_app_12345"),
    "_NOME_DE_HOST": (m._NOME_DE_HOST, "meu-pc.local"),
    "_SPDX": (m._SPDX, "MIT OR Apache-2.0"),
    "_CLAUSULA_DA_FAIXA": (m._CLAUSULA_DA_FAIXA, ">=1"),
    "_HEX4": (m._HEX4, "054c"),
    "_CHAVE_DE_LANCADOR": (m._CHAVE_DE_LANCADOR, "meu-mod"),
    "_VERSAO_DO_HEFESTO": (m._VERSAO_DO_HEFESTO, "0.9.6"),
    "_NOME_DE_DADOS": (m._NOME_DE_DADOS, "dados.json"),
}


def test_toda_forma_compilada_do_manifesto_tem_exemplo_na_tabela() -> None:
    do_modulo = {nome for nome, valor in vars(m).items() if isinstance(valor, re.Pattern)}
    assert do_modulo == set(FORMAS), (
        "forma fechada nova no manifesto sem exemplo aqui: " f"{sorted(do_modulo ^ set(FORMAS))}"
    )
    assert FORMAS["_CHAVE_DE_LANCADOR"][0] is maquina._CHAVE_DE_LANCADOR


@pytest.mark.parametrize("nome", sorted(FORMAS))
def test_a_forma_fechada_aceita_o_valor_limpo(nome: str) -> None:
    forma, limpo = FORMAS[nome]
    assert forma.match(limpo) is not None
    assert forma.fullmatch(limpo) is not None


@pytest.mark.parametrize("nome", sorted(FORMAS))
@pytest.mark.parametrize("sobra", ["\n", "\n\n", "\r\n"])
def test_a_forma_fechada_recusa_o_valor_com_quebra_no_fim(nome: str, sobra: str) -> None:
    forma, limpo = FORMAS[nome]
    assert forma.match(limpo + sobra) is None, f"{nome} aceitou {limpo + sobra!r} no match"
    assert forma.fullmatch(limpo + sobra) is None, f"{nome} aceitou {limpo + sobra!r}"


def _opcao(**campos: object) -> m.Opcao:
    return m.Opcao.model_validate({"id": "minha-opcao", "rotulo": "Minha", **campos})


def test_a_cor_padrao_com_quebra_no_fim_e_recusada() -> None:
    _opcao(tipo="cor", padrao="#ff0000")
    with pytest.raises(ValueError):
        _opcao(tipo="cor", padrao="#ff0000\n")


def test_o_id_da_opcao_com_quebra_no_fim_e_recusado() -> None:
    _opcao(tipo="ligado")
    with pytest.raises(ValueError):
        m.Opcao.model_validate({"id": "minha-opcao\n", "rotulo": "Minha", "tipo": "ligado"})


def test_o_padrao_de_jogos_com_quebra_no_fim_e_recusado() -> None:
    _opcao(tipo="jogos", padrao=["steam_app_1"])
    with pytest.raises(ValueError):
        _opcao(tipo="jogos", padrao=["steam_app_1\n"])


def test_o_valor_de_cor_gravado_com_quebra_no_fim_e_recusado() -> None:
    opcao = _opcao(tipo="cor", padrao="#ffffff")
    assert validar(opcao, "#FF0000") == "#ff0000"
    with pytest.raises(Exception, match="#rrggbb"):
        validar(opcao, "#ff0000\n")


def test_o_vid_e_o_pid_com_quebra_no_fim_sao_recusados() -> None:
    base = {"classe": "hidraw", "vid": "054c", "pid": "0ce6", "nome": "Controle"}
    m.AparelhoDeclarado.model_validate(base)
    for campo in ("vid", "pid"):
        with pytest.raises(ValueError):
            m.AparelhoDeclarado.model_validate({**base, campo: "054c\n"})


def test_o_host_com_quebra_antes_da_porta_e_recusado() -> None:
    assert m.endereco_valido("meu-pc.local:80") == ("meu-pc.local", 80)
    assert m.endereco_valido("meu-pc.local\n:80") is None


@pytest.mark.parametrize("porta", ["\u00b2", "\u0668\u0660", "\uff18\uff10"])
def test_a_porta_do_endereco_so_aceita_algarismos_de_0_a_9(porta: str) -> None:
    assert m.endereco_valido(f"meu-pc.local:{porta}") is None
    assert m.endereco_valido(f"10.0.0.1:{porta}") is None


def test_a_porta_estranha_e_recusada_com_a_frase_do_endereco() -> None:
    opcao = _opcao(tipo="endereco")
    assert validar(opcao, "10.0.0.1:8080") == "10.0.0.1:8080"
    for porta in ("\u00b2", "\u0668\u0660"):
        with pytest.raises(InstalacaoRecusadaError, match="IP e a porta"):
            validar(opcao, f"10.0.0.1:{porta}")
    with pytest.raises(ValueError, match="host:porta"):
        _opcao(tipo="endereco", padrao="10.0.0.1:\u00b2")
