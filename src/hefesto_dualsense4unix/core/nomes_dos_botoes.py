from __future__ import annotations

import csv
from functools import lru_cache

from hefesto_dualsense4unix.utils.repo_files import ler_arquivo_do_repo

CAMINHO_DAS_PECAS = "docs/data/pecas-do-dualsense.csv"

SUFIXO_DO_CLIQUE = "clique"
SUFIXO_DA_DIRECAO = "direção"
SUFIXO_DO_LADO = {
    "touchpad_left_press": "lado esquerdo",
    "touchpad_middle_press": "meio",
    "touchpad_right_press": "lado direito",
}
PECA_DO_BOTAO: dict[str, str] = {
    "cross": "cross",
    "circle": "circle",
    "triangle": "triangle",
    "square": "square",
    "dpad_up": "dpad_up",
    "dpad_down": "dpad_down",
    "dpad_left": "dpad_left",
    "dpad_right": "dpad_right",
    "l1": "l1",
    "r1": "r1",
    "l2": "l2",
    "r2": "r2",
    "l3": "stick_l",
    "r3": "stick_r",
    "l3_direcao": "stick_l",
    "r3_direcao": "stick_r",
    "options": "options",
    "create": "share",
    "ps": "ps",
    "touchpad_left_press": "touchpad",
    "touchpad_middle_press": "touchpad",
    "touchpad_right_press": "touchpad",
}
PECAS_DO_EDGE: dict[str, tuple[str, str, str]] = {
    "traseira_esquerda": ("Traseira esquerda", "Traseira E", "edge_traseira"),
    "traseira_direita": ("Traseira direita", "Traseira D", "edge_traseira"),
    "fn_esquerdo": ("Fn esquerdo", "Fn E", "edge_fn"),
    "fn_direito": ("Fn direito", "Fn D", "edge_fn"),
}
DO_EIXO = frozenset({"l3_direcao", "r3_direcao"})
DO_CLIQUE_DO_ANALOGICO = frozenset({"l3", "r3"})


@lru_cache(maxsize=1)
def pecas() -> dict[str, dict[str, str]]:
    texto = ler_arquivo_do_repo(CAMINHO_DAS_PECAS)
    if texto is None:
        return {}
    linhas = [ln for ln in texto.splitlines() if ln and not ln.startswith("#")]
    return {p["id"]: p for p in csv.DictReader(linhas)}


def nome_da_peca(peca: str) -> str:
    return pecas().get(peca, {}).get("nome") or peca


def curto_da_peca(peca: str) -> str:
    linha = pecas().get(peca, {})
    return linha.get("curto") or linha.get("nome") or peca


def _sufixo(botao: str) -> str:
    if botao in DO_CLIQUE_DO_ANALOGICO:
        return SUFIXO_DO_CLIQUE
    if botao in DO_EIXO:
        return SUFIXO_DA_DIRECAO
    return ""


def nome(botao: str) -> str:
    if botao in PECAS_DO_EDGE:
        return PECAS_DO_EDGE[botao][0]
    peca = PECA_DO_BOTAO.get(botao)
    if peca is None or peca not in pecas():
        return botao
    if botao in SUFIXO_DO_LADO:
        return f"{nome_da_peca(peca)} — {SUFIXO_DO_LADO[botao]}"
    sufixo = _sufixo(botao)
    if sufixo:
        return f"{curto_da_peca(peca)} {sufixo}"
    return nome_da_peca(peca)


def na_linha(botao: str) -> str:
    if botao in PECAS_DO_EDGE:
        return PECAS_DO_EDGE[botao][1]
    peca = PECA_DO_BOTAO.get(botao)
    if peca is None or peca not in pecas():
        return botao
    sufixo = _sufixo(botao)
    if sufixo:
        return f"{curto_da_peca(peca)} {sufixo}"
    return curto_da_peca(peca)


def na_grade(botao: str) -> str:
    if botao in PECAS_DO_EDGE:
        return PECAS_DO_EDGE[botao][1]
    peca = PECA_DO_BOTAO.get(botao)
    if peca is None or peca not in pecas():
        return botao
    return curto_da_peca(peca)
