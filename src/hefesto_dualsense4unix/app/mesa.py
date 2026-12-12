from __future__ import annotations

from typing import Any


def controles_conectados(state: dict[str, Any]) -> list[dict[str, Any]]:
    controllers = state.get("controllers")
    if not isinstance(controllers, list):
        return []
    return [c for c in controllers if isinstance(c, dict) and c.get("connected")]


__all__ = [
    "controles_conectados",
]
