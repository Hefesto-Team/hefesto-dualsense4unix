#!/usr/bin/env python3
"""O gerador do mockup ``primeiros-passos.html``: a página com a vista de exemplo no miolo.

O produto não importa este módulo: ele lê a página publicada e troca o miolo pela vista de quem usa
(:mod:`interface.primeiros_passos`). Uso: ``python3 -m
hefesto_dualsense4unix.interface.pagina_dos_primeiros_passos``.
"""
from __future__ import annotations

import re
import sys

from hefesto_dualsense4unix.integrations.registro_da_instalacao import REGRAS
from hefesto_dualsense4unix.interface.primeiros_passos import (
    BASE,
    CSS,
    DICA_DA_REGRA,
    ID_DA_PAGINA,
    PAGINA,
    SEM_SENHA,
    TITULO,
    Entradas,
    Linha,
    Vista,
    conta_das_medidas,
    html_da_lista,
    medidas_e_caladas,
    pagina_dos_primeiros_passos,
)

PORTAS_DE_EXEMPLO = (
    {"numero": "1", "nome": "Frente, a de cima", "lugar_no_gabinete": "Frente do gabinete",
     "usb": "3.0", "hub": "", "storm": 0},
    {"numero": "2", "nome": "Frente, a de baixo", "lugar_no_gabinete": "Frente do gabinete",
     "usb": "3.0", "hub": "", "storm": 0},
    {"numero": "3", "nome": "Atrás, perto do teclado", "lugar_no_gabinete": "Atrás do gabinete",
     "usb": "2.0", "hub": "", "storm": 0},
    {"numero": "4", "nome": "Hub do monitor", "lugar_no_gabinete": "No monitor",
     "usb": "2.0", "hub": "1-4", "hub_produto": "Hub do monitor", "storm": 0},
    {"numero": "5", "nome": "Lateral, a do leitor", "lugar_no_gabinete": "Lateral do gabinete",
     "sem_resposta": True},
)

EXEMPLO = Vista(
    prontas=(Linha("ok", "O controle pelo cabo e pelo Bluetooth", "Pronto", "Regras do sistema"),
             Linha("ok", "O controle virtual que o jogo vê", "Pronto", "Um gamepad virtual"),
             Linha("espera", "A sua conta no grupo do Hefesto", "Depois de reiniciar",
                   "Vale na próxima sessão")),
    sem_senha=tuple(Linha("ok", SEM_SENHA[r], "Sem senha", DICA_DA_REGRA) for r in REGRAS),
    reinicio=("o grupo do Hefesto", "a economia de energia do Wi-Fi"),
    sozinho=True, dias=7, canal="publicado", extensoes="Gerenciador de Tema · Ligada",
    entradas=Entradas(lista=html_da_lista(PORTAS_DE_EXEMPLO),
                      conta=conta_das_medidas(PORTAS_DE_EXEMPLO),
                      medidas=medidas_e_caladas(PORTAS_DE_EXEMPLO)[0]))


def _raizes_da_casa(base: str) -> str:
    """Os blocos `:root` da Jogar: a paleta e as medidas têm um dono só."""
    estilo = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", base, flags=re.S))
    raizes = re.findall(r"(?<![\w-]):root\s*\{[^{}]*\}", estilo)
    if not raizes or "--panel" not in "".join(raizes):
        raise SystemExit(f"ERRO: {BASE} não traz a paleta da casa num `:root`")
    return "\n".join(raizes)


def documento(v: Vista = EXEMPLO) -> str:
    """A página ``primeiros-passos.html``, com a vista de exemplo no miolo que o produto troca."""
    from hefesto_dualsense4unix.interface import caixa_da_janela, onde

    if str(onde.AQUI) not in sys.path:
        sys.path.insert(0, str(onde.AQUI))
    import monta

    base = onde.pagina(BASE).read_text(encoding="utf-8")
    corpo = (f'<div class="hp" id="{ID_DA_PAGINA}">'
             f'{pagina_dos_primeiros_passos(v, caixa_da_janela.voltar(BASE))}</div>')
    doc = (f'<!doctype html>\n<html lang="pt-BR">\n<head>\n<meta charset="utf-8">\n'
           f'<title>Hefesto — {TITULO.lower()}</title>\n<style>'
           f'{caixa_da_janela.letra_da_casa()}\n{_raizes_da_casa(base)}\n'
           '  html,body{height:100%;margin:0}\n'
           '  body{background:var(--fundo-da-pagina);overflow:hidden;padding:0 16px}\n'
           f'{CSS}</style>\n</head>\n<body>\n{corpo}\n</body>\n</html>\n')
    return str(monta.com_a_base(doc))


def main(argv: list[str] | None = None) -> int:
    from hefesto_dualsense4unix.interface import onde

    destino = onde.gravar(PAGINA, documento())
    print(f"{destino.name}: escrito")
    return 0



if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
