from __future__ import annotations

from hefesto_dualsense4unix.interface.movimento_da_casa import folha_do_giro
from hefesto_dualsense4unix.utils.i18n import t

LUGARES = range(1, 5)
SEM_CHAVE = "desligar"
DA_CAPSULA = ' data-gesto="tripode-defeitos"'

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
  .tp-face[data-face="tripode"] ~ .mc-rod:not(.tp-rod),.tp-face[data-face="mapa"] ~ .tp-rod{display:none !important}
  .tp-face[data-face="tripode"] ~ .corpo .alvo *{pointer-events:none}
  .tp-faixa{--tipo:var(--purple)}
  .tp-faixa .mc-destino{display:block;line-height:24px;background:none;font-family:var(--f);cursor:pointer}
  .tp-visoes.seg2{flex:none}
  .tp-leg{display:flex;flex:none;justify-content:flex-end;min-width:210px;gap:14px;align-items:center;height:32px;font-size:var(--letra-1);color:var(--texto-suave)}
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
  .tp-visao[data-visao="agora"] ~ .corpo .mc-desenho .ds{max-height:318px}
  .tp-visao[data-visao="quatro"] ~ .corpo .mc-desenho,.tp-visao:not([data-visao="quatro"]) ~ .corpo .tp-quatro{display:none}
  .tp-fatos{display:grid;gap:5px}
  .tp-fato{display:grid;grid-template-columns:52px 1fr auto;align-items:center;height:29px;padding:0 12px;border-radius:7px;
    background:var(--panel);border:1px solid var(--border-sutil);font-size:var(--letra-1);color:var(--texto-suave)}
  .tp-fato b{font-weight:500;color:var(--fg);font-size:var(--letra-2)}
  .tp-quatro{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
  .tp-um{border:1px solid var(--border-sutil);border-radius:8px;padding:6px 8px 4px;display:grid;gap:2px;justify-items:center}
  .tp-um:not([data-lugar]){display:none}
  .tp-um[data-lugar~="on"]{border-color:var(--purple);background:var(--sel-bg)}
  .tp-um .ds{width:100%;height:auto;max-height:144px}
  .mc .tp-um .ds [id$="-lightbar"] .peca{fill:currentColor}
  .tp-um[data-lugar="saiu"] .ds > g:not([id$="-grupo-ombros"]){opacity:.3}
  .tp-um[data-lugar="saiu"] [id$="-grupo-luzes"]{visibility:hidden}
  .tp-dito{display:grid;gap:2px;text-align:center;font-size:var(--letra-1);color:var(--texto-suave)}
  .mc-desenho:has(~ .tp-def > *),.tp-def:empty{display:none}
  .tp-def{container:defeitos / inline-size;display:grid;gap:5px;align-content:start;font-size:var(--letra-1)}
  .tp-def .l{display:grid;grid-template-columns:minmax(0,1fr) 70px 70px 78px 90px;align-items:center;width:100%;height:35px;
    padding:0 6px 0 12px;border-radius:8px;border:1px solid var(--border-sutil);background:var(--panel);
    font:var(--letra-2) var(--f);color:var(--fg);text-align:center;cursor:pointer}
  .tp-def .l span:first-child{text-align:left;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .tp-def .l.cab{height:20px;border-color:transparent;background:none;color:var(--texto-suave);font-size:var(--letra-1);
    cursor:default}
  .tp-def .l.on{border-color:var(--purple);background:var(--sel-bg)}
  .tp-def i{display:inline-block;width:12px;height:12px;border-radius:50%;background:var(--green);vertical-align:middle}
  .tp-def i.nao{background:none;box-shadow:inset 0 0 0 2px var(--border-forte)}
  @container defeitos (max-width:38em){.tp-def .l{grid-template-columns:minmax(0,1fr) 64px 66px 72px 88px;padding:0 0 0 8px}}
  .tp-vered .tp-pag{margin:0;color:var(--fg);font-size:var(--letra-2)}
  .mc-topo .chip.saiu{color:var(--texto-mudo);cursor:default}
  .chip.saiu .pt{color:inherit}
  .tp-rod .btn2:disabled{cursor:default}
  .tp-rod .btn2:disabled:not(:has(.tp-gira)){opacity:.38}
  .tp-rod .btn2{gap:8px}
  .tp-gira{width:16px;height:16px}
  @container teclas (max-width:19em){
    .mc-lado .b2.tp-linha{gap:4px;padding:0 6px}
    .tp-linha .tp-est{padding:0 5px}
    .tp-linha .tp-est::before{margin-right:4px}
  }
""" + folha_do_giro(".tp-gira")

MARCA = ('<i class="tp-face" hidden data-campo="tripode-face" data-hef-alvo="atributo"'
         ' data-hef-atributo="data-face" data-face="mapa"></i>'
         '<i class="tp-visao" hidden data-campo="tripode-visao" data-hef-alvo="atributo" data-hef-atributo="data-visao"></i>')


def o_que_ele_faz() -> tuple[tuple[str, str], ...]:
    return ((t("Botões"), "entrada.botoes"), (t("Direcional"), "botao.dpad_up"), (t("Analógicos"), "entrada.stick"),
            (t("Gatilhos"), "gatilho.analogico"), (t("Touchpad"), "toque.touchpad"),
            (t("Movimento"), "movimento.giroscopio"), (t("Microfone"), "audio.microfone"),
            (t("Bateria"), "energia.bateria.jogo"), (t("Sair e voltar"), "maquina.volta_na_mesma_porta"),
            (t("Trocar de fio"), "maquina.troca_radio_e_cabo"), (t("Fone no controle"), "audio.jack.deteccao"))


def o_que_ele_recebe() -> tuple[tuple[str, str], ...]:
    return ((t("Vibração"), "vibracao.rumble.passthrough"), (t("Vibração fina"), "vibracao.haptics_vcm"),
            (t("Gatilho esquerdo"), "gatilho.esquerdo.adaptativo"), (t("Gatilho direito"), "gatilho.direito.adaptativo"),
            (t("Barra de luz"), "luz.lightbar.cor"), (t("Luzes de jogador"), "luz.led_jogador.escrita_hefesto"),
            (t("Luz do microfone"), "luz.led_microfone"), (t("Alto-falante"), "audio.alto_falante"),
            (t("Som pelo rádio"), "audio.saida_dedicada.payload_do_degrau"), (t("Volume do fone"), "audio.jack.volume"),
            (t("Desligar"), SEM_CHAVE))


def _campo(classe: str, nome: str, marca: str = "div", mais: str = "") -> str:
    from pacotes import a13_mapa_do_controle_tripode as a13t

    from hefesto_dualsense4unix.utils.catalogo_do_tripode import Catalogo

    return (f'<{marca} class="{classe} so-tripode"{mais} data-campo="{nome}" data-hef-alvo="html">'
            f'{a13t.campos(None, Catalogo())[nome]}</{marca}>')


def pilulas() -> str:
    from pacotes import a13_mapa_do_controle_tripode as a13t

    return '<div class="seg2 tp-faces">' + "".join(
        f'<button class="{"on" if face == a13t.MAPA else ""}" data-gesto="tripode-face" data-linha="{face}"'
        f' data-campo="tripode-face" data-hef-alvo="classe" data-hef-quando="{face}">{nome}</button>'
        for face, nome in zip(a13t.FACES, ("Mapa", "Trípode"), strict=True)) + "</div>"


def faixa() -> str:
    from pacotes import a13_mapa_do_controle_tripode as a13t

    visoes = "".join(
        f'<button class="{"on" if visao == a13t.ESTADO else ""}" data-gesto="tripode-visao" data-linha="{visao}"'
        f' data-campo="tripode-visao" data-hef-alvo="classe" data-hef-quando="{visao}">{nome}</button>'
        for visao, nome in zip(a13t.VISOES, ("Estado", "Agora", "Os quatro"), strict=True))
    return (f'<div class="mc-perfil tp-faixa so-tripode"><span class="cel" style="flex:1 1 0"><span class="mc-rot">Roteiro</span>'
            f'{_campo("mc-destino", "tripode-roteiro", "button", DA_CAPSULA)}</span><div class="seg2 tp-visoes">{visoes}</div>'
            f'{_campo("tp-leg", "tripode-legenda")}</div>')


def lado(qual: str) -> str:
    return _campo("mc-lado tp-lado", f"tripode-{qual}")


def _o_do_lugar(n: int) -> str:
    import monta

    desenho = monta.svg(f"q{n}", "", classes="ds ds-svg", folha=False, lampadas=False)
    desenho = desenho[desenho.index("<svg "):].replace(
        "<svg ", f'<svg data-campo="tripode-cor-{n}" data-hef-alvo="atributo" data-hef-atributo="data-colorway" ', 1).replace(
        f'id="q{n}-lightbar"', f'id="q{n}-lightbar" data-campo="tripode-luz-{n}" data-hef-alvo="cor"', 1)
    return (f'<div class="tp-um" data-campo="tripode-lugar-{n}" data-hef-alvo="atributo" data-hef-atributo="data-lugar">{desenho}'
            f'<div class="tp-dito" data-campo="tripode-dito-{n}" data-hef-alvo="html"></div></div>')


def embaixo() -> str:
    return (f'<div class="tp-quatro so-tripode">{"".join(map(_o_do_lugar, LUGARES))}</div>'
            f'{_campo("tp-def", "tripode-defeitos")}{_campo("mc-baixo tp-baixo", "tripode-baixo")}')


def rodape() -> str:
    return _campo("mc-rod tp-rod", "tripode-rodape")
