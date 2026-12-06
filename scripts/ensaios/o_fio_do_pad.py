#!/usr/bin/env python3
"""o_fio_do_pad.py — o atraso relativo do pad virtual e o custo por fio do serviço, só lendo.

    python3 -I o_fio_do_pad.py --nos auto --segundos 60 [--json saida.json]
    python3 -I o_fio_do_pad.py --pid <serviço> --fios 120 [--nos auto] [--json saida.json]

O atraso é o do kernel menos o carimbo do aparelho, com o piso de cada janela de 1 s como zero: não é latência
absoluta. A medida confere a si mesma (cgroup estrangulado, ``SYN_DROPPED``, quadro sem carimbo) e diz «MEDIDA
INVÁLIDA» na primeira linha quando ficou cega. Nunca abre nó físico, nunca escreve em nó, nunca anexa a processo.
O-FIO-DO-PAD-TEM-UM-MEDIDOR-01.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import selectors
import struct
import sys
import time
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

MARCA_DO_PHYS = "hefesto-vpad"
MARCA_DO_UNIQ = "02:fe"
MARCA_DO_SERIAL = "hefesto-pad-"
NOME_DO_NO = "Motion Sensors"

EV_SYN, SYN_REPORT, SYN_DROPPED = 0, 0, 3
EV_MSC, MSC_TIMESTAMP = 4, 5
_EVENTO = struct.Struct("llHHi")
_U32 = 1 << 32
PISO_DO_BURACO_MS = 15.0
TOLERANCIA_SIMULTANEO_MS = 2.0

O_QUE_MEDE = "atraso relativo do pad virtual (kernel − carimbo do aparelho), não a latência absoluta"


@dataclass
class Quadros:
    """Os quadros inteiros de um nó: ``(kernel_us, carimbo_u32)``, mais o que se descartou."""

    lista: list[tuple[int, int]] = field(default_factory=list)
    descartados: int = 0
    sem_carimbo: int = 0


def desenrolar(carimbos: Iterable[int]) -> list[int]:
    """Os carimbos u32 em µs como uma linha que só sobe: cada volta do contador soma 2³²."""
    saida: list[int] = []
    voltas = 0
    anterior: int | None = None
    for c in carimbos:
        c &= _U32 - 1
        if anterior is not None and c < anterior - _U32 // 2:
            voltas += 1
        anterior = c
        saida.append(c + voltas * _U32)
    return saida


def quadros(eventos: Iterable[tuple[int, int, int, int]]) -> Quadros:
    """``(kernel_us, tipo, código, valor)`` em quadros; depois de um ``SYN_DROPPED`` tudo até o próximo ``SYN_REPORT`` sai."""
    q = Quadros()
    carimbo: int | None = None
    descartando = False
    for t, tipo, codigo, valor in eventos:
        if tipo == EV_SYN and codigo == SYN_DROPPED:
            q.descartados += 1
            descartando = True
            carimbo = None
        elif tipo == EV_MSC and codigo == MSC_TIMESTAMP:
            carimbo = valor & (_U32 - 1)
        elif tipo == EV_SYN and codigo == SYN_REPORT:
            if descartando:
                descartando = False
            elif carimbo is None:
                q.sem_carimbo += 1
            else:
                q.lista.append((t, carimbo))
            carimbo = None
    return q


def _pct(ordenados: Sequence[float], p: float) -> float:
    if not ordenados:
        return 0.0
    i = min(len(ordenados) - 1, max(0, round(p / 100.0 * (len(ordenados) - 1))))
    return ordenados[i]


def atrasos(lista: Sequence[tuple[int, int]], janela_s: float = 1.0) -> list[float]:
    """O atraso de cada quadro em ms, com o menor ``kernel − carimbo`` de cada janela como zero."""
    if not lista:
        return []
    desenrolados = desenrolar(c for _t, c in lista)
    t0 = lista[0][0]
    janela_us = janela_s * 1e6
    por_janela: dict[int, list[int]] = {}
    for (t, _c), c in zip(lista, desenrolados, strict=True):
        por_janela.setdefault(int((t - t0) // janela_us), []).append(t - c)
    saida: list[float] = []
    for diferencas in por_janela.values():
        piso = min(diferencas)
        saida.extend((d - piso) / 1000.0 for d in diferencas)
    return saida


def estatisticas(lista: Sequence[tuple[int, int]], janela_s: float = 1.0) -> dict[str, float]:
    """Quadros/s, atraso p50/p99/p99,9/máx e intervalo p50/p99/máx, em ms."""
    a = sorted(atrasos(lista, janela_s))
    intervalos = sorted((lista[i][0] - lista[i - 1][0]) / 1000.0 for i in range(1, len(lista)))
    duracao = (lista[-1][0] - lista[0][0]) / 1e6 if len(lista) > 1 else 0.0
    return {
        "quadros": float(len(lista)),
        "quadros_por_s": round(len(lista) / duracao, 1) if duracao else 0.0,
        "atraso_p50_ms": round(_pct(a, 50), 3),
        "atraso_p99_ms": round(_pct(a, 99), 3),
        "atraso_p999_ms": round(_pct(a, 99.9), 3),
        "atraso_max_ms": round(a[-1], 3) if a else 0.0,
        "intervalo_p50_ms": round(_pct(intervalos, 50), 3),
        "intervalo_p99_ms": round(_pct(intervalos, 99), 3),
        "intervalo_max_ms": round(intervalos[-1], 3) if intervalos else 0.0,
    }


def buracos(lista: Sequence[tuple[int, int]], piso_ms: float = PISO_DO_BURACO_MS) -> list[tuple[int, float]]:
    """``(kernel_us do quadro antes, ms)`` de cada intervalo acima do piso."""
    return [
        (lista[i - 1][0], (lista[i][0] - lista[i - 1][0]) / 1000.0)
        for i in range(1, len(lista))
        if (lista[i][0] - lista[i - 1][0]) / 1000.0 > piso_ms
    ]


def simultaneos(
    por_no: Mapping[str, Sequence[tuple[int, float]]], tolerancia_ms: float = TOLERANCIA_SIMULTANEO_MS
) -> list[int]:
    """O começo dos buracos que aconteceram em todos os nós ao mesmo tempo (± tolerância)."""
    nos = [list(b) for b in por_no.values()]
    if len(nos) < 2:
        return []
    tol = tolerancia_ms * 1000.0
    return [t for t, _ms in nos[0] if all(any(abs(t - u) <= tol for u, _ in outro) for outro in nos[1:])]


def _ler_cpu_stat(texto: str) -> dict[str, int]:
    saida: dict[str, int] = {}
    for linha in texto.splitlines():
        partes = linha.split()
        if len(partes) == 2 and partes[1].lstrip("-").isdigit():
            saida[partes[0]] = int(partes[1])
    return saida


def estrangulado(antes: Mapping[str, str] | str, depois: Mapping[str, str] | str) -> dict[str, int]:
    """Quantos períodos cada cgroup (o próprio e os de cima) ficou estrangulado entre as duas fotos do ``cpu.stat``."""
    a = {"": antes} if isinstance(antes, str) else dict(antes)
    d = {"": depois} if isinstance(depois, str) else dict(depois)
    saida: dict[str, int] = {}
    for grupo, texto in d.items():
        subiu = _ler_cpu_stat(texto).get("nr_throttled", 0) - _ler_cpu_stat(a.get(grupo, "")).get("nr_throttled", 0)
        if subiu > 0:
            saida[grupo] = subiu
    return saida


def foto_do_cgroup(raiz_proc: str = "/proc", raiz_cgroup: str = "/sys/fs/cgroup") -> dict[str, str]:
    """O ``cpu.stat`` do cgroup deste processo e de cada um acima dele."""
    try:
        linha = next(x for x in Path(raiz_proc, "self", "cgroup").read_text().splitlines() if x.startswith("0::"))
    except (OSError, StopIteration):
        return {}
    caminho = Path(linha[3:].strip().lstrip("/"))
    saida: dict[str, str] = {}
    for grupo in [caminho, *caminho.parents]:
        try:
            saida["/" + str(grupo).strip(".")] = Path(raiz_cgroup, grupo, "cpu.stat").read_text()
        except OSError:
            continue
    return saida


def _ler(caminho: Path) -> str:
    try:
        return caminho.read_text(errors="replace")
    except OSError:
        return ""


def _campos_do_stat(texto: str) -> tuple[str, list[str]]:
    abre, fecha = texto.find("("), texto.rfind(")")
    return texto[abre + 1 : fecha], texto[fecha + 2 :].split()


def _foto_de_tarefa(pasta: Path) -> dict[str, float | str] | None:
    stat = _ler(pasta / "stat")
    if not stat:
        return None
    nome, campos = _campos_do_stat(stat)
    status = {k: v.strip() for k, _, v in (x.partition(":") for x in _ler(pasta / "status").splitlines())}
    sched = [*_ler(pasta / "schedstat").split(), "0", "0"][:2]
    try:
        return {
            "nome": nome,
            "ticks": float(int(campos[11]) + int(campos[12])),
            "voluntarias": float(status.get("voluntary_ctxt_switches", "0") or 0),
            "involuntarias": float(status.get("nonvoluntary_ctxt_switches", "0") or 0),
            "exec_ns": float(sched[0]),
            "espera_ns": float(sched[1]),
            "nice": float(campos[16]),
        }
    except (IndexError, ValueError):
        return None


def foto_dos_fios(pid: int, raiz_proc: str = "/proc") -> dict[str, dict[str, float | str]]:
    """Uma foto de cada fio (``task/<tid>``) e de cada filho (``filho:<pid>``, com o ``argv`` resumido)."""
    saida: dict[str, dict[str, float | str]] = {}
    tarefas = Path(raiz_proc, str(pid), "task")
    try:
        tids = sorted(os.listdir(tarefas))
    except OSError:
        return saida
    filhos: set[str] = set()
    for tid in tids:
        foto = _foto_de_tarefa(tarefas / tid)
        if foto is not None:
            saida[tid] = foto
        filhos.update(_ler(tarefas / tid / "children").split())
    for filho in sorted(filhos):
        foto = _foto_de_tarefa(Path(raiz_proc, filho))
        if foto is not None:
            argv = Path(raiz_proc, filho, "cmdline")
            partes = [p for p in _ler(argv).split("\0") if p][:3]
            foto["nome"] = " ".join(os.path.basename(p) if i == 0 else p for i, p in enumerate(partes))[:60]
            saida[f"filho:{filho}"] = foto
    return saida


def fios(
    antes: Mapping[str, Mapping[str, float | str]],
    depois: Mapping[str, Mapping[str, float | str]],
    segundos: float,
    tiques_por_s: float | None = None,
) -> list[dict[str, float | str]]:
    """Por fio vivo no fim: CPU em % de um núcleo, trocas/s (as duas), exec e espera em ms/s, e o nice; ordenado pela CPU."""
    hz = tiques_por_s or float(os.sysconf("SC_CLK_TCK"))
    linhas: list[dict[str, float | str]] = []
    for chave, fim in depois.items():
        comeco = antes.get(chave, {})

        def delta(campo: str, fim: Mapping[str, float | str] = fim, comeco: Mapping[str, float | str] = comeco) -> float:
            return float(fim.get(campo, 0)) - float(comeco.get(campo, 0))

        linhas.append({
            "id": chave,
            "nome": fim["nome"],
            "cpu_pct": round(delta("ticks") / hz / segundos * 100.0, 2),
            "trocas_s": round((delta("voluntarias") + delta("involuntarias")) / segundos, 1),
            "exec_ms_s": round(delta("exec_ns") / 1e6 / segundos, 2),
            "espera_ms_s": round(delta("espera_ns") / 1e6 / segundos, 2),
            "nice": fim.get("nice", 0),
            "nasceu_no_meio": chave not in antes,
        })
    linhas.sort(key=lambda x: -float(x["cpu_pct"]))
    return linhas


def _subir_ate(pasta: Path, nome: str) -> str:
    for p in [pasta, *pasta.parents]:
        texto = _ler(p / nome).strip()
        if texto:
            return texto
    return ""


def e_do_pad_nosso(device: Path) -> bool:
    """O nó de entrada traz uma das marcas que só o pad virtual escreve (``pad_usb``)."""
    real = device.resolve()
    phys = _ler(real / "phys").strip()
    uniq = _ler(real / "uniq").strip().lower()
    uevent = _subir_ate(real, "uevent")
    return (
        phys.startswith(MARCA_DO_PHYS)
        or uniq.startswith(MARCA_DO_UNIQ)
        or f"HID_PHYS={MARCA_DO_PHYS}" in uevent
        or _subir_ate(real, "serial").startswith(MARCA_DO_SERIAL)
    )


def nos_do_pad(raiz_sys: str = "/sys/class/input") -> list[str]:
    """Os ``/dev/input/eventN`` «Motion Sensors» dos pads virtuais."""
    saida = []
    for ev in sorted(Path(raiz_sys).glob("event*"), key=lambda p: int(p.name[5:] or 0)):
        if NOME_DO_NO in _ler(ev / "device" / "name") and e_do_pad_nosso(ev / "device"):
            saida.append(f"/dev/input/{ev.name}")
    return saida


def ler_nos(nos: Sequence[str], segundos: float) -> dict[str, list[tuple[int, int, int, int]]]:
    """Os eventos crus de cada nó por ``segundos``, só lendo (nada de grab, nada de escrita)."""
    eventos: dict[str, list[tuple[int, int, int, int]]] = {n: [] for n in nos}
    with contextlib.ExitStack() as pilha:
        sel = pilha.enter_context(selectors.DefaultSelector())
        for no in nos:
            arquivo = pilha.enter_context(open(no, "rb", buffering=0))
            os.set_blocking(arquivo.fileno(), False)
            sel.register(arquivo, selectors.EVENT_READ, no)
        fim = time.monotonic() + segundos
        while (falta := fim - time.monotonic()) > 0:
            for chave, _ in sel.select(min(falta, 0.5)):
                bruto = chave.fileobj.read(_EVENTO.size * 256) or b""  # type: ignore[union-attr]
                for s, us, tipo, codigo, valor in _EVENTO.iter_unpack(bruto[: len(bruto) - len(bruto) % _EVENTO.size]):
                    eventos[chave.data].append((s * 1_000_000 + us, tipo, codigo, valor))
    return eventos


def medir(
    eventos: Mapping[str, Iterable[tuple[int, int, int, int]]],
    cgroup_antes: Mapping[str, str],
    cgroup_depois: Mapping[str, str],
) -> dict[str, object]:
    """O resultado inteiro: por nó, os buracos simultâneos e o autoexame."""
    por_no: dict[str, dict[str, object]] = {}
    furos: dict[str, list[tuple[int, float]]] = {}
    descartados = sem_carimbo = 0
    for no, evs in eventos.items():
        q = quadros(evs)
        descartados += q.descartados
        sem_carimbo += q.sem_carimbo
        furos[no] = buracos(q.lista)
        por_no[no] = {
            **estatisticas(q.lista),
            "syn_dropped": q.descartados,
            "sem_carimbo": q.sem_carimbo,
            "buracos": [{"hora": time.strftime("%H:%M:%S", time.localtime(t / 1e6)), "ms": ms} for t, ms in furos[no]],
        }
    apertos = estrangulado(cgroup_antes, cgroup_depois)
    motivos = []
    if apertos:
        motivos.append("cgroup estrangulado: " + ", ".join(f"{g} {n} períodos" for g, n in apertos.items()))
    if descartados:
        motivos.append(f"{descartados} SYN_DROPPED (o leitor não acompanhou)")
    if sem_carimbo:
        motivos.append(f"{sem_carimbo} quadros sem MSC_TIMESTAMP")
    return {
        "o_que_mede": O_QUE_MEDE,
        "valida": not motivos,
        "motivos": motivos,
        "nos": por_no,
        "simultaneos": len(simultaneos(furos)),
    }


def resumo(resultado: Mapping[str, object], linhas_de_fios: Sequence[Mapping[str, object]] = ()) -> list[str]:
    """Até 10 linhas; a primeira diz «MEDIDA INVÁLIDA» quando o autoexame reprovou, senão o que se mede."""
    saida = []
    if not resultado.get("valida", True):
        saida.append("MEDIDA INVÁLIDA: " + "; ".join(resultado.get("motivos", [])))  # type: ignore[arg-type]
        saida.append("rode fora do cgroup limitado: systemd-run --user --scope -p CPUQuota= … ou num terminal da sessão gráfica")
    saida.append(str(resultado.get("o_que_mede", O_QUE_MEDE)))
    for no, n in dict(resultado.get("nos", {})).items():  # type: ignore[call-overload]
        saida.append(
            f"{no}: {n['quadros_por_s']}/s atraso p50 {n['atraso_p50_ms']} p99 {n['atraso_p99_ms']} "
            f"p99,9 {n['atraso_p999_ms']} máx {n['atraso_max_ms']} ms; buracos>15ms {len(n['buracos'])}"
        )
    if resultado.get("nos"):
        saida.append(f"buracos simultâneos em todos os nós: {resultado.get('simultaneos', 0)}")
    if linhas_de_fios:
        total = sum(float(x["cpu_pct"]) for x in linhas_de_fios)
        saida.append(f"serviço: {total:.1f}% de um núcleo em {len(linhas_de_fios)} fios e filhos")
        for x in linhas_de_fios[: max(0, 10 - len(saida))]:
            saida.append(
                f"  {x['nome']}: {x['cpu_pct']}% {x['trocas_s']} trocas/s espera {x['espera_ms_s']} ms/s nice {x['nice']}"
            )
    return saida[:10]


def principal(argv: Sequence[str] | None = None) -> int:
    """A linha de comando."""
    ap = argparse.ArgumentParser(description=O_QUE_MEDE)
    ap.add_argument("--nos", default="", help="«auto» ou nós /dev/input/eventN separados por vírgula")
    ap.add_argument("--segundos", type=float, default=60.0)
    ap.add_argument("--pid", type=int)
    ap.add_argument("--fios", type=float, help="segundos da medida por fio do --pid (vale também para os nós)")
    ap.add_argument("--json")
    ap.add_argument("--raiz-proc", default="/proc")
    a = ap.parse_args(argv)
    segundos = a.fios if a.fios else a.segundos
    nos = nos_do_pad() if a.nos == "auto" else [n for n in a.nos.split(",") if n]
    if not nos and not a.pid:
        print("nenhum nó do pad virtual e nenhum --pid: nada a medir", file=sys.stderr)
        return 2
    antes_fios = foto_dos_fios(a.pid, a.raiz_proc) if a.pid else {}
    cgroup_antes = foto_do_cgroup(a.raiz_proc)
    t0 = time.monotonic()
    eventos = ler_nos(nos, segundos) if nos else {}
    if not nos:
        time.sleep(segundos)
    decorrido = time.monotonic() - t0
    resultado = medir(eventos, cgroup_antes, foto_do_cgroup(a.raiz_proc))
    linhas = fios(antes_fios, foto_dos_fios(a.pid, a.raiz_proc), decorrido) if a.pid else []
    resultado["fios"] = linhas
    if a.json:
        Path(a.json).write_text(json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(resumo(resultado, linhas)))
    return 0 if resultado["valida"] else 1


if __name__ == "__main__":
    sys.exit(principal())
