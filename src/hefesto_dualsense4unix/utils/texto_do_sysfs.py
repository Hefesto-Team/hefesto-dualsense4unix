"""O leitor único de texto do ``/sys``, e o guardado do que se lê dele fora do fio do laço."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Any

from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

VALIDADE_NO_LACO_S = 2.0


def ler_texto(caminho: str) -> str:
    """Lê um arquivo de ``/sys``; ``""`` em qualquer erro (o nó some entre o listdir e o open)."""
    try:
        with open(caminho, encoding="utf-8", errors="replace") as arquivo:
            return arquivo.read()
    except OSError:
        return ""


class LidoForaDoLaco:
    """O que se lê do kernel (o ``/sys``, o HCI), guardado com um selo.

    Fora do fio do laço a leitura é de agora e entra no guardado. No fio do laço sai o guardado,
    e o selo novo ou a validade vencida pedem a leitura nova num fio, uma por vez: o laço nunca
    abre o ``/sys`` nem o HCI. Sem guardado ainda, o laço recebe ``vazio``.
    """

    def __init__(
        self,
        ler: Callable[[], Any],
        vazio: Any,
        validade_s: float = VALIDADE_NO_LACO_S,
        *,
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ler = ler
        self._vazio = vazio
        self._validade_s = validade_s
        self._relogio = relogio
        self._trava = threading.Lock()
        self._guardado: tuple[Any, Any, float] | None = None
        self._lendo = False

    def valor(self, selo: Any = ()) -> Any:
        from hefesto_dualsense4unix.utils.escrita_inteira import no_fio_do_laco

        if not no_fio_do_laco():
            return self.ler_agora(selo)
        with self._trava:
            guardado = self._guardado
            vale = (
                guardado is not None
                and guardado[0] == selo
                and self._relogio() - guardado[2] < self._validade_s
            )
            pedir = not vale and not self._lendo
            if pedir:
                self._lendo = True
        if pedir:
            threading.Thread(
                target=self._ler_no_fio, args=(selo,), name="hefesto-lido-fora-do-laco",
                daemon=True,
            ).start()
        return guardado[1] if guardado is not None else self._vazio

    def ler_agora(self, selo: Any = ()) -> Any:
        lido = self._ler()
        with self._trava:
            self._guardado = (selo, lido, self._relogio())
        return lido

    def esquecer(self) -> None:
        with self._trava:
            self._guardado = None

    def _ler_no_fio(self, selo: Any) -> None:
        try:
            self.ler_agora(selo)
        except Exception:
            logger.warning("lido_fora_do_laco_falhou", exc_info=True)
        finally:
            with self._trava:
                self._lendo = False


__all__ = ["VALIDADE_NO_LACO_S", "LidoForaDoLaco", "ler_texto"]
