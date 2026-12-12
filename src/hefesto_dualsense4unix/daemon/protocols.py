from __future__ import annotations

import asyncio
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING, Any, Literal, Protocol, TypeVar

if TYPE_CHECKING:
    from hefesto_dualsense4unix.core.controller import ControllerState, IController
    from hefesto_dualsense4unix.core.events import EventBus
    from hefesto_dualsense4unix.daemon.lifecycle import DaemonConfig
    from hefesto_dualsense4unix.daemon.state_store import StateStore

_T = TypeVar("_T")

PortaQueGrava = Literal["ipc", "controle"]

GravaOModo = Literal[False, "ipc", "controle"]


class DaemonProtocol(Protocol):
    controller: IController
    bus: EventBus
    store: StateStore
    config: DaemonConfig

    _stop_event: asyncio.Event | None
    _executor: ThreadPoolExecutor | None
    _executor_de_fundo: ThreadPoolExecutor | None
    _external_executor: ThreadPoolExecutor | None
    _tick_executor: ThreadPoolExecutor | None
    _tasks: list[asyncio.Task[Any]]
    _reconnect_task: asyncio.Task[Any] | None

    _ipc_server: Any
    _udp_server: Any
    _autoswitch: Any
    _mouse_device: Any
    _keyboard_device: Any
    _gamepad_device: Any
    _motion_reader: Any
    _hidraw_broker_client: Any
    _hidraw_broker_executor: Any
    _coop_manager: Any
    _hotkey_manager: Any
    _plugins_subsystem: Any
    _servidor_dsu: Any
    _tarefa_dsu: Any

    _last_state: ControllerState | None
    _last_auto_mult: float
    _last_auto_change_at: float
    _input_ready_at: float
    _last_rebackend_ts: float
    _paused: bool
    _emulation_suppressed: bool
    _suppress_manual_ts: float
    _suppress_from_profile: bool
    _failed_subsystems: dict[str, str]
    _bt_mic_subsystem: Any
    _registro_de_gatilhos: Any
    _sentinela_de_escritor_cru: Any
    _cartorio_do_nascimento: Any
    _vigia_do_sequestro: Any
    _launch_armed_for: tuple[int, int] | None
    _pad_travado_pelo_lancamento: tuple[int, float] | None
    roupa_do_pad: int | None

    _osk_controller: Any
    _touchpad_reader: Any
    _cursor_do_toque: Any

    async def _run_blocking(self, fn: Callable[..., _T], *args: Any) -> _T:
        ...

    async def _run_fundo(self, fn: Callable[..., _T], *args: Any) -> _T:
        ...

    def _is_stopping(self) -> bool:
        ...

    def _arm_input_grace(self) -> None:
        ...

    def stop(self) -> None:
        ...

    def pause(self) -> None:
        ...

    def resume(self) -> None:
        ...

    def is_paused(self) -> bool:
        ...

    def reload_config(self, new_config: DaemonConfig) -> None:
        ...

    def set_mouse_emulation(
        self,
        enabled: bool,
        speed: int | None = None,
        scroll_speed: int | None = None,
        *,
        origin: Literal["manual", "profile"],
    ) -> bool:
        ...

    def set_mouse_speed(
        self,
        speed: int | None = None,
        scroll_speed: int | None = None,
    ) -> bool:
        ...

    def set_keyboard_emulation(self, enabled: bool, *, persist: bool = True) -> bool:
        ...

    def set_gamepad_emulation(
        self,
        enabled: bool,
        flavor: str | None = None,
        *,
        origin: Literal["manual", "profile"],
        caminho: str | None = None,
        caminho_e_escolha: bool = True,
        grava_o_modo: GravaOModo = False,
    ) -> bool:
        ...

    def set_coop_enabled(
        self, enabled: bool, *, origin: Literal["manual", "profile"]
    ) -> bool:
        ...

    def set_emulation_suppressed(self, value: bool | None = None, *, motor: bool = False) -> bool:
        ...

    def apply_profile_suppression(
        self, desired: bool, *, profile: Any | None = None, origin: str = "autoswitch"
    ) -> str:
        ...

    def aplicar_o_arranjo_do_desktop(
        self,
        *,
        origin: str = "manual",
        grava_o_modo: GravaOModo = False,
        arranjo: str | None = None,
    ) -> dict[str, str]:
        ...

    def definir_o_status_da_navegacao(
        self,
        ligado: bool,
        *,
        origin: Literal["manual", "profile"],
        grava: GravaOModo = False,
    ) -> dict[str, Any]:
        ...

    def definir_a_navegacao_interna(
        self,
        *,
        ligada: bool | None = None,
        tipo: str | None = None,
        interna: bool | None = None,
        uso_geral: bool | None = None,
        origin: Literal["manual", "profile"] = "manual",
    ) -> dict[str, Any]:
        ...

    def definir_o_big_picture(
        self,
        ligado: bool,
        *,
        na_steam: str | None = None,
        origin: Literal["manual", "profile"] = "manual",
    ) -> dict[str, Any]:
        ...

    def is_native_mode(self) -> bool:
        ...

    def set_native_mode(
        self,
        enabled: bool,
        *,
        reapply: bool = True,
        origin: Literal["manual", "profile", "exclusão"],
        grava_o_modo: GravaOModo = False,
    ) -> bool:
        ...

    def apply_profile_mouse(
        self,
        enabled: bool,
        speed: int | None,
        scroll_speed: int | None,
        *,
        origin: str = "autoswitch",
        profile: Any | None = None,
    ) -> str:
        ...

    def apply_profile_mode(
        self, mode: Any | None, *, profile: Any | None = None, origin: str = "autoswitch"
    ) -> str:
        ...

    def apply_profile_speaker(
        self,
        volume: int,
        muted: bool = False,
        *,
        uniq: str | None = None,
        origin: str = "autoswitch",
        rota: int | None = None,
    ) -> str:
        ...

    def escolher_o_modo_unico(self, modo: object, *, porta: PortaQueGrava) -> str:
        ...


__all__ = ["DaemonProtocol", "GravaOModo", "PortaQueGrava"]
