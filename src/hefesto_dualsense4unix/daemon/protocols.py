"""Protocols estruturais para o Daemon e seus handlers/subsystems."""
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
    """Superfície pública/privada do Daemon usada por handlers e subsystems."""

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
        """Executa `fn` no executor compartilhado, mantendo a loop GTK livre."""
        ...

    async def _run_fundo(self, fn: Callable[..., _T], *args: Any) -> _T:
        """Executa `fn` no pool `hefesto-fundo` das sondas, que a entrada nunca espera."""
        ...

    def _is_stopping(self) -> bool:
        """True se `stop()` já foi chamado e a shutdown está em andamento."""
        ...

    def _arm_input_grace(self) -> None:
        """Rearma o settling/grace pós-conexão (BUG-DAEMON-CONNECT-GHOST-INPUT-01)."""
        ...

    def stop(self) -> None:
        """Sinaliza o stop_event para encerrar `run()` graciosamente."""
        ...

    def pause(self) -> None:
        """Pausa o despacho de input em runtime (FEAT-DAEMON-PAUSE-RESUME-01)."""
        ...

    def resume(self) -> None:
        """Retoma o despacho de input em runtime."""
        ...

    def is_paused(self) -> bool:
        """True se o despacho de input está pausado."""
        ...

    def reload_config(self, new_config: DaemonConfig) -> None:
        """Substitui a config em runtime (usado pelo IPC `daemon.set_config`)."""
        ...

    def set_mouse_emulation(
        self,
        enabled: bool,
        speed: int | None = None,
        scroll_speed: int | None = None,
        *,
        origin: Literal["manual", "profile"],
    ) -> bool:
        """Liga/desliga emulação de mouse e ajusta velocidades."""
        ...

    def set_mouse_speed(
        self,
        speed: int | None = None,
        scroll_speed: int | None = None,
    ) -> bool:
        """Ajusta velocidades SEM ligar/desligar a emulação (BUG-MOUSE-GUI-SYNC-01)."""
        ...

    def set_keyboard_emulation(self, enabled: bool, *, persist: bool = True) -> bool:
        """Liga/desliga a emulação de TECLADO (EMULACAO-NO-JOGO-01).

        Desligar destrói o device virtual (o gate do poll loop fecha por
        consequência) e persiste a escolha em `keyboard_emulation.flag`, salvo
        `persist=False` (restore de boot / testes). Retorna o estado efetivo.
        """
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
        """Liga/desliga o gamepad virtual e define a máscara (FEAT-DSX-GAMEPAD-FLAVOR-01)."""
        ...

    def set_coop_enabled(
        self, enabled: bool, *, origin: Literal["manual", "profile"]
    ) -> bool:
        """Liga/desliga o co-op local (FEAT-DSX-COOP-LOCAL-01)."""
        ...

    def set_emulation_suppressed(self, value: bool | None = None, *, motor: bool = False) -> bool:
        """Alterna/define a supressão da emulação mouse/teclado (modo jogo)."""
        ...

    def apply_profile_suppression(
        self, desired: bool, *, profile: Any | None = None, origin: str = "autoswitch"
    ) -> str:
        """Aplica `suppress_desktop_emulation` de um perfil (FEAT-POINT-AND-CLICK-01)."""
        ...

    def aplicar_o_arranjo_do_desktop(
        self,
        *,
        origin: str = "manual",
        grava_o_modo: GravaOModo = False,
        arranjo: str | None = None,
    ) -> dict[str, str]:
        """O arranjo do `desktop` (a Navegação ou o Point and click) sobre o PERFIL ATIVO.

        Mouse, `key_bindings`, `button_actions`, `teclado_emulado` e a queda da supressão — as
        cinco coisas que a aba Navegação grava e que o `mouse.emulation.restore` descartava,
        porque ele lê a flag de sessão da máquina e não abre perfil nenhum.

        Entrar na Navegação LIGA o mouse, pelas duas portas (o chip e o PS +
        R3), com as velocidades do perfil (D-2909-A-NAVEGACAO-LIGA-O-MOUSE,
        O-MOUSE-SEGUE-A-NAVEGACAO-01); o socorro `forcar_mouse` saiu com a navegação.

        `grava_o_modo`: a porta da escolha do usuário; o modo `desktop` vai ao perfil ativo depois
        do arranjo, com o `mouse.enabled` que a entrada ligou (O-MODO-SE-GRAVA-ONDE-ELE-MUDA-01).
        `arranjo`: ``navegacao`` ou ``point_and_click``; sem ele, o último guardado na sessão.

        Devolve `seção → estado` no vocabulário de `apply_profile_suppression`.
        Declarado aqui porque o GESTO o chama — o `hotkey.py` fala com o daemon
        por este Protocol, e sem a linha o mypy reprovaria a chamada.
        """
        ...

    def definir_o_status_da_navegacao(
        self,
        ligado: bool,
        *,
        origin: Literal["manual", "profile"],
        grava: GravaOModo = False,
    ) -> dict[str, Any]:
        """O «Status do Modo» da aba Navegação: o mouse, depois o teclado.

        Com `grava`, ``mouse.enabled`` e ``teclado_emulado`` vão ao perfil
        ativo numa gravação só, depois do aparelho
        (O-MOUSE-SEGUE-A-NAVEGACAO-01). O `desktop.status.set` o chama.
        """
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
        """Liga a Interna, troca o tipo ou as pílulas; devolve o bloco ``navegacao``
        (A-NAVEGACAO-INTERNA-E-UM-MODO-QUE-SE-LIGA-EM-QUALQUER-ABA-01).
        O `navegacao.interna.set` o chama.
        """
        ...

    def definir_o_big_picture(
        self,
        ligado: bool,
        *,
        na_steam: str | None = None,
        origin: Literal["manual", "profile"] = "manual",
    ) -> dict[str, Any]:
        """Liga ou desliga o Modo Big Picture na Steam; devolve o bloco
        ``{ligado, agindo, quem_le, na_steam}``
        (A-ABA-NAVEGACAO-FAZ-O-QUE-DIZ-E-O-MODO-STEAM-NAVEGA-O-BIG-PICTURE-01).
        O `navegacao.big_picture.set` o chama.
        """
        ...

    def is_native_mode(self) -> bool:
        """True se o Modo Nativo está ativo (FEAT-NATIVE-MODE-01)."""
        ...

    def set_native_mode(
        self,
        enabled: bool,
        *,
        reapply: bool = True,
        origin: Literal["manual", "profile", "exclusão"],
        grava_o_modo: GravaOModo = False,
    ) -> bool:
        """Liga/desliga o Modo Nativo — solta o controle para o jogo nativo."""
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
        """Aplica a seção `mouse` de um perfil (BUG-PROFILE-MOUSE-KILLS-GAMEPAD-01)."""
        ...

    def apply_profile_mode(
        self, mode: Any | None, *, profile: Any | None = None, origin: str = "autoswitch"
    ) -> str:
        """Aplica a seção `mode` de um perfil (FEAT-PROFILE-MODE-01)."""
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
        """Aplica a seção `speaker` de um perfil (SOM-02/E4)."""
        ...

    def escolher_o_modo_unico(self, modo: object, *, porta: PortaQueGrava) -> str:
        """O modo único de todos os controles (D-2710-O-MODO-E-UM-SO-PARA-TODOS-OS-CONTROLES)."""
        ...


__all__ = ["DaemonProtocol", "GravaOModo", "PortaQueGrava"]
