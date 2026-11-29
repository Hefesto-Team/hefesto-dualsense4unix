"""A linha do Hefesto no painel por cima do jogo: perfil, modo e bateria de cada controle.

O gerador é puro: recebe o que o `daemon.status` já diz e devolve uma linha de texto, com cada
controle nomeado pela cor do plástico. O escritor só grava quando a opção está ligada; desligada
(o padrão), não toca em arquivo nenhum, e a configuração do MangoHud fica como a pessoa a deixou.
O arquivo é o que o painel relê; apontar o MangoHud para ele fica fora deste módulo.
"""
from __future__ import annotations

import os
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

PAINEL_RELPATH = "hefesto-dualsense4unix/painel-do-jogo.txt"
SEPARADOR = " | "


@dataclass(frozen=True, slots=True)
class ControleNoPainel:
    """Um controle como o painel o mostra: o número, a cor do plástico e a bateria."""

    numero: int
    cor: str | None = None
    bateria: int | None = None


def _fala_do_controle(controle: ControleNoPainel) -> str:
    nome = f"Controle {controle.numero}"
    if controle.cor:
        nome += f" ({controle.cor})"
    if controle.bateria is None:
        return nome
    return f"{nome}: {max(0, min(100, int(controle.bateria)))}%"


def linha_do_painel(
    perfil: str | None, modo: str | None, controles: Iterable[ControleNoPainel]
) -> str:
    """A linha do painel: perfil, modo e cada controle, na ordem dos números."""
    partes = []
    if perfil:
        partes.append(f"Perfil {perfil}")
    if modo:
        partes.append(f"Modo {modo}")
    partes.extend(_fala_do_controle(c) for c in sorted(controles, key=lambda c: c.numero))
    return SEPARADOR.join(partes)


def painel_path(state_home: Path | None = None) -> Path:
    """O caminho do arquivo do painel (XDG), sem tocar no disco."""
    if state_home is not None:
        base = state_home
    else:
        env = os.environ.get("XDG_STATE_HOME")
        base = Path(env) if env else Path.home() / ".local" / "state"
    return base / PAINEL_RELPATH


def escrever_o_painel(
    ligado: bool, linha: str, state_home: Path | None = None
) -> Path | None:
    """Grava a linha no arquivo do painel e devolve o caminho; desligado, não faz nada."""
    if not ligado:
        return None
    destino = painel_path(state_home)
    destino.parent.mkdir(parents=True, exist_ok=True)
    provisorio = destino.with_name(destino.name + f".{os.getpid()}.tmp")
    provisorio.write_text(linha + "\n", encoding="utf-8")
    os.replace(provisorio, destino)
    return destino
