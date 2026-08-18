"""Factories dos 19 presets de trigger conforme protocolo UDP dos mods um terceiro.

Cada factory produz um `TriggerEffect` (definido em `hefesto_dualsense4unix.core.controller`)
com `mode` low-level (valores do enum `pydualsense.TriggerModes`) e 7 bytes
de `forces` no formato HID. Ver `docs/protocol/trigger-modes.md` para a
tabela canônica e a distinção entre HID e presets.

Todas as factories validam `ranges` e convertem amplitudes nomeadas (0-8)
em bytes HID (0-255) multiplicando por `AMPLITUDE_SCALE`. Exceção: os modos
`multi_position_*` não têm um byte por posição — o report reserva 3 bits por
posição, então o máximo real é 7 e o valor 8 satura em 7
(`MULTI_POSITION_MAX_STRENGTH`). Uso típico:

    from hefesto_dualsense4unix.core.trigger_effects import galloping, machine
    controller.set_trigger("right", galloping(0, 9, 7, 7, 10))
    controller.set_trigger("left",  machine(0, 9, 3, 3, 50, 8))

`TriggerMode` expõe os valores do enum do pydualsense sem exigir
que o caller faça o import (mantém o backend trocável — ADR-001).
"""
from __future__ import annotations

from enum import IntEnum

from hefesto_dualsense4unix.core.controller import TriggerEffect
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

AMPLITUDE_SCALE = 32  # Normaliza 0-8 (protocolo UDP dos mods) -> 0-255 (HID byte)

# BUG-TRIGGER-MULTIPOS-FORCA8-01: no bloco multi-position o report NÃO carrega
# um byte por posição — carrega um campo de TRÊS BITS por posição (10 x 3 = 30
# bits, os 4 bytes que `_pack_strengths_bits` monta). Logo o máximo REAL por
# posição é 7, não 8. A escala nomeada (protocolo UDP dos mods) vai a 8 e continua aceita, mas 8
# SATURA em 7 com log explícito; antes o `& 0x7` cru fazia 8 virar 0, isto é,
# força máxima virava NENHUMA força — em silêncio.
MULTI_POSITION_MAX_STRENGTH = 7


class TriggerMode(IntEnum):
    """Modos HID baixos aceitos pelo DualSense (espelha `pydualsense.TriggerModes`)."""

    OFF = 0x00
    RIGID = 0x01
    PULSE = 0x02
    RIGID_A = 0x01 | 0x20
    RIGID_B = 0x01 | 0x04
    RIGID_AB = 0x01 | 0x20 | 0x04
    PULSE_A = 0x02 | 0x20
    PULSE_B = 0x02 | 0x04
    PULSE_AB = 0x02 | 0x20 | 0x04
    CALIBRATION = 0xFC


ZERO7 = (0, 0, 0, 0, 0, 0, 0)


def _byte(value: int, *, name: str, lo: int = 0, hi: int = 255) -> int:
    if not (lo <= value <= hi):
        raise ValueError(f"{name} fora do range {lo}-{hi}: {value}")
    return value


def _amp(value: int, *, name: str) -> int:
    """Converte amplitude nomeada (0-8) para byte HID com clamp em 255.

    Fator 32 expande 0-7 para 0-224; 8 satura em 255 (byte máximo).
    """
    _byte(value, name=name, lo=0, hi=8)
    return min(255, value * AMPLITUDE_SCALE)


def _pos(value: int, *, name: str) -> int:
    return _byte(value, name=name, lo=0, hi=9)


# ---------------------------------------------------------------------------
# Presets nomeados (19 itens conforme docs/protocol/trigger-modes.md)
# ---------------------------------------------------------------------------


def off() -> TriggerEffect:
    return TriggerEffect(mode=TriggerMode.OFF, forces=ZERO7)


def rigid(position: int, force: int) -> TriggerEffect:
    """Barreira rígida numa posição. `position` 0-9, `force` 0-255."""
    return TriggerEffect(
        mode=TriggerMode.RIGID_B,
        forces=(_pos(position, name="position"), _byte(force, name="force"), 0, 0, 0, 0, 0),
    )


def simple_rigid(strength: int) -> TriggerEffect:
    """Atalho: rigid na base com força em escala 0-8."""
    return TriggerEffect(
        mode=TriggerMode.RIGID_B,
        forces=(0, _amp(strength, name="strength"), 0, 0, 0, 0, 0),
    )


def pulse() -> TriggerEffect:
    return TriggerEffect(mode=TriggerMode.PULSE, forces=ZERO7)


def pulse_a(start: int, end: int, force: int) -> TriggerEffect:
    _check_start_end(start, end)
    s = _pos(start, name="start")
    e = _pos(end, name="end")
    f = _byte(force, name="force")
    return TriggerEffect(mode=TriggerMode.PULSE_A, forces=(s, e, f, 0, 0, 0, 0))


def pulse_b(start: int, end: int, force: int) -> TriggerEffect:
    _check_start_end(start, end)
    s = _pos(start, name="start")
    e = _pos(end, name="end")
    f = _byte(force, name="force")
    return TriggerEffect(mode=TriggerMode.PULSE_B, forces=(s, e, f, 0, 0, 0, 0))


def resistance(start: int, force: int) -> TriggerEffect:
    """Resistência contínua a partir de `start` com força 0-8."""
    return TriggerEffect(
        mode=TriggerMode.RIGID_AB,
        forces=(_pos(start, name="start"), _amp(force, name="force"), 0, 0, 0, 0, 0),
    )


def bow(start: int, end: int, force: int, snap: int) -> TriggerEffect:
    """Simula arco: tensão crescente entre `start` e `end`, `snap` ao soltar."""
    _byte(start, name="start", lo=0, hi=8)
    _byte(end, name="end", lo=1, hi=9)
    if end <= start:
        raise ValueError(f"bow: end ({end}) deve ser > start ({start})")
    return TriggerEffect(
        mode=TriggerMode.PULSE_AB,
        forces=(start, end, _amp(force, name="force"), _amp(snap, name="snap"), 0, 0, 0),
    )


def galloping(
    start: int, end: int, first_foot: int, second_foot: int, frequency: int
) -> TriggerEffect:
    """Cadência de galope (5 params canônicos; HID usa 7 forces)."""
    _byte(start, name="start", lo=0, hi=8)
    _byte(end, name="end", lo=1, hi=9)
    if end <= start:
        raise ValueError(f"galloping: end ({end}) deve ser > start ({start})")
    _byte(first_foot, name="first_foot", lo=0, hi=7)
    _byte(second_foot, name="second_foot", lo=0, hi=7)
    _byte(frequency, name="frequency")
    return TriggerEffect(
        mode=TriggerMode.PULSE_AB,
        forces=(start, end, first_foot, second_foot, frequency, 0, 0),
    )


def semi_auto_gun(start: int, end: int, force: int) -> TriggerEffect:
    _byte(start, name="start", lo=2, hi=7)
    _byte(end, name="end", lo=start + 1, hi=8)
    return TriggerEffect(
        mode=TriggerMode.PULSE_AB,
        forces=(start, end, _amp(force, name="force"), 0, 0, 0, 0),
    )


def auto_gun(start: int, strength: int, frequency: int) -> TriggerEffect:
    return TriggerEffect(
        mode=TriggerMode.PULSE_AB,
        forces=(
            _pos(start, name="start"),
            _amp(strength, name="strength"),
            _byte(frequency, name="frequency"),
            0,
            0,
            0,
            0,
        ),
    )


def machine(
    start: int, end: int, amp_a: int, amp_b: int, frequency: int, period: int
) -> TriggerEffect:
    """Machine gun style. 6 params nomeados, HID usa 7 forces (última zero)."""
    _check_start_end(start, end)
    return TriggerEffect(
        mode=TriggerMode.PULSE_AB,
        forces=(
            start,
            end,
            _byte(amp_a, name="amp_a"),
            _byte(amp_b, name="amp_b"),
            _byte(frequency, name="frequency"),
            _byte(period, name="period"),
            0,
        ),
    )


def feedback(position: int, strength: int) -> TriggerEffect:
    return TriggerEffect(
        mode=TriggerMode.RIGID_B,
        forces=(_pos(position, name="position"), _amp(strength, name="strength"), 0, 0, 0, 0, 0),
    )


def weapon(start: int, end: int, force: int) -> TriggerEffect:
    _check_start_end(start, end)
    return TriggerEffect(
        mode=TriggerMode.PULSE_B,
        forces=(start, end, _byte(force, name="force"), 0, 0, 0, 0),
    )


def vibration(position: int, amplitude: int, frequency: int) -> TriggerEffect:
    return TriggerEffect(
        mode=TriggerMode.PULSE_A,
        forces=(
            _pos(position, name="position"),
            _amp(amplitude, name="amplitude"),
            _byte(frequency, name="frequency"),
            0,
            0,
            0,
            0,
        ),
    )


def slope_feedback(
    start: int, end: int, start_strength: int, end_strength: int
) -> TriggerEffect:
    _check_start_end(start, end)
    _byte(start_strength, name="start_strength", lo=1, hi=8)
    _byte(end_strength, name="end_strength", lo=1, hi=8)
    return TriggerEffect(
        mode=TriggerMode.RIGID_AB,
        forces=(
            start,
            end,
            min(255, start_strength * AMPLITUDE_SCALE),
            min(255, end_strength * AMPLITUDE_SCALE),
            0,
            0,
            0,
        ),
    )


def multi_position_feedback(strengths: list[int]) -> TriggerEffect:
    """Strength por posição (array de 10). Empacota em bits HID.

    Aceita 0-8 por posição, mas o campo do report tem 3 bits: 8 satura em 7
    (`MULTI_POSITION_MAX_STRENGTH`) com WARNING. Ou seja, 7 e 8 produzem a
    mesma força — a máxima.
    """
    if len(strengths) != 10:
        raise ValueError(f"multi_position_feedback: precisa 10 strengths, recebeu {len(strengths)}")
    for idx, s in enumerate(strengths):
        _byte(s, name=f"strengths[{idx}]", lo=0, hi=8)
    packed = _pack_strengths_bits(strengths)
    return TriggerEffect(mode=TriggerMode.RIGID_AB, forces=packed)


def multi_position_vibration(frequency: int, strengths: list[int]) -> TriggerEffect:
    """Frequency + strength por posição (array de 10).

    Mesma regra de `multi_position_feedback`: 0-8 aceito, 8 satura em 7
    porque o report reserva 3 bits por posição.
    """
    if len(strengths) != 10:
        raise ValueError(
            f"multi_position_vibration: precisa 10 strengths, recebeu {len(strengths)}"
        )
    for idx, s in enumerate(strengths):
        _byte(s, name=f"strengths[{idx}]", lo=0, hi=8)
    packed_bits = _pack_strengths_bits(strengths)
    return TriggerEffect(
        mode=TriggerMode.PULSE_A,
        forces=(_byte(frequency, name="frequency"), *packed_bits[:6]),
    )


def custom(mode: int, forces: tuple[int, ...]) -> TriggerEffect:
    """Escape hatch: envia mode + forces cru. Útil para experimentação."""
    if len(forces) != 7:
        raise ValueError(f"custom: forces precisa 7 elementos, recebeu {len(forces)}")
    fixed: tuple[int, int, int, int, int, int, int] = (
        forces[0], forces[1], forces[2], forces[3], forces[4], forces[5], forces[6]
    )
    return TriggerEffect(mode=mode, forces=fixed)


# ---------------------------------------------------------------------------
# Helpers internos
# ---------------------------------------------------------------------------


def _check_start_end(start: int, end: int) -> None:
    _pos(start, name="start")
    _pos(end, name="end")
    if end <= start:
        raise ValueError(f"end ({end}) deve ser > start ({start})")


def _flatten_multi_position(nested: list[list[int]]) -> list[int]:
    """Achata params aninhado em lista de 10 strengths para multi_position_*.

    Aceita três dimensões canônicas:

    - **10 sublistas** (1:1): cada `[v]` vira uma posição — se a sublista tem
      mais de um valor, usa o primeiro e descarta o restante. Uso típico:
      `[[0],[1],[2],[3],[4],[5],[6],[7],[8],[8]]`.
    - **5 sublistas** (2 posições por zona): cada `[a, b]` expande para
      duas posições consecutivas (a, b). Espera `len(item) == 2` em cada
      sublista; erro se diferente.
    - **2 sublistas** (5 posições por zona): primeira sublista define 5
      posições iniciais, segunda define 5 finais. Espera `len(item) == 5`.

    Qualquer outra dimensão levanta `ValueError`. Os valores finais devem
    caber em 0-8 (range canônico do DualSense para multi-position).
    """
    n = len(nested)
    if n == 10:
        flat: list[int] = []
        for idx, sub in enumerate(nested):
            if not sub:
                raise ValueError(
                    f"_flatten_multi_position(10): sublista [{idx}] vazia"
                )
            flat.append(int(sub[0]))
        return flat
    if n == 5:
        flat = []
        for idx, sub in enumerate(nested):
            if len(sub) != 2:
                raise ValueError(
                    f"_flatten_multi_position(5): sublista [{idx}] "
                    f"precisa exatamente 2 valores, recebeu {len(sub)}"
                )
            flat.extend(int(v) for v in sub)
        return flat
    if n == 2:
        flat = []
        for idx, sub in enumerate(nested):
            if len(sub) != 5:
                raise ValueError(
                    f"_flatten_multi_position(2): sublista [{idx}] "
                    f"precisa exatamente 5 valores, recebeu {len(sub)}"
                )
            flat.extend(int(v) for v in sub)
        return flat
    raise ValueError(
        f"_flatten_multi_position: dimensão {n} não suportada "
        "(esperado 2, 5 ou 10 sublistas)"
    )


def _pack_strengths_bits(
    strengths: list[int],
) -> tuple[int, int, int, int, int, int, int]:
    """Empacota 10 strengths (0-8) em bits HID.

    Cada posição usa 3 bits. 10 * 3 = 30 bits, cabe em 4 bytes. Restantes
    preenchidos com 0. Layout: bytes low-endian sequenciais.

    Como o campo tem 3 bits, o máximo que o report expressa é
    `MULTI_POSITION_MAX_STRENGTH` (7). Valor 8 — o topo da escala nomeada —
    satura em 7 (força máxima real) e registra WARNING. Nunca truncar por
    máscara: `8 & 0x7` é 0, e força máxima virando nenhuma força é o bug
    BUG-TRIGGER-MULTIPOS-FORCA8-01.
    """
    bits = 0
    for i, s in enumerate(strengths):
        nivel = s
        if nivel > MULTI_POSITION_MAX_STRENGTH:
            logger.warning(
                "multi_position_strength_saturada",
                posicao=i,
                pedido=s,
                aplicado=MULTI_POSITION_MAX_STRENGTH,
                motivo="o report reserva 3 bits por posição (máximo 7)",
            )
            nivel = MULTI_POSITION_MAX_STRENGTH
        bits |= (nivel & 0x7) << (i * 3)
    b0 = bits & 0xFF
    b1 = (bits >> 8) & 0xFF
    b2 = (bits >> 16) & 0xFF
    b3 = (bits >> 24) & 0xFF
    return (b0, b1, b2, b3, 0, 0, 0)


# ---------------------------------------------------------------------------
# Registry de presets por nome (CLI e perfis JSON referenciam por string).
# ---------------------------------------------------------------------------


PRESET_FACTORIES = {
    "Off": off,
    "Rigid": rigid,
    "SimpleRigid": simple_rigid,
    "Pulse": pulse,
    "PulseA": pulse_a,
    "PulseB": pulse_b,
    "Resistance": resistance,
    "Bow": bow,
    "Galloping": galloping,
    "SemiAutoGun": semi_auto_gun,
    "AutoGun": auto_gun,
    "Machine": machine,
    "Feedback": feedback,
    "Weapon": weapon,
    "Vibration": vibration,
    "SlopeFeedback": slope_feedback,
    "MultiPositionFeedback": multi_position_feedback,
    "MultiPositionVibration": multi_position_vibration,
    "Custom": custom,
}


def build_from_name(
    name: str,
    params: list[int] | list[list[int]] | dict[str, int],
) -> TriggerEffect:
    """Resolve preset por nome + params. Aceita posicional (list), nomeado (dict) ou aninhado.

    Formato aninhado (`list[list[int]]`) é canônico para os modos
    `MultiPositionFeedback` e `MultiPositionVibration`: permite expressar
    os 10 strengths em JSON com agrupamento por zona (2/5/10 sublistas).
    Ver `_flatten_multi_position` para a expansão.

    Para `MultiPositionVibration`, `frequency` é implicitamente 0 quando
    o formato aninhado é usado — ajuste fino de frequency exige formato
    dict (`{"frequency": N, "strengths": [...]}`) ou posicional.
    """
    from typing import Any, cast
    factory = cast("Any", PRESET_FACTORIES.get(name))
    if factory is None:
        raise ValueError(f"preset desconhecido: {name}")

    # Detecta formato aninhado e expande para a assinatura correta da factory.
    if (
        isinstance(params, list)
        and params
        and isinstance(params[0], list)
    ):
        # mypy infere `params` como `list[list[int] | Any]` aqui; o
        # isinstance(params[0], list) já garante runtime safe — atribuição
        # via name-binding mantém o tipo concreto sem cast redundante.
        nested: list[list[int]] = params
        if name == "MultiPositionFeedback":
            strengths = _flatten_multi_position(nested)
            result = factory(strengths)
        elif name == "MultiPositionVibration":
            strengths = _flatten_multi_position(nested)
            result = factory(0, strengths)
        else:
            raise ValueError(
                f"params aninhado só é aceito para MultiPositionFeedback "
                f"ou MultiPositionVibration; recebido: {name}"
            )
    elif isinstance(params, dict):
        result = factory(**params)
    elif name == "MultiPositionFeedback":
        # BUG-TRIGGER-FLAT-MULTIPOS-01: lista posicional PLANA de 10 strengths.
        # A factory tem assinatura factory(strengths: list) — não 10 posicionais —
        # então NÃO pode cair em factory(*params). Empacota como uma lista única.
        flat = cast("list[int]", params)
        result = factory([int(x) for x in flat])
    elif name == "MultiPositionVibration" and params:
        # flat posicional [frequency, s0..s9] -> factory(frequency, strengths)
        flat = cast("list[int]", params)
        result = factory(int(flat[0]), [int(x) for x in flat[1:]])
    elif name == "Custom" and params:
        # flat posicional [mode, f0..f6] -> factory(mode, forces)
        flat = cast("list[int]", params)
        result = factory(int(flat[0]), tuple(int(x) for x in flat[1:]))
    else:
        result = factory(*params)
    assert isinstance(result, TriggerEffect)
    return result


__all__ = [
    "AMPLITUDE_SCALE",
    "MULTI_POSITION_MAX_STRENGTH",
    "PRESET_FACTORIES",
    "TriggerMode",
    "auto_gun",
    "bow",
    "build_from_name",
    "custom",
    "feedback",
    "galloping",
    "machine",
    "multi_position_feedback",
    "multi_position_vibration",
    "off",
    "pulse",
    "pulse_a",
    "pulse_b",
    "resistance",
    "rigid",
    "semi_auto_gun",
    "simple_rigid",
    "slope_feedback",
    "vibration",
    "weapon",
]
