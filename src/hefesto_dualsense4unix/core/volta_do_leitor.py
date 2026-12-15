from __future__ import annotations

import enum
from typing import Any

from pydualsense.enums import ConnectionType
from pydualsense.pydualsense import DSState


class EstadoDoControle(DSState):  # type: ignore[misc]
    def __deepcopy__(self, memo: dict[int, Any]) -> EstadoDoControle:
        copia = object.__new__(type(self))
        campos = dict(self.__dict__)
        for nome, valor in campos.items():
            if hasattr(valor, "__dict__") and not isinstance(valor, enum.Enum):
                peca = object.__new__(type(valor))
                peca.__dict__.update(valor.__dict__)
                campos[nome] = peca
        copia.__dict__ = campos
        return copia


def chave_da_saida(handle: Any) -> tuple[Any, ...]:
    return (
        handle.conType, handle.leftMotor, handle.rightMotor,
        handle._rumble_active, handle._rumble_stop_pending,
        handle._haptica_de_audio, handle._vibracao_v2,
        getattr(handle, "_escala_da_vibracao", 1.0), getattr(handle, "_escala_do_gatilho", 1.0),
        getattr(handle, "_reducao_escrita", 0),
        getattr(handle, "_suppress_leds", False), handle._brilho_das_luzes,
        tuple(getattr(handle, "_volumes_audio", None) or ()),
        getattr(handle, "_preamp_audio", None),
        getattr(handle, "_mic_mute_desejado", None), getattr(handle, "_mic_led_desejado", None),
        getattr(handle, "_raw_trigger_right", None), getattr(handle, "_raw_trigger_left", None),
        handle.triggerR.mode, tuple(handle.triggerR.forces),
        handle.triggerL.mode, tuple(handle.triggerL.forces),
        handle.light.ledOption, handle.light.pulseOptions, handle.light.playerNumber,
        tuple(handle.light.TouchpadColor),
    )


def bordas_do_relato(cru: bytes, radio: bool) -> bytes:
    if len(cru) < 38:
        return cru
    base = 1 if radio else 0
    return bytes((cru[base + 5] > 0, cru[base + 6] > 0, *cru[base + 8:base + 11],
                  cru[33] & 0x80, cru[37] & 0x80))


def ler_o_lote(handle: Any, aceitos: list[tuple[Any, bytes]]) -> None:
    radio = getattr(handle, "conType", None) == ConnectionType.BT
    ultimo = len(aceitos) - 1
    for n, (relato, cru) in enumerate(aceitos):
        bordas = bordas_do_relato(cru, radio)
        if n == ultimo or bordas != getattr(handle, "_bordas_lidas", None):
            handle._bordas_lidas = bordas
            handle.readInput(relato)


__all__ = ["EstadoDoControle", "bordas_do_relato", "chave_da_saida", "ler_o_lote"]
