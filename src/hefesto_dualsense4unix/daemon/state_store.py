from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.daemon.launch_env import steam_appid_from_wm_class
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

MANUAL_PROFILE_LOCK_SEC: float = 30.0

WINDOW_DETECT_BLIND_AFTER_SEC: float = 300.0

TETO_DE_CONTADORES = 1024
CONTADOR_ACIMA_DO_TETO = "contadores.acima_do_teto"


@dataclass(frozen=True)
class StoreSnapshot:
    controller: ControllerState | None
    active_profile: str | None
    last_battery_pct: int | None
    counters: dict[str, int]


class StateStore:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._controller_state: ControllerState | None = None
        self._active_profile: str | None = None
        self.ao_mudar_o_perfil: Callable[[], object] | None = None
        self._last_battery_pct: int | None = None
        self._counters: dict[str, int] = {}
        self._freestyle_ligado: bool = False
        self._manual_profile_lock_until: float = 0.0
        self._native_mode_active: bool = False
        self._native_mode_origin: str | None = None
        self._window_detect_backend: str | None = None
        self._window_detect_healthy: bool = False
        self._window_detect_last_class: str | None = None
        self._window_detect_current_class: str | None = None
        self._window_detect_read_monotonic: float | None = None
        self._game_window_seen_at: float | None = None
        self._window_detect_current_name: str | None = None
        self._window_detect_current_exe: str | None = None
        self._window_detect_last_useful_monotonic: float | None = None
        self._window_detect_reason: str | None = None
        self._udp_trigger_thresholds: dict[str, dict[str, int]] = {}
        self._steam_jogo_appid: int | None = None
        self._steam_jogo_lido: bool = False


    def update_controller_state(self, state: ControllerState) -> None:
        with self._lock:
            self._controller_state = state
            if state.battery_pct != self._last_battery_pct:
                self._last_battery_pct = state.battery_pct

    def clear_controller_state(self) -> None:
        with self._lock:
            self._controller_state = None

    def set_active_profile(self, name: str | None) -> None:
        with self._lock:
            mudou = self._active_profile != name
            self._active_profile = name
            avisar = self.ao_mudar_o_perfil
        if mudou and avisar is not None:
            try:
                avisar()
            except Exception:
                logger.debug("state_store_aviso_do_perfil_falhou", exc_info=True)

    def set_steam_jogo_appid(self, appid: int | None) -> None:
        with self._lock:
            self._steam_jogo_appid = (
                int(appid) if isinstance(appid, int) and not isinstance(appid, bool)
                else None
            )
            self._steam_jogo_lido = True

    def bump(self, counter: str, delta: int = 1) -> int:
        with self._lock:
            if counter not in self._counters and len(self._counters) >= TETO_DE_CONTADORES:
                counter = CONTADOR_ACIMA_DO_TETO
            value = self._counters.get(counter, 0) + delta
            self._counters[counter] = value
            return value


    def set_udp_trigger_threshold(self, uniq: str, side: str, value: int) -> None:
        if side not in ("left", "right"):
            raise ValueError(f"lado de gatilho desconhecido: {side!r}")
        chave = norm_mac(uniq)
        if chave is None:
            raise ValueError(f"limiar sem controle: {uniq!r}")
        with self._lock:
            limiar = self._udp_trigger_thresholds.setdefault(chave, {"left": 0, "right": 0})
            limiar[side] = max(0, min(255, int(value)))

    def clear_udp_trigger_thresholds(self) -> None:
        with self._lock:
            self._udp_trigger_thresholds = {}

    def udp_trigger_threshold_de(self, uniq: str | None) -> tuple[int, int]:
        chave = norm_mac(uniq)
        with self._lock:
            limiar = self._udp_trigger_thresholds.get(chave) if chave else None
            return (0, 0) if limiar is None else (limiar["left"], limiar["right"])

    @property
    def udp_trigger_thresholds_por_controle(self) -> dict[str, tuple[int, int]]:
        with self._lock:
            return {
                mac: (limiar["left"], limiar["right"])
                for mac, limiar in self._udp_trigger_thresholds.items()
            }

    def set_window_detect_backend(self, backend: str | None, healthy: bool) -> None:
        with self._lock:
            self._window_detect_backend = backend
            self._window_detect_healthy = healthy
            self._window_detect_last_class = None
            self._window_detect_current_class = None
            self._window_detect_current_name = None
            self._window_detect_current_exe = None
            self._window_detect_read_monotonic = None
            self._game_window_seen_at = None
            self._window_detect_last_useful_monotonic = None
            self._window_detect_reason = None

    def record_window_detect_read(
        self,
        backend: str | None,
        wm_class: str | None,
        *,
        now: float | None = None,
        reason: str | None = None,
        wm_name: str | None = None,
        exe_basename: str | None = None,
    ) -> None:
        moment = now if now is not None else time.monotonic()
        useful = bool(wm_class) and wm_class != "unknown"
        entra_no_sticky = False
        if useful:
            from hefesto_dualsense4unix.profiles.autoswitch import (
                OWN_GUI_WM_CLASSES,
            )

            entra_no_sticky = str(wm_class).strip().casefold() not in (
                OWN_GUI_WM_CLASSES
            )
        with self._lock:
            self._window_detect_backend = backend
            self._window_detect_current_class = (
                wm_class if isinstance(wm_class, str) else None
            )
            self._window_detect_current_name = (
                wm_name if isinstance(wm_name, str) and wm_name else None
            )
            self._window_detect_current_exe = (
                exe_basename
                if isinstance(exe_basename, str) and exe_basename
                else None
            )
            self._window_detect_read_monotonic = moment
            if useful:
                self._window_detect_healthy = True
                self._window_detect_reason = None
                self._window_detect_last_useful_monotonic = moment
                if entra_no_sticky:
                    self._window_detect_last_class = wm_class
            else:
                self._window_detect_reason = reason
            if steam_appid_from_wm_class(
                wm_class if isinstance(wm_class, str) else None
            ) is not None:
                self._game_window_seen_at = moment


    def mark_manual_profile_lock(self, until: float) -> None:
        with self._lock:
            self._manual_profile_lock_until = until

    def manual_profile_lock_active(self, now: float) -> bool:
        with self._lock:
            return now < self._manual_profile_lock_until


    @property
    def active_profile(self) -> str | None:
        with self._lock:
            return self._active_profile

    @property
    def steam_jogo_appid(self) -> int | None:
        with self._lock:
            return self._steam_jogo_appid

    @property
    def steam_jogo_lido(self) -> bool:
        with self._lock:
            return self._steam_jogo_lido

    @property
    def last_battery_pct(self) -> int | None:
        with self._lock:
            return self._last_battery_pct

    @property
    def freestyle_ligado(self) -> bool:
        with self._lock:
            return self._freestyle_ligado

    def set_freestyle_ligado(self, ligado: bool) -> None:
        with self._lock:
            self._freestyle_ligado = bool(ligado)

    @property
    def native_mode_active(self) -> bool:
        with self._lock:
            return self._native_mode_active

    @property
    def native_mode_origin(self) -> str | None:
        with self._lock:
            return self._native_mode_origin

    def set_native_mode_active(
        self, active: bool, origin: str | None = None
    ) -> None:
        with self._lock:
            self._native_mode_active = bool(active)
            self._native_mode_origin = origin if active else None

    @property
    def window_detect_backend(self) -> str | None:
        with self._lock:
            return self._window_detect_backend

    @property
    def window_detect_healthy(self) -> bool:
        with self._lock:
            return self._window_detect_healthy

    def window_detect_useful_age(self, now: float | None = None) -> float | None:
        with self._lock:
            carimbo = self._window_detect_last_useful_monotonic
        if carimbo is None:
            return None
        momento = now if now is not None else time.monotonic()
        return max(0.0, momento - carimbo)

    def window_detect_seeing(self, now: float | None = None) -> bool:
        idade = self.window_detect_useful_age(now)
        if idade is None:
            return False
        return idade < WINDOW_DETECT_BLIND_AFTER_SEC

    @property
    def window_detect_reason(self) -> str | None:
        with self._lock:
            return self._window_detect_reason

    @property
    def window_detect_last_class(self) -> str | None:
        with self._lock:
            return self._window_detect_last_class

    @property
    def window_detect_current_class(self) -> str | None:
        with self._lock:
            return self._window_detect_current_class

    @property
    def window_detect_current_name(self) -> str | None:
        with self._lock:
            return self._window_detect_current_name

    @property
    def window_detect_current_exe(self) -> str | None:
        with self._lock:
            return self._window_detect_current_exe

    @property
    def game_window_seen_at(self) -> float | None:
        with self._lock:
            return self._game_window_seen_at

    def counter(self, name: str) -> int:
        with self._lock:
            return self._counters.get(name, 0)

    def snapshot(self) -> StoreSnapshot:
        with self._lock:
            return StoreSnapshot(
                controller=self._controller_state,
                active_profile=self._active_profile,
                last_battery_pct=self._last_battery_pct,
                counters=dict(self._counters),
            )


__all__ = [
    "CONTADOR_ACIMA_DO_TETO",
    "MANUAL_PROFILE_LOCK_SEC",
    "TETO_DE_CONTADORES",
    "WINDOW_DETECT_BLIND_AFTER_SEC",
    "StateStore",
    "StoreSnapshot",
]
