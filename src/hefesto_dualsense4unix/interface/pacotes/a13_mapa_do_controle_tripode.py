from __future__ import annotations

import html
import math
from dataclasses import dataclass
from typing import Any

from hefesto_dualsense4unix.utils.catalogo_do_tripode import (
    FALTA,
    FIEL,
    PRONTO,
    Catalogo,
    Chave,
    Conta,
    catalogo_em_dia,
)
from hefesto_dualsense4unix.utils.i18n import t, tn

from . import Contexto, gesto

PAGINA = "mapa-do-controle.html"
MAPA, TRIPODE = FACES = ("mapa", "tripode")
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


_VISTA = Vista()


def largar() -> None:
    vars(_VISTA).update(vars(Vista()))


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


def _linha_do_item(chave: Chave, aberta: bool) -> str:
    aceso = ' data-estado="on"' if aberta else ""
    return (f'<button class="b2 tp-linha" data-gesto="tripode-item" data-linha="{html.escape(chave.chave)}"{aceso}>'
            f'<span class="b2-nm"{_intacto(chave.nome_tecnico)}>{html.escape(chave.rotulo)}</span>'
            f'{_pilula(chave.estado)}</button>')


def _paginas(chaves: tuple[Chave, ...]) -> int:
    return max(1, math.ceil(len(chaves) / POR_PAGINA))


def _as_setas(pagina: int, total: int) -> str:
    if total == 1:
        return ""
    antes, depois = (pagina - 2) % total + 1, pagina % total + 1
    return (f'<span class="tp-pag"><button data-gesto="tripode-pagina" data-linha="{antes}" aria-label="{t("Página anterior")}">‹'
            f'</button>{t("{n} de {total}", n=pagina, total=total)}'
            f'<button data-gesto="tripode-pagina" data-linha="{depois}" aria-label="{t("Próxima página")}">›</button></span>')


def _os_itens(chaves: tuple[Chave, ...]) -> list[str]:
    primeira = (_VISTA.pagina - 1) * POR_PAGINA
    cabecas = (f'<span class="tp-onde"><button class="tp-volta" data-gesto="tripode-grupo" data-linha="">{t("‹ Todos")}</button>'
               f'<span>{_VISTA.grupo}</span></span>', _as_setas(_VISTA.pagina, _paginas(chaves)))
    return [f'<div class="tp-cab">{cabeca}</div>' + "".join(
        _linha_do_item(c, c.chave == _VISTA.item) for c in chaves[primeira + i * POR_COLUNA:primeira + (i + 1) * POR_COLUNA])
        for i, cabeca in enumerate(cabecas)]


def _o_quadro(chave: Chave) -> str:
    modos = list(dict.fromkeys(c.modo for c in chave.casas))
    estados = {(c.modo, c.fio): c.estado for c in chave.casas}
    cabeca = "<div></div>" + "".join(f"<div>{NOME_DO_MODO[m]}</div>" for m in modos) if any(modos) else ""
    linhas = "".join(f"<div>{NOME_DO_FIO[fio]}</div>" + "".join(_pilula(estados[m, fio]) for m in modos)
                     for fio in dict.fromkeys(c.fio for c in chave.casas))
    return f'<div class="tp-quadro" style="--casas:{len(modos)}">{cabeca}{linhas}</div>'


def _o_item(chave: Chave) -> str:
    quantos = len(chave.cenarios.split())
    cenarios = tn("{n} cenário", "{n} cenários", quantos)
    if not chave.casas:
        return _faixa(chave.rotulo, chave.estado, cenarios, COR[chave.estado], tecnico=chave.nome_tecnico)
    prontas = sum(c.estado != FALTA for c in chave.casas)
    return _faixa(chave.rotulo, t("Pronto em {n} de {total}", n=prontas, total=len(chave.casas)), cenarios,
                  COR[PRONTO if prontas else FALTA], tecnico=chave.nome_tecnico) + _o_quadro(chave)


def _embaixo(catalogo: Catalogo, item: Chave | None) -> str:
    if not catalogo.veio:
        return ""
    if item is not None:
        return _o_item(item)
    conta = catalogo.conta_do_grupo[_VISTA.grupo] if _VISTA.grupo else catalogo.conta
    comecados = tn("{n} já começado", "{n} já começados", conta.comecados)
    if _VISTA.grupo:
        return _faixa(_VISTA.grupo, t("{n} em Falta", n=conta.falta), comecados)
    return _faixa(t("No catálogo"), tn("{n} item", "{n} itens", conta.total), comecados)


def _acertar(catalogo: Catalogo) -> tuple[Chave, ...]:
    chaves = catalogo.por_grupo.get(_VISTA.grupo, ())
    if not chaves:
        _VISTA.grupo = _VISTA.item = ""
    _VISTA.pagina = min(max(1, _VISTA.pagina), _paginas(chaves))
    if _VISTA.item not in {c.chave for c in chaves}:
        _VISTA.item = ""
    return chaves


def campos(catalogo: Catalogo | None = None) -> dict[str, str]:
    catalogo = catalogo_em_dia() if catalogo is None else catalogo
    chaves = _acertar(catalogo)
    esquerda, direita = _os_itens(chaves) if _VISTA.grupo else _os_grupos(catalogo)
    item = next((c for c in chaves if c.chave == _VISTA.item), None)
    return {"tripode-face": _VISTA.face, "tripode-legenda": legenda(catalogo.conta if catalogo.veio else None),
            "tripode-esq": esquerda, "tripode-dir": direita, "tripode-baixo": _embaixo(catalogo, item)}


@gesto(PAGINA, "tripode-face")
def tripode_face(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    face = str(o.get("linha") or "")
    if face not in FACES:
        raise ValueError(f"tripode-face: não conheço a face {face!r}.")
    _VISTA.face = face
    return {"mesa": campos()}


@gesto(PAGINA, "tripode-grupo")
def tripode_grupo(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    grupo = str(o.get("linha") or "")
    if grupo and grupo not in GRUPOS:
        raise ValueError(f"tripode-grupo: não conheço o grupo {grupo!r}.")
    _VISTA.grupo, _VISTA.pagina, _VISTA.item = grupo, 1, ""
    return {"mesa": campos()}


@gesto(PAGINA, "tripode-pagina")
def tripode_pagina(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    _VISTA.pagina, _VISTA.item = int(str(o.get("linha") or "1")), ""
    return {"mesa": campos()}


@gesto(PAGINA, "tripode-item")
def tripode_item(ctx: Contexto, o: dict[str, Any], p: Any) -> dict[str, Any]:
    chave = str(o.get("linha") or "")
    _VISTA.item = "" if chave == _VISTA.item else chave
    return {"mesa": campos()}
