"""O tema e a barra da sessão, adotados pela janela da interface (`interface/janela.py`)."""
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
    """Esta sessão é COSMIC? Lê o ambiente a cada chamada, nunca na importação."""
    import os

    for chave in ("XDG_CURRENT_DESKTOP", "XDG_SESSION_DESKTOP", "DESKTOP_SESSION"):
        if "cosmic" in (os.environ.get(chave) or "").lower():
            return True
    return False


def lado_dos_botoes_na_sessao() -> str:
    """O que o ``button-layout`` do dconf responde, ou ``""`` se não der para saber."""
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
    """De que lado o sistema põe os botões das janelas: ``esquerda`` ou ``direita``.

    No COSMIC é a direita, e a sessão não é consultada (o ``button-layout`` da sessão mente, como o
    teste de 21/10 mede). Fora dele vale o que o ``button-layout`` diz antes dos dois pontos; sem
    resposta legível, ou sem os dois pontos, a direita.
    """
    if sessao_e_cosmic():
        return DIREITA
    layout = lado_dos_botoes_na_sessao()
    if ":" not in layout:
        return DIREITA
    antes = layout.split(":", 1)[0]
    return ESQUERDA if "close" in [p.strip() for p in antes.split(",")] else DIREITA


def barra_que_o_sistema_usa() -> str:
    """De que lado ESTA sessão põe fechar/maximizar/minimizar. ``""`` = não mexer."""
    if not sessao_e_cosmic():
        return ""
    return LADO_DO_COSMIC


def adotar_a_barra_da_sessao() -> str:
    """Põe os botões da janela do lado do sistema. Devolve o layout adotado, ou ``""``."""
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
    """O nome do tema GTK que a sessão escolheu, ou ``""`` se não der para saber."""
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
    """Faz o processo usar o tema que O usuário escolheu. Devolve o nome adotado, ou ``""``."""
    escolhido = tema_escolhido_na_sessao()
    if not escolhido:
        return ""
    settings = Gtk.Settings.get_default()
    if settings is None:
        return ""
    try:
        if (settings.get_property("gtk-theme-name") or "") == escolhido:
            return ""
        settings.set_property("gtk-theme-name", escolhido)
    except (TypeError, ValueError) as exc:
        logger.warning("tema_da_sessao_nao_aplicavel", tema=escolhido, erro=str(exc))
        return ""
    logger.info("tema_da_sessao_adotado", tema=escolhido)
    return escolhido


TEMAS_DE_DENTRO_DO_GTK = frozenset({"Adwaita", "HighContrast", "HighContrastInverse"})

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


def tema_que_pinta_escuro(nome: str) -> str:
    if nome in TEMAS_DE_DENTRO_DO_GTK:
        return nome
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
    """Pede ao GTK a variante ESCURA do tema do sistema. Devolve se conseguiu.

    Em COSMIC a sessão não aplica a variante escura sozinha, e o popup de um ``<select>`` do
    WebKit, desenhado fora da página, nasce branco no meio da interface escura. O porquê, com a
    medida de 04/09/2026, está em ``docs/research/o-porque-dos-modulos.md``.
    """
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


