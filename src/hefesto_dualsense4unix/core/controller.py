from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field, fields
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

Transport = Literal["usb", "bt"]
Side = Literal["left", "right"]

SINONIMOS_DO_TRANSPORTE: dict[str, Transport] = {
    "usb": "usb",
    "cabo": "usb",
    "bt": "bt",
    "bluetooth": "bt",
    "radio": "bt",
    "rádio": "bt",
}
PALAVRA_DO_TRANSPORTE: dict[Transport, str] = {"usb": "cabo", "bt": "rádio"}
CHAVE_DA_CONEXAO_NO_IPC: dict[Transport, str] = {"usb": "cabo", "bt": "radio"}


def transporte_canonico(valor: object) -> Transport | None:
    return SINONIMOS_DO_TRANSPORTE.get(str(valor or "").strip().lower())


def palavra_do_transporte(valor: object) -> str | None:
    canonico = transporte_canonico(valor)
    return PALAVRA_DO_TRANSPORTE[canonico] if canonico else None


def chave_da_conexao_no_ipc(valor: object) -> str | None:
    canonico = transporte_canonico(valor)
    return CHAVE_DA_CONEXAO_NO_IPC[canonico] if canonico else None


ResultadoDeSaida = Literal[
    "escreveu", "registrado", "falhou", "sem_alvo", "nada_a_fazer"
]


@dataclass(frozen=True)
class TriggerEffect:
    mode: int
    forces: tuple[int, int, int, int, int, int, int] = (0, 0, 0, 0, 0, 0, 0)

    def __post_init__(self) -> None:
        if not (0 <= self.mode <= 255):
            raise ValueError(f"mode fora de byte: {self.mode}")
        if len(self.forces) != 7:
            raise ValueError(f"forces precisa ter 7 elementos, recebeu {len(self.forces)}")
        for i, b in enumerate(self.forces):
            if not (0 <= b <= 255):
                raise ValueError(f"forces[{i}] fora de byte: {b}")


@dataclass(frozen=True)
class OutputSpec:
    trigger_left: TriggerEffect | None = None
    trigger_right: TriggerEffect | None = None
    led: tuple[int, int, int] | None = None
    player_leds: tuple[bool, bool, bool, bool, bool] | None = None
    mic_led: bool | None = None
    player_led_brightness: int | None = None


@dataclass(frozen=True)
class ControllerState:
    battery_pct: int
    l2_raw: int
    r2_raw: int
    connected: bool
    transport: Transport
    raw_buttons: int = 0
    raw_lx: int = 128
    raw_ly: int = 128
    raw_rx: int = 128
    raw_ry: int = 128
    buttons_pressed: frozenset[str] = field(default_factory=frozenset)
    battery_state: str | None = None

    def __post_init__(self) -> None:
        if not (0 <= self.battery_pct <= 100):
            raise ValueError(f"battery_pct fora de 0..100: {self.battery_pct}")
        for name in ("l2_raw", "r2_raw", "raw_lx", "raw_ly", "raw_rx", "raw_ry"):
            v = getattr(self, name)
            if not (0 <= v <= 255):
                raise ValueError(f"{name} fora de byte: {v}")


class IController(ABC):
    @abstractmethod
    def connect(self) -> None: ...

    @abstractmethod
    def disconnect(self) -> None: ...

    @abstractmethod
    def is_connected(self) -> bool: ...

    @abstractmethod
    def read_state(self) -> ControllerState: ...

    @abstractmethod
    def set_trigger(self, side: Side, effect: TriggerEffect) -> None: ...

    @abstractmethod
    def set_led(self, color: tuple[int, int, int]) -> None: ...

    @abstractmethod
    def set_rumble(self, weak: int, strong: int) -> None: ...

    @abstractmethod
    def set_player_leds(self, bits: tuple[bool, bool, bool, bool, bool]) -> None:
        ...

    @abstractmethod
    def set_mic_led(self, aceso: bool) -> None:
        ...

    def ouvir_o_mic(self, aviso: Callable[[], object]) -> Callable[[], None] | None:
        del aviso
        return None

    @abstractmethod
    def get_battery(self) -> int: ...

    @abstractmethod
    def get_transport(self) -> Transport: ...

    def apply_output_defaults(self, spec: OutputSpec) -> ResultadoDeSaida | None:
        if spec.trigger_left is not None:
            self.set_trigger("left", spec.trigger_left)
        if spec.trigger_right is not None:
            self.set_trigger("right", spec.trigger_right)
        if spec.led is not None:
            self.set_led(spec.led)
        if spec.player_leds is not None:
            self.set_player_leds(spec.player_leds)
        if spec.mic_led is not None:
            self.set_mic_led(spec.mic_led)
        return None

    def apply_output_for(self, uniq: str, spec: OutputSpec) -> ResultadoDeSaida:
        if all(getattr(spec, campo.name) is None for campo in fields(spec)):
            return "nada_a_fazer"
        return "sem_alvo"

    def reset_output_overrides(
        self, overrides: Mapping[str, OutputSpec] | None = None
    ) -> None:
        return

    def resolved_player_leds_for(
        self, uniq: str, *, incluir_coop: bool = False
    ) -> tuple[bool, bool, bool, bool, bool] | None:
        return None


__all__ = [
    "ControllerState",
    "IController",
    "OutputSpec",
    "ResultadoDeSaida",
    "Side",
    "Transport",
    "TriggerEffect",
]
