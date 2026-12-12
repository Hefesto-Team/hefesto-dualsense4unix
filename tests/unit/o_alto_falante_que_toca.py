from __future__ import annotations

from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import alto_falante_bt as af


def todo_alto_falante_toca(monkeypatch: pytest.MonkeyPatch) -> None:
    def _toca(nome: Any, *_a: Any, **_k: Any) -> bool:
        return str(nome or "").startswith(af.PREFIXO_SINK_DO_SOM)

    monkeypatch.setattr(af, "sink_esta_tocando", _toca)
