"""O kit de quem faz extensão: o arquivo que a extensão copia e o molde de uma extensão nova.

``hefesto_mod.py`` é entregue por este pacote e nunca importado pelo Hefesto: cada extensão leva a
sua cópia, byte a byte, e a ``VERSAO_DO_KIT`` diz de que Hefesto a cópia veio.
"""
from __future__ import annotations

from pathlib import Path

PASTA_DO_KIT = Path(__file__).resolve().parent
ARQUIVO_DO_KIT = PASTA_DO_KIT / "hefesto_mod.py"
PASTA_DO_MOLDE = PASTA_DO_KIT / "molde"

__all__ = ["ARQUIVO_DO_KIT", "PASTA_DO_KIT", "PASTA_DO_MOLDE"]
