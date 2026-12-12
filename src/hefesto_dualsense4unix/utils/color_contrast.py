from __future__ import annotations

from collections.abc import Sequence

RGB = tuple[int, int, int]


def _valida_rgb(rgb: Sequence[int]) -> RGB:
    if len(rgb) != 3:
        raise ValueError(f"cor RGB precisa de 3 canais, veio {len(rgb)}: {rgb!r}")
    r, g, b = (max(0, min(255, int(c))) for c in rgb)
    return (r, g, b)


def _linearizar(canal: float) -> float:
    if canal <= 0.03928:
        return canal / 12.92
    return float(((canal + 0.055) / 1.055) ** 2.4)


def luminancia_relativa(rgb: Sequence[int]) -> float:
    r, g, b = _valida_rgb(rgb)
    return (
        0.2126 * _linearizar(r / 255)
        + 0.7152 * _linearizar(g / 255)
        + 0.0722 * _linearizar(b / 255)
    )


def razao_contraste(cor_a: Sequence[int], cor_b: Sequence[int]) -> float:
    la = luminancia_relativa(cor_a)
    lb = luminancia_relativa(cor_b)
    claro, escuro = (la, lb) if la >= lb else (lb, la)
    return (claro + 0.05) / (escuro + 0.05)


def rgb_para_hex(rgb: Sequence[int]) -> str:
    r, g, b = _valida_rgb(rgb)
    return f"#{r:02x}{g:02x}{b:02x}"
