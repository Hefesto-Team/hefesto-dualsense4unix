from __future__ import annotations

import gettext
import json
import locale
import os
import threading
from collections.abc import Callable
from functools import cache
from itertools import pairwise
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

TEXTDOMAIN = "hefesto-dualsense4unix"
AUTOMATICO = "auto"
CHAVE_DA_ESCOLHA = "lingua"
SEM_LINGUA = frozenset({"", "c", "posix"})
DO_SISTEMA = ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG")
LISTA_COMPILADA = Path(__file__).resolve().parent.parent / "locale" / "linguas.json"

_trava = threading.RLock()
_em_uso: str | None = None
_tradutor: gettext.NullTranslations | None = None
_inscritos: list[Callable[[str], None]] = []


@cache
def lista() -> dict[str, Any]:
    lida: dict[str, Any] = json.loads(LISTA_COMPILADA.read_text(encoding="utf-8"))
    return lida


def _das_linguas() -> dict[str, dict[str, Any]]:
    return {lingua["sigla"]: lingua for lingua in lista()["linguas"]}


def linguas_a_mostrar() -> list[tuple[str, str]]:
    return [(lingua["sigla"], lingua["nome"]) for lingua in lista()["linguas"]]


def _candidate_locale_dirs() -> list[Path]:
    candidates: list[Path] = []

    xdg_data_home = os.environ.get("XDG_DATA_HOME")
    if xdg_data_home:
        candidates.append(Path(xdg_data_home) / "locale")

    candidates.append(Path.home() / ".local" / "share" / "locale")

    candidates.append(Path("/usr/share/locale"))

    candidates.append(Path("/app/share/hefesto-dualsense4unix/locale"))

    candidates.append(Path("/app/share/locale"))

    pkg_locale = Path(__file__).resolve().parent.parent / "locale"
    candidates.append(pkg_locale)

    return candidates


def _regra_do_plural(codigo: str) -> Callable[[int], int]:
    regra = _das_linguas()[codigo]["plural"]
    funcao: Callable[[int], int] = gettext.c2py(regra.split("plural=", 1)[1].rstrip("; "))
    return funcao


def tabela_do_plural(codigo: str, regra: Callable[[int], int] | None = None) -> list[int]:
    regra = regra or _regra_do_plural(codigo)
    return [int(regra(n)) for n in range(200)]


class _Partida(gettext.NullTranslations):
    def ngettext(self, msgid1: str, msgid2: str, n: int) -> str:
        return msgid2 if _regra_do_plural(lista()["partida"])(n) else msgid1


def _catalogo(codigo: str) -> gettext.GNUTranslations | None:
    for pasta in _candidate_locale_dirs():
        mo = pasta / codigo / "LC_MESSAGES" / f"{TEXTDOMAIN}.mo"
        if mo.is_file():
            try:
                with mo.open("rb") as aberto:
                    return gettext.GNUTranslations(aberto)
            except (OSError, ValueError) as erro:
                logger.debug("i18n_catalogo_ilegivel", arquivo=str(mo), err=str(erro))
    return None


def _montar(codigo: str) -> gettext.NullTranslations:
    conf = lista()
    cadeia: list[gettext.NullTranslations] = []
    if codigo != conf["partida"]:
        for degrau in dict.fromkeys([codigo, conf["sem_a_sua"]]):
            lido = _catalogo(degrau)
            if lido is not None:
                cadeia.append(lido)
    cadeia.append(_Partida())
    for de_cima, de_baixo in pairwise(cadeia):
        de_cima.add_fallback(de_baixo)
    return cadeia[0]


def resolver(do_sistema: str | None) -> str:
    conf = lista()
    nomeou = False
    for pedido in (do_sistema or "").split(":"):
        cru = pedido.split(".")[0].split("@")[0].strip()
        if cru.lower() in SEM_LINGUA:
            continue
        nomeou = True
        if cru in _das_linguas():
            return cru
        base = cru.replace("-", "_").split("_")[0].lower()
        for lingua in conf["linguas"]:
            if base in lingua["do_sistema"]:
                return str(lingua["sigla"])
    return str(conf["sem_a_sua"] if nomeou else conf["partida"])


def lingua_do_sistema() -> str:
    return next((os.environ[nome] for nome in DO_SISTEMA if os.environ.get(nome)), "")


def _escolha_gravada() -> str:
    try:
        from hefesto_dualsense4unix.app.gui_prefs import load_gui_prefs

        return str(load_gui_prefs().get(CHAVE_DA_ESCOLHA) or AUTOMATICO)
    except Exception as erro:
        logger.debug("i18n_escolha_ilegivel", err=str(erro))
        return AUTOMATICO


def _codigo_da_escolha(escolha: str | None) -> str:
    if escolha and escolha != AUTOMATICO and escolha in _das_linguas():
        return escolha
    return resolver(lingua_do_sistema())


def lingua_em_uso() -> str:
    return _em_uso or str(lista()["partida"])


def trocar_lingua(codigo: str | None) -> str:
    global _em_uso, _tradutor
    novo = _codigo_da_escolha(codigo)
    with _trava:
        mudou = novo != _em_uso
        _em_uso, _tradutor = novo, _montar(novo)
        inscritos = list(_inscritos)
    if mudou:
        for funcao in inscritos:
            try:
                funcao(novo)
            except Exception as erro:
                logger.warning("i18n_inscrito_falhou", err=str(erro))
    return novo


def ao_trocar(funcao: Callable[[str], None]) -> Callable[[str], None]:
    with _trava:
        if funcao not in _inscritos:
            _inscritos.append(funcao)
    return funcao


def init_locale() -> str | None:
    if _em_uso is not None:
        return _em_uso
    try:
        locale.setlocale(locale.LC_ALL, "")
    except locale.Error as exc:
        logger.debug("i18n_setlocale_falhou", err=str(exc))
    return trocar_lingua(_escolha_gravada())


def _preencher(molde: str, frase: str, campos: dict[str, Any]) -> str:
    if not campos:
        return molde
    try:
        return molde.format(**campos)
    except (KeyError, IndexError, ValueError):
        return frase.format(**campos)


def t(frase: str, **campos: Any) -> str:
    tradutor = _tradutor
    return _preencher(tradutor.gettext(frase) if tradutor else frase, frase, campos)


def tn(singular: str, plural: str, n: int, **campos: Any) -> str:
    tradutor = _tradutor or _Partida()
    fonte = _Partida().ngettext(singular, plural, n)
    return _preencher(tradutor.ngettext(singular, plural, n), fonte, {"n": n, **campos})


def _(message: str) -> str:
    return t(message)


def pacote_da_pagina(codigo: str | None = None) -> dict[str, Any]:
    codigo = codigo or lingua_em_uso()
    if codigo == lista()["partida"]:
        return {"codigo": codigo, "frases": None, "plural": None}
    cadeia: list[gettext.NullTranslations] = []
    em_uso = _tradutor if codigo == _em_uso else None
    degrau: gettext.NullTranslations | None = em_uso or _montar(codigo)
    while degrau is not None:
        cadeia.append(degrau)
        degrau = getattr(degrau, "_fallback", None)
    frases: dict[str, Any] = {}
    for lido in reversed(cadeia):
        formas: dict[str, dict[int, str]] = {}
        for nome, texto in getattr(lido, "_catalog", {}).items():
            if isinstance(nome, tuple):
                formas.setdefault(nome[0], {})[nome[1]] = texto
            elif nome:
                frases[nome] = texto
        for nome, por_indice in formas.items():
            frases[nome] = [por_indice[i] for i in sorted(por_indice)]
    plural = tabela_do_plural(lista()["partida"], getattr(cadeia[0], "plural", None))
    return {"codigo": codigo, "frases": frases, "plural": plural}


MARCA_DAS_LINGUAS = '"linguas-da-pagina": null'


def com_as_linguas(js: str) -> str:
    if js.count(MARCA_DAS_LINGUAS) != 1:
        raise SystemExit("ERRO: a base comum perdeu a marca das línguas")
    conf = lista()
    marca, _igual, valor = conf["marca_do_intacto"].partition("=")
    seco = {"atributos": conf["atributos"], "intacto": f'[{marca}="{valor}"]',
            "ficam": conf["nao_se_traduz"], "plural": tabela_do_plural(conf["partida"])}
    return js.replace(MARCA_DAS_LINGUAS, json.dumps(seco, ensure_ascii=False)[1:-1])


__all__ = [
    "AUTOMATICO", "TEXTDOMAIN", "_", "ao_trocar", "com_as_linguas", "init_locale", "lingua_em_uso",
    "linguas_a_mostrar",
    "pacote_da_pagina", "resolver", "t", "tabela_do_plural", "tn", "trocar_lingua",
]
