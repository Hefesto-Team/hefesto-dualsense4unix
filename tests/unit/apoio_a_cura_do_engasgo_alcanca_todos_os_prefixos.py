from __future__ import annotations

from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import camadas_vulkan as cv

RAIZ = Path(__file__).resolve().parents[2]

_CABECALHO = "WINE REGISTRY Version 2\n;; All keys relative to REGISTRY\\\\Machine\n\n"


def _registro(*camadas: tuple[str, str]) -> str:
    linhas = [
        _CABECALHO,
        "[Software\\\\Khronos\\\\Vulkan\\\\Drivers] 1774238072",
        '"C:\\\\windows\\\\system32\\\\winevulkan.json"=dword:00000000',
        "",
        "[Software\\\\Khronos\\\\Vulkan\\\\ImplicitLayers] 1783894861",
    ]
    for caminho, valor in camadas:
        linhas.append(f'"{cv._escapar(caminho)}"=dword:{valor}')
    linhas.append("")
    return "\n".join(linhas)


def _monta_biblioteca(base: Path, appids: dict[str, str]) -> Path:
    steamapps = base / "steamapps"
    for appid, texto in appids.items():
        pfx = steamapps / "compatdata" / appid / "pfx"
        pfx.mkdir(parents=True)
        (pfx / "system.reg").write_text(texto, encoding="utf-8")
    return steamapps


EPIC = r"C:\Program Files (x86)\Epic Games\EOSOverlayVkLayer-Win64.json"
MANGO = r"C:\windows\system32\VkLayer_MANGOHUD_x86_64.json"


@pytest.fixture()
def casa(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    outro_disco = tmp_path / "OutroDisco" / "SteamLibrary"
    padrao = home / ".steam" / "steam"
    _monta_biblioteca(
        padrao,
        {
            "111": _registro(),
            "222": _registro((EPIC, "00000000")),
        },
    )
    _monta_biblioteca(outro_disco, {"333": _registro((MANGO, "00000000"))})
    escapado = str(outro_disco).replace("\\", "\\\\")
    (padrao / "steamapps" / "libraryfolders.vdf").write_text(
        f'"libraryfolders"\n{{\n\t"0"\n\t{{\n\t\t"path"\t\t"{escapado}"\n\t}}\n}}\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    return home


def _path_sem_game_mode(base: Path) -> str:
    mudos = base / "game-mode-mudo"
    mudos.mkdir(exist_ok=True)
    for nome in ("system76-power", "busctl", "dbus-send"):
        falso = mudos / nome
        falso.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        falso.chmod(0o755)
    return f"{mudos}:/usr/bin:/bin"


