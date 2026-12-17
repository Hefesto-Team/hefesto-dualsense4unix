from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Any

JANELA_S = 60.0
FAIXAS_MS = (8, 16, 50)


class DemoraDoAperto:
    def __init__(self, agora: Callable[[], float] = time.time) -> None:
        self._agora = agora
        self._trava = threading.Lock()
        self._esperando: dict[str, float] = {}
        self._janela: dict[str, dict[str, Any]] = {}
        self._desde = agora()

    def chegou(self, controle: str, instante: float) -> None:
        with self._trava:
            self._esperando.setdefault(controle, instante)

    def entregue(self, so: Callable[[str], bool] | None = None) -> list[dict[str, Any]]:
        agora = self._agora()
        with self._trava:
            for controle in [c for c in self._esperando if so is None or so(c)]:
                self._somar(controle, max(agora - self._esperando.pop(controle), 0.0) * 1000)
            if agora - self._desde < JANELA_S:
                return []
            janela, self._janela, self._desde = self._janela, {}, agora
        return [{"controle": controle, **linha} for controle, linha in sorted(janela.items())]

    def descartar(self) -> None:
        with self._trava:
            self._esperando.clear()

    def _somar(self, controle: str, ms: float) -> None:
        linha = self._janela.setdefault(
            controle, {"apertos": 0, "pior_ms": 0.0, **{f"acima_de_{f}_ms": 0 for f in FAIXAS_MS}}
        )
        linha["apertos"] += 1
        linha["pior_ms"] = max(linha["pior_ms"], round(ms, 1))
        for faixa in FAIXAS_MS:
            if ms >= faixa:
                linha[f"acima_de_{faixa}_ms"] += 1


def chave_do_leitor(leitor: Any) -> str:
    return getattr(leitor, "_target_uniq", None) or str(getattr(leitor, "_device_path", ""))


DEMORAS = DemoraDoAperto()
