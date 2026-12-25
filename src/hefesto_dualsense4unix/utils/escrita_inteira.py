from __future__ import annotations

import asyncio
import atexit
import contextlib
import os
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import Future
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from types import FrameType

from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

gesto_de_agora: ContextVar[str | None] = ContextVar("hefesto_gesto_de_agora", default=None)


def escrever_inteiro(
    alvo: Path | str, dados: bytes | str, *, no_disco_depois: bool | None = None
) -> None:
    alvo = Path(alvo)
    no_laco = dizer_se_grava_no_laco(alvo.name)
    if no_disco_depois is None:
        no_disco_depois = bool(gesto_de_agora.get()) or no_laco
    bruto = dados.encode("utf-8") if isinstance(dados, str) else dados
    alvo.parent.mkdir(parents=True, exist_ok=True)
    fd, temporario = tempfile.mkstemp(prefix=f".{alvo.name}.", suffix=".tmp", dir=alvo.parent)
    entregue = False
    try:
        resto = memoryview(bruto)
        while resto:
            resto = resto[os.write(fd, resto):]
        if not no_disco_depois:
            os.fsync(fd)
        os.replace(temporario, alvo)
        if no_disco_depois:
            entregue = _DURABILIDADE.pedir(fd, alvo)
    except BaseException:
        Path(temporario).unlink(missing_ok=True)
        raise
    finally:
        if not entregue:
            os.close(fd)


def dizer_se_grava_no_laco(alvo: str) -> bool:
    no_laco = no_fio_do_laco()
    if no_laco:
        _dizer_a_escrita_no_laco(alvo, sys._getframe(2))
    return no_laco


_ESCRITAS_NO_FIO_DO_LACO: set[str] = set()


def _dizer_a_escrita_no_laco(alvo: str, quadro: FrameType) -> None:
    onde = "/".join(Path(quadro.f_code.co_filename).parts[-2:]) + f":{quadro.f_lineno}"
    if onde not in _ESCRITAS_NO_FIO_DO_LACO:
        _ESCRITAS_NO_FIO_DO_LACO.add(onde)
        logger.warning("escrita_no_fio_do_laco", alvo=alvo, onde=onde)


FIO_DA_DURABILIDADE = "durabilidade-do-estado"


class _Durabilidade:
    TETO_DA_FILA = 64

    def __init__(self) -> None:
        self._trava = threading.Condition()
        self._fila: list[tuple[int, Path]] = []
        self._em_curso = 0
        self._fio: threading.Thread | None = None

    def pedir(self, fd: int, alvo: Path) -> bool:
        with self._trava:
            if len(self._fila) >= self.TETO_DA_FILA:
                os.fsync(fd)
                return False
            self._fila.append((fd, alvo))
            if self._fio is None or not self._fio.is_alive():
                self._fio = threading.Thread(
                    target=self._servir, name=FIO_DA_DURABILIDADE, daemon=True
                )
                self._fio.start()
        return True

    def _servir(self) -> None:
        while True:
            with self._trava:
                if not self._fila:
                    self._fio = None
                    self._trava.notify_all()
                    return
                fd, alvo = self._fila.pop(0)
                self._em_curso += 1
            try:
                os.fsync(fd)
            except OSError as exc:
                logger.warning("durabilidade_falhou", alvo=str(alvo), err=str(exc))
            finally:
                os.close(fd)
                with self._trava:
                    self._em_curso -= 1
                    self._trava.notify_all()

    def esperar(self, prazo_s: float) -> bool:
        fim = time.monotonic() + prazo_s
        with self._trava:
            while self._fila or self._em_curso:
                restante = fim - time.monotonic()
                if restante <= 0:
                    return False
                self._trava.wait(restante)
        return True


_DURABILIDADE = _Durabilidade()


def no_fio_do_laco() -> bool:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


def correr_fora_do_laco(trabalho: Callable[[], object]) -> bool:
    try:
        asyncio.get_running_loop().run_in_executor(None, trabalho)
    except RuntimeError:
        return False
    return True


ESPERA_DO_FIO_NO_LACO_S = 0.02


def juntar_sem_parar_o_laco(fio: threading.Thread | None, juntar: Callable[[], object]) -> bool:
    if fio is None or not no_fio_do_laco():
        return False
    fio.join(timeout=ESPERA_DO_FIO_NO_LACO_S)
    return fio.is_alive() and correr_fora_do_laco(juntar)


PRAZO_DA_PROMESSA_S = 1.0


@dataclass(eq=False)
class PedidoQueGrava:
    falhas: list[str] = field(default_factory=list)
    promessas: list[Future[None]] = field(default_factory=list)
    respondido: bool = False

    async def guardou(self) -> bool:
        if self.promessas:
            esperas = [asyncio.wrap_future(promessa) for promessa in self.promessas]
            for espera in esperas:
                espera.add_done_callback(_ouvir_o_desfecho)
            feitas, faltam = await asyncio.wait(esperas, timeout=PRAZO_DA_PROMESSA_S)
            if faltam:
                logger.warning(
                    "gravacao_sem_desfecho", faltam=len(faltam), prazo_s=PRAZO_DA_PROMESSA_S)
            if faltam or any(feita.exception() for feita in feitas):
                self.falhas.append("gravacao_sem_desfecho")
        return not self.falhas


def _ouvir_o_desfecho(espera: asyncio.Future[None]) -> None:
    if not espera.cancelled() and (erro := espera.exception()) is not None:
        logger.warning("gravacao_nao_cumprida", err=str(erro), err_type=type(erro).__name__)


_PEDIDO_QUE_GRAVA: ContextVar[PedidoQueGrava | None] = ContextVar("pedido_que_grava", default=None)


@contextlib.contextmanager
def contando_as_falhas_de_gravacao() -> Iterator[PedidoQueGrava]:
    pedido = PedidoQueGrava()
    marca = _PEDIDO_QUE_GRAVA.set(pedido)
    try:
        yield pedido
    finally:
        pedido.respondido = True
        _PEDIDO_QUE_GRAVA.reset(marca)


def quem_pede() -> tuple[PedidoQueGrava, ...]:
    pedido = _PEDIDO_QUE_GRAVA.get()
    return () if pedido is None or pedido.respondido else (pedido,)


def anotar_a_falha(evento: str, pedidos: Iterable[PedidoQueGrava]) -> None:
    for pedido in pedidos:
        pedido.falhas.append(evento)


@dataclass
class _Pedido:
    trabalho: Callable[[], None]
    futuros: list[Future[None]] = field(default_factory=list)


class _Gravador:
    def __init__(self) -> None:
        self._trava = threading.Condition()
        self._fila: dict[str, _Pedido] = {}
        self._em_curso: dict[str, _Pedido] = {}
        self._fio: threading.Thread | None = None

    def agendar(self, chave: str, trabalho: Callable[[], None]) -> Future[None]:
        futuro: Future[None] = Future()
        with self._trava:
            pedido = self._fila.get(chave)
            if pedido is None:
                pedido = self._fila[chave] = _Pedido(trabalho)
            else:
                pedido.trabalho = trabalho
            pedido.futuros.append(futuro)
            if self._fio is None or not self._fio.is_alive():
                self._fio = threading.Thread(
                    target=self._servir, name="gravador-do-estado", daemon=True
                )
                self._fio.start()
            self._trava.notify_all()
        return futuro

    def _servir(self) -> None:
        while True:
            with self._trava:
                if not self._fila:
                    self._fio = None
                    self._trava.notify_all()
                    return
                chave = next(iter(self._fila))
                pedido = self._fila.pop(chave)
                self._em_curso[chave] = pedido
            erro: BaseException | None = None
            try:
                pedido.trabalho()
            except BaseException as exc:
                erro = exc
            with self._trava:
                self._em_curso.pop(chave, None)
                self._trava.notify_all()
            for futuro in pedido.futuros:
                if erro is None:
                    futuro.set_result(None)
                else:
                    futuro.set_exception(erro)

    def esperar(self, prazo_s: float) -> bool:
        fim = time.monotonic() + prazo_s
        with self._trava:
            while self._fila or self._em_curso:
                restante = fim - time.monotonic()
                if restante <= 0:
                    return False
                self._trava.wait(restante)
        return True


_GRAVADOR = _Gravador()


def gravar_sem_parar_o_laco(
    chave: str, trabalho: Callable[[], None]
) -> Future[None] | None:
    if not no_fio_do_laco():
        trabalho()
        return None
    futuro = _GRAVADOR.agendar(chave, trabalho)
    for pedido in quem_pede():
        pedido.promessas.append(futuro)
    return futuro


def esperar_a_fila(prazo_s: float = 10.0) -> bool:
    fim = time.monotonic() + prazo_s
    gravou = _GRAVADOR.esperar(prazo_s)
    return _DURABILIDADE.esperar(max(0.0, fim - time.monotonic())) and gravou


atexit.register(esperar_a_fila)
