from __future__ import annotations

import ast
import itertools
import pathlib
import re
import statistics
import sys
from typing import Any, get_args
import pytest
from hefesto_dualsense4unix.interface.pacotes import (
    GESTOS, TODOS_OS_LUGARES, a08_conexoes, a08_conexoes as conexoes,
    a08_conexoes as cx, a08_conexoes as p, Contexto, em_fundo,
)
from hefesto_dualsense4unix.utils.maquina import (
    caminho_da_maquina, carregar_maquina, entrada_do_lugar, lugar_de, MapaDaMesa, MaquinaConfig,
    MesaDeclarada, ordem_dos_adaptadores,
)
import json
from pathlib import Path
from hefesto_dualsense4unix.integrations import (
    arranjo_da_mesa as motor, bluez_dbus as bd, censo_do_barramento, central_do_radio as cr,
    cor_do_plastico, diario_do_radio, dicas_da_conexao, entrada_a_entrada, entrada_a_entrada as ee,
    faixa_do_wifi, mapa_das_portas as junta, plano_de_radio, queda_do_wifi, receptor_sem_fio,
    receptor_sem_fio as rsf,
)
from hefesto_dualsense4unix.integrations.lugar_declarado import declarar_a_maquina
from hefesto_dualsense4unix.integrations.mesa_de_radio import Adaptador, Mesa, RadioUsb
from hefesto_dualsense4unix.utils import area_de_transferencia, maquina as utils_maquina
from tests.unit.test_aba10_perfis import (
    _desenho, _na_lingua_falsa, _o_que_cada_opcao_manda, _sem_identificador,
)
from tests.unit.test_cabo_e_portas import (
    BOOT_1, DONGLE_BT, DUALSENSE, HUB, MOUSE, PCI_A, PCI_B, TECLADO as TECLADO_DO_FIO, Gabinete,
)
import dataclasses
from hefesto_dualsense4unix.interface import (
    aba08, dados_do_mapa, mesa_viva, onde, pacotes, pagina_do_mapa,
)
import time
from types import SimpleNamespace
from tests.unit import mesa_do_mockup as mock, radio_de_mentira as rm
from tests.unit.radio_de_mentira import AZUL, QUARTO, ROXO, SALA, VARANDA, VERDE, VERMELHO
from hefesto_dualsense4unix.interface.folha_da_casa import tamanho_que_cabe
from tests.unit import apoio_a_conexoes_cabe_na_tela as _tela
from tests.unit.apoio_a_conexoes_cabe_na_tela import _no_webkit
from tests.conftest import exigir_gi_real
import shutil
import subprocess
import math
from hefesto_dualsense4unix.cli.cmd_doctor import _linhas_do_firmware
from hefesto_dualsense4unix.core import curva_do_analogico as curva
from hefesto_dualsense4unix.core.backend_pydualsense import (
    LIMITE_DA_VIBRACAO_V2, conselho_do_firmware,
)
import os
import threading
from tests.unit.apoio_o_conectar_pareia_no_adaptador_escolhido import (
    Ensaio, id_da_tela, preparar_a_tela, preparar_o_diario,
)
from tests.unit.apoio_o_radio_parado_nao_acorda_com_uma_pergunta import _ha_o_barramento, Banca
from hefesto_dualsense4unix.integrations.censo_do_barramento import Censo
from hefesto_dualsense4unix.app import gui_prefs
from hefesto_dualsense4unix.app.actions.home_actions import (
    NATIVE_BT_FRAGIL_TEXT, texto_native_bt_fragil,
)
from hefesto_dualsense4unix.app.actions.status_actions import texto_de_controle_nao_adotado
from hefesto_dualsense4unix.daemon.subsystems.alto_falante import AltoFalanteSubsystem
from hefesto_dualsense4unix.integrations.bluez_dbus import AdaptadorDoBluez, AparelhoDoBluez
from hefesto_dualsense4unix.integrations.cor_do_plastico import RAZAO_DA_BORDA
from hefesto_dualsense4unix.integrations.exame_da_mesa import (
    ESTADO_ATENCAO, ESTADO_CERTO, ESTADO_NAO_SEI, Item,
)
from hefesto_dualsense4unix.integrations.ordens_da_mesa import (
    DERIVADO_DA_CONTA, MEDIDO_AQUI, TEXTO_DO_SELO, Linha, Ordem,
)
from hefesto_dualsense4unix.integrations.radio_da_mesa import quantos_com_som
from hefesto_dualsense4unix.interface.conexoes import html_do_mapa
from hefesto_dualsense4unix.interface.logica_do_mapa import (
    DICA_SEM_FACE, EXPLICACAO, GRAVA_NO_CLIQUE, ROTULO_SEM_FACE, LogicaDoMapa,
)
from hefesto_dualsense4unix.utils.color_contrast import razao_contraste
from hefesto_dualsense4unix.utils.rotulo_da_entrada import MAXIMO_DO_NOME_DA_ENTRADA
import ast
import copy
import csv
import unittest.mock


def _texto(caminho):
    return caminho.read_text(encoding="utf-8")


def _gravar(caminho, texto):
    return caminho.write_text(texto, encoding="utf-8")


RAIZ = pathlib.Path(__file__).resolve().parents[2]


INTERFACE = RAIZ / "src" / "hefesto_dualsense4unix" / "interface"


for _caminho in (str(RAIZ / "src"), str(INTERFACE)):
    if _caminho not in sys.path:
        sys.path.insert(0, _caminho)


PRO = {"name": "Pro Controller", "vid": "057e", "pid": "2009", "driver": "hid-nintendo"}


XBOX = {"name": "Xbox 360 Controller", "vid": "045e", "pid": "028e", "driver": "xpad"}


SN30 = {"name": "8BitDo SN30 Pro", "vid": "2dc8", "pid": "6003", "driver": "hid-generic"}


HORI = {"name": "Controle da HORI", "vid": "0f0d", "pid": "0092", "driver": "hid-generic"}


JOYCON = {"name": "Joy-Con (L)", "vid": "057e", "pid": "2006", "driver": "hid-nintendo"}


MODELO = {"057e:2009": "Pro Controller (modo Switch)", "045e:028e": "Xbox 360"}


SIMBOLO = {"057e:2009": "ext-pro", "045e:028e": "ext-xbox", "2dc8:6003": "ext-8bitdo"}


@pytest.fixture
def _sem_o_maquina_json_do_usuario(monkeypatch):
    monkeypatch.setattr(mesa_viva, "_declaracao_do_disco", lambda: MaquinaConfig.model_validate({}))


def _externo(base, bus, ordem):
    return {**base, "bus": bus, "uniq": f"aa:bb:cc:00:00:{ordem:02x}", "player_slot": ordem + 2}


def _linhas(*externos: dict[str, Any]):
    ctx = Contexto(state={"connected": True}, mesa=[], conectados=[], externos=list(externos))
    html = conexoes._html_dos_externos(ctx)
    return re.findall(r'<div class="ext-linha".*?</div>', html, re.S)


_sem_maquina_json = pytest.mark.usefixtures("_sem_o_maquina_json_do_usuario")
_com_gabinete_de_ensaio = pytest.mark.usefixtures("gabinete_de_ensaio")


@_sem_maquina_json
@pytest.mark.parametrize("bus", ["usb", "bluetooth"])
@pytest.mark.parametrize("base", [PRO, XBOX, SN30], ids=["pro", "xbox", "sn30"])
def test_cada_modelo_tem_o_seu_desenho_no_quadrado_no_cabo_e_no_radio(base, bus):
    (linha,) = _linhas(_externo(base, bus, 1))
    quadrados = re.findall(r'<span class="ext-desenho"[^>]*>(.*?)</span>', linha, re.S)
    assert len(quadrados) == 1
    simbolo = SIMBOLO[f"{base['vid']}:{base['pid']}"]
    assert f'<svg aria-hidden="true"><use href="#{simbolo}"/></svg>' in quadrados[0]
    assert re.match(r'<div class="ext-linha"[^>]*><span class="ext-desenho"', linha)


@_sem_maquina_json
@pytest.mark.parametrize("vp", ["057e:2009", "045e:028e"])
def test_o_nome_do_modelo_mora_na_dica_do_quadrado_e_nao_no_corpo_da_linha(vp):
    base = PRO if vp == "057e:2009" else XBOX
    (linha,) = _linhas(_externo(base, "usb", 1))
    assert f'data-dica="{MODELO[vp]}"' in linha and f'aria-label="{MODELO[vp]}"' in linha
    sem_atributos = re.sub(r"<[^>]+>", "|", linha)
    assert MODELO[vp] not in sem_atributos


@_sem_maquina_json
def test_o_que_nao_tem_desenho_proprio_leva_o_generico_e_quatro_externos_cabem_em_quatro_linhas():
    linhas = _linhas(_externo(PRO, "bluetooth", 1), _externo(XBOX, "usb", 2),
                     _externo(SN30, "bluetooth", 3), _externo(HORI, "usb", 4))
    assert len(linhas) == 4
    simbolos = [re.findall(r'<use href="#([^"]+)"/>', x) for x in linhas]
    assert simbolos == [["ext-pro"], ["ext-xbox"], ["ext-8bitdo"], ["ext-generico"]]


@_sem_maquina_json
@pytest.mark.parametrize("bus", ["usb", "bluetooth"])
def test_o_joy_con_nao_ganha_o_desenho_do_pro_controller(bus):
    (linha,) = _linhas(_externo(JOYCON, bus, 1))
    assert '<use href="#ext-generico"/>' in linha
    assert 'data-dica="Joy-Con (E)"' in linha


GABINETE = {
    "faces": [{"nome": "Traseira", "portas": ["1", "2"], "perto": False, "alto": False},
              {"nome": "Frontal", "portas": ["3"], "perto": True, "alto": False}],
    "portas": {"1": {"caminho": None}, "2": {"caminho": None}, "3": {"caminho": None}},
}


class _Ponte:
    def __init__(self):
        self.chamadas: list[tuple[str, tuple, dict]] = []

    def __getattr__(self, nome):
        def registrar(*args: Any, **kwargs: Any):
            self.chamadas.append((nome, args, kwargs))
            return True
        return registrar


@pytest.fixture
def logica(monkeypatch):
    nova = LogicaDoMapa(MapaDaMesa.model_validate(GABINETE))
    monkeypatch.setattr(conexoes, "_LOGICA", nova, raising=False)
    return nova


def _gesto(nome):
    fn = pacotes.gesto_da_pagina("08-conexoes.html", nome)
    assert fn is not None
    return fn


def _ctx():
    return Contexto(state={"active_profile": "regua"}, mesa=[], conectados=[], estados={})


def _o_mapa_vivo():
    return conexoes._html_do_mapa()


@_sem_maquina_json
def test_o_hub_acrescentado_nasce_filha_da_entrada_escolhida_com_o_nome(logica):
    assert logica.acrescentar_hub("2", "Hub da mesa") == "2a"
    assert logica.portas["2a"] == {"caminho": None, "filha_de": "2", "nome": "Hub da mesa"}
    assert logica.acrescentar_hub("3", "") == "3a" and "nome" not in logica.portas["3a"]
    assert logica.acrescentar_hub("1", "Entrada 1") == "1a" and "nome" not in logica.portas["1a"]


@_sem_maquina_json
def test_nome_acima_do_limite_recusa_e_nao_acrescenta_nada(logica):
    logica.perguntar_o_hub()
    assert logica.acrescentar_hub("2", "x" * (MAXIMO_DO_NOME_DA_ENTRADA + 1)) == ""
    assert "2a" not in logica.portas and logica.perguntando_o_hub is True


@_sem_maquina_json
def test_hub_so_nas_entradas_de_numero_sem_neta(logica):
    assert logica.entradas_para_o_hub() == ["1", "2", "3"]
    assert logica.acrescentar_hub("2a") == "" and logica.acrescentar_hub("9") == ""


@_sem_maquina_json
def test_o_gesto_abre_a_pergunta_sem_falar_com_o_daemon(logica):
    p = _Ponte()
    _gesto("novo-hub")(_ctx(), {}, p)
    assert logica.perguntando_o_hub is True and p.chamadas == []
    html = _o_mapa_vivo()
    assert 'aria-expanded="true"' in html and 'id="hub-pergunta"' in html
    assert re.findall(r'<option value="(\d+)">', html) == ["1", "2", "3"]


@_sem_maquina_json
def test_o_cancelar_fecha_a_pergunta_e_nao_grava(logica):
    p = _Ponte()
    _gesto("novo-hub")(_ctx(), {}, p)
    _gesto("novo-hub-cancelar")(_ctx(), {}, p)
    assert logica.perguntando_o_hub is False and p.chamadas == []
    assert "hub-pergunta" not in _o_mapa_vivo() and not logica.filhas_de("2")


@_sem_maquina_json
def test_o_acrescentar_grava_o_gabinete_inteiro_com_o_hub_dentro(logica):
    p = _Ponte()
    _gesto("novo-hub")(_ctx(), {}, p)
    _gesto("novo-hub-gravar")(_ctx(), {"forma": {"hub-entrada": "2", "hub-nome": "Hub da mesa"}}, p)
    assert [c[0] for c in p.chamadas] == ["machine_declare"]
    mapa = p.chamadas[0][1][0]["mapa"]
    assert mapa["faces"] and mapa["portas"]["2a"] == {
        "caminho": None, "filha_de": "2", "nome": "Hub da mesa"}
    assert logica.perguntando_o_hub is False
    html = _o_mapa_vivo()
    assert "hub-pergunta" not in html and "Hub da mesa" in html
    assert "Ligado na <b>Entrada 2</b>" in html


@_sem_maquina_json
def test_o_hub_diz_a_entrada_com_o_nome_que_o_usuario_deu(logica):
    logica.portas["2"]["nome"] = "Meio"
    logica.acrescentar_hub("2", "Hub da mesa")
    html = _o_mapa_vivo()
    assert "Ligado na <b>entrada Meio</b>" in html and "<b>Entrada 2</b>" not in html


@_sem_maquina_json
def test_o_acrescentar_recusa_dizendo_e_nao_grava(logica):
    p = _Ponte()
    _gesto("novo-hub")(_ctx(), {}, p)
    for forma in ({}, {"hub-entrada": "2", "hub-nome": "x" * (MAXIMO_DO_NOME_DA_ENTRADA + 1)},
                  {"hub-entrada": "9", "hub-nome": ""}):
        with pytest.raises((ValueError, RuntimeError)) as caiu:
            _gesto("novo-hub-gravar")(_ctx(), {"forma": forma}, p)
        assert len(str(caiu.value).strip()) >= 20
    assert p.chamadas == [] and logica.perguntando_o_hub is True


@_sem_maquina_json
def test_sem_entrada_no_desenho_a_pergunta_recusa_dizendo(monkeypatch):
    monkeypatch.setattr(conexoes, "_LOGICA", LogicaDoMapa(MapaDaMesa()), raising=False)
    with pytest.raises(RuntimeError, match="entrada"):
        _gesto("novo-hub")(_ctx(), {}, _Ponte())


@_sem_maquina_json
def test_o_quadrado_do_mapa_abre_cada_frase_com_maiuscula():
    html = html_do_mapa(
        [{"nome": "Traseira", "portas": ["1", "2"]}],
        quem_esta={"1": ("Mouse", "3-1")}, extensoes={"2": "2a"},
        veredito_de=lambda n, e: ("evite", "vale evitar", "colada no Mouse, na entrada 1"),
        rotulos={"vazia": "vazia", "por_extensao": "por extensão",
                 "nova_entrada": "Acrescentar entrada"},
        dicas={"esticada": "Foi você.", "enumera": "Enumera {c}.", "nova_entrada": "",
               "novo_hub": ""},
        nomes={}, pergunta=None)
    assert ">Vale evitar<" in html and ">Vazia<" in html and ">Por extensão<" in html
    assert "Colada no Mouse, na entrada 1" in html
    assert "Ligado na <b>Entrada 2</b>" in html
    for minuscula in (">vale evitar<", ">vazia<", ">por extensão<", ">ligado"):
        assert minuscula not in html


@_sem_maquina_json
def test_o_mapa_sem_face_diz_uma_frase_curta_e_a_explicacao_vai_na_dica():
    html = html_do_mapa([], quem_esta={}, extensoes={}, veredito_de=lambda n, e: ("", "", ""),
                        rotulos={"vazia": "", "por_extensao": "", "nova_entrada": ""},
                        dicas={"esticada": "", "enumera": "", "nova_entrada": "", "novo_hub": ""})
    assert ROTULO_SEM_FACE in html and DICA_SEM_FACE not in html.split("data-dica=")[0]
    assert f'data-dica="{DICA_SEM_FACE}"' in html
    assert ROTULO_SEM_FACE.count(".") == 1


@_sem_maquina_json
def test_o_mouse_que_nao_achou_a_faixa_pede_um_aparelho_no_bluetooth(monkeypatch):

    base = aba08.CENA_DO_RADIO
    cena = copy.deepcopy(base)
    lug = cena["lugares"][1]["id"]
    cena["vizinhos"] = [*cena.get("vizinhos", []), {
        "id": "aaaa:bbbb", "tipo": "mouse", "nome": "Mouse", "sugestao": "", "sugestao_tipo": "",
        "no": "", "lido": "", "produto": "", "receptor": True, "banda": None, "saude": None}]
    cena["canais_medidos"] = {**cena.get("canais_medidos", {}), lug: False}
    monkeypatch.setattr(conexoes, "_passo_da_linha", lambda _c: receptor_sem_fio.PASSO_NADA)
    html = conexoes.html_dos_canais(cena)
    assert "<span>Precisa de um aparelho no Bluetooth · Tentar de novo</span>" in html
    assert "Faixa não encontrada" not in html
    assert conexoes.TENTAR_DE_NOVO == "Precisa de um aparelho no Bluetooth · Tentar de novo"
    assert "Bluetooth" in conexoes.FAIXA_NAO_ACHADA
    assert "não só o controle" in conexoes.FAIXA_NAO_ACHADA


STORM = {"3-4.1": 5}


PENDRIVE = ("aa01", "0001", ("08", "06", "50"))


@pytest.fixture
def disco(tmp_path):
    alvo = caminho_da_maquina()
    assert alvo.is_relative_to(tmp_path)
    return alvo


@pytest.fixture
def mesa(tmp_path):
    gabinete = Gabinete(
        tmp_path / "sys",
        BOOT_1,
        encaixe={"usb3-port2": "hardwired", "usb4-port2": "hardwired"},
    )
    gabinete.plugar(3, "4", HUB, portas=4)
    gabinete.plugar(4, "4", HUB, portas=4)
    gabinete.plugar(3, "4.1", DONGLE_BT)
    gabinete.plugar(3, "2", DONGLE_BT)
    return gabinete


def _fluxo(gabinete):
    return ee.MapearAsPortas(
        ler=gabinete.ler,
        entradas=gabinete.entradas,
        storm=STORM,
        adaptadores=lambda: (Adaptador(interface="hci9"),),
    )


def _mapear_tres(gabinete, fluxo):
    assert fluxo.comecar()["estado"] == ee.ESPERANDO
    for bus, devpath, nome, lugar in (
        (1, "5", "Frente de baixo", ee.LUGAR_FRENTE),
        (1, "1", "Atrás, a azul", ee.LUGAR_TRASEIRA),
        (3, "4.2", "Hub da mesa", ee.LUGAR_HUB),
    ):
        gabinete.plugar(bus, devpath, DUALSENSE)
        foto = fluxo.olhar()
        assert foto["estado"] == ee.NA_PORTA
        assert foto["porta"]["aparelho"] == f"{bus}-{devpath}"
        gravacao = fluxo.gravar(nome=nome, lugar=lugar)
        assert gravacao.gravou
        gabinete.tirar(f"{bus}-{devpath}")
        fluxo.olhar()


def test_o_mesmo_controle_de_porta_em_porta_mapeia_cada_uma(mesa, disco):
    gravacoes = []

    def contar(declaracao):
        gravacoes.append(json.loads(json.dumps(declaracao)))
        return declarar_a_maquina(declaracao)

    fluxo = ee.MapearAsPortas(
        ler=mesa.ler,
        entradas=mesa.entradas,
        storm=STORM,
        gravar=contar,
        adaptadores=lambda: (Adaptador(interface="hci9"),),
    )
    _mapear_tres(mesa, fluxo)
    assert len(gravacoes) == 3
    assert all(set(g) == {"mapa"} for g in gravacoes)

    documento = carregar_maquina()
    faces = {face.nome: face.portas for face in documento.mapa.faces}
    assert faces == {ee.LUGAR_FRENTE: ["1"], ee.LUGAR_TRASEIRA: ["2"], ee.LUGAR_HUB: ["3"]}
    assert documento.mapa.portas["1"].nos == ["usb1-port5"]
    assert documento.mapa.portas["2"].nos == ["usb1-port1", "usb2-port1"]
    assert documento.mapa.portas["3"].nos == ["3-4-port2", "4-4-port2"]
    assert documento.mapa.portas["1"].lugar == lugar_de(PCI_A, "5")
    assert documento.mapa.portas["1"].nome == "Frente de baixo"
    assert documento.mapa.portas["3"].lugar == lugar_de(PCI_B, "4.2")
    assert documento.mapa.portas["3"].nome == "Hub da mesa"
    assert fluxo.estado()["feitas"] == 3


def test_o_controle_que_ja_estava_no_cabo_nao_e_a_porta_da_vez(mesa, disco):
    mesa.plugar(1, "5", DUALSENSE)
    mesa.plugar(1, "6", DUALSENSE)
    fluxo = _fluxo(mesa)
    assert fluxo.comecar()["porta"] is None

    mesa.tirar("1-6")
    mesa.plugar(3, "4.3", DUALSENSE)
    foto = fluxo.olhar()
    assert foto["porta"]["nos"] == ["3-4-port3", "4-4-port3"]
    assert fluxo.olhar()["porta"]["nos"] == ["3-4-port3", "4-4-port3"]

    sozinho = Gabinete(mesa.raiz.parent / "outra", BOOT_1)
    sozinho.plugar(1, "3", DUALSENSE)
    assert _fluxo(sozinho).comecar()["porta"]["aparelho"] == "1-3"


def test_o_usuario_tira_o_controle_antes_de_gravar_e_a_porta_continua_a_da_vez(mesa, disco):
    fluxo = _fluxo(mesa)
    fluxo.comecar()
    mesa.plugar(1, "5", DUALSENSE)
    fluxo.olhar()
    mesa.tirar("1-5")
    foto = fluxo.olhar()
    assert foto["porta"] is not None and foto["porta"]["ocupada"] is False

    assert fluxo.gravar(nome="Frente", lugar=ee.LUGAR_FRENTE).gravou
    assert carregar_maquina().mapa.portas["1"].caminho == "1-5"


def test_cada_porta_diz_o_que_o_metal_e(mesa, disco):
    fluxo = _fluxo(mesa)
    _mapear_tres(mesa, fluxo)

    mapa = ee.ler_o_mapa(
        censo=mesa.ler(),
        entradas=mesa.entradas(),
        storm=STORM,
        adaptadores=(Adaptador(interface="hci9"),),
    )
    frente, traseira, hub = (mapa.porta(n) for n in ("1", "2", "3"))
    assert frente is not None and traseira is not None and hub is not None
    assert (frente.usb, frente.controlador, frente.hub) == (junta.USB_2, PCI_A, "")
    assert (traseira.usb, traseira.lugar_no_gabinete) == (junta.USB_3, ee.LUGAR_TRASEIRA)
    assert (hub.usb, hub.hub, hub.controlador) == (junta.USB_3, "3-4", PCI_B)
    assert frente.rotulo == "Frente de baixo" and frente.storm == 0

    dongle = mapa.porta(lugar_de(PCI_B, "4.1"))
    placa = mapa.porta(lugar_de(PCI_B, "2"))
    assert dongle is not None and placa is not None
    assert dongle.numero is None and dongle.chave == dongle.lugar
    assert (dongle.bluetooth, dongle.storm, dongle.hub) == (junta.BLUETOOTH_DONGLE, 5, "3-4")
    assert placa.bluetooth == junta.BLUETOOTH_DA_PLACA
    assert mapa.bluetooth_sem_porta == 1

    assert fluxo.estado()["portas"] == mapa.como_dicionario()["portas"]


def test_a_raiz_desviada_nao_le_o_log_desta_maquina(mesa):
    mapa = ee.ler_o_mapa(maquina=MaquinaConfig(), raiz_usb=str(mesa.lista), adaptadores=())
    assert {p.aparelho for p in mapa.portas} == {"3-2", "3-4", "3-4.1"}
    assert {p.controlador for p in mapa.portas} == {PCI_B}
    assert all(p.storm is None for p in mapa.portas)


def _sem(documento, *caminhos: tuple[str, ...]):
    copia = json.loads(json.dumps(documento))
    for caminho in caminhos:
        alvo = copia
        for chave in caminho[:-1]:
            alvo = alvo[chave]
        alvo.pop(caminho[-1], None)
    return copia


def test_a_revisita_so_troca_o_que_o_usuario_trocou(mesa, disco):
    fluxo = _fluxo(mesa)
    _mapear_tres(mesa, fluxo)
    antes = json.loads(_texto(disco))

    assert fluxo.gravar(chave="1", nome="Frente").gravou
    depois = json.loads(_texto(disco))
    lugar_1 = lugar_de(PCI_A, "5")
    assert depois["mapa"]["portas"]["1"]["nome"] == "Frente"
    assert _sem(depois, ("mapa", "portas", "1", "nome")) == _sem(
        antes, ("mapa", "portas", "1", "nome")
    )

    assert fluxo.gravar(chave="2", lugar=ee.LUGAR_TOPO).gravou
    faces = {f.nome: f.portas for f in carregar_maquina().mapa.faces}
    assert faces[ee.LUGAR_TOPO] == ["2"] and faces[ee.LUGAR_FRENTE] == ["1"]
    assert faces[ee.LUGAR_HUB] == ["3"]
    assert faces[ee.LUGAR_TRASEIRA] == []

    mesa.plugar(1, "5", DUALSENSE)
    foto = fluxo.olhar()
    assert (foto["porta"]["numero"], foto["porta"]["nome"]) == ("1", "Frente")
    assert fluxo.gravar(lugar=ee.LUGAR_LATERAL).gravou
    documento = carregar_maquina()
    assert documento.mapa.portas["1"].nome == "Frente"
    assert documento.mapa.portas["1"].lugar == lugar_1
    assert documento.mapa.portas["3"].nos == ["3-4-port2", "4-4-port2"]

    mesa.tirar("3-4")
    mesa.tirar("4-4")
    antes = json.loads(_texto(disco))
    assert fluxo.gravar(chave="3", nome="Hub do monitor", lugar=ee.LUGAR_MONITOR).gravou
    depois = json.loads(_texto(disco))
    faces_antes = {f["nome"]: f["portas"] for f in antes["mapa"]["faces"]}
    faces_depois = {f["nome"]: f["portas"] for f in depois["mapa"]["faces"]}
    assert faces_depois.pop(ee.LUGAR_MONITOR) == ["3"]
    faces_antes[ee.LUGAR_HUB] = []
    assert faces_depois == faces_antes
    assert _sem(depois["mapa"]["portas"], ("3", "nome")) == _sem(
        antes["mapa"]["portas"], ("3", "nome")
    )
    assert depois["mapa"]["portas"]["3"]["nome"] == "Hub do monitor"
    assert _sem(depois, ("mapa",)) == _sem(antes, ("mapa",))


def test_a_revisita_nao_apaga_o_que_o_laco_de_antes_gravou(mesa, disco):
    laco = ee.LacoDaEntrada(ler=mesa.ler, entradas=mesa.entradas)
    laco.comecar()
    while laco.estado()["estado"] == ee.SENTADA:
        assert laco.responder(ee.FACE_HUB).gravou
    laco.parar()
    antes = carregar_maquina()

    fluxo = _fluxo(mesa)
    fluxo.comecar()
    mesa.plugar(1, "5", DUALSENSE)
    fluxo.olhar()
    assert fluxo.gravar(nome="Frente", lugar=ee.LUGAR_FRENTE).gravou

    depois = carregar_maquina()
    for numero, porta in antes.mapa.portas.items():
        assert depois.mapa.portas[numero] == porta
    hub_antes = next(f for f in antes.mapa.faces if f.nome == ee.FACE_HUB)
    hub_depois = next(f for f in depois.mapa.faces if f.nome == ee.FACE_HUB)
    assert hub_depois == hub_antes


def test_o_lugar_e_universal_e_o_do_usuario_continua_aceito(mesa, disco):
    assert len(set(ee.LUGARES_DA_PORTA)) == len(ee.LUGARES_DA_PORTA) == 7
    for antigo in (ee.FACE_FRENTE, ee.FACE_ATRAS, ee.FACE_HUB):
        assert antigo in ee.LUGARES_DA_PORTA

    fluxo = _fluxo(mesa)
    fluxo.comecar()
    mesa.plugar(1, "5", DUALSENSE)
    fluxo.olhar()
    with pytest.raises(ValueError):
        fluxo.gravar(nome="x", lugar="Na lua")
    so_o_nome = fluxo.gravar(nome="só o nome, porta nova")
    assert so_o_nome.gravou and so_o_nome.entrada == "1" and so_o_nome.face == ""
    documento = carregar_maquina()
    assert documento.mapa.portas["1"].nome == "só o nome, porta nova"
    assert documento.mapa.portas["1"].lugar == lugar_de(PCI_A, "5")
    assert not documento.mapa.faces
    assert fluxo.gravar(lugar=ee.FACE_ESCRIVANINHA).gravou
    assert carregar_maquina().mapa.portas["1"].nome == "só o nome, porta nova"
    assert fluxo.estado()["lugares"] == [*ee.LUGARES_DA_PORTA, ee.FACE_ESCRIVANINHA]
    assert fluxo.gravar(chave="1", lugar=ee.FACE_ESCRIVANINHA).gravou
    with pytest.raises(RuntimeError):
        fluxo.gravar(chave="99", nome="não existe")


def test_a_porta_que_o_usuario_so_nomeou_e_do_mapa_e_se_renomeia(mesa, disco):
    lugar_do_dongle = lugar_de(PCI_B, "4.1")
    fluxo = _fluxo(mesa)
    fluxo.comecar()
    assert fluxo.gravar(chave=lugar_do_dongle, nome="Dongle azul").gravou
    mesa.tirar("3-4.1")

    mapa = ee.ler_o_mapa(censo=mesa.ler(), entradas=mesa.entradas(), storm=STORM, adaptadores=())
    dongle = mapa.porta(lugar_do_dongle)
    assert dongle is not None
    assert (dongle.nome, dongle.numero, dongle.ocupada) == ("Dongle azul", "1", False)
    assert dongle.nos == ("3-4-port1", "4-4-port1")
    mesa.tirar("3-4")
    mesa.tirar("4-4")
    sem_o_hub = ee.ler_o_mapa(
        censo=mesa.ler(), entradas=mesa.entradas(), storm=STORM, adaptadores=()
    ).porta(lugar_do_dongle)
    assert sem_o_hub is not None and sem_o_hub.nos == ("3-4-port1", "4-4-port1")
    assert (sem_o_hub.ocupada, sem_o_hub.usb, sem_o_hub.storm) == (None, "", 5)
    vaga = lugar_de(PCI_B, "4.3")
    assert declarar_a_maquina({"mapa": {"fora": [vaga]}}).gravou
    sem_no = ee.ler_o_mapa(
        censo=mesa.ler(), entradas=mesa.entradas(), storm=STORM, adaptadores=()
    ).porta(vaga)
    assert sem_no is not None and sem_no.nos == ()
    assert (sem_no.ocupada, sem_no.usb, sem_no.storm) == (None, "", None)
    assert [p.lugar for p in mapa.portas].count(lugar_do_dongle) == 1

    assert fluxo.gravar(chave=lugar_do_dongle, nome="Dongle da TV").gravou
    documento = carregar_maquina()
    assert documento.mapa.portas["1"].nome == "Dongle da TV"
    assert documento.mapa.portas["1"].lugar == lugar_do_dongle
    assert not documento.mapa.faces


def test_so_o_nome_nao_desfaz_o_nao_alcanco(mesa, disco):
    vaga = lugar_de(PCI_B, "4.3")
    fluxo = _fluxo(mesa)
    fluxo.comecar()
    assert declarar_a_maquina({"mapa": {"fora": [vaga]}}).gravou
    assert fluxo.gravar(chave=vaga, nome="Atrás do hub").gravou
    documento = carregar_maquina()
    assert documento.mapa.fora == [vaga]
    numero = utils_maquina.entrada_do_lugar(documento, vaga)
    assert numero is not None and documento.mapa.portas[numero].nome == "Atrás do hub"
    assert not documento.mapa.faces
    porta = ee.ler_o_mapa(
        censo=mesa.ler(), entradas=mesa.entradas(), storm=STORM, adaptadores=()
    ).porta(vaga)
    assert porta is not None and porta.fora and porta.nome == "Atrás do hub"


def test_o_encaixe_que_o_kernel_nao_sabe_nao_vira_dongle(tmp_path):
    gabinete = Gabinete(
        tmp_path / "sys",
        BOOT_1,
        encaixe={
            "usb3-port2": "unknown",
            "usb4-port2": "unknown",
            "3-4-port1": "unknown",
            "usb1-port3": "hardwired",
            "1-3-port1": "unknown",
            "3-3-port1": "unknown",
            "usb1-port5": "unknown",
            "1-5-port1": "unknown",
        },
    )
    gabinete.plugar(3, "2", DONGLE_BT)
    gabinete.plugar(3, "4", HUB, portas=4)
    gabinete.plugar(3, "4.1", DONGLE_BT)
    gabinete.plugar(1, "3", HUB, portas=4)
    gabinete.plugar(1, "3.1", DONGLE_BT)
    gabinete.plugar(1, "5", HUB, portas=4)
    gabinete.plugar(1, "5.1", DONGLE_BT)
    gabinete.plugar(3, "3", HUB, portas=4)
    gabinete.plugar(3, "3.1", DONGLE_BT)

    mapa = ee.ler_o_mapa(maquina=MaquinaConfig(), raiz_usb=str(gabinete.lista), adaptadores=())
    sem_saber = mapa.porta(lugar_de(PCI_B, "2"))
    atras_do_hub = mapa.porta(lugar_de(PCI_B, "4.1"))
    no_hub_de_fora = mapa.porta(lugar_de(PCI_B, "3.1"))
    assert sem_saber is not None and atras_do_hub is not None and no_hub_de_fora is not None
    assert (sem_saber.e_bluetooth, sem_saber.bluetooth) == (True, "")
    assert atras_do_hub.bluetooth == junta.BLUETOOTH_DONGLE
    assert no_hub_de_fora.bluetooth == junta.BLUETOOTH_DONGLE
    no_hub_interno = mapa.porta(lugar_de(PCI_A, "3.1"))
    assert no_hub_interno is not None and no_hub_interno.bluetooth == ""
    na_mesa_do_usuario = mapa.porta(lugar_de(PCI_A, "5.1"))
    assert na_mesa_do_usuario is not None and na_mesa_do_usuario.bluetooth == junta.BLUETOOTH_DONGLE
    hub = mapa.porta(lugar_de(PCI_B, "4"))
    assert hub is not None and (hub.e_bluetooth, hub.bluetooth) == (False, "")


def test_renomear_pela_lista_nao_troca_a_testemunha(mesa, disco):
    fluxo = _fluxo(mesa)
    _mapear_tres(mesa, fluxo)
    mesa.plugar(2, "1", PENDRIVE)
    assert declarar_a_maquina({"mapa": {"fora": [lugar_de(PCI_A, "1")]}}).gravou
    antes = json.loads(_texto(disco))

    assert fluxo.gravar(chave="2", nome="Atrás, a de cima").gravou
    assert fluxo.gravar(chave="2", lugar=ee.LUGAR_TOPO).gravou
    depois = json.loads(_texto(disco))
    assert _sem(depois["mapa"]["portas"], ("2", "nome")) == _sem(
        antes["mapa"]["portas"], ("2", "nome")
    )
    lugar_2 = lugar_de(PCI_A, "1")
    assert carregar_maquina().mapa.portas["2"].caminho == "1-1"
    assert depois["mapa"]["portas"]["2"]["lugar"] == lugar_2
    assert depois["mapa"]["portas"]["2"]["nome"] == "Atrás, a de cima"
    assert depois["mapa"]["fora"] == [lugar_2]

    mesa.plugar(4, "3", PENDRIVE)
    assert fluxo.gravar(chave=lugar_de(PCI_B, "3"), lugar=ee.LUGAR_LATERAL).gravou
    documento = carregar_maquina()
    numero = utils_maquina.entrada_do_lugar(documento, lugar_de(PCI_B, "3"))
    assert numero is not None and documento.mapa.portas[numero].caminho == "3-3"


sys.path.insert(0, str(RAIZ / "src"))


sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))


PAGINA = "08-conexoes.html"


@pytest.fixture
def pac():
    return pacotes


@pytest.fixture
def a08():
    return a08_conexoes


class AparelhoDeMentira:
    def __init__(self, especie, grau):
        self.especie = especie
        self.grau = grau


class CensoDeMentira:
    def __init__(self, por_no):
        self._por_no = por_no

    def aparelho(self, no):
        return self._por_no.get(no)


def _rotulos(a08):
    para_id, _ = a08._tipos_de_radio()
    assert para_id
    return para_id


def _com_o_censo(a08, monkeypatch, por_no):
    censo = CensoDeMentira(
        {no: AparelhoDeMentira(especie, grau) for no, (especie, grau) in por_no.items()}
    )
    monkeypatch.setattr(a08, "_censo", lambda *_a, **_k: censo)


def test_a_palavra_do_kernel_que_ja_e_a_do_usuario_vira_sugestao(a08, monkeypatch):
    _com_o_censo(a08, monkeypatch, {"/sys/x": ("Teclado", "lido")})
    assert a08._sugestao_do_vizinho("/sys/x", _rotulos(a08)) == "Teclado"


def test_a_camera_do_kernel_vira_a_webcam_do_usuario(a08, monkeypatch):
    _com_o_censo(a08, monkeypatch, {"/sys/cam": ("Câmera", "lido")})
    assert a08._sugestao_do_vizinho("/sys/cam", _rotulos(a08)) == "Webcam"


def test_a_sugestao_nunca_sai_como_resposta(a08):
    pergunta = a08._a_pergunta()
    sugerida = a08._pergunta_sugerida("Teclado", pergunta)
    assert sugerida != "Teclado"
    assert "Teclado" in sugerida
    assert sugerida not in _rotulos(a08)


def test_a_moldura_sai_da_pergunta_e_nao_e_digitada(a08):
    assert a08._moldura_da_pergunta("— O que é? —") == ("— ", "? —")
    assert a08._pergunta_sugerida("Mouse", "«O que é isso?»") == "«Mouse?»"
    assert a08._pergunta_sugerida("Mouse", "O que e") == "Mouse"


def test_a_classe_ff_nao_sugere_nada(a08, monkeypatch):
    _com_o_censo(a08, monkeypatch, {"/sys/ff": ("Não identificado", "desconhecido")})
    assert a08._sugestao_do_vizinho("/sys/ff", _rotulos(a08)) == ""


def test_a_palavra_sem_par_na_lista_do_usuario_nao_vira_sugestao(a08, monkeypatch):
    _com_o_censo(a08, monkeypatch, {"/sys/p": ("Impressora", "lido")})
    assert a08._sugestao_do_vizinho("/sys/p", _rotulos(a08)) == ""


def test_o_no_vazio_e_o_censo_ausente_nao_sugerem(a08, monkeypatch):
    _com_o_censo(a08, monkeypatch, {"/sys/x": ("Teclado", "lido")})
    assert a08._sugestao_do_vizinho("", _rotulos(a08)) == ""
    monkeypatch.setattr(a08, "_censo", lambda *_a, **_k: None)
    assert a08._sugestao_do_vizinho("/sys/x", _rotulos(a08)) == ""


def test_toda_sugestao_possivel_cabe_na_lista_do_usuario(a08):
    rotulos = _rotulos(a08)
    fora = sorted(d for d in a08._SUGESTAO_DO_KERNEL.values() if d not in rotulos)
    assert fora == []


def test_o_conjunto_das_perguntas_sugeridas_cobre_a_lista_inteira(a08):
    pergunta = a08._a_pergunta()
    sugeridas = a08._perguntas_sugeridas()
    for rotulo in _rotulos(a08):
        assert a08._pergunta_sugerida(rotulo, pergunta) in sugeridas


def _declarou(ponte):
    return [c[1][0] for c in ponte.chamadas if c[0] == "machine_declare"]


@pytest.fixture
def um_vizinho(a08, monkeypatch):
    monkeypatch.setattr(a08, "_CENA_NA_TELA", {"vizinhos": [{"id": "3554:fa09"}]})
    monkeypatch.setattr(a08, "_reler_a_declaracao", lambda: None)


def _clicar(pac, a08, ponte, valor):
    fn = pac.gesto_da_pagina(PAGINA, "vizinho-o-que-e")
    assert fn is not None
    ctx = pac.Contexto(state={"active_profile": "regua"}, mesa=[], conectados=[], estados={})
    fn(ctx, {"alvo": "3554:fa09", "valor": valor, "evento": "click"}, ponte)


def test_o_gesto_nao_grava_a_sugestao_como_resposta_do_usuario(pac, a08, um_vizinho):
    ponte = _Ponte()
    sugerida = a08._pergunta_sugerida("Teclado", a08._a_pergunta())
    _clicar(pac, a08, ponte, sugerida)
    assert _declarou(ponte) == [{"mesa": {"radios": {"3554:fa09": {"tipo": None}}}}]


def test_o_gesto_nao_recusa_calado_na_sugestao(pac, a08, um_vizinho):
    ponte = _Ponte()
    for rotulo in _rotulos(a08):
        _clicar(pac, a08, ponte, a08._pergunta_sugerida(rotulo, a08._a_pergunta()))


def test_a_resposta_do_usuario_continua_gravando(pac, a08, um_vizinho):
    ponte = _Ponte()
    _clicar(pac, a08, ponte, "webcam")
    assert _declarou(ponte) == [{"mesa": {"radios": {"3554:fa09": {"tipo": "webcam"}}}}]


def test_a_palavra_que_nao_e_da_lista_continua_recusando(pac, a08, um_vizinho):
    ponte = _Ponte()
    with pytest.raises(ValueError):
        _clicar(pac, a08, ponte, "Fone sem fio da TV")
    assert _declarou(ponte) == []


def test_o_toque_no_selo_so_abre_e_o_rotulo_de_fora_da_tela_recusa(pac, a08, um_vizinho):
    ponte = _Ponte()
    fn = pac.gesto_da_pagina(PAGINA, "vizinho-o-que-e")
    ctx = pac.Contexto(state={}, mesa=[], conectados=[], estados={})
    assert fn(ctx, {"alvo": "3554:fa09", "valor": "", "evento": "click"}, ponte) == {"armou": True}
    with pytest.raises(ValueError):
        fn(ctx, {"alvo": "046d:08e5", "valor": "webcam", "evento": "click"}, ponte)
    assert _declarou(ponte) == []


def test_a_pagina_tem_o_selo_e_o_painel_de_cada_vizinho():
    html = _texto(onde.pagina("08-conexoes.html"))
    selos = set(re.findall(
        r'<button class="rotulo vizinho"[^>]*data-gesto="vizinho-o-que-e" '
        r'data-alvo="([^"]+)"', html))
    paineis = set(re.findall(
        r'<template class="painel-molde" data-painel="o-que-e" data-alvo="([^"]+)"', html))
    assert selos
    assert selos == paineis
    assert re.search(r'data-gesto="vizinho-o-que-e" data-alvo="[^"]+" value="webcam"', html)


@pytest.fixture
def pacote():
    return a08_conexoes


@pytest.fixture
def cena():
    def ordem(chave):
        return Ordem(
            chave=chave,
            acao=f"Mova o adaptador de {chave}",
            o_que_eu_vi=Linha(texto="dois rádios na mesma raiz", selo=MEDIDO_AQUI),
            por_que_importa=Linha(texto="USB 3.0 faz ruído em 2,4 GHz",
                                  selo=DERIVADO_DA_CONTA),
            ganho_esperado=Linha(texto="menos engasgo no rádio",
                                 selo=DERIVADO_DA_CONTA),
            arranjo="3-1|3-2",
        )


    return [
        Item(chave="uma", rotulo="A", estado=ESTADO_ATENCAO, porque="vi isto",
             cura="mova o cabo", ordem=ordem("uma")),
        Item(chave="outra", rotulo="B", estado=ESTADO_ATENCAO, porque="vi aquilo",
             cura="tire o hub", ordem=ordem("outra")),
        Item(chave="conf-1", rotulo="C", estado=ESTADO_ATENCAO,
             porque="a economia de energia está ligada",
             cura="desligue a economia de energia"),
        Item(chave="conf-2", rotulo="D", estado=ESTADO_CERTO,
             porque="as entradas dão 500 mA", cura="não precisa fazer nada"),
        Item(chave="conf-3", rotulo="E", estado=ESTADO_NAO_SEI,
             porque="não consegui olhar", cura=None),
    ]


def _coluna(pacote, cena):
    pacote._ORDENS_NA_TELA = tuple(i.ordem for i in cena)
    return pacote._html_das_dicas(cena, None)


def _com_destino(cena, destino):  # type: ignore[no-untyped-def]
    return [dataclasses.replace(i, ordem=dataclasses.replace(i.ordem, destino=destino))
            if i.ordem is not None else i for i in cena]


def test_a_coluna_nao_traz_procedencia_nem_ganho(pacote, cena):
    curas = [i.cura for i in cena if i.ordem is None and i.cura and i.estado != ESTADO_CERTO]
    ordens = [i.ordem for i in cena if i.ordem is not None]
    derivados = {linha.selo for o in ordens for linha in o.linhas} - {MEDIDO_AQUI}
    assert curas and ordens and derivados
    for destino in ("", "Entrada 9"):
        coluna = _coluna(pacote, _com_destino(cena, destino))
        assert 'class="ordem cura"' not in coluna and 'class="proc"' not in coluna
        assert all(c in coluna for c in curas)
        proibidas = [*(TEXTO_DO_SELO[s] for s in derivados),
                     *(o.ganho_esperado.texto for o in ordens)]
        for frase in proibidas:
            assert frase not in coluna


def test_toda_ordem_aberta_tem_a_sua_linha(pacote, cena):
    abertas = [i.ordem.acao for i in cena if i.ordem is not None]
    for destino in ("", "Entrada 9"):
        coluna = _coluna(pacote, _com_destino(cena, destino))
        assert all(acao in coluna for acao in abertas)
        assert 'class="mais"' not in coluna


def test_o_mais_n_cala_quando_tudo_cabe(pacote, cena):
    tres = [i for i in cena if i.estado != "certo"][:3]
    assert "mais-dicas" not in _coluna(pacote, tres)


def test_os_quatro_que_mais_pesam_aparecem_e_o_resto_espera_sem_mais_n(pacote, cena):
    nao_certos = [i for i in cena if i.estado != "certo"]
    assert len(nao_certos) == 4
    mais = [dataclasses.replace(i, chave=f"{i.chave}-2") for i in nao_certos]
    coluna = _coluna(pacote, [*nao_certos, *mais])
    assert coluna.count('<section class="cartao-dica') == 4
    assert "mais-dicas" not in coluna and "mais 4" not in coluna


def test_a_coluna_sem_a_lista_continua_sendo_so_o_card(pacote):
    pacote._ORDENS_NA_TELA = ()
    assert "cd-cura" not in pacote._html_das_dicas()


def _a_dica_do_mapa(html):
    inicio = html.index('id="mapear-entradas"')
    achado = re.search(r'<span class="tn-tit" data-dica="([^"]*)"', html[inicio:])
    if not achado:
        achado = re.search(r'<span class="dica"[^>]*>(.*?)</span></span>', html[inicio:], re.S)
    assert achado
    return achado.group(1)


def test_o_rodape_do_mapa_nao_manda_apertar_o_aplicar():
    html = _texto(onde.pagina("08-conexoes.html"))
    assert _a_dica_do_mapa(html)
    assert "clicar em Aplicar" not in html


def test_a_frase_do_clique_e_dica_e_nao_corpo_da_tela():
    html = _texto(onde.pagina("08-conexoes.html"))
    assert _a_dica_do_mapa(html) == aba08.DICA_DO_MAPEAR
    assert 'class="tn-frase mm-aplicar"' not in html
    assert f'<div class="tn-frase">{EXPLICACAO}</div>' not in html


def test_o_rodape_do_mapa_vem_do_dono():
    for publicado in (False, True):
        pagina = onde.pagina("08-conexoes.html", publicado=publicado)
        html = _texto(pagina)
        if publicado and 'class="tn-frase mm-aplicar"' in html:
            continue
        assert _a_dica_do_mapa(html)

    fonte = _texto(pathlib.Path(aba08.__file__))
    assert GRAVA_NO_CLIQUE not in fonte
    assert aba08.MAPA["GRAVA_NO_CLIQUE"] == GRAVA_NO_CLIQUE


def test_o_exame_nao_manda_procurar_um_botao_que_nao_existe():
    def citam(html):
        dicas = re.findall(r'data-dica="([^"]*)"', html)
        dicas += re.findall(r'data-campo="achado-explica"[^>]*>(.*?)</span>', html)
        assert dicas
        return [d for d in dicas if aba08.VER_IGNORADAS in d]

    html = _texto(onde.pagina("08-conexoes.html"))
    assert not citam(html)
    mordida = html.replace('data-dica="', f'data-dica="{aba08.VER_IGNORADAS} ', 1)
    assert citam(mordida)


def test_a_frase_nova_diz_o_que_o_produto_faz():
    html = _texto(onde.pagina("08-conexoes.html"))
    assert html.count(a08_conexoes.VOLTA_QUANDO) >= 2
    assert "A linha fica apagada aqui" not in html


def test_o_campo_do_nome_do_adaptador_tem_gesto(pacote):
    assert ("08-conexoes.html", pacote.GESTO_DO_APELIDO) in GESTOS
    cartao = pacote.html_do_lugar(
        {"id": "E8473A000009", "lugar": "pci-0000:00:14.0-usb-0:1.2", "nome": "",
         "entrada": "Entrada 1.2"}, {"lugares": [], "aparelhos": []})
    campo = re.search(r'<input class="lugar-nome[^"]*"[^>]*>', cartao)
    assert campo
    assert f'data-gesto="{pacote.GESTO_DO_APELIDO}"' in campo.group(0)
    assert 'data-alvo="E8473A000009"' in campo.group(0)


def test_renomear_recusa_dizendo_sem_o_alvo(pacote):
    gesto = GESTOS[("08-conexoes.html", pacote.GESTO_DO_APELIDO)]
    with pytest.raises(ValueError):
        gesto(None, {"texto": "Sala"}, None)


def test_renomear_nao_escreve_quando_o_nome_nao_mudou(pacote, monkeypatch):
    chamou = []

    class _Feito:
        gravou = True

    def _escreveu(endereco, nome):
        chamou.append((endereco, nome))
        return _Feito()

    monkeypatch.setattr(pacote, "_CENA_NA_TELA", {"lugares": [
        {"id": "E8473A000009", "lugar": "pci-0000:00:14.0-usb-0:1.2", "nome": "Sala"}]})
    monkeypatch.setattr(pacote, "_gravar_o_nome", _escreveu)
    gesto = GESTOS[("08-conexoes.html", pacote.GESTO_DO_APELIDO)]
    assert gesto(None, {"alvo": "E8473A000009", "valor": "Outro", "evento": "click"},
                 None) == {"armou": True}
    gesto(None, {"alvo": "E8473A000009", "valor": "Sala", "evento": "change"}, None)
    assert chamou == []
    gesto(None, {"alvo": "E8473A000009", "valor": "Sala do fundo", "evento": "change"}, None)
    assert chamou == [("E8473A000009", "Sala do fundo")]


def test_o_escritor_do_nome_chama_o_dono_com_a_assinatura_dele(pacote, monkeypatch):
    visto = {}

    def _falso(endereco, nome, **kw):
        visto.update(endereco=endereco, nome=nome, **kw)
        return entrada_a_entrada.NomeDado(endereco, nome, True, "")

    monkeypatch.setattr(entrada_a_entrada, "dar_nome_ao_adaptador", _falso)
    monkeypatch.setattr(pacote, "_reler_a_declaracao", lambda: None)
    feito = pacote._gravar_o_nome("E8:47:3A:00:00:09", "Sala do fundo")
    assert feito.gravou
    assert visto == {"endereco": "E8:47:3A:00:00:09", "nome": "Sala do fundo"}


@pytest.fixture
def mesa_linhas(pacote):
    antes = (pacote._conferencias, pacote._EXTRAS, dict(pacote._DISPENSADAS),
             pacote._ORDENS_NA_TELA)

    def por(itens, dispensadas=None):
        pacote._conferencias = lambda: []
        pacote._EXTRAS = tuple(itens)
        pacote._DISPENSADAS = dict(dispensadas or {})
        pacote._ORDENS_NA_TELA = tuple(getattr(i, "ordem", None) for i in itens)

    yield por
    (pacote._conferencias, pacote._EXTRAS, pacote._DISPENSADAS, pacote._ORDENS_NA_TELA) = antes


def _dispensa_a_primeira(cena):
    ordem = next(i.ordem for i in cena if i.ordem is not None)
    return {ordem.chave: ordem.arranjo}


def test_a_ordem_calada_continua_na_tira(pacote, cena, mesa_linhas):
    mesa_linhas(cena, _dispensa_a_primeira(cena))
    tira = pacote._itens_da_tela()
    assert len(tira) == len(cena)
    caladas = [i.chave for i in tira if pacote._ordem_calada(i.ordem)]
    assert caladas == [next(i.chave for i in cena if i.ordem is not None)]


def test_a_ordem_calada_com_arranjo_vazio_nao_cala(pacote, cena, mesa_linhas):
    item = next(i for i in cena if i.ordem is not None)
    sem_assinatura = dataclasses.replace(item.ordem, arranjo="")
    mesa_linhas([dataclasses.replace(item, ordem=sem_assinatura)], {sem_assinatura.chave: ""})
    tira = pacote._itens_da_tela()
    assert len(tira) == 1
    assert not pacote._ordem_calada(tira[0].ordem)


def test_a_ordem_que_voltou_deixa_de_estar_calada(pacote, cena, mesa_linhas):
    dispensada = _dispensa_a_primeira(cena)
    mesa_linhas(cena, dispensada)
    antes = [pacote._ordem_calada(i.ordem) for i in pacote._itens_da_tela()]
    assert antes.count(True) == 1

    pacote._DISPENSADAS[next(iter(dispensada))] = ""
    depois = [pacote._ordem_calada(i.ordem) for i in pacote._itens_da_tela()]
    assert len(depois) == len(antes)
    assert not any(depois)


def test_o_desenho_esmaece_a_dica_calada_e_o_botao_de_voltar_responde(pacote, cena, mesa_linhas):
    html = _texto(onde.pagina("08-conexoes.html"))
    assert re.search(r"\.cartao-dica\.calada[^{]*\{[^}]*opacity", html)
    assert not re.search(r"\.cartao-dica\.calada[^{]*\{[^}]*display:none", html)
    mesa_linhas(cena, _dispensa_a_primeira(cena))
    coluna = _coluna(pacote, cena)
    calada = re.search(r'<section class="cartao-dica [^"]*calada.*?</section>', coluna, re.S)
    assert calada
    assert 'data-gesto="ignorar"' in calada.group(0) and ">Mostrar</button>" in calada.group(0)
    assert f'data-dica="{pacote.DICA_DO_DESFAZER}"' in calada.group(0)


def test_a_dica_do_ignorar_vem_do_produto():
    html = _texto(onde.pagina("08-conexoes.html"))
    botoes = re.findall(r'<button class="cd-x"[^>]*>', html)
    assert botoes
    for b in botoes:
        assert 'data-gesto="ignorar"' in b
        assert f'data-dica="{p.DICA_DO_IGNORAR}"' in b
    assert "sai desta lista" not in html


def test_o_mesmo_gesto_desfaz(pacote, cena, mesa_linhas):
    mesa_linhas(cena, {})
    gravado = []

    class _Ponte:
        def machine_declare(self, carga):
            gravado.append(carga["mesa"]["ordens_dispensadas"])
            return (True, "")

    gesto = GESTOS[("08-conexoes.html", "ignorar")]
    posicao = next(i for i, item in enumerate(cena) if item.ordem is not None)
    ordem = cena[posicao].ordem

    antes_reler = pacote._reler_a_declaracao
    pacote._reler_a_declaracao = lambda: None
    try:
        gesto(None, {"v": str(posicao)}, _Ponte())
        assert pacote._ordem_calada(cena[posicao].ordem)
        assert gravado[-1][ordem.chave]["arranjo"] == ordem.arranjo
        assert gravado[-1][ordem.chave]["quando"]

        gesto(None, {"v": str(posicao)}, _Ponte())
        assert not pacote._ordem_calada(cena[posicao].ordem)
        assert gravado[-1][ordem.chave] == {"quando": "", "arranjo": ""}
    finally:
        pacote._reler_a_declaracao = antes_reler


def test_o_desfazer_passa_no_esquema_do_disco():
    mesa_linhas = MesaDeclarada.model_validate(
        {"ordens_dispensadas": {"dongle_atras_de_hub": {"quando": "", "arranjo": ""}}})
    assert mesa_linhas.ordens_dispensadas["dongle_atras_de_hub"].arranjo == ""


def test_a_recusa_do_disco_nao_cala_a_linha(pacote, cena, mesa_linhas):
    mesa_linhas(cena, {})

    class _PonteQueRecusa:
        def machine_declare(self, carga):
            return (False, "não consegui gravar agora")

    gesto = GESTOS[("08-conexoes.html", "ignorar")]
    posicao = next(i for i, item in enumerate(cena) if item.ordem is not None)
    with pytest.raises(RuntimeError):
        gesto(None, {"v": str(posicao)}, _PonteQueRecusa())
    assert not pacote._ordem_calada(cena[posicao].ordem)


def test_o_ignorar_numa_conferencia_continua_recusando_dizendo(pacote, cena, mesa_linhas):
    mesa_linhas(cena, {})
    posicao = next(i for i, item in enumerate(cena) if item.ordem is None)
    with pytest.raises(RuntimeError):
        GESTOS[("08-conexoes.html", "ignorar")](None, {"v": str(posicao)}, None)


def test_o_veredito_continua_cego_para_a_calada(pacote, cena, mesa_linhas):
    mesa_linhas(cena, {})
    falando = pacote._veredito_do_exame(pacote._itens_da_tela())
    mesa_linhas(cena, _dispensa_a_primeira(cena))
    calada = pacote._veredito_do_exame(pacote._itens_da_tela())
    assert falando and calada
    assert falando != calada


def _ctx_de_alvo(pacote, indice, quantos=2):
    controles = [
        {"uniq": f"aa:bb:cc:00:00:{n:02x}", "connected": True, "index": n,
         "transport": "usb", "player_slot": quantos - n}
        for n in range(quantos)
    ]
    estado = {"controllers": controles, "output_target_index": indice}
    mesa_linhas = mesa_viva.mesa_do_estado(estado, {})
    return Contexto(state=estado, mesa=mesa_linhas, conectados=controles), mesa_linhas


def test_o_alvo_de_saida_e_lido_de_volta_do_daemon(pacote):
    ctx, mesa_linhas = _ctx_de_alvo(pacote, indice=0)
    esperado = next(m["pref"] for m in mesa_linhas
                    if m["uniq"] == ctx.state["controllers"][0]["uniq"])
    assert pacote._pref_do_alvo(ctx) == esperado
    marcado = pacote._alvo_de_saida(ctx)
    lugares = [pacote.TODOS_NA_TELA, *sorted(pacote.TODOS_OS_LUGARES)]
    assert len(marcado) == len(lugares)
    acesos = [onde for onde, v in zip(lugares, marcado, strict=True) if v == "sim"]
    assert acesos == [esperado]


def test_o_alvo_todos_marca_o_primeiro_radio(pacote):
    ctx, _ = _ctx_de_alvo(pacote, indice=None)
    marcado = pacote._alvo_de_saida(ctx)
    assert marcado[0] == "sim"
    assert not any(marcado[1:])


def test_um_alvo_que_o_estado_nao_traduz_nao_marca_nada(pacote):
    ctx, _ = _ctx_de_alvo(pacote, indice=97)
    assert pacote._pref_do_alvo(ctx) == ""
    assert not any(pacote._alvo_de_saida(ctx))


def test_a_lista_do_alvo_vai_em_todo_tique_inclusive_vazia(pacote):
    ctx, _ = _ctx_de_alvo(pacote, indice=0)
    ctx.state.pop("output_target_index")
    assert pacote._alvo_de_saida(ctx) == ["", "", "", "", ""]
    carga = pacote.pacote(ctx)
    assert "alvo-aberto" in carga
    assert not any(carga["alvo-aberto"])


def test_o_desenho_tem_um_endereco_por_radio_do_acordeao():
    html = _texto(onde.pagina("08-conexoes.html"))
    quantos = html.count('data-campo="alvo-aberto" data-hef-alvo="marcado"')
    assert quantos == len(TODOS_OS_LUGARES) + 1
    assert html.count('data-hef-alvo="marcado" checked') <= 1


def test_o_aviso_do_controle_nao_adotado_vem_do_dono(pacote):
    st = {"controles_sem_driver": {"quantidade": 2, "ids": ["x", "y"]}}
    assert pacote._frase_do_sem_driver(st) == texto_de_controle_nao_adotado(st)
    assert pacote._frase_do_sem_driver(st).strip()


def test_sem_controle_orfao_a_linha_do_aviso_some(pacote):
    nada = str(pacote._monta().NADA_A_DIZER)
    assert pacote._frase_do_sem_driver({}) == nada
    assert pacote._frase_do_sem_driver(
        {"controles_sem_driver": {"quantidade": 0, "ids": []}}) == nada


def test_o_aviso_do_radio_fragil_nomeia_os_controles(pacote):
    st = {"native_bt_fragil": True, "native_bt_fragil_controles": [2, 3]}
    assert pacote._frase_do_radio_fragil(st) == texto_native_bt_fragil([2, 3])
    assert "2" in pacote._frase_do_radio_fragil(st)
    sem_nomes = {"native_bt_fragil": True, "native_bt_fragil_controles": []}
    assert pacote._frase_do_radio_fragil(sem_nomes) == NATIVE_BT_FRAGIL_TEXT


def test_sem_radio_fragil_a_linha_some(pacote):
    nada = str(pacote._monta().NADA_A_DIZER)
    assert pacote._frase_do_radio_fragil({}) == nada
    assert pacote._frase_do_radio_fragil({"native_bt_fragil": False}) == nada


def test_as_ressalvas_tem_endereco_na_pagina():
    html = _texto(onde.pagina("08-conexoes.html"))
    for campo in ("sem-driver", "radio-fragil"):
        achado = re.search(rf'<div class="ressalva" data-campo="{campo}"[^>]*>', html)
        assert achado
        assert 'data-hef-alvo="html"' in achado.group(0)
    for saiu in ("hub-em-comum", "gabinete-contagens"):
        assert f'data-campo="{saiu}"' not in html


PAGINA_parar = _texto(onde.PUBLICADO / "08-conexoes.html")


ANIMACOES_QUE_FICAM_NA_TELA = ("rd-pisca", "ar-respira", "pulso-pede", "mp-pulso")


def test_a_animacao_que_fica_na_tela_anda_em_degraus():
    for nome in ANIMACOES_QUE_FICAM_NA_TELA:
        usos = re.findall(rf"animation:\s*{nome} ([^;}}]*)", PAGINA_parar)
        assert usos
        for uso in usos:
            assert re.search(r"\bsteps\((?:[1-9]|1\d)\)", uso)


def test_o_ponto_da_gaveta_fechada_nao_pisca_escondido():
    assert re.search(
        r"#rd-painel:not\(\.aberto\) \.pulso\{animation:none\}", PAGINA_parar)


def test_a_gaveta_conectar_nao_cobre_os_adaptadores_nem_os_escurece():
    largura = int(re.search(
        r'\.painel\[data-tipo="conectar"\][^{]*\{[^}]*width:\s*(\d+)px', PAGINA_parar).group(1))
    folga = int(re.search(
        r'#rd-secao:has\(#rd-painel\[data-tipo="conectar"\]\.aberto\) > \.quadro-corpo'
        r"\{[^}]*padding-right:\s*(\d+)px", PAGINA_parar).group(1))
    assert folga > largura
    assert "rd-veu-painel" not in PAGINA_parar


QUATRO = (VERMELHO, AZUL, VERDE, ROXO)


TECLADO = "aa:bb:cc:00:00:7e"


@pytest.fixture
def diario(tmp_path, monkeypatch):
    monkeypatch.setenv(diario_do_radio.ENV_TRAVA, str(tmp_path / "radio.lock"))
    caminho = tmp_path / "radio-diario.jsonl"
    monkeypatch.setenv(diario_do_radio.ENV_DIARIO, str(caminho))
    return caminho


@pytest.fixture
def relogio():
    return rm.Relogio()


def _mundo(controles, adaptadores=3):
    radio = rm.RadioDeMentira(adaptadores=(SALA, QUARTO, VARANDA)[:adaptadores])
    for aparelho in QUATRO[:controles]:
        radio.pareado(SALA, aparelho)
    return radio


def _dono(mundo):
    vivo = bd.DonoVivo(mundo)
    assert vivo.ligar()
    return vivo


def _central(dono, mundo, relogio, **extra: Any):
    return cr.CentralDoRadio(
        dono=dono,
        onde_esta=mundo.onde_esta,
        movimento=mundo.hz,
        esquecer_na_ponte=mundo.esquecer_na_ponte,
        relogio=relogio,
        dormir=relogio.dormir,
        sysfs={"listar": lambda _p: [], "raiz": "/nao/existe"},
        **extra,
    )


@pytest.fixture
def mesa_lista(diario, relogio):
    abertos = []

    def montar(controles, adaptadores=3):
        mundo = _mundo(controles, adaptadores)
        dono = _dono(mundo)
        abertos.append(dono)
        return mundo, dono, _central(dono, mundo, relogio)

    yield montar
    for dono in abertos:
        dono.fechar()


@pytest.mark.parametrize("controles", [1, 2, 3, 4])
@pytest.mark.parametrize("adaptadores", [2, 3])
def test_o_mover_move_qualquer_um_dos_quatro_em_qualquer_mesa(
    mesa_lista, relogio, controles, adaptadores
):
    for posicao in range(controles):
        mundo, _dono, central = mesa_lista(controles, adaptadores)
        quem = QUATRO[posicao]
        relogio.agendar(2.0, lambda m=mundo, q=quem: m.segurar_ps_create(q))

        feito = central.mover(quem, QUARTO)

        assert (feito.estado, feito.destino) == (cr.CHEGOU, QUARTO)
        assert mundo.onde_esta(rm.uniq(quem)) == QUARTO
        assert mundo.gestos_perdidos == []
        assert mundo.lapides == [(SALA, quem)]
        for outro in QUATRO[:controles]:
            if outro != quem:
                assert mundo.onde_esta(rm.uniq(outro)) == SALA


def test_ligado_o_gesto_do_usuario_nao_faz_nada_e_por_isso_o_produto_desliga_antes(
    mesa_lista, relogio
):
    mundo, _dono, _ = mesa_lista(1)
    mundo.segurar_ps_create(VERMELHO)
    assert mundo.gestos_perdidos == [VERMELHO]
    assert mundo.onde_esta(rm.uniq(VERMELHO)) == SALA

    mundo.desligar(VERMELHO)
    mundo.segurar_ps_create(VERMELHO)
    assert mundo.fisicos[VERMELHO].pareando is True


def test_o_controle_nao_volta_sozinho_para_a_origem(mesa_lista, relogio):
    mundo, dono, _ = mesa_lista(2)
    voltou = []

    def onde_esta(u):
        if not voltou and mundo.fisicos[VERMELHO].conectado_em == QUARTO:
            voltou.append(mundo.voltar_sozinho(VERMELHO) or "ficou")
        return mundo.onde_esta(u)

    central = _central(dono, mundo, relogio)
    central._onde_esta = onde_esta
    relogio.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))

    feito = central.mover(VERMELHO, QUARTO)

    assert voltou == ["ficou"]

    assert feito.estado == cr.CHEGOU
    assert mundo.onde_esta(rm.uniq(VERMELHO)) == QUARTO
    assert mundo.voltar_sozinho(VERMELHO) == ""
    assert mundo.objeto(SALA, VERMELHO) is None


def test_um_adaptador_so_nao_tem_para_onde_mover(mesa_lista, relogio):
    mundo, _dono, central = mesa_lista(4, adaptadores=1)

    feito = central.mover(AZUL, SALA)

    assert (feito.estado, feito.motivo) == (cr.CHEGOU, cr.MOTIVO_JA_ESTAVA)
    assert mundo.chamadas == [] and mundo.lapides == []
    assert central.mover(AZUL).motivo == cr.MOTIVO_SEM_DESTINO


def test_o_teclado_se_move_sem_desenho_de_dualsense(mesa_lista, relogio):
    mundo, dono, central = mesa_lista(1)
    mundo.pareado(SALA, TECLADO, classe=rm.CLASSE_DE_TECLADO)
    mundo.objeto(SALA, TECLADO)["Appearance"] = 0x3C1
    dono._fotografar()
    relogio.agendar(2.0, lambda: mundo.segurar_ps_create(TECLADO))

    feito = central.mover(TECLADO, QUARTO)

    assert (feito.estado, feito.e_controle) == (cr.CHEGOU, False)
    assert feito.publicar()["classe"] == rm.CLASSE_DE_TECLADO
    assert feito.publicar()["aparencia"] == 0x3C1
    assert feito.publicar()["modalias"] == ""
    assert mundo.objeto(QUARTO, TECLADO)["Connected"] is True
    assert mundo.lapides == [(SALA, TECLADO)]
    assert mundo.onde_esta(rm.uniq(VERMELHO)) == SALA


@pytest.mark.parametrize("controles", [1, 2, 3, 4])
def test_o_conectar_mostra_chegando_quem_volta_pelo_pareamento_antigo(
    mesa_lista, relogio, controles
):
    mundo, _dono, central = mesa_lista(controles)
    do_usuario = QUATRO[controles - 1]
    mundo.desligar(do_usuario)
    relogio.agendar(2.0, lambda: mundo.apertar_ps(do_usuario))

    feito = central.conectar(QUARTO)

    assert (feito.estado, feito.motivo) == (cr.CHEGOU, cr.MOTIVO_PELO_PAREAMENTO_ANTIGO)
    assert (feito.aparelho, feito.destino) == (do_usuario, SALA)
    assert mundo.lapides == []
    assert mundo.propriedade_do_adaptador(QUARTO, "Discovering") is False
    assert mundo.propriedade_do_adaptador(QUARTO, "Pairable") is False
    assert [m.aparelho for m in central.movimentos()] == [do_usuario]


def test_o_conectar_ainda_pareia_quem_segura_ps_create(mesa_lista, relogio):
    mundo, _dono, central = mesa_lista(3)
    mundo.fisicos[ROXO] = rm.Fisico(ROXO, rm.CLASSE_DE_CONTROLE)
    rm.o_usuario_pareia(relogio, mundo, central, ROXO)

    feito = central.conectar(QUARTO)

    assert (feito.estado, feito.motivo, feito.aparelho) == (cr.CHEGOU, "", ROXO)
    assert mundo.onde_esta(rm.uniq(ROXO)) == QUARTO


def test_o_nome_que_o_usuario_deu_vai_junto_no_mover(diario, relogio):
    mundo = rm.RadioDeMentira()
    mundo.pareado(SALA, VERMELHO, nome="Vermelhinho")
    mundo.pareado(SALA, AZUL)
    dono = _dono(mundo)
    central = _central(dono, mundo, relogio)
    relogio.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))

    feito = central.mover(VERMELHO, QUARTO)

    assert feito.estado == cr.CHEGOU
    assert mundo.objeto(QUARTO, VERMELHO)["Alias"] == "Vermelhinho"
    assert feito.publicar()["nome"] == "Vermelhinho"
    relogio.agendar(2.0, lambda: mundo.segurar_ps_create(AZUL))
    azul = central.mover(AZUL, VARANDA)
    assert azul.nome == ""
    assert not [e for e in mundo.escritas if e[2] == "Alias" and e[0] == rm.no_de(VARANDA, AZUL)]
    dono.fechar()


def _no_ar(u, adaptador, ponte=None):
    return {"uniq": rm.uniq(u), "transport": "bt", "connected": True,
            "adaptador": adaptador, "ponte_do_radio": ponte}


def _plano(controles, adaptadores, n_max=None):
    planos = plano_de_radio.plano_por_adaptador(
        controles, adaptadores=adaptadores, n_max=n_max, listar=lambda _p: [],
        raiz="/nao/existe")
    return plano_de_radio.ordem_de_redistribuicao(planos)


def test_quatro_num_adaptador_so_pedem_equilibrar_ate_dois_um_um():
    tres = (SALA, QUARTO, VARANDA)
    mesa_lista = [_no_ar(u, SALA) for u in QUATRO]
    primeira = _plano(mesa_lista, tres)
    assert primeira is not None
    assert (primeira.origem, primeira.destino, primeira.controle) == (SALA, QUARTO, rm.uniq(ROXO))
    assert primeira.modo == ""
    assert (primeira.pontes_na_origem_depois, primeira.pontes_no_destino_depois) == (0, 0)

    mesa_lista = [_no_ar(u, SALA) for u in QUATRO[:3]] + [_no_ar(ROXO, QUARTO)]
    segunda = _plano(mesa_lista, tres)
    assert segunda is not None
    assert (segunda.origem, segunda.destino, segunda.controle) == (SALA, VARANDA, rm.uniq(VERDE))

    mesa_lista = [_no_ar(VERMELHO, SALA), _no_ar(AZUL, SALA), _no_ar(ROXO, QUARTO),
            _no_ar(VERDE, VARANDA)]
    assert _plano(mesa_lista, tres) is None


@pytest.mark.parametrize(("na_sala", "no_quarto", "propoe"), [
    (1, 0, False), (2, 0, True), (2, 1, False), (3, 0, True), (3, 1, True),
    (4, 0, True), (2, 2, False),
])
def test_dois_adaptadores_equilibram_pela_diferenca(na_sala, no_quarto, propoe):
    mesa_lista = ([_no_ar(u, SALA) for u in QUATRO[:na_sala]]
            + [_no_ar(u, QUARTO) for u in QUATRO[na_sala:na_sala + no_quarto]])
    ordem = _plano(mesa_lista, (SALA, QUARTO))
    assert (ordem is not None) is propoe


def test_um_adaptador_so_nao_propoe_nada():
    assert _plano([_no_ar(u, SALA) for u in QUATRO], (SALA,)) is None


def test_quem_sai_para_equilibrar_e_o_ultimo_sem_som():
    mesa_lista = [_no_ar(VERMELHO, SALA), _no_ar(AZUL, SALA), _no_ar(VERDE, SALA),
            _no_ar(ROXO, SALA, "som")]
    ordem = _plano(mesa_lista, (SALA, QUARTO))
    assert ordem is not None and ordem.controle == rm.uniq(VERDE)


def test_as_pontes_alem_do_limite_continuam_na_frente():
    mesa_lista = [_no_ar(VERMELHO, SALA, "som"), _no_ar(AZUL, SALA, "som"),
            _no_ar(VERDE, SALA, "haptica"), _no_ar(ROXO, SALA)]
    ordem = _plano(mesa_lista, (SALA, QUARTO, VARANDA), n_max=2)
    assert ordem is not None
    assert (ordem.controle, ordem.modo) == (rm.uniq(VERDE), "haptica")
    assert ordem.pontes_na_origem_depois == 2


def test_a_central_publica_a_proposta_de_equilibrar(mesa_lista, relogio):
    *_, central = mesa_lista(4)
    publicado = central.publicar([_no_ar(u, SALA) for u in QUATRO])
    assert publicado["proposta"] is not None
    assert publicado["proposta"]["controle"] == rm.uniq(ROXO)
    assert publicado["proposta"]["destino"] == QUARTO


PCI = "0000:00:14.0"


ADAPTADORES_DA_TELA = ("aa:bb:cc:00:00:09", "aa:bb:cc:00:00:15", "aa:bb:cc:00:00:21")


LUGARES_DA_TELA = (f"pci-{PCI}-usb-0:1.2", f"pci-{PCI}-usb-0:4.1.4", f"pci-{PCI}-usb-0:4.1.3")


NOMES_DA_TELA = ("Esquerda", "Direita", "Centro")


def _id(endereco):
    return endereco.replace(":", "").upper()


def _objeto(adaptador, aparelho, **kw: Any):
    no = f"/org/bluez/hci{adaptador}/dev_{aparelho.upper().replace(':', '_')}"
    return AparelhoDoBluez(no, f"/org/bluez/hci{adaptador}", aparelho.upper(), **kw)


@pytest.fixture
def a08_lista(monkeypatch):
    monkeypatch.setattr(em_fundo, "LER_NA_HORA", True)
    monkeypatch.setattr(em_fundo, "_FUNDO", {})
    monkeypatch.setattr(a08_conexoes, "_ABERTO", {})
    monkeypatch.setattr(a08_conexoes, "_FECHADOS", set())
    monkeypatch.setattr(a08_conexoes, "_CENA_NA_TELA", {})
    monkeypatch.setattr(a08_conexoes, "_SALA_NA_TELA", {})
    monkeypatch.setattr(a08_conexoes, "_CHEGADAS", {})
    monkeypatch.setattr(a08_conexoes, "_mesa_do_radio", lambda recarregar=False: Mesa())
    return a08_conexoes


def _montar(a08_lista, monkeypatch, *, adaptadores=3, aparelhos=()):
    lidos = tuple(
        AdaptadorDoBluez(f"/org/bluez/hci{i}", f"hci{i}", ADAPTADORES_DA_TELA[i].upper(),
                         lugar=LUGARES_DA_TELA[i], varrendo=False)
        for i in range(adaptadores))
    monkeypatch.setattr(em_fundo, "_FUNDO", {})
    monkeypatch.setattr(em_fundo, "ler_o_bluez", lambda: (lidos, aparelhos))
    maquina = MaquinaConfig(adaptadores={_id(ADAPTADORES_DA_TELA[i]).lower():
                                         {"nome": NOMES_DA_TELA[i]}
                                         for i in range(adaptadores)})
    monkeypatch.setattr(a08_lista, "_ler_a_maquina", lambda: (maquina, {3: PCI}))


def _estado(onde, *, pontes=None, central=None):
    pontes = pontes or {}
    return {
        "controllers": [
            {"uniq": rm.uniq(c), "transport": "bt", "connected": True,
             "adaptador": ADAPTADORES_DA_TELA[i], "hz_movimento": 150.0, "hz_voz": 0.0,
             "ponte_do_radio": pontes.get(c), "audio": {"mic_mudo": True}}
            for c, i in onde.items()],
        "radio_central": central or {"movimentos": [], "proposta": None},
    }


def _ctx_lista(estado, jogadores=None):
    cores = {VERMELHO: ("cosmic-red", "Cosmic Red"), AZUL: ("white", "White"),
             VERDE: ("", ""), ROXO: ("galactic-purple", "Galactic Purple")}
    jogadores = jogadores or {c: n for n, c in enumerate(QUATRO, start=1)}
    mesa_lista = [{"uniq": rm.uniq(c), "cor": cores[c][0], "nome": cores[c][1],
             "jogador": jogadores[c]}
            for c in QUATRO if any(e["uniq"] == rm.uniq(c) for e in estado["controllers"])]
    return Contexto(state=estado, conectados=list(estado["controllers"]), mesa=mesa_lista)


def _cena(a08_lista, estado, **kw: Any):
    ctx = _ctx_lista(estado, **kw)
    a08_lista.campos_do_radio(ctx)
    return dict(a08_lista._CENA_NA_TELA)


def _linha(a08_lista, cena, quem):
    ap = next(a for a in cena["aparelhos"] if a["id"].replace(":", "").lower()
              == quem.replace(":", "").lower())
    return str(a08_lista.html_da_linha(ap, cena))


@pytest.mark.parametrize("quantos", [1, 2, 3, 4])
def test_a_lotacao_conta_as_pontes_e_nao_os_controles(a08_lista, monkeypatch, quantos):
    _montar(a08_lista, monkeypatch)
    onde = {c: 1 for c in QUATRO[:quantos]}
    cena = _cena(a08_lista, _estado(onde))
    direita = next(lug for lug in cena["lugares"] if lug["id"] == _id(ADAPTADORES_DA_TELA[1]))
    cartao = a08_lista.html_do_lugar(direita, cena)
    teto = a08_lista.n_max_do_lugar(cena, direita["id"])
    assert cartao.count('<i class="cheia') == 0
    assert cartao.count('<i class="aguarda"') == quantos
    assert cartao.count('<i class="livre"></i>') == teto - quantos
    assert f'data-dica="0 de {teto} com som e vibração' in cartao

    com_som = _cena(a08_lista, _estado(onde, pontes={c: "som" for c in onde}))
    direita = next(lug for lug in com_som["lugares"] if lug["id"] == _id(ADAPTADORES_DA_TELA[1]))
    cartao = a08_lista.html_do_lugar(direita, com_som)
    teto = a08_lista.n_max_do_lugar(com_som, direita["id"])
    assert cartao.count('<i class="cheia') == quantos
    assert f'data-dica="{quantos} de {teto} com som e vibração' in cartao
    assert teto >= quantos and 'class="lotacao passou"' not in cartao

    monkeypatch.setattr(a08_lista, "PONTES_POR_ADAPTADOR", 2)
    apertado = a08_lista.html_do_lugar(direita, com_som)
    assert ('class="lotacao passou"' in apertado) is (quantos > 2)
    assert ('<b class="teto"></b>' in apertado) is (quantos > 2)


@pytest.mark.parametrize("quantos", [2, 3, 4])
def test_os_controles_amontoados_acendem_a_lampada_e_o_equilibrar_tem_o_que_perguntar(
    a08_lista, monkeypatch, quantos
):
    _montar(a08_lista, monkeypatch)
    onde = {c: 1 for c in QUATRO[:quantos]}
    ordem = plano_de_radio.ordem_de_redistribuicao(plano_de_radio.plano_por_adaptador(
        _estado(onde)["controllers"], adaptadores=ADAPTADORES_DA_TELA,
        listar=lambda _p: [], raiz="/nao/existe"))
    assert ordem is not None
    estado = _estado(onde, central={"movimentos": [], "proposta": ordem.publicar()})
    cena = _cena(a08_lista, estado)

    destino, outro = _id(ordem.destino), _id(ADAPTADORES_DA_TELA[1])
    assert cena["proposta"] == {"controle": ordem.controle, "destino": destino} and outro != destino
    moldes = a08_lista.html_dos_moldes(cena)
    assert f'class="balao-molde" data-controle="{ordem.controle}"' in moldes
    assert (f'data-alvo="{ordem.controle}" data-destino="{destino}" data-sim="Mover"' in moldes)
    assert a08_lista.equilibrar_radio(None, {}, None) == {"armou": True}
    dicas = a08_lista._html_das_dicas([], cena)
    assert f'data-destino="{destino}"' in dicas and ">Mover</button>" in dicas

    assert not cena["fechados"] and a08_lista.o_lugar_aberto(cena) == outro
    a08_lista.abrir_adaptador(None, {"alvo": outro}, None)
    fechada = _cena(a08_lista, estado)
    assert a08_lista.o_lugar_aberto(fechada) == "" and outro in a08_lista.lugares_fechados(fechada)
    for na_tela in (cena, fechada):
        lug = next(lug for lug in na_tela["lugares"] if lug["id"] == destino)
        assert 'class="lampada"' in a08_lista.html_do_lugar(lug, na_tela)


def test_a_proposta_pelo_ruido_usa_o_mover_de_sempre_sem_cartao_que_diga_outra_causa(
    a08_lista, monkeypatch
):
    _montar(a08_lista, monkeypatch)
    onde = {VERMELHO: 0, AZUL: 1}
    destino = _id(ADAPTADORES_DA_TELA[2])
    proposta = {"controle": rm.uniq(AZUL), "destino": ADAPTADORES_DA_TELA[2]}
    cenas = [_cena(a08_lista, _estado(onde, central={
        "movimentos": [], "proposta": {**proposta, "pelo_ruido": ruido}})) for ruido in (False, True)]
    cartoes = [f'data-destino="{destino}"' in a08_lista._html_das_dicas([], c) for c in cenas]
    assert cartoes == [True, False]
    moldes = [a08_lista.html_dos_moldes(c) for c in cenas]
    assert moldes[0] == moldes[1]
    assert f'data-destino="{destino}" data-sim="Mover"' in moldes[1]
    assert a08_lista.equilibrar_radio(None, {}, None) == {"armou": True}


def test_o_conectar_da_tela_propoe_o_adaptador_longe_do_usb3(a08_lista, monkeypatch):
    from hefesto_dualsense4unix.integrations.ruido_do_usb3 import RUIDO

    _montar(a08_lista, monkeypatch)
    for no_hub, limpo in ((0, 1), (1, 0)):
        monkeypatch.setattr(RUIDO, "adaptadores", lambda *, esperar=True, n=no_hub: frozenset(
            {ADAPTADORES_DA_TELA[n].replace(":", "")}))
        assert _cena(a08_lista, _estado({}))["destino_da_central"] == _id(ADAPTADORES_DA_TELA[limpo])
        cheia = _cena(a08_lista, _estado({c: 2 for c in QUATRO}, pontes={c: "som" for c in QUATRO}))
        for ap in cheia["aparelhos"]:
            ap["pede_ponte"] = True
        cheia["teto_publicado"] = {_id(ADAPTADORES_DA_TELA[2]): 2}
        lotado = {a.destino for a in a08_lista.reparticao_da_cena(cheia).assentos if not a.fica}
        assert lotado == {_id(ADAPTADORES_DA_TELA[limpo])}


def test_sem_proposta_o_equilibrar_treme(a08_lista, monkeypatch):
    _montar(a08_lista, monkeypatch)
    cena = _cena(a08_lista, _estado({VERMELHO: 0, AZUL: 0, VERDE: 1, ROXO: 2}))
    assert cena["proposta"] is None
    assert "lampada" not in a08_lista.html_da_sala(cena)
    with pytest.raises(RuntimeError):
        a08_lista.equilibrar_radio(None, {}, None)


@pytest.mark.parametrize("lampada, junto, usb3", itertools.product([0, 1], repeat=3))
@pytest.mark.parametrize("moram", [0, 1, 4])
def test_todo_sinal_do_adaptador_aberto_diz_o_que_e(a08_lista, monkeypatch, moram, lampada, junto, usb3):
    _montar(a08_lista, monkeypatch)
    cena = _cena(a08_lista, _estado({c: 1 for c in QUATRO[:moram]}))
    lug = cena["lugares"][1]
    lug.update(junto="colado em outro rádio" * junto, usb3=usb3)
    cena.update(aberto=lug["id"], destino_do_conectar=lug["id"],
                proposta={"destino": lug["id"]} if lampada else None)
    cartao = a08_lista.html_do_lugar(lug, cena)
    sinais = re.findall(r'class="(?:marca (?:junto|usb3)|lampada)"[^>]* data-dica="([^"]+)"', cartao)
    assert " aberto" in cartao and len(sinais) == lampada + junto + usb3
    escrito = re.split(r"<[^>]*>", cartao.split('<div class="aparelhos"')[1])
    assert [s for s in sinais if s not in escrito] == []
    assert (cx.NADA_NO_ADAPTADOR in escrito) is (moram == 0)


def _esperando(aparelho, destino, **kw: Any):
    return {"aparelho": aparelho, "destino": ADAPTADORES_DA_TELA[destino],
            "estado": "esperando", "passo": "gesto", "motivo": "", "origens": [],
            "quando": time.time(), **kw}


def test_o_teclado_esperando_nao_pede_ps_create_nem_veste_dualsense(a08_lista, monkeypatch):
    _montar(a08_lista, monkeypatch)
    central = {"movimentos": [_esperando(TECLADO, 2, e_controle=False,
                                         classe=rm.CLASSE_DE_TECLADO, modalias="",
                                         nome="BT5.0 Keyboard")],
               "proposta": None}
    cena = _cena(a08_lista, _estado({VERMELHO: 0}, central=central))
    linha = _linha(a08_lista, cena, TECLADO)
    assert "#rd-teclado" in linha and "#rd-ds" not in linha
    assert "PS + Create" not in linha
    assert "ponha o teclado para parear" in linha
    centro = next(lug for lug in cena["lugares"] if lug["id"] == _id(ADAPTADORES_DA_TELA[2]))
    assert not centro.get("conectando")
    topo = a08_lista._marcas_de_onde(centro, cena)
    visivel = topo.replace(re.search(r'<span class="espera busca".*?</span>', topo).group(0), "")
    assert "PS + Create" not in visivel and "#rd-teclado" in visivel


@pytest.mark.parametrize(("modalias", "gesto"), [
    ("bluetooth:v054Cp0CE6d0100", "Segure PS + Create"),
    ("bluetooth:v054Cp0DF2d0100", "Segure PS + Create"),
    ("bluetooth:v054Cp09CCd0100", "Segure PS + Share"),
    ("bluetooth:v2DC8p6002d0100", ""),
    ("", "Segure PS + Create"),
])
def test_cada_controle_diz_o_gesto_do_modelo_dele(a08_lista, modalias, gesto):
    ap = {"tipo": "controle", "modalias": modalias}
    assert a08_lista.gesto_de_parear(ap) == gesto
    fala = a08_lista._como_se_pareia(ap)
    if gesto:
        assert gesto.removeprefix("Segure ") in fala
    else:
        assert "PS" not in fala and "ponha o controle para parear" in fala


def test_o_outro_aparelho_nao_vira_o_outro(a08_lista):
    assert a08_lista._como_se_pareia({"tipo": "outro"}) == "Depois, ponha o aparelho para parear."
    assert a08_lista._como_se_pareia({"tipo": "caixa"}) == "Depois, ponha a caixa de som para parear."


def test_o_teclado_de_baixo_consumo_tem_o_desenho_do_teclado(a08_lista, monkeypatch):
    aparelhos = (
        _objeto(0, TECLADO, nome="BT5.0 Keyboard", conectado=True, icone="input-keyboard"),
        _objeto(1, "aa:bb:cc:00:00:6d", nome="Mouse", conectado=False, rssi=-50,
                icone="input-mouse"),
        _objeto(1, "aa:bb:cc:00:00:6e", nome="Celular", conectado=False, rssi=-60,
                icone="phone"),
        _objeto(2, "aa:bb:cc:00:00:6f", nome="Fone", conectado=True, classe=0x240404),
    )
    _montar(a08_lista, monkeypatch, aparelhos=aparelhos)
    a08_lista._ABERTO["lugar"] = _id(ADAPTADORES_DA_TELA[1])
    cena = _cena(a08_lista, _estado({VERMELHO: 0}))
    assert cena["destino_do_conectar"] == _id(ADAPTADORES_DA_TELA[1])
    tipos = {a["id"]: a["tipo"] for a in cena["aparelhos"]}
    assert tipos[_id(TECLADO)] == "teclado"
    assert tipos[_id("aa:bb:cc:00:00:6f")] == "fone"
    assert "#rd-teclado" in _linha(a08_lista, cena, TECLADO)
    perto = {a["id"]: a["tipo"] for a in cena["perto"]}
    assert perto[_id("aa:bb:cc:00:00:6d")] == "mouse"
    assert perto[_id("aa:bb:cc:00:00:6e")] == "celular"
    moldes = a08_lista.html_dos_moldes(cena)
    painel = moldes[moldes.index('data-painel="conectar"'):]
    assert "#rd-mouse" in painel and "#rd-celular" in painel
    assert "#rd-radio" not in painel


def test_o_vizinho_que_o_sistema_reconhece_mostra_o_desenho_dele(a08_lista):
    cena = {"lugares": [{"id": "L1", "nome": "Sala"}], "aparelhos": [], "vizinhos": [
        {"id": "046d:c52b", "tipo": "", "nome": "", "sugestao": "Teclado",
         "sugestao_tipo": "teclado", "lido": "Teclado"},
        {"id": "0bda:8179", "tipo": "wifi", "nome": "Wi-Fi", "sugestao": "",
         "sugestao_tipo": ""},
        {"id": "1234:5678", "tipo": "", "nome": "", "sugestao": "", "sugestao_tipo": ""},
    ]}
    canais = a08_lista.html_dos_canais(cena)
    rotulos = re.findall(r'<button class="rotulo vizinho".*?</button>', canais)
    assert len(rotulos) == 3
    assert "#rd-teclado" in rotulos[0]
    assert "#rd-wifi" in rotulos[1]
    assert "#rd-ajuda" in rotulos[2] and 'data-alvo="1234:5678"' in rotulos[2]
    assert all("#rd-radio" not in r for r in rotulos)


def test_o_nome_segue_o_controle_e_o_numero_segue_o_daemon(a08_lista, monkeypatch):
    aparelhos = (
        _objeto(0, VERMELHO, nome="Vermelhinho", conectado=True),
        _objeto(2, VERMELHO, nome="Reserva", conectado=False),
    )
    _montar(a08_lista, monkeypatch, aparelhos=aparelhos)
    estado = _estado({VERMELHO: 0, AZUL: 0})
    cena = _cena(a08_lista, estado, jogadores={VERMELHO: 4, AZUL: 1, VERDE: 2, ROXO: 3})
    vermelho = next(a for a in cena["aparelhos"] if a["id"] == rm.uniq(VERMELHO))
    assert a08_lista.nome_na_conexoes(vermelho) == "Vermelhinho"
    assert vermelho["jogador"] == 4
    linha = _linha(a08_lista, cena, VERMELHO)
    assert "Vermelhinho" in linha and "Reserva" not in linha
    assert "● Cosmic Red" not in linha and "P4" not in linha

    cena = _cena(a08_lista, estado, jogadores={VERMELHO: 3, AZUL: 1, VERDE: 2, ROXO: 4})
    vermelho = next(a for a in cena["aparelhos"] if a["id"] == rm.uniq(VERMELHO))
    assert (a08_lista.nome_na_conexoes(vermelho), vermelho["jogador"]) == ("Vermelhinho", 3)
    azul = next(a for a in cena["aparelhos"] if a["id"] == rm.uniq(AZUL))
    assert a08_lista.nome_na_conexoes(azul) == "White"
    assert "Vermelhinho" in a08_lista.html_dos_moldes(cena)


OS_QUATRO_DO_NOME = (("aa:bb:cc:00:00:01", "usb"), ("aa:bb:cc:00:00:02", "bt"),
                     ("aa:bb:cc:00:00:03", "usb"), ("aa:bb:cc:00:00:04", "bt"))

DIGITAR_O_NOME = r"""(function(){
  var idas = [], campo = document.querySelector('input.gc-dono');
  window.webkit = {messageHandlers: {hefesto: {postMessage: function(s){ idas.push(JSON.parse(s)); }}}};
  campo.focus();
  campo.click();
  'Roxao'.split('').forEach(function(letra){
    campo.value += letra;
    campo.dispatchEvent(new Event('input', {bubbles: true}));
    window.__hef.pintar({mesa: {}, colunas: {p1: {dono: 'Velho'}}});
  });
  var editado = campo.value;
  campo.dispatchEvent(new Event('change', {bubbles: true}));
  idas.forEach(function(o){ window.__hef.voltouDoVoo(o.voo, true); });
  campo.blur();
  window.__hef.pintar({mesa: {}, colunas: {p1: {dono: 'Novo'}}});
  return JSON.stringify({idas: idas.filter(function(o){ return o.gesto === 'dono-renomear'; })
    .map(function(o){ return [o.evento, o.valor]; }), editado: editado, solto: campo.value});
})()"""


def _a_mesa_do_nome(cor):
    conectados = [{"uniq": u, "transport": via, "connected": True, "jogador": n, "index": n - 1,
                   "is_primary": n == 1, "nome_declarado": cor or None}
                  for n, (u, via) in enumerate(OS_QUATRO_DO_NOME, start=1)]
    mesa = [{"pref": f"p{n}", "uniq": u, "jogador": n, "cor": "", "nome": cor or "DualSense",
             "via": via.upper(), "transporte": via}
            for n, (u, via) in enumerate(OS_QUATRO_DO_NOME, start=1)]
    return Contexto(state={"controllers": conectados}, mesa=mesa, conectados=conectados)


def _o_nome_em_cada_lugar(ctx, uniq):
    from hefesto_dualsense4unix.cli import cmd_status
    from hefesto_dualsense4unix.interface import controle_vivo
    from hefesto_dualsense4unix.interface.pacotes import (
        a02_controles as a02, a03_gatilhos as a03, a04_iluminacao as a04, a06_navegacao as a06,
        a09_sistema as a09, a10_perfis as a10, a13_mapa_do_controle as a13, nome_do_jogador,
    )
    from hefesto_dualsense4unix.mods.porta import Porta

    n = [u for u, _ in OS_QUATRO_DO_NOME].index(uniq)
    c, casa = ctx.conectados[n], ctx.mesa[n]
    limpo = lambda html_: re.sub(r"<[^>]+>", "", html_)  # noqa: E731
    nomes = nome_do_jogador.nomes_dos_donos()
    da_porta = Porta._ao_vivo_sem_a_calada(SimpleNamespace(
        _relogio=lambda: 0.0, _escritas={}, _os_apertados_de=lambda _c: {},
        _controles_do_ao_vivo=lambda: [{"uniq": uniq, "cor": c["nome_declarado"]}]), "x")
    return {
        "controles": a02.campos_da_aba(nomes, uniq, casa, casa["via"])["aba-nome"],
        "fita": nome_do_jogador.mesa_com_o_nome(ctx.mesa)[n]["nome"],
        "gatilhos": a03._identidade_viva(ctx, c)[1],
        "iluminação": a04._nome_da_coluna(ctx, uniq),
        "navegação": limpo(a06.chips_de_quem_navega(
            nome_do_jogador.mesa_com_o_nome([casa]))),
        "conexões": a08_conexoes.nome_na_conexoes(
            {"tipo": "controle", "nome": nomes.get(nome_do_jogador.mac(uniq), ""),
             **a08_conexoes._a_cara_do_controle(casa)}),
        "sistema": a09._nome_do_plastico(c, ctx.mesa),
        "perfis": a10._mesa_com_rotulo(ctx.mesa)[n]["rotulo"].split(a10.SEPARADOR_EM_TEXTO)[0],
        "mapa": limpo(a13.pacote(ctx)["blocos"][a13.BLOCO_DOS_CONTROLES]).split(" • ")[n][-len(
            nomes.get(nome_do_jogador.mac(uniq), "") or c["nome_declarado"] or "DualSense"):],
        "extensões": controle_vivo.vivo_de({"ao_vivo": da_porta}, None).controles[0].nome,
        "linha de comando": cmd_status._o_controle_em_dados(c, n + 1)["nome"],
        "quem recebe": a08_conexoes._quem_recebe_da_mesa(ctx, None)[n][1].split(" · ")[0],
        "quem se testa": a08_conexoes._quem_se_testa(ctx)[n][1].split(" · ")[0],
        "dica do jogador": re.search(r"O (.+) é o Player", a04.pacote(ctx)["colunas"][uniq]["players"])[1],
        "dica da troca": re.findall(r": o (.+) fica com o", a04.pacote(ctx)["colunas"][
            ctx.conectados[n - 1]["uniq"]]["players"])[n - (n > 0)],
        "dica da luz": re.search(r'data-dica="(.+?) \(', a04.pacote(ctx)["colunas"][uniq]["luz"])[1],
    }


@pytest.mark.parametrize(("dado", "cor", "diz"), [
    ("Lua", "Cosmic Red", "Lua"), ("", "Cosmic Red", "Cosmic Red"), ("", "", "DualSense")],
    ids=["o-nome-dado", "a-cor", "sem-nada"])
def test_toda_tela_diz_o_mesmo_nome_dos_quatro_controles(a08_lista, monkeypatch, dado, cor, diz):
    monkeypatch.setattr(em_fundo, "ler_o_bluez", lambda: ((), ()))
    for n, (uniq, _via) in enumerate(OS_QUATRO_DO_NOME, start=1):
        assert not dado or utils_maquina.gravar_o_nome_do_controle(uniq, f"{dado} {n}")
    ctx = _a_mesa_do_nome(cor)
    for n, (uniq, _via) in enumerate(OS_QUATRO_DO_NOME, start=1):
        lidos = _o_nome_em_cada_lugar(ctx, uniq)
        assert lidos == dict.fromkeys(lidos, f"{diz} {n}" if dado else diz)
        (pede,) = a08_conexoes._quem_pede_para_parear(
            {"pedindo": [{"aparelho": uniq, "adaptador": ADAPTADORES_DA_TELA[0],
                          "nome": "DualSense Wireless Controller"}]},
            [{"id": _id(ADAPTADORES_DA_TELA[0])}], ())
        assert pede["nome"] == (f"{dado} {n}" if dado else "Controle")


def test_a_extensao_diz_o_mesmo_modelo_da_tela_quando_a_cor_nao_se_le(monkeypatch):
    from hefesto_dualsense4unix.daemon.subsystems import identity
    from hefesto_dualsense4unix.integrations.cor_do_plastico import IdentidadeDeFabrica
    from hefesto_dualsense4unix.interface.mesa_viva import LeitorDeCor, mesa_do_estado
    from hefesto_dualsense4unix.mods.porta import Porta, controles_no_servico

    modelos = ("DualSense Edge", "DualSense", "DualSense", "DualSense Edge")
    lidos = {u: IdentidadeDeFabrica(motivo="o aparelho não respondeu", modelo=m)
             for (u, _via), m in zip(OS_QUATRO_DO_NOME, modelos, strict=True)}
    ligados = [{"uniq": u, "transport": via, "connected": True, "player_slot": n}
               for n, (u, via) in enumerate(OS_QUATRO_DO_NOME, start=1)]
    leitor = LeitorDeCor(leitor=lidos.get)
    for uniq in lidos:
        leitor.perguntar(uniq)
    monkeypatch.setattr(identity, "correr_fora_do_laco", lambda trabalho: trabalho() or True)
    registro = identity.ControllerIdentityRegistry()
    registro.armar_a_pergunta_de_fabrica(lidos.get)
    for uniq in lidos:
        registro.agendar_a_pergunta_de_fabrica(uniq)
    daemon = SimpleNamespace(controller=SimpleNamespace(describe_controllers=lambda: ligados),
                             identity_registry=registro)
    da_porta = Porta._ao_vivo_sem_a_calada(SimpleNamespace(
        _relogio=lambda: 0.0, _escritas={}, _os_apertados_de=lambda _c: {},
        _controles_do_ao_vivo=controles_no_servico(daemon)), "x")
    da_tela = mesa_do_estado({"controllers": ligados}, leitor.conhecidos())
    assert tuple(m["nome"] for m in da_tela) == modelos
    assert tuple(c["nome"] for c in da_porta["controles"]) == modelos


def test_o_mapa_das_portas_e_a_linha_que_nao_conectou_dizem_o_nome_dado(a08_lista, monkeypatch):
    from hefesto_dualsense4unix.interface import arranjo_desta_maquina, hefesto_vivo
    from hefesto_dualsense4unix.interface.pacotes import a04_iluminacao

    monkeypatch.setattr(em_fundo, "ler_o_bluez", lambda: ((), ()))
    uniq, destino = OS_QUATRO_DO_NOME[1][0], _id(ADAPTADORES_DA_TELA[0])
    assert utils_maquina.gravar_o_nome_do_controle(uniq, "Lua & Sol")
    ctx, lidos = _a_mesa_do_nome("White"), []
    piloto = hefesto_vivo.Piloto.__new__(hefesto_vivo.Piloto)
    piloto.pagina, piloto._mesa_de_agora = arranjo_desta_maquina.PAGINA, ctx.mesa
    monkeypatch.setattr(arranjo_desta_maquina, "para_a_pagina",
                        lambda os_controles: lidos.extend(os_controles()) or {})
    monkeypatch.setattr(hefesto_vivo.pacotes.fios, "soltar", lambda _nome, ler: ler())
    monkeypatch.setattr(hefesto_vivo.GLib, "idle_add", lambda _f: None)
    piloto._entregar_o_arranjo()
    assert [m["nome"] for m in lidos] == ["White", "Lua & Sol", "White", "White"]
    movimento = {"aparelho": uniq, "destino": destino, "estado": "nao_chegou", "motivo": "prazo",
                 "nome": "Velho", "quando": 100.0}
    (linha,) = a08_conexoes._os_que_nao_conectaram(ctx, [movimento], 101.0, [destino])
    assert linha["nome"] == "Lua & Sol"
    dicas = a04_iluminacao.pacote(ctx)["colunas"][OS_QUATRO_DO_NOME[0][0]]["players"]
    assert "o Lua &amp; Sol fica com o 1" in dicas


def test_digitar_cinco_letras_manda_um_pedido_so_e_a_linha_nao_se_redesenha():
    lido = _no_webkit(PAGINA_aprovado, VISTA, [DIGITAR_O_NOME])[0]
    assert lido == {"idas": [["change", "Roxao"]], "editado": "Roxao", "solto": "Novo"}


def test_o_campo_com_o_foco_reposto_na_volta_recebe_o_nome():
    from hefesto_dualsense4unix.interface.hefesto_vivo import MEMORIA_DA_ABA

    caminho = """(function(){ var e = document.querySelector('input.gc-dono'), c = '';
      for(; e !== document.body; e = e.parentElement)
        c = '>' + Array.prototype.indexOf.call(e.parentElement.children, e) + c;
      return 'body' + c; })()"""
    volta = MEMORIA_DA_ABA.strip().rstrip(";") % ('{"foco": ' + caminho + "}")
    ler = """(function(){ var c = document.querySelector('input.gc-dono'), lidos = [];
      function pintar(nome){ window.__hef.pintar({mesa: {}, colunas: {p1: {dono: nome}}});
        lidos.push(c.value); }
      lidos.push(document.activeElement === c);
      pintar('Lua'); pintar('Sol');
      document.execCommand('insertText', false, 'x');
      var digitado = c.value;
      pintar('Mar');
      return JSON.stringify({lidos: lidos.slice(0, 3), segura: c.value === digitado && digitado !== 'Sol'}); })()"""
    lido = _no_webkit(PAGINA_aprovado, VISTA, [volta, ler])[1]
    assert lido == {"lidos": [True, "Lua", "Sol"], "segura": True}
    bloco = """(function(){ var caixa = document.querySelector('input.gc-dono').parentElement;
      caixa.id = 'o-bloco'; window.__hef.pintar({mesa: {}, blocos: {'#o-bloco': '<b>Novo</b>'}});
      return JSON.stringify({texto: caixa.textContent}); })()"""
    assert _no_webkit(PAGINA_aprovado, VISTA, [volta, bloco])[1] == {"texto": "Novo"}


def _a_tela_diz(resposta, capsys):
    from hefesto_dualsense4unix.interface.hefesto_vivo import Piloto

    tela = SimpleNamespace(aplicados=[], _js=lambda _s: None)
    tela._deu_certo = lambda *a: Piloto._deu_certo(tela, *a)
    Piloto._deu_certo_dizendo(tela, "08-conexoes.html", "aparelho-renomear", "", resposta)
    return tela.aplicados, "aplicado" in capsys.readouterr().out


def test_o_nome_se_grava_pelo_endereco_e_o_que_nao_gravou_nao_sai_aplicado(
        a08_lista, monkeypatch, capsys):
    uniq = OS_QUATRO_DO_NOME[1][0]
    monkeypatch.setattr(em_fundo, "ler_o_bluez", lambda: ((), (SimpleNamespace(
        endereco=uniq.upper(), nome="", classe=0x2508, conectado=False, icone="", modalias=""),)))
    monkeypatch.setattr(a08_conexoes, "_alias_do_aparelho", lambda *_a: 1 / 0)
    pedir = lambda nome: GESTOS[("08-conexoes.html", "aparelho-renomear")](  # noqa: E731
        None, {"alvo": uniq.upper().replace(":", ""), "valor": nome, "evento": "change"}, None)
    guardado = lambda: utils_maquina.nomes_dos_controles(  # noqa: E731
        carregar_maquina()).get(uniq.replace(":", ""))
    assert _a_tela_diz(pedir("lua"), capsys) == (["08-conexoes.html:aparelho-renomear"], True)
    assert guardado() == "Lua"
    assert _a_tela_diz(pedir("Lua"), capsys) == ([], False)
    pedir("")
    assert guardado() is None
    with pytest.raises(ValueError):
        GESTOS[("08-conexoes.html", "aparelho-renomear")](
            None, {"alvo": "aa:bb:cc:00:00:77", "valor": "Fone"}, None)


def test_ninguem_le_o_nome_do_controle_por_fora_do_leitor_unico():
    raiz = pathlib.Path(utils_maquina.__file__).parents[1]
    leitores = {"como_se_chama", "nome_sem_dono"}
    da_casa = {"utils/nome_do_controle.py", "utils/maquina.py"}
    da_cor = {"interface/mesa_viva.py", "interface/pacotes/__init__.py"}
    fora = []
    for arquivo in sorted(raiz.rglob("*.py")):
        nome = arquivo.relative_to(raiz).as_posix()
        if nome in da_casa:
            continue
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        dentro = {id(x) for no in ast.walk(arvore) if isinstance(no, ast.Call)
                  and getattr(no.func, "id", "") in leitores for x in ast.walk(no)}
        for no in ast.walk(arvore):
            quem = getattr(no, "attr", "") or getattr(no, "id", "") or getattr(no, "name", "")
            le_a_cor = (isinstance(no, ast.Call) and getattr(no.func, "attr", "") == "get"
                        and no.args and getattr(no.args[0], "value", "") == "nome_declarado")
            if quem == "nomes_dos_controles" or (
                    le_a_cor and id(no) not in dentro and nome not in da_cor):
                fora.append(f"{nome}:{no.lineno}")
    assert fora == []


def test_renomear_escreve_o_nome_em_todo_adaptador_que_conhece_o_controle(
    diario, monkeypatch, a08_lista
):
    mundo = rm.RadioDeMentira()
    mundo.pareado(SALA, VERMELHO, nome="Reserva")
    mundo.pareado(QUARTO, VERMELHO, host=False)
    dono = _dono(mundo)
    monkeypatch.setattr(bd, "dono", lambda: dono)

    escrita = a08_lista._alias_do_aparelho(VERMELHO.upper(), "Vermelhinho")

    assert escrita.feita
    assert mundo.objeto(SALA, VERMELHO)["Alias"] == "Vermelhinho"
    assert mundo.objeto(QUARTO, VERMELHO)["Alias"] == "Vermelhinho"
    dono.fechar()


def test_quem_voltou_pelo_pareamento_antigo_pisca_no_adaptador_em_que_chegou(
    a08_lista, monkeypatch
):
    _montar(a08_lista, monkeypatch)
    chegou = {"aparelho": ROXO, "destino": ADAPTADORES_DA_TELA[0], "estado": "chegou",
              "passo": "fim", "motivo": cr.MOTIVO_PELO_PAREAMENTO_ANTIGO, "origens": [],
              "e_controle": True, "quando": time.time()}
    cena = _cena(a08_lista, _estado({VERMELHO: 0, ROXO: 0},
                              central={"movimentos": [chegou], "proposta": None}))
    esquerda = next(lug for lug in cena["lugares"] if lug["id"] == _id(ADAPTADORES_DA_TELA[0]))
    assert esquerda["chegou"] == [ROXO]
    assert f'data-chegou="{ROXO}"' in a08_lista.html_do_lugar(esquerda, cena)


def test_com_um_adaptador_so_a_caixa_nasce_e_fica_aberta(a08_lista, monkeypatch):
    _montar(a08_lista, monkeypatch, adaptadores=1)
    cena = _cena(a08_lista, _estado({VERMELHO: 0, AZUL: 0}))
    unico = cena["lugares"][0]
    aberta = re.compile(r'^<div class="lugar cor-[a-z]+ aberto"')
    assert aberta.match(a08_lista.html_do_lugar(unico, cena))
    a08_lista.abrir_adaptador(None, {"alvo": unico["id"]}, None)
    cena = _cena(a08_lista, _estado({VERMELHO: 0, AZUL: 0}))
    assert aberta.match(a08_lista.html_do_lugar(cena["lugares"][0], cena))

    def abertas(c):
        cartoes = re.findall(r'<div class="(lugar [^"]*)" data-id=', a08_lista.html_da_sala(c))
        return ["aberto" in classes.split() for classes in cartoes]

    _montar(a08_lista, monkeypatch, adaptadores=2)
    cena = _cena(a08_lista, _estado({VERMELHO: 0, AZUL: 1}))
    assert not cena["fechados"]
    assert sorted(abertas(cena)) == [False, True]
    ids = [lug["id"] for lug in cena["lugares"]]
    fechado = ids[abertas(cena).index(False)]
    outro = next(i for i in ids if i != fechado)
    so = {i: [x == i for x in ids] for i in ids}
    for clicado, esperado in ((fechado, so[fechado]), (outro, so[outro]),
                              (outro, [False, False]), (fechado, so[fechado])):
        a08_lista.abrir_adaptador(None, {"alvo": clicado}, None)
        cena = _cena(a08_lista, _estado({VERMELHO: 0, AZUL: 1}))
        assert abertas(cena) == esperado
        aberto = a08_lista.o_lugar_aberto(cena)
        assert cena["destino_do_conectar"] == (aberto or cena["destino_da_central"])


@pytest.mark.parametrize("onde", [{}, {VERMELHO: 0}, {VERMELHO: 1}, {VERMELHO: 2},
                                  {VERMELHO: 2, AZUL: 1}, {VERMELHO: 1, AZUL: 0, VERDE: 2}])
@pytest.mark.parametrize("adaptadores", [2, 3])
def test_a_sanfona_nasce_no_adaptador_que_tem_controle_ligado(
    a08_lista, monkeypatch, onde, adaptadores
):
    onde = {c: i for c, i in onde.items() if i < adaptadores}
    _montar(a08_lista, monkeypatch, adaptadores=adaptadores)
    cena = _cena(a08_lista, _estado(onde))
    com_controle = {_id(ADAPTADORES_DA_TELA[i]) for i in onde.values()}
    ids = [str(lug["id"]) for lug in cena["lugares"]]
    esperado = next((i for i in ids if i in com_controle), cena["destino_da_central"])
    assert a08_lista.o_lugar_aberto(cena) == esperado
    assert a08_lista.lugares_fechados(cena) == frozenset(ids) - {esperado}
    assert cena["destino_do_conectar"] == cena["destino_da_central"]


def test_a_ordem_que_o_usuario_arrasta_fica_gravada(a08_lista, monkeypatch):
    _montar(a08_lista, monkeypatch)
    cena = _cena(a08_lista, _estado({VERMELHO: 0}))
    ids = [lug["id"] for lug in cena["lugares"]]
    assert ids == [_id(a) for a in ADAPTADORES_DA_TELA]

    nova = [ids[2], ids[0], ids[1]]
    a08_lista.adaptador_reordenar(None, {"valor": " ".join(nova)}, None)

    assert ordem_dos_adaptadores(carregar_maquina()) == [
        _id(ADAPTADORES_DA_TELA[i]).lower() for i in (2, 0, 1)]
    depois = _cena(a08_lista, _estado({VERMELHO: 0}))
    assert [lug["id"] for lug in depois["lugares"]] == nova
    with pytest.raises(ValueError):
        a08_lista.adaptador_reordenar(None, {"valor": "AABBCC0000FF"}, None)


def test_a_ordem_de_antes_vale_ate_o_usuario_arrastar_de_novo(a08_lista, monkeypatch):
    gui_prefs.set_pref("adaptadores", [LUGARES_DA_TELA[1], LUGARES_DA_TELA[2]])
    _montar(a08_lista, monkeypatch)
    cena = _cena(a08_lista, _estado({VERMELHO: 0}))
    assert [lug["id"] for lug in cena["lugares"]] == [
        _id(ADAPTADORES_DA_TELA[i]) for i in (1, 2, 0)]
    assert ordem_dos_adaptadores(carregar_maquina()) == []

    nova = [_id(ADAPTADORES_DA_TELA[i]) for i in (0, 1, 2)]
    a08_lista.adaptador_reordenar(None, {"valor": " ".join(nova)}, None)
    assert ordem_dos_adaptadores(carregar_maquina()) == [n.lower() for n in nova]
    assert gui_prefs.a_ordem_dos_adaptadores_de_antes() == []
    assert "adaptadores" not in gui_prefs.load_gui_prefs()


def test_a_caixa_unica_nao_tem_seta_e_as_varias_se_arrastam(a08_lista, monkeypatch):
    for quantos in (1, 2, 3):
        _montar(a08_lista, monkeypatch, adaptadores=quantos)
        cena = _cena(a08_lista, _estado({VERMELHO: 0, AZUL: 0}))
        for lug in cena["lugares"]:
            cartao = a08_lista.html_do_lugar(lug, cena)
            assert ('class="abre-lugar"' in cartao) is (quantos > 1)
            assert ('<div class="lugar-topo" draggable="true"' in cartao) is (quantos > 1)


@pytest.mark.parametrize("quantos", [1, 2, 3, 4])
@pytest.mark.parametrize("adaptadores", [2, 3])
def test_o_conectar_nasce_no_adaptador_de_menos_controles(
    a08_lista, monkeypatch, quantos, adaptadores
):
    _montar(a08_lista, monkeypatch, adaptadores=adaptadores)
    for cheio in range(adaptadores):
        cena = _cena(a08_lista, _estado({c: cheio for c in QUATRO[:quantos]}))
        assert cena["destino_do_conectar"] != _id(ADAPTADORES_DA_TELA[cheio])


def test_com_a_janela_aberta_o_chip_e_o_da_janela_e_o_outro_recusa(a08_lista, monkeypatch):
    _montar(a08_lista, monkeypatch)
    centro = ADAPTADORES_DA_TELA[2]
    lidos = tuple(
        AdaptadorDoBluez(f"/org/bluez/hci{i}", f"hci{i}", ADAPTADORES_DA_TELA[i].upper(),
                         lugar=LUGARES_DA_TELA[i], varrendo=(i == 2))
        for i in range(3))
    monkeypatch.setattr(em_fundo, "ler_o_bluez", lambda: (lidos, ()))
    janela = {"aparelho": "", "destino": centro, "estado": "esperando", "passo": "gesto",
              "motivo": "", "origens": [], "e_controle": True, "quando": time.time()}
    busca = {"adaptador": centro, "desde": time.time(), "ate": time.time() + 120.0}
    cena = _cena(a08_lista, _estado({VERMELHO: 1, AZUL: 1},
                              central={"movimentos": [janela], "proposta": None,
                                       "busca": busca}))
    assert cena["destino_do_conectar"] == _id(centro)
    assert cena["aberto"] == _id(centro)
    ponte = _PonteDaCentralOcupada()
    with pytest.raises(RuntimeError):
        a08_lista.escolher_adaptador(None, {"alvo": _id(ADAPTADORES_DA_TELA[0])}, ponte)
    assert ponte.pedidos == [{"destino": _id(ADAPTADORES_DA_TELA[0])}]
    with pytest.raises(RuntimeError):
        a08_lista.escolher_adaptador(None, {"alvo": _id(centro)}, ponte)
    assert ponte.pedidos[1:] == [{"destino": _id(centro)}]
    assert a08_lista._ABERTO.get("escolhido") is None


@pytest.mark.parametrize("depois", ["tentar-de-novo", "saiu"])
def test_a_escolha_velha_nao_leva_o_aparelho_da_busca_de_agora(a08_lista, monkeypatch, depois):
    _montar(a08_lista, monkeypatch)
    velho, novo = (_id(ADAPTADORES_DA_TELA[i]) for i in (0, 1))
    pedidos: list[dict[str, Any]] = []
    ponte = SimpleNamespace(resultado=lambda metodo, **params: pedidos.append(params) or {
        "status": "ok", "busca": {"adaptador": params["destino"]}})
    _cena(a08_lista, _estado({}))
    a08_lista.escolher_adaptador(None, {"alvo": velho}, ponte)
    lugares = a08_lista._CENA_NA_TELA["lugares"]
    if depois == "saiu":
        lugares = [lug for lug in lugares if lug["id"] != velho]
    else:
        a08_lista.tentar_de_novo(None, {"alvo": novo}, ponte)
    a08_lista._CENA_NA_TELA["lugares"] = [
        {**lug, "conectando": lug["id"] == novo} for lug in lugares]
    a08_lista.parear_aparelho(None, {"alvo": "AA:BB:CC:00:00:07"}, ponte)
    assert pedidos[-1] == {"aparelho": "AA:BB:CC:00:00:07", "destino": novo}


class _PonteDaCentralOcupada:
    def __init__(self):
        self.pedidos: list[dict[str, Any]] = []

    def resultado(self, metodo, timeout=None, **params: Any):
        assert metodo == "radio.mover"
        self.pedidos.append(dict(params))
        return {"status": "ocupado", "movimento": {"estado": "nao_chegou", "motivo": "ocupado"}}


@pytest.mark.parametrize("destino", [0, 1, 2])
def test_a_caixa_de_quem_espera_o_gesto_abre_sozinha(a08_lista, monkeypatch, destino):
    _montar(a08_lista, monkeypatch)
    alvo = ADAPTADORES_DA_TELA[destino]
    mover = {"aparelho": VERMELHO, "destino": alvo, "estado": "esperando", "passo": "gesto",
             "motivo": "", "origens": [ADAPTADORES_DA_TELA[(destino + 1) % 3]],
             "e_controle": True, "quando": time.time()}
    cena = _cena(a08_lista, _estado({AZUL: 0}, central={"movimentos": [mover], "proposta": None}))
    assert cena["aberto"] == _id(alvo)
    cartao = a08_lista.html_do_lugar(next(lug for lug in cena["lugares"] if lug["id"] == _id(alvo)), cena)
    assert ("aberto" in cartao.split('"', 2)[1]
            and '<span class="segure">Segure PS + Create</span>' in cartao)
    assert _cena(a08_lista, _estado({AZUL: 0}))["aberto"] is None


TECLADO_LE = "aa:bb:cc:00:00:7d"


OUTRO_CONTROLE = "aa:bb:cc:00:00:8b"


@pytest.mark.parametrize("controles", [1, 4])
def test_o_teclado_de_baixo_consumo_se_move_como_teclado(mesa_lista, relogio, controles):
    mundo, dono, central = mesa_lista(controles)
    mundo.pareado(SALA, TECLADO_LE, classe=None, icone="input-keyboard", hid=True)
    dono._fotografar()
    assert mundo.onde_esta(rm.uniq(TECLADO_LE)) == SALA
    relogio.agendar(2.0, lambda: mundo.segurar_ps_create(TECLADO_LE))

    feito = central.mover(TECLADO_LE, QUARTO)

    assert feito.e_controle is False
    assert (feito.estado, feito.destino) == (cr.CHEGOU, QUARTO)
    assert feito.publicar()["icone"] == "input-keyboard"
    assert mundo.lapides == [(SALA, TECLADO_LE)]
    for outro in QUATRO[:controles]:
        assert mundo.onde_esta(rm.uniq(outro)) == SALA


@pytest.mark.parametrize("modalias", [
    "bluetooth:v2DC8p6002d0100",
    "bluetooth:v054Cp09CCd0100",
])
@pytest.mark.parametrize("caminho", ["mover", "conectar"])
def test_o_controle_que_o_daemon_nao_le_chega_pelo_hid_phys(mesa_lista, relogio, modalias, caminho):
    mundo, dono, central = mesa_lista(2)
    if caminho == "mover":
        mundo.pareado(SALA, OUTRO_CONTROLE, modalias=modalias)
        dono._fotografar()
        mundo.desligar(OUTRO_CONTROLE)
        relogio.agendar(2.0, lambda: mundo.segurar_ps_create(OUTRO_CONTROLE))
        feito = central.mover(OUTRO_CONTROLE, QUARTO)
    else:
        mundo.fisicos[OUTRO_CONTROLE] = rm.Fisico(OUTRO_CONTROLE, rm.CLASSE_DE_CONTROLE,
                                                  modalias=modalias)
        rm.o_usuario_pareia(relogio, mundo, central, OUTRO_CONTROLE)
        feito = central.conectar(QUARTO)

    assert mundo.hz(rm.uniq(OUTRO_CONTROLE)) is None
    assert (feito.estado, feito.aparelho, feito.destino) == (cr.CHEGOU, OUTRO_CONTROLE, QUARTO)
    assert feito.e_controle is True
    assert not central.em_curso


def test_o_dualsense_sem_movimento_medido_continua_esperando(mesa_lista, relogio):
    mundo, _dono, central = mesa_lista(2)
    central._movimento = lambda _u: None
    relogio.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))

    feito = central.mover(VERMELHO, QUARTO)

    assert mundo.onde_esta(rm.uniq(VERMELHO)) == QUARTO
    assert (feito.estado, feito.motivo) == (cr.ESPERANDO, cr.MOTIVO_SEM_CONFIRMACAO)


@pytest.mark.parametrize("dito", [{"icone": "input-keyboard"}, {"aparencia": 0x3C1}])
def test_o_teclado_de_baixo_consumo_esperando_tem_o_desenho_do_teclado(
        a08_lista, monkeypatch, dito):
    _montar(a08_lista, monkeypatch)
    central = {"movimentos": [_esperando(TECLADO_LE, 2, e_controle=False, classe=None,
                                         modalias="", nome="", **dito)],
               "proposta": None}
    cena = _cena(a08_lista, _estado({VERMELHO: 0}, central=central))
    linha = _linha(a08_lista, cena, TECLADO_LE)
    assert "#rd-teclado" in linha and "#rd-ds" not in linha
    assert "PS + Create" not in linha
    assert "ponha o teclado para parear" in linha
    central["movimentos"][0].update(estado=cr.NAO_CHEGOU, passo="fim", motivo=cr.MOTIVO_FALHOU)
    (falha,) = [a for a in _cena(a08_lista, _estado({VERMELHO: 0}, central=central))["aparelhos"]
                if a.get("nao_conectou")]
    assert falha["tipo"] == "teclado"


PAGINA_aprovado = onde.PUBLICADO / "08-conexoes.html"


def _a_08():
    if not PAGINA_aprovado.exists():
        pytest.skip("a 08 não foi gerada")


VISTA = (1212, 809)

_nas_vistas = pytest.mark.parametrize("vista", [VISTA, (950, 809)], ids=["1212", "950"])


PASSAR = r"""(function(x, y, alvo){
  var velho = window.__sob || null;
  var novo = alvo || document.elementFromPoint(x, y);
  var o = {bubbles: true, cancelable: true, clientX: x, clientY: y, view: window};
  if(velho && velho !== novo && document.contains(velho))
    velho.dispatchEvent(new MouseEvent('mouseout', Object.assign({}, o, {relatedTarget: novo})));
  if(novo && velho !== novo)
    novo.dispatchEvent(new MouseEvent('mouseover', Object.assign({}, o, {relatedTarget: velho})));
  window.__sob = novo;
  return novo;
})"""


ESTADO = r"""(function(){
  var p = document.querySelector('.radio .pistas'), base = p.getBoundingClientRect();
  var formas = Array.prototype.map.call(p.querySelectorAll('svg.ar-liga polygon'), function(f){
    return f.getAttribute('points').split(' ').map(function(xy){ return xy.split(',').map(Number); });
  });
  return JSON.stringify({foco: p.hasAttribute('data-foco'), formas: formas,
    baloes: p.querySelectorAll('.ar-balao').length, w: base.width, h: base.height});
})()"""


ABRIR = "(function(){ document.getElementById('cx8-3').checked = true; return 'aberta'; })()"


GESTAO = "(function(){ document.getElementById('cx8-2').checked = true; return 'aberta'; })()"


COM_DONO = ("Array.prototype.filter.call(document.querySelectorAll('.radio .ar-linha[data-tira]'),"
            " function(x){ return x.getBoundingClientRect().width > 0"
            " && Object.keys(JSON.parse(x.dataset.tira)).some(function(k){"
            " return document.querySelector('.radio .ar-linha[data-id=\"' + k + '\"]'); }); })")


POUSAR = ("(function(){"
          f" var l = {COM_DONO}[0];"
          " var b = l.getBoundingClientRect();"
          f" ({PASSAR})(b.left + b.width / 2, b.top + b.height / 2, null);"
          f" return {ESTADO}; }})()")


REPINTAR = ("(function(){ var p = document.querySelector('.radio .pistas');"
            " p.innerHTML = p.innerHTML.replace(/<svg class=\"ar-liga\"[\\s\\S]*?<\\/svg>/g, '')"
            ".replace(/<span class=\"ar-balao\"[^>]*>[^<]*<\\/span>/g, '');"
            " window.__sob = null; return 'repintou'; })()")


NO_VAO = ("(function(){"
          f" var ls = {COM_DONO};"
          " var a = ls[0].getBoundingClientRect();"
          f" ({PASSAR})(a.left + a.width / 2, a.top + a.height / 2, null);"
          " var b = ls.filter(function(x){ return x.getBoundingClientRect().top > a.bottom + 1; })[0]"
          ".getBoundingClientRect();"
          f" ({PASSAR})(a.left + a.width / 2, (a.bottom + b.top) / 2, null);"
          f" return {ESTADO}; }})()")


DIAGNOSTICO = r"""(function(){
  return JSON.stringify(Array.prototype.map.call(
    document.querySelectorAll('.gc-item:not(.off) .gc-diag'), function(b){
      var palavra = b.querySelector('span');
      return {texto: palavra && getComputedStyle(palavra).display !== 'none' ? palavra.textContent.trim() : '',
              cabe: b.clientWidth > 0 && b.scrollWidth <= b.clientWidth};
    }));
})()"""


SEM_MOUSE = (f"(function(){{ {ABRIR}; ({PASSAR})(2, 2, document.body);"
             r""" var fora = document.querySelector('.radio .ar-do.outros');
  var palavras = [], it = document.createTreeWalker(fora, NodeFilter.SHOW_TEXT);
  while(it.nextNode()){
    var n = it.currentNode, pai = n.parentElement, b = pai.getBoundingClientRect();
    if(n.textContent.trim() && b.width > 0 && b.height > 0 && !pai.closest('.descobrir'))
      palavras.push(n.textContent.trim());
  }
  var vistos = function(sel){ return Array.prototype.filter.call(document.querySelectorAll(sel),
    function(e){ var r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; }).length; };
  return JSON.stringify({palavras: palavras, detalhes: vistos('.radio .onda-detalhe'),
    baloes: vistos('.radio .pistas .ar-balao'),
    fontes: fora.querySelectorAll('.ar-linha .onda[data-fonte]').length,
    vista: fora.getBoundingClientRect().height}); })()""")


SOB_A_FONTE = r"""(function(){
  var f = document.querySelector('.radio .ar-do.outros .onda[data-fonte]');
  f.click();
  return JSON.stringify(Array.prototype.filter.call(document.querySelectorAll('.radio .onda-detalhe'),
    function(e){ var r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; })
    .map(function(e){ return e.closest('.onda').dataset.fonte === f.dataset.fonte; }));
})()"""


NA_ABA = "document.querySelector('.rd-aba[data-aba=\"%s\"]').click(); 1"
SALA_aprovado = r"""(function(){
  return JSON.stringify(Array.prototype.map.call(document.querySelectorAll('.radio .sala > .lugar'),
    function(l){ var r = l.getBoundingClientRect();
      return {aberto: l.classList.contains('aberto'), topo: r.top, fundo: r.bottom, esq: r.left,
              largura: r.width,
              grupo: !!document.querySelector('.radio .ar-grupo[data-grupo="' + l.dataset.id + '"]')}; }));
})()"""


SETA = ("(function(){ var s = document.querySelectorAll('.radio .sala > .lugar .abre-lugar');"
        " var lidos = []; [1, 0, 0].forEach(function(i){ s[i].click();"
        f" lidos.push(JSON.parse({SALA_aprovado})); }}); return JSON.stringify(lidos); }})()")


SECOES = r"""(function(){
  return JSON.stringify(['cx8-2', 'cx8-3'].map(function(id){
    var i = document.getElementById(id), c = i.closest('.quadro').querySelector(':scope > .quadro-corpo');
    return {tipo: i.type, aberta: i.checked, altura: c.getBoundingClientRect().height};
  }));
})()"""


SETAS = ("(function(){ var passos = [];"
         " ['cx8-2', 'cx8-3'].forEach(function(id){"
         " var seta = document.querySelector('label.quadro-titulo[for=\"' + id + '\"]');"
         f" seta.click(); passos.push(JSON.parse({SECOES}));"
         f" seta.click(); passos.push(JSON.parse({SECOES})); }});"
         " return JSON.stringify(passos); })()")


@pytest.fixture(scope="module")
def lido():
    _a_08()
    respostas = _no_webkit(PAGINA_aprovado, VISTA, [SECOES, ABRIR, POUSAR, ESTADO, REPINTAR, ESTADO, NO_VAO,
                                         GESTAO, DIAGNOSTICO, SEM_MOUSE, SOB_A_FONTE, NA_ABA % "adaptadores", SALA_aprovado,
                                         SETA, SETAS])
    del respostas[11]
    return [json.loads(r) if str(r).startswith("[") else r for r in [*respostas[1:], respostas[0]]]


def test_os_culpados_voltam_depois_que_o_servico_repinta_as_faixas(lido):
    antes, depois = lido[2], lido[4]
    assert antes["baloes"] and antes["formas"]
    assert depois["baloes"] == antes["baloes"]
    assert len(depois["formas"]) == len(antes["formas"])


def test_o_vao_entre_duas_linhas_nao_apaga_o_realce(lido):
    assert lido[5]["foco"] and lido[5]["baloes"]


def test_o_trapezio_sai_de_quem_se_ve_e_nunca_do_canto(lido):
    estado = lido[1]
    assert estado["formas"]
    for forma in estado["formas"]:
        (x0, y0), (x1, _y1) = forma[0], forma[1]
        assert x1 > x0
        assert 0 <= x0 <= estado["w"] and 0 <= y0 <= estado["h"]


def test_o_diagnostico_mostra_a_palavra_e_cabe_no_cartao(lido):
    botoes = lido[7]
    assert botoes
    for b in botoes:
        assert b["texto"] == "Diagnóstico" and b["cabe"]


def test_sem_o_ponteiro_nenhuma_palavra_das_fontes_de_fora_aparece(lido):
    sem = lido[8]
    assert sem["fontes"] and sem["vista"] > 0
    assert sem["palavras"] == [] and sem["detalhes"] == 0 and sem["baloes"] == 0


def test_sob_o_ponteiro_aparece_so_o_detalhe_da_fonte_apontada(lido):
    assert lido[9] == [True]


def test_os_fechados_nascem_lado_a_lado_e_o_aberto_embaixo_na_largura_toda(lido):
    sala = lido[10]
    fechados, (aberto,) = ([c for c in sala if c["aberto"] == x] for x in (False, True))
    assert len(fechados) == 2 and all(c["grupo"] for c in sala)
    um, outro = fechados
    assert um["topo"] == outro["topo"] and outro["esq"] >= um["esq"] + um["largura"] > um["esq"]
    assert aberto["topo"] >= um["fundo"] and aberto["esq"] == um["esq"]
    assert aberto["largura"] == pytest.approx(outro["esq"] + outro["largura"] - um["esq"], abs=1)


def test_a_seta_abre_so_a_propria_caixa_e_fecha_as_outras(lido):
    segunda, primeira, nenhuma = ([c["aberto"] for c in sala] for sala in lido[11])
    n = len(segunda)
    assert segunda == [False, True] + [False] * (n - 2)
    assert primeira == [True] + [False] * (n - 1)
    assert nenhuma == [False] * n


AVISO = r"""(function(){
  var l = document.querySelector('.letreiro'), t = l.querySelector('.lt-trilho');
  var c = l.getBoundingClientRect(), p = t.querySelector('.cartao-dica').getBoundingClientRect();
  return JSON.stringify({caixa: c.width, esq: p.left - c.left, dir: p.right - c.left});
})()"""


@_nas_vistas
def test_a_faixa_sem_a_animacao_mostra_o_primeiro_aviso(vista):
    _a_08()
    parar = "document.getAnimations().forEach(a => a.cancel()); return "
    for x in _no_webkit(PAGINA_aprovado, vista, [
            "(function(){" + parar + AVISO + "})()",
            "(function(){ document.querySelectorAll('.cartao-dica + *').forEach(c => c.remove());" + parar + AVISO + "})()"]):
        assert 0 <= x["esq"] < 30 and x["dir"] <= x["caixa"]


LER_O_LETREIRO = r"""(function(){
  var l = document.querySelector('.letreiro'), t = l.querySelector('.lt-trilho'), c = l.getBoundingClientRect();
  var onde = {}, a_vista = [], foco = document.activeElement.closest('.cartao-dica');
  t.querySelectorAll('.cartao-dica').forEach(function(k){
    var r = k.getBoundingClientRect(), id = k.getAttribute('data-dica-id');
    onde[id] = [r.left - c.left, r.right - c.left];
    if(getComputedStyle(k).opacity !== '0') a_vista.push(id);
  });
  var e = window.__ponto && document.elementFromPoint(window.__ponto[0], window.__ponto[1]);
  var k = e && e.closest('.cartao-dica');
  var voo = t.getAnimations().filter(function(a){ return a.id === 'lt-volta'; })[0];
  return JSON.stringify({t: document.timeline.currentTime, voo: voo ? voo.currentTime : null, x: t.getBoundingClientRect().left - l.getBoundingClientRect().left,
    transform: getComputedStyle(t).transform, camada: getComputedStyle(t).willChange, caixa: c.width, onde: onde,
    a_vista: a_vista, foco: foco && foco.getAttribute('data-dica-id'), botao: !!(e && e.closest('button,a')),
    sob: k && k.getAttribute('data-dica-id'), calmo: matchMedia('(prefers-reduced-motion:reduce)').matches,
    andam: l.getAnimations({subtree: true}).filter(function(a){
      return a.playState === "running" && a.effect.target.matches(".letreiro,.lt-trilho,.cartao-dica"); }).length});
})()"""

ACABAR_A_VOLTA = """(function(){ document.querySelector('.lt-trilho').getAnimations().forEach(function(a){
  a.currentTime = a.effect.getComputedTiming().duration - 60; }); return ''; })()"""

PINTAR = r"""(function(mexer){
  var campo = document.querySelector('[data-campo="dicas"]'), molde = document.createElement('template');
  molde.innerHTML = window.__avisos = window.__avisos || campo.innerHTML;
  mexer(Array.prototype.slice.call(molde.content.querySelectorAll('.cartao-dica')));
  window.__hef.pintar({mesa: {dicas: molde.innerHTML}});
  return '';
})(function(cs){ %s })"""

PONTO = r"""(function(lugar){
  var l = document.querySelector('.letreiro'), c = l.getBoundingClientRect(), y = c.top + c.height / 2;
  var faixa = Math.max(48, c.width * .15), de = {esquerda: 8, direita: c.width - faixa + 8, meio: faixa + 20}[lugar];
  var ate = {esquerda: faixa, direita: c.width, meio: c.width - faixa}[lugar] - 8;
  var livre = -1, x = 0, botoes = Array.prototype.slice.call(l.querySelectorAll('button,a'));
  for(var q = c.left + de; q < c.left + ate; q += 3){
    var perto = Math.min.apply(null, botoes.map(function(b){
      var r = b.getBoundingClientRect(), d = lugar === 'direita' ? q - r.right : r.left - q;
      return r.left - 4 < q && q < r.right + 4 ? -1 : d < 0 ? 9999 : d; }));
    if(perto > livre){ livre = perto; x = q; }
  }
  window.__ponto = [x, y];
  return JSON.stringify(window.__ponto);
})('%s')"""


def _no_letreiro(vista, passos, reduzido=False):
    exigir_gi_real("abre a aba 8 num WebKit e passa o mouse de verdade sobre o letreiro")
    _a_08()
    import gi

    for nome, versao in (("Gtk", "3.0"), ("Gdk", "3.0"), ("WebKit2", "4.1")):
        gi.require_version(nome, versao)
    from gi.repository import Gdk, GLib, Gtk, WebKit2

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica — o WebKit não abre")
    from hefesto_dualsense4unix.interface import hefesto_vivo

    ajuste, laco = Gtk.Settings.get_default(), GLib.MainLoop()
    animava = ajuste.get_property("gtk-enable-animations")
    ajuste.set_property("gtk-enable-animations", not reduzido)
    view, janela = WebKit2.WebView(), Gtk.OffscreenWindow()
    janela.set_default_size(*vista)
    view.set_size_request(*vista)
    janela.add(view)
    janela.show_all()

    def esperar(ms):
        GLib.timeout_add(ms, laco.quit)
        laco.run()

    def js(codigo):
        veio = []

        def respondeu(v, res, _u=None):
            veio.append(v.evaluate_javascript_finish(res).to_string())
            laco.quit()

        view.evaluate_javascript(codigo, -1, None, None, None, respondeu, None)
        laco.run()
        return veio[0]

    def clicar():
        lugar = json.loads(js("JSON.stringify(window.__ponto)"))
        js("document.addEventListener('click', e => { e.preventDefault();"
           " window.__clicado = e.target.closest('button,a'); }, {capture: true, once: true}); ''")
        mouse(*lugar, Gdk.EventType.BUTTON_PRESS, Gdk.EventType.BUTTON_RELEASE)
        esperar(80)
        return js("String(window.__clicado && window.__clicado.closest('.cartao-dica').getAttribute('data-dica-id'))")

    def mouse(x, y, *tipos):
        for tipo in tipos or (Gdk.EventType.ENTER_NOTIFY, Gdk.EventType.MOTION_NOTIFY):
            ev = Gdk.Event.new(tipo)
            apertou = tipo in (Gdk.EventType.BUTTON_PRESS, Gdk.EventType.BUTTON_RELEASE)
            campo = ev.motion if tipo == Gdk.EventType.MOTION_NOTIFY else ev.button if apertou else ev.crossing
            if apertou:
                campo.button = 1
            campo.window, campo.send_event, campo.time = view.get_window(), 1, Gdk.CURRENT_TIME
            campo.x, campo.y, campo.x_root, campo.y_root = x, y, x, y
            ev.set_device(Gdk.Display.get_default().get_default_seat().get_pointer())
            view.event(ev)

    def ler():
        return json.loads(js(LER_O_LETREIRO))

    def ate(andam):
        antes = ler()
        for _ in range(400):
            esperar(25)
            lido = ler()
            if lido["andam"] == andam and (andam or (lido["x"] == antes["x"] and lido["t"] > antes["t"])):
                return lido
            antes = lido
        raise AssertionError(f"o letreiro não {'andou' if andam else 'parou'} em 10 s")

    carga = view.connect("load-changed", lambda _v, e: laco.quit() if e == WebKit2.LoadEvent.FINISHED else None)
    guarda = GLib.timeout_add(120_000, laco.quit)
    view.load_uri(PAGINA_aprovado.as_uri())
    laco.run()
    view.disconnect(carga)
    try:
        js(hefesto_vivo.BOOTSTRAP)
        esperar(500)
        assert ler()["calmo"] == reduzido
        passos(SimpleNamespace(js=js, esperar=esperar, ler=ler, ate=ate, mouse=mouse, clicar=clicar,
                               acabar=lambda: (js(ACABAR_A_VOLTA), ate(0), esperar(150), ler())[-1],
                               pintar=lambda mexer="": js(PINTAR % mexer),
                               pousar=lambda lugar: (mouse(*json.loads(js(PONTO % lugar))), esperar(80)),
                               sair=lambda: (mouse(-2.0, 4.0, Gdk.EventType.LEAVE_NOTIFY), esperar(80))))
    finally:
        GLib.source_remove(guarda)
        janela.destroy()
        ajuste.set_property("gtk-enable-animations", animava)


AMOSTRAR = r"""(function(){
  var t = document.querySelector('.lt-trilho'), antes = null;
  window.__passos = [];
  clearInterval(window.__amostra);
  window.__amostra = setInterval(function(){
    var agora = [document.timeline.currentTime, t.getBoundingClientRect().left];
    var px = antes && agora[1] - antes[1], ms = antes && agora[0] - antes[0];
    if(ms > 0 && Math.abs(px) < 400) window.__passos.push(px / ms * 1000);
    if(!antes || ms) antes = agora;
  }, 8);
  return '';
})()"""
DEPRESSA_NA_PONTA = (aba08._aba_conexoes.PIXELS_POR_SEGUNDO_DO_LETREIRO
                     * aba08._aba_conexoes.VEZES_MAIS_DEPRESSA_NA_PONTA)


def _px_por_s(antes, depois, quem):
    return (depois["onde"][quem][0] - antes["onde"][quem][0]) / (depois["t"] - antes["t"]) * 1000


JANELAS_DO_LETREIRO = pytest.mark.parametrize("vista", [VISTA, (606, 404)], ids=["1212", "606"])


@JANELAS_DO_LETREIRO
def test_o_letreiro_da_uma_volta_para_e_so_o_texto_novo_ou_a_vista_o_faz_andar(vista):
    def passos(p):
        for quantos in (1, 4):
            p.pintar(f"cs.slice({quantos}).forEach(function(c){{ c.remove(); }});")
            antes = p.ate(1)
            p.esperar(400)
            depois = p.ler()
            primeiro = next(iter(antes["onde"]))
            assert len(antes["onde"]) == quantos and antes["andam"] == depois["andam"] == 1
            assert _px_por_s(antes, depois, primeiro) == pytest.approx(-aba08._aba_conexoes.PIXELS_POR_SEGUNDO_DO_LETREIRO, rel=.35)
            assert antes["x"] == pytest.approx(-antes["voo"] * .07, abs=14)
            parado = p.acabar()
            p.esperar(200)
            for lido in (parado, p.ler()):
                assert lido["andam"] == 0 and lido["camada"] == "auto" and lido["transform"] == "none"
                assert 0 <= lido["onde"][primeiro][0] - aba08.FOLGA_DO_LETREIRO_PX <= 1
            igual = f"cs.slice({quantos}).forEach(function(c){{ c.remove(); }}); cs[0].querySelector('h4').append(' ');"
            p.pintar(igual)
            assert p.ler()["andam"] == 0
            p.pintar(igual + "cs[0].querySelector('h4').append('há 3 min');")
            assert p.ler()["andam"] == 0
        for some, volta, voos in (("checked = false", "checked = true", 0), ("closest('.quadro').style.display = 'none'",
                                                                            "closest('.quadro').style.display = ''", 1)):
            for passo in (some, volta):
                p.js(f"document.getElementById('cx8-2').{passo}; ''")
                p.esperar(500)
            assert p.ler()["andam"] == voos

    _no_letreiro(vista, passos)


def test_a_repintura_e_a_largura_nao_tiram_os_avisos_do_lugar_no_meio_da_volta():
    def passos(p):
        p.pintar()
        p.js("document.querySelector('.lt-trilho').getAnimations()[0].currentTime = 4000; ''")
        antes = p.ler()
        p.pintar("cs[0].querySelector('h4').append(' ');")
        depois = p.ler()
        assert antes["x"] < -275 and depois["andam"] == 1
        assert depois["x"] == pytest.approx(antes["x"] - (depois["t"] - antes["t"]) * .07, abs=14)
        for era, medida in (("engasgou 742\u00d7", "engasgou 1013\u00d7"), ("1 tecla presa", "3 teclas presas"),
                            ("-61 dBm", "-7 dBm")):
            p.pintar(f"cs[0].querySelector('h4').append('{era}');")
            p.js("document.querySelector('.lt-trilho').getAnimations()[0].currentTime = 4000; ''")
            p.pintar(f"cs[0].querySelector('h4').append('{medida}');")
            agora = p.ler()
            assert agora["andam"] == 1 and agora["x"] < -200, medida
        p.pousar("meio")
        parado = p.ate(0)
        for largura in (50, 100, 70):
            p.js(f"document.querySelector('.dicas').style.width = '{largura}%'; ''")
            p.esperar(150)
            lido = p.ler()
            assert lido["caixa"] != parado["caixa"] or largura == 100
            assert lido["x"] == pytest.approx(parado["x"], abs=1)

    _no_letreiro(VISTA, passos)


@JANELAS_DO_LETREIRO
@pytest.mark.parametrize("quantos", [1, 4])
def test_o_mouse_que_sai_deixa_o_letreiro_voltar_ao_comeco(vista, quantos):
    def passos(p):
        p.pintar(f"cs.slice({quantos}).forEach(function(c){{ c.remove(); }});")
        primeiro = next(iter(p.ler()["onde"]))
        for lugar in ("esquerda", "direita", "meio"):
            p.pousar(lugar)
            p.esperar(300)
            p.sair()
            antes = p.ate(1)
            p.esperar(200)
            depois = p.ler()
            assert depois["andam"] == 1
            if depois["x"] < antes["x"]:
                assert _px_por_s(antes, depois, primeiro) == pytest.approx(
                    -aba08._aba_conexoes.PIXELS_POR_SEGUNDO_DO_LETREIRO, rel=.35)
            p.esperar(300)
            parado = p.acabar()
            assert parado["andam"] == 0 and parado["transform"] == "none"
            assert 0 <= parado["onde"][primeiro][0] - aba08.FOLGA_DO_LETREIRO_PX <= 1
            p.pintar(f"cs.slice({quantos}).forEach(function(c){{ c.remove(); }}); cs[0].querySelector('h4 .t').append('{lugar}');")

    _no_letreiro(vista, passos)


def test_o_ponteiro_que_pousa_no_primeiro_instante_da_volta_nao_a_perde():
    def passos(p):
        p.pintar()
        p.acabar()
        p.js(PINTAR % "cs[0].querySelector('h4 .t').append('novo');" + ";" + PONTO % "meio" + """;
          Promise.resolve().then(function(){ document.dispatchEvent(new PointerEvent('pointermove',
            {clientX: __ponto[0], clientY: __ponto[1]})); }); ''""")
        assert p.ate(0)["transform"] == "none"
        p.js("document.dispatchEvent(new PointerEvent('pointerout')); ''")
        assert p.ate(1)["voo"] is not None

    _no_letreiro(VISTA, passos)


@JANELAS_DO_LETREIRO
def test_o_ponteiro_nas_pontas_acelera_o_letreiro_e_no_meio_ele_para(vista):
    def passos(p):
        p.pintar()
        p.acabar()
        for lugar, sentido in (("direita", 1), ("esquerda", -1)):
            p.pousar("meio")
            p.ate(0)
            p.js(AMOSTRAR)
            p.pousar(lugar)
            p.esperar(300)
            passos_dele = json.loads(p.js("JSON.stringify(window.__passos)"))
            andou = [x for x in passos_dele if x]
            assert len(andou) > 3 and all(x * sentido > 0 for x in andou)
            assert statistics.median(andou) * sentido == pytest.approx(DEPRESSA_NA_PONTA, rel=.2)
            p.sair()
            p.ate(1)
        solto = p.acabar()
        for vez in range(40):
            p.mouse(*json.loads(p.js(f"window.__ponto = [__ponto[0] + {(-1) ** vez}, __ponto[1]]; JSON.stringify(__ponto)")))
            p.esperar(8)
        assert solto["x"] - p.ler()["x"] > 40 or p.ler()["botao"]
        no_botao = p.ate(0)
        assert no_botao["botao"] and no_botao["sob"]
        assert p.clicar() == p.ler()["sob"] == no_botao["sob"]
        p.pintar("cs[1].querySelector('h4 .t').append(' de novo, mais perto');")
        p.esperar(300)
        lido = p.ler()
        assert lido["botao"] and not lido["andam"] and lido["sob"] == no_botao["sob"]
        assert lido["onde"][lido["sob"]] == pytest.approx(no_botao["onde"][lido["sob"]], abs=1)
        p.sair()
        p.ate(1)
        p.pousar("meio")
        meio = p.ate(0)
        p.esperar(300)
        assert meio["andam"] == p.ler()["andam"] == 0 and p.ler()["x"] == meio["x"]

    _no_letreiro(vista, passos)


FOCAR = "document.querySelectorAll('.cartao-dica .cd-botao')[%d].focus(); ''"


@JANELAS_DO_LETREIRO
def test_o_foco_traz_o_aviso_inteiro_e_o_letreiro_fica_com_ele(vista):
    def passos(p):
        p.pintar()
        p.acabar()
        for i, sentido in ((0, 0), (1, -1), (2, -1), (1, 1), (0, 1)):
            antes = p.ler()
            p.js(FOCAR % i)
            depois = p.ate(0)
            esq, dir_ = depois["onde"][depois["foco"]]
            botao = json.loads(p.js("""(function(){ var l = document.querySelector('.letreiro').getBoundingClientRect(),
              r = document.activeElement.getBoundingClientRect(); return JSON.stringify([r.left - l.left, r.right - l.left]); })()"""))
            assert botao[0] >= 0 and botao[1] <= depois["caixa"]
            if dir_ - esq + 2 * aba08.FOLGA_DO_LETREIRO_PX < depois["caixa"]:
                assert esq >= 0 and dir_ <= depois["caixa"]
                assert (depois["x"] - antes["x"]) * sentido >= 0
        p.js(FOCAR % 2)
        p.esperar(80)
        p.js("document.activeElement.blur(); ''")
        p.esperar(80)
        assert p.acabar()["transform"] == "none"

    _no_letreiro(vista, passos)


def test_no_movimento_reduzido_cada_aviso_tem_uma_vez_e_as_pontas_trocam_sem_deslize():
    def passos(p):
        p.js("""(function(){ var velho = window.__devagar = window.setTimeout;
          window.setTimeout = function(f, ms){ return velho(f, ms >= 1000 ? ms / 20 : ms); }; })(); ''""")
        p.pintar("cs[0].querySelector('h4 .t').append(' de novo');")
        vistos, lidos = [], []
        for _ in range(120):
            lidos.append(p.ler())
            vistos += [v for v in lidos[-1]["a_vista"] if vistos[-1:] != [v]]
            p.esperar(30)
        ids = list(lidos[0]["onde"])
        assert vistos == [*ids, ids[0]]
        p.js("window.setTimeout = window.__devagar; ''")
        for lugar, seguinte in (("esquerda", 1), ("direita", -1)):
            p.pousar("meio")
            antes = p.ler()
            p.pousar(lugar)
            lidos.append(p.ler())
            p.sair()
            vez = ids.index(antes["a_vista"][0])
            assert lidos[-1]["a_vista"] == [ids[(vez + seguinte) % len(ids)]]
        for i in (1, 2, 1):
            p.js(FOCAR % i)
            lidos.append(p.ler())
            assert lidos[-1]["a_vista"] == [ids[i]] == [lidos[-1]["foco"]]
        p.pousar("meio")
        p.pintar("cs[0].before(cs[3]);")
        lidos.append(p.ler())
        assert lidos[-1]["a_vista"] == [ids[1]]
        assert {(x["transform"], x["andam"], len(x["a_vista"])) for x in lidos} == {("none", 0, 1)}

    _no_letreiro(VISTA, passos, reduzido=True)


def test_as_duas_secoes_nascem_abertas(lido):
    nasceu = lido[-1]
    assert [s["tipo"] for s in nasceu] == ["checkbox", "checkbox"]
    assert all(s["aberta"] and s["altura"] > 0 for s in nasceu)


def test_cada_seta_fecha_e_reabre_so_a_propria_secao(lido):
    gestao_fechou, gestao_abriu, radio_fechou, radio_abriu = lido[12]
    assert [s["aberta"] for s in gestao_fechou] == [False, True]
    assert [s["aberta"] for s in radio_fechou] == [True, False]
    for aberta in (gestao_abriu, radio_abriu):
        assert all(s["aberta"] and s["altura"] > 0 for s in aberta)


SEM_PONTE = "nada tocando neste controle agora"


def _o_controle_da_tarde(ponte, sem_ponte=SEM_PONTE):
    return {"id": "aa:bb:cc:00:00:c1", "tipo": "controle", "lugar": "L1", "nome": "Azul",
            "rotulo": "Player 1", "cor": "#7eb8d4", "mic": True, "ponte": ponte,
            "haptica_no_ar": ponte is not None, "pede_ponte": True, "sem_ponte": sem_ponte,
            "alem": False, "esperando": False, "fixo": False, "luz": True, "hz_mov": 250.0,
            "hz_voz": 100.0, "sinal": -40}


def _a_cena_da_tarde(ponte, sem_ponte=SEM_PONTE):
    return {"lugares": [{"id": "L1", "nome": "Esquerda"}],
            "aparelhos": [_o_controle_da_tarde(ponte, sem_ponte)], "evitados": [],
            "canais_medidos": {"L1": True}, "vizinhos": [], "wifi": [], "portas": [],
            "procurando": cx.PROCURAR_DESLIGADO}


def test_o_controle_sem_ponte_ocupa_a_vaga_a_espera_e_diz_por_que():
    cena = _a_cena_da_tarde(None)
    lugar = cx.html_do_lugar(cena["lugares"][0], cena)
    assert re.search(r'<i class="aguarda" style="--p:#7eb8d4">', lugar)
    assert "jogo" not in cx.fala_da_lotacao(cena["lugares"][0], cena)
    assert re.search(r'class="coluna som off aguarda"[^>]*data-dica="[^"]*Nada tocando neste controle agora', lugar)
    assert "ar-ponte" not in cx.html_dos_canais(cena)


FRASE_DO_CABECALHO = re.compile(
    r"Leva \d+ com som e vibração|Quem pesa aqui|à espera do jogo|Entrada \d|Dentro da máquina"
    r"|porta-do-lugar|class=\"leva|onda-detalhe")


def _topos(html):
    return re.findall(r'<div class="lugar-topo".*?(?=<div class="aparelhos")', html, re.S)


def test_o_cabecalho_do_adaptador_fica_sem_texto_nem_detalhe():
    desenho = aba08.CENA_DO_RADIO
    assert any(lug.get("entrada") for lug in desenho["lugares"])
    assert desenho.get("storm")
    cenas = (_a_cena_da_tarde(None), desenho)
    topos = [t for c in cenas for t in _topos(cx.html_da_sala(c))]
    assert len(topos) == sum(len(c["lugares"]) for c in cenas)
    for topo in topos:
        assert not FRASE_DO_CABECALHO.search(topo)
        assert 'class="lugar-nome' in topo and 'class="lotacao' in topo
    for lug in desenho["lugares"]:
        assert "jogo" not in cx.fala_da_lotacao(lug, desenho)
    if not PAGINA_aprovado.exists():
        pytest.skip("a página 08 não foi gerada")
    pagina = _texto(PAGINA_aprovado)
    assert _topos(pagina)
    for topo in _topos(pagina):
        assert not FRASE_DO_CABECALHO.search(topo)
    assert ".leva" not in pagina and "porta-do-lugar" not in pagina


def test_o_porque_da_ponte_sai_escapado_no_titulo_da_coluna_e_do_mapa():
    cena = _a_cena_da_tarde(None, '"><img src=x onerror=alert(1)>')
    lugar = cx.html_do_lugar(cena["lugares"][0], cena)
    mapa = cx.html_dos_canais(cena)
    assert "<img" not in lugar and "<img" not in mapa
    assert lugar.count("&quot;&gt;&lt;img src=x onerror=alert(1)&gt;") == 2


def test_a_ponte_que_espera_o_ar_do_adaptador_nao_diz_nada_na_coluna():
    cena = _a_cena_da_tarde(None, "")
    cena["aparelhos"][0]["sem_ar"] = True
    lugar = cx.html_do_lugar(cena["lugares"][0], cena)
    for coluna, rotulo in (("som", "Som"), ("vibra", "Vibração")):
        achado = re.search(rf'class="coluna {coluna} off aguarda"[^>]*data-dica="([^"]*)"', lugar)
        assert achado
        assert achado.group(1) == rotulo
    assert "Nada tocando" not in lugar and "já tem" not in lugar
    assert "pergunta-molde" not in cx.html_da_sala(cena)


def test_com_a_ponte_de_pe_as_colunas_acendem_e_o_mapa_do_ar_fica_sem_icones():
    cena = _a_cena_da_tarde("som")
    lugar = cx.html_do_lugar(cena["lugares"][0], cena)
    assert "ar-ponte" not in cx.html_dos_canais(cena)
    assert '<i class="aguarda"' not in lugar and 'class="coluna som"' in lugar


def test_a_vaga_parada_diz_zero_e_nada_tocando_e_a_de_pe_mostra_os_quadros_por_segundo():
    motivo = AltoFalanteSubsystem._motivo_da_ponte_ociosa("aa:bb:cc:00:00:c1", object(), False)
    assert motivo == SEM_PONTE and "jogo" not in motivo
    assert cx.por_que_sem_ponte({}) == "Nada tocando neste controle agora"
    parada = _a_cena_da_tarde(None, motivo)
    campos = cx.campos_da_secao(parada)
    assert (campos["hz-som"], campos["hz-vibra"]) == (["0 Hz"], ["0 Hz"])
    lugar = cx.html_do_lugar(parada["lugares"][0], parada, com_hz=True)
    for coluna in ("som", "vibra"):
        assert re.search(rf'class="coluna {coluna} off aguarda"[^>]*'
                         rf'data-dica="[^"]*: Nada tocando neste controle agora"[^>]*>.*?'
                         rf'<span class="hz"[^>]*>0 Hz</span>', lugar)
    de_pe = _a_cena_da_tarde("som")
    de_pe["aparelhos"][0].update(hz_ponte=77.6, ponte_cedendo=False)
    campos = cx.campos_da_secao(de_pe)
    assert (campos["hz-som"], campos["hz-vibra"]) == (["78 Hz"], ["78 Hz"])


def test_nenhuma_regra_do_radio_pinta_de_vermelho():
    vermelhas = [r for r in re.findall(r"\.radio[^{}]*\{[^{}]*\}", aba08.CSS_DA_SECAO_DO_RADIO)
                 if "var(--red)" in r]
    assert vermelhas == []


APLICAR = r"""(function(campos){
  Object.keys(campos).forEach(function(k){
    document.querySelectorAll('[data-campo="' + k + '"]').forEach(function(e, i){
      var alvo = e.getAttribute('data-hef-alvo'), v = Array.isArray(campos[k]) ? campos[k][i] : campos[k];
      if(v === undefined) return;
      if(alvo === null) e.textContent = v;
      else if(alvo === 'html') e.innerHTML = v;
      else if(alvo === 'atributo') e.setAttribute(e.getAttribute('data-hef-atributo'), v);
      else if(alvo === 'classe'){
        var quando = e.getAttribute('data-hef-quando');
        e.classList.toggle(e.getAttribute('data-hef-classe'), quando === null ? !!v : v === quando);
      }
    });
  });
})"""


SEIS_DE_PERTO = (("Relógio da sala", "pulseira"), ("Balança", "balanca"), ("Lâmpada", "luz"),
                 ("Notebook", "computador"), ("Medidor", "saude"), ("Sem nome", "outro"))


O_PAINEL_COM_A_LISTA = r"""(function(){
  document.getElementById('rd-b-conectar').click();
  var p = document.getElementById('rd-painel'), m = document.querySelector('.miolo');
  var lista = p.querySelector('.achados');
  var procurar = p.querySelector('.procura .cadeado'), segure = p.querySelector('.procura .espera');
  var meio = function(e){ var r = e.getBoundingClientRect(); return r.top + r.height / 2; };
  var antes = lista.scrollTop; lista.scrollTop = 10000;
  return JSON.stringify({lista_pede: lista.scrollHeight, lista_tem: lista.clientHeight,
    rolou: lista.scrollTop > antes, rola: getComputedStyle(lista).overflowY,
    achados: lista.querySelectorAll('.achado').length,
    painel_pede: p.scrollHeight, painel_tem: p.clientHeight,
    cabe: p.getBoundingClientRect().bottom <= m.getBoundingClientRect().bottom + 1,
    lado_a_lado: !!procurar && !!segure && Math.abs(meio(procurar) - meio(segure)) < 4
      && segure.getBoundingClientRect().left > procurar.getBoundingClientRect().right,
    no_cabecalho: p.querySelectorAll('.painel-cab .cadeado').length});
})()"""


def cena_procurando_com_seis(adaptadores):
    base = aba08.CENA_CRUA_DO_RADIO
    lugares = [{**base["lugares"][0], "id": f"L{i + 1}", "lugar": f"L{i + 1}"} for i in range(adaptadores)]
    lugares[0]["conectando"] = True
    perto = [{"id": f"aa:bb:cc:00:01:{i:02x}", "adaptador": "L1", "nome": nome, "tipo": "outro",
              "desenho": desenho, "forca": -50 - 5 * i, "conhecido": False}
             for i, (nome, desenho) in enumerate(SEIS_DE_PERTO)]
    return {**base, "lugares": lugares, "aparelhos": [], "proposta": None, "enlaces": {},
            "evitados": [], "canais_medidos": {lug["id"]: True for lug in lugares}, "perto": perto,
            "procurando": cx.PROCURAR_LIGADO, "aberto": "L1", "destino_do_conectar": "L1"}


@_nas_vistas
@pytest.mark.parametrize("adaptadores", [1, 2, 3])
def test_com_o_conectar_aberto_so_a_lista_rola_e_o_procurar_fica_ao_lado_do_segure(adaptadores, vista):
    _a_08()
    campos = {k: v for k, v in cx.campos_da_secao(cena_procurando_com_seis(adaptadores)).items()
              if isinstance(v, (str, list))}
    passo = f"(function(){{ ({APLICAR})({json.dumps(campos)}); return {O_PAINEL_COM_A_LISTA}; }})()"
    lido = _no_webkit(PAGINA_aprovado, vista, [passo])[0]
    assert lido["achados"] == 6 and lido["rola"] == "auto"
    assert lido["lista_pede"] > lido["lista_tem"] and lido["rolou"]
    assert lido["painel_pede"] <= lido["painel_tem"] + 1 and lido["cabe"]
    assert lido["lado_a_lado"] and lido["no_cabecalho"] == 0


OS_QUATRO_BOTOES = r"""(function(){
  document.getElementById('rd-b-conectar').click();
  var p = document.getElementById('rd-painel'), caixa = p.querySelector('.conectar').getBoundingClientRect();
  var bs = Array.prototype.slice.call(p.querySelectorAll('.escolha-lugar .op, .procura .cadeado, .procura .espera'));
  return JSON.stringify(bs.map(function(b){ var r = b.getBoundingClientRect();
    return {texto: b.textContent.trim(), topo: r.top, meio: r.top + r.height / 2, esquerda: r.left,
            direita: r.right, dentro: r.left >= caixa.left - 0.5 && r.right <= caixa.right + 0.5,
            inteiro: b.scrollWidth <= b.clientWidth + 1}; }));
})()"""


@_nas_vistas
def test_os_quatro_botoes_do_procurar_cabem_numa_linha_so(vista):
    _a_08()
    campos = {k: v for k, v in cx.campos_da_secao(cena_procurando_com_seis(2)).items()
              if isinstance(v, (str, list))}
    passo = f"(function(){{ ({APLICAR})({json.dumps(campos)}); return {OS_QUATRO_BOTOES}; }})()"
    lido = _no_webkit(PAGINA_aprovado, vista, [passo])[0]
    botoes = json.loads(lido)
    assert len(botoes) == 4
    assert max(b["meio"] for b in botoes) - min(b["meio"] for b in botoes) < 4
    assert all(b["dentro"] and b["inteiro"] for b in botoes)
    assert [b["esquerda"] for b in botoes] == sorted(b["esquerda"] for b in botoes)


def _a_linha_do_wifi(mhz, largura):
    cena = cena_procurando_com_seis(1)
    cena["wifi"] = [{"no": "", "mhz": mhz, "largura": largura, "chave": "pci:0000:03:00.0"}]
    canais = cx.html_dos_canais(cena)
    pedacos = [p for p in canais.split('<div class="ar-linha"') if p.startswith(' data-id="wifi-pci-0000-03-00-0"')]
    assert len(pedacos) == 1
    return pedacos[0]


def test_na_rede_de_5_ghz_a_linha_do_wifi_pinta_a_rede_na_faixa_dela():
    linha = _a_linha_do_wifi(5180, 80)
    faixa = linha.split('<div class="ar-faixa')[1].split("</div>")[0]
    assert faixa.startswith(' banda" data-banda="5 GHz"')
    canais = re.findall(r'<i( class="b")?(?: data-dica-do-canal="([^"]*)")?></i>', faixa)
    dicas = {n: dica for n, (_pintado, dica) in enumerate(canais) if dica}
    assert [n for n, (pintado, _dica) in enumerate(canais) if pintado] == [*range(2, 10)] and len(canais) == cx.CANAIS_DO_BT
    assert dicas == {0: "{mhz} MHz", 2: "5 GHz · canal 36 · {mhz} MHz", 10: "{mhz} MHz"} and 'data-mhz="5150,10,1"' in faixa
    assert f'<p class="od-banda">{cx.fala_fora_do_2_4("5 GHz")}</p>' in linha


def test_na_rede_de_2_4_ghz_a_linha_do_wifi_pinta_so_a_rede_no_ar_do_controle():
    linha = _a_linha_do_wifi(2437, 20)
    faixa = linha.split('<div class="ar-faixa')[1].split("</div>")[0]
    assert 'data-banda' not in faixa and "od-banda" not in linha
    assert len(re.findall(r'<i class="b"', faixa)) == 21


def test_a_linha_do_wifi_nao_pinta_rede_vizinha():
    assert "vizinhas" not in {f.name for f in dataclasses.fields(faixa_do_wifi.RedeSemFio)}
    cena = cena_procurando_com_seis(1)
    cena["wifi"] = [{"no": "", "mhz": 5180, "largura": 80, "chave": "pci:0000:03:00.0",
                     "vizinhas": [{"mhz": 2412, "largura": 20}]}]
    linha = cx.html_dos_canais(cena)
    assert '<i class="v"' not in linha and "vizinha" not in linha


def test_os_radios_de_fora_tem_secao_propria_e_cada_bloco_o_trilho_da_cor_do_grupo():
    cena = {**aba08.CENA_CRUA_DO_RADIO}
    cena["wifi"] = [{"no": "", "mhz": 5180, "largura": 80, "chave": "pci:0000:03:00.0"}]
    canais = cx.html_dos_canais(cena)
    blocos = re.findall(r'<div class="(ar-grupo|ar-do)([^"]*)"', canais)
    assert blocos[-2:] == [("ar-grupo", f" cor-{cx.COR_DAS_OUTRAS_CONEXOES}"),
                           ("ar-do", f" outros cor-{cx.COR_DAS_OUTRAS_CONEXOES}")]
    assert f"<b>{cx.OUTRAS_CONEXOES}</b>" in canais.split('class="ar-do outros')[0].rsplit("ar-grupo", 1)[1]
    assert all(" cor-" in classe for tipo, classe in blocos if tipo == "ar-do")
    assert len({classe for tipo, classe in blocos if tipo == "ar-do"}) == len([b for b in blocos if b[0] == "ar-do"])
    assert cx.COR_DAS_OUTRAS_CONEXOES not in (*cx.CORES_DOS_ADAPTADORES, cx.COR_DO_QUINTO_EM_DIANTE)
    css = re.sub(r"\s+", "", aba08.CSS_DA_SECAO_DO_RADIO)
    assert ".radio.ar-do{border-left:2pxsolidvar(--cor-do-grupo" in css
    assert "dashed" not in css.split(".radio.ar-grupo{")[1].split("}")[0]


def _o_diario_com_quedas(instantes):
    nasceu = "usb 1-6: New USB device found, idVendor=2357, idProduct=012d, bcdDevice= 2.10"
    linhas = [f"[    1.000000] nucleo kernel: {nasceu}"]
    for t in instantes:
        linhas.append(f"[{t:12.6f}] nucleo kernel: usb 1-6: USB disconnect, device number 5")
        linhas.append(f"[{t + 2:12.6f}] nucleo kernel: {nasceu}")
    return "\n".join(linhas)


def test_o_wifi_caindo_olha_as_ultimas_24_horas_e_diz_a_ultima():
    hora, chave = 3600.0, "usb:2357:012d"
    agora = 40 * hora
    de_ontem = [hora + 70.0 * i for i in range(24)]
    assert queda_do_wifi.quedas_do_diario(_o_diario_com_quedas(de_ontem), agora) == {}
    de_hoje = [agora - 5 * hora, agora - 3 * hora, agora - hora]
    contadas = queda_do_wifi.quedas_do_diario(_o_diario_com_quedas(de_ontem + de_hoje), agora)[chave]
    assert (contadas.n, contadas.ultima_min) == (3, 60)
    cena = cena_procurando_com_seis(1)
    cena["wifi"] = cx._o_wifi_com_as_quedas(
        [{"no": "", "mhz": 5180, "largura": 80, "chave": chave}], {chave: contadas})
    dica, = cx._a_dica_do_wifi(cena)
    assert dica.titulo == "Wi-Fi caindo" and dica.nivel == dicas_da_conexao.AJUSTE
    assert dica.detalhe.startswith("caiu 3") and dica.detalhe.endswith("em 24 h · última há 1 h")
    ha_pouco = queda_do_wifi.quedas_do_diario(_o_diario_com_quedas([agora - 1500.0]), agora)[chave]
    assert queda_do_wifi.em_palavras(ha_pouco).endswith("em 24 h · última há 25 min")
    assert queda_do_wifi.nivel(ha_pouco) == "apertada"


O_AGORA_DA_EXTENSAO = [("Modo imersão", {"conexoes": [], "aparelhos": [
    {"id": "jogador-1", "nome": "Starlight Blue · BT", "ligado": True},
    {"id": "jogador-2", "nome": "Nova Pink · USB", "ligado": False},
    {"id": "aparelho-1", "nome": "Lâmpada de mentira", "ligado": True}]})]


def test_o_controle_da_extensao_sai_da_faixa_e_vira_o_selo_da_haptica_no_cartao():
    faixa = cx.html_do_agora_das_extensoes(O_AGORA_DA_EXTENSAO)
    assert "Starlight Blue" not in faixa and "Nova Pink" not in faixa
    assert "Lâmpada de mentira" in faixa
    hapticas = cx.hapticas_por_jogador(O_AGORA_DA_EXTENSAO)
    assert hapticas == {1: True, 2: False}
    c, eu = {"transport": "bt", "battery_pct": 80}, {"jogador": 1}
    selos = {n: cx.selos_do_cartao(c, eu, {}, None, haptica=hapticas.get(n)) for n in (1, 2, 3)}
    assert re.search(r'<span class="gc-selo on"[^>]*data-dica="Háptica: ligada"><svg[^>]*>'
                     r'<use href="#rd-vibra"/>', selos[1])
    assert "Háptica" not in selos[2]
    assert "Háptica" not in selos[3]
    assert re.search(r'data-dica="Pelo [^"]+"', selos[1])


def test_a_haptica_ligada_no_produto_acende_o_selo_de_cada_controle_em_todo_transporte():
    eu = {"jogador": 3}
    for via in ("usb", "bt"):
        ligada = {"transport": via, "battery_pct": 80, "haptica_pct": 100, "haptica_alcanca": True}
        assert re.search(r'<span class="gc-selo on"[^>]*data-dica="Háptica: ligada"><svg[^>]*>'
                         r'<use href="#rd-vibra"/>', cx.selos_do_cartao(ligada, eu, {}, None))
        for apagada in ({**ligada, "haptica_pct": 0}, {**ligada, "haptica_alcanca": False},
                        {"transport": via, "battery_pct": 80}):
            assert "Háptica" not in cx.selos_do_cartao(apagada, eu, {}, None)


ALTURA_MINIMA_DO_CONECTAR_PX = 300


O_CONECTAR_ABERTO = r"""(function(){
  var corpo = document.querySelector('#rd-secao > .quadro-corpo'), painel = document.getElementById('rd-painel');
  Array.prototype.forEach.call(corpo.children, function(f){
    if (!f.contains(painel)) { f.style.display = 'none'; }
  });
  var antes = corpo.getBoundingClientRect().height;
  painel.setAttribute('data-tipo', 'conectar'); painel.classList.add('aberto');
  return JSON.stringify({antes: antes, depois: corpo.getBoundingClientRect().height,
    rola: document.documentElement.scrollHeight > window.innerHeight + 1});
})()"""


def test_o_painel_conectar_tem_altura_minima_mesmo_com_a_sala_vazia():
    _a_08()
    medida = _no_webkit(PAGINA_aprovado, VISTA, [O_CONECTAR_ABERTO])[0]
    assert medida["antes"] < ALTURA_MINIMA_DO_CONECTAR_PX
    assert medida["depois"] >= ALTURA_MINIMA_DO_CONECTAR_PX - 0.5
    assert not medida["rola"]


A_BATERIA_NO_CARTAO = r"""(function(selos){
  var itens = Array.prototype.slice.call(document.querySelectorAll('.gc-item:not(.off)'));
  return JSON.stringify(itens.map(function(it){
    var antes = it.getBoundingClientRect().height;
    it.querySelector('.gc-nome').innerHTML = selos;
    var caixa = it.getBoundingClientRect(), borda = parseFloat(getComputedStyle(it).paddingRight) || 0;
    var todos = Array.prototype.slice.call(it.querySelectorAll('.gc-selo'));
    var pct = it.querySelector('.gc-pct'), dono = pct && pct.parentElement;
    var r = pct && pct.getBoundingClientRect(), rd = dono && dono.getBoundingClientRect();
    var ultimo = todos[todos.length - 1].getBoundingClientRect();
    var meio = function(x){ var q = x.getBoundingClientRect(); return (q.top + q.bottom) / 2; };
    return {selos: todos.length, ao_lado_do_numero: Math.abs(meio(it.querySelector('.gc-num'))
              - meio(it.querySelector('.gc-nome'))) < 4, linhas: new Set(todos.map(function(x){
              return Math.round(x.getBoundingClientRect().top); })).size,
            cabe: ultimo.right <= caixa.right - borda + 0.5
              && ultimo.right <= it.querySelector('.gc-nome').getBoundingClientRect().right + 0.5,
            texto: pct ? pct.textContent : '', visivel: !!r && r.width > 0 && r.height > 0,
            inteiro: !!r && r.left >= rd.left - 0.5 && r.right <= rd.right + 0.5,
            cor: pct ? getComputedStyle(pct).color : '',
            cor_do_icone: dono ? getComputedStyle(dono.querySelector('.gi')).color : '',
            altura: [antes, caixa.height]};
  }));
})"""


def test_o_selo_da_bateria_mostra_o_numero_da_mesma_fonte_e_sem_leitura_so_o_icone():
    eu = {"jogador": 1}
    for via in ("usb", "bt"):
        lido = cx.selos_do_cartao({"transport": via, "battery_pct": 65}, eu, {}, None)
        assert re.search(r'<span class="gc-selo on com-numero"[^>]*data-dica="Bateria: 65%"><svg'
                         r'.*?</svg><span class="gc-pct">65%</span></span>', lido)
        sem = cx.selos_do_cartao({"transport": via, "battery_pct": None}, eu, {}, None)
        assert 'gc-pct' not in sem and cx.TRAVESSAO_DA_LINHA not in sem
        assert 'class="gc-selo" role="img" aria-label="Bateria: sem leitura"' in sem
    for c in aba08.MESA:
        if c.get("conectado", True):
            bat = aba08.DA_CONTROLES[c["pref"]]["bat"]
            assert f'<span class="gc-pct">{bat}%</span>' in aba08._selos_da_cena(c)


def test_o_desenho_da_bateria_enche_na_proporcao_do_valor_e_avisa_quando_esta_baixa():
    eu = {"jogador": 1}
    larguras = {}
    for carga in (15, 19, 20, 65, 100):
        lido = cx.selos_do_cartao({"transport": "bt", "battery_pct": carga}, eu, {}, None)
        selo = re.search(r'<span class="(gc-selo[^"]*)"[^>]*data-dica="Bateria: [^"]*">(.*?)</svg>', lido)
        assert selo
        miolo = re.search(r'<rect class="gc-carga"[^>]* width="([\d.]+)"', selo.group(2))
        assert miolo
        larguras[carga] = float(miolo.group(1))
        assert (" baixa" in selo.group(1)) == (carga < cx.BATERIA_BAIXA)
    for carga, largura in larguras.items():
        assert abs(largura - cx.MIOLO_DA_BATERIA * carga / 100) < 0.06
    assert larguras[15] < larguras[65] < larguras[100]
    sem = cx.selos_do_cartao({"transport": "bt", "battery_pct": None}, eu, {}, None)
    assert "gc-carga" not in sem and " baixa" not in sem
    visto = re.search(r'data-dica="Visto como: [^"]*">(.*?)</svg>', sem).group(1)
    assert '<rect x="3" y="4.5" width="18" height="12"' in visto


@_nas_vistas
def test_o_numero_da_bateria_cabe_no_cartao_numa_linha_so_com_a_cor_do_icone(vista):
    _a_08()
    pior = cx.selos_do_cartao({"transport": "bt", "battery_pct": 100}, {"jogador": 1}, {}, None,
                               haptica=True)
    lido = _no_webkit(PAGINA_aprovado, vista, [f"({A_BATERIA_NO_CARTAO})({json.dumps(pior)})"])[0]
    cartoes = json.loads(lido)
    assert cartoes
    for c in cartoes:
        assert c["selos"] == 6 and c["linhas"] == 1 and c["cabe"] and c["ao_lado_do_numero"]
        assert c["texto"] == "100%" and c["visivel"] and c["inteiro"]
        assert c["cor"] == c["cor_do_icone"]
        assert abs(c["altura"][0] - c["altura"][1]) < 0.5


A_LEGENDA_NA_FILA = r"""(function(){
  var linha = document.querySelector('.radio .pistas .ar-linha[data-legenda="controle"]');
  linha.dispatchEvent(new MouseEvent('mouseover', {bubbles: true}));
  var fila = document.querySelector('#rd-secao > .quadro-topo .direita');
  var chip = document.querySelector('.radio .ar-legenda button.a-vista');
  var eq = document.getElementById('rd-b-equilibrar'), cx = document.getElementById('rd-b-conectar');
  var caixa = function(e){ var r = e.getBoundingClientRect();
    return {x: r.left, d: r.right, y: r.top, l: r.width, a: r.height}; };
  var antes = chip ? chip.getAttribute('aria-pressed') : null;
  if(chip) chip.click();
  return JSON.stringify({na_fila: !!chip && fila.contains(chip), chip: chip && caixa(chip),
    eq: caixa(eq), cx: caixa(cx), linhas_da_legenda: document.querySelectorAll('.espectro-cab').length,
    antes: antes, depois: chip && chip.getAttribute('aria-pressed')});
})()"""


@_nas_vistas
def test_a_legenda_do_mapa_fica_a_esquerda_do_equilibrar_do_tamanho_dele(vista):
    _a_08()
    lido = _no_webkit(PAGINA_aprovado, vista, [A_LEGENDA_NA_FILA])[0]
    assert lido["na_fila"] and lido["linhas_da_legenda"] == 0
    chip, eq, cx = lido["chip"], lido["eq"], lido["cx"]
    assert chip["d"] <= eq["x"] and abs(chip["y"] - eq["y"]) < 1
    assert abs(chip["a"] - eq["a"]) < 1 and abs(chip["l"] - eq["l"]) < 1 and abs(eq["l"] - cx["l"]) < 1
    assert (lido["antes"], lido["depois"]) == ("false", "true")


NO_PISO = r"""(function(){ var r = {};
  document.querySelectorAll('#rd-b-equilibrar, #rd-b-conectar').forEach(function(b){ var g = document.createRange();
    g.selectNodeContents(b); r[b.id] = [b.offsetWidth]; b.style.fontSize = '18px'; b.firstElementChild.style.width = '30px';
    r[b.id].push(g.getBoundingClientRect().width < b.clientWidth); }); return JSON.stringify(r); })()"""


def test_a_letra_no_piso_cabe_no_equilibrar_e_no_conectar():
    _a_08()
    assert list(_no_webkit(PAGINA_aprovado, VISTA, [NO_PISO])[0].values()) == [[106, True]] * 2


O_LETREIRO = r"""(function(){
  var l = document.querySelector('.dicas .letreiro'), d = l.closest('.dicas');
  var r = l.getBoundingClientRect(), botoes = l.querySelectorAll('.cd-botao');
  var dentro = Array.prototype.every.call(botoes, function(b){
    var q = b.getBoundingClientRect(); return q.top >= r.top && q.bottom <= r.bottom; });
  return JSON.stringify({altura: r.height, vao: parseFloat(getComputedStyle(d).marginBottom),
    botoes: botoes.length, dentro: dentro, borda: getComputedStyle(l).borderTopColor});
})()"""


@_nas_vistas
def test_o_letreiro_do_pedido_e_baixo_e_os_botoes_cabem_nele(vista):
    _a_08()
    lido = _no_webkit(PAGINA_aprovado, vista, [O_LETREIRO])[0]
    assert lido["botoes"] >= 1 and lido["dentro"]
    assert lido["altura"] <= 32 and lido["vao"] <= 8


A_LISTA_ABERTA = r"""(function(){
  var m = document.querySelector('.miolo'), l = document.querySelector('.radio .sala .lugar.aberto > .aparelhos');
  var linha = l.querySelector('.linha'), r = l.getBoundingClientRect(), q = linha.getBoundingClientRect();
  return JSON.stringify({miolo_pede: m.scrollHeight, miolo_tem: m.clientHeight,
    lista_pede: l.scrollHeight, lista_tem: l.clientHeight, barra: l.offsetWidth - l.clientWidth,
    linhas: l.querySelectorAll('.linha').length, letreiro: !!document.querySelector('.dicas .letreiro'),
    primeira_inteira: q.top >= r.top - 1 && q.bottom <= r.bottom + 1});
})()"""


def cena_com_quatro_no_aberto():
    base = aba08.CENA_CRUA_DO_RADIO
    molde = next(a for a in base["aparelhos"] if a["id"] == "P1")
    lugares = [{**base["lugares"][0], "id": f"L{i + 1}", "lugar": f"L{i + 1}", "varrendo": False,
                "nao_conectou": False, "conectando": False} for i in range(2)]
    controles = [{**molde, "id": f"aa:bb:cc:00:02:{i:02x}", "lugar": "L2", "nome": f"Controle {i}",
                  "rotulo": f"Player {i + 1}", "ponte": None, "esperando": False}
                 for i in range(4)]
    return {**base, "lugares": lugares, "aparelhos": controles, "proposta": None, "enlaces": {},
            "evitados": [], "canais_medidos": {"L1": True, "L2": True}, "perto": [],
            "vizinhos": [], "wifi": [], "portas": [],
            "aberto": None, "destino_da_central": "L1", "destino_do_conectar": "L1"}


O_CORPO_VAZIO = r"""(function(){
  var l = document.querySelector('.lugar.aberto > .aparelhos'), r = l.getBoundingClientRect();
  var b = l.querySelector('.lampada'), q = b.getBoundingClientRect(); b.click();
  return JSON.stringify({cortado: l.scrollHeight - l.clientHeight, vaza: l.scrollWidth - l.clientWidth,
    direita: r.right - q.right, balao: !!document.querySelector('.lugar.aberto .balao')});
})()"""


@_nas_vistas
def test_o_corpo_do_adaptador_vazio_nao_sai_cortado(vista):
    _a_08()
    cena = cena_com_quatro_no_aberto()
    cena["lugares"][0].update(junto="colado em outro rádio", usb3=True)
    cena.update(aberto="L1", proposta={"controle": cena["aparelhos"][0]["id"], "destino": "L1"})
    campos = {k: v for k, v in cx.campos_da_secao(cena).items() if isinstance(v, (str, list))}
    baixa = "document.querySelector('.miolo').style.cssText = 'flex:none;height:200px'"
    lido = _no_webkit(PAGINA_aprovado, vista, [
        f"{NA_ABA % 'adaptadores'}; ({APLICAR})({json.dumps(campos)}); {baixa}; dispatchEvent(new Event('resize')); 1", "1", O_CORPO_VAZIO])[-1]
    assert lido == {"cortado": 0, "vaza": 0, "direita": 16, "balao": True}


@pytest.mark.parametrize("teto, conta", [(1, "1 controle"), (2, "2 controles")])
def test_a_pergunta_do_adaptador_cheio_conta_os_controles_como_o_governador(teto, conta):
    cena = {**cena_com_quatro_no_aberto(), "teto_publicado": {"L1": teto, "L2": teto}}
    pedido = {"uniq": cena["aparelhos"][0]["id"], "lugar": "L2", "tipo": "som"}
    frase = f"{conta} com som ou vibração"
    assert quantos_com_som(teto) == frase
    com_vaga = cx._moldes_de_pergunta({**cena, "pedido": {**pedido, "vagas": ["L1"]}})
    sem_vaga = cx._moldes_de_pergunta({**cena, "pedido": {**pedido, "vagas": []}})
    assert f"já tem {frase}.<br>Mover" in com_vaga
    assert f"Todas as entradas já têm {frase}.<br>Ligar" in sem_vaga


def test_com_o_letreiro_e_o_adaptador_cheio_so_a_lista_dele_rola_e_o_miolo_cabe():
    _a_08()
    campos = {k: v for k, v in cx.campos_da_secao(cena_com_quatro_no_aberto()).items()
              if isinstance(v, (str, list))}
    passo = f"(function(){{ ({APLICAR})({json.dumps(campos)}); return 1; }})()"
    baixa, alta = (f"document.querySelector('.miolo').style.cssText = '{css}'; dispatchEvent(new Event('resize'))"
                   for css in ("flex:none;height:300px", ""))
    lido, menor, volta = _no_webkit(PAGINA_aprovado, VISTA, [
        f"{NA_ABA % 'adaptadores'}; {passo}", "1", A_LISTA_ABERTA, baixa, A_LISTA_ABERTA, alta, A_LISTA_ABERTA])[2::2]
    assert menor["lista_tem"] < lido["lista_tem"] and volta == lido
    assert lido["letreiro"] and lido["linhas"] == 4 and lido["barra"] == 0
    assert lido["miolo_pede"] <= lido["miolo_tem"] and lido["lista_pede"] <= lido["lista_tem"]
    assert menor["lista_pede"] > menor["lista_tem"] and menor["primeira_inteira"]
    assert 0 < menor["barra"] <= 8


def a_sala_de(adaptadores, aparelhos, fora):
    base = aba08.CENA_CRUA_DO_RADIO
    molde = next(a for a in base["aparelhos"] if a["id"] == "P1")
    lugares = [{**base["lugares"][0], "id": f"L{i}", "lugar": f"L{i}", "varrendo": False} for i in range(adaptadores)]
    controles = [{**molde, "id": f"aa:bb:cc:00:{i:02x}:{j:02x}", "lugar": f"L{i}", "rotulo": f"Player {j + 1}",
                  "esperando": False} for i in range(adaptadores) for j in range(aparelhos)]
    viz = [v for v in base["vizinhos"] if v["tipo"] != "wifi"]
    wifi = base["wifi"][:fora]
    vizinhos = [{**viz[i % len(viz)], "id": f"1a86:{i:04x}", "no": f"/sys/usb/v{i}"} for i in range(fora - len(wifi))]
    return {**base, "lugares": lugares, "aparelhos": controles, "proposta": None, "enlaces": {}, "evitados": [],
            "canais_medidos": {x["id"]: True for x in lugares}, "vizinhos": vizinhos, "wifi": wifi,
            "aberto": "L0", "destino_do_conectar": "L0"}


O_QUE_ROLA = r"""(function(){
  var m = document.querySelector('.miolo'), s = document.getElementById('rd-secao');
  var a_vista = function(x){ return !!document.querySelector(x).offsetParent; };
  return JSON.stringify({sobra: Array.prototype.filter.call(document.querySelectorAll('.miolo, .miolo *'), function(e){
      return !e.closest('.achados') && e.scrollHeight > e.clientHeight && e.offsetParent
        && /auto|scroll/.test(getComputedStyle(e).overflowY); }).map(function(e){ return e.className; }),
    dentro: s.getBoundingClientRect().bottom <= m.getBoundingClientRect().bottom,
    linhas: Array.prototype.filter.call(document.querySelectorAll('.pistas .ar-linha'), function(e){
      return e.offsetWidth > 0; }).length,
    paineis: [a_vista('#rd-mapa-do-ar'), a_vista('#rd-sala')], quantos: document.querySelector('.rd-quantos').textContent,
    abas: Array.prototype.map.call(document.querySelectorAll('.rd-aba'), function(b){
      return [b.getAttribute('aria-selected'), b.tabIndex]; }),
    letreiro: !!document.querySelector('#gc-secao > .quadro-topo .letreiro'), foco: document.activeElement.dataset.aba || ''});
})()"""
MAPA_NA_FRENTE = {"paineis": [True, False], "abas": [["true", 0], ["false", -1]]}
ADAPTADORES_NA_FRENTE = {"paineis": [False, True], "abas": [["false", -1], ["true", 0]]}


@pytest.fixture
def como_a_janela(monkeypatch):
    abrir = _tela._a_view_de

    def no_tamanho(tamanho):
        aberto = abrir(tamanho)
        aberto[0].set_zoom_level(tamanho_que_cabe(100, *tamanho) / 100)
        return aberto

    monkeypatch.setattr(_tela, "_a_view_de", no_tamanho)


@pytest.mark.parametrize("vista", [VISTA, (950, 700), (606, 404)], ids=["1212", "950", "606"])
def test_a_sala_inteira_cabe_nas_duas_abas_de_um_a_cinco_adaptadores(como_a_janela, vista):
    _a_08()
    salas = [(n, m, k) for n in (1, 3, 5) for m in (0, 2, 4) for k in (0, 4, 8)]
    passos = [O_QUE_ROLA, NA_ABA % "adaptadores", O_QUE_ROLA]
    for sala in salas:
        campos = {k: v for k, v in cx.campos_da_secao(a_sala_de(*sala)).items() if isinstance(v, (str, list))}
        passos += [f"document.getElementById('rd-fechar').click(); {NA_ABA % 'mapa'}; ({APLICAR})({json.dumps(campos)}); 1",
                   O_QUE_ROLA, NA_ABA % "adaptadores", O_QUE_ROLA,
                   "document.getElementById('rd-b-conectar').click(); 1", O_QUE_ROLA]
    lidos = _no_webkit(PAGINA_aprovado, vista, passos)
    for lido in (lidos[0], lidos[2], *lidos[4::2]):
        assert lido["sobra"] == [] and lido["dentro"] and lido["letreiro"], lido
    for i, (n, m, k) in enumerate(salas):
        assert lidos[4 + 6 * i]["linhas"] == n * m + k and lidos[4 + 6 * i]["quantos"] == str(n)


A_TRILHA_DA_FAIXA = r"""(function(){
  var c = document.querySelector('#descobrir-a-faixa .df-cx'), vis = function(e){ return e.getClientRects().length > 0; };
  document.head.insertAdjacentHTML('beforeend', '<style>.df-cx *{transition:none !important}</style>');
  return JSON.stringify(['receptor', 'wifi'].flatMap(function(de){ return ['tire', 'ponha', 'medindo-com'].map(function(passo){
    c.dataset.passo = passo; c.querySelector('.df-de').dataset.de = de;
    var q = Array.from(c.querySelectorAll('.df-gesto')).find(vis).getBoundingClientRect();
    return {passos: Array.from(c.querySelectorAll('.df-passo')).map(function(p){
        var t = document.createRange(); t.selectNodeContents(Array.from(p.querySelectorAll('span')).find(vis));
        return [Math.round(p.getBoundingClientRect().top), t.getBoundingClientRect().right <= p.getBoundingClientRect().right]; }),
      rola: Array.from(c.querySelectorAll('*')).filter(function(e){
        return vis(e) && /auto|scroll/.test(getComputedStyle(e).overflowY) && e.scrollHeight > e.clientHeight + 1; }).length,
      desenho: Array.from(c.querySelectorAll('.df-seta, .df-receptor, .df-chave')).filter(vis).map(function(e){
        return (e.getBoundingClientRect().left - q.left) / q.width; })};
  }); }));
})()"""


def test_os_passos_da_faixa_cabem_e_o_desenho_dela_fica_no_lugar_na_janela_pequena(como_a_janela):
    _a_08()
    padrao, media, pequena = (json.loads(_no_webkit(PAGINA_aprovado, vista, [A_TRILHA_DA_FAIXA])[0])
                              for vista in (VISTA, (880, 588), (606, 404)))
    assert len(padrao) == len(pequena) == 6
    for grande, do_meio, menor in zip(padrao, media, pequena, strict=True):
        for lido, por_linha in ((grande, [4]), (do_meio, [2, 2]), (menor, [2, 2])):
            topos = [topo for topo, _cabe in lido["passos"]]
            assert [topos.count(topo) for topo in sorted(set(topos))] == por_linha
            assert all(cabe for _topo, cabe in lido["passos"]) and lido["rola"] == 0
        assert grande["desenho"] and menor["desenho"] == pytest.approx(grande["desenho"], abs=0.01)


def test_as_abas_do_radio_trocam_pelo_clique_pela_seta_e_pelo_conectar_e_ficam_na_repintura():
    _a_08()
    campos = {k: v for k, v in cx.campos_da_secao(a_sala_de(2, 1, 1)).items() if isinstance(v, (str, list))}
    seta = ("document.querySelector('.rd-aba[aria-selected=\"true\"]').dispatchEvent("
            "new KeyboardEvent('keydown', {key: 'ArrowLeft', bubbles: true, cancelable: true})); 1")
    fecha = "document.getElementById('cx8-3').checked = false; 1"
    nasce, clique, repintada, tecla, dobrada, conectar = _no_webkit(PAGINA_aprovado, VISTA, [
        O_QUE_ROLA, NA_ABA % "adaptadores", O_QUE_ROLA, f"({APLICAR})({json.dumps(campos)}); 1", O_QUE_ROLA,
        seta, O_QUE_ROLA, f"{fecha}; {NA_ABA % 'mapa'}", O_QUE_ROLA,
        "document.getElementById('rd-b-conectar').click(); 1", O_QUE_ROLA])[0::2]
    for lido, espera in ((nasce, MAPA_NA_FRENTE), (clique, ADAPTADORES_NA_FRENTE), (repintada, ADAPTADORES_NA_FRENTE),
                         (tecla, {**MAPA_NA_FRENTE, "foco": "mapa"}), (dobrada, MAPA_NA_FRENTE),
                         (conectar, ADAPTADORES_NA_FRENTE)):
        assert {c: lido[c] for c in espera} == espera
    assert nasce["quantos"] == str(len(aba08.CENA_CRUA_DO_RADIO["lugares"])) and repintada["quantos"] == "2"


FOLGA_DA_FILA_PX = 2


TAMANHO_DO_SELO_PX = 20


A_FILA_NA_LARGURA = r"""(function(selos){
  var itens = Array.prototype.slice.call(document.querySelectorAll('.gc-item'));
  var antes = itens.map(function(it){ return it.getBoundingClientRect().height; });
  var teto = document.querySelector('.gc-item:not(.off) .ds-mini').getBoundingClientRect().height;
  return JSON.stringify(itens.map(function(it, i){
    it.classList.remove('off');
    it.querySelector('.gc-nome').innerHTML = selos;
    var caixa = it.getBoundingClientRect(), estilo = getComputedStyle(it);
    var borda = caixa.right - parseFloat(estilo.paddingRight) - parseFloat(estilo.borderRightWidth);
    var todos = Array.prototype.slice.call(it.querySelectorAll('.gc-selo'));
    var icones = todos.map(function(s){ return s.querySelector('.gi').getBoundingClientRect(); });
    var pct = it.querySelector('.gc-pct'), rp = pct && pct.getBoundingClientRect();
    var ib = pct && pct.parentElement.querySelector('.gi').getBoundingClientRect();
    return {selos: todos.length, num: it.querySelector('.gc-num').getBoundingClientRect().right,
      primeiro: todos[0].getBoundingClientRect().left, ultimo: todos[todos.length - 1].getBoundingClientRect().right,
      borda: borda, icone: Math.min.apply(null, icones.map(function(r){ return r.width; })),
      teto: teto,
      linhas: new Set(icones.map(function(r){ return Math.round(r.top); })).size,
      pct: pct ? parseFloat(getComputedStyle(pct).fontSize) : 0,
      pct_ao_lado: !!rp && rp.left >= ib.right && rp.right <= borda + 0.5,
      altura: [antes[i], caixa.height]};
  }));
})"""


@_nas_vistas
@pytest.mark.parametrize("haptica", [True, None], ids=["seis", "cinco"])
def test_os_icones_do_cartao_ocupam_a_largura_da_linha_sem_mudar_a_altura(vista, haptica):
    _a_08()
    for bateria in (100, None):
        selos = cx.selos_do_cartao({"transport": "bt", "battery_pct": bateria}, {"jogador": 1}, {}, None,
                                    haptica=haptica)
        lido = _no_webkit(PAGINA_aprovado, vista, [f"({A_FILA_NA_LARGURA})({json.dumps(selos)})"])[0]
        cartoes = json.loads(lido)
        assert len(cartoes) == 4
        for c in cartoes:
            assert c["selos"] == (6 if haptica else 5) and c["linhas"] == 1
            assert 0 <= c["primeiro"] - c["num"] <= 6 + FOLGA_DA_FILA_PX
            assert abs(c["borda"] - c["ultimo"]) <= FOLGA_DA_FILA_PX
            assert 15 <= c["icone"] <= TAMANHO_DO_SELO_PX + 0.5
            if not haptica and not bateria:
                assert abs(c["icone"] - TAMANHO_DO_SELO_PX) < 0.5
            assert abs(c["altura"][0] - c["altura"][1]) < 0.5
            if bateria:
                assert c["pct_ao_lado"] and c["pct"] == 12


def test_o_quadrado_cheio_sem_aparelho_nao_diz_vazia():
    saiu = html_do_mapa(
        [{"nome": "Traseira", "portas": ["10", "11"]}],
        quem_esta={}, extensoes={},
        veredito_de=lambda n, e: (("cheia", "Ocupada", "Com o extensor") if n == "10"
                                  else ("serve", "Serve", "")),
        rotulos={"vazia": "Vazia", "por_extensao": "Por extensão",
                 "nova_entrada": "Acrescentar entrada"},
        dicas={"esticada": "", "enumera": "{c}", "nova_entrada": "", "novo_hub": ""})
    dez = re.search(r'data-entrada="10".*?</button>', saiu, re.S)
    onze = re.search(r'data-entrada="11".*?</button>', saiu, re.S)
    assert dez and onze
    assert '<span class="mm-c">Com o extensor</span>' in dez.group(0)
    assert "Vazia" not in dez.group(0)
    assert '<span class="mm-c mm-vazia">Vazia</span>' in onze.group(0)


PENDRIVE_classe = motor.Aparelho("pen", "Armazenamento", "Pendrive de prova", "")


ENTRADA_DO_PENDRIVE = "2"


CAMINHO_DO_PENDRIVE = "1-5"


def _mesa():
    return mock.mesa(
        mapa={**mock.MAPA, ENTRADA_DO_PENDRIVE: CAMINHO_DO_PENDRIVE},
        leitura={**mock.LEITURA_AGORA, "pen": CAMINHO_DO_PENDRIVE},
        aparelhos=(*mock.APARELHOS, PENDRIVE_classe),
    )


def test_o_plano_python_deixa_o_pendrive_na_entrada_dele_nas_quatro_variantes():
    mesa = _mesa()
    for variante in motor.VARIANTES:
        plano = motor.planejar(mesa, variante.opcoes)
        assert plano.plano.get(ENTRADA_DO_PENDRIVE) == "pen"
        assert plano.motivo["pen"].ganho == 0 and not plano.motivo["pen"].forcado
        receita = motor.receita(mesa, variante.opcoes)
        titulos = " ".join(m.titulo.lower() for m in receita)
        assert "pendrive" not in titulos and "armazenamento" not in titulos


def test_a_entrada_do_pendrive_nao_vira_a_vaga_de_ninguem():
    mesa = _mesa()
    plano = motor.planejar(mesa).plano
    assert [n for n, quem in plano.items() if quem == "pen"] == [ENTRADA_DO_PENDRIVE]


_HARNESS = r"""
"use strict";
var fs = require("fs");
var linhas = fs.readFileSync(process.argv[2], "utf8").split("\n");
var ini = linhas.findIndex(function (l) { return l.trim() === "(function () {"; });
var fim = linhas.findIndex(function (l) {
  return l.indexOf('document.addEventListener("click"') !== -1; });
if (ini === -1 || fim === -1 || fim <= ini) { console.error("sem limites"); process.exit(2); }
var motor = linhas.slice(ini, fim).join("\n") + "\n" + [
  "  global.__m = {",
  "    set MAPA(v){ MAPA = v; }, get MAPA(){ return MAPA; },",
  "    set APARELHOS(v){ APARELHOS = v; }, get APARELHOS(){ return APARELHOS; },",
  "    set LEITURAS(v){ LEITURAS = v; }, get LEITURAS(){ return LEITURAS; },",
  "    set leituraAtual(v){ leituraAtual = v; },",
  "    VARIANTES: VARIANTES,",
  "    planejar: function(op){ return planejar(op); },",
  "    receita: function(op){ return receita(op); }",
  "  };",
  "})();",
].join("\n");
global.document = { getElementById: function () { return null; },
                    addEventListener: function () {}, querySelector: function () { return null; },
                    querySelectorAll: function () { return []; } };
eval(motor);
var m = global.__m;
m.APARELHOS = m.APARELHOS.concat([{ id: "pen", tipo: "Armazenamento", nome: "Pendrive de prova",
                                    cor: "#888", classe: "", usb: 2, mA: 100 }]);
var mapa = JSON.parse(JSON.stringify(m.MAPA));
mapa[process.argv[3]] = process.argv[4]; m.MAPA = mapa;
var leituras = JSON.parse(JSON.stringify(m.LEITURAS));
leituras.agora.caminho.pen = process.argv[4]; m.LEITURAS = leituras;
m.leituraAtual = "agora";
var saida = {};
m.VARIANTES.forEach(function (v) {
  saida[v.id] = { plano: m.planejar(v.op).plano,
                  receita: m.receita(v.op).map(function (x) { return x.titulo; }) };
});
console.log(JSON.stringify(saida));
"""


def _a_gemea_js(tmp_path):
    pagina = tmp_path / "pagina.html"
    _gravar(pagina, pagina_do_mapa.pagina())
    harness = tmp_path / "harness.js"
    _gravar(harness, _HARNESS)
    feito = subprocess.run(
        [shutil.which("node") or "node", str(harness), str(pagina),
         ENTRADA_DO_PENDRIVE, CAMINHO_DO_PENDRIVE],
        capture_output=True, text=True, timeout=120, check=False,
    )
    assert feito.returncode == 0
    return dict(json.loads(feito.stdout))


@pytest.mark.skipif(shutil.which("node") is None, reason="node não está nesta máquina")
def test_o_motor_da_pagina_tambem_deixa_o_pendrive_e_concorda_com_o_python(tmp_path):
    js = _a_gemea_js(tmp_path)
    mesa = _mesa()
    assert set(js) == {v.id for v in motor.VARIANTES}
    for variante in motor.VARIANTES:
        do_js = js[variante.id]
        assert do_js["plano"].get(ENTRADA_DO_PENDRIVE) == "pen"
        em_python = motor.planejar(mesa, variante.opcoes).plano
        assert do_js["plano"] == dict(em_python)
        assert not [t for t in do_js["receita"] if "endrive" in t or "rmazenamento" in t]


def test_a_pagina_publicada_tem_a_reserva():
    reserva = "if (ordem.indexOf(a.classe) !== -1) return;"
    assert reserva in pagina_do_mapa.pagina()


def _repouso_a(bytes_de_desvio, n=60):
    return [(curva.CENTRO + bytes_de_desvio, curva.CENTRO)] * n


def test_o_repouso_a_6_por_cento_propoe_zona_morta_de_8():
    desvio = curva.desvio_do_repouso(_repouso_a(7))
    assert desvio is not None and 5.0 <= desvio <= 6.0
    assert curva.proposta_de_zona_morta(desvio) == 8
    assert curva.proposta_de_zona_morta(6.0) == 8


def test_o_analogico_centrado_nao_propoe_nada():
    centrado = [(128, 128), (129, 128), (128, 127), (127, 128)] * 20
    desvio = curva.desvio_do_repouso(centrado)
    assert desvio is not None and desvio < curva.LIMIAR_DO_DESVIO
    assert curva.proposta_de_zona_morta(desvio) is None


def test_o_limiar_separa_o_que_se_propoe_do_que_nao():
    assert curva.proposta_de_zona_morta(curva.LIMIAR_DO_DESVIO - 0.01) is None
    assert curva.proposta_de_zona_morta(curva.LIMIAR_DO_DESVIO) == (
        math.ceil(curva.LIMIAR_DO_DESVIO) + curva.MARGEM_DA_ZONA_MORTA)


def test_a_proposta_nunca_passa_do_teto_da_faixa():
    assert curva.proposta_de_zona_morta(80.0) == curva.FAIXA_DA_ZONA_MORTA[1]


def test_sem_amostra_nao_ha_medida_nem_proposta():
    assert curva.desvio_do_repouso([]) is None
    assert curva.proposta_de_zona_morta(None) is None


def test_o_toque_solto_no_meio_do_repouso_nao_contamina_a_medida():
    amostras = _repouso_a(1, 100) + [(255, 128)] * 3
    desvio = curva.desvio_do_repouso(amostras)
    assert desvio is not None and desvio < curva.LIMIAR_DO_DESVIO


def test_a_proposta_cobre_o_repouso_quando_aplicada_como_zona_morta():
    amostras = _repouso_a(7)
    zona = curva.proposta_de_zona_morta(curva.desvio_do_repouso(amostras))
    assert zona is not None
    moldada = curva.Curva(zona_interna=zona / 100.0)
    assert {curva.moldar(moldada, x, y) for x, y in amostras} == {(curva.CENTRO, curva.CENTRO)}


def test_o_curso_do_gatilho_e_o_maior_valor_visto():
    assert curva.curso_do_gatilho([]) == 0
    assert curva.curso_do_gatilho([0, 40, 200, 90]) == 200
    assert curva.curso_do_gatilho([0, 300]) == curva.GATILHO_NO_FIM


def test_os_botoes_vistos_contam_so_os_do_teste():
    vistos, total = curva.botoes_vistos([{"cross", "l1"}, {"cross"}, {"touchpad", "ps"}])
    assert (vistos, total) == (3, len(curva.BOTOES_DO_TESTE)) and total == 17


@pytest.mark.parametrize("lida", [LIMITE_DA_VIBRACAO_V2, LIMITE_DA_VIBRACAO_V2 + 1, 0x0300])
def test_firmware_no_limite_ou_acima_nao_aconselha(lida):
    assert conselho_do_firmware(lida, edge=False) is None


@pytest.mark.parametrize("lida", [LIMITE_DA_VIBRACAO_V2 - 1, 0x0100])
def test_firmware_abaixo_do_limite_mostra_o_conselho(lida):
    conselho = conselho_do_firmware(lida, edge=False)
    assert conselho is not None
    assert f"0x{lida:04x}" in conselho and "PS5" in conselho and "nunca atualiza" in conselho


def test_o_edge_e_a_versao_nao_lida_nunca_aconselham():
    assert conselho_do_firmware(0x0001, edge=True) is None
    assert conselho_do_firmware(None, edge=False) is None


def test_o_doctor_diz_o_mesmo_conselho_do_teste():
    antigo = LIMITE_DA_VIBRACAO_V2 - 1
    linhas = _linhas_do_firmware(
        [{"connected": True, "numero": 1, "transport": "usb", "firmware": antigo}])
    conselho = conselho_do_firmware(antigo, edge=False)
    assert linhas == [("[WARN]", f"controle 1 (cabo): {conselho}")]
    novo = _linhas_do_firmware(
        [{"connected": True, "numero": 2, "transport": "bt", "firmware": LIMITE_DA_VIBRACAO_V2}])
    assert novo[0][0] == "[ OK ]"


P1 = "aa:bb:cc:00:00:01"


P2 = "aa:bb:cc:00:00:02"


@pytest.fixture
def a08_inteiro():
    from tests.conftest import exigir_gi_real

    exigir_gi_real("importa `interface.pacotes.a08_conexoes`, que carrega o GTK")
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes

    a08_conexoes._DIAGNOSTICO = a08_conexoes._TESTE = None
    yield a08_conexoes
    a08_conexoes._DIAGNOSTICO = a08_conexoes._TESTE = None


a08_mede = a08_inteiro


def _entrada(uniq, via, *, lx=128, rx=128, l2=0, r2=0, botoes=(), dedos=None, **mais: Any):
    inputs: dict[str, Any] = {"lx": lx, "ly": 128, "rx": rx, "ry": 128, "l2_raw": l2,
                              "r2_raw": r2, "buttons": list(botoes)}
    if dedos is not None:
        inputs["touchpad"] = {"pontos": [{"x": 100 * i, "y": 100} for i in range(dedos)]}
    return {"uniq": uniq, "transport": via, "connected": True, "inputs": inputs, **mais}


def _ctx_inteiro(a08_inteiro, *entradas: dict[str, Any]):
    nomes = {P1: ("Cosmic Red", "cosmic-red"), P2: ("Starlight Blue", "starlight-blue")}
    mesa = [{"uniq": e["uniq"], "pref": f"p{i}", "nome": nomes[e["uniq"]][0],
             "cor": nomes[e["uniq"]][1], "via": e["transport"].upper()}
            for i, e in enumerate(entradas, 1)]
    return Contexto(state={}, mesa=mesa, conectados=list(entradas))


def _valores(ficha):
    return {ln.rotulo or ln.gesto: ln.valor for ln in ficha.linhas}


@pytest.mark.parametrize(("uniq", "via"), [(P1, "usb"), (P2, "bt")])
def test_a_janela_mede_o_repouso_e_propoe_a_zona_morta_em_qualquer_controle(a08_inteiro, uniq, via):
    outro = P2 if uniq == P1 else P1
    a08_inteiro.comecar_o_teste(uniq, agora=0.0)
    for t in range(30):
        a08_inteiro.acumular_o_teste(_entrada(uniq, via, lx=135), t * 0.1)
        a08_inteiro.acumular_o_teste(_entrada(outro, "usb", lx=128), t * 0.1)
    ficha = a08_inteiro.ficha_do_teste(a08_inteiro._TESTE, _entrada(uniq, via), "x", agora=3.5)
    valores = _valores(ficha)
    assert valores["Analógico esquerdo"] == "Desvio de 6%"
    assert valores["teste-zona-morta"] == "Usar zona morta de 8%"
    assert valores["Analógico direito"] == "Desvio de 0%"
    assert ficha.zona_morta == 8


def test_antes_dos_tres_segundos_o_desvio_e_travessao_e_nunca_zero(a08_inteiro):
    a08_inteiro.comecar_o_teste(P1, agora=0.0)
    a08_inteiro.acumular_o_teste(_entrada(P1, "usb", lx=135), 0.5)
    valores = _valores(a08_inteiro.ficha_do_teste(a08_inteiro._TESTE, _entrada(P1, "usb"), "x", agora=1.0))
    assert valores["Analógico esquerdo"] == a08_inteiro.TRAVESSAO_DA_LINHA
    assert "teste-zona-morta" not in valores


def test_o_que_se_mexe_depois_do_repouso_nao_entra_no_desvio(a08_inteiro):
    a08_inteiro.comecar_o_teste(P1, agora=0.0)
    for t in range(30):
        a08_inteiro.acumular_o_teste(_entrada(P1, "usb"), t * 0.1)
    for t in range(40, 80):
        a08_inteiro.acumular_o_teste(_entrada(P1, "usb", lx=255, l2=255, r2=255,
                                      botoes=("cross", "l2_btn", "create")), t * 0.1)
    ficha = a08_inteiro.ficha_do_teste(a08_inteiro._TESTE, _entrada(P1, "usb"), "x", agora=8.0)
    valores = _valores(ficha)
    assert valores["Analógico esquerdo"] == "Desvio de 0%"
    assert valores["Gatilhos"] == "L2 255 · R2 255"
    assert valores["Botões"] == f"3 de {len(curva.BOTOES_DO_TESTE)}"
    css = a08_inteiro.css_dos_vistos(ficha.vistos)
    assert css.count("#testar-controle #tc-") == 6
    assert "#testar-controle #tc-l2 .peca" in css and "#testar-controle #tc-share .peca" in css
    assert css.endswith(a08_inteiro.COR_DO_VISTO)


def test_sem_leitura_do_controle_nada_vira_zero(a08_inteiro):
    a08_inteiro.comecar_o_teste(P1, agora=0.0)
    a08_inteiro.acumular_o_teste({"uniq": P1, "inputs": None}, 0.1)
    valores = _valores(a08_inteiro.ficha_do_teste(a08_inteiro._TESTE, {"uniq": P1}, "x", agora=9.0))
    nada = a08_inteiro.TRAVESSAO_DA_LINHA
    for rotulo in ("Analógico esquerdo", "Analógico direito", "Gatilhos", "Botões", "Touchpad",
                   "Bateria", "Firmware"):
        assert valores[rotulo] == nada


def test_dois_dedos_no_touchpad_se_marcam(a08_inteiro):
    a08_inteiro.comecar_o_teste(P1, agora=0.0)
    a08_inteiro.acumular_o_teste(_entrada(P1, "bt", dedos=1), 0.1)
    assert _valores(a08_inteiro.ficha_do_teste(a08_inteiro._TESTE, {}, "x", 0.2))["Touchpad"] == "—"
    a08_inteiro.acumular_o_teste(_entrada(P1, "bt", dedos=2), 0.3)
    a08_inteiro.acumular_o_teste(_entrada(P1, "bt", dedos=0), 0.4)
    assert _valores(a08_inteiro.ficha_do_teste(a08_inteiro._TESTE, {}, "x", 0.5))["Touchpad"] == "Dois dedos"


def test_a_zona_que_ja_cobre_o_desvio_nao_se_propoe_de_novo(a08_inteiro):
    a08_inteiro.comecar_o_teste(P1, agora=0.0)
    for t in range(30):
        a08_inteiro.acumular_o_teste(_entrada(P1, "usb", rx=135), t * 0.1)
    ficha = a08_inteiro.ficha_do_teste(a08_inteiro._TESTE, {}, "x", 4.0, zona_atual=8)
    assert ficha.zona_morta is None
    assert "teste-zona-morta" not in _valores(ficha)


def test_o_firmware_da_janela_so_mostra_a_versao(a08_inteiro):
    ficha = a08_inteiro.ficha_do_teste(None, {"firmware": LIMITE_DA_VIBRACAO_V2 - 1}, "x", 0)
    antigo = _valores(ficha)
    novo = _valores(a08_inteiro.ficha_do_teste(None, {"firmware": LIMITE_DA_VIBRACAO_V2}, "x", 0))
    edge = _valores(a08_inteiro.ficha_do_teste(None, {"firmware": 1, "edge": True}, "x", 0))
    linha = next(ln for ln in ficha.linhas if ln.rotulo == "Firmware")
    assert not linha.aviso and not linha.dica
    assert antigo["Firmware"] == f"0x{LIMITE_DA_VIBRACAO_V2 - 1:04x}"
    assert novo["Firmware"] == f"0x{LIMITE_DA_VIBRACAO_V2:04x}"
    assert edge["Firmware"] == "0x0001"


def test_os_campos_vivos_seguem_o_controle_escolhido_no_rotulo_do_plastico(a08_inteiro):
    ctx = _ctx_inteiro(a08_inteiro, _entrada(P1, "usb", battery_pct=80), _entrada(P2, "bt", battery_pct=64))
    a08_inteiro.comecar_o_teste(P2, agora=0.0)
    campos = a08_inteiro.campos_do_teste(ctx, agora=0.1)
    assert '<option value="aabbcc000002" selected>Starlight Blue</option>' in campos["teste-quem"]
    assert '<option value="aabbcc000001">Cosmic Red</option>' in campos["teste-quem"]
    assert campos["teste-desenho"] == "starlight-blue"
    assert "<b>64%</b>" in campos["teste-lista"]
    assert "aa:bb:cc" not in campos["teste-lista"]


class _PonteDoMede:
    def __init__(self, resposta=None):
        self.chamadas: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
        self.resposta = resposta if resposta is not None else {"status": "ok"}

    def __getattr__(self, nome):
        def chamar(*args: Any, **kwargs: Any):
            self.chamadas.append((nome, args, kwargs))
            if nome == "resultado":
                return self.resposta
            return (True, None) if nome.endswith("_checked") else True
        return chamar


def _medido(a08_inteiro, uniq, x):
    ctx = _ctx_inteiro(a08_inteiro, _entrada(P1, "usb"), _entrada(P2, "bt"))
    a08_inteiro.testar_controle(ctx, {"uniq": uniq}, _PonteDoMede())
    a08_inteiro._TESTE.desde -= 10
    for _ in range(20):
        a08_inteiro.acumular_o_teste(_entrada(uniq, "bt", lx=x), a08_inteiro._TESTE.desde + 1)
    return ctx


def test_a_zona_morta_vai_a_peca_do_controle_medido_pelo_perfil(a08_inteiro, monkeypatch):
    monkeypatch.setattr(a08_inteiro, "_zona_morta_de_agora", lambda ctx, uniq: 0)
    ctx = _medido(a08_inteiro, P2, 135)
    p = _PonteDoMede()
    a08_inteiro.teste_zona_morta(ctx, {"valor": "40"}, p)
    assert p.chamadas == [("resultado", ("perfil.analogicos.set",), {"zona_morta": 8, "uniq": P2})]


def test_a_zona_morta_recusada_diz_o_motivo(a08_inteiro, monkeypatch):
    monkeypatch.setattr(a08_inteiro, "_zona_morta_de_agora", lambda ctx, uniq: 0)
    ctx = _medido(a08_inteiro, P1, 135)
    with pytest.raises(RuntimeError, match="sem perfil"):
        a08_inteiro.teste_zona_morta(ctx, {}, _PonteDoMede({"status": "sem_perfil", "motivo": "sem perfil"}))


def test_o_analogico_centrado_nao_grava_zona_morta(a08_inteiro, monkeypatch):
    monkeypatch.setattr(a08_inteiro, "_zona_morta_de_agora", lambda ctx, uniq: 0)
    ctx = _medido(a08_inteiro, P1, 128)
    p = _PonteDoMede()
    with pytest.raises(RuntimeError):
        a08_inteiro.teste_zona_morta(ctx, {}, p)
    assert p.chamadas == []


def _os_dois_motores(uniq):
    forca = cx.FORCA_DO_TESTE_DOS_MOTORES
    return [(gesto, args, {"uniq": uniq}) for gesto, args in (
        ("rumble_set_checked", (0, forca)), ("rumble_set_checked", (forca, 0)),
        ("rumble_stop_checked", ()), ("rumble_passthrough", (True,)))]


def test_vibrar_toca_o_esquerdo_depois_o_direito_e_devolve_ao_jogo(a08_inteiro, monkeypatch):
    monkeypatch.setattr(a08_inteiro, "_dormir_no_teste", lambda s: None)
    ctx = _medido(a08_inteiro, P2, 128)
    p = _PonteDoMede()
    a08_inteiro.teste_motores(ctx, {}, p)
    assert p.chamadas == _os_dois_motores(P2)


def test_a_ficha_copiada_nao_leva_o_endereco(a08_inteiro, monkeypatch):
    copiado = []
    monkeypatch.setattr(area_de_transferencia, "por", lambda t: copiado.append(t) or True)
    monkeypatch.setattr(a08_inteiro, "_zona_morta_de_agora", lambda ctx, uniq: 0)
    ctx = _medido(a08_inteiro, P2, 135)
    a08_inteiro.teste_copiar(ctx, {}, _PonteDoMede())
    assert copiado and "Starlight Blue" in copiado[0]
    assert "Analógico esquerdo: Desvio de 6%" in copiado[0]
    assert "aa:bb:cc" not in copiado[0].lower() and "aabbcc" not in copiado[0].lower()


def test_a_leitura_torta_nao_entra_na_medida(a08_inteiro):
    a08_inteiro.comecar_o_teste(P1, agora=0.0)
    torta = _entrada(P1, "usb")
    torta["inputs"]["lx"] = "135"
    a08_inteiro.acumular_o_teste(torta, 0.1)
    torta["inputs"]["lx"] = True
    a08_inteiro.acumular_o_teste(torta, 0.2)
    assert not a08_inteiro._TESTE.leu and a08_inteiro._TESTE.repouso_e == []


MESA = ("aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02", "aa:bb:cc:00:00:03", "aa:bb:cc:00:00:04")


NOMES = ("Cosmic Red", "Starlight Blue", "White", "Galactic Purple")


def _ctx_mede(*entradas: dict[str, Any]):
    mesa = [{"uniq": e["uniq"], "pref": f"p{MESA.index(e['uniq']) + 1}",
             "nome": NOMES[MESA.index(e["uniq"])], "cor": "", "via": e["transport"].upper()}
            for e in entradas]
    return Contexto(state={}, mesa=mesa, conectados=list(entradas))


def _completa(uniq, via, **mais: Any):
    base = {"firmware": LIMITE_DA_VIBRACAO_V2 - 1, "battery_pct": 80,
            "battery_state": "descarregando", "hz_movimento": 250.0, "haptica_alcanca": True,
            "lightbar_rgb": [0, 0, 255], "speaker": {"muted": False}}
    base.update(mais)
    return _entrada(uniq, via, **base)


def _procurar(a08_mede, uniq, via, *, lx=128, l2=255, **mais: Any):
    a08_mede.comecar_o_diagnostico(uniq, agora=0.0)
    entrada = _completa(uniq, via, lx=lx, l2=l2, r2=l2, **mais)
    for t in range(30):
        a08_mede.acumular_o_diagnostico(entrada, t * 0.1)
    return a08_mede.ficha_do_diagnostico(a08_mede._DIAGNOSTICO, entrada, "x", agora=3.5)


def _por_titulo(ficha):
    return {i.titulo: i for i in ficha.itens}


@pytest.mark.parametrize("via", ["usb", "bt"])
@pytest.mark.parametrize("uniq", MESA)
def test_a_procura_e_a_mesma_em_todo_lugar_cabo_e_radio(a08_mede, uniq, via):
    ficha = _procurar(a08_mede, uniq, via, lx=135)
    itens = _por_titulo(ficha)
    assert a08_mede.resumo_do_diagnostico(ficha) == "1 coisa pede atenção"
    firmware = itens["Firmware"]
    assert firmware.estado == a08_mede.CERTO_NO_DIAGNOSTICO and not firmware.botao
    assert firmware.texto == f"0x{LIMITE_DA_VIBRACAO_V2 - 1:04x}"
    esquerdo = itens["Analógico esquerdo"]
    assert esquerdo.estado == a08_mede.AVISO and esquerdo.botao == "Corrigir"
    assert "6% de desvio" in esquerdo.texto
    assert itens["Analógico direito e gatilhos"].estado == a08_mede.CERTO_NO_DIAGNOSTICO
    assert ficha.zona_morta == 8
    via_dita = "USB" if via == "usb" else "Bluetooth"
    assert itens["Conexão"].texto == f"{via_dita}, 250 leituras por segundo"


def test_o_modo_do_jogo_nao_muda_a_procura(a08_mede):
    dualsense = _procurar(a08_mede, MESA[0], "bt", lx=135, mascara="DualSense")
    xbox = _procurar(a08_mede, MESA[0], "bt", lx=135, mascara="Xbox",
                     o_que_o_jogo_ve={"modelo": "xbox"})
    assert dualsense.itens == xbox.itens


def test_o_que_nao_se_leu_nunca_entra_em_tudo_certo(a08_mede):
    ficha = a08_mede.ficha_do_diagnostico(None, {}, "x", agora=10.0)
    estados = {i.titulo: i.estado for i in ficha.itens}
    certos = [t for t, e in estados.items() if e == a08_mede.CERTO_NO_DIAGNOSTICO]
    assert certos == []
    assert estados["Firmware"] == a08_mede.A_CONFERIR
    assert estados["Bateria"] == a08_mede.A_CONFERIR
    assert estados["Conexão"] == a08_mede.A_CONFERIR
    html = a08_mede.html_do_diagnostico_da_ficha(ficha)
    assert "Tudo certo" not in html and "Para conferir" in html


def test_antes_dos_tres_segundos_ainda_se_procura(a08_mede):
    a08_mede.comecar_o_diagnostico(MESA[1], agora=0.0)
    entrada = _completa(MESA[1], "bt", firmware=LIMITE_DA_VIBRACAO_V2, lx=135)
    a08_mede.acumular_o_diagnostico(entrada, 0.5)
    ficha = a08_mede.ficha_do_diagnostico(a08_mede._DIAGNOSTICO, entrada, "x", agora=1.0)
    assert ficha.procurando and a08_mede.resumo_do_diagnostico(ficha) == a08_mede.PROCURANDO
    assert _por_titulo(ficha)["Analógico esquerdo"].estado == a08_mede.A_CONFERIR
    assert ficha.zona_morta is None


def test_o_gatilho_que_nao_foi_ate_o_fim_se_confere_e_nao_se_aprova(a08_mede):
    ficha = _procurar(a08_mede, MESA[2], "usb", l2=0)
    itens = _por_titulo(ficha)
    assert itens["Gatilhos"].estado == a08_mede.A_CONFERIR
    assert itens["Analógicos"].estado == a08_mede.CERTO_NO_DIAGNOSTICO
    assert "gatilhos" not in itens["Analógicos"].titulo


def test_a_zona_que_ja_cobre_o_desvio_nao_pede_correcao(a08_mede):
    a08_mede.comecar_o_diagnostico(MESA[0], agora=0.0)
    entrada = _completa(MESA[0], "usb", lx=135)
    for t in range(30):
        a08_mede.acumular_o_diagnostico(entrada, t * 0.1)
    ficha = a08_mede.ficha_do_diagnostico(a08_mede._DIAGNOSTICO, entrada, "x", 4.0, zona_atual=8)
    assert ficha.zona_morta is None
    assert not [i for i in ficha.itens if i.gesto == "diagnostico-corrigir"]


@pytest.mark.parametrize(
    "lida", [0x0100, LIMITE_DA_VIBRACAO_V2 - 1, LIMITE_DA_VIBRACAO_V2, 0x0630])
@pytest.mark.parametrize("edge", [False, True])
def test_o_firmware_so_se_mostra_nunca_avisa(a08_mede, lida, edge):
    ficha = a08_mede.ficha_do_diagnostico(None, {"firmware": lida, "edge": edge}, "x", 0)
    item = _por_titulo(ficha)["Firmware"]
    assert (item.texto, item.estado) == (f"0x{lida:04x}", a08_mede.CERTO_NO_DIAGNOSTICO)
    assert not item.botao and not item.gesto
    assert not [i for i in ficha.avisos if "irmware" in i.titulo]
    html = a08_mede.html_do_diagnostico_da_ficha(ficha)
    for frase in ("Anterior ao", "Há a 0x", "mais nova", "Como atualizar",
                  "PlayStation Accessories"):
        assert frase not in html


def test_a_tabela_da_versao_mais_nova_e_o_gesto_do_firmware_nao_existem_mais(a08_mede):
    raiz = pathlib.Path(__file__).resolve().parents[2]
    assert not (raiz / "docs" / "data" / "firmware-do-controle.csv").exists()
    assert not hasattr(a08_mede, "firmware_mais_novo_conhecido")
    assert ("08-conexoes.html", "diagnostico-firmware") not in pacotes.GESTOS


def test_a_bateria_acabando_avisa_e_a_que_carrega_nao(a08_mede):
    acabando = a08_mede.ficha_do_diagnostico(
        None, {"battery_pct": 20, "battery_state": "descarregando", "transport": "bt"}, "x", 0)
    no_cabo = a08_mede.ficha_do_diagnostico(
        None, {"battery_pct": 20, "battery_state": "carregando", "transport": "usb"}, "x", 0)
    assert _por_titulo(acabando)["Bateria"].estado == a08_mede.AVISO
    assert _por_titulo(no_cabo)["Bateria"].estado == a08_mede.CERTO_NO_DIAGNOSTICO
    assert _por_titulo(no_cabo)["Bateria"].texto == "20%, carregando"


def test_o_radio_que_engasga_e_a_haptica_que_nao_chega_avisam(a08_mede):
    ficha = a08_mede.ficha_do_diagnostico(
        None, {"transport": "bt", "hz_movimento": 40.0, "haptica_alcanca": False,
               "lightbar_disputada": True}, "x", 0)
    itens = _por_titulo(ficha)
    assert itens["Conexão"].estado == a08_mede.AVISO
    assert itens["Háptica"].estado == a08_mede.AVISO
    assert itens["Luz"].estado == a08_mede.AVISO
    assert itens["Motores"].gesto == "diagnostico-motores"


def _examinado(a08_mede, uniq, x):
    entradas = [_completa(u, "bt" if i % 2 else "usb", lx=x if u == uniq else 128)
                for i, u in enumerate(MESA)]
    ctx = _ctx_mede(*entradas)
    a08_mede.diagnostico(ctx, {"uniq": uniq}, _PonteDoMede())
    a08_mede._DIAGNOSTICO.desde -= 10
    for _ in range(20):
        for e in entradas:
            a08_mede.acumular_o_diagnostico(e, a08_mede._DIAGNOSTICO.desde + 1)
    return ctx


@pytest.mark.parametrize("uniq", MESA)
def test_corrigir_grava_a_zona_da_medida_na_peca_do_examinado(a08_mede, monkeypatch, uniq):
    monkeypatch.setattr(a08_mede, "_zona_morta_de_agora", lambda ctx, u: 0)
    ctx = _examinado(a08_mede, uniq, 135)
    p = _PonteDoMede()
    a08_mede.diagnostico_corrigir(ctx, {"valor": "40"}, p)
    assert p.chamadas == [("resultado", ("perfil.analogicos.set",),
                           {"zona_morta": 8, "uniq": uniq})]


def test_corrigir_sem_desvio_nao_grava(a08_mede, monkeypatch):
    monkeypatch.setattr(a08_mede, "_zona_morta_de_agora", lambda ctx, u: 0)
    ctx = _examinado(a08_mede, MESA[3], 128)
    p = _PonteDoMede()
    with pytest.raises(RuntimeError):
        a08_mede.diagnostico_corrigir(ctx, {}, p)
    assert p.chamadas == []


def test_o_clique_solto_no_cartao_recusa(a08_mede):
    with pytest.raises(ValueError, match="em qual controle"):
        a08_mede.diagnostico(_ctx_mede(_completa(MESA[0], "usb")), {}, _PonteDoMede())


def test_testar_a_mao_abre_o_teste_no_controle_examinado(a08_mede):
    ctx = _examinado(a08_mede, MESA[2], 128)
    a08_mede.testar_controle(ctx, {}, _PonteDoMede())
    assert a08_mede._TESTE is not None and a08_mede._TESTE.uniq == MESA[2]


def test_testar_a_mao_sem_diagnostico_aberto_recusa(a08_mede):
    with pytest.raises(ValueError, match="em qual controle"):
        a08_mede.testar_controle(_ctx_mede(_completa(MESA[0], "usb")), {}, _PonteDoMede())


def test_procurar_de_novo_zera_a_medida_do_mesmo_controle(a08_mede):
    ctx = _examinado(a08_mede, MESA[1], 135)
    a08_mede.diagnostico_de_novo(ctx, {}, _PonteDoMede())
    m = a08_mede._DIAGNOSTICO
    assert m.uniq == MESA[1] and not m.leu and m.repouso_e == []


def test_o_seletor_troca_o_examinado_e_a_procura_comeca_do_zero(a08_mede):
    ctx = _examinado(a08_mede, MESA[0], 135)
    a08_mede.diagnostico_quem(ctx, {"valor": "aabbcc000004"}, _PonteDoMede())
    assert a08_mede._DIAGNOSTICO.uniq == MESA[3] and not a08_mede._DIAGNOSTICO.leu
    campos = a08_mede.campos_do_diagnostico(ctx, agora=a08_mede._DIAGNOSTICO.desde + 0.1)
    assert '<option value="aabbcc000004" selected>Galactic Purple · BT</option>' in campos[
        "diagnostico-quem"]
    assert a08_mede._DIAGNOSTICO.leu
    assert "aa:bb:cc" not in campos["diagnostico-lista"]


def test_vibrar_do_diagnostico_toca_os_dois_motores_do_examinado(a08_mede, monkeypatch):
    monkeypatch.setattr(a08_mede, "_dormir_no_teste", lambda s: None)
    ctx = _examinado(a08_mede, MESA[1], 128)
    p = _PonteDoMede()
    a08_mede.diagnostico_motores(ctx, {}, p)
    assert p.chamadas == _os_dois_motores(MESA[1])


@pytest.mark.parametrize("nome", ["Starlight Blue", "Starlight Blue 02:fe:00:12:34:56"])
def test_o_resultado_copiado_nao_leva_o_endereco(a08_mede, monkeypatch, nome):
    copiado = []
    monkeypatch.setattr(area_de_transferencia, "por", lambda t: copiado.append(t) or True)
    monkeypatch.setattr(a08_mede, "_zona_morta_de_agora", lambda ctx, u: 0)
    ctx = _examinado(a08_mede, MESA[1], 135)
    ctx.mesa[1]["nome"] = nome
    a08_mede.diagnostico_copiar(ctx, {}, _PonteDoMede())
    assert copiado and copiado[0].startswith("Diagnóstico · Starlight Blue")
    assert "Analógico esquerdo: Parado, marca 6% de desvio" in copiado[0]
    assert "aa:bb:cc" not in copiado[0].lower() and "aabbcc" not in copiado[0].lower()
    assert "12:34:56" not in copiado[0] and "02:fe:00:12" not in copiado[0].lower()


def test_os_dois_copiados_levam_o_modelo_e_o_jogador_e_a_janela_fica_com_o_nome(
        a08_lista, a08_mede, monkeypatch):
    monkeypatch.setattr(em_fundo, "ler_o_bluez", lambda: ((), ()))
    monkeypatch.setattr(a08_mede, "_zona_morta_de_agora", lambda ctx, u: 0)
    copiado = []
    monkeypatch.setattr(area_de_transferencia, "por", lambda t: copiado.append(t) or True)
    ctx = _ctx_mede(*(_completa(u, "bt" if n % 2 else "usb", player_slot=n)
                      for n, u in enumerate(MESA, start=1)))
    ctx.mesa[2]["nome"] = pacotes.NOME_SEM_LEITURA
    for n, uniq in enumerate(MESA, start=1):
        assert utils_maquina.gravar_o_nome_do_controle(uniq, f"Lua {n}")
    for n, uniq in enumerate(MESA, start=1):
        a08_mede.comecar_o_teste(uniq)
        a08_mede.teste_copiar(ctx, {}, _PonteDoMede())
        a08_mede.comecar_o_diagnostico(uniq)
        a08_mede.diagnostico_copiar(ctx, {}, _PonteDoMede())
        modelo = "Controle" if n == 3 else NOMES[n - 1]
        assert [t.splitlines()[0] for t in copiado[-2:]] == [
            f"Testar o controle · P{n} · {modelo}", f"Diagnóstico · P{n} · {modelo}"]
        assert f" selected>Lua {n}</option>" in a08_mede.campos_do_teste(ctx)["teste-quem"]
        assert f" selected>Lua {n}</option>" in a08_mede.campos_do_diagnostico(ctx)["diagnostico-quem"]
    assert len(copiado) == 8 and not [t for t in copiado if "Lua" in t]


def test_a_procura_de_um_controle_nunca_le_os_outros_da_mesa(a08_mede):
    entradas = [_completa(u, "bt" if i % 2 else "usb", lx=128 if i == 0 else 135,
                          l2=255, r2=255) for i, u in enumerate(MESA)]
    ctx = _ctx_mede(*entradas)
    a08_mede.comecar_o_diagnostico(MESA[0], agora=0.0)
    for t in range(40):
        campos = a08_mede.campos_do_diagnostico(ctx, agora=t * 0.1)
    assert a08_mede._DIAGNOSTICO.uniq == MESA[0]
    assert '<option value="aabbcc000001" selected>' in campos["diagnostico-quem"]
    assert "de desvio" not in campos["diagnostico-lista"]
    assert "Analógicos e gatilhos" in campos["diagnostico-lista"]


RAIZ_radio = Path(__file__).resolve().parents[2]


TETO_S = 5.0


_O_BLUETOOTHD = """import os, sys
sys.path.insert(0, {raiz!r})
from tests.unit.apoio_o_radio_parado_nao_acorda_com_uma_pergunta import BluezDePe
BluezDePe(os.environ["DBUS_STARTER_ADDRESS"])._fio.join()
"""


MESAS = {
    "quatro-cabos": ("usb", "usb", "usb", "usb"),
    "tres-cabos-um-radio": ("usb", "bt", "usb", "usb"),
    "dois-e-dois": ("bt", "usb", "usb", "bt"),
    "um-cabo-tres-radios": ("bt", "bt", "usb", "bt"),
    "quatro-radios": ("bt", "bt", "bt", "bt"),
}

_nas_mesas = pytest.mark.parametrize("transportes", MESAS.values(), ids=MESAS.keys())


def _ate(condicao, teto=TETO_S):
    fim = time.monotonic() + teto
    while time.monotonic() < fim:
        if condicao():
            return
        time.sleep(0.01)
    raise AssertionError("a condição não chegou no prazo")


class MundoParado(rm.RadioDeMentira):
    def __init__(self, *, quebrado=False, **extra: Any):
        super().__init__(**extra)
        self.bluez_de_pe = False
        self.quebrado = quebrado
        self.pedidos = 0
        self.ativacoes = 0

    def chamar(self, destino, caminho, interface, metodo, assinatura, argumentos, *, espera):
        if destino != bd.BARRAMENTO_DBUS or metodo != bd.ACORDAR:
            return super().chamar(destino, caminho, interface, metodo, assinatura, argumentos,
                                  espera=espera)
        assert tuple(argumentos) == (bd.SERVICO, 0)
        self.pedidos += 1
        if self.bluez_de_pe:
            return bd.Escrita(True, resposta=(2,))
        self.ativacoes += 1
        if self.quebrado:
            return bd.Escrita(False, "org.freedesktop.systemd1.NoSuchUnit", "sem a unit")
        self.bluez_de_pe = True
        self._emitir(bd.Sinal("dono", dono_novo=self.DONO_DO_BLUEZ))
        return bd.Escrita(True, resposta=(1,))


class EnsaioParado(Ensaio):
    def __init__(self, a08_radio, monkeypatch, mundo, relogio, transportes=()):
        super().__init__(a08_radio, monkeypatch, mundo, relogio)
        self.parado = mundo
        self.transportes = transportes
        self.ar: dict[str, Any] = {}
        monkeypatch.setattr(bd, "dono", lambda: self.dono)
        monkeypatch.setattr(a08_radio, "_ler_se_o_radio_parou", lambda: not self.dono.responde())

    def estado(self):
        estado = super().estado()
        estado["controllers"] = [
            {"uniq": f"aa:bb:cc:00:00:0{n}", "transport": transporte, "connected": True,
             "hz_movimento": 150.0, "hz_voz": 0.0, "audio": {"mic_mudo": True}}
            for n, transporte in enumerate(self.transportes, 1)]
        if self.ar:
            estado["radio_ar"] = self.ar
        return estado

    def tique(self):
        em_fundo.esquecer("bluez-parado")
        return super().tique()

    def moldes(self):
        return str(self.tique()["radio-moldes"])

    def chips(self):
        return self.moldes().count('data-gesto="escolher-adaptador"')


@pytest.fixture
def diario_radio(tmp_path, monkeypatch):
    return preparar_o_diario(tmp_path, monkeypatch)


@pytest.fixture
def a08_radio(monkeypatch):
    tela = preparar_a_tela(monkeypatch)
    monkeypatch.setattr(tela, "_O_ACORDAR", {"falhou": False, "ligou_em": None})
    return tela


@pytest.fixture
def montar(diario_radio, a08_radio, monkeypatch):
    vivos = []

    def fazer(transportes=(), *, quebrado=False, com_adaptador=True):
        relogio = rm.Relogio()
        mundo = MundoParado(quebrado=quebrado)
        if not com_adaptador:
            mundo.mesa = {caminho: dado for caminho, dado in mundo.mesa.items()
                          if bd.ADAPTADOR not in dado}
        mundo.fisicos[VERDE] = rm.Fisico(VERDE, rm.CLASSE_DE_CONTROLE)
        ensaio = EnsaioParado(a08_radio, monkeypatch, mundo, relogio, transportes)
        vivos.append(ensaio)
        return ensaio

    try:
        yield fazer
    finally:
        for ensaio in vivos:
            ensaio.parado.bluez_de_pe = True
            ensaio.fechar()


@_nas_mesas
def test_a_volta_da_tela_sem_clique_nao_acorda_nada(montar, transportes):
    ensaio = montar(transportes)
    for _ in range(5):
        ensaio.tique()
    assert ensaio.parado.pedidos == 0


@_nas_mesas
def test_o_conectar_pede_a_ativacao_uma_vez_e_a_gaveta_abre_com_a_resposta(montar, transportes):
    ensaio = montar(transportes)
    antes = ensaio.moldes()
    assert 'data-painel="conectar"' in antes
    assert 'data-pulso="1"' in antes
    assert "escolher-adaptador" not in antes
    assert ensaio.gesto("conectar-aparelho") == {"armou": True}
    assert ensaio.parado.ativacoes == 1
    _ate(ensaio.dono.responde)
    assert ensaio.chips() == len(rm.HCIS)
    assert ensaio.gesto("conectar-aparelho") == {"armou": True}
    assert ensaio.parado.pedidos == 1


def test_a_ativacao_fica_no_diario_do_radio(montar, diario_radio):
    ensaio = montar()
    ensaio.tique()
    ensaio.gesto("conectar-aparelho")
    linhas = [json.loads(linha) for linha in _texto(diario_radio).splitlines()]
    assert [(linha.get("chamada"), linha.get("quem")) for linha in linhas
            if linha.get("chamada") == bd.ACORDAR] == [(bd.ACORDAR, "tela")]


@pytest.mark.parametrize("atraso_s", [0.0, 0.3], ids=["sem-atraso", "atraso-de-0.3s"])
@_nas_mesas
def test_o_procurar_acorda_e_liga_a_busca_no_adaptador_que_chegou(
    montar, a08_radio, monkeypatch,
    transportes, atraso_s
):
    monkeypatch.setattr(a08_radio, "PRAZO_DOS_ADAPTADORES_S", TETO_S * 3)
    ensaio = montar(transportes)
    if atraso_s:
        central = ensaio.central
        no_fio, pela_chave = central._no_fio, central._pela_chave
        chamador = {}

        def no_fio_do_chamador(*args: Any, **kwargs: Any):
            chamador["fio"] = threading.get_ident()
            return no_fio(*args, **kwargs)

        def pela_chave_depois_da_demora(chave):
            if chamador.get("fio") == threading.get_ident():
                chamador.clear()
                time.sleep(atraso_s)
            return pela_chave(chave)

        monkeypatch.setattr(central, "_no_fio", no_fio_do_chamador)
        monkeypatch.setattr(central, "_pela_chave", pela_chave_depois_da_demora)
    ensaio.tique()
    assert ensaio.a08._CENA_NA_TELA["destino_do_conectar"] == ""
    parar = threading.Event()

    def voltas_da_tela():
        while not parar.wait(0.02):
            ensaio.tique()

    tela = threading.Thread(target=voltas_da_tela, daemon=True)
    tela.start()
    comeco = time.monotonic()
    try:
        assert ensaio.gesto("radio-procurar") == {"armou": True}
    finally:
        parar.set()
        tela.join(5.0)
    assert time.monotonic() - comeco < TETO_S
    assert ensaio.parado.ativacoes == 1
    pedidos = [p for m, p in ensaio.ponte.chamadas if m == "radio.busca.set"]
    assert len(pedidos) == 1
    assert pedidos[0]["ligada"] is True
    assert pedidos[0]["destino"] in {id_da_tela(e) for e in rm.HCIS}


class JanelaQueNaoAbre:
    def abrir_a_janela(self):
        return "recusada"

    def candidatos(self):
        return ()

    def parear(self, endereco):
        raise AssertionError(f"a janela que não abriu não pareia {endereco}")

    def fechar(self):
        return None


@_nas_mesas
def test_a_busca_de_antes_nao_responde_pelo_procurar_cuja_janela_nao_abriu(
    montar, monkeypatch,
    transportes
):
    ensaio = montar(transportes)
    ensaio.parado.chamar(bd.BARRAMENTO_DBUS, "", "", bd.ACORDAR, "su", (bd.SERVICO, 0), espera=1.0)
    _ate(lambda: ensaio.dono.responde() and ensaio.dono.adaptadores())
    central = ensaio.central
    assert central.ligar_a_busca(True)["status"] == "ok"
    ensaio.esperar_a_central()
    assert central._busca_publicada() is None
    monkeypatch.setattr(central, "_abrir_janela", lambda *_args: JanelaQueNaoAbre())
    resposta = central.ligar_a_busca(True)
    assert resposta["status"] != "ok"
    assert resposta["busca"] is None


def test_desligar_a_busca_nao_acorda(montar, a08_radio):
    ensaio = montar()
    ensaio.tique()
    a08_radio._CENA_NA_TELA["procurando"] = a08_radio.PROCURAR_LIGADO
    assert ensaio.gesto("radio-procurar") == {"armou": True}
    assert ensaio.parado.pedidos == 0
    assert [p["ligada"] for m, p in ensaio.ponte.chamadas if m == "radio.busca.set"] == [False]


O_ARRASTO = r"""(function(quem, destino, pelo_nome){
  var l = document.querySelector('.radio .linha[data-id="' + quem + '"]'), nome = l.querySelector('input.nome');
  var dado = {}, dt = {setData: function(t, v){ dado[t] = v; }, getData: function(t){ return dado[t] || ''; }};
  function manda(t, el){
    var e = new Event(t, {bubbles: true, cancelable: true});
    e.dataTransfer = dt; el.dispatchEvent(e); return e.defaultPrevented;
  }
  var de = pelo_nome ? nome : l, lugar = document.querySelector('.radio .lugar[data-id="' + destino + '"]');
  manda('mousedown', de); de.focus();
  if(!manda('dragstart', de)){ manda('dragover', lugar); manda('drop', lugar); }
  var sim = document.getElementById('rd-pergunta-sim'), vai = [sim.dataset.alvo, sim.dataset.destino];
  document.getElementById('rd-pergunta-nao').click();
  l.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true, cancelable: true}));
  var painel = document.getElementById('rd-painel'), pela_tecla = painel.getAttribute('data-tipo');
  var parou = 0;
  window.__hef.ouvindo = true;
  document.addEventListener('click', function(ev){ if(ev.target.dataset.modo === 'parar') parou++; }, true);
  document.getElementById('rd-b-conectar').click();
  document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape'}));
  return JSON.stringify({vai: vai, pela_tecla: pela_tecla, parou: parou});
})"""


@pytest.mark.parametrize("procura", [False, True], ids=["livre", "procurando"])
@pytest.mark.parametrize("quantos", [1, 2, 3, 4])
def test_o_controle_se_arrasta_com_a_procura_ligada(diario_radio, a08_radio, monkeypatch, quantos, procura):
    _a_08()
    mundo, relogio = rm.RadioDeMentira(), rm.Relogio()
    for quem in QUATRO[:quantos]:
        mundo.pareado(SALA, quem)
    ensaio = Ensaio(a08_radio, monkeypatch, mundo, relogio)
    relogio.durante = lambda: time.sleep(0.1)
    try:
        ensaio.tique()
        if procura:
            ensaio.gesto("conectar-aparelho")
        campos = {k: v for k, v in ensaio.tique().items() if isinstance(v, (str, list))}
        cena = a08_radio._CENA_NA_TELA
        assert cena["procurando"] == (cx.PROCURAR_LIGADO if procura else cx.PROCURAR_DESLIGADO)
        quem = next(a["id"] for a in cena["aparelhos"] if rm.uniq(QUATRO[quantos - 1]) in a["id"].lower())
        passo = json.dumps([quem, _id(VARANDA), quantos % 2 == 0])[1:-1]
        lido = _no_webkit(PAGINA_aprovado, VISTA, [f"({APLICAR})({json.dumps(campos)}); {O_ARRASTO}({passo})"])[0]
        assert lido == {"vai": [quem, _id(VARANDA)], "pela_tecla": "para-onde", "parou": 1}
        assert (ensaio.central.publicar()["busca"] is not None) == procura
        ensaio.gesto("confirmar-mudanca", alvo=quem, destino=_id(VARANDA))
        relogio.durante = lambda: time.sleep(0.005)
        indo = ensaio.central.movimento_de(QUATRO[quantos - 1])
        assert indo is not None and _id(indo.destino) == _id(VARANDA)
        ensaio.esperar_a_central()
        assert mundo.metodos("StartDiscovery")[-1][0] == rm.HCIS[VARANDA]
        ensaio.tique()
        ensaio.gesto("conectar-aparelho")
        ensaio.gesto("radio-procurar", modo="parar")
        assert ensaio.central.publicar()["busca"] is None
    finally:
        ensaio.fechar()


def test_o_aparelho_sem_hidraw_toma_a_vez_da_procura_e_fechar_nao_derruba_quem_pareia(mesa_lista, relogio):
    mundo, dono, central = mesa_lista(1)
    mundo.pareado(SALA, TECLADO, classe=rm.CLASSE_DE_TECLADO, hid=False)
    dono._fotografar()
    relogio.durante = lambda: time.sleep(0.005)
    assert central.ligar_a_busca(True, QUARTO)["status"] == "ok"
    indo = central.comecar_a_mover(TECLADO, QUARTO)
    assert (indo.aparelho, indo.estado) == (TECLADO, cr.ESPERANDO)
    central.fechar(espera=5.0)

    _mundo2, _dono2, outra = mesa_lista(1)
    outra._guardar(cr.Movimento(VERDE, QUARTO, cr.ESPERANDO, cr.PASSO_PAREANDO))
    outra._janela_da_busca = janela = unittest.mock.Mock()
    assert outra.ligar_a_busca(False) == {"status": "ok", "busca": None}
    janela.fechar.assert_not_called()


@pytest.mark.parametrize("gesto", ["conectar-aparelho", "radio-procurar"])
@_nas_mesas
def test_a_ativacao_que_falha_diz_na_linha_e_o_clique_tenta_de_novo(
    montar, a08_radio, gesto, transportes
):
    ensaio = montar(transportes, quebrado=True)
    ensaio.tique()
    with pytest.raises(RuntimeError, match=a08_radio.BLUETOOTH_NAO_LIGOU):
        ensaio.gesto(gesto)
    assert ensaio.parado.ativacoes == 1
    moldes = ensaio.moldes()
    assert a08_radio.BLUETOOTH_NAO_LIGOU in moldes
    assert 'data-pulso="1"' not in moldes
    with pytest.raises(RuntimeError, match=a08_radio.BLUETOOTH_NAO_LIGOU):
        ensaio.gesto(gesto)
    assert ensaio.parado.ativacoes == 2


def test_o_radio_que_volta_por_fora_limpa_a_linha(montar, a08_radio):
    ensaio = montar(quebrado=True)
    ensaio.tique()
    with pytest.raises(RuntimeError):
        ensaio.gesto("conectar-aparelho")
    ensaio.parado.quebrado = False
    ensaio.parado.chamar(bd.BARRAMENTO_DBUS, "", "", bd.ACORDAR, "su", (bd.SERVICO, 0), espera=1.0)
    _ate(ensaio.dono.responde)
    assert a08_radio.BLUETOOTH_NAO_LIGOU not in ensaio.moldes()


def test_ligou_sem_adaptador_a_gaveta_espera_e_depois_diz(montar, a08_radio, monkeypatch):
    ensaio = montar(com_adaptador=False)
    ensaio.tique()
    ensaio.gesto("conectar-aparelho")
    _ate(ensaio.dono.responde)
    assert 'data-pulso="1"' in ensaio.moldes()
    monkeypatch.setattr(a08_radio, "PRAZO_DOS_ADAPTADORES_S", 0.0)
    moldes = ensaio.moldes()
    assert a08_radio.NENHUM_ADAPTADOR in moldes
    assert 'data-pulso="1"' not in moldes


@pytest.mark.parametrize("com_o_kernel", [False, True], ids=["sem-adaptador", "com-o-do-kernel"])
def test_o_bluetooth_que_ligou_e_caiu_nao_deixa_o_pulso_para_sempre(
    montar, a08_radio, monkeypatch,
    com_o_kernel
):
    ensaio = montar(("usb", "bt"), com_adaptador=False)
    ensaio.ar = {SALA: {"canais_evitados": []}} if com_o_kernel else {}
    ensaio.tique()
    ensaio.gesto("conectar-aparelho")
    monkeypatch.setattr(a08_radio, "_ler_se_o_radio_parou", lambda: True)
    assert 'data-pulso="1"' in ensaio.moldes()
    monkeypatch.setattr(a08_radio, "PRAZO_DOS_ADAPTADORES_S", 0.0)
    moldes = ensaio.moldes()
    assert a08_radio.BLUETOOTH_NAO_LIGOU in moldes
    assert 'data-pulso="1"' not in moldes


def test_o_clique_que_acorda_manda_a_proxima_volta_reler(montar):
    ensaio = montar()
    for chave in ("bluez", "bluez-parado"):
        em_fundo.em_fundo(chave, lambda: "antes", 999.0)
    ensaio.gesto("conectar-aparelho")
    for chave in ("bluez", "bluez-parado"):
        assert em_fundo.em_fundo(chave, lambda: "depois", 999.0) == "depois"


def test_o_clique_novo_troca_a_frase_da_falha_pelo_pulso(montar, a08_radio):
    ensaio = montar(quebrado=True)
    ensaio.tique()
    with pytest.raises(RuntimeError):
        ensaio.gesto("conectar-aparelho")
    assert a08_radio._a_resposta_do_acordar(True, False) == {"frase": a08_radio.BLUETOOTH_NAO_LIGOU}
    ensaio.parado.quebrado = False
    ensaio.gesto("conectar-aparelho")
    assert a08_radio._a_resposta_do_acordar(True, False) == {"pulso": True}


def test_o_adaptador_que_chegou_encerra_a_espera_do_clique(montar, a08_radio, monkeypatch):
    ensaio = montar()
    ensaio.tique()
    ensaio.gesto("conectar-aparelho")
    _ate(ensaio.dono.responde)
    assert ensaio.chips() == len(rm.HCIS)
    monkeypatch.setattr(a08_radio, "PRAZO_DOS_ADAPTADORES_S", 0.0)
    monkeypatch.setattr(a08_radio, "_ler_se_o_radio_parou", lambda: True)
    assert a08_radio.BLUETOOTH_NAO_LIGOU not in ensaio.moldes()


def test_sem_o_servico_na_tela_o_procurar_recusa_sem_acordar(montar, a08_radio):
    ensaio = montar()
    ensaio.tique()
    a08_radio._CENA_NA_TELA["procurando"] = a08_radio.TRAVESSAO_DO_PROCURAR
    with pytest.raises(RuntimeError, match=a08_radio.PROCURAR_RECUSA):
        ensaio.gesto("radio-procurar")
    assert ensaio.parado.pedidos == 0


def test_com_o_adaptador_do_kernel_na_tela_o_clique_acorda_do_mesmo_jeito(montar, a08_radio):
    ensaio = montar(("usb", "bt"))
    ensaio.ar = {SALA: {"canais_evitados": []}}
    ensaio.tique()
    assert a08_radio._CENA_NA_TELA["lugares"]
    ensaio.gesto("conectar-aparelho")
    assert ensaio.parado.ativacoes == 1


@pytest.mark.parametrize("pedido", [
    lambda a08_radio, p: a08_radio._mover(p, VERMELHO, id_da_tela(SALA)),
    lambda a08_radio, p: a08_radio._ligar_a_busca(p, True, id_da_tela(SALA)),
], ids=["mover", "busca"])
def test_todo_caminho_ate_o_radio_acorda_antes_de_pedir(montar, a08_radio, pedido):
    ensaio = montar()
    ensaio.tique()
    ordem = []

    class Ponte:
        def resultado(self, metodo, **_params: Any):
            ordem.append(f"{metodo}, ativações: {ensaio.parado.ativacoes}")
            return {"status": "recusado"}

    with pytest.raises(RuntimeError):
        pedido(a08_radio, Ponte())
    assert ordem and ordem[0].endswith("ativações: 1")


def test_com_o_bluez_de_pe_o_clique_nao_pede_nada(diario_radio, a08_radio, monkeypatch):
    relogio = rm.Relogio()
    mundo = MundoParado()
    mundo.bluez_de_pe = True
    mundo.pareado(SALA, VERMELHO)
    mundo.pareado(SALA, AZUL)
    ensaio = EnsaioParado(a08_radio, monkeypatch, mundo, relogio)
    try:
        ensaio.tique()
        assert ensaio.gesto("conectar-aparelho") == {"armou": True}
        assert mundo.pedidos == 0
    finally:
        ensaio.fechar()


@pytest.fixture
def banca(tmp_path, monkeypatch):
    preparar_o_diario(tmp_path, monkeypatch)
    viva = Banca(tmp_path)
    monkeypatch.setenv("PATH", f"{viva.binarios}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(bd, "a_suite_esta_rodando", lambda: False)
    monkeypatch.setattr(bd, "fake_mode_enabled", lambda: False)
    try:
        yield viva
    finally:
        viva.fechar()


def _o_ativador_toma_o_nome(banca):
    script = banca.pasta / "bluetoothd.py"
    _gravar(script, _O_BLUETOOTHD.format(raiz=str(RAIZ_radio)))
    _gravar(banca.pasta / "ativador.sh", f'#!/bin/sh\necho ativado >> "{banca.marca}"\nexec "{sys.executable}" "{script}"\n')


def _gio(banca):
    barramento = bd.BarramentoGio(banca.endereco)
    assert barramento.abrir()
    dono = bd.DonoVivo(barramento)
    assert dono.ligar()
    return dono, barramento


@_ha_o_barramento
def test_pelo_busctl_a_pergunta_nao_ativa_e_o_acordar_ativa_uma_vez(banca):
    _o_ativador_toma_o_nome(banca)
    leitor = bd.PeloBusctl()
    assert not leitor.responde()
    assert banca.ativacoes() == 0
    assert leitor.acordar(quem="tela").feita
    assert banca.ativacoes() == 1
    assert leitor.responde()
    assert leitor.acordar(quem="tela").feita
    assert banca.ativacoes() == 1


@_ha_o_barramento
def test_pelo_gio_o_acordar_vai_sem_tocar_no_org_bluez_e_o_dono_percebe(banca):
    pytest.importorskip("gi")
    _o_ativador_toma_o_nome(banca)
    dono, barramento = _gio(banca)
    try:
        assert not dono.responde()
        assert banca.ativacoes() == 0
        assert dono.acordar(quem="tela").feita
        assert banca.ativacoes() == 1
        _ate(lambda: barramento.dono_do_nome(bd.SERVICO))
    finally:
        barramento.fechar()


@_ha_o_barramento
@pytest.mark.parametrize("pelo", ["busctl", "gio"])
def test_a_ativacao_que_o_sistema_recusa_volta_como_nao_feita(banca, pelo):
    if pelo == "busctl":
        assert not bd.PeloBusctl().acordar(quem="tela", espera=TETO_S).feita
    else:
        pytest.importorskip("gi")
        dono, barramento = _gio(banca)
        try:
            assert not dono.acordar(quem="tela", espera=TETO_S).feita
        finally:
            barramento.fechar()
    assert banca.ativacoes() == 1


@_ha_o_barramento
def test_a_leitura_da_tela_ve_o_radio_parado_sem_o_ativar(banca, monkeypatch, a08_radio):
    _o_ativador_toma_o_nome(banca)
    leitor = bd.PeloBusctl()
    monkeypatch.setattr(bd, "dono", lambda: leitor)
    for _ in range(3):
        assert a08_radio._ler_se_o_radio_parou() is True
    assert banca.ativacoes() == 0
    assert leitor.acordar(quem="tela").feita
    assert a08_radio._ler_se_o_radio_parou() is False


def test_sob_a_suite_a_leitura_da_tela_nao_olha_o_sistema(a08_radio):
    assert a08_radio._ler_se_o_radio_parou() is None
    assert a08_radio._acordar_o_radio() is False


def test_a_suite_nao_acorda_o_bluez_da_maquina(tmp_path):
    feito = bd.PeloBusctl().acordar(quem="tela")
    assert not feito.feita
    assert feito.erro == bd.RECUSA_DA_SUITE


TETO_S_fio = 0.05


SONO_S = 6.0


TETO_DO_PACOTE_S = 1.0


class Portao:
    def __init__(self, ler):
        self._ler = ler
        self._aberto = threading.Event()
        self._aberto.set()
        self.entrou = threading.Event()
        self._conta = threading.Lock()
        self.leituras = 0

    def segurar(self):
        self.entrou.clear()
        self._aberto.clear()

    def soltar(self):
        self._aberto.set()

    def __call__(self):
        with self._conta:
            self.leituras += 1
        self.entrou.set()
        self._aberto.wait(SONO_S)
        return self._ler()


def _pac():
    return a08_conexoes


def _esperar(pergunta, prazo=3.0):
    fim = time.monotonic() + prazo
    while True:
        resposta = pergunta()
        if resposta or time.monotonic() > fim:
            return resposta
        time.sleep(0.01)


def _medir(chamar, vezes=10, teto=TETO_S_fio):
    custos, ultimo = [], None
    for _ in range(vezes):
        t0 = time.perf_counter()
        ultimo = chamar()
        custos.append(time.perf_counter() - t0)
        if custos[-1] >= teto:
            break
    return custos, ultimo


def _pousou(dono):
    return _esperar(lambda: not dono._voo.no_ar())


@pytest.fixture
def gabinete(tmp_path):
    return Gabinete(tmp_path / "sys", BOOT_1)


def _fluxo_fio(gabinete, portao):
    return ee.MapearAsPortas(
        ler=portao, entradas=gabinete.entradas, storm={}, adaptadores=lambda: ()
    )


def test_o_tique_do_mapear_volta_na_hora_com_o_sys_preso(gabinete, disco, monkeypatch):
    pac = _pac()
    gabinete.plugar(1, "5", DUALSENSE)
    portao = Portao(gabinete.ler)
    fluxo = _fluxo_fio(gabinete, portao)
    monkeypatch.setattr(pac, "_o_mapa", lambda: fluxo)
    monkeypatch.setattr(pac, "_LOGICA", None)
    pac.campos_do_mapear({"estado": "parado", "portas": []})

    portao.segurar()
    try:
        pac.mapear_comecar(None, {}, None)
        assert portao.leituras == 0
        custos, campos = _medir(pac.campos_do_mapear)
        assert max(custos) < TETO_S_fio
        assert campos["mapear-diz"] == pac.MAPEAR_DIZ["procurando"]
        assert campos["mapear-estado"] == "esperando"
        assert "Entrada" not in campos["mapear-porta"] + campos["mapear-lista"]
        assert portao.entrou.wait(2)
        assert portao.leituras == 1
    finally:
        portao.soltar()

    campos = _esperar(lambda: (c := pac.campos_do_mapear())["mapear-estado"] == "porta" and c)
    assert campos
    assert "Entrada" in campos["mapear-porta"]
    assert campos["mapear-diz"] == pac.MAPEAR_DIZ["porta"]
    fluxo.parar()
    assert _pousou(fluxo)


@pytest.mark.parametrize("gesto", ["olhar", "estado", "gravar"])
def test_terminar_nao_espera_o_sys(gabinete, disco, gesto):
    gabinete.plugar(1, "5", DUALSENSE)
    portao = Portao(gabinete.ler)
    fluxo = _fluxo_fio(gabinete, portao)
    assert fluxo.comecar()["estado"] == ee.NA_PORTA

    def ler_preso():
        if gesto == "gravar":
            fluxo.gravar(nome="Frente", lugar=ee.LUGAR_FRENTE)
        else:
            getattr(fluxo, gesto)()

    portao.segurar()
    fio = threading.Thread(target=ler_preso, daemon=True)
    fio.start()
    try:
        assert portao.entrou.wait(2)
        t0 = time.perf_counter()
        fluxo.parar()
        custo = time.perf_counter() - t0
        assert custo < TETO_S_fio
    finally:
        portao.soltar()
        fio.join(SONO_S)
    assert fluxo.foto_sem_esperar()["estado"] == ee.PARADO
    documento = carregar_maquina()
    do_usuario = entrada_do_lugar(documento, lugar_de(PCI_A, "5"))
    if gesto == "gravar":
        assert do_usuario is not None
        assert ee.nome_da_entrada(do_usuario, maquina=documento) == "Frente"
    else:
        assert do_usuario is None


def test_o_tique_da_cerimonia_volta_na_hora_com_o_sys_preso(gabinete, disco, monkeypatch):
    pac = _pac()
    gabinete.plugar(1, "3", TECLADO_DO_FIO)
    portao = Portao(gabinete.ler)
    laco = ee.LacoDaEntrada(ler=portao, entradas=gabinete.entradas)
    monkeypatch.setattr(pac, "_laco", lambda: laco)
    assert laco.comecar()["estado"] == ee.SENTADA
    pac._campos_da_cerimonia()
    assert _pousou(laco)

    antes = portao.leituras
    portao.segurar()
    try:
        custos, campos = _medir(pac._campos_da_cerimonia)
        assert max(custos) < TETO_S_fio
        assert campos["entrada-tela"] == ee.TELAS[ee.SENTADA]
        assert portao.entrou.wait(2)
        assert portao.leituras == antes + 1
    finally:
        portao.soltar()
    laco.parar()
    assert _pousou(laco)


def test_a_cerimonia_fecha_sem_esperar_o_sys(gabinete, disco):
    gabinete.plugar(1, "3", TECLADO_DO_FIO)
    portao = Portao(gabinete.ler)
    laco = ee.LacoDaEntrada(ler=portao, entradas=gabinete.entradas)
    assert laco.comecar()["estado"] == ee.SENTADA

    portao.segurar()
    fio = threading.Thread(target=laco.olhar, daemon=True)
    fio.start()
    try:
        assert portao.entrou.wait(2)
        t0 = time.perf_counter()
        laco.parar()
        custo = time.perf_counter() - t0
        assert custo < TETO_S_fio
    finally:
        portao.soltar()
        fio.join(SONO_S)
    assert laco.foto_sem_esperar()["estado"] == ee.PARADO


def _fundo_limpo(monkeypatch):
    for nome, valor in (("LER_NA_HORA", False), ("_FUNDO", {}), ("_FUNDO_EM_VOO", set()),
                        ("_VOO_DESDE", {}), ("_GERACAO", {})):
        monkeypatch.setattr(em_fundo, nome, valor)


def test_o_censo_da_aba_nao_e_lido_no_fio_da_janela(gabinete, monkeypatch):
    pac = _pac()

    lido = gabinete.ler()
    assert isinstance(lido, Censo) and lido.aparelhos
    portao = Portao(lambda: lido)
    monkeypatch.setattr(censo_do_barramento, "ler_o_barramento", lambda *_a, **_k: portao())
    monkeypatch.setattr(pac, "_CENSO", None)
    _fundo_limpo(monkeypatch)

    portao.segurar()
    try:
        custos, visto = _medir(pac._censo)
        assert max(custos) < TETO_S_fio
        assert visto is None
        assert portao.entrou.wait(2) and portao.leituras == 1
    finally:
        portao.soltar()
    assert _esperar(lambda: pac._censo() is lido)
    assert _esperar(lambda: "censo" not in em_fundo._FUNDO_EM_VOO)


def test_a_mesa_se_rele_so_se_o_barramento_muda(gabinete, tmp_path, monkeypatch):
    usb, bt = gabinete.lista, tmp_path / "bt"
    portao = Portao(lambda: os.listdir(usb))
    _fundo_limpo(monkeypatch)
    troca = monkeypatch.setattr
    troca("hefesto_dualsense4unix.integrations.mesa_de_radio.ler_a_mesa", portao)
    troca(cx, "_MESA_DO_RADIO", None)
    troca(cx, "PASTAS_DO_SELO", (usb, tmp_path))
    troca(cx, "_ler_o_censo_agora", list)
    ler = cx._mesa_do_radio

    def leu(vezes):
        assert _esperar(lambda: ler() and not em_fundo._FUNDO_EM_VOO)
        assert portao.leituras == vezes
        return ler()

    antes = leu(1)
    gabinete.plugar(1, "5", MOUSE)
    portao.segurar()
    assert ler() is antes and portao.entrou.wait(2)
    portao.soltar()
    assert "1-5" in leu(2)
    gabinete.tirar("1-5")
    assert "1-5" not in leu(3)
    bt.symlink_to(usb)
    leu(4)
    bt.rename(usb / "usb1")
    leu(5)


def test_a_leitura_que_passa_do_folego_esconde_a_porta_de_antes(gabinete, disco, monkeypatch):
    pac = _pac()
    monkeypatch.setattr(ee, "FOLEGO_DA_LEITURA_S", 0.05)
    gabinete.plugar(1, "5", DUALSENSE)
    portao = Portao(gabinete.ler)
    fluxo = _fluxo_fio(gabinete, portao)
    monkeypatch.setattr(pac, "_o_mapa", lambda: fluxo)
    assert fluxo.comecar()["estado"] == ee.NA_PORTA
    assert fluxo.gravar(nome="Frente de baixo", lugar=ee.LUGAR_FRENTE).gravou
    antes = pac.campos_do_mapear()
    assert antes["mapear-estado"] == "porta" and "Frente de baixo" in antes["mapear-lista"]
    assert _pousou(fluxo)

    portao.segurar()
    try:
        pac.campos_do_mapear()
        assert portao.entrou.wait(2)
        assert _esperar(lambda: fluxo._voo.demorando())
        campos = pac.campos_do_mapear()
        assert campos["mapear-diz"] == pac.MAPEAR_DIZ["procurando"]
        assert campos["mapear-porta"] == pac.html_da_porta_medida(None)
        assert campos["mapear-lista"] == antes["mapear-lista"]
    finally:
        portao.soltar()
    assert _esperar(lambda: pac.campos_do_mapear()["mapear-diz"] == pac.MAPEAR_DIZ["porta"])
    fluxo.parar()
    assert _pousou(fluxo)


def test_o_salvar_vai_para_onde_o_controle_esta(gabinete, disco):
    fluxo = ee.MapearAsPortas(
        ler=gabinete.ler, entradas=gabinete.entradas, storm={}, adaptadores=lambda: ()
    )
    fluxo.comecar()
    gabinete.plugar(1, "5", DUALSENSE)
    assert fluxo.olhar()["porta"]["aparelho"] == "1-5"
    assert fluxo.gravar(nome="Frente de baixo", lugar=ee.LUGAR_FRENTE).gravou

    gabinete.tirar("1-5")
    gabinete.plugar(1, "3", DUALSENSE)
    assert fluxo.gravar(nome="Frente de cima", lugar=ee.LUGAR_FRENTE).gravou

    documento = carregar_maquina()

    def nome_de(lugar):
        entrada = entrada_do_lugar(documento, lugar)
        return None if entrada is None else ee.nome_da_entrada(entrada, maquina=documento)

    assert nome_de(lugar_de(PCI_A, "5")) == "Frente de baixo"
    assert nome_de(lugar_de(PCI_A, "3")) == "Frente de cima"
    assert fluxo.foto_sem_esperar()["porta"]["aparelho"] == "1-3"
    fluxo.parar()


def _ctx_fio():
    p1, p2 = "aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02"
    mesa = [
        {"pref": "p1", "uniq": p1, "jogador": 1, "cor": "white", "nome": "White",
         "via": "USB", "transporte": "usb", "mascara": "DualSense"},
        {"pref": "p2", "uniq": p2, "jogador": 2, "cor": "galactic-purple",
         "nome": "Galactic Purple", "via": "BT", "transporte": "bt", "mascara": "DualSense"},
    ]
    conectados = [
        {"uniq": p1, "transport": "usb", "connected": True, "battery_pct": 100},
        {"uniq": p2, "transport": "bt", "connected": True, "battery_pct": 64},
    ]
    return Contexto(state={"controllers": conectados}, mesa=mesa, conectados=conectados, estados={})


def test_o_tique_inteiro_da_08_nao_espera_o_barramento(gabinete, disco, monkeypatch):
    pac = _pac()

    gabinete.plugar(1, "5", DUALSENSE)
    gabinete.plugar(1, "3", TECLADO_DO_FIO)
    portao = Portao(gabinete.ler)
    monkeypatch.setattr(censo_do_barramento, "ler_o_barramento", lambda *_a, **_k: portao())
    fluxo = ee.MapearAsPortas(entradas=gabinete.entradas, storm={}, adaptadores=lambda: ())
    laco = ee.LacoDaEntrada(entradas=gabinete.entradas)
    monkeypatch.setattr(pac, "_o_mapa", lambda: fluxo)
    monkeypatch.setattr(pac, "_laco", lambda: laco)
    monkeypatch.setattr(pac, "_LOGICA", None)
    monkeypatch.setattr(pac, "_EXAME_PEDIDO", True)
    _fundo_limpo(monkeypatch)
    monkeypatch.setattr(pac, "_CENSO", None)
    pac.pacote(_ctx_fio())
    assert _esperar(lambda: not em_fundo._FUNDO_EM_VOO, prazo=20.0)
    monkeypatch.setattr(pac, "_CENSO", None)
    assert laco.comecar()["estado"] == ee.SENTADA
    pac.mapear_comecar(None, {}, None)

    antes = portao.leituras
    portao.segurar()
    try:
        custos, _ = _medir(lambda: pac.pacote(_ctx_fio()), vezes=3, teto=TETO_DO_PACOTE_S)
        assert max(custos) < TETO_DO_PACOTE_S
        assert _esperar(lambda: portao.leituras - antes == 3)
    finally:
        portao.soltar()
    assert _esperar(lambda: "censo" not in em_fundo._FUNDO_EM_VOO)
    laco.parar()
    fluxo.parar()
    assert _pousou(laco) and _pousou(fluxo)


def test_a_leitura_de_antes_de_reabrir_nao_e_a_primeira_da_vez_nova(gabinete, disco):
    gabinete.plugar(1, "5", DUALSENSE)
    de_antes = [gabinete.ler()]
    portao = Portao(lambda: de_antes.pop() if de_antes else gabinete.ler())
    fluxo = _fluxo_fio(gabinete, portao)
    fluxo.abrir()
    portao.segurar()
    try:
        fluxo.foto_sem_esperar()
        assert portao.entrou.wait(2)
        fluxo.parar()
        gabinete.plugar(1, "3", DUALSENSE)
        fluxo.abrir()
    finally:
        portao.soltar()
    assert _pousou(fluxo)
    fluxo.foto_sem_esperar()
    assert _pousou(fluxo)
    foto = fluxo.foto_sem_esperar()
    assert not de_antes
    assert foto["estado"] == ee.ESPERANDO and foto["porta"] is None
    fluxo.parar()
    assert _pousou(fluxo)


def test_ja_chega_durante_o_comecar_nao_reabre_a_cerimonia(gabinete, disco):
    gabinete.plugar(1, "3", TECLADO_DO_FIO)
    portao = Portao(gabinete.ler)
    laco = ee.LacoDaEntrada(ler=portao, entradas=gabinete.entradas)
    portao.segurar()
    fio = threading.Thread(target=laco.comecar, daemon=True)
    fio.start()
    try:
        assert portao.entrou.wait(2)
        laco.parar()
    finally:
        portao.soltar()
        fio.join(SONO_S)
    assert laco.foto_sem_esperar()["estado"] == ee.PARADO


@pytest.mark.parametrize("depois", ["pular", "parar"])
def test_a_resposta_dada_antes_vale_para_a_pergunta_do_clique(gabinete, disco, depois):
    gabinete.plugar(1, "3", TECLADO_DO_FIO)
    gabinete.plugar(1, "4", MOUSE)
    portao = Portao(gabinete.ler)
    laco = ee.LacoDaEntrada(ler=portao, entradas=gabinete.entradas)
    foto = laco.comecar()
    assert (foto["pergunta"]["caminho"], foto["total"]) == ("1-3", 2)

    respostas = []
    portao.segurar()
    fio = threading.Thread(
        target=lambda: respostas.append(laco.responder(ee.FACE_FRENTE)), daemon=True)
    fio.start()
    try:
        assert portao.entrou.wait(2)
        getattr(laco, depois)()
    finally:
        portao.soltar()
        fio.join(SONO_S)
    assert respostas and respostas[0].gravou
    documento = carregar_maquina()
    teclado = entrada_do_lugar(documento, lugar_de(PCI_A, "3"))
    mouse = entrada_do_lugar(documento, lugar_de(PCI_A, "4"))
    assert teclado
    assert not mouse
    if depois == "pular":
        foto = laco.foto_sem_esperar()
        assert foto["pergunta"]["caminho"] == "1-4"
    laco.parar()


def test_o_salvar_antes_da_primeira_foto_nao_apaga_o_71(gabinete, disco):
    gabinete.plugar(1, "5", DUALSENSE)
    fluxo = ee.MapearAsPortas(
        ler=gabinete.ler, entradas=gabinete.entradas, storm={"1-5": 3},
        adaptadores=lambda: (),
    )
    fluxo.abrir()
    assert fluxo.gravar(nome="Frente de baixo", lugar=ee.LUGAR_FRENTE).gravou
    fluxo.foto_sem_esperar()
    assert _pousou(fluxo)
    porta = fluxo.foto_sem_esperar()["porta"]
    assert porta is not None and porta["storm"] == 3
    fluxo.parar()
    assert _pousou(fluxo)


sys.path.insert(0, str(RAIZ / "src"))


sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))


GABINETE_sete = {
    "faces": [{"nome": "Traseira", "portas": ["1", "2"], "perto": False,
               "alto": False},
              {"nome": "Frontal", "portas": ["3"], "perto": True,
               "alto": False}],
    "portas": {"1": {"caminho": None},
               "2": {"caminho": "3-1.1.4"},
               "3": {"caminho": None}},
}


UNIQ_RADIO = "aabbcc000001"


UNIQ_CABO = "aabbcc000002"


CONECTADOS = [
    {"uniq": UNIQ_RADIO, "index": 0, "transport": "bt", "connected": True,
     "player": 1, "player_slot": 1, "is_primary": True, "battery_pct": 95},
    {"uniq": UNIQ_CABO, "index": 1, "transport": "usb", "connected": True,
     "player": None, "player_slot": 2, "is_primary": False, "battery_pct": 95},
]


CEGO = {"controle": "p1", "texto": "Régua"}


DIRIGIDO: dict[str, dict[str, Any]] = {
    "escolher-aparelho": {"caminho": "3-1.1.4"},
    "escolher-entrada": {"entrada": "1"},
    "tirar-daqui": {"entrada": "2"},
    "nova-entrada": {"face": "0"},
    "nova-extensao": {"entrada": "2"},
    "nova-face": {"valor": "Lateral"},
}


DO_GABINETE = ("escolher-aparelho", "escolher-entrada", "tirar-daqui",
               "nova-entrada", "nova-extensao", "nova-face")


@pytest.fixture
def gabinete_de_ensaio(a08, monkeypatch):
    monkeypatch.setattr(a08, "_LOGICA",
                        LogicaDoMapa(MapaDaMesa.model_validate(GABINETE_sete)),
                        raising=False)


def _gesto_sete(pac, nome):
    fn = pac.gesto_da_pagina(PAGINA, nome)
    assert fn is not None
    return fn


def _ctx_sete(pac):
    return pac.Contexto(state={"active_profile": "regua"}, mesa=[],
                        conectados=CONECTADOS, estados={})


@_com_gabinete_de_ensaio
@pytest.mark.parametrize("nome", DO_GABINETE)
def test_o_clique_sem_o_argumento_do_botao_recusa_dizendo(pac, nome):
    p = _Ponte()
    with pytest.raises((ValueError, RuntimeError)) as caiu:
        _gesto_sete(pac, nome)(_ctx_sete(pac), dict(CEGO), p)

    frase = str(caiu.value).strip()
    assert len(frase) >= 20
    assert p.chamadas == []


@_com_gabinete_de_ensaio
def test_escolher_aparelho_guarda_na_mao_e_nao_fala_com_o_daemon(pac, a08):
    p = _Ponte()
    _gesto_sete(pac, "escolher-aparelho")(
        _ctx_sete(pac), {**CEGO, **DIRIGIDO["escolher-aparelho"]}, p)

    assert a08._LOGICA.escolhido == "3-1.1.4"
    assert p.chamadas == []


@_com_gabinete_de_ensaio
@pytest.mark.parametrize("nome", ["tirar-daqui", "nova-entrada",
                                  "nova-extensao", "nova-face"])
def test_os_quatro_que_gravam_mandam_o_gabinete_inteiro(pac, nome):
    p = _Ponte()
    _gesto_sete(pac, nome)(_ctx_sete(pac), {**CEGO, **DIRIGIDO[nome]}, p)

    assert [c[0] for c in p.chamadas] == ["machine_declare"]
    documento = p.chamadas[0][1][0]
    assert set(documento) == {"mapa"}
    assert documento["mapa"]["faces"]


@_com_gabinete_de_ensaio
def test_o_gesto_de_dois_tempos_grava_no_segundo(pac):
    p = _Ponte()
    _gesto_sete(pac, "escolher-aparelho")(_ctx_sete(pac), {**CEGO, "caminho": "3-1.1.4"}, p)
    assert p.chamadas == []

    _gesto_sete(pac, "escolher-entrada")(_ctx_sete(pac), {**CEGO, "entrada": "1"}, p)
    assert [c[0] for c in p.chamadas] == ["machine_declare"]
    portas = p.chamadas[0][1][0]["mapa"]["portas"]
    assert portas["1"]["caminho"] == "3-1.1.4"
    assert not portas["2"]["caminho"]


@_com_gabinete_de_ensaio
def test_escolher_entrada_sem_o_primeiro_tempo_recusa_dizendo(pac):
    p = _Ponte()
    with pytest.raises(RuntimeError) as caiu:
        _gesto_sete(pac, "escolher-entrada")(_ctx_sete(pac), {**CEGO, "entrada": "1"}, p)
    assert "dois tempos" in str(caiu.value)
    assert p.chamadas == []


@_com_gabinete_de_ensaio
@pytest.mark.parametrize("nome", DO_GABINETE)
def test_os_seis_do_gabinete_estao_declarados_sem_eco(a08, nome):
    assert nome in a08.SEM_ECO


@_com_gabinete_de_ensaio
def test_todo_sem_eco_desta_aba_tem_razao_escrita(a08):
    razoes = a08.RAZAO_DO_SEM_ECO
    assert set(a08.SEM_ECO) == set(razoes)
    mudos = [nome for nome, razao in razoes.items() if len(razao.split()) < 4]
    assert mudos == []


@_com_gabinete_de_ensaio
def test_nenhum_dos_sete_e_o_monte_c(pac, a08):
    mentirosos = []
    for nome in DO_GABINETE:
        p = _Ponte()
        try:
            _gesto_sete(pac, nome)(_ctx_sete(pac), {**CEGO, **DIRIGIDO[nome]}, p)
        except (ValueError, RuntimeError):
            continue
        if not p.chamadas and nome not in a08.SEM_ECO:
            mentirosos.append(nome)
    assert mentirosos == []


CHAVE_DO_DONGLE = "1a86:e429"


def _sem_mapa():
    return {}


def _ate_o_ponha(d, t0=0.0):
    d.iniciar(CHAVE_DO_DONGLE, t0)
    d.andar(t0 + 1, _sem_mapa, False)
    d.andar(t0 + 1 + rsf.ESPERA_ATE_O_MAPA_SOLTAR_S, _sem_mapa, False)
    assert d.passo == rsf.PASSO_PONHA
    return t0 + 1 + rsf.ESPERA_ATE_O_MAPA_SOLTAR_S


def _passos(logs):
    return [(e["de"], e["passo"], e["motivo"]) for e in logs if e["event"] == "descoberta_passo"]


def test_o_receptor_que_nao_volta_espera_longa_e_cancela_dizendo_por_que():
    import structlog

    d = rsf.Descoberta()
    t = _ate_o_ponha(d)
    with structlog.testing.capture_logs() as logs:
        d.andar(t + rsf.ESPERA_LONGA_S - 1, _sem_mapa, False)
        assert not d.longa
        d.andar(t + rsf.ESPERA_LONGA_S, _sem_mapa, False)
        assert d.longa and d.passo == rsf.PASSO_PONHA and d.ativa
        d.andar(t + rsf.ESPERA_DO_GESTO_S, _sem_mapa, False)
    assert (d.passo, d.chave, d.causa) == (rsf.PASSO_NADA, CHAVE_DO_DONGLE, rsf.CAUSA_NAO_VOLTOU)
    assert not d.longa and not d.ativa
    assert _passos(logs) == [(rsf.PASSO_PONHA, rsf.PASSO_PONHA, "espera longa"),
                             (rsf.PASSO_PONHA, rsf.PASSO_NADA, "prazo")]
    assert logs[-1]["causa"] == rsf.CAUSA_NAO_VOLTOU and logs[-1]["chave"] == CHAVE_DO_DONGLE


def test_o_receptor_que_nao_sai_cancela_com_a_causa_dele():
    d = rsf.Descoberta()
    d.iniciar(CHAVE_DO_DONGLE, 0.0)
    d.andar(rsf.ESPERA_LONGA_S, _sem_mapa, True)
    assert d.longa and d.passo == rsf.PASSO_TIRE
    d.andar(rsf.ESPERA_DO_GESTO_S, _sem_mapa, True)
    assert (d.passo, d.causa) == (rsf.PASSO_NADA, rsf.CAUSA_NAO_SAIU)


def test_o_botao_cancelar_nao_deixa_causa_e_o_recomeco_limpa_a_espera():
    d = rsf.Descoberta()
    t = _ate_o_ponha(d)
    d.andar(t + rsf.ESPERA_LONGA_S, _sem_mapa, False)
    d.cancelar(t + 30)
    assert (d.passo, d.causa, d.longa) == ("", "", False)
    d.iniciar(CHAVE_DO_DONGLE, 500.0)
    assert (d.passo, d.causa, d.longa, d.desde) == (rsf.PASSO_TIRE, "", False, 500.0)


def test_cada_troca_de_passo_vai_ao_diario_do_comeco_ao_fim():
    import structlog

    d = rsf.Descoberta()
    with structlog.testing.capture_logs() as logs:
        t = _ate_o_ponha(d)
        d.andar(t + 2, _sem_mapa, True)
        d.andar(t + 2 + rsf.ESPERA_ATE_O_MAPA_MUDAR_S, _sem_mapa, True)
    assert _passos(logs) == [
        ("", rsf.PASSO_TIRE, "gesto"),
        (rsf.PASSO_TIRE, rsf.PASSO_MEDINDO_SEM, "presença"),
        (rsf.PASSO_MEDINDO_SEM, rsf.PASSO_PONHA, "medida"),
        (rsf.PASSO_PONHA, rsf.PASSO_MEDINDO_COM, "presença"),
        (rsf.PASSO_MEDINDO_COM, rsf.PASSO_NADA, "medida"),
    ]
    assert all(e["chave"] == CHAVE_DO_DONGLE for e in logs if e["event"] == "descoberta_passo")
    assert [e["desde"] for e in logs if e["event"] == "descoberta_passo"][1:3] == [
        1.0, rsf.ESPERA_ATE_O_MAPA_SOLTAR_S]


def _no_ponha_na_tela(a08_lista, monkeypatch, radios):
    _montar(a08_lista, monkeypatch)
    mesa = Mesa(radios=radios)
    monkeypatch.setattr(a08_lista, "_mesa_do_radio", lambda recarregar=False: mesa)
    monkeypatch.setattr(a08_lista, "_WIFI_NO_GESTO", {})
    d = rsf.Descoberta()
    monkeypatch.setattr(a08_lista, "_DESCOBERTA", d)
    _ate_o_ponha(d, time.monotonic() - 100)
    return d


def test_o_receptor_que_volta_noutra_porta_anda_para_a_medida(a08_lista, monkeypatch):
    outra_porta = RadioUsb(no="/sys/bus/usb/devices/3-2", vid="1a86", pid="e429", busnum=3,
                           devpath="2")
    d = _no_ponha_na_tela(a08_lista, monkeypatch, (outra_porta,))
    _cena(a08_lista, _estado({}))
    assert d.passo == rsf.PASSO_MEDINDO_COM


def test_a_leitura_pendurada_passa_do_teto_e_nao_vale_o_valor_velho(a08_lista, monkeypatch):
    import structlog

    velho = RadioUsb(no="/sys/bus/usb/devices/1-4", vid="1a86", pid="e429", busnum=1, devpath="4")
    d = _no_ponha_na_tela(a08_lista, monkeypatch, (velho,))
    monkeypatch.setattr(em_fundo, "_FUNDO_EM_VOO", {"mesa-do-gesto"})
    monkeypatch.setattr(em_fundo, "_VOO_DESDE", {
        "mesa-do-gesto": time.monotonic() - a08_lista.TETO_DA_LEITURA_NO_GESTO_S - 1})
    with structlog.testing.capture_logs() as logs:
        _cena(a08_lista, _estado({}))
        _cena(a08_lista, _estado({}))
    assert d.passo == rsf.PASSO_PONHA
    pendurada = [e for e in logs if e["event"] == "descoberta_leitura_pendurada"]
    assert len(pendurada) == 1 and pendurada[0]["leitura"] == "mesa-do-gesto"
    assert em_fundo.pendurada("mesa-do-gesto", a08_lista.TETO_DA_LEITURA_NO_GESTO_S)
    em_fundo._VOO_DESDE["mesa-do-gesto"] = time.monotonic()
    assert em_fundo.pendurada("mesa-do-gesto", a08_lista.TETO_DA_LEITURA_NO_GESTO_S) is None
    em_fundo._FUNDO_EM_VOO.discard("mesa-do-gesto")
    _cena(a08_lista, _estado({}))
    assert d.passo == rsf.PASSO_MEDINDO_COM


def test_o_voo_que_pendura_tem_idade_e_some_quando_a_leitura_volta(monkeypatch):
    _fundo_limpo(monkeypatch)
    solta = threading.Event()
    assert em_fundo.em_fundo("pendura", lambda: solta.wait(5) and "lido", 0.0) is None
    try:
        assert _esperar(lambda: em_fundo.pendurada("pendura", 0.0))
        assert em_fundo.pendurada("pendura", 60.0) is None
    finally:
        solta.set()
    assert _esperar(lambda: "pendura" not in em_fundo._FUNDO_EM_VOO)
    assert em_fundo.pendurada("pendura", 0.0) is None and not em_fundo._VOO_DESDE


def _textos_da_lista(no):
    saida = set()
    for e in no.elts:
        for f in e.elts if isinstance(e, ast.Tuple | ast.List) else (e,):
            if isinstance(f, ast.Constant) and isinstance(f.value, str):
                saida.add(f.value)
    return saida


def test_os_tipos_de_radio_moram_numa_tupla_so():
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08

    dona = utils_maquina.TIPOS_DE_RADIO
    ids = tuple(t for t, _ in dona)
    respostas = (*dona, utils_maquina.RESPOSTA_NAO_SEI)
    assert dados_do_mapa.TIPOS_DO_APARELHO_NA_PAGINA is dona
    assert ids == ee.TIPOS_DECLARAVEIS_DO_APARELHO
    assert a08._tipos_de_radio() == ({r: t for t, r in respostas}, dict(respostas))
    assert list(a08._tipos_de_radio()[1]) == [
        "wifi", "teclado", "mouse", "controle", "volante", "fone", "caixa_de_som", "microfone",
        "webcam", "receptor", "celular", "relogio", "balanca", "pulseira", "pessoal", "outro",
        "nao_sei"]
    literal =get_args(utils_maquina.RadioDeclarado.model_fields["tipo"].annotation)[0]
    assert set(get_args(literal)) == set(ids)
    grade = {guarda for _r, guarda, _g in a08.TIPOS_DA_GRADE}
    assert grade == set(utils_maquina.TIPOS_DO_APARELHO)
    literal_bt = get_args(utils_maquina.AparelhoDeclarado.model_fields["tipo"].annotation)[0]
    assert set(get_args(literal_bt)) == set(utils_maquina.TIPOS_DO_APARELHO)
    raiz = pathlib.Path(__file__).resolve().parents[2] / "src"
    marcas = ({"wifi", "webcam", "caixa_de_som"}, {r for _t, r in dona if r != "Outro aparelho"})
    copias = sorted(
        f"{p.relative_to(raiz)}:{no.lineno}"
        for p in raiz.rglob("*.py") if p.name != "maquina.py"
        for no in ast.walk(ast.parse(_texto(p)))
        if isinstance(no, ast.Tuple | ast.List | ast.Set)
        and any(m <= _textos_da_lista(no) for m in marcas))
    assert copias == []


TIPOS_NA_PERGUNTA = ("Wi-Fi", "Teclado", "Mouse", "Controle", "Volante", "Fone", "Caixa de som",
                     "Microfone", "Webcam", "Receptor 2.4G", "Celular", "Relógio", "Balança",
                     "Pulseira", "Pessoal", "Outro aparelho", "Não sei")
GLIFO_NA_PERGUNTA = {"Controle": "ds", "Volante": "volante", "Microfone": "mic",
                     "Receptor 2.4G": "receptor", "Balança": "balanca", "Pulseira": "pulseira",
                     "Pessoal": "pessoal", "Outro aparelho": "cubo", "Não sei": "ajuda"}


def _botoes_da_grade(html):
    return re.findall(r'<button class="btn" data-gesto="vizinho-o-que-e" data-alvo="E1" '
                      r'value="([^"]+)"><svg class="i ?([^"]*)" aria-hidden="true">'
                      r'<use href="#rd-([^"]+)"/></svg><span>([^<]+)</span></button>', html)


def test_o_painel_o_que_e_traz_os_dezessete_tipos_na_ordem_com_o_glifo_de_cada_um():
    grade = cx.grade_do_o_que_e("E1")
    botoes = _botoes_da_grade(grade)
    assert [b[3] for b in botoes] == list(TIPOS_NA_PERGUNTA)
    assert {b[0]: b[3] for b in botoes} == dict((*utils_maquina.TIPOS_DE_RADIO,
                                                 utils_maquina.RESPOSTA_NAO_SEI))
    glifos = {rotulo: glifo for _valor, _classe, glifo, rotulo in botoes}
    assert {k: glifos[k] for k in GLIFO_NA_PERGUNTA} == GLIFO_NA_PERGUNTA
    assert [c for v, c, _g, _r in botoes if c] == ["ds"] and botoes[3][3] == "Controle"
    assert len(set(glifos.values())) == len(glifos)
    pagina = _texto(PAGINA_aprovado)
    assert grade in pagina
    assert [g for g in glifos.values() if f'<symbol id="rd-{g}"' not in pagina] == []


def test_o_tipo_do_radio_viaja_pelo_identificador_com_o_texto_trocado(pac, a08, um_vizinho):
    assert _sem_identificador(_desenho("08-conexoes.html")) == []
    falsa = _na_lingua_falsa(cx.grade_do_o_que_e("3554:fa09"))
    assert "«Wi-Fi»" in falsa and _sem_identificador(falsa) == []
    mandados = re.findall(r'<button[^>]*value="([^"]+)"', falsa)
    ponte = _Ponte()
    for valor in mandados:
        _clicar(pac, a08, ponte, valor)
    gravados = [d["mesa"]["radios"]["3554:fa09"]["tipo"] for d in _declarou(ponte)]
    assert gravados == [*(t for t in mandados[:-1]), None] and mandados[-1] == "nao_sei"
    assert set(mandados[:-1]) == {t for t, _r in utils_maquina.TIPOS_DE_RADIO}
    with pytest.raises(ValueError, match="não é uma das respostas"):
        _clicar(pac, a08, ponte, "Webcam")


class _Anotador:
    def __init__(self):
        self.ditos = []

    def responder(self, face):
        self.ditos.append(face)
        return SimpleNamespace(gravou=True)

    def gravar(self, *, nome=None, lugar=None):
        self.ditos.append(lugar)

    def anotar_sem_resposta(self, *, nome=None, lugar=None):
        self.ditos.append(lugar)
        return SimpleNamespace(gravou=True)


def test_a_face_e_o_lugar_da_entrada_viajam_pelo_identificador(a08, monkeypatch):
    anotador = _Anotador()
    monkeypatch.setattr(a08, "_laco", lambda: anotador)
    monkeypatch.setattr(a08, "_o_mapa", lambda: anotador)
    monkeypatch.setattr(a08, "_reler_a_declaracao", lambda: None)
    falsa = _na_lingua_falsa(_desenho("08-conexoes.html"))
    faces = re.findall(r'<button[^>]*data-gesto="entrada-face"[^>]*value="([^"]+)"', falsa)
    lugares = _o_que_cada_opcao_manda(
        re.search(r'<select data-linha="lugar">(.*?)</select>', falsa, re.S).group(1))
    assert faces == ["frente", "atras", "hub", "escrivaninha"] and lugares[0] == ""
    from hefesto_dualsense4unix.interface import primeiros_passos

    assert _o_que_cada_opcao_manda(_na_lingua_falsa(primeiros_passos._opcoes_do_lugar())) == lugares
    for face in faces:
        a08.entrada_face(None, {"valor": face}, None)
    for lugar in lugares:
        a08.mapear_gravar(None, {"forma": {"lugar": lugar}}, None)
    assert anotador.ditos == [*ee.FACES, None, *ee.LUGARES_DA_PORTA]
    from hefesto_dualsense4unix.interface.pacotes import primeiros_passos as passos

    monkeypatch.setattr(ee, "o_mapa", lambda: anotador)
    monkeypatch.setattr(passos, "_repintar", lambda: None)
    monkeypatch.setitem(passos.TELA, "calada", True)
    del anotador.ditos[:]
    for lugar in lugares:
        passos.anotar_entrada(None, {"forma": {"lugar": lugar}}, None)
    assert anotador.ditos == [None, *ee.LUGARES_DA_PORTA]
    for gesto, carga in ((a08.entrada_face, {"valor": ee.FACE_ATRAS}),
                         (a08.entrada_face, {"valor": "topo"}),
                         (a08.mapear_gravar, {"forma": {"lugar": ee.LUGAR_TOPO}}),
                         (passos.anotar_entrada, {"forma": {"lugar": ee.LUGAR_TOPO}})):
        with pytest.raises(ValueError, match="não é um lugar do gabinete"):
            gesto(None, carga, None)


def test_o_tipo_novo_grava_e_a_declaracao_o_aceita(pac, a08, um_vizinho):
    ponte = _Ponte()
    _clicar(pac, a08, ponte, "pessoal")
    _clicar(pac, a08, ponte, "outro")
    _clicar(pac, a08, ponte, "receptor")
    assert [d["mesa"]["radios"]["3554:fa09"]["tipo"] for d in _declarou(ponte)] == [
        "pessoal", "outro", "receptor"]
    for tipo, _rotulo in utils_maquina.TIPOS_DE_RADIO:
        assert utils_maquina.RadioDeclarado(tipo=tipo).tipo == tipo


def test_o_outro_aparelho_usa_o_cubo_e_o_nao_sei_o_ponto_de_interrogacao():
    a08 = cx
    assert (a08.glifo_do_tipo("outro"), a08.glifo_do_tipo("nao_sei"), a08.glifo_do_tipo("")) == (
        "cubo", "ajuda", "ajuda")
    assert a08.nome_do_tipo("outro") == "Outro aparelho"
    assert a08.nome_do_grupo({"tipo": "outro"}) == ("Outro aparelho", "do_usuario", "cubo")
    assert a08.nome_do_grupo({"tipo": "relogio"})[0] == "Relógio"
    linha = a08._a_faixa_do_aparelho({"enlaces": {}}, "L1", {"id": "aa:bb:cc:00:01:01",
                                                            "tipo": "outro"})
    assert linha.nome == "Outro aparelho"
    assert 'href="#rd-cubo"' in a08._lista_dos_que_perdem([linha])


UM_NO_RADIO = {"lugares": [{"id": "L1"}],
               "aparelhos": [{"id": "aa:bb:cc:00:00:01", "tipo": "controle", "lugar": "L1"}]}


def test_o_radio_declarado_controle_ou_receptor_entra_na_regua_sem_quebrar():
    a08 = cx
    cena = {**UM_NO_RADIO, "vizinhos": [{"id": "E9", "tipo": "controle"}, {"id": "E8", "tipo": "receptor"}]}
    linhas = {o.id: (o, rot) for o, rot in a08._os_outros_radios(cena)}
    assert linhas["E9"][0].tipo == "gamepad" and 'href="#rd-ds"' in linhas["E9"][1]
    assert linhas["E8"][0].sem_faixa == a08.faixas_do_ar.NAO_DESCOBERTA
    assert a08._se_descobre({"id": "E8", "tipo": "receptor"})


def test_quem_perde_canais_sai_so_com_desenho_e_nome_em_ordem():
    f = cx.faixas_do_ar
    linhas = tuple(f.Linha(n, "mouse", n, celulas=(f.Celula(1, f.PERDIDO, dono="w"),) * int(n))
                   for n in "275")
    lista = cx._lista_dos_que_perdem(cx._quem_perde_para("w", f.Regua(((None, linhas),), ())))
    assert re.findall("<li><svg.*?</svg>(.*?)</li>", lista) == [
        f'<span class="nm">{n}</span>' for n in "752"]


def _descoberta_em_campos(d):
    with unittest.mock.patch.object(cx, "_DESCOBERTA", d), \
            unittest.mock.patch.object(cx, "_WIFI_NO_GESTO", {}):
        return {k: v for k, v in cx.campos_da_descoberta({**UM_NO_RADIO, "vizinhos": []}).items()}


def test_a_fala_muda_aos_20_s_e_o_prazo_deixa_a_causa_nos_campos():
    d = rsf.Descoberta()
    t = _ate_o_ponha(d)
    d.andar(t + rsf.ESPERA_LONGA_S - 1, _sem_mapa, False)
    assert _descoberta_em_campos(d)["descoberta-longa"] == ""
    d.andar(t + rsf.ESPERA_LONGA_S, _sem_mapa, False)
    assert _descoberta_em_campos(d)["descoberta-longa"] == "sim"
    d.andar(t + rsf.ESPERA_DO_GESTO_S, _sem_mapa, False)
    campos = _descoberta_em_campos(d)
    assert (campos["descoberta-passo"], campos["descoberta-causa"],
            campos["descoberta-fim"], campos["descoberta-longa"]) == (
        rsf.PASSO_NADA, rsf.CAUSA_NAO_VOLTOU, "", "")
    assert f'data-alvo="{CHAVE_DO_DONGLE}"' in campos["descoberta-de-novo"]


def test_o_wifi_no_prazo_nao_fala_do_encaixe_da_usb(monkeypatch):
    a08 = cx
    linha = dataclasses.make_dataclass("L", ["id", "sem_faixa"])(
        CHAVE_DO_DONGLE, a08.faixas_do_ar.NAO_DESCOBERTA)
    for presente, causa in ((False, rsf.CAUSA_NAO_VOLTOU), (True, rsf.CAUSA_NAO_SAIU)):
        d = rsf.Descoberta()
        if presente:
            d.iniciar(CHAVE_DO_DONGLE, 0.0)
        t = 0.0 if presente else _ate_o_ponha(d)
        d.andar(t + rsf.ESPERA_DO_GESTO_S, _sem_mapa, presente)
        assert (d.passo, d.causa) == (rsf.PASSO_NADA, causa)
        monkeypatch.setattr(a08, "_DESCOBERTA", d)
        monkeypatch.setattr(a08, "_WIFI_NO_GESTO", {})
        assert a08._o_botao_da_descoberta(linha)[0] == rsf.FRASE_DA_CAUSA[causa]
        monkeypatch.setattr(a08, "_WIFI_NO_GESTO", {CHAVE_DO_DONGLE: ("placa", 2437)})
        assert a08._o_botao_da_descoberta(linha)[0] == a08.FAIXA_NAO_ENCONTRADA
        campos = a08.campos_da_descoberta({"vizinhos": []})
        assert (campos["descoberta-de"], campos["descoberta-causa"], campos["descoberta-fim"]) == (
            "wifi", "", "")


LER_A_JANELA_DA_FAIXA = r"""(function(){
  var cx = document.querySelector('#descobrir-a-faixa .df-cx');
  var ve = function(e){ return !!e && e.getClientRects().length > 0
    && getComputedStyle(e).visibility !== 'hidden'; };
  var lista = function(sel){ return Array.prototype.filter.call(cx.querySelectorAll(sel), ve)
    .map(function(e){ return e.innerText.trim().replace(/\s*\n+\s*/g, ' | '); }); };
  var giro = getComputedStyle(cx.querySelector('.df-giro'));
  return JSON.stringify({aberta: ve(cx), falas: lista('.df-fala'), botoes: lista('.tn-rod .btn'),
    giro: giro.opacity === '1' && giro.backgroundImage.slice(0, 24)});
})()"""


def _a_janela_em(campos):
    return f"(function(){{ ({APLICAR})({json.dumps(campos)}); return {LER_A_JANELA_DA_FAIXA}; }})()"


def test_a_janela_da_faixa_fala_aos_20_s_e_fica_aberta_no_prazo_com_a_causa():
    _a_08()
    d = rsf.Descoberta()
    t = _ate_o_ponha(d)
    passos = []
    for agora in (t + rsf.ESPERA_LONGA_S - 1, t + rsf.ESPERA_LONGA_S, t + rsf.ESPERA_DO_GESTO_S):
        d.andar(agora, _sem_mapa, False)
        passos.append(_a_janela_em(_descoberta_em_campos(d)))
    saiu = rsf.Descoberta()
    saiu.iniciar(CHAVE_DO_DONGLE, 0.0)
    saiu.andar(rsf.ESPERA_DO_GESTO_S, _sem_mapa, True)
    passos.append(_a_janela_em(_descoberta_em_campos(saiu)))
    passos.append(_a_janela_em({**_descoberta_em_campos(saiu), "descoberta-passo": rsf.PASSO_MEDINDO_SEM}))
    antes, longa, nao_voltou, nao_saiu, medindo = _no_webkit(PAGINA_aprovado, VISTA, passos)
    assert (antes["giro"], medindo["giro"]) == (False, 'url("data:image/svg+xml,')
    assert antes["falas"] == ["Ponha o receptor de volta | Na mesma entrada USB."]
    assert longa["falas"] == ["Nada chegou ainda | Encaixe até o fim. Qualquer entrada USB serve."]
    assert antes["botoes"] == longa["botoes"] == ["Cancelar"]
    assert nao_voltou["aberta"] and nao_saiu["aberta"]
    assert nao_voltou["falas"] == ["Não chegou nada | Confira o encaixe ou use outra entrada."]
    assert nao_saiu["falas"] == ["Ele não saiu da USB | Puxe o receptor até o fim."]
    assert nao_voltou["botoes"] == nao_saiu["botoes"] == ["Tentar de novo", "Pronto"]


def test_o_tentar_de_novo_recomeca_mesmo_com_o_receptor_fora(pac, a08, monkeypatch):
    d = rsf.Descoberta()
    t = _ate_o_ponha(d, time.monotonic() - 1000)
    d.andar(t + rsf.ESPERA_DO_GESTO_S, _sem_mapa, False)
    visto = {"id": CHAVE_DO_DONGLE, "receptor": True, "tipo": "teclado"}
    monkeypatch.setattr(a08, "_DESCOBERTA", d)
    monkeypatch.setattr(a08, "_WIFI_NO_GESTO", {})
    monkeypatch.setattr(a08, "_VISTO_NO_GESTO", {CHAVE_DO_DONGLE: visto})
    assert a08._o_receptor_tirado([]) == visto
    cena = {**UM_NO_RADIO, "vizinhos": [], "descobrindo_ausente": visto}
    monkeypatch.setattr(a08, "_CENA_NA_TELA", cena)
    tentar = a08.campos_da_descoberta(cena)
    assert tentar["descoberta-quem"] == "Teclado"
    alvo = re.search(r'data-alvo="([^"]+)"', tentar["descoberta-de-novo"]).group(1)
    fn = pac.gesto_da_pagina(PAGINA, "receptor-descobrir")
    fn(pac.Contexto(state={}, mesa=[], conectados=[], estados={}),
       {"alvo": alvo, "evento": "click"}, _Ponte())
    assert (d.passo, d.causa, d.chave) == (rsf.PASSO_TIRE, "", CHAVE_DO_DONGLE)


ABRIR_O_QUE_E = r"""(function(){
  document.getElementById('cx8-3').checked = true;
  document.querySelector('.radio .rotulo.vizinho[data-alvo="E1"]').click();
  var p = document.getElementById('rd-painel'), c = document.getElementById('rd-painel-corpo');
  p.scrollIntoView({block: 'nearest'});
  var m = document.querySelector('.miolo').getBoundingClientRect(), caixa = p.getBoundingClientRect();
  var bs = Array.prototype.slice.call(p.querySelectorAll('.grade-o-que-e .btn'));
  var rs = bs.map(function(b){ return b.getBoundingClientRect(); });
  return JSON.stringify({aberto: p.classList.contains('aberto'), botoes: bs.length,
    colunas: rs.map(function(r){ return Math.round(r.left); }).filter(function(x, i, a){
      return a.indexOf(x) === i; }).length,
    larguras: rs.map(function(r){ return Math.round(r.width); }).filter(function(x, i, a){
      return a.indexOf(x) === i; }),
    corpo_pede: c.scrollHeight, corpo_tem: c.clientHeight, painel_pede: p.scrollHeight,
    painel_tem: p.clientHeight,
    dentro: rs.every(function(r){ return r.bottom <= caixa.bottom + 0.5 && r.right <= caixa.right + 0.5; }),
    inteiros: bs.every(function(b){ return b.scrollWidth <= b.clientWidth + 1; }),
    cabe: caixa.top >= m.top - 1 && caixa.bottom <= m.bottom + 1,
    parado: document.querySelector('.miolo').scrollHeight <= document.querySelector('.miolo').clientHeight});
})()"""


@pytest.mark.parametrize("vista, colunas", [(VISTA, 2), ((950, 700), 2), ((606, 404), 4)])
def test_a_grade_do_o_que_e_cabe_sem_rolar_em_colunas_iguais(como_a_janela, vista, colunas):
    _a_08()
    _, com_o_balao, lido = _no_webkit(PAGINA_aprovado, vista, ["1", ABRIR_O_QUE_E, ABRIR_O_QUE_E])
    assert com_o_balao["parado"]
    assert lido["aberto"] and lido["botoes"] == len(TIPOS_NA_PERGUNTA)
    assert lido["colunas"] == colunas and len(lido["larguras"]) == 1
    assert lido["corpo_pede"] <= lido["corpo_tem"] + 1
    assert lido["painel_pede"] <= lido["painel_tem"] + 1
    assert lido["dentro"] and lido["inteiros"] and lido["cabe"] and lido["parado"]


FOLHA_CLARA_DE_TESTE = (":root{--app-bg:#eef0f5 !important;--panel:#ffffff !important;--elevated:#f5f6fa !important;"
                        "--border-sutil:#e1e4ec !important;--fg:#1c1e29 !important;--texto-suave:#383c4c !important;"
                        "--texto-mudo:#545a70 !important}")


def _plasticos_conhecidos():
    with open(cor_do_plastico.TABELA_DAS_CORES, encoding="utf-8") as f:
        ids = sorted({linha["id"] for linha in csv.DictReader(f)})
    cores = {i: cx._hex_do_plastico(i) for i in ids}
    return {i: c for i, c in cores.items() if c}


def _medir_os_glifos(folha, cores):
    glifos = "".join(f'<li data-mk="{i}">{cx._silhueta({"cor": c})}</li>' for i, c in cores.items())
    return r"""(function(folha, glifos){
  if(folha){ var s = document.createElement('style'); s.textContent = folha; document.head.appendChild(s); }
  document.getElementById('cx8-3').checked = true;
  var o = document.querySelector('.ar-rot.onda[data-fonte="E1"]'); o.classList.add('mostra');
  var d = o.querySelector('.onda-detalhe'), ul = document.createElement('ul'); ul.innerHTML = glifos; d.appendChild(ul);
  window.__hefContorno();
  var fundo = function(e){ for(e = e.parentElement; e; e = e.parentElement){ var c = getComputedStyle(e).backgroundColor;
    if(c && !/rgba\(0, 0, 0, 0\)|transparent/.test(c)) return c; } return 'rgb(255, 255, 255)'; };
  return JSON.stringify(Array.prototype.map.call(ul.querySelectorAll('li'), function(li){
    var s = li.querySelector('svg'), c = s.querySelector('use.contorno');
    return {id: li.getAttribute('data-mk'), cor: getComputedStyle(s).color, fundo: fundo(s),
            contorno: c ? getComputedStyle(c).stroke : '', largura: c ? parseFloat(getComputedStyle(c).strokeWidth) : 0,
            traco: parseFloat(getComputedStyle(s.querySelector('use:not(.contorno)')).strokeWidth)}; }));
})(""" + json.dumps(folha) + ", " + json.dumps(glifos) + ")"


def _rgb(css):
    r, g, b = (int(float(x)) for x in re.findall(r"[\d.]+", css)[:3])
    return r, g, b


def test_o_minimo_do_contorno_e_o_mesmo_da_borda_do_plastico():
    from hefesto_dualsense4unix.interface import janela

    js = _texto(pathlib.Path(cx.__file__).parents[1] / "base-comum.js")
    assert float(re.search(r"const MINIMO = ([\d.]+);", js).group(1)) == cor_do_plastico.RAZAO_DA_BORDA
    assert "__hefContorno" in janela.CONTORNAR_DE_NOVO

    class Folhas:
        def remove_all_style_sheets(self):
            return None

    class Ponte:
        def __init__(self):
            self.ucm = Folhas()
            self.rodados: list[str] = []

        def _por_as_folhas(self):
            return None

        def rodar(self, js):
            self.rodados.append(js)

    ponte = Ponte()
    janela.PonteDaTela.trocar_o_tema(ponte, "", None)
    assert ponte.rodados == [janela.CONTORNAR_DE_NOVO]


@pytest.mark.parametrize("tema", ["escuro", "claro"])
def test_o_controle_de_toda_cor_conhecida_aparece_nos_dois_temas(tema):
    _a_08()
    cores = _plasticos_conhecidos()
    assert {"white", "cosmic-red", "starlight-blue"} <= set(cores)
    lido = _no_webkit(PAGINA_aprovado, VISTA, [_medir_os_glifos(FOLHA_CLARA_DE_TESTE if tema == "claro" else "", cores)])[0]
    glifos = json.loads(lido)
    assert len(glifos) == len(cores)
    somem, contornados = [], []
    for g in glifos:
        fundo, proprio = _rgb(g["fundo"]), razao_contraste(_rgb(g["cor"]), _rgb(g["fundo"]))
        if g["contorno"]:
            contornados.append(g["id"])
            assert proprio < RAZAO_DA_BORDA and g["largura"] > g["traco"]
            if razao_contraste(_rgb(g["contorno"]), fundo) < 4.5:
                somem.append(g["id"])
        elif proprio < RAZAO_DA_BORDA:
            somem.append(g["id"])
    assert somem == []
    if tema == "claro":
        assert "white" in contornados
    else:
        assert "white" not in contornados


COM_FAIXA = RadioUsb(no="/sys/bus/usb/devices/1-5", vid="3554", pid="fa09", busnum=1, devpath="5")
SEM_FAIXA = RadioUsb(no="/sys/bus/usb/devices/1-4", vid="1a86", pid="e429", busnum=1, devpath="4")
CABO, SEM_FIO = "usb", "bt"
MESAS = [(CABO,), (SEM_FIO,), (CABO, SEM_FIO), (SEM_FIO, CABO), (CABO,) * 3,
         (CABO, CABO, SEM_FIO), (CABO, SEM_FIO, CABO, SEM_FIO), (SEM_FIO, CABO, CABO, CABO),
         (CABO,) * 4, (SEM_FIO,) * 4]


@pytest.fixture
def com_receptores(a08_lista, monkeypatch):
    monkeypatch.setattr(a08_lista, "_mesa_do_radio",
                        lambda recarregar=False: Mesa(radios=(COM_FAIXA, SEM_FAIXA)))
    monkeypatch.setattr(a08_lista, "_lido_do_kernel", lambda _no: "Mouse")
    monkeypatch.setattr(a08_lista, "_e_um_receptor", lambda _no: False)
    monkeypatch.setattr(a08_lista, "_banda_declarada",
                        lambda _d, chave: [0, 5] if chave == "3554:fa09" else None)
    monkeypatch.setattr(a08_lista, "_ler_o_wifi", lambda: [
        {"no": "", "mhz": 2437, "largura": 20, "chave": "pci:0000:03:00.0"}])
    monkeypatch.setattr(a08_lista, "_DESCOBERTA", rsf.Descoberta())
    for memoria in ("_WIFI_NO_GESTO", "_WIFI_MEDIDO", "_VISTO_NO_GESTO"):
        monkeypatch.setattr(a08_lista, memoria, {})
    return a08_lista


def _pintar(a08, monkeypatch, vias, central=None):
    pareados = tuple(
        AparelhoDoBluez(f"/org/bluez/hci1/dev_{n}", "/org/bluez/hci1", c.upper(), pareado=True,
                        conectado=via == SEM_FIO, classe=0x2508, modalias="usb:v054Cp0CE6d0100")
        for n, (c, via) in enumerate(zip(QUATRO, vias, strict=False)))
    _montar(a08, monkeypatch, aparelhos=pareados)
    estado = _estado({c: 1 for c, _via in zip(QUATRO, vias, strict=False)}, central=central)
    for c, via in zip(estado["controllers"], vias, strict=True):
        if via == CABO:
            c.update(transport=CABO, adaptador=None)
    estado["radio_ar"] = {ADAPTADORES_DA_TELA[1]: {"canais_evitados": [0, 1, 2]}}
    return a08.campos_do_radio(_ctx_lista(estado))


def _convites(campos):
    return re.findall(r'data-gesto="receptor-descobrir" data-alvo="([^"]+)"',
                      campos["espectro-canais"])


@pytest.mark.parametrize("vias", MESAS, ids="-".join)
def test_o_convite_da_faixa_so_aparece_com_controle_no_radio(com_receptores, monkeypatch, vias):
    campos = _pintar(com_receptores, monkeypatch, vias)
    convites = ["wifi-pci-0000-03-00-0", "1a86:e429"] if SEM_FIO in vias else []
    assert sorted(_convites(campos)) == sorted(convites)
    assert (com_receptores.DESCOBRIR_A_FAIXA in campos["espectro-canais"]) == bool(convites)
    assert bool(campos["descoberta-de-novo"]) == bool(convites)
    linha = campos["espectro-canais"].split('data-id="3554:fa09"')[1].split('class="ar-linha"')[0]
    perdem = re.search(r'data-briga="([^"]*)"', linha).group(1).split()
    no_radio = [rm.uniq(c) for c, via in zip(QUATRO, vias, strict=False) if via == SEM_FIO]
    assert linha.count('<span class="nm">') == len(no_radio) and sorted(perdem) == sorted(no_radio)


@pytest.mark.parametrize("vias", [(CABO, SEM_FIO), (CABO,)], ids="-".join)
def test_o_controle_que_ainda_espera_parear_nao_entra_em_quem_perde(
        com_receptores, monkeypatch, vias):
    central = {"movimentos": [_esperando(VERMELHO, 1, e_controle=True)], "proposta": None}
    campos = _pintar(com_receptores, monkeypatch, vias, central)
    assert f'data-id="{VERMELHO}"' in campos["espectro-canais"]
    assert bool(_convites(campos)) == (SEM_FIO in vias)
    linha = campos["espectro-canais"].split('data-id="3554:fa09"')[1].split('class="ar-linha"')[0]
    no_radio = [rm.uniq(c) for c, via in zip(QUATRO, vias, strict=False) if via == SEM_FIO]
    assert re.search(r'data-briga="([^"]*)"', linha).group(1).split() == no_radio
    assert linha.count('<span class="nm">') == len(no_radio)


def test_o_convite_segue_o_controle_que_troca_de_transporte_com_a_pagina_aberta(
        com_receptores, monkeypatch):
    vistos = [bool(_convites(_pintar(com_receptores, monkeypatch, vias)))
              for vias in ((CABO,), (SEM_FIO,), (CABO,), (CABO, SEM_FIO), (CABO, CABO))]
    assert vistos == [False, True, False, True, False]


def test_o_clique_no_convite_abre_a_medida_e_sem_controle_no_radio_recusa_dizendo(
        com_receptores, monkeypatch):
    a08 = com_receptores
    descobrir = pacotes.gesto_da_pagina(PAGINA, "receptor-descobrir")
    ctx = Contexto(state={}, mesa=[], conectados=[], estados={})
    for alvo in _convites(_pintar(a08, monkeypatch, (CABO, SEM_FIO))):
        monkeypatch.setattr(a08, "_DESCOBERTA", rsf.Descoberta())
        _pintar(a08, monkeypatch, (CABO, SEM_FIO))
        descobrir(ctx, {"alvo": alvo, "evento": "click"}, _Ponte())
        assert (a08._DESCOBERTA.passo, a08._DESCOBERTA.chave) == (rsf.PASSO_TIRE, alvo)
        for vias in ((CABO, SEM_FIO), (CABO, CABO)):
            campos = _pintar(a08, monkeypatch, vias)
            assert campos["descoberta-passo"] == rsf.PASSO_TIRE
            if alvo == "1a86:e429":
                assert alvo not in _convites(campos)
                assert rsf.FRASE_DO_PASSO[rsf.PASSO_TIRE] in campos["espectro-canais"]
    monkeypatch.setattr(a08, "_DESCOBERTA", rsf.Descoberta())
    a08._WIFI_NO_GESTO.clear()
    _pintar(a08, monkeypatch, (CABO, CABO))
    with pytest.raises(RuntimeError, match="controle ligado sem fio"):
        descobrir(ctx, {"alvo": "1a86:e429", "evento": "click"}, _Ponte())
    assert a08._DESCOBERTA.passo == ""


AS_FILAS_DA_SALA = r"""(function(){
  var s = document.querySelector('.radio .sala'), filas = {};
  s.querySelectorAll(':scope > .lugar').forEach(function(l){
    var r = l.getBoundingClientRect();
    (filas[Math.round(r.top)] = filas[Math.round(r.top)] || []).push([l.classList.contains('aberto'), r.width]); });
  return JSON.stringify([s.getBoundingClientRect().width, Object.keys(filas).map(Number).sort(function(a, b){
    return a - b; }).map(function(y){ return filas[y]; })]);
})()"""


@pytest.mark.parametrize("vista", [(1800, 1000), VISTA, (606, 404)], ids=["1800", "1212", "606"])
def test_o_adaptador_fechado_sozinho_na_fila_tem_a_largura_do_aberto(como_a_janela, vista):
    _a_08()
    salas = [(n, aberto) for n in (2, 3, 4, 5) for aberto in ("L0", f"L{n - 1}", "")]
    passos = [NA_ABA % "adaptadores"]
    for n, aberto in salas:
        cena = {**a_sala_de(n, 1, 0), "aberto": aberto, "fechados": [f"L{i}" for i in range(n) if f"L{i}" != aberto]}
        campos = {k: v for k, v in cx.campos_da_secao(cena).items() if isinstance(v, (str, list))}
        passos += [f"({APLICAR})({json.dumps(campos)}); 1", AS_FILAS_DA_SALA]
    for (n, aberto), lido in zip(salas, _no_webkit(PAGINA_aprovado, vista, passos)[2::2], strict=True):
        sala, filas = json.loads(lido)
        fechados = n - bool(aberto)
        assert [len(f) for f in filas] == [2] * (fechados // 2) + [1] * (fechados % 2) + [1] * bool(aberto)
        assert [a for f in filas for a, _w in f].count(True) == bool(aberto)
        for fila in filas:
            assert sum(w for _a, w in fila) + 6 * (len(fila) - 1) == pytest.approx(sala, abs=1)


from hefesto_dualsense4unix.integrations import ordens_da_mesa


@pytest.fixture
def ao_lado_do_usb3(monkeypatch):
    quem: set[str] = set()
    monkeypatch.setattr(cx, "adaptadores_ao_lado_do_usb3", lambda: set(quem))
    monkeypatch.setattr(cx, "_RITMO_LONGE_DO_USB3", {})
    return quem


def _com_o_ritmo(fator: float, **lugar_de: str) -> dict[str, Any]:
    cena = copy.deepcopy(aba08.CENA_CRUA_DO_RADIO)
    for a in cena["aparelhos"]:
        if a.get("hz_mov"):
            a["hz_mov"] *= fator
        a["lugar"] = lugar_de.get(str(a["id"]), a["lugar"])
    return cena


def _marcadas_pelo_usb3(canais: str) -> dict[str, tuple[int, str]]:
    abres = re.findall(r"<div class=\"ar-linha\" data-id=\"([^\"]*)\"([^>]*)>", canais)
    return {uid: (int(re.search(r"data-usb3=\"(\d+)\"", abre).group(1)), abre.replace("&quot;", "\""))
            for uid, abre in abres if "data-usb3" in abre}


NO_RADIO = {"P1", "P2", "P3", "P4"}


def test_a_perda_do_usb3_aparece_so_nas_barras_do_controle_do_adaptador_ao_lado(ao_lado_do_usb3):
    limpo = cx.html_dos_canais(_com_o_ritmo(1.0))
    assert not _marcadas_pelo_usb3(limpo) and cx.DONO_USB3 not in limpo
    ao_lado_do_usb3.add("L3")
    marcadas = _marcadas_pelo_usb3(cx.html_dos_canais(_com_o_ritmo(0.67)))
    assert set(marcadas) == NO_RADIO
    fala = f"{dicas_da_conexao.TITULO_DO_USB3} tira 33% do ritmo"
    assert all(perda == 33 and "--perda:33%" in abre and f"\"{cx.DONO_USB3}\": \"{fala}\"" in abre
               for perda, abre in marcadas.values())
    ao_lado_do_usb3.clear()
    assert not _marcadas_pelo_usb3(cx.html_dos_canais(_com_o_ritmo(0.67)))


def test_sem_ritmo_de_comparacao_a_marca_e_minima_e_a_fala_nao_inventa_porcentagem(ao_lado_do_usb3):
    ao_lado_do_usb3.add("L3")
    marcadas = _marcadas_pelo_usb3(cx.html_dos_canais(_com_o_ritmo(0.67)))
    assert set(marcadas) == NO_RADIO
    so_o_titulo = f"\"{cx.DONO_USB3}\": \"{dicas_da_conexao.TITULO_DO_USB3}\""
    assert all(perda == 0 and f"--perda:{cx.MARCA_SEM_COMPARACAO}%" in abre and so_o_titulo in abre
               and "do ritmo" not in abre for perda, abre in marcadas.values())


def test_o_ritmo_de_costume_segue_o_controle_ao_trocar_de_adaptador_e_o_cabo_nao_conta(ao_lado_do_usb3):
    assert cx.perdas_para_o_usb3(_com_o_ritmo(1.0), ao_lado_do_usb3) == {}
    mudou = _com_o_ritmo(0.5, P1="L1")
    no_cabo = next(a for a in mudou["aparelhos"] if a["id"] == "cabo-p1")
    no_cabo.update(desligado=False, hz_mov=30.0)
    assert no_cabo["usb"] and no_cabo["lugar"] == "L1"
    assert cx.perdas_para_o_usb3(mudou, {"L1"}) == {"P1": 50}
    assert cx.perdas_para_o_usb3(_com_o_ritmo(0.97, P1="L1"), {"L1"}) == {"P1": 0}
    nos_dois = cx.perdas_para_o_usb3(mudou, {"L1", "L3"})
    assert set(nos_dois) == NO_RADIO and nos_dois["P1"] == 50 and all(nos_dois.values())


def _os_adaptadores_do_conectar(cena: dict[str, Any]) -> dict[str, str]:
    grupo = cx.html_dos_moldes(cena).split("class=\"escolha-lugar\"")[1].split("</div>")[0]
    return {alvo: botao for botao, alvo in re.findall(
        r"(<button class=\"op[^>]*data-alvo=\"([^\"]*)\">.*?</button>)", grupo)}


def test_no_conectar_o_adaptador_ao_lado_do_usb3_vem_marcado_segue_clicavel_e_nao_nasce_aceso(ao_lado_do_usb3):
    cena = {**cena_procurando_com_seis(3), "destino_do_conectar": "", "aberto": ""}
    cena["lugares"][0].pop("conectando")
    ao_lado_do_usb3.add("L1")
    botoes = _os_adaptadores_do_conectar(cena)
    assert list(botoes) == ["L1", "L2", "L3"]
    assert {alvo for alvo, b in botoes.items() if "class=\"op usb3\"" in b} == {"L1"}
    assert "#rd-pendrive" in botoes["L1"] and "data-gesto=\"escolher-adaptador\"" in botoes["L1"]
    assert f"data-dica=\"{dicas_da_conexao.TITULO_DO_USB3} · Com som" in botoes["L1"]
    assert [alvo for alvo, b in botoes.items() if "aria-pressed=\"true\"" in b] == ["L2"]
    assert "rd-pendrive" not in botoes["L2"] + botoes["L3"]
    escolhido = _os_adaptadores_do_conectar({**cena, "destino_do_conectar": "L1"})
    assert [alvo for alvo, b in escolhido.items() if "aria-pressed=\"true\"" in b] == ["L1"]
    ao_lado_do_usb3.update({"L2", "L3"})
    assert "aria-pressed=\"true\"" in _os_adaptadores_do_conectar(cena)["L1"]


def test_a_dica_do_alto_diz_usb3_com_o_desenho_do_pendrive():
    icone, titulo, _rotulo = dicas_da_conexao.DA_ORDEM[ordens_da_mesa.R1_RADIO_LARGO_NO_MESMO_HUB]
    assert (icone, titulo) == (dicas_da_conexao.ICONE_USB3, "USB 3.0 no mesmo hub")
    assert f"id=\"rd-{icone}\"" in aba08.SIMBOLOS_DAS_FAIXAS and f"#rd-{icone}" in cx.icone_da_dica(icone)


O_USB3_NA_PAGINA = r"""(function(){
  var todas = Array.prototype.slice.call(document.querySelectorAll(".radio .pistas .ar-linha[data-usb3]"));
  var a_vista = todas.filter(function(l){ var c = l.querySelector(".ar-faixa i.b");
    return c && c.getBoundingClientRect().height > 0; });
  if(!a_vista.length) return JSON.stringify({sem_linha: todas.length,
    mapa: document.getElementById("rd-mapa-do-ar").getBoundingClientRect().height,
    da_primeira: todas[0] ? todas[0].getBoundingClientRect().height : null,
    pai: todas[0] ? todas[0].parentElement.className + "|" + getComputedStyle(todas[0].parentElement).display : null});
  var linha = a_vista[0];
  var celula = linha.querySelector(".ar-faixa i.b"), fatia = getComputedStyle(celula, "::after");
  linha.dispatchEvent(new MouseEvent("mouseover", {bubbles: true}));
  var faixa = linha.querySelector(".ar-faixa").getBoundingClientRect();
  var baloes = Array.prototype.map.call(document.querySelectorAll(".radio .pistas .ar-balao"), function(b){
    var r = b.getBoundingClientRect();
    return {fala: b.textContent, borda: getComputedStyle(b).borderTopColor, acima: r.bottom <= faixa.top + 1,
            dentro: r.left >= 0 && r.right <= innerWidth && r.width > 0}; });
  var medida = {altura: parseFloat(fatia.height), da_celula: celula.getBoundingClientRect().height,
    cor: fatia.backgroundColor, da_linha: getComputedStyle(celula).backgroundColor,
    rola: document.documentElement.scrollHeight > innerHeight + 1};
  document.getElementById("rd-b-conectar").click();
  var chips = Array.prototype.map.call(document.querySelectorAll(".conectar .escolha-lugar .op"), function(c){
    var s = getComputedStyle(c), d = c.querySelector("svg.i");
    return {alvo: c.getAttribute("data-alvo"), marcado: c.classList.contains("usb3"), traco: s.borderTopStyle,
            borda: s.borderTopColor, aceso: c.getAttribute("aria-pressed"), desenho: !!d && d.getBoundingClientRect().width > 0,
            gesto: c.getAttribute("data-gesto"), a_vista: c.getBoundingClientRect().width > 0,
            fora_do_meio: d ? Math.abs((d.getBoundingClientRect().top + d.getBoundingClientRect().bottom) / 2
              - (c.getBoundingClientRect().top + c.getBoundingClientRect().bottom) / 2) : 0}; });
  return JSON.stringify(Object.assign(medida, {baloes: baloes, chips: chips}));
})()"""


@_nas_vistas
def test_na_pagina_a_fatia_o_balao_e_o_adaptador_marcado_do_usb3_aparecem_em_laranja(ao_lado_do_usb3, vista):
    _a_08()
    cx.html_dos_canais(_com_o_ritmo(1.0))
    ao_lado_do_usb3.add("L3")
    campos = {k: v for k, v in cx.campos_da_secao(_com_o_ritmo(0.67)).items() if isinstance(v, (str, list))}
    passo = f"(function(){{ ({APLICAR})({json.dumps(campos)}); return {O_USB3_NA_PAGINA}; }})()"
    lido = _no_webkit(PAGINA_aprovado, vista, [passo])[0]
    assert "sem_linha" not in lido, lido
    assert abs(lido["altura"] - 0.33 * lido["da_celula"]) < 1 and lido["cor"] != lido["da_linha"], lido
    do_usb3 = [b for b in lido["baloes"] if b["fala"] == f"{dicas_da_conexao.TITULO_DO_USB3} tira 33% do ritmo"]
    assert len(do_usb3) == 1 and do_usb3[0]["borda"] == lido["cor"]
    assert do_usb3[0]["acima"] and do_usb3[0]["dentro"] and not lido["rola"]
    marcados = [c for c in lido["chips"] if c["marcado"]]
    assert [c["alvo"] for c in marcados] == ["L3"] and len(lido["chips"]) == 3
    assert marcados[0]["traco"] == "dashed" and marcados[0]["borda"] == lido["cor"] and marcados[0]["desenho"]
    assert all(c["a_vista"] and c["gesto"] == "escolher-adaptador" for c in lido["chips"])
    assert all(c["traco"] != "dashed" for c in lido["chips"] if not c["marcado"])
    assert marcados[0]["fora_do_meio"] < 2
