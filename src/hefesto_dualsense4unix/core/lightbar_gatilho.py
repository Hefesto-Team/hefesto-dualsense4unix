from __future__ import annotations

from hefesto_dualsense4unix.core.ds_output_report import (
    COMMON_LEN,
    COMMON_VALID_FLAG2,
    VALID_FLAG1_LIGHTBAR_CONTROL_ENABLE,
    VALID_FLAG1_PLAYER_INDICATOR_CONTROL_ENABLE,
    VALID_FLAG2_LED_BRIGHTNESS_CONTROL_ENABLE,
    build_bt_report,
    build_usb_report,
)
from hefesto_dualsense4unix.core.led_control import player_bitmask

COMMON_PLAYER_LEDS = 43
COMMON_LIGHTBAR_R = 44
COMMON_LIGHTBAR_G = 45
COMMON_LIGHTBAR_B = 46
COMMON_PLAYER_LED_BRIGHTNESS = 42

ATRASO_APOS_A_ULTIMA_CONEXAO_S: float = 1.5

NOME_DO_GATILHO = "lightbar"


def mascara_de_player_leds(padrao: tuple[bool, bool, bool, bool, bool]) -> int:
    return player_bitmask(padrao)


def common_das_luzes(
    rgb: tuple[int, int, int] | None,
    player_leds: tuple[bool, bool, bool, bool, bool] | None = None,
    *,
    brilho_das_luzes: int | None = None,
) -> bytearray:
    common = bytearray(COMMON_LEN)
    flag1 = 0
    if rgb is not None:
        flag1 |= VALID_FLAG1_LIGHTBAR_CONTROL_ENABLE
        common[COMMON_LIGHTBAR_R] = int(rgb[0]) & 0xFF
        common[COMMON_LIGHTBAR_G] = int(rgb[1]) & 0xFF
        common[COMMON_LIGHTBAR_B] = int(rgb[2]) & 0xFF
    if player_leds is not None:
        flag1 |= VALID_FLAG1_PLAYER_INDICATOR_CONTROL_ENABLE
        common[COMMON_PLAYER_LEDS] = mascara_de_player_leds(player_leds) & 0xFF
    if brilho_das_luzes is not None:
        common[COMMON_VALID_FLAG2] |= VALID_FLAG2_LED_BRIGHTNESS_CONTROL_ENABLE
        common[COMMON_PLAYER_LED_BRIGHTNESS] = int(brilho_das_luzes) & 0xFF
    common[1] = flag1
    return common


def build_usb_lightbar_report(
    rgb: tuple[int, int, int] | None,
    player_leds: tuple[bool, bool, bool, bool, bool] | None = None,
    *,
    brilho_das_luzes: int | None = None,
) -> bytes:
    return bytes(build_usb_report(
        common_das_luzes(rgb, player_leds, brilho_das_luzes=brilho_das_luzes)))


def build_bt_lightbar_report(
    rgb: tuple[int, int, int] | None,
    player_leds: tuple[bool, bool, bool, bool, bool] | None = None,
    *,
    brilho_das_luzes: int | None = None,
    seq: int = 0,
) -> bytes:
    common = common_das_luzes(rgb, player_leds, brilho_das_luzes=brilho_das_luzes)
    return bytes(build_bt_report(common, seq=seq))


__all__ = [
    "ATRASO_APOS_A_ULTIMA_CONEXAO_S",
    "COMMON_LIGHTBAR_B",
    "COMMON_LIGHTBAR_G",
    "COMMON_LIGHTBAR_R",
    "COMMON_PLAYER_LEDS",
    "COMMON_PLAYER_LED_BRIGHTNESS",
    "NOME_DO_GATILHO",
    "build_bt_lightbar_report",
    "build_usb_lightbar_report",
    "common_das_luzes",
    "mascara_de_player_leds",
]
