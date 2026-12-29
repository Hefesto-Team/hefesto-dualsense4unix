#!/usr/bin/env python3
from __future__ import annotations

import argparse
import gzip
import itertools
import json
import statistics
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(1, str(Path(__file__).resolve().parents[2] / "src"))

from bancada import controle as ct
from bancada.contrato import (
    APARELHO,
    CENARIOS,
    guardar_recibos,
    ler_cenario,
    o_commit,
    recibos_das_voltas,
    soma_do_cenario,
    soma_do_modelo,
)
from bancada.olhos import OQueOControleSente, SaidaRecusadaError

from hefesto_dualsense4unix.core.backend_pydualsense import versao_do_firmware

PASSOU, REPROVOU, NAO_MEDIDO = "passou", "reprovou", "nao_medido"
SAIDA = {PASSOU: 0, REPROVOU: 1, NAO_MEDIDO: 76}
DITO = {PASSOU: "passou", REPROVOU: "reprovou", NAO_MEDIDO: "não medido"}
INVALIDO = 2
CAPTURA_REAL, VIRTUAL = "captura real", "controle virtual"
PARTES = ("corpo", "entrada", "escritos")
REPOUSO_DO_ANALOGICO = 8
RESTO = (31, *range(40, 48), *range(52, 55))
FLUXO = "haptica"
CRC = 4
ENDERECO_NA_09 = (*range(1, 7), *range(10, 16))
SERIE_NA_20 = tuple(range(32, 44))
CALIBRACAO_NA_05 = tuple(range(1, 36))
VERSAO_NA_20 = (*range(1, 20), *range(22, 32), 44, 45, *range(48, 60))

NORMAS = {
    "corpo": ("o endereço nos bytes 1 a 6 e 10 a 15 da resposta 0x09", "a série nos bytes 32 a 43 da resposta 0x20",
              "a calibração da unidade nos bytes 1 a 35 da resposta 0x05",
              "a versão e a data do firmware da unidade nos bytes 1 a 19, 22 a 31, 44, 45 e 48 a 59 da resposta 0x20",
              "o CRC nos 4 últimos bytes das respostas do rádio"),
    "entrada": ("a sequência no byte 6 e nos bytes 11 a 14", "os relógios nos bytes 27 a 30 e 48 a 51",
                "a marca da peça nos bytes 55 a 62", "quadros seguidos iguais contam uma vez",
                f"o analógico a até {REPOUSO_DO_ANALOGICO} do centro conta como centro",
                "o giro e a aceleração saem como distribuição"),
    "escritos": ("a sequência e o CRC dos relatórios de saída, com o CRC conferido antes",
                 "a ordem entre canais diferentes e a repetição do mesmo valor",
                 "o instante de cada escrita e a háptica saem como distribuição"),
}


@dataclass
class Lado:
    origem: str
    modelo: str
    transporte: str
    descritor: bytes = b""
    respostas: dict[int, bytes] = field(default_factory=dict)
    trechos: list[list[tuple[int, bytes]]] = field(default_factory=list)
    escritos: list[dict[str, Any]] | None = None
    produto: str = ""


def da_fita(cru: dict[str, Any]) -> Lado:
    return Lado(cru["origem"], cru["modelo"], cru["transporte"], bytes.fromhex(cru["descritor"]),
                {int(n, 16): bytes.fromhex(d) for n, d in cru["respostas"].items()},
                [[(q, bytes.fromhex(m)) for q, m in quadros] for quadros in cru["trechos"].values()],
                produto=cru.get("produto", ""))


def ler_o_lado(caminho: Path, lugar: int) -> Lado:
    dados = caminho.read_bytes()
    cru = json.loads(gzip.decompress(dados) if dados[:2] == b"\x1f\x8b" else dados)
    if "trechos" in cru:
        return da_fita(cru)
    fita = next((f for f in cru["fitas"] if f["lugar"] == lugar), None)
    if fita is None:
        raise ValueError(f"{caminho.name} não tem o controle do lugar {lugar}")
    lado = da_fita(fita)
    lado.escritos = [e for e in cru["escritos"] if e["em"] == lugar]
    return lado


def sem(dados: bytes, onde: Iterable[int]) -> bytes:
    limpo = bytearray(dados)
    for i in onde:
        if i < len(limpo):
            limpo[i] = 0
    return bytes(limpo)


def resposta_limpa(numero: int, dados: bytes, transporte: str) -> bytes:
    fora = {0x05: CALIBRACAO_NA_05, 0x09: ENDERECO_NA_09, 0x20: (*SERIE_NA_20, *VERSAO_NA_20)}.get(numero, ())
    fim = range(len(dados) - CRC, len(dados)) if transporte == "radio" and dados else ()
    return sem(dados, (*fora, *fim))


def onde_diferem(a: bytes, b: bytes) -> str:
    if len(a) != len(b):
        return f"{len(a)} bytes contra {len(b)}"
    fora = [i for i, (x, y) in enumerate(zip(a, b, strict=True)) if x != y]
    return "bytes " + ", ".join(f"{i} ({a[i]:02x} contra {b[i]:02x})" for i in fora[:8])


def do_corpo(a: Lado, b: Lado) -> list[str]:
    fora = [f"descritor: {onde_diferem(a.descritor, b.descritor)}"] if a.descritor != b.descritor else []
    for numero in sorted({*a.respostas, *b.respostas}):
        x, y = (resposta_limpa(numero, lado.respostas.get(numero, b""), lado.transporte) for lado in (a, b))
        if x != y:
            fora.append(f"resposta 0x{numero:02x}: {onde_diferem(x, y)}")
    return fora


def eventos(lado: Lado) -> list[tuple[Any, ...]]:
    vistos: list[tuple[Any, ...]] = []
    for _, miolo in itertools.chain.from_iterable(lado.trechos):
        estado = ct.ler_miolo(lado.modelo, miolo)
        eixos = {n: 128 if n in ct.EIXOS[:4] and abs(v - 128) <= REPOUSO_DO_ANALOGICO else v
                 for n, v in estado.eixos.items()}
        novo = (sorted(estado.botoes), estado.dedos, sorted(eixos.items()))
        if not vistos or vistos[-1] != novo:
            vistos.append(novo)
    return vistos


def o_resto(lado: Lado) -> dict[int, list[int]]:
    if lado.modelo == "dualshock4":
        return {}
    miolos = [m for _, m in itertools.chain.from_iterable(lado.trechos)]
    return {i: sorted({m[i] for m in miolos}) for i in RESTO}


def da_entrada(a: Lado, b: Lado) -> list[str]:
    x, y = eventos(a), eventos(b)
    fora = []
    if x != y:
        n = next((i for i, (p, q) in enumerate(zip(x, y, strict=False)) if p != q), min(len(x), len(y)))
        ditos = [str(lado[n]) if n < len(lado) else "nada" for lado in (x, y)]
        fora.append(f"evento {n}: {ditos[0]} contra {ditos[1]}")
    um, outro = o_resto(a), o_resto(b)
    fora += [f"entrada, byte {i}: {um[i]} contra {outro[i]}" for i in sorted({*um} & {*outro}) if um[i] != outro[i]]
    return fora


def sentidos(lado: Lado) -> tuple[dict[str, list[Any]], set[str], list[str]]:
    sente = OQueOControleSente()
    canais: dict[str, list[Any]] = {}
    formas, ruins = set(), []
    for escrito in lado.escritos or ():
        dados = bytes.fromhex(escrito["hex"])
        forma = f"{escrito['tipo']} 0x{dados[0]:02x} de {len(dados)} bytes"
        formas.add(forma)
        if escrito["crc"] not in ("certo", "não tem"):
            ruins.append(f"{forma}: CRC {escrito['crc']}")
        if escrito["tipo"] == "feature":
            visto = {forma: resposta_limpa(dados[0], dados, lado.transporte).hex()}
        else:
            try:
                visto = sente.receber(dados)
            except SaidaRecusadaError as erro:
                ruins.append(str(erro))
                continue
        for canal, valor in visto.items():
            if canais.setdefault(canal, [])[-1:] != [valor]:
                canais[canal].append(valor)
    return canais, formas, list(dict.fromkeys(ruins))


def dos_escritos(a: Lado, b: Lado) -> list[str]:
    (x, formas_x, ruins_x), (y, formas_y, ruins_y) = sentidos(a), sentidos(b)
    fora = [*ruins_x, *ruins_y, *(f"só de um lado: {f}" for f in sorted(formas_x ^ formas_y))]
    return fora + [f"{c}: {x.get(c, [])[:6]} contra {y.get(c, [])[:6]}" for c in sorted({*x, *y})
                   if not c.startswith(FLUXO) and x.get(c) != y.get(c)]


def distribuir(valores: Sequence[float]) -> dict[str, float] | None:
    if len(valores) < 2:
        return None
    cortes = statistics.quantiles(valores, n=20, method="inclusive")
    return {n: round(v, 3) for n, v in (("quantos", len(valores)), ("menor", min(valores)), ("p5", cortes[0]),
                                        ("meio", statistics.median(valores)), ("p95", cortes[-1]),
                                        ("maior", max(valores)))}


def distribuicoes(lado: Lado) -> dict[str, Any]:
    vaos = [(q2 - q1) / 1000 for t in lado.trechos for (q1, _), (q2, _) in itertools.pairwise(t)]
    estados = [ct.ler_miolo(lado.modelo, m) for _, m in itertools.chain.from_iterable(lado.trechos)]
    contas: dict[str, Sequence[float]] = {"intervalo_ms": vaos}
    for nome in ("giro", "aceleracao"):
        contas |= {f"{nome}_{eixo}": [getattr(e, nome)[i] for e in estados] for i, eixo in enumerate("xyz")}
    instantes = [e["aos_s"] for e in lado.escritos or ()]
    contas["entre_escritas_ms"] = [(b - a) * 1000 for a, b in itertools.pairwise(instantes)]
    contas |= {c: v for c, v in sentidos(lado)[0].items() if c.startswith(FLUXO)}
    prontas: dict[str, Any] = {n: d for n, v in contas.items() if (d := distribuir(v))}
    if vaos and sum(vaos):
        prontas["taxa_hz"] = round(1000 * len(vaos) / sum(vaos), 1)
    return prontas


TEM: dict[str, Callable[[Lado], bool]] = {
    "corpo": lambda x: bool(x.descritor), "entrada": lambda x: any(x.trechos), "escritos": lambda x: bool(x.escritos)}
CONTA = {"corpo": do_corpo, "entrada": da_entrada, "escritos": dos_escritos}


def comparar(a: Lado, b: Lado, partes: Sequence[str] = PARTES) -> dict[str, Any]:
    if a.modelo != b.modelo or a.transporte != b.transporte:
        raise ValueError(f"{a.modelo} no {a.transporte} contra {b.modelo} no {b.transporte}")
    medidas = [p for p in partes if TEM[p](a) and TEM[p](b)]
    fora = {p: d for p in medidas if (d := CONTA[p](a, b))}
    faltam = [f"{p}: falta num dos lados" for p in partes if p not in medidas]
    return {"veredito": REPROVOU if fora else NAO_MEDIDO if faltam else PASSOU, "diferencas": fora,
            "nao_medido": faltam, "normalizado": {p: NORMAS[p] for p in medidas},
            "distribuicoes": {"a": distribuicoes(a), "b": distribuicoes(b)}, "origens": {"a": a.origem, "b": b.origem}}


def conferir(aparelho: Sequence[Lado], modelo: Lado, partes: Sequence[str], cenario: str, onde: str,
             kernel: str) -> tuple[dict[str, Any], dict[str, Any]]:
    caminho = next(CENARIOS.glob(f"**/{cenario}.json"), None)
    if caminho is None:
        raise ValueError(f"cenário que não existe: {cenario}")
    if fora := [lado.origem for lado in aparelho if not lado.origem.startswith(CAPTURA_REAL)]:
        raise ValueError(f"o recibo do aparelho pede fita de «{CAPTURA_REAL}», e esta é de «{fora[0]}»")
    if {(x.modelo, x.transporte) for x in ler_cenario(caminho).mesa} != {(modelo.modelo, modelo.transporte)}:
        raise ValueError(f"os controles de {cenario} não são todos {modelo.modelo} no {modelo.transporte}")
    if not modelo.origem.startswith(VIRTUAL):
        raise ValueError(f"a última fita é a do modelo, e esta é de «{modelo.origem}»")
    if modelo.produto != (produto := soma_do_modelo()):
        raise ValueError("a fita do modelo não é do modelo de agora: grave-a de novo pelo operar.py")
    voltas = [comparar(lado, modelo, partes) for lado in aparelho]
    versoes = [versao_do_firmware(lado.respostas.get(0x20)) for lado in aparelho]
    for volta, versao in zip(voltas, versoes, strict=True):
        if versao is None:
            volta["veredito"] = NAO_MEDIDO
            volta["nao_medido"].append("firmware: a fita do aparelho não traz a resposta 0x20")
    lidas = {versao for versao in versoes if versao is not None}
    if len(lidas) > 1:
        raise ValueError("as fitas do aparelho trazem firmwares diferentes")
    ditos = {volta["veredito"] for volta in voltas}
    veredito = next(x for x in (REPROVOU, NAO_MEDIDO, PASSOU) if x in ditos)
    firmware = f"0x{lidas.pop():04x}" if lidas else ""
    return {"veredito": veredito, "voltas": voltas}, {
        "cenario": cenario, "soma": soma_do_cenario(caminho.read_text(encoding="utf-8")), "lado": APARELHO,
        "produto": produto, "estado": DITO[veredito], "voltas": len(voltas), "data": date.today().isoformat(),
        "onde": f"{onde}: {', '.join(partes)}", "kernel": kernel, "firmware": firmware}


def guardar(recibo: dict[str, Any]) -> str:
    if not (commit := o_commit()):
        return "sem recibo: há mudança sem commit, e o recibo só vale para um commit"
    guardar_recibos([{**recibo, "commit": commit}], recibos_das_voltas())
    return f"recibo de {recibo['cenario']} do lado {APARELHO}: {recibo['estado']}, {recibo['voltas']} volta(s)"


def main(argumentos: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="põe dois controles lado a lado: a fita do gravador.py ou o operar.json")
    ap.add_argument("lados", nargs="+", type=Path, help="as fitas do aparelho e, por último, a do modelo")
    ap.add_argument("--lugares", nargs=2, type=int, default=(1, 1))
    ap.add_argument("--partes", default=",".join(PARTES))
    ap.add_argument("--cenario", help="grava o recibo do aparelho para este cenário")
    ap.add_argument("--instrumento", default="gravador", help="com que o aparelho foi lido")
    ap.add_argument("--kernel", help="o kernel de onde o aparelho foi lido (uname -r); a fita não o traz")
    pedido = ap.parse_args(argumentos)
    if len(pedido.lados) < 2 or (len(pedido.lados) > 2 and not pedido.cenario):
        ap.error("são dois lados; mais de uma fita do aparelho só com --cenario")
    if pedido.cenario and not pedido.kernel:
        ap.error("--cenario pede --kernel")
    try:
        partes = pedido.partes.split(",")
        if fora := sorted({*partes} - {*PARTES}):
            raise ValueError(f"parte que não existe: {', '.join(fora)}")
        fitas = pedido.lados[:-1]
        if len({c.read_bytes() for c in fitas}) < len(fitas):
            raise ValueError("a mesma fita do aparelho veio duas vezes")
        aparelho, modelo = [ler_o_lado(c, pedido.lugares[0]) for c in fitas], ler_o_lado(pedido.lados[-1], pedido.lugares[1])
        if pedido.cenario:
            resultado, recibo = conferir(aparelho, modelo, partes, pedido.cenario, pedido.instrumento, pedido.kernel)
            print(guardar(recibo), file=sys.stderr)
        else:
            resultado = comparar(aparelho[0], modelo, partes)
    except (OSError, ValueError, KeyError) as erro:
        print(json.dumps({"veredito": "invalido", "porque": f"{type(erro).__name__}: {erro}"}, ensure_ascii=False))
        return INVALIDO
    print(json.dumps(resultado, ensure_ascii=False, indent=1))
    return SAIDA[resultado["veredito"]]


if __name__ == "__main__":
    raise SystemExit(main())
