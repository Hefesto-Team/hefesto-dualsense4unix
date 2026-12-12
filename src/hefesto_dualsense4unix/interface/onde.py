#!/usr/bin/env python3
from __future__ import annotations

import os
import pathlib

RAIZ = pathlib.Path(__file__).resolve().parents[3]

AQUI = pathlib.Path(__file__).resolve().parent

PUBLICADO = AQUI / "paginas"

ENSAIO = PUBLICADO

MOLDES = AQUI / "moldes"


_DESVIO = "HEFESTO_ENSAIO"


def saida() -> pathlib.Path:
    desviado = os.environ.get(_DESVIO)
    return pathlib.Path(desviado) if desviado else ENSAIO


def pagina(nome: str, publicado: bool = False) -> pathlib.Path:
    return (PUBLICADO if publicado else saida()) / nome


def paginas(publicado: bool = False) -> list[pathlib.Path]:
    pasta = PUBLICADO if publicado else ENSAIO
    return sorted(
        p
        for p in pasta.glob("*.html")
        if not p.name.startswith(".") and not p.name.endswith(".dc.html")
    )


def gravar(nome: str, doc: str) -> pathlib.Path:
    destino = pagina(nome)
    destino.write_text("\n".join(linha.rstrip() for linha in doc.split("\n")))
    return destino
