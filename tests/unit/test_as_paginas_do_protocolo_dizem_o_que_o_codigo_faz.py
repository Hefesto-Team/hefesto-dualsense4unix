"""As páginas do protocolo dizem o que o código faz
(AS-PAGINAS-DO-PROTOCOLO-DIZEM-O-QUE-O-CODIGO-FAZ-01).

Três fatos que a cura mudou e o texto vizinho guardou: o desligar por software tem linha no mapa com
o que o código faz; a sonda padrão do escritor cru varre todo processo que segura o nó; o byte 36
tem a atribuição dos nibbles escolhida e a página diz qual.

MORDIDAS: volte «NÃO LOCALIZADO» na linha do desligar, volte o «Só reconhece a Steam» no escritor
cru, ou volte «não foi escrita no mapa» na página de energia — cada uma reprova.
"""

from __future__ import annotations

import csv
import pathlib

from hefesto_dualsense4unix.core import escritor_cru
from hefesto_dualsense4unix.core.ds_output_report import byte_de_reducao

RAIZ = pathlib.Path(__file__).resolve().parents[2]
MAPA = RAIZ / "docs" / "data" / "mapa-controles.csv"
PAGINA = RAIZ / "docs" / "protocol" / "dualsense-energia-e-vibracao.md"


def _linha(chave: str, controle: str) -> dict[str, str]:
    with MAPA.open(encoding="utf-8", newline="") as arq:
        for linha in csv.DictReader(arq):
            if linha["chave"] == chave and linha["controle"] == controle:
                return linha
    raise AssertionError(f"{chave}@{controle} sumiu do mapa")


def test_a_linha_do_desligar_diz_o_que_o_codigo_faz() -> None:
    linha = _linha("energia.desligar", "dualsense")
    assert linha["existe"] == "tem", "o mapa ainda diz que o desligar não existe"
    assert linha["cabo_aciona"] == "não" and linha["cabo_por_que_nao_aciona"] == "decisao-tomada"
    assert linha["radio_aciona"] == "não" and linha["radio_por_que_nao_aciona"] == "nao-medido"
    assert "desligar_o_controle" in linha["radio_codigo_ref"]
    assert "desligar_o_controle" in linha["cabo_codigo_ref"]
    assert "a provar no aparelho" in linha["radio_ressalva"].lower()
    for celula in ("cabo_comando", "radio_comando", "cabo_evidencia", "radio_evidencia"):
        assert "NÃO LOCALIZADO" not in linha[celula], celula
        assert "único byte de energia" not in linha[celula], celula


def test_a_linha_do_desligar_aponta_testes_que_existem() -> None:
    linha = _linha("energia.desligar", "dualsense")
    alvos = [a.strip() for a in linha["teste_que_morde"].split(";") if a.strip()]
    assert alvos, "a linha ficou sem o teste que morde"
    for alvo in alvos:
        arquivo, _, nome = alvo.partition("::")
        fonte = (RAIZ / arquivo).read_text(encoding="utf-8")
        assert f"def {nome}(" in fonte, alvo


def test_o_escritor_cru_diz_o_que_a_sonda_padrao_varre() -> None:
    doc = escritor_cru.__doc__ or ""
    assert "Só reconhece a Steam" not in doc
    assert "varrer ``/proc/*/fd`` inteiro seria caro" not in doc
    assert "escritores_crus_alheios" in doc
    sentinela = escritor_cru.SentinelaDeEscritorCru()
    assert sentinela._sonda is escritor_cru.escritores_crus_alheios


def test_a_pagina_de_energia_diz_quem_ocupa_cada_nibble() -> None:
    texto = PAGINA.read_text(encoding="utf-8")
    assert "não foi escrita no mapa" not in texto
    assert "D-2010-A-VIBRACAO-NO-NIBBLE-BAIXO-E-O-GATILHO-NO-ALTO" in texto
    assert "test_a_intensidade_sai_do_firmware.py" in texto
    assert byte_de_reducao(0.5, 1.0) == 0x04, "a vibração saiu do nibble baixo"
    assert byte_de_reducao(1.0, 0.5) == 0x40, "o gatilho saiu do nibble alto"
