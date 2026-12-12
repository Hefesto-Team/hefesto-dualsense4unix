from __future__ import annotations

from typing import Any

RESPOSTAS: dict[str, Any] = {
    "coop.sync": {"status": "ok", "players": 1, "active": False},
    "identity.renumber": {"ok": True, "renumbered": {}},
    "launch_env.refresh": {"status": "ok"},
}


class PonteDoRodape:
    def __init__(self) -> None:
        self.chamadas: list[str] = []

    def profile_reaplicar(self, nome: str, *, prender: bool = False) -> dict[str, Any] | None:
        self.chamadas.append("profile.reaplicar")
        return {"active_profile": nome, "mode_aplicado": True, "secoes": {}}

    def chamar(self, metodo: str, timeout: float | None = None, **params: Any) -> bool:
        self.chamadas.append(metodo)
        return True

    def resultado(self, metodo: str, timeout: float | None = None, **params: Any) -> Any:
        self.chamadas.append(metodo)
        return RESPOSTAS.get(metodo, {"status": "ok"})
