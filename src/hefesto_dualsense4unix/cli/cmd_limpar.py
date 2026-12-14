from __future__ import annotations

import os
import shutil
from pathlib import Path

import typer

from hefesto_dualsense4unix.utils import o_que_se_baixa as tabela
from hefesto_dualsense4unix.utils import xdg_paths


def _peso(caminho: Path) -> int:
    if caminho.is_file():
        return caminho.lstat().st_size
    total = 0
    for raiz, _pastas, arquivos in os.walk(caminho, followlinks=False):
        for nome in arquivos:
            try:
                total += os.lstat(os.path.join(raiz, nome)).st_size
            except OSError:
                continue
    return total


def _em_mb(octetos: int) -> str:
    return f"{octetos / 1_048_576:.0f} MB"


def sobras_do_cache() -> list[Path]:
    cache = xdg_paths.cache_dir().resolve()
    achadas = []
    for baixado in tabela.BAIXADOS:
        if baixado.raiz != "cache" or not baixado.sobra:
            continue
        alvo = cache / baixado.caminho
        if alvo.is_symlink() or not alvo.exists() or cache not in alvo.resolve().parents:
            continue
        achadas.append(alvo)
    return achadas


def limpar_cmd(*, seco: bool) -> None:
    from hefesto_dualsense4unix.integrations import proton_pin as pp

    pastas = sobras_do_cache()
    pacotes = pp.tarballs_que_sobram()
    versoes = [*pp.versoes_que_sobram(), *pp.sobras_das_casas_do_heroic()]
    total = 0
    for alvo in (*pastas, *pacotes):
        peso = _peso(alvo)
        total += peso
        typer.echo(f"{_em_mb(peso):>8}  {alvo}")
    for versao in versoes:
        total += versao.tamanho
        typer.echo(f"{_em_mb(versao.tamanho):>8}  {versao.pasta}")
    if not (pastas or pacotes or versoes):
        typer.echo("Nada a limpar.")
        return
    if seco:
        typer.echo(f"Sairiam {_em_mb(total)}. Nada foi apagado.")
        return
    for alvo in pastas:
        shutil.rmtree(alvo, ignore_errors=True)
    if pacotes or versoes:
        _feito, recusas = pp.apagar_as_sobras()
        for nome, motivo in sorted(recusas.items()):
            typer.echo(f"{nome} ficou: {motivo}")
    typer.echo(f"Saíram até {_em_mb(total)}.")
