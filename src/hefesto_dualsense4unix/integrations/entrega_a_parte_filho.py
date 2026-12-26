from __future__ import annotations

import collections
import gc
import math
import mmap
import os
import select
import socket
import struct
import sys
import time
import zlib
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from hefesto_dualsense4unix.core.curva_do_analogico import Curva

OP_PAD: Final = 1
OP_REGRA: Final = 2
OP_SOLTAR: Final = 3
OP_CURSOR: Final = 4
OP_PASSO: Final = 5

NO_UHID: Final = 0
NO_HIDG: Final = 1
NO_UINPUT: Final = 2

EIXO: Final = 0
GATILHO: Final = 1
BOTAO: Final = 2
HAT_X: Final = 3
HAT_Y: Final = 4

CORPO: Final = 63
CABECA: Final = struct.Struct("<BBB")
ABERTURA: Final = struct.Struct("<BH")
CURVA: Final = struct.Struct("<BddBdBBdd")
PASSO: Final = struct.Struct("<Bddddd")
MAO: Final = struct.Struct("<BB4B")
CODIGO: Final = struct.Struct("<BBHBB")

LUGARES: Final = 32
TAMANHO_DO_LUGAR: Final = 128
QUADRO: Final = LUGARES * TAMANHO_DO_LUGAR
ESTADO: Final = 0
CONTA: Final = struct.Struct("<II")
CONTA_EM: Final = 4
BATIDA: Final = struct.Struct("<I")
BATIDA_EM: Final = 12
CORPO_EM: Final = 16
LIVRE: Final = 0
ABERTO: Final = 1
CAIU: Final = 2
SEM_FONTE: Final = 3

IDADE_DA_FILA_S: Final = 0.008
LEITURA: Final = 128
TETO_DA_DRENAGEM: Final = 70
SOBRA_DO_CURSOR_S: Final = 0.25
SEM_BATIDA_S: Final = 0.5
MUDA_S: Final = 0.4
FILA_VELHA_S: Final = 0.06
RELATO_NOVO_S: Final = 0.005
BATIDA_DO_PAD_S: Final = 0.008
CENTRO: Final = 128
SEQUENCIA: Final = 6
DIGITAL: Final = slice(7, 10)
PS: Final = 1 << 16
DPAD: Final = 0x0F
_UHID_INPUT2: Final = 12
_CABECA_DO_UHID: Final = struct.pack("<IH", _UHID_INPUT2, CORPO + 1) + b"\x01"
_RELATO_USB: Final = 0x01
_RELATO_RADIO: Final = 0x31
_TAMANHO_DO_RADIO: Final = 78
_SEMENTE_DO_RADIO: Final = b"\xa1"
_COM_SOM: Final = 0x02
_EVENTO: Final = struct.Struct("llHHi")
_EV_KEY: Final = 1
_EV_REL: Final = 2
_EV_ABS: Final = 3
_FIM_DO_QUADRO: Final = _EVENTO.pack(0, 0, 0, 0, 0)
_HAT: Final = ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1))
_AMOSTRA: Final = ((0, 1), (6, 15), (32, 33), (36, 37), (40, CORPO))
_DIGITAL_DESLOCA: Final = 8 * 7
_TUDO_DIGITAL: Final = 0xFFFFFF
_GATILHOS_NO_CORPO: Final = 0xFFFF << (8 * 4)


def o_corpo_do_relato(relato: bytes) -> bytes | None:
    if not relato:
        return None
    if relato[0] == _RELATO_USB:
        return relato[1:1 + CORPO] if len(relato) >= 1 + CORPO else None
    if relato[0] != _RELATO_RADIO or len(relato) != _TAMANHO_DO_RADIO or relato[1] & _COM_SOM:
        return None
    if zlib.crc32(_SEMENTE_DO_RADIO + relato[:-4]) & 0xFFFFFFFF != int.from_bytes(
            relato[-4:], "little"):
        return None
    return relato[2:2 + CORPO]


def velocidade_do_cursor(
    x: int, y: int, velocidade: float, zona: float, expoente: float,
) -> tuple[float, float]:
    nx, ny = (x - CENTRO) / CENTRO, (y - CENTRO) / CENTRO
    modulo = math.hypot(nx, ny)
    zona /= CENTRO
    if modulo <= zona:
        return 0.0, 0.0
    vel = min(1.0, (modulo - zona) / (1.0 - zona)) ** expoente * velocidade
    return vel * (nx / modulo), vel * (ny / modulo)


class Fonte:
    __slots__ = ("cru", "fd", "visto_em")

    def __init__(self, fd: int) -> None:
        os.set_blocking(fd, False)
        self.fd = fd
        self.cru: bytes | None = None
        self.visto_em = -math.inf

    def ler(self) -> bool:
        relato = os.read(self.fd, LEITURA)
        if not relato:
            raise OSError("fim do relato")
        corpo = o_corpo_do_relato(relato)
        if corpo is None:
            return False
        self.cru = corpo
        return True

    def drenar(self, agora: float) -> None:
        try:
            for _ in range(TETO_DA_DRENAGEM):
                if self.ler():
                    self.visto_em = agora
        except BlockingIOError:
            return


class Lugar:
    __slots__ = ("base", "contagem", "quadro")

    def __init__(self, quadro: mmap.mmap, indice: int) -> None:
        self.quadro, self.base, self.contagem = quadro, indice * TAMANHO_DO_LUGAR, [0, 0]
        CONTA.pack_into(quadro, self.base + CONTA_EM, 0, 0)
        self.dizer(ABERTO)

    def dizer(self, estado: int) -> None:
        self.quadro[self.base + ESTADO] = estado

    def contar(self, qual: int) -> None:
        self.contagem[qual] = (self.contagem[qual] + 1) & 0xFFFFFFFF
        CONTA.pack_into(self.quadro, self.base + CONTA_EM, *self.contagem)


class Pad:
    def __init__(
        self, fonte: Fonte, fd: int, no: int, lugar: Lugar, seq: int, codigos: bytes,
    ) -> None:
        self.codigos = list(CODIGO.iter_unpack(codigos))
        self.valores: list[int | None] = [None] * len(self.codigos)
        self.fonte, self.fd, self.no, self.lugar, self.seq = fonte, fd, no, lugar, seq
        self.fila: collections.deque[tuple[float, bytes]] = collections.deque()
        self.servico = 0
        self.direto = 0
        self.curva: tuple[Curva, bool] | None = None
        self.do_ps = 0
        self.ultimo: bytes | None = None
        self.proximo = math.inf

    def seguir(self, regra: bytes) -> None:
        self.servico = int.from_bytes(regra[:CORPO], "little")
        self.direto = int.from_bytes(regra[CORPO:2 * CORPO], "little")
        self.curva = a_curva(regra[2 * CORPO:])

    def compor(self) -> bytes:
        cru = self.fonte.cru
        assert cru is not None
        direto = self.direto
        if self.curva is not None:
            curva, segurado = self.curva
            cru = com_a_curva(cru, curva, segurado)
        n = int.from_bytes(cru, "little")
        digital = (n >> _DIGITAL_DESLOCA) & _TUDO_DIGITAL
        if digital & PS or self.do_ps:
            direto = self._sem_o_do_ps(digital, direto)
        return (((n ^ self.servico) & direto) ^ self.servico).to_bytes(CORPO, "little")

    def _sem_o_do_ps(self, digital: int, direto: int) -> int:
        apertado = digital & ~DPAD & ~PS
        if digital & DPAD < 8:
            apertado |= DPAD
        self.do_ps = apertado if digital & PS else self.do_ps & apertado
        if digital & PS:
            return direto & ~(_TUDO_DIGITAL << _DIGITAL_DESLOCA) & ~_GATILHOS_NO_CORPO
        return direto & ~(self.do_ps << _DIGITAL_DESLOCA)

    def andar(self) -> None:
        if self.fonte.cru is None:
            return
        corpo = self.compor()
        if self.ultimo is not None and corpo[:SEQUENCIA] == self.ultimo[:SEQUENCIA] and (
                corpo[SEQUENCIA + 1:] == self.ultimo[SEQUENCIA + 1:]):
            return
        self.ultimo = corpo
        self._mandar(corpo)

    def bater(self) -> None:
        if self.ultimo is None or self.no == NO_UINPUT or self.fila:
            self.proximo = math.inf
            return
        self._mandar(self.ultimo)

    def _mandar(self, corpo: bytes) -> None:
        self.seq = (self.seq + 1) & 0xFF
        sai = corpo[:SEQUENCIA] + bytes((self.seq,)) + corpo[SEQUENCIA + 1:]
        lugar = self.lugar
        inicio = lugar.base + CORPO_EM
        lugar.quadro[inicio:inicio + CORPO] = sai
        if self.no == NO_UINPUT:
            self._escrever_os_eventos(sai)
            return
        if self.no == NO_UHID:
            os.write(self.fd, _CABECA_DO_UHID + sai)
            lugar.contar(1)
            self.proximo = time.monotonic() + BATIDA_DO_PAD_S
            return
        fila, agora = self.fila, time.monotonic()
        if fila and so_a_amostra_muda(fila[-1][1], sai):
            fila[-1] = (agora, sai)
        else:
            fila.append((agora, sai))
        while len(fila) > 1 and agora - fila[0][0] > IDADE_DA_FILA_S:
            fila.popleft()
        self.escoar()

    def _escrever_os_eventos(self, corpo: bytes) -> None:
        eventos = []
        for i, (tipo, onde, codigo, liga, desliga) in enumerate(self.codigos):
            antes = self.valores[i]
            valor = o_valor(corpo, tipo, onde, liga, desliga, bool(antes))
            if valor == antes:
                continue
            self.valores[i] = valor
            classe = _EV_KEY if tipo in (GATILHO, BOTAO) else _EV_ABS
            eventos.append(_EVENTO.pack(0, 0, classe, codigo, valor))
        if eventos:
            os.write(self.fd, b"".join(eventos) + _FIM_DO_QUADRO)
            self.lugar.contar(1)

    def escoar(self) -> None:
        while self.fila:
            try:
                os.write(self.fd, b"\x01" + self.fila[0][1])
            except BlockingIOError:
                self.proximo = math.inf
                return
            self.fila.popleft()
            self.lugar.contar(1)
            self.proximo = time.monotonic() + BATIDA_DO_PAD_S


def o_valor(corpo: bytes, tipo: int, onde: int, liga: int, desliga: int, antes: bool) -> int:
    if tipo == EIXO:
        return corpo[onde]
    if tipo == GATILHO:
        return int(corpo[onde] > desliga if antes else corpo[onde] >= liga)
    if tipo == BOTAO:
        return int(bool(corpo[onde] & liga))
    hat = corpo[7] & DPAD
    return _HAT[hat][tipo - HAT_X] if hat < len(_HAT) else 0


def so_a_amostra_muda(velho: bytes, novo: bytes) -> bool:
    return velho[7:15] == novo[7:15] and velho[:6] == novo[:6] and (
        velho[32] == novo[32] and velho[36] == novo[36] and velho[40:] == novo[40:])


def a_curva(regra: bytes) -> tuple[Curva, bool] | None:
    if len(regra) < CURVA.size:
        return None
    from hefesto_dualsense4unix.core.curva_do_analogico import CURVAS, EIXOS, Curva

    vale, interna, externa, forma, sensibilidade, inverter, troca, inicio, fim = (
        CURVA.unpack_from(regra))
    if not vale:
        return None
    return Curva(
        zona_interna=interna, zona_externa=externa, forma=CURVAS[forma],
        sensibilidade=sensibilidade,
        inverter=frozenset(e for i, e in enumerate(EIXOS) if inverter >> i & 1),
        trocar=bool(troca), gatilho_inicio=inicio, gatilho_fim=fim), False


def com_a_curva(cru: bytes, curva: Curva, segurado: bool) -> bytes:
    from hefesto_dualsense4unix.core import curva_do_analogico as c

    lx, ly, rx, ry, l2, r2 = cru[:6]
    eixos = (*c.moldar(curva, lx, ly), *c.moldar(curva, rx, ry))
    eixos = c.inverter_e_trocar(curva, *eixos, segurado)
    return bytes((*eixos, c.gatilho(curva, l2), c.gatilho(curva, r2))) + cru[6:]


class Cursor:
    def __init__(self, fd: int, fontes: list[Fonte], lugar: Lugar) -> None:
        self.fd, self.fontes, self.lugar = fd, fontes, lugar
        self.regra: tuple[float, ...] = (0.0, 0.0, 0.0, 1.0, 1.0)
        self.maos: list[tuple[int, int, tuple[int, ...]]] = []
        self.mexe = False
        self.drenado_em = time.monotonic()
        self.proximo = math.inf
        self.parado_em = math.inf
        self.resto_x = self.resto_y = 0.0
        self.batida, self.batida_em = -1, -math.inf

    def seguir(self, dito: bytes) -> None:
        mexe, *regra = PASSO.unpack_from(dito)
        self.regra = tuple(regra)
        self.maos = [(m[0], m[1], tuple(m[2:])) for m in MAO.iter_unpack(dito[PASSO.size:])]
        self.mexe = bool(mexe)
        if self.mexe and self.proximo is math.inf:
            self.proximo = time.monotonic()

    def passo(self) -> None:
        agora = time.monotonic()
        periodo, velocidade, zona, expoente, fator = self.regra
        for fonte in self.fontes:
            fonte.drenar(agora)
        antes, self.drenado_em = self.drenado_em, agora
        if self.fontes and agora - antes > FILA_VELHA_S:
            self.proximo = agora + RELATO_NOVO_S
            return
        batida = BATIDA.unpack_from(self.lugar.quadro, self.lugar.base + BATIDA_EM)[0]
        if batida != self.batida:
            self.batida, self.batida_em = batida, agora
        elif agora - self.batida_em > SEM_BATIDA_S:
            self.mexe, self.proximo, self.parado_em = False, math.inf, math.inf
            self.resto_x = self.resto_y = 0.0
            return
        vx = vy = 0.0
        for qual, sticks, dito in self.maos:
            eixos = dito
            if qual:
                fonte = self.fontes[qual - 1]
                if fonte.cru is not None and agora - fonte.visto_em < MUDA_S:
                    eixos = tuple(fonte.cru[:4])
            for i in (0, 1):
                if sticks >> i & 1:
                    dx, dy = velocidade_do_cursor(
                        eixos[2 * i], eixos[2 * i + 1], velocidade, zona, expoente)
                    vx, vy = vx + dx, vy + dy
        self.proximo = max(self.proximo + periodo, agora + periodo / 2)
        if not (vx or vy):
            self.resto_x = self.resto_y = 0.0
            if self.mexe or self.parado_em is math.inf:
                self.parado_em = agora
            elif agora - self.parado_em > SOBRA_DO_CURSOR_S:
                self.proximo = self.parado_em = math.inf
            return
        self.parado_em = math.inf
        self.resto_x += vx * periodo * fator
        self.resto_y += vy * periodo * fator
        ix, iy = int(self.resto_x), int(self.resto_y)
        self.resto_x -= ix
        self.resto_y -= iy
        if ix or iy:
            passos = [_EVENTO.pack(0, 0, _EV_REL, c, n) for c, n in ((0, ix), (1, iy)) if n]
            os.write(self.fd, b"".join(passos) + _FIM_DO_QUADRO)
            self.lugar.contar(1)


class Entrega:
    def __init__(self, porta: socket.socket, quadro: mmap.mmap) -> None:
        self.porta, self.quadro = porta, quadro
        self.pads: dict[int, Pad] = {}
        self.cursores: dict[int, Cursor] = {}
        self.vez = select.poll()
        self.vez.register(porta.fileno(), select.POLLIN)
        self.das_fontes: dict[int, tuple[int, Pad]] = {}
        self.das_filas: dict[int, tuple[int, Pad]] = {}

    def correr(self) -> None:
        while True:
            for fd, evento in self.vez.poll(self._prazo()):
                if fd == self.porta.fileno():
                    if not self._obedecer():
                        return
                elif fd in self.das_fontes:
                    self._relato(*self.das_fontes[fd])
                elif fd in self.das_filas:
                    self._fila(*self.das_filas[fd], evento)
            agora = time.monotonic()
            for indice, cursor in list(self.cursores.items()):
                if agora >= cursor.proximo:
                    self._cuidar(indice, cursor.passo)
            for indice, pad in list(self.pads.items()):
                if agora >= pad.proximo and self._cuidar(indice, pad.bater):
                    self._vigiar_a_fila(indice, pad)

    def _prazo(self) -> int | None:
        dos_cursores = (c.proximo for c in self.cursores.values())
        dos_pads = (p.proximo for p in self.pads.values())
        proximo = min((*dos_cursores, *dos_pads), default=math.inf)
        if proximo is math.inf:
            return None
        return max(0, math.ceil((proximo - time.monotonic()) * 1000))

    def _cuidar(self, indice: int, gesto: Any, caida: int = CAIU) -> bool:
        try:
            gesto()
            return True
        except OSError:
            self._soltar(indice, caida)
            return False

    def _relato(self, indice: int, pad: Pad) -> None:
        try:
            novo = pad.fonte.ler()
        except BlockingIOError:
            return
        except OSError:
            self._largar_a_fonte(pad)
            pad.lugar.dizer(SEM_FONTE)
            return
        if novo:
            pad.lugar.contar(0)
            self._andar(indice, pad)

    def _andar(self, indice: int, pad: Pad) -> None:
        if not self._cuidar(indice, pad.andar):
            return
        self._vigiar_a_fila(indice, pad)

    def _vigiar_a_fila(self, indice: int, pad: Pad) -> None:
        vigiada = pad.fd in self.das_filas
        if pad.fila and not vigiada:
            self.das_filas[pad.fd] = (indice, pad)
            self.vez.register(pad.fd, select.POLLOUT)
        elif vigiada and not pad.fila:
            del self.das_filas[pad.fd]
            self.vez.unregister(pad.fd)

    def _fila(self, indice: int, pad: Pad, evento: int) -> None:
        if evento & (select.POLLERR | select.POLLHUP | select.POLLNVAL) and not (
                evento & select.POLLOUT):
            self._soltar(indice, CAIU)
        elif self._cuidar(indice, pad.escoar):
            self._vigiar_a_fila(indice, pad)

    def _obedecer(self) -> bool:
        dito, fds, _, _ = socket.recv_fds(self.porta, 4096, 16)
        if not dito:
            return False
        op, indice, extra = CABECA.unpack_from(dito)
        resto = dito[CABECA.size:]
        if op == OP_PAD:
            self._soltar(indice, ABERTO)
            seq, codigos = ABERTURA.unpack_from(resto)
            meio = ABERTURA.size + codigos
            pad = Pad(Fonte(fds[1]), fds[0], extra, Lugar(self.quadro, indice), seq,
                      resto[ABERTURA.size:meio])
            pad.seguir(resto[meio:])
            self.pads[indice] = pad
            self.das_fontes[pad.fonte.fd] = (indice, pad)
            self.vez.register(pad.fonte.fd, select.POLLIN)
        elif op == OP_REGRA:
            alvo = self.pads.get(indice)
            if alvo is not None:
                alvo.seguir(resto)
                self._andar(indice, alvo)
        elif op == OP_CURSOR:
            self._soltar(indice, ABERTO)
            self.cursores[indice] = Cursor(
                fds[0], [Fonte(fd) for fd in fds[1:]], Lugar(self.quadro, indice))
            self.cursores[indice].seguir(resto)
        elif op == OP_PASSO:
            cursor = self.cursores.get(indice)
            if cursor is not None:
                cursor.seguir(resto)
        elif op == OP_SOLTAR:
            self._soltar(indice, LIVRE)
        return True

    def _largar_a_fonte(self, pad: Pad) -> None:
        if self.das_fontes.pop(pad.fonte.fd, None) is not None:
            self.vez.unregister(pad.fonte.fd)
            os.close(pad.fonte.fd)

    def _soltar(self, indice: int, estado: int) -> None:
        pad = self.pads.pop(indice, None)
        if pad is not None:
            self._largar_a_fonte(pad)
            if self.das_filas.pop(pad.fd, None) is not None:
                self.vez.unregister(pad.fd)
            os.close(pad.fd)
        cursor = self.cursores.pop(indice, None)
        if cursor is not None:
            for fd in (cursor.fd, *(f.fd for f in cursor.fontes)):
                os.close(fd)
        self.quadro[indice * TAMANHO_DO_LUGAR + ESTADO] = estado


def main(argv: list[str]) -> int:
    porta = socket.socket(fileno=int(argv[1]))
    quadro = mmap.mmap(int(argv[2]), QUADRO)
    gc.collect()
    gc.freeze()
    gc.disable()
    quadro[ESTADO] = ABERTO
    Entrega(porta, quadro).correr()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
