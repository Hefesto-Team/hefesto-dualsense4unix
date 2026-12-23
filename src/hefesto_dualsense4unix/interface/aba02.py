import re, sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).parent))
import gerar
import mesa_viva
import monta as _monta_modulo
import onde
from monta import (monta, glifo, rotulo, CSS_GLIFO, CSS_LUZINHAS, PONTOS_DO_TOUCHPAD, pontos_com_regiao, recortado,
                   MESA, CONECTADOS,
                   NADA_A_DIZER, SEPARADOR, cor_da_zona, lampadas_do_jogador, numero_do_jogador,
                   player_slot_color,
                   ressalva as monta_ressalva, tom_da_casa)

from hefesto_dualsense4unix.app.actions.home_actions import palavra_do_transporte
from hefesto_dualsense4unix.interface.folha_da_casa import com_o_piso
from pacotes import SEM_NINGUEM_AQUI
from pacotes.a02_controles import CLICADO, ROTULO_DO_CLIQUE, carga_na_tela
from pacotes.a02_controles import campo_da_onda_calada
from pacotes.a02_controles import meias_da_barra as _meias_da_barra
from pacotes.a02_controles import texto_do_xy as _texto_do_xy
from pacotes.a02_controles import DICA_DA_LUZ as DE_QUEM_E_A_LUZ
from pacotes.a02_controles import (DICA_DO_GIRO, DICA_DO_GIRO_COM_A_MIRA,
                                   DICA_DO_GIRO_NO_CURSOR, MIRA_NO_NATIVO)
from pacotes.a02_controles import GESTO_DO_MODO, INCLINACAO_PARADA, regiao_do_toque
from pacotes.a02_controles import DICA_DA_INCLINACAO, ROTULO_DA_INCLINACAO
from pacotes.a02_controles import PISO_DA_FOLHA, regra_do_plastico
from pacotes.a02_controles import (ACENDE_O_JOGO, CAMPOS_DO_JOGO,
                                   DICA_DO_PONTO_DO_JOGO)
from pacotes.a02_controles import (CAMPOS_DA_POSICAO, MAX_DEDOS,
                                   REGRA_DAS_POSICOES,
                                   pos_do_analogico as pos)

CONTORNO_DO_GLIFO = " ".join(f"drop-shadow({x} {y} 0 var(--fg,#f8f8f2))"
                             for x, y in (("1px", "0"), ("-1px", "0"), ("0", "1px"), ("0", "-1px")))
A_BARRA_ACENDE_O_CONTORNO = False
VAO_DO_LED = 1.2
ESCALA_DO_LED = 0.5
FOLGA_DO_UNICO = 0.6
ALTURA_DA_LUZ_E_DO_LED_DE_ANTES = 9 + 55 + 9 + 43


def _caixa_do_traco(svg: str) -> tuple[float, ...]:
    n = [float(v) for v in re.findall(r"-?\d*\.?\d+", re.search(r'\sd="([^"]+)"', svg)[1])]
    return min(n[0::2]), min(n[1::2]), max(n[0::2]), max(n[1::2])


def _numero(v: float) -> str:
    return f"{v:.3f}".rstrip("0").rstrip(".")


_CONTORNO, *_LATERAIS = re.findall(r"<path\b[^>]*/>", glifo("lightbar"))
_X0, _Y0, _X1, _Y1 = _caixa_do_traco(_CONTORNO)
_TOQUE = pontos_com_regiao(glifo("touchpad"))
_TX0, _TY0, _TX1, _TY1 = _caixa_do_traco(_TOQUE)
_EX, _EY = (_X1 - _X0) / (_TX1 - _TX0), (_Y1 - _Y0) / (_TY1 - _TY0)
ENCAIXE_DOS_PONTOS = " ".join(map(_numero, (_EX, 0, 0, _EY, _X0 - _EX * _TX0, _Y0 - _EY * _TY0)))
LUGAR_DO_LED = " ".join(map(_numero, (ESCALA_DO_LED, 0, 0, ESCALA_DO_LED, (_X0 + _X1) / 2 - 16 * ESCALA_DO_LED,
                                      _Y1 + VAO_DO_LED - 15 * ESCALA_DO_LED)))
_VX, _VY = _X0 - FOLGA_DO_UNICO, _Y0 - FOLGA_DO_UNICO
_VW, _VH = _X1 - _X0 + 2 * FOLGA_DO_UNICO, _Y1 + VAO_DO_LED + 2 * ESCALA_DO_LED + FOLGA_DO_UNICO - _VY
CAIXA_DO_UNICO = " ".join(map(_numero, (_VX, _VY, _VW, _VH)))
LARGURA_DO_UNICO, ALTURA_DO_UNICO = _numero(_VW), _numero(_VH)
LUGAR_DO_TOQUE = (f"left:{_numero((_X0 - _VX) / _VW * 100)}%;top:{_numero((_Y0 - _VY) / _VH * 100)}%;"
                  f"width:{_numero((_X1 - _X0) / _VW * 100)}%;height:{_numero((_Y1 - _Y0) / _VH * 100)}%")
CSS = CSS_GLIFO + CSS_LUZINHAS + """  .radio-mesa{position:absolute;width:0;height:0;opacity:0;margin:0}
  .quadro-corpo{overflow-y:auto;gap:9px}
  .ctl{display:flex;flex-direction:column;flex:0 0 auto;height:var(--h-acao);
       border:2px solid var(--plastico);border-radius:9px;background:var(--app-bg);
       position:relative}

  .ctl > .faixa{flex:1;margin:0;padding:0 26px;border:0;border-radius:0;
                background:transparent;flex-wrap:nowrap;white-space:nowrap;
                cursor:pointer;-webkit-user-select:none;user-select:none}
  .ctl:hover{background:rgba(255,255,255,.03)}

  .ctl.off{height:24px;border:1px solid var(--border-forte);background:transparent}
  .ctl.off > .faixa{cursor:default;color:var(--fg)}
  .ctl.off:hover{background:transparent}
  .ctl.off .card-nome,
  .ctl.off .div,
  .ctl.off .leia,
  .ctl.off .bat{color:var(--fg)}

  .ctl[data-conectado="nao"] .bat .cheio,
  .ctl[data-conectado="nao"] .vol .cheio{width:0 !important}
  .ctl[data-conectado="nao"] .onda i{
    height:16% !important;background:var(--border-forte);opacity:.35}
  .ctl[data-conectado="nao"] .vol .cheio::after{display:none}
  .ctl[data-conectado="nao"] .barra-luz{color:var(--panel) !important}
  .ctl[data-conectado="nao"] .sensores-peca .sw{
    border-color:var(--border-forte);background:var(--app-bg);color:var(--fg)}
  .ctl[data-conectado="nao"] .sensores-peca .sw .p{
    background:var(--border-forte);box-shadow:none}

  .sensores .btn{display:inline-flex;align-items:center;text-decoration:none;
                 height:var(--h-acao);padding:0 13px;font-size:12.5px}
  .corpo-cx{flex:0 0 0;height:0;overflow:hidden;visibility:hidden}
  .quadro-corpo::-webkit-scrollbar{width:10px}
  .quadro-corpo::-webkit-scrollbar-track{background:transparent}
  .quadro-corpo::-webkit-scrollbar-thumb{background:var(--border-forte);border-radius:5px}
  .quadro-corpo::-webkit-scrollbar-thumb:hover{background:var(--comment)}

  .card-nome{font-size:12.5px;font-weight:600;color:var(--fg)}
  .bat{flex:0 0 var(--larg-bateria);display:flex;align-items:center;gap:9px;
       font-size:11.5px;color:var(--fg)}
  .bat .trilho{flex:1;height:6px;border-radius:3px;background:var(--border-forte);position:relative}
  .bat .cheio{position:absolute;left:0;top:0;bottom:0;border-radius:3px;background:var(--purple)}
  .bat .n{font-family:'JetBrains Mono',monospace;color:var(--fg);flex:0 0 42px;text-align:right}
  .bat .carga{flex:0 0 13px;height:13px;display:flex;align-items:center;
              justify-content:center}
  .bat .carga-i{display:flex;align-items:center;justify-content:center;
                width:13px;height:13px}
  .bat .carga-i svg{display:none}
  .ctl[data-conectado="nao"] .bat .carga-i svg{display:none !important}
  .faixa{display:flex;align-items:center;gap:9px;
         font-size:11.5px;color:var(--fg);
         }
  .faixa b{color:var(--texto-suave)}
  .faixa > span{line-height:14px}
  .faixa .leia{cursor:help}
  .faixa .div{color:var(--fg)}
  .gat{display:flex;flex-direction:column;justify-content:space-around;flex:1}
  .gat-linha{display:grid;grid-template-columns:20px 1fr;align-items:center;gap:8px;
             font-size:11px;color:var(--fg);margin-bottom:9px}
  .gat-linha:last-child{margin-bottom:0}
  .gat-linha .trilho{position:relative;height:8px;border-radius:4px;background:var(--panel);
                     border:1px solid var(--border-forte)}
  .gat-linha .cheio{position:absolute;left:0;top:0;bottom:0;border-radius:4px;background:var(--pink)}
  .gat-linha .n{position:absolute;top:-14px;left:50%;transform:translateX(-50%);
                white-space:nowrap;
                font-family:'JetBrains Mono',monospace;font-size:10.5px;color:var(--texto-suave)}
  .card-corpo{display:grid;gap:11px;
              grid-template-columns:minmax(0,168fr) minmax(0,226fr) minmax(0,212fr)
                                    minmax(0,290fr) minmax(0,140fr);
              padding:12px 14px 0;align-items:stretch}
  .card-corpo > div{display:flex;flex-direction:column}
  .card-corpo > div > .moldura{flex:1;display:flex;flex-direction:column}
  .card-corpo > div > .moldura:first-child{flex:1;display:flex;flex-direction:column}
  .card-corpo > div:last-child > .moldura{display:flex;flex-direction:column}
  .card-corpo > div:last-child > .moldura.leituras{flex:0 0 auto}
  .card-corpo > div:last-child > .moldura.leituras > .eixo{height:14px;flex:0 0 auto;
                                                           grid-template-columns:11px 46px 1fr;gap:6px}
  .card-corpo > div:last-child > .moldura.leituras{gap:0;padding:5px 9px}
  .card-corpo > div:last-child > .moldura.gatilhos{flex:1 1 auto;min-height:72px}
  .sub-sensor{font-size:10px;color:var(--rot-campo);font-weight:600;margin-top:3px;line-height:12px}
  .sub-sensor:first-of-type{margin-top:2px}
  .sub-sensor .mudo{font-weight:400}
  .moldura.touchp{container-type:inline-size}
  .unico{flex:1 1 0;display:flex;container-type:size;
    min-height:calc(round(down, 100cqw * 9 / 16, 1px) + """ + str(ALTURA_DA_LUZ_E_DO_LED_DE_ANTES) + """px)}
  .unico > .desenho{position:relative;margin:auto;aspect-ratio:""" + LARGURA_DO_UNICO + " / " + ALTURA_DO_UNICO + """;
    width:min(100cqw, calc(100cqh * """ + LARGURA_DO_UNICO + " / " + ALTURA_DO_UNICO + """))}
  .unico > .desenho > .gl{position:absolute;inset:0;width:100%;height:100%;overflow:visible;vertical-align:0}
  .unico .touch{position:absolute;""" + LUGAR_DO_TOQUE + """}
  .moldura > .sticks{display:grid;grid-template-columns:1fr 1fr;height:100%}
  .moldura > .sticks > div{display:flex;flex-direction:column;justify-content:space-between}
  .moldura > .sticks .stick{flex:0 0 auto;align-self:center}
  .moldura > .sticks .xy{margin-top:0}
  .moldura > .glifos{height:100%;align-content:space-between}
  .moldura{border:1px solid var(--border-forte);border-radius:6px;background:var(--app-bg);padding:3px 9px}
  .rot{font-size:11.5px;font-weight:600;color:var(--rot-campo);margin-bottom:5px}
  .rot-linha{display:flex;align-items:center}
  .moldura.touchp{position:relative}
  .cor-da-luz{position:absolute;left:0;right:0;bottom:6px;margin:0}
  .de-quem{font-size:10.5px;color:var(--fg)}
  .rot .mudo{color:var(--fg);font-weight:400}
  .sob{font-size:10.5px;color:var(--fg);margin-top:4px}
  .touch{border-radius:4px}
  .unico .contorno{fill:var(--plastico)}
  .unico .barra-luz{color:var(--panel)}
  .unico .barra-luz path{fill:currentColor;filter:drop-shadow(0 0 2px currentColor)}
  .unico .pontos-do-toque circle{fill:color-mix(in srgb, var(--plastico) 40%, transparent)}
""" + "".join(f'  .desenho:has(.todo-terca.on[data-hef-quando="{r}"]) circle[data-regiao="{r}"]'
                    "{fill:var(--pink);filter:drop-shadow(0 0 3px var(--pink))}\n"
                    for r in PONTOS_DO_TOUCHPAD) + """  .touch .ponto{position:absolute;width:8px;height:8px;border-radius:50%;background:var(--cyan);
                box-shadow:0 0 8px var(--cyan);transform:translate(-50%,-50%);opacity:0}
  .touch .ponto.on{opacity:1}
  .sticks{display:grid;grid-template-columns:1fr 1fr;gap:8px}
  .stick-rot{font-size:10.5px;font-weight:600;color:var(--rot-campo);text-align:center;line-height:1.3;
             padding-top:8px;margin-bottom:5px}
  .stick{width:100px;height:100px;border-radius:50%;border:2px solid var(--plastico);
         position:relative;margin:0 auto;display:flex;align-items:center;justify-content:center}
  .stick .clique{position:absolute;inset:0;color:var(--plastico)}
  .stick .clique .gl{display:block;width:100%;height:100%}
  .stick .clique .gl circle{vector-effect:non-scaling-stroke}
  .stick .clique .gl circle:first-of-type{stroke:none}
  .stick .clique.on{color:var(--pink);filter:drop-shadow(0 0 6px rgba(255,121,198,.55))}
  .stick:has(> .clique.on){border-color:var(--pink)}
  .ctl[data-contorno] .unico > .desenho > .gl,.stick[data-contorno] > .clique:not(.on) > .gl{filter:""" + CONTORNO_DO_GLIFO + """}
  .stick::before,.stick::after{content:'';position:absolute;
    background:color-mix(in srgb, var(--plastico) 30%, transparent)}
  .stick::before{left:50%;top:6px;bottom:6px;width:1px}
  .stick::after{top:50%;left:6px;right:6px;height:1px}
  .stick .p{position:absolute;width:9px;height:9px;border-radius:50%;background:var(--pink);z-index:2;
            transform:translate(-50%,-50%)}
  .stick .pj{position:absolute;width:13px;height:13px;box-sizing:border-box;border-radius:50%;
             border:2px solid var(--green);background:transparent;box-shadow:0 0 6px var(--green);
             z-index:1;transform:translate(-50%,-50%);opacity:0}
  .stick .pj.on{opacity:1}
  .xy{font-family:'JetBrains Mono',monospace;font-size:10.5px;color:var(--texto-suave);
      text-align:center;margin-top:6px;line-height:1.5}
  .eixo{display:grid;grid-template-columns:11px 52px 1fr;align-items:center;gap:8px;
        font-family:'JetBrains Mono',monospace;font-size:10.5px;color:var(--texto-suave);height:18px}
  .eixo .g{height:6px;border-radius:3px;background:var(--panel);position:relative}
  .eixo .v{position:absolute;top:0;bottom:0;border-radius:3px;background:currentColor}
  .eixo .v.neg{right:50%}
  .eixo .v.pos{left:50%}
  .onda{height:18px;display:flex;align-items:flex-end;gap:2px;margin-bottom:5px}
  .onda i{flex:1;background:var(--cyan);border-radius:1px;display:block;opacity:.85}
  .onda.mudo i{background:var(--border-forte);opacity:.5}
  .moldura[data-bloco="microfone"] .onda{flex:1 1 18px;height:auto;min-height:18px;margin-bottom:0}
  .onda-do-mudo{display:contents}
  .onda-do-mudo.calada>.onda:not(.sem-leitura) i{background:var(--border-forte);opacity:.5}
  .onda.sem-leitura i{height:16% !important;background:var(--border-forte);opacity:.35}
  .selo-ativo,.rot .selo-som{font-size:9.5px;
              font-family:'JetBrains Mono',monospace;padding:1px 6px;
              border-radius:3px;font-weight:600;line-height:1.5}
  .selo-ativo{background:var(--border-forte);color:var(--texto-suave);
              display:inline-flex;align-items:center;gap:3px;
              vertical-align:middle}
  .selo-ativo.on{background:var(--green);color:var(--app-bg)}
  .rot .selo-ativo.no-rotulo{vertical-align:1px;margin-left:5px}
  .rot .selo-ativo.no-rotulo:has(.nada){display:none}
  .rot .selo-ativo.no-rotulo:has(.selo-palavra:empty){display:none}
  .mic-glifo{position:relative;display:inline-flex;flex:0 0 auto;width:10px;height:10px}
  .mic-glifo svg,.mudo-i svg{display:block}
  .mic-glifo svg *,.mudo-i svg *{stroke-width:3}
  .mic-glifo.cortado::after{content:'';position:absolute;left:-1.5px;top:50%;
    width:12px;height:1.5px;background:currentColor;border-radius:1px;
    transform:translateY(-50%) rotate(-45deg)}
  .vol{display:flex;align-items:center;gap:8px;height:17px}
  .vol .trilho{flex:1;height:5px;border-radius:3px;background:var(--panel);position:relative}
  .vol .cheio{position:absolute;left:0;top:0;bottom:0;border-radius:3px;background:var(--purple)}
  .vol .cheio::after{content:'';position:absolute;right:-5px;top:-4px;width:12px;height:12px;
    border-radius:50%;background:var(--purple);border:2px solid var(--app-bg)}
  .vol .n{flex:0 0 30px;text-align:right;font-family:'JetBrains Mono',monospace;
          font-size:10.5px;color:var(--fg)}
  .rot-vol{flex:0 0 46px;font-size:11px;color:var(--muted);white-space:nowrap}
  .padrao-i{height:16px;flex:0 0 auto;border-radius:5px;cursor:pointer;padding:0 6px;
            border:1px solid var(--border-forte);background:var(--panel);color:var(--fg);
            font-size:10px;line-height:14px;font-family:inherit}
  .padrao-i.on{border-color:var(--green);color:var(--green)}
  .moldura:has(.padrao-i.on) .puxa-vol{display:none}
  .moldura:has(.padrao-i.on) .vol .cheio{background:var(--green);
    width:100% !important}
  .moldura:has(.padrao-i.on) .vol .cheio::after{display:none}
  .moldura:has(.padrao-i.on) .vol .n{flex:0 0 auto;color:var(--green)}
  .mudo-i{width:16px;height:16px;flex:0 0 16px;border-radius:5px;cursor:pointer;
          border:1px solid var(--border-forte);background:var(--panel);color:var(--fg);
          font-size:10px;line-height:14px;text-align:center;padding:0;font-family:inherit;
          display:inline-flex;align-items:center;justify-content:center}
  .mudo-i[disabled]{opacity:.4;cursor:not-allowed}
  .vol[data-porque] .mudo-i{border-color:var(--border-sutil);
                            color:var(--fg);cursor:not-allowed}
  .vol[data-porque] .mudo-i:hover{border-color:var(--border-sutil);
                                  color:var(--fg)}
  .vol:not([data-porque]) .ajuda.porque{display:none}

  .rot .selo-som{background:var(--orange);color:var(--app-bg);
    vertical-align:1px;margin-left:3px}
  .rot .selo-som:has(.nada){display:none}
  .rot .selo-som:empty{display:none}

  .moldura[data-bloco="microfone"][data-apagado="sem-alvo"] .vol,
  .moldura[data-bloco="microfone"][data-apagado="sem-alvo"] .rota,
  .moldura[data-bloco="microfone"][data-apagado="sem-fonte"] .vol .trilho,
  .moldura[data-bloco="microfone"][data-apagado="sem-fonte"] .vol .n,
  .moldura[data-bloco="alto-falante"][data-apagado="sem-alvo"] .vol,
  .moldura[data-bloco="alto-falante"][data-apagado="sem-alvo"] .rota{opacity:.45}
  .moldura[data-bloco="microfone"][data-apagado="sem-alvo"] .mudo-i,
  .moldura[data-bloco="microfone"][data-apagado] .puxa-vol,
  .moldura[data-bloco="microfone"][data-apagado="sem-alvo"] .rota button,
  .moldura[data-bloco="alto-falante"][data-apagado="sem-alvo"] .puxa-vol,
  .moldura[data-bloco="alto-falante"][data-apagado="sem-alvo"] .rota button{cursor:not-allowed}

  .puxa-vol{position:absolute;left:-7px;top:50%;transform:translateY(-50%);
    width:calc(100% + 12px);height:12px;margin:0;padding:0;
    -webkit-appearance:none;appearance:none;background:transparent;cursor:pointer}
  .puxa-vol::-webkit-slider-runnable-track{height:12px;background:transparent;border:0}
  .puxa-vol::-webkit-slider-thumb{-webkit-appearance:none;appearance:none;
    width:12px;height:12px;border-radius:50%;background:transparent;border:0;
    cursor:pointer}
  .puxa-vol:focus-visible{outline:2px solid var(--purple);outline-offset:4px}
  .rota{display:flex;flex-direction:column;gap:2px;margin-top:5px}
  .rota button{flex:0 0 auto;height:17px;border-radius:5px;font-size:10.5px;white-space:nowrap;font-family:inherit;
    border:1px solid var(--border-forte);background:var(--panel);color:var(--fg);cursor:pointer}
  .rota button.on,.rota .aceso-do-mic.on>button{border-color:var(--purple);background:var(--sel-bg);color:var(--fg);font-weight:600}
  .rota.trio{gap:3px}
  .rota.trio button{height:22px;min-height:22px;white-space:nowrap;text-align:center;padding:0 9px}
  .rota .fonte-mix{display:contents}
  .rota .fonte-mix.junto button.on::after{content:"+ PC";margin-left:6px;padding:0 4px;
    border:1px solid var(--purple);border-radius:4px;font-size:9px;line-height:12px;font-weight:600;
    display:inline-block;vertical-align:1px}
  .rota.mic-modo{flex-direction:row;flex-wrap:wrap;gap:5px}
  .rota.mic-modo button{flex:1;height:19px}
  .rota.mic-modo .aceso-do-mic{display:contents}
  .mic-modo.sem-nativo button[data-mic-modo="nativo"],
  .mic-modo.sem-nativo button[data-mic-modo="nativo"]:hover{
    border-color:var(--border-sutil);background:var(--panel);
    color:var(--fg);font-weight:400;cursor:not-allowed}
  .glifos{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;justify-items:stretch}
  .gb{width:100%;height:100%;min-height:46px;display:flex;align-items:center;
      justify-content:center;color:var(--texto-suave);min-width:0}
  .gb svg{width:100%;height:auto;max-width:38px;max-height:38px}
  .gb.plast{color:var(--plastico)}
  .gb.on{color:var(--pink);filter:drop-shadow(0 0 6px rgba(255,121,198,.55))}
  .sensores{display:flex;gap:8px;margin-left:auto}
  .sensores-peca{display:grid;grid-auto-flow:column;grid-auto-columns:auto;
                 gap:6px;margin-left:auto}
  .sensores-peca .sw{
    height:17px;border-radius:6px;font-size:10.5px;font-family:inherit;cursor:pointer;

    border:1px solid var(--green);background:rgba(80,250,123,.09);color:var(--green);
    display:inline-flex;align-items:center;justify-content:center;gap:5px;padding:0 7px;
  }
  .sensores-peca .sw .p{width:6px;height:6px;border-radius:50%;background:var(--green);
                        box-shadow:0 0 6px var(--green)}
  .sensores-peca .sw.off{border-color:var(--border-forte);background:var(--app-bg);color:var(--fg)}
  .sensores-peca .sw.off .p{background:var(--border-forte);box-shadow:none}
  .sensores-peca .dica-do-giro{display:contents}
  .sensores-peca.sem-mira .sw[data-gesto="mira"],
  .sensores-peca.sem-mira .sw[data-gesto="mira"]:hover{
    border-color:var(--border-sutil);background:var(--app-bg);color:var(--fg);
    cursor:not-allowed}
  .sensores-peca.sem-mira .sw[data-gesto="mira"] .p{
    background:var(--border-sutil);box-shadow:none}
  .stick-topo{display:flex;flex-direction:column}
  .chip-virtual{display:flex;justify-content:center;margin-top:4px}
  .chip-virtual>.sw{height:17px;border-radius:6px;font-size:10.5px;font-family:inherit;
    cursor:pointer;white-space:nowrap;display:inline-flex;align-items:center;
    justify-content:center;gap:6px;padding:0 10px;
    border:1px solid var(--border-forte);background:var(--app-bg);color:var(--fg)}
  .chip-virtual>.sw .p{width:6px;height:6px;border-radius:50%;background:var(--border-forte)}
  .chip-virtual.on>.sw{border-color:var(--green);background:rgba(80,250,123,.09);color:var(--green)}
  .chip-virtual.on>.sw .p{background:var(--green);box-shadow:0 0 6px var(--green)}
  .chip-virtual>.sw.sem-mira,.chip-virtual>.sw.sem-mira:hover{
    border-color:var(--border-sutil);background:var(--app-bg);color:var(--fg);
    cursor:not-allowed}
  .chip-virtual>.sw.sem-mira .p{background:var(--border-sutil);box-shadow:none}
  .pausa-da-inclinacao{display:contents}
  .pausa-da-inclinacao.parada .chip-virtual.on>.sw{opacity:.5}
  .pausa-da-inclinacao.parada .chip-virtual.on>.sw .p{box-shadow:none}
  .chip-virtual>.sw{white-space:nowrap;height:26px;min-height:26px;line-height:1;font-size:12px;
    padding:0 8px;gap:6px;width:100%;max-width:none;box-sizing:border-box}
  .moldura.touchp .todo-sw-toque{margin-left:auto;height:17px;border-radius:6px;font-size:10.5px;
    font-family:inherit;cursor:pointer;border:1px solid var(--green);background:rgba(80,250,123,.09);
    color:var(--green);display:inline-flex;align-items:center;justify-content:center;gap:5px;
    padding:0 7px;font-weight:400}
  .moldura.touchp .todo-sw-toque .p{width:6px;height:6px;border-radius:50%;background:var(--green);
    box-shadow:0 0 6px var(--green)}
  .moldura.touchp .todo-sw-toque .t-des{display:none}
  .moldura.touchp .todo-sw-toque.off .t-lig{display:none}
  .moldura.touchp .todo-sw-toque.off .t-des{display:inline}
  .moldura.touchp .todo-sw-toque.off{border-color:var(--border-forte);background:var(--app-bg);
    color:var(--fg)}
  .moldura.touchp .todo-sw-toque.off .p{background:var(--border-forte);box-shadow:none}
  .ctl[data-conectado="nao"] .moldura.touchp .todo-sw-toque{border-color:var(--border-sutil);
    background:transparent;color:var(--fg)}
  .ctl[data-conectado="nao"] .moldura.touchp .todo-sw-toque .p{background:var(--border-sutil);
    box-shadow:none}
  .touch .todo-terca{position:absolute;top:0;bottom:0;width:33.334%;border-radius:4px}
  .touch .todo-terca:nth-child(1){left:0}
  .touch .todo-terca:nth-child(2){left:33.333%}
  .touch .todo-terca:nth-child(3){left:66.666%}
  .moldura.touchp:has(.todo-sw-toque.off) :is(.touch > *, .pontos-do-toque){opacity:.35}
  .porque-dica{display:contents}
  .touch .ponto{z-index:2}
  .moldura{padding:5px 10px 7px}
  .card-corpo > div:last-child > .moldura.leituras{padding:5px 10px 7px}
  .moldura > .sticks{column-gap:4px}
  .sensores{align-items:center;gap:10px}
  .sensores .btn{height:34px;border-radius:999px;padding:0 16px;box-sizing:border-box;
                 font:600 13.5px/1 'Space Grotesk',system-ui,sans-serif;gap:9px}
"""

GL16 = [("cross","✕"),("circle","○"),("square","□"),("triangle","△"),
        ("dpad_up","↑"),("dpad_down","↓"),("dpad_left","←"),("dpad_right","→"),
        ("l1","L1"),("r1","R1"),("l2","L2"),("r2","R2"),
        ("share","<"),("options","≡"),("ps","PS"),("touchpad","···")]


def num(v):
    return f"{v:.1f}".replace(".", ",").removesuffix(",0")


def grade(apertados):
    def um(n):
        c = " on" if n in apertados else ""
        return (f'            <span class="gb{c}" data-glifo="{n}"'
                f' data-campo="glifo-{n}" data-hef-alvo="classe">'
                f'{glifo(n, tam=38)}</span>')
    return "\n".join(um(n) for n, _ in GL16)

def onda(vals, mudo=None, lado=""):
    if not lado:
        return ('<span class="onda' + (' mudo' if mudo else '') + '">'
                + "".join(f'<i style="height:{max(v, 16)}%"></i>' for v in vals)
                + '</span>')
    barras = "".join(
        f'<i data-campo="{lado}-onda-{i}" data-hef-alvo="altura"'
        f' style="height:{max(v, 16)}%"></i>'
        for i, v in enumerate(vals))
    medidor = ('<span class="onda"'
               f' data-campo="{lado}-onda-lida" data-hef-alvo="classe"'
               ' data-hef-classe="sem-leitura" data-hef-quando="nao">'
               + barras + '</span>')
    if mudo is None:
        return medidor
    return ('<span class="onda-do-mudo' + (' calada' if mudo else '') + '"'
            f' data-campo="{campo_da_onda_calada(lado)}" data-hef-alvo="classe"'
            ' data-hef-classe="calada" data-hef-quando="sim">'
            + medidor + '</span>')


def luz_do_jogador(c):
    return tom_da_casa("#%02X%02X%02X" % player_slot_color(c["jogador"]))


ROTULO_TOUCHPAD_LIGADO = "Ligado"
ROTULO_TOUCHPAD_DESLIGADO = "Desligado"
DICA_DO_TOUCHPAD = "Toque vai ao jogo; sem suporte, move o cursor"
ROTULO_DO_CALIBRAR = "Calibrar giroscópio"
DICA_DO_CALIBRAR = "Todos parados numa superfície plana"
GOVERNA_DO_MODO_AUTOMATICO = (".card-corpo .moldura.touchp :is(.todo-sw-toque, .touch, .pontos-do-toque), "
                              ".card-corpo [data-bloco=microfone], "
                              ".card-corpo [data-bloco=alto-falante]")
DICA_DO_MODO_AUTOMATICO = "O jogo decide toque e som; o estilo do jogo ajusta"

DICA_LED_JOGADOR = ("As cinco lâmpadas do controle, no padrão do jogador: 1 no "
                    "meio para o P1, as das pontas para o P2, e assim por diante.")


ABRE_O_CARD = "Clique para abrir este controle — os outros fecham."

LUGAR_VAZIO_AQUI = "Lugar vazio: nenhum controle conectado aqui."


ROTULO_DA_MIRA_VIRTUAL = "Analógico virtual"


def chip_da_inclinacao(destino, aceso=False):
    return (f'<span class="pausa-da-inclinacao" data-campo="inclinacao-parada" '
            f'data-hef-alvo="classe" data-hef-classe="parada" '
            f'data-hef-quando="{INCLINACAO_PARADA}">'
            f'<span class="chip-virtual{" on" if aceso else ""}" data-campo="mira-lado" '
            f'data-hef-alvo="classe" data-hef-quando="{destino}">'
            f'<button class="sw" data-gesto="analogico-lado" data-lado="{destino}" '
            f'data-campo="mira-fora" data-hef-alvo="classe" data-hef-classe="sem-mira" '
            f'data-hef-quando="{MIRA_NO_NATIVO}" data-hef-atributo="aria-disabled" '
            f'data-dica="{DICA_DA_INCLINACAO[destino]}"><span class="p"></span>'
            f'{ROTULO_DA_INCLINACAO}</button></span></span>')


def sensores_da_peca(c):
    return f'''          <span class="sensores-peca" data-campo="mira-fora" data-hef-alvo="classe" data-hef-classe="sem-mira" data-hef-quando="{MIRA_NO_NATIVO}">
            <span class="dica-do-giro" data-campo="giro-dica" data-hef-alvo="atributo" data-hef-atributo="data-dica" data-dica="{DICA_DO_GIRO}"><button class="sw" data-gesto="sensor" data-sensor="giroscopio" data-campo="giro-ligado" data-hef-alvo="classe" data-hef-classe="off" data-hef-quando="DESLIGADO"><span class="p"></span>Giroscópio</button></span>
            <button class="sw" data-gesto="sensor" data-sensor="acelerometro" data-campo="accel-ligado" data-hef-alvo="classe" data-hef-classe="off" data-hef-quando="DESLIGADO" data-dica="O jogo recebe a inclinação e o chacoalhar"><span class="p"></span>Acelerômetro</button>
          </span>'''


def identidade(c, *, bat, carga=None, meio="", com_mascara=True):
    via_na_tela = palavra_do_transporte(c.get("transporte"))
    n_com_endereco = numero_do_jogador(c["jogador"])
    com_endereco = {
        **c,
        "via": via_na_tela,
        "campos": {"nome": "peca", "via": "via"},
        "quem": f'<span data-campo="quem-joga" data-hef-alvo="html">P{n_com_endereco}</span>',
    }
    return f'''          <span class="card-nome" data-campo="card-vpad" data-hef-alvo="atributo" data-hef-atributo="title"><span class="so-fechado">P{n_com_endereco}{SEPARADOR}</span>{rotulo(com_endereco, "peca")}<span class="so-vaga">Player {n_com_endereco} <span class="pt">•</span> {SEM_NINGUEM_AQUI}</span></span>
{_a_mascara(c["mascara"]) if com_mascara else ""}{meio}
{sensores_da_peca(c)}
          <span class="bat">Bateria
            <span class="trilho"><span class="cheio" data-campo="bateria-barra"
              data-hef-alvo="largura" style="width:{bat}%"></span></span>
            <span class="n" data-campo="bateria">{bat}%</span>{selo_da_carga(carga)}</span>'''


def resumo_fechado(mic_mudo):
    porque = ("Microfone calado: a luz vermelha do controle está apagada."
              if mic_mudo else "Capturando: o som que entra por este controle chega ao PC.")
    return (f'<span class="div so-fechado">·</span>\n'
            f'          <span class="leia so-fechado" title="{porque}">Microfone '
            f'{selo_do_microfone(mic_mudo)}</span>')


SELO_ATIVO = mesa_viva.selo_do_mic(False, True)
SELO_MUDO = mesa_viva.selo_do_mic(True, True)
SELO_SOM_ATIVO = mesa_viva.selo_do_alto_falante(False, True)

ATRIBUTO_DA_LUZ_DO_MIC = "data-mic-luz"
MIC_RETORNO = mesa_viva.BOTAO_MIC_RETORNO


_RAIO = ('<svg class="g-raio" viewBox="0 0 24 24" width="11" height="11"'
         ' aria-hidden="true" focusable="false">'
         '<path d="M13 2 4 14h6l-1 8 9-12h-6z" fill="currentColor"/></svg>')
_CHEIO = ('<svg class="g-cheio" viewBox="0 0 24 24" width="11" height="11"'
          ' aria-hidden="true" focusable="false">'
          '<path d="M4 12.5 9.5 18 20 6.5" fill="none" stroke="currentColor"'
          ' stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'
          '</svg>')
_ATENCAO = ('<svg class="g-atencao" viewBox="0 0 24 24" width="11" height="11"'
            ' aria-hidden="true" focusable="false">'
            '<path d="M12 3 22 20H2z" fill="none" stroke="currentColor"'
            ' stroke-width="2" stroke-linejoin="round"/>'
            '<path d="M12 9.5v4.5" fill="none" stroke="currentColor"'
            ' stroke-width="2" stroke-linecap="round"/>'
            '<circle cx="12" cy="17" r="1.15" fill="currentColor"/></svg>')

GLIFO_DA_CARGA = {"carregando": "g-raio", "cheio": "g-cheio",
                  "fora_de_faixa": "g-atencao", "erro": "g-atencao"}

_TOM_DA_CARGA = {"g-raio": "var(--green)", "g-cheio": "var(--green)",
                 "g-atencao": "var(--orange)"}

GLIFOS_DA_CARGA = _RAIO + _CHEIO + _ATENCAO


def selo_da_carga(estado):
    palavra = carga_na_tela(estado)
    titulo = f' title="{palavra}"' if palavra else ""
    marca = f' data-carga="{palavra}"' if palavra else ""
    return (f'<span class="carga" data-campo="bateria-carga"'
            f' data-hef-alvo="atributo" data-hef-atributo="title"{titulo}'
            f'><i class="carga-i" data-campo="bateria-carga"'
            f' data-hef-alvo="atributo" data-hef-atributo="data-carga"{marca}'
            f'>{GLIFOS_DA_CARGA}</i></span>')


def _so_o_desenho(svg):
    return re.sub(r"<title>.*?</title>", "", svg).replace('<svg class="gl" ', '<svg class="gl" aria-hidden="true" ', 1)


MIC_SVG = _so_o_desenho(glifo("mic", tam=10))
ALTO_SVG = _so_o_desenho(glifo("alto-falante", tam=10))
GLIFO_DO_RETORNO = _so_o_desenho(glifo("mic", tam=12))


def glifo_unico(luz: str, jogador: int) -> str:
    contorno = _CONTORNO.replace("<path ", '<path class="contorno" ', 1)
    barra = "".join(_LATERAIS)
    if A_BARRA_ACENDE_O_CONTORNO:
        contorno, barra = "", contorno + barra
    pontos = "".join(re.findall(r"<circle\b[^>]*/>", _TOQUE))
    return (f'<svg class="gl" aria-hidden="true" viewBox="{CAIXA_DO_UNICO}">{contorno}'
            f'<g class="pontos-do-toque" transform="matrix({ENCAIXE_DOS_PONTOS})">{pontos}</g>'
            f'<g class="barra-luz" data-campo="luz-cor" data-hef-alvo="cor" style="color:{luz}">{barra}</g>'
            f'<g class="led-do-jogador"><title>{DICA_LED_JOGADOR}</title>'
            f'<g class="luzinhas" data-campo="lampadas" data-hef-alvo="html" transform="matrix({LUGAR_DO_LED})">'
            f"{lampadas_do_jogador(jogador)}</g></g></svg>")
CAIXA_DO_ANALOGICO = "2 2 28 28"
GLIFO_DO_CLIQUE = {lado: recortado(_so_o_desenho(glifo(f"stick_{lado}")), CAIXA_DO_ANALOGICO, 100, 100)
                   for lado in ROTULO_DO_CLIQUE}


def clique_do_analogico(lado, apertado=False):
    rotulo = ROTULO_DO_CLIQUE[lado]
    return (f'<span class="clique{" on" if apertado else ""}" data-campo="{rotulo.lower()}" '
            f'data-hef-alvo="classe" data-hef-quando="{CLICADO % rotulo}" title="{rotulo}">'
            f'{GLIFO_DO_CLIQUE[lado]}</span>')


def selo_do_microfone(mic_mudo, *, estilo=""):
    return (f'<span class="selo-ativo{"" if mic_mudo else " on"}"{estilo}'
            f' data-campo="mic-selo" data-hef-alvo="classe" data-hef-classe="on"'
            f' data-hef-quando="{SELO_ATIVO}"'
            f'><span class="mic-glifo{" cortado" if mic_mudo else ""}"'
            f' data-campo="mic-selo" data-hef-alvo="classe"'
            f' data-hef-classe="cortado" data-hef-quando="{SELO_MUDO}"'
            f'>{MIC_SVG}</span><span class="selo-palavra" data-campo="mic-selo"'
            f'>{SELO_MUDO if mic_mudo else SELO_ATIVO}</span></span>')


DICA_MIC_TESTAR = "Ouvir a própria voz como o jogo ouve"

ROTULO_SO_OS_EFEITOS = "Canais sonoros nativos - Padrão"
MARCA_SIGLA_JUNTO = "+ PC"
DICA_SO_OS_EFEITOS = (
    "Efeitos do jogo no controle; o PC segue tocando. "
    f"Com «{MARCA_SIGLA_JUNTO}», o som do PC também toca no controle")

ROTULO_NADA_NO_CONTROLE = "Canais sonoros apenas no PC"

DICA_NADA_NO_CONTROLE = "Todo o som sai no PC; o controle fica mudo"

ROTULO_TUDO_NO_CONTROLE = "Canais sonoros apenas no DualSense"

DICA_TUDO_NO_CONTROLE = "Todo o som sai no controle; o PC fica mudo"

ROTULO_PADRAO = "Padrão"
DICA_ALTO_PADRAO = "Volume do jogo, sem ajuste"


def linha_de_volume(campo, razao=""):
    porque = f' data-porque="{razao}"' if razao else ""
    dica = f' data-dica="{razao}"' if razao else ""
    return (f'<div class="porque-dica" data-campo="{campo}" data-hef-alvo="atributo"'
            f' data-hef-atributo="data-dica"{dica}>'
            f'<div class="vol" data-campo="{campo}" data-hef-alvo="atributo"'
            f' data-hef-atributo="data-porque"{porque}>')


def sufixo_do_canal(c):
    na_mesa = bool(c.get("conectado", True))
    palavra = (mesa_viva.selo_do_alto_falante(False, True) if na_mesa
               else NADA_A_DIZER)
    return ('<span data-campo="alto-canal-porque" data-hef-alvo="atributo"'
            ' data-hef-atributo="title"><span class="selo-ativo no-rotulo'
            f'{" on" if na_mesa else ""}"'
            ' data-campo="alto-canal" data-hef-alvo="classe" data-hef-classe="on"'
            f' data-hef-quando="{SELO_SOM_ATIVO}"'
            '><span class="mic-glifo"'
            ' data-campo="alto-canal-corte" data-hef-alvo="classe"'
            f' data-hef-classe="cortado">{ALTO_SVG}</span><span class="selo-palavra" data-campo="alto-canal"'
            f' data-hef-alvo="html">{palavra}</span></span></span>')


ROTULO_VOL_MIC = "Volume do microfone deste controle"
DICA_VOL_MIC = "Quanto do microfone chega ao PC"
ROTULO_VOL_ALTO = "Volume do alto-falante deste controle"
DICA_VOL_ALTO = "Volume do alto-falante deste controle"

ROTULO_LINHA_VOLUME = "Volume"


def bloco(c, *, bat, carga=None, glifos_on, l2, r2, touch, sticks,
          touch2=None, tocando2=False,
          giro, mic_v, mic_mudo, mic_vol, alto_v, rota_nada, junto=False,
          mic_posse=False, tocando=True,
          accel=None, conectado=True,
          no_jogo=None, com_mascara=True):
    plastico = cor_da_zona(c["cor"])
    luz = luz_do_jogador(c)
    rid = f'c-{c["pref"]}'
    marca = "" if conectado else ' data-conectado="nao"'
    classe = "ctl card" if conectado else "ctl card off"
    casca = f' style="--plastico:{plastico}"' if conectado else ""

    def onde_esta(x, y, quebra=""):
        return f'{quebra} style="--hef-x:{x}%;--hef-y:{y}%"' if conectado else ""

    def anel(alvo, xy):
        lugar = onde_esta(pos(xy[0]), pos(xy[1])) if xy is not None else ""
        on = " on" if lugar else ""
        return (f'<span data-campo="{CAMPOS_DO_JOGO[alvo]}" data-hef-alvo="posicao"{lugar}>'
                f'<span class="pj{on}" data-campo="{ACENDE_O_JOGO[alvo]}" data-hef-alvo="classe" '
                f'title="{DICA_DO_PONTO_DO_JOGO}"></span></span>')
    selo_do_mic = selo_do_microfone(mic_mudo, estilo=' style="margin-left:5px"')
    regiao = regiao_do_toque(touch) if tocando else ""
    tercas = "".join(
        f'<span class="todo-terca{" on" if regiao == lado else ""}" data-campo="touch-regiao"'
        f' data-hef-alvo="classe" data-hef-quando="{lado}"></span>'
        for lado in ("esquerda", "meio", "direita"))
    ponto_on = " on" if tocando else ""
    ponto2_on = " on" if tocando2 else ""
    touch2 = touch2 or (round(100 - touch[0], 1), round(100 - touch[1], 1))
    def gx(fam, e, v, cor):
        chave, meias = f"{fam}-{e.lower()}", _meias_da_barra(cor)
        return (f'''            <div class="eixo" data-eixo="{chave}"><span>{e}</span><span data-campo="{chave}">{v}</span>
              <span class="g" data-campo="{chave}-cor" data-hef-alvo="cor" style="color:{meias[2]}"><span
                class="v neg" data-campo="{chave}-neg" data-hef-alvo="largura" style="width:{meias[0]}%"></span><span
                class="v pos" data-campo="{chave}-pos" data-hef-alvo="largura" style="width:{meias[1]}%"></span></span></div>''')
    giro_html = chr(10).join(gx("giro", e, v, cor) for e, v, cor in giro)
    accel_html = chr(10).join(gx("accel", e, v, cor) for e, v, cor in (accel or []))
    fx = f'''      <label class="faixa" for="{rid}" title="{ABRE_O_CARD if conectado else LUGAR_VAZIO_AQUI}">
{identidade(c, bat=bat, carga=carga, meio=resumo_fechado(mic_mudo), com_mascara=com_mascara)}
      </label>'''
    corpo_do_card = f'''    <div class="{classe}"{casca} data-controle="{c.get("uniq") or c["pref"]}"{marca}>
      <input class="radio-mesa" type="radio" name="mesa" id="{rid}" data-campo="card-aberto" data-hef-alvo="marcado"{" checked" if c["alvo"] else ""}>
{fx}
      <div class="corpo-cx">
      <div class="card-corpo">

        <div>
          <div class="moldura touchp">
            <div class="rot rot-linha">Touchpad
              <button class="sw todo-sw-toque" data-gesto="touchpad" data-campo="touchpad" data-hef-alvo="classe" data-hef-classe="off" data-hef-quando="DESLIGADO" data-dica="{DICA_DO_TOUCHPAD}"><span class="p"></span><span class="t-lig">{ROTULO_TOUCHPAD_LIGADO}</span><span class="t-des">{ROTULO_TOUCHPAD_DESLIGADO}</span></button></div>
            <div class="unico"><div class="desenho">
              {glifo_unico(luz, c["jogador"])}
              <div class="touch">
              {tercas}
              <span data-campo="{CAMPOS_DA_POSICAO["touch"]}" data-hef-alvo="posicao"{onde_esta(touch[0], touch[1])}><span class="ponto ponto-1{ponto_on}" data-campo="touch-ponto" data-hef-alvo="classe"></span></span>
              <span data-campo="{CAMPOS_DA_POSICAO["touch2"]}" data-hef-alvo="posicao"{onde_esta(touch2[0], touch2[1])}><span class="ponto ponto-2{ponto2_on}" data-campo="touch-ponto-2" data-hef-alvo="classe"></span></span></div></div></div>
            <div class="xy cor-da-luz"><span class="de-quem" data-campo="luz-porque" data-hef-alvo="atributo" data-hef-atributo="title" title="{DE_QUEM_E_A_LUZ}"><span data-campo="luz-hex">{luz.upper()}</span></span></div>
          </div>
        </div>

        <div>
          <div class="moldura">
            <div class="sticks">
              <div>
                <div class="stick-topo"><div class="stick-rot">Analógico<br>esquerdo</div>
                  {chip_da_inclinacao("analogico_esquerdo", aceso=no_jogo is not None)}</div>
                <div class="stick" data-stick="l">
                  {clique_do_analogico("l", "l3" in glifos_on)}
                  {anel("ana-e", no_jogo)}
                  <span class="p" data-campo="{CAMPOS_DA_POSICAO["ana-e"]}" data-hef-alvo="posicao"{onde_esta(pos(sticks[0]), pos(sticks[1]))}></span></div>
                <div class="xy" data-xy="l" data-campo="xy-l" data-hef-alvo="html">{_texto_do_xy(sticks[0], sticks[1])}</div>
              </div>
              <div>
                <div class="stick-topo"><div class="stick-rot">Analógico<br>direito</div>
                  {chip_da_inclinacao("analogico_direito")}</div>
                <div class="stick" data-stick="r">
                  {clique_do_analogico("r", "r3" in glifos_on)}
                  {anel("ana-d", None)}
                  <span class="p" data-campo="{CAMPOS_DA_POSICAO["ana-d"]}" data-hef-alvo="posicao"{onde_esta(pos(sticks[2]), pos(sticks[3]))}></span></div>
                <div class="xy" data-xy="r" data-campo="xy-r" data-hef-alvo="html">{_texto_do_xy(sticks[2], sticks[3])}</div>
              </div>
            </div>
          </div>
        </div>

        <div>
          <div class="moldura">
            <div class="glifos" data-campo="botoes" data-hef-alvo="atributo" data-hef-atributo="data-botoes">
{grade(glifos_on)}
            </div>
          </div>
        </div>

        <div>
          <div class="moldura" data-bloco="microfone"
               data-campo="mic-apagado" data-hef-alvo="atributo" data-hef-atributo="data-apagado">
            <div class="rot rot-linha" data-dica="O som deste microfone chega ao PC">Microfone
              <span class="porque-dica" data-dica="Luz acesa: microfone ligado, não que alguém esteja ouvindo">{selo_do_mic}</span>
            </div>
            {onda(mic_v, mic_mudo, "mic")}
            {linha_de_volume("mic-porque")}
              <span class="rot-vol">{ROTULO_LINHA_VOLUME}</span>
              <span class="trilho"><span class="cheio" data-campo="mic-barra"
                data-hef-alvo="largura" style="width:{mic_vol}%"></span><input class="puxa-vol" type="range" min="0" max="100" step="1" value="{mic_vol}" data-gesto="volume" data-volume="microfone" data-campo="mic-barra" data-hef-alvo="valor" aria-label="{ROTULO_VOL_MIC}" data-dica="{DICA_VOL_MIC}"></span>
              <span class="n" data-campo="mic-num">{mic_vol}</span>
              <button class="mudo-i" data-gesto="mic-retorno" data-campo="mic-retorno" data-hef-alvo="atributo" data-hef-atributo="{ATRIBUTO_DA_LUZ_DO_MIC}" data-dica="{DICA_MIC_TESTAR}" aria-pressed="false">{GLIFO_DO_RETORNO}</button>
            </div></div>
            {monta_ressalva("mic-ressalva")}

          </div>
          <div class="moldura" style="margin-top:9px" data-bloco="alto-falante"
               data-campo="alto-apagado" data-hef-alvo="atributo" data-hef-atributo="data-apagado">
            <div class="rot rot-linha">Alto-falante
              {sufixo_do_canal(c)}
              <span class="selo-som" data-campo="alto-selo" data-hef-alvo="html">{NADA_A_DIZER}</span>
            </div>
            {onda(alto_v, lado="alto")}
            {linha_de_volume("alto-porque")}
              <button class="padrao-i" type="button" data-gesto="volume-padrao" data-campo="alto-padrao" data-hef-alvo="classe" data-hef-classe="on" data-dica="{DICA_ALTO_PADRAO}">{ROTULO_PADRAO}</button>
              <span class="trilho"><span class="cheio" data-campo="alto-barra"
                data-hef-alvo="largura" style="width:{alto_v[0]}%"></span><input class="puxa-vol" type="range" min="0" max="100" step="1" value="{alto_v[0]}" data-gesto="volume" data-volume="alto-falante" data-campo="alto-barra" data-hef-alvo="valor" aria-label="{ROTULO_VOL_ALTO}" data-dica="{DICA_VOL_ALTO}"></span>
              <span class="n" data-campo="alto-num">{alto_v[0]}</span>
            </div></div>
            <div class="rota trio">
              <span class="fonte-mix{' junto' if junto and not rota_nada else ''}" data-campo="alto-junto" data-hef-alvo="classe" data-hef-classe="junto" data-hef-quando="sim"><button class="{'on' if not rota_nada else ''}" data-gesto="rota" data-rota="jogo" data-campo="alto-rota" data-hef-alvo="classe" data-hef-quando="jogo" data-dica="{DICA_SO_OS_EFEITOS}">{ROTULO_SO_OS_EFEITOS}</button></span>
              <button data-gesto="rota" data-rota="pc" data-campo="alto-rota" data-hef-alvo="classe" data-hef-quando="pc" data-dica="{DICA_TUDO_NO_CONTROLE}">{ROTULO_TUDO_NO_CONTROLE}</button>
              <button class="{'on' if rota_nada else ''}" data-gesto="rota" data-rota="nada" data-campo="alto-rota" data-hef-alvo="classe" data-hef-quando="nada" data-dica="{DICA_NADA_NO_CONTROLE}">{ROTULO_NADA_NO_CONTROLE}</button>
            </div>
          </div>
        </div>

        <div>
          <div class="moldura leituras" data-bloco="giroscopio">
            <div class="rot" data-dica="Leitura viva, em graus por segundo">Giroscópio</div>
{giro_html}
          </div>
          <div class="moldura leituras" style="margin-top:9px" data-bloco="acelerometro">
            <div class="rot">Acelerômetro</div>
{accel_html}
          </div>
          <div class="moldura gatilhos" style="margin-top:9px">
            <div class="rot">Gatilhos</div>
            <div class="gat">
              <div class="gat-linha" data-gatilho="l2"><span>L2</span>
                <span class="trilho"><span class="cheio" data-campo="l2-barra"
                  data-hef-alvo="largura" style="width:{l2*100//255}%"></span>
                  <span class="n" data-campo="l2-num">{l2} / 255</span></span></div>
              <div class="gat-linha" data-gatilho="r2"><span>R2</span>
                <span class="trilho"><span class="cheio" data-campo="r2-barra"
                  data-hef-alvo="largura" style="width:{r2*100//255}%"></span>
                  <span class="n" data-campo="r2-num">{r2} / 255</span></span></div>
            </div>
          </div>
        </div>

      </div>
      </div>
    </div>'''
    return corpo_do_card if conectado else _so_o_travessao(corpo_do_card)


_CAMPO_DE_TEXTO = re.compile(
    r"<(?P<tag>[a-z]+)(?P<atributos>[^>]*\sdata-campo=\"[^\"]*\"[^>]*)>"
    r"(?P<dentro>[^<]*)</(?P=tag)>")

_TAG_COM_CAMPO = re.compile(r"<[a-z]+[^>]*\sdata-campo=\"[^\"]*\"[^>]*>")

_TAG_QUE_PINTA_ATRIBUTO = re.compile(
    r"<[a-z]+[^>]*\sdata-hef-alvo=\"atributo\"[^>]*>")
_NOME_DO_ATRIBUTO = re.compile(r"\sdata-hef-atributo=\"([^\"]+)\"")

_TAG_QUE_PINTA_CLASSE = re.compile(
    r"<[a-z]+[^>]*\sdata-hef-alvo=\"classe\"[^>]*>")
_NOME_DA_CLASSE = re.compile(r"\sdata-hef-classe=\"([^\"]+)\"")
_O_CLASS = re.compile(r"\sclass=\"([^\"]*)\"")


def _so_o_travessao(html_do_card: str) -> str:
    trocados = 0

    def trocar(m: "re.Match[str]") -> str:
        nonlocal trocados
        if "data-hef-alvo=" in m["atributos"]:
            return m.group(0)
        trocados += 1
        return f'<{m["tag"]}{m["atributos"]}>{_VAZIO}</{m["tag"]}>'

    saida = _CAMPO_DE_TEXTO.sub(trocar, html_do_card)
    de_texto = [t for t in _TAG_COM_CAMPO.findall(html_do_card)
                if "data-hef-alvo=" not in t]
    if trocados != len(de_texto):
        raise SystemExit(
            f"ERRO no lugar vazio: {len(de_texto)} endereço(s) de texto no "
            f"cartão e só {trocados} viraram travessão. Um deles deixou de ser "
            f"folha — o lugar vazio nasceria mostrando o número do mockup.")

    def apagar_atributo(m: "re.Match[str]") -> str:
        tag = m.group(0)
        nome = _NOME_DO_ATRIBUTO.search(tag)
        if not nome:
            return tag
        return re.sub(rf'\s{re.escape(nome.group(1))}="[^"]*"', "", tag, count=1)

    def apagar_o_aceso(m: "re.Match[str]") -> str:
        tag = m.group(0)
        nome = _NOME_DA_CLASSE.search(tag)
        acesa = nome.group(1) if nome else "on"
        return _O_CLASS.sub(
            lambda c: ' class="{}"'.format(
                " ".join(k for k in c.group(1).split() if k != acesa)),
            tag, count=1)

    return _TAG_QUE_PINTA_CLASSE.sub(
        apagar_o_aceso, _TAG_QUE_PINTA_ATRIBUTO.sub(apagar_atributo, saida))


PARADO = [("X", "  +0.0", "left:50%;width:1%;background:var(--border-forte)"),
          ("Y", "  +0.0", "left:50%;width:1%;background:var(--border-forte)"),
          ("Z", "  +0.0", "left:50%;width:1%;background:var(--border-forte)")]

ESTADO = {
  "p1": dict(bat=100, carga="cheio",
    mic_vol=80, glifos_on={"cross", "dpad_up", "l2"},
    l2=200, r2=40, touch=(62, 44), sticks=(60, 200, 180, 90),
    no_jogo=(110, 200),
    giro=[("X", "+143.2", "left:50%;width:22%;background:var(--red)"),
          ("Y", "−412.0", "left:12%;width:38%;background:var(--green)"),
          ("Z", " +22.8", "left:50%;width:4%;background:var(--cyan)")],
    accel=[
          ("X", " +0.105", "left:50%;width:3%;background:var(--cyan)"),
          ("Y", " +0.976", "left:50%;width:24%;background:var(--green)"),
          ("Z", " +0.170", "left:50%;width:4%;background:var(--cyan)"),
    ],
    mic_v=[22, 48, 72, 95, 64, 38, 52, 80, 44, 26, 58, 88, 40, 20], mic_mudo=False,
    alto_v=[100, 88, 64, 92, 76, 54, 82, 96, 70, 48, 86, 60, 74, 90], rota_nada=False, junto=True),

  "p2": dict(bat=64, carga="carregando", mic_vol=0,
    glifos_on=set(), tocando=False,
    l2=0, r2=0, touch=(50, 50), sticks=(128, 128, 128, 128),
    giro=PARADO,
    accel=[
          ("X", " −0.032", "left:49%;width:1%;background:var(--cyan)"),
          ("Y", " +0.998", "left:50%;width:25%;background:var(--green)"),
          ("Z", " +0.041", "left:50%;width:1%;background:var(--cyan)"),
    ],
    mic_v=[4, 6, 5, 4, 6, 5, 4, 5, 6, 4, 5, 4, 6, 5], mic_mudo=True,
    alto_v=[70, 52, 66, 44, 72, 58, 48, 64, 54, 70, 46, 60, 50, 68], rota_nada=True),

  "p3": dict(bat=31, carga="descarregando",
    mic_vol=60, glifos_on={"circle"},
    l2=0, r2=18, touch=(38, 71), sticks=(128, 128, 141, 122),
    giro=[("X", " +11.4", "left:50%;width:3%;background:var(--cyan)"),
          ("Y", "  −6.2", "left:48%;width:2%;background:var(--cyan)"),
          ("Z", "  +2.0", "left:50%;width:1%;background:var(--cyan)")],
    accel=[
          ("X", "      —", "left:50%;width:0%"),
          ("Y", "      —", "left:50%;width:0%"),
          ("Z", "      —", "left:50%;width:0%"),
    ],
    mic_v=[18, 30, 22, 41, 28, 19, 35, 24, 30, 20, 38, 26, 22, 31], mic_mudo=False,
    alto_v=[55, 40, 62, 48, 58, 36, 50, 44, 60, 38, 52, 46, 42, 56], rota_nada=False),

  "p4": dict(bat=88, carga="fora_de_faixa",
    mic_vol=75, glifos_on={"triangle", "r1"},
    l2=12, r2=255, touch=(50, 50), sticks=(128, 128, 96, 128),
    giro=[("X", "  −8.6", "left:48%;width:2%;background:var(--cyan)"),
          ("Y", " +30.5", "left:50%;width:6%;background:var(--green)"),
          ("Z", "  +1.1", "left:50%;width:1%;background:var(--cyan)")],
    accel=[
          ("X", " +0.412", "left:50%;width:10%;background:var(--orange)"),
          ("Y", " +0.884", "left:50%;width:22%;background:var(--green)"),
          ("Z", " −0.201", "left:45%;width:5%;background:var(--cyan)"),
    ],
    mic_v=[5, 4, 6, 5, 4, 5, 6, 4, 5, 6, 4, 5, 4, 6], mic_mudo=True,
    alto_v=[80, 66, 74, 58, 84, 62, 70, 76, 54, 68, 60, 78, 64, 72], rota_nada=False),
}

_VAZIO = "—"

def _a_mascara(mascara):
    return (f'          <span class="div">·</span>\n'
            f'          <span><b data-campo="mascara">'
            f'{mascara}</b></span>')


BLOCOS = "\n".join(
    bloco(c, conectado=c.get("conectado", True), **ESTADO[c["pref"]])
    for c in MESA)
BLOCOS_SEM_A_MASCARA = "\n".join(
    bloco(c, conectado=c.get("conectado", True), com_mascara=False, **ESTADO[c["pref"]])
    for c in MESA)

ALTURA_DO_CARD = 267
FECHADOS = len(CONECTADOS) - 1
VAZIOS = len(MESA) - len(CONECTADOS)
ALTURA_VAZIA = 24

VISIVEL = 461
PAD_DO_CORPO = 24
ALTURA_FECHADA = 34
GAP_ENTRE = 9
LARG_BATERIA = 240
LARG_SW = 119.3
ALT_SW = 26
LARG_PAR_SENSORES = 246.6
X_PAR_SENSORES = (992.4, 1119.7)
VAO_ANTES_P3 = 103.2
VAO_DEPOIS_P3 = 108
VAO_DEPOIS_P1 = 270.8
CUSTO_HEFESTO_ON = 91.7
CUSTO_GIRO_RAJADAS = 168.8

PARA_O_CARD = (VISIVEL - PAD_DO_CORPO - FECHADOS * ALTURA_FECHADA
               - VAZIOS * ALTURA_VAZIA - (len(MESA) - 1) * GAP_ENTRE)
assert PARA_O_CARD >= ALTURA_DO_CARD, (
    f"a mesa de {len(MESA)} não cabe: o card aberto precisa de {ALTURA_DO_CARD}px "
    f"e sobram {PARA_O_CARD}px depois de {FECHADOS} linhas fechadas")
ALTURA_EM_TODOS = len(MESA) * ALTURA_DO_CARD + (len(MESA) - 1) * GAP_ENTRE
ROLA_EM_TODOS = ALTURA_EM_TODOS - (VISIVEL - PAD_DO_CORPO)

def _aberto(sufixo=""):
    return (f".ctl:has(> input:checked){sufixo},\n"
            f"  body:has(#c-todos:checked) .ctl{sufixo}")


def _fechado_de_vez(sufixo=""):
    return (f".ctl.off:has(> input:checked){sufixo},\n"
            f"  body:has(#c-todos:checked) .ctl.off{sufixo}")


_CHIPS = ["c-todos"] + [f'c-{c["pref"]}' for c in MESA]


def _chips_acesos_com(radio):
    acesos = _monta_modulo.acesos_da_fita(radio[2:], MESA, escolhe=True)
    return [r for r in _CHIPS if r[2:] in acesos]


CHIP_ACESO = ",\n  ".join(
    f'body:has(#{radio}:checked) .chip[for="{aceso}"]'
    for radio in _CHIPS for aceso in _chips_acesos_com(radio))

CSS_DA_CARGA = "".join(
    f'  .bat .carga-i[data-carga="{carga_na_tela(estado)}"] .{classe}'
    f"{{display:block;color:{_TOM_DA_CARGA[classe]}}}\n"
    for estado, classe in GLIFO_DA_CARGA.items()
    if carga_na_tela(estado)
)

def _css_da_familia_dos_botoes() -> str:
    regras = []
    for familia, letras in mesa_viva.LETRAS_DA_FACE.items():
        for botao, letra in letras.items():
            alvo = f'.glifos[data-botoes="{familia}"] .gb[data-glifo="{botao}"]'
            regras.append(f'  {alvo} svg{{display:none}}\n'
                          f'  {alvo}::before{{content:"{letra}"}}\n')
    return (
        '  .glifos[data-botoes] .gb[data-glifo]::before{font-weight:700;font-size:22px;\n'
        "    line-height:1}\n" + "".join(regras)
    )


CSS += _css_da_familia_dos_botoes()

CSS += f"""
{CSS_DA_CARGA}  .faixa{{--larg-bateria:{LARG_BATERIA}px}}
  {REGRA_DAS_POSICOES}
  {_aberto()}{{height:auto;flex:0 0 auto;padding-bottom:12px;
    background:linear-gradient(0deg,var(--sel-bg),var(--sel-bg)),var(--panel)}}
  {_aberto(" > .faixa")}{{flex:0 0 var(--h-acao);margin:10px 14px 0;padding:0 11px;
    border:1px solid var(--border-sutil);border-radius:7px;background:var(--app-bg);
    flex-wrap:wrap;white-space:normal}}
  {_aberto(" > .corpo-cx")}{{flex:0 0 auto;height:auto;overflow:visible;visibility:visible;
    display:flex;flex-direction:column}}
  {_aberto(" > .corpo-cx > .card-corpo")}{{flex:0 0 auto}}
  .miolo > .quadro.estica{{flex:0 1 auto}}
  {_aberto(" .so-fechado")}{{display:none}}
  .so-aberto{{display:none}}
  {_aberto(" .so-aberto")}{{display:inline}}
  {_aberto(" .card-nome")}{{max-width:340px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
  {_fechado_de_vez()}{{height:{ALTURA_VAZIA}px;flex:0 0 auto;padding-bottom:0;
    background:transparent}}
  {_fechado_de_vez(" > .faixa")}{{flex:1;margin:0;padding:0 26px;
    border:0;border-radius:0;background:transparent;
    flex-wrap:nowrap;white-space:nowrap}}
  {_fechado_de_vez(" > .corpo-cx")}{{flex:0 0 0;height:0;overflow:hidden;
    visibility:hidden;display:block}}
  {_fechado_de_vez(" .so-fechado")}{{display:inline}}
  {_fechado_de_vez(" .so-aberto")}{{display:none}}
  .so-vaga{{display:none}}
  .ctl.off > .faixa > :not(.card-nome){{display:none !important}}
  .ctl.off .card-nome > :not(.so-vaga){{display:none !important}}
  .ctl.off .card-nome > .so-vaga{{display:inline !important}}
  {CHIP_ACESO}{{background:var(--sel-bg);color:var(--fg);font-weight:600}}
  .fita label.chip{{cursor:pointer}}
  .nota li.foi{{color:var(--fg);border-left:2px solid var(--border-forte);
    padding-left:9px;list-style:none;margin-left:-16px}}
  .mudo-i[{ATRIBUTO_DA_LUZ_DO_MIC}="{MIC_RETORNO}"]{{
    border-color:var(--green);color:var(--green)}}
"""

GLIFO_DO_CALIBRAR = re.sub(r"<title>.*?</title>", "", glifo("giroscopio", tam=15))
GESTO_DA_ABA = _monta_modulo.GESTO_DA_FITA


def abas_dos_controles(mesa=None):
    linhas = []
    for c in (MESA if mesa is None else mesa):
        pref = c["pref"]
        cheio = c.get("conectado", True)
        via = str(c.get("transporte") or "").lower() if cheio else ""
        nome = str(c.get("nome") or "") if cheio else ""
        dica = (f' data-dica="{nome} · {palavra_do_transporte(c.get("transporte"))}"' if cheio
                else "")
        clique = (f'for="c-{pref}" role="tab" data-gesto="{GESTO_DA_ABA}"' if cheio
                  else 'role="tab" aria-disabled="true"')
        linhas.append(
            f'          <label class="aba-ctl{"" if cheio else " off"}" {clique} '
            f'data-pref="{pref}" data-controle="{pref}">'
            f'<span class="aba-dentro" data-campo="aba-dica" data-hef-alvo="atributo" '
            f'data-hef-atributo="data-dica"{dica}>'
            f'<span class="n-jog">{numero_do_jogador(c["jogador"])}</span>'
            f'<span class="aba-nome" data-campo="aba-nome" data-hef-alvo="html">{nome}</span>'
            f'<span class="via-g" data-campo="aba-via" data-hef-alvo="atributo" '
            f'data-hef-atributo="data-via" data-via="{via}"></span></span></label>')
    linhas.append(f'          <span class="abas-ext" data-campo="abas-externos" data-hef-alvo="html">'
                  f'{_monta_modulo.NADA_A_DIZER}</span>')
    return ('        <div class="abas-ctl" role="tablist">\n'
            + "\n".join(linhas) + "\n        </div>")


CALIBRAR_AO_LADO_DO_AUTOMATICO = (
    f'<a class="btn nativo-nao" href="calibrar-sensores.html" data-dica="{DICA_DO_CALIBRAR}">'
    f'{GLIFO_DO_CALIBRAR}{ROTULO_DO_CALIBRAR}</a>')


def _miolo(blocos, depois="", abas=None):
    return f'''
    <div class="quadro estica">
      <div class="quadro-topo">
        <span class="quadro-titulo" data-dica="Clique num controle para abrir">Dispositivos conectados</span>
        <span class="sensores">
          {CALIBRAR_AO_LADO_DO_AUTOMATICO}
          {_monta_modulo.modo_auto(GESTO_DO_MODO, False, GOVERNA_DO_MODO_AUTOMATICO, DICA_DO_MODO_AUTOMATICO)}{_monta_modulo.vaga_da_extensao(GESTO_DO_MODO, GOVERNA_DO_MODO_AUTOMATICO)}
        </span>
      </div>
      <div class="quadro-corpo">
{abas if abas is not None else '        <input class="radio-mesa" type="radio" name="mesa" id="c-todos">'}
{blocos}{depois}
      </div>
    </div>
'''


MIOLO = _miolo(BLOCOS)
VAGA_DOS_EXTERNOS = (
    f'\n    <div class="ext-vaga" data-campo="externos" data-hef-alvo="html">'
    f'{_monta_modulo.NADA_A_DIZER}</div>')
MIOLO_SEM_A_MASCARA = _miolo(BLOCOS_SEM_A_MASCARA, VAGA_DOS_EXTERNOS, abas_dos_controles())


LEGENDA = f'''<div class="nota">
  <h2>O que muda em 15/10 (desenho)</h2>
  <ul>
    <li><b>O touchpad liga e desliga em cada controle.</b> O botão do alto do quadro diz <b>{ROTULO_TOUCHPAD_LIGADO}</b> ou <b>{ROTULO_TOUCHPAD_DESLIGADO}</b>, e a escolha é daquele controle. Desligado, a superfície esmaece: dentro do jogo o toque não chega a ele; fora do jogo o cursor segue valendo. Os botões «Cursor» e «Botões» e a frase do número de toques saíram, e a superfície acende o terço onde o dedo está.</li>
    <li><b>A Mira virtual mora embaixo de cada analógico</b>, num botão só, com o lado na dica. Clicar no aceso desliga. O botão do cabeçalho do cartão saiu.</li>
    <li><b>O alto-falante tem três botões, um por linha</b>: {ROTULO_SO_OS_EFEITOS}, {ROTULO_TUDO_NO_CONTROLE} e {ROTULO_NADA_NO_CONTROLE}. O quarto saiu da tela.</li>
    <li><b>O Microfone fica só com o Volume.</b> A linha do Ganho saiu do desenho.</li>
    <li><b>Nenhum «?» na aba</b>: cada explicação virou uma dica curta, no próprio botão.</li>
    <li><b>O botão do canto do alto agora é {ROTULO_DO_CALIBRAR}</b>, ao lado do Modo automático, que esmaece o toque, o microfone e o alto-falante enquanto o jogo decide.</li>
  </ul>
  <h2>O que muda em 06/10 (desenho)</h2>
  <ul>
    <li class="foi"><b>«Mira Virtual» virou «{ROTULO_DA_MIRA_VIRTUAL}»</b>, e o chip embaixo de cada analógico virou <b>«{ROTULO_DA_INCLINACAO}»</b>: o do cabeçalho liga, o de baixo escolhe o analógico. Com o do cabeçalho apagado, os dois de baixo ficam cinza.</li>
  </ul>
  <h2>O que mudou em 07/10</h2>
  <ul>
    <li><b>O título do cartão aberto diz quem joga</b>, como você escolheu: o <b>nome</b> que você deu ao controle na aba Conexões, e o <b>«P1»</b> só quando ele não tem nome (por exemplo, «Sala • Galactic Purple • BT»). No «Todos», cada cartão diz o seu, na ordem dos jogadores. A tira fechada continua com o próprio «P1 •». O número, onde aparece, agora segue o do jogo: o cabeçalho, as lâmpadas e a fita dizem o mesmo.</li>
  </ul>
  <h2>O que mudou em 03/10</h2>
  <ul>
    <li><b>Os botões «Virtual» e «Nativo» do Microfone saíram</b>, como você decidiu: a opção Nativo ou Virtual deixa de ser escolha na interface. Todo controle tem o microfone e o alto-falante dele, no cabo e no BT, e o microfone do computador (uma webcam, por exemplo) continua o padrão quando você não escolheu outro. O 🎙 continua ligando e calando.</li>
  </ul>
  <h2>O que mudou em 24/09</h2>
  <ul>
    <li class="foi"><b>Cada controle ganhou o botão «{ROTULO_DA_MIRA_VIRTUAL}»</b>, ao lado de <b>Giroscópio</b> e <b>Acelerômetro</b>, como você pediu: um botão Mira Virtual ao lado de Giroscópio e Acelerômetro. Aceso, virar aquele controle move o <b>analógico direito</b> dele — e só dele. Ele nasce <b>apagado</b>, a dica era a sua frase, e o <b>Giroscópio</b> não mudou. Uma coisa muda com a mira acesa no modo <b>Virtual</b>: o jogo deixa de receber o giro daquele controle como giroscópio e passa a recebê-lo só pelo analógico direito, para a câmera não andar em dobro. O quanto um gesto anda e o «Ignorar tremor até» ficam na tela <b>Calibrar sensores de movimento</b>.</li>
    <li class="foi"><b>A dica do Giroscópio muda quando a {ROTULO_DA_MIRA_VIRTUAL} está acesa</b> naquele controle, como você escolheu: passa a dizer <i>«{DICA_DO_GIRO_COM_A_MIRA}»</i> Com a Mira apagada, continua a de sempre, e cada controle diz a sua.</li>
    <li class="foi"><b>No modo nativo o botão «{ROTULO_DA_MIRA_VIRTUAL}» fica cinza e não grava</b>, como você escreveu: fora o Nativo, todo o resto tem Mira Virtual. Com o <b>Sony DualSense</b> e o <b>Xbox</b> ele funciona, no USB e no BT, nos quatro controles. O «Só enquanto eu segurar» e o «Inverter» entraram na tela <b>Calibrar sensores de movimento</b>.</li>
    <li class="foi"><b>Na Navegação, a {ROTULO_DA_MIRA_VIRTUAL} acesa move o cursor.</b> Virar aquele controle anda o ponteiro, com a mesma sensibilidade, o mesmo «Ignorar tremor até», o «Só enquanto eu segurar» e o «Inverter». Vale nos quatro controles, no USB e no BT, e dois controles com a mira acesa somam o movimento. A dica do <b>Giroscópio</b> passa a dizer <i>«{DICA_DO_GIRO_NO_CURSOR}»</i></li>
    <li class="foi"><b>Com o Giroscópio desligado, o cartão não diz mais que o giro está indo para o jogo.</b> E no <b>Modo nativo</b> a <b>Barra de luz</b> mostra a cor que está no controle, e não mais «Jogo»: quem pinta a barra continua sendo o Hefesto.</li>
    <li class="foi"><b>O botão cinza avisa o leitor de tela</b>: o «{ROTULO_DA_MIRA_VIRTUAL}» no modo nativo é anunciado como indisponível. Na tela, nada mudou de lugar.</li>
    <li class="foi"><b>O quarto botão do alto-falante voltou</b> — <b>{ROTULO_TUDO_NO_CONTROLE}</b> —, como você pediu: o quarto botão volta, encaixado sem quebrar o layout vertical, e com o mockup antes. Ele manda todo o som do PC para o alto-falante daquele controle e deixa o PC em silêncio. Vale para um controle por vez: o último clique decide, e clicar no de outro controle passa o som para ele. Para caber sem o cartão crescer, os dois de baixo dividem a mesma linha — um é o espelho do outro — e o rótulo do <b>Alto-falante</b> ficou da altura do rótulo do <b>Microfone</b>.</li>
    <li class="foi"><b>«TV» virou «PC» nos botões do alto-falante</b>, como você decidiu: quem usa fone ou monitor não tem televisão. Os três de antes passaram a dizer <b>{ROTULO_SO_OS_EFEITOS}</b>, <b>Efeitos do jogo e áudio do PC no controle</b> e <b>{ROTULO_NADA_NO_CONTROLE}</b>, e o que cada um faz não mudou.</li>
    <li class="foi"><b>O «?» do Microfone diz o que o 🎙 faz hoje</b>: ele liga o retorno, e você se ouve como o jogo te ouve. A frase de antes dizia que ele calava o microfone e apagava a luz vermelha, e isso deixou de ser verdade em 21/09 — quem cala é o botão do próprio controle.</li>
  </ul>

  <h2>O que mudou em 20/09</h2>
  <ul>
    <li class="foi"><b>Os dois primeiros botões do alto-falante ganharam os nomes que você escreveu</b> — <b>Efeitos do Jogo no Controle, Áudio da TV na TV</b> e <b>Efeitos do Jogo e Áudio da TV no Controle</b>. Em 24/09 «TV» virou «PC» nos dois, por decisão sua. Você derrubou o enunciado anterior e o que você derrubou era conceito, não palavra: o termo «jogo» não serve para o canal próprio dos efeitos do controle, porque o HDMI também recebe som do jogo. Os dois não são duas fontes — são dois modos do <b>mesmo</b> alto-falante: um deixa entrar só o que o jogo endereçar a este controle, o outro derrama tudo o que a máquina toca, sem tirar o som do PC.</li>
    <li class="foi"><b>A fileira empilhou, e o cartão não cresceu por isso.</b> Os nomes não cabem lado a lado na coluna onde a fileira vive, então os três botões passaram a ficar um sobre o outro — e os pixels que isso custaria voltaram das alturas vizinhas (o par do microfone, o botão de calar, os dois dos sensores e o respiro das molduras). O cartão ficou <b>mais baixo</b> do que era, e agora existe uma régua que reprova qualquer mudança futura que o faça crescer. Em 24/09, com o quarto botão, os dois de baixo passaram a dividir uma linha.</li>
    <li class="foi"><b>O terceiro botão ganhou o nome que você escreveu</b> — <b>Tudo na TV e Nada no Controle</b> —, e ganhou porque o <b>ato</b> mudou primeiro. Ele esperou dois dias: o nome descrevia o oposto do que o botão fazia, e pôr o nome novo sem trocar o ato seria a mentira que esta tela existe para não contar. Ele faz os dois lados do próprio nome: devolve todo o som ao PC <b>e</b> tira o alto-falante deste controle do caminho. Em 24/09 ele passou a se chamar <b>{ROTULO_NADA_NO_CONTROLE}</b>.</li>
  </ul>

  <h2>O que mudou em 11/09</h2>
  <ul>
    <li class="foi"><b>Os três botões do alto-falante passaram a dizer DE ONDE O SOM SAI</b> — decisão sua, depois da sua pergunta, se há diferença real entre Todo o som do PC e Ouvir Juntos. Tem, e era a única coisa que os separava: um deixa a TV tocando, o outro a cala. Nenhum dos dois nomes dizia isso, e você leu um pelo outro. Os dois primeiros nomes daquele dia saíram em 20/09, com as palavras que você escreveu; o ato de cada botão não mudou em nenhuma das duas vezes.</li>
  </ul>

  <h2>O que mudou em 31/08</h2>
  <ul>
    <li class="foi"><b>O <code>Liberar</code> do microfone saiu desta tela — decisão sua, mantida depois que o motivo da decisão caiu.</b> Ele estava aqui e devolvia ao <b>botão físico do controle</b> o comando do mudo. Olhando a tela, você viu que esse botão Liberar no microfone não existe. A RETOMADA de 30/08 anotou isso como <i>"não existe em lugar nenhum"</i> e mandou tirá-lo — e essa generalização é <b>falsa</b>: o daemon aceita <code>mic.set {{muted: null}}</code> (<code>daemon/ipc_server.py:32</code>), que é a devolução. O fato foi medido e levado a você em 31/08 e <b>você manteve a decisão</b>: ele fica fora da tela nova, mesmo existindo no produto. <b>O preço, dito inteiro:</b> quem clicar no <b>🎙</b> daqui <b>assume</b> o mudo, e o botão do controle para de valer; a volta não existe por esta tela — o botão do plástico volta a valer reiniciando o Hefesto — e é isso que a dica do 🎙 passou a dizer, no lugar de mandar clicar num botão ausente. Os três testes que mediam este botão viraram <b>lápide</b> em <code>tests/unit/test_regua_de_tela_a_aba_controles.py</code>; se ele voltar, eles voltam inteiros do <code>git log</code>.</li>
    <li><b>Esta legenda anunciava o botão de cima como novidade — dois dias depois de ele sair da tela.</b> É o defeito que esta aba existe para não cometer, virado para dentro: <i>a prosa afirmando o que o produto não faz</i>. Agora o gerador <b>para</b> se a legenda citar um rótulo que o desenho não escreve, e só um <code>&lt;li class="foi"&gt;</code> — a lápide, o item recuado aqui em cima — tem licença de nomear o que saiu. A mesma régua recusa título com data relativa: foi um <i>"hoje"</i> num <code>&lt;h2&gt;</code> que envelheceu calado.</li>
  </ul>

  <h2>O que mudou em 30/08</h2>
  <ul>
    <li><b>O modo do microfone são DOIS, e eles desceram para baixo do slider</b> — suas duas ordens de 31/08: o Desligado sai (desligado é o slider no zero), e os botões Virtual e Nativo ficam embaixo do slider, como os de Sons do Jogo e Todo o som do PC. Agora são a <b>mesma fileira</b> que o alto-falante usa — mesma classe, mesma altura, mesmo gesto.<br><b>Em 30/08 eles eram TRÊS e moravam na linha do rótulo</b>, e o motivo era orçamento: como fileira embaixo custariam 42 px e o card estouraria a caixa. Com o "Desativado" fora sobraram dois, e o preço ficou pagável — mas ele existiu: a coluna do som foi de 236 para 269 px, e as duas fileiras de escolha passaram de 36 para <b>30 px</b> de altura para o card caber. É a mesma faixa do chip da fita, e as duas continuam iguais entre si.</li>
    <li><b>O acelerômetro passou a aparecer na tela</b>, com os três eixos e a unidade em <b>g</b>, embaixo do giroscópio e na <b>mesma moldura</b> — que por isso passou a se chamar <b>Sensores</b>. <b>Em 31/08 a moldura virou DUAS</b>, por ordem sua — três: uma do Giroscópio, outra do Acelerômetro e outra dos gatilhos —, e as unidades (<i>°/s</i> e <i>g</i>) saíram dos rótulos junto. Coube sem custo: a coluna continua nos mesmos px. É a resposta à pergunta que a legenda de 29/08 deixou aberta (<i>vale ler?</i>): vale, e os números do P1 no desenho são <b>medidos</b> no daemon vivo — X +0,105 · Y +0,976 · Z +0,170, que dão <b>0,996 g</b>, a gravidade.</li>
  </ul>

  <h2>O que mudou em 29/08</h2>
  <ul>
    <li><b>Os botões do som passaram a existir.</b> O <b>🎙</b> e o <b>♪</b> tinham cara de botão — o cursor virava mãozinha — e <b>não tinham nada atrás</b>: nenhum clique chegava ao programa. Medido: dois cliques neles produziram <b>zero</b>, enquanto os de rota, ao lado, respondiam. Naquele dia passaram a responder <b>três</b>; hoje são <b>dois</b>, porque o terceiro saiu em 31/08 (acima). E o <b>♪</b> acende quando o alto-falante está mudo — o dado sempre esteve chegando e a tela não o lia.</li>
    <li><b>A dica do 🎙 estava errada, e a correção ficou.</b> A dica dizia que o 🎙 <i>"é o mesmo que apertar o botão do controle"</i>, e não é: clicar ali faz o Hefesto <b>tomar</b> o comando do mudo, e o botão do aparelho para de valer. A dica de hoje diz esse preço — é a informação que a antiga escondia.</li>
    <li><b>Os analógicos estavam mentindo de dois jeitos.</b> (1) No fim do curso — analógico todo à esquerda ou todo para cima — o valor <b>0</b> era trocado por <b>128</b>, o centro: a bolinha <b>pulava de volta ao meio</b> no talo. (2) A bolinha era posicionada pelo <b>canto</b> e não pelo <b>centro</b>, então em repouso a bolinha nascia <b>4,7 px</b> abaixo e à direita da cruz — como se cada eixo tivesse 12,5 unidades presas. Agora o desvio em repouso é <b>0,19 px</b> e os dois extremos são simétricos.</li>
    <li><b>O motivo que eu te dei para o acelerômetro não estar na tela era falso.</b> Eu escrevi aqui que <b>"o aparelho não entrega esse dado"</b>. Ele entrega. Medido nos seus dois controles: o mesmo nó de sensor publica os três eixos do acelerômetro a <b>250 leituras por segundo</b>, calibrados, e a conta fecha na gravidade — <b>0,996 g</b> num controle e <b>0,993 g</b> no outro, contra 1 g de referência. Os dois estavam em <b>poses diferentes</b> (25° de diferença), então não é número decorado, é leitura. Quem não lia era o <b>Hefesto</b>: o dado chegava até a linha que o descarta. A pergunta que ficou — <i>vale ler?</i> — foi respondida no dia seguinte, e o campo está na tela desde 30/08.</li>
    <li><b>O touchpad passou a dizer alguma coisa.</b> Ele é um retângulo que só mostra um ponto <b>enquanto o dedo está lá</b> — e medindo 238 leituras dos seus dois controles, o dedo estava lá em <b>zero</b> das leituras. Ele nunca mostrava nada. Agora o canto diz <b>Sem toque</b> ou <b>1 toque</b> — a palavra do produto, a mesma que a janela de hoje escreve (<code>sensor_widgets.texto_toques</code>), por decisão sua de 02/09. E a superfície ganhou a <b>proporção do sensor de verdade</b> (16:9, que é o 1920×1080 do touchpad): a superfície estava 41% esticada na vertical, e com isso a posição do dedo.</li>
    <li class="foi"><b>O LED do jogador virou campo</b>, com rótulo e moldura próprios, embaixo da Barra de luz — as cinco lâmpadas no padrão do controle. Ele nasceu ontem como uma <b>linha espremida</b> dentro da moldura da Barra de luz (13 px num campo de 75) e agora é o <b>terceiro campo</b> da coluna. Com ele ali, <b>o número do jogador saiu do título do card</b>, como você pediu. Ele <b>continua nas linhas fechadas</b>, e isso é de propósito: linha fechada não tem lâmpada, e sem o número não sobraria quem aquele controle é. <i>(Nota de 07/10: o título aberto voltou a dizer quem joga, pelo nome; o «P1» só aparece nele sem nome. Nota de 22/12: o rótulo e a moldura próprios saíram; o LED mora no desenho único do touchpad, embaixo da barra de luz.)</i></li>
    <li><b>O touchpad tinha voltado a esticar, e agora ele não estica mais.</b> Ontem a superfície ganhou a proporção do sensor como <b>piso</b>, não como regra — e com um piso a superfície virou a esponja da coluna: medido hoje com os seus controles, <b>148 × 203</b>, que são <b>2,4 vezes</b> a altura que 148 px de largura pedem num sensor 16:9. A correção de anteontem tinha derrubado 41% de esticada e o piso devolveu 145%. Agora a superfície é <b>148 × 83</b> com quantos controles houver, e quem cresce são a <b>cor</b> da barra e o <b>campo</b> do LED, que não têm proporção a respeitar.</li>
    <li><b>O maior buraco da tela fechou: eram 181 px.</b> Entre o eixo Z do giroscópio e o L2 havia um vazio do tamanho de meio card, e ele não era desenho — era <b>resto</b>: o L2/R2 morava dentro da moldura do giroscópio, colado no pé, e a sobra da coluna inteira empoçava no meio. Ele até mudava de tamanho com o número de controles (181 px com os seus dois, 95 com quatro). Agora a coluna são <b>dois campos</b>, cada um com rótulo — <b>Sensores</b> e <b>Gatilhos</b> —, e a sobra entra por dentro dos dois abrindo as linhas. Maior vão da coluna: <b>5 px</b>. As cinco colunas continuam terminando na mesma linha.</li>
  </ul>

  <h2>O acordeão, que você pediu em 28/08</h2>
  <ul>
    <li><b>Clicar num abre e fecha os outros</b> — na <b>linha do controle</b> ou no <b>chip da fita</b>, indiferente: é o mesmo gesto. O <b>Todos</b> abre os {len(MESA)}.</li>
    <li><b>Sem uma linha de JavaScript</b>, como você pediu. São {len(MESA) + 1} rádios com o mesmo <code>name</code> — um por controle, mais o do <b>Todos</b> — o navegador já garante que ligar um desliga os outros, que é a regra do acordeão inteira. A linha e o chip são <code>&lt;label for&gt;</code> do <b>mesmo</b> rádio, e é por isso que fita e card não têm como divergir: não há dois estados para manter de acordo, há <b>um</b>, e ele mora no rádio.</li>
    <li><b>A linha fechada mantém o resumo de hoje</b> — máscara, microfone e bateria, mais quem é o controle. O microfone some quando o card abre: ali ele aparece por extenso, com o medidor e o volume, e repetir seria dizer a mesma coisa duas vezes, uma das duas pior.</li>
    <li><b>Card e tira viraram um elemento só.</b> Eram duas caixas escritas por duas funções, e o que as impedia de discordar era a linha compartilhada; agora são <b>o mesmo</b> <code>&lt;label&gt;</code> mudando de roupa. A prova de que o texto não anda um pixel na troca é a conta do recuo: fechado, ele começa em 2 (borda) + 26 (padding) = <b>28</b>; aberto, em 2 + 14 (margem) + 1 (borda) + 11 (padding) = <b>28</b>. E a largura útil é <b>1096 px</b> nas duas.</li>
  </ul>

  <h2>Os sensores desceram para cada controle; o Calibrar ficou e cresceu</h2>
  <ul>
    <li><b>O giroscópio e o acelerômetro são estado de cada peça</b>, e por isso o interruptor de cada um está agora na <b>linha do controle</b>, nas {len(MESA)}. Eles estavam no topo do quadro, valendo para todos — e um interruptor global com {len(MESA)} controles ligados <b>mente sobre {len(MESA) - 1} deles</b>.</li>
    <li><b>O Calibrar ficou onde estava, e passou a valer para todos os controles</b> — sua decisão de 29/08: funcionando, ele fica lá e mapeia os {len(MESA)} controles ao mesmo tempo. <b>Em 31/08 ele mudou de nome</b>: <span class="marca">Calibrar sensores de movimento</span> diz <b>o que se calibra</b> (a maiúscula decorativa caiu em <b>11/09</b>, por sua aprovação — o título da página que ele abre já era assim) — o escopo continua no ponteiro. Ele <b>chegou a ir para o fim do quadro</b> e você o mandou voltar ao canto superior direito. E ele abre uma <b>página nova</b> (<code>calibrar-sensores.html</code>) com o procedimento em três passos e os controles conectados lado a lado.</li>
    <li class="foi"><b>O Mapa do controle saiu desta aba em 29/09</b>, por ordem sua: o Mapa do controle sai desta aba e fica só na aba Conexões. Ele tinha chegado aqui em 31/08, ao lado do Calibrar, e ganhou a casa na aba <b>Conexões</b> em 25/09, junto das ferramentas do Check-up. O botão dele mora só lá.</li>
    <li><b>O par custa {num(LARG_PAR_SENSORES)} px, e só coube porque duas leituras saíram.</b> A linha mais apertada é a do <b>P3</b>, o nome mais longo dos quatro: a linha tinha <b>{num(VAO_ANTES_P3)} px</b> livres, e o par pede {num(LARG_PAR_SENSORES)} mais o vão. Saíram <span class="marca">Hefesto on</span> ({num(CUSTO_HEFESTO_ON)} px, e dizia a mesma coisa nas {len(MESA)} linhas) e <span class="marca">Giroscópio em rajadas</span> ({num(CUSTO_GIRO_RAJADAS)} px), que juntas devolvem {num(CUSTO_HEFESTO_ON + CUSTO_GIRO_RAJADAS)} — <b>mais</b> do que o par ocupa. Depois da troca a mesma linha do P3 tem <b>{num(VAO_DEPOIS_P3)} px</b> livres ({num(VAO_DEPOIS_P3 - VAO_ANTES_P3)} a mais do que antes) e a do card aberto, {num(VAO_DEPOIS_P1)}.</li>
    <li><b>Você desempatou o "vê como", em 31/08 — e em duas frases.</b> A legenda de 30/08 deixou a contradição aberta: você tinha pedido para remover Giroscópio, Hefesto e Vê como e, no dia anterior, que a linha fechada mantivesse o resumo de hoje — máscara, microfone, bateria. Agora: o Vê como sai de todos os controles e, logo depois, sai o texto Vê como, mas o nome da máscara fica. <b>Sai o rótulo, fica o dado.</b> A primeira volta tirou o span inteiro e levou a máscara junto — era ler o pedido pela metade. De onde a máscara vem continua no ponteiro, para quem passar o mouse.</li>
    <li><b>E o que saiu não é o que entrou, embora tenham a mesma palavra.</b> Saiu a <b>leitura</b> <span class="marca">Giroscópio 250 Hz</span>; entrou o <b>interruptor</b> de giroscópio. O número medido não virou lápide: ele está no ponteiro do interruptor, e responde por transporte — <b>250,0 Hz exatos</b> no cabo, <b>em rajadas</b> no rádio.</li>
    <li><b>Os {len(MESA) * 2} botões nascem nos mesmos dois x</b> ({num(X_PAR_SENSORES[0])} e {num(X_PAR_SENSORES[1])}), com <b>{num(LARG_SW)} px</b> cada. Quem iguala é a <b>grade</b>, não o comprimento do rótulo, e quem os prende ali é o <code>margin-left:auto</code>, que saiu da bateria e passou ao par: com os dois pedindo o vão, o flex partiria a sobra ao meio e o grupo flutuaria em {len(MESA)} lugares diferentes.</li>
    <li><b>{ALT_SW} px de altura, e não os {ALTURA_FECHADA} de <code>--h-acao</code>.</b> A linha fechada tem {ALTURA_FECHADA} px por fora e <b>30 por dentro</b> — um botão de {ALTURA_FECHADA} não cabe em 30. Crescer a linha também não era saída: a conta ali embaixo fecha com {PARA_O_CARD - ALTURA_DO_CARD} px de sobra, e {FECHADOS} linhas 6 px mais altas roubariam 18 do card. Não é uma altura inventada: é a mesma pastilha da <b>fita</b> lá em cima (o chip mede 28 a 30 px) e do <b>Perfil ativo</b> (29 px) — que é o que estes botões são, e não botão de decidir.</li>
    <li><b>Clicar no interruptor não abre o card</b> — medido, clicando: o botão vive dentro do <code>&lt;label&gt;</code> que abre o controle, e o navegador não repassa o clique ao rádio quando o alvo é um botão. Clicar em qualquer outro ponto da linha continua abrindo.</li>
  </ul>

  <h2>O que as suas decisões de 28/08 tiraram desta tela</h2>
  <ul>
    <li><b>O aviso de máscara saiu.</b> Ele estava no P2 e dizia que sob Xbox 360 "o giroscópio, o acelerômetro e o touchpad <b>não chegam</b> ao jogo". Você decidiu: <b>nenhum aviso, em máscara nenhuma</b> — e a decisão está certa por um motivo mais forte do que o que eu tinha escrito: a máscara limita o que o <b>jogo</b> recebe, não o que o <b>controle</b> faz. O Hefesto continua acendendo a barra de luz, lendo o giro e capturando o microfone deste DualSense em qualquer máscara.</li>
    <li><b>E o microfone não se perde em máscara nenhuma</b> — é o estado <b>Emulado</b> da ONDA-CONEXOES-06: o Hefesto publica uma fonte de captura virtual, e o jogo a enxerga independentemente da máscara. No rádio isso já existe hoje com outro nome (o DualSense não fala A2DP; o áudio vem dentro do HID e o Hefesto publica a fonte). Nada aqui promete o que não há: esta aba só <b>lê</b> o microfone.</li>
    <li><b>A linha da máscara ganhou o endereço de onde se muda</b> — passe o ponteiro: <span class="marca">a escolha é por controle e mora na aba Jogar</span>. Era a única coisa que faltava a quem chegava aqui procurando o seletor.</li>
    <li><b>As três máscaras estão na tela ao mesmo tempo</b>, uma por controle: <b>DualSense</b> (P1 e P3), <b>Xbox 360</b> (P2) e <b>Nintendo Pro</b> (P4). É assim que se aprende que a linha muda de controle para controle. <b>A Nintendo Pro deixou de ser sprint em 07/09/2026</b>: o catálogo do produto (<code>uinput_gamepad.FLAVORS</code>) tem <code>dualsense</code>, <code>xbox</code> e <code>nintendo</code>. E o PID forjado <b>é 0x2009 porque tem de ser</b> — esta legenda dizia o contrário, e a medição derrubou: dirigindo a SDL desta máquina, <code>057e:2009</code> é o único par que devolve <code>NINTENDO_SWITCH_PRO</code>; qualquer PID "seguro" entrega uma máscara que não mostra prompt de Nintendo nenhum, que é a máscara inteira. O que aquela ressalva acertava fica declarado no código: se um Pro de verdade estiver ligado <b>e</b> a lista de exclusão da Steam citar <code>057e/2009</code>, o jogo perde os dois juntos — mas essa lista o produto nunca escreve.</li>
    <li><b>Máscara Nintendo Pro não é adotar um Pro.</b> São duas coisas, e confundi-las é o erro clássico daqui: a máscara faz o <i>seu DualSense</i> aparecer como Pro para o jogo. O <b>aparelho</b> Nintendo e o 8BitDo estão <b>fora de escopo agora</b>, por decisão sua — viram sprint própria, e é por isso que nada nesta aba fala de controle externo.</li>
    <li><b>O hexadecimal voltou.</b> Eu o tinha tirado em 27/08 ("cru é para quem programa"); você decidiu que ele <b>fica nas duas</b>, aqui e na Iluminação. Ele está na linha do <b>Touchpad</b> e <b>não é digitado</b>: sai de <code>core/led_control.py::player_slot_color</code>, a mesma tabela que acende as cinco lâmpadas. O que sobrou da minha razão está no ponteiro: o número é a cor do <b>jogador</b>, não a do plástico. <i>(Nota de 22/12: com o desenho único, o número saiu de junto da luz e foi para a linha do rótulo.)</i></li>
  </ul>

  <h2>Onde apertou, com o número</h2>
  <ul>
    <li><b>O estado em que a aba abre não rola, e nada some.</b> A conta fecha sem sobra: {VISIVEL} px da caixa menos {PAD_DO_CORPO} de padding são {VISIVEL - PAD_DO_CORPO}; as {FECHADOS} linhas fechadas de {ALTURA_FECHADA} px com {GAP_ENTRE} px entre cada duas caixas somam {FECHADOS * ALTURA_FECHADA + (len(MESA) - 1) * GAP_ENTRE}; sobram <b>{PARA_O_CARD} px</b> para o card, que são os {ALTURA_DO_CARD} dele mais os {PARA_O_CARD - ALTURA_DO_CARD} que ele cresce para não deixar vão.</li>
    <li><b>O passo entre irmãos virou um só.</b> Eram dois — 14 px entre o card e o grupo das tiras, 9 px entre tiras —, porque eram dois containers. Agora as {len(MESA)} caixas são irmãs no mesmo lugar, e o passo é <b>{GAP_ENTRE} px</b> em todos os vãos.</li>
    <li><b>"Todos" abre os {len(MESA)}, e aí a caixa rola {ROLA_EM_TODOS} px.</b> É o único estado desta aba que rola, e é o preço do gesto: {len(MESA)} cards de {ALTURA_DO_CARD} px somam {ALTURA_EM_TODOS} px numa caixa de {VISIVEL - PAD_DO_CORPO}. Não dá para encolher o card — na vista do desenho quem manda é a coluna do som, com <b>247 px</b> de conteúdo natural (microfone 77 + 9 + alto-falante 161). A dos sensores pede 239 (77 + 9 + 72 + 9 + 72) e a do touchpad, uma caixa só com o desenho único, 236; as outras duas esticam. O card cresce com a largura, porque o desenho do touchpad acompanha a coluna.</li>
    <li><b>E o preço, dito inteiro:</b> nesse estado o P1 aparece todo, o P2 aparece pela metade ({VISIVEL - PAD_DO_CORPO - ALTURA_DO_CARD - GAP_ENTRE} px dos {ALTURA_DO_CARD}) e o <b>P3 e o P4 começam com zero pixel à mostra</b>. O que diz que eles estão ali são três coisas, e as três estão na tela: o chip <b>Todos</b> aceso, o <span class="marca">{len(MESA)} controles</span> do cabeçalho e a <b>barra de rolagem</b>, que nasce junto com a rolagem e ocupa 10 px. Foi por isso que a barra precisou de regra própria — a do Chrome é sobreposta e some quando ninguém está rolando, e aí seria o defeito de 27/08 de volta com outra roupa.</li>
    <li><b>2×2 foi medido e é pior.</b> Meio card tem 515 px de largura útil para cinco colunas que pedem 884; viraria três fileiras e cada card passaria a ~545 px de altura — aí só <b>um</b> aparece de cada vez.</li>
    <li><b>O corpo fechado não pode ser <code>display:none</code>, e o motivo é a régua.</b> A régua lê a altura de todo botão e reprova família com alturas divergentes; com <code>display:none</code> os dois botões de rota de cada card fechado medem <b>0</b>, e a régua acusa <span class="marca">altura divergente em button.-: 0 / 36</span> — um defeito que só existiria porque o elemento sumiu. Com <code>height:0;overflow:hidden</code> o corpo continua <b>desenhado</b> no tamanho natural e só recortado: a régua segue medindo os <b>{len(MESA)}</b> cards por dentro, não só o que está à mostra. A régua ficou mais severa, não menos.</li>
    <li><b>O estado de carga virou ícone, e o ícone não pergunta por onde o controle fala.</b> Você decidiu assim: o estado de carga é ícone, e no rádio o controle também pode estar carregando. O <b>P2 está no rádio e aparece carregando</b> — porque o transporte diz por onde o controle <i>conversa</i> e a carga diz por onde entra <i>energia</i>, e um DualSense no rádio pode estar num cabo de energia. <b>Descarregando não ganha ícone</b>: o número ao lado já diz. O vão do ícone fica reservado mesmo vazio, senão as {len(MESA)} barras voltariam a ter larguras diferentes. Passe o mouse: o nome do estado está no ponteiro, para quem não reconhecer o desenho.</li>
    <li><b>As {len(MESA)} barras de bateria têm a mesma largura, e isso é leitura e não capricho.</b> As barras <i>esticavam</i> para ocupar o vão de cada linha, e os trilhos mediram <b>312, 60, 35 e 139 px</b>. O preenchimento é uma porcentagem do trilho: o <b>31%</b> do P3 num trilho de 35 px desenhava uma barra <b>menor</b> que o <b>64%</b> do P2 num de 60 — quatro réguas de tamanhos diferentes que o olho compara e lê errado. Agora são <b>{LARG_BATERIA} px</b> nas {len(MESA)}, e a mais apertada (a do P3) tem 13,7 px de folga.</li>
    <li><b>A conta é um portão.</b> Se um dia entrar mais controle a ponto de o card aberto não caber, o gerador <b>para</b> com o número na mão, em vez de entregar de novo uma tela que esconde controle calada.</li>
    <li><b>Cicatriz: a classe não pode se chamar <code>tira</code>.</b> <code>.tira</code> é a <b>fila de abas</b> do esqueleto (<code>topo.html:109</code>). Com a regra deste arquivo batizada assim, <code>height:34px</code> e <code>text-transform:uppercase</code> caíam na fila de abas lá em cima: o cabeçalho encolheu 8 px e o miolo desta aba mediu <b>550 px contra os 542 de todas as outras nove</b> — e a régua de alinhamento passou <b>verde</b>. A classe se chama <code>.ctl</code>.</li>
  </ul>

  <h2>O que vem do mapa, em vez de digitado</h2>
  <ul>
    <li><b>A cor do plástico é variável, não classe.</b> Eram duas classes com o hexadecimal escrito no CSS — com os 28 modelos do <code>docs/data/cores-do-dualsense.csv</code> seriam vinte e oito. Cada caixa nasce com <code>--plastico</code>, lido do <b>desenho</b> por <code>monta.cor_da_zona()</code>: a borda, o círculo dos analógicos, a cruz de eixos, o rótulo L3/R3 e os glifos ✕ · L2 · R2 vêm todos daí. O vermelho digitado era <code>#b11f54</code>; a amostragem do seu aparelho devolveu <code>#A51C48</code>, distância 17.</li>
    <li><b>A taxa do giroscópio responde por transporte.</b> Estava <span class="marca">~194 Hz</span> nos dois cards, e o 194 não aparece em nenhuma linha da referência canônica. No cabo são <b>250,0 Hz exatos</b>, com três fontes concordando; no rádio a leitura chega <b>em rajadas</b>, de 38 a 392 Hz de média entre janelas seguidas do mesmo controle. Passe o ponteiro na linha.</li>
    <li><b>Uma regra de cor para os {len(MESA)}.</b> O par <code>.card.c-blue .gb.on</code> pintava o botão <i>aceso</i> do controle azul da mesma cor do plástico dele — as duas informações ficavam indistinguíveis. Agora <span class="marca">plástico</span> e <span class="marca">acendeu agora</span> são sempre duas cores diferentes, em qualquer modelo.</li>
    <li><b>Os dois interruptores de sensor têm a mesma largura.</b> Soltos, o rótulo mandaria: <b>Giroscópio</b> e <b>Acelerômetro</b> mediam <b>100</b> e <b>115,8 px</b> em fila. Agora é a <b>grade</b> que manda — os dois em {num(LARG_SW)} px —, e como o par é o mesmo nas {len(MESA)} linhas, os {len(MESA) * 2} botões caem nos mesmos dois x. Nenhum número de controles está escrito no gerador.</li>
    <li><b>Um laço só, sobre a mesma lista.</b> Eram dois — um para os cards, outro para as tiras —, e agora é <b>um</b>: é assim que se sabe que a caixa é uma só. A palavra "quatro" continua fora do gerador; no dia em que forem três ou cinco, esta aba acompanha sozinha.</li>
  </ul>

  <h2>Ainda aberto</h2>
  <ul>
    <li><b>Os 16 quadradinhos viram o desenho do DualSense?</b> A pergunta é sua, do contrato da aba. A medição pende para os quadradinhos: a coluna deles pede 219 px e estica até os 247 da do som sem estourar — o desenho inteiro do controle nessa largura empurraria o card muito além dos {ALTURA_DO_CARD} px, e o card tem exatamente <b>{PARA_O_CARD - ALTURA_DO_CARD} px</b> de folga.</li>
    <li><b>O botão de mic do controle muda o mudo do PC inteiro?</b> O campo existe no perfil e o daemon já o aplica, sem nenhuma tela que o escreva (<code>profiles/schema.py:729</code>).</li>
    <li><b>Histórico de bateria.</b> O diário grava por controle desde sempre e ninguém lê (<code>daemon/battery_journal.py:153</code>). Com {len(MESA)} ligados o P3 já aparece em 31%.</li>
    <li><b>Fechou:</b> o acelerômetro <b>é</b> pintado ao vivo. Os três eixos em <b>g</b> saem do mesmo caminho do giroscópio, escritos a cada tique pelo pacote desta aba. Esta linha dizia o contrário desde 30/08 — que a ponte procurava <code>acel-x</code> e a tela escrevia <code>accel-x</code> —, e a varredura de 10/09 mediu os três elos e desmentiu os três: o pacote escreve, a página tem os endereços, e o piloto que a frase citava já registrava, em comentário, que aquele nome não existia mais. <b>A tela estava confessando uma dívida que o produto não tinha</b> — o oposto exato do defeito que esta aba persegue, e igualmente caro.</li>
    <li><b>A régua não vê o "Todos".</b> A régua mede a página como abre, e a página abre com um card e {FECHADOS} linhas — nenhum quadro escondido, nenhuma rolagem. O estado que rola só existe depois de um clique, e a régua de arranjo não clica. Medi-o à mão, clicando, e os números estão acima; fica dito, porque a régua não é minha para mexer.<br><br><b>Fechou:</b> esta legenda avisava que o <code>olhar.py</code> escondia a barra de rolagem e que a barra não sairia na foto. Não é mais verdade — a ferramenta foi curada em 30/08 e hoje fotografa a barra, os <b>10 px</b> que a barra ocupa no "Todos" inclusive.</li>
  </ul>
</div>

</body>
</html>
'''


TERMOS_DA_TELA = (
    "Liberar", "Efeitos do Jogo no Controle, Áudio da TV na TV", "Efeitos do Jogo e Áudio da TV no Controle",
    "Só no controle", "Tudo na TV e Nada no Controle",
    ROTULO_SO_OS_EFEITOS, ROTULO_NADA_NO_CONTROLE,
    ROTULO_TUDO_NO_CONTROLE,
    ROTULO_DO_CALIBRAR, "Mapa do controle", "Dispositivos conectados",
    "Ligado", "Desligado", "LED do jogador", "Touchpad",
    "Microfone", "Alto-falante", "Gatilhos", "Giroscópio",
    "Acelerômetro", "Virtual", "Nativo", ROTULO_DA_INCLINACAO,
)


def a_legenda_nao_promete_o_que_a_tela_nao_tem(legenda, miolo):
    miolo = re.sub(r"<!--.*?-->", "", miolo, flags=re.S)
    for titulo in re.findall(r"<h2>(.*?)</h2>", legenda, re.S):
        if re.search(r"\b(hoje|ontem|anteontem)\b", titulo, re.I):
            raise SystemExit(
                f'ERRO na legenda: o título "{titulo}" usa data relativa.\n'
                "  Um <h2> tem de dizer a data que descreve — foi assim que\n"
                '  "O que mudou hoje, 29/08" continuou dizendo "hoje" em 31/08.'
            )
    for item in re.findall(r"<li\b([^>]*)>(.*?)</li>", legenda, re.S):
        atributos, corpo = item
        classes = " ".join(re.findall(r'class="([^"]*)"', atributos or "")).split()
        if "foi" in classes:
            continue
        for termo in TERMOS_DA_TELA:
            if termo.casefold() in corpo.casefold() and termo.casefold() not in miolo.casefold():
                raise SystemExit(
                    f'ERRO na legenda: a legenda cita "{termo}" e o desenho não escreve\n'
                    "  esse rótulo em lugar nenhum. Ou o termo volta à tela, ou o\n"
                    '  item vira lápide (<li class="foi">) dizendo que ele SAIU.\n'
                    f"  O item: {re.sub(r'<[^>]+>', '', corpo)[:110]}…"
                )


CAIXA_COM_COR = re.compile(
    r'(<div class="ctl card") style="--plastico:(#[0-9a-fA-F]{3,8})"( data-controle="([^"]+)")')
CHIP_COM_COR = re.compile(
    r'(<label for="(c-[^"]+)" class="chip plastico"[^>]*?)'
    r' style="--plastico:(#[0-9a-fA-F]{3,8})"')

PISO_DO_PLASTICO = PISO_DA_FOLHA


def cor_do_plastico_por_regra(doc, *, com_a_fita=True):
    das_caixas: dict[str, str] = {}
    dos_chips: dict[str, str] = {}

    def _caixa(m):
        das_caixas[m.group(4)] = m.group(2)
        return m.group(1) + m.group(3)

    def _chip(m):
        dos_chips[m.group(2).removeprefix("c-")] = m.group(3)
        return m.group(1)

    doc, caixas = CAIXA_COM_COR.subn(_caixa, doc)
    doc, chips = CHIP_COM_COR.subn(_chip, doc)
    chips_da_mesa = len(CONECTADOS) if com_a_fita else 0
    if caixas != len(CONECTADOS) or chips != chips_da_mesa:
        raise SystemExit(
            f"ERRO no plástico: {caixas} caixa(s) e {chips} chip(s) com cor cravada, "
            f"e a mesa tem {len(CONECTADOS)} conectado(s) — a forma mudou.")
    if com_a_fita and das_caixas != dos_chips:
        raise SystemExit(
            f"ERRO no plástico: as caixas dizem {das_caixas} e os chips dizem "
            f"{dos_chips} — o mesmo assento com duas cores.")
    if "--plastico:#" in doc.split("</head>", 1)[-1]:
        raise SystemExit("ERRO no plástico: sobrou cor cravada no corpo da página")
    regras = [PISO_DO_PLASTICO] + [
        regra_do_plastico(pref, cor) for pref, cor in das_caixas.items()
    ]
    folha = ('<style data-campo="plastico-css" data-hef-alvo="html">\n'
             + "\n".join(f"  {r}" for r in regras)
             + "\n</style>\n")
    if "</head>" not in doc:
        raise SystemExit("ERRO no plástico: a página não tem `</head>`")
    return doc.replace("</head>", folha + "</head>", 1)


_ABRE_O_CARTAO = re.compile(r'<div class="ctl card[^"]*"[^>]*data-controle="([^"]+)"')
_UMA_DIV = re.compile(r"<div\b|</div>")


def campos_de_cada_lugar(corpo: str) -> dict[str, set[str]]:
    achados: dict[str, set[str]] = {}
    for m in _ABRE_O_CARTAO.finditer(corpo):
        prof, j = 0, m.start()
        while True:
            t = _UMA_DIV.search(corpo, j)
            if t is None:
                raise SystemExit(
                    f"ERRO na leitura dos lugares: o cartão `{m.group(1)}` não "
                    f"fecha — a forma do cartão mudou e a régua mede metade.")
            prof += -1 if t.group(0) == "</div>" else 1
            j = t.end()
            if prof == 0:
                break
        achados[m.group(1)] = set(re.findall(r'data-campo="([^"]+)"', corpo[m.start():j]))
    return achados


def _conferir(doc, aba="02-controles"):
    corpo = doc.split('<div class="miolo">', 1)[-1].split('<div class="nota">', 1)[0]
    corpo = re.sub(r"<!--.*?-->", "", corpo, flags=re.S)
    if len(corpo) < 2000:
        raise SystemExit("ERRO: a régua não achou o miolo — régua que mede 0 "
                         "caractere passa com qualquer desenho.")
    folha = doc.split("<style", 1)[-1].split("</style>", 1)[0]
    if len(folha) < 2000:
        raise SystemExit("ERRO: a régua não achou a folha de estilo — régua que "
                         "mede 0 caractere passa com qualquer desenho.")
    falhas = []

    def exigir(cond, oque):
        if not cond:
            falhas.append(oque)

    lugares = campos_de_cada_lugar(corpo)
    exigir(sorted(lugares) == sorted(c["pref"] for c in MESA),
           f"os cartões da mesa são {sorted(lugares)} e a mesa é "
           f"{sorted(c['pref'] for c in MESA)} — um lugar sumiu do desenho")
    if lugares:
        uniao = set().union(*lugares.values())
        for pref, campos in sorted(lugares.items()):
            faltando = sorted(uniao - campos)
            exigir(not faltando,
                   f"o lugar `{pref}` não carrega {len(faltando)} endereço(s) "
                   f"que os outros carregam: {faltando[:6]}{'…' if len(faltando) > 6 else ''} "
                   f"— o dado chega e não tem onde pousar")

    exigir('.ctl[data-conectado="nao"] .bat .cheio' in folha
           and "width:0 !important" in folha,
           "a barra de bateria do lugar vazio voltou a mostrar o pixel do "
           "mockup — um assento sem controle não tem bateria")
    exigir('.ctl[data-conectado="nao"] .sensores-peca .sw{' in folha,
           "os chips de sensor do lugar vazio voltaram ao verde de ligado — "
           "um assento sem controle não tem giroscópio")
    exigir('.ctl[data-conectado="nao"] .barra-luz' in folha,
           "a barra de luz do lugar vazio voltou a acender com a cor do mockup")

    exigir(">Dispositivos conectados</span>" in corpo, "o título novo sumiu")
    exigir(">Conectados</span>" not in corpo, "o título antigo voltou")

    exigir('data-mic-modo="' not in corpo and 'data-gesto="mic-modo"' not in corpo,
           "o par «Virtual | Nativo» do microfone voltou — saiu em 02/10/2026")

    for rota, palavra_do_usuario in (("jogo", ROTULO_SO_OS_EFEITOS),
                               ("pc", ROTULO_TUDO_NO_CONTROLE),
                               ("nada", ROTULO_NADA_NO_CONTROLE)):
        vistos = re.findall(rf'data-rota="{rota}"[^>]*>([^<]*)</button>', corpo)
        exigir(vistos == [palavra_do_usuario] * len(MESA),
               f"o botão `{rota}` da rota do som diz {sorted(set(vistos)) or '[]'} "
               f"e a palavra do todo é {palavra_do_usuario!r}")
    exigir(len(re.findall(r'data-campo="alto-junto"[^>]*><button[^>]*data-rota="jogo"', corpo)) == len(MESA),
           "a marca da fonte `mix` perdeu o invólucro do botão «jogo» em algum controle")

    for campo in ("bateria", "bateria-barra"):
        exigir(corpo.count(f'data-campo="{campo}"') == len(MESA),
               f"a bateria perdeu o endereço `{campo}` — o número volta a ser "
               f"o do desenho")

    exigir(corpo.count('data-campo="bateria-carga"') == 2 * len(MESA),
           "o estado de carga perdeu o endereço `bateria-carga` — o ícone "
           "volta a ser o que este gerador desenhou")
    for atributo in ("title", "data-carga"):
        exigir(corpo.count(f'data-hef-atributo="{atributo}"') >= len(CONECTADOS),
               f"o ícone da carga perdeu o `data-hef-atributo={atributo}`: o "
               f"piloto recusa a pintura calada e o desenho fica congelado")
    no_radio = [c for c in CONECTADOS if c.get("transporte") == "bt"]
    exigir(bool(no_radio) and all(
        ESTADO[c["pref"]].get("carga") == "carregando" for c in no_radio),
        "nenhum controle no RÁDIO aparece carregando: a cena voltou a ensinar "
        "que carregar é coisa do cabo, que é a premissa corrigida")
    exigir(f'title="{carga_na_tela("carregando")}"' in corpo,
           "o ícone de carregando ficou sem nome acessível — quem não "
           "reconhece o desenho fica sem o dado")

    for campo, alvos in (("bateria-barra", ("largura",)),
                         ("alto-barra", ("largura", "valor")),
                         ("mic-barra", ("largura", "valor")),
                         ("luz-cor", ("cor",)), ("touch-ponto", ("classe",)),
                         ("touch-ponto-2", ("classe",))):
        tags = re.findall(r'<[^>]*data-campo="' + re.escape(campo) + r'"[^>]*>', corpo)
        exigir(len(tags) == len(MESA) * len(alvos),
               f"o endereço `{campo}` não está nos {len(MESA)} lugares "
               f"com os {len(alvos)} alvo(s) que ele tem")
        for alvo in set(alvos):
            quantos = len(MESA) * alvos.count(alvo)
            certos = [t for t in tags if f'data-hef-alvo="{alvo}"' in t]
            exigir(len(certos) == quantos,
                   f"`{campo}` perdeu o `data-hef-alvo={alvo}` em "
                   f"{quantos - len(certos)} elemento(s): a pintura vai "
                   f"escrever o valor como TEXTO dentro do elemento, em vez de "
                   f"mexer no que ele desenha")

    exigir(corpo.count('data-gesto="sensor"') == 2 * len(MESA),
           f"os {2 * len(MESA)} interruptores de sensor não têm "
           f"`data-gesto` — o clique volta a morrer no stderr")
    exigir("chip-da-mira" not in corpo and 'data-gesto="mira"' not in corpo,
           f"o botão «{ROTULO_DA_MIRA_VIRTUAL}» voltou ao cabeçalho do cartão: a mira mora "
           f"embaixo de cada analógico, no «{ROTULO_DA_INCLINACAO}» (todo, 15/10/2026)")
    dicas_do_giro = re.findall(
        r'<span class="dica-do-giro" data-campo="giro-dica" data-hef-alvo="atributo" '
        r'data-hef-atributo="data-dica"(?: data-dica="([^"]*)")?>'
        r'<button ([^>]*data-sensor="giroscopio"[^>]*)>',
        corpo)
    exigir(len(dicas_do_giro) == len(MESA),
           f"a dica do Giroscópio tem de estar nos {len(MESA)} controles, no "
           f"invólucro com endereço, e está em {len(dicas_do_giro)}")
    exigir(sorted(dica for dica, _ in dicas_do_giro if dica)
           == [DICA_DO_GIRO] * len(CONECTADOS),
           "a dica do Giroscópio no desenho não é a de hoje nos controles "
           "conectados — a dica só muda com a Mira acesa, e o desenho nasce com a "
           "Mira apagada")
    exigir(not any("title=" in botao for _, botao in dicas_do_giro),
           "o botão do Giroscópio ganhou `title` próprio — ele calaria a dica do "
           "invólucro, e a frase da Mira acesa nunca apareceria")
    exigir(corpo.count(
        f'<span class="sensores-peca" data-campo="mira-fora" data-hef-alvo="classe" '
        f'data-hef-classe="sem-mira" data-hef-quando="{MIRA_NO_NATIVO}">') == len(MESA),
        f"o grupo dos sensores perdeu o endereço do cinza da Mira em algum dos "
        f"{len(MESA)} controles")
    for destino in DICA_DA_INCLINACAO:
        exigir(corpo.count(chip_da_inclinacao(destino))
               + corpo.count(chip_da_inclinacao(destino, aceso=True)) == len(MESA),
               f"o chip «{ROTULO_DA_INCLINACAO}» do {destino} não está nos "
               f"{len(MESA)} controles")
    exigir(corpo.count('data-gesto="touchpad"') == len(MESA),
           f"o interruptor «{ROTULO_TOUCHPAD_LIGADO} | {ROTULO_TOUCHPAD_DESLIGADO}» do touchpad "
           f"não está nos {len(MESA)} controles")
    exigir(corpo.count('class="todo-terca') == 3 * len(MESA)
           and not re.search(r'class="todo-terca[^"]*"[^>]*>[^<]', corpo),
           "as três terças do touchpad não estão nos controles, ou ganharam texto")
    for velho in ("Cursor", "Botões", "Sem toque", 'data-campo="touch-estado"', 'class="' 'ajuda'):
        exigir(velho not in corpo, f"{velho!r} voltou ao miolo: saiu no todo de 15/10/2026")
    exigir("?<span" not in corpo and ">?<" not in corpo,
           "um «?» voltou à aba: cada explicação é uma dica curta no próprio botão")
    exigir('data-gesto="ganho-mic"' not in corpo,
           "a linha do Ganho voltou ao microfone: ele fica só com o Volume")
    exigir('data-rota="junto"' not in corpo and 'class="rota trio"' in corpo
           and corpo.count('class="rota trio"') == len(MESA),
           "a fileira do alto-falante não tem as três rotas, uma por linha")
    _canto = MIOLO.split('<div class="quadro-corpo">', 1)[0]
    _trilhos = "".join(re.findall(r'<input class="puxa-vol"[^>]*>', corpo))
    exigir("title=" not in _canto and "title=" not in _trilhos,
           "o canto do alto ou o deslizante de volume ganhou `title` estático: a dica é `data-dica`")

    trilhos = {"volume": 2}
    exigir(corpo.count('type="range"') == sum(trilhos.values()) * len(MESA),
           f"os {sum(trilhos.values()) * len(MESA)} deslizantes sumiram — os "
           f"volumes voltam a ser pintura")
    for gesto_do_trilho, quantos in trilhos.items():
        vistos = len(re.findall(
            r'type="range"[^>]*data-gesto="' + gesto_do_trilho + r'"'
            r'|data-gesto="' + gesto_do_trilho + r'"[^>]*type="range"', corpo))
        exigir(vistos == quantos * len(MESA),
               f"o deslizante `{gesto_do_trilho}` está em {vistos} lugar(es) e "
               f"devia estar em {quantos * len(MESA)} — sem o `data-gesto` o "
               f"arrasto morre no stderr que ninguém lê")
    for qual in ("microfone", "alto-falante"):
        exigir(corpo.count(f'data-volume="{qual}"') == len(MESA),
               f"o deslizante de {qual} não está nos {len(MESA)} lugares")

    exigir("alto-estado" not in corpo,
           "o `alto-estado` voltou ao desenho — ele era um valor vivo num vão "
           "invisível")
    exigir(not re.search(r'data-mudo="', corpo) and "alto-mudo" not in corpo,
           "o ♪ voltou ao alto-falante — o volume em 0 já cala, e o volume que sobe solta o "
           "mudo (02/11/2026)")

    rotulos_do_alto = re.findall(r'<div class="rot(?: rot-linha)?">Alto-falante.*?</div>',
                                 corpo, flags=re.S)
    exigir(len(rotulos_do_alto) == len(MESA),
           f"o rótulo da moldura do alto-falante aparece "
           f"{len(rotulos_do_alto)} vez(es) e a mesa tem {len(MESA)} lugar(es)")
    for _rotulo in rotulos_do_alto:
        visivel = re.sub(r"<[^>]+>", "", _rotulo)
        exigir(not re.search(r"\d", visivel),
               f"um número voltou ao rótulo do alto-falante ({visivel.strip()!r}): "
               f"a linha de baixo já mostra o volume no `alto-num`, e o item 2.3 "
               f"da lista do usuário tirou a segunda cópia")

    for b in ("giroscopio", "acelerometro"):
        exigir(f'data-bloco="{b}"' in corpo, f"a moldura {b} sumiu")
    exigir(not re.search(r'class="rot[^"]*">\s*Sensores', corpo),
           "a moldura única 'Sensores' voltou")
    for u in (">°/s<", "Acelerômetro <span"):
        exigir(u not in corpo, f"uma unidade voltou ao rótulo do sensor: {u!r}")

    exigir(corpo.count('data-conectado="nao"') == VAZIOS,
           f"os lugares vazios não são {VAZIOS}")
    exigir(corpo.count(f'title="{LUGAR_VAZIO_AQUI}"') == VAZIOS,
           f"a tira do lugar vazio não diz que é lugar vazio em {VAZIOS} assento(s) "
           f"— a dica voltou a prometer que abre o card, e a folha recusa")
    exigir(corpo.count(f'title="{ABRE_O_CARD}"') == len(CONECTADOS),
           f"a promessa de abrir o card não está nos {len(CONECTADOS)} conectados")
    for sufixo, oque in ((" ", "a altura do cartão"), (" > .faixa", "a moldura da faixa"),
                         (" > .corpo-cx", "o corpo que apareceria"),
                         (" .so-fechado", "o número do jogador na tira"),
                         (" .so-aberto", "o «quem joga» do título aberto")):
        regra = _fechado_de_vez("" if sufixo == " " else sufixo)
        exigir(regra in folha,
               f"o lugar vazio voltou a poder abrir: sumiu a regra que fecha "
               f"{oque} (`{regra.splitlines()[0]}`)")

    destino, rot = "calibrar-sensores.html", ROTULO_DO_CALIBRAR
    exigir(f'href="{destino}"' in corpo, f"o botão {rot!r} sumiu")
    exigir(destino in gerar.PAGINAS.values(),
           f"o botão {rot!r} aponta para {destino}, que ninguém gera")
    exigir('href="mapa-do-controle.html"' not in corpo,
           "o Mapa do controle mora na aba Conexões (29/09)")
    exigir("Calibrar sensores da mesa" not in corpo, "o nome antigo do Calibrar voltou")
    exigir(f">{ROTULO_DO_CALIBRAR}</a>" in corpo,
           "o rótulo do Calibrar não é o do todo")
    exigir('data-gesto="modo-dos-controles"' in corpo.split('<div class="quadro-corpo">', 1)[0],
           "o Modo automático saiu do canto do alto")
    topo = corpo.split('<div class="quadro estica">', 1)[-1].split('<div class="quadro-corpo">', 1)[0]
    exigir(corpo.count('href="calibrar-sensores.html"') == 1, "o Calibrar giroscópio dobrou")
    exigir(re.search(r'<span class="sensores">\s*<a class="btn nativo-nao" href="calibrar-sensores\.html"'
                     r'[^>]*>(?:(?!</a>).)*</a>\s*<button class="modo-auto"', topo, re.S) is not None,
           "o Calibrar giroscópio saiu de imediatamente à esquerda do Modo automático")
    exigir("acoes-da-mesa" not in corpo, "o bloco de ações do FIM do quadro voltou")

    exigir('class="rota mic-modo"' not in corpo,
           "a fileira dos modos do microfone voltou ao cartão")

    exigir("vê como" not in corpo and re.search(r'<svg class="gl"[^>]*>(?:(?!</svg>).)*</svg>' + re.escape(ROTULO_DO_CALIBRAR), corpo, re.S) is not None, "o texto 'vê como' voltou, ou o Calibrar giroscópio perdeu o glifo do giroscópio")
    if aba == "02-controles":
        exigir(corpo.count('data-campo="mascara"') == len(MESA),
               "a máscara sumiu com o texto — a máscara FICA, e é o dado")
    else:
        exigir('data-campo="mascara"' not in corpo,
               "a linha do controle voltou a dizer como o jogo o vê: o modo vale para todos")

    exigir(corpo.count('data-campo="quem-joga"') == len(MESA),
           "o «quem joga» do título aberto perdeu o endereço — o nome não chega ao cartão")
    na_aba = len(MESA) if aba == "01-jogar" else 0
    exigir(corpo.count('data-campo="jogador" data-hef-alvo="html"') == 3 * len(MESA) + na_aba,
           "o número do jogador do cabeçalho perdeu o endereço: ele voltou a ser o assento "
           "cravado pelo gerador, e discorda do daemon quando a mesa conta por posição")
    for campo in ("peca", "via"):
        exigir(corpo.count(f'data-campo="{campo}"') == len(MESA),
               f"o `{campo}` do cabeçalho do card perdeu o endereço — "
               "a tela volta a mostrar o controle do desenho")
    for campo in ("fita-peca", "fita-via"):
        exigir(f'data-campo="{campo}"' not in doc, f"a fita voltou à {aba}")
    exigir("--plastico:#" not in doc.split("</head>", 1)[-1],
           "a cor do plástico voltou para o `style=` — estilo de linha vence "
           "folha de estilo, e o produto não tem como reescrevê-la")
    exigir('<style data-campo="plastico-css" data-hef-alvo="html">' in doc,
           "a folha endereçada do plástico sumiu, ou perdeu o `data-hef-alvo=html` "
           "— sem ele o produto escreve a folha como TEXTO por cima da página, e "
           "a cor do desenho continua mandando")
    exigir(doc.count('data-campo="plastico-css"') == 1
           and "plastico-do-desenho" not in doc,
           "a folha do plástico deixou de ser UMA — duas folhas voltam a deixar "
           "a cor do desenho de pé no assento que a mesa viva não nomeia")
    exigir(PISO_DO_PLASTICO in doc,
           "o piso do plástico sumiu da folha — o assento que a mesa viva não "
           "nomeia perderia a borda em vez de ficar neutro")
    exigir(not re.search(r'style="left:[0-9.]+%;top:[0-9.]+%"', doc),
           "a posição do pontinho voltou para o `style=` — estilo de linha vence "
           "folha de estilo, e o produto não tem alvo que escreva `style`")
    exigir('data-campo="posicao-css"' not in doc,
           "a folha `posicao-css` voltou — o produto a trocaria inteira a cada "
           "tique, e cada troca repinta a janela toda")
    exigir(doc.count(REGRA_DAS_POSICOES) == 1,
           "a regra única da posição sumiu (ou se repetiu) — sem a regra o pontinho "
           "não lê `--hef-x`/`--hef-y` e fica parado no canto")
    lugares = len(CONECTADOS) + VAZIOS
    exigir(doc.count('data-campo="botoes" data-hef-alvo="atributo" '
                     'data-hef-atributo="data-botoes"') == lugares,
           "a grade dos glifos não tem o endereço da família dos botões nos "
           f"{lugares} lugares — o produto não teria onde escrever o `data-botoes`")
    exigir(sum(1 for alvo in CAMPOS_DA_POSICAO if alvo.startswith("touch")) == MAX_DEDOS,
           f"o touchpad tem {MAX_DEDOS} dedos no aparelho e outro número de "
           "pontinhos com endereço de posição")
    for campo in CAMPOS_DA_POSICAO.values():
        exigir(doc.count(f'data-campo="{campo}" data-hef-alvo="posicao"') == lugares,
               f"o pontinho `{campo}` não tem o endereço do alvo `posicao` nos "
               f"{lugares} lugares — ele fica onde o desenho o cravou")
        exigir(doc.count(f'data-campo="{campo}" data-hef-alvo="posicao" '
                         f'style="--hef-x:') == len(CONECTADOS),
               f"o exemplo do desenho do pontinho `{campo}` não está cravado nos "
               f"{len(CONECTADOS)} conectado(s) — o mockup o mostraria no centro")
    for alvo, campo in CAMPOS_DO_JOGO.items():
        exigir(doc.count(f'data-campo="{campo}" data-hef-alvo="posicao"') == lugares,
               f"o anel do jogo `{campo}` não tem o endereço do alvo `posicao` nos "
               f"{lugares} lugares — o produto não teria onde pôr o que o jogo recebe")
        exigir(doc.count(f'data-campo="{ACENDE_O_JOGO[alvo]}" data-hef-alvo="classe" '
                         f'title="{DICA_DO_PONTO_DO_JOGO}"') == lugares,
               f"o anel `{ACENDE_O_JOGO[alvo]}` não acende pela classe nos {lugares} lugares")
    exigir(doc.count(f'data-campo="{CAMPOS_DO_JOGO["ana-e"]}" data-hef-alvo="posicao" '
                     f'style="--hef-x:') == 1
           and f'data-campo="{CAMPOS_DO_JOGO["ana-d"]}" data-hef-alvo="posicao" '
               f'style="--hef-x:' not in doc,
           "o exemplo do anel do jogo saiu do esquerdo do P1 — o desenho o crava só ali")
    exigir(corpo.count(chip_da_inclinacao("analogico_esquerdo", aceso=True)) == 1
           and chip_da_inclinacao("analogico_direito", aceso=True) not in corpo,
           f"o anel do exemplo acende sem o «{ROTULO_DA_INCLINACAO}» do mesmo analógico aceso")
    for nome in {str(c["nome"]) for c in CONECTADOS}:
        exigir(corpo.count(nome) == corpo.count(f'<span data-campo="peca">{nome}</span>')
               + corpo.count(f'data-campo="aba-nome" data-hef-alvo="html">{nome}</span>')
               + corpo.count(f'data-dica="{nome} · '),
               f"o nome de plástico `{nome}` aparece no miolo sem endereço")

    exigir('class="degradou"' not in corpo and "mascara-degradou" not in corpo,
           "a marca da emulação degradada voltou ao lado da máscara — a marca nunca "
           "acende no WebKit, e acesa seria frase de aviso numa dica")
    _folhas = re.sub(r"/\*.*?\*/", "",
                     "".join(re.findall(r"<style[^>]*>(.*?)</style>", doc, re.S)),
                     flags=re.S)
    exigir(".degradou" not in _folhas and "[title" not in _folhas,
           "voltou regra de pintura que decide por `[title]` (ou a `.degradou`): "
           "a camada de dicas tira o `title` do elemento, e no WebKit o "
           "seletor nunca casa")

    if falhas:
        raise SystemExit(f"ERRO em {aba} — decisão desfeita:\n  "
                         + "\n  ".join(f"- {f}" for f in falhas))


if __name__ == "__main__":
    import os
    import pathlib
    import shutil
    import tempfile

    a_legenda_nao_promete_o_que_a_tela_nao_tem(LEGENDA, MIOLO)
    _real = onde.saida()
    _prova = pathlib.Path(tempfile.mkdtemp(prefix="hefesto-prova-02-"))
    for _vizinha in _real.glob("*.html"):
        shutil.copy2(_vizinha, _prova / _vizinha.name)
    os.environ[onde._DESVIO] = str(_prova)
    n = monta("02-controles", "Controles", MIOLO, CSS)
    SAIDA = onde.pagina("02-controles.html")
    SAIDA.write_text(com_o_piso("02-controles",
                                cor_do_plastico_por_regra(SAIDA.read_text(), com_a_fita=False)))
    _conferir(SAIDA.read_text())
    shutil.rmtree(_prova)
    print(f"02-controles: OK, {n} divs · {len(CONECTADOS)} conectado(s) "
          f"+ {VAZIOS} lugar(es) vazio(s) — 1 card de {PARA_O_CARD}px, "
          f"{FECHADOS} linha(s) de {ALTURA_FECHADA} e {VAZIOS} de {ALTURA_VAZIA}; "
          f"em 'Todos', {ROLA_EM_TODOS}px de rolagem")
