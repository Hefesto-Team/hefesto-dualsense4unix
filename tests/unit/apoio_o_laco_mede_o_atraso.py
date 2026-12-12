from __future__ import annotations

import asyncio
from pathlib import Path
from types import MethodType, SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.core.evdev_reader import EvdevReader
from hefesto_dualsense4unix.daemon import lifecycle as lc
from hefesto_dualsense4unix.daemon.lifecycle import Daemon
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems import coop as co
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.daemon.subsystems import vigia_do_laco as vl

JANELA = 40
_UNIQ = {n: f"02:fe:00:00:00:0{n}" for n in (1, 2, 3, 4)}


class _Pad:
    def __init__(self) -> None:
        self.chegadas = 0

    def forward_analog(self, **_kw: int) -> None: ...

    def forward_buttons(self, pressed: frozenset[str]) -> None:
        if pressed:
            self.chegadas += 1


class _Laco:
    def __init__(
        self, transportes: tuple[str, ...], *, primario_de_pe: bool = True, posicoes: Any = None,
    ) -> None:
        estado = ControllerState(
            battery_pct=80, l2_raw=0, r2_raw=0, connected=True, transport=transportes[0]
        )
        self.config = SimpleNamespace(poll_hz=60)

        def read_state() -> ControllerState:
            return estado

        self.controller: Any = SimpleNamespace(
            is_connected=lambda: primario_de_pe, read_state=read_state
        )
        self.store = StateStore()
        self.bus = SimpleNamespace(publish=lambda *_a, **_k: None)
        self._stop_event: asyncio.Event | None = None
        self._input_ready_at = 0.0
        self._external_tick_task: Any = None
        self._steam_jogo_task: Any = None
        self._game_signal_task: Any = None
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
        self._executor = vl.PoolQueDizQuem(max_workers=2)
        self._tick_executor: Any = None
        gerente = co.CoopManager.__new__(co.CoopManager)
        gerente._players = {}
        gerente._daemon = self  # type: ignore[assignment]
        self.pads = {n: _Pad() for n in (posicoes or (2, 3, 4))}
        self.leitores = {n: EvdevReader(device_path=Path(f"/nao/existe/{n}")) for n in self.pads}
        for n, pad in self.pads.items():
            gerente._players[_UNIQ[n]] = co._SecondaryPlayer(
                identity=_UNIQ[n], evdev_path=f"/dev/input/event-do-p{n}",
                reader=self.leitores[n], player_index=n, vpad=pad,  # type: ignore[arg-type]
            )
        self._coop_manager = gerente
        self._poll_loop = Daemon._poll_loop.__get__(self)
        self._run_blocking = MethodType(Daemon._run_blocking, self)
        self._run_tick_blocking = MethodType(Daemon._run_tick_blocking, self)
        self._restantes = JANELA

    def _is_stopping(self) -> bool:
        self._restantes -= 1
        return self._restantes < 0

    def _evdev_buttons_once(self) -> frozenset[str]:
        return frozenset()

    def _sync_identity_registry(self) -> None: ...
    def _seguir_a_carta(self) -> None: ...
    def aplicar_gamepad_para_multiplos_controles(self) -> None: ...
    def _amostrar_bateria(self, _agora: float) -> None: ...
    def _schedule_external_tick(self) -> None: ...
    def _schedule_steam_jogo_tick(self) -> None: ...
    def _reconciliar_exposicao_do_modo_nativo(self, **_k: object) -> None: ...
    def _drenar_modo_pendente(self) -> None: ...
    async def _sync_game_signal(self) -> None: ...
    def _reassert_rumble(self, _agora: float) -> None: ...
    def _jogo_no_controle_do_desktop(self) -> None:
        return None

    def seguir_o_foco_no_toque(self) -> bool:
        return False

    def seguir_o_foco_na_supressao(self) -> str:
        return lc.SEGUIU_SEM_OPINIAO

    def _calar_emulacao_de_desktop(self, *_a: Any) -> None: ...
    def _liberar_emulacao_de_desktop(self, *_a: Any) -> None: ...
    def _dispatch_gamepad_emulation(self, *_a: Any) -> None: ...
    def _prime_keyboard_emulation(self, *_a: Any) -> None: ...
    def _dispatch_keyboard_emulation(self, *_a: Any) -> None: ...
    def _dispatch_mouse_emulation(self, *_a: Any) -> None: ...

    async def rodar(self) -> None:
        self._stop_event = asyncio.Event()
        try:
            await self._poll_loop()
        finally:
            self._executor.shutdown(wait=True)
            if self._tick_executor is not None:
                self._tick_executor.shutdown(wait=True)

    def contadores(self) -> dict[str, int]:
        return self.store.snapshot().counters


@pytest.fixture(autouse=True)
def _o_laco_sem_a_maquina(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(co.CoopManager, "sync", lambda self: None)
    monkeypatch.setattr(co.CoopManager, "_recolher_os_cedidos", lambda self: None)
    monkeypatch.setattr(co.CoopManager, "_promote_pending", lambda self: None)
    monkeypatch.setattr(lc, "reconciliar_as_mascaras", lambda daemon: None)
    monkeypatch.setattr(gp, "_reconciliar_launch", lambda d: None)
    monkeypatch.setattr(gp, "_avisar_troca_de_modo", lambda d: None)
    monkeypatch.setattr(lc, "INPUT_GRACE_SEC", 0.0)
    monkeypatch.setattr(lc, "JANELA_DO_MEDIDOR_DO_TIQUE", JANELA)
    monkeypatch.setattr(lc, "RELOGIOS_LENTOS", ())


