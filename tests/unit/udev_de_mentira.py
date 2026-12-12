from __future__ import annotations

from collections.abc import Callable
from pathlib import Path




def usec_pela_pasta(banco: Path) -> Callable[[Path], int | None]:
    def ler(dev_sysfs: Path) -> int | None:
        try:
            majmin = (dev_sysfs / "dev").read_text().strip()
            return int((banco / f"c{majmin}").read_text().strip())
        except (OSError, ValueError):
            return None

    return ler
