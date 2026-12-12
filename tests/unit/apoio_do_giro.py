from __future__ import annotations

TIQUE_S = 0.01


def tique_de(
    velocidade: tuple[float, float, float] | None, segundos: float = TIQUE_S
) -> tuple[tuple[float, float, float], float] | None:
    if velocidade is None:
        return None
    return (
        (velocidade[0] * segundos, velocidade[1] * segundos, velocidade[2] * segundos),
        segundos,
    )
