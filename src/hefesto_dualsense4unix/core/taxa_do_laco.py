"""A taxa do laço de leitura, num lugar só: o padrão em Hz e o orçamento de um tique.

Dono único e puro. O serviço, a linha de comando e o cursor do mouse leem o padrão daqui; o
medidor do tique deriva o orçamento do ``poll_hz`` que o serviço de fato roda, nunca de um
número escrito.
"""

from __future__ import annotations

DEFAULT_POLL_HZ = 60


def orcamento_do_tique_s(poll_hz: int) -> float:
    """O orçamento de um tique: o período do poll, arredondado ao décimo de milésimo."""
    return round(1.0 / max(1, poll_hz), 4)
