from __future__ import annotations

import threading

from hefesto_dualsense4unix.core.sysfs_leds import norm_mac


class AtrasosDaEntrada:
    def __init__(self) -> None:
        self._trava = threading.Lock()
        self._ultimo: dict[str, float] = {}

    def anotar(self, uniq: str, quando: float) -> None:
        chave = norm_mac(uniq)
        if chave:
            with self._trava:
                self._ultimo[chave] = quando

    def ultimo(self, uniq: str) -> float | None:
        with self._trava:
            return self._ultimo.get(norm_mac(uniq) or "")


ATRASOS = AtrasosDaEntrada()


__all__ = ["ATRASOS", "AtrasosDaEntrada"]
