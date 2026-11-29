#!/usr/bin/env python3
"""a_sincronia_com_a_tv.py — o tato chega antes ou depois do som da TV, e por quantos ms.

A-SINCRONIA-COM-A-TV-SE-MEDE-01 (29/11/2026). A latência do tato
(`docs/protocol/latencia-do-tato.md`) vai da escrita do relatório ao motor e não diz nada sobre
a TV. Este instrumento junta as duas pontas do mesmo clique.

O QUE ELE FAZ
-------------
Cada clique tem UM carimbo (`time.time()`, `CLOCK_REALTIME`), tirado no instante em que o clique
sai para o HDMI e para o controle pelo mesmo fluxo. De fora vêm duas medidas daquele clique:

- o som da TV, gravado pelo microfone de OUTRO DualSense parado perto da TV (um WAV PCM de 16 bits
  e o instante em que a gravação começou). O instante em que o som sai do ruído, menos o carimbo e
  menos a latência declarada do gravador, é o atraso da TV;
- o giro do controle que toca, gravado do nó «Motion Sensors» dele durante os mesmos cliques (um
  JSON de quadros `[t, x, y, z]`, `t` no `CLOCK_REALTIME` do evdev, em graus por segundo). O tato
  de cada clique é o primeiro desvio do giro, pelo método de `latencia_do_tato.py`, MENOS o carimbo
  DAQUELE clique: as duas pontas contam do mesmo carimbo. O número da tabela do tato (da escrita do
  relatório ao motor, com o daemon parado) não serve aqui: ele deixa de fora o caminho do som do
  jogo até a escrita, e a diferença penderia para «o controle chega antes».

A diferença `tato - TV` por clique diz se o controle chega depois (positivo) ou antes (negativo)
da TV. Mediana e p95 saem pelo mesmo `resumir` do ensaio do tato.

O QUE ELE RECUSA
----------------
Sem `--latencia-do-gravador-ms` (instrumento que não declara o próprio atraso produz alarme
falso); com jogo aberto no estado do daemon, pela Steam (`jogo_steam`) ou por outro lançador
(`game_signal`); quando o estado não sabe dizer se há jogo (`jogo_steam` ainda sem leitura, sinal
de jogo que não é `daemon`); com menos de dois controles ligados (um grava, outro toca); sem o
estado (`--estado`, o JSON de `daemon.state_full` guardado por quem coordena). Nunca fala com o
daemon, nunca escreve no aparelho: só lê arquivos.

O QUE A MEDIDA NÃO É
--------------------
Nenhum ajuste de atraso nasce da medida: o número só diz de que lado o controle chega.
"""

from __future__ import annotations

import argparse
import json
import statistics
import struct
import sys
import wave
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from importlib import util as _util
from pathlib import Path
from typing import Any

_AQUI = Path(__file__).resolve().parent

JANELA_DO_RUIDO_S = 0.100
JANELA_DO_CLIQUE_S = 0.500
QUADRO_S = 0.001
FATOR_DO_RUIDO = 6.0
PISO_DO_LIMIAR = 0.01
CONFIRMAM_DE_TRES = 2
CONTROLES_MINIMOS = 2

RC_RECUSADO = 2
RC_SEM_MEDICAO = 4

RECUSA_SEM_GRAVADOR = (
    "sem --latencia-do-gravador-ms: o instrumento que não declara o próprio atraso produz alarme falso"
)
RECUSA_JOGO = "há jogo aberto: o ensaio mexe no som e o jogo mediria outra coisa"
RECUSA_JOGO_INCERTO = (
    "o estado não sabe dizer se há jogo aberto (jogo_steam sem leitura ou sinal de jogo fora de"
    " daemon): sem saber, não mede"
)
RECUSA_SEM_ESTADO = "sem --estado: não sei se há jogo aberto nem quantos controles estão ligados"
RECUSA_POUCOS_CONTROLES = (
    "preciso de dois controles ligados: um grava a TV e o outro toca o clique"
)


class SemMedicao(Exception):
    """A gravação ou a lista de tato não permite medir."""


def _do_tato() -> Any:
    spec = _util.spec_from_file_location("latencia_do_tato", _AQUI / "latencia_do_tato.py")
    assert spec is not None and spec.loader is not None
    modulo = _util.module_from_spec(spec)
    sys.modules.setdefault("latencia_do_tato", modulo)
    spec.loader.exec_module(modulo)
    return modulo


@dataclass(frozen=True)
class Gravacao:
    amostras: Sequence[float]
    taxa: int
    inicio_s: float


def ler_o_wav(caminho: Path, inicio_s: float) -> Gravacao:
    """O primeiro canal de um WAV PCM de 16 bits, em -1..1."""
    with wave.open(str(caminho), "rb") as arq:
        if arq.getsampwidth() != 2:
            raise SemMedicao("o WAV precisa ser PCM de 16 bits")
        canais, taxa, quadros = arq.getnchannels(), arq.getframerate(), arq.getnframes()
        bruto = arq.readframes(quadros)
    todas = struct.unpack(f"<{len(bruto) // 2}h", bruto)
    return Gravacao([v / 32768.0 for v in todas[::canais]], taxa, inicio_s)


def envoltoria(amostras: Sequence[float], taxa: int) -> list[float]:
    """O pico absoluto de cada quadro de 1 ms."""
    passo = max(1, round(QUADRO_S * taxa))
    return [
        max((abs(v) for v in amostras[i:i + passo]), default=0.0)
        for i in range(0, len(amostras), passo)
    ]


def _quadro_do_instante(instante_s: float, g: Gravacao) -> int:
    return round((instante_s - g.inicio_s) / QUADRO_S)


def instante_do_som(g: Gravacao, carimbo_s: float) -> float | None:
    """O instante absoluto em que o som sai do ruído depois do carimbo; ``None`` se não sai.

    O ruído é a envoltória dos `JANELA_DO_RUIDO_S` ANTES do carimbo; o limiar é
    `max(PISO_DO_LIMIAR, média + 6 desvios)`, nunca zero; vale quando dois de três quadros
    seguidos o passam, dentro de `JANELA_DO_CLIQUE_S`.
    """
    env = envoltoria(g.amostras, g.taxa)
    fim_do_ruido = _quadro_do_instante(carimbo_s, g)
    inicio_do_ruido = fim_do_ruido - round(JANELA_DO_RUIDO_S / QUADRO_S)
    if inicio_do_ruido < 0 or fim_do_ruido > len(env):
        raise SemMedicao("a gravação não cobre o ruído de antes do carimbo")
    base = env[inicio_do_ruido:fim_do_ruido]
    limiar = max(PISO_DO_LIMIAR, statistics.fmean(base) + FATOR_DO_RUIDO * statistics.pstdev(base))
    fim = min(len(env), fim_do_ruido + round(JANELA_DO_CLIQUE_S / QUADRO_S))
    for i in range(fim_do_ruido, fim - 2):
        if sum(1 for v in env[i:i + 3] if v > limiar) >= CONFIRMAM_DE_TRES and env[i] > limiar:
            return g.inicio_s + i * QUADRO_S
    return None


def atrasos_da_tv_ms(
    g: Gravacao, carimbos_s: Sequence[float], gravador_ms: float,
) -> list[float | None]:
    """O atraso do som da TV por clique: chegada - carimbo - latência declarada do gravador."""
    saida: list[float | None] = []
    for carimbo in carimbos_s:
        instante = instante_do_som(g, carimbo)
        saida.append(None if instante is None else (instante - carimbo) * 1000.0 - gravador_ms)
    return saida


def ler_o_giro(caminho: Path) -> list[Any]:
    """Os quadros do giro do controle que toca: um JSON de ``[t, x, y, z]`` por quadro."""
    tato = _do_tato()
    bruto = json.loads(caminho.read_text(encoding="utf-8"))
    try:
        return [tato.Quadro(float(t), float(x), float(y), float(z)) for t, x, y, z in bruto]
    except (TypeError, ValueError) as erro:
        raise SemMedicao(f"o giro precisa ser uma lista de [t, x, y, z]: {erro}") from erro


def tato_por_clique_ms(quadros: Sequence[Any], carimbos_s: Sequence[float]) -> list[float | None]:
    """O tato de cada clique: o primeiro desvio do giro MENOS o carimbo daquele clique.

    A linha de base é o giro de antes do carimbo (``linha_de_base`` do ensaio do tato); o desvio
    só vale até ``JANELA_DO_CLIQUE_S`` depois do carimbo ou até o carimbo seguinte. Sem desvio, o
    clique é ``None``, nunca zero.
    """
    tato = _do_tato()
    saida: list[float | None] = []
    for i, carimbo in enumerate(carimbos_s):
        antes = [q for q in quadros if carimbo - tato.JANELA_DO_RUIDO_S <= q.t < carimbo]
        base = tato.linha_de_base(antes)
        fim = carimbo + JANELA_DO_CLIQUE_S
        if i + 1 < len(carimbos_s):
            fim = min(fim, carimbos_s[i + 1])
        achado = tato.primeiro_desvio(quadros, base, carimbo, fim)
        saida.append(None if achado is None else (achado - carimbo) * 1000.0)
    return saida


def diferencas_ms(
    tato_ms: Sequence[float | None], tv_ms: Sequence[float | None],
) -> list[float | None]:
    """`tato - TV` por clique; clique sem um dos lados não entra, e zero nunca o substitui."""
    if len(tato_ms) != len(tv_ms):
        raise SemMedicao(
            f"{len(tato_ms)} medidas de tato para {len(tv_ms)} da TV: o clique tem de ser o mesmo"
        )
    return [
        None if t is None or v is None else t - v for t, v in zip(tato_ms, tv_ms, strict=True)
    ]


def veredito(mediana_ms: float | None) -> str:
    if mediana_ms is None:
        return "sem medida"
    if mediana_ms > 0:
        return "o controle chega depois da TV"
    if mediana_ms < 0:
        return "o controle chega antes da TV"
    return "o controle e a TV chegam juntos"


def linha_da_tabela(
    transporte: str, controle: str, condicao: str, tv: Any, tato: Any, dif: Any,
) -> str:
    def par(r: Any) -> str:
        if r.mediana_ms is None:
            return "sem medida"
        return f"{r.mediana_ms:.1f} / {r.p95_ms:.1f} ms"

    return (
        f"| {transporte} | {controle} | {condicao} | {dif.lidos} de {dif.toques} | {par(tv)} | "
        f"{par(tato)} | {par(dif)} | {veredito(dif.mediana_ms)} |"
    )


CABECALHO_DA_TABELA = (
    "| transporte | controle | condição | cliques lidos | TV (mediana / p95) | tato (mediana / p95) "
    "| tato - TV (mediana / p95) | leitura |\n| --- | --- | --- | --- | --- | --- | --- | --- |"
)


def recusas(
    estado: Mapping[str, Any] | None, gravador_ms: float | None,
) -> list[str]:
    """Os motivos para NÃO medir; lista vazia = pode medir."""
    motivos: list[str] = []
    if gravador_ms is None:
        motivos.append(RECUSA_SEM_GRAVADOR)
    if estado is None:
        motivos.append(RECUSA_SEM_ESTADO)
        return motivos
    jogo = estado.get("jogo_steam")
    sinal = estado.get("game_signal")
    autoridade = sinal.get("authority") if isinstance(sinal, dict) else None
    appid = jogo.get("appid") if isinstance(jogo, dict) else None
    tem_appid = isinstance(appid, int) and not isinstance(appid, bool) and appid > 0
    if tem_appid or autoridade == "game":
        motivos.append(RECUSA_JOGO)
    elif not (isinstance(jogo, dict) and jogo.get("lido") is True) or autoridade != "daemon":
        motivos.append(RECUSA_JOGO_INCERTO)
    ligados = [
        c for c in estado.get("controllers") or []
        if isinstance(c, dict) and c.get("connected") is True
    ]
    if len(ligados) < CONTROLES_MINIMOS:
        motivos.append(RECUSA_POUCOS_CONTROLES)
    return motivos


def _json(caminho: str) -> Any:
    return json.loads(Path(caminho).read_text(encoding="utf-8"))


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--estado", help="JSON de daemon.state_full, guardado por quem coordena")
    ap.add_argument("--carimbos", required=True, help="JSON: os time.time() de cada clique")
    ap.add_argument("--gravacao", required=True, help="WAV PCM 16 bits do microfone do outro controle")
    ap.add_argument("--inicio-da-gravacao", type=float, required=True, help="time.time() do início")
    ap.add_argument("--latencia-do-gravador-ms", type=float)
    ap.add_argument(
        "--giro", required=True,
        help="JSON: os quadros [t, x, y, z] do giro do controle que toca, nos mesmos cliques",
    )
    ap.add_argument("--transporte", default="?")
    ap.add_argument("--controle", default="?")
    ap.add_argument("--condicao", default="sem ponte")
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    a = _parser().parse_args(argv)
    estado = _json(a.estado) if a.estado else None
    motivos = recusas(estado, a.latencia_do_gravador_ms)
    if motivos:
        for motivo in motivos:
            print(f"RECUSADO: {motivo}")
        return RC_RECUSADO
    tato = _do_tato()
    try:
        carimbos = [float(v) for v in _json(a.carimbos)]
        tv_ms = atrasos_da_tv_ms(
            ler_o_wav(Path(a.gravacao), a.inicio_da_gravacao), carimbos, a.latencia_do_gravador_ms,
        )
        tato_ms = tato_por_clique_ms(ler_o_giro(Path(a.giro)), carimbos)
        dif = diferencas_ms(tato_ms, tv_ms)
    except (SemMedicao, tato.SemMedicao, OSError, ValueError) as erro:
        print(f"SEM MEDIÇÃO: {erro}")
        return RC_SEM_MEDICAO
    print(CABECALHO_DA_TABELA)
    print(linha_da_tabela(
        a.transporte, a.controle, a.condicao,
        tato.resumir(tv_ms), tato.resumir(tato_ms), tato.resumir(dif),
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
