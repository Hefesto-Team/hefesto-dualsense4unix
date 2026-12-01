#!/usr/bin/env python3
"""Gera a aba JOGAR — `src/hefesto_dualsense4unix/interface/paginas/01-jogar.html`."""
import collections
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import onde
import monta
import aba02
from monta import MASCARAS, MESA, glifo, monta as montar, svg

from hefesto_dualsense4unix.interface.frases_banidas import (
    FRASES_BANIDAS,
)
from hefesto_dualsense4unix.interface.pacotes.a01_jogar import (
    CADEADO_CEGO,
    CADEADO_DICA,
    CADEADO_ROTULO,
    CHIP_DO_NATIVO,
    ESPERA_DICA,
    MARCA_DO_PRIMARIO,
    PRIMARIO_DICA,
    ROTULO_DO_NATIVO,
    mascaras_montaveis,
)

BATERIA = {"p1": 100, "p2": 64, "p3": 41, "p4": 87}


INTERRUPTOR = [
    ("ligado", "gamepad", "Ligado",
     "Luz, vibração, gatilho e número do jogador pelo Hefesto"),
    ("desligado", "native", "Desligado",
     "Nenhum jogo recebe controle do Hefesto"),
]
HEFESTO_LIGADO = True
MODOS = [
    {"chave": "dualsense", "rot": "Sony DualSense", "modo": "",
     "sem_dono": False,
     "dica": "Pelo canal próprio do DualSense"},
    {"chave": "xbox", "rot": "Xbox", "modo": "",
     "sem_dono": False,
     "dica": "Pelo canal comum, igual ao controle de Xbox"},
    {"chave": "navegacao", "rot": "Navegação", "modo": "desktop",
     "sem_dono": False,
     "dica": "Navegação"},
]
MODO_ACESO = "dualsense"

DO_DESLIGADO = [
    {"chave": CHIP_DO_NATIVO, "rot": ROTULO_DO_NATIVO, "modo": "",
     "sem_dono": False,
     "dica": ROTULO_DO_NATIVO},
    {"chave": "steam", "rot": "Steam Input", "modo": "",
     "sem_dono": False,
     "dica": "Steam Input"},
    {"chave": "nintendo", "rot": "Nintendo Pro", "modo": "",
     "sem_dono": False,
     "dica": "Pelo canal do Pro Controller"},
]
NATIVO_ACESO = CHIP_DO_NATIVO

CAMPO_DOS_PRIMEIROS_PASSOS = "primeiros-passos"
CAMPO_DO_TEXTO_DOS_PRIMEIROS_PASSOS = "primeiros-passos-texto"
PAGINA_DOS_PRIMEIROS_PASSOS = "primeiros-passos.html"
DICA_DOS_PRIMEIROS_PASSOS = "Abre os Primeiros passos; os controles aparecem quando acabar"
TITULO_DOS_PRIMEIROS_PASSOS = "Primeiros passos"
TEXTO_DOS_PRIMEIROS_PASSOS = "Falta medir as entradas USB"
SEGUIR_DOS_PRIMEIROS_PASSOS = "Continuar"

PENDENTE = next(m["rot"] for m in MODOS if m["chave"] == MODO_ACESO)


CSS = """  .hef-rd{position:absolute;width:0;height:0;opacity:0;pointer-events:none}

  .hef-q > .quadro-topo{gap:8px}
  .hef-q > .quadro-topo > .quadro-titulo{margin-right:6px}
  .hef-pos{
    height:var(--h-acao);box-sizing:border-box;display:inline-flex;align-items:center;gap:9px;
    padding:0 18px;border-radius:7px;font-size:12.5px;
    border:1px solid var(--linha);background:var(--app-bg);color:var(--fg);
    cursor:pointer;user-select:none;
  }
  .hef-pos:hover{border-color:var(--comment);color:var(--texto-suave)}
  .hef-pos .pino{width:9px;height:9px;border-radius:50%;flex:0 0 9px;
                 border:1px solid var(--linha);background:transparent}
  .hef-q:not(:has(.hef-pos.on)) #hef-ligado:checked ~ .quadro-topo .hef-pos.ligado,
  .hef-q:not(:has(.hef-pos.on)) #hef-desligado:checked ~ .quadro-topo .hef-pos.desligado,
  .hef-pos.on{border-color:var(--purple);background:var(--sel-bg);
              color:var(--fg);font-weight:600}
  .hef-q:not(:has(.hef-pos.on)) #hef-ligado:checked ~ .quadro-topo .hef-pos.ligado .pino,
  .hef-pos.ligado.on .pino{background:var(--green);border-color:var(--green);
                           box-shadow:0 0 7px var(--green)}
  .hef-q:not(:has(.hef-pos.on)) #hef-desligado:checked ~ .quadro-topo .hef-pos.desligado .pino,
  .hef-pos.desligado.on .pino{background:var(--texto-mudo);
                              border-color:var(--texto-mudo)}

  .hef-q .so-ligado,
  .hef-q .so-desligado{display:none}
  .hef-q:not(:has(.hef-pos.on)):has(#hef-ligado:checked) .so-ligado{display:block}
  .hef-q:not(:has(.hef-pos.on)):has(#hef-desligado:checked) .so-desligado{display:block}
  .hef-q:has(.hef-pos.ligado.on) .so-ligado{display:block}
  .hef-q:has(.hef-pos.desligado.on) .so-desligado{display:block}
  .hef-q .degrau{height:var(--h-acao)}
  .hef-q ~ .quadro.estica > .quadro-corpo{gap:6px}
  .quadro.estica .ext-vaga{display:contents}
  .quadro.estica .ext-vaga > .nada{display:none}
  .quadro.estica .ext-cartao{display:flex;align-items:center;gap:9px;flex:0 0 auto;height:26px;
    padding:0 26px;border:1px dashed var(--border-forte);border-radius:9px;
    background:transparent;font-size:12.5px;line-height:14px;color:var(--fg);
    white-space:nowrap;overflow:hidden}
  .quadro.estica .ext-nome{font-weight:600}
  .quadro.estica .ext-mira{display:flex;gap:8px;justify-content:center}
  .quadro.estica .ext-aviso{color:var(--orange);overflow:hidden;text-overflow:ellipsis}
  .degrau .silhueta{height:20px;width:auto;flex:0 0 auto;fill:currentColor}
  .degrau .silhueta.traco{fill:none;stroke-width:3.6}
  .degrau .silhueta.contorno path{stroke:currentColor;stroke-width:2.4}

  .so-desligado .degrau.on[data-hef-quando="nativo"]{
    border-color:#f8f8f2;background:rgba(248,248,242,.12);color:#fff}
  .so-desligado .degrau.on[data-hef-quando="steam"]{
    border-color:#8be9fd;background:rgba(139,233,253,.13);color:#d4f6fe}
  .hef-modo .degrau.on[data-hef-quando="navegacao"]{
    border-color:#ffb86c;background:rgba(255,184,108,.13);color:#ffd9b0}
  .hef [data-gesto]{min-height:24px}
  .miolo > .pp-intro{display:flex;align-items:center;gap:12px;flex:0 0 auto;min-height:46px;
    box-sizing:border-box;padding:0 10px 0 16px;border:1px solid var(--cyan);border-radius:9px;
    background:rgba(139,233,253,.10);color:var(--fg);font-size:13px;text-decoration:none;cursor:pointer}
  .miolo > .pp-intro:hover{background:rgba(139,233,253,.16)}
  .pp-intro .pp-g{color:var(--cyan);font-weight:700}
  .pp-intro .pp-tit{color:var(--cyan);font-weight:600;font-size:13.5px;white-space:nowrap}
  .pp-intro .pp-txt{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .pp-intro .pp-seguir{margin-left:auto;flex:none;display:inline-flex;align-items:center;height:28px;
    padding:0 14px;border-radius:7px;border:1px solid var(--cyan);color:var(--cyan);font-size:12.5px;
    font-weight:600}
  .miolo > .pp-intro.pronto{display:none}
  .miolo:has(> .pp-intro:not(.pronto)) > .quadro{opacity:.38;filter:grayscale(1);pointer-events:none;
    user-select:none}
  .degrau.sem-dono{border-style:dashed;color:var(--fg);cursor:not-allowed}
  .degrau.sem-dono:hover{border-color:var(--linha);color:var(--fg)}
  .degrau.sem-dono i{border-style:dashed}
  .degrau i.tr{color:var(--fg);border-style:dashed}

  .quadro-topo{--w-canto:166px}
  .quadro-topo > .cadeado,.quadro-topo > .canto{
    display:inline-flex;align-items:center;justify-content:center;gap:9px;flex:0 0 auto;
    width:var(--w-canto);height:var(--h-acao);padding:0 16px 0 12px;
    box-sizing:border-box;border-radius:999px;
    font:600 13.5px/1 'Space Grotesk',system-ui,sans-serif;white-space:nowrap;cursor:pointer}
  .quadro-topo > .canto{margin-left:auto;border:1px solid var(--border-forte);background:transparent;
                        color:var(--texto-suave)}
  .quadro-topo > .canto:hover{border-color:var(--texto-suave);color:var(--fg)}
  .quadro-topo > .canto .gira{flex:0 0 auto}
  .cadeado{border:1px solid var(--border-forte);background:var(--app-bg);
           color:var(--fg)}
  .cadeado .p{width:11px;height:11px;border-radius:50%;flex:0 0 auto;
              background:var(--border-forte);box-shadow:none}
  .cadeado.ligada{border-color:var(--green);background:rgba(80,250,123,.09);
                  color:var(--green)}
  .cadeado.ligada .p{background:var(--green);box-shadow:0 0 6px var(--green)}
"""


_BATERIA_GLIFO = glifo("bateria", tam=13).replace("<title>Bateria</title>", "")


_BLOCO_DAS_CORES = re.compile(r'<defs id="[^"]*cores-do-dualsense">.*?</defs>', re.S)


CSS_DAS_ABAS = """  .quadro-corpo{--alt-aba:30px}
  .miolo > .quadro.estica > .quadro-corpo{gap:0;padding-top:10px;padding-bottom:6px}
  .abas-ctl{display:flex;align-items:flex-end;gap:4px;height:var(--alt-aba);padding:0 12px;
    position:relative;z-index:2;margin-bottom:-2px;flex:0 0 auto;min-width:0;max-width:56%}
  .aba-ctl{display:inline-flex;align-items:center;gap:6px;height:calc(var(--alt-aba) - 4px);min-width:0;
    max-width:250px;padding:0 12px 0 9px;border:2px solid var(--plastico);border-bottom:0;
    border-radius:9px 9px 0 0;background:color-mix(in srgb,var(--plastico) 16%,var(--app-bg));
    color:var(--texto-suave);font-size:13px;font-weight:500;cursor:pointer;white-space:nowrap;
    -webkit-user-select:none;user-select:none;transition:background .12s}
  .aba-ctl:not(.off):hover{background:color-mix(in srgb,var(--plastico) 30%,var(--app-bg));color:var(--fg)}
  .aba-ctl[hidden]{display:none}
  .aba-ctl .aba-nome{min-width:0;overflow:hidden;text-overflow:ellipsis}
  .aba-ctl .n-jog{flex:0 0 18px;width:18px;height:18px;border-radius:50%;background:var(--plastico);
    color:var(--tinta);font:700 12px/18px 'JetBrains Mono',ui-monospace,monospace;text-align:center}
  .aba-ctl .via-g{flex:0 0 14px;width:14px;height:14px;background:currentColor;opacity:.8;
    -webkit-mask:var(--glifo) center/contain no-repeat;mask:var(--glifo) center/contain no-repeat}
  .via-g[data-via="usb"]{--glifo:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23000' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M12 2v15M9 5l3-3 3 3M12 14l5-3V8M12 12 7 9V7'/%3E%3Crect x='15.5' y='5.5' width='3' height='3' fill='%23000'/%3E%3Ccircle cx='7' cy='6' r='1.6' fill='%23000'/%3E%3Ccircle cx='12' cy='19.5' r='2.3' fill='%23000'/%3E%3C/svg%3E")}
  .via-g[data-via="bt"]{--glifo:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23000' stroke-width='2.2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M6.5 7.5l11 9-5.5 4.5V3l5.5 4.5-11 9'/%3E%3C/svg%3E")}
  body:has(#c-p1:checked) .aba-ctl[for="c-p1"],
  body:has(#c-p2:checked) .aba-ctl[for="c-p2"],
  body:has(#c-p3:checked) .aba-ctl[for="c-p3"],
  body:has(#c-p4:checked) .aba-ctl[for="c-p4"]{height:var(--alt-aba);padding-bottom:2px;color:var(--fg);font-weight:600;
    background:color-mix(in srgb,var(--plastico) 9%,var(--panel));cursor:default}
  .quadro-corpo > .ctl:not(:has(> input:checked)){display:none}
  .quadro-corpo > .ctl:not(.off):has(> input:checked){background:color-mix(in srgb,var(--plastico) 9%,var(--panel))}
  .ctl:not(.off):has(> input:checked) > .faixa{position:absolute;top:calc(-1 * var(--alt-aba) - 2px);right:-2px;
    height:calc(var(--alt-aba) - 2px);margin:0;padding:0;border:0;background:transparent;
    flex-wrap:nowrap;white-space:nowrap;cursor:default;width:44%;justify-content:flex-end}
  .ctl:not(.off):has(> input:checked) > .faixa .card-nome{display:none}
  body.por-controle .ctl:has(> input:checked) .card-corpo{padding-top:8px !important}
  .aba-ctl.off{border-style:dashed;border-color:var(--border-forte);background:transparent;padding:0 7px;
    cursor:default}
  .aba-ctl.off .aba-nome,.aba-ctl.off .via-g{display:none}
  .aba-ctl.off .n-jog{background:var(--border-forte);color:var(--fg);opacity:.6}
  .aba-ctl .via-g:not([data-via="usb"],[data-via="bt"]){display:none}
  .abas-ctl:has(.aba-ext[for="c-x1"]) .aba-ctl.off[data-controle="p1"],
  .abas-ctl:has(.aba-ext[for="c-x2"]) .aba-ctl.off[data-controle="p2"],
  .abas-ctl:has(.aba-ext[for="c-x3"]) .aba-ctl.off[data-controle="p3"],
  .abas-ctl:has(.aba-ext[for="c-x4"]) .aba-ctl.off[data-controle="p4"]{display:none}
  .aba-ctl .aba-dentro{display:contents}
  .abas-ctl .abas-ext{display:contents}
  .abas-ctl .abas-ext > .nada{display:none}
  .aba-ctl[data-controle="p1"]{order:1}
  .aba-ctl[data-controle="p2"]{order:2}
  .aba-ctl[data-controle="p3"]{order:3}
  .aba-ctl[data-controle="p4"]{order:4}
  .aba-ctl.aba-ext{border-style:dashed}
  body:has(#c-x1:checked) .aba-ctl[for="c-x1"],
  body:has(#c-x2:checked) .aba-ctl[for="c-x2"],
  body:has(#c-x3:checked) .aba-ctl[for="c-x3"],
  body:has(#c-x4:checked) .aba-ctl[for="c-x4"]{height:var(--alt-aba);padding-bottom:2px;color:var(--fg);
    font-weight:600;background:var(--panel);cursor:default}
  .miolo > .quadro.estica:has(.ext-cartao > input:checked){flex:1 1 auto}
  .quadro.estica .ext-cartao:not(:has(> input:checked)){display:none}
  .quadro.estica .ext-cartao:has(> input:checked){flex:1 1 auto;height:auto;min-height:0;flex-direction:column;
    justify-content:center;gap:8px;border-width:2px;border-radius:9px;background:var(--panel);
    font-size:14px;line-height:18px}
  .quadro.estica .ext-cartao:has(> input:checked) .ext-nome{font-size:16px}
  body.nativo.por-controle .abas-ctl .aba-ext{pointer-events:auto;cursor:pointer}
  body.nativo.por-controle .abas-ctl .aba-ctl[data-controle]:not(.off){pointer-events:auto;cursor:pointer;
    border-color:var(--plastico)!important;color:var(--texto-suave)!important;font-weight:500!important;
    background:color-mix(in srgb,var(--plastico) 16%,var(--app-bg))!important}
  body.nativo.por-controle:has(#c-p1:checked) .abas-ctl .aba-ctl[for="c-p1"],
  body.nativo.por-controle:has(#c-p2:checked) .abas-ctl .aba-ctl[for="c-p2"],
  body.nativo.por-controle:has(#c-p3:checked) .abas-ctl .aba-ctl[for="c-p3"],
  body.nativo.por-controle:has(#c-p4:checked) .abas-ctl .aba-ctl[for="c-p4"]{color:var(--fg)!important;
    font-weight:600!important;cursor:default;background:color-mix(in srgb,var(--plastico) 9%,var(--panel))!important}
"""

LUGAR_VAZIO = "body .quadro.estica > .quadro-corpo > .ctl.off"
LUGAR_VAZIO_ABERTO = f"{LUGAR_VAZIO}:has(> input:checked)"

CSS_DAS_ABAS += f"""  {LUGAR_VAZIO_ABERTO}{{height:auto !important;padding:0 0 8px !important;flex:0 0 auto;
    border:2px dashed var(--border-forte);border-radius:9px;background:transparent}}
  {LUGAR_VAZIO_ABERTO} > .faixa{{display:none !important}}
  {LUGAR_VAZIO_ABERTO} > .corpo-cx{{flex:0 0 auto;height:auto;overflow:hidden;visibility:hidden;display:flex;flex-direction:column}}
  {LUGAR_VAZIO_ABERTO} > .corpo-cx :is(button,input,select,textarea,[contenteditable]){{display:revert !important}}
  {LUGAR_VAZIO_ABERTO}::after{{position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);width:72px;height:72px;
    border-radius:50%;background:var(--border-forte);color:var(--fg);opacity:.6;font:700 36px/72px 'JetBrains Mono',ui-monospace,monospace;text-align:center}}
""" + "".join(
    f'  {LUGAR_VAZIO}[data-controle="{c["pref"]}"]:has(> input:checked)::after'
    f'{{content:"{c["pref"][1:]}"}}\n'
    f'  body:has(#c-{c["pref"]}:checked) .aba-ctl.off[data-controle="{c["pref"]}"]'
    f'{{height:var(--alt-aba)}}\n'
    for c in MESA)


def _tabela_das_cores():
    """As 28 cores do DualSense, publicadas UMA vez — 03/09/2026, e é a lei de produto."""
    achou = _BLOCO_DAS_CORES.search(monta.DS)
    if not achou:
        raise SystemExit(
            'ERRO em 01-jogar: o <defs id="cores-do-dualsense"> sumiu do '
            "ds_limpo.svg. Sem ele os quatro desenhos ficam sem regra nenhuma "
            "e caem no cinza cru — rode scripts/gerar_cores_do_dualsense.py.")
    return achou.group(0)


TABELA_DAS_CORES = f'''    <svg class="cores-do-dualsense" aria-hidden="true" focusable="false"
         width="0" height="0" style="position:absolute">
{_tabela_das_cores()}
    </svg>
'''


def _desenho(c):
    """O desenho de um controle da MESA, pronto para o cartão."""
    x = re.sub(r"<\?xml[^>]*\?>\s*", "",
               svg(f'jg-{c["pref"]}', c["cor"], lampadas=False))
    x = _BLOCO_DAS_CORES.sub("", x, count=1)
    x = x.replace(' data-controle="dualsense"', "", 1)
    return x.replace(
        "<svg ",
        '<svg data-campo="desenho" data-hef-alvo="atributo"'
        ' data-hef-atributo="data-colorway" ', 1)


_VAZIO = "—"


def _chips_de_mascara(escolhida):
    """Os três chips de máscara de UM cartão — os mesmos nos QUATRO lugares."""
    montaveis = mascaras_montaveis()
    razao = ("Esta máscara não está disponível. As que estão: "
             + ", ".join(sorted(montaveis)) + ".")
    fora = []
    for m in MASCARAS:
        inerte = m not in montaveis
        fora.append(
            f'                  <span class="chip{" inerte" if inerte else ""}'
            f'{" on" if m == escolhida else ""}"'
            + (f' data-dica="{razao}"' if inerte else "")
            + f' data-gesto="mascara" data-mascara="{m}"'
            f' data-campo="mascara-cartao" data-hef-alvo="classe"'
            f' data-hef-quando="{m}">{m}</span>')
    return "\n".join(fora)


def cartao(c, bateria=None):
    """Um cartão da fileira: desenho na cor do plástico, rótulo e as máscaras.

    `bateria` é o único argumento, e existe porque a carga é o **único dado
    inventado** desta aba (a legenda o declara desde 26/08): no mockup a carga vem
    da tabela `BATERIA`, e na aba viva vem do `state_full`. Sem este argumento
    a mesa viva de cinco controles levantaria `KeyError` no `p5` — no meio da
    remontagem, com a tela do usuário na frente.


    A MÁSCARA NÃO É DIGITADA. Sai de `monta.MESA[...]["mascara"]`, que é a
    mesma fonte que a Controles e a Conexões leem — e foi a divergência que a
    versão à mão criou: a 01 mostrava `P2 = DualSense` e `P3 = Xbox 360` contra
    o `P2 = Xbox 360` / `P3 = DualSense` da MESA, porque a fonte única existia e
    a tela de referência ficava de fora.

    OS ENDEREÇOS (29/08/2026, e o vocabulário é o do `aba02.py:764`)
    ----------------------------------------------------------------
    `data-controle` é o `uniq` do aparelho quando há um (a mesa viva) e o `pref`
    quando não há (o mockup, cuja mesa é escrita à mão) — a MESMA linha do
    `aba02.py:758`, e não uma segunda regra.

    **Os três `data-campo` do rótulo existem porque o rótulo TEM FILHOS.**
    Escrever `textContent` num elemento com filho apaga os filhos e força
    layout: era a armadilha medida do piloto da Controles. Cada valor que muda
    de segundo a segundo ganha aqui a sua própria FOLHA, e a folha é um `<span>`
    inline sem estilo — que é o que permite endereçar sem mover um pixel, que é
    a promessa desta mudança.

    A PELE, E O `title` QUE SAIU (03/09/2026, IDENTIDADE-VEM-DE-CIMA-01)
    --------------------------------------------------------------------
    O cartão trazia DUAS identidades cravadas, e as duas nomeavam o controle do
    desenho enquanto a fita do topo já nomeava o do usuário:

        style="--plastico:#ae335a"                        → a borda Cosmic Red
        title="Sony • Player 1 • Cosmic Red • USB"        → a dica Cosmic Red

    A **borda** virou a `<i class="pele">`, que tem endereço e alvo `cor` — o
    porquê da forma está no CSS, junto da regra.

    O **`title` SAIU, e não foi substituído por outro.** Três razões, e a
    terceira é a que decide:

    1. ele REPETIA o rótulo palavra por palavra, quatro pixels ao lado —
       `rotulo(c, "completa")` é `Sony • Player 1 • Cosmic Red • USB`, e o
       rótulo visível escreve as mesmas quatro coisas em três linhas. É a mesma
       conta que tirou o `<title>Bateria</title>` do glifo, vinte linhas acima;
    2. `title` é ATRIBUTO, e o piloto **não tem alvo de pintura para atributo**
       — a razão já estava escrita na `aba04.py`, na dica que saiu de lá pelo
       mesmo motivo. Toda dica escrita aqui fica congelada no que o gerador
       soube, e o gerador só sabe o mockup;
    3. logo, mantê-lo era escolher entre uma dica que MENTE (a de 02/09, que
       sussurrava "Cosmic Red" sob o cursor com o White na mão) e um endereço
       que não pinta nada — e a segunda é pior, porque zera a régua deixando a
       tela igualmente errada.

    UMA FUNÇÃO SÓ PARA OS QUATRO LUGARES (07/09/2026, QUATRO-NA-MESA-01)
    -------------------------------------------------------------------
    **O DEFEITO, medido com os QUATRO DualSense do usuário na mesa:** o daemon
    publicava quatro controles, a carga da aba chegava com
    ``colunas = {p1, p2, p3, p4}`` e ``ocupados`` com os quatro — e a tela
    mostrava DOIS. O P3 e o P4 continuavam dizendo travessão em tudo.

    **A CAUSA era esta função ter DOIS RAMOS.** O ramo do lugar vazio devolvia
    um cartão **sem nenhum ``data-campo`` por dentro**, e o passo 2 do piloto
    (`hefesto_vivo.py`) só sabe escrever onde há endereço::

        for(const raiz of document.querySelectorAll('[data-controle="'+pref+'"]'))
          for(const el of achar(raiz, k)) escrever(el, v);

    ``achar(raiz, k)`` procura ``data-campo="k"`` DENTRO do bloco. Sem endereço
    o dado chegava e não tinha onde pousar — zero escrito e zero erro, que
    é o modo de falhar que esta casa persegue. Medido no publicado de hoje:
    **9 endereços no P1 e no P2, 4 no P3 e no P4** — e os 4 eram o desenho e os
    três chips de máscara, os únicos dois que já tinham sido curados um a um
    (03/09) *pelo mesmo motivo, sem que ninguém curasse os outros sete*.

    **POR QUE UMA FUNÇÃO SÓ, e não dois ramos consertados:** dois ramos que
    duplicam estrutura foi exatamente o que produziu isto — um envelheceu e o
    outro não, sete vezes seguidas. A ``pele``, o ``jogador-espera``, o
    ``jogador``, a ``identidade``, o ``degradou-cartao``, o
    ``marcador-principal`` e a ``bateria`` nasceram no ramo de cima e nenhum
    desceu. Agora ``conectado`` decide **só duas coisas** — a classe/atributo e
    o TEXTO inicial de cada campo —, e a estrutura é literalmente a mesma
    cadeia de caracteres para os quatro.

    **E A CENA QUE O USUÁRIO APROVOU NÃO MUDA UM PIXEL.** O que entra no lugar vazio
    ou nasce escondido pelo próprio CSS do ``off`` (a ``pele``, a marca
    "Sony •"), ou já é ``display:none`` em repouso nos quatro cartões (o
    ``e-primario``, sem a classe ``ha``), ou é um ``<span>`` inline sem estilo
    em volta do mesmo travessão. As duas regras que seguram isso estão no CSS,
    junto de ``.cartao.off``.

    **QUEM TIRA O ``off`` É O PILOTO**, no passo ``1c``, quando o controle
    chega — e é aí que o cartão do P3 fica idêntico ao do P1, marca e número
    inclusive. O gerador não decide nada disso: ele só garante que há onde
    escrever.
    """
    conectado = c.get("conectado", True)

    classe = ("cartao off" if not conectado
              else "cartao alvo" if c["alvo"] else "cartao")
    marca_de_conexao = "sim" if conectado else "nao"  # (noqa-acento)
    dica_do_lugar = "" if conectado else (
        '\n                   data-dica="Nenhum controle aqui"')
    jogador = f'Player {c["jogador"]}' if conectado else _VAZIO
    identidade = (f'{c["nome"]} <span class="pt">•</span> {c["via"]}'
                  if conectado else _VAZIO)
    carga = (f'{bateria if bateria is not None else BATERIA.get(c["pref"], "— ")}%'
             if conectado else _VAZIO)

    return f'''              <div class="{classe}"
                   data-controle="{c.get("uniq") or c["pref"]}" data-conectado="{marca_de_conexao}"{dica_do_lugar}>
                <i class="pele" data-campo="plastico" data-hef-alvo="cor" style="color:{monta.cor_da_zona(c["cor"])}"></i>
                <div class="peca-topo">
                {_desenho(c)}
                <span class="rotulo"><span class="fabricante">Sony <span class="pt">•</span> </span><b data-campo="jogador-espera" data-hef-alvo="classe" data-hef-classe="espera" data-dica="{ESPERA_DICA}"><span data-campo="jogador">{jogador}</span></b><br><span data-campo="identidade">{identidade}</span><span class="e-primario" data-campo="marcador-principal" data-hef-alvo="classe" data-hef-classe="ha" data-dica="{PRIMARIO_DICA}"> <span class="pt">•</span> {MARCA_DO_PRIMARIO}</span><br><span class="bat">{_BATERIA_GLIFO} <span data-campo="bateria">{carga}</span></span></span>
                </div>
                <div class="mascara">
{_chips_de_mascara(c["mascara"] if conectado else None)}
                </div>
              </div>'''


def frase_das_mascaras():
    """"P1 e P3 em DualSense, o P2 em Xbox 360 e o P4 em Nintendo Pro" — da MESA.

    A frase estava digitada na legenda e repetia o erro dos chips. Escrita aqui,
    a frase não tem como discordar deles.
    """
    partes = []
    for m in MASCARAS:
        ps = [f'P{c["jogador"]}' for c in monta.CONECTADOS if c["mascara"] == m]
        if not ps:
            continue
        quem = " e ".join([", ".join(ps[:-1]), ps[-1]] if len(ps) > 2 else ps)
        partes.append(f"{quem} em {m}" if len(ps) > 1 else f"o {quem} em {m}")
    return ", ".join(partes[:-1]) + " e " + partes[-1]


_GIRA = (
    '<svg class="gira" viewBox="0 0 12 12" width="11" height="11" aria-hidden="true">'
    '<path d="M10 6a4 4 0 1 1-1.2-2.85" fill="none" stroke="currentColor" '
    'stroke-width="1.6" stroke-linecap="round"/>'
    '<path d="M9.4 1.2v2.4H7" fill="none" stroke="currentColor" stroke-width="1.6" '
    'stroke-linecap="round" stroke-linejoin="round"/></svg>')

_INTERRUPTOR = "\n".join(
    f'        <label class="hef-pos {lado}" for="hef-{lado}"'
    f' data-gesto="hefesto" data-modo="{modo}"\n'
    f'               data-campo="hef-posicao" data-hef-alvo="classe"'
    f' data-hef-quando="{lado}"\n'
    f'               data-dica="{dica}"><span class="pino"></span>{rot}</label>'
    for lado, modo, rot, dica in INTERRUPTOR)


CAMPO_DO_STEAM_INPUT = "steam-input-aceso"

CAMPO_DO_MODO = "modo-aceso"


def _campo_do_chip(m):
    """Por qual endereço este chip recebe o "estou aceso".

    **OS CHIPS DE CAMINHO PARTILHAM UM; O STEAM INPUT TEM O DELE** —
    STEAM-INPUT-01, 20/09/2026.

    Até aqui os quatro carregavam ``modo-aceso``, e o comentário de baixo dizia
    por quê: *"Um segundo clique não pode deixar dois acesos porque não há
    caminho em que duas chaves casem."* Isso valia enquanto os quatro eram
    exclusivos entre si — um CAMINHO (`dualsense`, `xbox`) ou um MODO
    (`navegacao`) de cada vez.

    O Steam Input não é exclusivo de nenhum deles: o degrau 4 da
    `ponte_escada.ESCADA` é ``Ponte(gamepad, dualsense, steam_input=True)`` e
    tem ``recria_vpad=False`` — ele senta EM CIMA do caminho DualSense.

    **FATO SUBSTITUÍDO — 21/09/2026.** Aqui se dizia que os dois passavam a
    poder estar acesos juntos; era o padrão da sprint enquanto a D-2 esperava a
    palavra de produto, e o usuário decidiu UM SÓ (*"dois botões ligados no modo"*). O campo
    próprio continua: é por ele que o emissor (`pacotes/a01_jogar.
    _estado_da_tela`) diz qual dos dois acende, porque o Steam Input não tem
    caminho e o laço do ``modo-aceso`` nunca o escolheria.

    **CUSTO ZERO DE PIXEL, e foi o que decidiu.** `data-campo` está em
    `scripts/check_o_desenho_aprovado.INVISIVEIS`, e a classe acesa continua
    sendo a MESMA ``on``. A alternativa — uma marca visual distinta para o Steam
    Input — exige CSS novo e `--publicar 01`, que é ato de quem aprova o desenho (§7 D-2).
    """
    return (CAMPO_DO_STEAM_INPUT if m["chave"] == "steam" else CAMPO_DO_MODO)


ARTE_DOS_CONTROLES = onde.RAIZ / "assets" / "control-svg"

SILHUETAS = {"dualsense": ("Sony-dualsense.svg", "contorno"),
             "xbox": ("xbox.svg", "traco"),
             "nintendo": ("Nintendo-pro_controller.svg", ""),
             CHIP_DO_NATIVO: ("dualsense-edge.svg", "traco"),
             "steam": ("steam.svg", "traco"),
             "navegacao": ("teclado-e-mouse.svg", "traco")}


def silhueta(chave: str) -> str:
    """O desenho de linha do controle de um modo, tingido pela cor do texto do botão."""
    arquivo, estilo = SILHUETAS[chave]
    cru = (ARTE_DOS_CONTROLES / arquivo).read_text(encoding="utf-8")
    cru = re.sub(r"<\?xml[^>]*\?>", "", cru).strip()
    raiz = re.search(r"<svg[^>]*>", cru)
    tag = re.sub(r'\s(?:width|height|xmlns:bx)="[^"]*"', "", raiz.group(0))
    classe = f"silhueta {estilo}".strip()
    tag = tag.replace("<svg", f'<svg class="{classe}" aria-hidden="true" focusable="false"', 1)
    corpo = "".join(linha.strip() for linha in cru[raiz.end():].splitlines())
    return re.sub(r'"#(?:000|111)(?:000)?"', '"currentColor"', tag + corpo)


ROTULO_DO_MODO = "rot-do-modo"


def _chip_do_modo(m, aceso=MODO_ACESO):
    """Um chip da fileira de modos: os três do Ligado ou os dois do Desligado."""
    classe = ("degrau"
              + (" on" if m["chave"] == aceso else "")
              + (" sem-dono" if m["sem_dono"] else ""))
    modo = f' data-modo="{m["modo"]}"' if m["modo"] else ""
    degrau = "" if m["chave"] == CHIP_DO_NATIVO else f' data-degrau="{m["chave"]}"'
    return (f'            <span class="{classe}"{degrau}'
            f' data-gesto="{m.get("gesto") or "modo-" + m["chave"]}"{modo}\n'
            f'                  data-campo="{_campo_do_chip(m)}"'
            f' data-hef-alvo="classe"'
            f' data-hef-quando="{m["chave"]}"\n'
            f'                  data-dica="{m["dica"]}">'
            f'{silhueta(m["chave"]) if m["chave"] in SILHUETAS else ""}'
            f'<span class="{ROTULO_DO_MODO}">{m["rot"]}</span></span>')


_MODOS = "\n".join(_chip_do_modo(m) for m in MODOS)

_MODOS_DO_DESLIGADO = "\n".join(_chip_do_modo(m, NATIVO_ACESO) for m in DO_DESLIGADO)


_SECAO_DOS_PRIMEIROS_PASSOS = (
    f'<a class="pp-intro" href="{PAGINA_DOS_PRIMEIROS_PASSOS}"'
    f' data-campo="{CAMPO_DOS_PRIMEIROS_PASSOS}" data-hef-alvo="classe"'
    f' data-hef-classe="pronto" data-hef-quando="PRONTO"\n'
    f'       data-dica="{DICA_DOS_PRIMEIROS_PASSOS}">'
    '<span class="pp-g">○</span>'
    f'<span class="pp-tit">{TITULO_DOS_PRIMEIROS_PASSOS}</span>'
    f'<span class="pp-txt" data-campo="{CAMPO_DO_TEXTO_DOS_PRIMEIROS_PASSOS}"'
    f' data-hef-alvo="texto">{TEXTO_DOS_PRIMEIROS_PASSOS}</span>'
    f'<span class="pp-seguir">{SEGUIR_DOS_PRIMEIROS_PASSOS}</span></a>')


MIOLO = f'''
    {_SECAO_DOS_PRIMEIROS_PASSOS}

    <div class="quadro hef-q">
      <input type="radio" name="hefesto" id="hef-ligado" class="hef-rd"{" checked" if HEFESTO_LIGADO else ""}>
      <input type="radio" name="hefesto" id="hef-desligado" class="hef-rd"{"" if HEFESTO_LIGADO else " checked"}>
      <div class="quadro-topo">
        <span class="quadro-titulo" data-dica="Como o controle chega ao jogo. PS + R3 pula">Status</span>
{_INTERRUPTOR}
        <button class="canto" type="button" data-gesto="reconectar" data-dica="Desliga e liga de novo todos os controles">{_GIRA}Reconectar</button>
        <button class="cadeado" data-gesto="cadeado" data-campo="cadeado" data-hef-alvo="classe" data-hef-classe="ligada" data-hef-quando="LIGADO" data-dica="{CADEADO_DICA}"><span class="p"></span>{CADEADO_ROTULO}</button>
      </div>
      <div class="quadro-corpo hef">

        <div class="hef-modo so-ligado">
          <div class="escada">
{_MODOS}
          </div>
        </div>

        <div class="hef-modo so-desligado">
          <div class="escada">
{_MODOS_DO_DESLIGADO}
          </div>
        </div>

        {monta.ressalva(CADEADO_CEGO)}

      </div>
    </div>
{aba02.MIOLO_SEM_A_MASCARA}'''


def _dentro_da_grade_dos_assentos(corpo: str) -> str:
    """O `<div class="pecas">…</div>` INTEIRO, contado por `div` aberto e fechado."""
    marca = '<div class="pecas"'
    inicio = corpo.find(marca)
    if inicio < 0:
        return ""
    profundidade = 0
    i = inicio
    while i < len(corpo):
        abre = corpo.find("<div", i)
        fecha = corpo.find("</div>", i)
        if fecha < 0:
            return corpo[inicio:]
        if 0 <= abre < fecha:
            profundidade += 1
            i = abre + 4
            continue
        profundidade -= 1
        if profundidade == 0:
            return corpo[inicio:fecha + 6]
        i = fecha + 6
    return corpo[inicio:]


def _campos_por_lugar(fileira: str) -> dict[str, list[str]]:
    """Os `data-campo` de DENTRO de cada cartão, por `data-controle`."""
    fora: dict[str, list[str]] = {}
    marca = '<div class="cartao'
    i = fileira.find(marca)
    while i >= 0:
        profundidade = 0
        j = i
        while j < len(fileira):
            abre = fileira.find("<div", j)
            fecha = fileira.find("</div>", j)
            if fecha < 0:
                j = len(fileira)
                break
            if 0 <= abre < fecha:
                profundidade += 1
                j = abre + 4
                continue
            profundidade -= 1
            j = fecha + 6
            if profundidade == 0:
                break
        bloco = fileira[i:j]
        dono = re.search(r'data-controle="([^"]*)"', bloco)
        if dono:
            fora[dono.group(1)] = re.findall(r'data-campo="([^"]*)"', bloco)
        i = fileira.find(marca, j)
    return fora


_SEM_FECHO = frozenset((
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
))


def _ancestrais(html: str, classe: str) -> set[str] | None:
    """Todas as classes dos ELEMENTOS QUE CONTÊM o primeiro `.classe`.

    POR QUE UM ANALISADOR, e não um `split` no texto: a pergunta *"esta caixa
    está DENTRO daquela seção?"* é sobre aninhamento, e aninhamento não se lê
    contando `</div>`. A régua que este helper substituiu media a ORDEM no  (noqa-acento: verbo medir)
    arquivo (*"o cadeado vem depois de `so-desligado`"*) e por isso reprovou uma
    mudança de posição pedida pelo usuário como se fosse defeito — o instrumento
    respondia sobre a ordem do fonte, não sobre a árvore que o navegador monta.

    Devolve `None` quando a classe não está lá; um conjunto VAZIO é resposta
    legítima e diferente (o elemento existe e não tem ancestral com classe).

    O `html.parser` da biblioteca padrão basta e não custa dependência. **Duas
    armadilhas dele estão tratadas aqui, e as duas empilhariam errado em
    silêncio:**

    * **as tags SEM FECHO** (`<input>`, `<br>`, `<img>`) — quem as empilha nunca
      as desempilha, e a partir da primeira toda profundidade fica alta demais.
      A lista é a mesma de `frases_banidas._SEM_FECHO`, e a razão também.
    * **as tags AUTOFECHADAS** (`<path/>`, `<circle/>`) — esta página embute os
      SVGs dos quatro controles, e são centenas. O `HTMLParser` chama
      `handle_startendtag`, cujo padrão dispara `handle_starttag` **e**
      `handle_endtag`: com a `<path/>` fora da lista de vazias, isso EMPILHA uma
      vez e DESEMPILHA uma vez — mas com a `<path/>` dentro, só desempilha, e a pilha
      desce abaixo do zero. Por isso ele é sobrescrito: uma tag que abre e fecha
      no mesmo ponto não é ancestral de ninguém.
    """
    from html.parser import HTMLParser

    class Cadeia(HTMLParser):
        def __init__(self) -> None:
            super().__init__(convert_charrefs=True)
            self.pilha: list[set[str]] = []
            self.achado: set[str] | None = None

        def _classes(self, atributos) -> set[str]:
            for k, v in atributos:
                if k == "class" and v:
                    return set(v.split())
            return set()

        def _olhar(self, atributos) -> None:
            if self.achado is None and classe in self._classes(atributos):
                self.achado = {c for nivel in self.pilha for c in nivel}

        def handle_starttag(self, tag, atributos):
            self._olhar(atributos)
            if tag.lower() not in _SEM_FECHO:
                self.pilha.append(self._classes(atributos))

        def handle_startendtag(self, _tag, atributos):
            self._olhar(atributos)

        def handle_endtag(self, tag):
            if tag.lower() not in _SEM_FECHO and self.pilha:
                self.pilha.pop()

    cadeia = Cadeia()
    cadeia.feed(html)
    return cadeia.achado


def com_as_abas(doc):
    """A folha das abas dos controles, por último no `<head>`, depois do piso dos alvos."""
    if "</head>" not in doc or 'id="abas-dos-controles"' in doc:
        raise SystemExit("ERRO nas abas dos controles: a página não tem `</head>`, ou já tem a folha")
    return doc.replace("</head>", f'<style id="abas-dos-controles">\n{CSS_DAS_ABAS}</style>\n</head>', 1)


def _conferir(doc):
    """As decisões da aba, conferidas NA SAÍDA. O gerador para se caírem."""
    corpo = doc.split('<div class="miolo">', 1)[-1].split('<div class="nota">', 1)[0]
    corpo = re.sub(r"<!--.*?-->", "", corpo, flags=re.S)
    if len(corpo) < 2000:
        raise SystemExit("ERRO: a régua não achou o miolo — o recorte mudou de forma. "
                         "Uma régua que mede 0 caractere passa com qualquer desenho.")
    status = corpo.split('<div class="quadro hef-q">', 1)[-1].split('<div class="quadro estica">', 1)[0]

    falhas = []

    def exigir(cond, oquê):
        if not cond:
            falhas.append(oquê)

    exigir(corpo.count('<div class="quadro hef-q">') == 1 and len(status) > 1000,
           "o quadro do Status sumiu, ou nasceu duas vezes")
    for lado, esperados in (("so-ligado", [m["rot"] for m in MODOS]),
                            ("so-desligado", [m["rot"] for m in DO_DESLIGADO])):
        secao = status.split(f'class="hef-modo {lado}"', 1)[-1].split("</div>\n        </div>", 1)[0]
        achados = re.findall(r'<span class="degrau[^"]*"[^>]*>(?:<svg.*?</svg>)?'
                             rf'<span class="{ROTULO_DO_MODO}">([^<]+)</span></span>',
                             secao, re.S)
        exigir(achados == esperados,
               f"a fileira do {lado} saiu diferente do desenho: esperava {esperados}, achei {achados}")
        for rotulo in re.findall(r'<span class="degrau[^"]*"([^>]*)>', secao):
            exigir('data-dica="' in rotulo, f"um chip do {lado} ficou sem a dica curta")
    exigir([m["rot"] for m in MODOS] == ["Sony DualSense", "Xbox", "Navegação"],
           "os modos do Ligado não são Sony DualSense · Xbox · Navegação")
    exigir([m["rot"] for m in DO_DESLIGADO] == [ROTULO_DO_NATIVO, "Steam Input", "Nintendo Pro"],
           f"os modos do Desligado não são {ROTULO_DO_NATIVO} · Steam Input · Nintendo Pro")
    ligado = status.split('class="hef-modo so-ligado"', 1)[-1].split('class="hef-modo so-desligado"', 1)[0]
    exigir(ligado.count('<svg class="silhueta') == len(MODOS),
           "um modo do Ligado ficou sem o desenho do controle dentro do botão")
    desligado = status.split('class="hef-modo so-desligado"', 1)[-1]
    for m in DO_DESLIGADO:
        exigir(f'data-hef-quando="{m["chave"]}"' in desligado
               and m["chave"] in SILHUETAS and silhueta(m["chave"]) in desligado,
               f"o {m['rot']} do Desligado ficou sem o desenho dele dentro do botão")
    exigir("point-and-click" not in corpo and "Point and click" not in corpo,
           "o Point and click voltou ao modo: ele mora no estilo de jogo")
    exigir(corpo.count('data-gesto="modo-navegacao" data-modo="desktop"') == 1,
           "a Navegação não é o modo `desktop` do Desligado")
    exigir(len(re.findall(r'<span class="degrau', status)) == len(MODOS) + len(DO_DESLIGADO),
           "a fileira não tem os seis chips (três em cada lado)")
    exigir('class="' 'ajuda"' not in corpo and ">?<" not in corpo,
           "voltou um «?» à aba — as ajudas são dica no mouse (`data-dica`)")
    exigir(' title="' not in re.sub(r"<svg.*?</svg>", "", status, flags=re.S),
           "voltou um `title` ao Status — a dica é `data-dica`")

    for frase in ("sem giroscópio", "só chegam ao jogo por aqui",
                  "só chegam ao jogo pelo", "sem touchpad para o jogo"):
        exigir(frase not in corpo, f"um tooltip voltou a negar feature: {frase!r}")

    exigir('<span class="quadro-titulo" data-dica="Como o controle chega ao jogo. PS + R3 pula">Status</span>'
           in status, "o título do quadro de cima não é o Status")
    exigir(">Modo</span>" not in corpo and 'class="linha-rot">Status' not in corpo,
           "o quadro «Modo» ou a fileira solta do Status voltou")
    exigir("O controle é visto como" not in corpo and 'data-lista="cartoes"' not in corpo
           and 'data-gesto="mascara"' not in corpo,
           "o quadro «O controle é visto como:» voltou: o modo vale para todos os controles")
    exigir(corpo.count(">Dispositivos conectados</span>") == 1,
           "a estrutura da Controles não está na Jogar")

    tira = doc.split('<div class="tira">', 1)[-1].split("</div>", 1)[0]
    exigir('href="02-controles.html"' not in tira and ">Controles<" not in tira,
           "a Controles voltou à fita das abas: a escolha mora na Jogar")
    exigir(len(re.findall(r'class="aba[ "]', tira)) == len(monta.ABAS) == 9,
           "a fita das abas não tem as nove")
    exigir('class="conectado"' not in doc and 'data-campo="conta-b"' not in doc,
           "o contador «● N USB · N BT» voltou ao cabeçalho")
    exigir(f"{len(monta.CONECTADOS)} controles:" not in doc,
           "o «N controles:» voltou ao cabeçalho — saiu em 22/09")

    for frase in FRASES_BANIDAS:
        exigir(frase not in corpo, f"um texto voltou a alarmar sem medição: {frase!r}")

    _por_campo = collections.Counter(_campo_do_chip(m) for m in MODOS + DO_DESLIGADO)
    exigir("steam" not in {m["chave"] for m in MODOS},
           "o Steam Input voltou a ser modo do Ligado — saiu de lá em "
           "08/10/2026 («Steam Input sai de Ligado»)")
    exigir(_por_campo[CAMPO_DO_STEAM_INPUT] == 1,
           f"o chip do Steam Input não tem campo próprio: esperava 1 chip em "
           f"`{CAMPO_DO_STEAM_INPUT}`, a tabela dá {_por_campo[CAMPO_DO_STEAM_INPUT]}")
    for campo, quantos, oque in (
        ("hef-posicao", len(INTERRUPTOR), "as posições do interruptor"),
        (CAMPO_DO_MODO, _por_campo[CAMPO_DO_MODO], "os chips de CAMINHO da fileira de modos"),
        (CAMPO_DO_STEAM_INPUT, _por_campo[CAMPO_DO_STEAM_INPUT],
         "o chip do Steam Input, que tem campo próprio"),
    ):
        achei = status.count(f'data-campo="{campo}" data-hef-alvo="classe"')
        exigir(achei == quantos,
               f"{oque}: esperava {quantos} endereços `{campo}` com alvo "
               f"`classe`, achei {achei}")

    topo = status.split('<div class="quadro-topo">', 1)[-1].split('<div class="quadro-corpo hef">', 1)[0]
    ordem = [topo.find(marca) for marca in ('>Status</span>', 'class="hef-pos ligado"',
                                            'class="hef-pos desligado"', 'data-gesto="reconectar"',
                                            'data-gesto="cadeado"')]
    exigir(-1 not in ordem and ordem == sorted(ordem),
           "a linha do Status não é Status · Ligado · Desligado · Reconectar · Modo Freestyle, "
           "nesta ordem")
    exigir('href="calibrar-sensores.html"' not in status,
           "o Calibrar giroscópio voltou ao Status, ao lado do Reconectar: ele mora à esquerda do "
           "Modo automático")
    exigir(corpo.count('href="calibrar-sensores.html"') == 1, "o Calibrar giroscópio dobrou ou sumiu")
    exigir(corpo.count('data-gesto="reconectar"') == 1, "o Reconectar sumiu ou dobrou")
    antes_do_status = corpo.split('<div class="quadro hef-q">', 1)[0]
    secao = re.findall(r'<a class="pp-intro"[^>]*>.*?</a>', antes_do_status, re.S)
    exigir(len(secao) == 1 and f'href="{PAGINA_DOS_PRIMEIROS_PASSOS}"' in secao[0],
           "os Primeiros passos não são uma seção só, acima do Status, com o clique que abre a página")
    exigir(len(secao) == 1 and "<button" not in secao[0] and "×" not in secao[0],
           "a seção dos Primeiros passos ganhou um jeito de esconder: a seção fica até os passos acabarem")
    exigir(len(secao) == 1 and f'data-campo="{CAMPO_DOS_PRIMEIROS_PASSOS}" data-hef-alvo="classe"'
           ' data-hef-classe="pronto" data-hef-quando="PRONTO"' in secao[0],
           "a seção dos Primeiros passos perdeu o endereço que a some quando acabam")
    exigir("Primeiros passos" not in status and "pp-linha" not in corpo and "bv-faixa" not in doc,
           "os Primeiros passos voltaram ao Status, ou a faixa do topo voltou")
    folha_pp = "".join(re.findall(r"<style[^>]*>(.*?)</style>", doc, re.S))
    exigir(".miolo > .pp-intro.pronto{display:none}" in folha_pp
           and ".miolo:has(> .pp-intro:not(.pronto)) > .quadro{opacity:.38;filter:grayscale(1);"
           "pointer-events:none" in folha_pp
           and "border:1px solid var(--cyan)" in folha_pp and "var(--red)" not in folha_pp.split(
               ".miolo > .pp-intro{", 1)[-1].split(".miolo:has(", 1)[0],
           "a seção não some quando acaba, o resto não fica apagado enquanto a seção está, "
           "ou a seção perdeu a cor que chama a atenção")
    folha = "".join(re.findall(r"<style[^>]*>(.*?)</style>", doc, re.S))
    exigir(".hef-pos{\n    height:var(--h-acao)" in folha
           and "width:var(--w-canto);height:var(--h-acao)" in folha,
           "os quatro botões da linha do Status deixaram de ter a mesma altura (`--h-acao`)")

    exigir(corpo.count('data-campo="cadeado" data-hef-alvo="classe"') == 1,
           "o cadeado perdeu o endereço de pintura (`cadeado` com alvo `classe`)")
    exigir(corpo.count('data-hef-classe="ligada" data-hef-quando="LIGADO"') == 1,
           "a pílula da trava perdeu a polaridade (`ligada` no `LIGADO`)")
    exigir(corpo.count('data-gesto="cadeado"') == 1, "o cadeado perdeu o endereço do clique")
    exigir(CADEADO_ROTULO in corpo, "o rótulo do cadeado sumiu da tela")
    exigir(CADEADO_DICA in corpo, "o cadeado ficou sem a razão na dica")
    for classe in ("cadeado", "canto"):
        familia = _ancestrais(corpo, classe)
        exigir(familia is not None and "quadro-topo" in familia
               and "so-ligado" not in familia and "so-desligado" not in familia,
               f"o `{classe}` saiu da linha do título do Status")

    cabeca = doc.split('<div class="tira">', 1)[0]
    exigir(not re.search(r'class="fita[ "]', cabeca) and "Selecionar:" not in doc and 'id="c-todos"' not in doc,
           "a fita do «Selecionar:» ou o «Todos» voltou à Jogar: quem escolhe o controle são as abas")
    abas = re.findall(r'<label class="aba-ctl( off)?" (?:for="c-(p\d)" role="tab" '
                      rf'data-gesto="{aba02.GESTO_DA_ABA}"|role="tab" aria-disabled="true") '
                      r'data-pref="(p\d)" data-controle="\3">', corpo)
    exigir([p for *_, p in abas] == [c["pref"] for c in MESA],
           f"as abas dos controles não são uma por lugar da mesa: {[p for *_, p in abas]}")
    exigir(sum(1 for off, _, _ in abas if off) == len(MESA) - len(monta.CONECTADOS),
           "um lugar vazio ganhou aba acesa, ou um conectado nasceu sem aba")
    exigir(all(bool(off) != bool(para) for off, para, _ in abas),
           "a aba do lugar vazio voltou a se clicar, ou a de um conectado perdeu o clique")
    exigir(not re.search(r"\.aba-ctl\.off\{[^}]*display:\s*none", doc),
           "a aba do lugar vazio voltou a sumir: a Jogar mostra P1 a P4, como as outras abas")
    corpo_do_quadro = corpo.split('<div class="quadro estica">', 1)[-1]
    exigir(0 <= corpo_do_quadro.find('class="abas-ctl"') < corpo_do_quadro.find('<div class="ctl card'),
           "a fileira das abas saiu do topo do quadro dos controles")
    exigir(aba02.PISO_DO_PLASTICO in doc and ".aba-ctl[data-controle=" in doc
           and doc.count('<style id="abas-dos-controles">') == 1,
           "a aba perdeu a cor do plástico, ou a folha das abas sumiu")

    folhas = re.sub(r"/\*.*?\*/", "", folha, flags=re.S)
    exigir(".degradou" not in folhas and "[title" not in folhas,
           "voltou regra de pintura que decide por `[title]` (ou a `.degradou`)")

    if falhas:
        raise SystemExit("ERRO em 01-jogar — decisão desfeita:\n  "
                         + "\n  ".join(f"- {f}" for f in falhas))
    aba02._conferir(doc, "01-jogar")


if __name__ == "__main__":
    import os
    import shutil
    import tempfile

    _real = onde.saida()
    _prova = pathlib.Path(tempfile.mkdtemp(prefix="hefesto-prova-01-"))
    for _vizinha in _real.glob("*.html"):
        shutil.copy2(_vizinha, _prova / _vizinha.name)
    os.environ[onde._DESVIO] = str(_prova)
    n = montar("01-jogar", "Jogar", MIOLO, aba02.CSS + CSS)
    _saida = onde.pagina("01-jogar.html")
    _saida.write_text(com_as_abas(aba02.com_o_piso("02-controles", aba02.cor_do_plastico_por_regra(
        _saida.read_text(), com_a_fita=False))))
    _conferir(_saida.read_text())
    shutil.copyfile(_prova / "01-jogar.html", _real / "01-jogar.html")
    shutil.rmtree(_prova)
    print(f"01-jogar: OK, {n} divs · mesa de {len(monta.CONECTADOS)} conectado(s) "
          f"+ {len(MESA) - len(monta.CONECTADOS)} lugar(es) vazio(s)")
