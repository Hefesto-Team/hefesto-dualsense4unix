#!/usr/bin/env python3
import functools
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import onde
import monta
import caixa_da_janela
from tokens_do_topo import raiz_do_topo

from hefesto_dualsense4unix.core.roteador_de_movimento import (
    SEGUNDOS_DO_ZERO,
    SENSIBILIDADE_MAX,
    SENSIBILIDADE_MIN,
    SENSIBILIDADE_PADRAO,
)
from hefesto_dualsense4unix.utils.repo_files import ler_arquivo_do_repo

SEGUNDOS = f"{SEGUNDOS_DO_ZERO:g}"

ZERO_PARADO = "parado"
ZERO_MEDINDO = "medindo"
ZERO_PRONTO = "pronto"
ZERO_MEXEU = "mexeu"
ESTADOS_DO_ZERO = (ZERO_PARADO, ZERO_MEDINDO, ZERO_PRONTO, ZERO_MEXEU)
O_QUE_FAZER_QUANDO_MEXEU = "Deixe parado e comece de novo"

SEM_LEITURA = "—"

FAMILIAS = (("giro", "Giroscópio"), ("accel", "Acelerômetro"))

SEM_CONTROLE = ("Nenhum controle conectado. Ligue um pelo cabo ou pelo rádio "
                "e ele aparece aqui.")

TITULO = "Calibrar giroscópio"
ROTULO_SENSIBILIDADE = "O quanto um gesto anda"
ROTULO_TREMOR = "Ignorar tremor até"
UNIDADE_DO_TREMOR = "graus/s"
TREMOR = (1, 60, 3)
EIXO_DA_MIRA = (SENSIBILIDADE_MIN, SENSIBILIDADE_MAX, SENSIBILIDADE_PADRAO)

AJUDA_DA_PAGINA = "Mede o zero de cada controle parado"
PASSOS = (
    ("e-parado", "Deixe parados", "Numa superfície plana, sem tocar"),
    ("e-medindo", f"Medindo {SEGUNDOS} s", "Encostar recomeça a conta"),
    ("e-pronto", "Pronto", "O zero fica guardado e vale em todo jogo"),
)
LUGARES = 4

from hefesto_dualsense4unix.core.remapeamento_de_botao import (  # noqa: E402
    REMAPEAVEIS,
)

ROTULO_SEGURAR = "Só enquanto eu segurar"
ROTULO_SEMPRE = "Sempre"
SEMPRE = "sempre"
ROTULO_MESMO_PARADO = "Mesmo parado"
MESMO_PARADO = "mesmo_parado"
ROTULO_INVERTER = "Inverter"
INVERTER = (
    ("lado", "Esquerda e direita", "inverter_horizontal"),
    ("cima-baixo", "Cima e baixo", "inverter_vertical"),
)
EIXOS_DA_MIRA = (
    ("mira-sensibilidade-h", INVERTER[0][1], "sensibilidade_h",
     "Em 0, a mira não anda para os lados"),
    ("mira-sensibilidade-v", INVERTER[1][1], "sensibilidade_v",
     "Em 0, a mira não anda para cima nem para baixo"),
)

_PECA_DO_BOTAO = {"l3": "stick_l", "r3": "stick_r", "create": "share"}


@functools.lru_cache(maxsize=1)
def _pecas() -> dict:
    import csv

    linhas = [x for x in (ler_arquivo_do_repo("docs/data/pecas-do-dualsense.csv") or "")
              .splitlines() if x and not x.startswith("#")]
    return {p["id"]: p for p in csv.DictReader(linhas)}


def nome_do_botao(botao, pecas=None):
    p = (pecas or _pecas())[_PECA_DO_BOTAO.get(botao, botao)]
    if len(p["nome"]) <= 8:
        return p["nome"]
    for a in p["apelidos"].split("|"):
        if a.isalnum() and len(a) <= 3:
            return a
    return p["nome"]


def _opcoes_do_segurar():
    pecas = _pecas()
    return [(SEMPRE, ROTULO_SEMPRE), (MESMO_PARADO, ROTULO_MESMO_PARADO)] + [
        (b, nome_do_botao(b, pecas)) for b in REMAPEAVEIS]


def plural(quantos: int, um: str, muitos: str) -> str:
    return um if quantos == 1 else muitos


def contagem(quantos: int) -> str:
    if quantos <= 0:
        return ""
    return f"{quantos} {plural(quantos, 'controle conectado', 'controles conectados')}"


CSS = """
  :root{
    @RAIZ_DA_CASA@
    --f:'Space Grotesk',system-ui,sans-serif;
    --m:'JetBrains Mono',ui-monospace,monospace;
  }
  *{box-sizing:border-box;margin:0;padding:0}
  body{background:var(--fundo-da-pagina);color:var(--fg);font-family:var(--f);
       display:flex;flex-direction:column;align-items:center;gap:16px}
  .mono{font-family:var(--m)}
  .cx{background:var(--app-bg);border-radius:11px;
      border:1px solid var(--border-sutil);overflow:hidden;
      display:flex;flex-direction:column}
  .topo{padding:15px 20px;border-bottom:1px solid var(--border-sutil);
        position:relative;padding-left:132px;flex:0 0 auto}
  h1{font-size:var(--letra-4);font-weight:700;display:flex;align-items:center;gap:9px}
  h1 .p{color:var(--pink)}
  .perfil-ativo{position:absolute;right:20px;top:17px;display:flex;align-items:center;gap:7px;
                padding:5px 11px;border-radius:7px;border:1px solid var(--linha);
                background:var(--panel)}
  .pa-rot{font-size:var(--letra-2);color:var(--fg);white-space:nowrap}
  .pa-nome{font-size:var(--letra-2);color:var(--pink);font-weight:600;white-space:nowrap;max-width:360px;
           overflow:hidden;text-overflow:ellipsis}
  .voltar{position:absolute;left:20px;top:17px;display:inline-flex;align-items:center;
          gap:6px;padding:5px 11px;border-radius:7px;text-decoration:none;
          border:1px solid var(--border-forte);background:var(--panel);
          color:var(--texto-suave);font-size:var(--letra-1)}
  .voltar:hover{border-color:var(--comment);color:var(--fg)}

  .corpo{padding:18px 20px 20px;display:flex;flex-direction:column;gap:14px;
         flex:1;min-height:0;overflow-y:auto}

  .et{position:absolute;width:0;height:0;opacity:0;pointer-events:none}

  .passos{display:flex;gap:9px}
  .passo{flex:1;display:flex;gap:9px;align-items:center;height:32px;
         padding:0 12px;border-radius:8px;border:1px solid var(--border-sutil);
         background:var(--panel);cursor:pointer}
  .passo .n{flex:0 0 20px;height:20px;border-radius:50%;display:flex;
            align-items:center;justify-content:center;font-family:var(--m);
            font-size:var(--letra-1);border:1px solid var(--border-forte);color:var(--fg)}
  .passo b{font-size:var(--letra-2);font-weight:600}
  #e-parado:checked  ~ .passos .passo:nth-child(1),
  #e-medindo:checked ~ .passos .passo:nth-child(2),
  #e-pronto:checked  ~ .passos .passo:nth-child(3){
    border-color:var(--purple);background:var(--sel-bg)}
  #e-parado:checked  ~ .passos .passo:nth-child(1) .n,
  #e-medindo:checked ~ .passos .passo:nth-child(2) .n,
  #e-pronto:checked  ~ .passos .passo:nth-child(3) .n{
    border-color:var(--purple);color:var(--fg)}

  .grade{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));column-gap:11px;
         grid-template-rows:auto minmax(0,1fr);flex:1 0 auto}
  .controles,.mira-cx{display:contents}
  .lugar{grid-row:span 2;border:1px dashed var(--border-forte);border-radius:9px;
         display:flex;align-items:center;justify-content:center;
         font-family:var(--m);font-size:var(--letra-5);color:var(--border-forte)}
  .vazio{grid-column:1 / -1;padding:22px 14px;text-align:center;border-radius:9px;
         border:1px dashed var(--border-forte);background:var(--panel);
         color:var(--fg);font-size:var(--letra-2);line-height:19px}
  .ctr{border:2px solid var(--plastico,var(--border-forte));border-bottom:0;
       border-radius:9px 9px 0 0;
       background:var(--panel);padding:11px 12px 10px;display:flex;
       flex-direction:column;gap:8px;min-width:0}
  .ctr-topo{display:flex;align-items:center;gap:9px;min-width:0}
  .ctr .nome{font-size:var(--letra-2);color:var(--fg);line-height:max(15px,calc(2em - 12px));white-space:nowrap;
             overflow:hidden;text-overflow:ellipsis;flex:1 1 auto;min-width:0}
  .ctr .nome .l1{display:flex;align-items:center;gap:6px;min-width:0;margin-bottom:2px}
  .ctr .nome .l1 b{flex:0 1 auto;min-width:0}
  .ctr .nome b{color:var(--fg);font-weight:600;display:inline-flex;max-width:100%;
               vertical-align:top}
  .ctr .nome .quem-nome{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .ctr .nome .quem-num{white-space:pre}
  .ds-svg{width:60px;height:auto;flex:0 0 60px}
  .selo{margin-left:auto;flex:0 0 auto;font-size:var(--letra-1);line-height:13px;padding:2px 8px;border-radius:6px;
        border:1px solid var(--border-forte);color:var(--fg);white-space:nowrap}
  #e-medindo:checked ~ .grade .selo:not([data-zero]),
  .selo[data-zero="medindo"]{border-color:var(--orange);color:var(--orange)}
  #e-pronto:checked  ~ .grade .selo:not([data-zero]),
  .selo[data-zero="pronto"]{border-color:var(--green);color:var(--green)}
  .selo[data-zero="mexeu"]{border-color:var(--fg);color:var(--fg)}
  .selo .t2,.selo .t3,.selo .t4{display:none}
  #e-medindo:checked ~ .grade .selo:not([data-zero]) .t1,
  #e-medindo:checked ~ .grade .selo:not([data-zero]) .t3,
  #e-pronto:checked  ~ .grade .selo:not([data-zero]) .t1,
  #e-pronto:checked  ~ .grade .selo:not([data-zero]) .t2,
  .selo[data-zero]:not([data-zero="parado"]) .t1{display:none}
  #e-medindo:checked ~ .grade .selo:not([data-zero]) .t2,
  #e-pronto:checked  ~ .grade .selo:not([data-zero]) .t3,
  .selo[data-zero="medindo"] .t2,
  .selo[data-zero="pronto"] .t3,
  .selo[data-zero="mexeu"] .t4{display:inline}

  .leitura{border-top:1px solid var(--border-sutil);padding-top:9px;
           display:flex;flex-direction:column;gap:8px}
  .lin{display:flex;align-items:center;gap:7px;font-family:var(--m);font-size:var(--letra-1)}
  .lin + .lin{margin-top:calc(11px - 1em)}
  .lin > .r{flex:0 0 82px;color:var(--fg)}
  .lin > .v{flex:0 0 52px;text-align:right;color:var(--texto-suave)}
  .lin > .g{flex:1;height:4px;border-radius:2px;background:var(--border-sutil);
            position:relative;overflow:hidden;color:var(--border-forte)}
  .lin > .g::after{content:"";position:absolute;top:0;bottom:0;left:50%;width:2px;
                   background:var(--comment);transform:translateX(-1px);z-index:1}
  .lin > .g > i{position:absolute;top:0;bottom:0;border-radius:2px;
                background:currentColor}
  .lin > .g > i.neg{right:50%}
  .lin > .g > i.pos{left:50%}
  #e-pronto:checked ~ .grade .lin > .g::after{background:var(--green)}

  .barra{height:6px;border-radius:3px;background:var(--border-sutil);overflow:hidden}
  .barra > i{display:block;height:100%;width:0;background:var(--purple)}
  #e-medindo:checked ~ .rodape .barra > i{width:58%}
  #e-pronto:checked  ~ .rodape .barra > i{width:100%;background:var(--green)}

  .rodape{display:flex;align-items:center;gap:13px;margin-top:auto}
  .rodape .acoes{display:flex;gap:9px}
  .rodape .barra{flex:1}
  .quantos{font-size:var(--letra-1);color:var(--fg);white-space:nowrap}
  .btn{height:34px;width:150px;padding:0 15px;border-radius:8px;font-size:var(--letra-2);cursor:pointer;
       border:1px solid var(--border-forte);background:var(--panel);color:var(--texto-suave);
       display:inline-flex;align-items:center;justify-content:center;text-decoration:none;
       white-space:nowrap;font-family:inherit}
  .btn:hover{border-color:var(--comment);color:var(--fg)}
  .btn.fazer{border-color:var(--green);background:var(--green);color:var(--app-bg);
             font-weight:600}
  .btn.fazer:hover{color:var(--app-bg);filter:brightness(1.08)}
  .btn .t2,.btn .t3{display:none}
  #e-medindo:checked ~ .rodape .btn.fazer .t1,
  #e-medindo:checked ~ .rodape .btn.fazer .t3,
  #e-pronto:checked  ~ .rodape .btn.fazer .t1,
  #e-pronto:checked  ~ .rodape .btn.fazer .t2{display:none}
  #e-medindo:checked ~ .rodape .btn.fazer .t2,
  #e-pronto:checked  ~ .rodape .btn.fazer .t3{display:inline}
  #e-medindo:checked ~ .rodape .btn.fazer{border-color:var(--orange);background:var(--orange)}

  .mira{min-width:0;display:flex;flex-direction:column;gap:13px;
        padding:9px 12px 12px;border-radius:0 0 9px 9px;
        border:2px solid var(--plastico,var(--border-forte));border-top:0;
        background:var(--panel);position:relative}
  .mira .quem{font-size:var(--letra-3)}
  .mira > .desl{margin-top:calc(18px - 1.5em)}
  .mira::before{content:"";position:absolute;left:12px;right:12px;top:0;
                border-top:1px solid var(--border-sutil)}
  .desl{display:grid;grid-template-columns:1fr auto;align-items:center;
        column-gap:8px;row-gap:3px;font-size:var(--letra-1)}
  .desl .r{color:var(--texto-suave);white-space:nowrap;overflow:hidden;
           text-overflow:ellipsis;min-width:0}
  .desl .n{grid-row:1;grid-column:2;font-family:var(--m);font-size:var(--letra-1);
           color:var(--fg);white-space:nowrap}
  .desl .un{color:var(--fg)}
  .desl .trilho{grid-row:2;grid-column:1 / -1;width:100%;height:24px}
  .desl .lista,.desl .inverter{grid-row:2;grid-column:1 / -1}
  .desl .lista{width:100%;height:24px;padding:0 8px;border-radius:6px;
               border:1px solid var(--border-forte);background:var(--app-bg);
               color:var(--fg);font-family:inherit;font-size:var(--letra-1);line-height:calc(2em / 3 + 8px);cursor:pointer}
  .desl .lista:hover{border-color:var(--comment)}
  .desl .lista option{background:var(--panel);color:var(--fg)}
  .inverter{display:grid;grid-template-columns:1fr;gap:6px}
  .inverter .sw{justify-content:center}
  .inverter .sw{height:24px;border-radius:6px;font-size:var(--letra-1);font-family:inherit;
    cursor:pointer;border:1px solid var(--green);background:rgba(80,250,123,.09);
    color:var(--green);display:inline-flex;align-items:center;gap:6px;padding:0 10px;
    white-space:nowrap}
  .inverter .sw .p{width:6px;height:6px;border-radius:50%;background:var(--green);
    box-shadow:0 0 6px var(--green)}
  .inverter .sw.off{border-color:var(--border-forte);background:var(--app-bg);
    color:var(--fg)}
  .inverter .sw.off .p{background:var(--border-forte);box-shadow:none}
  [data-gesto]{min-height:24px}

  .eixos{grid-row:2;grid-column:1 / -1;display:grid;row-gap:2px}
  .eixo{display:grid;grid-template-columns:minmax(0,max(120px,8.8em)) minmax(0,1fr) 2ch;align-items:center;
        column-gap:8px}
  .eixo .r{grid-column:1}
  .eixo .trilho{grid-row:1;grid-column:2}
  .eixo .n{grid-row:1;grid-column:3;text-align:right}
  .mira{container-type:inline-size}
  @container (max-width:15em){
    .eixo{grid-template-columns:minmax(0,1fr) 2ch;row-gap:0}
    .eixo .trilho{grid-row:2;grid-column:1 / -1}
    .eixo .n{grid-column:2}
  }
"""
CSS += monta.deslizante_da_casa(".desl .trilho,.eixo .trilho")
CSS = CSS.replace("@RAIZ_DA_CASA@", raiz_do_topo())


moldura = caixa_da_janela.moldura


def _svg(c):
    cor = str(c.get("cor") or "")
    if cor and not monta.o_desenho_conhece(cor):
        cor = ""
    return re.sub(r"<\?xml[^>]*\?>\s*", "",
                  monta.svg(f'cal-{c.get("pref") or "px"}', cor, lampadas=False))


def _eixos():
    linhas = []
    for fam, rot in FAMILIAS:
        for i, e in enumerate("XYZ"):
            chave = f"{fam}-{e.lower()}"
            linhas.append(
                f'              <div class="lin" data-eixo="{chave}">'
                f'<span class="r">{rot if i == 0 else ""}</span>'
                f'<span class="v" data-campo="{chave}">{SEM_LEITURA}</span>'
                f'<span class="g" data-campo="{chave}-cor" data-hef-alvo="cor"'
                f' style="color:var(--border-forte)">'
                f'<i class="neg" data-campo="{chave}-neg" data-hef-alvo="largura"'
                f' style="width:0%"></i>'
                f'<i class="pos" data-campo="{chave}-pos" data-hef-alvo="largura"'
                f' style="width:0%"></i></span></div>')
    return "\n".join(linhas)


def _plastico(c):
    cor = str(c.get("cor") or "")
    if cor and monta.o_desenho_conhece(cor):
        return monta.cor_da_zona(cor)
    return "var(--border-forte)"


def _quem(c):
    if c.get("quem"):
        return c["quem"]
    if c.get("jogador"):
        return f"P{monta.numero_do_jogador(c['jogador'])}"
    return SEM_LEITURA


def controle(c):
    nome = c.get("nome") or SEM_LEITURA
    via = c.get("via") or SEM_LEITURA
    return f'''          <div class="ctr" style="--plastico:{_plastico(c)}"
               data-controle="{c.get("pref") or ""}">
            <div class="ctr-topo">
              {_svg(c)}
              <span class="nome"><span class="l1"><b data-campo="quem-joga" data-hef-alvo="html">{_quem(c)}</b><span class="selo" data-campo="zero-estado" data-hef-alvo="atributo" data-hef-atributo="data-zero"><span class="t1">Parado</span><span class="t2">Medindo…</span><span class="t3">Calibrado</span><span class="t4">Mexeu</span></span></span>{nome} <span class="pt">•</span> {via}</span>
            </div>
            <div class="leitura">
{_eixos()}
            </div>
          </div>'''


def lugares_vazios(quem):
    tomados = {_numero(c) for c in quem}
    livres = [n for n in range(1, LUGARES + 1) if n not in tomados]
    return livres[:max(0, LUGARES - len(quem))]


def lugar(n):
    return f'          <div class="lugar" aria-label="Lugar vazio do P{n}">P{n}</div>'


def _numero(c):
    n = c.get("jogador")
    return n if isinstance(n, int) else None


def controles(quem):
    if not quem:
        return f'          <p class="vazio">{SEM_CONTROLE}</p>'
    livres = lugares_vazios(quem)
    partes = []
    for c in quem:
        n = _numero(c)
        while livres and n is not None and livres[0] < n:
            partes.append(lugar(livres.pop(0)))
        partes.append(controle(c))
    return "\n".join(partes + [lugar(n) for n in livres])


def _deslizante(gesto, rotulo, faixa, campo, unidade="", passo=1, dica=""):
    minimo, maximo, nasce = faixa
    un = f' <span class="un">{unidade}</span>' if unidade else ""
    com_dica = f' data-dica="{dica}"' if dica else ""
    return (f'              <label class="desl"{com_dica}><span class="r">{rotulo}</span>'
            f'<input class="trilho" type="range" min="{minimo}" max="{maximo}"'
            f' step="{passo}" value="{nasce}" data-gesto="{gesto}"'
            f' data-campo="{campo}" data-hef-alvo="valor" aria-label="{rotulo}">'
            f'<span class="n"><span data-campo="{campo}-num">{nasce}</span>{un}'
            f'</span></label>')


def _segurar():
    opcoes = "".join(
        f'<option value="{v}"{" selected" if v == SEMPRE else ""}>{r}</option>'
        for v, r in _opcoes_do_segurar())
    return (f'              <label class="desl"><span class="r">{ROTULO_SEGURAR}</span>'
            f'<select class="lista" data-gesto="mira-segurar" data-campo="mira-segurar"'
            f' data-hef-alvo="valor" aria-label="{ROTULO_SEGURAR}">{opcoes}</select>'
            f'</label>')


def _inverter():
    botoes = "".join(
        f'<button class="sw off" data-gesto="mira-inverter" data-inverter="{qual}"'
        f' data-campo="mira-inverter-{qual}" data-hef-alvo="classe"'
        f' data-hef-classe="off" data-hef-quando="DESLIGADO"'
        f' aria-label="{ROTULO_INVERTER} {rotulo.lower()}">'
        f'<span class="p"></span>{rotulo}</button>'
        for qual, rotulo, _ in INVERTER)
    return (f'              <div class="desl"><span class="r">{ROTULO_INVERTER}</span>'
            f'<span class="inverter">{botoes}</span></div>')


def _o_quanto_anda():
    minimo, maximo, nasce = EIXO_DA_MIRA
    barras = "".join(
        f'<label class="eixo" data-dica="{dica}"><span class="r">{rotulo}</span>'
        f'<input class="trilho" type="range" min="{minimo}" max="{maximo}" step="1"'
        f' value="{nasce}" data-gesto="{gesto}" data-campo="{gesto}" data-hef-alvo="valor"'
        f' aria-label="{rotulo}">'
        f'<span class="n"><span data-campo="{gesto}-num">{nasce}</span></span></label>'
        for gesto, rotulo, _chave, dica in EIXOS_DA_MIRA)
    return (f'              <div class="desl"><span class="r">{ROTULO_SENSIBILIDADE}</span>'
            f'<span class="eixos">{barras}</span></div>')


def mira(c):
    return (f'          <div class="mira" style="--plastico:{_plastico(c)}"'
            f' data-controle="{c.get("pref") or ""}">\n'
            f'            <span class="quem" data-campo="quem-joga" data-hef-alvo="html">{_quem(c)}</span>\n'
            f'{_o_quanto_anda()}\n'
            f'{_deslizante("mira-tremor", ROTULO_TREMOR, TREMOR, "mira-tremor", UNIDADE_DO_TREMOR)}\n'
            f'{_segurar()}\n'
            f'{_inverter()}\n'
            f'          </div>')


def miras(quem):
    if not quem:
        return ""
    colunas = "\n".join(mira(c) for c in quem)
    return f'\n{colunas}\n    '


def _passos():
    return "\n".join(
        f'      <label class="passo" for="{rid}" data-dica="{dica}">'
        f'<span class="n">{n}</span><b>{rot}</b></label>'
        for n, (rid, rot, dica) in enumerate(PASSOS, 1))


ABA_DO_CALIBRAR = "01-jogar.html"


def documento(quem):
    html = f'''<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<title>Hefesto — calibrar giroscópio</title>
<style>{caixa_da_janela.letra_da_casa()}{CSS}{moldura()}</style>
</head>
<body>

<div class="cx">
  <div class="topo">
    {caixa_da_janela.voltar(ABA_DO_CALIBRAR)}
    <h1><span class="p" data-dica="{AJUDA_DA_PAGINA}">{TITULO}</span></h1>
    <div class="perfil-ativo"><span class="pa-rot">Perfil ativo</span><span class="pa-nome" data-campo="perfil">—</span></div>
  </div>

  <div class="corpo">

    <input class="et" type="radio" name="etapa" id="e-parado" data-campo="passo-parado" data-hef-alvo="marcado" checked>
    <input class="et" type="radio" name="etapa" id="e-medindo" data-campo="passo-medindo" data-hef-alvo="marcado">
    <input class="et" type="radio" name="etapa" id="e-pronto" data-campo="passo-pronto" data-hef-alvo="marcado">

    <div class="passos">
{_passos()}
    </div>

    <div class="grade">
    <div class="controles" data-bloco="controles">
{controles(quem)}
    </div>

    <div class="mira-cx" data-bloco="miras">{miras(quem)}</div>
    </div>

    <div class="rodape">
      <div class="barra"><i></i></div>
      <span class="quantos" data-campo="quantos" data-hef-alvo="html">{contagem(len(quem))}</span>
      <span class="acoes">
        <button class="btn fazer" data-gesto="calibrar-comecar"><span class="t1">Começar</span><span class="t2">Medindo…</span><span class="t3">Calibrar de novo</span></button>
        <a class="btn" href="{ABA_DO_CALIBRAR}">Fechar</a>
      </span>
    </div>

  </div>
</div>

</body>
</html>
'''
    return monta.com_a_base("\n".join(l.rstrip() for l in html.split("\n")))


def main():
    if ABA_DO_CALIBRAR.removesuffix(".html") not in {a for _, a in monta.ABAS}:
        raise SystemExit(f"ERRO em calibrar-sensores: o «Fechar» leva a {ABA_DO_CALIBRAR}, "
                         "que não está na tira de abas.")
    quem = monta.CONECTADOS
    onde.pagina("calibrar-sensores.html").write_text(documento(quem))
    print(f"calibrar-sensores.html: {contagem(len(quem))} no desenho · "
          f"3 estados clicáveis")


if __name__ == "__main__":
    main()
