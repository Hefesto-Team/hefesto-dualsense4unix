from __future__ import annotations

import csv
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, fields
from functools import cached_property, lru_cache
from pathlib import Path

from hefesto_dualsense4unix.utils.repo_files import encontrar_arquivo_do_repo

MAPA = "docs/data/mapa-da-bancada.csv"
RECIBOS = "docs/data/recibos-da-bancada.csv"
DEFEITOS = "docs/data/defeitos-da-bancada.csv"
PASSOS = ("repete", "curado", "provado", "guardado")
FIEL, PRONTO, FALTA = ("Fiel", "Pronto", "Falta")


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
class Casa:
    modo: str
    fio: str
    estado: str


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
    grupo: str
    rotulo: str
    quadro: str
    cenarios: str

    @property
    def casas(self) -> tuple[Casa, ...]:
        return tuple(Casa(*par.partition("/")[::2], estado)
                     for par, _, estado in (casa.partition("=") for casa in self.quadro.split()))

    @property
    def nome_tecnico(self) -> bool:
        return self.rotulo in self.chave


@dataclass(frozen=True)
class Defeito:
    defeito: str
    nome: str
    cenario: str
    passos: tuple[bool, ...]

    @property
    def completo(self) -> bool:
        return all(self.passos)


@dataclass(frozen=True)
class Conta:
    fiel: int = 0
    pronto: int = 0
    falta: int = 0
    comecados: int = 0

    @property
    def total(self) -> int:
        return self.fiel + self.pronto + self.falta


def contar(chaves: Sequence[Chave]) -> Conta:
    por_estado = Counter(chave.estado for chave in chaves)
    comecados = sum(chave.estado == FALTA and any(casa.estado != FALTA for casa in chave.casas)
                    for chave in chaves)
    return Conta(por_estado[FIEL], por_estado[PRONTO], por_estado[FALTA], comecados)


@dataclass(frozen=True)
class Catalogo:
    chaves: tuple[Chave, ...] = ()
    defeitos: tuple[Defeito, ...] = ()

    @property
    def veio(self) -> bool:
        return bool(self.chaves)

    @cached_property
    def por_grupo(self) -> dict[str, tuple[Chave, ...]]:
        grupos: dict[str, list[Chave]] = {}
        for chave in self.chaves:
            grupos.setdefault(chave.grupo, []).append(chave)
        return {nome: tuple(chaves) for nome, chaves in grupos.items()}

    @cached_property
    def por_chave(self) -> dict[str, Chave]:
        return {chave.chave: chave for chave in self.chaves}

    @cached_property
    def por_defeito(self) -> dict[str, Defeito]:
        return {defeito.defeito: defeito for defeito in self.defeitos}

    @cached_property
    def conta(self) -> Conta:
        return contar(self.chaves)

    @cached_property
    def conta_do_grupo(self) -> dict[str, Conta]:
        return {nome: contar(chaves) for nome, chaves in self.por_grupo.items()}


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


def _os_defeitos(arquivo: Path) -> tuple[Defeito, ...]:
    lidos = [Defeito(x["defeito"], x["nome"], x["cenario"], tuple(bool(x[p]) for p in PASSOS))
             for x in _as_linhas(arquivo)]
    return tuple(sorted(lidos, key=lambda d: (sum(d.passos), d.nome.casefold())))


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
            grupo=linha.get("grupo", ""),
            rotulo=linha.get("rotulo", ""),
            quadro=linha.get("quadro", ""),
            cenarios=linha["cenarios"],
        )
        for linha in _as_linhas(mapa)
    ), _os_defeitos(mapa.with_name(Path(DEFEITOS).name)))


@lru_cache(maxsize=1)
def _lido(datas: tuple[tuple[Path, int], ...]) -> Catalogo:
    return ler_o_catalogo()


def catalogo_em_dia() -> Catalogo:
    mapa = encontrar_arquivo_do_repo(MAPA)
    if mapa is None:
        return Catalogo()
    arquivos = (mapa, *(mapa.with_name(Path(irmao).name) for irmao in (RECIBOS, DEFEITOS)))
    return _lido(tuple((a, a.stat().st_mtime_ns) for a in arquivos if a.is_file()))
