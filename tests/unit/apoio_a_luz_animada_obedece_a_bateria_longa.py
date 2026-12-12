from __future__ import annotations

import pathlib
import sys
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.subsystems import luz_animada as luz
from hefesto_dualsense4unix.profiles import schema
from hefesto_dualsense4unix.profiles.schema import (
    LedsConfig,
    MatchAny,
    Profile,
)

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))

JOGADORES = [f"aa:bb:cc:00:00:0{n}" for n in range(1, 5)]
EFEITO = "piscar;FF0000;4"


def _perfil(efeito: str | None = EFEITO) -> Profile:
    return Profile(name="regua", match=MatchAny(), leds=LedsConfig(efeito=efeito))


def _declaracao(mesa: bool = False, controles: tuple[str, ...] = ()) -> Any:
    return SimpleNamespace(
        orcamento=SimpleNamespace(teto="economia" if mesa else None),
        controles={u.replace(":", ""): SimpleNamespace(economia=True) for u in controles},
    )


@pytest.fixture
def economia() -> Iterator[Any]:
    atual = {"declaracao": _declaracao()}
    schema.registrar_declaracao_da_mesa(lambda: atual["declaracao"])
    try:
        yield atual
    finally:
        schema.registrar_declaracao_da_mesa(None)


class _Barra:
    def __init__(self) -> None:
        self.escritos: list[tuple[str, tuple[int, int, int]]] = []
        self.soltos: list[str] = []

    def laco(self) -> luz.LuzAnimada:
        return luz.LuzAnimada(lambda u, c: self.escritos.append((u, c)), self.soltos.append)


def _daemon(repinturas: list[int]) -> Any:
    pad = SimpleNamespace(backend="uhid", visto_ha_s={}, game_open=False)

    class _Controller:
        primary_uniq = JOGADORES[0]

        @property
        def repinturas_da_luz(self) -> int:
            return repinturas[0]

    return SimpleNamespace(
        controller=_Controller(), _last_state=None, _gamepad_device=pad,
        display_authority="unknown", _coop_manager=None,
        store=SimpleNamespace(active_profile="regua"))


def _passo(monkeypatch: pytest.MonkeyPatch, repinturas: list[int] | None = None,
           efeito: str = EFEITO) -> tuple[luz.Passo, _Barra]:
    barra = _Barra()
    monkeypatch.setattr(luz, "perfil_ativo", lambda _d: _perfil(efeito))
    return luz.Passo(_daemon(repinturas or [0]), barra.laco()), barra


