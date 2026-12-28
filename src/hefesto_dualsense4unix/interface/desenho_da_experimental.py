# ruff: noqa: E501
from __future__ import annotations

import functools
import itertools
import json
import math
import pathlib
import re
import threading
import time
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from html.parser import HTMLParser
from typing import Any, NamedTuple

from hefesto_dualsense4unix.interface import controle_vivo as cv
from hefesto_dualsense4unix.interface.monta import (CSS_DAS_TIRAS_DE_LUZ, CSS_LUZINHAS,
                                                    REGIAO_DO_CLIQUE_DO_TOUCHPAD, so_o_ponto)
from hefesto_dualsense4unix.interface.desenho_dos_lancadores import (
    CONFIGURAR_ROTULO,
    IDENTIFICAR_ROTULO,
    NOMES_DE_QUEM_SEM_CARTAO,
    _a,
    _e,
)
from hefesto_dualsense4unix.interface.folha_da_casa import ESCALA_DA_LETRA
from hefesto_dualsense4unix.interface.movimento_da_casa import folha_do_giro
from hefesto_dualsense4unix.interface.tokens_do_topo import raiz_do_topo

_PASTA = pathlib.Path(__file__).with_name("experimental")

ROTULO_DA_TIRA = "Experimental"

CSS_DA_VITRINE = (
    ".vit-abre[hidden]{display:none}\n"
    ".vit-abre{height:24px;padding:0 10px;margin:-4px 0 -4px 10px;font-size:var(--letra-1);text-decoration:none;white-space:pre}\n"
    ".vit-cx{width:1040px}\n"
    ".vit-cx .ext-lista{max-height:60vh}\n"
    ".ext-quem{container:ficha / inline-size;font-size:var(--letra-1)}\n"
    ".ext-lista .ext{grid-template-columns:28px minmax(0,1fr) minmax(104px,max-content) 30px 26px}\n"
    ".ext .nj-tog{width:auto;min-width:104px;padding:0 3px}\n"
    ".lf > .lf-imped{flex:0 1 auto;white-space:normal;line-height:1.1;text-align:right}\n"
    "@media (max-height:860px){.lanc-fila{grid-auto-rows:minmax(32px,auto)}}\n"
    ".lf > .lf-nome-2{min-width:max-content}\n"
    ".lf-botoes .btn.mini:not([data-icone]){width:auto;min-width:76px;padding:0 3px}\n"
    "@container ficha (max-width:24em){.ext-sub{gap:4px}}\n"
    "@container ficha (max-width:24em){.ext-lista .ext-faz:not(.ext-espera-sim){display:none}\n"
    "  .ext-lista .ext-faz.ext-espera-sim{white-space:normal;line-height:1.15}}\n")
CSS = ((_PASTA / "experimental.css").read_text(encoding="utf-8") + cv.CSS + CSS_DA_VITRINE
       + folha_do_giro("#mod-janela .mj-gira") + CSS_DAS_TIRAS_DE_LUZ + CSS_LUZINHAS)
SCRIPT = (_PASTA / "comportamento.js").read_text(encoding="utf-8") + cv.JS
_ICONES: dict[str, str] = json.loads((_PASTA / "icones.json").read_text(encoding="utf-8"))

BOTOES = (
    ("identificar-lancador", IDENTIFICAR_ROTULO, "#"),
    ("criar-perfil-para-um-jogo", "Criar perfis", "#escolher-jogo"),
    ("configurar-lancador", CONFIGURAR_ROTULO, "#lanc-conf"),
)


class Fila(NamedTuple):
    chave: str
    nome: str
    jogos: str
    achado: bool
    configurar: str
    virou: str = ""
    fora_do_pino: str = ""
    avulsa: bool = False


LANCADORES = (
    Fila("steam", "Steam", "48 jogos", True, "#lanc-conf"),
    Fila("lutris", "Lutris", "12 jogos", True, "#lanc-conf",
         fora_do_pino='<span class="lf-imped" data-dica="Corrida de Inverno: roda pelo Wine, '
                      'e não pelo Proton">1 fora do Proton fixado</span>'),
    Fila("heroic", "Heroic (Epic · GOG)", "", False, "#lanc-conf"),
    Fila("flatpak", "Flatpak", "", False, "#lanc-conf"),
    Fila("retroarch", "RetroArch", "", False, "#lanc-conf",
         virou="https://github.com/Hefesto-Team/hefesto-mod-retroarch"),
    Fila("outros", "Outros", "", False, "#lanc-conf", avulsa=True,
         fora_do_pino='<span class="lf-imped" style="margin-left:auto" tabindex="0" '
                      f'data-dica="Minha garrafa ({next(iter(NOMES_DE_QUEM_SEM_CARTAO.values()))}): '
                      'roda pelo Wine, e não pelo Proton · '
                      'Jogo do atalho (umu-run): pede outro Proton no próprio atalho">'
                      '2 fora do Proton fixado</span>'),
)

DICA_DOS_OUTROS = "Programas sem cartão próprio que abrem jogos"

FRASE_DO_QUE_VIROU = "Virou extensão:"
DICA_DO_QUE_VIROU = "Para seguir com ele, instale de"


class Extensao(NamedTuple):
    chave: str
    nome: str
    dica: str
    janela: str
    cor: str = "purple"
    versao: str = "0.1.0"
    selo: str = "Oficial"
    ligada: bool = True
    menu: str = ""
    processo: str = ""
    porque: str = ""
    pede: str = ""
    espera: str = ""
    atualizacao: Sequence[str] = ()
    ajustavel: bool = True
    abre_a_configuracao: bool = False
    exige_o_sim: bool = False
    recusa: tuple[str, str] = ("", "")
    barrada: str = ""
    icone: str = ""
    sem_atualizar: str = ""
    movimento: tuple[str, str] = ("", "")


PROCESSO = {"ligando": ("Ligando", "amarelo"), "voltando": ("Voltando", "amarelo"),
            "sem_resposta": ("Não respondeu", "amarelo"),
            "parou": ("Caiu", "laranja"), "recusada": ("Recusada", "laranja"),
            "desligada": ("Desligada", "mudo")}
DICA_DE_TENTAR = "Tenta de novo em 5 min; ou desligue e ligue."
DICA_DE_RECOMECAR = "Desligue e ligue para tentar de novo."
ROTULO_DA_BARRADA = "Barrada"


def dica_de_tentar(processo: str) -> str:
    return {"parou": DICA_DE_TENTAR, "recusada": DICA_DE_RECOMECAR}.get(processo, "")


def dica_da_barrada(total: int, ultima: str, em: float) -> str:
    frase = ultima.strip().rstrip(".")
    hora = time.strftime("%H:%M", time.localtime(em))
    return f"{total} pedidos recusados no último minuto. O último, {hora}: {frase}."
ROTULO_DO_SIM = "Aceitar e ligar"
DICA_DO_SIM = "Lê o aviso e o que a extensão pede antes de ligar"
GESTO_DO_SIM = "ver-o-sim-da-modificacao"
JANELA_DO_SIM = "#aceitar"
ROTULO_DA_ESPERA = "Espera o sim"
ATUALIZACAO_ESPERANDO = "Atualização esperando o seu sim"
ROTULO_DA_PERMISSAO_NOVA = "Ver a permissão nova"


def processo_de(ligada: bool, estado: str) -> str:
    if not ligada:
        return "desligada"
    return "ligando" if estado == "desligada" else (estado if estado in PROCESSO else "")


ROTULO_DO_MOVIMENTO = "Ligar movimento e toque"
EXTENSOES = (
    Extensao("kytyps5", "KytyPS5", "Os jogos do KytyPS5 na fila dos lançadores, com o perfil de cada um",
             "#modificacao", "cyan", abre_a_configuracao=True,
             movimento=(ROTULO_DO_MOVIMENTO, "")),
    Extensao("exemplo", "Minha extensão", "Uma extensão com opções em três grupos",
             "#modificacao"),
    Extensao("contador", "Contador de horas", "A 0.2.0 pede o Hefesto 1.0 ou mais novo.",
             "#modificacao", "green", ajustavel=False,
             sem_atualizar="A 0.2.0 pede o Hefesto 1.0 ou mais novo."),
    Extensao("imersao", "Modo imersão", "O jogo no controle: vibração, gatilhos, luz e som",
             "#modificacao", ligada=False, pede="sim"),
)
PEDIDOS_DO_SIM_DO_DESENHO = (
    "ler:estado", "ler:botoes", "ler:entradas", "ler:movimento", "ler:microfone.nivel",
    "ler:modo.aba", "ler:sistema.som", "rede:nenhuma", "ler:jogo.vibracao", "ler:jogo.gatilho", "ler:jogo.haptica",
    "ler:perfil.jogo", "ler:jogo.som", "ler:jogo.identidade", "ler:jogo.tela", "escrever:luz",
    "escrever:vibracao", "escrever:gatilho", "escrever:haptica", "escrever:som",
    "escrever:leds", "escrever:corpo", "escrever:mira",
)
AVISO_DO_SIM_DO_DESENHO = ("Esta extensão muda a vibração, os gatilhos, a luz e o som de cada "
                           "controle enquanto o jogo roda, e lê a tela do jogo em números.")
GESTO_DA_CONFIGURACAO_DO_LANCADOR = "abrir-a-configuracao-do-lancador"


GLIFOS_DA_EXTENSAO = {
    "pulso": '<path d="M2 12h3l2-6 4 12 4-12 2 6h5"/>',
    "paleta": ('<circle cx="12" cy="12" r="9"/><circle cx="8" cy="10" r="1.2"/>'
               '<circle cx="12" cy="7.5" r="1.2"/><circle cx="16" cy="10" r="1.2"/>'
               '<path d="M12 21a3 3 0 0 1 0-6h3"/>'),
    "controle": ('<rect x="2" y="7" width="20" height="11" rx="5"/>'
                 '<path d="M7 11v3M5.5 12.5h3M15.5 12h.01M18 13.5h.01"/>'),
    "portatil": ('<rect x="6" y="2" width="12" height="20" rx="2"/>'
                 '<rect x="8.5" y="5" width="7" height="6"/><path d="M9 16h2M10 15v2M15 16h.01"/>'),
}


def _icone(chave: str, tamanho: int = 16) -> str:
    return (f'<svg viewBox="0 0 24 24" width="{tamanho}" height="{tamanho}" fill="none" '
            f'stroke="currentColor" stroke-width="1.7" stroke-linecap="round" '
            f'stroke-linejoin="round">{_ICONES.get(chave) or _ICONES["extensao"]}</svg>')


def _glifo(nome: str, tamanho: int = 16) -> str:
    return (f'<svg viewBox="0 0 24 24" width="{tamanho}" height="{tamanho}" fill="none" '
            f'stroke="currentColor" stroke-width="1.7" stroke-linecap="round" '
            f'stroke-linejoin="round" aria-hidden="true">'
            f'{GLIFOS_DA_EXTENSAO.get(nome) or _ICONES["extensao"]}</svg>')


def _engrenagem() -> str:
    return (f'<svg viewBox="0 0 24 24" width="15" height="15" fill="none" '
            f'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
            f'stroke-linejoin="round">{_ICONES["engrenagem"]}</svg>')


def botao_ativo(gesto: str, achado: bool) -> bool:
    return (gesto == "identificar-lancador") != achado


def _botao(gesto: str, rotulo: str, destino: str, chave: str, ativo: bool) -> str:
    icone = _ICONES_DOS_BOTOES.get(gesto)
    if icone is None:
        rosto, extra, classe = rotulo, "", "btn mini"
    else:
        rosto = icone()
        extra = (f' data-icone aria-label="{_a(rotulo)}" '
                 f'data-dica="{_a(_DICAS_DOS_BOTOES[gesto])}"')
        classe = "btn mini"
    if not ativo:
        return f'<span class="{classe} apagado" aria-disabled="true"{extra}>{rosto}</span>'
    if gesto == "identificar-lancador":
        return (f'<button class="{classe}" data-gesto="{gesto}" data-v="{_a(chave)}"{extra}>'
                f'{rosto}</button>')
    return (f'<a class="{classe}" href="{destino}" data-gesto="{gesto}" data-v="{_a(chave)}"{extra}>'
            f'{rosto}</a>')


_DICAS_DOS_BOTOES = {'identificar-lancador': 'Identificar: achar este lançador nesta máquina', 'criar-perfil-para-um-jogo': 'Criar perfis: um perfil para cada jogo escolhido', 'configurar-lancador': 'Configurar: onde ele está, as pastas dos jogos e os perfis'}
_ICONES_DOS_BOTOES = {'configurar-lancador': lambda: _engrenagem()}


def _fila_que_virou_html(fila: Fila) -> str:
    repositorio = fila.virou.rstrip("/").rsplit("/", 1)[-1]
    dica = f"{FRASE_DO_QUE_VIROU} {repositorio}. {DICA_DO_QUE_VIROU} {fila.virou}"
    return f'''          <div class="lf ausente lf-virou" data-lancador="{_a(fila.chave)}">
            <span class="ext-ico lf-ico">{_icone(fila.chave)}</span>
            <span class="lf-nome"><span class="lanc-nome" data-dica="{_a(fila.nome)}">{_e(fila.nome)}</span></span>
            <span class="lanc-jogos" data-dica="{_a(dica)}">{_e(FRASE_DO_QUE_VIROU)} <code>{_e(repositorio)}</code></span>
          </div>'''


def _fila_avulsa_html(fila: Fila) -> str:
    return f'''          <div class="lf ausente" data-lancador="{_a(fila.chave)}">
            <span class="ext-ico lf-ico">{_icone(fila.chave)}</span>
            <span class="lf-nome"><span class="lanc-nome" data-dica="{_a(DICA_DOS_OUTROS)}">{_e(fila.nome)}</span></span>{fila.fora_do_pino}
          </div>'''


def fila_html(fila: Fila) -> str:
    if fila.virou:
        return _fila_que_virou_html(fila)
    if fila.avulsa:
        return _fila_avulsa_html(fila)
    botoes = []
    for gesto, rotulo, destino in BOTOES:
        destino = fila.configurar if gesto == "configurar-lancador" else destino
        ativo = botao_ativo(gesto, fila.achado)
        botoes.append(_botao(gesto, rotulo, destino, fila.chave, ativo))
    contagem = f'<span class="lf-n">{_e(fila.jogos)}</span>' if fila.achado else ""
    fora = fila.fora_do_pino if fila.achado else ""
    nome_cl = "lf-nome lf-nome-2" if fila.achado else "lf-nome"
    vazio = "" if fila.achado else '\n            <span class="lanc-jogos"></span>'
    classe = "lf" if fila.achado else "lf ausente"
    return f'''          <div class="{classe}" data-lancador="{_a(fila.chave)}">
            <span class="ext-ico lf-ico">{_icone(fila.chave)}</span>
            <span class="{nome_cl}"><span class="lanc-nome">{_e(fila.nome)}</span>{contagem}</span>{vazio}{fora}
            <span class="lf-botoes">{"".join(botoes)}</span>
          </div>'''


def _chave_html(ext: Extensao) -> str:
    palavra, cor = PROCESSO.get(ext.processo, ("", "")) if ext.ligada else ("", "")
    gesto_, quando = "ligar-modificacao", ""
    if not ext.ligada and ext.pede:
        classe, texto, dica = "nj-tog pede", ROTULO_DO_SIM, DICA_DO_SIM
        gesto_, quando = GESTO_DO_SIM, "sim"
    elif not ext.ligada and ext.espera:
        classe, texto, dica = "nj-tog", ROTULO_DA_ESPERA, DICA_DO_SIM
        gesto_, quando = GESTO_DO_SIM, "sim"
    elif not ext.ligada and ext.exige_o_sim:
        classe, texto, dica = "nj-tog", "Desligada", DICA_DO_SIM
        gesto_, quando = GESTO_DO_SIM, "sim"
    elif not ext.ligada:
        classe, texto, dica = "nj-tog", "Desligada", "Liga ou desliga"
    elif palavra:
        classe, texto = f"nj-tog ligado {cor}", palavra
        dica = " ".join(x for x in (ext.porque, dica_de_tentar(ext.processo))
                        if x) or "Liga ou desliga"
    elif ext.barrada:
        classe, texto, dica = "nj-tog ligado aviso", ROTULO_DA_BARRADA, ext.barrada
    else:
        classe, texto, dica = "nj-tog ligado", "Ligada", "Liga ou desliga"
    marca = f'<span class="pino"></span><span class="txt">{texto}</span>'
    if quando == "sim":
        return (f'<a class="{classe}" href="{JANELA_DO_SIM}" data-gesto="{gesto_}" '
                f'data-v="{_a(ext.chave)}" data-dica="{_a(dica)}">{marca}</a>')
    return (f'<span class="{classe}" data-gesto="{gesto_}" data-v="{_a(ext.chave)}" '
            f'data-dica="{_a(dica)}">{marca}</span>')


_SVG = ('<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" '
        'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{}</svg>')
GRUPOS_DO_SIM = (
    ("controle", "Lê do controle", '<rect x="7" y="3" width="10" height="18" rx="5"/><path d="M12 7v3"/>'),
    ("jogo", "Lê do jogo", '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>'),
    ("computador", "Lê do computador", '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>'),
    ("muda", "Muda no controle", '<path d="M3 12h3l3-7 6 14 3-7h3"/>'),
    ("rede", "Rede", '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>'),
    ("outras", "Outras", '<circle cx="12" cy="12" r="9"/><path d="M12 8v5M12 16v.5"/>'),
)
AVISO_DO_SIM_SVG = '<path d="M12 3 2 21h20z"/><path d="M12 10v5M12 18v.5"/>'
ROTULO_DE_CANCELAR = "Cancelar"
GRUPO_DA_LEITURA: dict[str, str] = {
    "estado": "controle", "botoes": "controle", "entradas": "controle", "movimento": "controle",
    "luz": "controle", "bateria": "controle", "acessorios.gesto": "controle",
    "conexao": "controle",
    "microfone.nivel": "controle", "modo.aba": "controle", "sistema.som": "computador",
    "jogo.vibracao": "jogo", "jogo.gatilho": "jogo", "jogo.haptica": "jogo", "perfil.jogo": "jogo",
    "jogo.acessorio": "jogo", "jogo.som": "jogo", "jogo.identidade": "jogo", "jogo.memoria": "jogo",
    "jogo.tela": "jogo", "jogo.estilo": "jogo",
}


def grupo_do_sim(pedido: str) -> str:
    if pedido.startswith("rede:"):
        return "rede"
    if pedido.startswith("escrever:"):
        return "muda"
    if pedido.startswith("ler:"):
        topico = pedido.removeprefix("ler:")
        if topico not in GRUPO_DA_LEITURA:
            raise KeyError(f"a folha do «sim» não sabe em que cartão mora «{pedido}»: "
                           "declare-o em GRUPO_DA_LEITURA")
        return GRUPO_DA_LEITURA[topico]
    return "outras"


def sim_miolo_html(nome: str, aviso: str, pedidos: Sequence[tuple[str, str]], mod: str) -> str:
    por_grupo: dict[str, list[str]] = {g[0]: [] for g in GRUPOS_DO_SIM}
    for pedido, frase in pedidos:
        por_grupo[grupo_do_sim(pedido)].append(frase)
    cartoes = [(len(por_grupo[chave]) + 1,
                f'<div class="ac-card"><div class="ac-topo"><span class="ac-tit sim-tit">'
                f'{_SVG.format(glifo)}{_e(rotulo)}</span><span class="ac-sub">{len(por_grupo[chave])}'
                f'</span></div><ul class="sim-lista">'
                f'{"".join(f"<li>{_e(f)}</li>" for f in por_grupo[chave])}</ul></div>')
               for chave, rotulo, glifo in GRUPOS_DO_SIM if por_grupo[chave]]
    colunas, alturas = ["", "", ""], [0, 0, 0]
    for i, (altura, cartao) in enumerate(cartoes):
        coluna = i if i < 3 else alturas.index(min(alturas))
        colunas[coluna] += cartao
        alturas[coluna] += altura
    grade = "".join(f'<div class="sim-col">{c}</div>' for c in colunas if c)
    topo = (f'<div class="sim-atencao">{_SVG.format(AVISO_DO_SIM_SVG)}<span>{_e(aviso)}</span></div>'
            if aviso else "")
    return f'''    <div class="tn-topo">
      <span class="tn-tit">{ROTULO_DO_SIM} · {_e(nome)}</span>
      <a class="tn-x" href="#" data-dica="Fechar">\u00d7</a>
    </div>
    <div class="tn-corpo">{topo}<div class="sim-grade">{grade}</div></div>
    <div class="tn-rod">
      <a class="btn" href="#">{ROTULO_DE_CANCELAR}</a>
      <a class="btn roxo" href="#" data-gesto="ligar-modificacao" data-v="{_a(mod)}">{ROTULO_DO_SIM}</a>
    </div>'''


def diario_miolo_html(nome: str, linhas: Sequence[tuple[str, str]]) -> str:
    corpo = "".join(
        f'\n      <div class="lc-linha"><span><code>{_e(hora)}</code></span>'
        f'<span class="lc-val">{_e(texto)}</span></div>' for hora, texto in linhas)
    return f'''    <div class="tn-topo">
      <span class="tn-tit">{ROTULO_DO_DIARIO} \u00b7 {_e(nome)}</span>
      <a class="tn-x" href="#" data-dica="Fechar">\u00d7</a>
    </div>
    <div class="tn-corpo">{corpo}
    </div>
    <div class="tn-rod">
      <a class="btn" href="#">Fechar</a>
    </div>'''


SELO_DA_ORIGEM = {"oficial": "Oficial", "comunidade": "Comunidade", "local": "Local"}
ROTULO_DO_DIARIO = "Diário"
ACOES_DO_MENU = (("atualizar", "Atualizar"), ("permissoes", "Ver permissões"),
                 ("diario", ROTULO_DO_DIARIO), ("remover", "Remover"))
JANELA_DO_DIARIO = "#diario"
ID_DA_JANELA_DO_DIARIO = "dia-janela"

ROTULO_DA_CONFIRMACAO = "Confirmar remoção"
ACAO_DA_CONFIRMACAO = "confirmar-remocao"
ACAO_DE_FECHAR = "fechar"
ACAO_DO_MOVIMENTO = "movimento"
ROTULO_DO_DESFAZER_MOVIMENTO = "Desfazer movimento e toque"
DICA_DO_EMULADOR_ABERTO = "Feche o {} antes"
ONDE_DA_CONF = "conf"


def menu_html(chave: str, permissoes: Sequence[str] | None = None, *, remover: bool = False,
              fecha: bool = False, apagado: bool = False, sem_atualizar: str = "",
              movimento: tuple[str, str] = ("", "")) -> str:
    if apagado:
        return "".join(f'<span class="btn mini apagado" aria-disabled="true">{rotulo}</span>'
                       for _acao, rotulo in ACOES_DO_MENU)
    botoes = []
    onde = f' data-onde="{ONDE_DA_CONF}"' if fecha else ""
    if remover:
        alvo = f'data-gesto="mais-da-modificacao" data-v="{_a(chave)}:{ACAO_DA_CONFIRMACAO}"{onde}'
        botoes.append(f'<a class="btn mini" href="#" {alvo}>{ROTULO_DA_CONFIRMACAO}</a>' if fecha
                      else f'<button class="btn mini" {alvo}>{ROTULO_DA_CONFIRMACAO}</button>')
    for acao, rotulo in ACOES_DO_MENU:
        alvo = f'data-gesto="mais-da-modificacao" data-v="{_a(chave)}:{acao}"{onde}'
        if acao == "atualizar" and sem_atualizar:
            botoes.append(f'<span class="btn mini apagado" aria-disabled="true" '
                          f'data-dica="{_a(sem_atualizar)}">{rotulo}</span>')
        elif acao == "diario":
            botoes.append(f'<a class="btn mini" href="{JANELA_DO_DIARIO}" {alvo}>{rotulo}</a>')
        else:
            botoes.append(f'<button class="btn mini" {alvo}>{rotulo}</button>')
        if acao == "atualizar" and movimento[0]:
            botoes.append(_item_do_movimento(alvo.replace(f":{acao}\"", f":{ACAO_DO_MOVIMENTO}\""),
                                             *movimento))
    if permissoes is None:
        return "".join(botoes)
    itens = "".join(f"<span>{_e(x)}</span>" for x in permissoes) or "<span>Nenhuma permissão.</span>"
    return f'{"".join(botoes)}<span class="ext-perm">{itens}</span>'


def _fecho_do_menu(chave: str, onde: str = "") -> str:
    return f'data-fecha="{_a(chave)}:{ACAO_DE_FECHAR}"' + (f' data-onde="{onde}"' if onde else "")


def _item_do_movimento(alvo: str, rotulo: str, dica: str) -> str:
    if dica:
        return (f'<span class="btn mini apagado" aria-disabled="true" data-dica="{_a(dica)}">'
                f"{_e(rotulo)}</span>")
    return f'<button class="btn mini" {alvo}>{_e(rotulo)}</button>'


def _selo_da_extensao(ext: Extensao) -> str:
    origem = next((k for k, v in SELO_DA_ORIGEM.items() if v == ext.selo), "oficial")
    return f'<span class="lanc-selo {origem}">{ext.selo}</span>'


def _recusa_da_extensao(ext: Extensao) -> str:
    palavra, frase = ext.recusa
    if not frase:
        return ""
    return f'<span class="tm-recusa" tabindex="0" data-dica="{_a(frase)}">{_e(palavra)}</span>'


def _o_que_a_extensao_faz(ext: Extensao) -> str:
    if ext.ligada or not ext.atualizacao:
        return f'<span class="ext-faz" data-dica="{_a(ext.dica)}">{_e(ext.dica)}</span>'
    return (f'<span class="ext-faz ext-espera-sim"><span data-dica="{_a(" ".join(ext.atualizacao))}">'
            f'{ATUALIZACAO_ESPERANDO}</span><button class="btn mini ext-ver-sim" '
            f'data-gesto="mais-da-modificacao" data-v="{_a(ext.chave)}:permissoes">'
            f"{ROTULO_DA_PERMISSAO_NOVA}</button></span>")


def espera_o_sim_html(frases: Sequence[str]) -> str:
    if not frases:
        return ""
    itens = "".join(f"<span>{_e(x)}</span>" for x in frases)
    return (f'<div class="ja-espera-sim"><span>{ATUALIZACAO_ESPERANDO}</span><details>'
            f"<summary>{ROTULO_DA_PERMISSAO_NOVA}</summary>"
            f'<span class="ja-es-lista">{itens}</span></details></div>')


def _engrenagem_da_extensao(ext: Extensao) -> str:
    if not ext.ajustavel and not ext.abre_a_configuracao:
        return "<span></span>"
    if ext.abre_a_configuracao:
        return (f'<a class="ext-conf" href="#" data-gesto="{GESTO_DA_CONFIGURACAO_DO_LANCADOR}" '
                f'data-v="{_a(ext.chave)}" data-dica="Abrir a configuração do {_a(ext.nome)}">'
                f"{_engrenagem()}</a>")
    return (f'<a class="ext-conf" href="{_a(ext.janela)}" data-gesto="configurar-modificacao" '
            f'data-v="{_a(ext.chave)}" data-dica="Configurações: {_a(ext.nome)}">'
            f"{_engrenagem()}</a>")


def extensao_html(ext: Extensao) -> str:
    menu = (f'\n            <div class="ext-menu ext-pop aberto" data-menu="{_a(ext.chave)}" '
            f'{_fecho_do_menu(ext.chave)}>{ext.menu}</div>' if ext.menu else "")
    return f'''          <div class="ext" data-modificacao="{_a(ext.chave)}">
            <span class="ext-ico" style="color:var(--{ext.cor})">{_glifo(ext.icone) if ext.icone else _icone(ext.chave)}</span>
            <div class="ext-quem" data-dica="{_a(ext.nome)}">
              <span class="ext-sub"><span class="ext-nome">{_e(ext.nome)}</span>{_selo_da_extensao(ext)}<span class="ext-ver">{_e(ext.versao)}</span>{_recusa_da_extensao(ext)}</span>
              {_o_que_a_extensao_faz(ext)}
            </div>
            {_chave_html(ext)}
            {_engrenagem_da_extensao(ext)}
            <button class="ext-mais" data-gesto="mais-da-modificacao" data-v="{_a(ext.chave)}" data-dica="Atualizar, ver as permissões, o diário ou remover">⋮</button>{menu}
          </div>'''


VAZIA = "Nenhuma extensão instalada. Instale uma de um endereço, logo abaixo."


def extensoes_html(exts: Sequence[Extensao] = EXTENSOES) -> str:
    if not exts:
        return f'          <div class="ext-vazia">{VAZIA}</div>'
    return "\n".join(extensao_html(e) for e in exts)


def conta_das_extensoes(n: int) -> str:
    return "Nenhuma instalada" if n == 0 else f"{n} instalada" + ("" if n == 1 else "s")


class Vitrinado(NamedTuple):
    chave: str
    nome: str
    versao: str
    toca: str
    icone: str = "tomada"
    cor: str = "purple"
    selo: str = "Oficial"


GESTO_DA_VITRINE = "instalar-da-vitrine"
DICA_DO_SELO_DA_VITRINE = "Assinada pela equipe do Hefesto"
DICA_DA_VITRINE = "As extensões que existem, do catálogo assinado"
DICA_DO_INSTALAR_DA_VITRINE = "Instala com um clique"
ROTULO_DA_VITRINE = "Vitrine"
CAMPO_DA_CONTA_DA_VITRINE = "vit-conta"
ID_DA_LISTA_DA_VITRINE = "vitrine-lista"
ANCORA_DA_VITRINE = "vitrine"
FRASE_DO_QUE_TOCA = "Toca:"

VITRINE = (
    Vitrinado("imersao", "Modo imersão", "0.5.6", "vibração, gatilhos e luz", "pulso", "pink"),
    Vitrinado("gerenciador-de-tema", "Gerenciador de tema", "0.3.1", "as cores da janela",
              "paleta", "purple"),
    Vitrinado("dolphin", "Dolphin", "0.2.0", "a fila dos lançadores", "controle", "cyan"),
    Vitrinado("mgba", "mGBA", "0.2.0", "a fila dos lançadores", "portatil", "green"),
)


def conta_da_vitrine(n: int) -> str:
    return f"{n} para instalar"


def _selo_do_vitrinado(v: Vitrinado) -> str:
    origem = next((k for k, x in SELO_DA_ORIGEM.items() if x == v.selo), "comunidade")
    dica = f' data-dica="{DICA_DO_SELO_DA_VITRINE}"' if origem == "oficial" else ""
    return f'<span class="lanc-selo {origem}"{dica}>{v.selo}</span>'


def vitrinado_html(v: Vitrinado) -> str:
    foto = ("width:64px;height:36px;border-radius:6px;border:1px solid var(--border-sutil);"
            "background:var(--app-bg);display:flex;align-items:center;justify-content:center;"
            f"color:var(--{v.cor})")
    return (f'<div class="ext" data-vitrine="{_a(v.chave)}" '
            f'style="grid-template-columns:28px 64px minmax(0,1fr) 92px">'
            f'<span class="ext-ico" style="color:var(--{v.cor})">{_glifo(v.icone)}</span>'
            f'<span class="ext-foto" role="img" aria-label="Foto: {_a(v.nome)}" '
            f'style="{foto}">{_glifo(v.icone, 20)}</span>'
            f'<div class="ext-quem"><span class="ext-sub"><span class="ext-nome" '
            f'data-dica="{_a(v.nome)}">{_e(v.nome)}</span>'
            f'{_selo_do_vitrinado(v)}<span class="ext-ver">{_e(v.versao)}</span></span>'
            f'<span class="ext-faz">{FRASE_DO_QUE_TOCA} {_e(v.toca)}</span></div>'
            f'<button class="btn roxo" data-gesto="{GESTO_DA_VITRINE}" data-v="{_a(v.chave)}" '
            f'data-dica="{DICA_DO_INSTALAR_DA_VITRINE}" style="height:30px">Instalar</button></div>')


def vitrine_html(itens: Sequence[Vitrinado] = VITRINE) -> str:
    return "".join(vitrinado_html(v) for v in itens)


def fila_com_novo_html(filas: Sequence[Fila] = LANCADORES) -> str:
    linhas = "\n".join(fila_html(f) for f in filas)
    return f'''{linhas}
          <a class="lf lf-novo" href="#novo-lancador" data-gesto="adicionar-lancador" data-dica="Um programa desta máquina ou um pacote de extensão">
            <span class="ext-ico lf-ico"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M12 5.5v13M5.5 12h13"/></svg></span>
            <span class="lanc-nome">Adicionar um lançador</span>
          </a>'''


RECUSA_DO_INSTALAR = "Não instalou"
RECUSA_DO_LIGAR = "Não ligou"
RECUSA_DO_ATUALIZAR = "Não atualizou"


def instalar_html(endereco: str = "", recusa: str = "") -> str:
    valor = f' value="{_a(endereco)}"' if recusa and endereco else ""
    marca = (f'\n          <span class="tm-recusa" tabindex="0" data-dica="{_a(recusa)}">'
             f'{RECUSA_DO_INSTALAR}</span>' if recusa else "")
    return f'''
          <span class="ext-inst-rot">Instalar de um endereço</span>
          <input type="text" data-linha="mod-endereco"{valor} placeholder="https://github.com/…">{marca}
          <a class="btn" href="#" data-gesto="escolher-arquivo-da-modificacao" data-hef-forma="ext-instalar">Escolher a pasta…</a>
          <button class="btn roxo" data-gesto="instalar-modificacao" data-hef-forma="ext-instalar">Instalar</button>
        '''


def janela_da_vitrine() -> str:
    return f'''    <div class="tela-nova" id="{ANCORA_DA_VITRINE}">
      <div class="tn-cx vit-cx" role="dialog" aria-modal="true" aria-label="{ROTULO_DA_VITRINE}">
        <div class="tn-topo">
          <span class="tn-tit" data-dica="{DICA_DA_VITRINE}">{ROTULO_DA_VITRINE}</span>
          <a class="tn-x" href="#" data-dica="Fechar">\u00d7</a>
        </div>
        <div class="tn-corpo">
          <div class="ext-lista" id="{ID_DA_LISTA_DA_VITRINE}">{vitrine_html()}</div>
        </div>
      </div>
    </div>'''


def miolo() -> str:
    return f'''
    <div class="quadro">
      <input class="abre" type="checkbox" id="cx7-1" checked>
      <div class="quadro-topo">
        <label class="quadro-titulo" for="cx7-1">Extensões</label>
        <span class="conta" data-campo="mod-conta">{conta_das_extensoes(len(EXTENSOES))}</span>
        <a class="btn vit-abre" href="#{ANCORA_DA_VITRINE}" data-dica="{DICA_DA_VITRINE}">{ROTULO_DA_VITRINE} · <span data-campo="{CAMPO_DA_CONTA_DA_VITRINE}">{conta_da_vitrine(len(VITRINE))}</span></a>
      </div>
      <div class="quadro-corpo">
        <div class="ext-lista">
{extensoes_html()}
        </div>
        <div class="ext-instalar ext-instalar-pe" id="ext-instalar">{instalar_html()}</div>
      </div>
    </div>

{janela_da_vitrine()}

    <div class="quadro estica">
      <input class="abre" type="checkbox" id="cx7-2" checked>
      <div class="quadro-topo">
        <label class="quadro-titulo" for="cx7-2" data-dica="O perfil casa pelo processo e pela janela do jogo">Lançadores</label>
      </div>
      <div class="quadro-corpo">
        <div class="lanc-fila">
{fila_com_novo_html()}
        </div>
      </div>
    </div>
'''


class OpcaoDaJanela(NamedTuple):
    mod: str
    id: str
    rotulo: str
    tipo: str
    valor: str | bool | float | Sequence[str] | Mapping[str, Any]
    escolhas: tuple[str, ...] = ()
    grupo: str = ""
    minimo: float = 0
    maximo: float = 0
    passo: float = 1
    jogos: tuple[tuple[str, str], ...] = ()
    nota: str = ""
    formas: tuple[tuple[str, tuple[tuple[float, float], ...]], ...] = ()
    botoes: tuple[str, ...] = ()
    modo: str = ""
    dica: str = ""
    unidade: str = ""
    zero: str = ""
    degraus: int = 0
    pede: str = ""
    cartao: str = ""
    canal: str = ""
    marca: str = ""
    leitura: Mapping[str, Any] | None = None
    desligada: str = ""
    do_jogo: str = ""
    no_padrao: str = ""
    acoes: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = ()
    outra_tecla: bool = False
    conjunto: str = ""
    da_chave: str = ""
    mao: str = ""
    entradas: tuple[str, ...] = ()
    entradas_juntas: bool = False
    forma: str = ""
    mudados: tuple[str, ...] = ()
    esperando: str = ""
    so_o_longo: tuple[str, ...] = ()
    sem_atalho: str = ""
    so_os_marcados: bool = False
    preparando: bool = False
    em_cena: str = ""
    jogo_da_janela: str = ""
    mostrados: tuple[tuple[str, str], ...] = ()
    candidatos: tuple[tuple[str, str], ...] = ()
    teto: str = ""
    nunca_acima: str = ""
    nunca_abaixo: str = ""
    mostra_o_maximo: bool = False
    vista: str = ""
    escolhido: str = ""
    plastico: str = ""
    partes: tuple[tuple[str, str], ...] = ()
    ritmos: tuple[tuple[str, tuple[tuple[str, float], ...]], ...] = ()
    movidas: tuple[OpcaoDaJanela, ...] = ()
    lugar: str = ""
    fora_de_uso: bool = False


GESTO_AO_PADRAO = "opcao-ao-padrao"
TODO_JOGO = "Todo jogo"
PALAVRA_DO_ABERTO = "· aberto"
VOLTAR_AO_PADRAO = "Voltar ao padrão"


def titulo_da_extensao_html(nome: str, jogo: str) -> str:
    return (f'<span class="tn-tit">{_e(nome)}<span class="mj-do-jogo"> · '
            f'{_e(jogo or TODO_JOGO)}</span></span>')


def _selo_do_jogo(o: OpcaoDaJanela) -> str:
    return (f'<span class="lanc-selo comunidade" '
            f'data-dica="Vale só no {_a(o.do_jogo)}; nos outros, {_a(o.no_padrao)}">'
            f'{_e(o.do_jogo)}</span>'
            f'<button type="button" class="ext-mais" data-gesto="{GESTO_AO_PADRAO}" '
            f'data-v="{_a(o.mod)}:{_a(o.id)}" aria-label="{VOLTAR_AO_PADRAO}" '
            f'data-dica="{VOLTAR_AO_PADRAO}: {_a(o.no_padrao)}">↺</button>')


_ROTULO_COM_SELO = ('<div class="ky-rot" style="display:flex;flex-direction:row;'
                    'align-items:center;justify-content:flex-start;gap:8px">')


GESTO_DA_OPCAO = "guardar-opcao-da-modificacao"
GESTO_DA_MEMORIA = "memoria-do-jogo-da-modificacao"
GESTO_DO_NATIVO = "nativo-do-jogo-da-modificacao"
GESTO_DO_CSS = "editar-o-css-da-modificacao"
ROTULO_DO_CSS = "Editar"
GESTO_DE_IMPORTAR = "importar-na-modificacao"
GESTO_DE_TIRAR = "tirar-da-modificacao"
ROTULO_DE_IMPORTAR = "Importar"
ROTULO_DE_TROCAR = "Trocar"
ROTULO_DE_TIRAR = "Tirar"
ROTULO_DE_FORA_DE_USO = "Fora de uso"
ICONE_DO_ARQUIVO = {
    GESTO_DE_IMPORTAR: '<path d="M2 4.5h4l1.5 1.5H14v7H2z"/>',
    GESTO_DE_TIRAR: '<path d="M4 4l8 8M12 4l-8 8"/>',
}


OPCOES_DO_DESENHO = (
    OpcaoDaJanela("exemplo", "quando", "Quando", "escolha", "Os jogos que eu escolher",
                  ("Os jogos que eu escolher", "Qualquer jogo", "Só quando eu ligar"), "Geral"),
    OpcaoDaJanela("exemplo", "avisar", "Avisar quando sair versão nova", "ligado", False, (), "Geral"),
    OpcaoDaJanela("exemplo", "brilho", "Brilho da luz", "deslizante", "70", (), "Luz e vibração",
                  0, 100, 5),
    OpcaoDaJanela("exemplo", "forca", "Força", "deslizante", "33", (), "Luz e vibração",
                  0, 100, 1, degraus=20),
    OpcaoDaJanela("exemplo", "vibracao", "Vibração dos jogos", "escolha", "Como o jogo pede",
                  ("Como o jogo pede", "Mais fraca", "Mais forte"), "Luz e vibração"),
    OpcaoDaJanela("exemplo", "espera", "Espera, em segundos", "numero", "3", (), "Avançado"),
    OpcaoDaJanela("exemplo", "avisar-por", "Avisar por", "escolha", "A barra de luz",
                  ("A barra de luz", "O som", "Os dois"), "Avançado"),
    OpcaoDaJanela("exemplo", "css", "Usar o meu CSS", "css", False, (), "Avançado",
                  nota="Linha 2: url()"),
)

FORMAS_DO_DESENHO = (
    ("Toque", ((1.0, 0.3),)),
    ("Duplo", ((1.0, 0.15), (0.0, 0.15), (1.0, 0.15))),
    ("Pulso", ((1.0, 0.1), (0.7, 0.1), (0.4, 0.1))),
    ("Onda", ((0.3, 0.2), (0.6, 0.2), (1.0, 0.3), (0.6, 0.2), (0.3, 0.2))),
    ("Nada", ()),
)
BOTOES_DO_DESENHO = ("cross", "circle", "square", "triangle", "l1", "r1", "l2", "r2",
                     "dpad_up", "dpad_down", "touchpad_left_press", "touchpad_right_press")
PREFIXO_DA_ENTRADA = "entrada_"
GLIFO_DA_ENTRADA = {"l2": "l2", "r2": "r2", "analogico_esquerdo": "stick_l",
                    "analogico_direito": "stick_r", "touchpad": "touchpad",
                    "sacudir": "giroscopio", "inclinar": "acelerometro"}
OPCOES_DO_DESENHO_C = (
    OpcaoDaJanela("exemplo", "controle", "Controle", "ligado", False, (), "Controle",
                  desligada="Toques desligados"),
    OpcaoDaJanela("exemplo", "toques", "Toque de cada botão", "por_botao",
                  {"cross": "Toque", "circle": "Duplo", "square": "Pulso", "triangle": "Onda",
                   "touchpad_right_press": "Nada"}, (), "Controle",
                  formas=FORMAS_DO_DESENHO, botoes=BOTOES_DO_DESENHO),
    OpcaoDaJanela("exemplo", "forca-dos-toques", "Força", "deslizante", "100", (), "Controle",
                  0, 100, 5, degraus=20),
    OpcaoDaJanela("exemplo", "endereco", "Endereço do aparelho na rede", "endereco", "", (),
                  "Conexão"),
    *OPCOES_DO_DESENHO,
)
AGORA_DO_DESENHO = ("conexoes", "aparelhos")
ESTADO_DO_DESENHO: dict[str, Any] = {
    "ligado": True,
    "conexoes": [
        {"id": "usb", "tipo": "Adaptador", "transporte": "usb", "estado": "ligado"},
        {"id": "bt", "tipo": "Bluetooth", "transporte": "bluetooth", "estado": "desligado"},
        {"id": "rede", "tipo": "Telefone", "transporte": "rede", "estado": "procurando",
         "motivo": "Esperando o app na rede"},
    ],
    "aparelhos": [
        {"nome": "Aparelho 1", "estado": "ligado", "bateria": 80, "forca": 0.7},
        {"nome": "Aparelho 2", "estado": "ligado", "bateria": 45, "forca": 0.3},
    ],
}


def _chave_da_memoria(o: OpcaoDaJanela) -> str:
    if o.pede:
        classe, texto, dica = "nj-tog pede", ROTULO_DO_SIM, f' data-dica="{_a(o.pede)}"'
    else:
        classe, texto, dica = ("nj-tog ligado", "Ligado", "") if o.valor else ("nj-tog", "Desligado", "")
    return (f'<span class="{classe}" data-gesto="{GESTO_DA_MEMORIA}" data-v="{_a(o.mod)}"{dica}>'
            f'<span class="pino"></span><span class="txt">{texto}</span></span>')


def pedido_da_chave(ligada: bool) -> str:
    return f' data-ligado="{"0" if ligada else "1"}"'


TRILHAS_DOS_SELOS = (("jogo", "Jogo", "nativo"), ("memoria", "Memória", "memoria"),
                     ("universal", "Universal", ""))
PALAVRA_DA_TRILHA = {"agindo": "Agindo", "desligada": "Desligada", "em_espera": "Em espera"}
DESLIGADO_DO_SELO = {"jogo": "Desligado", "memoria": "Desligada", "universal": "Desligado"}
GESTO_DO_SELO = {"nativo": GESTO_DO_NATIVO, "memoria": GESTO_DA_MEMORIA}
LUGAR_DO_TOPO = "topo"


def trilhas_do_estado(estado: Mapping[str, Any] | None) -> dict[str, str] | None:
    trilhas = estado.get("trilhas") if estado and estado.get("ligado") is True else None
    if not isinstance(trilhas, Mapping) or set(trilhas) != {t for t, _r, _c in TRILHAS_DOS_SELOS} \
            or any(v not in PALAVRA_DA_TRILHA for v in trilhas.values()):
        return None
    return {str(t): str(v) for t, v in trilhas.items()}


def _trilhas_guardadas(chaves: Mapping[str, OpcaoDaJanela],
                       nativo_no_padrao: bool) -> dict[str, str]:
    return {t: ("em_espera" if not tipo or (tipo in chaves and chaves[tipo].valor is True)
                or (tipo == "nativo" and tipo not in chaves and nativo_no_padrao)
                else "desligada") for t, _r, tipo in TRILHAS_DOS_SELOS}


def _selo_html(trilha: str, rotulo: str, estado: str, chave: OpcaoDaJanela | None,
               dica: str) -> str:
    classe = " agindo" if estado == "agindo" else ""
    palavra = DESLIGADO_DO_SELO[trilha] if estado == "desligada" else PALAVRA_DA_TRILHA[estado]
    if chave is not None and chave.pede:
        classe, palavra, dica = f"{classe} pede", ROTULO_DO_SIM, chave.pede
    dica = dica or (chave.dica if chave is not None else "")
    atributo = f' data-dica="{_a(dica)}"' if dica else ""
    corpo = f'<span class="p"></span>{_e(rotulo)}<span class="mj-selo-diz">{_e(palavra)}</span>'
    if chave is None:
        return (f'<span class="modo-auto mj-selo sem-chave{classe}" data-trilha="{trilha}"'
                f'{atributo}>{corpo}</span>')
    return (f'<button class="modo-auto mj-selo{classe}" type="button" data-trilha="{trilha}" '
            f'data-gesto="{GESTO_DO_SELO[chave.tipo]}" data-v="{_a(chave.mod)}" '
            f'aria-pressed="{str(chave.valor is True).lower()}"{atributo}>{corpo}</button>')


def faixa_dos_selos_html(opcoes: Sequence[OpcaoDaJanela], estado: Mapping[str, Any] | None, *,
                         selos: bool, fora_de_cena: bool, nativo_no_padrao: bool = False) -> str:
    chaves = {o.tipo: o for o in opcoes if o.tipo in GESTO_DO_SELO}
    vivas = None if fora_de_cena else trilhas_do_estado(estado)
    situacao = (estado or {}).get("situacao") if vivas else None
    calado = str(situacao.get("frase") or "") if isinstance(situacao, Mapping) \
        and situacao.get("estado") == "calado" else None
    trilhas = vivas or _trilhas_guardadas(chaves, nativo_no_padrao)
    pilulas = ""
    for t, rotulo, tipo in TRILHAS_DOS_SELOS if selos else ():
        agindo = trilhas[t] == "agindo"
        pilulas += _selo_html(t, rotulo, "em_espera" if agindo and calado is not None
                              else trilhas[t], chaves.get(tipo) if tipo else None,
                              (calado or "") if agindo else "")
    topo = next((o for o in opcoes if o.lugar == LUGAR_DO_TOPO), None)
    medida = ""
    if topo is not None:
        dica = f' data-dica="{_a(topo.dica)}"' if topo.dica else ""
        medida = (f'<div class="mj-selo-topo"{dica}><span class="mj-selo-rot">{_e(topo.rotulo)}'
                  f"</span>{_controle_da_opcao(topo)}</div>")
    if not (pilulas or medida):
        return ""
    return f'<div class="mj-selos" id="mod-selos">{pilulas}{medida}</div>'


def com_os_selos(estado: Mapping[str, Any] | None, selos: bool) -> bool:
    return selos or trilhas_do_estado(estado) is not None


def fora_da_barra(opcoes: Sequence[OpcaoDaJanela], selos: bool) -> list[OpcaoDaJanela]:
    return [o for o in opcoes if o.tipo != "nativo" and o.lugar != LUGAR_DO_TOPO
            and not (selos and o.tipo == "memoria")]


def _controle_da_opcao(o: OpcaoDaJanela) -> str:
    if o.preparando:
        return (f'<span class="mj-preparo" role="status" aria-label="{EM_CURSO}">{GIRATORIO}</span>'
                + _controle_da_opcao(o._replace(preparando=False)))
    alvo = f'data-gesto="guardar-opcao-da-modificacao" data-v="{_a(o.mod)}:{_a(o.id)}"'
    if o.tipo == "memoria":
        return _chave_da_memoria(o)
    if o.tipo == "escolha" and o.forma == FORMA_DE_CHIPS:
        return _chips_da_escolha(o)
    if o.tipo == "escolha":
        itens = "".join(
            f'<option value="{_a(e)}"{" selected" if e == o.valor else ""}>{_e(e)}</option>'
            for e in o.escolhas)
        return f'<select class="ext-sel" {alvo} aria-label="{_a(o.rotulo)}">{itens}</select>'
    if o.tipo in ("ligado", "css"):
        classe, texto = ("nj-tog ligado", "Ligado") if o.valor else ("nj-tog", "Desligado")
        chave = (f'<span class="{classe}" {alvo}{pedido_da_chave(bool(o.valor))}>'
                 f'<span class="pino"></span>'
                 f'<span class="txt">{texto}</span></span>')
        if o.tipo == "ligado":
            return chave
        importar = _botao_de_importar(o, ROTULO_DE_IMPORTAR)
        editar = (f'<button class="btn mini" data-gesto="{GESTO_DO_CSS}" '
                  f'data-v="{_a(o.mod)}:{_a(o.id)}">{ROTULO_DO_CSS}</button>')
        return f"{importar}{editar}{chave}"
    if o.tipo == "importar":
        return _controle_de_importar(o)
    if o.tipo == "cor":
        from hefesto_dualsense4unix.mods.manifesto import COR_DO_JOGADOR

        valor = cor_do_jogador_na_amostra() if o.valor == COR_DO_JOGADOR else o.valor
        return (f'<input class="ext-cor-in" type="color" {alvo} '
                f'value="{_a(valor)}" aria-label="{_a(o.rotulo)}">')
    if o.tipo == "deslizante":
        return _deslizante_da_opcao(o, alvo)
    if o.tipo == "jogos":
        return _jogos_marcados(o) if o.so_os_marcados else _jogos_da_opcao(o)
    if o.tipo == "atalho":
        return _controle_do_atalho(o)
    if o.tipo == "por_botao":
        return _por_botao_da_opcao(o)
    if o.tipo == "endereco":
        return (f'<input class="ext-end" type="text" inputmode="url" spellcheck="false" '
                f'placeholder="{DICA_DO_ENDERECO}" {alvo} value="{_a(o.valor)}" '
                f'aria-label="{_a(o.rotulo)}">')
    return (f'<input class="ext-num" type="text" inputmode="decimal" {alvo} '
            f'value="{_a(o.valor)}" aria-label="{_a(o.rotulo)}">')


def cor_do_jogador_na_amostra(fortes: Mapping[int, str] | None = None) -> str:
    from hefesto_dualsense4unix.core.led_control import cor_forte, player_slot_color
    from hefesto_dualsense4unix.mods.manifesto import COR_HEXA
    from hefesto_dualsense4unix.utils.color_contrast import rgb_para_hex

    jogador, lida = min(((j, f) for j, f in (fortes or {}).items() if j > 0), default=(1, ""))
    return lida.lower() if COR_HEXA.match(lida) else rgb_para_hex(
        cor_forte(player_slot_color(jogador)))


def _deslizante_da_opcao(o: OpcaoDaJanela, alvo: str) -> str:
    par = "".join(f' data-nunca-{lado}="{_a(outro)}"' for lado, outro in (
        ("acima", o.nunca_acima), ("abaixo", o.nunca_abaixo)) if outro)
    maximo = (f'<i class="ext-desl-max" aria-hidden="true">'
              f'{o.degraus if o.degraus > 0 else f"{o.maximo:g}"}</i>' if o.mostra_o_maximo else "")
    numero = numero_do_deslizante(o.valor, o.unidade, o.zero, o.degraus, o.minimo, o.maximo)
    return (f'<span class="ext-desl{" com-maximo" if maximo else ""}"><input type="range" '
            f'min="{o.minimo:g}" max="{o.maximo:g}" step="{o.passo:g}" value="{_a(o.valor)}" '
            f'{alvo}{par} data-hef-vivo="{GESTO_DA_OPCAO_VIVA}" '
            f'aria-label="{_a(o.rotulo)}" oninput="{_NUMERO_AO_ARRASTAR}">'
            f'<b data-unidade="{_a(o.unidade)}" data-zero="{_a(o.zero)}"'
            f'{_degraus_do_numero(o.degraus)}>{_e(numero)}</b>{maximo}</span>')


FORMA_DE_CHIPS = "chips"
GESTO_DA_TECLA = "gravar-tecla-da-modificacao"
GESTO_DE_FABRICA = "conjunto-de-fabrica"
OUTRA_TECLA = "Outra tecla…"
ID_DA_OUTRA_TECLA = "__OUTRA_TECLA__"
APERTE_UMA_TECLA = "Aperte uma tecla"
DICA_DA_ESPERA = "Clique para desistir"
VOLTAR_AO_DE_FABRICA = "Voltar ao de fábrica"
PALAVRA_DA_MAO = {"direita": "Mão direita", "esquerda": "Mão esquerda"}
BOTAO_DO_TOUCHPAD = "touchpad"
TERCAS_DO_TOUCHPAD = ("touchpad_left_press", "touchpad_middle_press", "touchpad_right_press")
ROTULO_DO_TOUCHPAD = "Clique do touchpad"
def nome_do_botao(botao: str) -> str:
    from hefesto_dualsense4unix.core import nomes_dos_botoes

    return ROTULO_DO_TOUCHPAD if botao == BOTAO_DO_TOUCHPAD else nomes_dos_botoes.nome(botao)


def _chips_da_escolha(o: OpcaoDaJanela) -> str:
    chips = "".join(
        f'<button type="button" class="{"on" if e == o.valor else ""}'
        f'{" mudado" if e in o.mudados else ""}" aria-pressed="{str(e == o.valor).lower()}" '
        f'data-gesto="{GESTO_DA_OPCAO}" data-v="{_a(o.mod)}:{_a(o.id)}:{_a(e)}">{_e(e)}</button>'
        for e in o.escolhas)
    volta = (f'<button type="button" class="ext-mais" data-gesto="{GESTO_DE_FABRICA}" '
             f'data-v="{_a(o.mod)}:{_a(o.id)}:{_a(o.valor)}" aria-label="{VOLTAR_AO_DE_FABRICA}" '
             f'data-dica="{VOLTAR_AO_DE_FABRICA}">↺</button>' if o.valor in o.mudados else "")
    return (f'{volta}<span class="mj-chips" role="group" aria-label="{_a(o.rotulo)}">{chips}'
            "</span>")


def no_lado_da_mao(botao: str, mao: str) -> str:
    from hefesto_dualsense4unix.core import acessivel

    if mao != acessivel.ESQUERDA or botao not in acessivel.REFLEXO:
        return botao
    return acessivel.refletir(botao)


def _glifo_do_botao(botao: str, lado: int = 22, classe: str = "tq-gl") -> str:
    simbolo = "en-touchpad" if botao == BOTAO_DO_TOUCHPAD else f"bt-{botao}"
    return (f'<svg class="{classe}" viewBox="0 0 32 32" width="{lado}" height="{lado}" '
            f'aria-hidden="true"><use href="#{_a(simbolo)}"/></svg>')


def glifos_do_rotulo(o: OpcaoDaJanela) -> str:
    if not o.entradas:
        return ""
    junta = '<i class="mj-mais">+</i>' if o.entradas_juntas else ""
    return junta.join(_glifo_do_botao(no_lado_da_mao(b, o.mao), 20, "mj-gl") for b in o.entradas)


def linhas_da_grade(botoes: Sequence[str]) -> list[str]:
    juntas = all(t in botoes for t in TERCAS_DO_TOUCHPAD)
    linhas: list[str] = []
    for b in botoes:
        if juntas and b in TERCAS_DO_TOUCHPAD:
            if BOTAO_DO_TOUCHPAD not in linhas:
                linhas.append(BOTAO_DO_TOUCHPAD)
            continue
        linhas.append(b)
    return linhas


def _lista_das_acoes(o: OpcaoDaJanela, botao: str, atual: str) -> str:
    itens = ""
    for grupo, acoes in o.acoes:
        opcoes = "".join(f'<option value="{_a(token)}"{" selected" if token == atual else ""}>'
                         f'{_e(rotulo)}</option>' for token, rotulo in acoes)
        itens += f'<optgroup label="{_a(grupo)}">{opcoes}</optgroup>' if grupo else opcoes
    outra = (f'<option value="{ID_DA_OUTRA_TECLA}">{OUTRA_TECLA}</option>'
             if o.outra_tecla else "")
    return (f'<select class="ext-sel" data-gesto="{GESTO_DA_OPCAO}" '
            f'data-v="{_a(o.mod)}:{_a(o.id)}:{_a(botao)}" '
            f'aria-label="{_a(nome_do_botao(botao))}">{itens}{outra}</select>')


GIRATORIO = '<i class="mj-gira" aria-hidden="true"></i>'


def espera_html(frase: str, gesto_: str, alvo: str, espera: str) -> str:
    return (f'<button type="button" class="mj-espera" data-espera="{_a(espera)}" '
            f'data-gesto="{_a(gesto_)}" data-v="{_a(alvo)}" data-dica="{DICA_DA_ESPERA}">'
            f'{GIRATORIO}{_e(frase)}</button>')


def _valor_do_botao(o: OpcaoDaJanela, botao: str) -> str:
    mapa = o.valor if isinstance(o.valor, Mapping) else {}
    if o.conjunto and isinstance(mapa.get(o.conjunto), Mapping):
        mapa = mapa[o.conjunto]
    chave = TERCAS_DO_TOUCHPAD[0] if botao == BOTAO_DO_TOUCHPAD else botao
    return str(mapa.get(chave, ""))


def _linhas_do_botao_acao(o: OpcaoDaJanela) -> str:
    linhas = []
    for botao in linhas_da_grade(o.botoes):
        visto = no_lado_da_mao(botao, o.mao) if botao != BOTAO_DO_TOUCHPAD else botao
        alvo = f"{o.mod}:{o.id}:{botao}"
        controle = (espera_html(APERTE_UMA_TECLA, GESTO_DA_TECLA, alvo, "tecla")
                    if o.esperando == botao else _lista_das_acoes(o, botao, _valor_do_botao(o, botao)))
        linhas.append(f'<div class="tql" id="{PEDACO}op-{_a(o.id)}-{_a(botao)}" '
                      f'data-dica="{_a(nome_do_botao(visto))}">'
                      f"{_glifo_do_botao(visto)}{controle}</div>")
    return "".join(linhas)


def titulo_da_grade(o: OpcaoDaJanela) -> str:
    if not o.da_chave and o.mao in PALAVRA_DA_MAO:
        return PALAVRA_DA_MAO[o.mao]
    return o.rotulo


def _topo_do_lado(o: OpcaoDaJanela, chave: OpcaoDaJanela | None) -> tuple[str, str]:
    tog = ""
    apagada = ""
    if chave is not None:
        ligada = bool(chave.valor)
        classe, texto = ("nj-tog ligado", "Ligado") if ligada else ("nj-tog", "Desligado")
        tog = (f'<span class="{classe}" role="switch" aria-checked="{str(ligada).lower()}" '
               f'aria-label="{_a(chave.rotulo)}"{_dica_da_linha(chave)} data-gesto="{GESTO_DA_OPCAO}" '
               f'data-v="{_a(chave.mod)}:{_a(chave.id)}"{pedido_da_chave(ligada)}>'
               f'<span class="pino"></span><span class="txt">{texto}</span></span>')
        apagada = "" if ligada else " apagada"
    selo = _selo_do_jogo(o) if o.do_jogo else ""
    return (f'<div class="mj-lado-topo"><span class="pc-sub">{_e(titulo_da_grade(o))}</span>'
            f"{nota_curta(o.nota)}{selo}{tog}</div>", apagada)


def _lado_do_botao_acao(o: OpcaoDaJanela, chave: OpcaoDaJanela | None) -> str:
    topo, apagada = _topo_do_lado(o, chave)
    return (f'<div class="mj-lado" id="{PEDACO}op-{_a(o.id)}"{_dica_da_linha(o)}>{topo}'
            f'<div class="tq-lista mj-grade mj-da-chave{apagada}" aria-label="{_a(o.rotulo)}">'
            f"{_linhas_do_botao_acao(o)}</div></div>")


def _lados(itens: Sequence[OpcaoDaJanela], chaves: Mapping[str, OpcaoDaJanela]) -> str:
    vista = itens[0].vista if itens else ""
    partes = [_chips_da_vista(itens[0].mod, vista)] if itens else []
    for n in range(0, len(itens), 2):
        par = itens[n:n + 2]
        if vista == VISTA_DO_CONTROLE:
            partes.append(_vista_do_controle(par, chaves))
            continue
        lados = "".join(_lado_do_botao_acao(o, chaves.get(o.da_chave)) for o in par)
        partes.append(f'<div class="mj-lados">{lados}</div>')
    return "".join(partes)


GESTO_DO_BOTAO = "escolher-o-botao"
VISTA_DO_CONTROLE = "controle"
VISTAS_DOS_BOTOES = (("lista", "Lista"), (VISTA_DO_CONTROLE, "Controle"))


def _chips_da_vista(mod: str, vista: str) -> str:
    no_controle = vista == VISTA_DO_CONTROLE
    chips = "".join(
        f'<button type="button" class="{"on" if (chave == VISTA_DO_CONTROLE) == no_controle else ""}" '
        f'aria-pressed="{str((chave == VISTA_DO_CONTROLE) == no_controle).lower()}" '
        f'data-gesto="{GESTO_DO_BOTAO}" data-v="{_a(mod)}:{chave}">{rotulo}</button>'
        for chave, rotulo in VISTAS_DOS_BOTOES)
    return (f'<div class="mj-vista"><span class="mj-chips" role="group" aria-label="Vista">'
            f"{chips}</span></div>")


def _na_direita(o: OpcaoDaJanela) -> bool:
    mao_direita = o.mao != "esquerda"
    return mao_direita if not o.da_chave else not mao_direita


def _etiqueta(o: OpcaoDaJanela, botao: str) -> str:
    visto = no_lado_da_mao(botao, o.mao) if botao != BOTAO_DO_TOUCHPAD else botao
    atual = _valor_do_botao(o, botao)
    dito = next((r for _g, acoes in o.acoes for t, r in acoes if t == atual), atual)
    on = " on" if botao == o.escolhido else ""
    return (f'<button type="button" class="mj-etq{on}" aria-pressed="{str(bool(on)).lower()}" '
            f'data-gesto="{GESTO_DO_BOTAO}" data-v="{_a(o.mod)}:{_a(o.id)}:{_a(botao)}" '
            f'data-dica="{_a(nome_do_botao(visto))}">{_glifo_do_botao(visto, 16)}'
            f"<span>{_e(dito)}</span></button>")


def _coluna_da_vista(o: OpcaoDaJanela | None, chave: OpcaoDaJanela | None) -> str:
    if o is None:
        return '<div class="mj-vc-col"></div>'
    topo, apagada = _topo_do_lado(o, chave)
    etiquetas = "".join(_etiqueta(o, b) for b in linhas_da_grade(o.botoes))
    return (f'<div class="mj-vc-col" id="{PEDACO}op-{_a(o.id)}"{_dica_da_linha(o)}>{topo}'
            f'<div class="mj-vc-etqs mj-da-chave{apagada}" role="group" '
            f'aria-label="{_a(o.rotulo)}">{etiquetas}</div></div>')


def _acoes_do_botao(o: OpcaoDaJanela, botao: str) -> str:
    atual = _valor_do_botao(o, botao)
    alvo = f'data-gesto="{GESTO_DA_OPCAO}" data-v="{_a(o.mod)}:{_a(o.id)}:{_a(botao)}"'
    partes = []
    for grupo, acoes in o.acoes:
        if grupo:
            partes.append(f'<span class="mj-vc-grupo">{_e(grupo)}</span>')
        partes.extend(f'<button type="button" class="{"on" if t == atual else ""}" {alvo} '
                      f'value="{_a(t)}">{_e(r)}</button>' for t, r in acoes)
    if o.outra_tecla:
        partes.append(espera_html(APERTE_UMA_TECLA, GESTO_DA_TECLA, f"{o.mod}:{o.id}:{botao}",
                                  "tecla") if o.esperando == botao else
                      f'<button type="button" class="mj-vc-outra" {alvo} '
                      f'value="{ID_DA_OUTRA_TECLA}">{OUTRA_TECLA}</button>')
    return (f'<div class="mj-vc-acoes" role="group" aria-label="{_a(nome_do_botao(botao))}">'
            f'{"".join(partes)}</div>')


def _vista_do_controle(par: Sequence[OpcaoDaJanela], chaves: Mapping[str, OpcaoDaJanela]) -> str:
    escolhida = next((o for o in par if o.escolhido), None)
    if escolhida is None:
        primeira = next((o for o in par if not o.da_chave), par[0])
        escolhida = primeira._replace(escolhido=linhas_da_grade(primeira.botoes)[0])
        par = [escolhida if o.id == escolhida.id else o for o in par]
    botao = escolhida.escolhido
    direita = next((o for o in par if _na_direita(o)), None)
    esquerda = next((o for o in par if o is not direita), None)
    outra = next((o for o in par if o.da_chave), None)
    aceso = outra is None or bool(getattr(chaves.get(outra.da_chave), "valor", False))
    visto = no_lado_da_mao(botao, escolhida.mao) if botao != BOTAO_DO_TOUCHPAD else botao
    peca = cv.peca_do_botao(TERCAS_DO_TOUCHPAD[0] if botao == BOTAO_DO_TOUCHPAD else visto)
    lugar = cv.lugar_da_escolha_html(escolhida.plastico, escolhida.mao, aceso, peca)
    colunas = (_coluna_da_vista(esquerda, chaves.get(esquerda.da_chave) if esquerda else None)
               + f'<div class="mj-vc-meio">{lugar}</div>'
               + _coluna_da_vista(direita, chaves.get(direita.da_chave) if direita else None))
    return (f'<div class="mj-vc">{colunas}</div>{_acoes_do_botao(escolhida, botao)}')


GESTO_DO_ATALHO = "gravar-atalho-da-modificacao"
GESTO_DE_ACRESCENTAR = "acrescentar-jogo"
APERTE_UM_BOTAO = "Aperte um botão"
PROCURAR_UM_JOGO = "Procurar um jogo"
TETO_DA_LISTA_DE_JOGOS = 30


def _controle_do_atalho(o: OpcaoDaJanela) -> str:
    alvo = f"{o.mod}:{o.id}"
    if o.esperando:
        return espera_html(APERTE_UM_BOTAO, GESTO_DO_ATALHO, alvo, "botao")
    valor = o.valor if isinstance(o.valor, Mapping) else {}
    botoes = valor.get("botoes") or [""]
    botao, gesto_ = str(botoes[0]), str(valor.get("gesto") or "")
    fixo = botao in o.so_o_longo
    nome = nome_do_botao(botao)
    gestos = [gesto_] if fixo else list(o.escolhas)
    itens = "".join(f'<option value="{_a(g)}"{" selected" if g == gesto_ else ""}>{_e(g)}</option>'
                    for g in gestos)
    dica = f' data-dica="«{_a(nome)}» só aceita o {_a(gesto_.lower())}"' if fixo else ""
    return (f'<button type="button" class="mj-atalho" data-gesto="{GESTO_DO_ATALHO}" '
            f'data-v="{_a(alvo)}" data-dica="{_a(nome)}: clique para trocar" '
            f'aria-label="Trocar o botão de «{_a(o.rotulo)}»">{_glifo_do_botao(botao, 20, "mj-gl")}'
            f'</button><select class="ext-sel mj-curta{" mj-fixo" if fixo else ""}" '
            f'data-gesto="{GESTO_DA_OPCAO}" data-v="{_a(alvo)}:gesto" '
            f'aria-label="Aperto de «{_a(o.rotulo)}»"{dica}>{itens}</select>')


def _jogos_marcados(o: OpcaoDaJanela) -> str:
    mostrados = dict(o.mostrados)
    celulas = []
    for chave, nome in o.jogos:
        aberto = (f'<span class="mj-aberto">{PALAVRA_DO_ABERTO}</span>' if chave == o.em_cena
                  else "")
        valor = (f'<span class="mj-valor">{_e(mostrados[chave])}</span>'
                 if chave in mostrados else "")
        celulas.append(
            f'<div class="mj-jogo{" mj-da-janela" if chave == o.jogo_da_janela else ""}" '
            f'id="{PEDACO}op-{_a(o.id)}-{_a(chave)}"><label class="jg-l"><input type="checkbox" '
            f'checked data-gesto="{GESTO_DA_OPCAO}" data-v="{_a(o.mod)}:{_a(o.id)}:{_a(chave)}">'
            f'<span class="jg-n">{_e(nome)}</span>{aberto}</label>{valor}</div>')
    classe = "mj-jogos" + (" mj-muitos" if len(celulas) > 12 else "") + (
        " mj-teto" if len(celulas) > TETO_DA_LISTA_DE_JOGOS else "")
    grade = (f'<div class="{classe}" role="group" aria-label="{_a(o.rotulo)}">'
             f'{"".join(celulas)}</div>' if celulas else "")
    lista = f"{PEDACO}jogos-de-{o.id}"
    opcoes_ = "".join(f'<option value="{_a(nome)}"></option>' for _c, nome in o.candidatos)
    return (f'{grade}<input class="cj-busca mj-procura-jogo" type="text" '
            f'placeholder="{PROCURAR_UM_JOGO}" aria-label="Acrescentar um jogo" list="{_a(lista)}" '
            f'data-gesto="{GESTO_DE_ACRESCENTAR}" data-v="{_a(o.mod)}:{_a(o.id)}">'
            f'<datalist id="{_a(lista)}">{opcoes_}</datalist>')


def _botao_de_importar(o: OpcaoDaJanela, rotulo: str, dica: str = "") -> str:
    dica_ = f' data-dica="{_a(dica)}"' if dica else ""
    return (f'<button class="btn mini" data-gesto="{GESTO_DE_IMPORTAR}" '
            f'data-v="{_a(o.mod)}:{_a(o.id)}"{dica_}>{rotulo}</button>')


def _icone_do_arquivo(o: OpcaoDaJanela, gesto_: str, dica: str) -> str:
    return (f'<button class="ext-mais ext-arq-ico" type="button" data-gesto="{gesto_}" '
            f'data-v="{_a(o.mod)}:{_a(o.id)}" aria-label="{_a(dica)}" data-dica="{_a(dica)}">'
            f"<svg {_TRACO_DA_ACAO}>{ICONE_DO_ARQUIVO[gesto_]}</svg></button>")


def _controle_de_importar(o: OpcaoDaJanela) -> str:
    nome = o.valor if isinstance(o.valor, str) else ""
    if not nome:
        return f'<span class="ext-arq">{_icone_do_arquivo(o, GESTO_DE_IMPORTAR, ROTULO_DE_IMPORTAR)}</span>'
    fora = f'<span class="ext-arq-fora">{ROTULO_DE_FORA_DE_USO}</span>' if o.fora_de_uso else ""
    return (f'<span class="ext-arq"><span class="ext-arq-nome" data-dica="{_a(nome)}">{_e(nome)}</span>'
            f"{fora}{_icone_do_arquivo(o, GESTO_DE_IMPORTAR, ROTULO_DE_TROCAR)}"
            f"{_icone_do_arquivo(o, GESTO_DE_TIRAR, ROTULO_DE_TIRAR)}</span>")


def _jogos_da_opcao(o: OpcaoDaJanela) -> str:
    if not o.jogos:
        return '<span class="ext-vazia">Nenhum jogo tem perfil ainda.</span>'
    marcados = set(o.valor) if isinstance(o.valor, (list, tuple)) else set()
    caixas = "".join(
        f'<label class="jg-l" id="{PEDACO}op-{_a(o.id)}-{_a(chave)}"><input type="checkbox"{" checked" if chave in marcados else ""} '
        f'data-gesto="guardar-opcao-da-modificacao" data-v="{_a(o.mod)}:{_a(o.id)}:{_a(chave)}">'
        f'<span class="jg-n">{_e(nome)}</span></label>'
        for chave, nome in o.jogos)
    return f'<div class="jg-lista ext-jogos" aria-label="{_a(o.rotulo)}">{caixas}</div>'


DICA_DO_ENDERECO = "IP:porta"
GLIFO_DO_BOTAO = {"l3": "stick_l", "r3": "stick_r", "create": "share",
                  "touchpad_left_press": "touchpad", "touchpad_middle_press": "touchpad",
                  "touchpad_right_press": "touchpad"}
_ONDA_L, _ONDA_A = 48.0, 12.0


def _onda_da_forma(passos: Sequence[tuple[float, float]]) -> str:
    total = sum(s for _f, s in passos)
    if total <= 0:
        corpo = f'<line class="onda-zero" x1="2" y1="13" x2="{2 + _ONDA_L:g}" y2="13"/>'
    else:
        x, partes = 2.0, []
        for forca, segundos in passos:
            largura = _ONDA_L * segundos / total
            altura = _ONDA_A * max(0.0, min(1.0, forca))
            if altura > 0:
                partes.append(f'<rect x="{x:.1f}" y="{14 - altura:.1f}" width="{largura * 0.9:.1f}" '
                              f'height="{altura:.1f}" rx="1"/>')
            x += largura
        corpo = "".join(partes) or f'<line class="onda-zero" x1="2" y1="13" x2="{2 + _ONDA_L:g}" y2="13"/>'
    return f'<svg class="onda" width="52" height="14" viewBox="0 0 52 14" aria-hidden="true">{corpo}</svg>'


def _por_botao_da_opcao(o: OpcaoDaJanela) -> str:
    return f'<div class="tq-lista" aria-label="{_a(o.rotulo)}">{"".join(_linhas_do_por_botao(o))}</div>'


def _linhas_do_por_botao(o: OpcaoDaJanela) -> list[str]:
    formas = dict(o.formas)
    escolhidas = o.valor if isinstance(o.valor, Mapping) else {}
    primeira = next(iter(formas), "")
    linhas = []
    for botao in o.botoes:
        atual = escolhidas.get(botao) or primeira
        itens = "".join(f'<option value="{_a(nome)}"{" selected" if nome == atual else ""}>'
                        f'{_e(nome)}</option>' for nome in formas)
        linhas.append(
            f'<div class="tql" id="{PEDACO}op-{_a(o.id)}-{_a(botao)}"><svg class="tq-gl" viewBox="0 0 32 32" width="22" height="22" '
            f'aria-hidden="true"><use href="#bt-{_a(botao)}"/></svg>'
            f'{_onda_da_forma(formas.get(atual, ()))}'
            f'<select class="ext-sel" data-gesto="guardar-opcao-da-modificacao" '
            f'data-v="{_a(o.mod)}:{_a(o.id)}:{_a(botao)}" aria-label="{_a(o.rotulo)}">{itens}'
            "</select></div>")
    return linhas


def entrada_da_opcao(o: OpcaoDaJanela) -> str | None:
    if o.tipo in _EMPILHADAS or not o.id.startswith(PREFIXO_DA_ENTRADA):
        return None
    return o.id[len(PREFIXO_DA_ENTRADA):]


def glifo_da_entrada(o: OpcaoDaJanela) -> str | None:
    chave = entrada_da_opcao(o)
    return GLIFO_DA_ENTRADA.get(chave) if chave is not None else None


_DEGRAUS_DA_ONDA = 9


def _rampa(t: float) -> float:
    return t


def _ao_quadrado(t: float) -> float:
    return t * t


_FORMA_DA_ENTRADA: dict[str, Callable[[float], float]] = {"direto": _rampa, "suave": _ao_quadrado}


def _onda_da_entrada(escolha: object,
                     formas: Mapping[str, Sequence[tuple[float, float]]] | None = None) -> str:
    nome = str(escolha).strip().casefold()
    cabeca = '<svg class="onda" width="52" height="14" viewBox="0 0 52 14" aria-hidden="true">'
    forma = _FORMA_DA_ENTRADA.get(nome)
    if forma is None and isinstance(escolha, str) and escolha in (formas or {}):
        return _onda_da_forma((formas or {})[escolha])
    if nome == "nenhum":
        return (f'{cabeca}<line class="onda-zero" x1="2" y1="13" x2="{2 + _ONDA_L:g}" y2="13"/>'
                "</svg>")
    if forma is None:
        return f"{cabeca}</svg>"
    passo = _ONDA_L / _DEGRAUS_DA_ONDA
    barras = []
    for i in range(_DEGRAUS_DA_ONDA):
        altura = max(1.2, _ONDA_A * forma((i + 1) / _DEGRAUS_DA_ONDA))
        barras.append(f'<rect x="{2 + i * passo:.1f}" y="{14 - altura:.1f}" '
                      f'width="{passo * 0.9:.1f}" height="{altura:.1f}" rx="1"/>')
    return f"{cabeca}{''.join(barras)}</svg>"


def _linha_da_entrada(o: OpcaoDaJanela) -> str:
    onda = _onda_da_entrada(o.valor, dict(o.formas)) if o.tipo == "escolha" else ""
    return (f'<div class="tql" id="{PEDACO}op-{_a(o.id)}" data-dica="{_a(o.dica or o.rotulo)}">'
            f'<svg class="tq-gl" viewBox="0 0 32 32" width="22" height="22" aria-hidden="true">'
            f'<use href="#en-{_a(entrada_da_opcao(o) or "")}"/></svg>'
            f'{onda}{nota_curta(o.nota)}{_controle_da_opcao(o)}</div>')


def _simbolo_do_glifo(ident: str, arquivo: str, regiao: str | None = None) -> str:
    pasta = pathlib.Path(__file__).resolve().parents[3] / "assets" / "glyphs"
    bruto = (pasta / f"{arquivo}.svg").read_text(encoding="utf-8")
    achado = re.search(r"<svg\b[^>]*>(.*)</svg>", bruto, flags=re.S)
    miolo = re.sub(r"<!--.*?-->", "", achado.group(1) if achado else "", flags=re.S)
    miolo = re.sub(r"#[0-9a-fA-F]{6}\b", "currentColor", miolo)
    if regiao is not None:
        miolo = so_o_ponto(miolo, regiao)
    return f'<symbol id="{ident}" viewBox="0 0 32 32">{" ".join(miolo.split())}</symbol>'


def sprite_dos_botoes() -> str:
    from hefesto_dualsense4unix.mods.manifesto import BOTOES_DO_POR_BOTAO

    simbolos = [_simbolo_do_glifo(f"bt-{botao}", GLIFO_DO_BOTAO.get(botao, botao),
                                  REGIAO_DO_CLIQUE_DO_TOUCHPAD.get(botao))
                for botao in (*BOTOES_DO_POR_BOTAO, "ps")]
    simbolos += [_simbolo_do_glifo(f"en-{entrada}", glifo)
                 for entrada, glifo in GLIFO_DA_ENTRADA.items()]
    return ('<svg class="bt-sprite" width="0" height="0" aria-hidden="true" '
            f'style="position:absolute">{"".join(simbolos)}</svg>')


def _grupos_das_opcoes(opcoes: Sequence[OpcaoDaJanela]) -> dict[str, list[OpcaoDaJanela]]:
    nomes = [o.grupo for o in opcoes if o.grupo]
    primeiro = nomes[0] if nomes else ""
    grupos: dict[str, list[OpcaoDaJanela]] = {}
    for o in opcoes:
        grupos.setdefault(o.grupo or primeiro, []).append(o)
    return grupos


def _nota_da_opcao(opcao: OpcaoDaJanela) -> str:
    return f'<span class="ky-recusa">{_e(opcao.nota)}</span>' if opcao.nota else ""


def recusa_curta(frase: str) -> str:
    dobrada = frase.casefold()
    if "ilegível" in dobrada:
        return "Ilegível"
    if "não foi gravad" in dobrada:
        return "Não gravou"
    return "Não apagou" if "não foi apagad" in dobrada else "Não ligou"


def nota_curta(frase: str) -> str:
    return (f'<span class="tm-recusa" data-dica="{_a(frase)}">{recusa_curta(frase)}</span>'
            if frase else "")


def _cartoes_das_opcoes(opcoes: Sequence[OpcaoDaJanela]) -> str:
    cartoes = []
    for n, (nome, itens) in enumerate(_grupos_das_opcoes(opcoes).items()):
        chave, linhas = chave_da_aba(nome, itens)
        cartoes.append(f'<div class="ac-card"><div class="ac-topo">'
                       f'<span class="ac-tit">{_e(nome or "Opções")}'
                       f'{_bolinha_da_aba(f"cartao-{n}", chave)}</span></div>'
                       f'{_linhas_da_aba(f"cartao-{n}", linhas, chave)}</div>')
    return f'<div class="ky-grade">{"".join(cartoes)}</div>'


def chave_da_aba(nome: str, itens: Sequence[OpcaoDaJanela]
                 ) -> tuple[OpcaoDaJanela | None, list[OpcaoDaJanela]]:
    alvo = nome.strip().casefold()
    chave = next((o for o in itens if o.tipo == "ligado" and alvo
                  and o.rotulo.strip().casefold() == alvo), None)
    return chave, [o for o in itens if o is not chave]


ABA_DA_PAGINA = "#página"


def _aba_aberta(aba: str, nomes: Sequence[str], pagina: str | None) -> tuple[str, bool]:
    if pagina is not None and aba == ABA_DA_PAGINA:
        return "", True
    if aba in nomes:
        return aba, False
    if pagina is not None and aba == pagina:
        return "", True
    return (nomes[0] if nomes else ""), False


def _radio_da_aba(n: int | str, nome: str, aberta: str, mod: str, *, valor: str | None = None,
                  marcada: bool | None = None) -> str:
    chave = nome if valor is None else valor
    gesto_ = f' data-gesto="{GESTO_DA_ABA}" data-v="{_a(mod)}:{_a(chave)}"' if mod else ""
    marcado = (nome == aberta) if marcada is None else marcada
    return (f'<input type="radio" name="mj-aba"{gesto_} id="mj-aba-{n}"'
            f'{" checked" if marcado else ""}>')


def _bolinha_da_aba(n: int | str, chave: OpcaoDaJanela | None) -> str:
    if chave is None:
        return ""
    ligada = bool(chave.valor)
    sem_agir = sem_agir_na_aba(chave)
    estado = (f"{LIGADO_SEM_AGIR}. {_frase_da_leitura(chave)}".rstrip(". ") if sem_agir
              else "Ligado" if ligada else "Desligado")
    classe = " on sem-agir" if sem_agir else " on" if ligada else ""
    return (f'<span class="mj-aba-chave" id="{PEDACO}chave-da-aba-{n}">'
            f'<i class="mj-bolinha{classe}" role="switch" '
            f'aria-checked="{str(ligada).lower()}" aria-label="{_a(chave.rotulo)}" '
            f'data-dica="{_a(chave.rotulo)}: {_a(estado)}" data-gesto="guardar-opcao-da-modificacao" '
            f'data-v="{_a(chave.mod)}:{_a(chave.id)}"{pedido_da_chave(ligada)}></i></span>')


LIGADO_SEM_AGIR = "Ligado, sem agir"


def sem_agir_na_aba(chave: OpcaoDaJanela) -> bool:
    return bool(chave.valor) and bool(chave.leitura) and (chave.leitura or {}).get("cego") is True


def _frase_da_leitura(chave: OpcaoDaJanela) -> str:
    frase = (chave.leitura or {}).get("frase")
    return frase.strip() if isinstance(frase, str) else ""


def cartao_das_abas(telas: Sequence[tuple[str, str]]) -> str:
    if len(telas) == 1:
        return f'<div class="ac-card mj-abas so-uma">{telas[0][1]}</div>'
    return (f'<div class="ac-card mj-abas" style="--n:{len(telas)}">'
            f'{"".join(rotulo + tela for rotulo, tela in telas)}</div>')


def _faixa_da_aba(n: int | str, chave: OpcaoDaJanela | None) -> str:
    if chave is None or chave.valor or not chave.desligada:
        return ""
    return (f'<div class="mj-aba-faixa" id="{PEDACO}faixa-da-aba-{n}" role="status">'
            f'<span class="pino"></span><span>{_e(chave.desligada)}</span>'
            f'<button class="btn mini" data-gesto="guardar-opcao-da-modificacao" '
            f'data-v="{_a(chave.mod)}:{_a(chave.id)}"{pedido_da_chave(False)} '
            f'data-dica="Liga a aba «{_a(chave.rotulo)}», o mesmo que o pontinho">'
            f'{_e(ROTULO_DA_FAIXA_LIGAR)}</button></div>')


def _linhas_da_aba(n: int | str, itens: Sequence[OpcaoDaJanela], chave: OpcaoDaJanela | None,
                   acoes_dos_cartoes: Mapping[str, str] | None = None,
                   painel: Painel | None = None, so_uma: bool = False) -> str:
    linhas = _linhas_das_opcoes(itens, acoes_dos_cartoes, painel)
    if chave is None:
        return linhas
    topo = _linha_da_opcao(chave) if so_uma else _faixa_da_aba(n, chave)
    apagada = not chave.valor or sem_agir_na_aba(chave)
    return (f'{topo}<div class="mj-da-chave{" apagada" if apagada else ""}" '
            f'id="{PEDACO}da-chave-{n}">{linhas}</div>')


_EMPILHADAS = ("jogos", "por_botao", "botao_acao")


DEGRAU_EM_JS = ("const f=Math.min(1,Math.max(0,(v-Number(s.min))/(Number(s.max)"
                "-Number(s.min))));const k=f<=0?(Number(s.min)>0?1:0):Math.min(n,Math.max(1,"
                "Math.ceil(Number((f*n).toFixed(6)))));")
_NUMERO_AO_ARRASTAR_CRU = (
    "const z=function(s){const b=s.nextElementSibling,v=Number(s.value),"
    "n=Number(b.dataset.degraus||0);"
    "if(v===0&&b.dataset.zero){b.textContent=b.dataset.zero}else if(n>0){" + DEGRAU_EM_JS
    + "b.textContent=k+'/'+n}else{b.textContent=s.value+(b.dataset.unidade?"
    "' '+b.dataset.unidade:'')}};z(this);"
    "const d=this.dataset||{},m=String(d.v||'').split(':')[0];"
    "for(const [w,c] of [[d.nuncaAcima,1],[d.nuncaAbaixo,-1]]){if(!w)continue;"
    "const p=document.querySelector('input[data-v=\"'+m+':'+w+'\"]');"
    "if(p&&c*(Number(this.value)-Number(p.value))>0){p.value=this.value;z(p)}}")
_NUMERO_AO_ARRASTAR = _a(_NUMERO_AO_ARRASTAR_CRU)
NUMERO_DO_LIVRE = ("this.parentNode.style.setProperty('--v',this.value);"
                   "this.nextElementSibling.textContent=this.value")
MANIPULADORES_DA_PINTURA = (_NUMERO_AO_ARRASTAR_CRU, NUMERO_DO_LIVRE)


def degrau_da_faixa(valor: Any, minimo: float, maximo: float, degraus: int) -> int:
    try:
        v = float(valor)
    except (TypeError, ValueError):
        return 0
    if degraus <= 0 or not maximo > minimo:
        return 0
    f = min(1.0, max(0.0, (v - minimo) / (maximo - minimo)))
    if f <= 0:
        return 1 if minimo > 0 else 0
    return min(degraus, max(1, math.ceil(round(f * degraus, 6))))


def _degraus_do_numero(degraus: int) -> str:
    return f' data-degraus="{degraus}"' if degraus > 0 else ""


def numero_do_deslizante(valor: Any, unidade: str = "", zero: str = "", degraus: int = 0,
                         minimo: float = 0, maximo: float = 0) -> str:
    try:
        no_zero = float(valor) == 0
    except (TypeError, ValueError):
        no_zero = False
    if zero and no_zero:
        return zero
    if degraus > 0:
        return f"{degrau_da_faixa(valor, minimo, maximo, degraus)}/{degraus}"
    return f"{valor} {unidade}" if unidade else str(valor)


def leitura_html(leitura: Mapping[str, Any] | None) -> str:
    if not leitura:
        return ""
    frase = leitura.get("frase")
    nivel = leitura.get("nivel")
    cego = leitura.get("cego") is True
    partes = []
    if isinstance(frase, str) and frase:
        partes.append(f'<span class="mj-lt-frase{" cego" if cego else ""}">{_e(frase)}</span>')
    if isinstance(nivel, int) and not isinstance(nivel, bool):
        largura = 0 if cego else max(0, min(100, nivel))
        partes.append(f'<span class="mj-medidor" role="meter" aria-valuemin="0" '
                      f'aria-valuemax="100" aria-valuenow="{largura}">'
                      f'<i style="width:{largura}%"></i></span>')
    return "".join(partes)


def leituras_do_estado(estado: Mapping[str, Any] | None) -> dict[str, dict[str, Any]]:
    return {str(x["opcao"]): x for x in itens_do_estado(estado, "leituras")
            if isinstance(x.get("opcao"), str)}


def _slot_da_leitura(o: OpcaoDaJanela) -> str:
    if o.leitura is None:
        return ""
    return (f'<span class="mj-leitura" id="{PEDACO}leitura-{_a(o.id)}">'
            f"{leitura_html(o.leitura)}</span>")


PONTOS_DA_TRILHA = 24


def trilha_html(pontos: Sequence[float]) -> str:
    ultimos = [max(0.0, min(1.0, float(v))) for v in pontos][-PONTOS_DA_TRILHA:]
    ultimos = [0.0] * (PONTOS_DA_TRILHA - len(ultimos)) + ultimos
    return "".join(f'<b class="chegou" style="height:{round(15 + 85 * v)}%"></b>' if v > 0
                   else "<b></b>" for v in ultimos)


def _dica_da_linha(o: OpcaoDaJanela) -> str:
    dica = f' data-dica="{_a(o.dica)}"' if o.dica else ""
    return dica + (f' data-canal="{_a(o.canal)}"' if o.canal else "")


def _linha_da_opcao(o: OpcaoDaJanela) -> str:
    if o.tipo == "curva":
        return curva_html(o)
    rotulo = _ROTULO_COM_SELO if o.do_jogo else '<div class="ky-rot">'
    selo = _selo_do_jogo(o) if o.do_jogo else ""
    if o.tipo in _EMPILHADAS:
        return (f'<div id="{PEDACO}op-{_a(o.id)}"{_dica_da_linha(o)}>{rotulo}'
                f'<span>{_e(o.rotulo)}</span>{_nota_da_opcao(o)}{selo}</div>'
                f'{_controle_da_opcao(o)}</div>')
    classe = "ky-linha"
    sem = ""
    if o.sem_atalho:
        classe += " mj-sem-efeito"
        sem = (f'<span class="mj-leitura"><span class="mj-lt-frase cego">{_e(o.sem_atalho)}'
               "</span></span>")
    return (f'<div class="{classe}" id="{PEDACO}op-{_a(o.id)}"{_dica_da_linha(o)}>'
            f'{rotulo}<span>{_e(o.rotulo)}</span>{glifos_do_rotulo(o)}'
            f'{_nota_da_opcao(o)}{selo}{_slot_da_leitura(o)}{sem}</div>'
            f'<div class="ky-ctrl">{_controle_da_opcao(o)}</div></div>')


def _vai_na_grade(o: OpcaoDaJanela) -> bool | str:
    if o.tipo == "botao_acao":
        return "botao_acao"
    return o.tipo == "por_botao" or glifo_da_entrada(o) is not None


def _grades(juntas: Sequence[OpcaoDaJanela]) -> list[list[OpcaoDaJanela]]:
    grades: list[list[OpcaoDaJanela]] = [[]]
    for o in juntas:
        if o.tipo == "por_botao" and any(x.tipo == "por_botao" for x in grades[-1]):
            grades.append([])
        grades[-1].append(o)
    return grades


def _grade(itens: Sequence[OpcaoDaJanela]) -> str:
    linhas = "".join("".join(_linhas_do_por_botao(o)) if o.tipo == "por_botao"
                     else _linha_da_entrada(o) for o in itens)
    dono = next((o for o in itens if o.tipo == "por_botao"), None)
    if dono is None:
        return f'<div class="tq-lista">{linhas}</div>'
    return (f'<div id="{PEDACO}op-{_a(dono.id)}"{_dica_da_linha(dono)}><div class="ky-rot">'
            f'<span>{_e(dono.rotulo)}</span>{_nota_da_opcao(dono)}</div>'
            f'<div class="tq-lista" aria-label="{_a(dono.rotulo)}">{linhas}</div></div>')


def _chave_da_fileira(o: OpcaoDaJanela, trilha: bool = True) -> str:
    return (f'<span class="mj-fc{" on" if o.valor else ""}" id="{PEDACO}op-{_a(o.id)}"'
            f'{_dica_da_linha(o)} role="switch" aria-checked="{"true" if o.valor else "false"}" '
            f'tabindex="0" data-gesto="{GESTO_DA_OPCAO}" data-v="{_a(o.mod)}:{_a(o.id)}"'
            f'{pedido_da_chave(bool(o.valor))}>'
            f'{_e(o.rotulo)}'
            + (f'<span class="mj-trilha" id="{PEDACO}trilha-{_a(o.id)}" aria-hidden="true">'
               f"{trilha_html(())}</span>" if o.canal and trilha else "")
            + "</span>")


def _fileira_de_chaves(nome: str, itens: Sequence[OpcaoDaJanela]) -> str:
    chaves = "".join(_chave_da_fileira(o) for o in itens)
    return f'<div class="mj-fileira" role="group" aria-label="{_a(nome)}">{chaves}</div>'


ROSA, LILAS, APAGADO, CLARO, VERDE, LUZ, SUAVE = (
    "var(--pink)", "var(--purple)", "var(--border-forte)", "var(--fg)", "var(--green)", "#f1c97a",
    "var(--texto-suave)")
JANELA_DA_ESCRITA_MS = 500
SENTE = "sente"
ESCUTA = "escuta"
FIGURAS_DO_QUE_SENTE = ("haptica", "vibracao", "gatilho", "luz", "leds", "som")
CANAIS_DA_LUZ = ("luz", "leds")
LADOS_DO_CANAL = {"vibracao": ("esquerdo", "direito"), "gatilho": ("l2", "r2"), "som": ("volume",)}
NUMEROS_DA_ESCRITA = ("esquerdo", "direito", "l2", "r2", "brilho", "volume")
COR_DA_ESCRITA = re.compile(r"#[0-9A-Fa-f]{6}")
FIGURAS_DO_QUE_ESCUTA = ("som", "vibracao", "microfone", "mira", "gatilho", "tela")
SO_DO_QUE_ESCUTA = frozenset(FIGURAS_DO_QUE_ESCUTA) - frozenset(FIGURAS_DO_QUE_SENTE)
MARCA_DE_ACESA = '<i class="mk-acesa" hidden></i>'
GESTO_DO_VIBRA_COM = "vibra-com-da-modificacao"
ID_DO_VIBRA_COM = "mod-vibra-com"
ROTULO_DO_VIBRA_COM = "vibra com"
ROTULOS_DO_VIBRA_COM = ("Só efeitos", "Efeitos e música")


def escolhas_do_vibra_com() -> tuple[tuple[str, str], ...]:
    from hefesto_dualsense4unix.profiles.formas_de_haptica import (
        VIBRA_COM_SO_EFEITOS,
        VIBRA_COM_TUDO,
    )

    return tuple(zip((VIBRA_COM_SO_EFEITOS, VIBRA_COM_TUDO), ROTULOS_DO_VIBRA_COM, strict=True))


class Painel(NamedTuple):
    forcas: Mapping[str, float]
    vibra_com: tuple[str, ...] = ()
    estado: Mapping[str, Any] | None = None
    tintas: tuple[tuple[int, str], ...] = ()


def forca_da_escrita(ha_ms: int, janela_ms: float = JANELA_DA_ESCRITA_MS) -> float:
    return 1.0 - 0.6 * ha_ms / janela_ms if 0 <= ha_ms < janela_ms else 0.0


def valor_da_escrita(e: Mapping[str, Any]) -> dict[str, Any] | None:
    bruto = e.get("valor")
    if not isinstance(bruto, Mapping):
        return None
    saida: dict[str, Any] = {}
    for chave in NUMEROS_DA_ESCRITA:
        n = bruto.get(chave)
        if isinstance(n, (int, float)) and not isinstance(n, bool) and 0 <= n <= 1:
            saida[chave] = float(n)
    cor, mascara = bruto.get("cor"), bruto.get("mascara")
    if isinstance(cor, str) and COR_DA_ESCRITA.fullmatch(cor):
        saida["cor"] = cor.upper()
    if isinstance(mascara, int) and not isinstance(mascara, bool) and 0 <= mascara <= 0b11111:
        saida["mascara"] = mascara
    return saida or None


def lados_do_estado(estado: Mapping[str, Any] | None) -> dict[str, dict[str, float]]:
    lados: dict[str, dict[str, float]] = {}
    if (estado or {}).get("ligado") is not True:
        return lados
    for u in ultimas_do_estado(estado):
        chaves = LADOS_DO_CANAL.get(u.canal, ())
        if not chaves:
            continue
        valor = u.valor if u.valor and any(k in u.valor for k in chaves) else dict.fromkeys(chaves, 1.0)
        forca, dele = forca_da_escrita(u.ha_ms), lados.setdefault(u.canal, dict.fromkeys(chaves, 0.0))
        for k in chaves:
            dele[k] = max(dele[k], float(valor.get(k, 0.0)) * forca)
    return lados


def forcas_do_estado(estado: Mapping[str, Any] | None) -> dict[str, float]:
    forcas: dict[str, float] = {}
    if (estado or {}).get("ligado") is not True:
        return forcas
    for u in ultimas_do_estado(estado):
        forcas[u.canal] = max(forcas.get(u.canal, 0.0), forca_da_escrita(u.ha_ms))
    return forcas


def _svg(caixa: str, corpo: str) -> str:
    return (f'<svg class="mk-svg" viewBox="{caixa}" preserveAspectRatio="xMidYMid meet" '
            f'aria-hidden="true">{corpo}</svg>')


def _texto_svg(x: float, y: float, texto: str, cor: str, tamanho: int, peso: int = 400) -> str:
    return (f'<text x="{x}" y="{y}" text-anchor="middle" font-size="{tamanho}" '
            f'font-weight="{peso}" fill="{cor}">{texto}</text>')


def _onda(v: float) -> str:
    if v <= 0:
        return _svg("0 0 320 90", f'<line x1="4" y1="45" x2="316" y2="45" stroke="{APAGADO}" '
                    'stroke-width="2.5" stroke-linecap="round"/>')
    pontos = " ".join(
        f"{4 + i},{45 + v * (3 + 14 * math.exp(-((i - 100) / 26) ** 2) + 36 * math.exp(-((i - 240) / 22) ** 2)) * math.sin(i * 0.45):.1f}"
        for i in range(0, 313, 2))
    return _svg("0 0 320 90", f'<polyline points="{pontos}" fill="none" stroke="{ROSA}" '
                'stroke-width="3.5" stroke-linejoin="round"/>')


def _circulos(v: float, direito: float | None = None) -> str:
    def um(cx: int, f: float) -> str:
        raio = round(44 * f)
        cheio = (f'<circle cx="{cx}" cy="56" r="{raio}" fill="{ROSA}" opacity=".85"/>'
                 if raio else "")
        return f'{cheio}<circle cx="{cx}" cy="56" r="50" fill="none" stroke="{APAGADO}" stroke-width="2.5"/>'
    return _svg("0 0 248 140", um(62, v) + um(186, v if direito is None else direito)
                + _texto_svg(62, 134, "Esquerdo", SUAVE, 19)
                + _texto_svg(186, 134, "Direito", SUAVE, 19))


def _arcos(v: float, faisca: bool = False, r2: float | None = None) -> str:
    def arco(cx: int, nome: str, v: float) -> str:
        def ponto(f: float) -> tuple[float, float]:
            a = math.radians(170 + (80 - 170) * f)
            return cx + 60 * math.cos(a), 140 - 60 * math.sin(a)

        def trecho(f1: float, cor: str) -> str:
            (x0, y0), (x1, y1) = ponto(0), ponto(f1)
            return (f'<path d="M{x0:.1f} {y0:.1f} A60 60 0 0 1 {x1:.1f} {y1:.1f}" fill="none" '
                    f'stroke="{cor}" stroke-width="9" stroke-linecap="round"/>')
        x, y = ponto(v)
        estrela = (f'<path d="M{x + 14:.0f} {y - 22:.0f} l4 10 l10 2 l-9 5 l2 11 l-7 -8 l-10 4 '
                   f'l6 -9 l-7 -8 l10 2 z" fill="{LUZ}"/>' if faisca else "")
        return (trecho(1, APAGADO) + (trecho(v, ROSA) if v > 0 else "")
                + f'<circle cx="{x:.1f}" cy="{y:.1f}" r="9" fill="{CLARO if v > 0 else APAGADO}" '
                f'stroke="var(--app-bg)" stroke-width="3"/>' + estrela
                + _texto_svg(cx - 12, 176, nome, SUAVE, 22, 600))
    return _svg("36 52 256 132", arco(110, "L2", v) + arco(250, "R2", v if r2 is None else r2))


def _volume(v: float) -> str:
    acesas = math.ceil(round(v * 5, 6))
    return _svg("80 4 200 130", "".join(
        f'<rect x="{95 + i * 36}" y="{130 - (24 + i * 24)}" width="24" height="{24 + i * 24}" '
        f'rx="4" fill="{ROSA if i < acesas else APAGADO}"/>' for i in range(5)))


def _tela(nivel: int) -> str:
    cor = LILAS if nivel > 0 else APAGADO
    return _svg("100 30 160 110", f'<rect x="120" y="40" width="120" height="76" rx="8" fill="none" '
                f'stroke="{cor}" stroke-width="6"/><path d="M160 134 h40 M180 116 v18" fill="none" '
                f'stroke="{cor}" stroke-width="6" stroke-linecap="round"/>')


def _ponteiro(nivel: int) -> str:
    a = math.radians(180 - 1.8 * max(0, min(100, nivel)))
    cor = LILAS if nivel > 0 else APAGADO
    return _svg("86 52 188 100", f'<path d="M100 140 A80 80 0 0 1 260 140" fill="none" '
                f'stroke="{APAGADO}" stroke-width="10" stroke-linecap="round"/>'
                f'<line x1="180" y1="140" x2="{180 + 70 * math.cos(a):.0f}" '
                f'y2="{140 - 70 * math.sin(a):.0f}" stroke="{cor}" stroke-width="5" '
                f'stroke-linecap="round"/><circle cx="180" cy="140" r="8" fill="{cor}"/>')


def _microfone(nivel: int) -> str:
    ondas = min(3, math.ceil(max(0, nivel) / 34))
    cabeca = CLARO if nivel > 0 else "var(--texto-mudo)"
    return _svg("96 36 190 120", f'<rect x="120" y="45" width="34" height="62" rx="17" '
                f'fill="{cabeca}"/><path d="M108 88 q0 34 29 34 q29 0 29 -34 M137 122 v22 '
                f'M118 144 h38" fill="none" stroke="{cabeca}" stroke-width="5" '
                'stroke-linecap="round"/>' + "".join(
                    f'<path d="M{190 + i * 22} {70 - i * 8} q{18 + i * 4} {30 + i * 8} 0 '
                    f'{60 + i * 16}" fill="none" stroke="{LILAS if i < ondas else APAGADO}" '
                    'stroke-width="5" stroke-linecap="round"/>' for i in range(3)))


def _sismo(nivel: int) -> str:
    if nivel <= 0:
        return _svg("0 0 320 80", f'<line x1="10" y1="40" x2="310" y2="40" stroke="{APAGADO}" '
                    'stroke-width="3" stroke-linecap="round"/>')
    calmo = " ".join(f"{10 + i * 2},40" for i in range(70))
    tremor = " ".join(
        f"{150 + i * 2},{40 + 22 * min(100, nivel) / 100 * math.sin(i * 0.9) * math.sin(i * 0.13):.1f}"
        for i in range(81))
    return _svg("0 0 320 80", f'<polyline points="{calmo} {tremor}" fill="none" '
                f'stroke="{VERDE}" stroke-width="3" stroke-linejoin="round"/>')


def figura_do_que_sente(canal: str, forca: float,
                        lados: Mapping[str, float] | None = None) -> str:
    v = max(0.0, min(1.0, float(forca)))
    acesa = MARCA_DE_ACESA if v > 0 or any(x > 0 for x in (lados or {}).values()) else ""
    if lados:
        if canal == "vibracao":
            return _circulos(lados.get("esquerdo", 0.0), lados.get("direito", 0.0)) + acesa
        if canal == "gatilho":
            return _arcos(lados.get("l2", 0.0), r2=lados.get("r2", 0.0)) + acesa
        if canal == "som":
            return _volume(lados.get("volume", 0.0)) + acesa
    desenho = {"haptica": _onda, "vibracao": _circulos, "gatilho": _arcos, "som": _volume}.get(canal)
    return desenho(v) + acesa if desenho else ""


def _jogador_do_vivo(c: Any) -> int:
    j = c.get("jogador") if isinstance(c, Mapping) else None
    return j if isinstance(j, int) and not isinstance(j, bool) and j > 0 else 0


def luz_do_estado(estado: Mapping[str, Any] | None) -> tuple[
        list[int], dict[tuple[str, int], float], dict[tuple[str, int], dict[str, Any]]]:
    ao = (estado or {}).get("ao_vivo")
    ao = ao if isinstance(ao, Mapping) else {}
    jogadores = [_jogador_do_vivo(c) for c in ao.get("controles") or ()]
    forcas: dict[tuple[str, int], float] = {}
    valores: dict[tuple[str, int], tuple[int, dict[str, Any]]] = {}
    if (estado or {}).get("ligado") is not True:
        return jogadores, forcas, {}
    for e in ao.get("escritas") or ():
        if not isinstance(e, Mapping) or e.get("canal") not in CANAIS_DA_LUZ:
            continue
        ha, posicao = e.get("ha_ms"), e.get("controle")
        if isinstance(ha, bool) or not isinstance(ha, int):
            continue
        if e.get("todos") is True:
            quem = range(len(jogadores))
        elif isinstance(posicao, int) and not isinstance(posicao, bool) and 0 <= posicao < len(jogadores):
            quem = range(posicao, posicao + 1)
        else:
            continue
        valor = valor_da_escrita(e)
        for n in quem:
            chave = (str(e["canal"]), n)
            forcas[chave] = max(forcas.get(chave, 0.0), forca_da_escrita(ha))
            if valor and forca_da_escrita(ha) > 0 and (chave not in valores or ha < valores[chave][0]):
                valores[chave] = (ha, valor)
    return jogadores, forcas, {k: v for k, (_ha, v) in valores.items()}


def figura_da_luz(estado: Mapping[str, Any] | None, tintas: Mapping[int, str],
                  barra: bool, luzes: bool) -> str:
    from hefesto_dualsense4unix.core.led_control import player_slot_color
    from hefesto_dualsense4unix.interface.pacotes.a04_iluminacao import (
        ACESA,
        APAGADA,
        desenho_da_luz,
    )

    jogadores, forcas, valores = luz_do_estado(estado)
    linhas = []
    acesa = ""
    for n, j in enumerate(jogadores or [0]):
        da_barra = forcas.get(("luz", n), 0.0) if barra else 0.0
        das_luzes = forcas.get(("leds", n), 0.0) if luzes else 0.0
        acesa = MARCA_DE_ACESA if da_barra > 0 or das_luzes > 0 else acesa
        escrita = valores.get(("luz", n), {})
        tinta = (tintas.get(j) or "#%02X%02X%02X" % player_slot_color(j)) if j and da_barra else ""
        brilho = da_barra or 1.0
        if da_barra and "cor" in escrita:
            brilho = da_barra * escrita.get("brilho", 1.0)
            tinta = escrita["cor"] if brilho > 0 and escrita["cor"] != "#000000" else ""
        mascara = valores.get(("leds", n), {}).get("mascara")
        acesas = (None if mascara is None or not das_luzes
                  else "".join(str(b + 1) for b in range(5) if mascara >> b & 1))
        linhas.append(f'<div class="aceso{" acesa" if tinta or (das_luzes and acesas != "") else ""}">'
                      f'{desenho_da_luz(tinta, brilho, j if das_luzes else 0, estado=ACESA if tinta else APAGADA, acesas=acesas)}'
                      "</div>")
    return f'<div class="mk-luzes">{"".join(linhas)}</div>{acesa}'


def figura_do_que_escuta(canal: str, leitura: Mapping[str, Any] | None) -> str:
    leitura = leitura or {}
    cego = leitura.get("cego") is True
    bruto = leitura.get("nivel")
    nivel = 0 if cego or not isinstance(bruto, int) or isinstance(bruto, bool) else bruto
    if canal in ("som", "vibracao"):
        desenho = _ponteiro(nivel)
    elif canal == "microfone":
        desenho = _microfone(nivel)
    elif canal == "mira":
        desenho = _sismo(nivel)
    elif canal == "gatilho":
        desenho = _arcos(max(0, min(100, nivel)) / 100, faisca=nivel >= 50)
    elif canal == "tela":
        desenho = _tela(nivel)
    else:
        desenho = ""
    frase = leitura.get("frase")
    nota = (f'<span class="mk-frase{" cego" if cego else ""}">{_e(frase)}</span>'
            if isinstance(frase, str) and frase.strip() else "")
    return desenho + nota


def _pode_no_painel(o: Any, figuras: Sequence[str]) -> bool:
    return getattr(o, "tipo", "") == "ligado" and getattr(o, "canal", "") in figuras


def figuras_do_painel(opcoes: Sequence[Any], cartoes_com_acoes: Sequence[str]) -> dict[str, str]:
    saida: dict[str, str] = {}
    por_aba: dict[str, dict[str, list[Any]]] = {}
    for o in opcoes:
        if getattr(o, "cartao", ""):
            por_aba.setdefault(getattr(o, "grupo", "") or "", {}).setdefault(o.cartao, []).append(o)
    for cartoes in por_aba.values():
        sente = [j for n, j in cartoes.items() if len(j) >= 2 and n not in cartoes_com_acoes
                 and all(_pode_no_painel(o, FIGURAS_DO_QUE_SENTE) for o in j)]
        escuta = []
        for j in cartoes.values():
            chaves = [o for o in j if getattr(o, "tipo", "") == "ligado"]
            if (len(chaves) >= 2 and all(_pode_no_painel(o, FIGURAS_DO_QUE_ESCUTA) for o in chaves)
                    and any(o.canal in SO_DO_QUE_ESCUTA for o in chaves)):
                escuta.append(chaves)
        if len(sente) == 1 and len(escuta) == 1:
            saida.update({o.id: SENTE for o in sente[0]})
            saida.update({o.id: ESCUTA for o in escuta[0]})
    return saida


def vibra_com_html(mod: str, valores: Sequence[str]) -> str:
    escolhas = escolhas_do_vibra_com()
    acesos = set(valores) or {escolhas[-1][0]}
    botoes = "".join(
        f'<button type="button" class="mk-op{" on" if v in acesos else ""}" '
        f'aria-pressed="{"true" if v in acesos else "false"}" data-gesto="{GESTO_DO_VIBRA_COM}" '
        f'data-v="{_a(mod)}:{v}">{_e(r)}</button>' for v, r in escolhas)
    return botoes


def _par_da_faixa(o: OpcaoDaJanela) -> str:
    selo = _selo_do_jogo(o) if o.do_jogo else ""
    return (f'<div class="mk-par" id="{PEDACO}op-{_a(o.id)}"{_dica_da_linha(o)}>'
            f'<span>{_e(o.rotulo)}</span>{selo}{_controle_da_opcao(o)}</div>')


def _quadro_da_luz(juntas: Sequence[OpcaoDaJanela], painel: Painel, classe: str) -> str:
    ligada = {o.canal: bool(o.valor) for o in juntas}
    apagada = "" if any(ligada.values()) else " apagada"
    sem = "".join(f" sem-{c}" for c in CANAIS_DA_LUZ if c in ligada and not ligada[c])
    figura = figura_da_luz(painel.estado, dict(painel.tintas), ligada.get("luz", False),
                           ligada.get("leds", False))
    return (f'<div class="mk-q mk-q-sente mk-q-luz{classe}{apagada}{sem}">'
            f'{"".join(_chave_da_fileira(o, trilha=False) for o in juntas)}'
            f'<div class="mk-fig" id="{PEDACO}figura-{_a(juntas[0].id)}">{figura}</div></div>')


def _quadros_que_sentem(sente: Sequence[OpcaoDaJanela], painel: Painel) -> str:
    juntas = [o for o in sente if o.canal in CANAIS_DA_LUZ]
    grupos: list[list[OpcaoDaJanela]] = []
    for o in sente:
        if o.canal not in CANAIS_DA_LUZ:
            grupos.append([o])
        elif o is juntas[0]:
            grupos.append(juntas)
    ultima = grupos[len(grupos) - len(grupos) % 3:] if len(grupos) % 3 == 2 else []

    def classe(g: list[OpcaoDaJanela]) -> str:
        if not any(g is u for u in ultima):
            return ""
        if any(u is juntas for u in ultima):
            return " mk-dobro" if g is juntas else ""
        return " mk-meia"
    return "".join(
        _quadro_da_luz(g, painel, classe(g)) if g is juntas else _quadro_que_sente(g[0], painel, classe(g))
        for g in grupos)


def _quadro_que_sente(o: OpcaoDaJanela, painel: Painel, classe: str = "") -> str:
    forca, lados = ((painel.forcas.get(o.canal, 0.0), lados_do_estado(painel.estado).get(o.canal))
                    if o.valor else (0.0, None))
    return (f'<div class="mk-q mk-q-sente{classe}{"" if o.valor else " apagada"}">'
            f'{_chave_da_fileira(o, trilha=False)}<div class="mk-fig" id="{PEDACO}figura-{_a(o.id)}">'
            f'{figura_do_que_sente(o.canal, forca, lados)}'
            "</div></div>")


def _quadro_que_escuta(o: OpcaoDaJanela) -> str:
    return (f'<div class="mk-q mk-q-escuta{"" if o.valor else " apagada"}">'
            f'{_chave_da_fileira(o, trilha=False)}<div class="mk-fig" id="{PEDACO}figura-{_a(o.id)}">'
            f'{figura_do_que_escuta(o.canal, o.leitura if o.valor else None)}</div></div>')


def _pe_do_vibra_com(escuta: Sequence[OpcaoDaJanela], painel: Painel) -> str:
    som = next((o for o in escuta if o.canal == "som"), None)
    if som is None:
        return ""
    frase = f"{som.rotulo} {ROTULO_DO_VIBRA_COM}"
    return (f'<div class="mk-pe"><span>{_e(frase)}</span><span class="mk-seg" id="{ID_DO_VIBRA_COM}" '
            f'role="group" aria-label="{_a(frase)}">{vibra_com_html(som.mod, painel.vibra_com)}</span></div>')


def _painel_html(itens: Sequence[OpcaoDaJanela], acoes_de: Mapping[str, str],
                 painel: Painel) -> str:
    figuras = figuras_do_painel(itens, [n for n, html in acoes_de.items() if html])
    if not figuras:
        return ""
    sente = [o for o in itens if figuras.get(o.id) == SENTE]
    escuta = [o for o in itens if figuras.get(o.id) == ESCUTA]
    nome_sente, nome_escuta = sente[0].cartao, escuta[0].cartao
    resto = [o for o in itens if o.id not in figuras]
    acoes = "".join(f'<span class="mj-ct-pe mk-acoes" id="{id_do_cartao(n)}">{html}</span>'
                    for n, html in acoes_de.items() if html and n in {o.cartao for o in itens})
    arquivos = "".join(_par_da_faixa(o) for o in resto if o.tipo == "importar")
    faixa = (f'<div class="mk-jogo">{"".join(_par_da_faixa(o) for o in resto if o.tipo != "importar")}'
             f'{f"""<span class="mk-dir">{arquivos}</span>""" if arquivos else ""}{acoes}</div>')
    return (f'<div class="mk">{faixa}'
            f'<section class="mk-bloco"><div class="mj-ct-tit">{_e(nome_escuta)}</div>'
            f'<div class="mk-grade-escuta">{"".join(_quadro_que_escuta(o) for o in escuta)}'
            f'</div></section><section class="mk-bloco"><div class="mj-ct-tit">{_e(nome_sente)}'
            f'</div><div class="mk-grade-sente">{_quadros_que_sentem(sente, painel)}</div></section>'
            f"{_pe_do_vibra_com(escuta, painel)}</div>")


def _so_chaves(nome: str, itens: Sequence[OpcaoDaJanela]) -> bool:
    alvo = nome.strip().casefold()
    return len(itens) >= 2 and all(
        o.tipo == "ligado" and o.rotulo.strip().casefold() != alvo and o.leitura is None
        for o in itens)


def id_do_cartao(nome: str) -> str:
    import unicodedata

    plano = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().casefold()
    return f"{PEDACO}acoes-c-" + (re.sub(r"[^a-z0-9]+", "-", plano).strip("-") or "cartao")


TITULO_DE_TODO_ESTILO = "Todo estilo"
COLUNAS_DOS_CARTOES = 5
CABE_NO_PE = 2
TIPOS_DO_PE = frozenset({"escolha", "cor"})
TIPOS_DA_CABECA = frozenset({"ligado", "deslizante"})
SETA_DO_CARTAO = (
    '<svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" '
    'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<polyline points="6,3 11,8 6,13"/></svg>')


def _fatia_do_cartao(nome: str) -> str:
    return id_do_cartao(nome).removeprefix(f"{PEDACO}acoes-c-")


def _chave_do_cartao(o: OpcaoDaJanela) -> str:
    ligado = bool(o.valor)
    return (f'<span class="mj-ct-op" id="{PEDACO}op-{_a(o.id)}"{_dica_da_linha(o)}>'
            f'<span class="mj-chave{" on" if ligado else ""}" role="switch" '
            f'aria-checked="{"true" if ligado else "false"}" aria-label="{_a(o.rotulo)}" '
            f'tabindex="0" data-gesto="{GESTO_DA_OPCAO}" data-v="{_a(o.mod)}:{_a(o.id)}"'
            f"{pedido_da_chave(ligado)}></span></span>")


def _pilula_do_cartao(o: OpcaoDaJanela) -> str:
    pilula = _chave_da_fileira(o, trilha=False).replace(f' id="{PEDACO}op-{_a(o.id)}"', "", 1)
    return f'<span class="mj-ct-op" id="{PEDACO}op-{_a(o.id)}">{pilula}</span>'


def _cabe_no_pe(resto: Sequence[OpcaoDaJanela]) -> bool:
    return len(resto) <= CABE_NO_PE and all(o.tipo in TIPOS_DO_PE for o in resto)


def _pe_do_cartao(nome: str, resto: Sequence[OpcaoDaJanela]) -> str:
    if not resto:
        return ""
    if _cabe_no_pe(resto):
        return f'<div class="mj-ct-base">{_linhas_soltas(resto)}</div>'
    pilulas = "".join(_pilula_do_cartao(o) for o in resto if o.tipo == "ligado")
    guardadas = [o for o in resto if o.tipo != "ligado"]
    if not guardadas:
        return f'<div class="mj-ct-base">{pilulas}</div>'
    abre = f"mj-mais-{_fatia_do_cartao(nome)}"
    return (f'<input class="mj-ct-abre" type="checkbox" id="{abre}" hidden>'
            f'<div class="mj-ct-base">{pilulas}<label class="mj-seta" for="{abre}" '
            f'aria-label="{_a(nome)}">{SETA_DO_CARTAO}</label></div>'
            f'<div class="mj-ct-det">{_linhas_soltas(guardadas)}</div>')


def _cartao_html(nome: str, itens: Sequence[OpcaoDaJanela], acoes: str = "") -> str:
    alvo = nome.strip().casefold()
    cabeca = next((o for o in itens if o.rotulo.strip().casefold() == alvo
                   and o.tipo in TIPOS_DA_CABECA), None)
    canal = next((o.canal for o in itens if o.canal), "")
    resto = [o for o in itens if o is not cabeca]
    chave = _chave_do_cartao(cabeca) if cabeca and cabeca.tipo == "ligado" else ""
    barra = (f'<div class="mj-ct-barra" id="{PEDACO}op-{_a(cabeca.id)}"{_dica_da_linha(cabeca)}>'
             f"{_controle_da_opcao(cabeca)}</div>"
             if cabeca and cabeca.tipo == "deslizante" else "")
    extra = (f"{_nota_da_opcao(cabeca)}{_selo_do_jogo(cabeca) if cabeca.do_jogo else ''}"
             f"{_slot_da_leitura(cabeca)}" if cabeca else "")
    no_canto = (f'<span class="mj-ct-acoes" id="{id_do_cartao(nome)}">{acoes}</span>'
                if acoes else "")
    cab = (f'<div class="mj-ct-cab"><span class="mj-ct-nome">{_e(nome)}</span>{extra}'
           f"{no_canto}{chave}</div>")
    atributo = f' data-canal="{_a(canal)}"' if canal else ""
    return (f'<div class="mj-cartao"{atributo}>{cab}{barra}'
            f"{_pe_do_cartao(nome, resto)}</div>")


def _colunas_dos_cartoes(quantos: int) -> int:
    fileiras = -(-quantos // COLUNAS_DOS_CARTOES)
    return max(1, -(-quantos // max(1, fileiras)))


def _grade_de_cartoes(cartoes: Sequence[tuple[str, Sequence[OpcaoDaJanela]]],
                      acoes_de: Mapping[str, str]) -> str:
    return (f'<div class="mj-cartoes" style="--mj-col:{_colunas_dos_cartoes(len(cartoes))}">'
            + "".join(_cartao_html(n, j, acoes_de.get(n, "")) for n, j in cartoes) + "</div>")


def _grupos_de_cartoes(cartoes: Sequence[tuple[str, Sequence[OpcaoDaJanela]]],
                       acoes_de: Mapping[str, str]) -> str:
    grupos: dict[str, list[tuple[str, Sequence[OpcaoDaJanela]]]] = {"": []}
    for n, j in cartoes:
        grupos.setdefault(next((o.marca for o in j if o.marca), ""), []).append((n, j))
    if len(grupos) == 1:
        return _grade_de_cartoes(cartoes, acoes_de)
    return "".join(
        f'<section class="mj-grupo"><div class="mj-grupo-tit">{_e(marca or TITULO_DE_TODO_ESTILO)}'
        f"</div>{_grade_de_cartoes(lista, acoes_de)}</section>"
        for marca, lista in grupos.items() if lista)


def _linhas_das_opcoes(itens: Sequence[OpcaoDaJanela],
                       acoes_dos_cartoes: Mapping[str, str] | None = None,
                       painel: Painel | None = None) -> str:
    no_painel = _painel_html(itens, acoes_dos_cartoes or {}, painel) if painel else ""
    if no_painel:
        return no_painel
    partes: list[tuple[str, Any]] = []
    for o in itens:
        if o.cartao:
            if not partes or partes[-1][0] != "cartoes":
                partes.append(("cartoes", {}))
            partes[-1][1].setdefault(o.cartao, []).append(o)
            continue
        if not partes or partes[-1][0] != "soltas":
            partes.append(("soltas", []))
        partes[-1][1].append(o)
    saida = []
    for tipo, corpo in partes:
        if tipo == "soltas":
            saida.append(_linhas_soltas(corpo))
            continue
        acoes_de = acoes_dos_cartoes or {}
        fileiras = [(n, j) for n, j in corpo.items() if _so_chaves(n, j) and not acoes_de.get(n)]
        cartoes = [(n, j) for n, j in corpo.items() if (n, j) not in fileiras]
        saida.extend(_fileira_de_chaves(n, j) for n, j in fileiras)
        if cartoes:
            saida.append(_grupos_de_cartoes(cartoes, acoes_de))
    return "".join(saida)


def _linhas_soltas(itens: Sequence[OpcaoDaJanela]) -> str:
    proprias = {o.da_chave for o in itens if o.tipo == "botao_acao" and o.da_chave}
    chaves = {o.id: o for o in itens if o.id in proprias and o.tipo == "ligado"}
    itens = [o for o in itens if o.id not in chaves]
    partes: list[str] = []
    apos_o_por_botao = False
    for na_grade, juntas in itertools.groupby(itens, key=_vai_na_grade):
        lista = list(juntas)
        if na_grade == "botao_acao":
            partes.append(_lados(lista, chaves))
            apos_o_por_botao = False
            continue
        if na_grade:
            grades = _grades(lista)
            partes.extend(map(_grade, grades))
            apos_o_por_botao = any(o.tipo == "por_botao" for o in grades[-1])
            continue
        if apos_o_por_botao and lista[0].tipo == "deslizante":
            partes.append(_secao_da_opcao(lista.pop(0)))
        partes.extend(map(_linha_da_opcao, lista))
        apos_o_por_botao = False
    return "".join(partes)


def _secao_da_opcao(o: OpcaoDaJanela) -> str:
    return (f'<div class="ky-sec" id="{PEDACO}op-{_a(o.id)}"{_dica_da_linha(o)}><div class="ky-rot">'
            f'<span>{_e(o.rotulo)}</span>{_nota_da_opcao(o)}</div>{_controle_da_opcao(o)}</div>')


def _aba_da_pagina(n: int, pagina: tuple[str, str], aberta: bool, mod: str) -> tuple[str, str]:
    rotulo, area = pagina
    radio = _radio_da_aba(n, rotulo, "", mod, valor=ABA_DA_PAGINA, marcada=aberta)
    return (f'{radio}<label for="mj-aba-{n}">{_e(rotulo)}</label>',
            f'<div class="mj-tela" id="{PEDACO}tela-{n}">{area}</div>')


def _abas_das_opcoes(opcoes: Sequence[OpcaoDaJanela], aba: str, mod: str = "",
                     pagina: tuple[str, str] | None = None, abas: Sequence[str] = ()) -> str:
    grupos = _grupos_das_opcoes(opcoes)
    grupos = {n: grupos[n] for n in em_ordem(list(grupos), abas)}
    if len(grupos) < 2 and pagina is None:
        return _cartoes_das_opcoes(opcoes)
    if pagina is not None and list(grupos) == [""]:
        grupos = {"Opções": grupos[""]}
    aberta, da_pagina = _aba_aberta(aba, list(grupos), pagina[0] if pagina else None)
    telas = []
    for n, (nome, itens) in enumerate(grupos.items()):
        chave, linhas = chave_da_aba(nome, itens)
        telas.append((
            f'{_radio_da_aba(n, nome, aberta, mod)}'
            f'<label for="mj-aba-{n}">{_e(nome)}{_bolinha_da_aba(n, chave)}</label>',
            f'<div class="mj-tela" id="{PEDACO}tela-{n}">{_linhas_da_aba(n, linhas, chave)}</div>'))
    if pagina is not None:
        telas.append(_aba_da_pagina(len(telas), pagina, da_pagina, mod))
    return cartao_das_abas(telas)


PEDACOS_DO_AGORA = ("conexoes", "controle", "nivel", "clima", "perfil", "linhas",
                    "aparelhos")
GESTO_DO_CONTROLE_VIVO = "controle-vivo-da-modificacao"
NIVEL_MAXIMO = 10
SEM_VALOR = "—"
DICA_DO_PARAR = "A extensão para na hora. Os ajustes ficam guardados."
GESTO_DO_PARAR = "parar-tudo-da-modificacao"
GESTO_DA_CHAVE_DA_EXTENSAO = "chave-da-modificacao"
DICA_DA_CHAVE_LIGADA = "Ligada. Desligar faz a extensão parar na hora e ficar parada."
DICA_DA_CHAVE_DESLIGADA = "Desligada: a extensão fica parada. Ligar volta a agir."
PALAVRA_DO_ESTADO = {"ligado": "Ligado", "procurando": "Procurando", "desligado": "Desligado",
                     "falhou": "Falhou", "esperando": "Esperando o aceite"}
COR_DO_ESTADO = {"ligado": "verde", "procurando": "amarelo", "desligado": "mudo",
                 "falhou": "laranja", "esperando": "laranja"}
_TRACO_DO_ICONE = ('viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" '
                   'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"')
ICONE_DO_TRANSPORTE = {
    "usb": ('<rect x="4" y="8" width="11" height="8" rx="1.5"/><rect x="15" y="9.5" width="5" '
            'height="5" rx=".6"/><line x1="17" y1="11" x2="17" y2="13"/>'
            '<line x1="7" y1="12" x2="12" y2="12"/>'),
    "bluetooth": '<polyline points="7,7 17,16 12,20 12,4 17,8 7,17"/>',
    "rede": ('<path d="M3 9.5a13 13 0 0 1 18 0"/><path d="M6 13a8.5 8.5 0 0 1 12 0"/>'
             '<path d="M9 16.5a4 4 0 0 1 6 0"/><circle cx="12" cy="19.5" r=".8"/>'),
    "local": ('<rect x="3" y="4" width="18" height="14" rx="2"/><line x1="3" y1="8" x2="21" y2="8"/>'
              '<line x1="8" y1="21" x2="16" y2="21"/>'),
}
ICONE_DO_APARELHO = ('<rect x="7" y="3" width="10" height="18" rx="5"/><path d="M3 9 q-1.5 3 0 6"/>'
                     '<path d="M21 9 q1.5 3 0 6"/>')


def icone_html(desenho: str, cor: str) -> str:
    return f'<svg class="ic c-{cor}" {_TRACO_DO_ICONE}>{desenho}</svg>'


def estado_html(estado: str) -> str:
    cor = COR_DO_ESTADO.get(estado, "mudo")
    return f'<span class="est est-{cor}"><i></i>{PALAVRA_DO_ESTADO.get(estado, SEM_VALOR)}</span>'


def bateria_html(bateria: Any) -> str:
    if isinstance(bateria, bool) or not isinstance(bateria, int):
        return ""
    return (f'<span class="bat" data-dica="Bateria {bateria}%">'
            f'<i style="width:{max(0, min(100, bateria))}%"></i></span>')


def _forca_html(forca: Any) -> str:
    if isinstance(forca, bool) or not isinstance(forca, (int, float)):
        return ""
    f = max(0.0, min(1.0, float(forca)))
    return (f'<span class="vivo" data-dica="Força agora: {round(f * 100)}%">'
            f'<svg viewBox="0 0 120 18" preserveAspectRatio="none" aria-hidden="true">'
            f'<path d="M0 9 Q7.5 {9 - 8 * f:.1f} 15 9 T30 9 T45 9 T60 9 T75 9 T90 9 T105 9 T120 9"/>'
            "</svg></span>")


def itens_do_estado(estado: Mapping[str, Any] | None, chave: str) -> list[dict[str, Any]]:
    bruto = estado.get(chave) if estado else None
    if not isinstance(bruto, list):
        return []
    return [x if isinstance(x, dict) else {"nome": str(x)} for x in bruto]


class Liga(NamedTuple):
    mod: str
    liga: str
    ligada: bool
    escolha: str = ""
    escolhida: str = ""


def _nomes_da_conexao(c: Mapping[str, Any], liga: Liga) -> list[str]:
    nomes = c.get("escolhas")
    if not liga.escolha or not liga.ligada or not isinstance(nomes, list):
        return []
    nomes = [n for n in nomes if isinstance(n, str)]
    return nomes if len(nomes) >= 2 else []


def _escolhido_da_conexao(c: Mapping[str, Any], liga: Liga) -> str:
    return liga.escolhida or str(c.get("escolha") or "")


def _escolhas_da_conexao_html(c: Mapping[str, Any], liga: Liga) -> str:
    nomes = _nomes_da_conexao(c, liga)
    if not nomes:
        return ""
    atual = _escolhido_da_conexao(c, liga)
    botoes = "".join(
        f'<button class="cx-escolha{" marcada" if n == atual else ""}" '
        f'aria-pressed="{"true" if n == atual else "false"}" data-gesto="{GESTO_DA_OPCAO}" '
        f'data-v="{_a(liga.mod)}:{_a(liga.escolha)}:{_a(n)}">{_e(n)}</button>'
        for n in nomes)
    return f'<div class="cx-escolhas">{botoes}</div>'


def _conexao_html(c: Mapping[str, Any], liga: Liga | None = None) -> str:
    estado = str(c.get("estado") or "ligado")
    motivo = c.get("motivo")
    dica = f' data-dica="{_a(motivo)}"' if isinstance(motivo, str) and motivo else ""
    desenho = ICONE_DO_TRANSPORTE.get(str(c.get("transporte")), ICONE_DO_TRANSPORTE["local"])
    conteudo = (f'{icone_html(desenho, COR_DO_ESTADO.get(estado, "mudo"))}'
                f'<span class="cx-rot">{_e(c.get("tipo") or c.get("id") or SEM_VALOR)}</span>')
    if liga is None:
        return f'<div class="cx-linha"{dica}>{conteudo}{estado_html(estado)}</div>'
    fechavel = estado == "ligado" and bool(_nomes_da_conexao(c, liga))
    marcada = "true" if liga.ligada else "false"
    linha = (f'<div class="cx-linha cx-liga{" marcada" if liga.ligada else ""}"{dica} '
             f'role="switch" aria-checked="{marcada}" data-gesto="{GESTO_DA_OPCAO}" '
             f'data-v="{_a(liga.mod)}:{_a(liga.liga)}"{pedido_da_chave(liga.ligada)}>{conteudo}'
             f'{"" if fechavel else estado_html(estado)}</div>')
    if not fechavel:
        return linha + _escolhas_da_conexao_html(c, liga)
    cor = COR_DO_ESTADO.get(estado, "mudo")
    escolhido = (f'<button type="button" class="cx-escolhido est est-{cor}" aria-expanded="false">'
                 f"<i></i><span>{_e(_escolhido_da_conexao(c, liga) or SEM_VALOR)}</span></button>")
    return (f'<div class="cx-com-escolhas" data-cx="{_a(liga.mod)}:{_a(liga.liga)}">'
            f'<div class="cx-par">{linha}{escolhido}</div>'
            f"{_escolhas_da_conexao_html(c, liga)}</div>")


class ComoEsta(NamedTuple):
    ativo: bool
    cor: str
    vivo: str
    fora: str


def como_esta(ap: Mapping[str, Any]) -> ComoEsta:
    estado = "desligado" if ap.get("ligado") is False else str(ap.get("estado") or "ligado")
    if estado == "ligado":
        return ComoEsta(True, "acessorio", _forca_html(ap.get("forca")), "")
    return ComoEsta(False, COR_DO_ESTADO.get(estado, "mudo"), estado_html(estado), " fora")


_TRACO_DO_PAR = ('viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" '
                 'stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"')
ICONE_DA_FORCA = '<path d="M1.5 8 q1.6 -5 3.2 0 t3.2 0 t3.2 0 t3.2 0"/>'


def _icone_da_bateria(carga: int) -> str:
    return (f'<rect x="1" y="4.5" width="12" height="7" rx="1.6"/><path d="M15 7v2"/>'
            f'<rect x="2.6" y="6.1" width="{8.8 * carga / 100:.1f}" height="3.8" rx=".6" '
            'fill="currentColor" stroke="none"/>')


def _par_html(classe: str, desenho: str, numero: int) -> str:
    return (f'<span class="ap-par {classe}"><svg class="ic" {_TRACO_DO_PAR}>{desenho}</svg>'
            f"<b>{numero}%</b></span>")


def bateria_em_numero_html(bateria: Any) -> str:
    if isinstance(bateria, bool) or not isinstance(bateria, int):
        return ""
    carga = max(0, min(100, bateria))
    return _par_html("ap-bateria", _icone_da_bateria(carga), carga)


def forca_em_numero_html(forca: Any) -> str:
    if isinstance(forca, bool) or not isinstance(forca, (int, float)):
        return ""
    return _par_html("ap-forca", ICONE_DA_FORCA, round(max(0.0, min(1.0, float(forca))) * 100))


def _aparelho_html(ap: Mapping[str, Any]) -> str:
    como = como_esta(ap)
    medidas = bateria_em_numero_html(ap.get("bateria")) + (
        forca_em_numero_html(ap.get("forca")) if como.ativo else como.vivo)
    return (f'<div class="ap{como.fora}">{icone_html(ICONE_DO_APARELHO, como.cor)}'
            f'<span class="ap-nome">{_e(ap.get("nome") or SEM_VALOR)}</span>{medidas}</div>')


def palavra_do_modo_que_cala(modo: str) -> str:
    from hefesto_dualsense4unix.core import modos

    achado = modos.POR_SERVICO.get(modo)
    if achado is None:
        return ""
    return f"Modo {achado.rotulo}" if modo == modos.NO_SERVICO_NATIVO else achado.rotulo


def calada_do_estado(estado: Mapping[str, Any] | None) -> str:
    ao = (estado or {}).get("ao_vivo")
    calada = ao.get("calada") if isinstance(ao, Mapping) else None
    return calada if isinstance(calada, str) and palavra_do_modo_que_cala(calada) else ""


def _topo_do_agora(vivo: bool, processo: str, porque: str, calada: str = "") -> str:
    if vivo and calada:
        return (f'<span class="ja-srv est est-laranja"><i></i>'
                f'{_e(palavra_do_modo_que_cala(calada))}</span>')
    palavra, cor = PROCESSO.get(processo, ("", ""))
    if vivo or not palavra:
        return f'<span class="ja-srv">{"Ligada" if vivo else "Parada"}</span>'
    dica = " ".join(x for x in (porque, dica_de_tentar(processo)) if x)
    atributo = f' data-dica="{_a(dica)}"' if dica else ""
    return f'<span class="ja-srv est est-{cor}"{atributo}><i></i>{palavra}</span>'


def agora_html(pedacos: Sequence[str], estado: Mapping[str, Any] | None, *, processo: str = "",
               porque: str = "", gestao: Gestao | None = None,
               ligas: Mapping[str, Liga] | None = None, vivo: cv.Vivo | None = None,
               mod: str = "", ultimas: Sequence[Ultima] | None = None,
               agora_em: str | None = None) -> str:
    if em_faixa(pedacos, agora_em) and not ligas:
        return faixa_html(pedacos, estado, processo=processo, porque=porque, ultimas=ultimas)
    ligada = bool(estado and estado.get("ligado") is True)
    calada = calada_do_estado(estado) if ligada else ""
    titulo = "Conexão" if ligas else "Agora"
    linhas = [f'<div class="ja-ag-topo"><span class="pc-sub">{titulo}</span>'
              f"{_topo_do_agora(ligada, processo, porque, calada)}</div>"]
    declarados = [x for x in PEDACOS_DO_AGORA if x in pedacos]
    for pedaco in declarados:
        if pedaco == "conexoes":
            itens = "".join(_conexao_html(c, (ligas or {}).get(str(c.get("id"))))
                            for c in itens_do_estado(estado, pedaco))
            linhas.append(f'<div class="ja-cxs" data-agora="{pedaco}">'
                          f'{itens or f"""<div class="cx-linha vazia"><span class="cx-rot">{SEM_VALOR}</span></div>"""}'
                          "</div>")
            if len(declarados) > 1:
                linhas.append('<div class="ja-sep"></div>')
        elif pedaco == "nivel":
            nivel = estado.get("nivel") if ligada and estado else None
            nivel = nivel if isinstance(nivel, int) and not isinstance(nivel, bool) else None
            numero = (f"<b>{nivel}</b><span>/ {NIVEL_MAXIMO}</span>" if nivel is not None
                      else f"<b>{SEM_VALOR}</b>")
            degraus = "".join(f'<i class="{"on" if nivel is not None and n <= nivel else ""}">'
                              "</i>" for n in range(1, NIVEL_MAXIMO + 1))
            linhas.append(
                '<div class="ja-nivel-caixa" data-agora="nivel"><div class="ja-nivel-linha">'
                f'<span class="ja-rot">Nível</span><span class="ja-nivel">{numero}</span></div>'
                f'<div class="ja-degraus">{degraus}</div></div>')
        elif pedaco == "controle":
            o_vivo = vivo or cv.Vivo()
            linhas.append(f'<div class="cv-controle" data-agora="controle">'
                          f'{cv.chips_html(o_vivo, GESTO_DO_CONTROLE_VIVO, mod)}'
                          f'{cv.lugar_html(o_vivo)}</div>')
        elif pedaco == "clima":
            o_vivo = vivo or cv.Vivo()
            curva = (cv.clima_html(o_vivo.clima, o_vivo.limiar) if ligada
                     else f'<span class="cv-clima-vazio">{SEM_VALOR}</span>')
            linhas.append('<div class="cv-clima-linha" data-agora="clima"><span class="ja-rot">'
                          f'Clima</span>{curva}</div>')
        elif pedaco == "perfil":
            perfil = estado.get("perfil") if ligada and estado else None
            texto = _e(perfil) if isinstance(perfil, str) and perfil.strip() else SEM_VALOR
            linhas.append('<div class="ja-perfil-linha" data-agora="perfil"><span class="ja-rot">'
                          f'Perfil</span><span class="ja-perfil-nome">{texto}</span></div>')
        elif pedaco == "linhas":
            linhas.append(_linhas_do_agora_html(estado if ligada and not calada else None))
        else:
            itens = (aparelhos_na_coluna_html(gestao) if gestao and not gestao.aparelhos.grupo
                     else "".join(_aparelho_html(a) for a in itens_do_estado(estado, pedaco)))
            vazio = (f'<div class="ap vazio">{icone_html(ICONE_DO_APARELHO, "mudo")}'
                     f'<span class="ap-nome">{SEM_VALOR}</span></div>')
            linhas.append(f'<div class="ja-aps" data-agora="aparelhos">{itens or vazio}</div>')
    return "".join(linhas)


PEDACOS_DA_COLUNA = ("conexoes", "aparelhos", "nivel", "clima")
PALAVRA_DA_SITUACAO = {"tocando": ("Tocando", "verde"), "calado": ("Calado", "laranja"),
                       "esperando": ("Esperando um jogo", "mudo")}
PALAVRA_DO_CANAL = {"haptica": "Vibração fina", "vibracao": "Motores", "gatilho": "Gatilhos",
                    "luz": "Barra de luz", "leds": "Luzes de jogador", "som": "Alto-falante",
                    "mira": "Mira", "microfone": "Microfone"}
ULTIMAS_DA_FAIXA = 3
TETO_DO_EFEITO_NA_FAIXA = 30
ABA_DO_JOGAR = "01-jogar.html"
ROTULO_DO_ABRIR_A_JOGAR = "Abrir a aba Jogar"
DICA_DO_ABRIR_A_JOGAR = "Escolha o jogo e abra-o pela aba Jogar"
BOTAO_DO_ABRIR_A_JOGAR = (
    f'<a class="btn mini" href="{ABA_DO_JOGAR}" style="margin-left:auto;height:24px;padding:0 9px;'
    f'font-size:var(--letra-1);text-decoration:none;display:inline-flex;align-items:center" '
    f'data-dica="{DICA_DO_ABRIR_A_JOGAR}">{ROTULO_DO_ABRIR_A_JOGAR}</a>')
A_TODOS = "todos"


class Ultima(NamedTuple):
    canal: str
    controle: str
    ha_ms: int
    efeito: str = ""
    valor: Mapping[str, Any] | None = None


def em_faixa(pedacos: Sequence[str], agora_em: str | None = None) -> bool:
    if agora_em is not None:
        return bool(pedacos) and agora_em == "faixa"
    return bool(pedacos) and not set(pedacos) & set(PEDACOS_DA_COLUNA)


def ultimas_do_estado(estado: Mapping[str, Any] | None) -> list[Ultima]:
    ao = (estado or {}).get("ao_vivo")
    if not isinstance(ao, Mapping):
        return []
    vivo = cv.vivo_de(estado, None)
    saida = []
    for e in ao.get("escritas") or ():
        if not isinstance(e, Mapping) or e.get("canal") not in PALAVRA_DO_CANAL:
            continue
        ha, posicao = e.get("ha_ms"), e.get("controle")
        if isinstance(ha, bool) or not isinstance(ha, int):
            continue
        if e.get("todos") is True:
            quem = A_TODOS
        elif isinstance(posicao, int) and not isinstance(posicao, bool) \
                and 0 <= posicao < len(vivo.controles):
            quem = vivo.controles[posicao].nome
        else:
            continue
        efeito = e.get("efeito")
        nome = efeito.strip() if isinstance(efeito, str) and efeito.isprintable() else ""
        saida.append(Ultima(str(e["canal"]), quem, ha, nome[:TETO_DO_EFEITO_NA_FAIXA],
                            valor_da_escrita(e)))
    return sorted(saida, key=lambda u: u.ha_ms)


def _ha_quanto(ha_ms: int) -> str:
    return "Agora" if ha_ms < 1000 else f"{ha_ms // 1000} s"


def _ultima_html(u: Ultima, novo: bool) -> str:
    canal = PALAVRA_DO_CANAL[u.canal]
    dica = f' data-dica="{_a(canal)}"' if u.efeito else ""
    return (f'<span class="fx-ev{" novo" if novo else ""}"{dica}><b>{_e(u.efeito or canal)}</b>'
            f'{_e(u.controle)}<i>{_ha_quanto(u.ha_ms)}</i></span>')


def _ultimas_html(ultimas: Sequence[Ultima]) -> str:
    itens = "".join(_ultima_html(u, n == 0) for n, u in enumerate(list(ultimas)[:ULTIMAS_DA_FAIXA]))
    return f'<div class="fx-feed" aria-live="polite">{itens}</div>' if itens else ""


def faixa_html(pedacos: Sequence[str], estado: Mapping[str, Any] | None, *, processo: str = "",
               porque: str = "", ultimas: Sequence[Ultima] | None = None) -> str:
    ligada = bool(estado and estado.get("ligado") is True)
    situacao = (estado or {}).get("situacao") if ligada else None
    frase = ""
    if isinstance(situacao, Mapping) and situacao.get("estado") in PALAVRA_DA_SITUACAO:
        palavra, cor = PALAVRA_DA_SITUACAO[str(situacao["estado"])]
        frase = str(situacao.get("frase") or "")
        pilula = f'<span class="est est-{cor} fx-pilula" data-situacao="{situacao["estado"]}">' \
                 f"<i></i>{palavra}</span>"
    elif ligada:
        pilula = '<span class="est est-verde fx-pilula"><i></i>Ligada</span>'
    else:
        palavra, cor = PROCESSO.get(processo, ("Parada", "mudo"))
        dica = " ".join(x for x in (porque, dica_de_tentar(processo)) if x)
        atributo = f' data-dica="{_a(dica)}"' if dica else ""
        pilula = f'<span class="est est-{cor} fx-pilula"{atributo}><i></i>{palavra}</span>'
    pares: list[tuple[str, str]] = []
    for pedaco in pedacos:
        if not ligada or not estado:
            break
        if pedaco == "linhas":
            pares += [(str(x.get("rotulo")), str(x.get("valor")))
                      for x in itens_do_estado(estado, "linhas")
                      if isinstance(x.get("rotulo"), str) and isinstance(x.get("valor"), str)]
        elif pedaco == "perfil" and isinstance(estado.get("perfil"), str) \
                and estado["perfil"].strip():
            pares.append(("Perfil", estado["perfil"]))
    texto_dos_pares = "".join(f'<span class="fx-par"><span>{_e(r)}</span>{_e(v)}</span>'
                              for r, v in pares)
    estado_da_situacao = situacao.get("estado") if isinstance(situacao, Mapping) else None
    feed = ""
    if "controle" in pedacos and ligada and estado_da_situacao != "calado":
        feed = _ultimas_html(ultimas if ultimas is not None else ultimas_do_estado(estado))
    botao = BOTAO_DO_ABRIR_A_JOGAR if ligada and estado_da_situacao == "esperando" else ""
    if trilhas_do_estado(estado) is not None:
        pilula, frase, texto_dos_pares, feed = "", "", "", ""
    linha1 = f'<div class="fx-l1">{_e(frase)}</div>' if frase else ""
    linha2 = f'<div class="fx-l2">{texto_dos_pares}{botao}</div>' if texto_dos_pares or botao else ""
    oque = f'<div class="fx-oque">{linha1}{linha2}</div>' if pilula or linha1 or linha2 else ""
    return f"{pilula}{oque}{feed}"


def _linhas_do_agora_html(estado: Mapping[str, Any] | None) -> str:
    pares = [(x.get("rotulo"), x.get("valor")) for x in itens_do_estado(estado, "linhas")]
    itens = "".join(
        f'<div class="ja-par"><span class="ja-rot">{_e(r)}</span>'
        f'<span class="ja-par-valor">{_e(v)}</span></div>'
        for r, v in pares if isinstance(r, str) and isinstance(v, str))
    vazio = f'<div class="ja-par"><span class="ja-rot">{SEM_VALOR}</span></div>'
    return f'<div class="ja-linhas" data-agora="linhas">{itens or vazio}</div>'


def parar_tudo_html(mod: str) -> str:
    return (f'<button class="ja-parar" data-gesto="{GESTO_DO_PARAR}" data-v="{_a(mod)}" '
            f'data-dica="{DICA_DO_PARAR}"><svg viewBox="0 0 16 16" width="13" height="13">'
            '<rect x="3" y="3" width="10" height="10" rx="1.5" fill="currentColor"/></svg>'
            "Parar tudo</button>")


def chave_da_extensao_html(mod: str, ligada: bool, dica_propria: str = "") -> str:
    dica = dica_propria or (DICA_DA_CHAVE_LIGADA if ligada else DICA_DA_CHAVE_DESLIGADA)
    return (f'<span class="mj-chave ja-chave{" on" if ligada else ""}" role="switch" '
            f'aria-checked="{"true" if ligada else "false"}" aria-label="{_a(dica)}" '
            f'data-gesto="{GESTO_DA_CHAVE_DA_EXTENSAO}" data-v="{_a(mod)}" '
            f'data-ligado="{"0" if ligada else "1"}" data-dica="{_a(dica)}"></span>')


def _arranjo_c(nome: str, ajustes: str, *, mod: str, agora: Sequence[str],
               estado: Mapping[str, Any] | None, parar: str, processo: str = "",
               porque: str = "", faixa: str = "", gestao: Gestao | None = None,
               coluna: str = "", corpo: str = "", ligas: Mapping[str, Liga] | None = None,
               vivo: cv.Vivo | None = None, ultimas: Sequence[Ultima] | None = None,
               agora_em: str | None = None, jogo: str = "", selos: str = "") -> str:
    no_alto = not coluna and em_faixa(agora, agora_em)
    tem_coluna = bool(agora or coluna) and not no_alto
    if no_alto:
        miolo = agora_html(agora, estado, processo=processo, porque=porque, vivo=vivo, mod=mod,
                           ultimas=ultimas, agora_em=agora_em)
        coluna = f'<div class="ja-faixa-estado" id="mod-agora">{miolo}</div>'
    else:
        miolo = coluna or (agora_html(agora, estado, processo=processo, porque=porque,
                                      gestao=gestao, ligas=ligas, vivo=vivo, mod=mod,
                                      agora_em=agora_em)
                           if agora else "")
        coluna = f'<div class="ja-agora" id="mod-agora">{miolo}</div>' if tem_coluna else ""
    opcoes = f'<div class="ja-opcoes">{ajustes}</div>' if ajustes else ""
    classe = ("ja-corpo" + ("" if tem_coluna else " sem-agora")
              + (" com-estado" if no_alto else "")
              + (" com-faixa" if faixa and (tem_coluna or ajustes) else "")
              + (" com-selos" if selos else "")
              + (f" {corpo}" if corpo else ""))
    return f'''    <div class="tn-topo ja-topo">
      {titulo_da_extensao_html(nome, jogo)}{parar}
      {_o_x(mod)}
    </div>{selos}
    <div class="{classe}">
      {coluna}
      {opcoes}
      {faixa}
    </div>'''


def _o_x(mod: str) -> str:
    x = f'<a class="tn-x" href="#" data-dica="Fechar"{_o_fecho(mod)}>\u00d7</a>'
    return f'<span class="mj-fecho" id="mod-fecho">{x}</span>' if mod else x


VAZIO_DA_JANELA = '<div class="ext-vazia">Esta extensão não tem opções para ajustar.</div>'


class PaginaDaJanela(NamedTuple):
    html: str
    rotulo: str
    altura: int
    recusa: str = ""


GESTO_DA_PAGINA = "mensagem-da-pagina-da-modificacao"
CAMPO_DA_RESPOSTA = "mod-pagina-resposta"
TETO_DA_MENSAGEM_DA_PAGINA = 64_000
MENSAGENS_DA_PAGINA_POR_SEGUNDO = 30
PRAZO_DA_PAGINA_MS = 3000
CSP_DA_PAGINA = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                 "img-src data:; font-src data:; media-src data:; form-action 'none'; "
                 "base-uri 'none'")
CORES_DA_PAGINA = ("--app-bg", "--panel", "--elevated", "--fg", "--texto-suave", "--texto-mudo",
                   "--comment", "--linha", "--border-sutil", "--border-forte", "--sel-bg",
                   "--purple", "--pink", "--cyan", "--green", "--orange", "--red", "--yellow",
                   "--fundo-da-pagina")
_DOCTYPE = re.compile(r"\A\s*<!doctype[^>]*>", re.I)
_DENTRO_DA_PAGINA = """(function(){
  var serie = 0, esperas = {};
  function vestir(d){
    var r = document.documentElement, c = d.cores || {};
    Object.keys(c).forEach(function(k){ if(c[k]) r.style.setProperty(k, c[k]); });
    r.dataset.tema = d.tema === 'claro' ? 'claro' : 'escuro';
  }
  window.addEventListener('message', function(ev){
    if(ev.source !== window.parent) return;
    var d = ev.data;
    if(!d || typeof d !== 'object') return;
    if(d.hefesto === 'tema'){ vestir(d); return; }
    if(d.hefesto !== 'resposta') return;
    var e = esperas[d.n];
    if(!e) return;
    delete esperas[d.n];
    clearTimeout(e[2]);
    if(d.ok) e[0](d.dados); else e[1](new Error(d.erro || 'A extensão não respondeu.'));
  });
  window.hefesto = Object.freeze({enviar: function(dados){
    return new Promise(function(ok, falha){
      serie += 1;
      var n = serie;
      esperas[n] = [ok, falha, setTimeout(function(){
        if(esperas[n]){ delete esperas[n]; falha(new Error('A extensão não respondeu.')); }
      }, %(prazo)d)];
      window.parent.postMessage({hefesto: 'mensagem', n: n, dados: dados}, '*');
    });
  }});
})();"""
BASE_DA_PAGINA = '<base href="about:srcdoc">'
_BASE_DA_PAGINA = (f":root{{{raiz_do_topo(ESCALA_DA_LETRA)}}}"
                   "html,body{margin:0;background:transparent;color:var(--fg,#f8f8f2);"
                   "font:var(--letra-1)/1.45 system-ui,sans-serif}")


def documento_da_pagina(html: str) -> str:
    return ('<!doctype html><meta charset="utf-8">'
            f"{BASE_DA_PAGINA}"
            f'<meta http-equiv="Content-Security-Policy" content="{CSP_DA_PAGINA}">'
            f"<style>{_BASE_DA_PAGINA}</style>"
            f"<script>{_DENTRO_DA_PAGINA % {'prazo': PRAZO_DA_PAGINA_MS}}</script>"
            + _DOCTYPE.sub("", html, count=1))


def pagina_html(mod: str, pagina: PaginaDaJanela) -> str:
    if pagina.recusa:
        return (f'<div class="mj-pagina" id="mod-pagina" data-dica="{_a(pagina.rotulo)}">'
                f'<p class="mj-pagina-recusa">{_e(pagina.recusa)}</p></div>')
    quadro = (f'<iframe class="mj-pagina-quadro" sandbox="allow-scripts" '
              f'referrerpolicy="no-referrer" aria-label="{_a(pagina.rotulo)}" data-mod="{_a(mod)}" '
              f'style="height:{int(pagina.altura)}px;--altura:{int(pagina.altura)}px" '
              f'srcdoc="{_a(documento_da_pagina(pagina.html))}"></iframe>')
    return (f'<div class="mj-pagina" id="mod-pagina" data-dica="{_a(pagina.rotulo)}">{quadro}'
            f'</div><output class="mj-pagina-resposta" data-campo="{CAMPO_DA_RESPOSTA}" '
            f'data-gesto="{GESTO_DA_PAGINA}" hidden></output>')


ROTULO_DA_FAIXA_LIGAR = "Ligar"
ESTILO_DA_PAGINA = """.mj-aba-faixa { display:flex;align-items:center;gap:10px;margin:2px 0 10px;
  padding:6px 8px 6px 12px;border:1px solid var(--orange);border-radius:8px;
  background:rgba(255,184,108,.08);color:var(--orange);font-size:var(--letra-1) }
.mj-aba-faixa .pino { width:7px;height:7px;border-radius:50%;background:var(--border-forte) }
.mj-aba-faixa .btn.mini { margin-left:auto;height:26px;padding:0 14px;font-size:var(--letra-1) }
#mod-janela .mj-pagina { margin-top:8px;border:1px solid var(--border-sutil);
  border-radius:8px;background:var(--panel);overflow:hidden }
#mod-janela .mj-pagina-quadro { display:block;width:100%;border:0;background:transparent }
#mod-janela .mj-abas > .mj-tela:has(> .mj-pagina) { display:flex;flex-direction:column }
#mod-janela .mj-abas > .mj-tela > .mj-pagina { flex:1 1 auto;min-height:0;display:flex }
#mod-janela .mj-abas > .mj-tela > .mj-pagina > .mj-pagina-quadro { height:auto !important;
  max-height:var(--altura);flex:1 1 auto }
#mod-janela .mj-pagina-recusa { margin:0;padding:10px 12px;color:var(--texto-suave) }
#diario .lc-linha { grid-template-columns:110px minmax(0,1fr);min-height:34px }
#diario .tn-cx { width:720px }
#diario .tn-corpo { overflow-y:auto }
"""
_FORA_DA_PAGINA = """(function(){
  if(window.__hefPaginaDaExtensao) return;
  window.__hefPaginaDaExtensao = true;
  var TETO = %(teto)d, POR_SEGUNDO = %(por_segundo)d;
  var GESTO = '%(gesto)s', CORES = %(cores)s;
  var janela = [], fila = {}, serie = 0, lida = '';
  function quadros(){
    return Array.prototype.slice.call(document.querySelectorAll('iframe.mj-pagina-quadro'));
  }
  function responder(q, n, ok, dados, erro){
    try{
      q.contentWindow.postMessage({hefesto: 'resposta', n: n, ok: ok, dados: dados, erro: erro}, '*');
    }catch(e){}
  }
  function claro(cor){
    var m = /rgba?\\(\\s*(\\d+)[,\\s]+(\\d+)[,\\s]+(\\d+)/.exec(cor || '');
    if(!m) return false;
    return (0.2126 * m[1] + 0.7152 * m[2] + 0.0722 * m[3]) / 255 > 0.5;
  }
  function vestir(q){
    var est = getComputedStyle(document.documentElement), cores = {};
    CORES.forEach(function(k){ cores[k] = est.getPropertyValue(k).trim(); });
    var tema = claro(getComputedStyle(document.body).backgroundColor) ? 'claro' : 'escuro';
    try{ q.contentWindow.postMessage({hefesto: 'tema', cores: cores, tema: tema}, '*'); }catch(e){}
  }
  document.addEventListener('load', function(ev){
    var q = ev.target;
    if(q && q.classList && q.classList.contains('mj-pagina-quadro')) vestir(q);
  }, true);
  new MutationObserver(function(){ quadros().forEach(vestir); }).observe(
    document.documentElement,
    {attributes: true, attributeFilter: ['class', 'style', 'data-theme', 'data-tema']});
  window.addEventListener('message', function(ev){
    var q = quadros().find(function(x){ return x.contentWindow === ev.source; });
    var d = ev.data;
    if(!q || !d || typeof d !== 'object' || d.hefesto !== 'mensagem') return;
    var dados = d.dados === undefined ? null : d.dados, texto;
    try{ texto = JSON.stringify(dados); }catch(e){
      responder(q, d.n, false, null, 'A mensagem não é JSON.'); return;
    }
    if(texto.length > TETO){ responder(q, d.n, false, null, 'A mensagem passa de 64 KB.'); return; }
    var agora = Date.now();
    janela = janela.filter(function(t){ return agora - t < 1000; });
    if(janela.length >= POR_SEGUNDO){
      responder(q, d.n, false, null, 'Mais de 30 mensagens por segundo.'); return;
    }
    var h = window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.hefesto;
    if(!h){ responder(q, d.n, false, null, 'A janela não está ligada ao serviço.'); return; }
    janela.push(agora);
    serie += 1;
    fila[serie] = {q: q, n: d.n};
    h.postMessage(JSON.stringify({gesto: GESTO, v: q.dataset.mod,
                                  pagina: location.pathname.split('/').pop(),
                                  valor: JSON.stringify({n: serie, dados: dados})}));
  });
  function chegou(){
    var el = document.querySelector('output.mj-pagina-resposta');
    var t = el ? el.textContent : '';
    if(!t || t === lida) return;
    lida = t;
    var r;
    try{ r = JSON.parse(t); }catch(e){ return; }
    var f = r && fila[r.n];
    if(!f) return;
    delete fila[r.n];
    responder(f.q, f.n, !!r.ok, r.dados === undefined ? null : r.dados, r.erro || '');
  }
  new MutationObserver(chegou).observe(
    document.body, {subtree: true, childList: true, characterData: true});
})();"""
SCRIPT_DA_PAGINA = _FORA_DA_PAGINA % {
    "teto": TETO_DA_MENSAGEM_DA_PAGINA, "por_segundo": MENSAGENS_DA_PAGINA_POR_SEGUNDO,
    "gesto": GESTO_DA_PAGINA, "cores": json.dumps(CORES_DA_PAGINA)}
GESTO_DO_CANCELAR = "cancelar-modificacao"


def _o_fecho(mod: str) -> str:
    return f' data-gesto="{GESTO_DO_CANCELAR}" data-v="{_a(mod)}"' if mod else ""


PEDACO = "mod-"
_SEM_FECHO = frozenset({"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
                        "source", "track", "wbr"})
_ABA_MARCADA = re.compile(r'(<input type="radio" name="mj-aba"[^>]*? id="mj-aba-\d+") checked>')
_BARRA_DO_LIVRE = re.compile(r'<div class="mj-trilho.*?</output></div>', re.S)


class Pedaco(NamedTuple):
    miolo: str
    proprio: str
    pai: str


class _Cortador(HTMLParser):
    def __init__(self, html: str) -> None:
        super().__init__(convert_charrefs=False)
        self.linhas = [0]
        for n, letra in enumerate(html):
            if letra == "\n":
                self.linhas.append(n + 1)
        self.pilha: list[tuple[str, str]] = []
        self.abertos: dict[str, tuple[int, str]] = {}
        self.cortes: dict[str, tuple[int, int, str]] = {}
        self.feed(html)
        self.close()

    def _onde(self) -> int:
        linha, coluna = self.getpos()
        return self.linhas[linha - 1] + coluna

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SEM_FECHO:
            return
        ident = next((v for k, v in attrs if k == "id"), None) or ""
        ident = ident if ident.startswith(PEDACO) else ""
        if ident:
            pai = next((i for _t, i in reversed(self.pilha) if i), "")
            self.abertos[ident] = (self._onde() + len(self.get_starttag_text() or ""), pai)
            self.cortes[ident] = (0, 0, pai)
        self.pilha.append((tag, ident))

    def handle_endtag(self, tag: str) -> None:
        if tag in _SEM_FECHO or all(t != tag for t, _i in self.pilha):
            return
        while self.pilha:
            aberta, ident = self.pilha.pop()
            if ident:
                inicio, pai = self.abertos.pop(ident)
                self.cortes[ident] = (inicio, self._onde(), pai)
            if aberta == tag:
                break


def _sem_o_que_a_pessoa_muda(html: str) -> str:
    return _BARRA_DO_LIVRE.sub("", _ABA_MARCADA.sub(r"\1>", html))


@functools.lru_cache(maxsize=8)
def pedacos_da_janela(html: str) -> tuple[str, dict[str, Pedaco]]:
    cortes = _Cortador(html).cortes

    def proprio(inicio: int, fim: int, dono: str) -> str:
        partes, onde = [], inicio
        for ini, fi, pai in sorted(cortes.values()):
            if pai == dono and inicio <= ini and fi <= fim:
                partes.append(html[onde:ini])
                onde = fi
        return _sem_o_que_a_pessoa_muda("".join(partes) + html[onde:fim])

    pedacos = {ident: Pedaco(html[ini:fi], proprio(ini, fi, ident), pai)
               for ident, (ini, fi, pai) in cortes.items() if fi >= ini}
    return proprio(0, len(html), ""), pedacos


class PinturaDaJanela:
    def __init__(self) -> None:
        self.base = ""
        self.na_tela: dict[str, Pedaco] = {}
        self.mandados: set[str] = set()

    def esquecer(self) -> None:
        self.base, self.na_tela, self.mandados = "", {}, set()

    def blocos(self, novo: str) -> dict[str, str]:
        if not novo:
            self.esquecer()
            return {}
        raiz, pedacos = pedacos_da_janela(novo)
        if not self.base or raiz != pedacos_da_janela(self.base)[0]:
            self.base, self.na_tela, self.mandados = novo, dict(pedacos), set()
            return {"#mod-janela": novo}
        cobertos: set[str] = set()
        for ident, pedaco in pedacos.items():
            velho = self.na_tela.get(ident)
            if pedaco.pai in cobertos or velho is None or velho.proprio != pedaco.proprio:
                cobertos.add(ident)
                self.na_tela[ident] = pedaco
                if pedaco.pai not in cobertos:
                    self.mandados.add(ident)
        self.mandados &= pedacos.keys()
        return {"#mod-janela": self.base,
                **{f"#{i}": self.na_tela[i].miolo for i in pedacos if i in self.mandados}}


def janela_pintada(blocos: Mapping[str, Any]) -> str:
    html = str(blocos.get("#mod-janela") or "")
    for seletor, miolo in blocos.items():
        corte = _Cortador(html).cortes.get(seletor[1:]) if seletor != "#mod-janela" else None
        if corte is not None and corte[1] >= corte[0]:
            html = html[:corte[0]] + str(miolo) + html[corte[1]:]
    return html


def maximos_do_estado(estado: Mapping[str, Any] | None) -> dict[str, float]:
    bruto = estado.get("maximos") if isinstance(estado, Mapping) else None
    if not isinstance(bruto, Mapping):
        return {}
    return {k: float(v) for k, v in bruto.items()
            if isinstance(k, str) and isinstance(v, (int, float)) and not isinstance(v, bool)}


def com_o_maximo_de_agora(o: OpcaoDaJanela, publicado: float) -> OpcaoDaJanela:
    teto = min(o.maximo, max(o.minimo + o.passo, publicado))
    try:
        acima = float(str(o.valor)) > teto
    except ValueError:
        acima = False
    return o._replace(maximo=teto, valor=f"{teto:g}" if acima else o.valor)


def com_as_curvas(opcoes: Sequence[OpcaoDaJanela]) -> list[OpcaoDaJanela]:
    por_id = {o.id: o for o in opcoes}
    movidos = {ident for o in opcoes if o.tipo == "curva" for p, ident in o.partes if p != "eixo"}
    return [o._replace(movidas=tuple(por_id[i] for _p, i in o.partes if i in por_id))
            if o.tipo == "curva" else o for o in opcoes if o.id not in movidos]


ROTULO_DO_EIXO_Y = "Cliques por segundo"
ROTULO_DO_EIXO_X = ("Tempo", "Força do gatilho")
MARCAS_DA_FORCA = ((0, "Solto"), (50, "Meio"), (100, "Fundo"))
TERCOS_DO_ALTO = (0, 1, 2, 3)


def _numero_da_curva(m: OpcaoDaJanela, valor: float) -> str:
    return numero_do_deslizante(f"{valor:g}", m.unidade, "", m.degraus, m.minimo, m.maximo)


def _y_da_curva(valor: float, topo: float) -> float:
    return round(100 - min(1.0, max(0.0, valor / topo if topo else 0)) * 100, 2)


def _entrada_da_curva(m: OpcaoDaJanela, papel: str, valor: float) -> str:
    return (f'<input type="range" class="mj-cv-in" data-papel="{papel}" min="{m.minimo:g}" '
            f'max="{m.maximo:g}" step="{m.passo:g}" value="{valor:g}" '
            f'data-unidade="{_a(m.unidade)}"{_degraus_do_numero(m.degraus)} '
            f'data-gesto="{GESTO_DA_OPCAO}" data-v="{_a(m.mod)}:{_a(m.id)}" '
            f'aria-label="{_a(m.rotulo)}">')


def ritmo_aceso(o: OpcaoDaJanela, valores: Mapping[str, float]) -> str:
    return next((nome for nome, pares in o.ritmos
                 if all(abs(valores[i] - v) < 1e-9 for i, v in pares if i in valores)), "")


def curva_html(o: OpcaoDaJanela) -> str:
    papeis = dict(o.partes)
    por_id = {m.id: m for m in o.movidas}
    eixo = por_id.get(papeis.get("eixo", ""))
    pelo_tempo = eixo is None or len(eixo.escolhas) < 2 or eixo.valor != eixo.escolhas[1]
    ini, teto = por_id.get(papeis.get("inicio", "")), por_id.get(papeis.get("teto", ""))
    x = por_id.get(papeis.get("tempo" if pelo_tempo else "curso", ""))
    if ini is None or teto is None or x is None:
        return ""
    vi, vt, vx = (float(str(m.valor)) for m in (ini, teto, x))
    topo = teto.maximo
    x0 = 0.0 if pelo_tempo else round(x.minimo / x.maximo * 100, 2)
    x1 = round(min(1.0, vx / x.maximo) * 100, 2)
    yi, yt = _y_da_curva(vi, topo), _y_da_curva(vt, topo)
    pontos = f"{x0:g},{yi:g} {x1:g},{yt:g} 100,{yt:g}"
    marcas_y = "".join(f'<span style="bottom:{n * 100 / 3:.2f}%">{round(topo * n / 3):g}</span>'
                       for n in TERCOS_DO_ALTO)
    grade = "".join(f'<line x1="0" y1="{100 - n * 100 / 3:.2f}" x2="100" y2="{100 - n * 100 / 3:.2f}"/>'
                    for n in TERCOS_DO_ALTO[1:-1])
    marcas_x = (tuple((n * 25, "0" if n == 0 else f"{x.maximo * n / 4:g} {x.unidade}".strip()
                       .replace(".", ",")) for n in range(5)) if pelo_tempo else MARCAS_DA_FORCA)
    nivel = (o.leitura or {}).get("nivel")
    agora = ""
    if isinstance(nivel, int) and not isinstance(nivel, bool):
        f = min(max(nivel, 0), 100) / 100
        agora = (f'<span class="mj-cv-agora" style="left:{x0 + (x1 - x0) * f:.2f}%;'
                 f'top:{_y_da_curva(vi + (vt - vi) * f, topo):.2f}%"></span>')
    valores = {ini.id: vi, teto.id: vt, x.id: vx}
    aceso = ritmo_aceso(o, valores)
    chips = "".join(
        f'<button type="button" class="{"on" if nome == aceso else ""}" '
        f'aria-pressed="{str(nome == aceso).lower()}" data-gesto="{GESTO_DA_OPCAO}" '
        f'data-v="{_a(o.mod)}:{_a(o.id)}:{_a(nome)}">{_e(nome)}</button>' for nome, _p in o.ritmos)
    linha = (f'<div class="ky-linha"><div class="ky-rot"><span>{_e(o.rotulo)}</span></div>'
             f'<div class="ky-ctrl"><span class="mj-chips" role="group" '
             f'aria-label="{_a(o.rotulo)}">{chips}</span></div></div>') if o.ritmos else ""
    pega = ('<span class="mj-pega" data-papel="{p}" aria-hidden="true" '
            'style="left:{x:g}%;top:{y:g}%"></span>'
            '<span class="mj-cv-num{c}" data-papel="{p}" style="left:{x:g}%;top:{y:g}%">{n}</span>')
    return (f'<div class="mj-curva-sec" id="{PEDACO}op-{_a(o.id)}"{_dica_da_linha(o)}>{linha}'
            f'<div class="mj-curva" data-eixo="{"tempo" if pelo_tempo else "forca"}">'
            f'<span class="mj-cv-eixo-y">{ROTULO_DO_EIXO_Y}</span><div class="mj-cv-plot">'
            f'<div class="mj-cv-ty">{marcas_y}</div>'
            '<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">'
            f'<g class="mj-cv-grade">{grade}</g>'
            '<line class="mj-cv-topo" x1="0" y1="0" x2="100" y2="0"/>'
            f'<polygon class="mj-cv-area" points="{x0:g},100 {pontos} 100,100"/>'
            f'<polyline class="mj-cv-linha" points="{pontos}"/></svg>'
            + pega.format(p="inicio", x=x0, y=yi, c="",
                          n=_e(_numero_da_curva(ini, vi)))
            + pega.format(p="teto", x=x1, y=yt, c=" acima",
                          n=_e(f"{_numero_da_curva(teto, vt)} · {_numero_da_curva(x, vx)}"))
            + agora + '<div class="mj-cv-tx">'
            + "".join(f'<span style="left:{p}%">{_e(t)}</span>' for p, t in marcas_x)
            + "</div>" + _entrada_da_curva(ini, "inicio", vi) + _entrada_da_curva(teto, "teto", vt)
            + _entrada_da_curva(x, "x", vx) + "</div>"
            f'<span class="mj-cv-eixo-x">{ROTULO_DO_EIXO_X[0 if pelo_tempo else 1]}</span>'
            "</div></div>")


def modificacao_miolo_html(nome: str, opcoes: Sequence[OpcaoDaJanela], *, mod: str = "",
                           agora: Sequence[str] = (), estado: Mapping[str, Any] | None = None,
                           parar_tudo: bool = False, chave: bool | None = None, aba: str = "",
                           processo: str = "", porque: str = "",
                           acoes: Sequence[AcaoDaJanela] = (),
                           aparelhos: AparelhosDaJanela | None = None,
                           em_curso: frozenset[tuple[str, str]] = frozenset(),
                           livre: LivreAoVivo | None = None, controles: str = "",
                           armada: Sequence[str] = (), em_abas: bool = False,
                           ligas: Mapping[str, Liga] | None = None,
                           pagina: PaginaDaJanela | None = None,
                           vivo: cv.Vivo | None = None, abas: Sequence[str] = (),
                           vereditos: Mapping[str, Veredito] | None = None,
                           ultimas: Sequence[Ultima] | None = None,
                           espera_o_sim: Sequence[str] = (),
                           jogo: str = "", agora_em: str | None = None,
                           dica_da_chave: str = "", vibra_com: Sequence[str] = (),
                           tintas: Mapping[int, str] | None = None, selos: bool = False,
                           fora_de_cena: bool = False) -> str:
    leituras = leituras_do_estado(estado)
    opcoes = [o._replace(leitura=leituras[o.id]) if o.id in leituras else o for o in opcoes]
    maximos = maximos_do_estado(estado)
    opcoes = [com_o_maximo_de_agora(o, maximos[o.id])
              if o.tipo == "deslizante" and o.id in maximos else o for o in opcoes]
    plastico = vivo.controles[vivo.escolhido].colorway if (
        vivo is not None and vivo.escolhido is not None) else ""
    opcoes = [o._replace(plastico=plastico) if o.tipo == "botao_acao" else o for o in opcoes]
    nativo_no_padrao, selos = selos and not jogo, bool(mod) and com_os_selos(estado, selos)
    no_alto = faixa_dos_selos_html(opcoes, estado, selos=selos, fora_de_cena=fora_de_cena,
                                   nativo_no_padrao=nativo_no_padrao) if mod else ""
    opcoes = fora_da_barra(opcoes, selos)
    parar = espera_o_sim_html(espera_o_sim) + (
        chave_da_extensao_html(mod, chave, dica_da_chave) if chave is not None and mod
        else parar_tudo_html(mod) if parar_tudo and mod else "")
    desligada = chave is False and bool(mod)
    agora = agora if mod else ()
    livre_op = next((o for o in opcoes if o.tipo == "livre"), None) if mod else None
    alvo_op = next((o for o in opcoes if o.tipo == "alvo"), None) if mod else None
    na_pagina = pagina_html(mod, pagina) if pagina is not None and mod else ""
    vazio = "" if livre_op or alvo_op or na_pagina else VAZIO_DA_JANELA
    teto_do_alvo = next((o for o in opcoes if alvo_op and o.id == alvo_op.teto), None)
    opcoes = com_as_curvas([o for o in opcoes if o.tipo not in ("livre", "alvo")])
    acoes = tuple(acoes) if mod else ()
    controles = controles if mod else ""
    gestao = (Gestao(mod, aparelhos, estado, em_curso, tuple(armada), desligada,
                     bool(controles) and controles == aparelhos.grupo, vivo)
              if mod and aparelhos else None)
    cc = ((controles, controles_dos_aparelhos_html(mod, estado, em_curso, desligada, vivo))
          if controles else ("", ""))
    com_painel = bool(mod and figuras_do_painel(opcoes, ()))
    if agora or acoes or gestao or livre_op or alvo_op or controles or com_painel:
        aba_da_pagina = (pagina.rotulo, na_pagina) if pagina is not None and na_pagina else None
        if acoes or (gestao and gestao.aparelhos.grupo) or controles or com_painel:
            ajustes = _abas_com_as_pecas(opcoes, aba, mod=mod, acoes=acoes, gestao=gestao,
                                         controles=cc, armada=armada, desligada=desligada,
                                         pagina=aba_da_pagina, abas=abas, vereditos=vereditos,
                                         estado=estado, painel=Painel(forcas_do_estado(estado),
                                                                      tuple(vibra_com), estado,
                                                                      tuple((tintas or {}).items())))
        else:
            ajustes = (_abas_das_opcoes(opcoes, aba, mod, aba_da_pagina, abas) if opcoes
                       else na_pagina or vazio)
        fora = dica_da_barra_fora(nome, processo, gestao)
        faixa = (faixa_do_livre_html(livre_op, livre or LivreAoVivo(), gestao, fora=fora)
                 if livre_op else faixa_do_alvo_html(alvo_op, teto_do_alvo, desligada)
                 if alvo_op else "")
        return _arranjo_c(nome, ajustes, mod=mod, agora=agora, estado=estado,
                          parar=parar, processo=processo, porque=porque, faixa=faixa,
                          gestao=gestao, ligas=ligas, vivo=vivo, ultimas=ultimas,
                          agora_em=agora_em, jogo=jogo, selos=no_alto)
    corpo = ((_abas_das_opcoes(opcoes, aba, mod) if em_abas else _cartoes_das_opcoes(opcoes))
             if opcoes else vazio) + na_pagina
    return f'''    <div class="tn-topo">
      {titulo_da_extensao_html(nome, jogo)}{parar}
      {_o_x(mod)}
    </div>{no_alto}
    <div class="tn-corpo">
      {corpo}
    </div>'''


class JogoDaLista(NamedTuple):
    chave: str
    nome: str
    tem: bool = False


def lista_de_jogos_html(jogos: Sequence[JogoDaLista]) -> str:
    itens = []
    for jogo in jogos:
        fim = ('<span class="cj-tem">Tem perfil</span>' if jogo.tem else
               f'<button class="btn mini" data-gesto="criar-perfil-do-jogo" '
               f'data-v="{_a(jogo.chave)}">Criar</button>')
        itens.append(f'<li><span class="cj-nome">{_e(jogo.nome)}</span>{fim}</li>')
    return '<ul class="cj-lista">' + "".join(itens) + "</ul>"


SEM_JOGOS = "Nenhum jogo aqui ainda. Quando houver, eles aparecem nesta lista."


def escolha_miolo_html(nome: str, jogos: Sequence[JogoDaLista], *, desenho: bool = False) -> str:
    lista = lista_de_jogos_html(jogos) if jogos else f'<div class="ext-vazia">{SEM_JOGOS}</div>'
    busca = '<input class="cj-busca" type="text" placeholder="Procurar um jogo">' if jogos else ""
    todos = '\n      <a class="btn roxo" href="#">Criar para todos</a>' if desenho else ""
    return f'''    <div class="tn-topo">
      <span class="tn-tit" data-dica="Cada jogo ganha um perfil que entra sozinho">Criar perfis · {_e(nome)}</span>
      <a class="tn-x" href="#" data-dica="Fechar">\u00d7</a>
    </div>
    <div class="tn-corpo">
      {busca}
      {lista}
    </div>
    <div class="tn-rod">
      <a class="btn" href="#">Fechar</a>{todos}
    </div>'''


class Conf(NamedTuple):
    chave: str
    nome: str
    entrou: str
    onde: str
    jogos: str
    impedimentos: int | None = None
    pastas: tuple[str, ...] = ()
    perfil_por_jogo: bool | None = None
    modificacao: str = ""
    menu: str = ""


GESTO_DE_ESCOLHER = "escolher-o-lancador"
GESTO_DO_GUARDAR_LANCADOR = "guardar-lancador"
CAMPO_DO_PERFIL = "perfil-por-jogo"
ROTULO_DE_ESCOLHER = "Escolher o arquivo…"


def _linha_conf(rotulo: str, valor: str) -> str:
    return f'<div class="lc-linha"><span>{_e(rotulo)}</span><span class="lc-val">{valor}</span></div>'


def _perfil_por_jogo(ligado: bool) -> str:
    classe, texto = ("nj-tog ligado", "Ligado") if ligado else ("nj-tog", "Desligado")
    return ('<div class="lc-linha"><span data-dica="O perfil entra sozinho quando o jogo abre">'
            'Cada jogo ganha o seu perfil</span><span class="lc-val">'
            f'<span class="{classe}" data-on="Ligado" data-off="Desligado" data-linha="{CAMPO_DO_PERFIL}">'
            f'<span class="pino"></span><span class="txt">{texto}</span></span></span></div>')


def _mais_da_conf(c: Conf) -> str:
    if c.modificacao:
        botao = (f'<button class="ext-mais" data-gesto="mais-da-modificacao" data-v="{_a(c.modificacao)}" '
                 f'data-onde="{ONDE_DA_CONF}" data-dica="Atualizar, ver as permissões, o diário ou remover">⋮</button>')
        if not c.menu:
            return botao
        return (f'{botao}<div class="ext-menu ext-pop aberto" data-menu="{_a(c.modificacao)}" '
                f'{_fecho_do_menu(c.modificacao, ONDE_DA_CONF)}>{c.menu}</div>')
    classe = (f'class="ext-menu ext-pop aberto" {_fecho_do_menu(c.chave)}' if c.menu
              else 'class="ext-menu ext-pop"')
    return (f'<button class="ext-mais" data-gesto="mais-da-modificacao" data-v="{_a(c.chave)}" '
            'data-dica="Vem com o Hefesto: não se atualiza nem se remove">⋮</button>'
            f'<div {classe}>{menu_html(c.chave, apagado=True)}</div>')


def lanc_conf_miolo_html(c: Conf) -> str:
    linhas = [_linha_conf("Como entrou", _e(c.entrou))]
    escolher = ("" if c.modificacao else
                f'<button class="btn mini" data-gesto="{GESTO_DE_ESCOLHER}" data-v="{_a(c.chave)}">'
                f"{ROTULO_DE_ESCOLHER}</button>")
    if c.onde or escolher:
        onde = f"<code data-dica=\"{_a(c.onde)}\">{_e(c.onde)}</code>" if c.onde else ""
        linhas.append(_linha_conf("Onde ele está", onde + escolher))
    if c.pastas:
        pastas = "".join(f"<code>{_e(x)}</code>" for x in c.pastas)
        contagem = f"<small>{_e(c.jogos)}</small>" if c.jogos else ""
        linhas.append(_linha_conf("Pastas dos jogos", pastas + contagem))
    elif c.jogos:
        linhas.append(_linha_conf("Jogos", f"<small>{_e(c.jogos)}</small>"))
    if c.impedimentos is not None:
        if c.impedimentos:
            frase = (f"{c.impedimentos} jogo com impedimento" if c.impedimentos == 1
                     else f"{c.impedimentos} jogos com impedimento")
            valor = (f'<small>{frase}</small><a class="btn mini" href="#impedimentos" '
                     f'data-gesto="ver-impedimentos" data-v="{_a(c.chave)}">Ver e resolver</a>')
        else:
            valor = ('<small>Nenhum jogo com impedimento</small><a class="btn mini" href="#impedimentos" '
                     f'data-gesto="ver-impedimentos" data-v="{_a(c.chave)}">Conferir de novo</a>')
        linhas.append(_linha_conf("Impedimentos", valor))
    if c.perfil_por_jogo is not None:
        linhas.append(_perfil_por_jogo(c.perfil_por_jogo))
    corpo = "\n      ".join(linhas)
    return f'''    <div class="tn-topo">
      <span class="tn-tit">Configurar · {_e(c.nome)}</span>
      {_mais_da_conf(c)}
      <a class="tn-x" href="#" data-dica="Fechar">\u00d7</a>
    </div>
    <div class="tn-corpo">
      {corpo}
    </div>
    <div class="tn-rod">
      <a class="btn" href="#">Cancelar</a>
      <a class="btn roxo" href="#" data-gesto="{GESTO_DO_GUARDAR_LANCADOR}" data-hef-forma="lanc-janela" data-v="{_a(c.chave)}">Guardar</a>
    </div>'''


class LinhaDeImpedimento(NamedTuple):
    chave: str
    jogo: str
    frase: str
    botao: str
    layout: str = ""


DICA_DO_LAYOUT = ("O layout que você montou na Steam. Para mantê-lo inteiro, "
                  "use o modo Steam Input")
GESTO_DO_LAYOUT = "layout-da-steam-no-perfil"
BOTAO_DO_LAYOUT = "Levar ao perfil"


def _linha_do_impedimento(i: LinhaDeImpedimento) -> str:
    if i.layout:
        return _linha_conf(
            i.jogo,
            f'<small data-dica="{_a(DICA_DO_LAYOUT)}">{_e(i.layout)}</small>'
            f'<a class="btn mini" href="#impedimentos" data-gesto="{GESTO_DO_LAYOUT}" '
            f'data-v="{_a(i.chave)}" '
            f'data-dica="{_a(f"Leva a troca de botões e a mira ao perfil do {i.jogo}")}">'
            f"{BOTAO_DO_LAYOUT}</a>")
    return _linha_conf(
        i.jogo, f'<small>{_e(i.frase)}</small><a class="btn mini" href="#impedimentos" '
                f'data-gesto="resolver-impedimento" data-v="{_a(i.chave)}">{_e(i.botao)}</a>')


def impedimentos_miolo_html(nome: str, linhas: Sequence[LinhaDeImpedimento]) -> str:
    if linhas:
        corpo = "\n      ".join(_linha_do_impedimento(i) for i in linhas)
        curas = [i for i in linhas if not i.layout]
        titulo = (f"{nome} · {len(linhas)} jogo com impedimento" if len(linhas) == 1
                  else f"{nome} · {len(linhas)} jogos com impedimento")
        todos = (f'<a class="btn roxo" href="#impedimentos" data-gesto="resolver-todos-os-impedimentos">'
                 f"{'Resolver o jogo' if len(linhas) == 1 else 'Resolver os ' + _numero(len(linhas))}</a>"
                 if curas else "")
    else:
        corpo = '<div class="ext-vazia">Nenhum jogo com impedimento.</div>'
        titulo, todos = f"{nome} · sem impedimentos", ""
    return f'''    <div class="tn-topo">
      <span class="tn-tit">{_e(titulo)}</span>
      <a class="tn-x" href="#" data-dica="Fechar">\u00d7</a>
    </div>
    <div class="tn-corpo">
      {corpo}
    </div>
    <div class="tn-rod">
      <a class="btn" href="#">Fechar</a>
      {todos}
    </div>'''


def _numero(n: int) -> str:
    return {2: "dois", 3: "três", 4: "quatro", 5: "cinco"}.get(n, str(n))


CONF_DE_EXEMPLO = Conf("steam", "Steam", "Do sistema", "~/.steam/steam", "48 jogos", 2,
                       ("~/Jogos/SteamLibrary",), True)
IMPEDIMENTOS_DE_EXEMPLO = (
    LinhaDeImpedimento("entrada:1", "Jogo um",
                       "Steam Input ligado", "Desligar o Steam Input",
                       layout="Cruz ↔ Círculo · mira no giro"),
    LinhaDeImpedimento("proton:2", "Jogo dois",
                       "Fora do Proton fixado", "Usar o Proton fixado"),
)


JOGOS_DA_STEAM = (
    JogoDaLista("steam_app_1", "Jogo um", True),
    JogoDaLista("steam_app_2", "Jogo dois"),
    JogoDaLista("steam_app_3", "Jogo três", True),
    JogoDaLista("steam_app_4", "Jogo quatro"),
    JogoDaLista("steam_app_5", "Jogo cinco"),
)


def _fragmento(nome: str) -> str:
    return (_PASTA / f"{nome}.html").read_text(encoding="utf-8")


PAGINA_DO_DESENHO = PaginaDaJanela(
    "<style>.l{display:flex;gap:8px;align-items:center;padding:10px 12px}"
    ".l b{font-weight:600;color:var(--cyan)}.l button{margin-left:auto;padding:5px 12px;"
    "border-radius:6px;border:1px solid var(--border-forte);background:var(--elevated);"
    "color:var(--fg);font:inherit;cursor:pointer}.l output{color:var(--texto-suave)}</style>"
    '<div class="l"><b>Página da extensão</b><output id="r">Desenhada pela própria extensão.'
    '</output><button id="b">Perguntar</button></div><script>document.getElementById("b")'
    '.onclick=function(){hefesto.enviar({pergunta:"oi"}).then(function(d){'
    'document.getElementById("r").textContent=JSON.stringify(d)},function(e){'
    'document.getElementById("r").textContent=e.message})}</script>',
    "Página da extensão", 80)
JANELAS = ("novo-lancador", "escolher-jogo", "impedimentos", "lanc-conf", "aceitar", "diario",
           "modificacao")
DIARIO_DO_DESENHO = (
    ("05/11 23:44", "Desligada na chave da aba Experimental"),
    ("05/11 23:44", "O processo parou: o Hefesto pediu"),
    ("05/11 23:12", "Aparelho 2 saiu da conexão Bluetooth AA:BB:CC:00:00:FF"),
    ("05/11 22:40", "Recusado: tocar a vibração fina no controle 3, sem essa permissão"),
    ("05/11 21:03", "Aparelho 2 conectado por Bluetooth AA:BB:CC:00:00:FF"),
    ("05/11 21:02", "Apresentou-se ao Hefesto"),
    ("05/11 21:02", "Ligada na chave da aba Experimental"),
)


def janela_do_diario(miolo: str) -> str:
    return (f'<div class="tela-nova" id="{JANELA_DO_DIARIO[1:]}">\n'
            f'  <div class="tn-cx" id="{ID_DA_JANELA_DO_DIARIO}" role="dialog" aria-modal="true" '
            f'aria-label="Diário da extensão">\n{miolo}\n  </div>\n</div>')


def janela_da_extensao(miolo: str) -> str:
    return _fragmento("modificacao").replace("{{MODIFICACAO}}", miolo).strip()


def miolo_do_desenho_da_extensao() -> str:
    opcoes = tuple(
        o._replace(valor="60", do_jogo="Jogo um", no_padrao="7/20") if o.id == "forca" else o
        for o in OPCOES_DO_DESENHO_DAS_PECAS)
    return modificacao_miolo_html(
        "Minha extensão", opcoes, mod="exemplo", agora=AGORA_DO_DESENHO,
        jogo="Jogo um",
        estado=ESTADO_DA_CONEXAO_DO_DESENHO, parar_tudo=True, acoes=ACOES_DO_DESENHO,
        aparelhos=APARELHOS_DO_DESENHO, em_curso=frozenset({("testar", "ap-2")}),
        livre=LIVRE_DO_DESENHO, controles=CONTROLES_DO_DESENHO, ligas=LIGAS_DO_DESENHO,
        pagina=PAGINA_DO_DESENHO)


def telas() -> str:
    from hefesto_dualsense4unix.mods.manifesto import o_que_a_permissao_deixa

    partes = []
    for nome in JANELAS:
        if nome == "diario":
            partes.append(janela_do_diario(diario_miolo_html("Minha extensão", DIARIO_DO_DESENHO)))
            continue
        if nome == "modificacao":
            partes.append(janela_da_extensao(miolo_do_desenho_da_extensao()))
            continue
        texto = _fragmento(nome)
        texto = texto.replace("{{ESCOLHA}}", escolha_miolo_html("Steam", JOGOS_DA_STEAM, desenho=True))
        texto = texto.replace("{{CONF}}", lanc_conf_miolo_html(CONF_DE_EXEMPLO))
        texto = texto.replace("{{SIM}}", sim_miolo_html(
            "Modo imersão", AVISO_DO_SIM_DO_DESENHO,
            [(x, o_que_a_permissao_deixa(x)) for x in PEDIDOS_DO_SIM_DO_DESENHO], "imersao"))
        texto = texto.replace("{{IMPEDIMENTOS}}", impedimentos_miolo_html("Steam", IMPEDIMENTOS_DE_EXEMPLO))
        partes.append(texto.strip())
    return ("\n".join(partes) + f"\n{sprite_dos_botoes()}\n{cv.molde_html()}"
            f"\n<style data-aba=\"experimental\">\n{ESTILO_DA_PAGINA}{cv.css_do_molde()}</style>"
            f"\n<script data-aba=\"experimental\">\n{SCRIPT}</script>"
            f"\n<script data-aba=\"experimental\">\n{SCRIPT_DA_PAGINA}</script>\n")


class AcaoDaJanela(NamedTuple):
    id: str
    rotulo: str
    grupo: str = ""
    icone: str = ""
    cartao: str = ""
    pedida: bool = False
    dica: str = ""
    copia: bool = False


class Veredito(NamedTuple):
    frase: str
    tocou: bool


SEM_RESPOSTA_A_TEMPO = "A extensão não respondeu a tempo."
NENHUM_CONTROLE_SENTE = "Não tocou: nenhum controle sente os efeitos."
NOME_SEM_PLASTICO = "um controle"


def _juntar_com_e(partes: Sequence[str]) -> str:
    return partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " e " + partes[-1]


def veredito_da_resposta(resposta: Any) -> Veredito | None:
    if not isinstance(resposta, Mapping) or not isinstance(resposta.get("controles"), list):
        return None
    linhas = [c for c in resposta["controles"] if isinstance(c, Mapping)
              and isinstance(c.get("tocou"), bool)]
    if not linhas:
        return Veredito(NENHUM_CONTROLE_SENTE, False)

    def nome(c: Mapping[str, Any]) -> str:
        n = c.get("nome")
        return str(n).strip() if isinstance(n, str) and n.strip() else NOME_SEM_PLASTICO

    tocaram = [f"no {nome(c)}" for c in linhas if c["tocou"]]
    calados = [(nome(c), str(c.get("motivo") or "").strip()) for c in linhas if not c["tocou"]]
    partes = [f"Tocou {_juntar_com_e(tocaram)}."] if tocaram else []
    if calados:
        motivos = {m for _n, m in calados}
        if len(motivos) == 1:
            motivo = next(iter(motivos))
            quem = _juntar_com_e([f"no {n}" for n, _m in calados])
            partes.append(f"Não tocou {quem}" + (f": {motivo}." if motivo else "."))
        else:
            partes.append("Não tocou " + "; ".join(
                f"no {n}" + (f": {m}" if m else "") for n, m in calados) + ".")
    return Veredito(" ".join(partes), not calados)


def veredito_html(veredito: Veredito | None) -> str:
    if veredito is None:
        return ""
    return (f'<span class="mj-veredito {"ok" if veredito.tocou else "nao"}" '
            f'data-dica="{_a(veredito.frase)}" role="status">{_e(veredito.frase)}</span>')


class BarraDaJanela(NamedTuple):
    id: str
    rotulo: str
    minimo: float
    maximo: float
    passo: float = 1
    degraus: int = 0
    dica: str = ""
    vez: int = 0


class AparelhosDaJanela(NamedTuple):
    acoes: tuple[AcaoDaJanela, ...]
    grupo: str = ""
    barra: BarraDaJanela | None = None


class LivreAoVivo(NamedTuple):
    valor: float = 0.0
    gravando: bool = False
    rastro: tuple[tuple[float, float], ...] = ()
    agora: float = 0.0


class Gestao(NamedTuple):
    mod: str
    aparelhos: AparelhosDaJanela
    estado: Mapping[str, Any] | None
    em_curso: frozenset[tuple[str, str]] = frozenset()
    armada: tuple[str, ...] = ()
    desligada: bool = False
    controles: bool = False
    vivo: Any = None


GESTO_DA_ACAO = "acao-da-modificacao"
GESTO_DE_COPIAR = "copiar-da-modificacao"
DICA_DE_COPIAR = "Põe o texto ao lado na área de transferência."
GESTO_DA_ABA = "aba-da-modificacao"
ICONE_QUE_CONFIRMA = "esquecer"
ROTULO_DE_CONFIRMAR = "Confirmar"
GESTO_DO_LIVRE = "mover-o-livre-da-modificacao"
GESTO_DA_OPCAO_VIVA = "arrastar-a-opcao-da-modificacao"
GESTO_DA_BARRA_VIVA = "arrastar-a-barra-do-aparelho"
GESTO_DE_SOLTAR_A_BARRA = "soltar-a-barra-do-aparelho"
GESTO_DE_SOLTAR = "soltar-o-livre-da-modificacao"
GESTO_DE_GRAVAR = "gravar-o-livre-da-modificacao"
GESTO_DE_ESQUECER_A_FORMA = "esquecer-a-forma-do-livre"
GESTO_DO_MODO = "modo-do-livre-da-modificacao"
MODOS_DA_FAIXA = (
    ("soltar", "Volta a zero ao soltar", "M10 3v10M6 9l4 4 4-4M4 17h12"),
    ("segurar", "Fica onde parou", "M5 9h10v8H5zM7 9V6.5a3 3 0 0 1 6 0V9"),
    ("repetir", "Repete o que você desenhou",
     "M4 10a6 6 0 0 1 10.2-4.2M14.5 3v3h-3M16 10a6 6 0 0 1-10.2 4.2M5.5 17v-3h3"))
ACAO_DE_LIGAR = "ligar"
EM_CURSO = "Em curso"
DICA_DA_CHAVE = "Liga ou desliga este aparelho"
DICA_DO_GRAVAR = "Grava o que você arrastar como uma forma nova, para os botões do controle"
DICA_DA_BARRA_FORA = "{nome} não está rodando: a barra não chega a essa extensão."
DICA_DA_BARRA_SEM_ALVO = "Nenhum aparelho ligado: a barra não chega a nenhum."
CAMPO_DA_BARRA_FORA = "mod-livre-fora"


def sem_alvo(g: Gestao | None) -> bool:
    return g is not None and not any(como_esta(ap).ativo for ap in _aparelhos_geridos(g.estado))


def dica_da_barra_fora(nome: str, processo: str, g: Gestao | None = None) -> str:
    if processo in PROCESSO:
        return DICA_DA_BARRA_FORA.format(nome=nome)
    return DICA_DA_BARRA_SEM_ALVO if sem_alvo(g) else ""

RASTRO_S = 10.0
_TRACO_DA_ACAO = ('viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" '
                  'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"')
ICONE_DA_ACAO = {
    "procurar": '<circle cx="7" cy="7" r="4.5"/><line x1="10.5" y1="10.5" x2="14" y2="14"/>',
    "testar": '<path d="M1 8 Q3 3 5 8 T9 8 T13 8 T15 8"/>',
    "esquecer": '<path d="M3 4.5h10M6 4.5V3h4v1.5M4.5 4.5l.7 9h5.6l.7-9"/>',
    "ligar": '<path d="M8 2v6"/><path d="M4.6 4.6a5 5 0 1 0 6.8 0"/>',
    "atualizar": '<path d="M13 8a5 5 0 1 1-1.5-3.6"/><polyline points="13,2 13,5 10,5"/>',
}


def _icone_da_acao(icone: str) -> str:
    desenho = ICONE_DA_ACAO.get(icone, "")
    return f"<svg {_TRACO_DA_ACAO}>{desenho}</svg>" if desenho else ""


def valor_da_acao(mod: str, acao_id: str, alvo: str = "") -> str:
    return f"{mod}:{acao_id}" + (f":{alvo}" if alvo else "")


CHAVE_DAS_ACOES = "acoes"
TEXTO_AO_LADO = 120
ESTILO_DO_TEXTO_AO_LADO = ("font-size:var(--letra-1);color:var(--texto-suave);min-width:0;overflow:hidden;"
                           "text-overflow:ellipsis;white-space:nowrap")


def _acoes_pedidas(estado: Mapping[str, Any] | None) -> Mapping[str, Any] | None:
    bruto = estado.get(CHAVE_DAS_ACOES) if estado else None
    if bruto is None:
        return {}
    return bruto if isinstance(bruto, Mapping) else None


def acoes_que_aparecem(acoes: Sequence[AcaoDaJanela],
                       estado: Mapping[str, Any] | None) -> list[AcaoDaJanela]:
    pedidas = _acoes_pedidas(estado)
    return [a for a in acoes if not a.pedida or pedidas is None or a.id in pedidas]


def textos_ao_lado(estado: Mapping[str, Any] | None) -> dict[str, str]:
    pedidas = _acoes_pedidas(estado) or {}
    return {str(k): t.strip()[:TEXTO_AO_LADO] for k, t in pedidas.items()
            if isinstance(t, str) and t.strip()}


TETO_DO_COPIAR = 512
CATEGORIAS_QUE_NAO_SE_COPIAM = frozenset({"Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"})


def copia_da_acao(acoes: Sequence[AcaoDaJanela], estado: Mapping[str, Any] | None,
                  acao_id: str) -> tuple[str, str]:
    if not any(a.id == acao_id and a.copia for a in acoes):
        return "", "Esta ação não copia."
    texto = (_acoes_pedidas(estado) or {}).get(acao_id)
    if not isinstance(texto, str) or not texto.strip():
        return "", "Não há o que copiar agora."
    if len(texto) > TETO_DO_COPIAR:
        return "", "Texto longo demais para copiar."
    if any(unicodedata.category(c) in CATEGORIAS_QUE_NAO_SE_COPIAM for c in texto):
        return "", "Texto com caractere que não se copia."
    return texto, ""


def texto_ao_lado_html(texto: str) -> str:
    return f'<span style="{ESTILO_DO_TEXTO_AO_LADO}">{_e(texto)}</span>' if texto else ""


def acao_html(mod: str, acao: AcaoDaJanela, *, alvo: str = "", em_curso: bool = False,
              forte: bool = False, armada: bool = False, desligada: bool = False,
              veredito: Veredito | None = None, ao_lado: str = "", recusa: str = "") -> str:
    junto = texto_ao_lado_html(ao_lado)
    if desligada or recusa:
        dica_da_recusa = f' data-dica="{_a(recusa)}"' if recusa else ""
        return (f'<span class="btn mj-acao apagado{" forte" if forte else ""}" '
                f'aria-disabled="true"{dica_da_recusa}>{_icone_da_acao(acao.icone)}'
                f"<span>{_e(acao.rotulo)}</span></span>{junto}")
    v = valor_da_acao(mod, acao.id, alvo)
    classe = ("btn mj-acao" + (" forte" if forte else "") + (" em-curso" if em_curso else "")
              + (" armada" if armada else ""))
    texto_da_dica = acao.dica or (DICA_DE_COPIAR if acao.copia else "")
    dica = f' data-dica="{_a(texto_da_dica)}"' if texto_da_dica else ""
    ocupado = ' aria-busy="true"' if em_curso else ""
    rotulo = EM_CURSO if em_curso else ROTULO_DE_CONFIRMAR if armada else _e(acao.rotulo)
    gesto_ = GESTO_DE_COPIAR if acao.copia else GESTO_DA_ACAO
    return (f'<button class="{classe}" data-gesto="{gesto_}" data-v="{_a(v)}"'
            f'{dica}{ocupado}>{_icone_da_acao(acao.icone)}<span>{rotulo}</span></button>'
            f"{junto}{veredito_html(veredito)}")


def armada_em(armada: Sequence[str], acao_id: str, alvo: str = "") -> bool:
    return tuple(armada) == (acao_id, alvo)


def barra_de_acoes_html(mod: str, acoes: Sequence[AcaoDaJanela],
                        em_curso: frozenset[tuple[str, str]] = frozenset(),
                        armada: Sequence[str] = (), desligada: bool = False,
                        vereditos: Mapping[str, Veredito] | None = None,
                        forte: bool = True, estado: Mapping[str, Any] | None = None) -> str:
    visiveis = acoes_que_aparecem(acoes, estado)
    textos = textos_ao_lado(estado)
    return "".join(acao_html(mod, a, em_curso=(a.id, "") in em_curso, forte=forte and n == 0,
                             armada=armada_em(armada, a.id), desligada=desligada,
                             veredito=(vereditos or {}).get(a.id), ao_lado=textos.get(a.id, ""),
                             recusa=copia_da_acao(acoes, estado, a.id)[1] if a.copia else "")
                   for n, a in enumerate(acoes) if a in visiveis)


def acoes_dos_cartoes_html(mod: str, acoes: Sequence[AcaoDaJanela],
                           em_curso: frozenset[tuple[str, str]] = frozenset(),
                           armada: Sequence[str] = (), desligada: bool = False,
                           vereditos: Mapping[str, Veredito] | None = None,
                           estado: Mapping[str, Any] | None = None) -> dict[str, str]:
    nomes = list(dict.fromkeys(a.cartao for a in acoes if a.cartao))
    visiveis = acoes_que_aparecem(acoes, estado)

    def no_canto(a: AcaoDaJanela) -> str:
        veredito = (vereditos or {}).get(a.id)
        if a.icone not in ICONE_DA_ACAO or a.copia or armada_em(armada, a.id):
            return barra_de_acoes_html(mod, [a], em_curso, armada, desligada, vereditos,
                                       forte=False, estado=estado)
        return icone_da_acao_html(mod, a, em_curso=(a.id, "") in em_curso,
                                  desligada=desligada, veredito=veredito)

    return {n: "".join(no_canto(a) for a in acoes if a.cartao == n and a in visiveis)
            for n in nomes}


def icone_da_acao_html(mod: str, acao: AcaoDaJanela, *, em_curso: bool = False,
                       desligada: bool = False, veredito: Veredito | None = None) -> str:
    frase = veredito.frase if veredito else (acao.dica or acao.rotulo)
    rotulo = f' aria-label="{_a(acao.rotulo)}" data-dica="{_a(frase)}"'
    if desligada:
        return (f'<span class="btn mj-acao mj-icone apagado" aria-disabled="true"{rotulo}>'
                f"{_icone_da_acao(acao.icone)}</span>")
    estado = (" em-curso" if em_curso else "" if veredito is None
              else " ok" if veredito.tocou else " falhou")
    ocupado = ' aria-busy="true"' if em_curso else ""
    return (f'<button class="btn mj-acao mj-icone{estado}" data-gesto="{GESTO_DA_ACAO}" '
            f'data-v="{_a(valor_da_acao(mod, acao.id))}"{rotulo}{ocupado}>'
            f"{_icone_da_acao(acao.icone)}</button>")


def _aparelhos_geridos(estado: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    return [ap for ap in itens_do_estado(estado, "aparelhos")
            if isinstance(ap.get("id"), str) and ap.get("id")]


def _chave_do_aparelho(g: Gestao, ap: Mapping[str, Any]) -> str:
    if not any(a.id == ACAO_DE_LIGAR for a in g.aparelhos.acoes):
        return ""
    ligado = ap.get("ligado") is not False
    em_curso = (ACAO_DE_LIGAR, str(ap["id"])) in g.em_curso
    classe = "mj-chave" + (" on" if ligado else "") + (" em-curso" if em_curso else "")
    marcado = f'role="switch" aria-checked="{"true" if ligado else "false"}"'
    if g.desligada:
        return f'<span class="{classe}" {marcado} aria-disabled="true"></span>'
    v = valor_da_acao(g.mod, ACAO_DE_LIGAR, str(ap["id"]))
    return (f'<span class="{classe}" {marcado} '
            f'data-gesto="{GESTO_DA_ACAO}" data-v="{_a(v)}" '
            f'data-ligado="{"0" if ligado else "1"}" data-dica="{DICA_DA_CHAVE}"></span>')


def _botoes_do_aparelho(g: Gestao, ap: Mapping[str, Any]) -> str:
    alvo = str(ap["id"])
    alcancavel = str(ap.get("estado") or "ligado") == "ligado"
    return "".join(acao_html(g.mod, a, alvo=alvo, em_curso=(a.id, alvo) in g.em_curso,
                             armada=armada_em(g.armada, a.id, alvo),
                             desligada=g.desligada or not (
                                 alcancavel or a.icone == ICONE_QUE_CONFIRMA))
                   for a in g.aparelhos.acoes if a.id != ACAO_DE_LIGAR)


def _barra_do_aparelho(g: Gestao, ap: Mapping[str, Any]) -> str:
    b = g.aparelhos.barra
    valor = ap.get("barra")
    if b is None or isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return ""
    v = min(b.maximo, max(b.minimo, float(valor)))
    numero = numero_do_deslizante(f"{v:g}", "", "", b.degraus, b.minimo, b.maximo)
    if g.desligada:
        gesto = 'disabled aria-disabled="true"'
    else:
        gesto = (f'data-gesto="{GESTO_DE_SOLTAR_A_BARRA}" '
                 f'data-v="{_a(valor_da_acao(g.mod, b.id, str(ap["id"])))}" '
                 f'data-hef-vivo="{GESTO_DA_BARRA_VIVA}" data-vez="{b.vez}" '
                 f'oninput="{_NUMERO_AO_ARRASTAR}"')
    dica = f' data-dica="{_a(b.dica)}"' if b.dica else ""
    return (f'<div class="mj-ap-barra"{dica}><span class="mj-ap-barra-rot">{_e(b.rotulo)}</span>'
            f'<span class="ext-desl"><input type="range" min="{b.minimo:g}" max="{b.maximo:g}" '
            f'step="{b.passo:g}" value="{v:g}" {gesto} aria-label="{_a(b.rotulo)}">'
            f'<b data-unidade="" data-zero=""{_degraus_do_numero(b.degraus)}>{_e(numero)}</b>'
            "</span></div>")


def _por_cento(bateria: Any) -> str:
    if isinstance(bateria, bool) or not isinstance(bateria, int):
        return ""
    return f'<span class="mj-pct">{max(0, min(100, bateria))}%</span>'


def _controles_no_cartao(g: Gestao, ap: Mapping[str, Any]) -> str:
    controles = list(ap.get("controles") or []) if g.controles else []
    if not controles:
        return ""
    alvo = str(ap["id"])
    com_rotulo = sum(1 for c in controles if c["tipo"] in TIPOS_COM_ROTULO) > 1
    partes = []
    for c in controles:
        em_curso = (str(c["id"]), alvo) in g.em_curso
        miolo = (_chave_do_controle(g.mod, alvo, c, em_curso, g.desligada) if c["tipo"] == "chave"
                 else _miolo_do_controle(g.mod, alvo, c, em_curso, g.desligada))
        dica = f' data-dica="{_a(c["dica"])}"' if c.get("dica") and c["tipo"] != "chave" else ""
        rotulo = (f'<span class="mj-ap-cc-rot">{_e(c.get("rotulo") or "")}</span>'
                  if com_rotulo and c["tipo"] in TIPOS_COM_ROTULO and c.get("rotulo") else "")
        linha = " mj-ap-cc-linha" if c["tipo"] == "deslizante" else ""
        partes.append(f'<span class="mj-ap-cc-um{linha}" '
                      f'data-controle-do-aparelho="{_a(c["id"])}"{dica}>{rotulo}{miolo}</span>')
    return f'<div class="mj-ap-cc">{"".join(partes)}</div>'


TIPOS_COM_ROTULO = frozenset({"escolha", "deslizante"})
_COR_DO_PLASTICO = re.compile(r"#[0-9a-fA-F]{6}")


def plastico_do_aparelho(ap: Mapping[str, Any], vivo: Any) -> str:
    jogador = ap.get("jogador")
    if isinstance(jogador, bool) or not isinstance(jogador, int) or vivo is None:
        return ""
    cor = next((str(c.cor) for c in getattr(vivo, "controles", ()) if c.jogador == jogador), "")
    return cor.lower() if _COR_DO_PLASTICO.fullmatch(cor) else ""


def _com_plastico(ap: Mapping[str, Any], vivo: Any) -> tuple[str, str]:
    cor = plastico_do_aparelho(ap, vivo)
    return (" com-plastico", f' style="--mj-plastico:{cor}"') if cor else ("", "")


def aparelhos_geridos_html(g: Gestao) -> str:
    cartoes = []
    for ap in _aparelhos_geridos(g.estado):
        como = como_esta(ap)
        chave = _chave_do_aparelho(g, ap)
        calado = g.controles and bool(chave) and ap.get("ligado") is False
        meio = "" if calado else como.vivo
        classe, estilo = _com_plastico(ap, g.vivo) if g.controles else ("", "")
        cartoes.append(
            f'<div class="mj-ap{como.fora}{classe}" data-alvo="{_a(ap["id"])}"{estilo}>'
            f'<div class="mj-ap-cab">{icone_html(ICONE_DO_APARELHO, como.cor)}'
            f'<span class="mj-ap-nome">{_e(ap.get("nome") or ap["id"])}</span>'
            f'{bateria_html(ap.get("bateria"))}{_por_cento(ap.get("bateria"))}'
            f'{chave}</div>{_barra_do_aparelho(g, ap)}'
            + (f'<div class="mj-ap-meio">{meio}</div>' if meio or not g.controles else "")
            + f'{_controles_no_cartao(g, ap)}'
            f'<div class="mj-ap-pe">{_botoes_do_aparelho(g, ap)}</div></div>')
    busca = ANDAMENTO_DO_PAREAR.ver(g.mod, g.estado)
    if not cartoes:
        return busca.html(vazio=True) or f'<div class="mj-ap-vazio">{SEM_APARELHOS}</div>'
    return busca.html(vazio=False) + "".join(cartoes)


SEM_APARELHOS = "Nenhum aparelho por aqui ainda."
SEM_CONTROLES = "Nenhum aparelho para ajustar aqui ainda."
COMECO_DO_MOTIVO_DA_BUSCA = "Procurando"
CHAVE_DAS_CONEXOES = "conexoes"
PRAZO_DA_BUSCA_S = 20.0
SILENCIO_QUE_ENCERRA_A_BUSCA_S = 5.0
FIM_DA_BUSCA_VISIVEL_S = 12.0
SEM_RAZAO_DA_BUSCA = "Ligue o aparelho e deixe-o perto."
NENHUM_NOVO = "Nenhum novo"


class Andamento(NamedTuple):
    fase: str = ""
    restam: int | None = None
    achou: tuple[str, ...] = ()
    razao: str = ""
    ligados: tuple[str, ...] = ()

    def html(self, *, vazio: bool) -> str:
        if not self.fase:
            return ""
        if self.fase == "busca":
            corpo = ('<span class="est est-amarelo"><i></i>Procurando aparelhos</span>'
                     + (f'<span class="mj-busca-resta">{self.restam} s</span>'
                        if self.restam is not None else ""))
            dica = ""
        elif self.achou:
            corpo = f'<span class="mj-busca-fim">Achou {_e(", ".join(self.achou))}</span>'
            dica = ""
        elif self.ligados:
            corpo = (f'<span class="mj-busca-fim">{NENHUM_NOVO} · '
                     f'já ligado: {_e(", ".join(self.ligados))}</span>')
            dica = ""
        else:
            corpo = '<span class="mj-busca-fim">Não achou nenhum aparelho</span>'
            dica = f' data-dica="{_a(self.razao)}"'
        classe = "mj-busca" + (" mj-ap-vazio" if vazio else "") + f" mj-busca-{self.fase}"
        return f'<div class="{classe}" role="status"{dica}>{corpo}</div>'


class AndamentoDoPareamento:
    def __init__(self, relogio: Callable[[], float] = time.monotonic) -> None:
        self._relogio = relogio
        self._trava = threading.Lock()
        self._buscas: dict[str, tuple[float, frozenset[str], float]] = {}
        self._fins: dict[str, tuple[float, Andamento]] = {}

    def limpar(self) -> None:
        with self._trava:
            self._buscas.clear()
            self._fins.clear()

    @staticmethod
    def _procurando(estado: Mapping[str, Any] | None) -> bool:
        return any(c.get("estado") == "procurando"
                   and str(c.get("motivo") or "").startswith(COMECO_DO_MOTIVO_DA_BUSCA)
                   for c in itens_do_estado(estado, CHAVE_DAS_CONEXOES))

    @staticmethod
    def _nomes(estado: Mapping[str, Any] | None) -> dict[str, str]:
        return {str(ap.get("id") or ap.get("nome")): str(ap.get("nome") or ap.get("id"))
                for ap in itens_do_estado(estado, "aparelhos")}

    @staticmethod
    def _ligados(estado: Mapping[str, Any] | None) -> tuple[str, ...]:
        return tuple(str(ap.get("nome") or ap.get("id"))
                     for ap in itens_do_estado(estado, "aparelhos") if como_esta(ap).ativo)

    @staticmethod
    def _razao(estado: Mapping[str, Any] | None) -> str:
        motivos = [f'{c.get("tipo") or "Conexão"}: {c.get("motivo") or PALAVRA_DO_ESTADO[c["estado"]]}'
                   for c in itens_do_estado(estado, CHAVE_DAS_CONEXOES)
                   if c.get("estado") in ("falhou", "procurando")]
        return ". ".join(motivos) + "." if motivos else SEM_RAZAO_DA_BUSCA

    def ver(self, mod: str, estado: Mapping[str, Any] | None) -> Andamento:
        agora = self._relogio()
        with self._trava:
            procurando = self._procurando(estado)
            nomes = self._nomes(estado)
            visto = self._buscas.get(mod)
            if visto is not None and agora - visto[2] > SILENCIO_QUE_ENCERRA_A_BUSCA_S:
                del self._buscas[mod]
            if procurando:
                desde, antes, _ = self._buscas.get(mod, (agora, frozenset(nomes), agora))
                self._buscas[mod] = (desde, antes, agora)
                self._fins.pop(mod, None)
                restam = PRAZO_DA_BUSCA_S - (agora - desde)
                return Andamento("busca", max(0, math.ceil(restam)) if restam > 0 else None)
            if mod in self._buscas:
                _, antes, _ = self._buscas.pop(mod)
                novos = tuple(n for i, n in nomes.items() if i not in antes)
                ligados = () if novos else self._ligados(estado)
                self._fins[mod] = (agora, Andamento(
                    "fim", None, novos, "" if novos or ligados else self._razao(estado),
                    ligados))
            quando, fim = self._fins.get(mod, (0.0, Andamento()))
            if fim.fase and agora - quando <= FIM_DA_BUSCA_VISIVEL_S:
                return fim
            self._fins.pop(mod, None)
            return Andamento()


ANDAMENTO_DO_PAREAR = AndamentoDoPareamento()


def aparelhos_na_coluna_html(g: Gestao) -> str:
    linhas = []
    for ap in itens_do_estado(g.estado, "aparelhos"):
        if not (isinstance(ap.get("id"), str) and ap.get("id")):
            linhas.append(_aparelho_html(ap))
            continue
        alvo = str(ap["id"])
        botoes = "".join(
            f'<span class="btn ico mj-acao apagado" aria-disabled="true" '
            f'data-dica="{_a(a.rotulo)}">{_icone_da_acao(a.icone) or _e(a.rotulo[:1])}</span>'
            if g.desligada else
            acao_html(g.mod, a, alvo=alvo, em_curso=(a.id, alvo) in g.em_curso, armada=True)
            if armada_em(g.armada, a.id, alvo) else
            f'<button class="btn ico mj-acao{" em-curso" if (a.id, alvo) in g.em_curso else ""}" '
            f'data-gesto="{GESTO_DA_ACAO}" data-v="{_a(valor_da_acao(g.mod, a.id, alvo))}" '
            f'data-dica="{_a(a.rotulo)}" aria-label="{_a(a.rotulo)}">'
            f'{_icone_da_acao(a.icone) or _e(a.rotulo[:1])}</button>'
            for a in g.aparelhos.acoes if a.id != ACAO_DE_LIGAR)
        como = como_esta(ap)
        nome = str(ap.get("nome") or alvo)
        linhas.append(
            f'<div class="ap mj-ap-linha{como.fora}" data-alvo="{_a(alvo)}">'
            f'{icone_html(ICONE_DO_APARELHO, como.cor)}'
            f'<span class="ap-nome" data-dica="{_a(nome)}">{_e(nome)}</span>'
            f'{bateria_html(ap.get("bateria"))}{botoes}{_chave_do_aparelho(g, ap)}</div>')
    return "".join(linhas)


ROTULO_DA_PALETA = "Cor"


def com_controles(estado: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    return [ap for ap in _aparelhos_geridos(estado) if ap.get("controles")]


def _fundo_do_ponto(cor: Any) -> str:
    cores = [c for c in (cor if isinstance(cor, list) else [cor])
             if isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c)]
    if len(cores) < 2:
        return cores[0] if cores else "transparent"
    passo = 360 // len(cores)
    fatias = ",".join(f"{c} 0 {passo * (n + 1)}deg" if n + 1 < len(cores) else f"{c} 0"
                      for n, c in enumerate(cores))
    return f"conic-gradient({fatias})"


def _pedido_do_controle(mod: str, alvo: str, c: Mapping[str, Any], quer: str,
                        desligada: bool = False) -> str:
    if desligada:
        return 'aria-disabled="true"'
    return (f'data-gesto="{GESTO_DA_ACAO}" data-v="{_a(valor_da_acao(mod, str(c["id"]), alvo))}" '
            f'data-quer="{_a(quer)}"')


GLIFO_DO_CONTROLE = {
    "lampada": ('<path d="M9 18h6M10 21.5h4"/><path d="M12 2.5a6.5 6.5 0 0 0-3.8 11.8c.5.4.8 1 .8 '
                '1.6V18h6v-2.1c0-.6.3-1.2.8-1.6A6.5 6.5 0 0 0 12 2.5z"/>'),
}


def _marca_do_controle(c: Mapping[str, Any]) -> str:
    desenho = GLIFO_DO_CONTROLE.get(str(c.get("icone") or ""), "")
    if desenho:
        return (f'<svg class="mj-cc-gl" viewBox="0 0 24 24" width="16" height="16" '
                f'aria-hidden="true">{desenho}</svg>')
    rotulo = str(c.get("rotulo") or "")
    return f'<span class="mj-cc-marca">{_e(rotulo)}</span>' if rotulo else ""


def _chave_do_controle(mod: str, alvo: str, c: Mapping[str, Any], em_curso: bool,
                       desligada: bool = False) -> str:
    ligada = c.get("valor") is True
    classe = "mj-chave" + (" on" if ligada else "") + (" em-curso" if em_curso else "")
    dica = str(c.get("dica") or c.get("rotulo") or "")
    atributo = f' data-dica="{_a(dica)}" aria-label="{_a(dica)}"' if dica else ""
    return (f'<span class="mj-cc-chave">{_marca_do_controle(c)}'
            f'<span class="{classe}" role="switch" aria-checked="{str(ligada).lower()}" '
            f'{_pedido_do_controle(mod, alvo, c, "0" if ligada else "1", desligada)}{atributo}>'
            '</span></span>')


def _botoes_do_controle(mod: str, alvo: str, c: Mapping[str, Any], opcoes: Sequence[Any],
                        desligada: bool = False) -> str:
    botoes = []
    for op in opcoes:
        aceso = op["id"] == c.get("valor")
        if c["tipo"] == "paleta":
            miolo = f'<i style="background:{_fundo_do_ponto(op.get("cor"))}"></i>'
            dica = str(op.get("rotulo") or op["id"])
        else:
            miolo, dica = _e(op.get("rotulo") or op["id"]), ""
        atributo = f' data-dica="{_a(dica)}"' if dica else ""
        classe = ' class="on"' if aceso else ""
        botoes.append(f'<button{classe} aria-pressed="{str(aceso).lower()}" '
                      f'{_pedido_do_controle(mod, alvo, c, str(op["id"]), desligada)}{atributo}>'
                      f'{miolo}</button>')
    return "".join(botoes)


def _deslizante_do_controle(mod: str, alvo: str, c: Mapping[str, Any], em_curso: bool,
                            desligada: bool = False) -> str:
    v = c.get("valor")
    v = c["minimo"] if isinstance(v, bool) or not isinstance(v, (int, float)) else v
    unidade = str(c.get("unidade") or "")
    gesto = ('disabled aria-disabled="true"' if desligada else
             f'data-gesto="{GESTO_DA_ACAO}" data-v="{_a(valor_da_acao(mod, str(c["id"]), alvo))}"')
    rotulo = str(c.get("rotulo") or c["id"])
    return (f'<span class="ext-desl mj-cc-desl{" em-curso" if em_curso else ""}">'
            f'<input type="range" min="{c["minimo"]:g}" max="{c["maximo"]:g}" '
            f'step="{c["passo"]:g}" value="{v:g}" {gesto} aria-label="{_a(rotulo)}" '
            f'oninput="{_NUMERO_AO_ARRASTAR}"><b data-unidade="{_a(unidade)}" data-zero="">'
            f'{_e(numero_do_deslizante(f"{v:g}", unidade))}</b></span>')


def _miolo_do_controle(mod: str, alvo: str, c: Mapping[str, Any], em_curso: bool,
                       desligada: bool = False) -> str:
    if c["tipo"] == "deslizante":
        return _deslizante_do_controle(mod, alvo, c, em_curso, desligada)
    opcoes = list(c.get("opcoes") or [])
    fileiras = ([[o for o in opcoes if not isinstance(o.get("cor"), list)],
                 [o for o in opcoes if isinstance(o.get("cor"), list)]]
                if c["tipo"] == "paleta" else [opcoes])
    classe = "mj-cores" + (" mj-pontos" if c["tipo"] == "paleta" else "") + (
        " em-curso" if em_curso else "")
    return "".join(f'<span class="{classe}" role="group">'
                   f"{_botoes_do_controle(mod, alvo, c, f, desligada)}</span>"
                   for f in fileiras if f)


def _linha_do_controle(mod: str, alvo: str, c: Mapping[str, Any], em_curso: bool,
                       desligada: bool = False) -> str:
    rotulo = str(c.get("rotulo")
                 or (ROTULO_DA_PALETA if c["tipo"] == "paleta" else ""))
    miolo = (_chave_do_controle(mod, alvo, c, em_curso, desligada) if c["tipo"] == "chave"
             else _miolo_do_controle(mod, alvo, c, em_curso, desligada))
    dica = f' data-dica="{_a(c["dica"])}"' if c.get("dica") and c["tipo"] != "chave" else ""
    return (f'<div class="mj-cc-linha" data-controle-do-aparelho="{_a(c["id"])}"{dica}>'
            f'<span class="mj-cc-rot">{_e(rotulo)}</span>'
            f'<span class="mj-cc-ctrl">{miolo}</span></div>')


def controles_dos_aparelhos_html(mod: str, estado: Mapping[str, Any] | None,
                                 em_curso: frozenset[tuple[str, str]] = frozenset(),
                                 desligada: bool = False, vivo: Any = None) -> str:
    cartoes = []
    for ap in com_controles(estado):
        alvo = str(ap["id"])
        controles = list(ap["controles"])
        cabeca = next((c for c in controles if c["tipo"] == "chave"), None)
        chave = (_chave_do_controle(mod, alvo, cabeca, (str(cabeca["id"]), alvo) in em_curso,
                                    desligada) if cabeca else "")
        linhas = "".join(_linha_do_controle(mod, alvo, c, (str(c["id"]), alvo) in em_curso,
                                            desligada)
                         for c in controles if c is not cabeca)
        como = como_esta(ap)
        classe, estilo = _com_plastico(ap, vivo)
        cartoes.append(
            f'<div class="mj-ap mj-cc{como.fora}{classe}" data-alvo="{_a(alvo)}"{estilo}>'
            f'<div class="mj-ap-cab">'
            f'{icone_html(ICONE_DO_APARELHO, como.cor)}'
            f'<span class="mj-ap-nome">{_e(ap.get("nome") or alvo)}</span>{chave}</div>'
            f"{linhas}</div>")
    return "".join(cartoes) or f'<div class="mj-cc-vazio">{SEM_CONTROLES}</div>'


def em_ordem(nomes: Sequence[str], abas: Sequence[str] = ()) -> list[str]:
    dadas = [n for n in dict.fromkeys(abas) if n in nomes]
    return dadas + [n for n in nomes if n not in dadas]


def _grupos_com_as_pecas(opcoes: Sequence[OpcaoDaJanela], acoes: Sequence[AcaoDaJanela],
                         aparelhos: AparelhosDaJanela | None, controles: str = "",
                         abas: Sequence[str] = ()) -> list[str]:
    nomes = [aparelhos.grupo if aparelhos else "", *(a.grupo for a in acoes),
             *(o.grupo for o in opcoes), controles]
    ordem = list(dict.fromkeys(n for n in nomes if n))
    return em_ordem(ordem, abas) or ["Opções"]


def _abas_com_as_pecas(opcoes: Sequence[OpcaoDaJanela], aba: str, *, mod: str,
                       acoes: Sequence[AcaoDaJanela], gestao: Gestao | None,
                       controles: tuple[str, str] = ("", ""), armada: Sequence[str] = (),
                       desligada: bool = False, pagina: tuple[str, str] | None = None,
                       abas: Sequence[str] = (),
                       vereditos: Mapping[str, Veredito] | None = None,
                       estado: Mapping[str, Any] | None = None,
                       painel: Painel | None = None) -> str:
    nomes = _grupos_com_as_pecas(opcoes, acoes, gestao.aparelhos if gestao else None,
                                 controles[0], abas)
    primeiro = nomes[0]
    por_aba: dict[str, list[OpcaoDaJanela]] = {n: [] for n in nomes}
    for o in opcoes:
        por_aba[o.grupo or primeiro].append(o)
    acoes_da: dict[str, list[AcaoDaJanela]] = {n: [] for n in nomes}
    for a in acoes:
        if not a.cartao:
            acoes_da[a.grupo or primeiro].append(a)
    aberta, da_pagina = _aba_aberta(aba, nomes, pagina[0] if pagina else None)
    em_curso = gestao.em_curso if gestao else frozenset()
    nos_cartoes = acoes_dos_cartoes_html(mod, acoes, em_curso, armada, desligada, vereditos,
                                         estado)
    telas: list[tuple[str, str]] = []
    so_uma = len(nomes) == 1 and pagina is None
    for n, nome in enumerate(nomes):
        partes = []
        fileira = ""
        if acoes_da[nome]:
            barra = barra_de_acoes_html(mod, acoes_da[nome], em_curso, armada, desligada,
                                        vereditos, estado=estado)
            fileira = f'<div class="mj-acoes" id="mod-acoes-{n}">{barra}</div>'
        lista = (f'<div class="mj-aps" id="mod-aparelhos">{aparelhos_geridos_html(gestao)}</div>'
                 if gestao and gestao.aparelhos.grupo == nome else "")
        ccs = (f'<div class="mj-aps mj-ccs" id="mod-controles">{controles[1]}</div>'
               if controles[0] and controles[0] == nome and not (gestao and gestao.controles)
               else "")
        chave, linhas = chave_da_aba(nome, por_aba[nome])
        das_linhas = (_linhas_da_aba(n, linhas, chave, nos_cartoes, painel, so_uma)
                      if linhas or (so_uma and chave) else "")
        if das_linhas and (lista or ccs):
            partes += [fileira, das_linhas, lista, ccs]
        else:
            partes += [f'<div class="mj-sec">{fileira}{lista}</div>' if fileira and lista
                       else fileira + lista, ccs, das_linhas]
        telas.append((
            f'{_radio_da_aba(n, nome, aberta, mod)}'
            f'<label for="mj-aba-{n}">{_e(nome)}{_bolinha_da_aba(n, chave)}</label>',
            f'<div class="mj-tela" id="{PEDACO}tela-{n}">{"".join(partes)}</div>'))
    if pagina is not None:
        telas.append(_aba_da_pagina(len(telas), pagina, da_pagina, mod))
    return cartao_das_abas(telas)


def acoes_por_aba(opcoes: Sequence[OpcaoDaJanela], acoes: Sequence[AcaoDaJanela],
                  aparelhos: AparelhosDaJanela | None,
                  controles: str = "", abas: Sequence[str] = ()) -> dict[int, tuple[AcaoDaJanela, ...]]:
    nomes = _grupos_com_as_pecas(opcoes, acoes, aparelhos, controles, abas)
    soltas = [a for a in acoes if not a.cartao]
    return {n: tuple(a for a in soltas if (a.grupo or nomes[0]) == nome)
            for n, nome in enumerate(nomes) if any((a.grupo or nomes[0]) == nome for a in soltas)}


def _y_do_rastro(v: float) -> str:
    return f"{96 - 92 * max(0.0, min(1.0, v)):.1f}"


def rastro_html(vivo: LivreAoVivo) -> str:
    inicio = vivo.agora - RASTRO_S
    antes = [v for t, v in vivo.rastro if t < inicio]
    atual = antes[-1] if antes else (0.0 if vivo.rastro else vivo.valor)
    pontos = [f"0,{_y_do_rastro(atual)}"]
    for t, v in vivo.rastro:
        if t < inicio:
            continue
        x = f"{(t - inicio) / RASTRO_S * 1000:.0f}"
        pontos += [f"{x},{_y_do_rastro(atual)}", f"{x},{_y_do_rastro(v)}"]
        atual = v
    pontos.append(f"1000,{_y_do_rastro(atual)}")
    classe = "mj-rastro gravando" if vivo.gravando else "mj-rastro"
    return (f'<svg class="{classe}" viewBox="0 0 1000 100" preserveAspectRatio="none" '
            f'aria-hidden="true"><line x1="0" y1="50" x2="1000" y2="50"/>'
            f'<polyline points="{" ".join(pontos)}"/></svg>')


def alvos_do_livre_html(g: Gestao | None) -> str:
    if g is None or not any(a.id == ACAO_DE_LIGAR for a in g.aparelhos.acoes):
        return ""
    chips = []
    for ap in _aparelhos_geridos(g.estado):
        ligado = ap.get("ligado") is not False
        em_curso = " em-curso" if (ACAO_DE_LIGAR, str(ap["id"])) in g.em_curso else ""
        v = valor_da_acao(g.mod, ACAO_DE_LIGAR, str(ap["id"]))
        aceso = " on" if como_esta(ap).ativo else " fora"
        chips.append(f'<span class="chip mj-alvo{aceso}{em_curso}" '
                     f'data-gesto="{GESTO_DA_ACAO}" data-v="{_a(v)}" '
                     f'data-ligado="{"0" if ligado else "1"}" data-dica="{DICA_DA_CHAVE}">'
                     f'{_e(ap.get("nome") or ap["id"])}</span>')
    return "".join(chips)


def _formas_do_livre_html(o: OpcaoDaJanela) -> str:
    formas = o.valor if isinstance(o.valor, Mapping) else {}
    chips = []
    for nome, passos in formas.items():
        pares = [(float(f), float(t)) for f, t in passos]
        duracao = sum(t for _f, t in pares)
        chips.append(
            f'<span class="chip mj-forma" data-dica="{len(pares)} passos, {duracao:.1f} s">'
            f'{_onda_da_forma(pares)}<span>{_e(nome)}</span>'
            f'<button class="mj-x" data-gesto="{GESTO_DE_ESQUECER_A_FORMA}" '
            f'data-v="{_a(o.mod)}:{_a(o.id)}:{_a(nome)}" aria-label="Esquecer «{_a(nome)}»" '
            f'data-dica="Esquecer «{_a(nome)}»">\u00d7</button></span>')
    return "".join(chips)


def modos_do_livre_html(o: OpcaoDaJanela) -> str:
    if not o.modo:
        return ""
    aceso = ' class="on"'
    botoes = "".join(
        f'<button{aceso if valor == o.modo else ""} data-modo="{valor}" '
        f'data-gesto="{GESTO_DO_MODO}" data-v="{_a(o.mod)}:{_a(o.id)}:{valor}" '
        f'aria-pressed="{str(valor == o.modo).lower()}" aria-label="{dica}" data-dica="{dica}">'
        f'<svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true">'
        f'<path d="{traco}"/></svg></button>'
        for valor, dica, traco in MODOS_DA_FAIXA)
    return f'<span class="seg mj-modos" role="group" aria-label="Ao soltar">{botoes}</span>'


def faixa_do_livre_html(o: OpcaoDaJanela, vivo: LivreAoVivo, gestao: Gestao | None, *,
                        fora: str = "") -> str:
    v = round(max(0.0, min(1.0, vivo.valor)) * 100)
    trilho = ((f'class="mj-trilho fora" data-dica="{_a(fora)}"' if fora else 'class="mj-trilho"')
              + f' data-campo="{CAMPO_DA_BARRA_FORA}" data-hef-alvo="classe"'
              ' data-hef-classe="fora" data-hef-razao="sim"')
    gravar = ("btn mj-gravar on", "true") if vivo.gravando else ("btn mj-gravar", "false")
    return f'''<div class="mj-faixa" data-livre="{_a(o.id)}">
      <div class="mj-faixa-topo"><span class="pc-sub">{_e(o.rotulo)}</span></div>
      <div class="mj-livre-rastro" id="mod-livre-rastro">{rastro_html(vivo)}</div>
      <div {trilho} style="--v:{v}"><input type="range" min="0" max="100" step="1" value="{v}" data-hef-vivo="{GESTO_DO_LIVRE}" data-gesto="{GESTO_DE_SOLTAR}" data-v="{_a(o.mod)}:{_a(o.id)}" aria-label="{_a(o.rotulo)}" oninput="{NUMERO_DO_LIVRE}"><output>{v}</output></div>
      <div class="mj-faixa-pe" id="{PEDACO}livre-pe">{modos_do_livre_html(o)}
        <button class="{gravar[0]}" data-gesto="{GESTO_DE_GRAVAR}" data-v="{_a(o.mod)}:{_a(o.id)}" aria-pressed="{gravar[1]}" data-dica="{DICA_DO_GRAVAR}"><i></i>Gravar</button>
        <span class="mj-alvos" id="mod-livre-alvos">{alvos_do_livre_html(gestao)}</span>
        <span class="mj-formas">{_formas_do_livre_html(o)}</span>
      </div>
    </div>'''


GESTO_DO_ALVO = "clicar-no-alvo"
GESTO_DE_ZERAR_O_ALVO = "zerar-o-alvo"
ROTULO_DO_ZERAR = "Zerar"
DICA_DO_ALVO = "Clique aqui, ou deixe a extensão clicar: a trilha mostra os cliques que chegam"


def faixa_do_alvo_html(o: OpcaoDaJanela, teto: OpcaoDaJanela | None, parada: bool) -> str:
    valor = teto.valor if teto is not None and isinstance(teto.valor, (int, float)) else 0
    topo = max(float(teto.maximo) if teto is not None else 0.0, float(valor), 1.0)
    alvo = f"{_a(o.mod)}:{_a(o.id)}"
    numero = f"{valor:g}"
    return f'''<div class="mj-faixa mj-ao-vivo{" parada" if parada else ""}" data-alvo="{_a(o.id)}" data-teto="{valor:g}" data-topo="{topo:g}">
      <div class="mj-faixa-topo"><span class="pc-sub">{_e(o.rotulo)}</span></div>
      <div class="mj-av-linha"><span class="mj-av-teto" data-dica="{_a(teto.rotulo if teto else "")}">{numero}</span>
        <div class="mj-av-vivo"><svg class="mj-av-trilha" viewBox="0 0 100 32" preserveAspectRatio="none" aria-hidden="true"><line class="mj-av-linha-teto" x1="0" x2="100" y1="{32 - 30 * float(valor) / topo:.2f}" y2="{32 - 30 * float(valor) / topo:.2f}"/><polyline class="mj-av-curva" points=""/></svg><output class="mj-av-agora">0 /s</output><button type="button" class="mj-av-alvo" data-gesto="{GESTO_DO_ALVO}" data-v="{alvo}" data-dica="{DICA_DO_ALVO}" aria-label="Alvo de teste dos cliques"><i>\u25ce</i><b class="mj-av-conta">0</b></button></div>
        <button type="button" class="btn mini mj-av-zerar" data-gesto="{GESTO_DE_ZERAR_O_ALVO}" data-v="{alvo}">{ROTULO_DO_ZERAR}</button>
      </div>
    </div>'''


ACOES_DO_DESENHO = (AcaoDaJanela("parear", "Parear", "Aparelhos", "procurar"),
                    AcaoDaJanela("copiar_p1", "Copiar", "Aparelhos", pedida=True, copia=True))
APARELHOS_DO_DESENHO = AparelhosDaJanela((
    AcaoDaJanela(ACAO_DE_LIGAR, "Ligar", icone="ligar"),
    AcaoDaJanela("testar", "Testar", icone="testar"),
    AcaoDaJanela("esquecer", "Esquecer", icone="esquecer"),
), "Aparelhos", BarraDaJanela("teto", "Teto", 0, 100, 1, 20, "A força mais alta deste aparelho"))
FORMAS_GRAVADAS_DO_DESENHO = {
    "Meu 1": ((0.2, 0.4), (0.6, 0.4), (1.0, 0.6), (0.4, 0.4)),
    "Meu 2": ((0.8, 0.2), (0.0, 0.2), (0.8, 0.2), (0.0, 0.2)),
}
CORES_DO_DESENHO: tuple[tuple[str, Any, str], ...] = (
    ("vermelho", "#ff5555", "Vermelho"), ("verde", "#50fa7b", "Verde"), ("azul", "#6c8cff", "Azul"),
    ("outono", "#ffb86c", "Outono"), ("magenta", "#ff79c6", "Magenta"), ("agua", "#8be9fd", "Água"),
    ("lilas", "#bd93f9", "Lilás"),
    ("fantasia", ["#8be9fd", "#ff79c6", "#ffb86c"], "Fantasia"),
    ("brasa", ["#bd93f9", "#ffb86c", "#ff5555"], "Brasa"),
    ("neon", ["#8be9fd", "#6c8cff", "#ff5555"], "Neon"))
CONTROLES_DO_DESENHO = "Luz e vibração"
ESTADO_DOS_GERIDOS_DO_DESENHO: dict[str, Any] = {
    **ESTADO_DO_DESENHO,
    "aparelhos": [
        {"id": "ap-1", "nome": "Aparelho 1", "barra": 80, "estado": "ligado", "ligado": True, "bateria": 80,
         "forca": 0.7, "controles": [
             {"id": "luz", "tipo": "chave", "valor": True, "dica": "Acesa", "icone": "lampada"},
             {"id": "cor", "tipo": "paleta", "valor": "magenta",
              "opcoes": [{"id": i, "cor": c, "rotulo": r}
                         for i, c, r in CORES_DO_DESENHO]}]},
        {"id": "ap-2", "nome": "Aparelho 2", "barra": 50, "estado": "ligado", "ligado": True, "bateria": 45,
         "forca": 0.3, "controles": [{"id": "luz", "tipo": "chave", "valor": False,
                                      "dica": "Acesa", "icone": "lampada"}]},
        {"id": "ap-3", "nome": "Aparelho 3", "barra": 100, "estado": "ligado", "ligado": True, "bateria": 62,
         "forca": 0.5},
        {"id": "ap-4", "nome": "Aparelho 4", "barra": 50, "estado": "ligado", "ligado": False, "bateria": 18,
         "forca": 0.0},
    ],
}
OPCOES_DO_DESENHO_DAS_PECAS = (
    OPCOES_DO_DESENHO_C[0]._replace(formas=(*FORMAS_DO_DESENHO, *FORMAS_GRAVADAS_DO_DESENHO.items())),
    *OPCOES_DO_DESENHO_C[1:],
    OpcaoDaJanela("exemplo", "ao-vivo", "Ao vivo", "livre",
                  {n: [list(p) for p in f] for n, f in FORMAS_GRAVADAS_DO_DESENHO.items()},
                  modo="soltar"),
)
LIVRE_DO_DESENHO = LivreAoVivo(0.65, False, tuple(
    (t / 10, 0.35 + 0.3 * ((t % 20) / 20 if (t // 20) % 2 == 0 else 1 - (t % 20) / 20))
    for t in range(0, 100, 2)), 10.0)


LIGAS_DO_DESENHO: dict[str, Liga] = {
    "usb": Liga("exemplo", "usar-usb", True),
    "bt": Liga("exemplo", "usar-bt", True, "adaptador", "Pendrive"),
    "rede": Liga("exemplo", "usar-rede", False),
}
ESTADO_DA_CONEXAO_DO_DESENHO: dict[str, Any] = {
    **ESTADO_DOS_GERIDOS_DO_DESENHO,
    "acoes": {"copiar_p1": "Código 4821-7305"},
    "conexoes": [
        *ESTADO_DO_DESENHO["conexoes"][:1],
        {"id": "bt", "tipo": "Bluetooth", "transporte": "bluetooth", "estado": "ligado",
         "escolhas": ["Automático", "Placa-mãe", "Pendrive"], "escolha": "Pendrive"},
        {"id": "rede", "tipo": "Telefone", "transporte": "rede", "estado": "desligado",
         "motivo": "Pelo app do telefone"},
    ],
}
