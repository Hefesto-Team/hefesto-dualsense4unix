"""A FOLHA DE USUÁRIO DA CASA — o CSS que o produto põe por cima das dez abas."""
# ruff: noqa: E501

from __future__ import annotations

import re
from pathlib import Path

from hefesto_dualsense4unix.integrations import vigia_do_jogo_novo as _vigia
from hefesto_dualsense4unix.interface.movimento_da_casa import (
    CLASSE_DO_MOVIMENTO as CLASSE_DO_MOVIMENTO,
)
from hefesto_dualsense4unix.interface.movimento_da_casa import (
    DIRECAO_DA_CASA,
    folha_do_movimento,
)

PERCENTUAIS_DO_TAMANHO = (100, 125, 150)
ARQUIVO_DO_TAMANHO = "interface_escala"


def caminho_do_tamanho() -> Path:
    """O `interface_escala`, na mesma pasta de configuração do interruptor das correções."""
    return _vigia.caminho_do_interruptor().parent / ARQUIVO_DO_TAMANHO


def tamanho_guardado() -> int:
    """O percentual guardado (100, 125 ou 150). Sem arquivo, ou com outro valor: 100."""
    padrao = PERCENTUAIS_DO_TAMANHO[0]
    try:
        texto = caminho_do_tamanho().read_text(encoding="utf-8")
    except (OSError, ValueError):
        return padrao
    for linha in texto.splitlines():
        palavra = linha.split("#", 1)[0].strip().rstrip("%").strip()
        if palavra:
            ok = palavra.isdigit() and int(palavra) in PERCENTUAIS_DO_TAMANHO
            return int(palavra) if ok else padrao
    return padrao


VISTA_DO_DESENHO = (1212, 809)

MENOR_QUE_CEDE = 50

RECUO_DO_CORPO = 16

CROMO_DA_JANELA = 143

MIOLO_NO_PISO = VISTA_DO_DESENHO[1] - 2 * RECUO_DO_CORPO - CROMO_DA_JANELA


def tamanho_que_cabe(escolhido: int, largura: int, altura: int) -> int:
    """O percentual em uso: o escolhido, ou o maior que ainda põe a vista do desenho na vista da
    janela (`largura` x `altura`, em pixels da tela). Nunca abaixo de `MENOR_QUE_CEDE`.

    D-2310-O-TAMANHO-CEDE-ONDE-NAO-CABE: 150 % numa vista de 840 px rolava a 04; ali cabe 103 %.
    D-2910-O-TAMANHO-CEDE-ABAIXO-DE-100: a janela ladrilhada em 1172x768 cortava o rodapé; ali
    cabe 90 %, e o desenho inteiro aparece.
    """
    piso_l, piso_a = VISTA_DO_DESENHO
    cabe = min(largura * 100 // piso_l, altura * 100 // piso_a)
    return max(MENOR_QUE_CEDE, min(int(escolhido), cabe))

CLASSE_DA_ESPERA = "hef-esperando"

CLASSE_SEM_RESPOSTA = "hef-sem-resposta"

CLASSE_DO_CARREGANDO = "hef-carregando"

CLASSES_QUE_GIRAM = (CLASSE_DA_ESPERA, CLASSE_SEM_RESPOSTA, CLASSE_DO_CARREGANDO)

SEM_OS_DADOS = "html:not(.hef-dados-na-tela)"

FOLHA_DA_CASA = (
    ".nota{display:none !important}"
    ".hef-sem-item{display:none !important}"
    "select{appearance:none;-webkit-appearance:none}"
    ".hef-em-voo{opacity:.6 !important;cursor:progress !important}"
    ".hef-deu-certo{border-color:var(--green,#50fa7b) !important;"
    "outline:1px solid var(--green,#50fa7b) !important}"
    ".hef-recusou{border-color:var(--orange,#ffb86c) !important;"
    "outline:1px solid var(--orange,#ffb86c) !important}"
    ".hef-esperando div.miolo,.hef-esperando .fita,.hef-esperando .conectado,"
    ".hef-esperando .perfil-ativo{opacity:0 !important}"
    f"{SEM_OS_DADOS} tbody[data-hef=\"perfis.lista\"] tr,"
    f"{SEM_OS_DADOS} input[data-hef=\"editor.jogo\"],"
    f"{SEM_OS_DADOS} ol[data-hef=\"editor.ordem\"] li{{visibility:hidden !important}}"
    ".tela-nova:has(> .tn-cx[id]:not([data-hef-real])),"
    ".tela-nova:has(> .tn-cx[id]:not([data-hef-real])) *{visibility:hidden !important}"
) + folha_do_movimento(DIRECAO_DA_CASA, CLASSES_QUE_GIRAM, CLASSE_DA_ESPERA)


_REGRA = re.compile(r"([^{}]+)\{([^{}]*)\}")

_SIMPLES = re.compile(r"^[.#]?[A-Za-z][A-Za-z0-9_-]*$")


def seletores_escondidos(folha: str | None = None) -> tuple[str, ...]:
    """Os seletores que esta folha APAGA da tela (`display:none`)."""
    achados: list[str] = []
    for regra in _REGRA.finditer(FOLHA_DA_CASA if folha is None else folha):
        esconde = False
        for declaracao in regra.group(2).split(";"):
            prop, _, valor = declaracao.partition(":")
            if prop.strip().lower() != "display":
                continue
            if valor.replace("!important", "").strip().lower() == "none":
                esconde = True
        if not esconde:
            continue
        for seletor in regra.group(1).split(","):
            limpo = seletor.strip()
            if limpo:
                achados.append(limpo)
    desconhecidos = [s for s in achados if not _SIMPLES.match(s)]
    if desconhecidos:
        raise ValueError(
            "a FOLHA_DA_CASA esconde "
            + ", ".join(repr(s) for s in desconhecidos)
            + " e quem lê esta lista só sabe honrar `.classe`, `#id` e `tag`. "
            "ENSINE A RÉGUA antes de publicar a regra: "
            "`interface/frases_banidas.texto_visivel_no_produto` conta "
            "como VISÍVEL tudo o que não souber esconder, e foi assim que o "
            "`--palavra mesa --publicado` acusou 34 ocorrências que o produto "
            "nunca mostrou."
        )
    return tuple(achados)


ALVO_MINIMO_PX = 24
LETRA_MINIMA_PX = 12

_A = ALVO_MINIMO_PX
_L = LETRA_MINIMA_PX

PISO_POR_PAGINA: dict[str, str] = {
    "02-controles": f"""body.por-controle .pt{{font-size:{_L}px !important}}
body.por-controle .fita .pt{{line-height:1 !important}}
body.por-controle .faixa,body.por-controle .faixa .div,body.por-controle .faixa .leia,body.por-controle .bat,body.por-controle .bat .n{{font-size:{_L}px !important}}
body.por-controle .faixa>span{{line-height:16px !important}}
body.por-controle .sensores-peca .sw,body.por-controle .moldura.touchp .todo-sw-toque{{height:{_A}px !important;font-size:{_L}px !important}}
body.por-controle .moldura.touchp .todo-sw-toque .t-lig,body.por-controle .moldura.touchp .todo-sw-toque .t-des{{font-size:{_L}px !important}}
body.por-controle .rot,body.por-controle .rot-vol,body.por-controle .vol .n,body.por-controle .de-quem,body.por-controle .xy,body.por-controle .stick-rot,body.por-controle .gat-linha,body.por-controle .gat-linha .n,body.por-controle .eixo{{font-size:{_L}px !important}}
body.por-controle .selo-ativo,body.por-controle .rot .selo-som,body.por-controle .selo-palavra{{font-size:{_L}px !important}}
body.por-controle .vol,body.por-controle .puxa-vol,body.por-controle .puxa-vol::-webkit-slider-runnable-track,body.por-controle .puxa-vol::-webkit-slider-thumb{{height:{_A}px !important}}
body.por-controle .mudo-i{{width:{_A}px !important;height:{_A}px !important;flex:0 0 {_A}px !important;font-size:14px !important;line-height:22px !important}}
body.por-controle .padrao-i{{height:{_A}px !important;font-size:{_L}px !important;line-height:22px !important}}
body.por-controle .rota button,body.por-controle .rota.trio button{{height:{_A}px !important;min-height:{_A}px !important;font-size:{_L}px !important}}
body.por-controle .quadro-titulo{{min-height:{_A}px !important;display:inline-flex !important;align-items:center !important}}
body.por-controle .moldura,body.por-controle .card-corpo>div:last-child>.moldura.leituras{{padding:4px 10px 5px !important}}
body.por-controle .rot{{margin-bottom:3px !important}}
body.por-controle .rota,body.por-controle .rota.trio{{gap:2px !important;margin-top:3px !important}}
body.por-controle .card-corpo{{padding-top:8px !important}}
body.por-controle .ctl:has(> input:checked),body.por-controle:has(#c-todos:checked) .ctl{{padding-bottom:8px !important}}
body.por-controle .gb svg text{{font-size:10.2px}}
body.por-controle .gat-linha .n{{top:-15px !important;line-height:14px !important}}
body.por-controle .ctl.off,body.por-controle .ctl.off:has(> input:checked),body.por-controle:has(#c-todos:checked) .ctl.off{{height:26px !important;padding-bottom:0 !important}}
body.por-controle .ctl.off > .faixa{{height:{_A}px !important;display:flex !important;align-items:center !important;font-size:{_L}px !important}}
body.por-controle .rot[data-dica]{{min-height:{_A}px !important;display:flex !important;align-items:center !important;margin-bottom:0 !important}}
body.por-controle .rot-linha{{height:{_A}px !important;min-height:{_A}px !important;margin-bottom:0 !important}}
""",
    "09-sistema": f"""body .selo,body .selo .sg{{font-size:{_L}px !important}}
body .saude .selo{{flex:0 0 84px !important}}
body .pt{{font-size:{_L}px !important}}
body .fita .pt{{line-height:1 !important}}
body .sec-rot .btn.copiar{{height:{_A}px !important;font-size:{_L}px !important}}
body .sec-rot.sr-log{{height:30px !important}}
body .log{{font-size:{_L}px !important}}
body .saude .txt{{min-height:{_A}px !important}}
body .sec-rot{{height:{_A}px !important;margin-bottom:0 !important}}
body .sec-rot>span{{min-height:{_A}px !important}}
body .quadro-titulo{{min-height:{_A}px !important;display:inline-flex !important;align-items:center !important}}
body .sec-grupo,body .sec-alta{{margin-top:4px !important;padding-top:5px !important}}
""",
}

ID_DA_FOLHA_DO_PISO = "piso-dos-alvos"


def com_o_piso(aba: str, doc: str) -> str:
    """O documento com a folha do piso da `aba` (nome da página, sem `.html`) na cabeça, antes do `</head>`.

    Página sem piso declarado volta como veio. Chamar duas vezes não repete a folha.
    """
    folha = PISO_POR_PAGINA.get(aba)
    marca = f'<style id="{ID_DA_FOLHA_DO_PISO}">'
    if folha is None or marca in doc:
        return doc
    if doc.count("</head>") != 1:
        raise ValueError(f"{aba}: a cabeça da página não é uma só; o piso não tem onde pousar")
    return doc.replace("</head>", f"{marca}{folha}</style>\n</head>", 1)
