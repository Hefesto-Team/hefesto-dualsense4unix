#!/usr/bin/env python3
from __future__ import annotations

import pathlib
import re

TOPO = pathlib.Path(__file__).resolve().with_name("topo.html")

VARIAVEIS_DA_MOLDURA = ("--recuo-do-corpo", "--piso-da-vista", "--teto-da-vista",
                        "--alt-janela")

TAMANHO_DA_JANELA = ("width", "height", "max-width", "max-height")

LETRAS_DA_CASA = ("Space Grotesk", "JetBrains Mono")


def _folha_do_topo(topo: str) -> str:
    estilo = topo.split("<style>", 1)[1].split("</style>", 1)[0]
    return re.sub(r"/\*.*?\*/", "", estilo, flags=re.S)


def _regra(css: str, seletor: str) -> dict[str, str]:
    achadas = re.findall(rf"(?<=[}}\s]){re.escape(seletor)}\s*\{{([^{{}}]*)\}}", css)
    if len(achadas) != 1:
        raise SystemExit(f"ERRO: o topo.html tem {len(achadas)} regra(s) "
                         f"`{seletor}{{…}}`, e as páginas avulsas leem o tamanho "
                         f"das abas de UMA só.")
    declaracoes: dict[str, str] = {}
    for linha in achadas[0].split(";"):
        prop, sep, valor = linha.partition(":")
        if sep and prop.strip():
            declaracoes[prop.strip()] = " ".join(valor.split())
    return declaracoes


def letra_da_casa(topo: str | None = None) -> str:
    css = _folha_do_topo(TOPO.read_text(encoding="utf-8") if topo is None else topo)
    faces = re.findall(r"@font-face\s*\{[^{}]*\}", css)
    familias = {familia for face in faces for familia in re.findall(r"font-family:\s*'([^']+)'", face)}
    if familias != set(LETRAS_DA_CASA):
        raise SystemExit(f"ERRO: o topo.html tem `@font-face` de {sorted(familias)}, e as páginas "
                         f"avulsas levam as faces das duas letras das abas, {' e '.join(LETRAS_DA_CASA)}.")
    return "".join(f"\n  {face}" for face in faces)


def moldura(topo: str | None = None, caixa: str = ".cx") -> str:
    css = _folha_do_topo(TOPO.read_text(encoding="utf-8") if topo is None else topo)
    variaveis: list[str] = []
    for nome in VARIAVEIS_DA_MOLDURA:
        achados = re.findall(rf"{re.escape(nome)}\s*:\s*([^;]+);", css)
        if len(achados) != 1:
            raise SystemExit(f"ERRO: o topo.html declara `{nome}` {len(achados)} "
                             f"vez(es) — as páginas avulsas leem o tamanho das "
                             f"abas de lá.")
        variaveis.append(f"{nome}:{' '.join(achados[0].split())}")
    janela = _regra(css, ".janela")
    corpo = _regra(css, "body")
    faltam = [p for p in TAMANHO_DA_JANELA if p not in janela]
    if faltam or "padding" not in corpo:
        raise SystemExit(f"ERRO: o topo.html não diz mais {faltam or ['padding']} "
                         f"— as páginas avulsas não sabem o tamanho das abas.")
    tamanho = ";".join(f"{p}:{janela[p]}" for p in TAMANHO_DA_JANELA)
    return (f"  :root{{{';'.join(variaveis)}}}\n"
            f"  body{{padding:{corpo['padding']}}}\n"
            f"  {caixa}{{{tamanho}}}\n")


def voltar(reserva: str) -> str:
    return (f'<a class="voltar" href="{reserva}"'
            ' onclick="if (history.length > 1) { history.back(); return false }"'
            ' data-dica="Volta para a aba anterior.">← Voltar</a>')
