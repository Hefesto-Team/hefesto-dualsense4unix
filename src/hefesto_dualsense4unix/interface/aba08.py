import ast
import importlib.util
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import onde
from monta import FIM_DA_ABA, TOPO
from monta import (DS, MESA, CONECTADOS, CSS_DA_BARRA_DE_LUZ, CSS_GLIFO, CSS_POPUP, TRAVESSAO,
                   cor_da_zona, monta, player_slot_color,
                   ressalva as monta_ressalva, svg, vestido)

from onde import RAIZ as R

from hefesto_dualsense4unix.interface import conexoes as _aba_conexoes
from hefesto_dualsense4unix.interface.dados_do_mapa import COR_NA_REGUA, COR_NA_SALA, MAPEAR_ENTRADAS
from hefesto_dualsense4unix.integrations import entrada_a_entrada as _entrada_a_entrada

from hefesto_dualsense4unix.integrations import arranjo_da_mesa as _motor
from hefesto_dualsense4unix.integrations import dicas_da_conexao as _dicas
from hefesto_dualsense4unix.integrations import ordens_da_mesa as _ordens
from pacotes import a08_conexoes as _pacote08
from hefesto_dualsense4unix.integrations import radio_da_mesa as _radio_da_mesa
from hefesto_dualsense4unix.integrations import bluez_dbus as _bluez_dbus
from hefesto_dualsense4unix.integrations import censo_das_ondas as _censo_das_ondas
from hefesto_dualsense4unix.integrations import diario_do_radio as _diario_do_radio
from hefesto_dualsense4unix.integrations import exame_da_mesa as _exame_da_mesa
from hefesto_dualsense4unix.integrations import receptor_sem_fio as _receptor_sem_fio
import datetime as _dt
from hefesto_dualsense4unix.interface.movimento_da_casa import GIRO_DO_ANALOGICO, svg_em_url
from hefesto_dualsense4unix.mods import tema as _tema
import pacotes as _pacote_base

def _valor(no, ja):
    if isinstance(no, ast.Name):
        return ja[no.id]
    if isinstance(no, ast.Attribute):
        return no.attr
    if isinstance(no, ast.Dict):
        return {_valor(k, ja): _valor(v, ja) for k, v in zip(no.keys, no.values)}
    if isinstance(no, ast.Tuple):
        return tuple(_valor(e, ja) for e in no.elts)
    if isinstance(no, ast.List):
        return [_valor(e, ja) for e in no.elts]
    return ast.literal_eval(no)


def _constantes(caminho, nomes):
    arvore = ast.parse(pathlib.Path(caminho).read_text())
    ja, achado = {}, {}
    for no in arvore.body:
        if isinstance(no, ast.Assign) and len(no.targets) == 1:
            alvo, valor = no.targets[0], no.value
        elif isinstance(no, ast.AnnAssign) and no.value is not None:
            alvo, valor = no.target, no.value
        else:
            continue
        if not isinstance(alvo, ast.Name):
            continue
        try:
            ja[alvo.id] = _valor(valor, ja)
        except (ValueError, TypeError, KeyError, SyntaxError):
            continue
        if alvo.id in nomes:
            achado[alvo.id] = ja[alvo.id]
    if faltam := set(nomes) - set(achado):
        raise SystemExit(f"ERRO: {caminho} não tem mais {sorted(faltam)} — "
                         f"a tela dependia deles.")
    return achado


RADIO = _constantes(
    R / "src/hefesto_dualsense4unix/integrations/radio_da_mesa.py",
    {"HZ_INPUT_SEM_MIC", "HZ_INPUT_COM_MIC", "HZ_AUDIO_COM_MIC"})

MULT = _constantes(R / "src/hefesto_dualsense4unix/daemon/subsystems/rumble.py",
                   {"RUMBLE_POLICY_MULT"})["RUMBLE_POLICY_MULT"]
_RUM = _constantes(R / "src/hefesto_dualsense4unix/core/rumble.py",
                   {"SEM_TETO"})
ORC = _constantes(R / "src/hefesto_dualsense4unix/app/actions/config/secao_orcamento.py",
                  {"PERFIS", "ROTULOS_DOS_PERFIS", "TETO_POR_PERFIL"})
ORC["SEM_TETO"] = _RUM["SEM_TETO"]

fala_do_teto = _aba_conexoes.fala_do_teto

PERFIL_DA_MESA = ORC["PERFIS"][0]
ORCAMENTO_DA_MESA = ORC["TETO_POR_PERFIL"][PERFIL_DA_MESA]
TETO_GLOBAL = fala_do_teto(ORCAMENTO_DA_MESA)

_alvo = R / "src/hefesto_dualsense4unix/app/fala_do_mapa.py"
_spec = importlib.util.spec_from_file_location("fala_do_mapa_da_tela", _alvo)
_fala = importlib.util.module_from_spec(_spec)
sys.modules["fala_do_mapa_da_tela"] = _fala
_spec.loader.exec_module(_fala)


def num(valor):
    inteiro, _, decimal = _fala.formata_pt_br(valor).partition(",")
    milhar = f"{int(inteiro):,}".replace(",", ".")
    return milhar if decimal == "0" and float(valor).is_integer() else f"{milhar},{decimal}"


def _estado_da_aba_controles(campos):
    arq = pathlib.Path(__file__).resolve().parent / "aba02.py"
    for no in ast.parse(arq.read_text()).body:
        if not (isinstance(no, ast.Assign) and len(no.targets) == 1
                and getattr(no.targets[0], "id", "") == "ESTADO"):
            continue
        fora = {}
        for chave, chamada in zip(no.value.keys, no.value.values):
            kw = {k.arg: k.value for k in getattr(chamada, "keywords", [])}
            if faltam := set(campos) - set(kw):
                raise SystemExit(
                    f"ERRO: o ESTADO da aba02 não tem mais {sorted(faltam)} em "
                    f"{chave.value!r}. A linha fechada desta aba mostra a máscara e a "
                    f"bateria de lá — se as duas mudaram de nome, mude aqui também.")
            fora[chave.value] = {c: ast.literal_eval(kw[c]) for c in campos}
        return fora
    raise SystemExit("ERRO: `ESTADO` sumiu de aba02.py — o resumo da linha fechada "
                     "desta aba (máscara · microfone · bateria) sai de lá.")


DA_CONTROLES = _estado_da_aba_controles({"bat"})
if faltam := {c["pref"] for c in MESA} - set(DA_CONTROLES):
    raise SystemExit(f"ERRO: a MESA tem {sorted(faltam)} e o ESTADO da aba02 não.")

SEGUE_O_GLOBAL = _aba_conexoes.SEGUE_O_GLOBAL


CASA_DO_TETO_GLOBAL = _aba_conexoes.CASA_DO_TETO_GLOBAL
ABA_DO_TETO_GLOBAL = _aba_conexoes.ABA_DO_TETO_GLOBAL

SEM_NOME = _pacote08.SEM_NOME
ADAPTADORES = [
    {"nome": "Sala", "modelo": "Adaptador USB", "onde": "Entrada 3",
     "detalhe": "traseira", "prefs": ["p2", "p3"]},
    {"nome": SEM_NOME, "modelo": "Adaptador interno", "onde": "Interno",
     "detalhe": "M.2", "prefs": []},
]


def sel(opcoes, escolhida, classe="pronto", dica="", gesto="", campo=""):
    marca = f' data-gesto="{gesto}"' if gesto else ""
    endereco = f' data-campo="{campo}" data-hef-alvo="valor"' if campo else ""
    corpo = "".join(f'<option{" selected" if o == escolhida else ""}>{o}</option>'
                    for o in opcoes)
    diz = f' data-dica="{dica}"' if dica else ""
    return f'<select class="{classe}"{diz}{marca}{endereco}>{corpo}</select>'


_CRU_DA_SIGLA = {"USB": "usb", "BT": "bt"}

_PALAVRA = _constantes(
    R / "src/hefesto_dualsense4unix/app/actions/home_actions.py",
    {"_PALAVRA_DO_TRANSPORTE", "PALAVRA_DE_TRANSPORTE_DESCONHECIDO"})


def palavra_do_transporte(cru):
    bruto = str(cru or "").strip()
    if not bruto:
        return _PALAVRA["PALAVRA_DE_TRANSPORTE_DESCONHECIDO"]
    return _PALAVRA["_PALAVRA_DO_TRANSPORTE"].get(bruto.lower(), bruto)


def transporte_de(c):
    cru = str(c.get("transporte") or "").strip().lower()
    if cru:
        return cru
    sigla = str(c.get("via") or "")
    if sigla not in _CRU_DA_SIGLA:
        raise SystemExit(
            f"ERRO em 08-conexoes: o controle {c.get('pref')!r} diz via={sigla!r}, "
            f"que não é sigla de transporte, e a mesa do desenho não trouxe a "
            f"chave crua `transporte`. Quem pergunta transporte pergunta à chave "
            f"crua — a palavra da tela muda com o glossário.")
    return _CRU_DA_SIGLA[sigla]


def e_radio(c):
    return transporte_de(c) == "bt"


NO_CABO = [c for c in CONECTADOS if not e_radio(c)]
NO_RADIO = [c for c in CONECTADOS if e_radio(c)]

CAMPO_DAS_DICAS = "dicas"


PEDIDO_DO_DESENHO = {"aparelho": "AABBCC0000F7", "lugar": "L1", "nome": MESA[2]["nome"]}


def _dicas_da_cena():
    frase = _ordens.Linha(texto="Ele emite ruído em cima da faixa dos controles.",
                          selo=_ordens.DERIVADO_DA_CONTA)
    fala_melhor = _ordens.Linha(
        texto="O receptor atrás de um hub perde sinal; direto no gabinete ele fala melhor.",
        selo=_ordens.DERIVADO_DA_CONTA)
    wifi = _ordens.Ordem(
        chave=_ordens.R1_RADIO_LARGO_NO_MESMO_HUB, acao="Mova o Wi-Fi", o_que_eu_vi=frase,
        por_que_importa=frase, ganho_esperado=frase)
    teclado = _ordens.Ordem(
        chave=_ordens.R4_TECLADO_SO_NO_HUB, acao="Mova o teclado", o_que_eu_vi=frase,
        por_que_importa=fala_melhor, ganho_esperado=frase, destino="9")
    painel = _dicas.montar(
        [
            _dicas.dica_do_pedido(PEDIDO_DO_DESENHO["aparelho"], PEDIDO_DO_DESENHO["nome"],
                                  "da Entrada 4", PEDIDO_DO_DESENHO["lugar"]),
            _dicas.dica_do_movimento(_dicas.Movimento(
                controle="p2", jogador=2, nome_do_controle=MESA[1]["nome"], de_id="meio",
                de_nome="Meio", para_id="direita", para_nome="Direita", controles_no_de=3,
                bons=20, sufocado=True)),
            _dicas.dica_da_ordem(wifi, "atencao", slot=0, dica_de_ignorar=_pacote08.DICA_DO_IGNORAR),
            _dicas.dica_da_ordem(teclado, "atencao", slot=1, de="Entrada 4", para="Entrada 9",
                                 dica_de_ignorar=_pacote08.DICA_DO_IGNORAR),
            _dicas.dica_da_conferencia(
                "energia_das_portas", "Energia das entradas", "atencao",
                "A entrada 12 entrega menos corrente do que o aparelho pede."),
        ],
        ["Suporte ao controle", "Pareamentos salvos"])
    return _aba_conexoes.html_das_dicas(painel, _pacote08.icone_da_dica)


rotulo = _pacote08.rotulo_do_controle


CSS = CSS_GLIFO + CSS_POPUP + """  .quadro:has(> input.abre) .quadro-topo{padding-bottom:11px}
  .quadro:has(> input.abre:checked) .quadro-topo{padding-bottom:5px}
  .quadro:has(> input.abre:checked) > .quadro-corpo{padding-top:4px}

  .renomeia{border-bottom:1px dashed var(--linha);cursor:text}
  .renomeia:hover{border-bottom-color:var(--cyan)}
  .renomeia:focus{outline:none;border-bottom-style:solid;border-bottom-color:var(--cyan)}

  .gc-item.off .gc-nome{color:var(--fg)}
  .gc-item.off{cursor:default;border-style:dashed}
  .gc-item.off .gc-cabeca{justify-content:center}
  .gc-item.off .gc-abre{display:none}
  .gc-item.off .gc-quem{flex:0 1 auto;justify-content:center}
  .gc-item.off .gc-cabeca{border-bottom:0}
  .gc-item.off .gc-dono,
  .gc-item.off .gc-num{display:none}
  .gc-item.off .gc-nome b{color:var(--texto-suave);font-weight:600}
  .gc-item.off .gc-nome{font-weight:400}
  .gc-item.off .gc-nome .sep{margin:0 6px;color:var(--fg)}
  .gc-item.off .ds-mini{opacity:.3}
  .gc-item.off .gc-abre,
  .gc-item.off .gc-num{pointer-events:none;color:var(--fg)}

  .linha-rot{display:flex;align-items:center;gap:8px;height:19px;margin-bottom:4px}
  .duas-colunas{display:grid;grid-template-columns:1fr 1fr;gap:0;align-items:stretch}
  .duas-colunas > .lado-e{padding-right:17px}
  .lado-e,.lado-d{display:flex;flex-direction:column;min-width:0}
  .lado-d{padding-left:16px;border-left:1px solid var(--border-sutil)}
  .pilha{display:flex;flex-direction:column;gap:8px}

  .letreiro{position:relative;display:flex;align-items:center;min-height:30px;box-sizing:border-box;
        overflow:hidden;border:1px solid var(--orange);border-radius:9px;
        background:rgba(255,184,108,.08);color:var(--fg);font-size:var(--letra-2)}
  .lt-trilho{display:flex;align-items:center;flex:none}
  .cartao-dica{display:flex;align-items:center;gap:10px;flex:none;white-space:nowrap}
  .cartao-dica + .cartao-dica::before{content:"";flex:none;width:5px;height:5px;margin:0 22px 0 26px;
        border-radius:50%;background:var(--orange)}
  .cd-cab{display:contents}
  .cd-ic{flex:0 0 auto;display:inline-flex;color:var(--orange)}
  .cartao-dica.nivel-nota .cd-ic{color:var(--yellow)}
  .cartao-dica.nivel-grave h4{color:var(--orange)}
  .cartao-dica .cd-ic svg.i{width:16px;height:16px;flex:0 0 16px;fill:none;stroke:currentColor;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round}
  .cartao-dica h4{margin:0;font-size:var(--letra-2);font-weight:600;color:var(--fg);line-height:1.3}
  .cartao-dica .cd-x{order:9;flex:0 0 24px;width:24px;height:24px;padding:0;
              border:0;border-radius:5px;background:none;color:var(--fg);font-size:var(--letra-3);
              line-height:1;display:inline-flex;align-items:center;justify-content:center;
              cursor:pointer}
  .cartao-dica .cd-x:hover{background:var(--sel-bg);color:var(--fg)}
  .cd-detalhe{margin:0;font-size:var(--letra-1);font-family:'JetBrains Mono',monospace;
              color:var(--texto-suave)}
  .cartao-dica .cd-pic{display:flex;align-items:center;gap:6px;margin:0;
             font-size:var(--letra-1);font-family:'JetBrains Mono',monospace;color:var(--texto-suave)}
  .cartao-dica .cd-pic i{font-style:normal;color:var(--green)}
  .cd-acao{display:flex}
  .cartao-dica .cd-botao{display:flex;align-items:center;justify-content:center;width:auto;
              box-sizing:border-box;height:28px;min-height:28px;padding:0 12px;text-align:center;
              text-decoration:none;border-color:var(--green);color:var(--green)}
  .cartao-dica .cd-botao:hover{background:rgba(80,250,123,.09)}
  .cartao-dica.calada .cd-ic,.cartao-dica.calada h4,.cartao-dica.calada .cd-pic,
  .cartao-dica.calada .cd-detalhe{opacity:.45}

  .gc .ext-vaga{display:contents}
  .gc .ext-linha{grid-column:span 2;border:1px solid var(--border-sutil);
                 border-left:3px dashed var(--border-forte);border-radius:7px}
  .gc .ext-vaga > .nada{display:none}
  .gc .ext-linha[data-larga]{grid-column:1/-1}
  .gc .ext-linha{display:flex;align-items:center;gap:8px;
                 min-height:28px;padding:0 12px;
                 font-size:var(--letra-1);color:var(--fg);
                 border-top:1px solid var(--border-sutil);
                 border-left:3px dashed var(--border-forte)}
  .gc .ext-nome{color:var(--fg);font-weight:600;white-space:nowrap;flex:0 0 auto}
  .gc .ext-via{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;font-size:var(--letra-1);
               white-space:nowrap}
  .gc .ext-aviso{color:var(--orange);font-size:var(--letra-1);text-align:right}
  .gc .ext-botoes{font-size:var(--letra-1);letter-spacing:.06em;white-space:nowrap}
  .gc .ext-desenho{flex:0 0 auto;display:inline-flex;align-items:center;justify-content:center;
                   width:34px;height:22px;color:var(--fg)}
  .gc .ext-desenho svg{width:34px;height:22px;display:block}
  .ext-sprite symbol *{vector-effect:non-scaling-stroke;stroke-width:1.3px}
  .gc .ext-declara{display:flex;align-items:center;gap:6px;flex:none}
  .gc .ext-declara select.pronto{height:26px;line-height:1.2;padding-top:0;padding-bottom:0;
                                 width:64px}
  .gc .ext-declara select.pronto[data-gesto="externo-cor"]{width:132px}
  .gc .ext-acessorio{border-left:3px solid var(--c-acessorio)}
  .gc .ext-acessorio .ic{flex:none}
  .gc .ext-acessorio .c-verde{color:var(--green)}
  .gc .ext-acessorio .c-amarelo{color:var(--yellow)}
  .gc .ext-acessorio .c-laranja{color:var(--orange)}
  .gc .ext-acessorio .c-mudo{color:var(--texto-mudo)}
  .gc .ext-acessorio .c-acessorio{color:var(--c-acessorio)}
  .gc .ext-acessorio .est{display:inline-flex;align-items:center;gap:5px;font-size:var(--letra-1);
                          white-space:nowrap;flex:none}
  .gc .ext-acessorio .est i{width:8px;height:8px;border-radius:50%;display:inline-block}
  .gc .ext-acessorio .est-verde{color:var(--green)}
  .gc .ext-acessorio .est-verde i{background:var(--green);box-shadow:0 0 6px var(--green)}
  .gc .ext-acessorio .est-amarelo{color:var(--yellow)}
  .gc .ext-acessorio .est-amarelo i{background:var(--yellow)}
  .gc .ext-acessorio .est-laranja{color:var(--orange)}
  .gc .ext-acessorio .est-laranja i{background:var(--orange)}
  .gc .ext-acessorio .est-mudo{color:var(--texto-mudo)}
  .gc .ext-acessorio .est-mudo i{background:var(--border-forte)}
  .gc .ext-acessorio .bat{width:34px;height:10px;border:1px solid var(--texto-mudo);border-radius:2px;
                          padding:1px;flex:none;box-sizing:content-box;display:inline-block}
  .gc .ext-acessorio .bat i{display:block;height:100%;background:var(--green);border-radius:1px}
  .gc .ext-acessorio .ext-via{text-align:right;color:var(--texto-suave)}

  .miolo .acoes{display:grid;grid-auto-flow:column;grid-auto-columns:1fr;gap:8px;width:100%}
  .miolo .acoes .btn{width:100%;display:flex;align-items:center;justify-content:center;
                     padding:0 10px}

  select.pronto{border-radius:6px;font-size:var(--letra-1);font-family:inherit;padding:0 8px;
    border:1px solid var(--border-forte);background:var(--app-bg);color:var(--texto-suave);
    cursor:pointer}
  select.pronto:hover{border-color:var(--comment)}
  select.pronto.pergunta{border-color:var(--cyan);color:var(--cyan)}

  .gc-r{display:none}
  .gc{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}
  @media (max-width:1180px){.gc{grid-template-columns:repeat(2,minmax(0,1fr))}}
  .gc-item{position:relative;display:flex;flex-direction:column;min-width:0;
           padding:3px 12px 8px;border:1px solid var(--border-forte);
           border-radius:9px;background:var(--app-bg);overflow:hidden}
  .gc-cor{position:absolute;left:0;right:0;top:0;height:3px;display:block;
          color:transparent;background:currentColor}
  .gc-cabeca{display:flex;align-items:center;gap:10px;height:62px;
             border-bottom:1px solid var(--border-sutil)}
  .gc-quem{flex:1;min-width:0;display:flex;flex-wrap:wrap;align-items:center;
           column-gap:6px;row-gap:1px}
  .gc-num{flex:0 0 auto;font-size:var(--letra-2);font-weight:700;color:var(--purple);
          cursor:pointer}
  .gc-dono{box-sizing:border-box;width:100%;min-width:0;height:28px;padding:0 8px;
           border:1px solid var(--border-forte);border-radius:7px;background:transparent;
           color:var(--fg);font:inherit;font-size:var(--letra-2);font-weight:600;
           text-overflow:ellipsis}
  .gc-dono::placeholder{color:var(--fg);font-weight:400}
  .gc-dono:hover{border-color:var(--texto-suave)}
  .gc-dono:focus{border-color:var(--purple);outline:none}
  .gc-abre{flex:0 0 auto;display:flex;align-items:center;height:62px;
           cursor:pointer;border-radius:7px}
  .gc-cabeca:hover .gc-nome{color:var(--fg)}
  .gc-abre .ds-mini{flex:0 0 76px;width:76px;height:auto}
  .gc-nome{flex:0 1 auto;min-width:0;max-width:100%;font-size:var(--letra-2);font-weight:600;color:var(--texto-suave);
           white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .btn.apagado{cursor:help}
  .ferramentas .btn.apagado{opacity:.45}
""" + f"  .gc-item {CSS_DA_BARRA_DE_LUZ}\n" + """  .ferramentas{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:10px;
               margin:10px 0 0}

  .gc-cabeca{border-bottom:0}
  .gc .gi{flex:none;width:15px;height:15px;color:var(--texto-suave)}
  .gc .gi.emo{width:auto;height:auto;font-size:var(--letra-3);line-height:1;
    font-family:"Noto Color Emoji","Apple Color Emoji","Segoe UI Emoji",sans-serif}
  .gc-selos{display:flex;align-items:center;justify-content:space-between;width:100%;min-height:24px;
            --i:clamp(15px,calc(100cqw / (var(--n) * 1.3 - .3 + var(--p) * 1.9)),20px)}
  .gc-selo{display:inline-flex;align-items:center;justify-content:center;flex:none;
           min-height:24px;opacity:.3}
  .gc-selo .gi{width:var(--i);height:var(--i);color:var(--fg)}
  .gc-selo.on{opacity:1}
  .gc-selo.on .gi{color:var(--cyan)}
  .gc-selo .gc-pct{margin-left:calc(var(--i) * 2 / 15);font-size:var(--letra-1);line-height:1;
                   font-variant-numeric:tabular-nums;white-space:nowrap;color:var(--fg)}
  .gc-selo.on .gc-pct{color:var(--cyan)}
  .gc-selo.baixa .gi,.gc-selo.baixa .gc-pct{color:var(--orange)}
  .gc-nome:has(> .gc-selos){flex:1 1 0;container-type:inline-size}
  .gc-nome .pt{display:none}
  .gc-pe{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);gap:8px;
         padding-top:6px}
  .gc-pe > .btn{box-sizing:border-box;width:100%;min-width:0;height:28px;margin:0;font-size:var(--letra-1)}
  .gc-pe > .gc-diag{padding:0 10px}
  .gc-item{container-type:inline-size}
  @container (max-width:300px){.gc-pe > .gc-diag{padding:0 4px;gap:5px}}
  @container (max-width:245px){.gc-diag > span{display:none}}
  .gc-diag{gap:7px;justify-content:center;text-decoration:none}
  .gc-diag .gi{color:currentColor}
  .gc-item.off .gc-pe{visibility:hidden}
  .gc-item.off .gc-quem{position:absolute;inset:0}
  .dg-cx{width:600px}
  .dg-corpo{gap:6px;overflow-y:auto}
  .dg-resumo{font-size:var(--letra-2);color:var(--orange);font-weight:600;margin-bottom:2px}
  .dg-resumo.ok{color:var(--green)}
  .dg-resumo.sem{color:var(--texto-suave)}
  .dg-sep{font-size:var(--letra-1);color:var(--texto-suave);margin-top:8px}
  .dg-l{display:flex;align-items:center;gap:10px;min-height:44px;padding:6px 10px;
    border:1px solid var(--border-sutil);border-radius:8px;background:var(--app-bg)}
  .dg-l.warn{border-color:var(--orange)}
  .dg-st{flex:none;display:flex}
  .dg-l.warn .dg-st{color:var(--orange)}
  .dg-l.ok .dg-st{color:var(--green)}
  .dg-l.sem .dg-st{color:var(--texto-suave)}
  .dg-st .gi{width:18px;height:18px}
  .dg-o{flex:1;min-width:0;display:flex;flex-direction:column;gap:2px}
  .dg-o b{font-size:var(--letra-2);color:var(--fg)}
  .dg-o .dg-t{font-size:var(--letra-1);color:var(--texto-suave);line-height:1.35}
  .dg-l .btn{flex:none;height:28px;text-decoration:none}
  .dg-l.ok{min-height:36px}
  .dg-rod{padding-top:4px}

  .ferramentas .btn{width:100%;height:28px;display:flex;align-items:center;justify-content:center;
                    gap:7px;padding:0 10px;white-space:nowrap}
  .ferramentas .i.ds{width:21px}
  .ferramentas .i{width:14px;height:14px;flex:0 0 auto;fill:none;stroke:currentColor;
                  stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
  .mp-cx{width:760px}
  .mp{display:flex;flex-direction:column;gap:14px}
  .mp-diz{margin:0;display:flex;align-items:center;gap:9px;color:var(--fg);
          font-size:var(--letra-2);font-weight:600}
  .mp-luz{flex:0 0 auto;width:8px;height:8px;border-radius:50%;background:var(--comment)}
  .mp-luz[data-estado="esperando"]{background:var(--cyan);animation:mp-pulso 1.4s steps(8) infinite}
  .mp-luz[data-estado="porta"]{background:var(--green);box-shadow:0 0 6px var(--green)}
  @keyframes mp-pulso{0%,100%{opacity:1}50%{opacity:.25}}
  @media (prefers-reduced-motion:reduce){.mp-luz[data-estado="esperando"]{animation:none}}
  .mp-duas{display:grid;grid-template-columns:minmax(0,1.5fr) 1px minmax(0,1fr);gap:0 18px}
  .mp-duas::before{content:"";grid-column:2;grid-row:1;background:var(--border-sutil)}
  .mp-esq{grid-column:1;grid-row:1;display:flex;flex-direction:column;gap:8px;min-width:0}
  .mp-dir{grid-column:3;grid-row:1;display:flex;flex-direction:column;gap:8px;min-width:0}
  .mp-rot{font-size:var(--letra-1);font-weight:600;color:var(--rot-campo)}
  .mp-porta{border:1px solid var(--border-sutil);border-radius:7px;background:var(--app-bg);
            padding:4px 12px;min-height:42px}
  .mp-porta > .nada{display:none}
  .mp-fatos{display:grid;grid-template-columns:auto minmax(0,1fr);margin:0}
  .mp-fatos dt,.mp-fatos dd{margin:0;height:25.5px;display:flex;align-items:center;font-size:var(--letra-1);
                            border-bottom:1px solid var(--border-sutil)}
  .mp-fatos dt{color:var(--fg);padding-right:16px}
  .mp-fatos dd{color:var(--fg);font-weight:600;min-width:0;overflow:hidden;
               text-overflow:ellipsis;white-space:nowrap}
  .mp-fatos dt:nth-last-child(2),.mp-fatos dd:last-child{border-bottom:none}
  .mp-campos{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:10px;margin-top:4px}
  .mp-campos label{display:flex;flex-direction:column;gap:5px;min-width:0}
  .mp-campos input,.mp-campos select{width:100%;height:var(--h-escolha,34px);padding:0 9px;
                  border-radius:7px;border:1px solid var(--border-forte);background:var(--app-bg);
                  color:var(--fg);font:inherit;font-size:var(--letra-2)}
  .mp-campos input:focus,.mp-campos select:focus{border-color:var(--purple);outline:none}
  .mp-casas{list-style:none;margin:0;padding:0;display:grid;font-size:var(--letra-1);
            grid-template-columns:repeat(5,minmax(0,1fr));gap:6px}
  .mp-casas:has(li:nth-child(26)){grid-template-columns:repeat(8,minmax(0,1fr))}
  .mp-casas:has(li:nth-child(41)){grid-template-columns:repeat(13,minmax(0,1fr));gap:3px;
                                  font-size:var(--letra-1)}
  .mp-casas li{height:27px;display:flex;align-items:center;justify-content:center;
               border-radius:6px;font-weight:600;color:var(--green);
               border:1px solid rgba(80,250,123,.55);background:rgba(80,250,123,.09);cursor:help}
  .mp-casas li.vazio{grid-column:1 / -1;justify-content:flex-start;height:25.5px;border:0;
                     background:none;color:var(--fg);font-weight:400;cursor:default}
  .mp-conta{margin:0;font-size:var(--letra-1);color:var(--fg)}
  .mp-cx .tn-rod .btn.principal{border-color:var(--green);color:var(--green)}
  .mp-cx .tn-rod .btn.principal:hover{background:rgba(80,250,123,.09)}
  .acao{font-size:var(--letra-1);color:var(--cyan);border-bottom:1px dotted var(--cyan);cursor:pointer}

  .tab{width:100%;border-collapse:collapse;font-size:var(--letra-1)}
  .tab th{color:var(--rot-campo);font-weight:600;text-align:left;font-weight:600;font-size:var(--letra-1);
          padding:0 8px 6px 0;
          border-bottom:1px solid var(--border-forte)}
  .tab td{padding:6px 8px 6px 0;color:var(--texto-suave);border-bottom:1px solid var(--border-sutil)}
  .tab tr:last-child td{border-bottom:none}
  .tab .mudo{color:var(--fg)}
  .vizinhos{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:11px}
  .vizinhos select.pronto{width:100%}
  .viz{display:flex;flex-direction:column;gap:4px;min-width:0}
  .viz .qual{font-size:var(--letra-1);color:var(--fg);white-space:nowrap;overflow:hidden;
             text-overflow:ellipsis}
  .viz .vaviso{display:none}
  .viz .onde{font-size:var(--letra-1);color:var(--fg);white-space:nowrap;overflow:hidden;
             text-overflow:ellipsis}
  .viz .vaviso.on ~ .onde{color:var(--orange)}
  .lado-e > .empurra,.lado-d > .empurra{margin-top:auto}

  a.btn{text-decoration:none}

  .tn-cx .moldura{padding-right:6px}
  .mm-rot{font-size:var(--letra-1);font-weight:600;color:var(--purple);
          }
  .mm-rot-linha{display:flex;align-items:center;gap:8px;height:19px}

  .mm-lista{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin-bottom:12px}
  .mm-ap{height:26px;padding:0 9px;border-radius:6px;background:var(--elevated);
         border:1px solid var(--border-forte);color:var(--texto-suave);
         font:inherit;font-size:var(--letra-1);cursor:pointer;display:inline-flex;
         align-items:center;gap:4px}
  .mm-ap code{font-family:'JetBrains Mono',monospace;font-size:var(--letra-1);color:var(--fg)}
  .mm-ap:hover{border-color:var(--comment);color:var(--fg)}
  .mm-ap.on{border-color:var(--purple);background:var(--sel-bg);color:var(--fg);font-weight:600}
  .mm-ap.on code{color:var(--purple)}

  .mm-face{margin-bottom:12px}
  .mm-face-cab{display:flex;align-items:center;gap:9px;margin-bottom:6px}
  .mm-face-nome{font-size:var(--letra-1);font-weight:600;color:var(--texto-suave)}
  .tn-cx .mm-face-cab .btn{height:23px;font-size:var(--letra-1);padding:0 8px}
  #mapear-entradas .tn-cx{width:820px}
  .mm-grade{display:grid;grid-template-columns:repeat(7,minmax(0,104px));
            gap:5px;align-items:start;justify-content:start}
  .mm-grade-hubs{grid-template-columns:repeat(3,minmax(0,200px))}
  .mm-hub-nome{font-size:var(--letra-1);font-weight:600;color:var(--texto-suave);padding-left:2px;
               overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .hub-pergunta{display:flex;align-items:center;gap:8px;margin:0 0 8px;padding:5px 7px;
                border:1px dashed var(--border-forte);border-radius:7px}
  .hub-rot{display:flex;align-items:center;gap:7px;font-size:var(--letra-1);color:var(--texto-suave)}
  .hub-sel{height:var(--h-acao);min-width:64px;padding:0 7px;border-radius:7px;background:var(--app-bg);
           border:1px solid var(--border-forte);color:var(--fg);font:inherit;font-size:var(--letra-1)}
  .hub-nome{flex:1 1 auto;min-width:0;width:auto}
  .hub-pergunta .btn{flex:0 0 auto}
  .mm-ligado{font-size:var(--letra-1);color:var(--fg);line-height:1.4;padding-left:2px}
  .mm-ligado b{color:var(--texto-suave);font-weight:600}
  .mm-cel{display:flex;flex-direction:column;gap:4px}
  .mm-sq{min-height:56px;width:100%;padding:2px 3px;border-radius:6px;
         background:var(--app-bg);border:1px solid var(--border-forte);
         color:var(--texto-suave);font:inherit;cursor:pointer;
         display:flex;flex-direction:column;align-items:center;justify-content:center;
         gap:1px;text-align:center;line-height:1.15;overflow:hidden}
  .mm-n{font-family:'JetBrains Mono',monospace;font-size:var(--letra-1);font-weight:700;color:var(--fg)}
  .mm-c{font-size:var(--letra-1);color:var(--texto-suave);word-break:break-word}
  .mm-c.mm-vazia{color:var(--fg);font-style:italic}
  .mm-ext{font-size:var(--letra-1);color:var(--fg)}
  .mm-v{font-size:var(--letra-1);font-weight:600}
  .mm-sq[data-v="cheia"]{opacity:.72}
  .mm-sq[data-v="cheia"] .mm-v{color:var(--fg)}
  .mm-sq[data-v="serve"]{border-color:var(--comment)}
  .mm-sq[data-v="serve"] .mm-v{color:var(--fg)}
  .mm-sq[data-v="evite"]{border-color:var(--orange)}
  .mm-sq[data-v="evite"] .mm-v{color:var(--orange)}
  .mm-sq[data-v="melhor"]{border-color:var(--green);background:rgba(80,250,123,.07)}
  .mm-sq[data-v="melhor"] .mm-v{color:var(--green)}
  .mm-sq.mm-filha,.mm-cel .mm-sq + .mm-sq{border-style:dashed;margin-left:9px;width:calc(100% - 9px)}

  .mm-sala{margin:14px 0 12px}
  .mm-perg{display:flex;align-items:center;gap:10px;margin-top:9px}
  .mm-perg > .mm-q{flex:1;min-width:0}
  .mm-q{font-size:var(--letra-1);color:var(--texto-suave);display:flex;align-items:center;gap:7px}
  .tn-cx .mm-sala .seg button{flex:0 0 auto;min-width:92px;height:28px;
                              font-size:var(--letra-1);padding:0 14px}

  .mm-conf-linha{margin:11px 0 0;font-size:var(--letra-1);line-height:1.55;
                 color:var(--fg)}
  .mm-conf-linha b{font-weight:600;color:var(--texto-suave)}
  .mm-conf-linha span{cursor:help;border-bottom:1px dotted var(--border-forte)}
  .mm-conf-linha.sumido{display:none}

  .mm-acoes{display:flex;align-items:center;gap:8px}
  .mm-acoes > .btn{flex:0 0 auto;min-width:172px;justify-content:center}
  .mm-nova{display:flex;align-items:center;gap:8px;margin-left:auto}
  .mm-campo{height:var(--h-acao);width:118px;padding:0 9px;border-radius:7px;
            background:var(--app-bg);border:1px solid var(--border-forte);
            color:var(--fg);font:inherit;font-size:var(--letra-1)}
  .mm-campo::placeholder{color:var(--fg)}
  .tn-rod.mm-rod{justify-content:flex-end}
  .tn-rod.mm-rod .btn{flex:0 0 auto;padding:0 22px}

  .ce-cartao{display:flex;flex-direction:column;gap:6px;padding:14px 15px;
             border-radius:8px;background:var(--app-bg);
             border:1px solid var(--border-sutil)}
  .ce-perg{font-size:var(--letra-3);font-weight:600;color:var(--fg);line-height:1.35}
  .ce-cont{font-family:'JetBrains Mono',monospace;font-size:var(--letra-1);color:var(--purple)}
  .ce-quem{font-size:var(--letra-1);color:var(--texto-suave);line-height:1.55}
  .ce-quem code{font-family:'JetBrains Mono',monospace;font-size:var(--letra-1);color:var(--fg)}
  .ce-botoes{display:grid;grid-auto-flow:column;grid-auto-columns:1fr;gap:8px;margin-top:12px}
  .tn-cx .ce-botoes .btn{width:100%;text-decoration:none;justify-content:center;
                         padding:0 6px;min-width:0}
  .btn.foco{outline:2px solid var(--purple);outline-offset:2px}
"""


FOLGA_DO_LETREIRO_PX = 16


CSS += f"""
  .lt-trilho{{padding-left:{FOLGA_DO_LETREIRO_PX}px}}
  @media (prefers-reduced-motion:reduce){{
    .lt-trilho{{display:grid;flex:1;min-width:0;padding:0 10px 0 {FOLGA_DO_LETREIRO_PX}px}}
    .lt-trilho > .cartao-dica{{grid-area:1/1;min-width:0}}
    .cartao-dica + .cartao-dica::before{{display:none}}
    .lt-trilho > .cartao-dica:not([data-lt-vez]){{opacity:0;pointer-events:none}}
  }}
"""


LARG_NOME = 220
CSS += (f"\n  .gc-cabeca,\n"
        f"  .gc .ext-linha{{--larg-nome:{LARG_NOME}px}}\n")

ESTADOS = ["todos"] + [c["pref"] for c in MESA]

_regras = [
    f"  .quadro-corpo:has(#gc-{estado}:checked) .gc-{estado}"
    "{border-color:var(--purple);box-shadow:0 0 0 1px var(--purple)}"
    for estado in ESTADOS if estado != "todos"
]
CSS += "\n" + "\n".join(_regras) + "\n"

CSS += """
  .porta{margin-left:auto;font-size:var(--letra-1);line-height:17px;height:17px;
    color:var(--fg);text-decoration:none;white-space:nowrap}
  .porta:hover{color:var(--cyan);text-decoration:underline}
"""


VER_IGNORADAS = "Ver as ordens ignoradas"

ORDEM_IGNORADA_VOLTA = _pacote08.ORDEM_IGNORADA_VOLTA


MAPEAR_UMA_A_UMA = "Mapear entrada a entrada"


RENOMEAR_DICA = _pacote08.RENOMEAR_DICA


SO_ESTE_DICA = ("Escolhe só este controle: a luz, os gatilhos e a vibração "
                "passam a mirar nele. Outro clique volta a todos.")


_CORES_NO_DESENHO = re.compile(
    r'\n?[ \t]*<defs id="[^"]*cores-do-dualsense">.*?</defs>', re.S)

_ABRE_O_DESENHO = '<svg data-colorway="'


def _a_tabela_dos_28() -> str:
    achado = _CORES_NO_DESENHO.search(DS)
    if not achado:
        raise SystemExit(
            "ERRO em 08-conexoes: o `<defs id=\"cores-do-dualsense\">` sumiu do "
            "`ds_limpo.svg` — sem ele o desenho não tem como virar outro modelo, "
            "e o alvo de atributo escreveria um colorway que nada casa.")
    return achado.group(0).strip()


TABELA_DAS_CORES = (
    '  <svg width="0" height="0" aria-hidden="true" focusable="false"\n'
    '       style="position:absolute;width:0;height:0;overflow:hidden">\n'
    f'  {_a_tabela_dos_28()}\n'
    '  </svg>')


def desenho_do_controle(c, luz):
    x = svg(c["pref"], c["cor"], classes="ds-svg ds-mini", luz=luz, lampadas=False)
    if _ABRE_O_DESENHO not in x:
        raise SystemExit(
            f"ERRO em 08-conexoes: o desenho do {c['pref']} não abre com "
            f"`{_ABRE_O_DESENHO}` — sem essa âncora o endereço da cor cairia no "
            "lugar errado, que é pior que não existir.")
    x = x.replace(_ABRE_O_DESENHO,
                  '<svg data-campo="desenho" data-hef-alvo="atributo" '
                  'data-hef-atributo="data-colorway" data-colorway="', 1)
    limpo, quantas = _CORES_NO_DESENHO.subn("", x)
    if quantas != 1:
        raise SystemExit(
            f"ERRO em 08-conexoes: o desenho do {c['pref']} trouxe {quantas} "
            f"tabelas de cor onde devia trazer uma — o `<defs>` das cores mudou "
            f"de forma, e a podada ficaria na página vencendo a dos 28.")
    return limpo


def nome_do_lugar_vazio(c):
    return (f'<b>P{c["jogador"]}</b><span class="sep">{_pacote_base.PONTO_DO_ROTULO}</span>'
            f'{_pacote_base.SEM_NINGUEM_AQUI}')


DONO_DICA = ("Escreva o nome de quem joga com este controle. O nome fica no controle: "
             "vale em qualquer entrada e adaptador. Apague para voltar a «P N».")

DICAS_DA_CENA = _dicas_da_cena()


def _selos_da_cena(c):
    return _pacote08.html_dos_selos([
        (c["via"], True, _pacote08.fala_da_via(c["via"])),
        _pacote08.selo_da_bateria(DA_CONTROLES[c["pref"]]["bat"]),
        ("Mic", c["pref"] == "p1", "Microfone: " + ("chega ao computador" if c["pref"] == "p1"
                                                    else "desligado por escolha")),
        ("Som", True, f"{_pacote08.TITULO_DO_SOM}: ligado"),
        (_pacote08.TITULO_DO_VISTO, True, f"{_pacote08.TITULO_DO_VISTO}: DualSense"),
    ])


def linha_do_controle(c):
    conectado = c.get("conectado", True)

    def vale(cheio, vazio=TRAVESSAO):
        return cheio if conectado else vazio

    no_radio = e_radio(c)
    luz = "#%02x%02x%02x" % player_slot_color(c["jogador"])
    tinta = ("" if (no_radio or not conectado)
             else f' style="color:{cor_da_zona(c["cor"])}"')
    barra = f'<i class="gc-cor" data-campo="plastico" data-hef-alvo="cor"{tinta}></i>'
    marca = "" if conectado else ' off'
    diz = "" if conectado else ' data-conectado="nao"'

    dica_linha = SO_ESTE_DICA if conectado else "Nenhum controle neste lugar."
    return f'''          <div class="gc-item gc-{c["pref"]}{marca}" data-controle="{c["pref"]}"{diz}>
            {barra}
            <div class="gc-cabeca">
              <label class="gc-abre" for="gc-{c["pref"]}" data-gesto="alvo" data-dica="{dica_linha}">
                {desenho_do_controle(c, luz)}
              </label>
              <div class="gc-quem">
                <label class="gc-num" for="gc-{c["pref"]}" data-gesto="alvo" data-dica="{dica_linha}"><span data-campo="numero" data-hef-alvo="html">P{c["jogador"]}</span></label>
                <span class="gc-nome" data-campo="nome" data-hef-alvo="html">{vale(_selos_da_cena(c), nome_do_lugar_vazio(c))}</span>
              </div>
            </div>
            <div class="gc-pe">
              <input class="gc-dono" type="text" data-gesto="dono-renomear" data-campo="dono" data-hef-alvo="valor"
                     value="" placeholder="Nome" maxlength="24" spellcheck="false"
                     aria-label="Nome de quem joga com este controle" data-dica="{DONO_DICA}">
              <a class="btn gc-diag" href="#diagnostico" data-gesto="diagnostico" data-v="{c.get("uniq", "")}" data-dica="Procura e corrige os problemas deste controle">{_pacote08.ICONES_DO_SELO["Diagnóstico"]}<span>Diagnóstico</span></a>
            </div>
          </div>'''


JOGADORES_NO_CABO = " e o ".join(f"Player {c['jogador']}" for c in NO_CABO)


def _plural(n, um, muitos):
    return um if n == 1 else muitos


ALTURA = 828
VISIVEL = 542
Q_GESTAO, Q_EXAME, Q_RADIO = 219, 204, 343
DESEMPENHO = 145
INVENTARIO = 130
TODOS = 339
H_ESCOLHA = int(re.search(r"--h-escolha:(\d+)px",
                          (pathlib.Path(__file__).resolve().parent / "topo.html").read_text()).group(1))


MAPA = _constantes(
    R / "src/hefesto_dualsense4unix/interface/logica_do_mapa.py",
    {"EXPLICACAO", "ROTULO_APARELHOS", "ROTULO_TIRAR", "ROTULO_EXTENSAO",
     "ROTULO_NOVA_ENTRADA", "ROTULO_NOVA_FACE", "ROTULO_FECHAR", "ROTULO_VAZIA",
     "ROTULO_POR_EXTENSAO", "NOME_DA_FACE_EM_BRANCO", "ESPERA_O_APLICAR",
     "GRAVA_NO_CLIQUE", "CONFISSAO_ABERTURA", "CONFISSAO", "_COLUNAS"})

CALIB = _constantes(
    R / "src/hefesto_dualsense4unix/interface/calibracao_das_entradas.py",
    {"PERGUNTA_SENTADA", "SEM_SAIR_DA_CADEIRA", "ROTULO_JA_CHEGA",
     "ROTULO_NAO_SEI", "ROTULO_NAO_ALCANCO", "FIM_DA_FASE_SENTADA",
     "CONVITE_EM_PE", "ROTULO_VOU_MOSTRAR", "ROTULO_DEIXAR_PARA_DEPOIS",
     "CONVITE_DO_ENCAIXE", "PROCURANDO", "SEGUNDOS_ATE_O_NO",
     "SEGUNDOS_ATE_A_VIBRACAO"})

SALA = _constantes(
    R / "src/hefesto_dualsense4unix/app/actions/config/secao_mesa.py",
    {"_PERGUNTA_DA_ALTURA", "_DICA_DA_ALTURA", "_PERGUNTA_DA_VISADA",
     "_DICA_DA_VISADA"})


def _confere_no_produto(caminho, frases):
    fonte = pathlib.Path(caminho).read_text()
    faltam = [f for f in frases if f not in fonte]
    if faltam:
        raise SystemExit(f"ERRO: {pathlib.Path(caminho).name} não diz mais "
                         f"{faltam} — a pop-up copiava essa frase.")


_JULGAR = R / "src/hefesto_dualsense4unix/integrations/arranjo_da_mesa.py"
V_OCUPADA = "Ocupada"
V_SERVE = "Serve"
V_EVITAR = "Vale evitar"
V_MELHOR = "Melhor lugar"
P_TIRAR = "clique para tirar"
P_EXTENSOR = "Com o extensor"
P_SERVE = _motor.FRASE_SEM_ALTURA
P_MELHOR = "na ponta do extensor: a antena mais longe das outras"
_confere_no_produto(_JULGAR, [
    f'"{V_OCUPADA}", f"{{tipo}} — {P_TIRAR}"',
    f'"{P_EXTENSOR}"',
    f'Veredito("serve", "{V_SERVE}", '
    'FRASE_DA_ALTURA.get(altura or "", FRASE_SEM_ALTURA))',
    f'"{V_EVITAR}", colada', f'"{V_MELHOR}"', f'"{P_MELHOR}"',
])

DICA_DO_MAPEAR = "Clique no aparelho, depois na entrada em que ele está"
DICA_DO_MAPEAR_PORTAS = "Use o mesmo DualSense em todas as entradas"


CENSO = [
    ("Aparelho de entrada", "1-2", "1"),
    ("Mouse",               "1-3", "7"),
    ("Aparelho de entrada", "1-5", "2"),
    ("Bluetooth",           "3-3", "3"),
    ("Teclado",             "3-4", "4"),
    ("Câmera",              "3-5", None),
    ("Não identificado",    "4-1", "5"),
]

ESCOLHIDO = "3-3"

FACES = [
    ("Frente do gabinete", ["1", "2"]),
    ("Traseira", ["3", "4", "5", "6", "7", "8", "9", "10"]),
]

EXTENSAO = {"10": "10a"}

ONDE_ESTA = {no: em for _, no, em in CENSO if em}
QUEM_ESTA = {em: (esp, no) for esp, no, em in CENSO if em}


def _irmas():
    par = {}
    for _, numeros in FACES:
        for i in range(0, len(numeros) - 1, 2):
            par[numeros[i]] = numeros[i + 1]
            par[numeros[i + 1]] = numeros[i]
    return par


PARES = _irmas()


def veredito(n, esticada=False):
    if n in QUEM_ESTA:
        return "cheia", V_OCUPADA, f"{QUEM_ESTA[n][0]} — {P_TIRAR}"
    if n in EXTENSAO:
        return "cheia", V_OCUPADA, P_EXTENSOR
    vizinho = QUEM_ESTA.get(PARES.get(n, ""))
    if vizinho and vizinho[0] in ("Bluetooth", "Teclado", "Mouse"):
        return "evite", V_EVITAR, _motor.frase_da_colada(vizinho[0], na_frase(PARES[n]))
    if esticada:
        return "melhor", V_MELHOR, P_MELHOR
    return "serve", V_SERVE, P_SERVE


LACUNAS = ["LACUNA_POSICAO", "LACUNA_VELOCIDADE", "LACUNA_ESPECIE"]


_POR_EXTENSO = _pacote08.PALAVRA_DA_CONTA
if len(LACUNAS) not in _POR_EXTENSO:
    raise SystemExit(f"ERRO: a cena tem {len(LACUNAS)} lacunas e esta tela só "
                     f"sabe dizer {sorted(_POR_EXTENSO)} por extenso.")

CONFISSAO_NA_TELA = (
    f'<div class="mm-conf-linha" data-campo="confissao-nada" '
    f'data-hef-alvo="classe" data-hef-classe="sumido" data-hef-quando="sim">'
    f'<span>{_pacote08.ROTULO_DA_CONTA} '
    f'<b data-campo="confissao-conta">{_POR_EXTENSO[len(LACUNAS)]}</b>.'
    f'</span></div>')

from hefesto_dualsense4unix.interface.logica_do_mapa import DICA_JA_COLOCADO  # noqa: E402
from hefesto_dualsense4unix.utils.rotulo_da_entrada import MAXIMO_DO_NOME_DA_ENTRADA, com_artigo, na_frase  # noqa: E402

_MAPA_PY = R / "src/hefesto_dualsense4unix/interface/logica_do_mapa.py"
_confere_no_produto(_MAPA_PY, [
    "Você já colocou este aparelho {onde}.",
])


def ap_botao(esp, no, em):
    dica = DICA_JA_COLOCADO.format(onde=com_artigo(na_frase(em), em=True)) if em else ""
    titulo = f' data-dica="{dica}"' if dica else ""
    return (f'<button class="mm-ap{" on" if no == ESCOLHIDO else ""}" '
            f'data-gesto="escolher-aparelho"{titulo}>{esp}'
            f'<span class="pt">·</span><code>{no}</code></button>')


def quadrado(n, esticada=False):
    estado, texto, porque = veredito(n, esticada)
    dentro = QUEM_ESTA.get(n)
    corpo = dentro[0] if dentro else MAPA["ROTULO_VAZIA"]
    linhas = [f'<span class="mm-n">{n}</span>',
              f'<span class="mm-c{"" if dentro else " mm-vazia"}">{corpo}</span>']
    if esticada:
        linhas.append(f'<span class="mm-ext">{MAPA["ROTULO_POR_EXTENSAO"]}</span>')
    linhas.append(f'<span class="mm-v">{texto}</span>')
    return (f'<button class="mm-sq" data-v="{estado}" data-gesto="escolher-entrada" '
            f'data-dica="{porque}">'
            + "".join(linhas) + "</button>")


def celula(n):
    return '<div class="mm-cel">' + quadrado(n) + "</div>"


MAPA_DESENHADO = _aba_conexoes.html_do_mapa(
    [{"nome": nome, "portas": numeros} for nome, numeros in FACES],
    quem_esta=QUEM_ESTA,
    extensoes=EXTENSAO,
    veredito_de=veredito,
    rotulos={"vazia": MAPA["ROTULO_VAZIA"],
             "por_extensao": MAPA["ROTULO_POR_EXTENSAO"],
             "nova_entrada": MAPA["ROTULO_NOVA_ENTRADA"]},
    dicas={"nova_entrada": _aba_conexoes.DICA_NOVA_ENTRADA},
    pergunta={"aberta": True, "entradas": [n for _nome, ns in FACES for n in ns]})


RESPOSTAS_DA_ALTURA = (("acima", "Sim"), ("abaixo", "Não"), ("", "Não sei"))
RESPOSTAS_DA_VISADA = (("com_gente", "Sim"), ("livre", "Não"), ("", "Não sei"))


def pergunta_da_sala(texto, dica, respostas, marcada, gesto):
    botoes = "".join(
        f'<button class="{"on" if nome == marcada else ""}" '
        f'data-gesto="{gesto}" data-modo="{ident}" '
        f'data-campo="{gesto}" data-hef-alvo="classe" '
        f'data-hef-quando="{ident or _pacote08._ID_NAO_SEI}">{nome}</button>'
        for ident, nome in respostas)
    return f'''              <div class="mm-perg">
                <span class="mm-q" data-dica="{dica}">{texto}</span>
                <div class="seg">{botoes}</div>
              </div>'''


TELA_MAPEAR = f'''
<div class="tela-nova" id="mapear-entradas">
  <div class="tn-cx">
    <div class="tn-topo">
      <span class="tn-tit" data-dica="{DICA_DO_MAPEAR}">{MAPEAR_ENTRADAS}</span>
      <a class="tn-x" href="#" data-dica="Fechar">×</a>
    </div>
    <div class="tn-corpo">
      <div class="moldura">
        <div class="mm-rot-linha"><span class="mm-rot" data-dica="Tudo o que está ligado ao computador. O que já tem lugar continua na lista: clique nele para mudar de entrada.">{MAPA["ROTULO_APARELHOS"]}</span></div>
        <div class="mm-lista" data-campo="aparelhos" data-hef-alvo="html">
{chr(10).join("          " + ap_botao(*a) for a in CENSO)}
        </div>
        <div class="mm-faces">
{MAPA_DESENHADO}
        </div>

        <div class="mm-sala">
          <div class="mm-rot-linha"><span class="mm-rot" data-dica="Duas coisas que nenhuma leitura do sistema alcança. Não responder não é o mesmo que “Não sei”: “Não sei” é você dizendo que olhou.">O que só você sabe</span></div>
{pergunta_da_sala(SALA["_PERGUNTA_DA_ALTURA"], SALA["_DICA_DA_ALTURA"],
                  RESPOSTAS_DA_ALTURA, "Sim", "sala-altura")}
{pergunta_da_sala(SALA["_PERGUNTA_DA_VISADA"], SALA["_DICA_DA_VISADA"],
                  RESPOSTAS_DA_VISADA, None, "sala-visada")}
        </div>
      </div>
      {CONFISSAO_NA_TELA}

      <div class="acoes mm-acoes">
        <button class="btn apagado" data-gesto="tirar-daqui" data-dica="Acende quando você clica numa entrada que tem aparelho. Ele escreve “sem aparelho” nessa entrada — a entrada continua no desenho, só fica vazia.">{MAPA["ROTULO_TIRAR"]}</button>
        <button class="btn apagado" data-gesto="nova-extensao" data-dica="Acende quando você clica numa entrada cujo número é só dígito. Cria a filha da entrada — a 10 vira 10a, depois 10b. Não há neta.">{MAPA["ROTULO_EXTENSAO"]}</button>
        <span class="mm-nova"><input class="mm-campo" placeholder="{MAPA["NOME_DA_FACE_EM_BRANCO"]}" maxlength="16">
          <button class="btn" data-gesto="nova-face" data-dica="Cria uma face com o nome que você escreveu, sem entrada nenhuma. Sem nome, não cria.">{MAPA["ROTULO_NOVA_FACE"]}</button></span>
      </div>
    </div>
    <div class="tn-rod mm-rod">
      <a class="btn" href="#">{MAPA["ROTULO_FECHAR"]}</a>
    </div>
  </div>
</div>
'''


_DESENHO_DO_RADIO = onde.PUBLICADO / "mapa-do-radio.html"
_DESENHO_DO_RADIO_TXT = _DESENHO_DO_RADIO.read_text(encoding="utf-8")

_CLASSES_RENOMEADAS = {"fatias": "conta-da-vaga", "fatia": "pedaco"}


def _escopo(seletores: str) -> str:
    fora = []
    for sel in seletores.split(","):
        sel = sel.strip()
        if not sel:
            continue
        if sel in (":root", ".quadro"):
            fora.append(".radio")
        elif sel == "*":
            fora.append(".radio, .radio *")
        elif sel.startswith("#"):
            fora.append(".radio #rd-" + sel[1:])
        else:
            fora.append(".radio " + sel)
    return ", ".join(fora)


def _sem_os_tokens_da_casa(miolo: str) -> str:
    casa = {nome: "".join(valor.split()) for nome, valor in _tema.tokens_do_root(TOPO).items()}
    fica = []
    for declaracao in miolo.split(";"):
        nome, _, valor = declaracao.partition(":")
        nome, valor = nome.strip(), " ".join(valor.split())
        if not nome or casa.get(nome) == "".join(valor.split()).lower():
            continue
        fica.append(f"{nome}:{valor}")
    return ";".join(fica)


_LETRA_CINZA = re.compile(r"(?<![\w-])color:\s*var\(--(?:texto-mudo|comment)\)")


def _letra_sem_cinza(declaracoes: str) -> str:
    return _LETRA_CINZA.sub("color: var(--fg)", declaracoes)


def _css_do_radio() -> str:
    corpo = re.search(r"<style>(.*?)</style>", _DESENHO_DO_RADIO_TXT, re.S).group(1)
    corpo = re.sub(r"/\*.*?\*/", "", corpo, flags=re.S).replace("var(--red)", "var(--orange)")
    for velho, novo in _CLASSES_RENOMEADAS.items():
        corpo = re.sub(rf"\.{velho}\b", f".{novo}", corpo)
    nomes = re.findall(r"@keyframes\s+([\w-]+)", corpo)
    for nome in nomes:
        corpo = re.sub(rf"\b{nome}\b", f"rd-{nome}", corpo)
    saida, i = [], 0
    while True:
        abre = corpo.find("{", i)
        if abre < 0:
            break
        cabeca = corpo[i:abre].strip()
        prof, j = 0, abre
        while j < len(corpo):
            if corpo[j] == "{":
                prof += 1
            elif corpo[j] == "}":
                prof -= 1
                if prof == 0:
                    break
            j += 1
        miolo = corpo[abre + 1:j]
        i = j + 1
        if cabeca.startswith("@keyframes"):
            saida.append(f"{cabeca}{{{miolo}}}")
        elif cabeca.startswith("@media"):
            dentro = []
            for sel, decl in re.findall(r"([^{}]+)\{([^{}]*)\}", miolo):
                dentro.append(f"{_escopo(sel)}{{{_letra_sem_cinza(decl.strip())}}}")
            saida.append(f"{cabeca}{{{''.join(dentro)}}}")
        elif cabeca == "body":
            continue
        elif cabeca == ".quadro":
            saida.append(".quadro.radio{position:relative;z-index:0}")
        elif cabeca == ":root":
            saida.append(f"{_escopo(cabeca)}{{{_sem_os_tokens_da_casa(miolo)}}}")
        else:
            saida.append(f"{_escopo(cabeca)}{{{_letra_sem_cinza(' '.join(miolo.split()))}}}")
    return "\n  ".join(saida)


CORES_NA_REGUA = COR_NA_REGUA
CORES_NA_SALA = COR_NA_SALA
_RAIZ_DAS_CORES_DOS_TIPOS = ";".join(
    [f"--c-{tipo}:{cor}" for tipo, cor in CORES_NA_REGUA.items()]
    + [f"--sala-{tipo}:{cor}" for tipo, cor in CORES_NA_SALA.items()] + ["--c-vazio:#1b1c24"])


CSS_DA_SECAO_DO_RADIO = _css_do_radio() + """
  .radio .btn{height:auto;padding-top:7px;padding-bottom:7px}
  .radio .btn.so-icone{padding:7px}
  .radio .painel .escolha{height:auto}
  .radio .painel .escolha.grade-o-que-e{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));
                                       gap:3px 7px;align-self:stretch}
  .radio .grade-o-que-e .btn{width:100%;min-width:0;justify-content:flex-start;gap:8px;
                             padding-top:5px;padding-bottom:5px;white-space:nowrap}
  .radio .painel[data-largo]{width:max-content;max-width:100%}
  .radio .painel[data-largo] .escolha.grade-o-que-e{grid-template-columns:repeat(4,minmax(0,1fr))}
  .radio .porta{margin-left:0;line-height:normal;font-size:inherit;text-decoration:none;
                white-space:normal}
  .radio .porta:hover{text-decoration:none}
  .radio .marca{color:inherit}
  .radio .quadro-topo.cab{margin-bottom:0}
  .radio .quadro-topo.cab .conta{margin-left:4px}
  .radio .lugar:not(.aberto) > .aparelhos{display:none}
  .radio .sala-vazia{color:var(--fg);font-size:var(--letra-2);padding:10px 4px}
  .radio .moldes{display:none}
  .radio .btn.apagado{cursor:not-allowed}
  .radio .conectar{display:flex;flex-direction:column;gap:11px;min-height:0}
  .radio .painel[data-tipo="conectar"]{width:420px;transform:translateX(100%);
    transition:opacity var(--ease) 220ms,transform var(--ease) 220ms,visibility 0s linear 220ms}
  .radio .painel[data-tipo="conectar"].aberto{transform:none;transition-delay:0s,0s,0s}
  .radio .painel[data-tipo="conectar"]{padding-top:0}
  .radio .painel[data-tipo="conectar"] .painel-cab{position:sticky;top:0;z-index:1;
    padding-top:15px;background:var(--panel)}
  #rd-secao:has(#rd-painel[data-tipo="conectar"].aberto) > .quadro-corpo{padding-right:435px;
    min-height:300px;box-sizing:border-box}
  #rd-secao:has(#rd-painel[data-tipo="conectar"].aberto) .lugar-topo > .lotacao{display:none}
  #rd-secao:has(#rd-painel[data-tipo="conectar"].aberto) .lugar-topo .espera{display:none}
  .radio #rd-painel .espera{align-self:flex-start;width:max-content}
  .radio #rd-painel:not(.aberto) .pulso{animation:none}
  .radio .painel-trilho{position:absolute;inset:0;overflow:hidden;pointer-events:none;z-index:2;
    border-radius:9px}
  .radio .painel-trilho > .painel{pointer-events:auto}
  .radio .achados{gap:8px}
  .radio .procura{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
  .radio .procura .cadeado{margin-left:0}
  .radio #rd-painel .procura .espera{align-self:center}
  .radio .painel[data-tipo="conectar"] #rd-painel-corpo{flex:1 1 auto;min-height:0;display:flex;
    flex-direction:column}
  .radio .painel[data-tipo="conectar"] .conectar{flex:1 1 auto;min-height:0}
  .radio .conectar > .botoes-da-procura{flex:0 0 auto;display:flex;align-items:center;align-content:flex-start;flex-wrap:wrap;gap:8px 5px}
  .radio .conectar > .botoes-da-procura > .escolha-lugar{flex-wrap:nowrap;gap:4px}
  .radio .conectar > .botoes-da-procura > .procura{flex-wrap:nowrap;gap:5px}
  .radio .conectar > .botoes-da-procura .op{padding-left:5px;padding-right:5px}
  .radio .conectar .escolha-lugar .op.usb3{border-style:dashed;border-color:var(--orange);
                     color:var(--orange);display:inline-flex;align-items:center;gap:4px;
                     white-space:nowrap}
  .radio .conectar .escolha-lugar .op.usb3 svg.i{width:12px;height:12px;flex:none}
  .radio .conectar > .botoes-da-procura .cadeado{padding:0 6px;gap:5px}
  .radio .conectar > .botoes-da-procura .espera{padding-left:5px;padding-right:5px;gap:4px}
  .radio .painel[data-tipo="conectar"] .achados{flex:1 1 auto;min-height:0;overflow-y:auto;
    padding-right:4px}
  .radio .painel[data-tipo="conectar"] .grupo-rot{position:sticky;top:0;z-index:1;margin-top:0;
    padding:2px 0 4px;background:var(--panel)}
  .radio .painel[data-tipo="conectar"] .achados::-webkit-scrollbar{width:6px}
  .radio .painel[data-tipo="conectar"] .achados::-webkit-scrollbar-track{background:transparent}
  .radio .painel[data-tipo="conectar"] .achados::-webkit-scrollbar-thumb{
    background:var(--border-forte);border-radius:3px}
  .radio .grupo{display:flex;flex-direction:column;gap:6px}
  .radio .grupo-rot{font-size:var(--letra-1);font-weight:600;display:flex;align-items:center;gap:6px;
    margin-top:2px;color:var(--cor-do-grupo)}
  .radio .grupo-rot i{font-style:normal;font-weight:500;color:var(--texto-mudo)}
  .radio [data-grupo="controles"]{--cor-do-grupo:var(--purple)}
  .radio [data-grupo="som"]{--cor-do-grupo:var(--cyan)}
  .radio [data-grupo="entrada"]{--cor-do-grupo:var(--green)}
  .radio [data-grupo="outros"]{--cor-do-grupo:var(--orange)}
  .radio .achado{gap:10px;padding:7px 9px}
  .radio .achado .tile{flex:0 0 34px;width:34px;height:34px;border-radius:8px;display:grid;
    place-items:center;color:var(--cor-do-grupo);
    background:color-mix(in srgb,var(--cor-do-grupo) 13%,transparent);
    border:1px solid color-mix(in srgb,var(--cor-do-grupo) 38%,transparent)}
  .radio .achado .tile .ico{width:20px;height:20px;font-size:var(--letra-4);color:inherit;fill:none;
    stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}
  .radio .achado .tile .ds{width:26px;height:18px;color:inherit}
  .radio .achado .quem{flex:1 1 auto;min-width:0;display:flex;flex-direction:column;
    line-height:15px}
  .radio .achado .nome{font-weight:600;color:var(--fg);padding:0;white-space:nowrap;overflow:hidden;
    text-overflow:ellipsis}
  .radio .achado .tipo{font-size:var(--letra-1);color:var(--texto-mudo)}
  .radio .achado .sinal{display:inline-flex;align-items:flex-end;gap:2px;height:13px;
    flex:0 0 auto}
  .radio .achado .sinal i{width:3px;border-radius:1px;background:var(--border-forte)}
  .radio .achado .sinal i:nth-child(1){height:4px}
  .radio .achado .sinal i:nth-child(2){height:7px}
  .radio .achado .sinal i:nth-child(3){height:10px}
  .radio .achado .sinal i:nth-child(4){height:13px}
  .radio .achado .sinal i.on{background:var(--green)}
  .radio .achado .btn{flex:0 0 auto;min-width:74px;justify-content:center}
  @media (prefers-reduced-motion:reduce){
    .radio .painel[data-tipo="conectar"]{transform:none;transition:none}
  }
  .radio .soltar.apagado,.radio .lampada.apagado{cursor:not-allowed}
  .radio .linha{grid-template-columns:36px minmax(13ch,30ch) 1fr 6ch 22px;min-height:0;height:30px;
                padding-top:0;padding-bottom:0}
  .radio .aparelhos{gap:6px;padding-top:6px;padding-bottom:8px}
  .radio .aparelhos .linha > svg{height:20px;width:auto}
  .radio .aparelhos .linha .vaga,.radio .aparelhos .linha .parte{min-height:0;height:22px}
  .radio .linha .features{display:flex;align-items:center;gap:10px}
  .radio .linha .features .ar-selo{flex:none}
  .radio .aparelhos .faixa-do-aparelho:not(:has(.hz)){width:auto !important}
  .radio .aparelhos .faixa-do-aparelho:not(:has(.hz)) .vaga{flex:0 0 auto !important;padding:0 14px}
  .radio span.vaga,.radio span.selo-zero{cursor:help}
  .radio span.vaga[data-ligada],.radio span.selo-zero[data-ligada]{border-style:solid}
  .radio span.vaga[data-ligada]{background:var(--panel)}
  .radio span.vaga.som[data-ligada]{border-color:var(--c-som);color:var(--c-som)}
  .radio span.vaga.haptica[data-ligada]{border-color:var(--c-haptica);color:var(--c-haptica)}
  .radio span.selo-zero[data-ligada]{border-color:var(--yellow);color:var(--yellow)}
  .radio .ponte .falta{flex:2 1 0;min-width:0;align-self:center;font-size:var(--letra-2);cursor:help;
                       color:var(--texto-suave);white-space:nowrap;overflow:hidden;
                       text-overflow:ellipsis;text-align:center}
  .radio div.opcoes-da-falta{display:flex;flex-direction:column;gap:6px;margin-top:10px}
  .radio .opcao-da-falta{display:flex;align-items:center;gap:10px}
  .radio .opcao-da-falta .letra{flex:none;width:2ch;color:var(--texto-suave)}
  .radio .opcao-da-falta .linha{flex:1 1 0;min-width:0}
  .radio span.vaga.vaga:not([data-ligada]):not(.fixa):hover{border-color:var(--linha);
                                                          color:var(--fg)}
  .radio .lugar{padding-top:0;padding-bottom:0;min-height:0}
  .radio .lugar-topo{min-height:28px}
  .radio .lugar-nome,.radio .abre-lugar{height:22px;min-height:0;padding-top:0;padding-bottom:0}
  .radio .abre-lugar:disabled{opacity:.35;cursor:default}
  #gc-secao > .quadro-topo{gap:14px;min-height:30px;padding-top:6px;padding-bottom:4px}
  #gc-secao > .quadro-topo > .quadro-titulo{flex:none}
  .dicas-da-conexao{flex:1 1 auto;min-width:0}
  #rd-secao > .quadro-topo{padding-top:6px;padding-bottom:6px}
  #rd-secao > .quadro-topo > .direita{margin-left:auto}
  .rd-abas{display:flex;gap:2px;margin-left:10px}
  .rd-aba{display:inline-flex;align-items:center;gap:6px;height:30px;padding:0 12px;border:0;
          border-bottom:2px solid transparent;background:none;color:var(--texto-mudo);font:inherit;
          font-size:var(--letra-2);font-weight:600;white-space:nowrap;cursor:pointer}
  .rd-aba:hover,.rd-aba[aria-selected="true"]{color:var(--fg)}
  .rd-aba[aria-selected="true"]{border-bottom-color:var(--pink)}
  .rd-aba:focus-visible{outline:2px solid var(--purple);outline-offset:-2px;border-radius:6px}
  .rd-quantos{color:var(--texto-mudo);font-weight:500}
  #rd-secao[data-aba="adaptadores"] .espectro,
  #rd-secao:not([data-aba="adaptadores"]) .sala{display:none}
  #rd-secao .quadro-corpo{padding-top:0;padding-bottom:8px}
  #rd-secao .espectro{margin-bottom:6px}
  .miolo{padding-bottom:8px;row-gap:8px}
  .radio .linha .quem{display:flex;align-items:center;min-width:0;overflow:hidden;white-space:nowrap}
  .radio .linha .quem .nome{flex:0 1 auto;min-width:4ch}
  .radio .lugar-topo[draggable="true"],.radio .lugar-topo[draggable="true"] .espera.busca{cursor:grab}
  input:is(.gc-dono,.nome)[data-dica]{cursor:text}
  .radio .lugar.arrastando{opacity:.45}
  .radio .linha .menu-da-linha{width:24px;height:24px;padding:0;display:inline-flex;
                          align-items:center;justify-content:center;border-radius:50%;
                          border:1px solid transparent;background:transparent;cursor:pointer;
                          color:var(--orange);font-size:var(--letra-3)}
  .radio .linha .menu-da-linha .i{stroke-width:2.4}
  .radio .linha .menu-da-linha:hover{background:rgba(255,184,108,.12);
                          border-color:rgba(255,184,108,.45)}
  .radio .linha .menu-da-linha:focus-visible{outline:2px solid var(--purple);outline-offset:2px}
  .radio .linha .nome-fixo{font-size:var(--letra-2);color:var(--texto-suave);overflow:hidden;
                           text-overflow:ellipsis}
  .radio .linha .features .desligado{color:var(--fg);font-size:var(--letra-1)}
  .radio .linha .btn.tentar{height:22px;min-height:0;padding:0 12px;display:inline-flex;align-items:center;
                            font-size:var(--letra-1);border-color:var(--green);color:var(--green)}
  .radio .linha.nao-conectou .features,.radio .linha.desligado .features{display:flex;
                            align-items:center}
  .radio .linha.nao-conectou,.radio .linha.desligado{cursor:default}
  .radio .linha.desligado .ds{opacity:.55}
  .radio .linha.desligado.no-cabo .ds{opacity:1}
  .radio .lugar.nao-conectou{border-color:var(--orange)}
  .radio button.rotulo{background:transparent;color:var(--texto-suave);line-height:1.3;
                       border:1px solid transparent;border-radius:6px;cursor:pointer;
                       font:inherit;text-align:left}
  .radio button.rotulo:hover{border-color:var(--purple);color:var(--fg)}
  .radio button.rotulo:focus-visible{outline:2px solid var(--purple);outline-offset:1px}
  .radio .espectro{--vazio:var(--c-vazio)}
  .radio .ar{display:flex;flex-direction:column;gap:7px}
  .radio .ar-grupo{display:flex;align-items:center;gap:8px;font-size:var(--letra-1);
                   color:var(--fg);margin-top:6px}
  .radio .ar-do{border-left:2px solid var(--cor-do-grupo,var(--border-forte));
                padding-left:8px;margin-left:2px}
  .radio .ar-bloco:first-child > .ar-grupo{margin-top:0;padding-top:0;border-top:0}
  .radio .ar-grupo b{font-weight:600;color:var(--cor-do-grupo,var(--fg))}
  .radio .ar-grupo .glifo-do-grupo{color:var(--cor-do-grupo,var(--texto-suave));font-size:var(--letra-3)}
  .radio .ar-linha{display:grid;align-items:center;column-gap:12px;
                   grid-template-columns:30px minmax(0,1fr) 12px}
  .radio .ar-do{display:flex;flex-direction:column;gap:7px}
  .radio .ar-duas{display:grid;grid-auto-flow:column;grid-template-columns:1fr 1fr;
                  column-gap:32px;row-gap:7px}
  .radio .ar-linha{transition:opacity .15s;border-radius:6px}
  .radio .ar-linha:focus-visible{outline:2px solid var(--purple);outline-offset:2px}
  .radio .pistas[data-foco] .ar-linha{opacity:.28}
  .radio .pistas[data-foco] .ar-linha.acesa{opacity:1}
  .radio .ar-rot{display:flex;align-items:center;justify-content:center;width:30px;height:22px}
  .radio .ar-rot svg{flex:none;color:var(--cor);width:20px;height:20px}
  .radio .ar-rot svg.ds{width:28px;height:19px}
  .radio .ar-rot button.rotulo{display:flex;align-items:center;justify-content:center;
                               padding:0;width:30px;height:22px}
  .radio .ar-faixa{display:grid;grid-template-columns:repeat(79,minmax(0,1fr));gap:1px;
                   height:14px;min-width:0}
  .radio .ar-faixa i{display:block;position:relative;background:var(--vazio);
                     border-radius:1px}
  .radio .ar-faixa i.b{background:var(--cor)}
  .radio .ar-faixa u{position:absolute;left:0;right:0;bottom:0;height:4px;
                     background:var(--m);text-decoration:none}
  .radio .ar-linha[data-usb3] .ar-faixa i.b::after{content:"";position:absolute;left:0;right:0;
                     bottom:0;height:var(--perda);background:var(--orange);border-radius:0 0 1px 1px}
  .radio .ar-faixa i.n{background:repeating-linear-gradient(135deg,var(--cor) 0 1px,
                       var(--vazio) 1px 4px)}
  .radio .ar-faixa i.n.a{box-shadow:inset 0 3px 0 var(--cor)}
  .radio .ar-faixa.sem{display:flex;align-items:center;font-size:var(--letra-1);color:var(--fg);
                       background:repeating-linear-gradient(90deg,var(--vazio) 0 9px,transparent 9px 11px)}
  .radio button.ar-faixa.descobrir{justify-content:center;height:18px;padding:0;cursor:pointer;
                       background:transparent;
                       font:inherit;font-size:var(--letra-1);color:var(--texto-suave);
                       border:1px dashed var(--comment);border-radius:5px}
  .radio button.ar-faixa.descobrir span{background:var(--panel);padding:0 8px;border-radius:4px}
  .radio button.ar-faixa.descobrir:hover,.radio button.ar-faixa.descobrir:focus-visible{
                       border-color:var(--green);color:var(--green);outline:none}
  .radio .pistas{position:relative}
  .radio svg.ar-liga{position:absolute;left:0;top:0;z-index:2;pointer-events:none;overflow:visible}
  .radio .ar-liga polygon{fill:var(--cor);fill-opacity:.26;stroke:var(--cor);stroke-opacity:.7;
                          stroke-width:1;transform-box:fill-box}
  .radio .ar-balao{position:absolute;z-index:3;pointer-events:none;white-space:nowrap;
                   transform:translate(-50%,-50%);padding:3px 9px;border-radius:6px;
                   font-size:var(--letra-1);font-weight:600;color:var(--fg);background:var(--app-bg);
                   border:1px solid var(--cor)}
  .radio .pistas:has([aria-describedby~="hef-dica"]) .ar-balao{visibility:hidden}
  .radio .ar-linha.acesa .ar-faixa i.p.tirado u{height:100%}
  @media (prefers-reduced-motion:no-preference){
    .radio .ar-liga polygon{animation:ar-desce .22s cubic-bezier(.22,.61,.36,1) backwards}
    .radio .ar-balao{animation:ar-surge .18s ease-out .08s backwards}
    .radio .painel[data-tipo="menu"].aberto{animation:ar-balao-abre .18s cubic-bezier(.22,.61,.36,1)}
    @keyframes ar-balao-abre{from{opacity:0;transform:translateY(-4px) scale(.98)}}
    .radio .ar-linha[data-respira] .ar-faixa{animation:ar-respira 1.8s steps(8) infinite alternate}
    @keyframes ar-desce{from{transform:scaleY(0);opacity:0}}
    @keyframes ar-surge{from{opacity:0}}
    @keyframes ar-respira{to{opacity:calc(1 - var(--respira,0))}}
  }
  .radio .ar-estado{display:flex;align-items:center;justify-content:center;width:12px}
  .radio .ar-selo{display:inline-block;box-sizing:border-box;width:10px;height:10px;padding:0;
                  border-radius:50%;border:0;background:var(--orange);box-shadow:0 0 0 3px rgba(255,184,108,.2)}
  .radio .ar-selo.sofrendo{background:var(--orange);box-shadow:0 0 0 3px rgba(255,184,108,.2)}
  .radio .ar-selo.boa{background:var(--green);box-shadow:none}
  .radio .ar-selo.sem{background:transparent;box-shadow:none;border:2px solid var(--comment)}
  .radio .ar-selo.sinal{background:var(--cor,var(--texto-suave));box-shadow:none}
  .cd-pulso,.radio .ar-pulso{display:inline-block;position:relative;width:10px;height:10px;
             border-radius:50%;background:var(--green)}
  .cd-pulso::after,.radio .ar-pulso::after{content:"";position:absolute;inset:0;border-radius:50%;
             background:var(--green);opacity:0;pointer-events:none}
  .radio .ar-pulso{margin-left:7px;vertical-align:middle}
  @media (prefers-reduced-motion:no-preference){
    .cd-pulso::after,.radio .ar-pulso::after{animation:pulso-pede 1.4s steps(16) infinite}
    @keyframes pulso-pede{0%{transform:scale(1);opacity:.55}
                          70%,100%{transform:scale(2.6);opacity:0}}
  }
  .radio .ar-linha[data-respira="1"]{--respira:.07}
  .radio .ar-linha[data-respira="2"]{--respira:.13}
  .radio .ar-linha[data-respira="3"]{--respira:.19}
  .radio .ar-linha[data-respira="4"]{--respira:.25}
  .tela-nova.df-janela:has(> .df-cx[data-passo]:not([data-passo=""])){display:flex}
  html .tela-nova.df-janela#descobrir-a-faixa:has(> .df-cx[data-passo]:not([data-passo=""])){
    opacity:1;pointer-events:auto}
  .df-cx{width:560px}
  .df-quem{font-size:var(--letra-2);color:var(--texto-suave);min-width:0;overflow:hidden;
           text-overflow:ellipsis;white-space:nowrap}
  .df-trilha{display:grid;gap:6px;padding:12px 18px 0;flex:none;font-size:var(--letra-1);
             grid-template-columns:repeat(auto-fit,minmax(clamp(20%,(1em - 12.2px)*9999,40%),1fr))}
  .df-passo{display:flex;align-items:center;gap:7px;height:30px;padding:0 10px;min-width:0;
            border-radius:7px;border:1px solid var(--border-sutil);color:var(--texto-suave);
            white-space:nowrap}
  .df-passo .n{width:18px;height:18px;border-radius:50%;border:1px solid currentColor;flex:none;
               display:flex;align-items:center;justify-content:center;font-size:var(--letra-1);
               font-style:normal}
  .df-cx[data-passo="tire"] .df-passo[data-passo="tire"],
  .df-cx[data-passo="medindo-sem"] .df-passo[data-passo="medindo-sem"],
  .df-cx[data-passo="ponha"] .df-passo[data-passo="ponha"],
  .df-cx[data-passo="medindo-com"] .df-passo[data-passo="medindo-com"]{
    border-color:var(--purple);background:var(--sel-bg);color:var(--fg);font-weight:600}
  .df-cx:is([data-passo="medindo-sem"],[data-passo="ponha"],[data-passo="medindo-com"],[data-passo="achou"]) .df-passo[data-passo="tire"],
  .df-cx:is([data-passo="ponha"],[data-passo="medindo-com"],[data-passo="achou"]) .df-passo[data-passo="medindo-sem"],
  .df-cx:is([data-passo="medindo-com"],[data-passo="achou"]) .df-passo[data-passo="ponha"],
  .df-cx[data-passo="achou"] .df-passo[data-passo="medindo-com"]{color:var(--green)}
  .df-corpo{flex-direction:row;align-items:center;gap:20px;min-height:150px;padding-top:16px}
  .df-cena{position:relative;flex:0 0 170px;height:112px;display:flex;align-items:center;
           justify-content:center;border:1px solid var(--border-sutil);border-radius:9px;
           background:var(--app-bg)}
  .df-gesto{width:150px;height:100px;fill:none;stroke:var(--texto-suave);stroke-width:2;
            stroke-linecap:round;stroke-linejoin:round}
  .df-gesto .df-furo{stroke:var(--comment)}
  .df-gesto .df-receptor{stroke:var(--cyan);transition:transform .25s cubic-bezier(.22,.61,.36,1)}
  .df-gesto .df-seta{stroke:var(--purple);transition:transform .2s ease-out,opacity .2s}
  .df-cx:is([data-passo="tire"],[data-passo="medindo-sem"]) .df-receptor{transform:translateX(15%)}
  .df-cx:is([data-passo="ponha"],[data-passo="medindo-com"],[data-passo="achou"],[data-passo="nada"]) .df-receptor{transform:translateX(-18.3333%)}
  .df-cx[data-passo="ponha"] .df-seta{transform:translateX(141.6667%) scaleX(-1)}
  .df-cx:not([data-passo="tire"],[data-passo="ponha"]) .df-seta{opacity:0}
  .df-giro{position:absolute;right:8px;top:8px;width:30px;height:30px;opacity:0;
           background:var(--giro) center/contain no-repeat}
  .df-cx:is([data-passo="medindo-sem"],[data-passo="medindo-com"]) .df-giro{opacity:1}
  .df-falas{flex:1;min-width:0;display:flex;flex-direction:column;gap:8px}
  .df-fala{display:none;flex-direction:column;gap:6px}
  .df-cx[data-passo="tire"] .df-fala[data-passo="tire"],
  .df-cx[data-passo="medindo-sem"] .df-fala[data-passo="medindo-sem"],
  .df-cx[data-passo="ponha"] .df-fala[data-passo="ponha"],
  .df-cx[data-passo="medindo-com"] .df-fala[data-passo="medindo-com"],
  .df-cx[data-passo="achou"] .df-fala[data-passo="achou"],
  .df-cx[data-passo="nada"] .df-fala[data-passo="nada"]{display:flex}
  .df-cx[data-passo="ponha"]:has(> .df-espera[data-longa="sim"]) .df-fala[data-passo="ponha"]{display:none}
  .df-cx[data-passo="ponha"]:has(> .df-espera[data-longa="sim"]) .df-fala[data-passo="espera-longa"]{display:flex}
  .df-cx[data-passo="nada"]:has(> .df-causa:not([data-causa=""])) .df-fala[data-passo="nada"]{display:none}
  .df-diz{margin:0;font-size:var(--letra-4);font-weight:600;color:var(--fg);line-height:1.3}
  .df-sub{margin:0;font-size:var(--letra-2);color:var(--texto-suave);line-height:1.5}
  .df-fim{--vazio:var(--c-vazio);display:flex;flex-direction:column;gap:7px}
  .df-fim:empty{display:none}
  .df-fim .ar-faixa{display:grid;grid-template-columns:repeat(79,minmax(0,1fr));gap:1px;height:14px}
  .df-fim .ar-faixa i{display:block;background:var(--vazio);border-radius:1px}
  .df-fim .ar-faixa i.b{background:var(--cor)}
  .df-canais{margin:0;font-size:var(--letra-2);color:var(--fg)}
  .df-cx .df-de-novo,.df-cx .df-pronto{display:none}
  .df-cx[data-passo="nada"] .df-de-novo,.df-cx:is([data-passo="achou"],[data-passo="nada"]) .df-pronto{display:flex}
  .df-cx:is([data-passo="achou"],[data-passo="nada"]) .df-parar{display:none}
  @media (prefers-reduced-motion:no-preference){
    .df-cx:is([data-passo="medindo-sem"],[data-passo="medindo-com"]) .df-giro{
      animation:df-gira 1.2s steps(18) infinite}
    .df-fala{animation:df-chega .2s cubic-bezier(.22,.61,.36,1) backwards}
    .df-fim > *{animation:df-chega .22s cubic-bezier(.22,.61,.36,1) backwards}
    @keyframes df-gira{to{transform:rotate(360deg)}}
    @keyframes df-chega{from{opacity:0;transform:translateY(6px)}}
  }
  .radio .ar-legenda{display:flex;gap:6px;align-items:center}
  .radio .ar-legenda button{display:none;align-items:center;justify-content:center;gap:5px;
                    color:var(--texto-suave);cursor:pointer}
  #rd-secao > .quadro-topo .direita :is(.btn, .ar-legenda button){min-width:106px;padding-left:7px;
    padding-right:7px;white-space:nowrap;justify-content:center}
  .radio .ar-legenda button.a-vista{display:flex}
  .radio .ar-legenda button i{width:10px;height:10px;border-radius:3px;display:inline-block}
  .radio .ar-legenda button[aria-pressed="true"]{border-color:var(--fg);color:var(--fg)}
  .radio .ar-legenda button:focus-visible{outline:2px solid var(--purple);outline-offset:1px}

  .radio .painel:not([data-tipo="conectar"]) .cadeado{display:none}
  .radio .painel .explica{margin:0 0 10px;font-size:var(--letra-2);color:var(--texto-suave);
                          line-height:1.4}
  .radio .painel[data-tipo="menu"]{bottom:auto;width:auto;min-width:200px;max-width:340px;
    border:1px solid var(--border-forte);border-radius:9px;box-shadow:0 10px 28px rgba(0,0,0,.5);
    padding:11px 12px 12px;gap:8px;overflow:visible}
  .radio .painel[data-tipo="menu"] .painel-cab h2{color:var(--fg)}
  .radio .painel[data-tipo="menu"] .escolha{display:grid;grid-auto-flow:column;
    grid-auto-columns:1fr;gap:7px}
  .radio .painel[data-tipo="menu"] .escolha .btn{justify-content:center}
  .radio .painel .btn.apaga{border-color:var(--orange);color:var(--orange)}
  .radio .painel .btn.apaga:hover{background:rgba(255,184,108,.08)}
  .radio .painel .btn.apaga svg{color:var(--orange)}
  .radio .painel[data-solto]:not([data-tipo="menu"]){border:1px solid var(--linha);border-radius:9px}
  .radio .porta svg[class*="cor-"]{color:var(--cor-do-grupo)}
  .radio .cor-cyan{--cor-do-grupo:var(--cyan)}
  .radio .cor-purple{--cor-do-grupo:var(--purple)}
  .radio .cor-pink{--cor-do-grupo:var(--pink)}
  .radio .cor-yellow{--cor-do-grupo:var(--yellow)}
  .radio .cor-orange{--cor-do-grupo:var(--orange)}
  .radio .cor-comment{--cor-do-grupo:var(--comment)}
  .radio .marca.varrendo:not(.aceso){display:none}
  .radio .lugar:not(.buscando) .espera.busca{display:none}
  .radio .lugar.buscando{border-color:rgba(80,250,123,.6)}
  .radio .op[aria-disabled="true"]{cursor:not-allowed;opacity:.5}
  .radio .linha.recusa{animation:rd-recusa 420ms var(--ease) 1}
  @media (prefers-reduced-motion: reduce){.radio .linha.recusa{animation:none}}
  .radio .cadeado{display:inline-flex;align-items:center;justify-content:center;gap:7px;
           margin-left:auto;height:26px;flex:0 0 auto;white-space:nowrap;
           border-radius:7px;padding:0 12px;font-size:var(--letra-2);font-family:inherit;
           cursor:pointer;
           border:1px solid var(--border-forte);background:var(--app-bg);
           color:var(--fg)}
  .radio .cadeado .p{width:7px;height:7px;border-radius:50%;flex:0 0 auto;
              background:var(--border-forte);box-shadow:none}
  .radio .cadeado.ligada{border-color:var(--green);background:rgba(80,250,123,.09);
                  color:var(--green)}
  .radio .cadeado.ligada .p{background:var(--green);box-shadow:0 0 6px var(--green)}
  .radio .ar{gap:4px}
  .radio .ar-do{gap:3px}
  .radio .ar-duas{row-gap:5px}
  .radio .ar-bloco{display:contents}
  .radio .espectro[data-aperto] .ar-do.outros,
  .radio .espectro:is([data-aperto="2"],[data-aperto="4"],[data-aperto="5"]) .ar-do:not(:has(> .ar-duas)){
    display:grid;grid-template-columns:repeat(2,minmax(0,1fr));column-gap:32px}
  .radio .espectro:is([data-aperto="3"],[data-aperto="4"],[data-aperto="5"]) .ar{display:grid;align-items:start;
    grid-template-columns:repeat(2,minmax(0,1fr));column-gap:32px}
  .radio .espectro:is([data-aperto="3"],[data-aperto="4"],[data-aperto="5"]) .ar-bloco{display:flex;flex-direction:column;
    gap:4px;min-width:0}
  .radio .espectro:is([data-aperto="3"],[data-aperto="4"],[data-aperto="5"]) .ar-grupo{margin-top:0}
  .radio .espectro .ar-bloco:has(> .outros){grid-column:1 / -1}
  .radio .espectro[data-aperto="3"] .ar-duas{display:flex;flex-direction:column;gap:3px}
  .radio .espectro:is([data-aperto="4"],[data-aperto="5"]) .ar-do:not(.outros) .ar-faixa{gap:0}
  .radio .espectro:is([data-aperto="4"],[data-aperto="5"]) :is(.ar,.ar-bloco,.ar-do,.ar-duas){row-gap:2px}
  .radio .espectro[data-aperto="5"] :is(.ar,.ar-do.outros){grid-template-columns:repeat(3,minmax(0,1fr));
    column-gap:20px}
  .radio .ar-grupo{margin-top:3px}
  .radio .ar-rot,.radio .ar-rot button.rotulo{height:20px}
  .radio .sala{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px;margin-top:2px}
  .radio .sala > .lugar.aberto{grid-column:1 / -1;order:1}
  .radio .sala > .lugar:nth-child(odd of :not(.aberto)):nth-last-child(1 of :not(.aberto)){grid-column:1 / -1}
  .radio .sala > .lugar{--ad:var(--cor-do-grupo,var(--comment));padding:0;gap:0}
  .radio .lugar-topo{display:flex;align-items:center;gap:10px;min-height:34px;padding:0 10px;
                     border-radius:8px;background:color-mix(in srgb,var(--ad) 11%,var(--panel))}
  .radio .lugar.aberto > .lugar-topo{border-radius:8px 8px 0 0;
                     border-bottom:1px solid color-mix(in srgb,var(--ad) 40%,var(--linha))}
  .radio .abre-lugar{width:22px;height:22px;font-size:var(--letra-1);transform:rotate(-90deg)}
  .radio .abre-lugar[aria-expanded="true"]{transform:none}
  .radio .lugar-ico{width:46px;flex:0 0 46px;display:flex;justify-content:center;
                    color:var(--ad);font-size:var(--letra-4)}
  .radio .lugar-nome{height:26px}
  .radio .lugar-nome[class*="cor-"]:not(:focus){
                     border-color:color-mix(in srgb,var(--ad) 30%,var(--linha))}
  .radio .lotacao{margin-left:auto;margin-right:36px;display:flex;align-items:center;gap:8px;
                  height:22px;color:var(--texto-suave)}
  .radio .lotacao .i{font-size:var(--letra-3)}
  .radio .lotacao .vagas{display:flex;align-items:center;gap:3px;width:170px;height:12px}
  .radio .lotacao .vagas > i{flex:1;height:10px;border-radius:3px}
  .radio .lotacao .vagas > i.livre{border:1px dashed var(--texto-suave);opacity:.6}
  .radio .lotacao .vagas > i.cheia{background:var(--p)}
  .radio .lotacao .vagas > i.aguarda{border:1.5px dashed var(--p);opacity:.8}
  .radio .lotacao .vagas > i.alem{box-shadow:0 0 0 1.5px var(--orange)}
  .radio .lotacao .vagas > .teto{width:2px;height:18px;border-radius:1px;margin:0 2px;
                                 background:var(--orange)}
  .radio .lotacao:focus-visible{outline:2px solid var(--purple);outline-offset:4px;border-radius:4px}
  .radio .aparelhos{gap:2px;padding:4px 10px}
  .radio .soltar-fila{justify-content:flex-start;flex-wrap:wrap;gap:4px 14px;margin-top:0;
                      padding:4px 6px 4px 34px;font-size:var(--letra-2)}
  .radio .soltar-fila .motivo{color:var(--texto-suave)}
  .radio .lampada{width:auto;margin-left:auto;padding:0 10px;gap:7px;font-size:var(--letra-1)}
  .radio .aparelhos.junta{gap:0;padding-top:2px;padding-bottom:2px}
  .radio .aparelhos.junta .linha{height:26px}
  .radio .lugar.aberto > .aparelhos.aperta{overflow-y:auto;box-sizing:border-box}
  .radio .lugar.aberto > .aparelhos.aperta > *{flex-shrink:0}
  .radio .lugar.aberto > .aparelhos.aperta::-webkit-scrollbar{width:6px}
  .radio .lugar.aberto > .aparelhos.aperta::-webkit-scrollbar-track{background:transparent}
  .radio .lugar.aberto > .aparelhos.aperta::-webkit-scrollbar-thumb{
    background:var(--border-forte);border-radius:3px}
  .radio .aparelhos .linha{display:grid;column-gap:10px;align-items:center;height:28px;padding:0;
    grid-template-columns:22px 46px minmax(96px,210px) repeat(5,minmax(70px,1fr)) 0px 26px}
  .radio .aparelhos .linha > :first-child{grid-column:2;justify-self:center}
  .radio .aparelhos .linha > .quem{grid-column:3}
  .radio .aparelhos .linha > .features{grid-column:4 / span 6;display:grid;
                                       grid-template-columns:subgrid;align-items:center}
  .radio .aparelhos .linha > .features.solta{display:flex;gap:10px}
  .radio .aparelhos .linha > .menu-da-linha{grid-column:10}
  .radio .coluna{--k:var(--cyan);display:inline-flex;align-items:center;justify-content:center;
                 gap:6px;height:24px;min-width:0;padding:0;border-radius:6px;white-space:nowrap;
                 font-family:var(--font-dado);font-size:var(--letra-1);font-weight:500;color:var(--k);
                 border:1px solid color-mix(in srgb,var(--k) 55%,transparent);
                 background:color-mix(in srgb,var(--k) 9%,transparent);cursor:help}
  .radio .coluna.mic{--k:var(--c-mic)}
  .radio .coluna.som{--k:var(--c-som)}
  .radio .coluna.vibra{--k:var(--c-haptica)}
  .radio .coluna .i{font-size:var(--letra-3)}
  .radio .coluna .nivel{display:inline-flex}
  .radio .coluna .hz{font-size:var(--letra-canto);opacity:1;margin-left:0;color:var(--fg)}
  .radio .coluna.off{border:1px dashed var(--border-forte);background:transparent;
                     color:var(--texto-suave);opacity:.42}
  .radio .coluna.off .hz{color:var(--texto-suave)}
  .radio .coluna.alem{border-color:var(--orange)}
  .radio .coluna.off.aguarda{opacity:.7;border-color:color-mix(in srgb,var(--k) 55%,transparent);color:var(--k)}
  .radio .coluna.entrada[data-nivel="liso"] .hz{color:var(--green)}
  .radio .coluna.entrada[data-nivel="engasga"]{border-color:var(--orange)}
  .radio .coluna.entrada[data-nivel="engasga"] .hz{color:var(--orange);font-weight:600}
  .radio button.coluna{cursor:pointer}
  .radio button.coluna:focus-visible{outline:2px solid var(--purple);outline-offset:2px}
  .radio .features .falta{grid-column:6;font-size:var(--letra-2);color:var(--texto-suave);cursor:help;
                          white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .radio .linha.desligado .ds,.radio .linha.desligado .nome{opacity:.5}
  .radio .linha.desligado.no-cabo .ds{opacity:1}
  .radio .entradas[hidden]{display:none}
  .radio .some{display:none}
  .radio .linha .tipo-qual{width:20px;height:20px;border-radius:50%;border:1px dashed var(--orange);
    color:var(--orange);display:inline-flex;align-items:center;justify-content:center;
    font-size:var(--letra-1);font-weight:600;text-decoration:none;flex:none}
  .radio .linha .tipo-qual:hover{background:rgba(255,184,108,.12)}
  .tipo-cx{width:min(620px,92vw)}
  .tipo-grade{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
  .tipo-op{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px;
    height:104px;border-radius:10px;border:1px solid var(--border-sutil);background:var(--app-bg);
    color:var(--texto-suave);font-family:inherit;font-size:var(--letra-2);cursor:pointer}
  .tipo-op .i{width:40px;height:40px;display:block;fill:none;stroke:currentColor;
    stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round}
  .tipo-op .i.ds{width:58px;height:40px;color:var(--cyan)}
  .tipo-op:hover{border-color:var(--purple);color:var(--fg)}
  .radio .linha .btn.usar-como{text-decoration:none;white-space:nowrap}
  .radio .linha[data-r3="14"] .features{display:grid;grid-template-columns:204px 150px;
    align-items:center;column-gap:0}
  .radio .linha[data-r3="14"] .sem-radio{margin-right:0}
  .radio .linha[data-r3="14"] .btn.usar-como{width:150px;height:24px;min-height:24px;margin-left:0;
    padding:0;box-sizing:border-box;display:inline-flex;align-items:center;justify-content:center;
    font-size:var(--letra-1)}
  .ac-cx{width:min(960px,94vw)}
  .ac-cx .gc-est{font-size:var(--letra-3)}
  .ac-corpo{flex-direction:row !important;gap:22px;align-items:stretch}
  .ac-lista{flex:0 0 300px;display:flex;flex-direction:column;gap:10px}
  .ac-teclas{display:flex;flex-direction:column;gap:10px}
  .ac-dica{font-size:var(--letra-2);color:var(--texto-suave);line-height:1.5;margin-bottom:6px}
  .ac-tecla{display:flex;align-items:center;gap:8px;min-height:40px;padding:0 14px;
    box-sizing:border-box;border:1px solid var(--border-sutil);border-radius:8px;cursor:pointer;
    font-size:var(--letra-2)}
  .ac-tecla input{display:none}
  .ac-tecla:has(input:checked){border-color:var(--purple);background:var(--sel-bg)}
  .ac-de{color:var(--fg)}
  .ac-seta{color:var(--texto-mudo)}
  .ac-para{margin-left:auto;color:var(--cyan);font-weight:600}
  .ac-mais{margin-top:auto;height:34px;font-size:var(--letra-2)}
  .ac-qual:empty{display:none}
  .ac-quem,.ac-qual{margin-left:10px;height:28px;padding:0 8px;border-radius:6px;border:1px solid var(--linha);
    background:var(--app-bg);color:var(--fg);font-family:inherit;font-size:var(--letra-2)}
  .ac-desenho{flex:1;min-width:0;display:flex;align-items:center;justify-content:center;
    background:var(--app-bg);border-radius:9px;padding:8px}
  .ac-svg{width:100%;height:auto;max-height:52vh}
  .ac-desenho>.ac-pro,.ac-desenho>.ac-8bitdo{display:none}
  .ac-para>.ac-n-pro,.ac-para>.ac-n-8bitdo{display:none}
  #acionador:has(.ac-quem option[data-modelo="pro"]:checked) .ac-para>.ac-n,
  #acionador:has(.ac-quem option[data-modelo="8bitdo"]:checked) .ac-para>.ac-n{display:none}
  #acionador:has(.ac-quem option[data-modelo="pro"]:checked) .ac-para>.ac-n-pro,
  #acionador:has(.ac-quem option[data-modelo="8bitdo"]:checked) .ac-para>.ac-n-8bitdo{
    display:inline}
  #acionador:has(.ac-quem option[data-modelo="pro"]:checked) .ac-desenho>.ac-svg,
  #acionador:has(.ac-quem option[data-modelo="8bitdo"]:checked) .ac-desenho>.ac-svg{display:none}
  #acionador:has(.ac-quem option[data-modelo="pro"]:checked) .ac-desenho>.ac-pro,
  #acionador:has(.ac-quem option[data-modelo="8bitdo"]:checked) .ac-desenho>.ac-8bitdo{
    display:block}
  #acionador .tn-rod .btn{height:34px}
""" + "".join(
    f'  .df-cx[data-passo="nada"]:has(> .df-causa[data-causa="{causa}"]) '
    f'.df-fala[data-passo="prazo-{causa}"]{{display:flex}}\n'
    for causa in _receptor_sem_fio.FALA_DO_PRAZO) + f"  :root{{{_RAIZ_DAS_CORES_DOS_TIPOS}}}\n"


CSS_DAS_ONDAS_DE_FORA = """
  .radio .ar-rot.onda{position:relative;cursor:pointer}
  .radio .onda.perto{position:relative;display:flex;align-items:center;gap:6px;height:20px;
                     padding-left:5px;cursor:pointer;color:var(--texto-suave)}
  .radio .onda.perto > .i{font-size:var(--letra-3);width:14px;height:14px}
  .radio .onda-detalhe{display:none;position:absolute;z-index:30;left:0;top:calc(100% + 4px);
      width:max-content;min-width:300px;max-width:620px;padding:10px 12px;border-radius:8px;
      background:var(--panel);border:1px solid var(--border-forte);
      box-shadow:0 8px 24px rgba(0,0,0,.45);font-size:var(--letra-2);color:var(--fg);white-space:normal;
      text-align:left;cursor:default}
  .radio .onda > .onda-detalhe{width:560px}
  .radio:has(.painel[data-largo]) .onda-detalhe{display:none !important}
  .radio .outros .onda-detalhe{top:auto;bottom:calc(100% + 4px)}
  .radio .onda:hover > .onda-detalhe,.radio .onda:focus-within > .onda-detalhe,
  .radio .onda.mostra > .onda-detalhe{
      display:flex;flex-direction:column;gap:8px}
  .radio .od-tit{display:flex;align-items:center;gap:8px;margin:0}
  .radio .od-tit .i{color:var(--cor,var(--fg));font-size:var(--letra-3)}
  .radio .od-tit span{color:var(--texto-suave);font-size:var(--letra-1)}
  .radio .onda-detalhe ul{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;
                          gap:5px}
  .radio .onda-detalhe li{display:grid;grid-template-columns:28px 1fr auto;column-gap:12px;
                          align-items:center}
  .radio .onda-detalhe li svg.ds{width:24px;height:16px}
  .radio .onda-detalhe .v{font-family:var(--font-dado);font-size:var(--letra-1);text-align:right}
  .radio .od-quedas{margin:0;font-size:var(--letra-1);color:var(--orange)}
  .radio .od-banda{margin:0;font-size:var(--letra-1);color:var(--fg)}
  .radio .od-medir{align-self:flex-start;height:26px;font-size:var(--letra-1);display:inline-flex;gap:6px;
                   align-items:center}
  .df-cx:has(> .df-de[data-de="wifi"]) .receptor,
  .df-cx:not(:has(> .df-de[data-de="wifi"])) .wifi{display:none !important}
  .df-gesto .df-chave{stroke:var(--cyan);transition:transform .25s cubic-bezier(.22,.61,.36,1)}
  .df-cx:is([data-passo="ponha"],[data-passo="medindo-com"],[data-passo="achou"]) .df-chave{
    transform:translateX(25%)}
"""
CSS_DA_SECAO_DO_RADIO += CSS_DAS_ONDAS_DE_FORA


_GLIFO_DO_X = R / "assets/glyphs/cross.svg"


def _o_x_do_dualsense() -> str:
    glifo = _GLIFO_DO_X.read_text(encoding="utf-8")
    caixa = re.search(r'viewBox="([^"]+)"', glifo)
    tracos = re.findall(r'<line x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)"', glifo)
    if caixa is None or len(tracos) != 2:
        raise SystemExit("ERRO em 08-conexoes: o glifo `cross.svg` mudou de forma — o X do "
                         "«Esquecer» é o X do DualSense, lido de lá.")
    caminho = "".join(f"M{x1} {y1}L{x2} {y2}" for x1, y1, x2, y2 in tracos)
    return f'  <symbol id="rd-x" viewBox="{caixa.group(1)}"><path d="{caminho}"/></symbol>'


SIMBOLOS_DAS_FAIXAS = (
    '  <symbol id="rd-pendrive" viewBox="0 0 24 24"><rect x="7" y="9" width="10" height="13" '
    'rx="2"/><path d="M9 9V3h6v6M11 5.5v1M13 5.5v1"/></symbol>\n'
    '  <symbol id="rd-celular" viewBox="0 0 24 24"><rect x="7" y="2" width="10" height="20" '
    'rx="2"/><path d="M11 18h2"/></symbol>\n'
    '  <symbol id="rd-relogio" viewBox="0 0 24 24"><rect x="7" y="7" width="10" height="10" '
    'rx="3"/><path d="M9 7l1-5h4l1 5M9 17l1 5h4l1-5"/></symbol>\n'
    f'  <symbol id="rd-{_pacote08.CATEGORIA_ACESSORIO["glifo"]}" viewBox="0 0 24 24">'
    '<rect x="9" y="3" width="6" height="13" rx="3"/><path d="M10 16v3.5h4V16"/>'
    '<path d="M5.5 7.5c-1 1.4-1 3.1 0 4.5M18.5 7.5c1 1.4 1 3.1 0 4.5"/></symbol>\n'
    '  <symbol id="rd-tv" viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="12" rx="2"/>'
    '<path d="M8 20.5h8M12 17v3.5"/></symbol>\n'
    '  <symbol id="rd-computador" viewBox="0 0 24 24"><rect x="5" y="5" width="14" height="10" '
    'rx="1.5"/><path d="M3 19h18"/></symbol>\n'
    '  <symbol id="rd-pulseira" viewBox="0 0 24 24"><rect x="8" y="6.5" width="8" height="11" '
    'rx="3"/><path d="M9.5 6.5V3h5v3.5M9.5 17.5V21h5v-3.5"/></symbol>\n'
    '  <symbol id="rd-balanca" viewBox="0 0 24 24"><rect x="4" y="4" width="16" height="16" '
    'rx="3"/><path d="M8.5 10a3.5 3.5 0 0 1 7 0"/><path d="M12 10l1.6-2.2"/></symbol>\n'
    '  <symbol id="rd-saude" viewBox="0 0 24 24"><path d="M12 20s-7-4.4-7-9.5a4 4 0 0 1 7-2.6 '
    '4 4 0 0 1 7 2.6C19 15.6 12 20 12 20z"/></symbol>\n'
    '  <symbol id="rd-luminaria" viewBox="0 0 24 24"><path d="M9.5 18h5M10.5 21h3"/>'
    '<path d="M12 3a6 6 0 0 0-4 10.5c.7.7 1 1.5 1 2.5h6c0-1 .3-1.8 1-2.5A6 6 0 0 0 12 3z"/>'
    '</symbol>\n'
    '  <symbol id="rd-bluetooth" viewBox="0 0 24 24"><path d="M7 7.5l10 9-5 4.500V3l5 4.5-10 9"/>'
    '</symbol>\n'
    '  <symbol id="rd-volante" viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.8"/>'
    '<circle cx="12" cy="12" r="2.2"/><path d="M12 14.2v6.4M9.9 11.4 3.5 10M14.1 11.4l6.4-1.4"/>'
    '</symbol>\n'
    '  <symbol id="rd-receptor" viewBox="0 0 24 24"><rect x="8" y="10" width="11" height="7" '
    'rx="2"/><path d="M8 11.5H4v4h4"/><path d="M17 6.5a3.5 3.5 0 0 1 3.5 3.5M17 3.5a6.5 6.5 0 0 1 '
    '6.5 6.5"/></symbol>\n'
    '  <symbol id="rd-pessoal" viewBox="0 0 24 24"><path d="M12 4c4.5 0 8 3 8 7.5S16.5 20 12 20 4 17 '
    '4 12.5 7.5 4 12 4z"/><circle cx="12" cy="12" r="2"/></symbol>\n'
    '  <symbol id="rd-cubo" viewBox="0 0 24 24"><path d="M12 3 20 7.5v9L12 21 4 16.5v-9z"/>'
    '<path d="M4 7.5 12 12l8-4.5M12 12v9"/></symbol>\n'
    + _o_x_do_dualsense())


def _sprite_do_radio() -> str:
    bloco = re.search(r'(<svg width="0" height="0"[^>]*>)(.*?)(</svg>)\s*\n',
                      _DESENHO_DO_RADIO_TXT, re.S)
    abre, corpo, fecha = bloco.groups()
    corpo = re.sub(r"<!--.*?-->", "", corpo, flags=re.S)

    def limpa_o_ds(m: re.Match) -> str:
        dentro = m.group(2)
        dentro = re.sub(r'\s(?:id|class|data-[\w-]+)="[^"]*"', "", dentro)
        dentro = re.sub(r'\sstyle="[^"]*filter[^"]*"', "", dentro)
        return m.group(1) + dentro + m.group(3)

    corpo = re.sub(r'(<symbol id="i-ds"[^>]*>)(.*?)(</symbol>)', limpa_o_ds, corpo, flags=re.S)
    corpo = re.sub(r'<symbol id="i-', '<symbol id="rd-', corpo)
    corpo = "\n".join(linha for linha in corpo.splitlines() if linha.strip())
    return abre + "\n" + corpo + "\n" + SIMBOLOS_DAS_FAIXAS + "\n" + fecha


def _csv_do_desenho(ident: str) -> list[dict[str, str]]:
    cru = re.search(rf'<script type="text/csv" id="{ident}">(.*?)</script>',
                    _DESENHO_DO_RADIO_TXT, re.S).group(1).strip().splitlines()
    cabeca = cru[0].split(",")
    return [dict(zip(cabeca, (c.strip() for c in linha.split(",")), strict=False))
            for linha in cru[1:] if linha.strip()]


QUEDAS_DO_DESENHO_5 = {"n": 12, "min": 24}
PERTO_NO_DESENHO = (
    ("D1", "DualSense", "controle", "controle", -52, True),
    ("D2", "Balança", "outro", "balanca", -78, False),
    ("D3", "Pulseira", "outro", "pulseira", -81, False),
    ("D4", "DualSense", "controle", "controle", -61, False),
    ("D5", "Fone", "fone", "fone", -58, False),
    ("D6", "Caixa de som", "caixa", "caixa", -66, False),
    ("D7", "TV", "caixa", "tv", -70, False),
    ("D8", "Teclado", "teclado", "teclado", -55, False),
    ("D9", "Celular", "celular", "celular", -64, False),
    ("D10", "Acessório", _pacote08.TIPO_ACESSORIO, _pacote08.TIPO_ACESSORIO, -73, False),
    ("D11", _pacote08.SEM_NOME, "outro", "outro", -88, False),
)


QUEM_RECEBE_NO_DESENHO = tuple((f"aabbcc0000c{c['jogador']}", c["nome"]) for c in MESA)
PRO_NO_DESENHO = ("aabbcc0000e1", "Pro Controller")
COLORWAY_NO_DESENHO = {f"aabbcc0000c{c['jogador']}": c["cor"] for c in MESA}


_JOGADORES_DA_MESA = {f"P{c['jogador']}": c["jogador"] for c in MESA}


def _plastico_da_mesa(jogador: int) -> dict:
    c = next(c for c in MESA if c["jogador"] == jogador)
    return {"cor": _pacote08._hex_do_plastico(c["cor"]), "cor_nome": c["nome"]}


def _desenho_do_acionador() -> str:
    cru = (pathlib.Path(__file__).resolve().parent / "ds_limpo.svg").read_text(encoding="utf-8")
    cru = vestido(cru[cru.index("<svg"):])
    cru, tabelas = _CORES_NO_DESENHO.subn("", cru)
    if tabelas != 1 or "cores-do-dualsense" in cru:
        raise SystemExit(
            f"ERRO em 08-conexoes: o `ds_limpo.svg` trouxe {tabelas} tabela(s) de cor (com a "
            "folha dentro) onde a janela do acionador espera uma — a segunda ficaria na página "
            "vencendo a da janela.")
    cor = _pacote08.campos_do_acionador(CENA_DO_RADIO)["acionador-desenho"]
    cru = re.sub(r'<svg data-colorway="[^"]*"',
                 '<svg data-campo="acionador-desenho" data-hef-alvo="atributo" '
                 f'data-hef-atributo="data-colorway" data-colorway="{cor}"', cru, count=1)
    ids = set(re.findall(r'\sid="([^"]+)"', cru))
    cru = re.sub(r'(\sid=")([^"]+)"', r'\1ac-\2"', cru)
    cru = re.sub(r"url\((?:&quot;)?#([^)&]+)(?:&quot;)?\)",
                 lambda m: (m.group(0).replace(f"#{m.group(1)}", f"#ac-{m.group(1)}")
                            if m.group(1) in ids else m.group(0)), cru)
    cru = re.sub(r'href="#([^"]+)"',
                 lambda m: f'href="#ac-{m.group(1)}"' if m.group(1) in ids else m.group(0), cru)
    cru = re.sub(r"#([A-Za-z_][\w-]*)(?=[\s,{.:>\[)])",
                 lambda m: f"#ac-{m.group(1)}" if m.group(1) in ids else m.group(0), cru)
    cru = re.sub(r'<svg\s', '<svg class="ac-svg" ', cru, count=1)
    cru = re.sub(r'(<svg[^>]*?)\swidth="[^"]*"\sheight="[^"]*"', r"\1", cru, count=1)
    trocam = {peca for peca, _, _ in _pacote08._botoes_do_desenho()}
    return re.sub(
        r'<g ([^>]*)data-entrada="([^"]+)"',
        lambda m: (f'<g {m.group(1)}data-entrada="{m.group(2)}" data-gesto="acionador-botao" '
                   'data-hef-forma="acionador"') if m.group(2) in trocam else m.group(0),
        cru).strip()


_ARTE_DO_ACIONADOR = {"pro": "nintendo-pro.svg", "8bitdo": "8bitdo-sn30-pro.svg"}


def _escopa_o_estilo(css: str, escopo: str) -> str:
    def regra(m: re.Match) -> str:
        novos = [escopo + sel[3:] if sel.startswith("svg") else f"{escopo} {sel}"
                 for sel in (x.strip() for x in m.group(1).split(","))]
        return ",".join(novos) + "{" + m.group(2) + "}"

    return re.sub(r"([^{}]+)\{([^{}]*)\}", regra, css)


def _desenho_do_modelo(modelo: str) -> str:
    prefixo = _pacote08.PREFIXO_DA_PECA[modelo]
    cru = (R / "assets" / "control-svg" / _ARTE_DO_ACIONADOR[modelo]).read_text(encoding="utf-8")
    cru = cru[cru.index("<svg"):cru.rindex("</svg>") + len("</svg>")]
    cru = re.sub(r"<!--.*?-->", "", cru, flags=re.S)
    cru = re.sub(r'<title id="[^"]*">[^<]*</title>|\s(?:role|aria-labelledby|data-modelo)="[^"]*"',
                 "", cru)
    trocam = {entrada for entrada, _ in _pacote08.ENTRADAS_DO_MODELO[modelo].values()}

    def balao(m: re.Match) -> str:
        entrada = re.search(r'data-entrada="([^"]+)"', m.group(1))
        if entrada is None or entrada.group(1) not in trocam:
            return m.group(1)
        return m.group(1) + "<title>" + re.sub(
            r"\b[A-ZÁÉÍÓÚÂÊÔÃÕÇ]{3,}\b", lambda g: g.group(0).capitalize(), m.group(2)) + "</title>"

    cru = re.sub(r"(<g [^>]*>\s*)<title>([^<]*)</title>", balao, cru)
    cru = re.sub(r'(\sid=")([^"]+)"', rf'\g<1>{prefixo}\2"', cru)
    cru = re.sub(r"<style>(.*?)</style>",
                 lambda m: "<style>" + _escopa_o_estilo(m.group(1), f"#acionador svg.ac-{modelo}")
                 + "</style>", cru, flags=re.S)
    cru = re.sub(r"<svg\s", f'<svg class="ac-svg ac-{modelo}" ', cru, count=1)
    return re.sub(
        r'<g ([^>]*)data-entrada="([^"]+)"',
        lambda m: (f'<g {m.group(1)}data-entrada="{m.group(2)}" data-gesto="acionador-botao" '
                   'data-hef-forma="acionador"') if m.group(2) in trocam else m.group(0),
        cru).strip()


def _desenhos_do_acionador() -> str:
    return "\n".join([_desenho_do_acionador(), *(_desenho_do_modelo(m) for m in _ARTE_DO_ACIONADOR)])


def _cena_do_desenho() -> dict:
    linhas = _csv_do_desenho("dados")
    lugares, aparelhos = [], []
    for linha in (x for x in linhas if x["tabela"] == "lugar"):
        lugares.append({
            "id": linha["id"], "lugar": linha["id"], "nome": linha["nome"],
            "entrada": _entrada_a_entrada.rotulo_do_numero(linha["c"]),
            "hub": linha["a"] == "hub",
            "varrendo": "varrendo" in linha.get("h", ""), "junto": "", "usb3": False,
            "conectando": False, "chegou": [], "quedas": [], "teto": float(linha["e"]),
        })
    for i, linha in enumerate(x for x in linhas if x["tabela"] == "aparelho"):
        ligado = linha.get("h", "")
        aparelhos.append({
            "id": linha["id"], "tipo": linha["a"], "lugar": linha["c"],
            "nome": "" if linha["a"] == "controle" else linha["nome"],
            "rotulo": f"Player {i + 1}" if linha["a"] == "controle" else linha["nome"],
            **({"cor": linha["b"], "cor_nome": linha["g"]}
               if linha["id"] not in _JOGADORES_DA_MESA else _plastico_da_mesa(_JOGADORES_DA_MESA[linha["id"]])),
            "mic": "mic" in ligado, "fixo": "fixo" in ligado,
            "ponte": ("haptica" if "vib" in ligado else "som" if "ponte" in ligado else None),
            "som": float(linha["d"] or 0), "esperando": False, "alem": False,
            "pede_ponte": linha["a"] == "controle",
        })
    webcam = next(i for i, a in enumerate(aparelhos) if a["tipo"] == "webcam")
    aparelhos.insert(webcam + 1, {
        "id": "A1", "chave": "1234:abcd:00000000", "tipo": _pacote08.TIPO_ENTRADA,
        "lugar": aparelhos[webcam]["lugar"], "nome": "Acionador USB", "rotulo": "Acionador USB",
        "controle": QUEM_RECEBE_NO_DESENHO[0][0], "fixo": True, "esperando": False,
        "mic": False, "ponte": None, "som": 0.0, "alem": False,
        "teclas": [(256, "Tecla 1", "cross"), (257, "Tecla 2", "circle"), (258, "Pedal", "l2")]})
    for lug in lugares:
        dentro = [a for a in aparelhos if a["lugar"] == lug["id"]]
        controles = [a for a in dentro if a["tipo"] == "controle"]
        pontes = [a for a in controles if a["ponte"]]
        for k, a in enumerate(pontes):
            a["alem"] = k >= _pacote08.PONTES_POR_ADAPTADOR
        sons = sum(a["som"] for a in dentro if a["tipo"] in ("caixa", "fone"))
        parte = _radio_da_mesa.hz_de_entrada_com_pontes(
            len(controles), len(pontes), entrada=max(0.0, lug["teto"] - sons))
        fracao_da_voz = RADIO["HZ_AUDIO_COM_MIC"] / (RADIO["HZ_AUDIO_COM_MIC"]
                                                     + RADIO["HZ_INPUT_COM_MIC"])
        for a in controles:
            voz = min(RADIO["HZ_AUDIO_COM_MIC"], parte * fracao_da_voz) if a["mic"] else 0.0
            a["hz_mov"], a["hz_voz"] = parte - voz, (voz if a["mic"] else None)
    evitados = [{"lugar": x["a"], "ini": int(x["b"]), "fim": int(x["c"])}
                for x in linhas if x["tabela"] == "evitado"]
    tipo_do_desenho = {"teclado": "teclado", "mouse": "mouse", "wifi": "wifi"}
    vizinhos = [{"id": x["id"], "tipo": tipo_do_desenho.get(x["a"], ""), "nome": x["nome"],
                 "sugestao": "", "no": f"/sys/usb/{x['id']}"}
                for x in linhas if x["tabela"] == "espectro"]
    evitados.append({"lugar": lugares[0]["id"], "ini": 8, "fim": 16})
    wifi = [{"no": f"/sys/usb/{x['id']}", "mhz": 5805, "largura": 80}
            for x in linhas if x["tabela"] == "espectro" and x["a"] == "wifi"]
    wifi.append({"no": "", "mhz": 2437, "largura": 20, "chave": "usb:aaaa:dddd",
                 "quedas": QUEDAS_DO_DESENHO_5})
    portas = [{"id": x["id"], "caminho": x["a"], "usb": x["b"], "ocupa": x["c"],
               "grupo": re.sub(r"\bmesa\b", "escrivaninha", x["d"]), "rotulo": x["a"]}
              for x in linhas if x["tabela"] == "porta"]
    portas.append({"id": "porta-wifi-2-4", "caminho": "3-1.2", "usb": "3.0",
                   "ocupa": "wifi-usb-aaaa-dddd", "grupo": "", "rotulo": "3-1.2"})
    cheio = max(lugares, key=lambda lg: sum(1 for a in aparelhos
                                            if a["lugar"] == lg["id"] and a["ponte"]))
    vazio = min(lugares, key=lambda lg: (sum(1 for a in aparelhos
                                             if a["lugar"] == lg["id"] and a["ponte"]),
                                         lg["varrendo"]))
    perto = [{"id": ident, "adaptador": vazio["id"], "nome": nome, "tipo": tipo,
              "desenho": desenho, "forca": forca, "conhecido": conhecido}
             for ident, nome, tipo, desenho, forca, conhecido in PERTO_NO_DESENHO]
    quem_sai = [a for a in aparelhos if a["lugar"] == cheio["id"] and a["ponte"]][-1]
    aparelhos.append({"id": f"nao-conectou-{cheio['id']}-P5", "aparelho": "P5",
                      "tipo": "controle", "lugar": cheio["id"], "nome": "",
                      "rotulo": "DualSense", **_plastico_da_mesa(2),
                      "nao_conectou": True, "esperando": False, "fixo": True,
                      "pareado_aqui": True})
    aparelhos.append({"id": f"nao-conectou-{vazio['id']}-P6", "aparelho": "P6",
                      "tipo": "controle", "lugar": vazio["id"], "nome": "",
                      "rotulo": "DualSense", **_plastico_da_mesa(1),
                      "nao_conectou": True, "esperando": False, "fixo": True,
                      "pareado_aqui": False})
    aparelhos.append({"id": "D9", "aparelho": "D9", "tipo": "controle", "lugar": cheio["id"],
                      "nome": "", "rotulo": "DualSense", "desligado": True,
                      "esperando": False, "fixo": True})
    for no_cabo in NO_CABO[:1]:
        aparelhos.append({"id": f"cabo-{no_cabo['pref']}", "aparelho": f"cabo-{no_cabo['pref']}",
                          "tipo": "controle", "lugar": vazio["id"], "nome": "",
                          "rotulo": f"Player {no_cabo['jogador']}", "desligado": True, "usb": True,
                          **_pacote08._a_cara_do_controle(no_cabo),
                          "esperando": False, "fixo": True})
    cheio["nao_conectou"] = True
    aparelhos.append({"id": "aa:bb:cc:00:00:e2", "tipo": "outro", "lugar": cheio["id"],
                      "nome": "", "rotulo": "", "pareado": True, "esperando": False,
                      "fixo": False})
    acessorio = "aa:bb:cc:00:00:e1"
    aparelhos.append({"id": acessorio, "tipo": "outro", "lugar": cheio["id"],
                      "nome": "Acessório", "rotulo": "Acessório", "pareado": True,
                      "esperando": False, "fixo": False})
    enlaces = {cheio["id"]: {_pacote08._so_hex(acessorio): {
        "le": True, "canais_evitados": None, "qualidade_do_enlace": None, "rssi": -61}}}
    _pacote08._com_a_categoria_do_enlace(aparelhos, enlaces)
    for _viz in vizinhos:
        if _viz["tipo"] in ("teclado", "mouse"):
            _viz["receptor"] = True
        if _viz["tipo"] == "teclado":
            _viz["banda"] = [18, 35]
            _viz["saude"] = {"teclas_presas": 3, "buracos": 0, "janela_s": 3600, "lendo": True}
        elif _viz["tipo"] == "mouse":
            _viz["saude"] = {"teclas_presas": 0, "buracos": 0, "janela_s": 3600, "lendo": True}
    cena = {
        "lugares": lugares, "aparelhos": aparelhos, "evitados": evitados,
        "canais_medidos": {lg["id"]: True for lg in lugares}, "enlaces": enlaces,
        "vizinhos": vizinhos, "wifi": wifi, "portas": portas, "pedido": None,
        "proposta": {"controle": quem_sai["id"], "destino": vazio["id"]},
        "ocupado": False, "aberto": None, "perto": perto,
        "destino_do_conectar": vazio["id"],
        "pedindo": [dict(PEDIDO_DO_DESENHO)],
        "quem_recebe": [*QUEM_RECEBE_NO_DESENHO, PRO_NO_DESENHO],
        "colorway_de": dict(COLORWAY_NO_DESENHO),
        "modelo_de": {PRO_NO_DESENHO[0]: "pro"},
    }
    cena["procurando"] = (_pacote08.PROCURAR_LIGADO
                          if any(lg.get("conectando") for lg in lugares)
                          else _pacote08.PROCURAR_DESLIGADO)
    cena["storm"], cena["diario_do_radio"] = _quedas_do_desenho(cheio["id"], portas)
    cena["ondas"] = _pacote08.contar_as_ondas(
        cena, bluez=_pacote08._OBluezDaTela(_OUVIDOS_NO_DESENHO),
        ouvidos=_censo_das_ondas.OuvidosNoAr(), agora=0.0)
    return cena


_OUVIDOS_NO_DESENHO = tuple(
    _bluez_dbus.AparelhoDoBluez(caminho=f"/org/bluez/hci0/dev_{n}", adaptador="/org/bluez/hci0",
                                endereco=f"aa:bb:cc:00:00:d{n}", nome=nome, conectado=False,
                                rssi=rssi, classe=classe, icone=icone, aparencia=aparencia)
    for n, nome, icone, classe, aparencia, rssi in (
        (1, "Celular", "phone", None, 0x0040, -64), (2, "Band", "", None, 0x00C0, -81),
        (3, "Scale", "", None, 0x0C80, -78), (4, "TV", "", 0x043C, None, -70)))
"""Os aparelhos que a máquina do desenho ouve no ar e não estão em adaptador nenhum: um celular,
uma pulseira, uma balança e uma TV (o desenho do tipo sai do censo, pela aparência, pela classe e
pela palavra do nome; o nome nunca chega à tela)."""
_QUEDAS_DO_DESENHO = (("2026-12-06T21:10:00-03:00", 3.0), ("2026-12-07T19:42:00-03:00", 5.0),
                      ("2026-12-07T22:05:00-03:00", None))
"""Os três -71 da porta do adaptador mais cheio no desenho, e quantos segundos depois uma ponte
desceu (``None``: nenhuma desceu): o censo diz «3 quedas da porta · 2 pontes caíram logo depois»."""


def _quedas_do_desenho(lid: str, portas: list) -> tuple:
    porta = next(p["caminho"] for p in portas if p["ocupa"] == lid)
    instantes = tuple(q for q, _d in _QUEDAS_DO_DESENHO)
    laudo = _exame_da_mesa.LaudoDoStorm(portas=(_exame_da_mesa.PortaDoStorm(
        porta=porta, quantos=len(instantes), ultimo=instantes[-1],
        aparelho=_exame_da_mesa.Aparelho(porta=porta, presente=True), instantes=instantes),))
    diario = [{"o_que": _diario_do_radio.PONTE_DESCEU, "adaptador": lid,
               "carimbo": _dt.datetime.fromisoformat(q).timestamp() + d}
              for q, d in _QUEDAS_DO_DESENHO if d is not None]
    return laudo, diario


CENA_CRUA_DO_RADIO = _cena_do_desenho()
CENA_DO_RADIO = _pacote08.com_a_falta(CENA_CRUA_DO_RADIO, _pacote08.OPCAO_DA_FALTA or "a")
CAMPOS_DO_RADIO = _pacote08.campos_da_secao(CENA_DO_RADIO)
SALA_DO_DESENHO = _pacote08.html_da_sala(CENA_DO_RADIO, com_hz=True)


def _opcoes_da_falta() -> str:
    if _pacote08.OPCAO_DA_FALTA:
        return ""
    cheio = next(lg for lg in CENA_CRUA_DO_RADIO["lugares"]
                 if len(_pacote08._controles_no_radio(CENA_CRUA_DO_RADIO, str(lg["id"]))) > 2)
    so_ele = {**CENA_CRUA_DO_RADIO, "lugares": [cheio]}
    linhas = []
    for opcao in _pacote08.FALAS_DA_FALTA:
        cena = _pacote08.com_a_falta(so_ele, opcao)
        ap = next((a for a in cena["aparelhos"] if str(a["id"]) in cena["falas_da_falta"]), None)
        if ap is None:
            continue
        linha = re.sub(r'\sdata-(?:campo|gesto|alvo|hef-[a-z]+)="[^"]*"', "",
                       _pacote08.html_da_linha(ap, cena, True))
        linhas.append(f'<div class="opcao-da-falta"><span class="letra">{opcao.upper()}</span>'
                      f'{linha}</div>')
    if not linhas:
        return ""
    return '<template class="opcoes-da-falta">' + "".join(linhas) + "</template>"


OPCOES_DA_FALTA = _opcoes_da_falta()
SPRITE_DO_RADIO = _sprite_do_radio()


ARTE_DOS_EXTERNOS = {"ext-pro": "pro-controller.svg",
                     "ext-xbox": "xbox.svg",
                     "ext-8bitdo": "8bitdo.svg",
                     "ext-generico": "generico.svg"}

_PINTURA = ("fill", "stroke", "stroke-width", "stroke-linejoin", "stroke-linecap")


def _simbolo_do_externo(ident: str, arquivo: str) -> str:
    cru = (R / "assets" / "control-svg" / arquivo).read_text(encoding="utf-8")
    raiz = re.search(r"<svg([^>]*)>", cru).group(1)
    caixa = re.search(r'viewBox="([^"]+)"', raiz).group(1)
    dentro = re.search(r"<svg[^>]*>(.*)</svg>", cru, re.S).group(1)
    dentro = "".join(linha.strip() for linha in dentro.splitlines())
    pintura = " ".join(f'{a}="{v}"' for a in _PINTURA
                       for v in re.findall(rf'\s{a}="([^"]*)"', raiz))
    pintura = re.sub(r'="#(?:111|000)(?:000)?"', '="currentColor"', pintura)
    return f'  <symbol id="{ident}" viewBox="{caixa}"><g {pintura}>{dentro}</g></symbol>'


SPRITE_DOS_EXTERNOS = (
    '<svg class="ext-sprite" width="0" height="0" style="position:absolute" aria-hidden="true">\n'
    + "\n".join(_simbolo_do_externo(i, a) for i, a in ARTE_DOS_EXTERNOS.items())
    + "\n</svg>")

ENCAIXE_CURTO = "Encaixe o DualSense numa entrada vazia."


LEGENDA_DAS_FAIXAS = (
    '<div class="ar-legenda" role="group" aria-label="Acender por tipo">'
    + "".join(
        f'<button type="button" class="btn" aria-pressed="false" data-tipo-da-legenda="{tipo}">'
        f'<i style="background:var(--c-{tipo})"></i>{rotulo}</button>'
        for tipo, rotulo in _pacote08.LEGENDA_DAS_FAIXAS)
    + "</div>")

SCRIPT_DO_LETREIRO = r"""
  <script>
  (function(){
    'use strict';
    if(window.__hefLetreiro) return;
    window.__hefLetreiro = true;
    var calmo = matchMedia('(prefers-reduced-motion:reduce)');
    var t = null, texto = '', lugar = 0, vez = 0, anda = null, deve = false, ponto = null;
    var largo = 0, janela = 0, onde = [];
    function letreiro(){ return t.closest('.letreiro'); }
    function cartoes(){ return Array.prototype.slice.call(t.querySelectorAll(':scope > .cartao-dica')); }
    function dito(){
      return cartoes().map(function(c){
        return c.getAttribute('data-dica-id') + '|'
          + c.textContent.replace(/há \d+ (min|h)|\d+(×| teclas? presas?|(?= dBm))/g, '').replace(/\s+/g, '');
      }).sort().join('\n');
    }
    function resto(n, por){ return por ? (n % por + por) % por : 0; }
    function ciclo(){ return largo + janela; }
    function no_x(p){ return p <= largo ? -p : ciclo() - p; }
    function do_x(x){ return resto(-Math.max(-largo, Math.min(x, janela)), ciclo()); }
    function em(x){ return 'translateX(' + x + 'px)'; }
    function pousar(){
      t.style.transform = lugar && !calmo.matches ? em(no_x(lugar)) : '';
      cartoes().forEach(function(c, i){ c.toggleAttribute('data-lt-vez', calmo.matches && i === vez); });
    }
    function medir(){
      var l = letreiro();
      janela = l.clientWidth;
      largo = t.offsetWidth;
      var base = t.getBoundingClientRect().left;
      onde = cartoes().map(function(c){
        var r = c.getBoundingClientRect();
        return {id: c.getAttribute('data-dica-id'), x: r.left - base, w: r.width}; });
    }
    var medidor = new ResizeObserver(ajustar);
    function parar(){
      if(!anda) return;
      var a = anda;
      anda = null;
      if(a.relogio) return clearTimeout(a.relogio);
      var feito = Math.min(1, (a.voo.currentTime || 0) / a.dura);
      a.voo.onfinish = null;
      a.voo.cancel();
      lugar = resto(Math.round(a.de + a.px * feito), ciclo());
      deve = deve || (a.por === 'volta' && !lugar && feito < .5);
      if(t) pousar();
    }
    function andar(px, vezes, por){
      parar();
      if(!px || !janela) return;
      var de = lugar, fim = resto(de + px, ciclo()), tudo = Math.abs(px), dura = tudo / (PASSO * vezes) * 1000;
      var some = resto(px > 0 ? largo - de : de - largo, ciclo()) / tudo;
      var quadros = [{offset: 0, transform: em(no_x(de))}];
      if(some < 1) quadros.push({offset: some, transform: em(px > 0 ? -largo : janela)},
                                {offset: some, transform: em(px > 0 ? janela : -largo)});
      quadros.push({offset: 1, transform: em(no_x(fim))});
      lugar = fim;
      pousar();
      lugar = de;
      var voo = t.animate(quadros, {duration: dura, id: 'lt-volta'});
      voo.startTime = document.timeline.currentTime;
      anda = {por: por, sentido: px > 0 ? 1 : -1, de: de, px: px, dura: dura, voo: voo};
      voo.onfinish = function(){ anda = null; lugar = fim; if(por !== 'foco') olhar(); };
    }
    function mostrar(i){
      vez = resto(i, onde.length);
      pousar();
    }
    function trocar(por, sentido, ms){
      parar();
      anda = {por: por, sentido: sentido, ate: performance.now() + ms, relogio: setTimeout(function(){
        anda = null;
        if(por === 'ponta') return olhar();
        mostrar(vez + 1);
        if(vez) trocar(por, 1, VEZ);
        else olhar();
      }, ms)};
    }
    function volta(){
      parar();
      deve = document.hidden || !janela;
      lugar = vez = 0;
      pousar();
      if(deve) return;
      if(calmo.matches) trocar('volta', 1, VEZ);
      else andar(ciclo(), 1, 'volta');
    }
    function sob(){
      var e = t && ponto && document.elementFromPoint(ponto[0], ponto[1]);
      return e && letreiro().contains(e) ? e : null;
    }
    function no_botao(e){ return !!(e && e.closest('button,a')); }
    function na_ponta(e){
      if(!e || no_botao(e)) return 0;
      var r = letreiro().getBoundingClientRect(), faixa = Math.max(PISO, r.width * FAIXA);
      return ponto[0] - r.left < faixa ? 1 : r.right - ponto[0] < faixa ? -1 : 0;
    }
    function ate_o_botao(sentido){
      return Array.prototype.reduce.call(t.querySelectorAll('button,a'), function(px, b){
        var r = b.getBoundingClientRect();
        if(ponto[1] < r.top || ponto[1] > r.bottom) return px;
        return Math.min(px, resto(sentido > 0 ? r.left - ponto[0] : ponto[0] - r.right, ciclo()) + 2);
      }, ciclo());
    }
    function olhar(){
      if(!t || !janela) return;
      var e = sob(), sentido = na_ponta(e), dentro = e || letreiro().contains(document.activeElement);
      if(sentido && calmo.matches){
        if(anda && anda.por === 'ponta' && anda.sentido === sentido) return;
        mostrar(vez + sentido);
        trocar('ponta', sentido, VEZ / DEPRESSA);
      } else if(sentido){
        parar();
        andar(sentido * ate_o_botao(sentido), DEPRESSA, 'ponta');
      } else if(anda && (anda.por === 'foco' ? no_botao(e) || !dentro : dentro || anda.por === 'ponta')) parar();
      if(deve && !dentro) volta();
      else if(lugar && !dentro && !anda && !calmo.matches) andar(ciclo() - lugar, 1, 'volta');
    }
    function focou(ev){
      if(!t || !t.contains(ev.target) || no_botao(sob())) return;
      var c = ev.target.closest('.cartao-dica');
      parar();
      if(calmo.matches) return mostrar(cartoes().indexOf(c));
      letreiro().scrollLeft = 0;
      var l = letreiro().getBoundingClientRect(), r = c.getBoundingClientRect();
      if(r.width + 2 * FOLGA > janela) r = ev.target.getBoundingClientRect();
      if(r.left < l.left) andar(r.left - l.left - FOLGA, DEPRESSA, 'foco');
      else if(r.right > l.right) andar(r.right - l.right + FOLGA, DEPRESSA, 'foco');
    }
    function seguir(antes, falta){
      if(antes === 'volta' && calmo.matches) trocar('volta', 1, falta);
      else if(antes === 'volta') andar(ciclo() - lugar, 1, 'volta');
      olhar();
    }
    function ajustar(){
      if(!t || (janela === letreiro().clientWidth && largo === t.offsetWidth)) return;
      var tinha = janela, antes = anda && anda.por, falta = anda && anda.ate - performance.now();
      parar();
      var x = no_x(lugar);
      medir();
      if(!tinha || !janela){
        lugar = vez = 0;
        deve = true;
      } else lugar = do_x(x);
      pousar();
      seguir(deve ? null : antes, falta);
    }
    function ancorar(antes, x){
      if(!lugar && !sob()) return;
      var meio = (sob() ? ponto[0] - letreiro().getBoundingClientRect().left : janela / 2) - x;
      var era = antes.filter(function(c){ return c.x <= meio && meio < c.x + c.w; })[0];
      var nova = era && onde.filter(function(c){ return c.id === era.id; })[0];
      lugar = do_x(nova ? x + era.x - nova.x : x);
    }
    function trocou(){
      var novo = document.querySelector('.letreiro .lt-trilho');
      if(novo === t) return;
      var antes = anda && anda.por, falta = anda && anda.ate - performance.now(), havia = onde, na_vez = onde[vez];
      parar();
      var x = no_x(lugar), era = texto;
      medidor.disconnect();
      t = novo;
      texto = t ? dito() : '';
      if(!t) return;
      medir();
      medidor.observe(t);
      medidor.observe(letreiro());
      letreiro().addEventListener('scroll', function(){ this.scrollLeft = 0; });
      ancorar(havia, x);
      vez = Math.max(0, onde.map(function(c){ return c.id; }).indexOf(na_vez && na_vez.id));
      pousar();
      deve = deve || texto !== era;
      seguir(deve ? null : antes, falta);
    }
    function recomecar(){
      if(!t) return;
      parar();
      lugar = vez = 0;
      ponto = null;
      pousar();
      deve = true;
      if(!document.hidden) olhar();
    }
    function pairou(ev){
      if(ponto && ponto[0] === ev.clientX && ponto[1] === ev.clientY) return;
      ponto = [ev.clientX, ev.clientY];
      olhar();
    }
    document.addEventListener('pointerover', pairou, true);
    document.addEventListener('pointermove', pairou, true);
    document.addEventListener('pointerout', function(ev){
      if(ev.relatedTarget) return;
      ponto = null;
      olhar();
    }, true);
    document.addEventListener('focusin', focou);
    document.addEventListener('focusout', function(){ setTimeout(olhar); });
    document.addEventListener('visibilitychange', recomecar);
    window.addEventListener('pageshow', function(ev){ if(ev.persisted) recomecar(); });
    calmo.addEventListener('change', recomecar);
    var repintura = new MutationObserver(trocou);
    Array.prototype.forEach.call(document.querySelectorAll('[data-campo="dicas"]'), function(c){
      repintura.observe(c, {childList: true});
    });
    trocou();
  })();
  </script>
"""
for _nome, _valor in (("FOLGA", FOLGA_DO_LETREIRO_PX), ("PASSO", _aba_conexoes.PIXELS_POR_SEGUNDO_DO_LETREIRO),
                      ("DEPRESSA", _aba_conexoes.VEZES_MAIS_DEPRESSA_NA_PONTA),
                      ("FAIXA", _aba_conexoes.FAIXA_DA_PONTA_DO_LETREIRO), ("PISO", _aba_conexoes.PISO_DA_FAIXA_DA_PONTA_PX),
                      ("VEZ", 1000 * _aba_conexoes.SEGUNDOS_DE_CADA_AVISO_PARADO)):
    SCRIPT_DO_LETREIRO = re.sub(rf"\b{_nome}\b", str(_valor), SCRIPT_DO_LETREIRO)

SCRIPT_DAS_FAIXAS = r"""
  <script>
  (function(){
    'use strict';
    if(window.__hefFaixas) return;
    window.__hefFaixas = true;
    var linhaAcesa = null, tipoAceso = null;
    function pistas(){ return document.querySelector('.radio .pistas'); }
    function aplicar(){
      var p = pistas(); if(!p) return;
      var linhas = Array.prototype.slice.call(p.querySelectorAll('.ar-linha'));
      var acesas = null;
      if(linhaAcesa){
        var la = linhas.filter(function(l){ return l.getAttribute('data-id') === linhaAcesa; })[0];
        if(la) acesas = [linhaAcesa].concat((la.getAttribute('data-briga') || '').split(' '));
      } else if(tipoAceso){
        acesas = linhas.filter(function(l){
          return l.getAttribute('data-tipo') === tipoAceso ||
            (' ' + (l.getAttribute('data-quem') || '') + ' ').indexOf(' ' + tipoAceso + ' ') >= 0;
        }).map(function(l){ return l.getAttribute('data-id'); });
      }
      linhas.forEach(function(l){
        l.classList.toggle('acesa', !!acesas && acesas.indexOf(l.getAttribute('data-id')) >= 0);
      });
      if(acesas) p.setAttribute('data-foco', '1'); else p.removeAttribute('data-foco');
      osCulpados(p, linhaAcesa ? linhas.filter(function(l){
        return l.getAttribute('data-id') === linhaAcesa; })[0] : null, linhas);
    }
    var culpadosDe = null;
    function aVista(el){ var b = el.getBoundingClientRect(); return b.width > 0 && b.height > 0; }
    function osCulpados(p, la, linhas){
      var tira = null;
      try { tira = la && JSON.parse(la.getAttribute('data-tira') || 'null'); } catch(e){ tira = null; }
      var chave = tira ? la.getAttribute('data-id') + '|' + la.getAttribute('data-tira') : null;
      if(chave === culpadosDe && (!chave || p.querySelector('svg.ar-liga'))) return;
      culpadosDe = chave;
      Array.prototype.forEach.call(p.querySelectorAll('svg.ar-liga,.ar-balao'), function(x){
        x.remove(); });
      Array.prototype.forEach.call(p.querySelectorAll('.ar-faixa i.tirado'), function(x){
        x.classList.remove('tirado'); });
      if(!tira) return;
      var base = p.getBoundingClientRect(), NS = 'http://www.w3.org/2000/svg';
      var tela = document.createElementNS(NS, 'svg');
      tela.setAttribute('class', 'ar-liga');
      tela.setAttribute('width', base.width); tela.setAttribute('height', base.height);
      p.appendChild(tela);
      var postos = [];
      Object.keys(tira).forEach(function(dono){
        var celulas = Array.prototype.slice.call(la.querySelectorAll('.ar-faixa i'));
        if(dono === 'usb3'){
          var seguidas = [], maior = [];
          celulas.forEach(function(c, n){
            if(c.classList.contains('b')){
              seguidas.push(n); if(seguidas.length > maior.length) maior = seguidas.slice();
            } else seguidas = [];
          });
          if(!maior.length) return;
          var a3 = celulas[maior[0]].getBoundingClientRect();
          var z3 = celulas[maior[maior.length - 1]].getBoundingClientRect();
          postos.push({x: (a3.left + z3.right) / 2 - base.left, y: a3.top - 14 - base.top,
                       passo: -24, cor: 'var(--orange)', fala: tira[dono]});
          return;
        }
        var quais = [];
        celulas.forEach(function(c, n){
          if(c.classList.contains('p') && c.getAttribute('data-dono') === dono){
            c.classList.add('tirado'); quais.push(n);
          }
        });
        if(!quais.length) return;
        var dele = linhas.filter(function(l){ return l.getAttribute('data-id') === dono; });
        var de = dele.filter(aVista)[0] || dele[0];
        var cor = de ? getComputedStyle(de).getPropertyValue('--cor') : 'var(--c-ruido)';
        var a = celulas[quais[0]].getBoundingClientRect();
        var z = celulas[quais[quais.length - 1]].getBoundingClientRect();
        var la_de = de && aVista(de) ? Array.prototype.slice.call(de.querySelectorAll('.ar-faixa i')) : [];
        var desce = true;
        if(de) de.classList.add('acesa');
        var b0 = null, b1 = null;
        if(la_de.length === celulas.length){
          b0 = la_de[quais[0]].getBoundingClientRect();
          b1 = la_de[quais[quais.length - 1]].getBoundingClientRect();
        } else if(!la_de.length){
          var selo = Array.prototype.filter.call(p.querySelectorAll('.onda[data-fonte]'), function(s){
            return s.getAttribute('data-fonte') === dono && aVista(s); })[0];
          if(selo) b0 = b1 = selo.getBoundingClientRect();
        }
        if(b0){
          desce = b0.top < a.top;
          var yDe = (desce ? b0.bottom : b0.top) - base.top;
          var yAte = (desce ? a.top : a.bottom) - base.top;
          var forma = document.createElementNS(NS, 'polygon');
          forma.setAttribute('points', [
            (b0.left - base.left) + ',' + yDe, (b1.right - base.left) + ',' + yDe,
            (z.right - base.left) + ',' + yAte, (a.left - base.left) + ',' + yAte].join(' '));
          forma.style.cssText = '--cor:' + cor + ';transform-origin:50% ' + (desce ? '0%' : '100%');
          tela.appendChild(forma);
        } else if(de){
          desce = de.getBoundingClientRect().top < a.top;
        }
        postos.push({x: (a.left + z.right) / 2 - base.left,
                     y: (desce ? a.bottom + 14 : a.top - 14) - base.top,
                     passo: desce ? 24 : -24, cor: cor, fala: tira[dono]});
      });
      postos.sort(function(m, n){ return m.x - n.x; });
      postos.forEach(function(q, n){
        var balao = document.createElement('span');
        balao.className = 'ar-balao';
        balao.textContent = q.fala;
        balao.style.cssText = '--cor:' + q.cor;
        p.appendChild(balao);
        var meia = balao.offsetWidth / 2 + 4;
        var x = Math.min(Math.max(q.x, meia), base.width - meia), y = q.y;
        postos.slice(0, n).forEach(function(antes){
          if(Math.abs(antes.px - x) < antes.meia + meia && Math.abs(antes.py - y) < 22) y += q.passo;
        });
        q.px = x; q.py = y; q.meia = meia;
        balao.style.left = x + 'px'; balao.style.top = y + 'px';
      });
    }
    function daLinha(ev){
      return ev.target && ev.target.closest ? ev.target.closest('.radio .ar-linha') : null;
    }
    function noVao(el){
      return !!(el && el.matches && el.matches('.radio .pistas, .radio .pistas .ar-do, .radio .pistas .ar-duas'));
    }
    function apontar(ev){
      var l = daLinha(ev);
      if(!l && ev.type === 'mouseover' && noVao(ev.target)) return;
      linhaAcesa = l ? l.getAttribute('data-id') : null;
      var tipoDaLinha = l ? l.getAttribute('data-legenda') : null;
      Array.prototype.forEach.call(document.querySelectorAll('.radio .ar-legenda button'), function(x){
        x.classList.toggle('a-vista', x.getAttribute('data-tipo-da-legenda') === tipoDaLinha);
      });
      aplicar();
    }
    document.addEventListener('mouseover', apontar);
    document.addEventListener('focusin', apontar);
    document.addEventListener('mouseout', function(ev){
      var para = ev.relatedTarget;
      if(daLinha(ev) && !(para && para.closest && (para.closest('.radio .ar-linha') || noVao(para)))){
        apontar({target: null});
      }
    });
    document.addEventListener('focusout', function(ev){
      if(daLinha(ev)) apontar({target: null});
    });
    document.addEventListener('click', function(ev){
      var b = ev.target && ev.target.closest ? ev.target.closest('.radio .ar-legenda button') : null;
      if(!b) return;
      var tipo = b.getAttribute('data-tipo-da-legenda');
      tipoAceso = tipoAceso === tipo ? null : tipo;
      Array.prototype.forEach.call(document.querySelectorAll('.radio .ar-legenda button'), function(x){
        x.setAttribute('aria-pressed', x.getAttribute('data-tipo-da-legenda') === tipoAceso ? 'true' : 'false');
      });
      aplicar();
    });
    var p0 = pistas();
    if(p0 && window.MutationObserver) new MutationObserver(aplicar).observe(p0, {childList: true});
  })();
  </script>
"""

SCRIPT_DA_SECAO_DO_RADIO = r"""
  <script>
  (function(){
    'use strict';
    if(window.__hefRadio) return;
    window.__hefRadio = true;
    function um(sel, raiz){ return (raiz || document).querySelector(sel); }
    function todos(sel, raiz){ return Array.prototype.slice.call((raiz || document).querySelectorAll(sel)); }
    function perto(ev, sel){ return ev.target && ev.target.closest ? ev.target.closest(sel) : null; }
    function aspas(v){ return String(v).replace(/["\\]/g, '\\$&'); }
    function comPiloto(){ return !!(window.__hef && window.__hef.ouvindo); }
    function abrirASecao(){ var r = document.getElementById('cx8-3'); if(r && !r.checked) r.checked = true; }
    function abrirAAba(qual){
      document.getElementById('rd-secao').setAttribute('data-aba', qual);
      todos('.rd-aba').forEach(function(b){
        var esta = b.dataset.aba === qual;
        b.setAttribute('aria-selected', esta ? 'true' : 'false');
        b.tabIndex = esta ? 0 : -1;
      });
    }
    document.addEventListener('click', function(ev){
      var b = perto(ev, '.rd-aba');
      if(b){ abrirASecao(); abrirAAba(b.dataset.aba); }
    });
    document.addEventListener('keydown', function(ev){
      var b = perto(ev, '.rd-aba');
      if(!b || (ev.key !== 'ArrowLeft' && ev.key !== 'ArrowRight')) return;
      ev.preventDefault();
      var outra = todos('.rd-aba').filter(function(x){ return x !== b; })[0];
      outra.focus(); outra.click();
    });
    function balancar(b){ b.classList.remove('recusa'); void b.offsetWidth; b.classList.add('recusa');
      setTimeout(function(){ b.classList.remove('recusa'); }, 500); }

    document.addEventListener('click', function(ev){
      var dono = perto(ev, '.radio .onda');
      var dentro = perto(ev, '.radio .onda-detalhe');
      todos('.radio .mostra').forEach(function(m){ if(m !== dono) m.classList.remove('mostra'); });
      if(dono && !dentro) dono.classList.toggle('mostra');
    });
    document.addEventListener('click', function(ev){
      var b = perto(ev, '.radio .abre-lugar');
      if(!b || b.disabled) return;
      var card = b.closest('.lugar'), abrindo = !card.classList.contains('aberto');
      todos('.radio .sala > .lugar').forEach(function(l){
        var aqui = l === card && abrindo, seta = um('.abre-lugar', l);
        l.classList.toggle('aberto', aqui);
        if(seta) seta.setAttribute('aria-expanded', aqui ? 'true' : 'false');
      });
      var m = abrindo && moldeDoPainel('conectar', '');
      if(m && um('.op[data-alvo="' + aspas(card.dataset.id) + '"]', m.content))
        todos('.op[data-alvo]', m.content).forEach(function(o){
          o.setAttribute('aria-pressed', o.dataset.alvo === card.dataset.id ? 'true' : 'false'); });
    });
    document.addEventListener('input', function(ev){
      var n = perto(ev, '.radio .lugar-nome');
      if(n) n.style.width = Math.max((n.value || n.placeholder).length + 2, 10) + 'ch';
    });

    var antesDaPergunta = null;
    function moldeDe(alvo, destino){
      return um('.radio template.pergunta-molde:not([data-pedido])[data-alvo="'
                + aspas(alvo) + '"][data-destino="' + aspas(destino) + '"]');
    }
    function perguntar(m){
      if(!m) return false;
      abrirASecao();
      var caixa = document.getElementById('rd-pergunta');
      antesDaPergunta = document.activeElement;
      um('.diz', caixa).innerHTML = m.innerHTML;
      var sim = document.getElementById('rd-pergunta-sim');
      var outro = document.getElementById('rd-pergunta-outro');
      sim.textContent = m.dataset.sim || ''; sim.hidden = !m.dataset.sim;
      sim.dataset.alvo = m.dataset.alvo || ''; sim.dataset.destino = m.dataset.destino || '';
      sim.dataset.gesto = m.dataset.gesto || 'confirmar-mudanca';
      outro.textContent = m.dataset.outro || ''; outro.hidden = !m.dataset.outro;
      outro.dataset.alvo = m.dataset.alvo || '';
      todos('.radio .lugar.alvo').forEach(function(l){ l.classList.remove('alvo'); });
      if(m.dataset.destino){
        abrirAAba('adaptadores');
        var c = um('.radio .lugar[data-id="' + aspas(m.dataset.destino) + '"]');
        if(c) c.classList.add('alvo');
      }
      caixa.hidden = false;
      document.getElementById('rd-veu-pergunta').classList.add('aberto');
      window.__hefFocarSemDica(sim.hidden ? outro : sim);
      return true;
    }
    function fecharAPergunta(){
      var caixa = document.getElementById('rd-pergunta');
      if(caixa.hidden) return;
      caixa.hidden = true;
      document.getElementById('rd-veu-pergunta').classList.remove('aberto');
      todos('.radio .lugar.alvo').forEach(function(l){ l.classList.remove('alvo'); });
      if(antesDaPergunta && document.contains(antesDaPergunta)) window.__hefFocarSemDica(antesDaPergunta);
    }
    document.addEventListener('click', function(ev){
      if(perto(ev, '#rd-pergunta .btn') || perto(ev, '#rd-veu-pergunta')) fecharAPergunta();
    });

    var quemAbriu = null, painelAberto = null;
    function moldeDoPainel(tipo, alvo){
      return um('.radio template.painel-molde[data-painel="' + tipo + '"][data-alvo="'
                + aspas(alvo || '') + '"]');
    }
    function encherOPainel(m){
      document.getElementById('rd-painel-titulo').textContent = m.dataset.titulo || '';
      document.getElementById('rd-pulso').style.display = m.dataset.pulso ? '' : 'none';
      var corpo = document.getElementById('rd-painel-corpo');
      corpo.innerHTML = ''; corpo.appendChild(m.content.cloneNode(true));
      return corpo;
    }
    function marcaDoMolde(m){
      return (m.dataset.titulo || '') + '\u0000' + (m.dataset.pulso || '') + '\u0000' + m.innerHTML;
    }
    function abrirPainel(tipo, alvo){
      var m = moldeDoPainel(tipo, alvo);
      if(!m) return false;
      if(tipo === 'conectar') abrirAAba('adaptadores'); else pararAProcura();
      abrirASecao();
      quemAbriu = document.activeElement;
      var p = document.getElementById('rd-painel');
      var corpo = encherOPainel(m);
      painelAberto = {tipo: tipo, alvo: alvo || '', marca: marcaDoMolde(m)};
      p.setAttribute('data-tipo', tipo);
      void p.offsetWidth;
      p.classList.add('aberto'); p.removeAttribute('inert'); p.setAttribute('aria-hidden', 'false');
      aGavetaNaLinha(p);
      oPainelDeixaOsMenus(p);
      aSecaoCabeOPainel();
      oConectarNaVista();
      var primeiro = um('button, a, input', corpo) || document.getElementById('rd-fechar');
      if(primeiro) window.__hefFocarSemDica(primeiro);
      return true;
    }
    function chaveDoNo(n){
      if(n.nodeType !== 1) return '#' + n.nodeType;
      var alvo = n.getAttribute('data-alvo');
      return n.tagName + (alvo === null ? '' : '|' + alvo);
    }
    function remendarOsAtributos(vivo, novo){
      Array.prototype.slice.call(vivo.attributes).forEach(function(a){
        if(!novo.hasAttribute(a.name)) vivo.removeAttribute(a.name);
      });
      Array.prototype.slice.call(novo.attributes).forEach(function(a){
        if(vivo.getAttribute(a.name) !== a.value) vivo.setAttribute(a.name, a.value);
      });
    }
    function remendar(vivo, novo){
      var livres = {};
      Array.prototype.slice.call(vivo.childNodes).forEach(function(n){
        var k = chaveDoNo(n); (livres[k] = livres[k] || []).push(n);
      });
      var antes = null;
      Array.prototype.slice.call(novo.childNodes).forEach(function(m){
        var lista = livres[chaveDoNo(m)], n = lista && lista.length ? lista.shift() : null;
        if(!n) n = document.importNode(m, true);
        else if(n.nodeType === 1){ remendarOsAtributos(n, m); remendar(n, m); }
        else if(n.nodeValue !== m.nodeValue) n.nodeValue = m.nodeValue;
        var lugar = antes ? antes.nextSibling : vivo.firstChild;
        if(lugar !== n) vivo.insertBefore(n, lugar);
        antes = n;
      });
      Object.keys(livres).forEach(function(k){
        livres[k].forEach(function(n){ if(n.parentNode === vivo) vivo.removeChild(n); });
      });
    }
    function seguirOPainel(){
      if(!painelAberto) return;
      var m = moldeDoPainel(painelAberto.tipo, painelAberto.alvo);
      if(!m){ fecharPainel(); return; }
      var marca = marcaDoMolde(m);
      if(marca === painelAberto.marca) return;
      var titulo = document.getElementById('rd-painel-titulo');
      if(titulo.textContent !== (m.dataset.titulo || '')) titulo.textContent = m.dataset.titulo || '';
      var pulso = document.getElementById('rd-pulso'), mostra = m.dataset.pulso ? '' : 'none';
      if(pulso.style.display !== mostra) pulso.style.display = mostra;
      remendar(document.getElementById('rd-painel-corpo'), m.content);
      painelAberto.marca = marca;
    }
    function fecharPainel(){
      var p = document.getElementById('rd-painel');
      painelAberto = null;
      if(!p.classList.contains('aberto')) return;
      if(p.contains(document.activeElement)) document.activeElement.blur();
      p.classList.remove('aberto'); p.setAttribute('inert', ''); p.setAttribute('aria-hidden', 'true');
      aSecaoCabeOPainel();
      if(quemAbriu && document.contains(quemAbriu)) window.__hefFocarSemDica(quemAbriu);
      quemAbriu = null;
    }
    function pararAProcura(){
      var b = document.getElementById('rd-parar');
      if(b && comPiloto() && painelAberto && painelAberto.tipo === 'conectar') b.click();
    }
    function fecharPeloUsuario(){ pararAProcura(); fecharPainel(); }
    function aGavetaNaLinha(p){
      p.style.top = ''; p.style.right = ''; p.style.bottom = '';
      if(p.getAttribute('data-tipo') !== 'menu' || !p.offsetParent) return;
      var alvo = (painelAberto && painelAberto.alvo || '').split('|');
      var b = um('.radio .linha .menu-da-linha[data-alvo="' + aspas(alvo[0]) + '"][data-lugar="'
                 + aspas(alvo[1] || '') + '"]');
      var r = b && b.getBoundingClientRect();
      if(!r || !r.width) return;
      var base = p.offsetParent.getBoundingClientRect();
      var topo = Math.round(r.top - base.top - 6);
      topo = Math.max(0, Math.min(topo, Math.round(base.height - p.offsetHeight - 4)));
      p.style.top = topo + 'px';
      p.style.right = Math.round(base.right - r.left + 6) + 'px';
    }
    function oPainelDeixaOsMenus(p){
      if(!p) return;
      p.removeAttribute('data-solto');
      if(!p.classList.contains('aberto') || p.getAttribute('data-tipo') === 'menu'
         || !p.offsetParent) return;
      if(p.getAttribute('data-tipo') === 'conectar') return;
      p.style.right = '';
      var esquerda = Infinity;
      todos('.radio .lugar.aberto .linha .menu-da-linha').forEach(function(m){
        var q = m.getBoundingClientRect();
        if(q.width) esquerda = Math.min(esquerda, q.left);
      });
      if(esquerda === Infinity) return;
      var base = p.offsetParent.getBoundingClientRect();
      p.style.right = Math.max(0, Math.round(base.right - esquerda + 6)) + 'px';
      p.setAttribute('data-solto', '');
    }
    function oConectarNaVista(){
      var p = document.getElementById('rd-painel');
      if(!p || p.getAttribute('data-tipo') !== 'conectar' || !p.offsetParent) return;
      var miolo = p.closest('.miolo');
      if(!miolo) return;
      var base = p.offsetParent.getBoundingClientRect(), m = miolo.getBoundingClientRect();
      p.style.top = Math.max(0, Math.round(m.top - base.top)) + 'px';
      p.style.bottom = Math.max(0, Math.round(base.bottom - m.bottom)) + 'px';
    }
    document.addEventListener('scroll', oConectarNaVista, true);
    window.addEventListener('resize', oConectarNaVista);
    function aSecaoCabeOPainel(){
      var s = document.getElementById('rd-secao'), p = document.getElementById('rd-painel');
      if(!s || !p) return;
      s.style.minHeight = ''; p.removeAttribute('data-largo');
      if(!p.classList.contains('aberto') || p.getAttribute('data-tipo') === 'menu') return;
      var cs = getComputedStyle(p), vao = parseFloat(cs.rowGap) || 0, precisa = 0, n = 0;
      Array.prototype.forEach.call(p.children, function(c){
        if(c.offsetParent === null && getComputedStyle(c).position !== 'fixed') return;
        var lista = um('.achados', c);
        precisa += c.scrollHeight + (lista ? lista.scrollHeight - lista.clientHeight : 0); n += 1;
      });
      precisa += vao * Math.max(0, n - 1) + parseFloat(cs.paddingTop) + parseFloat(cs.paddingBottom)
                 + parseFloat(cs.borderTopWidth) + parseFloat(cs.borderBottomWidth) + 2;
      var miolo = s.closest('.miolo'), teto = Infinity;
      if(miolo) teto = miolo.getBoundingClientRect().bottom
                       - parseFloat(getComputedStyle(miolo).paddingBottom) - s.getBoundingClientRect().top - 1;
      var alvo = Math.floor(Math.min(precisa + 3, teto));
      if(alvo > s.offsetHeight) s.style.minHeight = alvo + 'px';
      p.toggleAttribute('data-largo', !!um('.grade-o-que-e', p) && precisa > teto);
    }
    function oMapaCabe(){
      var mapa = um('.radio .espectro'), miolo = mapa.closest('.miolo');
      if(!mapa.offsetParent) return;
      document.getElementById('rd-secao').style.minHeight = '';
      mapa.removeAttribute('data-aperto');
      for(var n = 1; n <= 5 && miolo.scrollHeight > miolo.clientHeight; n++) mapa.setAttribute('data-aperto', n);
      aSecaoCabeOPainel();
    }
    function aListaAbertaCabe(){
      var lista = um('.radio .sala .lugar.aberto > .aparelhos'), miolo = lista && lista.closest('.miolo');
      todos('.radio .sala .aparelhos.aperta').forEach(function(l){
        if(l !== lista){ l.classList.remove('aperta'); l.style.maxHeight = ''; }
      });
      if(!lista || !miolo) return;
      var rolado = lista.scrollTop;
      lista.classList.remove('aperta', 'junta'); lista.style.maxHeight = '';
      lista.classList.toggle('junta', miolo.scrollHeight > miolo.clientHeight);
      var linha = um('.linha', lista), sobra = miolo.scrollHeight - miolo.clientHeight;
      if(sobra <= 0) return;
      var inteira = lista.scrollHeight, agora = lista.offsetHeight;
      var piso = linha ? linha.offsetHeight + parseFloat(getComputedStyle(lista).paddingTop) : inteira;
      var alvo = Math.max(piso, Math.min(inteira, agora - sobra));
      if(alvo >= inteira) return;
      lista.classList.add('aperta'); lista.style.maxHeight = alvo + 'px';
      lista.scrollTop = rolado;
    }
    window.addEventListener('resize', oMapaCabe);
    window.addEventListener('resize', aListaAbertaCabe);
    window.addEventListener('resize', aSecaoCabeOPainel);
    window.addEventListener('resize', function(){
      oPainelDeixaOsMenus(document.getElementById('rd-painel'));
    });
    if(window.ResizeObserver){
      var olhoDoPainel = new ResizeObserver(function(){
        oPainelDeixaOsMenus(document.getElementById('rd-painel')); aSecaoCabeOPainel();
        oConectarNaVista();
      });
      var corpoDoPainel = document.getElementById('rd-painel-corpo');
      if(corpoDoPainel) olhoDoPainel.observe(corpoDoPainel);
      var corpoDaSecao = document.querySelector('#rd-secao > .quadro-corpo');
      if(corpoDaSecao) olhoDoPainel.observe(corpoDaSecao);
      var olhoDaLista = new ResizeObserver(function(){ oMapaCabe(); aListaAbertaCabe(); });
      todos('.miolo > *, .radio .pistas, .radio .sala').forEach(function(e){ olhoDaLista.observe(e); });
    }
    document.addEventListener('keydown', function(ev){
      if(ev.key === 'Escape'){ fecharAPergunta(); fecharPeloUsuario(); }
    });
    function aCaixaEscolhe(ev){
      var caixa = perto(ev, '.radio .sala .lugar');
      if(!caixa || perto(ev, '.linha, button, input, a, [data-gesto], .balao')) return false;
      var aberto = painelAberto && painelAberto.tipo === 'conectar';
      if(!aberto && !um('.radio .sala .lugar.buscando')) return false;
      var lid = caixa.dataset.id, m = moldeDoPainel('conectar', '');
      var op = m && um('.op[data-alvo="' + aspas(lid) + '"]', m.content);
      if(!op){ balancar(caixa); return true; }
      var chip = aberto && um('#rd-painel .op[data-alvo="' + aspas(lid) + '"]');
      if(chip){ chip.click(); return true; }
      var b = document.getElementById('rd-escolher');
      if(b && comPiloto()){ b.setAttribute('data-alvo', lid); b.click(); }
      return true;
    }
    document.addEventListener('click', function(ev){
      if(perto(ev, '#rd-fechar')){ fecharPeloUsuario(); return; }
      if(aCaixaEscolhe(ev)) return;
      var foraDoPainel = !!painelAberto && !perto(ev, '#rd-painel');
      if(foraDoPainel && !perto(ev, '.radio button, .radio input, .radio a, .radio [data-gesto]')){
        fecharPeloUsuario(); return;
      }
      var ir = perto(ev, '#rd-painel [data-aparelho][data-destino]');
      if(ir){ fecharPainel(); perguntar(moldeDe(ir.dataset.aparelho, ir.dataset.destino)); return; }
      var chip = perto(ev, '#rd-painel .op');
      if(chip){
        if(comPiloto()) return;
        todos('.op', chip.parentNode).forEach(function(o){ o.setAttribute('aria-pressed', 'false'); });
        chip.setAttribute('aria-pressed', 'true'); return;
      }
      if(perto(ev, '#rd-painel .escolha [data-gesto]') || perto(ev, '#rd-painel .achado .btn')){
        fecharPainel(); return;
      }
      var b;
      if((b = perto(ev, '.radio .soltar'))){
        if(b.classList.contains('apagado')) balancar(b); else abrirPainel('quem-vem', b.dataset.alvo);
        return;
      }
      if((b = perto(ev, '.radio .rotulo.vizinho'))){ abrirPainel('o-que-e', b.dataset.alvo); return; }
      if((b = perto(ev, '.radio .linha .menu-da-linha'))){
        abrirPainel('menu', b.dataset.alvo + '|' + b.dataset.lugar);
        return;
      }
      if((b = perto(ev, '.radio .linha .xis'))){
        if(!comPiloto()){ var aviso = b.closest('.linha'); if(aviso) aviso.remove(); }
        return;
      }
      if((b = perto(ev, '.radio .linha .tentar'))){
        if(b.dataset.abre) abrirPainel(b.dataset.abre, '');
        return;
      }
      if((b = perto(ev, '#rd-b-conectar'))){ abrirPainel('conectar', ''); return; }
      if((b = perto(ev, '.radio .cadeado[data-gesto="radio-procurar"]'))){
        if(!b.classList.contains('ligada') && !b.closest('#rd-painel')) abrirPainel('conectar', '');
        return;
      }
      if((b = perto(ev, '#rd-b-equilibrar'))){
        var s = um('.radio template.balao-molde');
        if(b.classList.contains('apagado') || !s || !perguntar(moldeDe(s.dataset.controle, s.dataset.destino)))
          balancar(b);
        return;
      }
      if((b = perto(ev, '.radio .lampada'))){
        var card = b.closest('.lugar'), velho = um('.balao', card);
        if(velho){ velho.remove(); return; }
        var t = um('.radio template.balao-molde[data-destino="' + aspas(b.dataset.alvo) + '"]');
        if(!t || b.classList.contains('apagado')){ balancar(b); return; }
        card.appendChild(t.content.cloneNode(true));
        var ok = um('.balao .ok', card); if(ok) window.__hefFocarSemDica(ok);
        return;
      }
      if((b = perto(ev, '.radio .balao .ok'))){
        var bal = b.closest('.balao');
        perguntar(moldeDe(b.dataset.alvo, bal.dataset.destino));
        bal.remove(); return;
      }
    });
    document.addEventListener('click', function(ev){
      var q = perto(ev, '.radio .linha .tipo-qual');
      if(q) todos('#tipo-do-aparelho .tipo-op').forEach(function(b){ b.dataset.alvo = q.dataset.alvo || ''; });
      if(perto(ev, '#tipo-do-aparelho .tipo-op')) location.hash = '';
    });
    document.addEventListener('click', function(ev){
      if(perto(ev, '.ferramentas .btn[aria-disabled="true"]')){ ev.preventDefault(); ev.stopImmediatePropagation(); }
    }, true);
    document.addEventListener('click', function(ev){
      var mover = perto(ev, '.dicas .cd-botao[data-destino]');
      if(mover) perguntar(moldeDe(mover.dataset.alvo, mover.dataset.destino));
    });
    document.addEventListener('keydown', function(ev){
      if(ev.key !== 'Enter' && ev.key !== ' ') return;
      var l = ev.target && ev.target.matches && ev.target.matches('.radio .linha[tabindex]') ? ev.target : null;
      if(!l) return;
      ev.preventDefault();
      if(ocupado()){ balancar(l); return; }
      abrirPainel('para-onde', l.dataset.id);
    });

    var caixa = null, idDaCaixa = '', ordemAntes = '';
    function ordemDasCaixas(){
      return todos('.radio .sala .lugar').map(function(l){ return l.dataset.id; }).join(' ');
    }
    function aCaixa(){
      if(caixa && !document.contains(caixa))
        caixa = um('.radio .sala .lugar[data-id="' + aspas(idDaCaixa) + '"]');
      return caixa;
    }
    document.addEventListener('dragstart', function(ev){
      var topo = perto(ev, '.radio .lugar-topo[draggable="true"]');
      if(!topo || perto(ev, '.radio .linha') || !ev.dataTransfer) return;
      if(perto(ev, '.radio .lugar-nome')){ ev.preventDefault(); return; }
      caixa = topo.closest('.lugar'); idDaCaixa = caixa.dataset.id; ordemAntes = ordemDasCaixas();
      ev.dataTransfer.setData('application/x-hef-caixa', idDaCaixa);
      ev.dataTransfer.effectAllowed = 'move';
      caixa.classList.add('arrastando');
    });
    document.addEventListener('dragover', function(ev){
      if(!caixa) return;
      var c = perto(ev, '.radio .sala .lugar'), eu = aCaixa();
      if(!c || !eu) return;
      ev.preventDefault();
      if(ev.dataTransfer) ev.dataTransfer.dropEffect = 'move';
      if(c === eu || c.parentNode !== eu.parentNode) return;
      var r = um('.lugar-topo', c).getBoundingClientRect();
      c.parentNode.insertBefore(eu, ev.clientX > r.left + r.width / 2 ? c.nextSibling : c);
    });
    document.addEventListener('drop', function(ev){
      if(caixa && perto(ev, '.radio .sala')) ev.preventDefault();
    });
    document.addEventListener('dragend', function(){
      if(!caixa) return;
      var eu = aCaixa(), antes = ordemAntes;
      caixa = null; idDaCaixa = ''; ordemAntes = '';
      if(eu) eu.classList.remove('arrastando');
      var agora = ordemDasCaixas(), b = document.getElementById('rd-reordenar');
      if(b && agora && agora !== antes){ b.value = agora; b.click(); }
    });

    function ocupado(){
      var e = um('.radio [data-campo="radio-ocupado"]');
      return !!(e && e.classList.contains('apagado'));
    }
    var escrevendo = null;
    document.addEventListener('mousedown', function(){
      var f = document.activeElement;
      escrevendo = f && f.classList.contains('nome') ? f : null;
    }, true);
    document.addEventListener('dragstart', function(ev){
      var l = perto(ev, '.radio .linha[draggable="true"]');
      if(!l || !ev.dataTransfer) return;
      if(escrevendo && l.contains(escrevendo)) return;
      if(l.contains(document.activeElement)) document.activeElement.blur();
      if(ocupado()){ ev.preventDefault(); balancar(l); return; }
      ev.dataTransfer.setData('text/plain', l.dataset.id);
      ev.dataTransfer.effectAllowed = 'move';
      l.classList.add('arrastando');
    });
    document.addEventListener('dragend', function(){
      todos('.radio .linha.arrastando').forEach(function(l){ l.classList.remove('arrastando'); });
    });
    document.addEventListener('dragover', function(ev){
      if(caixa) return;
      var c = perto(ev, '.radio .lugar');
      if(!c) return;
      ev.preventDefault();
      if(ev.dataTransfer) ev.dataTransfer.dropEffect = 'move';
      todos('.radio .lugar.alvo').forEach(function(l){ if(l !== c) l.classList.remove('alvo'); });
      c.classList.add('alvo');
    });
    document.addEventListener('dragleave', function(ev){
      var c = perto(ev, '.radio .lugar');
      if(c && !c.contains(ev.relatedTarget)) c.classList.remove('alvo');
    });
    document.addEventListener('drop', function(ev){
      if(caixa) return;
      var c = perto(ev, '.radio .lugar');
      if(!c) return;
      ev.preventDefault();
      c.classList.remove('alvo');
      var quem = ev.dataTransfer ? ev.dataTransfer.getData('text/plain') : '';
      if(quem) perguntar(moldeDe(quem, c.dataset.id));
    });

    var pedidosVistos = {};
    function olharOsPedidos(){
      todos('.radio template.pergunta-molde[data-pedido]').forEach(function(m){
        var k = m.dataset.pedido;
        if(pedidosVistos[k]) return;
        if(!document.getElementById('rd-pergunta').hidden) return;
        pedidosVistos[k] = true;
        perguntar(m);
      });
    }
    var chegados = {};
    function olharAsChegadas(){
      todos('.radio .lugar[data-chegou]').forEach(function(c){
        (c.dataset.chegou || '').split(' ').filter(Boolean).forEach(function(q){
          var k = c.dataset.id + '|' + q;
          if(chegados[k]) return;
          chegados[k] = true;
          if(painelAberto && painelAberto.tipo === 'conectar') fecharPainel();
          c.classList.add('recebeu');
          setTimeout(function(){ c.classList.remove('recebeu'); }, 900);
        });
      });
    }

    var ultimaTela = '';
    document.addEventListener('click', function(ev){
      if(!comPiloto() && perto(ev, '[data-gesto="entrada-face"],[data-gesto="entrada-pular"]'))
        location.hash = 'mapear-entrada-a-entrada-fim';
    }, true);
    window.addEventListener('hashchange', function(){
      if(location.hash === '#mapear-entrada-a-entrada' && !ultimaTela){
        var b = document.getElementById('rd-comecar');
        if(b){ b.dataset.alvo = ''; b.click(); }
      }
    });
    function seguirATela(){
      var el = um('[data-campo="entrada-tela"]');
      if(!el) return;
      var t = (el.getAttribute('data-tela') || '').trim();
      if(t === '\u2014') t = '';
      if(t === ultimaTela) return;
      var antes = ultimaTela; ultimaTela = t;
      if(t){ if(location.hash !== '#' + t) location.hash = t; }
      else if(antes && /^#mapear-entrada-a-entrada/.test(location.hash)) location.hash = '';
    }

    function olhar(){ olharOsPedidos(); olharAsChegadas(); seguirATela(); seguirOPainel(); }
    var raiz = document.getElementById('rd-secao');
    if(raiz && window.MutationObserver){
      new MutationObserver(olhar).observe(raiz, {subtree: true, childList: true,
        attributes: true, attributeFilter: ['data-tela', 'data-chegou']});
    }
    olhar();
  })();
  </script>
"""


from hefesto_dualsense4unix.integrations import entrada_a_entrada as _ee  # noqa: E402

_MP_CENA = _pacote08.campos_do_mapear({
    "estado": "porta",
    "porta": {"rotulo": "Entrada 3", "usb": "3.0", "hub": False, "storm": 0,
              "lugar_no_gabinete": "Traseira, a segunda de cima"},
    "portas": [{"nome": "Frente de cima", "numero": "1", "lugar_no_gabinete": "Frente"},
               {"nome": "", "numero": "2", "lugar_no_gabinete": "Frente"},
               {"nome": "Hub do monitor", "numero": "7", "lugar_no_gabinete": "Hub"}],
})
TELA_MAPEAR_PORTAS = f'''
<div class="tela-nova" id="mapear-portas">
  <div class="tn-cx mp-cx">
    <div class="tn-topo">
      <span class="tn-tit" data-dica="{DICA_DO_MAPEAR_PORTAS}">{MAPEAR_ENTRADAS}</span>
      <a class="tn-x" href="#" data-dica="Fechar">×</a>
    </div>
    <div class="tn-corpo mp" id="mp-forma">
      <p class="mp-diz"><i class="mp-luz" data-campo="mapear-estado" data-hef-alvo="atributo" data-hef-atributo="data-estado" data-estado="{_MP_CENA["mapear-estado"]}"></i><span data-campo="mapear-diz">{_MP_CENA["mapear-diz"]}</span></p>
      <div class="mp-duas">
        <div class="mp-esq">
          <div class="mp-rot">O que o Hefesto mediu</div>
          <div class="mp-porta" data-campo="mapear-porta" data-hef-alvo="html">{_MP_CENA["mapear-porta"]}</div>
          <div class="mp-campos">
            <label><span class="mp-rot">Nome da entrada</span><input type="text" data-linha="nome" maxlength="{MAXIMO_DO_NOME_DA_ENTRADA}" placeholder="Ex.: Frente, a de cima"></label>
            <label><span class="mp-rot">Lugar</span><select data-linha="lugar"><option value="">Escolha o lugar</option>{"".join(f'<option value="{_ee.identificador_do_lugar(l)}">{l}</option>' for l in _ee.LUGARES_DA_PORTA)}</select></label>
          </div>
        </div>
        <div class="mp-dir">
          <div class="mp-rot">Já mapeadas</div>
          <ul class="mp-casas" data-campo="mapear-lista" data-hef-alvo="html">{_MP_CENA["mapear-lista"]}</ul>
          <p class="mp-conta" data-campo="mapear-conta">{_MP_CENA["mapear-conta"]}</p>
        </div>
      </div>
    </div>
    <div class="tn-rod">
      <a class="btn" href="#">Terminar</a>
      <button class="btn principal" data-gesto="mapear-gravar" data-hef-forma="mp-forma">Salvar e ir para a próxima</button>
      <button hidden id="mp-comecar" data-gesto="mapear-comecar"></button>
      <button hidden id="mp-parar" data-gesto="mapear-parar"></button>
    </div>
  </div>
</div>
<script>
  (function(){{
    var aberto = false;
    function seguir(){{
      var agora = location.hash === '#mapear-portas';
      if(agora === aberto || !(window.__hef && window.__hef.ouvindo)) return;
      aberto = agora;
      var b = document.getElementById(agora ? 'mp-comecar' : 'mp-parar');
      if(b) b.click();
    }}
    window.addEventListener('hashchange', seguir);
    window.addEventListener('hef-ouvindo', seguir);
    seguir();
  }})();
</script>
'''

SEM_LUGAR = [(esp, no) for esp, no, em in CENSO if not em]

VAGAS_NO_DESENHO = (sum(len(ns) for _n, ns in FACES) + len(EXTENSAO)
                    - len(ONDE_ESTA))
CONECTORES_QUE_NINGUEM_ALCANCA = 2
EM_PE_TOTAL = VAGAS_NO_DESENHO + CONECTORES_QUE_NINGUEM_ALCANCA

PENEIRA = ""


def cerimonia(ident, pergunta, contador, quem, botoes, dica, rodape):
    return f'''
<div class="tela-nova" id="{ident}">
  <div class="tn-cx">
    <div class="tn-topo">
      <span class="tn-tit" data-dica="{dica}">{MAPEAR_UMA_A_UMA}</span>
      <a class="tn-x" href="#" data-dica="Fechar" data-gesto="entrada-parar">×</a>
    </div>
    <div class="tn-corpo">
      {f'<div class="tn-frase">{PENEIRA}</div>' if PENEIRA else ""}
      <div class="moldura">
        <div class="ce-cartao">
          <span class="ce-perg">{pergunta}</span>
          <span class="ce-cont" data-campo="entrada-contador" data-hef-alvo="html">{contador}</span>
          <span class="ce-quem" data-campo="entrada-quem" data-hef-alvo="html">{quem}</span>
        </div>
        <div class="ce-botoes">{botoes}</div>
      </div>
    </div>
    <div class="tn-rod">
      {rodape}
    </div>
  </div>
</div>
'''


JA_CHEGA = (f'<a class="btn" href="#" data-gesto="entrada-parar" data-dica="Fecha a janela na hora, '
            f'sem confirmação e sem resumo. Nada se perde: cada resposta já foi ao disco.">'
            f'{CALIB["ROTULO_JA_CHEGA"]}</a>')

TELA_SENTADA = cerimonia(
    "mapear-entrada-a-entrada",
    CALIB["PERGUNTA_SENTADA"],
    _pacote08.contador_da_cerimonia(1, len(SEM_LUGAR))
    + f' <span class="pt">·</span> {CALIB["SEM_SAIR_DA_CADEIRA"]}',
    f'{SEM_LUGAR[0][0]} <span class="pt">·</span> <code>{SEM_LUGAR[0][1]}</code>',
    "".join(
        f'<button class="btn{" foco" if i == 0 else ""}" data-gesto="entrada-face" '
        f'value="{_ee.identificador_do_lugar(f)}" data-dica="Cria uma entrada nesta face para este '
        f'aparelho e para o que estiver pendurado nele. Gravado na hora.">{f}</button>'
        for i, f in enumerate(_ee.FACES)),
    "A pergunta é sobre a entrada, não sobre o aparelho",
    f'<button class="btn" data-gesto="entrada-pular" data-dica="Pula esta entrada, sem gravar '
    f'nada e sem perguntar de novo.">{CALIB["ROTULO_NAO_SEI"]}</button>\n      {JA_CHEGA}')

TELA_FIM = cerimonia(
    "mapear-entrada-a-entrada-fim",
    CALIB["FIM_DA_FASE_SENTADA"],
    "",
    "",
    f'<button class="btn foco" data-gesto="entrada-levantar" data-dica="Guarda a leitura '
    f'de agora como referência e entra na fase em pé. É a única porta para a fase em pé.">'
    f'{CALIB["ROTULO_VOU_MOSTRAR"]}</button>'
    f'<a class="btn" href="#" data-gesto="entrada-parar" data-dica="Fecha a janela. Mesmo destino do “{CALIB["ROTULO_JA_CHEGA"]}”.">'
    f'{CALIB["ROTULO_DEIXAR_PARA_DEPOIS"]}</a>',
    "Falta marcar as entradas vazias",
    JA_CHEGA)

TELA_EM_PE = cerimonia(
    "mapear-entrada-a-entrada-em-pe",
    ENCAIXE_CURTO,
    _pacote08.contador_da_cerimonia(1, EM_PE_TOTAL),
    CALIB["PROCURANDO"],
    f'<button class="btn foco" data-gesto="entrada-nao-alcanco" data-dica="Tira esta entrada da '
    f'conta de vez: não vira dívida, não vira aviso, e o Hefesto não volta a perguntar. Isso '
    f'diminui o total do contador, não o feito.">{CALIB["ROTULO_NAO_ALCANCO"]}</button>',
    "Encaixe o DualSense com o cabo numa entrada vazia",
    JA_CHEGA)


CSS += CSS_DA_SECAO_DO_RADIO

MIOLO = f'''{TABELA_DAS_CORES}

    <div class="quadro" id="gc-secao">
      <input class="abre" type="checkbox" id="cx8-2" checked>
      <div class="quadro-topo">
        <label class="quadro-titulo" for="cx8-2" data-dica="Dicas ao lado, um cartão por controle embaixo">Gestão de controles</label>
        <div class="dicas-da-conexao" data-campo="{CAMPO_DAS_DICAS}" data-hef-alvo="html">{DICAS_DA_CENA}</div>
      </div>
      <div class="quadro-corpo">
        <input type="radio" name="gc" id="gc-todos" class="gc-r"
               data-campo="alvo-aberto" data-hef-alvo="marcado">
{chr(10).join(f"""        <input type="radio" name="gc" id="gc-{c["pref"]}" class="gc-r"
               data-campo="alvo-aberto" data-hef-alvo="marcado"{" checked" if c["alvo"] else ""}>"""
              for c in MESA)}
        {monta_ressalva("sem-driver")}
        {monta_ressalva("radio-fragil")}
        <div class="gc">
{chr(10).join(linha_do_controle(c) for c in MESA)}
          <div class="ext-vaga" data-campo="externos-lista" data-hef-alvo="html"><i class="nada"></i></div>
          <div class="ext-vaga" data-campo="extensoes-lista" data-hef-alvo="html"><i class="nada"></i></div>
        </div>
        {_pacote08.html_do_diagnostico(CENA_DO_RADIO)}
        <div class="ferramentas">
          <a class="btn" href="#mapear-portas" data-dica="{MAPEAR_ENTRADAS} — ligue o DualSense em cada entrada, uma por vez; o nome e o lugar são opcionais">
            <svg class="i" aria-hidden="true"><use href="#rd-mapa"/></svg> {MAPEAR_ENTRADAS}</a>
          {_pacote08.botao_do_usar_como(CENA_DO_RADIO)}
          <a class="btn" href="mapa-do-controle.html" data-dica="O mapa do controle — abre aqui, na janela">
            <svg class="i ds" aria-hidden="true"><use href="#rd-ds"/></svg> Mapa do controle</a>
          <a class="btn" href="mapa-das-portas.html" data-dica="O mapa das conexões: cada entrada do computador, o que está ligado ali e o que mudar">
            <svg class="i" aria-hidden="true"><use href="#rd-hub"/></svg> Mapa das conexões</a>
        </div>
      </div>
    </div>

    <div class="quadro radio" id="rd-secao" data-aba="mapa">
      <input class="abre" type="checkbox" id="cx8-3" checked>
      <div class="quadro-topo cab">
        <label class="quadro-titulo" for="cx8-3">Rádio e adaptadores</label>
        <div class="rd-abas" role="tablist" aria-label="Rádio e adaptadores">
          <button class="rd-aba" type="button" role="tab" data-aba="mapa" aria-selected="true" aria-controls="rd-mapa-do-ar">Mapa do ar</button>
          <button class="rd-aba" type="button" role="tab" data-aba="adaptadores" aria-selected="false" aria-controls="rd-sala" tabindex="-1">Adaptadores
            <span class="rd-quantos" data-campo="radio-quantos">{CAMPOS_DO_RADIO["radio-quantos"]}</span></button>
        </div>
        <div class="direita">
          {LEGENDA_DAS_FAIXAS}
          <span class="so-com-dois{" some" if CAMPOS_DO_RADIO["radio-um-so"] else ""}" data-campo="radio-um-so" data-hef-alvo="classe" data-hef-classe="some" data-hef-quando="sim">
            <button class="btn" id="rd-b-equilibrar" data-gesto="equilibrar-radio" data-campo="radio-ocupado" data-hef-alvo="classe" data-hef-classe="apagado" data-dica="Move um controle por vez">
              <svg class="i" aria-hidden="true"><use href="#rd-equilibrar"/></svg> Equilibrar</button>
          </span>
          <button class="btn principal" id="rd-b-conectar" data-gesto="conectar-aparelho" data-dica="Procura e conecta um aparelho novo">
            <svg class="i" aria-hidden="true"><use href="#rd-mais"/></svg> Conectar</button>
        </div>
      </div>
      <div class="quadro-corpo">
        <div class="espectro" id="rd-mapa-do-ar" role="tabpanel" aria-label="Mapa do ar">
          <div class="pistas" data-campo="espectro-canais" data-hef-alvo="html">{CAMPOS_DO_RADIO["espectro-canais"]}</div>
        </div>

        <div class="sala" id="rd-sala" role="tabpanel" aria-label="Adaptadores" data-campo="radio-sala" data-hef-alvo="html">{SALA_DO_DESENHO}</div>
        {OPCOES_DA_FALTA}
        <button hidden id="rd-reordenar" data-gesto="adaptador-reordenar" value=""></button>
        <button hidden id="rd-escolher" data-gesto="escolher-adaptador" data-alvo=""></button>
        <button hidden id="rd-parar" data-gesto="radio-procurar" data-modo="parar"></button>
        <div class="moldes" data-campo="radio-moldes" data-hef-alvo="html">{CAMPOS_DO_RADIO["radio-moldes"]}</div>

        <div class="entradas" hidden>
          <button hidden id="rd-comecar" data-gesto="entrada-comecar" data-alvo=""></button>
          <i hidden data-campo="entrada-tela" data-hef-alvo="atributo" data-hef-atributo="data-tela"></i>
        </div>

        <div class="veu" id="rd-veu-pergunta"></div>
        <div class="caixa-pergunta" id="rd-pergunta" role="alertdialog" aria-modal="true" aria-labelledby="rd-pergunta-diz" hidden>
          <p class="diz" id="rd-pergunta-diz"></p>
          <div class="botoes">
            <button class="btn cancelar" id="rd-pergunta-nao" data-gesto="cancelar-mudanca">Cancelar</button>
            <button class="btn outro" id="rd-pergunta-outro" data-gesto="ligar-mesmo-assim" hidden></button>
            <button class="btn confirma" id="rd-pergunta-sim" data-gesto="confirmar-mudanca"></button>
          </div>
        </div>
        <div class="painel-trilho">
        <aside class="painel" id="rd-painel" aria-hidden="true" inert role="dialog" aria-labelledby="rd-painel-titulo">
          <div class="painel-cab">
            <span class="pulso" id="rd-pulso"></span>
            <h2 id="rd-painel-titulo"></h2>
            <button class="btn so-icone fechar" id="rd-fechar" data-dica="Fechar">
              <svg class="i" aria-hidden="true"><use href="#rd-sair"/></svg></button>
          </div>
          <div id="rd-painel-corpo"></div>
        </aside>
        </div>
      </div>
    </div>
{SPRITE_DO_RADIO}
{SPRITE_DOS_EXTERNOS}
{SCRIPT_DA_SECAO_DO_RADIO}
{SCRIPT_DAS_FAIXAS}
{SCRIPT_DO_LETREIRO}
'''


if __name__ == "__main__":
    import os
    import shutil
    import tempfile

    _real = onde.saida()
    _prova = pathlib.Path(tempfile.mkdtemp(prefix="hefesto-prova-08-"))
    for _vizinha in _real.glob("*.html"):
        shutil.copy2(_vizinha, _prova / _vizinha.name)
    os.environ[onde._DESVIO] = str(_prova)
    n = monta("08-conexoes", "Conexões", MIOLO, CSS)

    p = onde.pagina("08-conexoes.html")
    x = p.read_text()
    MARCA = FIM_DA_ABA
    if MARCA not in x:
        raise SystemExit("ERRO: a marca da legenda mudou no fim.html")
    TELAS = "\n".join(t.strip() for t in (TELA_MAPEAR,
                                             _pacote08.html_do_acionador(CENA_DO_RADIO,
                                                                         _desenhos_do_acionador()), _pacote08.html_do_teste(CENA_DO_RADIO, _desenho_do_acionador()),
                                             _pacote08.html_da_grade_de_tipos(),
                                             _pacote08.html_da_descoberta(
                                                 _pacote08.campos_da_descoberta(CENA_DO_RADIO),
                                                 svg_em_url(GIRO_DO_ANALOGICO)),
                                             TELA_SENTADA,
                                             TELA_FIM, TELA_EM_PE, TELA_MAPEAR_PORTAS))
    x = x.replace(MARCA, TELAS + "\n\n" + MARCA, 1)

    onde.gravar("08-conexoes.html", x)


    _HTML = onde.pagina("08-conexoes.html").read_text()
    _falhas = []


    def _exigir(cond, queixa):
        if not cond:
            _falhas.append(queixa)


    def _dentro_do_acordeao(doc: str) -> str:
        marca = '<div class="gc">'
        inicio = doc.find(marca)
        if inicio < 0:
            return ""
        profundidade = 0
        i = inicio
        while i < len(doc):
            abre = doc.find("<div", i)
            fecha = doc.find("</div>", i)
            if fecha < 0:
                return doc[inicio:]
            if 0 <= abre < fecha:
                profundidade += 1
                i = abre + 4
                continue
            profundidade -= 1
            if profundidade == 0:
                return doc[inicio:fecha + 6]
            i = fecha + 6
        return doc[inicio:]


    _ABRE = re.findall(r'<input class="abre" type="(\w+)"(?: name="([^"]*)")?', _HTML)
    _exigir(len(_ABRE) == 2, f"não são 2 seções que expandem, e sim {len(_ABRE)}")
    _exigir(all(t == "checkbox" and not n for t, n in _ABRE),
            "as seções voltaram a se excluir: desde a escolha de 14/12/2026 a Gestão de "
            "controles e o Rádio e adaptadores abrem e fecham cada uma pela própria seta")
    _exigir(len(re.findall(r'<input class="abre" type="checkbox" id="cx8-[23]" checked>', _HTML)) == 2,
            "uma das duas seções não nasce aberta (escolha de 14/12/2026)")

    _DICAS = _HTML.count('data-campo="dicas" data-hef-alvo="html"')
    _exigir(_DICAS == 1,
            f"as dicas têm {_DICAS} endereços e o produto repinta UM — o exame de frases e a "
            "«Sugestão de Conexão» saíram, e o cartão que ficar fora do campo nunca é pintado")
    _CARTOES = _HTML.count('<section class="cartao-dica ')
    _exigir(_CARTOES <= _dicas.CARTOES_VISIVEIS,
            f"o desenho tem {_CARTOES} cartões de dica; a fileira mostra {_dicas.CARTOES_VISIVEIS}, "
            "sem «mais N»")
    _LETREIRO = _HTML.split(".letreiro{", 1)[1].split(".cartao-dica{", 1)[0]
    _exigir(not re.search(r"animation|will-change", _LETREIRO),
            "o letreiro voltou a andar sem fim: ele dá uma volta e para, e parado não pede camada")
    _exigir("var(--red)" not in _LETREIRO, "o letreiro dos avisos ficou vermelho")

    _MARCADOS = _HTML.count('data-campo="alvo-aberto" data-hef-alvo="marcado"')
    _exigir(len(MESA) + 1 == _MARCADOS,
            f"são {_MARCADOS} rádios do acordeão com endereço e a mesa tem "
            f"{len(MESA)} lugares mais o 'todos' — a lista do alvo é distribuída "
            "por POSIÇÃO, e um endereço a menos aponta o controle errado")
    _exigir(_HTML.count('data-hef-alvo="marcado" checked') <= 1,
            "mais de um rádio do acordeão nasce `checked` — o desenho não pode "
            "afirmar dois alvos de saída ao mesmo tempo")

    for _campo in ("sem-driver", "radio-fragil"):
        _exigir(_HTML.count(f'class="ressalva" data-campo="{_campo}"') == 1,
                f"a linha de ressalva `{_campo}` não está na página — o dono da "
                f"frase existe no produto e a tela volta a não ter onde escrevê-la")

    _exigir(_HTML.count('data-campo="externos-lista" data-hef-alvo="html"') == 1,
            "os controles que o Hefesto só vê ficaram sem endereço — o dono da "
            "frase existe no produto (`home_actions._format_external_title` e as "
            "duas irmãs) e a tela volta a não ter onde escrevê-la")
    _exigir('data-campo="externos-lista"' in _dentro_do_acordeao(_HTML),
            "o bloco dos externos saiu de dentro do acordeão dos controles — "
            "a escolha foi o MESMO frame em 06/09/2026, e a ressalva à parte é "
            "a maquete recusada")
    _exigir(".gc .ext-vaga{display:contents}" in _HTML,
            "a vaga dos externos deixou de ser `display:contents` — as linhas "
            "voltam a empilhar dentro de um item só do acordeão")

    _exigir(_HTML.count('data-campo="extensoes-lista" data-hef-alvo="html"') == 1
            and 'data-campo="extensoes-lista"' in _dentro_do_acordeao(_HTML),
            "os aparelhos das extensões ficaram sem endereço, ou fora da moldura dos controles")
    _exigir("ext-acessorio" not in re.sub(r"<style\b.*?</style>", "", _HTML, flags=re.S),
            "um aparelho de extensão nasceu no desenho — a tela estaria afirmando um aparelho "
            "que nenhuma extensão publicou")
    _exigir('class="ext-linha"' not in _HTML,
            "uma linha de controle externo nasceu no desenho — a tela estaria "
            "afirmando um aparelho que ninguém mediu")

    _exigir(".quadro:has(> input.abre) .quadro-topo{padding-bottom:11px}" in _HTML,
            "o rótulo das seções que expandem perdeu o respiro de baixo — volta a "
            "1px contra os 12 de cima, que é o que as duas fotos mostraram")

    _exigir("class=\"" + "ajuda" not in _HTML and "cd-" + "info" not in _HTML,
            "a aba Conexões voltou a ter um «?» ou um «i»: a dica mora no hover do título")
    _FORA = [c for c in MESA if not c.get("conectado", True)]
    _exigir(_HTML.count('<span class="sep">•</span>Desconectado</span>') == len(_FORA),
            "o lugar vazio da Gestão não diz «P N • Desconectado»: é o desenho de 14/10 (q4B)")
    for _c in _FORA:
        _exigir(rotulo(_c) not in _HTML,
                f"o rótulo de mesa do Player {_c['jogador']} continua na tela — ele não está na mesa")

    _CAMPO = re.compile(r'data-campo="([^"]*)"')


    def _campos_do_lugar(pref: str) -> set[str]:
        marca = f'data-controle="{pref}"'
        achado = _HTML.find(marca)
        if achado < 0:
            return set()
        inicio = _HTML.rfind("<div", 0, achado)
        profundidade, i = 0, inicio
        while i < len(_HTML):
            abre, fecha = _HTML.find("<div", i), _HTML.find("</div>", i)
            if fecha < 0:
                break
            if 0 <= abre < fecha:
                profundidade += 1
                i = abre + 4
                continue
            profundidade -= 1
            if profundidade == 0:
                return set(_CAMPO.findall(_HTML[inicio:fecha + 6]))
            i = fecha + 6
        return set()


    _LUGARES = [c["pref"] for c in MESA]
    _CAMPOS_POR_LUGAR = {p: _campos_do_lugar(p) for p in _LUGARES}
    for _p, _campos in _CAMPOS_POR_LUGAR.items():
        _exigir(bool(_campos),
                f"o cartão do {_p} não tem `data-campo` nenhum — ou ele sumiu da "
                "página, ou o `data-controle` dele saiu do `<div>` que a régua "
                "abre. Nos dois casos o produto não tem por onde escrever nele")
    _REFERENCIA = _CAMPOS_POR_LUGAR[_LUGARES[0]]
    for _p in _LUGARES[1:]:
        _falta = sorted(_REFERENCIA - _CAMPOS_POR_LUGAR[_p])
        _sobra = sorted(_CAMPOS_POR_LUGAR[_p] - _REFERENCIA)
        _exigir(not _falta,
                f"o cartão do {_p} não tem os campos {', '.join(_falta)} que o "
                f"{_LUGARES[0]} tem. Quando esse controle chegar, o piloto vai "
                "escrever no vazio — foi o que se viu em 07/09 com quatro "
                "DualSense na mesa e dois na tela")
        _exigir(not _sobra,
                f"o cartão do {_p} tem os campos {', '.join(_sobra)} que o "
                f"{_LUGARES[0]} não tem. O conjunto é IGUAL, não maior: um campo "
                "só num lugar é a segunda grafia do mesmo fato")

    _inicio_da_gestao = _HTML.index('id="cx8-2"')
    _topo_da_gestao = _HTML[_inicio_da_gestao:_HTML.index('class="quadro-corpo"', _inicio_da_gestao)]
    _exigir('class="conta"' not in _topo_da_gestao,
            "o cabeçalho da Gestão voltou a ter o carimbo ou a contagem no canto")

    _exigir('data-campo="dicas"' in _topo_da_gestao,
            "o letreiro saiu da linha do título da Gestão: é o desenho de 21/12/2026 (opção 2)")

    _SECAO = _HTML[_HTML.index('id="rd-secao"'):_HTML.index("window.__hefRadio")]
    _EMITIDOS = set(_pacote08.campos_da_secao(CENA_DO_RADIO)) | {
        "entrada-tela", "entrada-contador", "entrada-quem"}
    _NA_PAGINA = set(re.findall(r'data-campo="([^"]+)"', _HTML))
    for _campo in sorted(_EMITIDOS - _NA_PAGINA):
        _exigir(False, f"o pacote emite `{_campo}` e a página não tem onde pintá-lo")
    _DA_SECAO = set(re.findall(r'data-campo="([^"]+)"', _SECAO))
    for _campo in sorted(_DA_SECAO - _EMITIDOS - {"hz-movimento", "hz-voz", "hz-nivel",
                                                  "hz-dica"}):
        _exigir(False, f"a seção tem o endereço `{_campo}` e o pacote não o emite")
    _ANCORAS = re.findall(r'<a [^>]*href="#(mapear-[\w-]+)"[^>]*>', _HTML)
    for _a in re.findall(r'<a [^>]*href="#mapear-entrada(?:s|-a-entrada)"[^>]*>', _HTML):
        _exigir("data-gesto" not in _a, f"uma âncora das telas ganhou gesto: {_a[:90]}")
    _GESTOS = set(re.findall(r'data-gesto="([^"]+)"', _HTML))
    for _g in sorted(_GESTOS & set(_ANCORAS)):
        _exigir(False, f"o gesto `{_g}` tem o nome de uma âncora — dois nomes para um ato")
    _exigir(re.findall(r'role="tab" data-aba="(\w+)" aria-selected="(\w+)"', _SECAO)
            == [("mapa", "true"), ("adaptadores", "false")],
            "o Rádio perdeu as abas «Mapa do ar» (a que nasce aberta) e «Adaptadores»: é o desenho de 21/12/2026")
    _exigir("fatia" not in _SECAO.lower(), "a palavra «fatia» chegou à seção do rádio")
    _exigir(_HTML.count('id="rd-secao"') == 1 and _HTML.count('<symbol id="rd-ds"') == 1,
            "a seção ou o sprite do rádio saiu repetido")

    if _falhas:
        raise SystemExit("ERRO em 08-conexoes — decisão desfeita:\n  "
                         + "\n  ".join(f"- {f}" for f in _falhas))

    print(f"08-conexoes: OK, {n} divs · 5 telas novas "
          f"(1 do desenho + {3} da cerimônia + o Mapear) · 2 seções abertas · "
          f"{len(CONECTADOS)} na mesa + {len(_FORA)} desconectado(s)")
    shutil.copyfile(_prova / "08-conexoes.html", _real / "08-conexoes.html")
    shutil.rmtree(_prova)
