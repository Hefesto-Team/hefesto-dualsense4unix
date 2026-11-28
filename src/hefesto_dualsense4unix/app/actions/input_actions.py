"""Ações puras do teclado e do teclado na tela, sem tela própria.

Os rótulos, na língua de quem usa, dos botões do controle e das teclas (`humanize_button`,
`humanize_binding`) e a frase de quando a máquina não tem o teclado na tela
(`frase_do_teclado_na_tela`). A aba Navegação os lê; nada aqui abre janela nem carrega o GTK.
"""
from __future__ import annotations

_BUTTON_LABELS: dict[str, str] = {
    "cross": "X (Cruz)",
    "circle": "Círculo",
    "triangle": "Triângulo",
    "square": "Quadrado",
    "dpad_up": "Direcional ↑",
    "dpad_down": "Direcional ↓",
    "dpad_left": "Direcional ←",
    "dpad_right": "Direcional →",
    "l1": "L1",
    "r1": "R1",
    "l2": "L2 (gatilho esquerdo)",
    "r2": "R2 (gatilho direito)",
    "l3": "L3 (clicar analógico esquerdo)",
    "r3": "R3 (clicar analógico direito)",
    "options": "Options",
    "create": "Share / Create",
    "ps": "Botão PS",
    "touchpad_left_press": "Touchpad — lado esquerdo",
    "touchpad_middle_press": "Touchpad — meio",
    "touchpad_right_press": "Touchpad — lado direito",
}

_KEY_LABELS: dict[str, str] = {
    "KEY_LEFTALT": "Alt",
    "KEY_RIGHTALT": "Alt direito",
    "KEY_LEFTSHIFT": "Shift",
    "KEY_RIGHTSHIFT": "Shift direito",
    "KEY_LEFTCTRL": "Ctrl",
    "KEY_RIGHTCTRL": "Ctrl direito",
    "KEY_LEFTMETA": "Super (tecla Windows)",
    "KEY_TAB": "Tab",
    "KEY_ENTER": "Enter",
    "KEY_ESC": "Esc",
    "KEY_SPACE": "Espaço",
    "KEY_BACKSPACE": "Backspace",
    "KEY_DELETE": "Delete",
    "KEY_SYSRQ": "PrintScreen",
    "KEY_UP": "Seta ↑",
    "KEY_DOWN": "Seta ↓",
    "KEY_LEFT": "Seta ←",
    "KEY_RIGHT": "Seta →",
    "KEY_HOME": "Home",
    "KEY_END": "End",
    "KEY_PAGEUP": "Page Up",
    "KEY_PAGEDOWN": "Page Down",
    "KEY_INSERT": "Insert",
    "KEY_COMMA": "Vírgula",
    "KEY_DOT": "Ponto",
    "KEY_MINUS": "Menos",
    "KEY_EQUAL": "Igual",
    "KEY_SLASH": "Barra",
    "KEY_BACKSLASH": "Barra invertida",
    "KEY_SEMICOLON": "Ponto e vírgula",
    "KEY_APOSTROPHE": "Aspas",
    "KEY_LEFTBRACE": "Abre colchete",
    "KEY_RIGHTBRACE": "Fecha colchete",
    "KEY_GRAVE": "Acento grave",
    "KEY_CAPSLOCK": "Caps Lock",
    **{f"KEY_KP{n}": f"Num {n}" for n in range(10)},
    "KEY_KPDOT": "Num Ponto",
    "KEY_KPPLUS": "Num Mais",
    "KEY_KPMINUS": "Num Menos",
    "KEY_KPASTERISK": "Num Vezes",
    "KEY_KPSLASH": "Num Barra",
    "KEY_KPENTER": "Num Enter",
    "KEY_KPCOMMA": "Num Vírgula",
    "KEY_KPEQUAL": "Num Igual",
    "KEY_KPLEFTPAREN": "Num Abre parêntese",
    "KEY_KPRIGHTPAREN": "Num Fecha parêntese",
    "KEY_PAUSE": "Pause",
    "KEY_SCROLLLOCK": "Scroll Lock",
    "KEY_NUMLOCK": "Num Lock",
    "KEY_COMPOSE": "Menu",
    "KEY_102ND": "Tecla extra ABNT",
    "KEY_RO": "Ro",
    "KEY_YEN": "Iene",
    "KEY_KATAKANAHIRAGANA": "Kana",
    "KEY_HANGEUL": "Hangul",
    "KEY_HANJA": "Hanja",
    "KEY_KATAKANA": "Katakana",
    "KEY_HIRAGANA": "Hiragana",
    "KEY_HENKAN": "Henkan",
    "KEY_MUHENKAN": "Muhenkan",
    "KEY_ZENKAKUHANKAKU": "Zenkaku/Hankaku",
    "KEY_PLAYPAUSE": "Tocar ou pausar",
    "KEY_PLAY": "Tocar",
    "KEY_PAUSECD": "Pausar",
    "KEY_STOPCD": "Parar a mídia",
    "KEY_RECORD": "Gravar",
    "KEY_FASTFORWARD": "Avançar rápido",
    "KEY_REWIND": "Voltar rápido",
    "KEY_NEXTSONG": "Próxima faixa",
    "KEY_PREVIOUSSONG": "Faixa anterior",
    "KEY_CONFIG": "Tocador de mídia",
    "KEY_VOLUMEUP": "Aumentar o volume",
    "KEY_VOLUMEDOWN": "Baixar o volume",
    "KEY_MUTE": "Mudo",
    "KEY_MICMUTE": "Mudo do microfone",
    "KEY_EJECTCD": "Ejetar",
    "KEY_BACK": "Voltar",
    "KEY_FORWARD": "Avançar",
    "KEY_REFRESH": "Recarregar",
    "KEY_STOP": "Parar a página",
    "KEY_SEARCH": "Buscar",
    "KEY_BOOKMARKS": "Favoritos",
    "KEY_HOMEPAGE": "Página inicial",
    "KEY_MAIL": "E-mail",
    "KEY_REPLY": "Responder e-mail",
    "KEY_FORWARDMAIL": "Encaminhar e-mail",
    "KEY_SEND": "Enviar e-mail",
    "KEY_COMPUTER": "Meu computador",
    "KEY_CALC": "Calculadora",
    "KEY_BRIGHTNESSUP": "Mais brilho",
    "KEY_BRIGHTNESSDOWN": "Menos brilho",
    "KEY_SCALE": "Todas as janelas",
    "KEY_SWITCHVIDEOMODE": "Trocar de monitor",
    "KEY_KBDILLUMTOGGLE": "Luz do teclado",
    "KEY_HELP": "Ajuda",
    "KEY_AGAIN": "Repetir",
    "KEY_PROPS": "Propriedades",
    "KEY_UNDO": "Desfazer",
    "KEY_COPY": "Copiar",
    "KEY_CUT": "Recortar",
    "KEY_PASTE": "Colar",
    "KEY_FIND": "Localizar",
    "KEY_OPEN": "Abrir",
    "__TOGGLE_OSK__": "Abrir e fechar teclado na tela",
    "__OPEN_OSK__": "Abrir teclado na tela",
    "__CLOSE_OSK__": "Fechar teclado na tela",
}

def humanize_button(button_id: str) -> str:
    """Rótulo amigável de um botão do controle (fallback: o próprio id)."""
    return _BUTTON_LABELS.get(button_id, button_id)


def humanize_binding(serialized: str) -> str:
    """'KEY_LEFTALT+KEY_TAB' → 'Alt + Tab'; '__OPEN_OSK__' → 'Abrir teclado…'."""
    partes = [tok.strip() for tok in serialized.split("+") if tok.strip()]
    saida = []
    for tok in partes:
        if tok in _KEY_LABELS:
            saida.append(_KEY_LABELS[tok])
        elif tok.startswith("KEY_"):
            saida.append(tok[4:])
        else:
            saida.append(tok)
    return " + ".join(saida)


def frase_do_teclado_na_tela(osk_disponivel: bool | None) -> str:
    """O que ESTA máquina não tem, sobre o teclado na tela; `""` quando tem ou ninguém olhou.

    O dado vem do daemon, no `osk_disponivel` do bloco `keyboard_emulation`: ele enxerga o host,
    e a janela num Flatpak olharia o sandbox. `None` não afirma nada, porque "não sei" mandaria
    instalar um pacote que talvez já esteja lá. A ordem dos pacotes importa: o `onboard` digita
    por XTEST e não alcança cliente Wayland nativo.
    """
    if osk_disponivel is not False:
        return ""
    return (
        "não há teclado na tela instalado neste computador: essa ação não abre nada, e sem "
        "ele, escrever texto com o controle exige mapear as letras uma a uma. Instale o "
        "wvkbd-mobintl (Wayland) ou o onboard (X11)."
    )


__all__ = [
    "frase_do_teclado_na_tela",
]
