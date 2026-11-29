"""PluginsSubsystem — carregamento e despacho de plugins Python."""
from __future__ import annotations

import os
import time
from collections import deque
from pathlib import Path
from typing import TYPE_CHECKING, Any

from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:
    from hefesto_dualsense4unix.core.controller import ControllerState
    from hefesto_dualsense4unix.daemon.context import DaemonContext
    from hefesto_dualsense4unix.daemon.lifecycle import DaemonConfig
    from hefesto_dualsense4unix.plugin_api.plugin import Plugin

logger = get_logger(__name__)

_HOOK_WARN_MS = 5.0 / 1000.0

_HOOK_DISABLE_THRESH = 3

_HOOK_JANELA = 20


def _default_plugins_dir() -> Path:
    """Retorna o diretório padrão de plugins (~/.config/hefesto-dualsense4unix/plugins/)."""
    xdg_config = os.environ.get("XDG_CONFIG_HOME", "")
    base = Path(xdg_config) if xdg_config else Path.home() / ".config"
    return base / "hefesto-dualsense4unix" / "plugins"


class _PluginEntry:
    """Envolve um Plugin com o vigia: 3 chamadas lentas nas últimas 20 o desligam."""

    def __init__(self, plugin: Plugin) -> None:
        self.plugin = plugin
        self.disabled = False
        self._janela: deque[bool] = deque(maxlen=_HOOK_JANELA)

    @property
    def _slow_ticks(self) -> int:
        return sum(self._janela)

    def _call_hook(self, hook_name: str, *args: Any) -> None:
        """Chama um hook com watchdog de tempo."""
        if self.disabled:
            return
        hook = getattr(self.plugin, hook_name, None)
        if hook is None:
            return
        t0 = time.monotonic()
        try:
            hook(*args)
        except Exception as exc:
            logger.warning(
                "plugin_hook_excecao",
                plugin=self.plugin.name,
                hook=hook_name,
                erro=str(exc),
                exc_info=True,
            )
        elapsed = time.monotonic() - t0
        lento = elapsed > _HOOK_WARN_MS
        self._janela.append(lento)
        if lento:
            logger.warning(
                "plugin_hook_lento",
                plugin=self.plugin.name,
                hook=hook_name,
                elapsed_ms=round(elapsed * 1000, 2),
                slow_ticks=self._slow_ticks,
            )
            if self._slow_ticks >= _HOOK_DISABLE_THRESH:
                logger.error(
                    "plugin_desativado_por_lentidao",
                    plugin=self.plugin.name,
                    hook=hook_name,
                    slow_ticks=self._slow_ticks,
                )
                self.disabled = True

    def call_on_tick(self, state: ControllerState) -> None:
        self._call_hook("on_tick", state)

    def call_on_button_down(self, name: str) -> None:
        self._call_hook("on_button_down", name)

    def call_on_battery_change(self, pct: int) -> None:
        self._call_hook("on_battery_change", pct)

    def call_on_profile_change(self, from_name: str | None, to_name: str) -> None:
        self._call_hook("on_profile_change", from_name, to_name)

    def call_on_unload(self) -> None:
        self._call_hook("on_unload")


class PluginsSubsystem:
    """Subsystem que gerencia o ciclo de vida dos plugins."""

    name = "plugins"

    def __init__(self) -> None:
        self._entries: list[_PluginEntry] = []
        self._ctx: DaemonContext | None = None
        self._last_profile: str | None = None


    async def start(self, ctx: DaemonContext) -> None:
        """Carrega plugins do diretório configurado e chama on_load()."""
        from hefesto_dualsense4unix.plugin_api.context import make_plugin_context
        from hefesto_dualsense4unix.plugin_api.loader import load_plugins_from_dir

        self._ctx = ctx

        env_dir = os.environ.get("HEFESTO_DUALSENSE4UNIX_PLUGINS_DIR", "")
        plugins_dir = Path(env_dir) if env_dir else _default_plugins_dir()

        logger.info("plugins_subsystem_starting", diretório=str(plugins_dir))

        plugins = load_plugins_from_dir(plugins_dir)
        for plugin in plugins:
            pctx = make_plugin_context(
                plugin_name=plugin.name,
                controller=ctx.controller,
                bus=ctx.bus,
                store=ctx.store,
            )
            entry = _PluginEntry(plugin)
            try:
                plugin.on_load(pctx)
                self._entries.append(entry)
                logger.info("plugin_on_load_ok", plugin=plugin.name)
            except Exception as exc:
                logger.warning(
                    "plugin_on_load_falhou",
                    plugin=plugin.name,
                    erro=str(exc),
                    exc_info=True,
                )

        logger.info("plugins_subsystem_started", total=len(self._entries))

    async def stop(self) -> None:
        """Chama on_unload() em todos os plugins ativos."""
        for entry in self._entries:
            entry.call_on_unload()
        logger.info("plugins_subsystem_stopped", total=len(self._entries))
        self._entries.clear()

    def is_enabled(self, config: DaemonConfig) -> bool:
        """Habilitado só com ``plugins_enabled`` — a mão é ``hefesto plugin ligar``."""
        return bool(getattr(config, "plugins_enabled", False))


    def tick(self, state: ControllerState, active_profile: str | None = None) -> None:
        """Despacha on_tick() para plugins que correspondem ao perfil ativo."""
        if active_profile != self._last_profile:
            for entry in self._entries:
                if not entry.disabled:
                    entry.call_on_profile_change(self._last_profile, active_profile or "")
            self._last_profile = active_profile

        for entry in self._entries:
            if entry.disabled:
                continue
            pm = entry.plugin.profile_match
            if not pm or (active_profile and active_profile in pm):
                entry.call_on_tick(state)

    def dispatch_button_down(self, button_name: str) -> None:
        """Propaga BUTTON_DOWN para todos os plugins ativos."""
        for entry in self._entries:
            if not entry.disabled:
                entry.call_on_button_down(button_name)

    def dispatch_battery_change(self, pct: int) -> None:
        """Propaga BATTERY_CHANGE para todos os plugins ativos."""
        for entry in self._entries:
            if not entry.disabled:
                entry.call_on_battery_change(pct)


    def list_plugins(self) -> list[dict[str, Any]]:
        """Retorna lista de dicts descrevendo cada plugin carregado."""
        return [
            {
                "name": e.plugin.name,
                "profile_match": list(e.plugin.profile_match),
                "disabled": e.disabled,
                "classe": type(e.plugin).__name__,
            }
            for e in self._entries
        ]

    async def reload(self, ctx: DaemonContext | None = None) -> int:
        """Descarrega todos os plugins e recarrega do disco.

        Corrotina, porque o único chamador (o ``plugin.reload`` do IPC) já roda
        dentro do laço do daemon: um laço novo ali levanta ``RuntimeError`` e
        deixava o daemon sem plugins.
        """
        ctx_real = ctx or self._ctx
        if ctx_real is None:
            logger.warning("plugins_reload_sem_ctx")
            return 0

        for entry in self._entries:
            entry.call_on_unload()
        self._entries.clear()

        await self.start(ctx_real)
        return len(self._entries)


__all__ = ["PluginsSubsystem"]
