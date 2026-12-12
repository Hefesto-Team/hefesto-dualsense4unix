from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass
class WindowInfo:
    wm_class: str = "unknown"
    pid: int = 0
    app_id: str = ""
    title: str = ""
    exe_basename: str = ""

    def as_dict(self) -> dict[str, object]:
        return {
            "wm_class": self.wm_class,
            "wm_name": self.title,
            "pid": self.pid,
            "exe_basename": self.exe_basename,
        }


@runtime_checkable
class WindowBackend(Protocol):
    def get_active_window_info(self) -> WindowInfo | None:
        ...


__all__ = ["WindowBackend", "WindowInfo"]
