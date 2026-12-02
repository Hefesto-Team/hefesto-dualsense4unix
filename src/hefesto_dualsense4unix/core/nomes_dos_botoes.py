"""O nome de cada botão do controle, lido da fonte das peças.

O dono é `docs/data/pecas-do-dualsense.csv`: a coluna `nome` diz o botão por extenso («Cruz»,
«D-pad cima», «Share») e a coluna `curto` o que cabe numa linha ao lado do glifo («Cima»). O motor
chama os botões por outro id (`create` é a peça `share`; `l3` é o clique da peça `stick_l`), e este
módulo faz a ponte.
Nenhuma tela, mensagem ou importação de layout escreve o nome de um botão: pergunta aqui.

Sem o CSV na instalação o id do motor volta cru, que é feio e honesto.
"""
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
DO_EIXO = frozenset({"l3_direcao", "r3_direcao"})
DO_CLIQUE_DO_ANALOGICO = frozenset({"l3", "r3"})


@lru_cache(maxsize=1)
def pecas() -> dict[str, dict[str, str]]:
    """As linhas do CSV por id de peça; vazio quando a instalação não o trouxe."""
    texto = ler_arquivo_do_repo(CAMINHO_DAS_PECAS)
    if texto is None:
        return {}
    linhas = [ln for ln in texto.splitlines() if ln and not ln.startswith("#")]
    return {p["id"]: p for p in csv.DictReader(linhas)}


def nome_da_peca(peca: str) -> str:
    """A coluna `nome` da peça, ou o id da peça."""
    return pecas().get(peca, {}).get("nome") or peca


def curto_da_peca(peca: str) -> str:
    """A coluna `curto` da peça; vazia, a `nome`."""
    linha = pecas().get(peca, {})
    return linha.get("curto") or linha.get("nome") or peca


def _sufixo(botao: str) -> str:
    if botao in DO_CLIQUE_DO_ANALOGICO:
        return SUFIXO_DO_CLIQUE
    if botao in DO_EIXO:
        return SUFIXO_DA_DIRECAO
    return ""


def conhece(botao: str) -> bool:
    """O motor tem este botão e o CSV tem a peça dele."""
    return PECA_DO_BOTAO.get(botao) in pecas()


def nome(botao: str) -> str:
    """O nome de um botão do motor, por extenso, como a frase o diz."""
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
    """O nome de um botão numa linha ao lado do glifo da peça."""
    peca = PECA_DO_BOTAO.get(botao)
    if peca is None or peca not in pecas():
        return botao
    sufixo = _sufixo(botao)
    if sufixo:
        return f"{curto_da_peca(peca)} {sufixo}"
    return curto_da_peca(peca)


def na_grade(botao: str) -> str:
    """O nome de um botão na grade de destinos: o curto da peça, sem sufixo."""
    peca = PECA_DO_BOTAO.get(botao)
    if peca is None or peca not in pecas():
        return botao
    return curto_da_peca(peca)
