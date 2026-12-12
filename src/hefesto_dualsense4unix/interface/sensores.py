from __future__ import annotations

from typing import Final

RGB = tuple[float, float, float]


ESCALA_GYRO_GRAUS_S: Final[float] = 500.0


def texto_eixo(graus_por_s: float) -> str:
    return f"{graus_por_s:>+7.1f}"


ESCALA_ACCEL_G: Final[float] = 2.0


def texto_eixo_g(g: float) -> str:
    return f"{g:>+7.2f}"


from hefesto_dualsense4unix.core.speaker_scale import (  # noqa: E402
    fracao_do_volume,
    percentual_do_volume,
    volume_do_percentual,
)


def texto_volume(volume: int, muted: bool | None) -> str:
    if muted:
        return "Mudo"
    return f"{percentual_do_volume(volume)} %"


def texto_toques(quantidade: int) -> str:
    if quantidade <= 0:
        return "Sem toque"
    if quantidade == 1:
        return "1 toque"
    return f"{quantidade} toques"


def posicao_normalizada(
    x: int, y: int, largura: int, altura: int
) -> tuple[float, float]:
    fx = x / largura if largura > 0 else 0.0
    fy = y / altura if altura > 0 else 0.0
    return (max(0.0, min(1.0, fx)), max(0.0, min(1.0, fy)))


__all__ = [
    "ESCALA_ACCEL_G",
    "ESCALA_GYRO_GRAUS_S",
    "fracao_do_volume",
    "percentual_do_volume",
    "posicao_normalizada",
    "texto_eixo",
    "texto_eixo_g",
    "texto_toques",
    "texto_volume",
    "volume_do_percentual",
]
