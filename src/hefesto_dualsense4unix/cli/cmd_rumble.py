"""Subcomando `hefesto-dualsense4unix rumble policy|passthrough|provar`.

A política de intensidade da vibração, o repasse do jogo e a prévia do «Do estilo», que antes só
a aba Vibração alcançava. Cascas finas sobre `rumble.policy_set`, `rumble.policy_custom`,
`rumble.passthrough` e `rumble.padrao.provar`: o serviço valida os parâmetros e esta casca diz o
que ele respondeu.
"""
from __future__ import annotations

import typer

from hefesto_dualsense4unix.cli.chamada_ao_servico import chamar, console

app = typer.Typer(
    name="rumble",
    help="Intensidade da vibração e repasse do jogo.",
    no_args_is_help=True,
)


@app.command("policy")
def cmd_policy(
    politica: str = typer.Argument(
        ..., help="economia | balanceado | max | auto | custom (com o multiplicador)."
    ),
    mult: float | None = typer.Argument(
        None, help="Só com `custom`: o multiplicador (0 a 2; acima de 1 amplifica)."
    ),
) -> None:
    """Escolhe a intensidade da vibração: `rumble policy max`, `rumble policy custom 0.7`."""
    if politica == "custom":
        if mult is None:
            console.print(
                "[red]falta o multiplicador[/red] — `rumble policy custom <mult>`."
            )
            raise typer.Exit(code=2)
        resposta = chamar("rumble.policy_custom", {"mult": mult})
        valor = resposta.get("mult") if isinstance(resposta, dict) else mult
        console.print(f"vibração: [green]custom[/green] (multiplicador {valor})")
        return
    if mult is not None:
        console.print(
            "[red]só `custom` leva multiplicador[/red] — `rumble policy custom <mult>`."
        )
        raise typer.Exit(code=2)
    resposta = chamar("rumble.policy_set", {"policy": politica})
    valor = resposta.get("policy") if isinstance(resposta, dict) else politica
    console.print(f"vibração: [green]{valor}[/green]")


@app.command("passthrough")
def cmd_passthrough(
    acao: str = typer.Argument(..., help="on devolve a vibração ao jogo; off não solta nada."),
    uniq: str = typer.Option(
        "", "--uniq", help="Só neste controle (o MAC normalizado). Sem isto, todos."
    ),
) -> None:
    """Devolve a vibração ao jogo (`on`); o serviço só solta o que foi fixado à mão."""
    if acao not in ("on", "off"):
        console.print(f"[red]ação inválida: {acao}[/red] — use: on | off")
        raise typer.Exit(code=2)
    ligado = acao == "on"
    params: dict[str, object] = {"enabled": ligado}
    if uniq:
        params["uniq"] = uniq
    chamar("rumble.passthrough", params)
    if ligado:
        console.print("vibração: [green]do jogo[/green]")
    else:
        console.print(
            "vibração: [dim]sem mudança — o serviço só solta a vibração fixada "
            "(`passthrough on`)[/dim]"
        )


POR_QUE_NAO_PROVOU = {
    "sem_motor": "o serviço está sem a vibração dos jogos no ar",
    "sem_controle": "nenhum controle conectado tem esse endereço",
    "sem_gatilho": "este controle não tem gatilho adaptativo",
    "sem_padrao": "o estilo do perfil ativo não pede padrão neste controle",
}
NOME_DO_LADO = {"esquerdo": "L2", "direito": "R2"}


@app.command("provar")
def cmd_provar(
    uniq: str = typer.Argument(..., help="O controle (o MAC normalizado)."),
) -> None:
    """Toca uma vez no gatilho o padrão que o «Do estilo» dá a este controle."""
    resposta = chamar("rumble.padrao.provar", {"uniq": uniq})
    corpo = resposta if isinstance(resposta, dict) else {}
    status = str(corpo.get("status") or "")
    if status != "ok":
        motivo = POR_QUE_NAO_PROVOU.get(status, f"o serviço respondeu {status or 'sem status'}")
        console.print(f"[red]prévia não tocou:[/red] {motivo}")
        raise typer.Exit(code=2)
    lados = " e ".join(NOME_DO_LADO.get(str(lado), str(lado)) for lado in corpo.get("lados") or [])
    console.print(f"prévia: [green]{corpo.get('padrao')}[/green] no {lados}")  # (noqa-acento)


__all__ = ["app"]
