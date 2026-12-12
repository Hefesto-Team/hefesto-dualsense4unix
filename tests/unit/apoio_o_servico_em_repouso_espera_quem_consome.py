from __future__ import annotations

import asyncio
import contextlib
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
from tests.unit.apoio_a_luz_animada_obedece_a_bateria_longa import (  # noqa: F401
    JOGADORES,
    _Barra,
    _daemon,
    _declaracao,
    _passo,
    _perfil,
    economia,
)

UNIQS = tuple(f"aa:bb:cc:00:00:{n:02x}" for n in (0x61, 0x62, 0x63, 0x64))
EXT = tv.PREFIXO_DA_EXTENSAO + "imersao"


class _Cena:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, *, bus: Any = None,
                 volta: Any = None) -> None:
        self.tiques: list[float] = []
        monkeypatch.setattr(
            tv.Passo, "tique_do_laco", lambda _p, agora: self.tiques.append(agora) or 0)
        self.parar = asyncio.Event()
        self.daemon = SimpleNamespace(_is_stopping=self.parar.is_set, bus=bus)
        self.motor = tv.TatoVivo([])
        self.motor.ouvido = SimpleNamespace(parar=lambda: None)
        self.motor.volta = volta
        self.laco: asyncio.Task[None] | None = None

    def subir(self) -> None:
        self.laco = asyncio.create_task(tv.tato_vivo_loop(self.daemon, self.motor))

    async def descer(self) -> None:
        self.parar.set()
        assert self.laco is not None
        self.laco.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await asyncio.wait_for(self.laco, 3.0)

    async def contar(self, segundos: float) -> int:
        antes = len(self.tiques)
        await asyncio.sleep(segundos)
        return len(self.tiques) - antes


def _correr(roteiro: Any, monkeypatch: pytest.MonkeyPatch, **cena: Any) -> Any:
    async def corrida() -> Any:
        mesa = _Cena(monkeypatch, **cena)
        mesa.subir()
        try:
            return await roteiro(mesa)
        finally:
            await mesa.descer()

    return asyncio.run(corrida())


