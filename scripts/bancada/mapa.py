#!/usr/bin/env python3
from __future__ import annotations

import argparse
import ast
import csv
import importlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path[0] = str(Path(__file__).resolve().parents[1])

from bancada.contrato import (
    APARELHO,
    CENARIOS,
    DEPOIS,
    MAPA,
    NIVEIS,
    RAIZ,
    RECIBOS,
    Cenario,
    Espera,
    Passo,
    Produto,
    Recibos,
    a_promover,
    arranca_a_cura,
    diz_a_maquina,
    e_verde,
    gravar_recibos,
    ler_cenario,
    ler_recibos,
    recibos_das_voltas,
    sem_modulo_dito,
    soma_do_modelo,
    somas_dos_cenarios,
)

PRODUTO = "src/hefesto_dualsense4unix"
PASSOS = RAIZ / "docs" / "data" / "passos-da-bancada.csv"
ROTULOS = RAIZ / "docs" / "data" / "rotulos-do-tripode.csv"
CONTROLES = "docs/data/mapa-controles.csv"
TRADUCAO = f"{PRODUTO}/utils/estimulos.py"
TABELA = "ESTIMULOS_DO_EVENTO"
ESCREVEM = frozenset({"debug", "info", "warning", "error", "exception", "critical"})
SEM_NOME_ESCRITO = "calculado na hora"
COLUNAS = ("chave", "classe", "onde", "estimulo", "olho", "nivel", "transportes", "modos", "cenarios",
           "origem_da_resposta", "falta", "estado", "pares", "conferida", "grupo", "rotulo", "quadro")
COLUNAS_DOS_PASSOS = ("passo", "montagem", "minutos", "hoje", "nivel", "chaves", "medida", "sobra", "porque")
TETO_DESCOBERTO = 1917
TETO_SEM_CORRIDA = 1924
VALE, VELHA = "vale", "a corrida é de outro conteúdo"
FALTA, PRONTO, FIEL = DO_PIOR_AO_MELHOR = ("Falta", "Pronto", "Fiel")
GRUPO_DO_RECURSO = {
    "audio": "Som", "luz": "Luz", "vibracao": "Vibração", "gatilho": "Gatilhos", "entrada": "Botões", "toque": "Touchpad",
    "movimento": "Movimento", "energia": "Bateria", "identidade": "Identidade", "combinacao": "Vários juntos",
    "plataforma": "Sistema",
}
GRUPO_DA_CLASSE = {
    "tela": "Janela", "ipc": "Serviço", "efeito": "Efeitos", "cli": "Terminal", "entrada": "Cada botão", "ação": "Ações",
    "evento": "Eventos", "maquina": "Computador", "aba": "Abas", "bandeja": "Bandeja", "modo": "Modos",
}
LETRAS_DO_ROTULO = 22
DA_CONFERENCIA = ("data", "onde", "firmware", "kernel")
Conferencias = dict[tuple[str, str], tuple[bool, dict[str, str]]]
MODO_DE_PARTIDA = "dualsense"
GESTO_DO_MODO = "servico.modo"
SUPOSTA = "suposta"
PREENCHER = "PREENCHER"
EVENTO = "unidade.diario"
DO_QUE_GRAVA = "perfil.arquivo ipc.modo ipc.perfil unidade.diario"
DUALSENSE = "docs/protocol/dualsense-referencia-canonica.md"
EXTERNOS = "docs/protocol/externos-referencia-canonica.md"
SETAS = {"cima": "dpad_up", "baixo": "dpad_down"}
DOS_DOIS = ("cabo", "radio")
SEM_LUGAR = re.compile(r"(unidade\.|som\..+_padrao|som\.lugares|no\.|tela\.|perfil\.|cli\.|porta\.|maquina\.|"
                       r"ipc\.(?!jogador|transporte|bateria|movimento)).*")
CONFIRMA_O_MODO = "ipc.modo"
NO_SERVICO = {"navegacao": "mouse_teclado", "steam": "steam_input"}
VARREDURA = "tela.tudo"
FIM_DA_VARREDURA = ("tela.reprova", "nada a reprovar")
DA_VARREDURA = ("tela", "aba", "bandeja")
DO_ROTEIRO = re.compile(r"roteiro-\d+")
DE_FORA_DO_MAPA = re.compile(r"[A-Z0-9][A-Z0-9-]*-\d{2}|roteiro-\d+")


@dataclass(frozen=True)
class Coisa:
    chave: str
    classe: str
    onde: str
    transportes: tuple[str, ...] = ()
    modos: tuple[str, ...] = ()
    mexe: str = ""


@dataclass(frozen=True)
class Regra:
    chaves: str
    estimulo: str
    olho: str
    nivel: str = "kernel"
    valores: Mapping[str, str] = field(default_factory=dict)
    origem: str = ""
    porque: str = ""
    modelo: str = "dualsense"
    prepara: str = ""
    arruma: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Pecas:
    gestos: frozenset[str] = frozenset()
    canais: frozenset[str] = frozenset()


REGRAS: tuple[Regra, ...] = (
    Regra(r".+@(pro|sn30)", "controle.botao controle.eixo controle.volta", "jogo.botao jogo.eixo ipc.controles unidade.controles",
          origem=EXTERNOS, modelo="externo"),
    Regra(r"audio\.alto_falante.*|audio\.saida_dedicada.*", "som.toca no_do_som.toca pousado.som.toca",
          "som.nivel som.canais som.falta_hz som.semelhanca som.saida_padrao som.estalo som.corte_ms som.fundo"
          " som.atraso_ms som.vazamento_db no_do_som.nivel pousado.som.nivel fio.nivel", origem=DUALSENSE),
    Regra(r"audio\.microfone.*", "som.fala som.escuta som.toca",
          "microfone.nivel microfone.fonte microfone.sobra_ms microfone.no_pc microfone.atraso_ms som.fonte_padrao",
          origem=DUALSENSE),
    Regra(r"audio\.jack.*", "controle.fone", "som.nivel unidade.diario", origem=DUALSENSE),
    Regra(r"combinacao\.rumble_simultaneo|vibracao\.rumble.*", "jogo.vibra", "vibracao sente.vibra", origem=DUALSENSE),
    Regra(r"combinacao\..*(taxa|crc)|plataforma\.taxa_relatorios|movimento\.giroscopio\.taxa|movimento\.imu\.perda",
          "controle.buraco controle.perda partida.corre", "entrada.taxa partida.taxa", "pousado", origem=DUALSENSE),
    Regra(r"combinacao\..*(entrada|estabilidade|tres_na_mesa)", "controle.volta controle.botao",
          "jogo.botao luz.jogador", origem=DUALSENSE),
    Regra(r"combinacao\..*saida", "jogo.vibra jogo.luz", "vibracao sente.vibra luz.barra", origem=DUALSENSE),
    Regra(r"energia\.bateria\.jogo", "controle.bateria", "jogo.bateria", origem=DUALSENSE),
    Regra(r"energia\..*", "controle.bateria", "ipc.bateria", origem=DUALSENSE),
    Regra(r"entrada\.(stick|emulacao_mouse).*", "controle.eixo", "jogo.eixo jogo.cursor", origem=DUALSENSE),
    Regra(r"entrada\..*", "controle.botao", "jogo.botao jogo.tecla jogo.cursor unidade.diario", origem=DUALSENSE),
    Regra(r"gatilho\.analogico", "controle.gatilho", "jogo.eixo jogo.cursor", origem=DUALSENSE),
    Regra(r"gatilho\..*", "jogo.gatilho ipc.pede", "gatilho", origem=DUALSENSE),
    Regra(r"identidade\.pareamento", "controle.pareia ar.pareia", "ipc.controles unidade.controles", origem=SUPOSTA),
    Regra(r"identidade\..*|plataforma\.(probe|religar|adocao|descritor_hid|distinguir_clone|inventario).*",
          "controle.volta controle.resposta", "ipc.controles ipc.jogador ipc.transporte unidade.controles unidade.diario",
          origem=DUALSENSE),
    Regra(r"luz\.led_microfone", "controle.botao ipc.pede", "luz.mudo", origem=DUALSENSE),
    Regra(r"luz\.led_jogador.*", "controle.volta ipc.pede", "luz.jogador", origem=DUALSENSE),
    Regra(r"luz\.replica_output_jogo", "jogo.luz", "luz.barra", origem=DUALSENSE),
    Regra(r"luz\..*", "ipc.pede tela.clica", "luz.barra", origem=DUALSENSE),
    Regra(r"movimento\..*", "controle.giro controle.aceleracao", "jogo.giro", origem=DUALSENSE),
    Regra(r"toque\..*clique", "controle.botao", "jogo.botao jogo.cursor", origem=DUALSENSE),
    Regra(r"toque\..*", "controle.toque", "jogo.toque jogo.cursor", origem=DUALSENSE),
    Regra(r"vibracao\.haptics_vcm", "som.toca haptica.do_jogo", "haptica haptica.nivel sente.vibra", origem=DUALSENSE),
    Regra(r"plataforma\.porta\..*", "porta.pede", "porta.resposta"),
    Regra(r"porta\..*", "porta.pede", "porta.resposta", valores={"metodo": "{item}"}),
    Regra(r"plataforma\.(vpad|slot_jogador).*", "controle.volta controle.botao controle.eixo controle.gatilho",
          "jogo.controle jogo.jogador jogo.botao jogo.eixo jogo.ordem luz.jogador", origem=DUALSENSE),
    Regra(r"plataforma\.(crc32|escada_de_output|escrita_crua|limitador_subcomando)", "jogo.vibra ipc.pede",
          "vibracao luz.barra gatilho", origem=DUALSENSE),
    Regra(r"plataforma\.(vigia_zumbi|diagnostico_morte_radio)", "controle.silencio",
          "ipc.controles unidade.controles unidade.diario", origem=DUALSENSE),
    Regra(r"plataforma\.transporte_radio", "controle.perda", "entrada.taxa", "humano",
          porque="o alcance e a disputa do ar são física; a perda injetada prova só a reação do serviço"),
    Regra(r"plataforma\..*", "controle.volta", "ipc.controles unidade.controles unidade.diario", origem=DUALSENSE),
    Regra(r"botao\.(fn|traseira)_.*", "controle.botao", "jogo.botao jogo.tecla", valores={"botao": "{item}"},
          origem=SUPOSTA, modelo="edge"),
    Regra(r"botao\.touchpad_.*", "controle.botao", "jogo.botao jogo.tecla jogo.cursor",
          valores={"botao": "touchpad"}, origem=DUALSENSE),
    Regra(r"botao\..*", "controle.botao", "jogo.botao jogo.tecla jogo.cursor", valores={"botao": "{item}"},
          origem=DUALSENSE),
    Regra(r"eixo\.giro_.*", "controle.giro", "jogo.giro", valores={"{eixo}": PREENCHER}, origem=DUALSENSE),
    Regra(r"eixo\.aceleracao_.*", "controle.aceleracao", "jogo.giro", valores={"{eixo}": PREENCHER},
          origem=DUALSENSE),
    Regra(r"eixo\.[lr]2", "controle.gatilho", "jogo.eixo jogo.cursor jogo.tecla", valores={"{eixo}": PREENCHER},
          origem=DUALSENSE),
    Regra(r"eixo\..*", "controle.eixo", "jogo.eixo jogo.cursor jogo.tecla", valores={"{eixo}": PREENCHER},
          origem=DUALSENSE),
    Regra(r"gesto\.ps_segurado", "controle.botao", "unidade.diario", valores={"botao": "ps"}, origem=DUALSENSE),
    Regra(r"gesto\..*", "controle.botao", "ipc.modo ipc.perfil unidade.diario jogo.tecla",
          valores={"botao": "{acorde}"}, origem=DUALSENSE),
    Regra(r"acao\..*", "controle.botao", "jogo.tecla jogo.cursor ipc.perfil unidade.diario",
          valores={"botao": PREENCHER}, prepara="ipc.pede tela.escolhe", arruma={"acao": "{item}"}, origem=DUALSENSE),
    Regra(r"efeito\.gatilho\..*", "ipc.pede", "gatilho", valores={"modo": "{item}"}, origem=DUALSENSE),
    Regra(r"efeito\.imersao\..*", "ipc.pede tela.clica", "gatilho", valores={"efeito": "{item}"}, origem=DUALSENSE),
    Regra(r"efeito\.luz\..*", "ipc.pede tela.clica", "luz.barra luz.jogador", valores={"efeito": "{item}"},
          origem=DUALSENSE),
    Regra(r"efeito\.motor\..*", "ipc.pede", "vibracao sente.vibra", valores={"padrao": "{item}"}, origem=DUALSENSE),
    Regra(r"efeito\.haptica\..*", "ipc.pede", "haptica sente.vibra", valores={"forma": "{item}"}, origem=DUALSENSE),
    Regra(r"modo\.steam", "tela.clica", "steam.entrega tela.aceso", valores={"gesto": "modo-{item}"}),
    Regra(r"modo\..*", GESTO_DO_MODO, "ipc.modo jogo.controle", valores={"modo": "{item}"}),
    Regra(r"ipc\.led\.player.*|ipc\.debug\.player_leds", "ipc.pede", "luz.jogador", valores={"metodo": "{item}"}),
    Regra(r"ipc\.(led|lightbar)\..*", "ipc.pede", "luz.barra", valores={"metodo": "{item}"}),
    Regra(r"ipc\.rumble\..*", "ipc.pede", "vibracao sente.vibra", valores={"metodo": "{item}"}),
    Regra(r"ipc\.haptica\..*", "ipc.pede", "haptica sente.vibra", valores={"metodo": "{item}"}),
    Regra(r"ipc\.trigger\..*", "ipc.pede", "gatilho", valores={"metodo": "{item}"}),
    Regra(r"ipc\.speaker\..*", "ipc.pede", "som.nivel", valores={"metodo": "{item}"}),
    Regra(r"ipc\.mic\.led\..*", "ipc.pede", "luz.mudo", valores={"metodo": "{item}"}),
    Regra(r"ipc\.mic\..*", "ipc.pede", "microfone.nivel ipc.resposta", valores={"metodo": "{item}"}),
    Regra(r"ipc\..*", "ipc.pede", "ipc.resposta", valores={"metodo": "{item}"}),
    Regra(r"tela\..*", "tela.clica tela.arrasta tela.escolhe tela.escreve", "tela.resposta tela.texto perfil.arquivo",
          "simulado", valores={"gesto": "{item}"}, prepara="tela.aba", arruma={"pagina": "{lugar}"}),
    Regra(r"aba\..*", "tela.aba", "tela.texto", "simulado", valores={"pagina": "{item}"}),
    Regra(r"bandeja\..*", "bandeja.clica", "ipc.modo ipc.perfil unidade.diario unidade.estado",
          valores={"item": "{item}"}),
    Regra(r"cli\..*", "cli.roda", "cli.saida", valores={"comando": "{item}"}),
    Regra(r"evento\.(button|state)\..*", "controle.botao", EVENTO, origem=DUALSENSE),
    Regra(r"evento\.battery\..*", "controle.bateria", EVENTO, origem=DUALSENSE),
    Regra(r"evento\.controller\.connected", "controle.volta", EVENTO, origem=DUALSENSE),
    Regra(r"evento\.controller\.disconnected", "controle.sai", EVENTO, origem=DUALSENSE),
    Regra(r"evento\.(led|trigger|perfil|modo)\..*", "ipc.pede", EVENTO),
    Regra(r"evento\.(mic|microfone)\..*", "som.fala", EVENTO),
    Regra(r"evento\.(som|jogo\.som).*", "som.toca", EVENTO),
    Regra(r"evento\.jogo\.(vibracao|haptica)", "jogo.vibra", EVENTO),
    Regra(r"evento\.jogo\.gatilho", "jogo.gatilho", EVENTO),
    Regra(r"evento\.jogo\.fechou", "jogo.fecha", EVENTO),
    Regra(r"evento\.jogo\..*", "jogo.abre", EVENTO),
    Regra(r"evento\.acessorios\..*", "porta.pede controle.botao", EVENTO),
    Regra(r"maquina\.controle_chega", "controle.volta", "ipc.controles ipc.jogador unidade.controles luz.jogador",
          origem=DUALSENSE),
    Regra(r"maquina\.dois_de_uma_vez", "controle.juntos", "ipc.controles ipc.jogador unidade.controles luz.jogador",
          origem=DUALSENSE),
    Regra(r"maquina\.controle_sai", "controle.sai", "ipc.controles unidade.controles", origem=DUALSENSE),
    Regra(r"maquina\.volta_na_mesma_porta", "controle.volta", "ipc.jogador luz.jogador luz.barra",
          valores={"porta": "mesma"}, origem=DUALSENSE),
    Regra(r"maquina\.volta_noutra_porta", "controle.volta", "ipc.jogador luz.jogador luz.barra",
          valores={"porta": "outra"}, origem=DUALSENSE),
    Regra(r"maquina\.troca_radio_e_cabo", "controle.volta", "ipc.transporte luz.jogador",
          valores={"transporte": PREENCHER}, origem=DUALSENSE),
    Regra(r"maquina\.controle_emudece", "controle.silencio", "jogo.solto jogo.eixo jogo.preso", origem=DUALSENSE),
    Regra(r"maquina\.radio_perde_pacote", "controle.perda controle.buraco",
          "unidade.diario ipc.controles unidade.controles jogo.atraso", origem=DUALSENSE),
    Regra(r"maquina\.servico_reinicia", "servico.reinicia", "unidade.vidas unidade.estado luz.jogador"),
    Regra(r"maquina\.servico_morre", "servico.morre", "unidade.reinicios unidade.vidas unidade.estado"),
    Regra(r"maquina\.liga_o_pc", "servico.sobe sessao.entra", "unidade.estado"),
    Regra(r"maquina\.conta_sai_da_frente", "maquina.conta", "no.virtuais jogo.controle",
          valores={"na_frente": "False"}),
    Regra(r"maquina\.conta_volta_a_frente", "maquina.conta", "no.virtuais jogo.controle",
          valores={"na_frente": "True"}),
    Regra(r"maquina\.suspende", "maquina.suspende", "unidade.controles luz.jogador", "humano",
          porque="a máquina virtual não suspende: o virtio-pci devolve -95 e ela não volta"),
    Regra(r"maquina\.som_reinicia", "som.reinicia", "som.nivel som.lugares som.semelhanca microfone.fonte"),
    Regra(r"maquina\.radio_reinicia", "maquina.radio_reinicia", "unidade.controles luz.jogador", "humano",
          porque="a máquina virtual não tem adaptador Bluetooth"),
    Regra(r"maquina\.jogo_abre", "jogo.abre quadros.compara quadros.abre",
          "ipc.perfil unidade.diario quadros.valida quadros.espera"),
    Regra(r"maquina\.jogo_fecha", "jogo.fecha", "ipc.perfil unidade.diario"),
    Regra(r"maquina\.instala", "maquina.instala", "maquina.arquivos"),
    Regra(r"maquina\.desinstala", "maquina.desinstala", "maquina.arquivos"),
    Regra(r"maquina\.entrada_usb_muda", "controle.volta", "unidade.diario", valores={"porta": "outra"},
          origem=DUALSENSE),
    Regra(r"maquina\.wifi_muda", "", "tela.texto", "humano",
          porque="a máquina virtual não tem placa de Wi-Fi; a leitura da banda se prova com a saída gravada do sistema"),
)

EVENTOS_DA_MAQUINA: tuple[tuple[str, str, str], ...] = (
    ("controle_chega", "daemon/connection.py", "def _publicar_quem_entrou"),
    ("controle_sai", "core/events.py", "CONTROLLER_DISCONNECTED"),
    ("dois_de_uma_vez", "daemon/connection.py", "def _quem_entrou"),
    ("volta_na_mesma_porta", "daemon/connection.py", "class SinoDaVolta"),
    ("volta_noutra_porta", "daemon/connection.py", "def _o_barramento_hid_mudou"),
    ("troca_radio_e_cabo", "daemon/connection.py", "def _quem_passa_para_o_cabo"),
    ("controle_emudece", "core/buraco_da_entrada.py", "def "),
    ("radio_perde_pacote", "daemon/subsystems/governador_do_radio.py", "def "),
    ("radio_reinicia", "integrations/bluez_dbus.py", '"NameOwnerChanged"'),
    ("entrada_usb_muda", "daemon/subsystems/ouvido_do_usb.py", "def "),
    ("som_reinicia", "daemon/subsystems/alto_falante.py", "def vigiar_o_grafo"),
    ("servico_reinicia", "daemon/lifecycle.py", "SIGTERM"),
    ("servico_morre", "../../assets/hefesto-dualsense4unix.service", "Restart=on-failure"),
    ("liga_o_pc", "daemon/lifecycle.py", "def _os_nos_virtuais_quando_a_acl_chegar"),
    ("conta_sai_da_frente", "daemon/lifecycle.py", "def _os_nos_virtuais_quando_a_acl_sair"),
    ("conta_volta_a_frente", "daemon/lifecycle.py", "def _os_nos_virtuais_quando_a_acl_chegar"),
    ("suspende", "core/backend_pydualsense.py", "CLOCK_BOOTTIME"),
    ("jogo_abre", "core/events.py", "JOGO_IDENTIDADE"),
    ("jogo_fecha", "core/events.py", "JOGO_FECHOU"),
    ("wifi_muda", "integrations/faixa_do_wifi.py", "def "),
    ("instala", "../../install.sh", "--dry-run"),
    ("desinstala", "../../uninstall.sh", "#!"),
)


def _slug(texto: str) -> str:
    cru = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", cru).strip("_")


def _dos_controles(ligados: tuple[str, ...]) -> Iterator[Coisa]:
    with (RAIZ / CONTROLES).open(encoding="utf-8", newline="") as aberto:
        for linha in csv.DictReader(aberto):
            vale = tuple(t for t, coluna in zip(DOS_DOIS, ("cabo_aciona", "radio_aciona"), strict=True)
                         if linha[coluna] not in ("não", ""))
            if vale:
                dono = "" if linha["controle"] == "dualsense" else f"@{linha['controle']}"
                yield Coisa(linha["chave"] + dono, "recurso", CONTROLES, vale, ligados)


def _da_bandeja() -> Iterator[Coisa]:
    onde = f"{PRODUTO}/app/tray.py"
    for no in ast.walk(ast.parse((RAIZ / onde).read_text(encoding="utf-8"))):
        if isinstance(no, ast.Call) and isinstance(no.func, ast.Attribute) and no.func.attr.endswith("MenuItem"):
            for texto in (a.value for a in ast.walk(no) if isinstance(a, ast.Constant)):
                if isinstance(texto, str):
                    yield Coisa(f"bandeja.{_slug(texto)}", "bandeja", onde)


def _do_menu_da_janela(onde: str) -> Iterator[Coisa]:
    for no in ast.parse((RAIZ / onde).read_text(encoding="utf-8")).body:
        if isinstance(no, ast.Assign) and isinstance(no.value, ast.Dict):
            nome = getattr(no.targets[0], "id", "")
            if nome.startswith("ITENS_DO_MENU_") or nome == "O_QUE_O_MENU_MEXE":
                for chave in no.value.keys:
                    if isinstance(chave, ast.Constant):
                        yield Coisa(f"tela.todas.{chave.value}", "tela", onde)


def _da_maquina() -> Iterator[Coisa]:
    for nome, arquivo, trecho in EVENTOS_DA_MAQUINA:
        caminho = (RAIZ / PRODUTO / arquivo).resolve()
        if not caminho.is_file() or trecho not in caminho.read_text(encoding="utf-8"):
            raise SystemExit(f"mapa: o evento {nome} perdeu a âncora «{trecho}» em {arquivo}")
        do_controle = nome.startswith(("controle_", "volta_", "dois_", "troca_"))
        yield Coisa(f"maquina.{nome}", "maquina", caminho.relative_to(RAIZ).as_posix(),
                    DOS_DOIS if do_controle else ())


def _comandos(grupo: Any, antes: str = "") -> Iterator[str]:
    for nome, comando in sorted(grupo.commands.items()):
        if hasattr(comando, "commands"):
            yield from _comandos(comando, f"{antes}{nome}.")
        else:
            yield antes + nome


def _da_janela() -> Iterator[Coisa]:
    pacotes = importlib.import_module("hefesto_dualsense4unix.interface.pacotes")
    pacotes._carregar_tudo()
    for (pagina, nome), funcao in sorted(pacotes.GESTOS.items()):
        onde = f"src/{funcao.__module__.replace('.', '/')}.py"
        lugar = "todas" if pagina == "*" else pagina.removesuffix(".html")
        yield Coisa(f"tela.{lugar}.{nome}", "tela", onde, mexe=pacotes.GESTOS_QUE_MEXEM.get((pagina, nome), ""))
    paginas = importlib.import_module("hefesto_dualsense4unix.interface.gerar").PAGINAS
    for modulo, pagina in sorted(paginas.items(), key=lambda p: p[1]):
        yield Coisa(f"aba.{pagina.removesuffix('.html')}", "aba", f"{PRODUTO}/interface/{modulo}.py")


def _do_produto() -> Iterator[Coisa]:
    def modulo(nome: str) -> Any:
        return importlib.import_module(f"hefesto_dualsense4unix.{nome}")

    def varias(prefixo: str, classe: str, onde: str, nomes: Iterable[str], **mais: Any) -> Iterator[Coisa]:
        return (Coisa(f"{prefixo}.{n}", classe, f"{PRODUTO}/{onde}", **mais) for n in dict.fromkeys(nomes))

    modos = modulo("core.modos")
    ligados = tuple(m.chave for m in modos.da_fileira(modos.LIGADO))
    todo = {"transportes": DOS_DOIS, "modos": ligados}
    yield from _dos_controles(ligados)
    leitor, botoes = modulo("core.evdev_reader"), modulo("core.acoes_de_botao")
    digitais = tuple(leitor.BOTOES_DO_LEITOR.values())
    fora = {*digitais, *(b.removesuffix("_btn") for b in digitais), botoes.EIXO_ESQUERDO, botoes.EIXO_DIREITO}
    yield from varias("botao", "entrada", "core/evdev_reader.py",
                      [*digitais, *leitor.BOTOES_DO_EDGE.values()], **todo)
    yield from varias("botao", "entrada", "core/acoes_de_botao.py",
                      [b for b in botoes.BOTOES if b not in fora], **todo)
    estado = modulo("core.controller").ControllerState.__dataclass_fields__
    eixos = [n.removeprefix("raw_").removesuffix("_raw") for n in estado if re.fullmatch(r"[lr]2_raw|raw_[lr][xy]", n)]
    yield from varias("eixo", "entrada", "core/controller.py", eixos, **todo)
    yield from varias("eixo", "entrada", "core/evdev_reader.py",
                      [f"giro_{e}" for e, _ in leitor._EIXOS_DO_GIRO]
                      + [f"aceleracao_{e}" for e, _ in leitor._EIXOS_DA_ACELERACAO], **todo)
    gestos = modulo("core.acoes_do_gesto")
    yield from varias("gesto", "entrada", "core/acoes_do_gesto.py", gestos.TODOS_OS_GESTOS, **todo)
    yield from varias("acao.gesto", "ação", "core/acoes_do_gesto.py", gestos.ACOES)
    yield from varias("acao.botao", "ação", "core/acoes_de_botao.py", (_slug(a) for a in botoes.ACOES))
    for tipo, onde, nomes in (
        ("gatilho", "core/trigger_effects.py", modulo("core.trigger_effects").PRESET_FACTORIES),
        ("imersao", "profiles/efeitos_de_imersao.py", modulo("profiles.efeitos_de_imersao").POR_CHAVE),
        ("luz", "profiles/schema.py", sorted(modulo("profiles.schema").TODAS_AS_BASES_DA_LUZ)),
        ("motor", "profiles/padroes_dos_motores.py", modulo("profiles.padroes_dos_motores").ESCOLHAS),
        ("haptica", "profiles/formas_de_haptica.py", modulo("profiles.formas_de_haptica").ESCOLHAS),
    ):
        yield from varias(f"efeito.{tipo}", "efeito", onde, nomes, transportes=DOS_DOIS)
    yield from varias("modo", "modo", "core/modos.py", (m.chave for m in modos.MODOS), transportes=DOS_DOIS)
    ipc = importlib.import_module("check_contrato_ipc")
    yield from varias("ipc", "ipc", "daemon/ipc_server.py", sorted(m for m, _ in ipc.do_codigo()))
    yield from varias("porta", "ipc", "mods/porta.py", sorted(modulo("mods.porta").METODOS_DA_PORTA))
    comando = importlib.import_module("typer.main").get_command(modulo("cli.app").app)
    yield from varias("cli", "cli", "cli/app.py", _comandos(comando))
    topicos = modulo("core.events").EventTopic
    yield from varias("evento", "evento", "core/events.py",
                      (v for n, v in vars(topicos).items() if n.isupper()))
    yield from _da_janela()


def ler_a_fonte() -> list[Coisa]:
    saida: dict[str, Coisa] = {}
    for coisa in (*_do_produto(), *_do_menu_da_janela(f"{PRODUTO}/interface/hefesto_vivo.py"), *_da_bandeja(),
                  *_da_maquina()):
        saida.setdefault(coisa.chave, coisa)
    return list(saida.values())


def fonte() -> list[Coisa]:
    with tempfile.TemporaryDirectory(prefix="bmapa-") as lar:
        ambiente = {**os.environ, "HOME": lar, "XDG_RUNTIME_DIR": lar, "PYTHONDONTWRITEBYTECODE": "1",
                    "PYTHONPATH": f"{RAIZ / 'src'}:{RAIZ / 'scripts'}:{os.environ.get('PYTHONPATH', '')}"}
        for nome in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
            ambiente.pop(nome, None)
        feito = subprocess.run([sys.executable, str(Path(__file__).resolve()), "fonte"], env=ambiente, cwd=RAIZ,
                               capture_output=True, text=True, check=False)
    if feito.returncode != 0:
        raise SystemExit(f"mapa: a fonte não se leu\n{feito.stderr[-2000:]}")
    linhas = json.loads(feito.stdout.splitlines()[-1])
    return [Coisa(**{**x, "transportes": tuple(x["transportes"]), "modos": tuple(x["modos"])}) for x in linhas]


PECAS = ("casa", "controle", "olhos", "jogo", "som", "tela", "pedidos", "pousado")
RAIZ_DAS_PECAS = CENARIOS.parent


def pecas(pasta: Path = RAIZ_DAS_PECAS) -> Pecas:
    gestos: set[str] = set()
    canais: set[str] = set()
    for arquivo in sorted(pasta.glob("*.py")):
        nomes = {getattr(alvo, "id", "") for no in ast.parse(arquivo.read_text(encoding="utf-8")).body
                 for alvo in (no.targets if isinstance(no, ast.Assign) else [getattr(no, "target", None)])}
        if arquivo.name == Path(__file__).name or not nomes & {"ESTIMULOS", "OBSERVADORES"}:
            continue
        try:
            modulo = importlib.import_module(f"bancada.{arquivo.stem}")
        except ImportError as erro:
            raise SystemExit(f"mapa: a peça {arquivo.name} não se importa: {erro}") from erro
        gestos.update(*(fabrica().gestos for fabrica in getattr(modulo, "ESTIMULOS", ())))
        canais.update(*(fabrica().canais for fabrica in getattr(modulo, "OBSERVADORES", ())))
    return Pecas(frozenset(gestos), frozenset(canais))


def pecas_de_fora(pasta: Path = RAIZ_DAS_PECAS) -> list[str]:
    return [p for p in PECAS if not (pasta / f"{p}.py").is_file()]


def regra_de(coisa: Coisa) -> Regra | None:
    regra = next((r for r in REGRAS if re.fullmatch(r.chaves, coisa.chave)), None)
    if regra is None or not coisa.mexe:
        return regra
    return replace(regra, olho=f"{regra.olho} {DO_QUE_GRAVA}")


def valores_de(coisa: Coisa, moldes: Mapping[str, str]) -> dict[str, Any]:
    partes = coisa.chave.split(".", 2 if coisa.chave.startswith(("efeito.", "tela.", "acao.")) else 1)
    item = partes[-1]
    nomes = {"item": item, "lugar": partes[1], "eixo": item.rsplit("_", 1)[-1]}
    cheios: dict[str, Any] = {n.format(**nomes): v if v == "{acorde}" else v.format(**nomes)
                              for n, v in moldes.items()}
    acorde = [SETAS.get(b, b) for b in item.split("_")]
    return {n: acorde if v == "{acorde}" else v for n, v in cheios.items() if v != "todas"}


def pedidos_de(coisa: Coisa, moldes: Mapping[str, str]) -> set[str]:
    return set().union(*({n} if v == PREENCHER else _textos(v) for n, v in valores_de(coisa, moldes).items()))


def _textos(valor: Any) -> set[str]:
    if isinstance(valor, Mapping):
        return set(valor).union(*map(_textos, valor.values()))
    if isinstance(valor, (list, tuple)):
        return set().union(*map(_textos, valor))
    return {str(valor)}


def pares_em_ordem(coisa: Coisa) -> list[tuple[str, str]]:
    return [(m, t) for m in (coisa.modos or ("",)) for t in (coisa.transportes or ("",))]


def pares_de(coisa: Coisa) -> set[tuple[str, str]]:
    return set(pares_em_ordem(coisa))


def grupo_de(coisa: Coisa) -> str:
    if coisa.classe == "recurso":
        return GRUPO_DO_RECURSO.get(coisa.chave.split(".")[0], "")
    return GRUPO_DA_CLASSE.get(coisa.classe, "")


def nome_tecnico(coisa: Coisa) -> str:
    return coisa.chave.rpartition(".")[2] if coisa.classe == "tela" else coisa.chave.partition(".")[2]


def ler_rotulos(arquivo: Path) -> dict[str, str]:
    if not arquivo.is_file():
        return {}
    with arquivo.open(encoding="utf-8", newline="") as aberto:
        return {linha["chave"]: linha["rotulo"] for linha in csv.DictReader(aberto)}


def quadro_de(coisa: Coisa, estados: Mapping[tuple[str, str], str]) -> str:
    return " ".join(f"{m}/{t}={estados[m, t]}" for m, t in pares_em_ordem(coisa) if m or t)


def _ve(canal: str, olhos: Iterable[str]) -> bool:
    return any(canal == olho or canal.startswith(f"{olho}.") for olho in olhos)


def _da_varredura(roteiro: Iterable[Passo | Espera]) -> bool:
    varreu = False
    for item in roteiro:
        if isinstance(item, Passo):
            varreu = varreu or item.faz == VARREDURA
        elif varreu and (item.canal, item.igual) == FIM_DA_VARREDURA and not (item.ausente or item.morde):
            return True
    return False


def pares_provados(coisa: Coisa, regra: Regra, cenario: Cenario) -> set[tuple[str, str]]:
    if NIVEIS.index(cenario.nivel) < NIVEIS.index(regra.nivel) or cenario.nivel == "humano" or arranca_a_cura(cenario):
        return set()
    if coisa.classe in DA_VARREDURA and _da_varredura(cenario.roteiro):
        return pares_de(coisa)
    estimulos, olhos = set(regra.estimulo.split()), set(regra.olho.split())
    pedidos, arrumos, preparam = pedidos_de(coisa, regra.valores), pedidos_de(coisa, regra.arruma), regra.prepara.split()
    lugares = {a.lugar: a.transporte for a in cenario.mesa if a.modelo == regra.modelo or not coisa.transportes}
    lugares |= {i.em: "radio" for i in cenario.roteiro if isinstance(i, Passo) and i.faz == "ar.pareia" and i.em}
    modo = pedido = MODO_DE_PARTIDA
    arrumado: dict[str, set[str]] = {}
    feitos: set[int | None] = set()
    ultimo: set[int | None] = set()
    provados: set[tuple[str, str]] = set()
    for item in cenario.roteiro:
        if isinstance(item, Espera) and item.canal == CONFIRMA_O_MODO and not (modo or item.ausente or item.morde):
            modo = _no_mapa(str(item.igual))
        if isinstance(item, Passo):
            if item.faz == GESTO_DO_MODO:
                antes, pedido = pedido, _no_mapa(str(item.valores.get("modo", "")))
                modo, feitos, ultimo = "", set(), set()
                if antes == pedido:
                    continue
            if item.faz in preparam:
                arrumado[item.faz], feitos, ultimo = _textos(item.valores), set(), set()
            pronto = arrumos <= set().union(*arrumado.values())
            if item.faz in estimulos:
                alcanca = {*lugares, None} if item.em is None else {item.em}
                faz = pronto and pedidos <= {_no_mapa(x) for x in _textos(item.valores)}
                feitos, ultimo = (feitos | alcanca, alcanca) if faz else (feitos - alcanca, ultimo - alcanca)
        elif coisa.classe == "modo" and item.canal == CONFIRMA_O_MODO and coisa.chave != f"modo.{modo}":
            continue
        elif _ve(item.canal, olhos) and not (item.ausente or item.morde) and _tem_criterio(item) and feitos:
            if item.em is not None:
                vistos = {item.em} & feitos
            else:
                vistos = ultimo if len(ultimo - {None}) == 1 or SEM_LUGAR.fullmatch(item.canal) else set()
            qual = modo if coisa.modos else ""
            provados |= {(qual, lugares[n]) for n in vistos if n in lugares} if coisa.transportes else {(qual, "")}
    return provados & pares_de(coisa)


def _no_mapa(modo: str) -> str:
    return next((chave for chave, nome in NO_SERVICO.items() if nome == modo), modo)


def _tem_criterio(espera: Espera) -> bool:
    return (espera.igual, espera.minimo, espera.maximo) != (None, None, None)


def _falta(coisa: Coisa, regra: Regra, tem: Pecas, provados: set[tuple[str, str]]) -> list[str]:
    diz = [regra.porque] if regra.porque else []
    if regra.nivel != "humano":
        if not set(regra.estimulo.split()) & tem.gestos:
            diz.append("nenhuma peça faz")
        if not any(_ve(canal, regra.olho.split()) for canal in tem.canais):
            diz.append("nenhuma peça vê")
        if regra.origem == SUPOSTA:
            diz.append("a resposta do aparelho é suposta")
        faltam = pares_de(coisa) - provados
        if faltam:
            diz.append(_nos_pares("sem cenário", faltam, coisa))
    return diz


def _nos_pares(diz: str, pares: set[tuple[str, str]], coisa: Coisa) -> str:
    return diz if pares == pares_de(coisa) else f"{diz} em " + " e ".join(" ".join(p).strip() for p in sorted(pares))


def corridas_de(recibos: Mapping[tuple[str, str], Mapping[str, str]], somas: Mapping[str, str]) -> dict[str, str]:
    return {nome: VALE if recibo["soma"] == somas[nome] else VELHA for (nome, lado), recibo in recibos.items()
            if lado == DEPOIS and nome in somas and recibo["estado"] == "passou" and diz_a_maquina(recibo)}


def _o_mais_novo(recibos: Recibos, lado: str, campo: str, nomes: Iterable[str]) -> str:
    return max(((r["data"], r[campo]) for nome in nomes if (r := recibos.get((nome, lado))) and r[campo]),
               default=("", ""))[1]


def _principal(kernel: str) -> str:
    return ".".join(kernel.split(".")[:2])


def conferencias_de(recibos: Recibos, somas: Mapping[str, str], cenarios: Sequence[Cenario]) -> Conferencias:
    por_modelo: dict[str, set[str]] = {}
    for cenario in cenarios:
        for aparelho in cenario.mesa:
            por_modelo.setdefault(aparelho.modelo, set()).add(cenario.id)
    kernel, soma = _principal(_o_mais_novo(recibos, DEPOIS, "kernel", somas)), soma_do_modelo()
    saida: Conferencias = {}
    for modelo, nomes in por_modelo.items():
        hoje = (soma, _o_mais_novo(recibos, APARELHO, "firmware", nomes), kernel)
        for nome in nomes:
            if (recibo := recibos.get((nome, APARELHO))) and e_verde(recibo):
                dito = (recibo["produto"], recibo["firmware"], _principal(recibo["kernel"]))
                saida[nome, modelo] = (all(hoje) and dito == hoje and recibo["soma"] == somas.get(nome), recibo)
    return saida


def _por_fio(coisa: Coisa, regra: Regra, citam: Iterable[Cenario],
             conferencias: Conferencias) -> dict[str, tuple[bool, dict[str, str]]]:
    fios: dict[str, tuple[bool, dict[str, str]]] = {}
    for cenario in citam:
        if achada := conferencias.get((cenario.id, regra.modelo)):
            for fio in {t for _, t in pares_provados(coisa, regra, cenario) if t}:
                fios[fio] = max(fios.get(fio, achada), achada, key=lambda c: (c[0], c[1]["data"]))
    return fios


def montar(coisas: Sequence[Coisa], cenarios: Sequence[Cenario], tem: Pecas,
           corridas: Mapping[str, str] | None = None,
           conferencias: Conferencias | None = None,
           rotulos: Mapping[str, str] | None = None) -> tuple[list[dict[str, str]], int, int]:
    linhas, descoberto, sem_corrida = [], 0, 0
    for coisa in coisas:
        regra = regra_de(coisa) or Regra(coisa.chave, "", "")
        citam = [c for c in cenarios if coisa.chave in c.prova]
        por_corrida: dict[str, set[tuple[str, str]]] = {VALE: set(), VELHA: set(), "": set()}
        for cenario in citam:
            por_corrida[(corridas or {}).get(cenario.id, "")] |= pares_provados(coisa, regra, cenario)
        correu, velhos = por_corrida[VALE], por_corrida[VELHA] - por_corrida[VALE]
        provados = set().union(*por_corrida.values())
        falta = _falta(coisa, regra, tem, provados) if regra.estimulo or regra.porque else []
        falta += [_nos_pares(diz, pares, coisa) for diz, pares in
                  (("sem corrida", provados - correu - velhos), (VELHA, velhos)) if pares]
        descoberto += len(pares_de(coisa) - (set() if regra.origem == SUPOSTA else provados))
        fios = _por_fio(coisa, regra, citam, conferencias or {})
        fieis = {fio for fio, (vale, _) in fios.items() if vale}
        prontos = set() if regra.origem == SUPOSTA else correu
        estados = {par: FALTA if par not in prontos else FIEL if par[1] in fieis else PRONTO for par in pares_de(coisa)}
        pares = Counter(estados.values())
        sem_corrida += pares[FALTA]
        linhas.append({
            "chave": coisa.chave, "classe": coisa.classe, "onde": coisa.onde, "estimulo": regra.estimulo,
            "olho": regra.olho, "nivel": regra.nivel, "transportes": " ".join(coisa.transportes),
            "modos": " ".join(coisa.modos), "cenarios": " ".join(sorted(c.id for c in citam)),
            "origem_da_resposta": regra.origem, "falta": "; ".join(falta),
            "estado": next(e for e in DO_PIOR_AO_MELHOR if pares[e]),
            "pares": "; ".join(f"{e} {pares[e]}" for e in DO_PIOR_AO_MELHOR if pares[e]),
            "conferida": "; ".join(f"{fio}: " + ", ".join(fios[fio][1][c] for c in DA_CONFERENCIA) for fio in sorted(fios)),
            "grupo": grupo_de(coisa), "rotulo": (rotulos or {}).get(coisa.chave) or nome_tecnico(coisa),
            "quadro": quadro_de(coisa, estados),
        })
    return linhas, descoberto, sem_corrida


def em_csv(linhas: Iterable[Mapping[str, str]]) -> str:
    saida = io.StringIO()
    escritor = csv.DictWriter(saida, COLUNAS, lineterminator="\n")
    escritor.writeheader()
    escritor.writerows(linhas)
    return saida.getvalue()


def ler_cenarios(pasta: Path = CENARIOS) -> tuple[list[Cenario], list[str]]:
    lidos, ruins = [], []
    for arquivo in sorted(pasta.glob("**/*.json")):
        try:
            cenario = ler_cenario(arquivo)
        except (KeyError, TypeError, ValueError) as erro:
            ruins.append(f"{arquivo.name}: o cenário não se lê: {type(erro).__name__}: {erro}")
            continue
        if PREENCHER in arquivo.read_text(encoding="utf-8"):
            ruins.append(f"{arquivo.name}: ainda tem {PREENCHER}")
        lidos.append(cenario)
    vezes = Counter(c.id for c in lidos)
    return lidos, ruins + [f"dois cenários com o id {i}" for i, n in vezes.items() if n > 1]


def ruins_dos_cenarios(coisas: Sequence[Coisa], cenarios: Sequence[Cenario]) -> list[str]:
    por_chave = {c.chave: c for c in coisas}
    diz = []
    for cenario in cenarios:
        cobre = not (arranca_a_cura(cenario) or cenario.reproduz or cenario.nivel == "humano")
        do_mapa = [p for p in cenario.prova if not DE_FORA_DO_MAPA.fullmatch(p)]
        if not do_mapa and not any(DO_ROTEIRO.fullmatch(p) for p in cenario.prova):
            diz.append(f"{cenario.id}: não cita nenhuma chave do mapa nem passo do roteiro em «prova»")
        for chave in do_mapa:
            coisa = por_chave.get(chave)
            regra = regra_de(coisa) if coisa else None
            if coisa is None:
                diz.append(f"{cenario.id}: cita {chave}, que não está no mapa")
            elif cobre and regra is not None and not pares_provados(coisa, regra, cenario):
                pede = " ".join(f"{n}={v}" for n, v in valores_de(coisa, {**regra.arruma, **regra.valores}).items())
                diz.append(f"{cenario.id}: cita {chave} e não a prova; o roteiro pede {regra.estimulo} {pede}"
                           f" e depois uma espera com valor em {regra.olho}, no nível {regra.nivel} ou acima")
    return diz


def ruins_das_pecas(cenarios: Sequence[Cenario], tem: Pecas) -> list[str]:
    diz = []
    for cenario in (c for c in cenarios if c.nivel != "humano"):
        pede = {i.faz for i in cenario.roteiro if isinstance(i, Passo)} - tem.gestos
        olha = {i.canal for i in cenario.roteiro if isinstance(i, Espera)} - tem.canais
        diz += [f"{cenario.id}: nenhuma peça faz {gesto}" for gesto in sorted(pede)]
        diz += [f"{cenario.id}: nenhuma peça vê {canal}" for canal in sorted(olha)]
    return diz


def _a_tabela(texto: str) -> dict[str, tuple[str, ...]] | None:
    for no in ast.parse(texto).body:
        alvos = no.targets if isinstance(no, ast.Assign) else [no.target] if isinstance(no, ast.AnnAssign) else []
        if TABELA in {getattr(a, "id", "") for a in alvos}:
            return ast.literal_eval(no.value)
    return None


def _texto_dito(no: ast.AST | None) -> str:
    return no.value if isinstance(no, ast.Constant) and isinstance(no.value, str) else ""


def ruins_dos_estimulos(gestos: frozenset[str], raiz: Path = RAIZ) -> list[str]:
    tabela = _a_tabela((raiz / TRADUCAO).read_text(encoding="utf-8"))
    if tabela is None:
        return [f"{TRADUCAO}: a tabela {TABELA} saiu; o mapa não sabe mais o nome que o serviço escreve"]
    ditos = [(gesto, f"{TRADUCAO}, em {evento}") for evento, seus in tabela.items() for gesto in seus]
    escritos: set[str] = set()
    for arquivo in sorted((raiz / "src").rglob("*.py")):
        texto = arquivo.read_text(encoding="utf-8")
        if "estimulo" not in texto and not any(evento in texto for evento in tabela):
            continue
        for no in (n for n in ast.walk(ast.parse(texto)) if isinstance(n, ast.Call)):
            onde = f"{arquivo.relative_to(raiz).as_posix()}:{no.lineno}"
            no_diario = isinstance(no.func, ast.Attribute) and no.func.attr in ESCREVEM
            ditos += [(dito, onde) for k in no.keywords if k.arg == "estimulo"
                      and (dito := _texto_dito(k.value) or SEM_NOME_ESCRITO * no_diario)]
            if no_diario and no.args:
                escritos.add(_texto_dito(no.args[0]))
    return [*(f"{onde}: o estímulo {gesto} não é gesto de nenhuma peça da bancada"
              for gesto, onde in ditos if gesto not in gestos),
            *(f"{TRADUCAO}: o evento {evento} está na tabela e ninguém o escreve em src/"
              for evento in tabela if evento not in escritos)]


def ruins_das_linhas(linhas: Sequence[Mapping[str, str]]) -> list[str]:
    diz = []
    for linha in linhas:
        if not (linha["estimulo"] and linha["olho"]) and not linha["falta"]:
            diz.append(f"{linha['chave']}: nasceu sem estímulo e sem olho; dê a ela uma linha em REGRAS")
        origem = linha["origem_da_resposta"]
        if origem not in ("", SUPOSTA) and not (RAIZ / origem).is_file():
            diz.append(f"{linha['chave']}: a origem {origem} não existe")
    return diz


def ruins_dos_rotulos(linhas: Sequence[Mapping[str, str]], rotulos: Iterable[str]) -> list[str]:
    onde = ROTULOS.relative_to(RAIZ) if ROTULOS.is_relative_to(RAIZ) else ROTULOS.name
    diz = [f"{x['chave']}: nasceu sem grupo; dê a ela um em GRUPO_DO_RECURSO ou GRUPO_DA_CLASSE"
           for x in linhas if not x["grupo"]]
    diz += [f"{x['chave']}: o nome «{x['rotulo']}» tem {len(x['rotulo'])} letras e cabem {LETRAS_DO_ROTULO};"
            f" escreva um mais curto em {onde}" for x in linhas if len(x["rotulo"]) > LETRAS_DO_ROTULO]
    por_nome: dict[tuple[str, str], list[str]] = {}
    for x in linhas:
        por_nome.setdefault((x["grupo"], x["rotulo"]), []).append(x["chave"])
    diz += [f"{' e '.join(chaves)}: o mesmo nome «{nome}» no grupo {grupo}; escreva outro em {onde}"
            for (grupo, nome), chaves in por_nome.items() if len(chaves) > 1]
    return [*diz, *(f"{c}: tem nome em {onde} e não está mais no mapa"
                    for c in sorted(set(rotulos) - {x["chave"] for x in linhas}))]


def ruins_da_catraca(descoberto: int) -> list[str]:
    if descoberto > TETO_DESCOBERTO:
        return [f"{descoberto} descobertos, o teto é {TETO_DESCOBERTO}: o que nasceu precisa de cenário, e `mapa.py proximo` dá o esqueleto"]
    return []


def ruins_das_corridas(sem_corrida: int) -> list[str]:
    if sem_corrida > TETO_SEM_CORRIDA:
        return [f"{sem_corrida} sem corrida, o teto é {TETO_SEM_CORRIDA}: rode com o rodar.py --vezes 3 o cenário novo, o que mudou ou o "
                "que reprovou, e leve o recibo à árvore com --gravar-recibo"]
    return []


def folga_dos_tetos(descoberto: int, sem_corrida: int) -> list[str]:
    contas = (("TETO_DESCOBERTO", TETO_DESCOBERTO, descoberto), ("TETO_SEM_CORRIDA", TETO_SEM_CORRIDA, sem_corrida))
    return [f"o {nome} pode descer de {teto} para {conta}" for nome, teto, conta in contas if conta < teto]


def ruins_dos_recibos(recibos: Iterable[str], cenarios: Iterable[str]) -> list[str]:
    return [f"{nome}: tem recibo e não é mais cenário; rode python3 scripts/bancada/mapa.py gerar"
            for nome in sorted(set(recibos) - set(cenarios))]


def ruins_do_arquivo(novo: Sequence[Mapping[str, str]], texto: str) -> list[str]:
    if texto == em_csv(novo):
        return []
    velhas = {x["chave"]: x for x in csv.DictReader(io.StringIO(texto))}
    novas = {x["chave"]: x for x in novo}
    diz = [f"{c}: está na fonte e não no mapa" for c in novas if c not in velhas]
    diz += [f"{c}: está no mapa e saiu da fonte" for c in velhas if c not in novas]
    diz += [f"{c}: a linha mudou" for c in novas if c in velhas and dict(novas[c]) != velhas[c]]
    return [*diz, "o mapa está defasado: rode python3 scripts/bancada/mapa.py gerar"]


def ruins_dos_passos(texto: str, chaves: Iterable[str]) -> list[str]:
    linhas = list(csv.DictReader(io.StringIO(texto)))
    conhecidas = set(chaves)
    diz = []
    if [x["passo"] for x in linhas] != [str(n) for n in range(1, len(linhas) + 1)]:
        diz.append("passos: a numeração pulou")
    for linha in linhas:
        nome = f"passo {linha['passo']}"
        if linha["nivel"] not in NIVEIS:
            diz.append(f"{nome}: nível desconhecido: {linha['nivel']}")
        if not linha["medida"]:
            diz.append(f"{nome}: sem a medida")
        if (linha["nivel"] == "humano" or linha["sobra"]) and not (linha["sobra"] and linha["porque"]):
            diz.append(f"{nome}: sobra humano sem dizer o que e por quê")
        diz += [f"{nome}: cita {c}, que não está no mapa" for c in linha["chaves"].split() if c not in conhecidas]
    return diz


def conferir(coisas: Sequence[Coisa]) -> tuple[list[str], int, int]:
    cenarios, ruins = ler_cenarios()
    tem = pecas()
    recibos, somas, rotulos = ler_recibos(RECIBOS), somas_dos_cenarios(), ler_rotulos(ROTULOS)
    linhas, descoberto, sem_corrida = montar(coisas, cenarios, tem, corridas_de(recibos, somas),
                                             conferencias_de(recibos, somas, cenarios), rotulos)
    texto = MAPA.read_text(encoding="utf-8") if MAPA.is_file() else ""
    passos = PASSOS.read_text(encoding="utf-8") if PASSOS.is_file() else ""
    diz = [*ruins, *ruins_das_linhas(linhas), *ruins_dos_rotulos(linhas, rotulos), *ruins_dos_cenarios(coisas, cenarios),
           *([*ruins_das_pecas(cenarios, tem), *ruins_dos_estimulos(tem.gestos)] if not pecas_de_fora() else []),
           *ruins_do_arquivo(linhas, texto), *ruins_da_catraca(descoberto),
           *ruins_das_corridas(sem_corrida), *ruins_dos_recibos((nome for nome, _ in recibos), somas),
           *ruins_dos_passos(passos, (c.chave for c in coisas))]
    return diz, descoberto, sem_corrida


def partida(coisa: Coisa, regra: Regra, estimulo: str, quantos: int) -> list[dict[str, Any]]:
    if regra.nivel != "kernel" or coisa.classe == "maquina" or estimulo == "servico.sobe":
        return []
    antes: list[dict[str, Any]] = [{"faz": "servico.sobe"},
                                   {"canal": "unidade.controles", "igual": quantos, "ate_s": 40}]
    if regra.olho.startswith("jogo.") and estimulo != "jogo.abre":
        antes += [{"faz": "jogo.abre"}, {"canal": "jogo.le", "minimo": quantos, "ate_s": 20}]
    return antes


def troca_de_modo(modo: str) -> list[dict[str, Any]]:
    return [{"faz": GESTO_DO_MODO, "valores": {"modo": modo}},
            {"canal": CONFIRMA_O_MODO, "igual": NO_SERVICO.get(modo, modo), "ate_s": 10}]


def esqueleto(coisa: Coisa, regra: Regra, faltam: set[tuple[str, str]]) -> dict[str, Any]:
    transportes = sorted({t for _, t in faltam if t}) or ["cabo"]
    mesa = [{"lugar": n, "transporte": t, **({} if regra.modelo == "dualsense" else {"modelo": regra.modelo})}
            for n, t in enumerate(transportes, 1)]
    estimulo = regra.estimulo.split()[0] if regra.estimulo else PREENCHER
    valores, arruma = valores_de(coisa, regra.valores), valores_de(coisa, regra.arruma)
    roteiro = partida(coisa, regra, estimulo, len(mesa))
    if estimulo == GESTO_DO_MODO:
        fora = next(m for m in ("dualsense", "xbox") if m != valores["modo"])
        roteiro += [*troca_de_modo(fora), *troca_de_modo(valores["modo"])]
        faltam = set()
    if arruma:
        roteiro.append({"faz": regra.prepara.split()[0], "valores": arruma})
    for modo in sorted({m for m, _ in faltam}, key=lambda m: (m != MODO_DE_PARTIDA, m)):
        if modo and modo != MODO_DE_PARTIDA:
            roteiro += troca_de_modo(modo)
        for aparelho in mesa if coisa.transportes else [{}]:
            em = {"em": aparelho["lugar"]} if aparelho else {}
            if estimulo == "controle.volta":
                roteiro.append({"faz": "controle.sai", **em})
            roteiro.append({"faz": estimulo, **em, "valores": valores})
            olho = regra.olho.split()[0]
            roteiro.append({"canal": olho, **({} if SEM_LUGAR.fullmatch(olho) else em), "igual": PREENCHER})
    return {"id": _slug(coisa.chave).replace("_", "-"), "prova": [coisa.chave], "nivel": regra.nivel, "mesa": mesa,
            "roteiro": roteiro}


ORDEM = ("entrada", "recurso", "maquina", "efeito", "modo", "ipc", "tela", "aba", "evento", "ação", "bandeja", "cli")


def proximos(coisas: Sequence[Coisa], cenarios: Sequence[Cenario], tem: Pecas) -> list[tuple[Coisa, Regra, set, str]]:
    achados = []
    for coisa, linha in zip(coisas, montar(coisas, cenarios, tem)[0], strict=True):
        regra = regra_de(coisa)
        if regra is None or regra.nivel == "humano" or not linha["falta"]:
            continue
        faltam = pares_de(coisa) - set().union(*(pares_provados(coisa, regra, c) for c in cenarios
                                                 if coisa.chave in c.prova))
        if faltam:
            achados.append((coisa, regra, faltam, linha["falta"]))
    return sorted(achados, key=lambda a: ("nenhuma peça" in a[3], SUPOSTA in a[3], ORDEM.index(a[0].classe)))


def main(argv: Sequence[str] | None = None) -> int:
    analise = argparse.ArgumentParser(prog="mapa.py")
    ordens = analise.add_subparsers(dest="ordem", required=True)
    for nome in ("gerar", "conferir", "resumo", "fonte"):
        ordens.add_parser(nome)
    ordens.add_parser("proximo").add_argument("--chave", default="")
    opcoes = analise.parse_args(argv)
    if opcoes.ordem == "fonte":
        print(json.dumps([c.__dict__ for c in ler_a_fonte()], ensure_ascii=False))
        return 0
    coisas = fonte()
    if opcoes.ordem == "conferir":
        ruins, descoberto, sem_corrida = conferir(coisas)
        print("\n".join(ruins) or f"mapa: {len(coisas)} chaves, {descoberto} descobertos, {sem_corrida} sem corrida")
        for folga in folga_dos_tetos(descoberto, sem_corrida):
            print(folga)
        if fora := pecas_de_fora():
            print(f"sem {', '.join(fora)} na árvore, o nome de gesto e de canal dos cenários não se conferiu")
        if velhos := sem_modulo_dito(ler_recibos(RECIBOS)):
            print(f"{len(velhos)} recibos sem o notebook e o módulo ditos: não contam como corrida; rode o cenário de novo")
        if novos := a_promover(ler_recibos(recibos_das_voltas()), ler_recibos(RECIBOS), somas_dos_cenarios(), Produto()):
            print(f"{len(novos)} recibos de voltas fora da árvore: python3 scripts/bancada/rodar.py --gravar-recibo")
        return int(bool(ruins))
    cenarios, ruins = ler_cenarios()
    if opcoes.ordem == "proximo":
        fila = [a for a in proximos(coisas, cenarios, pecas()) if opcoes.chave in ("", a[0].chave)]
        if not fila:
            print(f"nada a cobrir{' em ' + opcoes.chave if opcoes.chave else ''}", file=sys.stderr)
            return 1
        coisa, regra, faltam, falta = fila[0]
        print(f"{coisa.chave} ({coisa.onde}): {falta}", file=sys.stderr)
        print(json.dumps(esqueleto(coisa, regra, faltam), ensure_ascii=False, indent=2))
        return 0
    recibos, somas, rotulos = ler_recibos(RECIBOS), somas_dos_cenarios(), ler_rotulos(ROTULOS)
    linhas, descoberto, sem_corrida = montar(coisas, cenarios, pecas(), corridas_de(recibos, somas),
                                             conferencias_de(recibos, somas, cenarios), rotulos)
    if opcoes.ordem == "gerar":
        MAPA.write_text(em_csv(linhas), encoding="utf-8")
        gravar_recibos({chave: recibo for chave, recibo in recibos.items() if chave[0] in somas}, RECIBOS)
        print("\n".join([*ruins, *ruins_dos_rotulos(linhas, rotulos), *ruins_da_catraca(descoberto), *ruins_das_corridas(sem_corrida)]) or "mapa: gerado")
        for folga in folga_dos_tetos(descoberto, sem_corrida):
            print(folga)
        return 0
    for nome in ("classe", "nivel", "estado"):
        for valor, quantos in Counter(x[nome] for x in linhas).most_common():
            print(f"{nome:8} {valor:10} {quantos:5}")
    faltas = Counter(p for x in linhas for p in x["falta"].split("; ") if p.startswith("nenhuma"))
    print("\n".join(f"{n:5} {p}" for p, n in faltas.most_common()))
    print(f"{len(linhas)} chaves, {descoberto} descobertos, {sem_corrida} sem corrida")
    return 0


if __name__ == "__main__":
    sys.exit(main())
