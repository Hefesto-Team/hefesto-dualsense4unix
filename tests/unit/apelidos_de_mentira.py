from __future__ import annotations

from typing import Any, ClassVar

from hefesto_dualsense4unix.mods.porta import Apelidos


class ApelidosQueLembram(Apelidos):
    vistos: ClassVar[dict[str, str]] = {}

    def __init__(self) -> None:
        super().__init__(b"chave-que-lembra")

    def de(self, mod_id: str, uniq: str) -> str:
        apelido = super().de(mod_id, uniq)
        ApelidosQueLembram.vistos[apelido] = uniq
        return apelido


def de_volta(valor: Any) -> Any:
    if isinstance(valor, str):
        return ApelidosQueLembram.vistos.get(valor, valor)
    if isinstance(valor, list):
        return [de_volta(v) for v in valor]
    if isinstance(valor, dict):
        return {de_volta(k): de_volta(v) for k, v in valor.items()}
    return valor
