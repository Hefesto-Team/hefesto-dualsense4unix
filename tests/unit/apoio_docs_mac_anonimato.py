from __future__ import annotations

import re


_OUIS_REAIS_OCTETOS = (
    ("d8", "44", "89"),
    ("a0", "fa", "9c"),
    ("e4", "17", "d8"),
    ("e0", "f6", "b5"),
    ("48", "b2", "5d"),
    ("14", "3a", "9a"),
    ("d4", "2f", "4b"),
    ("44", "46", "48"),
    ("ac", "a7", "f1"),
)

OUIS_REAIS = tuple("[:_-]".join(o) for o in _OUIS_REAIS_OCTETOS)

_OUIS_COLADOS = tuple("".join(o) for o in _OUIS_REAIS_OCTETOS)

_NAO_HEX_ANTES = r"(?<![0-9a-f])"
_NAO_HEX_DEPOIS = r"(?![0-9a-f])"
MAC_COMPLETO_RE = re.compile(
    r"(?i)" + _NAO_HEX_ANTES + r"(?:"
    r"(?P<oui_sep>" + "|".join(OUIS_REAIS) + r")"
    r"[:_-](?P<a>[0-9a-f]{2})[:_-](?P<b>[0-9a-f]{2})[:_-](?P<c>[0-9a-f]{2})"
    r"|"
    r"(?P<oui_col>" + "|".join(_OUIS_COLADOS) + r")"
    r"(?P<a2>[0-9a-f]{2})(?P<b2>[0-9a-f]{2})(?P<c2>[0-9a-f]{2})"
    r")" + _NAO_HEX_DEPOIS
)


def _partes(m: re.Match[str]) -> tuple[str, str, str]:
    if m.group("oui_sep") is not None:
        return m.group("oui_sep"), m.group("a"), m.group("b")
    return m.group("oui_col"), m.group("a2"), m.group("b2")


