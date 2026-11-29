#!/usr/bin/env python3
"""O molde do `mapa-das-portas.html`: a página de hoje, com os dados do produto no lugar.

A página nasce do molde (`mockup/moldes/mapa-das-portas.html`), que é a própria página: o que
se muda na tela se muda ali, à mão, e o gerador só preenche o que o produto sabe e a página não
deve digitar:

- `__EXEMPLO__`: o censo de exemplo (`dados_do_mapa.CENSO_DE_EXEMPLO`), que o mockup mostra fora do
  produto;
- `__TIPOS_DO_APARELHO__`, `__COR_DO_TIPO__`, `__LUGARES_DA_ENTRADA__`: os tipos, as cores e os
  lugares que o dono escolhe no painel;
- `__BASE_COMUM_CSS__`, `__BASE_COMUM_JS__`: a base comum das dez abas.

O resto dos dados da página (as frases de «sem leitura», a palavra «Entrada», o limite do nome) mora
no molde e é conferido contra o código por `test_o_molde_do_mapa_leva_os_dados_do_produto.py`. O
produto lê `dados_do_mapa`, nunca este arquivo.

    mockup/moldes/mapa-das-portas.html
              │   `pagina_do_mapa.py`
    mockup/mapa-das-portas.html            ← o MOCKUP, o que se olha
              │   `check_o_desenho_aprovado.py --publicar mapa-das-portas.html`
    src/.../interface/paginas/mapa-das-portas.html   ← o que o produto renderiza

Uso::

    python3 -m hefesto_dualsense4unix.interface.pagina_do_mapa
"""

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
    NADA_A_SUGERIR,
    QUANDO_DO_EXEMPLO,
    SEM_LEITURA,
    SEM_MAPA,
    TIPOS_DO_APARELHO_NA_PAGINA,
)

MOLDE = onde.RAIZ / "mockup" / "moldes" / "mapa-das-portas.html"

DESTINO = onde.ENSAIO / "mapa-das-portas.html"

_BASE_CSS = pathlib.Path(__file__).with_name("base-comum.css")

_BASE_JS = pathlib.Path(__file__).with_name("base-comum.js")


def _exemplo_em_js(recuo: str = "  ") -> str:
    """O censo de exemplo como um literal JavaScript legível.

    Cada aparelho, cada face e cada controle ocupa UMA linha, que é a forma em que o censo sempre
    esteve escrito nesta página; `json.dumps(indent=2)` quebrava cada aparelho em nove linhas.
    """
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
    """O molde com o censo, os tipos, as cores, os lugares do dono, a letra e a base comum."""
    cores = {**CORES_POR_CLASSE, **COR_POR_TIPO_DECLARADO}
    dados = {
        "__EXEMPLO__": _exemplo_em_js(),
        "__TIPOS_DO_APARELHO__": json.dumps(TIPOS_DO_APARELHO_NA_PAGINA, ensure_ascii=False),
        "__COR_DO_TIPO__": json.dumps(
            {t: cores.get(t, COR_SEM_CLASSE) for t, _ in TIPOS_DO_APARELHO_NA_PAGINA}),
        "__LUGARES_DA_ENTRADA__": json.dumps(list(LUGARES_DA_PORTA), ensure_ascii=False),
        "__LETRA_DA_CASA__": caixa_da_janela.letra_da_casa().replace("\n  ", ""),
    }
    for chave, valor in dados.items():
        texto = texto.replace(chave, valor)
    base = {
        "__BASE_COMUM_CSS__": _BASE_CSS.read_text(encoding="utf-8"),
        "__BASE_COMUM_JS__": _BASE_JS.read_text(encoding="utf-8"),
    }
    for chave, valor in base.items():
        texto = texto.replace(chave, valor)
    return texto


def pagina() -> str:
    """A página: o molde com os dados no lugar. Todo marcador tem de ter achado o seu dado."""
    texto = _com_os_dados(MOLDE.read_text(encoding="utf-8"))
    sobrou = sorted({m for m in ("__EXEMPLO__", "__TIPOS_DO_APARELHO__", "__COR_DO_TIPO__",
                                 "__LUGARES_DA_ENTRADA__", "__LETRA_DA_CASA__",
                                 "__BASE_COMUM_CSS__", "__BASE_COMUM_JS__") if m in texto})
    if sobrou:
        raise SystemExit(f"ERRO: o molde ficou com marcador sem dado: {', '.join(sobrou)}")
    return texto


def com_a_csp_da_pagina(doc: str) -> str:
    """O ``doc`` com a CSP da página (``monta.com_a_csp``), a mesma das dez abas."""
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    import monta
    com_a_politica: str = monta.com_a_csp(doc)
    return com_a_politica


def pagina_com_a_csp() -> str:
    """A saída do gerador com a CSP, que é o que o ``mockup/`` leva e o produto publica; o texto
    sem a política fica para quem mede só o desenho."""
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
