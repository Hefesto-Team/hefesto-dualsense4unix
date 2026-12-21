from __future__ import annotations

from typing import TYPE_CHECKING, Any

import typer
from rich.console import Console

if TYPE_CHECKING:
    from hefesto_dualsense4unix.app.ipc_bridge import Desfecho

console = Console()
console_do_erro = Console(stderr=True)

FRASE_DO_SERVICO_PARADO = (
    "O serviço do Hefesto está parado. Suba com `hefesto-dualsense4unix daemon start`."
)

FRASE_DO_QUE_NAO_FOI_GUARDADO = "vale só até reiniciar: a escolha não pôde ser guardada"


def dizer_se_nao_guardou(console_do_comando: Console, corpo: Any) -> None:
    if isinstance(corpo, dict) and corpo.get("guardado") is False:
        console_do_comando.print(f"[yellow]{FRASE_DO_QUE_NAO_FOI_GUARDADO}[/yellow]")


def chamar(
    metodo: str, params: dict[str, Any] | None = None, *, console_do_comando: Console | None = None
) -> Any:
    saida = console_do_comando or console
    from hefesto_dualsense4unix.app.ipc_bridge import PARADO, RECUSOU, pedir_ao_servico

    desfecho = pedir_ao_servico(metodo, params)
    if desfecho.estado == PARADO:
        from hefesto_dualsense4unix.utils.logging_config import get_logger

        get_logger(__name__).info("servico_parado", metodo=metodo, erro=desfecho.motivo)
        console_do_erro.print(f"[red]{FRASE_DO_SERVICO_PARADO}[/red]")
        raise typer.Exit(code=3)
    if desfecho.estado != RECUSOU or desfecho.corpo is None:
        sair_se_o_servico_vive(saida, desfecho)
    return desfecho.corpo


def sair_se_o_servico_vive(console_do_comando: Console, desfecho: Desfecho) -> None:
    from hefesto_dualsense4unix.app.ipc_bridge import (
        ATENDEU,
        FRASE_DO_PRAZO_VENCIDO,
        MUDO,
        RECUSOU,
    )

    if desfecho.estado == ATENDEU:
        dizer_se_nao_guardou(console_do_comando, desfecho.corpo)

    if desfecho.estado == RECUSOU:
        motivo = desfecho.motivo or "sem motivo informado"
        console_do_erro.print(f"[red]o serviço recusou o pedido:[/red] {motivo}")
        raise typer.Exit(code=2)
    if desfecho.estado == MUDO:
        console_do_erro.print(f"[yellow]{FRASE_DO_PRAZO_VENCIDO}[/yellow]")
        raise typer.Exit(code=1)


__all__ = [
    "FRASE_DO_QUE_NAO_FOI_GUARDADO",
    "FRASE_DO_SERVICO_PARADO",
    "chamar",
    "console",
    "console_do_erro",
    "dizer_se_nao_guardou",
    "sair_se_o_servico_vive",
]
