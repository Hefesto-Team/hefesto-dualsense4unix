from __future__ import annotations

from collections.abc import Callable

from hefesto_dualsense4unix.profiles.schema import Match, MatchAny, MatchCriteria
from hefesto_dualsense4unix.profiles.steam_app import (
    steam_appid_de_texto,
    steam_appid_from_wm_class,
)

MSG_JOGO_SEM_NOME = (
    "Diga o nome do programa do jogo (ex.: jogo) ou escolha outro "
    "contexto em \"Aplica a\"."
)
MSG_STEAM_SEM_APPID = (
    "Diga o número do jogo na Steam (ex.: 9900010). Com o jogo aberto, o "
    "campo é preenchido sozinho."
)
MSG_STEAM_APPID_INVALIDO = (
    "O número do jogo na Steam é só dígitos (ex.: 9900010). Cole o endereço "
    "da página do jogo na loja e o número sai dele sozinho."
)
MSG_JANELA_SEM_CLASSE = (
    "Diga a janela do jogo (ex.: GrimFandango) ou escolha outro contexto em "
    "\"Funciona em\". Com o jogo em foco, o botão Detectar preenche sozinho."
)


MENSAGENS_DE_GENTE: frozenset[str] = frozenset(
    {MSG_JOGO_SEM_NOME, MSG_STEAM_SEM_APPID, MSG_STEAM_APPID_INVALIDO,
     MSG_JANELA_SEM_CLASSE}
)


_NAVEGADORES = [
    "firefox",
    "Navigator",
    "librewolf",
    "waterfox",
    "zen",
    "zen-alpha",
    "chromium",
    "chromium-browser",
    "brave",
    "brave-browser",
    "google-chrome",
    "google-chrome-stable",
    "vivaldi",
    "vivaldi-stable",
    "microsoft-edge",
    "opera",
    "falkon",
    "org.gnome.Epiphany",
    "epiphany",
    "qutebrowser",
    "org.qutebrowser.qutebrowser",
]

_TERMINAIS = [
    "ptyxis",
    "org.gnome.Ptyxis",
    "gnome-terminal",
    "gnome-terminal-server",
    "org.gnome.Terminal",
    "alacritty",
    "org.alacritty.Alacritty",
    "kitty",
    "konsole",
    "org.kde.konsole",
    "foot",
    "footclient",
    "wezterm",
    "org.wezfurlong.wezterm",
    "xterm",
    "urxvt",
    "st",
    "terminator",
    "tilix",
    "xfce4-terminal",
    "io.elementary.terminal",
    "org.contourterminal.Contour",
]

_EDITORES = [
    "code",
    "code-oss",
    "vscodium",
    "cursor",
    "zed",
    "dev.zed.Zed",
    "neovide",
    "nvim",
    "vim",
    "gvim",
    "emacs",
    "gedit",
    "org.gnome.gedit",
    "org.gnome.TextEditor",
    "kate",
    "org.kde.kate",
    "kwrite",
    "sublime_text",
    "org.gnome.Builder",
    "jetbrains-idea",
    "jetbrains-idea-ce",
    "jetbrains-pycharm",
    "jetbrains-pycharm-ce",
    "jetbrains-clion",
    "jetbrains-rider",
    "jetbrains-webstorm",
]

SIMPLE_MATCH_PRESETS: dict[str, MatchCriteria | MatchAny] = {
    "any": MatchAny(),
    "steam": MatchCriteria(process_name=["steam"]),
    "browser": MatchCriteria(window_class=list(_NAVEGADORES)),
    "terminal": MatchCriteria(window_class=list(_TERMINAIS)),
    "editor": MatchCriteria(window_class=list(_EDITORES)),
}

_PRESETS_HISTORICOS: dict[str, tuple[list[str], ...]] = {
    "browser": (["firefox", "chromium", "brave", "google-chrome"],),
    "terminal": (["gnome-terminal", "alacritty", "kitty", "konsole"],),
    "editor": (["code", "zed", "neovide"],),
}


def normalize_appid(raw: str | None) -> str | None:
    appid = steam_appid_de_texto(raw)
    return None if appid is None else str(appid)


def from_simple_choice(
    choice: str,
    custom_name: str | None = None,
    regra_do_disco: Match | None = None,
) -> MatchCriteria | MatchAny:
    if choice == "steam_game":
        appid = normalize_appid(custom_name)
        if appid is None:
            if custom_name and custom_name.strip():
                raise ValueError(MSG_STEAM_APPID_INVALIDO)
            raise ValueError(MSG_STEAM_SEM_APPID)
        return MatchCriteria(
            window_class=[f"steam_app_{appid}"],
            process_name=_process_name_a_preservar(regra_do_disco, appid),
        )
    if choice == "game":
        if custom_name and custom_name.strip():
            return MatchCriteria(process_name=[custom_name.strip()])
        raise ValueError(MSG_JOGO_SEM_NOME)
    if choice == "janela":
        if custom_name and custom_name.strip():
            return MatchCriteria(window_class=[custom_name.strip()])
        raise ValueError(MSG_JANELA_SEM_CLASSE)
    return SIMPLE_MATCH_PRESETS.get(choice, MatchAny())


def detect_simple_preset(
    match: Match,
) -> str | None:
    if isinstance(match, MatchAny):
        return "any"
    if not isinstance(match, MatchCriteria):
        return None
    if _detect_steam_appid(match) is not None:
        return "steam_game"
    for key, preset in SIMPLE_MATCH_PRESETS.items():
        if key == "any":
            continue
        if isinstance(preset, MatchCriteria) and _criteria_equal(match, preset):
            return key
    historico = _preset_historico(match)
    if historico is not None:
        return historico
    if (
        isinstance(match, MatchCriteria)
        and len(match.process_name) == 1
        and not match.window_class
        and not match.window_title_regex
    ):
        return "game"
    if (
        isinstance(match, MatchCriteria)
        and len(match.window_class) == 1
        and not match.process_name
        and not match.window_title_regex
    ):
        return "janela"
    return None


def simple_extra(match: Match) -> str:
    appid = _detect_steam_appid(match)
    if appid is not None:
        return appid
    if (
        isinstance(match, MatchCriteria)
        and len(match.process_name) == 1
        and not match.window_class
        and not match.window_title_regex
    ):
        return match.process_name[0]
    if (
        isinstance(match, MatchCriteria)
        and len(match.window_class) == 1
        and not match.process_name
        and not match.window_title_regex
    ):
        return match.window_class[0]
    return ""


def jogo_do_perfil(match: Match | None, nome_do_jogo: str | None) -> str:
    dito = simple_extra(match) if match is not None else ""
    return dito or (nome_do_jogo or "").strip()


def _detect_steam_appid(match: Match) -> str | None:
    if not isinstance(match, MatchCriteria):
        return None
    if len(match.window_class) != 1 or match.window_title_regex:
        return None
    appid = steam_appid_from_wm_class(match.window_class[0])
    return None if appid is None else str(appid)


def _process_name_a_preservar(regra_do_disco: Match | None, appid: str) -> list[str]:
    if regra_do_disco is None:
        return []
    if _detect_steam_appid(regra_do_disco) != appid:
        return []
    return list(getattr(regra_do_disco, "process_name", None) or [])


def _criteria_equal(a: MatchCriteria, b: MatchCriteria) -> bool:
    return (
        sorted(a.window_class) == sorted(b.window_class)
        and a.window_title_regex == b.window_title_regex
        and sorted(a.process_name) == sorted(b.process_name)
    )


def _preset_historico(match: MatchCriteria) -> str | None:
    for key, listas in _PRESETS_HISTORICOS.items():
        for window_class in listas:
            if _criteria_equal(match, MatchCriteria(window_class=list(window_class))):
                return key
    return None


def exigencia_invisivel(match: Match) -> str:
    if not isinstance(match, MatchCriteria):
        return ""
    if _detect_steam_appid(match) is None:
        return ""
    partes: list[str] = []
    if match.process_name:
        nomes = ", ".join(f'"{n}"' for n in match.process_name)
        partes.append(f"nome do processo {nomes}")
    if match.window_title_regex:
        partes.append(f'título da janela "{match.window_title_regex}"')
    if not partes:
        return ""
    return (
        f"Este perfil também exige {' e '.join(partes)}, e só entra quando isso "
        "bater junto com o número do jogo."
    )


PROCEDENCIA_DA_NAVEGACAO = "Navegação"

PROCEDENCIA_DE_QUALQUER_JOGO = "Qualquer jogo"

ROTULO_SO_QUANDO_ESCOLHER = "Só quando eu escolher"

PROCEDENCIA_DA_STEAM = "Steam"

SEPARADOR_DA_PROCEDENCIA = " · "

_FORMA_FIXA: dict[str, str] = {
    PROCEDENCIA_DA_NAVEGACAO: "browser",
    PROCEDENCIA_DE_QUALQUER_JOGO: "any",
}

_FIXA_DO_PRESET: dict[str, str] = {v: k for k, v in _FORMA_FIXA.items()}


def procedencia_do_match(
    match: Match | None,
    lancador_da_chave: Callable[[str], str] | None = None,
) -> str | None:
    preset = detect_simple_preset(match) if match is not None else None
    if preset is None:
        return None
    fixa = _FIXA_DO_PRESET.get(preset)
    if fixa is not None:
        return fixa
    if preset in ("steam", "steam_game"):
        if preset == "steam_game" and lancador_da_chave is not None and (
                match is not None):
            numero = simple_extra(match)
            if numero:
                return lancador_da_chave(f"steam_app_{numero}") or (
                    PROCEDENCIA_DA_STEAM)
        return PROCEDENCIA_DA_STEAM
    if preset in ("game", "janela"):
        if lancador_da_chave is None or match is None:
            return None
        return lancador_da_chave(simple_extra(match)) or None
    return None

