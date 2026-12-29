from __future__ import annotations

import csv
from collections.abc import Sequence
from dataclasses import dataclass, fields
from pathlib import Path

from hefesto_dualsense4unix.utils.repo_files import encontrar_arquivo_do_repo

MAPA = "docs/data/mapa-da-bancada.csv"
RECIBOS = "docs/data/recibos-da-bancada.csv"


@dataclass(frozen=True)
class Recibo:
    cenario: str
    lado: str
    estado: str
    voltas: str
    data: str
    onde: str
    produto: str
    kernel: str
    firmware: str


@dataclass(frozen=True)
class Chave:
    chave: str
    classe: str
    estado: str
    pares: str
    modos: tuple[str, ...]
    transportes: tuple[str, ...]
    falta: str
    conferida: str
    recibos: tuple[Recibo, ...]


@dataclass(frozen=True)
class Catalogo:
    chaves: tuple[Chave, ...] = ()

    @property
    def veio(self) -> bool:
        return bool(self.chaves)


def _as_linhas(arquivo: Path) -> list[dict[str, str]]:
    if not arquivo.is_file():
        return []
    with arquivo.open(encoding="utf-8", newline="") as aberto:
        return list(csv.DictReader(aberto, restval=""))


def _os_recibos(arquivo: Path) -> dict[str, list[Recibo]]:
    por_cenario: dict[str, list[Recibo]] = {}
    for linha in _as_linhas(arquivo):
        recibo = Recibo(**{campo.name: linha.get(campo.name, "") for campo in fields(Recibo)})
        por_cenario.setdefault(recibo.cenario, []).append(recibo)
    return por_cenario


def ler_o_catalogo(bases: Sequence[Path] | None = None) -> Catalogo:
    mapa = encontrar_arquivo_do_repo(MAPA, bases)
    if mapa is None:
        return Catalogo()
    recibos = _os_recibos(mapa.with_name(Path(RECIBOS).name))
    return Catalogo(tuple(
        Chave(
            chave=linha["chave"],
            classe=linha["classe"],
            estado=linha["estado"],
            pares=linha["pares"],
            modos=tuple(linha["modos"].split()),
            transportes=tuple(linha["transportes"].split()),
            falta=linha["falta"],
            conferida=linha["conferida"],
            recibos=tuple(r for nome in linha["cenarios"].split() for r in recibos.get(nome, ())),
        )
        for linha in _as_linhas(mapa)
    ))
