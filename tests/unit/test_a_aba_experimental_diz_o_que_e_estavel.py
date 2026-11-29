"""A seção da aba Experimental no guia das abas diz o que já é estável e o que ainda pode mudar.

Decisão que a prova cita: D-2911-A-EXPERIMENTAL-SO-SAI-COM-REGUA-NO-TEMPO-E-PROVA-NOS-QUATRO
(por delegação, 29/11/2026, a validar): sai da Experimental o que tem régua no tempo e prova nos
quatro controles, no cabo e no rádio. O nome e a tela da aba não mudam.

O texto nomeia as extensões que o instalador traz ligadas, e a lista de fábrica é dado
(`mods/de_fabrica_por_endereco.json`); cita a versão da porta e o link do contrato, que o código e
o disco confirmam.

MORDIDAS: tire a frase do estável ou a do que pode mudar da seção 9, ponha outra versão da porta no
texto, ou acrescente uma extensão à lista de fábrica sem nomeá-la no guia — cada uma reprova.
"""

from __future__ import annotations

import json
import pathlib
import re

from hefesto_dualsense4unix.mods import API_DAS_MODIFICACOES

RAIZ = pathlib.Path(__file__).resolve().parents[2]
GUIA = RAIZ / "docs" / "usage" / "AS-NOVE-ABAS-o-que-cada-uma-faz.md"
DE_FABRICA = RAIZ / "src" / "hefesto_dualsense4unix" / "mods" / "de_fabrica_por_endereco.json"
NOME_NO_GUIA = {"imersao": "Modo imersão", "gerenciador-de-tema": "Gerenciador de tema"}


def _secao_9() -> str:
    texto = GUIA.read_text(encoding="utf-8")
    inicio = texto.index("## 9. Experimental")
    resto = texto[inicio + 1:]
    proximo = re.search(r"^## ", resto, re.MULTILINE)
    return texto[inicio:inicio + 1 + (proximo.start() if proximo else len(resto))]


def _sem_quebra(texto: str) -> str:
    return re.sub(r"\s+", " ", texto)


def test_a_secao_diz_o_que_e_estavel_e_o_que_ainda_pode_mudar() -> None:
    """Prova da D-2911-A-EXPERIMENTAL-SO-SAI-COM-REGUA-NO-TEMPO-E-PROVA-NOS-QUATRO."""
    secao = _sem_quebra(_secao_9())
    assert "são de uso diário e estáveis" in secao
    assert "ainda pode mudar" in secao
    assert "sai da Experimental o que já foi medido ao longo do tempo e provado nos quatro" in secao


def test_a_secao_cita_a_versao_da_porta_e_o_contrato_que_existem() -> None:
    secao = _sem_quebra(_secao_9())
    assert f"versão {API_DAS_MODIFICACOES} do" in secao
    alvo = re.search(r"\[contrato\]\(([^)]+)\)", secao)
    assert alvo is not None, "o contrato da porta perdeu o link"
    assert (GUIA.parent / alvo.group(1)).resolve().is_file()


def test_a_secao_nomeia_toda_extensao_que_o_instalador_traz_ligada() -> None:
    dados = json.loads(DE_FABRICA.read_text(encoding="utf-8"))
    lista = next(valor for valor in dados.values() if isinstance(valor, list))
    ligadas = {item["id"] for item in lista if item.get("ligar")}
    assert ligadas == set(NOME_NO_GUIA), f"a lista de fábrica mudou: {sorted(ligadas)}"
    secao = _sem_quebra(_secao_9())
    for ident in ligadas:
        assert NOME_NO_GUIA[ident] in secao, f"a seção 9 não nomeia {NOME_NO_GUIA[ident]}"
