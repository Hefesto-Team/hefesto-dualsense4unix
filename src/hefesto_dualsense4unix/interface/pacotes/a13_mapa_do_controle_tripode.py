from __future__ import annotations

import html
import json
import math
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import monta

from hefesto_dualsense4unix.core import modos
from hefesto_dualsense4unix.interface import mapa_do_tripode
from hefesto_dualsense4unix.utils import area_de_transferencia
from hefesto_dualsense4unix.utils.catalogo_do_tripode import (
    FALTA,
    FIEL,
    PRONTO,
    Catalogo,
    Chave,
    Conta,
    Defeito,
    catalogo_em_dia,
)
from hefesto_dualsense4unix.utils.escrita_inteira import escrever_inteiro
from hefesto_dualsense4unix.utils.i18n import t, tn
from hefesto_dualsense4unix.utils.logging_config import caminho_do_registro
from hefesto_dualsense4unix.utils.repo_files import encontrar_arquivo_do_repo
from hefesto_dualsense4unix.utils.ultimos_minutos import (
    CHEGOU,
    NOME_DO_ARQUIVO,
    SAIU,
    TROCOU,
    VOLTOU,
    Acontecimento,
    Quem,
    Trecho,
    trecho_em_dia,
)

from . import Contexto, coracao, fios, gesto
from . import a06_navegacao as a06
from .nome_do_jogador import como_se_chama

PAGINA = "mapa-do-controle.html"
MAPA, TRIPODE = FACES = ("mapa", "tripode")
ESTADO, AGORA, QUATRO = VISOES = ("estado", "agora", "quatro")
CABEM_NOS_FATOS = 6
DEFEITOS_POR_PAGINA = 12
A_PORTA_DA_BANCADA = "scripts/bancada/tripode.py"
O_COMANDO = "hefesto-dualsense4unix tripode"
PASSOU, NAO_PASSOU, NAO_MEDIDO = 0, 1, 76
LADOS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("No controle", ("Som", "Luz", "Vibração", "Gatilhos", "Botões", "Touchpad", "Movimento", "Bateria", "Identidade",
                     "Vários juntos", "Sistema")),
    ("No Hefesto", ("Janela", "Serviço", "Efeitos", "Terminal", "Cada botão", "Ações", "Eventos", "Computador", "Abas",
                    "Bandeja", "Modos")),
)
GRUPOS = tuple(nome for _, nomes in LADOS for nome in nomes)
POR_COLUNA = 11
POR_PAGINA = POR_COLUNA * len(LADOS)
COR = {FIEL: "var(--green)", PRONTO: "var(--cyan)", FALTA: "var(--texto-mudo)"}
COR_DO_COMECADO = "color-mix(in srgb,var(--cyan) 42%,var(--app-bg))"
NOME_DO_MODO = {"dualsense": "DualSense", "xbox": "Xbox", "navegacao": "Navegação"}
NOME_DO_FIO = {"cabo": "USB", "radio": "BT"}


@dataclass
class Vista:
    face: str = MAPA
    grupo: str = ""
    pagina: int = 1
    item: str = ""
    visao: str = ESTADO
    linha: str = ""
    defeitos: bool = False
    defeito: str = ""
    pagina_dos_defeitos: int = 1


@dataclass(frozen=True)
class Ficha:
    cor: str
    nome: str


@dataclass
class Corrida:
    cenario: str = ""
    rodando: bool = False
    saida: int | None = None


_VISTA = Vista()
_CORRIDA = Corrida()
_FICHAS: dict[Quem, dict[str, Ficha]] = {}


def largar() -> None:
    vars(_VISTA).update(vars(Vista(visao=_VISTA.visao)))


def _de_quem_e(ctx: Contexto, m: Mapping[str, Any]) -> Quem:
    numero, uniq = m.get("jogador"), str(m.get("uniq") or "")
    return Quem(numero if type(numero) is int else None, {"USB": "cabo", "BT": "radio"}.get(str(m.get("via")), ""),
                "edge" if ctx.por_uniq(uniq).get("edge") is True else "dualsense")


@coracao
def lembrar_das_fichas(ctx: Contexto, p: Any) -> None:
    for m in ctx.mesa:
        if (quem := _de_quem_e(ctx, m)).certo:
            _FICHAS.setdefault(quem, {})[str(m.get("uniq") or "")] = Ficha(_a_cor(m), str(m.get("nome") or ""))


def _a_cor(m: Mapping[str, Any]) -> str:
    slug = a06.colorway_do_aparelho(str(m.get("cor") or ""))
    return slug if slug and monta.o_desenho_conhece(slug) else ""


def _a_ficha(quem: Quem) -> tuple[str, Ficha] | None:
    vistos = _FICHAS.get(quem, {})
    return next(iter(vistos.items())) if len(vistos) == 1 else None


def _o_trecho(ctx: Contexto | None) -> Trecho:
    if ctx is None or _VISTA.face != TRIPODE:
        return Trecho()
    return trecho_em_dia(_o_registro())


def _o_registro() -> Path:
    return caminho_do_registro().with_name(NOME_DO_ARQUIVO)


def _intacto(tecnico: bool) -> str:
    return ' translate="no"' if tecnico else ""


def _pilula(estado: str) -> str:
    return f'<span class="tp-est" style="color:{COR[estado]}">{estado}</span>'


def _faixa(quem: str, conta: str, lado: str, cor: str = "var(--fg)", *, tecnico: bool = False) -> str:
    return (f'<div class="tp-vered"><span{_intacto(tecnico)}>{html.escape(quem)}</span>'
            f'<b style="color:{cor}">{conta}</b><span>{lado}</span></div>')


def legenda(conta: Conta | None) -> str:
    quantos = {} if conta is None else {FIEL: conta.fiel, PRONTO: conta.pronto, FALTA: conta.falta}
    return "".join(f'<span><i style="background:{cor}"></i>{estado}{f" <em>{quantos[estado]}</em>" if quantos else ""}</span>'
                   for estado, cor in COR.items())


def _linha_do_grupo(nome: str, conta: Conta | None) -> str:
    if conta is None:
        return (f'<div class="b2 tp-linha"><span class="b2-nm">{nome}</span>'
                '<span class="tp-barra"></span><span class="tp-num"></span></div>')
    partes = ((conta.fiel, COR[FIEL]), (conta.pronto, COR[PRONTO]), (conta.comecados, COR_DO_COMECADO))
    barra = "".join(f'<i style="width:{100 * n / max(conta.total, 1):.1f}%;background:{cor}"></i>' for n, cor in partes if n)
    return (f'<button class="b2 tp-linha" data-gesto="tripode-grupo" data-linha="{nome}"><span class="b2-nm">{nome}</span>'
            f'<span class="tp-barra">{barra}</span><span class="tp-num">{conta.falta}</span></button>')


def _os_grupos(catalogo: Catalogo) -> list[str]:
    def conta(nome: str) -> Conta | None:
        return catalogo.conta_do_grupo.get(nome, Conta()) if catalogo.veio else None

    return [f'<div class="tp-cab"><span>{titulo}</span><span>{FALTA}</span></div>'
            + "".join(_linha_do_grupo(nome, conta(nome)) for nome in nomes) for titulo, nomes in LADOS]


def _linha_do_item(chave: str, nome: str, estado: str, aberta: bool, *, tecnico: bool = False) -> str:
    aceso = ' data-estado="on"' if aberta else ""
    return (f'<button class="b2 tp-linha" data-gesto="tripode-item" data-linha="{html.escape(chave)}"{aceso}>'
            f'<span class="b2-nm"{_intacto(tecnico)}>{html.escape(nome)}</span>'
            f'{_pilula(estado)}</button>')


def _as_vinte_e_duas(catalogo: Catalogo) -> list[str]:
    def uma(nome: str, chave: str) -> str:
        if not catalogo.veio:
            return f'<div class="b2 tp-linha"><span class="b2-nm">{nome}</span></div>'
        visto = catalogo.por_chave.get(chave)
        return _linha_do_item(chave, nome, visto.estado if visto else FALTA, chave == _VISTA.linha)

    return [f'<div class="tp-cab"><span>{titulo}</span></div>' + "".join(uma(*x) for x in linhas) for titulo, linhas in (
        (t("O que ele faz"), mapa_do_tripode.o_que_ele_faz()), (t("O que ele recebe"), mapa_do_tripode.o_que_ele_recebe()))]


def _paginas(itens: Sequence[object], por_pagina: int = POR_PAGINA) -> int:
    return max(1, math.ceil(len(itens) / por_pagina))


def _as_setas(pagina: int, total: int, gesto_: str = "tripode-pagina") -> str:
    if total == 1:
        return ""
    antes, depois = (pagina - 2) % total + 1, pagina % total + 1
    return (f'<span class="tp-pag"><button data-gesto="{gesto_}" data-linha="{antes}" aria-label="{t("Página anterior")}">‹'
            f'</button>{t("{n} de {total}", n=pagina, total=total)}'
            f'<button data-gesto="{gesto_}" data-linha="{depois}" aria-label="{t("Próxima página")}">›</button></span>')


def _os_itens(chaves: tuple[Chave, ...]) -> list[str]:
    primeira = (_VISTA.pagina - 1) * POR_PAGINA
    cabecas = (f'<span class="tp-onde"><button class="tp-volta" data-gesto="tripode-grupo" data-linha="">{t("‹ Todos")}</button>'
               f'<span>{_VISTA.grupo}</span></span>', _as_setas(_VISTA.pagina, _paginas(chaves)))
    return [f'<div class="tp-cab">{cabeca}</div>' + "".join(
        _linha_do_item(c.chave, c.rotulo, c.estado, c.chave == _VISTA.item, tecnico=c.nome_tecnico) for c in chaves[primeira + i * POR_COLUNA:primeira + (i + 1) * POR_COLUNA])
        for i, cabeca in enumerate(cabecas)]


def _o_quadro(chave: Chave) -> str:
    modos = list(dict.fromkeys(c.modo for c in chave.casas))
    estados = {(c.modo, c.fio): c.estado for c in chave.casas}
    cabeca = "<div></div>" + "".join(f"<div>{NOME_DO_MODO[m]}</div>" for m in modos) if any(modos) else ""
    linhas = "".join(f"<div>{NOME_DO_FIO[fio]}</div>" + "".join(_pilula(estados[m, fio]) for m in modos)
                     for fio in dict.fromkeys(c.fio for c in chave.casas))
    return f'<div class="tp-quadro" style="--casas:{len(modos)}">{cabeca}{linhas}</div>'


def _o_item(chave: Chave, nome: str = "") -> str:
    quantos = len(chave.cenarios.split())
    cenarios = tn("{n} cenário", "{n} cenários", quantos)
    nome, tecnico = nome or chave.rotulo, chave.nome_tecnico and not nome
    quadro = _o_quadro(chave) if chave.casas else ""
    if (veredito := _o_veredito()) is not None:
        return _faixa(nome, veredito[0], cenarios, veredito[1], tecnico=tecnico) + quadro
    if not chave.casas:
        return _faixa(nome, chave.estado, cenarios, COR[chave.estado], tecnico=tecnico)
    prontas = sum(c.estado != FALTA for c in chave.casas)
    return _faixa(nome, t("Pronto em {n} de {total}", n=prontas, total=len(chave.casas)), cenarios,
                  COR[PRONTO if prontas else FALTA], tecnico=tecnico) + quadro


def _a_linha_aberta(catalogo: Catalogo) -> str:
    nome = next((nome for nome, chave in (*mapa_do_tripode.o_que_ele_faz(), *mapa_do_tripode.o_que_ele_recebe())
                 if chave == _VISTA.linha), "")
    chave = catalogo.por_chave.get(_VISTA.linha)
    return _o_item(chave, nome) if chave else _faixa(nome, FALTA, "", COR[FALTA])


def _o_nome(a: Acontecimento) -> str:
    return {CHEGOU: t("Chegou"), VOLTOU: t("Voltou"), SAIU: t("Saiu"), TROCOU: t("Trocou de fio"),
            "jogo.abre": t("Jogo abriu"), "jogo.fecha": t("Jogo fechou"),
            "servico.modo": t("Modo {nome}", nome=modos.rotulo_do_cartao(a.valor)),
            "som.saida_some": t("Saída de som sumiu"), "som.saida_volta": t("Saída de som voltou")}.get(a.que, a.que)


def _o_nome_com_a_hora(a: Acontecimento) -> str:
    hora = _a_hora(a)
    return {CHEGOU: t("Chegou às {hora}", hora=hora), VOLTOU: t("Voltou às {hora}", hora=hora),
            SAIU: t("Saiu às {hora}", hora=hora), TROCOU: t("Trocou de fio às {hora}", hora=hora)}[a.que]


def _a_hora(a: Acontecimento) -> str:
    return f"{a.quando:%H:%M}"


def _numero_e_fio(quem: Quem) -> str:
    return " • ".join(str(x) for x in (quem.numero, NOME_DO_FIO.get(quem.fio)) if x)


def _os_ultimos_minutos(trecho: Trecho) -> str:
    feitos = trecho.acontecimentos
    linhas = "".join(f'<div class="tp-fato"><time>{_a_hora(a)}</time><b>{_o_nome(a)}</b><span>{_numero_e_fio(a.quem)}</span></div>'
                     for a in feitos[:CABEM_NOS_FATOS])
    return (_faixa(t("Últimos minutos"), tn("{n} acontecimento", "{n} acontecimentos", len(feitos)),
                   t("Desde {hora}", hora=_a_hora(feitos[-1])) if feitos else "")
            + (f'<div class="tp-fatos">{linhas}</div>' if linhas else ""))


def _quem_saiu(ctx: Contexto | None, trecho: Trecho) -> dict[int, Acontecimento]:
    ligados = {m.get("jogador") for m in ctx.mesa} if ctx else set()
    fora: dict[int, Acontecimento] = {}
    for a in trecho.ausentes:
        numero = a.quem.numero
        if numero is not None and numero in mapa_do_tripode.LUGARES and numero not in ligados:
            fora.setdefault(numero, a)
    return fora


def _os_quatro(ctx: Contexto | None, trecho: Trecho) -> dict[str, str]:
    from . import a13_mapa_do_controle as a13

    fora = {f"tripode-{campo}-{n}": "" for n in mapa_do_tripode.LUGARES for campo in ("lugar", "cor", "luz", "dito")}
    if ctx is None or _VISTA.face != TRIPODE or _VISTA.visao != QUATRO:
        return fora

    def por(n: int, lugar: str, cor: str, luz: str, quem: Quem, dito: str) -> None:
        fora.update({f"tripode-lugar-{n}": lugar, f"tripode-cor-{n}": cor, f"tripode-luz-{n}": luz,
                     f"tripode-dito-{n}": f"<span>{_numero_e_fio(quem)}</span><span>{dito or '&nbsp;'}</span>"})

    for n, a in _quem_saiu(ctx, trecho).items():
        ficha = _a_ficha(a.quem)
        por(n, "saiu", ficha[1].cor if ficha else "", "", a.quem, _o_nome_com_a_hora(a))
    ativo = a13._escolhidos(ctx)[0]
    acesos = monta.acesos_da_fita(ativo, ctx.mesa)
    for m in ctx.mesa:
        pref, quem = str(m.get("pref") or ""), _de_quem_e(ctx, m)
        ultimo = next((a for a in trecho.acontecimentos if quem.certo and a.quem == quem), None)
        por(int(pref[1:]), "ligado on" if pref in acesos else "ligado", _a_cor(m),
            a13._luz(ctx, ativo, [m]), quem, _o_nome_com_a_hora(ultimo) if ultimo and ultimo.que != SAIU else "")
    return fora


def _a_faixa_dos_quatro(ctx: Contexto | None, trecho: Trecho) -> str:
    ligados, saiu = len(ctx.mesa) if ctx else 0, next(iter(_quem_saiu(ctx, trecho).values()), None)
    return _faixa(t("Últimos minutos"), tn("{n} ligado", "{n} ligados", ligados),
                  t("O {n} saiu às {hora}", n=saiu.quem.numero, hora=_a_hora(saiu)) if saiu else "")


def chips_de_quem_saiu(ctx: Contexto) -> str:
    if _VISTA.face != TRIPODE or _VISTA.visao != QUATRO:
        return ""
    chips = []
    for n, a in sorted(_quem_saiu(ctx, _o_trecho(ctx)).items()):
        ficha = _a_ficha(a.quem)
        cor = f' style="--plastico:{monta.cor_da_zona(ficha[1].cor)}"' if ficha and ficha[1].cor else ""
        nome = html.escape(como_se_chama(ficha[0], ficha[1].nome)) if ficha else str(n)
        via = NOME_DO_FIO.get(a.quem.fio, "")
        chips.append(f'<button class="chip plastico saiu" disabled{cor}>{nome}'
                     + (f' <span class="pt">•</span> {via}' if via else "") + "</button>")
    return "".join(chips)


def _o_cenario(catalogo: Catalogo) -> str:
    if _VISTA.visao != ESTADO:
        return ""
    if defeito := catalogo.por_defeito.get(_VISTA.defeito):
        return defeito.cenario
    item = _o_item_aberto(catalogo)
    return item.cenarios.split()[0] if item and item.cenarios else ""


def _o_roteiro(catalogo: Catalogo, cenario: str) -> str:
    if _VISTA.visao != ESTADO:
        return t("Últimos minutos")
    if defeito := catalogo.por_defeito.get(_VISTA.defeito):
        return html.escape(defeito.nome)
    return f'<span translate="no">{html.escape(cenario)}</span>' if cenario else t("Nenhum")


def _o_veredito() -> tuple[str, str] | None:
    saida = _CORRIDA.saida
    if saida is None or _CORRIDA.cenario != _o_cenario(catalogo_em_dia()):
        return None
    return {PASSOU: (t("Passou"), "var(--green)"), NAO_PASSOU: (t("Não passou"), "var(--orange)")}.get(
        saida, (t("Não medido"), COR[FALTA]))


def _o_rodape(cenario: str, trecho: Trecho) -> str:
    def botao(gesto_: str, classe: str, nome: str, aceso: bool = True) -> str:
        return f'<button class="btn2{classe}" data-gesto="{gesto_}"{"" if aceso else " disabled"}>{nome}</button>'

    gira = '<i class="tp-gira" data-hef-volta></i>' if _CORRIDA.rodando else ""
    return (botao("tripode-copiar", "", t("Copiar comando"))
            + botao("tripode-gravar", " amarelo", t("Gravar roteiro"), bool(trecho.acontecimentos))
            + botao("tripode-rodar", " roxo", gira + t("Rodar roteiro"),
                    bool(cenario and _a_bancada()) and not _CORRIDA.rodando))


def _a_bancada() -> Path | None:
    return encontrar_arquivo_do_repo(A_PORTA_DA_BANCADA)


def _embaixo(catalogo: Catalogo, item: Chave | None, ctx: Contexto | None, trecho: Trecho) -> str:
    if _VISTA.visao != ESTADO:
        return (_a_linha_aberta(catalogo) if _VISTA.linha else _os_ultimos_minutos(trecho) if _VISTA.visao == AGORA
                else _a_faixa_dos_quatro(ctx, trecho))
    if not catalogo.veio:
        return ""
    if _VISTA.defeitos:
        return _a_faixa_dos_defeitos(catalogo.defeitos)
    if item is not None:
        return _o_item(item)
    if (defeito := catalogo.por_defeito.get(_VISTA.defeito)) and (veredito := _o_veredito()):
        return _faixa(defeito.nome, veredito[0], "", veredito[1])
    conta = catalogo.conta_do_grupo[_VISTA.grupo] if _VISTA.grupo else catalogo.conta
    comecados = tn("{n} já começado", "{n} já começados", conta.comecados)
    if _VISTA.grupo:
        return _faixa(_VISTA.grupo, t("{n} em Falta", n=conta.falta), comecados)
    return _faixa(t("No catálogo"), tn("{n} item", "{n} itens", conta.total), comecados)


def _um_defeito(defeito: Defeito) -> str:
    passos = "".join("<span><i></i></span>" if feito else '<span><i class="nao"></i></span>' for feito in defeito.passos)
    return (f'<button class="l{" on" if defeito.defeito == _VISTA.defeito else ""}" data-gesto="tripode-defeito"'
            f' data-linha="{html.escape(defeito.defeito)}"><span>{html.escape(defeito.nome)}</span>{passos}</button>')


def _os_defeitos(defeitos: Sequence[Defeito]) -> str:
    cabeca = "".join(f"<span>{nome}</span>" for nome in (t("Defeito"), t("Repete"), t("Curado"), t("Provado"), t("Guardado")))
    fim = _VISTA.pagina_dos_defeitos * DEFEITOS_POR_PAGINA
    return f'<div class="l cab">{cabeca}</div>' + "".join(map(_um_defeito, defeitos[fim - DEFEITOS_POR_PAGINA:fim]))


def _a_faixa_dos_defeitos(defeitos: Sequence[Defeito]) -> str:
    veredito = _o_veredito() if _VISTA.defeito else None
    completos = tn("{n} completo", "{n} completos", sum(d.completo for d in defeitos))
    return (f'<div class="tp-vered"><span>{tn("{n} defeito", "{n} defeitos", len(defeitos))}</span>'
            + _as_setas(_VISTA.pagina_dos_defeitos, _paginas(defeitos, DEFEITOS_POR_PAGINA), "tripode-defeitos-pagina")
            + (f'<b style="color:{veredito[1]}">{veredito[0]}</b>' if veredito else f"<span>{completos}</span>") + "</div>")


def _acertar(catalogo: Catalogo) -> tuple[Chave, ...]:
    chaves = catalogo.por_grupo.get(_VISTA.grupo, ())
    if not chaves:
        _VISTA.grupo = _VISTA.item = ""
    _VISTA.pagina = min(max(1, _VISTA.pagina), _paginas(chaves))
    if _VISTA.item not in {c.chave for c in chaves}:
        _VISTA.item = ""
    _VISTA.defeitos = _VISTA.defeitos and bool(catalogo.defeitos)
    _VISTA.pagina_dos_defeitos = min(max(1, _VISTA.pagina_dos_defeitos), _paginas(catalogo.defeitos, DEFEITOS_POR_PAGINA))
    return chaves


def _o_item_aberto(catalogo: Catalogo) -> Chave | None:
    return catalogo.por_chave.get(_VISTA.item)


def campos(ctx: Contexto | None = None, catalogo: Catalogo | None = None) -> dict[str, str]:
    catalogo = catalogo_em_dia() if catalogo is None else catalogo
    chaves, trecho = _acertar(catalogo), _o_trecho(ctx)
    esquerda, direita = (_as_vinte_e_duas(catalogo) if _VISTA.visao != ESTADO or _VISTA.defeitos
                         else _os_itens(chaves) if _VISTA.grupo else _os_grupos(catalogo))
    item, cenario = _o_item_aberto(catalogo), _o_cenario(catalogo)
    return {"tripode-face": _VISTA.face, "tripode-visao": _VISTA.visao if _VISTA.face == TRIPODE else "",
            "tripode-legenda": legenda(catalogo.conta if catalogo.veio and _VISTA.visao == ESTADO and not _VISTA.defeitos else None),
            "tripode-roteiro": _o_roteiro(catalogo, cenario), "tripode-rodape": _o_rodape(cenario, trecho),
            "tripode-defeitos": _os_defeitos(catalogo.defeitos) if _VISTA.defeitos and _VISTA.face == TRIPODE else "",
            "tripode-esq": esquerda, "tripode-dir": direita, "tripode-baixo": _embaixo(catalogo, item, ctx, trecho),
            **_os_quatro(ctx, trecho)}


@gesto(PAGINA, "tripode-face")
def tripode_face(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    face = str(o.get("linha") or "")
    if face not in FACES:
        raise ValueError(f"tripode-face: não conheço a face {face!r}.")
    _VISTA.face = face
    return {"mesa": campos(ctx)}


@gesto(PAGINA, "tripode-grupo")
def tripode_grupo(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    grupo = str(o.get("linha") or "")
    if grupo and grupo not in GRUPOS:
        raise ValueError(f"tripode-grupo: não conheço o grupo {grupo!r}.")
    _VISTA.grupo, _VISTA.pagina, _VISTA.item = grupo, 1, ""
    return {"mesa": campos(ctx)}


@gesto(PAGINA, "tripode-pagina")
def tripode_pagina(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    _VISTA.pagina, _VISTA.item = int(str(o.get("linha") or "1")), ""
    return {"mesa": campos(ctx)}


@gesto(PAGINA, "tripode-item")
def tripode_item(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    chave = str(o.get("linha") or "")
    if _VISTA.defeitos:
        _abrir_no_grupo(catalogo_em_dia().por_chave.get(chave))
    else:
        qual = "item" if _VISTA.visao == ESTADO else "linha"
        setattr(_VISTA, qual, "" if chave == getattr(_VISTA, qual) else chave)
    if _VISTA.item:
        _VISTA.defeito = ""
    return {"mesa": campos(ctx)}


def _abrir_no_grupo(chave: Chave | None) -> None:
    _VISTA.defeitos = False
    if chave:
        antes = catalogo_em_dia().por_grupo[chave.grupo].index(chave)
        _VISTA.grupo, _VISTA.item, _VISTA.pagina = chave.grupo, chave.chave, antes // POR_PAGINA + 1


@gesto(PAGINA, "tripode-defeitos")
def tripode_defeitos(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    if _VISTA.defeitos:
        _VISTA.defeitos = False
    elif catalogo_em_dia().defeitos:
        _VISTA.visao, _VISTA.linha, _VISTA.defeitos = ESTADO, "", True
    return {"mesa": campos(ctx)}


@gesto(PAGINA, "tripode-defeito")
def tripode_defeito(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    _VISTA.defeito, _VISTA.item = str(o.get("linha") or ""), ""
    return {"mesa": campos(ctx)}


@gesto(PAGINA, "tripode-defeitos-pagina")
def tripode_defeitos_pagina(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    _VISTA.pagina_dos_defeitos = int(str(o.get("linha") or "1"))
    return {"mesa": campos(ctx)}


@gesto(PAGINA, "tripode-visao")
def tripode_visao(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    visao = str(o.get("linha") or "")
    if visao not in VISOES:
        raise ValueError(f"tripode-visao: não conheço a visão {visao!r}.")
    _VISTA.visao, _VISTA.linha, _VISTA.defeitos = visao, "", False
    return {"mesa": campos(ctx)}


@gesto(PAGINA, "tripode-copiar")
def tripode_copiar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    cenario = _o_cenario(catalogo_em_dia())
    if cenario and _a_bancada():
        comando = f"python3 {A_PORTA_DA_BANCADA} rodar {cenario}"
    else:
        comando = f"{O_COMANDO} {'listar' if _VISTA.visao == ESTADO else 'repetir'}"
    if not area_de_transferencia.por(comando):
        raise RuntimeError(t("Não consegui usar a área de transferência."))


@gesto(PAGINA, "tripode-gravar", grava="grava o roteiro num arquivo que o usuário escolhe")
def tripode_gravar(ctx: Contexto, o: dict[str, Any], p: Any) -> None:
    from hefesto_dualsense4unix.utils.repetidor import repetir

    roteiro = repetir(_o_registro()).roteiro
    escolhido = p.salvar_arquivo(t("Onde guardar o roteiro"), sugestao=str(Path.home() / "hefesto-roteiro.json"))
    if not escolhido:
        return
    try:
        escrever_inteiro(Path(escolhido), json.dumps(roteiro, ensure_ascii=False, indent=1) + "\n")
    except OSError as erro:
        raise RuntimeError(t("Não consegui guardar o roteiro: {erro}.", erro=erro.strerror or erro)) from erro


def _correr(porta: Path, cenario: str) -> None:
    saida = NAO_MEDIDO
    try:
        feito = subprocess.run([sys.executable, str(porta), "rodar", cenario], cwd=porta.parents[2],
                               stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", check=False)
        saida = feito.returncode
        print(f"[trípode] {cenario} saiu com {saida}: {' '.join((feito.stdout or feito.stderr).split())[-2000:]}", file=sys.stderr)
    except OSError as erro:
        print(f"[trípode] {cenario} não rodou: {erro}", file=sys.stderr)
    finally:
        vars(_CORRIDA).update(rodando=False, saida=saida)


@gesto(PAGINA, "tripode-rodar", grava="roda um cenário da bancada neste computador", um_por_vez=True)
def tripode_rodar(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    cenario, porta = _o_cenario(catalogo_em_dia()), _a_bancada()
    if cenario and porta and not _CORRIDA.rodando:
        vars(_CORRIDA).update(cenario=cenario, rodando=True, saida=None)
        fios.soltar("a13-rodar-o-roteiro", _correr, porta, cenario)
    return {"mesa": campos(ctx)}
