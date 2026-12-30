from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

NOME_DO_ARQUIVO = "estimulos.jsonl"
GERACOES = 1
FORMATO = 1
CHEGOU, VOLTOU, SAIU, TROCOU = DO_CONTROLE = ("chegou", "voltou", "saiu", "trocou")
FIOS = ("cabo", "radio")
MODELOS = ("dualsense", "edge")
LUGARES = range(1, 5)
A_TROCA = "troca_de_transporte_concluida"


@dataclass(frozen=True)
class Quem:
    numero: int | None = None
    fio: str = ""
    modelo: str = ""

    @property
    def certo(self) -> bool:
        return self.numero is not None and bool(self.fio) and bool(self.modelo)


NINGUEM = Quem()


@dataclass(frozen=True)
class Acontecimento:
    quando: datetime
    que: str
    valor: str = ""
    quem: Quem = NINGUEM


@dataclass(frozen=True)
class Trecho:
    acontecimentos: tuple[Acontecimento, ...] = ()
    ausentes: tuple[Acontecimento, ...] = ()


def geracoes(atual: Path) -> list[Path]:
    return [atual, *(atual.with_name(f"{atual.name}.{n}") for n in range(1, GERACOES + 1))]


def _uma_linha(texto: bytes) -> dict[str, Any] | None:
    try:
        linha = json.loads(texto)
        if linha["v"] != FORMATO:
            return None
        quando = datetime.fromisoformat(linha["quando"]).astimezone()
        lida = {**linha, "n": int(linha["n"]), "quando": quando}
        if linha["tipo"] == "borda":
            lida.update(estimulo=str(linha["estimulo"]), valores=dict(linha["valores"]),
                        em=linha["em"], origem=linha["origem"], evento=linha["evento"])
        else:
            lida["aparelhos"] = [dict(a) for a in linha["aparelhos"]]
    except (ValueError, KeyError, TypeError, OverflowError):
        return None
    return lida


def _abre_o_trecho(linha: Mapping[str, Any]) -> bool:
    return linha["tipo"] == "foto" or linha.get("estimulo") == "servico.sobe"


def _o_trecho_aberto(caminho: Path) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    depois: list[dict[str, Any]] = []
    for geracao in geracoes(caminho):
        try:
            textos = geracao.read_bytes().splitlines()
        except OSError:
            continue
        for linha in filter(None, map(_uma_linha, reversed(textos))):
            if _abre_o_trecho(linha):
                do_trecho = (x for x in depois if x["n"] > linha["n"])
                return linha, sorted(do_trecho, key=lambda x: x["n"])
            depois.append(linha)
    return None, []


def _um_de(valor: object, aceitos: tuple[str, ...]) -> str:
    return valor if isinstance(valor, str) and valor in aceitos else ""


def _os_da_foto(linha: Mapping[str, Any]) -> Iterator[tuple[int, Quem]]:
    for a in linha.get("aparelhos", ()):
        em, numero = a.get("em"), a.get("jogador")
        if type(em) is int:
            yield em, Quem(numero if type(numero) is int else None,
                           _um_de(a.get("transporte"), FIOS), _um_de(a.get("modelo"), MODELOS))


def ler_o_trecho(caminho: Path) -> Trecho:
    corte, linhas = _o_trecho_aberto(caminho)
    if corte is None:
        return Trecho()
    feitos: list[Acontecimento] = []
    quem = dict(_os_da_foto(corte))
    a_saber: dict[int, int] = {}
    fora: dict[int, int] = {}
    for linha in linhas:
        if linha["tipo"] != "borda":
            for em, visto in _os_da_foto(linha):
                quem[em] = visto
                if (qual := a_saber.get(em)) is not None:
                    fio = feitos[qual].quem.fio or visto.fio
                    feitos[qual] = replace(feitos[qual], quem=replace(visto, fio=fio))
                    if visto.numero is not None:
                        del a_saber[em]
            continue
        gesto, em, valores = linha["estimulo"], linha["em"], linha["valores"]
        do_controle = gesto.startswith("controle.")
        if linha["origem"] != "fora" or (do_controle and em not in LUGARES):
            continue
        if not do_controle:
            feitos.append(Acontecimento(linha["quando"], gesto, str(valores.get("modo", ""))))
            continue
        a_saber.pop(em, None)
        antes, que = quem.get(em, NINGUEM), SAIU
        if gesto == "controle.sai":
            fora[em] = len(feitos)
        else:
            quem[em] = Quem(fio=_um_de(valores.get("transporte"), FIOS))
            fios = {antes.fio, quem[em].fio} - {""}
            trocou = linha["evento"] == A_TROCA or (em not in fora and len(fios) == 2)
            voltou = em in fora or antes != NINGUEM
            que = TROCOU if trocou else VOLTOU if voltou else CHEGOU
            antes = quem[em]
            fora.pop(em, None)
            a_saber[em] = len(feitos)
        feitos.append(Acontecimento(linha["quando"], que, quem=antes))
    ausentes = tuple(feitos[i] for i in sorted(fora.values(), reverse=True))
    return Trecho(tuple(reversed(feitos)), ausentes)


@lru_cache(maxsize=1)
def _lido(caminho: Path, _marcas: tuple[tuple[int, int] | None, ...]) -> Trecho:
    return ler_o_trecho(caminho)


def _a_marca(arquivo: Path) -> tuple[int, int] | None:
    try:
        visto = arquivo.stat()
    except OSError:
        return None
    return visto.st_mtime_ns, visto.st_size


def trecho_em_dia(caminho: Path) -> Trecho:
    return _lido(caminho, tuple(map(_a_marca, geracoes(caminho))))
