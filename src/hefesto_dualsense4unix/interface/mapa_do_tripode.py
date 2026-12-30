from __future__ import annotations

CSS = """
  .mc-topo{container:topo / inline-size;font-size:var(--letra-1)}
  .tp-faces.seg2{margin-left:0;flex:none}
  .mc-topo h1{flex:none;white-space:nowrap}
  .mc-topo .chip{padding:0 10px}
  @container topo (max-width:85em){
    .mc-topo h1{width:6em;white-space:normal}
    .mc-vale{gap:8px}
    .tp-faces.seg2,.mc-chips{gap:5px;grid-auto-columns:auto}
    .voltar2,.tp-faces.seg2 button,.mc-topo .chip{padding:0 7px}
  }
  .tp-face[data-face="tripode"] ~ .mc-topo .so-mapa,.tp-face[data-face="mapa"] ~ .mc-topo .so-tripode,
  .tp-face[data-face="tripode"] ~ .corpo .so-mapa,.tp-face[data-face="mapa"] ~ .corpo .so-tripode,
  .tp-face[data-face="tripode"] ~ .mc-rod{display:none !important}
  .tp-face[data-face="tripode"] ~ .corpo .alvo *{pointer-events:none}
  .tp-leg{display:flex;gap:14px;align-items:center;margin-left:auto;height:32px;font-size:var(--letra-1);color:var(--texto-suave)}
  .tp-leg i{display:inline-block;width:7px;height:7px;border-radius:50%;margin-right:5px;vertical-align:1px}
  .tp-leg em{font-style:normal}
  .mc-lado.tp-lado{justify-content:flex-start;min-height:508px}
  .tp-cab{display:flex;align-items:center;justify-content:space-between;height:24px;padding:0 2px;font-size:var(--letra-1);
    color:var(--texto-suave)}
  .tp-onde{display:flex;align-items:center;gap:8px}
  .tp-volta{height:24px;padding:0;border:0;background:none;color:var(--purple);font:var(--letra-1) var(--f);cursor:pointer}
  .tp-pag{display:flex;align-items:center;gap:10px;margin-left:auto;color:var(--fg)}
  .tp-pag button{width:24px;height:24px;border-radius:6px;border:1px solid var(--border-forte);background:var(--app-bg);
    color:var(--texto-suave);font:var(--letra-2) var(--f);cursor:pointer}
  .mc-lado .b2.tp-linha{display:flex;gap:10px;padding:0 10px}
  div.b2.tp-linha{cursor:default}
  .tp-linha .b2-nm{flex:1 1 auto;font-size:var(--letra-2);color:var(--fg)}
  .tp-barra{flex:none;width:96px;height:8px;border-radius:4px;background:var(--border-forte);display:flex;overflow:hidden}
  .tp-barra i{height:100%}
  .tp-num{flex:none;width:44px;text-align:right;font-size:var(--letra-2);color:var(--texto-suave)}
  .tp-est{flex:none;height:22px;line-height:22px;padding:0 10px;border-radius:999px;background:var(--app-bg);
    font-size:var(--letra-1);white-space:nowrap}
  .tp-est::before{content:"";display:inline-block;width:7px;height:7px;border-radius:50%;background:currentColor;
    margin-right:6px;vertical-align:1px}
  .mc-baixo.tp-baixo{grid-template-columns:minmax(0,1fr)}
  .tp-vered{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:37px;padding:5px 12px;
    border-radius:7px;border:1px solid var(--border-forte);font-size:var(--letra-2)}
  .tp-vered b{font-weight:600}
  .tp-vered span{color:var(--texto-suave);font-size:var(--letra-1)}
  .tp-quadro{display:grid;grid-template-columns:60px repeat(var(--casas),minmax(0,1fr));gap:6px;align-items:center;
    font-size:var(--letra-1);color:var(--texto-suave);text-align:center}
  .tp-quadro .tp-est{height:30px;line-height:28px;border-radius:7px;border:1px solid var(--border-sutil)}
  @container teclas (max-width:19em){
    .mc-lado .b2.tp-linha{gap:4px;padding:0 6px}
    .tp-linha .tp-est{padding:0 5px}
    .tp-linha .tp-est::before{margin-right:4px}
  }
"""

MARCA = ('<i class="tp-face" hidden data-campo="tripode-face" data-hef-alvo="atributo"'
         ' data-hef-atributo="data-face" data-face="mapa"></i>')


def _campo(classe: str, nome: str) -> str:
    from pacotes import a13_mapa_do_controle_tripode as a13t

    from hefesto_dualsense4unix.utils.catalogo_do_tripode import Catalogo

    return f'<div class="{classe} so-tripode" data-campo="{nome}" data-hef-alvo="html">{a13t.campos(Catalogo())[nome]}</div>'


def pilulas() -> str:
    from pacotes import a13_mapa_do_controle_tripode as a13t

    return '<div class="seg2 tp-faces">' + "".join(
        f'<button class="{"on" if face == a13t.MAPA else ""}" data-gesto="tripode-face" data-linha="{face}"'
        f' data-campo="tripode-face" data-hef-alvo="classe" data-hef-quando="{face}">{nome}</button>'
        for face, nome in zip(a13t.FACES, ("Mapa", "Trípode"), strict=True)) + "</div>"


def faixa() -> str:
    return f'<div class="mc-perfil so-tripode">{_campo("tp-leg", "tripode-legenda")}</div>'


def lado(qual: str) -> str:
    return _campo("mc-lado tp-lado", f"tripode-{qual}")


def embaixo() -> str:
    return _campo("mc-baixo tp-baixo", "tripode-baixo")
