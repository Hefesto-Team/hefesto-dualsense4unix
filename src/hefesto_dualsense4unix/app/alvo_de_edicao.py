from __future__ import annotations

import contextlib
from dataclasses import dataclass
from enum import Enum
from typing import Any

ATRIBUTO_CANONICO = "_alvo_de_edicao"
ATRIBUTO_LEGADO_UNIQ = "_edit_target_uniq"
ATRIBUTO_LEGADO_LABEL = "_edit_target_label"

MOTIVO_SEM_ESTADO = "a janela ainda não leu o estado do Hefesto"


class EstadoDoAlvo(Enum):
    DESCONHECIDO = "desconhecido"
    TODOS = "todos"
    CONTROLE = "controle"


@dataclass(frozen=True)
class AlvoDeEdicao:
    estado: EstadoDoAlvo
    uniq: str | None = None
    label: str | None = None
    motivo: str | None = None

    @property
    def desconhecido(self) -> bool:
        return self.estado is EstadoDoAlvo.DESCONHECIDO

    @property
    def global_(self) -> bool:
        return self.estado is EstadoDoAlvo.TODOS

    @property
    def por_controle(self) -> bool:
        return self.estado is EstadoDoAlvo.CONTROLE


    def recusa(self) -> str | None:
        if not self.desconhecido:
            return None
        return (
            "Não dá para saber em qual controle isto entraria — "
            f"{self.motivo or MOTIVO_SEM_ESTADO}. Nada foi alterado."
        )


ALVO_DESCONHECIDO = AlvoDeEdicao(EstadoDoAlvo.DESCONHECIDO, motivo=MOTIVO_SEM_ESTADO)


def alvo_de_edicao(host: Any) -> AlvoDeEdicao:
    atual = getattr(host, ATRIBUTO_CANONICO, None)
    if isinstance(atual, AlvoDeEdicao):
        return atual
    if not hasattr(host, ATRIBUTO_LEGADO_UNIQ):
        return ALVO_DESCONHECIDO
    uniq = getattr(host, ATRIBUTO_LEGADO_UNIQ, None)
    label = getattr(host, ATRIBUTO_LEGADO_LABEL, None)
    if isinstance(uniq, str) and uniq:
        return AlvoDeEdicao(EstadoDoAlvo.CONTROLE, uniq=uniq, label=label)
    return AlvoDeEdicao(EstadoDoAlvo.TODOS, uniq=None, label=label)


def definir_alvo(host: Any, uniq: str | None, label: str | None) -> AlvoDeEdicao:
    if isinstance(uniq, str) and uniq:
        alvo = AlvoDeEdicao(EstadoDoAlvo.CONTROLE, uniq=uniq, label=label)
    else:
        alvo = AlvoDeEdicao(EstadoDoAlvo.TODOS, uniq=None, label=label)
    _gravar(host, alvo)
    return alvo


def _gravar(host: Any, alvo: AlvoDeEdicao) -> None:
    setattr(host, ATRIBUTO_CANONICO, alvo)
    if alvo.desconhecido:
        for nome in (ATRIBUTO_LEGADO_UNIQ, ATRIBUTO_LEGADO_LABEL):
            with contextlib.suppress(AttributeError):
                delattr(host, nome)
        return
    setattr(host, ATRIBUTO_LEGADO_UNIQ, alvo.uniq)
    setattr(host, ATRIBUTO_LEGADO_LABEL, alvo.label)
