from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

INTERFACE = Path("src/hefesto_dualsense4unix/interface")


class CustomBuildHook(BuildHookInterface):  # type: ignore[type-arg]
    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        raiz = Path(self.root)
        do_clone = [] if (raiz / ".git").exists() else ["--so-o-que-falta"]
        subprocess.run([sys.executable, str(raiz / INTERFACE / "gerar.py"), *do_clone], check=True)
