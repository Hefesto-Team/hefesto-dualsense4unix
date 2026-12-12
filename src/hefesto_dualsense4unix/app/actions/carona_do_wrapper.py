from __future__ import annotations

import os
from dataclasses import dataclass

from hefesto_dualsense4unix.app.actions.base import WidgetAccessMixin
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

CARONA_ENV = "HEFESTO_CARONA_WRAPPER"

VALORES_DESLIGADOS = frozenset(
    {"0", "off", "false", "no", "não", "nao"}
)


ADIADO_SEM_OLHAR = "adiado_sem_olhar"


@dataclass(frozen=True)
class ResultadoDaCarona:
    status: str
    frase: str
    faltantes: frozenset[str]
    adiado: bool
    frase_curta: str = ""


def ligada() -> bool:
    bruto = os.environ.get(CARONA_ENV, "").strip().lower()
    return bruto not in VALORES_DESLIGADOS


def passada(*, completa: bool = True) -> ResultadoDaCarona:
    from hefesto_dualsense4unix.integrations import (
        sentinela_do_wrapper as sw,
    )
    from hefesto_dualsense4unix.integrations import (
        steam_launch_options as slo,
    )

    if not completa and (slo.steam_game_running() or slo.steam_running()):
        return ResultadoDaCarona(ADIADO_SEM_OLHAR, "", frozenset(), True)

    status, censo, resultado = sw.reparar_ou_adiar()
    faltantes = frozenset(jogo.appid for jogo in censo.reparaveis)

    if status == sw.REPARO_FEITO:
        appids = [item["appid"] for item in (resultado or {}).get("applied", [])]
        if not appids:
            return ResultadoDaCarona(status, "", frozenset(), False)
        plural = "jogos" if len(appids) > 1 else "jogo"
        curta = (
            f"Reposta a Opção de Inicialização do Hefesto em {len(appids)} "
            f"{plural} da Steam: {slo.lista_de_jogos(appids)}."
        )
        frase = (
            f"{curta} Sem a opção, no "
            "Bluetooth o jogo tende a não enxergar controle nenhum. As opções "
            "que você já tinha na linha foram preservadas."
        )
        return ResultadoDaCarona(status, frase, frozenset(), False, curta)

    if status in (sw.REPARO_ADIADO_JOGO, sw.REPARO_ADIADO_STEAM):
        return ResultadoDaCarona(status, sw.frase_do_aviso(censo), faltantes,
                                 True, sw.frase_do_aviso_curta(censo))

    if status == sw.REPARO_ERRO:
        motivos = ", ".join(
            sorted({item.get("reason", "") for item in (resultado or {}).get("errors", [])})
        )
        frase = (
            "Não consegui repor as Opções de Inicialização do Hefesto na "
            "Steam" + (f" ({motivos})" if motivos else "") + ". Nada foi "
            "perdido — há backup ao lado de cada arquivo tocado."
        )
        return ResultadoDaCarona(status, frase, faltantes, True)

    return ResultadoDaCarona(sw.REPARO_NADA, "", frozenset(), False)


class CaronaDoWrapperMixin(WidgetAccessMixin):
    _carona_em_curso: bool = False
    _carona_vigia_id: int | None = None
    _carona_ja_avisado: frozenset[str] = frozenset()


__all__ = [
    "ADIADO_SEM_OLHAR",
    "CARONA_ENV",
    "VALORES_DESLIGADOS",
    "CaronaDoWrapperMixin",
    "ResultadoDaCarona",
    "ligada",
    "passada",
]
