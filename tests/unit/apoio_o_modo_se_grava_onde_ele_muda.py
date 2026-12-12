from __future__ import annotations

import asyncio
from collections.abc import Coroutine
from typing import Any


from hefesto_dualsense4unix.daemon.ipc_server import _o_perfil_em_dia
from hefesto_dualsense4unix.integrations import virtual_pad as vp


P1 = "aabbcc000001"


class _Vpad:
    def __init__(self, mascara: str, identity: str | None, caminho: str | None) -> None:
        self.flavor = mascara
        self.identity = identity
        self.backend = "uhid" if vp.quer_uhid(caminho, mascara) else "uinput"
        vp._pendurar_o_caminho(self, vp.caminho_resolvido(caminho, mascara))
        self.parado = False

    def stop(self) -> None:
        self.parado = True


def _pelo_ipc(pedido: Coroutine[Any, Any, dict[str, Any]]) -> dict[str, Any]:
    async def corpo() -> dict[str, Any]:
        resposta = await pedido
        await _o_perfil_em_dia()
        return resposta

    return asyncio.run(corpo())


