from __future__ import annotations

from html import escape

VALOR = "sem_efeito"
ROTULO = "—"
NOMES_VELHOS: frozenset[str] = frozenset({"nenhum", "sem-efeito", "—", "Sem efeito"})


def do_clique(valor: object) -> object:
    if isinstance(valor, str) and (valor.strip() in NOMES_VELHOS or valor.strip() == VALOR):
        return VALOR
    return valor


def e_sem_efeito(valor: object) -> bool:
    return do_clique(valor) == VALOR


def opcao(dica: str = "", escolhida: bool = False) -> str:
    titulo = f' title="{escape(dica, quote=True)}"' if dica else ""
    marca = " selected" if escolhida else ""
    return f'<option value="{VALOR}"{titulo}{marca}>{ROTULO}</option>'
