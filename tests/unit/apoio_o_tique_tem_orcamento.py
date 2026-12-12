from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from types import MethodType, SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.daemon import lifecycle as lc
from hefesto_dualsense4unix.daemon.lifecycle import Daemon
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems import coop as co
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.daemon.subsystems.game_signal import GameSignal


@pytest.fixture(autouse=True)
def _o_laco_sem_a_maquina(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(co.CoopManager, "sync", lambda self: None)
    monkeypatch.setattr(co.CoopManager, "_recolher_os_cedidos", lambda self: None)
    monkeypatch.setattr(co.CoopManager, "_promote_pending", lambda self: None)
    monkeypatch.setattr(lc, "reconciliar_as_mascaras", lambda daemon: None)
    monkeypatch.setattr(gp, "_reconciliar_launch", lambda d: None)
    monkeypatch.setattr(gp, "_avisar_troca_de_modo", lambda d: None)
    monkeypatch.setattr(lc, "INPUT_GRACE_SEC", 0.0)


class _Pad:
    def forward_analog(self, **_kw: int) -> None: ...
    def forward_buttons(self, _pressed: frozenset[str]) -> None: ...


class _DaemonDeLaco:
    def __init__(self, *, gather_s: float = 0.0, tiques: int = 40, poll_hz: int = 60) -> None:
        estado = ControllerState(
            battery_pct=80, l2_raw=0, r2_raw=0, connected=True, transport="usb"
        )
        self.config = SimpleNamespace(poll_hz=poll_hz)
        self.controller: Any = SimpleNamespace(
            is_connected=lambda: True, read_state=lambda: estado
        )
        self.store = StateStore()
        self.bus = SimpleNamespace(publish=lambda *_a, **_k: None)
        self._stop_event: asyncio.Event | None = None
        self._input_ready_at = 0.0
        self._external_tick_task: Any = None
        self._steam_jogo_task: Any = None
        self._game_signal_task: Any = None
        self._game_signal: Any = GameSignal()
        self._appid_da_evidencia: Any = None
        self._last_state: Any = None
        self._gamepad_device: Any = _Pad()
        self._mouse_device: Any = None
        self._cursor_do_desktop: Any = None
        self._toque_do_computador = False
        self._keyboard_device: Any = None
        self._touchpad_reader: Any = None
        self._hotkey_manager: Any = None
        self._plugins_subsystem: Any = None
        self._paused = False
        self._native_mode = False
        self._emulation_suppressed = False
        self._emu_calada_motivo: Any = None
        self._executor = ThreadPoolExecutor(max_workers=2)
        self._tick_executor: Any = None
        self._coop_manager = co.CoopManager.__new__(co.CoopManager)
        self._coop_manager._players = {}
        self._coop_manager._daemon = self  # type: ignore[assignment]
        self._poll_loop = Daemon._poll_loop.__get__(self)
        self._run_blocking = MethodType(Daemon._run_blocking, self)
        self._run_tick_blocking = MethodType(Daemon._run_tick_blocking, self)
        self._sync_game_signal = MethodType(Daemon._sync_game_signal, self)
        self._evdev_buttons_once: Callable[[], frozenset[str]] = frozenset
        self._restantes = tiques
        self._gather_s = gather_s
        self.inicio_do_tique = 0.0
        self.numero_do_tique = 0
        self.atrasos_da_entrada: list[tuple[int, float]] = []
        self.despachos: dict[int, float] = {}
        self.tiques_do_gather: set[int] = set()

    def _is_stopping(self) -> bool:
        self.inicio_do_tique = time.perf_counter()
        self.numero_do_tique += 1
        self._restantes -= 1
        return self._restantes < 0

    def _dispatch_gamepad_emulation(self, *_a: Any) -> None:
        agora = time.perf_counter()
        self.atrasos_da_entrada.append((self.numero_do_tique, agora - self.inicio_do_tique))
        self.despachos[self.numero_do_tique] = agora

    def _gather_game_signal_inputs(self) -> dict[str, Any]:
        self.tiques_do_gather.add(self.numero_do_tique)
        time.sleep(self._gather_s)
        return {
            "window_healthy": True,
            "window_class_current": None,
            "window_seen_age": None,
            "profile_rule_match": False,
            "marker": None,
            "marker_pid_alive": False,
            "marker_pid": None,
            "exit_marker": None,
            "exit_pid": None,
            "appid_de_jogo_vivo": None,
            "session_open": False,
            "now": time.time(),
        }

    def _sync_identity_registry(self) -> None: ...
    def _seguir_a_carta(self) -> None: ...
    def aplicar_gamepad_para_multiplos_controles(self) -> None: ...
    def _amostrar_bateria(self, _agora: float) -> None: ...
    def _schedule_external_tick(self) -> None: ...
    def _schedule_steam_jogo_tick(self) -> None: ...
    def _reconciliar_exposicao_do_modo_nativo(self, **_k: object) -> None: ...
    def _drenar_modo_pendente(self) -> None: ...
    def _reassert_rumble(self, _agora: float) -> None: ...
    def _jogo_no_controle_do_desktop(self) -> None:
        return None

    def seguir_o_foco_no_toque(self) -> bool:
        return False

    def seguir_o_foco_na_supressao(self) -> str:
        return lc.SEGUIU_SEM_OPINIAO

    def _calar_emulacao_de_desktop(self, *_a: Any) -> None: ...
    def _liberar_emulacao_de_desktop(self, *_a: Any) -> None: ...
    def _prime_keyboard_emulation(self, *_a: Any) -> None: ...
    def _dispatch_keyboard_emulation(self, *_a: Any) -> None: ...
    def _dispatch_mouse_emulation(self, *_a: Any) -> None: ...

    async def rodar(self) -> None:
        self._stop_event = asyncio.Event()
        try:
            await self._poll_loop()
            tarefa = getattr(self, "_game_signal_task", None)
            if tarefa is not None:
                await asyncio.gather(tarefa, return_exceptions=True)
        finally:
            self._executor.shutdown(wait=True)
            if self._tick_executor is not None:
                self._tick_executor.shutdown(wait=True)


