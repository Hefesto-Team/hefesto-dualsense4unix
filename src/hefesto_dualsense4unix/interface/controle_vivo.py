from __future__ import annotations

import functools
import html
import pathlib
import re
import sys
from collections.abc import Mapping, Sequence
from typing import Any, NamedTuple

from hefesto_dualsense4unix.utils.nome_do_controle import nome_sem_dono

_AQUI = pathlib.Path(__file__).resolve().parent
if str(_AQUI) not in sys.path:
    sys.path.insert(0, str(_AQUI))

ID_DO_MOLDE = "cv-molde"
ACESO_POR_MS = 1_500

PECAS_DO_CANAL: dict[str, tuple[str, ...]] = {
    "haptica": ("feat-haptica",),
    "vibracao": ("feat-rumble-esquerdo", "feat-rumble-direito"),
    "gatilho": ("l2", "r2"),
    "luz": ("lightbar",),
    "leds": ("led-jogador",),
    "som": ("alto-falante",),
    "mira": ("feat-giroscopio",),
    "microfone": ("mic",),
}

_FOLHA = re.compile(r'<style id="(?:mp-)?cores-do-dualsense-folha">.*?</style>', re.S)
_GRADIENTE_DO_MODELO = re.compile(r'<linearGradient id="(?:mp-)?casca-[^"]*".*?</linearGradient>', re.S)
_REGRA_DO_MODELO = r'svg\[data-colorway="{}"\]\{{([^}}]*)\}}'
_REGRA_DA_ZONA = re.compile(r'svg\[data-colorway="[^"]+"\] (\.z-[a-z_-]+)( [^{]*)?\{([^:]+):var\((--z-[a-z_-]+)\)')


def _marcar(x: str, gid: str, canal: str) -> str:
    alvo = f'<g id="{gid}"'
    if x.count(alvo) != 1:
        raise ValueError(f"a peça {gid!r} não está uma vez só no desenho do Mapa")
    fim = x.index(">", x.index(alvo))
    return x[:fim] + f' data-canal="{canal}"' + x[fim:]


def molde_svg() -> str:
    import mapa

    x = mapa.controle_cheio(mapa.le_csv())
    x = re.sub(r"<\?xml[^>]*\?>\s*", "", x)
    x = re.sub(r'(<svg\b[^>]*?)\swidth="[^"]*"\s+height="[^"]*"', r"\1", x, count=1)
    if not x.startswith('<svg data-colorway="') and 'class="ds"' not in x[:x.index(">")]:
        raise ValueError("o desenho do Mapa mudou de forma: sem o <svg class=\"ds\">")
    x = x.replace('class="ds"', 'class="ds cv-ds" role="img" aria-label="O controle"', 1)
    topo = x[:x.index(">")]
    x = re.sub(r'\sdata-colorway="[^"]*"', "", topo) + x[len(topo):]
    x = _FOLHA.sub("", x, count=1)
    x = _GRADIENTE_DO_MODELO.sub("", x)
    x = re.sub(r'\s(?:data-campo|data-hef-[a-z-]+)="[^"]*"', "", x)
    for canal, pecas in PECAS_DO_CANAL.items():
        for peca in pecas:
            x = _marcar(x, f"mp-{peca}", canal)
    return re.sub(r">\s+<", "><", x).strip()


def molde_html() -> str:
    return f'<template id="{ID_DO_MOLDE}">{molde_svg()}</template>'


def _da_tinta(regra: str) -> bool:
    r = regra.strip()
    return r.startswith((".ds", ".sobre", ".alvo"))


def css_do_molde(escopo: str = "#mod-janela") -> str:
    import mapa

    regras = []
    for linha in re.split(r"\n(?=  [.:])", mapa.CSS_BASE + mapa.CSS_DA_PINTURA_CHEIA):
        if not _da_tinta(linha):
            continue
        r = linha.strip()
        r = re.sub(r"(^|,)\s*\.ds\b", lambda m: f"{m.group(1)}{escopo} svg.cv-ds", r)
        r = re.sub(r"(^|,)\s*\.(sobre|alvo)\b", lambda m: f"{m.group(1)}{escopo} svg.cv-ds .{m.group(2)}", r)
        regras.append(r)
    contraste = mapa.css_do_contraste().splitlines()[0]
    zonas = mapa.css_da_zona([p["id"] for p in mapa.le_csv()]) + "\n" + contraste
    zonas = zonas.replace(".mc svg.ds", f"{escopo} svg.cv-ds")
    tintas = re.search(r"--luz-apagada:[^;]+;\s*--led-apagado:[^;]+;\s*--led-aceso:[^;]+;"
                       r"\s*--sem-plastico:[^;]+;", mapa.CSS_BASE)
    branco = re.search(r"--branco:[^;]+;", mapa.CSS_BASE)
    if not tintas or not branco:
        raise ValueError("as cores do desenho sumiram do mapa.CSS_BASE")
    variaveis = f"{escopo} svg.cv-ds{{{branco.group(0)}{' '.join(tintas.group(0).split())}}}"
    import monta

    vistas: dict[str, str] = {}
    for m in _REGRA_DA_ZONA.finditer(monta.DS):
        zona, alvo, prop, var = m.group(1), m.group(2) or "", m.group(3), m.group(4)
        vistas.setdefault(f"{zona}{alvo}", f"{escopo} svg.cv-ds {zona}{alvo}"
                          f"{{{prop}:var({var}, var(--sem-plastico)) !important}}")
    regras.extend(vistas.values())
    regras.append(f"{escopo} svg.cv-ds .cv-claro{{color:var(--app-bg) !important}}")
    pinta = ":is(.peca, rect, circle, path, ellipse){fill:var(--%s) !important;stroke:var(--%s) !important}"
    acesas = [f"{escopo} svg.cv-ds #mp-{peca}.cv-aceso {pinta % ('pink', 'pink')}\n"
              f"{escopo} svg.cv-ds.foco #mp-{peca}.em-foco {pinta % ('cyan', 'cyan')}"
              for pecas in PECAS_DO_CANAL.values() for peca in pecas]
    return "\n".join([variaveis, *regras, zonas.strip(), *acesas]) + "\n"


class ControleDoVivo(NamedTuple):
    jogador: int | None
    nome: str
    colorway: str
    cor: str


class Vivo(NamedTuple):
    controles: tuple[ControleDoVivo, ...] = ()
    escolhido: int | None = None
    acesos: frozenset[str] = frozenset()
    clima: tuple[int, ...] = ()
    limiar: int | None = None
    mao: str = ""
    apertados: frozenset[str] = frozenset()


def _peca_do_botao() -> dict[str, str]:
    from hefesto_dualsense4unix.core.nomes_dos_botoes import PECA_DO_BOTAO

    return PECA_DO_BOTAO


@functools.lru_cache(maxsize=1)
def lados_da_mao() -> dict[str, frozenset[str]]:
    from hefesto_dualsense4unix.core import acessivel

    peca = _peca_do_botao()
    direita = {peca[d] for d, e in acessivel._PARES if d != e}
    esquerda = {peca[e] for d, e in acessivel._PARES if d != e}
    return {acessivel.DIREITA: frozenset(direita - esquerda),
            acessivel.ESQUERDA: frozenset(esquerda - direita)}


def esmaecidas(vivo: Vivo) -> frozenset[str]:
    lados = lados_da_mao()
    if vivo.mao not in lados:
        return frozenset()
    return frozenset().union(*(p for m, p in lados.items() if m != vivo.mao))


COR_SEM_PLASTICO = "var(--comment)"


def colorway_do_nome(nome: str) -> str:
    alvo = nome.strip().casefold()
    return _colorway_do_nome(alvo) if alvo else ""


@functools.lru_cache(maxsize=32)
def _colorway_do_nome(alvo: str) -> str:
    from hefesto_dualsense4unix.integrations.cor_do_plastico import TABELA
    import monta

    slug = next((c.id for c in TABELA.values() if c.nome.casefold() == alvo and c.id), "")
    return slug if slug and monta.o_desenho_conhece(slug) else ""


@functools.lru_cache(maxsize=32)
def pintura_do_modelo(colorway: str) -> tuple[str, tuple[str, ...], str]:
    if not colorway:
        return "", (), ""
    import mapa
    import monta

    regra = re.search(_REGRA_DO_MODELO.format(re.escape(colorway)), monta.DS)
    if not regra:
        return "", (), ""
    variaveis = regra.group(1).replace("url(#", "url(#mp-")
    gradientes = "".join(
        m.group(0).replace(f'id="{ident}"', f'id="mp-{ident}"', 1)
        for ident in dict.fromkeys(re.findall(r"url\(#(casca-[a-z0-9-]+)\)", regra.group(1)))
        for m in [re.search(rf'<linearGradient id="{re.escape(ident)}".*?</linearGradient>',
                            monta.DS, re.S)] if m)
    claros: list[str] = []
    for linha in mapa.css_do_contraste().splitlines():
        if f'[data-colorway="{colorway}"]' in linha:
            claros += re.findall(r"\.s-([a-z0-9_]+)", linha.split("{", 1)[0])
    defs = (f'<svg class="cv-defs" width="0" height="0" aria-hidden="true"><defs>{gradientes}'
            '</defs></svg>') if gradientes else ""
    return variaveis, tuple(dict.fromkeys(claros)), defs


@functools.lru_cache(maxsize=32)
def _cor_de(colorway: str) -> str:
    import monta

    return (monta.cor_de_css(colorway) if colorway else "") or COR_SEM_PLASTICO


def _inteiro(valor: Any) -> int | None:
    return valor if isinstance(valor, int) and not isinstance(valor, bool) else None


def vivo_de(estado: Mapping[str, Any] | None, escolhido: int | None,
            clima: Sequence[int] = (), mao: str = "") -> Vivo:
    estado = estado or {}
    bruto = estado.get("ao_vivo")
    ao: Mapping[str, Any] = bruto if isinstance(bruto, Mapping) else {}
    controles, apertados = [], []
    for c in (x for x in ao.get("controles") or () if isinstance(x, Mapping)):
        apertados.append(c.get("apertados") or ())
        jogador = _inteiro(c.get("jogador"))
        cor = str(c.get("cor") or "")
        colorway = colorway_do_nome(cor)
        controles.append(ControleDoVivo(jogador, str(c.get("nome") or "") or nome_sem_dono(cor), colorway,
                                        _cor_de(colorway)))
    if escolhido is None or not 0 <= escolhido < len(controles):
        escolhido = 0 if controles else None
    acesos = set()
    for e in ao.get("escritas") or ():
        if not isinstance(e, Mapping) or e.get("canal") not in PECAS_DO_CANAL:
            continue
        ha, posicao = _inteiro(e.get("ha_ms")), _inteiro(e.get("controle"))
        no_desenho = e.get("todos") is True or (posicao is not None and posicao == escolhido)
        if ha is not None and ha <= ACESO_POR_MS and no_desenho:
            acesos.add(str(e["canal"]))
    peca = _peca_do_botao()
    pecas = frozenset(peca[b] for b in (apertados[escolhido] if escolhido is not None else ())
                      if isinstance(b, str) and b in peca) if mao else frozenset()
    return Vivo(tuple(controles), escolhido, frozenset(acesos),
                tuple(int(v) for v in clima), _inteiro(estado.get("limiar")), mao, pecas)


def lugar_html(vivo: Vivo) -> str:
    atual = vivo.controles[vivo.escolhido] if vivo.escolhido is not None else None
    variaveis, claros, defs = pintura_do_modelo(atual.colorway if atual else "")
    acesos = " ".join(sorted(vivo.acesos))
    estilo = f' style="{html.escape(variaveis)}"' if variaveis else ""
    mao = (f' data-mao="{html.escape(vivo.mao)}" data-apertados="{" ".join(sorted(vivo.apertados))}"'
           f' data-esmaecidas="{" ".join(sorted(esmaecidas(vivo)))}"' if vivo.mao else "")
    return (f'{defs}<div class="cv-lugar"{estilo} data-acesos="{acesos}" '
            f'data-claros="{" ".join(claros)}"{mao}></div>')


def peca_do_botao(botao: str) -> str:
    return _peca_do_botao().get(botao, "")


def lugar_da_escolha_html(colorway: str, mao: str, outro_lado_aceso: bool, anel: str) -> str:
    variaveis, claros, defs = pintura_do_modelo(colorway)
    outras = "" if outro_lado_aceso else " ".join(sorted(esmaecidas(Vivo(mao=mao))))
    estilo = f' style="{html.escape(variaveis)}"' if variaveis else ""
    return (f'{defs}<div class="cv-lugar" data-cv="botoes"{estilo} data-acesos="" '
            f'data-claros="{" ".join(claros)}" data-esmaecidas="{outras}" '
            f'data-anel="{html.escape(anel)}"></div>')


def clima_html(pontos: Sequence[int], limiar: int | None, maximo: int = 10) -> str:
    pts = [min(max(int(p), 0), maximo) for p in pontos][-60:]
    if not pts:
        return '<span class="cv-clima-vazio">—</span>'
    if len(pts) == 1:
        pts = pts * 2
    passo = 100 / (len(pts) - 1)
    xy = [(round(i * passo, 2), round(30 - 26 * p / maximo, 2)) for i, p in enumerate(pts)]
    curva = " ".join(f"{x},{y}" for x, y in xy)
    area = f"0,30 {curva} 100,30"
    linha = ""
    if limiar is not None:
        y = round(30 - 26 * min(max(limiar, 0), maximo) / maximo, 2)
        linha = f'<line class="cv-limiar" x1="0" y1="{y}" x2="100" y2="{y}"/>'
    tenso = limiar is not None and pts[-1] >= limiar
    fim = xy[-1]
    return (f'<svg class="cv-clima" viewBox="0 0 100 32" preserveAspectRatio="none" '
            f'aria-hidden="true"><polygon class="cv-area" points="{area}"/>{linha}'
            f'<polyline class="cv-curva" points="{curva}"/>'
            f'<circle class="cv-agora" cx="{fim[0]}" cy="{fim[1]}" r="1.6"/></svg>'
            + ('<span class="cv-tenso">Tenso</span>' if tenso else ""))


def chips_html(vivo: Vivo, gesto: str, mod: str) -> str:
    if len(vivo.controles) < 2:
        return ""
    itens = []
    for n, c in enumerate(vivo.controles):
        on = " on" if n == vivo.escolhido else ""
        nome = html.escape(c.nome)
        itens.append(f'<span class="cv-pl{on}" style="--plastico:{html.escape(c.cor)}" '
                     f'data-gesto="{gesto}" data-v="{html.escape(mod)}:{n}" data-dica="{nome}" '
                     f'role="button"><span class="cv-pl-nome">{nome}</span></span>')
    return f'<div class="cv-pls">{"".join(itens)}</div>'


CSS = """#mod-janela .cv-defs { position:absolute;width:0;height:0;overflow:hidden }
#mod-janela .cv-lugar { display:block;width:100%;max-width:250px;margin:0 auto }
#mod-janela .cv-lugar svg.cv-ds { width:100%;height:auto;display:block }
#mod-janela svg.cv-ds .alvo, #mod-janela svg.cv-ds .alvo * { pointer-events:none !important;cursor:default !important }
#mod-janela svg.cv-ds [data-canal] { transition:opacity .25s }
#mod-janela svg.cv-ds .oculta.cv-aceso { opacity:.95 !important }
#mod-janela svg.cv-ds .cv-aceso { animation:cv-pulsa 1.1s ease-in-out infinite }
#mod-janela svg.cv-ds.foco [data-canal]:not(.oculta) { opacity:.3 }
#mod-janela svg.cv-ds.foco [data-canal].em-foco { opacity:1 !important }
#mod-janela svg.cv-ds.calado { opacity:.45 }
#mod-janela svg.cv-ds .cv-apertado :is(.peca, rect, circle, path, ellipse) { fill:var(--pink) !important;stroke:var(--pink) !important }
#mod-janela svg.cv-ds .cv-outro-lado { opacity:.3 }
#mod-janela svg.cv-ds .cv-anel :is(.peca, rect, circle, path, ellipse) { stroke:var(--cyan) !important;stroke-width:2.5px !important }
#mod-janela svg.cv-ds.calado .cv-aceso { animation:none }
@keyframes cv-pulsa { 50% { opacity:.5 } }
@media (prefers-reduced-motion:reduce) { #mod-janela svg.cv-ds .cv-aceso { animation:none } }
#mod-janela .cv-pls { display:grid;grid-template-columns:1fr 1fr;gap:5px }
#mod-janela .cv-pl { display:inline-flex;align-items:center;gap:6px;padding:3px 9px;border:1px solid var(--border-forte);border-radius:999px;font-size:var(--letra-1);color:var(--texto-suave);cursor:pointer;white-space:nowrap;min-width:0 }
#mod-janela .cv-pl-nome { min-width:0;overflow:hidden;text-overflow:ellipsis }
#mod-janela .cv-pl::before { content:"";width:8px;height:8px;border-radius:50%;background:var(--plastico);flex:none }
#mod-janela .cv-pl.on { color:var(--fg);border-color:var(--plastico);background:var(--sel-bg, rgba(189,147,249,.16)) }
#mod-janela .cv-pl.dorme { opacity:.5 }
#mod-janela .cv-clima-linha { display:flex;align-items:center;gap:8px;min-height:30px }
#mod-janela .cv-clima-linha .ja-rot { flex:none }
#mod-janela .cv-clima { flex:1;height:30px;display:block;min-width:0 }
#mod-janela .cv-area { fill:rgba(255,184,108,.12) }
#mod-janela .cv-curva { fill:none;stroke:var(--orange);stroke-width:1.4;vector-effect:non-scaling-stroke }
#mod-janela .cv-limiar { stroke:var(--texto-mudo);stroke-dasharray:3 3;stroke-width:1;vector-effect:non-scaling-stroke }
#mod-janela .cv-agora { fill:var(--orange) }
#mod-janela .cv-tenso { font-size:var(--letra-1);color:var(--orange) }
"""

JS = r"""(function(){
  var dss = {}, ds = null;
  function vestir(){
    document.querySelectorAll('#mod-janela .cv-lugar').forEach(vestir_um);
    ds = dss.agora || null;
  }
  function vestir_um(lugar){
    var chave = lugar.getAttribute('data-cv') || 'agora';
    var ds = dss[chave];
    if (!ds){
      var molde = document.getElementById('cv-molde');
      if (!molde || !molde.content.firstElementChild) return;
      ds = dss[chave] = molde.content.firstElementChild.cloneNode(true);
    }
    if (ds.parentNode !== lugar) lugar.appendChild(ds);
    var claros = (lugar.getAttribute('data-claros') || '').split(' ');
    ds.querySelectorAll('.sobre').forEach(function(g){
      var s = Array.prototype.find.call(g.classList, function(c){ return c.indexOf('s-') === 0; });
      g.classList.toggle('cv-claro', !!s && claros.indexOf(s.slice(2)) >= 0);
    });
    var acesos = (lugar.getAttribute('data-acesos') || '').split(' ');
    ds.querySelectorAll('[data-canal]').forEach(function(g){
      g.classList.toggle('cv-aceso', acesos.indexOf(g.getAttribute('data-canal')) >= 0);
    });
    var apertados = (lugar.getAttribute('data-apertados') || '').split(' ');
    var outras = (lugar.getAttribute('data-esmaecidas') || '').split(' ');
    var anel = lugar.getAttribute('data-anel') || '';
    ds.querySelectorAll('[id^="mp-"]').forEach(function(g){
      var peca = g.id.replace(/^mp-(glifo-)?/, '');
      g.classList.toggle('cv-apertado', g.id === 'mp-' + peca && apertados.indexOf(peca) >= 0);
      g.classList.toggle('cv-outro-lado', outras.indexOf(peca) >= 0);
      g.classList.toggle('cv-anel', !!anel && g.id === 'mp-' + anel);
    });
  }
  new MutationObserver(vestir).observe(document.documentElement, {childList:true, subtree:true});
  vestir();
  document.addEventListener('mouseover', function(e){
    if (!ds || !ds.isConnected) return;
    var c = e.target.closest('#mod-janela [data-canal]');
    ds.querySelectorAll('.em-foco').forEach(function(x){ x.classList.remove('em-foco'); });
    if (!c || c.closest('svg')){ ds.classList.remove('foco'); return; }
    var achou = false;
    ds.querySelectorAll('[data-canal="' + c.getAttribute('data-canal') + '"]').forEach(function(x){
      x.classList.add('em-foco'); achou = true;
    });
    ds.classList.toggle('foco', achou);
  });
})();
"""
