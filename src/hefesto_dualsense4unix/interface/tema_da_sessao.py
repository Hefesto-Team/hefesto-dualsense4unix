# ruff: noqa: E402
from __future__ import annotations

import pathlib

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)


_CHAVE_DO_TEMA = ("org.gnome.desktop.interface", "gtk-theme")

_CHAVE_DOS_BOTOES = ("org.gnome.desktop.wm.preferences", "button-layout")

LADO_DO_COSMIC = ":minimize,maximize,close"

ESQUERDA = "esquerda"
DIREITA = "direita"


def sessao_e_cosmic() -> bool:
    import os

    for chave in ("XDG_CURRENT_DESKTOP", "XDG_SESSION_DESKTOP", "DESKTOP_SESSION"):
        if "cosmic" in (os.environ.get(chave) or "").lower():
            return True
    return False


def lado_dos_botoes_na_sessao() -> str:
    try:
        from gi.repository import Gio
    except ImportError:  # pragma: no cover
        return ""
    esquema, chave = _CHAVE_DOS_BOTOES
    try:
        fonte = Gio.SettingsSchemaSource.get_default()
        if fonte is None or fonte.lookup(esquema, True) is None:
            return ""
        return str(Gio.Settings.new(esquema).get_string(chave) or "")
    except Exception as exc:
        logger.warning("botoes_da_sessao_indisponiveis", erro=str(exc))
        return ""


def lado_do_sistema() -> str:
    if sessao_e_cosmic():
        return DIREITA
    layout = lado_dos_botoes_na_sessao()
    if ":" not in layout:
        return DIREITA
    antes = layout.split(":", 1)[0]
    return ESQUERDA if "close" in [p.strip() for p in antes.split(",")] else DIREITA


def barra_que_o_sistema_usa() -> str:
    if not sessao_e_cosmic():
        return ""
    return LADO_DO_COSMIC


def adotar_a_barra_da_sessao() -> str:
    layout = barra_que_o_sistema_usa()
    if not layout:
        return ""
    settings = Gtk.Settings.get_default()
    if settings is None:
        return ""
    try:
        if (settings.get_property("gtk-decoration-layout") or "") == layout:
            return ""
        settings.set_property("gtk-decoration-layout", layout)
    except (TypeError, ValueError) as exc:
        logger.warning("barra_da_sessao_nao_aplicavel", layout=layout, erro=str(exc))
        return ""
    logger.info("barra_da_sessao_adotada", layout=layout,
                sessao_dizia=lado_dos_botoes_na_sessao())
    return layout


def tema_escolhido_na_sessao() -> str:
    try:
        from gi.repository import Gio
    except ImportError:  # pragma: no cover
        return ""
    esquema, chave = _CHAVE_DO_TEMA
    try:
        fonte = Gio.SettingsSchemaSource.get_default()
        if fonte is None or fonte.lookup(esquema, True) is None:
            return ""
        return str(Gio.Settings.new(esquema).get_string(chave) or "")
    except Exception as exc:
        logger.warning("tema_da_sessao_indisponivel", erro=str(exc))
        return ""


def adotar_o_tema_da_sessao() -> str:
    escolhido = tema_escolhido_na_sessao()
    if not escolhido:
        return ""
    settings = Gtk.Settings.get_default()
    if settings is None:
        return ""
    try:
        aberto = str(settings.get_property("gtk-theme-name") or "")
        if aberto == escolhido:
            return ""
        if aberto != settings.find_property("gtk-theme-name").default_value and _tema_existe(aberto):
            logger.info("tema_da_sessao_mantido", tema=aberto, gsettings=escolhido)
            return ""
        settings.set_property("gtk-theme-name", escolhido)
    except (TypeError, ValueError) as exc:
        logger.warning("tema_da_sessao_nao_aplicavel", tema=escolhido, erro=str(exc))
        return ""
    logger.info("tema_da_sessao_adotado", tema=escolhido)
    return escolhido


ESCURO_DOS_TEMAS_DE_DENTRO = {"HighContrast": "HighContrastInverse",
                              "HighContrastInverse": "HighContrastInverse"}

TEMA_QUE_OBEDECE_A_VARIANTE = "Adwaita"

_O_TEMA_TROCADO_PELO_ESCURO: list[tuple[str, str]] = []


def _folhas_do_tema(nome: str) -> set[str]:
    if not nome:
        return set()
    from gi.repository import GLib

    raizes = [pathlib.Path(GLib.get_user_data_dir()) / "themes", pathlib.Path.home() / ".themes",
              *(pathlib.Path(d) / "themes" for d in GLib.get_system_data_dirs())]
    return {css for r in raizes for pasta in (r / nome).glob("gtk-3.*")
            for css in ("gtk.css", "gtk-dark.css") if (pasta / css).is_file()}


def _folhas_de_dentro(nome: str) -> set[str]:
    if not nome:
        return set()
    from gi.repository import Gio, GLib

    try:
        return set(Gio.resources_enumerate_children(f"/org/gtk/libgtk/theme/{nome}/", 0))
    except GLib.Error:
        return set()


def _tema_existe(nome: str) -> bool:
    return bool(_folhas_de_dentro(nome) or _folhas_do_tema(nome))


def tema_que_pinta_escuro(nome: str) -> str:
    de_dentro = _folhas_de_dentro(nome)
    if de_dentro:
        return nome if "gtk-dark.css" in de_dentro else ESCURO_DOS_TEMAS_DE_DENTRO.get(
            nome, TEMA_QUE_OBEDECE_A_VARIANTE)
    folhas = _folhas_do_tema(nome)
    if "gtk-dark.css" in folhas or (folhas and "-dark" in nome.lower()):
        return nome
    return TEMA_QUE_OBEDECE_A_VARIANTE


def devolver_o_tema_trocado_pelo_escuro() -> str:
    if not _O_TEMA_TROCADO_PELO_ESCURO:
        return ""
    antes, trocado = _O_TEMA_TROCADO_PELO_ESCURO.pop()
    settings = Gtk.Settings.get_default()
    if settings is None or settings.get_property("gtk-theme-name") != trocado:
        return ""
    settings.set_property("gtk-theme-name", antes)
    return antes


def pedir_a_variante_escura() -> bool:
    settings = Gtk.Settings.get_default()
    if settings is None:
        return False
    try:
        settings.set_property("gtk-application-prefer-dark-theme", True)
    except (TypeError, ValueError) as exc:
        logger.warning("theme_prefer_dark_indisponivel", erro=str(exc))
        return False
    try:
        atual = str(settings.get_property("gtk-theme-name") or "")
        escuro = tema_que_pinta_escuro(atual)
        if escuro != atual:
            settings.set_property("gtk-theme-name", escuro)
            if atual:
                _O_TEMA_TROCADO_PELO_ESCURO[:] = [(atual, escuro)]
            logger.info("tema_da_sessao_sem_a_variante_escura", tema=atual, usado=escuro)
    except (TypeError, ValueError) as exc:
        logger.warning("tema_que_obedece_indisponivel", erro=str(exc))
    return True


