"""O dono da escrita de estado: o arquivo novo inteiro no lugar, ou o de antes intacto."""
from __future__ import annotations

import asyncio
import atexit
import os
import tempfile
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path

from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

gesto_de_agora: ContextVar[str | None] = ContextVar("hefesto_gesto_de_agora", default=None)


def escrever_inteiro(
    alvo: Path | str, dados: bytes | str, *, no_disco_depois: bool | None = None
) -> None:
    """Grava ``dados`` em ``alvo`` por troca atômica (UTF-8): o velho ou o novo, nunca a metade.

    Temporário na mesma pasta, ``fsync`` e ``os.replace``; a falha levanta ``OSError`` com o
    ``alvo`` intacto e sem temporário. ``no_disco_depois`` (``None``: há :data:`gesto_de_agora`
    ou o fio é de um laço) troca na hora e entrega o ``fsync`` ao fio da durabilidade, na
    ordem, drenado por :func:`esperar_a_fila`: nem o gesto nem o laço esperam o disco girar.
    """
    if no_disco_depois is None:
        no_disco_depois = bool(gesto_de_agora.get()) or no_fio_do_laco()
    alvo = Path(alvo)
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


FIO_DA_DURABILIDADE = "durabilidade-do-estado"


class _Durabilidade:
    """O ``fsync`` que saiu do caminho da resposta: um fio só, na ordem das trocas."""

    TETO_DA_FILA = 64

    def __init__(self) -> None:
        self._trava = threading.Condition()
        self._fila: list[tuple[int, Path]] = []
        self._em_curso = 0
        self._fio: threading.Thread | None = None

    def pedir(self, fd: int, alvo: Path) -> bool:
        """Entrega ``fd``, que o fio fecha; ``False`` com a fila cheia: o ``fsync`` foi aqui."""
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
    """O fio de quem chama roda um laço do ``asyncio``? Quem espera o disco aqui para o laço."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


@dataclass
class _Pedido:
    trabalho: Callable[[], None]
    futuros: list[Future[None]] = field(default_factory=list)


class _Gravador:
    """A fila de gravações num fio só: na ordem de chegada, e a última da mesma chave vence."""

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
    """Roda ``trabalho`` (uma gravação) fora do fio do laço, ou aqui mesmo fora de um laço.

    No fio de um laço do ``asyncio`` o ``trabalho`` vai para o gravador e a chamada volta com o
    futuro dele: a falha chega por ele, nunca pelo laço. Duas gravações da mesma ``chave`` na
    fila viram a última. Fora de um laço o ``trabalho`` roda na hora, a falha levanta aqui e
    o retorno é ``None``.
    """
    if not no_fio_do_laco():
        trabalho()
        return None
    return _GRAVADOR.agendar(chave, trabalho)


def esperar_a_fila(prazo_s: float = 10.0) -> bool:
    """Espera o gravador e o fio da durabilidade esvaziarem (a parada do serviço).

    ``False`` se o prazo estourou.
    """
    fim = time.monotonic() + prazo_s
    gravou = _GRAVADOR.esperar(prazo_s)
    return _DURABILIDADE.esperar(max(0.0, fim - time.monotonic())) and gravou


atexit.register(esperar_a_fila)
