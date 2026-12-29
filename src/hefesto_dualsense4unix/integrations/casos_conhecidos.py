from __future__ import annotations

import csv
from collections import deque
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from math import isfinite
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.utils.leitura_do_diario import LinhaDoDiario, ler_o_diario
from hefesto_dualsense4unix.utils.repo_files import encontrar_arquivo_do_repo

TABELA = "docs/data/casos-conhecidos.csv"

CONDICAO = "condicao"
CURADO = "curado"

APARECEU = "apareceu"
NAO_ACONTECEU = "não aconteceu"
NINGUEM_MEDIU = "ninguém mediu"


@dataclass(frozen=True)
class Ficha:
    id: str
    tipo: str
    evento: str
    com: str
    limiar: int
    janela_s: float
    cenario: str
    curado_em: str
    frase: str
    o_que_fazer: str


@dataclass(frozen=True)
class Resposta:
    ficha: Ficha
    estado: str
    vezes: int = 0
    quando: str = ""
    desde: str = ""


def _a_ficha(linha: dict[str, Any]) -> Ficha:
    limiar, janela_s = int(linha["limiar"] or 1), float(linha["janela_s"] or "inf")
    return Ficha(**{**linha, "limiar": limiar, "janela_s": janela_s})


def ler_as_fichas(tabela: Path | None = None) -> list[Ficha]:
    caminho = tabela or encontrar_arquivo_do_repo(TABELA) or Path(TABELA)
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        return [_a_ficha(linha) for linha in csv.DictReader(arquivo)]


def _o_pico(linhas: Iterable[LinhaDoDiario], janela_s: float) -> tuple[int, str]:
    na_janela: deque[tuple[datetime, int]] = deque()
    soma, pico, quando = 0, 0, ""
    for linha in linhas:
        try:
            instante = datetime.fromisoformat(linha.quando).astimezone()
        except ValueError:
            continue
        na_janela.append((instante, linha.vezes))
        soma += linha.vezes
        while (instante - na_janela[0][0]).total_seconds() >= janela_s:
            soma -= na_janela.popleft()[1]
        if soma > pico:
            pico, quando = soma, linha.quando
    return pico, quando


def _o_pico_de_um_aparelho(
    linhas: Iterable[LinhaDoDiario], janela_s: float
) -> tuple[int, str]:
    por_aparelho: dict[str, list[LinhaDoDiario]] = {}
    for linha in linhas:
        por_aparelho.setdefault(str(linha.campos.get("path")), []).append(linha)
    return max((_o_pico(dele, janela_s) for dele in por_aparelho.values()), default=(0, ""))


def _responder_a_ficha(ficha: Ficha, vida: Sequence[LinhaDoDiario]) -> Resposta:
    achadas = [linha for linha in vida if linha.evento == ficha.evento]
    comeco = next((linha.quando for linha in vida if linha.evento == ficha.com), "")
    desde = comeco or (vida[0].quando if vida else "")
    if not (achadas or comeco or (vida and not ficha.com)):
        return Resposta(ficha, NINGUEM_MEDIU, desde=desde)
    vezes, quando = _o_pico_de_um_aparelho(achadas, ficha.janela_s)
    estado = APARECEU if vezes >= ficha.limiar else NAO_ACONTECEU
    return Resposta(ficha, estado, vezes, quando, desde)


def responder(
    ler: Callable[[], Sequence[LinhaDoDiario]], fichas: Iterable[Ficha]
) -> list[Resposta]:
    try:
        vida = ler()
    except FileNotFoundError:
        vida = []
    return [_responder_a_ficha(ficha, vida) for ficha in fichas]


def _a_hora(quando: str) -> str:
    return quando[:16].replace("T", " ")


def _o_caso_que_apareceu(resposta: Resposta) -> str:
    ficha, vezes = resposta.ficha, resposta.vezes
    janela = f" em {ficha.janela_s / 60:.0f} min" if isfinite(ficha.janela_s) else ""
    curado = f" Curado na versão {ficha.curado_em}." if ficha.curado_em else ""
    contagem = "Foi 1 vez" if vezes == 1 else f"Foram {vezes} vezes"
    return (f"{ficha.id}: {ficha.frase} {contagem}{janela}, "
            f"até {_a_hora(resposta.quando)}.{curado} O que fazer: {ficha.o_que_fazer}")


def linhas_do_doctor(diario: Path, tabela: Path | None = None) -> list[tuple[str, ...]]:
    try:
        respostas = responder(lambda: ler_o_diario(diario), ler_as_fichas(tabela))
    except OSError as exc:
        aviso = f"casos conhecidos: não deu para ler {exc.filename} ({exc.strerror})"
        return [("[WARN]", aviso)]
    linhas: list[tuple[str, ...]] = [
        ("[WARN]", _o_caso_que_apareceu(r), r.ficha.id) for r in respostas if r.estado == APARECEU
    ]
    medidas = [r.desde for r in respostas if r.estado != NINGUEM_MEDIU]
    if medidas and not linhas:
        desde = _a_hora(min(medidas))
        linhas.append(("[ OK ]", f"nenhum caso conhecido apareceu; medindo desde {desde}"))
    for r in respostas:
        if r.estado == NINGUEM_MEDIU:
            desde = f"desde {_a_hora(r.desde)}" if r.desde else "ainda"
            linhas.append(("[INFO]", f"{r.ficha.id}: ninguém mediu {desde}"))
    return linhas


__all__ = [
    "APARECEU",
    "CONDICAO",
    "CURADO",
    "NAO_ACONTECEU",
    "NINGUEM_MEDIU",
    "TABELA",
    "Ficha",
    "Resposta",
    "ler_as_fichas",
    "linhas_do_doctor",
    "responder",
]
