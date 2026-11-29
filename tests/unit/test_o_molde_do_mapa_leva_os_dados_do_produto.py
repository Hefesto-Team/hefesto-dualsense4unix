"""O mapa das entradas nasce da página de hoje, sem a cadeia de remendos.

O molde (`mockup/moldes/mapa-das-portas.html`) é a página; o gerador só põe os dados. Esta régua
prova as quatro partes da cura: o gerador não lê mais a origem congelada nem aplica edições; os
dados que a página digita são os do produto; o código morto listado não volta; e o produto não
importa o gerador.
"""

from __future__ import annotations

import json
import pathlib
import re

import pytest

from hefesto_dualsense4unix.integrations.arranjo_da_mesa import FRASE_DA_ALTURA, FRASE_SEM_ALTURA
from hefesto_dualsense4unix.interface import arranjo_desta_maquina, dados_do_mapa, pagina_do_mapa
from hefesto_dualsense4unix.utils.rotulo_da_entrada import (
    FACE_DO_HUB_DECLARADO,
    MAXIMO_DO_NOME_DA_ENTRADA,
    PALAVRA_DA_ENTRADA,
    PALAVRA_NA_FRASE,
)

RAIZ = pathlib.Path(__file__).resolve().parents[2]

MORTOS = (
    "linhaDaTroca", "linhaDoNome", "linhaDoExtensor", "linhaDoLugar", "origemDaVelocidade",
    "function rot(", "perfilAtual", "function fatias(", "function faixa(", "var PERFIS",
    "var MIGRACAO", "data-perfil", "data-quantos", "data-mic-de", "data-tipodito", ".faixa-dele",
)


def _dos_mortos(texto: str) -> list[str]:
    return [nome for nome in MORTOS if nome in texto]


def _a_pagina() -> str:
    return pagina_do_mapa.pagina()


def test_o_gerador_nao_le_origem_nem_aplica_edicao() -> None:
    assert not (RAIZ / "mockup" / "congelados").exists()
    assert not hasattr(pagina_do_mapa, "ORIGEM")
    assert not hasattr(pagina_do_mapa, "EDICOES")
    assert pagina_do_mapa.MOLDE.is_file()
    fonte = pathlib.Path(pagina_do_mapa.__file__).read_text(encoding="utf-8")
    assert "congelados" not in fonte and "Edicao" not in fonte


def test_o_molde_e_a_pagina_com_os_marcadores_no_lugar_dos_dados() -> None:
    molde = pagina_do_mapa.MOLDE.read_text(encoding="utf-8")
    pagina = _a_pagina()
    for marcador in ("__EXEMPLO__", "__TIPOS_DO_APARELHO__", "__COR_DO_TIPO__",
                     "__LUGARES_DA_ENTRADA__", "__LETRA_DA_CASA__", "__BASE_COMUM_CSS__",
                     "__BASE_COMUM_JS__"):
        assert molde.count(marcador) == 1, marcador
        assert marcador not in pagina, marcador
    assert pagina != molde


def test_o_censo_de_exemplo_da_pagina_e_o_do_produto() -> None:
    pagina = _a_pagina()
    bloco = "  var EXEMPLO = " + pagina_do_mapa._exemplo_em_js() + ";\n"
    assert pagina.count(bloco) == 1
    inicio = pagina.index("  var EXEMPLO = ") + len("  var EXEMPLO = ")
    fim = pagina.index("\n  };\n", inicio) + 4
    assert json.loads(pagina[inicio:fim]) == dados_do_mapa.CENSO_DE_EXEMPLO


def _declaracoes() -> list[tuple[str, str]]:
    ordem = json.dumps(dados_do_mapa.FRASES_DA_ORIGEM_DA_VELOCIDADE, ensure_ascii=False)
    return [
        ("CAMPOS_DO_ARRANJO", json.dumps(list(dados_do_mapa.CAMPOS_DO_ARRANJO),
                                         ensure_ascii=False)),
        ("FRASE_DA_ALTURA", json.dumps(dict(FRASE_DA_ALTURA), ensure_ascii=False)),
        ("FRASE_SEM_ALTURA", json.dumps(FRASE_SEM_ALTURA, ensure_ascii=False)),
        ("PALAVRA_DA_ENTRADA", json.dumps(PALAVRA_DA_ENTRADA, ensure_ascii=False)),
        ("PALAVRA_NA_FRASE", json.dumps(PALAVRA_NA_FRASE, ensure_ascii=False)),
        ("MAXIMO_DO_NOME", str(MAXIMO_DO_NOME_DA_ENTRADA)),
        ("FACE_DO_HUB", json.dumps(FACE_DO_HUB_DECLARADO, ensure_ascii=False)),
        ("FRASES_DA_ORIGEM", ordem),
        ("DICA_DO_ENLACE", json.dumps(dados_do_mapa.DICA_DO_ENLACE, ensure_ascii=False)),
        ("FRASES_SEM_LEITURA", json.dumps(dados_do_mapa.FRASES_SEM_LEITURA,
                                          ensure_ascii=False)),
        ("NADA_A_SUGERIR", json.dumps(dados_do_mapa.NADA_A_SUGERIR, ensure_ascii=False)),
    ]


@pytest.mark.parametrize("nome,valor", _declaracoes(), ids=[n for n, _ in _declaracoes()])
def test_o_dado_que_a_pagina_digita_e_o_do_produto(nome: str, valor: str) -> None:
    assert f"  var {nome} = {valor};" in _a_pagina(), (
        f"a página digita `{nome}` diferente do dado do produto: mude o molde, ou o dado")


def test_o_codigo_morto_listado_nao_esta_na_pagina_nem_no_molde() -> None:
    assert _dos_mortos(_a_pagina()) == []
    assert _dos_mortos(pagina_do_mapa.MOLDE.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize("morto", MORTOS)
def test_a_regua_dos_mortos_sabe_recusar(morto: str) -> None:
    assert _dos_mortos(_a_pagina() + "\n" + morto) == [morto]


def test_o_produtor_nao_manda_o_que_a_pagina_nao_le() -> None:
    fonte = pathlib.Path(arranjo_desta_maquina.__file__).read_text(encoding="utf-8")
    for morto in ('"etiquetas"', '"faixa"', "_etiquetas_do_aparelho", "faixas"):
        assert morto not in fonte, morto
    vivo = pathlib.Path(RAIZ / "src/hefesto_dualsense4unix/interface/hefesto_vivo.py")
    assert "_as_faixas_do_mapa" not in vivo.read_text(encoding="utf-8")
    a12 = RAIZ / "src/hefesto_dualsense4unix/interface/pacotes/a12_mapa_das_portas.py"
    texto = a12.read_text(encoding="utf-8")
    assert "EXTENSOR_DE_ANTES" not in texto and "_as_faixas" not in texto


def test_o_produto_le_os_dados_sem_importar_o_gerador() -> None:
    fonte = pathlib.Path(arranjo_desta_maquina.__file__).read_text(encoding="utf-8")
    assert "pagina_do_mapa" not in fonte
    assert "dados_do_mapa" in fonte
    modulo = pathlib.Path(dados_do_mapa.__file__).read_text(encoding="utf-8")
    assert "pagina_do_mapa" not in re.sub(r'"""[\s\S]*?"""', "", modulo, count=1)
