#!/usr/bin/env python3
from __future__ import annotations

import functools
import pathlib
import re

RAIZ = pathlib.Path(__file__).resolve().parents[2]
SERVIDOR = RAIZ / "src/hefesto_dualsense4unix/daemon/ipc_server.py"
HANDLERS = RAIZ / "src/hefesto_dualsense4unix/daemon/ipc_handlers.py"

ROTA = re.compile(r'"([a-z_]+(?:\.[a-z_]+)+)"\s*:\s*self\._handle_([a-z_]+)')


@functools.lru_cache(maxsize=1)
def metodos() -> dict[str, str]:
    if not SERVIDOR.exists():
        raise SystemExit(
            f"ERRO: não achei {SERVIDOR}. Ele é a fonte do que o daemon atende — "
            f"sem ele, todo botão que se ligar vira promessa não conferida.")
    return {m: f"_handle_{h}" for m, h in ROTA.findall(SERVIDOR.read_text(encoding="utf-8"))}


@functools.lru_cache(maxsize=128)
def parametros(metodo: str) -> tuple[str, ...]:
    nome = metodos().get(metodo)
    if not nome or not HANDLERS.exists():
        return ()
    texto = HANDLERS.read_text(encoding="utf-8")
    inicio = texto.find(f"def {nome}(")
    if inicio < 0:
        return ()
    fim = texto.find("\n    async def ", inicio + 10)
    if fim < 0:
        fim = texto.find("\n    def ", inicio + 10)
    corpo = texto[inicio:fim if fim > 0 else inicio + 8000]
    return tuple(dict.fromkeys(re.findall(r'params(?:\.get\(|\[)"([a-z_]+)"', corpo)))


def existe(metodo: str) -> bool:
    return metodo in metodos()


def confere(usados: set[str]) -> list[str]:
    return sorted(m for m in usados if m not in metodos())
