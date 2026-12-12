from __future__ import annotations

from typing import Any

from rich.console import Console


def chamar_o_daemon(
    console: Console, method: str, params: dict[str, Any] | None = None
) -> Any:
    from hefesto_dualsense4unix.cli.chamada_ao_servico import chamar

    return chamar(method, params, console_do_comando=console)


__all__ = ["chamar_o_daemon"]
