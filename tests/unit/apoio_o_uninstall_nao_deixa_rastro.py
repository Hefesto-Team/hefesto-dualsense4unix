from __future__ import annotations

from pathlib import Path

import pytest



@pytest.fixture(autouse=True)
def _as_extensoes_de_caixa_ligadas(monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.unit.as_caixas_das_extensoes import ligar

    ligar(monkeypatch)

SISTEMA = "/usr/local/bin:/usr/bin:/bin"


AMBIENTE_EMULADO = (
    "# Materializado pelo daemon do Hefesto\n"
    "PROTON_DISABLE_HIDRAW=0x054C/0x0CE6\n"
    "SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6,0x28de/0x11ff\n"
    "__GL_SHADER_DISK_CACHE=1\n__GL_SHADER_DISK_CACHE_SKIP_CLEANUP=1\n"
    "SDL_GAMECONTROLLER_USE_BUTTON_LABELS=0\nSDL_ACCELEROMETER_AS_JOYSTICK=0\n"
)


def _ambiente(pasta: Path, corpo: str = AMBIENTE_EMULADO) -> Path:
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "default.env").write_text(corpo, encoding="utf-8")
    return pasta


_SO_A_BIBLIOTECA_PADRAO = (
    "import os, runpy, sys\n"
    "class _Recusa:\n"
    "    def find_spec(self, nome, path=None, target=None):\n"
    "        topo = nome.partition('.')[0]\n"
    "        if (topo in sys.stdlib_module_names or topo.startswith('_')\n"
    "                or topo == 'hefesto_dualsense4unix'):\n"
    "            return None\n"
    "        raise ImportError(f'fora da biblioteca padrão: {nome}')\n"
    "sys.meta_path.insert(0, _Recusa())\n"
    "script = sys.argv[1]\n"
    "sys.argv = sys.argv[1:]\n"
    "sys.path.insert(0, os.path.dirname(script))\n"
    "runpy.run_path(script, run_name='__main__')\n"
)


