"""O roteiro do piloto espera o MARCO do gesto, nunca um tique fixo de relógio (01/12/2026).

A leitura da tela se repete até o marco aparecer (o campo aberto, a lista com o nome novo) e o
gesto se espera pelo desfecho que o piloto anota quando ele volta. Passado o teto, fica a última
leitura, a que a régua reprova. Sem prefixo `test_`: quem o importa roda em processo próprio.
"""
from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any

TETO_DO_MARCO_S = 20.0

_AUSENTE = object()


class Marcos(dict):  # type: ignore[type-arg]
    """O dicionário dos marcos do roteiro (`lido` guarda a última leitura de cada chave)."""

    def __init__(self, js: str, teto_s: float = TETO_DO_MARCO_S) -> None:
        super().__init__(lido={}, no_ar=set())
        self.js = js
        self.teto_s = teto_s
        self._desde: dict[str, float] = {}

    def passou(self, chave: str, teto_s: float | None = None) -> bool:
        """O teto da espera de `chave`, contado da primeira vez que o roteiro a pediu."""
        teto = self.teto_s if teto_s is None else teto_s
        return time.monotonic() - self._desde.setdefault(chave, time.monotonic()) > teto

    def le_ate(self, piloto: Any, chave: str,
               pronto: Callable[[Any], bool] = lambda _v: True, js: str = "",
               teto_s: float | None = None) -> bool:
        """Verdade quando a leitura `chave` mostra o marco `pronto`, ou quando o teto passou."""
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
    """Antes do clique: o desfecho anterior do gesto `nome` sai, para que só o novo conte."""
    for chave in [c for c in piloto.desfechos if c.endswith(f":{nome}")]:
        piloto.desfechos.pop(chave, None)


def o_gesto_voltou(piloto: Any, nome: str) -> bool:
    """O piloto anotou o desfecho do gesto `nome` (aplicou, recusou ou ficou sem dono)."""
    return any(c.endswith(f":{nome}") for c in piloto.desfechos)


def pintou_depois(fora: Any, desde: float) -> bool:
    """Uma pintura pedida depois de `desde` já voltou do WebKit (o `fora` do `_correr`)."""
    return any(ida > desde and volta is not None for ida, volta in fora.voos)
