from __future__ import annotations

import argparse
import errno
import gc
import importlib.util
import json
import math
import os
import queue
import random
import re
import shutil
import statistics
import struct
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import replace
from functools import partial
from pathlib import Path
from types import ModuleType
from typing import Any, ClassVar

from bancada import casa, controle, jogo, olhos, som, tela
from bancada.contrato import RAIZ, Cenario, Leitura, Passo

SUMIU = (errno.ENODEV, errno.ENOENT)
PISO_DA_PAUSA_S = 0.008
PASSO_DA_ENTRADA_S = 0.004
PASSO_DA_TESTEMUNHA_S = 0.002
ATRASO_DA_MAQUINA = struct.Struct("<dd")
LIMIAR_MS = 16.0
PRAZO_DO_APERTO_S = 1.0
FONTE_FORA_S = 0.05
APERTO_MAIS_LONGO_S = 0.2
DO_LUGAR = {1: ("cross", "l1", "dpad_up"), 2: ("circle", "r1", "dpad_down"),
            3: ("square", "l3", "dpad_left"), 4: ("triangle", "r3", "dpad_right")}
O_LUGAR_DO_BOTAO = {b: n for n, meus in DO_LUGAR.items() for b in meus}
DO_SERVIDOR = ("pipewire.service", "pipewire-pulse.service", "wireplumber.service")
BURACO_NO_DIARIO = re.compile(r"^([\d.]+) (?=.*\bjanela_s=(\d+)).*entrada_buraco_minuto\b(?=.*\bpior_ms=([\d.]+))")
QUADROS = RAIZ / "docs/process/ferramentas-da-leva/bancada-do-jogo/quadros.py"
BLOCO_DO_SOM_S = 10
TRECHO_DO_SOM_S = 60
FICA = {"fica.luz": "luz.barra", "fica.vibracao": "vibracao", "fica.gatilho.direito": "gatilho.direito",
        "fica.gatilho.esquerdo": "gatilho.esquerdo", "fica.jogador": "luz.jogador"}
REAGE = ("vibracao", "haptica", "luz.barra", "gatilho")


class EixosVivos(dict[str, int]):
    volta = 0

    def __getitem__(self, nome: str) -> int:
        if nome not in ("lx", "ry"):
            return super().__getitem__(nome)
        self.volta += nome == "lx"
        onda = math.sin(self.volta / 50) if nome == "lx" else math.cos(self.volta / 50)
        return (128 + round(100 * onda)) & ~1 | (self.volta & 1)


class Silencios:
    def __init__(self, diz: Callable[..., None]) -> None:
        self.diz = diz
        self.ultimo: dict[str, float] = {}
        self.contas: dict[str, int] = {}
        self.da_volta: dict[str, list[float]] = {}

    def juntar(self, quem: str, t: float) -> None:
        self.da_volta.setdefault(quem, []).append(t)

    def fechar_a_volta(self) -> None:
        for quem, chegadas in self.da_volta.items():
            for t in sorted(chegadas):
                self.chegou(quem, t)
        self.da_volta.clear()

    def chegou(self, quem: str, t: float) -> None:
        antes = self.ultimo.get(quem, t)
        self.ultimo[quem] = max(antes, t)
        self.contas[quem] = self.contas.get(quem, 0) + 1
        if t - antes > PISO_DA_PAUSA_S:
            self.diz("pausa", nome=quem, valor=antes, t=t)

    def contar(self, agora: float) -> None:
        for quem, quantos in self.contas.items():
            self.diz("conta", nome=quem, valor=quantos, t=agora)
        self.contas.clear()


def testemunhar(nucleo: int, saida: int, pai: int) -> None:
    os.sched_setaffinity(0, {nucleo})
    os.sched_setscheduler(0, os.SCHED_FIFO, os.sched_param(1))
    gc.disable()
    antes = time.monotonic()
    while os.getppid() == pai:
        time.sleep(PASSO_DA_TESTEMUNHA_S)
        agora = time.monotonic()
        if agora - antes > PASSO_DA_TESTEMUNHA_S + 0.001:
            os.write(saida, ATRASO_DA_MAQUINA.pack(antes, agora))
        antes = agora


def testemunhas() -> int:
    ouve, diz = os.pipe()
    pai = os.getpid()
    for nucleo in sorted(os.sched_getaffinity(0)):
        if os.fork() == 0:
            try:
                testemunhar(nucleo, diz, pai)
            finally:
                os._exit(0)
    os.close(diz)
    os.set_blocking(ouve, False)
    return ouve


def o_roubo() -> tuple[int, int]:
    contas = [int(n) for n in Path("/proc/stat").read_text(encoding="ascii").split("\n", 1)[0].split()[1:9]]
    return contas[7], sum(contas)


def quando_saiu(cru: bytes) -> int | None:
    inicio = {(0x01, 64): 1, (0x31, 78): 2}.get((cru[0], len(cru))) if cru else None
    return None if inicio is None else int(struct.unpack_from("<I", cru, inicio + 27)[0]) // 3


def horas_da_chegada(carimbos: Sequence[int], agora: float) -> list[float]:
    volta = (1 << 32) // 3
    return [agora - ((carimbos[-1] - c) % volta) / 1e6 for c in carimbos]


class Medidor(jogo.LeitorEvdev):
    def __init__(self, mede: str) -> None:
        super().__init__(jogo.dizer, tela=mede == "cursor")
        self.silencios = Silencios(self.diz)
        self.mede = mede
        self.entradas: dict[int, tuple[str, str]] = {}
        self.roubo = o_roubo()
        self.achados: queue.SimpleQueue[Callable[[], object]] = queue.SimpleQueue()
        self.sino, self.toca = os.pipe()
        self.procurando = False
        self.maquina = [testemunhas()] if olhos.na_maquina_virtual() else []
        gc.collect()
        gc.freeze()
        gc.disable()

    def revistar(self) -> None:
        if not self.procurando:
            self.procurando = True
            threading.Thread(target=self.procurar, args=(
                {a.path for a, _ in self._abertos.values()}, {no for no, _ in self.entradas.values()}), daemon=True).start()
        self.silencios.contar(time.monotonic())
        antes, self.roubo = self.roubo, o_roubo()
        self.diz("roubo", valor=round((self.roubo[0] - antes[0]) / max(1, self.roubo[1] - antes[1]), 3))

    def procurar(self, conhecidos: set[str], conhecidas: set[str]) -> None:
        try:
            if self.mede != "entrada":
                for aparelho, papel in self.os_novos(conhecidos):
                    self.achar(partial(self.entrar, aparelho, papel))
            for no, quem in entradas_fisicas():
                if no not in conhecidas:
                    try:
                        self.achar(partial(self.entradas.__setitem__, abrir_a_entrada(no), (no, quem)))
                    except (OSError, SystemExit) as erro:
                        self.achar(partial(self.diz, "recusa", nome=quem, valor=str(erro)))
        finally:
            self.achar(partial(setattr, self, "procurando", False))

    def achar(self, achado: Callable[[], object]) -> None:
        self.achados.put(achado)
        os.write(self.toca, b"!")

    def receber(self) -> None:
        os.read(self.sino, 1)
        self.achados.get()()

    def bater(self) -> None:
        self.silencios.fechar_a_volta()
        super().bater()

    def fds(self) -> list[int]:
        return [*super().fds(), *self.entradas, *self.maquina, self.sino]

    def ler(self, fd: int) -> None:
        if fd == self.sino:
            self.receber()
            return
        if fd in self.maquina:
            disse = os.read(fd, 256 * ATRASO_DA_MAQUINA.size)
            if not disse:
                self.maquina.clear()
                self.diz("recusa", nome="testemunha", valor="morreu")
            for ini, fim in ATRASO_DA_MAQUINA.iter_unpack(disse):
                self.diz("maquina", valor=ini, t=fim)
            return
        if fd not in self.entradas:
            super().ler(fd)
            return
        carimbos: list[int] = []
        while True:
            try:
                cru = os.read(fd, 128)
            except BlockingIOError:
                break
            except OSError:
                os.close(fd)
                del self.entradas[fd]
                return
            if (quando := quando_saiu(cru)) is not None:
                carimbos.append(quando)
        for t in horas_da_chegada(carimbos, time.monotonic()) if carimbos else ():
            self.silencios.chegou(self.entradas[fd][1], t)
            self.silencios.juntar("fonte", t)

    def _ja_apertado(self, aparelho: Any, pad: jogo.Pad) -> None:
        if pad.nosso:
            super()._ja_apertado(aparelho, pad)

    def _evento(self, aparelho: Any, papel: str, e: Any, t: float) -> None:
        pad = self.pads.get(aparelho.path)
        if papel in ("giro", "toque") or not (pad.nosso if pad else "Hefesto" in aparelho.name):
            return
        if e.type == 0 and e.code == 0:
            if pad:
                self.silencios.chegou(f"pad{pad.jogador}", t)
            self.silencios.juntar("jogo", t)
        elif e.type != 2 and not (e.type == 3 and e.code < 16):
            super()._evento(aparelho, papel, e, t)


def abrir_a_entrada(no: str) -> int:
    if olhos.na_maquina_virtual():
        return os.open(no, os.O_RDONLY | os.O_NONBLOCK)
    from bancada.pousado import comum

    try:
        fd = os.dup(comum.abrir_no_hidraw(no, escrita=False).fd)
    except comum.PortaFechadaError as erro:
        raise OSError(str(erro)) from erro
    os.set_blocking(fd, False)
    return fd


def entradas_fisicas(raiz: Path = Path("/sys/class/hidraw")) -> list[tuple[str, str]]:
    achadas = []
    for no in sorted(raiz.glob("hidraw*"), key=lambda p: int(p.name[6:])):
        try:
            linhas = (no / "device/uevent").read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        tem = dict(x.split("=", 1) for x in linhas if "=" in x)
        if ":0000054C:" in tem.get("HID_ID", "").upper() and "hefesto" not in jogo.nome_do_no(no.name, raiz.parent).lower():
            achadas.append((f"/dev/{no.name}", tem.get("HID_UNIQ", "").lower()))
    da_bancada = {controle.endereco_do_lugar(n): n for n in DO_LUGAR}
    return [(no, f"fis{da_bancada.get(uniq, ordem)}") for ordem, (no, uniq) in enumerate(achadas, 1)]


def pads_do_jogo(raiz: Path = Path("/sys/class")) -> set[str]:
    pads = set()
    for no in (raiz / "hidraw").glob("hidraw*"):
        try:
            marca = jogo._MARCA.search(jogo.nome_do_no(no.name, raiz))
        except OSError as erro:
            if erro.errno not in SUMIU:
                raise
            continue
        if marca:
            pads.add(marca.group(1))
    return pads


def pausa_do_servico_ms(pausa: tuple[float, float], fontes: Iterable[tuple[float, float]],
                        maquina: Iterable[tuple[float, float]] = ()) -> float:
    ini, fim = pausa
    fonte = max((f - i for i, f in fontes if i < fim and f > ini), default=0.0) - PASSO_DA_ENTRADA_S
    parada = max((min(f, fim) - max(i, ini) for i, f in maquina if i < fim and f > ini), default=0.0) - PASSO_DA_TESTEMUNHA_S
    return round(1000 * (fim - ini - max(0.0, fonte, parada)), 1)


class Placar:
    def __init__(self) -> None:
        self.zerar()

    def zerar(self) -> None:
        self.comecou = 0.0
        self.pausas: dict[str, list[tuple[float, float]]] = {}
        self.contas: dict[str, list[tuple[float, int]]] = {}
        self.mandados: list[tuple[int, str, float]] = []
        self.vieram: list[tuple[int, str, float]] = []
        self.presos: set[tuple[int, str]] = set()
        self.recusas: list[str] = []
        self.roubos: list[tuple[float, float]] = []
        self.maquina: list[tuple[float, float]] = []

    def do_medidor(self, linha: Mapping[str, Any]) -> None:
        tipo, nome, t = linha["tipo"], str(linha.get("nome", "")), float(linha["t"])
        quem = (int(linha.get("jogador") or 0), nome)
        if tipo == "pausa":
            self.pausas.setdefault(nome, []).append((float(linha["valor"]), t))
        elif tipo == "maquina":
            self.maquina.append((float(linha["valor"]), t))
        elif tipo == "conta":
            self.contas.setdefault(nome, []).append((t, int(linha["valor"])))
        elif tipo == "botao":
            self.vieram.append((*quem, t))
            self.presos.add(quem)
        elif tipo == "solto":
            self.presos.discard(quem)
        elif tipo == "roubo":
            self.roubos.append((t, float(linha["valor"])))
        elif tipo in ("recusa", "morreu"):
            self.recusas.append(f"{tipo} {nome} {linha.get('valor')}")

    def voltou(self, lugar: int, desde: float) -> bool:
        return any(O_LUGAR_DO_BOTAO.get(b) == lugar and t > desde for _, b, t in self.vieram)

    def donos(self) -> dict[int, int]:
        donos: dict[int, int] = {}
        for jogador, botao, _ in self.vieram:
            donos.setdefault(O_LUGAR_DO_BOTAO.get(botao, 0), jogador)
        return donos

    def trocas(self) -> int:
        donos = self.donos()
        return sum(donos[O_LUGAR_DO_BOTAO.get(b, 0)] != j for j, b, _ in self.vieram) + len(donos) - len(
            set(donos.values()))

    def sumidos(self) -> list[tuple[int, str, float]]:
        sobram = list(self.vieram)
        falta = []
        for lugar, botao, t in self.mandados:
            if self.com_a_fonte_fora(lugar, t):
                continue
            veio = next((x for x in sobram if x[1] == botao and -0.01 <= x[2] - t <= PRAZO_DO_APERTO_S), None)
            if veio:
                sobram.remove(veio)
            else:
                falta.append((lugar, botao, round(t, 3)))
        return falta

    def com_a_fonte_fora(self, lugar: int, t: float) -> bool:
        return any(f - i > FONTE_FORA_S and i - APERTO_MAIS_LONGO_S <= t <= f + PRAZO_DO_APERTO_S and (t <= f or not any(
            O_LUGAR_DO_BOTAO.get(b) == lugar and f < veio <= t for _, b, veio in self.vieram))
            for i, f in self.pausas.get(f"fis{lugar}", []))

    def perdidos(self) -> int:
        return len(self.sumidos())

    def do_servico(self, em: int | None) -> list[float]:
        quem, fonte = ("jogo", "fonte") if em is None else (f"pad{self.donos().get(em, 0)}", f"fis{em}")
        fontes = self.pausas.get(fonte, [])
        return [pausa_do_servico_ms(p, fontes, self.maquina) for p in self.pausas.get(quem, []) if p[0] >= self.comecou]

    def ler(self, canal: str, em: int | None) -> Any:
        if self.recusas:
            raise RuntimeError(f"o medidor da partida falhou: {self.recusas[0]}")
        if canal == "partida.apertos":
            return sum(em in (None, O_LUGAR_DO_BOTAO.get(b)) for _, b, _ in self.vieram)
        if canal in ("partida.trocas", "partida.perdidos"):
            return (self.trocas if canal.endswith("trocas") else self.perdidos)()
        if canal == "partida.presos":
            return len(self.presos)
        quem = f"fis{em}" if canal in ("partida.entrada", "partida.taxa") else "jogo" if em is None else (
            f"pad{self.donos().get(em, 0)}")
        contas = [x for x in self.contas.get(quem, []) if x[0] >= self.comecou]
        if len(contas) < 2:
            return None
        durou = contas[-1][0] - contas[0][0]
        if canal in ("partida.taxa", "partida.quadros"):
            return round(sum(n for _, n in contas[1:]) / durou, 1)
        if canal == "partida.entrada":
            return round(1000 * max((f - i for i, f in self.pausas.get(quem, []) if i >= self.comecou),
                                    default=PISO_DA_PAUSA_S), 1)
        pausas = self.do_servico(em)
        if canal == "partida.pausa":
            return max(pausas, default=1000 * PISO_DA_PAUSA_S)
        return round(60 * sum(p > LIMIAR_MS for p in pausas) / durou, 2)


PLACAR = Placar()


SEM_CARA_DE_JOGO = ("env", "-u", "SteamAppId", "-u", "SteamGameId", "-u", "STEAM_COMPAT_APP_ID")


class Partida:
    gestos = frozenset({"partida.abre", "partida.comeca", "partida.corre", "partida.para", "partida.volta"})

    def __init__(self) -> None:
        self._medidor: jogo.JogoDeMentira | None = None
        self._pare = threading.Event()
        self._fios: list[threading.Thread] = []

    def montar(self, cenario: Cenario) -> None:
        PLACAR.zerar()

    def fazer(self, passo: Passo) -> None:
        gesto = passo.faz.partition(".")[2]
        if gesto == "abre":
            mede = str(passo.valores.get("mede", "pads"))
            self._medidor = jogo.JogoDeMentira((*SEM_CARA_DE_JOGO, sys.executable, "-m", "bancada.extra_m4m5", mede),
                                               PLACAR.do_medidor)
            self._medidor.fazer(Passo("jogo.abre", valores={"le": "tela"}))
            gc.collect()
            gc.freeze()
            gc.disable()
            PLACAR.comecou = time.monotonic()
        elif gesto == "comeca":
            mesa = controle.na_mesa()
            assert mesa is not None
            for lugar in passo.valores.get("quais", mesa.controles):
                fio = threading.Thread(target=self._jogar, args=(mesa.controles[lugar], passo.valores),
                                       name=f"partida-{lugar}", daemon=True)
                self._fios.append(fio)
                fio.start()
            PLACAR.comecou = time.monotonic()
        elif gesto == "volta":
            mesa = controle.na_mesa()
            assert mesa is not None
            quem = mesa.controles[passo.em or 1]
            mesa._ligar(quem, controle.outra_porta(quem.porta, mesa.portas_do_cabo()), "")
        elif gesto == "para":
            self._parar()
        time.sleep(passo.por_s)

    def _jogar(self, quem: Any, valores: Mapping[str, Any]) -> None:
        lugar = quem.aparelho.lugar
        sorte = random.Random(lugar)
        desde: float | None = None
        if valores.get("anda", True):
            quem.estado.eixos = EixosVivos(quem.estado.eixos)
        while valores.get("aperta", True) and not self._pare.wait(sorte.uniform(0.1, 0.4)):
            if not quem.presente:
                desde = math.inf
                continue
            if desde == math.inf:
                desde = time.monotonic()
            botao, t = sorte.choice(DO_LUGAR[lugar]), time.monotonic()
            quem.estado.botoes.add(botao)
            self._pare.wait(sorte.uniform(0.06, 0.2))
            quem.estado.botoes.discard(botao)
            if desde is not None and PLACAR.voltou(lugar, desde):
                desde = None
            elif quem.presente and desde is None:
                PLACAR.mandados.append((lugar, botao, t))
        self._pare.wait()
        quem.estado.eixos = dict(controle.Estado().eixos)

    def _parar(self) -> None:
        self._pare.set()
        for fio in self._fios:
            fio.join(timeout=5)
        self._fios.clear()
        self._pare.clear()

    def desmontar(self) -> None:
        self._parar()
        gc.unfreeze()
        gc.enable()
        if self._medidor is not None:
            self._medidor.desmontar()
            self._medidor = None


def _de_quem_usa(*comando: str) -> str:
    if olhos.na_maquina_virtual():
        return casa.da_pessoa(*comando, checar=False)
    return subprocess.run(comando, capture_output=True, text=True, check=False, timeout=30).stdout


def buracos_desde(diario: str, desde: float) -> list[float]:
    achados = [m for linha in diario.splitlines() if (m := BURACO_NO_DIARIO.match(linha))]
    return [float(pior) for quando, janela, pior in (m.groups() for m in achados) if float(quando) - int(janela) >= desde]


class OlhoDaPartida:
    no_compasso = frozenset({"partida.pausa", "partida.pausas", "partida.taxa", "partida.quadros", "partida.perdidos",
                             "partida.entrada", "servico.buracos", "saida.atraso", "saida.mediana", "mira.atraso", "mira.andou.x",
                             "mira.andou.y"})
    canais = no_compasso | frozenset({
        "partida.apertos", "partida.trocas", "partida.presos", "no.pads", "servidor_de_som.vidas", *FICA})

    def comecar(self, cenario: Cenario) -> None:
        self._desde = time.time()
        self._vidas: set[str] = set()
        self._atrasos: dict[tuple[int | None, float], float] = {}

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]:
        agora = time.monotonic()
        if canal == "saida.mediana":
            meus = [ms for (quem, _), ms in self._atrasos.items() if quem == em]
            return [Leitura(canal, em, round(statistics.median(meus), 1), agora)] if meus else []
        if canal == "no.pads":
            return [Leitura(canal, em, len(pads_do_jogo()), agora)]
        if canal == "servico.buracos":
            return [Leitura(canal, em, len(self.buracos()), agora)]
        if canal == "servidor_de_som.vidas":
            self._vidas.add(_de_quem_usa("systemctl", "--user", "show", *DO_SERVIDOR, "-p", "MainPID", "--value"))
            return [Leitura(canal, em, len(self._vidas), agora)]
        if canal == "mira.atraso":
            return [replace(x, canal=canal) for x in olhos._jogo().ler("jogo.atraso", em, desde)]
        if canal.startswith("mira.andou."):
            andou = [x.valor for x in olhos._jogo().ler("jogo.cursor." + canal[-1], em, desde)]
            return [Leitura(canal, em, sum(andou), agora)] if andou else []
        if canal in FICA or canal == "saida.atraso":
            return self._do_controle(canal, em, desde, agora)
        valor = PLACAR.ler(canal, em)
        return [] if valor is None else [Leitura(canal, em, valor, agora)]

    def _do_controle(self, canal: str, em: int | None, desde: float, agora: float) -> list[Leitura]:
        olho = olhos._controle()
        if canal != "saida.atraso":
            olho.ler("luz.barra", em, desde)
            tem = olho.controles.get(em or 0)
            return [Leitura(canal, em, tem.sente[FICA[canal]], agora)] if tem and FICA[canal] in tem.sente else []
        vistos = [x.instante for c in REAGE for x in olho.ler(c, em, desde) if x.valor and "off" not in str(x.valor)]
        if not vistos:
            return []
        self._atrasos[em, desde] = round(1000 * (min(vistos) - desde), 1)
        return [Leitura(canal, em, self._atrasos[em, desde], min(vistos))]

    def buracos(self) -> list[float]:
        diario = _de_quem_usa("journalctl", "--user", "-u", casa.UNIDADE, "-o", "short-unix", "--no-pager",
                              "--since", f"@{int(self._desde)}")
        return buracos_desde(diario, PLACAR.comecou + time.time() - time.monotonic())

    def parar(self) -> None:
        return None

    def diario(self) -> str:
        return json.dumps({"pausas": {q: [(round(i, 3), round(1000 * (f - i), 1)) for i, f in p if f - i > 0.05][-200:]
                                      for q, p in PLACAR.pausas.items()}, "donos": PLACAR.donos(), "sumidos": PLACAR.sumidos(),
                           "roubos": [r for _, r in PLACAR.roubos],
                           "maquina": sorted((round(1000 * (f - i), 1) for i, f in PLACAR.maquina), reverse=True)[:99],
                           "sem_desconto": sorted((round(1000 * (f - i), 1) for i, f in PLACAR.pausas.get("jogo", [])), reverse=True)[:9],
                           "trocados": [x for x in PLACAR.vieram if PLACAR.donos()[O_LUGAR_DO_BOTAO.get(x[1], 0)] != x[0]],
                           "do_servico": {q: sorted((p for p in PLACAR.do_servico(q) if p > LIMIAR_MS), reverse=True)[:99]
                                          for q in (None, *DO_LUGAR)},
                           "mandados": len(PLACAR.mandados), "vieram": len(PLACAR.vieram)}, ensure_ascii=False)


def ferramenta_dos_quadros() -> ModuleType:
    ficha = importlib.util.spec_from_file_location("quadros_da_bancada", QUADROS)
    if ficha is None or ficha.loader is None or not QUADROS.is_file():
        raise RuntimeError("falta a ferramenta quadros.py: rode o copiar-ignorados.sh")
    modulo = importlib.util.module_from_spec(ficha)
    sys.modules[ficha.name] = modulo
    ficha.loader.exec_module(modulo)
    return modulo


def espera_do_primeiro_quadro(ferramenta: Any, rodada: str) -> float:
    pasta = ferramenta._a_rodada(rodada)
    pedido = next(t for nome, t, _ in ferramenta._fases(pasta) if nome.startswith(ferramenta.MARCA_DO_PEDIDO))
    return float(min(t for t, _ in ferramenta._a_serie(pasta, "auto")[0].quadros if t >= pedido) - pedido)


class Quadros:
    gestos = frozenset({"quadros.compara", "quadros.abre"})
    canais = frozenset({"quadros.valida", "quadros.acima", "quadros.espera", "quadros.segunda_sobre_a_primeira"})
    lidas: ClassVar[list[Leitura]] = []

    def montar(self, cenario: Cenario) -> None:
        self.lidas.clear()

    comecar = montar

    def fazer(self, passo: Passo) -> None:
        ferramenta, v = ferramenta_dos_quadros(), passo.valores
        agora = time.monotonic()
        if passo.faz == "quadros.compara":
            visto = ferramenta.comparar({n: ferramenta._a_rodada(v[n]) for n in ("A1", "B1", "B2", "A2")},
                                        v.get("fase", ferramenta.FASE_PADRAO), "auto")
            acima = [x["medida"] for x in visto["tabela"] if x["veredito"] == ferramenta.ACIMA]
            self.lidas += [Leitura("quadros.valida", None, not visto["anulada"], agora),
                           Leitura("quadros.acima", None, len(acima), agora)]
            return
        for em, (primeira, segunda) in enumerate(v["jogos"], 1):
            uma, outra = (espera_do_primeiro_quadro(ferramenta, r) for r in (primeira, segunda))
            self.lidas += [Leitura("quadros.espera", em, round(outra, 1), agora),
                           Leitura("quadros.segunda_sobre_a_primeira", em, round(outra / uma, 2), agora)]

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]:
        return [x for x in self.lidas if x.canal == canal and em in (None, x.em) and x.instante >= desde]

    def parar(self) -> None:
        return None

    desmontar = parar


class OuvidoDoLado:
    def __init__(self, fonte: str) -> None:
        self.cortes_ms = self.blocos = self.mudos = 0
        self.nivel = -120.0
        self.filho = subprocess.Popen(
            ["parec", f"--device={fonte}", "--raw", "--format=s16le", f"--rate={som.TAXA}", "--channels=2",
             "--client-name=ouvinte-da-bancada"], stdout=subprocess.PIPE)
        self.fio = threading.Thread(target=self._ouvir, daemon=True)
        self.fio.start()

    def _ouvir(self) -> None:
        assert self.filho.stdout is not None
        while len(cru := self.filho.stdout.read(4 * som.TAXA * BLOCO_DO_SOM_S)) == 4 * som.TAXA * BLOCO_DO_SOM_S:
            self.julgar(som.em_real(som.np.frombuffer(cru, "<i2").reshape(-1, 2)))

    def julgar(self, x: Any) -> None:
        medida = som.medir(x)
        self.blocos += 1
        self.mudos += medida["nivel"] <= -60
        self.nivel = max(self.nivel, medida["nivel"])
        self.cortes_ms += int(medida["corte_ms"])


class ToqueEmVolta:
    def __init__(self, trecho: Any, alvo: str, por_s: float) -> None:
        self.filho = subprocess.Popen(som.argv_do_toque(trecho.shape[1], alvo), stdin=subprocess.PIPE,
                                      env=som.ambiente())
        self.cru, self.ate = som.em_16_bits(trecho).tobytes(), time.monotonic() + por_s
        threading.Thread(target=self._levar, daemon=True).start()

    def _levar(self) -> None:
        assert self.filho.stdin is not None
        try:
            while time.monotonic() < self.ate:
                self.filho.stdin.write(self.cru)
            self.filho.stdin.close()
        except OSError:
            return

    def parar(self) -> None:
        self.ate = 0.0
        self.filho.terminate()
        self.filho.wait(5)


def saidas_dos_controles() -> list[str]:
    todas = [n for n in som.nos("sinks") if som.e_do_controle(n)]
    return sorted(n for n in todas if n.startswith("hefesto_som_")) or sorted(todas)


class OuvePousado:
    canais = frozenset({"pousado.som.nivel", "pousado.som.corte_ms", "pousado.som.mudos", "pousado.som.saidas"})
    gestos = frozenset({"pousado.som.toca"})
    ouvidos: ClassVar[dict[int, OuvidoDoLado]] = {}
    toques: ClassVar[list[ToqueEmVolta]] = []

    def montar(self, cenario: Cenario) -> None:
        return None

    comecar = montar

    def fazer(self, passo: Passo) -> None:
        saidas = saidas_dos_controles()
        if not saidas:
            raise RuntimeError("nenhum controle com saída de som")
        trecho = som.sinal(passo.valores.get("sinal", "musica"), s=TRECHO_DO_SOM_S)
        quais = [passo.em] if passo.em else range(1, len(saidas) + 1)
        for em in quais:
            self.toques.append(ToqueEmVolta(trecho, saidas[em - 1], passo.por_s + 2 * BLOCO_DO_SOM_S))
        time.sleep(2)
        for em in quais:
            self.ouvidos[em] = OuvidoDoLado(saidas[em - 1] + ".monitor")
        time.sleep(passo.por_s)

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]:
        agora = time.monotonic()
        if canal.endswith("saidas"):
            return [Leitura(canal, em, len(saidas_dos_controles()), agora)]
        de = {"pousado.som.nivel": "nivel", "pousado.som.corte_ms": "cortes_ms", "pousado.som.mudos": "mudos"}[canal]
        return [Leitura(canal, n, getattr(o, de), agora) for n, o in self.ouvidos.items() if o.blocos and em in (None, n)]

    def desmontar(self) -> None:
        for ouvido in self.ouvidos.values():
            ouvido.filho.terminate()
            ouvido.filho.wait(timeout=5)
        self.ouvidos.clear()
        for toque in self.toques:
            toque.parar()
        self.toques.clear()

    parar = desmontar


O_VDF = Path(".steam/steam/userdata/991234/config/localconfig.vdf")
O_ULTIMO_JOGO = Path(".local/state/hefesto-dualsense4unix/launch_env/last_run")
A_ENTREGA = re.compile(rf'"{jogo.APPID}"\s*\{{[^}}]*"UseSteamControllerConfig"\s+"(\d)"')


class SteamDeMentira:
    gestos = frozenset({"steam.instala"})
    canais = frozenset({"steam.entrega", "tela.aceso"})

    def __init__(self, lar: Path = casa.LAR) -> None:
        self.lar, self.pos = lar, False

    def montar(self, cenario: Cenario) -> None:
        return None

    comecar = montar

    def fazer(self, passo: Passo) -> None:
        casa.exigir_a_vm()
        self.pos = True
        self.escrever(int(time.time()))
        for topo in (".steam", ".local"):
            casa.rodar("chown", "-R", f"{casa.QUEM}:", str(self.lar / topo))

    def escrever(self, agora: int) -> None:
        dentro = f'"apps" {{ "{jogo.APPID}" {{ "UseSteamControllerConfig" "0" }} }}'
        for nome in ("Steam", "Valve", "Software", "UserLocalConfigStore"):
            dentro = f'"{nome}" {{ {dentro} }}'
        for onde, texto in ((O_VDF, re.sub(r" ([{}])\s*", r"\n\1\n", dentro)), (O_ULTIMO_JOGO, f"appid={jogo.APPID}\nepoch={agora}\n")):
            (self.lar / onde).parent.mkdir(parents=True, exist_ok=True)
            (self.lar / onde).write_text(texto, encoding="utf-8")

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]:
        if canal == "steam.entrega":
            vistos = A_ENTREGA.findall((self.lar / O_VDF).read_text(encoding="utf-8"))
        else:
            foto = tela.JANELA.pedir({"faz": "tela.foto", "em": em, "valores": {"nome": "aceso"}})["foto"]
            vistos = [p["gesto"] for p in json.loads(Path(foto).with_suffix(".json").read_text(encoding="utf-8")) if p["ativa"]]
        return [Leitura(canal, em, x, time.monotonic()) for x in vistos]

    def parar(self) -> None:
        return None

    def desmontar(self) -> None:
        if self.pos:
            shutil.rmtree(self.lar / ".steam", ignore_errors=True)
            self.pos = False


def main() -> int:
    ler = argparse.ArgumentParser(description="O leitor à parte: mede as pausas da entrada e do que o jogo recebe.")
    ler.add_argument("mede", choices=("pads", "cursor", "entrada"))
    ler.add_argument("--le", default="tela", help=argparse.SUPPRESS)
    pedido = ler.parse_args()
    if pedido.mede != "entrada" and not olhos.na_maquina_virtual():
        print("extra_m4m5.py: só dentro da máquina virtual", file=sys.stderr)
        return 97
    return jogo.jogar(Medidor(pedido.mede))


ESTIMULOS: tuple[Callable[[], Any], ...] = (Partida, Quadros, OuvePousado, SteamDeMentira)
OBSERVADORES: tuple[Callable[[], Any], ...] = (OlhoDaPartida, Quadros, OuvePousado, SteamDeMentira)

if __name__ == "__main__":
    raise SystemExit(main())
