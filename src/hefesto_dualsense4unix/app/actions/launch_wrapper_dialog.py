from __future__ import annotations

import json
from pathlib import Path


def extract_steam_appid(wm_class: object) -> str | None:
    from hefesto_dualsense4unix.profiles.steam_app import steam_appid_from_wm_class

    if not isinstance(wm_class, str):
        return None
    appid = steam_appid_from_wm_class(wm_class)
    return None if appid is None else str(appid)


_DISMISSED_FILE = "launch_dialog_dismissed.json"
_DISMISSED_KEY = "dismissed_appids"


def _dismissed_path(*, ensure: bool = False) -> Path:
    from hefesto_dualsense4unix.utils.xdg_paths import config_dir

    return config_dir(ensure=ensure) / _DISMISSED_FILE


def load_dismissed_appids() -> set[str]:
    try:
        raw = _dismissed_path().read_text(encoding="utf-8")
        data = json.loads(raw)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return set()
    except Exception:
        return set()
    if not isinstance(data, dict):
        return set()
    items = data.get(_DISMISSED_KEY)
    if not isinstance(items, list):
        return set()
    out: set[str] = set()
    for item in items:
        if isinstance(item, str) and item.strip():
            out.add(item.strip())
        elif isinstance(item, int) and not isinstance(item, bool):
            out.add(str(item))
    return out


__all__ = [
    "extract_steam_appid",
    "load_dismissed_appids",
]
