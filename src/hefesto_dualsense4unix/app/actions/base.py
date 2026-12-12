from __future__ import annotations

from typing import Any


def numero_do_controle(entry: dict[str, Any]) -> int:
    slot = entry.get("player_slot")
    if isinstance(slot, int) and not isinstance(slot, bool):
        return slot
    indice = entry.get("index")
    if isinstance(indice, int) and not isinstance(indice, bool):
        return indice + 1
    return 1


class WidgetAccessMixin:
    builder: Any

    _escolha_pendente: dict[str, str] | None = None

    _maquina_pendente: dict[str, Any] | None = None


    def _get(self, widget_id: str) -> Any:
        return self.builder.get_object(widget_id)


__all__ = ["WidgetAccessMixin", "numero_do_controle"]
