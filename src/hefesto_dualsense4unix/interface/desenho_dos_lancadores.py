#!/usr/bin/env python3
from __future__ import annotations

import dataclasses
import html
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from hefesto_dualsense4unix.integrations import censo_dos_lancadores as _censo
from hefesto_dualsense4unix.integrations import sandbox_dos_lancadores as _caixa

SELOS = {
    "ok": "CHEGAM",
    "warn": "COM IMPEDIMENTO",
    "off": "NÃO LOCALIZADO",
    "nao_sei": "NÃO SEI",
    "localizado": "LOCALIZADO",
}


@dataclass(frozen=True)
class Acao:
    rotulo: str
    classe: str = ""
    gesto: str = ""
    v: str = ""
    href: str = ""
    dica: str = ""


@dataclass(frozen=True)
class Lancador:
    chave: str
    nome: str
    selo: str
    jogos: str
    diz: str
    acoes: tuple[Acao, ...] = ()
    carimbo: str = ""
    fora: str = ""
    tem_lista: bool = False
    presente: bool = False
    fora_do_pino: str = ""


_DURO = "\u00a0"


def _e(txt: object) -> str:
    return html.escape(str(txt if txt is not None else ""),
                       quote=False).replace(_DURO, "&nbsp;")


def _a(txt: object) -> str:
    return _e(txt).replace('"', "&quot;")


def selo_html(selo: str) -> str:
    if selo not in SELOS:
        raise KeyError(
            f"selo {selo!r} não existe. Os que existem estão em `SELOS`, e "
            f"inventar um aqui deixaria o cartão sem cor — a única coisa que "
            f"esta aba mostra sem ler.")
    return f'<span class="lanc-selo {selo}">{SELOS[selo]}</span>'


def carimbo_html(texto: str) -> str:
    return f'<span class="carimbo">◆ {_e(texto)}</span>' if texto else ""


POR_JOGO = ("heroic",)


def sem_o_ambiente_html(chave: str, onde: tuple[str, ...]) -> str:
    if not onde:
        return ""
    if chave in POR_JOGO:
        return f"<b>{_plural(len(onde), 'jogo', 'jogos')} sem o ambiente do Hefesto</b>"
    return "<b>Sem o ambiente do Hefesto</b>"


def fora_do_pino_html(fora: tuple[tuple[str, str], ...], *, avulsa: bool = False) -> str:
    if not fora:
        return ""
    dica = " · ".join(f"{jogo}: {porque}" if jogo else porque for jogo, porque in fora)
    jogos = sum(1 for jogo, _ in fora if jogo)
    rotulo = f"{jogos} fora do Proton fixado" if jogos else "Fora do Proton fixado"
    avulsa_attr = ' style="margin-left:auto" tabindex="0"' if avulsa else ""
    return f'<span class="lf-imped"{avulsa_attr} data-dica="{_a(dica)}">{_e(rotulo)}</span>'


def contador_html(pontes: int) -> str:
    return carimbo_html(
        f"{_plural(pontes, 'jogo já sabe', 'jogos já sabem')} por onde entrar")


def acao_html(a: Acao) -> str:
    classe = f"btn {a.classe}".strip()
    endereco = f' data-gesto="{_a(a.gesto)}"' if a.gesto else ""
    valor = f' data-v="{_a(a.v)}"' if a.v else ""
    dica = f' data-dica="{_a(a.dica)}"' if a.dica else ""
    if a.href:
        return (f'<a class="{classe}" href="{_a(a.href)}"'
                f'{endereco}{valor}{dica}>{_e(a.rotulo)}</a>')
    return f'<button class="{classe}"{endereco}{valor}{dica}>{_e(a.rotulo)}</button>'


FILEIRA_VAZIA = "<!-- nada a oferecer neste cartão -->"

SEM_LISTA = "<!-- ainda não há lista para este cartão -->"

SEM_FRASE = "<!-- a primeira leitura da Steam ainda não voltou -->"

LISTA_VAZIA = "<!-- nenhum jogo pendente, tirado ou dispensado na Steam -->"


def acoes_html(lanc: Lancador) -> str:
    botoes = "\n".join(f"          {acao_html(a)}" for a in lanc.acoes)
    carimbo = carimbo_html(lanc.carimbo)
    if not botoes and not carimbo:
        miolo = FILEIRA_VAZIA
    else:
        miolo = f"{botoes}\n          {carimbo}" if carimbo else botoes
    return f"\n{miolo}\n        "


def valores_do_cartao(lanc: Lancador) -> dict[str, str]:
    fora = {
        f"{lanc.chave}-selo": selo_html(lanc.selo),
        f"{lanc.chave}-jogos": lanc.jogos,
        f"{lanc.chave}-diz": lanc.diz,
        f"{lanc.chave}-acoes": acoes_html(lanc),
    }
    if lanc.tem_lista:
        fora[f"{lanc.chave}-fora"] = lanc.fora
    return fora


@dataclass(frozen=True)
class JogoNaLista:
    appid: str
    rotulo: str
    porque: str
    gesto: str = ""
    botao: str = ""


def linhas_de_jogos(itens: list[JogoNaLista]) -> str:
    if not itens:
        return ""
    linhas = []
    for j in itens:
        botao = (
            f'<button class="btn mini" data-gesto="{_a(j.gesto)}" '
            f'data-v="{_a(j.appid)}">{_e(j.botao)}</button>'
            if j.gesto else ""
        )
        linhas.append(
            f'<div class="lanc-jogo"><span class="lanc-jogo-nome">{_e(j.rotulo)}</span>'
            f'<span class="lanc-jogo-porque">{_e(j.porque)}</span>{botao}</div>'
        )
    return "".join(linhas)


def conta_html(achados: int, impedidos: int) -> str:
    return (f'{_plural(achados, "localizado", "localizados")} '
            f'<span class="sep">·</span> '
            f'{_plural(impedidos, "com impedimento", "com impedimentos")}')


SUFIXOS = ("-selo", "-jogos", "-diz", "-acoes")


@dataclass(frozen=True)
class SemCenso:
    chave: str
    nome: str
    atalhos: tuple[str, ...] = ()
    comandos: tuple[str, ...] = ()
    declarado: bool = False
    janelas: tuple[str, ...] = ()
    titulo_do_jogo: str = ""
    leitor: _censo.LeitorPorProcesso | None = None
    modificacao: str = ""
    pela_porta: bool = False


def _de_fabrica(item: _censo.LancadorDeFabrica) -> SemCenso:
    bloco = item.bloco
    return SemCenso(bloco.chave, bloco.rotulo, bloco.atalhos, bloco.comandos, janelas=bloco.janelas)


SEM_FONTE: tuple[SemCenso, ...] = tuple(
    _de_fabrica(f) for f in _censo.DE_FABRICA if not f.interior_lido)

A_STEAM = next((_de_fabrica(f) for f in _censo.DE_FABRICA if f.interior_lido), None)
if A_STEAM is None:  # pragma: no cover
    raise RuntimeError("o pacote não traz o lançador da Steam (mods/de_fabrica/steam)")

EMBUTIDOS: tuple[SemCenso, ...] = tuple(_de_fabrica(f) for f in _censo.DE_FABRICA)


def procurados(declarados: tuple[SemCenso, ...] = ()) -> tuple[SemCenso, ...]:
    das_modificacoes = tuple(x for x in declarados if x.modificacao)
    declarados = tuple(x for x in declarados if not x.modificacao)
    novos = {x.chave: x for x in declarados}
    fora: list[SemCenso] = []
    for item in EMBUTIDOS:
        ensino = novos.pop(item.chave, None)
        if ensino is None:
            fora.append(item)
            continue
        fora.append(dataclasses.replace(
            item,
            atalhos=tuple(dict.fromkeys(item.atalhos + ensino.atalhos)),
            comandos=tuple(dict.fromkeys(item.comandos + ensino.comandos)),
            declarado=True))
    fora.extend(novos.values())
    for mod in das_modificacoes:
        onde = next((i for i, x in enumerate(fora) if x.chave == mod.chave), None)
        if onde is None:
            fora.append(mod)
            continue
        ja = fora[onde]
        fora[onde] = dataclasses.replace(
            ja,
            atalhos=tuple(dict.fromkeys(ja.atalhos + mod.atalhos)),
            comandos=tuple(dict.fromkeys(ja.comandos + mod.comandos)),
            janelas=tuple(dict.fromkeys(ja.janelas + mod.janelas)),
            titulo_do_jogo=ja.titulo_do_jogo or mod.titulo_do_jogo,
            leitor=ja.leitor or mod.leitor)
    return tuple(fora)

DIZ_SEM_FONTE = "<b>O perfil casa pelo nome do processo e pela janela.</b>"


AINDA_LENDO = "…"

STEAM = "steam"

ABRIR = "abrir-lancador"


ADICIONAR = "adicionar-lancador"

ADICIONAR_ROTULO = "Localizar este lançador"

APONTAR_ROTULO = "Outro caminho"
APONTAR_DICA = "Apontar outro caminho para este lançador"

CONFIGURAR_ROTULO = "Configurar"
IDENTIFICAR_ROTULO = "Identificar"

DIZ_NAO_ACHEI = "<b>Fora dos caminhos conhecidos</b>"

DIZ_NAO_LI = "<b>Biblioteca da Steam ilegível</b>"


PROCURAR_O_ARQUIVO = "procurar-o-arquivo"

PROCURAR_O_ARQUIVO_ROTULO = "Escolher o arquivo…"


REMOVER = "esquecer-lancador"

REMOVER_ROTULO = "Tirar daqui"

TELA_DO_NOVO = "novo-lancador"

NOVO_ROTULO = "lanc-novo-rotulo"
NOVO_ALVO = "lanc-novo-alvo"
NOVO_COMO = "lanc-novo-como"


def linha_do_wrapper_html(linha: str) -> str:
    return (f'<div class="linha-do-wrapper"><code>{_e(linha)}</code></div>'
            if linha else "")


@dataclass(frozen=True)
class DoDisco:
    resumos: tuple[tuple[str, str], ...] = ()
    pontes: tuple[tuple[str, int], ...] = ()

    sem_ambiente: tuple[tuple[str, tuple[str, ...]], ...] = ()

    fora_do_pino: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = ()

    def resumo(self, chave: str) -> str:
        return dict(self.resumos).get(chave, "")

    def pontes_de(self, chave: str) -> int:
        return dict(self.pontes).get(chave, 0)

    def sem_ambiente_de(self, chave: str) -> tuple[str, ...]:
        return dict(self.sem_ambiente).get(chave, ())

    def fora_do_pino_de(self, chave: str) -> tuple[tuple[str, str], ...]:
        return dict(self.fora_do_pino).get(chave, ())


SEM_DISCO = DoDisco()


def medir_no_disco(onde_estao: tuple[tuple[str, str], ...],
                   declarados: tuple[SemCenso, ...] = (),
                   lar: Path | None = None,
                   raiz_sistema: Path | None = None,
                   com_ponte: frozenset[str] = frozenset(),
                   da_porta: Mapping[str, object] | None = None) -> DoDisco:
    onde = dict(onde_estao)
    itens = [x for x in procurados(declarados) if x.chave != STEAM]
    vistos: list[str] = []
    for item in itens:
        if item.chave == "flatpak" or not onde.get(item.chave):
            continue
        for app_id in _caixa.app_ids_do_cartao(item.atalhos,
                                               onde.get(item.chave), lar,
                                               raiz_sistema):
            if app_id not in vistos:
                vistos.append(app_id)
    caixas = resposta_do_flatpak(tuple(vistos), lar, raiz_sistema)

    resumos: list[tuple[str, str]] = []
    pontes: list[tuple[str, int]] = []
    for item in itens:
        if not onde.get(item.chave):
            continue
        if item.leitor is None and da_porta is not None and item.chave in da_porta:
            biblioteca = _censo.biblioteca_da_porta(item.nome, da_porta[item.chave])
        else:
            biblioteca = _censo.biblioteca_do_cartao(item.chave, lar, leitor=item.leitor)
        linha = biblioteca.resumo
        if not linha and item.chave == "flatpak":
            linha = caixas
        if linha:
            resumos.append((item.chave, linha))
        classes = {j.classe_de_janela.casefold() for j in biblioteca.jogos
                   if j.classe_de_janela}
        pontes.append((item.chave, len(classes & com_ponte)))
    return DoDisco(tuple(resumos), tuple(pontes))


@dataclass(frozen=True)
class Leitura:
    com_wrapper: tuple[str, ...] = ()
    reparaveis: tuple[tuple[str, str, str], ...] = ()
    intocaveis: tuple[tuple[str, str, str], ...] = ()
    recusados: tuple[tuple[str, str], ...] = ()
    dispensados: tuple[tuple[str, str], ...] = ()
    instalados: int = 0
    pontes: int = 0
    onde_estao: tuple[tuple[str, str], ...] = ()
    declarados: tuple[SemCenso, ...] = ()
    linha: str = ""
    erros: tuple[str, ...] = ()
    do_disco: DoDisco = SEM_DISCO
    viraram_extensao: tuple[tuple[str, str, str], ...] = ()

    @property
    def onde_esta_a_steam(self) -> str | None:
        return dict(self.onde_estao).get(STEAM)

    @property
    def viu_a_biblioteca(self) -> bool:
        return bool(self.erros or self.com_wrapper or self.reparaveis
                    or self.intocaveis or self.recusados or self.instalados)


def _plural(n: int, um: str, muitos: str) -> str:
    return f"{n} {um if n == 1 else muitos}"


def lista_de_jogos(lida: Leitura) -> str:
    itens = [
        JogoNaLista(appid=a, rotulo=r, porque=p,
                    gesto="tirar-daqui", botao="Não usar neste jogo")
        for a, r, p in lida.reparaveis
    ]
    itens += [JogoNaLista(appid=a, rotulo=r, porque=p)
              for a, r, p in lida.intocaveis]
    itens += [
        JogoNaLista(appid=a, rotulo=r, porque="você tirou",
                    gesto="voltar-a-usar", botao="Voltar a usar")
        for a, r in lida.recusados
    ]
    itens += [
        JogoNaLista(appid=a, rotulo=r, porque="você mandou não perguntar mais")
        for a, r in lida.dispensados
    ]
    return linhas_de_jogos(itens) or LISTA_VAZIA


def acao_de_localizar(chave: str, rotulo: str = ADICIONAR_ROTULO) -> Acao:
    dica = APONTAR_DICA if rotulo == APONTAR_ROTULO else ""
    return Acao(rotulo, "", ADICIONAR, chave, href=f"#{TELA_DO_NOVO}", dica=dica)


def acao_de_tirar(chave: str) -> Acao:
    return Acao(REMOVER_ROTULO, "", REMOVER, chave)


TELA_DA_ESCOLHA = "escolher-jogo"
ESCOLHA = "lanc-escolha-jogo"

EXCLUIR = "adicionar-a-exclusao"
EXCLUIR_ROTULO = "Lista de exclusão"
DICA_EXCLUIR = (
    "Adicionar jogo à lista de exclusão do Hefesto: o jogo passa a ver o "
    "controle como se o Hefesto não estivesse instalado — sem modo, sem "
    "perfil, sem luz, sem vibração do Hefesto, sem Proton fixado. «Tirar da "
    "lista» devolve tudo.")

CRIAR_PERFIL = "criar-perfil-para-um-jogo"
CRIAR_PERFIL_ROTULO = "Criar perfil"
CRIAR_PERFIL_TITULO = "Criar perfil para um jogo"


def acao_de_excluir(chave: str) -> Acao:
    return Acao(EXCLUIR_ROTULO, "", EXCLUIR, chave,
                href=f"#{TELA_DA_ESCOLHA}", dica=DICA_EXCLUIR)


def acao_de_criar_perfil(chave: str) -> Acao:
    return Acao(CRIAR_PERFIL_ROTULO, "", CRIAR_PERFIL, chave,
                href=f"#{TELA_DA_ESCOLHA}", dica=CRIAR_PERFIL_TITULO)


def fileira_comum(chave: str) -> tuple[Acao, ...]:
    return (Acao("Abrir o lançador", "", ABRIR, chave),
            acao_de_criar_perfil(chave),
            acao_de_localizar(chave, APONTAR_ROTULO),
            acao_de_excluir(chave))


@dataclass(frozen=True)
class JogoParaEscolher:
    chave: str
    nome: str
    instalado: bool = True
    marcado: bool = False


def cartao_da_steam(lida: Leitura | None) -> Lancador:
    abrir = Acao("Abrir o lançador", "", ABRIR, STEAM)
    criar = acao_de_criar_perfil(STEAM)
    tirar = ((acao_de_tirar(STEAM),)
             if any(x.chave == STEAM for x in (lida.declarados if lida else ()))
             else ())
    if lida is None:
        return Lancador(
            chave=STEAM, nome="Steam", selo="nao_sei", jogos=AINDA_LENDO,
            diz=SEM_FRASE,
            acoes=(abrir, criar), fora=SEM_LISTA, tem_lista=True)
    if lida.onde_esta_a_steam == "" and not lida.viu_a_biblioteca:
        return Lancador(
            chave=STEAM, nome="Steam", selo="off", jogos="—",
            diz=DIZ_NAO_ACHEI, acoes=(acao_de_localizar(STEAM), *tirar),
            fora=SEM_LISTA, tem_lista=True)
    if lida.erros:
        return Lancador(
            chave=STEAM, nome="Steam", selo="nao_sei", jogos="—",
            diz=DIZ_NAO_LI,
            acoes=(Acao("Procurar de novo", "", "procurar", STEAM), abrir, criar,
                   *tirar),
            fora=SEM_LISTA, tem_lista=True)

    falta = len(lida.reparaveis)
    if falta:
        diz = f"<b>{_plural(falta, 'jogo', 'jogos')} sem o atalho</b>"
        selo = "warn"
    else:
        diz = ""
        selo = "localizado"

    if lida.intocaveis and lida.linha:
        diz = diz + linha_do_wrapper_html(lida.linha)

    acoes = fileira_comum(STEAM)
    diz = contador_html(lida.pontes) + (f"<br>{diz}" if diz else "")

    acoes = (*acoes, *tirar)

    return Lancador(
        chave=STEAM, nome="Steam", selo=selo,
        jogos=_plural(lida.instalados, "jogo instalado", "jogos instalados"),
        diz=diz, acoes=acoes,
        fora=lista_de_jogos(lida), tem_lista=True,
        presente=bool(lida.onde_esta_a_steam) or lida.viu_a_biblioteca)


def resposta_do_flatpak(vizinhos: tuple[str, ...], lar: Path | None = None,
                        raiz_sistema: Path | None = None) -> str:
    return _caixa.resposta_do_flatpak(vizinhos, lar, raiz_sistema).resumo


def cartao_sem_censo(item: SemCenso, onde: str | None,
                     do_disco: DoDisco = SEM_DISCO) -> Lancador:
    abrir = (Acao("Abrir o lançador", "", ABRIR, item.chave),)
    localizar = (acao_de_localizar(item.chave),)
    tirar = (acao_de_tirar(item.chave),) if item.declarado else ()
    if onde is None:
        return Lancador(chave=item.chave, nome=item.nome, selo="nao_sei",
                        jogos="—", diz=DIZ_SEM_FONTE, acoes=abrir + tirar)
    if not onde:
        return Lancador(chave=item.chave, nome=item.nome, selo="off",
                        jogos="—", diz=DIZ_NAO_ACHEI,
                        acoes=localizar + tirar)
    resumo = do_disco.resumo(item.chave)
    faltas = [linha for linha in (
        sem_o_ambiente_html(item.chave, do_disco.sem_ambiente_de(item.chave)),
        fora_do_pino_html(do_disco.fora_do_pino_de(item.chave))) if linha]
    return Lancador(
        chave=item.chave, nome=item.nome, selo="warn" if faltas else "localizado",
        jogos=resumo or "—",
        diz=contador_html(do_disco.pontes_de(item.chave)) + "".join(f"<br>{x}" for x in faltas),
        acoes=fileira_comum(item.chave) + tirar, presente=True)


def cartoes(lida: Leitura | None) -> list[Lancador]:
    onde_estao = dict(lida.onde_estao) if lida is not None else {}
    do_disco = lida.do_disco if lida is not None else SEM_DISCO
    fora = [cartao_da_steam(lida)]
    for item in procurados(lida.declarados if lida is not None else ()):
        if item.chave == STEAM:
            continue
        fora.append(cartao_sem_censo(item, onde_estao.get(item.chave), do_disco))
    return [dataclasses.replace(
        x, fora_do_pino=fora_do_pino_html(do_disco.fora_do_pino_de(x.chave))) for x in fora]


OUTROS = "outros"

NOME_DOS_OUTROS = "Outros"

NOMES_DE_QUEM_SEM_CARTAO = {
    **{f.bloco.chave: f.bloco.rotulo for f in _censo.SEM_CARTAO}, "umu": "umu-run"}


def os_outros(lida: Leitura | None, com_cartao: Sequence[Lancador]) -> Lancador | None:
    do_disco = lida.do_disco if lida is not None else SEM_DISCO
    nomes = {**NOMES_DE_QUEM_SEM_CARTAO,
             **{chave: nome for chave, nome, _ in (lida.viraram_extensao if lida else ())}}
    com = {x.chave for x in com_cartao}
    fora = tuple(
        (f"{jogo} ({nome})", porque) if jogo else ("", f"{nome}: {porque}")
        for chave, linhas in do_disco.fora_do_pino if chave not in com
        for nome in (nomes.get(chave, chave),)
        for jogo, porque in linhas)
    if not fora:
        return None
    return Lancador(chave=OUTROS, nome=NOME_DOS_OUTROS, selo="off", jogos="", diz="",
                    fora_do_pino=fora_do_pino_html(fora, avulsa=True))


@dataclass
class Quadro:
    lancadores: list[Lancador] = field(default_factory=list)

    @property
    def achados(self) -> int:
        return sum(1 for x in self.lancadores if x.presente)

    @property
    def impedidos(self) -> int:
        return sum(1 for x in self.lancadores if x.selo == "warn")

    def valores(self) -> dict[str, str]:
        fora: dict[str, str] = {"lanc-conta": conta_html(self.achados, self.impedidos)}
        for lanc in self.lancadores:
            fora.update(valores_do_cartao(lanc))
        return fora


__all__ = [
    "ABRIR",
    "ADICIONAR",
    "ADICIONAR_ROTULO",
    "AINDA_LENDO",
    "APONTAR_ROTULO",
    "A_STEAM",
    "CONFIGURAR_ROTULO",
    "DIZ_NAO_ACHEI",
    "DIZ_NAO_LI",
    "DIZ_SEM_FONTE",
    "EMBUTIDOS",
    "IDENTIFICAR_ROTULO",
    "NOMES_DE_QUEM_SEM_CARTAO",
    "NOME_DOS_OUTROS",
    "NOVO_ALVO",
    "NOVO_COMO",
    "NOVO_ROTULO",
    "OUTROS",
    "PROCURAR_O_ARQUIVO",
    "PROCURAR_O_ARQUIVO_ROTULO",
    "REMOVER",
    "REMOVER_ROTULO",
    "SELOS",
    "SEM_DISCO",
    "SEM_FONTE",
    "SEM_LISTA",
    "STEAM",
    "SUFIXOS",
    "TELA_DO_NOVO",
    "Acao",
    "DoDisco",
    "JogoNaLista",
    "Lancador",
    "Leitura",
    "Quadro",
    "SemCenso",
    "acao_de_localizar",
    "acao_de_tirar",
    "acao_html",
    "acoes_html",
    "carimbo_html",
    "cartao_da_steam",
    "cartao_sem_censo",
    "cartoes",
    "conta_html",
    "linha_do_wrapper_html",
    "linhas_de_jogos",
    "lista_de_jogos",
    "medir_no_disco",
    "os_outros",
    "procurados",
    "resposta_do_flatpak",
    "selo_html",
    "valores_do_cartao",
]
