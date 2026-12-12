from __future__ import annotations

import pathlib
import sys
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core.events import EventBus

RAIZ = pathlib.Path(__file__).resolve().parents[2]
INTERFACE = RAIZ / "src" / "hefesto_dualsense4unix" / "interface"
MAC_1, MAC_2 = "aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02"


def _daemon(appid: int | None, bus: EventBus, *, dois: bool = True) -> SimpleNamespace:
    jogadores = {MAC_2: SimpleNamespace(reader=None, vpad=None, motion_reader=None)} if dois else {}
    numeros = {MAC_1: 1, MAC_2: 2}
    return SimpleNamespace(
        bus=bus, appid_em_cena=appid, controller=SimpleNamespace(primary_uniq=MAC_1),
        _coop_manager=SimpleNamespace(_players=jogadores),
        identity_registry=SimpleNamespace(
            numero_da_lampada=lambda uniq, assign=True: numeros[uniq]),
    )


def _tudo(fila: Any) -> list[dict[str, Any]]:
    saida = []
    while not fila.empty():
        saida.append(fila.get_nowait())
    return saida


def _store(nome: str | None) -> SimpleNamespace:
    return SimpleNamespace(active_profile=nome)


@pytest.fixture
def lar(tmp_path, monkeypatch):
    from hefesto_dualsense4unix.mods.instalador import Lugares

    lg = Lugares(codigo=tmp_path / "codigo", dados=tmp_path / "dados",
                 registro=tmp_path / "config" / "mods.json",
                 estado=tmp_path / "run" / "mods-estado.json")
    monkeypatch.setattr(Lugares, "do_xdg", classmethod(lambda cls: lg))
    a07 = _a07()
    monkeypatch.setattr(a07.VIGIA, "_disparar", lambda: None)
    a07.REGISTRO.esquecer()
    a07._MEXIDA.limpar()
    yield lg
    a07.REGISTRO.esquecer()
    a07._MEXIDA.limpar()


@pytest.fixture
def ctx():
    sys.path.insert(0, str(INTERFACE))
    import pacotes

    return pacotes.Contexto(state={}, mesa=[], conectados=[], estados={})


def _a07():
    sys.path.insert(0, str(INTERFACE))
    from hefesto_dualsense4unix.interface.pacotes import a07_lancadores

    return a07_lancadores


class _Ponte:
    def escolher_arquivo(self, titulo: str, padrao: str = "", sugestao: str = "") -> str | None:
        return None


