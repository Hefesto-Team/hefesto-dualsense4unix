from __future__ import annotations

from typing import Any

import typer
from rich.console import Console

from hefesto_dualsense4unix.cli.ipc_client import IpcError

console = Console()


def cmd_lightbar_reset(uniq: str | None = None) -> None:
    from hefesto_dualsense4unix.app.ipc_bridge import _run_call, teto_da_linha_de_comando

    params: dict[str, Any] = {}
    if uniq:
        params["uniq"] = uniq
    try:
        resultado = _run_call(
            "lightbar.reset", params or None,
            timeout=teto_da_linha_de_comando("lightbar.reset"),
        )
    except IpcError as exc:
        console.print(f"[red]daemon recusou:[/red] {exc.message}")
        raise typer.Exit(code=2) from None
    except (FileNotFoundError, ConnectionError, OSError) as exc:
        console.print(f"[red]daemon offline[/red] (socket IPC inacessível): {exc}")
        console.print(
            "[dim]este comando precisa do daemon: é ele que tem o handle aberto.[/dim]"
        )
        raise typer.Exit(code=3) from None

    enviados = {}
    if isinstance(resultado, dict):
        bruto = resultado.get("enviados")
        if isinstance(bruto, dict):
            enviados = bruto

    if not enviados:
        console.print(
            "[yellow]Nenhum controle com handle aberto[/yellow] — nada foi enviado."
        )
        raise typer.Exit(code=1)

    for key, ok in enviados.items():
        marca = "[green]enviado[/green]" if ok else "[red]falhou[/red]"
        console.print(f"  {key}: {marca}")

    if any(enviados.values()):
        console.print()
        console.print("[bold]Olhe a barra de luz agora.[/bold]")
        console.print(
            "[dim]Acendeu na cor do perfil = o 0x08 devolveu o claim, e a cura é "
            "reenviá-lo FORA da janela de conexão.[/dim]"
        )
        console.print(
            "[dim]Continuou apagada = o 0x08 não é a cura, e a origem é outra.[/dim]"
        )
        console.print(
            "[dim]Os LEDs de jogador podem apagar no ato — a repintura seguinte "
            "deve trazê-los de volta; se não vierem, isso também é dado.[/dim]"
        )


def cmd_player_leds(acao: str) -> None:
    from hefesto_dualsense4unix.app.ipc_bridge import _run_call, teto_da_linha_de_comando

    normalizada = acao.strip().lower()
    if normalizada not in {"on", "off"}:
        console.print("[red]use 'on' ou 'off'[/red]")
        raise typer.Exit(code=2)
    suprimir = normalizada == "off"
    try:
        _run_call(
            "debug.player_leds", {"suprimir": suprimir},
            timeout=teto_da_linha_de_comando("debug.player_leds"),
        )
    except IpcError as exc:
        console.print(f"[red]daemon recusou:[/red] {exc.message}")
        raise typer.Exit(code=2) from None
    except (FileNotFoundError, ConnectionError, OSError) as exc:
        console.print(f"[red]daemon offline[/red]: {exc}")
        raise typer.Exit(code=3) from None

    if suprimir:
        console.print("[yellow]LED de jogador SUPRIMIDO[/yellow] — nada será escrito.")
        console.print()
        console.print("[bold]Agora desligue e religue UM controle[/bold], e olhe a barra.")
        console.print(
            "[dim]Acendeu = a escrita do player-LED era quem derrubava o claim.[/dim]"
        )
        console.print(
            "[dim]Apagada = a causa é a conexão em si, e este caminho está inocente.[/dim]"
        )
        console.print("[dim]Depois: `hefesto-dualsense4unix player-leds on`.[/dim]")
    else:
        console.print("[green]LED de jogador devolvido[/green] — produto no normal.")


__all__ = ["cmd_lightbar_reset", "cmd_player_leds"]
