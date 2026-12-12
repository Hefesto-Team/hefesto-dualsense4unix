from __future__ import annotations

from collections.abc import Iterable

from hefesto_dualsense4unix.core.numeros_da_sony import PAR_NINTENDO_PRO_TEXTO, VID_NINTENDO_TEXTO

OUIS_CLONE = frozenset({"e417d8"})

OUI_PRO_DESTE_ENSAIO = "e0f6b5"

OUIS_NINTENDO_VISTAS = frozenset({OUI_PRO_DESTE_ENSAIO})

VIDS_NINTENDO = frozenset({VID_NINTENDO_TEXTO})

VIDPID_PRO = frozenset({PAR_NINTENDO_PRO_TEXTO})

NOMES_PRO = ("pro controller",)

NOMES_LINHAGEM = ("pro controller", "nintendo")

_SEPARADORES = (":", "-", ".")


def normalizar_oui(uniq: str | None) -> str | None:
    if not uniq:
        return None
    bruto = uniq.strip().lower()
    for sep in _SEPARADORES:
        bruto = bruto.replace(sep, "")
    if len(bruto) < 6:
        return None
    faixa = bruto[:6]
    if any(c not in "0123456789abcdef" for c in faixa):
        return None
    return faixa


def e_clone_conhecido(uniq: str | None) -> bool:
    faixa = normalizar_oui(uniq)
    return faixa is not None and faixa in OUIS_CLONE


def parece_pro(*, nome: str = "", vid: str = "", pid: str = "") -> bool:
    v = (vid or "").strip().lower()
    p = (pid or "").strip().lower()
    if v and v not in VIDS_NINTENDO:
        return False
    if v and f"{v}:{p}" in VIDPID_PRO:
        return True
    return any(marca in (nome or "").strip().lower() for marca in NOMES_PRO)


def e_pro_genuino(
    *, uniq: str | None, nome: str = "", vid: str = "", pid: str = ""
) -> bool:
    if not parece_pro(nome=nome, vid=vid, pid=pid):
        return False
    if normalizar_oui(uniq) is None:
        return False
    return not e_clone_conhecido(uniq)


def _e_da_linhagem_nintendo(*, nome: str = "", uniq: str | None = None) -> bool:
    faixa = normalizar_oui(uniq)
    if faixa is not None and (faixa in OUIS_CLONE or faixa in OUIS_NINTENDO_VISTAS):
        return True
    minusculo = (nome or "").strip().lower()
    return any(marca in minusculo for marca in NOMES_LINHAGEM)


def com_dois_pontos(ouis: Iterable[str]) -> frozenset[str]:
    return frozenset(f"{o[0:2]}:{o[2:4]}:{o[4:6]}" for o in ouis)


OUIS_LINHAGEM_COM_DOIS_PONTOS = com_dois_pontos(OUIS_NINTENDO_VISTAS | OUIS_CLONE)


__all__ = [
    "NOMES_LINHAGEM",
    "NOMES_PRO",
    "OUIS_CLONE",
    "OUIS_LINHAGEM_COM_DOIS_PONTOS",
    "OUIS_NINTENDO_VISTAS",
    "OUI_PRO_DESTE_ENSAIO",
    "VIDPID_PRO",
    "VIDS_NINTENDO",
    "com_dois_pontos",
    "e_clone_conhecido",
    "e_pro_genuino",
    "normalizar_oui",
    "parece_pro",
]
