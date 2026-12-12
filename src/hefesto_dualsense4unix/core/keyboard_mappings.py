from __future__ import annotations

KeyBinding = tuple[str, ...]

TOKEN_OPEN_OSK = "__OPEN_OSK__"
TOKEN_CLOSE_OSK = "__CLOSE_OSK__"
TOKEN_TOGGLE_OSK = "__TOGGLE_OSK__"

DEFAULT_BUTTON_BINDINGS: dict[str, KeyBinding] = {
    "options": ("KEY_LEFTMETA",),
    "create": ("KEY_SYSRQ",),
    "l1": ("KEY_LEFTALT", "KEY_LEFTSHIFT", "KEY_TAB"),
    "r1": ("KEY_LEFTALT", "KEY_TAB"),
    "l3": (TOKEN_TOGGLE_OSK,),
    "r3": (TOKEN_CLOSE_OSK,),
    "touchpad_left_press": ("KEY_BACKSPACE",),
    "touchpad_middle_press": ("KEY_ENTER",),
    "touchpad_right_press": ("KEY_DELETE",),
}


def is_virtual_token(token: str) -> bool:
    return len(token) >= 4 and token.startswith("__") and token.endswith("__")


__all__ = [
    "DEFAULT_BUTTON_BINDINGS",
    "TOKEN_CLOSE_OSK",
    "TOKEN_OPEN_OSK",
    "TOKEN_TOGGLE_OSK",
    "KeyBinding",
    "is_virtual_token",
]

