#!/usr/bin/env python3
from __future__ import annotations

from collections.abc import Iterable, Mapping

from hefesto_dualsense4unix.core.keyboard_mappings import (
    DEFAULT_BUTTON_BINDINGS,
    TOKEN_CLOSE_OSK,
    TOKEN_OPEN_OSK,
    TOKEN_TOGGLE_OSK,
)
from hefesto_dualsense4unix.integrations.uinput_mouse import (
    BUTTON_TO_UINPUT,
    DPAD_TO_KEY,
    EDGE_KEY_MAP,
    EIXO_DIREITO,
    EIXO_ESQUERDO,
    TOKEN_CURSOR,
    TOKEN_ROLAGEM,
)

BOTAO_PS = "ps"

BOTOES: tuple[str, ...] = (
    "cross", "circle", "square", "triangle",
    "l1", "r1", "l2", "r2",
    "l3", EIXO_ESQUERDO, "r3", EIXO_DIREITO,
    "dpad_up", "dpad_down", "dpad_left", "dpad_right",
    "options", "create", BOTAO_PS,
    "touchpad_left_press", "touchpad_middle_press", "touchpad_right_press",
)

TOKEN_STEAM = "__STEAM__"
TOKEN_SAIR_DO_JOGO = "__SAIR_DO_JOGO__"
TOKEN_PROGRAMA = "__PROGRAMA__"
TOKEN_NADA = "__NADA__"
TOKEN_SEM_TECLA = "__SEM_TECLA__"
TOKEN_WASD = "__WASD__"
TOKEN_SETAS = "__SETAS__"
TECLAS_DO_ANALOGICO: dict[str, tuple[str, str, str, str]] = {
    TOKEN_WASD: ("KEY_A", "KEY_D", "KEY_W", "KEY_S"),
    TOKEN_SETAS: ("KEY_LEFT", "KEY_RIGHT", "KEY_UP", "KEY_DOWN"),
}

LINHAS_DA_ACAO_DE_EIXO: dict[str, frozenset[str]] = {
    TOKEN_CURSOR: frozenset({EIXO_ESQUERDO, EIXO_DIREITO}),
    TOKEN_ROLAGEM: frozenset({EIXO_ESQUERDO, EIXO_DIREITO}),
    TOKEN_WASD: frozenset({EIXO_ESQUERDO, EIXO_DIREITO}),
    TOKEN_SETAS: frozenset({EIXO_ESQUERDO, EIXO_DIREITO}),
}

LIMIAR_DO_ANALOGICO = 0.5
CENTRO_DO_ANALOGICO = 128
DIRECOES_DO_ANALOGICO = ("esquerda", "direita", "cima", "baixo")

GRUPO_MOUSE = "Mouse"
GRUPO_TECLADO = "Função do teclado"
GRUPO_COMANDO = "Executar Comando"
GRUPO_NENHUM = ""

ACOES: dict[str, tuple[str, str]] = {
    "BTN_LEFT": (GRUPO_MOUSE, "Botão esquerdo"),
    "BTN_RIGHT": (GRUPO_MOUSE, "Botão direito"),
    "BTN_MIDDLE": (GRUPO_MOUSE, "Botão do meio"),
    TOKEN_CURSOR: (GRUPO_MOUSE, "Movimento do cursor"),
    TOKEN_ROLAGEM: (GRUPO_MOUSE, "Rolagem"),

    "KEY_E": (GRUPO_TECLADO, "E"),
    "KEY_UP": (GRUPO_TECLADO, "Seta para cima"),
    "KEY_DOWN": (GRUPO_TECLADO, "Seta para baixo"),
    "KEY_LEFT": (GRUPO_TECLADO, "Seta para a esquerda"),
    "KEY_RIGHT": (GRUPO_TECLADO, "Seta para a direita"),
    "KEY_ENTER": (GRUPO_TECLADO, "Enter"),
    "KEY_ESC": (GRUPO_TECLADO, "Esc"),
    "KEY_SPACE": (GRUPO_TECLADO, "Espaço"),
    "KEY_PAGEUP": (GRUPO_TECLADO, "Page Up"),
    "KEY_PAGEDOWN": (GRUPO_TECLADO, "Page Down"),
    "KEY_LEFTCTRL": (GRUPO_TECLADO, "Ctrl"),
    "KEY_TAB": (GRUPO_TECLADO, "Tab"),
    "KEY_H": (GRUPO_TECLADO, "H"),
    "KEY_BACKSPACE": (GRUPO_TECLADO, "Backspace"),
    "KEY_DELETE": (GRUPO_TECLADO, "Delete"),
    "KEY_LEFTALT+KEY_TAB": (GRUPO_TECLADO, "Alt + Tab"),
    "KEY_LEFTALT+KEY_LEFTSHIFT+KEY_TAB": (GRUPO_TECLADO, "Alt + Shift + Tab"),
    "KEY_LEFTMETA": (GRUPO_TECLADO, "Super (tecla Windows)"),
    "KEY_SYSRQ": (GRUPO_TECLADO, "PrintScreen"),
    "KEY_F11": (GRUPO_TECLADO, "F11"),
    TOKEN_WASD: (GRUPO_TECLADO, "Teclas WASD"),
    TOKEN_SETAS: (GRUPO_TECLADO, "Setas"),

    TOKEN_TOGGLE_OSK: (GRUPO_COMANDO, "Teclado na tela"),
    TOKEN_OPEN_OSK: (GRUPO_COMANDO, "Abrir o teclado na tela"),
    TOKEN_CLOSE_OSK: (GRUPO_COMANDO, "Fechar o teclado na tela"),
    TOKEN_STEAM: (GRUPO_COMANDO, "Abrir a Steam"),
    TOKEN_SAIR_DO_JOGO: (GRUPO_COMANDO, "Sair do modo jogo"),
    TOKEN_PROGRAMA: (GRUPO_COMANDO, "Escolher um programa…"),

    TOKEN_NADA: (GRUPO_NENHUM, "— Nada —"),
    TOKEN_SEM_TECLA: (GRUPO_NENHUM, "— Sem tecla —"),
}


def o_ps_aceita(token: str) -> bool:
    if token == TOKEN_SEM_TECLA:
        return True
    teclado_na_tela = {TOKEN_TOGGLE_OSK, TOKEN_OPEN_OSK, TOKEN_CLOSE_OSK}
    return all(p.startswith("KEY_") or p in teclado_na_tela for p in token.split("+"))

SEM_ATENDENTE: frozenset[str] = frozenset({TOKEN_PROGRAMA})


ORDEM_DOS_GRUPOS: tuple[str, ...] = (
    GRUPO_MOUSE, GRUPO_TECLADO, GRUPO_COMANDO, GRUPO_NENHUM)


def por_grupo(botao: str | None = None) -> list[tuple[str, list[str]]]:
    def cabe(token: str) -> bool:
        if token in SEM_ATENDENTE:
            return False
        if botao == BOTAO_PS:
            return o_ps_aceita(token)
        if token == TOKEN_SEM_TECLA:
            return False
        if token == TOKEN_NADA:
            return True
        linhas = LINHAS_DA_ACAO_DE_EIXO.get(token)
        if linhas is not None:
            return botao is None or botao in linhas
        return botao is None or botao not in _TOKEN_DO_EIXO

    fora: list[tuple[str, list[str]]] = []
    for grupo in ORDEM_DOS_GRUPOS:
        rotulos = [r for t, (g, r) in ACOES.items() if g == grupo and cabe(t)]
        if rotulos:
            fora.append((grupo, rotulos))
    return fora


def token_do_rotulo(texto: str) -> str | None:
    return _POR_ROTULO.get(texto.strip())


_POR_ROTULO: dict[str, str] = {rotulo: token for token, (_g, rotulo) in ACOES.items()}
if len(_POR_ROTULO) != len(ACOES):  # pragma: no cover
    _repetidos = sorted({r for r in (v[1] for v in ACOES.values())
                         if list(v[1] for v in ACOES.values()).count(r) > 1})
    raise SystemExit(
        f"ERRO em acoes_de_botao: dois tokens têm o mesmo rótulo ({_repetidos}). "
        f"A tela devolve o TEXTO da opção, então rótulo repetido faz o caminho "
        f"de volta escolher ao acaso.")


def _do_teclado(botao: str) -> str | None:
    ligacao = DEFAULT_BUTTON_BINDINGS.get(botao)
    if not ligacao:
        return None
    return "+".join(ligacao)


def acao_do_ps(escolhas: dict[str, str] | None) -> str | None:
    if not escolhas:
        return None
    token = escolhas.get(BOTAO_PS)
    return str(token) if token else None


def padrao() -> dict[str, str]:
    fora: dict[str, str] = {}
    for botao in BOTOES:
        if botao in BUTTON_TO_UINPUT:
            fora[botao] = BUTTON_TO_UINPUT[botao]
        elif botao in DPAD_TO_KEY:
            fora[botao] = DPAD_TO_KEY[botao]
        elif botao in EDGE_KEY_MAP:
            fora[botao] = EDGE_KEY_MAP[botao]
        else:
            do_teclado = _do_teclado(botao)
            fora[botao] = do_teclado if do_teclado else TOKEN_NADA
    fora[EIXO_ESQUERDO] = TOKEN_CURSOR
    fora[EIXO_DIREITO] = TOKEN_ROLAGEM
    fora[BOTAO_PS] = TOKEN_SEM_TECLA
    return fora


def _dominio_do_teclado() -> frozenset[str]:
    base = padrao()
    return frozenset(
        botao for botao in BOTOES
        if (do_teclado := _do_teclado(botao)) is not None
        and base.get(botao) == do_teclado)


DOMINIO_DO_TECLADO: frozenset[str] = _dominio_do_teclado()


def tabela_efetiva(
    escolhas: dict[str, str] | None,
    key_bindings: dict[str, list[str]] | None = None,
) -> dict[str, str]:
    tabela = padrao()
    if key_bindings is not None:
        for botao in DOMINIO_DO_TECLADO:
            ligacao = key_bindings.get(botao)
            tabela[botao] = "+".join(ligacao) if ligacao else TOKEN_NADA
    if escolhas:
        tabela.update(
            {b: a for b, a in sem_o_que_ninguem_faz(escolhas).items() if b in tabela})
    return tabela


def sem_o_que_ninguem_faz(escolhas: Mapping[str, str] | None) -> dict[str, str]:
    return {b: (TOKEN_NADA if b != BOTAO_PS and t in SEM_ATENDENTE else t)
            for b, t in (escolhas or {}).items()}


def botoes_calados(
    escolhas: dict[str, str] | None,
    key_bindings: dict[str, list[str]] | None = None,
) -> frozenset[str]:
    tabela = tabela_efetiva(escolhas, key_bindings)
    return frozenset(b for b, token in tabela.items() if token == TOKEN_NADA)


_TOKEN_DO_EIXO: dict[str, str] = {
    EIXO_ESQUERDO: TOKEN_CURSOR,
    EIXO_DIREITO: TOKEN_ROLAGEM,
}


def resolver(
    escolhas: dict[str, str] | None,
    key_bindings: dict[str, list[str]] | None = None,
) -> tuple[dict[str, str], dict[str, tuple[str, ...]], list[str]]:
    tabela = tabela_efetiva(escolhas, key_bindings)

    do_mouse: dict[str, str] = {}
    do_teclado: dict[str, tuple[str, ...]] = {}
    sem_dono: list[str] = []

    tabela.pop(BOTAO_PS, None)

    for botao, token in tabela.items():
        if botao in _TOKEN_DO_EIXO:
            if token not in (TOKEN_NADA, _TOKEN_DO_EIXO[botao]):
                do_mouse[botao] = token
                if botao not in LINHAS_DA_ACAO_DE_EIXO.get(token, frozenset()):
                    sem_dono.append(botao)
            continue
        if token == TOKEN_NADA:
            continue
        if token.startswith("BTN_"):
            do_mouse[botao] = token
        elif token in LINHAS_DA_ACAO_DE_EIXO:
            sem_dono.append(botao)
        else:
            do_teclado[botao] = tuple(token.split("+"))
    return do_mouse, do_teclado, sorted(sem_dono)


def nome_da_direcao(eixo: str, direcao: str) -> str:
    return f"{eixo}:{direcao}"


def teclas_dos_analogicos(do_mouse: Mapping[str, str]) -> dict[str, str]:
    fora: dict[str, str] = {}
    for eixo in (EIXO_ESQUERDO, EIXO_DIREITO):
        teclas = TECLAS_DO_ANALOGICO.get(do_mouse.get(eixo, ""))
        if teclas is None:
            continue
        for direcao, tecla in zip(DIRECOES_DO_ANALOGICO, teclas, strict=True):
            fora[nome_da_direcao(eixo, direcao)] = tecla
    return fora


def direcoes_apertadas(
    teclas: Mapping[str, str], eixos: Iterable[tuple[int, int, int, int]]
) -> frozenset[str]:
    if not teclas:
        return frozenset()
    apertadas: set[str] = set()
    for lx, ly, rx, ry in eixos:
        for eixo, x, y in ((EIXO_ESQUERDO, lx, ly), (EIXO_DIREITO, rx, ry)):
            dx = (int(x) - CENTRO_DO_ANALOGICO) / CENTRO_DO_ANALOGICO
            dy = (int(y) - CENTRO_DO_ANALOGICO) / CENTRO_DO_ANALOGICO
            for direcao, passou in (
                ("esquerda", dx <= -LIMIAR_DO_ANALOGICO),
                ("direita", dx >= LIMIAR_DO_ANALOGICO),
                ("cima", dy <= -LIMIAR_DO_ANALOGICO),
                ("baixo", dy >= LIMIAR_DO_ANALOGICO),
            ):
                nome = nome_da_direcao(eixo, direcao)
                if passou and nome in teclas:
                    apertadas.add(nome)
    return frozenset(apertadas)


def rotulo(token: str) -> str:
    par = ACOES.get(token)
    return par[1] if par else token


__all__ = [
    "ACOES",
    "BOTAO_PS",
    "BOTOES",
    "DOMINIO_DO_TECLADO",
    "EIXO_DIREITO",
    "EIXO_ESQUERDO",
    "GRUPO_COMANDO",
    "GRUPO_MOUSE",
    "GRUPO_NENHUM",
    "GRUPO_TECLADO",
    "LIMIAR_DO_ANALOGICO",
    "LINHAS_DA_ACAO_DE_EIXO",
    "ORDEM_DOS_GRUPOS",
    "SEM_ATENDENTE",
    "TECLAS_DO_ANALOGICO",
    "TOKEN_CURSOR",
    "TOKEN_NADA",
    "TOKEN_PROGRAMA",
    "TOKEN_ROLAGEM",
    "TOKEN_SAIR_DO_JOGO",
    "TOKEN_SEM_TECLA",
    "TOKEN_SETAS",
    "TOKEN_STEAM",
    "TOKEN_WASD",
    "acao_do_ps",
    "botoes_calados",
    "direcoes_apertadas",
    "nome_da_direcao",
    "o_ps_aceita",
    "padrao",
    "por_grupo",
    "resolver",
    "rotulo",
    "sem_o_que_ninguem_faz",
    "tabela_efetiva",
    "teclas_dos_analogicos",
    "token_do_rotulo",
]
