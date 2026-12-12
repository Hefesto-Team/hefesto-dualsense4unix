from __future__ import annotations

import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from hefesto_dualsense4unix.utils.logging_config import get_logger

if TYPE_CHECKING:  # pragma: no cover
    from hefesto_dualsense4unix.daemon.protocols import DaemonProtocol

logger = get_logger(__name__)

ATRIBUTO = "_recados_do_microfone"

TETO: int = 8

GESTOS = ("eleger", "devolver", "recusa")

VALIDADE_DO_RECADO_S: float = 30.0


@dataclass(frozen=True)
class RecadoDoMicrofone:
    uniq: str
    gesto: str
    ok: bool
    motivo: str
    ativo: str | None
    eleito: str | None
    quando_s: float

    def expirou(self, agora_s: float) -> bool:
        return (agora_s - self.quando_s) >= VALIDADE_DO_RECADO_S

    def em_dicionario(self, agora_s: float, *, dono_agora: str | None) -> dict[str, Any]:
        return {
            "uniq": self.uniq,
            "gesto": self.gesto,
            "ok": self.ok,
            "motivo": self.motivo,
            "ativo": self.ativo,
            "eleito": self.eleito,
            "idade_s": round(max(0.0, agora_s - self.quando_s), 3),
            "vale_agora": self.eleito == dono_agora,
        }


def mesa_de_agora(daemon: Any) -> list[str] | None:
    controlador = getattr(daemon, "controller", None)
    descrever = getattr(controlador, "describe_controllers", None)
    if not callable(descrever):
        return None
    try:
        itens = descrever()
    except Exception:  # pragma: no cover
        return None
    if not isinstance(itens, list):
        return None
    return [
        item["uniq"]
        for item in itens
        if isinstance(item, dict)
        and isinstance(item.get("uniq"), str)
        and item.get("uniq")
        and item.get("connected")
    ]


def _deposito(daemon: Any) -> dict[str, RecadoDoMicrofone]:
    atual = getattr(daemon, ATRIBUTO, None)
    if not isinstance(atual, dict):
        atual = {}
        setattr(daemon, ATRIBUTO, atual)
    return atual


def anotar(
    daemon: DaemonProtocol,
    uniq: str,
    *,
    gesto: str,
    ok: bool,
    motivo: str = "",
    ativo: str | None = None,
    eleito: str | None = None,
    agora_s: float | None = None,
) -> RecadoDoMicrofone:
    if gesto not in GESTOS:
        raise ValueError(f"gesto de microfone desconhecido: {gesto!r}")
    recado = RecadoDoMicrofone(
        uniq=uniq,
        gesto=gesto,
        ok=bool(ok),
        motivo=str(motivo or ""),
        ativo=ativo,
        eleito=eleito,
        quando_s=time.monotonic() if agora_s is None else agora_s,
    )
    deposito = _deposito(daemon)
    deposito[uniq] = recado
    while len(deposito) > TETO:
        mais_velho = min(deposito, key=lambda k: deposito[k].quando_s)
        deposito.pop(mais_velho, None)
    logger.info(
        "mic_da_mesa_recado",
        uniq=uniq,
        gesto=gesto,
        ok=recado.ok,
        motivo=recado.motivo,
        eleito=eleito,
    )
    return recado


def publicar(daemon: Any, agora_s: float | None = None) -> dict[str, Any]:
    agora = time.monotonic() if agora_s is None else agora_s
    eleitor = getattr(daemon, "_eleitor_de_microfone", None)
    cru = getattr(eleitor, "eleito", None) if eleitor is not None else None
    eleito = cru if isinstance(cru, str) else None

    mesa = mesa_de_agora(daemon)
    eleito_na_mesa = None if (eleito is None or mesa is None) else eleito in mesa
    dono_agora = None if eleito_na_mesa is False else eleito

    deposito = getattr(daemon, ATRIBUTO, None)
    recados: dict[str, Any] = {}
    if isinstance(deposito, dict):
        for uniq, recado in deposito.items():
            if isinstance(recado, RecadoDoMicrofone) and not recado.expirou(agora):
                recados[str(uniq)] = recado.em_dicionario(agora, dono_agora=dono_agora)
    return {
        "eleito": eleito,
        "eleito_na_mesa": eleito_na_mesa,
        "recados": recados,
    }


__all__ = [
    "ATRIBUTO",
    "GESTOS",
    "TETO",
    "VALIDADE_DO_RECADO_S",
    "RecadoDoMicrofone",
    "anotar",
    "mesa_de_agora",
    "publicar",
]
