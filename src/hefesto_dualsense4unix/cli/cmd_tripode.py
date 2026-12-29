from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, NoReturn

import typer

VERDE, INVALIDO, SEM_MEDIDA = 0, 2, 76
SEM_CATALOGO = "o catálogo do Trípode não veio nesta instalação"
SEM_BANCADA = (
    "rodar cenário pede a árvore de quem desenvolve o Hefesto; "
    "o produto instalado só lista e repete"
)

app = typer.Typer(
    name="tripode",
    help="O que o Trípode prova e o roteiro do que aconteceu, em JSON. Só lê.",
    no_args_is_help=True,
)


def _responder(resposta: dict[str, Any], codigo: int = VERDE) -> NoReturn:
    typer.echo(json.dumps(resposta, ensure_ascii=False, indent=1))
    raise typer.Exit(codigo)


@app.command("listar")
def cmd_listar() -> None:
    """Lista o que o produto prova, com o estado e os recibos de cada chave."""
    from hefesto_dualsense4unix.utils.catalogo_do_tripode import ler_o_catalogo

    chaves = ler_o_catalogo().chaves
    if not chaves:
        _responder({"erro": SEM_CATALOGO}, INVALIDO)
    _responder({
        "estados": Counter(c.estado for c in chaves),
        "mapa": [
            {**asdict(c), "modos": " ".join(c.modos), "transportes": " ".join(c.transportes)}
            for c in chaves
        ],
    })


def _o_roteiro(registro: Path, ate: str, diario: Path | None) -> dict[str, Any]:
    from hefesto_dualsense4unix.utils.estimulos import geracoes_dos_estimulos
    from hefesto_dualsense4unix.utils.repetidor import repetir

    if not any(geracao.is_file() for geracao in geracoes_dos_estimulos(registro)):
        raise ValueError(f"nenhum registro guardado em {registro}")
    if diario and not diario.is_file():
        raise ValueError(f"o arquivo não existe: {diario}")
    try:
        instante = datetime.fromisoformat(ate).astimezone() if ate else None
    except (ValueError, OverflowError) as erro:
        raise ValueError(f"o instante não se lê: «{ate}»") from erro
    return asdict(repetir(registro, instante, diario))


@app.command("repetir")
def cmd_repetir(
    registro: Annotated[Path | None, typer.Option(
        metavar="ARQUIVO", help="O registro de estímulos; sem isto, o do serviço.")] = None,
    ate: Annotated[str, typer.Option(
        metavar="INSTANTE",
        help="O fim do trecho, como 2026-12-28T21:30:00; sem isto, até agora.")] = "",
    diario: Annotated[Path | None, typer.Option(
        metavar="ARQUIVO", help="Traz as esperas candidatas do intervalo.")] = None,
) -> None:
    """Tira do registro do que aconteceu com os controles o roteiro para repetir."""
    from hefesto_dualsense4unix.utils.estimulos import NOME_DOS_ESTIMULOS
    from hefesto_dualsense4unix.utils.logging_config import caminho_do_registro

    registro = registro or caminho_do_registro().with_name(NOME_DOS_ESTIMULOS)
    try:
        resposta = _o_roteiro(registro, ate, diario)
    except (ValueError, OSError) as erro:
        _responder({"erro": str(erro)}, INVALIDO)
    _responder(resposta)


@app.command("rodar", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
def cmd_rodar() -> None:
    """Recusa: rodar cenário pede a árvore de quem desenvolve o Hefesto."""
    _responder({"erro": SEM_BANCADA}, SEM_MEDIDA)


__all__ = ["app"]
