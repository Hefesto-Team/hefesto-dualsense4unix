from __future__ import annotations

import contextlib
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from hefesto_dualsense4unix.core.keyboard_mappings import (
    DEFAULT_BUTTON_BINDINGS,
    KeyBinding,
    is_virtual_token,
)
from hefesto_dualsense4unix.integrations.uinput_mouse import _um_escritor_por_vez
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.xdg_paths import fake_mode_enabled

logger = get_logger(__name__)

DEVICE_NAME = "Hefesto - Dualsense4Unix Virtual Keyboard"

CODIGO_MAXIMO_DE_TECLA = 255
_NAO_E_TECLA = frozenset({"KEY_RESERVED", "KEY_UNKNOWN"})
DE_ENERGIA_SESSAO_E_RADIO = frozenset({
    "KEY_POWER", "KEY_SLEEP", "KEY_SUSPEND", "KEY_WAKEUP",
    "KEY_COFFEE", "KEY_SCREENLOCK",
    "KEY_BLUETOOTH", "KEY_WLAN", "KEY_UWB", "KEY_WWAN", "KEY_WIMAX", "KEY_RFKILL",
})


def _teclas_do_teclado() -> tuple[str, ...]:
    from evdev import ecodes

    fora = {ecodes.ecodes[nome] for nome in DE_ENERGIA_SESSAO_E_RADIO if nome in ecodes.ecodes}
    codigos = {
        nome: codigo for nome, codigo in ecodes.ecodes.items()
        if nome.startswith("KEY_") and nome not in _NAO_E_TECLA
        and isinstance(codigo, int) and 1 <= codigo <= CODIGO_MAXIMO_DE_TECLA
        and codigo not in fora
    }
    return tuple(sorted(codigos, key=lambda nome: (codigos[nome], nome)))


SUPPORTED_KEYS: tuple[str, ...] = _teclas_do_teclado()


MODIFICADORES: frozenset[str] = frozenset({
    "KEY_LEFTALT", "KEY_RIGHTALT", "KEY_LEFTCTRL", "KEY_RIGHTCTRL",
    "KEY_LEFTSHIFT", "KEY_RIGHTSHIFT", "KEY_LEFTMETA", "KEY_RIGHTMETA",
})


def tecla_aceita(nome: str) -> bool:
    return nome in SUPPORTED_KEYS


def _eventos_do_no(uinput: Any) -> dict[str, Any]:
    from evdev import ecodes

    eventos: dict[str, Any] = {}
    for nome in SUPPORTED_KEYS:
        ev = getattr(uinput, nome, None)
        if ev is None:
            ev = (ecodes.EV_KEY, ecodes.ecodes[nome])
        eventos[nome] = ev
    return eventos


def _build_capabilities() -> list[Any]:
    import uinput

    caps: list[Any] = []
    for ev in _eventos_do_no(uinput).values():
        if ev not in caps:
            caps.append(ev)
    return caps


@dataclass
class UinputKeyboardDevice:
    name: str = DEVICE_NAME
    bindings: dict[str, KeyBinding] = field(
        default_factory=lambda: dict(DEFAULT_BUTTON_BINDINGS)
    )
    virtual_token_callback: Callable[[str, str], None] | None = None
    da_abertura: Callable[[], frozenset[str]] | None = None

    _device: Any = None
    _uinput_mod: Any = None
    _eventos: dict[str, Any] = field(default_factory=dict)
    _capacidades: frozenset[str] | None = None
    _pressed_buttons: frozenset[str] = field(default_factory=frozenset)
    _quem_segura: dict[str, int] = field(default_factory=dict)
    _virtual_token_warned: bool = False
    _escrita_trava: Any = field(
        default_factory=threading.RLock, repr=False, compare=False)

    @_um_escritor_por_vez
    def start(self) -> bool:
        if self._device is not None:
            return True
        try:
            import uinput
        except ImportError:
            logger.warning(
                "python-uinput não instalado — emulação de teclado indisponível"
            )
            return False
        try:
            self._eventos = _eventos_do_no(uinput)
            caps = _build_capabilities()
            if fake_mode_enabled():
                from hefesto_dualsense4unix.integrations.uinput_gamepad import NoDePapel

                self._device = NoDePapel(self.name)
            else:
                self._device = uinput.Device(caps, name=self.name)
            self._capacidades = frozenset(self._eventos)
            self._uinput_mod = uinput
            logger.info("keyboard_emulator_opened", name=self.name)
            return True
        except Exception as exc:
            from hefesto_dualsense4unix.integrations.uinput_gamepad import o_no_espera_o_login

            if o_no_espera_o_login(self.name):
                return False
            logger.warning("uinput_keyboard_create_failed", err=str(exc))
            return False

    @_um_escritor_por_vez
    def stop(self) -> None:
        if self._device is None:
            return
        self._release_all()
        with contextlib.suppress(Exception):
            self._device.destroy()
        self._device = None
        self._uinput_mod = None
        self._eventos = {}
        self._capacidades = None
        self._pressed_buttons = frozenset()
        self._quem_segura = {}

    def is_active(self) -> bool:
        return self._device is not None

    @_um_escritor_por_vez
    def set_bindings(self, bindings: dict[str, KeyBinding]) -> None:
        self._release_all()
        self.bindings = dict(bindings)

    @_um_escritor_por_vez
    def dispatch(self, buttons_pressed: frozenset[str]) -> None:
        if self._device is None or self._uinput_mod is None:
            return

        now_mapped = frozenset(b for b in buttons_pressed if b in self.bindings)
        newly_pressed = now_mapped - self._pressed_buttons
        newly_released = self._pressed_buttons - now_mapped

        for button in sorted(newly_pressed):
            self._emit_sequence_press(button)
        for button in sorted(newly_released):
            self._emit_sequence_release(button)

        self._pressed_buttons = now_mapped

    @_um_escritor_por_vez
    def prime(self, buttons_pressed: frozenset[str]) -> None:
        if self._device is None or self._uinput_mod is None:
            return
        antes = self._quem_segura
        self._pressed_buttons = frozenset(
            b for b in buttons_pressed if b in self.bindings
        )
        self._quem_segura = {}
        for button in self._pressed_buttons:
            seq = self.bindings.get(button) or ()
            if any(is_virtual_token(tok) for tok in seq):
                continue
            for key_name in seq:
                if self._evento(key_name) is not None:
                    self._quem_segura[key_name] = self._quem_segura.get(key_name, 0) + 1
        esquecidas = sorted(set(antes) - set(self._quem_segura))
        for key_name in esquecidas:
            ev = self._evento(key_name)
            if ev is not None:
                self._device.emit(ev, 0, syn=False)
        if esquecidas:
            self._device.syn()


    def _evento(self, key_name: str) -> Any:
        capacidades = self._capacidades
        if capacidades is not None and key_name not in capacidades:
            return None
        ev = self._eventos.get(key_name)
        if ev is None:
            ev = getattr(self._uinput_mod, key_name, None)
        return ev

    def _retocar(self, ev: Any, seq: KeyBinding) -> None:
        alheios = [
            (nome, alheio) for nome in sorted(MODIFICADORES)
            if nome not in seq and self._quem_segura.get(nome, 0)
            and (alheio := self._evento(nome)) is not None
        ]
        for _nome, alheio in alheios:
            self._device.emit(alheio, 0, syn=False)
        self._device.emit(ev, 0)
        self._device.emit(ev, 1, syn=False)
        if alheios:
            self._device.syn()
            for _nome, alheio in alheios:
                self._device.emit(alheio, 1, syn=False)

    @_um_escritor_por_vez
    def _emit_sequence_press(self, button: str) -> None:
        seq = self.bindings.get(button)
        if not seq:
            return
        if self._delegate_virtual_tokens(button, seq, phase="press"):
            return
        any_emitted = False
        final = seq[-1] if len(seq) > 1 and seq[-1] not in MODIFICADORES else None
        for key_name in seq:
            ev = self._evento(key_name)
            if ev is None:
                logger.warning(
                    "keyboard_key_unknown", button=button, key=key_name
                )
                continue
            seguram = self._quem_segura.get(key_name, 0)
            self._quem_segura[key_name] = seguram + 1
            if seguram:
                if key_name == final:
                    self._retocar(ev, seq)
                    any_emitted = True
                continue
            self._device.emit(ev, 1, syn=False)
            any_emitted = True
        if any_emitted:
            self._device.syn()
            logger.info(
                "key_binding_emit",
                button=button,
                keys=list(seq),
                phase="press",
            )

    @_um_escritor_por_vez
    def _emit_sequence_release(self, button: str) -> None:
        seq = self.bindings.get(button)
        if not seq:
            return
        if self._delegate_virtual_tokens(button, seq, phase="release"):
            return
        any_emitted = False
        for key_name in reversed(seq):
            ev = self._evento(key_name)
            seguram = self._quem_segura.get(key_name, 0)
            if ev is None or seguram == 0:
                continue
            if seguram > 1:
                self._quem_segura[key_name] = seguram - 1
                continue
            del self._quem_segura[key_name]
            self._device.emit(ev, 0, syn=False)
            any_emitted = True
        if any_emitted:
            self._device.syn()
            logger.info(
                "key_binding_emit",
                button=button,
                keys=list(seq),
                phase="release",
            )

    def _delegate_virtual_tokens(
        self, button: str, seq: KeyBinding, phase: str
    ) -> bool:
        virtual = [tok for tok in seq if is_virtual_token(tok)]
        if not virtual:
            return False
        if len(virtual) != len(seq):
            logger.warning(
                "keyboard_binding_misto_rejeitado",
                button=button,
                keys=list(seq),
            )
            return True
        if phase == "press" and self.da_abertura is not None and button in self.da_abertura():
            logger.info("key_binding_virtual_da_abertura", button=button, tokens=list(seq))
            return True
        cb = self.virtual_token_callback
        if cb is None:
            if not self._virtual_token_warned:
                logger.warning(
                    "keyboard_virtual_token_sem_callback",
                    button=button,
                    keys=list(seq),
                )
                self._virtual_token_warned = True
            return True
        for tok in seq:
            try:
                cb(tok, phase)
            except Exception as exc:
                logger.warning(
                    "keyboard_virtual_token_callback_failed",
                    button=button,
                    token=tok,
                    phase=phase,
                    err=str(exc),
                )
        logger.info(
            "key_binding_virtual_emit",
            button=button,
            tokens=list(seq),
            phase=phase,
        )
        return True

    def _release_all(self) -> None:
        if self._device is None or self._uinput_mod is None:
            self._quem_segura = {}
            return
        for button in sorted(self._pressed_buttons):
            self._emit_sequence_release(button)
        sobra = sorted(self._quem_segura)
        for key_name in sobra:
            ev = self._evento(key_name)
            if ev is not None:
                self._device.emit(ev, 0, syn=False)
        if sobra:
            self._device.syn()
        self._pressed_buttons = frozenset()
        self._quem_segura = {}


__all__ = [
    "CODIGO_MAXIMO_DE_TECLA",
    "DEVICE_NAME",
    "MODIFICADORES",
    "SUPPORTED_KEYS",
    "UinputKeyboardDevice",
    "tecla_aceita",
]

