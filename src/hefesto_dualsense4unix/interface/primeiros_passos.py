#!/usr/bin/env python3
from __future__ import annotations

import html
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from hefesto_dualsense4unix.integrations.arranjo_da_mesa import julgar_o_controle_no_cabo
from hefesto_dualsense4unix.integrations.entrada_a_entrada import (
    FACE_ESCRIVANINHA,
    LUGAR_FRENTE,
    LUGAR_HUB,
    LUGAR_LATERAL,
    LUGAR_MONITOR,
    LUGAR_OUTRO,
    LUGAR_TOPO,
    LUGAR_TRASEIRA,
    LUGARES_DA_PORTA,
    identificador_do_lugar,
)
from hefesto_dualsense4unix.integrations.registro_da_instalacao import (
    GRAVADA,
    REGRAS,
    Registro,
)
from hefesto_dualsense4unix.utils.rotulo_da_entrada import MAXIMO_DO_NOME_DA_ENTRADA, rotulo

PAGINA = "primeiros-passos.html"
BASE = "01-jogar.html"
ID_DA_CAIXA = "hef-passos"
ID_DA_PAGINA = "hef-passos-pagina"
TITULO = "Primeiros passos"
VOLTA = "Sistema › Primeiros passos"
MAPA = "Conexões › Mapa das conexões"
PASSOS = ("Permissões", "Atualizações", "Entradas USB", "Pronto")
CANAIS = (("publicado", "Publicada", "A versão assinada mais nova"),
          ("dev", "Em teste", "O que acabou de entrar, antes de ser publicado"))

DICA_DA_REGRA = "Regra de administrador gravada pela instalação; o desinstalar a remove"
DICA_DA_FALTA = "A instalação com a senha de administrador grava esta parte"
SEM_SENHA = {
    "bt-ponte": "Mover um controle entre adaptadores Bluetooth",
    "placa": "Manter a placa de vídeo acordada durante o jogo",
    "atualizador": "Instalar as peças do sistema que uma atualização pede",
}
REINICIO_NA_TELA = {
    "o grupo hefesto (o acesso ao controle virtual)": "o grupo do Hefesto",
    "a economia de energia do Wi-Fi de volta ao padrão da distro":
        "a economia de energia do Wi-Fi",
    "a economia de energia do Wi-Fi desligada de vez (o NetworkManager lê o conf no boot)":
        "a economia de energia do Wi-Fi",
    "a linha de comando do kernel (usbcore: o microfone do DualSense no cabo e o autosuspend)":
        "a correção do microfone pelo cabo",
    "o driver dos controles Nintendo (hid-nintendo)": "os controles da Nintendo",
    "o uhid com contrapressão": "o DualSense virtual",
    "o driver do DualSense (hid-playstation)": "o DualSense pelo cabo e pelo Bluetooth",
    "a função HID dos pads USB virtuais (usb_f_hid)": "os controles virtuais pelo cabo",
    "o driver do Wi-Fi USB (rtw88_usb)": "o Wi-Fi USB",
    "o modo desempenho (a NVIDIA, o áudio e o PCIe só mudam no próximo boot)":
        "o modo desempenho",
}
ESTADOS_DAS_ENTRADAS = ("esperando", "porta", "calada")
NENHUMA = '<li class="vazio">Nenhuma ainda.</li>'
VOLTAR = f'<a class="voltar" href="{BASE}">← Voltar</a>'
DICA_DA_USB_C = "USB-C"
DICA_DA_CARGA = "O computador carrega por esta entrada"
SUFIXO_DO_LADO = " do gabinete"
SELO_DO_LUGAR = {
    LUGAR_FRENTE: "Frente", LUGAR_TRASEIRA: "Atrás", LUGAR_TOPO: "Topo", LUGAR_LATERAL: "Lateral",
    LUGAR_HUB: "Hub", LUGAR_MONITOR: "Monitor", FACE_ESCRIVANINHA: "Escrivaninha", LUGAR_OUTRO: "Outro",
}
DIZ_DAS_ENTRADAS = {
    "esperando": "Encaixe o controle numa entrada que ainda não foi medida.",
    "porta": "Entrada medida. Dê um nome e diga onde fica.",
    "calada": "Nada chegou desta entrada.",
}


@dataclass(frozen=True)
class Linha:
    v: str
    texto: str
    estado: str
    dica: str


@dataclass(frozen=True)
class Entradas:
    estado: str = "esperando"
    porta: str = ""
    lista: str = ""
    conta: str = ""
    marca: str = ""
    medidas: int = 0


@dataclass(frozen=True)
class Vista:
    prontas: tuple[Linha, ...]
    sem_senha: tuple[Linha, ...]
    reinicio: tuple[str, ...] = ()
    pulados: int = 0
    sozinho: bool = False
    dias: int = 7
    canal: str = "publicado"
    extensoes: str = ""
    entradas: Entradas = field(default_factory=Entradas)
    passo: int = 1


def reinicio_na_tela(itens: list[str] | tuple[str, ...]) -> tuple[str, ...]:
    fora: list[str] = []
    for item in itens:
        texto = REINICIO_NA_TELA.get(item) or item.split(" (", 1)[0].strip()
        if texto and texto not in fora:
            fora.append(texto)
    return tuple(fora)


def _pronta(sim: bool, texto: str, dica: str) -> Linha:
    return Linha("ok", texto, "Pronto", dica) if sim else Linha("mudo", texto, "Falta",
                                                                 DICA_DA_FALTA)


def vista_do_registro(registro: Registro, boot: str, **resto: object) -> Vista:
    pendente = registro.reinicio_pendente(boot)
    grupo = registro.grupo
    if grupo == "reiniciar" and not pendente:
        grupo = "pronto"
    linha_do_grupo = {
        "pronto": Linha("ok", "A sua conta no grupo do Hefesto", "Pronto",
                        "O grupo libera o controle virtual e o diário do rádio"),
        "reiniciar": Linha("espera", "A sua conta no grupo do Hefesto", "Depois de reiniciar",
                           "O grupo libera o controle virtual e o diário do rádio; vale na "
                           "próxima sessão"),
    }.get(grupo, Linha("mudo", "A sua conta no grupo do Hefesto", "Falta", DICA_DA_FALTA))
    prontas = (
        _pronta(registro.cabo, "O controle pelo cabo e pelo Bluetooth",
                "Regras do sistema que deixam o Hefesto abrir o DualSense sem senha de "
                "administrador"),
        _pronta(registro.virtual, "O controle virtual que o jogo vê",
                "Um gamepad virtual por jogador, criado pelo Hefesto"),
        linha_do_grupo,
    )
    sem_senha = tuple(
        Linha("ok", SEM_SENHA[r], "Sem senha", DICA_DA_REGRA)
        if registro.regras.get(r) == GRAVADA else Linha("mudo", SEM_SENHA[r], "Pede a senha",
                                                        DICA_DA_FALTA)
        for r in REGRAS)
    return Vista(prontas=prontas, sem_senha=sem_senha, reinicio=reinicio_na_tela(pendente),
                 pulados=len(registro.pulados), **resto)  # type: ignore[arg-type]


CSS = """
.hp{font-family:'Space Grotesk',system-ui,sans-serif;color:var(--fg)}
.hp *{box-sizing:border-box}
.hp .bv-veu{position:fixed;inset:0;z-index:60;background:rgba(9,10,15,.72);display:flex;
  align-items:center;justify-content:center}
.hp .bv-cx{width:780px;max-width:94vw;background:var(--panel);border-radius:11px;
  border:1px solid var(--border-forte);box-shadow:0 26px 70px rgba(0,0,0,.62);display:flex;
  flex-direction:column;max-height:min(717px,calc(100vh - 40px))}
.hp .bv-topo{display:flex;align-items:center;gap:9px;padding:14px 18px 0;flex:none}
.hp .bv-tit{font-size:var(--letra-3);font-weight:600;color:var(--purple)}
.hp .bv-x{margin-left:auto;width:26px;height:26px;border-radius:6px;border:1px solid var(--border-forte);
  color:var(--fg);font:inherit;font-size:var(--letra-3);background:transparent;cursor:pointer;display:flex;
  align-items:center;justify-content:center}
.hp .bv-x:hover{border-color:var(--fg)}
.hp .bv-corpo{padding:11px 18px 16px;display:flex;flex-direction:column;gap:12px;min-height:0;
  flex:1 1 auto;overflow-y:auto}
.hp .bv-trilha{display:flex;gap:6px;padding:12px 18px 0;flex:none}
.hp .bv-trilha button{flex:1;display:flex;align-items:center;gap:7px;height:30px;padding:0 10px;
  border-radius:7px;border:1px solid var(--border-sutil);background:transparent;
  color:var(--texto-suave);font:inherit;font-size:var(--letra-1);cursor:pointer;min-width:0;white-space:nowrap}
.hp .bv-trilha button .n{width:18px;height:18px;border-radius:50%;border:1px solid currentColor;
  display:flex;align-items:center;justify-content:center;font-size:var(--letra-1);flex:none}
.hp .bv-trilha button.feito{color:var(--green)}
.hp .bv-trilha button.agora{border-color:var(--purple);background:var(--sel-bg);color:var(--fg);
  font-weight:600}
.hp .bv-parte{display:none;flex-direction:column;gap:10px;min-height:0}
.hp .bv-cx[data-passo="1"] .bv-parte[data-parte="1"],.hp .bv-cx[data-passo="2"] .bv-parte[data-parte="2"],
.hp .bv-cx[data-passo="3"] .bv-parte[data-parte="3"],.hp .bv-cx[data-passo="4"] .bv-parte[data-parte="4"]{display:flex}
.hp .bv-diz{margin:0;font-size:var(--letra-2);font-weight:600;color:var(--fg)}
.hp .bv-sub{margin:0;font-size:var(--letra-1);color:var(--texto-suave);line-height:1.5}
.hp .bv-rot{font-size:var(--letra-1);font-weight:600;color:var(--rot-campo)}
.hp .bv-lista{list-style:none;margin:0;padding:0;border-top:1px solid var(--border-sutil)}
.hp .bv-lista li{display:flex;align-items:center;gap:9px;min-height:28px;font-size:var(--letra-1);
  color:var(--fg);border-bottom:1px solid var(--border-sutil);min-width:0}
.hp .bv-lista li .g{width:16px;flex:none;text-align:center;font-weight:700}
.hp .bv-lista li .t{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hp .bv-lista li .e{margin-left:auto;flex:none;font-weight:600;white-space:nowrap}
.hp .bv-lista li[data-v="ok"] .g,.hp .bv-lista li[data-v="ok"] .e{color:var(--green)}
.hp .bv-lista li[data-v="espera"] .g,.hp .bv-lista li[data-v="espera"] .e{color:var(--yellow)}
.hp .bv-lista li[data-v="mudo"] .g,.hp .bv-lista li[data-v="mudo"] .e{color:var(--comment)}
.hp .bv-nota{margin:0;font-size:var(--letra-1);color:var(--fg);line-height:1.5;display:flex;gap:8px;
  align-items:baseline}
.hp .bv-nota .g{color:var(--yellow);font-weight:700}
.hp .bv-linha{display:flex;align-items:center;gap:10px;min-height:34px;font-size:var(--letra-1);
  color:var(--fg);border-bottom:1px solid var(--border-sutil)}
.hp .bv-linha > span:first-child{min-width:150px}
.hp .bv-linha .fim{margin-left:auto;display:flex;align-items:center;gap:8px}
.hp .bv-chave{width:34px;height:18px;border-radius:9px;background:var(--comment);position:relative;
  flex:none;border:0;cursor:pointer}
.hp .bv-chave.ligada{background:var(--green)}
.hp .bv-chave::after{content:"";position:absolute;top:2px;left:2px;width:14px;height:14px;
  border-radius:50%;background:var(--panel)}
.hp .bv-chave.ligada::after{left:auto;right:2px}
.hp .bv-pm{display:flex;align-items:center;gap:6px}
.hp .bv-pm button{width:22px;height:22px;border-radius:5px;border:1px solid var(--border-forte);
  background:transparent;color:var(--fg);font:inherit;cursor:pointer}
.hp .bv-pm b{min-width:16px;text-align:center}
.hp .bv-seg{display:flex;gap:6px}
.hp .bv-seg button,.hp .bv-mini{height:26px;padding:0 12px;border-radius:6px;
  border:1px solid var(--linha);background:transparent;color:var(--texto-suave);font:inherit;
  font-size:var(--letra-1);cursor:pointer;white-space:nowrap;display:inline-flex;align-items:center;
  text-decoration:none}
.hp .bv-seg button.on{border-color:var(--purple);background:var(--sel-bg);color:var(--fg);
  font-weight:600}
.hp .bv-ent{display:grid;grid-template-columns:minmax(0,1.45fr) 1px minmax(0,1fr);gap:0 16px;
  min-height:0}
.hp .bv-ent::before{content:"";grid-column:2;grid-row:1;background:var(--border-sutil)}
.hp .bv-ent-esq{grid-column:1;grid-row:1;display:flex;flex-direction:column;gap:9px;min-width:0}
.hp .bv-ent-dir{grid-column:3;grid-row:1;display:flex;flex-direction:column;gap:7px;min-width:0}
.hp .bv-agora{border:1px solid var(--border-sutil);border-radius:8px;background:var(--app-bg);
  padding:10px 12px;display:flex;flex-direction:column;gap:9px;min-height:178px}
.hp .bv-agora .cab{display:flex;align-items:center;gap:9px;font-size:var(--letra-2);font-weight:600}
.hp .bv-luz{width:9px;height:9px;border-radius:50%;flex:none;background:var(--comment)}
.hp .bv-ent[data-entrada="esperando"] .bv-luz{background:var(--cyan);
  box-shadow:0 0 0 4px rgba(139,233,253,.14)}
.hp .bv-ent[data-entrada="porta"] .bv-luz{background:var(--green);box-shadow:0 0 6px var(--green)}
.hp .bv-passos{margin:0;padding:0 0 0 18px;font-size:var(--letra-1);color:var(--fg);line-height:1.65}
.hp .bv-procura{font-family:'JetBrains Mono',ui-monospace,monospace;font-size:var(--letra-1);
  color:var(--texto-suave)}
.hp .mp-fatos{display:grid;grid-template-columns:auto minmax(0,1fr);margin:0}
.hp .mp-fatos dt,.hp .mp-fatos dd{margin:0;height:24px;display:flex;align-items:center;
  font-size:var(--letra-1);border-bottom:1px solid var(--border-sutil)}
.hp .mp-fatos dt{color:var(--fg);padding-right:16px}
.hp .mp-fatos dd{color:var(--fg);font-weight:600;min-width:0}
.hp .bv-campos{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:10px}
.hp .bv-campos label{display:flex;flex-direction:column;gap:5px;min-width:0}
.hp .bv-campos input,.hp .bv-campos select{width:100%;height:32px;padding:0 9px;border-radius:7px;
  border:1px solid var(--border-forte);background:var(--panel);color:var(--fg);font:inherit;
  font-size:var(--letra-2)}
.hp .bv-acoes{display:flex;gap:8px;flex-wrap:wrap}
.hp .bv-mini.principal,.hp .bv-btn.principal{border-color:var(--green);color:var(--green)}
.hp .bv-feitas{list-style:none;margin:0;padding:0;border-top:1px solid var(--border-sutil);
  overflow-y:auto;max-height:196px}
.hp .bv-feitas li{display:flex;align-items:center;gap:6px;min-height:28px;font-size:var(--letra-1);
  color:var(--fg);border-bottom:1px solid var(--border-sutil);min-width:0}
.hp .bv-feitas li b{font-weight:600;min-width:0;overflow:hidden;text-overflow:ellipsis;
  white-space:nowrap}
.hp .bv-feitas li span{margin-left:auto;flex:none;font-size:var(--letra-1);color:var(--texto-suave)}
.hp .bv-feitas li .usb{font-family:'JetBrains Mono',ui-monospace,monospace;font-size:var(--letra-1)}
.hp .bv-feitas li .lado{flex:none;max-width:112px;height:18px;padding:0 6px;border-radius:4px;
  border:1px solid var(--border-forte);font-size:var(--letra-1);line-height:16px;overflow:hidden;
  text-overflow:ellipsis;white-space:nowrap}
.hp .bv-feitas li .tc{flex:none;position:relative;width:17px;height:9px;border-radius:5px;
  border:1.5px solid var(--cyan)}
.hp .bv-feitas li .tc::after{content:"";position:absolute;left:3px;right:3px;top:2px;height:1.5px;
  border-radius:1px;background:var(--cyan)}
.hp .bv-feitas li .raio{flex:none;width:8px;height:12px;margin-left:-4px;background:var(--yellow);
  clip-path:polygon(62% 0,0 58%,44% 58%,34% 100%,100% 40%,56% 40%)}
.hp .bv-feitas li .v{margin-left:0;min-width:76px;text-align:right;font-weight:600;
  white-space:nowrap}
.hp .bv-feitas li .v.serve{color:var(--green)}
.hp .bv-feitas li .v.evite{color:var(--yellow)}
.hp .bv-feitas li.mudo b,.hp .bv-feitas li.mudo span{color:var(--comment)}
.hp .bv-feitas li.vazio{color:var(--texto-suave)}
.hp .mp-fatos dd.serve{color:var(--green)}
.hp .mp-fatos dd.evite{color:var(--yellow)}
.hp .bv-conta{margin:0;font-size:var(--letra-1);color:var(--fg)}
.hp .bv-rod{display:flex;gap:14px;padding:0 18px 16px;flex:none;align-items:center}
.hp .bv-btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;padding:0 13px;
  border-radius:7px;height:34px;min-width:132px;background:transparent;border:1px solid var(--linha);
  color:var(--texto-suave);font:inherit;font-size:var(--letra-2);cursor:pointer;text-decoration:none}
.hp .bv-btn:hover{border-color:var(--texto-suave);color:var(--fg)}
.hp .bv-btn:disabled{opacity:.45;cursor:default}
.hp .bv-rod .pular{margin-right:auto;color:var(--texto-suave);font-size:var(--letra-1);background:transparent;
  border:0;font:inherit;cursor:pointer;text-decoration:underline;text-underline-offset:3px}
.hp .bv-volta{margin:0;font-size:var(--letra-1);color:var(--texto-suave)}
#bv-faixa{position:fixed;left:50%;transform:translateX(-50%);top:33px;z-index:55;display:flex;
  align-items:center;gap:12px;height:38px;padding:0 8px 0 14px;border-radius:9px;
  background:var(--panel);border:1px solid var(--cyan);box-shadow:0 10px 30px rgba(0,0,0,.5);
  font-size:var(--letra-2);color:var(--fg);white-space:nowrap}
#bv-faixa .g{color:var(--cyan);font-weight:700}
#bv-faixa .bv-btn{min-width:0;height:26px;padding:0 12px;font-size:var(--letra-1)}
#bv-faixa .bv-x{margin-left:0;width:24px;height:24px}
.hp .bv-pag{width:min(100%,1180px);height:min(777px,calc(100vh - 32px));background:var(--app-bg);
  border:1px solid var(--border-forte);border-radius:11px;display:flex;flex-direction:column;
  overflow:hidden;margin:16px auto}
.hp .bv-pag-topo{display:flex;align-items:center;gap:14px;padding:14px 20px;
  border-bottom:1px solid var(--border-sutil)}
.hp .bv-pag-topo .voltar{color:var(--texto-suave);text-decoration:none;font-size:var(--letra-2);
  border:1px solid var(--linha);border-radius:7px;padding:5px 11px}
.hp .bv-pag-topo h1{margin:0;font-size:var(--letra-4);font-weight:600;color:var(--purple)}
.hp .bv-pag-topo .bv-volta{margin-left:auto}
.hp .bv-tres{flex:1 1 auto;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;
  padding:16px 20px;min-height:0}
.hp .bv-cartao{background:var(--panel);border:1px solid var(--border-sutil);border-radius:10px;
  padding:14px 14px 12px;display:flex;flex-direction:column;gap:10px;min-width:0;min-height:0;
  overflow:hidden}
.hp .bv-cartao h2{margin:0;font-size:var(--letra-2);font-weight:600;color:var(--fg);display:flex;
  align-items:center;gap:8px}
.hp .bv-cartao h2 .e{margin-left:auto;font-size:var(--letra-1);font-weight:600}
.hp .bv-cartao h2 .e.ok{color:var(--green)}
.hp .bv-cartao h2 .e.espera{color:var(--yellow)}
.hp .bv-cartao h2 .e.falta{color:var(--cyan)}
.hp .bv-cartao .bv-linha > span:first-child{min-width:0}
.hp .bv-cartao .bv-lista li{padding:4px 0}
.hp .bv-cartao .bv-lista li .t{white-space:normal}
.hp .bv-cartao .bv-linha{flex-wrap:wrap;padding:4px 0}
.hp .bv-cartao .pe{margin-top:auto;display:flex;gap:8px}
.hp .bv-cartao .pe .bv-btn{flex:1}
.hp .bv-pag-rod{display:flex;align-items:center;gap:14px;padding:0 20px 16px}
.hp .bv-pag-rod .bv-btn{margin-left:auto;min-width:172px}
@media (max-width:1100px){.hp .bv-tres{gap:10px;padding:12px 14px}
  .hp .bv-cartao{padding:12px 11px 10px}.hp .bv-cartao .bv-seg button{padding:0 9px}}
.hp .bv-feitas{container:entradas / inline-size;font-size:var(--letra-1);max-height:max(196px,16.5em)}
@container entradas (max-width:22.75em){.hp .bv-feitas li .lado,.hp .bv-feitas li .usb{display:none}
  .hp .bv-feitas li .v{margin-left:auto}}
"""


def _e(texto: object) -> str:
    return html.escape(str(texto), quote=True)


def _glifo(v: str) -> str:
    return {"ok": "✓", "espera": "◆", "mudo": "–"}[v]


def _linhas(linhas: tuple[Linha, ...]) -> str:
    return "".join(
        f'<li data-v="{x.v}" data-dica="{_e(x.dica)}"><span class="g">{_glifo(x.v)}</span>'
        f'<span class="t">{_e(x.texto)}</span><span class="e">{_e(x.estado)}</span></li>'
        for x in linhas)


def lista_das_permissoes(v: Vista) -> str:
    return (f'<ul class="bv-lista">{_linhas(v.prontas)}</ul>'
            '<div class="bv-rot">O Hefesto faz sem pedir a sua senha</div>'
            f'<ul class="bv-lista">{_linhas(v.sem_senha)}</ul>')


def notas(v: Vista) -> str:
    fora = ""
    if v.reinicio:
        fora += ('<p class="bv-nota"><span class="g">◆</span><span>Reinicie quando puder. '
                 f'Esperam o reinício: {_e(" e ".join(v.reinicio))}.</span></p>')
    if v.pulados:
        passos = "1 passo" if v.pulados == 1 else f"{v.pulados} passos"
        fora += ('<p class="bv-nota" data-dica="Rode a instalação de novo com a senha de '
                 'administrador"><span class="g">◆</span><span>Sem a senha, a instalação '
                 f'deixou {passos} para depois.</span></p>')
    return fora


def parte_das_permissoes(v: Vista) -> str:
    return ('<div class="bv-parte" data-parte="1"><p class="bv-diz">O que a instalação deixou '
            f'pronto</p>{lista_das_permissoes(v)}{notas(v)}</div>')


def linhas_das_atualizacoes(v: Vista) -> str:
    segmentos = "".join(
        f'<button class="{"on" if v.canal == c else ""}" data-gesto="bv-canal" data-v="{c}" '
        f'data-dica="{_e(d)}">{_e(r)}</button>' for c, r, d in CANAIS)
    return (
        '<div class="bv-linha" data-dica="Sem pergunta, só com o jogo fechado">'
        '<span>Atualização automática</span><span class="fim">'
        f'<span>{"Ligada" if v.sozinho else "Desligada"}</span>'
        f'<button class="bv-chave{" ligada" if v.sozinho else ""}" data-gesto="atualizar-sozinho" '
        'aria-label="Atualização automática"></button></span></div>'
        '<div class="bv-linha" data-dica="Prazo da conferência"><span>Conferir a cada</span>'
        '<span class="fim bv-pm"><button data-gesto="prazo-da-atualizacao" data-v="-1" '
        f'aria-label="Menos um dia">−</button><b>{v.dias}</b><button '
        'data-gesto="prazo-da-atualizacao" data-v="1" aria-label="Mais um dia">+</button>'
        '<span>dias</span></span></div>'
        f'<div class="bv-linha"><span>Versão</span><span class="fim bv-seg">{segmentos}</span></div>'
        '<div class="bv-linha"><span>Peças do sistema</span><span class="fim">'
        '<button class="bv-mini" data-gesto="atualizacoes-abrir" data-dica="Proton, Bluetooth, '
        'som e kernel">Ver as atualizações</button></span></div>'
        '<div class="bv-linha"><span>Extensões</span><span class="fim">'
        f'<span>{_e(v.extensoes or "Nenhuma instalada")}</span></span></div>'
    )


def _titulo_da_entrada(porta: Mapping[str, Any]) -> str:
    return rotulo(str(porta.get("numero") or ""), str(porta.get("nome") or ""))


def _veredito_da_entrada(porta: Mapping[str, Any]) -> Any:
    storm = porta.get("storm")
    return julgar_o_controle_no_cabo(
        em_hub=bool(porta.get("hub")),
        quedas=storm if isinstance(storm, int) and not isinstance(storm, bool) else None,
    )


def _com_a_inicial_grande(frase: str) -> str:
    return frase[:1].upper() + frase[1:]


def entradas_numeradas(portas: Iterable[Mapping[str, Any]] | None) -> list[Mapping[str, Any]]:
    return [p for p in (portas or []) if isinstance(p, Mapping) and p.get("numero")]


def _desenho_da_entrada(porta: Mapping[str, Any]) -> str:
    if not porta.get("usb_c"):
        return ""
    raio = (f'<i class="raio" role="img" aria-label="{_e(DICA_DA_CARGA)}" '
            f'data-dica="{_e(DICA_DA_CARGA)}"></i>' if porta.get("carregando") else "")
    return (f'<i class="tc" role="img" aria-label="{DICA_DA_USB_C}" '
            f'data-dica="{DICA_DA_USB_C}"></i>{raio}')


def _selo_do_lado(face: str) -> str:
    lado = SELO_DO_LUGAR.get(face) or face.removesuffix(SUFIXO_DO_LADO).strip()
    return f'<span class="lado">{_e(lado)}</span>' if lado else ""


def html_da_lista(portas: Iterable[Mapping[str, Any]] | None) -> str:
    linhas = []
    for porta in entradas_numeradas(portas):
        lugar = str(porta.get("lugar_no_gabinete") or "")
        face = _e(lugar)
        cabeca = f'<b>{_e(_titulo_da_entrada(porta))}</b>{_desenho_da_entrada(porta)}'
        cabeca += _selo_do_lado(lugar)
        if porta.get("sem_resposta"):
            linhas.append(f'<li class="mudo" data-dica="{face}">{cabeca}'
                          '<span class="usb">–</span><span class="v">Sem resposta</span></li>')
            continue
        veredito = _veredito_da_entrada(porta)
        usb = f"USB {_e(str(porta['usb']))}" if porta.get("usb") else "–"
        linhas.append(
            f'<li data-dica="{face}">{cabeca}<span class="usb">{usb}</span>'
            f'<span class="v {veredito.v}" data-dica="{_e(_com_a_inicial_grande(veredito.porque))}">'
            f'{_e(veredito.texto)}</span></li>')
    return "".join(linhas)


def medidas_e_caladas(portas: Iterable[Mapping[str, Any]] | None) -> tuple[int, int]:
    numeradas = entradas_numeradas(portas)
    caladas = sum(1 for p in numeradas if p.get("sem_resposta"))
    return len(numeradas) - caladas, caladas


def conta_das_medidas(portas: Iterable[Mapping[str, Any]] | None) -> str:
    medidas, caladas = medidas_e_caladas(portas)
    partes = []
    if medidas:
        partes.append(f"{medidas} {'medida' if medidas == 1 else 'medidas'}")
    if caladas:
        partes.append(f"{caladas} sem resposta")
    return " · ".join(partes) + "." if partes else ""


def html_da_porta(porta: Mapping[str, Any] | None) -> str:
    if not porta:
        return '<i class="nada"></i>'
    veredito = _veredito_da_entrada(porta)
    fatos = []
    if porta.get("usb"):
        fatos.append(("Velocidade", f"USB {porta['usb']}"))
    fatos.append(("Ligação", f"Num hub ({porta.get('hub_produto') or 'hub'})"
                  if porta.get("hub") else "Direto no computador"))
    storm = porta.get("storm")
    if isinstance(storm, int) and not isinstance(storm, bool):
        fatos.append(("Quedas", "Nenhuma em 7 dias" if storm == 0
                      else f"{storm} {'queda' if storm == 1 else 'quedas'} em 7 dias"))
    pares = "".join(f"<dt>{_e(k)}</dt><dd>{_e(v)}</dd>" for k, v in fatos)
    dica = _e(_com_a_inicial_grande(veredito.porque))
    pares += (f'<dt>Para o controle</dt><dd class="{veredito.v}" data-dica="{dica}">'
              f'{_e(veredito.texto)}</dd>')
    return f'<dl class="mp-fatos">{pares}</dl>'


def parte_das_atualizacoes(v: Vista) -> str:
    return ('<div class="bv-parte" data-parte="2"><p class="bv-diz">Como o Hefesto se atualiza</p>'
            '<p class="bv-sub">A atualização entra só com o jogo fechado. Se uma versão nova der '
            'problema, o Sistema volta para a anterior.</p>'
            f'<div>{linhas_das_atualizacoes(v)}</div></div>')


def _opcoes_do_lugar() -> str:
    return '<option value="">Escolha o lugar</option>' + "".join(
        f'<option value="{identificador_do_lugar(lugar)}">{_e(lugar)}</option>'
        for lugar in LUGARES_DA_PORTA)


def miolo_das_entradas(v: Vista, fim: str) -> str:
    ent = v.entradas
    estado = ent.estado if ent.estado in ESTADOS_DAS_ENTRADAS else "esperando"
    if estado == "esperando":
        vez = ('<ol class="bv-passos"><li>Tire o controle da entrada em que está.</li>'
               '<li>Encaixe-o numa entrada que falta medir.</li>'
               '<li>Espere a luz do controle acender.</li></ol>'
               '<span class="bv-procura">Procurando…</span>'
               '<div class="bv-acoes"><button class="bv-mini" data-gesto="bv-calada" '
               'data-dica="Encaixou e nada chegou">Esta entrada não responde</button></div>')
    elif estado == "porta":
        vez = (f'{ent.porta}<div class="bv-campos" id="bv-forma" data-bv-marca="{_e(ent.marca)}">'
               '<label><span class="bv-rot">Nome da entrada</span><input type="text" '
               f'maxlength="{MAXIMO_DO_NOME_DA_ENTRADA}" data-linha="nome" '
               'placeholder="Ex.: Frente, a de cima"></label>'
               '<label><span class="bv-rot">Lugar</span><select data-linha="lugar">'
               f'{_opcoes_do_lugar()}</select></label></div>'
               '<div class="bv-acoes"><button class="bv-mini principal" '
               'data-gesto="bv-gravar-entrada" data-hef-forma="bv-forma">Salvar e ir para a '
               'próxima</button></div>')
    else:
        vez = ('<p class="bv-sub">A entrada pode estar sem energia ou ser só de carga, ou o cabo '
               'pode ser só de carga. Teste o mesmo cabo numa entrada que já respondeu.</p>'
               '<div class="bv-campos" id="bv-forma-calada" data-bv-marca="calada">'
               '<label><span class="bv-rot">Qual entrada</span><input type="text" '
               f'maxlength="{MAXIMO_DO_NOME_DA_ENTRADA}" data-linha="nome" '
               'placeholder="Ex.: Lateral, a do leitor"></label>'
               '<label><span class="bv-rot">Lugar</span><select data-linha="lugar">'
               f'{_opcoes_do_lugar()}</select></label></div>'
               '<div class="bv-acoes"><button class="bv-mini" data-gesto="bv-tentar">'
               'Tentar de novo</button><button class="bv-mini principal" '
               'data-gesto="bv-anotar-entrada" data-hef-forma="bv-forma-calada" '
               'data-dica="Fica no mapa como sem resposta; dá para medir de novo">'
               'Anotar e seguir</button></div>')
    return (
        f'<div class="bv-ent" data-entrada="{estado}"><div class="bv-ent-esq">'
        '<p class="bv-sub">Ligue o controle (DualSense, Edge ou DualShock 4) pelo cabo em cada '
        'entrada USB do computador, uma de cada vez. O Hefesto mede cada uma e depois indica a '
        'melhor para cada controle.</p>'
        f'<div class="bv-agora"><div class="cab"><i class="bv-luz"></i>'
        f'<span>{_e(DIZ_DAS_ENTRADAS[estado])}</span></div>{vez}</div></div>'
        '<div class="bv-ent-dir"><div class="bv-rot">Já medidas</div>'
        f'<ul class="bv-feitas">{ent.lista or NENHUMA}</ul>'
        f'<p class="bv-conta">{_e(ent.conta)}</p>'
        f'<p class="bv-volta">Acabaram as entradas? Clique em «{_e(fim)}». O mapa fica em '
        f'{_e(MAPA)}.</p></div></div>')


def parte_das_entradas(v: Vista) -> str:
    return ('<div class="bv-parte" data-parte="3"><p class="bv-diz">Medir as entradas USB</p>'
            f'{miolo_das_entradas(v, "Continuar")}</div>')


def _conta_curta(v: Vista) -> str:
    return v.entradas.conta.rstrip(".") or "Nenhuma medida"


def permissoes_prontas(v: Vista) -> bool:
    return all(x.v != "mudo" for x in v.prontas + v.sem_senha)


def resumo_da_atualizacao(v: Vista) -> str:
    canal = dict((c, r) for c, r, _d in CANAIS).get(v.canal, "Publicada")
    return (f"A cada {v.dias} dias · {canal}" if v.sozinho else f"Desligada · {canal}")


def parte_do_fim(v: Vista) -> str:
    faltam = sum(x.v == "mudo" for x in v.prontas + v.sem_senha)
    linhas = [("ok", "Permissões", "Prontas") if not faltam else
              ("mudo", "Permissões", f"{faltam} pedem a senha")]
    if v.reinicio:
        linhas.append(("espera", "Reinício", "Quando puder"))
    linhas.append(("ok" if v.sozinho else "mudo", "Atualização automática",
                   resumo_da_atualizacao(v)))
    linhas.append(("ok", "Entradas USB", _conta_curta(v)))
    itens = "".join(f'<li data-v="{g}"><span class="g">{_glifo(g)}</span><span class="t">{_e(t)}'
                    f'</span><span class="e">{_e(e)}</span></li>' for g, t, e in linhas)
    return ('<div class="bv-parte" data-parte="4"><p class="bv-diz">Tudo pronto para jogar</p>'
            f'<ul class="bv-lista">{itens}</ul>'
            f'<p class="bv-volta">Para ver tudo isto de novo: {_e(VOLTA)}.</p></div>')


def trilha(passo: int) -> str:
    botoes = []
    for n, nome in enumerate(PASSOS, start=1):
        classe = "agora" if n == passo else ("feito" if n < passo else "")
        marca = "✓" if n < passo else str(n)
        botoes.append(f'<button class="{classe}" data-gesto="bv-ir" data-v="{n}">'
                      f'<span class="n">{marca}</span>{_e(nome)}</button>')
    return f'<div class="bv-trilha">{"".join(botoes)}</div>'


def janela_passo_a_passo(v: Vista) -> str:
    passo = min(max(v.passo, 1), len(PASSOS))
    pular = ('<button class="pular" data-gesto="bv-depois" data-dica="Volta em '
             f'{_e(VOLTA)}">Fazer depois</button>' if passo < len(PASSOS)
             else '<span style="margin-right:auto"></span>')
    return (
        f'<div class="bv-veu"><div class="bv-cx" data-passo="{passo}">'
        f'<div class="bv-topo"><span class="bv-tit">{TITULO}</span>'
        '<button class="bv-x" data-gesto="bv-depois" data-dica="Fechar">×</button></div>'
        f'{trilha(passo)}<div class="bv-corpo">'
        f'{parte_das_permissoes(v)}{parte_das_atualizacoes(v)}{parte_das_entradas(v)}'
        f'{parte_do_fim(v)}</div>'
        f'<div class="bv-rod">{pular}'
        f'<button class="bv-btn" data-gesto="bv-voltar"{" disabled" if passo == 1 else ""}>'
        'Voltar</button><button class="bv-btn principal" data-gesto="bv-seguir">'
        f'{"Começar a jogar" if passo == len(PASSOS) else "Continuar"}</button>'
        '</div></div></div>')


def janela_das_entradas(v: Vista) -> str:
    return (
        '<div class="bv-veu"><div class="bv-cx" data-passo="3">'
        '<div class="bv-topo"><span class="bv-tit">Medir as entradas USB</span>'
        '<button class="bv-x" data-gesto="bv-fechar-entradas" data-dica="Fechar">×</button></div>'
        '<div class="bv-corpo"><div class="bv-parte" data-parte="3">'
        f'{miolo_das_entradas(v, "Já medi todas")}</div></div>'
        '<div class="bv-rod"><button class="pular" data-gesto="bv-fechar-entradas">Fazer depois'
        '</button><button class="bv-btn principal" data-gesto="bv-medi-todas">Já medi todas'
        '</button></div></div></div>')


def pagina_dos_primeiros_passos(v: Vista, voltar: str = "") -> str:
    estado_das_perm = (("espera", "Falta reiniciar") if v.reinicio else
                       ("ok", "Prontas") if permissoes_prontas(v) else ("falta", "Pedem a senha"))
    return (
        '<div class="bv-pag"><div class="bv-pag-topo">'
        f'{voltar or VOLTAR}'
        f'<h1>{TITULO}</h1><p class="bv-volta">Esta página volta em {_e(VOLTA)}.</p></div>'
        '<div class="bv-tres">'
        f'<section class="bv-cartao"><h2>Permissões<span class="e {estado_das_perm[0]}">'
        f'{estado_das_perm[1]}</span></h2>{lista_das_permissoes(v)}{notas(v)}</section>'
        f'<section class="bv-cartao"><h2>Atualizações<span class="e {"ok" if v.sozinho else "falta"}">'
        f'{"Automática" if v.sozinho else "Manual"}</span></h2>'
        f'<div>{linhas_das_atualizacoes(v)}</div>'
        '<p class="bv-sub">A atualização entra só com o jogo fechado.</p></section>'
        f'<section class="bv-cartao"><h2>Entradas USB<span class="e falta">{_e(_conta_curta(v))}</span></h2>'
        '<p class="bv-sub">Ligue o controle pelo cabo em cada entrada USB, uma de cada vez. '
        'O Hefesto mede cada uma e depois indica a melhor para cada controle.</p>'
        f'<ul class="bv-feitas">{v.entradas.lista or NENHUMA}</ul>'
        '<div class="pe"><button class="bv-btn principal" data-gesto="bv-medir">Medir as entradas'
        '</button></div></section></div>'
        f'<div class="bv-pag-rod"><a class="bv-btn principal" href="{BASE}">Começar a jogar</a>'
        '</div></div>')


JS_DA_CAIXA = """(function(css, caixa, miolo, id, idp){
  var raiz = document.getElementById(id);
  if(!raiz){
    var folha = document.createElement('style');
    folha.id = id + '-folha';
    folha.textContent = css;
    document.head.appendChild(folha);
    raiz = document.createElement('div');
    raiz.id = id;
    raiz.className = 'hp';
    document.body.appendChild(raiz);
    document.addEventListener('click', function(ev){
      var b = ev.target.closest && ev.target.closest('#' + id + ' [data-gesto="bv-ir"]');
      var cx = document.querySelector('#' + id + ' .bv-cx');
      if(b && cx) cx.setAttribute('data-passo', b.getAttribute('data-v'));
    }, true);
  }
  function trocar(alvo, corpo){
    if(!alvo || alvo.dataset.corpo === corpo) return;
    var forma = alvo.querySelector('#bv-forma'), guardado = null;
    if(forma){
      guardado = {marca: forma.dataset.bvMarca, valores: {}};
      forma.querySelectorAll('[data-linha]').forEach(function(c){
        guardado.valores[c.dataset.linha] = c.value; });
    }
    alvo.innerHTML = corpo;
    alvo.dataset.corpo = corpo;
    var nova = alvo.querySelector('#bv-forma');
    if(guardado && nova && nova.dataset.bvMarca === guardado.marca){
      nova.querySelectorAll('[data-linha]').forEach(function(c){
        if(c.dataset.linha in guardado.valores) c.value = guardado.valores[c.dataset.linha]; });
    }
  }
  trocar(raiz, caixa);
  if(miolo !== null) trocar(document.getElementById(idp), miolo);
  return caixa === '' ? 0 : 1;
})(%s, %s, %s, %s, %s)"""


def js_da_caixa(caixa: str, miolo: str | None = None) -> str:
    return JS_DA_CAIXA % (json.dumps(CSS), json.dumps(caixa), json.dumps(miolo),
                          json.dumps(ID_DA_CAIXA), json.dumps(ID_DA_PAGINA))
