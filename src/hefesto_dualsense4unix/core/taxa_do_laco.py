"""A taxa do laço de leitura: o padrão em Hz e o orçamento de um tique, derivado da taxa."""

from __future__ import annotations

DEFAULT_POLL_HZ = 60


def orcamento_do_tique_s(poll_hz: int) -> float:
    return round(1.0 / max(1, poll_hz), 4)
