from __future__ import annotations

import argparse
import contextlib
import heapq
import importlib
import json
import os
import queue
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import wave
import zlib
from collections import deque
from collections.abc import Callable, Iterator, Mapping, Sequence
from functools import partial
from itertools import count, pairwise
from multiprocessing import Pipe
from multiprocessing.connection import Connection
from pathlib import Path
from typing import Any

import numpy as np

from bancada.contrato import Cenario, Leitura, Passo

TAXA = 48000
CANAIS_DA_PLACA = 4
CANAIS_DO_MIC = 2
VHCI = Path("/sys/devices/platform/vhci_hcd.0")

ORIGEM_DO_DESCRITOR = "captura real de 20/09/2026 (cabo, 245 B), docs/protocol §3.1"
DESCRITORES = bytes.fromhex(
    "12010002000000404c05e60c0001010200010902e300040100c0fa0904000000010100000a24010001490002010"
    "20c24020101010604330000000c24060201010300000000000924030301030402000c2402040204030203000000"
    "092406050401030000092403060101010500090401000001020000090401010101020000072401010101000b240"
    "2010402100180bb0009050109880104000007250100000000090402000001020000090402010101020000072401"
    "060101000b2402010202100180bb0009058205c4000400000725010000000009040300020300000009211101000"
    "12221010705840340000607050303400006"
)
NOMES_DO_CONTROLE = ("Sony Interactive Entertainment", "DualSense Wireless Controller")
ID_DO_CONTROLE = (0x054C, 0x0CE6)
ID_DO_COMPUTADOR = (0x1D6B, 0x0104)
TAMANHO_DO_HID = 32
ONDE_O_HID_DIZ_O_TAMANHO = -16
QUADROS_NA_FILA = 2
PISO_DA_VOZ_DB = -60
TEMPO_REAL_DA_PLACA = 10
PORTA_LIVRE = "004"
PRAZO_DA_PORTA_S = 8.0
PRAZO_DOS_NOS_S = 20.0
Resposta = tuple[bytes | None, float] | None


def descritores(id_usb: tuple[int, int], tamanho_do_hid: int) -> bytes:
    d = bytearray(DESCRITORES)
    d[8:12] = struct.pack("<HH", *id_usb)
    if tamanho_do_hid:
        d[ONDE_O_HID_DIZ_O_TAMANHO:ONDE_O_HID_DIZ_O_TAMANHO + 2] = struct.pack("<H", tamanho_do_hid)
        return bytes(d)
    d[20:23] = struct.pack("<HB", len(d) - 18 - TAMANHO_DO_HID, 3)
    return bytes(d[:-TAMANHO_DO_HID])


def na_vm() -> bool:
    return "virtme" in Path("/proc/cmdline").read_text()


def exigir_a_vm() -> None:
    if not na_vm():
        raise SystemExit(97)


class Fita:
    def __init__(self, canais: int, taxa: int = TAXA) -> None:
        self.canais, self.taxa = canais, taxa
        self._pedacos: list[tuple[float, bytes]] = []
        self._trava = threading.Lock()

    def anotar(self, dados: bytes, instante: float | None = None) -> None:
        with self._trava:
            self._pedacos.append((time.monotonic() if instante is None else instante, dados))

    def pedacos(self, desde: float) -> list[tuple[float, bytes]]:
        with self._trava:
            return [p for p in self._pedacos if p[0] > desde]

    def trecho(self, desde: float = 0.0) -> tuple[float, np.ndarray]:
        with self._trava:
            servem = [p for p in self._pedacos if p[0] >= desde]
        cru = b"".join(d for _t, d in servem)
        cru = cru[: len(cru) - len(cru) % (2 * self.canais)]
        x = np.frombuffer(cru, "<i2").reshape(-1, self.canais)
        duracao = len(servem[0][1]) / (2 * self.canais * self.taxa) if servem else 0.0
        return (servem[0][0] - duracao if servem else desde), x


class ServidorUsb:
    def __init__(self, descritor_hid: bytes, nomes: tuple[str, str], id_usb: tuple[int, int],
                 perguntar: Callable[[int, Callable[[Resposta], None]], None],
                 ouvir: Callable[[bytes], None]) -> None:
        self.descritor_hid, self.descritores = descritor_hid, descritores(id_usb, len(descritor_hid))
        self._textos = [b"\x09\x04", *(n.encode("utf-16-le") for n in nomes)]
        self.tocado = Fita(CANAIS_DA_PLACA)
        self._perguntar, self._ouvir = perguntar, ouvir
        self._fala = (0.0, b"")
        self._volumes = {(2, 1): 0x01, (2, 2): 0x0000, (5, 1): 0x01, (5, 2): 0x3000}
        self._relogio: dict[int, float] = {}
        self._fila: list[tuple[float, int, int]] = []
        self._pedidos: dict[int, tuple[Any, ...]] = {}
        self._a_espera: deque[int] = deque()
        self._quadros: deque[bytes] = deque(maxlen=QUADROS_NA_FILA)
        self._cond = threading.Condition()
        self._nossa, self._deles = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        self._envio = threading.RLock()
        self.porta = -1
        self.viva = False

    @staticmethod
    def _estado(porta: int) -> str:
        linhas = [li.split() for li in (VHCI / "status").read_text().splitlines()[1:]]
        return next((c[2] for c in linhas if c[0] == "hs" and int(c[1]) == porta), "")

    def ligar(self, porta: int) -> None:
        exigir_a_vm()
        esperar(lambda: self._estado(porta) == PORTA_LIVRE, PRAZO_DA_PORTA_S,
                f"a porta {porta} do vhci não vagou")
        self.porta, self.viva = porta, True
        for alvo in (self._receber, self._entregar):
            threading.Thread(target=alvo, daemon=True).start()
        (VHCI / "attach").write_text(f"{porta} {self._deles.fileno()} {(1 << 16) | (porta + 1)} 3")

    def desligar(self) -> None:
        if self.viva:
            self.viva = False
            with contextlib.suppress(OSError):
                (VHCI / "detach").write_text(str(self.porta))
        self._nossa.close()
        self._deles.close()

    def falar(self, x: np.ndarray) -> float:
        with self._cond:
            self._fala = (time.monotonic(), np.asarray(x, "<i2").tobytes())
        return self._fala[0]

    def _entrada(self, seq: int | None = None, quadro: bytes | None = None) -> None:
        with self._envio:
            prontos = []
            with self._cond:
                if seq is not None:
                    self._pedidos[seq] = (4,)
                    self._a_espera.append(seq)
                if quadro is not None:
                    self._quadros.append(quadro)
                while self._a_espera and self._quadros:
                    quem = self._a_espera.popleft()
                    if self._pedidos.pop(quem, None):
                        prontos.append((quem, self._quadros.popleft()))
            for quem, cru in prontos:
                with contextlib.suppress(OSError):
                    self._responder(quem, 0, len(cru), cru)

    def _feature(self, seq: int, numero: int, tamanho: int) -> None:
        with self._cond:
            self._pedidos[seq] = (0,)
        self._perguntar(numero, partial(self._devolver, seq, tamanho))

    def _devolver(self, seq: int, tamanho: int, resposta: Resposta) -> None:
        if resposta is None:
            return
        dados, atraso = resposta
        if atraso:
            threading.Timer(atraso, self._devolver, (seq, tamanho, (dados, 0.0))).start()
            return
        volta = (dados or b"")[:tamanho]
        with self._envio, contextlib.suppress(OSError):
            with self._cond:
                if not self._pedidos.pop(seq, None):
                    return
            self._responder(seq, -32 if dados is None else 0, len(volta), volta)

    def _ler(self, quantos: int) -> bytes:
        partes = b""
        while len(partes) < quantos:
            pedaco = self._nossa.recv(quantos - len(partes))
            if not pedaco:
                raise OSError("o host soltou a placa")
            partes += pedaco
        return partes

    def _receber(self) -> None:
        try:
            while self.viva:
                self._um_pedido()
        except OSError:
            self.viva = False

    def _um_pedido(self) -> None:
        cab = self._ler(48)
        comando, seq, _dev, entra, ep = struct.unpack(">5I", cab[:20])
        if comando == 2:
            alvo = struct.unpack(">I", cab[20:24])[0]
            with self._cond:
                tinha = self._pedidos.pop(alvo, None)
            self._mandar(struct.pack(">5Ii24x", 4, seq, 0, 0, 0, -104 if tinha else 0))
            return
        _flags, tamanho, _inicio, pacotes, _intervalo = struct.unpack(">Iiiii", cab[20:40])
        dados = self._ler(tamanho) if not entra and tamanho else b""
        isoc = [struct.unpack(">4I", self._ler(16)) for _ in range(pacotes)] if (
            ep in (1, 2) and pacotes > 0) else []
        if ep == 0 and cab[40:42] == b"\xa1\x01":
            self._feature(seq, cab[42], int.from_bytes(cab[46:48], "little"))
            return
        if ep == 0:
            estado, volta = self._controle(cab[40:48], dados)
            self._responder(seq, estado, len(volta) if entra else len(dados),
                            volta if entra else b"")
            return
        if ep == 3:
            self._ouvir("saida", dados)
            self._responder(seq, 0, len(dados))
            return
        if ep == 4:
            self._entrada(seq)
            return
        agora = time.monotonic()
        dura = len(isoc) / 1000
        with self._cond:
            seguia = self._relogio.get(ep, 0.0)
            fim = (seguia if seguia > agora - 0.05 else agora) + dura
            self._relogio[ep] = fim
            self._pedidos[seq] = (ep, dados, isoc)
            heapq.heappush(self._fila, (fim, seq, ep))
            self._cond.notify()

    def _entregar(self) -> None:
        while self.viva:
            with self._cond:
                if not self._fila:
                    self._cond.wait(0.1)
                    continue
                falta = self._fila[0][0] - time.monotonic()
                if falta > 0:
                    self._cond.wait(falta)
                    continue
                fim, seq, _ep = heapq.heappop(self._fila)
            with self._envio:
                with self._cond:
                    pedido = self._pedidos.pop(seq, None)
                    mic = self._tirar_do_mic(pedido, fim)
                if pedido:
                    try:
                        self._completar(fim, seq, pedido, mic)
                    except OSError:
                        self.viva = False

    def _tirar_do_mic(self, pedido: tuple[Any, ...] | None, fim: float) -> list[bytes]:
        if not pedido or pedido[0] != 2:
            return []
        passo, (comeco, cru) = 48 * 2 * CANAIS_DO_MIC, self._fala
        primeiro = round((fim - comeco) * 1000) - len(pedido[2])
        return [cru[i * passo:(i + 1) * passo].ljust(passo, b"\0") if i >= 0 else bytes(passo)
                for i in range(primeiro, primeiro + len(pedido[2]))]

    def _completar(self, fim: float, seq: int, pedido: tuple[Any, ...], mic: list[bytes]) -> None:
        ep, dados, isoc = pedido
        if ep == 1:
            self.tocado.anotar(b"".join(dados[o:o + t] for o, t, _a, _s in isoc), fim)
            volta = b"".join(struct.pack(">4I", o, t, t, 0) for o, t, _a, _s in isoc)
            self._responder(seq, 0, len(dados), volta, len(isoc))
        else:
            volta = b"".join(mic) + b"".join(
                struct.pack(">4I", o, t, len(m), 0)
                for (o, t, _a, _s), m in zip(isoc, mic, strict=True))
            self._responder(seq, 0, sum(map(len, mic)), volta, len(isoc))

    def _responder(self, seq: int, estado: int, atual: int, corpo: bytes = b"",
                   pacotes: int = 0) -> None:
        self._mandar(struct.pack(">5I5i8x", 3, seq, 0, 0, 0, estado, atual, 0, pacotes, 0) + corpo)

    def _mandar(self, dados: bytes) -> None:
        with self._envio:
            self._nossa.sendall(dados)

    def _controle(self, setup: bytes, dados: bytes) -> tuple[int, bytes]:
        tipo, pedido, valor, indice, tamanho = struct.unpack("<BBHHH", setup)
        volta: bytes | None = None
        if (tipo, pedido) in ((0x80, 6), (0x81, 6)):
            texto = b"".join(self._textos[valor & 0xFF:][:1])
            volta = {1: self.descritores[:18], 2: self.descritores[18:], 0x22: self.descritor_hid,
                     3: bytes((len(texto) + 2, 3)) + texto if texto else None}.get(valor >> 8)
        elif tipo in (0x00, 0x01, 0x02) or (tipo, pedido) in ((0x21, 0x0A), (0x22, 1)):
            volta = b""
        elif tipo & 0x60 == 0 and pedido == 0:
            volta = b"\0\0"
        elif (tipo, pedido) == (0xA2, 0x81):
            volta = TAXA.to_bytes(3, "little")
        elif (tipo, pedido) == (0x21, 9):
            self._ouvir("feature" if valor >> 8 == 3 else "saida", dados)
            volta = b""
        elif tipo in (0x21, 0xA1):
            volta = self._volume(pedido, (indice >> 8, valor >> 8), dados)
        if volta is None:
            return -32, b""
        return 0, volta[:tamanho]

    def _volume(self, pedido: int, chave: tuple[int, int], dados: bytes) -> bytes | None:
        if chave not in self._volumes:
            return None
        if pedido == 1:
            self._volumes[chave] = int.from_bytes(dados, "little")
            return b""
        unidade, controle = chave
        if controle == 1:
            return bytes((self._volumes[chave] & 0xFF,)) if pedido == 0x81 else None
        minimo, maximo, passo = (0x9C00, 0, 0x100) if unidade == 2 else (0, 0x3000, 0x7A)
        vale = {0x81: self._volumes[chave], 0x82: minimo, 0x83: maximo, 0x84: passo}.get(pedido)
        return None if vale is None else vale.to_bytes(2, "little")


def servir_a_placa(fd: int) -> None:
    linha = Connection(fd)
    trava, perguntas = threading.Lock(), dict[int, Callable[[Resposta], None]]()

    def dizer(*recado: Any) -> None:
        with trava, contextlib.suppress(OSError):
            linha.send(recado)

    def perguntar(numero: int, devolver: Callable[[Resposta], None]) -> None:
        quem = id(devolver)
        perguntas[quem] = devolver
        dizer("feature", quem, numero)

    porta, *corpo = linha.recv()
    servidor = ServidorUsb(*corpo, perguntar, partial(dizer, "saida"))
    os.sched_setscheduler(0, os.SCHED_RR, os.sched_param(TEMPO_REAL_DA_PLACA))
    try:
        servidor.ligar(porta)
        dizer("volta", None)
        while (recado := linha.recv()) != ("fim",):
            ordem, *dados = recado
            if ordem == "quadro":
                servidor._entrada(quadro=dados[0])
            elif ordem == "resposta":
                perguntas.pop(dados[0])(dados[1])
            else:
                faz = {"falar": servidor.falar, "pedacos": servidor.tocado.pedacos, "tocou": servidor.tocado.trecho}[ordem]
                dizer("volta", faz(*dados))
    except Exception as erro:
        dizer("volta", erro)
    finally:
        servidor.desligar()


class PlacaUsb:
    def __init__(
        self, *, descritor_hid: bytes = b"", nomes: tuple[str, str] = NOMES_DO_CONTROLE,
        id_usb: tuple[int, int] = ID_DO_CONTROLE,
        responder: Callable[[int], Resposta] = lambda _numero: (None, 0.0),
        ouvir: Callable[[str, bytes], None] = lambda _tipo, _dados: None,
    ) -> None:
        self._corpo = (descritor_hid, nomes, id_usb)
        self._do_aparelho, self._ouvir = responder, ouvir
        self._voltas: queue.Queue[Any] = queue.Queue()
        self._trava, self._vez = threading.Lock(), threading.Lock()
        self.porta = -1
        self.viva = False

    def ligar(self, porta: int) -> None:
        exigir_a_vm()
        self.porta = porta
        self._linha, dela = Pipe()
        with dela:
            self._proc = subprocess.Popen(
                [sys.executable, "-c",
                 f"from bancada.som import servir_a_placa; servir_a_placa({dela.fileno()})"],
                pass_fds=(dela.fileno(),),
                env={**os.environ, "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)})
        threading.Thread(target=self._escutar, daemon=True).start()
        self._pedir(porta, *self._corpo)
        self.viva = True

    def _escutar(self) -> None:
        with contextlib.suppress(EOFError, OSError):
            while True:
                que, *dados = self._linha.recv()
                if que == "saida":
                    self._ouvir(*dados)
                elif que == "feature":
                    self._mandar("resposta", dados[0], self._do_aparelho(dados[1]))
                else:
                    self._voltas.put(dados[0])
        self.viva = False
        self._voltas.put(RuntimeError(f"a placa da porta {self.porta} caiu"))

    def _mandar(self, *recado: Any) -> bool:
        try:
            with self._trava:
                self._linha.send(recado)
        except OSError:
            self.viva = False
        return self.viva

    def _pedir(self, *recado: Any) -> Any:
        with self._vez:
            self._mandar(*recado)
            volta = self._voltas.get(timeout=PRAZO_DOS_NOS_S)
        if isinstance(volta, Exception):
            raise volta
        return volta

    def desligar(self) -> None:
        if self.porta < 0:
            return
        self._mandar("fim")
        self.viva = False
        self._proc.wait(PRAZO_DA_PORTA_S)

    def falar(self, x: np.ndarray) -> float:
        return float(self._pedir("falar", np.asarray(x, "<i2")))

    def tocou(self, desde: float) -> tuple[float, np.ndarray]:
        inicio, x = self._pedir("tocou", desde)
        return inicio, x

    def pedacos(self, desde: float) -> list[tuple[float, bytes]]:
        return list(self._pedir("pedacos", desde))

    def mandar(self, quadro: bytes) -> bool:
        return self._mandar("quadro", quadro)


def _borda(x: np.ndarray, ms: float = 5.0) -> np.ndarray:
    n = min(int(TAXA * ms / 1000), len(x) // 2)
    rampa = np.sin(np.linspace(0, np.pi / 2, n)) ** 2
    x = x.copy()
    x[:n] *= rampa
    x[len(x) - n:] *= rampa[::-1]
    return x


def _tempo(s: float) -> np.ndarray:
    return np.arange(int(TAXA * s)) / TAXA


def tom(hz: float = 1000.0, s: float = 2.0, db: float = -6.0) -> np.ndarray:
    return _borda(np.sin(2 * np.pi * hz * _tempo(s))) * 10 ** (db / 20)


def varredura(de: float = 60.0, ate: float = 16000.0, s: float = 4.0,
              db: float = -6.0) -> np.ndarray:
    razao = np.log(ate / de)
    return _borda(np.sin(2 * np.pi * de * s / razao * (np.exp(_tempo(s) / s * razao) - 1))
                  ) * 10 ** (db / 20)


def musica(s: float = 4.0, db: float = -3.0) -> np.ndarray:
    t = _tempo(s)
    x = np.zeros_like(t)
    for i, base in enumerate((220.0, 261.63, 196.0, 246.94) * (int(s) // 2 + 1)):
        dentro = (t >= i / 2) & (t < (i + 1) / 2)
        if dentro.any():
            x[dentro] += _borda(sum(np.sin(2 * np.pi * base * k * t[dentro]) / k
                                    for k in (1, 1.26, 1.5, 2, 4, 8, 16)), 15)
    for comeco in np.arange(0, s - 0.1, 0.25):
        i, n = int(comeco * TAXA), int(0.08 * TAXA)
        batida = sum(np.sin(2 * np.pi * hz * t[:n]) for hz in (90, 331, 5230, 7910)) / 3
        x[i:i + n] += _borda(batida * np.exp(-np.linspace(0, 6, n)), 15)
    return x / np.abs(x).max() * 10 ** (db / 20)


def voz(s: float = 3.0, db: float = -12.0) -> np.ndarray:
    t = _tempo(s)
    fase = 2 * np.pi * np.cumsum(125 + 15 * np.sin(2 * np.pi * 2.3 * t)) / TAXA
    x = sum(np.sin(k * fase) * sum(np.exp(-((k * 125 - f) / larga) ** 2) for f, larga in
                                   ((500, 120), (1500, 200), (2500, 250))) for k in range(1, 28))
    silaba = np.clip(np.sin(2 * np.pi * 3.1 * t + np.sin(2 * np.pi * 0.7 * t)), 0, 1)
    x = _borda(x * silaba)
    return x / np.abs(x).max() * 10 ** (db / 20)


TONS = {"estereo": (440.0, 880.0), "quatro": (440.0, 880.0, 160.0, 240.0),
        "surround": (300.0, 500.0, 700.0, 80.0, 1100.0, 1300.0)}


def sinal(nome: str, **v: Any) -> np.ndarray:
    hz = v.pop("hz", None)
    if nome in TONS:
        return np.stack([tom(h, **v) for h in hz or TONS[nome]], 1)
    if nome == "silencio":
        return np.zeros((int(TAXA * v.get("s", 2.0)), 2))
    if nome == "tom":
        return np.repeat(tom(hz or 1000.0, **v)[:, None], 2, 1)
    feito = {"varredura": varredura, "musica": musica, "voz": voz}[nome](**v)
    return np.repeat(feito[:, None], 2, 1)


def em_16_bits(x: np.ndarray) -> np.ndarray:
    return np.clip(np.rint(np.asarray(x) * 32767), -32768, 32767).astype("<i2")


def em_real(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x)
    return x / 32767 if x.dtype.kind == "i" else x


def nivel_db(x: np.ndarray) -> float:
    x = em_real(x)
    rms = float(np.sqrt(np.mean(x ** 2))) if x.size else 0.0
    return round(max(-120.0, 20 * np.log10(rms * np.sqrt(2) + 1e-9)), 1)


def fundo_de_escala(x: np.ndarray) -> int:
    return int((np.abs(em_real(x)) >= 0.99999).sum())


def parte_ativa(x: np.ndarray, piso_db: float = -70.0) -> np.ndarray:
    x = em_real(x)
    alto = np.nonzero(np.abs(x if x.ndim == 1 else np.abs(x).max(1)) > 10 ** (piso_db / 20))[0]
    return x[alto[0]:alto[-1] + 1] if len(alto) else x[:0]


BLOCO_DO_ESTALO = 4096


def estalos(x: np.ndarray, taxa: int = TAXA, piso: float = 0.04) -> int | None:
    if x.ndim == 2:
        lidos = [estalos(x[:, c], taxa, piso) for c in range(x.shape[1])]
        return max((n for n in lidos if n), default=None if None in lidos else 0)
    inteiro, x = len(x), parte_ativa(x)
    bloco, ordem, achados = BLOCO_DO_ESTALO, 24, []
    if (len(x) or inteiro) < bloco:
        return None
    for i in range(0, max(0, len(x) - bloco + 1), bloco // 2):
        p = x[i:i + bloco]
        r = np.fft.irfft(np.abs(np.fft.rfft(p * np.hanning(bloco), 2 * bloco)) ** 2)[:ordem + 1]
        if r[0] < 1e-9:
            continue
        matriz = r[np.abs(np.subtract.outer(np.arange(ordem), np.arange(ordem)))]
        peso = np.linalg.solve(matriz + np.eye(ordem) * r[0] * 1e-9, r[1:])
        erro = np.abs(np.convolve(p, np.r_[1, -peso])[bloco // 4:3 * bloco // 4])
        achados += list(i + bloco // 4 + np.nonzero(erro > max(piso, 12 * np.median(erro)))[0])
    return int((np.diff(np.array(achados)) > taxa // 200).sum() + 1) if achados else 0


def cortes_ms(x: np.ndarray, taxa: int = TAXA, referencia: np.ndarray | None = None) -> int:
    x = parte_ativa(x)
    if len(x) < taxa // 1000 or (referencia is not None and nivel_db(referencia) == -120):
        return 0
    x = np.abs(x) if x.ndim == 1 else np.abs(x).max(1)
    passo = taxa // 1000
    mudo = x[:len(x) // passo * passo].reshape(-1, passo).max(1) < 1e-3
    faltou = 0
    if referencia is not None:
        r = np.abs(parte_ativa(referencia))
        if (falta := (len(r) - len(x)) // passo) > FALTA_TOLERADA_MS:
            faltou = falta
        r = (r if r.ndim == 1 else r.max(1))[:len(mudo) * passo]
        soa = r[:len(r) // passo * passo].reshape(-1, passo).max(1) > 0.02
        firme = np.convolve(soa, np.ones(21), "same") > 20.5
        mudo = mudo[:len(soa)] & firme[:len(mudo)]
    corridas = np.diff(np.nonzero(np.diff(np.r_[False, mudo, False]))[0])[::2]
    return faltou + int(corridas[corridas >= 3].sum())


def nivel_em(x: np.ndarray, hz: float, taxa: int = TAXA) -> float:
    x = parte_ativa(x, -100.0)
    if len(x) < taxa // 20:
        return -120.0
    janela = np.hanning(len(x))
    onda = np.exp(-2j * np.pi * hz * np.arange(len(x)) / taxa)
    forca = 2 * abs(np.dot(x * janela, onda)) / janela.sum()
    return round(max(-120.0, 20 * np.log10(forca + 1e-9)), 1)


def tons_por_canal(x: np.ndarray, hzs: Sequence[float], taxa: int = TAXA,
                   piso_db: float = -60.0) -> list[float | None]:
    saida: list[float | None] = []
    for c in range(x.shape[1]):
        forcas = [nivel_em(x[:, c], hz, taxa) for hz in hzs]
        saida.append(hzs[int(np.argmax(forcas))] if max(forcas) > piso_db else None)
    return saida


def vazamento_db(x: np.ndarray, dos_outros: Sequence[float], taxa: int = TAXA) -> float:
    return max((nivel_em(x[:, c], hz, taxa) for hz in dos_outros for c in range(x.shape[1])),
               default=-120.0)


def reamostrar(x: np.ndarray, de: int, para: int) -> np.ndarray:
    n = round(len(x) * para / de)
    if de == para or not n:
        return em_real(x)
    f = np.fft.rfft(em_real(x), axis=0)
    g = np.zeros((n // 2 + 1, *f.shape[1:]), complex)
    m = min(len(f), len(g))
    g[:m] = f[:m]
    return np.fft.irfft(g, n, axis=0) * n / len(x)


def alinhar(referencia: np.ndarray, x: np.ndarray) -> tuple[int, float, float]:
    r, x = em_real(referencia), em_real(x)
    n = 1 << (len(r) + len(x)).bit_length()
    cruz = np.fft.irfft(np.fft.rfft(x, n) * np.conj(np.fft.rfft(r, n)), n)
    i = int(np.argmax(np.abs(cruz)))
    atraso = i if i < len(x) else i - n
    pedaco = x[max(0, atraso):max(0, atraso) + len(r)]
    base = r[max(0, -atraso):][:len(pedaco)]
    pedaco = pedaco[:len(base)]
    energia = float(np.dot(base, base) * np.dot(pedaco, pedaco))
    if energia < 1e-12:
        return 0, 0.0, 0.0
    junto = float(np.dot(base, pedaco))
    return atraso, junto / float(np.dot(base, base)), junto / energia ** 0.5


def seguir(referencia: np.ndarray, x: np.ndarray, taxa: int = TAXA) -> tuple[float, float, float]:
    r, x = em_real(referencia), em_real(x)
    parte, folga = taxa // 10, taxa * 6 // 10
    x = np.pad(x, (folga, folga + len(r)))
    achados = []
    for i in range(0, len(r) - parte + 1, parte):
        forca = float(np.dot(r[i:i + parte], r[i:i + parte]))
        if forca > parte * 1e-6:
            onde, ganho, parecido = alinhar(r[i:i + parte], x[i:i + parte + 2 * folga])
            achados.append((onde - folga, ganho, abs(parecido), forca))
    if not achados:
        return 0.0, 0.0, 0.0
    atraso, ganho, parecido, forca = np.array(achados).T
    return (float(np.median(atraso)), float(np.average(np.abs(ganho), weights=forca)),
            float(np.average(parecido, weights=forca)))


def envoltoria(x: np.ndarray, taxa: int = TAXA) -> np.ndarray:
    passo = taxa // 200
    x = em_real(x)[:len(x) // passo * passo].reshape(-1, passo)
    forca = np.convolve(np.sqrt((x ** 2).mean(1)), np.ones(4) / 4, "same")
    return np.maximum(20 * np.log10(forca + 1e-9), PISO_DA_VOZ_DB) - PISO_DA_VOZ_DB


def seguir_a_voz(referencia: np.ndarray, x: np.ndarray,
                 taxa: int = TAXA) -> tuple[float, float, float]:
    r, y = envoltoria(referencia, taxa), envoltoria(x, taxa)
    if not len(r) or not len(y) or y.max() == 0:
        return 0.0, 0.0, 0.0
    janelas = np.lib.stride_tricks.sliding_window_view(np.pad(y, (0, len(r))), len(r))
    soltas = janelas - janelas.mean(1, keepdims=True)
    r = r - r.mean()
    parecidos = soltas @ r / (np.linalg.norm(soltas, axis=1) * np.linalg.norm(r) + 1e-9)
    onde = int(np.argmax(parecidos)) * (taxa // 200)
    pedaco, inteira = em_real(x[onde:onde + len(referencia)]), em_real(referencia)
    ganho = float(np.sqrt((pedaco ** 2).sum() / (inteira ** 2).sum()))
    return float(onde), ganho, float(parecidos.max())


def bandas_que_faltam(referencia: np.ndarray, x: np.ndarray, queda_db: float = 12.0) -> list[int]:
    n = max(len(referencia), len(x))
    r, y = (np.abs(np.fft.rfft(em_real(v), n)) ** 2 for v in (referencia, x))
    hz = np.fft.rfftfreq(n, 1 / TAXA)
    centros = [c for c in 1000 * 2.0 ** (np.arange(-13, 13) / 3) if c < TAXA / 2.3]
    faixas = [(hz >= c / 2 ** (1 / 6)) & (hz < c * 2 ** (1 / 6)) for c in centros]
    der, dey = (np.array([v[f].sum() for f in faixas]) for v in (r, y))
    tem = der > der.max() * 1e-4
    ganho = 10 * np.log10((dey + 1e-12) / (der + 1e-12))
    meio = np.median(ganho[tem])
    return [round(c) for c, g, t in zip(centros, ganho, tem, strict=True)
            if t and g < meio - queda_db]


def blocos_do_relatorio(cru: bytes) -> tuple[int, dict[int, bytes]] | None:
    if not cru or not 0x32 <= cru[0] <= 0x39 or len(cru) < 8:
        return None
    if zlib.crc32(b"\xa2" + cru[:-4]) != int.from_bytes(cru[-4:], "little"):
        return None
    blocos: dict[int, bytes] = {}
    i = 2
    while i < len(cru) - 6 and cru[i] & 0x80:
        n = cru[i + 1] * (2 if cru[i] & 0x40 else 1)
        blocos[cru[i] & 0x3F] = cru[i + 2:i + 2 + n]
        i += 2 + n
    return cru[1] >> 4, blocos


TAXA_DO_RADIO = 45000
TAXA_DA_HAPTICA_NO_RADIO = 3000


class SomDoRadio:
    def __init__(self, escritos: Sequence[tuple[float, bytes]]) -> None:
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import DecodadorOpus

        som, haptica, seqs = [], [], []
        self.crc_errado = self.quadros = 0
        self.inicio = 0.0
        with DecodadorOpus(canais=2) as codec:
            for instante, cru in escritos:
                lido = blocos_do_relatorio(cru)
                if lido is None:
                    self.crc_errado += bool(cru and 0x32 <= cru[0] <= 0x39)
                    continue
                seqs.append(lido[0])
                haptica.append(lido[1].get(0x12, bytes(64)))
                quadro = lido[1].get(0x13) or lido[1].get(0x16)
                if quadro:
                    self.quadros += 1
                    self.inicio = self.inicio or instante
                    som.append(codec.decodificar(quadro) or bytes(1920))
        self.som = np.frombuffer(b"".join(som), "<i2").reshape(-1, 2)
        self.haptica = np.frombuffer(b"".join(haptica), "i1").reshape(-1, 2) / 127
        self.perdidos = sum((b - a - 1) % 16 for a, b in pairwise(seqs))


def relatorio_do_microfone(codec: bytes, seq: int) -> bytes:
    corpo = bytes((0x31, (seq % 16) << 4 | 2, 0)) + codec.ljust(71, b"\0")
    return corpo + zlib.crc32(b"\xa1" + corpo).to_bytes(4, "little")


POSICOES = {1: ("MONO", "mono"), 2: ("FL,FR", "front-left,front-right"),
            4: ("FL,FR,RL,RR", "front-left,front-right,rear-left,rear-right"),
            6: ("FL,FR,FC,LFE,RL,RR",
                "front-left,front-right,front-center,lfe,rear-left,rear-right")}


def argv_do_toque(canais: int, alvo: str = "", por: str = "sistema") -> list[str]:
    pw, pulse = POSICOES[canais]
    if por == "jogo":
        return ["pacat", "--playback", "--raw", "--format=s16le", f"--rate={TAXA}",
                f"--channels={canais}", f"--channel-map={pulse}", "--latency-msec=40",
                "--client-name=jogo-de-mentira", "--property=media.role=game",
                *([f"--device={alvo}"] if alvo else [])]
    return ["pw-cat", "--playback", "--raw", "--format", "s16", "--rate", str(TAXA),
            "--channels", str(canais), "--channel-map", pw,
            *(["--target", alvo] if alvo else []), "-"]


def ambiente() -> dict[str, str]:
    da_sessao = {} if not na_vm() else {
        "XDG_RUNTIME_DIR": "/run/user/1500", "PULSE_SERVER": "unix:/run/user/1500/pulse/native",
        "PULSE_RUNTIME_PATH": "/tmp/pulse-da-bancada"}
    return {**os.environ, "LC_ALL": "C", "PULSE_PROP": "hefesto.interno=1", **da_sessao}


class Toque:
    def __init__(self, x: np.ndarray, alvo: str = "", por: str = "sistema") -> None:
        self.x = x
        self.comeco, self.acabou = time.monotonic(), float("inf")
        self._proc = subprocess.Popen(argv_do_toque(x.shape[1], alvo, por), stdin=subprocess.PIPE,
                                      env=ambiente())
        threading.Thread(target=self._levar, daemon=True).start()

    def _levar(self) -> None:
        assert self._proc.stdin is not None
        try:
            self._proc.stdin.write(em_16_bits(self.x).tobytes())
            self._proc.stdin.close()
        except OSError:
            self._proc.kill()
        self._proc.wait()
        self.acabou = time.monotonic()

    def tocando(self) -> bool:
        return self._proc.poll() is None

    def parar(self) -> None:
        if self.tocando():
            self._proc.terminate()
        self._proc.wait(5)


class Captura:
    def __init__(self, fonte: str, canais: int = 2) -> None:
        self.fonte, self.fita = fonte, Fita(canais)
        self._proc = subprocess.Popen(
            ["parec", f"--device={fonte}", "--raw", "--format=s16le", f"--rate={TAXA}",
             f"--channels={canais}", f"--channel-map={POSICOES[canais][1]}", "--latency-msec=20",
             "--client-name=ouvinte-da-bancada"], stdout=subprocess.PIPE, env=ambiente())
        threading.Thread(target=self._ouvir, daemon=True).start()

    def _ouvir(self) -> None:
        assert self._proc.stdout is not None
        while dados := os.read(self._proc.stdout.fileno(), 1 << 16):
            self.fita.anotar(dados)

    def parar(self) -> None:
        self._proc.terminate()
        self._proc.wait(5)


def pactl(*argv: str) -> str:
    return subprocess.run(["pactl", *argv], capture_output=True, text=True, timeout=10,
                          env=ambiente(), check=False).stdout


def nos(tipo: str) -> list[str]:
    return [li.split("\t")[1] for li in pactl("list", tipo, "short").splitlines() if "\t" in li]


OUTRO_NOME = "Outra Saida do Computador"


def e_do_controle(nome: str) -> bool:
    baixo = nome.lower()
    return "dualsense" in baixo or baixo.startswith(("hefesto_som_", "hefesto_mic_"))


def de_quem(nome: str) -> str:
    if not nome or nome.startswith("@") or nome == "auto_null":
        return "nenhum"
    if e_do_controle(nome):
        return "controle"
    return "outra" if OUTRO_NOME.replace(" ", "_") in nome else "computador"


def esperar(pronto: Callable[[], Any], prazo: float, queixa: str) -> Any:
    limite = time.monotonic() + prazo
    while time.monotonic() < limite:
        if achado := pronto():
            return achado
        time.sleep(0.1)
    raise TimeoutError(queixa)


MODULOS = ("vhci-hcd", "snd-usb-audio", "hid_playstation")
COMPUTADOR, OUTRA = 0, 9
DO_COMPUTADOR = {COMPUTADOR: (7, ("Bancada", "Som do Computador")), OUTRA: (6, ("Bancada", OUTRO_NOME))}
SAIDAS = {"outra": OUTRA, "computador": COMPUTADOR}
DO_REGISTRO = {**dict.fromkeys(("bluetooth", "hdmi", "outra", "usb"), "outra"), "computador": "computador"}
QUADRO_DA_VOZ_S = 0.01
OUVIDO_PRONTO_S = 0.3
RABO_DO_SOM_S = 0.5
FALTA_TOLERADA_MS = 20
ASSENTADO_S = 5.0
PRAZO_DE_ASSENTAR_S = 40.0
RABO_DA_VOZ_S = 1.0
ESPERA_DO_AVISO_S = 0.6


class FioDaPlaca:
    def __init__(self) -> None:
        self.placa: PlacaUsb | None = None
        self._sem_placa: Any = None

    def ligar(self, corpo: Any, endereco: str, porta: int, responder: Callable[[int], Resposta],
              ouvir: Callable[[str, bytes], None]) -> None:
        exigir_a_vm()
        subprocess.run(["modprobe", "-a", *MODULOS], check=True)
        if not corpo.modelo.startswith("dualsense"):
            self._sem_placa = _peca("controle").FioGadget()
            self._sem_placa.ligar(corpo, endereco, porta, responder, ouvir)
            return
        self.placa = PlacaUsb(
            descritor_hid=corpo.descritor, nomes=(corpo.fabricante, corpo.nome),
            id_usb=(ID_DO_CONTROLE[0], corpo.produto), responder=responder, ouvir=ouvir)
        self.placa.ligar(porta)

    def mandar(self, quadro: bytes) -> bool:
        return bool((self.placa or self._sem_placa).mandar(quadro))

    def desligar(self) -> None:
        (self.placa or self._sem_placa).desligar()


def _peca(nome: str) -> Any:
    return importlib.import_module(f"bancada.{nome}")


class VozDoRadio:
    def __init__(self, mandar: Callable[[bytes], Any]) -> None:
        self._mandar = mandar
        self._a_falar: deque[bytes] = deque()
        self._pare = threading.Event()
        self._fio = threading.Thread(target=self._levar, daemon=True)
        self._fio.start()

    def _levar(self) -> None:
        from hefesto_dualsense4unix.integrations.alto_falante_bt import CodificadorOpus

        vez = time.monotonic()
        with CodificadorOpus(canais=1, bitrate_bps=71 * 8 * 100) as codec:
            for seq in count():
                vez += QUADRO_DA_VOZ_S
                if self._pare.wait(max(0.0, vez - time.monotonic())):
                    return
                pcm = self._a_falar.popleft() if self._a_falar else bytes(960)
                self._mandar(relatorio_do_microfone(codec.codificar(pcm) or b"", seq))

    def falar(self, x: np.ndarray) -> float:
        mono = np.asarray(x)[:, 0].astype("<i2")
        mono = np.pad(mono, (0, -len(mono) % 480))
        self._a_falar.extend(mono.reshape(-1, 480)[i].tobytes() for i in range(len(mono) // 480))
        return time.monotonic()

    def desligar(self) -> None:
        self._pare.set()
        self._fio.join(5)


class Mesa:
    def __init__(self) -> None:
        self.placas: dict[int, PlacaUsb] = {}
        self.vozes: dict[int, VozDoRadio] = {}
        self.toques: list[tuple[int | None, dict[str, Any], np.ndarray, Any]] = []
        self.fala: tuple[int | None, np.ndarray, float, list[Captura], str] | None = None

    def controles(self) -> Mapping[int, Any]:
        mesa = _peca("controle").na_mesa()
        return mesa.controles if mesa else {}

    def escritos(self, lugar: int, desde: float) -> list[tuple[float, bytes]]:
        return [(e.instante, e.dados) for e in _peca("controle").escritos(desde)
                if e.em == lugar and e.tipo == "saida"]

    def placa(self, lugar: int) -> Any:
        return self.placas.get(lugar) or getattr(
            getattr(self.controles().get(lugar), "fio", None), "placa", None)

    def lugares(self) -> list[int]:
        return sorted({*self.placas, *self.controles()})

    def dono(self, nome: str, props: Mapping[str, str]) -> int | None:
        from hefesto_dualsense4unix.integrations.dualsense_bt_audio import marca_do_aparelho

        for lugar in self.lugares():
            placa = self.placa(lugar)
            if placa and f"vhci_hcd.0-usb-0:{placa.porta + 1}:" in props.get("device.bus_path", ""):
                return lugar
        for lugar, controle in self.controles().items():
            if nome.endswith("_" + marca_do_aparelho(controle.endereco)):
                return lugar
        return None

    def donos(self, tipo: str) -> dict[str, int | None]:
        lidos = json.loads(pactl("--format=json", "list", tipo) or "[]")
        return {n["name"]: self.dono(n["name"], n["properties"]) for n in lidos
                if not n["name"].endswith(".monitor")}

    def no(self, tipo: str, lugar: int, qual: str = "canal") -> str:
        dele = sorted(n for n, dono in self.donos(tipo).items() if dono == lugar)
        do_canal = [n for n in dele if n.startswith(("hefesto_som_", "hefesto_mic_voz_"))]
        if lugar in self.placas:
            return next(iter(dele), "")
        return next(iter(do_canal if qual == "canal" else [n for n in dele if n not in do_canal]), "")

    def no_da_saida(self, lugar: int) -> str:
        return self.no("sinks", lugar, "cru") or self.no("sinks", lugar)

    def com_som(self) -> list[int]:
        return [n for n in self.lugares() if self.no_da_saida(n) and self.no("sources", n)]

    def falar(self, lugar: int, x: np.ndarray) -> float:
        return float((self.placa(lugar) or self.vozes[lugar]).falar(x))

    def saida(self, lugar: int, desde: float) -> tuple[float, np.ndarray, np.ndarray]:
        if placa := self.placa(lugar):
            inicio, x = placa.tocou(desde)
            return inicio, em_real(x[:, :2]), em_real(x[:, 2:])
        lido = SomDoRadio(self.escritos(lugar, desde))
        return lido.inicio, reamostrar(lido.som, TAXA_DO_RADIO, TAXA), lido.haptica


MESA = Mesa()


@contextlib.contextmanager
def _wireplumber_parado() -> Iterator[None]:
    quem = [int(p) for p in subprocess.run(
        ["pgrep", "-x", "wireplumber"], capture_output=True, text=True, check=True).stdout.split()]
    for pid in quem:
        os.kill(pid, signal.SIGSTOP)
    try:
        yield
    finally:
        for pid in quem:
            os.kill(pid, signal.SIGCONT)


ESCOLHE_A_SAIDA = """
local metadados = ObjectManager { Interest { type = "metadata", Constraint { "metadata.name", "=", "default" } } }
metadados:connect("object-added", function (_, metadado)
  print("pronto")
  Core.timeout_add(%(daqui_ms)d, function ()
    for _, chave in ipairs { "default.configured.audio.sink", "default.audio.sink" } do
      metadado:set(0, chave, "Spa:String:JSON", %(valor)s)
    end
    return false
  end)
end)
metadados:activate()
"""


def _tem_som(cenario: Cenario) -> bool:
    return cenario.nivel == "kernel" and any(
        (i.faz if isinstance(i, Passo) else i.canal).startswith(("som.", "microfone.", "haptica.nivel"))
        for i in cenario.roteiro)


class Toca:
    gestos = frozenset({"som.toca", "som.fala", "som.escuta", "som.cala", "som.escolhe",
                        "som.reinicia", "som.saida_some", "som.saida_volta", "mesa.sem_som_do_computador"})

    def __init__(self) -> None:
        self._nossos: list[Any] = []

    def montar(self, cenario: Cenario) -> None:
        if not _tem_som(cenario):
            return
        exigir_a_vm()
        subprocess.run(["modprobe", "-a", *MODULOS], check=True)
        ocupadas = {c.porta for c in MESA.controles().values() if c.aparelho.transporte == "cabo"}
        for lugar, (porta, _nomes) in DO_COMPUTADOR.items():
            if porta not in ocupadas:
                self._ligar_a_saida(lugar)
        for lugar, controle in MESA.controles().items():
            if not MESA.placa(lugar):
                if controle.aparelho.transporte == "cabo":
                    raise RuntimeError(f"o controle de cabo {lugar} nasceu sem placa de som")
                voz = MESA.vozes[lugar] = VozDoRadio(controle._mandar)
                self._nossos.append(voz)
        sobe_depois = any(isinstance(i, Passo) and i.faz == "servico.sobe" for i in cenario.roteiro)
        self._esperar_os_nos([*MESA.placas] if sobe_depois else MESA.lugares())

    def _ligar_a_saida(self, lugar: int) -> None:
        porta, nomes = DO_COMPUTADOR[lugar]
        placa = MESA.placas[lugar] = PlacaUsb(nomes=nomes, id_usb=ID_DO_COMPUTADOR)
        self._nossos.append(placa)
        placa.ligar(porta)

    def _mudar_a_saida(self, volta: bool, qual: Any) -> None:
        if qual not in SAIDAS:
            raise ValueError(f"a saída é uma de {[*SAIDAS]}, veio {qual!r}")
        lugar = SAIDAS[qual]
        if (lugar in MESA.placas) is volta:
            raise RuntimeError(f"a saída «{qual}» já {'está de pé' if volta else 'sumiu'}")
        if volta:
            self._ligar_a_saida(lugar)
            self._esperar_o_no(lugar)
            return
        MESA.placas[lugar].desligar()
        esperar(lambda: not MESA.no_da_saida(lugar), PRAZO_DOS_NOS_S, f"a saída «{qual}» não sumiu do servidor de som")
        del MESA.placas[lugar]

    def _esperar_o_no(self, lugar: int) -> None:
        esperar(lambda: lugar in MESA.com_som(), PRAZO_DOS_NOS_S, f"o lugar {lugar} não apareceu com som e microfone")
        pactl("set-sink-volume", MESA.no_da_saida(lugar), "100%")
        pactl("set-source-volume", MESA.no("sources", lugar), "100%")

    def _esperar_os_nos(self, lugares: Sequence[int]) -> None:
        for lugar in lugares:
            self._esperar_o_no(lugar)
        self._assentar()

    def _assentar(self) -> None:
        antes, desde = "", time.monotonic()
        limite = desde + PRAZO_DE_ASSENTAR_S
        while time.monotonic() - desde < ASSENTADO_S and time.monotonic() < limite:
            agora = pactl("get-default-sink") + "".join(
                li.rsplit("\t", 1)[0] for li in pactl("list", "sinks", "short").splitlines())
            if agora != antes:
                antes, desde = agora, time.monotonic()
            time.sleep(0.1)

    def fazer(self, passo: Passo) -> None:
        exigir_a_vm()
        v = dict(passo.valores)
        lugar = passo.em or COMPUTADOR
        if passo.faz == "som.cala":
            self._calar()
        elif passo.faz == "mesa.sem_som_do_computador":
            for porta in [n for n in MESA.placas if n not in MESA.controles()]:
                MESA.placas.pop(porta).desligar()
        elif passo.faz in ("som.saida_some", "som.saida_volta"):
            self._mudar_a_saida(passo.faz == "som.saida_volta", v.get("saida", DO_REGISTRO.get(v.get("tipo", ""))))
        elif passo.faz == "som.toca":
            self._tocar(passo.em, v)
        elif passo.faz == "som.escolhe":
            nome = (MESA.no("sinks", lugar) if v.get("no") == "canal"
                    else MESA.no_da_saida(OUTRA if v.get("saida") == "outra" else lugar))
            if not nome:
                raise RuntimeError("a saída pedida não existe")
            (self._escolher_sem_o_aviso if v.get("sem_aviso") else partial(pactl, "set-default-sink"))(nome)
        elif passo.faz == "som.reinicia":
            self._soltar_os_ouvintes()
            self._calar()
            casa = _peca("casa")
            casa.do_servico("restart", *casa.DO_SOM)
            self._esperar_os_nos([n for n in MESA.placas])
        elif passo.faz == "som.escuta":
            self._soltar_os_ouvintes()
            time.sleep(v.get("pausa", 0.0))
            MESA.fala = (passo.em, np.zeros((TAXA, 2)), time.monotonic(), self._ouvintes(),
                         v.get("no", "canal"))
        else:
            no = v.pop("no", "canal")
            self._falar(passo.em, sinal(v.pop("sinal", "voz"), **v), no)
        time.sleep(passo.por_s)

    def _escolher_sem_o_aviso(self, nome: str) -> None:
        abrir = partial(subprocess.Popen, env=ambiente(), stdout=subprocess.PIPE, text=True)
        abertos = [abrir(["pactl", "subscribe"])]
        with tempfile.NamedTemporaryFile("w", suffix=".lua") as roteiro:
            roteiro.write(ESCOLHE_A_SAIDA % {"daqui_ms": ESPERA_DO_AVISO_S * 1000,
                                            "valor": json.dumps(json.dumps({"name": nome}, separators=(",", ":")))})
            roteiro.flush()
            try:
                abertos.append(abrir(["stdbuf", "-oL", "wpexec", roteiro.name]))
                abertos[-1].stdout.readline()
                with _wireplumber_parado():
                    time.sleep(2 * ESPERA_DO_AVISO_S)
                    abertos.append(abrir(["pw-metadata", "-m", "-n", "default"]))
                    time.sleep(ESPERA_DO_AVISO_S)
                time.sleep(ESPERA_DO_AVISO_S)
            finally:
                for aberto in abertos:
                    aberto.kill()
                ouvido, *_ = [aberto.communicate()[0] for aberto in abertos]
        ficou, avisou = pactl("get-default-sink").strip(), " on server " in ouvido
        if avisou or ficou != nome:
            raise RuntimeError(f"a saída não trocou sem aviso: ficou em {ficou}, aviso: {avisou}")

    def _calar(self) -> None:
        for *_resto, toque in MESA.toques:
            toque.parar()
        MESA.toques = []

    def _tocar(self, em: int | None, v: dict[str, Any]) -> None:
        por = v.pop("por", "sistema")
        alvo = "" if em is None else esperar(
            partial(MESA.no_da_saida, em), PRAZO_DOS_NOS_S, f"o lugar {em} não tem saída de som")
        x = sinal(v["sinal"], **{k: w for k, w in v.items() if k != "sinal"})
        MESA.toques = [t for t in MESA.toques if t[3].tocando()]
        MESA.toques.append((em, v, x, Toque(x, alvo, por)))

    def _falar(self, em: int | None, x: np.ndarray, no: str) -> None:
        self._soltar_os_ouvintes()
        ouvintes = self._ouvintes()
        comeco = MESA.falar(em or COMPUTADOR, em_16_bits(x))
        MESA.fala = (em, x, comeco, ouvintes, no)

    def _ouvintes(self) -> list[Captura]:
        ouvintes = [Captura(n) for n, dono in MESA.donos("sources").items() if dono is not None]
        esperar(lambda: all(len(c.fita.trecho()[1]) > OUVIDO_PRONTO_S * TAXA for c in ouvintes),
                PRAZO_DOS_NOS_S, "uma fonte do sistema não entregou som")
        return ouvintes

    def _soltar_os_ouvintes(self) -> None:
        if MESA.fala:
            for captura in MESA.fala[3]:
                captura.parar()
            MESA.fala = None

    def desmontar(self) -> None:
        self._soltar_os_ouvintes()
        self._calar()
        for novo in self._nossos:
            novo.desligar()
        self._nossos = []
        MESA.placas, MESA.vozes = {}, {}


class Ouve:
    no_compasso = frozenset({
        "som.nivel", "som.fundo", "som.estalo", "som.corte_ms", "som.canais", "som.falta_hz",
        "som.atraso_ms", "som.vazamento_db", "som.semelhanca", "haptica.nivel",
        "microfone.nivel", "microfone.fonte", "microfone.atraso_ms", "microfone.no_pc",
        "microfone.sobra_ms"})
    canais = no_compasso | {"som.saida_padrao", "som.fonte_padrao", "som.lugares"}

    def comecar(self, cenario: Cenario) -> None:
        self._ligado = _tem_som(cenario)

    def parar(self) -> None:
        self._ligado = False

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]:
        if not self._ligado:
            return ()
        if canal in ("som.saida_padrao", "som.fonte_padrao"):
            valor: Any = de_quem(pactl("get-default-sink" if "saida" in canal
                                       else "get-default-source").strip())
        elif canal == "som.lugares":
            valor = MESA.com_som()
        elif canal.startswith("microfone."):
            valor = self._microfone(canal)
        else:
            valor = self._saida(canal, em or COMPUTADOR)
        return () if valor is None else (Leitura(canal, em, valor, time.monotonic()),)

    def _saida(self, canal: str, em: int) -> Any:
        if not MESA.toques or any(
                time.monotonic() < t[3].acabou + RABO_DO_SOM_S for t in MESA.toques):
            return None
        daqui = next((t for t in MESA.toques if (t[0] or COMPUTADOR) == em), None)
        inicio, som, haptica = MESA.saida(
            em, daqui[3].comeco if daqui else min(t[3].comeco for t in MESA.toques))
        if canal not in ("som.nivel", "haptica.nivel") and not len(parte_ativa(som)):
            return None
        medida = medir(som, TAXA, daqui[2] if daqui else None)
        if canal[4:] in medida:
            return medida[canal[4:]]
        if canal == "som.estalo":
            raise ValueError(f"som de menos de {BLOCO_DO_ESTALO * 1000 // TAXA} ms")
        if canal == "haptica.nivel":
            return nivel_db(parte_ativa(haptica))
        if canal == "som.vazamento_db":
            alheios = [hz for t in MESA.toques if t is not daqui for hz in _tons(t[1])]
            return vazamento_db(som, alheios) if alheios else None
        if daqui is None:
            return None
        if canal == "som.canais":
            return tons_por_canal(np.hstack([som, haptica]) if MESA.placa(em) else som,
                                  _tons(daqui[1]))
        referencia = daqui[2][:, 0]
        atraso, _ganho, parecido = seguir(referencia, som[:, 0])
        if canal == "som.semelhanca":
            return round(parecido, 3)
        if canal == "som.atraso_ms":
            return round((inicio + atraso / TAXA - daqui[3].comeco) * 1000)
        return len(bandas_que_faltam(referencia, som[:, 0]))

    def _microfone(self, canal: str) -> Any:
        if not MESA.fala:
            return None
        em, x, comeco, ouvintes, qual = MESA.fala
        if time.monotonic() < comeco + len(x) / TAXA + RABO_DA_VOZ_S:
            return None
        lugar = em or COMPUTADOR
        dele = next((c for c in ouvintes if c.fonte == MESA.no("sources", lugar, qual)), None)
        if canal == "microfone.sobra_ms":
            return dele and round(len(parte_ativa(dele.fita.trecho()[1], -50)) * 1000 / TAXA)
        achados = {}
        for captura in ouvintes:
            inicio, y = captura.fita.trecho(comeco)
            atraso, ganho, parecido = seguir_a_voz(x[:, 0], y[:, 0])
            achados[captura.fonte] = (20 * np.log10(ganho + 1e-6), parecido,
                                      (inicio + atraso / TAXA - comeco) * 1000)
        donos = MESA.donos("sources")
        if canal == "microfone.fonte":
            return sorted({donos.get(f) for f, a in achados.items() if a[1] > 0.5} - {None})
        if canal == "microfone.no_pc":
            return max((round(a[0], 1) for f, a in achados.items() if donos.get(f) == COMPUTADOR),
                       default=None)
        if dele is None or achados[dele.fonte][1] < 0.5:
            return None
        return round(achados[dele.fonte][0 if canal == "microfone.nivel" else 2], 1)


def _tons(v: Mapping[str, Any]) -> list[float]:
    hz = v.get("hz") or TONS.get(v["sinal"], ())
    return list(hz) if isinstance(hz, (list, tuple)) else [hz]


def medir(x: np.ndarray, taxa: int = TAXA,
          referencia: np.ndarray | None = None) -> dict[str, float]:
    toca, achados = parte_ativa(x), estalos(x, taxa)
    return {"nivel": max((nivel_db(toca[:, c]) for c in range(toca.shape[1])), default=-120.0),
            "fundo": fundo_de_escala(x),
            **({} if achados is None else {"estalo": achados}), "corte_ms": cortes_ms(x, taxa, referencia)}


ESTIMULOS = (Toca,)
OBSERVADORES = (Ouve,)


def pousado(segundos: float, com_microfone: bool) -> dict[str, Any]:
    fontes = [f"{n}.monitor" for n in nos("sinks") if e_do_controle(n)]
    if com_microfone:
        fontes += [n for n in nos("sources") if e_do_controle(n) and not n.endswith(".monitor")]
    ouvintes = [Captura(f, 4 if "alsa_output" in f else 2) for f in fontes]
    time.sleep(segundos)
    lido: dict[str, Any] = {}
    for i, captura in enumerate(ouvintes):
        captura.parar()
        x = captura.fita.trecho()[1]
        lido[f"{i + 1}: {captura.fonte.split('.')[0]}"] = {
            **medir(x), "por_canal": [nivel_db(x[:, c]) for c in range(x.shape[1])],
            "segundos": round(len(x) / TAXA, 1)}
    return {"saida_padrao": de_quem(pactl("get-default-sink").strip()),
            "fonte_padrao": de_quem(pactl("get-default-source").strip()), "nos": lido}


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python3 -m bancada.som")
    s = p.add_subparsers(dest="faz", required=True)
    q = s.add_parser("pousado", help="mede os controles de verdade, só leitura, sem gravar nada")
    q.add_argument("--s", type=float, default=10.0)
    q.add_argument("--microfone", action="store_true")
    o = s.add_parser("onda", help="escreve um sinal num arquivo .wav")
    o.add_argument("sinal")
    o.add_argument("arquivo")
    o.add_argument("--s", type=float, default=10.0)
    a = p.parse_args(argv)
    if a.faz == "pousado":
        print(json.dumps(pousado(a.s, a.microfone), ensure_ascii=False, indent=1))
        return 0
    x = em_16_bits(sinal(a.sinal, s=a.s))
    with wave.open(a.arquivo, "wb") as w:
        w.setparams((x.shape[1], 2, TAXA, 0, "NONE", ""))
        w.writeframes(x.tobytes())
    return 0


if __name__ == "__main__":
    sys.exit(main())
