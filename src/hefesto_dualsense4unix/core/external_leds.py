from __future__ import annotations

import glob
import os

from hefesto_dualsense4unix.integrations.usb_pai import RAIZ_HIDRAW
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)
LEDS_ROOT: str = os.environ.get(
    "HEFESTO_DUALSENSE4UNIX_LEDS_ROOT", "/sys/class/leds"
)

_MAX_PLAYER_LEDS = 4

_BLUE_PLAYER_LED = 5
_MAX_SLOT_WITH_BLUE = _MAX_PLAYER_LEDS + _BLUE_PLAYER_LED


def hid_instance_for_hidraw(hidraw_dev: str | None) -> str | None:
    if not hidraw_dev:
        return None
    name = os.path.basename(str(hidraw_dev))
    if not name.startswith("hidraw"):
        return None
    try:
        target = os.path.realpath(f"{RAIZ_HIDRAW}/{name}/device")
    except OSError:
        return None
    inst = os.path.basename(target)
    return inst or None


def _set_brightness(path: str, value: int) -> bool:
    if not os.path.exists(path):
        return False
    try:
        with open(path, "w", encoding="ascii") as fh:
            fh.write(str(value))
        return True
    except OSError:
        return False


def _blue_node(root: str, hid_instance: str) -> str:
    return f"{root}/{hid_instance}:blue:player-{_BLUE_PLAYER_LED}/brightness"


def write_player_number(
    hid_instance: str, number: int, leds_root: str | None = None
) -> bool:
    root = leds_root if leds_root is not None else LEDS_ROOT
    azul_path = _blue_node(root, hid_instance)
    tem_azul = os.path.exists(azul_path)
    n = max(1, min(_MAX_SLOT_WITH_BLUE, int(number)))
    if n > _MAX_PLAYER_LEDS and not tem_azul:
        logger.debug(
            "external_led_sem_azul_capa_em_4", inst=hid_instance, slot=n
        )
        n = _MAX_PLAYER_LEDS
    azul = n > _MAX_PLAYER_LEDS
    verdes = n - _BLUE_PLAYER_LED if azul else n
    escreveu = False
    for i in range(1, _MAX_PLAYER_LEDS + 1):
        alvo = f"{root}/{hid_instance}:green:player-{i}/brightness"
        escreveu = _set_brightness(alvo, 1 if i <= verdes else 0) or escreveu
    escreveu = _set_brightness(azul_path, 1 if azul else 0) or escreveu
    return escreveu


_JC_OUTPUT_RUMBLE_AND_SUBCMD = 0x01
_JC_RUMBLE_NEUTRAL = bytes((0x00, 0x01, 0x40, 0x40, 0x00, 0x01, 0x40, 0x40))

_JC_SUBCMD_ENABLE_IMU = 0x40
_JC_ENABLE_IMU_ARG_ON = 0x01


def build_enable_imu_packet(packet_num: int = 0) -> bytes:
    return (
        bytes((_JC_OUTPUT_RUMBLE_AND_SUBCMD, packet_num & 0x0F))
        + _JC_RUMBLE_NEUTRAL
        + bytes((_JC_SUBCMD_ENABLE_IMU, _JC_ENABLE_IMU_ARG_ON))
    )


def enable_imu(hidraw_dev: str | None, *, packet_num: int = 0) -> bool:
    if not hidraw_dev or not os.path.exists(hidraw_dev):
        return False
    packet = build_enable_imu_packet(packet_num)
    try:
        fd = os.open(hidraw_dev, os.O_WRONLY)
    except OSError:
        return False
    try:
        os.write(fd, packet)
        return True
    except OSError:
        return False
    finally:
        os.close(fd)


def read_player_pattern(
    hid_instance: str, leds_root: str | None = None
) -> int | None:
    root = leds_root if leds_root is not None else LEDS_ROOT
    bits: list[bool] = []
    for i in range(1, _MAX_PLAYER_LEDS + 1):
        alvo = f"{root}/{hid_instance}:green:player-{i}/brightness"
        try:
            with open(alvo, encoding="ascii") as fh:
                bits.append(int(fh.read().strip() or "0") > 0)
        except (OSError, ValueError):
            return None
    acesos = bits.count(True)
    if bits != [i < acesos for i in range(_MAX_PLAYER_LEDS)]:
        return -1
    azul = False
    try:
        with open(_blue_node(root, hid_instance), encoding="ascii") as fh:
            azul = int(fh.read().strip() or "0") > 0
    except (OSError, ValueError):
        azul = False
    return acesos + _BLUE_PLAYER_LED if azul else acesos


def _hid_device_dir(hidraw_dev: str | None) -> str | None:
    if not hidraw_dev:
        return None
    name = os.path.basename(str(hidraw_dev))
    if not name.startswith("hidraw"):
        return None
    try:
        return os.path.realpath(f"{RAIZ_HIDRAW}/{name}/device")
    except OSError:
        return None


def resolve_external_leds(
    hidraw_dev: str | None, leds_root: str | None = None
) -> tuple[str | None, str | None]:
    root = leds_root if leds_root is not None else LEDS_ROOT
    inst = hid_instance_for_hidraw(hidraw_dev)
    if inst and glob.glob(f"{root}/{inst}:green:player-*"):
        return ("nintendo", inst)
    hid_dir = _hid_device_dir(hidraw_dev)
    if hid_dir:
        for red in glob.glob(f"{root}/*:red"):
            try:
                if os.path.realpath(red).startswith(hid_dir):
                    base = os.path.basename(red)
                    return ("ds4", base[: -len(":red")])
            except OSError:
                continue
    return (None, None)


def write_lightbar_slot(
    prefix: str, slot: int, leds_root: str | None = None
) -> bool:
    from hefesto_dualsense4unix.core.led_control import player_slot_color

    root = leds_root if leds_root is not None else LEDS_ROOT
    r, g, b = player_slot_color(slot)
    escreveu = _set_brightness(f"{root}/{prefix}:red/brightness", r)
    escreveu = _set_brightness(f"{root}/{prefix}:green/brightness", g) or escreveu
    escreveu = _set_brightness(f"{root}/{prefix}:blue/brightness", b) or escreveu
    _set_brightness(f"{root}/{prefix}:global/brightness", 1)
    return escreveu


def apply_player_number(
    hidraw_dev: str | None, slot: int, leds_root: str | None = None
) -> bool:
    kind, ident = resolve_external_leds(hidraw_dev, leds_root)
    if kind == "nintendo" and ident:
        return write_player_number(ident, slot, leds_root)
    if kind == "ds4" and ident:
        return write_lightbar_slot(ident, slot, leds_root)
    return False


def hidraw_do_uniq(uniq: str | None) -> str | None:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
    from hefesto_dualsense4unix.utils.texto_do_sysfs import ler_texto

    alvo = norm_mac(uniq)
    if not alvo:
        return None
    for uevent in sorted(glob.glob(f"{RAIZ_HIDRAW}/hidraw*/device/uevent")):
        for linha in ler_texto(uevent).splitlines():
            if linha.startswith("HID_UNIQ=") and norm_mac(linha[9:]) == alvo:
                return "/dev/" + os.path.basename(os.path.dirname(os.path.dirname(uevent)))
    return None


def luzes_do_externo(hidraw_dev: str | None, leds_root: str | None = None) -> list[str]:
    root = leds_root if leds_root is not None else LEDS_ROOT
    kind, ident = resolve_external_leds(hidraw_dev, root)
    if kind == "nintendo" and ident:
        verdes = [
            f"{root}/{ident}:green:player-{i}/brightness"
            for i in range(1, _MAX_PLAYER_LEDS + 1)
        ]
        azul = _blue_node(root, ident)
        return [p for p in (*verdes, azul) if os.path.exists(p)]
    if kind == "ds4" and ident:
        cores = [f"{root}/{ident}:{c}/brightness" for c in ("red", "green", "blue", "global")]
        return [p for p in cores if os.path.exists(p)]
    return []


def retrato_das_luzes(caminhos: list[str]) -> dict[str, int]:
    from hefesto_dualsense4unix.utils.texto_do_sysfs import ler_texto

    retrato: dict[str, int] = {}
    for caminho in caminhos:
        texto = ler_texto(caminho).strip()
        if texto.isdigit():
            retrato[caminho] = int(texto)
    return retrato


def devolver_as_luzes(retrato: dict[str, int]) -> bool:
    escreveu = False
    for caminho, valor in retrato.items():
        escreveu = _set_brightness(caminho, valor) or escreveu
    return escreveu


def acender_o_numero_do_jogo(
    hidraw_dev: str | None, numero: int, leds_root: str | None = None
) -> bool:
    if numero >= 1:
        return apply_player_number(hidraw_dev, numero, leds_root)
    root = leds_root if leds_root is not None else LEDS_ROOT
    kind, _ident = resolve_external_leds(hidraw_dev, root)
    apagar = luzes_do_externo(hidraw_dev, root)
    if kind == "ds4":
        apagar = [p for p in apagar if not p.endswith(":global/brightness")]
    escreveu = False
    for caminho in apagar:
        escreveu = _set_brightness(caminho, 0) or escreveu
    return escreveu


__all__ = [
    "LEDS_ROOT",
    "acender_o_numero_do_jogo",
    "apply_player_number",
    "build_enable_imu_packet",
    "devolver_as_luzes",
    "enable_imu",
    "hid_instance_for_hidraw",
    "hidraw_do_uniq",
    "luzes_do_externo",
    "read_player_pattern",
    "resolve_external_leds",
    "retrato_das_luzes",
    "write_lightbar_slot",
    "write_player_number",
]
