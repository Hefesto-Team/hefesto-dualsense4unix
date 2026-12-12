from __future__ import annotations

from typing import Any

import typer
from rich.console import Console

from hefesto_dualsense4unix.core.speaker_scale import (
    percentual_do_volume,
    volume_do_percentual,
)

console = Console()

_ACOES = ("status", "volume", "mute", "unmute", "release")

_DICA_VOLUME = "ajuste um volume primeiro (ex.: `speaker volume 60`)"


def _pct_para_bruto(pct: int) -> int:
    return volume_do_percentual(pct)


def _bruto_para_pct(volume: int) -> int:
    return percentual_do_volume(volume)


def _chamar(metodo: str, params: dict[str, Any]) -> Any:
    from hefesto_dualsense4unix.cli.chamada_ao_servico import chamar

    return chamar(metodo, params, console_do_comando=console)


def _bloco_speaker(payload: Any, uniq: str | None) -> dict[str, Any] | None:
    if not isinstance(payload, dict):
        return None
    for entrada in payload.get("controllers") or []:
        if not isinstance(entrada, dict):
            continue
        if uniq is not None and entrada.get("uniq") != uniq:
            continue
        if uniq is None and not entrada.get("is_primary"):
            continue
        bloco = entrada.get("speaker")
        return bloco if isinstance(bloco, dict) else None
    return None


def _imprimir_status(bloco: dict[str, Any] | None) -> None:
    if bloco is None:
        console.print("  alto-falante ............. não ajustado")
        console.print(
            "  [dim]o volume é do firmware do controle e ele não o devolve; "
            "mandar um volume passa a mandá-lo em todo report[/dim]"
        )
        return
    volume = bloco.get("volume")
    volume = volume if isinstance(volume, int) else 0
    selo = "mudo" if bloco.get("muted") else f"{_bruto_para_pct(volume)} %"
    console.print(f"  alto-falante ............. {selo}")
    console.print(
        "  [dim]posse do hefesto: o valor sai em todo report até `speaker "
        "release` ou até o controle desconectar[/dim]"
    )


def speaker_cmd(
    action: str = "status",
    value: int | None = None,
    uniq: str | None = None,
) -> None:
    action = (action or "status").lower()
    if action not in _ACOES:
        console.print(
            f"[red]ação inválida: {action}[/red] — use: " + " | ".join(_ACOES)
        )
        raise typer.Exit(code=2)

    alvo: dict[str, Any] = {"uniq": uniq} if uniq else {}

    if action == "status":
        payload = _chamar("daemon.state_full", {})
        _imprimir_status(_bloco_speaker(payload, uniq))
        raise typer.Exit(code=0)

    if action == "volume":
        if value is None:
            console.print(
                "[red]falta o valor[/red] — `speaker volume <0-100>` "
                "(porcentagem; o protocolo usa 0-255 e a conversão é nossa)."
            )
            raise typer.Exit(code=2)
        if not 0 <= value <= 100:
            console.print(f"[red]volume fora de 0-100: {value}[/red]")
            raise typer.Exit(code=2)
        bruto = _pct_para_bruto(value)
        resposta = _chamar("speaker.set", {"volume": bruto, **alvo})
        raise typer.Exit(code=_relatar(resposta, f"volume {value} %"))

    if action == "release":
        resposta = _chamar("speaker.set", {"release": True, **alvo})
        codigo = _relatar(resposta, "posse devolvida")
        if codigo == 0:
            console.print(
                "  [dim]o hefesto parou de mandar o volume. O que estiver "
                "valendo continua até você desconectar o controle — não há "
                "leitura desse registrador, então não há o que restaurar.[/dim]"
            )
        raise typer.Exit(code=codigo)

    payload = _chamar("daemon.state_full", {})
    if _bloco_speaker(payload, uniq) is None:
        console.print(
            "[yellow]não há volume conhecido para este controle[/yellow] — "
            f"{_DICA_VOLUME}."
        )
        console.print(
            "  [dim]mudo como primeira escrita mandaria ZERO e o desmudo não "
            "teria o que restaurar (medido na SOM-02).[/dim]"
        )
        raise typer.Exit(code=1)
    mudo = action == "mute"
    resposta = _chamar("speaker.set", {"muted": mudo, **alvo})
    raise typer.Exit(code=_relatar(resposta, "mudo" if mudo else "ativo"))


def _relatar(resposta: Any, pedido: str) -> int:
    if not isinstance(resposta, dict) or resposta.get("status") != "ok":
        console.print(
            "[yellow]nenhum controle recebeu o pedido[/yellow] — conecte o "
            "DualSense (ou confira o MAC passado em --uniq)."
        )
        return 1
    console.print(f"  alto-falante ............. {pedido}")
    bloco = resposta.get("speaker")
    _imprimir_status(bloco if isinstance(bloco, dict) else None)
    return 0


__all__ = ["speaker_cmd"]
