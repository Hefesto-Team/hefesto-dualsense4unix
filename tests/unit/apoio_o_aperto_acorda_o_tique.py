from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from evdev import ecodes

from hefesto_dualsense4unix.core import evdev_reader as er
from hefesto_dualsense4unix.core.evdev_reader import EvdevReader
from hefesto_dualsense4unix.daemon import lifecycle as lc
from hefesto_dualsense4unix.daemon.lifecycle import Daemon
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems import coop as co
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp

_UNIQ = {n: f"aa:bb:cc:00:00:0{n}" for n in (1, 2, 3, 4)}


@dataclass
class _Evento:
    type: int
    code: int
    value: int


class _Pad:
    def __init__(self) -> None:
        self.botoes: list[tuple[float, frozenset[str]]] = []

    def forward_analog(self, **_kw: int) -> None:
        pass

    def forward_buttons(self, pressed: frozenset[str]) -> None:
        self.botoes.append((time.monotonic(), frozenset(pressed)))

    def chegou(self, nome: str) -> float | None:
        return next((em for em, botoes in self.botoes if nome in botoes), None)


def _leitor(n: int) -> EvdevReader:
    return EvdevReader(device_path=Path(f"/nao/existe/event-do-p{n}"))


def _apertar(leitor: EvdevReader, codigo: int, valor: int) -> None:
    leitor._handle_event(_Evento(ecodes.EV_KEY, codigo, valor), ecodes)


def _gerente(leitores: dict[int, EvdevReader], pads: dict[int, _Pad]) -> co.CoopManager:
    gerente = co.CoopManager.__new__(co.CoopManager)
    gerente._players = {}
    for n, leitor in leitores.items():
        gerente._players[_UNIQ[n]] = co._SecondaryPlayer(
            identity=_UNIQ[n],
            evdev_path=f"/dev/input/event-do-p{n}",
            reader=leitor,
            player_index=n,
            vpad=pads[n],  # type: ignore[arg-type]
        )
    return gerente


@pytest.fixture(autouse=True)
def _o_laco_sem_a_maquina(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(co.CoopManager, "sync", lambda self: None)
    monkeypatch.setattr(co.CoopManager, "_recolher_os_cedidos", lambda self: None)
    monkeypatch.setattr(co.CoopManager, "_promote_pending", lambda self: None)
    monkeypatch.setattr(lc, "reconciliar_as_mascaras", lambda daemon: None)
    monkeypatch.setattr(gp, "_reconciliar_launch", lambda d: None)
    monkeypatch.setattr(gp, "_avisar_troca_de_modo", lambda d: None)
    yield
    er.definir_o_despertador(None)


class _LacoForaDaMesa:
    def __init__(self, gerente: co.CoopManager, poll_hz: int) -> None:
        self.config = SimpleNamespace(poll_hz=poll_hz)
        self.controller: Any = SimpleNamespace(is_connected=lambda: False)
        self.store = StateStore()
        self._stop_event: asyncio.Event | None = None
        self._input_ready_at = 0.0
        self._coop_adiantado = False
        self._external_tick_task: Any = None
        self._steam_jogo_task: Any = None
        self._game_signal_task: Any = None
        self._coop_manager = gerente
        gerente._daemon = self
        self._poll_loop = Daemon._poll_loop.__get__(self)

    def _is_stopping(self) -> bool:
        return self._stop_event is not None and self._stop_event.is_set()

    def _sync_identity_registry(self) -> None: ...
    def _seguir_a_carta(self) -> None: ...
    def aplicar_gamepad_para_multiplos_controles(self) -> None: ...
    def _amostrar_bateria(self, _agora: float) -> None: ...
    def _schedule_external_tick(self) -> None: ...
    async def _sync_game_signal(self) -> None: ...
    def _schedule_steam_jogo_tick(self) -> None: ...
    def _reconciliar_exposicao_do_modo_nativo(self, **_k: object) -> None: ...
    def _drenar_modo_pendente(self) -> None: ...

    async def rodar(self, cenario: Callable[[], Awaitable[Any]]) -> Any:
        self._stop_event = asyncio.Event()
        laco = asyncio.create_task(self._poll_loop())
        try:
            return await cenario()
        finally:
            self._stop_event.set()
            await asyncio.wait_for(laco, timeout=3.0)


def _numa_thread(alvo: Callable[[], None]) -> threading.Thread:
    fio = threading.Thread(target=alvo, name="leitor-de-mentira", daemon=True)
    fio.start()
    return fio


