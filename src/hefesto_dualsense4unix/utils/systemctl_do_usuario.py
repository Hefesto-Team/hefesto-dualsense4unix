from __future__ import annotations

import subprocess
from collections.abc import Sequence


def systemctl_do_usuario(
    args: Sequence[str], *, prazo: float, captura: bool = True, check: bool = False
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["systemctl", "--user", *args],
        capture_output=captura,
        text=True,
        check=check,
        timeout=prazo,
    )


__all__ = ["systemctl_do_usuario"]
