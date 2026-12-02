"""Subcomando `hefesto-dualsense4unix mouse ...` (FEAT-CLI-PARITY-01).

Paridade CLI com a aba Mouse da GUI. Tudo via IPC (`mouse.emulation.set`
e `daemon.state_full`), não duplica lógica do daemon.

Subcomandos:
    hefesto-dualsense4unix mouse on  [--speed N] [--scroll-speed N]
    hefesto-dualsense4unix mouse off
    hefesto-dualsense4unix mouse status [--json]

Erros de IPC (daemon offline, timeout) viram mensagem clara sem traceback.
"""
from __future__ import annotations

from typing import Any

import typer
from rich.console import Console

from hefesto_dualsense4unix.cli.chamada_ao_daemon import chamar_o_daemon
from hefesto_dualsense4unix.integrations.uinput_mouse import (
    MOUSE_SPEED_MAX,
    MOUSE_SPEED_MIN,
    SCROLL_SPEED_MAX,
    SCROLL_SPEED_MIN,
)

app = typer.Typer(
    name="mouse",
    help="Emulação de mouse+teclado pelo DualSense (via daemon).",
    no_args_is_help=True,
)
console = Console()


@app.command("on")
def cmd_on(
    speed: int | None = typer.Option(
        None, "--speed", min=MOUSE_SPEED_MIN, max=MOUSE_SPEED_MAX,
        help=f"Velocidade do cursor ({MOUSE_SPEED_MIN}-{MOUSE_SPEED_MAX}).",
    ),
    scroll_speed: int | None = typer.Option(
        None, "--scroll-speed", min=SCROLL_SPEED_MIN, max=SCROLL_SPEED_MAX,
        help=f"Velocidade de scroll ({SCROLL_SPEED_MIN}-{SCROLL_SPEED_MAX}).",
    ),
) -> None:
    """Liga a emulação de mouse no daemon."""
    params: dict[str, Any] = {"enabled": True}
    if speed is not None:
        params["speed"] = speed
    if scroll_speed is not None:
        params["scroll_speed"] = scroll_speed

    params["origin"] = "manual"
    result = chamar_o_daemon(console, "mouse.emulation.set", params)
    ok = isinstance(result, dict) and bool(result.get("enabled"))
    if ok:
        console.print("[green]emulação de mouse ligada[/green]")
    else:
        console.print(
            "[yellow]daemon respondeu sem habilitar (uinput disponível?)[/yellow]"
        )
        raise typer.Exit(code=1)


@app.command("off")
def cmd_off() -> None:
    """Desliga a emulação de mouse no daemon."""
    chamar_o_daemon(console, "mouse.emulation.set", {"enabled": False, "origin": "manual"})
    console.print("[green]emulação de mouse desligada[/green]")


@app.command("status")
def cmd_status(
    as_json: bool = typer.Option(
        False, "--json", help="Saída como JSON (para scripts)."
    ),
) -> None:
    """Mostra estado atual da emulação de mouse no daemon."""
    state = chamar_o_daemon(console, "daemon.state_full")
    mouse = state.get("mouse_emulation") if isinstance(state, dict) else None
    if not isinstance(mouse, dict):
        mouse = {"enabled": None, "speed": None, "scroll_speed": None}

    if as_json:
        console.print_json(data=mouse)
        return

    enabled = mouse.get("enabled")
    speed = mouse.get("speed")
    scroll = mouse.get("scroll_speed")
    if enabled is None:
        console.print(
            "[yellow]estado indisponível — daemon não expõe estado do mouse.[/yellow]"
        )
        console.print("[dim]atualize o daemon para versão com mouse_emulation no state_full.[/dim]")
        raise typer.Exit(code=1)

    label = "[green]ligada[/green]" if enabled else "[dim]desligada[/dim]"
    console.print(f"emulação: {label}")
    if speed is not None:
        console.print(f"velocidade (cursor): {speed}")
    if scroll is not None:
        console.print(f"velocidade (scroll): {scroll}")


__all__ = ["app"]
