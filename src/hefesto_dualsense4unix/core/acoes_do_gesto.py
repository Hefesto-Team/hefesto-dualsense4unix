#!/usr/bin/env python3
from __future__ import annotations

import os
import stat
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Any, TypeGuard

from hefesto_dualsense4unix.core import acoes_de_botao as _botao


@dataclass(frozen=True)
class Gesto:
    chave: str
    numero: int
    nome_no_gerente: str
    botoes: tuple[str, ...]
    pecas: tuple[str, ...]


GESTO_DO_PS = "ps"
GESTO_DE_SEGURAR = "ps_segurado"
DO_PS_SOZINHO: tuple[str, ...] = (GESTO_DO_PS, GESTO_DE_SEGURAR)

GESTOS: dict[str, Gesto] = {
    g.chave: g
    for g in (
        Gesto("ps_options", 1, "gamemode", ("ps", "options"), ("ps", "options")),
        Gesto("ps_cima", 2, "next", ("ps", "dpad_up"), ("ps", "dpad_up")),
        Gesto("ps_baixo", 3, "prev", ("ps", "dpad_down"), ("ps", "dpad_down")),
        Gesto("ps_r3", 4, "ponte", ("ps", "r3"), ("ps", "stick_r")),
        Gesto("ps_l3", 5, "mascara", ("ps", "l3"), ("ps", "stick_l")),
        Gesto(GESTO_DO_PS, 6, "ps_solo", ("ps",), ("ps",)),
    )
}

BOTOES_DO_GESTO_NOVO: tuple[str, ...] = ("cross", "circle", "square", "triangle", "create")
_PECA_DO_BOTAO: dict[str, str] = {"create": "share"}

GESTOS_NOVOS: dict[str, Gesto] = {
    f"ps_{b}": Gesto(f"ps_{b}", 7 + i, f"ps_{b}", ("ps", b), ("ps", _PECA_DO_BOTAO.get(b, b)))
    for i, b in enumerate(BOTOES_DO_GESTO_NOVO)
}

TODOS_OS_GESTOS: dict[str, Gesto] = {
    **GESTOS,
    **GESTOS_NOVOS,
    GESTO_DE_SEGURAR: Gesto(GESTO_DE_SEGURAR, 7 + len(GESTOS_NOVOS), "ps_saida", ("ps",), ("ps",)),
}

BOTOES_PROIBIDOS: tuple[str, ...] = ("l1", "r1", "l2", "r2", "dpad_left", "dpad_right")

BOTOES_DA_ESCOLHA: tuple[str, ...] = (
    *BOTOES_DO_GESTO_NOVO,
    *(g.botoes[1] for g in GESTOS.values() if g.chave != GESTO_DO_PS),
    *BOTOES_PROIBIDOS,
)

PERFIL_SEGUINTE = "perfil_seguinte"
PERFIL_ANTERIOR = "perfil_anterior"
SUSPENDER = "suspender_mouse_e_teclado"
SAIR_DO_MODO_JOGO = "sair_do_modo_jogo"
MODO_SEGUINTE = "modo_seguinte"
ABRIR_A_STEAM = "abrir_a_steam"
ABRIR_O_HEFESTO = "abrir_o_hefesto"
REINICIAR_O_SERVICO = "reiniciar_o_servico"
PARAR_O_SERVICO = "parar_o_servico"
TRAVAR_A_NAVEGACAO = "travar_a_navegacao"
SCRIPT = "script"
NADA = "nada"

GRUPO_PERFIL = "Perfil"
GRUPO_MOUSE_E_TECLADO = "Mouse e teclado"
GRUPO_MODO = "Modo"
GRUPO_STEAM = "Modo Steam"
GRUPO_HEFESTO = "Hefesto"
GRUPO_COMANDO = _botao.GRUPO_COMANDO
GRUPO_NENHUM = _botao.GRUPO_NENHUM

ACOES: dict[str, tuple[str, str]] = {
    PERFIL_SEGUINTE: (GRUPO_PERFIL, "Próximo perfil"),
    PERFIL_ANTERIOR: (GRUPO_PERFIL, "Perfil anterior"),
    SUSPENDER: (GRUPO_MOUSE_E_TECLADO, "Suspender mouse e teclado"),
    SAIR_DO_MODO_JOGO: (GRUPO_MOUSE_E_TECLADO, _botao.rotulo(_botao.TOKEN_SAIR_DO_JOGO)),
    MODO_SEGUINTE: (GRUPO_MODO, "Próximo modo"),
    ABRIR_A_STEAM: (GRUPO_STEAM, _botao.rotulo(_botao.TOKEN_STEAM)),
    ABRIR_O_HEFESTO: (GRUPO_HEFESTO, "Abrir o Hefesto"),
    REINICIAR_O_SERVICO: (GRUPO_HEFESTO, "Reiniciar o serviço"),
    PARAR_O_SERVICO: (GRUPO_HEFESTO, "Parar o serviço"),
    TRAVAR_A_NAVEGACAO: (GRUPO_HEFESTO, "Travar a navegação"),
    SCRIPT: (GRUPO_COMANDO, "Escolher um script…"),
    NADA: (GRUPO_NENHUM, _botao.rotulo(_botao.TOKEN_NADA)),
}

PADRAO: dict[str, str] = {
    "ps_options": SUSPENDER,
    "ps_cima": PERFIL_SEGUINTE,
    "ps_baixo": PERFIL_ANTERIOR,
    "ps_r3": MODO_SEGUINTE,
    "ps_l3": NADA,
    GESTO_DO_PS: ABRIR_O_HEFESTO,
    GESTO_DE_SEGURAR: ABRIR_O_HEFESTO,
    "ps_triangle": TRAVAR_A_NAVEGACAO,
}

SAIDAS_DE_EMERGENCIA: tuple[str, ...] = (MODO_SEGUINTE, SUSPENDER)

VALEM_COM_O_JOGO: tuple[str, ...] = (*SAIDAS_DE_EMERGENCIA, SAIR_DO_MODO_JOGO)

PREFIXO_DA_EXTENSAO = "extensao:"


def ato_da_extensao(mod_id: str) -> str:
    return PREFIXO_DA_EXTENSAO + mod_id


def extensao_do_ato(faz: object) -> str | None:
    if not isinstance(faz, str) or not faz.startswith(PREFIXO_DA_EXTENSAO):
        return None
    from hefesto_dualsense4unix.utils.maquina import _CHAVE_DE_LANCADOR

    mod_id = faz.removeprefix(PREFIXO_DA_EXTENSAO)
    return mod_id if _CHAVE_DE_LANCADOR.match(mod_id) else None


def ato_conhecido(faz: object) -> TypeGuard[str]:
    return isinstance(faz, str) and (faz in ACOES or extensao_do_ato(faz) is not None)

TETO_DO_SCRIPT_S = 60

MAXIMO_DO_CAMINHO = 4096

VARIAVEL_DO_JOGADOR = "HEFESTO_JOGADOR"
VARIAVEL_DO_TRANSPORTE = "HEFESTO_TRANSPORTE"


@dataclass(frozen=True)
class EscolhaDoGesto:
    faz: str
    script: str | None = None
    declarada: bool = False
    tecla: str | None = None


def _declarados(maquina: Any) -> Mapping[str, Any]:
    if maquina is None:
        return {}
    if isinstance(maquina, Mapping):
        bruto = maquina.get("gestos")
    else:
        bruto = getattr(maquina, "gestos", None)
    return bruto if isinstance(bruto, Mapping) else {}


def _campo(declarado: Any, nome: str) -> Any:
    if isinstance(declarado, Mapping):
        return declarado.get(nome)
    return getattr(declarado, nome, None)


def _ocupado(declarados: Mapping[str, Any], chave: str) -> bool:
    declarado = declarados.get(chave)
    faz = _campo(declarado, "faz") if declarado is not None else None
    return (ato_conhecido(faz) and faz not in (NADA, TRAVAR_A_NAVEGACAO)
            and _campo(declarado, "removido") is not True)


def onde_nasce_a_trava(maquina: Any) -> str | None:
    declarados = _declarados(maquina)
    if not _ocupado(declarados, "ps_triangle"):
        return "ps_triangle"
    return next((c for c in GESTOS_NOVOS if c != "ps_triangle" and not _ocupado(declarados, c)),
                None)


def fabrica_da_maquina(maquina: Any) -> dict[str, str]:
    fora = {c: f for c, f in PADRAO.items() if f != TRAVAR_A_NAVEGACAO}
    trava = onde_nasce_a_trava(maquina)
    if trava is not None:
        fora[trava] = TRAVAR_A_NAVEGACAO
    return fora


def tabela(maquina: Any, extensoes: Collection[str] | None = None) -> dict[str, EscolhaDoGesto]:
    declarados = _declarados(maquina)
    fabrica = fabrica_da_maquina(maquina)
    fora: dict[str, EscolhaDoGesto] = {}
    novos = {c: NADA for c in GESTOS_NOVOS
             if c not in fabrica and declarados.get(c) is not None}
    for chave, padrao_ in {**fabrica, **novos}.items():
        declarado = declarados.get(chave)
        faz = _campo(declarado, "faz") if declarado is not None else None
        if extensoes is not None and extensao_do_ato(faz) not in (None, *extensoes):
            fora[chave] = EscolhaDoGesto(NADA, None, True)
        elif ato_conhecido(faz):
            script = _campo(declarado, "script") if faz == SCRIPT else None
            tecla = _campo(declarado, "tecla") if chave == GESTO_DO_PS and faz == NADA else None
            fora[chave] = EscolhaDoGesto(
                faz, script if isinstance(script, str) else None, True,
                tecla if isinstance(tecla, str) else None)
        else:
            fora[chave] = EscolhaDoGesto(padrao_)
    return fora


def de_fabrica(chave: str, maquina: Any = None) -> bool:
    return chave in fabrica_da_maquina(maquina)


def removido(maquina: Any, chave: str) -> bool:
    declarado = _declarados(maquina).get(chave)
    return declarado is not None and _campo(declarado, "removido") is True


def gestos_ativos(maquina: Any) -> dict[str, Gesto]:
    declarados = _declarados(maquina)
    fabrica = fabrica_da_maquina(maquina)
    fora = {c: g for c, g in TODOS_OS_GESTOS.items()
            if c not in DO_PS_SOZINHO and c in fabrica and not removido(maquina, c)}
    fora.update({c: g for c, g in GESTOS_NOVOS.items()
                 if c not in fabrica and declarados.get(c) is not None})
    return fora


def combos_ativos(maquina: Any) -> dict[str, tuple[str, ...]]:
    return {c: g.botoes for c, g in gestos_ativos(maquina).items()}


def combos_do_ato(maquina: Any, token: str) -> list[tuple[str, ...]]:
    escolhas = tabela(maquina)
    valem = {**gestos_ativos(maquina), **{c: TODOS_OS_GESTOS[c] for c in DO_PS_SOZINHO}}
    return [g.botoes for c, g in TODOS_OS_GESTOS.items()
            if c in valem and escolhas.get(c, EscolhaDoGesto(NADA)).faz == token]


def botao_livre(maquina: Any, botao: str) -> bool:
    if botao in BOTOES_PROIBIDOS or botao not in BOTOES_DA_ESCOLHA:
        return False
    return all(botao not in g.botoes for g in gestos_ativos(maquina).values())


def gesto_do_botao(botao: str) -> str | None:
    for chave, g in TODOS_OS_GESTOS.items():
        if g.botoes == ("ps", botao):
            return chave
    return None


def rotulo(token: str) -> str:
    par = ACOES.get(token)
    return par[1] if par else token


def nome_do_script(caminho: str | None) -> str:
    return os.path.basename(caminho or "") or rotulo(SCRIPT)


def por_grupo() -> list[tuple[str, list[tuple[str, str]]]]:
    fora: list[tuple[str, list[tuple[str, str]]]] = []
    for token, (grupo, texto) in ACOES.items():
        if fora and fora[-1][0] == grupo:
            fora[-1][1].append((token, texto))
        else:
            fora.append((grupo, [(token, texto)]))
    return fora


def saidas_sem_gesto(escolhas: Mapping[str, EscolhaDoGesto]) -> list[str]:
    feitas = {e.faz for e in escolhas.values()}
    return [s for s in SAIDAS_DE_EMERGENCIA if s not in feitas]


SEM_O_ARQUIVO = "o arquivo não existe mais"
NAO_E_ARQUIVO = "não é um arquivo"
DE_OUTRO_DONO = "o arquivo é de outra pessoa"
GRAVAVEL_POR_OUTROS = "outras pessoas podem alterar o arquivo"
PASTA_GRAVAVEL = "outras pessoas podem trocar o arquivo na pasta dele"
SEM_EXECUCAO = "o arquivo não tem permissão de execução"
SEM_O_INTERPRETADOR = "o arquivo não começa com #!"
CAMINHO_INVALIDO = "o caminho não é absoluto"


def conferir_o_script(caminho: str, *, uid: int | None = None) -> str | None:
    if not isinstance(caminho, str) or "\0" in caminho or not caminho:
        return CAMINHO_INVALIDO
    if not os.path.isabs(caminho) or len(caminho) > MAXIMO_DO_CAMINHO:
        return CAMINHO_INVALIDO
    dono = os.getuid() if uid is None else uid
    real = os.path.realpath(caminho)
    try:
        st = os.stat(real)
    except OSError:
        return SEM_O_ARQUIVO
    if not stat.S_ISREG(st.st_mode):
        return NAO_E_ARQUIVO
    if st.st_uid != dono:
        return DE_OUTRO_DONO
    if st.st_mode & 0o022:
        return GRAVAVEL_POR_OUTROS
    try:
        pasta = os.stat(os.path.dirname(real))
    except OSError:
        return SEM_O_ARQUIVO
    if pasta.st_mode & 0o022 or pasta.st_uid not in (dono, 0):
        return PASTA_GRAVAVEL
    if not st.st_mode & stat.S_IXUSR:
        return SEM_EXECUCAO
    try:
        with open(real, "rb") as fh:
            inicio = fh.read(2)
    except OSError:
        return SEM_O_ARQUIVO
    if inicio != b"#!":
        return SEM_O_INTERPRETADOR
    return None


__all__ = [
    "ACOES",
    "BOTOES_DA_ESCOLHA",
    "BOTOES_DO_GESTO_NOVO",
    "BOTOES_PROIBIDOS",
    "DO_PS_SOZINHO",
    "GESTOS",
    "GESTOS_NOVOS",
    "GESTO_DE_SEGURAR",
    "GESTO_DO_PS",
    "PADRAO",
    "PREFIXO_DA_EXTENSAO",
    "SAIDAS_DE_EMERGENCIA",
    "TETO_DO_SCRIPT_S",
    "TODOS_OS_GESTOS",
    "VALEM_COM_O_JOGO",
    "EscolhaDoGesto",
    "Gesto",
    "ato_conhecido",
    "ato_da_extensao",
    "botao_livre",
    "combos_ativos",
    "combos_do_ato",
    "conferir_o_script",
    "de_fabrica",
    "extensao_do_ato",
    "fabrica_da_maquina",
    "gesto_do_botao",
    "gestos_ativos",
    "nome_do_script",
    "onde_nasce_a_trava",
    "por_grupo",
    "removido",
    "rotulo",
    "saidas_sem_gesto",
    "tabela",
]
