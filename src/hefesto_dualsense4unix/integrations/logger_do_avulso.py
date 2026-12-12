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


_PASTA_DO_PACOTE = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))

_NOME_DO_PACOTE = os.path.basename(_PASTA_DO_PACOTE)


def o_processo_e_avulso() -> bool:
    principal = sys.modules.get("__main__")
    especificacao = getattr(principal, "__spec__", None)
    if especificacao is not None and especificacao.name.partition(".")[0] == _NOME_DO_PACOTE:
        return False
    arquivo = getattr(principal, "__file__", None)
    if not arquivo:
        return True
    caminho = os.path.realpath(arquivo)
    return os.path.commonpath([caminho, _PASTA_DO_PACOTE]) == _PASTA_DO_PACOTE


def get_logger(nome: str | None = None) -> Any:
    if not __package__ or o_processo_e_avulso():
        return LoggerDoAvulso(nome)
    from ..utils.logging_config import get_logger as do_dono

    return do_dono(nome)
