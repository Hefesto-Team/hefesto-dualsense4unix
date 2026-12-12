from __future__ import annotations

import pytest

from hefesto_dualsense4unix.integrations import cura_por_estrada as cpe

CAIXAS = (
    ("lutris", "Lutris", ("net.lutris.Lutris",)),
    ("retroarch", "RetroArch", ("org.libretro.RetroArch",)),
    ("dolphin", "Dolphin", ("org.DolphinEmu.dolphin-emu",)),
    ("mgba", "mGBA", ("io.mgba.mGBA",)),
)


def ligar(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cpe, "_extensoes_com_caixa", lambda: CAIXAS)
