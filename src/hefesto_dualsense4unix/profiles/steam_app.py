from __future__ import annotations

import re

_STEAM_APP_WC_RE = re.compile(r"^steam_app_(\d+)$", re.IGNORECASE)


_WC_CLIENTE_STEAM = frozenset({"steam", "steamwebhelper"})

JANELAS_DAS_EXTENSOES_SEM_O_CAMPO = frozenset(
    {
        "lutris", "net.lutris.lutris",
        "bottles", "com.usebottles.bottles",
        "itch", "io.itch.itch", "minigalaxy", "rare",
    }
)


def e_janela_de_lancador(wm_class: str | None) -> bool:
    if not isinstance(wm_class, str):
        return False
    from hefesto_dualsense4unix.integrations.censo_dos_lancadores import (
        o_que_se_declarou,
    )

    alvo = wm_class.strip().casefold()
    return (alvo in JANELAS_DAS_EXTENSOES_SEM_O_CAMPO
            or alvo in o_que_se_declarou().janelas_do_programa)


def e_janela_do_cliente_steam(wm_class: str | None) -> bool:
    if not isinstance(wm_class, str):
        return False
    return wm_class.strip().lower() in _WC_CLIENTE_STEAM


def steam_appid_from_wm_class(wm_class: str | None) -> int | None:
    if not isinstance(wm_class, str):
        return None
    m = _STEAM_APP_WC_RE.match(wm_class.strip())
    return int(m.group(1)) if m is not None else None


_LOJA_STEAM_RE = re.compile(
    r"^(?:https?://)?(?:[\w-]+\.)*store\.steampowered\.com(?::\d+)?"
    r"/(?:[^/?#]+/)*app/(\d+)(?:[/?#].*)?$",
    re.IGNORECASE,
)

_RUNGAMEID_RE = re.compile(
    r"^steam://rungameid/(\d+)(?:[/?#].*)?$",
    re.IGNORECASE,
)

_APPID_CRU_RE = re.compile(r"^(?:steam_app_)?(\d+)$", re.IGNORECASE)


def steam_appid_de_texto(texto: str | None) -> int | None:
    if not isinstance(texto, str):
        return None
    limpo = texto.strip()
    if not limpo:
        return None
    for regex in (_APPID_CRU_RE, _RUNGAMEID_RE, _LOJA_STEAM_RE):
        achado = regex.match(limpo)
        if achado is not None:
            return int(achado.group(1))
    return None


def parece_endereco(texto: str | None) -> bool:
    if not isinstance(texto, str):
        return False
    return "/" in texto.strip()


__all__ = [
    "JANELAS_DAS_EXTENSOES_SEM_O_CAMPO",
    "e_janela_de_lancador",
    "parece_endereco",
    "steam_appid_de_texto",
    "steam_appid_from_wm_class",
]
