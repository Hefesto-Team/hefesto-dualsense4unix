from __future__ import annotations

from dataclasses import dataclass

from hefesto_dualsense4unix.integrations.fontes_de_captura import (  # noqa: F401
    MARCADORES_DUALSENSE as _MARCADORES_DUALSENSE,
)
from hefesto_dualsense4unix.integrations.fontes_de_captura import (  # noqa: F401
    MIN_HEX_SUFIXO_BT as _MIN_HEX_SUFIXO_BT,
)
from hefesto_dualsense4unix.integrations.fontes_de_captura import (  # noqa: F401
    PREFIXO_SOURCE_PONTE_BT as _PREFIXO_SOURCE_PONTE_BT,
)
from hefesto_dualsense4unix.integrations.fontes_de_captura import (
    escolher_fonte,
    escolher_sink,
    fontes_dualsense,
    sinks_dualsense,
    sufixo_da_ponte_bt,
)
from hefesto_dualsense4unix.integrations.fontes_de_captura import (  # noqa: F401
    so_hex as _so_hex,
)
from hefesto_dualsense4unix.integrations.porta_do_som import muted_de_saida


@dataclass(frozen=True)
class LeituraMic:

    nivel: float | None = 0.0
    muted: bool | None = None
    fonte: str = ""
    saida_muda: bool | None = None
    sink: str = ""


__all__ = [
    "LeituraMic",
    "escolher_fonte",
    "escolher_sink",
    "fontes_dualsense",
    "muted_de_saida",
    "sinks_dualsense",
    "sufixo_da_ponte_bt",
]
