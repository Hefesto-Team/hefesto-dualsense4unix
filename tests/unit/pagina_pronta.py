from __future__ import annotations

import pathlib
from typing import Any

from hefesto_dualsense4unix.interface.olhar import (
    PRAZO_DE_CADA_SINAL_MS,
    PaginaNaoFicouProntaError,
    abrir_pronta,
)

PRAZO_MS = PRAZO_DE_CADA_SINAL_MS


def _endereco(alvo: pathlib.Path | str) -> str:
    if isinstance(alvo, pathlib.Path):
        return alvo.resolve().as_uri()
    return alvo if "://" in alvo else pathlib.Path(alvo).resolve().as_uri()


def abrir(pg: Any, alvo: pathlib.Path | str, *, seletor: str | None = None,
          prazo_ms: int = PRAZO_MS) -> None:
    try:
        endereco = _endereco(alvo)
        abrir_pronta(pg, endereco, lambda **ir: pg.goto(endereco, **ir),
                     seletor=seletor, prazo_ms=prazo_ms)
    except PaginaNaoFicouProntaError as exc:
        raise AssertionError(str(exc)) from None


