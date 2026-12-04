"""O giratório da espera e as transições curtas da casa, por direção (`folha_do_movimento`).

Só `transform`, `translate`, `scale` e `opacity` animam, com `prefers-reduced-motion:
no-preference` e a `CLASSE_DO_MOVIMENTO` no `<html>`. Escolha de 01/12/2026: `DA_CASA`.
Desde 02/12/2026 a seção que abre e fecha (`.quadro > input.abre`) desliza com o tempo da janela.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from urllib.parse import quote

from hefesto_dualsense4unix.interface.tokens_do_topo import token_do_topo

ATRASO_DO_GIRO_MS = 400

CLASSE_DO_MOVIMENTO = "hef-com-movimento"

TAMANHO_DO_GIRO_PX = 52

DESCIDA_DO_CENTRO_PX = 30

JANELAS_SEMPRE_ABERTAS = ("modificacao",)  # (noqa-acento)

DE_ONDE_A_SECAO_DESLIZA = "opacity:0;transform:translateY(-8px)"

_CIANO = token_do_topo("cyan")
_ROXO = token_do_topo("purple")
_ROSA = token_do_topo("pink")
_VERDE = token_do_topo("green")
_BORDA = token_do_topo("border-forte")
_LINHA = token_do_topo("linha")

_GRADIENTE_DA_MARCA = (
    '<linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
    f'<stop offset="0" stop-color="{_CIANO}"/><stop offset=".5" stop-color="{_ROXO}"/>'
    f'<stop offset="1" stop-color="{_ROSA}"/></linearGradient>'
)

GIRO_DO_ANEL = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">'
    f"<defs>{_GRADIENTE_DA_MARCA}</defs>"
    f'<circle cx="24" cy="24" r="19" fill="none" stroke="{_BORDA}" stroke-width="3.5" '
    'opacity=".6"/>'
    '<circle cx="24" cy="24" r="19" fill="none" stroke="url(#g)" stroke-width="3.5" '
    'stroke-linecap="round" stroke-dasharray="78 200"/></svg>'
)

GIRO_DOS_SIMBOLOS = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48" fill="none" '
    'stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">'
    f'<path d="M24 4.6 29 13.2H19Z" stroke="{_VERDE}"/>'
    f'<circle cx="38.6" cy="24" r="4.6" stroke="{_ROSA}"/>'
    f'<path d="M20.2 35.2 27.8 42.8M27.8 35.2 20.2 42.8" stroke="{_CIANO}"/>'
    f'<rect x="5" y="19.8" width="8.4" height="8.4" rx="1" stroke="{_ROXO}"/></svg>'
)

GIRO_DO_ANALOGICO = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">'
    f'<circle cx="24" cy="24" r="19" fill="none" stroke="{_LINHA}" stroke-width="2"/>'
    f'<circle cx="24" cy="24" r="1.8" fill="{_LINHA}"/>'
    f'<circle cx="14.3" cy="16.9" r="2.4" fill="{_CIANO}" opacity=".45"/>'
    f'<circle cx="18.4" cy="13.4" r="3.2" fill="{_ROXO}" opacity=".7"/>'
    f'<circle cx="24" cy="12" r="4.2" fill="{_ROSA}"/></svg>'
)


@dataclass(frozen=True)
class Movimento:
    """Uma direção: o giratório e a forma de cada transição."""

    chave: str
    nome: str
    giro: str
    giro_ms: int
    giro_passos: str
    chegada_ms: int
    chegada_de: str
    degrau_ms: int
    sublinha_de: str
    sublinha_ms: int
    acende_de: str
    acende_ms: int
    acende_curva: str
    janela_de: str
    janela_ms: int
    janela_curva: str
    fecha_ms: int


_SUAVE = "cubic-bezier(.22,.61,.36,1)"
_COM_SOBRA = "cubic-bezier(.34,1.56,.64,1)"
_GIRO_LIVRE = "@keyframes hef-gira{to{transform:rotate(360deg)}}"
_GIRO_EM_CATRACA = (
    "@keyframes hef-gira{"
    "0%{transform:rotate(0)}18%,25%{transform:rotate(90deg)}43%,50%{transform:rotate(180deg)}"
    "68%,75%{transform:rotate(270deg)}93%,100%{transform:rotate(360deg)}}"
)

ANEL = Movimento(
    chave="a", nome="O anel da forja", giro=GIRO_DO_ANEL, giro_ms=900, giro_passos=_GIRO_LIVRE,
    chegada_ms=220, chegada_de="opacity:0;translate:0 -6px", degrau_ms=40,
    sublinha_de="transform:scaleX(0)", sublinha_ms=220,
    acende_de="scale:.96", acende_ms=180, acende_curva=_SUAVE,
    janela_de="opacity:0;translate:0 8px;scale:.98", janela_ms=200, janela_curva=_SUAVE,
    fecha_ms=140,
)

SIMBOLOS = Movimento(
    chave="b", nome="Os quatro símbolos", giro=GIRO_DOS_SIMBOLOS, giro_ms=2400,
    giro_passos=_GIRO_EM_CATRACA,
    chegada_ms=240, chegada_de="opacity:0;translate:-14px 0", degrau_ms=50,
    sublinha_de="transform:scaleX(0);transform-origin:left", sublinha_ms=240,
    acende_de="scale:.9", acende_ms=240, acende_curva=_COM_SOBRA,
    janela_de="opacity:0;scale:.94", janela_ms=240, janela_curva=_COM_SOBRA,
    fecha_ms=160,
)

ANALOGICO = Movimento(
    chave="c", nome="O analógico", giro=GIRO_DO_ANALOGICO, giro_ms=1200, giro_passos=_GIRO_LIVRE,
    chegada_ms=160, chegada_de="opacity:0", degrau_ms=0,
    sublinha_de="opacity:0", sublinha_ms=160,
    acende_de="opacity:.55", acende_ms=160, acende_curva="ease-out",
    janela_de="opacity:0", janela_ms=150, janela_curva="ease-out",
    fecha_ms=120,
)

DA_CASA = replace(ANEL, chave="casa", nome="O analógico girando, com o movimento do anel",
                  giro=ANALOGICO.giro, giro_ms=ANALOGICO.giro_ms,
                  giro_passos=ANALOGICO.giro_passos,
                  chegada_ms=150, degrau_ms=25, sublinha_ms=150, acende_ms=150)

JANELA_DA_CHEGADA_MS = 250

DIRECOES: dict[str, Movimento] = {m.chave: m for m in (ANEL, SIMBOLOS, ANALOGICO, DA_CASA)}

DIRECAO_DA_CASA = "casa"

ACESOS = 'button.on,button[aria-pressed="true"],label.chip.on,.degrau.on'

PECAS_VIVAS_DA_FITA = (".fita", ".conectado", ".perfil-ativo")


def svg_em_url(svg: str) -> str:
    """O SVG como `url("data:…")` de CSS (a CSP aceita imagem só de `data:`)."""
    return 'url("data:image/svg+xml,' + quote(svg, safe=" =:/'.,-") + '")'


def folha_do_giro(seletor: str, chave: str = DIRECAO_DA_CASA) -> str:
    """O giratório da direção `chave` em `seletor`: parado com «reduzir movimento», girando sem."""
    m = DIRECOES[chave]
    return (f"{seletor}{{background:{svg_em_url(m.giro)} center/contain no-repeat}}"
            "@media (prefers-reduced-motion:no-preference){"
            f"{seletor}{{animation:hef-gira {m.giro_ms}ms linear infinite}}{m.giro_passos}}}")


def folha_do_movimento(chave: str = DIRECAO_DA_CASA, classes_que_giram: tuple[str, ...] = (),
                       classe_da_espera: str = "hef-esperando") -> str:
    """O CSS da direção `chave`, com o giratório sob `classes_que_giram`."""
    m = DIRECOES[chave]
    h = f"html.{CLASSE_DO_MOVIMENTO}"
    chegou = f"{h}:not(.{classe_da_espera})"
    espera = ",".join(f".{c} body::after" for c in classes_que_giram)
    lado = TAMANHO_DO_GIRO_PX
    fechada = ".tela-nova:not(:target)" + "".join(
        f":not(#{j})" for j in JANELAS_SEMPRE_ABERTAS)
    degraus = "".join(
        f"{chegou} .miolo>:nth-child({n}){{animation-delay:{(n - 1) * m.degrau_ms}ms}}"
        for n in range(2, 6)) if m.degrau_ms else ""
    vivas = ",".join(f"{chegou} {p}>*" for p in PECAS_VIVAS_DA_FITA)
    giro_parado = (
        f"{espera}{{content:\"\";position:fixed;left:50%;"
        f"top:calc(50% + {DESCIDA_DO_CENTRO_PX}px);"
        f"width:{lado}px;height:{lado}px;margin:-{lado // 2}px 0 0 -{lado // 2}px;"
        f"background:{svg_em_url(m.giro)} center/contain no-repeat;pointer-events:none;"
        f"z-index:2147480000;opacity:0;"
        f"animation:hef-respira 1.6s ease-in-out {ATRASO_DO_GIRO_MS}ms infinite alternate}}"
        "@keyframes hef-respira{from{opacity:.4}to{opacity:1}}"
        if espera else ""
    )
    giro_vivo = (
        f"{espera}{{animation:hef-surge .24s ease-out {ATRASO_DO_GIRO_MS}ms forwards,"
        f"hef-gira {m.giro_ms}ms linear {ATRASO_DO_GIRO_MS}ms infinite}}"
        "@keyframes hef-surge{to{opacity:1}}"
        + m.giro_passos
        if espera else ""
    )
    return (
        giro_parado
        + ".tira .aba.ativa{position:relative;border-bottom-color:transparent !important}"
        + ".tira .aba.ativa::after{content:\"\";position:absolute;left:0;right:0;bottom:-2px;"
        + f"height:2px;background:var(--pink,{_ROSA})}}"
        + "@media (prefers-reduced-motion:no-preference){"
        + giro_vivo
        + f"{chegou} .miolo>*{{animation:hef-chega {m.chegada_ms}ms {_SUAVE} backwards}}"
        + degraus
        + f"@keyframes hef-chega{{from{{{m.chegada_de}}}}}"
        + f"{vivas}{{animation:hef-clareia {m.chegada_ms}ms ease-out backwards}}"
        + "@keyframes hef-clareia{from{opacity:0}}"
        + f"{h} .tira .aba.ativa::after{{animation:hef-sublinha {m.sublinha_ms}ms {_SUAVE}}}"
        + f"@keyframes hef-sublinha{{from{{{m.sublinha_de}}}}}"
        + f"{h} :is({ACESOS}){{animation:hef-acende {m.acende_ms}ms {m.acende_curva}}}"
        + f"@keyframes hef-acende{{from{{{m.acende_de}}}}}"
        + f"{h} .tela-nova{{transition:opacity {m.fecha_ms}ms ease-in,"
        + f"display {m.fecha_ms}ms allow-discrete}}"
        + f"{h} {fechada}{{opacity:0;pointer-events:none}}"
        + f"{h} .tela-nova:target{{animation:hef-clareia {m.janela_ms}ms ease-out}}"
        + f"{h} .tela-nova:target>.tn-cx{{animation:hef-abre {m.janela_ms}ms {m.janela_curva}}}"
        + f"@keyframes hef-abre{{from{{{m.janela_de}}}}}"
        + f"{h} .menu-hefesto{{animation:hef-abre {m.janela_ms}ms {m.janela_curva}}}"
        + f"{h} .quadro:has(> input.abre:checked) > .quadro-corpo"
        + f"{{animation:hef-desliza {m.janela_ms}ms {m.janela_curva}}}"
        + f"@keyframes hef-desliza{{from{{{DE_ONDE_A_SECAO_DESLIZA}}}}}"
        + f"{h} .quadro > input.abre ~ .quadro-corpo{{transition:opacity {m.fecha_ms}ms ease-in,"
        + f"transform {m.fecha_ms}ms ease-in,display {m.fecha_ms}ms allow-discrete}}"
        + f"{h} .quadro:has(> input.abre:not(:checked)) > .quadro-corpo"
        + f"{{{DE_ONDE_A_SECAO_DESLIZA}}}"
        + "}"
    )


__all__ = [
    "ACESOS",
    "ANALOGICO",
    "ANEL",
    "ATRASO_DO_GIRO_MS",
    "CLASSE_DO_MOVIMENTO",
    "DA_CASA",
    "DIRECAO_DA_CASA",
    "DIRECOES",
    "JANELAS_SEMPRE_ABERTAS",
    "JANELA_DA_CHEGADA_MS",
    "SIMBOLOS",
    "Movimento",
    "folha_do_giro",
    "folha_do_movimento",
    "svg_em_url",
]
