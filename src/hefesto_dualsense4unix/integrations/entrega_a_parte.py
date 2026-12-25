from __future__ import annotations

import contextlib
import mmap
import os
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Final

from hefesto_dualsense4unix.integrations import entrega_a_parte_filho as filho
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

ESPERA_DO_SOLTAR_S: Final = 0.1
PASSO_DA_ESPERA_S: Final = 0.0005
RECUO_DA_QUEDA_S: Final = 5.0
ESPERA_DO_PRONTO_S: Final = 3.0

_CORPO_TODO: Final = (1 << (8 * filho.CORPO)) - 1


def _faixa(inicio: int, fim: int) -> int:
    return sum(0xFF << (8 * i) for i in range(inicio, fim))


EIXOS: Final = _faixa(0, 4)
GATILHOS: Final = _faixa(4, 6)
TOQUE: Final = 0x02 << (8 * 9)
BOTOES: Final = _faixa(7, 9) | TOQUE
JANELA: Final = _faixa(15, 40)
DIGITAL: Final = _faixa(7, 10)


@dataclass(frozen=True, slots=True)
class OQuePassa:
    mascara: int = 0
    crus: frozenset[str] = frozenset()
    curva: bytes = b""


NADA: Final = OQuePassa()


class _Processo:
    def __init__(self) -> None:
        self.trava = threading.RLock()
        self.porta: socket.socket | None = None
        self.quadro: mmap.mmap | None = None
        self.proc: subprocess.Popen[bytes] | None = None
        self.livres: list[int] = []
        self.recuo_ate = 0.0

    def vivo(self) -> bool:
        return self.porta is not None

    def pronto(self) -> bool:
        return self.garantir() and self.quadro is not None and (
            self.quadro[filho.ESTADO] == filho.ABERTO)

    def esperar(self) -> bool:
        prazo = time.monotonic() + ESPERA_DO_PRONTO_S
        while not self.pronto():
            if not self.vivo() or time.monotonic() > prazo:
                return False
            time.sleep(PASSO_DA_ESPERA_S * 10)
        return True

    def garantir(self) -> bool:
        with self.trava:
            if self.porta is not None:
                return True
            if time.monotonic() < self.recuo_ate:
                return False
            try:
                self._lancar()
            except OSError as exc:
                self.recuo_ate = time.monotonic() + RECUO_DA_QUEDA_S
                logger.warning("entrega_a_parte_nao_subiu", err=str(exc))
                return False
            return True

    def _lancar(self) -> None:
        from hefesto_dualsense4unix.integrations.filho_de_som import lancar_filho

        nossa, dele = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        memoria = os.memfd_create("hefesto-entrega", os.MFD_CLOEXEC)
        try:
            os.ftruncate(memoria, filho.QUADRO)
            quadro = mmap.mmap(memoria, filho.QUADRO)
            proc = lancar_filho(
                [sys.executable, "-m", filho.__name__, str(dele.fileno()), str(memoria)],
                stdin=subprocess.DEVNULL, pass_fds=(dele.fileno(), memoria))
        except OSError:
            nossa.close()
            raise
        finally:
            dele.close()
            os.close(memoria)
        nossa.setblocking(False)
        self.porta, self.quadro, self.proc = nossa, quadro, proc
        self.livres = list(range(1, filho.LUGARES))
        threading.Thread(
            target=self._velar, args=(proc,), name="hefesto-entrega", daemon=True).start()
        logger.info("entrega_a_parte_subiu", pid=proc.pid)

    def _velar(self, proc: subprocess.Popen[bytes]) -> None:
        codigo = proc.wait()
        with self.trava:
            if self.proc is not proc:
                return
            self._largar()
            self.recuo_ate = time.monotonic() + RECUO_DA_QUEDA_S
        logger.warning("entrega_a_parte_caiu", codigo=codigo)
        for canal in list(_CANAIS):
            canal.o_filho_caiu()

    def _largar(self) -> None:
        porta, self.porta, self.proc = self.porta, None, None
        if porta is not None:
            with contextlib.suppress(OSError):
                porta.close()

    def dizer(
        self, op: int, indice: int, extra: int, resto: bytes, fds: Sequence[int] = (),
    ) -> bool:
        porta = self.porta
        if porta is None:
            return False
        dito = filho.CABECA.pack(op, indice, extra) + resto
        try:
            if fds:
                socket.send_fds(porta, [dito], list(fds))
            else:
                porta.send(dito)
            return True
        except OSError as exc:
            logger.warning("entrega_a_parte_nao_ouve", err=str(exc))
            self.derrubar()
            return False

    def derrubar(self) -> None:
        proc = self.proc
        if proc is not None:
            with contextlib.suppress(OSError):
                proc.kill()

    def parar(self) -> None:
        with self.trava:
            proc = self.proc
            self._largar()
        if proc is not None:
            with contextlib.suppress(subprocess.TimeoutExpired):
                proc.wait(1.0)


PROCESSO = _Processo()
_CANAIS: set[Any] = set()


class Canal:
    def __init__(
        self, indice: int, ao_cair: Callable[[], None], fontes: Sequence[int],
    ) -> None:
        self._fontes = tuple(fontes)
        self.indice, self._ao_cair = indice, ao_cair
        self.ultimo: bytes | None = None
        self.solto = False
        self._batida, self._batida_em = 0, 0.0
        self._lidos = -1
        self._quadro = PROCESSO.quadro
        self._base = indice * filho.TAMANHO_DO_LUGAR
        _CANAIS.add(self)

    def estado(self) -> int:
        quadro = self._quadro
        return filho.CAIU if quadro is None else quadro[self._base + filho.ESTADO]

    def contas(self) -> tuple[int, int]:
        assert self._quadro is not None
        lidos, escritos = filho.CONTA.unpack_from(self._quadro, self._base + filho.CONTA_EM)
        return lidos, escritos

    def parou(self) -> bool:
        antes, self._lidos = self._lidos, self.contas()[0]
        return antes == self._lidos

    def corpo_no_jogo(self) -> bytes:
        assert self._quadro is not None
        inicio = self._base + filho.CORPO_EM
        return self._quadro[inicio:inicio + filho.CORPO]

    def bater(self) -> None:
        quadro = self._quadro
        if quadro is not None:
            antes, self._batida_em = self._batida_em, time.monotonic()
            if self._batida_em - antes > filho.SEM_BATIDA_S / 2:
                self.ultimo = None
            self._batida = (self._batida + 1) & 0xFFFFFFFF
            filho.BATIDA.pack_into(quadro, self._base + filho.BATIDA_EM, self._batida)

    def dizer(self, op: int, resto: bytes) -> bool:
        if self.solto:
            return False
        if resto == self.ultimo:
            return True
        self.ultimo = resto
        return PROCESSO.dizer(op, self.indice, 0, resto)

    def soltar(self) -> None:
        if self.solto:
            return
        self._fechar()
        with PROCESSO.trava:
            if self._quadro is not PROCESSO.quadro or not PROCESSO.vivo():
                return
            if not PROCESSO.dizer(filho.OP_SOLTAR, self.indice, 0, b""):
                return
            prazo = time.monotonic() + ESPERA_DO_SOLTAR_S
            while self.estado() != filho.LIVRE and self.estado() != filho.CAIU:
                if time.monotonic() > prazo:
                    PROCESSO.derrubar()
                    return
                time.sleep(PASSO_DA_ESPERA_S)
            PROCESSO.livres.append(self.indice)

    def _fechar(self) -> None:
        self.solto = True
        _CANAIS.discard(self)
        fontes, self._fontes = self._fontes, ()
        for fonte in fontes:
            with contextlib.suppress(OSError):
                os.close(fonte)

    def o_filho_caiu(self) -> None:
        if self.solto:
            return
        self._fechar()
        with contextlib.suppress(Exception):
            self._ao_cair()


def abrir(
    op: int, extra: int, resto: bytes, destino: int, fontes: Sequence[int],
    ao_cair: Callable[[], None],
) -> Canal | None:
    with PROCESSO.trava:
        if not PROCESSO.pronto() or not PROCESSO.livres:
            for fonte in fontes:
                os.close(fonte)
            return None
        canal = Canal(PROCESSO.livres.pop(0), ao_cair, fontes)
        quadro = PROCESSO.quadro
        assert quadro is not None
        quadro[canal._base + filho.ESTADO] = filho.ABERTO
        if not PROCESSO.dizer(op, canal.indice, extra, resto, (destino, *fontes)):
            canal._fechar()
            return None
        return canal


def regra(corpo: bytes, passa: OQuePassa, mudados: int, janela: bool) -> bytes:
    direto = passa.mascara & ~mudados
    direto = direto | JANELA if janela else direto & ~TOQUE
    n = int.from_bytes(corpo, "little") & ~(direto & ~DIGITAL)
    return (n.to_bytes(filho.CORPO, "little") + direto.to_bytes(filho.CORPO, "little")
            + passa.curva)


class PadAParte:
    _entrega: Canal | None = None
    _passa: OQuePassa = NADA
    _passa_novo: OQuePassa | None = None
    _da_fonte: str | None = None

    def _trava_da_entrega(self) -> Any:
        raise NotImplementedError

    def _no_da_entrega(self) -> tuple[int, int, int, bytes] | None:
        raise NotImplementedError

    def _a_regra(self) -> bytes:
        raise NotImplementedError

    def _voltar_da_entrega(self, entrega: Canal) -> None:
        raise NotImplementedError

    def entrega_viva(self, fonte: str | None = None) -> bool:
        entrega = self._entrega
        return (entrega is not None and entrega.estado() == filho.ABERTO
                and fonte in (None, self._da_fonte))

    def conferir_a_entrega(self, chegam_relatos: bool) -> None:
        entrega = self._entrega
        if entrega is not None and entrega.parou() and chegam_relatos:
            logger.warning("entrega_a_parte_parada", fonte=self._da_fonte)
            PROCESSO.derrubar()

    def combinar(self, passa: OQuePassa, soltos: frozenset[str]) -> frozenset[str]:
        from hefesto_dualsense4unix.integrations.uhid_gamepad import os_bits_dos_botoes

        self._passa_novo = passa
        if self._entrega is None or not soltos:
            return soltos
        return frozenset(s for s in soltos if not os_bits_dos_botoes((s,)) & passa.mascara)

    def _comecar_o_quadro(self) -> None:
        if self._passa_novo is None:
            self._passa = NADA

    def _assumir_o_quadro(self) -> None:
        novo, self._passa_novo = self._passa_novo, None
        if novo is not None:
            self._passa = novo

    def ligar_a_entrega(self, fonte: str, abrir_o_no: Callable[[str], int]) -> bool:
        if not PROCESSO.pronto():
            return False
        try:
            fd = abrir_o_no(fonte)
        except OSError as exc:
            logger.warning("entrega_a_parte_sem_fonte", err=str(exc))
            return False
        with self._trava_da_entrega():
            self.recolher_a_entrega()
            destino = self._no_da_entrega()
            if destino is None:
                os.close(fd)
                return False
            no, nosso, seq, codigos = destino
            dita = self._a_regra()
            self._entrega = abrir(
                filho.OP_PAD, no, filho.ABERTURA.pack(seq, len(codigos)) + codigos + dita,
                nosso, (fd,), self.recolher_a_entrega)
            if self._entrega is None:
                return False
            self._entrega.ultimo, self._da_fonte = dita, fonte
        logger.info("entrega_a_parte_ligada", fonte=fonte, no=no)
        return True

    def recolher_a_entrega(self) -> None:
        with self._trava_da_entrega():
            entrega, self._entrega = self._entrega, None
            if entrega is None:
                return
            estado, contas = entrega.estado(), entrega.contas()
            entrega.soltar()
            self._voltar_da_entrega(entrega)
        logger.info("entrega_a_parte_recolhida", fonte=self._da_fonte, contas=contas,
                    estado=estado)
