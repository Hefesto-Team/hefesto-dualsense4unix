from __future__ import annotations

from pathlib import Path

PASTA_DO_KIT = Path(__file__).resolve().parent
ARQUIVO_DO_KIT = PASTA_DO_KIT / "hefesto_mod.py"
PASTA_DO_MOLDE = PASTA_DO_KIT / "molde"

__all__ = ["ARQUIVO_DO_KIT", "PASTA_DO_KIT", "PASTA_DO_MOLDE"]
