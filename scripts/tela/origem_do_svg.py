"""O SVG do controle sem `transform-origin` em px: a origem vai para dentro da matriz.

O editor de SVG grava a rotação de um glifo como `transform="matrix(...)"` com
`style="transform-origin: Xpx Ypx"`. O WebKit escala esse px pelo zoom da página e, com a
interface abaixo de 100 %, o glifo sai do furo. A matriz com a origem assada desenha o mesmo em
qualquer zoom. A origem em `%` com `transform-box: fill-box` não depende do zoom e fica.
"""
from __future__ import annotations

import re

_NUMERO = r"-?\d+(?:\.\d+)?(?:e-?\d+)?"
_ORIGEM_EM_PX = re.compile(rf"\s*transform-origin:\s*({_NUMERO})px\s+({_NUMERO})px\s*;?")
_MATRIZ = re.compile(r'transform="matrix\(([^)]*)\)"')
_ETIQUETA = re.compile(r"<[a-zA-Z][^<>]*\btransform-origin:\s*-?[\d.]+px[^<>]*>")


def _numero(valor: float) -> str:
    texto = f"{valor:.6f}".rstrip("0").rstrip(".")
    return "0" if texto in ("-0", "") else texto


def _assar_a_etiqueta(etiqueta: str) -> str:
    origem = _ORIGEM_EM_PX.search(etiqueta)
    if origem is None:
        return etiqueta
    ox, oy = float(origem.group(1)), float(origem.group(2))
    sem_origem = etiqueta[:origem.start()] + etiqueta[origem.end():]
    sem_origem = sem_origem.replace(' style=""', "")
    matriz = _MATRIZ.search(sem_origem)
    if matriz is None:
        if "transform=" in sem_origem:
            raise ValueError(f"transform que não é matrix com origem em px: {etiqueta[:120]}")
        return sem_origem
    a, b, c, d, e, f = (float(x) for x in re.split(r"[\s,]+", matriz.group(1).strip()))
    e2 = e + ox - (a * ox + c * oy)
    f2 = f + oy - (b * ox + d * oy)
    nova = ", ".join(_numero(x) for x in (a, b, c, d, e2, f2))
    return sem_origem[:matriz.start()] + f'transform="matrix({nova})"' + sem_origem[matriz.end():]


def assar_a_origem(texto: str) -> str:
    """O mesmo SVG, com cada `transform-origin` em px assado na `matrix` da etiqueta."""
    return _ETIQUETA.sub(lambda m: _assar_a_etiqueta(m.group(0)), texto)


def origens_em_px(texto: str) -> list[str]:
    """As etiquetas que ainda têm `transform-origin` em px (a régua quer a lista vazia)."""
    return [m.group(0)[:160] for m in _ETIQUETA.finditer(texto)]
