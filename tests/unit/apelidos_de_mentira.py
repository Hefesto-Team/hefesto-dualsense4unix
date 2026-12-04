"""Os apelidos do serviço para o teste que mede a entrega da porta, e não o apelido
(O-ENDERECO-DO-CONTROLE-NAO-SAI-PELA-PORTA-EM-RESPOSTA-EVENTO-NEM-ERRO-01, 04/12/2026).

A porta sem ``apelidos`` falha fechada e troca todo endereço pela marca fixa; o teste monta a
porta como o serviço, com :class:`ApelidosQueLembram`, e lê o ``uniq`` de volta com
:func:`de_volta`.
"""
from __future__ import annotations

from typing import Any, ClassVar

from hefesto_dualsense4unix.mods.porta import Apelidos


class ApelidosQueLembram(Apelidos):
    """Os apelidos de verdade, que guardam o ``uniq`` de cada apelido que deram."""

    vistos: ClassVar[dict[str, str]] = {}

    def __init__(self) -> None:
        super().__init__(b"chave-que-lembra")

    def de(self, mod_id: str, uniq: str) -> str:
        apelido = super().de(mod_id, uniq)
        ApelidosQueLembram.vistos[apelido] = uniq
        return apelido


def de_volta(valor: Any) -> Any:
    """``valor`` com cada apelido de :class:`ApelidosQueLembram`, em valor e em chave, trocado
    pelo ``uniq``."""
    if isinstance(valor, str):
        return ApelidosQueLembram.vistos.get(valor, valor)
    if isinstance(valor, list):
        return [de_volta(v) for v in valor]
    if isinstance(valor, dict):
        return {de_volta(k): de_volta(v) for k, v in valor.items()}
    return valor
