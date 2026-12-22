import csv
import math
import pathlib
import re
import sys
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parent))
import onde
import monta as monta_
from monta import CONECTADOS, DADOS_DO_REPO

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from monta import (
    MESA, cor_da_zona, glifo, monta, svg,
)

from hefesto_dualsense4unix.daemon.subsystems import padroes_de_vibracao as padroes
from hefesto_dualsense4unix.daemon.subsystems.rumble import (
    RUMBLE_POLICY_MULT,
)
from hefesto_dualsense4unix.daemon.subsystems.tato_vivo import lados_do_ritmo_no_perfil
from hefesto_dualsense4unix.interface.pacotes.a05_vibracao import (
    CAMPO_DA_DICA_DA_IMERSAO,
    CAMPO_DA_DICA_DO_HAPTICO,
    CAMPO_DO_DO_ESTILO_HAPTICO,
    CAMPO_DO_DO_ESTILO_IMERSAO,
    CAMPO_DO_EFEITO_HAPTICO,
    CAMPO_DO_EFEITO_IMERSAO,
    GESTO_DO_EFEITO_HAPTICO,
    GESTO_DO_EFEITO_IMERSAO,
    GESTO_DO_MODO,
    ROTULO_DO_DO_ESTILO,
    do_estilo_do_haptico,
    do_estilo_dos_motores,
)
from hefesto_dualsense4unix.interface.mapa import glifo_do_controle
from hefesto_dualsense4unix.interface import a_chegada as _a_chegada

from hefesto_dualsense4unix.profiles import formas_de_haptica as formas
from hefesto_dualsense4unix.profiles import sem_efeito as _sem_efeito
from hefesto_dualsense4unix.profiles.schema import (
    MOTOR_PCT_MAX,
    RUMBLE_CUSTOM_MULT_MAX,
)

from hefesto_dualsense4unix.app.telas.vibracao import (
    DICA_DO_TETO_DA_MESA,
    DICA_DOS_VALORES_QUE_PASSAM,
    degraus_da_forca,
    html_do_estado,
    textos_do_estado,
)

CENA_DO_ESTADO = {"rumble_policy": "economia",
                  "rumble_ff": {"plays": 0, "nao_nulos": 0, "vpads": 1}}

_LINHAS = [
    l for l in csv.DictReader(
        x for x in (DADOS_DO_REPO / "pecas-do-dualsense.csv").read_text().splitlines()
         if not x.startswith("#"))
    if l["regiao"] == "vibracao" and l["no_svg"] != "falta"
]
if len(_LINHAS) != 2:
    raise SystemExit(f"ERRO: o mapa tem {len(_LINHAS)} peça(s) de vibração, e a aba "
                     f"desenha duas. Confira docs/data/pecas-do-dualsense.csv")

MOTORES = [
    {
        "id": l["no_svg"],
        "glifo": l["glifo"],
        "rot": f'{l["nome"].split()[0]} {l["nome"].split()[-1]}',
        "nome": l["nome"],
        "nota": l["nota"],
        "apelido": l["apelidos"],
    }
    for l in sorted(_LINHAS, key=lambda l: float(l["x1"]))
]
ESQ, DIR = MOTORES

FORCA = [("Economia", "economia"), ("Padrão", "balanceado"),
         ("Máximo", "max")]

if tuple(chave for _, chave in FORCA) != degraus_da_forca():
    raise SystemExit(
        f"ERRO: os degraus desta aba são {[c for _, c in FORCA]} e o "
        f"produto tem {list(degraus_da_forca())} (app/telas/vibracao."
        "degraus_da_forca). O `data-forca` é o endereço por onde a pintura acha "
        "o botão — divergir aqui faz a tela acender o degrau errado, em silêncio.")

TETO = round(RUMBLE_CUSTOM_MULT_MAX * 100)

PASSO = math.gcd(*(round(m * 100) for m in RUMBLE_POLICY_MULT.values()), TETO)

TETO_DA_FORCA = TETO
PASSO_DA_FORCA = 5

TETO_DO_MOTOR = MOTOR_PCT_MAX

TETO_DA_HAPTICA = MOTOR_PCT_MAX

PASSO_DO_MOTOR = 1


ESTADO = {
    "p1": {"pct": 120,
           "esq": (True, 50),   "dir": (True, 100),
           "hap": (True, TETO_DA_HAPTICA)},
    "p2": {"pct": 70,
           "esq": (False, 0),   "dir": (True, 100),
           "hap": (True, 80)},
    "p3": {"pct": 30,
           "esq": (True, 100),  "dir": (True, 100),
           "hap": (True, TETO_DA_HAPTICA)},
    "p4": {"pct": 100,
           "esq": (True, 100),  "dir": (False, 0),
           "hap": (False, 0)},
}

GOVERNA = ".vib .ctrl > :is(.forca,.motor)"
DICA_DO_AUTOMATICO = "O jogo decide a força; o estilo do perfil ajusta"

GLIFO_DO_CONTROLE = glifo_do_controle()
DICA_DA_FORCA = ("Abaixo de 100% a vibração fica mais fraca; acima, a fraca é reforçada, "
               "até o máximo do motor")
BOTAO_DA_FORCA = ('<span class="lado glifo-forca on" role="img" aria-label="O controle inteiro" '
                  'data-dica="Os dois motores e a háptica: tudo o que vibra">' + GLIFO_DO_CONTROLE + '</span>')

CSS = """  .vib{
    display:grid;
    grid-template-columns:calc(var(--larg-rot) + var(--gap-col)) repeat(4,minmax(0,1fr));
    column-gap:0;margin-right:-14px;
    flex:1 1 auto;min-height:0;grid-template-rows:minmax(0,1fr);
    --r-des:""" + str(monta_.ALTURA_DO_DESENHO) + """px;--r-nome:30px;--r-forca:36px;--r-barra:36px;--r-motor:36px;
    --r-efeito:38px;--r-acoes:34px;
    --r-ar:2px;--r-passo:calc(var(--r-ar) * 2);
  }
  @media (max-height:780px){.vib{--r-des:""" + str(monta_.ALTURA_DO_DESENHO_BAIXA) + """px}}
  .miolo > .quadro.vib-quadro{flex:1 1 auto;min-height:0;display:flex;flex-direction:column}
  .miolo > .quadro.vib-quadro > .quadro-corpo{flex:1 1 auto;min-height:0;display:flex;flex-direction:column}
  .vib > .rotulos{padding-right:var(--gap-col)}
  .vib > div{
    display:grid;row-gap:var(--r-passo);
    grid-template-rows:var(--r-des) var(--r-nome) minmax(var(--r-forca),1fr)
                       minmax(var(--r-motor),1fr) minmax(var(--r-efeito),1fr)
                       minmax(var(--r-motor),1fr) minmax(var(--r-motor),1fr)
                       minmax(var(--r-efeito),1fr) minmax(var(--r-acoes),1fr);
  }
  .efeito-lista{position:relative;display:flex;flex-direction:column;justify-content:center;gap:0;min-width:0}
  .vib-efeito{flex:0 0 26px;width:100%;min-width:0;height:26px;padding:0 9px;border-radius:7px;
    border:1px solid var(--border-forte);background:var(--app-bg,var(--panel));color:var(--fg);
    font:500 12.5px 'Space Grotesk',system-ui,sans-serif;cursor:pointer}
  .vib-efeito:hover{border-color:var(--comment)}
  .vib-efeito-dica{display:contents}
  .vib .acoes-col{align-content:center}
  .vib .acoes-col{align-items:center}
  .quadro-topo .modo-auto{margin-left:auto}
  .vib .forca > .motor{position:relative}
  .vib .forca{display:flex;flex-direction:column;justify-content:center;gap:7px}
  .vib .forca > .motor{height:var(--r-barra);flex:none}
  .vib .forca .trilho.arrasta{height:9px;border-radius:5px;background:var(--sel-bg)}
  .vib .forca .trilho.arrasta::-webkit-slider-runnable-track{height:9px;border-radius:5px}
  .vib .forca .trilho.arrasta::-webkit-slider-thumb{width:17px;height:17px;background:var(--pink);margin-top:-4px}
  .vib .forca .motor > .num{font-weight:700;color:var(--pink)}
  .motor.haptica .teto.no-ar.on::after{content:'';display:inline-block;width:6px;
    height:6px;border-radius:50%;background:var(--green);margin-left:3px;
    vertical-align:1px}
  .vib .forca ~ .motor .trilho.travada{display:none}
  .vib .forca.padrao ~ .motor .trilho.arrasta{display:none}
  .vib .forca.padrao ~ .motor .trilho.travada{display:block;background:var(--green);
    opacity:.85;cursor:not-allowed}
  .vib .forca.padrao ~ .motor .lado{pointer-events:none}
  .vib .forca ~ .motor .teto{grid-column:4;grid-row:1}
  .vib .forca ~ .motor .num{grid-row:1;grid-column:3;display:flex;
    justify-content:flex-end;white-space:nowrap}
  .vib .forca ~ .motor .lado:not(.on) ~ .num{grid-column:3 / span 2;
    font-size:10.5px;font-weight:600;font-family:inherit;color:var(--fg)}
  .vib .forca ~ .motor .lado:not(.on) ~ .teto{font-size:0}
  .vib .forca.padrao ~ .motor .lado ~ .num{grid-column:3 / span 2;
    font-size:10.5px;font-weight:600;font-family:inherit;color:var(--green)}
  .vib .forca.padrao ~ .motor .lado ~ .teto{font-size:0}
  .vib .ctrl[data-conectado="nao"] .forca.padrao ~ .motor .trilho.travada{display:none}
  .motor.haptica.fora{opacity:.45}
  .motor.haptica.fora .trilho.arrasta,.motor.haptica.fora .lado{pointer-events:none}
  .vib .ctrl{border-left:1px solid var(--linha);padding:0 14px 0 13px}

  .vib .ctrl[data-conectado="nao"]{border-color:var(--border-forte)}
  .vib .ctrl[data-conectado="nao"] .motor > *,
  .vib .ctrl[data-conectado="nao"] .efeito-lista > *,
  .vib .ctrl[data-conectado="nao"] .acoes-col > *{display:none}
  .vib .ctrl[data-conectado="nao"] .efeito-lista > .chegada{display:block}
  .vib .ctrl[data-conectado="nao"] .motor::after,
  .vib .ctrl[data-conectado="nao"] .acoes-col::after{
    content:"—";color:var(--linha);display:flex;align-items:center;
    justify-content:center;grid-column:1/-1;width:100%;height:100%}
  .vib .ctrl[data-conectado="nao"] .moldura{border-color:var(--border-forte)}
  .vib .ctrl[data-conectado="nao"] .rot-ctrl{color:var(--fg)}

  .vib > div > *{position:relative}
  .vib > div > *::before{content:'';position:absolute;top:calc(var(--r-ar) * -1);height:0;
    left:-13px;right:-14px;border-top:1px solid var(--rot-linha)}
  .vib > div:not(:last-child) > *::before{right:-14px}
  .vib > div:last-child > *::before{right:0}
  .vib > .rotulos > *::before{left:0;right:calc(var(--gap-col) * -1)}
  .vib > div > *:first-child::before{display:none}
  .vib > div > *:nth-child(3)::before{display:none}
  .vib > .rotulos > :not(:first-child)::before{display:block}
  .vib > .rotulos > .cel-des{grid-row:span 2}
  .vib > .ctrl > .acoes-col::before{display:none}

  .vib .rotulos > *{display:flex;flex-direction:column;justify-content:center;gap:5px}
  .vib .rotulos > *{align-items:flex-start;text-align:left}
  .vib .rotulos .sec-rot{justify-content:flex-start}
  .vib .rotulos > :not(.cel-des) > .sec-rot{flex:1}
  .sec-rot{font-size:12px;font-weight:600;color:var(--rot-campo);
           display:flex;align-items:center;gap:6px}
  .vib .rotulos .dica{text-transform:none;letter-spacing:0;top:auto;bottom:-4px}
  .vib .rotulos .cel-des{gap:8px}

  .vib .moldura{
    border:1px solid var(--plastico, var(--border-forte));border-radius:8px;
    background:var(--app-bg);
    display:flex;align-items:center;justify-content:center;padding:5px;
  }
  .vib .moldura .ds-svg{height:100%;width:auto;max-width:100%}
  .rot-ctrl{font-size:11px;color:var(--fg);text-align:center;
            display:flex;align-items:center;justify-content:center}
  .vib .rot-ctrl{height:30px;box-sizing:border-box;
    font:600 12px 'Space Grotesk',system-ui,sans-serif;color:var(--fg);white-space:nowrap;
    overflow:hidden;align-self:center;width:100%;display:block}
  .vib .rot-ctrl .pt{margin:0 6px}
  .vib .ctrl[data-conectado="nao"] .rot-ctrl{color:var(--fg);background:transparent}

  .motor{display:grid;grid-template-columns:36px minmax(0,1fr) 44px 8px;align-items:center;
         gap:8px;height:100%}
  .motor .trilho{height:5px;border-radius:3px;background:var(--border-forte);position:relative}
  .motor .cheio{position:absolute;left:0;top:0;bottom:0;border-radius:3px;background:var(--purple)}
  .motor .cheio::after{content:'';position:absolute;right:-5px;top:-4px;width:12px;height:12px;
    border-radius:50%;background:var(--purple);border:2px solid var(--panel)}
  .motor .num{text-align:right;font-family:'JetBrains Mono',monospace;font-size:12px;color:var(--fg)}
  .motor .teto{font-size:10.5px;color:var(--fg);font-family:'JetBrains Mono',monospace;
    text-align:right;justify-self:end;white-space:nowrap}
  .glifo-forca{cursor:default;display:inline-flex;align-items:center;justify-content:center}
  .motor.off .cheio{background:var(--border-forte)}
  .motor.off .num{color:var(--fg)}
  .motor .trilho.arrasta{appearance:none;-webkit-appearance:none;
    width:100%;padding:0;margin:0;border:0;background:var(--border-forte);
    cursor:grab}
  .motor .trilho.arrasta:active{cursor:grabbing}
  .motor .trilho.arrasta::-webkit-slider-runnable-track{
    height:5px;border-radius:3px;background:transparent}
  .motor .trilho.arrasta::-webkit-slider-thumb{appearance:none;
    -webkit-appearance:none;width:12px;height:12px;border-radius:50%;
    background:var(--purple);border:2px solid var(--panel);margin-top:-4px}
  .motor .trilho.arrasta:focus-visible{outline:2px solid var(--purple);
    outline-offset:3px}

  .lado{
    height:var(--h-escolha);width:36px;border-radius:7px;font-family:inherit;
    border:1px solid var(--linha);background:var(--app-bg);color:var(--fg);
    cursor:pointer;display:flex;align-items:center;justify-content:center;padding:0;
  }
  .lado.on{border-color:var(--orange);background:rgba(255,184,108,.1);color:var(--orange)}
  .lado:hover:not(.on){border-color:var(--comment);color:var(--texto-suave)}

  .acoes-col{display:grid;grid-template-columns:repeat(3,1fr);gap:6px}
  .acoes-col .btn{width:100%;min-width:0;justify-content:center;padding:0 4px;font-size:11.5px}
  .acoes-col .btn.vermelho,.acoes-col .btn.vermelho:hover{
    background:#c62828;border-color:#c62828;color:#fff;font-weight:600}
  .acoes-col .btn.on{border-color:var(--orange);background:rgba(255,184,108,.1);color:var(--orange)}

  .vib .ds-svg [id$="-feat-rumble-esquerdo"] .peca,
  .vib .ds-svg [id$="-feat-rumble-direito"] .peca{stroke:var(--orange);stroke-width:1}
  .vib .ds-svg .oculta{opacity:0 !important}
  .vib .ds-svg .oculta.acesa{opacity:.95 !important;
                             filter:drop-shadow(0 0 1.8px var(--plastico, var(--border-forte)))}

  .vib-estado{margin:0 4px 0;display:flex;flex-direction:column;gap:2px}
  .vib-estado:empty{display:none}
  .vib-estado .est{display:flex;gap:8px;align-items:flex-start;
                   font-size:12px;line-height:1.4}
  .vib-estado .est .sinal{flex:0 0 auto;font-size:9px;line-height:1.9}
  .vib-estado .est.alerta{color:var(--orange)}
  .vib-estado .est.alerta .sinal{color:var(--orange)}
  .vib-estado .est.info{color:var(--cyan)}
  .vib-estado .est.info .sinal{color:var(--cyan)}
  .vib-estado .est.recibo{color:var(--green)}
  .vib-estado .est.recibo .sinal{color:var(--green)}

  .motor{grid-template-columns:36px minmax(0,1fr) 3ch 10px;column-gap:6px}
  .vib .forca ~ .motor:has(> .lado:not(.on)),.vib .forca.padrao ~ .motor{
    grid-template-columns:36px minmax(0,1fr) 58px 0}
""" + monta_.CSS_DO_NOME_DO_CONTROLE

PAPEIS_QUE_SAO_GESTO = ("testar", "parar",
                        "intensidade", "motor", "haptica", "testar-haptica")


def _trilho_arrastavel(valor, teto, campo):
    return _trilho(valor, teto, PASSO_DA_FORCA, campo, "intensidade",
                   DICA_DA_FORCA)


def _trilho(valor, teto, passo, campo, papel, titulo, extra=""):
    return (f'<input class="trilho arrasta" type="range" min="0"'
            f' max="{teto}" step="{passo}" value="{valor}"'
            f' data-papel="{papel}" data-campo="{campo}"'
            f' data-hef-alvo="valor"{extra}'
            f' title="{titulo}">')


def _linha_da_forca(pct, vazio=False):
    trilho = _trilho_arrastavel(pct, TETO_DA_FORCA, "mult-pos")
    return (f'<div class="motor mult">{BOTAO_DA_FORCA}{trilho}'
            f'<span class="num" data-campo="mult">{VAZIO if vazio else pct}</span>'
            f'<span class="teto">%</span></div>')


def _trilho_travado():
    return ('<span class="trilho travada" role="img" aria-disabled="true"'
            ' aria-label="Padrão: o sinal do jogo, sem ajuste"></span>')


def _barra_de_motor(valor, sigla, m, ligado, botao, vazio=False):
    campo = f"barra-{sigla}"
    titulo = (f'Quanto da vibração chega a este punho — 0 a {TETO_DO_MOTOR}% do'
              f' degrau da coluna. Em 0, este motor fica mudo. Grava na hora, só'
              f' para este controle.')
    trilho = _trilho(valor, TETO_DO_MOTOR, PASSO_DO_MOTOR, campo, "motor",
                     titulo, extra=f' data-lado="{sigla}"')
    return (f'<div class="motor mult{"" if ligado else " off"}"'
            f' data-campo="motor-{sigla}-pedido" data-hef-alvo="atributo"'
            f' data-hef-atributo="title">'
            f'{botao}{trilho}{_trilho_travado()}'
            f'<span class="num" data-campo="{campo}-pct">'
            f'{VAZIO if vazio else valor}</span>'
            f'<span class="teto">%</span></div>')


def _linha_da_haptica(valor, ligado, vazio=False):
    botao = (f'<button class="haptica-lado lado{" on" if ligado else ""}" '
             f'data-gesto="haptica" '
             f'data-campo="lado-h" data-hef-alvo="classe" '
             f'data-hef-quando="1" '
             f'title="Háptica por áudio — a vibração fina que o jogo envia como som.">'
             f'{glifo("haptica", tam=18)}</button>')
    titulo = (f'A força da háptica por áudio neste controle — 0 a {TETO_DA_HAPTICA}%.'
              f' 50% é o jogo como ele mandou. Grava na hora, só para ele.')
    trilho = _trilho(valor, TETO_DA_HAPTICA, PASSO_DO_MOTOR, "barra-h", "haptica",
                     titulo)
    return (f'<div class="motor mult haptica"'
            f' data-campo="haptica-fora" data-hef-alvo="classe"'
            f' data-hef-classe="fora">'
            f'{botao}{trilho}{_trilho_travado()}'
            f'<span class="num" data-campo="barra-h-pct">'
            f'{VAZIO if vazio else valor}</span>'
            f'<span class="teto no-ar" data-campo="haptica-no-ar"'
            f' data-hef-alvo="classe"'
            f' title="Aceso: há háptica chegando a este controle agora.">%</span></div>')


ESTILO_DA_CENA = "fps"

_ROTULOS_DA_IMERSAO = {
    padroes.SEM_EFEITO: _sem_efeito.ROTULO, **padroes.ROTULOS,
    padroes.DO_ESTILO: do_estilo_dos_motores(
        ESTILO_DA_CENA, lados_do_ritmo_no_perfil({"estilo": ESTILO_DA_CENA}))[0]}

_ROTULOS_DO_HAPTICO = {**formas.ROTULOS, formas.DO_ESTILO: do_estilo_do_haptico(ESTILO_DA_CENA)[0]}

_CAMPO_DO_DO_ESTILO = {GESTO_DO_EFEITO_HAPTICO: CAMPO_DO_DO_ESTILO_HAPTICO,
                       GESTO_DO_EFEITO_IMERSAO: CAMPO_DO_DO_ESTILO_IMERSAO}


def _lista_do_efeito(gesto, campo, campo_dica, nome, escolhas, rotulos, dicas, chegada):
    def _do_estilo(chave):
        if chave != padroes.DO_ESTILO:
            return ""
        return f' data-campo="{_CAMPO_DO_DO_ESTILO[gesto]}" data-hef-alvo="texto"'

    opcoes = "".join(
        _sem_efeito.opcao(dicas[chave], escolhida=i == 0) if chave == _sem_efeito.VALOR
        else (f'<option value="{chave}"{" selected" if i == 0 else ""}{_do_estilo(chave)}>'
              f'{rotulos[chave]}</option>')
        for i, chave in enumerate(escolhas))
    return (f'<div class="efeito-lista"{_a_chegada.dica(chegada)}>'
            f'<span class="vib-efeito-dica" data-campo="{campo_dica}" data-hef-alvo="atributo" '
            f'data-hef-atributo="data-dica" data-dica="{dicas[escolhas[0]]}">'
            f'<select class="vib-efeito" data-gesto="{gesto}" aria-label="{nome}" '
            f'data-campo="{campo}" data-hef-alvo="valor">'
            f'{opcoes}</select></span>{_a_chegada.marca(chegada)}</div>')


LADOS = (("e", ESQ, "esq"), ("d", DIR, "dir"))


VAZIO = "—"


def _endereca_o_tremor(desenho, pref):
    for sigla, m, _k in LADOS:
        ancora = f'id="{pref}-{m["id"]}"'
        if ancora not in desenho:
            raise SystemExit(
                f"ERRO em _endereca_o_tremor({pref!r}): o desenho não tem "
                f"{ancora} — o motor {sigla!r} sai do mapa "
                f"(docs/data/pecas-do-dualsense.csv, coluna `no_svg`), e sem a "
                f"âncora o punho que treme volta a ser o da cena, calado.")
        desenho = desenho.replace(
            ancora,
            f'{ancora} data-campo="treme-{sigla}"'
            f' data-hef-alvo="classe" data-hef-classe="acesa"', 1)
    return desenho


FOLHA_DOS_28 = re.sub(r"</?style[^>]*>", "", monta_.folha_das_cores())

_ABRE_A_TINTA = '<defs id="cores-do-dualsense">'
if _ABRE_A_TINTA not in monta_.DS:
    raise SystemExit(
        "ERRO em aba05: o desenho não tem mais o `<defs id=\"cores-do-"
        "dualsense\">` — os doze modelos que pintam por `url(#…)` ficariam sem "
        "tinta na página.")
TINTA_DOS_28 = (
    monta_.DS[monta_.DS.index(_ABRE_A_TINTA):
              monta_.DS.index('<style id="cores-do-dualsense-folha">')]
    + "</defs>")

BLOCO_DA_TINTA = (
    f'          <svg width="0" height="0" aria-hidden="true"\n'
    f'               style="position:absolute;overflow:hidden">'
    f'{TINTA_DOS_28}</svg>\n')

ENDERECO_DA_COR = ('data-campo="colorway" data-hef-alvo="atributo"'
                   ' data-hef-atributo="data-colorway"')

_FOLHA_PODADA = re.compile(
    r'\s*<style id="[^"]*cores-do-dualsense-folha">.*?</style>', re.S)


def _endereca_a_cor(desenho, pref, cor, com_dono=True):
    quem = f"aba05 · _endereca_a_cor({pref!r})"
    desenho = monta_.troca(
        desenho, quem, f'<svg data-colorway="{cor}" ',
        f'<svg {ENDERECO_DA_COR} data-colorway="{cor}" ' if com_dono
        else f'<svg {ENDERECO_DA_COR} ')
    achadas = _FOLHA_PODADA.findall(desenho)
    if len(achadas) != 1:
        raise SystemExit(
            f"ERRO em {quem}: esperava UMA folha podada dentro do desenho e "
            f"achei {len(achadas)}. A página publica as 28 de uma vez; deixar "
            f"a podada aqui dentro devolveria a este controle uma cor só.")
    return _FOLHA_PODADA.sub("", desenho, count=1)


ESTADO_DO_LUGAR_VAZIO = {"pct": 0,
                         "esq": (False, 0), "dir": (False, 0), "hap": (False, 0)}


def _coluna(c, e=None, conectado=None):
    if conectado is None:
        conectado = c.get("conectado", True)
    e = e or (ESTADO[c["pref"]] if conectado else ESTADO_DO_LUGAR_VAZIO)
    plastico = cor_da_zona(c["cor"])
    acesos = tuple(m["id"] for m, k in ((ESQ, "esq"), (DIR, "dir")) if e[k][0])
    desenho = _endereca_a_cor(
        _endereca_o_tremor(
            svg(f'vb-{c["pref"]}', c["cor"], acesos=acesos, lampadas=False),
            f'vb-{c["pref"]}'),
        f'vb-{c["pref"]}', c["cor"], com_dono=conectado)

    linhas = []
    for sigla, m, k in LADOS:
        ligado, valor = e[k]
        botao = (f'<button class="lado{" on" if ligado else ""}" '
                 f'data-gesto="lado" data-lado="{sigla}" '
                 f'data-campo="lado-{sigla}" data-hef-alvo="classe" '
                 f'data-hef-quando="1" '
                 f'title="{m["nome"]} — {m["nota"]}">'
                 f'{glifo(m["glifo"], tam=18)}</button>')
        linhas.append(_barra_de_motor(valor, sigla, m, ligado, botao,
                                      vazio=not conectado))

    classe = "ctrl" if conectado else "ctrl off"
    marca = ("" if conectado else
             ' data-conectado="nao" title="Nenhum controle neste lugar."')
    tinta = f' style="--plastico:{plastico}"' if conectado else ""
    if conectado:
        rotulo = monta_.rotulo(c, "modelo")
    else:
        rotulo = f'P{c["jogador"]} <span class="pt">•</span> Desconectado'
    return f'''
          <div class="{classe}" data-controle="{c["pref"]}" data-uniq="{c.get("uniq", "")}"{marca}>
            <div class="moldura" data-hef="desenho" data-campo="plastico"
                 data-hef-alvo="plastico"{tinta}>{desenho}</div>
            <div class="rot-ctrl" data-campo="identidade-titulo" data-hef-alvo="atributo"
                 data-hef-atributo="title" title="{re.sub(r"<[^>]+>", "", rotulo)}">{monta_.nome_do_controle(f'<span data-hef="identidade">{rotulo}</span>', plastico if conectado else "")}</div>
            <div class="forca" data-campo="padrao" data-hef-alvo="classe"
                 data-hef-classe="padrao">
              {_linha_da_forca(e["pct"], vazio=not conectado)}
            </div>
            {_linha_da_haptica(e["hap"][1], e["hap"][0], vazio=not conectado)}
            {_lista_do_efeito(GESTO_DO_EFEITO_HAPTICO, CAMPO_DO_EFEITO_HAPTICO,
                              CAMPO_DA_DICA_DO_HAPTICO, "Efeito háptico", formas.ESCOLHAS,
                              _ROTULOS_DO_HAPTICO, formas.DICAS, "haptica")}
            {linhas[0]}
            {linhas[1]}
            {_lista_do_efeito(GESTO_DO_EFEITO_IMERSAO, CAMPO_DO_EFEITO_IMERSAO,
                              CAMPO_DA_DICA_DA_IMERSAO, "Padrão dos motores", padroes.ESCOLHAS,
                              _ROTULOS_DA_IMERSAO, padroes.DICAS, "motores")}
            <div class="acoes-col">
              <button class="btn" data-papel="testar" data-campo="em-teste"
                      data-hef-alvo="classe" data-hef-atributo="aria-pressed"
                      aria-pressed="false">Vibração</button>
              <button class="btn" data-papel="testar-haptica" data-campo="em-teste-h"
                      data-hef-alvo="classe" data-hef-atributo="aria-pressed"
                      aria-pressed="false">Háptica</button>
              <button class="btn vermelho" data-papel="parar"
                      data-hef-rotulo="o texto do botão">Parar</button>
            </div>
          </div>'''


MIOLO = f'''
{BLOCO_DA_TINTA}
    <div class="quadro vib-quadro" data-modo-da-aba="{monta_.MODO_PERSONALIZADO}" data-campo="{GESTO_DO_MODO}"
         data-hef-alvo="atributo" data-hef-atributo="data-modo-da-aba">
      <div class="quadro-topo">
        <span class="quadro-titulo" data-dica="Quanto do que o jogo pede chega a cada controle. A fita do topo não escolhe nada aqui">Vibração</span>
        {monta_.modo_auto(GESTO_DO_MODO, governa=GOVERNA, dica=DICA_DO_AUTOMATICO)}{monta_.vaga_da_extensao(GESTO_DO_MODO, GOVERNA)}
      </div>
      <div class="quadro-corpo">
        <div class="vib">

          <div class="rotulos">
            <div class="cel-des">
              <span class="sec-rot" data-dica="O lado que treme acende em laranja; o contorno na cor do plástico diz de quem é o controle. Apagado é lado desligado">Controle</span>
            </div>
            <div><span class="sec-rot" data-dica="{DICA_DA_FORCA}. {DICA_DO_TETO_DA_MESA}">Força da vibração</span></div>
            <div><span class="sec-rot" data-dica="A vibração fina que o jogo envia como som, no cabo e no BT. O risco no meio é 50%: o jogo como ele mandou. {DICA_DO_TETO_DA_MESA}">Sensor háptico</span></div>
            <div><span class="sec-rot" data-dica="A forma do toque háptico deste controle. Do estilo segue o estilo e o «—» cala o toque; a força é a do Sensor háptico">Efeito háptico</span></div>
            <div><span class="sec-rot" data-dica="Motor do punho esquerdo: contrapeso maior, som grosso. Desligue um lado e aquele punho para de tremer">{ESQ["rot"]}</span></div>
            <div><span class="sec-rot" data-dica="Motor do punho direito: contrapeso menor, som fino">{DIR["rot"]}</span></div>
            <div><span class="sec-rot" data-dica="O padrão dos motores deste controle. Do estilo segue o estilo e o «—» cala os motores; o Testar toca o padrão escolhido">Padrão dos motores</span></div>
            <div><span class="sec-rot" data-dica="Vibração treme os motores deste controle até o Parar, seguindo ao vivo as barras da coluna. Háptica toca a vibração fina pelo som, com a força do Sensor háptico. No mesmo controle ligar um desliga o outro, e cada controle tem o seu teste. Parar corta os dois deste controle e devolve a vibração dele ao jogo. {DICA_DOS_VALORES_QUE_PASSAM}">Testar agora</span></div>
          </div>
{"".join(_coluna(c) for c in MESA)}

        </div>
        <div class="vib-estado" id="vib-estado">{html_do_estado(textos_do_estado(CENA_DO_ESTADO))}</div>
      </div>
    </div>
'''

CSS_DAS_MEDIDAS = f"""
  .vib{{
    --larg-rot:{monta_.larg_rotulos('05-vibracao')}px;
    --gap-col:{monta_.GAP_DAS_COLUNAS}px;
  }}
"""

def _colunas_do_corpo(corpo):
    import re as _re
    ate_a_faixa = corpo.split('class="vib-estado"', 1)[0]
    achados = {}
    for pedaco in ate_a_faixa.split('<div class="ctrl')[1:]:
        abre = pedaco.split(">", 1)[0]
        quem = _re.search(r'data-controle="(p\d+)"', abre)
        if quem:
            achados[quem.group(1)] = pedaco
    return achados


def _conferir(doc):
    import re as _re
    corpo = doc.split('<div class="miolo">', 1)[-1].split('<div class="nota">', 1)[0]
    corpo = _re.sub(r"<!--.*?-->", "", corpo, flags=_re.S)
    corpo = _re.sub(r"<style[^>]*>.*?</style>", "", corpo, flags=_re.S)
    if len(corpo) < 2000:
        raise SystemExit("ERRO: a régua não achou o miolo desta aba.")
    falhas = []

    def exigir(cond, oque):
        if not cond:
            falhas.append(oque)

    vazios = [c for c in MESA if not c.get("conectado", True)]
    blocos = _colunas_do_corpo(corpo)
    exigir(corpo.count('class="ctrl off"') == len(vazios),
           f"os lugares vazios marcados `ctrl off` não são {len(vazios)}")
    exigir(corpo.count('data-conectado="nao"') == len(vazios),
           f"os lugares vazios marcados `data-conectado=\"nao\"` não são "
           f"{len(vazios)}")
    exigir("ctrl vazia" not in corpo,
           "a classe `vazia` voltou ao cartão — o piloto tira a `off` e o "
           "`data-conectado`, e não conhece a `vazia`: o lugar ficaria cinza "
           "para sempre com o dado chegando por baixo")
    exigir(len(blocos) == len(MESA),
           f"a régua não achou as {len(MESA)} colunas: {sorted(blocos)}")
    for c in vazios:
        exigir(f'P{c["jogador"]} <span class="pt">•</span> Desconectado' in corpo,
               f"a coluna do P{c['jogador']} não diz Desconectado")
        exigir(c["nome"] not in corpo,
               f"o nome do plástico {c['nome']!r} voltou a uma coluna vazia")
        bloco = blocos.get(c["pref"], "")
        exigir("data-colorway=" not in bloco,
               f"o lugar vazio {c['pref']} afirma um modelo de controle — o "
               f"ENDEREÇO da cor vai nos quatro, o VALOR só em quem tem "
               f"aparelho")
        exigir("--plastico:" not in bloco,
               f"o lugar vazio {c['pref']} afirma uma cor de plástico — mesma "
               f"regra do `data-colorway` logo acima")
    for alvo in (".motor > *", ".efeito-lista > *", ".acoes-col > *"):
        exigir(f'.vib .ctrl[data-conectado="nao"] {alvo}' in doc,
               f"a folha deixou de esconder `{alvo}` num lugar sem controle — "
               f"os trilhos e o `Testar` voltam a ficar clicáveis "
               f"para um aparelho que não está na mesa")
    exigir('.vib .ctrl[data-conectado="nao"]:not(' not in doc,
           "voltou uma exceção ao `[data-conectado=\"nao\"]` na folha desta "
           "aba — a exceção separa o lugar que NASCE vazio do que esvazia ao vivo, e "
           "duas caras para o mesmo estado na mesma tela é o que esta aba mais "
           "persegue")
    exigir(corpo.count('class="trilho arrasta"') == len(MESA) * (1 + len(LADOS) + 1),
           "os trilhos arrastáveis não são os mesmos nos quatro lugares")
    exigir("--r-passo:calc(var(--r-ar) * 2)" in doc, "o passo deixou de ser o dobro do ar")
    exigir("top:calc(var(--r-ar) * -1)" in doc or "top:-var(--r-ar)" in doc
           or "top: calc(var(--r-ar) * -1)" in doc,
           "a divisória saiu do meio do vão")
    exigir(".rotulos > *{align-items:flex-start;text-align:left}" in doc,
           "os rótulos voltaram a alinhar à direita")
    campos = set(_re.findall(r'data-campo="([^"]+)"', corpo))
    papeis = set(_re.findall(r'data-papel="([^"]+)"', corpo))
    exigir(not (campos & papeis),
           f"nome que é valor E clique ao mesmo tempo: {sorted(campos & papeis)} — "
           f"a pintura escreve o valor dentro do botão")
    for c in MESA:
        exigir(f'data-controle="{c["pref"]}"' in corpo,
               f'a coluna do {c["pref"]} não tem data-controle')
    exigir(corpo.count('data-controle="p') == len(MESA),
           f'as colunas endereçadas não são {len(MESA)}')
    exigir('id="vib-estado"' in corpo, "a faixa de estado sumiu da aba")
    cena = textos_do_estado(CENA_DO_ESTADO)
    exigir(cena == [],
           f"a cena do estado voltou a acender linha permanente: {cena} — a "
           f"decisão de 07/09/2026 é que, com a mesa quieta, não há texto "
           f"nenhum sob a grade")
    exigir('id="vib-estado"></div>' in corpo,
           "a faixa de estado não nasce vazia no desenho — com a mesa quieta "
           "a faixa não tem o que dizer, e o que estiver ali é prosa cravada")
    exigir(".vib-estado:empty{display:none}" in doc,
           "sumiu a regra que esconde a faixa vazia: sem a regra a faixa vira uma "
           "tira de nada debaixo da grade")
    _com_pedidos = {"rumble_policy": "economia",
                    "rumble_ff": {"plays": 12, "nao_nulos": 12, "vpads": 1}}
    exigir(textos_do_estado(_com_pedidos) == [],
           f"a faixa voltou a falar sobre o que o JOGO pediu: "
           f"{textos_do_estado(_com_pedidos)} — a faixa saiu por ordem de "
           f"07/09/2026")
    for sigla, _m, _k in LADOS:
        exigir(corpo.count(f'data-campo="treme-{sigla}"') == len(MESA),
               f"o motor {sigla!r} não tem endereço em cada uma das "
               f"{len(MESA)} colunas — sem ele o tremor do controle que chegar "
               f"naquele lugar não tem onde pousar")
    exigir(corpo.count('data-hef-classe="acesa"') == len(LADOS) * len(MESA),
           "a classe do tremor não é a `acesa` do desenho compartilhado")
    for c in vazios:
        exigir(' acesa' not in blocos.get(c["pref"], ""),
               f"o lugar vazio {c['pref']} nasceu com um punho ACESO — o "
               f"endereço vai nos quatro, a classe só em quem tremeu de verdade")
    for frase, nome in ((DICA_DO_TETO_DA_MESA, "o teto da mesa"),
                        (DICA_DOS_VALORES_QUE_PASSAM, "os valores que passam pela intensidade")):
        exigir(frase in corpo, f"a dica perdeu a frase da janela estável: {nome}")
    _achou = _re.search(r'data-dica="([^"]*)">Sensor háptico</span>', corpo)
    _haptica = _achou.group(1) if _achou else ""
    exigir(_haptica and DICA_DO_TETO_DA_MESA in _haptica
           and _haptica.index("O risco no meio é 50%")
           < _haptica.index(DICA_DO_TETO_DA_MESA),
           "o «?» da sensor háptico perdeu a frase do teto do perfil de bateria (logo depois do 50%)")
    sobrando = papeis - set(PAPEIS_QUE_SAO_GESTO)
    exigir(not sobrando,
           f"`data-papel` sem gesto que atenda: {sorted(sobrando)} — o ouvinte "
           f"do piloto lê todo `data-papel` como nome de gesto, e um nome que "
           f"nenhum pacote registra vira clique que não responde. Use "
           f"`data-hef` para endereço que é só pintura")

    arrastaveis = _re.findall(r'<input class="trilho arrasta"[^>]*>', corpo)
    por_papel = {}
    for tag in arrastaveis:
        achado = _re.search(r'data-papel="([^"]+)"', tag)
        por_papel.setdefault(achado.group(1) if achado else "", []).append(tag)
    exigir(len(por_papel.get("intensidade", [])) == len(MESA),
           f"as barras 'Personalizado' arrastáveis não são {len(MESA)} "
           f"(achei {len(por_papel.get('intensidade', []))}) — a de cada lugar "
           f"tem de ser um `<input type=range>`, senão o clique chega "
           f"ao pacote sem número")
    for tag in por_papel.get("intensidade", []):
        exigir(f'max="{TETO_DA_FORCA}"' in tag,
               f"a barra da Força não vai até {TETO_DA_FORCA}% — o desenho de "
               f"18/10 é o trilho de 0 a 200 (o corte em 100% estava errado)")
        exigir(f'step="{PASSO_DA_FORCA}"' in tag,
               f"o passo da Força não é {PASSO_DA_FORCA} — o desenho de 18/10 "
               f"anda de 5 em 5")
    da_haptica = por_papel.get("haptica", [])
    de_motor = por_papel.get("motor", [])
    exigir(len(da_haptica) == len(MESA),
           f"a barra da háptica por áudio não está nos {len(MESA)} lugares "
           f"(achei {len(da_haptica)})")
    for tag in da_haptica:
        exigir(f'max="{TETO_DA_HAPTICA}"' in tag and 'data-campo="barra-h"' in tag,
               f"a barra da háptica não para em {TETO_DA_HAPTICA}% ou perdeu o "
               f"endereço `barra-h` — o teto é o dos motores")
    exigir(TETO_DA_HAPTICA == TETO_DO_MOTOR,
           f"o «Sensor háptico» para em {TETO_DA_HAPTICA}% e os motores em {TETO_DO_MOTOR}%")
    exigir('class="quadro criar' not in corpo and "Criar efeitos novos" not in corpo,
           "o «Criar efeitos novos» voltou à Vibração: ele não criava nada que se usasse")
    exigir(".vib > .rotulos > :not(:first-child)::before{display:block}" in doc
           and ".vib > .rotulos > .cel-des{grid-row:span 2}" in doc
           and ".vib > .ctrl > .acoes-col::before{display:none}" in doc,
           "o «Controle» deixou de cobrir o desenho e o nome, ou a linha de «Testar agora» voltou às colunas")
    exigir(corpo.count('class="nome-do-controle"') == len(MESA),
           "o nome do controle saiu da fonte única monta.nome_do_controle, a mesma da Iluminação")
    exigir(".vib .forca .trilho.arrasta{height:9px" in doc,
           "a «Força da vibração» perdeu o trilho largo que a separa das outras três barras")
    exigir(len(de_motor) == len(LADOS) * len(MESA),
           f"as barras de motor arrastáveis não são {len(LADOS) * len(MESA)} "
           f"(achei {len(de_motor)}) — cada LUGAR tem UMA por punho, e é "
           f"o que fecha a `SEM_DONO['barra:motor']`")
    for sigla, _m, _k in LADOS:
        do_lado = [t for t in de_motor if f'data-lado="{sigla}"' in t]
        exigir(len(do_lado) == len(MESA),
               f"a barra do motor {sigla!r} não tem `data-lado` em cada um dos "
               f"{len(MESA)} lugares — sem ele o gesto não sabe qual das duas "
               f"foi arrastada")
        for tag in do_lado:
            exigir(f'data-campo="barra-{sigla}"' in tag,
                   f"a barra do motor {sigla!r} não usa o endereço novo "
                   f"`barra-{sigla}` — `motor-{sigla}-pct` é a LEITURA de 0 a "
                   f"255 da página publicada, e escrever ali um multiplicador "
                   f"põe o cursor no lugar errado")
    for tag in de_motor:
        exigir(f'max="{TETO_DO_MOTOR}"' in tag,
               f"a barra de motor não para em {TETO_DO_MOTOR}% — o teto é o "
               f"`MOTOR_PCT_MAX` do esquema, e passar dele daria à mesma peça "
               f"duas portas para o mesmo estouro")
        exigir(f'step="{PASSO_DO_MOTOR}"' in tag,
               f"o passo da barra de motor não é {PASSO_DO_MOTOR} — a borda "
               f"aceita todo inteiro de 0 a {TETO_DO_MOTOR}, e um passo maior "
               f"esconderia valores que o produto grava sem reclamar")
    for morto in ('data-campo="trava"', '<span class="sec-rot">Estado'):
        exigir(morto not in corpo,
               f"{morto!r} voltou à aba 05 — a faixa de estado saiu em "
               f"05/09/2026 por decisão de produto: a faixa não fazia sentido")
    exigir("--r-estado" not in doc,
           "`--r-estado` voltou à folha da aba 05 — a faixa cuja altura ele "
           "reservava saiu em 05/09/2026, e altura guardada para linha que não "
           "existe é rolagem paga por nada")
    exigir(doc.count("minmax(var(--r-efeito),1fr) minmax(var(--r-acoes),1fr);") == 1,
           "a grade da aba 05 deixou de terminar no `--r-acoes` em fração, depois da faixa do "
           "efeito imersão — a oitava faixa saiu em 05/09/2026 e as duas listas entraram em "
           "15/10/2026")
    _ordem = _re.findall(r'<span class="sec-rot"[^>]*>([^<]+)</span>',
                         corpo.split('<div class="rotulos">', 1)[-1].split('<div class="ctrl', 1)[0])
    exigir(_ordem == ["Controle", "Força da vibração", "Sensor háptico", "Efeito háptico",
                      ESQ["rot"], DIR["rot"], "Padrão dos motores",
                      "Testar agora"],
           f"as faixas da aba 05 saíram da ordem do desenho A: {_ordem}")
    for gesto, rotulos, escolhas in (
            (GESTO_DO_EFEITO_HAPTICO, _ROTULOS_DO_HAPTICO, formas.ESCOLHAS),
            (GESTO_DO_EFEITO_IMERSAO, _ROTULOS_DA_IMERSAO, padroes.ESCOLHAS)):
        _listas = _re.findall(
            r'<select class="vib-efeito" data-gesto="' + gesto + r'"[^>]*>(.*?)</select>',
            corpo, flags=_re.S)
        exigir(len(_listas) == len(MESA),
               f"a lista {gesto!r} não está nas {len(MESA)} colunas (achei {len(_listas)})")
        for opcoes in _listas:
            _valores = _re.findall(r'<option value="([^"]+)"[^>]*>([^<]+)</option>', opcoes)
            exigir(tuple(v for v, _r in _valores) == tuple(escolhas)
                   and [r for _v, r in _valores] == [rotulos[c] for c in escolhas],
                   f"as opções de {gesto!r} não são as da lista do produto, na ordem da lista")
            exigir(_valores[:1] == [(_sem_efeito.VALOR, _sem_efeito.ROTULO)]
                   and _valores[1][0] == "do_estilo"
                   and _valores[1][1].startswith(f"{ROTULO_DO_DO_ESTILO} · "),
                   f"a lista {gesto!r} não abre com o «—» e o «Do estilo» que diz o que é")
            exigir(f'value="do_estilo" data-campo="{_CAMPO_DO_DO_ESTILO[gesto]}"' in opcoes,
                   f"o «Do estilo» da lista {gesto!r} perdeu o endereço do texto dele")
            exigir(_re.findall(r'<option value="([^"]+)"[^>]*selected', opcoes) == [_sem_efeito.VALOR],
                   f"a lista {gesto!r} não nasce com o «—» escolhido")
    exigir("grid-template-rows:var(--r-des) var(--r-nome) minmax(var(--r-forca),1fr)" in doc
           and f"--r-des:{monta_.ALTURA_DO_DESENHO}px;" in doc
           and "grid-template-rows:minmax(0,1fr)" in doc,
           "o desenho da aba 05 deixou a altura da Iluminação (monta.ALTURA_DO_DESENHO), ou as "
           "faixas de baixo deixaram de encher o quadro")
    _testar = _re.search(r'data-dica="([^"]*)">Testar agora</span>', corpo)
    exigir(_testar is not None,
           'o rótulo "Testar agora" saiu da coluna de rótulos — sem ele não há '
           "onde a dica morar")
    exigir(_testar is not None and DICA_DOS_VALORES_QUE_PASSAM in _testar.group(1),
           'a nota do Testar não está na dica do "Testar agora" — a 05-Q2 manda '
           'as duas na dica')
    exigir(corpo.count(DICA_DOS_VALORES_QUE_PASSAM) == 1,
           "a nota do Testar aparece mais de uma vez na mesma tela")
    exigir('class="seg"' not in corpo and "data-forca=" not in corpo,
           "os botões da Força voltaram à tela — o desenho de 18/10 (r3b-05-12) "
           "os tirou: a Força é só o trilho com a porcentagem")

    _faixa = corpo.split('class="vib-estado"', 1)[-1].split(">", 1)[0]
    exigir("data-hef-recado" not in _faixa,
           "a faixa voltou a declarar lugar de recado — o piloto não põe mais "
           "frase na tela, e um endereço que ninguém lê é dado morto")
    exigir(".vib-estado .est.recibo{color:var(--green)}" in doc
           and ".vib-estado .est.recibo .sinal{color:var(--green)}" in doc,
           "o tom `recibo` da faixa não é verde — e verde é a cor que esta "
           "casa usa para o que deu certo em todas as dez abas")
    exigir("--orange" not in doc.split(".vib-estado .est.recibo", 1)[-1]
           .split("}", 2)[0],
           "o recibo da faixa ficou laranja — laranja é o `alerta`, e alerta "
           "sobre um clique que gravou ensina que o botão falha")

    _marcas = _re.compile(
        r'data-campo="([^"]+)"'
        r'|data-hef-alvo="([^"]+)"'
        r'|data-hef-classe="([^"]+)"'
        r'|data-hef-quando="([^"]+)"'
        r'|data-hef-atributo="([^"]+)"')

    def _enderecos(html):
        achados = set()
        for grupo in _marcas.findall(html):
            achados.add(next(x for x in grupo if x))
        return achados

    if len(blocos) == len(MESA):
        _por_lugar = {pref: _enderecos(html) for pref, html in blocos.items()}
        _padrao = _por_lugar[MESA[0]["pref"]]
        for c in MESA[1:]:
            _dele = _por_lugar[c["pref"]]
            exigir(_dele == _padrao,
                   f"o lugar {c['pref']} não tem os mesmos endereços do "
                   f"{MESA[0]['pref']} — faltam {sorted(_padrao - _dele)} e "
                   f"sobram {sorted(_dele - _padrao)}. O piloto pinta dentro do "
                   f"bloco daquele `data-controle`: um endereço a menos é dado "
                   f"chegando sem ter onde pousar; um a mais é pintura que "
                   f"nunca acontece")
        exigir(len(_padrao) >= 14,
               f"a régua dos quatro lugares mede {len(_padrao)} endereços e "
               f"eram 14 em 06/09 — a régua ficou verde por VACUIDADE, que é o "
               f"jeito de esta guarda deixar de guardar")

    if falhas:
        raise SystemExit("ERRO em 05-vibracao — decisão desfeita:\n  "
                         + "\n  ".join(f"- {f}" for f in falhas))


if __name__ == "__main__":
    import os
    import shutil
    import tempfile

    _real = onde.saida()
    _prova = pathlib.Path(tempfile.mkdtemp(prefix="hefesto-prova-05-"))
    for _vizinha in _real.glob("*.html"):
        shutil.copy2(_vizinha, _prova / _vizinha.name)
    os.environ[onde._DESVIO] = str(_prova)
    n = monta("05-vibracao", "Vibração", MIOLO,
              CSS + CSS_DAS_MEDIDAS + FOLHA_DOS_28 + _a_chegada.CSS)
    _conferir(onde.pagina("05-vibracao.html").read_text())
    shutil.copyfile(_prova / "05-vibracao.html", _real / "05-vibracao.html")
    shutil.rmtree(_prova)
    print(f"05-vibracao: OK, {n} divs · {len(CONECTADOS)} conectado(s) "
          f"+ {len(MESA) - len(CONECTADOS)} lugar(es) vazio(s) · motores do mapa: "
          f'{ESQ["id"]} / {DIR["id"]}')
