from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Numero:
    constante: str
    valor: float
    chave: str
    coluna: str

    def __post_init__(self) -> None:
        if isinstance(self.valor, bool) or not isinstance(self.valor, (int, float)):
            raise TypeError(f"Numero.valor tem de ser numérico, não {self.valor!r}.")
        if not self.constante.strip() or not self.chave.strip() or not self.coluna.strip():
            raise ValueError("Numero.constante/chave/coluna não podem ser vazios.")


def formata_pt_br(valor: float) -> str:
    return f"{valor:.1f}".replace(".", ",")
