#!/usr/bin/env python3

from __future__ import annotations

import json
import pathlib
import sys
from typing import Any

from hefesto_dualsense4unix.integrations.entrada_a_entrada import LUGARES_DA_PORTA
from hefesto_dualsense4unix.interface import caixa_da_janela, onde
from hefesto_dualsense4unix.interface.dados_do_mapa import (  # noqa: F401
    ALTURA_DO_EXEMPLO,
    CAMPOS_DO_ARRANJO,
    CENSO_DE_EXEMPLO,
    COR_POR_TIPO_DECLARADO,
    COR_SEM_CLASSE,
    CORES_POR_CLASSE,
    DICA_DO_ENLACE,
    FRASES_DA_ORIGEM_DA_VELOCIDADE,
    FRASES_SEM_LEITURA,
    MAPEAR_ENTRADAS,
    NADA_A_SUGERIR,
    QUANDO_DO_EXEMPLO,
    SEM_LEITURA,
    SEM_MAPA,
    TIPOS_DO_APARELHO_NA_PAGINA,
)
from hefesto_dualsense4unix.interface.folha_da_casa import ESCALA_DA_LETRA
from hefesto_dualsense4unix.interface.tokens_do_topo import raiz_do_topo
from hefesto_dualsense4unix.utils import i18n

MOLDE = onde.MOLDES / "mapa-das-portas.html"

DESTINO = onde.pagina("mapa-das-portas.html")

_BASE_CSS = pathlib.Path(__file__).with_name("base-comum.css")

_BASE_JS = pathlib.Path(__file__).with_name("base-comum.js")


def _exemplo_em_js(recuo: str = "  ") -> str:
    def compacto(valor: Any) -> str:
        return json.dumps(valor, ensure_ascii=False, separators=(", ", ": "))

    linhas = ["{"]
    for chave, valor in CENSO_DE_EXEMPLO.items():
        if isinstance(valor, list):
            linhas.append(f"{recuo}  {json.dumps(chave, ensure_ascii=False)}: [")
            for item in valor:
                linhas.append(f"{recuo}    {compacto(item)},")
            linhas[-1] = linhas[-1][:-1]
            linhas.append(f"{recuo}  ],")
        else:
            linhas.append(
                f"{recuo}  {json.dumps(chave, ensure_ascii=False)}: {compacto(valor)},")
    linhas[-1] = linhas[-1][:-1]
    linhas.append(f"{recuo}}}")
    return "\n".join(linhas)


def _com_os_dados(texto: str) -> str:
    cores = {**CORES_POR_CLASSE, **COR_POR_TIPO_DECLARADO}
    dados = {
        "__EXEMPLO__": _exemplo_em_js(),
        "__TIPOS_DO_APARELHO__": json.dumps(TIPOS_DO_APARELHO_NA_PAGINA, ensure_ascii=False),
        "__COR_DO_TIPO__": json.dumps(
            {t: cores.get(t, COR_SEM_CLASSE) for t, _ in TIPOS_DO_APARELHO_NA_PAGINA}),
        "__LUGARES_DA_ENTRADA__": json.dumps(list(LUGARES_DA_PORTA), ensure_ascii=False),
        "__ESCALA_DA_LETRA__": raiz_do_topo(ESCALA_DA_LETRA),
        "__LETRA_DA_CASA__": caixa_da_janela.letra_da_casa().replace("\n  ", ""),
        "__FRASES_SEM_LEITURA__": json.dumps(FRASES_SEM_LEITURA, ensure_ascii=False),
        "__NADA_A_SUGERIR__": json.dumps(NADA_A_SUGERIR, ensure_ascii=False),
        "__MAPEAR_ENTRADAS__": MAPEAR_ENTRADAS,
    }
    for chave, valor in dados.items():
        texto = texto.replace(chave, valor)
    base = {
        "__BASE_COMUM_CSS__": _BASE_CSS.read_text(encoding="utf-8"),
        "__BASE_COMUM_JS__": i18n.com_as_linguas(_BASE_JS.read_text(encoding="utf-8")),
    }
    for chave, valor in base.items():
        texto = texto.replace(chave, valor)
    return texto


def pagina() -> str:
    texto = _com_os_dados(MOLDE.read_text(encoding="utf-8"))
    sobrou = sorted({m for m in ("__EXEMPLO__", "__TIPOS_DO_APARELHO__", "__COR_DO_TIPO__",
                                 "__LUGARES_DA_ENTRADA__", "__LETRA_DA_CASA__", "__ESCALA_DA_LETRA__",
                                 "__FRASES_SEM_LEITURA__", "__NADA_A_SUGERIR__",
                                 "__MAPEAR_ENTRADAS__",
                                 "__BASE_COMUM_CSS__", "__BASE_COMUM_JS__") if m in texto})
    if sobrou:
        raise SystemExit(f"ERRO: o molde ficou com marcador sem dado: {', '.join(sobrou)}")
    return texto


def com_a_csp_da_pagina(doc: str) -> str:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    import monta
    com_a_politica: str = monta.com_a_csp(doc)
    return com_a_politica


def pagina_com_a_csp() -> str:
    return com_a_csp_da_pagina(pagina())


def main(argv: list[str] | None = None) -> int:
    _ = argv
    novo = pagina_com_a_csp()
    antes = DESTINO.read_text(encoding="utf-8") if DESTINO.exists() else ""
    DESTINO.write_text(novo, encoding="utf-8")
    print(f"mapa-das-portas: {len(novo.splitlines())} linhas · "
          f"{'mudou' if novo != antes else 'já estava igual'}")
    print(f"  escrito em {DESTINO}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
