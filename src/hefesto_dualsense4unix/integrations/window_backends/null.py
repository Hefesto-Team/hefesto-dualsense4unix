from __future__ import annotations

from hefesto_dualsense4unix.integrations.window_backends.base import WindowInfo

MOTIVO_SEM_BACKEND = "sem_backend"


class NullBackend:
    backend_name: str = "null"

    last_failure_reason: str | None = MOTIVO_SEM_BACKEND

    def get_active_window_info(self) -> WindowInfo | None:
        return None


__all__ = ["MOTIVO_SEM_BACKEND", "NullBackend"]
