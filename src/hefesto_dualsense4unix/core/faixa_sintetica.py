from __future__ import annotations

from hefesto_dualsense4unix.core.numeros_da_sony import PREFIXO_DO_UNIQ_DO_PAD

FAIXAS_SINTETICAS: tuple[str, ...] = ("aabbcc", f"{PREFIXO_DO_UNIQ_DO_PAD}00", "e8473a")


def _canonico(addr: str) -> str:
    return addr.replace(":", "").replace("-", "").lower()


def _faixa_local(faixa: str) -> bool:
    return bool(int(faixa[:2], 16) & 0x02)


def e_endereco_sintetico(addr: str | None) -> bool:
    if not addr or not isinstance(addr, str):
        return False
    chave = _canonico(addr)
    return any(
        chave.startswith(faixa) for faixa in FAIXAS_SINTETICAS if _faixa_local(faixa)
    )


__all__ = ["FAIXAS_SINTETICAS", "e_endereco_sintetico"]
