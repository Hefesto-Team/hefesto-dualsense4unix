from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any

TETO_DO_MARCO_S = 20.0

_AUSENTE = object()


class Marcos(dict):  # type: ignore[type-arg]

    def __init__(self, js: str, teto_s: float = TETO_DO_MARCO_S) -> None:
        super().__init__(lido={}, no_ar=set())
        self.js = js
        self.teto_s = teto_s
        self._desde: dict[str, float] = {}

    def passou(self, chave: str, teto_s: float | None = None) -> bool:
        teto = self.teto_s if teto_s is None else teto_s
        return time.monotonic() - self._desde.setdefault(chave, time.monotonic()) > teto

    def le_ate(self, piloto: Any, chave: str,
               pronto: Callable[[Any], bool] = lambda _v: True, js: str = "",
               teto_s: float | None = None) -> bool:
        teto = self.passou(chave, teto_s)
        if chave in self["no_ar"]:
            return False
        visto = self["lido"].get(chave, _AUSENTE)
        if visto is not _AUSENTE and (teto or (visto is not None and pronto(visto))):
            return True
        self["no_ar"].add(chave)

        def volta(valor: Any, erro: Any) -> None:
            self["no_ar"].discard(chave)
            self["lido"][chave] = None if erro else json.loads(valor)

        piloto.ponte.perguntar(js or self.js, volta)
        return False


def esquecer_o_gesto(piloto: Any, nome: str) -> None:
    for chave in [c for c in piloto.desfechos if c.endswith(f":{nome}")]:
        piloto.desfechos.pop(chave, None)


def o_gesto_voltou(piloto: Any, nome: str) -> bool:
    return any(c.endswith(f":{nome}") for c in piloto.desfechos)


