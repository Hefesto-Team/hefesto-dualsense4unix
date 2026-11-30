"""O logger dos módulos que rodam como script no Python do sistema, só com a biblioteca padrão.

``get_logger(nome)`` tem a forma de chamada do dono do log (evento nomeado e campos) e escolhe pelo
**modo**, nunca pela presença da biblioteca: no produto entrega o logger de
``utils/logging_config``; no avulso, um adaptador do ``logging`` padrão, sem tentar o dono.
O modo é do processo, não da importação: o ponto de entrada (``__main__``) que é arquivo do pacote
rodado como script, ou código sem arquivo (``python3 -c``, ``python3 -``), é avulso, e os módulos
que ele carrega como pacote seguem avulsos; ``-m`` do pacote ou arquivo de fora dele é o produto.
"""

from __future__ import annotations

import logging
import os
import sys
from typing import Any

_NIVEIS = {
    "debug": logging.DEBUG,
    "info": logging.INFO,
    "warning": logging.WARNING,
    "error": logging.ERROR,
    "critical": logging.CRITICAL,
}


class LoggerDoAvulso:
    """Aceita ``logger.debug("evento", campo=valor)`` e entrega ao ``logging`` padrão."""

    __slots__ = ("_log",)

    def __init__(self, nome: str | None) -> None:
        self._log = logging.getLogger(nome)

    def _emitir(self, nivel: int, evento: str, campos: dict[str, Any]) -> None:
        if not self._log.isEnabledFor(nivel):
            return
        exc_info = campos.pop("exc_info", None)
        detalhe = " ".join(f"{chave}={valor!r}" for chave, valor in campos.items())
        self._log.log(nivel, f"{evento} {detalhe}" if detalhe else evento, exc_info=exc_info)

    def debug(self, evento: str, **campos: Any) -> None:
        self._emitir(_NIVEIS["debug"], evento, campos)

    def info(self, evento: str, **campos: Any) -> None:
        self._emitir(_NIVEIS["info"], evento, campos)

    def warning(self, evento: str, **campos: Any) -> None:
        self._emitir(_NIVEIS["warning"], evento, campos)

    def error(self, evento: str, **campos: Any) -> None:
        self._emitir(_NIVEIS["error"], evento, campos)

    def exception(self, evento: str, **campos: Any) -> None:
        campos.setdefault("exc_info", True)
        self._emitir(_NIVEIS["error"], evento, campos)

    def critical(self, evento: str, **campos: Any) -> None:
        self._emitir(_NIVEIS["critical"], evento, campos)


_PASTA_DO_PACOTE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_NOME_DO_PACOTE = os.path.basename(_PASTA_DO_PACOTE)


def o_processo_e_avulso() -> bool:
    """O ponto de entrada do processo é avulso: arquivo do pacote como script, ou sem arquivo."""
    principal = sys.modules.get("__main__")
    especificacao = getattr(principal, "__spec__", None)
    if especificacao is not None and especificacao.name.partition(".")[0] == _NOME_DO_PACOTE:
        return False
    arquivo = getattr(principal, "__file__", None)
    if not arquivo:
        return True
    caminho = os.path.abspath(arquivo)
    return os.path.commonpath([caminho, _PASTA_DO_PACOTE]) == _PASTA_DO_PACOTE


def get_logger(nome: str | None = None) -> Any:
    """No produto, o logger do dono do log; no processo avulso, o adaptador do ``logging``."""
    if not __package__ or o_processo_e_avulso():
        return LoggerDoAvulso(nome)
    from ..utils.logging_config import get_logger as do_dono

    return do_dono(nome)
