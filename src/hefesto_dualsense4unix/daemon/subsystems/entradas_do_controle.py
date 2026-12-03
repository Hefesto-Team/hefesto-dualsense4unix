"""O que cada controle da mesa está fazendo agora: botões, analógicos e gatilhos.

O primário vem do último estado lido; quem está no coop, do leitor do jogador; os demais da mesa
conectada, do leitor passivo (`poll.entradas_de_cada_controle`). Quem consome é a fonte do som do
tato vivo, que só olha se a mão mexeu.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from hefesto_dualsense4unix.daemon.subsystems.poll import _na_mesa, entradas_de_cada_controle
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class Entrada:
    """O que o controle de um jogador está fazendo agora: botões, analógicos e gatilhos."""

    uniq: str
    botoes: frozenset[str] = frozenset()
    lx: int = 128
    ly: int = 128
    rx: int = 128
    ry: int = 128
    l2: int = 0
    r2: int = 0


def _byte(valor: Any) -> int:
    try:
        return max(0, min(255, int(valor)))
    except (TypeError, ValueError):
        return 0


def entradas_do_daemon(daemon: Any) -> list[Entrada]:
    """O que cada controle da mesa conectada faz: o primário pelo último estado, quem está no
    coop pelo leitor do jogador e os demais pelo leitor passivo."""
    entradas: dict[str, Entrada] = {}
    controller = getattr(daemon, "controller", None)
    primario = getattr(controller, "primary_uniq", None)
    estado = getattr(daemon, "_last_state", None)
    if isinstance(primario, str) and primario and estado is not None:
        entradas[primario] = Entrada(
            primario,
            frozenset(getattr(estado, "buttons_pressed", ()) or ()),
            _byte(getattr(estado, "raw_lx", 128)), _byte(getattr(estado, "raw_ly", 128)),
            _byte(getattr(estado, "raw_rx", 128)), _byte(getattr(estado, "raw_ry", 128)),
            _byte(getattr(estado, "l2_raw", 0)), _byte(getattr(estado, "r2_raw", 0)),
        )
    jogadores = getattr(getattr(daemon, "_coop_manager", None), "_players", None)
    if isinstance(jogadores, dict):
        for mac, jogador in list(jogadores.items()):
            if not isinstance(mac, str) or mac in entradas:
                continue
            try:
                foto = jogador.reader.snapshot()
            except Exception:
                logger.debug("entradas_sem_a_foto_do_jogador", exc_info=True)
                continue
            entradas[mac] = Entrada(
                mac, frozenset(getattr(foto, "buttons_pressed", ()) or ()),
                _byte(getattr(foto, "lx", 128)), _byte(getattr(foto, "ly", 128)),
                _byte(getattr(foto, "rx", 128)), _byte(getattr(foto, "ry", 128)),
                _byte(getattr(foto, "l2_raw", 0)), _byte(getattr(foto, "r2_raw", 0)),
            )
    sem_leitor = [u for u in _na_mesa(controller) if u not in entradas and u != primario]
    if sem_leitor:
        maos = entradas_de_cada_controle(daemon)
        entradas.update(
            (uniq, Entrada(uniq, *maos[uniq])) for uniq in sem_leitor if uniq in maos)
    return list(entradas.values())


__all__ = ["Entrada", "entradas_do_daemon"]
