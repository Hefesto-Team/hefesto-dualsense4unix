from __future__ import annotations

import asyncio
import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any


from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
from hefesto_dualsense4unix.mods.porta import (
    Porta,
)
from tests.unit.test_a_porta_ouve_o_jogo_e_o_microfone import _Cliente
from tests.unit.apelidos_de_mentira import ApelidosQueLembram

P = tuple(f"aa:bb:cc:00:00:{i:02x}" for i in range(0x81, 0x85))
EXT = tv.PREFIXO_DA_EXTENSAO + "imersao"


class _Relogio:
    def __init__(self) -> None:
        self.agora = 100.0

    def __call__(self) -> float:
        return self.agora


def _pela_porta(fonte: tv.FonteDeFora, roteiro: Callable[..., Any],
                permissoes: list[str]) -> Any:
    async def corrida() -> Any:
        with tempfile.TemporaryDirectory(prefix="pc") as pasta:
            caminho = Path(pasta) / "mods.sock"

            async def escritor(_m: str, _p: dict[str, Any]) -> Any:
                return {"status": "ok"}

            porta = Porta(caminho, EventBus(), escritor=escritor,
                          o_jogo_escreve=lambda _u, _c: False, uniq_do_posto=lambda: P[0],
                          arbitro=lambda: fonte, apelidos=ApelidosQueLembram())
            await porta.iniciar()
            porta.registrar("ficha", "imersao", os.getpid(), permissoes)
            cliente = _Cliente(caminho)
            try:
                await asyncio.to_thread(cliente.pedir, "mod.ola", {"ficha": "ficha"})

                async def pedir(metodo: str, params: dict[str, Any]) -> dict[str, Any]:
                    return await asyncio.to_thread(cliente.pedir, metodo, params)

                return await roteiro(pedir)
            finally:
                cliente.fechar()
                await porta.parar()

    return asyncio.run(corrida())


