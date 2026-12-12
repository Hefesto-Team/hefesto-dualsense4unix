from __future__ import annotations

import asyncio
import contextlib
import sys
import types
from typing import Any

import pytest

from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.daemon.subsystems import luz_do_mic as mod

UM = "aabbcc0000f1"
OUTRO = "aabbcc0000f2"


class _Controle:
    def __init__(
        self,
        *,
        uniqs: list[str],
        mudo: dict[str, bool | None] | None = None,
        bateria: dict[str, int] | None = None,
    ) -> None:
        self.uniqs = list(uniqs)
        self.mudo: dict[str, bool | None] = mudo or {}
        self.bateria: dict[str, int] = bateria or {}
        self.conectados: set[str] = set(uniqs)
        self.posse: dict[str, bool | None] = {}
        self.escritas: list[tuple[str | None, int | None]] = []
        self.escritas_na_volta: list[int] = []
        self.escritas_esmagadas: list[Any] = []
        self.mudos_escritos: list[Any] = []
        self.voltas = 0

    def set_microphone_led(self, aceso: bool | int | None, *, uniq: str | None = None) -> bool:
        self.escritas.append((uniq, aceso))
        self.escritas_na_volta.append(self.voltas)
        return True

    def microphone_mute_for(self, uniq: str | None = None) -> bool | None:
        return self.posse.get(uniq if uniq is not None else "")

    def set_mic_led(self, aceso: Any, *, uniq: str | None = None) -> bool:
        self.escritas_esmagadas.append((uniq, aceso))
        return True

    def set_microphone_mute(self, muted: Any, *, uniq: str | None = None) -> bool:
        self.mudos_escritos.append((uniq, muted))
        return True

    def audio_status_for(self, uniq: str | None = None) -> dict[str, bool] | None:
        valor = self.mudo.get(uniq if uniq is not None else "")
        if valor is None:
            return None
        return {"fone_plugado": False, "mic_externo": False, "mic_mudo": valor}

    def describe_controllers(self) -> list[dict[str, object]]:
        self.voltas += 1
        return [
            {
                "index": i,
                "connected": u in self.conectados,
                "transport": "usb",
                "is_primary": i == 0,
                "uniq": u,
                "battery_pct": self.bateria.get(u),
            }
            for i, u in enumerate(self.uniqs)
        ]


class _Daemon:
    def __init__(self, controller: _Controle) -> None:
        self.bus = EventBus()
        self.controller = controller
        self._parando = False
        self._tasks: list[asyncio.Task[Any]] = []
        self.no_executor: list[str] = []

    def _is_stopping(self) -> bool:
        return self._parando

    async def _run_blocking(self, fn: Any, *args: Any) -> Any:
        self.no_executor.append(getattr(fn, "__name__", str(fn)))
        await asyncio.sleep(0)
        return fn(*args)


@pytest.fixture(autouse=True)
def _ensaio(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mod, "REDE_S", 0.001)
    monkeypatch.setattr(mod, "SEM_RETRATO_S", 0.001)
    monkeypatch.setattr(mod, "SEM_RESPOSTA_ATE_SOLTAR_S", 0.05)
    monkeypatch.setattr(mod, "_fontes_para", lambda _uniqs, _mesa: {})
    for caminho in (mod.MODULO_DE_QUEM_OUVE, mod.MODULO_DO_NIVEL):
        monkeypatch.setitem(sys.modules, caminho, types.ModuleType(caminho))


class _MedidorFalso:
    def __init__(self, responder: Any) -> None:
        self._responder = responder
        self.seguidos: list[dict[str, str]] = []
        self.parado = False

    def seguir(self, alvos: Any) -> None:
        self.seguidos.append(dict(alvos))

    def captando(self) -> dict[str, Any]:
        seguidos = list(self.seguidos[-1]) if self.seguidos else []
        return {u: v for u, v in self._responder(seguidos).items() if u in seguidos}

    def parar(self) -> None:
        self.parado = True


async def _rodar(
    daemon: _Daemon, *, voltas: int, entre: Any = None
) -> list[tuple[str | None, int | None]]:
    tarefa = asyncio.create_task(mod.luz_do_mic_loop(daemon))
    controle = daemon.controller
    try:
        while controle.voltas < voltas:
            await asyncio.sleep(0.002)
            if entre is not None:
                entre(controle.voltas)
        em_voo = list(controle.escritas)
    finally:
        tarefa.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await tarefa
    return em_voo


