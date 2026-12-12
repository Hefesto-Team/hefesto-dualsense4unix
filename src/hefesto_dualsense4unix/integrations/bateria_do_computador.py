from __future__ import annotations

from pathlib import Path

FONTES = Path("/sys/class/power_supply")


def _campo(fonte: Path, nome: str) -> str:
    try:
        return (fonte / nome).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def tem_bateria(fontes: Path = FONTES) -> bool:
    try:
        todas = list(fontes.iterdir())
    except OSError:
        return False
    return any(
        _campo(fonte, "type") == "Battery" and _campo(fonte, "scope") != "Device"
        for fonte in todas
    )


__all__ = ["FONTES", "tem_bateria"]
