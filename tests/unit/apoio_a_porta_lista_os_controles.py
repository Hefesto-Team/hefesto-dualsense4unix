from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.mods.porta import (
    Apelidos,
    Porta,
)
from tests.unit import apoio_as_modificacoes_rodam_fora_do_daemon as _base

_Cliente, curto = _base._Cliente, _base.curto
UM, DOIS = "aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02"
LER_CONEXAO = "ler:conexao"
CHAVE = b"chave-de-teste"


def apelido(uniq: str, mod_id: str = "pareado") -> str:
    return Apelidos(CHAVE).de(mod_id, uniq)


async def _nada(_metodo: str, _pedido: dict[str, Any]) -> Any:
    return {"status": "ok"}


def _pedir_a_lista(curto: Path, permissoes: list[str], controles: Any = None) -> dict[str, Any]:
    async def corrida() -> dict[str, Any]:
        porta = Porta(curto / "mods.sock", EventBus(), escritor=_nada,
                      o_jogo_escreve=lambda uniq, canal: False, uniq_do_posto=lambda: UM,
                      controles=controles, apelidos=Apelidos(CHAVE))
        await porta.iniciar()
        porta.registrar("ficha", "pareado", os.getpid(), permissoes)
        cliente = _Cliente(curto / "mods.sock")
        try:
            await asyncio.to_thread(cliente.pedir, "mod.ola", {"ficha": "ficha"})
            return await asyncio.to_thread(cliente.pedir, "controles.lista", {})
        finally:
            cliente.fechar()
            await porta.parar()

    return asyncio.run(corrida())


