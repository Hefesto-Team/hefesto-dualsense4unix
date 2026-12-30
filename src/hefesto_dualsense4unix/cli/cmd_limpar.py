from __future__ import annotations

import contextlib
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


def em_obra(alvo: Path) -> bool:
    from hefesto_dualsense4unix.integrations.steam_launch_options import _raiz_dos_processos

    raiz_proc = _raiz_dos_processos()
    prefixo = str(alvo) + os.sep
    construtores = {Path(b.baixa[0]).name for b in tabela.BAIXADOS
                    if b.raiz == "cache" and b.caminho == alvo.name}
    for pid in os.listdir(raiz_proc):
        if not pid.isdigit():
            continue
        processo = os.path.join(raiz_proc, pid)
        with contextlib.suppress(OSError):
            if (os.readlink(os.path.join(processo, "cwd")) + os.sep).startswith(prefixo):
                return True
        with contextlib.suppress(OSError):
            for arg in Path(processo, "cmdline").read_bytes().decode(errors="replace").split("\0"):
                if prefixo in arg + os.sep or Path(arg).name in construtores:
                    return True
    return False


def limpar_cmd(*, seco: bool) -> None:
    from hefesto_dualsense4unix.integrations import cache_da_placa
    from hefesto_dualsense4unix.integrations import proton_pin as pp

    pastas = []
    for alvo in sobras_do_cache():
        if em_obra(alvo):
            typer.echo(f"{alvo} fica: uma compilação está usando a pasta.")
        else:
            pastas.append(alvo)
    pacotes = pp.tarballs_que_sobram()
    versoes = [*pp.versoes_que_sobram(), *pp.sobras_das_casas_do_heroic()]
    da_placa = [sobra.pasta.resolve() for sobra in cache_da_placa.sobras()]
    total = 0
    for alvo in (*pastas, *pacotes, *da_placa):
        peso = _peso(alvo)
        total += peso
        typer.echo(f"{_em_mb(peso):>8}  {alvo}")
    for versao in versoes:
        total += versao.tamanho
        typer.echo(f"{_em_mb(versao.tamanho):>8}  {versao.pasta}")
    if not (pastas or pacotes or versoes or da_placa):
        typer.echo("Nada a limpar.")
        return
    if seco:
        typer.echo(f"Sairiam {_em_mb(total)}. Nada foi apagado.")
        return
    for alvo in pastas:
        shutil.rmtree(alvo, ignore_errors=True)
    cache_da_placa.tirar_as_sobras(todas=True)
    if pacotes or versoes:
        _feito, recusas = pp.apagar_as_sobras()
        for nome, motivo in sorted(recusas.items()):
            typer.echo(f"{nome} ficou: {motivo}")
    typer.echo(f"Saíram até {_em_mb(total)}.")
