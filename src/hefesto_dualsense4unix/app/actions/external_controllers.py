from __future__ import annotations

from typing import Any

from hefesto_dualsense4unix.core.linhagem_nintendo import OUIS_CLONE
from hefesto_dualsense4unix.core.numeros_da_sony import (
    PAR_NINTENDO_PRO_TEXTO,
    PAR_XBOX360_TEXTO,
    PIDS_DUALSHOCK_4_TEXTO,
    VID_MICROSOFT_TEXTO,
    VID_NINTENDO_TEXTO,
    VID_SONY_TEXTO,
)

_IDENTITY_FIELD = "identity"

_TYPE_BY_VIDPID: dict[str, str] = {
    PAR_NINTENDO_PRO_TEXTO: "Pro Controller (modo Switch)",
    "057e:2017": "Pro Controller (modo Switch)",
    "057e:2006": "Joy-Con (E)",
    "057e:2007": "Joy-Con (D)",
    PAR_XBOX360_TEXTO: "Xbox 360",
    "045e:02ea": "Xbox One",
    "045e:02fd": "Xbox One (Bluetooth)",
    "045e:0b12": "Xbox Series",
    "045e:0b13": "Xbox Series (Bluetooth)",
    "28de:1142": "Steam Controller",
}

MARCA_NINTENDO = "Nintendo"
MARCA_XBOX = "Xbox"
MARCA_8BITDO = "8BitDo"

_VENDOR_BY_VID: dict[str, str] = {
    VID_NINTENDO_TEXTO: MARCA_NINTENDO,
    VID_MICROSOFT_TEXTO: MARCA_XBOX,
    "2dc8": MARCA_8BITDO,
    "0f0d": "HORI",
    "20d6": "PowerA",
    "28de": "Valve",
    VID_SONY_TEXTO: "Sony",
}

_NINTENDO_MODE_VIDS = frozenset({VID_NINTENDO_TEXTO})

_BRAND_BY_OUI: dict[str, str] = dict.fromkeys(OUIS_CLONE, MARCA_8BITDO)


def _vidpid(entry: dict[str, Any]) -> str:
    vid = str(entry.get("vid") or "").lower()
    pid = str(entry.get("pid") or "").lower()
    return f"{vid}:{pid}"


def _oui_of(entry: dict[str, Any]) -> str | None:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    uniq = entry.get("uniq")
    mac = norm_mac(uniq if isinstance(uniq, str) else None)
    return mac[:6] if mac and len(mac) >= 6 else None


def friendly_type(entry: dict[str, Any]) -> str:
    vp = _vidpid(entry)
    if vp in _TYPE_BY_VIDPID:
        return _TYPE_BY_VIDPID[vp]
    oui = _oui_of(entry)
    if oui and oui in _BRAND_BY_OUI:
        return _BRAND_BY_OUI[oui]
    vid = str(entry.get("vid") or "").lower()
    vendor = _VENDOR_BY_VID.get(vid)
    if vendor:
        return _MODELO_POR_VIDPID_DA_MARCA.get(_vidpid(entry), vendor)
    name = str(entry.get("name") or "").strip()
    return name or "Controle externo"


def brand_of(entry: dict[str, Any]) -> str:
    oui = _oui_of(entry)
    if oui and oui in _BRAND_BY_OUI:
        return _BRAND_BY_OUI[oui]
    vid = str(entry.get("vid") or "").lower()
    return _VENDOR_BY_VID.get(vid) or friendly_type(entry)


def external_slot(dualsense_count: int, index: int) -> int:
    return dualsense_count + index + 1


def slot_of(entry: dict[str, Any], dualsense_count: int, index: int) -> int | None:
    if "player_slot" in entry:
        slot = entry["player_slot"]
        if isinstance(slot, int) and not isinstance(slot, bool) and slot >= 1:
            return slot
        return None
    return external_slot(dualsense_count, index)


def slot_label(slot: int | None) -> str:
    return str(slot) if slot is not None else "—"


def nintendo_bt_warning(entry: dict[str, Any]) -> str | None:
    vid = str(entry.get("vid") or "").lower()
    bus = str(entry.get("bus") or "").lower()
    if vid in _NINTENDO_MODE_VIDS and bus in ("bluetooth", "bt"):
        return "Instável no BT"
    return None


def external_key(entry: dict[str, Any]) -> str:
    identity = entry.get(_IDENTITY_FIELD)
    if isinstance(identity, str) and identity:
        return identity
    uniq = entry.get("uniq")
    if isinstance(uniq, str) and uniq:
        return uniq
    return str(entry.get("evdev_path") or entry.get("hidraw") or entry.get("name") or "?")


def chave_de_maquina(entry: dict[str, Any]) -> str | None:
    bruto = external_key(entry) if entry.get(_IDENTITY_FIELD) else entry.get("uniq")
    if not isinstance(bruto, str):
        return None
    limpo = bruto.replace(":", "").replace("-", "").strip().lower()
    if len(limpo) != 12 or any(caractere not in "0123456789abcdef" for caractere in limpo):
        return None
    if limpo.startswith("02"):
        return None
    return limpo


MARCA_SONY = "Sony"
PIDS_DUALSHOCK_4 = PIDS_DUALSHOCK_4_TEXTO
MODELO_DUALSHOCK_4 = "DualShock 4"
_MODELO_POR_VIDPID_DA_MARCA = {
    f"{VID_SONY_TEXTO}:{pid}": MODELO_DUALSHOCK_4 for pid in PIDS_DUALSHOCK_4
}


def ganha_controle_virtual(entry: dict[str, Any]) -> bool:
    marca = brand_of(entry)
    if marca == MARCA_8BITDO:
        return True
    if marca == MARCA_SONY:
        return str(entry.get("pid") or "").lower() in PIDS_DUALSHOCK_4
    return marca == MARCA_NINTENDO and friendly_type(entry).startswith("Pro Controller")
