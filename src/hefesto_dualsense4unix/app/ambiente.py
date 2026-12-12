from __future__ import annotations

import os
from collections.abc import Mapping

from hefesto_dualsense4unix.app.gui_prefs import load_gui_prefs
from hefesto_dualsense4unix.utils.i18n import _

CHAVE_AMBIENTE = "ambiente_corrigido"

AMBIENTES: tuple[tuple[str, str], ...] = (
    ("cosmic", "COSMIC"),
    ("gnome", "GNOME"),
    ("outro", "Outro"),
)

NOMES_DE_TELA: dict[str, str] = dict(AMBIENTES)

_VARIAVEIS_DA_SESSAO = ("XDG_CURRENT_DESKTOP", "XDG_SESSION_DESKTOP")


def ambiente_lido(*, variaveis: Mapping[str, str] | None = None) -> str:
    fonte = os.environ if variaveis is None else variaveis
    partes = [fonte.get(nome, "") for nome in _VARIAVEIS_DA_SESSAO]
    return ":".join(parte for parte in partes if parte)


def ambiente_normalizado(bruto: str | None) -> str:
    texto = (bruto or "").lower()
    if "cosmic" in texto:
        return "cosmic"
    if "gnome" in texto:
        return "gnome"
    return "outro"


def ambiente_efetivo(*, variaveis: Mapping[str, str] | None = None) -> str:
    escolha = load_gui_prefs().get(CHAVE_AMBIENTE)
    if isinstance(escolha, str) and escolha in NOMES_DE_TELA:
        return escolha
    return ambiente_normalizado(ambiente_lido(variaveis=variaveis))


def aviso_da_bandeja_ausente(ambiente: str | None = None) -> str:
    qual = ambiente or ambiente_efetivo()
    if qual == "cosmic":
        return _(
            "O ícone da bandeja não tem onde aparecer: ligue o applet «Área de status» "
            "em Configurações > Painel, ou use a janela principal."
        )
    if qual == "gnome":
        return _(
            "O ícone da bandeja não tem onde aparecer: ative a extensão AppIndicator do "
            "GNOME, ou use a janela principal."
        )
    return _(
        "O ícone da bandeja não tem onde aparecer: ative a bandeja do painel (área de "
        "notificação), ou use a janela principal."
    )


__all__ = [
    "AMBIENTES",
    "CHAVE_AMBIENTE",
    "NOMES_DE_TELA",
    "ambiente_efetivo",
    "ambiente_lido",
    "ambiente_normalizado",
    "aviso_da_bandeja_ausente",
]
